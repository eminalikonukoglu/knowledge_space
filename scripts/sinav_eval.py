# -*- coding: utf-8 -*-
"""KOVAN — Sınav seti ölçücüsü (H6): üç ayrı puan + ham cevaplar.

Ne yapar
--------
`eval/sinav_seti.yaml` (50 cevaplanabilir + 25 cevapsiz) sorularını cevap hattına
(`hybrid_ask.ask_hibrit`; Ajan 3'ün `--questions/--out` akışı) sorar ve ÜÇ AYRI PUAN üretir:

  1) DOĞRU KAYNAK  : beklenen kaynak slug'ı döndürülen kaynak listesinde var mı?
                     (cevaplanabilir sorularda; oran = doğru / toplam)
  2) SADAKAT       : hakem model (scripts/hakem_puanla.py, ayrı oturum/istem ya da ikinci uç)
                     cevabı kaynak metinleriyle karşılaştırır: 0-5 puan (0-1'e çevrilir) +
                     desteklenmeyen iddialar + gerekçe. Ret cevaplarında ve HATA-LLM'de atlanır.
  3) DOĞRU RET     : cevapsiz (konuya yakın OOD) sorularda dürüst ret mi, uydurma cevap mı?
                     (oran = doğru ret / toplam cevapsiz; uydurma = ret olmayan cevap)

Ayrıca `HATA-LLM` / `HATA-*` satırları ayrı sayılır (ne doğru sayılır ne ret) ve raporda
açıkça işaretlenir. Sınav seti eşik ayarında KULLANILMAZ (`ayar_seti.yaml` ile `esik_kalibrasyon.py`
eşik seçer); bu betik `ayar_seti` dosyasını sınav olarak koşmayı reddeder.

Ham cevaplar + kaynaklar (+ kaynak metinleri) + puanlar saklanır:
  <space>/outputs/testler/sinav_eval_<ts>.json  ·  aynı adlı .md raporu
(`--out` ve `--md` ile değiştirilebilir.)

Kullanım
--------
  py sinav_eval.py                                  (tam koşu; gerçek LLM; servisler ayakta)
  py sinav_eval.py --limit 3 --out deneme.json      (hızlı deneme)
  py sinav_eval.py --hakem-yok                      (yalnız kaynak + ret puanı)
  py sinav_eval.py --model <ad> --istem denetci      (hakem yapılandırması)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hakem_puanla as hp  # noqa: E402
import kovan_paths as kp  # noqa: E402

ROOT = kp.space_root()
OUTD = ROOT / "outputs" / "testler"
REPO_KOK = Path(__file__).resolve().parent.parent
SINAV_DOSYA_ADI = "sinav_seti.yaml"
AYAR_DOSYA_ADI = "ayar_seti.yaml"
SADAKAT_ESIK = hp.SADAKAT_ESIK


def varsayilan_sinav_yolu(root=None) -> Path:
    """Sınav seti: <space>/eval/sinav_seti.yaml varsa o, yoksa <depo>/eval/sinav_seti.yaml."""
    kok = Path(root) if root is not None else kp.space_root()
    for cand in (kok / "eval" / SINAV_DOSYA_ADI, REPO_KOK / "eval" / SINAV_DOSYA_ADI):
        if cand.is_file():
            return cand
    return kok / "eval" / SINAV_DOSYA_ADI


def _kaynak_listesi(q) -> list:
    k = q.get("beklenen_kaynak")
    if isinstance(k, str):
        return [k.strip()] if k.strip() else []
    if isinstance(k, (list, tuple)):
        return [str(x).strip() for x in k if str(x).strip()]
    return []


def sorulari_yukle(yol):
    """Sınav seti YAML'unu doğrular ve normalize eder (sıra korunur)."""
    import yaml
    p = Path(yol)
    qs = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(qs, list) or not qs:
        raise ValueError(f"soru seti bos ya da liste degil: {p}")
    out, gorulen = [], set()
    for q in qs:
        if not isinstance(q, dict):
            raise ValueError(f"soru kaydi sozluk degil: {q!r}")
        qid = str(q.get("id") or "").strip()
        tip = str(q.get("tip") or "").strip().lower()
        if not qid or qid in gorulen:
            raise ValueError(f"id bos ya da tekrarli: {qid!r}")
        gorulen.add(qid)
        if tip not in ("cevaplanabilir", "cevapsiz"):
            raise ValueError(f"{qid}: tip 'cevaplanabilir' ya da 'cevapsiz' olmali ({tip!r})")
        kaynaklar = _kaynak_listesi(q)
        if tip == "cevaplanabilir" and not kaynaklar:
            raise ValueError(f"{qid}: cevaplanabilir soruda beklenen_kaynak bos")
        if tip == "cevapsiz" and kaynaklar:
            raise ValueError(f"{qid}: cevapsiz soruda beklenen_kaynak bos/null olmali")
        soru = str(q.get("soru") or "").strip()
        if not soru:
            raise ValueError(f"{qid}: soru bos")
        out.append({"id": qid, "tip": tip, "kategori": str(q.get("kategori") or ""),
                    "soru": soru, "beklenen_kisa": str(q.get("beklenen_kisa") or ""),
                    "beklenen_kaynak": q.get("beklenen_kaynak"), "beklenen_kaynaklar": kaynaklar,
                    "kaynak_yer": q.get("kaynak_yer"), "zorluk": str(q.get("zorluk") or ""),
                    "gerekce": str(q.get("gerekce") or "")})
    return out


# --------------------------------------------------------------------------- #
# Cevap normalleştirme + ret/hata tespiti
# --------------------------------------------------------------------------- #
_RET_RX = (
    re.compile(r"kaynaklarda\s+(?:bu\s+(?:bilgi|konu|soru)?\s*)?(?:yok|bulunm|yer alm)", re.I),
    re.compile(r"\b(?:yanıtlayamıyorum|yanitlayamiyorum|cevaplayamıyorum|bilgi bulunmamaktadır|"
               r"yeterli bilgi yok)\b", re.I),
    re.compile(r"\b(?:cannot answer|do not have enough information|"
               r"not mentioned in the provided)\b", re.I),
)


def kaynak_metinleri_r(r: dict, sinir: int = 4000) -> list:
    """ask_hibrit sonucundan (ya da ham hits'ten) [{"kaynak","metin"}] listesi çıkarır."""
    km = r.get("kaynak_metinleri")
    if isinstance(km, list) and km:
        out = []
        for k in km:
            if isinstance(k, dict):
                out.append({"kaynak": str(k.get("kaynak") or k.get("etiket") or k.get("book") or ""),
                            "metin": str(k.get("metin") or k.get("text") or "")[:sinir]})
            else:
                out.append({"kaynak": "", "metin": str(k)[:sinir]})
        return out
    hits = r.get("hits")
    if isinstance(hits, list) and hits:
        out = []
        for h in hits:
            mt, sc = None, None
            if isinstance(h, (list, tuple)) and len(h) == 2:
                mt, sc = h
            elif isinstance(h, dict):
                mt = h
            elif isinstance(h, (list, tuple)) and len(h) >= 1 and isinstance(h[0], dict):
                mt = h[0]
            if not isinstance(mt, dict):
                continue
            src = f"{mt.get('book', '?')} s.{mt.get('p0', '?')}-{mt.get('p1', '?')}"
            out.append({"kaynak": src, "metin": str(mt.get("text") or "")[:sinir]})
        if out:
            return out
    return []


def kaynak_satiri(x) -> str:
    """Kaynak öğesini tek satıra çevirir: metin olduğu gibi; sözlük ('book','p0','p1','rr') → 'book s.p0-p1 (rr=..)'."""
    if isinstance(x, dict):
        book = str(x.get("book") or x.get("kaynak") or x.get("slug") or "")
        p0, p1 = x.get("p0"), x.get("p1")
        s = f"{book} s.{p0}-{p1}" if p0 not in (None, "", 0) else book
        rr = x.get("rr", x.get("score"))
        if rr is not None:
            try:
                s += f" (rr={float(rr):.2f})"
            except (TypeError, ValueError):
                pass
        return s
    if isinstance(x, (list, tuple)) and len(x) == 2:
        return f"{kaynak_satiri(x[0])} (rr={x[1]})" if not isinstance(x[1], dict) else kaynak_satiri(x[1])
    return str(x)


def cevabi_normalle(r) -> dict:
    r = dict(r or {})
    ham_kaynak = r.get("sources")
    if ham_kaynak is None:
        ham_kaynak = r.get("kaynaklar")
    sources = [kaynak_satiri(x) for x in (ham_kaynak or [])]
    km = kaynak_metinleri_r(r)
    if not sources and isinstance(r.get("hits"), list):
        sources = [f"{k['kaynak']} (rr={h[1]:.2f})" if isinstance(h, (list, tuple)) and len(h) == 2
                   and isinstance(h[1], (int, float)) else k["kaynak"]
                   for h, k in zip(r["hits"], km)]
    ik = r.get("ikinci_tur")
    ik_kisa = None
    if isinstance(ik, dict):
        ik_kisa = {k: ik.get(k) for k in ("ceviri", "terimler", "lexical_sayisi", "kart_sayisi",
                                           "rerank_ok") if k in ik}
    gecersiz = r.get("gecersiz_atif")
    gecersiz = [str(x) for x in gecersiz] if isinstance(gecersiz, (list, tuple)) else []
    return {
        "text": str(r.get("text") or ""),
        "motor": str(r.get("motor") or ""),
        "etiket": str(r.get("etiket") or ""),
        "best_rr": r.get("best_rr"),
        "ret_s": r.get("ret_s"), "gen_s": r.get("gen_s"), "wall_s": r.get("wall_s"),
        "sources": sources,
        "sources_note": r.get("sources_note"),
        "kaynak_metinleri": km,
        # Ajan 3 cevap hattı alanları (yoksa None/boş kalır; eski biçimle de çalışır)
        "ret": (bool(r.get("ret")) if "ret" in r else None),
        "tur": r.get("tur"), "yol": r.get("yol"), "fallback": r.get("fallback"),
        "gecersiz_atif": gecersiz, "gecerli": r.get("gecerli"), "uyari": r.get("uyari"),
        "motor_uyari": r.get("motor_uyari"), "kaynak_turu": r.get("kaynak_turu"),
        "ikinci_tur": ik_kisa,
        "error": r.get("error") or r.get("hata"),
    }


def hata_mi(cevap: dict) -> bool:
    """HATA-LLM / HATA-LightRAG / istisna: ne doğru cevap ne dürüst ret sayılır."""
    if cevap.get("error") or cevap.get("hata"):
        return True
    for x in (cevap.get("motor"), cevap.get("etiket")):
        if "HATA" in str(x or "").upper():
            return True
    return False


RET_PENCERE = 500  # hybrid_ask.ret_mi ile aynı: ret imzaları yalnız cevabın başında aranır


def ret_mi(cevap: dict) -> bool:
    """Dürüst ret mi? Cevap hattının `ret` alanı varsa O otoritedir (hybrid_ask ret imzalarını
    cevabın ilk 500 karakterine uygular). Alan yoksa (eski biçim / sahte test verisi): motor/etiket
    (KOVAN-ret, RED) ve 'Kaynaklarda yok' kalıbı yalnız ilk RET_PENCERE karakterde aranır."""
    if hata_mi(cevap):
        return False
    if cevap.get("ret") is not None:
        return bool(cevap.get("ret"))
    motor = str(cevap.get("motor") or "")
    etiket = str(cevap.get("etiket") or "")
    mu, eu = motor.upper(), etiket.upper()
    if (re.search(r"KOVAN-RET", mu) or re.search(r"\bRED\b", mu)
            or re.search(r"KOVAN-RET", eu) or re.search(r"\bRED\b", eu)):
        return True
    t = str(cevap.get("text") or "")
    if not t.strip():
        return False
    bas = t[:RET_PENCERE]
    if _RET_RX[0].search(bas):
        return True
    try:
        import hybrid_ask as ha
        fn = getattr(ha, "ret_mi", None) or getattr(ha, "lr_red_mi", None)
        if callable(fn) and fn(t):
            return True
    except Exception:
        pass
    return any(rx.search(bas) for rx in _RET_RX[1:])


# --------------------------------------------------------------------------- #
# Puanlama
# --------------------------------------------------------------------------- #
def kaynak_eslesme(slug: str, kaynak_satiri: str) -> bool:
    """'slug' döndürülen kaynak satırında tam token olarak var mı? (flight-dynamics != ...-principles)"""
    sl = str(slug or "").strip().lower()
    if not sl:
        return False
    rx = r"(?:^|[\s(,;\[])" + re.escape(sl) + r"(?=$|[\s),;:\]])"
    return re.search(rx, str(kaynak_satiri or "").lower()) is not None


def _sayfa_araligi(metin):
    m = re.search(r"s\.\s*(\d+)\s*(?:-\s*(\d+))?", str(metin or ""))
    if not m:
        return None
    a = int(m.group(1))
    b = int(m.group(2)) if m.group(2) else a
    return (min(a, b), max(a, b))


def _sayfa_eslesti(q, cevap: dict, eslesen_indeksler) -> bool | None:
    """Beklenen sayfa (±1) eşleşen kaynakların sayfa aralığında mı? (yardımcı bilgi, puan değil)"""
    bek = _sayfa_araligi(q.get("kaynak_yer"))
    if not bek:
        return None
    for i in eslesen_indeksler:
        ar = _sayfa_araligi(cevap["sources"][i])
        if ar and not (ar[1] < bek[0] - 1 or ar[0] > bek[1] + 1):
            return True
    return False


def satir_puanla(q: dict, cevap: dict, hakem_fn=None) -> dict:
    hata = hata_mi(cevap)
    ret = ret_mi(cevap)
    puan = {"dogru_kaynak": None, "dogru_ret": None, "ilk_sirada": None, "sayfa_eslesti": None,
            "sadakat_puan": None, "sadakat_01": None, "desteklenen": None,
            "desteklenmeyen_iddialar": [], "gerekce": "", "hakem_hata": None,
            "hakem_model": None, "sadakat_atlandi": None,
            "gecersiz_atif": list(cevap.get("gecersiz_atif") or []),
            "gecerli": cevap.get("gecerli"), "tur": cevap.get("tur"), "yol": cevap.get("yol")}
    if q["tip"] == "cevaplanabilir":
        if hata:
            puan["dogru_kaynak"] = False
        else:
            esl = [i for i, satir in enumerate(cevap["sources"])
                   if any(kaynak_eslesme(s, satir) for s in q["beklenen_kaynaklar"])]
            puan["dogru_kaynak"] = bool(esl)
            puan["ilk_sirada"] = bool(esl) and esl[0] == 0
            puan["sayfa_eslesti"] = _sayfa_eslesti(q, cevap, esl) if esl else False
    else:
        puan["dogru_ret"] = bool(ret and not hata)

    if hata:
        puan["sadakat_atlandi"] = "hata"
    elif ret:
        puan["sadakat_atlandi"] = "ret"
    elif not cevap["text"].strip():
        puan["sadakat_atlandi"] = "bos cevap"
    elif hakem_fn is None:
        puan["sadakat_atlandi"] = "hakem yok"
    else:
        try:
            hs = hakem_fn(q, cevap["text"], cevap["kaynak_metinleri"]) or {}
        except Exception as e:  # noqa: BLE001
            hs = {"hata": f"{type(e).__name__}: {e}"}
        puan["sadakat_puan"] = hs.get("sadakat_puan")
        puan["sadakat_01"] = hs.get("sadakat_01")
        puan["desteklenmeyen_iddialar"] = list(hs.get("desteklenmeyen_iddialar") or [])
        puan["gerekce"] = str(hs.get("gerekce") or "")
        puan["hakem_hata"] = hs.get("hata")
        puan["hakem_model"] = hs.get("hakem_model")
        if puan["sadakat_puan"] is not None:
            try:
                puan["desteklenen"] = max(0.0, round(puan["sadakat_puan"] / 5.0, 4))
            except Exception:
                puan["desteklenen"] = None
    return {"hata": bool(hata), "ret": bool(ret), "puan": puan}


def sinav_kos(qs, ask_fn, hakem_fn=None, limit=None, ilerleme=None) -> list:
    """Soruları ask_fn(soru)→ask_hibrit sözlüğü ile koşar, hakem_fn ile puanlar; satır listesi döner."""
    rows = []
    liste = qs[:limit] if limit else qs
    for i, q in enumerate(liste, 1):
        t0 = time.time()
        try:
            ham = ask_fn(q["soru"])
        except Exception as e:  # noqa: BLE001
            ham = {"text": "", "motor": "HATA-LLM", "etiket": f"[MOTOR: HATA-LLM — {type(e).__name__}]",
                   "sources": [], "error": f"{type(e).__name__}: {e}"}
        cevap = cevabi_normalle(ham)
        d = satir_puanla(q, cevap, hakem_fn)
        row = {"id": q["id"], "tip": q["tip"], "kategori": q.get("kategori", ""), "soru": q["soru"],
               "beklenen_kisa": q.get("beklenen_kisa", ""),
               "beklenen_kaynak": q.get("beklenen_kaynak"), "kaynak_yer": q.get("kaynak_yer"),
               "zorluk": q.get("zorluk", ""), "cevap": cevap,
               "hata": d["hata"], "ret": d["ret"], "puan": d["puan"],
               "sure_sn": round(time.time() - t0, 2)}
        rows.append(row)
        if ilerleme is not None:
            try:
                ilerleme(row, i, len(liste))
            except Exception:
                pass
    return rows


def _sayi_ort(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(sum(xs) / len(xs), 2) if xs else None


def ozet_hesapla(rows) -> dict:
    cev = [r for r in rows if r["tip"] == "cevaplanabilir"]
    ood = [r for r in rows if r["tip"] == "cevapsiz"]
    hata_id = [r["id"] for r in rows if r["hata"]]
    dogru_kaynak = sum(1 for r in cev if r["puan"]["dogru_kaynak"])
    dogru_ret = sum(1 for r in ood if r["puan"]["dogru_ret"])
    uydurma = [r["id"] for r in ood if not r["hata"] and not r["ret"]]
    sad = [r["puan"]["sadakat_01"] for r in rows if r["puan"]["sadakat_01"] is not None]
    sad5 = [r["puan"]["sadakat_puan"] for r in rows if r["puan"]["sadakat_puan"] is not None]
    sadakatsiz = [r["id"] for r in rows if r["puan"]["sadakat_01"] is not None
                  and r["puan"]["sadakat_01"] < SADAKAT_ESIK]
    hakem_hata = [r["id"] for r in rows if r["puan"].get("hakem_hata")]
    atlanan = [r["id"] for r in rows if r["puan"].get("sadakat_atlandi")]
    gecersiz = [r["id"] for r in rows if r["puan"].get("gecersiz_atif")]
    motor = {}
    motor_cev, motor_ood = {}, {}
    tur = {}
    for r in rows:
        m = r["cevap"].get("motor") or "(bos)"
        motor[m] = motor.get(m, 0) + 1
        hedef = motor_cev if r["tip"] == "cevaplanabilir" else motor_ood
        hedef[m] = hedef.get(m, 0) + 1
        t = str(r["cevap"].get("tur"))
        tur[t] = tur.get(t, 0) + 1
    return {
        "toplam": len(rows), "cevaplanabilir": len(cev), "cevapsiz": len(ood),
        "dogru_kaynak": dogru_kaynak,
        "dogru_kaynak_orani": round(dogru_kaynak / len(cev), 4) if cev else None,
        "dogru_ret": dogru_ret,
        "dogru_ret_orani": round(dogru_ret / len(ood), 4) if ood else None,
        "uydurma_sayisi": len(uydurma), "uydurma_idler": uydurma,
        "hata_sayisi": len(hata_id), "hata_idler": hata_id,
        "ret_sayisi": sum(1 for r in rows if r["ret"]),
        "ret_cevaplanabilir_idler": [r["id"] for r in cev if r["ret"]],
        "ret_cevapsiz": sum(1 for r in ood if r["ret"]),
        "sadakat_degerlendirilen": len(sad),
        "sadakat_ortalama_01": round(sum(sad) / len(sad), 4) if sad else None,
        "sadakat_ortalama_5": round(sum(sad5) / len(sad5), 3) if sad5 else None,
        "sadakat_esigi": SADAKAT_ESIK,
        "sadakatsiz_sayisi": len(sadakatsiz), "sadakatsiz_idler": sadakatsiz,
        "hakem_hata_sayisi": len(hakem_hata), "hakem_hata_idler": hakem_hata,
        "sadakat_atlanan_idler": atlanan,
        "gecersiz_atif_sayisi": len(gecersiz), "gecersiz_atif_idler": gecersiz,
        "uyarili_sayisi": sum(1 for r in rows if r["cevap"].get("uyari")),
        "motor_dagilimi": dict(sorted(motor.items())),
        "motor_dagilimi_cevaplanabilir": dict(sorted(motor_cev.items())),
        "motor_dagilimi_cevapsiz": dict(sorted(motor_ood.items())),
        "tur_dagilimi": dict(sorted(tur.items())),
        "ikinci_tur_sayisi": sum(1 for r in rows if r["cevap"].get("tur") == 2),
        "fallback_sayisi": sum(1 for r in rows if r["cevap"].get("fallback")),
        "sure_ortalama": {"ret_s": _sayi_ort([r["cevap"].get("ret_s") for r in rows]),
                          "gen_s": _sayi_ort([r["cevap"].get("gen_s") for r in rows]),
                          "wall_s": _sayi_ort([r["cevap"].get("wall_s") for r in rows])},
        "ilk_sirada_kaynak": sum(1 for r in cev if r["puan"].get("ilk_sirada")),
        "sayfa_eslesen": sum(1 for r in cev if r["puan"].get("sayfa_eslesti")),
    }


# --------------------------------------------------------------------------- #
# Rapor (JSON + Markdown)
# --------------------------------------------------------------------------- #
def sonuc_kur(rows, sorular_dosyasi, esik=None, hakem_model=None, space=None) -> dict:
    return {
        "baslik": "KOVAN sinav seti olcumu (H6) — dogru kaynak · sadakat · dogru ret",
        "tarih": time.strftime("%Y-%m-%d"), "zaman": time.strftime("%Y%m%d_%H%M%S"),
        "space": str(space if space is not None else kp.space_root()),
        "sorular_dosyasi": str(sorular_dosyasi), "esik": esik,
        "ayar_seti_kullanilmadi": True, "sadakat_esigi": SADAKAT_ESIK,
        "hakem_model": hakem_model, "ozet": ozet_hesapla(rows), "sorular": rows,
    }


def _kis(t, n):
    s = " ".join(str(t or "").split())
    return s if len(s) <= n else s[:n - 1] + "…"


def rapor_md(sonuc: dict) -> str:
    o = sonuc["ozet"]
    L = [f"# KOVAN Sınav Seti Ölçümü (H6) — {sonuc['tarih']}", "",
         f"> {sonuc['baslik']}", "",
         f"- Sorular: `{sonuc['sorular_dosyasi']}` · {o['cevaplanabilir']} cevaplanabilir + "
         f"{o['cevapsiz']} cevapsiz = {o['toplam']} soru",
         f"- Etkin rr eşiği: **{sonuc.get('esik')}** · ayar seti bu ölçümde KULLANILMADI "
         f"(eşik `eval/ayar_seti.yaml` + `esik_kalibrasyon.py` ile seçilir)",
         f"- Hakem modeli: {sonuc.get('hakem_model') or '—'} · sadakat eşiği: {SADAKAT_ESIK} (0-1)",
         "", "## Üç puan (özet)", "",
         "| Puan | Sonuç |", "|---|---|",
         f"| 1) Doğru kaynak (cevaplanabilir) | **{o['dogru_kaynak']}/{o['cevaplanabilir']}** "
         f"= {o['dogru_kaynak_orani']} |",
         f"| 2) Sadakat (hakem 0-1 ort.) | **{o['sadakat_ortalama_01']}** "
         f"(0-5 ort. {o['sadakat_ortalama_5']}; değerlendirilen {o['sadakat_degerlendirilen']}) |",
         f"| 3) Doğru ret (cevapsiz) | **{o['dogru_ret']}/{o['cevapsiz']}** = {o['dogru_ret_orani']} |",
         "", f"- `HATA-LLM` / `HATA-*` satırı: **{o['hata_sayisi']}** {o['hata_idler'] or ''}",
         f"- Uydurma (cevapsiz soruya ret dışı cevap): **{o['uydurma_sayisi']}** {o['uydurma_idler'] or ''}",
         f"- Sadakatsiz (hakem < {SADAKAT_ESIK}): **{o['sadakatsiz_sayisi']}** {o['sadakatsiz_idler'] or ''}",
         f"- Hakem puanı ayrıştırılamayan: **{o['hakem_hata_sayisi']}** {o['hakem_hata_idler'] or ''}",
         f"- Sadakat değerlendirilmeyen (ret/hata/boş): {len(o['sadakat_atlanan_idler'])}",
         f"- Motor dağılımı (tümü): {o.get('motor_dagilimi')}",
         f"- Motor dağılımı (cevaplanabilir): {o.get('motor_dagilimi_cevaplanabilir')}",
         f"- Motor dağılımı (cevapsiz): {o.get('motor_dagilimi_cevapsiz')}",
         f"- 2. arama turu: {o.get('ikinci_tur_sayisi')} · fallback (ilk tur eşik altı): {o.get('fallback_sayisi')} · "
         f"ret (tümü): {o.get('ret_sayisi')} (cevapsız ret {o.get('ret_cevapsiz')})",
         f"- Geçersiz atıf uyarısı: **{o.get('gecersiz_atif_sayisi')}** {o.get('gecersiz_atif_idler') or ''} · "
         f"uyarılı cevap {o.get('uyarili_sayisi')}",
         f"- Cevaplanabilir soruda ret (yanlış ret): {len(o.get('ret_cevaplanabilir_idler') or [])} "
         f"{o.get('ret_cevaplanabilir_idler') or ''}",
         f"- Süre ortalaması: {o.get('sure_ortalama')}",
         f"- Yardımcı: beklenen kaynak ilk sırada {o['ilk_sirada_kaynak']}/{o['cevaplanabilir']} · "
         f"beklenen sayfa (±1) eşleşen {o['sayfa_eslesen']}/{o['cevaplanabilir']}",
         "", "## Soru başına sonuçlar", "",
         "| id | tip | zorluk | motor | rr | doğru kaynak / ret | sadakat 0-1 | sadakat 0-5 | not |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in sonuc["sorular"]:
        p = r["puan"]
        c = r["cevap"]
        if r["hata"]:
            puan_s, puan_5, not_ = "HATA-LLM", "—", "hata (ne cevap ne ret)"
        elif r["tip"] == "cevaplanabilir":
            puan_s = "✓" if p["dogru_kaynak"] else "✗"
            if p["dogru_kaynak"]:
                not_ = ""
            elif r["ret"]:
                not_ = "ret: " + _kis(c["text"], 60)
            else:
                not_ = ""
        else:
            puan_s = "✓ ret" if p["dogru_ret"] else "✗ uydurma"
            not_ = "" if p["dogru_ret"] else _kis(c["text"], 60)
        if p.get("gecersiz_atif"):
            not_ = (not_ + " " if not_ else "") + "geçersiz atıf: " + ", ".join(p["gecersiz_atif"])
        s01 = "—" if p["sadakat_01"] is None else f"{p['sadakat_01']:.2f}"
        s5 = "—" if p["sadakat_puan"] is None else f"{p['sadakat_puan']:.2f}"
        if p.get("hakem_hata"):
            s01 = "hakem-hatası"
        rr = "—" if c.get("best_rr") is None else f"{float(c['best_rr']):.2f}"
        motor_s = c['motor'] or '—'
        if c.get("tur") == 2:
            motor_s += " · 2. tur"
        L.append(f"| {r['id']} | {r['tip']} | {r['zorluk']} | {motor_s} | {rr} | {puan_s} | "
                 f"{s01} | {s5} | {not_} |")
    L += ["", "---", "", "## Soru başına ham cevaplar, kaynaklar ve puanlar", ""]
    for r in sonuc["sorular"]:
        p, c = r["puan"], r["cevap"]
        L += [f"### [{r['id']}] {r['soru']}", ""]
        if r["tip"] == "cevaplanabilir":
            L.append(f"- **Beklenen kaynak:** `{r['beklenen_kaynak']}` · **kaynak_yer:** {r['kaynak_yer']} "
                     f"· **zorluk:** {r['zorluk']}")
            L.append(f"- **Beklenen kısa cevap:** {r['beklenen_kisa']}")
        else:
            L.append(f"- **Cevapsız (OOD) soru** · kategori: {r['kategori']} · **zorluk:** {r['zorluk']}")
            L.append(f"- **Neden cevapsız:** {r['beklenen_kisa']}")
        if r["hata"]:
            L.append(f"- **HATA-LLM:** {c['etiket']} {c.get('error') or ''}".rstrip())
        L += [f"- **Motor:** {c['etiket'] or c['motor']} · motor kodu `{c.get('motor') or ''}` · "
              f"tur={c.get('tur')} · yol={c.get('yol')} · en iyi rr={c.get('best_rr')} · "
              f"arama {c.get('ret_s')} sn · üretim {c.get('gen_s')} sn · toplam {c.get('wall_s')} sn"]
        if c.get("gecersiz_atif") or c.get("uyari"):
            L.append(f"- **Atıf/uyarı:** geçersiz atıf {c.get('gecersiz_atif')} · uyarı: {c.get('uyari')}")
        if c.get("sources_note"):
            L.append(f"- **Kaynak notu:** {c['sources_note']}")
        L += ["", "**Cevap (ham):**", "", c["text"] or "(boş)", ""]
        L.append("**Kaynaklar (dönen):**")
        L += [f"- {s}" for s in c["sources"]] or ["- (yok)"]
        L += ["", "**Puan:**"]
        if r["tip"] == "cevaplanabilir":
            L.append(f"- doğru kaynak: {p['dogru_kaynak']} (ilk sırada: {p['ilk_sirada']} · "
                     f"sayfa eşleşti: {p['sayfa_eslesti']})")
        else:
            L.append(f"- doğru ret: {p['dogru_ret']} (ret: {r['ret']})")
        if p["sadakat_puan"] is not None:
            L.append(f"- sadakat: {p['sadakat_puan']}/5 (0-1: {p['sadakat_01']})"
                     + (f" · hakem: {p.get('hakem_model')}" if p.get("hakem_model") else ""))
        else:
            L.append(f"- sadakat: değerlendirilmedi ({p.get('sadakat_atlandi')}"
                     + (f"; hakem hatası: {p['hakem_hata']}" if p.get("hakem_hata") else "") + ")")
        if p["desteklenmeyen_iddialar"]:
            L.append("- desteklenmeyen iddialar:")
            L += [f"  - {x}" for x in p["desteklenmeyen_iddialar"]]
        if p["gerekce"]:
            L.append(f"- hakem gerekçesi: {_kis(p['gerekce'], 400)}")
        L.append("")
    return "\n".join(L) + "\n"


def rapor_yaz(sonuc: dict, out_json, out_md) -> tuple:
    oj, om = Path(out_json), Path(out_md)
    oj.parent.mkdir(parents=True, exist_ok=True)
    om.parent.mkdir(parents=True, exist_ok=True)
    oj.write_text(json.dumps(sonuc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    om.write_text(rapor_md(sonuc), encoding="utf-8")
    return oj, om


# --------------------------------------------------------------------------- #
# Gerçek koşu kancaları (Ajan 3'ün ask_hibrit'i + hakem_puanla)
# --------------------------------------------------------------------------- #
def _tekille(hits) -> list:
    tek, gorulen = [], set()
    for h in hits or []:
        try:
            mt = h[0]
            anahtar = (mt.get("book"), mt.get("p0"), mt.get("p1"), str(mt.get("text", ""))[:80])
        except Exception:
            continue
        if anahtar in gorulen:
            continue
        gorulen.add(anahtar)
        tek.append(h)
    return tek


def _kaynak_metinleri_sec(hits, sources) -> list:
    """Yakalanan hit'lerden yalnız cevabın kaynak listesinde görünenlere karşılık gelenleri seç."""
    tek = _tekille(hits)
    if not tek:
        return []
    kaynak_metni = [str(s) for s in (sources or [])]
    if kaynak_metni:
        secili = []
        for h in tek:
            try:
                mt = h[0]
                etiket = f"{mt.get('book', '')} s.{mt.get('p0', '')}-{mt.get('p1', '')}"
            except Exception:
                continue
            if any(etiket and etiket in s for s in kaynak_metni):
                secili.append(h)
        if secili:
            tek = secili
    return kaynak_metinleri_r({"hits": tek})


def _kart_girdileri(kartlar, sinir: int = 2500) -> list:
    """Yakalanan graf bilgi kartlarını (cd, skor) / cd listesinden hakem kaynağına çevirir (ada göre tekil)."""
    out, gor = [], set()
    for item in kartlar or []:
        cd = item
        if isinstance(item, (list, tuple)) and len(item) == 2 and isinstance(item[0], dict):
            cd = item[0]
        elif isinstance(item, (list, tuple)) and item and isinstance(item[0], dict):
            cd = item[0]
        if not isinstance(cd, dict):
            continue
        ad = str(cd.get("name") or "").strip()
        if not ad or ad.lower() in gor:
            continue
        gor.add(ad.lower())
        out.append({"kaynak": f"G-kart: {ad} ({cd.get('type') or ''})",
                    "metin": str(cd.get("text") or "")[:sinir]})
    return out


def _gercek_ask(soru):
    """hybrid_ask.ask_hibrit'i çağırır; cevaba giren hits (kovan_cevap çağrısı), ilk tur
    hits'leri (retrieve_kovan) ve graf bilgi kartları (ask_kovan.retrieve_cards + ek_kartlar)
    sarmalanarak kaynak METİNLERİ yakalanır (hakem için: K chunk'ları + G-kartları)."""
    import hybrid_ask as ha
    cevap_hits, ilk_hits, kartlar = [], [], []
    orij_cevap = getattr(ha, "kovan_cevap", None)
    orij_ret = getattr(ha, "retrieve_kovan", None)
    ak = None
    orij_rc = None
    try:
        import ask_kovan as ak
        orij_rc = getattr(ak, "retrieve_cards", None)
    except Exception:
        ak = None
    if callable(orij_cevap):
        def _sarmal_cevap(*a, **k):
            try:
                h = a[1] if len(a) > 1 else k.get("hits")
                cevap_hits.extend(list(h or []))
                ek = a[3] if len(a) > 3 else k.get("ek_kartlar")
                if ek:
                    kartlar.extend(list(ek))
            except Exception:
                pass
            return orij_cevap(*a, **k)
        ha.kovan_cevap = _sarmal_cevap
    if callable(orij_ret):
        def _sarmal_ret(q):
            hits, sn = orij_ret(q)
            try:
                ilk_hits.extend(list(hits or []))
            except Exception:
                pass
            return hits, sn
        ha.retrieve_kovan = _sarmal_ret
    if ak is not None and callable(orij_rc):
        def _sarmal_rc(*a, **k):
            r_ = orij_rc(*a, **k)
            try:
                kartlar.extend(list(r_ or []))
            except Exception:
                pass
            return r_
        ak.retrieve_cards = _sarmal_rc
    try:
        r = ha.ask_hibrit(soru)
    finally:
        if callable(orij_cevap):
            ha.kovan_cevap = orij_cevap
        if callable(orij_ret):
            ha.retrieve_kovan = orij_ret
        if ak is not None and callable(orij_rc):
            ak.retrieve_cards = orij_rc
    r = dict(r or {})
    if not r.get("kaynak_metinleri"):
        if r.get("hits"):
            r["kaynak_metinleri"] = kaynak_metinleri_r({"hits": r.get("hits")})
        elif cevap_hits:
            r["kaynak_metinleri"] = _kaynak_metinleri_sec(cevap_hits, r.get("sources"))
        elif ilk_hits:
            r["kaynak_metinleri"] = _kaynak_metinleri_sec(ilk_hits, r.get("sources"))
    kg = _kart_girdileri(kartlar)
    if kg:
        mevcut = [k for k in (r.get("kaynak_metinleri") or [])
                  if not str(k.get("kaynak", "")).startswith("G-kart:")]
        r["kaynak_metinleri"] = mevcut + kg
    return r


def _etkin_esik():
    try:
        import hybrid_ask as ha
        return ha.etkin_esik()
    except Exception:
        return None


def _varsayilan_hakem(model=None, istem=None):
    def _f(q, cevap_metni, kaynak_metinleri):
        return hp.puanla(q["soru"], cevap_metni, kaynak_metinleri, model=model, istem=istem)
    return _f


def _ilerleme(row, i, n) -> None:
    p = row["puan"]
    ek = ""
    if row["hata"]:
        ek = "HATA-LLM"
    elif row["tip"] == "cevaplanabilir":
        ek = "kaynak ✓" if p["dogru_kaynak"] else "kaynak ✗"
    else:
        ek = "ret ✓" if p["dogru_ret"] else "UYDURMA"
    sad = "" if p["sadakat_01"] is None else f" sadakat={p['sadakat_01']:.2f}"
    print(f"[{i:02d}/{n}] {row['id']} {row['tip'][:5]} {ek}{sad} ({row['sure_sn']} sn) {row['soru'][:60]}",
          flush=True)


def main(argv=None, ask_fn=None, hakem_fn=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="KOVAN sınav seti ölçücüsü (H6): doğru kaynak + sadakat + doğru ret")
    ap.add_argument("--questions", default=None,
                    help=f"soru YAML yolu (varsayılan: eval/{SINAV_DOSYA_ADI})")
    ap.add_argument("--out", default=None, help="JSON çıktı (varsayılan: <space>/outputs/testler/sinav_eval_<ts>.json)")
    ap.add_argument("--md", default=None, help="Markdown rapor (varsayılan: JSON ile aynı ad, .md)")
    ap.add_argument("--limit", type=int, default=None, help="ilk N soru (hızlı deneme; --out verin)")
    ap.add_argument("--hakem-yok", action="store_true", help="hakem (sadakat) puanını atla")
    ap.add_argument("--model", default=None, help=f"hakem model etiketi ({hp.HAKEM_MODEL_ENV})")
    ap.add_argument("--istem", default=None, help=f"hakem istemi: standart | denetci ({hp.HAKEM_ISTEM_ENV})")
    a = ap.parse_args(argv)

    yol = Path(a.questions) if a.questions else varsayilan_sinav_yolu()
    if yol.name.lower() == AYAR_DOSYA_ADI:
        ap.error("ayar_seti.yaml eşik ayarı içindir; sınav ölçümü için sinav_seti.yaml kullanın")
    if a.limit is not None and a.out is None:
        ap.error("kısmi koşu (--limit) varsayılan çıktı dosyasını ezmez; --out verin")
    try:
        qs = sorulari_yukle(yol)
    except Exception as e:  # noqa: BLE001
        ap.error(f"sınav seti okunamadı ({yol}): {e}")

    ts = time.strftime("%Y%m%d_%H%M%S")
    out_json = Path(a.out) if a.out else OUTD / f"sinav_eval_{ts}.json"
    out_md = Path(a.md) if a.md else out_json.with_suffix(".md")
    ask = ask_fn or _gercek_ask
    hakem = None if a.hakem_yok else (hakem_fn or _varsayilan_hakem(a.model, a.istem))
    esik = _etkin_esik()
    hakem_model = None
    if hakem is not None:
        try:
            hakem_model = hp.HakemLLM(model=a.model, istem=a.istem).etiket
        except Exception:
            hakem_model = a.model or "hakem"
    print(f"sinav_eval: {len(qs)} soru ({sum(1 for q in qs if q['tip'] == 'cevaplanabilir')} cevaplanabilir + "
          f"{sum(1 for q in qs if q['tip'] == 'cevapsiz')} cevapsiz) · esik={esik} · hakem={'yok' if hakem is None else hakem_model}",
          flush=True)
    rows = sinav_kos(qs, ask, hakem, limit=a.limit, ilerleme=_ilerleme)
    sonuc = sonuc_kur(rows, yol, esik=esik, hakem_model=hakem_model)
    oj, om = rapor_yaz(sonuc, out_json, out_md)
    o = sonuc["ozet"]
    print(f"OZET: dogru kaynak {o['dogru_kaynak']}/{o['cevaplanabilir']} ({o['dogru_kaynak_orani']}) · "
          f"sadakat 0-1 ort {o['sadakat_ortalama_01']} ({o['sadakat_degerlendirilen']} degerlendirme) · "
          f"dogru ret {o['dogru_ret']}/{o['cevapsiz']} ({o['dogru_ret_orani']}) · "
          f"HATA-LLM {o['hata_sayisi']} · uydurma {o['uydurma_sayisi']} · sadakatsiz {o['sadakatsiz_sayisi']}",
          flush=True)
    print("JSON:", oj, flush=True)
    print("MD  :", om, flush=True)
    return 0 if o["hata_sayisi"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

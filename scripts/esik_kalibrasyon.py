# -*- coding: utf-8 -*-
"""KOVAN — Hibrit yonlendirici rr esigi otomatik kalibrasyonu (retrieval-only).

Amac
----
hybrid_ask.ask_hibrit yonlendirmesi `best_rr >= esik` ise KOVAN-native, degilse
LightRAG-fallback yapar; esik uzun sure elle RR_ESIK = 0.15 idi. Bu script esigi
veriye dayali kalibre eder:

  1) ALAN ICI (gold): <space>/eval/questions.yaml (30 soru). Onceki eval
     (<space>/outputs/testler/hibrit_eval.md) tablosuna gore "native'e dusmesi
     beklenen" (KOVAN-native) ve "fallback ile cevaplanmasi beklenen"
     (LightRAG-fallback/RED; orn. ac002 rr~0.06) olarak ayrilir.
  2) ALAN DISI (OOD): sabit OOD_LIST (asagida; genel kultur + aero-control'e
     komsu ama korpusta karsiligi olmayan sorular).
  3) Her sorgu icin yalnizca ask_kovan.retrieve(q) cagrilir (bge-m3 + bge-reranker;
     LLM/LightRAG YOK); en iyi rr = hits[0][1].
  4) Saf fonksiyon oneri_hesapla() iki dagilimi ayiran esigi ve guvenli araligi
     hesaplar (deterministik; ayni rr girdileri -> ayni oneri).
  5) Cikti: <space>/outputs/logs/esik_kalibrasyon.json; hybrid_ask.etkin_esik()
     bu dosyadaki `onerilen_esik`i okur (KOVAN_RR_ESIK env onceliklidir).

Karar kurali (oneri_hesapla)
----------------------------
- native_beklenen rr listesi ile OOD rr listesi karsilastirilir:
    max_ood < min_native  -> guvenli_aralik = [max_ood, min_native]
                             (max_ood < t <= min_native: tum native-beklenen
                              sorular native, tum OOD fallback)
    max_ood >= min_native -> dagilimlar ortusur; guvenli aralik YOK (uyari).
- onerilen_esik: guvenli aralikta geometrik orta sqrt(max_ood * min_native)
  (max_ood <= 0 ise aritmetik orta); 2 ondaliga yuvarlanir ve araliga kirpilir.
- fallback_beklenen sorular (orn. ac002) ayrim disidir; onerilen esigin ustunde
  kalirlarsa uyari uretilir (tasarim geregi fallback'te kalmali).

Not: "roket motoru itki denklemi" gibi komsu bir soru OOD listesine KONMADI —
korpus introduction-to-flight §9.9 "The Rocket Equation" iceriyor (kapsam ici).

Soru seti (H6 — ayar / sinav ayrimi)
------------------------------------
Varsayilan soru dosyasi `eval/ayar_seti.yaml`'dir (<space>/eval ya da depo koku eval/).
  - `tip: cevaplanabilir` -> in-domain (native'e dusmesi beklenen) sorular
  - `tip: cevapsiz`        -> konuya yakin OOD sorular (dosyada varsa OOD_LIST kullanilmaz)
Eski `eval/questions.yaml` (30 soru) yalniz gerileme testidir; `--questions` ile acikca verilebilir
(o dosyada `tip` alanlari konu turudur, hepsi in-domain sayilir ve OOD_LIST kullanilir).
`eval/sinav_seti.yaml` (olcum seti) esik ayarinda KULLANILMAZ; bu betik onu reddeder.

Kullanim
--------
  py esik_kalibrasyon.py                         (tam kosu; GPU; ~3-5 dk)
  py esik_kalibrasyon.py --petek difuzyon-modelleri   (hedef petek; D36: her petek ayrı eşik)
  py esik_kalibrasyon.py --limit 5 --out x.json  (hizli deneme: ilk 5 + ilk 5)
  py esik_kalibrasyon.py --queries "soru" --out x.json
  py esik_kalibrasyon.py --md rapor.md           (JSON + markdown ozet)
  py esik_kalibrasyon.py --questions eval/questions.yaml --out x.json
"""
import argparse
import json
import math
import re
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root()
OUT_VARSAYILAN = ROOT / "outputs" / "logs" / "esik_kalibrasyon.json"
EVAL_MD_VARSAYILAN = ROOT / "outputs" / "testler" / "hibrit_eval.md"
AYAR_DOSYA_ADI = "ayar_seti.yaml"
SINAV_DOSYA_ADI = "sinav_seti.yaml"
REPO_KOK = Path(__file__).resolve().parent.parent


def varsayilan_sorular_yolu(ad=AYAR_DOSYA_ADI, root=None):
    """Ayar seti yolu: <space>/eval/<ad> varsa o, yoksa <depo>/eval/<ad> (yoksa space yolu)."""
    kok = Path(root) if root is not None else ROOT
    for cand in (kok / "eval" / ad, REPO_KOK / "eval" / ad):
        if cand.is_file():
            return cand
    return kok / "eval" / ad


SORULAR_VARSAYILAN = varsayilan_sorular_yolu()  # eval/ayar_seti.yaml (H6)

MEVCUT_ESIK = 0.15
KABUL_ARALIGI = (0.02, 0.50)  # hybrid_ask.RR_ESIK_ARALIK ile ayni
NATIVE_MOTOR = "KOVAN-native"
FALLBACK_BEKLEYEN_VARSAYILAN = ("ac002",)  # hibrit_eval.md yoksa/eksikse

# Alan disi (OOD) sabit sorgu listesi: (kategori, soru).
# Gerekce: asagidaki kategoriler aero-control korpusu (ucak/helikopter/control/
# seyir-fuze dinamigi) disinda; "komsu" sorular korpusta karsiligi olmayan
# muhendislik konulari (denizalti kavitasyonu, ruzgar turbini, gokdelen ruzgar yuku).
OOD_LIST = [
    # stres testinden (Temp/ivmex/stres_sonuc.json: alan_disi, alakasiz_kisa)
    ("genel", "Fransız İhtilali'nin nedenleri nelerdir?"),
    ("genel", "hava nasıl?"),
    # tarih
    ("tarih", "Osmanlı İmparatorluğu ne zaman kuruldu?"),
    ("tarih", "İkinci Dünya Savaşı ne zaman başladı?"),
    ("tarih", "İstanbul'un fethi hangi yılda gerçekleşti?"),
    # cografya
    ("cografya", "Türkiye'nin en yüksek dağı hangisidir?"),
    ("cografya", "Amazon Nehri hangi kıtadadır?"),
    ("cografya", "Dünyanın en büyük okyanusu hangisidir?"),
    # yemek
    ("yemek", "Mercimek çorbası nasıl yapılır?"),
    ("yemek", "Baklava hamuru nasıl hazırlanır?"),
    # spor
    ("spor", "Futbolda ofsayt kuralı nedir?"),
    ("spor", "Basketbolda üç saniye kuralı nedir?"),
    # ekonomi
    ("ekonomi", "Borsa nedir?"),
    ("ekonomi", "Enflasyon ile faiz arasındaki ilişki nedir?"),
    # hukuk
    ("hukuk", "Kira sözleşmesi nasıl feshedilir?"),
    ("hukuk", "Miras hukukunda saklı pay nedir?"),
    # genel kultur
    ("genel_kultur", "Rönesans nedir?"),
    ("genel_kultur", "Müzikte nota isimleri nelerdir?"),
    ("genel_kultur", "Suç ve Ceza romanının konusu nedir?"),
    # saglik / teknoloji / astronomi
    ("saglik", "Grip nasıl geçer?"),
    ("teknoloji", "Python'da liste ile demet arasındaki fark nedir?"),
    ("astronomi", "Güneş Sistemi'ndeki gezegenler hangileridir?"),
    # komsu ama kapsam disi (aero-control korpusunda karsiligi yok)
    ("komsu", "Denizaltı pervanesi kavitasyonu nedir?"),
    ("komsu", "Rüzgar türbini kanatlarının aerodinamik tasarımı nasıl yapılır?"),
    ("komsu", "Gökdelenlerde rüzgar yükü nasıl hesaplanır?"),
]


# --------------------------------------------------------------------------- #
# Saf yardimcilar + oneri hesabi (model/GPU GEREKTIRMEZ; testler bunu kullanir)
# --------------------------------------------------------------------------- #
def _y4(x):
    return round(float(x), 4)


def _yuzdelik(vals, q):
    """Sirali listede lineer interpolasyonlu yuzdelik (numpy 'linear' yontemi)."""
    s = sorted(vals)
    if not s:
        return None
    if len(s) == 1:
        return _y4(s[0])
    k = (len(s) - 1) * q
    lo, hi = int(math.floor(k)), int(math.ceil(k))
    return _y4(s[lo] + (s[hi] - s[lo]) * (k - lo))


def _ozet(vals):
    """rr listesi -> {"n","min","p5","medyan","p95","max"} (4 ondalik)."""
    v = sorted(_y4(x) for x in vals)
    if not v:
        return {"n": 0, "min": None, "p5": None, "medyan": None, "p95": None, "max": None}
    return {"n": len(v), "min": v[0], "p5": _yuzdelik(v, 0.05),
            "medyan": _yuzdelik(v, 0.5), "p95": _yuzdelik(v, 0.95), "max": v[-1]}


def _esik_yuvarla(ham, alt, ust):
    """ham -> 2 ondalik; max_ood < t <= min_native araliginda kalacak sekilde kirp."""
    t = round(ham, 2)
    if t <= alt:
        # alt'in ustundeki ilk 0.01 adimi
        t = round(math.floor(alt * 100 + 1e-9) / 100.0 + 0.01, 2)
    if t > ust:
        t = round(math.floor(ust * 100 + 1e-9) / 100.0, 2)
    if not (t > alt and t <= ust):
        t = _y4(ham)  # cok dar aralik: ham degeri 4 ondalikla koru
    return t


def oneri_hesapla(native_rr, ood_rr, fallback_rr=(), mevcut_esik=MEVCUT_ESIK,
                  kabul_araligi=KABUL_ARALIGI):
    """Saf fonksiyon: rr dagilimlarindan esik onerisi + guvenli aralik.

    native_rr: alan ici "native'e dusmesi beklenen" sorularin en iyi rr listesi
    ood_rr   : alan disi sorularin en iyi rr listesi
    fallback_rr: alan ici "fallback beklenen" sorular (orn. ac002); ayrim disi,
                 yalnizca uyari icin kontrol edilir.
    Donus: {onerilen_esik, guvenli_aralik, guvenli, max_ood, min_native,
            native{...}, ood{...}, fallback_beklenen{...}, uyarilar, karar}
    Deterministik: girdiler 4 ondaliga yuvarlanir; ayni girdi -> ayni sonuc.
    """
    nat = sorted(_y4(x) for x in native_rr)
    ood = sorted(_y4(x) for x in ood_rr)
    fb = sorted(_y4(x) for x in fallback_rr)
    uyarilar = []
    nat_ozet, ood_ozet, fb_ozet = _ozet(nat), _ozet(ood), _ozet(fb)

    if not nat or not ood:
        uyarilar.append("yetersiz veri: hem native_beklenen hem OOD rr listesi gerekli")
        return {
            "onerilen_esik": None, "guvenli_aralik": [], "guvenli": False,
            "max_ood": ood_ozet["max"], "min_native": nat_ozet["min"],
            "native": nat_ozet, "ood": ood_ozet, "fallback_beklenen": fb_ozet,
            "uyarilar": uyarilar,
            "karar": "HESAPLANAMADI — yetersiz veri (guvenli aralik yok; mevcut esik korunur)",
        }

    max_ood, min_nat = ood_ozet["max"], nat_ozet["min"]
    guvenli = max_ood < min_nat
    onerilen, aralik = None, []

    if guvenli:
        aralik = [max_ood, min_nat]
        ham = math.sqrt(max_ood * min_nat) if max_ood > 0 and min_nat > 0 else (max_ood + min_nat) / 2.0
        onerilen = _esik_yuvarla(ham, max_ood, min_nat)
        if not (kabul_araligi[0] <= onerilen <= kabul_araligi[1]):
            uyarilar.append(
                f"onerilen esik {onerilen} kabul araligi {list(kabul_araligi)} disinda")
        ustte = [x for x in fb if x >= onerilen]
        if ustte:
            uyarilar.append(
                f"fallback_beklenen {len(ustte)} soru onerilen esik {onerilen} ustunde "
                f"(native'e duser): {ustte}")
        karar = (
            f"Guvenli aralik (max_ood={max_ood:.4f}, min_native={min_nat:.4f}] icinde "
            f"geometrik orta onerilen_esik={onerilen:g}. Bu esikte native_beklenen "
            f"{sum(1 for x in nat if x >= onerilen)}/{len(nat)} native, OOD "
            f"{sum(1 for x in ood if x < onerilen)}/{len(ood)} fallback."
        )
    else:
        uyarilar.append(
            f"dagilimlar ortusuyor: max_ood={max_ood:.4f} >= min_native={min_nat:.4f}; "
            "guvenli aralik bos")
        yuksek_ood = [x for x in ood if x >= min_nat]
        if yuksek_ood:
            uyarilar.append(f"native araligina giren OOD rr degerleri: {yuksek_ood}")
        karar = (
            f"DAGILIMLAR ORTUSUYOR (max_ood={max_ood:.4f} >= min_native={min_nat:.4f}): "
            "guvenli esik yok; onerilen_esik=null (hybrid_ask varsayilan esige duser)."
        )

    return {
        "onerilen_esik": onerilen,
        "guvenli_aralik": aralik,
        "guvenli": guvenli,
        "max_ood": max_ood,
        "min_native": min_nat,
        "native": nat_ozet,
        "ood": ood_ozet,
        "fallback_beklenen": fb_ozet,
        "uyarilar": uyarilar,
        "karar": karar,
    }


def siniflandir(esik, native_rr, ood_rr, fallback_rr=()):
    """Bir esikte yonlendirme sayilari (rr >= esik -> native)."""
    def _say(xs, k):
        return sum(1 for x in xs if k(_y4(x)))
    return {
        "esik": esik,
        "in_domain_native": _say(native_rr, lambda x: x >= esik) + _say(fallback_rr, lambda x: x >= esik),
        "in_domain_fallback": _say(native_rr, lambda x: x < esik) + _say(fallback_rr, lambda x: x < esik),
        "native_beklenen_native": _say(native_rr, lambda x: x >= esik),
        "native_beklenen_fallback": _say(native_rr, lambda x: x < esik),
        "fallback_beklenen_native": _say(fallback_rr, lambda x: x >= esik),
        "fallback_beklenen_fallback": _say(fallback_rr, lambda x: x < esik),
        "ood_fallback": _say(ood_rr, lambda x: x < esik),
        "ood_native": _say(ood_rr, lambda x: x >= esik),
    }


# --------------------------------------------------------------------------- #
# Girdi setleri (soru seti + onceki eval motorlari)
# --------------------------------------------------------------------------- #
def sorulari_yukle(yol=None):
    """Soru YAML'i -> [{"id","soru","tip","kategori"}] (sirali).

    tip: "cevapsiz" ise OOD sorusu; diger tum degerler (cevaplanabilir, detay, tematik...)
    in-domain sayilir. Boylece eski questions.yaml (tip=konu turu) ile de calisir.
    """
    import yaml
    p = Path(yol) if yol else varsayilan_sorular_yolu()
    qs = yaml.safe_load(open(p, encoding="utf-8"))
    out = []
    for q in qs:
        tip = str(q.get("tip") or "cevaplanabilir").strip().lower()
        out.append({"id": str(q["id"]), "soru": str(q["soru"]),
                    "tip": "cevapsiz" if tip in ("cevapsiz", "ood", "cevapsız") else "cevaplanabilir",
                    "kategori": str(q.get("kategori") or "")})
    return out


def onceki_motorlar(eval_md=None):
    """hibrit_eval.md tablosundan {id: motor} (orn. ac002 -> LightRAG-fallback)."""
    p = Path(eval_md) if eval_md else EVAL_MD_VARSAYILAN
    out = {}
    try:
        txt = p.read_text(encoding="utf-8")
    except OSError:
        return out
    for ln in txt.splitlines():
        s = ln.strip()
        if not s.startswith("| ["):
            continue
        cols = [c.strip() for c in s.strip("|").split("|")]
        if len(cols) < 2:
            continue
        m = re.match(r"^\[([^\]]+)\]", cols[0])
        if m:
            out[m.group(1).strip()] = cols[1]
    return out


# --------------------------------------------------------------------------- #
# Olcum (GPU; yalnizca retrieval) + sonuc kurma + rapor
# --------------------------------------------------------------------------- #
def _kaynak_str(mt):
    if not isinstance(mt, dict):
        return ""
    b = str(mt.get("book", ""))
    return f"{b} s.{mt['p0']}-{mt['p1']}" if mt.get("p0") else b


def olc(sorgular):
    """[(etiket, kategori, soru)] -> [{"etiket","kategori","soru","rr","ilk_kaynak"}].

    Yalnizca ask_kovan.retrieve (bge-m3 + bge-reranker); LLM/LightRAG cagrilmaz.
    """
    import ask_kovan as ak
    out = []
    t_bas = time.time()
    for i, (etiket, kategori, soru) in enumerate(sorgular, 1):
        t0 = time.time()
        hits = ak.retrieve(soru)
        sure = time.time() - t0
        if hits:
            mt, sc = hits[0]
            rr, ilk = _y4(sc), _kaynak_str(mt)
        else:
            rr, ilk = 0.0, ""
        out.append({"etiket": etiket, "kategori": kategori, "soru": soru,
                    "rr": rr, "ilk_kaynak": ilk})
        print(f"[{i:02d}/{len(sorgular)}] {etiket:8s} rr={rr:.4f} ({sure:.1f} sn) {soru[:64]}",
              flush=True)
    print(f"olcum bitti: {len(sorgular)} sorgu, {time.time() - t_bas:.1f} sn", flush=True)
    return out


def sonuc_uret(in_rows, ood_rows, mevcut_esik=MEVCUT_ESIK, space=None):
    """Olculen satirlardan kalibrasyon JSON sozlugu kurar (deterministik)."""
    native_rr = [r["rr"] for r in in_rows if r["grup"] == "native_beklenen"]
    fb_rr = [r["rr"] for r in in_rows if r["grup"] == "fallback_beklenen"]
    ood_rr = [r["rr"] for r in ood_rows]

    oneri = oneri_hesapla(native_rr, ood_rr, fb_rr, mevcut_esik=mevcut_esik)
    t = oneri["onerilen_esik"]
    mevcut_sinif = siniflandir(mevcut_esik, native_rr, ood_rr, fb_rr)
    onerilen_sinif = siniflandir(t, native_rr, ood_rr, fb_rr) if t is not None else None
    degisir = None
    if onerilen_sinif is not None:
        degisir = any(mevcut_sinif[k] != onerilen_sinif[k] for k in (
            "native_beklenen_native", "fallback_beklenen_native", "ood_native"))
        karar = oneri["karar"] + (
            f" Mevcut {mevcut_esik:g} esigi ile yonlendirme "
            f"{'DEGISIR' if degisir else 'AYNI'}.")
    else:
        karar = oneri["karar"]

    nat_ozet = oneri["native"]
    in_domain = {
        "n": len(in_rows),
        "native_beklenen": native_rr,
        "fallback_beklenen": fb_rr,
        "min": nat_ozet["min"],
        "p5": nat_ozet["p5"],
        "medyan": nat_ozet["medyan"],
        "max": nat_ozet["max"],
        "fallback_min": min(fb_rr) if fb_rr else None,
        "fallback_max": max(fb_rr) if fb_rr else None,
        "kaynak": "eval/ayar_seti.yaml (tip: cevaplanabilir) + onceki motor grubu (hibrit_eval.md)",
        "sorular": [
            {"id": r["id"], "soru": r["soru"], "onceki_motor": r["onceki_motor"],
             "grup": r["grup"], "rr": _y4(r["rr"]), "ilk_kaynak": r.get("ilk_kaynak", "")}
            for r in in_rows
        ],
    }
    ood_ozet = oneri["ood"]
    ood = {
        "n": len(ood_rows),
        "min": ood_ozet["min"],
        "medyan": ood_ozet["medyan"],
        "p95": ood_ozet["p95"],
        "max": ood_ozet["max"],
        "sorgular": [
            {"kategori": r.get("kategori", ""), "soru": r["soru"], "rr": _y4(r["rr"]),
             "ilk_kaynak": r.get("ilk_kaynak", "")}
            for r in ood_rows
        ],
    }
    return {
        "baslik": "KOVAN hibrit yonlendirici rr esigi otomatik kalibrasyonu "
                  "(retrieval-only: bge-m3 + bge-reranker-v2-m3; LLM yok)",
        "tarih": date.today().isoformat(),
        "space": space or str(ROOT),
        "mevcut_esik": mevcut_esik,
        "onerilen_esik": t,
        "guvenli_aralik": oneri["guvenli_aralik"],
        "guvenli_aralik_kural": "max_ood < esik <= min_native (alt= max_ood disarida, ust= min_native dahil)",
        "kabul_araligi": list(KABUL_ARALIGI),
        "guvenli": oneri["guvenli"],
        "max_ood": oneri["max_ood"],
        "min_native": oneri["min_native"],
        "uyarilar": oneri["uyarilar"],
        "karar": karar,
        "in_domain": in_domain,
        "ood": ood,
        "mevcut_esik_analizi": mevcut_sinif,
        "onerilen_esik_analizi": onerilen_sinif,
        "yonlendirme_degisir_mi": degisir,
    }


def ozet_metni(s):
    """Kisa stdout ozeti."""
    ind, ood = s["in_domain"], s["ood"]
    L = ["", "=== KALIBRASYON OZETI ===",
         f"tarih: {s['tarih']} · space: {s['space']}",
         f"in-domain native-beklenen (n={len(ind['native_beklenen'])}): "
         f"min={ind['min']} p5={ind['p5']} medyan={ind['medyan']} max={ind['max']}",
         f"in-domain fallback-beklenen (n={len(ind['fallback_beklenen'])}): "
         f"rr={ind['fallback_beklenen']}",
         f"OOD (n={ood['n']}): min={ood['min']} medyan={ood['medyan']} "
         f"p95={ood['p95']} max={ood['max']}",
         f"guvenli_aralik: {s['guvenli_aralik']} · onerilen_esik: {s['onerilen_esik']} "
         f"· mevcut_esik: {s['mevcut_esik']}"]
    m, o = s["mevcut_esik_analizi"], s["onerilen_esik_analizi"]
    L.append(f"mevcut {m['esik']:g}: in-domain native {m['in_domain_native']}/{ind['n']} · "
             f"fallback {m['in_domain_fallback']}/{ind['n']} · OOD fallback "
             f"{m['ood_fallback']}/{ood['n']} · OOD native {m['ood_native']}")
    if o is not None:
        L.append(f"onerilen {o['esik']:g}: in-domain native {o['in_domain_native']}/{ind['n']} · "
                 f"fallback {o['in_domain_fallback']}/{ind['n']} · OOD fallback "
                 f"{o['ood_fallback']}/{ood['n']} · OOD native {o['ood_native']}")
    L.append(f"yonlendirme degisir mi: {s['yonlendirme_degisir_mi']}")
    for u in s["uyarilar"]:
        L.append(f"UYARI: {u}")
    L.append(f"karar: {s['karar']}")
    return "\n".join(L)


def markdown_rapor(s):
    """Kalibrasyon sozlugunden markdown rapor (docs/esik_kalibrasyon.md govdesi)."""
    ind, ood = s["in_domain"], s["ood"]
    L = [f"# Hibrit Yönlendirici rr Eşiği Kalibrasyonu — {s['tarih']}", "",
         f"> {s['baslik']}", "",
         f"- Space: `{s['space']}`",
         f"- Mevcut eşik: **{s['mevcut_esik']:g}** · Önerilen eşik: **{s['onerilen_esik']}** · "
         f"Güvenli aralık: **{s['guvenli_aralik']}** ({s['guvenli_aralik_kural']})",
         f"- Karar: {s['karar']}", ""]
    if s["uyarilar"]:
        L += ["**Uyarılar:**"] + [f"- {u}" for u in s["uyarilar"]] + [""]
    L += ["## Özet dağılımlar", "",
          "| Küme | n | min | p5 | medyan | p95 | max |", "|---|---|---|---|---|---|---|"]
    L.append(f"| in-domain native-beklenen | {len(ind['native_beklenen'])} | {ind['min']} | "
             f"{ind['p5']} | {ind['medyan']} | - | {ind['max']} |")
    if ind["fallback_beklenen"]:
        L.append(f"| in-domain fallback-beklenen | {len(ind['fallback_beklenen'])} | "
                 f"{ind['fallback_min']} | - | - | - | {ind['fallback_max']} |")
    L.append(f"| OOD | {ood['n']} | {ood['min']} | - | {ood['medyan']} | {ood['p95']} | {ood['max']} |")
    L += ["", "## Eşik karşılaştırması", "",
          "| Eşik | in-domain native | in-domain fallback | OOD fallback | OOD native |",
          "|---|---|---|---|---|"]
    for ad, a in (("mevcut", s["mevcut_esik_analizi"]), ("önerilen", s["onerilen_esik_analizi"])):
        if a is None:
            continue
        L.append(f"| {ad} {a['esik']:g} | {a['in_domain_native']}/{ind['n']} | "
                 f"{a['in_domain_fallback']}/{ind['n']} | {a['ood_fallback']}/{ood['n']} | "
                 f"{a['ood_native']}/{ood['n']} |")
    L += ["", f"## Alan içi sorular ({s.get('sorular_dosyasi', 'ayar_seti.yaml')})", "",
          "| id | Soru | Önceki motor | Grup | rr | İlk kaynak |", "|---|---|---|---|---|---|"]
    for r in ind["sorular"]:
        q = r["soru"].replace("|", "/")[:70]
        L.append(f"| {r['id']} | {q} | {r['onceki_motor']} | {r['grup']} | {r['rr']:.4f} | "
                 f"{r['ilk_kaynak']} |")
    L += ["", "## Alan dışı (OOD) sorular", "",
          "| # | Kategori | Soru | rr | İlk kaynak |", "|---|---|---|---|---|"]
    for i, r in enumerate(ood["sorgular"], 1):
        q = r["soru"].replace("|", "/")
        L.append(f"| {i} | {r['kategori']} | {q} | {r['rr']:.4f} | {r['ilk_kaynak']} |")
    return "\n".join(L) + "\n"


def _argv_petek(argv):
    """argv içinden --petek/--space değerini bulur (argparse öncesi; None: verilmemiş)."""
    argv = list(argv or [])
    deger = None
    for i, a in enumerate(argv):
        if a in ("--petek", "--space") and i + 1 < len(argv):
            deger = argv[i + 1]
        elif a.startswith("--petek=") or a.startswith("--space="):
            deger = a.split("=", 1)[1]
    return deger


def petek_ayarla(argv=None):
    """--petek/--space: KOVAN_SPACE'i ayarlar ve modül ROOT/varsayılan yollarını günceller.

    ask_kovan/hybrid_ask bu betikte tembel import edilir; env importtan önce set edilirse onlar da
    aynı peteği kullanır (D36: her petek kendi ayar/sınav seti ve eşiğiyle kalibre edilir).
    Dönen: seçilen petek Path ya da None (--petek verilmedi → değişiklik yok).
    """
    global ROOT, OUT_VARSAYILAN, EVAL_MD_VARSAYILAN, SORULAR_VARSAYILAN
    deger = _argv_petek(sys.argv[1:] if argv is None else argv)
    if not deger:
        return None
    import os
    petek = kp.space_root(str(deger)).resolve()
    os.environ["KOVAN_SPACE"] = str(petek)
    ROOT = petek
    OUT_VARSAYILAN = petek / "outputs" / "logs" / "esik_kalibrasyon.json"
    EVAL_MD_VARSAYILAN = petek / "outputs" / "testler" / "hibrit_eval.md"
    SORULAR_VARSAYILAN = varsayilan_sorular_yolu()
    return petek


def main(argv=None):
    petek_ayarla(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(description="KOVAN hibrit yonlendirici rr esigi otomatik kalibrasyonu")
    ap.add_argument("--petek", "--space", dest="petek", default=None,
                    help="hedef petek (ad ya da klasör yolu; varsayılan: KOVAN_SPACE / kovan_paths.space_root); "
                         "eşik ve ayar seti bu peteğe göre belirlenir")
    ap.add_argument("--out", default=None, help=f"JSON cikti (varsayilan: {OUT_VARSAYILAN})")
    ap.add_argument("--md", default=None, help="opsiyonel markdown rapor dosyasi")
    ap.add_argument("--limit", type=int, default=None,
                    help="hizli deneme: ilk N in-domain + ilk N OOD (--out zorunlu)")
    ap.add_argument("--queries", action="append", default=None,
                    help="sadece verilen sorgu(lar)i olc (tekrarlanabilir; --out zorunlu)")
    ap.add_argument("--questions", default=None,
                    help=f"soru YAML yolu (varsayilan: eval/{AYAR_DOSYA_ADI}; sinav seti reddedilir)")
    ap.add_argument("--eval-md", default=None, help="onceki hibrit_eval.md yolu")
    ap.add_argument("--mevcut-esik", type=float, default=MEVCUT_ESIK)
    args = ap.parse_args(argv)

    if (args.limit is not None or args.queries) and args.out is None:
        ap.error("kismi kosu (--limit/--queries) varsayilan kalibrasyon dosyasini ezmez; --out verin")

    out_yolu = Path(args.out) if args.out else OUT_VARSAYILAN

    soru_yolu = Path(args.questions) if args.questions else varsayilan_sorular_yolu()
    if soru_yolu.name.lower() == SINAV_DOSYA_ADI:
        ap.error("sinav_seti.yaml olcum setidir; esik ayarinda kullanilmaz (ayar_seti.yaml kullanin)")

    in_meta, ood_meta = [], []
    if args.queries:
        for i, q in enumerate(args.queries, 1):
            ood_meta.append({"etiket": f"ozel-{i:02d}", "kategori": "ozel", "soru": q})
    else:
        try:
            ham = sorulari_yukle(soru_yolu)
        except Exception as e:  # noqa: BLE001
            ap.error(f"soru seti okunamadi ({soru_yolu}): {e}")
        in_ham = [q for q in ham if q["tip"] != "cevapsiz"]
        ood_ham = [q for q in ham if q["tip"] == "cevapsiz"]
        if args.limit is not None:
            if args.limit < 1:
                ap.error("--limit >= 1 olmali")
            in_ham = in_ham[:args.limit]
            ood_ham = ood_ham[:args.limit]
        motorlar = onceki_motorlar(args.eval_md)
        for q in in_ham:
            motor = motorlar.get(q["id"])
            if motor is None:
                motor = "(varsayilan)"
                grup = ("fallback_beklenen" if q["id"] in FALLBACK_BEKLEYEN_VARSAYILAN
                        else "native_beklenen")
            else:
                grup = "native_beklenen" if motor == NATIVE_MOTOR else "fallback_beklenen"
            in_meta.append({**q, "onceki_motor": motor, "grup": grup})
        if ood_ham:
            # ayar setindeki tip: cevapsiz sorular OOD listesidir (OOD_LIST kullanilmaz)
            for i, q in enumerate(ood_ham, 1):
                ood_meta.append({"etiket": f"ood-{i:02d}", "kategori": q.get("kategori") or "ood",
                                 "soru": q["soru"]})
        else:
            ood_temel = OOD_LIST[:args.limit] if args.limit is not None else OOD_LIST
            for i, (kat, soru) in enumerate(ood_temel, 1):
                ood_meta.append({"etiket": f"ood-{i:02d}", "kategori": kat, "soru": soru})

    olc_liste = [(m["id"], "in-domain", m["soru"]) for m in in_meta]
    olc_liste += [(m["etiket"], "ood", m["soru"]) for m in ood_meta]
    print(f"kalibrasyon olcumu: {len(in_meta)} in-domain + {len(ood_meta)} OOD sorgu "
          f"(retrieval-only; model soguk yukleme ilk sorguda)", flush=True)
    ham = olc(olc_liste)
    by_id = {r["etiket"]: r for r in ham}

    in_rows = []
    for m in in_meta:
        r = by_id[m["id"]]
        in_rows.append({"id": m["id"], "soru": m["soru"], "onceki_motor": m["onceki_motor"],
                        "grup": m["grup"], "rr": r["rr"], "ilk_kaynak": r["ilk_kaynak"]})
    ood_rows = []
    for m in ood_meta:
        r = by_id[m["etiket"]]
        ood_rows.append({"kategori": m["kategori"], "soru": m["soru"],
                         "rr": r["rr"], "ilk_kaynak": r["ilk_kaynak"]})

    try:
        space = str(ROOT.resolve())
    except OSError:
        space = str(ROOT)
    sonuc = sonuc_uret(in_rows, ood_rows, mevcut_esik=args.mevcut_esik, space=space)
    sonuc["sorular_dosyasi"] = ("(ozel sorgular)" if args.queries else soru_yolu.name)
    sonuc["sinav_seti_kullanilmadi"] = True

    out_yolu.parent.mkdir(parents=True, exist_ok=True)
    out_yolu.write_text(json.dumps(sonuc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(ozet_metni(sonuc), flush=True)
    print("JSON:", out_yolu, flush=True)
    if args.md:
        md_yolu = Path(args.md)
        md_yolu.parent.mkdir(parents=True, exist_ok=True)
        md_yolu.write_text(markdown_rapor(sonuc), encoding="utf-8")
        print("MD:", md_yolu, flush=True)


if __name__ == "__main__":
    main()

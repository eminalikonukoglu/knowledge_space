#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KOVAN — taşınabilir paket arama arayüzü (BASLAT.bat'ın çalıştırdığı program).

İnternetsiz yerel arama:
  - Anlamsal arama [S#]: bge-m3 sorgu vektörü @ _all.npy + bge-reranker-v2-m3 ile yeniden sıralama
  - Kelime araması [L#]: SQLite FTS5 BM25 (lexical_indeks); Türkçe terimler mini TR→EN sözlüğüyle
    İngilizceye çevrilerek de aranır
Kimlik filtresi burada UYGULANMAZ: paket kapsamı zaten süzülmüştür (yerel kapsamda kişisel
eserler yerel aramada görünür; cevap üretimi ask_kovan/hybrid_ask içinde ayrıca filtreler).

KOVAN_LLM_API_KEY doluysa: hybrid_ask.ask_hibrit ile atıflı cevap üretilir (harici OpenAI-uyumlu
LLM; internet gerekir). Anahtar yokken yalnız yerel arama sonuçları gösterilir.

Kullanım:
  tasinabilir_ara.py [--tek "soru"] [--k 5] [--llm-yok]
  REPL komutları: :yardim, :kitaplar, :q (q / çık / exit / EOF da çıkış)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

_SCRIPT_DIZINI = Path(__file__).resolve().parent
if str(_SCRIPT_DIZINI) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIZINI))

import kovan_paths as kp  # noqa: E402

KISA_METIN_KAR = 240
CIKIS_KOMUTLARI = (":q", "q", ":quit", "quit", "exit", ":exit", ":çık", "çık", "cik", ":cik", "çıkış")

# Türkçe → İngilizce mini arama sözlüğü (anahtarlar space_explore.tokens fold çıktısı: ASCII, küçük harf)
TR_EN_KISA = {
    "ucak": "aircraft",
    "kararlilik": "stability",
    "kararli": "stable",
    "kontrol": "control",
    "denetim": "control",
    "kanat": "wing",
    "motor": "engine",
    "itki": "thrust",
    "agirlik": "weight",
    "denge": "trim",
    "gudum": "guidance",
    "fuze": "missile",
    "roket": "rocket",
    "helikopter": "helicopter",
    "insansiz": "unmanned",
    "hava": "air",
    "arac": "vehicle",
    "araci": "vehicle",
    "ucus": "flight",
    "dinamik": "dynamics",
    "titresim": "vibration",
    "yapi": "structure",
    "malzeme": "material",
    "kompozit": "composite",
    "optimizasyon": "optimization",
    "tahmin": "estimation",
    "kestirim": "estimation",
    "konum": "position",
    "hiz": "velocity",
    "hizi": "velocity",
    "ivme": "acceleration",
    "aci": "angle",
    "acisi": "angle",
    "moment": "moment",
    "basinc": "pressure",
    "sicaklik": "temperature",
    "akis": "flow",
    "turbulans": "turbulence",
    "surukleme": "drag",
    "surtunme": "drag",
    "direnc": "drag",
    "kaldirma": "lift",
    "aerodinamik": "aerodynamics",
    "sistem": "system",
    "model": "model",
    "filtre": "filter",
    "kalman": "kalman",
    "osilasyon": "oscillation",
    "salinim": "oscillation",
    "manevra": "maneuver",
    "seyir": "cruise",
    "rota": "trajectory",
    "yonelim": "orientation",
    "sensor": "sensor",
    "gomme": "embedded",
    "gurultu": "noise",
    "belirsizlik": "uncertainty",
    "kaos": "chaos",
}

_ONBELLEK = {}  # {(npy, meta): {"sig": (..), "E": mmap, "meta": [dict]}}
_KANAT_KURALLARI = {"k": "g", "p": "b", "t": "d"}


# =========================================================================== #
# Küçük yardımcılar
# =========================================================================== #
def sayi_bicim(n) -> str:
    try:
        return f"{int(n):,}".replace(",", ".")
    except Exception:
        return str(n)


def _tek_satir(metin, sinir: int = KISA_METIN_KAR) -> str:
    s = re.sub(r"\s+", " ", str(metin or "")).strip()
    if len(s) > sinir:
        return s[:sinir].rstrip() + "…"
    return s


def _sayfa_etiketi(meta: dict) -> str:
    p0 = meta.get("p0")
    p1 = meta.get("p1")
    if p0:
        try:
            return f"s.{int(p0)}-{int(p1) if p1 is not None else int(p0)}"
        except Exception:
            return f"s.{p0}-{p1}"
    return ""


def llm_anahtari() -> str:
    return (os.environ.get("KOVAN_LLM_API_KEY") or "").strip()


def llm_model_adi() -> str:
    return (os.environ.get("KOVAN_LLM_MODEL") or "").strip()


def cpu_hizli_mi() -> bool:
    """kovan_paths.cpu_hizli varsa onu kullan; yoksa (eski surum) True kabul et."""
    f = getattr(kp, "cpu_hizli", None)
    if callable(f):
        try:
            return bool(f())
        except Exception:
            return True
    return True


def _vektor_meta(vecdir: Path):
    """_all.npy (mmap) + _all.meta.jsonl (liste) — mtime/boyut değişmedikçe önbellekten."""
    import numpy as np
    npy_p = vecdir / "_all.npy"
    meta_p = vecdir / "_all.meta.jsonl"
    sig = (npy_p.stat().st_mtime_ns, npy_p.stat().st_size, meta_p.stat().st_mtime_ns, meta_p.stat().st_size)
    anahtar = (str(npy_p), str(meta_p))
    c = _ONBELLEK.get(anahtar)
    if c is not None and c.get("sig") == sig:
        return c["E"], c["meta"]
    E = np.load(npy_p, mmap_mode="r")
    meta = []
    with open(meta_p, encoding="utf-8") as f:
        for ln in f:
            if not ln.strip():
                continue
            try:
                meta.append(json.loads(ln))
            except Exception:
                meta.append({})
    if len(meta) != int(E.shape[0]):
        raise ValueError(
            f"_all.meta.jsonl satır sayısı ({len(meta)}) != _all.npy satır sayısı ({E.shape[0]}) — "
            f"paket/indeks tutarsız")
    _ONBELLEK[anahtar] = {"sig": sig, "E": E, "meta": meta}
    return E, meta


# =========================================================================== #
# Türkçe → İngilizce mini sözlük
# =========================================================================== #
def _tr_kok_eslesir(kelime: str, kok: str) -> bool:
    """Kaba Türkçe gövde eşleşmesi: tam kelime, kök öneki (>=4) veya k/p/t yumuşaması (k→g, p→b, t→d)."""
    if not kelime or not kok:
        return False
    if kelime == kok:
        return True
    if len(kok) < 4:
        return False
    if kelime.startswith(kok):
        return True
    if kok[-1] in _KANAT_KURALLARI and kelime.startswith(kok[:-1] + _KANAT_KURALLARI[kok[-1]]):
        return True
    return False


def _tr_tokenler(soru) -> list:
    try:
        import lexical_indeks as lx
        return lx._tokens(soru or "")
    except Exception:
        return re.findall(r"[^\W_]+", (soru or "").casefold())


def ceviri_terimleri_kisa(soru) -> list:
    """Sorgudaki Türkçe kelimelerden TR_EN_KISA ile İngilizce arama terimleri üretir."""
    out, gorulen = [], set()
    for kelime in _tr_tokenler(soru):
        for kok, ing in TR_EN_KISA.items():
            if _tr_kok_eslesir(kelime, kok):
                for t in str(ing).split():
                    if t and t not in gorulen:
                        gorulen.add(t)
                        out.append(t)
    return out


def arama_terimleri(soru) -> list:
    """FTS5 terimleri: sorgu tokenları (fold) + TR→EN sözlük çevirisi (tekrarsız, sıralı)."""
    out, gorulen = [], set()

    def ekle(t):
        t = str(t).strip().lower()
        if t and t not in gorulen:
            gorulen.add(t)
            out.append(t)

    for t in _tr_tokenler(soru):
        ekle(t)
    for t in ceviri_terimleri_kisa(soru):
        ekle(t)
    return out


# =========================================================================== #
# Arama fonksiyonları (modül düzeyinde; testlerde monkeypatch edilebilir)
# =========================================================================== #
def anlamsal_ara(soru, k: int = 5) -> list:
    """Vektör arama + reranker (kimlik filtresi YOK). Dönen: [(meta, rr_skor), ...] en iyi k."""
    import numpy as np
    import ask_kovan as ak
    k = max(1, int(k))
    space = kp.space_root()
    vecdir = space / "index" / "vector"
    E, meta = _vektor_meta(vecdir)
    n = int(E.shape[0])
    if n == 0 or not meta:
        return []
    # Etkileşimli konsolda ilk model yüklemesi uzun sürebilir (import + ağırlık): kullanıcıya haber ver.
    # (Testlerde/boru hattında stdout'a ek satır basmamak için yalnız gerçek terminalde.)
    if getattr(ak, "_MODEL_EMB_OBJ", None) is None and getattr(sys.stdout, "isatty", lambda: False)():
        print("  (ilk sorgu: modeller yükleniyor — CPU'da 1-2 dakika sürebilir…)", flush=True)
    m = ak.emb_model()
    qv = m.encode([soru], normalize_embeddings=True).astype(np.float32)[0]
    sims = np.asarray(E @ qv, dtype=np.float32).reshape(-1)
    if cpu_hizli_mi():
        cand = int(getattr(ak, "CAND_CPU_HIZLI", 12) or 12)
    else:
        cand = 24
    cand = min(n, max(k, cand))
    sira = np.argsort(-sims)[:cand]
    top = [int(i) for i in sira]
    rr = ak.rerank_model()
    metinler = [str(meta[i].get("text") or "") for i in top]
    puanlar = list(ak.rerank_puanla(rr, soru, metinler))
    j_sirali = sorted(range(len(top)), key=lambda j: -float(puanlar[j] if j < len(puanlar) else 0.0))
    return [(meta[top[j]], float(puanlar[j] if j < len(puanlar) else 0.0)) for j in j_sirali[:k]]


def kelime_ara(soru, k: int = 5) -> list:
    """FTS5 BM25 kelime araması (TR→EN mini sözlük destekli). Dönen: [(bm25, meta), ...]."""
    import lexical_indeks as lx
    k = max(1, int(k))
    terimler = arama_terimleri(soru)
    if not terimler:
        return []
    space = kp.space_root()
    db = lx.db_yolu(space)
    if not db.is_file():
        try:
            lx.kur(space, sessiz=True)
        except Exception:
            pass
    if not db.is_file():
        raise RuntimeError(f"kelime indeksi yok: {db} (lexical_indeks.kur başarısız)")
    try:
        r = lx.ara(space, terimler, k=k)
    except Exception:
        # bozuk/eski db: bir kez zorla yeniden kurup dene
        try:
            lx.kur(space, sessiz=True, zorla=True)
            r = lx.ara(space, terimler, k=k)
        except Exception as e:
            raise RuntimeError(f"kelime araması başarısız: {type(e).__name__}: {e}")
    out = []
    for skor, _idx, m in (r.get("top") or []):
        if not isinstance(m, dict):
            continue
        mt = {"book": m.get("book") or "", "p0": m.get("p0") or 0,
              "p1": m.get("p1") or 0, "text": m.get("text") or ""}
        if m.get("kind"):
            mt["kind"] = m["kind"]
        if m.get("loc"):
            mt["loc"] = m["loc"]
        out.append((float(skor), mt))
    out.sort(key=lambda x: -x[0])
    return out


# =========================================================================== #
# Sunum
# =========================================================================== #
def sonuc_satiri(meta: dict, etiket: str, skor_metni: str) -> str:
    parcalar = [str(meta.get("book") or "?")]
    sf = _sayfa_etiketi(meta)
    if sf:
        parcalar.append(sf)
    parcalar.append(skor_metni)
    return f"[{etiket}] " + " · ".join(parcalar) + "\n   " + _tek_satir(meta.get("text"))


def yerel_arama_metni(soru, k: int = 5) -> str:
    satirlar = [f"== {soru}", "", "Anlamsal arama:"]
    uyarilar = []
    try:
        sem = anlamsal_ara(soru, k=k)
    except Exception as e:
        sem = []
        uyarilar.append(f"uyarı: anlamsal arama yapılamadı: {type(e).__name__}: {e}")
    if sem:
        for i, (mt, sc) in enumerate(sem[:k], 1):
            satirlar.append(sonuc_satiri(mt, f"S{i}", f"skor {float(sc):.2f}"))
    else:
        satirlar.append("  sonuç bulunamadı — farklı kelimeler veya daha kısa bir soru deneyin.")
    satirlar += ["", "Kelime araması:"]
    try:
        lex = kelime_ara(soru, k=k)
    except Exception as e:
        lex = []
        uyarilar.append(f"uyarı: kelime araması yapılamadı: {e}")
    if lex:
        for i, (bm, mt) in enumerate(lex[:k], 1):
            satirlar.append(sonuc_satiri(mt, f"L{i}", f"bm25 {float(bm):.2f}"))
    else:
        satirlar.append("  sonuç bulunamadı — İngilizce anahtar kelime veya farklı terimler deneyin.")
    for u in uyarilar:
        satirlar.append(u)
    return "\n".join(satirlar)


def hibrit_sonuc_metni(sonuc) -> str:
    """hybrid_ask.ask_hibrit dönüşünü ekrana basılacak metne çevirir (HATA-LLM / ret / native)."""
    if not isinstance(sonuc, dict):
        return "hata: LLM yanıtı anlaşılamadı — yalnız yerel arama sonuçları yukarıda"
    motor = str(sonuc.get("motor") or "")
    etiket = str(sonuc.get("etiket") or "")
    hata = sonuc.get("hata")
    metin = str(sonuc.get("text") or "").strip()
    satirlar = []
    if etiket:
        satirlar.append(etiket)
    if motor == "HATA-LLM" or (motor.startswith("HATA") and hata):
        mesaj = str(hata or metin or "bilinmeyen hata")
        satirlar.append(f"LLM hatası: {mesaj} — yalnız yerel arama sonuçları yukarıda")
        return "\n".join(satirlar)
    if metin:
        satirlar.append(metin)
    kaynaklar = list(sonuc.get("sources") or [])
    satirlar.append("[Kaynaklar]")
    if kaynaklar:
        for s in kaynaklar:
            satirlar.append(f"  - {s}")
    else:
        satirlar.append(f"  - {sonuc.get('sources_note') or '(kaynak yok)'}")
    for uy in (sonuc.get("motor_uyari"), sonuc.get("uyari"), sonuc.get("lexical_uyari")):
        if uy:
            satirlar.append(str(uy))
    if motor == "KOVAN-ret" or sonuc.get("ret"):
        satirlar.append("(kaynak yetersiz — yerel arama sonuçları yukarıda)")
    return "\n".join(satirlar)


def llm_cevap_metni(soru) -> str:
    import hybrid_ask as ha
    sonuc = ha.ask_hibrit(soru, root=kp.space_root())
    return hibrit_sonuc_metni(sonuc)


def cevapla(soru, k: int = 5, llm=None) -> str:
    """Tek soru: önce yerel arama (anlamsal + kelime), sonra (anahtar varsa) atıflı LLM cevabı."""
    soru = str(soru or "").strip()
    satirlar = [yerel_arama_metni(soru, k=k)]
    if llm is None:
        llm = bool(llm_anahtari())
    if llm:
        satirlar.append("")
        if not llm_anahtari():
            satirlar.append("(LLM anahtarı yok — yalnız yerel arama; atıflı cevap için ayarlar.env'e "
                            "KOVAN_LLM_API_KEY yazın)")
        else:
            satirlar.append("--- Atıflı cevap (harici LLM) ---")
            try:
                satirlar.append(llm_cevap_metni(soru))
            except Exception as e:
                satirlar.append(f"hata: LLM cevabı alınamadı: {type(e).__name__}: {e} — "
                                f"yalnız yerel arama sonuçları yukarıda")
    return "\n".join(satirlar)


# =========================================================================== #
# Başlık, komutlar, kitaplar
# =========================================================================== #
def manifest_oku(space) -> dict:
    try:
        p = Path(space) / "manifest.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def mod_etiketi() -> str:
    try:
        if str(kp.device()) == "cuda":
            return "GPU (CUDA)"
    except Exception:
        pass
    return "CPU hızlı mod" if cpu_hizli_mi() else "CPU"


def llm_durum_metni() -> str:
    if llm_anahtari():
        return f"harici LLM: {llm_model_adi() or 'varsayılan model'}"
    return "LLM anahtarı yok — yalnız arama (atıflı cevap için ayarlar.env'e KOVAN_LLM_API_KEY yazın)"


def baslik_metni(space=None) -> str:
    space = Path(space) if space is not None else kp.space_root()
    man = manifest_oku(space)
    slug = str(man.get("slug") or space.name)
    baslik = str(man.get("title") or slug)
    counts = man.get("counts") if isinstance(man.get("counts"), dict) else {}
    eser = counts.get("books")
    chunk = counts.get("chunks")
    eser_s = sayi_bicim(eser) if eser is not None else "?"
    chunk_s = sayi_bicim(chunk) if chunk is not None else "?"
    return "\n".join([
        "=" * 64,
        f"KOVAN taşınabilir arama — {baslik} ({slug})",
        f"Eser: {eser_s} · Chunk: {chunk_s} · Mod: {mod_etiketi()}",
        f"LLM: {llm_durum_metni()}",
        "Soru yazın (:yardim, :kitaplar, :q)",
        "=" * 64,
    ])


def yardim_metni() -> str:
    return "\n".join([
        "Komutlar:",
        "  :yardim    — bu yardım metni",
        "  :kitaplar  — paketteki eserlerin listesi",
        "  :q         — çıkış (q, çık, exit de olur)",
        "Soru yazıp Enter'a basın; iki arama birlikte çalışır:",
        "  [S1], [S2] ... anlamsal arama (bge-m3 + bge-reranker-v2-m3; skor = reranker skoru)",
        "  [L1], [L2] ... kelime araması (SQLite FTS5 BM25; Türkçe terimler İngilizceye çevrilir)",
        "İnternet gerekmez. Atıflı cevap için ayarlar.env dosyasına KOVAN_LLM_API_KEY yazıp BASLAT.bat'ı yeniden açın.",
        "LLM anahtarı yokken yalnız yerel arama sonuçları gösterilir; --llm-yok anahtar olsa da cevap üretmez.",
        "Komut satırı: tasinabilir_ara.py --tek \"soru\" --k 5 [--llm-yok]",
    ])


def kitaplar_metni(space=None) -> str:
    space = Path(space) if space is not None else kp.space_root()
    cld = space / "cleaned"
    sluglar = sorted(d.name for d in cld.iterdir() if d.is_dir()) if cld.is_dir() else []
    kim = {}
    try:
        k = json.loads((space / "kimlikler.json").read_text(encoding="utf-8"))
        if isinstance(k, dict) and isinstance(k.get("eserler"), dict):
            kim = k["eserler"]
    except Exception:
        pass
    if not sluglar:
        return "(pakette eser bulunamadı)"
    satirlar = [f"Eserler ({len(sluglar)}):"]
    for i, s in enumerate(sluglar, 1):
        bilgi = kim.get(s) if isinstance(kim.get(s), dict) else {}
        baslik = str(bilgi.get("baslik") or "").strip()
        kullanim = str(bilgi.get("kullanim") or "").strip()
        ek = []
        if baslik:
            ek.append(baslik)
        if kullanim:
            ek.append(f"[{kullanim}]")
        satirlar.append(f"  {i:3d}. {s}" + (" — " + " ".join(ek) if ek else ""))
    return "\n".join(satirlar)


def komut_veya_soru(satir: str, k: int = 5, llm: bool = True) -> str:
    low = satir.lower()
    if low == ":yardim":
        return yardim_metni()
    if low == ":kitaplar":
        return kitaplar_metni()
    if satir.startswith(":"):
        return f"bilinmeyen komut: {satir} (:yardim yazın)"
    try:
        return cevapla(satir, k=k, llm=llm)
    except Exception as e:
        return f"hata: {type(e).__name__}: {e}"


def _env_dosyalari_yukle() -> None:
    """KOVAN_ENV_FILE (ayarlar.env) varsa ortam değişkenlerini yükle (mevcutları ezmeden)."""
    if not os.environ.get("KOVAN_ENV_FILE"):
        return
    try:
        from dotenv import load_dotenv
        for cand in kp.env_files():
            p = Path(cand)
            if p.is_file():
                load_dotenv(p, override=False)
                break
    except Exception:
        pass


def _cikti_ayarla(cikti) -> None:
    if cikti is sys.stdout:
        try:
            cikti.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


# =========================================================================== #
# main / REPL
# =========================================================================== #
def main(argv=None, girdi=None, cikti=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(prog="tasinabilir_ara.py",
                                 description="KOVAN taşınabilir paket arama arayüzü (internetsiz arama; isteğe bağlı atıflı LLM cevabı)")
    ap.add_argument("--tek", default=None, help='tek soru sor ve çık (ör. --tek "kararlılık nedir?")')
    ap.add_argument("--k", type=int, default=5, help="gösterilecek sonuç sayısı (varsayılan 5)")
    ap.add_argument("--llm-yok", action="store_true", help="LLM anahtarı olsa da cevap üretme, yalnız arama")
    args = ap.parse_args(argv)
    k = max(1, int(args.k))
    girdi = sys.stdin if girdi is None else girdi
    cikti = sys.stdout if cikti is None else cikti
    _cikti_ayarla(cikti)
    if girdi is sys.stdin:
        _env_dosyalari_yukle()

    def yaz(metin=""):
        cikti.write(str(metin) + "\n")
        try:
            cikti.flush()
        except Exception:
            pass

    yaz(baslik_metni())
    if args.tek is not None:
        soru = str(args.tek).strip()
        if not soru:
            yaz('hata: boş soru — örnek: --tek "kararlılık nedir?"')
            return 2
        yaz(komut_veya_soru(soru, k=k, llm=not args.llm_yok))
        return 0

    while True:
        try:
            cikti.write("Soru> ")
            cikti.flush()
            satir = girdi.readline()
        except (KeyboardInterrupt, EOFError):
            yaz("")
            break
        if satir is None or satir == "":
            break
        satir = str(satir).replace("\r", "").replace("\n", "").strip()
        if not satir:
            continue
        if satir.lower() in CIKIS_KOMUTLARI:
            break
        yaz(komut_veya_soru(satir, k=k, llm=not args.llm_yok))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KOVAN — taşınabilir paket arama arayüzü (BASLAT.bat'ın çalıştırdığı program).

İnternetsiz yerel arama:
  - Anlamsal arama [S#]: bge-m3 sorgu vektörü @ _all.npy + bge-reranker-v2-m3 ile yeniden sıralama
  - Kelime araması [L#]: SQLite FTS5 BM25 (lexical_indeks); Türkçe terimler TR→EN sözlüğüyle
    (ekli kelimeler + çok kelimeli ifadeler) İngilizceye çevrilerek de aranır
  - Anlamsal sonuçlar zayıfsa (en iyi reranker skoru < eşik) görünür UYARI ve `(zayıf)` işareti basılır
  - PyTorch/VC++ çalışma zamanı DLL hatasında traceback yok; kelime araması çalışmaya devam eder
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
import math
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

# Anlamsal sonuç "zayıf" eşiği: <space>/outputs/logs/esik_kalibrasyon.json -> onerilen_esik;
# dosya yok/geçersizse bu varsayılan kullanılır.
ZAYIF_ESIK_VARSAYILAN = 0.33
ZAYIF_UYARI_TAVSIYE = ("İngilizce anahtar kelimelerle kelime aramasını deneyin ya da ayarlar.env'e "
                       "LLM anahtarı girip atıflı cevap alın.")
VC_REDIST_URL = "https://aka.ms/vs/17/release/vc_redist.x64.exe"

# Türkçe → İngilizce arama sözlüğü (anahtarlar space_explore.tokens fold çıktısı: ASCII, küçük harf).
# Değer birden çok İngilizce terim içerebilir (boşlukla ayrılır, her biri ayrı arama terimi olur).
# Boşluklu anahtarlar çok kelimeli ifadelerdir (ör. "hucum acisi" → "angle attack"); token dizisinde
# ardışık eşlenir. Tek kelimeli anahtarlar `_tr_kok_eslesir` ile ekli halleriyle de eşleşir
# (otorotasyonu → otorotasyon, kararlılığı → kararlilik [k→g], kanatçığı → kanatcik [k→g]).
TR_EN_KISA = {
    # --- araç / hava aracı ---
    "ucak": "aircraft",
    "hava": "air",
    "havacilik": "aviation",
    "arac": "vehicle",
    "araci": "vehicle",
    "tasit": "vehicle",
    "iha": "uav",
    "insansiz": "unmanned",
    "drone": "drone",
    "helikopter": "helicopter",
    "fuze": "missile",
    "roket": "rocket",
    "muhimmat": "munition",
    "uydu": "satellite",
    "uzay": "space",
    "gemi": "ship",
    # --- aerodinamik / yapısal ---
    "aerodinamik": "aerodynamics",
    "aeroelastik": "aeroelastic",
    "aeroelastisite": "aeroelasticity",
    "kanat": "wing",
    "kanatcik": "aileron",
    "kanatciklar": "aileron",
    "dumen": "rudder",
    "asansor": "elevator",
    "flap": "flap",
    "slat": "slat",
    "spoyler": "spoiler",
    "spoiler": "spoiler",
    "govde": "fuselage",
    "kuyruk": "tail",
    "motor": "engine",
    "pervane": "propeller",
    "rotor": "rotor",
    "pal": "blade",
    "jet": "jet",
    "nozul": "nozzle",
    "giris": "input",
    "egzoz": "exhaust",
    "yakit": "fuel",
    "batarya": "battery",
    "pil": "battery",
    "elektrik": "electric",
    "guc": "power",
    "gucu": "power",
    "enerji": "energy",
    "kaldirma": "lift",
    "tasima": "lift",
    "suruklenme": "drag",
    "surukleme": "drag",
    "surtunme": "drag",
    "direnc": "drag",
    "itki": "thrust",
    "itme": "thrust",
    "agirlik": "weight",
    "kutle": "mass",
    "atalet": "inertia",
    "moment": "moment",
    "tork": "torque",
    "kuvvet": "force",
    "gerilme": "stress",
    "gerilim": "stress",
    "stres": "stress",
    "deformasyon": "deformation",
    "yerdegistirme": "displacement",
    "basinc": "pressure",
    "yogunluk": "density",
    "sicaklik": "temperature",
    "akis": "flow",
    "akiskan": "fluid",
    "turbulans": "turbulence",
    "girdap": "vortex",
    "sirkulasyon": "circulation",
    "profil": "airfoil",
    "kamber": "camber",
    "kalinlik": "thickness",
    "hucum": "attack",
    "aci": "angle",
    "acisi": "angle",
    "acisal": "angular",
    "yunuslama": "pitch",
    "yalpalama": "roll",
    "sapma": "yaw",
    "yatay": "lateral",
    "boyuna": "longitudinal",
    "dikey": "vertical",
    "egim": "slope",
    "manevra": "maneuver",
    "ceviklik": "maneuverability",
    "seyir": "cruise",
    "rota": "trajectory",
    "yorunge": "trajectory",
    "yonelim": "orientation",
    "tutum": "attitude",
    "durus": "attitude",
    "donus": "turn",
    "donme": "rotation",
    "donusum": "transformation",
    "dalis": "dive",
    "perdovites": "stall",
    "otorotasyon": "autorotation",
    # --- uçuş ---
    "ucus": "flight",
    "tirmanma": "climb",
    "tirmanis": "climb",
    "suzulme": "glide",
    "suzulus": "glide",
    "inis": "landing",
    "kalkis": "takeoff",
    "irtifa": "altitude",
    "yukseklik": "altitude",
    "hiz": "velocity",
    "hizi": "velocity",
    "surat": "speed",
    "hizlanma": "acceleration",
    "ivme": "acceleration",
    "konum": "position",
    "mesafe": "distance",
    "menzil": "range",
    # --- kararlılık / kontrol / dinamik / matematik ---
    "kararlilik": "stability",
    "kararli": "stable",
    "kararsiz": "unstable",
    "stabilite": "stability",
    "kontrol": "control",
    "denetim": "control",
    "kumanda": "control",
    "denetleyici": "controller",
    "kontrolor": "controller",
    "yuzey": "surface",
    "dinamik": "dynamics",
    "statik": "static",
    "kinematik": "kinematics",
    "kinetik": "kinetic",
    "mekanik": "mechanical",
    "termal": "thermal",
    "akustik": "acoustic",
    "denge": "trim",
    "durum": "state",
    "sistem": "system",
    "model": "model",
    "algoritma": "algorithm",
    "katsayi": "coefficient",
    "oran": "ratio",
    "verim": "efficiency",
    "dogrusal": "linear",
    "lineer": "linear",
    "degisim": "change",
    "gudum": "guidance",
    # --- kestirim / kontrol / haberleşme ---
    "kestirim": "estimation",
    "tahmin": "estimation",
    "kestirici": "estimator",
    "gozlemci": "observer",
    "gozlem": "observation",
    "filtre": "filter",
    "filtreleme": "filtering",
    "kalman": "kalman",
    "yumusatma": "smoothing",
    "izleme": "tracking",
    "takip": "tracking",
    "uyarlamali": "adaptive",
    "uyarlanabilir": "adaptive",
    "adaptif": "adaptive",
    "sensor": "sensor",
    "gurultu": "noise",
    "belirsizlik": "uncertainty",
    "bozulma": "disturbance",
    "bozucu": "disturbance",
    "kaos": "chaos",
    "hata": "error",
    "hatasi": "error",
    "olcum": "measurement",
    "cikis": "output",
    "tepki": "response",
    "davranis": "behavior",
    "frekans": "frequency",
    "sonumleme": "damping",
    "sonum": "damping",
    "dogal": "natural",
    "periyot": "period",
    "faz": "phase",
    "gecikme": "delay",
    "kazanc": "gain",
    "marj": "margin",
    "bant": "band",
    "genislik": "width",
    "genlik": "amplitude",
    "rezonans": "resonance",
    "salinim": "oscillation",
    "osilasyon": "oscillation",
    "titresim": "vibration",
    "besleme": "feed",
    "gomme": "embedded",
    # --- yapı / malzeme ---
    "yapi": "structure",
    "yapisal": "structural",
    "malzeme": "material",
    "kompozit": "composite",
    "metal": "metal",
    "alasim": "alloy",
    "yorulma": "fatigue",
    "kirilma": "fracture",
    "hasar": "damage",
    "catlak": "crack",
    "burkulma": "buckling",
    "egilme": "bending",
    # --- optimizasyon ---
    "optimizasyon": "optimization",
    "eniyileme": "optimization",
    # --- robotik / otonomi / güvenilirlik ---
    "robot": "robot",
    "robotik": "robotics",
    "eklem": "joint",
    "tutucu": "gripper",
    "ters": "inverse",
    "ileri": "forward",
    "planlama": "planning",
    "engel": "obstacle",
    "kacinma": "avoidance",
    "yol": "path",
    "suru": "swarm",
    "guvenlik": "safety",
    "emniyet": "safety",
    "dayaniklilik": "robustness",
    "saglam": "robust",
    "saglamlik": "robustness",
    "ariza": "fault",
    "tani": "diagnosis",
    "teshis": "diagnosis",
    "varyans": "variance",
    "kovaryans": "covariance",
    "olasilik": "probability",
    "dagilim": "distribution",
    # --- çok kelimeli ifadeler (token dizisinde ardışık eşlenir) ---
    "hucum acisi": "angle attack",
    "sinir katmani": "boundary layer",
    "sinir tabakasi": "boundary layer",
    "dogrusal olmayan": "nonlinear",
    "lineer olmayan": "nonlinear",
    "geri besleme": "feedback",
    "ileri besleme": "feedforward",
    "durum uzayi": "state space",
    "durum kestirimi": "state estimation",
    "en iyi": "optimal",
    "en iyileme": "optimization",
    "kararlilik payi": "stability margin",
    "faz payi": "phase margin",
    "kazanc payi": "gain margin",
    "kanat profili": "airfoil",
    "agirlik merkezi": "center gravity",
    "yapay sinir agi": "neural network",
    "makine ogrenmesi": "machine learning",
    "yorunge takibi": "trajectory tracking",
    "yorunge planlama": "trajectory planning",
    "yorunge planlamasi": "trajectory planning",
    "yorunge optimizasyonu": "trajectory optimization",
    "yer istasyonu": "ground station",
    "akis kontrolu": "flow control",
    "kararlilik kontrolu": "stability control",
    "ucus kontrolu": "flight control",
}

_ONBELLEK = {}  # {(npy, meta): {"sig": (..), "E": mmap, "meta": [dict]}}
_KANAT_KURALLARI = {"k": "g", "p": "b", "t": "d", "c": "c"}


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
    """Kaba Türkçe gövde eşleşmesi: tam kelime; >=4 harfli kökte önek (fazlalık <=4 harf) veya
    Türkçe ünsüz yumuşaması (k→g, p→b, t→d, ç→c) uygulanmış önek (yine fazlalık <=4).

    Örnek: otorotasyonu → otorotasyon (önek +1); kararlılığı (fold: kararliligi) → kararlilik
    (k→g: kararlilig + i); kanatçığı (kanatcigi) → kanatcik (k→g: kanatcig + i);
    denetiminin → denetim (önek +4); uçak → ucak (tam).
    """
    if not kelime or not kok:
        return False
    if kelime == kok:
        return True
    if len(kok) < 4:
        return False
    if kelime.startswith(kok) and len(kelime) - len(kok) <= 4:
        return True
    son = kok[-1]
    if son in _KANAT_KURALLARI:
        govde = kok[:-1] + _KANAT_KURALLARI[son]
        if govde != kok and kelime.startswith(govde) and len(kelime) - len(govde) <= 4:
            return True
    return False


def _tr_tokenler(soru) -> list:
    try:
        import lexical_indeks as lx
        return lx._tokens(soru or "")
    except Exception:
        return re.findall(r"[^\W_]+", (soru or "").casefold())


def _tr_en_esle(token: str):
    """Tek (fold edilmiş) token için en uzun eşleşen tek-kelimeli TR_EN_KISA anahtarının İngilizcesi.

    Eşleşme yoksa None. Birden fazla anahtar eşleşirse en uzunu seçilir (ör. kanatcigi →
    kanatcik [aileron], kanat [wing] değil).
    """
    if not token:
        return None
    en_iyi_kok, en_iyi_ing = None, None
    for kok, ing in TR_EN_KISA.items():
        if " " in kok:
            continue
        if _tr_kok_eslesir(token, kok) and (en_iyi_kok is None or len(kok) > len(en_iyi_kok)):
            en_iyi_kok, en_iyi_ing = kok, ing
    return en_iyi_ing


def _tr_ifadeler() -> list:
    """TR_EN_KISA'daki boşluklu (çok kelimeli) anahtarlar: [(kelime_listesi, ing), ...] uzun önce."""
    out = [(k.split(), str(v)) for k, v in TR_EN_KISA.items() if " " in k]
    out.sort(key=lambda x: (-len(x[0]), -sum(len(p) for p in x[0])))
    return out


def ceviri_terimleri_kisa(soru) -> list:
    """Sorgudaki Türkçe kelimelerden TR_EN_KISA ile İngilizce arama terimleri üretir.

    Önce çok kelimeli ifadeler (ör. "hücum açısı" → angle attack, "geri besleme" → feedback),
    sonra tek kelimeler eşlenir; sözlük anahtarı token'ın ekli haliyle `_tr_kok_eslesir` üzerinden
    eşleşir ve her token için en uzun anahtar seçilir. Dönen liste tekrarsız ve sıralıdır.
    """
    kelimeler = _tr_tokenler(soru)
    out, gorulen = [], set()

    def ekle(ing):
        for t in str(ing).split():
            if t and t not in gorulen:
                gorulen.add(t)
                out.append(t)

    ifadeler = _tr_ifadeler()
    i, n = 0, len(kelimeler)
    while i < n:
        eslesti = False
        for parcalar, ing in ifadeler:
            m = len(parcalar)
            if i + m > n:
                continue
            if (all(kelimeler[i + j] == parcalar[j] for j in range(m - 1))
                    and _tr_kok_eslesir(kelimeler[i + m - 1], parcalar[m - 1])):
                ekle(ing)
                i += m
                eslesti = True
                break
        if eslesti:
            continue
        ing = _tr_en_esle(kelimeler[i])
        if ing:
            ekle(ing)
        i += 1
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
def zayif_esik(space=None) -> float:
    """Anlamsal sonuçların 'zayıf' sayılacağı eşik.

    <space>/outputs/logs/esik_kalibrasyon.json içindeki `onerilen_esik` (0 < x < 1) okunur;
    dosya yok, JSON bozuk ya da değer geçersizse ZAYIF_ESIK_VARSAYILAN (0.33) döner.
    """
    try:
        sp = Path(space) if space is not None else kp.space_root()
        p = sp / "outputs" / "logs" / "esik_kalibrasyon.json"
        if p.is_file():
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict) and "onerilen_esik" in d:
                x = float(d["onerilen_esik"])
                if math.isfinite(x) and 0.0 < x < 1.0:
                    return x
    except Exception:
        pass
    return float(ZAYIF_ESIK_VARSAYILAN)


def _vc_runtime_hatasi(e) -> RuntimeError:
    """PyTorch/model yüklenemediğinde kullanıcıya gösterilecek temiz RuntimeError."""
    return RuntimeError(
        "PyTorch yüklenemedi — Visual C++ 2015-2022 x64 Redistributable eksik olabilir "
        f"({VC_REDIST_URL}). Ayrıntı: {e}")


def anlamsal_ara(soru, k: int = 5) -> list:
    """Vektör arama + reranker (kimlik filtresi YOK). Dönen: [(meta, rr_skor), ...] en iyi k.

    PyTorch/model yüklenemezse (ör. hedef PC'de Visual C++ çalışma zamanı DLL'leri eksikse
    ImportError/OSError) kullanıcıya yönelik net mesajlı RuntimeError fırlatılır.
    """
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
    try:
        m = ak.emb_model()
    except (ImportError, OSError) as e:
        raise _vc_runtime_hatasi(e) from e
    qv = m.encode([soru], normalize_embeddings=True).astype(np.float32)[0]
    sims = np.asarray(E @ qv, dtype=np.float32).reshape(-1)
    if cpu_hizli_mi():
        cand = int(getattr(ak, "CAND_CPU_HIZLI", 12) or 12)
    else:
        cand = 24
    cand = min(n, max(k, cand))
    sira = np.argsort(-sims)[:cand]
    top = [int(i) for i in sira]
    try:
        rr = ak.rerank_model()
    except (ImportError, OSError) as e:
        raise _vc_runtime_hatasi(e) from e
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


def _zayif_uyari(en_iyi, esik: float) -> str:
    """Anlamsal sonuç zayıf/boşken gösterilecek görünür uyarı satırı."""
    if en_iyi is None:
        return (f"UYARI: anlamsal sonuç yok (eşik {esik:.2f}) — {ZAYIF_UYARI_TAVSIYE}")
    return (f"UYARI: anlamsal sonuçlar zayıf (en iyi skor {en_iyi:.2f} < eşik {esik:.2f}) — "
            f"bu sonuçlar ilgisiz olabilir; {ZAYIF_UYARI_TAVSIYE}")


def yerel_arama_metni(soru, k: int = 5) -> str:
    satirlar = [f"== {soru}", "", "Anlamsal arama:"]
    uyarilar = []
    sem_hata = False
    try:
        sem = anlamsal_ara(soru, k=k)
    except Exception as e:
        sem = []
        sem_hata = True
        msg = str(e)
        if isinstance(e, RuntimeError) and "PyTorch yüklenemedi" in msg:
            # Visual C++ çalışma zamanı DLL'leri eksik olabilir: traceback yok, kelime araması sürer.
            uyarilar.append(f"{msg} — anlamsal arama atlandı, yalnız kelime araması yapıldı.")
        else:
            uyarilar.append(f"uyarı: anlamsal arama yapılamadı: {type(e).__name__}: {e}")
    esik = zayif_esik()
    if sem:
        en_iyi = max(float(sc) for _mt, sc in sem[:k])
        for i, (mt, sc) in enumerate(sem[:k], 1):
            skor = float(sc)
            satirlar.append(sonuc_satiri(mt, f"S{i}",
                                         f"skor {skor:.2f}" + (" (zayıf)" if skor < esik else "")))
        if en_iyi < esik:
            satirlar.append(_zayif_uyari(en_iyi, esik))
    else:
        satirlar.append("  sonuç bulunamadı — farklı kelimeler veya daha kısa bir soru deneyin.")
        if not sem_hata:
            satirlar.append(_zayif_uyari(None, esik))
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

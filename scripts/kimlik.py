"""KOVAN — eser kimliği: başlık/yazar doğrulaması, normalleştirme, karar tablosu.

Bir eserin etiketi (başlık + yazar) ile ilk sayfalardaki metin karşılaştırılır ve
üç sonuçtan biri üretilir:

  "dogrulandi"   : yazar soyadı ilk sayfalarda var VE başlık ya tam geçiyor ya da
                   ayırt edici kelimelerin en az %80'i geçiyor.
  "reddedildi"   : yazar yok, başlık tam geçmiyor ve ayırt edici kelime oranı %50'nin altında.
  "insan-baksin" : geri kalan her durum (şüpheli dosya otomatik kabul edilmez).

Ayırt edici kelimeler: başlıktaki DOLGU kelimeleri (a, an, and, the, of, for, to, in,
with, introduction, theory, design, systems, control) çıkarıldıktan sonra kalanlar.

Bu modül ayrıca 21 yanlış etiketli eser + `dynamics-of-atmospheric-flight` için
gerçek başlık/yazar/yıl ve hedef slug karar tablosunu, `kimlikler.json` ortak
sözleşmesinin alan adlarını ve yardımcıları (norm, slugify, norm_yazarlar,
ilk_sayfalar, kanit_sayfa, sha256_file, kullanim_normalize) barındırır.

Komut satırından bağımsız kütüphane modülüdür; `verify_corpus.py`, `kimlik_uret.py`
ve `kimlik_tasi.py` buradan beslenir.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import re
import unicodedata
from pathlib import Path

# --------------------------------------------------------------------------- #
# Sözleşme sabitleri
# --------------------------------------------------------------------------- #
KARARLAR = ("dogrulandi", "reddedildi", "insan-baksin")
KULLANIMLAR = ("mevcut", "acik", "kisisel", "belirsiz")
KIMLIK_ALANLARI = ("slug", "baslik", "yazar", "yil", "surum", "sha256",
                   "kaynak_adresi", "kullanim", "kanit_sayfa", "durum")

DOLGU = frozenset({
    "a", "an", "and", "the", "of", "for", "to", "in", "with",
    "introduction", "theory", "design", "systems", "control",
})

# OCR'da tek tek boşlukla ayrılmış harf dizileri: "V E N K A T E S A N" → "venkatesan".
# En az 4 tek harf art arda (ve öncesi/sonrası harf değil) birleştirilir.
_OCR_RUN = re.compile(r"(?<![a-z0-9])([a-z](?: [a-z]){3,})(?![a-z0-9])")
# Soyadından sonra gelen baş harfler: "Abraham DR; Cao X." → "Abraham; Cao"
_BAS_HARFLER = re.compile(r"(?<=[^\W\d_A-Z])[ ]+(?:[A-Z]\.?[ -]?){1,3}(?=\s*(?:[;,&]|$))")
_SAYFA_RE = re.compile(r"<!--\s*s\.(\d+)\s*-->")


# --------------------------------------------------------------------------- #
# Normalleştirme
# --------------------------------------------------------------------------- #
def norm(s) -> str:
    """Metni karşılaştırma biçimine çevir: Türkçe İ/ı/I → i, NFKD aksan sadeleştirme,
    küçük harf, noktalama → boşluk, tek boşluk."""
    s = str(s or "")
    s = s.replace("İ", "i").replace("ı", "i").replace("I", "i")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def slugify(s) -> str:
    """Başlık/metni slug biçimine çevir: 'Flight Stability and Automatic Control' →
    'flight-stability-and-automatic-control'."""
    return re.sub(r"[^a-z0-9]+", "-", norm(s)).strip("-")


def slug_gecerli(s) -> bool:
    """Slug biçimi: küçük harf, rakam, tek tire; başta/sonda tire yok."""
    return bool(s) and bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", str(s)))


def _ocr_birlesik(metin: str) -> str:
    """Normalleştirilmiş metinde tek harf gibi ayrılmış OCR dizilerini birleştir."""
    return _OCR_RUN.sub(lambda m: m.group(1).replace(" ", ""), metin)


def norm_yazarlar(yazar) -> list:
    """Yazar metnini normalleştirilmiş ad listesine çevir.

    Ayırıcılar: `,` `;` `&` `and` `ve` `et al.` `vd.`
    Örnek: "Robert C. Nelson" → ["robert c nelson"]; "Bernard Etkin; Lloyd Reid" →
    ["bernard etkin", "lloyd reid"]; "Maine ve Iliff" → ["maine", "iliff"].
    """
    if not yazar:
        return []
    if isinstance(yazar, (list, tuple)):
        out = []
        for y in yazar:
            out.extend(norm_yazarlar(y))
        return out
    s = str(yazar).replace("İ", "i").replace("ı", "i").replace("I", "i")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = re.sub(r"\s*(?:;|,|&|\bet\s+al\b\.?|\bvd\b\.?|\band\b|\bve\b)\s*", "|", s)
    out = []
    for parca in s.split("|"):
        p = norm(parca)
        if not p:
            continue
        kel = [k for k in p.split() if k not in ("vd", "et", "al")]
        if kel:
            out.append(" ".join(kel))
    return out


def soyadlar(yazar) -> list:
    """Yazar metninden soyadı (son kelime) listesi; tek harfli parçalar atlanır.
    'Robert C. Nelson' → ['nelson']; 'Bernard Etkin; Lloyd Reid' → ['etkin', 'reid']."""
    out = []
    for ad in norm_yazarlar(yazar):
        parca = ad.split()
        if parca and len(parca[-1]) >= 2 and parca[-1] not in out:
            out.append(parca[-1])
    return out


def _soyad_adaylari(yazar) -> list:
    """Sondaki baş harfler atlanınca kalan soyadlar. PubMed biçimi: 'Wang S; Abraham DR' → ['wang', 'abraham']."""
    if isinstance(yazar, (list, tuple)):
        yazar = "; ".join(str(y) for y in yazar)
    adlar = norm_yazarlar(_BAS_HARFLER.sub("", str(yazar or "")))
    return [s for s in (next((k for k in reversed(ad.split()) if len(k) >= 2), None) for ad in adlar) if s]


# --------------------------------------------------------------------------- #
# Karar
# --------------------------------------------------------------------------- #
def kimlik_karari_detay(baslik, yazar, ilk_sayfalar) -> dict:
    """`kimlik_karari` kararını gerekçesiyle birlikte döndürür.

    Dönen sözlük: karar, baslik_tam, oran, yazar_var, ayirt, soyadlar,
    bulunan_soyadlar, ayirt_bulunan.
    """
    metin = _ocr_birlesik(norm(ilk_sayfalar))
    kelimeler = set(metin.split())
    nb = norm(baslik)
    ayirt = [k for k in nb.split() if k not in DOLGU]
    baslik_tam = bool(nb) and f" {nb} " in f" {metin} "
    oran = sum(k in kelimeler for k in ayirt) / max(1, len(ayirt))
    soy = soyadlar(yazar)
    bulunan = [s for s in soy if s in kelimeler]
    if soy and not bulunan and metin:
        # OCR harf aralığı yedeği: "V E N K A T E S A N" → "venkatesan" (yalnız >=5 harfli soyadlar)
        bitisik = metin.replace(" ", "")
        bulunan = [s for s in soy if len(s) >= 5 and s in bitisik]
    if baslik_tam and not bulunan:
        # Başlık birebir geçiyorsa soyadı daha esnek aranır: "Wang S" biçimi ve bitişik kurum numarası ("Hu1").
        # Başlık yalnız kelime kelime tutuyorsa aranmaz: kısa soyadlar başka makalede de rastlanır.
        rakamsiz = {k.rstrip("0123456789") for k in kelimeler}
        bulunan = [s for s in _soyad_adaylari(yazar) if s in rakamsiz]
    yazar_var = bool(bulunan)
    if yazar_var and (baslik_tam or oran >= 0.8):
        karar = "dogrulandi"
    elif not yazar_var and not baslik_tam and oran < 0.5:
        karar = "reddedildi"
    else:
        karar = "insan-baksin"
    return {
        "karar": karar,
        "baslik_tam": baslik_tam,
        "oran": round(oran, 4),
        "yazar_var": yazar_var,
        "ayirt": ayirt,
        "soyadlar": soy,
        "bulunan_soyadlar": bulunan,
        "ayirt_bulunan": [k for k in ayirt if k in kelimeler],
    }


def kimlik_karari(baslik, yazar, ilk_sayfalar) -> str:
    """Etiket (başlık + yazar) ile ilk sayfa metnini karşılaştır:
    "dogrulandi" | "reddedildi" | "insan-baksin"."""
    return kimlik_karari_detay(baslik, yazar, ilk_sayfalar)["karar"]


# --------------------------------------------------------------------------- #
# İlk sayfalar (PDF veya cleaned md)
# --------------------------------------------------------------------------- #
def md_sayfalari(metin, n: int = 3) -> list:
    """Markdown metnini `<!-- s.N -->` işaretlerinden sayfalara böl: [(no, metin)].
    İşaret yoksa tek sayfa [(1, metin)]. İlk n sayfa döner."""
    if n <= 0:
        return []
    parcalar = _SAYFA_RE.split(metin or "")
    if len(parcalar) < 3:
        return [(1, metin or "")]
    out = []
    for i in range(1, len(parcalar) - 1, 2):
        out.append((int(parcalar[i]), parcalar[i + 1]))
        if len(out) >= n:
            break
    return out


def sayfa_metinleri(kaynak, n: int = 3) -> list:
    """İlk n sayfanın [(sayfa_no, metin)] listesi. kaynak: PDF yolu veya md/metin yolu
    (ya da doğrudan metin değilse Path). PDF için pypdf kullanılır."""
    if n <= 0:
        return []
    p = Path(kaynak)
    if p.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        r = PdfReader(str(p))
        out = []
        for i in range(min(int(n), len(r.pages))):
            try:
                t = r.pages[i].extract_text() or ""
            except Exception:
                t = ""
            out.append((i + 1, t))
        return out
    return md_sayfalari(p.read_text(encoding="utf-8", errors="replace"), n)


def ilk_sayfalar(kaynak, n: int = 3) -> str:
    """İlk n sayfanın birleşik metni. kaynak: PDF yolu (pypdf) veya md yolu
    (`<!-- s.N -->` blokları)."""
    return "\n".join(t for _, t in sayfa_metinleri(kaynak, n))


def kanit_sayfa(baslik, yazar, sayfalar):
    """İlk sayfalarda başlık/yazarın geçtiği sayfa no (yoksa None).

    `sayfalar`: [(no, metin)] listesi, tek metin (sayfa 1) veya dosya yolu.
    Sıra: yazar+başlık birlikte → yalnız başlık (tam veya oran >= 0.8) → yalnız yazar.
    """
    if sayfalar is None:
        return None
    if isinstance(sayfalar, (str, Path)):
        p = Path(sayfalar)
        sayfalar = sayfa_metinleri(p) if p.exists() else [(1, str(sayfalar))]
    elif isinstance(sayfalar, str):
        sayfalar = [(1, sayfalar)]
    ilk_baslik = ilk_yazar = ilk_beraber = None
    for no, tx in sayfalar:
        d = kimlik_karari_detay(baslik, yazar, tx)
        baslik_ok = d["baslik_tam"] or d["oran"] >= 0.8
        if ilk_yazar is None and d["yazar_var"]:
            ilk_yazar = no
        if ilk_baslik is None and baslik_ok:
            ilk_baslik = no
        if ilk_beraber is None and d["yazar_var"] and baslik_ok:
            ilk_beraber = no
    if ilk_beraber is not None:
        return ilk_beraber
    if ilk_baslik is not None:
        return ilk_baslik
    return ilk_yazar


def sha256_file(path, buf: int = 1 << 20):
    """Dosyanın SHA-256 özeti (hex)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            parca = f.read(buf)
            if not parca:
                break
            h.update(parca)
    return h.hexdigest()


def kullanim_normalize(deger) -> str:
    """Plan/koşul tablosundaki kullanım ifadesini sözleşme değerine çevir:
    'mevcut' | 'acik' | 'kisisel' | 'belirsiz'. Tanınmayan → 'belirsiz'."""
    if deger in KULLANIMLAR:
        return deger
    s = norm(deger)
    if not s:
        return "belirsiz"
    if s in ("mevcut", "eski", "eski eser", "kisitsiz", "kisit yok"):
        return "mevcut"
    if s in ("acik", "acik erisim", "open", "open access"):
        return "acik"
    if s in ("kisisel", "kisisel kullanim", "personal"):
        return "kisisel"
    if "kisisel" in s:
        return "kisisel"
    if "belirsiz" in s or "bilinmiyor" in s:
        return "belirsiz"
    if "nasa" in s or "faa" in s or s.startswith("cc by") or s.startswith("cc-by") or s in ("cc", "cc0"):
        return "acik"
    return "belirsiz"


# --------------------------------------------------------------------------- #
# Karar tablosu (21 yanlış etiketli eser + dynamics-of-atmospheric-flight)
# --------------------------------------------------------------------------- #
KARAR_TABLOSU_BASLIKLARI = ("eski_slug", "yeni_slug", "baslik", "yazar", "yil",
                            "surum", "karar", "gerekce")

# Gerçek başlık/yazar/yıl, eserin kendi ilk sayfalarından okundu (23 Aralık 2026).
_KARAR_TABLOSU = [
    {
        "eski_slug": "adaptive-control",
        "yeni_slug": "jpl-85-29-flexible-space-structures-workshop",
        "baslik": "Proceedings of the Workshop on Identification and Control of Flexible Space Structures, Volume II",
        "yazar": "G. Rodriguez",
        "yil": 1985,
        "surum": "JPL Publication 85-29, Vol. II",
        "karar": "adini-duzelt",
        "gerekce": "JPL 85-29 Cilt II: esnek uzay yapıları çalıştayı bildirileri (etiket 'Adaptive Control' değil)",
    },
    {
        "eski_slug": "aircraft-flight-dynamics-and-control",
        "yeni_slug": "agard-cp-470-flight-in-adverse-conditions",
        "baslik": "Flight in Adverse Environmental Conditions",
        "yazar": "AGARD",
        "yil": 1989,
        "surum": "AGARD-CP-470",
        "karar": "adini-duzelt",
        "gerekce": "AGARD CP-470: zorlu çevre koşullarında uçuş sempozyumu bildirileri (etiket 'Durham vd.' değil)",
    },
    {
        "eski_slug": "airplane-performance-stability-and-control",
        "yeni_slug": "sadraey-aircraft-design",
        "baslik": "Aircraft Design: A Systems Engineering Approach",
        "yazar": "Mohammad H. Sadraey",
        "yil": 2013,
        "surum": None,
        "karar": "adini-duzelt",
        "gerekce": "Sadraey, Aircraft Design: A Systems Engineering Approach (etiket 'Perkins & Hage' değil)",
    },
    {
        "eski_slug": "atmospheric-and-space-flight-dynamics",
        "yeni_slug": "etkin-dynamics-of-atmospheric-flight",
        "baslik": "Dynamics of Atmospheric Flight",
        "yazar": "Bernard Etkin",
        "yil": 1972,
        "surum": "Dover 2005 baskısı (özgün 1972)",
        "karar": "adini-duzelt",
        "gerekce": "Etkin, Dynamics of Atmospheric Flight (etiket 'Tewari' değil)",
    },
    {
        "eski_slug": "automatic-flight-control",
        "yeni_slug": "kuo-automatic-control-systems",
        "baslik": "Automatic Control Systems",
        "yazar": "Benjamin C. Kuo",
        "yil": 1975,
        "surum": "3. baskı",
        "karar": "adini-duzelt",
        "gerekce": "Kuo, Automatic Control Systems, 3. baskı (etiket 'Pallett & Coyle' değil)",
    },
    {
        "eski_slug": "flight-dynamics",
        "yeni_slug": "venkatesan-fundamentals-of-helicopter-dynamics",
        "baslik": "Fundamentals of Helicopter Dynamics",
        "yazar": "C. Venkatesan",
        "yil": 2015,
        "surum": None,
        "karar": "adini-duzelt",
        "gerekce": "Venkatesan, Fundamentals of Helicopter Dynamics (etiket 'Stengel' değil)",
    },
    {
        "eski_slug": "kalman-filter-for-beginners",
        "yeni_slug": "labbe-kalman-and-bayesian-filters-in-python",
        "baslik": "Kalman and Bayesian Filters in Python",
        "yazar": "Roger R. Labbe",
        "yil": 2015,
        "surum": "3 Mart 2015 sürümü",
        "karar": "adini-duzelt",
        "gerekce": "Labbe, Kalman and Bayesian Filters in Python (etiket 'Phil Kim' değil)",
    },
    {
        "eski_slug": "linear-system-theory-and-design",
        "yeni_slug": "notre-dame-lectures-on-linear-systems-theory",
        "baslik": "Lectures on Linear Systems Theory",
        "yazar": "University of Notre Dame",
        "yil": 2024,
        "surum": "2 Aralık 2024 sürümü",
        "karar": "adini-duzelt",
        "gerekce": "Notre Dame, Lectures on Linear Systems Theory (etiket 'Chi-Tsong Chen' değil)",
    },
    {
        "eski_slug": "low-speed-aerodynamics",
        "yeni_slug": "williamson-low-speed-airfoil-data-vol5",
        "baslik": "Summary of Low-Speed Airfoil Data, Volume 5",
        "yazar": "Gregory A. Williamson; Bryan D. McGranahan; Benjamin A. Broughton; Robert W. Deters; John B. Brandt; Michael S. Selig",
        "yil": 2012,
        "surum": "Cilt 5",
        "karar": "adini-duzelt",
        "gerekce": "Williamson vd., Summary of Low-Speed Airfoil Data, Cilt 5 (etiket 'Katz & Plotkin' değil)",
    },
    {
        "eski_slug": "mechanics-of-flight",
        "yeni_slug": "kuethe-chow-foundations-of-aerodynamics",
        "baslik": "Foundations of Aerodynamics: Bases of Aerodynamic Design",
        "yazar": "Arnold M. Kuethe; Chuen-Yen Chow",
        "yil": 1998,
        "surum": "5. baskı",
        "karar": "adini-duzelt",
        "gerekce": "Kuethe & Chow, Foundations of Aerodynamics, 5. baskı (etiket 'Phillips, Mechanics of Flight' değil)",
    },
    {
        "eski_slug": "missile-guidance-and-control-systems",
        "yeni_slug": "usaf-afm-52-31-guided-missiles-fundamentals",
        "baslik": "Guided Missiles Fundamentals",
        "yazar": "Department of the Air Force",
        "yil": 1972,
        "surum": "AFM 52-31 (1 Temmuz 1972)",
        "karar": "adini-duzelt",
        "gerekce": "USAF AFM 52-31, Guided Missiles Fundamentals (etiket 'Siouris' değil)",
    },
    {
        "eski_slug": "nonlinear-systems",
        "yeni_slug": "davis-nonlinear-differential-integral-equations",
        "baslik": "Introduction to Nonlinear Differential and Integral Equations",
        "yazar": "Harold T. Davis",
        "yil": 1962,
        "surum": "Dover baskısı (özgün 1950)",
        "karar": "adini-duzelt",
        "gerekce": "Davis, Introduction to Nonlinear Differential and Integral Equations (etiket 'Khalil' değil)",
    },
    {
        "eski_slug": "robotics-modelling-planning-and-control",
        "yeni_slug": "spong-robot-modeling-and-control",
        "baslik": "Robot Modeling and Control",
        "yazar": "Mark W. Spong; Seth Hutchinson; M. Vidyasagar",
        "yil": 2006,
        "surum": "First Edition",
        "karar": "adini-duzelt",
        "gerekce": "Spong vd., Robot Modeling and Control (etiket 'Siciliano' değil)",
    },
    {
        "eski_slug": "robust-and-optimal-control",
        "yeni_slug": "bartoszewicz-robust-control-theory-applications",
        "baslik": "Robust Control, Theory and Applications",
        "yazar": "Andrzej Bartoszewicz",
        "yil": 2011,
        "surum": "InTech, açık erişim",
        "karar": "adini-duzelt",
        "gerekce": "Bartoszewicz (ed.), Robust Control, Theory and Applications (etiket 'Zhou, Doyle, Glover' değil)",
    },
    {
        "eski_slug": "tactical-and-strategic-missile-guidance",
        "yeni_slug": "siouris-missile-guidance-and-control-systems",
        "baslik": "Missile Guidance and Control Systems",
        "yazar": "George M. Siouris",
        "yil": 2004,
        "surum": None,
        "karar": "adini-duzelt",
        "gerekce": "Siouris, Missile Guidance and Control Systems (etiket 'Zarchan' değil)",
    },
    {
        "eski_slug": "fundamentals-of-flight",
        "yeni_slug": None,
        "baslik": "Fundamentals of Aerodynamics",
        "yazar": "John D. Anderson",
        "yil": 2017,
        "surum": "6. baskı",
        "karar": "ayir",
        "gerekce": "fundamentals-of-aerodynamics ile aynı eser (Anderson, Fundamentals of Aerodynamics); örtüşme %95",
    },
    {
        "eski_slug": "optimal-state-estimation",
        "yeni_slug": None,
        "baslik": "Optimal Estimation: With an Introduction to Stochastic Control Theory",
        "yazar": "Frank L. Lewis",
        "yil": 1986,
        "surum": None,
        "karar": "ayir",
        "gerekce": "optimal-estimation-frank-lewis ile aynı eser (Lewis, Optimal Estimation, 1986); metni daha temiz olan optimal-estimation-frank-lewis kalır",
    },
    {
        "eski_slug": "aircraft-design-a-conceptual-approach",
        "yeni_slug": None,
        "baslik": "Inventing the Military-Industrial Complex: Torpedo Development, Property Rights, and Naval Warfare in the United States and Great Britain before World War I",
        "yazar": "Katherine Cranston Epstein",
        "yil": 2011,
        "surum": "Doktora tezi, Ohio State University",
        "karar": "ayir",
        "gerekce": "Epstein, torpido geliştirme tarihi doktora tezi (konu dışı)",
    },
    {
        "eski_slug": "computer-controlled-systems",
        "yeni_slug": None,
        "baslik": "Tools and Algorithms for the Construction and Analysis of Systems",
        "yazar": "Sriram Sankaranarayanan; Natasha Sharygina",
        "yil": 2023,
        "surum": "TACAS 2023, LNCS 13994, Part II",
        "karar": "ayir",
        "gerekce": "TACAS 2023 yazılım doğrulama konferansı bildirileri (konu dışı)",
    },
    {
        "eski_slug": "kalman-filtering-theory-and-practice",
        "yeni_slug": None,
        "baslik": "A Guide to MATLAB Object-Oriented Programming",
        "yazar": "Andy H. Register",
        "yil": 2007,
        "surum": None,
        "karar": "ayir",
        "gerekce": "Register, MATLAB nesne programlama kılavuzu (konu dışı)",
    },
    {
        "eski_slug": "probabilistic-robotics",
        "yeni_slug": None,
        "baslik": "A Probabilistic Theory of Pattern Recognition",
        "yazar": "Luc Devroye; Laszlo Gyorfi; Gabor Lugosi",
        "yil": 1996,
        "surum": None,
        "karar": "ayir",
        "gerekce": "Devroye vd., A Probabilistic Theory of Pattern Recognition (genel olasılık kuramı, konu dışı)",
    },
    {
        "eski_slug": "dynamics-of-atmospheric-flight",
        "yeni_slug": "etkin-reid-dynamics-of-flight",
        "baslik": "Dynamics of Flight: Stability and Control",
        "yazar": "Bernard Etkin; Lloyd Duff Reid",
        "yil": 1996,
        "surum": "3. baskı",
        "karar": "adini-duzelt",
        "gerekce": "Etkin & Reid, Dynamics of Flight: Stability and Control, 3. baskı (etiket 'Etkin, Dynamics of Atmospheric Flight' değil); atmosferik uçuş kitabı atmospheric-and-space-flight-dynamics içinde",
    },
]


def karar_tablosu_varsayilan() -> list:
    """Gömülü karar tablosunun kopyası (21 yanlış etiketli eser + dynamics-of-atmospheric-flight)."""
    return copy.deepcopy(_KARAR_TABLOSU)


def _karar_satiri_duzelt(satir: dict) -> dict:
    """CSV/sözlük satırını karar tablosu biçimine getir (yil int, boş → None)."""
    out = {}
    for k in KARAR_TABLOSU_BASLIKLARI:
        v = satir.get(k)
        if isinstance(v, str):
            v = v.strip()
            if v == "":
                v = None
        out[k] = v
    if out["yil"] is not None:
        try:
            out["yil"] = int(str(out["yil"]).strip()[:4])
        except Exception:
            out["yil"] = None
    if not out["karar"]:
        out["karar"] = "adini-duzelt" if out["yeni_slug"] else "ayir"
    if out["karar"] not in ("adini-duzelt", "ayir"):
        raise ValueError(f"geçersiz karar: {out['karar']!r} ({out['eski_slug']})")
    if out["karar"] == "adini-duzelt" and not out["yeni_slug"]:
        raise ValueError(f"adini-duzelt için yeni_slug gerekli: {out['eski_slug']}")
    out["gerekce"] = out["gerekce"] or ""
    return out


def karar_tablosu_oku(path, varsayilanla_birlestir: bool = True) -> list:
    """Karar tablosu CSV'sini oku. Sütunlar: eski_slug,yeni_slug,baslik,yazar,yil,
    surum,karar,gerekce. `varsayilanla_birlestir=True` ise aynı eski_slug satırları
    gömülü tabloyu değiştirir, yeni satırlar eklenir."""
    satirlar = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if not (r.get("eski_slug") or "").strip():
                continue
            satirlar.append(_karar_satiri_duzelt(r))
    if not varsayilanla_birlestir:
        return satirlar
    yeni = {r["eski_slug"]: r for r in satirlar}
    out = []
    for r in _KARAR_TABLOSU:
        out.append(copy.deepcopy(yeni.pop(r["eski_slug"], r)))
    out.extend(yeni.values())
    return out


def karar_tablosu_yaz(path, satirlar=None) -> Path:
    """Karar tablosunu CSV olarak yaz (şablon/inceleme için)."""
    satirlar = satirlar if satirlar is not None else karar_tablosu_varsayilan()
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(KARAR_TABLOSU_BASLIKLARI))
        w.writeheader()
        for r in satirlar:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in KARAR_TABLOSU_BASLIKLARI})
    return p


def esleme_varsayilan(tablo=None) -> dict:
    """{eski_slug: yeni_slug} — adını düzelt kararları."""
    tablo = tablo if tablo is not None else _KARAR_TABLOSU
    return {r["eski_slug"]: r["yeni_slug"] for r in tablo
            if r.get("karar") == "adini-duzelt" and r.get("yeni_slug") and r.get("eski_slug")}


def ayrilan_varsayilan(tablo=None) -> dict:
    """{eski_slug: gerekce} — ayrılan eser kararları."""
    tablo = tablo if tablo is not None else _KARAR_TABLOSU
    return {r["eski_slug"]: (r.get("gerekce") or "") for r in tablo if r.get("karar") == "ayir"}

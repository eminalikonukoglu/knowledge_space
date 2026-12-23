# -*- coding: utf-8 -*-
"""KOVAN — DOCX -> Markdown zengin donusturucu (OMML denklem, izlenen degisiklik, gomulu gorsel).

`metin_donustur.isle()` .docx dosyalarini bu module devreder. API:
  donustur(path, space=None, slug=None, motor="auto", tasvir=True) -> dict
      {"govde": <markdown>, "engine": "mammoth+python-docx"|"python-docx+xml"|"stdlib",
       "sayaclar": {"denklem", "silindi", "gorsel", "gorsel_tasvir"},
       "gorseller": [{"etiket","veri","uzanti","alt","genislik","yukseklik","dosya","tasvir"}]}
  stdlib_govde(path) -> str          : A yolu saf govde metni (dosya yazmaz; gorsel etiketi)
  omml_metin(el) / denklem_etiketi(el): OMML lineerlestirici (lxml/ElementTree dugumu)
  tablolari_duzelt(md) -> str        : markdownify'in bos baslikli pipe tablolarini duzeltir
  gorselleri_kaydet(records, space, slug, tasvir=True)
  gorsel_metni(rec) -> str           : md satiri (**Görsel gorselK:** ... veya [görsel: ...])

Yollar
------
B yolu (mammoth + python-docx + lxml; kutuphaneler varsa):
  1. word/document.xml (ve varsa footnotes/endnotes) lxml ile ON-ISLENIR:
     - `m:oMath` / `m:oMathPara` -> `[Denklem: <lineerlestirilmis>]` token'i,
     - izlenen silme `w:del` -> `[silindi: <metin>]` token'i (w:ins mammoth'ta zaten gelir),
     - gomulu gorsel (`w:drawing` / `w:pict` + `a:blip` / `v:imagedata`) -> gorsel token'i
       (mammoth'un `data:image/...;base64,...` gommesi engellenir).
  2. Degistirilmis zip bellekte mammoth'a verilir (baslik, liste, kalin/italik, tablo, dipnot,
     metin kutusu aynen mammoth'tan gelir). Token'lar markdown'da sonradan gercek metne cevrilir.
  3. python-docx (yoksa XML) ile ustbilgi/altbilgi, XML ile yorumlar eklenir; dipnotlar
     mammoth ciktisinda gelir.
A yolu (stdlib; mammoth/python-docx yoksa ya da motor="stdlib"):
  zipfile + xml.etree govde yuruyusu: basliklar, tablolar ("a | b" satirlari), OMML denklem,
  izlenen silme, gorsel etiketi. Ustbilgi/altbilgi/dipnot/yorum A yolunda eklenmez (eski davranis).

OMML lineerlestirme (yaklasik, LaTeX benzeri duz metin):
  m:r/m:t -> metin; m:f -> a/b veya (pay)/(payda); m:sSup -> taban^(us); m:sSub -> taban_(alt);
  m:sSubSup -> taban_(alt)^(us); m:sPre; m:rad -> √(x) / ⁿ√(x); m:nary -> ∑_(alt)^(ust) govde;
  m:d -> (a, b) (begChr/endChr/sepChr); m:m -> [a, b; c, d]; m:func -> sin(x); m:limLow/limUpp;
  m:acc -> hat(x)/vec(x)/...; m:bar -> bar(x); m:eqArr; m:groupChr; m:box/borderBox.

Gomulu gorsel kurali (diger donusturuculerle ortak):
  - Gorsel `<space>/sources/figures/<slug>/gorselK.<uzanti>` altina kaydedilir (space+slug verilirse).
  - md'ye base64 gomulmez; sade metin yazilir (ofis_donustur.GorselKutu ile ayni bicim):
      tasvir varsa : `**Görsel gorselK:** <alt> (<W>x<H>) — <tasvir>`
      tasvir yoksa : `**Görsel gorselK:** <alt> (<W>x<H>) — [görsel: gorselK (<W>x<H>)]`
      (alt metin yoksa alt kismi dusar; `[görsel: gorselK (<W>x<H>)]` yer tutucusu hep bulunur)
  - Tasvir: `gorsel_donustur.aciklama_uret(Path)` (lazy import). `KOVAN_GOMULU_GORSEL_TASVIR=0`
    (false/off/hayir) ise, API/goruntu hatasinda, PIL gorseli acamiyorsa veya herhangi bir
    kenar <64 px ise tasvir uretilmez. Dosya basina en fazla `KOVAN_GOMULU_GORSEL_MAX`
    (varsayilan 40) tasvir.
  - `donustur(..., space=None, slug=None)` saftir: diske yazmaz, API cagirmaz; gorseller yine
    `gorseller` listesinde (bayt + boyut + alt) doner.

Sinirlar: SmartArt/grafik (`c:chart` vb.) ve gomulu OLE nesneleri cikarilmaz; OMML lineerlestirme
yaklasiktir (bazi nadir yapilar `acc[...]`, `groupChr` gibi genel bicimle gosterilir); A yolu
ustbilgi/altbilgi/dipnot/yorum icermez.
"""
from __future__ import annotations

import io
import os
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
V_NS = "urn:schemas-microsoft-com:vml"
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"
XML_NS = "http://www.w3.org/XML/1998/namespace"

GORSEL_MIN_PIKSEL = 64
GORSEL_MAKS_VARSAYILAN = 40
GORSEL_TASVIR_ENV = "KOVAN_GOMULU_GORSEL_TASVIR"
GORSEL_MAKS_ENV = "KOVAN_GOMULU_GORSEL_MAX"
GORSEL_UZANTILARI = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff", ".tif",
                     ".heic", ".avif")
GORSEL_KAYIT_UZANTILARI = GORSEL_UZANTILARI + (".svg", ".emf", ".wmf")
_EMU_PIKSEL = 9525.0
_KAPALI_DEGERLER = ("0", "false", "off", "no", "hayir", "hayır", "kapali", "kapalı")


# --------------------------------------------------------------------------- #
# Kucuk XML yardimcilari
# --------------------------------------------------------------------------- #
def _yerel(tag) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def _ns(tag) -> str:
    if isinstance(tag, str) and tag.startswith("{"):
        return tag[1:].split("}", 1)[0]
    return ""


def _q(ns: str, ad: str) -> str:
    return f"{{{ns}}}{ad}"


# --------------------------------------------------------------------------- #
# OMML (Office Math Markup Language) -> duz metin / LaTeX benzeri lineer bicim
# --------------------------------------------------------------------------- #
_OMML_KAPSAYICI = frozenset({"oMath", "oMathPara", "e", "num", "den", "sup", "sub", "lim",
                             "deg", "fName", "mr"})
_SUP_MAP = str.maketrans("0123456789+-=()ni", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ")
_SUP_KARAKTER = set("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ")
_SADE_DESEN = re.compile(r"^[A-Za-z0-9.]+$")
_AKSAN_AD = {
    "\u0302": "hat", "^": "hat", "\u0304": "bar", "\u0305": "bar", "\u00af": "bar",
    "\u20d7": "vec", "\u2192": "vec", "\u0307": "dot", "\u0308": "ddot",
    "\u0303": "tilde", "\u0301": "acute", "\u0300": "grave", "\u0306": "breve",
    "\u030c": "check",
}


def _val_attr(el, varsayilan=None):
    """m:val (veya val) ozniteligi; yoksa varsayilan."""
    for k, v in el.attrib.items():
        if _yerel(k) == "val":
            return v
    return varsayilan


def _m_cocuk(el, ad: str):
    for c in el:
        if _yerel(c.tag) == ad:
            return c
    return None


def _m_ic(el, ad: str) -> str:
    c = _m_cocuk(el, ad)
    if c is None:
        return ""
    return "".join(_omml_dugum(x) for x in c)


def _m_sade_mi(s: str) -> bool:
    return bool(s) and bool(_SADE_DESEN.match(s))


def _omml_dugum(el) -> str:
    """Tek OMML dugumunu lineer bicime cevirir (bilinmeyen yapilarda cocuklari sirayla)."""
    ad = _yerel(el.tag)
    if not ad or ad.endswith("Pr"):
        return ""
    if ad == "oMathPara":
        return ", ".join(x for x in (_omml_dugum(c) for c in el if _yerel(c.tag) == "oMath") if x)
    if ad in _OMML_KAPSAYICI:
        return "".join(_omml_dugum(c) for c in el)
    if ad == "r":
        return "".join((c.text or "") for c in el if _yerel(c.tag) == "t")
    if ad == "t":
        return el.text or ""
    if ad == "f":
        num, den = _m_ic(el, "num"), _m_ic(el, "den")
        if not num and not den:
            return ""
        if _m_sade_mi(num) and _m_sade_mi(den):
            return f"{num}/{den}"
        return f"({num})/({den})"
    if ad in ("sSup", "sSub", "sSubSup"):
        taban = _m_ic(el, "e")
        if not taban:
            t = ""
        elif _m_sade_mi(taban) or (taban.startswith("(") and taban.endswith(")")):
            t = taban
        else:
            t = f"({taban})"
        alt = _m_ic(el, "sub") if ad in ("sSub", "sSubSup") else ""
        ust = _m_ic(el, "sup") if ad in ("sSup", "sSubSup") else ""
        out = t
        if alt:
            out += f"_({alt})"
        if ust:
            out += f"^({ust})"
        return out
    if ad == "sPre":
        alt, ust, taban = _m_ic(el, "sub"), _m_ic(el, "sup"), _m_ic(el, "e")
        out = ""
        if alt:
            out += f"_({alt})"
        if ust:
            out += f"^({ust})"
        return out + taban
    if ad == "rad":
        derece, ic = _m_ic(el, "deg"), _m_ic(el, "e")
        if derece:
            us = derece.translate(_SUP_MAP)
            if not us or any(ch not in _SUP_KARAKTER for ch in us):
                us = f"({derece})"
            return f"{us}√({ic})"
        return f"√({ic})"
    if ad == "nary":
        pr = _m_cocuk(el, "naryPr")
        isaret, alt_gizli, ust_gizli = "∫", False, False
        if pr is not None:
            chr_el = _m_cocuk(pr, "chr")
            if chr_el is not None:
                isaret = _val_attr(chr_el, "∫") or ""
            for ad2, hangi in (("subHide", "alt"), ("supHide", "ust")):
                e2 = _m_cocuk(pr, ad2)
                if e2 is not None and str(_val_attr(e2, "0")).lower() in ("1", "true", "on"):
                    if hangi == "alt":
                        alt_gizli = True
                    else:
                        ust_gizli = True
        alt = "" if alt_gizli else _m_ic(el, "sub")
        ust = "" if ust_gizli else _m_ic(el, "sup")
        govde = _m_ic(el, "e")
        out = isaret
        if alt:
            out += f"_({alt})"
        if ust:
            out += f"^({ust})"
        if govde:
            out += f" {govde}"
        return out
    if ad == "d":
        pr = _m_cocuk(el, "dPr")
        beg, end, sep = "(", ")", "|"
        if pr is not None:
            for ad2, hangi in (("begChr", "beg"), ("endChr", "end"), ("sepChr", "sep")):
                e2 = _m_cocuk(pr, ad2)
                if e2 is not None:
                    v = _val_attr(e2, None)
                    if v is not None:
                        if hangi == "beg":
                            beg = v
                        elif hangi == "end":
                            end = v
                        else:
                            sep = v
        parcalar = [_omml_dugum(c) for c in el if _yerel(c.tag) == "e"]
        if sep in ("", "|"):
            ara = ", "
        elif sep.endswith(" "):
            ara = sep
        else:
            ara = f"{sep} "
        return f"{beg}{ara.join(parcalar)}{end}"
    if ad == "m":
        satirlar = []
        for mr in el:
            if _yerel(mr.tag) != "mr":
                continue
            hucreler = [_omml_dugum(c) for c in mr if _yerel(c.tag) == "e"]
            satirlar.append(", ".join(hucreler))
        return "[" + "; ".join(s for s in satirlar if s) + "]"
    if ad == "eqArr":
        satirlar = [_omml_dugum(c) for c in el if _yerel(c.tag) == "e"]
        return " ; ".join(s for s in satirlar if s)
    if ad == "func":
        ad_txt, govde = _m_ic(el, "fName"), _m_ic(el, "e")
        if not ad_txt:
            return govde
        if not govde:
            return ad_txt
        if ad_txt.startswith("lim") or ad_txt.endswith("_)") or ad_txt in (
                "max", "min", "sup", "inf", "det"):
            return f"{ad_txt} {govde}"
        return f"{ad_txt}({govde})"
    if ad == "limLow":
        taban, lim = _m_ic(el, "e"), _m_ic(el, "lim")
        return f"{taban}_({lim})" if lim else taban
    if ad == "limUpp":
        taban, lim = _m_ic(el, "e"), _m_ic(el, "lim")
        return f"{taban}^({lim})" if lim else taban
    if ad == "acc":
        pr = _m_cocuk(el, "accPr")
        isaret = "\u0302"
        if pr is not None:
            c = _m_cocuk(pr, "chr")
            if c is not None:
                isaret = _val_attr(c, "\u0302") or "\u0302"
        ad_txt = _AKSAN_AD.get(isaret, f"acc[{isaret}]")
        return f"{ad_txt}({_m_ic(el, 'e')})"
    if ad == "bar":
        return f"bar({_m_ic(el, 'e')})"
    if ad == "groupChr":
        pr = _m_cocuk(el, "groupChrPr")
        isaret = "\u23df"
        if pr is not None:
            c = _m_cocuk(pr, "chr")
            if c is not None:
                isaret = _val_attr(c, "\u23df") or "\u23df"
        return f"{isaret}({_m_ic(el, 'e')})"
    if ad == "box":
        return f"box({_m_ic(el, 'e')})"
    if ad == "borderBox":
        return f"borderBox({_m_ic(el, 'e')})"
    if ad == "phant":
        return ""
    return "".join(_omml_dugum(c) for c in el)


def omml_metin(el) -> str:
    """OMML dugumunu (m:oMath / m:oMathPara) duz metne lineerlestirir."""
    try:
        s = _omml_dugum(el)
    except Exception:
        return ""
    return re.sub(r"\s+", " ", s).strip()


def denklem_etiketi(el) -> str:
    """OMML dugumu -> '[Denklem: <lineer>]' (bos lineerlesirse '[Denklem]')."""
    s = omml_metin(el)
    return f"[Denklem: {s}]" if s else "[Denklem]"


# --------------------------------------------------------------------------- #
# Token kaydi (mammoth ciktisinda guvenle tasinacak alfanumerik yer tutucular)
# --------------------------------------------------------------------------- #
class _Tokenlar:
    """Belge icindeki ozel ogeler icin tekil alfanumerik token uretir ve metnini tutar.

    kayit: token -> (tip, veri); tip "EQ" (denklem metni), "DEL" (silindi metni), "IMG" (gorsel kaydi).
    """

    def __init__(self, yasak: str = ""):
        self.yasak = yasak or ""
        self._kullanilan: set = set()
        self.sayac: dict = {}
        self.kayit: dict = {}

    def ekle(self, tip: str, veri) -> str:
        i = self.sayac.get(tip, 0) + 1
        while True:
            tok = f"KOVNTK{tip}{i:04d}Q"
            if tok not in self.yasak and tok not in self._kullanilan:
                break
            i += 1
        self.sayac[tip] = i
        self._kullanilan.add(tok)
        self.kayit[tok] = (tip, veri)
        return tok


def _token_metni(tip: str, veri) -> str:
    if tip == "IMG":
        return gorsel_metni(veri)
    return str(veri)


def tokenlari_uygula(metin: str, tokenlar) -> str:
    """Tokenlari gercek metinlerine cevirir (denklem, silindi, gorsel satiri).

    Gorsel satiri kendi paragrafinda baslar: mammoth gorsel-paragrafini onceki paragrafa
    yapistirabildigi icin token'in iki yanina (gerekiyorsa) bos satir eklenir.
    """
    if not metin or tokenlar is None or not tokenlar.kayit:
        return metin
    for tok, (tip, veri) in tokenlar.kayit.items():
        if tok not in metin:
            continue
        yer = _token_metni(tip, veri)
        if tip != "IMG":
            metin = metin.replace(tok, yer)
            continue
        parcalar = metin.split(tok)
        yeni = parcalar[0]
        for parca in parcalar[1:]:
            once = "\n\n" if yeni and not yeni.endswith("\n") else ""
            sonra = "\n\n" if parca and not parca.startswith("\n") else ""
            yeni += once + yer + sonra + parca
        metin = yeni
    return metin


# --------------------------------------------------------------------------- #
# Gomulu gorseller: kayit, kaydetme, tasvir, md satiri
# --------------------------------------------------------------------------- #
def _env_tasvir_acik() -> bool:
    v = os.environ.get(GORSEL_TASVIR_ENV)
    if v is None:
        return True
    return v.strip().lower() not in _KAPALI_DEGERLER


def _env_tasvir_maks() -> int:
    v = os.environ.get(GORSEL_MAKS_ENV)
    if v is None or not str(v).strip():
        return GORSEL_MAKS_VARSAYILAN
    try:
        return max(0, int(str(v).strip()))
    except (TypeError, ValueError):
        return GORSEL_MAKS_VARSAYILAN


def _gorsel_boyut_ve_tur(veri: bytes):
    """PIL varsa (genislik, yukseklik, uzanti) dondurur; yoksa (0, 0, None)."""
    try:
        from PIL import Image
        with Image.open(io.BytesIO(veri)) as im:
            w, h = im.size
            fmt = (im.format or "").lower()
        ext = {"jpeg": ".jpg", "png": ".png", "gif": ".gif", "bmp": ".bmp", "webp": ".webp",
               "tiff": ".tiff", "heif": ".heic", "avif": ".avif"}.get(fmt)
        return int(w), int(h), ext
    except Exception:
        return 0, 0, None


def _gorsel_kaydi(etiket: str, veri: bytes, uzanti, alt, genislik: int, yukseklik: int) -> dict:
    uz = (uzanti or "").lower()
    if uz and not uz.startswith("."):
        uz = "." + uz
    pw, ph, pil_ext = _gorsel_boyut_ve_tur(veri)
    if uz not in GORSEL_KAYIT_UZANTILARI:
        uz = pil_ext or ".bin"
    gen = int(genislik or 0) or pw
    yuk = int(yukseklik or 0) or ph
    return {"etiket": etiket, "veri": veri, "uzanti": uz, "alt": (alt or "").strip() or None,
            "genislik": int(gen), "yukseklik": int(yuk), "pil": bool(pw and ph),
            "dosya": None, "tasvir": None}


def _tasvir_uret(dosya: Path):
    """gorsel_donustur.aciklama_uret (lazy import) -> metin veya None (hata/kapali/bos)."""
    if not _env_tasvir_acik():
        return None
    try:
        import gorsel_donustur as gd
    except Exception:
        return None
    fn = getattr(gd, "aciklama_uret", None)
    if not callable(fn):
        return None
    try:
        sonuc = fn(Path(dosya))
    except Exception:
        return None
    if not isinstance(sonuc, dict) or sonuc.get("hata"):
        return None
    metin = str(sonuc.get("metin") or "").strip()
    if not metin:
        return None
    return re.sub(r"\s+", " ", metin).strip()


def _guvenli_slug(slug) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", str(slug or "")).strip("-.")
    return s or "belge"


def gorselleri_kaydet(records: list, space, slug, tasvir: bool = True) -> None:
    """Gorselleri `<space>/sources/figures/<slug>/gorselK.<uzanti>` altina yazar ve tasvir uretir.

    Kayitlari yerinde gunceller: "dosya" (space'e gore relatif yol) ve "tasvir" (varsa metin).
    space/slug verilmezse hicbir sey yapmaz (donustur saf kalir).
    """
    if not records or space is None or not slug:
        return
    hedef_klasor = Path(space) / "sources" / "figures" / _guvenli_slug(slug)
    try:
        hedef_klasor.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    acik = bool(tasvir) and _env_tasvir_acik()
    maks = _env_tasvir_maks() if acik else 0
    uretilen = 0
    for rec in records:
        etiket = rec.get("etiket") or "gorsel1"
        uz = rec.get("uzanti") or ".bin"
        ad = f"{etiket}{uz}"
        dosya = hedef_klasor / ad
        try:
            dosya.write_bytes(rec.get("veri") or b"")
        except OSError:
            rec["dosya"] = None
            continue
        rec["dosya"] = f"sources/figures/{_guvenli_slug(slug)}/{ad}"
        if not acik or uretilen >= maks:
            continue
        gen, yuk = int(rec.get("genislik") or 0), int(rec.get("yukseklik") or 0)
        if min(gen, yuk) < GORSEL_MIN_PIKSEL or not rec.get("pil"):
            continue  # <64 px ya da PIL'in acamadigi raster olmayan gorsel -> tasvir yok
        if str(uz).lower() not in GORSEL_UZANTILARI:
            continue
        metin = _tasvir_uret(dosya)
        if metin:
            rec["tasvir"] = metin
            uretilen += 1


def gorsel_metni(rec: dict) -> str:
    """Gorsel kaydi -> markdown satiri (ofis_donustur.GorselKutu bicimiyle ayni).

    Tasvirli: `**Görsel gorselK:** <alt> (WxH) — <tasvir>`
    Tasvirsiz: `**Görsel gorselK:** <alt> (WxH) — [görsel: gorselK (WxH)]` (alt yoksa duser).
    """
    etiket = rec.get("etiket") or "gorsel1"
    w, h = int(rec.get("genislik") or 0), int(rec.get("yukseklik") or 0)
    alt = (rec.get("alt") or "").strip()
    tasvir = (rec.get("tasvir") or "").strip()
    boyut = f"({w}x{h})"
    if tasvir:
        orta = f"{alt} " if alt else ""
        return f"**Görsel {etiket}:** {orta}{boyut} — {tasvir}"
    parca = ([alt] if alt else []) + [boyut, f"— [görsel: {etiket} {boyut}]"]
    return f"**Görsel {etiket}:** " + " ".join(parca)


def _vml_olcu(style: str, ad: str) -> int:
    """VML style='width:180pt;height:90pt' -> piksel (yaklasik)."""
    m = re.search(rf"(?:^|;)\s*{ad}\s*:\s*([\d.]+)\s*(pt|px|in|cm|mm)?", style or "", re.I)
    if not m:
        return 0
    try:
        deger = float(m.group(1))
    except ValueError:
        return 0
    birim = (m.group(2) or "px").lower()
    carpan = {"px": 1.0, "pt": 96.0 / 72.0, "in": 96.0, "cm": 96.0 / 2.54, "mm": 96.0 / 25.4}[birim]
    return int(round(deger * carpan))


def _gorsel_bul(el, rel: dict, veri: dict, etiket: str):
    """w:drawing / w:pict icindeki ilk gomulu gorseli bulur -> gorsel kaydi veya None.

    rel: part'in iliski haritasi (rId -> zip icindeki hedef yol); veri: zip icerikleri (medya dahil).
    """
    rid = ""
    alt = ""
    gen = 0
    yuk = 0
    for x in el.iter():
        ad = _yerel(x.tag)
        if not ad:
            continue
        if ad == "blip":
            for k, v in x.attrib.items():
                kl = _yerel(k)
                if kl == "embed" and v:
                    rid = v
                elif kl == "link" and v and not rid:
                    rid = v
        elif ad == "imagedata":
            for k, v in x.attrib.items():
                if _yerel(k) == "id" and v and not rid:
                    rid = v
        elif ad == "docPr":
            d = (x.get("descr") or "").strip()
            if d:
                alt = d
            elif not alt:
                t = (x.get("title") or "").strip()
                if t:
                    alt = t
        elif ad == "extent" and _ns(x.tag) == WP_NS:
            try:
                cx, cy = int(x.get("cx") or 0), int(x.get("cy") or 0)
                gen = gen or int(round(cx / _EMU_PIKSEL))
                yuk = yuk or int(round(cy / _EMU_PIKSEL))
            except (TypeError, ValueError):
                pass
        elif ad == "shape":
            if not alt:
                alt = (x.get("alt") or "").strip()
            if not gen:
                st = x.get("style") or ""
                gen = gen or _vml_olcu(st, "width")
                yuk = yuk or _vml_olcu(st, "height")
    if not rid:
        return None
    hedef = rel.get(rid)
    if not hedef or hedef not in veri:
        return None
    bayt = veri[hedef]
    if not bayt:
        return None
    ad = hedef.rsplit("/", 1)[-1]
    uzanti = "." + ad.rsplit(".", 1)[-1].lower() if "." in ad else ""
    return _gorsel_kaydi(etiket, bayt, uzanti, alt, gen, yuk)


# --------------------------------------------------------------------------- #
# Markdown yardimcilari: HTML -> md (markdownify / stdlib yedek), tablo duzeltme
# --------------------------------------------------------------------------- #
_HTML_ATILAN = ("script", "style", "noscript", "template", "iframe", "object", "embed",
                "svg", "canvas")


def _md_sadelestir(md: str) -> str:
    md = (md or "").replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    md = re.sub(r"[ \t]+\n", "\n", md)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip()


def _basit_html_md(html_text: str) -> str:
    """bs4/markdownify yoksa stdlib HTMLParser ile kaba HTML -> Markdown."""
    from html.parser import HTMLParser

    class _P(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.out, self.atla, self.hucre = [], 0, []

        def handle_starttag(self, tag, attrs):
            if tag in _HTML_ATILAN:
                self.atla += 1
            elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                self.out.append("\n\n" + "#" * int(tag[1]) + " ")
            elif tag == "p":
                self.out.append("\n\n")
            elif tag == "br":
                self.out.append("\n")
            elif tag == "li":
                self.out.append("\n- ")
            elif tag == "tr":
                self.out.append("\n")
                self.hucre = []
            elif tag in ("td", "th"):
                self.hucre.append("")
            elif tag in ("strong", "b"):
                self.out.append("**")
            elif tag in ("em", "i"):
                self.out.append("*")

        def handle_endtag(self, tag):
            if tag in _HTML_ATILAN and self.atla > 0:
                self.atla -= 1
            elif tag in ("strong", "b"):
                self.out.append("**")
            elif tag in ("em", "i"):
                self.out.append("*")
            elif tag in ("td", "th") and self.hucre:
                self.out.append(self.hucre[-1].strip() + " | ")

        def handle_data(self, data):
            if self.atla:
                return
            if self.hucre:
                self.hucre[-1] += data
            else:
                self.out.append(data)

    p = _P()
    try:
        p.feed(html_text or "")
        p.close()
    except Exception:
        return _md_sadelestir(re.sub(r"<[^>]+>", " ", html_text or ""))
    return _md_sadelestir("".join(p.out))


def _html_md(html: str) -> str:
    """mammoth HTML -> markdown (markdownify varsa onu, yoksa stdlib yedek)."""
    html = html or ""
    md = None
    try:
        import markdownify
        try:
            md = markdownify.markdownify(html, heading_style="ATX", bullets="-",
                                         strong_em_symbol="*", escape_asterisks=False,
                                         escape_underscores=False)
        except TypeError:
            md = markdownify.markdownify(html, heading_style="ATX", bullets="-")
    except ImportError:
        md = None
    if md is None:
        md = _basit_html_md(html)
    return _md_sadelestir(md)


_PIPE_SATIR_DESEN = re.compile(r"^\s*\|.*\|\s*$")
_AYIRAC_HUCRE_DESEN = re.compile(r"^:?-{2,}:?$")


def _pipe_hucre(satir: str) -> list:
    s = satir.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [h.strip() for h in re.split(r"(?<!\\)\|", s)]


def _pipe_satir_kur(hucreler: list) -> str:
    return "| " + " | ".join(hucreler) + " |"


def _pipe_kacis(hucre: str) -> str:
    return re.sub(r"(?<!\\)\|", r"\\|", hucre)


def _ayirac_mi(hucreler: list) -> bool:
    return bool(hucreler) and all(_AYIRAC_HUCRE_DESEN.match(x.strip()) for x in hucreler)


def _tablo_blok_duzelt(blok: list) -> list:
    """Pipe tablo blogunu duzelt: bos baslik satirini ilk veri satiriyla degistir,
    ayiraci baslikla ayni sutun sayisinda yeniden kur, hucre icindeki '|' kacisla."""
    satirlar = [_pipe_hucre(s) for s in blok]
    if not satirlar:
        return []
    ayirac_idx = None
    for i in range(1, len(satirlar)):
        if _ayirac_mi(satirlar[i]):
            ayirac_idx = i
            break
    if ayirac_idx == 1:
        baslik = satirlar[0]
        veri = satirlar[2:]
        if not any(x.strip() for x in baslik):
            if not veri:
                return []
            baslik = veri[0]
            veri = veri[1:]
    else:
        baslik = satirlar[0]
        veri = [r for r in satirlar[1:] if not _ayirac_mi(r)]
    n = max([len(baslik)] + [len(r) for r in veri])
    baslik = [_pipe_kacis(x) for x in (baslik + [""] * (n - len(baslik)))]
    cikti = [_pipe_satir_kur(baslik), "| " + " | ".join("---" for _ in range(n)) + " |"]
    if not any(x.strip() for x in baslik) and not veri:
        return []
    for r in veri:
        r = [_pipe_kacis(x) for x in (r + [""] * (n - len(r)))]
        cikti.append(_pipe_satir_kur(r))
    return cikti


def tablolari_duzelt(md: str) -> str:
    """Markdown pipe tablolarini duzelt (markdownify bos baslik satiri uretir; hucre '|' kacisi)."""
    if not md or "|" not in md:
        return md
    satirlar = md.split("\n")
    out, i = [], 0
    while i < len(satirlar):
        if _PIPE_SATIR_DESEN.match(satirlar[i]):
            j = i
            while j < len(satirlar) and _PIPE_SATIR_DESEN.match(satirlar[j]):
                j += 1
            out.extend(_tablo_blok_duzelt(satirlar[i:j]))
            i = j
        else:
            out.append(satirlar[i])
            i += 1
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# Zip / XML parcalari, iliskiler
# --------------------------------------------------------------------------- #
def _rels_yolu(part: str) -> str:
    dizin, _, ad = part.rpartition("/")
    return f"{dizin}/_rels/{ad}.rels" if dizin else f"_rels/{ad}.rels"


def _rels_coz(z, adlar: set, part: str) -> dict:
    """part'in .rels dosyasindan rId -> zip icindeki hedef yol (harici hedefler atlanir)."""
    out = {}
    rp = _rels_yolu(part)
    if rp not in adlar:
        return out
    try:
        root = ET.fromstring(z.read(rp))
    except Exception:
        return out
    for ch in root.iter():
        if _yerel(ch.tag) != "Relationship":
            continue
        rid = ch.get("Id") or ""
        target = ch.get("Target") or ""
        if not rid or not target or (ch.get("TargetMode") or "").lower() == "external":
            continue
        if target.startswith("/"):
            hedef = target.lstrip("/")
        else:
            hedef = posixpath.normpath(posixpath.join(posixpath.dirname(part), target))
        out[rid] = hedef
    return out


def _docx_parcalari_oku(path):
    """docx zip'ini acar -> (veri: {ad: bytes}, rels: {part: {rId: hedef}}).

    Bozuk zip -> ValueError("gecersiz docx (zip): ..."), document.xml yoksa ValueError.
    veri: document.xml + footnotes/endnotes/comments + header*/footer* + iliskilerin
    gosterdigi medya dosyalari.
    """
    path = Path(path)
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        raise ValueError(f"gecersiz docx (zip): {e}") from e
    with z:
        try:
            adlar = set(z.namelist())
        except Exception as e:
            raise ValueError(f"gecersiz docx (zip): {e}") from e
        if "word/document.xml" not in adlar:
            raise ValueError("word/document.xml yok")
        xml_adlari = ["word/document.xml"]
        for ad in sorted(adlar):
            if ad in ("word/footnotes.xml", "word/endnotes.xml", "word/comments.xml"):
                xml_adlari.append(ad)
            elif re.match(r"^word/(header|footer)\d*\.xml$", ad):
                xml_adlari.append(ad)
        veri = {}
        for ad in xml_adlari:
            try:
                veri[ad] = z.read(ad)
            except Exception:
                if ad == "word/document.xml":
                    raise ValueError(f"gecersiz docx (zip): {ad} okunamadi")
        rels = {}
        for ad in ("word/document.xml", "word/footnotes.xml", "word/endnotes.xml"):
            if ad in veri:
                rels[ad] = _rels_coz(z, adlar, ad)
        gerekli = set()
        for r in rels.values():
            gerekli.update(r.values())
        for ad in sorted(gerekli):
            if ad in adlar and ad.startswith("word/media/") and ad not in veri:
                try:
                    veri[ad] = z.read(ad)
                except Exception:
                    pass
        return veri, rels


def _yeni_zip_bytes(path, degisen: dict) -> bytes:
    """Orijinal docx zip'ini kopyalar; `degisen` {ad: yeni_bytes} parcalarini degistirir."""
    buf = io.BytesIO()
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            icerik = degisen.get(info.filename)
            if icerik is None:
                icerik = zin.read(info.filename)
            yeni = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            yeni.compress_type = (info.compress_type if info.compress_type in
                                  (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) else zipfile.ZIP_DEFLATED)
            yeni.external_attr = info.external_attr
            yeni.internal_attr = info.internal_attr
            yeni.create_system = info.create_system
            zout.writestr(yeni, icerik)
    return buf.getvalue()


def _lxml_etree():
    try:
        from lxml import etree
        return etree
    except Exception:
        return None


# --------------------------------------------------------------------------- #
# B yolu on-isleme (lxml): w:del, m:oMath, w:drawing/w:pict -> token
# --------------------------------------------------------------------------- #
def _lxml_run(etree, metin: str):
    r = etree.Element(_q(W_NS, "r"))
    t = etree.SubElement(r, _q(W_NS, "t"))
    t.set(_q(XML_NS, "space"), "preserve")
    t.text = metin
    return r


def _bagli(el, root) -> bool:
    try:
        return el.getroottree().getroot() is root
    except Exception:
        return False


def _mc_fallback_icinde(el) -> bool:
    x = el.getparent()
    while x is not None:
        if _yerel(x.tag) == "Fallback" and _ns(x.tag) == MC_NS:
            return True
        x = x.getparent()
    return False


def _b_gorsel_degistir(etree, el, tok: str) -> None:
    """Gorsel elemanini (mc:AlternateContent sarmaliyla birlikte) token metnine cevirir."""
    hedef = el
    ust = hedef.getparent()
    while ust is not None and _ns(ust.tag) == MC_NS and _yerel(ust.tag) in ("Choice",
                                                                             "AlternateContent"):
        hedef = ust
        ust = hedef.getparent()
    if ust is not None and _ns(ust.tag) == W_NS and _yerel(ust.tag) == "r":
        t = etree.Element(_q(W_NS, "t"))
        t.set(_q(XML_NS, "space"), "preserve")
        t.text = tok
        hedef.addprevious(t)
        hedef.getparent().remove(hedef)
    else:
        run = _lxml_run(etree, tok)
        hedef.addprevious(run)
        hedef.getparent().remove(hedef)


def _b_parca_isle(etree, root, part: str, veri: dict, rel: dict, tokenlar: _Tokenlar,
                  gorseller: list, sayaclar: dict) -> None:
    """Bir XML parcasi (document/footnotes/endnotes) uzerinde 3 on-isleme yapar."""
    W = f"{{{W_NS}}}"
    # 1) izlenen silmeler: w:del -> [silindi: ...] token'i (w:pPr/w:rPr icindekiler atlanir)
    for el in list(root.iter(W + "del")):
        if not _bagli(el, root):
            continue
        atla = False
        x = el.getparent()
        while x is not None:
            adx = _yerel(x.tag)
            if adx.endswith("Pr") or adx in ("del", "moveFrom", "moveTo"):
                atla = True
                break
            x = x.getparent()
        if atla:
            continue
        parcalar = []
        for t in el.iter():
            if _yerel(t.tag) in ("delText", "t"):
                parcalar.append(t.text or "")
        metin = re.sub(r"\s+", " ", "".join(parcalar)).strip()
        etiket = f"[silindi: {metin}]" if metin else "[silindi]"
        tok = tokenlar.ekle("DEL", etiket)
        run = _lxml_run(etree, tok)
        el.addprevious(run)
        el.getparent().remove(el)
        sayaclar["silindi"] += 1
    # 2) OMML denklemler: m:oMathPara / m:oMath -> [Denklem: ...] token'i
    for el in list(root.iter()):
        ad = _yerel(el.tag)
        if ad not in ("oMathPara", "oMath") or not _bagli(el, root):
            continue
        if ad == "oMath":
            ust = el.getparent()
            if ust is not None and _yerel(ust.tag) == "oMathPara":
                continue  # oMathPara ile birlikte islenecek
        tok = tokenlar.ekle("EQ", denklem_etiketi(el))
        run = _lxml_run(etree, tok)
        el.addprevious(run)
        el.getparent().remove(el)
        sayaclar["denklem"] += 1
    # 3) gomulu gorseller: w:drawing / w:pict -> gorsel token'i (base64 gomme engellenir)
    for el in list(root.iter()):
        ad = _yerel(el.tag)
        if ad not in ("drawing", "pict") or _ns(el.tag) != W_NS:
            continue
        if not _bagli(el, root) or _mc_fallback_icinde(el):
            continue
        rec = _gorsel_bul(el, rel, veri, f"gorsel{len(gorseller) + 1}")
        if rec is None:
            continue  # gorsel degil (metin kutusu/sekil/grafik): mammoth karar versin
        gorseller.append(rec)
        tok = tokenlar.ekle("IMG", rec)
        _b_gorsel_degistir(etree, el, tok)
        sayaclar["gorsel"] += 1


def _pydocx_var() -> bool:
    try:
        import docx  # noqa: F401
        return True
    except Exception:
        return False


def _mammoth_govde(path, veri: dict, rels: dict):
    """B yolu: on-islenmis docx'i mammoth'a verir -> sonuc sozlugu veya None (mammoth yok/olamadi)."""
    etree = _lxml_etree()
    if etree is None:
        return None
    try:
        import mammoth
    except Exception:
        return None
    yasak = "".join(v.decode("utf-8", "ignore") for ad, v in veri.items() if ad.endswith(".xml"))
    tokenlar = _Tokenlar(yasak)
    gorseller, sayaclar = [], {"denklem": 0, "silindi": 0, "gorsel": 0}
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True)
    kokler = {}
    for ad in ("word/document.xml", "word/footnotes.xml", "word/endnotes.xml"):
        if ad not in veri:
            continue
        try:
            kok = etree.fromstring(veri[ad], parser=parser)
        except Exception as e:
            if ad == "word/document.xml":
                raise ValueError(f"gecersiz document.xml: {e}") from e
            continue
        kokler[ad] = kok
        try:
            _b_parca_isle(etree, kok, ad, veri, rels.get(ad) or {}, tokenlar, gorseller, sayaclar)
        except Exception:
            return None
    try:
        degisen = {ad: etree.tostring(kok, xml_declaration=True, encoding="UTF-8",
                                      standalone=True) for ad, kok in kokler.items()}
        yeni = _yeni_zip_bytes(path, degisen)
        html = (mammoth.convert_to_html(io.BytesIO(yeni)).value or "").strip()
    except Exception:
        return None
    if not html:
        return None
    return {"md": _html_md(html), "tokenlar": tokenlar, "gorseller": gorseller,
            "sayaclar": sayaclar,
            "engine": "mammoth+python-docx" if _pydocx_var() else "mammoth+xml"}


# --------------------------------------------------------------------------- #
# python-docx yedegi (mammoth yok/olamadi) + ustbilgi/altbilgi/yorum/dipnot
# --------------------------------------------------------------------------- #
def _pydocx_govde(path) -> str:
    """python-docx ile kaba govde (bicim/denklem/gorsel yok; mammoth yedegi)."""
    from docx import Document
    d = Document(str(path))
    out = []
    for p in d.paragraphs:
        t = (p.text or "").strip()
        if not t:
            continue
        try:
            stil = ((p.style.name if p.style is not None else "") or "").strip().lower()
        except Exception:
            stil = ""
        m = re.match(r"(?:heading|baslik|başlık)\s*(\d+)", stil)
        if stil == "title":
            out.append("# " + t)
        elif m:
            out.append("#" * max(1, min(6, int(m.group(1)))) + " " + t)
        else:
            out.append(t)
    for tbl in d.tables:
        rows = []
        for row in tbl.rows:
            rows.append([re.sub(r"\s+", " ", c.text or "").strip() for c in row.cells])
        if rows:
            n = max(len(r) for r in rows)
            norm = [r + [""] * (n - len(r)) for r in rows]
            out.append("\n".join(_pipe_satir_kur([_pipe_kacis(x) for x in r]) for r in norm))
    return "\n\n".join(out)


def _pydocx_ustalt(path):
    """(ustbilgi listesi, altbilgi listesi); python-docx yok/acilamazsa (None, None)."""
    try:
        from docx import Document
    except Exception:
        return None, None
    try:
        d = Document(str(path))
    except Exception:
        return None, None
    ust, alt = [], []

    def ekle(liste, paragraflar):
        for p in paragraflar:
            t = re.sub(r"\s+", " ", p.text or "").strip()
            if t and t not in liste:
                liste.append(t)

    for s in d.sections:
        try:
            ekle(ust, s.header.paragraphs)
        except Exception:
            pass
        try:
            ekle(alt, s.footer.paragraphs)
        except Exception:
            pass
    return ust, alt


def _xml_liste(xml_bytes: bytes, etiket=None) -> list:
    """word/comments.xml, headerN.xml, footnotes.xml ... -> paragraf metinleri listesi.

    etiket verilirse (comment/footnote/endnote) yalniz o kok cocuklari geziIir; ayirici
    dipnotlar (separator/continuationSeparator, id -1/0) atlanir.
    """
    if not xml_bytes:
        return []
    try:
        try:
            from defusedxml.ElementTree import fromstring as _fs
        except ImportError:
            _fs = ET.fromstring
        root = _fs(xml_bytes)
    except Exception:
        return []
    out = []

    def p_metinler(el) -> list:
        res = []
        for p in el.iter():
            if _yerel(p.tag) != "p":
                continue
            parcalar = []
            for x in p.iter():
                lt = _yerel(x.tag)
                if lt == "t":
                    parcalar.append(x.text or "")
                elif lt == "tab":
                    parcalar.append("\t")
                elif lt in ("br", "cr"):
                    parcalar.append("\n")
            t = "".join(parcalar).strip()
            if t:
                res.append(t)
        return res

    if etiket:
        for c in root:
            if _yerel(c.tag) != etiket:
                continue
            typ = c.get(_q(W_NS, "type")) or ""
            if typ in ("separator", "continuationSeparator", "continuationNotice"):
                continue
            if etiket in ("footnote", "endnote") and (c.get(_q(W_NS, "id")) in ("-1", "0")):
                continue
            ps = p_metinler(c)
            if ps:
                out.append(re.sub(r"\s+", " ", " ".join(ps)).strip())
    else:
        ps = p_metinler(root)
        if ps:
            out.append(re.sub(r"\s+", " ", " ".join(ps)).strip())
    return out


def _ek_bolumler(path, veri: dict, mammoth_kullanildi: bool) -> list:
    """Ustbilgi/altbilgi/yorumlar (ve mammoth degilse dipnotlar) bolumleri."""
    try:
        ust, alt = _pydocx_ustalt(path)
    except Exception:
        ust, alt = None, None
    if ust is None:
        ust, alt = [], []
        for ad in sorted(a for a in veri if re.match(r"^word/header\d*\.xml$", a)):
            ust.extend(_xml_liste(veri[ad]))
        for ad in sorted(a for a in veri if re.match(r"^word/footer\d*\.xml$", a)):
            alt.extend(_xml_liste(veri[ad]))
    yorumlar = _xml_liste(veri.get("word/comments.xml"), "comment")
    dipnotlar = []
    if not mammoth_kullanildi:
        dipnotlar.extend(_xml_liste(veri.get("word/footnotes.xml"), "footnote"))
        dipnotlar.extend(_xml_liste(veri.get("word/endnotes.xml"), "endnote"))
    parcalar = []
    for baslik, satirlar in (("## Üstbilgi", ust), ("## Altbilgi", alt),
                             ("## Yorumlar", yorumlar), ("## Dipnotlar", dipnotlar)):
        if satirlar:
            parcalar.append(baslik + "\n" + "\n".join(satirlar))
    return parcalar


# --------------------------------------------------------------------------- #
# A yolu (stdlib: zipfile + xml.etree) — kutuphanesiz govde yuruyusu
# --------------------------------------------------------------------------- #
def _baslik_seviyesi_std(p) -> int:
    """w:pPr/w:pStyle 'Heading1'/'Title' ... -> 1..6 (yoksa 0)."""
    for ch in p:
        if _yerel(ch.tag) == "pPr" and _ns(ch.tag) == W_NS:
            for c2 in ch:
                if _yerel(c2.tag) == "pStyle" and _ns(c2.tag) == W_NS:
                    val = (c2.get(_q(W_NS, "val")) or "").strip()
                    low = val.lower()
                    if low == "title":
                        return 1
                    m = re.match(r"^(?:heading|baslik|başlık)\s*(\d+)", low)
                    if m:
                        return max(1, min(6, int(m.group(1))))
    return 0


def _stdlib_govde(veri: dict, rels: dict, tokenlar: _Tokenlar, gorseller: list,
                  sayaclar: dict) -> str:
    """Govde XML'ini stdlib ElementTree ile yurur: basliklar, tablolar, OMML, w:del, gorseller."""
    W = W_NS
    try:
        root = ET.fromstring(veri["word/document.xml"])
    except ET.ParseError as e:
        raise ValueError(f"gecersiz document.xml: {e}") from e
    body = None
    for ch in root:
        if _yerel(ch.tag) == "body" and _ns(ch.tag) == W:
            body = ch
            break
    if body is None:
        body = root
    rel = (rels or {}).get("word/document.xml", {})

    def p_metin(p) -> str:
        out = []

        def gez(e):
            ad = _yerel(e.tag)
            ns = _ns(e.tag)
            if not ad or ad.endswith("Pr"):
                return
            if ns == MC_NS and ad == "Fallback":
                return
            if ad in ("oMathPara", "oMath") and (ns == M_NS or "math" in ns):
                out.append(tokenlar.ekle("EQ", denklem_etiketi(e)))
                sayaclar["denklem"] += 1
                return
            if ad == "del" and ns == W:
                parcalar = [(x.text or "") for x in e.iter() if _yerel(x.tag) in ("delText", "t")]
                metin = re.sub(r"\s+", " ", "".join(parcalar)).strip()
                out.append(tokenlar.ekle("DEL", f"[silindi: {metin}]" if metin else "[silindi]"))
                sayaclar["silindi"] += 1
                return
            if ad in ("drawing", "pict") and ns == W:
                rec = _gorsel_bul(e, rel, veri, f"gorsel{len(gorseller) + 1}")
                if rec is not None:
                    gorseller.append(rec)
                    out.append(tokenlar.ekle("IMG", rec))
                    sayaclar["gorsel"] += 1
                    return
                # gorsel degil (metin kutusu/sekil): cocuklara in (metin kutusu icindeki w:t)
            if ad == "t" and ns == W:
                out.append(e.text or "")
                return
            if ad == "tab" and ns == W:
                out.append("\t")
                return
            if ad in ("br", "cr") and ns == W:
                out.append("\n")
                return
            if ad in ("delText", "instrText", "footnoteReference", "endnoteReference",
                      "commentReference"):
                return
            for c in e:
                gez(c)

        for c in p:
            gez(c)
        return "".join(out)

    def blok_topla(el, birikim: list) -> None:
        for ch in el:
            if _ns(ch.tag) != W:
                continue
            ad = _yerel(ch.tag)
            if ad == "p":
                birikim.append(("p", ch))
            elif ad == "tbl":
                birikim.append(("tbl", ch))
            elif ad in ("sdt", "sdtContent"):
                blok_topla(ch, birikim)

    def hucre_paragraflari(tc, out: list) -> None:
        for ch in tc:
            if _ns(ch.tag) != W:
                continue
            ad = _yerel(ch.tag)
            if ad == "p":
                out.append(ch)
            elif ad in ("sdt", "sdtContent"):
                hucre_paragraflari(ch, out)

    def hucre_metni(tc) -> str:
        parcalar = []
        ps = []
        hucre_paragraflari(tc, ps)
        for p in ps:
            t = p_metin(p).strip()
            if t:
                parcalar.append(t)
        return " ".join(parcalar)

    def satir_hucreleri(tr) -> list:
        cells = []
        for tc in tr:
            if _ns(tc.tag) != W:
                continue
            ad = _yerel(tc.tag)
            if ad == "tc":
                cells.append(hucre_metni(tc))
            elif ad in ("sdt", "sdtContent"):
                for c2 in tc.iter():
                    if _yerel(c2.tag) == "tc" and _ns(c2.tag) == W:
                        cells.append(hucre_metni(c2))
        return cells

    def tablo_metni(tbl) -> str:
        satirlar = []
        for tr in tbl:
            if _yerel(tr.tag) != "tr" or _ns(tr.tag) != W:
                continue
            cells = satir_hucreleri(tr)
            if any(cells):
                satirlar.append(" | ".join(cells))
        return "\n".join(satirlar)

    bloklar = []
    blok_topla(body, bloklar)
    out = []
    for kind, el in bloklar:
        if kind == "p":
            txt = p_metin(el).strip()
            if not txt:
                continue
            lvl = _baslik_seviyesi_std(el)
            out.append(("#" * lvl + " " + txt) if lvl else txt)
        else:
            t = tablo_metni(el)
            if t:
                out.append(t)
    return "\n\n".join(out)


def stdlib_govde(path) -> str:
    """A yolu saf govde metni (dosya yazmaz, API cagirmaz): gorseller etiketli, denklem/silindi isaretli."""
    path = Path(path)
    try:
        with zipfile.ZipFile(path) as z:
            adlar = set(z.namelist())
            if "word/document.xml" not in adlar:
                raise ValueError("word/document.xml yok")
            ham = z.read("word/document.xml")
            rel = _rels_coz(z, adlar, "word/document.xml")
            veri = {"word/document.xml": ham}
            for ad in sorted(set(rel.values())):
                if ad in adlar and ad.startswith("word/media/"):
                    try:
                        veri[ad] = z.read(ad)
                    except Exception:
                        pass
    except zipfile.BadZipFile as e:
        raise ValueError(f"gecersiz docx (zip): {e}") from e
    tokenlar = _Tokenlar(ham.decode("utf-8", "ignore"))
    gorseller = []
    sayaclar = {"denklem": 0, "silindi": 0, "gorsel": 0}
    md = _stdlib_govde(veri, {"word/document.xml": rel}, tokenlar, gorseller, sayaclar)
    return tokenlari_uygula(md, tokenlar)


# --------------------------------------------------------------------------- #
# Ana API
# --------------------------------------------------------------------------- #
def donustur(path, space=None, slug=None, motor: str = "auto", tasvir: bool = True) -> dict:
    """docx -> Markdown (OMML, izlenen silme, gomulu gorsel, duzgun tablo basligi).

    space + slug verilirse gomulu gorseller `<space>/sources/figures/<slug>/gorselK.<uz>`
    altina kaydedilir ve (tasvir aciksa) gorsel_donustur.aciklama_uret ile tasvir uretilir.
    Verilmezse safdir: diske yazmaz, API cagirmaz. Bozuk zip/XML ValueError yukseltir.
    """
    path = Path(path)
    veri, rels = _docx_parcalari_oku(path)
    motor = (motor or "auto").lower()
    sonuc = None
    if motor in ("auto", "mammoth"):
        sonuc = _mammoth_govde(path, veri, rels)
    if sonuc is None and motor in ("auto", "mammoth", "python-docx") and motor != "stdlib":
        if _pydocx_var():
            try:
                govde = _md_sadelestir(_pydocx_govde(path))
                sonuc = {"md": govde, "tokenlar": _Tokenlar(""), "gorseller": [],
                         "sayaclar": {"denklem": 0, "silindi": 0, "gorsel": 0},
                         "engine": "python-docx+xml"}
            except Exception:
                sonuc = None
    if sonuc is None:
        tokenlar = _Tokenlar(veri["word/document.xml"].decode("utf-8", "ignore"))
        gorseller = []
        sayaclar = {"denklem": 0, "silindi": 0, "gorsel": 0}
        md = _stdlib_govde(veri, rels, tokenlar, gorseller, sayaclar)
        sonuc = {"md": md, "tokenlar": tokenlar, "gorseller": gorseller,
                 "sayaclar": sayaclar, "engine": "stdlib"}
    gorseller = sonuc["gorseller"]
    if space is not None and slug:
        try:
            gorselleri_kaydet(gorseller, space, slug, tasvir=tasvir)
        except Exception:
            pass
    md = tokenlari_uygula(sonuc["md"], sonuc["tokenlar"])
    if sonuc["engine"] != "stdlib":
        md = re.sub(r"\n{3,}", "\n\n", md)
        md = tablolari_duzelt(md)
        mammoth_kullanildi = sonuc["engine"].startswith("mammoth")
        try:
            ek = _ek_bolumler(path, veri, mammoth_kullanildi)
        except Exception:
            ek = []
        parcalar = [md] if md.strip() else []
        parcalar.extend(ek)
        md = "\n\n".join(parcalar).strip()
    else:
        md = md.strip()
    sayaclar = sonuc["sayaclar"]
    sayaclar["gorsel"] = len(gorseller)
    sayaclar["gorsel_tasvir"] = sum(1 for g in gorseller if g.get("tasvir"))
    return {"govde": md, "engine": sonuc["engine"], "sayaclar": sayaclar, "gorseller": gorseller}




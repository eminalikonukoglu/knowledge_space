# -*- coding: utf-8 -*-
"""KOVAN — ofis / tablo / sunum / web / e-kitap / defter -> sayfa isaretli Markdown.

Desteklenen turler (DESTEKLENEN):
  .xlsx .xlsm  -> sayfa basina blok: '## Sayfa N: Ad' + pipe tablo (formul + onbellek)
  .pptx        -> slayt basina blok: '## Slayt N: Baslik' + maddeler + tablolar + notlar
  .csv .tsv    -> 500 satirlik / <=2400 karakterlik bloklar, baslik satiri her blokta
  .html .htm   -> bs4 + markdownify (script/style/on* atilir); yoksa stdlib yedek
  .epub        -> container.xml -> OPF spine sirasi; bolum basina '# Baslik'
  .ipynb       -> hucre basina blok: markdown + kod citi + kisa cikti ozeti

Tasarim:
  - A yolu (stdlib + kurulu yardimcilar: defusedxml, bs4, markdownify, charset-normalizer):
    0 yeni paket. xlsx/pptx zip + XML'dir; XML'ler defusedxml ile ayristirilir.
  - B yolu (opsiyonel, try/except ImportError): openpyxl (read_only iki gecis: formul +
    onbellek), python-pptx (not/tablo/gorsel), python-calamine (hizli yol; opsiyonel),
    mammoth + python-docx (docx zenginlestirme: docx_zengin). Kutuphane yoksa veya hata
    verirse A yoluna dusulur; iki yol ayni temel icerigi ayni bicimde uretir.
  - Bicim: her metin blogu <= 2400 kar; her blok ayri ve tekil artan '<!-- s.N -->'
    (N = blok no; ayni sayfa/slayt/bolum birden cok bloga bolunurse _meta.json'daki
    pages listesi kaynagi bloklara baglar).
  - Gizlilik: gizlilik_tara.redakte varsa md yazilmadan once uygulanir; meta['redacted']
    degistirilen bulgu sayisidir (modul yoksa ham metin + 0).

Genel API:
  donustur_eser(src, slug) -> {"md","meta","tables","slides"}   (saf; diske yazmaz)
  intake_dogrula(path) -> (kabul: bool, neden: str)
  isle(space, redo=False, sessiz=False) -> {"islenen","atlanan","hatali"}  (ofis uzantilari)
  eser_yaz(space, src, slug) -> {"kind","meta","sayfa"}  (md + _meta.json + indeks)
  indeks_guncelle(space, slug, tables, slides)  (kitap bazli atomik jsonl guncelleme)
  docx_zengin(path) -> str   (mammoth + python-docx; yoksa metin_donustur.docx_metin)
  metin_coz(data) -> (metin, kodlama)  (BOM/UTF-8/cp1254/charset-normalizer; NUL reddi)

Kullanim:
  python ofis_donustur.py <space> [--redo]
  (space verilmezse KOVAN_SPACE / kovan_paths.space_root())
"""
from __future__ import annotations

import codecs
import csv
import datetime
import io
import json
import os
import posixpath
import re
import sys
import time
import unicodedata
import urllib.parse
import zipfile
from pathlib import Path

try:  # guvenli XML (kurulu; yoksa stdlib'e dus)
    from defusedxml import ElementTree as _DET
    from defusedxml.ElementTree import fromstring as _xml_fromstring
    from defusedxml.ElementTree import iterparse as _xml_iterparse
except ImportError:  # pragma: no cover
    import xml.etree.ElementTree as _ET
    _xml_fromstring = _ET.fromstring
    _xml_iterparse = _ET.iterparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

DESTEKLENEN = (".xlsx", ".xlsm", ".xls", ".ods", ".pptx", ".csv", ".tsv", ".html", ".htm",
               ".epub", ".ipynb")
METIN_UZANTILARI = (".txt", ".md", ".docx")
ZIP_TURLERI = (".xlsx", ".xlsm", ".pptx", ".epub")  # .ods ayri ele alinir (content.xml + calamine)
CALAMINE_UZANTILARI = (".xls", ".ods")
BEKLENEN_IC = {
    ".xlsx": "xl/workbook.xml",
    ".xlsm": "xl/workbook.xml",
    ".pptx": "ppt/presentation.xml",
    ".epub": "META-INF/container.xml",
}
MAKS_BLOK = 2400            # her metin blogu <= bu kadar karakter
CSV_BLOK_SATIR = 500        # csv/tsv'de blok basina en cok veri satiri
MAKS_SATIR = 50000          # xlsx sayfasinda guvenlik siniri (asilirsa kirpilir + not)
MAKS_KOLON = 200            # xlsx sayfasinda en cok sutun
ZIP_MAKS_ACIK = 200 * 1024 * 1024
ZIP_MAKS_ORAN = 100
ZIP_MAKS_UYE = 20000
OLE_IMZA = b"\xd0\xcf\x11\xe0"
CSV_AYIRACLAR = (",", ";", "\t", "|")


# --------------------------------------------------------------------------- #
# Kucuk yardimcilar
# --------------------------------------------------------------------------- #
def _yerel(tag) -> str:
    """XML etiketinin yerel adi: '{ns}row' -> 'row'."""
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def _rid_bul(el):
    """r:id / relationships namespace'li id ozniteligini bul."""
    for k, v in el.attrib.items():
        kl = k.lower()
        if kl == "r:id" or (kl.endswith("}id") and "relationships" in kl):
            return v
    return el.get("id")


def _kolon_harf(n: int) -> str:
    """1 -> A, 27 -> AA."""
    s = ""
    while n > 0:
        n, k = divmod(n - 1, 26)
        s = chr(65 + k) + s
    return s


def _harf_kolon(s: str) -> int:
    """A -> 1, AA -> 27."""
    n = 0
    for ch in s.upper():
        if "A" <= ch <= "Z":
            n = n * 26 + (ord(ch) - 64)
    return n


def _koord_coz(ref: str):
    """'C12' -> (12, 3). Gecersizse (None, None)."""
    m = re.match(r"^\$?([A-Za-z]{1,3})\$?(\d+)$", (ref or "").strip())
    if not m:
        return None, None
    return int(m.group(2)), _harf_kolon(m.group(1))


def _koord_harf(r: int, c: int) -> str:
    return f"{_kolon_harf(c)}{r}"


def _pipe_hucre(deger) -> str:
    """Pipe tablo hucresi: '|' kacirilir, satir sonlari bosluga cevrilir."""
    s = "" if deger is None else str(deger)
    s = re.sub(r"\s*\n\s*", " ", s).strip()
    return s.replace("|", "\\|")


def _pipe_satir(hucreler) -> str:
    return "| " + " | ".join(_pipe_hucre(h) for h in hucreler) + " |"


def _pipe_tablo(satirlar: list) -> list:
    """satirlar: liste[liste[str]]; ilk satir baslik -> pipe tablo satirlari."""
    if not satirlar:
        return []
    n = max(len(r) for r in satirlar)
    norm = [list(r) + [""] * (n - len(r)) for r in satirlar]
    out = [_pipe_satir(norm[0]), "| " + " | ".join("---" for _ in range(n)) + " |"]
    out.extend(_pipe_satir(r) for r in norm[1:])
    return out


def md_birlestir(slug: str, bloklar: list) -> str:
    """Bloklari '# slug' + tekil artan '<!-- s.N -->' bicimiyle birlestirir."""
    parcalar = [f"# {slug}\n"]
    for i, b in enumerate(bloklar, 1):
        parcalar.append(f"\n\n<!-- s.{i} -->\n{b}")
    return "".join(parcalar).rstrip() + "\n"


def sayfa_sayisi(md: str) -> int:
    """md'deki '<!-- s.N -->' isaret sayisi."""
    return len(re.findall(r"<!--\s*s\.\d+\s*-->", md or ""))


def kind_algila(src) -> str:
    """Uzantiya gore eser turu (meta['kind'] ile ayni adlar)."""
    ext = Path(src).suffix.lower()
    return {
        ".xlsx": "xlsx", ".xlsm": "xlsx", ".xls": "xlsx", ".ods": "xlsx", ".pptx": "pptx",
        ".csv": "csv", ".tsv": "csv", ".html": "html", ".htm": "html", ".epub": "epub",
        ".ipynb": "ipynb", ".docx": "docx", ".txt": "book", ".md": "book",
    }.get(ext, ext.lstrip(".") or "bilinmiyor")


# --------------------------------------------------------------------------- #
# Blok yazici: her blok <= MAKS_BLOK kar, tekil artan s.N
# --------------------------------------------------------------------------- #
class BlokYazici:
    """Sirali, tekil artan '<!-- s.N -->' bloklari ureten biriktirici.

    Bir kaydin (sayfa/slayt/bolum/hucre) icerigi 2400 kari asarsa yeni blok ayni
    baslikla ve `tekrar` satirlariyla (or. tablo basligi) acilir. `kayit_baslat`
    bir sonraki icerigin sayfa numarasini dondurur; `sayfalar(bs)` kaydin blok
    listesini verir. Baslik/tekrar disinda icerik eklenmemis kayit blok uretmez.
    """

    def __init__(self, maks: int = MAKS_BLOK):
        self.maks = maks
        self.bloklar: list = []
        self._acik: list = []
        self._icerik = False
        self._baslik = ""
        self._tekrar: list = []

    def _kapat(self) -> None:
        if self._icerik:
            self.bloklar.append("\n".join(self._acik).rstrip())
        self._acik, self._icerik = [], False

    def _yeni(self) -> None:
        self._kapat()
        self._acik = ([self._baslik] if self._baslik else []) + list(self._tekrar)

    def _uzunluk(self) -> int:
        return len("\n".join(self._acik))

    def _yer(self) -> int:
        return self.maks - self._uzunluk() - (1 if self._acik else 0)

    def kayit_baslat(self, baslik: str = "", tekrar=()) -> int:
        """Yeni kayit ac; bir sonraki eklenen icerigin sayfa no'sunu dondur."""
        self._kapat()
        self._baslik = baslik or ""
        self._tekrar = [t for t in (tekrar or ()) if t]
        self._acik = []
        return len(self.bloklar) + 1

    def ekle(self, metin) -> None:
        """Satir(lar)i sigdigi bloga ekle; tasarsa baslik+tekrar yinelenen yeni blok ac."""
        metin = "" if metin is None else str(metin)
        for satir in metin.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            self._satir(satir)

    def _satir(self, satir: str) -> None:
        if not satir.strip():
            if (self._icerik and self._acik and self._acik[-1].strip()
                    and len("\n".join(self._acik)) + 1 <= self.maks):
                self._acik.append("")
            return
        if self._icerik and len(satir) <= self._yer():
            self._acik.append(satir)
            return
        if not self._acik:
            self._yeni()
        if not self._icerik and len(satir) <= self._yer():
            self._acik.append(satir)
            self._icerik = True
            return
        kalan = satir
        while kalan:
            self._yeni()
            yer = self._yer()
            if yer <= 0:  # baslik+tekrar tek basina doldurdu: basliksiz devam
                self._acik = []
                yer = self.maks
            parca, kalan = kalan[:yer], kalan[yer:]
            self._acik.append(parca)
            self._icerik = True

    def sayfalar(self, baslangic: int) -> list:
        """baslangic'tan bu yana uretilen blok numaralari (acik blok kapatilir)."""
        self._kapat()
        return list(range(baslangic, len(self.bloklar) + 1))

    def md(self, slug: str) -> str:
        self._kapat()
        return md_birlestir(slug, self.bloklar)


# --------------------------------------------------------------------------- #
# Gizlilik filtresi koprusu (U4 gizlilik_tara; yoksa no-op)
# --------------------------------------------------------------------------- #
def redakte_uygula(metin: str):
    """gizlilik_tara.redakte varsa uygula -> (yeni_metin, bulgu_sayisi); yoksa (metin, 0)."""
    try:
        import gizlilik_tara  # ayni scripts dizini
    except Exception:
        return metin, 0
    fn = getattr(gizlilik_tara, "redakte", None)
    if not callable(fn):
        return metin, 0
    try:
        r = fn(metin)
    except Exception:
        return metin, 0
    if not isinstance(r, dict):
        return metin, 0
    yeni = r.get("metin")
    if not isinstance(yeni, str):
        yeni = metin
    try:
        adet = int(r.get("toplam") or 0)
    except (TypeError, ValueError):
        adet = 0
    return yeni, adet


def _gizlilik_denetle(path: Path):
    """gizlilik_tara.dosya_denetle varsa cagir; red ise neden metnini dondur."""
    try:
        import gizlilik_tara
    except Exception:
        return None
    fn = getattr(gizlilik_tara, "dosya_denetle", None)
    if not callable(fn):
        return None
    try:
        r = fn(Path(path))
    except Exception:
        return None
    if isinstance(r, dict) and r.get("karar") == "red":
        return str(r.get("neden") or "gizlilik_tara red")
    return None


# --------------------------------------------------------------------------- #
# Metin kodlama cozucu (metin_donustur.oku_metin ile ortak)
# --------------------------------------------------------------------------- #
def _enc_normal(enc: str) -> str:
    e = (enc or "").strip().lower().replace("_", "-")
    return {"utf-8-sig": "utf-8", "utf8": "utf-8"}.get(e, e or "bilinmiyor")


def _tek_bayt_mi(enc: str) -> bool:
    """charset-normalizer tahmini tek-bayt (Windows/Latin) ailesinden mi?"""
    e = (enc or "").lower().replace("_", "-")
    if e.startswith(("iso8859", "latin", "windows-", "mac-", "koi8", "ibm")):
        return True
    m = re.match(r"^cp(\d+)$", e)
    if m:  # cp932/936/949/950/1361 cok baytli; digerleri tek bayt (Turkce icin cp1254 tercih edilir)
        return int(m.group(1)) not in (932, 936, 949, 950, 1361)
    return False


def metin_coz(data: bytes):
    """Baytlari metne coz -> (metin, kodlama). NUL/ikili icerikte ValueError.

    Sirasi: UTF-8 BOM -> UTF-16 BOM -> NUL reddi -> UTF-8 -> cp1254 (Turkce'ye ozgu
    baytlar ya da tek-bayt tahmini) -> charset-normalizer -> cp1254 -> utf-8 replace.
    """
    if data.startswith(codecs.BOM_UTF8):
        try:
            return data.decode("utf-8-sig"), "utf-8"
        except UnicodeDecodeError as e:
            raise ValueError(f"gecersiz utf-8 (BOM): {e}") from e
    if data.startswith(codecs.BOM_UTF16_LE) or data.startswith(codecs.BOM_UTF16_BE):
        try:
            return data.decode("utf-16"), "utf-16"
        except UnicodeDecodeError as e:
            raise ValueError(f"gecersiz utf-16: {e}") from e
    if b"\x00" in data:
        raise ValueError("ikili icerik (NUL bayti)")
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        cp = data.decode("cp1254")
    except UnicodeDecodeError:
        cp = None
    tr_bayt = any(b in data for b in (0xD0, 0xDD, 0xDE, 0xF0, 0xFD, 0xFE))
    best = None
    try:
        from charset_normalizer import from_bytes
        best = from_bytes(data).best()
    except Exception:
        best = None
    if cp is not None:
        if tr_bayt or best is None:
            return cp, "cp1254"
        enc = (best.encoding or "").lower()
        if _tek_bayt_mi(enc):
            return cp, "cp1254"
        try:
            cozum = str(best)
            if cozum:
                return cozum, _enc_normal(enc)
        except Exception:
            pass
        return cp, "cp1254"
    if best is not None:
        try:
            cozum = str(best)
            if cozum:
                return cozum, _enc_normal(best.encoding or "")
        except Exception:
            pass
    return data.decode("utf-8", errors="replace"), "utf-8-replace"


# --------------------------------------------------------------------------- #
# On kontrol: zip imzasi / bozukluk / sifreli OLE / makro / zip-bomb
# --------------------------------------------------------------------------- #
def zip_denetle(path: Path, beklenen=None):
    """Zip tabanli dosya on kontrolu -> (kabul, neden). beklenen: ic dosya adi(lari)."""
    path = Path(path)
    try:
        if not path.is_file():
            return False, "dosya yok"
        boyut = path.stat().st_size
    except OSError as e:
        return False, f"okunamadi: {e}"
    if boyut == 0:
        return False, "bos dosya (0 byte)"
    try:
        with open(path, "rb") as f:
            bas = f.read(8)
    except OSError as e:
        return False, f"okunamadi: {e}"
    if bas.startswith(OLE_IMZA):
        return False, "sifreli/eski OLE (desteklenmiyor)"
    if not bas.startswith(b"PK"):
        return False, "gecersiz zip imzasi (PK yok)"
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        return False, f"bozuk zip: {e}"
    except OSError as e:
        return False, f"okunamadi: {e}"
    try:
        uyeler = z.infolist()
        if len(uyeler) > ZIP_MAKS_UYE:
            return False, f"zip bomb: cok fazla uye ({len(uyeler)} > {ZIP_MAKS_UYE})"
        acik = sum(max(0, u.file_size) for u in uyeler)
        sikis = sum(max(0, u.compress_size) for u in uyeler)
        if acik > ZIP_MAKS_ACIK:
            return False, f"zip bomb: acilmis boyut {acik // (1024 * 1024)} MB > 200 MB"
        if sikis > 0 and acik / sikis > ZIP_MAKS_ORAN:
            return False, f"zip bomb: sikistirma orani {acik / sikis:.0f}x > {ZIP_MAKS_ORAN}x"
        if any(u.flag_bits & 0x1 for u in uyeler):
            return False, "sifreli zip (parola korumali)"
        adlar = {u.filename for u in uyeler}
        kucuk = {a.lower() for a in adlar}
        if any(a.lower().endswith("vbaproject.bin") for a in adlar):
            return False, "makro (vbaProject.bin) iceriyor"
        beklenen_liste = [beklenen] if isinstance(beklenen, str) else list(beklenen or [])
        for ad in beklenen_liste:
            if ad not in adlar and ad.lower() not in kucuk:
                return False, f"beklenen ic dosya yok: {ad}"
        if beklenen_liste:
            ana = beklenen_liste[0]
            hedef = ana if ana in adlar else next((a for a in adlar if a.lower() == ana.lower()), ana)
            try:
                _xml_fromstring(z.read(hedef))
            except Exception as e:
                return False, f"bozuk XML ({ana}): {type(e).__name__}"
        return True, "ok"
    finally:
        z.close()


def _metin_on_kontrol(path: Path):
    """Duz metin turleri (csv/tsv/html) icin bos/ikili on kontrolu."""
    try:
        data = Path(path).read_bytes()
    except OSError as e:
        return False, f"okunamadi: {e}"
    if not data:
        return False, "bos dosya (0 byte)"
    try:
        metin, _ = metin_coz(data)
    except ValueError as e:
        return False, str(e)
    if not metin.strip():
        return False, "bos/yalniz bosluk icerik"
    return True, "ok"


def _ipynb_on_kontrol(path: Path):
    kabul, neden = _metin_on_kontrol(path)
    if not kabul:
        return kabul, neden
    try:
        metin, _ = metin_coz(Path(path).read_bytes())
        nb = json.loads(metin)
    except Exception as e:
        return False, f"gecersiz ipynb (json): {type(e).__name__}: {e}"
    if not isinstance(nb, dict):
        return False, "gecersiz ipynb (kok nesne degil)"
    hucreler = nb.get("cells")
    if hucreler is None and isinstance(nb.get("worksheets"), list):
        hucreler = [c for ws in nb["worksheets"] if isinstance(ws, dict) for c in (ws.get("cells") or [])]
    if not isinstance(hucreler, list):
        return False, "gecersiz ipynb (cells listesi yok)"
    return True, "ok"


def intake_dogrula(path: Path):
    """Tur imzasi / bozukluk / sifreli OLE / makro / zip-bomb on kontrolu -> (kabul, neden)."""
    path = Path(path)
    try:
        if not path.is_file():
            return False, "dosya yok"
        boyut = path.stat().st_size
    except OSError as e:
        return False, f"okunamadi: {e}"
    if boyut == 0:
        return False, "bos dosya (0 byte)"
    ext = path.suffix.lower()
    if ext not in DESTEKLENEN:
        return False, f"desteklenmeyen uzanti: {ext or '(yok)'}"
    try:
        with open(path, "rb") as f:
            bas = f.read(8)
    except OSError as e:
        return False, f"okunamadi: {e}"
    if ext == ".xls":
        # eski OLE .xls: D0 CF 11 E0 basligi bu bicim icin GECERLI (reddedilmez);
        # belirleyici olan python-calamine ile acilabilmesidir. gizlilik_tara.dosya_denetle
        # OLE'yi reddettigi icin .xls'te bu kaplama UYGULANMAZ.
        kabul, neden = _calamine_ac_denetle(path, ".xls")
        if not kabul:
            return False, neden
        return True, "ok"
    if ext == ".ods":
        # ODS = zip: PK + content.xml + zip-bomb denetimi; ardindan calamine ile acilis
        kabul, neden = zip_denetle(path, "content.xml")
        if not kabul:
            return False, neden
        kabul, neden = _calamine_ac_denetle(path, ".ods")
        if not kabul:
            return False, neden
        g = _gizlilik_denetle(path)  # zip-bomb vb. (OLE .ods'te zaten reddedildi)
        if g:
            return False, g
        return True, "ok"
    if ext in ZIP_TURLERI:
        kabul, neden = zip_denetle(path, BEKLENEN_IC[ext])
        if not kabul:
            return False, neden
    elif ext == ".ipynb":
        kabul, neden = _ipynb_on_kontrol(path)
        if not kabul:
            return False, neden
    else:
        kabul, neden = _metin_on_kontrol(path)
        if not kabul:
            return False, neden
    # U4 gizlilik_tara.dosya_denetle varsa onun karari da baglayici (red -> red)
    g = _gizlilik_denetle(path)
    if g:
        return False, g
    return True, "ok"


# --------------------------------------------------------------------------- #
# XLSX: tarih/sayi bicimi (ortak) + yapisal cozumleme (A ve B yolu ortak)
# --------------------------------------------------------------------------- #
_YERLESIK_FMT = {14: "date", 15: "date", 16: "date", 17: "date", 18: "time", 19: "time",
                 20: "time", 21: "time", 22: "datetime", 45: "time", 46: "time", 47: "time"}
for _i in list(range(27, 37)) + list(range(50, 59)):
    _YERLESIK_FMT[_i] = "date"


def _ozel_fmt_turu(kod: str):
    """Ozel sayi bicimi kodundan 'date'|'time'|'datetime'|None (iyi gayret)."""
    kod = (kod or "").split(";")[0]
    temiz, i = [], 0
    while i < len(kod):
        ch = kod[i]
        if ch == '"':
            j = kod.find('"', i + 1)
            i = len(kod) if j < 0 else j + 1
        elif ch == "[":
            j = kod.find("]", i + 1)
            i = len(kod) if j < 0 else j + 1
        elif ch in "\\_*":
            i += 2
        else:
            temiz.append(ch)
            i += 1
    s = "".join(temiz).lower()
    harf = set(re.findall(r"[a-z]", s))
    if not harf:
        return None
    if "y" in harf or "d" in harf:
        return "datetime" if ("h" in harf or "s" in harf) else "date"
    if "h" in harf or "s" in harf:
        return "time"
    if "m" in harf:
        return "date"
    return None


class Stiller:
    """cellXfs -> sayi bicimi turu ('date'/'time'/'datetime'/None)."""

    def __init__(self, xfs=None, ozel=None):
        self.xfs = xfs or []
        self.ozel = ozel or {}
        self._cache = {}

    def tur(self, s_idx):
        if s_idx is None or s_idx == "":
            return None
        try:
            i = int(s_idx)
        except (TypeError, ValueError):
            return None
        if i in self._cache:
            return self._cache[i]
        sonuc = None
        if 0 <= i < len(self.xfs):
            nf = self.xfs[i]
            if nf in self.ozel:
                sonuc = _ozel_fmt_turu(self.ozel[nf])
            else:
                sonuc = _YERLESIK_FMT.get(nf)
        self._cache[i] = sonuc
        return sonuc


def _stiller_coz(sroot) -> Stiller:
    ozel, xfs = {}, []
    for el in sroot:
        lt = _yerel(el.tag)
        if lt == "numFmts":
            for nf in el:
                if _yerel(nf.tag) == "numFmt":
                    try:
                        ozel[int(nf.get("numFmtId"))] = nf.get("formatCode") or ""
                    except (TypeError, ValueError):
                        pass
        elif lt == "cellXfs":
            for xf in el:
                if _yerel(xf.tag) == "xf":
                    try:
                        xfs.append(int(xf.get("numFmtId") or 0))
                    except ValueError:
                        xfs.append(0)
    return Stiller(xfs, ozel)


def _excel_tarih(seri: float, date1904: bool = False) -> datetime.datetime:
    """Excel seri numarasini tarihe cevir (1900 sisteminde 60 oncesi Lotus duzeltmesi)."""
    if date1904:
        seri += 1462
    gun = int(seri)
    frak = seri - gun
    taban = datetime.datetime(1899, 12, 31) if gun < 60 else datetime.datetime(1899, 12, 30)
    return taban + datetime.timedelta(days=gun, seconds=round(frak * 86400))


def _tarih_metin(dt: datetime.datetime) -> str:
    if dt.hour == 0 and dt.minute == 0 and dt.second == 0:
        return dt.strftime("%Y-%m-%d")
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _saat_metin(dt: datetime.datetime) -> str:
    return dt.strftime("%H:%M:%S") if dt.second else dt.strftime("%H:%M")


def _seri_metin(seri: float, tur: str, date1904: bool = False) -> str:
    dt = _excel_tarih(seri, date1904)
    if tur == "time":
        return _saat_metin(dt)
    if tur == "date":
        return dt.strftime("%Y-%m-%d")
    return _tarih_metin(dt)


def _xlsx_sayfa_yapi(z, adlar: set, target: str):
    """Bir sayfanin yapisal bilgisi: merges, comments{coord: metin}, tables[(ad, ref)]."""
    merges, comments, tables = [], {}, []
    if target not in adlar:
        return merges, comments, tables
    dizin, taban = posixpath.split(target)
    rels_yol = posixpath.join(dizin, "_rels", taban + ".rels")
    rmap = {}
    if rels_yol in adlar:
        try:
            rroot = _xml_fromstring(z.read(rels_yol))
            for rel in rroot:
                if _yerel(rel.tag) == "Relationship":
                    rmap[rel.get("Id")] = (rel.get("Type") or "", rel.get("Target") or "")
        except Exception:
            rmap = {}

    def _coz(t):
        t = (t or "").replace("\\", "/")
        if t.startswith("/"):
            return t.lstrip("/")
        return posixpath.normpath(posixpath.join(dizin, t))

    tablo_ridleri = []
    with z.open(target) as f:
        for _, el in _xml_iterparse(f, events=("end",)):
            lt = _yerel(el.tag)
            if lt == "mergeCell":
                ref = el.get("ref")
                if ref:
                    merges.append(ref)
                el.clear()
            elif lt == "tablePart":
                rid = _rid_bul(el)
                if rid:
                    tablo_ridleri.append(rid)
                el.clear()
            elif lt == "worksheet":
                el.clear()
    for rid in tablo_ridleri:
        if rid not in rmap:
            continue
        _, hedef = rmap[rid]
        yol = _coz(hedef)
        if yol in adlar:
            try:
                troot = _xml_fromstring(z.read(yol))
                tables.append((troot.get("displayName") or troot.get("name") or "Tablo",
                               troot.get("ref") or ""))
            except Exception:
                pass
    for _rid, (tip, hedef) in rmap.items():
        if not tip.endswith("/comments"):
            continue
        yol = _coz(hedef)
        if yol not in adlar:
            continue
        try:
            croot = _xml_fromstring(z.read(yol))
            for c in croot:
                if _yerel(c.tag) != "comment":
                    continue
                ref = c.get("ref") or ""
                parcalar = [p.text for p in c.iter() if _yerel(p.tag) == "t" and p.text]
                if ref:
                    comments[ref] = re.sub(r"\s+", " ", " ".join(parcalar)).strip()
        except Exception:
            pass
    return merges, comments, tables


def _xlsx_yapi(src: Path) -> dict:
    """workbook.xml + rels + styles.xml: sayfa sirasi/ad/gizlilik/merge/yorum/tablo + adli araliklar."""
    with zipfile.ZipFile(src) as z:
        adlar = set(z.namelist())

        def _oku(ad):
            return _xml_fromstring(z.read(ad)) if ad in adlar else None

        wb = _oku("xl/workbook.xml")
        if wb is None:
            raise ValueError("xl/workbook.xml yok")
        rels = {}
        rroot = _oku("xl/_rels/workbook.xml.rels")
        if rroot is not None:
            for rel in rroot:
                if _yerel(rel.tag) == "Relationship":
                    rels[rel.get("Id")] = rel.get("Target") or ""

        def _hedef(t):
            t = (t or "").replace("\\", "/")
            if t.startswith("/"):
                return t.lstrip("/")
            return posixpath.normpath(posixpath.join("xl", t))

        stil = Stiller()
        sroot = _oku("xl/styles.xml")
        if sroot is not None:
            try:
                stil = _stiller_coz(sroot)
            except Exception:
                pass
        date1904 = False
        sheets_el = None
        dn = []
        for el in wb.iter():
            lt = _yerel(el.tag)
            if lt == "workbookPr" and not date1904:
                date1904 = (el.get("date1904") or "").lower() in ("1", "true")
            elif lt == "sheets" and sheets_el is None:
                sheets_el = el
            elif lt == "definedName":
                ad = el.get("name") or ""
                if ad and not ad.startswith("_xlnm."):
                    dn.append({"name": ad, "ref": (el.text or "").strip()})
        sheets = []
        for sh in (list(sheets_el) if sheets_el is not None else []):
            if _yerel(sh.tag) != "sheet":
                continue
            ad = sh.get("name") or f"Sayfa {len(sheets) + 1}"
            state = (sh.get("state") or "visible").lower()
            rid = _rid_bul(sh)
            target = _hedef(rels.get(rid, "")) if rid else ""
            if not target or target not in adlar:
                target = f"xl/worksheets/sheet{len(sheets) + 1}.xml"
            merges, comments, tables = _xlsx_sayfa_yapi(z, adlar, target)
            sheets.append({"name": ad, "state": state, "hidden": state in ("hidden", "veryhidden"),
                           "target": target, "merges": merges, "comments": comments,
                           "tables": tables})
        return {"sheets": sheets, "defined_names": dn, "date1904": date1904, "stiller": stil}


def _si_metin(el) -> str:
    """sharedStrings <si> / inlineStr <is>: t ve r/t metinleri (rPh fonetik atlanir)."""
    if el is None:
        return ""
    out = []
    for ch in el:
        lt = _yerel(ch.tag)
        if lt == "t":
            out.append(ch.text or "")
        elif lt == "r":
            for t in ch:
                if _yerel(t.tag) == "t":
                    out.append(t.text or "")
    return "".join(out)


def _sayisal_metin(vtext: str, stil: Stiller, s_attr, date1904: bool) -> str:
    tur = stil.tur(s_attr) if stil else None
    if tur:
        try:
            return _seri_metin(float(vtext), tur, date1904)
        except (TypeError, ValueError):
            return vtext
    return vtext


def _hucre_ham(t: str, vtext, is_el, stil: Stiller, s_attr, paylasilan: list, date1904: bool) -> str:
    """A yolu hucre degeri (formulsuz) -> goruntulenecek metin."""
    if t == "s":
        try:
            idx = int((vtext or "").strip())
        except ValueError:
            return vtext or ""
        return paylasilan[idx] if 0 <= idx < len(paylasilan) else ""
    if t == "inlineStr":
        return _si_metin(is_el) if is_el is not None else ""
    if t == "str":
        return vtext or ""
    if t == "b":
        return "TRUE" if (vtext or "").strip().lower() in ("1", "true") else "FALSE"
    if t == "e":
        return vtext or "#HATA"
    if vtext is None or not vtext.strip():
        return ""
    return _sayisal_metin(vtext, stil, s_attr, date1904)


def _onbellek_metin(t: str, vtext, stil: Stiller, s_attr, date1904: bool) -> str:
    """Formul hucresinin onbellek (<v>) degeri."""
    if vtext is None or vtext == "":
        return ""
    if t == "str":
        return vtext
    if t == "b":
        return "TRUE" if vtext.strip().lower() in ("1", "true") else "FALSE"
    if t == "e":
        return vtext
    return _sayisal_metin(vtext, stil, s_attr, date1904)


def _xlsx_a(src: Path, yapi: dict) -> list:
    """A yolu (stdlib): zipfile + defusedxml iterparse. -> [{'grid': {(r,c): metin}, 'formulas': n}]"""
    stil, date1904 = yapi["stiller"], yapi["date1904"]
    with zipfile.ZipFile(src) as z:
        adlar = set(z.namelist())
        paylasilan = []
        if "xl/sharedStrings.xml" in adlar:
            with z.open("xl/sharedStrings.xml") as f:
                for _, el in _xml_iterparse(f, events=("end",)):
                    lt = _yerel(el.tag)
                    if lt == "si":
                        paylasilan.append(_si_metin(el))
                        el.clear()
                    elif lt == "sst":
                        el.clear()
        sonuc = []
        for sy in yapi["sheets"]:
            grid, formuller = {}, 0
            hedef = sy["target"]
            if hedef in adlar:
                paylasilan_f = {}
                son_satir = 0
                with z.open(hedef) as f:
                    for _, el in _xml_iterparse(f, events=("end",)):
                        lt = _yerel(el.tag)
                        if lt == "row":
                            r_attr = el.get("r")
                            try:
                                r_idx = int(r_attr) if r_attr else son_satir + 1
                            except ValueError:
                                r_idx = son_satir + 1
                            son_satir = r_idx
                            for sira, c in enumerate([x for x in el if _yerel(x.tag) == "c"], 1):
                                ref = c.get("r")
                                if ref:
                                    r, kol = _koord_coz(ref)
                                    if r is None:
                                        r, kol = r_idx, sira
                                else:
                                    r, kol = r_idx, sira
                                t = c.get("t") or "n"
                                s_attr = c.get("s")
                                f_el = v_el = is_el = None
                                for ch in c:
                                    lt2 = _yerel(ch.tag)
                                    if lt2 == "f":
                                        f_el = ch
                                    elif lt2 == "v":
                                        v_el = ch
                                    elif lt2 == "is":
                                        is_el = ch
                                vtext = v_el.text if v_el is not None else None
                                if f_el is not None:
                                    formul = (f_el.text or "").strip()
                                    si = f_el.get("si")
                                    if formul and f_el.get("t") == "shared" and si is not None:
                                        paylasilan_f[si] = formul
                                    if not formul and si is not None:
                                        formul = paylasilan_f.get(si, "")
                                    if formul.startswith("="):
                                        formul = formul[1:]
                                    formul = re.sub(r"\s+", " ", formul).strip()
                                    cache = _onbellek_metin(t, vtext, stil, s_attr, date1904)
                                    if cache != "":
                                        grid[(r, kol)] = f"={formul} (önbellek: {cache})"
                                    else:
                                        grid[(r, kol)] = f"={formul} (önbellek yok)"
                                    formuller += 1
                                else:
                                    deger = _hucre_ham(t, vtext, is_el, stil, s_attr, paylasilan, date1904)
                                    if deger != "":
                                        grid[(r, kol)] = deger
                            el.clear()
                        elif lt in ("sheetData", "worksheet"):
                            el.clear()
            sonuc.append({"grid": grid, "formulas": formuller})
        return sonuc


def _py_deger(v) -> str:
    """openpyxl hucre degerini A yoluyla ayni gorunume cevir."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, datetime.datetime):
        return _tarih_metin(v)
    if isinstance(v, datetime.date):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, datetime.time):
        return v.strftime("%H:%M:%S") if v.second else v.strftime("%H:%M")
    if isinstance(v, datetime.timedelta):
        t = int(v.total_seconds())
        return f"{t // 3600:02d}:{(t % 3600) // 60:02d}:{t % 60:02d}"
    if isinstance(v, float):
        if v != v:
            return "NaN"
        return str(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, str):
        return v
    return str(v)


def _xlsx_b(src: Path, yapi: dict) -> list:
    """B yolu (openpyxl read_only iki gecis: formul + onbellek). Hata verirse cagiran A'ya duser."""
    import openpyxl
    from itertools import zip_longest
    wb = openpyxl.load_workbook(str(src), read_only=True, data_only=False, keep_links=False)
    try:
        wb2 = openpyxl.load_workbook(str(src), read_only=True, data_only=True, keep_links=False)
    except Exception:
        wb.close()
        raise
    try:
        sonuc = []
        for sy in yapi["sheets"]:
            ad = sy["name"]
            grid, formuller = {}, 0
            if ad in wb.sheetnames:
                ws1, ws2 = wb[ad], wb2[ad]
                for satir_no, (row1, row2) in enumerate(
                        zip_longest(ws1.iter_rows(), ws2.iter_rows(), fillvalue=()), 1):
                    for j, c1 in enumerate(row1):
                        v1 = getattr(c1, "value", None)
                        if v1 is None:
                            continue
                        coord = getattr(c1, "coordinate", None)
                        if coord:
                            r, kol = _koord_coz(coord)
                            if r is None:
                                r, kol = satir_no, j + 1
                        else:
                            r, kol = satir_no, j + 1
                        c2 = row2[j] if j < len(row2) else None
                        v2 = getattr(c2, "value", None)
                        formul = None
                        if isinstance(v1, str) and v1.startswith("="):
                            formul = v1[1:]
                        elif hasattr(v1, "text") and not isinstance(v1, (str, bytes)):
                            formul = str(getattr(v1, "text", "") or "")
                        if formul is not None:
                            formul = re.sub(r"\s+", " ", formul.lstrip("=")).strip()
                            cache = _py_deger(v2) if v2 is not None else ""
                            if cache != "":
                                grid[(r, kol)] = f"={formul} (önbellek: {cache})"
                            else:
                                grid[(r, kol)] = f"={formul} (önbellek yok)"
                            formuller += 1
                        else:
                            deger = _py_deger(v1)
                            if deger != "":
                                grid[(r, kol)] = deger
            sonuc.append({"grid": grid, "formulas": formuller})
        return sonuc
    finally:
        wb.close()
        wb2.close()


def _xlsx_render(slug: str, yapi: dict, sayfalar: list, motor: str) -> dict:
    yz = BlokYazici()
    meta_sheets, tables = [], []
    dn = yapi.get("defined_names") or []
    for i, (sy, sf) in enumerate(zip(yapi["sheets"], sayfalar), 1):
        grid, formuller = sf["grid"], sf["formulas"]
        ad = sy["name"]
        kirpildi = False
        if grid:
            rs = [r for r, _c in grid]
            cs = [c for _r, c in grid]
            min_r, max_r = min(rs), max(rs)
            min_c, max_c = min(cs), max(cs)
            if max_r - min_r + 1 > MAKS_SATIR:
                max_r = min_r + MAKS_SATIR - 1
                kirpildi = True
            if max_c - min_c + 1 > MAKS_KOLON:
                max_c = min_c + MAKS_KOLON - 1
                kirpildi = True
            aralik = f"{_koord_harf(min_r, min_c)}:{_koord_harf(max_r, max_c)}"
            n_rows, n_cols = max_r - min_r + 1, max_c - min_c + 1
            kolonlar = [_kolon_harf(c) for c in range(min_c, max_c + 1)]
            hdr = "| satır | " + " | ".join(kolonlar) + " |"
            sep = "| --- | " + " | ".join("---" for _ in kolonlar) + " |"
        else:
            aralik, n_rows, n_cols, kirpildi = "", 0, 0, False
            min_r = min_c = max_r = max_c = 0
            hdr = sep = ""
        ust = [f"## Sayfa {i}: {ad}"]
        if sy["hidden"]:
            ust.append("_(gizli sayfa)_")
        if grid:
            bilgi = [f"aralık {aralik}", f"{n_rows} satır × {n_cols} sütun", f"{formuller} formül"]
            if kirpildi:
                bilgi.append("kırpıldı")
            ust.append("_(" + " · ".join(bilgi) + ")_")
        # bilgi satirlari basligin parcasidir: pipe tablo kesintisiz kalir, bolunmede de yinelenir
        bs = yz.kayit_baslat("\n".join(ust), tekrar=[hdr, sep] if grid else [])
        if grid:
            for r in range(min_r, max_r + 1):
                hucreler = [grid.get((r, c), "") for c in range(min_c, max_c + 1)]
                yz.ekle("| " + str(r) + " | " + " | ".join(_pipe_hucre(h) for h in hucreler) + " |")
            notlar = []
            for ref in sy["merges"]:
                sol, _, _sag = ref.partition(":")
                r0, c0 = _koord_coz(sol)
                if r0 is None:
                    continue
                deger = grid.get((r0, c0), "")
                notlar.append(f"Birleşik hücre: {ref} = {_pipe_hucre(deger) if deger else '(boş)'}")
            for coord, metin in sy["comments"].items():
                if metin:
                    notlar.append(f"Yorum {coord}: {_pipe_hucre(metin)}")
            for tad, tref in sy["tables"]:
                notlar.append(f"Excel tablosu: {tad} ({tref})".replace(" ()", ""))
            if i == 1 and dn:
                for d in dn:
                    notlar.append(f"Adlandırılmış aralık: {d['name']} = {d['ref']}")
            if notlar:
                yz.ekle("")
                for satir in notlar:
                    yz.ekle(satir)
        else:
            yz.ekle("_(boş sayfa)_")
            if i == 1 and dn:
                for d in dn:
                    yz.ekle(f"Adlandırılmış aralık: {d['name']} = {d['ref']}")
        pages = yz.sayfalar(bs)
        ms = {"no": i, "name": ad, "pages": pages, "range": aralik, "rows": n_rows,
              "cols": n_cols, "formulas": formuller, "hidden": bool(sy["hidden"])}
        if sy["merges"]:
            ms["merges"] = len(sy["merges"])
        if sy["comments"]:
            ms["comments"] = len(sy["comments"])
        if sy["tables"]:
            ms["tables"] = [t[0] for t in sy["tables"]]
        if kirpildi:
            ms["truncated"] = True
        meta_sheets.append(ms)
        if grid:
            headers = [grid.get((min_r, c), "") for c in range(min_c, max_c + 1)]
            tables.append({
                "table_id": f"{slug}:xlsx:{i}", "kind": "xlsx", "sheet": ad,
                "pages": list(pages), "range": aralik, "headers": headers,
                "n_rows": max(0, n_rows - 1), "n_cols": n_cols, "formulas": formuller,
                "_anchor": ("| satır |", f"## Sayfa {i}: {ad}"),
            })
    md = yz.md(slug)
    md, redakte = redakte_uygula(md)
    meta = {"kind": "xlsx", "redacted": redakte, "engine": motor, "sheets": meta_sheets}
    if dn:
        meta["defined_names"] = dn
    return {"md": md, "meta": meta, "tables": tables, "slides": []}


def _xlsx_donustur(src: Path, slug: str) -> dict:
    yapi = _xlsx_yapi(src)
    sayfalar, motor = None, "stdlib"
    try:
        import openpyxl  # noqa: F401
        try:
            sayfalar = _xlsx_b(src, yapi)
            motor = "openpyxl"
        except Exception:
            sayfalar = None
    except ImportError:
        sayfalar = None
    if sayfalar is None:
        sayfalar = _xlsx_a(src, yapi)
        motor = "stdlib"
    return _xlsx_render(slug, yapi, sayfalar, motor)


# --------------------------------------------------------------------------- #
# XLS / ODS: python-calamine (B yolu; 0 bagimlilikli Rust calamine cekirdegi)
# --------------------------------------------------------------------------- #
def _calamine_deger(v) -> str:
    """calamine hucre degerini xlsx ile ayni gorunume cevir (tam sayi float -> int)."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, datetime.datetime):
        return _tarih_metin(v)
    if isinstance(v, datetime.date):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, datetime.time):
        return v.strftime("%H:%M:%S") if v.second else v.strftime("%H:%M")
    if isinstance(v, float):
        if v != v:
            return "NaN"
        if v.is_integer() and abs(v) < 1e15:
            return str(int(v))
        return str(v)
    if isinstance(v, int):
        return str(v)
    return str(v)


def _calamine_ac_denetle(path: Path, ext: str):
    """Dosyayi python-calamine ile acmayi dener -> (kabul, neden).

    PasswordError -> 'sifreli xls/ods'; diger hatalar -> 'bozuk xls/ods: ...'.
    python-calamine yoksa -> 'python-calamine yok (.xls/.ods okunamaz)'.
    """
    ad = "xls" if ext == ".xls" else "ods"
    try:
        import python_calamine
    except ImportError:
        return False, "python-calamine yok (.xls/.ods okunamaz)"
    try:
        wb = python_calamine.load_workbook(str(path))
    except Exception as e:
        pw = getattr(python_calamine, "PasswordError", None)
        if type(e).__name__ == "PasswordError" or (isinstance(pw, type) and isinstance(e, pw)):
            return False, f"sifreli {ad}"
        return False, f"bozuk {ad}: {type(e).__name__}: {e}"
    try:
        _ = wb.sheet_names
    except Exception as e:
        return False, f"bozuk {ad}: {type(e).__name__}: {e}"
    finally:
        try:
            wb.close()
        except Exception:
            pass
    return True, "ok"


def calamine_donustur(src: Path, slug: str, ext: str = None) -> dict:
    """xls/ods -> xlsx ile ayni bicimde md + meta + tables (motor: calamine).

    Formul/onbellek yoktur (calamine onbellek degerini verir); stil/bicim uygulanmaz.
    Doner: {"md","meta","tables","slides":[]}. python-calamine yoksa ValueError.
    """
    src = Path(src)
    ext = (ext or src.suffix or "").lower()
    try:
        import python_calamine
    except ImportError as e:
        raise ValueError("python-calamine yok (.xls/.ods okunamaz)") from e
    try:
        wb = python_calamine.load_workbook(str(src))
    except Exception as e:
        if type(e).__name__ == "PasswordError":
            raise ValueError(f"sifreli {ext.lstrip('.')}") from e
        raise ValueError(f"bozuk {ext.lstrip('.')}: {type(e).__name__}: {e}") from e
    sonuc_sayfalar, yapi_sayfalar = [], []
    try:
        adlar = list(wb.sheet_names or [])
        gizli_map = {}
        try:
            for m in (wb.sheets_metadata or []):
                ad = getattr(m, "name", None)
                vis = str(getattr(m, "visible", "") or "").lower()
                gizli_map[ad] = vis.endswith("hidden")  # Hidden + VeryHidden
        except Exception:
            gizli_map = {}
        for ad in adlar:
            grid = {}
            merges = []
            try:
                sh = wb.get_sheet_by_name(ad)
                ham = sh.to_python() or []
                bas = getattr(sh, "start", None)
                r0, c0 = (int(bas[0]), int(bas[1])) if (isinstance(bas, (tuple, list)) and len(bas) >= 2) else (0, 0)
                try:
                    mh = sh.merged_cell_ranges
                    if mh:
                        merges = [m for m in mh if isinstance(m, str)]
                except Exception:
                    merges = []
            except Exception:
                ham, r0, c0 = [], 0, 0
            for i, satir in enumerate(ham if isinstance(ham, list) else []):
                hucreler = satir if isinstance(satir, (list, tuple)) else [satir]
                for j, deger in enumerate(hucreler):
                    metin = _calamine_deger(deger)
                    if metin != "":
                        grid[(r0 + i + 1, c0 + j + 1)] = metin
            gizli = bool(gizli_map.get(ad, False))
            yapi_sayfalar.append({"name": str(ad), "state": "hidden" if gizli else "visible",
                                  "hidden": gizli, "target": "", "merges": merges,
                                  "comments": {}, "tables": []})
            sonuc_sayfalar.append({"grid": grid, "formulas": 0})
    finally:
        try:
            wb.close()
        except Exception:
            pass
    yapi = {"sheets": yapi_sayfalar, "defined_names": [], "date1904": False, "stiller": Stiller()}
    sonuc = _xlsx_render(slug, yapi, sonuc_sayfalar, "calamine")
    sonuc["meta"]["ext"] = ext
    _anchor_coz(sonuc.get("tables") or [], sonuc["md"])
    return sonuc


def xls_donustur(src: Path, slug: str) -> dict:
    """Eski Excel .xls (OLE/BIFF) -> calamine_donustur."""
    return calamine_donustur(src, slug, ".xls")


def ods_donustur(src: Path, slug: str) -> dict:
    """OpenDocument Spreadsheet .ods -> calamine_donustur."""
    return calamine_donustur(src, slug, ".ods")


# --------------------------------------------------------------------------- #
# PPTX: A yolu (stdlib zip + XML) / B yolu (python-pptx) -> ortak slayt modeli
# --------------------------------------------------------------------------- #
_ATLANAN_PH = {"sldNum", "dt", "ftr", "hdr"}


def _pptx_rels(z, yol: str) -> dict:
    rels = {}
    try:
        root = _xml_fromstring(z.read(yol))
    except Exception:
        return rels
    for rel in root:
        if _yerel(rel.tag) == "Relationship":
            rels[rel.get("Id")] = (rel.get("Type") or "", rel.get("Target") or "")
    return rels


def _pptx_hedef(dizin: str, target: str) -> str:
    t = (target or "").replace("\\", "/")
    if t.startswith("/"):
        return t.lstrip("/")
    return posixpath.normpath(posixpath.join(dizin, t))


def _pptx_p_metni(p) -> str:
    out = []
    for el in p.iter():
        lt = _yerel(el.tag)
        if lt == "t":
            out.append(el.text or "")
        elif lt == "br":
            out.append("\n")
    return "".join(out)


def _pptx_paragraflar(tx_body) -> list:
    out = []
    for p in tx_body:
        if _yerel(p.tag) != "p":
            continue
        lvl = 0
        for ch in p:
            if _yerel(ch.tag) == "pPr":
                try:
                    lvl = int(ch.get("lvl") or 0)
                except (TypeError, ValueError):
                    lvl = 0
        metin = _pptx_p_metni(p).strip()
        if metin:
            out.append([lvl, metin])
    return out


def _pptx_ph_tipi(sp):
    for el in sp.iter():
        if _yerel(el.tag) == "ph":
            return el.get("type") or "body"
    return None


def _pptx_tablo_coz(tbl) -> list:
    rows = []
    for tr in tbl:
        if _yerel(tr.tag) != "tr":
            continue
        cells = []
        for tc in tr:
            if _yerel(tc.tag) != "tc":
                continue
            parcalar = []
            for p in tc.iter():
                if _yerel(p.tag) == "p":
                    t = re.sub(r"\s+", " ", _pptx_p_metni(p)).strip()
                    if t:
                        parcalar.append(t)
            cells.append(" ".join(parcalar))
        rows.append(cells)
    return rows


def _pptx_notlar(xml_bytes: bytes) -> str:
    try:
        root = _xml_fromstring(xml_bytes)
    except Exception:
        return ""
    out = []
    for sp in root.iter():
        if _yerel(sp.tag) != "sp":
            continue
        ph = _pptx_ph_tipi(sp)
        if ph in _ATLANAN_PH or ph == "sldImg":
            continue
        tx = next((x for x in sp if _yerel(x.tag) == "txBody"), None)
        if tx is None:
            continue
        out.extend(metin for _lvl, metin in _pptx_paragraflar(tx))
    return "\n".join(out).strip()


def _pptx_slayt_yapi(xml_bytes: bytes, notlar_bytes=None) -> dict:
    root = _xml_fromstring(xml_bytes)
    s = {"title": "", "bullets": [], "tables": [], "images": 0, "notes": "", "hidden": False}
    try:
        s["hidden"] = (root.get("show") == "0")
    except Exception:
        pass
    sp_tree = None
    for el in root.iter():
        if _yerel(el.tag) == "spTree":
            sp_tree = el
            break

    def gez(el):
        for ch in el:
            lt = _yerel(ch.tag)
            if lt == "sp":
                ph = _pptx_ph_tipi(ch)
                if ph in _ATLANAN_PH:
                    continue
                tx = next((x for x in ch if _yerel(x.tag) == "txBody"), None)
                if tx is None:
                    continue
                paragraflar = _pptx_paragraflar(tx)
                if ph in ("title", "ctrTitle"):
                    if paragraflar:
                        parca = re.sub(r"\s+", " ", " ".join(t for _l, t in paragraflar)).strip()
                        s["title"] = (s["title"] + " " + parca).strip()
                else:
                    s["bullets"].extend(paragraflar)
            elif lt == "pic":
                s["images"] += 1
            elif lt == "graphicFrame":
                tbl = next((x for x in ch.iter() if _yerel(x.tag) == "tbl"), None)
                if tbl is not None:
                    s["tables"].append(_pptx_tablo_coz(tbl))
            elif lt == "grpSp":
                gez(ch)
            elif lt in ("AlternateContent", "Choice", "Fallback"):
                gez(ch)

    if sp_tree is not None:
        gez(sp_tree)
    if not s["title"] and s["bullets"]:
        s["title"] = s["bullets"][0][1]
        s["bullets"] = s["bullets"][1:]
    if notlar_bytes is not None:
        s["notes"] = _pptx_notlar(notlar_bytes)
    return s


def _pptx_a(src: Path) -> list:
    """A yolu (stdlib): presentation.xml + rels sirasi; slideN.xml; notesSlideN.xml."""
    with zipfile.ZipFile(src) as z:
        adlar = set(z.namelist())
        pres = _xml_fromstring(z.read("ppt/presentation.xml"))
        rels = _pptx_rels(z, "ppt/_rels/presentation.xml.rels")
        rids = []
        for el in pres.iter():
            if _yerel(el.tag) == "sldId":
                rid = _rid_bul(el)
                if rid:
                    rids.append(rid)
        slaytlar = []
        for rid in rids:
            _tip, hedef = rels.get(rid, ("", ""))
            yol = _pptx_hedef("ppt", hedef)
            if yol not in adlar:
                continue
            notlar = None
            dz, tb = posixpath.split(yol)
            srels_yol = posixpath.join(dz, "_rels", tb + ".rels")
            if srels_yol in adlar:
                for _r2, (tip2, hedef2) in _pptx_rels(z, srels_yol).items():
                    if tip2.endswith("/notesSlide"):
                        nyol = _pptx_hedef(dz, hedef2)
                        if nyol in adlar:
                            notlar = z.read(nyol)
                        break
            slaytlar.append(_pptx_slayt_yapi(z.read(yol), notlar))
        return slaytlar


def _pptx_b(src: Path) -> list:
    """B yolu (python-pptx): baslik/madde duzeyi/tablo/gorsel/not. Hata verirse A'ya dusulur."""
    from pptx import Presentation
    prs = Presentation(str(src))
    slaytlar = []
    for slide in prs.slides:
        s = {"title": "", "bullets": [], "tables": [], "images": 0, "notes": "", "hidden": False}
        try:
            s["hidden"] = (slide._element.get("show") == "0")
        except Exception:
            pass

        def gez(sekil_listesi):
            for sh in sekil_listesi:
                st_adi = getattr(getattr(sh, "shape_type", None), "name", "")
                if st_adi == "GROUP":
                    gez(sh.shapes)
                    continue
                if st_adi in ("PICTURE", "LINKED_PICTURE"):
                    s["images"] += 1
                    continue
                if getattr(sh, "has_table", False):
                    try:
                        rows = []
                        for row in sh.table.rows:
                            rows.append([re.sub(r"\s+", " ", c.text or "").strip() for c in row.cells])
                        s["tables"].append(rows)
                    except Exception:
                        pass
                    continue
                if not getattr(sh, "has_text_frame", False):
                    continue
                ph = ""
                if getattr(sh, "is_placeholder", False):
                    try:
                        ph = getattr(sh.placeholder_format.type, "name", "") or ""
                    except Exception:
                        ph = ""
                if ph in ("SLIDE_NUMBER", "DATE", "FOOTER", "HEADER"):
                    continue
                tf = sh.text_frame
                if ph in ("TITLE", "CENTER_TITLE"):
                    t = re.sub(r"\s+", " ", tf.text or "").strip()
                    if t:
                        s["title"] = (s["title"] + " " + t).strip()
                else:
                    for p in tf.paragraphs:
                        metin = (p.text or "").strip()
                        if metin:
                            s["bullets"].append([int(p.level or 0), metin])

        gez(slide.shapes)
        if not s["title"]:
            try:
                if slide.shapes.title is not None:
                    s["title"] = re.sub(r"\s+", " ", slide.shapes.title.text or "").strip()
            except Exception:
                pass
        if not s["title"] and s["bullets"]:
            s["title"] = s["bullets"][0][1]
            s["bullets"] = s["bullets"][1:]
        try:
            if slide.has_notes_slide:
                tf = slide.notes_slide.notes_text_frame
                if tf is not None:
                    s["notes"] = (tf.text or "").strip()
        except Exception:
            pass
        slaytlar.append(s)
    return slaytlar


def _pptx_render(slug: str, slaytlar: list, motor: str) -> dict:
    yz = BlokYazici()
    meta_slides, slide_rows, tables = [], [], []
    for i, s in enumerate(slaytlar, 1):
        baslik = s["title"] or "(başlıksız)"
        notlar = (s["notes"] or "").strip()
        bs = yz.kayit_baslat(f"## Slayt {i}: {baslik}")
        if s.get("hidden"):
            yz.ekle("_(gizli slayt)_")
        for lvl, metin in s["bullets"]:
            girinti = "  " * max(0, int(lvl or 0))
            satirlar = str(metin).split("\n")
            yz.ekle(f"{girinti}- {satirlar[0]}")
            for devam in satirlar[1:]:
                if devam.strip():
                    yz.ekle(f"{girinti}  {devam}")
        if not s["bullets"] and not s["tables"] and not notlar and not s["images"]:
            yz.ekle("_(boş slayt)_")
        if s["images"]:
            yz.ekle(f"_({s['images']} görsel)_")
        for j, tbl in enumerate(s["tables"], 1):
            yz.ekle("")
            yz.ekle(f"**Tablo {j}:**")
            for satir in _pipe_tablo(tbl):
                yz.ekle(satir)
            tables.append({
                "table_id": f"{slug}:pptx:{i}:{j}", "kind": "pptx", "sheet": f"Slayt {i}",
                "range": f"A1:{_kolon_harf(max(1, max((len(r) for r in tbl), default=1)))}"
                         f"{max(1, len(tbl))}",
                "headers": [str(x) for x in (tbl[0] if tbl else [])],
                "n_rows": max(0, len(tbl) - 1),
                "n_cols": max((len(r) for r in tbl), default=0), "formulas": 0,
                "_anchor": (f"**Tablo {j}:**", f"## Slayt {i}: "),
                "_pages_ref": i,
            })
        if notlar:
            yz.ekle("")
            yz.ekle("**Notlar:** " + notlar)
        pages = yz.sayfalar(bs)
        ms = {"no": i, "title": s["title"], "pages": pages, "bullets": len(s["bullets"]),
              "has_notes": bool(notlar), "notes_chars": len(notlar),
              "images": s["images"], "tables": len(s["tables"])}
        if s.get("hidden"):
            ms["hidden"] = True
        meta_slides.append(ms)
        slide_rows.append({"slide_no": i, "pages": list(pages), "title": s["title"],
                           "bullets": len(s["bullets"]), "notes_chars": len(notlar),
                           "images": s["images"], "tables": len(s["tables"])})
    for t in tables:
        ref = t.pop("_pages_ref")
        t["pages"] = list(slide_rows[ref - 1]["pages"])
    md = yz.md(slug)
    md, redakte = redakte_uygula(md)
    meta = {"kind": "pptx", "redacted": redakte, "engine": motor, "slides": meta_slides}
    return {"md": md, "meta": meta, "tables": tables, "slides": slide_rows}


def _pptx_donustur(src: Path, slug: str) -> dict:
    slaytlar, motor = None, "stdlib"
    try:
        import pptx  # noqa: F401
        try:
            slaytlar = _pptx_b(src)
            motor = "python-pptx"
        except Exception:
            slaytlar = None
    except ImportError:
        slaytlar = None
    if slaytlar is None:
        slaytlar = _pptx_a(src)
        motor = "stdlib"
    return _pptx_render(slug, slaytlar, motor)


# --------------------------------------------------------------------------- #
# CSV / TSV
# --------------------------------------------------------------------------- #
def _ayirici_algila(metin: str, uzanti: str) -> str:
    """TSV -> '\\t'; CSV -> ilk 20 dolu satirda tutarli en cok gecen ayirac (, ; \\t |)."""
    if uzanti == ".tsv":
        return "\t"
    ornek = [ln for ln in metin.splitlines()[:40] if ln.strip()][:20]
    if not ornek:
        return ","
    en_iyi, en_skor = ",", (0, 0)
    for aday in CSV_AYIRACLAR:
        sayilar = []
        for ln in ornek:
            # tirnak disi sayim (basit)
            tirnak = False
            say = 0
            for ch in ln:
                if ch == '"':
                    tirnak = not tirnak
                elif ch == aday and not tirnak:
                    say += 1
            sayilar.append(say)
        pozitif = [s for s in sayilar if s > 0]
        if not pozitif:
            continue
        # tutarlilik: en sik gorulen degerin orani; skor = (tutarlilik, toplam sayim)
        from collections import Counter
        sik = Counter(sayilar).most_common(1)[0][1]
        skor = (sik / len(sayilar), sum(pozitif))
        if skor > en_skor:
            en_iyi, en_skor = aday, skor
    return en_iyi


def _csv_bloklari(satirlar: list, header: list) -> list:
    """500 veri satiri ve <=2400 kar bloglari -> (bloklar[(a,b,[satir_metinleri])], hdr, sep)."""
    n_cols = len(header)
    hdr = _pipe_satir(header)
    sep = "| " + " | ".join("---" for _ in range(n_cols)) + " |"
    pay = len(hdr) + 1 + len(sep) + 1 + 30  # baslik + hdr + sep + yeni satirlar
    parca_sinir = max(200, MAKS_BLOK - pay)
    bloklar = []
    mevcut, uzunluk, bas = [], pay, 1
    for idx, row in enumerate(satirlar, 1):
        norm = list(row) + [""] * (n_cols - len(row))
        satir = _pipe_satir(norm[:n_cols])
        parcalar, kalan = [], satir
        while len(kalan) > parca_sinir:
            parcalar.append(kalan[:parca_sinir])
            kalan = kalan[parca_sinir:]
        parcalar.append(kalan)
        for parca in parcalar:
            if not mevcut:
                bas, uzunluk = idx, pay
            elif len(mevcut) >= CSV_BLOK_SATIR or uzunluk + 1 + len(parca) > MAKS_BLOK:
                bloklar.append((bas, idx - 1, mevcut))
                mevcut, uzunluk, bas = [], pay, idx
            mevcut.append(parca)
            uzunluk += len(parca) + 1
    if mevcut:
        bloklar.append((bas, len(satirlar), mevcut))
    return bloklar, hdr, sep


def _csv_donustur(src: Path, slug: str) -> dict:
    uzanti = src.suffix.lower()
    metin, kodlama = metin_coz(src.read_bytes())
    metin = metin.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if not metin.strip():
        raise ValueError("csv/tsv bos")
    ayirac = _ayirici_algila(metin, uzanti)
    try:
        ham = list(csv.reader(io.StringIO(metin, newline=""), delimiter=ayirac))
    except csv.Error as e:
        raise ValueError(f"csv ayristirilamadi: {e}") from e
    satirlar = [r for r in ham if any((c or "").strip() for c in r)]
    if not satirlar:
        raise ValueError("csv/tsv bos")
    n_cols = max(len(r) for r in satirlar)
    header = [(c or "").strip() for c in satirlar[0]] + [""] * (n_cols - len(satirlar[0]))
    veri = [list(r) + [""] * (n_cols - len(r)) for r in satirlar[1:]]
    bloklar, hdr, sep = _csv_bloklari(veri, header)
    md_parcalari = []
    for a, b, rows in bloklar:
        baslik = f"## Satırlar {a}–{b}"
        govde = "\n".join([baslik, hdr, sep] + rows)
        if len(govde) > MAKS_BLOK:
            # baslik biraz uzun geldiyse satirlari kirp (guvenlik agi)
            govde = govde[:MAKS_BLOK].rstrip()
        md_parcalari.append(govde)
    md = md_birlestir(slug, md_parcalari)
    md, redakte = redakte_uygula(md)
    # tablo offseti (redakte sonrasi): ilk pipe basligi
    off = md.find("\n| ")
    off = off + 1 if off >= 0 else 0
    tables = [{
        "table_id": f"{slug}:csv", "kind": "csv", "sheet": None, "pages": list(range(1, len(md_parcalari) + 1)),
        "range": f"A1:{_kolon_harf(n_cols)}{len(veri) + 1}", "headers": header,
        "n_rows": len(veri), "n_cols": n_cols, "formulas": 0, "md_offset": off,
    }]
    meta = {"kind": "csv", "redacted": redakte, "rows": len(veri), "cols": n_cols, "encoding": kodlama,
            "delimiter": ayirac, "pages": list(range(1, len(md_parcalari) + 1)), "blocks": len(md_parcalari)}
    if uzanti == ".tsv":
        meta["format"] = "tsv"
    return {"md": md, "meta": meta, "tables": tables, "slides": []}


# --------------------------------------------------------------------------- #
# HTML (bs4 + markdownify; yoksa stdlib HTMLParser yedegi)
# --------------------------------------------------------------------------- #
_HTML_ATILAN = ("script", "style", "noscript", "template", "iframe", "object", "embed", "svg", "canvas")


def _md_sadelestir(md: str) -> str:
    md = (md or "").replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    md = re.sub(r"[ \t]+\n", "\n", md)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip()


def _html_temizle(soup):
    for el in list(soup.find_all(string=lambda s: type(s).__name__ == "Comment")):
        el.extract()
    for ad in _HTML_ATILAN:
        for el in soup.find_all(ad):
            el.decompose()
    for el in soup.find_all(True):
        for k in list(el.attrs.keys()):
            kl = k.lower()
            deger = el.attrs.get(k)
            if kl.startswith("on"):
                del el.attrs[k]
            elif kl in ("href", "src", "xlink:href", "action") and isinstance(deger, str) and \
                    deger.strip().lower().startswith(("javascript:", "data:text/html", "vbscript:")):
                del el.attrs[k]
            elif kl == "style":
                del el.attrs[k]
    for el in soup.find_all("img"):
        src = el.get("src") or ""
        if not isinstance(src, str) or not src.strip() or src.startswith("data:"):
            if not (el.get("alt") or "").strip():
                el.decompose()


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


def _html_md(html_text: str, baslik_ekle: bool = True):
    """HTML -> (baslik, markdown). bs4+markdownify varsa onu kullanir.

    baslik_ekle=True ise <title> markdown'un basina '# Baslik' olarak eklenir
    (ilk baslik zaten ayniysa eklenmez). EPUB bolumleri baslik_ekle=False ile cagirir.
    """
    html_text = html_text or ""
    try:
        from bs4 import BeautifulSoup
        import markdownify
        try:
            soup = BeautifulSoup(html_text, "lxml")
        except Exception:
            soup = BeautifulSoup(html_text, "html.parser")
        title = ""
        if soup.title is not None and soup.title.string:
            title = re.sub(r"\s+", " ", soup.title.string).strip()
        _html_temizle(soup)
        if soup.head is not None:
            soup.head.decompose()
        kok = soup.body if soup.body is not None else soup
        try:
            md = markdownify.markdownify(str(kok), heading_style="ATX", bullets="-",
                                         strong_em_symbol="*", escape_asterisks=False,
                                         escape_underscores=False)
        except TypeError:
            md = markdownify.markdownify(str(kok), heading_style="ATX", bullets="-")
        md = _md_sadelestir(md)
        if baslik_ekle and title and md.strip() != f"# {title}" and not md.startswith(f"# {title}\n"):
            md = f"# {title}\n\n{md}" if md else f"# {title}"
        return title, md
    except ImportError:
        pass
    title, md = _html_md_stdlib(html_text)
    if baslik_ekle and title and md.strip() != f"# {title}" and not md.startswith(f"# {title}\n"):
        md = f"# {title}\n\n{md}" if md else f"# {title}"
    return title, md


def _html_md_stdlib(html_text: str):
    title = ""
    m = re.search(r"<title[^>]*>(.*?)</title>", html_text, flags=re.I | re.S)
    if m:
        title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(1))).strip()
    return title, _basit_html_md(html_text)


def _paragraflari_ekle(yz: BlokYazici, md: str) -> None:
    """Markdown metnini paragraf sinirinda bloklara ekler (uzun paragraf 2400'de bolunur)."""
    for para in re.split(r"\n\s*\n", md or ""):
        para = para.strip("\n")
        if para.strip():
            yz.ekle(para)
            yz.ekle("")


def _html_donustur(src: Path, slug: str) -> dict:
    metin, kodlama = metin_coz(src.read_bytes())
    title, md = _html_md(metin)
    md = _md_sadelestir(md)
    if not md:
        if title:
            md = f"# {title}"
        else:
            raise ValueError("html: metin icerigi yok")
    yz = BlokYazici()
    bs = yz.kayit_baslat("")
    _paragraflari_ekle(yz, md)
    pages = yz.sayfalar(bs)
    tam_md = yz.md(slug)
    tam_md, redakte = redakte_uygula(tam_md)
    meta = {"kind": "html", "redacted": redakte, "title": title, "pages": len(pages), "encoding": kodlama}
    return {"md": tam_md, "meta": meta, "tables": [], "slides": []}


# --------------------------------------------------------------------------- #
# EPUB: container.xml -> OPF manifest/spine -> bolum XHTML -> markdown
# --------------------------------------------------------------------------- #
def _epub_coz(z, adlar: set, opf_yolu: str, href: str) -> str:
    """OPF dizinine gore href coz (yuzde-kodlama ve #parca dahil)."""
    t = (href or "").split("#", 1)[0]
    t = urllib.parse.unquote(t).replace("\\", "/")
    if t.startswith("/"):
        yol = posixpath.normpath(t.lstrip("/"))
    else:
        yol = posixpath.normpath(posixpath.join(posixpath.dirname(opf_yolu), t))
    if yol in adlar:
        return yol
    ham = posixpath.normpath(posixpath.join(posixpath.dirname(opf_yolu), (href or "").split("#", 1)[0]))
    return ham if ham in adlar else yol


def _epub_donustur(src: Path, slug: str) -> dict:
    with zipfile.ZipFile(src) as z:
        adlar = set(z.namelist())
        if "META-INF/container.xml" not in adlar:
            raise ValueError("META-INF/container.xml yok")
        cont = _xml_fromstring(z.read("META-INF/container.xml"))
        opf_yolu = ""
        for el in cont.iter():
            if _yerel(el.tag) == "rootfile":
                opf_yolu = el.get("full-path") or ""
                break
        if not opf_yolu or opf_yolu not in adlar:
            raise ValueError("epub: OPF (rootfile) bulunamadi")
        opf = _xml_fromstring(z.read(opf_yolu))
        kitap_adi = ""
        manifest, spine = {}, []
        for el in opf.iter():
            lt = _yerel(el.tag)
            if lt == "title" and not kitap_adi:
                kitap_adi = re.sub(r"\s+", " ", "".join(el.itertext())).strip()
            elif lt == "item":
                manifest[el.get("id") or ""] = {"href": el.get("href") or "",
                                                "media": (el.get("media-type") or "").lower(),
                                                "props": el.get("properties") or ""}
            elif lt == "itemref":
                idref = el.get("idref") or ""
                if idref:
                    spine.append(idref)
        yz = BlokYazici()
        bolum_basliklari = []
        xhtml_turu = ("application/xhtml+xml", "text/html", "application/xml", "text/xml")
        for idref in spine:
            item = manifest.get(idref)
            if not item:
                continue
            if item["media"] and item["media"] not in xhtml_turu:
                continue
            yol = _epub_coz(z, adlar, opf_yolu, item["href"])
            if yol not in adlar:
                continue
            try:
                ham = z.read(yol)
                try:
                    xhtml = ham.decode("utf-8-sig")
                except UnicodeDecodeError:
                    xhtml, _ = metin_coz(ham)
            except Exception:
                continue
            title, md = _html_md(xhtml, baslik_ekle=False)
            md = _md_sadelestir(md)
            # ilk markdown basligi bolum basligi olur; govdeden cikarilir
            baslik = ""
            m = re.match(r"^#\s+(.+?)\s*$", md.split("\n", 1)[0]) if md else None
            if m:
                baslik = m.group(1).strip()
                md = md.split("\n", 1)[1].lstrip("\n") if "\n" in md else ""
            if not baslik:
                baslik = title or f"Bölüm {len(bolum_basliklari) + 1}"
            if not md.strip() and not baslik:
                continue
            bs = yz.kayit_baslat(f"# {baslik}")
            if md.strip():
                _paragraflari_ekle(yz, md)
            else:
                yz.ekle("_(boş bölüm)_")
            pages = yz.sayfalar(bs)
            bolum_basliklari.append({"baslik": baslik, "pages": pages})
        if not bolum_basliklari:
            raise ValueError("epub: metin iceren bolum yok")
    md = yz.md(slug)
    md, redakte = redakte_uygula(md)
    meta = {"kind": "epub", "redacted": redakte, "chapters": len(bolum_basliklari),
            "title": kitap_adi, "pages": sayfa_sayisi(md),
            "chapter_titles": [b["baslik"] for b in bolum_basliklari]}
    return {"md": md, "meta": meta, "tables": [], "slides": []}


# --------------------------------------------------------------------------- #
# IPYNB: her hucre bir blok (markdown + kod citi + kisa cikti ozeti)
# --------------------------------------------------------------------------- #
def _ipynb_kaynak(hucre: dict) -> str:
    kaynak = hucre.get("source", hucre.get("input", ""))
    if isinstance(kaynak, list):
        kaynak = "".join(str(x) for x in kaynak)
    return str(kaynak or "").replace("\r\n", "\n").replace("\r", "\n").strip("\n")


def _ipynb_cikti_ozeti(hucre: dict, sinir: int = 600) -> str:
    parcalar = []
    for out in hucre.get("outputs") or []:
        if not isinstance(out, dict):
            continue
        tur = out.get("output_type") or ""
        metin = ""
        if tur == "stream":
            metin = out.get("text", "")
        elif tur in ("execute_result", "display_data"):
            data = out.get("data") or {}
            if isinstance(data.get("text/plain"), (list, str)):
                metin = data.get("text/plain")
            elif any(k.startswith("image/") for k in data):
                metin = "[görsel çıktı]"
        elif tur == "error":
            metin = f"{out.get('ename') or 'Hata'}: {out.get('evalue') or ''}".strip()
        if isinstance(metin, list):
            metin = "".join(str(x) for x in metin)
        metin = str(metin or "").strip()
        if not metin:
            continue
        if len(metin) > sinir:
            metin = metin[:sinir].rstrip() + "…"
        parcalar.append(metin)
        if sum(len(p) for p in parcalar) > 1200:
            break
    return "\n".join(parcalar)


def _ipynb_donustur(src: Path, slug: str) -> dict:
    metin, kodlama = metin_coz(src.read_bytes())
    try:
        nb = json.loads(metin)
    except json.JSONDecodeError as e:
        raise ValueError(f"gecersiz ipynb (json): {e}") from e
    if not isinstance(nb, dict):
        raise ValueError("gecersiz ipynb (kok nesne degil)")
    hucreler = nb.get("cells")
    if hucreler is None and isinstance(nb.get("worksheets"), list):
        hucreler = [c for ws in nb["worksheets"] if isinstance(ws, dict) for c in (ws.get("cells") or [])]
    if not isinstance(hucreler, list):
        raise ValueError("gecersiz ipynb (cells listesi yok)")
    meta_ham = nb.get("metadata") if isinstance(nb.get("metadata"), dict) else {}
    kernel = ""
    for yol in (("kernelspec", "language"), ("kernelspec", "name"), ("language_info", "name")):
        d = meta_ham
        for k in yol:
            d = d.get(k) if isinstance(d, dict) else None
        if isinstance(d, str) and d.strip():
            kernel = d.strip()
            break
    yz = BlokYazici()
    sayilan = {"code": 0, "markdown": 0, "raw": 0}
    for hucre in hucreler:
        if not isinstance(hucre, dict):
            continue
        tur = str(hucre.get("cell_type") or "markdown").lower()
        kaynak = _ipynb_kaynak(hucre)
        if tur == "code":
            if not kaynak.strip() and not _ipynb_cikti_ozeti(hucre):
                continue
            dil = kernel if kernel and kernel.isalpha() else "python"
            blok = f"```{dil}\n{kaynak.rstrip()}\n```"
            cikti = _ipynb_cikti_ozeti(hucre)
            if cikti:
                blok += "\n\n**Çıktı:**\n```text\n" + cikti.replace("```", "'''") + "\n```"
        elif tur == "raw":
            if not kaynak.strip():
                continue
            blok = kaynak
        else:
            tur = "markdown"
            if not kaynak.strip():
                continue
            blok = kaynak
        yz.kayit_baslat("")  # her hucre ayri blok (tek hucre >2400 ise kendi icinde bolunur)
        yz.ekle(blok)
        sayilan[tur] = sayilan.get(tur, 0) + 1
    pages = yz.sayfalar(1)
    if not pages:
        raise ValueError("ipynb: bos defter (icerik yok)")
    md = yz.md(slug)
    md, redakte = redakte_uygula(md)
    meta = {"kind": "ipynb", "redacted": redakte, "cells": sum(sayilan.values()),
            "code_cells": sayilan.get("code", 0), "markdown_cells": sayilan.get("markdown", 0),
            "total_cells": len(hucreler), "kernel": kernel or "python", "pages": len(pages)}
    return {"md": md, "meta": meta, "tables": [], "slides": []}


# --------------------------------------------------------------------------- #
# DOCX zenginlestirme (mammoth + python-docx; yalniz metin_donustur'dan cagrilir)
# --------------------------------------------------------------------------- #
def _wq(tag: str) -> str:
    return f"{{http://schemas.openxmlformats.org/wordprocessingml/2006/main}}{tag}"


def zengin_var() -> bool:
    """mammoth veya python-docx import edilebiliyor mu?"""
    for ad in ("mammoth", "docx"):
        try:
            __import__(ad)
            return True
        except Exception:
            continue
    return False


def _docx_p_metinler(el) -> list:
    out = []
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
            out.append(t)
    return out


def _docx_xml_liste(z, adlar: set, onek: str, etiket=None) -> list:
    """word/<onek>N.xml dosyalarindan paragraf metinleri (etiket verilirse o cocuklar)."""
    out = []
    desen = re.compile(re.escape(onek) + r"\d*\.xml$")
    for ad in sorted(a for a in adlar if posixpath.dirname(a) == "word" and desen.match(posixpath.basename(a))):
        try:
            root = _xml_fromstring(z.read(ad))
        except Exception:
            continue
        if etiket:
            for el in root:
                if _yerel(el.tag) != etiket:
                    continue
                if el.get(_wq("type")) in ("separator", "continuationSeparator", "continuationNotice"):
                    continue
                if etiket in ("footnote", "endnote") and el.get(_wq("id")) in ("-1", "0"):
                    continue
                ps = _docx_p_metinler(el)
                if ps:
                    out.append(re.sub(r"\s+", " ", " ".join(ps)).strip())
        else:
            ps = _docx_p_metinler(root)
            if ps:
                out.append(re.sub(r"\s+", " ", " ".join(ps)).strip())
    return out


def _docx_pydocx_ustalt(path: Path):
    from docx import Document
    d = Document(str(path))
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


def _docx_pydocx_govde(path: Path) -> str:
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
            out.append("\n".join(_pipe_tablo(rows)))
    return "\n\n".join(out)


def docx_zengin(path: Path) -> str:
    """docx -> zengin metin: mammoth (dipnot/liste/izlenen degisiklik) + python-docx
    (ustbilgi/altbilgi) + ham XML (yorumlar). Kutuphaneler yoksa/olamazsa eski
    metin_donustur.docx_metin davranisi (bozuk dosyada ValueError aynen yukselir)."""
    path = Path(path)
    govde, mammoth_kullanildi = None, False
    try:
        import mammoth
        with open(path, "rb") as f:
            html = (mammoth.convert_to_html(f).value or "").strip()
        if html:
            try:
                import markdownify
                govde = _md_sadelestir(markdownify.markdownify(
                    html, heading_style="ATX", bullets="-", strong_em_symbol="*",
                    escape_asterisks=False, escape_underscores=False))
            except ImportError:
                govde = _md_sadelestir(_basit_html_md(html))
            mammoth_kullanildi = True
    except Exception:
        govde = None
    if govde is None:
        try:
            govde = _docx_pydocx_govde(path)
        except ImportError:
            govde = None
        except Exception:
            govde = None
    if govde is None:
        import metin_donustur as _m
        return _m.docx_metin(path)
    parcalar = [govde] if govde.strip() else []
    ust = alt = None
    try:
        ust, alt = _docx_pydocx_ustalt(path)
    except Exception:
        ust = alt = None
    yorumlar, dipnotlar = [], []
    try:
        with zipfile.ZipFile(path) as z:
            adlar = set(z.namelist())
            if ust is None:
                ust = _docx_xml_liste(z, adlar, "header")
                alt = _docx_xml_liste(z, adlar, "footer")
            if "word/comments.xml" in adlar:
                yorumlar = _docx_xml_liste(z, adlar, "comments", "comment")
            if not mammoth_kullanildi:
                if "word/footnotes.xml" in adlar:
                    dipnotlar = _docx_xml_liste(z, adlar, "footnotes", "footnote")
                if "word/endnotes.xml" in adlar:
                    dipnotlar += _docx_xml_liste(z, adlar, "endnotes", "endnote")
    except Exception:
        ust = ust or []
        alt = alt or []
    for baslik, satirlar in (("## Üstbilgi", ust), ("## Altbilgi", alt),
                             ("## Yorumlar", yorumlar), ("## Dipnotlar", dipnotlar)):
        if satirlar:
            parcalar.append(baslik + "\n" + "\n".join(satirlar))
    return "\n\n".join(parcalar).strip()


# --------------------------------------------------------------------------- #
# Ana donusturucu (saf; diske yazmaz)
# --------------------------------------------------------------------------- #
def _anchor_coz(tables: list, md: str) -> None:
    """Tablolarin md_offset alanini (redakte sonrasi md uzerinde) doldurur."""
    for t in tables:
        capa = t.pop("_anchor", None)
        if not (isinstance(capa, tuple) and len(capa) == 2):
            t.setdefault("md_offset", 0)
            continue
        off = 0
        needle, bas = capa
        baslangic = md.find(bas) if bas else 0
        if baslangic < 0:
            baslangic = 0
        off = md.find(needle, baslangic) if needle else -1
        if off is None or off < 0:
            off = md.find(needle) if needle else -1
        if off is None or off < 0:
            off = 0
        t["md_offset"] = int(off)


def donustur_eser(src: Path, slug: str) -> dict:
    """Tek bir ofis kaynagini donustur (saf; diske yazmaz).

    Doner: {"md": str, "meta": dict, "tables": [dict], "slides": [dict]}.
    tables/slides satirlarinda 'book' yoktur; isle/eser_yaz ekler. Gizlilik
    redaksiyonu md'ye uygulanir; meta["redacted"] bulgu sayisidir.
    """
    src = Path(src)
    ext = src.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        sonuc = _xlsx_donustur(src, slug)
    elif ext in CALAMINE_UZANTILARI:
        return calamine_donustur(src, slug, ext)
    elif ext == ".pptx":
        sonuc = _pptx_donustur(src, slug)
    elif ext in (".csv", ".tsv"):
        sonuc = _csv_donustur(src, slug)
    elif ext in (".html", ".htm"):
        sonuc = _html_donustur(src, slug)
    elif ext == ".epub":
        sonuc = _epub_donustur(src, slug)
    elif ext == ".ipynb":
        sonuc = _ipynb_donustur(src, slug)
    else:
        raise ValueError(f"desteklenmeyen uzanti: {ext or '(yok)'}")
    meta = sonuc["meta"]
    meta.setdefault("redacted", 0)
    _anchor_coz(sonuc.get("tables") or [], sonuc["md"])
    return {"md": sonuc["md"], "meta": meta, "tables": sonuc.get("tables") or [],
            "slides": sonuc.get("slides") or []}


# --------------------------------------------------------------------------- #
# Slug, log, indeks (kitap bazli atomik) ve yazma
# --------------------------------------------------------------------------- #
_TR_MAP = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
                         "â": "a", "î": "i", "û": "u"})
OFIS_LOG_ALANLARI = ["file", "slug", "kind", "status", "note", "at"]


def slugify(name: str) -> str:
    """metin_donustur.slugify ile ayni: kucuk harf, TR->ASCII, alnum-disi -> '-', bos 'belge'."""
    s = (name or "").strip().lower().translate(_TR_MAP)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "belge"


def _slug_ata(src: Path, kullanilan: set, pdf_sluglari: set) -> str:
    """metin_donustur._slug_ata ile ayni mantik (varsa onu cagirir)."""
    try:
        import metin_donustur as _m
        if hasattr(_m, "_slug_ata"):
            return _m._slug_ata(src, kullanilan, pdf_sluglari)
    except Exception:
        pass
    base = slugify(src.stem)
    aday, i = base, 2
    while aday in kullanilan or aday in pdf_sluglari:
        aday = f"{base}-{i}"
        i += 1
    kullanilan.add(aday)
    return aday


def pdf_sluglari(raw: Path) -> set:
    """sources/raw'daki PDF kokleri (marker_runner'in cleaned klasorleri ezilmesin)."""
    out = set()
    try:
        for p in Path(raw).iterdir():
            if p.is_file() and p.suffix.lower() == ".pdf":
                out.add(p.stem)
                out.add(slugify(p.stem))
    except OSError:
        pass
    return out


def log_kaydet(space, file: str, slug: str, kind: str, status: str, note: str = "") -> None:
    """outputs/logs/ofis_donustur.csv'ye satir ekle (file,slug,kind,status,note,at)."""
    try:
        logs = Path(space) / "outputs" / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        yol = logs / "ofis_donustur.csv"
        yeni = not yol.exists()
        with open(yol, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if yeni:
                w.writerow(OFIS_LOG_ALANLARI)
            w.writerow([file, slug, kind, status, note, time.strftime("%Y-%m-%d %H:%M:%S")])
    except OSError:
        pass


def _jsonl_kitap_guncelle(yol: Path, book: str, yeni) -> None:
    """jsonl: ayni 'book' satirlarini cikar + yenilerini ekle; tmp + os.replace."""
    mevcut = []
    if yol.is_file():
        try:
            for ln in yol.read_text(encoding="utf-8", errors="replace").splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    r = json.loads(ln)
                except Exception:
                    continue
                if isinstance(r, dict) and r.get("book") != book:
                    mevcut.append(r)
        except OSError:
            mevcut = []
    satirlar = mevcut + [{"book": book, **{k: v for k, v in dict(r).items() if k != "book"}}
                         for r in (yeni or [])]
    if not satirlar and not yol.exists():
        return
    yol.parent.mkdir(parents=True, exist_ok=True)
    tmp = yol.with_name(f"{yol.name}.tmp_{os.getpid()}_{int(time.time() * 1000) % 100000}")
    icerik = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in satirlar)
    tmp.write_text(icerik, encoding="utf-8", newline="\n")
    os.replace(tmp, yol)


def indeks_guncelle(space, slug: str, tables, slides) -> None:
    """index/tables/tables.jsonl + index/slides.jsonl: kitap bazli atomik guncelleme."""
    idx = Path(space) / "index"
    _jsonl_kitap_guncelle(idx / "tables" / "tables.jsonl", slug, tables)
    _jsonl_kitap_guncelle(idx / "slides.jsonl", slug, slides)


def _atomik_yaz(yol: Path, metin: str) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    tmp = yol.with_name(f".{yol.name}.tmp_{os.getpid()}")
    tmp.write_text(metin, encoding="utf-8", newline="\n")
    os.replace(tmp, yol)


def eser_yaz(space, src, slug: str) -> dict:
    """Tek ofis kaynagini donustur + cleaned/<slug>/<slug>.md + _meta.json + indeks yaz.

    Resume kontrolu cagirana aittir. Doner: {"kind","meta","sayfa"}.
    """
    space = Path(space)
    src = Path(src)
    kabul, neden = intake_dogrula(src)
    if not kabul:
        raise ValueError(f"intake red: {neden}")
    eser = donustur_eser(src, slug)
    hedef = space / "cleaned" / slug
    _atomik_yaz(hedef / f"{slug}.md", eser["md"])
    _atomik_yaz(hedef / "_meta.json", json.dumps(eser["meta"], ensure_ascii=False, indent=1))
    indeks_guncelle(space, slug, eser["tables"], eser["slides"])
    return {"kind": eser["meta"].get("kind") or kind_algila(src), "meta": eser["meta"],
            "sayfa": sayfa_sayisi(eser["md"])}


# --------------------------------------------------------------------------- #
# Isleyici: sources/raw ofis dosyalari -> cleaned + indeks + log
# --------------------------------------------------------------------------- #
def isle(space, redo: bool = False, sessiz: bool = False) -> dict:
    """sources/raw icindeki ofis dosyalarini donusturur; sayim sozlugu dondurur.

    Slug plani tum desteklenen kaynaklar (metin + ofis) uzerinden, dosya adi sirasiyla
    hesaplanir; boylece metin_donustur.isle ile ayni dosya ayni slug'i alir.
    """
    space = Path(space)
    raw = space / "sources" / "raw"
    clean = space / "cleaned"
    n = {"islenen": 0, "atlanan": 0, "hatali": 0}

    def say(msg: str) -> None:
        if not sessiz:
            print(msg, flush=True)

    if not raw.is_dir():
        say("ofis_donustur: sources/raw yok, yapilacak is yok")
        return n
    try:
        tum = sorted((p for p in raw.iterdir()
                      if p.is_file() and p.suffix.lower() in DESTEKLENEN + METIN_UZANTILARI),
                     key=lambda p: p.name.lower())
    except OSError as e:
        say(f"ofis_donustur: sources/raw okunamadi: {e}")
        return n
    ofisler = [p for p in tum if p.suffix.lower() in DESTEKLENEN]
    if not ofisler:
        say("ofis_donustur: donusturulecek ofis dosyasi yok (no-op)")
        return n
    pdf_slug = pdf_sluglari(raw)
    kullanilan, plan = set(), {}
    for p in tum:
        plan[p.name] = _slug_ata(p, kullanilan, pdf_slug)
    say(f"ofis_donustur: {len(ofisler)} kaynak")
    for idx, src in enumerate(ofisler, 1):
        slug = plan[src.name]
        kind = kind_algila(src)
        md = clean / slug / f"{slug}.md"
        try:
            if (not redo and md.is_file() and md.stat().st_size > 0
                    and md.stat().st_mtime >= src.stat().st_mtime):
                n["atlanan"] += 1
                log_kaydet(space, src.name, slug, kind, "atlandi")
                say(f"[{idx}/{len(ofisler)}] ATLA (guncel): {src.name}")
                continue
            res = eser_yaz(space, src, slug)
            n["islenen"] += 1
            log_kaydet(space, src.name, slug, res["kind"], "ok", f"{res['sayfa']} sayfa")
            say(f"[{idx}/{len(ofisler)}] OK: {src.name} -> cleaned/{slug}/{slug}.md "
                f"({res['kind']}, {res['sayfa']} sayfa)")
        except Exception as e:  # bozuk dosya kosuyu oldurmez
            n["hatali"] += 1
            log_kaydet(space, src.name, slug, kind, "hata", f"{type(e).__name__}: {e}")
            say(f"[{idx}/{len(ofisler)}] HATA {src.name}: {type(e).__name__}: {e}")
    say(f"OFIS DONUSTUR: islenen={n['islenen']} atlanan={n['atlanan']} hatali={n['hatali']}")
    return n


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="KOVAN ofis/format -> Markdown donusturucu")
    ap.add_argument("space", nargs="?", default="",
                    help="petek kok klasoru (bos: KOVAN_SPACE / kovan_paths.space_root())")
    ap.add_argument("--redo", action="store_true", help="hedef md guncel olsa bile yeniden uret")
    args = ap.parse_args(argv)
    space = Path(args.space).expanduser() if args.space else kp.space_root()
    try:
        space = space.resolve()
    except OSError:
        space = space.absolute()
    if not space.is_dir():
        print(f"HATA: space klasoru bulunamadi: {space}")
        return 2
    isle(space, redo=args.redo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

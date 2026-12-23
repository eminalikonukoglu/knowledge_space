"""KOVAN — metin / markdown / docx / ofis / genel metin / ikili katalog -> Markdown.

sources/raw/* (ust duzey; rejected/ alt klasorleri taranmaz; .pdf haric) -> cleaned/<slug>/<slug>.md
  - .txt .md .docx: bu modulde (asagidaki kurallar); kind "book" / "docx"
  - .doc (eski Word, OLE): ms-office-com acikken gecici .docx -> docx hatti (kind "docx",
    meta kaynak_bicim=".doc", ceviri="ms-office-com"); COM yok/basarisizsa eski davranis:
    ikili katalog (kind "binary", ceviri="yok", ceviri_hata)
  - .xlsx .xlsm .xls .ods .pptx .ppt .csv .tsv .html .htm .epub .ipynb: ofis_donustur modulu
    (donustur_eser + ayni slug + _meta.json + index/tables + index/slides; .xls/.ods calamine;
    .xls/.ppt once ms-office-com ile OOXML'e cevrilir; .ppt COM yok/basarisizsa ikili katalog)
  - genel metin ailesi (GENEL_METIN_UZANTILARI: json/yaml/toml/ini/log/xml/sql/kod/tex/rst/
    svg/rtf... + UZANTISIZ_ADLAR: Makefile, .gitignore ...): duz metin gibi okunur; kind "text",
    _meta.json {"kind":"text","ext":<uzanti veya ad>,"redacted":N}. .rtf stdlib cozucuyle
    duz metne cevrilir; .svg XML metni olarak kalir.
  - gorseller (GORSEL_UZANTILARI: .png .jpg .jpeg .gif .bmp .webp .tiff .tif .heic .avif):
    gorsel_donustur modulu varsa model API'siyle ayrintili aciklama (kind "image";
    md_kur "## Görsel açıklaması" + <=2400 kar bloklar); API/goruntu hatasinda md yine
    yazilir ("## Açıklama alınamadı" sayfasi, meta aciklama="hata", hatali sayaci,
    --redo ile retry). Modul yoksa goruntuler eski ikili katalog davranisina duser.
  - taninmayan/ikili dosyalar (.bin .doc .ppt .zip ...): IKILI KATALOG sayfasi;
    kind "binary", ext; icerik cikarilmaz; ad/uzanti/boyut/sha256 + gorsel boyutu (PIL) +
    eski Office (OLE) notu. Gizli adlar (.env*, *.pem, id_rsa ...) islenmez (atlandi logu).

Kurallar:
  - slug: dosya adi kucuk harf, Turkce harfler ASCII'ye katlanir, alnum-disi -> '-'
    (cakisma varsa -2, -3 ...; PDF'in sahip oldugu slug ezilmez)
  - txt/md: UTF-8 BOM / UTF-16 BOM / UTF-8 / cp1254 / charset-normalizer; NUL iceren
    ikili icerik ve bos/yalniz bosluk reddedilir (ValueError). Sayfalar form-feed (\\f) ile
    ayrilir; her sayfa >2400 kar ise paragraf -> satir -> cumle -> kelime -> karakter
    sinirindan <=2400'lik parcalara bolunur; her parca ayri tekil artan <!-- s.N --> blogu
    olur (sayfa numarasi = blok sirasi; \f sayfalari sirayla bloklara yayilir).
  - docx: docx_donustur modulu varsa zengin donusum (B yolu mammoth+python-docx+lxml:
    OMML denklem lineerlestirme, izlenen silme [silindi: ...], gomulu gorsel etiketi/tasviri
    <space>/sources/figures/<slug>/gorselK.<uz>, duzgun tablo basligi; A yolu stdlib:
    OMML + izlenen silme + gorsel etiketi, ustbilgi/altbilgi/dipnot/yorum eklenmez).
    Modul yoksa eski davranis: ofis_donustur.docx_zengin ya da yerel zipfile/ET docx_metin.
    Paragraflar/tablolar sirayla; Heading stilleri '#' baslik olur.
  - Medya uzantilari (MEDYA_UZANTILARI: ses/video) baska hatta (medya_donustur) aittir;
    bu modul onlari atlar; intake_dogrula boyut > 0 ise (True, "") doner.
  - Gizlilik: yazmadan once gizlilik_tara.redakte (varsa); _meta.json:
    {"kind": "book"|"docx"|"text"|..., "redacted": N, "ext": ".txt", "sayfa": N}
    (docx: ayrica "engine": "mammoth+python-docx"|"python-docx+xml"|"stdlib", "gorseller": N).
  - Ofis uzantilari ofis_donustur.donustur_eser ile donusturulur; ayni slug kurali,
    resume kurali ve hata izolasyonu gecerlidir; ayrica outputs/logs/ofis_donustur.csv'ye
    satir yazilir ve index/tables/tables.jsonl + index/slides.jsonl kitap bazli guncellenir.
  - Resume: hedef md varsa ve kaynaktan yeni degilse atlanir (--redo ile zorlanir).
  - Bozuk dosya: hata loglanir (stdout + outputs/logs/metin_donustur.csv), diger
    dosyalar islenmeye devam eder; cikis kodu 0.

Sadece stdlib + kurulu yardimcilar (GPU/torch yok).

Kullanim:
  python metin_donustur.py <space> [--redo]
  (space verilmezse KOVAN_SPACE / kovan_paths.space_root())
"""
from __future__ import annotations

import argparse
import codecs
import csv
import hashlib
import json
import re
import shutil
import sys
import time
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

try:  # ofis_donustur ayni dizinde; izole kopyada (yalniz metin_donustur.py) yoksa None kalir
    import ofis_donustur
except Exception:  # pragma: no cover - izole kopya
    ofis_donustur = None

try:  # docx_donustur (8. tur): OMML denklem, izlenen silme, gomulu gorsel, tablo basligi
    import docx_donustur
except Exception:  # pragma: no cover - izole kopya
    docx_donustur = None

try:  # ms_office_com (9. tur C4): eski Office ikili (.doc) -> OOXML, Microsoft Office COM ile
    import ms_office_com
except Exception:  # pragma: no cover - izole kopya
    ms_office_com = None

# Genel metin ailesi: duz metin/kod/yapilandirma/islaretleme dosyalari (kind "text").
# .env* KASITLI OLARAK YOKTUR (gizli ad reddine girer).
GENEL_METIN_UZANTILARI = (
    # veri / yapilandirma
    ".json", ".jsonl", ".ndjson", ".jsonc", ".json5", ".yaml", ".yml", ".toml", ".ini", ".cfg",
    ".conf", ".properties", ".log", ".xml", ".xsd", ".xsl", ".xslt", ".plist", ".sql",
    ".graphql", ".gql", ".proto", ".diff", ".patch",
    # web / betik
    ".css", ".scss", ".less",
    ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".sh", ".bash", ".zsh",
    ".bat", ".cmd", ".ps1", ".pyw", ".awk", ".sed",
    # derlenen diller
    ".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx", ".java", ".kt", ".kts", ".scala",
    ".go", ".rs", ".cs", ".fs", ".fsx", ".vb", ".swift", ".m", ".mm", ".d", ".f", ".f90", ".f95",
    ".f03", ".for", ".vhd", ".vhdl", ".sv", ".asm", ".s", ".pas", ".zig", ".nim", ".ino", ".ld",
    # betik dilleri
    ".rb", ".php", ".r", ".jl", ".lua", ".pl", ".pm", ".dart", ".ex", ".exs", ".erl", ".hs",
    ".clj", ".el", ".vim",
    # derleme / altyapi
    ".mk", ".cmake", ".gradle", ".groovy", ".tf", ".tfvars", ".hcl", ".nix", ".csproj", ".sln",
    # belge / isaretleme / altyazi
    ".tex", ".sty", ".cls", ".bib", ".rst", ".adoc", ".asciidoc", ".org", ".textile", ".wiki",
    ".mdx", ".markdown", ".text", ".svg", ".rtf", ".vtt", ".srt",
)
# Uzantisiz bilinen metin adlari (kucuk harf; .env* yok).
UZANTISIZ_ADLAR = frozenset({
    "makefile", "dockerfile", "containerfile", "readme", "license", "licence", "copying",
    "notice", "authors", "changelog", "contributing", "gemfile", "rakefile", "procfile",
    "vagrantfile", "justfile", ".gitignore", ".gitattributes", ".dockerignore", ".editorconfig",
    ".npmrc", ".prettierrc", ".babelrc", ".eslintrc", ".flake8", ".pylintrc",
})

# Gorsel uzantilari: gorsel_donustur (model API'siyle ayrintili aciklama) varsa onun listesi.
try:
    import gorsel_donustur as _gd
    GORSEL_UZANTILARI = tuple(_gd.DESTEKLENEN)
except Exception:  # pragma: no cover - modul yoksa sabit liste (eski katalog davranisi)
    _gd = None
    GORSEL_UZANTILARI = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff", ".tif",
                         ".heic", ".avif")

DESTEKLENEN = ((".txt", ".md", ".docx", ".doc", ".xlsx", ".xlsm", ".xls", ".ods", ".pptx",
                ".ppt", ".csv", ".tsv", ".html", ".htm", ".epub", ".ipynb")
               + GENEL_METIN_UZANTILARI + GORSEL_UZANTILARI)
# .ppt ofis_donustur hattina devredilir (COM ile gecici .pptx); .doc bu modulde ele alinir.
OFIS_UZANTILARI = (".xlsx", ".xlsm", ".xls", ".ods", ".pptx", ".ppt", ".csv", ".tsv", ".html",
                   ".htm", ".epub", ".ipynb")
# Medya uzantilari (8. tur): medya_donustur hattina aittir; bu modul kataloglamaz/atlar.
# (.ts KASITLI YOK: TypeScript metin dosyasidir.)
MEDYA_UZANTILARI = (
    # ses
    ".mp3", ".wav", ".m4a", ".flac", ".ogg", ".oga", ".aac", ".opus", ".wma", ".aiff", ".aif",
    # video
    ".mp4", ".mkv", ".mov", ".avi", ".webm", ".wmv", ".mpg", ".mpeg", ".m4v", ".3gp", ".ogv",
    ".flv",
)
# Baska hatlarin uzantilari: .pdf -> marker_runner, .py -> kod_donustur, medya -> medya_donustur
# (bu modul kataloglamaz/atlar)
BASKA_HAT_UZANTILARI = (".pdf", ".py") + MEDYA_UZANTILARI
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MAKS_BLOK = 2400  # her metin blogu <= bu kadar karakter (ofis/gorsel hatlariyla ayni kural)
_TR_MAP = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
                         "â": "a", "î": "i", "û": "u"})
_OLE_IMZA = b"\xd0\xcf\x11\xe0"
_OLE_TAM_IMZA = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _ofis():
    """ofis_donustur modulunu dondur (yoksa None; txt/md/docx yolu modulsuz da calisir)."""
    global ofis_donustur
    if ofis_donustur is None:
        try:
            import ofis_donustur as _o
            ofis_donustur = _o
        except Exception:
            return None
    return ofis_donustur


def _docx_mod():
    """docx_donustur modulunu dondur (yoksa None; izole kopyada eski yol devrededir)."""
    global docx_donustur
    if docx_donustur is None:
        try:
            import docx_donustur as _d
            docx_donustur = _d
        except Exception:
            return None
    return docx_donustur


def _ms_office_mod():
    """ms_office_com modulunu dondur (yoksa None; izole kopyada .doc COM'suz ikili katalog)."""
    global ms_office_com
    if ms_office_com is None:
        try:
            import ms_office_com as _m
            ms_office_com = _m
        except Exception:
            return None
    return ms_office_com


def _metin_coz_yerel(data: bytes):
    """ofis_donustur.metin_coz yoksa esdeger kodlama cozucu -> (metin, kodlama).

    UTF-8 BOM -> UTF-16 BOM -> NUL reddi -> UTF-8 -> cp1254 -> charset-normalizer -> replace.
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
        enc = (best.encoding or "").lower().replace("_", "-")
        m = re.match(r"^cp(\d+)$", enc)
        tek_bayt = enc.startswith(("iso8859", "latin", "windows-", "mac-", "koi8", "ibm")) or (
            bool(m) and int(m.group(1)) not in (932, 936, 949, 950, 1361))
        if tek_bayt:
            return cp, "cp1254"
        try:
            cozum = str(best)
            if cozum:
                return cozum, enc or "bilinmiyor"
        except Exception:
            pass
        return cp, "cp1254"
    if best is not None:
        try:
            cozum = str(best)
            if cozum:
                return cozum, (best.encoding or "bilinmiyor").lower().replace("_", "-")
        except Exception:
            pass
    return data.decode("utf-8", errors="replace"), "utf-8-replace"


def _metin_coz(data: bytes):
    """ofis_donustur.metin_coz varsa onu, yoksa yerel esdegeri kullanir."""
    mod = _ofis()
    if mod is not None and hasattr(mod, "metin_coz"):
        return mod.metin_coz(data)
    return _metin_coz_yerel(data)


def _redakte_uygula(metin: str):
    """gizlilik_tara.redakte (varsa) -> (metin, bulgu_sayisi); ofis modulu olmadan da calisir."""
    mod = _ofis()
    if mod is not None and hasattr(mod, "redakte_uygula"):
        return mod.redakte_uygula(metin)
    try:
        import gizlilik_tara
        fn = getattr(gizlilik_tara, "redakte", None)
        if callable(fn):
            r = fn(metin)
            if isinstance(r, dict):
                yeni = r.get("metin")
                if not isinstance(yeni, str):
                    yeni = metin
                try:
                    return yeni, int(r.get("toplam") or 0)
                except (TypeError, ValueError):
                    return yeni, 0
    except Exception:
        pass
    return metin, 0


def _gizlilik_denetle_yerel(path: Path):
    """ofis_donustur yoksa gizlilik_tara.dosya_denetle red kararini oku."""
    try:
        import gizlilik_tara
        fn = getattr(gizlilik_tara, "dosya_denetle", None)
        if callable(fn):
            r = fn(Path(path))
            if isinstance(r, dict) and r.get("karar") == "red":
                return str(r.get("neden") or "gizlilik_tara red")
    except Exception:
        pass
    return None


def _zip_denetle_yerel(path: Path, beklenen: str):
    """ofis_donustur yoksa docx icin temel zip on kontrolu -> (kabul, neden)."""
    try:
        with open(path, "rb") as f:
            bas = f.read(8)
    except OSError as e:
        return False, f"okunamadi: {e}"
    if bas.startswith(_OLE_IMZA):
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
        if len(uyeler) > 20000:
            return False, f"zip bomb: cok fazla uye ({len(uyeler)} > 20000)"
        acik = sum(max(0, u.file_size) for u in uyeler)
        sikis = sum(max(0, u.compress_size) for u in uyeler)
        if acik > 200 * 1024 * 1024:
            return False, "zip bomb: acilmis boyut > 200 MB"
        if sikis > 0 and acik / sikis > 100:
            return False, f"zip bomb: sikistirma orani {acik / sikis:.0f}x > 100x"
        adlar = {u.filename for u in uyeler}
        if any(a.lower().endswith("vbaproject.bin") for a in adlar):
            return False, "makro (vbaProject.bin) iceriyor"
        if beklenen not in adlar:
            return False, f"beklenen ic dosya yok: {beklenen}"
        try:
            xml = z.read(beklenen)
            try:
                from defusedxml.ElementTree import fromstring as _fs
            except ImportError:
                _fs = ET.fromstring
            _fs(xml)
        except Exception as e:
            return False, f"bozuk XML ({beklenen}): {type(e).__name__}"
        return True, "ok"
    finally:
        z.close()


# --------------------------------------------------------------------------- #
# Genel metin ailesi + .rtf cozucu + ikili katalog
# --------------------------------------------------------------------------- #
_GIZLI_AD_DESENLERI = (
    re.compile(r"^\.env($|\.)", re.I),
    re.compile(r"^id_(rsa|dsa|ecdsa|ed25519)(\.pub)?$", re.I),
    re.compile(r"\.(pem|key|p12|pfx|kdbx)$", re.I),
    re.compile(r"^credentials.*\.json$", re.I),
    re.compile(r"^service_account.*\.json$", re.I),
)
_GORSEL_UZANTILARI = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff", ".tif",
                      ".ico", ".heic", ".avif")
_RTF_ATLA = frozenset({
    "fonttbl", "colortbl", "stylesheet", "info", "pict", "objdata", "header", "headerl",
    "headerr", "headerf", "footer", "footerl", "footerr", "footerf", "fldinst", "listtable",
    "listoverridetable", "revtbl", "rsidtbl", "generator", "xmlnstbl", "themedata",
    "colorschememapping", "datastore", "latentstyles", "pgdsctbl", "shppict", "nonshppict",
    "bkmkstart", "bkmkend", "filetbl", "pnseclvl",
})


def _genel_metin_mi(path) -> bool:
    """Genel metin uzantisi ya da bilinen uzantisiz ad (Makefile, .gitignore ...)."""
    p = Path(path)
    return p.suffix.lower() in GENEL_METIN_UZANTILARI or p.name.lower() in UZANTISIZ_ADLAR


def _gorsel():
    """gorsel_donustur modulunu dondur (yoksa None; o zaman goruntuler eski katalog davranisina duser)."""
    global _gd
    if _gd is None:
        try:
            import gorsel_donustur as _m
            _gd = _m
        except Exception:
            return None
    return _gd


def _gizli_ad_mi(path: Path) -> bool:
    """Gizli ad mi? Once gizlilik_tara.dosya_adi_reddi, yoksa kucuk yerel desen listesi."""
    mod = _ofis()
    if mod is not None:
        try:
            import gizlilik_tara
            fn = getattr(gizlilik_tara, "dosya_adi_reddi", None)
            if callable(fn):
                r = fn(Path(path))
                if isinstance(r, (tuple, list)) and len(r) >= 1 and r[0]:
                    return True
        except Exception:
            pass
    ad = Path(path).name
    return any(d.match(ad) for d in _GIZLI_AD_DESENLERI)


_RTF_VURGU_SIRA = (4, 1, 2)  # dis -> ic: <u>, ** (kalin), * (italik)
_RTF_VURGU_AC = {1: "**", 2: "*", 4: "<u>"}
_RTF_VURGU_KAPA = {1: "**", 2: "*", 4: "</u>"}
_RTF_UL_KELIMELERI = frozenset({
    "ul", "uld", "uldash", "uldashd", "uldashdd", "uldb", "ulth", "ulw", "ulwave",
})
_RTF_TABLO_SONRA = re.compile(r"\s*(?:\\[a-zA-Z]+-?\d* ?)*(?:\\intbl\b|\\trowd\b)")


class _RtfYazici:
    """RTF cikti akisi: (karakter, vurgu maskesi) listesi.

    Maske: 0 yok, 1 kalin, 2 italik, 4 alti cizili; -1 yapisal karakter (satir sonu, tablo
    blogu) — vurgu kapsami disindadir. Markorler render sirasinda (metin() cagrisinda) uretilir.
    """

    __slots__ = ("akis",)

    def __init__(self):
        self.akis = []

    def yaz(self, metin: str, stil: int) -> None:
        if metin:
            for ch in metin:
                self.akis.append((ch, stil))

    def kir(self, metin: str) -> None:
        for ch in metin:
            self.akis.append((ch, -1))

    def icerik_var(self) -> bool:
        return any(stil >= 0 and not ch.isspace() for ch, stil in self.akis)

    def metin(self) -> str:
        return _rtf_vurgu_uygula(self.akis)


def _rtf_vurgu_uygula(akis: list) -> str:
    """(karakter, maske) akisini markdown vurgu markorlu metne cevirir."""
    out, parca = [], []
    for ch, stil in akis:
        if stil < 0:
            if parca:
                out.append(_rtf_vurgu_dilim(parca, 0))
                parca = []
            out.append(ch)
        else:
            parca.append((ch, stil))
    if parca:
        out.append(_rtf_vurgu_dilim(parca, 0))
    return "".join(out)


def _rtf_vurgu_dilim(items: list, sira: int) -> str:
    """Bir dilimi dis->ic vurgu sirasiyla sarar (kalin+italik -> ***x***).

    Vurgulu araligin bastaki/sondaki bosluklari markorlerin DISINDA kalir; yalniz bosluktan
    olusan aralik markorsuz yazilir; ayni vurgulu ardisik parcalar tek aralikta birlesir.
    """
    if not items:
        return ""
    if sira >= len(_RTF_VURGU_SIRA):
        return "".join(ch for ch, _ in items)
    bit = _RTF_VURGU_SIRA[sira]
    out = []
    i, n = 0, len(items)
    while i < n:
        if items[i][1] & bit:
            j = i
            while j < n and (items[j][1] & bit):
                j += 1
            a, b = i, j
            while a < b and items[a][0].isspace():
                a += 1
            while b > a and items[b - 1][0].isspace():
                b -= 1
            if a > i:  # bastaki bosluk markor disinda
                out.append(_rtf_vurgu_dilim([(c, m & ~bit) for c, m in items[i:a]], sira + 1))
            if b > a:  # yalniz bosluk degilse markorle sar
                out.append(_RTF_VURGU_AC[bit]
                           + _rtf_vurgu_dilim(items[a:b], sira + 1) + _RTF_VURGU_KAPA[bit])
            if j > b:  # sondaki bosluk markor disinda
                out.append(_rtf_vurgu_dilim([(c, m & ~bit) for c, m in items[b:j]], sira + 1))
            i = j
        else:
            j = i
            while j < n and not (items[j][1] & bit):
                j += 1
            out.append(_rtf_vurgu_dilim(items[i:j], sira + 1))
            i = j
    return "".join(out)


def _rtf_metin(ham: str) -> str:
    """Kucuk stdlib RTF -> vurgu/tablo koruyan Markdown-vari metin cozucu; RTF degilse ham metni dondurur.

    - \\par/\\line/\\sect/\\page -> satir sonu, \\tab -> sekme (tablo hucresinde bosluk),
      \\'xx -> cp1254 (veya \\ansicpg), \\uN -> unicode (+ \\uc geri donus atlama).
    - Vurgu (grup kapsamli; { yigina ekler, } geri yukler): \\b/\\b0 -> **kalin**, \\i/\\i0 -> *italik*,
      \\ul/\\ulnone -> <u>...</u>, \\plain ve \\pard vurguyu sifirlar; kalin+italik ***metin*** olur.
      Markorler vurgulu araligin ilk/son bos-olmayan karakterine yapisir (bosluklar disarida);
      yalniz bosluktan olusan vurgu markorsuzdur; ayni vurgulu ardisik parcalar birlesir.
    - Tablo: \\trowd / \\intbl ... \\cell ... \\row -> markdown pipe tablo (ilk satir baslik + ayrac,
      eksik hucreler bos ile esitlenir, hucre icindeki '|' \\| olur, hucre ici \\par/\\line/\\tab
      bosluk sayilir). \\pard (tablo disi), tablo disi metin/\\par ya da belge sonu tabloyu bos
      satirla ayirip kapatir; ardindan normal paragraf akisi surer.
    - fonttbl/colortbl/stylesheet/info/pict/header*/footer*/fldinst/* hedefleri atlanir (skip
      sirasinda vurgu degisimleri yok sayilir); bilinmeyen kontrol kelimeleri yok sayilir.
    """
    s = (ham or "").lstrip("\ufeff").lstrip()
    if not s.startswith("{\\rtf"):
        return ham
    ana = _RtfYazici()
    hucre = _RtfYazici()
    yigin = []
    skip = False
    uc = 1
    atla = 0
    kodlama = "cp1254"
    stil = 0
    tablo_modu = False
    tablo_satir: list = []
    tablo_satirlari: list = []

    def tablo_flush() -> None:
        nonlocal tablo_satirlari
        if not tablo_satirlari:
            return
        ncol = max(len(r) for r in tablo_satirlari)
        if ncol <= 0:
            tablo_satirlari = []
            return
        satirlar = [r + [""] * (ncol - len(r)) for r in tablo_satirlari]

        def pipe(hucreler) -> str:
            return "| " + " | ".join(hucreler) + " |"

        blok = [pipe(satirlar[0]), "| " + " | ".join("---" for _ in range(ncol)) + " |"]
        blok.extend(pipe(r) for r in satirlar[1:])
        ana.kir("\n\n" + "\n".join(blok) + "\n\n")
        tablo_satirlari = []

    def hucre_temizle(yazici: _RtfYazici) -> str:
        metin = yazici.metin().replace("|", "\\|")
        return re.sub(r"\s+", " ", metin).strip()

    def hucre_kapat() -> None:
        nonlocal hucre
        tablo_satir.append(hucre_temizle(hucre))
        hucre = _RtfYazici()

    def yaz(metin: str) -> None:
        if not metin:
            return
        if tablo_modu:
            hucre.yaz(metin, stil)
        else:
            if tablo_satirlari:
                tablo_flush()
            ana.yaz(metin, stil)

    def satir_baslat() -> None:
        nonlocal tablo_modu, tablo_satir, hucre
        if tablo_modu:
            # onceki satir \row gelmeden yeni \trowd (bozuk RTF): acik hucre/satiri kapat
            if not hucre.icerik_var():
                hucre = _RtfYazici()
            elif hucre.akis:
                hucre_kapat()
            if tablo_satir:
                tablo_satirlari.append(list(tablo_satir))
            tablo_satir = []
            hucre = _RtfYazici()
        else:
            tablo_modu = True
            tablo_satir = []
            hucre = _RtfYazici()

    def satir_bitir() -> None:
        nonlocal tablo_modu, tablo_satir, hucre
        if not tablo_modu:
            tablo_modu = True
            tablo_satir = []
            hucre = _RtfYazici()
        if hucre.icerik_var():
            hucre_kapat()
        else:
            hucre = _RtfYazici()
        if tablo_satir:
            tablo_satirlari.append(list(tablo_satir))
        tablo_satir = []
        tablo_modu = False

    def hucre_ayir() -> None:
        nonlocal tablo_modu, tablo_satir, hucre
        if not tablo_modu:
            tablo_modu = True
            tablo_satir = []
            hucre = _RtfYazici()
        hucre_kapat()

    def tablo_ici() -> None:
        nonlocal tablo_modu, tablo_satir, hucre
        if not tablo_modu:
            tablo_modu = True
            tablo_satir = []
            hucre = _RtfYazici()

    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch == "{":
            yigin.append((skip, uc, stil))
            i += 1
            if i + 1 < n and s[i] == "\\" and s[i + 1] == "*":
                skip = True
                i += 2
            continue
        if ch == "}":
            if yigin:
                skip, uc, stil = yigin.pop()
            i += 1
            continue
        if ch == "\\":
            i += 1
            if i >= n:
                break
            c = s[i]
            if c.isalpha():
                j = i
                while j < n and s[j].isalpha():
                    j += 1
                kelime = s[i:j]
                k = j
                param = None
                if k < n and (s[k] == "-" or s[k].isdigit()):
                    k += 1
                    while k < n and s[k].isdigit():
                        k += 1
                    try:
                        param = int(s[j:k])
                    except ValueError:
                        param = None
                i = k
                if i < n and s[i] == " ":
                    i += 1
                if kelime in ("par", "line", "sect", "page"):
                    if not skip:
                        if tablo_modu:
                            yaz(" ")  # hucre ici paragraf/sekme sonu -> bosluk (\intbl satir sonu uretmez)
                        else:
                            if tablo_satirlari:
                                tablo_flush()
                            ana.kir("\n")
                elif kelime == "tab":
                    if not skip:
                        yaz(" " if tablo_modu else "\t")
                elif kelime == "uc":
                    uc = param if param is not None else 1
                elif kelime == "ansicpg" and param and not skip:
                    kodlama = f"cp{param}"
                elif kelime == "u" and param is not None:
                    if not skip:
                        try:
                            yaz(chr(param & 0xFFFF))
                        except ValueError:
                            pass
                    atla = uc
                elif kelime in _RTF_ATLA:
                    skip = True
                elif kelime == "bin" and param and param > 0:
                    i += param
                elif kelime == "trowd":
                    if not skip:
                        satir_baslat()
                elif kelime == "intbl":
                    if not skip:
                        tablo_ici()
                elif kelime == "cell":
                    if not skip:
                        hucre_ayir()
                elif kelime == "row":
                    if not skip:
                        satir_bitir()
                elif kelime == "pard":
                    if not skip:
                        stil = 0
                        if tablo_modu:
                            if hucre.icerik_var():
                                yaz(" ")  # hucre ici yeni paragraf -> bosluk
                        elif tablo_satirlari and not _RTF_TABLO_SONRA.match(s[i:i + 160]):
                            tablo_flush()
                elif kelime == "plain":
                    if not skip:
                        stil = 0
                elif kelime == "b":
                    if not skip:
                        stil = (stil | 1) if (param is None or param != 0) else (stil & ~1)
                elif kelime == "i":
                    if not skip:
                        stil = (stil | 2) if (param is None or param != 0) else (stil & ~2)
                elif kelime in _RTF_UL_KELIMELERI:
                    if not skip:
                        if kelime == "ul" and param == 0:
                            stil &= ~4
                        else:
                            stil |= 4
                elif kelime == "ulnone":
                    if not skip:
                        stil &= ~4
                continue
            if c == "'":
                hx = s[i + 1:i + 3]
                i += 3
                if not skip and len(hx) == 2:
                    try:
                        b = int(hx, 16)
                        try:
                            yaz(bytes([b]).decode(kodlama, errors="replace"))
                        except LookupError:
                            yaz(bytes([b]).decode("cp1254", errors="replace"))
                    except ValueError:
                        pass
                continue
            if c == "*":
                skip = True
                i += 1
                continue
            if c in "\\{}":
                if not skip:
                    yaz(c)
                i += 1
                continue
            if c == "~":
                if not skip:
                    yaz(" ")
                i += 1
                continue
            if c in "_-":
                i += 1
                continue
            i += 1
            continue
        i += 1
        if ch in "\r\n":
            continue
        if atla > 0:
            atla -= 1
            continue
        if not skip:
            yaz(ch)
    if tablo_modu:
        if hucre.icerik_var():
            hucre_kapat()
        if tablo_satir:
            tablo_satirlari.append(list(tablo_satir))
        tablo_satir = []
        tablo_modu = False
    tablo_flush()
    metin = ana.metin()
    metin = re.sub(r"[ \t]+\n", "\n", metin)
    metin = re.sub(r"\n{3,}", "\n\n", metin)
    return metin.strip()


def _genel_metin_oku(src: Path, ext: str) -> str:
    """Genel metin ailesi icin metin oku; .rtf ise duz metne cevir (bos kalirsa ValueError)."""
    metin = oku_metin(src)
    if ext == ".rtf":
        metin = _rtf_metin(metin)
        if not metin.strip():
            raise ValueError("rtf: metin icerigi yok")
    return metin


def _katalog_govdesi(src: Path, boyut: int, sha256: str, ek_notlar=()) -> str:
    """Ikili/taninmayan dosya katalog sayfasi govdesi (icerik degil kimlik + notlar)."""
    ext = src.suffix.lower()
    satirlar = [f"# {src.name}", "- tür: ikili dosya (içerik çıkarılamadı)",
                f"- uzantı: {ext or '(yok)'}", f"- boyut: {boyut} bayt", f"- sha256: {sha256}"]
    try:
        with open(src, "rb") as f:
            bas = f.read(16)
    except OSError:
        bas = b""
    if ext in _GORSEL_UZANTILARI:
        try:
            from PIL import Image
            with Image.open(src) as im:
                satirlar.append(f"- görsel: {im.format or '?'} {im.width}×{im.height}")
        except Exception:
            satirlar.append("- görsel: (PIL yok veya görsel çözülemedi)")
    if ext in (".doc", ".ppt"):
        if bas.startswith(_OLE_IMZA):
            satirlar.append("- not: eski Office ikili biçimi (OLE) — metin çıkarılamadı; "
                            ".docx/.pptx olarak kaydedin")
        else:
            satirlar.append("- not: eski Office uzantısı — içerik ikili değilse dönüştürüp yeniden yükleyin")
    if ext == ".zip":
        satirlar.append("- not: zip arşivi — bu katalogda açılmaz (repo/arşiv olarak intake edin)")
    for notu in (ek_notlar or ()):
        if notu:
            satirlar.append(str(notu))
    return "\n".join(satirlar)


def _katalog_uret(src: Path, slug: str, ek_meta=None, ek_notlar=()):
    """Ikili/taninmayan dosya icin katalog md + meta uret -> (icerik, meta).

    ek_meta: meta'ya eklenecek ek alanlar (orn. .doc/.ppt COM geri donusu: kaynak_bicim,
    ceviri, ceviri_hata); ek_notlar: katalog govdesine eklenecek '- not: ...' satirlari.
    """
    h = hashlib.sha256()
    boyut = 0
    with open(src, "rb") as f:
        while True:
            parca = f.read(1024 * 1024)
            if not parca:
                break
            boyut += len(parca)
            h.update(parca)
    govde = _katalog_govdesi(src, boyut, h.hexdigest(), ek_notlar=ek_notlar)
    icerik = md_kur(slug, [govde])
    icerik, redakte = _redakte_uygula(icerik)
    meta = {"kind": "binary", "ext": src.suffix.lower(), "redacted": int(redakte)}
    for k, v in (ek_meta or {}).items():
        meta.setdefault(k, v)
    return icerik, meta


# --------------------------------------------------------------------------- #
# Donusturme yardimcilari
# --------------------------------------------------------------------------- #
def slugify(name: str) -> str:
    """Dosya adi/kokunden ASCII slug: kucuk harf, alnum-disi -> '-', bos ise 'belge'."""
    s = (name or "").strip().lower().translate(_TR_MAP)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "belge"


def oku_metin(path: Path) -> str:
    """Metin dosyasini oku: UTF-8 BOM -> UTF-16 BOM -> UTF-8 -> cp1254/charset-normalizer.

    NUL iceren ikili icerik ve bos/yalniz bosluk icerik ValueError yukseltir.
    """
    metin, _kodlama = _metin_coz(Path(path).read_bytes())
    if not metin.strip():
        raise ValueError("bos/yalniz bosluk metin")
    return metin


def intake_dogrula(path: Path) -> tuple:
    """Tur imzasi / bozukluk on kontrolu (txt, md, docx, genel metin, ofis, ikili).

    Doner: (kabul: bool, neden: str).
      - txt/md/genel metin (GENEL_METIN_UZANTILARI + UZANTISIZ_ADLAR): kodlama cozumu +
        NUL/ikili reddi + bos/bosluk reddi (kabulde "ok").
      - docx: zip/OLE/makro/zip-bomb + word/document.xml + XML gecerliligi ("ok").
      - ofis uzantilari (.xlsx .xls .ods .pptx .csv ...): ofis_donustur.intake_dogrula;
        modul yoksa (False, "ofis_donustur modülü yok").
      - medya uzantilari (MEDYA_UZANTILARI: ses/video): boyut > 0 ise (True, "") — medya_donustur
        hattina aittir; bu modul isle'de atlar.
      - bilinmeyen/ikili uzantilar ve .zip: boyut > 0 ise (True, "") — isle katalog uretir.
    """
    path = Path(path)
    ext = path.suffix.lower()
    mod = _ofis()
    if ext in OFIS_UZANTILARI:
        if mod is None:
            return False, "ofis_donustur modülü yok"
        return mod.intake_dogrula(path)
    try:
        if not path.is_file():
            return False, "dosya yok"
        boyut = path.stat().st_size
    except OSError as e:
        return False, f"okunamadi: {e}"
    if boyut == 0:
        return False, "bos dosya (0 byte)"
    if ext == ".pdf":
        return False, "pdf ayri hatta islenir (marker_runner)"
    if ext == ".py":
        return False, "py ayri hatta islenir (kod_donustur)"
    if ext in MEDYA_UZANTILARI:
        # ses/video: medya_donustur hatti isler; on kontrol icin boyut > 0 yeterli
        return True, ""
    if ext == ".docx":
        if mod is not None and hasattr(mod, "zip_denetle"):
            kabul, neden = mod.zip_denetle(path, "word/document.xml")
        else:
            kabul, neden = _zip_denetle_yerel(path, "word/document.xml")
        if not kabul:
            return False, neden
        gizli = (mod._gizlilik_denetle(path)
                 if (mod is not None and hasattr(mod, "_gizlilik_denetle"))
                 else _gizlilik_denetle_yerel(path))
        if gizli:
            return False, gizli
        return True, "ok"
    if ext == ".doc":
        # eski Word (OLE): tam OLE imzasi (D0CF11E0A1B11AE1) -> kabul ("ok"); degilse eski
        # davranis (boyut > 0 yeterli; isle COM dener, olmazsa ikili katalog yazar).
        # (.ppt OFIS_UZANTILARI'nda oldugu icin yukarida ofis_donustur.intake_dogrula'ya gider.)
        try:
            with open(path, "rb") as f:
                bas = f.read(8)
        except OSError as e:
            return False, f"okunamadi: {e}"
        if bas == _OLE_TAM_IMZA:
            return True, "ok"
        return True, ""
    if ext in GORSEL_UZANTILARI:
        # gorsel: bozuk gorsel/API hatasi donusumde "Aciklama alinamadi" sayfasiyla yakalanir
        return True, ""
    if ext in (".txt", ".md") or _genel_metin_mi(path):
        try:
            metin, _kodlama = _metin_coz(path.read_bytes())
        except ValueError as e:
            return False, str(e)
        if not metin.strip():
            return False, "bos/yalniz bosluk icerik"
        if ext == ".rtf":
            try:
                if not _rtf_metin(metin).strip():
                    return False, "bos/yalniz bosluk icerik (rtf)"
            except Exception:
                pass
        return True, "ok"
    # bilinmeyen/ikili uzantilar (.bin .doc .ppt .zip ...): boyut > 0 yeterli;
    # isle bunlari ikili katalog sayfasina cevirir (hicbir dosya sessizce dusmez).
    return True, ""


def _paragraf_parcalari(par: str, en_fazla: int) -> list:
    """Tek paragrafi <= en_fazla parcalara bol: satir -> cumle -> kelime -> karakter."""
    par = par.strip()
    if not par:
        return []
    if len(par) <= en_fazla:
        return [par]
    out = []
    for satir in par.split("\n"):
        satir = satir.strip()
        if not satir:
            continue
        if len(satir) <= en_fazla:
            out.append(satir)
            continue
        for cumle in re.split(r"(?<=[.!?;:])\s+", satir):
            cumle = cumle.strip()
            if not cumle:
                continue
            if len(cumle) <= en_fazla:
                out.append(cumle)
                continue
            # uzun cumle: kelime siniri -> gerekirse karakter siniri
            buf = ""
            for kel in cumle.split():
                if len(kel) > en_fazla:
                    if buf:
                        out.append(buf)
                        buf = ""
                    for i in range(0, len(kel), en_fazla):
                        out.append(kel[i:i + en_fazla])
                    continue
                aday = f"{buf} {kel}" if buf else kel
                if len(aday) <= en_fazla:
                    buf = aday
                else:
                    if buf:
                        out.append(buf)
                    buf = kel
            if buf:
                out.append(buf)
    return out


def bloklara_bol(metin: str, en_fazla: int = MAKS_BLOK) -> list:
    """Metni <= en_fazla kar bloklara bol (paragraf -> satir -> cumle -> kelime -> karakter).

    Parcalar '\\n\\n' ile paketlenir; bos/yalniz bosluk metin [""] doner (bos sayfa korunur).
    Kisa metin (<= en_fazla) tek blok olarak (strip edilmis) aynen kalir.
    """
    metin = "" if metin is None else str(metin)
    metin = metin.replace("\r\n", "\n").replace("\r", "\n")
    if not metin.strip():
        return [""]
    if len(metin.strip()) <= en_fazla:
        return [metin.strip()]
    parcalar = []
    for par in re.split(r"\n\s*\n", metin):
        parcalar.extend(_paragraf_parcalari(par, en_fazla))
    bloklar, buf = [], ""
    for p in parcalar:
        if not p:
            continue
        if not buf:
            buf = p
        elif len(buf) + 2 + len(p) <= en_fazla:
            buf = buf + "\n\n" + p
        else:
            bloklar.append(buf)
            buf = p
    if buf:
        bloklar.append(buf)
    return bloklar or [""]


def sayfala(text: str) -> list:
    """Form-feed (\\f) ile sayfalara bol; her sayfayi <=2400 kar bloklara ayir.

    Sondaki bos sayfa atilir, aradaki bos sayfa [""] olarak korunur; form-feed yoksa tek
    sayfa. Uzun sayfa paragraf -> satir -> cumle -> kelime -> karakter sinirindan bolunur;
    donen liste md_kur'un '<!-- s.N -->' blok sirasidir (sayfa no = blok sirasi).
    """
    text = ("" if text is None else str(text)).replace("\r\n", "\n").replace("\r", "\n")
    if "\f" in text:
        pages = text.split("\f")
        while len(pages) > 1 and not pages[-1].strip():
            pages.pop()
    else:
        pages = [text]
    out = []
    for pg in pages:
        out.extend(bloklara_bol(pg))
    return out or [""]


def md_kur(slug: str, sayfalar: list) -> str:
    """marker_runner.native_extract ile ayni bicim: '# slug' + tekil artan '<!-- s.N -->' bloklari.

    >2400 kar sayfalar ayni kuralla (bloklara_bol) parcalanir; her parca ayri blok olur.
    """
    parts = [f"# {slug}\n"]
    i = 0
    for pg in sayfalar:
        for blok in bloklara_bol(pg):
            i += 1
            parts.append(f"\n\n<!-- s.{i} -->\n{blok}")
    return "\n".join(parts).rstrip() + "\n"


def _q(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


def _p_text(p) -> str:
    """w:p icindeki metin: w:t + w:tab -> \\t, w:br/w:cr -> \\n."""
    out = []
    for el in p.iter():
        t = el.tag
        if t == _q("t"):
            out.append(el.text or "")
        elif t == _q("tab"):
            out.append("\t")
        elif t in (_q("br"), _q("cr")):
            out.append("\n")
    return "".join(out)


def _baslik_seviyesi(p) -> int:
    """w:pPr/w:pStyle 'Heading1'/'Title' ... -> 1..6 (yoksa 0)."""
    ppr = p.find(_q("pPr"))
    if ppr is None:
        return 0
    ps = ppr.find(_q("pStyle"))
    if ps is None:
        return 0
    val = (ps.get(_q("val")) or "").strip()
    low = val.lower()
    if low == "title":
        return 1
    m = re.match(r"^(?:heading|baslik|başlık)\s*(\d+)", low)
    if m:
        return max(1, min(6, int(m.group(1))))
    return 0


def _blok_topla(el, out: list) -> None:
    """Govde cocuklarini sirayla topla: ('p', el) / ('tbl', el); sdt sarmalini ac."""
    for ch in el:
        tag = ch.tag
        if tag == _q("p"):
            out.append(("p", ch))
        elif tag == _q("tbl"):
            out.append(("tbl", ch))
        elif tag in (_q("sdt"), _q("sdtContent")):
            _blok_topla(ch, out)


def _hucre_metni(tc) -> str:
    parcalar = []
    for p in tc.findall(_q("p")):
        t = _p_text(p).strip()
        if t:
            parcalar.append(t)
    return " ".join(parcalar)


def _tablo_metni(tbl) -> str:
    satirlar = []
    for tr in tbl.findall(_q("tr")):
        cells = [_hucre_metni(tc) for tc in tr.findall(_q("tc"))]
        if any(cells):
            satirlar.append(" | ".join(cells))
    return "\n".join(satirlar)


def docx_metin(path: Path) -> str:
    """docx -> duz metin (paragraflar, basliklar, tablo satirlari, OMML/silindi/gorsel etiketi).

    docx_donustur modulu varsa onun stdlib yolu (ayni XML okuyucular: m:oMath, w:del,
    gomulu gorsel etiketi); yoksa asagidaki yerel zipfile+ElementTree davranisi.
    """
    mod = _docx_mod()
    if mod is not None and hasattr(mod, "stdlib_govde"):
        return mod.stdlib_govde(path)
    return _docx_metin_yerel(path)


def _docx_metin_yerel(path: Path) -> str:
    """word/document.xml -> duz metin (paragraflar, basliklar, tablo satirlari; eski davranis)."""
    try:
        with zipfile.ZipFile(path) as z:
            if "word/document.xml" not in z.namelist():
                raise ValueError("word/document.xml yok")
            xml = z.read("word/document.xml")
    except zipfile.BadZipFile as e:
        raise ValueError(f"gecersiz docx (zip): {e}") from e
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as e:
        raise ValueError(f"gecersiz document.xml: {e}") from e
    body = root.find(_q("body"))
    if body is None:
        body = root
    bloklar = []
    _blok_topla(body, bloklar)
    out = []
    for kind, el in bloklar:
        if kind == "p":
            txt = _p_text(el).strip()
            if not txt:
                continue
            lvl = _baslik_seviyesi(el)
            out.append(("#" * lvl + " " + txt) if lvl else txt)
        else:
            t = _tablo_metni(el)
            if t:
                out.append(t)
    return "\n\n".join(out)


# --------------------------------------------------------------------------- #
# Isleyici
# --------------------------------------------------------------------------- #
def _slug_ata(src: Path, kullanilan: set, pdf_sluglari: set) -> str:
    base = slugify(src.stem)
    aday, i = base, 2
    while aday in kullanilan or aday in pdf_sluglari:
        aday = f"{base}-{i}"
        i += 1
    kullanilan.add(aday)
    return aday


def _katalog_yaz(md: Path, src: Path, slug: str, ek_meta=None, ek_notlar=()) -> dict:
    """Ikili katalog md + _meta.json yaz (cleaned/<slug>/); meta'yi dondurur."""
    icerik, meta = _katalog_uret(src, slug, ek_meta=ek_meta, ek_notlar=ek_notlar)
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_text(icerik, encoding="utf-8", newline="\n")
    (md.parent / "_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return meta


def _docx_belgesi(docx_yolu: Path, space, slug: str):
    """docx -> (metin, engine, gorsel_sayisi). docx_donustur varsa zengin yol (B/A), yoksa eski yol."""
    dd = _docx_mod()
    if dd is not None and hasattr(dd, "donustur"):
        # 8. tur: OMML denklem, izlenen silme, gomulu gorsel (figures/ + tasvir),
        # duzgun tablo basligi; B yolu mammoth+python-docx, A yolu stdlib
        sonuc = dd.donustur(docx_yolu, space=space, slug=slug)
        return sonuc["govde"], (sonuc.get("engine") or "stdlib"), len(sonuc.get("gorseller") or [])
    mod = _ofis()
    if mod is not None and mod.zengin_var():
        return mod.docx_zengin(docx_yolu), "mammoth+python-docx", 0
    return docx_metin(docx_yolu), "stdlib", 0


def isle(space: Path, redo: bool = False, sessiz: bool = False) -> dict:
    """sources/raw/*.txt|.md|.docx -> cleaned/<slug>/<slug>.md. Sayim sozlugu dondurur."""
    raw = space / "sources" / "raw"
    clean = space / "cleaned"
    logs = space / "outputs" / "logs"
    n = {"islenen": 0, "atlanan": 0, "hatali": 0}

    def say(msg: str) -> None:
        if not sessiz:
            print(msg, flush=True)

    if not raw.is_dir():
        say("metin_donustur: sources/raw yok, yapilacak is yok")
        return n
    try:
        tum_dosyalar = sorted((p for p in raw.iterdir() if p.is_file()), key=lambda p: p.name.lower())
    except OSError as e:
        say(f"metin_donustur: sources/raw okunamadi: {e}")
        return n
    # PDF'ler marker_runner'a, .py kod_donustur'a ait (atlanir); gizli adlar (.env*, *.pem ...)
    # islenmez; kalan her dosya: desteklenen metin/ofis, genel metin ya da ikili katalog adayi.
    kaynaklar, gizli_dosyalar = [], []
    for p in tum_dosyalar:
        if p.suffix.lower() in BASKA_HAT_UZANTILARI:
            continue
        if _gizli_ad_mi(p):
            gizli_dosyalar.append(p)
        else:
            kaynaklar.append(p)
    if not kaynaklar and not gizli_dosyalar:
        say("metin_donustur: donusturulecek kaynak yok (no-op)")
        return n

    # PDF'lerin cleaned/<kok> klasorleri marker_runner'a ait; onlarin slug'ini ezme
    pdf_sluglari = set()
    try:
        for p in raw.iterdir():
            if p.is_file() and p.suffix.lower() == ".pdf":
                pdf_sluglari.add(p.stem)
                pdf_sluglari.add(slugify(p.stem))
    except OSError:
        pass

    csv_path = logs / "metin_donustur.csv"
    csv_ok = True
    try:
        logs.mkdir(parents=True, exist_ok=True)
        yeni = not csv_path.exists()
        csv_f = open(csv_path, "a", newline="", encoding="utf-8")
        csv_w = csv.writer(csv_f)
        if yeni:
            csv_w.writerow(["file", "slug", "status", "note", "at"])
    except OSError:
        csv_f, csv_w, csv_ok = None, None, False

    def kaydet(src_name: str, slug: str, status: str, note: str = "") -> None:
        if not csv_ok or csv_w is None:
            return
        try:
            csv_w.writerow([src_name, slug, status, note, time.strftime("%Y-%m-%d %H:%M:%S")])
            csv_f.flush()
        except OSError:
            pass

    kullanilan: set = set()
    for g in gizli_dosyalar:
        n["atlanan"] += 1
        kaydet(g.name, "", "atlandi", "gizli ad (islenmedi)")
        say(f"[gizli] ATLA: {g.name} (gizli ad, islenmedi)")
    say(f"metin_donustur: {len(kaynaklar)} kaynak"
        + (f" (+{len(gizli_dosyalar)} gizli ad atlandi)" if gizli_dosyalar else ""))
    try:
        for idx, src in enumerate(kaynaklar, 1):
            slug = _slug_ata(src, kullanilan, pdf_sluglari)
            md = clean / slug / f"{slug}.md"
            ext = src.suffix.lower()
            try:
                if (not redo and md.is_file() and md.stat().st_size > 0
                        and md.stat().st_mtime >= src.stat().st_mtime):
                    n["atlanan"] += 1
                    kaydet(src.name, slug, "atlandi")
                    say(f"[{idx}/{len(kaynaklar)}] ATLA (guncel): {src.name}")
                    continue
                mod = _ofis()
                if ext in OFIS_UZANTILARI:
                    # ofis uzantilari: donustur_eser + md/_meta.json + tables/slides indeksi
                    if mod is None:
                        raise ValueError("ofis_donustur modülü yok")
                    res = mod.eser_yaz(space, src, slug)
                    n["islenen"] += 1
                    mod.log_kaydet(space, src.name, slug, res["kind"], "ok",
                                   f"{res['sayfa']} sayfa")
                    kaydet(src.name, slug, "ok", f"{res['kind']}, {res['sayfa']} sayfa")
                    say(f"[{idx}/{len(kaynaklar)}] OK: {src.name} -> cleaned/{slug}/{slug}.md "
                        f"({res['kind']}, {res['sayfa']} sayfa)")
                    continue
                docx_engine = ""
                docx_gorseller = 0
                if ext == ".docx":
                    metin, docx_engine, docx_gorseller = _docx_belgesi(src, space, slug)
                    kind = "docx"
                elif ext == ".doc":
                    # eski Word (OLE): ms-office-com acikken gecici .docx'e cevrilir ve docx hattiyla
                    # ayni yola girer (kind "docx", ext ".doc", kaynak_bicim/ceviri); COM yok ya da
                    # ceviri/isleme hatasi -> eski davranis: ikili katalog (kind "binary", dosya kaybolmaz).
                    mso = _ms_office_mod()
                    kaynak_docx, td_doc, doc_hata = None, None, None
                    if mso is not None and mso.komut_acik():
                        try:
                            kaynak_docx, td_doc = mso.cevir_gecici(src, ".docx", "word")
                        except Exception as e:
                            doc_hata = f"{type(e).__name__}: {e}"
                    try:
                        metin = None
                        if kaynak_docx is not None:
                            metin, docx_engine, docx_gorseller = _docx_belgesi(kaynak_docx, space, slug)
                            kind = "docx"
                    except Exception as e:
                        metin = None
                        doc_hata = f"{type(e).__name__}: {e}"
                    finally:
                        if td_doc is not None:
                            shutil.rmtree(td_doc, ignore_errors=True)
                    if metin is None:
                        ek = {"kaynak_bicim": ".doc", "ceviri": "yok"}
                        notlar = []
                        if doc_hata:
                            ek["ceviri_hata"] = doc_hata[:300]
                            notlar.append(f"- not: ms-office-com ile çevrilemedi ({doc_hata[:160]}); "
                                          "ikili katalog")
                        else:
                            notlar.append("- not: ms-office-com kapalı veya Office yok; ikili katalog")
                        _katalog_yaz(md, src, slug, ek_meta=ek, ek_notlar=notlar)
                        n["islenen"] += 1
                        kaydet(src.name, slug, "ok", "ikili katalog")
                        say(f"[{idx}/{len(kaynaklar)}] OK: {src.name} -> cleaned/{slug}/{slug}.md "
                            f"(binary katalog)")
                        continue
                elif ext in (".txt", ".md"):
                    metin = oku_metin(src)
                    kind = "book"
                elif ext in GORSEL_UZANTILARI and _gorsel() is not None:
                    # gorsel: model API'siyle ayrintili aciklama (gorsel_donustur.md_kur redaksiyonu
                    # kendi icinde yapar; burada tekrar _redakte_uygula cagrilmaz)
                    gd = _gorsel()
                    sonuc = gd.aciklama_uret(src)
                    if not isinstance(sonuc, dict):
                        sonuc = {"metin": "", "hata": "gorsel_donustur: beklenmeyen sonuc",
                                 "meta": {"ext": ext}}
                    hata = sonuc.get("hata")
                    gmeta = dict(sonuc.get("meta") or {"ext": ext})
                    if hata:
                        md_metni, meta2 = gd.md_kur(slug, src.name, "", gmeta)
                        md_metni += ("\n<!-- s.2 -->\n## Açıklama alınamadı\n\n"
                                     + str(hata).rstrip() + "\n")
                        meta2["aciklama"] = "hata"
                    else:
                        md_metni, meta2 = gd.md_kur(slug, src.name, sonuc.get("metin") or "", gmeta)
                        meta2["aciklama"] = "ok"
                    md.parent.mkdir(parents=True, exist_ok=True)
                    md.write_text(md_metni, encoding="utf-8", newline="\n")
                    (md.parent / "_meta.json").write_text(
                        json.dumps(meta2, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8", newline="\n")
                    if hata:
                        n["hatali"] += 1
                        kaydet(src.name, slug, "hata", str(hata)[:150])
                        say(f"[{idx}/{len(kaynaklar)}] HATA {src.name}: {hata}")
                    else:
                        n["islenen"] += 1
                        kaydet(src.name, slug, "ok", f"{meta2.get('sayfa', 1)} sayfa")
                        say(f"[{idx}/{len(kaynaklar)}] OK: {src.name} -> cleaned/{slug}/{slug}.md "
                            f"(görsel, {meta2.get('sayfa', 1)} sayfa)")
                    continue
                elif _genel_metin_mi(src):
                    metin = _genel_metin_oku(src, ext)
                    kind = "text"
                else:
                    # taninmayan/ikili dosya: icerik cikarilmaz, ikili katalog sayfasi yazilir
                    icerik, meta = _katalog_uret(src, slug)
                    md.parent.mkdir(parents=True, exist_ok=True)
                    md.write_text(icerik, encoding="utf-8", newline="\n")
                    (md.parent / "_meta.json").write_text(
                        json.dumps(meta, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8", newline="\n")
                    n["islenen"] += 1
                    kaydet(src.name, slug, "ok", "ikili katalog")
                    say(f"[{idx}/{len(kaynaklar)}] OK: {src.name} -> cleaned/{slug}/{slug}.md "
                        f"(binary katalog)")
                    continue
                sayfalar = sayfala(metin)
                icerik = md_kur(slug, sayfalar)
                icerik, redakte = _redakte_uygula(icerik)
                md.parent.mkdir(parents=True, exist_ok=True)
                md.write_text(icerik, encoding="utf-8", newline="\n")
                if kind == "text":
                    meta = {"kind": "text", "ext": (ext or src.name), "redacted": int(redakte),
                            "sayfa": len(sayfalar)}
                elif kind == "docx":
                    meta = {"kind": "docx", "redacted": int(redakte), "ext": ext,
                            "engine": docx_engine, "gorseller": int(docx_gorseller),
                            "sayfa": len(sayfalar)}
                    if ext == ".doc":
                        meta["kaynak_bicim"] = ".doc"
                        meta["ceviri"] = "ms-office-com"
                else:
                    meta = {"kind": kind, "redacted": int(redakte), "ext": ext,
                            "sayfa": len(sayfalar)}
                (md.parent / "_meta.json").write_text(
                    json.dumps(meta, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8", newline="\n")
                n["islenen"] += 1
                kaydet(src.name, slug, "ok", f"{len(sayfalar)} sayfa")
                say(f"[{idx}/{len(kaynaklar)}] OK: {src.name} -> cleaned/{slug}/{slug}.md "
                    f"({len(sayfalar)} sayfa)")
            except Exception as e:  # bozuk dosya kosuyu oldurmez
                n["hatali"] += 1
                if ext in OFIS_UZANTILARI:
                    try:
                        mod = _ofis()
                        if mod is not None:
                            mod.log_kaydet(space, src.name, slug, mod.kind_algila(src), "hata",
                                           f"{type(e).__name__}: {e}")
                    except Exception:
                        pass
                kaydet(src.name, slug, "hata", f"{type(e).__name__}: {e}")
                say(f"[{idx}/{len(kaynaklar)}] HATA {src.name}: {type(e).__name__}: {e}")
                if ext in (".doc", ".ppt"):
                    # eski Office (COM yok/basarisiz ya da intake reddi): dosya kaybolmasin ->
                    # ikili katalog yazilir (hatali sayilir; CSV'de hata satiri kalir).
                    try:
                        hata_kisa = f"{type(e).__name__}: {e}"
                        _katalog_yaz(md, src, slug,
                                     ek_meta={"kaynak_bicim": ext, "ceviri": "yok",
                                              "ceviri_hata": hata_kisa[:300]},
                                     ek_notlar=[f"- not: ms-office-com ile çevrilemedi "
                                                f"({hata_kisa[:160]}); ikili katalog"])
                        say(f"[{idx}/{len(kaynaklar)}] katalog yazildi (COM yok/başarısız): {src.name} "
                            f"-> cleaned/{slug}/{slug}.md (binary)")
                    except Exception:
                        pass
    finally:
        if csv_f is not None:
            try:
                csv_f.close()
            except OSError:
                pass

    say(f"METIN DONUSTUR: islenen={n['islenen']} atlanan={n['atlanan']} hatali={n['hatali']}")
    return n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="KOVAN metin/md/docx/ofis/genel metin/ikili katalog -> Markdown donusturucu")
    ap.add_argument("space", nargs="?", default="",
                    help="petek kok klasoru (bos: KOVAN_SPACE / kovan_paths.space_root())")
    ap.add_argument("--redo", action="store_true",
                    help="hedef md guncel olsa bile yeniden uret")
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

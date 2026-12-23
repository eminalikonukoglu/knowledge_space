"""KOVAN — metin / markdown / docx / ofis / genel metin / ikili katalog -> Markdown.

sources/raw/* (ust duzey; rejected/ alt klasorleri taranmaz; .pdf haric) -> cleaned/<slug>/<slug>.md
  - .txt .md .docx: bu modulde (asagidaki kurallar); kind "book" / "docx"
  - .xlsx .xlsm .xls .ods .pptx .csv .tsv .html .htm .epub .ipynb: ofis_donustur modulu
    (donustur_eser + ayni slug + _meta.json + index/tables + index/slides; .xls/.ods calamine)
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
    ikili icerik ve bos/yalniz bosluk reddedilir (ValueError). Form-feed (\\f) ile
    sayfa bolunuyorsa her sayfaya <!-- s.N -->, degilse tek <!-- s.1 -->.
  - docx: mammoth/python-docx varsa zenginlestirilmis metin (ofis_donustur.docx_zengin:
    dipnot, ustbilgi/altbilgi, yorumlar); yoksa zipfile + xml.etree (word/document.xml)
    eski davranisi birebir korunur. Paragraflar ve tablo satirlari ("hücre | hücre")
    sirayla; Heading stilleri '#' baslik olur; tek <!-- s.1 -->.
  - Gizlilik: yazmadan once gizlilik_tara.redakte (varsa); _meta.json:
    {"kind": "book"|"docx"|..., "redacted": N, "ext": ".txt"}.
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

# Genel metin ailesi: duz metin/kod/yapilandirma/islaretleme dosyalari (kind "text").
# .env* KASITLI OLARAK YOKTUR (gizli ad reddine girer).
GENEL_METIN_UZANTILARI = (
    # veri / yapilandirma
    ".json", ".jsonl", ".ndjson", ".jsonc", ".json5", ".yaml", ".yml", ".toml", ".ini", ".cfg",
    ".conf", ".properties", ".log", ".xml", ".xsd", ".xsl", ".xslt", ".sql", ".graphql", ".gql",
    ".proto", ".diff", ".patch",
    # web / betik
    ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".sh", ".bash", ".zsh",
    ".bat", ".cmd", ".ps1", ".awk", ".sed",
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
    ".tex", ".sty", ".bib", ".rst", ".adoc", ".org", ".textile", ".wiki", ".mdx", ".svg", ".rtf",
    ".vtt", ".srt",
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

DESTEKLENEN = ((".txt", ".md", ".docx", ".xlsx", ".xlsm", ".xls", ".ods", ".pptx", ".csv",
                ".tsv", ".html", ".htm", ".epub", ".ipynb") + GENEL_METIN_UZANTILARI
               + GORSEL_UZANTILARI)
OFIS_UZANTILARI = (".xlsx", ".xlsm", ".xls", ".ods", ".pptx", ".csv", ".tsv", ".html", ".htm",
                   ".epub", ".ipynb")
# Baska hatlarin uzantilari: .pdf -> marker_runner, .py -> kod_donustur (bu modul kataloglamaz/atlar)
BASKA_HAT_UZANTILARI = (".pdf", ".py")
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_TR_MAP = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
                         "â": "a", "î": "i", "û": "u"})
_OLE_IMZA = b"\xd0\xcf\x11\xe0"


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


def _rtf_metin(ham: str) -> str:
    """Kucuk stdlib RTF -> duz metin cozucu ({\\rtf1...}); RTF degilse ham metni dondurur.

    \\par/\\line -> satir sonu, \\tab -> sekme, \\'xx -> cp1254 (veya \\ansicpg), \\uN -> unicode;
    fonttbl/colortbl/stylesheet/info/pict/* hedefleri atlanir; bilinmeyen kontrol kelimeleri yok sayilir.
    """
    s = (ham or "").lstrip("\ufeff").lstrip()
    if not s.startswith("{\\rtf"):
        return ham
    out = []
    yigin = []
    skip = False
    uc = 1
    atla = 0
    kodlama = "cp1254"
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch == "{":
            yigin.append((skip, uc))
            i += 1
            if i + 1 < n and s[i] == "\\" and s[i + 1] == "*":
                skip = True
                i += 2
            continue
        if ch == "}":
            if yigin:
                skip, uc = yigin.pop()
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
                        out.append("\n")
                elif kelime == "tab":
                    if not skip:
                        out.append("\t")
                elif kelime == "uc":
                    uc = param if param is not None else 1
                elif kelime == "ansicpg" and param and not skip:
                    kodlama = f"cp{param}"
                elif kelime == "u" and param is not None:
                    if not skip:
                        try:
                            out.append(chr(param & 0xFFFF))
                        except ValueError:
                            pass
                    atla = uc
                elif kelime in _RTF_ATLA:
                    skip = True
                elif kelime == "bin" and param and param > 0:
                    i += param
                continue
            if c == "'":
                hx = s[i + 1:i + 3]
                i += 3
                if not skip and len(hx) == 2:
                    try:
                        b = int(hx, 16)
                        try:
                            out.append(bytes([b]).decode(kodlama, errors="replace"))
                        except LookupError:
                            out.append(bytes([b]).decode("cp1254", errors="replace"))
                    except ValueError:
                        pass
                continue
            if c == "*":
                skip = True
                i += 1
                continue
            if c in "\\{}":
                if not skip:
                    out.append(c)
                i += 1
                continue
            if c == "~":
                if not skip:
                    out.append(" ")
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
            out.append(ch)
    metin = "".join(out)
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


def _katalog_govdesi(src: Path, boyut: int, sha256: str) -> str:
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
    return "\n".join(satirlar)


def _katalog_uret(src: Path, slug: str):
    """Ikili/taninmayan dosya icin katalog md + meta uret -> (icerik, meta)."""
    h = hashlib.sha256()
    boyut = 0
    with open(src, "rb") as f:
        while True:
            parca = f.read(1024 * 1024)
            if not parca:
                break
            boyut += len(parca)
            h.update(parca)
    govde = _katalog_govdesi(src, boyut, h.hexdigest())
    icerik = md_kur(slug, [govde])
    icerik, redakte = _redakte_uygula(icerik)
    meta = {"kind": "binary", "ext": src.suffix.lower(), "redacted": int(redakte)}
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


def sayfala(text: str) -> list:
    """Form-feed (\\f) ile sayfalara bol; yoksa tek sayfa. Sondaki bos sayfayi at."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if "\f" in text:
        pages = text.split("\f")
        while len(pages) > 1 and not pages[-1].strip():
            pages.pop()
        return pages
    return [text]


def md_kur(slug: str, sayfalar: list) -> str:
    """marker_runner.native_extract ile ayni bicim: '# slug' + '<!-- s.N -->' bloklari."""
    parts = [f"# {slug}\n"]
    for i, pg in enumerate(sayfalar, 1):
        parts.append(f"\n\n<!-- s.{i} -->\n{(pg or '').strip()}")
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
    """word/document.xml -> duz metin (paragraflar, basliklar, tablo satirlari)."""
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
                if ext == ".docx":
                    if mod is not None and mod.zengin_var():
                        metin = mod.docx_zengin(src)
                    else:
                        metin = docx_metin(src)
                    kind = "docx"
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
                    meta = {"kind": "text", "ext": (ext or src.name), "redacted": int(redakte)}
                else:
                    meta = {"kind": kind, "redacted": int(redakte), "ext": ext}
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

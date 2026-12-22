"""KOVAN — metin / markdown / docx / ofis -> sayfa isaretli Markdown donusturucu.

sources/raw/* (ust duzey; rejected/ alt klasorleri taranmaz) -> cleaned/<slug>/<slug>.md
  - .txt .md .docx: bu modulde (asagidaki kurallar)
  - .xlsx .xlsm .pptx .csv .tsv .html .htm .epub .ipynb: ofis_donustur modulu
    (donustur_eser + ayni slug + _meta.json + index/tables + index/slides)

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

DESTEKLENEN = (".txt", ".md", ".docx", ".xlsx", ".xlsm", ".pptx", ".csv", ".tsv",
               ".html", ".htm", ".epub", ".ipynb")
OFIS_UZANTILARI = (".xlsx", ".xlsm", ".pptx", ".csv", ".tsv", ".html", ".htm", ".epub", ".ipynb")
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
    """Tur imzasi / bozukluk on kontrolu (txt, md, docx; ofis uzantilari devredilir).

    Doner: (kabul: bool, neden: str). Ikili (NUL), bos/bosluk, bozuk zip/XML,
    sifreli OLE, makro ve zip-bomb reddedilir. ofis_donustur yoksa ofis uzantilari
    (False, "ofis_donustur modülü yok") doner; txt/md/docx yolu calismaya devam eder.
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
    if ext not in (".txt", ".md"):
        return False, f"desteklenmeyen uzanti: {ext or '(yok)'}"
    try:
        metin, _kodlama = _metin_coz(path.read_bytes())
    except ValueError as e:
        return False, str(e)
    if not metin.strip():
        return False, "bos/yalniz bosluk icerik"
    return True, "ok"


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
        kaynaklar = sorted(
            (p for p in raw.iterdir() if p.is_file() and p.suffix.lower() in DESTEKLENEN),
            key=lambda p: p.name.lower())
    except OSError as e:
        say(f"metin_donustur: sources/raw okunamadi: {e}")
        return n
    if not kaynaklar:
        say("metin_donustur: donusturulecek .txt/.md/.docx/ofis kaynagi yok (no-op)")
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
    say(f"metin_donustur: {len(kaynaklar)} kaynak (.txt/.md/.docx + ofis)")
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
                else:
                    metin = oku_metin(src)
                    kind = "book"
                sayfalar = sayfala(metin)
                icerik = md_kur(slug, sayfalar)
                icerik, redakte = _redakte_uygula(icerik)
                md.parent.mkdir(parents=True, exist_ok=True)
                md.write_text(icerik, encoding="utf-8", newline="\n")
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
    ap = argparse.ArgumentParser(description="KOVAN metin/md/docx/ofis -> Markdown donusturucu")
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

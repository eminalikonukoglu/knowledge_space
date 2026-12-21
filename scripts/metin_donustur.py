"""KOVAN — duz metin / markdown / docx -> sayfa isaretli Markdown donusturucu.

sources/raw/*.txt, *.md, *.docx (ust duzey; rejected/ alt klasorleri taranmaz)
  -> cleaned/<slug>/<slug>.md

Kurallar:
  - slug: dosya adi kucuk harf, Turkce harfler ASCII'ye katlanir, alnum-disi -> '-'
    (cakisma varsa -2, -3 ...; PDF'in sahip oldugu slug ezilmez)
  - txt/md: UTF-8 (utf-8-sig; bozuksa cp1254, olmazsa replace). Form-feed (\\f) ile
    sayfa bolunuyorsa her sayfaya <!-- s.N -->, degilse tek <!-- s.1 -->.
  - docx: zipfile + xml.etree (word/document.xml). Paragraflar ve tablo satirlari
    ("hücre | hücre") sirayla; Heading stilleri '#' baslik olur; tek <!-- s.1 -->.
  - Resume: hedef md varsa ve kaynaktan yeni degilse atlanir (--redo ile zorlanir).
  - Bozuk dosya: hata loglanir (stdout + outputs/logs/metin_donustur.csv), diger
    dosyalar islenmeye devam eder; cikis kodu 0.

Sadece stdlib + kovan_paths (GPU/torch yok).

Kullanim:
  python metin_donustur.py <space> [--redo]
  (space verilmezse KOVAN_SPACE / kovan_paths.space_root())
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
import time
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

DESTEKLENEN = (".txt", ".md", ".docx")
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_TR_MAP = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
                         "â": "a", "î": "i", "û": "u"})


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
    """Metin dosyasini oku: once utf-8-sig, olmazsa cp1254, olmazsa replace."""
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return data.decode("cp1254")
        except UnicodeDecodeError:
            return data.decode("utf-8-sig", errors="replace")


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
        say("metin_donustur: donusturulecek .txt/.md/.docx yok (no-op)")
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
    say(f"metin_donustur: {len(kaynaklar)} kaynak (.txt/.md/.docx)")
    try:
        for idx, src in enumerate(kaynaklar, 1):
            slug = _slug_ata(src, kullanilan, pdf_sluglari)
            md = clean / slug / f"{slug}.md"
            try:
                if (not redo and md.is_file() and md.stat().st_size > 0
                        and md.stat().st_mtime >= src.stat().st_mtime):
                    n["atlanan"] += 1
                    kaydet(src.name, slug, "atlandi")
                    say(f"[{idx}/{len(kaynaklar)}] ATLA (guncel): {src.name}")
                    continue
                ext = src.suffix.lower()
                if ext == ".docx":
                    metin = docx_metin(src)
                else:
                    metin = oku_metin(src)
                sayfalar = sayfala(metin)
                icerik = md_kur(slug, sayfalar)
                md.parent.mkdir(parents=True, exist_ok=True)
                md.write_text(icerik, encoding="utf-8", newline="\n")
                n["islenen"] += 1
                kaydet(src.name, slug, "ok", f"{len(sayfalar)} sayfa")
                say(f"[{idx}/{len(kaynaklar)}] OK: {src.name} -> cleaned/{slug}/{slug}.md "
                    f"({len(sayfalar)} sayfa)")
            except Exception as e:  # bozuk dosya kosuyu oldurmez
                n["hatali"] += 1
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
    ap = argparse.ArgumentParser(description="KOVAN metin/md/docx -> Markdown donusturucu")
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

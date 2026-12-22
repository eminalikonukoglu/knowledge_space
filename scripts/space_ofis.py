# -*- coding: utf-8 -*-
"""KOVAN — ofis gezgini (stdlib only): tablo (xlsx/csv) ve slayt (pptx) kesitleri.

space_explore.py bu modulun fonksiyonlarini lazy import ile cagirir:
  cmd_table(space, book, sheet, range_=None, formula=False) -> str
  cmd_slide(space, book, no) -> str
Cikti her zaman str'dir; hatalar 'hata: ...' ile baslar. space_explore'dan import
edilmez; kucuk kendi yardimcilari (fold/temiz/kes) vardir.

Kullanim (altyapi):
  cleaned/<slug>/_meta.json  -> kind, sheets[{no,name,pages,range,rows,cols,formulas,hidden}]
                                veya slides[{no,title,pages,bullets,notes_chars,images,tables}]
  cleaned/<slug>/<slug>.md   -> '<!-- s.N -->' bloklari (xlsx satirlari: '| satır | A | B | .. |')

CLI:
  python space_ofis.py <space> table <kitap> <sayfa> [--range A1:D10] [--formula]
  python space_ofis.py <space> slide <kitap> <no>
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

MAKS_TABLO_SATIR = 40      # --range yoksa gosterilen veri satiri
MAKS_NOT = 15              # birlesik hucre/yorum notu ust siniri


# --------------------------------------------------------------------------- #
# Kucuk yardimcilar (space_explore'dan bagimsiz)
# --------------------------------------------------------------------------- #
def _fold_table():
    tbl = {"ı": "i", "\u0307": None}
    for cp in range(0x00C0, 0x0250):
        ch = chr(cp)
        base = "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c))
        if base != ch and base.isascii() and base.isalpha():
            tbl[ch] = base
    return str.maketrans(tbl)


_FOLD = _fold_table()
_BLOK_RE = re.compile(r"<!--\s*s\.(\d+)\s*-->")


def fold(s) -> str:
    """Turkce-duyarlı katlama: İ/I/ı/i -> i, diakritikler sade (ucak == Uçak)."""
    return (s or "").casefold().translate(_FOLD)


def temiz(s) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\t", " ")).strip()


def kes(s, n: int) -> str:
    s = temiz(s)
    if n <= 0 or len(s) <= n:
        return s
    return s[: n - 1].rstrip() + "…"


def _kolon_harf(n: int) -> str:
    s = ""
    while n > 0:
        n, k = divmod(n - 1, 26)
        s = chr(65 + k) + s
    return s


def _harf_kolon(s: str) -> int:
    n = 0
    for ch in s.upper():
        if "A" <= ch <= "Z":
            n = n * 26 + (ord(ch) - 64)
    return n


def _aralik_coz(metin):
    """'A1:D10' | 'A1' -> (r1, c1, r2, c2); gecersizse None."""
    m = re.match(r"^\s*\$?([A-Za-z]{1,3})\$?(\d+)(?:\s*:\s*\$?([A-Za-z]{1,3})\$?(\d+))?\s*$",
                 str(metin or ""))
    if not m:
        return None
    c1, r1 = _harf_kolon(m.group(1)), int(m.group(2))
    if m.group(3):
        c2, r2 = _harf_kolon(m.group(3)), int(m.group(4))
    else:
        c2, r2 = c1, r1
    if c1 < 1 or r1 < 1 or c2 < 1 or r2 < 1:
        return None
    return min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2)


def _aralik_yaz(r1: int, c1: int, r2: int, c2: int) -> str:
    a = f"{_kolon_harf(c1)}{r1}"
    b = f"{_kolon_harf(c2)}{r2}"
    return a if a == b else f"{a}:{b}"


def _bloklar(md: str) -> dict:
    """md -> {sayfa_no: blok_metni} (<!-- s.N --> isaretlerine gore)."""
    parcalar = _BLOK_RE.split(md or "")
    out = {}
    for i in range(1, len(parcalar) - 1, 2):
        try:
            no = int(parcalar[i])
        except ValueError:
            continue
        out[no] = parcalar[i + 1].strip("\n")
    return out


def _pipe_coz(satir: str) -> list:
    """'| a | b\\|c |' -> ['a', 'b|c']."""
    s = satir.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    hucreler = re.split(r"(?<!\\)\|", s)
    return [h.strip().replace("\\|", "|") for h in hucreler]


# --------------------------------------------------------------------------- #
# Space / kitap / meta yardimcilari
# --------------------------------------------------------------------------- #
def _sluglar(space: Path) -> list:
    slugs = set()
    cleaned = space / "cleaned"
    if cleaned.is_dir():
        try:
            for d in cleaned.iterdir():
                if d.is_dir() and (d / f"{d.name}.md").is_file():
                    slugs.add(d.name)
        except OSError:
            pass
    man = space / "manifest.json"
    if man.is_file():
        try:
            veri = json.loads(man.read_text(encoding="utf-8"))
            for b in (veri.get("books") or []):
                if isinstance(b, dict) and b.get("slug"):
                    slugs.add(str(b["slug"]))
        except Exception:
            pass
    return sorted(slugs)


def _kitap_coz(space: Path, ad: str):
    """Tam slug -> fold eslemesi -> tekil substring. Bulunamazsa (None, oneriler)."""
    slugs = _sluglar(space)
    ad = str(ad or "").strip()
    if ad in slugs:
        return ad, []
    n = fold(ad)
    if not n:
        return None, slugs[:10]
    tam = [s for s in slugs if fold(s) == n]
    if len(tam) == 1:
        return tam[0], []
    alt = [s for s in slugs if n in fold(s)]
    if len(alt) == 1:
        return alt[0], []
    if len(alt) > 1:
        return None, alt[:10]
    kelimeler = set(n.split("-"))
    yakin = sorted(slugs, key=lambda s: (-len(kelimeler & set(fold(s).split("-"))), s))[:5]
    return None, yakin


def _meta_oku(space: Path, slug: str):
    yol = space / "cleaned" / slug / "_meta.json"
    if not yol.is_file():
        return None
    try:
        veri = json.loads(yol.read_text(encoding="utf-8"))
        return veri if isinstance(veri, dict) else None
    except Exception:
        return None


def _md_oku(space: Path, slug: str):
    yol = space / "cleaned" / slug / f"{slug}.md"
    if not yol.is_file():
        return None
    try:
        return yol.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _sheet_sec(sheets: list, sheet):
    """_meta.json sheets icinden ad (fold) veya no ile sayfa sec; yoksa None."""
    if not sheets:
        return None
    if sheet is None or str(sheet).strip() == "":
        return sheets[0]
    s = str(sheet).strip()
    if s.isdigit():
        for sy in sheets:
            if int(sy.get("no", 0)) == int(s):
                return sy
    n = fold(s)
    for sy in sheets:
        if fold(str(sy.get("name", ""))) == n:
            return sy
    alt = [sy for sy in sheets if n and n in fold(str(sy.get("name", "")))]
    if len(alt) == 1:
        return alt[0]
    return None


def _hucre_satiri(koord: str, deger: str) -> str:
    """Kesit hucresi: duz deger 'A1=Urun', formul 'C2 =A2*B2 (önbellek: 12)'."""
    if deger.startswith("="):
        return f"{koord} {deger}"
    return f"{koord}={deger}"


def _kacis(c: str) -> str:
    return str(c).replace("|", "\\|")


def _xlsx_blok_coz(parcalar: list):
    """Sayfa bloklarindan (kolon_harfleri, rows[(satir_no, [hucre...])], extras)."""
    kolonlar, rows, extras = [], [], []
    for p in parcalar:
        for ln in p.splitlines():
            s = ln.strip()
            if not s:
                continue
            if s.startswith("|"):
                cells = _pipe_coz(s)
                if not cells:
                    continue
                if (cells[0] == "satır" and len(cells) > 1
                        and all(re.fullmatch(r"[A-Z]{1,3}", c) for c in cells[1:])):
                    if not kolonlar:
                        kolonlar = cells[1:]
                    continue
                if all(re.fullmatch(r"-{3,}", c) for c in cells):
                    continue
                if cells[0].isdigit() and kolonlar:
                    rows.append((int(cells[0]), cells[1:]))
                continue
            if s.startswith("#"):
                continue
            if s.startswith("_(") and s.endswith(")_"):
                continue
            if s.startswith("_Gizli"):
                continue
            extras.append(s)
    return kolonlar, rows, extras


def _xlsx_ozet(slug: str, sy: dict, toplam: int, pages: list) -> str:
    parca = [f"{slug} · xlsx · sayfa {sy.get('no')}/{toplam}: {sy.get('name')}"]
    if pages:
        parca.append(f"s.{pages[0]}" if len(pages) == 1 else f"s.{pages[0]}-{pages[-1]}")
    if sy.get("range"):
        parca.append(f"aralık {sy['range']}")
        parca.append(f"{sy.get('rows', 0)} satır × {sy.get('cols', 0)} sütun")
    else:
        parca.append("boş sayfa")
    parca.append(f"{sy.get('formulas', 0)} formül")
    if sy.get("hidden"):
        parca.append("gizli")
    return " · ".join(parca)


def _csv_tablo(slug: str, meta: dict, bloklar: dict, range_, formula: bool) -> str:
    pages = meta.get("pages") or sorted(bloklar)
    parcalar = [bloklar.get(p, "") for p in pages if bloklar.get(p)]
    if not parcalar:
        return f"hata: '{slug}' csv blokları md'de bulunamadı"
    if formula:
        return f"{slug} · csv: formül yok (csv/tsv formül içermez)"
    header_line, rows = None, []
    for p in parcalar:
        pipe = [ln.strip() for ln in p.splitlines() if ln.strip().startswith("|")]
        if not pipe:
            continue
        if header_line is None:
            header_line = pipe[0]
        for ln in pipe[2:]:  # ilk satir baslik, ikinci ayirici
            cells = _pipe_coz(ln)
            if cells and all(re.fullmatch(r"-{3,}", c) for c in cells):
                continue
            rows.append(cells)
    if header_line is None:
        return f"hata: '{slug}' csv tablosu bulunamadı"
    header = _pipe_coz(header_line)
    n_cols = max([len(header)] + [len(r) for r in rows])
    header = header + [""] * (n_cols - len(header))
    tum_satirlar = [header] + rows
    if range_:
        a = _aralik_coz(range_)
        if a is None:
            return f"hata: geçersiz aralık: '{range_}' (örnek: A1:D10)"
        r1, c1, r2, c2 = a
        satirlar = []
        for r in range(r1, min(r2, len(tum_satirlar)) + 1):
            cells = tum_satirlar[r - 1]
            for c in range(c1, c2 + 1):
                deger = cells[c - 1] if c - 1 < len(cells) else ""
                if deger == "":
                    continue
                satirlar.append(_hucre_satiri(f"{_kolon_harf(c)}{r}", deger))
        if not satirlar:
            return f"{slug} · csv · {str(range_).upper()}: (boş aralık)"
        return "\n".join([f"[{slug} · csv · {str(range_).upper()} · {len(satirlar)} hücre]"] + satirlar)
    enc = meta.get("encoding") or "?"
    ayr = meta.get("delimiter")
    ayr_txt = "sekme" if ayr == "\t" else f"'{ayr}'"
    ozet = (f"{slug} · csv · {len(rows)} satır × {n_cols} sütun · kodlama {enc} · "
            f"ayırıcı {ayr_txt} · {len(parcalar)} blok")
    hdr = "| " + " | ".join(_kacis(c) for c in header) + " |"
    sep = "| " + " | ".join("---" for _ in range(n_cols)) + " |"
    satir_metin = []
    for r in rows[:MAKS_TABLO_SATIR]:
        norm = (list(r) + [""] * n_cols)[:n_cols]
        satir_metin.append("| " + " | ".join(_kacis(c) for c in norm) + " |")
    kalan = len(rows) - len(satir_metin)
    out = [ozet, hdr, sep] + satir_metin
    if kalan > 0:
        out.append(f"… {kalan} satır daha (--range A1:D10 ile kesit alın)")
    return "\n".join(out)


def cmd_table(space, book, sheet, range_=None, formula: bool = False) -> str:
    """xlsx/csv tablosundan sayfa ozeti + satirlar (veya --range kesiti / --formula).

    Hata durumunda 'hata: ...' ile baslayan metin dondurur.
    """
    space = Path(space)
    slug, oneriler = _kitap_coz(space, book)
    if not slug:
        msg = f"hata: kitap bulunamadı: '{book}'."
        if oneriler:
            msg += " benzer: " + ", ".join(oneriler[:8])
        return msg
    md = _md_oku(space, slug)
    if md is None:
        return f"hata: '{slug}' için cleaned md yok: cleaned/{slug}/{slug}.md"
    meta = _meta_oku(space, slug)
    kind = (meta or {}).get("kind")
    bloklar = _bloklar(md)
    if kind == "csv":
        return _csv_tablo(slug, meta or {}, bloklar, range_, formula)
    if kind != "xlsx":
        return (f"hata: '{slug}' bir tablo kitabı değil (tür: {kind or 'book'}); "
                "table komutu xlsx/csv eserleri içindir")
    sheets = meta.get("sheets") or []
    if not sheets:
        return f"hata: '{slug}' _meta.json içinde sheets listesi yok"
    sy = _sheet_sec(sheets, sheet)
    if sy is None:
        adlar = ", ".join(f"{s.get('no')}:{s.get('name')}" for s in sheets[:30])
        return f"hata: sayfa bulunamadı: '{sheet}' ({slug} sayfaları: {adlar})"
    pages = list(sy.get("pages") or [])
    parcalar = [bloklar[p] for p in pages if p in bloklar]
    if not parcalar:
        return f"hata: '{slug}' sayfa {sy.get('no')} ({sy.get('name')}) blokları md'de bulunamadı"
    kolonlar, rows, extras = _xlsx_blok_coz(parcalar)
    satir_map = {r: cells for r, cells in rows}
    ozet = _xlsx_ozet(slug, sy, len(sheets), pages)

    def _deger(r: int, c: int) -> str:
        cells = satir_map.get(r)
        harf = _kolon_harf(c)
        if cells is None or harf not in kolonlar:
            return ""
        idx = kolonlar.index(harf)
        return cells[idx] if idx < len(cells) else ""

    if range_:
        a = _aralik_coz(range_)
        if a is None:
            return f"hata: geçersiz aralık: '{range_}' (örnek: A1:D10)"
        r1, c1, r2, c2 = a
        satirlar = []
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                deger = _deger(r, c)
                if deger == "":
                    continue
                if formula and not deger.startswith("="):
                    continue
                satirlar.append(_hucre_satiri(f"{_kolon_harf(c)}{r}", deger))
        if not satirlar:
            bos = "formül yok" if formula else "boş aralık"
            return f"{slug} · {sy.get('name')} · {str(range_).upper()}: ({bos})"
        etiket = " · yalnız formüller" if formula else ""
        baslik = f"[{slug} · {sy.get('name')} · {str(range_).upper()} · {len(satirlar)} hücre{etiket}]"
        return "\n".join([baslik] + satirlar)

    if formula:
        formuller = []
        for r, cells in rows:
            for idx, deger in enumerate(cells):
                if deger.startswith("="):
                    harf = kolonlar[idx] if idx < len(kolonlar) else _kolon_harf(idx + 1)
                    formuller.append(_hucre_satiri(f"{harf}{r}", deger))
        if not formuller:
            return f"{ozet}\n(formül yok)"
        out = [ozet, f"formüller ({len(formuller)}):"] + formuller
        return "\n".join(out)

    hdr = "| satır | " + " | ".join(kolonlar) + " |"
    sep = "| --- | " + " | ".join("---" for _ in kolonlar) + " |"
    goster = []
    for r, cells in rows[:MAKS_TABLO_SATIR]:
        norm = (list(cells) + [""] * len(kolonlar))[:len(kolonlar)]
        goster.append(f"| {r} | " + " | ".join(norm) + " |")
    kalan = len(rows) - len(goster)
    out = [ozet, hdr, sep] + goster
    if kalan > 0:
        out.append(f"… {kalan} satır daha (--range A1:D10 ile kesit alın)")
    if extras:
        out.extend(extras[:MAKS_NOT])
        if len(extras) > MAKS_NOT:
            out.append(f"… {len(extras) - MAKS_NOT} not daha")
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# Komut: slide <kitap> <no>
# --------------------------------------------------------------------------- #
def cmd_slide(space, book, no) -> str:
    """Slayt no (1-tabanli) -> baslik + maddeler + notlar + gorsel/tablo sayisi."""
    space = Path(space)
    slug, oneriler = _kitap_coz(space, book)
    if not slug:
        msg = f"hata: kitap bulunamadı: '{book}'."
        if oneriler:
            msg += " benzer: " + ", ".join(oneriler[:8])
        return msg
    if isinstance(no, bool) or no is None:
        return f"hata: slayt numarası tam sayı olmalı: '{no}'"
    try:
        n = int(str(no).strip())
    except (TypeError, ValueError):
        return f"hata: slayt numarası tam sayı olmalı: '{no}' (örnek: 3)"
    if n < 1:
        return "hata: slayt numarası pozitif olmalı (1-tabanlı)"
    md = _md_oku(space, slug)
    if md is None:
        return f"hata: '{slug}' için cleaned md yok: cleaned/{slug}/{slug}.md"
    meta = _meta_oku(space, slug) or {}
    kind = meta.get("kind")
    bloklar = _bloklar(md)
    slides = meta.get("slides") if isinstance(meta.get("slides"), list) else None
    if slides:
        slide = next((s for s in slides if isinstance(s, dict) and int(s.get("no", 0) or 0) == n), None)
        if slide is None:
            return f"hata: slayt bulunamadı: {slug} slayt {n} (1–{len(slides)})"
        parcalar = [bloklar[p] for p in (slide.get("pages") or []) if p in bloklar]
        if not parcalar:
            return f"hata: '{slug}' slayt {n} blokları md'de bulunamadı"
        ozet = (f"{slug} · pptx · slayt {n}/{len(slides)} · {slide.get('bullets', 0)} madde · "
                f"not {slide.get('notes_chars', 0)} kar · görsel {slide.get('images', 0)} · "
                f"tablo {slide.get('tables', 0)}" + (f" · s.{','.join(str(p) for p in slide.get('pages') or [])}"))
        return ozet + "\n" + "\n".join(parcalar)
    # meta yok/eksik: cleaned md'de '## Slayt N:' bloklarini ara
    desen = re.compile(rf"(?m)^## Slayt {n}(?::|$)")
    bulunan = [b for _p, b in sorted(bloklar.items()) if desen.search(b)]
    if bulunan:
        return "\n".join(bulunan)
    if kind and kind != "pptx":
        return f"hata: '{slug}' bir sunum değil (tür: {kind})"
    return f"hata: slayt bulunamadı: {slug} slayt {n}"


# --------------------------------------------------------------------------- #
# Basit CLI (altyapi; asil arayuz space_explore.py)
# --------------------------------------------------------------------------- #
def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 4:
        sys.stderr.write("kullanım: python space_ofis.py <space> table <kitap> <sayfa> "
                         "[--range A1:D10] [--formula] | slide <kitap> <no>\n")
        return 2
    space, komut = Path(argv[0]), argv[1].lower()
    if komut == "table":
        book, sheet = argv[2], argv[3]
        range_, formula = None, False
        kalan = argv[4:]
        i = 0
        while i < len(kalan):
            if kalan[i] == "--range" and i + 1 < len(kalan):
                range_ = kalan[i + 1]
                i += 2
            elif kalan[i] == "--formula":
                formula = True
                i += 1
            else:
                sys.stderr.write(f"hata: bilinmeyen seçenek: {kalan[i]}\n")
                return 2
        metin = cmd_table(space, book, sheet, range_=range_, formula=formula)
    elif komut == "slide":
        metin = cmd_slide(space, argv[2], argv[3])
    else:
        sys.stderr.write(f"hata: bilinmeyen komut: {komut} (table|slide)\n")
        return 2
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(metin)
    return 1 if metin.startswith("hata: ") else 0


if __name__ == "__main__":
    raise SystemExit(main())

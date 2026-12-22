"""KOVAN — sembol indeksi: cleaned/*/symbols.jsonl -> index/symbols.tsv (stdlib, atomik).

Başlık (tam):
  book\tpath\tname\ttype\tcontainer\tline_start\tline_end\tsig\tdoc90\tno

- `book`: cleaned/<slug> klasör adı (kitap/repo slug'ı).
- `path`: repo satırlarında repo-göreli dosya yolu (ör. `src/app.py`); py kitaplarında "".
- `sig`: tek satır, 120 kar'a kısaltılmış imza.  `doc90`: tek satır, ilk 90 kar docstring.
- `no`: cleaned md'deki `<!-- s.N -->` blok numarası (`read <book> <no>` ile okunur).
- Sıralama: (fold(book), fold(path), line_start, no) — Türkçe-duyarlı fold.
- Yazım: index/symbols.tsv.tmp + os.replace (atomik). Bozuk JSON satırı atlanır.

Kullanım:
  python sembol_indeksi.py <space>        (space opsiyonel: KOVAN_SPACE / kovan_paths.space_root())
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import kovan_paths as kp
except Exception:
    kp = None

BASLIK = ["book", "path", "name", "type", "container", "line_start", "line_end", "sig", "doc90", "no"]
SIG_MAX = 120
DOC_MAX = 90


def _fold_tablosu():
    tbl = {"ı": "i", "\u0307": None}
    for cp in range(0x00C0, 0x0250):
        ch = chr(cp)
        base = "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c))
        if base != ch and base.isascii() and base.isalpha():
            tbl[ch] = base
    return str.maketrans(tbl)


FOLD_TABLE = _fold_tablosu()


def fold(s) -> str:
    """Türkçe-duyarlı katlama: İ/I/ı/i → i, diakritikler sadeleşir (ÇÖZÜM == cozum)."""
    return (s or "").casefold().translate(FOLD_TABLE)


def tek_satir(s, n: int = 0) -> str:
    """Boşlukları tek boşluğa indir, sekmeleri boşluğa çevir; n>0 ise n kar'a kısalt."""
    s = re.sub(r"\s+", " ", (s or "").replace("\t", " ")).strip()
    if n and len(s) > n:
        s = s[: n - 1].rstrip() + "…"
    return s


def _tsv(x) -> str:
    return str("" if x is None else x).replace("\t", " ").replace("\r", " ").replace("\n", " ")


def _int(x, varsayilan: int = 0) -> int:
    try:
        return int(str(x).strip())
    except (TypeError, ValueError):
        return varsayilan


def _yaz_atomik(path: Path, metin: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(metin, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def yaz(space) -> int:
    """cleaned/*/symbols.jsonl -> index/symbols.tsv; döndürülen = sembol satırı sayısı."""
    space = Path(space)
    cleaned = space / "cleaned"
    satirlar: list[dict] = []
    if cleaned.is_dir():
        try:
            klasorler = sorted((d for d in cleaned.iterdir() if d.is_dir()), key=lambda p: fold(p.name))
        except OSError:
            klasorler = []
        for d in klasorler:
            sf = d / "symbols.jsonl"
            if not sf.is_file():
                continue
            book = d.name
            try:
                f = open(sf, encoding="utf-8", errors="replace")
            except OSError:
                continue
            with f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        r = json.loads(line)
                    except Exception:
                        continue
                    if not isinstance(r, dict):
                        continue
                    name = tek_satir(r.get("name"))
                    if not name:
                        continue
                    ls = _int(r.get("line_start"))
                    le = _int(r.get("line_end"))
                    no = _int(r.get("no"))
                    satirlar.append({
                        "book": tek_satir(book),
                        "path": tek_satir(r.get("path") or "").replace("\\", "/"),
                        "name": name,
                        "type": tek_satir(r.get("type")),
                        "container": tek_satir(r.get("container")),
                        "line_start": ls,
                        "line_end": le,
                        "sig": tek_satir(r.get("signature"), SIG_MAX),
                        "doc90": tek_satir(r.get("doc"), DOC_MAX),
                        "no": no,
                    })
    satirlar.sort(key=lambda r: (fold(r["book"]), fold(r["path"]), r["line_start"], r["no"],
                                 fold(r["name"])))
    parcalar = ["\t".join(BASLIK)]
    for r in satirlar:
        parcalar.append("\t".join(_tsv(r[k]) for k in BASLIK))
    hedef = space / "index" / "symbols.tsv"
    _yaz_atomik(hedef, "\n".join(parcalar) + "\n")
    return len(satirlar)


def oku(space) -> list[dict]:
    """index/symbols.tsv -> list[dict] (line_start/line_end/no int; dosya yoksa [])."""
    p = Path(space) / "index" / "symbols.tsv"
    if not p.is_file():
        return []
    out: list[dict] = []
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            baslik = f.readline().rstrip("\r\n").split("\t")
            for line in f:
                if not line.strip():
                    continue
                parts = line.rstrip("\r\n").split("\t")
                if len(parts) < len(BASLIK):
                    continue
                d = {k: parts[i] for i, k in enumerate(BASLIK)}
                for k in ("line_start", "line_end", "no"):
                    d[k] = _int(d.get(k))
                out.append(d)
    except OSError:
        return []
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="KOVAN sembol indeksi: cleaned/*/symbols.jsonl -> index/symbols.tsv")
    ap.add_argument("space", nargs="?", default="",
                    help="petek kok klasoru (bos: KOVAN_SPACE / kovan_paths.space_root())")
    args = ap.parse_args(argv)
    if args.space:
        space = Path(args.space).expanduser()
    elif kp is not None:
        space = Path(kp.space_root())
    else:
        space = Path(os.environ.get("KOVAN_SPACE", ".")).expanduser()
    try:
        space = space.resolve()
    except OSError:
        space = space.absolute()
    if not space.is_dir():
        print(f"HATA: space klasoru bulunamadi: {space}")
        return 2
    n = yaz(space)
    print(f"sembol_indeksi: {n} sembol -> index/symbols.tsv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

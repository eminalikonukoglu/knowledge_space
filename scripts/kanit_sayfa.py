#!/usr/bin/env python3
"""KOVAN — kanıt → sayfa eşlemesi (GPU/torch GEREKMEZ).

`outputs/logs/graph_edges_clean.jsonl` içindeki her kenarın `evidence` metnini,
`cleaned/<kitap>/<kitap>.md` içinde arar ve eşleşmenin bulunduğu yere kadarki
son `<!-- s.N -->` sayfa işaretinden sayfayı çıkarır:

  index/edge_pages.tsv     edge_idx \t book \t page \t match_len

- edge_idx: graph_edges_clean.jsonl'da 0-tabanlı fiziksel satır sırası (boş/bozuk satırlar atlanır, sıra kaymaz).
- book: kenarın `file` alanı (yalnız o kitabın md'si aranır).
- Kanıt, Türkçe-duyarlı fold + `[^\W_]+` tokenizer ile karşılaştırılır (noktalama/büyük-küçük harf farkı önemsiz).
- Önce kanıtın ilk 10/9/8/7/6 token'lık öneki (uzundan kısaya) aranır; bulunamazsa ilk 12 token içinde
  1..4 token kaydırılmış 8 token'lık pencere denenir (kanıtın başındaki sayı/simge artığı için).
- Eşleşen ilk konumun önündeki son sayfa işareti `page` olur; eşleşme yoksa page boş, match_len 0.
  Eşleşme ilk sayfa işaretinden önceyse page boş kalır (match_len yine eşleşen token sayısıdır).

Kullanım:
  python kanit_sayfa.py <space_kökü>

Örnek:
  python kanit_sayfa.py <space_kökü>      (ör. KOVAN space klasörü)
"""
import argparse
import bisect
import hashlib
import json
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vektor_dosya as vd
from onbellek import Onbellek

PAGE_RE = re.compile(r"<!--\s*s\.(\d+)\s*-->")
TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
PREFIX_LENGTHS = (10, 9, 8, 7, 6)   # ilk deneme: kanıtın ilk k token'ı (uzundan kısaya)
SHIFT_WINDOW = 8                    # yedek: kaydırılmış pencere uzunluğu
SHIFT_OFFSETS = (1, 2, 3, 4)        # kaydırma miktarları (token)
# Eşleştirme bunlara bağlı: fold/tokens/locate mantığı değişirse baştaki sayı artırılmalı
ESLEME_SURUM = [1, list(PREFIX_LENGTHS), SHIFT_WINDOW, list(SHIFT_OFFSETS)]
TSV_HEADER = "edge_idx\tbook\tpage\tmatch_len"


def _build_fold_table():
    """ş→s, ğ→g, ü→u, ç→c, ö→o, ı→i; İ.casefold() = i + U+0307 → nokta silinir."""
    tbl = {"ı": "i", "\u0307": None}
    for cp in range(0x00C0, 0x0250):
        ch = chr(cp)
        base = "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c))
        if base != ch and base.isascii() and base.isalpha():
            tbl[ch] = base
    return str.maketrans(tbl)


FOLD_TABLE = _build_fold_table()


def fold(s):
    """Türkçe-duyarlı katlama: İ/I/ı/i → i, diakritikler sadeleşir (Uçak == ucak)."""
    return (s or "").casefold().translate(FOLD_TABLE)


def tokens(s):
    """Fold edilmiş metnin `[^\W_]+` token listesi (noktalama ayraç)."""
    return TOKEN_RE.findall(fold(s))


class BookIndex:
    """Bir kitap md'sinin fold edilmiş token/sayfa işareti dizini (bir kez kurulur, çok kez aranır)."""

    def __init__(self, md_text, prefix_lengths=PREFIX_LENGTHS,
                 shift_window=SHIFT_WINDOW, shift_offsets=SHIFT_OFFSETS):
        self.prefix_lengths = tuple(prefix_lengths)
        self.shift_window = int(shift_window)
        self.shift_offsets = tuple(shift_offsets)
        # Fold metni + fold karakter → özgün karakter eşlemesi (casefold uzunluğu değiştirebilir)
        parts, cmap = [], []
        for i, ch in enumerate(md_text):
            fc = fold(ch)
            if fc:
                parts.append(fc)
                cmap.extend([i] * len(fc))
        self.folded = "".join(parts)
        self.cmap = cmap
        toks = [(m.group(0), m.start()) for m in TOKEN_RE.finditer(self.folded)]
        self.tok_text = [t for t, _ in toks]
        self.tok_fold_pos = [p for _, p in toks]
        pos_index = defaultdict(list)
        for i, t in enumerate(self.tok_text):
            pos_index[t].append(i)
        self.pos_index = pos_index
        self.freq = {t: len(v) for t, v in pos_index.items()}
        self.markers = [(m.start(), int(m.group(1))) for m in PAGE_RE.finditer(md_text)]
        self.mark_offsets = [p for p, _ in self.markers]
        self._cache = {}

    def _find_seq(self, seq):
        """seq token dizisinin metindeki İLK konumunun token indeksi; yoksa -1."""
        key = tuple(seq)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        n = len(key)
        if n == 0:
            self._cache[key] = -1
            return -1
        # En seyrek token'ı çıpa seç; yalnız onun konumlarını dene
        anchor_i, anchor_tok, best_f = 0, None, None
        for i, t in enumerate(key):
            f = self.freq.get(t, 0)
            if f == 0:
                self._cache[key] = -1
                return -1
            if best_f is None or f < best_f:
                anchor_i, anchor_tok, best_f = i, t, f
        seq_list = list(key)
        hit = -1
        limit = len(self.tok_text) - n
        for pos in self.pos_index[anchor_tok]:
            st = pos - anchor_i
            if st < 0:
                continue
            if st > limit:
                break
            if self.tok_text[st:st + n] == seq_list:
                hit = st
                break  # konumlar artan: ilk isabet en erken konumdur
        self._cache[key] = hit
        return hit

    def locate_tokens(self, et):
        """(ilk_token_indeksi, match_len) ya da (-1, 0)."""
        n = len(et)
        for k in self.prefix_lengths:
            if n >= k:
                st = self._find_seq(et[:k])
                if st >= 0:
                    return st, k
        w = self.shift_window
        if w > 0 and n >= w:
            for s in self.shift_offsets:
                if n >= s + w:
                    st = self._find_seq(et[s:s + w])
                    if st >= 0:
                        return st, w
        return -1, 0

    def page_at_token(self, tok_i):
        """Token'ın özgün metindeki konumundan önceki son sayfa işareti; yoksa None."""
        raw_off = self.cmap[self.tok_fold_pos[tok_i]]
        mi = bisect.bisect_right(self.mark_offsets, raw_off) - 1
        return self.markers[mi][1] if mi >= 0 else None

    def locate(self, evidence):
        """(page ya da None, match_len). Eşleşmezse (None, 0)."""
        et = tokens(evidence)
        if not et:
            return None, 0
        st, k = self.locate_tokens(et)
        if st < 0:
            return None, 0
        return self.page_at_token(st), k


def match_evidence(md_text, evidence):
    """Tek seferlik arama: (page ya da None, match_len)."""
    return BookIndex(md_text).locate(evidence)


def _safe_book(book):
    return bool(book) and "/" not in book and "\\" not in book and ".." not in book


def build_edge_pages(space, edges_path=None, out_path=None, onbellek=None):
    """Kenarları okuyup index/edge_pages.tsv yazar; özet sözlüğü döndürür.

    onbellek: metni ve kanıtları değişmemiş eserin eşlemesinin saklandığı JSON (None: hepsi yeniden aranır).
    """
    t0 = time.time()
    space = Path(space)
    edges_path = Path(edges_path) if edges_path is not None else space / "outputs" / "logs" / "graph_edges_clean.jsonl"
    out_path = Path(out_path) if out_path is not None else space / "index" / "edge_pages.tsv"
    if not edges_path.is_file():
        raise FileNotFoundError(f"kenar dosyası bulunamadı: {edges_path}")

    edges_by_book = defaultdict(list)   # book -> [(edge_idx, evidence)]
    n_lines = bad_lines = 0
    with open(edges_path, encoding="utf-8", errors="replace") as f:
        for edge_idx, line in enumerate(f):   # fiziksel satır sırası (yeniden satırlara bölme yok)
            n_lines = edge_idx + 1
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:
                bad_lines += 1
                continue
            if not isinstance(r, dict):
                bad_lines += 1
                continue
            book = r.get("file")
            book = book.strip() if isinstance(book, str) else ""
            ev = r.get("evidence")
            ev = ev if isinstance(ev, str) else ("" if ev is None else str(ev))
            edges_by_book[book].append((edge_idx, ev))

    results = {}                 # edge_idx -> (book, page|None, match_len)
    missing_books = []
    per_book = {}
    onb, anahtar = Onbellek(onbellek, ESLEME_SURUM), {}
    for book, items in edges_by_book.items():
        kanit = hashlib.sha1("\0".join(ev for _ei, ev in items).encode("utf-8", "surrogatepass")).hexdigest()
        md = space / "cleaned" / book / f"{book}.md" if _safe_book(book) else None
        anahtar[book] = [Onbellek.iz(md), len(items), kanit]

    def dosyalar(book):
        return [space / "cleaned" / book / f"{book}.md"] if _safe_book(book) and not onb.var(book, anahtar[book]) else []

    def esle(md, items):
        idx = BookIndex(md.read_text(encoding="utf-8", errors="replace"))
        return [list(idx.locate(ev)) for _ei, ev in items]

    for book in vd.onden_oku(sorted(edges_by_book), dosyalar):
        items = edges_by_book[book]
        md = space / "cleaned" / book / f"{book}.md" if _safe_book(book) else None
        if md is None or not md.is_file():
            missing_books.append(book)
            for ei, _ev in items:
                results[ei] = (book, None, 0)
            per_book[book] = {"edges": len(items), "matched": 0, "paged": 0}
            continue
        matched = paged = 0
        for (ei, _ev), (page, k) in zip(items, onb.al(book, anahtar[book], lambda: esle(md, items))):
            results[ei] = (book, page, k)
            if k > 0:
                matched += 1
                if page is not None:
                    paged += 1
        per_book[book] = {"edges": len(items), "matched": matched, "paged": paged}

    onb.kaydet()

    # TSV: edge_idx artan sırada
    lines = [TSV_HEADER]
    for ei in sorted(results):
        book, page, k = results[ei]
        book_col = re.sub(r"[\t\r\n]+", " ", book or "")
        lines.append(f"{ei}\t{book_col}\t{'' if page is None else page}\t{k}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_name(out_path.name + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(out_path)

    matched = sum(1 for _b, p, k in results.values() if k > 0)
    paged = sum(1 for _b, p, k in results.values() if k > 0 and p is not None)
    return {
        "edges": len(results),
        "lines": n_lines,
        "bad_lines": bad_lines,
        "matched": matched,
        "paged": paged,
        "unmatched": len(results) - matched,
        "matched_no_page": matched - paged,
        "match_len": dict(sorted(Counter(k for _b, _p, k in results.values() if k > 0).items())),
        "missing_books": sorted(set(missing_books)),
        "per_book": per_book,
        "out_path": str(out_path),
        "elapsed": time.time() - t0,
    }


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(
        prog="kanit_sayfa.py",
        description="Kenar kanıtlarını cleaned md'de arar, sayfa işaretiyle eşleyip index/edge_pages.tsv yazar.")
    ap.add_argument("space", help="space kök klasörü (outputs/logs ve cleaned/ bu klasörde)")
    args = ap.parse_args(argv)
    space = Path(args.space).expanduser().resolve()
    if not space.is_dir():
        sys.stderr.write(f"hata: space klasörü bulunamadı: {space}\n")
        return 2
    edges_path = space / "outputs" / "logs" / "graph_edges_clean.jsonl"
    if not edges_path.is_file():
        sys.stderr.write(f"hata: kenar dosyası yok: {edges_path}\n")
        return 1
    st = build_edge_pages(space, onbellek=space / "outputs" / "cache" / "kanit_sayfa.json")
    n = max(1, st["edges"])
    print(f"kenar: {st['edges']:,} (satır {st['lines']:,}; bozuk atlanan {st['bad_lines']})".replace(",", "."))
    print(f"eşleşen: {st['matched']:,} (%{st['matched'] / n * 100:.1f}) · sayfalı: {st['paged']:,} (%{st['paged'] / n * 100:.1f})"
          f" · eşleşmeyen: {st['unmatched']:,} · sayfasız eşleşme: {st['matched_no_page']}".replace(",", "."))
    print("match_len dağılımı: " + ", ".join(f"{k}:{v:,}".replace(",", ".") for k, v in st["match_len"].items()))
    if st["missing_books"]:
        print(f"md'si bulunamayan kitap ({len(st['missing_books'])}): {', '.join(st['missing_books'])}")
    print(f"yazıldı: {Path(st['out_path']).relative_to(space).as_posix()} ({Path(st['out_path']).stat().st_size / 1024:.1f} KB) · "
          f"{st['elapsed']:.1f} sn")
    return 0


if __name__ == "__main__":
    sys.exit(main())

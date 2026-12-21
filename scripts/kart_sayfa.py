#!/usr/bin/env python3
"""KOVAN — kart→sayfa yan dosyası üretici (sadece stdlib; GPU/torch/numpy GEREKMEZ).

Kart metnine ve cards.npy'ye dokunmadan her graf varlık adı için kitap:sayfa önerilerini toplar:

  outputs/logs/graph_edges_clean.jsonl    fiziksel satır sırası = edge_idx
  index/edge_pages.tsv                    kanit_sayfa.py çıktısı: edge_idx, book, page, match_len
  outputs/logs/graph_entities_clean.jsonl görünen ad + tip için (opsiyonel; yoksa kenar uçları kullanılır)
→ index/fact_cards/cards.pages.tsv

Biçim (TSV, UTF-8, 1 başlık satırı):
  name<TAB>type<TAB>pages
  pages = kitap:s.N,kitap:s.N,...      (virgülle; aynı (kitap, sayfa) tekrarı yok)

Kurallar:
- Adlar kanit_sayfa.py'deki Türkçe-duyarlı `fold` ile eşlenir (`Uçak == ucak == UÇAK`); satır başına
  tek anahtar (fold) vardır. `name` en sık görünen varyanttır (eşitlikte diakritikli, sonra alfabetik),
  `type` en sık tiptir. Okuyucu (space_explore.py card) `fold(kart adı)` ile arar.
- Bir (kitap, sayfa) çifti, o varlık `from`/`to` ucu olan ve edge_pages.tsv'de sayfası bulunan her
  kenar için 1 oy alır (self-loop tek oy). Sıralama: oy sayısı azalan, toplam match_len azalan,
  kitap adı ve sayfa artan.
- En iyi en fazla 6 çift (DEFAULT_MAX_PAIRS); `pages` hücresi en fazla 220 karakter (DEFAULT_MAX_CHARS).
- En az bir sayfa çifti olan adlar yazılır; sayfası bulunamayan adlar satır almaz.

Kullanım:
  python kart_sayfa.py <space_kökü>
"""
import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kanit_sayfa import fold  # noqa: E402  (Türkçe-duyarlı normalizasyon aynı kalsın)

TSV_HEADER = "name\ttype\tpages"
DEFAULT_MAX_PAIRS = 6
DEFAULT_MAX_CHARS = 220


def _clean(s):
    return " ".join((s or "").replace("\t", " ").split())


def _choose(counter):
    """En sık varyant; eşitlikte diakritikli (Türkçe) olan, sonra alfabetik."""
    if not counter:
        return ""
    return sorted(counter.items(),
                  key=lambda x: (-x[1], -sum(1 for ch in x[0] if ord(ch) > 127), x[0]))[0][0]


def load_edge_pages(path):
    """index/edge_pages.tsv → {edge_idx: (book, page, match_len)}; yalnız sayfası (>0) olan satırlar."""
    out = {}
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"edge_pages.tsv bulunamadı: {p}")
    with open(p, encoding="utf-8", errors="replace") as f:
        f.readline()  # başlık: edge_idx\tbook\tpage\tmatch_len
        for line in f:
            parts = line.rstrip("\r\n").split("\t")
            if len(parts) < 3:
                continue
            try:
                ei = int(parts[0])
                page = int(parts[2]) if parts[2].strip() else 0
                k = int(parts[3]) if len(parts) > 3 and parts[3].strip() else 0
            except ValueError:
                continue
            book = _clean(parts[1])
            if page <= 0 or not book:
                continue
            out[ei] = (book, page, k)
    return out


def format_pages(pairs):
    """[(kitap, sayfa)] → 'kitap:s.N,kitap:s.N,...'."""
    return ",".join(f"{b}:s.{p}" for b, p in pairs)


def build_card_pages(space, edges_path=None, edge_pages_path=None, out_path=None,
                     max_pairs=DEFAULT_MAX_PAIRS, max_chars=DEFAULT_MAX_CHARS):
    """cards.pages.tsv yaz; özet sözlüğü döndür."""
    t0 = time.time()
    space = Path(space)
    edges_path = Path(edges_path) if edges_path is not None else space / "outputs" / "logs" / "graph_edges_clean.jsonl"
    edge_pages_path = (Path(edge_pages_path) if edge_pages_path is not None
                       else space / "index" / "edge_pages.tsv")
    out_path = (Path(out_path) if out_path is not None
                else space / "index" / "fact_cards" / "cards.pages.tsv")
    if not edges_path.is_file():
        raise FileNotFoundError(f"kenar dosyası bulunamadı: {edges_path}")
    if not edge_pages_path.is_file():
        raise FileNotFoundError(f"edge_pages.tsv bulunamadı (önce kanit_sayfa.py): {edge_pages_path}")
    ep = load_edge_pages(edge_pages_path)

    # 1) varlık adları / tipleri (entity_index ile aynı görünen-ad kuralı)
    ents_path = space / "outputs" / "logs" / "graph_entities_clean.jsonl"
    names, types = defaultdict(Counter), defaultdict(Counter)
    if ents_path.is_file():
        with open(ents_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if not isinstance(r, dict):
                    continue
                nm = _clean(r.get("name"))
                if not nm:
                    continue
                k = fold(nm)
                names[k][nm] += 1
                types[k][_clean(r.get("type")) or "?"] += 1

    # 2) kenarları fiziksel satır sırasıyla (edge_idx) gez; sayfalı kenarlardan uçlara oy ver
    votes = defaultdict(Counter)      # fold(ad) -> Counter{(kitap, sayfa): oy}
    ml_sum = defaultdict(Counter)     # fold(ad) -> Counter{(kitap, sayfa): toplam match_len}
    edges = paged = 0
    with open(edges_path, encoding="utf-8", errors="replace") as f:
        for edge_idx, line in enumerate(f):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            if not isinstance(r, dict):
                continue
            edges += 1
            fr, to = _clean(r.get("from")), _clean(r.get("to"))
            for nm in (fr, to):          # entity kaydı olmayan uçlar için de ad/tip sözlüğü
                if nm and fold(nm) not in names:
                    names[fold(nm)][nm] = 1
            hit = ep.get(edge_idx)
            if hit is None:
                continue
            paged += 1
            book, page, klen = hit
            keys = []
            if fr:
                keys.append(fold(fr))
            if to and fold(to) not in keys:      # self-loop tek oy
                keys.append(fold(to))
            for kk in keys:
                votes[kk][(book, page)] += 1
                ml_sum[kk][(book, page)] += max(1, klen)

    # 3) satırlar: en iyi çiftler (oy, match_len), en fazla max_pairs / max_chars
    lines = [TSV_HEADER]
    pair_hist = Counter()
    row_keys = set()
    total_pairs = 0
    for k in sorted(votes):
        ranked = sorted(votes[k].items(),
                        key=lambda kv: (-kv[1], -ml_sum[k].get(kv[0], 0), kv[0][0], kv[0][1]))
        chosen, plen = [], 0
        for (book, page), _cnt in ranked:
            if len(chosen) >= max_pairs:
                break
            s = f"{book}:s.{page}"
            add = len(s) + (1 if chosen else 0)
            if chosen and plen + add > max_chars:
                break
            chosen.append((book, page))
            plen += add
        if not chosen:
            continue
        nm = _choose(names.get(k, Counter()))
        typ = _choose(types.get(k, Counter())) or "?"
        lines.append(f"{_clean(nm)}\t{_clean(typ)}\t{format_pages(chosen)}")
        row_keys.add(k)
        pair_hist[len(chosen)] += 1
        total_pairs += len(chosen)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_name(out_path.name + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(out_path)

    # 4) kart kapsaması (cards.jsonl varsa; salt okunur)
    cards_path = space / "index" / "fact_cards" / "cards.jsonl"
    cards_total = cards_with_pages = 0
    if cards_path.is_file():
        with open(cards_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    c = json.loads(line)
                except Exception:
                    continue
                cards_total += 1
                if fold(_clean(c.get("name"))) in row_keys:
                    cards_with_pages += 1

    return {
        "edges": edges,
        "paged_edges": paged,
        "entities": len(names),
        "rows": len(row_keys),
        "pairs": total_pairs,
        "pairs_hist": dict(sorted(pair_hist.items())),
        "max_pairs": max_pairs,
        "max_chars": max_chars,
        "cards_total": cards_total,
        "cards_with_pages": cards_with_pages,
        "out_path": str(out_path),
        "bytes": out_path.stat().st_size if out_path.exists() else 0,
        "elapsed": time.time() - t0,
    }


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(
        prog="kart_sayfa.py",
        description="Graf kenarları + edge_pages.tsv'den kart başına sayfa önerileri üretir "
                    "(index/fact_cards/cards.pages.tsv; stdlib, GPU'suz).")
    ap.add_argument("space", help="space kök klasörü (outputs/logs ve index/ bu klasörde)")
    args = ap.parse_args(argv)
    space = Path(args.space).expanduser().resolve()
    if not space.is_dir():
        sys.stderr.write(f"hata: space klasörü bulunamadı: {space}\n")
        return 2
    try:
        st = build_card_pages(space)
    except FileNotFoundError as e:
        sys.stderr.write(f"hata: {e}\n")
        return 1
    n = max(1, st["entities"])
    print(f"kenar: {st['edges']:,} · sayfalı kenar (edge_pages): {st['paged_edges']:,} · "
          f"varlık adı: {st['entities']:,}".replace(",", "."))
    print(f"sayfası bulunan ad (satır): {st['rows']:,} (%{st['rows'] / n * 100:.1f}) · "
          f"toplam çift: {st['pairs']:,} · çift/ad oranı {st['pairs'] / max(1, st['rows']):.2f}".replace(",", "."))
    if st["cards_total"]:
        print(f"kart: {st['cards_total']:,} · sayfası bulunan kart: {st['cards_with_pages']:,} "
              f"(%{st['cards_with_pages'] / max(1, st['cards_total']) * 100:.1f})".replace(",", "."))
    print("çift sayısı dağılımı: " + ", ".join(f"{k}:{v:,}".replace(",", ".") for k, v in st["pairs_hist"].items()))
    out = Path(st["out_path"])
    rel = out.relative_to(space).as_posix() if str(out).startswith(str(space)) else str(out)
    print(f"yazıldı: {rel} ({st['bytes'] / 1024:.1f} KB; en fazla {st['max_pairs']} çift / {st['max_chars']} kar) · "
          f"{st['elapsed']:.1f} sn")
    return 0


if __name__ == "__main__":
    sys.exit(main())

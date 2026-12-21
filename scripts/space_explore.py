#!/usr/bin/env python3
"""KOVAN — space gezgini (sadece stdlib; GPU/torch/numpy GEREKMEZ).

Bir KOVAN space klasörünün içinde context'i doldurmadan gezilmek için komut satırı aracı:

  overview                                space özeti (manifest.json yoksa anlık hesaplar)
  books                                   kitap listesi: slug, chunk, sayfa, md KB, PDF
  toc <kitap> [--page N]                  kitabın başlıkları (index/toc.jsonl)
  search "<sorgu>" [--k 5]                lexical BM25 araması (_all.meta.jsonl; Türkçe-duyarlı)
  card "<ad>"                             fact-card arama (cards.jsonl; en fazla 3 kart; cards.pages.tsv varsa sayfa önerisi)
  entity "<ad>"                           graf varlığı + ilişkileri (en fazla 10 ilişki; index/edge_pages.tsv varsa kanıt sayfası da)
  read <kitap> <sayfa>                    sayfanın chunk metni (p0 <= sayfa <= p1)
  stats                                   dosya bazlı sayımlar

Kullanım:
  python space_explore.py <space_kökü> <komut> [seçenekler]

Her komut sonunda `[~N token]` tahmini basar (len(text)//4). `--max-tokens N`
(varsayılan 1200) çıktıyı kesin olarak kırpar ve `[kırpıldı]` notu düşer.
Hatalı argüman → anlaşılır kullanım mesajı + çıkış kodu 2.
"""
import argparse
import json
import math
import re
import sys
import time
import unicodedata
from pathlib import Path

DEFAULT_MAX_TOKENS = 1200
K1, B = 1.5, 0.75              # BM25 parametreleri
CONTEXT_CHARS = 300            # search sonuç bağlamı (~300 kar)
MAX_CARD_CHARS = 1100          # tek kart metni üst sınırı
CARD_PAGE_LINE_CHARS = 160     # kart altındaki "sayfa: ..." satırı üst sınırı (cards.pages.tsv varsa)
MAX_ENTITY_CHARS = 160         # varlık açıklaması üst sınırı
MAX_EVIDENCE_CHARS = 110       # ilişki kanıtı üst sınırı

USAGE = """python space_explore.py <space_kökü> <komut> [seçenekler]

komutlar:
  overview                              space özeti (manifest.json yoksa hesaplar)
  books                                 kitap listesi (chunk, sayfa, md KB, PDF)
  toc <kitap> [--page N]                kitabın başlıkları (index/toc.jsonl)
  search "<sorgu>" [--k N]              lexical BM25 araması (_all.meta.jsonl; GPU'suz)
  card "<ad>"                           fact-card arama (cards.jsonl; en fazla 3; sayfa önerisi)
  entity "<ad>"                         graf varlığı + ilişkileri (en fazla 10)
  read <kitap> <sayfa>                  sayfanın chunk metni (p0<=sayfa<=p1)
  stats                                 dosya bazlı sayımlar

seçenekler:
  --max-tokens N   çıktı bütçesi (varsayılan 1200; kaba tahmin 4 kar = 1 token)
  -h, --help       yardım
"""


# --------------------------------------------------------------------------- #
# Türkçe-duyarlı katlama + tokenizasyon
# --------------------------------------------------------------------------- #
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
TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


def fold(s):
    """Türkçe-duyarlı katlama: İ/I/ı/i → i, diakritikler sadeleşir (ucak == Uçak)."""
    return (s or "").casefold().translate(FOLD_TABLE)


def clean_text(s):
    return re.sub(r"\s+", " ", (s or "").replace("\t", " ")).strip()


def cut(s, n):
    s = clean_text(s)
    if n <= 0 or len(s) <= n:
        return s
    return s[: n - 1].rstrip() + "…"


def fmt_n(n):
    return f"{n:,}".replace(",", ".")


# --------------------------------------------------------------------------- #
# Token bütçesi
# --------------------------------------------------------------------------- #
def finish(text, max_tokens):
    """Çıktıyı max_tokens*4 karaktere kırpar, [kırpıldı] notu düşer, [~N token] basar."""
    text = (text or "").rstrip("\n")
    limit = max(1, int(max_tokens)) * 4
    if len(text) > limit:
        note = f"\n... [kırpıldı — --max-tokens {max_tokens} (daha fazlası için artırın)]"
        cut_at = limit - len(note)
        if cut_at > 40:
            body = text[:cut_at]
            nl = body.rfind("\n")
            if nl > cut_at * 0.6:
                body = body[:nl]
            text = body.rstrip() + note
        else:
            short = " [kırpıldı]"
            text = text[: max(0, limit - len(short))].rstrip() + short
        if len(text) > limit:
            text = text[:limit]
    est = len(text) // 4
    sys.stdout.write(text + f"\n[~{est} token]\n")


# --------------------------------------------------------------------------- #
# Space dosya yardımcıları (tüm yollar space argümanına göredir)
# --------------------------------------------------------------------------- #
def meta_files(space):
    vec = space / "index" / "vector"
    allm = vec / "_all.meta.jsonl"
    if allm.exists():
        return [allm]
    return sorted(vec.glob("*.meta.jsonl")) if vec.exists() else []


def count_lines(path):
    if not path.exists():
        return 0
    n = 0
    with open(path, "rb") as f:
        for ln in f:
            if ln.strip():
                n += 1
    return n


def dir_size(path):
    if not path.exists():
        return 0
    total = 0
    for f in path.rglob("*"):
        try:
            if f.is_file():
                total += f.stat().st_size
        except OSError:
            pass
    return total


def mb(n):
    return round(n / 1048576, 1)


def load_manifest(space):
    p = space / "manifest.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def all_book_slugs(space):
    """Bilinen kitap adları: manifest → meta → cleaned klasörleri."""
    man = load_manifest(space)
    if man and isinstance(man.get("books"), list) and man["books"]:
        return sorted({b.get("slug") for b in man["books"] if isinstance(b, dict) and b.get("slug")})
    slugs = set()
    for mf in meta_files(space):
        with open(mf, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if r.get("book"):
                    slugs.add(r["book"])
    cleaned = space / "cleaned"
    if cleaned.exists():
        for d in cleaned.iterdir():
            if d.is_dir() and (d / f"{d.name}.md").exists():
                slugs.add(d.name)
    return sorted(slugs)


def resolve_book(name, slugs):
    """Tam ad → fold eşleşmesi → tekil substring. Bulunamazsa (None, öneri listesi)."""
    if name in slugs:
        return name, []
    n = fold((name or "").strip())
    if not n:
        return None, slugs[:10]
    exact = [s for s in slugs if fold(s) == n]
    if len(exact) == 1:
        return exact[0], []
    sub = [s for s in slugs if n in fold(s)]
    if len(sub) == 1:
        return sub[0], []
    if len(sub) > 1:
        return None, sub[:10]
    # yakın öneriler: ortak önek/kelime
    near = sorted(slugs, key=lambda s: (-len(set(n.split("-")) & set(fold(s).split("-"))), s))[:5]
    return None, near


def collect_books(space):
    """manifest yoksa: meta + cleaned + raw'tan kitap tablosunu hesapla."""
    info = {}
    for mf in meta_files(space):
        with open(mf, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                slug = (r.get("book") or "").strip()
                if not slug:
                    continue
                b = info.setdefault(slug, {"slug": slug, "chunks": 0, "pages": 0})
                b["chunks"] += 1
                p1 = r.get("p1") or 0
                if isinstance(p1, int) and p1 > b["pages"]:
                    b["pages"] = p1
    cleaned = space / "cleaned"
    if cleaned.exists():
        for d in cleaned.iterdir():
            if d.is_dir() and (d / f"{d.name}.md").exists():
                info.setdefault(d.name, {"slug": d.name, "chunks": 0, "pages": 0})
    raw = space / "sources" / "raw"
    ent_by_book = {}
    ents_path = space / "outputs" / "logs" / "graph_entities_clean.jsonl"
    if ents_path.exists():
        with open(ents_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                fb = (r.get("file") or "").strip()
                if fb:
                    ent_by_book[fb] = ent_by_book.get(fb, 0) + 1
                    info.setdefault(fb, {"slug": fb, "chunks": 0, "pages": 0})
    books = []
    for slug in sorted(info):
        md = cleaned / slug / f"{slug}.md"
        b = info[slug]
        b["md_bytes"] = md.stat().st_size if md.exists() else 0
        b["has_raw_pdf"] = (raw / f"{slug}.pdf").exists()
        b["entities"] = ent_by_book.get(slug, 0)
        books.append(b)
    return books


def page_tag(r):
    p0, p1 = r.get("p0") or 0, r.get("p1") or 0
    if not p0 and not p1:
        return "s.0 (sayfa yok)"
    if not p1 or p1 == p0:
        return f"s.{p0}"
    return f"s.{p0}-{p1}"


# --------------------------------------------------------------------------- #
# Komut: overview
# --------------------------------------------------------------------------- #
def cmd_overview(space, budget):
    man = load_manifest(space)
    if man and man.get("counts"):
        counts = man["counts"]
        sizes = man.get("sizes_mb") or {}
        title = man.get("title") or ""
        slug = man.get("slug") or space.name
        gen, genby = man.get("generated_at", "?"), man.get("generator", "?")
        notes = man.get("notes") or []
        books = man.get("books") or []
        missing = False
    else:
        missing = True
        title, slug, gen, genby, notes = "", space.name, "?", "(manifest yok)", []
        rows = collect_books(space)
        counts = {
            "books": len(rows),
            "chunks": sum(count_lines(m) for m in meta_files(space)),
            "entities": count_lines(space / "outputs" / "logs" / "graph_entities_clean.jsonl"),
            "relations": count_lines(space / "outputs" / "logs" / "graph_edges_clean.jsonl"),
            "cards": count_lines(space / "index" / "fact_cards" / "cards.jsonl"),
        }
        sizes = {k: mb(dir_size(space / k)) for k in ("sources", "cleaned", "index", "outputs")}
        books = rows
    raw_dir = space / "sources" / "raw"
    n_pdf = len(list(raw_dir.glob("*.pdf"))) if raw_dir.exists() else 0
    n_books = counts.get("books", 0)
    with_pages = sum(1 for b in books if (b.get("pages") or 0) > 0)
    toc_file = space / "index" / "toc.jsonl"
    toc_note = ""
    if toc_file.exists():
        toc_rows = count_lines(toc_file)
        toc_note = f"{fmt_n(toc_rows)} satır"
    cards_pages_var = (space / "index" / "fact_cards" / "cards.pages.tsv").exists()
    cards_layer_note = "sayfa önerileri cards.pages.tsv" if cards_pages_var else "sayfa referansı yok, kitap adı var"
    lines = [
        f"KOVAN space: {slug}" + (f" — {title}" if title else ""),
        f"format {man.get('format_version', 'kovan-space/1') if man else 'kovan-space/1'} · üretim {gen} · {genby}"
        + ("  (manifest.json yok — sayılar anlık hesaplandı; paket için: python space_pack.py <space>)" if missing else ""),
        f"sayılar: {fmt_n(n_books)} kitap · {fmt_n(counts.get('chunks', 0))} chunk · "
        f"{fmt_n(counts.get('entities', 0))} varlık · {fmt_n(counts.get('relations', 0))} ilişki · "
        f"{fmt_n(counts.get('cards', 0))} kart",
        f"boyut MB: sources {sizes.get('sources', '?')} · cleaned {sizes.get('cleaned', '?')} · "
        f"index {sizes.get('index', '?')} · outputs {sizes.get('outputs', '?')}",
        "katmanlar:",
        f"  metin   cleaned/<kitap>/<kitap>.md          ({with_pages}/{n_books} kitapta sayfa işareti <!-- s.N -->)",
        f"  vector  index/vector/_all.*                ({fmt_n(counts.get('chunks', 0))} chunk {{book,p0,p1,text}}; .npy = GPU'lu arama)",
        f"  graph   outputs/logs/graph_*_clean.jsonl   ({fmt_n(counts.get('entities', 0))} varlık, {fmt_n(counts.get('relations', 0))} ilişki; kanıt metinli)",
        f"  cards   index/fact_cards/cards.*           ({fmt_n(counts.get('cards', 0))} kart; {cards_layer_note})",
        f"  ham     sources/raw/*.pdf                  ({n_pdf} PDF)",
        "paket: manifest.json · SPACE_GUIDE.md · index/space_map.json · index/toc.jsonl · index/entity_index.tsv"
        + (f" · toc: {toc_note}" if toc_note else ""),
    ]
    if notes:
        lines.append("notlar:")
        for n in notes:
            lines.append(f"  - {n}")
    lines += [
        "komutlar (her biri --max-tokens N, varsayılan 1200; sonunda [~N token]):",
        "  books · toc <kitap> [--page N] · search \"sorgu\" [--k 5] · card \"ad\" · entity \"ad\" · read <kitap> <sayfa> · stats",
        "akış: önce overview → sonra search → sonra card/entity/read. Büyük jsonl'leri doğrudan okuma.",
    ]
    finish("\n".join(lines), budget)
    return 0


# --------------------------------------------------------------------------- #
# Komut: books
# --------------------------------------------------------------------------- #
def cmd_books(space, budget):
    man = load_manifest(space)
    if man and isinstance(man.get("books"), list) and man["books"]:
        books = [dict(b) for b in man["books"]]
        src = "manifest.json"
    else:
        books = collect_books(space)
        src = "anlık hesap (manifest.json yok)"
    books.sort(key=lambda b: (-(b.get("chunks") or 0), b.get("slug") or ""))
    lines = [f"{len(books)} kitap ({src}; chunk'a göre azalan):",
             f"  {'kitap':<46} {'chunk':>6} {'sayfa':>5} {'md_KB':>6} {'PDF':>3} {'varlık':>7}"]
    tot_c = tot_e = 0
    for b in books:
        slug = b.get("slug") or "?"
        c, e = b.get("chunks") or 0, b.get("entities") or 0
        tot_c += c
        tot_e += e
        lines.append(f"  {slug[:46]:<46} {c:>6} {b.get('pages') or 0:>5} "
                     f"{(b.get('md_bytes') or 0) // 1024:>6} {'var' if b.get('has_raw_pdf') else '-':>3} {e:>7}")
    lines.append(f"  {'TOPLAM':<46} {tot_c:>6} {'':>5} {'':>6} {'':>3} {tot_e:>7}")
    lines.append("sayfa = chunk p1 maksimumu (0 → sayfa işareti yok).")
    finish("\n".join(lines), budget)
    return 0


# --------------------------------------------------------------------------- #
# Komut: toc
# --------------------------------------------------------------------------- #
def cmd_toc(space, book_arg, page_filter, budget):
    toc_path = space / "index" / "toc.jsonl"
    if not toc_path.exists():
        sys.stderr.write("hata: index/toc.jsonl yok — önce: python space_pack.py <space>\n")
        return 1
    rows = []
    with open(toc_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            rows.append(d)
    slugs = all_book_slugs(space)
    if not slugs:
        slugs = sorted({d.get("book") for d in rows if d.get("book")})
    book, suggest = resolve_book(book_arg, slugs)
    if not book:
        msg = f"hata: kitap bulunamadı: '{book_arg}'."
        if suggest:
            msg += "\nbenzer/örnek kitaplar: " + ", ".join(suggest)
        msg += "\nkullanım: python space_explore.py <space> toc <kitap> [--page N]  (kitap listesi: books)"
        sys.stderr.write(msg + "\n")
        return 2
    mine = [d for d in rows if d.get("book") == book]
    if page_filter is not None:
        mine = [d for d in mine if (d.get("page") or 0) == page_filter]
    if not mine:
        if not any(d.get("book") == book for d in rows):
            txt = (f"'{book}' için toc.jsonl'da başlık yok (cleaned md'de # / ## / ### başlığı bulunmamış).\n"
                   f"bunun yerine: search \"sorgu\" · card \"ad\" · read {book} <sayfa>")
        else:
            pages = sorted({d.get("page") or 0 for d in rows if d.get("book") == book})
            txt = (f"'{book}' s.{page_filter} için başlık yok. "
                   f"(toc.jsonl'daki sayfalar: {', '.join('s.' + str(p) for p in pages[:20])}"
                   f"{' …' if len(pages) > 20 else ''})")
        finish(txt, budget)
        return 0
    mine.sort(key=lambda d: (d.get("page") or 0, d.get("level") or 0))
    pages = {d.get("page") or 0 for d in mine}
    if pages == {0}:
        head = f"{book} → {len(mine)} başlık (toc.jsonl; sayfa işareti yok → page=0)"
    else:
        head = f"{book} → {len(mine)} başlık (toc.jsonl)"
    if page_filter is not None:
        head += f" [s.{page_filter} süzgeci]"
    lines = [head]
    for d in mine:
        lvl = int(d.get("level") or 1)
        lines.append(f"  s.{d.get('page') or 0:<4} {'#' * lvl:<3} {clean_text(d.get('title') or '')}")
    if len(rows) and sum(1 for d in rows if d.get("book") == book) == 1 and len(mine) == 1 and page_filter is None:
        lines.append("not: bu kitapta yalnız belge başlığı var (bölüm başlığı yok); arama için search, metin için read kullan.")
    finish("\n".join(lines), budget)
    return 0


# --------------------------------------------------------------------------- #
# Komut: search (lexical BM25; _all.meta.jsonl)
# --------------------------------------------------------------------------- #
def make_context(orig, qset, width=CONTEXT_CHARS):
    """Sorgu terimlerinden birinin geçtiği yerden ~width kar pencere (orijinal metinden)."""
    folded = fold(orig)
    pos = 0
    for m in TOKEN_RE.finditer(folded):
        if m.group(0) in qset:
            pos = int(m.start() * len(orig) / max(1, len(folded)))
            break
    start = max(0, pos - 70)
    end = min(len(orig), start + width)
    if end - start < width:
        start = max(0, end - width)
    piece = re.sub(r"\s+", " ", orig[start:end]).strip()
    return ("…" if start > 0 else "") + piece + ("…" if end < len(orig) else "")


def cmd_search(space, query, k, budget):
    t0 = time.time()
    mfs = meta_files(space)
    if not mfs:
        sys.stderr.write("hata: vektör meta dosyası yok (index/vector/_all.meta.jsonl) — arama yapılamaz.\n")
        return 1
    if k < 1:
        sys.stderr.write("hata: --k en az 1 olmalı.\n")
        return 2
    qterms = []
    for t in TOKEN_RE.findall(fold(query)):
        if t not in qterms and (len(t) >= 2 or len(TOKEN_RE.findall(fold(query))) == 1):
            qterms.append(t)
    if not qterms:
        sys.stderr.write("hata: sorguda aranabilir terim yok. kullanım: python space_explore.py <space> search \"sorgu\" [--k 5]\n")
        return 2
    qset = set(qterms)
    N = 0
    total_len = 0
    df = {t: 0 for t in qterms}
    matched = []
    for mf in mfs:
        with open(mf, encoding="utf-8", errors="replace") as f:
            for idx, line in enumerate(f):
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                N += 1
                toks = TOKEN_RE.findall(fold(r.get("text") or ""))
                dl = len(toks)
                total_len += dl
                hits = {}
                for tok in toks:
                    if tok in qset:
                        hits[tok] = hits.get(tok, 0) + 1
                if hits:
                    for t in hits:
                        df[t] += 1
                    matched.append((idx, dl, hits, r))
    avgdl = total_len / max(1, N)
    scored = []
    for idx, dl, hits, r in matched:
        sc = 0.0
        for t, tf in hits.items():
            if df[t] <= 0:
                continue
            idf = math.log(1.0 + (N - df[t] + 0.5) / (df[t] + 0.5))
            sc += idf * (tf * (K1 + 1.0)) / (tf + K1 * (1.0 - B + B * dl / avgdl))
        scored.append((sc, idx, r))
    scored.sort(key=lambda x: (-x[0], x[1]))
    elapsed = time.time() - t0
    term_str = ", ".join(f"{t} (df {fmt_n(df[t])})" for t in qterms)
    head = (f"sorgu: \"{clean_text(query)}\" · {fmt_n(N)} chunk · terimler: {term_str} · "
            f"{fmt_n(len(matched))} eşleşme · {elapsed:.2f} sn")
    top = scored[:k]
    lines = [head]
    if not top:
        lines += [
            "Bulunamadı: sorgudaki terimlerin hiçbiri chunk metinlerinde geçmiyor (lexical arama).",
            "Öneriler:",
            "  - chunk metinleri ağırlıklı İngilizcedir; özgün/İngilizce terimi deneyin (ör. \"flight control\", \"phugoid\").",
            "  - Türkçe kavram adları için: card \"<ad>\" veya entity \"<ad>\" (kart/graf katmanı Türkçe özet içerir).",
            "  - daha kısa bir kök/tek kelime deneyin; --k 10 ile daha çok sonuç isteyin.",
        ]
        finish("\n".join(lines), budget)
        return 0
    missing = [t for t in qterms if df[t] == 0]
    if missing:
        lines.append(f"not: eşleşmeyen terim(ler): {', '.join(missing)} (df 0)")
    for rank, (sc, _idx, r) in enumerate(top, 1):
        book = r.get("book") or "?"
        lines.append(f"{rank}. [{sc:.2f}] {book} {page_tag(r)}")
        lines.append(f"   {make_context(r.get('text') or '', qset)}")
    if len(matched) > len(top):
        lines.append(f"(ilk {len(top)} / {fmt_n(len(matched))} eşleşme; --k N ile artırın)")
    lines.append("atıf: [K: kitap, s.X] — sayfa yoksa [K: kitap]; tam metin için: read <kitap> <sayfa>")
    finish("\n".join(lines), budget)
    return 0


# --------------------------------------------------------------------------- #
# Komut: card (cards.jsonl + opsiyonel cards.pages.tsv)
# --------------------------------------------------------------------------- #
def load_card_pages(space):
    """index/fact_cards/cards.pages.tsv varsa {fold(ad): [(kitap, sayfa), ...]}; yoksa {} → eski çıktı."""
    p = space / "index" / "fact_cards" / "cards.pages.tsv"
    if not p.is_file():
        return {}
    out = {}
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            f.readline()  # başlık: name\ttype\tpages
            for line in f:
                parts = line.rstrip("\r\n").split("\t")
                if len(parts) < 3:
                    continue
                key = fold(parts[0].strip())
                if not key:
                    continue
                pairs = []
                for item in parts[2].split(","):
                    item = item.strip()
                    if not item:
                        continue
                    book, sep, pg = item.rpartition(":s.")
                    if not sep:
                        book, sep, pg = item.rpartition(":")
                        if not sep:
                            continue
                    try:
                        page = int(pg)
                    except ValueError:
                        continue
                    if book and page > 0 and (book, page) not in pairs:
                        pairs.append((book, page))
                if pairs:
                    out[key] = pairs
    except OSError:
        return {}
    return out


def format_card_pages(pairs, max_len=CARD_PAGE_LINE_CHARS):
    """[(kitap, sayfa)] → 'sayfa: kitap s.N, s.M · kitap2 s.K' (kitap sırası korunur; max_len'e kırpılır)."""
    groups, order = {}, []
    for book, page in pairs:
        if book not in groups:
            groups[book] = []
            order.append(book)
        if page not in groups[book]:
            groups[book].append(page)
    s = " · ".join(f"{b} " + ", ".join(f"s.{p}" for p in groups[b]) for b in order)
    if max_len and len(s) > max_len:
        s = s[: max_len - 1].rstrip() + "…"
    return "sayfa: " + s


def cmd_card(space, name, budget):
    t0 = time.time()
    p = space / "index" / "fact_cards" / "cards.jsonl"
    if not p.exists():
        sys.stderr.write(f"hata: kart dosyası yok: {p}\n")
        return 1
    needle = fold(clean_text(name))
    if not needle:
        sys.stderr.write("hata: kart adı boş olamaz. kullanım: python space_explore.py <space> card \"<ad>\"\n")
        return 2
    raw = p.read_text(encoding="utf-8", errors="replace")
    folded_lines = fold(raw).splitlines()
    raw_lines = raw.splitlines()
    matches = []
    for fl, line in zip(folded_lines, raw_lines):
        if needle not in fl:
            continue
        try:
            c = json.loads(line)
        except Exception:
            continue
        fn = fold(c.get("name") or "")
        if needle not in fn:
            continue
        grp = 0 if fn == needle else (1 if fn.startswith(needle) else 2)
        matches.append((grp, -(c.get("deg") or 0), len(fn), c.get("name") or "", c))
    matches.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
    elapsed = time.time() - t0
    if not matches:
        finish(f"\"{clean_text(name)}\" için kart bulunamadı ({elapsed:.2f} sn).\n"
               f"Öneriler: daha kısa bir kök deneyin; graf varlıkları için: entity \"{clean_text(name)}\" · "
               f"metin araması için: search \"{clean_text(name)}\"", budget)
        return 0
    top = matches[:3]
    card_pages = load_card_pages(space)      # yoksa {} → çıktı eski davranışla birebir aynı
    reserve = CARD_PAGE_LINE_CHARS + 6 if card_pages else 0
    per_text = max(200, min(MAX_CARD_CHARS, (budget * 4) // len(top) - 260 - reserve))
    lines = [f"\"{clean_text(name)}\" → {len(matches)} kart (en iyi {len(top)} gösteriliyor; {elapsed:.2f} sn):"]
    for i, (_g, _nd, _l, _nm, c) in enumerate(top, 1):
        lines.append(f"[{i}] {clean_text(c.get('name'))} · {clean_text(c.get('type'))} · deg {c.get('deg', 0)} · "
                     f"{clean_text(c.get('books')) or '-'}")
        full = clean_text(c.get("text"))
        if len(full) > per_text:
            lines.append("    " + full[: per_text - 1].rstrip() + f"… (+{len(full) - per_text + 1} kar)")
        else:
            lines.append("    " + full)
        pairs = card_pages.get(fold(clean_text(c.get("name")))) if card_pages else None
        if pairs:
            lines.append("    " + format_card_pages(pairs))
    if card_pages:
        lines.append("not: sayfa önerileri kanıt→sayfa eşlemesinden (cards.pages.tsv; en sık sayfa önce); "
                     "tam metin için read <kitap> <sayfa>.")
    else:
        lines.append("not: kartlarda sayfa referansı yoktur (kitap adı var); sayfa için search → read <kitap> <sayfa>.")
    finish("\n".join(lines), budget)
    return 0


# --------------------------------------------------------------------------- #
# Komut: entity (graf varlıkları + ilişkiler)
# --------------------------------------------------------------------------- #
def load_edge_pages(space):
    """index/edge_pages.tsv (kanit_sayfa.py) varsa {edge_idx: sayfa}; yoksa {} → eski çıktı."""
    p = space / "index" / "edge_pages.tsv"
    if not p.is_file():
        return {}
    out = {}
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            f.readline()  # başlık: edge_idx\tbook\tpage\tmatch_len
            for line in f:
                parts = line.rstrip("\r\n").split("\t")
                if len(parts) < 3:
                    continue
                try:
                    ei = int(parts[0])
                    pg = int(parts[2]) if parts[2].strip() else 0
                except ValueError:
                    continue
                if pg > 0:
                    out[ei] = pg
    except OSError:
        return {}
    return out


def cmd_entity(space, name, budget):
    t0 = time.time()
    logs = space / "outputs" / "logs"
    ents_path = logs / "graph_entities_clean.jsonl"
    edges_path = logs / "graph_edges_clean.jsonl"
    if not ents_path.exists() and not edges_path.exists():
        sys.stderr.write("hata: graf dosyaları yok (outputs/logs/graph_entities_clean.jsonl / graph_edges_clean.jsonl).\n")
        return 1
    needle = fold(clean_text(name))
    if not needle:
        sys.stderr.write("hata: varlık adı boş olamaz. kullanım: python space_explore.py <space> entity \"<ad>\"\n")
        return 2

    ents, exact_names = [], set()
    if ents_path.exists():
        raw = ents_path.read_text(encoding="utf-8", errors="replace")
        for fl, line in zip(fold(raw).splitlines(), raw.splitlines()):
            if needle not in fl:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            nm = clean_text(r.get("name"))
            fn = fold(nm)
            if needle not in fn:
                continue
            if fn == needle:
                exact_names.add(fn)
            grp = 0 if fn == needle else (1 if fn.startswith(needle) else 2)
            ents.append((grp, len(fn), -sum(1 for ch in nm if ord(ch) > 127), fn, nm,
                         clean_text(r.get("file")), clean_text(r.get("type")) or "?", clean_text(r.get("desc"))))
    ents.sort(key=lambda x: (x[0], x[1], x[2], x[4], x[5]))
    seen, uniq = set(), []
    for e in ents:
        key = (e[3], e[5])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(e)
    exact = bool(exact_names)

    edges, edge_total = [], 0
    edge_pages = load_edge_pages(space)
    if edges_path.exists():
        raw = edges_path.read_text(encoding="utf-8", errors="replace")
        # edge_idx = graph_edges_clean.jsonl'daki 0-tabanlı fiziksel satır sırası (kanit_sayfa.py ile aynı)
        for edge_idx, (fl, line) in enumerate(zip(fold(raw).split("\n"), raw.split("\n"))):
            if needle not in fl or not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            if not isinstance(r, dict):
                continue
            fr, to = fold(clean_text(r.get("from"))), fold(clean_text(r.get("to")))
            if exact:
                hit = fr in exact_names or to in exact_names
            else:
                hit = needle in fr or needle in to
            if hit:
                edge_total += 1
                edges.append((edge_idx, r))
    elapsed = time.time() - t0
    if not uniq and not edges:
        finish(f"\"{clean_text(name)}\" graf varlıklarında/ilişkilerinde bulunamadı ({elapsed:.2f} sn).\n"
               f"Öneriler: card \"{clean_text(name)}\" · search \"{clean_text(name)}\" · daha kısa bir kök deneyin.", budget)
        return 0

    lines = [f"\"{clean_text(name)}\" → {len(uniq)} varlık, {fmt_n(edge_total)} ilişki ({elapsed:.2f} sn)"]
    if uniq:
        lines.append("varlıklar:")
        for i, e in enumerate(uniq[:6], 1):
            desc = cut(e[7], MAX_ENTITY_CHARS)
            lines.append(f"  {i}. {e[4]} [{e[6]}] · {e[5] or '-'}" + (f" — {desc}" if desc else ""))
        if len(uniq) > 6:
            lines.append(f"  … +{len(uniq) - 6} varlık daha")
    if edges:
        lines.append(f"ilişkiler (ilk {min(10, len(edges))} / {fmt_n(len(edges))}):")
        for i, (edge_idx, r) in enumerate(edges[:10], 1):
            ev = cut(r.get("evidence"), MAX_EVIDENCE_CHARS)
            file_s = clean_text(r.get("file")) or "-"
            page = edge_pages.get(edge_idx)
            where = f"{file_s} s.{page}" if page is not None else file_s
            lines.append(f"  {i}. {clean_text(r.get('from'))} —[{clean_text(r.get('type')) or '?'}]→ {clean_text(r.get('to'))}"
                         f" · {where}" + (f" · \"{ev}\"" if ev else ""))
        if len(edges) > 10:
            lines.append(f"  … +{len(edges) - 10} ilişki daha (entity_index.tsv'de derece: {edge_total})")
    finish("\n".join(lines), budget)
    return 0


# --------------------------------------------------------------------------- #
# Komut: read <kitap> <sayfa>
# --------------------------------------------------------------------------- #
def cmd_read(space, book_arg, page_arg, budget):
    t0 = time.time()
    try:
        page = int(str(page_arg).strip())
    except (TypeError, ValueError):
        sys.stderr.write(f"hata: sayfa bir tam sayı olmalı: '{page_arg}'. "
                         "kullanım: python space_explore.py <space> read <kitap> <sayfa>\n")
        return 2
    if page < 1:
        sys.stderr.write("hata: sayfa pozitif bir tam sayı olmalı (ör. 174).\n")
        return 2
    mfs = meta_files(space)
    if not mfs:
        sys.stderr.write("hata: vektör meta dosyası yok (index/vector/_all.meta.jsonl) — read yapılamaz.\n")
        return 1
    needle = fold(clean_text(book_arg))
    if not needle:
        sys.stderr.write("hata: kitap adı boş olamaz. kullanım: python space_explore.py <space> read <kitap> <sayfa>\n")
        return 2
    slugs, cand_rows = {}, []
    for mf in mfs:
        with open(mf, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                slug = (r.get("book") or "").strip()
                if not slug:
                    continue
                s = slugs.setdefault(slug, {"chunks": 0, "maxp": 0})
                s["chunks"] += 1
                p1 = r.get("p1") or 0
                if isinstance(p1, int) and p1 > s["maxp"]:
                    s["maxp"] = p1
                if needle in fold(slug):
                    cand_rows.append(r)
    book, suggest = resolve_book(book_arg, sorted(slugs))
    if not book:
        msg = f"hata: kitap bulunamadı: '{book_arg}'."
        if suggest:
            msg += "\nbenzer/örnek kitaplar: " + ", ".join(suggest)
        msg += "\nkullanım: python space_explore.py <space> read <kitap> <sayfa>  (kitap listesi: books)"
        sys.stderr.write(msg + "\n")
        return 2
    info = slugs[book]
    hits = [r for r in cand_rows if r.get("book") == book
            and (r.get("p0") or 0) <= page <= (r.get("p1") or 0)]
    if not hits:
        if info["maxp"] == 0:
            txt = (f"sayfa bilgisi yok: '{book}' kitabında chunk'lar p0=0 (sayfa işareti yok); sayfa atfı yapılamaz.\n"
                   f"bunun yerine: [K: {book}] diye atıf yapın; search \"sorgu\" · entity \"ad\" · card \"ad\" kullanın.")
        else:
            txt = (f"bulunamadı: '{book}' s.{page} için chunk yok "
                   f"(kitapta sayfa aralığı 1–{info['maxp']}; toplam {fmt_n(info['chunks'])} chunk).")
        finish(txt, budget)
        return 0
    lines = []
    for r in hits:
        lines.append(f"[{book} {page_tag(r)}] chunk p0={r.get('p0')} p1={r.get('p1')}")
        lines.append((r.get("text") or "").strip())
        lines.append("")
    lines.append(f"(s.{page} → {len(hits)} chunk; {time.time() - t0:.2f} sn · atıf: [K: {book}, s.{page}])")
    finish("\n".join(lines), budget)
    return 0


# --------------------------------------------------------------------------- #
# Komut: stats
# --------------------------------------------------------------------------- #
def cmd_stats(space, budget):
    logs = space / "outputs" / "logs"
    idx = space / "index"
    vec = idx / "vector"
    files = [
        ("index/vector/_all.meta.jsonl", vec / "_all.meta.jsonl", "lines"),
        ("index/vector/_all.npy", vec / "_all.npy", "size"),
        ("index/fact_cards/cards.jsonl", idx / "fact_cards" / "cards.jsonl", "lines"),
        ("index/fact_cards/cards.npy", idx / "fact_cards" / "cards.npy", "size"),
        ("outputs/logs/graph_entities_clean.jsonl", logs / "graph_entities_clean.jsonl", "lines"),
        ("outputs/logs/graph_edges_clean.jsonl", logs / "graph_edges_clean.jsonl", "lines"),
        ("index/toc.jsonl", idx / "toc.jsonl", "lines"),
        ("index/entity_index.tsv", idx / "entity_index.tsv", "lines_minus_header"),
        ("index/space_map.json", idx / "space_map.json", "size"),
        ("manifest.json", space / "manifest.json", "size"),
        ("SPACE_GUIDE.md", space / "SPACE_GUIDE.md", "size"),
        ("README.md", space / "README.md", "size"),
    ]
    lines = [f"space: {space}", f"{'dosya':<42} {'satır':>9} {'boyut':>10}"]
    for label, path, kind in files:
        if not path.exists():
            lines.append(f"{label:<42} {'YOK':>9} {'-':>10}")
            continue
        size = path.stat().st_size
        if kind == "lines":
            lines.append(f"{label:<42} {fmt_n(count_lines(path)):>9} {size / 1048576:>7.1f} MB")
        elif kind == "lines_minus_header":
            lines.append(f"{label:<42} {fmt_n(max(0, count_lines(path) - 1)):>9} {size / 1048576:>7.1f} MB")
        else:
            lines.append(f"{label:<42} {'-':>9} {size / 1048576:>7.1f} MB")
    cleaned = space / "cleaned"
    n_md = sum(1 for d in cleaned.iterdir() if d.is_dir() and (d / f"{d.name}.md").exists()) if cleaned.exists() else 0
    raw = space / "sources" / "raw"
    n_pdf = len(list(raw.glob("*.pdf"))) if raw.exists() else 0
    lines.append(f"{'cleaned/<kitap>/<kitap>.md':<42} {n_md:>9} {dir_size(cleaned) / 1048576:>7.1f} MB")
    lines.append(f"{'sources/raw/*.pdf':<42} {n_pdf:>9} {dir_size(raw) / 1048576:>7.1f} MB")
    for d in ("sources", "cleaned", "index", "outputs"):
        lines.append(f"  toplam {d:<32} {'':>9} {dir_size(space / d) / 1048576:>7.1f} MB")
    finish("\n".join(lines), budget)
    return 0


# --------------------------------------------------------------------------- #
# Argüman ayrıştırma + dağıtım
# --------------------------------------------------------------------------- #
def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--max-tokens", type=int, default=argparse.SUPPRESS,
                        help="çıktı token bütçesi (varsayılan 1200)")
    ap = argparse.ArgumentParser(
        prog="space_explore.py", usage=USAGE, add_help=True,
        description="KOVAN space gezgini — GPU'suz, sadece stdlib.")
    ap.add_argument("space", help="space kök klasörü")
    ap.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS,
                    help="çıktı token bütçesi (varsayılan 1200)")
    sub = ap.add_subparsers(dest="cmd", metavar="<komut>")
    sub.add_parser("overview", parents=[common], help="space özeti")
    sub.add_parser("books", parents=[common], help="kitap listesi")
    p = sub.add_parser("toc", parents=[common], help="kitabın başlıkları")
    p.add_argument("book", help="kitap slug'ı")
    p.add_argument("--page", type=int, default=None, help="yalnız bu sayfadaki başlıklar")
    p = sub.add_parser("search", parents=[common], help="lexical BM25 araması")
    p.add_argument("query", help="sorgu metni")
    p.add_argument("--k", type=int, default=5, help="sonuç sayısı (varsayılan 5)")
    p = sub.add_parser("card", parents=[common], help="fact-card arama")
    p.add_argument("name", help="kart/varlık adı (parça)")
    p = sub.add_parser("entity", parents=[common], help="graf varlığı + ilişkileri")
    p.add_argument("name", help="varlık adı (parça)")
    p = sub.add_parser("read", parents=[common], help="sayfanın chunk metni")
    p.add_argument("book", help="kitap slug'ı")
    p.add_argument("page", help="sayfa numarası")
    sub.add_parser("stats", parents=[common], help="dosya bazlı sayımlar")
    return ap


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    argv = list(sys.argv[1:] if argv is None else argv)
    ap = build_parser()
    args = ap.parse_args(argv)
    space = Path(args.space).expanduser().resolve()
    if not space.is_dir():
        sys.stderr.write(f"hata: space klasörü bulunamadı: {space}\n{USAGE}")
        return 2
    if args.max_tokens is None or args.max_tokens < 1:
        sys.stderr.write("hata: --max-tokens en az 1 olmalı.\n")
        return 2
    if not args.cmd:
        sys.stderr.write("hata: komut gerekli.\n" + USAGE)
        return 2
    cmd = args.cmd
    if cmd == "overview":
        return cmd_overview(space, args.max_tokens)
    if cmd == "books":
        return cmd_books(space, args.max_tokens)
    if cmd == "toc":
        return cmd_toc(space, args.book, args.page, args.max_tokens)
    if cmd == "search":
        return cmd_search(space, args.query, args.k, args.max_tokens)
    if cmd == "card":
        return cmd_card(space, args.name, args.max_tokens)
    if cmd == "entity":
        return cmd_entity(space, args.name, args.max_tokens)
    if cmd == "read":
        return cmd_read(space, args.book, args.page, args.max_tokens)
    if cmd == "stats":
        return cmd_stats(space, args.max_tokens)
    sys.stderr.write(f"hata: bilinmeyen komut: {cmd}\n{USAGE}")
    return 2


if __name__ == "__main__":
    sys.exit(main())

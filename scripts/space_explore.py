#!/usr/bin/env python3
"""KOVAN — space gezgini (sadece stdlib; GPU/torch/numpy GEREKMEZ).

Bir KOVAN space klasörünün içinde context'i doldurmadan gezilmek için komut satırı aracı:

  overview                                space özeti (manifest v2: kinds + 9 katman; yoksa anlık hesaplar)
  books                                   eser listesi: slug, tür (kind), chunk, sayfa/blok (72 eser 1200 tok'a sığar)
  toc <kitap> [--page N]                  kitabın başlıkları (index/toc.jsonl)
  search "<sorgu>" [--k 5] [--kind K]     lexical BM25 (_all.meta.jsonl; Türkçe-duyarlı; camelCase/snake_case)
  card "<ad>"                             fact-card arama (cards.jsonl; en fazla 3; cards.pages.tsv sayfa önerisi)
  entity "<ad>"                           graf varlığı + ilişkileri (en fazla 10; edge_pages.tsv kanıt sayfası)
  read <kitap> <sayfa> [--parca N]        cleaned md'deki sayfa/blok'un TAM metni (uzun sayfa
                                          max_tokens*4 kar'lık parçalara bölünür; --parca K ile K. dilim;
                                          yoksa eski meta yolu)
  table <kitap> <sayfa|sheet> [--range A1:D10] [--formula]   tablo/sheet kesiti (space_ofis)
  slide <deck> <no>                       slayt: başlık, maddeler, notlar (space_ofis)
  symbol "<ad>" | def "<ad>" [--limit 10] sembol yeri/tanımı (space_kod; index/symbols.tsv)
  repo <ad> [--tree|--hot|--file <yol>|--symbols <ad>]        repo haritası / dilim (space_kod)
  stats                                   dosya bazlı sayımlar

Kullanım:
  python space_explore.py <space_kökü> <komut> [seçenekler]

Her komut sonunda `[~N token]` tahmini basar (len(text)//4). `--max-tokens N`
(varsayılan 1200) çıktıyı kesin olarak kırpar ve `[kırpıldı]` notu düşer.
Hatalı argüman → anlaşılır kullanım mesajı + çıkış kodu 2.
"""
import argparse
import importlib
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
MAX_KAYNAK_CHARS = 400         # entity çıktısında kaynak listesi üst sınırı (H7 kaynaklar alanı)
CARD_KAYNAK_MAX = 1500         # card çıktısında kaynak kitaplar satırı üst sınırı (H7)

USAGE = """python space_explore.py <space_kökü> <komut> [seçenekler]

komutlar:
  overview                              space özeti (manifest v2: kinds + katmanlar; yoksa hesaplar)
  books                                 eser listesi: slug, tür (kind), chunk, sayfa/blok
  toc <kitap> [--page N]                kitabın başlıkları (index/toc.jsonl)
  search "<sorgu>" [--k N] [--kind K]   lexical BM25 araması (_all.meta.jsonl; GPU'suz)
  card "<ad>"                           fact-card arama (cards.jsonl; en fazla 3; sayfa önerisi)
  entity "<ad>"                         graf varlığı + ilişkileri (en fazla 10)
  read <kitap> <sayfa> [--parca N]      cleaned md sayfa/blok TAM metni; sayfa > max_tokens*4 kar ise
                                        parçalı: varsayılan 1. parça + devam ipucu, --parca K ile K. dilim
                                        (md yoksa meta yolu; --parca yoksa eski çıktı biçimi korunur)
  table <kitap> <sayfa|sheet> [--range A1:D10] [--formula]   tablo/sheet kesiti
  slide <deck> <no>                     slayt: başlık, maddeler, notlar
  symbol "<ad>" | def "<ad>" [--limit N]  sembol yeri/tanımı (index/symbols.tsv)
  repo <ad> [--tree] [--hot] [--file <yol>] [--symbols <ad>]  repo haritası / dilim
  stats                                 dosya bazlı sayımlar

seçenekler:
  --max-tokens N   çıktı bütçesi (varsayılan 1200; kaba tahmin 4 kar = 1 token)
  --kind K         search tür süzgeci: book (varsayılan kitaplar), code (=py+repo), py, repo, xlsx, ...
  --parca N        read: uzun sayfada N. parça (1-tabanlı; parça boyu --max-tokens*4 kar)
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


def _camel_parts(w):
    """CamelCase sınırlarından böl: getHTTPResponse → get, HTTP, Response; iOS → i, OS."""
    parts, start, n = [], 0, len(w)
    for i in range(1, n):
        a, b = w[i - 1], w[i]
        if b.isupper():
            if a.islower() or a.isdigit():
                parts.append(w[start:i])
                start = i
            elif a.isupper() and i + 1 < n and w[i + 1].islower():
                parts.append(w[start:i])
                start = i
    parts.append(w[start:])
    return [p for p in parts if p]


def _word_tokens(w):
    """Tek ham sözcük → [fold(parça)…, fold(bütün)] (camel bölünmesi yoksa yalnız bütün)."""
    fw = fold(w)
    parts = [fold(p) for p in _camel_parts(w)]
    if len(parts) > 1:
        return parts + [fw]
    return [fw] if fw else []


def tokens(s):
    """Metni fold'la, `_` (TOKEN_RE) ve camelCase sınırlarından böl; özgün birleşik token da kalır.

    chunk_book → chunk, book · getHTTPResponse → get, http, response, gethttpresponse.
    Düz İngilizce/Türkçe sözcüklerde eski davranışla aynı tek token döner.
    """
    out = []
    for w in TOKEN_RE.findall(s or ""):
        out.extend(_word_tokens(w))
    return out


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
# Tür (`_meta.json`) + tür meta yardımcıları (stdlib; space_pack'ten bağımsız)
# --------------------------------------------------------------------------- #
def read_kind_meta(space, slug):
    """cleaned/<slug>/_meta.json → dict; yok/bozuk/nesne değilse {}."""
    p = space / "cleaned" / slug / "_meta.json"
    if not p.is_file():
        return {}
    try:
        d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def _meta_kind(meta):
    k = meta.get("kind") if isinstance(meta, dict) else None
    return k.strip().lower() if isinstance(k, str) and k.strip() else "book"


def book_kind(space, slug, entry=None):
    """Tür: manifest books[].kind → cleaned/<slug>/_meta.json.kind → 'book'."""
    if isinstance(entry, dict):
        k = entry.get("kind")
        if isinstance(k, str) and k.strip():
            return k.strip().lower()
    return _meta_kind(read_kind_meta(space, slug))


def _meta_sayi(meta, key):
    v = meta.get(key) if isinstance(meta, dict) else None
    if isinstance(v, list):
        return len(v)
    if isinstance(v, int) and not isinstance(v, bool):
        return v
    return 0


def _kind_eslesir(row_kind, kind_filter):
    """--kind süzgeci: 'code' → py + repo; aksi halde tam eşleşme (eksik kind → book)."""
    if not kind_filter:
        return True
    kf = str(kind_filter).strip().lower()
    rk = (str(row_kind).strip().lower() if row_kind else "") or "book"
    if kf == "code":
        return rk in ("py", "repo")
    return rk == kf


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
    """manifest yoksa: meta + cleaned + graf + raw'tan eser tablosu (kind/symbols/sheets/slides dahil)."""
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
    raw_stems = set()
    if raw.is_dir():
        try:
            raw_stems = {p.stem for p in raw.iterdir() if p.is_file()}
        except OSError:
            raw_stems = set()
    repos_dir = space / "sources" / "repos"
    books = []
    for slug in sorted(info):
        md = cleaned / slug / f"{slug}.md"
        b = info[slug]
        meta = read_kind_meta(space, slug)
        b["kind"] = _meta_kind(meta)
        b["symbols"] = _meta_sayi(meta, "symbols")
        b["sheets"] = _meta_sayi(meta, "sheets")
        b["slides"] = _meta_sayi(meta, "slides")
        b["md_bytes"] = md.stat().st_size if md.exists() else 0
        b["has_raw_pdf"] = (raw / f"{slug}.pdf").is_file()
        b["has_raw"] = (slug in raw_stems) or (repos_dir / slug).is_dir()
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


def _katman_durumlari(space, man=None):
    """Yeni katmanların {exists, count} durumu: manifest v2 layers → yoksa diskten (v1 uyumlu)."""
    idx = space / "index"
    counts = (man or {}).get("counts") if isinstance((man or {}).get("counts"), dict) else {}
    L = (man or {}).get("layers") if isinstance((man or {}).get("layers"), dict) else {}

    def _l(ad, disk_exists, disk_count, count_key):
        v = L.get(ad) if isinstance(L, dict) else None
        if isinstance(v, dict) and "exists" in v:
            c = v.get("count")
            if not isinstance(c, int) or isinstance(c, bool):
                c = counts.get(count_key, 0) or 0
            return {"exists": bool(v.get("exists")), "count": int(c)}
        return {"exists": bool(disk_exists), "count": int(disk_count or 0)}

    sym_p = idx / "symbols.tsv"
    tab_p = idx / "tables" / "tables.jsonl"
    sl_p = idx / "slides.jsonl"
    rm_p = idx / "repo_map.md"
    repos_dir = idx / "repos"
    try:
        repos_n = sum(1 for p in repos_dir.glob("*.json") if p.is_file()) if repos_dir.is_dir() else 0
    except OSError:
        repos_n = 0
    return {
        "symbols": _l("symbols", sym_p.is_file(), max(0, count_lines(sym_p) - 1) if sym_p.is_file() else 0, "symbols"),
        "tables": _l("tables", tab_p.is_file(), count_lines(tab_p) if tab_p.is_file() else 0, "tables"),
        "slides": _l("slides", sl_p.is_file(), count_lines(sl_p) if sl_p.is_file() else 0, "slides"),
        "repo_map": _l("repo_map", rm_p.is_file() or repos_dir.is_dir(), repos_n, "repos"),
    }


def _katman_ozet(d, birim):
    if not d.get("exists"):
        return f"yok (0 {birim})"
    return f"var · {fmt_n(int(d.get('count') or 0))} {birim}"


# --------------------------------------------------------------------------- #
# Komut: overview (manifest v2: kinds + 9 katman; v1/eksik alanlar tolere edilir)
# --------------------------------------------------------------------------- #
def cmd_overview(space, budget):
    man = load_manifest(space)
    if man and man.get("counts"):
        counts = dict(man["counts"])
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
        books = collect_books(space)
        lc0 = _katman_durumlari(space, None)
        counts = {
            "books": len(books),
            "chunks": sum(count_lines(m) for m in meta_files(space)),
            "entities": count_lines(space / "outputs" / "logs" / "graph_entities_clean.jsonl"),
            "relations": count_lines(space / "outputs" / "logs" / "graph_edges_clean.jsonl"),
            "cards": count_lines(space / "index" / "fact_cards" / "cards.jsonl"),
            "symbols": lc0["symbols"]["count"],
            "tables": lc0["tables"]["count"],
            "slides": lc0["slides"]["count"],
            "repos": lc0["repo_map"]["count"],
        }
        sizes = {k: mb(dir_size(space / k)) for k in ("sources", "cleaned", "index", "outputs")}
    lc = _katman_durumlari(space, man)
    kinds = man.get("kinds") if isinstance(man, dict) and isinstance(man.get("kinds"), dict) else None
    if not kinds:
        kc = {}
        for b in books:
            if not isinstance(b, dict):
                continue
            k = book_kind(space, b.get("slug") or "", b)
            kc[k] = kc.get(k, 0) + 1
        kinds = kc
    kinds_s = " · ".join(f"{k} {v}" for k, v in sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0]))) if kinds else ""
    raw_dir = space / "sources" / "raw"
    n_pdf = len(list(raw_dir.glob("*.pdf"))) if raw_dir.exists() else 0
    n_books = counts.get("books", 0)
    with_pages = sum(1 for b in books if isinstance(b, dict) and (b.get("pages") or 0) > 0)
    toc_file = space / "index" / "toc.jsonl"
    toc_note = ""
    if toc_file.exists():
        toc_rows = count_lines(toc_file)
        toc_note = f"{fmt_n(toc_rows)} satır"
    cards_pages_var = (space / "index" / "fact_cards" / "cards.pages.tsv").exists()
    cards_layer_note = "sayfa önerileri cards.pages.tsv" if cards_pages_var else "sayfa referansı yok, kitap adı var"
    sayi_parcalari = [
        f"{fmt_n(n_books)} eser · {fmt_n(counts.get('chunks', 0))} chunk · "
        f"{fmt_n(counts.get('entities', 0))} varlık · {fmt_n(counts.get('relations', 0))} ilişki · "
        f"{fmt_n(counts.get('cards', 0))} kart"
    ]
    for key, etiket in (("symbols", "sembol"), ("tables", "tablo"), ("slides", "slayt"), ("repos", "repo")):
        if key in counts:
            sayi_parcalari.append(f"{fmt_n(counts.get(key, 0))} {etiket}")
    if "code_files" in counts or "code_lines" in counts:
        sayi_parcalari.append(f"kod {fmt_n(counts.get('code_files', 0))} dosya/{fmt_n(counts.get('code_lines', 0))} satır")
    lines = [
        f"KOVAN space: {slug}" + (f" — {title}" if title else ""),
        f"format {man.get('format_version', 'kovan-space/1') if man else 'kovan-space/1'} · üretim {gen} · {genby}"
        + ("  (manifest.json yok — sayılar anlık hesaplandı; paket için: python space_pack.py <space>)" if missing else ""),
        ("türler: " + kinds_s) if kinds_s else "türler: yok",
        "sayılar: " + " · ".join(sayi_parcalari),
        f"boyut MB: sources {sizes.get('sources', '?')} · cleaned {sizes.get('cleaned', '?')} · "
        f"index {sizes.get('index', '?')} · outputs {sizes.get('outputs', '?')}",
        "katmanlar:",
        f"  metin   cleaned/<eser>/<eser>.md (+_meta)   ({with_pages}/{n_books} eserde <!-- s.N --> bloğu)",
        f"  vector  index/vector/_all.*                ({fmt_n(counts.get('chunks', 0))} chunk {{book,p0,p1,text,kind,loc}}; .npy = GPU'lu arama)",
        f"  graph   outputs/logs/graph_*_clean.jsonl   ({fmt_n(counts.get('entities', 0))} varlık, {fmt_n(counts.get('relations', 0))} ilişki; kanıt metinli)",
        f"  cards   index/fact_cards/cards.*           ({fmt_n(counts.get('cards', 0))} kart; {cards_layer_note})",
        f"  sembol  index/symbols.tsv                  ({_katman_ozet(lc['symbols'], 'sembol')})",
        f"  tablo   index/tables/tables.jsonl          ({_katman_ozet(lc['tables'], 'tablo')})",
        f"  slayt   index/slides.jsonl                 ({_katman_ozet(lc['slides'], 'slayt')})",
        f"  repo    index/repo_map.md + repos/         ({_katman_ozet(lc['repo_map'], 'repo')})",
        f"  ham     sources/raw/*                      ({n_pdf} PDF)",
        "paket: manifest.json · SPACE_GUIDE.md · index/space_map.json · index/toc.jsonl · index/entity_index.tsv"
        + (f" · toc: {toc_note}" if toc_note else ""),
    ]
    if notes:
        shown = notes[:4]
        lines.append("notlar (özet; tam liste manifest.json → notes):")
        for n in shown:
            lines.append(f"  - {cut(n, 130)}")
        if len(notes) > len(shown):
            lines.append(f"  … +{len(notes) - len(shown)} not daha")
    lines += [
        "komutlar (--max-tokens N, varsayılan 1200; sonunda [~N token]):",
        "  books · toc <eser> [--page N] · search \"sorgu\" [--k 5] [--kind K] · read <eser> <sayfa>",
        "  table <eser> <sayfa|sheet> [--range A1:D10] [--formula] · slide <deck> <no> · symbol|def \"<ad>\" · repo <ad> [--tree|--hot|--file <yol>|--symbols <ad>]",
        "  card \"ad\" · entity \"ad\" · stats",
        "akış: overview → books → (search | symbol | table | slide | repo) → read → card/entity. Büyük jsonl'leri doğrudan okuma.",
    ]
    finish("\n".join(lines), budget)
    return 0


# --------------------------------------------------------------------------- #
# Komut: books (kompakt: slug, tür, chunk, sayfa; 72 eser 1200 token'a sığar)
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
    rows = []
    kinds = {}
    tot_c = 0
    for b in books:
        slug = b.get("slug") or "?"
        kind = book_kind(space, slug, b)
        kinds[kind] = kinds.get(kind, 0) + 1
        c = int(b.get("chunks") or 0)
        p = int(b.get("pages") or 0)
        tot_c += c
        rows.append((slug, kind, c, p))
    kinds_s = ", ".join(f"{k} {v}" for k, v in sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0]))) or "yok"
    head1 = f"{len(books)} eser ({src}; chunk'a göre azalan; türler: {kinds_s}):"
    footer = (f"TOPLAM {fmt_n(len(books))} eser · {fmt_n(tot_c)} chunk · türler: {kinds_s} · "
              f"sayfa = chunk p1 maksimumu (0 → sayfa/blok işareti yok).")
    limit = max(1, int(budget)) * 4
    # tür adı kısaltılmaz (binary → binar değil); sütun genişliği en uzun türe göre dinamik
    kw = max([len("tür")] + [len(k) for _s, k, _c, _p in rows])

    def _satir(slug, kind, c, p, w):
        s = slug if len(slug) < w else slug[:w - 1] + "…"
        return f"  {s:<{w}} {kind:<{kw}} {c:>5} {p:>5}"

    chosen_w = 20
    for w in (46, 44, 42, 40, 38, 36, 34, 32, 30, 28, 26, 24, 22, 20, 18, 16):
        hdr = f"  {'kitap':<{w}} {'tür':<{kw}} {'chunk':>5} {'sayfa':>5}"
        total = len(head1) + len(hdr) + len(footer) + 60 + len(rows)  # + token satırı payı
        for slug, kind, c, p in rows:
            total += len(_satir(slug, kind, c, p, w))
        if total <= limit:
            chosen_w = w
            break
    w = chosen_w
    lines = [head1, f"  {'kitap':<{w}} {'tür':<{kw}} {'chunk':>5} {'sayfa':>5}"]
    for slug, kind, c, p in rows:
        lines.append(_satir(slug, kind, c, p, w))
    lines.append(footer)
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
    """Sorgu terimlerinden birinin geçtiği yerden ~width kar pencere (orijinal metinden).

    Terim eşleşmesi search ile aynı tokenizer'ı kullanır (camelCase/snake_case bölünmesi).
    """
    pos = 0
    for m in TOKEN_RE.finditer(orig or ""):
        if any(t in qset for t in _word_tokens(m.group(0))):
            pos = m.start()
            break
    start = max(0, pos - 70)
    end = min(len(orig), start + width)
    if end - start < width:
        start = max(0, end - width)
    piece = re.sub(r"\s+", " ", orig[start:end]).strip()
    return ("…" if start > 0 else "") + piece + ("…" if end < len(orig) else "")


def cmd_search(space, query, k, budget, kind_filter=None):
    """Lexical arama: `index/lexical.sqlite` (FTS5) güncelse hızlı yol; değilse eski BM25 (fallback).

    Yavaş yola düşüldüğünde (db yok/eski/FTS5 yok/hata) çıktıya görünür bir `not:` satırı eklenir:
    neden + `Kurmak için: python scripts/lexical_indeks.py <space>` (FTS5 yoksa neden ayrıca yazılır).
    """
    t0 = time.time()
    mfs = meta_files(space)
    if not mfs:
        sys.stderr.write("hata: vektör meta dosyası yok (index/vector/_all.meta.jsonl) — arama yapılamaz.\n")
        return 1
    if k < 1:
        sys.stderr.write("hata: --k en az 1 olmalı.\n")
        return 2
    all_qt = tokens(query)
    qterms = []
    for t in all_qt:
        if t not in qterms and (len(t) >= 2 or len(all_qt) == 1):
            qterms.append(t)
    if not qterms:
        sys.stderr.write("hata: sorguda aranabilir terim yok. kullanım: python space_explore.py <space> search \"sorgu\" [--k 5] [--kind K]\n")
        return 2
    qset = set(qterms)
    N = 0
    df = {t: 0 for t in qterms}
    top = []
    matched_count = 0
    hizli = False
    yavas_neden = None
    # 1) FTS5 hızlı yolu (lazy import; db yok/eski/FTS5 yok/hata → eski yavaş BM25'e düşer + görünür not)
    try:
        import lexical_indeks as li
    except Exception as e:
        li = None
        yavas_neden = f"lexical modülü yüklenemedi ({type(e).__name__}: {e})"
    if li is not None:
        try:
            if not li.fts5_destekli():
                yavas_neden = "sqlite FTS5 yok"
            elif not li.db_yolu(space).is_file():
                yavas_neden = "lexical db yok"
            elif li.gerekli_mi(space):
                yavas_neden = "kaynak içeriği değişmiş (db eski)"
            else:
                res = li.ara(space, qterms, k=k, kind=kind_filter)
                N = int(res.get("N") or 0)
                df_res = res.get("df") if isinstance(res.get("df"), dict) else {}
                df = {t: int(df_res.get(t, 0) or 0) for t in qterms}
                matched_count = int(res.get("eslesen") or 0)
                top = list(res.get("top") or [])
                hizli = True
        except Exception as e:
            hizli = False
            yavas_neden = f"lexical arama hatası ({type(e).__name__}: {e})"
    if not hizli:
        # 2) eski yol: _all.meta.jsonl satır satır BM25 (db yoksa/eskiyse/FTS5 yoksa/hatalıysa)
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
                    if not isinstance(r, dict):
                        continue
                    if not _kind_eslesir(r.get("kind"), kind_filter):
                        continue
                    N += 1
                    toks = tokens(r.get("text") or "")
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
        top = scored[:k]
        matched_count = len(matched)
    elapsed = time.time() - t0
    term_str = ", ".join(f"{t} (df {fmt_n(df.get(t, 0))})" for t in qterms)
    kind_head = f" · [kind={str(kind_filter).strip().lower()}]" if kind_filter else ""
    head = (f"sorgu: \"{clean_text(query)}\" · {fmt_n(N)} chunk{kind_head} · terimler: {term_str} · "
            f"{fmt_n(matched_count)} eşleşme · {elapsed:.2f} sn")
    lines = [head]
    if not hizli:
        # Yalnız yavaş yolda: lexical indeksin neden kullanılamadığını görünür kıl (sessiz yavaşlama yok).
        neden = yavas_neden or "kaynak içeriği değişmiş ya da db yok"
        if neden == "sqlite FTS5 yok":
            lines.append("not: lexical indeks taze değil (sqlite FTS5 yok); yavaş BM25 yolu kullanıldı — "
                         "bu Python'un sqlite3'ü FTS5 desteklemiyor, lexical indeks kurulamaz.")
        else:
            lines.append(f"not: lexical indeks taze değil ({neden}); yavaş BM25 yolu kullanıldı. "
                         f"Kurmak için: python scripts/lexical_indeks.py {space}")
    if not top:
        lines += [
            "Bulunamadı: sorgudaki terimlerin hiçbiri chunk metinlerinde geçmiyor (lexical arama).",
            "Öneriler:",
            "  - chunk metinleri ağırlıklı İngilizcedir; özgün/İngilizce terimi deneyin (ör. \"flight control\", \"phugoid\").",
            "  - Türkçe kavram adları için: card \"<ad>\" veya entity \"<ad>\" (kart/graf katmanı Türkçe özet içerir).",
            "  - daha kısa bir kök/tek kelime deneyin; --k 10 ile daha çok sonuç isteyin; --kind K tür süzgecini kaldırın.",
        ]
        finish("\n".join(lines), budget)
        return 0
    missing = [t for t in qterms if df.get(t, 0) == 0]
    if missing:
        lines.append(f"not: eşleşmeyen terim(ler): {', '.join(missing)} (df 0)")
    for rank, (sc, _idx, r) in enumerate(top, 1):
        book = r.get("book") or "?"
        rk = (str(r.get("kind")).strip().lower() if r.get("kind") else "") or "book"
        kind_s = f" [kind={rk}]" if rk != "book" else ""
        loc = clean_text(r.get("loc") or "")
        loc_s = f" · {loc}" if loc else ""
        lines.append(f"{rank}. [{sc:.2f}] {book} {page_tag(r)}{kind_s}{loc_s}")
        lines.append(f"   {make_context(r.get('text') or '', qset)}")
    if matched_count > len(top):
        lines.append(f"(ilk {len(top)} / {fmt_n(matched_count)} eşleşme; --k N ile artırın)")
    lines.append("atıf: [K: kitap, s.X] · Excel: [K: kitap, s.Sayfa!C2] · kod: [K: repo/yol, Lx-Ly] — tam metin için: read <kitap> <sayfa>")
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


def format_kaynaklar(kaynaklar, max_len=0):
    """H7 kaynak listesi [{"book","page"}] → 'kitap-a s.3, s.7 · kitap-b' (kitap sırası korunur).

    Sayfası olmayan (page None/0) kitap yalnız adıyla yazılır. max_len > 0 ise kırpılır (…).
    """
    gruplar, sira = {}, []
    for k in kaynaklar or []:
        if not isinstance(k, dict):
            continue
        b = clean_text(str(k.get("book") or ""))
        if not b:
            continue
        if b not in gruplar:
            gruplar[b] = []
            sira.append(b)
        pg = k.get("page")
        if isinstance(pg, int) and not isinstance(pg, bool) and pg > 0:
            if pg not in gruplar[b]:
                gruplar[b].append(pg)
    parcalar = []
    for b in sira:
        parcalar.append(f"{b} " + ", ".join(f"s.{p}" for p in gruplar[b]) if gruplar[b] else b)
    s = " · ".join(parcalar)
    if max_len and len(s) > max_len:
        s = s[: max_len - 1].rstrip() + "…"
    return s


def _kart_kaynak_satiri(c):
    """H7 kartında kaynaklar/kaynak_kitaplar varsa 'kaynaklar (N kitap): ...' satırı; yoksa None (eski kart)."""
    kaynaklar = c.get("kaynaklar")
    kitaplar = c.get("kaynak_kitaplar")
    kaynaklar = [k for k in kaynaklar if isinstance(k, dict)] if isinstance(kaynaklar, list) else []
    kitaplar = [clean_text(str(b)) for b in kitaplar if clean_text(str(b))] if isinstance(kitaplar, list) else []
    if kaynaklar:
        if kitaplar:
            # görünen sıra kaynak_kitaplar (sıklık sırası); sayfalar kaynaklar'dan eklenir
            sirali, gorulen = [], set()
            for b in kitaplar:
                for k in kaynaklar:
                    if clean_text(str(k.get("book") or "")) == b and id(k) not in gorulen:
                        sirali.append(k)
                        gorulen.add(id(k))
            for k in kaynaklar:
                if id(k) not in gorulen:
                    sirali.append(k)
            s = format_kaynaklar(sirali, max_len=CARD_KAYNAK_MAX)
            n = len(kitaplar)
        else:
            s = format_kaynaklar(kaynaklar, max_len=CARD_KAYNAK_MAX)
            n = len({clean_text(str(k.get("book") or "")) for k in kaynaklar} - {""})
    elif kitaplar:
        s = " · ".join(kitaplar)
        if len(s) > CARD_KAYNAK_MAX:
            s = s[: CARD_KAYNAK_MAX - 1].rstrip() + "…"
        n = len(kitaplar)
    else:
        return None
    return f"    kaynaklar ({n} kitap): {s}"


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
        # H7: eş anlamlı adlar (es_anlamli) üzerinden de kart bulunur (ör. "Mach number" → "Mach sayısı")
        aliaslar = [fold(str(a)) for a in (c.get("es_anlamli") or []) if isinstance(a, str) and str(a).strip()]
        if needle not in fn and not any(needle in a for a in aliaslar):
            continue
        if fn == needle or any(a == needle for a in aliaslar):
            grp = 0
        elif fn.startswith(needle) or any(a.startswith(needle) for a in aliaslar):
            grp = 1
        else:
            grp = 2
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
    kaynak_var = any(_kart_kaynak_satiri(c) for *_x, c in top)
    reserve = (CARD_PAGE_LINE_CHARS + 6 if card_pages else 0) + (min(CARD_KAYNAK_MAX, 900) if kaynak_var else 0)
    per_text = max(200, min(MAX_CARD_CHARS, (budget * 4) // len(top) - 260 - reserve))
    lines = [f"\"{clean_text(name)}\" → {len(matches)} kart (en iyi {len(top)} gösteriliyor; {elapsed:.2f} sn):"]
    for i, (_g, _nd, _l, _nm, c) in enumerate(top, 1):
        baslik = (f"[{i}] {clean_text(c.get('name'))} · {clean_text(c.get('type'))} · deg {c.get('deg', 0)} · "
                  f"{clean_text(c.get('books')) or '-'}")
        aliaslar = [clean_text(str(a)) for a in (c.get("es_anlamli") or []) if isinstance(a, str) and str(a).strip()]
        if aliaslar:
            baslik += " · eş anlamlı: " + ", ".join(aliaslar[:4])
        lines.append(baslik)
        full = clean_text(c.get("text"))
        if len(full) > per_text:
            lines.append("    " + full[: per_text - 1].rstrip() + f"… (+{len(full) - per_text + 1} kar)")
        else:
            lines.append("    " + full)
        pairs = card_pages.get(fold(clean_text(c.get("name")))) if card_pages else None
        if pairs:
            lines.append("    " + format_card_pages(pairs))
        kaynak_satiri = _kart_kaynak_satiri(c)       # H7: yalnız kaynaklar alanı olan yeni kartlarda
        if kaynak_satiri:
            lines.append(kaynak_satiri)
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
            # H7: eş anlamlı adlar (es_anlamli) üzerinden de bulunur
            aliases = [clean_text(str(a)) for a in (r.get("es_anlamli") or [])
                       if isinstance(a, str) and str(a).strip()]
            alias_f = [fold(a) for a in aliases]
            if needle not in fn and not any(needle in a for a in alias_f):
                continue
            if fn == needle or any(a == needle for a in alias_f):
                exact_names.add(fn)
                grp = 0
            elif fn.startswith(needle) or any(a.startswith(needle) for a in alias_f):
                grp = 1
            else:
                grp = 2
            kaynaklar = [k for k in (r.get("kaynaklar") or []) if isinstance(k, dict)] \
                if isinstance(r.get("kaynaklar"), list) else []
            ents.append((grp, len(fn), -sum(1 for ch in nm if ord(ch) > 127), fn, nm,
                         clean_text(r.get("file")), clean_text(r.get("type")) or "?", clean_text(r.get("desc")),
                         kaynaklar, aliases))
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
            kaynaklar = e[8] if len(e) > 8 else []
            if kaynaklar:
                # H7: kaynaklar alanı olan yeni graf kaydı → kaynak kitaplar görünür
                satir = (f"  {i}. {e[4]} [{e[6]}] · kaynaklar ({len(kaynaklar)}): "
                         f"{format_kaynaklar(kaynaklar, max_len=MAX_KAYNAK_CHARS)}")
                if len(e) > 9 and e[9]:
                    satir += " · eş anlamlı: " + ", ".join(e[9][:4])
            else:
                satir = f"  {i}. {e[4]} [{e[6]}] · {e[5] or '-'}"
            lines.append(satir + (f" — {desc}" if desc else ""))
        if len(uniq) > 6:
            lines.append(f"  … +{len(uniq) - 6} varlık daha")
    if edges:
        lines.append(f"ilişkiler (ilk {min(10, len(edges))} / {fmt_n(len(edges))}):")
        for i, (edge_idx, r) in enumerate(edges[:10], 1):
            ev = cut(r.get("evidence"), MAX_EVIDENCE_CHARS)
            file_s = clean_text(r.get("file")) or "-"
            page = edge_pages.get(edge_idx)
            where = f"{file_s} s.{page}" if page is not None else file_s
            e_kay = [k for k in (r.get("kaynaklar") or []) if isinstance(k, dict)] \
                if isinstance(r.get("kaynaklar"), list) else []
            if len(e_kay) > 1:
                # H7: birden çok kitaptan gelen birleşik ilişki → kaynaklar listesi görünür
                where += f" · kaynaklar ({len(e_kay)}): " + format_kaynaklar(e_kay, max_len=MAX_KAYNAK_CHARS)
            lines.append(f"  {i}. {clean_text(r.get('from'))} —[{clean_text(r.get('type')) or '?'}]→ {clean_text(r.get('to'))}"
                         f" · {where}" + (f" · \"{ev}\"" if ev else ""))
        if len(edges) > 10:
            lines.append(f"  … +{len(edges) - 10} ilişki daha (entity_index.tsv'de derece: {edge_total})")
    finish("\n".join(lines), budget)
    return 0


# --------------------------------------------------------------------------- #
# Komut: read <kitap> <sayfa>
# --------------------------------------------------------------------------- #
def _cleaned_md_blocks(md_path):
    """cleaned md → {blok_no: [metin, ...]} (`<!-- s.N -->` işaretleri); işaret yoksa None."""
    try:
        text = md_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    parts = re.split(r"<!--\s*s\.(\d+)\s*-->", text)
    if len(parts) < 3:
        return None
    blocks = {}
    for i in range(1, len(parts), 2):
        try:
            no = int(parts[i])
        except ValueError:
            continue
        body = parts[i + 1] if i + 1 < len(parts) else ""
        blocks.setdefault(no, []).append(body.strip("\n"))
    return blocks


def _meta_book_info(space, slug):
    """Tek eser için meta satırlarından {chunks, maxp}; meta yoksa/kitap yoksa None."""
    mfs = meta_files(space)
    if not mfs:
        return None
    chunks = maxp = 0
    for mf in mfs:
        with open(mf, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip() or slug not in line:
                    continue
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if (r.get("book") or "").strip() != slug:
                    continue
                chunks += 1
                p1 = r.get("p1") or 0
                if isinstance(p1, int) and p1 > maxp:
                    maxp = p1
    return {"chunks": chunks, "maxp": maxp} if chunks else None


def _read_parcalari(tam_metin: str, limit: int) -> list:
    """Metni limit kar'lık (>=1) dilimlere böl; dilimlerin birleşimi tam_metin'dir (kayıp yok)."""
    limit = max(1, int(limit))
    if not tam_metin:
        return [""]
    return [tam_metin[i:i + limit] for i in range(0, len(tam_metin), limit)]


def _read_parca_notu(book, page, k: int, m: int, kalan: int, acik: bool) -> str:
    """Parça notu satırı: açık çağrıda (--parca yok) devam ipucu; --parca K'da parça K/M bilgisi."""
    if m <= 1:
        return ""
    if acik:
        return f"… (devamı var: kalan {kalan} kar; sonraki parça: read {book} {page} --parca 2)"
    onceki = f"--parca {k - 1}" if k > 1 else "yok"
    sonraki = f"--parca {k + 1}" if k < m else "yok"
    return f"(parça {k}/{m} · önceki: {onceki} · sonraki: {sonraki})"


def _read_yaz(header: str, tam_metin: str, footer: str, book, page, budget, parca=None) -> tuple:
    """read çıktısını yazar (parça boyu = max_tokens*4 kar). Dönüş: (rc, hata_mesajı).

    Metin <= parça boyu ise tek parça, eski çıktı biçimi (parça notu yok). Uzunsa:
      - parca yoksa 1. parça + `… (devamı var: kalan N kar; sonraki parça: read <kitap> <sayfa> --parca 2)`
      - parca=K ise K. dilim + `(parça K/M · önceki: … · sonraki: …)`; K<1 veya K>M → rc 2 hata.
    finish() çift kırpmasın diye etkin token bütçesi çıktı uzunluğuna göre yükseltilir (başlık/not/atıf payı).
    """
    limit = max(1, int(budget)) * 4
    parcalar = _read_parcalari(tam_metin, limit)
    m = len(parcalar)
    acik = parca is None
    if acik:
        k = 1
    else:
        try:
            k = int(parca)
        except (TypeError, ValueError):
            k = 0
        if k < 1 or k > m:
            return 2, (f"hata: --parca {parca} geçersiz: bu sayfa {m} parça "
                       f"(1–{m} arasında bir tam sayı olmalı).")
    govde = parcalar[k - 1]
    kalan = len(tam_metin) - len(govde) if k == 1 else 0
    notu = _read_parca_notu(book, page, k, m, max(0, kalan), acik)
    satirlar = [header, govde, ""]
    if notu:
        satirlar.append(notu)
    satirlar.append(footer)
    metin = "\n".join(satirlar)
    etkin = max(int(budget), (len(metin) + 3) // 4 + 1)
    finish(metin, etkin)
    return 0, ""


def _cmd_read_meta(space, book_arg, page, budget, t0, parca=None):
    """Eski meta yolu (cleaned md yoksa veya `<!-- s.N -->` yoksa): kısa metinde çıktı eski davranışla aynı."""
    mfs = meta_files(space)
    if not mfs:
        sys.stderr.write("hata: vektör meta dosyası yok (index/vector/_all.meta.jsonl) — read yapılamaz.\n")
        return 1
    needle = fold(clean_text(book_arg))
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
    tam = "\n\n".join((r.get("text") or "").strip() for r in hits)
    if len(hits) == 1:
        header = f"[{book} {page_tag(hits[0])}] chunk p0={hits[0].get('p0')} p1={hits[0].get('p1')}"
    else:
        header = (f"[{book} s.{page}] {len(hits)} chunk "
                  f"(p0={hits[0].get('p0')}–p1={hits[-1].get('p1')})")
    footer = f"(s.{page} → {len(hits)} chunk; {time.time() - t0:.2f} sn · atıf: [K: {book}, s.{page}])"
    rc, hata = _read_yaz(header, tam, footer, book, page, budget, parca=parca)
    if hata:
        sys.stderr.write(hata + "\n")
    return rc


def cmd_read(space, book_arg, page_arg, budget, parca=None):
    """Sayfa/blok oku: önce cleaned/<slug>/<slug>.md içindeki `<!-- s.N -->` bloğu (tam metin);
    md yoksa veya sayfa işareti yoksa eski meta yolu (_cmd_read_meta).

    Uzun sayfa: metin `max_tokens*4` kar'lık parçalara bölünür (`--parca K`, 1-tabanlı). Kısa metin
    veya `--parca` yokken ilk parça eski çıktı biçimiyle (başlık + gövde + atıf) verilir; yalnız
    metin parça boyunu aşınca devam/parça notu eklenir."""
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
    needle = fold(clean_text(book_arg))
    if not needle:
        sys.stderr.write("hata: kitap adı boş olamaz. kullanım: python space_explore.py <space> read <kitap> <sayfa>\n")
        return 2

    cleaned = space / "cleaned"
    clean_slugs = []
    if cleaned.is_dir():
        try:
            clean_slugs = sorted(d.name for d in cleaned.iterdir()
                                 if d.is_dir() and (d / f"{d.name}.md").is_file())
        except OSError:
            clean_slugs = []
    book = None
    if clean_slugs:
        b2, _sug = resolve_book(book_arg, clean_slugs)
        if b2:
            book = b2
    if book:
        blocks = _cleaned_md_blocks(cleaned / book / f"{book}.md")
        if blocks is not None:
            hit_blocks = blocks.get(page)
            if hit_blocks:
                tam = "\n\n".join(b.strip() for b in hit_blocks)
                header = f"[{book} s.{page}] cleaned/{book}/{book}.md"
                footer = (f"(s.{page} → {len(hit_blocks)} blok; {time.time() - t0:.2f} sn · "
                          f"atıf: [K: {book}, s.{page}])")
                rc, hata = _read_yaz(header, tam, footer, book, page, budget, parca=parca)
                if hata:
                    sys.stderr.write(hata + "\n")
                return rc
            info = _meta_book_info(space, book)
            if info is None:
                info = {"chunks": 0, "maxp": (max(blocks) if blocks else 0)}
            if info["maxp"] == 0 and info["chunks"] > 0:
                txt = (f"sayfa bilgisi yok: '{book}' eserinde sayfa işareti yok (p0=0); sayfa atfı yapılamaz.\n"
                       f"bunun yerine: [K: {book}] diye atıf yapın; search \"sorgu\" · entity \"ad\" · card \"ad\" kullanın.")
            elif info["maxp"]:
                ek = f"; toplam {fmt_n(info['chunks'])} chunk" if info["chunks"] else ""
                txt = (f"bulunamadı: '{book}' s.{page} için blok yok "
                       f"(sayfa/blok aralığı 1–{info['maxp']}{ek}).")
            else:
                txt = f"bulunamadı: '{book}' s.{page} için blok yok (cleaned md'de sayfa işareti yok)."
            finish(txt, budget)
            return 0
        # cleaned md var ama <!-- s.N --> yok: meta varsa eski yol; yoksa sayfa bilgisi yok mesajı
        if not meta_files(space):
            txt = (f"sayfa bilgisi yok: '{book}' cleaned md'sinde <!-- s.N --> işareti yok ve vektör meta yok.\n"
                   f"bunun yerine: [K: {book}] diye atıf yapın; search \"sorgu\" · entity \"ad\" · card \"ad\" kullanın.")
            finish(txt, budget)
            return 0
        return _cmd_read_meta(space, book_arg, page, budget, t0, parca=parca)
    if not meta_files(space):
        if clean_slugs:
            msg = f"hata: kitap bulunamadı: '{book_arg}'."
            near = sorted(clean_slugs, key=lambda s: (-len(set(needle.split("-")) & set(fold(s).split("-"))), s))[:10]
            msg += "\nbenzer/örnek kitaplar: " + ", ".join(near)
            msg += "\nkullanım: python space_explore.py <space> read <kitap> <sayfa>  (eser listesi: books)"
            sys.stderr.write(msg + "\n")
            return 2
        sys.stderr.write("hata: vektör meta dosyası yok (index/vector/_all.meta.jsonl) — read yapılamaz.\n")
        return 1
    return _cmd_read_meta(space, book_arg, page, budget, t0, parca=parca)


# --------------------------------------------------------------------------- #
# Komut: stats
# --------------------------------------------------------------------------- #
def _hizli_satir_sayisi(path, esik_bayt=1_048_576):
    """stats için hızlı satır sayımı: büyük dosyada (>=1 MB) bayt bloklarında '\\n' sayar (C hızı);
    küçük dosyada count_lines ile birebir aynı (boş satırlar sayılmaz). Boş satır içeren büyük
    JSONL'lerde sayım boş satır kadar fazla olabilir (stats yalnız bilgi amaçlıdır)."""
    try:
        if path.stat().st_size < esik_bayt:
            return count_lines(path)
    except OSError:
        return 0
    n = 0
    son = b""
    with open(path, "rb") as f:
        while True:
            blok = f.read(4 * 1024 * 1024)
            if not blok:
                break
            n += blok.count(b"\n")
            son = blok[-1:]
    if son and son != b"\n":
        n += 1
    return n


def cmd_stats(space, budget):
    logs = space / "outputs" / "logs"
    idx = space / "index"
    vec = idx / "vector"
    boyut_onbellek = {}

    def _boyut(p):
        k = str(p)
        if k not in boyut_onbellek:
            boyut_onbellek[k] = dir_size(p)
        return boyut_onbellek[k]

    files = [
        ("index/vector/_all.meta.jsonl", vec / "_all.meta.jsonl", "lines"),
        ("index/vector/_all.npy", vec / "_all.npy", "size"),
        ("index/fact_cards/cards.jsonl", idx / "fact_cards" / "cards.jsonl", "lines"),
        ("index/fact_cards/cards.npy", idx / "fact_cards" / "cards.npy", "size"),
        ("outputs/logs/graph_entities_clean.jsonl", logs / "graph_entities_clean.jsonl", "lines"),
        ("outputs/logs/graph_edges_clean.jsonl", logs / "graph_edges_clean.jsonl", "lines"),
        ("index/toc.jsonl", idx / "toc.jsonl", "lines"),
        ("index/entity_index.tsv", idx / "entity_index.tsv", "lines_minus_header"),
        ("index/symbols.tsv", idx / "symbols.tsv", "lines_minus_header"),
        ("index/lexical.sqlite", idx / "lexical.sqlite", "size"),
        ("index/tables/tables.jsonl", idx / "tables" / "tables.jsonl", "lines"),
        ("index/slides.jsonl", idx / "slides.jsonl", "lines"),
        ("index/repo_map.md", idx / "repo_map.md", "size"),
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
            lines.append(f"{label:<42} {fmt_n(_hizli_satir_sayisi(path)):>9} {size / 1048576:>7.1f} MB")
        elif kind == "lines_minus_header":
            lines.append(f"{label:<42} {fmt_n(max(0, _hizli_satir_sayisi(path) - 1)):>9} {size / 1048576:>7.1f} MB")
        else:
            lines.append(f"{label:<42} {'-':>9} {size / 1048576:>7.1f} MB")
    cleaned = space / "cleaned"
    n_md = sum(1 for d in cleaned.iterdir() if d.is_dir() and (d / f"{d.name}.md").exists()) if cleaned.exists() else 0
    raw = space / "sources" / "raw"
    n_pdf = len(list(raw.glob("*.pdf"))) if raw.exists() else 0
    lines.append(f"{'cleaned/<kitap>/<kitap>.md':<42} {n_md:>9} {_boyut(cleaned) / 1048576:>7.1f} MB")
    lines.append(f"{'sources/raw/*.pdf':<42} {n_pdf:>9} {_boyut(raw) / 1048576:>7.1f} MB")
    for d in ("sources", "cleaned", "index", "outputs"):
        lines.append(f"  toplam {d:<32} {'':>9} {_boyut(space / d) / 1048576:>7.1f} MB")
    finish("\n".join(lines), budget)
    return 0


# --------------------------------------------------------------------------- #
# Yeni komutlar: table / slide (space_ofis) · symbol / def / repo (space_kod)
# --------------------------------------------------------------------------- #
def _modul_cagir(modname, funcname, *args, **kwargs):
    """space_ofis/space_kod'u lazy import edip komutu çağırır; her durumda str döner."""
    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    try:
        mod = importlib.import_module(modname)
    except Exception as e:
        return f"hata: {modname} modülü bulunamadı ({type(e).__name__}: {e})"
    fn = getattr(mod, funcname, None)
    if not callable(fn):
        return f"hata: {modname}.{funcname} bulunamadı"
    try:
        out = fn(*args, **kwargs)
    except Exception as e:
        return f"hata: {modname}.{funcname}: {type(e).__name__}: {e}"
    return out if isinstance(out, str) else str(out or "")


def cmd_harici(space, args):
    """table/slide/symbol/def/repo → space_ofis/space_kod (lazy). hata: → stderr + rc 1."""
    c = args.cmd
    if c == "table":
        out = _modul_cagir("space_ofis", "cmd_table", space, args.book, args.sheet,
                           range_=getattr(args, "range_", None), formula=bool(getattr(args, "formula", False)))
    elif c == "slide":
        out = _modul_cagir("space_ofis", "cmd_slide", space, args.book, args.no)
    elif c in ("symbol", "def"):
        out = _modul_cagir("space_kod", "cmd_symbol", space, args.name, limit=args.limit)
    elif c == "repo":
        out = _modul_cagir("space_kod", "cmd_repo", space, args.name, tree=args.tree,
                           symbols=args.symbols, hot=args.hot, file=args.file)
    else:
        sys.stderr.write(f"hata: bilinmeyen komut: {c}\n{USAGE}")
        return 2
    out = str(out or "")
    if out.startswith("hata:"):
        sys.stderr.write(out.rstrip("\n") + "\n")
        return 1
    finish(out, args.max_tokens)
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
    sub.add_parser("books", parents=[common], help="eser listesi (tür, chunk, sayfa)")
    p = sub.add_parser("toc", parents=[common], help="kitabın başlıkları")
    p.add_argument("book", help="kitap slug'ı")
    p.add_argument("--page", type=int, default=None, help="yalnız bu sayfadaki başlıklar")
    p = sub.add_parser("search", parents=[common], help="lexical BM25 araması")
    p.add_argument("query", help="sorgu metni")
    p.add_argument("--k", type=int, default=5, help="sonuç sayısı (varsayılan 5)")
    p.add_argument("--kind", default=None,
                   help="tür süzgeci: code (py+repo), py, repo, xlsx, book (varsayılan: tümü)")
    p = sub.add_parser("card", parents=[common], help="fact-card arama")
    p.add_argument("name", help="kart/varlık adı (parça)")
    p = sub.add_parser("entity", parents=[common], help="graf varlığı + ilişkileri")
    p.add_argument("name", help="varlık adı (parça)")
    p = sub.add_parser("read", parents=[common], help="sayfa/blok tam metni (cleaned md → meta)")
    p.add_argument("book", help="eser slug'ı")
    p.add_argument("page", help="sayfa/blok numarası")
    p.add_argument("--parca", type=int, default=None, metavar="N",
                   help="uzun sayfada N. parça (1-tabanlı; parça boyu --max-tokens*4 kar)")
    p = sub.add_parser("table", parents=[common], help="tablo/sheet kesiti (space_ofis)")
    p.add_argument("book", help="eser slug'ı")
    p.add_argument("sheet", help="sayfa no veya sheet adı")
    p.add_argument("--range", dest="range_", default=None, metavar="A1:D10", help="hücre aralığı")
    p.add_argument("--formula", action="store_true", help="yalnız formül satırları")
    p = sub.add_parser("slide", parents=[common], help="slayt içeriği (space_ofis)")
    p.add_argument("book", help="sunum slug'ı")
    p.add_argument("no", help="slayt numarası (1-tabanlı)")
    for ad in ("symbol", "def"):
        p = sub.add_parser(ad, parents=[common], help="sembol yeri/tanımı (index/symbols.tsv)")
        p.add_argument("name", help="sembol adı (parça)")
        p.add_argument("--limit", type=int, default=10, help="en fazla sonuç (varsayılan 10)")
    p = sub.add_parser("repo", parents=[common], help="repo haritası / dilim (index/repos)")
    p.add_argument("name", help="repo slug'ı (parça)")
    p.add_argument("--tree", action="store_true", help="dosya ağacı")
    p.add_argument("--hot", action="store_true", help="git'te sıcak dosyalar")
    p.add_argument("--file", default=None, metavar="YOL", help="tek dosya özeti")
    p.add_argument("--symbols", default=None, metavar="AD", help="repoda sembol arama")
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
        return cmd_search(space, args.query, args.k, args.max_tokens, kind_filter=getattr(args, "kind", None))
    if cmd == "card":
        return cmd_card(space, args.name, args.max_tokens)
    if cmd == "entity":
        return cmd_entity(space, args.name, args.max_tokens)
    if cmd == "read":
        return cmd_read(space, args.book, args.page, args.max_tokens, parca=getattr(args, "parca", None))
    if cmd in ("table", "slide", "symbol", "def", "repo"):
        return cmd_harici(space, args)
    if cmd == "stats":
        return cmd_stats(space, args.max_tokens)
    sys.stderr.write(f"hata: bilinmeyen komut: {cmd}\n{USAGE}")
    return 2


if __name__ == "__main__":
    sys.exit(main())

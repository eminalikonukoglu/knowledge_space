#!/usr/bin/env python3
"""KOVAN — space paketi üretici (sadece stdlib; GPU/torch/numpy gerekmez).

Bir KOVAN space klasörüne, bir agent'ın context'ini doldurmadan gezinebilmesi için
hafif bir "paket" yazar:

  manifest.json            sürüm, tarih, sayımlar, boyutlar, kitap tablosu, notlar
  index/space_map.json     kompakt harita: katmanlar + kitaplar + en yüksek dereceli 100 varlık + ipuçları
  index/toc.jsonl          kitap–sayfa–başlık (cleaned/<kitap>/<kitap>.md; <!-- s.N --> işaretleri izlenir)
  index/entity_index.tsv   name, type, degree, books (en fazla 2), desc (90 kar)
  SPACE_GUIDE.md           agent giriş rehberi (templates/SPACE_GUIDE.template.md'den)
  README.md                space README'si (güncel, kısa)

Kullanım:
  python space_pack.py <space_kökü> [--max-entities N]

Tüm çıktılar UTF-8'dir; `generated_at` dışında deterministiktir ve tekrar koşulabilir (idempotent).
"""
import argparse
import json
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

FORMAT_VERSION = "kovan-space/1"
GENERATOR = "space_pack.py"
TOP_N = 100  # space_map.json'daki en yüksek dereceli varlık sayısı
PACK_INDEX_FILES = ("space_map.json", "toc.jsonl", "entity_index.tsv")  # index/ altına yazılan paket dosyaları


# --------------------------------------------------------------------------- #
# Normalizasyon / küçük yardımcılar
# --------------------------------------------------------------------------- #
def _build_fold_table():
    """Türkçe + Latin diakritiklerini ASCII'ye indirger (ş→s, ğ→g, ü→u, ç→c, ö→o, ı→i…)."""
    tbl = {"ı": "i", "\u0307": None}  # ı→i ; İ.casefold() = i + U+0307 (birleşen nokta) → sil
    for cp in range(0x00C0, 0x0250):
        ch = chr(cp)
        base = "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c))
        if base != ch and base.isascii() and base.isalpha():
            tbl[ch] = base
    return str.maketrans(tbl)


FOLD_TABLE = _build_fold_table()


def fold(s):
    """Türkçe-duyarlı katlama: İ/I/ı/i → i, diakritikler sadeleşir (ucak == Uçak)."""
    return (s or "").casefold().translate(FOLD_TABLE)


def clean_cell(s):
    """TSV/tek satır hücresi: sekme ve satır sonlarını boşluğa çevirir, boşlukları toparlar."""
    return re.sub(r"\s+", " ", (s or "").replace("\t", " ")).strip()


def cut_text(s, n):
    """n karaktere kırp (kırpıldıysa son karakter '…' olur, toplam uzunluk n)."""
    s = clean_cell(s)
    if n <= 0 or len(s) <= n:
        return s
    return s[: n - 1].rstrip() + "…"


def fmt_n(n):
    return f"{n:,}".replace(",", ".")


def md_path(space, slug):
    return space / "cleaned" / slug / f"{slug}.md"


def meta_toc_path(space, slug):
    """cleaned/<slug>/*_meta.json (marker meta dosyası; eski slug adıyla da olabilir)."""
    d = space / "cleaned" / slug
    if not d.is_dir():
        return None
    cands = sorted(d.glob("*_meta.json"))
    return cands[0] if cands else None


# --------------------------------------------------------------------------- #
# config.yaml (basit regex; PyYAML yok)
# --------------------------------------------------------------------------- #
def _unquote_yaml(v):
    v = v.strip()
    if v[:1] in ("'", '"'):
        q = v[0]
        end = v.find(q, 1)
        return v[1:end] if end > 0 else v.strip(q)
    return re.sub(r"\s+#.*$", "", v).strip()


def read_config(space):
    slug, title = space.name, ""
    cfg = space / "config.yaml"
    if cfg.exists():
        txt = cfg.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"(?m)^slug:[ \t]*(.+?)[ \t]*$", txt)
        if m and _unquote_yaml(m.group(1)):
            slug = _unquote_yaml(m.group(1))
        m = re.search(r"(?m)^title:[ \t]*(.+?)[ \t]*$", txt)
        if m:
            title = _unquote_yaml(m.group(1))
    return slug, title or slug


# --------------------------------------------------------------------------- #
# Dosya sayımları
# --------------------------------------------------------------------------- #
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


def meta_files(space):
    vec = space / "index" / "vector"
    allm = vec / "_all.meta.jsonl"
    if allm.exists():
        return [allm]
    return sorted(vec.glob("*.meta.jsonl")) if vec.exists() else []


# --------------------------------------------------------------------------- #
# Meta taraması: kitap başına chunk / sayfa / örnek sayfa
# --------------------------------------------------------------------------- #
def scan_meta(space):
    books, total, zero_page = {}, 0, 0
    for mf in meta_files(space):
        with open(mf, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                total += 1
                slug = (r.get("book") or "").strip()
                if not slug:
                    continue
                b = books.setdefault(slug, {"chunks": 0, "pages": 0, "p0s": []})
                b["chunks"] += 1
                p1 = r.get("p1") or 0
                if isinstance(p1, int) and p1 > b["pages"]:
                    b["pages"] = p1
                p0 = r.get("p0") or 0
                b["p0s"].append(p0 if isinstance(p0, int) else 0)
                if not p0:
                    zero_page += 1
    for b in books.values():
        p0s = b.pop("p0s")
        mid = p0s[len(p0s) // 2] if p0s else 0
        if not mid:
            mid = next((p for p in p0s if p), 0)
        b["sample_page"] = mid
    return books, total, zero_page


# --------------------------------------------------------------------------- #
# Graf taraması: ada göre birleştirilmiş varlıklar + kenarlardan derece
# --------------------------------------------------------------------------- #
def scan_graph(space):
    logs = space / "outputs" / "logs"
    ents_path = logs / "graph_entities_clean.jsonl"
    edges_path = logs / "graph_edges_clean.jsonl"

    deg = Counter()                       # fold(ad) -> ilişki sayısı (uçta geçme)
    edge_books = defaultdict(Counter)     # fold(ad) -> {kitap: kenar sayısı}
    if edges_path.exists():
        with open(edges_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                a = fold((r.get("from") or "").strip())
                b = fold((r.get("to") or "").strip())
                if not a or not b:
                    continue
                file_ = (r.get("file") or "").strip()
                deg[a] += 1
                if file_:
                    edge_books[a][file_] += 1
                if b != a:
                    deg[b] += 1
                    if file_:
                        edge_books[b][file_] += 1

    ents = {}                             # fold(ad) -> {names, types, books, descs}
    book_ent = Counter()                  # kitap -> varlık kayıt sayısı
    if ents_path.exists():
        with open(ents_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                nm = (r.get("name") or "").strip()
                if not nm:
                    continue
                k = fold(nm)
                file_ = (r.get("file") or "").strip()
                if file_:
                    book_ent[file_] += 1
                d = ents.get(k)
                if d is None:
                    d = ents[k] = {"names": Counter(), "types": Counter(),
                                   "books": Counter(), "descs": []}
                d["names"][nm] += 1
                typ = clean_cell(r.get("type") or "") or "?"
                d["types"][typ] += 1
                if file_:
                    d["books"][file_] += 1
                ds = clean_cell(r.get("desc") or "")
                if ds:
                    d["descs"].append((file_, ds))

    rows = []
    for k, d in ents.items():
        # görünen ad: en sık varyant; eşitlikte Türkçe diakritikli varyant (Uçak > Ucak), sonra alfabetik
        name = sorted(d["names"].items(),
                      key=lambda x: (-x[1], -sum(1 for ch in x[0] if ord(ch) > 127), x[0]))[0][0]
        typ = sorted(d["types"].items(), key=lambda x: (-x[1], x[0]))[0][0]
        bk = d["books"] if d["books"] else edge_books.get(k, Counter())
        ordered = sorted(bk.items(), key=lambda x: (-x[1], x[0]))
        top_book = ordered[0][0] if ordered else ""
        desc = ""
        for fb, ds in d["descs"]:
            if fb == top_book:
                desc = ds
                break
        if not desc and d["descs"]:
            desc = d["descs"][0][1]
        rows.append({
            "key": k,
            "name": name,
            "type": typ,
            "degree": int(deg.get(k, 0)),
            "books": [b for b, _ in ordered][:2],
            "desc": desc,
        })
    rows.sort(key=lambda r: (-r["degree"], r["key"], r["name"]))
    return rows, book_ent


# --------------------------------------------------------------------------- #
# TOC: cleaned/<kitap>/<kitap>.md → (sayfa, düzey, başlık)
# --------------------------------------------------------------------------- #
PAGE_RE = re.compile(r"<!--\s*s\.(\d+)\s*-->")
HEAD_RE = re.compile(r"^[ \t]{0,3}(#{1,3})[ \t]+(.*?)[ \t]*$")
FENCE_RE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")
TAG_RE = re.compile(r"<[^>]+>")
IMG_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
ESC_RE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|>~])")


def clean_title(t):
    """Başlıktaki markdown/HTML artıklarını temizler, 200 karaktere kırpar."""
    t = TAG_RE.sub(" ", t or "")
    t = IMG_RE.sub(r"\1", t)
    t = LINK_RE.sub(r"\1", t)
    t = ESC_RE.sub(r"\1", t)
    t = re.sub(r"[*_`~]+", "", t)                 # kalın/italik/kod vurguları
    t = re.sub(r"[ \t]+#+[ \t]*$", "", t)         # kapanış # işaretleri
    t = t.strip().strip("#").strip()
    t = re.sub(r"\s+", " ", t)
    if len(t) > 200:
        t = t[:200].rstrip()
    return t


def extract_toc(md_text):
    """Markdown metninden [(page, level, title, is_doc_title)].

    - `<!-- s.N -->` işaretleri izlenir; başlık, kendisinden önceki son işaretin sayfasını alır.
    - Sayfa işareti olmayan dosyalarda page=0 (sayfa bilgisi yok; chunk p0=0 kuralıyla uyumlu).
    - Sayfa işaretli (pypdf/native) dosyalarda işaretlerden SONRA gelen `#` (H1) satırları
      kod/OCR artığıdır (ör. "# define N 3", "# weight of 165") → atlanır. Belge başlığı
      (işaretlerden önceki ilk H1) ve varsa ##/### başlıkları korunur.
    - Kod çitleri (``` / ~~~) içindeki satırlar başlık sayılmaz.
    """
    first_m = PAGE_RE.search(md_text)
    has_pages = first_m is not None
    first_page = int(first_m.group(1)) if first_m else 0
    rows = []
    page = None
    in_fence, fence_ch = False, ""
    seen_heading = False
    for raw in md_text.splitlines():
        line = raw
        marks = list(PAGE_RE.finditer(line))
        if marks:
            page = int(marks[-1].group(1))
            line = line[marks[-1].end():]
        fm = FENCE_RE.match(line)
        if fm:
            ch = fm.group(1)[0]
            if not in_fence:
                in_fence, fence_ch = True, ch
            elif ch == fence_ch:
                in_fence, fence_ch = False, ""
            continue
        if in_fence:
            continue
        m = HEAD_RE.match(line)
        if not m:
            continue
        level = len(m.group(1))
        title = clean_title(m.group(2))
        if len(title) < 2 or not any(c.isalpha() for c in title):
            continue
        is_doc_title = (level == 1 and page is None and not seen_heading)
        if has_pages and level == 1 and page is not None:
            continue
        seen_heading = True
        rows.append((page if page is not None else first_page, level, title, is_doc_title))
    return rows


def _toc_norm(title):
    """Başlık karşılaştırma anahtarı: fold + alnum-dışı → boşluk."""
    return re.sub(r"[^a-z0-9]+", " ", fold(title or "")).strip()


def extract_meta_toc(meta):
    """_meta.json table_of_contents → [(page, level, title)] (page = page_id + 1).

    - Başlıklar clean_title ile temizlenir (HTML/markdown vurguları, 200 kar).
    - heading_level 1..6 değilse 2; page_id negatif/tam sayı değilse page=0.
    - Tekrarlar (aynı sayfa + aynı normalize başlık) atılır; sıra meta sırasıdır.
    """
    rows, seen = [], set()
    toc = meta.get("table_of_contents") if isinstance(meta, dict) else None
    if not isinstance(toc, list):
        return rows
    for e in toc:
        if not isinstance(e, dict):
            continue
        title = clean_title(e.get("title") or "")
        if len(title) < 2 or not any(c.isalpha() for c in title):
            continue
        pid = e.get("page_id")
        page = pid + 1 if isinstance(pid, int) and not isinstance(pid, bool) and pid >= 0 else 0
        lvl = e.get("heading_level")
        level = lvl if isinstance(lvl, int) and not isinstance(lvl, bool) and 1 <= lvl <= 6 else 2
        key = (page, _toc_norm(title))
        if key in seen:
            continue
        seen.add(key)
        rows.append((page, level, title))
    return rows


def merge_toc_rows(md_rows, meta_rows):
    """md başlıkları (page, level, title, is_doc_title) + marker meta TOC (page, level, title).

    - meta_rows yoksa md_rows aynen döner (eski davranış).
    - meta_rows varsa: meta satırları temel alınır; md'de olup meta'da olmayan başlıklar
      eklenir. Aynı sayfadaki aynı/parçalı başlıklar (ör. md'de iki satıra bölünmüş
      "Part Five" + "Data Links" ↔ meta "Part Five Data Links") tekrar sayılmaz.
    - Sonuç (page, level) sıralıdır; eşitlikte özgün sıra korunur (deterministik).
    """
    if not meta_rows:
        return list(md_rows)
    rows = [(page, level, title, False) for page, level, title in meta_rows]
    meta_toks = defaultdict(list)      # page -> [normalize başlık token listesi]
    meta_keys = set()
    for page, _level, title in meta_rows:
        nt = _toc_norm(title)
        meta_keys.add((page, nt))
        meta_toks[page].append(tuple(nt.split()))
    seen_md = set()
    for page, level, title, is_doc in md_rows:
        nt = _toc_norm(title)
        if not nt or (page, nt) in meta_keys or (page, nt) in seen_md:
            continue
        toks = tuple(nt.split())
        covered = False
        for mt in meta_toks.get(page, ()):
            n = len(toks)
            if n and any(mt[i:i + n] == toks for i in range(len(mt) - n + 1)):
                covered = True
                break
        if covered:
            continue
        seen_md.add((page, nt))
        rows.append((page, level, title, is_doc))
    rows.sort(key=lambda r: (r[0], r[1]))
    return rows


def scan_toc(space, book_slugs):
    toc, info = [], {}
    for slug in sorted(book_slugs):
        p = md_path(space, slug)
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        md_rows = extract_toc(text)
        meta_rows = []
        mp = meta_toc_path(space, slug)
        if mp is not None:
            try:
                meta = json.loads(mp.read_text(encoding="utf-8", errors="replace"))
                meta_rows = extract_meta_toc(meta)
            except Exception:
                meta_rows = []
        rows = merge_toc_rows(md_rows, meta_rows)
        info[slug] = {
            "rows": len(rows),
            "sections": sum(1 for r in rows if not r[3]),
            "has_pages": PAGE_RE.search(text) is not None,
            "meta_rows": len(meta_rows),
        }
        for page, level, title, _dt in rows:
            toc.append({"book": slug, "page": page, "level": level, "title": title})
    return toc, info


# --------------------------------------------------------------------------- #
# Şablonlar (templates/SPACE_GUIDE.template.md yoksa gömülü kopya kullanılır)
# --------------------------------------------------------------------------- #
FALLBACK_GUIDE_TEMPLATE = """# SPACE_GUIDE — {{slug}}

> **{{title}}** · `kovan-space/1` · üretim {{generated_at}} (`space_pack.py`)

Bu klasör bir **KOVAN space**'tir: {{books}} kitabın Markdown metinleri, vektör indeksi,
bilgi grafiği ve fact-card'ları tek klasörde durur. İçinde **GPU'suz, sadece stdlib**
bir gezginle (`space_explore.py`) gezilir.

## Ne nerede?

| Katman | Yol | İçerik |
|---|---|---|
| metin | `cleaned/<kitap>/<kitap>.md` | Markdown; sayfa işaretleri `<!-- s.N -->` ({{books_with_pages}}/{{books}} kitapta var) |
| vektör | `index/vector/_all.meta.jsonl` + `_all.npy` | {{chunks}} chunk `{book,p0,p1,text}` · `_all.npy` bge-m3 1024d (GPU'lu arama) |
| graf | `outputs/logs/graph_entities_clean.jsonl` + `graph_edges_clean.jsonl` | {{entities}} varlık `{h,file,name,type,desc}` · {{relations}} ilişki `{h,file,from,to,type,evidence}` |
| kart | `index/fact_cards/cards.jsonl` + `cards.npy` (+ `cards.pages.tsv`) | {{cards}} kart `{name,type,text,books,deg}` · sayfa önerileri `cards.pages.tsv` (varsa; `space_explore.py card <ad>`) |
| ham | `sources/raw/*.pdf` | {{pdfs}} PDF (taşımada çıkarılabilir) |
| paket | `manifest.json` · `index/space_map.json` · `index/toc.jsonl` · `index/entity_index.tsv` | bu paketle üretilen harita/dizinler |

Büyük dosyaları (`_all.meta.jsonl`, `cards.jsonl`, graf jsonl'leri) doğrudan okuma; context'i
doldurur. Aşağıdaki komutları kullan.

## GPU'suz keşif — `space_explore.py`

Script runtime'ın `scripts/` klasöründedir (bu space'in üst klasöründe `runtime/` kuruluysa
`python ..\\runtime\\scripts\\space_explore.py . <komut>`; değilse `space_explore.py`'yi yanına kopyala).

```bash
python space_explore.py . overview                       # sayılar + katmanlar + ipuçları
python space_explore.py . books                          # kitap, chunk, sayfa, md KB, PDF
python space_explore.py . toc {{ex_toc_book}}            # başlıklar (bölüm başlığı {{toc_section_books}}/{{books}} kitapta)
python space_explore.py . search "{{ex_query}}" --k 5    # lexical BM25 (Türkçe-duyarlı, diakritik-duyarsız)
python space_explore.py . card "{{ex_entity}}"           # fact-card (en fazla 3)
python space_explore.py . entity "{{ex_entity}}"         # graf varlığı + ilişkiler (en fazla 10)
python space_explore.py . read {{ex_book}} {{ex_page}}   # sayfanın tam metni
python space_explore.py . stats                          # dosya bazlı sayımlar
```

- İlk argüman space klasörüdür (`.` = bu klasör).
- Her komut sonunda `[~N token]` tahmini basar; `--max-tokens N` (varsayılan **1200** ≈ 4.800 kar)
  çıktıyı keser ve `[kırpıldı]` notu düşer. Token bütçeni korumak için küçük tut (ör. 600–1200).
- `search` yalnız chunk metnine bakar (LEXICAL, embedding yok). Chunk metinleri ağırlıklı
  İngilizcedir; Türkçe kavram adları için `card` / `entity` daha zengindir.
- `toc` çoğu kitapta yalnız belge başlığı döndürür (bu space'te bölüm başlığı {{toc_section_books}} kitapta var);
  o kitaplarda `search` + `read` kullan.

## Önerilen akış: overview → search → card/read

1. `overview` — space'in sayıları, katmanları (manifest yoksa anlık hesaplar).
2. `books` / `toc <kitap>` — hangi kitaplar var, sayfa aralıkları.
3. `search "<soru>"` — en iyi {{k}} chunk; her sonuçta skor, `kitap s.X` ve ~300 kar bağlam.
4. `card "<ad>"` / `entity "<ad>"` — kavramın özeti, kitap(lar)ı, graf ilişkileri + kanıt alıntısı.
5. `read <kitap> <sayfa>` — ilgili sayfanın tam chunk metni (token sınırıyla).

## Atıf biçimi

Cevaplarında kaynağı `[K: kitap, s.X]` diye göster — ör. `[K: {{ex_book}}, s.{{ex_page}}]`.
Sayfa bilgisi yoksa (p0=0) `[K: kitap]` yaz; `search` bağlamı + `card` metni yeterlidir.

## GPU'lu soru-cevap (opsiyonel)

{{gpu_note}}
"""


def render_template(tpl, vals):
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(vals.get(m.group(1), m.group(0))), tpl)


def load_guide_template():
    cand = Path(__file__).resolve().parent.parent / "templates" / "SPACE_GUIDE.template.md"
    if cand.exists():
        return cand.read_text(encoding="utf-8")
    return FALLBACK_GUIDE_TEMPLATE


def run_space_dir(space):
    """space'in yanında/üstünde runtime kurulu mu? → runtime/scripts yolu ya da None."""
    cands = [
        space / "runtime",
        space.parent / "runtime",
        space.parent.parent / "runtime",
    ]
    for c in cands:
        if (c / "scripts" / "ask_kovan.py").exists():
            return c
    return None


def build_readme(vals):
    return f"""# {vals['slug']} — {vals['title']}

KOVAN space'i (`kovan-space/1`; paket: {vals['generated_at']}, `space_pack.py`).
**Agent isen önce [`SPACE_GUIDE.md`](SPACE_GUIDE.md) oku.** Kompakt harita: `index/space_map.json`,
sayımlar: `manifest.json`.

**İçerik:** {vals['books']} kitap · {vals['chunks']} chunk · {vals['entities']} varlık · {vals['relations']} ilişki · {vals['cards']} fact-card · {vals['pdfs']} ham PDF.

## Hızlı başlangıç
- **GPU'suz gezinme** (`space_explore.py`, sadece stdlib; runtime `scripts/` klasöründe):
  `python space_explore.py . overview` → `books` → `search "soru"` → `card "ad"` / `entity "ad"` / `read <kitap> <sayfa>` → `stats`.
  Her komut `--max-tokens N` (varsayılan 1200) ile kırpılır ve sonunda `[~N token]` basar.
- **Paketi yenile:** `python space_pack.py <bu-klasör>` → `manifest.json`, `SPACE_GUIDE.md`,
  `index/space_map.json`, `index/toc.jsonl`, `index/entity_index.tsv`, `README.md`.
- **GPU'lu soru-cevap:** bir üst klasördeki `runtime/scripts/ask_kovan.py "soru"` veya
  `hybrid_ask.py "soru"` (torch + bge-m3 + reranker + LLM anahtarı gerekir; GPU yoksa çalışmaz).

## Klasörler
| Yol | İçerik |
|---|---|
| `sources/` | ham kaynaklar: `raw/*.pdf`, `manifest.yaml`, `kitap_listesi.csv` |
| `cleaned/` | kitap başına Markdown: `<kitap>/<kitap>.md` (sayfa işaretleri `<!-- s.N -->`) |
| `index/vector/` | `_all.meta.jsonl` (chunk metni + sayfa) + `_all.npy` (bge-m3 1024d) |
| `index/fact_cards/` | `cards.jsonl` + `cards.npy` (bge-m3 vektörleri) + `cards.pages.tsv` (kart→sayfa önerileri, varsa) |
| `index/lightrag/` | LightRAG deposu (hibrit fallback) |
| `index/space_map.json` · `index/toc.jsonl` · `index/entity_index.tsv` | bu paketin gezinme dosyaları |
| `outputs/logs/` | `graph_entities_clean.jsonl`, `graph_edges_clean.jsonl`, marker logları |
| `outputs/raporlar/` · `outputs/testler/` | koşu raporları ve test sonuçları |
| `eval/questions.yaml` | altın soru seti |
| `config.yaml` · `ontology.yaml` · `persona.md` | petek ayarları, alan sözlüğü, uzman kimliği |

**Atıf biçimi:** `[K: kitap, s.X]` (sayfa yoksa `[K: kitap]`).
"""


# --------------------------------------------------------------------------- #
# Ana akış
# --------------------------------------------------------------------------- #
def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    ap = argparse.ArgumentParser(
        description="KOVAN space paketi üretir: manifest.json, SPACE_GUIDE.md, README.md, "
                    "index/space_map.json, index/toc.jsonl, index/entity_index.tsv (stdlib; GPU'suz).")
    ap.add_argument("space", help="space kök klasörü (manifest.json, cleaned/, index/ bu klasörde)")
    ap.add_argument("--max-entities", type=int, default=0,
                    help="entity_index.tsv için en fazla satır (0 = hepsi; varsayılan)")
    args = ap.parse_args(argv)
    if args.max_entities < 0:
        ap.error("--max-entities negatif olamaz")

    space = Path(args.space).expanduser().resolve()
    if not space.is_dir():
        ap.error(f"space klasörü bulunamadı: {space}")
    t0 = time.time()
    index_dir = space / "index"
    index_dir.mkdir(parents=True, exist_ok=True)

    slug, title = read_config(space)
    generated_at = datetime.now().isoformat(timespec="seconds")

    # --- 1) meta / kitaplar -------------------------------------------------
    meta_books, meta_total, zero_page_chunks = scan_meta(space)
    clean_slugs = sorted(d.name for d in (space / "cleaned").iterdir()
                         if d.is_dir() and (d / f"{d.name}.md").exists()) if (space / "cleaned").exists() else []
    raw_dir = space / "sources" / "raw"
    raw_slugs = sorted(p.stem for p in raw_dir.glob("*.pdf")) if raw_dir.exists() else []
    print(f"meta: {fmt_n(meta_total)} chunk / {len(meta_books)} kitap (p0=0 chunk: {fmt_n(zero_page_chunks)})", flush=True)

    # --- 2) graf -------------------------------------------------------------
    ent_rows, book_ent = scan_graph(space)
    logs = space / "outputs" / "logs"
    edges_path = logs / "graph_edges_clean.jsonl"
    ents_path = logs / "graph_entities_clean.jsonl"
    cards_path = index_dir / "fact_cards" / "cards.jsonl"
    n_entities = count_lines(ents_path)
    n_relations = count_lines(edges_path)
    n_cards = count_lines(cards_path)
    print(f"graf: {fmt_n(n_entities)} varlık kaydı → {fmt_n(len(ent_rows))} tekil ad · {fmt_n(n_relations)} ilişki · {fmt_n(n_cards)} kart",
          flush=True)

    # --- 3) kitaplar (meta ∪ cleaned ∪ graf ∪ raw) --------------------------
    all_slugs = sorted(set(meta_books) | set(clean_slugs) | set(book_ent) | set(raw_slugs))
    books = []
    for s in all_slugs:
        mb = meta_books.get(s, {"chunks": 0, "pages": 0, "sample_page": 0})
        p = md_path(space, s)
        books.append({
            "slug": s,
            "chunks": mb["chunks"],
            "entities": int(book_ent.get(s, 0)),
            "has_raw_pdf": (raw_dir / f"{s}.pdf").exists(),
            "md_bytes": p.stat().st_size if p.exists() else 0,
            "pages": mb["pages"],
        })

    # --- 4) TOC --------------------------------------------------------------
    toc_rows, toc_info = scan_toc(space, all_slugs)
    section_books = sorted(b for b, i in toc_info.items() if i["sections"] > 0)
    title_only_books = sorted(b for b, i in toc_info.items() if i["rows"] > 0 and i["sections"] == 0)
    no_toc_books = sorted(b for b in all_slugs if toc_info.get(b, {}).get("rows", 0) == 0)
    print(f"toc: {fmt_n(len(toc_rows))} satır · bölüm başlığı olan kitap: {len(section_books)}/{len(books)}"
          + (f" ({', '.join(section_books)})" if section_books else ""), flush=True)

    # --- 5) sayımlar / boyutlar ---------------------------------------------
    mfs = meta_files(space)
    n_chunks = sum(count_lines(m) for m in mfs) if mfs else 0
    counts = {
        "books": len(books),
        "chunks": n_chunks,
        "entities": n_entities,
        "relations": n_relations,
        "cards": n_cards,
    }
    # index boyutu: paketin kendi 3 dosyası hariç diğerleri + birazdan yazılacak yeni paket dosyaları
    index_other = dir_size(index_dir) - sum(
        (index_dir / f).stat().st_size for f in PACK_INDEX_FILES if (index_dir / f).exists())
    sizes_mb = {
        "sources": round(dir_size(space / "sources") / 1048576, 1),
        "cleaned": round(dir_size(space / "cleaned") / 1048576, 1),
        "index": round(index_other / 1048576, 1),
        "outputs": round(dir_size(space / "outputs") / 1048576, 1),
    }

    # --- 6) notlar -----------------------------------------------------------
    notes = []
    meta_toc_books = sorted(b for b, i in toc_info.items() if i.get("meta_rows", 0) > 0)
    meta_toc_note = (
        f" {len(meta_toc_books)} kitapta cleaned/<kitap>/*_meta.json table_of_contents'undan (title, heading_level, "
        f"page_id → sayfa=page_id+1) bölüm başlıkları eklendi/tekmil edildi: {', '.join(meta_toc_books)}."
        if meta_toc_books else ""
    )
    if section_books:
        notes.append(
            f"toc: {fmt_n(len(toc_rows))} satır; {len(section_books)}/{len(books)} kitapta bölüm başlığı var "
            f"({', '.join(section_books)}). " +
            (f"{len(title_only_books)} kitapta yalnız belge başlığı (# <slug>) var; " if title_only_books else "") +
            "sayfa işaretli (pypdf/native) dosyalarda işaretlerden sonraki # satırları kod/OCR artığı sayılıp atıldı; "
            "sayfa işareti olmayan kitaplarda page=0 (sayfa bilgisi yok)." + meta_toc_note
        )
    else:
        notes.append(f"toc: {fmt_n(len(toc_rows))} satır; hiçbir kitapta bölüm başlığı bulunamadı (cleaned md'de # / ## / ### yok)." + meta_toc_note)
    if no_toc_books:
        notes.append(f"toc: başlığı olmayan {len(no_toc_books)} kitap (toc.jsonl'a satır yazılmadı): {', '.join(no_toc_books)}.")
    zero_books = sorted(s for s, mb in meta_books.items() if mb["chunks"] and mb["pages"] == 0)
    if zero_page_chunks:
        notes.append(
            f"sayfa bilgisi olmayan chunk: {fmt_n(zero_page_chunks)} / {fmt_n(n_chunks)} "
            f"({len(zero_books)} kitap: {', '.join(zero_books)}; p0=0 → [K: kitap] ile atıf yapın)."
        )
    no_pdf = [b["slug"] for b in books if not b["has_raw_pdf"]]
    notes.append(f"sources/raw: {len(raw_slugs)} PDF; ham PDF'i olmayan {len(no_pdf)} kitap: {', '.join(no_pdf) if no_pdf else 'yok'}."
                 if no_pdf else f"sources/raw: {len(raw_slugs)} PDF (tüm kitapların ham PDF'i var).")
    cards_pages = index_dir / "fact_cards" / "cards.pages.tsv"
    if cards_pages.exists():
        cp_n = max(0, count_lines(cards_pages) - 1)
        notes.append(f"fact_cards: {fmt_n(n_cards)} kart; kart→sayfa önerileri index/fact_cards/cards.pages.tsv ({fmt_n(cp_n)} satır).")
    else:
        notes.append(f"fact_cards: {fmt_n(n_cards)} kart; sayfa referansı yok (yalnız kitap adı: books alanı).")
    notes.append(
        f"entity_index.tsv: {fmt_n(len(ent_rows))} tekil varlık adı ({fmt_n(n_entities)} kayıt); derece "
        "graph_edges_clean.jsonl'den ada göre (Türkçe-duyarlı fold) hesaplandı; sütunlar: name, type, degree, "
        "books (en fazla 2), desc (90 kar)."
    )
    notes.append("Gezinme: python space_explore.py <space> overview|books|toc|search|card|entity|read|stats (stdlib, GPU'suz).")

    layers = {
        "vector": "index/vector/_all.*",
        "graph": "outputs/logs/graph_*_clean.jsonl",
        "cards": "index/fact_cards/cards.*",
    }

    manifest = {
        "format_version": FORMAT_VERSION,
        "slug": slug,
        "title": title,
        "generated_at": generated_at,
        "generator": GENERATOR,
        "counts": counts,
        "sizes_mb": sizes_mb,
        "books": books,
        "layers": layers,
        "notes": notes,
    }

    # --- 7) space_map.json ---------------------------------------------------
    top_entities = [{"name": r["name"], "type": r["type"], "degree": r["degree"], "books": r["books"]}
                    for r in ent_rows[:TOP_N]]
    ex_book, ex_page, ex_query, ex_entity, ex_toc_book = "", "", "", "", ""
    with_pages = [b for b in books if b["chunks"] and b["pages"] > 0 and meta_books.get(b["slug"], {}).get("sample_page")]
    if with_pages:
        eb = max(with_pages, key=lambda b: (b["chunks"], b["slug"]))
        ex_book = eb["slug"]
        ex_page = str(meta_books[ex_book]["sample_page"])
    elif books:
        ex_book = books[0]["slug"]
    if section_books:
        ex_toc_book = max(section_books, key=lambda s: (toc_info[s]["sections"], s))
    else:
        ex_toc_book = ex_book
    if top_entities:
        ex_entity = top_entities[0]["name"]
    ex_query = "phugoid mode" if any("phugoid" in fold(r["name"]) for r in ent_rows[:2000]) else (ex_entity or "search")

    guide_vals = {
        "slug": slug,
        "title": title,
        "generated_at": generated_at,
        "books": fmt_n(counts["books"]),
        "chunks": fmt_n(counts["chunks"]),
        "entities": fmt_n(counts["entities"]),
        "relations": fmt_n(counts["relations"]),
        "cards": fmt_n(counts["cards"]),
        "pdfs": str(len(raw_slugs)),
        "books_with_pages": str(sum(1 for b in books if b["pages"] > 0)),
        "toc_section_books": str(len(section_books)),
        "toc_lines": fmt_n(len(toc_rows)),
        "ex_book": ex_book or "<kitap>",
        "ex_toc_book": ex_toc_book or ex_book or "<kitap>",
        "ex_page": ex_page or "<sayfa>",
        "ex_query": ex_query,
        "ex_entity": ex_entity or "<ad>",
        "k": "5",
        "sources_mb": str(sizes_mb["sources"]),
        "gpu_note": "",
    }
    rt = run_space_dir(space)
    if rt:
        guide_vals["gpu_note"] = (
            "Bu makinede runtime bulundu (`" + str(rt) + "`): torch + bge-m3 + bge-reranker-v2-m3 + LLM anahtarı "
            "gerekir.\n\n```bash\npython \"" + str(rt / "scripts" / "ask_kovan.py") + "\" \"soru\"     "
            "# vektör arama → rerank → atıflı cevap\npython \"" + str(rt / "scripts" / "hybrid_ask.py") + "\" \"soru\"    "
            "# KOVAN-native + LightRAG fallback\n```\n\nGPU yoksa bu komutlar çalışmaz; yukarıdaki GPU'suz akışı kullanın."
        )
    else:
        guide_vals["gpu_note"] = (
            "Bir üst klasörde `runtime/` kuruluysa (torch + `BAAI/bge-m3` + `BAAI/bge-reranker-v2-m3` + "
            "LLM anahtarı `.env`):\n\n```bash\npython ..\\runtime\\scripts\\ask_kovan.py \"soru\"     "
            "# vektör arama → rerank → atıflı cevap\npython ..\\runtime\\scripts\\hybrid_ask.py \"soru\"    "
            "# KOVAN-native + LightRAG fallback\n```\n\n"
            "Bu makinede `runtime/` görünmüyor (`ask_kovan.py`/`hybrid_ask.py` yalnız runtime kuruluysa çalışır). "
            "GPU yoksa yukarıdaki GPU'suz akış yeterlidir."
        )

    space_map = {
        "format_version": FORMAT_VERSION,
        "slug": slug,
        "title": title,
        "generated_at": generated_at,
        "counts": counts,
        "sizes_mb": sizes_mb,
        "layers": {
            "vector": {
                "path": "index/vector/_all.meta.jsonl + _all.npy (+ <kitap>.meta.jsonl/.npy)",
                "what": "chunk meta {book,p0,p1,text} (satır sırası = _all.npy satırı); bge-m3 1024d vektörler (GPU'lu arama)",
                "chunks": counts["chunks"],
            },
            "graph": {
                "path": "outputs/logs/graph_entities_clean.jsonl + graph_edges_clean.jsonl",
                "what": "varlık {h,file,name,type,desc} · ilişki {h,file,from,to,type,evidence}",
                "entities": counts["entities"],
                "relations": counts["relations"],
            },
            "cards": {
                "path": "index/fact_cards/cards.jsonl + cards.npy",
                "what": "fact-card {name,type,text,books,deg}; cards.npy satırı = cards.jsonl satırı; sayfa önerileri cards.pages.tsv (varsa)",
                "cards": counts["cards"],
            },
            "cleaned": {
                "path": "cleaned/<kitap>/<kitap>.md",
                "what": "Markdown metin; sayfa işaretleri <!-- s.N --> (p0=0 olan kitaplarda işaret yok)",
            },
            "sources": {
                "path": "sources/raw/*.pdf",
                "what": "ham PDF'ler (taşımada çıkarılabilir; light paket)",
                "pdfs": len(raw_slugs),
            },
            "pack": {
                "path": "manifest.json · SPACE_GUIDE.md · index/space_map.json · index/toc.jsonl · index/entity_index.tsv",
                "what": "bu paket (space_pack.py) — agent'ın ilk bakacağı hafif dosyalar",
            },
        },
        "books": [{"slug": b["slug"], "chunks": b["chunks"], "pages": b["pages"],
                   "md_bytes": b["md_bytes"], "has_raw_pdf": b["has_raw_pdf"]} for b in books],
        "top_entities": top_entities,
        "toc": {
            "file": "index/toc.jsonl",
            "rows": len(toc_rows),
            "books_with_sections": section_books,
            "note": "page=0 → sayfa işareti yok (kitap pypdf/native değil); başlığı olmayan kitap için satır yoktur; "
                    "_meta.json table_of_contents olan kitaplarda başlıklar oradan da zenginleştirilir (page=page_id+1).",
        },
        "entity_index": {
            "file": "index/entity_index.tsv",
            "rows": len(ent_rows),
            "columns": ["name", "type", "degree", "books", "desc"],
            "note": "dereceye göre azalan; books en fazla 2 kitap (virgülle); desc 90 kar.",
        },
        "explore": {
            "script": "space_explore.py (runtime/scripts/, stdlib)",
            "usage": "python space_explore.py <space> <komut>",
            "commands": [
                "overview", "books", "toc <kitap> [--page N]", "search \"sorgu\" [--k 5]",
                "card \"ad\"", "entity \"ad\"", "read <kitap> <sayfa>", "stats",
            ],
            "max_tokens": 1200,
        },
        "tips": [
            "Akış: önce overview → sonra search → sonra card/entity/read. Büyük jsonl'leri doğrudan okuma.",
            "space_explore.py her komut sonunda [~N token] basar; --max-tokens N (varsayılan 1200) ile kırpar.",
            "search LEXICAL'dir (BM25, GPU'suz): Türkçe büyük/küçük harf ve diakritik duyarsız (ucak = Uçak, phugoid = Phugoid).",
            "Chunk metinleri ağırlıklı İngilizcedir; Türkçe kavram adları için card/entity kullan (kartlar Türkçe özet içerir).",
            "Atıf: [K: kitap, s.X]; sayfa bilgisi yoksa (p0=0) [K: kitap].",
            "Kart sayfa önerileri cards.pages.tsv'de (varsa) — space_explore.py card <ad> gösterir; tam metin için read <kitap> <sayfa>.",
        ],
    }

    # --- 8) yaz --------------------------------------------------------------
    def write_text(path, text):
        path.write_text(text, encoding="utf-8", newline="\n")

    sel = ent_rows[: args.max_entities] if args.max_entities > 0 else ent_rows
    toc_text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in toc_rows)
    ent_lines = ["name\ttype\tdegree\tbooks\tdesc\n"]
    for r in sel:
        ent_lines.append("\t".join([
            clean_cell(r["name"]),
            clean_cell(r["type"]),
            str(r["degree"]),
            clean_cell(", ".join(r["books"][:2])),
            cut_text(r["desc"], 90),
        ]) + "\n")
    ent_text = "".join(ent_lines)

    # index boyutunu yazılacak yeni paket dosyalarıyla birlikte (manifest ile stats aynı değeri göstersin)
    new_index_bytes = index_other + len(toc_text.encode("utf-8")) + len(ent_text.encode("utf-8"))
    map_text = ""
    for _ in range(5):
        new_val = round((new_index_bytes + len(map_text.encode("utf-8"))) / 1048576, 1)
        if map_text and sizes_mb["index"] == new_val:
            break
        sizes_mb["index"] = new_val
        map_text = json.dumps(space_map, ensure_ascii=False, indent=1) + "\n"

    manifest_path = space / "manifest.json"
    write_text(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    map_path = index_dir / "space_map.json"
    write_text(map_path, map_text)

    toc_path = index_dir / "toc.jsonl"
    write_text(toc_path, toc_text)

    ent_path = index_dir / "entity_index.tsv"
    write_text(ent_path, ent_text)

    guide_path = space / "SPACE_GUIDE.md"
    write_text(guide_path, render_template(load_guide_template(), guide_vals).rstrip() + "\n")

    readme_path = space / "README.md"
    write_text(readme_path, build_readme(guide_vals))

    # --- 9) özet -------------------------------------------------------------
    def kb(p):
        return f"{p.stat().st_size / 1024:.1f} KB"

    print(f"yazıldı: {manifest_path.name} ({kb(manifest_path)}) · index/space_map.json ({kb(map_path)}) · "
          f"index/toc.jsonl ({kb(toc_path)}) · index/entity_index.tsv ({kb(ent_path)}) · "
          f"SPACE_GUIDE.md ({kb(guide_path)}) · README.md ({kb(readme_path)})", flush=True)
    print(f"sayılar: {counts['books']} kitap · {fmt_n(counts['chunks'])} chunk · {fmt_n(counts['entities'])} varlık · "
          f"{fmt_n(counts['relations'])} ilişki · {fmt_n(counts['cards'])} kart | entity_index satır: {fmt_n(len(sel))} | "
          f"{time.time() - t0:.1f} sn", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

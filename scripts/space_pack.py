#!/usr/bin/env python3
"""KOVAN — space paketi üretici (sadece stdlib; GPU/torch/numpy gerekmez).

Bir KOVAN space klasörüne, bir agent'ın context'ini doldurmadan gezinebilmesi için
hafif bir "paket" yazar:

  manifest.json            sürüm (kovan-space/2), tarih, sayımlar, tür dağılımı (kinds), katmanlar,
                           eser tablosu (kind/symbols/sheets/slides/has_raw/has_raw_pdf), notlar
  index/space_map.json     kompakt harita: 9 katman + eserler + komutlar + en yüksek dereceli 100 varlık + ipuçları
  index/toc.jsonl          kitap–sayfa–başlık (cleaned/<kitap>/<kitap>.md; <!-- s.N --> işaretleri izlenir)
  index/entity_index.tsv   name, type, degree, books (en fazla 2), desc (90 kar)
  SPACE_GUIDE.md           agent giriş rehberi (templates/SPACE_GUIDE.template.md'den)
  README.md                space README'si (güncel, kısa)

v2 ekleri (`cleaned/<slug>/_meta.json` ve yeni `index/` dosyaları yoksa da çalışır; sayılar 0/boş kalır):
  - kind algılama: `_meta.json.kind` (yoksa/bozuksa "book"); counts.{symbols,tables,slides,repos,code_files,code_lines};
  - layers: mevcut v1 anahtarları korunur + metin/symbols/tables/slides/repo_map/package (path/size/count/exists);
  - `cleaned/<slug>/_meta.json` bozuksa çökmez: o eser "book" sayılır + notlarda uyarı.

Kapsam (D28/S-3):
  varsayılan `tum`  tüm eserler pakete girer (kullanım/lisans etiketi bilgi amaçlı; engel değil)
  `--kapsam acik`   eski davranış: yalnız kimlikler.json'da `kullanim == "acik"` eserler

Kullanım:
  python space_pack.py <space_kökü> [--max-entities N] [--kapsam tum|acik]

Tüm çıktılar UTF-8'dir; `generated_at` dışında deterministiktir ve tekrar koşulabilir (idempotent).
"""
import argparse
import json
import re
import sqlite3
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from onbellek import Onbellek

FORMAT_VERSION = "kovan-space/2"
GENERATOR = "space_pack.py"
TOP_N = 100  # space_map.json'daki en yüksek dereceli varlık sayısı
TOP_FILES = 20  # space_map.json'daki en çok sembollü dosya sayısı
PACK_INDEX_FILES = ("space_map.json", "toc.jsonl", "entity_index.tsv")  # index/ altına yazılan paket dosyaları
PACKAGE_FILES = ["manifest.json", "SPACE_GUIDE.md", "README.md",
                 "index/space_map.json", "index/toc.jsonl", "index/entity_index.tsv"]
# tek dosya kod türleri (kind → 1 kod dosyası; satır sayısı _meta.json.lines'tan)
CODE_KINDS = ("py",)
# manifest/space_map "layers" anahtarları (9 katman): mevcut v1 anahtarları (cleaned/sources/pack) korunur
LAYER_NAMES = ("metin", "vector", "graph", "cards", "symbols", "tables", "slides", "repo_map", "package")
# space_map.json "komutlar": space_explore.py komut adları (kullanımlar: komut_kullanim / explore.commands)
EXPLORE_COMMANDS = ["overview", "books", "toc", "search", "read", "table", "slide",
                    "symbol", "def", "repo", "card", "entity", "stats"]
EXPLORE_USAGE = {
    "overview": "overview",
    "books": "books",
    "toc": "toc <kitap> [--page N]",
    "search": "search \"sorgu\" [--k 5] [--kind K]",
    "read": "read <kitap> <sayfa> [--parca N]",
    "table": "table <kitap> <sayfa|sheet> [--range A1:D10] [--formula]",
    "slide": "slide <deck> <no>",
    "symbol": "symbol \"<ad>\"",
    "def": "def \"<ad>\"",
    "repo": "repo <ad> [--tree|--symbols|--hot|--file <yol>]",
    "card": "card \"ad\"",
    "entity": "entity \"ad\"",
    "stats": "stats",
}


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


# D27/D28 (2026-12-29) — kapsam sözleşmesi (S-3): VARSAYILAN `tum` = tüm eserler.
# Kullanım/lisans etiketi (`kullanim`: mevcut/acik/kisisel/belirsiz) yalnız BİLGİ amaçlıdır; paket,
# paylaşım veya cevap engeli değildir. Eski "yalnız açık lisans" davranışı isteğe bağlı korunur:
#   --kapsam acik  (paylaşılabilir = YALNIZ `kullanim == "acik"`; diğerleri paylaşım dışı)
# Yerel indeksler (cleaned/, sources/, index/vector, index/lexical.sqlite, index/fact_cards)
# hiçbir kapsamda değiştirilmez.
PAYLASIM_KAPSAM = "tum"          # varsayılan kapsam (D28)
PAYLASIM_KAPSAM_ACIK = "acik"    # eski davranış (isteğe bağlı)
KAPSAM_GECERLI = (PAYLASIM_KAPSAM, PAYLASIM_KAPSAM_ACIK)
PAYLASIM_DISI_KULLANIMLAR = ("mevcut", "kisisel", "belirsiz")
PAYLASIM_NEDEN_SIRA = ("mevcut", "kisisel", "belirsiz")
PAYLASIM_NOT = ("Bu klasör yerel tam metinleri (cleaned/, sources/, index/) içerir; ham petek klasörünü "
                "paylaşmayın. Paylaşmak için: python scripts/tasinabilir_paket.py --kapsam acik")
KAPSAM_TUM_NOT = ("Kapsam tum (varsayılan): tüm eserler paket kapsamındadır; kullanım/lisans etiketi "
                  "(mevcut/acik/kisisel/belirsiz) bilgi amaçlıdır, paylaşım engeli değildir (D27/D28). "
                  "Bu klasör yerel tam metinleri (cleaned/, sources/, index/) içerir; ham petek klasörünü "
                  "paylaşmayın. Taşınabilir paket: python scripts/tasinabilir_paket.py --kapsam tum "
                  "(eski yalnız-açık davranış: --kapsam acik).")


def _kimlik_kayitlari(space):
    """<space>/kimlikler.json → ([(slug, kayit)], durum: "var"|"yok"|"bozuk").

    Sözleşme: {"eserler": {"<slug>": {"kullanim": "mevcut"|"acik"|"kisisel"|"belirsiz", ...}}}.
    Dosya yok/bozuksa eski davranış: boş liste + durum (çağıran uyarı + not ekler).
    """
    p = Path(space) / "kimlikler.json"
    if not p.is_file():
        return [], "yok"
    try:
        veri = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"uyarı: kimlikler.json okunamadı ({type(e).__name__}: {e}) → kapsam filtresi uygulanamaz", flush=True)
        return [], "bozuk"
    eserler = veri.get("eserler") if isinstance(veri, dict) else None
    ciftler = []
    if isinstance(eserler, dict):
        ciftler = [(str(k), v) for k, v in eserler.items()]
    elif isinstance(eserler, list):
        ciftler = [(str(v.get("slug") or ""), v) for v in eserler if isinstance(v, dict)]
    if not any(isinstance(v, dict) for _k, v in ciftler):
        print("uyarı: kimlikler.json geçersiz/boş (eserler yok) → kapsam filtresi uygulanamaz", flush=True)
        return [], "bozuk"
    return ciftler, "var"


def _neden_sirali(neden):
    """disarida_neden sözlüğünü okunur sıraya koyar: mevcut, kisisel, belirsiz, sonra alfabetik."""
    def _anahtar(kv):
        k = kv[0]
        return (0, PAYLASIM_NEDEN_SIRA.index(k)) if k in PAYLASIM_NEDEN_SIRA else (1, k)
    return {k: int(v) for k, v in sorted((neden or {}).items(), key=_anahtar)}


def paylasim_plani(space, kapsam=PAYLASIM_KAPSAM):
    """Kapsam planı: {"kapsam", "durum", "haric": set, "acik": set, "neden": {kullanim: sayı}}.

    - kapsam "tum" (VARSAYILAN, D28): tüm eserler kapsamdadır; `kullanım` etiketi ne olursa olsun
      hiçbir eser dışlanmaz (haric boş küme). `acik`/`neden` yalnız bilgi amaçlı doldurulur.
    - kapsam "acik" (eski davranış): paylaşılabilir = yalnız `kullanim == "acik"`; diğer her değer
      ("mevcut", "kisisel", "belirsiz", tanımsız/boş) paylaşım dışıdır (haric).
    - `kimlikler.json` yok/bozuksa kısıt uygulanamaz: haric boş küme, durum "yok"/"bozuk";
      çağıran (acik kapsamda) uyarı + not ekler.
    """
    if kapsam not in KAPSAM_GECERLI:
        raise ValueError(f"geçersiz kapsam: {kapsam!r} ({'|'.join(KAPSAM_GECERLI)})")
    ciftler, durum = _kimlik_kayitlari(space)
    haric, acik, neden = set(), set(), Counter()
    for slug, rec in ciftler:
        if not isinstance(rec, dict):
            continue
        ad = str(rec.get("slug") or slug).strip()
        if not ad:
            continue
        k = fold(str(rec.get("kullanim") or "").strip())
        if k == PAYLASIM_KAPSAM_ACIK:
            acik.add(ad)
        else:
            neden[k or "bilinmeyen"] += 1
            if kapsam == PAYLASIM_KAPSAM_ACIK:
                haric.add(ad)
    return {"kapsam": kapsam, "durum": durum, "haric": haric, "acik": acik, "neden": dict(neden)}


def kimlik_haric_sluglar(space, kapsam=PAYLASIM_KAPSAM):
    """<space>/kimlikler.json → pakete alınmayacak eser slug kümesi.

    Varsayılan kapsam "tum": boş küme (tüm eserler pakettedir; D28). `kapsam="acik"` eski
    davranış: yalnız `kullanim == "acik"` paylaşılabilir; "mevcut", "kisisel", "belirsiz" ve
    tanımsız kullanım paylaşım dışıdır. Paket çıktılarına (manifest, space_map, SPACE_GUIDE,
    README, toc.jsonl, entity_index.tsv) kapsam dışı eser girmez; yerel index/ (vector, lexical,
    fact_cards) dosyalarına dokunulmaz.
    """
    return set(paylasim_plani(space, kapsam)["haric"])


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
    """cleaned/<slug>/*_meta.json (marker meta dosyası; eski slug adıyla da olabilir).

    Yeni tür meta dosyası `_meta.json` table_of_contents taşımaz → hariç tutulur
    (aksi halde sıralamada önce geldiği için marker meta'sının TOC'u kaybolurdu).
    """
    d = space / "cleaned" / slug
    if not d.is_dir():
        return None
    cands = sorted(p for p in d.glob("*_meta.json") if p.name != "_meta.json")
    return cands[0] if cands else None


# --------------------------------------------------------------------------- #
# Tür meta dosyası (`cleaned/<slug>/_meta.json`) ve yeni katman taramaları (v2)
# --------------------------------------------------------------------------- #
def kind_meta_path(space, slug):
    """cleaned/<slug>/_meta.json (tür meta dosyası; yoksa None)."""
    p = space / "cleaned" / slug / "_meta.json"
    return p if p.is_file() else None


def read_kind_meta(space, slug):
    """(meta_dict, uyarı|None) — _meta.json yoksa ({}, None); bozuksa ({}, '…') → tür 'book' sayılır."""
    p = kind_meta_path(space, slug)
    if p is None:
        return {}, None
    try:
        data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception as e:
        return {}, f"{slug}: bozuk _meta.json ({type(e).__name__}) → 'book' sayıldı"
    if not isinstance(data, dict):
        return {}, f"{slug}: _meta.json nesne değil ({type(data).__name__}) → 'book' sayıldı"
    return data, None


def _int_val(v):
    """bool hariç int → int; değilse None."""
    if isinstance(v, bool) or not isinstance(v, int):
        return None
    return v


def _count_list_or_int(v):
    """liste → len; int → kendisi; değilse 0 (sheets/slides sayımı)."""
    if isinstance(v, list):
        return len(v)
    n = _int_val(v)
    return n if n is not None else 0


def file_size(p):
    """Dosya boyutu (bayt); yoksa/hata → 0."""
    try:
        return p.stat().st_size if p.is_file() else 0
    except OSError:
        return 0


def _slug_norm(s):
    """slug↔dosya adı eşleştirme anahtarı: fold + alnum-dışı → '-', uçlar kırpılır."""
    return re.sub(r"[^a-z0-9]+", "-", fold(s or "")).strip("-")


def scan_raw(space):
    """sources/raw ve sources/repos dizinlerini tarar: ham eşleme kümeleri + PDF sayısı."""
    raw_dir = space / "sources" / "raw"
    pdf_stems, pdf_norm = set(), set()
    file_stems, file_norm = set(), set()
    n_pdf = 0
    if raw_dir.is_dir():
        for p in raw_dir.iterdir():
            try:
                if not p.is_file():
                    continue
            except OSError:
                continue
            file_stems.add(p.stem)
            file_norm.add(_slug_norm(p.stem))
            if p.suffix.lower() == ".pdf":
                n_pdf += 1
                pdf_stems.add(p.stem)
                pdf_norm.add(_slug_norm(p.stem))
    repos_dir = space / "sources" / "repos"
    repo_dirs = set()
    if repos_dir.is_dir():
        repo_dirs = {d.name for d in repos_dir.iterdir() if d.is_dir()}
    return {
        "raw_dir": raw_dir,
        "n_pdf": n_pdf,
        "pdf_stems": pdf_stems,
        "pdf_norm": pdf_norm,
        "file_stems": file_stems,
        "file_norm": file_norm,
        "repo_dirs": repo_dirs,
        "repo_norm": {_slug_norm(x) for x in repo_dirs},
    }


def raw_has_pdf(raw, slug):
    """sources/raw/<slug>.pdf var mı (birebir ya da normalize edilmiş ad eşleşmesi)."""
    if not slug:
        return False
    return slug in raw["pdf_stems"] or _slug_norm(slug) in raw["pdf_norm"]


def raw_has_any(raw, slug):
    """sources/raw/<slug>.* veya sources/repos/<slug>/ veya sources/raw/<slug>/ var mı."""
    if not slug:
        return False
    if slug in raw["file_stems"] or _slug_norm(slug) in raw["file_norm"]:
        return True
    if slug in raw["repo_dirs"] or _slug_norm(slug) in raw["repo_norm"]:
        return True
    try:
        return (raw["raw_dir"] / slug).is_dir()
    except OSError:
        return False


def symbols_index_stats(space, top_n=TOP_FILES, haric=None):
    """index/symbols.tsv → (veri satırı, en çok sembollü dosyalar, var mı, bayt).

    Başlık satırı (`book\\tpath\\tname\\t…`) sayılmaz; en çok sembollü dosyalar
    (book, path) başına satır sayısına göre ilk `top_n` tanedir. `haric` (H18):
    paylaşım dışı eserlerin satırları sayılmaz.
    """
    p = space / "index" / "symbols.tsv"
    if not p.is_file():
        return 0, [], False, 0
    n, first = 0, True
    per_file = Counter()
    haric = haric or set()
    with open(p, encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            parts = line.rstrip("\r\n").split("\t")
            if first:
                first = False
                if parts[:1] == ["book"] and (len(parts) < 2 or parts[1] == "path"):
                    continue
            book = parts[0] if len(parts) > 0 else ""
            if haric and book in haric:
                continue
            n += 1
            path = parts[1] if len(parts) > 1 else ""
            per_file[(book, path)] += 1
    top = [{"book": b, "path": pa, "symbols": c}
           for (b, pa), c in sorted(per_file.items(), key=lambda x: (-x[1], x[0][0], x[0][1]))[:top_n]]
    return n, top, True, file_size(p)


def scan_slides_index(space, haric=None):
    """index/slides.jsonl → (satır sayısı, {book: satır sayısı}, var mı, bayt); `haric` eserler sayılmaz."""
    p = space / "index" / "slides.jsonl"
    if not p.is_file():
        return 0, Counter(), False, 0
    haric = haric or set()
    total, by_book = 0, Counter()
    with open(p, encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:
                r = None
            if haric and isinstance(r, dict) and (r.get("book") or "").strip() in haric:
                continue
            total += 1
            if isinstance(r, dict) and r.get("book"):
                by_book[(r.get("book") or "").strip()] += 1
    return total, by_book, True, file_size(p)


def repos_index_stats(space, haric=None):
    """index/repos/*.json → (dosya sayısı, toplam bayt, adlar); repo_map.md bayt ayrı."""
    d = space / "index" / "repos"
    if not d.is_dir():
        return 0, 0, []
    haric = haric or set()
    files = sorted(p for p in d.glob("*.json") if p.stem not in haric)
    return len(files), sum(file_size(p) for p in files), [p.stem for p in files]


def files_tsv_stats(space):
    """index/files.tsv → (veri satırı, toplam LOC); başlık: path lang loc sha256 kind converted."""
    p = space / "index" / "files.tsv"
    if not p.is_file():
        return 0, 0
    rows, loc, col = 0, 0, None
    with open(p, encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            parts = line.rstrip("\r\n").split("\t")
            if col is None:
                if parts and parts[0] == "path":
                    col = parts.index("loc") if "loc" in parts else -1
                    continue
                col = 1 if len(parts) > 1 else -1
            rows += 1
            if 0 <= col < len(parts):
                try:
                    loc += int(parts[col])
                except ValueError:
                    pass
    return rows, loc


def book_meta_fields(space, slug, meta, slides_by_book=None):
    """cleaned/<slug>/_meta.json + symbols.jsonl → kitap türü ve sayımları.

    Döner: {kind, symbols, sheets, slides, code_files, code_lines}.
    - kind: meta.kind (yoksa/boşsa "book"; PDF/MD kitaplarında _meta.json yoktur).
    - symbols: meta.symbols (int) varsa o; yoksa cleaned/<slug>/symbols.jsonl satır sayısı; yoksa 0.
    - sheets/slides: meta.sheets / meta.slides liste (veya int) sayısı; slides yoksa slides.jsonl'den.
    - code_files/code_lines: repo → files/loc; py (CODE_KINDS) → 1 dosya / lines.
    """
    raw_kind = meta.get("kind")
    kind = raw_kind.strip().lower() if isinstance(raw_kind, str) and raw_kind.strip() else "book"
    sym = _int_val(meta.get("symbols"))
    if sym is None:
        sp = space / "cleaned" / slug / "symbols.jsonl"
        sym = count_lines(sp) if sp.is_file() else 0
    sheets = _count_list_or_int(meta.get("sheets"))
    if "slides" in meta and meta.get("slides") is not None:
        slides = _count_list_or_int(meta.get("slides"))
    else:
        slides = int((slides_by_book or {}).get(slug, 0))
    code_files = code_lines = 0
    if kind == "repo":
        cf = _int_val(meta.get("files"))
        if cf is None:
            cf = _int_val(meta.get("n_files"))
        code_files = cf if cf is not None else 0
        cl = _int_val(meta.get("loc"))
        if cl is None:
            cl = _int_val(meta.get("code_lines"))
        code_lines = cl if cl is not None else 0
    elif kind in CODE_KINDS:
        code_files = 1
        cl = _int_val(meta.get("lines"))
        if cl is None:
            cl = _int_val(meta.get("loc"))
        code_lines = cl if cl is not None else 0
    return {
        "kind": kind,
        "symbols": max(0, sym),
        "sheets": max(0, sheets),
        "slides": max(0, slides),
        "code_files": max(0, code_files),
        "code_lines": max(0, code_lines),
    }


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


def _jsonl_satir_haric(path, haric, alan="file"):
    """JSONL satırlarını sayar; `alan` (file/book) değeri `haric` kümesindeki bir eser olan satırlar sayılmaz.

    Bozuk/JSON olmayan satır sayılır (count_lines ile aynı davranış). `haric` boşsa
    count_lines(path) ile birebir aynıdır. (Kart sayımı için ayrı kural: `kart_sayisi`.)
    """
    if not haric:
        return count_lines(path)
    if not path.exists():
        return 0
    n = 0
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:
                r = None
            if isinstance(r, dict):
                v = r.get(alan)
                if isinstance(v, str) and v.strip() in haric:
                    continue
            n += 1
    return n


def kart_kitaplari(kart):
    """Kartın kaynak kitapları: `books` ∪ `kaynak_kitaplar` (tek kural; tasinabilir_paket._kart_kitaplari aynı)."""
    kk = set()
    lst = (kart or {}).get("kaynak_kitaplar")
    if isinstance(lst, (list, tuple)):
        kk |= {str(x).strip() for x in lst if str(x).strip()}
    elif isinstance(lst, str):
        kk |= {x.strip() for x in lst.split(",") if x.strip()}
    bs = (kart or {}).get("books")
    if isinstance(bs, str):
        kk |= {x.strip() for x in bs.split(",") if x.strip()}
    elif isinstance(bs, (list, tuple)):
        kk |= {str(x).strip() for x in bs if str(x).strip()}
    return kk


def kart_sayisi(path, haric=None):
    """Kapsamdaki fact-card sayısı — TEK KURAL (pack = korpus = tasinabilir `_kart_filtrele`):
    kart, kaynak kitaplarının TÜMÜ (books ∪ kaynak_kitaplar) kapsam içindeyse ve en az bir
    kaynağı varsa sayılır. `haric` kapsam dışı eser kümesidir; boşsa (kapsam=tum) yalnız
    kaynağı olan kartlar sayılır. Bozuk/JSON olmayan satır sayılmaz (filtre de düşürür).
    """
    if not path.exists():
        return 0
    haric = set(haric or ())
    n = 0
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            if not isinstance(r, dict):
                continue
            kk = kart_kitaplari(r)
            if not kk or (kk & haric):
                continue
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


def _lexical_chunk_sayisi(space):
    """index/lexical.sqlite meta.chunk değeri (salt okunur); db yoksa/okunamazsa None."""
    db = Path(space) / "index" / "lexical.sqlite"
    if not db.is_file():
        return None
    try:
        con = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            row = con.execute("SELECT deger FROM meta WHERE anahtar = 'chunk'").fetchone()
        finally:
            con.close()
        if not row or row[0] is None:
            return None
        return int(row[0])
    except Exception:
        return None


def local_counts(space):
    """Yerel peteğin TÜM sayımları (paylaşım filtresi / kimlikler.json uygulanmaz).

    Dönen: {"books": int, "chunks": int, "entities": int|None, "relations": int|None,
            "cards": int|None, "lexical_chunks": int|None}
    - books: cleaned/<slug>/<slug>.md olan eser klasörü sayısı (tüm türler)
    - chunks: index/vector/_all.meta.jsonl satır sayısı; yoksa per-book *.meta.jsonl toplamı
    - entities/relations: ilgili jsonl dosyasının satır sayısı (dosya yoksa None)
    - cards: kart_sayisi() — kaynak kitapları (books ∪ kaynak_kitaplar) dolu olan kartlar (dosya yoksa None)
    - lexical_chunks: index/lexical.sqlite meta.chunk değeri (db yoksa None)
    """
    space = Path(space)
    books = 0
    cl = space / "cleaned"
    if cl.is_dir():
        try:
            books = sum(1 for d in cl.iterdir() if d.is_dir() and (d / f"{d.name}.md").is_file())
        except OSError:
            books = 0
    chunks = sum(count_lines(m) for m in meta_files(space))
    logs = space / "outputs" / "logs"
    ents_p = logs / "graph_entities_clean.jsonl"
    edges_p = logs / "graph_edges_clean.jsonl"
    cards_p = space / "index" / "fact_cards" / "cards.jsonl"
    return {
        "books": books,
        "chunks": chunks,
        "entities": count_lines(ents_p) if ents_p.is_file() else None,
        "relations": count_lines(edges_p) if edges_p.is_file() else None,
        "cards": kart_sayisi(cards_p) if cards_p.is_file() else None,
        "lexical_chunks": _lexical_chunk_sayisi(space),
    }


# --------------------------------------------------------------------------- #
# Meta taraması: kitap başına chunk / sayfa / örnek sayfa
# --------------------------------------------------------------------------- #
def scan_meta(space, haric=None):
    haric = haric or set()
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
                slug = (r.get("book") or "").strip()
                if slug in haric:
                    continue
                total += 1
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
def scan_graph(space, haric=None):
    haric = haric or set()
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
                if not isinstance(r, dict):
                    continue
                file_ = (r.get("file") or "").strip()
                if file_ in haric:
                    continue
                a = fold((r.get("from") or "").strip())
                b = fold((r.get("to") or "").strip())
                if not a or not b:
                    continue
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
                if not isinstance(r, dict):
                    continue
                nm = (r.get("name") or "").strip()
                if not nm:
                    continue
                k = fold(nm)
                file_ = (r.get("file") or "").strip()
                if file_ in haric:
                    continue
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


TOC_SURUM = 1       # başlık çıkarma kuralları (extract_toc, extract_meta_toc, merge_toc_rows) değişirse artırılmalı


def scan_toc(space, book_slugs, onbellek=None):
    """(toc satırları, {slug: özet}). onbellek: dosyaları değişmemiş eserin başlıklarının saklandığı JSON (None: saklama)."""
    toc, info, onb = [], {}, Onbellek(onbellek, TOC_SURUM)

    def tara(p, mp):
        text = p.read_text(encoding="utf-8", errors="replace")
        md_rows = extract_toc(text)
        meta_rows = []
        if mp is not None:
            try:
                meta = json.loads(mp.read_text(encoding="utf-8", errors="replace"))
                meta_rows = extract_meta_toc(meta)
            except Exception:
                meta_rows = []
        rows = merge_toc_rows(md_rows, meta_rows)
        return [[list(r[:3]) for r in rows], {
            "rows": len(rows),
            "sections": sum(1 for r in rows if not r[3]),
            "has_pages": PAGE_RE.search(text) is not None,
            "meta_rows": len(meta_rows),
        }]

    for slug in sorted(book_slugs):
        p = md_path(space, slug)
        if not p.exists():
            continue
        mp = meta_toc_path(space, slug)
        rows, info[slug] = onb.al(slug, [Onbellek.iz(p, mp), mp.name if mp else None], lambda: tara(p, mp))
        for page, level, title in rows:
            toc.append({"book": slug, "page": page, "level": level, "title": title})
    onb.kaydet()
    return toc, info


# --------------------------------------------------------------------------- #
# Şablonlar (templates/SPACE_GUIDE.template.md yoksa gömülü kopya kullanılır)
# --------------------------------------------------------------------------- #
FALLBACK_GUIDE_TEMPLATE = r"""# SPACE_GUIDE — {{slug}}

> **{{title}}** · `{{format_version}}` · üretim {{generated_at}} (`space_pack.py`)

Bu klasör bir **KOVAN space**'tir: {{books}} eser (türler: {{kinds}}; kitap/ofis/kod/repo) —
Markdown metinler, vektör indeksi, graf, fact-card'lar ve yeni katmanlar (sembol, tablo, slayt,
repo haritası) tek klasörde. **GPU'suz, sadece stdlib** gezgin: `space_explore.py`.

## Ne nerede?

| Katman | Yol | İçerik |
|---|---|---|
| metin | `cleaned/<kitap>/<kitap>.md` (+ `_meta.json`) | Markdown; `<!-- s.N -->` blok işaretleri ({{books_with_pages}}/{{books}} eserde); tür `_meta.json`'dan (yoksa `book`) |
| vektör | `index/vector/_all.meta.jsonl` + `_all.npy` | {{chunks}} chunk `{book,p0,p1,text,kind,loc,…}` · `_all.npy` bge-m3 1024d (GPU'lu arama) |
| graf | `outputs/logs/graph_entities_clean.jsonl` + `graph_edges_clean.jsonl` | {{entities}} varlık `{h,file,name,type,desc}` · {{relations}} ilişki `{h,file,from,to,type,evidence}` |
| kart | `index/fact_cards/cards.jsonl` + `cards.npy` (+ `cards.pages.tsv`) | {{cards}} kart `{name,type,text,books,deg}` · sayfa önerileri `cards.pages.tsv` (varsa) |
| sembol | `index/symbols.tsv` | {{symbols}} sembol: `book, path, name, type, container, line_start, line_end, sig, doc90` · `symbol "<ad>"` / `def "<ad>"` |
| tablo | `index/tables/tables.jsonl` | {{tables}} tablo `{table_id, book, kind, sheet, pages, range, headers, n_rows, n_cols, formulas}` · `table <kitap> <sayfa\|sheet> [--range A1:D10] [--formula]` |
| slayt | `index/slides.jsonl` | {{slides}} slayt `{book, slide_no, pages, title, bullets, notes_chars, images, tables}` · `slide <deck> <no>` |
| repo | `index/repo_map.md` + `index/repos/<slug>.json` (+ `index/files.tsv`) | {{repos}} repo ({{code_files}} dosya, {{code_lines}} satır): diller, LOC, giriş noktaları, sıcak dosyalar, semboller · `repo <ad> [--tree\|--symbols\|--hot\|--file <yol>]` |
| ham | `sources/raw/*` (+ `sources/repos/<slug>/`) | {{pdfs}} PDF ve diğer ham kaynaklar (taşımada çıkarılabilir) |
| paket | `manifest.json` · `index/space_map.json` · `index/toc.jsonl` · `index/entity_index.tsv` | bu paketle üretilen harita/dizinler |

Büyük jsonl'leri (`_all.meta.jsonl`, `cards.jsonl`, graf) doğrudan okuma; komutları kullan.

## GPU'suz keşif — `space_explore.py`

Script runtime'ın `scripts/` klasöründedir (bu space'in üst klasöründe `runtime/` kuruluysa
`python ..\runtime\scripts\space_explore.py . <komut>`; değilse `space_explore.py`'yi yanına kopyala).

```bash
python space_explore.py . overview                       # sayılar + katmanlar + tür dağılımı
python space_explore.py . books                          # eser, tür, chunk, sayfa/blok, md KB, ham
python space_explore.py . toc {{ex_toc_book}}            # başlıklar (bölüm başlığı {{toc_section_books}}/{{books}} eserde)
python space_explore.py . search "{{ex_query}}" --k 5    # lexical BM25 (Türkçe-duyarlı; --kind K)
python space_explore.py . card "{{ex_entity}}"           # fact-card (en fazla 3)
python space_explore.py . entity "{{ex_entity}}"         # graf varlığı + ilişkiler (en fazla 10)
python space_explore.py . read {{ex_book}} {{ex_page}} [--parca N]   # cleaned md sayfa bloğunun tam metni (≤ ~2400 kar)
python space_explore.py . table <kitap> <sayfa|sheet> [--range A1:D10] [--formula]   # formül: =… (önbellek)
python space_explore.py . slide <deck> <no>              # başlık, maddeler, notlar, görsel/tablo
python space_explore.py . symbol "<ad>"                  # sembol yeri/tanımı (def "<ad>" eş anlamlı)
python space_explore.py . repo <ad> [--tree|--symbols|--hot|--file <yol>]   # repo haritası / dilim
python space_explore.py . stats                          # dosya bazlı sayımlar
```

- İlk argüman space klasörüdür (`.` = bu klasör). Her komut sonunda `[~N token]` basar;
  `--max-tokens N` (varsayılan **1200** ≈ 4.800 kar) keser, `[kırpıldı]` notu düşer.
- `read` cleaned md'deki sayfa bloğunun **tam metnini** verir (≤ ~2400 kar); 500-kar kırpması yoktur;
  uzun sayfa parçalıysa devamı için `--parca N` kullan.
- `search` LEXICAL'dir (embedding yok); `--kind` tür süzer (book/xlsx/py/…). Chunk metinleri ağırlıklı
  İngilizcedir; Türkçe kavramlar için `card`/`entity` daha zengindir.
- `toc` çoğu kitapta yalnız belge başlığı döndürür (bölüm başlığı {{toc_section_books}} eserde);
  yeni katman dosyası yoksa `table/slide/symbol/repo` boş döner.

## Önerilen akış: overview → search → card/read

1. `overview` — sayılar, tür dağılımı, katmanlar (manifest yoksa anlık hesaplar).
2. `books` / `toc <kitap>` — eserler (tür, blok/sayfa aralığı).
3. `search "<soru>"` — en iyi {{k}} chunk; skor, `kitap s.X` (ve `kind`), ~300 kar bağlam.
4. `card "<ad>"` / `entity "<ad>"` — kavram özeti, kitap(lar), graf ilişkileri + kanıt.
5. `table` / `slide` / `symbol` (`def`) / `repo` — Excel sayfası, slayt, kod sembolü, repo kesiti.
6. `read <kitap> <sayfa> [--parca N]` — cleaned md'deki sayfa bloğunun tam metni (devamı için `--parca N`).

## Atıf biçimi

Kaynağı türüne göre göster: `[K: {{ex_book}}, s.{{ex_page}}]` · `[K: kitap, s.174]` ·
`[K: kitap, s.12 "Şekil 4.2"]` · `[K: kitap, s.Formuller!C2]` (Excel sayfa+hücre) ·
`[K: sunum, slayt 4]` · `[K: repo/scripts/x.py, L199-L293]`.
Sayfa yoksa (p0=0) `[K: kitap]` yaz; `search` bağlamı + `card` metni + `table`/`symbol` kesiti yeterlidir.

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

KOVAN space'i (`{vals['format_version']}`; paket: {vals['generated_at']}, `space_pack.py`).
**Agent isen önce [`SPACE_GUIDE.md`](SPACE_GUIDE.md) oku.** Kompakt harita: `index/space_map.json`,
sayımlar: `manifest.json`.

**İçerik:** {vals['books']} eser (türler: {vals['kinds']}) · {vals['chunks']} chunk · {vals['entities']} varlık · {vals['relations']} ilişki · {vals['cards']} fact-card · {vals['symbols']} sembol · {vals['tables']} tablo · {vals['slides']} slayt · {vals['repos']} repo · {vals['pdfs']} ham PDF.

## Hızlı başlangıç
- **GPU'suz gezinme** (`space_explore.py`, sadece stdlib; runtime `scripts/` klasöründe):
  `python space_explore.py . overview` → `books` → `search "soru"` → `card "ad"` / `entity "ad"` / `read <kitap> <sayfa>`
  → `table` / `slide` / `symbol` (`def`) / `repo` (varsa) → `stats`.
  Her komut `--max-tokens N` (varsayılan 1200) ile kırpılır ve sonunda `[~N token]` basar.
- **Paketi yenile:** `python space_pack.py <bu-klasör>` → `manifest.json`, `SPACE_GUIDE.md`,
  `index/space_map.json`, `index/toc.jsonl`, `index/entity_index.tsv`, `README.md`.
- **GPU'lu soru-cevap:** bir üst klasördeki `runtime/scripts/ask_kovan.py "soru"` veya
  `hybrid_ask.py "soru"` (torch + bge-m3 + reranker + LLM anahtarı gerekir; GPU yoksa çalışmaz).

## Klasörler
| Yol | İçerik |
|---|---|
| `sources/` | ham kaynaklar: `raw/*` (PDF/ofis/kod), `repos/<slug>/` (repo kopyası), `manifest.yaml`, `kitap_listesi.csv` |
| `cleaned/` | eser başına Markdown: `<eser>/<eser>.md` (blok işaretleri `<!-- s.N -->`) + tür meta'sı `_meta.json` (kitap dışı türler) |
| `index/vector/` | `_all.meta.jsonl` (tam chunk metni + sayfa/tür) + `_all.npy` (bge-m3 1024d) |
| `index/fact_cards/` | `cards.jsonl` + `cards.npy` (bge-m3 vektörleri) + `cards.pages.tsv` (kart→sayfa önerileri, varsa) |
| `index/lightrag/` | LightRAG deposu (hibrit fallback) |
| `index/space_map.json` · `index/toc.jsonl` · `index/entity_index.tsv` | bu paketin gezinme dosyaları |
| `index/symbols.tsv` · `index/tables/tables.jsonl` · `index/slides.jsonl` | yeni katmanlar (varsa): sembol, tablo, slayt üst verisi |
| `index/repo_map.md` · `index/repos/<slug>.json` · `index/files.tsv` | repo haritası ve dosya envanteri (varsa) |
| `outputs/logs/` | `graph_entities_clean.jsonl`, `graph_edges_clean.jsonl`, marker logları |
| `outputs/raporlar/` · `outputs/testler/` | koşu raporları ve test sonuçları |
| `eval/questions.yaml` | altın soru seti |
| `config.yaml` · `ontology.yaml` · `persona.md` | petek ayarları, alan sözlüğü, uzman kimliği |

**Atıf biçimi:** `[K: kitap, s.X]` · `[K: kitap, s.Formuller!C2]` · `[K: sunum, slayt 4]` · `[K: repo/scripts/x.py, L199-L293]` (sayfa yoksa `[K: kitap]`).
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
    ap.add_argument("--kapsam", choices=list(KAPSAM_GECERLI), default=PAYLASIM_KAPSAM,
                    help="tum (varsayılan): tüm eserler (kullanım/lisans etiketi bilgi amaçlı); "
                         "acik: eski davranış, yalnız kullanim=acik eserler")
    ap.add_argument("--onbellek", action="store_true",
                    help="değişmemiş eserin başlıklarını outputs/cache/baslik.json'da sakla (işleme hattı kullanır)")
    args = ap.parse_args(argv)
    if args.max_entities < 0:
        ap.error("--max-entities negatif olamaz")
    kapsam = args.kapsam

    space = Path(args.space).expanduser().resolve()
    if not space.is_dir():
        ap.error(f"space klasörü bulunamadı: {space}")
    t0 = time.time()
    index_dir = space / "index"
    index_dir.mkdir(parents=True, exist_ok=True)

    slug, title = read_config(space)
    generated_at = datetime.now().isoformat(timespec="seconds")
    # D27/D28 (S-3): varsayılan kapsam "tum" → tüm eserler pakettedir (kullanım etiketi bilgi amaçlı).
    # "--kapsam acik" eski davranış: paylaşılabilir = yalnız kullanim == "acik"; diğerleri dışarıda.
    plan = paylasim_plani(space, kapsam)
    haric = set(plan["haric"])
    paylasim_durum = plan["durum"]
    if kapsam == PAYLASIM_KAPSAM_ACIK and paylasim_durum == "yok":
        print("uyarı: kimlikler.json yok → paylaşım filtresi uygulanamadı; paket tüm yerel eserleri içerir "
              "(paylaşmadan önce kimlikler.json gerekli)", flush=True)

    # --- 1) meta / kitaplar -------------------------------------------------
    meta_books, meta_total, zero_page_chunks = scan_meta(space, haric)
    clean_slugs = sorted(d.name for d in (space / "cleaned").iterdir()
                         if d.is_dir() and (d / f"{d.name}.md").exists() and d.name not in haric) \
        if (space / "cleaned").exists() else []
    raw = scan_raw(space)
    if haric:
        raw = dict(raw)
        for k in ("pdf_stems", "file_stems", "repo_dirs"):
            raw[k] = {x for x in raw[k] if x not in haric}
        norm_haric = {_slug_norm(h) for h in haric}
        for k in ("pdf_norm", "file_norm", "repo_norm"):
            raw[k] = raw[k] - norm_haric
        raw["n_pdf"] = len(raw["pdf_stems"])
    raw_slugs = sorted(raw["pdf_stems"])
    print(f"meta: {fmt_n(meta_total)} chunk / {len(meta_books)} kitap (p0=0 chunk: {fmt_n(zero_page_chunks)})", flush=True)

    # --- 2) graf -------------------------------------------------------------
    ent_rows, book_ent = scan_graph(space, haric)
    logs = space / "outputs" / "logs"
    edges_path = logs / "graph_edges_clean.jsonl"
    ents_path = logs / "graph_entities_clean.jsonl"
    cards_path = index_dir / "fact_cards" / "cards.jsonl"
    n_entities = _jsonl_satir_haric(ents_path, haric, "file")
    n_relations = _jsonl_satir_haric(edges_path, haric, "file")
    n_cards = kart_sayisi(cards_path, haric)
    print(f"graf: {fmt_n(n_entities)} varlık kaydı → {fmt_n(len(ent_rows))} tekil ad · {fmt_n(n_relations)} ilişki · {fmt_n(n_cards)} kart",
          flush=True)

    # --- 3) kitaplar (meta ∪ cleaned ∪ graf) + tür meta / yeni katman durumu --
    # Ham PDF tek başına kitap sayılmaz: cleaned/meta/grafı olan eserler kitaplıktır;
    # henüz dönüştürülmemiş ham PDF'ler notlarda "convert bekliyor" diye raporlanır.
    all_slugs = sorted((set(meta_books) | set(clean_slugs) | set(book_ent)) - haric)
    slides_total_idx, slides_by_book, slides_exists, slides_size = scan_slides_index(space, haric)
    tables_path = index_dir / "tables" / "tables.jsonl"
    tables_exists, tables_size = tables_path.is_file(), file_size(tables_path)
    n_tables = _jsonl_satir_haric(tables_path, haric, "book") if tables_exists else 0
    n_symbols_idx, top_symbol_files, symbols_exists, symbols_size = symbols_index_stats(space, haric=haric)
    repos_n_idx, repos_dir_size, repo_names = repos_index_stats(space, haric)
    repo_map_path = index_dir / "repo_map.md"
    repo_map_size = file_size(repo_map_path)
    repos_exists = repo_map_path.is_file() or (index_dir / "repos").is_dir()
    files_tsv_n, files_tsv_loc = files_tsv_stats(space)

    meta_by_slug, meta_warnings = {}, []
    for s in all_slugs:
        meta, warn = read_kind_meta(space, s)
        meta_by_slug[s] = meta
        if warn:
            meta_warnings.append(warn)

    books, book_kf = [], {}
    for s in all_slugs:
        mb = meta_books.get(s, {"chunks": 0, "pages": 0, "sample_page": 0})
        p = md_path(space, s)
        kf = book_meta_fields(space, s, meta_by_slug.get(s) or {}, slides_by_book)
        book_kf[s] = kf
        books.append({
            "slug": s,
            "kind": kf["kind"],
            "chunks": mb["chunks"],
            "entities": int(book_ent.get(s, 0)),
            "has_raw": raw_has_any(raw, s),
            "has_raw_pdf": raw_has_pdf(raw, s),
            "md_bytes": p.stat().st_size if p.exists() else 0,
            "pages": mb["pages"],
            "symbols": kf["symbols"],
            "sheets": kf["sheets"],
            "slides": kf["slides"],
        })
    if meta_warnings:
        print(f"uyarı: {len(meta_warnings)} bozuk _meta.json → 'book' sayıldı: " + "; ".join(meta_warnings), flush=True)

    # --- 4) TOC --------------------------------------------------------------
    toc_rows, toc_info = scan_toc(space, all_slugs,
                                  space / "outputs" / "cache" / "baslik.json" if args.onbellek else None)
    section_books = sorted(b for b, i in toc_info.items() if i["sections"] > 0)
    title_only_books = sorted(b for b, i in toc_info.items() if i["rows"] > 0 and i["sections"] == 0)
    no_toc_books = sorted(b for b in all_slugs if toc_info.get(b, {}).get("rows", 0) == 0)
    print(f"toc: {fmt_n(len(toc_rows))} satır · bölüm başlığı olan kitap: {len(section_books)}/{len(books)}"
          + (f" ({', '.join(section_books)})" if section_books else ""), flush=True)

    # --- 5) sayımlar / boyutlar ---------------------------------------------
    mfs = meta_files(space)
    n_chunks = sum(_jsonl_satir_haric(m, haric, "book") for m in mfs) if mfs else 0
    kinds_counter = Counter(b["kind"] for b in books)
    kinds = dict(sorted(kinds_counter.items(), key=lambda kv: (-kv[1], kv[0])))
    sum_book_symbols = sum(kf["symbols"] for kf in book_kf.values())
    sum_book_slides = sum(kf["slides"] for kf in book_kf.values())
    symbols_count = n_symbols_idx if symbols_exists else sum_book_symbols
    slides_count = slides_total_idx if slides_exists else sum_book_slides
    repos_count = repos_n_idx if repos_n_idx > 0 else sum(1 for kf in book_kf.values() if kf["kind"] == "repo")
    code_files_count = sum(kf["code_files"] for kf in book_kf.values())
    code_lines_count = sum(kf["code_lines"] for kf in book_kf.values())
    if code_files_count == 0 and files_tsv_n:
        code_files_count = files_tsv_n
    if code_lines_count == 0 and files_tsv_loc:
        code_lines_count = files_tsv_loc
    counts = {
        "books": len(books),
        "chunks": n_chunks,
        "entities": n_entities,
        "relations": n_relations,
        "cards": n_cards,
        "symbols": symbols_count,
        "tables": n_tables,
        "slides": slides_count,
        "repos": repos_count,
        "code_files": code_files_count,
        "code_lines": code_lines_count,
    }
    # index boyutu: paketin kendi 3 dosyası + lexical.sqlite (FTS5 türevi) hariç diğerleri
    # (lexical.sqlite boyutu pack sonunda değişebileceğinden dışarıda tutulur → idempotent kalır)
    _size_exclude = tuple(PACK_INDEX_FILES) + ("lexical.sqlite",)
    index_other = dir_size(index_dir) - sum(
        (index_dir / f).stat().st_size for f in _size_exclude if (index_dir / f).exists())
    sizes_mb = {
        "sources": round(dir_size(space / "sources") / 1048576, 1),
        "cleaned": round(dir_size(space / "cleaned") / 1048576, 1),
        "index": round(index_other / 1048576, 1),
        "outputs": round(dir_size(space / "outputs") / 1048576, 1),
    }

    # --- 5b) lexical (FTS5) indeksi: meta içerik imzası değiştiyse tazele (hata paketi bozmaz) ---
    # Paket dosyaları/manifest yazılmadan önce koşar: manifest.local_counts.lexical_chunks güncel
    # db'yi göstersin ve ilk koşu ile ikinci koşu (idempotentlik) aynı sayıyı yazsın.
    try:
        import lexical_indeks as _lex
        if _lex.gerekli_mi(space):
            r_lex = _lex.kur(space, sessiz=True)
            if not r_lex.get("atlandi") and not r_lex.get("guncel"):
                print(f"lexical: {fmt_n(int(r_lex.get('chunk', 0)))} chunk · {r_lex.get('boyut_mb', 0.0):.1f} MB · "
                      f"{r_lex.get('sure_sn', 0.0):.2f} sn -> index/lexical.sqlite", flush=True)
    except Exception as e:
        print(f"uyarı: lexical indeks kurulamadı: {type(e).__name__}: {e}", flush=True)

    # Yerel petek sayımları: paylaşım filtresi DAHİL (manifest.counts paylaşılan paket kapsamıdır).
    lc = local_counts(space)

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
    book_slug_set = set(all_slugs)
    book_norm_set = {_slug_norm(s) for s in all_slugs}
    pending_pdfs = sorted(s for s in raw_slugs if s not in book_slug_set and _slug_norm(s) not in book_norm_set)
    pending_other = sorted(s for s in raw["file_stems"]
                           if s not in raw["pdf_stems"] and s not in book_slug_set and _slug_norm(s) not in book_norm_set)
    no_pdf = [b["slug"] for b in books if not b["has_raw_pdf"]]
    raw_note = f"sources/raw: {raw['n_pdf']} PDF"
    if pending_pdfs:
        matched_pdf = raw["n_pdf"] - len(pending_pdfs)
        raw_note += (f" ({matched_pdf} PDF kitaplarla eşleşiyor; {len(pending_pdfs)} PDF henüz cleaned'da yok — "
                     f"convert bekliyor: {', '.join(pending_pdfs)})")
    if pending_other:
        raw_note += f"; ham dosya (PDF dışı) cleaned'da yok: {len(pending_other)} ({', '.join(pending_other)})"
    if no_pdf:
        raw_note += f"; ham PDF'i olmayan {len(no_pdf)} kitap: {', '.join(no_pdf)}."
    else:
        raw_note += " (tüm kitapların ham PDF'i var)."
    notes.append(raw_note)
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
    notes.append("Gezinme: python space_explore.py <space> overview|books|toc|search|read|table|slide|symbol|def|repo|card|entity|stats (stdlib, GPU'suz).")
    # v2 notları (mevcut notlar yukarıda korunur)
    notes.append("paket v2: kovan-space/2 — kind/sembol/tablo/slayt/repo/katman alanları eklendi (v1 alanları korunur).")
    notes.append("metin: tam chunk (P0-1) — read cleaned/<kitap>/<kitap>.md sayfa bloğunun tam metnini verir "
                 "(≤ ~2400 kar); chunk meta 'text' alanı tam metindir.")
    notes.append("tür dağılımı: " + (", ".join(f"{k} {v}" for k, v in kinds.items()) if kinds else "yok") + ".")
    notes.append(
        f"yeni katmanlar: sembol {fmt_n(counts['symbols'])} (index/symbols.tsv {'var' if symbols_exists else 'yok'}), "
        f"tablo {fmt_n(counts['tables'])} (index/tables/tables.jsonl {'var' if tables_exists else 'yok'}), "
        f"slayt {fmt_n(counts['slides'])} (index/slides.jsonl {'var' if slides_exists else 'yok'}), "
        f"repo {fmt_n(counts['repos'])} (index/repos/ {'var' if (repos_n_idx or repos_exists) else 'yok'}"
        + (f": {', '.join(repo_names)}" if repo_names else "")
        + f"); kod dosyası {fmt_n(counts['code_files'])}, kod satırı {fmt_n(counts['code_lines'])}."
    )
    if meta_warnings:
        notes.append(f"uyarı: bozuk/okunamayan _meta.json ({len(meta_warnings)}) → 'book' sayıldı: "
                     + "; ".join(meta_warnings) + ".")
    notes.append("lexical: index/lexical.sqlite (SQLite FTS5) — space_explore search hızlı yolu; "
                 "space_pack meta dosyalarının içerik imzası değişince tazeler; db yoksa eski BM25 fallback.")

    def _lc_fmt(v):
        return fmt_n(v) if isinstance(v, int) and not isinstance(v, bool) else "yok"

    notes.append(
        f"yerel indeks (tüm eserler): {fmt_n(lc['books'])} eser, {fmt_n(lc['chunks'])} chunk, "
        f"{_lc_fmt(lc['entities'])} varlık, {_lc_fmt(lc['relations'])} ilişki, {_lc_fmt(lc['cards'])} kart — "
        f"manifest 'counts' kapsam ({kapsam}) sayımlarıdır ({fmt_n(counts['books'])} eser/{fmt_n(counts['chunks'])} chunk)."
    )
    neden_sirali = _neden_sirali(plan["neden"])
    etiket_ozeti = ", ".join(
        f"{fmt_n(n)} {k}" for k, n in ([("acik", len(plan["acik"]))] + list(neden_sirali.items())) if n)
    if kapsam == PAYLASIM_KAPSAM:
        notes.append(
            "kapsam: tum — tüm eserler paket kapsamındadır; kullanım/lisans etiketi (mevcut/acik/kisisel/belirsiz) "
            "bilgi amaçlıdır, paket/paylaşım engeli değildir (D27/D28; kapsam dışı eser yok)."
            + (f" Kullanım etiketleri (bilgi): {etiket_ozeti}." if etiket_ozeti else "")
            + " Eski yalnız-açık davranış: python scripts/space_pack.py <petek> --kapsam acik. "
              "Ham petek klasörü tam metinleri (cleaned/, sources/, index/) içerir — "
              "paylaşmak için: python scripts/tasinabilir_paket.py --kapsam tum"
        )
    elif paylasim_durum == "var":
        if haric:
            neden_metin = " + ".join(
                f"{fmt_n(n)} {k}" + (" [lisans doğrulanmadı]" if k == "mevcut" else "")
                for k, n in neden_sirali.items())
            notes.append(
                f"paylaşım dışı: {len(haric)} eser ({neden_metin}) paylaşılan pakete "
                "(manifest, space_map, SPACE_GUIDE, README, toc.jsonl, entity_index.tsv) alınmadı; "
                "yalnız kullanım koşulu 'acik' eserler paylaşılabilir (--kapsam acik). Kişisel/belirsiz eserler "
                "yerel aramada kalır (silinmez); yerel indeksler (index/vector, index/lexical.sqlite, "
                "index/fact_cards) değiştirilmedi. Ham petek klasörü tam metinleri (cleaned/, sources/, index/) "
                "içerir — paylaşmak için: python scripts/tasinabilir_paket.py --kapsam acik"
            )
        else:
            notes.append(
                "paylaşım filtresi (--kapsam acik): kimlikler.json'daki tüm eserler kullanım koşulu 'acik' "
                "(paylaşım dışı eser yok); yalnız bu eserler paylaşılabilir. Ham petek klasörü tam metinleri "
                "(cleaned/, sources/, index/) içerir — paylaşmak için: python scripts/tasinabilir_paket.py --kapsam acik"
            )
    elif paylasim_durum == "yok":
        notes.append(
            "uyarı: kimlikler.json yok — '--kapsam acik' filtresi uygulanamadı; bu paket tüm yerel eserleri içerir. "
            "Paylaşmadan önce kimlikler.json ekleyip space_pack.py --kapsam acik komutunu yeniden koşun. "
            "Ham petek klasörü tam metinleri (cleaned/, sources/, index/) içerir."
        )
    else:  # "bozuk"
        notes.append(
            "uyarı: kimlikler.json okunamadı/boş — '--kapsam acik' filtresi uygulanamadı; bu paket tüm yerel "
            "eserleri içerir. Paylaşmadan önce kimlikler.json'u düzeltip space_pack.py --kapsam acik komutunu "
            "yeniden koşun. Ham petek klasörü tam metinleri (cleaned/, sources/, index/) içerir."
        )

    if kapsam == PAYLASIM_KAPSAM:
        paylasim = {
            "kapsam": PAYLASIM_KAPSAM,
            "kapsamdaki_eser": int(counts["books"]),
            "paylasilabilir_eser": int(counts["books"]),
            "disarida": 0,
            "disarida_neden": {},
            "not": KAPSAM_TUM_NOT,
        }
    elif paylasim_durum == "var":
        paylasim = {
            "kapsam": PAYLASIM_KAPSAM_ACIK,
            "kapsamdaki_eser": int(counts["books"]),
            "paylasilabilir_eser": int(counts["books"]),
            "disarida": len(haric),
            "disarida_neden": neden_sirali,
            "not": PAYLASIM_NOT,
        }
    else:
        paylasim = {
            "kapsam": "filtre-yok",
            "kapsamdaki_eser": int(counts["books"]),
            "paylasilabilir_eser": int(counts["books"]),
            "disarida": 0,
            "disarida_neden": {},
            "not": ("uyarı: kimlikler.json " + ("yok" if paylasim_durum == "yok" else "okunamadı/boş") +
                    " — '--kapsam acik' filtresi uygulanamadı; bu paket tüm yerel eserleri içerir. " + PAYLASIM_NOT),
        }

    layers = {
        # v1 anahtarları (düz yol metni) korunur
        "metin": "cleaned/<kitap>/<kitap>.md (+ cleaned/<kitap>/_meta.json)",
        "vector": "index/vector/_all.*",
        "graph": "outputs/logs/graph_*_clean.jsonl",
        "cards": "index/fact_cards/cards.*",
        # v2 yeni katmanlar: path/size/count/exists
        "symbols": {"path": "index/symbols.tsv", "exists": symbols_exists, "size": symbols_size,
                    "count": counts["symbols"]},
        "tables": {"path": "index/tables/tables.jsonl", "exists": tables_exists, "size": tables_size,
                   "count": n_tables},
        "slides": {"path": "index/slides.jsonl", "exists": slides_exists, "size": slides_size,
                   "count": counts["slides"]},
        "repo_map": {"path": "index/repo_map.md", "repos_dir": "index/repos/", "exists": repos_exists,
                     "size": repo_map_size + repos_dir_size, "count": counts["repos"]},
        "package": {"path": "manifest.json · SPACE_GUIDE.md · README.md · index/space_map.json · "
                            "index/toc.jsonl · index/entity_index.tsv",
                    "files": list(PACKAGE_FILES), "exists": True, "count": len(PACKAGE_FILES)},
    }

    manifest = {
        "format_version": FORMAT_VERSION,
        "slug": slug,
        "title": title,
        "generated_at": generated_at,
        "generator": GENERATOR,
        "counts": counts,
        "local_counts": lc,
        "paylasim": paylasim,
        "kinds": kinds,
        "sizes_mb": sizes_mb,
        "layers": layers,
        "books": books,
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
        "format_version": FORMAT_VERSION,
        "generated_at": generated_at,
        "books": fmt_n(counts["books"]),
        "chunks": fmt_n(counts["chunks"]),
        "entities": fmt_n(counts["entities"]),
        "relations": fmt_n(counts["relations"]),
        "cards": fmt_n(counts["cards"]),
        "symbols": fmt_n(counts["symbols"]),
        "tables": fmt_n(counts["tables"]),
        "slides": fmt_n(counts["slides"]),
        "repos": fmt_n(counts["repos"]),
        "code_files": fmt_n(counts["code_files"]),
        "code_lines": fmt_n(counts["code_lines"]),
        "kinds": ", ".join(f"{k} {v}" for k, v in kinds.items()) or "yok",
        "pdfs": str(raw["n_pdf"]),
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
        "kinds": kinds,
        "sizes_mb": sizes_mb,
        "layers": {
            "metin": {
                "path": "cleaned/<kitap>/<kitap>.md (+ cleaned/<kitap>/_meta.json)",
                "what": "Markdown metin; blok işaretleri <!-- s.N --> (kitap/ofis/kod/repo); tür _meta.json'dan (yoksa: book)",
                "books": len(books),
                "kinds": kinds,
                "command": "read <kitap> <sayfa>",
            },
            "vector": {
                "path": "index/vector/_all.meta.jsonl + _all.npy (+ <kitap>.meta.jsonl/.npy)",
                "what": "chunk meta {book,p0,p1,text,kind,loc,…} (satır sırası = _all.npy satırı); bge-m3 1024d vektörler (GPU'lu arama)",
                "chunks": counts["chunks"],
                "command": "search \"sorgu\" [--k 5] [--kind K]",
            },
            "graph": {
                "path": "outputs/logs/graph_entities_clean.jsonl + graph_edges_clean.jsonl",
                "what": "varlık {h,file,name,type,desc,kaynaklar,kaynak_sayisi,kitaplar,es_anlamli?} · "
                        "ilişki {h,file,from,to,type,evidence,kaynaklar,kaynak_sayisi,kitaplar,kanitlar} "
                        "(kaynaklar: [{book,page}]; H7 birleştirme)",
                "entities": counts["entities"],
                "relations": counts["relations"],
                "command": "entity \"ad\"",
            },
            "cards": {
                "path": "index/fact_cards/cards.jsonl + cards.npy",
                "what": "fact-card {name,type,text,books,deg,kaynaklar,kaynak_kitaplar,kaynak_sayisi,es_anlamli}; "
                        "cards.npy satırı = cards.jsonl satırı; sayfa önerileri cards.pages.tsv (varsa)",
                "cards": counts["cards"],
                "command": "card \"ad\"",
            },
            "symbols": {
                "path": "index/symbols.tsv",
                "what": "sembol indeksi: book, path, name, type, container, line_start, line_end, sig, doc90, no",
                "exists": symbols_exists,
                "count": counts["symbols"],
                "command": "symbol \"<ad>\" | def \"<ad>\"",
            },
            "tables": {
                "path": "index/tables/tables.jsonl",
                "what": "tablo üst verisi: {table_id, book, kind, sheet, pages, range, headers, n_rows, n_cols, formulas, md_offset}",
                "exists": tables_exists,
                "count": counts["tables"],
                "command": "table <kitap> <sayfa|sheet> [--range A1:D10] [--formula]",
            },
            "slides": {
                "path": "index/slides.jsonl",
                "what": "slayt üst verisi: {book, slide_no, pages, title, bullets, notes_chars, images, tables}",
                "exists": slides_exists,
                "count": counts["slides"],
                "command": "slide <deck> <no>",
            },
            "repo_map": {
                "path": "index/repo_map.md + index/repos/<slug>.json (+ index/files.tsv)",
                "what": "repo haritası: diller, LOC, giriş noktaları, sıcak dosyalar, en çok sembollü dosyalar",
                "exists": repos_exists,
                "count": counts["repos"],
                "command": "repo <ad> [--tree|--symbols|--hot|--file <yol>]",
            },
            "package": {
                "path": "manifest.json · SPACE_GUIDE.md · README.md · index/space_map.json · index/toc.jsonl · index/entity_index.tsv",
                "what": "bu paket (space_pack.py) — agent'ın ilk bakacağı hafif dosyalar",
                "files": list(PACKAGE_FILES),
                "command": "overview",
            },
            # v1 uyumluluk anahtarları (eski okuyucular için korunur)
            "cleaned": {
                "path": "cleaned/<kitap>/<kitap>.md",
                "what": "Markdown metin; sayfa işaretleri <!-- s.N --> (p0=0 olan kitaplarda işaret yok)",
            },
            "sources": {
                "path": "sources/raw/*",
                "what": "ham kaynaklar (PDF/ofis/kod; taşımada çıkarılabilir; light paket)",
                "pdfs": raw["n_pdf"],
                "pending_pdfs": len(pending_pdfs),
            },
            "pack": {
                "path": "manifest.json · SPACE_GUIDE.md · index/space_map.json · index/toc.jsonl · index/entity_index.tsv",
                "what": "bu paket (space_pack.py) — agent'ın ilk bakacağı hafif dosyalar",
            },
        },
        "komutlar": list(EXPLORE_COMMANDS),
        "komut_kullanim": dict(EXPLORE_USAGE),
        "books": [{"slug": b["slug"], "kind": b["kind"], "chunks": b["chunks"], "pages": b["pages"],
                   "md_bytes": b["md_bytes"], "has_raw": b["has_raw"], "has_raw_pdf": b["has_raw_pdf"],
                   "symbols": b["symbols"], "sheets": b["sheets"], "slides": b["slides"]} for b in books],
        "top_entities": top_entities,
        "top_symbol_files": top_symbol_files,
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
            "commands": [EXPLORE_USAGE[name] for name in EXPLORE_COMMANDS],
            "komutlar": list(EXPLORE_COMMANDS),
            "max_tokens": 1200,
        },
        "notes": [
            "Token bütçesi: her komut sonunda [~N token]; --max-tokens N (varsayılan 1200 ≈ 4.800 kar) çıktıyı keser.",
            "Atıf: [K: kitap, s.X] · [K: kitap, s.Formuller!C2] · [K: sunum, slayt 4] · [K: repo/scripts/x.py, L199-L293].",
            "read cleaned/<kitap>/<kitap>.md sayfa bloğunun tam metnini verir (≤ ~2400 kar); uzun sayfada --parca N ile devamı; bütçe için --max-tokens.",
            "Büyük katman jsonl'lerini (vector meta, cards, graf) doğrudan okuma; space_explore.py komutlarını kullan.",
        ],
        "tips": [
            "Akış: overview → books → (search | symbol | table | slide | repo) → read → card/entity. Büyük jsonl'leri doğrudan okuma.",
            "space_explore.py her komut sonunda [~N token] basar; --max-tokens N (varsayılan 1200) ile kırpar.",
            "search LEXICAL'dir (BM25, GPU'suz): Türkçe büyük/küçük harf ve diakritik duyarsız (ucak = Uçak, phugoid = Phugoid); --kind K tür süzer.",
            "Chunk metinleri ağırlıklı İngilizcedir; Türkçe kavram adları için card/entity kullan (kartlar Türkçe özet içerir).",
            "Atıf: [K: kitap, s.X] · [K: kitap, s.Formuller!C2] · [K: sunum, slayt 4] · [K: repo/scripts/x.py, L199-L293]; sayfa yoksa (p0=0) [K: kitap].",
            "read cleaned md'deki sayfa bloğunun tam metnini verir (≤ ~2400 kar; parçalı sayfada devamı --parca N); tablo için table, slayt için slide, kod sembolü için symbol/def, repo için repo komutu.",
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

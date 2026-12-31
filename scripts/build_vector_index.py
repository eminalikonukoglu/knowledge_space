"""KOVAN — tam korpus vektör indeksi (API'siz katman).

cleaned/ altındaki DOGRULANMIS kitapların tamamını:
  sayfa-işaretli chunk -> bge-m3 (GPU, max_seq 512) -> index/vector/<kitap>.npy + <kitap>.meta.jsonl

Temsil derinliği (6. tur, P0-1; chunk v2: 7. tur):
  - <kitap>.meta.jsonl satırı v2 şemasıdır: {book,p0,p1,text:<TAM METİN>,kind,loc} (+ kod
    chunk'ında symbol,symbol_type,lang). Metin 500 karakterde KIRPILMAZ.
  - _all tekilleştirmesi TAM METNİN sha1'i iledir (ilk 500 karakter öneki değil): aynı tam metin
    bir kez kalır; ilk 500 karakteri aynı olup kuyruğu farklı chunk'ların ikisi de kalır.
  - Tazelik (H8): <kitap>.stamp.json (md_sha1,md_mtime,chunks,model,chunk_surum,seq,built_at).
    npy+meta varsa, stamp VARSA, stamp.md_sha1 == md dosya sha1'i, `chunk_surum` == CHUNK_SURUM
    ("v2") ve `model` == model_adi() (embedding model adı, ör. "bge-m3") ise atlanır (metin aynı
    -> mtime değişse bile gömülmez). Stamp yoksa (stampsız eski indeks, ör. makine-ogrenmesi
    peteği) ya da chunk_surum/model alanları yoksa/farklıysa eser YENİDEN gömülür (chunk yöntemi
    ya da model değişince indeks bayatlar). `--yenile <slug>` (tekrarlanabilir) kitabı stamp'ten
    bağımsız yeniden gömer.
  - Hata / dayanıklılık (H12): satır uyumsuzluğu (meta satır sayısı != npy satır sayısı), boş/bozuk
    meta satırı, npy okunamaması ya da encode hatası: kitap `hatalar` listesine yazılır ve `_all`'a
    alınmaz. Per-book npy/meta/stamp yalnız başarılı encode sonrası atomik yazılır; `_all.npy` /
    `_all.meta.jsonl` YALNIZ tüm eserler başarılıysa (hatalar boşsa) yazılır. Herhangi bir hata
    varsa eski `_all` dokunulmadan korunur ve `main` sıfırdan farklı çıkış kodu (1) döndürür.
  - npy/meta/stamp yazımları atomiktir (tmp + os.replace).
  - Dosyaları (md, stamp, npy, meta) son koşudan beri değişmemiş eser açılmaz: satırları önceki `_all`dan kopyalanır
    (OncekiAll, `_all.iz.npz`). Sonuç, her eseri dosyalarından okumakla bayt bayt aynıdır.

chunk_book (7. tur "chunk v2"): MAX_CHARS = 1200 chunk başına SERT tavandır (önerilen ~300 token;
bge-m3 512 token sınırı ve LLM prompt ~1800 kar kırpma sınırının içinde kalır). <!-- s.N --> sayfa
blokları önce sayfa içi parçalara (paragraf; paragraf >1200 ise cümle/satır; gerekirse kelime/
karakter) bölünür, <=1200 birimlere paketlenir, sonra ardışık birimler sayfalar arası aç gözlü
<=1200'e birleştirilir. Her chunk <=1200 kar: büyük sayfa birden çok chunk (hepsi p0=p1=sayfa),
küçük ardışık sayfalar tek chunk (p0..p1). Sayfa işareti olmayan md: paragraflar <=1200 chunk'lara
bölünür (p0=p1=0). Boş sayfa/parça atlanır; tümü boşsa boş liste.

Kitap-basina resume: yukaridaki tazelik kararı.
Sonunda altin sorular butun indekse karsi kosulur -> outputs/testler/retrieval_full.md
"""
import argparse, contextlib, hashlib, io, json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp
import vektor_dosya as vd

ROOT = kp.space_root()
CLEAN = ROOT / "cleaned"
IDXD = ROOT / "index" / "vector"
RAPOR = ROOT / "outputs" / "testler" / "retrieval_full.md"
MODELDIR = kp.resolve_model_dir(kp.MODEL_EMB_REPO, default=None)
MAX_CHARS = 1200  # chunk başına sert tavan (önerilen ~300 token; bge-m3 512 token / prompt 1800 kar)
MODEL_ADI = "bge-m3"
MAX_SEQ = 512
CHUNK_SURUM = "v2"  # chunk_book sürümü (MAX_CHARS=1200); değişince stamp'taki eski indeksler yeniden gömülür


# ------------------------------------------------------------------ saf yardimcilar

def metin_sha1(text: str) -> str:
    """Tam metnin UTF-8 sha1 ozeti (dedupe anahtari)."""
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def dosya_sha1(path: Path) -> str:
    """Dosya baytlarinin sha1 ozeti (parca parca okunur)."""
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def simdi_iso() -> str:
    """UTC ISO-8601 zaman damgasi (stamp.built_at)."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def atomik_yaz_bytes(path: Path, data: bytes):
    """Dosyayi tmp + os.replace ile atomik yazar (yarim dosya kalmaz)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp{os.getpid()}")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def atomik_yaz_metin(path: Path, text: str):
    """Metni UTF-8 olarak atomik yazar."""
    atomik_yaz_bytes(path, text.encode("utf-8"))


def atomik_kaydet_npy(path: Path, arr):
    """numpy dizisini atomik kaydeder (tmp adi .npy ile biter; np.save uzantiyi korur)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.stem}.tmp{os.getpid()}.npy")
    try:
        np.save(tmp, arr)
        os.replace(tmp, path)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def jsonl_satirlari(metin: str) -> list:
    """JSONL metninin satirlari, yalniz satir sonundan bolunur.

    str.splitlines() metnin icindeki U+2028, U+2029 ve U+0085'te de boler: tek bir boyle karakter satir sayisini bozup
    butun korpusun _all indeksini durduruyordu.
    """
    satirlar = metin.split("\n")
    return satirlar[:-1] if satirlar[-1] == "" else satirlar


def jsonl_metni(satirlar) -> str:
    """Satir listesini (dict ya da hazir JSON metni) satir sonlu JSONL metnine cevirir."""
    out = []
    for s in satirlar:
        out.append(s if isinstance(s, str) else json.dumps(s, ensure_ascii=False))
    return "\n".join(out) + ("\n" if out else "")


# ---------------------------------------------------------------- chunk v2 (7. tur)

# Cümle/satır sınırı: . ? ! ; ardından boşluk (bu boşluk atılır) ya da satır sonu.
_CUMLE_AYIR = re.compile(r"(?<=[.?!;])[ \t]+|\s*\n\s*")


def _kelime_bol(metin: str, max_kar: int) -> list[str]:
    """Uzun bir metni kelime sınırlarından <=max_kar parçalara böler.

    Tek "kelime" bile max_kar'dan uzunsa (boşluksuz dev dizi) karakterle bölünür.
    Hiçbir parça max_kar'ı aşmaz; metin içeriği korunur (kelimeler arası boşluk tekleştirilir).
    """
    kelimeler = metin.split()
    out, cur = [], ""
    for w in kelimeler:
        if len(w) > max_kar:
            if cur:
                bos = max_kar - len(cur) - 1
                if bos > 0:
                    out.append(cur + " " + w[:bos])
                    w = w[bos:]
                else:
                    out.append(cur)
                cur = ""
            while len(w) > max_kar:
                out.append(w[:max_kar])
                w = w[max_kar:]
            cur = w
            continue
        if cur and len(cur) + 1 + len(w) > max_kar:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}" if cur else w
    if cur:
        out.append(cur)
    return [p for p in out if p]


def _paragraf_bol(paragraf: str, max_kar: int) -> list[str]:
    """Bir paragrafı <=max_kar parçalara böler: önce cümle/satır, gerekirse kelime/karakter sınırı."""
    paragraf = (paragraf or "").strip()
    if not paragraf:
        return []
    if len(paragraf) <= max_kar:
        return [paragraf]
    segmentler = [s.strip() for s in _CUMLE_AYIR.split(paragraf) if s and s.strip()]
    if len(segmentler) <= 1:
        return _kelime_bol(paragraf, max_kar)
    parcalar, cur = [], ""
    for seg in segmentler:
        if len(seg) > max_kar:
            if cur:
                parcalar.append(cur)
                cur = ""
            parcalar.extend(_kelime_bol(seg, max_kar))
            continue
        if cur and len(cur) + 1 + len(seg) > max_kar:
            parcalar.append(cur)
            cur = seg
        else:
            cur = f"{cur} {seg}" if cur else seg
    if cur:
        parcalar.append(cur)
    return [p for p in parcalar if p]


def _sayfa_birimleri(no: int, metin: str, max_kar: int | None = None) -> list[tuple]:
    """Bir sayfanın strip edilmiş metnini <=max_kar birimlere boler: [(sayfa_no, metin), ...].

    - len(metin) <= max_kar ise tek birim: [(no, metin)] (sayfa metni aynen korunur).
    - Değilse önce paragraf sınırlarından (\\n\\s*\\n), uzun paragraflar cümle/satır/kelime/karakter
      sınırından <=max_kar parçalara bölünür; parçalar sayfa içinde sırayla <=max_kar birimlere
      paketlenir ("\\n\\n" ile birleştirilir). Aynı sayfa birden çok birim verebilir (hepsi aynı no).
    - Boş metin -> [].
    """
    max_kar = MAX_CHARS if max_kar is None else int(max_kar)
    metin = (metin or "").strip()
    if not metin:
        return []
    if len(metin) <= max_kar:
        return [(no, metin)]
    paragraflar = [p.strip() for p in re.split(r"\n\s*\n", metin) if p.strip()]
    parcalar = []
    for p in paragraflar:
        parcalar.extend(_paragraf_bol(p, max_kar))
    birimler, cur = [], ""
    for parca in parcalar:
        if not parca:
            continue
        if cur and len(cur) + 2 + len(parca) > max_kar:
            birimler.append((no, cur))
            cur = parca
        else:
            cur = f"{cur}\n\n{parca}" if cur else parca
    if cur:
        birimler.append((no, cur))
    return birimler


def _sayfasiz_chunklar(slug: str, text: str, max_kar: int) -> list[tuple]:
    """Sayfa işareti olmayan md: paragrafları <=max_kar chunk'lara böl (p0=p1=0)."""
    paras = [t.strip() for t in re.split(r"\n\s*\n", text) if t.strip()]
    parcalar = []
    for p in paras:
        parcalar.extend(_paragraf_bol(p, max_kar))
    chunks, cur = [], ""
    for p in parcalar:
        if not p:
            continue
        if cur and len(cur) + 2 + len(p) > max_kar:
            chunks.append(cur)
            cur = p
        else:
            cur = f"{cur}\n\n{p}" if cur else p
    if cur:
        chunks.append(cur)
    return [(slug, 0, 0, t) for t in chunks]


def chunk_book(md: Path):
    """cleaned md'yi <=MAX_CHARS (1200) chunk'lara boler: [(kitap, p0, p1, tam_metin), ...].

    Chunk v2 (7. tur):
    - <!-- s.N --> sayfa blokları okunur; her sayfa metni sayfa içi parçalara (paragraf > cümle/
      satır > kelime > karakter sınırı) bölünüp <=1200 birimlere paketlenir (bkz. _sayfa_birimleri).
    - Ardışık birimler sayfalar arası aç gözlü birleştirilir: toplam + "\\n\\n" <= 1200 ise aynı
      chunk; değilse yeni chunk. Sonuçta HER chunk <=1200 kar. Büyük sayfa birden çok chunk
      (hepsi p0=p1=sayfa_no); küçük ardışık sayfalar tek chunk (p0..p1).
    - Sayfa işareti olmayan md: paragraflar <=1200 chunk'lara bölünür (p0=p1=0).
    - Boş sayfa/parça atlanır; tümü boşsa boş liste. Dönen metinler TAMDIR (kırpma yok; parçalar
      "\\n\\n" ile birleştirilir, içerik kaybı yok).
    """
    text = md.read_text(encoding="utf-8", errors="ignore")
    parts = re.split(r"<!--\s*s\.(\d+)\s*-->", text)
    pages = []
    for i in range(1, len(parts) - 1, 2):
        pages.append((int(parts[i]), parts[i + 1].strip()))
    if not pages:
        # Marker cikti gibi sayfa isaretsiz md: paragraflar <=MAX_CHARS chunk'lara bolunur,
        # sayfa numarasi bilinmedigi icin 0-0 (yer bilgisi harici kanitla gelir)
        return _sayfasiz_chunklar(md.parent.name, text, MAX_CHARS)
    units = []
    for no, t in pages:
        units.extend(_sayfa_birimleri(no, t, MAX_CHARS))
    if not units:
        return []
    chunks, cur, p0, p1 = [], "", None, None
    for no, t in units:
        if not cur:
            cur, p0, p1 = t, no, no
        elif len(cur) + 2 + len(t) <= MAX_CHARS:
            cur = f"{cur}\n\n{t}"
            p1 = no
        else:
            chunks.append((p0, p1, cur))
            cur, p0, p1 = t, no, no
    if cur:
        chunks.append((p0, p1, cur))
    return [(md.parent.name, a, b, t) for a, b, t in chunks]

# ------------------------------------------------------------ meta v2 (kind/loc/symbol)

_UZANT_DIL = {
    ".py": "py", ".pyw": "py", ".js": "js", ".jsx": "js", ".mjs": "js", ".ts": "ts", ".tsx": "ts",
    ".java": "java", ".kt": "kotlin", ".kts": "kotlin", ".go": "go", ".rb": "rb", ".rs": "rust",
    ".c": "c", ".h": "c", ".cc": "cpp", ".cpp": "cpp", ".cxx": "cpp", ".hpp": "cpp", ".hh": "cpp",
    ".cs": "cs", ".php": "php", ".swift": "swift", ".sh": "sh", ".bash": "sh", ".ps1": "powershell",
    ".r": "r", ".m": "matlab", ".scala": "scala", ".lua": "lua", ".sql": "sql", ".dart": "dart",
}


def _json_oku_yumusak(path: Path, varsayilan):
    """JSON dosyasi varsa ve gecerliyse icerigini, yoksa/bozuksa varsayilani dondurur."""
    try:
        path = Path(path)
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return varsayilan


def _sembol_oku(md_dir: Path) -> dict:
    """cleaned/<slug>/symbols.jsonl -> {no: satir} sozlugu (bozuk satirlar atlanir)."""
    out = {}
    p = Path(md_dir) / "symbols.jsonl"
    if not p.is_file():
        return out
    try:
        satirlar = jsonl_satirlari(p.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return out
    for ln in satirlar:
        ln = ln.strip()
        if not ln:
            continue
        try:
            r = json.loads(ln)
        except Exception:
            continue
        if not isinstance(r, dict):
            continue
        try:
            no = int(r.get("no"))
        except Exception:
            continue
        out[no] = r
    return out


def _meta_ek_bilgi(md_dir: Path) -> dict:
    """cleaned/<slug>/_meta.json + symbols.jsonl -> meta_satiri icin ek bilgi.

    Donen: {"kind": str, "meta": dict, "semboller": {no: satir}}.
    _meta.json yoksa/bozuksa kind="book" (eski PDF/MD kitaplari icin geriye uyum).
    """
    md_dir = Path(md_dir)
    meta = _json_oku_yumusak(md_dir / "_meta.json", {})
    if not isinstance(meta, dict):
        meta = {}
    kind = meta.get("kind")
    if not isinstance(kind, str) or not kind.strip():
        kind = "book"
    return {"kind": kind.strip(), "meta": meta, "semboller": _sembol_oku(md_dir)}


def _sayfa_esle(kayitlar, sayfa):
    """sheets/slides listesinde `pages` icinde `sayfa` gecen kaydi dondurur (yoksa None)."""
    if not isinstance(kayitlar, list):
        return None
    for k in kayitlar:
        if not isinstance(k, dict):
            continue
        sayfalar = k.get("pages")
        if not isinstance(sayfalar, list):
            continue
        try:
            if sayfa in {int(x) for x in sayfalar}:
                return k
        except Exception:
            continue
    return None


def _chunk_sembol(ek: dict, p0, p1):
    """Kod chunk'i ise (p0==p1 ve symbols.jsonl'de o `no` var) sembol satirini dondurur."""
    if not ek or p0 != p1:
        return None
    row = (ek.get("semboller") or {}).get(p0)
    if not isinstance(row, dict):
        return None
    if not row.get("name") or row.get("line_start") is None or row.get("line_end") is None:
        return None
    return row


def _dil_bul(kind: str, meta: dict, sembol: dict):
    """Kod chunk'inin dili: sembol/meta alanlari -> repo yol uzantisi -> tek dilli repo."""
    d = sembol.get("lang") or meta.get("lang")
    if d:
        return d
    yol = sembol.get("path")
    if yol:
        uz = Path(str(yol)).suffix.lower()
        if uz in _UZANT_DIL:
            return _UZANT_DIL[uz]
        if uz:
            return uz.lstrip(".")
    if kind == "py":
        return "py"
    langs = meta.get("langs")
    if kind == "repo" and isinstance(langs, dict) and len(langs) == 1:
        return str(next(iter(langs)))
    return None


def _loc_hesapla(kind: str, p0: int, p1: int, meta: dict, sembol) -> str:
    """Yer bilgisi: kod sembolu / xlsx sayfa / pptx slayt eslemesi; yoksa s.p0[-p1]."""
    if sembol is not None and p0 == p1:
        aralik = f"L{sembol['line_start']}-L{sembol['line_end']}"
        yol = sembol.get("path")
        if kind == "repo" or yol:
            return f"{yol}:{aralik}" if yol else aralik
        return aralik
    if p0 == p1:
        if kind == "xlsx":
            sh = _sayfa_esle(meta.get("sheets"), p0)
            if sh and sh.get("name") is not None and sh.get("range"):
                return f"{sh['name']}!{sh['range']}"
        elif kind == "pptx":
            sl = _sayfa_esle(meta.get("slides"), p0)
            if sl and sl.get("no") is not None:
                return f"slayt {sl['no']}"
    return f"s.{p0}" if p0 == p1 else f"s.{p0}-{p1}"


def meta_satiri(book: str, p0: int, p1: int, text: str, ek: dict | None = None) -> dict:
    """Tek meta satiri (v2): book, p0, p1, text (TAM), kind, loc [+ symbol, symbol_type, lang].

    ek: _meta_ek_bilgi(md_dir) ciktisi; None ise kind="book", sembol eslemesi yok.
    symbol/symbol_type/lang yalniz kod chunk'inda (p0==p1 ve symbols.jsonl'de o no varsa) eklenir.
    """
    ek = ek or {}
    kind = ek.get("kind") or "book"
    meta = ek.get("meta") or {}
    sembol = _chunk_sembol(ek, p0, p1)
    satir = {
        "book": book, "p0": int(p0), "p1": int(p1), "text": text,
        "kind": kind, "loc": _loc_hesapla(kind, p0, p1, meta, sembol),
    }
    if sembol is not None:
        satir["symbol"] = sembol.get("name")
        satir["symbol_type"] = sembol.get("type")
        satir["lang"] = _dil_bul(kind, meta, sembol)
    return satir


def gome_metni(slug: str, text: str, ek: dict | None = None, p0=None, p1=None) -> str:
    """Gomme metni: kitap icin "kitap | metin"; kod chunk'inda sembol varsa "kitap | sembol | metin"."""
    sembol = _chunk_sembol(ek or {}, p0, p1) if p0 is not None else None
    if sembol is not None and sembol.get("name"):
        return f"{slug} | {sembol['name']} | {text}"
    return f"{slug} | {text}"


# ------------------------------------------------------------------ tazelik damgasi

def stamp_yolu(idxd: Path, slug: str) -> Path:
    return Path(idxd) / f"{slug}.stamp.json"


def stamp_oku(idxd: Path, slug: str):
    """<slug>.stamp.json icerigi (dict); yoksa/bozuksa None."""
    d = _json_oku_yumusak(stamp_yolu(idxd, slug), None)
    return d if isinstance(d, dict) else None


def model_adi() -> str:
    """Tazelik damgasi icin embedding model adi (orn. "bge-m3").

    MODELDIR (build_vector_index.py) cozulduyse ya da kp.embedding_model_dir() bir yol
    donduruyorsa onun mantiksal adi kullanilir (yol icinde "bge-m3" gecerse "bge-m3";
    snapshot hash'i gibi adsiz dizinlerde MODEL_ADI sabitine dusulur).
    """
    aday = MODELDIR
    if aday is None:
        try:
            aday = kp.embedding_model_dir()
        except Exception:
            aday = None
    if aday:
        p = Path(str(aday))
        for parca in reversed(p.parts):
            if "bge-m3" in parca.lower():
                return "bge-m3"
        ad = p.name
        if ad and not re.fullmatch(r"[0-9a-f]{16,}", ad):
            return ad
    return MODEL_ADI


def stamp_olustur(md: Path, chunks: int, built_at: str | None = None,
                  model: str | None = None, chunk_surum: str | None = None) -> dict:
    """Tazelik damgasi sozlugu: md_sha1, md_mtime, chunks, model, chunk_surum, seq, built_at.

    H8: `model` = embedding model adi (model_adi()), `chunk_surum` = CHUNK_SURUM ("v2").
    Bu iki alan stamp'ta yoksa/farkliysa tazelik_karari "yeniden_gom" doner.
    """
    md = Path(md)
    return {
        "md_sha1": dosya_sha1(md),
        "md_mtime": float(md.stat().st_mtime),
        "chunks": int(chunks),
        "model": model or model_adi(),
        "chunk_surum": chunk_surum or CHUNK_SURUM,
        "seq": MAX_SEQ,
        "built_at": built_at or simdi_iso(),
    }


def stamp_yaz(idxd: Path, slug: str, md: Path, chunks: int) -> dict:
    """<slug>.stamp.json dosyasini atomik yazar ve icerigini dondurur."""
    s = stamp_olustur(md, chunks)
    atomik_yaz_metin(stamp_yolu(idxd, slug), json.dumps(s, ensure_ascii=False) + "\n")
    return s


def tazelik_karari(md: Path, npy: Path, met: Path, stamp: dict | None = None) -> str:
    """Kitap icin "atla" | "yeniden_gom" karari (saf; model gerektirmez).

    - npy veya meta yoksa: "yeniden_gom".
    - stamp yoksa (eski stampsiz indeks; or. makine-ogrenmesi petegi): "yeniden_gom" — indeksin
      hangi chunk surumu/model ile uretildigi bilinmez, guvenilmez (H8).
    - stamp varsa ve `chunk_surum` != CHUNK_SURUM ("v2") ya da `model` != model_adi():
      "yeniden_gom" (eski stamp'larda bu alanlar yoktur -> yeniden gomulur; H8).
    - stamp.md_sha1 != md dosya sha1'i: "yeniden_gom" (metin degismis).
    - aksi halde: "atla".
    stamp verilmezse npy'nin yanindaki <slug>.stamp.json okunur.
    """
    md, npy, met = Path(md), Path(npy), Path(met)
    if not (npy.is_file() and met.is_file()):
        return "yeniden_gom"
    if stamp is None:
        slug = npy.name[:-4] if npy.name.endswith(".npy") else md.parent.name
        stamp = stamp_oku(npy.parent, slug)
    if not isinstance(stamp, dict):
        return "yeniden_gom"
    if stamp.get("chunk_surum") != CHUNK_SURUM:
        return "yeniden_gom"
    if stamp.get("model") != model_adi():
        return "yeniden_gom"
    if stamp.get("md_sha1") != dosya_sha1(md):
        return "yeniden_gom"
    return "atla"


# ------------------------------------------------------- satir dogrulama / _all dedupe

def _meta_satirlari_coz(met_lines):
    """JSONL satirlarini dict listesine cevirir; bos/bozuk/uyumsuz satir varsa (None, hata)."""
    out = []
    for j, ln in enumerate(met_lines, 1):
        if not ln.strip():
            return None, f"satir {j}: bos"
        try:
            o = json.loads(ln)
        except Exception as e:
            return None, f"satir {j}: JSON bozuk ({e})"
        if not isinstance(o, dict):
            return None, f"satir {j}: JSON nesnesi degil"
        if not isinstance(o.get("text"), str):
            return None, f"satir {j}: 'text' metin degil"
        out.append(o)
    return out, None


def _ilk_gecen(ozetler, seen):
    """Metin ozeti ne `seen`de ne de listede daha once gecen satirlar True (seen degismez)."""
    yerel, out = set(), np.zeros(len(ozetler), dtype=bool)
    for j, h in enumerate(ozetler):
        out[j] = h not in seen and h not in yerel
        yerel.add(h)
    return out


def _all_ekle(all_meta, all_emb, seen, satirlar, E):
    """Dogrulanmis kitabin satirlarini tam-metin sha1 dedupe ile _all'a ekler.

    seen: simdiye kadar gorulen metin_sha1 kumesi (yerinde guncellenir).
    E: kitabin vektor dizisi (satirlar ile ayni sirada). (satir ozetleri, eklenen satirlarda True) dondurur.
    """
    ozetler = [metin_sha1(o["text"]) for o in satirlar]
    kaldi = _ilk_gecen(ozetler, seen)
    seen.update(ozetler)
    all_meta.extend(o for o, k in zip(satirlar, kaldi) if k)
    if kaldi.any():
        all_emb.append(np.asarray(E if kaldi.all() else E[kaldi]))
    return ozetler, kaldi


# ------------------------------------------------- degismeyen eserler: onceki _all'dan kopya

IZ_ADI = "_all.iz.npz"
IZ_YOK = [-1] * 8           # hicbir dosyayla eslesmez: eser sonraki kosuda dosyalarindan okunur


def _dosya_izi(yol) -> list:
    st = os.stat(yol)
    return [st.st_mtime_ns, st.st_size]


def _eser_izi(md: Path, idxd: Path) -> list:
    """Eserin md, damga, vektor ve satir dosyalarinin (degisme ani, boyut) dizisi; eksik dosya varsa IZ_YOK."""
    slug = md.parent.name
    try:
        return [x for p in (md, *(idxd / f"{slug}{ek}" for ek in (".stamp.json", ".npy", ".meta.jsonl"))) for x in _dosya_izi(p)]
    except OSError:
        return IZ_YOK


class OncekiAll:
    """Son yazilan _all: dosyalari degismemis eserin satirlari, eserin dosyalari hic acilmadan buradan kopyalanir.

    Sabit diskte eser basina dort dosya acmak 0,3 sn suruyor ve bu her kosuda butun korpus icin yineleniyordu; dosya
    bilgisi 2.600 eserde 0,5 sn'de okunur. Iz dosyasi (`_all.iz.npz`) eser sirasini, satir ozetlerini ve hangi satirin
    _all'a girdigini tutar. _all'in kendisi, bolme surumu ya da model izdekinden farkliysa iz kullanilmaz.
    """

    def __init__(self, idxd: Path):
        self.idxd, self.yer, self._dosya = Path(idxd), {}, []
        try:
            with np.load(self.idxd / IZ_ADI) as z:
                ust = json.loads(z["ust"].tobytes())
                self.izler, self.ozet, self.kaldi = z["izler"].tolist(), z["ozet"].reshape(-1, 20), z["kaldi"]
                adet, boy = z["adet"], z["boy"]
            if ust["surum"] != [CHUNK_SURUM, model_adi()]:
                return
            self.d = int(ust["d"])
            self.satir = np.concatenate([[0], np.cumsum(adet)])
            self.vektor = np.concatenate([[0], np.cumsum(self.kaldi)])[self.satir]
            self.bayt = np.concatenate([[0], np.cumsum(boy)])
            for ad, iz in zip(("_all.npy", "_all.meta.jsonl"), ust["all"]):
                self._dosya.append(vd._ac(self.idxd / ad, tuple(iz)))
            if [iz[1] for iz in ust["all"]] == [vd.CiftYazici.BASLIK + int(self.vektor[-1]) * self.d * 4, int(self.bayt[-1])]:
                self.yer = {ad: i for i, ad in enumerate(ust["adlar"])}
        except Exception:           # iz yok, bozuk ya da _all baskasinca yenilenmis: her eser dosyalarindan okunur
            self.yer = {}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        for f in self._dosya:       # acik kalirsa Windows'ta yeni _all yerine konamaz
            f.close()

    def degismeyen(self, books) -> set:
        """Dosyalari iz yazildigindan beri degismemis eserlerin adlari."""
        aday = [d for d in books if d.name in self.yer]
        with ThreadPoolExecutor(16) as ex:
            izler = ex.map(lambda d: _eser_izi(d / f"{d.name}.md", self.idxd), aday)
            return {d.name for d, iz in zip(aday, izler) if iz != IZ_YOK and iz == self.izler[self.yer[d.name]]}

    def _oku(self, f, bas, boy):
        f.seek(int(bas))
        b = f.read(int(boy))
        if len(b) != boy:
            raise OSError(f"{f.name}: beklenen {boy} bayt, okunan {len(b)}")
        return b

    def al(self, slug: str, seen: set):
        """(vektorler, satir baytlari, satir ozetleri, kalan satirlarda True); eser dosyalarindan okunmaliysa None."""
        i = self.yer[slug]
        a, b = self.satir[i], self.satir[i + 1]
        h = self.ozet[a:b].tobytes().hex()
        ozetler = [h[j:j + 40] for j in range(0, len(h), 40)]
        eski, kaldi = self.kaldi[a:b], _ilk_gecen(ozetler, seen)
        if (kaldi & ~eski).any():   # ayni metni tasiyan onceki eser gitti: satir artik burada kalmali, _all'da ise yok
            return None
        satir_boy = self.d * 4
        try:
            E = self._oku(self._dosya[0], vd.CiftYazici.BASLIK + self.vektor[i] * satir_boy, eski.sum() * satir_boy)
            m = self._oku(self._dosya[1], self.bayt[i], self.bayt[i + 1] - self.bayt[i])
        except OSError:
            return None
        E = np.frombuffer(E, dtype=np.float32).reshape(-1, self.d)
        if not np.array_equal(kaldi, eski):
            sec = kaldi[eski]
            E, m = E[sec], b"".join(s + b"\n" for s, k in zip(m.split(b"\n"), sec) if k)
        seen.update(ozetler)
        return E, m, ozetler, kaldi


def _iz_yaz(idxd: Path, izler: list, d: int):
    """Yeni _all'in izini yazar. izler: eser sirasiyla (ad, dosya izi, satir ozetleri, kaldi, satir bayti)."""
    ust = {"surum": [CHUNK_SURUM, model_adi()], "d": int(d), "adlar": [x[0] for x in izler],
           "all": [_dosya_izi(idxd / ad) for ad in ("_all.npy", "_all.meta.jsonl")]}
    b = io.BytesIO()
    np.savez(b, ust=np.frombuffer(json.dumps(ust).encode(), dtype=np.uint8),
             izler=np.array([x[1] for x in izler], dtype=np.int64),
             adet=np.array([len(x[2]) for x in izler], dtype=np.int64),
             ozet=np.frombuffer(bytes.fromhex("".join(h for x in izler for h in x[2])), dtype=np.uint8),
             kaldi=np.concatenate([x[3] for x in izler]), boy=np.array([x[4] for x in izler], dtype=np.int64))
    atomik_yaz_bytes(idxd / IZ_ADI, b.getvalue())


# ------------------------------------------------------------------- indeks kurma

def _eval_raporu(model, qy: Path, idxd: Path, kitap_sayisi: int, t0: float, rapor_yolu: Path):
    """Altin sorulari butun indekse karsi kosar -> retrieval_full.md (mevcut bicim korunur)."""
    try:
        with open(qy, encoding="utf-8") as f:
            qs = yaml.safe_load(f) or []
        queries = [(q["id"], q["soru"]) for q in qs]
        _ids = {qid for qid, _ in queries}
        queries += [(qid, q) for qid, q in [("xtra1", "roll damping nedir ve hangi parametreler etkiler?"),
                                            ("xtra2", "PID kontroloru ucun aracta neden yeterli olur ya da olmaz?"),
                                            ("xtra3", "Kalman filtresi UAV navigasyonunda nerede kullanilir?")]
                    if qid not in _ids]
        Q = model.encode([q for _, q in queries], batch_size=8, normalize_embeddings=True,
                         show_progress_bar=False).astype(np.float32)
        E_all, all_meta = vd.KucukVektor(idxd / "_all.npy"), vd.JsonSatirlari(idxd / "_all.meta.jsonl", "book")
        ilkler = []
        for qv in Q:
            top = E_all.yakin(qv, 5)
            ilkler.append(list(zip(all_meta.oku(top), E_all.kesin(top, qv))))
        lines = ["# Tam Korpus Retrieval Testi (API'siz)", "",
                 f"Kitap: {kitap_sayisi} | Chunk: {E_all.shape[0]} | Boyut: {E_all.shape[1]} | Sure: {time.time()-t0:.0f} sn", ""]
        for (qid, q), ilk in zip(queries, ilkler):
            lines += [f"## [{qid}] {q}", ""]
            for rank, (m, skor) in enumerate(ilk, 1):
                snip = re.sub(r"\s+", " ", m["text"])[:260]
                lines.append(f"{rank}. **{m['book']}** s.{m['p0']}-{m['p1']} skor={skor:.3f} — {snip}...")
            lines.append("")
        rapor_yolu = Path(rapor_yolu)
        rapor_yolu.parent.mkdir(parents=True, exist_ok=True)
        rapor_yolu.write_text("\n".join(lines), encoding="utf-8")
        print("rapor:", rapor_yolu, flush=True)
        for (qid, q), ilk in zip(queries, ilkler):
            m, skor = ilk[0]
            print(f"  [{qid}] {m['book']} s.{m['p0']}-{m['p1']} {skor:.3f}", flush=True)
    except Exception as e:
        print(f"UYARI: eval raporu uretilemedi: {e}", flush=True)


def _indeksle(model, idxd: Path, clean: Path, root: Path | None = None, yenile=(),
              rapor: bool = True, rapor_yolu: Path | None = None) -> dict:
    """Vektor indeksini kurar; model disaridan verilir (testlerde sahte encode nesnesi).

    model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
    sozlesmesini saglamalidir. Donen ozet:
      {"kitap_sayisi", "gomulen": [...], "atlanan": [...], "bos_kitaplar": [...], "hatalar": [...],
       "all_satir": int, "all_boyut": [n, d] | None, "bos": bool (hic gecerli kitap yoksa True),
       "all_yazildi": bool, "all_korundu": bool}
    H12: en az bir kitapta hata varsa `_all.npy` / `_all.meta.jsonl` YAZILMAZ (eski `_all` korunur),
    `hatalar` dolu kalir; main bu durumda sifirdan farkli cikis kodu (1) dondurur.
    """
    idxd, clean = Path(idxd), Path(clean)
    idxd.mkdir(parents=True, exist_ok=True)
    yenile = set(yenile or ())
    t0 = time.time()
    ozet = {"kitap_sayisi": 0, "gomulen": [], "atlanan": [], "bos_kitaplar": [], "hatalar": [],
            "all_satir": 0, "all_boyut": None, "bos": False, "all_yazildi": False, "all_korundu": False, "kopyalanan": 0}
    books = sorted(d for d in clean.iterdir() if d.is_dir()) if clean.is_dir() else []
    with vd.CiftYazici(idxd / "_all.npy", idxd / "_all.meta.jsonl") as cift:      # yarida kalirsa eski _all durur
        izler = _eserleri_isle(model, idxd, books, yenile, t0, ozet, cift)
        if not len(cift):
            ozet["bos"] = True
        # H12: bir eser bile basarisizsa _all'a DOKUNMA; eski _all korunur, hatali eserler listelenir.
        if ozet["hatalar"]:
            hatali_adlar = [h["kitap"] for h in ozet["hatalar"]]
            print(f"HATA: eski _all korundu, hatali eserler: [{', '.join(hatali_adlar)}] "
                  f"({len(hatali_adlar)} eser basarisiz; _all yazilmadi)", flush=True)
            ozet["all_korundu"] = True
            return ozet
        if ozet["bos"]:
            print("HATA: _all icin gecerli kitap/chunk yok; _all yazilmadi", flush=True)
            return ozet
        cift.bitir()
    try:
        _iz_yaz(idxd, izler, cift.d)
    except Exception as e:          # iz yalniz hizlandirir: yoksa sonraki kosu her eseri dosyalarindan okur
        print(f"UYARI: {IZ_ADI} yazilamadi: {e}", flush=True)
    ozet.update(all_satir=cift.n, all_boyut=[cift.n, cift.d], all_yazildi=True)
    print(f"INDEX TAMAM: {(cift.n, cift.d)} | {time.time()-t0:.0f} sn", flush=True)

    # altin sorular butun indekse karsi (eval/questions.yaml yoksa atlanir)
    qy = Path(root) / "eval" / "questions.yaml" if rapor and root is not None else None
    if qy is not None and qy.is_file():
        rp = Path(rapor_yolu) if rapor_yolu else (Path(root) / "outputs" / "testler" / "retrieval_full.md")
        _eval_raporu(model, qy, idxd, len(books), t0, rp)
    return ozet


def _gom(model, texts):
    """Birim vektorler (float32). Yarim hassasiyette tasan (NaN/sonsuz) deger cikarsa tam hassasiyete gecilir."""
    ayar = dict(batch_size=64, normalize_embeddings=True, show_progress_bar=False)
    E = model.encode(texts, **ayar).astype(np.float32)
    if not np.isfinite(E).all():
        model.float()
        E = model.encode(texts, **ayar).astype(np.float32)
    return E


def _eserleri_isle(model, idxd, books, yenile, t0, ozet, cift) -> list:
    """Her eseri gomer ya da hazir vektorunu alir, dogrulananlari cift'e ekler; sonuclari ozet'e yazar.

    Degismemis eserler onceki _all'dan kopyalanir (OncekiAll). Yeni _all'in izini (bkz. _iz_yaz) dondurur.
    """
    def dosyalar(d):
        return (d / f"{d.name}.md", *(idxd / f"{d.name}{ek}" for ek in (".stamp.json", ".npy", ".meta.jsonl")))
    with OncekiAll(idxd) as onceki:
        hazir = onceki.degismeyen([d for d in books if d.name not in yenile])
        with contextlib.closing(vd.onden_oku([d for d in books if d.name not in hazir], dosyalar)) as okunan:
            izler = _eserleri_sirala(model, idxd, books, yenile, t0, ozet, cift, onceki, hazir, okunan)
    if ozet["kopyalanan"]:
        print(f"ATLA (hazir): degismeyen {ozet['kopyalanan']} eser onceki _all'dan kopyalandi", flush=True)
    return izler


def _eserleri_sirala(model, idxd, books, yenile, t0, ozet, cift, onceki, hazir, okunan) -> list:
    seen = set()  # tam metin sha1 kumesi (eski 500-kar onek dedupe'u yerine)
    izler = []
    for bi, d in enumerate(books, 1):
        slug, bayt = d.name, cift.bayt
        if slug in hazir:
            blok = onceki.al(slug, seen)
            if blok:
                E, satir_bayt, ozetler, kaldi = blok
                if len(E):
                    cift.append(E)
                    cift.hazir_satir(satir_bayt, len(E))
                izler.append((slug, onceki.izler[onceki.yer[slug]], ozetler, kaldi, cift.bayt - bayt))
                ozet["kitap_sayisi"] += 1
                ozet["kopyalanan"] += 1
                ozet["atlanan"].append(slug)
                continue
        else:
            next(okunan)
        md = d / f"{slug}.md"
        if not md.exists():
            continue
        ozet["kitap_sayisi"] += 1
        iz = _eser_izi(md, idxd)        # okumadan once: okurken degisen dosya sonraki kosuda yakalanir
        md_izi = _dosya_izi(md)
        npy, met = idxd / f"{slug}.npy", idxd / f"{slug}.meta.jsonl"
        karar = "yeniden_gom" if slug in yenile else tazelik_karari(md, npy, met)
        atlandi = (karar == "atla")
        stamp_gerek = False
        if atlandi:
            try:
                E = np.load(npy)
            except Exception as e:
                msg = f"npy okunamadi: {e} -> kitap _all'a alinmadi"
                print(f"[{bi}/{len(books)}] HATA: {slug}: {msg}", flush=True)
                ozet["hatalar"].append({"kitap": slug, "neden": msg})
                continue
            stamp_gerek = stamp_oku(idxd, slug) is None
            print(f"[{bi}/{len(books)}] ATLA (hazir): {slug} ({E.shape[0]})", flush=True)
        else:
            chunks = chunk_book(md)
            if not chunks:
                print(f"[{bi}/{len(books)}] BOS: {slug}", flush=True)
                ozet["bos_kitaplar"].append(slug)
                continue
            ek = _meta_ek_bilgi(d)
            texts = [gome_metni(slug, t, ek, a, z) for _, a, z, t in chunks]
            try:
                E = _gom(model, texts)
            except Exception as e:
                msg = f"gomme hatasi: {e} -> kitap _all'a alinmadi"
                print(f"[{bi}/{len(books)}] HATA: {slug}: {msg}", flush=True)
                ozet["hatalar"].append({"kitap": slug, "neden": msg})
                continue
            satirlar_yeni = [meta_satiri(b, a, z, t, ek) for b, a, z, t in chunks]
            atomik_kaydet_npy(npy, E)
            atomik_yaz_metin(met, jsonl_metni(satirlar_yeni))
            try:
                stamp_yaz(idxd, slug, md, int(E.shape[0]))
                iz = md_izi + _eser_izi(md, idxd)[2:]
            except Exception as e:
                iz = IZ_YOK
                print(f"[{bi}/{len(books)}] UYARI: {slug}: stamp yazilamadi ({e})", flush=True)
            print(f"[{bi}/{len(books)}] {slug}: {E.shape[0]} chunk ({time.time()-t0:.0f} sn)", flush=True)

        # meta satirlarini diskten oku ve dogrula (hizalama kaymaz)
        try:
            met_lines = jsonl_satirlari(met.read_text(encoding="utf-8"))
        except Exception as e:
            msg = f"meta okunamadi: {e} -> kitap _all'a alinmadi"
            print(f"[{bi}/{len(books)}] HATA: {slug}: {msg}", flush=True)
            ozet["hatalar"].append({"kitap": slug, "neden": msg})
            continue
        if len(met_lines) != int(E.shape[0]):
            msg = f"satir uyumsuzlugu: meta {len(met_lines)} != npy {int(E.shape[0])} -> kitap _all'a alinmadi"
            print(f"[{bi}/{len(books)}] HATA: {slug}: {msg}", flush=True)
            ozet["hatalar"].append({"kitap": slug, "neden": msg})
            continue
        satirlar, hata = _meta_satirlari_coz(met_lines)
        if hata:
            msg = f"meta satiri bozuk ({hata}) -> kitap _all'a alinmadi"
            print(f"[{bi}/{len(books)}] HATA: {slug}: {msg}", flush=True)
            ozet["hatalar"].append({"kitap": slug, "neden": msg})
            continue
        if stamp_gerek:
            try:
                stamp_yaz(idxd, slug, md, int(E.shape[0]))
            except Exception as e:
                print(f"[{bi}/{len(books)}] UYARI: {slug}: stamp yazilamadi ({e})", flush=True)
        (ozet["atlanan"] if atlandi else ozet["gomulen"]).append(slug)
        izler.append((slug, iz, *_all_ekle(cift, cift, seen, satirlar, E), cift.bayt - bayt))
    return izler


class GecModel:
    """Embedding modeli ilk gömmede yüklenir: gömülecek eser yoksa yavaş diskte yalnız torch'u açmak dakikalar sürer."""

    def __init__(self):
        self._model = None

    def _al(self):
        if self._model is None:
            t0 = time.time()
            uygun, bellek_mesaji = kp.agir_is_denetimi("vektor indeksi")
            if not uygun:
                print(f"HATA: {bellek_mesaji}", file=sys.stderr, flush=True)
                raise SystemExit(3)
            from sentence_transformers import SentenceTransformer
            m = SentenceTransformer(str(MODELDIR or kp.embedding_model_dir()), device=kp.device())
            if kp.device() == "cuda":
                m.half()        # 3 kat hizli; 384 gercek parcada en yakin 10 sonucun %99,9'u ayni
            m.max_seq_length = MAX_SEQ
            self._model = m
            print(f"model yuklendi {time.time()-t0:.0f} sn (seq={MAX_SEQ}, cihaz={kp.device()})", flush=True)
        return self._model

    def encode(self, *a, **k):
        return self._al().encode(*a, **k)

    def float(self):
        return self._al().float()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="KOVAN tam korpus vektor indeksi (bge-m3, tam metin meta v2)")
    ap.add_argument("--yenile", action="append", default=[], metavar="SLUG",
                    help="belirtilen kitabi stamp'ten bagimsiz yeniden gom (tekrarlanabilir)")
    args = ap.parse_args(argv)
    IDXD.mkdir(parents=True, exist_ok=True)
    ozet = _indeksle(GecModel(), IDXD, CLEAN, ROOT, yenile=args.yenile, rapor=True, rapor_yolu=RAPOR)
    # H12: bos ya da en az bir eser hatali ise sifirdan farkli cikis kodu (1)
    if ozet.get("hatalar"):
        hatali = [h["kitap"] for h in ozet["hatalar"]]
        print(f"HATA: {len(hatali)} eser indekslenemedi: {', '.join(hatali)}", flush=True)
        return 1
    return 1 if ozet.get("bos") else 0


if __name__ == "__main__":
    sys.exit(main())

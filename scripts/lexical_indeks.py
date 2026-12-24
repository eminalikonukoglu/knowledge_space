#!/usr/bin/env python3
"""KOVAN — lexical (BM25) arama indeksi: SQLite FTS5 (yalnız stdlib sqlite3; ek paket yok).

`space_explore.py search` her çağrıda 56k satırlık `_all.meta.jsonl`'ı (tam metin ~57 MB) baştan
JSON parse edip tokenize ediyordu (~12 sn). Bu modül aynı tokenizer (`space_explore.tokens`)
ile `index/lexical.sqlite` dosyasını kurar:

  chunks(id INTEGER PRIMARY KEY, book, p0, p1, text, kind, loc, dl)   -- id = meta satır sırası
  chunks_fts USING fts5(tokens, content='', tokenize='unicode61')     -- contentless (yer tasarrufu)
  meta(anahtar TEXT PRIMARY KEY, deger TEXT)                          -- surum, chunk, toplam_dl,
                                                                          kaynak_imza, olusturma

`space_pack.py` her paketlemede meta dosyalarının **içerik** imzası (`kaynak_imza`: ad + boyut +
sha256 ilk 16 hex; mtime_ns imzaya girmez) değiştiyse tazeler. Böylece kopyalama/taşıma meta
dosyalarının mtime'ını değiştirse bile imza aynı kalır → db "eski" sayılmaz, hızlı FTS5 yolu
çalışmaya devam eder. Eski sürüm (SURUM "1") mtime tabanlı imza yazmış db'ler içerik imzasıyla
eşleşmez → ilk çağrıda tazelenir (`lexical_indeks.py <space> --zorla`).
`space_explore.py search` db güncelken FTS5 hızlı yolundan, değilse eski yavaş BM25 yolundan
(fallback; çıktıda görünür `not:` satırı) çalışır. Atomik yazım: `lexical.sqlite.tmp_<pid>` +
`os.replace`; WAL kullanılmaz.

Kullanım:
  python lexical_indeks.py <space> [--zorla] [--sessiz]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime
from functools import lru_cache
from pathlib import Path

DB_ADI = "lexical.sqlite"
SURUM = "2"
_HASH_PARCA = 1024 * 1024  # içerik hash'i 1 MB'lık parçalarla okunur
# Süreç-içi özet önbelleği: {(str(p), st_size, st_mtime_ns): sha256_ilk16}.
# mtime_ns yalnız ÖNBELLEK ANAHTARIDIR, imzaya/imza metnine girmez; dosya değişince
# (boyut ya da mtime değişir) anahtar değişir → yeniden hash edilir.
_OZET_ONBELLEK = {}

# space_explore tokenizer'ı (camelCase/snake_case + fold) tek kaynak; scripts dizini sys.path'te olsun.
try:
    _bu_dizin = str(Path(__file__).resolve().parent)
    if _bu_dizin not in sys.path:
        sys.path.insert(0, _bu_dizin)
    import space_explore as _se
except Exception:  # pragma: no cover - izole kopya
    _se = None


# --------------------------------------------------------------------------- #
# Yardımcılar
# --------------------------------------------------------------------------- #
def db_yolu(space) -> Path:
    """space'in lexical indeks dosyası: <space>/index/lexical.sqlite."""
    return Path(space) / "index" / DB_ADI


def _meta_dosyalari(space) -> list:
    """space_explore.meta_files(space) sırası: _all.meta.jsonl varsa yalnız o; yoksa *.meta.jsonl."""
    if _se is not None and hasattr(_se, "meta_files"):
        return list(_se.meta_files(Path(space)))
    vec = Path(space) / "index" / "vector"
    allm = vec / "_all.meta.jsonl"
    if allm.exists():
        return [allm]
    return sorted(vec.glob("*.meta.jsonl")) if vec.exists() else []


def _tokens(text) -> list:
    """space_explore.tokens (camelCase/snake_case + fold); modül yoksa sade fold+regex yedeği."""
    if _se is not None and hasattr(_se, "tokens"):
        return _se.tokens(text or "")
    return re.findall(r"[^\W_]+", (text or "").casefold())


def _icerik_ozeti(p: Path, st) -> str:
    """Dosya içeriğinin sha256 özeti (ilk 16 hex); süreç-içi önbellekli.

    Önbellek anahtarı (str(p), st_size, st_mtime_ns): dosya içeriği değişince boyut ya da mtime
    değişir → yeniden hash edilir. mtime yalnız anahtardadır; imza metnine yazılmaz.
    """
    anahtar = (str(p), st.st_size, st.st_mtime_ns)
    ozet = _OZET_ONBELLEK.get(anahtar)
    if ozet is not None:
        return ozet
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            parca = f.read(_HASH_PARCA)
            if not parca:
                break
            h.update(parca)
    ozet = h.hexdigest()[:16]
    if len(_OZET_ONBELLEK) > 64:
        # aynı dosyanın eski (boyut, mtime) anahtarlarını at; önbellek sınırsız büyümesin
        for k in [k for k in _OZET_ONBELLEK if k[0] == str(p)]:
            _OZET_ONBELLEK.pop(k, None)
        if len(_OZET_ONBELLEK) > 256:
            _OZET_ONBELLEK.clear()
    _OZET_ONBELLEK[anahtar] = ozet
    return ozet


def kaynak_imza(space) -> str:
    """Meta dosyalarının içerik imzası (db tazelik imzası): 'icerik:' + '|'.join(ad:boyut:sha256_ilk16).

    İçerikten türetilir; mtime_ns imzaya GİRMEZ: kopyalama/taşıma mtime'ı değiştirse bile aynı
    içerik aynı imzayı verir. Hash hesabı süreç-içi önbellekte (yol, boyut, mtime_ns) anahtarıyla
    tutulur; ikinci ve sonraki çağrılar yalnız stat + önbellek bakışıdır.
    """
    parcalar = []
    for p in _meta_dosyalari(space):
        try:
            st = p.stat()
            ozet = _icerik_ozeti(p, st)
        except OSError:
            continue
        parcalar.append(f"{p.name}:{st.st_size}:{ozet}")
    return "icerik:" + "|".join(parcalar)


@lru_cache(maxsize=1)
def fts5_destekli() -> bool:
    """Bu Python'un sqlite3'ü FTS5 sanal tablosunu destekliyor mu?"""
    try:
        con = sqlite3.connect(":memory:")
        try:
            con.execute("CREATE VIRTUAL TABLE _kovan_fts5_deneme USING fts5(x)")
            return True
        finally:
            con.close()
    except Exception:
        return False


def _replace(src: Path, dst: Path) -> None:
    last = None
    for i in range(5):
        try:
            os.replace(src, dst)
            return
        except PermissionError as e:  # Windows'ta kisa sureli kilit
            last = e
            time.sleep(0.1 * (i + 1))
    if last is not None:
        raise last


def _db_meta(db: Path) -> dict:
    con = sqlite3.connect(str(db))
    try:
        return {k: v for k, v in con.execute("SELECT anahtar, deger FROM meta").fetchall()}
    finally:
        con.close()


def gerekli_mi(space) -> bool:
    """Kurulum/tazeleme gerekli mi? db yoksa True; imza eskiyse True; FTS5 yoksa False."""
    if not fts5_destekli():
        return False
    db = db_yolu(space)
    if not db.is_file():
        return True
    try:
        meta = _db_meta(db)
    except Exception:
        return True
    return meta.get("kaynak_imza") != kaynak_imza(space)


def db_hazir_mi(space) -> bool:
    """FTS5 var, db var ve kaynak imza güncel mi? (space_explore hızlı yol kapısı)"""
    if not fts5_destekli():
        return False
    db = db_yolu(space)
    return db.is_file() and not gerekli_mi(space)


# --------------------------------------------------------------------------- #
# Kurulum
# --------------------------------------------------------------------------- #
def kur(space, sessiz: bool = False, zorla: bool = False) -> dict:
    """Meta dosyalarından FTS5 indeksini kur/tazele (atomik: tmp + os.replace).

    Dönen: {"chunk": N, "boyut_mb": x, "sure_sn": s, "db": str} (+ "guncel": True / "atlandi": True).
    Meta dosyası yoksa db yazmaz, {"chunk":0, ..., "atlandi": True} döner. FTS5 yoksa RuntimeError.
    """
    t0 = time.time()
    space = Path(space)
    if not fts5_destekli():
        raise RuntimeError("sqlite FTS5 yok")
    db = db_yolu(space)
    mfs = _meta_dosyalari(space)
    if not mfs:
        return {"chunk": 0, "boyut_mb": 0.0, "sure_sn": round(time.time() - t0, 2),
                "db": str(db), "atlandi": True}
    if not zorla and db.is_file() and not gerekli_mi(space):
        try:
            n = int(_db_meta(db).get("chunk") or 0)
        except Exception:
            n = 0
        return {"chunk": n, "boyut_mb": round(db.stat().st_size / 1048576, 1), "sure_sn": 0.0,
                "db": str(db), "guncel": True}

    imza = kaynak_imza(space)
    db.parent.mkdir(parents=True, exist_ok=True)
    tmp = db.with_name(f"{DB_ADI}.tmp_{os.getpid()}")
    if tmp.exists():
        try:
            tmp.unlink()
        except OSError:
            pass
    n_chunk = 0
    toplam_dl = 0
    try:
        con = sqlite3.connect(str(tmp), isolation_level=None)  # açık BEGIN/COMMIT yönetimi
        try:
            con.execute("PRAGMA journal_mode=DELETE")   # tek dosya kalsın (WAL yok)
            con.execute("PRAGMA synchronous=OFF")
            con.execute("PRAGMA temp_store=MEMORY")
            con.execute("CREATE TABLE chunks(id INTEGER PRIMARY KEY, book TEXT, p0 INTEGER, p1 INTEGER, "
                        "text TEXT, kind TEXT, loc TEXT, dl INTEGER)")
            con.execute("CREATE INDEX idx_chunks_kind ON chunks(kind, dl)")
            con.execute("CREATE VIRTUAL TABLE chunks_fts USING fts5(tokens, content='', tokenize='unicode61')")
            con.execute("CREATE TABLE meta(anahtar TEXT PRIMARY KEY, deger TEXT)")
            con.execute("BEGIN")
            buf_c, buf_f = [], []

            def bosalt() -> None:
                if buf_c:
                    con.executemany("INSERT INTO chunks VALUES (?,?,?,?,?,?,?,?)", buf_c)
                    buf_c.clear()
                if buf_f:
                    con.executemany("INSERT INTO chunks_fts(rowid, tokens) VALUES (?,?)", buf_f)
                    buf_f.clear()

            id_sayac = 0
            for mf in mfs:
                with open(mf, encoding="utf-8", errors="replace") as f:
                    for line in f:
                        idx = id_sayac          # fiziksel satır sırası (fallback idx ile aynı; _all tek dosya)
                        id_sayac += 1
                        if not line.strip():
                            continue
                        try:
                            r = json.loads(line)
                        except Exception:
                            continue
                        if not isinstance(r, dict):
                            continue
                        book = str(r.get("book") or "").strip()
                        v0, v1 = r.get("p0"), r.get("p1")
                        p0 = v0 if isinstance(v0, int) and not isinstance(v0, bool) else 0
                        p1 = v1 if isinstance(v1, int) and not isinstance(v1, bool) else 0
                        text = r.get("text")
                        text = text if isinstance(text, str) else ("" if text is None else str(text))
                        kr = r.get("kind")
                        kind = kr.strip().lower() if isinstance(kr, str) and kr.strip() else "book"
                        loc = r.get("loc")
                        loc = loc if isinstance(loc, str) else ""
                        toks = _tokens(text)
                        dl = len(toks)
                        buf_c.append((idx, book, p0, p1, text, kind, loc, dl))
                        buf_f.append((idx, " ".join(toks)))
                        n_chunk += 1
                        toplam_dl += dl
                        if len(buf_c) >= 2000:
                            bosalt()
            bosalt()
            meta = {
                "surum": SURUM,
                "chunk": str(n_chunk),
                "toplam_dl": str(toplam_dl),
                "kaynak_imza": imza,
                "olusturma": datetime.now().isoformat(timespec="seconds"),
            }
            con.executemany("INSERT INTO meta(anahtar, deger) VALUES (?,?)", list(meta.items()))
            con.execute("COMMIT")
        finally:
            con.close()
        _replace(tmp, db)
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    sure = round(time.time() - t0, 2)
    boyut_mb = round(db.stat().st_size / 1048576, 1)
    if not sessiz:
        print(f"lexical: {n_chunk:,} chunk · {boyut_mb:.1f} MB · {sure:.2f} sn -> {db}".replace(",", "."),
              flush=True)
    return {"chunk": n_chunk, "boyut_mb": boyut_mb, "sure_sn": sure, "db": str(db)}


# --------------------------------------------------------------------------- #
# Arama
# --------------------------------------------------------------------------- #
def _kind_kume(kind):
    """--kind süzgeci: 'code' → {py, repo}; aksi halde {K}; None → tümü."""
    if not kind:
        return None
    kf = str(kind).strip().lower()
    if kf == "code":
        return {"py", "repo"}
    return {kf}


def _q(terim: str) -> str:
    """FTS5 terimini çift tırnakla kaçır (terimler tokens() çıktısı; yine de güvenli)."""
    return '"' + str(terim).replace('"', '""') + '"'


def ara(space, terimler, k: int = 5, kind=None) -> dict:
    """FTS5 ile lexical arama.

    Dönen: {"N": kind süzgeçli chunk sayısı, "avgdl": ortalama token uzunluğu,
            "df": {terim: eşleşen chunk sayısı (kind süzgeçli)},
            "eslesen": en az bir terimi geçen chunk sayısı (kind süzgeçli),
            "top": [(skor, id, {book,p0,p1,text,kind,loc}), ...] (en iyi k)}
    skor = -bm25(chunks_fts) (pozitif; büyük = daha iyi).
    """
    space = Path(space)
    db = db_yolu(space)
    if not db.is_file():
        raise FileNotFoundError(f"lexical db yok: {db}")
    terimler = [str(t) for t in (terimler or []) if str(t).strip()]
    kk = max(1, int(k))
    kume = _kind_kume(kind)
    con = sqlite3.connect(str(db))
    try:
        meta = {kk_: vv for kk_, vv in con.execute("SELECT anahtar, deger FROM meta").fetchall()}
        if "chunk" not in meta or "toplam_dl" not in meta:
            raise RuntimeError("lexical db meta eksik")
        if kume is None:
            N = int(meta.get("chunk") or 0)
            total_dl = int(float(meta.get("toplam_dl") or 0))
        else:
            marks = ",".join("?" for _ in kume)
            row = con.execute(f"SELECT count(*), COALESCE(SUM(dl),0) FROM chunks WHERE kind IN ({marks})",
                              tuple(sorted(kume))).fetchone()
            N, total_dl = int(row[0] or 0), int(row[1] or 0)
        avgdl = (total_dl / N) if N else 0.0

        df = {}
        for t in terimler:
            q = _q(t)
            if kume is None:
                c = con.execute("SELECT count(*) FROM chunks_fts WHERE chunks_fts MATCH ?", (q,)).fetchone()[0]
            else:
                rows = con.execute(
                    "SELECT c.kind, count(*) FROM chunks_fts JOIN chunks c ON c.id = chunks_fts.rowid "
                    "WHERE chunks_fts MATCH ? GROUP BY c.kind", (q,)).fetchall()
                c = sum(n for kd_, n in rows if kd_ in kume)
            df[t] = int(c)
        if not terimler or N == 0:
            return {"N": N, "avgdl": avgdl, "df": df, "eslesen": 0, "top": []}

        q_all = " OR ".join(_q(t) for t in terimler)
        if kume is None:
            rows = con.execute(
                "SELECT chunks_fts.rowid, bm25(chunks_fts) AS p FROM chunks_fts "
                "WHERE chunks_fts MATCH ? ORDER BY p, chunks_fts.rowid", (q_all,)).fetchall()
            secili = [(rowid, p) for rowid, p in rows]
        else:
            rows = con.execute(
                "SELECT chunks_fts.rowid, bm25(chunks_fts) AS p, c.kind FROM chunks_fts "
                "JOIN chunks c ON c.id = chunks_fts.rowid WHERE chunks_fts MATCH ? "
                "ORDER BY p, chunks_fts.rowid", (q_all,)).fetchall()
            secili = [(rowid, p) for rowid, p, kd_ in rows if kd_ in kume]
        eslesen = len(secili)
        ilk = secili[:kk]
        top = []
        if ilk:
            ids = [rowid for rowid, _p in ilk]
            marks = ",".join("?" for _ in ids)
            rmap = {}
            for row in con.execute(
                    f"SELECT id, book, p0, p1, text, kind, loc FROM chunks WHERE id IN ({marks})", ids):
                rmap[row[0]] = {"book": row[1], "p0": row[2], "p1": row[3], "text": row[4],
                                "kind": row[5], "loc": row[6]}
            for rowid, p in ilk:
                r = rmap.get(rowid)
                if r is None:
                    continue
                top.append((-float(p), rowid, r))
        return {"N": N, "avgdl": avgdl, "df": df, "eslesen": eslesen, "top": top}
    finally:
        con.close()


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(prog="lexical_indeks.py",
                                 description="KOVAN lexical FTS5 indeksi (index/lexical.sqlite; stdlib sqlite3)")
    ap.add_argument("space", help="space kök klasörü (index/vector ve index/ bu klasörde)")
    ap.add_argument("--zorla", action="store_true", help="güncel olsa da yeniden kur")
    ap.add_argument("--sessiz", action="store_true", help="özet basma")
    args = ap.parse_args(argv)
    space = Path(args.space).expanduser().resolve()
    if not space.is_dir():
        sys.stderr.write(f"hata: space klasörü bulunamadı: {space}\n")
        return 2
    try:
        r = kur(space, sessiz=args.sessiz, zorla=args.zorla)
    except Exception as e:
        sys.stderr.write(f"hata: lexical indeks kurulamadı: {type(e).__name__}: {e}\n")
        return 1
    if not args.sessiz:
        if r.get("atlandi"):
            print("lexical: kaynak meta dosyası yok, atlandı", flush=True)
        elif r.get("guncel"):
            print(f"lexical: güncel ({r.get('chunk', 0):,} chunk · {r.get('boyut_mb', 0.0):.1f} MB)".replace(",", "."),
                  flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

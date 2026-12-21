#!/usr/bin/env python3
"""KOVAN — ölçek benchmark'ı (GPU/model YOK; numpy + isteğe bağlı LanceDB).

Bir space'in vektör katmanını (index/vector/_all.npy) ve kart vektörlerini
(index/fact_cards/cards.npy) üç arama yoluyla ölçer:

  (a) tam yükleme (np.load) + brute-force `E @ qv` top-24
  (b) mmap (np.load(mmap_mode="r")) + chunk'lı dot (düşük RAM)
  (c) cards.npy brute-force (dtype dosyadan okunur: float32 / float16)
  (d) LanceDB (geçici dizin; space'e YAZILMAZ): tablo kurulumu, düz (flat) arama,
      IVF_PQ indeksi (ANN), aynı 5 sorgu için süre + brute-force top-24 ile Recall@24
  (e) 1.000 doküman ≈ 500.000 satır projeksiyonu (ölçülenlerden lineer ekstrapolasyon)
      ve eşik/öneri

Kullanım:
  python scripts/olcek_bench.py <space> [--out rapor.md] [--json-out sonuc.json]
                                 [--lance-dir DIZIN] [--chunk-rows 4096]
                                 [--queries 5] [--topk 24] [--skip-ann] [--skip-lance]

Notlar:
  - Space salt-okunur kullanılır; LanceDB tablosu varsayılan olarak
    <sistem geçici dizini>/ivmex/olcek_lance altında kurulur ve her koşuda yeniden yaratılır.
  - Sorgular model çağrısı olmadan, _all.npy satırlarından sabit tohumla (seed=42)
    seçilen 5 gerçek chunk vektörüdür (bge-m3 uzayı); aynı 5 sorgu tüm yollarda kullanılır.
  - Süreler duvar saati (perf_counter) ölçümüdür; ilk çağrı ısınma turu (ölçülmez) yapılır.
"""
import argparse
import gc
import json
import math
import os
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import kovan_paths as kp
except Exception:  # pragma: no cover - kovan_paths her zaman yaninda olmali
    kp = None

PROJ_ROWS = 500_000          # 1.000 doküman ≈ 500k chunk projeksiyonu
QUERY_SEED = 42

try:
    import psutil
    _PROC = psutil.Process()
except Exception:  # psutil yoksa RSS raporlanmaz
    _PROC = None


def rss_mb():
    if _PROC is None:
        return None
    try:
        return _PROC.memory_info().rss / 1048576.0
    except Exception:
        return None


def priv_mb():
    """Özel (private) commit MB — Windows'ta mmap dosya sayfaları hariç tutulur."""
    if _PROC is None:
        return None
    try:
        mi = _PROC.memory_info()
        v = getattr(mi, "private", None)
        return v / 1048576.0 if v is not None else None
    except Exception:
        return None


def mb(n):
    return n / 1048576.0


def topk_ids(scores, k):
    """Skora gore azalan ilk k id (kucuk skor dizisi icin karsilastirmali)."""
    n = scores.shape[0]
    k = min(k, n)
    if k <= 0:
        return np.empty(0, dtype=np.int64)
    part = np.argpartition(-scores, k - 1)[:k]
    order = np.argsort(-scores[part], kind="stable")
    return part[order].astype(np.int64)


def recall_at_k(pred_ids, true_ids):
    a, b = set(int(x) for x in pred_ids), set(int(x) for x in true_ids)
    return len(a & b) / float(len(b)) if b else 0.0


def time_queries(fn, queries, repeat=1):
    """fn(q) -> sonuc; her sorgu icin sure (ms) listesi."""
    out = []
    for q in queries:
        t0 = time.perf_counter()
        fn(q)
        out.append((time.perf_counter() - t0) * 1000.0)
    return out


def fmt(x, nd=1):
    if x is None:
        return "-"
    if isinstance(x, float):
        return f"{x:,.{nd}f}".replace(",", ".")
    return str(x)


def fmt_int(n):
    return f"{int(round(n)):,}".replace(",", ".")


def human_bytes(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024.0 or unit == "TB":
            return f"{n:,.1f} {unit}".replace(",", ".")
        n /= 1024.0
    return f"{n:,.1f} TB"


def load_meta(meta_path, n_rows):
    books, p0s, p1s = [], [], []
    with open(meta_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            if len(books) >= n_rows:
                break
            books.append(str(r.get("book") or ""))
            p0s.append(int(r.get("p0") or 0))
            p1s.append(int(r.get("p1") or 0))
    return books, p0s, p1s


def dir_size(path):
    total = 0
    p = Path(path)
    if not p.exists():
        return 0
    for f in p.rglob("*"):
        try:
            if f.is_file():
                total += f.stat().st_size
        except OSError:
            pass
    return total


# --------------------------------------------------------------------------- #
# (a) tam yükleme + brute-force
# --------------------------------------------------------------------------- #
def bench_full_load(all_path, queries, topk):
    gc.collect()
    rss0 = rss_mb()
    t0 = time.perf_counter()
    E = np.load(all_path)
    load_s = time.perf_counter() - t0
    rss1 = rss_mb()
    n, d = E.shape
    norms = np.linalg.norm(E, axis=1)
    unit_norm = bool(np.allclose(norms, 1.0, atol=1e-3))
    notes = {"sekil": [int(n), int(d)], "dtype": str(E.dtype), "nbytes": int(E.nbytes),
             "yukleme_sn": load_s, "rss_once_mb": rss0, "rss_sonra_mb": rss1,
             "norm_min": float(norms.min()), "norm_max": float(norms.max()), "birim_norm": unit_norm}

    # isinma (olculmez)
    _ = topk_ids(E @ queries[0], topk)
    rss_peak = rss_mb()
    times, top_lists = [], []
    for q in queries:
        t0 = time.perf_counter()
        s = E @ q
        ids = topk_ids(s, topk)
        times.append((time.perf_counter() - t0) * 1000.0)
        top_lists.append(ids)
        r = rss_mb()
        if r is not None and (rss_peak is None or r > rss_peak):
            rss_peak = r
    notes.update({"sure_ms": times, "ort_ms": statistics.mean(times), "medyan_ms": statistics.median(times),
                  "rss_tepe_mb": rss_peak, "top": [t.tolist() for t in top_lists]})
    del E
    gc.collect()
    return notes


# --------------------------------------------------------------------------- #
# (b) mmap + chunk'li dot
# --------------------------------------------------------------------------- #
def bench_mmap_chunked(all_path, queries, topk, chunk_rows):
    gc.collect()
    rss0, priv0 = rss_mb(), priv_mb()
    t0 = time.perf_counter()
    mm = np.load(all_path, mmap_mode="r")
    map_s = time.perf_counter() - t0
    rss1, priv1 = rss_mb(), priv_mb()
    n, d = mm.shape
    chunk_bytes = chunk_rows * d * np.dtype(mm.dtype).itemsize
    out = np.empty(n, dtype=np.float32)

    def one(q):
        for a in range(0, n, chunk_rows):
            b = min(n, a + chunk_rows)
            out[a:b] = mm[a:b] @ q
        return topk_ids(out, topk)

    _ = one(queries[0])  # isinma (olculmez)
    rss_peak, priv_peak = rss_mb(), priv_mb()
    times, top_lists = [], []
    for q in queries:
        t0 = time.perf_counter()
        ids = one(q)
        times.append((time.perf_counter() - t0) * 1000.0)
        top_lists.append(ids)
        r, p = rss_mb(), priv_mb()
        if r is not None and (rss_peak is None or r > rss_peak):
            rss_peak = r
        if p is not None and (priv_peak is None or p > priv_peak):
            priv_peak = p
    notes = {"sekil": [int(n), int(d)], "dtype": str(mm.dtype), "chunk_rows": int(chunk_rows),
             "chunk_mb": mb(chunk_bytes), "mmap_sn": map_s, "rss_once_mb": rss0, "rss_mmap_mb": rss1,
             "rss_tepe_mb": rss_peak, "priv_once_mb": priv0, "priv_mmap_mb": priv1,
             "priv_tepe_mb": priv_peak, "sure_ms": times, "ort_ms": statistics.mean(times),
             "medyan_ms": statistics.median(times), "top": [t.tolist() for t in top_lists]}
    del mm, out
    gc.collect()
    return notes


# --------------------------------------------------------------------------- #
# (c) cards.npy (dtype dosyadan)
# --------------------------------------------------------------------------- #
def bench_cards(cards_path, queries, topk):
    gc.collect()
    rss0 = rss_mb()
    t0 = time.perf_counter()
    C = np.load(cards_path)
    load_s = time.perf_counter() - t0
    rss1 = rss_mb()
    n, d = C.shape
    dtype = str(C.dtype)
    qdim = queries[0].shape[0]
    if qdim != d:
        qs = [np.asarray(C[i], dtype=C.dtype) for i in range(len(queries))]
    else:
        qs = [q.astype(C.dtype) for q in queries]

    def one(q):
        s = C @ q
        return topk_ids(s.astype(np.float32), topk)

    _ = one(qs[0])  # isinma
    rss_peak = rss_mb()
    times, top_lists = [], []
    for q in qs:
        t0 = time.perf_counter()
        ids = one(q)
        times.append((time.perf_counter() - t0) * 1000.0)
        top_lists.append(ids)
        r = rss_mb()
        if r is not None and (rss_peak is None or r > rss_peak):
            rss_peak = r
    notes = {"sekil": [int(n), int(d)], "dtype": dtype, "nbytes": int(C.nbytes),
             "yukleme_sn": load_s, "rss_once_mb": rss0, "rss_sonra_mb": rss1,
             "rss_tepe_mb": rss_peak, "sure_ms": times, "ort_ms": statistics.mean(times),
             "medyan_ms": statistics.median(times), "top": [t.tolist() for t in top_lists],
             "sorgu_kaynagi": "ana sorgular" if qdim == d else "cards satirlari"}
    # native dtype vs float32 dokumu (tum sorgular): sure + top-k ortusmesi
    try:
        if np.dtype(dtype) != np.float32:
            t0 = time.perf_counter()
            Cf = C.astype(np.float32)
            t_cast = (time.perf_counter() - t0) * 1000.0
            tq, recs = [], []
            for q32, top_native in zip([q.astype(np.float32) for q in queries], top_lists):
                t0 = time.perf_counter()
                ids32 = topk_ids(Cf @ q32, topk)
                tq.append((time.perf_counter() - t0) * 1000.0)
                recs.append(recall_at_k(top_native, ids32))
            del Cf
            gc.collect()
            notes["float32_karsilastirma"] = {
                "dongu_ms": t_cast, "sorgu_ms_list": tq,
                "sorgu_ort_ms": statistics.mean(tq),
                "toplam_ilk_sorgu_ms": t_cast + tq[0],
                "recall_topk_native_vs_float32": statistics.mean(recs),
                "recall_list": recs,
            }
    except Exception as e:  # karsilastirma opsiyonel
        notes["float32_karsilastirma"] = {"hata": f"{type(e).__name__}: {e}"}
    del C
    gc.collect()
    return notes


# --------------------------------------------------------------------------- #
# (d) LanceDB
# --------------------------------------------------------------------------- #
def bench_lancedb(space, all_path, meta_path, queries, topk, brute_top, lance_dir, skip_ann=False):
    res = {"kuruldu": False, "dizin": str(lance_dir)}
    try:
        import pyarrow as pa
        import lancedb
    except Exception as e:
        res["hata"] = f"lancedb/pyarrow yok: {type(e).__name__}: {e}"
        return res
    res["lancedb_surum"] = getattr(lancedb, "__version__", "?")
    res["pyarrow_surum"] = getattr(pa, "__version__", "?")
    try:
        E = np.load(all_path)
        n, d = E.shape
        books, p0s, p1s = load_meta(meta_path, n)
        if len(books) != n:
            res["uyari"] = f"meta satir ({len(books)}) != vektor satir ({n}); eksik satirlar bos/"
            books += [""] * (n - len(books))
            p0s += [0] * (n - len(p0s))
            p1s += [0] * (n - len(p1s))
        # guvenlik: lance dizini space icinde olmasin
        try:
            lance_dir.resolve().relative_to(Path(space).resolve())
            res["hata"] = f"lance dizini space icinde: {lance_dir}"
            return res
        except ValueError:
            pass
        if lance_dir.exists():
            shutil.rmtree(lance_dir)
        lance_dir.mkdir(parents=True, exist_ok=True)

        t0 = time.perf_counter()
        vec = pa.FixedSizeListArray.from_arrays(pa.array(E.reshape(-1), type=pa.float32()), d)
        tbl_pa = pa.table({
            "idx": pa.array(np.arange(n, dtype=np.int32)),
            "vector": vec,
            "book": pa.array(books),
            "p0": pa.array(np.array(p0s, dtype=np.int32)),
            "p1": pa.array(np.array(p1s, dtype=np.int32)),
        })
        t_arrow = time.perf_counter() - t0

        db = lancedb.connect(str(lance_dir))
        t0 = time.perf_counter()
        tbl = db.create_table("chunks", data=tbl_pa)
        t_create = time.perf_counter() - t0
        res.update({"kuruldu": True, "satir": int(tbl.count_rows()), "boyut": [int(n), int(d)],
                    "arrow_sn": t_arrow, "tablo_kurulum_sn": t_create,
                    "disk_tablo_bytes": dir_size(lance_dir), "tbl": tbl, "lancedb": lancedb})

        def search_ids(qv, nprobes=None, refine=None):
            q = tbl.search(qv)
            try:
                q = q.distance_type("cosine")
            except Exception:
                pass
            if nprobes is not None:
                try:
                    q = q.nprobes(int(nprobes))
                except Exception:
                    pass
            if refine is not None:
                try:
                    q = q.refine_factor(int(refine))
                except Exception:
                    pass
            rows = q.limit(topk).to_list()
            return [int(r["idx"]) for r in rows]

        # flat (indeks yok): isinma + 5 sorgu
        _ = search_ids(queries[0])
        times, preds = [], []
        for qv in queries:
            t0 = time.perf_counter()
            ids = search_ids(qv)
            times.append((time.perf_counter() - t0) * 1000.0)
            preds.append(ids)
        recalls = [recall_at_k(p, b) for p, b in zip(preds, brute_top)]
        res.update({"flat_sure_ms": times, "flat_ort_ms": statistics.mean(times),
                    "flat_medyan_ms": statistics.median(times),
                    "flat_recall": statistics.mean(recalls),
                    "flat_recall_list": recalls,
                    "flat_top": preds})

        # ANN: IVF_PQ
        if not skip_ann:
            ann = {}
            try:
                num_partitions = max(1, int(round(math.sqrt(n))))
                num_sub_vectors = max(1, d // 16)
                t0 = time.perf_counter()
                tbl.create_index(metric="cosine", num_partitions=num_partitions,
                                 num_sub_vectors=num_sub_vectors, index_type="IVF_PQ")
                ann["kurulum_sn"] = time.perf_counter() - t0
                ann["num_partitions"] = num_partitions
                ann["num_sub_vectors"] = num_sub_vectors
                ann["index_type"] = "IVF_PQ"
                ann["disk_tablo_indeks_bytes"] = dir_size(lance_dir)
                ann["denemeler"] = []
                nprobe_list = sorted(set([1, 4, 16, min(64, num_partitions)]))
                configs = [(npb, None) for npb in nprobe_list]
                configs += [(min(16, num_partitions), 5), (min(64, num_partitions), 5),
                            (min(64, num_partitions), 20)]
                for npb, rf in configs:
                    _ = search_ids(queries[0], npb, rf)  # isinma
                    ts, ps = [], []
                    for qv in queries:
                        t0 = time.perf_counter()
                        ids = search_ids(qv, npb, rf)
                        ts.append((time.perf_counter() - t0) * 1000.0)
                        ps.append(ids)
                    rc = [recall_at_k(p, b) for p, b in zip(ps, brute_top)]
                    ann["denemeler"].append({
                        "nprobes": int(npb), "refine": rf, "sure_ms": ts, "ort_ms": statistics.mean(ts),
                        "medyan_ms": statistics.median(ts),
                        "recall": statistics.mean(rc), "recall_list": rc,
                    })
                    ann["son"] = ann["denemeler"][-1]
            except Exception as e:
                ann["hata"] = f"{type(e).__name__}: {e}"
            res["ann"] = ann
        res.pop("tbl", None)
        res.pop("lancedb", None)
        del E, tbl_pa, vec, tbl, db
        gc.collect()
    except Exception as e:
        res["hata"] = f"{type(e).__name__}: {e}"
    return res


# --------------------------------------------------------------------------- #
# rapor
# --------------------------------------------------------------------------- #
def build_report(space, args, data, qidx, res_a, res_b, res_c, res_d):
    n = res_a["sekil"][0]
    d = res_a["sekil"][1]
    k = args.topk
    scale = PROJ_ROWS / float(n)
    cards_n = res_c["sekil"][0]
    L = []
    A = L.append
    A("# KOVAN Ölçek Benchmark Raporu")
    A("")
    A(f"- Space: `{space}`")
    A(f"- Tarih: {time.strftime('%Y-%m-%d %H:%M:%S')} · numpy {np.__version__} · Python {sys.version.split()[0]} · CPU çekirdek: {os.cpu_count()}")
    if res_d.get("lancedb_surum"):
        A(f"- LanceDB {res_d.get('lancedb_surum')} · pyarrow {res_d.get('pyarrow_surum')}")
    A(f"- Sorgu: {len(qidx)} adet gerçek chunk vektörü (`_all.npy` satırları; seed={QUERY_SEED}, indeksler={qidx}); top-{k}; "
      "tüm yollarda aynı sorgular; ilk çağrı ısınma turu ölçülmedi.")
    A("")
    A("## 1. Veri katmanı (dosyadan okunan)")
    A("")
    A("| Katman | Şekil | dtype | Dosya boyutu | Dizi boyutu (RAM) | Not |")
    A("|---|---|---|---|---|---|")
    A(f"| `index/vector/_all.npy` | {n} × {d} | {res_a['dtype']} | {human_bytes(data['all_file_bytes'])} | {human_bytes(res_a['nbytes'])} | birim norm: {res_a['birim_norm']} (min {res_a['norm_min']:.4f}, max {res_a['norm_max']:.4f}) |")
    A(f"| `index/fact_cards/cards.npy` | {cards_n} × {res_c['sekil'][1]} | **{res_c['dtype']}** (dosyadan) | {human_bytes(data['cards_file_bytes'])} | {human_bytes(res_c['nbytes'])} | aynı dtype float32 olsaydı {human_bytes(cards_n * res_c['sekil'][1] * 4)} (2×) |")
    A(f"| `index/vector/_all.meta.jsonl` | {data['meta_lines']} satır | - | {human_bytes(data['meta_file_bytes'])} | - | book/p0/p1 (LanceDB kimlik kolonları) |")
    A("")
    A("## 2. (a) Tam yükleme + brute-force (`np.load` + `E @ qv` + top-k)")
    A("")
    A("| Ölçüm | Değer |")
    A("|---|---|")
    A(f"| Yükleme süresi (`np.load`) | {res_a['yukleme_sn']*1000:.1f} ms |")
    A(f"| Süreç RSS: yükleme öncesi → sonrası → tepe | {fmt(res_a['rss_once_mb'])} → {fmt(res_a['rss_sonra_mb'])} → {fmt(res_a['rss_tepe_mb'])} MB |")
    A(f"| Dizi boyutu (`nbytes`) | {human_bytes(res_a['nbytes'])} |")
    A(f"| Sorgu süresi (ms): {len(res_a['sure_ms'])} sorgu | `{', '.join(f'{x:.1f}' for x in res_a['sure_ms'])}` |")
    A(f"| **Ortalama / medyan** | **{res_a['ort_ms']:.1f} ms** / {res_a['medyan_ms']:.1f} ms |")
    A("")
    A("## 3. (b) mmap + chunk'lı dot (düşük RAM)")
    A("")
    A("| Ölçüm | Değer |")
    A("|---|---|")
    A(f"| Chunk | {res_b['chunk_rows']} satır ≈ {res_b['chunk_mb']:.1f} MB tampon |")
    A(f"| Yükleme (`mmap_mode=\"r\"`) | {res_b['mmap_sn']*1000:.1f} ms |")
    app_buf_mb = res_b["chunk_mb"] + (n * 4 / 1048576.0)
    A(f"| Süreç RSS (çalışma kümesi): önce → mmap sonrası → tepe | {fmt(res_b['rss_once_mb'])} → {fmt(res_b['rss_mmap_mb'])} → {fmt(res_b['rss_tepe_mb'])} MB (dokunulan mmap dosya sayfaları çalışma kümesine yansır; uygulama tamponu değil) |")
    A(f"| Uygulama tamponu (chunk {res_b['chunk_mb']:.1f} MB + skor vektörü {n * 4 / 1048576.0:.2f} MB) | {app_buf_mb:.1f} MB (tam kopya {human_bytes(res_a['nbytes'])} yerine) |")
    A(f"| Sorgu süresi (ms): {len(res_b['sure_ms'])} sorgu | `{', '.join(f'{x:.1f}' for x in res_b['sure_ms'])}` |")
    A(f"| **Ortalama / medyan** | **{res_b['ort_ms']:.1f} ms** / {res_b['medyan_ms']:.1f} ms |")
    A(f"| Top-{k} tam yükleme ile eşleşme | {data['mmap_match']}/{len(qidx)} sorgu |")
    A("")
    A("## 4. (c) `cards.npy` brute-force")
    A("")
    A("| Ölçüm | Değer |")
    A("|---|---|")
    A(f"| dtype (dosyadan) / şekil | **{res_c['dtype']}** / {res_c['sekil'][0]} × {res_c['sekil'][1]} |")
    A(f"| Dosya / dizi boyutu | {human_bytes(data['cards_file_bytes'])} / {human_bytes(res_c['nbytes'])} |")
    A(f"| Yükleme süresi | {res_c['yukleme_sn']*1000:.1f} ms |")
    A(f"| Süreç RSS: önce → sonra → tepe | {fmt(res_c['rss_once_mb'])} → {fmt(res_c['rss_sonra_mb'])} → {fmt(res_c['rss_tepe_mb'])} MB |")
    A(f"| Sorgu süresi (ms): {len(res_c['sure_ms'])} sorgu | `{', '.join(f'{x:.1f}' for x in res_c['sure_ms'])}` |")
    A(f"| **Ortalama / medyan** | **{res_c['ort_ms']:.1f} ms** / {res_c['medyan_ms']:.1f} ms |")
    fc = res_c.get("float32_karsilastirma") or {}
    if "recall_topk_native_vs_float32" in fc:
        A(f"| `{res_c['dtype']}` native vs float32 döküm | tüm {len(qidx)} sorguda top-{k} örtüşmesi **%{fc['recall_topk_native_vs_float32']*100:.0f}** · float32 döküm (bir kez) {fc['dongu_ms']:.0f} ms + sorgu **{fc['sorgu_ort_ms']:.1f} ms**/sorgu (ilk sorgu toplam {fc['toplam_ilk_sorgu_ms']:.0f} ms) |")
    elif fc.get("hata"):
        A(f"| float32 karşılaştırma | atlandı: {fc['hata']} |")
    if fc.get("sorgu_ort_ms") is not None and res_c["ort_ms"] > 0:
        A(f"| Not | `{res_c['dtype']}` matmul CPU'da BLAS float32 yolunu kullanmaz: native {res_c['ort_ms']:.1f} ms/sorgu, float32 dökümle {fc['sorgu_ort_ms']:.1f} ms/sorgu ({res_c['ort_ms'] / max(fc['sorgu_ort_ms'], 1e-9):.0f}× hızlı) |")
    A("")
    A("## 5. (d) LanceDB (geçici dizin; space'e yazılmadı)")
    A("")
    if not res_d.get("kuruldu"):
        A(f"**LanceDB kurulamadı/atlandı:** {res_d.get('hata', 'neden yok')} — (a)-(c) ölçümleri geçerli.")
    else:
        A(f"- Dizin: `{res_d['dizin']}`")
        A(f"- Tablo: `chunks` ({res_d['satir']} satır; idx, vector, book, p0, p1) · kurulum: Arrow hazırlık {res_d['arrow_sn']:.2f} s + `create_table` {res_d['tablo_kurulum_sn']:.2f} s · disk {human_bytes(res_d['disk_tablo_bytes'])}")
        A("")
        A("| Yol | Sorgu süresi ort / medyan | Recall@24 (ort) | Not |")
        A("|---|---|---|---|")
        A(f"| LanceDB düz (indeks yok, cosine) | **{res_d['flat_ort_ms']:.1f} ms** / {res_d['flat_medyan_ms']:.1f} ms | **{res_d['flat_recall']*100:.0f}%** | {len(res_d['flat_sure_ms'])} sorgu: `{', '.join(f'{x:.1f}' for x in res_d['flat_sure_ms'])}` ms |")
        ann = res_d.get("ann") or {}
        if ann.get("hata"):
            A(f"| LanceDB IVF_PQ (ANN) | - | - | indeks kurulamadı: {ann['hata']} |")
        else:
            A(f"| LanceDB IVF_PQ (ANN) indeks kurulumu | {ann['kurulum_sn']:.2f} s | - | num_partitions={ann['num_partitions']}, num_sub_vectors={ann['num_sub_vectors']}, metric=cosine; disk (tablo+indeks) {human_bytes(ann['disk_tablo_indeks_bytes'])} |")
            for t in ann.get("denemeler", []):
                lbl = f"nprobes={t['nprobes']}" + (f", refine={t['refine']}" if t.get("refine") else "")
                A(f"| LanceDB IVF_PQ · {lbl} | **{t['ort_ms']:.1f} ms** / {t['medyan_ms']:.1f} ms | **{t['recall']*100:.0f}%** | sorgular: `{', '.join(f'{x:.1f}' for x in t['sure_ms'])}` ms |")
            if "hata" in ann:
                A(f"| IVF_PQ notu | {ann['hata']} | | |")
    A("")
    A("## 6. (e) 1.000 doküman ≈ 500.000 satır projeksiyonu (lineer ekstrapolasyon)")
    A("")
    A(f"Ölçek katsayısı: {fmt_int(PROJ_ROWS)} / {fmt_int(n)} = **{scale:.2f}×**. Kartların chunk'larla doğru orantılı büyüdüğü varsayıldı (kart sayısı {fmt_int(cards_n)} → ~{fmt_int(cards_n * scale)}).")
    A("")
    A("| Metrik | Bugün (ölçülen) | 500.000 satır projeksiyonu | Kat |")
    A("|---|---|---|---|")
    A(f"| `_all.npy` dosya boyutu | {human_bytes(data['all_file_bytes'])} | **{human_bytes(data['all_file_bytes'] * scale)}** | {scale:.1f}× |")
    A(f"| Tam yükleme RAM (`_all.npy`) | {human_bytes(res_a['nbytes'])} | **{human_bytes(res_a['nbytes'] * scale)}** | {scale:.1f}× |")
    A(f"| (a) brute-force sorgu (ort.) | {res_a['ort_ms']:.1f} ms | **{res_a['ort_ms'] * scale:.1f} ms** | {scale:.1f}× |")
    A(f"| (b) mmap+chunk sorgu (ort.) | {res_b['ort_ms']:.1f} ms | **{res_b['ort_ms'] * scale:.1f} ms** | {scale:.1f}× |")
    A(f"| (b) mmap RAM (tampon) | ~{res_b['chunk_mb']:.1f} MB + sayfa önbelleği | ~{res_b['chunk_mb']:.1f} MB (sabit) | 1× |")
    A(f"| `cards.npy` dosya boyutu ({res_c['dtype']}) | {human_bytes(data['cards_file_bytes'])} | **{human_bytes(data['cards_file_bytes'] * scale)}** | {scale:.1f}× |")
    A(f"| `cards.npy` tam yükleme RAM ({res_c['dtype']}) | {human_bytes(res_c['nbytes'])} | **{human_bytes(res_c['nbytes'] * scale)}** | {scale:.1f}× |")
    A(f"| (c) cards brute-force sorgu (ort., native {res_c['dtype']}) | {res_c['ort_ms']:.1f} ms | **{res_c['ort_ms'] * scale:.1f} ms** | {scale:.1f}× |")
    if fc.get("sorgu_ort_ms") is not None:
        A(f"| (c) cards float32 dökümüyle sorgu (ort.) | {fc['sorgu_ort_ms']:.1f} ms (+ döküm {fc['dongu_ms']:.0f} ms bir kez) | **{fc['sorgu_ort_ms'] * scale:.1f} ms** (+ döküm ~{fc['dongu_ms'] * scale:.0f} ms bir kez) | {scale:.1f}× |")
    if res_d.get("kuruldu"):
        A(f"| (d) LanceDB düz sorgu (ort.) | {res_d['flat_ort_ms']:.1f} ms | ~{res_d['flat_ort_ms'] * scale:.1f} ms (lineer varsayım) | {scale:.1f}× |")
        ann = res_d.get("ann") or {}
        if ann.get("son"):
            sn = ann["son"]
            lbl = f"nprobes={sn['nprobes']}" + (f", refine={sn['refine']}" if sn.get("refine") else "")
            A(f"| (d) LanceDB IVF_PQ ({lbl}) | {sn['ort_ms']:.1f} ms · Recall@24 {sn['recall']*100:.0f}% | ölçülmedi (ANN alt-lineer; 500k'da gerçek ölçüm gerekir) | - |")
        A(f"| (d) LanceDB disk (tablo{'+indeks' if ann.get('son') else ''}) | {human_bytes(ann.get('disk_tablo_indeks_bytes', res_d['disk_tablo_bytes']))} | ~{human_bytes(ann.get('disk_tablo_indeks_bytes', res_d['disk_tablo_bytes']) * scale)} (lineer varsayım; PQ sıkıştırması sabit) | {scale:.1f}× |")
    A("")
    A("**Eşikler / öneri (ölçülenlerden türetildi):**")
    A("")
    per_query = res_a["ort_ms"] / n            # ms / satır
    rows_100 = 100.0 / per_query if per_query > 0 else 0
    rows_250 = 250.0 / per_query if per_query > 0 else 0
    bpr_all = res_a["nbytes"] / float(n)
    bpr_cards = res_c["nbytes"] / float(n)     # chunk basina dusen kart vektoru baytı (kart/chunk oranı sabit varsayımı)
    rows_ram2_all = 2 * 1024 ** 3 / bpr_all
    rows_ram2_total = 2 * 1024 ** 3 / (bpr_all + bpr_cards)
    rows_ram4_total = 4 * 1024 ** 3 / (bpr_all + bpr_cards)
    proj_ram = (res_a["nbytes"] + res_c["nbytes"]) * scale
    A(f"- **Şu anki ölçek (22k chunk / {fmt_int(n)} satır):** brute-force tam yükleme sorgu başına **{res_a['ort_ms']:.1f} ms**, `_all.npy` için {human_bytes(res_a['nbytes'])} RAM; `cards.npy` ({res_c['dtype']}) {human_bytes(res_c['nbytes'])} RAM, {res_c['ort_ms']:.1f} ms/sorgu. **Bugünkü ölçek için brute-force yeterlidir** (GPU/model yok, tek sorgu ~ms).")
    A(f"- **500.000 satır projeksiyonu:** `_all.npy` tek başına ~{human_bytes(res_a['nbytes'] * scale)}; `_all` + `cards` birlikte tam yükleme ~**{human_bytes(proj_ram)}** RAM; brute-force sorgu ~{res_a['ort_ms'] * scale:.0f} ms (mmap+chunk ~{res_b['ort_ms'] * scale:.0f} ms, RAM ~sabit {res_b['chunk_mb']:.0f} MB tampon + sayfa önbelleği; LanceDB düz tarama ~{res_d.get('flat_ort_ms', 0) * scale:.0f} ms).")
    A(f"- **Zaman eşiği (tam yükleme brute-force, bu makinede ölçülen satır/sn hızıyla):** 100 ms/sorgu eşiği ≈ **{fmt_int(rows_100)} satır**; 250 ms eşiği ≈ **{fmt_int(rows_250)} satır**. (Lineer kabul; CPU/BLAS farkıyla değişir.)")
    A(f"- **RAM eşiği:** `_all` + `cards` tam yükleme için 2 GB ≈ **{fmt_int(rows_ram2_total)} satır**, 4 GB ≈ **{fmt_int(rows_ram4_total)} satır** (yalnız `_all.npy` 2 GB sınırı ≈ {fmt_int(rows_ram2_all)} satır; `cards.npy` {res_c['dtype']} payı: {human_bytes(bpr_cards * n)} bugün → {human_bytes(bpr_cards * PROJ_ROWS)} 500k'da; float32 olsaydı 2×).")
    ann_son = (res_d.get("ann") or {}).get("son")
    if ann_son:
        ann_lbl = f"nprobes={ann_son['nprobes']}" + (f", refine={ann_son['refine']}" if ann_son.get("refine") else "")
        ann_not = f"{ann_lbl} · Recall@24 %{ann_son['recall'] * 100:.0f} · {ann_son['ort_ms']:.1f} ms"
    else:
        ann_not = "-"
    mmap_note = (f" Uygulamanın kendi tahsisi ≈ {app_buf_mb:.1f} MB (chunk {res_b['chunk_mb']:.1f} MB + skor vektörü); "
                 f"RSS çalışma kümesi dokunulan mmap dosya sayfalarıyla {fmt(res_b['rss_tepe_mb'])} MB'a çıkar (işletim sistemi sayfa önbelleği; ölçülen değer).")
    A(f"- **Öneri:** (1) Satır sayısı ~{fmt_int(min(rows_100, rows_ram2_total))}–{fmt_int(max(rows_100, rows_ram2_total))} bandına yaklaşana kadar (yaklaşık 100–200k satır) tam yükleme brute-force yeterli; bu bandın üstünde **LanceDB/ANN (IVF-PQ + refine) veya mmap+chunk** backend'ine geçilmeli. (2) RAM dar boğazsa (ör. < 4 GB) bugün bile mmap+chunk kullanılabilir: tam yükleme yerine ~{res_b['chunk_mb']:.0f} MB tampon; ölçülen sorgu süresi oranı {res_b['ort_ms'] / max(res_a['ort_ms'], 1e-9):.1f}×.{mmap_note} (3) `cards.npy` diskte **{res_c['dtype']}** kalmalı (RAM/dosya 2× kazanç); ancak CPU'da native `{res_c['dtype']}` matmul yavaş ({res_c['ort_ms']:.1f} ms/sorgu): float32 dökümle {fc.get('sorgu_ort_ms', float('nan')):.1f} ms/sorgu (döküm {fc.get('dongu_ms', float('nan')):.0f} ms bir kez; top-{k} örtüşmesi %{fc.get('recall_topk_native_vs_float32', float('nan')) * 100:.0f}) — CPU brute-force yolunda yükleme sonrası float32'ye dökülmeli ya da chunk'lı float32 kullanılmalı; 500k projeksiyonunda {res_c['dtype']} dosya {human_bytes(res_c['nbytes'] * scale)}. (4) 500k'ya geçmeden önce LanceDB IVF-PQ indeksi gerçek 500k veriyle kurulup nprobes/refine/Recall@24 kalibre edilmeli; {fmt_int(n)} satırda ölçülen en iyi ANN: {ann_not} (nprobes/refine ↑ → Recall ↑, süre ↑).")
    A("")
    A("## 7. Sınırlar")
    A("")
    A("- Süreler duvar saatidir; BLAS çok çekirdekli çalışır, CPU yüküne ve işletim sistemi önbelleğine göre değişir. mmap ölçümünde dosya büyük ölçüde sayfa önbelleğinde olduğundan disk I/O maliyeti gerçek soğuk okumanın altındadır.")
    A("- RSS ölçümü süreç çalışma kümesidir (psutil); mmap sayfaları işletim sistemi politikasına göre çalışma kümesinde görünebilir; tampon boyutu (`chunk_rows × boyut × dtype`) ayrıca raporlanır.")
    A("- Sorgular `_all.npy` satırlarından sabit tohumla seçilmiş gerçek metin embedding'leridir (model çağrısı yok); rastgele/başka dağılımlı sorgularda ANN recall değişebilir.")
    A("- LanceDB ölçümü aynı makinede, geçici dizinde yapıldı; IVF_PQ parametreleri (partitions=√N, sub_vectors=D/16, PQ 8-bit) sabittir, farklı parametrelerle hız/recall değişir. ANN 500k projeksiyonu ölçülmedi.")
    A("- 500k projeksiyonu saf lineer ekstrapolasyondur (dosya boyutu, RAM, sorgu süresi, disk); gerçek 500k'da BLAS ölçeklenmesi, disk I/O ve indeks kurulumu farklı olabilir.")
    A("")
    return "\n".join(L)


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="KOVAN ölçek benchmark'ı: brute-force (tam yükleme / mmap+chunk / cards) + LanceDB + 500k projeksiyonu")
    ap.add_argument("space", nargs="?", default="", help="space kök klasörü (boş: kovan_paths.space_root())")
    ap.add_argument("--out", default="", help="markdown rapor dosyası (opsiyonel)")
    ap.add_argument("--json-out", default="", help="ham sonuçlar JSON (opsiyonel)")
    ap.add_argument("--lance-dir", default="", help="LanceDB geçici dizini (varsayılan: sistem geçici dizini/ivmex/olcek_lance)")
    ap.add_argument("--chunk-rows", type=int, default=4096, help="mmap chunk satır sayısı (varsayılan 4096)")
    ap.add_argument("--queries", type=int, default=5, help="sorgu sayısı (varsayılan 5)")
    ap.add_argument("--topk", type=int, default=24, help="top-k (varsayılan 24)")
    ap.add_argument("--skip-lance", action="store_true", help="LanceDB ölçümünü atla")
    ap.add_argument("--skip-ann", action="store_true", help="IVF_PQ indeks ölçümünü atla")
    args = ap.parse_args(argv)

    space = Path(args.space).expanduser().resolve() if args.space else (kp.space_root() if kp else None)
    if space is None or not space.is_dir():
        sys.stderr.write(f"hata: space klasörü bulunamadı: {space}\n")
        return 2
    all_path = space / "index" / "vector" / "_all.npy"
    meta_path = space / "index" / "vector" / "_all.meta.jsonl"
    cards_path = space / "index" / "fact_cards" / "cards.npy"
    for p in (all_path, meta_path):
        if not p.is_file():
            sys.stderr.write(f"hata: gerekli dosya yok: {p}\n")
            return 1
    if args.chunk_rows < 1 or args.queries < 1 or args.topk < 1:
        sys.stderr.write("hata: --chunk-rows / --queries / --topk en az 1 olmalı.\n")
        return 2

    t_start = time.perf_counter()
    mm = np.load(all_path, mmap_mode="r")
    n, d = mm.shape
    rng = np.random.default_rng(QUERY_SEED)
    qidx = sorted(int(x) for x in rng.choice(n, size=min(args.queries, n), replace=False))
    queries = [np.asarray(mm[i], dtype=mm.dtype) for i in qidx]
    del mm
    gc.collect()

    res_a = bench_full_load(all_path, queries, args.topk)
    brute_top = [np.array(t, dtype=np.int64) for t in res_a["top"]]
    res_b = bench_mmap_chunked(all_path, queries, args.topk, args.chunk_rows)
    mmap_match = sum(1 for a, b in zip(res_b["top"], res_a["top"]) if set(a) == set(b))
    if cards_path.is_file():
        res_c = bench_cards(cards_path, queries, args.topk)
    else:
        res_c = {"yok": True, "sekil": [0, d], "dtype": "yok", "nbytes": 0, "yukleme_sn": 0.0,
                 "rss_once_mb": None, "rss_sonra_mb": None, "rss_tepe_mb": None,
                 "sure_ms": [], "ort_ms": 0.0, "medyan_ms": 0.0, "top": []}
    if args.skip_lance:
        res_d = {"kuruldu": False, "hata": "--skip-lance"}
    else:
        lance_dir = Path(args.lance_dir).expanduser() if args.lance_dir else (
            Path(os.environ.get("KOVAN_BENCH_TMP") or (Path(tempfile.gettempdir()) / "ivmex" / "olcek_lance")))
        res_d = bench_lancedb(space, all_path, meta_path, queries, args.topk, brute_top, lance_dir,
                              skip_ann=args.skip_ann)

    meta_lines = sum(1 for ln in open(meta_path, encoding="utf-8", errors="replace") if ln.strip())
    data = {"all_file_bytes": all_path.stat().st_size, "cards_file_bytes": cards_path.stat().st_size if cards_path.is_file() else 0,
            "meta_lines": meta_lines, "meta_file_bytes": meta_path.stat().st_size, "mmap_match": mmap_match}
    rep = build_report(space, args, data, qidx, res_a, res_b, res_c, res_d)
    rep += f"\n_toplam_sure: {time.perf_counter() - t_start:.1f} s_\n"
    print(rep)
    if args.out:
        outp = Path(args.out)
        outp.parent.mkdir(parents=True, exist_ok=True)
        outp.write_text(rep, encoding="utf-8", newline="\n")
    if args.json_out:
        raw = {"space": str(space), "queries": qidx, "topk": args.topk, "chunk_rows": args.chunk_rows,
               "data": data, "full_load": {k: v for k, v in res_a.items() if k != "top"},
               "mmap_chunked": {k: v for k, v in res_b.items() if k != "top"},
               "cards": {k: v for k, v in res_c.items() if k != "top"},
               "lancedb": {k: v for k, v in res_d.items() if k not in ("flat_top",)},
               "toplam_sure_s": time.perf_counter() - t_start}
        outp = Path(args.json_out)
        outp.parent.mkdir(parents=True, exist_ok=True)
        outp.write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""KOVAN — tam korpus vektör indeksi (API'siz katman).

cleaned/ altındaki DOGRULANMIS kitapların tamamını:
  sayfa-isaretli chunk -> bge-m3 (GPU, max_seq 512) -> index/vector/<kitap>.npy + <kitap>.meta.jsonl
Kitap-basina resume: npy varsa o kitap atlanir.
Sonunda altin sorular butun indekse karsi kosulur -> outputs/testler/retrieval_full.md
"""
import json, re, sys, time
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root()
CLEAN = ROOT / "cleaned"
IDXD = ROOT / "index" / "vector"
RAPOR = ROOT / "outputs" / "testler" / "retrieval_full.md"
MODELDIR = kp.resolve_model_dir(kp.MODEL_EMB_REPO, default=None)
MAX_CHARS = 2400

def chunk_book(md: Path):
    text = md.read_text(encoding="utf-8", errors="ignore")
    parts = re.split(r"<!--\s*s\.(\d+)\s*-->", text)
    pages = []
    for i in range(1, len(parts) - 1, 2):
        pages.append((int(parts[i]), parts[i + 1].strip()))
    if not pages:
        # Marker cikti gibi sayfa isaretsiz md: sabit boyutlu parcalara bol,
        # sayfa numarasi bilinmedigi icin 0-0 (yer bilgisi harici kanitla gelir)
        paras = [t.strip() for t in re.split(r"\n\s*\n", text) if t.strip()]
        buf, cur = [], ""
        for p in paras:
            if cur and len(cur) + len(p) > MAX_CHARS:
                buf.append(cur)
                cur = p
            else:
                cur = f"{cur}\n\n{p}" if cur else p
        if cur:
            buf.append(cur)
        return [(md.parent.name, 0, 0, t) for t in buf]
    chunks, buf, p0 = [], [], None
    for no, t in pages:
        if not t:
            continue
        if buf and sum(len(x) for x in buf) + len(t) > MAX_CHARS:
            chunks.append((p0, no - 1, "\n\n".join(buf)))
            buf, p0 = [t], no
        else:
            if not buf:
                p0 = no
            buf.append(t)
    if buf:
        chunks.append((p0, pages[-1][0], "\n\n".join(buf)))
    if not chunks and pages:
        chunks = [(pages[0][0], pages[-1][0], "\n\n".join(t for _, t in pages))]
    return [(md.parent.name, a, b, t) for a, b, t in chunks]

def main():
    IDXD.mkdir(parents=True, exist_ok=True)
    from sentence_transformers import SentenceTransformer
    t0 = time.time()
    model_dir = str(MODELDIR or kp.embedding_model_dir())
    model = SentenceTransformer(model_dir, device=kp.device())
    model.max_seq_length = 512
    print(f"model yuklendi {time.time()-t0:.0f} sn (seq=512, cihaz={kp.device()})", flush=True)

    books = sorted(d for d in CLEAN.iterdir() if d.is_dir())
    all_meta, all_emb = [], []
    seen_texts = set()  # birebir ayni metinli kopya chunk'lar _all'da bir kez tutulur
    for bi, d in enumerate(books, 1):
        md = d / f"{d.name}.md"
        if not md.exists():
            continue
        npy, met = IDXD / f"{d.name}.npy", IDXD / f"{d.name}.meta.jsonl"
        if npy.exists() and met.exists():
            E = np.load(npy)
            lines = met.read_text(encoding="utf-8").splitlines()
            print(f"[{bi}/{len(books)}] ATLA (hazir): {d.name} ({E.shape[0]})", flush=True)
        else:
            chunks = chunk_book(md)
            if not chunks:
                print(f"[{bi}/{len(books)}] BOS: {d.name}", flush=True)
                continue
            texts = [f"{d.name} | {t}" for _, _, _, t in chunks]
            E = model.encode(texts, batch_size=64, normalize_embeddings=True,
                             show_progress_bar=False).astype(np.float32)
            np.save(npy, E)
            with open(met, "w", encoding="utf-8") as w:
                for b, a, z, t in chunks:
                    w.write(json.dumps({"book": b, "p0": a, "p1": z, "text": t[:500]},
                                       ensure_ascii=False) + "\n")
            print(f"[{bi}/{len(books)}] {d.name}: {E.shape[0]} chunk ({time.time()-t0:.0f} sn)", flush=True)
        met_lines = met.read_text(encoding="utf-8").splitlines()
        if len(met_lines) != E.shape[0]:
            # beklenmedik uyumsuzluk: dokunmadan ekle (satır hizası korunur)
            all_meta.extend(met_lines)
            all_emb.append(E)
            continue
        keep_idx = []
        for j, ln in enumerate(met_lines):
            try:
                txt = json.loads(ln).get("text", "")
            except Exception:
                txt = ln
            if txt in seen_texts:
                continue
            seen_texts.add(txt)
            keep_idx.append(j)
        all_meta.extend(met_lines[j] for j in keep_idx)
        all_emb.append(E[keep_idx] if len(keep_idx) != len(met_lines) else E)

    E_all = np.vstack(all_emb)
    np.save(IDXD / "_all.npy", E_all)
    (IDXD / "_all.meta.jsonl").write_text("\n".join(all_meta), encoding="utf-8")
    print(f"INDEX TAMAM: {E_all.shape} | {time.time()-t0:.0f} sn", flush=True)

    # altin sorular butun indekse karsi
    qs = yaml.safe_load(open(ROOT / "eval" / "questions.yaml", encoding="utf-8"))
    queries = [(q["id"], q["soru"]) for q in qs]
    _ids = {qid for qid, _ in queries}
    queries += [(qid, q) for qid, q in [("xtra1", "roll damping nedir ve hangi parametreler etkiler?"),
                                        ("xtra2", "PID kontroloru ucun aracta neden yeterli olur ya da olmaz?"),
                                        ("xtra3", "Kalman filtresi UAV navigasyonunda nerede kullanilir?")]
                if qid not in _ids]
    Q = model.encode([q for _, q in queries], batch_size=8, normalize_embeddings=True,
                     show_progress_bar=False).astype(np.float32)
    S = Q @ E_all.T
    lines = ["# Tam Korpus Retrieval Testi (API'siz)", "",
             f"Kitap: {len(books)} | Chunk: {E_all.shape[0]} | Boyut: {E_all.shape[1]} | Sure: {time.time()-t0:.0f} sn", ""]
    for (qid, q), row in zip(queries, S):
        top = np.argsort(-row)[:5]
        lines += [f"## [{qid}] {q}", ""]
        for rank, idx in enumerate(top, 1):
            m = json.loads(all_meta[idx])
            snip = re.sub(r"\s+", " ", m["text"])[:260]
            lines.append(f"{rank}. **{m['book']}** s.{m['p0']}-{m['p1']} skor={row[idx]:.3f} — {snip}...")
        lines.append("")
    RAPOR.write_text("\n".join(lines), encoding="utf-8")
    print("rapor:", RAPOR, flush=True)
    for (qid, q), row in zip(queries, S):
        i = int(np.argmax(row))
        m = json.loads(all_meta[i])
        print(f"  [{qid}] {m['book']} s.{m['p0']}-{m['p1']} {row[i]:.3f}", flush=True)

if __name__ == "__main__":
    main()

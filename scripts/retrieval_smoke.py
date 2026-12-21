"""KOVAN — API'siz retrieval duman testi (Faz 1 ön denemesi).

cleaned/ kitaplarini sayfa-isaretli chunk'lara boler, bge-m3 ile gomer (GPU),
altin sorulari kosar, top-3 pasaji kitap+sayfa kanitiyla raporlar.

Cikti: outputs/testler/retrieval_smoke.md + index_smoke/{chunks.jsonl,emb.npy}
Index cache: ayni kitap setiyle ikinci kosusta emb yeniden hesaplanmaz.
"""
import json, re, sys
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root()
CLEAN = ROOT / "cleaned"
OUTD = ROOT / "outputs" / "testler"
IDXD = OUTD / "index_smoke"
RAPOR = OUTD / "retrieval_smoke.md"
MODELDIR = kp.resolve_model_dir(kp.MODEL_EMB_REPO, default=None)

PREFER = ["flight-dynamics-principles", "modern-control-engineering",
          "robust-adaptive-control", "introduction-to-uav-systems", "sense-and-avoid-in-uas"]
MAX_CHARS = 2400

def chunk_book(md: Path):
    """Sayfa isaretlerinden kitabi chunk'lara boler -> [(book, p0, p1, text)]"""
    text = md.read_text(encoding="utf-8", errors="ignore")
    parts = re.split(r"<!--\s*s\.(\d+)\s*-->", text)
    pages = []
    for i in range(1, len(parts) - 1, 2):
        pages.append((int(parts[i]), parts[i + 1].strip()))
    if not parts or len(parts) % 2 == 1 and len(pages) == 0:
        pages = [(0, text)]
    chunks, buf, p0, last = [], [], None, None
    for no, t in pages:
        if not t:
            continue
        if buf and sum(len(x) for x in buf) + len(t) > MAX_CHARS:
            chunks.append((p0, last, "\n\n".join(buf)))
            buf, p0 = [t], no
        else:
            if not buf:
                p0 = no
            buf.append(t)
        last = no
    if buf:
        chunks.append((p0, last, "\n\n".join(buf)))
    return [(md.parent.name, a, b, t) for a, b, t in chunks]

def main():
    OUTD.mkdir(parents=True, exist_ok=True)
    books = []
    for key in PREFER:
        d = CLEAN / key
        f = d / f"{key}.md"
        if f.exists():
            books.append(f)
    if not books:
        books = sorted(CLEAN.rglob("*.md"))[:5]
    print("kitaplar:", [b.parent.name for b in books])

    chunks = []
    for f in books:
        chunks.extend(chunk_book(f))
    print("chunk sayisi:", len(chunks))

    emb_file, meta_file = IDXD / "emb.npy", IDXD / "chunks.jsonl"
    stamp = IDXD / "stamp.txt"
    sig = "|".join(b.parent.name for b in books) + f"|{len(chunks)}"
    if stamp.exists() and stamp.read_text() == sig and emb_file.exists():
        E = np.load(emb_file)
        print("index cache kullaniliyor")
    else:
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer(str(MODELDIR or kp.embedding_model_dir()), device=kp.device())
        texts = [f"{b} | {t}" for b, _, _, t in chunks]
        E = model.encode(texts, batch_size=32, normalize_embeddings=True,
                         show_progress_bar=False).astype(np.float32)
        IDXD.mkdir(parents=True, exist_ok=True)
        np.save(emb_file, E)
        with open(meta_file, "w", encoding="utf-8") as w:
            for b, a, z, t in chunks:
                w.write(json.dumps({"book": b, "p0": a, "p1": z, "text": t[:400]},
                                   ensure_ascii=False) + "\n")
        stamp.write_text(sig)
        print("embedding bitti:", E.shape)

    qs = yaml.safe_load(open(ROOT / "eval" / "questions.yaml", encoding="utf-8"))
    queries = [(q["id"], q["soru"]) for q in qs]
    queries += [("xtra1", "roll damping nedir ve hangi parametreler etkiler?"),
                ("xtra2", "PID kontroloru uçan araçta neden yeterli olur ya da olmaz?")]

    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(str(MODELDIR or kp.embedding_model_dir()), device=kp.device())
    Q = model.encode([q for _, q in queries], batch_size=8,
                     normalize_embeddings=True, show_progress_bar=False).astype(np.float32)
    S = Q @ E.T  # kosinus (normalizeli)

    lines = ["# Retrieval Duman Testi (API'siz)", "",
             f"Kitap: {len(books)} | Chunk: {len(chunks)} | Model: bge-m3 (1024d, {kp.device()})", ""]
    for (qid, q), row in zip(queries, S):
        top = np.argsort(-row)[:3]
        lines += [f"## [{qid}] {q}", ""]
        for rank, idx in enumerate(top, 1):
            b, a, z, t = chunks[idx]
            snip = re.sub(r"\s+", " ", t)[:280]
            lines.append(f"{rank}. **{b}** s.{a}-{z} skor={row[idx]:.3f} — {snip}...")
        lines.append("")
    RAPOR.write_text("\n".join(lines), encoding="utf-8")
    print("rapor:", RAPOR)
    for (qid, q), row in zip(queries, S):
        b, a, z, _ = chunks[int(np.argmax(row))]
        print(f"  [{qid}] top: {b} s.{a}-{z} skor={row.max():.3f}")

if __name__ == "__main__":
    main()

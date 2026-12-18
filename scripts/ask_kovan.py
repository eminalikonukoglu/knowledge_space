"""KOVAN — uçtan uca cevap hattı (Faz 1 demo).

soru -> bge-m3 vektor arama (top 24) -> bge-reranker (top 5)
     -> LLM'e alintili pasajlar -> cevap + kaynak listesi

Kullanim:
  py ask_kovan.py "soru"            (tek soru)
  py ask_kovan.py --eval            (altin soru setini kos -> cevap_raporu.md)
"""
import json, re, sys, time
from pathlib import Path

import numpy as np

ROOT = Path("D:/kovan/spaces/aero-control")
IDXD = ROOT / "index" / "vector"
OUTD = ROOT / "outputs" / "testler"
MODEL_EMB = Path("D:/kovan/models/hf/hub/models--BAAI--bge-m3/snapshots/5617a9f61b028005a4858fdac845db406aefb181")
MODEL_RR = None  # ilklemede bulunur

def rerank_model():
    global MODEL_RR
    if MODEL_RR is None:
        from sentence_transformers import CrossEncoder
        snaps = list(Path("D:/kovan/models/hf/hub/models--BAAI--bge-reranker-v2-m3/snapshots").glob("*"))
        MODEL_RR = CrossEncoder(str(snaps[0]), device="cuda", max_length=512)
    return MODEL_RR

_MODEL_EMB_OBJ = None

def emb_model():
    global _MODEL_EMB_OBJ
    if _MODEL_EMB_OBJ is None:
        from sentence_transformers import SentenceTransformer
        _MODEL_EMB_OBJ = SentenceTransformer(str(MODEL_EMB), device="cuda")
        _MODEL_EMB_OBJ.max_seq_length = 512
    return _MODEL_EMB_OBJ

def retrieve(q, top_k=5, cand=24):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    E = np.load(IDXD / "_all.npy")
    meta = [json.loads(l) for l in open(IDXD / "_all.meta.jsonl", encoding="utf-8")]
    m = emb_model()
    qv = m.encode([q], normalize_embeddings=True).astype(np.float32)[0]
    sims = E @ qv
    top = np.argsort(-sims)[:cand]
    pairs = [(q, meta[i]["text"]) for i in top]
    rr = rerank_model()
    scores = rr.predict(pairs, show_progress_bar=False)
    order = np.argsort(-np.asarray(scores))[:top_k]
    return [(meta[top[i]], float(scores[i])) for i in order]

def answer(q, hits):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from kovan_llm import KovanLLM
    blocks = []
    for i, (mt, sc) in enumerate(hits, 1):
        src = f"{mt['book']} s.{mt['p0']}-{mt['p1']}" if mt["p0"] else f"{mt['book']}"
        blocks.append(f"[K{i}] ({src}) {mt['text']}")
    prompt = ("Asagdaki kaynak parcalarina DAYANARAK soruyu cevapla. "
              "Cevabinda kullandigin parcalari [K1], [K2] gibi isaret et. "
              "Kaynaklarda olmayan bilgiyi uydurma; yoksa 'kaynaklarda yok' de.\n\n"
              + "\n\n".join(blocks) + f"\n\nSORU: {q}")
    r = KovanLLM().ask(prompt)
    return r.get("text", ""), r.get("seconds")

def run_one(q):
    t0 = time.time()
    hits = retrieve(q)
    txt, secs = answer(q, hits)
    print(f"\n== {q}\n{txt[:900]}\n[Kaynaklar]")
    for i, (mt, sc) in enumerate(hits, 1):
        src = f"{mt['book']} s.{mt['p0']}-{mt['p1']}" if mt["p0"] else mt["book"]
        print(f"  K{i} {src} rr={sc:.2f}")
    print(f"(arama+cevap {time.time()-t0:.0f} sn, llm {secs} sn)")

def main():
    OUTD.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) > 1 and sys.argv[1] != "--eval":
        run_one(sys.argv[1])
        return
    import yaml
    qs = yaml.safe_load(open(ROOT / "eval" / "questions.yaml", encoding="utf-8"))
    lines = ["# Altin Soru Cevap Raporu (Faz 1 demo)", ""]
    for q in qs:
        print("###", q["id"], flush=True)
        hits = retrieve(q["soru"])
        txt, secs = answer(q["soru"], hits)
        lines += [f"## [{q['id']}] {q['soru']}", "", txt, "", "Kaynaklar:"]
        for i, (mt, sc) in enumerate(hits, 1):
            src = f"{mt['book']} s.{mt['p0']}-{mt['p1']}" if mt["p0"] else mt["book"]
            lines.append(f"- K{i} {src} rr={sc:.2f}")
        lines.append("")
    rp = OUTD / "cevap_raporu.md"
    rp.write_text("\n".join(lines), encoding="utf-8")
    print("rapor:", rp)

if __name__ == "__main__":
    main()

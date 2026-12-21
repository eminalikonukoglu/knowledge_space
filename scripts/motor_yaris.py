"""KOVAN — Motor Yarışı (D7): KOVAN native vs LightRAG.

Aynı soru seti, iki motor, aynı LLM (GLM-5.3-Flash):
  A) KOVAN native : bge-m3 vektor arama (21.5k chunk) + reranker -> alintili cevap
  B) LightRAG     : index/lightrag uzerinden hybrid sorgu (shim LLM+emb)

Cikti: outputs/testler/motor_yarisi.md (sure, kaynak, cevap uzunlugu) +
       motor_yarisi_cevaplari.md (insan dogrulama icin tam metinler)

Kullanim: py motor_yaris.py [--limit 3]
"""
import argparse, asyncio, json, sys, time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root()
ING = Path(__file__).resolve().parent
OUTD = ROOT / "outputs" / "testler"

def load_questions(limit=0):
    qs = yaml.safe_load(open(ROOT / "eval" / "questions.yaml", encoding="utf-8"))
    return qs[:limit] if limit else qs

# ---------- A) KOVAN native ----------
def native_answer(q):
    import ask_kovan as ak
    t0 = time.time()
    hits = ak.retrieve(q)
    txt, llm_s = ak.answer(q, hits)
    wall = time.time() - t0
    srcs = []
    for mt, sc in hits:
        src = f"{mt['book']} s.{mt['p0']}-{mt['p1']}" if mt["p0"] else mt["book"]
        srcs.append(f"{src} (rr={sc:.2f})")
    return {"wall_s": round(wall, 1), "llm_s": llm_s, "text": txt, "sources": srcs}

# ---------- B) LightRAG ----------
def lightrag_answer(q):
    from lightrag import QueryParam
    import lightrag_ingest as li

    async def run():
        rag = await li.build_rag()
        try:
            t0 = time.time()
            r = await rag.aquery(q, QueryParam(mode="hybrid"))
            return str(r), time.time() - t0
        finally:
            await rag.finalize_storages()
    txt, wall = asyncio.run(run())
    return {"wall_s": round(wall, 1), "text": txt, "sources": ["lightrag hybrid"]}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    qs = load_questions(args.limit)

    sys.path.insert(0, str(ING))
    tbl, full = [], []
    for qrow in qs:
        q = qrow["soru"]
        print(f"### {qrow['id']} :: {q[:60]}", flush=True)
        row = {"id": qrow["id"]}
        try:
            a = native_answer(q)
            row["kovan"] = a
            print(f"  KOVAN: {a['wall_s']} sn | {len(a['sources'])} kaynak", flush=True)
        except Exception as e:
            row["kovan"] = {"hata": f"{type(e).__name__}: {e}"}
            print("  KOVAN hata:", e, flush=True)
        try:
            b = lightrag_answer(q)
            row["lightrag"] = b
            print(f"  LightRAG: {b['wall_s']} sn", flush=True)
        except Exception as e:
            row["lightrag"] = {"hata": f"{type(e).__name__}: {e}"}
            print("  LightRAG hata:", e, flush=True)
        tbl.append(row)
        full += [f"## [{qrow['id']}] {q}", "", "### KOVAN native", row["kovan"].get("text", row["kovan"].get("hata", "")),
                 "", "### LightRAG", str(row["lightrag"].get("text", row["lightrag"].get("hata", ""))), ""]

    lines = ["# Motor Yarisi (D7) — KOVAN native vs LightRAG", "",
             "| Soru | KOVAN sn | LightRAG sn | KOVAN kaynak |", "|---|---|---|---|"]
    for r in tbl:
        k = r["kovan"]; l = r["lightrag"]
        ks = k.get("wall_s", "-") if isinstance(k, dict) else "-"
        ls = l.get("wall_s", "-") if isinstance(l, dict) else "-"
        ksrc = "; ".join(k.get("sources", []))[:80] if isinstance(k, dict) else str(k.get("hata", ""))[:60]
        lines.append(f"| {r['id']} | {ks} | {ls} | {ksrc} |")
    OUTD.mkdir(parents=True, exist_ok=True)
    (OUTD / "motor_yarisi.md").write_text("\n".join(lines), encoding="utf-8")
    (OUTD / "motor_yarisi_cevaplari.md").write_text("\n".join(full), encoding="utf-8")
    print("rapor:", OUTD / "motor_yarisi.md", flush=True)

if __name__ == "__main__":
    main()

"""KOVAN — LightRAG hedefli pencere besleme.

Kitabin TAMAMINI degil, eval sorularinin konularini iceren bolgeleri
(anahtar kelime etrafi) secer ve indeksler. Ayni LLM butcesinde konum
kapsamini buyutur.

Kullanim: py lightrag_feed.py --book flight-dynamics-principles --keywords "phugoid,short period"
"""
import argparse, asyncio, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root()

def window(text, keywords, before=15000, after=280000, total_cap=330000):
    spans = []
    for kw in keywords:
        low = text.lower()
        i = low.find(kw.lower())
        if i < 0:
            print(f"  bulunamadi: {kw}")
            continue
        a, b = max(0, i - before), min(len(text), i + after)
        spans.append((a, b))
    if not spans:
        return ""
    # binderlestir
    spans.sort()
    merged = [list(spans[0])]
    for a, b in spans[1:]:
        if a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    parts, used = [], 0
    for a, b in merged:
        if used >= total_cap:
            break
        take = min(b - a, total_cap - used)
        parts.append(text[a:a + take])
        used += take
    return "\n\n".join(parts)

async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", required=True)
    ap.add_argument("--keywords", required=True, help="virgulle ayrilmis")
    args = ap.parse_args()
    import lightrag_ingest as li
    md = ROOT / "cleaned" / args.book / f"{args.book}.md"
    text = md.read_text(encoding="utf-8", errors="ignore")
    kws = [k.strip() for k in args.keywords.split(",") if k.strip()]
    sel = window(text, kws)
    if not sel:
        print("hicbir pencere bulunamadi, cikiliyor")
        return
    print(f"secim: {len(sel)} kar. ({', '.join(kws)}) from {args.book}", flush=True)
    rag = await li.build_rag()
    try:
        await rag.ainsert(sel)
        print("FEED TAMAM", flush=True)
        from lightrag import QueryParam
        for kw in kws[:2]:
            q = await rag.aquery(f"What are the key characteristics of {kw}?",
                                 QueryParam(mode="hybrid"))
            print(f"TEST [{kw}]:", str(q)[:260], flush=True)
    finally:
        await rag.finalize_storages()

if __name__ == "__main__":
    asyncio.run(main())

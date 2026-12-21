"""KOVAN — Hibrit yönlendirici (Faz 2 / D7): KOVAN native -> LightRAG fallback.

Akis:
  1) ask_kovan.retrieve() (bge-m3 vektor + bge-reranker) -> en iyi rerank (rr) skoru
  2) rr >= 0.15 : KOVAN native cevap            [MOTOR: KOVAN-native]
  3) rr <  0.15 : LightRAG hybrid sorguya dus   [MOTOR: LightRAG-fallback (en iyi rr=X)]
     - LR cevabi de "do not have enough information" diyorsa
                                     -> [MOTOR: RED — kaynak yetersiz]
  Etiket cevabin BASINA eklenir (kaynaksiz okuma icin).

Kullanim:
  py hybrid_ask.py "soru"       (tek soru)
  py hybrid_ask.py --eval       (6 altin soru -> outputs/testler/hibrit_eval.md)
"""
import argparse, asyncio, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root()
OUTD = ROOT / "outputs" / "testler"
RR_ESIK = 0.15
# LightRAG'in curustuk-red imzalari (EN + TR — soru Turkceyse red de Turkce geliyor)
LR_RED_IMZALAR = ("do not have enough information", "veremem", "veremiyorum")


def lr_red_mi(txt):
    low = txt.lower()
    return any(im in low for im in LR_RED_IMZALAR)


def _src(mt):
    return f"{mt['book']} s.{mt['p0']}-{mt['p1']}" if mt["p0"] else mt["book"]


def retrieve_kovan(q):
    """ask_kovan.retrieve sarici: (hits, ret_sn)."""
    import ask_kovan as ak
    t0 = time.time()
    hits = ak.retrieve(q)
    return hits, time.time() - t0


def kovan_cevap(q, hits):
    """ask_kovan.answer sarici: (text, llm_sn)."""
    import ask_kovan as ak
    return ak.answer(q, hits)


def lightrag_cevap(q):
    """lightrag_ingest.build_rag uzerinden hybrid sorgu: (text, sorgu_sn)."""
    from lightrag import QueryParam
    import lightrag_ingest as li

    async def _run():
        rag = await li.build_rag()
        try:
            t0 = time.time()
            r = await rag.aquery(q, QueryParam(mode="hybrid"))
            return str(r), time.time() - t0
        finally:
            await rag.finalize_storages()

    return asyncio.run(_run())


def ask_hibrit(q):
    """Yonlendirici: en iyi rr >= esik ise native, degilse LightRAG.

    Donus: {"etiket", "motor", "best_rr", "ret_s", "gen_s", "wall_s",
            "text", "sources", "fallback"}
    """
    t0 = time.time()
    hits, ret_s = retrieve_kovan(q)
    best_rr = float(hits[0][1]) if hits else 0.0
    sources = [f"{_src(mt)} (rr={sc:.2f})" for mt, sc in hits]

    if best_rr >= RR_ESIK:
        txt, gen_s = kovan_cevap(q, hits)
        return {"motor": "KOVAN-native", "etiket": "[MOTOR: KOVAN-native]",
                "best_rr": best_rr, "ret_s": round(ret_s, 1), "gen_s": gen_s,
                "wall_s": round(time.time() - t0, 1), "text": txt,
                "sources": sources, "fallback": False}

    # --- fallback: kanit zayif (rr < esik) -> LightRAG ---
    # (gecici GPU/servis timeout'larina karsi tek retry)
    lr_txt, lr_s = None, None
    last_err = None
    for deneme in (1, 2):
        try:
            lr_txt, lr_s = lightrag_cevap(q)
            last_err = None
            break
        except Exception as e:
            last_err = e
            time.sleep(2)
    if last_err is not None:
        e = last_err
        return {"motor": "HATA-LightRAG",
                "etiket": f"[MOTOR: HATA — LightRAG {type(e).__name__}]",
                "best_rr": best_rr, "ret_s": round(ret_s, 1), "gen_s": None,
                "wall_s": round(time.time() - t0, 1),
                "text": f"LightRAG hatasi: {e}", "sources": sources,
                "fallback": True}

    if lr_red_mi(lr_txt):
        etiket = "[MOTOR: RED — kaynak yetersiz]"
        motor = "RED"
    else:
        etiket = f"[MOTOR: LightRAG-fallback (en iyi rr={best_rr:.2f})]"
        motor = "LightRAG-fallback"
    return {"motor": motor, "etiket": etiket, "best_rr": best_rr,
            "ret_s": round(ret_s, 1), "gen_s": round(lr_s, 1),
            "wall_s": round(time.time() - t0, 1), "text": lr_txt,
            "sources": sources, "fallback": True}


def run_one(q):
    r = ask_hibrit(q)
    print(f"\n{r['etiket']}\n\n{r['text'][:900]}\n[Kaynaklar]")
    for s in r["sources"]:
        print("  -", s)
    print(f"(arama {r['ret_s']} sn, uretim {r['gen_s']} sn, toplam {r['wall_s']} sn)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("soru", nargs="?")
    ap.add_argument("--eval", action="store_true")
    args = ap.parse_args()

    if not args.eval:
        run_one(args.soru)
        return

    import yaml
    from datetime import date
    qs = yaml.safe_load(open(ROOT / "eval" / "questions.yaml", encoding="utf-8"))
    nq = len(qs)
    OUTD.mkdir(parents=True, exist_ok=True)
    rows, detay = [], []
    for qrow in qs:
        q = qrow["soru"]
        print(f"### {qrow['id']} :: {q[:60]}", flush=True)
        r = ask_hibrit(q)
        rows.append({"id": qrow["id"], "soru": q, **r})
        print(f"  -> {r['motor']} (rr={r['best_rr']:.2f}) "
              f"ret={r['ret_s']} sn uretim={r['gen_s']} sn toplam={r['wall_s']} sn",
              flush=True)
        detay += [f"### [{qrow['id']}] {q}", "",
                  f"**Motor:** {r['etiket']}",
                  f"**Sure:** arama {r['ret_s']} sn · üretim {r['gen_s']} sn · toplam {r['wall_s']} sn",
                  f"**Fallback:** {'EVET (rr < 0.15)' if r['fallback'] else 'hayır'}",
                  "", r["etiket"], "", r["text"], "", "Kaynaklar (KOVAN retrieve):"]
        detay += [f"- {s}" for s in r["sources"]] + [""]

    lines = ["# Hibrit Yönlendirici Eval — KOVAN native → LightRAG fallback", "",
             f"Tarih: {date.today().isoformat()} · Eşik: best_rr < {RR_ESIK} → fallback · {nq} soru", "",
             "| Soru | Motor | En iyi rr | Arama sn | Üretim sn | Toplam sn |",
             "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| [{r['id']}] {r['soru'][:50]} | {r['motor']} | "
                     f"{r['best_rr']:.2f} | {r['ret_s']} | {r['gen_s']} | {r['wall_s']} |")
    fb = sum(1 for r in rows if r["fallback"])
    red = sum(1 for r in rows if r["motor"] == "RED")
    lines += ["", f"**Fallback tetiklenen soru:** {fb}/{nq} · **RED:** {red}", "",
              "---", "", "## Soru başına tam cevaplar", ""] + detay
    rp = OUTD / "hibrit_eval.md"
    rp.write_text("\n".join(lines), encoding="utf-8")
    print("rapor:", rp, flush=True)


if __name__ == "__main__":
    main()

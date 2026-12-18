"""KOVAN — harness uzerinden LLM paralellik kalibrasyonu.

Her seviyede N paralel cagri; sure/istek, throughput, hata oranini olcer.
Cikti: docs/hiz_kalibrasyon.md + tavsiye edilen KOVAN_MAX_CONCURRENCY
"""
import json, statistics, time
from pathlib import Path

import sys
sys.path.insert(0, r"D:/kovan/shared/ingest")
from kovan_llm import KovanLLM

OUT = Path(r"C:/Users/108097/Desktop/KOVAN_2.0TEST/knowledge_space/runtime/docs/hiz_kalibrasyon.md")
LEVELS = [2, 4, 8, 12, 15]
N_PER_LEVEL = 12

SORU = ("Asagidaki metinden varlik-ilişki triple çikar (JSON dizi): "
        "'Phugoid modu uzun periyotlu, zayif sonumlu bir boygalama salinimidir; "
        "hiz-irtifa degis tokusu ile olusur ve hucum acisi kabaca sabittir.'")

def seviye(llm, workers, n):
    texts = [SORU] * n
    t0 = time.time()
    rs = llm.ask_many(texts, workers=workers)
    dt = time.time() - t0
    oks = [r for r in rs if r.get("text")]
    errs = [r for r in rs if r.get("error")]
    secs = [r.get("seconds", 0) for r in oks]
    tok_out = sum(r.get("tokens", {}).get("output", 0) for r in oks)
    return {
        "workers": workers, "n": n, "wall": round(dt, 1),
        "rps": round(n / dt, 2) if dt else 0,
        "ok": len(oks), "hata": len(errs),
        "medyan_sn": round(statistics.median(secs), 2) if secs else None,
        "tok_out": tok_out,
        "ornek_hata": (errs[0].get("error") if errs else "")[:60],
    }

def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    llm = KovanLLM(poll_interval=0.4)
    # isinma: model + rota hazirlaniyor
    warm = llm.ask("Tek kelime: OK")
    print("isinma:", warm.get("seconds"), "sn", flush=True)
    rows = []
    for w in LEVELS:
        r = seviye(llm, w, N_PER_LEVEL)
        rows.append(r)
        print(json.dumps(r, ensure_ascii=False), flush=True)
    best = max(rows, key=lambda r: r["rps"])
    rec = best["workers"]
    lines = ["# LLM Hiz Kalibrasyonu (harness uzerinden GLM-5.3-Flash)",
             "", f"Tarih: {time.strftime('%Y-%m-%d %H:%M')} | Isinma: {warm.get('seconds')} sn", "",
             "| Worker | Çagrı | Duvar sn | İstek/sn | OK | Hata | Medyan sn | Çıktı tok |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['workers']} | {r['n']} | {r['wall']} | {r['rps']} | {r['ok']} | {r['hata']} | {r['medyan_sn']} | {r['tok_out']} |")
    lines += ["", f"**Tavsiye KOVAN_MAX_CONCURRENCY: {rec}** (en yüksek throughput: {best['rps']} istek/sn)", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("rapor:", OUT, "| tavsiye:", rec, flush=True)

if __name__ == "__main__":
    main()

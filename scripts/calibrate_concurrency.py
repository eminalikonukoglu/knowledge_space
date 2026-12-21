"""KOVAN — eşzamanlılık kalibrasyonu (Faz 0).

Rampa testi: her seviyede N istek, eşzamanlılık=seviye; 429/gecikme/hata ölçer.
Sonuç: docs/hiz_kalibrasyon.md'ye yazar ve "güvenli eşzamanlılık" önerir.

Kullanım:  python scripts/calibrate_concurrency.py
Gereksinim: runtime/.env içinde GENEL_API_BASE + GENEL_API_KEY (+ KOVAN_MODEL)
"""
import asyncio, json, os, random, statistics, sys, time
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    sys.exit("python-dotenv yok: venv kurulumu tamamlanmadı mı?")

from openai import AsyncOpenAI

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.RUNTIME_ROOT
LEVELS = [4, 8, 12, 15, 18, 22]      # rampa
CALLS_PER_LEVEL = 20                 # seviye başına istek
MAX_TOKENS = 32                      # kısa yanıt → hız ölçümü saf kalsın

def client():
    base = os.environ.get("GENEL_API_BASE") or os.environ.get("OPENAI_BASE_URL")
    key = os.environ.get("GENEL_API_KEY") or os.environ.get("OPENAI_API_KEY")
    model = os.environ.get("KOVAN_MODEL", "glm-5.3-flash")
    if not base or not key:
        sys.exit(f".env'de GENEL_API_BASE ve GENEL_API_KEY yok. {kp.env_file()} dosyasını doldur.")
    return AsyncOpenAI(base_url=base, api_key=key), model

async def one_call(cl, model, sem):
    async with sem:
        t0 = time.perf_counter()
        try:
            r = await cl.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": "Sadece 'ok' yaz."}],
                max_tokens=MAX_TOKENS, temperature=0,
            )
            return {"ms": (time.perf_counter()-t0)*1000, "status": "ok"}
        except Exception as e:
            code = getattr(getattr(e, "status_code", None), "__int__", lambda: 0)() or 0
            kind = "429" if code == 429 else "err"
            return {"ms": (time.perf_counter()-t0)*1000, "status": kind}

async def run_level(cl, model, level):
    sem = asyncio.Semaphore(level)
    # jitter: istekleri aynı milisaniyede patlatma
    tasks = [asyncio.create_task(_delayed(cl, model, sem, random.uniform(0, 0.5)))
             for _ in range(CALLS_PER_LEVEL)]
    res = await asyncio.gather(*tasks)
    ok = [r["ms"] for r in res if r["status"] == "ok"]
    c429 = sum(1 for r in res if r["status"] == "429")
    errs = sum(1 for r in res if r["status"] == "err")
    stats = (statistics.mean(ok), statistics.median(ok), max(ok)) if ok else (None, None, None)
    return {"level": level, "ok": len(ok), "throttled": c429, "errors": errs,
            "mean_ms": round(stats[0]) if ok else None,
            "median_ms": round(stats[1]) if ok else None,
            "max_ms": round(stats[2]) if ok else None}

async def _delayed(cl, model, sem, delay):
    await asyncio.sleep(delay)
    return await one_call(cl, model, sem)

def main():
    for envp in kp.env_files():   # runtime/.env + (varsa) eski ev .env yedeği
        if envp.exists():
            load_dotenv(envp)
    cl, model = client()
    rows = []
    async def run():
        nonlocal rows
        for lvl in LEVELS:
            r = await run_level(cl, model, lvl)
            rows.append(r)
            print(r)
            await asyncio.sleep(5)  # seviyeler arası nefes
    asyncio.run(run())
    # öneri: sıfır throttle/hata ile geçilen en yüksek seviye
    passed = [r["level"] for r in rows if r["throttled"] == 0 and r["errors"] == 0]
    first_bad = next((r for r in rows if r["throttled"] or r["errors"]), None)
    rec = passed[-1] if passed else 2
    if passed and first_bad:
        rec = int(first_bad["level"] * 0.75)
    report = ["# KOVAN Hız Kalibrasyonu", f"Tarih: {time.strftime('%Y-%m-%d %H:%M')}",
              f"Model: {model}", "",
              "| Seviye | OK | 429 | Hata | Ort. ms | Medyan ms | Max ms |",
              "|---|---|---|---|---|---|---|"]
    report += [f"| {r['level']} | {r['ok']}/{CALLS_PER_LEVEL} | {r['throttled']} | "
               f"{r['errors']} | {r['mean_ms']} | {r['median_ms']} | {r['max_ms']} |" for r in rows]
    report += ["", f"**Önerilen çalışma eşzamanlılığı: {rec}**",
               "", f"> Bunu {kp.env_file()} -> KOVAN_MAX_CONCURRENCY'ye yaz."]
    out = kp.ensure_dir(ROOT / "docs") / "hiz_kalibrasyon.md"
    out.write_text("\n".join(report), encoding="utf-8")
    print(f"\nRapor: {out}\nÖNERİ: KOVAN_MAX_CONCURRENCY={rec}")
    (ROOT / "docs" / "kalibrasyon_raw.json").write_text(
        json.dumps(rows, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()

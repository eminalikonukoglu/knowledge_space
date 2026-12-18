"""KOVAN — Hibrit toplu PDF->Markdown donusturucu.

Dijital PDF (metin secilebilir, >=600 kare/sayfa) -> pypdf native (saniyeler)
Taramali PDF -> marker_single (Surya OCR, GPU)

sources/raw/*.pdf (rejected haric) -> cleaned/<slug>/<slug>.md
Zaten donusturulenleri atlar; hata loglanir, kosu devam eder.

Kullanim:
  py marker_runner.py [--limit N] [--redo <slug>]
"""
import argparse, csv, os, subprocess, time
from pathlib import Path

ROOT = Path("D:/kovan/spaces/aero-control")
RAW = ROOT / "sources" / "raw"
CLEAN = ROOT / "cleaned"
LOG = ROOT / "outputs" / "logs" / "marker_run.csv"
EXE = "D:/kovan/.venv/Scripts/marker_single.exe"
ENV_EXTRA = {"TORCH_DEVICE": "cuda", "HF_HOME": "D:/kovan/models/hf",
             "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
             "HF_HUB_DISABLE_SYMLINKS_WARNING": "1"}

def out_md(pdf: Path) -> Path:
    return CLEAN / pdf.stem / f"{pdf.stem}.md"

def done(pdf: Path) -> bool:
    return out_md(pdf).exists() and out_md(pdf).stat().st_size > 5000

def extract_pages(pdf: Path):
    """pypdf denenir; LimitReached vb. hatalarda pypdfium2'ye düşer."""
    try:
        from pypdf import PdfReader
        return [pg.extract_text() or "" for pg in PdfReader(str(pdf)).pages]
    except Exception:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(pdf))
        out = []
        for i in range(len(doc)):
            pg = doc[i]
            tp = pg.get_textpage()
            out.append(tp.get_text_range() or "")
            tp.close()
            pg.close()
        return out

def native_quality(pdf: Path) -> float:
    try:
        pages = extract_pages(pdf)
        n = min(len(pages), 15)
        return sum(len(p) for p in pages[:n]) / max(1, n)
    except Exception:
        return 0.0

def native_extract(pdf: Path) -> None:
    pages = extract_pages(pdf)
    parts = [f"# {pdf.stem}\n"]
    for i, t in enumerate(pages, 1):
        parts.append(f"\n\n<!-- s.{i} -->\n{(t or '').strip()}")
    md = out_md(pdf)
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_text("\n".join(parts), encoding="utf-8")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--redo", default="")
    args = ap.parse_args()
    CLEAN.mkdir(parents=True, exist_ok=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    head = not LOG.exists()
    logf = open(LOG, "a", newline="", encoding="utf-8")
    wr = csv.writer(logf)
    if head:
        wr.writerow(["file", "minutes", "status"])
    pdfs = sorted(RAW.glob("*.pdf"))
    if args.redo:
        pdfs = [p for p in pdfs if p.stem == args.redo]
    elif args.limit:
        pdfs = pdfs[: args.limit]
    for i, pdf in enumerate(pdfs, 1):
        if done(pdf):
            print(f"[{i}/{len(pdfs)}] ZATEN VAR: {pdf.stem}", flush=True)
            continue
        t0 = time.time()
        q = native_quality(pdf)
        if q >= 600:
            try:
                native_extract(pdf)
                stat = f"native-ok (kare/sayfa {q:.0f})"
            except Exception as e:
                stat = ""
                print(f"  native hata: {type(e).__name__} -> marker'a dusecek", flush=True)
        else:
            stat = ""
        if not stat:
            print(f"[{i}/{len(pdfs)}] MARKER: {pdf.stem} (kare/sayfa={q:.0f}) ...", flush=True)
            try:
                r = subprocess.run([EXE, str(pdf), "--output_dir", str(CLEAN),
                                    "--output_format", "markdown"],
                                   env={**os.environ, **ENV_EXTRA},
                                   capture_output=True, text=True, timeout=3600,
                                   encoding="utf-8", errors="replace")
                if done(pdf):
                    stat = "marker-ok"
                else:
                    stat = f"cikti-yok rc={r.returncode}"
                    if r.stderr:
                        (ROOT / "outputs" / "logs" / f"marker_err_{pdf.stem}.txt").write_text(
                            r.stderr[-4000:], encoding="utf-8")
            except subprocess.TimeoutExpired:
                stat = "timeout"
        mins = round((time.time() - t0) / 60, 1)
        wr.writerow([pdf.stem, mins, stat])
        logf.flush()
        print(f"    -> {stat} ({mins} dk)", flush=True)
    logf.close()
    print("MARKER BITTI", flush=True)

if __name__ == "__main__":
    main()

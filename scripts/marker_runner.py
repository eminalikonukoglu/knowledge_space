"""KOVAN — Hibrit toplu PDF->Markdown donusturucu.

Dijital PDF (metin secilebilir, >=600 kare/sayfa) -> pypdf native (saniyeler)
Taramali PDF -> marker_single (Surya OCR, GPU)

sources/raw/*.pdf (rejected haric) -> cleaned/<slug>/<slug>.md
Zaten donusturulenleri atlar; hata loglanir, kosu devam eder.

Kullanim:
  py marker_runner.py [--limit N] [--redo <slug>]
"""
import argparse, csv, os, shutil, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root()
RAW = ROOT / "sources" / "raw"
CLEAN = ROOT / "cleaned"
LOG = ROOT / "outputs" / "logs" / "marker_run.csv"


def _marker_exe() -> str:
    """marker_single: once venv'in Scripts/bin dizini (sys.executable yani), sonra PATH."""
    bindir = Path(sys.executable).parent
    names = ("marker_single.exe", "marker_single") if os.name == "nt" else ("marker_single",)
    for nm in names:
        cand = bindir / nm
        if cand.exists():
            return str(cand)
    return shutil.which("marker_single") or str(bindir / names[0])


EXE = _marker_exe()
# HF_HOME kovan_paths'ten; TORCH_DEVICE alt surec baslarken kp.device() ile eklenir
# (import aninda torch yuklenmesin diye burada yok).
ENV_EXTRA = {"HF_HOME": str(kp.hf_home()),
             "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
             "HF_HUB_DISABLE_SYMLINKS_WARNING": "1"}


def subprocess_env() -> dict:
    """marker_single icin ortam: os.environ + ENV_EXTRA + TORCH_DEVICE (cuda|cpu)."""
    return {**os.environ, **ENV_EXTRA, "TORCH_DEVICE": kp.device()}

def out_md(pdf: Path) -> Path:
    return CLEAN / pdf.stem / f"{pdf.stem}.md"

def _log_ok(stem: str) -> bool:
    """marker_run.csv'de bu dosya icin basarili (..ok) kayit var mi?"""
    if not LOG.exists():
        return False
    try:
        with open(LOG, newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                if ((row.get("file") or "").strip() == stem
                        and "ok" in (row.get("status") or "").lower()):
                    return True
    except Exception:
        return False
    return False

def done(pdf: Path) -> bool:
    """Bitti say: md mevcut ve bos degil (>0 byte) VEYA log'da ok kaydi var.

    (Eski >5000 byte esigi kisa not/makaleleri her kosuda yeniden isliyordu.)
    """
    md = out_md(pdf)
    try:
        if md.exists() and md.stat().st_size > 0:
            return True
    except OSError:
        pass
    return _log_ok(pdf.stem)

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


# ---------------------------------------------------------------- RAM korumasi (OCR)
# Taranmis PDF OCR'i (marker_single / surya) sayfa sayisiyla buyuyen cok yuksek RAM kullanir:
# 420 sayfalik naval taramasinda ~7-9 GB olculdu (docs/ram_analizi.md). Bellek sikisikken
# baslatmak sureci oldurur; bu yuzden marker oncesi bos RAM kontrol edilir ve yetmezse atlanir.
def _bos_ram_gb():
    """Kullanilabilir (available) RAM, GB. psutil yoksa None."""
    try:
        import psutil
        return psutil.virtual_memory().available / 1073741824.0
    except Exception:
        return None


def _sayfa_sayisi(pdf: Path) -> int:
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(pdf)).pages)
    except Exception:
        return 0


def ocr_ram_gerekli_gb(sayfa: int) -> float:
    """Taranmis PDF OCR icin kaba RAM ihtiyaci (GB): ~1.5 + 0.018*sayfa (420 s. ~ 9.1 GB)."""
    return round(1.5 + 0.018 * max(0, sayfa), 1)


def ram_yeterli(bos_gb, sayfa: int, min_ram_gb=None):
    """(yeterli: bool, gerekli_gb: float). min_ram_gb verilirse taban olarak o kullanilir."""
    gerekli = ocr_ram_gerekli_gb(sayfa)
    if min_ram_gb is not None:
        gerekli = max(gerekli, float(min_ram_gb))
    if bos_gb is None:
        return True, gerekli
    return bos_gb >= gerekli, gerekli


def _ram_guard_acik() -> bool:
    return os.environ.get("KOVAN_MARKER_RAM_GUARD", "1").strip() != "0"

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
        if not args.redo and done(pdf):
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
        if not stat and q < 600 and _ram_guard_acik():
            bos = _bos_ram_gb()
            sayfa = _sayfa_sayisi(pdf)
            min_env = os.environ.get("KOVAN_MARKER_MIN_RAM_GB", "").strip()
            gerek = ocr_ram_gerekli_gb(sayfa)
            if min_env:
                try:
                    gerek = max(gerek, float(min_env))
                except ValueError:
                    pass
            limit = kp.ram_limit_gb()
            if limit is not None and gerek > limit:
                stat = f"limit-yetersiz (gerekli ~{gerek} GB > limit {limit} GB; {sayfa} sayfa OCR)"
            elif bos is not None and bos < gerek:
                stat = f"ram-yetersiz (bos {bos:.1f} GB < gerekli ~{gerek} GB; {sayfa} sayfa OCR)"
            if stat:
                print(f"[{i}/{len(pdfs)}] UYARI: {pdf.stem} atlandi: {stat} "
                      f"(KOVAN_MARKER_RAM_GUARD=0 ile kapatilabilir)", flush=True)
        if not stat:
            print(f"[{i}/{len(pdfs)}] MARKER: {pdf.stem} (kare/sayfa={q:.0f}) ...", flush=True)
            try:
                r = subprocess.run([EXE, str(pdf), "--output_dir", str(CLEAN),
                                    "--output_format", "markdown"],
                                   env=subprocess_env(),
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

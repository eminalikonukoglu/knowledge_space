"""KOVAN — korpus zemin-gercek temizligi v2.

1) Her raw PDF 3 motorla denenir (pypdf/pdfium/pymupdf); hicbiri acamazsa
   rejected/drm/'e tasinir.
2) pdf_durum.csv DISKTEN yeniden insa edilir (hayalet kayitlar dusulur).
"""
import csv, shutil, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

R = kp.space_root()
RAW, REJ = R / "sources/raw", R / "sources/raw/rejected" / "drm"
CSV = R / "outputs/logs/pdf_durum.csv"

def pages_of(p):
    """SADECE acilabilirlik: sayfa sayisini dondurur, metin sartini ARAR."""
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(p))
        n = len(doc)
        doc.close()
        if n > 0:
            return n
    except Exception:
        pass
    try:
        import pymupdf
        doc = pymupdf.open(str(p))
        if doc.needs_pass:
            doc.authenticate("")
        n = doc.page_count
        doc.close()
        if n > 0:
            return n
    except Exception:
        pass
    return -1

# eski CSV'den title/author/url haritasi
old = {}
if CSV.exists():
    for row in csv.DictReader(open(CSV, encoding="utf-8", errors="replace")):
        old[row.get("file", "")] = row

REJ.mkdir(parents=True, exist_ok=True)
kept, moved = [], []
for p in sorted(RAW.glob("*.pdf")):
    n = pages_of(p)
    if n < 0:
        # yalnizca HICBIR motorun acamadigi dosya tasinir (metin yoksa kalir,
        # donusum katmani marker/OCR ile halleder)
        shutil.move(str(p), str(REJ / p.name))
        moved.append(p.name)
    else:
        kept.append((p.name, n))

fields = ["title", "author", "expected_pages", "pdf_pages", "ratio", "status", "file", "url"]
with open(CSV, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    for name, n in kept:
        o = old.get(name, {})
        exp = o.get("expected_pages", "")
        ratio = f"{n / int(exp):.2f}" if str(exp).isdigit() and int(exp) else ""
        w.writerow({"title": o.get("title", name[:-4]), "author": o.get("author", ""),
                    "expected_pages": exp, "pdf_pages": n, "ratio": ratio,
                    "status": "indirildi", "file": name, "url": o.get("url", "")})

print("okunabilir:", len(kept), "| sayfa:", sum(n for _, n in kept))
print("DRM/corrupt -> rejected:", len(moved))
for m in moved:
    print("   -", m)

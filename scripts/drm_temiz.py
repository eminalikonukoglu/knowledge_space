"""KOVAN — DRM'li (EBX) PDF temizligi.

3 ayri kutuphanenin de acamadigi PDF'ler Adobe DRM odunc dosyadir; metin
cikarilamaz. rejected/drm/ altina tasinir, pdf_durum kaydi dusulur.
"""
import csv, shutil, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

R = kp.space_root()
RAW, REJ = R / "sources/raw", R / "sources/raw/rejected" / "drm"
DRMS = ["fundamentals-of-kalman-filtering-a-practical-approach",
        "global-positioning-systems-inertial-navigation-and-integrati",
        "modern-control-systems", "principles-of-helicopter-aerodynamics",
        "strapdown-inertial-navigation-technology", "theory-of-wing-sections",
        "aerodynamics-for-engineering-students", "applied-optimal-estimation",
        "automatic-control-of-aircraft-and-missiles",
        "airplane-stability-and-control-a-history",
        "introduction-to-aircraft-aeroelasticity-and-loads",
        "introduction-to-helicopter-and-tiltrotor-flight-simulation",
        "small-unmanned-aircraft-theory-and-practice",
        "handbook-of-unmanned-aerial-vehicles",
        "unmanned-aircraft-systems-uavs-design-development-and-deployment",
        "designing-unmanned-aircraft-systems-a-comprehensive-approach",
        "small-unmanned-fixed-wing-aircraft-design-a-practical-appro",
        "introduction-to-multicopter-design-and-control",
        "cooperative-path-planning-of-unmanned-aerial-vehicles",
        "estimation-with-applications-to-tracking-and-navigation",
        "stochastic-models-estimation-and-control-volume-1",
        "principles-of-gnss-inertial-and-multisensor-integrated-naviga",
        "probabilistic-robotics", "feedback-systems-an-introduction-for-sci",
        "model-predictive-control-theory-computation-and-design",
        "applied-optimal-control"]

def acilir_mi(p):
    # pypdf metin denemesi
    try:
        from pypdf import PdfReader
        r = PdfReader(str(p))
        _ = len(r.pages)
        t = r.pages[min(3, len(r.pages) - 1)].extract_text() or ""
        if len(t) > 50:
            return True
    except Exception:
        pass
    # pdfium
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(p))
        tp = doc[min(3, len(doc) - 1)].get_textpage()
        ok = len(tp.get_text_range() or "") > 50
        tp.close()
        doc.close()
        if ok:
            return True
    except Exception:
        pass
    # pymupdf
    try:
        import pymupdf
        doc = pymupdf.open(str(p))
        if doc.needs_pass:
            doc.authenticate("")
        ok = len(doc[min(3, doc.page_count - 1)].get_text() or "") > 50
        doc.close()
        if ok:
            return True
    except Exception:
        pass
    return False

REJ.mkdir(parents=True, exist_ok=True)
moved, kept = [], []
for stem in DRMS:
    p = RAW / f"{stem}.pdf"
    if not p.exists():
        continue
    if acilir_mi(p):
        kept.append(stem)
        continue
    shutil.move(str(p), str(REJ / p.name))
    moved.append(stem)
    cd = R / "cleaned" / stem
    if cd.exists():
        shutil.rmtree(cd, ignore_errors=True)

st = R / "outputs/logs/pdf_durum.csv"
rows = list(csv.DictReader(open(st, encoding="utf-8")))
moved_set = {Path(m).name + ".pdf" for m in moved}
rows = [r for r in rows if r.get("file") not in moved_set]
fields = ["title","author","expected_pages","pdf_pages","ratio","status","file","url"]
with open(st, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    [w.writerow(r) for r in rows]
ok = [r for r in rows if r["status"] == "indirildi"]
print("DRM -> rejected:", len(moved))
for m_ in moved:
    print("   -", m_)
print("acilan/kalan:", len(kept))
print("guncel kabul:", len(ok), "| toplam sayfa:",
      sum(int(r["pdf_pages"]) for r in ok if str(r.get("pdf_pages", "")).isdigit()))

"""KOVAN — korpus bütünlük denetimi.

1. SHA256 ile kopya tespiti (aynı dosya farklı başlıklar altında mı?)
2. Her PDF'in ilk 2 sayfa metnini çeker → beklenen başlık/yazar ile benzerlik
3. Yanlış eşleşenleri sources/raw/rejected/ altına taşır, raporu yazar
"""
import hashlib, re, shutil, sys, unicodedata
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root() / "sources"
RAW = ROOT / "raw"
REJ = RAW / "rejected"
LISTE = ROOT / "kitap_listesi.csv"
RAPOR = ROOT.parent / "outputs" / "raporlar" / "korpus_denetim.md"

def sha256(p, buf=1 << 20):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while chunk := f.read(buf):
            h.update(chunk)
    return h.hexdigest()

def norm(s):
    s = unicodedata.normalize("NFKD", s or "").lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s)

def first_text(path, pages=2):
    from pypdf import PdfReader
    r = PdfReader(str(path))
    n = len(r.pages)
    idxs = sorted(set(list(range(min(pages, n))) +
                      [int(n * f) for f in (0.05, 0.25, 0.5, 0.75)] + [n - 1]))
    samples = {}
    for i in idxs:
        try:
            samples[i] = (r.pages[i].extract_text() or "")[:1200]
        except Exception:
            samples[i] = ""
    return " ".join(samples.values()), n, samples

def score(expected, observed):
    e, o = set(norm(expected).split()), set(norm(observed).split())
    return len(e & o) / max(1, len(e))

def main():
    REJ.mkdir(parents=True, exist_ok=True)
    RAPOR.parent.mkdir(parents=True, exist_ok=True)
    rows = {r["title"]: r for r in __import__("csv").DictReader(open(LISTE, encoding="utf-8"))}
    hashes = {}
    results = []
    import time as _t
    now = _t.time()
    for p in sorted(RAW.glob("*.pdf")):
        if now - p.stat().st_mtime < 120:
            results.append((p.name, 0, "HENÜZ-İNİYOR (yeni dosya, atlandı)"))
            continue
        h = sha256(p)
        hashes.setdefault(h, []).append(p.name)
    # kopya grupları
    dup_groups = {h: fs for h, fs in hashes.items() if len(fs) > 1}
    keep_titles = set()
    for h, fs in dup_groups.items():
        # grupta hangi başlık(lar)a hizmet ediyor? hepsi aynı gerçek kitabın
        # kopyasıysa en iyi eşleşeni tut, diğerlerini reddet
        best, best_s = None, -1
        infos = {}
        for fn in fs:
            exp_title = next((t for t in rows if norm(t) == norm(fn[:-4])), fn[:-4])
            try:
                txt, pages, _ = first_text(RAW / fn)
                s = score(exp_title + " " + rows.get(exp_title, {}).get("author", ""), txt)
            except Exception:
                txt, pages, s = "", 0, 0
            infos[fn] = (s, pages, txt[:160])
            if s > best_s:
                best, best_s = fn, s
        for fn in fs:
            if fn == best:
                keep_titles.add(fn[:-4])
            else:
                shutil.move(str(RAW / fn), str(REJ / fn))
                results.append((fn, infos[fn][1], "KOPYA-DUPLIKE → reddedildi"))
    # tekil dosyaların başlık denetimi
    for p in sorted(RAW.glob("*.pdf")):
        t = p.stem
        if t in keep_titles:
            continue
        exp = rows.get(t)
        exp_full = (exp["title"] if exp else t) + " " + (exp["author"] if exp else "")
        try:
            txt, pages, samples = first_text(p)
        except Exception as e:
            results.append((p.name, 0, f"OKUNAMADI {type(e).__name__}"))
            continue
        s = score(exp_full, txt)
        s_max = max((score(exp_full, t) for t in samples.values() if t), default=0.0)
        ratio = pages / max(1, int(exp["approx_pages"]) if exp else 1)
        if s < 0.15 and s_max < 0.20:
            shutil.move(str(p), str(REJ / p.name))
            results.append((p.name, pages, f"YANLIS-ESER (benzerlik {s:.2f}/{s_max:.2f}, {pages} sayfa) → reddedildi"))
        else:
            results.append((p.name, pages, f"OK (benzerlik {s:.2f}/{s_max:.2f}, oran {ratio:.2f})"))
    lines = ["# Korpus Bütünlük Denetimi", "",
             f"Toplam dosya: {len(list(RAW.glob('*.pdf')))} · Kopya grubu: {len(dup_groups)} · Reddedilen: {len(list(REJ.glob('*.pdf')))}", "",
             "| Dosya | Sayfa | Karar |", "|---|---|---|"]
    lines += [f"| {f} | {pg} | {d} |" for f, pg, d in results]
    RAPOR.write_text("\n".join(lines), encoding="utf-8")
    print(f"rapor: {RAPOR}")
    for f, pg, d in results:
        print(f"  {f[:52]:54s} {pg:6d}  {d}")

if __name__ == "__main__":
    main()

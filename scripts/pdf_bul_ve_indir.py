"""KOVAN — aero-control PDF toplama hattı (Faz 1 öncesi korpus fabrikası).

Ne yapar:
 1. sources/kitap_listesi.csv'deki her kitap için web araması (PDF hedefli)
 2. Aday PDF'leri indirir (magic-byte doğrulaması: %PDF)
 3. Sayfa sayısını beklenen sayfa sayısıyla kıyaslar (oran < %55 ise eler)
 4. Geçenleri sources/raw/ klasörüne kaydeder (tek klasör, raw data)
 5. outputs/raporlar/pdf_toplama_raporu.md + toplam sayfa raporunu yazar

Kullanım:
  py pdf_bul_ve_indir.py --limit 3      # duman testi (3 kitap)
  py pdf_bul_ve_indir.py                # tam koşu (kaldığı yerden devam eder)
"""
import argparse, csv, io, json, os, re, sys, time, urllib.parse, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

# KOVAN_AERO_ROOT (eski ad) verilirse o, yoksa kovan_paths.space_root()
ROOT = (Path(os.environ["KOVAN_AERO_ROOT"]).expanduser()
        if os.environ.get("KOVAN_AERO_ROOT") else kp.space_root())
RAW = ROOT / "sources" / "raw"
OUT = ROOT / "outputs"
REPORT = OUT / "raporlar" / "pdf_toplama_raporu.md"
STATE = OUT / "logs" / "pdf_durum.csv"
CSV_IN = ROOT / "sources" / "kitap_listesi.csv"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
      "Accept": "application/pdf,*/*", "Accept-Language": "en-US,en;q=0.9,tr;q=0.8",
      "Referer": "https://www.google.com/"}
MIN_RATIO = 0.55          # pdf sayfalar / beklenen sayfa alt limiti
PER_TITLE_CANDIDATES = 10  # eser başına denenmek üzere en fazla aday

def fetch(url, timeout=25, max_bytes=250_000_000):
    if " " in url:  # archive.org item adlarındaki boşluklar InvalidURL üretir
        url = url.replace(" ", "%20")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(max_bytes)
    return data

def search_links(query):
    q = urllib.parse.quote_plus(query)
    attempts = [
        f"https://r.jina.ai/https://lite.duckduckgo.com/lite/?q={q}",   # ana yol
        f"https://lite.duckduckgo.com/lite/?q={q}",                      # doğrudan
        f"https://html.duckduckgo.com/html/?q={q}",
        f"https://www.bing.com/search?q={q}&format=rss",
    ]
    for url in attempts:
        try:
            html = fetch(url).decode("utf-8", "ignore")
        except Exception:
            continue
        links = _extract(html)
        if links:
            return links
    return []

def archive_candidates(title, author=""):
    """archive.org resmi API: arama -> metadata -> .pdf dosya listesi."""
    q = urllib.parse.quote(f'"{title}" AND mediatype:texts')
    try:
        u = f"https://archive.org/advancedsearch.php?q={q}&fl%5B%5D=identifier&rows=6&output=json"
        docs = json.loads(fetch(u).decode("utf-8", "ignore"))["response"]["docs"]
    except Exception:
        return []
    out = []
    for d in docs:
        ident = d.get("identifier", "")
        if not ident:
            continue
        try:
            meta = json.loads(fetch(f"https://archive.org/metadata/{ident}").decode("utf-8", "ignore"))
        except Exception:
            continue
        for f in meta.get("files", []):
            nm = f.get("name", "")
            if nm.lower().endswith(".pdf") and not nm.lower().endswith("_djvu.txt"):
                out.append(f"https://archive.org/download/{ident}/{urllib.parse.quote(nm)}")
    return out

SKIP_DOMAINS = ("duckduckgo.com", "bing.com", "r.jina.ai", "jina.ai", "google.com", "mojeek")

def _extract(text):
    """Markdown + HTML + RSS karışık: tüm URL'leri topla, uddg çözer, .pdf filtreler."""
    raw = [m.group(1) for m in re.finditer(r'(https?://[^\s"\'<>()\]\]]+)', text)]
    out = []
    for u in raw:
        if "uddg=" in u:
            try:
                qq = urllib.parse.parse_qs(urllib.parse.urlparse(u).query)
                u = qq.get("uddg", [u])[0]
            except Exception:
                pass
        u = urllib.parse.unquote(u)
        low = u.lower()
        if ".pdf" not in low:
            continue
        if any(d in low for d in SKIP_DOMAINS):
            continue
        out.append(u)
    seen = set()
    return [u for u in out if not (u in seen or seen.add(u))]

def pdf_pages(data):
    """Hızlı sayfa sayımı: /Type /Page bulutu + pypdf varsa doğrusu."""
    try:
        from pypdf import PdfReader
        return len(PdfReader(io.BytesIO(data)).pages)
    except Exception:
        return max(len(re.findall(rb"/Type\s*/Page[^s]", data)), len(re.findall(rb"/Type /Page\b", data))) or None

def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]

def load_state():
    done = {}
    if STATE.exists():
        with open(STATE, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                done[row["title"]] = row
    return done

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--retry-failed", action="store_true",
                    help="durum dosyasındaki başarısızları 3 sorgu varyantıyla yeniden dene")
    ap.add_argument("--archive", action="store_true",
                    help="archive.org resmi API'sinden aday topla (deterministik)")
    args = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    (OUT / "raporlar").mkdir(parents=True, exist_ok=True)
    (OUT / "logs").mkdir(parents=True, exist_ok=True)
    state = load_state()
    if args.retry_failed:
        rows = [dict(title=k, author=v.get("author", ""),
                     approx_pages=v.get("expected_pages", "0"))
                for k, v in state.items() if v.get("status") != "indirildi"]
    else:
        rows = list(csv.DictReader(open(CSV_IN, encoding="utf-8")))
        if args.limit:
            rows = rows[: args.limit]
    fields = ["title", "author", "expected_pages", "pdf_pages", "ratio", "status", "file", "url"]
    new = False
    try:
        stf = open(STATE, "a", newline="", encoding="utf-8")
        wr = csv.DictWriter(stf, fieldnames=fields)
        if not state:
            wr.writeheader()
    except OSError:
        stf = None
    for i, r in enumerate(rows, 1):
        title = r["title"].strip()
        expected = int(r["approx_pages"])
        if title in state and not args.retry_failed:
            continue
        print(f"[{i}/{len(rows)}] {title}")
        if args.retry_failed:
            queries = [f'{title} {r["author"].split(";")[0]} filetype:pdf',
                       f'{title} archive.org filetype:pdf',
                       f'{title} textbook pdf']
        else:
            queries = [f'{title} {r["author"].split(";")[0]} filetype:pdf',
                       f'"{title}" filetype:pdf']
        cands = []
        if args.archive:
            cands.extend(archive_candidates(title, r.get("author", "")))
        else:
            for q in queries:
                cands.extend(search_links(q))
        # sıra koruyarak tekilleştir
        seen = set()
        cands = [u for u in cands if not (u in seen or seen.add(u))]
        cands = cands[:PER_TITLE_CANDIDATES]
        kept = None
        for url in cands:
            try:
                data = fetch(url)
                if not data.startswith(b"%PDF"):
                    print(f"  - pdf değil: {url[:80]}")
                    continue
                pages = pdf_pages(data)
                ratio = round(pages / expected, 2) if pages else None
                ok = pages and ratio >= MIN_RATIO
                print(f"  - {pages} sayfa (beklenen {expected}, oran {ratio}) {'KABUL' if ok else 'ELendi'}")
                if ok:
                    fp = RAW / f"{slugify(title)}.pdf"
                    fp.write_bytes(data)
                    kept = (fp.name, url, pages, ratio)
                    break
            except Exception as e:
                print(f"  - hata {url[:80]}: {type(e).__name__}")
        row = {"title": title, "author": r["author"], "expected_pages": expected,
               "pdf_pages": kept[2] if kept else "", "ratio": kept[3] if kept else "",
               "status": "indirildi" if kept else ("aday-yok" if not cands else "elendi"),
               "file": kept[0] if kept else "", "url": kept[1] if kept else ""}
        if stf:
            wr.writerow(row); stf.flush()
        state[title] = row
        new = True
        time.sleep(1.5)  # aramalar arasında nazik bekleme
    if stf:
        stf.close()
    # rapor
    all_rows = load_state()
    kept_rows = [v for v in all_rows.values() if v.get("status") == "indirildi"]
    total = sum(int(v["pdf_pages"]) for v in kept_rows if str(v.get("pdf_pages", "")).isdigit())
    lines = ["# aero-control PDF Toplama Raporu", f"Tarih: {time.strftime('%Y-%m-%d %H:%M')}", "",
             f"Aranan: {len(all_rows)} · İndirilen (geçerli): {len(kept_rows)}",
             f"**TOPLAM SAYFA (indirilenler): {total}**", "",
             "| Eser | Beklenen | PDF | Oran | Durum |", "|---|---|---|---|---|"]
    lines += [f"| {v['title'][:60]} | {v['expected_pages']} | {v['pdf_pages']} | {v['ratio']} | {v['status']} |"
              for v in all_rows.values()]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nRAPOR: {REPORT}\nTOPLAM SAYFA: {total} (geçerli PDF: {len(kept_rows)})")

if __name__ == "__main__":
    main()

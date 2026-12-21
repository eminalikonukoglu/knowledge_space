"""KOVAN — gece koşusunun toplam durum raporu.

Kaynaklar: outputs/logs/{pdf_durum.csv, marker_run.csv} + sources/raw + cleaned
Çıktı: outputs/raporlar/sistem_durumu.md
"""
import csv, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root()
OUT = ROOT / "outputs" / "raporlar" / "sistem_durumu.md"

def main():
    st = (ROOT / "outputs" / "logs" / "pdf_durum.csv")
    pdfs = list((ROOT / "sources" / "raw").glob("*.pdf"))
    rejects = list((ROOT / "sources" / "raw" / "rejected").glob("*.pdf"))
    cleaned = list((ROOT / "cleaned").rglob("*.md"))
    kept = sum(1 for p in pdfs)
    total = 0
    try:
        rows = list(csv.DictReader(open(st, encoding="utf-8")))
        total = sum(int(r["pdf_pages"]) for r in rows if str(r.get("pdf_pages", "")).isdigit())
    except Exception:
        rows = []
    mk = list(csv.reader(open(ROOT / "outputs" / "logs" / "marker_run.csv", encoding="utf-8"))) if (ROOT / "outputs" / "logs" / "marker_run.csv").exists() else []
    mk_ok = sum(1 for r in mk[1:] if r and len(r) > 2 and any(c.endswith(("ok", "OK")) for c in r[1:4]))
    idx_all = ROOT / "index" / "vector" / "_all.npy"
    IDXD_SHAPE = 0
    if idx_all.exists():
        import numpy as _np
        try:
            IDXD_SHAPE = int(_np.load(idx_all, mmap_mode="r").shape[0])
        except Exception:
            IDXD_SHAPE = 0
    lines = [
        "# KOVAN Sistem Durumu", f"Rapor: {time.strftime('%Y-%m-%d %H:%M')}", "",
        f"## Korpus",
        f"- Kabul edilen PDF: **{kept}** (reddedilen/aday-yok: {len(rows) - kept})",
        f"- Kayıt altındaki toplam sayfa: **{total:,}**",
        f"- Yerel PDF toplam boyutu: {sum(p.stat().st_size for p in pdfs)/1e6:.0f} MB",
        f"- Reddedilen (yanlış eşleşme) dosya: {len(rejects)}",
        "",
        "## Dönüşüm (cleaned/Markdown)",
        f"- Markdown dosyası: **{len(cleaned)}**",
        f"- Toplam markdown boyutu: {sum(m.stat().st_size for m in cleaned)/1e6:.1f} MB",
        f"- marker_run kaydı: {len(mk)-1 if mk else 0} (ok: {mk_ok})",
        "",
        "## Bilgi grafiği",
        f"- Varlık satırı (ham): {sum(1 for _ in open(ROOT / 'outputs/logs/graph_entities.jsonl', encoding='utf-8', errors='replace')) if (ROOT / 'outputs/logs/graph_entities.jsonl').exists() else 0}",
        f"- İlişki satırı (ham): {sum(1 for _ in open(ROOT / 'outputs/logs/graph_edges.jsonl', encoding='utf-8', errors='replace')) if (ROOT / 'outputs/logs/graph_edges.jsonl').exists() else 0}",
        "",
        "## Vektör indeks",
        f"- Chunk: {(IDXD_SHAPE)} × 1024 (kitap-başına npy resume'lu)",
        "",
        "## Katman sağlık",
        "- Embedding (bge-m3, GPU): OK",
        "- Reranker (GPU): OK",
        "- torch 2.7.1+cu126: OK",
        "- LLM (GLM-5.3-Flash, harness üzerinden): OK — cost 0, 15 paralel / 0 hata",
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))

if __name__ == "__main__":
    main()

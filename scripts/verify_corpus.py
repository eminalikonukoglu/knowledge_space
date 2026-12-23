"""KOVAN — korpus kimlik denetimi (H1).

1. SHA256 ile kopya tespiti (aynı dosya farklı başlıklar altında mı?)
2. Her dosyanın ilk N sayfasını çıkar → beklenen başlık/yazar ile `kimlik.kimlik_karari`:
   "dogrulandi" | "reddedildi" | "insan-baksin" (şüpheli dosya otomatik kabul edilmez).
3. Yalnız "reddedildi" kararı verilen dosyalar `sources/raw/rejected/` altına taşınır,
   rapor `outputs/raporlar/korpus_denetim.md` dosyasına yazılır.

Eski hata (H1): dosya adı (slug) ile kitap listesi başlığı farklı biçimde olduğundan
`rows.get(t)` hiç eşleşmiyor, yazar hiç karşılaştırılmıyor ve tek kelime / %15
benzerlik yeterli sayılıyordu. Artık iki taraf da `kimlik.norm` ile aynı biçime
çevrilir; başlık tam ya da ayırt edici kelimelerin ≥%80'i VE yazar soyadı gerekir.

Kullanım:
  python scripts/verify_corpus.py [--kuru] [--kaynak pdf|md] [--sayfa N] [--petek DIR] [--rapor MD]

  --kuru       : salt okuma; hiçbir dosya taşınmaz, rapor yazılmaz (yalnız ekrana basar)
  --kaynak auto: cleaned/<slug>/<slug>.md varsa onun ilk sayfaları (OCR görmüş metin), yoksa PDF
                 (varsayılan; Ajan 2'nin yeni ham PDF'leri için PDF yolu kullanılır)
  --kaynak md  : yalnız cleaned md (hızlı; taşıma yapmaz)
  --kaynak pdf : yalnız ham PDF ilk sayfaları (pypdf; metin katmanı olmayan taranmış PDF'ler boş görünür)
  --sayfa N    : ilk N sayfa (varsayılan 5)
"""
import argparse
import csv
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp
import kimlik as km

ROOT = kp.space_root() / "sources"
RAW = ROOT / "raw"
REJ = RAW / "rejected"
LISTE = ROOT / "kitap_listesi.csv"
RAPOR = ROOT.parent / "outputs" / "raporlar" / "korpus_denetim.md"

_KARAR_SIRA = {"dogrulandi": 2, "insan-baksin": 1, "reddedildi": 0}


def sha256(p, buf=1 << 20):
    """Dosyanın SHA-256 özeti (geriye uyum için eski ad)."""
    return km.sha256_file(p, buf)


def norm(s):
    """Geriye uyum: `kimlik.norm`."""
    return km.norm(s)


def first_text(path, pages=5):
    """İlk `pages` sayfanın birleşik metni (eski ad; PDF veya md yolu)."""
    return km.ilk_sayfalar(path, pages)


def score(expected, observed):
    """Eski yardımcı: beklenen kelimelerin gözlenen metinde geçme oranı."""
    e, o = set(norm(expected).split()), set(norm(observed).split())
    return len(e & o) / max(1, len(e))


def _liste_oku(liste_yolu):
    """kitap_listesi.csv → ({norm(title): satır}, {slug: satır})."""
    by_title, by_slug = {}, {}
    p = Path(liste_yolu)
    if not p.is_file():
        return by_title, by_slug
    with open(p, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            t = (r.get("title") or "").strip()
            if not t:
                continue
            r = {k: (v or "").strip() for k, v in r.items()}
            by_title[km.norm(t)] = r
            by_slug.setdefault(km.slugify(t), r)
    return by_title, by_slug


def _pdf_durum_oku(yol):
    """outputs/logs/pdf_durum.csv varsa {slug: satır} (indirme kaydı: başlık, yazar, url)."""
    out = {}
    p = Path(yol)
    if not p.is_file():
        return out
    with open(p, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            fn = (r.get("file") or "").strip()
            if fn:
                out[Path(fn).stem] = {k: (v or "").strip() for k, v in r.items()}
    return out


def beklenen_bul(slug, by_title, by_slug, pdf_rows=None):
    """Slug'a karşılık gelen beklenen (title, author) satırını bul.

    Sıra: kitap_listesi.csv (norm başlık eşleşmesi / slugify eşleşmesi) → pdf_durum.csv →
    slug'ın kendisi (başlık = tireler boşluk, yazar yok)."""
    r = by_title.get(km.norm(slug)) or by_slug.get(km.slugify(slug))
    if r:
        return {"title": r.get("title", ""), "author": r.get("author", ""),
                "approx_pages": r.get("approx_pages", ""), "kaynak": "kitap_listesi"}
    if pdf_rows and slug in pdf_rows:
        r = pdf_rows[slug]
        return {"title": r.get("title", ""), "author": r.get("author", ""),
                "approx_pages": r.get("pdf_pages", ""), "kaynak": "pdf_durum"}
    return {"title": slug.replace("-", " "), "author": "", "approx_pages": "", "kaynak": "slug"}


def _detay_metni(d):
    """Karar gerekçesini kısa metne çevir."""
    if d["baslik_tam"]:
        b = "başlık tam"
    else:
        b = f"ayırt {len(d['ayirt_bulunan'])}/{len(d['ayirt'])} ({d['oran']:.2f})"
    y = ("yazar: " + ", ".join(d["bulunan_soyadlar"])) if d["yazar_var"] else "yazar yok"
    return f"{b}, {y}"


def _karar_metni(karar, d, sayfa, oran=None):
    ek = f", sayfa oranı {oran:.2f}" if oran is not None else ""
    if karar == "dogrulandi":
        return f"OK — dogrulandi ({_detay_metni(d)}; {sayfa} s.{ek})"
    if karar == "insan-baksin":
        return f"INSAN-BAKSIN ({_detay_metni(d)}; {sayfa} s.{ek})"
    return f"YANLIS-ESER — reddedildi ({_detay_metni(d)}; {sayfa} s.{ek})"


def _tekil_hedef(hedef: Path) -> Path:
    """rejected/ içinde aynı ad varsa çakışmadan yeni ad üret."""
    if not hedef.exists():
        return hedef
    i = 2
    while True:
        yeni = hedef.with_name(f"{hedef.stem}__{i}{hedef.suffix}")
        if not yeni.exists():
            return yeni
        i += 1


def _sayfa_sayisi(kaynak, mod):
    """PDF veya md için toplam sayfa sayısı."""
    if mod == "md":
        try:
            t = Path(kaynak).read_text(encoding="utf-8", errors="replace")
            return len(km._SAYFA_RE.findall(t)) or 1
        except Exception:
            return 0
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(kaynak)).pages)
    except Exception:
        return 0


def denetle(space=None, kuru=False, kaynak="auto", sayfa=5, log=print):
    """Korpus kimlik denetimini çalıştırır; özet sözlüğü döndürür.

    kuru=True ise hiçbir dosya taşınmaz ve rapor yazılmaz. kaynak="auto" ise
    cleaned/<slug>/<slug>.md varsa ondan (OCR görmüş metin), yoksa ham PDF'ten okunur;
    kaynak="md" ise yalnız cleaned md okunur ve taşıma yapılmaz."""
    space = Path(space) if space is not None else kp.space_root()
    sources = space / "sources"
    raw = sources / "raw"
    rej = raw / "rejected"
    liste = sources / "kitap_listesi.csv"
    rapor = space / "outputs" / "raporlar" / "korpus_denetim.md"
    pdf_rows = _pdf_durum_oku(space / "outputs" / "logs" / "pdf_durum.csv")
    by_title, by_slug = _liste_oku(liste)

    tasima_yap = (not kuru) and (kaynak != "md")
    if tasima_yap:
        rej.mkdir(parents=True, exist_ok=True)
        rapor.parent.mkdir(parents=True, exist_ok=True)

    # Girdiler: (slug, dosya yolu, okuma_modu)
    girisler = []
    cdir = space / "cleaned"
    if kaynak == "md":
        if cdir.is_dir():
            for d in sorted(cdir.iterdir()):
                if d.is_dir():
                    md = d / f"{d.name}.md"
                    if md.is_file():
                        girisler.append((d.name, md, "md"))
    elif kaynak == "pdf":
        if raw.is_dir():
            for p in sorted(raw.glob("*.pdf")):
                girisler.append((p.stem, p, "pdf"))
    else:  # auto: cleaned md varsa md, yoksa ham PDF (yeni eser / henüz işlenmemiş)
        if raw.is_dir():
            for p in sorted(raw.glob("*.pdf")):
                slug = p.stem
                md = cdir / slug / f"{slug}.md"
                if md.is_file():
                    girisler.append((slug, md, "md"))
                else:
                    girisler.append((slug, p, "pdf"))
        if cdir.is_dir():
            raw_adlari = {sl for sl, _p, _m in girisler}
            for d in sorted(cdir.iterdir()):
                if d.is_dir() and d.name not in raw_adlari:
                    md = d / f"{d.name}.md"
                    if md.is_file():
                        girisler.append((d.name, md, "md"))

    sonuclar = []      # (dosya, sayfa, karar_metni, slug, karar)
    infos = {}         # slug -> {...}
    hashes = {}
    now = time.time()

    # 1) SHA256 + kopya grupları (ham PDF'i olanlar)
    for slug, p, mod in girisler:
        if mod == "pdf" and now - p.stat().st_mtime < 120 and p.suffix.lower() == ".pdf" \
                and (raw / p.name).exists():
            sonuclar.append((p.name, 0, "HENÜZ-İNİYOR (yeni dosya, atlandı)", slug, "atlandi"))
            continue
        bekl = beklenen_bul(slug, by_title, by_slug, pdf_rows)
        try:
            txt = km.ilk_sayfalar(p, sayfa)
            sayfa_n = _sayfa_sayisi(p, mod)
        except Exception as e:
            sonuclar.append((p.name, 0, f"OKUNAMADI {type(e).__name__}", slug, "okunamadi"))
            continue
        d = km.kimlik_karari_detay(bekl["title"], bekl["author"], txt)
        try:
            approx = int(float(bekl.get("approx_pages") or 0))
        except Exception:
            approx = 0
        oran = (sayfa_n / approx) if approx > 0 and sayfa_n > 0 and mod == "pdf" else None
        # görünen dosya adı: ham PDF varsa onun adı, yoksa md adı
        pdf_yol = raw / f"{slug}.pdf"
        dosya_adi = pdf_yol.name if pdf_yol.is_file() else p.name
        infos[slug] = {"dosya": dosya_adi, "path": pdf_yol if pdf_yol.is_file() else p,
                       "md_path": p if mod == "md" else None, "mod": mod,
                       "pages": sayfa_n, "d": d, "karar": d["karar"], "beklenen": bekl, "oran": oran}
        if pdf_yol.is_file():
            hashes.setdefault(km.sha256_file(pdf_yol), []).append(slug)

    # 2) Kopya grupları: en iyi eşleşen kalır, diğerleri reddedilir
    dup_groups = {h: fs for h, fs in hashes.items() if len(fs) > 1}
    kopya_reddedilen = set()
    for h, fs in dup_groups.items():
        def _puan(sl):
            i = infos[sl]
            return (_KARAR_SIRA.get(i["karar"], 0), i["d"]["oran"], i["oran"] or 0)
        best = max(fs, key=_puan)
        for sl in fs:
            if sl == best:
                continue
            kopya_reddedilen.add(sl)
            i = infos[sl]
            hedef = _tekil_hedef(rej / i["dosya"])
            if tasima_yap:
                try:
                    shutil.move(str(i["path"]), str(hedef))
                except Exception:
                    pass
            i["karar"] = "reddedildi"
            i["kopya"] = True
            sonuclar.append((i["dosya"], i["pages"],
                             f"KOPYA-DUPLIKE → reddedildi (en iyi: {infos[best]['dosya']})", sl, "reddedildi"))

    # 3) Tekil dosyaların kararı
    for slug, _p, _mod in girisler:
        i = infos.get(slug)
        if i is None or slug in kopya_reddedilen:
            continue
        karar = i["karar"]
        msg = _karar_metni(karar, i["d"], i["pages"], i["oran"])
        if karar == "reddedildi":
            hedef = _tekil_hedef(rej / i["dosya"])
            if tasima_yap:
                try:
                    shutil.move(str(i["path"]), str(hedef))
                    msg = msg.replace("reddedildi (", "reddedildi → rejected/ (", 1)
                except Exception as e:
                    msg += f" [TAŞINAMADI: {type(e).__name__}]"
            else:
                msg += " [taşınmadı: kuru/md]"
        sonuclar.append((i["dosya"], i["pages"], msg, slug, karar))

    # 4) Rapor + ekran
    sayim = {"dogrulandi": 0, "insan-baksin": 0, "reddedildi": 0}
    for _f, _p, _m, _sl, k in sonuclar:
        if k in sayim:
            sayim[k] += 1
    kalan_pdf = len(list(raw.glob("*.pdf"))) if raw.is_dir() else 0
    red_pdf = len(list(rej.glob("*.pdf"))) if rej.is_dir() else 0
    satirlar = ["# Korpus Bütünlük Denetimi", "",
                f"Toplam dosya: {kalan_pdf} · Kopya grubu: {len(dup_groups)} · Reddedilen: {red_pdf}"
                f" · Dogrulandi: {sayim['dogrulandi']} · Insan baksin: {sayim['insan-baksin']}"
                f" · Reddedilmeli: {sayim['reddedildi']} · Kaynak: {kaynak} · Ilk {sayfa} sayfa", "",
                "| Dosya | Sayfa | Karar |", "|---|---|---|"]
    satirlar += [f"| {f} | {pg} | {d} |" for f, pg, d, _sl, _k in sonuclar]
    if tasima_yap:
        rapor.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
        log(f"rapor: {rapor}")
    elif kuru:
        log("(kuru çalışma: dosya taşınmadı, rapor yazılmadı)")
    for f, pg, d, _sl, _k in sonuclar:
        log(f"  {f[:52]:54s} {pg:6d}  {d}")
    return {"sayim": sayim, "kopya_grubu": len(dup_groups), "sonuclar": sonuclar,
            "toplam": kalan_pdf, "reddedilen": red_pdf, "kuru": kuru, "kaynak": kaynak}


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="verify_corpus.py",
        description="KOVAN korpus kimlik denetimi (H1): SHA256 kopya + ilk sayfalarda başlık/yazar.")
    ap.add_argument("--kuru", action="store_true",
                    help="salt okuma: hiçbir dosyayı taşıma, rapor yazma (ekrana bas)")
    ap.add_argument("--kaynak", choices=("auto", "pdf", "md"), default="auto",
                    help="ilk sayfalar nereden okunsun: auto (cleaned md varsa md, yoksa PDF; varsayılan), pdf, md")
    ap.add_argument("--sayfa", type=int, default=5, help="ilk N sayfa (varsayılan 5)")
    ap.add_argument("--petek", default=None, help="petek kökü (varsayılan kovan_paths.space_root())")
    ap.add_argument("--rapor", default=None, help="rapor yolu (yalnız --kuru değilken; isteğe bağlı)")
    a = ap.parse_args(argv)
    space = Path(a.petek) if a.petek else None
    ozet = denetle(space=space, kuru=a.kuru, kaynak=a.kaynak, sayfa=a.sayfa)
    if a.rapor and not a.kuru:
        space = space or kp.space_root()
        Path(a.rapor).parent.mkdir(parents=True, exist_ok=True)
        Path(a.rapor).write_text("\n".join(
            ["# Korpus Bütünlük Denetimi", "", "| Dosya | Sayfa | Karar |", "|---|---|---|"] +
            [f"| {f} | {pg} | {d} |" for f, pg, d, _sl, _k in ozet["sonuclar"]]) + "\n",
            encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

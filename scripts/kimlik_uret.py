#!/usr/bin/env python3
"""KOVAN — `kimlikler.json` üretir (H1 / Ajan 1).

Peteğin `cleaned/`, `sources/raw/`, `sources/kitap_listesi.csv`, `sources/manifest.yaml`,
`eval/questions.yaml` (dolaylı) ve `outputs/logs/pdf_durum.csv` verisinden her eser için
tek bir kimlik kaydı çıkarır:

  {"eserler": {"<slug>": {"slug", "baslik", "yazar", "yil", "surum", "sha256",
                           "kaynak_adresi", "kullanim", "kanit_sayfa", "durum"}},
   "ayrilan": {"<eski_slug>": "<gerekce>"}, "surum": 1, "uretildi": "..."}

- 21 yanlış etiketli eser + `dynamics-of-atmospheric-flight` için gerçek başlık/yazar/yıl
  gömülü karar tablosundan (`kimlik.KARAR_TABLOSU`) veya `--karar-tablosu` CSV'sinden gelir;
  adını düzelt kararlarında kayıt **yeni slug** ile yazılır, `ayir` kararlarında eski slug
  korunur ve `durum="reddedildi"` olur (gerçek kimliği doğrulanmış olsa bile korpustan ayrılır).
- Diğer eserlerde başlık/yazar/yıl `sources/kitap_listesi.csv` → `sources/manifest.yaml` →
  `outputs/logs/pdf_durum.csv` → cleaned md ilk sayfası sırasıyla bulunur.
- `durum` = `kimlik.kimlik_karari(baslik, yazar, ilk sayfalar)` sonucu
  ("dogrulandi" | "reddedildi" | "insan-baksin").
- `kullanim`: **bilgi amaçlı lisans/kullanım etiketi** (D27, 29 Ara 2026 — "Her Şeyi Çek"):
  hiçbir aşamada (indirme/işleme/graf/kart/paket/cevap) engel değildir; kapsam kararı `kapsam`
  parametresinden gelir (`tum` varsayılan; `acik` isteğe bağlı — `docs/lisans_bilgi_karari.md`).
  Eski korpus eserlerinde "mevcut"; `--kosul-tablosu` CSV/JSON'u ile her slug için
  "acik" | "kisisel" | "belirsiz" | "mevcut" verilebilir (plan Koşul sütunu:
  NASA/FAA/CC BY → acik, Kişisel → kisisel, Belirsiz → belirsiz; `kimlik.kullanim_normalize`).
  Künyesi tanınmayan yeni bir slug ve koşul satırı yoksa güvenli varsayılan "belirsiz"dir.
  `--kosul-tablosu` yalnız etiketi günceller (indirme/işleme/paket davranışını değiştirmez).
- `kanit_sayfa`: ilk `--sayfa` (varsayılan 5) sayfada başlık/yazarın geçtiği sayfa no.

Kullanım:
  python scripts/kimlik_uret.py <petek> --cikti <petek>/kimlikler.json
         [--karar-tablosu <karar.csv>] [--kosul-tablosu <kosul.csv>] [--sayfa 5] [--kuru]

  --kuru : hesapla ve özet bas; çıktı dosyasını yazma.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kimlik as km

KIMLIKLER_SURUM = 1

# Özgün 90 eserden, kitap_listesi.csv / manifest.yaml / pdf_durum.csv kaydı olmayan
# (ham PDF'si de bulunmayan veya adı slug ile aynı olan) eserlerin künyesi; kendi ilk
# sayfalarından okundu (fiber: s.3 künye, kategori: s.2, rugh: s.2, JPACC: s.1,
# optimal-estimation-frank-lewis: s.2). `kullanim` bu eserlerde de "mevcut" sayılır
# (etiket bilgi amaçlıdır — D27; indirme/işleme/paket/cevap engeli değildir).
ESKI_EK_BILGI = {
    "fiber-reinforced-composites-mallick": {
        "baslik": "Fiber-Reinforced Composites: Materials, Manufacturing, and Design",
        "yazar": "P.K. Mallick", "yil": 2007, "surum": "3. baskı",
    },
    "countering-unmanned-aircraft-systems": {
        "baslik": "A Comprehensive Approach to Countering Unmanned Aircraft Systems",
        "yazar": "Joint Air Power Competence Centre", "yil": None, "surum": None,
    },
    "category-theory-for-the-sciences": {
        "baslik": "Category Theory for the Sciences",
        "yazar": "David I. Spivak", "yil": 2014, "surum": None,
    },
    "linear-system-theory-rugh": {
        "baslik": "Linear System Theory",
        "yazar": "Wilson J. Rugh", "yil": 1996, "surum": "2. baskı",
    },
    "optimal-estimation-frank-lewis": {
        "baslik": "Optimal Estimation: With an Introduction to Stochastic Control Theory",
        "yazar": "Frank L. Lewis", "yil": 1986, "surum": None,
    },
}

_EDISYON_SATIRI = re.compile(
    r"^(?:first|second|third|fourth|fifth|sixth|seventh|eighth|1st|2nd|3rd|4th|5th|6th|7th|8th|\d+\.?)"
    r"\s*(?:edition|ed\.?|bask[ıi]s[ıi]?)$", re.IGNORECASE)


# --------------------------------------------------------------------------- #
# Kaynak yardımcıları
# --------------------------------------------------------------------------- #
def _kitap_listesi(space: Path):
    by_title, by_slug = {}, {}
    p = space / "sources" / "kitap_listesi.csv"
    if p.is_file():
        with open(p, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                t = (r.get("title") or "").strip()
                if not t:
                    continue
                r = {k: (v or "").strip() for k, v in r.items()}
                by_title[km.norm(t)] = r
                by_slug.setdefault(km.slugify(t), r)
    return by_title, by_slug


def _manifest_yaml(space: Path) -> dict:
    """sources/manifest.yaml → {file_stem: satır} (yalnız sözlük satırları)."""
    out = {}
    p = space / "sources" / "manifest.yaml"
    if not p.is_file():
        return out
    try:
        import yaml
        veri = yaml.safe_load(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return out
    if isinstance(veri, dict):
        veri = veri.get("kitaplar") or veri.get("eserler") or veri.get("books") or []
    if not isinstance(veri, list):
        return out
    for r in veri:
        if not isinstance(r, dict):
            continue
        fn = str(r.get("file") or "").strip()
        if fn:
            out[Path(fn).stem] = r
    return out


def _pdf_durum(space: Path) -> dict:
    """outputs/logs/pdf_durum.csv → {slug: {title, author, url, ...}}."""
    out = {}
    p = space / "outputs" / "logs" / "pdf_durum.csv"
    if not p.is_file():
        return out
    with open(p, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            fn = (r.get("file") or "").strip()
            if fn:
                out[Path(fn).stem] = {k: (v or "").strip() for k, v in r.items()}
    return out


def _kosul_tablosu_oku(path):
    """Koşul tablosu: CSV (sütunlar: slug, kullanim|kosul, kaynak_adresi, baslik, yazar,
    yil, surum) veya JSON (sözlük slug→satır ya da liste). {slug: satır} döndürür."""
    if not path:
        return {}
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"koşul tablosu yok: {p}")
    out = {}
    if p.suffix.lower() in (".json", ".yaml", ".yml"):
        if p.suffix.lower() == ".json":
            veri = json.loads(p.read_text(encoding="utf-8"))
        else:
            import yaml
            veri = yaml.safe_load(p.read_text(encoding="utf-8"))
        if isinstance(veri, dict):
            for k, v in veri.items():
                if isinstance(v, dict):
                    out[str(k)] = v
                elif isinstance(v, str):
                    out[str(k)] = {"kullanim": v}
        elif isinstance(veri, list):
            for r in veri:
                if isinstance(r, dict) and (r.get("slug") or r.get("eski_slug")):
                    out[str(r.get("slug") or r.get("eski_slug"))] = r
        return out
    with open(p, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            sl = (r.get("slug") or r.get("eski_slug") or "").strip()
            if sl:
                out[sl] = {k: (v or "").strip() for k, v in r.items()}
    return out


def _yil_int(v):
    if v is None or v == "":
        return None
    if isinstance(v, int):
        return v
    m = re.search(r"\d{4}", str(v))
    return int(m.group(0)) if m else None


def _md_ilk_sayfa_basligi(md: Path, slug: str) -> str:
    """cleaned md ilk sayfasından kaba başlık: `# <slug>` başlığı atlanır, ilk anlamlı satır."""
    try:
        sayfalar = km.sayfa_metinleri(md, 1)
        tx = sayfalar[0][1] if sayfalar else ""
    except Exception:
        return ""
    for ham in tx.splitlines():
        s = ham.strip()
        if not s or s.startswith("<!--") or s.startswith("# "):
            # `# <slug>` belge başlığı çoğu kitapta slug'ın kendisidir; atla
            if s.startswith("# ") and km.norm(s[2:]) != km.norm(slug):
                aday = s[2:].strip("*_ `")
                if aday and km.norm(aday) != km.norm(slug) and not _EDISYON_SATIRI.match(aday):
                    return aday[:160]
            continue
        s = re.sub(r"^[#>*\-\s]+", "", s).strip("*_ `")
        if not s or km.norm(s) == km.norm(slug):
            continue
        if _EDISYON_SATIRI.match(s):
            continue  # "THIRD EDITION" gibi yalnız baskı satırları başlık sayılmaz
        if len(km.norm(s)) >= 3:
            return s[:160]
    return ""


def eserleri_bul(space: Path) -> dict:
    """Peteğin eserleri: cleaned dizinleri + sources/raw dosyaları + vector meta adları.
    {slug: {"md": Path|None, "raw": Path|None, "cleaned_dir": Path|None}}"""
    space = Path(space)
    bulunan = {}

    def _kayit(slug):
        if slug not in bulunan:
            bulunan[slug] = {"md": None, "raw": None, "cleaned_dir": None}
        return bulunan[slug]

    cdir = space / "cleaned"
    if cdir.is_dir():
        for d in sorted(cdir.iterdir()):
            if not d.is_dir() or d.name.startswith("_"):
                continue
            k = _kayit(d.name)
            k["cleaned_dir"] = d
            md = d / f"{d.name}.md"
            if not md.is_file():
                adaylar = sorted(d.glob("*.md"))
                md = adaylar[0] if adaylar else None
            k["md"] = md if md and md.is_file() else None

    raw = space / "sources" / "raw"
    if raw.is_dir():
        for p in sorted(raw.iterdir()):
            if p.is_file() and p.suffix.lower() != ".pdf":
                k = _kayit(p.stem)
                if k["raw"] is None:
                    k["raw"] = p
        for p in sorted(raw.glob("*.pdf")):
            if p.is_file():
                _kayit(p.stem)["raw"] = p

    vec = space / "index" / "vector"
    if vec.is_dir():
        for p in sorted(vec.glob("*.meta.jsonl")):
            if p.name.startswith("_"):
                continue
            slug = p.name[: -len(".meta.jsonl")]
            _kayit(slug)
    return bulunan


# --------------------------------------------------------------------------- #
# Üretim
# --------------------------------------------------------------------------- #
def _kaynak_adresi_bul(slug, kosul_satir, pdf_rows, manifest):
    if kosul_satir:
        u = kosul_satir.get("kaynak_adresi") or kosul_satir.get("url") or kosul_satir.get("kaynak")
        if isinstance(u, str) and u.strip():
            return u.strip()
    r = pdf_rows.get(slug)
    if r and r.get("url"):
        return r["url"]
    m = manifest.get(slug)
    if m:
        for k in ("url", "kaynak_adresi", "source_url"):
            u = m.get(k)
            if isinstance(u, str) and u.strip():
                return u.strip()
    return None


def uret(space, cikti=None, karar_tablosu=None, kosul_tablosu=None, sayfa=5,
         kuru=False, log=print):
    """Peteği tarar, kimlikler.json içeriğini üretir (kuru=False ise yazar) ve döndürür."""
    space = Path(space)
    if not space.is_dir():
        raise FileNotFoundError(f"petek yok: {space}")
    cikti = Path(cikti) if cikti else space / "kimlikler.json"
    tablo = (km.karar_tablosu_oku(karar_tablosu) if karar_tablosu
             else km.karar_tablosu_varsayilan())
    tablo_eski = {r["eski_slug"]: r for r in tablo}
    tablo_yeni = {r["yeni_slug"]: r for r in tablo if r.get("yeni_slug")}
    kosul = _kosul_tablosu_oku(kosul_tablosu)

    by_title, by_slug = _kitap_listesi(space)
    manifest = _manifest_yaml(space)
    pdf_rows = _pdf_durum(space)
    eserler = eserleri_bul(space)
    sayfa = max(1, int(sayfa))

    kayitlar = {}
    ayrilan = {}
    uyarilar = []

    for slug in sorted(eserler):
        info = eserler[slug]
        md, raw, cdir = info["md"], info["raw"], info["cleaned_dir"]
        kosul_satir = kosul.get(slug)
        sha = km.sha256_file(raw) if raw and raw.is_file() else None

        # İlk sayfalar (md varsa md, yoksa PDF)
        sayfalar = []
        if md and md.is_file():
            try:
                sayfalar = km.sayfa_metinleri(md, sayfa)
            except Exception:
                sayfalar = []
        elif raw and raw.suffix.lower() == ".pdf":
            try:
                sayfalar = km.sayfa_metinleri(raw, sayfa)
            except Exception:
                sayfalar = []
        ilk_metin = "\n".join(t for _, t in sayfalar)

        row = tablo_eski.get(slug) or tablo_yeni.get(slug)
        kaynak = "tablo"
        if row is not None:
            hedef = slug if slug in tablo_yeni else (row.get("yeni_slug") or slug)
            baslik, yazar = row.get("baslik"), row.get("yazar")
            yil, surum = row.get("yil"), row.get("surum")
            eski_bilinen = True
        else:
            r = by_title.get(km.norm(slug)) or by_slug.get(km.slugify(slug))
            if r:
                baslik, yazar = r.get("title", ""), r.get("author", "")
                yil, surum = _yil_int(r.get("year")), None
                kaynak, eski_bilinen = "kitap_listesi", True
            elif slug in manifest:
                m = manifest[slug]
                baslik, yazar = str(m.get("title") or ""), str(m.get("author") or "")
                yil = _yil_int(m.get("year"))
                surum = m.get("surum") or m.get("edition") or m.get("baski")
                kaynak, eski_bilinen = "manifest", True
            elif slug in ESKI_EK_BILGI:
                e = ESKI_EK_BILGI[slug]
                baslik, yazar = e["baslik"], e["yazar"]
                yil, surum = e["yil"], e["surum"]
                kaynak, eski_bilinen = "ek-bilgi", True
            elif slug in pdf_rows and pdf_rows[slug].get("title") and pdf_rows[slug]["title"] != slug:
                r = pdf_rows[slug]
                baslik, yazar = r.get("title", ""), r.get("author", "")
                yil, surum = _yil_int(r.get("year")), None
                kaynak, eski_bilinen = "pdf_durum", True
            else:
                baslik = _md_ilk_sayfa_basligi(md, slug) if md else ""
                if not baslik:
                    baslik = slug.replace("-", " ")
                yazar, yil, surum = "", None, None
                # adı slug ile aynı olsa bile pdf_durum.csv'de kaydı olan eski korpus eseridir
                kaynak = "md"
                eski_bilinen = slug in pdf_rows
            hedef = slug

        # Koşul tablosu (yeni eserler / kullanım koşulu) alanları ezebilir
        if kosul_satir:
            if kosul_satir.get("baslik"):
                baslik = str(kosul_satir["baslik"])
            if kosul_satir.get("yazar"):
                yazar = str(kosul_satir["yazar"])
            if kosul_satir.get("yil"):
                yil = _yil_int(kosul_satir["yil"])
            if kosul_satir.get("surum"):
                surum = str(kosul_satir["surum"])
            kullanim = km.kullanim_normalize(kosul_satir.get("kullanim") or kosul_satir.get("kosul"))
        else:
            kullanim = "mevcut" if eski_bilinen else "belirsiz"

        durum_ham = km.kimlik_karari(baslik or "", yazar or "", ilk_metin)
        kanit = km.kanit_sayfa(baslik or "", yazar or "", sayfalar)
        ayir_mi = row is not None and row.get("karar") == "ayir"
        durum = "reddedildi" if ayir_mi else durum_ham
        if ayir_mi:
            ayrilan[hedef] = row.get("gerekce") or ""

        kayit = {
            "slug": hedef,
            "baslik": baslik or "",
            "yazar": yazar or "",
            "yil": yil,
            "surum": surum,
            "sha256": sha,
            "kaynak_adresi": _kaynak_adresi_bul(slug, kosul_satir, pdf_rows, manifest),
            "kullanim": kullanim,
            "kanit_sayfa": kanit,
            "durum": durum,
        }
        if hedef in kayitlar:
            uyarilar.append(f"slug çakışması: {slug} → {hedef} zaten var; ilk kayıt korundu")
            continue
        kayitlar[hedef] = kayit
        if durum != "dogrulandi":
            uyarilar.append(f"{hedef}: durum={durum} (kaynak={kaynak}, kanit={kanit})")

    veri = {
        "surum": KIMLIKLER_SURUM,
        "uretildi": datetime.now().isoformat(timespec="seconds"),
        "eserler": {k: kayitlar[k] for k in sorted(kayitlar)},
        "ayrilan": {k: ayrilan[k] for k in sorted(ayrilan)},
    }
    if not kuru:
        cikti.parent.mkdir(parents=True, exist_ok=True)
        cikti.write_text(json.dumps(veri, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    durum_say = {}
    kullanim_say = {}
    for k in kayitlar.values():
        durum_say[k["durum"]] = durum_say.get(k["durum"], 0) + 1
        kullanim_say[k["kullanim"]] = kullanim_say.get(k["kullanim"], 0) + 1
    log(f"kimlikler.json: {len(kayitlar)} eser · durum {durum_say} · kullanim {kullanim_say}"
        f" · ayrilan {len(ayrilan)}"
        + (f" · yazıldı: {cikti}" if not kuru else " · (kuru: yazılmadı)"))
    for u in uyarilar:
        log(f"  uyarı: {u}")
    return veri


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="kimlik_uret.py",
        description="KOVAN kimlikler.json üretir (başlık/yazar doğrulaması + gerçek adlar + SHA-256).")
    ap.add_argument("petek", help="petek kökü (ör. spaces/aero-control)")
    ap.add_argument("--cikti", default=None, help="çıktı yolu (varsayılan <petek>/kimlikler.json)")
    ap.add_argument("--karar-tablosu", default=None,
                    help="karar tablosu CSV (eski_slug,yeni_slug,baslik,yazar,yil,surum,karar,gerekce)")
    ap.add_argument("--kosul-tablosu", default=None,
                    help="lisans/kullanım etiketi (bilgi amaçlı; engel değil) tablosu CSV/JSON "
                         "(slug,kullanim[,kaynak_adresi,baslik,yazar,yil,surum])")
    ap.add_argument("--sayfa", type=int, default=5, help="ilk N sayfa (varsayılan 5)")
    ap.add_argument("--kuru", action="store_true", help="dosya yazma; yalnız özet bas")
    a = ap.parse_args(argv)
    uret(a.petek, cikti=a.cikti, karar_tablosu=a.karar_tablosu, kosul_tablosu=a.kosul_tablosu,
         sayfa=a.sayfa, kuru=a.kuru)
    return 0


if __name__ == "__main__":
    sys.exit(main())

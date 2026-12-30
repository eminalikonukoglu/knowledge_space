# -*- coding: utf-8 -*-
"""KOVAN — ofis / tablo / sunum / web / e-kitap / defter -> sayfa isaretli Markdown.

Desteklenen turler (DESTEKLENEN):
  .xlsx .xlsm  -> sayfa basina blok: '## Sayfa N: Ad' + pipe tablo (formul + onbellek)
  .xls         -> ms-office-com acikken gecici .xlsx (xlsx hattinin tamami, formuller dahil);
                  yoksa/hatada calamine (deger/onbellek + durust not)
  .pptx        -> slayt basina blok: '## Slayt N: Baslik' + maddeler + tablolar + notlar
  .ppt         -> ms-office-com ile gecici .pptx (pptx hattinin tamami); COM yok/hataliysa hata
                  (metin_donustur.isle ikili katalog yazar)
  .csv .tsv    -> 500 satirlik / <=2400 karakterlik bloklar, baslik satiri her blokta
  .html .htm   -> bs4 + markdownify (script/style/on* atilir); yoksa stdlib yedek
  .epub        -> container.xml -> OPF spine sirasi; bolum basina '# Baslik'
  .ipynb       -> hucre basina blok: markdown + kod citi + kisa cikti ozeti

Tasarim:
  - A yolu (stdlib + kurulu yardimcilar: defusedxml, bs4, markdownify, charset-normalizer):
    0 yeni paket. xlsx/pptx zip + XML'dir; XML'ler defusedxml ile ayristirilir.
  - B yolu (opsiyonel, try/except ImportError): openpyxl (read_only iki gecis: formul +
    onbellek), python-pptx (not/tablo/gorsel), python-calamine (hizli yol; opsiyonel),
    mammoth + python-docx (docx zenginlestirme: docx_zengin). Kutuphane yoksa veya hata
    verirse A yoluna dusulur; iki yol ayni temel icerigi ayni bicimde uretir.
  - Bicim: her metin blogu <= 2400 kar; her blok ayri ve tekil artan '<!-- s.N -->'
    (N = blok no; ayni sayfa/slayt/bolum birden cok bloga bolunurse _meta.json'daki
    pages listesi kaynagi bloklara baglar).
  - Gizlilik: gizlilik_tara.redakte varsa md yazilmadan once uygulanir; meta['redacted']
    degistirilen bulgu sayisidir (modul yoksa ham metin + 0).

Genel API:
  donustur_eser(src, slug) -> {"md","meta","tables","slides"}   (saf; diske yazmaz)
  intake_dogrula(path) -> (kabul: bool, neden: str)
  isle(space, redo=False, sessiz=False) -> {"islenen","atlanan","hatali"}  (ofis uzantilari)
  eser_yaz(space, src, slug) -> {"kind","meta","sayfa"}  (md + _meta.json + indeks)
  indeks_guncelle(space, slug, tables, slides)  (kitap bazli atomik jsonl guncelleme)
  docx_zengin(path) -> str   (mammoth + python-docx; yoksa metin_donustur.docx_metin)
  metin_coz(data) -> (metin, kodlama)  (BOM/UTF-8/cp1254/charset-normalizer; NUL reddi)

Kullanim:
  python ofis_donustur.py <space> [--redo]
  (space verilmezse KOVAN_SPACE / kovan_paths.space_root())
"""
from __future__ import annotations

import base64
import codecs
import csv
import datetime
import io
import json
import os
import posixpath
import re
import shutil
import sys
import time
import unicodedata
import urllib.parse
import zipfile
from pathlib import Path

try:  # guvenli XML (kurulu; yoksa stdlib'e dus)
    from defusedxml import ElementTree as _DET
    from defusedxml.ElementTree import fromstring as _xml_fromstring
    from defusedxml.ElementTree import iterparse as _xml_iterparse
except ImportError:  # pragma: no cover
    import xml.etree.ElementTree as _ET
    _xml_fromstring = _ET.fromstring
    _xml_iterparse = _ET.iterparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

try:  # eski Office ikili (.xls/.ppt) -> OOXML: Microsoft Office COM (Windows + Office varsa)
    import ms_office_com
except Exception:  # pragma: no cover - izole kopya (COM'suz calisma)
    ms_office_com = None


def _ms_office():
    """ms_office_com modulunu dondur (yoksa None; izole kopyada COM kapali sayilir)."""
    global ms_office_com
    if ms_office_com is None:
        try:
            import ms_office_com as _m
            ms_office_com = _m
        except Exception:
            return None
    return ms_office_com


DESTEKLENEN = (".xlsx", ".xlsm", ".xls", ".ods", ".pptx", ".ppt", ".csv", ".tsv", ".html", ".htm",
               ".epub", ".ipynb")
METIN_UZANTILARI = (".txt", ".md", ".docx")
ZIP_TURLERI = (".xlsx", ".xlsm", ".pptx", ".epub")  # .ods ayri ele alinir (content.xml + calamine)
CALAMINE_UZANTILARI = (".xls", ".ods")
BEKLENEN_IC = {
    ".xlsx": "xl/workbook.xml",
    ".xlsm": "xl/workbook.xml",
    ".pptx": "ppt/presentation.xml",
    ".epub": "META-INF/container.xml",
}
MAKS_BLOK = 2400            # her metin blogu <= bu kadar karakter
CSV_BLOK_SATIR = 500        # csv/tsv'de blok basina en cok veri satiri
MAKS_SATIR = 50000          # xlsx sayfasinda guvenlik siniri (asilirsa kirpilir + not)
MAKS_KOLON = 200            # xlsx sayfasinda en cok sutun
ZIP_MAKS_ACIK = 200 * 1024 * 1024
ZIP_MAKS_ORAN = 100
ZIP_MAKS_UYE = 20000
OLE_IMZA = b"\xd0\xcf\x11\xe0"
OLE_TAM_IMZA = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
CSV_AYIRACLAR = (",", ";", "\t", "|")


# --------------------------------------------------------------------------- #
# Kucuk yardimcilar
# --------------------------------------------------------------------------- #
def _yerel(tag) -> str:
    """XML etiketinin yerel adi: '{ns}row' -> 'row'."""
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def _rid_bul(el):
    """r:id / relationships namespace'li id ozniteligini bul."""
    for k, v in el.attrib.items():
        kl = k.lower()
        if kl == "r:id" or (kl.endswith("}id") and "relationships" in kl):
            return v
    return el.get("id")


def _kolon_harf(n: int) -> str:
    """1 -> A, 27 -> AA."""
    s = ""
    while n > 0:
        n, k = divmod(n - 1, 26)
        s = chr(65 + k) + s
    return s


def _harf_kolon(s: str) -> int:
    """A -> 1, AA -> 27."""
    n = 0
    for ch in s.upper():
        if "A" <= ch <= "Z":
            n = n * 26 + (ord(ch) - 64)
    return n


def _koord_coz(ref: str):
    """'C12' -> (12, 3). Gecersizse (None, None)."""
    m = re.match(r"^\$?([A-Za-z]{1,3})\$?(\d+)$", (ref or "").strip())
    if not m:
        return None, None
    return int(m.group(2)), _harf_kolon(m.group(1))


def _koord_harf(r: int, c: int) -> str:
    return f"{_kolon_harf(c)}{r}"


def _pipe_hucre(deger) -> str:
    """Pipe tablo hucresi: '|' kacirilir, satir sonlari bosluga cevrilir."""
    s = "" if deger is None else str(deger)
    s = re.sub(r"\s*\n\s*", " ", s).strip()
    return s.replace("|", "\\|")


def _pipe_satir(hucreler) -> str:
    return "| " + " | ".join(_pipe_hucre(h) for h in hucreler) + " |"


def _pipe_tablo(satirlar: list) -> list:
    """satirlar: liste[liste[str]]; ilk satir baslik -> pipe tablo satirlari."""
    if not satirlar:
        return []
    n = max(len(r) for r in satirlar)
    norm = [list(r) + [""] * (n - len(r)) for r in satirlar]
    out = [_pipe_satir(norm[0]), "| " + " | ".join("---" for _ in range(n)) + " |"]
    out.extend(_pipe_satir(r) for r in norm[1:])
    return out


def md_birlestir(slug: str, bloklar: list) -> str:
    """Bloklari '# slug' + tekil artan '<!-- s.N -->' bicimiyle birlestirir."""
    parcalar = [f"# {slug}\n"]
    for i, b in enumerate(bloklar, 1):
        parcalar.append(f"\n\n<!-- s.{i} -->\n{b}")
    return "".join(parcalar).rstrip() + "\n"


def sayfa_sayisi(md: str) -> int:
    """md'deki '<!-- s.N -->' isaret sayisi."""
    return len(re.findall(r"<!--\s*s\.\d+\s*-->", md or ""))


def kind_algila(src) -> str:
    """Uzantiya gore eser turu (meta['kind'] ile ayni adlar)."""
    ext = Path(src).suffix.lower()
    return {
        ".xlsx": "xlsx", ".xlsm": "xlsx", ".xls": "xlsx", ".ods": "xlsx", ".pptx": "pptx",
        ".ppt": "pptx", ".csv": "csv", ".tsv": "csv", ".html": "html", ".htm": "html",
        ".epub": "epub", ".ipynb": "ipynb", ".docx": "docx", ".txt": "book", ".md": "book",
    }.get(ext, ext.lstrip(".") or "bilinmiyor")


# --------------------------------------------------------------------------- #
# Blok yazici: her blok <= MAKS_BLOK kar, tekil artan s.N
# --------------------------------------------------------------------------- #
class BlokYazici:
    """Sirali, tekil artan '<!-- s.N -->' bloklari ureten biriktirici.

    Bir kaydin (sayfa/slayt/bolum/hucre) icerigi 2400 kari asarsa yeni blok ayni
    baslikla ve `tekrar` satirlariyla (or. tablo basligi) acilir. `kayit_baslat`
    bir sonraki icerigin sayfa numarasini dondurur; `sayfalar(bs)` kaydin blok
    listesini verir. Baslik/tekrar disinda icerik eklenmemis kayit blok uretmez.
    """

    def __init__(self, maks: int = MAKS_BLOK):
        self.maks = maks
        self.bloklar: list = []
        self._acik: list = []
        self._icerik = False
        self._baslik = ""
        self._tekrar: list = []

    def _kapat(self) -> None:
        if self._icerik:
            self.bloklar.append("\n".join(self._acik).rstrip())
        self._acik, self._icerik = [], False

    def _yeni(self) -> None:
        self._kapat()
        self._acik = ([self._baslik] if self._baslik else []) + list(self._tekrar)

    def _uzunluk(self) -> int:
        return len("\n".join(self._acik))

    def _yer(self) -> int:
        return self.maks - self._uzunluk() - (1 if self._acik else 0)

    def kayit_baslat(self, baslik: str = "", tekrar=()) -> int:
        """Yeni kayit ac; bir sonraki eklenen icerigin sayfa no'sunu dondur."""
        self._kapat()
        self._baslik = baslik or ""
        self._tekrar = [t for t in (tekrar or ()) if t]
        self._acik = []
        return len(self.bloklar) + 1

    def ekle(self, metin) -> None:
        """Satir(lar)i sigdigi bloga ekle; tasarsa baslik+tekrar yinelenen yeni blok ac."""
        metin = "" if metin is None else str(metin)
        for satir in metin.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            self._satir(satir)

    def _satir(self, satir: str) -> None:
        if not satir.strip():
            if (self._icerik and self._acik and self._acik[-1].strip()
                    and len("\n".join(self._acik)) + 1 <= self.maks):
                self._acik.append("")
            return
        if self._icerik and len(satir) <= self._yer():
            self._acik.append(satir)
            return
        if not self._acik:
            self._yeni()
        if not self._icerik and len(satir) <= self._yer():
            self._acik.append(satir)
            self._icerik = True
            return
        # Mevcut blokta yer yok (ya da taze blokta sigmadi): ONCE yeni blokta tam sigiyor mu?
        # (genis tablo satirlari boylece hucre ortasindan bolunmez; satir sinirinda kayar)
        if self._icerik:
            self._yeni()
            if len(satir) <= self._yer():
                self._acik.append(satir)
                self._icerik = True
                return
        # satir tek basina yeni blokta da sigmiyor: karakter sinirindan bol (son care)
        kalan = satir
        while kalan:
            if self._icerik or not self._acik:
                self._yeni()
            yer = self._yer()
            if yer <= 0:  # baslik+tekrar tek basina doldurdu: basliksiz devam
                self._acik = []
                yer = self.maks
            parca, kalan = kalan[:yer], kalan[yer:]
            self._acik.append(parca)
            self._icerik = True

    def sayfalar(self, baslangic: int) -> list:
        """baslangic'tan bu yana uretilen blok numaralari (acik blok kapatilir)."""
        self._kapat()
        return list(range(baslangic, len(self.bloklar) + 1))

    def md(self, slug: str) -> str:
        self._kapat()
        return md_birlestir(slug, self.bloklar)


# --------------------------------------------------------------------------- #
# Gomulu gorseller: sources/figures/<slug>/<etiket>.<uz> + tasvir (gorsel_donustur)
# --------------------------------------------------------------------------- #
GORSEL_ORTAM_TASVIR = "KOVAN_GOMULU_GORSEL_TASVIR"   # "0" -> tasvir uretilmez (dosya + yer tutucu)
GORSEL_ORTAM_MAX = "KOVAN_GOMULU_GORSEL_MAX"         # kitap basina en fazla tasvir (varsayilan 40)
GORSEL_MAKS_TASVIR = 40
GORSEL_MIN_KENAR = 64                                  # herhangi bir kenar < 64 px -> tasvir edilmez
_MIME_UZANTI = {"image/png": "png", "image/jpeg": "jpg", "image/jpg": "jpg", "image/gif": "gif",
                "image/bmp": "bmp", "image/webp": "webp", "image/tiff": "tiff", "image/tif": "tif",
                "image/x-icon": "ico", "image/svg+xml": "svg"}


def _gorsel_tasvir_acik() -> bool:
    deger = (os.environ.get(GORSEL_ORTAM_TASVIR, "1") or "1").strip().lower()
    return deger not in ("0", "false", "hayir", "off", "no")


def _gorsel_maks_tasvir() -> int:
    try:
        return max(0, int(os.environ.get(GORSEL_ORTAM_MAX, str(GORSEL_MAKS_TASVIR)) or GORSEL_MAKS_TASVIR))
    except (TypeError, ValueError):
        return GORSEL_MAKS_TASVIR


def _gorsel_boyut(veri: bytes):
    """Raster gorselin piksel boyutu (w, h); PIL yok/acilamazsa (None, None)."""
    if not veri:
        return None, None
    try:
        from PIL import Image
        with Image.open(io.BytesIO(veri)) as im:
            return int(im.width), int(im.height)
    except Exception:
        return None, None


def _gorsel_tasvir_uret(yol):
    """gorsel_donustur.aciklama_uret (lazy; modul yok/API hata -> None). Gercek API cagrisi yapar."""
    try:
        import gorsel_donustur
        fn = getattr(gorsel_donustur, "aciklama_uret", None)
        if not callable(fn):
            return None
        r = fn(Path(yol))
        if isinstance(r, dict) and not r.get("hata") and (r.get("metin") or "").strip():
            return re.sub(r"\s+", " ", str(r["metin"])).strip()
    except Exception:
        pass
    return None


class GorselKutu:
    """Kitap basina gomulu gorsel toplayici (xlsx drawing, pptx media, ipynb/epub/html).

    - figures_dir verildiyse gorseli `figures_dir/<etiket>.<uz>` dosyasina yazar.
    - Tasvir (yalnizca): gorsel_donustur.aciklama_uret (lazy) + raster (PIL acar) + her kenar
      >= 64 px + KOVAN_GOMULU_GORSEL_TASVIR != 0 + kitap basina KOVAN_GOMULU_GORSEL_MAX (40).
    - md satiri: `**Görsel <etiket>:** <alt> (<W>x<H>) — <tasvir>`; tasvir yoksa
      `— [görsel: <etiket> (<W>x<H>)]`. ipynb icin `md_baslik` verilirse
      `**<md_baslik>** — <tasvir veya [görsel: WxH]>`.
    """

    def __init__(self, slug: str, figures_dir=None, maks_tasvir=None):
        self.slug = slug
        self.figures_dir = Path(figures_dir) if figures_dir else None
        self.maks = _gorsel_maks_tasvir() if maks_tasvir is None else max(0, int(maks_tasvir))
        self.toplam = 0
        self.tasvir_sayisi = 0

    def ekle(self, etiket: str, veri: bytes, uzanti: str, alt: str = "", md_baslik=None) -> dict:
        """Gorseli kaydet + (kurala uyuyorsa) tasvir et -> {"etiket","dosya_adi","yol","en","boy","tasvir","satir"}."""
        uz = (uzanti or "").lower().lstrip(".")
        etiket = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(etiket or "gorsel")).strip("_") or "gorsel"
        dosya_adi = f"{etiket}.{uz or 'bin'}"
        w, h = _gorsel_boyut(veri)
        dosya_yolu = None
        if self.figures_dir is not None and veri:
            try:
                self.figures_dir.mkdir(parents=True, exist_ok=True)
                dosya_yolu = self.figures_dir / dosya_adi
                dosya_yolu.write_bytes(veri)
            except OSError:
                dosya_yolu = None
        tasvir = None
        if (dosya_yolu is not None and w is not None and h is not None
                and w >= GORSEL_MIN_KENAR and h >= GORSEL_MIN_KENAR
                and self.tasvir_sayisi < self.maks and _gorsel_tasvir_acik()):
            tasvir = _gorsel_tasvir_uret(dosya_yolu)
            if tasvir:
                self.tasvir_sayisi += 1
        self.toplam += 1
        boyut_txt = f"({w}x{h})" if (w is not None and h is not None) else ""
        alt = re.sub(r"\s+", " ", str(alt or "")).strip()
        if md_baslik is not None:
            if tasvir:
                kuyruk = tasvir
            elif w is not None and h is not None:
                kuyruk = f"[görsel: {w}x{h}]"
            else:
                kuyruk = f"[görsel: {etiket}]"
            satir = f"**{md_baslik}** — {kuyruk}"
        else:
            parca = []
            if alt:
                parca.append(alt)
            if boyut_txt:
                parca.append(boyut_txt)
            if tasvir:
                parca.append("— " + tasvir)
            else:
                parca.append("— [görsel: " + etiket + (f" {boyut_txt}" if boyut_txt else "") + "]")
            satir = f"**Görsel {etiket}:** " + " ".join(parca)
        return {"etiket": etiket, "dosya_adi": dosya_adi,
                "yol": str(dosya_yolu) if dosya_yolu else None,
                "en": w, "boy": h, "tasvir": bool(tasvir), "satir": satir}


# --------------------------------------------------------------------------- #
# Grafik (chart) ortak okuyucu: xlsx xl/charts/chart*.xml + pptx ppt/charts/chart*.xml
# --------------------------------------------------------------------------- #
_CHART_TURLERI = {
    "barChart": "bar", "bar3DChart": "bar", "lineChart": "line", "line3DChart": "line",
    "pieChart": "pie", "pie3DChart": "pie", "doughnutChart": "doughnut", "areaChart": "area",
    "area3DChart": "area", "scatterChart": "scatter", "radarChart": "radar",
    "bubbleChart": "bubble", "stockChart": "stock", "surfaceChart": "surface",
    "surface3DChart": "surface",
}


def _chart_baslik(title_el) -> str:
    if title_el is None:
        return ""
    parca = [x.text for x in title_el.iter() if _yerel(x.tag) == "t" and x.text]
    if not parca:
        parca = [x.text for x in title_el.iter() if _yerel(x.tag) == "v" and x.text]
    return re.sub(r"\s+", " ", " ".join(parca)).strip()


def _chart_seri_veri(el):
    """c:tx / c:cat / c:val / c:xVal / c:yVal -> (degerler: list[str], ref: str|None)."""
    if el is None:
        return [], None
    ref = None
    for x in el.iter():
        if _yerel(x.tag) == "f" and (x.text or "").strip():
            ref = x.text.strip()
            break
    for cache_ad in ("strCache", "numCache", "multiLvlStrCache", "strLit", "numLit"):
        c = next((x for x in el.iter() if _yerel(x.tag) == cache_ad), None)
        if c is None:
            continue
        pts = []
        for pt in c.iter():
            if _yerel(pt.tag) != "pt":
                continue
            try:
                idx = int(pt.get("idx") or len(pts))
            except ValueError:
                idx = len(pts)
            v = next(((x.text or "") for x in pt if _yerel(x.tag) == "v"), "")
            pts.append((idx, v))
        if pts:
            pts.sort(key=lambda t: t[0])
            return [v for _i, v in pts], ref
    vs = [x.text or "" for x in el if _yerel(x.tag) == "v"]
    if vs:
        return vs, ref
    return [], ref


def _chart_xml_coz(xml_bytes: bytes) -> list:
    """chartSpace XML -> grafik sozlukleri listesi (plotArea'daki her grafik turu icin bir oge).

    Sozluk: {"baslik","tur","kategori_ekseni","deger_ekseni","kategoriler","kat_ref",
    "seriler":[{"ad","ad_ref","degerler","ref"}]}. Onbellek yoksa ref alanlari doldurulur
    (xlsx'te sayfa izgarasindan cozulur; pptx'te '(kaynak: ref)' olarak yazilir).
    """
    try:
        root = _xml_fromstring(xml_bytes)
    except Exception:
        return []
    chart_el = next((x for x in root.iter() if _yerel(x.tag) == "chart"), None)
    if chart_el is None:
        return []
    title_el = next((x for x in chart_el if _yerel(x.tag) == "title"), None)
    baslik = _chart_baslik(title_el)
    plot = next((x for x in chart_el if _yerel(x.tag) == "plotArea"), None)
    if plot is None:
        return []
    kat_baslik, deger_baslik = "", ""
    for ax in plot:
        lt = _yerel(ax.tag)
        if lt in ("catAx", "dateAx") and not kat_baslik:
            t = next((x for x in ax if _yerel(x.tag) == "title"), None)
            kat_baslik = _chart_baslik(t)
        elif lt == "valAx" and not deger_baslik:
            t = next((x for x in ax if _yerel(x.tag) == "title"), None)
            deger_baslik = _chart_baslik(t)
    sonuc = []
    for grp in plot:
        tur = _CHART_TURLERI.get(_yerel(grp.tag))
        if not tur:
            continue
        seriler, kategoriler, kat_ref = [], [], None
        for ser in grp:
            if _yerel(ser.tag) != "ser":
                continue
            tx = next((x for x in ser if _yerel(x.tag) == "tx"), None)
            ad_liste, ad_ref = _chart_seri_veri(tx)
            kat = next((x for x in ser if _yerel(x.tag) in ("cat", "xVal")), None)
            vals = next((x for x in ser if _yerel(x.tag) in ("val", "yVal")), None)
            k_deger, k_ref = _chart_seri_veri(kat)
            if k_deger and not kategoriler:
                kategoriler, kat_ref = k_deger, k_ref
            elif k_ref and not kat_ref:
                kat_ref = k_ref
            v_deger, v_ref = _chart_seri_veri(vals)
            seriler.append({"ad": (ad_liste[0] if ad_liste else ""), "ad_ref": ad_ref,
                            "degerler": v_deger, "ref": v_ref})
        sonuc.append({"baslik": baslik, "tur": tur, "kategori_ekseni": kat_baslik,
                      "deger_ekseni": deger_baslik, "kategoriler": kategoriler,
                      "kat_ref": kat_ref, "seriler": seriler})
    return sonuc


def _chart_md_satirlari(g: dict) -> list:
    """Grafik sozlugunu md satirlarina cevir: '### Grafik: ...' + tür/kategoriler/seriler."""
    if g.get("_fallback"):
        # chartEx cozulemedi: kaybolmaz, adi + varsa tur/baslik ile not dusulur
        ad = g.get("ad") or "chartEx"
        bas = g.get("baslik") or ad
        ek = []
        if g.get("tur") and g.get("tur") != "chartEx":
            ek.append(f"tür: {g['tur']}")
        if g.get("baslik") and ad != g.get("baslik"):
            ek.append(f"başlık: {g['baslik']}")
        return [f"### Grafik: {bas}",
                f"- chartEx grafiği: {ad}" + (f" ({'; '.join(ek)})" if ek else "")]
    satirlar = [f"### Grafik: {g.get('baslik') or '(başlıksız)'}",
                f"- tür: {g.get('tur') or 'bilinmiyor'}"]
    if g.get("kategori_ekseni"):
        satirlar.append(f"- kategori ekseni: {g['kategori_ekseni']}")
    if g.get("kategoriler"):
        satirlar.append("- kategoriler: " + ", ".join(str(x) for x in g["kategoriler"]))
    elif g.get("kat_ref"):
        satirlar.append(f"- kategoriler: (kaynak: {g['kat_ref']})")
    if g.get("deger_ekseni"):
        satirlar.append(f"- değer ekseni: {g['deger_ekseni']}")
    for s in g.get("seriler") or []:
        ad = s.get("ad") or "(adsız)"
        if s.get("degerler"):
            satirlar.append(f"- seri {ad}: " + ", ".join(str(x) for x in s["degerler"]))
        elif s.get("ref"):
            satirlar.append(f"- seri {ad}: (kaynak: {s['ref']})")
        else:
            satirlar.append(f"- seri {ad}: (değer yok)")
    return satirlar


# --------------------------------------------------------------------------- #
# Gizlilik filtresi koprusu (U4 gizlilik_tara; yoksa no-op)
# --------------------------------------------------------------------------- #
def redakte_uygula(metin: str):
    """gizlilik_tara.redakte varsa uygula -> (yeni_metin, bulgu_sayisi); yoksa (metin, 0)."""
    try:
        import gizlilik_tara  # ayni scripts dizini
    except Exception:
        return metin, 0
    fn = getattr(gizlilik_tara, "redakte", None)
    if not callable(fn):
        return metin, 0
    try:
        r = fn(metin)
    except Exception:
        return metin, 0
    if not isinstance(r, dict):
        return metin, 0
    yeni = r.get("metin")
    if not isinstance(yeni, str):
        yeni = metin
    try:
        adet = int(r.get("toplam") or 0)
    except (TypeError, ValueError):
        adet = 0
    return yeni, adet


def _gizlilik_denetle(path: Path):
    """gizlilik_tara.dosya_denetle varsa cagir; red ise neden metnini dondur."""
    try:
        import gizlilik_tara
    except Exception:
        return None
    fn = getattr(gizlilik_tara, "dosya_denetle", None)
    if not callable(fn):
        return None
    try:
        r = fn(Path(path))
    except Exception:
        return None
    if isinstance(r, dict) and r.get("karar") == "red":
        return str(r.get("neden") or "gizlilik_tara red")
    return None


# --------------------------------------------------------------------------- #
# Metin kodlama cozucu (metin_donustur.oku_metin ile ortak)
# --------------------------------------------------------------------------- #
def _enc_normal(enc: str) -> str:
    e = (enc or "").strip().lower().replace("_", "-")
    return {"utf-8-sig": "utf-8", "utf8": "utf-8"}.get(e, e or "bilinmiyor")


def _tek_bayt_mi(enc: str) -> bool:
    """charset-normalizer tahmini tek-bayt (Windows/Latin) ailesinden mi?"""
    e = (enc or "").lower().replace("_", "-")
    if e.startswith(("iso8859", "latin", "windows-", "mac-", "koi8", "ibm")):
        return True
    m = re.match(r"^cp(\d+)$", e)
    if m:  # cp932/936/949/950/1361 cok baytli; digerleri tek bayt (Turkce icin cp1254 tercih edilir)
        return int(m.group(1)) not in (932, 936, 949, 950, 1361)
    return False


def metin_coz(data: bytes):
    """Baytlari metne coz -> (metin, kodlama). NUL/ikili icerikte ValueError.

    Sirasi: UTF-8 BOM -> UTF-16 BOM -> NUL reddi -> UTF-8 -> cp1254 (Turkce'ye ozgu
    baytlar ya da tek-bayt tahmini) -> charset-normalizer -> cp1254 -> utf-8 replace.
    """
    if data.startswith(codecs.BOM_UTF8):
        try:
            return data.decode("utf-8-sig"), "utf-8"
        except UnicodeDecodeError as e:
            raise ValueError(f"gecersiz utf-8 (BOM): {e}") from e
    if data.startswith(codecs.BOM_UTF16_LE) or data.startswith(codecs.BOM_UTF16_BE):
        try:
            return data.decode("utf-16"), "utf-16"
        except UnicodeDecodeError as e:
            raise ValueError(f"gecersiz utf-16: {e}") from e
    if b"\x00" in data:
        raise ValueError("ikili icerik (NUL bayti)")
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        cp = data.decode("cp1254")
    except UnicodeDecodeError:
        cp = None
    tr_bayt = any(b in data for b in (0xD0, 0xDD, 0xDE, 0xF0, 0xFD, 0xFE))
    best = None
    try:
        from charset_normalizer import from_bytes
        best = from_bytes(data).best()
    except Exception:
        best = None
    if cp is not None:
        if tr_bayt or best is None:
            return cp, "cp1254"
        enc = (best.encoding or "").lower()
        if _tek_bayt_mi(enc):
            return cp, "cp1254"
        try:
            cozum = str(best)
            if cozum:
                return cozum, _enc_normal(enc)
        except Exception:
            pass
        return cp, "cp1254"
    if best is not None:
        try:
            cozum = str(best)
            if cozum:
                return cozum, _enc_normal(best.encoding or "")
        except Exception:
            pass
    return data.decode("utf-8", errors="replace"), "utf-8-replace"


# --------------------------------------------------------------------------- #
# On kontrol: zip imzasi / bozukluk / sifreli OLE / makro / zip-bomb
# --------------------------------------------------------------------------- #
def zip_denetle(path: Path, beklenen=None):
    """Zip tabanli dosya on kontrolu -> (kabul, neden). beklenen: ic dosya adi(lari)."""
    path = Path(path)
    try:
        if not path.is_file():
            return False, "dosya yok"
        boyut = path.stat().st_size
    except OSError as e:
        return False, f"okunamadi: {e}"
    if boyut == 0:
        return False, "bos dosya (0 byte)"
    try:
        with open(path, "rb") as f:
            bas = f.read(8)
    except OSError as e:
        return False, f"okunamadi: {e}"
    if bas.startswith(OLE_IMZA):
        return False, "sifreli/eski OLE (desteklenmiyor)"
    if not bas.startswith(b"PK"):
        return False, "gecersiz zip imzasi (PK yok)"
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        return False, f"bozuk zip: {e}"
    except OSError as e:
        return False, f"okunamadi: {e}"
    try:
        uyeler = z.infolist()
        if len(uyeler) > ZIP_MAKS_UYE:
            return False, f"zip bomb: cok fazla uye ({len(uyeler)} > {ZIP_MAKS_UYE})"
        acik = sum(max(0, u.file_size) for u in uyeler)
        sikis = sum(max(0, u.compress_size) for u in uyeler)
        if acik > ZIP_MAKS_ACIK:
            return False, f"zip bomb: acilmis boyut {acik // (1024 * 1024)} MB > 200 MB"
        if sikis > 0 and acik / sikis > ZIP_MAKS_ORAN:
            return False, f"zip bomb: sikistirma orani {acik / sikis:.0f}x > {ZIP_MAKS_ORAN}x"
        if any(u.flag_bits & 0x1 for u in uyeler):
            return False, "sifreli zip (parola korumali)"
        adlar = {u.filename for u in uyeler}
        kucuk = {a.lower() for a in adlar}
        if any(a.lower().endswith("vbaproject.bin") for a in adlar):
            return False, "makro (vbaProject.bin) iceriyor"
        beklenen_liste = [beklenen] if isinstance(beklenen, str) else list(beklenen or [])
        for ad in beklenen_liste:
            if ad not in adlar and ad.lower() not in kucuk:
                return False, f"beklenen ic dosya yok: {ad}"
        if beklenen_liste:
            ana = beklenen_liste[0]
            hedef = ana if ana in adlar else next((a for a in adlar if a.lower() == ana.lower()), ana)
            try:
                _xml_fromstring(z.read(hedef))
            except Exception as e:
                return False, f"bozuk XML ({ana}): {type(e).__name__}"
        return True, "ok"
    finally:
        z.close()


def _metin_on_kontrol(path: Path):
    """Duz metin turleri (csv/tsv/html) icin bos/ikili on kontrolu."""
    try:
        data = Path(path).read_bytes()
    except OSError as e:
        return False, f"okunamadi: {e}"
    if not data:
        return False, "bos dosya (0 byte)"
    try:
        metin, _ = metin_coz(data)
    except ValueError as e:
        return False, str(e)
    if not metin.strip():
        return False, "bos/yalniz bosluk icerik"
    return True, "ok"


def _ipynb_on_kontrol(path: Path):
    kabul, neden = _metin_on_kontrol(path)
    if not kabul:
        return kabul, neden
    try:
        metin, _ = metin_coz(Path(path).read_bytes())
        nb = json.loads(metin)
    except Exception as e:
        return False, f"gecersiz ipynb (json): {type(e).__name__}: {e}"
    if not isinstance(nb, dict):
        return False, "gecersiz ipynb (kok nesne degil)"
    hucreler = nb.get("cells")
    if hucreler is None and isinstance(nb.get("worksheets"), list):
        hucreler = [c for ws in nb["worksheets"] if isinstance(ws, dict) for c in (ws.get("cells") or [])]
    if not isinstance(hucreler, list):
        return False, "gecersiz ipynb (cells listesi yok)"
    return True, "ok"


def intake_dogrula(path: Path):
    """Tur imzasi / bozukluk / sifreli OLE / makro / zip-bomb on kontrolu -> (kabul, neden)."""
    path = Path(path)
    try:
        if not path.is_file():
            return False, "dosya yok"
        boyut = path.stat().st_size
    except OSError as e:
        return False, f"okunamadi: {e}"
    if boyut == 0:
        return False, "bos dosya (0 byte)"
    ext = path.suffix.lower()
    if ext not in DESTEKLENEN:
        return False, f"desteklenmeyen uzanti: {ext or '(yok)'}"
    try:
        with open(path, "rb") as f:
            bas = f.read(8)
    except OSError as e:
        return False, f"okunamadi: {e}"
    if ext == ".xls":
        # eski OLE .xls: D0 CF 11 E0 basligi bu bicim icin GECERLI (reddedilmez);
        # belirleyici olan python-calamine ile acilabilmesidir. gizlilik_tara.dosya_denetle
        # OLE'yi reddettigi icin .xls'te bu kaplama UYGULANMAZ.
        kabul, neden = _calamine_ac_denetle(path, ".xls")
        if not kabul:
            return False, neden
        return True, "ok"
    if ext == ".ppt":
        # eski PowerPoint (OLE/CFB): tam OLE imzasi (D0CF11E0A1B11AE1) + boyut > 0 (ustte) yeterli.
        # COM ile acilabilirlik intake'te DENENMEZ (pahali: Office baslatir); bozuk dosya
        # donusumde COM hatasi -> metin_donustur ikili katalog + hata loglar.
        if bas[:8] != OLE_TAM_IMZA:
            if bas[:4] == OLE_IMZA:
                return False, "gecersiz ppt: eksik OLE imzasi (D0 CF 11 E0 A1 B1 1A E1 bekleniyordu)"
            return False, "gecersiz ppt: OLE imzasi yok (D0 CF 11 E0 A1 B1 1A E1 bekleniyordu)"
        return True, "ok"
    if ext == ".ods":
        # ODS = zip: PK + content.xml + zip-bomb denetimi; ardindan calamine ile acilis
        kabul, neden = zip_denetle(path, "content.xml")
        if not kabul:
            return False, neden
        kabul, neden = _calamine_ac_denetle(path, ".ods")
        if not kabul:
            return False, neden
        g = _gizlilik_denetle(path)  # zip-bomb vb. (OLE .ods'te zaten reddedildi)
        if g:
            return False, g
        return True, "ok"
    if ext in ZIP_TURLERI:
        kabul, neden = zip_denetle(path, BEKLENEN_IC[ext])
        if not kabul:
            return False, neden
    elif ext == ".ipynb":
        kabul, neden = _ipynb_on_kontrol(path)
        if not kabul:
            return False, neden
    else:
        kabul, neden = _metin_on_kontrol(path)
        if not kabul:
            return False, neden
    # U4 gizlilik_tara.dosya_denetle varsa onun karari da baglayici (red -> red)
    g = _gizlilik_denetle(path)
    if g:
        return False, g
    return True, "ok"


# --------------------------------------------------------------------------- #
# XLSX: tarih/sayi bicimi (ortak) + yapisal cozumleme (A ve B yolu ortak)
# --------------------------------------------------------------------------- #
_YERLESIK_FMT = {14: "date", 15: "date", 16: "date", 17: "date", 18: "time", 19: "time",
                 20: "time", 21: "time", 22: "datetime", 45: "time", 46: "time", 47: "time"}
for _i in list(range(27, 37)) + list(range(50, 59)):
    _YERLESIK_FMT[_i] = "date"


def _ozel_fmt_turu(kod: str):
    """Ozel sayi bicimi kodundan 'date'|'time'|'datetime'|None (iyi gayret)."""
    kod = (kod or "").split(";")[0]
    temiz, i = [], 0
    while i < len(kod):
        ch = kod[i]
        if ch == '"':
            j = kod.find('"', i + 1)
            i = len(kod) if j < 0 else j + 1
        elif ch == "[":
            j = kod.find("]", i + 1)
            i = len(kod) if j < 0 else j + 1
        elif ch in "\\_*":
            i += 2
        else:
            temiz.append(ch)
            i += 1
    s = "".join(temiz).lower()
    harf = set(re.findall(r"[a-z]", s))
    if not harf:
        return None
    if "y" in harf or "d" in harf:
        return "datetime" if ("h" in harf or "s" in harf) else "date"
    if "h" in harf or "s" in harf:
        return "time"
    if "m" in harf:
        return "date"
    return None


_YERLESIK_KOD = {
    0: "General", 1: "0", 2: "0.00", 3: "#,##0", 4: "#,##0.00", 9: "0%", 10: "0.00%",
    11: "0.00E+00", 12: "# ?/?", 13: "# ??/??", 37: "#,##0 ;(#,##0)", 38: "#,##0 ;[Red](#,##0)",
    39: "#,##0.00;(#,##0.00)", 40: "#,##0.00;[Red](#,##0.00)", 48: "##0.0E+0", 49: "@",
}


def _sayi_bicimle(deger, kod):
    """Sayisal degeri Excel sayi bicim koduna gore Turkce yerel bicimde metne cevirir.

    Yuzde (0.125 + '0.0%' -> '12,5%'), binlik ('#,##0' -> '1.234'), para ('$#,##0.00' ->
    '$1.234,50', '₺#,##0.00' -> '₺1.234,50'), ondalik ('0.00' -> '3,14'), ondalikli binlik
    ('#,##0.00' -> '1.234,50'). Binlik ayirici '.', ondalik ',' (TR yerel); yuvarlama
    ROUND_HALF_UP. General/@ (metin)/tarih-saat kodlari/bilimsel (E+)/bilinmeyen kodlar ->
    None (cagiran ham degeri kullanir). Tarih tespiti _ozel_fmt_turu ile korunur.
    """
    if not kod or deger is None:
        return None
    kod = str(kod).strip()
    if not kod or kod.lower() == "general" or kod == "@":
        return None
    if _ozel_fmt_turu(kod) is not None:
        return None
    bolum = kod.split(";")[0]
    if re.search(r"[eE][+-]", re.sub(r'"[^"]*"', "", bolum)):
        return None
    prefix, suffix, core = [], [], []
    gorulen_yer = False
    yuzde = 0
    i, n = 0, len(bolum)
    while i < n:
        ch = bolum[i]
        if ch == '"':
            j = bolum.find('"', i + 1)
            lit = bolum[i + 1:] if j < 0 else bolum[i + 1:j]
            i = n if j < 0 else j + 1
            (suffix if gorulen_yer else prefix).append(lit)
            continue
        if ch == "[":
            j = bolum.find("]", i + 1)
            ic = bolum[i + 1:] if j < 0 else bolum[i + 1:j]
            i = n if j < 0 else j + 1
            if ic.startswith("$"):
                simge = ic[1:].split("-", 1)[0]
                if simge:
                    (suffix if gorulen_yer else prefix).append(simge)
            # renk/kosul ([Red], [>=100]) yoksayilir
            continue
        if ch == "\\":
            if i + 1 < n:
                (suffix if gorulen_yer else prefix).append(bolum[i + 1])
            i += 2
            continue
        if ch in "_*":
            i += 2
            continue
        if ch == "%":
            yuzde += 1
            (suffix if gorulen_yer else prefix).append("%")
            i += 1
            continue
        if ch in "0#?.,":
            gorulen_yer = True
            core.append(ch)
            i += 1
            continue
        (suffix if gorulen_yer else prefix).append(ch)
        i += 1
    cekirdek = "".join(core)
    if not gorulen_yer or not re.search(r"[0#?]", cekirdek):
        return None
    if "." in cekirdek:
        tam_kisim, _, kesir_kisim = cekirdek.partition(".")
    else:
        tam_kisim, kesir_kisim = cekirdek, ""
    binlik = "," in tam_kisim
    kesir_yer = re.sub(r"[^0#?]", "", kesir_kisim)
    ondalik = len(kesir_yer)
    istege_baglio = "#" in kesir_yer
    zorunlu = kesir_yer.count("0")
    try:
        deger_f = float(deger)
    except (TypeError, ValueError):
        return None
    if deger_f != deger_f or deger_f in (float("inf"), float("-inf")):
        return None
    if yuzde:
        deger_f *= 100 ** yuzde
    try:
        import decimal as _dec
        d = _dec.Decimal(str(abs(deger_f))).quantize(_dec.Decimal(1).scaleb(-ondalik),
                                                     rounding=_dec.ROUND_HALF_UP)
        ham = f"{d:,.{ondalik}f}"
        sifir_mi = (d == 0)
    except Exception:
        ham = f"{abs(deger_f):,.{ondalik}f}"
        sifir_mi = abs(deger_f) < 0.5 * (10 ** -ondalik)
    negatif = deger_f < 0 and not sifir_mi
    if not binlik:
        ham = ham.replace(",", "")
    if istege_baglio and ondalik > zorunlu:
        tam_s, _, kes_s = ham.partition(".")
        while len(kes_s) > zorunlu and kes_s.endswith("0"):
            kes_s = kes_s[:-1]
        ham = tam_s + ("." + kes_s if kes_s else "")
    # TR yerel bicim: binlik '.', ondalik ','
    ham = ham.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    metin = "".join(prefix) + ham + "".join(suffix)
    if negatif:
        metin = "-" + metin
    return re.sub(r"\s{2,}", " ", metin).strip()


class Stiller:
    """cellXfs -> sayi bicimi turu ('date'/'time'/'datetime'/None) ve bicim kodu."""

    def __init__(self, xfs=None, ozel=None):
        self.xfs = xfs or []
        self.ozel = ozel or {}
        self._cache = {}
        self._kod_cache = {}

    def kod(self, s_idx):
        """Stil indeksinin sayi bicim kodu (ozel formatCode ya da yerlesik kod; yoksa None)."""
        if s_idx is None or s_idx == "":
            return None
        try:
            i = int(s_idx)
        except (TypeError, ValueError):
            return None
        if i in self._kod_cache:
            return self._kod_cache[i]
        kod = None
        if 0 <= i < len(self.xfs):
            nf = self.xfs[i]
            if nf in self.ozel:
                kod = self.ozel[nf]
            else:
                kod = _YERLESIK_KOD.get(nf)
        self._kod_cache[i] = kod
        return kod

    def tur(self, s_idx):
        if s_idx is None or s_idx == "":
            return None
        try:
            i = int(s_idx)
        except (TypeError, ValueError):
            return None
        if i in self._cache:
            return self._cache[i]
        sonuc = None
        if 0 <= i < len(self.xfs):
            nf = self.xfs[i]
            if nf in self.ozel:
                sonuc = _ozel_fmt_turu(self.ozel[nf])
            else:
                sonuc = _YERLESIK_FMT.get(nf)
        self._cache[i] = sonuc
        return sonuc


def _stiller_coz(sroot) -> Stiller:
    ozel, xfs = {}, []
    for el in sroot:
        lt = _yerel(el.tag)
        if lt == "numFmts":
            for nf in el:
                if _yerel(nf.tag) == "numFmt":
                    try:
                        ozel[int(nf.get("numFmtId"))] = nf.get("formatCode") or ""
                    except (TypeError, ValueError):
                        pass
        elif lt == "cellXfs":
            for xf in el:
                if _yerel(xf.tag) == "xf":
                    try:
                        xfs.append(int(xf.get("numFmtId") or 0))
                    except ValueError:
                        xfs.append(0)
    return Stiller(xfs, ozel)


def _excel_tarih(seri: float, date1904: bool = False) -> datetime.datetime:
    """Excel seri numarasini tarihe cevir (1900 sisteminde 60 oncesi Lotus duzeltmesi)."""
    if date1904:
        seri += 1462
    gun = int(seri)
    frak = seri - gun
    taban = datetime.datetime(1899, 12, 31) if gun < 60 else datetime.datetime(1899, 12, 30)
    return taban + datetime.timedelta(days=gun, seconds=round(frak * 86400))


def _tarih_metin(dt: datetime.datetime) -> str:
    if dt.hour == 0 and dt.minute == 0 and dt.second == 0:
        return dt.strftime("%Y-%m-%d")
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _saat_metin(dt: datetime.datetime) -> str:
    return dt.strftime("%H:%M:%S") if dt.second else dt.strftime("%H:%M")


def _seri_metin(seri: float, tur: str, date1904: bool = False) -> str:
    dt = _excel_tarih(seri, date1904)
    if tur == "time":
        return _saat_metin(dt)
    if tur == "date":
        return dt.strftime("%Y-%m-%d")
    return _tarih_metin(dt)


def _rels_oku(z, adlar: set, rels_yol: str) -> dict:
    """rels dosyasi -> {Id: (Type, Target)}; yoksa/bozuksa bos sozluk."""
    rmap = {}
    if rels_yol not in adlar:
        return rmap
    try:
        rroot = _xml_fromstring(z.read(rels_yol))
        for rel in rroot:
            if _yerel(rel.tag) == "Relationship":
                rmap[rel.get("Id")] = (rel.get("Type") or "", rel.get("Target") or "")
    except Exception:
        return {}
    return rmap


def _attr_rid(el, ad: str):
    """relationships namespace'li oznitelik: r:id / r:embed / r:link."""
    for k, v in el.attrib.items():
        kl = k.lower()
        if kl == f"r:{ad}" or (kl.endswith("}" + ad) and "relationships" in kl):
            return v
    return None


def _hedef_coz(dizin: str, hedef: str) -> str:
    t = (hedef or "").replace("\\", "/")
    if t.startswith("/"):
        return t.lstrip("/")
    return posixpath.normpath(posixpath.join(dizin, t))


# --------------------------------------------------------------------------- #
# Office 2014+ chartEx (waterfall/treemap/sunburst...) — basit cozucu
# --------------------------------------------------------------------------- #
def _chartex_xml_coz(xml_bytes: bytes, ad: str = "chartEx") -> list:
    """chartEx XML (cx:chartSpace) -> grafik sozlukleri; cozulemezse '_fallback' sozlugu.

    Baslik (cx:title -> a:t/cx:v), tur (cx:series@layoutId: waterfall/treemap/sunburst/...),
    seri adi (cx:ser/cx:tx -> cx:v ya da cx:f), kategoriler (cx:data/cx:strDim) ve degerler
    (cx:data/cx:numDim) cx:pt degerlerinden; onbellek yoksa cx:f referansi '(kaynak: ...)'.
    """
    baslik, tur, seriler, kategoriler, kat_ref = "", "", [], [], None
    try:
        root = _xml_fromstring(xml_bytes)
        title_el = next((x for x in root.iter() if _yerel(x.tag) == "title"), None)
        if title_el is not None:
            baslik = _chart_baslik(title_el)
            if not baslik:
                parca = [x.text for x in title_el.iter() if _yerel(x.tag) == "v" and x.text]
                baslik = re.sub(r"\s+", " ", " ".join(parca)).strip()
        veriler = {}
        for d in root.iter():
            if _yerel(d.tag) != "data":
                continue
            did = d.get("id")
            if did is None:
                continue
            kat, k_ref, deger, ref = [], None, [], None
            for dim in d.iter():
                lt = _yerel(dim.tag)
                if lt not in ("strDim", "numDim"):
                    continue
                f_el = next((x for x in dim.iter() if _yerel(x.tag) == "f" and (x.text or "").strip()), None)
                f_ref = f_el.text.strip() if f_el is not None else None
                pts = []
                for pt in dim.iter():
                    if _yerel(pt.tag) != "pt":
                        continue
                    try:
                        idx = int(pt.get("idx") or len(pts))
                    except ValueError:
                        idx = len(pts)
                    pts.append((idx, (pt.text or "").strip()))
                pts.sort(key=lambda t: t[0])
                vals = [v for _i, v in pts]
                if lt == "strDim":
                    if not kat:
                        kat, k_ref = vals, f_ref
                else:
                    if not deger:
                        deger, ref = vals, f_ref
            veriler[did] = {"kats": kat, "kat_ref": k_ref, "degerler": deger, "ref": ref}
        for ser in root.iter():
            if _yerel(ser.tag) != "series":
                continue
            if not tur:
                tur = ser.get("layoutId") or ""
            ad_s = ""
            tx = next((x for x in ser if _yerel(x.tag) == "tx"), None)
            if tx is not None:
                v_el = next((x for x in tx.iter() if _yerel(x.tag) == "v" and (x.text or "").strip()), None)
                if v_el is not None:
                    ad_s = v_el.text.strip()
                else:
                    f_el = next((x for x in tx.iter() if _yerel(x.tag) == "f" and (x.text or "").strip()), None)
                    if f_el is not None:
                        ad_s = f"({f_el.text.strip()})"
            did_el = next((x for x in ser if _yerel(x.tag) == "dataId"), None)
            did = did_el.get("val") if did_el is not None else None
            dv = veriler.get(did)
            if dv is None and len(veriler) == 1:
                dv = next(iter(veriler.values()))
            dv = dv or {}
            if not kategoriler and dv.get("kats"):
                kategoriler, kat_ref = list(dv["kats"]), dv.get("kat_ref")
            seriler.append({"ad": ad_s, "ad_ref": None,
                            "degerler": list(dv.get("degerler") or []),
                            "ref": None if dv.get("degerler") else dv.get("ref")})
    except Exception:
        baslik, tur, seriler, kategoriler = "", "", [], []
    if not tur:
        tur = "chartEx"
    if not seriler:
        return [{"baslik": baslik, "tur": tur, "kategoriler": kategoriler, "seriler": [],
                 "_fallback": True, "ad": ad}]
    return [{"baslik": baslik, "tur": tur, "kategori_ekseni": "", "deger_ekseni": "",
             "kategoriler": kategoriler, "kat_ref": kat_ref, "seriler": seriler}]


# --------------------------------------------------------------------------- #
# Pivot tablolar: pivotTable*.xml + pivotCacheDefinition*.xml -> ozet
# --------------------------------------------------------------------------- #
def _pivot_cache_haritasi(wb, rels: dict, hedef_fn) -> dict:
    """workbook.xml <pivotCaches><pivotCache cacheId r:id> -> {cacheId: cacheDefinition yolu}."""
    harita = {}
    try:
        for el in wb.iter():
            if _yerel(el.tag) != "pivotCache":
                continue
            try:
                cid = int(el.get("cacheId") or -1)
            except (TypeError, ValueError):
                continue
            rid = _rid_bul(el)
            hedef = rels.get(rid) if rid else None
            if hedef:
                harita[cid] = hedef_fn(hedef)
    except Exception:
        pass
    return harita


def _xlsx_pivot_coz(z, adlar: set, pivot_yolu: str, cache_haritasi: dict) -> dict:
    """pivotTable*.xml + pivotCacheDefinition*.xml -> {ad, kaynak, satirlar, sutunlar, degerler[, filtreler]}."""
    ad = posixpath.splitext(posixpath.basename(pivot_yolu))[0]
    try:
        proot = _xml_fromstring(z.read(pivot_yolu))
    except Exception:
        return {"ad": ad, "kaynak": "", "satirlar": [], "sutunlar": [], "degerler": []}
    pdef = proot if _yerel(proot.tag) == "pivotTableDefinition" else next(
        (x for x in proot.iter() if _yerel(x.tag) == "pivotTableDefinition"), proot)
    ad = pdef.get("name") or ad
    dizin, taban = posixpath.split(pivot_yolu)
    rmap = _rels_oku(z, adlar, posixpath.join(dizin, "_rels", taban + ".rels"))
    cache_yolu = None
    for _rid, (tip, hedef) in rmap.items():
        if tip.endswith("/pivotCacheDefinition"):
            cache_yolu = _hedef_coz(dizin, hedef)
            break
    if (not cache_yolu or cache_yolu not in adlar) and cache_haritasi:
        try:
            cid = int(pdef.get("cacheId") or -1)
        except (TypeError, ValueError):
            cid = -1
        cache_yolu = cache_haritasi.get(cid)
    alan_adlari, kaynak = [], ""
    if cache_yolu and cache_yolu in adlar:
        try:
            croot = _xml_fromstring(z.read(cache_yolu))
            for x in croot.iter():
                lt = _yerel(x.tag)
                if lt == "worksheetSource":
                    s_ad, ref = x.get("sheet") or "", x.get("ref") or ""
                    kaynak = f"{s_ad}!{ref}".strip("!") if (s_ad or ref) else ""
                elif lt == "cacheField":
                    alan_adlari.append(x.get("name") or f"Alan {len(alan_adlari) + 1}")
        except Exception:
            pass

    def _alan(i):
        try:
            i = int(i)
        except (TypeError, ValueError):
            return ""
        return alan_adlari[i] if 0 <= i < len(alan_adlari) else f"Alan {i}"

    satirlar, sutunlar, filtreler, degerler = [], [], [], []
    for x in pdef:
        lt = _yerel(x.tag)
        if lt == "rowFields":
            satirlar = [a for a in (_alan(f.get("x")) for f in x if _yerel(f.tag) == "field") if a]
        elif lt == "colFields":
            sutunlar = [a for a in (_alan(f.get("x")) for f in x if _yerel(f.tag) == "field") if a]
        elif lt == "pageFields":
            filtreler = [a for a in (_alan(f.get("fld")) for f in x if _yerel(f.tag) == "pageField") if a]
        elif lt == "dataFields":
            for df in x:
                if _yerel(df.tag) != "dataField":
                    continue
                islev = (df.get("subtotal") or "sum").strip().lower()
                alan = _alan(df.get("fld"))
                oge = {"alan": alan, "islev": islev}
                etiket = (df.get("name") or "").strip()
                if etiket and etiket != alan:
                    oge["etiket"] = etiket
                degerler.append(oge)
    sonuc = {"ad": ad, "kaynak": kaynak, "satirlar": satirlar, "sutunlar": sutunlar,
             "degerler": degerler}
    if filtreler:
        sonuc["filtreler"] = filtreler
    return sonuc


def _pivot_md_satirlari(p: dict) -> list:
    """Pivot ozeti -> '- PivotTable1 (kaynak Veri!A1:D20): satır Bölge; değer SUM(Satış)'."""
    parca = []
    if p.get("satirlar"):
        parca.append("satır " + ", ".join(p["satirlar"]))
    if p.get("sutunlar"):
        parca.append("sütun " + ", ".join(p["sutunlar"]))
    if p.get("filtreler"):
        parca.append("filtre " + ", ".join(p["filtreler"]))
    if p.get("degerler"):
        parca.append("değer " + ", ".join(
            f"{str(d.get('islev') or 'sum').upper()}({d.get('alan') or '?'})" for d in p["degerler"]))
    bas = f"- {p.get('ad') or 'Pivot'} (kaynak {p.get('kaynak') or '(kaynak bilinmiyor)'})"
    return [bas + (": " + "; ".join(parca) if parca else "")]


# --------------------------------------------------------------------------- #
# Veri dogrulama + kosullu bicimlendirme md satirlari
# --------------------------------------------------------------------------- #
_DV_TURLERI = {"list": "liste", "whole": "tam sayı", "decimal": "ondalık", "date": "tarih",
               "time": "saat", "textLength": "metin uzunluğu", "custom": "özel formül"}
_DV_OPLAR = {"between": "", "notBetween": "arasında değil: ", "equal": "=", "notEqual": "≠",
             "greaterThan": ">", "lessThan": "<", "greaterThanOrEqual": "≥",
             "lessThanOrEqual": "≤"}


def _dv_md_satiri(v: dict) -> str:
    """DataValidation ozeti -> '- B2:B10: liste (Evet, Hayır)' / '- C2:C10: tam sayı (1–100)'."""
    tur = v.get("type") or ""
    tur_txt = _DV_TURLERI.get(tur, tur or "?")
    f1 = (v.get("formula1") or "").strip()
    f2 = (v.get("formula2") or "").strip()
    op = v.get("operator") or "between"
    ek = ""
    if tur == "list" and f1:
        if len(f1) >= 2 and f1[0] == '"' and f1[-1] == '"':
            ek = f1[1:-1].replace(",", ", ")
        else:
            ek = f1
    elif tur == "custom" and f1:
        ek = f1
    elif f1 and f2:
        if op == "notBetween":
            ek = f"{f1}–{f2} arasında değil"
        elif op == "between":
            ek = f"{f1}–{f2}"
        else:
            ek = f"{_DV_OPLAR.get(op, op + ' ')}{f1}, {f2}"
    elif f1:
        if op in ("between", "notBetween"):
            ek = f1
        else:
            ek = f"{_DV_OPLAR.get(op, (op + ' ') if op else '')}{f1}"
    return f"- {v.get('sqref') or '?'}: {tur_txt}" + (f" ({ek})" if ek else "")


def _cf_md_satiri(c: dict) -> str:
    """ConditionalFormatting kurali -> '- A1:A10: cellIs greaterThan 5' / '- B1:B10: colorScale'."""
    parca = [str(c.get("type") or "?")]
    if c.get("operator"):
        parca.append(str(c["operator"]))
    for f in (c.get("formula") or []):
        if f not in (None, ""):
            parca.append(str(f))
    return f"- {c.get('sqref') or '?'}: " + " ".join(parca)


def _xlsx_cizim_coz(z, adlar: set, cizim_yolu: str):
    """drawing XML -> (charts ham sozlukler, images [{veri,uzanti,alt}], chart_paths)."""
    grafikler, gorseller, chart_paths = [], [], []
    if cizim_yolu not in adlar:
        return grafikler, gorseller, chart_paths
    dizin, taban = posixpath.split(cizim_yolu)
    rmap = _rels_oku(z, adlar, posixpath.join(dizin, "_rels", taban + ".rels"))
    try:
        droot = _xml_fromstring(z.read(cizim_yolu))
    except Exception:
        return grafikler, gorseller, chart_paths
    for el in droot.iter():
        lt = _yerel(el.tag)
        if lt == "chart":
            rid = _rid_bul(el)
            if not rid or rid not in rmap:
                continue
            _tip, hedef = rmap[rid]
            yol = _hedef_coz(dizin, hedef)
            if yol not in adlar:
                continue
            chart_paths.append(yol)
            try:
                ham_g = z.read(yol)
                if "chartex" in yol.lower() or b"chartex" in ham_g[:800].lower():
                    grafikler.extend(_chartex_xml_coz(ham_g, yol))
                else:
                    grafikler.extend(_chart_xml_coz(ham_g))
            except Exception:
                pass
        elif lt == "pic":
            blip = next((x for x in el.iter() if _yerel(x.tag) == "blip"), None)
            if blip is None:
                continue
            rid = _attr_rid(blip, "embed")
            if not rid or rid not in rmap:
                continue
            _tip, hedef = rmap[rid]
            yol = _hedef_coz(dizin, hedef)
            if yol not in adlar:
                continue
            try:
                veri = z.read(yol)
            except Exception:
                continue
            alt = ""
            cn = next((x for x in el.iter() if _yerel(x.tag) == "cNvPr"), None)
            if cn is not None:
                alt = (cn.get("descr") or cn.get("title") or "").strip()
                if alt.lower() in ("picture", "image", "resim", "görsel", "gorsel", "şekil", "sekil"):
                    alt = ""
                if not alt:
                    ad = (cn.get("name") or "").strip()
                    alt = "" if ad.lower().startswith(("image", "picture", "resim", "görsel", "gorsel")) else ad
            uzanti = posixpath.splitext(yol)[1].lstrip(".").lower() or "bin"
            gorseller.append({"veri": veri, "uzanti": uzanti, "alt": alt})
    return grafikler, gorseller, chart_paths


def _xlsx_sayfa_yapi(z, adlar: set, target: str) -> dict:
    """Bir sayfanin yapisal bilgisi: merges, comments{coord: metin}, tables[(ad,ref)],
    charts (ham grafik sozlukleri), images ([{veri,uzanti,alt}]), chart_paths,
    validations, conditional_formats, column_widths, row_heights, pivot_yolleri."""
    sonuc = {"merges": [], "comments": {}, "tables": [], "charts": [], "images": [],
             "chart_paths": [], "validations": [], "conditional_formats": [],
             "column_widths": [], "row_heights": [], "pivot_yolleri": []}
    if target not in adlar:
        return sonuc
    dizin, taban = posixpath.split(target)
    rmap = _rels_oku(z, adlar, posixpath.join(dizin, "_rels", taban + ".rels"))

    def _coz(t):
        return _hedef_coz(dizin, t)

    tablo_ridleri, cizim_ridleri = [], []
    cf_sqref = None
    with z.open(target) as f:
        for olay, el in _xml_iterparse(f, events=("start", "end")):
            lt = _yerel(el.tag)
            if olay == "start":
                if lt == "conditionalFormatting":
                    cf_sqref = el.get("sqref") or ""
                continue
            if lt == "mergeCell":
                ref = el.get("ref")
                if ref:
                    sonuc["merges"].append(ref)
            elif lt == "tablePart":
                rid = _rid_bul(el)
                if rid:
                    tablo_ridleri.append(rid)
            elif lt == "drawing":
                rid = _rid_bul(el)
                if rid:
                    cizim_ridleri.append(rid)
            elif lt == "dataValidation":
                dv = {"sqref": el.get("sqref") or "", "type": el.get("type") or ""}
                if el.get("operator"):
                    dv["operator"] = el.get("operator")
                if el.get("showDropDown") in ("1", "true"):
                    dv["showDropDown"] = True
                for ch in el:
                    clt = _yerel(ch.tag)
                    if clt in ("formula1", "formula2") and (ch.text or "").strip():
                        dv[clt] = ch.text.strip()
                if dv["sqref"] or dv["type"]:
                    sonuc["validations"].append(dv)
            elif lt == "cfRule":
                cf = {"sqref": cf_sqref or "", "type": el.get("type") or ""}
                if el.get("operator"):
                    cf["operator"] = el.get("operator")
                for ch in el:
                    if _yerel(ch.tag) == "formula" and (ch.text or "").strip():
                        cf.setdefault("formula", []).append(ch.text.strip())
                if cf["sqref"] or cf["type"]:
                    sonuc["conditional_formats"].append(cf)
            elif lt == "conditionalFormatting":
                cf_sqref = None
            elif lt == "col":
                try:
                    w = float(el.get("width"))
                except (TypeError, ValueError):
                    w = None
                if w is not None and len(sonuc["column_widths"]) < 200:
                    try:
                        cm = int(el.get("min") or 0)
                        cx = int(el.get("max") or cm)
                    except (TypeError, ValueError):
                        cm = cx = 0
                    oge = {"min": cm, "max": cx, "width": w}
                    if el.get("customWidth") in ("1", "true"):
                        oge["custom"] = True
                    sonuc["column_widths"].append(oge)
            elif lt == "row":
                if el.get("customHeight") in ("1", "true") and el.get("ht") is not None:
                    try:
                        r_no = int(el.get("r") or 0)
                        ht = float(el.get("ht"))
                    except (TypeError, ValueError):
                        r_no, ht = 0, None
                    if ht is not None and len(sonuc["row_heights"]) < 200:
                        sonuc["row_heights"].append({"row": r_no, "height": ht})
            # formül yapraklari (formula1/2, formula) ust dugumde okunacagi icin temizlenmez
            if lt not in ("formula1", "formula2", "formula"):
                el.clear()
    for rid in tablo_ridleri:
        if rid not in rmap:
            continue
        _, hedef = rmap[rid]
        yol = _coz(hedef)
        if yol in adlar:
            try:
                troot = _xml_fromstring(z.read(yol))
                sonuc["tables"].append((troot.get("displayName") or troot.get("name") or "Tablo",
                                        troot.get("ref") or ""))
            except Exception:
                pass
    for rid in cizim_ridleri:
        if rid not in rmap:
            continue
        _tip, hedef = rmap[rid]
        grafikler, gorseller, yollar = _xlsx_cizim_coz(z, adlar, _coz(hedef))
        sonuc["charts"].extend(grafikler)
        sonuc["images"].extend(gorseller)
        sonuc["chart_paths"].extend(yollar)
    # Hucre yorumlari: standart xl/commentsN.xml'de <comment> dugumleri <commentList> altindadir
    # (ayni zamanda xl/comments/commentN.xml yolu da olabilir) -> tum torunlari gez.
    for _rid, (tip, hedef) in rmap.items():
        if not tip.endswith("/comments"):
            continue
        yol = _coz(hedef)
        if yol not in adlar:
            continue
        try:
            croot = _xml_fromstring(z.read(yol))
        except Exception:
            continue
        for c in croot.iter():
            if _yerel(c.tag) != "comment":
                continue
            ref = c.get("ref") or ""
            parcalar = [p.text for p in c.iter() if _yerel(p.tag) == "t" and p.text]
            if ref:
                sonuc["comments"][ref] = re.sub(r"\s+", " ", " ".join(parcalar)).strip()
    for _rid, (tip, hedef) in rmap.items():
        if tip.endswith("/pivotTable"):
            yol = _coz(hedef)
            if yol in adlar:
                sonuc["pivot_yolleri"].append(yol)
    return sonuc


def _xlsx_yapi(src: Path) -> dict:
    """workbook.xml + rels + styles.xml: sayfa sirasi/ad/gizlilik/merge/yorum/tablo + adli araliklar."""
    with zipfile.ZipFile(src) as z:
        adlar = set(z.namelist())

        def _oku(ad):
            return _xml_fromstring(z.read(ad)) if ad in adlar else None

        wb = _oku("xl/workbook.xml")
        if wb is None:
            raise ValueError("xl/workbook.xml yok")
        rels = {}
        rroot = _oku("xl/_rels/workbook.xml.rels")
        if rroot is not None:
            for rel in rroot:
                if _yerel(rel.tag) == "Relationship":
                    rels[rel.get("Id")] = rel.get("Target") or ""

        def _hedef(t):
            t = (t or "").replace("\\", "/")
            if t.startswith("/"):
                return t.lstrip("/")
            return posixpath.normpath(posixpath.join("xl", t))

        stil = Stiller()
        sroot = _oku("xl/styles.xml")
        if sroot is not None:
            try:
                stil = _stiller_coz(sroot)
            except Exception:
                pass
        date1904 = False
        sheets_el = None
        dn = []
        for el in wb.iter():
            lt = _yerel(el.tag)
            if lt == "workbookPr" and not date1904:
                date1904 = (el.get("date1904") or "").lower() in ("1", "true")
            elif lt == "sheets" and sheets_el is None:
                sheets_el = el
            elif lt == "definedName":
                ad = el.get("name") or ""
                if ad and not ad.startswith("_xlnm."):
                    dn.append({"name": ad, "ref": (el.text or "").strip()})
        sheets = []
        kullanilan_grafikler = set()
        kullanilan_pivotlar = set()
        cache_haritasi = _pivot_cache_haritasi(wb, rels, _hedef)
        for sh in (list(sheets_el) if sheets_el is not None else []):
            if _yerel(sh.tag) != "sheet":
                continue
            ad = sh.get("name") or f"Sayfa {len(sheets) + 1}"
            state = (sh.get("state") or "visible").lower()
            rid = _rid_bul(sh)
            target = _hedef(rels.get(rid, "")) if rid else ""
            if not target or target not in adlar:
                target = f"xl/worksheets/sheet{len(sheets) + 1}.xml"
            sy = _xlsx_sayfa_yapi(z, adlar, target)
            kullanilan_grafikler.update(sy.get("chart_paths") or [])
            pivot_yolleri = sy.pop("pivot_yolleri", []) or []
            kullanilan_pivotlar.update(pivot_yolleri)
            pivots = []
            for py in pivot_yolleri:
                try:
                    pivots.append(_xlsx_pivot_coz(z, adlar, py, cache_haritasi))
                except Exception:
                    pivots.append({"ad": posixpath.splitext(posixpath.basename(py))[0], "kaynak": "",
                                   "satirlar": [], "sutunlar": [], "degerler": []})
            sheets.append({"name": ad, "state": state, "hidden": state in ("hidden", "veryhidden"),
                           "target": target, "merges": sy["merges"], "comments": sy["comments"],
                           "tables": sy["tables"], "charts": sy["charts"], "images": sy["images"],
                           "validations": sy["validations"],
                           "conditional_formats": sy["conditional_formats"],
                           "column_widths": sy["column_widths"], "row_heights": sy["row_heights"],
                           "pivots": pivots})
        # hicbir sayfanin drawing'ine baglanmamis grafik parcalari (chart + chartEx) -> "## Grafikler"
        serbest_grafikler = []
        for ad in sorted(adlar):
            if ad in kullanilan_grafikler:
                continue
            if re.match(r"^xl/charts/chart\d+\.xml$", ad):
                try:
                    serbest_grafikler.extend(_chart_xml_coz(z.read(ad)))
                except Exception:
                    pass
            elif re.match(r"^xl/charts/chartEx\d+\.xml$", ad):
                try:
                    serbest_grafikler.extend(_chartex_xml_coz(z.read(ad), ad))
                except Exception:
                    serbest_grafikler.append({"baslik": "", "tur": "chartEx", "kategoriler": [],
                                               "seriler": [], "_fallback": True, "ad": ad})
        # hicbir sayfaya baglanmamis pivot tablolar
        serbest_pivotlar = []
        for ad in sorted(adlar):
            if re.match(r"^xl/pivotTables/pivotTable\d+\.xml$", ad) and ad not in kullanilan_pivotlar:
                try:
                    serbest_pivotlar.append(_xlsx_pivot_coz(z, adlar, ad, cache_haritasi))
                except Exception:
                    pass
        return {"sheets": sheets, "defined_names": dn, "date1904": date1904, "stiller": stil,
                "serbest_grafikler": serbest_grafikler, "serbest_pivotlar": serbest_pivotlar}


def _si_metin(el) -> str:
    """sharedStrings <si> / inlineStr <is>: t ve r/t metinleri (rPh fonetik atlanir)."""
    if el is None:
        return ""
    out = []
    for ch in el:
        lt = _yerel(ch.tag)
        if lt == "t":
            out.append(ch.text or "")
        elif lt == "r":
            for t in ch:
                if _yerel(t.tag) == "t":
                    out.append(t.text or "")
    return "".join(out)


def _sayisal_metin(vtext: str, stil: Stiller, s_attr, date1904: bool) -> str:
    """A yolu sayisal hucre: tarih/saat ise tarih metni, degilse sayi bicimi (yuzde/para/...)."""
    tur = stil.tur(s_attr) if stil else None
    if tur:
        try:
            return _seri_metin(float(vtext), tur, date1904)
        except (TypeError, ValueError):
            return vtext
    try:
        deger = float(vtext)
    except (TypeError, ValueError):
        return vtext
    kod = stil.kod(s_attr) if (stil is not None and hasattr(stil, "kod")) else None
    if kod:
        bicim = _sayi_bicimle(deger, kod)
        if bicim is not None:
            return bicim
    return vtext


def _hucre_ham(t: str, vtext, is_el, stil: Stiller, s_attr, paylasilan: list, date1904: bool) -> str:
    """A yolu hucre degeri (formulsuz) -> goruntulenecek metin."""
    if t == "s":
        try:
            idx = int((vtext or "").strip())
        except ValueError:
            return vtext or ""
        return paylasilan[idx] if 0 <= idx < len(paylasilan) else ""
    if t == "inlineStr":
        return _si_metin(is_el) if is_el is not None else ""
    if t == "str":
        return vtext or ""
    if t == "b":
        return "TRUE" if (vtext or "").strip().lower() in ("1", "true") else "FALSE"
    if t == "e":
        return vtext or "#HATA"
    if vtext is None or not vtext.strip():
        return ""
    return _sayisal_metin(vtext, stil, s_attr, date1904)


def _onbellek_metin(t: str, vtext, stil: Stiller, s_attr, date1904: bool) -> str:
    """Formul hucresinin onbellek (<v>) degeri."""
    if vtext is None or vtext == "":
        return ""
    if t == "str":
        return vtext
    if t == "b":
        return "TRUE" if vtext.strip().lower() in ("1", "true") else "FALSE"
    if t == "e":
        return vtext
    return _sayisal_metin(vtext, stil, s_attr, date1904)


def _xlsx_a(src: Path, yapi: dict) -> list:
    """A yolu (stdlib): zipfile + defusedxml iterparse. -> [{'grid': {(r,c): metin}, 'formulas': n}]"""
    stil, date1904 = yapi["stiller"], yapi["date1904"]
    with zipfile.ZipFile(src) as z:
        adlar = set(z.namelist())
        paylasilan = []
        if "xl/sharedStrings.xml" in adlar:
            with z.open("xl/sharedStrings.xml") as f:
                for _, el in _xml_iterparse(f, events=("end",)):
                    lt = _yerel(el.tag)
                    if lt == "si":
                        paylasilan.append(_si_metin(el))
                        el.clear()
                    elif lt == "sst":
                        el.clear()
        sonuc = []
        for sy in yapi["sheets"]:
            grid, formuller = {}, 0
            hedef = sy["target"]
            if hedef in adlar:
                paylasilan_f = {}
                son_satir = 0
                with z.open(hedef) as f:
                    for _, el in _xml_iterparse(f, events=("end",)):
                        lt = _yerel(el.tag)
                        if lt == "row":
                            r_attr = el.get("r")
                            try:
                                r_idx = int(r_attr) if r_attr else son_satir + 1
                            except ValueError:
                                r_idx = son_satir + 1
                            son_satir = r_idx
                            for sira, c in enumerate([x for x in el if _yerel(x.tag) == "c"], 1):
                                ref = c.get("r")
                                if ref:
                                    r, kol = _koord_coz(ref)
                                    if r is None:
                                        r, kol = r_idx, sira
                                else:
                                    r, kol = r_idx, sira
                                t = c.get("t") or "n"
                                s_attr = c.get("s")
                                f_el = v_el = is_el = None
                                for ch in c:
                                    lt2 = _yerel(ch.tag)
                                    if lt2 == "f":
                                        f_el = ch
                                    elif lt2 == "v":
                                        v_el = ch
                                    elif lt2 == "is":
                                        is_el = ch
                                vtext = v_el.text if v_el is not None else None
                                if f_el is not None:
                                    formul = (f_el.text or "").strip()
                                    si = f_el.get("si")
                                    if formul and f_el.get("t") == "shared" and si is not None:
                                        paylasilan_f[si] = formul
                                    if not formul and si is not None:
                                        formul = paylasilan_f.get(si, "")
                                    if formul.startswith("="):
                                        formul = formul[1:]
                                    formul = re.sub(r"\s+", " ", formul).strip()
                                    cache = _onbellek_metin(t, vtext, stil, s_attr, date1904)
                                    if cache != "":
                                        grid[(r, kol)] = f"={formul} (önbellek: {cache})"
                                    else:
                                        grid[(r, kol)] = f"={formul} (önbellek yok)"
                                    formuller += 1
                                else:
                                    deger = _hucre_ham(t, vtext, is_el, stil, s_attr, paylasilan, date1904)
                                    if deger != "":
                                        grid[(r, kol)] = deger
                            el.clear()
                        elif lt in ("sheetData", "worksheet"):
                            el.clear()
            sonuc.append({"grid": grid, "formulas": formuller})
        return sonuc


def _py_deger(v) -> str:
    """openpyxl hucre degerini A yoluyla ayni gorunume cevir."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, datetime.datetime):
        return _tarih_metin(v)
    if isinstance(v, datetime.date):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, datetime.time):
        return v.strftime("%H:%M:%S") if v.second else v.strftime("%H:%M")
    if isinstance(v, datetime.timedelta):
        t = int(v.total_seconds())
        return f"{t // 3600:02d}:{(t % 3600) // 60:02d}:{t % 60:02d}"
    if isinstance(v, float):
        if v != v:
            return "NaN"
        return str(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, str):
        return v
    return str(v)


def _py_hucre_deger(cell) -> str:
    """openpyxl hucre degerini sayi bicimi uygulanmis olarak A yoluyla ayni gorunume cevir."""
    v = getattr(cell, "value", None)
    if v is None:
        return ""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        nf = getattr(cell, "number_format", None) or "General"
        if str(nf).strip().lower() not in ("general", "@"):
            try:
                bicim = _sayi_bicimle(float(v), nf)
            except Exception:
                bicim = None
            if bicim is not None:
                return bicim
    return _py_deger(v)


def _xlsx_b(src: Path, yapi: dict) -> list:
    """B yolu (openpyxl read_only iki gecis: formul + onbellek). Hata verirse cagiran A'ya duser."""
    import openpyxl
    from itertools import zip_longest
    wb = openpyxl.load_workbook(str(src), read_only=True, data_only=False, keep_links=False)
    try:
        wb2 = openpyxl.load_workbook(str(src), read_only=True, data_only=True, keep_links=False)
    except Exception:
        wb.close()
        raise
    try:
        sonuc = []
        for sy in yapi["sheets"]:
            ad = sy["name"]
            grid, formuller = {}, 0
            if ad in wb.sheetnames:
                ws1, ws2 = wb[ad], wb2[ad]
                for satir_no, (row1, row2) in enumerate(
                        zip_longest(ws1.iter_rows(), ws2.iter_rows(), fillvalue=()), 1):
                    for j, c1 in enumerate(row1):
                        v1 = getattr(c1, "value", None)
                        if v1 is None:
                            continue
                        coord = getattr(c1, "coordinate", None)
                        if coord:
                            r, kol = _koord_coz(coord)
                            if r is None:
                                r, kol = satir_no, j + 1
                        else:
                            r, kol = satir_no, j + 1
                        c2 = row2[j] if j < len(row2) else None
                        v2 = getattr(c2, "value", None)
                        formul = None
                        if isinstance(v1, str) and v1.startswith("="):
                            formul = v1[1:]
                        elif hasattr(v1, "text") and not isinstance(v1, (str, bytes)):
                            formul = str(getattr(v1, "text", "") or "")
                        if formul is not None:
                            formul = re.sub(r"\s+", " ", formul.lstrip("=")).strip()
                            cache = _py_hucre_deger(c2) if c2 is not None else ""
                            if cache != "":
                                grid[(r, kol)] = f"={formul} (önbellek: {cache})"
                            else:
                                grid[(r, kol)] = f"={formul} (önbellek yok)"
                            formuller += 1
                        else:
                            deger = _py_hucre_deger(c1)
                            if deger != "":
                                grid[(r, kol)] = deger
            sonuc.append({"grid": grid, "formulas": formuller})
        return sonuc
    finally:
        wb.close()
        wb2.close()


def _sayi(n: int) -> str:
    return f"{int(n):,}".replace(",", ".")


def _xlsx_ref_coz(ref: str, sayfa_gridleri: dict) -> list:
    """'Sayfa Adı'!$A$2:$A$4 / Sheet1!$B$1 -> hucre goruntuleri (bos hucre '')."""
    if not ref or "!" not in str(ref):
        return []
    sayfa, _, aralik = str(ref).rpartition("!")
    sayfa = sayfa.strip()
    if len(sayfa) >= 2 and sayfa[0] == "'" and sayfa[-1] == "'":
        sayfa = sayfa[1:-1].replace("''", "'")
    grid = sayfa_gridleri.get(sayfa)
    if grid is None:
        kat = {str(k).casefold(): v for k, v in sayfa_gridleri.items()}
        grid = kat.get(sayfa.casefold())
    if grid is None:
        return []
    aralik = aralik.replace("$", "").strip()
    a, _, b = aralik.partition(":")
    b = b or a
    r1, c1 = _koord_coz(a)
    r2, c2 = _koord_coz(b)
    if r1 is None or r2 is None:
        return []
    out = []
    for r in range(min(r1, r2), max(r1, r2) + 1):
        for c in range(min(c1, c2), max(c1, c2) + 1):
            out.append(grid.get((r, c), ""))
    return out


def _xlsx_grafik_coz(g: dict, sayfa_gridleri: dict) -> dict:
    """Grafikteki onbelleksiz ref'leri sayfa izgaralarindan coz (openpyxl onbellek yazmaz)."""
    g = dict(g)
    if not g.get("kategoriler") and g.get("kat_ref"):
        g["kategoriler"] = _xlsx_ref_coz(g["kat_ref"], sayfa_gridleri)
    seriler = []
    for idx, s in enumerate(g.get("seriler") or [], 1):
        s = dict(s)
        if not s.get("ad") and s.get("ad_ref"):
            ad = _xlsx_ref_coz(s["ad_ref"], sayfa_gridleri)
            if ad:
                s["ad"] = ad[0]
        if not s.get("degerler") and s.get("ref"):
            s["degerler"] = _xlsx_ref_coz(s["ref"], sayfa_gridleri)
        if not s.get("ad"):
            s["ad"] = f"Seri {idx}"
        seriler.append(s)
    g["seriler"] = seriler
    return g


def _xlsx_merge_basliklar(grid: dict, merges: list, min_r: int, min_c: int, max_c: int) -> list:
    """Baslik satiri (min_r) hucreleri; o satira denk gelen birlesik hucrelerin degerini yayar.

    Or. A1:C1 = 'Satış Raporu' -> headers ['Satış Raporu','Satış Raporu','Satış Raporu', ...].
    """
    headers = [grid.get((min_r, c), "") for c in range(min_c, max_c + 1)]
    for ref in merges or []:
        sol, _, sag = str(ref).partition(":")
        r0, c0 = _koord_coz(sol)
        r1, c1 = _koord_coz(sag) if sag else (r0, c0)
        if r0 is None or r1 is None or c0 is None or c1 is None:
            continue
        if not (min(r0, r1) <= min_r <= max(r0, r1)):
            continue
        deger = grid.get((r0, c0), "")
        for c in range(max(min(c0, c1), min_c), min(max(c0, c1), max_c) + 1):
            headers[c - min_c] = deger
    return headers


def _xlsx_render(slug: str, yapi: dict, sayfalar: list, motor: str, figures_dir=None,
                 motor_notu: str = "") -> dict:
    yz = BlokYazici()
    meta_sheets, tables = [], []
    dn = yapi.get("defined_names") or []
    gk = GorselKutu(slug, figures_dir)
    sayfa_gridleri = {sy["name"]: sf["grid"] for sy, sf in zip(yapi["sheets"], sayfalar)}
    toplam_grafik = 0
    for i, (sy, sf) in enumerate(zip(yapi["sheets"], sayfalar), 1):
        grid, formuller = sf["grid"], sf["formulas"]
        ad = sy["name"]
        kayip_satir = kayip_sutun = 0
        satir_toplam = kolon_toplam = 0
        if grid:
            rs = [r for r, _c in grid]
            cs = [c for _r, c in grid]
            min_r, max_r = min(rs), max(rs)
            min_c, max_c = min(cs), max(cs)
            satir_toplam = max_r - min_r + 1
            kolon_toplam = max_c - min_c + 1
            if satir_toplam > MAKS_SATIR:
                kayip_satir = satir_toplam - MAKS_SATIR
                max_r = min_r + MAKS_SATIR - 1
            if kolon_toplam > MAKS_KOLON:
                kayip_sutun = kolon_toplam - MAKS_KOLON
                max_c = min_c + MAKS_KOLON - 1
            kirpildi = bool(kayip_satir or kayip_sutun)
            aralik = f"{_koord_harf(min_r, min_c)}:{_koord_harf(max_r, max_c)}"
            n_rows, n_cols = max_r - min_r + 1, max_c - min_c + 1
            kolonlar = [_kolon_harf(c) for c in range(min_c, max_c + 1)]
            hdr = "| satır | " + " | ".join(kolonlar) + " |"
            sep = "| --- | " + " | ".join("---" for _ in kolonlar) + " |"
        else:
            aralik, n_rows, n_cols, kirpildi = "", 0, 0, False
            min_r = min_c = max_r = max_c = 0
            hdr = sep = ""
        # grafik + gorseller (sayfa blogunun sonuna eklenir; gorsel dosyalari figures_dir'e yazilir)
        grafikler = [_xlsx_grafik_coz(g, sayfa_gridleri) for g in (sy.get("charts") or [])]
        gorsel_satirlari = []
        for k, gi in enumerate(sy.get("images") or [], 1):
            res = gk.ekle(f"sayfa{i}_gorsel{k}", gi.get("veri") or b"", gi.get("uzanti") or "bin",
                          gi.get("alt") or "")
            gorsel_satirlari.append(res["satir"])
        toplam_grafik += len(grafikler)
        dogrulamalar = list(sy.get("validations") or [])
        kosullu = list(sy.get("conditional_formats") or [])
        pivotlar = list(sy.get("pivots") or [])
        ust = [f"## Sayfa {i}: {ad}"]
        if sy.get("hidden"):
            ust.append("_(gizli sayfa)_")
        if grid:
            bilgi = [f"aralık {aralik}", f"{n_rows} satır × {n_cols} sütun", f"{formuller} formül"]
            ust.append("_(" + " · ".join(bilgi) + ")_")
            if kayip_satir:
                ust.append(f"_(KIRPILDI: {_sayi(satir_toplam)} satırdan {_sayi(MAKS_SATIR)}'i işlendi; "
                           f"{_sayi(kayip_satir)} satır kırpıldı.)_")
            if kayip_sutun:
                ust.append(f"_(KIRPILDI: {_sayi(kolon_toplam)} sütundan {_sayi(MAKS_KOLON)}'ü işlendi; "
                           f"{_sayi(kayip_sutun)} sütun kırpıldı.)_")
        if i == 1 and motor_notu:
            ust.append(f"_(not: {motor_notu})_")
        # bilgi satirlari basligin parcasidir: pipe tablo kesintisiz kalir, bolunmede de yinelenir
        bs = yz.kayit_baslat("\n".join(ust), tekrar=[hdr, sep] if grid else [])
        if grid:
            for r in range(min_r, max_r + 1):
                hucreler = [grid.get((r, c), "") for c in range(min_c, max_c + 1)]
                yz.ekle("| " + str(r) + " | " + " | ".join(_pipe_hucre(h) for h in hucreler) + " |")
            notlar = []
            for ref in sy.get("merges") or []:
                sol, _, _sag = ref.partition(":")
                r0, c0 = _koord_coz(sol)
                if r0 is None:
                    continue
                deger = grid.get((r0, c0), "")
                notlar.append(f"Birleşik hücre: {ref} = {_pipe_hucre(deger) if deger else '(boş)'}")
            for coord, metin in (sy.get("comments") or {}).items():
                if metin:
                    notlar.append(f"Yorum {coord}: {_pipe_hucre(metin)}")
            for tad, tref in sy.get("tables") or []:
                notlar.append(f"Excel tablosu: {tad} ({tref})".replace(" ()", ""))
            if i == 1 and dn:
                for d in dn:
                    notlar.append(f"Adlandırılmış aralık: {d['name']} = {d['ref']}")
            if notlar:
                yz.ekle("")
                for satir in notlar:
                    yz.ekle(satir)
        else:
            if not grafikler and not gorsel_satirlari and not dogrulamalar and not kosullu and not pivotlar:
                yz.ekle("_(boş sayfa)_")
            if i == 1 and dn:
                for d in dn:
                    yz.ekle(f"Adlandırılmış aralık: {d['name']} = {d['ref']}")
        if grafikler:
            yz.ekle("")
            for gi, g in enumerate(grafikler):
                if gi:
                    yz.ekle("")
                for satir in _chart_md_satirlari(g):
                    yz.ekle(satir)
        if gorsel_satirlari:
            yz.ekle("")
            for satir in gorsel_satirlari:
                yz.ekle(satir)
        if dogrulamalar:
            yz.ekle("")
            yz.ekle("### Veri doğrulama")
            for dv in dogrulamalar:
                yz.ekle(_dv_md_satiri(dv))
        if kosullu:
            yz.ekle("")
            yz.ekle("### Koşullu biçimlendirme")
            for cf in kosullu[:20]:
                yz.ekle(_cf_md_satiri(cf))
            if len(kosullu) > 20:
                yz.ekle(f"… {len(kosullu) - 20} kural daha")
        if pivotlar:
            yz.ekle("")
            yz.ekle("### Pivot tablolar")
            for p in pivotlar:
                for satir in _pivot_md_satirlari(p):
                    yz.ekle(satir)
        pages = yz.sayfalar(bs)
        ms = {"no": i, "name": ad, "pages": pages, "range": aralik, "rows": n_rows,
              "cols": n_cols, "formulas": formuller, "hidden": bool(sy.get("hidden"))}
        if sy.get("merges"):
            ms["merges"] = len(sy["merges"])
        if sy.get("comments"):
            ms["comments"] = len(sy["comments"])
        if sy.get("tables"):
            ms["tables"] = [t[0] for t in sy["tables"]]
        if grafikler:
            ms["charts"] = len(grafikler)
        if gorsel_satirlari:
            ms["images"] = len(gorsel_satirlari)
        if dogrulamalar:
            ms["validations"] = dogrulamalar
        if kosullu:
            ms["conditional_formats"] = kosullu[:20]
            if len(kosullu) > 20:
                ms["conditional_formats_total"] = len(kosullu)
        if sy.get("column_widths"):
            ms["column_widths"] = sy["column_widths"][:30]
            if len(sy["column_widths"]) > 30:
                ms["column_widths_total"] = len(sy["column_widths"])
        if sy.get("row_heights"):
            ms["row_heights"] = sy["row_heights"][:20]
            if len(sy["row_heights"]) > 20:
                ms["row_heights_total"] = len(sy["row_heights"])
        if pivotlar:
            ms["pivots"] = pivotlar
        if sy.get("formulas_raw"):
            ms["formulas_raw"] = sy["formulas_raw"]
        if kirpildi:
            ms["truncated"] = {"rows": kayip_satir, "cols": kayip_sutun}
            ms["rows_total"] = satir_toplam
            ms["cols_total"] = kolon_toplam
            if kayip_satir:
                ms["rows_truncated"] = kayip_satir
                ms["kayip_satir"] = kayip_satir
            if kayip_sutun:
                ms["cols_truncated"] = kayip_sutun
                ms["kayip_sutun"] = kayip_sutun
        meta_sheets.append(ms)
        if grid:
            headers = _xlsx_merge_basliklar(grid, sy.get("merges") or [], min_r, min_c, max_c)
            tables.append({
                "table_id": f"{slug}:xlsx:{i}", "kind": "xlsx", "sheet": ad,
                "pages": list(pages), "range": aralik, "headers": headers,
                "n_rows": max(0, n_rows - 1), "n_cols": n_cols, "formulas": formuller,
                "_anchor": ("| satır |", f"## Sayfa {i}: {ad}"),
            })
    # sayfaya baglanmamis grafikler -> kitap sonunda "## Grafikler" blogu
    serbest = [_xlsx_grafik_coz(g, sayfa_gridleri) for g in (yapi.get("serbest_grafikler") or [])]
    serbest_pages = []
    if serbest:
        bs = yz.kayit_baslat("## Grafikler")
        for gi, g in enumerate(serbest):
            if gi:
                yz.ekle("")
            for satir in _chart_md_satirlari(g):
                yz.ekle(satir)
        serbest_pages = yz.sayfalar(bs)
        toplam_grafik += len(serbest)
    # sayfaya baglanmamis pivot tablolar -> "## Pivot tablolar" blogu
    serbest_pivot_pages = []
    serbest_pivot = list(yapi.get("serbest_pivotlar") or [])
    if serbest_pivot:
        bs = yz.kayit_baslat("## Pivot tablolar")
        for p in serbest_pivot:
            for satir in _pivot_md_satirlari(p):
                yz.ekle(satir)
        serbest_pivot_pages = yz.sayfalar(bs)
    md = yz.md(slug)
    md, redakte = redakte_uygula(md)
    meta = {"kind": "xlsx", "redacted": redakte, "engine": motor, "sheets": meta_sheets,
            "gorseller": gk.toplam}
    if dn:
        meta["defined_names"] = dn
    if toplam_grafik:
        meta["charts"] = toplam_grafik
    if serbest_pages:
        meta["free_chart_pages"] = serbest_pages
    if serbest_pivot_pages:
        meta["free_pivot_pages"] = serbest_pivot_pages
    if motor_notu:
        meta["not"] = motor_notu
    return {"md": md, "meta": meta, "tables": tables, "slides": []}


def _xlsx_donustur(src: Path, slug: str, figures_dir=None) -> dict:
    yapi = _xlsx_yapi(src)
    sayfalar, motor = None, "stdlib"
    try:
        import openpyxl  # noqa: F401
        try:
            sayfalar = _xlsx_b(src, yapi)
            motor = "openpyxl"
        except Exception:
            sayfalar = None
    except ImportError:
        sayfalar = None
    if sayfalar is None:
        sayfalar = _xlsx_a(src, yapi)
        motor = "stdlib"
    return _xlsx_render(slug, yapi, sayfalar, motor, figures_dir=figures_dir)


# --------------------------------------------------------------------------- #
# XLS / ODS: python-calamine (B yolu; 0 bagimlilikli Rust calamine cekirdegi)
# --------------------------------------------------------------------------- #
def _calamine_deger(v) -> str:
    """calamine hucre degerini xlsx ile ayni gorunume cevir (tam sayi float -> int)."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, datetime.datetime):
        return _tarih_metin(v)
    if isinstance(v, datetime.date):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, datetime.time):
        return v.strftime("%H:%M:%S") if v.second else v.strftime("%H:%M")
    if isinstance(v, float):
        if v != v:
            return "NaN"
        if v.is_integer() and abs(v) < 1e15:
            return str(int(v))
        return str(v)
    if isinstance(v, int):
        return str(v)
    return str(v)


def _calamine_ac_denetle(path: Path, ext: str):
    """Dosyayi python-calamine ile acmayi dener -> (kabul, neden).

    PasswordError -> 'sifreli xls/ods'; diger hatalar -> 'bozuk xls/ods: ...'.
    python-calamine yoksa -> 'python-calamine yok (.xls/.ods okunamaz)'.
    """
    ad = "xls" if ext == ".xls" else "ods"
    try:
        import python_calamine
    except ImportError:
        return False, "python-calamine yok (.xls/.ods okunamaz)"
    try:
        wb = python_calamine.load_workbook(str(path))
    except Exception as e:
        pw = getattr(python_calamine, "PasswordError", None)
        if type(e).__name__ == "PasswordError" or (isinstance(pw, type) and isinstance(e, pw)):
            return False, f"sifreli {ad}"
        return False, f"bozuk {ad}: {type(e).__name__}: {e}"
    try:
        _ = wb.sheet_names
    except Exception as e:
        return False, f"bozuk {ad}: {type(e).__name__}: {e}"
    finally:
        try:
            wb.close()
        except Exception:
            pass
    return True, "ok"


def _ods_tarih_metin(d: str) -> str:
    d = (d or "").strip()
    if "T" in d:
        gun, _, saat = d.partition("T")
        saat = saat.split(".")[0]
        if saat in ("", "00:00:00", "00:00"):
            return gun
        return f"{gun} {saat}"
    return d


def _ods_hucre_degeri(cell_el) -> str:
    """ODS table-cell -> onbellek degerinin gorunumu (office:value-type'e gore)."""
    ns_o = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"
    nt = cell_el.get(f"{{{ns_o}}}value-type") or ""
    if nt in ("float", "percentage", "currency"):
        v = cell_el.get(f"{{{ns_o}}}value")
        if v is not None:
            try:
                return _calamine_deger(float(v))
            except ValueError:
                return v
    elif nt == "boolean":
        return "TRUE" if (cell_el.get(f"{{{ns_o}}}boolean-value") or "").lower() == "true" else "FALSE"
    elif nt == "date":
        d = cell_el.get(f"{{{ns_o}}}date-value") or ""
        if d:
            return _ods_tarih_metin(d)
    elif nt == "time":
        t = cell_el.get(f"{{{ns_o}}}time-value") or ""
        if t:
            return t
    elif nt == "string":
        s = cell_el.get(f"{{{ns_o}}}string-value")
        if s is not None:
            return s
    parcalar = []
    for p in cell_el.iter():
        if _yerel(p.tag) == "p":
            txt = "".join(p.itertext())
            if txt:
                parcalar.append(txt)
    return "\n".join(parcalar).strip()


def _ods_formul_cevir(ham: str) -> str:
    """ODS/OpenFormula metnini Excel benzeri sozdizimine cevir (of:/oooc:/bastaki '=' atilmis hal).

    [.A2:.B2] -> A2:B2 ; [.A1] -> A1 ; [$Sayfa2.A1:.A3] -> Sayfa2!A1:A3 ; [.$A$1] -> $A$1 ;
    tirnak disindaki ';' arguman ayiricisi -> ',' ; "..." icindeki ';' ve '.' korunur.
    """
    s = (ham or "").strip()
    for onek in ("of:", "oooc:"):
        if s.startswith(onek):
            s = s[len(onek):]
            break
    if s.startswith("="):
        s = s[1:]
    out, i, n, tirnak = [], 0, len(s), False
    while i < n:
        ch = s[i]
        if ch == '"':
            tirnak = not tirnak
            out.append(ch)
            i += 1
            continue
        if not tirnak and ch == "[":
            j = s.find("]", i + 1)
            if j > i:
                ic = s[i + 1:j].strip()
                sheet, coords = None, []
                for p in ic.split(":"):
                    p = p.strip()
                    if "." in p:
                        sol, _, sag = p.rpartition(".")
                        if sol and sheet is None:
                            sheet = sol[1:] if sol.startswith("$") else sol
                        p = sag
                    coords.append(p)
                ref = ":".join(coords)
                if sheet and sheet.strip("'") not in ("", "."):
                    out.append(f"{sheet}!{ref}")
                else:
                    out.append(ref)
                i = j + 1
                continue
        if not tirnak and ch == ";":
            out.append(",")
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _ods_yapi(src: Path) -> dict:
    """ODS content.xml (stdlib zipfile + defusedxml) -> formuller + merges (calamine vermez).

    Doner: {"sayfalar": [ad...], "formuller": {ad: {(r,c): (formul_excel, onbellek)}},
    "formuller_raw": {ad: {koord: ham_formul}}, "merges": {ad: [ref]}}.
    formul: table:formula -> 'of:'/'oooc:' ve bastaki '=' atilir, _ods_formul_cevir ile
    Excel benzeri sozdizimine cevrilir (SUM([.A1:.A2]) -> SUM(A1:A2)); ham hali formulas_raw'ta.
    """
    ns_t = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
    sonuc = {"sayfalar": [], "formuller": {}, "formuller_raw": {}, "merges": {}}
    with zipfile.ZipFile(src) as z:
        adlar = set(z.namelist())
        if "content.xml" not in adlar:
            return sonuc
        root = _xml_fromstring(z.read("content.xml"))
    spreadsheet = next((x for x in root.iter() if _yerel(x.tag) == "spreadsheet"), None)
    if spreadsheet is None:
        return sonuc
    for tablo in spreadsheet:
        if _yerel(tablo.tag) != "table":
            continue
        ad = tablo.get(f"{{{ns_t}}}name") or f"Sayfa {len(sonuc['sayfalar']) + 1}"
        formuller, formuller_raw, merges = {}, {}, []
        satir_no = 0
        for satir in [x for x in tablo.iter() if _yerel(x.tag) == "table-row"]:
            try:
                r_rep = max(1, int(satir.get(f"{{{ns_t}}}number-rows-repeated") or 1))
            except ValueError:
                r_rep = 1
            hucreler = []
            kol_no = 0
            for c in satir:
                lt = _yerel(c.tag)
                if lt not in ("table-cell", "covered-table-cell"):
                    continue
                try:
                    c_rep = max(1, int(c.get(f"{{{ns_t}}}number-columns-repeated") or 1))
                except ValueError:
                    c_rep = 1
                if lt == "table-cell":
                    formul = c.get(f"{{{ns_t}}}formula")
                    if formul:
                        ham_formul = formul.strip()
                        f_metin = _ods_formul_cevir(ham_formul)
                        if satir_no < MAKS_SATIR + 10 and kol_no < MAKS_KOLON + 10:
                            hucreler.append((kol_no, c_rep, f_metin, _ods_hucre_degeri(c), ham_formul))
                    try:
                        cs = int(c.get(f"{{{ns_t}}}number-columns-spanned") or 1)
                        rs2 = int(c.get(f"{{{ns_t}}}number-rows-spanned") or 1)
                    except ValueError:
                        cs = rs2 = 1
                    if (cs > 1 or rs2 > 1) and satir_no < MAKS_SATIR and kol_no < MAKS_KOLON:
                        merges.append(f"{_koord_harf(satir_no + 1, kol_no + 1)}:"
                                      f"{_koord_harf(satir_no + rs2, kol_no + cs)}")
                kol_no += c_rep
                if kol_no > MAKS_KOLON + 50:
                    break
            if hucreler:
                kopya = min(r_rep, max(1, MAKS_SATIR + 10 - satir_no))
                for d in range(kopya):
                    for (c0, c_rep2, f_metin, onbellek, ham_formul) in hucreler:
                        for dc in range(min(c_rep2, MAKS_KOLON + 10)):
                            if c0 + dc < MAKS_KOLON + 10:
                                r_c = satir_no + d + 1
                                c_c = c0 + dc + 1
                                koord = _koord_harf(r_c, c_c)
                                formuller[(r_c, c_c)] = (f_metin, onbellek)
                                formuller_raw[koord] = ham_formul
            satir_no += r_rep
            if satir_no > MAKS_SATIR + 50:
                break
        sonuc["sayfalar"].append(ad)
        sonuc["formuller"][ad] = formuller
        sonuc["formuller_raw"][ad] = formuller_raw
        sonuc["merges"][ad] = merges
    return sonuc


def calamine_donustur(src: Path, slug: str, ext: str = None) -> dict:
    """xls/ods -> xlsx ile ayni bicimde md + meta + tables (motor: calamine).

    - .ods: formüller ve birleşik hücreler content.xml'den (stdlib zipfile+XML) çıkarılır;
      xlsx ile ayni bicimde '=FORMUL (önbellek: DEGER)' yazilir (calamine yalniz deger verir).
    - .xls: calamine formül metni vermez -> md/meta notunda "formül metni yok" belirtilir.
    Doner: {"md","meta","tables","slides":[]}. python-calamine yoksa ValueError.
    """
    src = Path(src)
    ext = (ext or src.suffix or "").lower()
    try:
        import python_calamine
    except ImportError as e:
        raise ValueError("python-calamine yok (.xls/.ods okunamaz)") from e
    try:
        wb = python_calamine.load_workbook(str(src))
    except Exception as e:
        if type(e).__name__ == "PasswordError":
            raise ValueError(f"sifreli {ext.lstrip('.')}") from e
        raise ValueError(f"bozuk {ext.lstrip('.')}: {type(e).__name__}: {e}") from e
    ods = {"sayfalar": [], "formuller": {}, "formuller_raw": {}, "merges": {}}
    motor_notu = ""
    if ext == ".ods":
        try:
            ods = _ods_yapi(src)
        except Exception as e:
            motor_notu = f"ods: formül metni çıkarılamadı ({type(e).__name__}); yalnız değerler"
    elif ext == ".xls":
        motor_notu = "xls: formül metni yok (calamine yalnız değer/önbellek verir); stiller/biçim uygulanmaz"
    sonuc_sayfalar, yapi_sayfalar = [], []
    try:
        adlar = list(wb.sheet_names or [])
        gizli_map = {}
        try:
            for m in (wb.sheets_metadata or []):
                ad = getattr(m, "name", None)
                vis = str(getattr(m, "visible", "") or "").lower()
                gizli_map[ad] = vis.endswith("hidden")  # Hidden + VeryHidden
        except Exception:
            gizli_map = {}
        for sira, ad in enumerate(adlar):
            grid = {}
            merges = []
            try:
                sh = wb.get_sheet_by_name(ad)
                ham = sh.to_python() or []
                bas = getattr(sh, "start", None)
                r0, c0 = (int(bas[0]), int(bas[1])) if (isinstance(bas, (tuple, list)) and len(bas) >= 2) else (0, 0)
                try:
                    mh = sh.merged_cell_ranges
                    if mh:
                        merges = [m for m in mh if isinstance(m, str)]
                except Exception:
                    merges = []
            except Exception:
                ham, r0, c0 = [], 0, 0
            for i, satir in enumerate(ham if isinstance(ham, list) else []):
                hucreler = satir if isinstance(satir, (list, tuple)) else [satir]
                for j, deger in enumerate(hucreler):
                    metin = _calamine_deger(deger)
                    if metin != "":
                        grid[(r0 + i + 1, c0 + j + 1)] = metin
            formuller = 0
            formulas_raw = {}
            if ext == ".ods":
                # sayfa eslemesi: once ad, olmazsa sira
                ods_ad = ad if ad in ods["formuller"] else (
                    ods["sayfalar"][sira] if sira < len(ods["sayfalar"]) else None)
                if ods_ad is not None:
                    for (r, c), (f_metin, onbellek) in (ods["formuller"].get(ods_ad) or {}).items():
                        cache = onbellek if onbellek != "" else grid.get((r, c), "")
                        if cache != "":
                            grid[(r, c)] = f"={f_metin} (önbellek: {cache})"
                        else:
                            grid[(r, c)] = f"={f_metin} (önbellek yok)"
                        formuller += 1
                    formulas_raw = dict(ods.get("formuller_raw", {}).get(ods_ad) or {})
                    if not merges:
                        merges = list(ods["merges"].get(ods_ad) or [])
            gizli = bool(gizli_map.get(ad, False))
            yapi_sy = {"name": str(ad), "state": "hidden" if gizli else "visible",
                       "hidden": gizli, "target": "", "merges": merges,
                       "comments": {}, "tables": []}
            if formulas_raw:
                yapi_sy["formulas_raw"] = formulas_raw
            yapi_sayfalar.append(yapi_sy)
            sonuc_sayfalar.append({"grid": grid, "formulas": formuller})
    finally:
        try:
            wb.close()
        except Exception:
            pass
    yapi = {"sheets": yapi_sayfalar, "defined_names": [], "date1904": False, "stiller": Stiller()}
    sonuc = _xlsx_render(slug, yapi, sonuc_sayfalar, "calamine", motor_notu=motor_notu)
    sonuc["meta"]["ext"] = ext
    _anchor_coz(sonuc.get("tables") or [], sonuc["md"])
    return sonuc


def xls_donustur(src: Path, slug: str, figures_dir=None) -> dict:
    """Eski Excel .xls (OLE/BIFF) -> xlsx hatti (COM varsa) ya da calamine (durust not).

    - ms-office-com acikken: `.xls` gecici `.xlsx`'e cevrilir ve xlsx hattinin tamami
      (formul + onbellek, sayi bicimleri, yorum, grafik, gorsel, pivot...) uygulanir.
      meta: ext=".xls", kaynak_bicim=".xls", ceviri="ms-office-com"; "formuller yok" notu YOK.
    - COM kapali / Office yok / ceviri (ya da cevrilmis xlsx'i isleme) hatasi: calamine dalina
      dusulur (deger/onbellek + "xls: formül metni yok ..." durust notu); meta: kaynak_bicim=".xls",
      ceviri="yok", hata varsa ceviri_hata. Gecici dizin her durumda silinir.
    """
    src = Path(src)
    hata = None
    mso = _ms_office()
    if mso is not None and mso.komut_acik():
        gecici = None
        try:
            xlsx, gecici = mso.cevir_gecici(src, ".xlsx", "excel")
            sonuc = _xlsx_donustur(Path(xlsx), slug, figures_dir=figures_dir)
            meta = sonuc["meta"]
            meta["ext"] = ".xls"
            meta["kaynak_bicim"] = ".xls"
            meta["ceviri"] = "ms-office-com"
            _anchor_coz(sonuc.get("tables") or [], sonuc["md"])
            return sonuc
        except Exception as e:  # MsOfficeHata dahil: calamine'e dus
            hata = f"{type(e).__name__}: {e}"
        finally:
            if gecici is not None:
                shutil.rmtree(gecici, ignore_errors=True)
    sonuc = calamine_donustur(src, slug, ".xls")
    meta = sonuc["meta"]
    meta["kaynak_bicim"] = ".xls"
    meta["ceviri"] = "yok"
    if hata:
        meta["ceviri_hata"] = hata[:300]
    return sonuc


def ods_donustur(src: Path, slug: str) -> dict:
    """OpenDocument Spreadsheet .ods -> calamine_donustur."""
    return calamine_donustur(src, slug, ".ods")


# --------------------------------------------------------------------------- #
# PPTX: A yolu (stdlib zip + XML) / B yolu (python-pptx) -> ortak slayt modeli
# --------------------------------------------------------------------------- #
_ATLANAN_PH = {"sldNum", "dt", "ftr", "hdr"}


def _pptx_rels(z, yol: str) -> dict:
    rels = {}
    try:
        root = _xml_fromstring(z.read(yol))
    except Exception:
        return rels
    for rel in root:
        if _yerel(rel.tag) == "Relationship":
            rels[rel.get("Id")] = (rel.get("Type") or "", rel.get("Target") or "")
    return rels


def _pptx_hedef(dizin: str, target: str) -> str:
    t = (target or "").replace("\\", "/")
    if t.startswith("/"):
        return t.lstrip("/")
    return posixpath.normpath(posixpath.join(dizin, t))


def _pptx_p_metni(p) -> str:
    out = []
    for el in p.iter():
        lt = _yerel(el.tag)
        if lt == "t":
            out.append(el.text or "")
        elif lt == "br":
            out.append("\n")
    return "".join(out)


def _pptx_paragraflar(tx_body) -> list:
    out = []
    for p in tx_body:
        if _yerel(p.tag) != "p":
            continue
        lvl = 0
        for ch in p:
            if _yerel(ch.tag) == "pPr":
                try:
                    lvl = int(ch.get("lvl") or 0)
                except (TypeError, ValueError):
                    lvl = 0
        metin = _pptx_p_metni(p).strip()
        if metin:
            out.append([lvl, metin])
    return out


def _pptx_ph_tipi(sp):
    for el in sp.iter():
        if _yerel(el.tag) == "ph":
            return el.get("type") or "body"
    return None


def _pptx_tablo_coz(tbl) -> list:
    rows = []
    for tr in tbl:
        if _yerel(tr.tag) != "tr":
            continue
        cells = []
        for tc in tr:
            if _yerel(tc.tag) != "tc":
                continue
            parcalar = []
            for p in tc.iter():
                if _yerel(p.tag) == "p":
                    t = re.sub(r"\s+", " ", _pptx_p_metni(p)).strip()
                    if t:
                        parcalar.append(t)
            cells.append(" ".join(parcalar))
        rows.append(cells)
    return rows


def _pptx_notlar(xml_bytes: bytes) -> str:
    try:
        root = _xml_fromstring(xml_bytes)
    except Exception:
        return ""
    out = []
    for sp in root.iter():
        if _yerel(sp.tag) != "sp":
            continue
        ph = _pptx_ph_tipi(sp)
        if ph in _ATLANAN_PH or ph == "sldImg":
            continue
        tx = next((x for x in sp if _yerel(x.tag) == "txBody"), None)
        if tx is None:
            continue
        out.extend(metin for _lvl, metin in _pptx_paragraflar(tx))
    return "\n".join(out).strip()


def _pptx_slayt_yapi(xml_bytes: bytes, notlar_bytes=None) -> dict:
    root = _xml_fromstring(xml_bytes)
    s = {"title": "", "bullets": [], "tables": [], "images": 0, "notes": "", "hidden": False}
    try:
        s["hidden"] = (root.get("show") == "0")
    except Exception:
        pass
    sp_tree = None
    for el in root.iter():
        if _yerel(el.tag) == "spTree":
            sp_tree = el
            break

    def gez(el):
        for ch in el:
            lt = _yerel(ch.tag)
            if lt == "sp":
                ph = _pptx_ph_tipi(ch)
                if ph in _ATLANAN_PH:
                    continue
                tx = next((x for x in ch if _yerel(x.tag) == "txBody"), None)
                if tx is None:
                    continue
                paragraflar = _pptx_paragraflar(tx)
                if ph in ("title", "ctrTitle"):
                    if paragraflar:
                        parca = re.sub(r"\s+", " ", " ".join(t for _l, t in paragraflar)).strip()
                        s["title"] = (s["title"] + " " + parca).strip()
                else:
                    s["bullets"].extend(paragraflar)
            elif lt == "pic":
                s["images"] += 1
            elif lt == "graphicFrame":
                tbl = next((x for x in ch.iter() if _yerel(x.tag) == "tbl"), None)
                if tbl is not None:
                    s["tables"].append(_pptx_tablo_coz(tbl))
            elif lt == "grpSp":
                gez(ch)
            elif lt in ("AlternateContent", "Choice", "Fallback"):
                gez(ch)

    if sp_tree is not None:
        gez(sp_tree)
    # Baslik placeholder'i yoksa baslik UYDURULMAZ (ilk madde basliga terfi etmez):
    # title="" kalir, tum paragraflar madde olarak korunur.
    if notlar_bytes is not None:
        s["notes"] = _pptx_notlar(notlar_bytes)
    return s


def _pptx_slayt_yollari(z) -> list:
    """presentation.xml + rels sirasina gore slayt yollari (ppt/slides/slideN.xml)."""
    adlar = set(z.namelist())
    pres = _xml_fromstring(z.read("ppt/presentation.xml"))
    rels = _pptx_rels(z, "ppt/_rels/presentation.xml.rels")
    yollar = []
    for el in pres.iter():
        if _yerel(el.tag) == "sldId":
            rid = _rid_bul(el)
            if not rid:
                continue
            _tip, hedef = rels.get(rid, ("", ""))
            yol = _pptx_hedef("ppt", hedef)
            if yol in adlar:
                yollar.append(yol)
    return yollar


def _pptx_ekler(z, adlar: set, slayt_yolu: str) -> dict:
    """Slayta bagli grafikler (slide rels -> chart), gorseller (slide rels -> media) ve
    SmartArt/diyagram metinleri (slide rels -> diagramData: ppt/diagrams/data*.xml, a:t'ler).

    Gorsel alt metni p:pic/p:nvPicPr/p:cNvPr@descr (yoksa title, o da yoksa anlamli name).
    """
    sonuc = {"charts": [], "images": [], "diagrams": []}
    dz, tb = posixpath.split(slayt_yolu)
    srels_yol = posixpath.join(dz, "_rels", tb + ".rels")
    if srels_yol not in adlar:
        return sonuc
    alt_map = {}
    try:
        sroot = _xml_fromstring(z.read(slayt_yolu))
        for pic in sroot.iter():
            if _yerel(pic.tag) != "pic":
                continue
            blip = next((x for x in pic.iter() if _yerel(x.tag) == "blip"), None)
            if blip is None:
                continue
            rid = _attr_rid(blip, "embed")
            if not rid:
                continue
            cn = next((x for x in pic.iter() if _yerel(x.tag) == "cNvPr"), None)
            alt = ""
            if cn is not None:
                alt = (cn.get("descr") or cn.get("title") or "").strip()
                if not alt:
                    ad = (cn.get("name") or "").strip()
                    alt = "" if ad.lower().startswith(("picture", "image", "resim", "şekil", "sekil")) else ad
            alt_map[rid] = alt
    except Exception:
        alt_map = {}
    for rid, (tip, hedef) in _pptx_rels(z, srels_yol).items():
        if tip.endswith("/chart"):
            yol = _pptx_hedef(dz, hedef)
            if yol in adlar:
                try:
                    sonuc["charts"].extend(_chart_xml_coz(z.read(yol)))
                except Exception:
                    pass
        elif tip.endswith("/image"):
            yol = _pptx_hedef(dz, hedef)
            if yol not in adlar:
                continue
            try:
                veri = z.read(yol)
            except Exception:
                continue
            uzanti = posixpath.splitext(yol)[1].lstrip(".").lower() or "bin"
            sonuc["images"].append({"veri": veri, "uzanti": uzanti, "alt": alt_map.get(rid, "")})
        elif tip.endswith("/diagramData"):
            # SmartArt / diyagram: dgm:dataModel icindeki tum <a:t> metinleri (belge sirasi)
            yol = _pptx_hedef(dz, hedef)
            if yol not in adlar:
                continue
            try:
                droot = _xml_fromstring(z.read(yol))
            except Exception:
                continue
            for t in droot.iter():
                if _yerel(t.tag) != "t" or not (t.text or "").strip():
                    continue
                metin = re.sub(r"\s+", " ", t.text).strip()
                if metin and (not sonuc["diagrams"] or sonuc["diagrams"][-1] != metin):
                    sonuc["diagrams"].append(metin)
    return sonuc


def _pptx_a(src: Path) -> list:
    """A yolu (stdlib): presentation.xml + rels sirasi; slideN.xml; notesSlideN.xml."""
    with zipfile.ZipFile(src) as z:
        adlar = set(z.namelist())
        pres = _xml_fromstring(z.read("ppt/presentation.xml"))
        rels = _pptx_rels(z, "ppt/_rels/presentation.xml.rels")
        rids = []
        for el in pres.iter():
            if _yerel(el.tag) == "sldId":
                rid = _rid_bul(el)
                if rid:
                    rids.append(rid)
        slaytlar = []
        for rid in rids:
            _tip, hedef = rels.get(rid, ("", ""))
            yol = _pptx_hedef("ppt", hedef)
            if yol not in adlar:
                continue
            notlar = None
            dz, tb = posixpath.split(yol)
            srels_yol = posixpath.join(dz, "_rels", tb + ".rels")
            if srels_yol in adlar:
                for _r2, (tip2, hedef2) in _pptx_rels(z, srels_yol).items():
                    if tip2.endswith("/notesSlide"):
                        nyol = _pptx_hedef(dz, hedef2)
                        if nyol in adlar:
                            notlar = z.read(nyol)
                        break
            slaytlar.append(_pptx_slayt_yapi(z.read(yol), notlar))
        return slaytlar


def _pptx_b(src: Path) -> list:
    """B yolu (python-pptx): baslik/madde duzeyi/tablo/gorsel/not. Hata verirse A'ya dusulur."""
    from pptx import Presentation
    prs = Presentation(str(src))
    slaytlar = []
    for slide in prs.slides:
        s = {"title": "", "bullets": [], "tables": [], "images": 0, "notes": "", "hidden": False}
        try:
            s["hidden"] = (slide._element.get("show") == "0")
        except Exception:
            pass

        def gez(sekil_listesi):
            for sh in sekil_listesi:
                st_adi = getattr(getattr(sh, "shape_type", None), "name", "")
                if st_adi == "GROUP":
                    gez(sh.shapes)
                    continue
                if st_adi in ("PICTURE", "LINKED_PICTURE"):
                    s["images"] += 1
                    continue
                if getattr(sh, "has_table", False):
                    try:
                        rows = []
                        for row in sh.table.rows:
                            rows.append([re.sub(r"\s+", " ", c.text or "").strip() for c in row.cells])
                        s["tables"].append(rows)
                    except Exception:
                        pass
                    continue
                if not getattr(sh, "has_text_frame", False):
                    continue
                ph = ""
                if getattr(sh, "is_placeholder", False):
                    try:
                        ph = getattr(sh.placeholder_format.type, "name", "") or ""
                    except Exception:
                        ph = ""
                if ph in ("SLIDE_NUMBER", "DATE", "FOOTER", "HEADER"):
                    continue
                tf = sh.text_frame
                if ph in ("TITLE", "CENTER_TITLE"):
                    t = re.sub(r"\s+", " ", tf.text or "").strip()
                    if t:
                        s["title"] = (s["title"] + " " + t).strip()
                else:
                    for p in tf.paragraphs:
                        metin = (p.text or "").strip()
                        if metin:
                            s["bullets"].append([int(p.level or 0), metin])

        gez(slide.shapes)
        if not s["title"]:
            try:
                if slide.shapes.title is not None:
                    s["title"] = re.sub(r"\s+", " ", slide.shapes.title.text or "").strip()
            except Exception:
                pass
        # baslik placeholder'i yoksa ilk madde basliga terfi ETMEZ (A yolu ile ayni)
        try:
            if slide.has_notes_slide:
                tf = slide.notes_slide.notes_text_frame
                if tf is not None:
                    s["notes"] = (tf.text or "").strip()
        except Exception:
            pass
        slaytlar.append(s)
    return slaytlar


def _pptx_render(slug: str, slaytlar: list, motor: str, figures_dir=None) -> dict:
    yz = BlokYazici()
    meta_slides, slide_rows, tables = [], [], []
    gk = GorselKutu(slug, figures_dir)
    toplam_grafik = 0
    for i, s in enumerate(slaytlar, 1):
        baslik = (s.get("title") or "").strip()
        notlar = (s.get("notes") or "").strip()
        # basliksiz slayt: '## Slayt N' (ilk madde basliga terfi etmez); baslikli aynen kalir
        bs = yz.kayit_baslat(f"## Slayt {i}: {baslik}" if baslik else f"## Slayt {i}")
        if s.get("hidden"):
            yz.ekle("_(gizli slayt)_")
        for lvl, metin in s["bullets"]:
            girinti = "  " * max(0, int(lvl or 0))
            satirlar = str(metin).split("\n")
            yz.ekle(f"{girinti}- {satirlar[0]}")
            for devam in satirlar[1:]:
                if devam.strip():
                    yz.ekle(f"{girinti}  {devam}")
        grafikler = s.get("charts") or []
        diyagramlar = s.get("diagrams") or []
        gorsel_listesi = s.get("gorsel_listesi") or []
        gorsel_satirlari = []
        for k, gi in enumerate(gorsel_listesi, 1):
            res = gk.ekle(f"slayt{i}_gorsel{k}", gi.get("veri") or b"", gi.get("uzanti") or "bin",
                          gi.get("alt") or "")
            gorsel_satirlari.append(res["satir"])
        if (not s["bullets"] and not s["tables"] and not notlar and not s["images"]
                and not grafikler and not gorsel_satirlari and not diyagramlar):
            yz.ekle("_(boş slayt)_")
        if diyagramlar:
            yz.ekle("")
            yz.ekle("### Diyagram (SmartArt)")
            for metin in diyagramlar:
                yz.ekle("- " + metin)
        if s["images"] or gorsel_satirlari:
            yz.ekle(f"_({max(s['images'], len(gorsel_satirlari))} görsel)_")
            for satir in gorsel_satirlari:
                yz.ekle(satir)
        if grafikler:
            yz.ekle("")
            for gi, g in enumerate(grafikler):
                if gi:
                    yz.ekle("")
                for satir in _chart_md_satirlari(g):
                    yz.ekle(satir)
        for j, tbl in enumerate(s["tables"], 1):
            yz.ekle("")
            yz.ekle(f"**Tablo {j}:**")
            for satir in _pipe_tablo(tbl):
                yz.ekle(satir)
            tables.append({
                "table_id": f"{slug}:pptx:{i}:{j}", "kind": "pptx", "sheet": f"Slayt {i}",
                "range": f"A1:{_kolon_harf(max(1, max((len(r) for r in tbl), default=1)))}"
                         f"{max(1, len(tbl))}",
                "headers": [str(x) for x in (tbl[0] if tbl else [])],
                "n_rows": max(0, len(tbl) - 1),
                "n_cols": max((len(r) for r in tbl), default=0), "formulas": 0,
                "_anchor": (f"**Tablo {j}:**",
                            f"## Slayt {i}: " if baslik else f"## Slayt {i}\n"),
                "_pages_ref": i,
            })
        if notlar:
            yz.ekle("")
            yz.ekle("**Notlar:** " + notlar)
        pages = yz.sayfalar(bs)
        ms = {"no": i, "title": s["title"], "pages": pages, "bullets": len(s["bullets"]),
              "has_notes": bool(notlar), "notes_chars": len(notlar),
              "images": s["images"], "tables": len(s["tables"])}
        if s.get("hidden"):
            ms["hidden"] = True
        if grafikler:
            ms["charts"] = len(grafikler)
        if diyagramlar:
            ms["diagrams"] = len(diyagramlar)
        if gorsel_satirlari:
            ms["gorseller"] = len(gorsel_satirlari)
        meta_slides.append(ms)
        slide_rows.append({"slide_no": i, "pages": list(pages), "title": s["title"],
                           "bullets": len(s["bullets"]), "notes_chars": len(notlar),
                           "images": s["images"], "tables": len(s["tables"])})
        toplam_grafik += len(grafikler)
    for t in tables:
        ref = t.pop("_pages_ref")
        t["pages"] = list(slide_rows[ref - 1]["pages"])
    md = yz.md(slug)
    md, redakte = redakte_uygula(md)
    meta = {"kind": "pptx", "redacted": redakte, "engine": motor, "slides": meta_slides,
            "gorseller": gk.toplam}
    if toplam_grafik:
        meta["charts"] = toplam_grafik
    return {"md": md, "meta": meta, "tables": tables, "slides": slide_rows}


def _pptx_donustur(src: Path, slug: str, figures_dir=None) -> dict:
    slaytlar, motor = None, "stdlib"
    try:
        import pptx  # noqa: F401
        try:
            slaytlar = _pptx_b(src)
            motor = "python-pptx"
        except Exception:
            slaytlar = None
    except ImportError:
        slaytlar = None
    if slaytlar is None:
        slaytlar = _pptx_a(src)
        motor = "stdlib"
    # slayt→grafik ve slayt→görsel ekleri (A/B'den bagimsiz, ortak XML okuyucu; iki yol ayni sonucu verir)
    try:
        with zipfile.ZipFile(src) as z:
            adlar = set(z.namelist())
            yollar = _pptx_slayt_yollari(z)
            for idx, sl in enumerate(slaytlar):
                if idx < len(yollar):
                    ek = _pptx_ekler(z, adlar, yollar[idx])
                    sl["charts"] = ek["charts"]
                    sl["gorsel_listesi"] = ek["images"]
                    sl["diagrams"] = ek.get("diagrams") or []
    except Exception:
        pass
    return _pptx_render(slug, slaytlar, motor, figures_dir=figures_dir)


def _ppt_donustur(src: Path, slug: str, figures_dir=None) -> dict:
    """Eski PowerPoint .ppt (OLE) -> pptx hatti (yalniz ms-office-com ile).

    COM acikken `.ppt` gecici `.pptx`'e cevrilir ve pptx hattinin tamami uygulanir; meta:
    ext=".ppt", kaynak_bicim=".ppt", ceviri="ms-office-com". COM kapali / Office yok /
    ceviri (ya da cevrilmis pptx'i isleme) hatasi -> ValueError("PPT: ms-office-com yok/başarısız: ...").
    Gecici dizin her durumda silinir.
    """
    mso = _ms_office()
    if mso is None or not mso.komut_acik():
        raise ValueError("PPT: ms-office-com yok (Office COM kapalı veya Windows değil)")
    gecici = None
    try:
        pptx, gecici = mso.cevir_gecici(src, ".pptx", "powerpoint")
        sonuc = _pptx_donustur(Path(pptx), slug, figures_dir=figures_dir)
    except Exception as e:
        raise ValueError(f"PPT: ms-office-com başarısız: {e}") from e
    finally:
        if gecici is not None:
            shutil.rmtree(gecici, ignore_errors=True)
    meta = sonuc["meta"]
    meta["ext"] = ".ppt"
    meta["kaynak_bicim"] = ".ppt"
    meta["ceviri"] = "ms-office-com"
    return sonuc


# --------------------------------------------------------------------------- #
# CSV / TSV
# --------------------------------------------------------------------------- #
def _ayirici_algila(metin: str, uzanti: str) -> str:
    """TSV -> '\\t'; CSV -> ilk 20 dolu satirda tutarli en cok gecen ayirac (, ; \\t |)."""
    if uzanti == ".tsv":
        return "\t"
    ornek = [ln for ln in metin.splitlines()[:40] if ln.strip()][:20]
    if not ornek:
        return ","
    en_iyi, en_skor = ",", (0, 0)
    for aday in CSV_AYIRACLAR:
        sayilar = []
        for ln in ornek:
            # tirnak disi sayim (basit)
            tirnak = False
            say = 0
            for ch in ln:
                if ch == '"':
                    tirnak = not tirnak
                elif ch == aday and not tirnak:
                    say += 1
            sayilar.append(say)
        pozitif = [s for s in sayilar if s > 0]
        if not pozitif:
            continue
        # tutarlilik: en sik gorulen degerin orani; skor = (tutarlilik, toplam sayim)
        from collections import Counter
        sik = Counter(sayilar).most_common(1)[0][1]
        skor = (sik / len(sayilar), sum(pozitif))
        if skor > en_skor:
            en_iyi, en_skor = aday, skor
    return en_iyi


def _csv_bloklari(satirlar: list, header: list) -> list:
    """500 veri satiri ve <=2400 kar bloglari -> (bloklar[(a,b,[satir_metinleri])], hdr, sep)."""
    n_cols = len(header)
    hdr = _pipe_satir(header)
    sep = "| " + " | ".join("---" for _ in range(n_cols)) + " |"
    pay = len(hdr) + 1 + len(sep) + 1 + 30  # baslik + hdr + sep + yeni satirlar
    parca_sinir = max(200, MAKS_BLOK - pay)
    bloklar = []
    mevcut, uzunluk, bas = [], pay, 1
    for idx, row in enumerate(satirlar, 1):
        norm = list(row) + [""] * (n_cols - len(row))
        satir = _pipe_satir(norm[:n_cols])
        parcalar, kalan = [], satir
        while len(kalan) > parca_sinir:
            parcalar.append(kalan[:parca_sinir])
            kalan = kalan[parca_sinir:]
        parcalar.append(kalan)
        for parca in parcalar:
            if not mevcut:
                bas, uzunluk = idx, pay
            elif len(mevcut) >= CSV_BLOK_SATIR or uzunluk + 1 + len(parca) > MAKS_BLOK:
                bloklar.append((bas, idx - 1, mevcut))
                mevcut, uzunluk, bas = [], pay, idx
            mevcut.append(parca)
            uzunluk += len(parca) + 1
    if mevcut:
        bloklar.append((bas, len(satirlar), mevcut))
    return bloklar, hdr, sep


def _csv_donustur(src: Path, slug: str) -> dict:
    uzanti = src.suffix.lower()
    metin, kodlama = metin_coz(src.read_bytes())
    metin = metin.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if not metin.strip():
        raise ValueError("csv/tsv bos")
    ayirac = _ayirici_algila(metin, uzanti)
    try:
        ham = list(csv.reader(io.StringIO(metin, newline=""), delimiter=ayirac))
    except csv.Error as e:
        raise ValueError(f"csv ayristirilamadi: {e}") from e
    satirlar = [r for r in ham if any((c or "").strip() for c in r)]
    if not satirlar:
        raise ValueError("csv/tsv bos")
    n_cols = max(len(r) for r in satirlar)
    header = [(c or "").strip() for c in satirlar[0]] + [""] * (n_cols - len(satirlar[0]))
    veri = [list(r) + [""] * (n_cols - len(r)) for r in satirlar[1:]]
    bloklar, hdr, sep = _csv_bloklari(veri, header)
    md_parcalari = []
    for a, b, rows in bloklar:
        baslik = f"## Satırlar {a}–{b}"
        govde = "\n".join([baslik, hdr, sep] + rows)
        if len(govde) > MAKS_BLOK:
            # baslik biraz uzun geldiyse satirlari kirp (guvenlik agi)
            govde = govde[:MAKS_BLOK].rstrip()
        md_parcalari.append(govde)
    md = md_birlestir(slug, md_parcalari)
    md, redakte = redakte_uygula(md)
    # tablo offseti (redakte sonrasi): ilk pipe basligi
    off = md.find("\n| ")
    off = off + 1 if off >= 0 else 0
    tables = [{
        "table_id": f"{slug}:csv", "kind": "csv", "sheet": None, "pages": list(range(1, len(md_parcalari) + 1)),
        "range": f"A1:{_kolon_harf(n_cols)}{len(veri) + 1}", "headers": header,
        "n_rows": len(veri), "n_cols": n_cols, "formulas": 0, "md_offset": off,
    }]
    meta = {"kind": "csv", "redacted": redakte, "rows": len(veri), "cols": n_cols, "encoding": kodlama,
            "delimiter": ayirac, "pages": list(range(1, len(md_parcalari) + 1)), "blocks": len(md_parcalari)}
    if uzanti == ".tsv":
        meta["format"] = "tsv"
    return {"md": md, "meta": meta, "tables": tables, "slides": []}


# --------------------------------------------------------------------------- #
# HTML (bs4 + markdownify; yoksa stdlib HTMLParser yedegi)
# --------------------------------------------------------------------------- #
_HTML_ATILAN = ("script", "style", "noscript", "template", "iframe", "object", "embed", "svg", "canvas")


def _md_sadelestir(md: str) -> str:
    md = (md or "").replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    md = re.sub(r"[ \t]+\n", "\n", md)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip()


def _html_temizle(soup):
    for el in list(soup.find_all(string=lambda s: type(s).__name__ == "Comment")):
        el.extract()
    for ad in _HTML_ATILAN:
        for el in soup.find_all(ad):
            el.decompose()
    for el in soup.find_all(True):
        for k in list(el.attrs.keys()):
            kl = k.lower()
            deger = el.attrs.get(k)
            if kl.startswith("on"):
                del el.attrs[k]
            elif kl in ("href", "src", "xlink:href", "action") and isinstance(deger, str) and \
                    deger.strip().lower().startswith(("javascript:", "data:text/html", "vbscript:")):
                del el.attrs[k]
            elif kl == "style":
                del el.attrs[k]
    for el in soup.find_all("img"):
        src = el.get("src") or ""
        # data: URI'li gorseller artik atilmaz: _md_gorselleri_isle cozer (alt bos olsa bile)
        if not isinstance(src, str) or not src.strip():
            if not (el.get("alt") or "").strip():
                el.decompose()


def _basit_html_md(html_text: str) -> str:
    """bs4/markdownify yoksa stdlib HTMLParser ile kaba HTML -> Markdown."""
    from html.parser import HTMLParser

    class _P(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.out, self.atla, self.hucre = [], 0, []

        def handle_starttag(self, tag, attrs):
            if tag in _HTML_ATILAN:
                self.atla += 1
            elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                self.out.append("\n\n" + "#" * int(tag[1]) + " ")
            elif tag == "p":
                self.out.append("\n\n")
            elif tag == "br":
                self.out.append("\n")
            elif tag == "li":
                self.out.append("\n- ")
            elif tag == "tr":
                self.out.append("\n")
                self.hucre = []
            elif tag in ("td", "th"):
                self.hucre.append("")
            elif tag in ("strong", "b"):
                self.out.append("**")
            elif tag in ("em", "i"):
                self.out.append("*")

        def handle_endtag(self, tag):
            if tag in _HTML_ATILAN and self.atla > 0:
                self.atla -= 1
            elif tag in ("strong", "b"):
                self.out.append("**")
            elif tag in ("em", "i"):
                self.out.append("*")
            elif tag in ("td", "th") and self.hucre:
                self.out.append(self.hucre[-1].strip() + " | ")

        def handle_data(self, data):
            if self.atla:
                return
            if self.hucre:
                self.hucre[-1] += data
            else:
                self.out.append(data)

    p = _P()
    try:
        p.feed(html_text or "")
        p.close()
    except Exception:
        return _md_sadelestir(re.sub(r"<[^>]+>", " ", html_text or ""))
    return _md_sadelestir("".join(p.out))


def _html_md(html_text: str, baslik_ekle: bool = True):
    """HTML -> (baslik, markdown). bs4+markdownify varsa onu kullanir.

    baslik_ekle=True ise <title> markdown'un basina '# Baslik' olarak eklenir
    (ilk baslik zaten ayniysa eklenmez). EPUB bolumleri baslik_ekle=False ile cagirir.
    """
    html_text = html_text or ""
    try:
        from bs4 import BeautifulSoup
        import markdownify
        try:
            soup = BeautifulSoup(html_text, "lxml")
        except Exception:
            soup = BeautifulSoup(html_text, "html.parser")
        title = ""
        if soup.title is not None and soup.title.string:
            title = re.sub(r"\s+", " ", soup.title.string).strip()
        _html_temizle(soup)
        if soup.head is not None:
            soup.head.decompose()
        kok = soup.body if soup.body is not None else soup
        try:
            md = markdownify.markdownify(str(kok), heading_style="ATX", bullets="-",
                                         strong_em_symbol="*", escape_asterisks=False,
                                         escape_underscores=False)
        except TypeError:
            md = markdownify.markdownify(str(kok), heading_style="ATX", bullets="-")
        md = _md_sadelestir(md)
        if baslik_ekle and title and md.strip() != f"# {title}" and not md.startswith(f"# {title}\n"):
            md = f"# {title}\n\n{md}" if md else f"# {title}"
        return title, md
    except ImportError:
        pass
    title, md = _html_md_stdlib(html_text)
    if baslik_ekle and title and md.strip() != f"# {title}" and not md.startswith(f"# {title}\n"):
        md = f"# {title}\n\n{md}" if md else f"# {title}"
    return title, md


def _html_md_stdlib(html_text: str):
    title = ""
    m = re.search(r"<title[^>]*>(.*?)</title>", html_text, flags=re.I | re.S)
    if m:
        title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(1))).strip()
    return title, _basit_html_md(html_text)


def _paragraflari_ekle(yz: BlokYazici, md: str) -> None:
    """Markdown metnini paragraf sinirinda bloklara ekler (uzun paragraf 2400'de bolunur)."""
    for para in re.split(r"\n\s*\n", md or ""):
        para = para.strip("\n")
        if para.strip():
            yz.ekle(para)
            yz.ekle("")


def _data_uri_coz(uri: str):
    """'data:image/png;base64,....' -> (veri: bytes, uzanti) | None."""
    m = re.match(r"^data:([^;,]*)((?:;[^,]*)*),(.*)$", uri or "", flags=re.S | re.I)
    if not m:
        return None
    mime = (m.group(1) or "").lower().strip()
    params = (m.group(2) or "").lower()
    govde = m.group(3) or ""
    try:
        if "base64" in params:
            veri = base64.b64decode(re.sub(r"\s+", "", govde), validate=False)
        else:
            veri = urllib.parse.unquote_to_bytes(govde)
    except Exception:
        return None
    if not veri:
        return None
    uz = _MIME_UZANTI.get(mime) or (mime.split("/")[-1] if mime.startswith("image/") else "bin")
    return veri, uz


_MD_GORSEL_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")


def _md_gorselleri_isle(md: str, gk: GorselKutu, cozucu, etiket_oneki: str, baslangic: int = 1):
    """md icindeki ![alt](src) gorsellerini gk ile kaydet/tasvir et; satirlari degistir.

    cozucu(src) -> (veri: bytes, uzanti) | None. Uzak http(s) URL'lerinde (ve cozucu None
    dondugunde) markdown linki oldugu gibi kalir. Doner: (yeni_md, kayitlar: list[dict]).
    """
    kayitlar = []
    sayac = [baslangic - 1]

    def _degistir(m):
        alt, src = (m.group(1) or "").strip(), (m.group(2) or "").strip()
        if re.match(r"^(https?:)?//", src, flags=re.I):
            return m.group(0)  # uzak URL indirilmez
        sonuc = cozucu(src)
        if not sonuc:
            return m.group(0)
        veri, uz = sonuc
        sayac[0] += 1
        res = gk.ekle(f"{etiket_oneki}{sayac[0]}", veri, uz, alt)
        kayitlar.append(res)
        return "\n\n" + res["satir"] + "\n\n"

    yeni = _MD_GORSEL_RE.sub(_degistir, md or "")
    yeni = re.sub(r"\n{3,}", "\n\n", yeni).strip()
    return yeni, kayitlar


def _html_donustur(src: Path, slug: str, figures_dir=None) -> dict:
    src = Path(src)
    metin, kodlama = metin_coz(src.read_bytes())
    title, md = _html_md(metin)
    md = _md_sadelestir(md)
    gk = GorselKutu(slug, figures_dir)

    def _yerel_gorsel(uri: str):
        u = (uri or "").strip()
        if u.lower().startswith("data:"):
            return _data_uri_coz(u)
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", u) or u.startswith("//"):
            return None  # http(s)/cid/file vb. indirilmez
        try:  # yerel goreli yol: yalniz html'in klasor agaci icinde
            kok = src.parent.resolve()
            aday = (src.parent / urllib.parse.unquote(u.split("#", 1)[0].split("?", 1)[0])).resolve()
            aday.relative_to(kok)
            if aday.is_file():
                return aday.read_bytes(), (aday.suffix.lstrip(".").lower() or "bin")
        except Exception:
            return None
        return None

    md, _kayitlar = _md_gorselleri_isle(md, gk, _yerel_gorsel, "html_gorsel")
    if not md:
        if title:
            md = f"# {title}"
        else:
            raise ValueError("html: metin icerigi yok")
    yz = BlokYazici()
    bs = yz.kayit_baslat("")
    _paragraflari_ekle(yz, md)
    pages = yz.sayfalar(bs)
    tam_md = yz.md(slug)
    tam_md, redakte = redakte_uygula(tam_md)
    meta = {"kind": "html", "redacted": redakte, "title": title, "pages": len(pages),
            "encoding": kodlama, "gorseller": gk.toplam}
    return {"md": tam_md, "meta": meta, "tables": [], "slides": []}


# --------------------------------------------------------------------------- #
# EPUB: container.xml -> OPF manifest/spine -> bolum XHTML -> markdown
# --------------------------------------------------------------------------- #
def _epub_coz(z, adlar: set, opf_yolu: str, href: str) -> str:
    """OPF dizinine gore href coz (yuzde-kodlama ve #parca dahil)."""
    t = (href or "").split("#", 1)[0]
    t = urllib.parse.unquote(t).replace("\\", "/")
    if t.startswith("/"):
        yol = posixpath.normpath(t.lstrip("/"))
    else:
        yol = posixpath.normpath(posixpath.join(posixpath.dirname(opf_yolu), t))
    if yol in adlar:
        return yol
    ham = posixpath.normpath(posixpath.join(posixpath.dirname(opf_yolu), (href or "").split("#", 1)[0]))
    return ham if ham in adlar else yol


def _zip_goreli(adlar: set, baz_yol: str, href: str):
    """baz_yol'e (zip icindeki dosya) gore href'i coz; adlar'da varsa yolu dondur."""
    t = urllib.parse.unquote((href or "").split("#", 1)[0]).replace("\\", "/")
    if not t:
        return None
    if t.startswith("/"):
        yol = posixpath.normpath(t.lstrip("/"))
    else:
        yol = posixpath.normpath(posixpath.join(posixpath.dirname(baz_yol), t))
    if yol in adlar:
        return yol
    ham = posixpath.normpath(posixpath.join(posixpath.dirname(baz_yol),
                                            (href or "").split("#", 1)[0].replace("\\", "/")))
    return ham if ham in adlar else None


def _epub_donustur(src: Path, slug: str, figures_dir=None) -> dict:
    gk = GorselKutu(slug, figures_dir)
    with zipfile.ZipFile(src) as z:
        adlar = set(z.namelist())
        if "META-INF/container.xml" not in adlar:
            raise ValueError("META-INF/container.xml yok")
        cont = _xml_fromstring(z.read("META-INF/container.xml"))
        opf_yolu = ""
        for el in cont.iter():
            if _yerel(el.tag) == "rootfile":
                opf_yolu = el.get("full-path") or ""
                break
        if not opf_yolu or opf_yolu not in adlar:
            raise ValueError("epub: OPF (rootfile) bulunamadi")
        opf = _xml_fromstring(z.read(opf_yolu))
        kitap_adi = ""
        manifest, spine = {}, []
        for el in opf.iter():
            lt = _yerel(el.tag)
            if lt == "title" and not kitap_adi:
                kitap_adi = re.sub(r"\s+", " ", "".join(el.itertext())).strip()
            elif lt == "item":
                manifest[el.get("id") or ""] = {"href": el.get("href") or "",
                                                "media": (el.get("media-type") or "").lower(),
                                                "props": el.get("properties") or ""}
            elif lt == "itemref":
                idref = el.get("idref") or ""
                if idref:
                    spine.append(idref)
        yz = BlokYazici()
        bolum_basliklari = []
        kullanilan_gorseller = set()
        xhtml_turu = ("application/xhtml+xml", "text/html", "application/xml", "text/xml")
        for idref in spine:
            item = manifest.get(idref)
            if not item:
                continue
            if item["media"] and item["media"] not in xhtml_turu:
                continue
            yol = _epub_coz(z, adlar, opf_yolu, item["href"])
            if yol not in adlar:
                continue
            try:
                ham = z.read(yol)
                try:
                    xhtml = ham.decode("utf-8-sig")
                except UnicodeDecodeError:
                    xhtml, _ = metin_coz(ham)
            except Exception:
                continue
            title, md = _html_md(xhtml, baslik_ekle=False)
            md = _md_sadelestir(md)
            # ilk markdown basligi bolum basligi olur; govdeden cikarilir
            baslik = ""
            m = re.match(r"^#\s+(.+?)\s*$", md.split("\n", 1)[0]) if md else None
            if m:
                baslik = m.group(1).strip()
                md = md.split("\n", 1)[1].lstrip("\n") if "\n" in md else ""
            if not baslik:
                baslik = title or f"Bölüm {len(bolum_basliklari) + 1}"
            if not md.strip() and not baslik:
                continue

            def _epub_gorsel(uri: str, _bolum=yol):
                u = (uri or "").strip()
                if u.lower().startswith("data:"):
                    return _data_uri_coz(u)
                if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", u) or u.startswith("//"):
                    return None  # uzak URL indirilmez
                hedef = _zip_goreli(adlar, _bolum, u)
                if not hedef:
                    return None
                try:
                    veri = z.read(hedef)
                except Exception:
                    return None
                kullanilan_gorseller.add(hedef)
                return veri, (posixpath.splitext(hedef)[1].lstrip(".").lower() or "bin")

            md, _yeni = _md_gorselleri_isle(md, gk, _epub_gorsel, "epub_gorsel",
                                            baslangic=gk.toplam + 1)
            bs = yz.kayit_baslat(f"# {baslik}")
            if md.strip():
                _paragraflari_ekle(yz, md)
            else:
                yz.ekle("_(boş bölüm)_")
            pages = yz.sayfalar(bs)
            bolum_basliklari.append({"baslik": baslik, "pages": pages})
        if not bolum_basliklari:
            raise ValueError("epub: metin iceren bolum yok")
        # manifest'teki kullanilmayan gorseller -> kitap sonunda "## Görseller" blogu
        kalan_satirlar = []
        for _id, item in manifest.items():
            if not item["media"].startswith("image/"):
                continue
            hedef = _epub_coz(z, adlar, opf_yolu, item["href"])
            if hedef not in adlar or hedef in kullanilan_gorseller:
                continue
            try:
                veri = z.read(hedef)
            except Exception:
                continue
            kullanilan_gorseller.add(hedef)
            uz = posixpath.splitext(hedef)[1].lstrip(".").lower() or _MIME_UZANTI.get(item["media"], "bin")
            res = gk.ekle(f"epub_gorsel{gk.toplam + 1}", veri, uz, "")
            kalan_satirlar.append(res["satir"])
        if kalan_satirlar:
            bs = yz.kayit_baslat("## Görseller")
            for satir in kalan_satirlar:
                yz.ekle(satir)
            yz.sayfalar(bs)
    md = yz.md(slug)
    md, redakte = redakte_uygula(md)
    meta = {"kind": "epub", "redacted": redakte, "chapters": len(bolum_basliklari),
            "title": kitap_adi, "pages": sayfa_sayisi(md),
            "chapter_titles": [b["baslik"] for b in bolum_basliklari],
            "gorseller": gk.toplam}
    return {"md": md, "meta": meta, "tables": [], "slides": []}


# --------------------------------------------------------------------------- #
# IPYNB: her hucre bir blok (markdown + kod citi + kisa cikti ozeti)
# --------------------------------------------------------------------------- #
def _ipynb_kaynak(hucre: dict) -> str:
    kaynak = hucre.get("source", hucre.get("input", ""))
    if isinstance(kaynak, list):
        kaynak = "".join(str(x) for x in kaynak)
    return str(kaynak or "").replace("\r\n", "\n").replace("\r", "\n").strip("\n")


def _ipynb_ciktilari(hucre: dict, hucre_no: int, gk: GorselKutu, sinir: int = 600):
    """Kod hucresi ciktilari -> (metin_ozeti: str, gorsel_satirlari: list[str]).

    Metin: stream / execute_result / display_data text/plain / error (eski davranis).
    Gorsel: outputs[].data["image/png"|"image/jpeg"] base64 -> gk.ekle("hucreK_gorselJ",
    md_baslik="Görsel: hücre K çıktısı"); text cikti aynen devam eder.
    """
    parcalar, gorsel_satirlari = [], []
    j = 0
    for out in hucre.get("outputs") or []:
        if not isinstance(out, dict):
            continue
        tur = out.get("output_type") or ""
        metin = ""
        if tur == "stream":
            metin = out.get("text", "")
        elif tur in ("execute_result", "display_data"):
            data = out.get("data") or {}
            for mime in ("image/png", "image/jpeg", "image/jpg"):
                if mime not in data:
                    continue
                ham = data.get(mime)
                if isinstance(ham, list):
                    ham = "".join(str(x) for x in ham)
                if isinstance(ham, str) and ham.strip():
                    try:
                        veri = base64.b64decode(re.sub(r"\s+", "", ham), validate=False)
                    except Exception:
                        veri = b""
                    if veri:
                        j += 1
                        res = gk.ekle(f"hucre{hucre_no}_gorsel{j}", veri, _MIME_UZANTI.get(mime, "png"),
                                      "", md_baslik=f"Görsel: hücre {hucre_no} çıktısı")
                        gorsel_satirlari.append(res["satir"])
            if isinstance(data.get("text/plain"), (list, str)):
                metin = data.get("text/plain")
            elif not gorsel_satirlari and any(str(k).startswith("image/") for k in data):
                metin = "[görsel çıktı]"
        elif tur == "error":
            metin = f"{out.get('ename') or 'Hata'}: {out.get('evalue') or ''}".strip()
        if isinstance(metin, list):
            metin = "".join(str(x) for x in metin)
        metin = str(metin or "").strip()
        if not metin:
            continue
        if len(metin) > sinir:
            metin = metin[:sinir].rstrip() + "…"
        parcalar.append(metin)
        if sum(len(p) for p in parcalar) > 1200:
            break
    return "\n".join(parcalar), gorsel_satirlari


def _ipynb_donustur(src: Path, slug: str, figures_dir=None) -> dict:
    metin, kodlama = metin_coz(src.read_bytes())
    try:
        nb = json.loads(metin)
    except json.JSONDecodeError as e:
        raise ValueError(f"gecersiz ipynb (json): {e}") from e
    if not isinstance(nb, dict):
        raise ValueError("gecersiz ipynb (kok nesne degil)")
    hucreler = nb.get("cells")
    if hucreler is None and isinstance(nb.get("worksheets"), list):
        hucreler = [c for ws in nb["worksheets"] if isinstance(ws, dict) for c in (ws.get("cells") or [])]
    if not isinstance(hucreler, list):
        raise ValueError("gecersiz ipynb (cells listesi yok)")
    meta_ham = nb.get("metadata") if isinstance(nb.get("metadata"), dict) else {}
    kernel = ""
    for yol in (("kernelspec", "language"), ("kernelspec", "name"), ("language_info", "name")):
        d = meta_ham
        for k in yol:
            d = d.get(k) if isinstance(d, dict) else None
        if isinstance(d, str) and d.strip():
            kernel = d.strip()
            break
    yz = BlokYazici()
    gk = GorselKutu(slug, figures_dir)
    sayilan = {"code": 0, "markdown": 0, "raw": 0}
    for hucre in hucreler:
        if not isinstance(hucre, dict):
            continue
        tur = str(hucre.get("cell_type") or "markdown").lower()
        kaynak = _ipynb_kaynak(hucre)
        hucre_no = sum(sayilan.values()) + 1  # yayilan hucre sirasi = md'deki s.N
        if tur == "code":
            metin_ozet, gorsel_satirlari = _ipynb_ciktilari(hucre, hucre_no, gk)
            if not kaynak.strip() and not metin_ozet and not gorsel_satirlari:
                continue
            dil = kernel if kernel and kernel.isalpha() else "python"
            blok = f"```{dil}\n{kaynak.rstrip()}\n```"
            if metin_ozet:
                blok += "\n\n**Çıktı:**\n```text\n" + metin_ozet.replace("```", "'''") + "\n```"
            if gorsel_satirlari:
                blok += "\n\n" + "\n\n".join(gorsel_satirlari)
        elif tur == "raw":
            if not kaynak.strip():
                continue
            blok = kaynak
        else:
            tur = "markdown"
            if not kaynak.strip():
                continue
            blok = kaynak
        yz.kayit_baslat("")  # her hucre ayri blok (tek hucre >2400 ise kendi icinde bolunur)
        yz.ekle(blok)
        sayilan[tur] = sayilan.get(tur, 0) + 1
    pages = yz.sayfalar(1)
    if not pages:
        raise ValueError("ipynb: bos defter (icerik yok)")
    md = yz.md(slug)
    md, redakte = redakte_uygula(md)
    meta = {"kind": "ipynb", "redacted": redakte, "cells": sum(sayilan.values()),
            "code_cells": sayilan.get("code", 0), "markdown_cells": sayilan.get("markdown", 0),
            "total_cells": len(hucreler), "kernel": kernel or "python", "pages": len(pages),
            "gorseller": gk.toplam}
    return {"md": md, "meta": meta, "tables": [], "slides": []}


# --------------------------------------------------------------------------- #
# DOCX zenginlestirme (mammoth + python-docx; yalniz metin_donustur'dan cagrilir)
# --------------------------------------------------------------------------- #
def _wq(tag: str) -> str:
    return f"{{http://schemas.openxmlformats.org/wordprocessingml/2006/main}}{tag}"


def zengin_var() -> bool:
    """mammoth veya python-docx import edilebiliyor mu?"""
    for ad in ("mammoth", "docx"):
        try:
            __import__(ad)
            return True
        except Exception:
            continue
    return False


def _docx_p_metinler(el) -> list:
    out = []
    for p in el.iter():
        if _yerel(p.tag) != "p":
            continue
        parcalar = []
        for x in p.iter():
            lt = _yerel(x.tag)
            if lt == "t":
                parcalar.append(x.text or "")
            elif lt == "tab":
                parcalar.append("\t")
            elif lt in ("br", "cr"):
                parcalar.append("\n")
        t = "".join(parcalar).strip()
        if t:
            out.append(t)
    return out


def _docx_xml_liste(z, adlar: set, onek: str, etiket=None) -> list:
    """word/<onek>N.xml dosyalarindan paragraf metinleri (etiket verilirse o cocuklar)."""
    out = []
    desen = re.compile(re.escape(onek) + r"\d*\.xml$")
    for ad in sorted(a for a in adlar if posixpath.dirname(a) == "word" and desen.match(posixpath.basename(a))):
        try:
            root = _xml_fromstring(z.read(ad))
        except Exception:
            continue
        if etiket:
            for el in root:
                if _yerel(el.tag) != etiket:
                    continue
                if el.get(_wq("type")) in ("separator", "continuationSeparator", "continuationNotice"):
                    continue
                if etiket in ("footnote", "endnote") and el.get(_wq("id")) in ("-1", "0"):
                    continue
                ps = _docx_p_metinler(el)
                if ps:
                    out.append(re.sub(r"\s+", " ", " ".join(ps)).strip())
        else:
            ps = _docx_p_metinler(root)
            if ps:
                out.append(re.sub(r"\s+", " ", " ".join(ps)).strip())
    return out


def _docx_pydocx_ustalt(path: Path):
    from docx import Document
    d = Document(str(path))
    ust, alt = [], []

    def ekle(liste, paragraflar):
        for p in paragraflar:
            t = re.sub(r"\s+", " ", p.text or "").strip()
            if t and t not in liste:
                liste.append(t)

    for s in d.sections:
        try:
            ekle(ust, s.header.paragraphs)
        except Exception:
            pass
        try:
            ekle(alt, s.footer.paragraphs)
        except Exception:
            pass
    return ust, alt


def _docx_pydocx_govde(path: Path) -> str:
    from docx import Document
    d = Document(str(path))
    out = []
    for p in d.paragraphs:
        t = (p.text or "").strip()
        if not t:
            continue
        try:
            stil = ((p.style.name if p.style is not None else "") or "").strip().lower()
        except Exception:
            stil = ""
        m = re.match(r"(?:heading|baslik|başlık)\s*(\d+)", stil)
        if stil == "title":
            out.append("# " + t)
        elif m:
            out.append("#" * max(1, min(6, int(m.group(1)))) + " " + t)
        else:
            out.append(t)
    for tbl in d.tables:
        rows = []
        for row in tbl.rows:
            rows.append([re.sub(r"\s+", " ", c.text or "").strip() for c in row.cells])
        if rows:
            out.append("\n".join(_pipe_tablo(rows)))
    return "\n\n".join(out)


def docx_zengin(path: Path) -> str:
    """docx -> zengin metin: mammoth (dipnot/liste/izlenen degisiklik) + python-docx
    (ustbilgi/altbilgi) + ham XML (yorumlar). Kutuphaneler yoksa/olamazsa eski
    metin_donustur.docx_metin davranisi (bozuk dosyada ValueError aynen yukselir)."""
    path = Path(path)
    govde, mammoth_kullanildi = None, False
    try:
        import mammoth
        with open(path, "rb") as f:
            html = (mammoth.convert_to_html(f).value or "").strip()
        if html:
            try:
                import markdownify
                govde = _md_sadelestir(markdownify.markdownify(
                    html, heading_style="ATX", bullets="-", strong_em_symbol="*",
                    escape_asterisks=False, escape_underscores=False))
            except ImportError:
                govde = _md_sadelestir(_basit_html_md(html))
            mammoth_kullanildi = True
    except Exception:
        govde = None
    if govde is None:
        try:
            govde = _docx_pydocx_govde(path)
        except ImportError:
            govde = None
        except Exception:
            govde = None
    if govde is None:
        import metin_donustur as _m
        return _m.docx_metin(path)
    parcalar = [govde] if govde.strip() else []
    ust = alt = None
    try:
        ust, alt = _docx_pydocx_ustalt(path)
    except Exception:
        ust = alt = None
    yorumlar, dipnotlar = [], []
    try:
        with zipfile.ZipFile(path) as z:
            adlar = set(z.namelist())
            if ust is None:
                ust = _docx_xml_liste(z, adlar, "header")
                alt = _docx_xml_liste(z, adlar, "footer")
            if "word/comments.xml" in adlar:
                yorumlar = _docx_xml_liste(z, adlar, "comments", "comment")
            if not mammoth_kullanildi:
                if "word/footnotes.xml" in adlar:
                    dipnotlar = _docx_xml_liste(z, adlar, "footnotes", "footnote")
                if "word/endnotes.xml" in adlar:
                    dipnotlar += _docx_xml_liste(z, adlar, "endnotes", "endnote")
    except Exception:
        ust = ust or []
        alt = alt or []
    for baslik, satirlar in (("## Üstbilgi", ust), ("## Altbilgi", alt),
                             ("## Yorumlar", yorumlar), ("## Dipnotlar", dipnotlar)):
        if satirlar:
            parcalar.append(baslik + "\n" + "\n".join(satirlar))
    return "\n\n".join(parcalar).strip()


# --------------------------------------------------------------------------- #
# Ana donusturucu (saf; diske yazmaz)
# --------------------------------------------------------------------------- #
def _anchor_coz(tables: list, md: str) -> None:
    """Tablolarin md_offset alanini (redakte sonrasi md uzerinde) doldurur."""
    for t in tables:
        capa = t.pop("_anchor", None)
        if not (isinstance(capa, tuple) and len(capa) == 2):
            t.setdefault("md_offset", 0)
            continue
        off = 0
        needle, bas = capa
        baslangic = md.find(bas) if bas else 0
        if baslangic < 0:
            baslangic = 0
        off = md.find(needle, baslangic) if needle else -1
        if off is None or off < 0:
            off = md.find(needle) if needle else -1
        if off is None or off < 0:
            off = 0
        t["md_offset"] = int(off)


def donustur_eser(src: Path, slug: str, figures_dir=None) -> dict:
    """Tek bir ofis kaynagini donustur; md/meta/tables/slides dondurur.

    figures_dir verilmezse hicbir dosyaya yazilmaz (saf). Verilirse (eser_yaz:
    `<space>/sources/figures/<slug>/`) gomulu gorseller (xlsx drawing, pptx media,
    ipynb image ciktilari, html/epub gorselleri) `<etiket>.<uz>` olarak oraya yazilir ve
    uygun olanlar gorsel_donustur ile tasvir edilir; md'ye `**Görsel ...**` satirlari girer,
    meta["gorseller"] = cikarilan gorsel sayisi.
    tables/slides satirlarinda 'book' yoktur; isle/eser_yaz ekler. Gizlilik redaksiyonu
    md'ye uygulanir; meta["redacted"] bulgu sayisidir.
    """
    src = Path(src)
    ext = src.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        sonuc = _xlsx_donustur(src, slug, figures_dir=figures_dir)
    elif ext == ".xls":
        sonuc = xls_donustur(src, slug, figures_dir=figures_dir)
    elif ext in CALAMINE_UZANTILARI:
        return calamine_donustur(src, slug, ext)
    elif ext == ".pptx":
        sonuc = _pptx_donustur(src, slug, figures_dir=figures_dir)
    elif ext == ".ppt":
        sonuc = _ppt_donustur(src, slug, figures_dir=figures_dir)
    elif ext in (".csv", ".tsv"):
        sonuc = _csv_donustur(src, slug)
    elif ext in (".html", ".htm"):
        sonuc = _html_donustur(src, slug, figures_dir=figures_dir)
    elif ext == ".epub":
        sonuc = _epub_donustur(src, slug, figures_dir=figures_dir)
    elif ext == ".ipynb":
        sonuc = _ipynb_donustur(src, slug, figures_dir=figures_dir)
    else:
        raise ValueError(f"desteklenmeyen uzanti: {ext or '(yok)'}")
    meta = sonuc["meta"]
    meta.setdefault("redacted", 0)
    _anchor_coz(sonuc.get("tables") or [], sonuc["md"])
    return {"md": sonuc["md"], "meta": meta, "tables": sonuc.get("tables") or [],
            "slides": sonuc.get("slides") or []}


# --------------------------------------------------------------------------- #
# Slug, log, indeks (kitap bazli atomik) ve yazma
# --------------------------------------------------------------------------- #
_TR_MAP = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
                         "â": "a", "î": "i", "û": "u"})
OFIS_LOG_ALANLARI = ["file", "slug", "kind", "status", "note", "at"]


def slugify(name: str) -> str:
    """metin_donustur.slugify ile ayni: kucuk harf, TR->ASCII, alnum-disi -> '-', bos 'belge'."""
    s = (name or "").strip().lower().translate(_TR_MAP)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "belge"


def _slug_ata(src: Path, kullanilan: set, pdf_sluglari: set) -> str:
    """metin_donustur._slug_ata ile ayni mantik (varsa onu cagirir)."""
    try:
        import metin_donustur as _m
        if hasattr(_m, "_slug_ata"):
            return _m._slug_ata(src, kullanilan, pdf_sluglari)
    except Exception:
        pass
    base = slugify(src.stem)
    aday, i = base, 2
    while aday in kullanilan or aday in pdf_sluglari:
        aday = f"{base}-{i}"
        i += 1
    kullanilan.add(aday)
    return aday


def pdf_sluglari(raw: Path) -> set:
    """sources/raw'daki PDF kokleri (marker_runner'in cleaned klasorleri ezilmesin)."""
    out = set()
    try:
        for p in Path(raw).iterdir():
            if p.is_file() and p.suffix.lower() == ".pdf":
                out.add(p.stem)
                out.add(slugify(p.stem))
    except OSError:
        pass
    return out


def log_kaydet(space, file: str, slug: str, kind: str, status: str, note: str = "") -> None:
    """outputs/logs/ofis_donustur.csv'ye satir ekle (file,slug,kind,status,note,at)."""
    try:
        logs = Path(space) / "outputs" / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        yol = logs / "ofis_donustur.csv"
        yeni = not yol.exists()
        with open(yol, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if yeni:
                w.writerow(OFIS_LOG_ALANLARI)
            w.writerow([file, slug, kind, status, note, time.strftime("%Y-%m-%d %H:%M:%S")])
    except OSError:
        pass


def _jsonl_kitap_guncelle(yol: Path, book: str, yeni) -> None:
    """jsonl: ayni 'book' satirlarini cikar + yenilerini ekle; tmp + os.replace."""
    mevcut = []
    if yol.is_file():
        try:
            for ln in yol.read_text(encoding="utf-8", errors="replace").split("\n"):   # splitlines U+2028'de de boler
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    r = json.loads(ln)
                except Exception:
                    continue
                if isinstance(r, dict) and r.get("book") != book:
                    mevcut.append(r)
        except OSError:
            mevcut = []
    satirlar = mevcut + [{"book": book, **{k: v for k, v in dict(r).items() if k != "book"}}
                         for r in (yeni or [])]
    if not satirlar and not yol.exists():
        return
    yol.parent.mkdir(parents=True, exist_ok=True)
    tmp = yol.with_name(f"{yol.name}.tmp_{os.getpid()}_{int(time.time() * 1000) % 100000}")
    icerik = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in satirlar)
    tmp.write_text(icerik, encoding="utf-8", newline="\n")
    os.replace(tmp, yol)


def indeks_guncelle(space, slug: str, tables, slides) -> None:
    """index/tables/tables.jsonl + index/slides.jsonl: kitap bazli atomik guncelleme."""
    idx = Path(space) / "index"
    _jsonl_kitap_guncelle(idx / "tables" / "tables.jsonl", slug, tables)
    _jsonl_kitap_guncelle(idx / "slides.jsonl", slug, slides)


def _atomik_yaz(yol: Path, metin: str) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    tmp = yol.with_name(f".{yol.name}.tmp_{os.getpid()}")
    tmp.write_text(metin, encoding="utf-8", newline="\n")
    os.replace(tmp, yol)


def eser_yaz(space, src, slug: str) -> dict:
    """Tek ofis kaynagini donustur + cleaned/<slug>/<slug>.md + _meta.json + indeks yaz.

    Resume kontrolu cagirana aittir. Doner: {"kind","meta","sayfa"}.
    """
    space = Path(space)
    src = Path(src)
    kabul, neden = intake_dogrula(src)
    if not kabul:
        raise ValueError(f"intake red: {neden}")
    # gomulu gorseller: <space>/sources/figures/<slug>/<etiket>.<uz> (tasvirli)
    eser = donustur_eser(src, slug, figures_dir=space / "sources" / "figures" / slug)
    hedef = space / "cleaned" / slug
    _atomik_yaz(hedef / f"{slug}.md", eser["md"])
    _atomik_yaz(hedef / "_meta.json", json.dumps(eser["meta"], ensure_ascii=False, indent=1))
    indeks_guncelle(space, slug, eser["tables"], eser["slides"])
    return {"kind": eser["meta"].get("kind") or kind_algila(src), "meta": eser["meta"],
            "sayfa": sayfa_sayisi(eser["md"])}


# --------------------------------------------------------------------------- #
# Isleyici: sources/raw ofis dosyalari -> cleaned + indeks + log
# --------------------------------------------------------------------------- #
def isle(space, redo: bool = False, sessiz: bool = False) -> dict:
    """sources/raw icindeki ofis dosyalarini donusturur; sayim sozlugu dondurur.

    Slug plani tum desteklenen kaynaklar (metin + ofis) uzerinden, dosya adi sirasiyla
    hesaplanir; boylece metin_donustur.isle ile ayni dosya ayni slug'i alir.
    """
    space = Path(space)
    raw = space / "sources" / "raw"
    clean = space / "cleaned"
    n = {"islenen": 0, "atlanan": 0, "hatali": 0}

    def say(msg: str) -> None:
        if not sessiz:
            print(msg, flush=True)

    if not raw.is_dir():
        say("ofis_donustur: sources/raw yok, yapilacak is yok")
        return n
    try:
        tum = sorted((p for p in raw.iterdir()
                      if p.is_file() and p.suffix.lower() in DESTEKLENEN + METIN_UZANTILARI),
                     key=lambda p: p.name.lower())
    except OSError as e:
        say(f"ofis_donustur: sources/raw okunamadi: {e}")
        return n
    ofisler = [p for p in tum if p.suffix.lower() in DESTEKLENEN]
    if not ofisler:
        say("ofis_donustur: donusturulecek ofis dosyasi yok (no-op)")
        return n
    pdf_slug = pdf_sluglari(raw)
    kullanilan, plan = set(), {}
    for p in tum:
        plan[p.name] = _slug_ata(p, kullanilan, pdf_slug)
    say(f"ofis_donustur: {len(ofisler)} kaynak")
    for idx, src in enumerate(ofisler, 1):
        slug = plan[src.name]
        kind = kind_algila(src)
        md = clean / slug / f"{slug}.md"
        try:
            if (not redo and md.is_file() and md.stat().st_size > 0
                    and md.stat().st_mtime >= src.stat().st_mtime):
                n["atlanan"] += 1
                log_kaydet(space, src.name, slug, kind, "atlandi")
                say(f"[{idx}/{len(ofisler)}] ATLA (guncel): {src.name}")
                continue
            res = eser_yaz(space, src, slug)
            n["islenen"] += 1
            log_kaydet(space, src.name, slug, res["kind"], "ok", f"{res['sayfa']} sayfa")
            say(f"[{idx}/{len(ofisler)}] OK: {src.name} -> cleaned/{slug}/{slug}.md "
                f"({res['kind']}, {res['sayfa']} sayfa)")
        except Exception as e:  # bozuk dosya kosuyu oldurmez
            n["hatali"] += 1
            log_kaydet(space, src.name, slug, kind, "hata", f"{type(e).__name__}: {e}")
            say(f"[{idx}/{len(ofisler)}] HATA {src.name}: {type(e).__name__}: {e}")
    say(f"OFIS DONUSTUR: islenen={n['islenen']} atlanan={n['atlanan']} hatali={n['hatali']}")
    return n


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="KOVAN ofis/format -> Markdown donusturucu")
    ap.add_argument("space", nargs="?", default="",
                    help="petek kok klasoru (bos: KOVAN_SPACE / kovan_paths.space_root())")
    ap.add_argument("--redo", action="store_true", help="hedef md guncel olsa bile yeniden uret")
    args = ap.parse_args(argv)
    space = Path(args.space).expanduser() if args.space else kp.space_root()
    try:
        space = space.resolve()
    except OSError:
        space = space.absolute()
    if not space.is_dir():
        print(f"HATA: space klasoru bulunamadi: {space}")
        return 2
    isle(space, redo=args.redo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

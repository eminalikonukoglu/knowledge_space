# -*- coding: utf-8 -*-
"""Toplu ithalat (D32 / S-5): DOI, arXiv, URL listesi; BibTeX, RIS, CSV; tek URL; yerel klasör.

Akış: girdi ayrıştır → çözümle (DOI: Crossref → DataCite → Unpaywall [e-posta varsa];
arXiv: export.arxiv.org id_list; URL: doğrudan aday) → politika.siniflandir (kara liste engeli sürer)
→ tekilleştir (esle.tekillestir) → (--indir) GuvenliIndirici ile gelen/ teslimi → raporlar.

Çıktı (iş klasörü): sonuclar.jsonl, sonuclar.csv, kaynak_kuyrugu.jsonl, indirilenler.json, durum.json,
rapor.md, is.json, girdiler.jsonl, toplu_rapor.json; indirilen dosyalar `gelen/` kutusuna gider.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from . import akis, esle, politika
from .adaptorler.arxiv import ArxivAdaptor
from .adaptorler.crossref import CrossrefAdaptor
from .adaptorler.datacite import DataCiteAdaptor
from .adaptorler import unpaywall as upw_mod
from .ayarlar import Ayarlar, ayarlari_yukle
from .http import HttpHatasi
from .indir import GuvenliIndirici, sha256_dosya
from .kayit import (Kayit, _yaz_atomik, arxiv_temel, json_yaz, jsonl_yaz, kayit_id, normalize_arxiv, normalize_doi,
                    simdi_iso, slug_uret, yil_bul)

TURLER = ("doi", "arxiv", "url", "bibtex", "ris", "csv")
_URL_RE = re.compile(r"^https?://\S+$", re.I)

# Yerel klasör ithalatında kabul edilen belge/görsel uzantıları (grind hattına girer).
KLASOR_UZANTILARI = frozenset({
    ".pdf", ".epub", ".txt", ".md", ".html", ".htm", ".xml", ".tei",
    ".docx", ".doc", ".odt", ".rtf", ".pptx", ".ppt", ".xlsx", ".xls",
    ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".gif", ".bmp", ".webp",
})


# --------------------------------------------------------------------------- girdi ayrıştırma

def _girdi(tur: str, deger: str, ham: str | None = None, **meta) -> dict:
    d = {"tur": tur, "deger": deger, "ham": ham if ham is not None else deger}
    for k in ("baslik", "yazarlar", "yil", "url", "doi", "arxiv", "dergi_yayinci"):
        v = meta.get(k)
        if v not in (None, "", []):
            d[k] = v
    return d


def _yazar_duzelt(ad: str) -> str:
    s = " ".join(str(ad or "").split())
    if "," in s and s.count(",") == 1:
        soyad, adi = [x.strip() for x in s.split(",", 1)]
        if soyad and adi:
            return f"{adi} {soyad}"
    return s


def _satir_coz(ham: str, tur: str | None) -> dict | None:
    """Tek satırı (DOI / arXiv / URL) ayrıştırır; tanınmazsa None."""
    s = " ".join(str(ham or "").split())
    if not s:
        return None
    if tur in (None, "doi"):
        doi = normalize_doi(s)
        if doi:
            return _girdi("doi", doi, ham=s)
    if tur in (None, "arxiv"):
        arx = normalize_arxiv(s)
        if arx:
            return _girdi("arxiv", arx, ham=s)
    if tur in (None, "url") and _URL_RE.match(s):
        return _girdi("url", s, ham=s)
    return None


def _bibtex_alanlari(govde: str) -> dict:
    """BibTeX alan gövdesini ('title = {..}, year = 2020, ...') sözlüğe çevirir (iç içe süslü parantez destekli)."""
    out: dict[str, str] = {}
    i, n = 0, len(govde)
    while i < n:
        while i < n and govde[i] in " \t\r\n,":
            i += 1
        m = re.match(r"([A-Za-z][A-Za-z0-9_\-]*)\s*=\s*", govde[i:])
        if not m:
            j = govde.find(",", i)
            if j < 0:
                break
            i = j + 1
            continue
        ad = m.group(1).lower()
        i += m.end()
        if i >= n:
            break
        if govde[i] == "{":
            derinlik, j = 0, i
            while j < n:
                if govde[j] == "{":
                    derinlik += 1
                elif govde[j] == "}":
                    derinlik -= 1
                    if derinlik == 0:
                        break
                j += 1
            deger = govde[i + 1:j]
            i = j + 1
        elif govde[i] == '"':
            j, derinlik = i + 1, 0
            while j < n:
                if govde[j] == "{":
                    derinlik += 1
                elif govde[j] == "}":
                    derinlik = max(0, derinlik - 1)
                elif govde[j] == '"' and derinlik == 0:
                    break
                j += 1
            deger = govde[i + 1:j]
            i = j + 1
        else:
            m2 = re.match(r"[^,\r\n}]+", govde[i:])
            deger = m2.group(0).strip() if m2 else ""
            i += m2.end() if m2 else 0
        out.setdefault(ad, " ".join(deger.split()))
    return out


def _bibtex_ayristir(metin: str) -> tuple[list[dict], list[dict]]:
    girdiler: list[dict] = []
    hatalar: list[dict] = []
    for m in re.finditer(r"@(\w+)\s*\{", metin):
        tur = m.group(1).lower()
        if tur in ("comment", "preamble", "string"):
            continue
        i, derinlik, j = m.end(), 1, m.end()
        while j < len(metin) and derinlik > 0:
            if metin[j] == "{":
                derinlik += 1
            elif metin[j] == "}":
                derinlik -= 1
            j += 1
        govde = metin[i:j - 1]
        anahtar, _, alan_govde = govde.partition(",")
        alanlar = _bibtex_alanlari(alan_govde)
        ham = f"@{tur}{{{anahtar.strip()}}}"
        doi = normalize_doi(alanlar.get("doi"))
        url = alanlar.get("url") if _URL_RE.match(alanlar.get("url") or "") else None
        arx = normalize_arxiv(alanlar.get("eprint") or alanlar.get("arxiv") or "")
        if not arx and url:
            arx = normalize_arxiv(url)
        baslik = alanlar.get("title")
        yazarlar = [_yazar_duzelt(x) for x in re.split(r"\s+and\s+", alanlar.get("author") or "") if x.strip()]
        yil = yil_bul(alanlar.get("year") or alanlar.get("date"))
        dergi = alanlar.get("journal") or alanlar.get("booktitle") or alanlar.get("publisher") or alanlar.get("school")
        meta = {"baslik": baslik, "yazarlar": yazarlar, "yil": yil, "dergi_yayinci": dergi}
        if doi:
            girdiler.append(_girdi("doi", doi, ham=ham, **meta))
        elif arx:
            girdiler.append(_girdi("arxiv", arx, ham=ham, **meta))
        elif url:
            girdiler.append(_girdi("url", url, ham=ham, **meta))
        else:
            hatalar.append({"ham": ham, "neden": "bibtex: doi/eprint/url alanı yok"})
    return girdiler, hatalar


def _ris_ayristir(metin: str) -> tuple[list[dict], list[dict]]:
    kayitlar: list[dict] = []
    mevcut: dict[str, list[str]] = {}

    def _kapat():
        nonlocal mevcut
        if mevcut:
            kayitlar.append(mevcut)
        mevcut = {}

    for satir in metin.splitlines():
        m = re.match(r"^([A-Z][A-Z0-9])\s{2}-\s?(.*)$", satir)
        if not m:
            continue
        etiket, deger = m.group(1), m.group(2).strip()
        if etiket == "ER":
            _kapat()
            continue
        if deger:
            mevcut.setdefault(etiket, []).append(deger)
    _kapat()
    girdiler: list[dict] = []
    hatalar: list[dict] = []
    for rec in kayitlar:
        def ilk(*etiketler):
            for e in etiketler:
                if rec.get(e):
                    return rec[e][0]
            return None

        ham = (ilk("TI", "T1", "ID") or "")[:120]
        doi = normalize_doi(ilk("DO", "DOi"))
        url_ham = ilk("UR", "L1", "L2")
        url = url_ham if _URL_RE.match(url_ham or "") else None
        arx = normalize_arxiv(url or "") if url else None
        baslik = ilk("TI", "T1", "CT", "BT")
        yazarlar = [_yazar_duzelt(x) for x in (rec.get("AU") or []) + (rec.get("A1") or []) if x.strip()]
        yil = yil_bul(ilk("PY", "Y1", "DA"))
        dergi = ilk("JO", "JF", "T2", "PB", "DB")
        meta = {"baslik": baslik, "yazarlar": yazarlar, "yil": yil, "dergi_yayinci": dergi}
        if doi:
            girdiler.append(_girdi("doi", doi, ham=ham, **meta))
        elif arx:
            girdiler.append(_girdi("arxiv", arx, ham=ham, **meta))
        elif url:
            girdiler.append(_girdi("url", url, ham=ham, **meta))
        else:
            hatalar.append({"ham": ham or "RIS kaydı", "neden": "ris: DOI/URL alanı yok"})
    return girdiler, hatalar


_CSV_ESLE = {
    "doi": ("doi", "doi_url", "doi url"),
    "arxiv": ("arxiv", "arxiv_id", "arxiv id", "eprint"),
    "url": ("url", "link", "adres", "kaynak_url", "href", "uri"),
    "baslik": ("title", "baslik", "başlık", "name", "isim"),
    "yazarlar": ("author", "authors", "yazar", "yazarlar"),
    "yil": ("year", "yil", "yıl", "date", "tarih"),
}
_CSV_ALIAS_TOPLAM = {a for degerler in _CSV_ESLE.values() for a in degerler}


def _csv_ayristir(metin: str) -> tuple[list[dict], list[dict]]:
    girdiler: list[dict] = []
    hatalar: list[dict] = []
    try:
        lehce = csv.Sniffer().sniff(metin[:4096], delimiters=",;\t|").delimiter
    except Exception:
        lehce = ","
    try:
        rows = [r for r in csv.reader(io.StringIO(metin), delimiter=lehce) if any(str(c).strip() for c in r)]
    except csv.Error as e:
        return [], [{"ham": "csv", "neden": f"csv çözümlenemedi: {e}"}]
    if not rows:
        return [], []
    ilk = [str(h).strip().lower().lstrip("\ufeff") for h in rows[0]]
    kolonlar: dict[str, int] = {}
    for ad, esler in _CSV_ESLE.items():
        for i, h in enumerate(ilk):
            if h in esler and ad not in kolonlar:
                kolonlar[ad] = i
    if not ({"doi", "arxiv", "url"} & set(kolonlar)):
        # başlık satırı yok: her hücreyi satır olarak çöz (tek sütunlu DOI/URL/arXiv listesi)
        for r in rows:
            for c in r:
                s = str(c).strip()
                if not s:
                    continue
                g = _satir_coz(s, None)
                if g:
                    girdiler.append(g)
                else:
                    hatalar.append({"ham": s[:200], "neden": "csv: DOI/arXiv/URL değil"})
        return girdiler, hatalar
    for r in rows[1:]:
        def hucre(ad):
            i = kolonlar.get(ad)
            if i is None or i >= len(r):
                return ""
            return str(r[i]).strip()
        doi = normalize_doi(hucre("doi"))
        arx = normalize_arxiv(hucre("arxiv")) or normalize_arxiv(hucre("url") if _URL_RE.match(hucre("url")) else "")
        url_ham = hucre("url")
        url = url_ham if _URL_RE.match(url_ham) else None
        baslik = hucre("baslik") or None
        yazarlar = []
        if hucre("yazarlar"):
            yazarlar = [_yazar_duzelt(x) for x in re.split(r"\s*(?:;|\band\b)\s*", hucre("yazarlar")) if x.strip()]
        yil = yil_bul(hucre("yil"))
        meta = {"baslik": baslik, "yazarlar": yazarlar, "yil": yil}
        ham = lehce.join(str(c) for c in r)[:200]
        if doi:
            girdiler.append(_girdi("doi", doi, ham=ham, **meta))
        elif arx:
            girdiler.append(_girdi("arxiv", arx, ham=ham, **meta))
        elif url:
            girdiler.append(_girdi("url", url, ham=ham, **meta))
        else:
            hatalar.append({"ham": ham or "csv satırı", "neden": "csv: doi/arxiv/url sütunu boş veya geçersiz"})
    return girdiler, hatalar


def girdi_ayristir(metin: str, tur: str | None = None) -> tuple[list[dict], list[dict]]:
    """Girdi metnini (DOI/arXiv/URL listesi, BibTeX, RIS, CSV) girdi sözlükleri + hatalar listesine ayırır."""
    metin = str(metin or "")
    t = str(tur).strip().lower() if tur else None
    if t is not None and t not in TURLER:
        raise ValueError(f"bilinmeyen girdi türü: {tur} (geçerli: {', '.join(TURLER)})")
    if t == "bibtex":
        return _bibtex_ayristir(metin)
    if t == "ris":
        return _ris_ayristir(metin)
    if t == "csv":
        return _csv_ayristir(metin)
    if t is None:
        if re.search(r"(?m)^\s*@\w+\s*\{", metin):
            return _bibtex_ayristir(metin)
        if re.search(r"(?m)^TY\s{2}-", metin):
            return _ris_ayristir(metin)
        ilk = metin.strip().splitlines()[0].lower() if metin.strip() else ""
        if any(ch in ilk for ch in ",;\t|"):
            basliklar = [h.strip().strip('"') for h in re.split(r"[,;\t|]", ilk)]
            if any(h in _CSV_ALIAS_TOPLAM for h in basliklar):
                return _csv_ayristir(metin)
    girdiler: list[dict] = []
    hatalar: list[dict] = []
    for satir in metin.splitlines():
        s = satir.strip()
        if not s or s.startswith("#"):
            continue
        g = _satir_coz(s, t)
        if g is None:
            neden = f"geçersiz {t} değeri" if t else "tanınmayan satır (DOI/arXiv/URL değil)"
            hatalar.append({"ham": s[:200], "neden": neden})
        else:
            girdiler.append(g)
    return girdiler, hatalar


# --------------------------------------------------------------------------- çözümleme

def _doi_crossref(doi: str, istemci, ay: Ayarlar) -> Kayit | None:
    url = "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/")
    ep = ay.eposta_etkin()
    if ep:
        url += "?" + urllib.parse.urlencode({"mailto": ep})
    data = istemci.json(url, cache_ttl=6 * 3600, kaynak="crossref", timeout=min(int(ay.zaman_asimi), 30), deneme=1)
    msg = data.get("message") if isinstance(data, dict) else None
    if not isinstance(msg, dict):
        return None
    return CrossrefAdaptor()._kayit(msg)


def _doi_datacite(doi: str, istemci, ay: Ayarlar) -> Kayit | None:
    url = "https://api.datacite.org/dois/" + urllib.parse.quote(doi, safe="/")
    data = istemci.json(url, headers={"Accept": "application/json"}, cache_ttl=6 * 3600, kaynak="datacite",
                        timeout=min(int(ay.zaman_asimi), 15), deneme=1)
    rec = data.get("data") if isinstance(data, dict) else None
    if not isinstance(rec, dict):
        return None
    return DataCiteAdaptor()._kayit(rec)


def _doi_unpaywall(doi: str, istemci, ay: Ayarlar, eposta=None) -> tuple[dict | None, str | None]:
    ep = str(eposta or ay.eposta_etkin() or "").strip()
    if not ep:
        return None, None
    url = ("https://api.unpaywall.org/v2/" + urllib.parse.quote(doi, safe="")
           + "?" + urllib.parse.urlencode({"email": ep}))
    data = istemci.json(url, cache_ttl=3 * 24 * 3600, kaynak="unpaywall", timeout=15, deneme=1)
    return (data if isinstance(data, dict) else None), url


def doi_kayit(doi: str, istemci, ay: Ayarlar, eposta=None, zenginlestir: bool = True) -> tuple[Kayit | None, list[str]]:
    """DOI → Kayit: Crossref → DataCite → (e-posta varsa) Unpaywall. Dönüş: (kayit | None, hata notları)."""
    doi = normalize_doi(doi)
    if not doi:
        return None, ["doi: geçersiz DOI"]
    hatalar: list[str] = []
    k: Kayit | None = None
    try:
        k = _doi_crossref(doi, istemci, ay)
        if k is not None:
            k.kaynaklar = list(dict.fromkeys(list(k.kaynaklar or []) + ["crossref"]))
    except HttpHatasi as e:
        hatalar.append(f"crossref: HTTP {e.durum}" if e.durum else f"crossref: {str(e)[:80]}")
        k = None
    except Exception as e:
        hatalar.append(f"crossref: {type(e).__name__}")
        k = None
    if k is None:
        try:
            k = _doi_datacite(doi, istemci, ay)
            if k is not None:
                k.kaynaklar = list(dict.fromkeys(list(k.kaynaklar or []) + ["datacite"]))
        except HttpHatasi as e:
            hatalar.append(f"datacite: HTTP {e.durum}" if e.durum else f"datacite: {str(e)[:80]}")
            k = None
        except Exception as e:
            hatalar.append(f"datacite: {type(e).__name__}")
            k = None
    upw_data, upw_url = None, None
    if zenginlestir and (str(eposta or ay.eposta_etkin() or "").strip()):
        try:
            upw_data, upw_url = _doi_unpaywall(doi, istemci, ay, eposta)
        except HttpHatasi as e:
            hatalar.append(f"unpaywall: HTTP {e.durum}" if e.durum else "unpaywall: hata")
        except Exception as e:
            hatalar.append(f"unpaywall: {type(e).__name__}")
    if k is None and upw_data:
        k = Kayit(baslik=str(upw_data.get("title") or doi), yil=yil_bul(upw_data.get("year")),
                  dergi_yayinci=upw_data.get("journal_name") or upw_data.get("publisher"),
                  doi=normalize_doi(upw_data.get("doi")) or doi,
                  url=upw_data.get("doi_url") or f"https://doi.org/{doi}", url_inis=f"https://doi.org/{doi}",
                  acik_erisim=upw_data.get("is_oa") if isinstance(upw_data.get("is_oa"), bool) else None,
                  acik_erisim_durumu=upw_data.get("oa_status"), kaynaklar=["unpaywall"])
    if k is not None:
        if k.doi is None:
            k.doi = doi
        if upw_data and zenginlestir:
            upw_mod.uygula(k, upw_data, upw_url)
    else:
        hatalar.append("DOI çözümlenemedi (Crossref/DataCite/Unpaywall kayıt döndürmedi)")
    return k, hatalar


def arxiv_getir(idler: list[str], istemci, ay: Ayarlar, gruplama: int = 20) -> tuple[dict[str, Kayit], list[dict]]:
    """arXiv id_list → {temel_id: Kayit}. Tek istekte toplu çekim (en fazla 20'lik gruplar)."""
    sonuc: dict[str, Kayit] = {}
    hatalar: list[dict] = []
    ad = ArxivAdaptor()
    tekil = list(dict.fromkeys(normalize_arxiv(x) or str(x) for x in idler if str(x or "").strip()))
    for i in range(0, len(tekil), max(1, int(gruplama))):
        grup = tekil[i:i + max(1, int(gruplama))]
        url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
            {"id_list": ",".join(grup), "max_results": str(len(grup))})
        try:
            xml = istemci.metin(url, cache_ttl=6 * 3600, kaynak="arxiv", timeout=min(max(int(ay.zaman_asimi), 20), 40),
                                deneme=2)
            kok = ET.fromstring(xml.encode("utf-8"))
            for k in ad.entrylerden_kayitlar(kok):
                aid = (k.dis_kimlikler or {}).get("arxiv") or ""
                sonuc[arxiv_temel(normalize_arxiv(aid)) or aid] = k
        except HttpHatasi as e:
            hatalar.append({"tur": "arxiv", "deger": ",".join(grup),
                            "neden": f"arxiv: HTTP {e.durum}" if e.durum else f"arxiv: {str(e)[:80]}"})
        except Exception as e:
            hatalar.append({"tur": "arxiv", "deger": ",".join(grup), "neden": f"arxiv: {type(e).__name__}: {str(e)[:100]}"})
    return sonuc, hatalar


def _bicim_tahmin(url: str) -> str:
    yol = urllib.parse.urlsplit(url).path.lower()
    if yol.endswith(".epub"):
        return "epub"
    if yol.endswith(".txt"):
        return "txt"
    if yol.endswith((".xml", ".tei")):
        return "xml-jats"
    return "pdf"


def _url_kayit(url: str, girdi: dict | None = None, baslik: str | None = None) -> Kayit:
    g = dict(girdi or {})
    yol = urllib.parse.urlsplit(url).path
    ad = urllib.parse.unquote(Path(yol).name) if yol else ""
    stem = Path(ad).stem if ad else ""
    bas = baslik or g.get("baslik") or stem or urllib.parse.urlsplit(url).hostname or url
    k = Kayit(baslik=str(bas)[:500], yazarlar=list(g.get("yazarlar") or []), yil=g.get("yil"),
              url=url, url_inis=url, kaynaklar=["toplu"], notlar="toplu ithalat: doğrudan URL")
    k.dosya_ekle(url, _bicim_tahmin(url), True, "toplu")
    k.kanit_ekle("url", url, "toplu", url)
    return k


def _listeden_kayit(girdi: dict, neden: str) -> Kayit | None:
    """Listede gelen künye alanlarıyla (başlık/yazar/yıl) yedek kayıt; başlık yoksa None."""
    baslik = girdi.get("baslik")
    if not baslik:
        return None
    tur, deger = girdi.get("tur"), str(girdi.get("deger") or "")
    doi = normalize_doi(deger) if tur == "doi" else normalize_doi(girdi.get("doi"))
    arx = normalize_arxiv(deger) if tur == "arxiv" else normalize_arxiv(girdi.get("arxiv"))
    if tur == "url":
        url = deger
    elif tur == "doi":
        url = f"https://doi.org/{deger}"
    else:
        url = f"https://arxiv.org/abs/{deger}"
    kimlik = {}
    if arx:
        kimlik["arxiv"] = arx
    return Kayit(baslik=str(baslik)[:500], yazarlar=list(girdi.get("yazarlar") or []), yil=girdi.get("yil"),
                 doi=doi, dis_kimlikler=kimlik, dergi_yayinci=girdi.get("dergi_yayinci"), url=url, url_inis=url,
                 kaynaklar=["toplu_liste"], notlar=f"toplu ithalat: liste künyesi ({neden})"[:1000])


def _kayit_bul(kayitlar: list[Kayit], g: dict) -> Kayit | None:
    tur, deger = g.get("tur"), g.get("deger")
    for k in kayitlar:
        if tur == "doi" and k.doi and k.doi == normalize_doi(deger):
            return k
        if tur == "arxiv" and arxiv_temel(normalize_arxiv((k.dis_kimlikler or {}).get("arxiv") or "")) == \
                arxiv_temel(normalize_arxiv(deger)):
            return k
        if tur == "url" and (k.url == deger or any(f.get("url") == deger for f in k.dosyalar or [])):
            return k
    if g.get("baslik"):
        for k in kayitlar:
            if k.baslik == g["baslik"]:
                return k
    return None


def _grind_calistir(petek: str, gelen_dir) -> dict:
    try:
        komut = [sys.executable, str(Path(__file__).resolve().parents[1] / "kovan_grind.py"),
                 "--space", str(petek), "--inbox", str(gelen_dir), "--once"]
        cp = subprocess.run(komut, capture_output=True, text=True, timeout=3600)
        return {"rc": cp.returncode, "cikti": (cp.stdout or "")[-1500:], "hata": (cp.stderr or "")[-800:]}
    except Exception as e:
        return {"rc": None, "hata": f"{type(e).__name__}: {e}"}


# --------------------------------------------------------------------------- ana akışlar

def toplu_isle(icerik=None, *, dosya=None, tur: str | None = None, istemci=None, ayarlar: Ayarlar | None = None,
               indir: bool = False, cikti=None, job_id: str | None = None, eposta=None, petek=None,
               grind: bool = False, uyku=time.sleep, indirici: GuvenliIndirici | None = None, url_denetci=None,
               acici=None, gelen_dir=None, zenginlestir: bool = True, baslik: str | None = None) -> dict:
    """Toplu ithalat: girdiyi çözümler, kayıtları yazar, isteğe bağlı indirir, raporları üretir."""
    t0 = time.monotonic()
    ay = ayarlar or ayarlari_yukle()
    if eposta and str(eposta).strip():
        ay = ay.ile(eposta=str(eposta).strip())
    metin = icerik
    kaynak_etiket = "icerik"
    if dosya is not None:
        if str(dosya) == "-":
            metin = sys.stdin.read()
            kaynak_etiket = "stdin"
        else:
            p = Path(dosya)
            if not p.is_file():
                raise FileNotFoundError(f"girdi dosyası yok: {dosya}")
            ham_bayt = p.read_bytes()
            try:
                metin = ham_bayt.decode("utf-8-sig")
            except UnicodeDecodeError:
                metin = ham_bayt.decode("latin-1")
            kaynak_etiket = p.name
            if tur is None:
                uz = p.suffix.lower()
                tur = {".bib": "bibtex", ".bibtex": "bibtex", ".ris": "ris", ".csv": "csv", ".tsv": "csv"}.get(uz)
    if metin is None:
        raise ValueError("toplu ithalat için içerik veya dosya gerekli")
    girdiler, hatalar = girdi_ayristir(metin, tur)
    if not girdiler and not hatalar:
        raise ValueError("girdi boş: DOI/arXiv/URL listesi, BibTeX, RIS veya CSV verin")
    sorgu_etiket = f"toplu: {kaynak_etiket}"
    kok_jid = job_id or f"toplu-{slug_uret(kaynak_etiket, 30)}-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    if cikti:
        is_dir = Path(cikti)
        jid = job_id or is_dir.name
    else:
        jid, n = kok_jid, 1
        while (Path(ay.kaynak_dir) / "isler" / jid).exists():
            n += 1
            jid = f"{kok_jid}-{n}"
        is_dir = Path(ay.kaynak_dir) / "isler" / jid
    if is_dir.exists() and (is_dir / ".kilit").exists():
        raise RuntimeError(f"iş kilitli/sürüyor: {is_dir}")
    is_dir.mkdir(parents=True, exist_ok=True)
    (is_dir / ".kilit").write_text(json.dumps({"pid": os.getpid(), "zaman": simdi_iso()}), encoding="utf-8")
    ist, onb = akis._istemci_kur(ay, istemci)
    try:
        arxiv_girdiler = [g for g in girdiler if g["tur"] == "arxiv"]
        arxiv_harita: dict[str, Kayit] = {}
        if arxiv_girdiler:
            arxiv_harita, ax_hatalar = arxiv_getir([g["deger"] for g in arxiv_girdiler], ist, ay)
            hatalar = list(hatalar) + list(ax_hatalar)
        kayitlar_raw: list[Kayit] = []
        satirlar: list[dict] = []
        gorulen: dict[str, int] = {}
        for idx, g in enumerate(girdiler, 1):
            if baslik and g["tur"] == "url" and not g.get("baslik"):
                g["baslik"] = baslik
            anahtar = f"{g['tur']}:{g['deger']}"
            if anahtar in gorulen:
                satirlar.append({"sira": idx, "ham": g.get("ham"), "tur": g["tur"], "deger": g["deger"],
                                 "durum": "tekrar", "kayit_id": None, "neden": None, "kaynaklar": []})
                continue
            gorulen[anahtar] = idx
            k: Kayit | None = None
            neden: str | None = None
            kaynak_adlari: list[str] = []
            if g["tur"] == "doi":
                try:
                    k, res_hatalar = doi_kayit(g["deger"], ist, ay, eposta, zenginlestir=zenginlestir)
                except Exception as e:
                    k, res_hatalar = None, [f"{type(e).__name__}: {str(e)[:100]}"]
                if k is None:
                    neden = "; ".join(res_hatalar)[:240] or "DOI çözümlenemedi"
                    k = _listeden_kayit(g, neden)
                else:
                    kaynak_adlari = list(k.kaynaklar or [])
                    if g.get("baslik") and (not k.baslik or k.baslik.lower() == (k.doi or "").lower()):
                        k.baslik = str(g["baslik"])[:500]
                    if g.get("yazarlar") and not k.yazarlar:
                        k.yazarlar = list(g["yazarlar"])[:50]
                    if g.get("yil") and not k.yil:
                        k.yil = g["yil"]
            elif g["tur"] == "arxiv":
                k = arxiv_harita.get(arxiv_temel(normalize_arxiv(g["deger"])) or g["deger"])
                if k is not None:
                    k = k.kopya()
                    kaynak_adlari = list(k.kaynaklar or [])
                    if g.get("baslik") and not k.baslik:
                        k.baslik = str(g["baslik"])[:500]
                else:
                    neden = "arxiv: kayıt döndürülmedi (id geçersiz veya API hatası)"
                    k = _listeden_kayit(g, neden)
            elif g["tur"] == "url":
                k = _url_kayit(g["deger"], g, baslik)
                kaynak_adlari = ["toplu"]
            if k is None:
                hatalar.append({"ham": g.get("ham"), "tur": g["tur"], "deger": g["deger"],
                                "neden": neden or "çözümlenemedi"})
                satirlar.append({"sira": idx, "ham": g.get("ham"), "tur": g["tur"], "deger": g["deger"],
                                 "durum": "hata", "kayit_id": None, "neden": neden, "kaynaklar": []})
                continue
            if neden:
                k.notlar = ((k.notlar + " · ") if k.notlar else "") + f"toplu: {neden}"[:300]
            politika.siniflandir(k)
            k.sorgu = sorgu_etiket
            kayitlar_raw.append(k)
            satirlar.append({"sira": idx, "ham": g.get("ham"), "tur": g["tur"], "deger": g["deger"],
                             "durum": "kayit", "kayit_id": None, "neden": neden,
                             "kaynaklar": kaynak_adlari or list(k.kaynaklar or [])})
        kayitlar = esle.tekillestir(kayitlar_raw)
        for k in kayitlar:
            politika.siniflandir(k)
            k.job_id = jid
        sira_haritasi = {s["sira"]: s for s in satirlar}
        for idx, g in enumerate(girdiler, 1):
            s = sira_haritasi.get(idx)
            if s and s.get("durum") == "kayit":
                hedef = _kayit_bul(kayitlar, g)
                if hedef is not None:
                    s["kayit_id"] = hedef.id
        indirme_sonuclari: list[dict] = []
        gd = Path(gelen_dir) if gelen_dir else Path(ay.gelen_dir)
        if indir and kayitlar:
            if indirici is None:
                indirici = GuvenliIndirici(ay, gelen_dir=gd, kisisel_dahil=True, uyku=uyku,
                                           url_denetci=url_denetci, acici=acici)
            for k in kayitlar:
                izin, _n = politika.indirilebilir_mi(k, True)
                if not izin:
                    continue
                res = indirici.indir_kayit(k)
                res = {"id": k.id, "baslik": k.baslik, **res, "zaman": simdi_iso()}
                k.durum = res.get("durum")
                if k.durum in ("dogrulandi", "mevcut"):
                    k.dosya = akis._dosya_alani(k, res)
                    if not k.notlar:
                        k.notlar = res.get("not") or ""
                akis._sonuc_koy(indirme_sonuclari, res)
        basarili = sum(1 for r in indirme_sonuclari if r.get("durum") in ("dogrulandi", "mevcut"))
        st = {"surum": "1.0", "job_id": jid, "olusturuldu": simdi_iso(), "guncellendi": simdi_iso(), "durum": "bitti",
              "asamalar": {"arama": "atlandi", "tekillestirme": "tamam",
                           "zenginlestirme": "tamam" if zenginlestir else "atlandi", "politika": "tamam",
                           "indirme": (f"bitti ({len(indirme_sonuclari)} deneme, {basarili} başarılı)" if indir else "atlandi"),
                           "rapor": "tamam"},
              "parametreler": {"sorgu": sorgu_etiket, "kaynaklar": sorted({s for k in kayitlar for s in (k.kaynaklar or [])}),
                               "tur": tur, "dosya": kaynak_etiket, "indir": bool(indir), "girdi": len(girdiler),
                               "atlanan": len(hatalar), "petek": str(petek) if petek else None, "cikti": str(is_dir)},
              "kaynak_durumlari": [{"anahtar": "toplu", "ad": "Toplu ithalat", "tamam": True,
                                    "getirilen": len(kayitlar), "ham": len(girdiler), "toplam": None,
                                    "sure_ms": int((time.monotonic() - t0) * 1000), "hata": None, "ipucu": None,
                                    "kota": None}],
              "toplu": {"girdi_sayisi": len(girdiler), "cozulen": len(kayitlar), "atlanan": len(hatalar),
                        "hatalar": hatalar, "satirlar": satirlar},
              "ayarlar": {"gelen_dir": str(ay.gelen_dir), "kaynak_dir": str(ay.kaynak_dir)}}
        uyarilar: list[str] = []
        if hatalar:
            uyarilar.append(f"{len(hatalar)} girdi atlandı/çözümlenemedi (ayrıntı: toplu_rapor.json)")
        durum = akis._raporlari_yaz(is_dir, st, kayitlar, indirme_sonuclari, uyarilar)
        toplu_rapor = {"job_id": jid, "girdi": len(girdiler), "cozulen": len(kayitlar), "atlanan": len(hatalar),
                       "hatalar": hatalar, "satirlar": satirlar}
        json_yaz(is_dir / "toplu_rapor.json", toplu_rapor)
        jsonl_yaz(is_dir / "girdiler.jsonl", satirlar)
        st["ciktilar"].update({"girdiler": str(is_dir / "girdiler.jsonl"), "toplu_rapor": str(is_dir / "toplu_rapor.json"),
                               "gelen": str(gd)})
        if grind and petek:
            st["grind"] = _grind_calistir(str(petek), ay.gelen_dir)
        json_yaz(is_dir / "is.json", st)
        return {"tamam": True, "job_id": jid, "is_dir": str(is_dir), "sorgu": sorgu_etiket, "girdi": len(girdiler),
                "cozulen": len(kayitlar), "atlanan": len(hatalar), "hatalar": hatalar, "kayitlar": kayitlar,
                "indirme_sonuclari": indirme_sonuclari, "durum": durum, "sayaclar": st.get("sayaclar"),
                "ciktilar": st.get("ciktilar"), "uyarilar": uyarilar, "grind": st.get("grind")}
    finally:
        try:
            (is_dir / ".kilit").unlink()
        except OSError:
            pass
        if onb is not None:
            try:
                onb.kapat()
            except Exception:
                pass


def url_isle(url: str, *, baslik: str | None = None, **kw) -> dict:
    """Tek URL ithalatı: URL'yi doğrudan dosya adayı yapar (PDF/EPUB/TXT/XML), isteğe bağlı indirir."""
    u = str(url or "").strip()
    if not _URL_RE.match(u):
        raise ValueError(f"geçersiz URL (http/https gerekli): {url!r}")
    return toplu_isle(icerik=u, tur="url", baslik=baslik, **kw)


def klasor_isle(kaynak_yol, *, petek=None, grind: bool = False, cikti=None, gelen_dir=None,
                ayarlar: Ayarlar | None = None, job_id: str | None = None, yinelemeli: bool = False) -> dict:
    """Yerel klasördeki belgeleri (tür sezgisi: uzantı) gelen/ (inbox) kutusuna kopyalar; rapor üretir."""
    t0 = time.monotonic()
    ay = ayarlar or ayarlari_yukle()
    kok = Path(kaynak_yol)
    if not kok.is_dir():
        raise FileNotFoundError(f"klasör yok: {kaynak_yol}")
    gd = Path(gelen_dir) if gelen_dir else Path(ay.gelen_dir)
    gd.mkdir(parents=True, exist_ok=True)
    kok_jid = job_id or f"klasor-{slug_uret(kok.name, 30)}-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    if cikti:
        is_dir = Path(cikti)
        jid = job_id or is_dir.name
    else:
        jid, n = kok_jid, 1
        while (Path(ay.kaynak_dir) / "isler" / jid).exists():
            n += 1
            jid = f"{kok_jid}-{n}"
        is_dir = Path(ay.kaynak_dir) / "isler" / jid
    if is_dir.exists() and (is_dir / ".kilit").exists():
        raise RuntimeError(f"iş kilitli/sürüyor: {is_dir}")
    is_dir.mkdir(parents=True, exist_ok=True)
    (is_dir / ".kilit").write_text(json.dumps({"pid": os.getpid(), "zaman": simdi_iso()}), encoding="utf-8")
    try:
        adaylar = sorted(kok.rglob("*") if yinelemeli else kok.iterdir())
        kayitlar: list[Kayit] = []
        atlanan: list[dict] = []
        kullanilan: set[str] = set()
        for pf in adaylar:
            if not pf.is_file() or pf.name.startswith((".", "_")):
                continue
            uz = pf.suffix.lower()
            if uz not in KLASOR_UZANTILARI:
                atlanan.append({"dosya": str(pf.relative_to(kok)), "neden": "desteklenmeyen uzantı"})
                continue
            try:
                sha = sha256_dosya(pf)
                boyut = pf.stat().st_size
            except OSError as e:
                atlanan.append({"dosya": str(pf.relative_to(kok)), "neden": f"okunamadı: {e}"})
                continue
            stem, ad, durum, n = pf.stem, pf.name, "dogrulandi", 1
            hedef = gd / ad
            while hedef.exists():
                try:
                    if sha256_dosya(hedef) == sha:
                        durum = "mevcut"
                        break
                except OSError:
                    pass
                n += 1
                hedef = gd / f"{stem}-{n}{pf.suffix}"
            if durum == "dogrulandi":
                gec = gd / (hedef.name + ".part")
                try:
                    shutil.copyfile(pf, gec)
                    os.replace(gec, hedef)
                except OSError as e:
                    try:
                        gec.unlink()
                    except OSError:
                        pass
                    atlanan.append({"dosya": str(pf.relative_to(kok)), "neden": f"kopyalanamadı: {e}"})
                    continue
            kid = kayit_id(stem, None)
            if kid in kullanilan:
                i = 2
                while True:
                    son = f"-{i}"
                    aday_id = kid[:64 - len(son)].rstrip("-") + son
                    if aday_id not in kullanilan:
                        kid = aday_id
                        break
                    i += 1
            kullanilan.add(kid)
            k = Kayit(id=kid, baslik=stem[:500], tur="other", kaynaklar=["klasor"],
                      notlar=f"yerel klasör: {pf.name}", kosul="belirsiz", hukuki_durum="bilinmiyor",
                      durum=durum, job_id=jid)
            k.dosya = {"ad": hedef.name, "dosya_adi": hedef.name, "bicim": uz.lstrip("."), "boyut": boyut, "sayfa": None,
                       "sha256": sha, "yol": f"gelen/{hedef.name}", "kaynak_url": None, "indirilme_zamani": simdi_iso()}
            kayitlar.append(k)
        st = {"surum": "1.0", "job_id": jid, "olusturuldu": simdi_iso(), "guncellendi": simdi_iso(), "durum": "bitti",
              "asamalar": {"arama": "atlandi", "tekillestirme": "tamam", "zenginlestirme": "atlandi", "politika": "tamam",
                           "indirme": f"bitti ({len(kayitlar)} dosya)", "rapor": "tamam"},
              "parametreler": {"sorgu": f"klasor: {kok.name}", "kaynaklar": ["klasor"], "klasor": str(kok),
                               "gelen_dir": str(gd), "atlanan": len(atlanan), "petek": str(petek) if petek else None,
                               "cikti": str(is_dir)},
              "kaynak_durumlari": [{"anahtar": "klasor", "ad": "Yerel klasör", "tamam": True,
                                    "getirilen": len(kayitlar), "ham": len(kayitlar) + len(atlanan), "toplam": None,
                                    "sure_ms": int((time.monotonic() - t0) * 1000), "hata": None, "ipucu": None,
                                    "kota": None}],
              "klasor": {"kok": str(kok), "gelen_dir": str(gd), "atlanan": atlanan},
              "ayarlar": {"gelen_dir": str(ay.gelen_dir), "kaynak_dir": str(ay.kaynak_dir)}}
        uyarilar = [f"{len(atlanan)} dosya atlandı (desteklenmeyen uzantı/okunamadı)" ] if atlanan else []
        durum = akis._raporlari_yaz(is_dir, st, kayitlar, [], uyarilar)
        json_yaz(is_dir / "klasor_rapor.json", {"job_id": jid, "kok": str(kok), "gelen_dir": str(gd),
                                                 "kopyalanan": len(kayitlar), "atlanan": atlanan})
        st["ciktilar"].update({"klasor_rapor": str(is_dir / "klasor_rapor.json"), "gelen": str(gd)})
        if grind and petek:
            st["grind"] = _grind_calistir(str(petek), ay.gelen_dir)
        json_yaz(is_dir / "is.json", st)
        return {"tamam": True, "job_id": jid, "is_dir": str(is_dir), "kok": str(kok), "gelen_dir": str(gd),
                "kopyalanan": len(kayitlar), "atlanan": atlanan, "kayitlar": kayitlar, "durum": durum,
                "sayaclar": st.get("sayaclar"), "ciktilar": st.get("ciktilar"), "uyarilar": uyarilar,
                "grind": st.get("grind")}
    finally:
        try:
            (is_dir / ".kilit").unlink()
        except OSError:
            pass

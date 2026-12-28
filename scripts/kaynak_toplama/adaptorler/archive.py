# -*- coding: utf-8 -*-
"""Internet Archive adaptörü (P0): açık item'larda PDF/TXT/EPUB; ödünç item'lar otomatik inmez."""
from __future__ import annotations

import re
import urllib.parse

from .temel import Adaptor, AdaptorSonucu, yil_filtrele
from .ortak import lisans_birlestir
from ..kayit import Kayit, Sorgu, html_temizle, yil_bul

_FIELDS = ("identifier", "title", "creator", "date", "year", "language", "mediatype", "licenseurl",
           "collection", "format", "downloads", "description")
_ACIK_KOLEKSIYON = {"gutenberg", "opensource", "publicdomain", "project_gutenberg"}


class ArchiveAdaptor(Adaptor):
    ad = "archive"
    ad_tr = "Internet Archive"
    oncelik = "P0"
    kaynak_url = "https://archive.org"
    aciklama = "Açık item'lar (kitap/dergi/rapor); ödünç item'lar otomatik inmez"

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        n = max(1, min(int(kalan), 100))
        params = [("q", f"({ifade}) AND mediatype:texts")]
        for f in _FIELDS:
            params.append(("fl[]", f))
        params += [("sort[]", "downloads desc"), ("rows", str(n)), ("page", "1"), ("output", "json")]
        url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params)
        data = istemci.json(url, cache_ttl=6 * 3600, kaynak="archive", timeout=min(sorgu.timeout_s, 30), deneme=2)
        resp = data.get("response") or {}
        kayitlar = []
        for d in resp.get("docs") or []:
            if not isinstance(d, dict):
                continue
            k = self._kayit(d)
            if k:
                kayitlar.append(k)
        kayitlar = yil_filtrele(kayitlar, sorgu)
        if sorgu.oa_only:
            kayitlar = [k for k in kayitlar if k.acik_erisim is True]
        if sorgu.turler:
            izinli = {str(t).strip().lower() for t in sorgu.turler}
            if not (izinli & {"book", "text", "report", "other"}):
                kayitlar = []
        return kayitlar, resp.get("numFound")

    def _kayit(self, d: dict) -> Kayit | None:
        kimlik = d.get("identifier")
        if not kimlik:
            return None
        baslik = d.get("title")
        if isinstance(baslik, list):
            baslik = baslik[0] if baslik else None
        if not baslik:
            baslik = kimlik
        creator = d.get("creator") or []
        yazarlar = creator if isinstance(creator, list) else [creator]
        koleksiyonlar = [str(c).strip().lower() for c in (d.get("collection") or []) if c]
        if isinstance(d.get("collection"), str):
            koleksiyonlar = [d.get("collection").strip().lower()]
        licenseurl = d.get("licenseurl")
        lisans, analizler = lisans_birlestir([licenseurl], "archive") if licenseurl else ({}, [])
        acik_koleksiyon = bool(set(koleksiyonlar) & _ACIK_KOLEKSIYON)
        acik = True if (analizler or acik_koleksiyon) else None
        ipucu = None
        if not acik:
            ipucu = "odunc"  # lisansı yazılı olmayan IA metinleri çoğunlukla ödünç/telifli
        dil = d.get("language")
        k = Kayit(
            baslik=baslik,
            yazarlar=yazarlar,
            yil=yil_bul(d.get("year")) or yil_bul(str(d.get("date") or "")[:4]),
            tur="book",
            dil=", ".join(dil) if isinstance(dil, list) else dil,
            ozet=html_temizle(d.get("description")),
            dis_kimlikler={"ia": [str(kimlik)]},
            url=f"https://archive.org/details/{urllib.parse.quote(str(kimlik))}",
            url_inis=f"https://archive.org/details/{urllib.parse.quote(str(kimlik))}",
            acik_erisim=acik,
            lisans=lisans,
            erisim_ipucu=ipucu if not analizler and not acik_koleksiyon else ("kamu_mali" if acik_koleksiyon and not analizler else None),
            kaynaklar=["archive"],
        )
        k.kanit_ekle("lisans", licenseurl, "archive", k.url)
        return k

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam)


def metadata_zenginlestir(kayit: Kayit, istemci, ayarlar=None) -> Kayit:
    """Açık IA item'ı için dosya adaylarını /metadata/<id> üzerinden ekler (idempotent).

    Ödünç/DRM'li veya lisansı belirsiz item'lara dosya eklemez.
    """
    ia = (kayit.dis_kimlikler or {}).get("ia") or []
    if not ia and kayit.url and "archive.org/details/" in kayit.url:
        ia = [kayit.url.rsplit("/details/", 1)[-1].split("?")[0]]
    if not ia:
        return kayit
    acik_item = bool(kayit.kosul in ("acik", "kisisel") or kayit.acik_erisim is True or
                     kayit.erisim_ipucu in ("kamu_mali", "hukumet"))
    if not acik_item:
        return kayit
    if any((f.get("bicim") in ("pdf", "txt", "epub")) for f in (kayit.dosyalar or [])):
        return kayit
    kimlik = urllib.parse.quote(str(ia[0]), safe="")
    try:
        data = istemci.json(f"https://archive.org/metadata/{kimlik}", cache_ttl=3 * 24 * 3600,
                            kaynak="archive", timeout=20, deneme=2)
    except Exception:
        return kayit
    if not isinstance(data, dict) or data.get("is_dark"):
        return kayit
    dosyalar = [f for f in (data.get("files") or []) if isinstance(f, dict) and f.get("name") and not f.get("private")]
    if not dosyalar:
        return kayit

    def _url(ad: str) -> str:
        parca = "/".join(urllib.parse.quote(p, safe="") for p in str(ad).split("/"))
        return f"https://archive.org/download/{kimlik}/{parca}"

    def _boyut(f):
        try:
            return int(str(f.get("size")))
        except (TypeError, ValueError):
            return None

    pdfs = [f for f in dosyalar if str(f.get("name")).lower().endswith(".pdf")]
    pdfs.sort(key=lambda f: 0 if "text pdf" in str(f.get("format") or "").lower() else 1)
    if pdfs:
        kayit.dosya_ekle(_url(pdfs[0]["name"]), "pdf", True, "archive", _boyut(pdfs[0]))
    txt = next((f for f in dosyalar if str(f.get("name")).lower().endswith("_djvu.txt")), None)
    if txt is None:
        txt = next((f for f in dosyalar if str(f.get("name")).lower().endswith(".txt")), None)
    if txt is not None:
        kayit.dosya_ekle(_url(txt["name"]), "txt", True, "archive", _boyut(txt))
    epub = next((f for f in dosyalar if str(f.get("name")).lower().endswith(".epub")), None)
    if epub is not None:
        kayit.dosya_ekle(_url(epub["name"]), "epub", True, "archive", _boyut(epub))
    return kayit

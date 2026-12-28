# -*- coding: utf-8 -*-
"""Google Books adaptörü (P1): kitap künyesi/önizleme; yalnız ALL_PAGES + indirilebilir PDF/EPUB iner."""
from __future__ import annotations

import urllib.parse

from .temel import Adaptor, AdaptorSonucu
from ..kayit import Kayit, Sorgu, html_temizle, normalize_isbn, yil_bul


class GoogleBooksAdaptor(Adaptor):
    ad = "googlebooks"
    ad_tr = "Google Books"
    oncelik = "P1"
    kaynak_url = "https://books.google.com"
    aciklama = "Kitap künyesi/önizleme; kamu malı ALL_PAGES kitaplarda PDF/EPUB"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d == 429:
            return "Google Books anahtarsız ortak kota çabuk dolar; GOOGLE_BOOKS_API_KEY ekle."
        return super().ipucu(hata)

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        if sorgu.turler and "book" not in {str(t).strip().lower() for t in sorgu.turler}:
            return [], 0
        n = max(1, min(int(kalan), 40))
        params = {"q": ifade, "maxResults": str(n), "printType": "books"}
        key = istemci.ayarlar.googlebooks_key
        if key:
            params["key"] = key
        url = "https://www.googleapis.com/books/v1/volumes?" + urllib.parse.urlencode(params)
        data = istemci.json(url, cache_ttl=6 * 3600, kaynak="googlebooks", timeout=min(sorgu.timeout_s, 20),
                            deneme=2 if key else 1)
        kayitlar = []
        for it in data.get("items") or []:
            if not isinstance(it, dict):
                continue
            k = self._kayit(it)
            if not k:
                continue
            if sorgu.yil_min is not None and (k.yil is None or k.yil < sorgu.yil_min):
                continue
            if sorgu.yil_max is not None and (k.yil is None or k.yil > sorgu.yil_max):
                continue
            if sorgu.oa_only and k.acik_erisim is not True:
                continue
            kayitlar.append(k)
        return kayitlar, data.get("totalItems")

    def _kayit(self, it: dict) -> Kayit | None:
        v = it.get("volumeInfo") or {}
        ac = it.get("accessInfo") or {}
        baslik = v.get("title")
        if not baslik:
            return None
        view = str(ac.get("viewability") or "").upper()
        files_added = False
        isbnler = []
        for x in v.get("industryIdentifiers") or []:
            if isinstance(x, dict):
                n = normalize_isbn(x.get("identifier"))
                if n and n not in isbnler:
                    isbnler.append(n)
        k = Kayit(
            baslik=(baslik + (": " + v.get("subtitle") if v.get("subtitle") else ""))[:500],
            yazarlar=list(v.get("authors") or []),
            yil=yil_bul(v.get("publishedDate")),
            tur="book",
            dergi_yayinci=v.get("publisher"),
            dil=v.get("language"),
            ozet=html_temizle(v.get("description")),
            anahtar_kelimeler=list(v.get("categories") or []),
            dis_kimlikler={"googlebooks": it.get("id"), "isbn": isbnler},
            url=v.get("infoLink") or v.get("canonicalVolumeLink") or v.get("previewLink"),
            url_inis=v.get("previewLink") or v.get("infoLink"),
            acik_erisim=None,
            kaynaklar=["googlebooks"],
            notlar=f"viewability={view}" if view else "",
        )
        if view == "ALL_PAGES":
            for bicim, anahtar in (("pdf", "pdf"), ("epub", "epub")):
                d = ac.get(anahtar) or {}
                if isinstance(d, dict) and d.get("isAvailable") and d.get("downloadLink"):
                    k.dosya_ekle(d.get("downloadLink"), bicim, True, "googlebooks")
                    files_added = True
            if files_added:
                k.acik_erisim = True
        elif view in ("PARTIAL", "SAMPLE", "NO_PAGES"):
            k.erisim_ipucu = "onizleme"
        k.kanit_ekle("isbn", isbnler[:2], "googlebooks", k.url)
        return k

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam)

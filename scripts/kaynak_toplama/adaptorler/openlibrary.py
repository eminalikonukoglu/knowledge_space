# -*- coding: utf-8 -*-
"""Open Library adaptörü (P0): kitap künyesi, ISBN, IA kimlikleri, e-kitap erişim durumu."""
from __future__ import annotations

import urllib.parse

from .temel import Adaptor, AdaptorSonucu
from ..kayit import Kayit, Sorgu, normalize_isbn, html_temizle, yil_bul

_FIELDS = "key,title,author_name,first_publish_year,isbn,ia,ebook_access,edition_key,cover_i,subject,publisher,language"


class OpenLibraryAdaptor(Adaptor):
    ad = "openlibrary"
    ad_tr = "Open Library"
    oncelik = "P0"
    kaynak_url = "https://openlibrary.org"
    aciklama = "Kitap künyeleri; açık/ödünç erişim durumu (IA'ya devir)"

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        if sorgu.turler and "book" not in {str(t).strip().lower() for t in sorgu.turler}:
            return [], 0
        n = max(1, min(int(kalan), 100))
        params = {"q": ifade, "limit": str(n), "fields": _FIELDS}
        url = "https://openlibrary.org/search.json?" + urllib.parse.urlencode(params)
        data = istemci.json(url, cache_ttl=6 * 3600, kaynak="openlibrary", timeout=sorgu.timeout_s, deneme=2)
        kayitlar = []
        for d in data.get("docs") or []:
            if not isinstance(d, dict):
                continue
            k = self._kayit(d)
            if k:
                kayitlar.append(k)
        out = []
        for k in kayitlar:
            if sorgu.yil_min is not None and (k.yil is None or k.yil < sorgu.yil_min):
                continue
            if sorgu.yil_max is not None and (k.yil is None or k.yil > sorgu.yil_max):
                continue
            if sorgu.oa_only and k.acik_erisim is not True:
                continue
            out.append(k)
        return out, data.get("numFound")

    def _kayit(self, d: dict) -> Kayit | None:
        baslik = d.get("title")
        if not baslik:
            return None
        key = str(d.get("key") or "")
        isbnler = []
        for x in d.get("isbn") or []:
            n = normalize_isbn(x)
            if n and n not in isbnler:
                isbnler.append(n)
            if len(isbnler) >= 5:
                break
        ia = [x for x in (d.get("ia") or []) if isinstance(x, str)][:10]
        ebook_access = d.get("ebook_access") or None
        acik = True if ebook_access == "public" else None
        ipucu = None
        if ebook_access == "borrowable":
            ipucu = "odunc"
        elif ebook_access == "printdisabled":
            ipucu = "odunc"
        diller = d.get("language") or []
        yayincilar = d.get("publisher") or []
        k = Kayit(
            baslik=baslik,
            yazarlar=list(d.get("author_name") or []),
            yil=yil_bul(d.get("first_publish_year")),
            tur="book",
            dergi_yayinci=(yayincilar[0] if isinstance(yayincilar, list) and yayincilar else None),
            dil=", ".join(diller[:4]) if isinstance(diller, list) and diller else None,
            ozet=None,
            anahtar_kelimeler=list(d.get("subject") or [])[:30],
            dis_kimlikler={"isbn": isbnler, "ia": ia},
            url=("https://openlibrary.org" + key) if key else None,
            url_inis=("https://openlibrary.org" + key) if key else None,
            acik_erisim=acik,
            erisim_ipucu=ipucu,
            kaynaklar=["openlibrary"],
            notlar=f"ebook_access={ebook_access}" if ebook_access else "",
        )
        k.kanit_ekle("isbn", isbnler[:2], "openlibrary", k.url)
        return k

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam)

# -*- coding: utf-8 -*-
"""DOAJ adaptörü (P0): hakemli açık erişim dergi makaleleri."""
from __future__ import annotations

import urllib.parse

from .temel import Adaptor, AdaptorSonucu, yil_filtrele
from .ortak import lisans_birlestir, url_pdf_mi
from ..kayit import Kayit, Sorgu, html_temizle, normalize_doi, yil_bul


class DoajAdaptor(Adaptor):
    ad = "doaj"
    ad_tr = "DOAJ"
    oncelik = "P0"
    kaynak_url = "https://doaj.org"
    aciklama = "Hakemli açık erişim dergi makaleleri"

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        if sorgu.turler and "article" not in {str(t).strip().lower() for t in sorgu.turler}:
            return [], 0
        n = max(1, min(int(kalan), 100))
        url = ("https://doaj.org/api/search/articles/" + urllib.parse.quote(ifade, safe="")
               + "?" + urllib.parse.urlencode({"pageSize": str(n)}))
        data = istemci.json(url, cache_ttl=6 * 3600, kaynak="doaj", timeout=sorgu.timeout_s, deneme=2)
        kayitlar = [self._kayit(r) for r in (data.get("results") or []) if isinstance(r, dict)]
        kayitlar = [k for k in kayitlar if k]
        kayitlar = yil_filtrele(kayitlar, sorgu)
        return kayitlar, data.get("total")

    def _kayit(self, r: dict) -> Kayit | None:
        b = r.get("bibjson") or {}
        baslik = b.get("title")
        if not baslik:
            return None
        yazarlar = []
        for a in b.get("author") or []:
            if isinstance(a, dict) and a.get("name"):
                yazarlar.append(a.get("name"))
        ids = b.get("identifier") or []
        doi = None
        if isinstance(ids, list):
            for i in ids:
                if isinstance(i, dict) and str(i.get("type") or "").lower() == "doi":
                    doi = normalize_doi(i.get("id"))
                    break
        links = [l for l in (b.get("link") or []) if isinstance(l, dict) and l.get("url")]
        full = [l for l in links if str(l.get("type") or "").lower() == "fulltext"] or links
        pdf = next((l for l in full if "pdf" in str(l.get("content_type") or "").lower() or url_pdf_mi(l.get("url"))), None)
        lisans_parca = []
        for l in b.get("license") or []:
            if isinstance(l, dict):
                lisans_parca.append(l.get("title") or l.get("type") or l.get("url") or "")
            elif isinstance(l, str):
                lisans_parca.append(l)
        lisans, analizler = lisans_birlestir(lisans_parca, "doaj")
        j = b.get("journal") or {}
        diller = j.get("language")
        dil = ", ".join(diller[:3]) if isinstance(diller, list) else (diller or None)
        url_full = full[0].get("url") if full else None
        k = Kayit(
            baslik=baslik,
            yazarlar=yazarlar,
            yil=yil_bul(b.get("year")),
            tur="article",
            dergi_yayinci=j.get("title"),
            dil=dil,
            ozet=html_temizle(b.get("abstract")),
            anahtar_kelimeler=b.get("keywords") if isinstance(b.get("keywords"), list) else [],
            doi=doi,
            dis_kimlikler={},
            url=f"https://doi.org/{doi}" if doi else url_full or (f"https://doaj.org/article/{r.get('id')}" if r.get("id") else None),
            url_inis=url_full,
            acik_erisim=True,
            lisans=lisans,
            kaynaklar=["doaj"],
        )
        if pdf is not None:
            k.dosya_ekle(pdf.get("url"), "pdf", True, "doaj")
        k.kanit_ekle("doi", doi, "doaj")
        k.kanit_ekle("lisans", lisans.get("ifade"), "doaj")
        return k

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        if sorgu.oa_only:
            kayitlar = [k for k in kayitlar if k.acik_erisim is True]
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam)

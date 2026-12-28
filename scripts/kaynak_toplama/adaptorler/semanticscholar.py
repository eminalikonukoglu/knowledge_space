# -*- coding: utf-8 -*-
"""Semantic Scholar Graph API adaptörü (P1): özet, atıf, dış kimlikler, openAccessPdf."""
from __future__ import annotations

import urllib.parse

from .temel import Adaptor, AdaptorSonucu
from .ortak import ilk
from ..kayit import Kayit, Sorgu, tur_normalize, normalize_doi, normalize_arxiv, normalize_pmid, yil_bul

_FIELDS = "title,authors,year,abstract,openAccessPdf,externalIds,url,venue,citationCount,isOpenAccess,publicationTypes"


class SemanticScholarAdaptor(Adaptor):
    ad = "semanticscholar"
    ad_tr = "Semantic Scholar"
    oncelik = "P1"
    kaynak_url = "https://www.semanticscholar.org"
    aciklama = "Özet, atıf grafiği, dış kimlikler, OA PDF bağlantısı"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d == 429:
            return "Semantic Scholar anonim uç nokta sık 429 verir; ücretsiz S2_API_KEY al (x-api-key)."
        return super().ipucu(hata)

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        n = max(1, min(int(kalan), 100))
        url = "https://api.semanticscholar.org/graph/v1/paper/search?" + urllib.parse.urlencode(
            {"query": ifade, "limit": str(n), "fields": _FIELDS})
        basliklar = {"x-api-key": istemci.ayarlar.s2_key} if istemci.ayarlar.s2_key else {}
        data = istemci.json(url, headers=basliklar, cache_ttl=6 * 3600, kaynak="semanticscholar",
                            timeout=min(sorgu.timeout_s, 25), deneme=3 if istemci.ayarlar.s2_key else 1)
        kayitlar = []
        for it in data.get("data") or []:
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
            if sorgu.turler:
                izinli = {str(t).strip().lower() for t in sorgu.turler}
                if k.tur and k.tur not in izinli:
                    continue
            kayitlar.append(k)
        return kayitlar, data.get("total")

    def _kayit(self, it: dict) -> Kayit | None:
        baslik = it.get("title")
        if not baslik:
            return None
        ext = it.get("externalIds") or {}
        doi = normalize_doi(ext.get("DOI"))
        arxiv = normalize_arxiv(ext.get("ArXiv"))
        pmid = normalize_pmid(ext.get("PubMed"))
        pdf = (it.get("openAccessPdf") or {}).get("url") if isinstance(it.get("openAccessPdf"), dict) else None
        oa = it.get("isOpenAccess") if isinstance(it.get("isOpenAccess"), bool) else (True if pdf else None)
        ptypes = it.get("publicationTypes")
        tur = tur_normalize(ilk(ptypes)) if ptypes else None
        k = Kayit(
            baslik=baslik,
            yazarlar=[a.get("name") for a in (it.get("authors") or []) if isinstance(a, dict)],
            yil=yil_bul(it.get("year")),
            tur=tur,
            dergi_yayinci=it.get("venue"),
            ozet=it.get("abstract"),
            atif_sayisi=it.get("citationCount") if isinstance(it.get("citationCount"), int) else None,
            doi=doi,
            dis_kimlikler={k2: v for k2, v in (("semanticscholar", it.get("paperId")), ("arxiv", arxiv),
                                               ("pmid", pmid)) if v},
            url=it.get("url") or (f"https://doi.org/{doi}" if doi else None),
            url_inis=it.get("url"),
            acik_erisim=oa,
            kaynaklar=["semanticscholar"],
        )
        if pdf:
            k.dosya_ekle(pdf, "pdf", True, "semanticscholar")
        k.kanit_ekle("doi", doi, "semanticscholar", k.url)
        k.kanit_ekle("acik_erisim", oa, "semanticscholar", k.url)
        return k

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam)

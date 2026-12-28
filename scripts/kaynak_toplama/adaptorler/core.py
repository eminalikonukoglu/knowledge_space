# -*- coding: utf-8 -*-
"""CORE adaptörü (P1): kurumsal depolar / OA agregatörü (ücretsiz API anahtarı zorunlu)."""
from __future__ import annotations

import urllib.parse

from .temel import Adaptor, AdaptorSonucu
from .ortak import url_pdf_mi
from ..kayit import Kayit, Sorgu, html_temizle, normalize_doi, yil_bul


class CoreAdaptor(Adaptor):
    ad = "core"
    ad_tr = "CORE"
    oncelik = "P1"
    kaynak_url = "https://core.ac.uk"
    aciklama = "Kurumsal depolar ve açık erişim tam metinleri (CORE_API_KEY)"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d in (401, 403, 429):
            return "CORE ücretsiz CORE_API_KEY ister (Authorization: Bearer); anahtarsız 429 döner."
        return super().ipucu(hata)

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        ay = istemci.ayarlar
        if not ay.core_key:
            return AdaptorSonucu(kayitlar=[], hata="CORE_API_KEY yok",
                                 ipucu="CORE için ücretsiz API anahtarı gerekir (https://core.ac.uk/services/api).")
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        if sorgu.oa_only:
            kayitlar = [k for k in kayitlar if k.acik_erisim is True]
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam)

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        n = max(1, min(int(kalan), 100))
        url = "https://api.core.ac.uk/v3/search/works?" + urllib.parse.urlencode({"q": ifade, "limit": str(n)})
        basliklar = {"Authorization": "Bearer " + istemci.ayarlar.core_key}
        data = istemci.json(url, headers=basliklar, cache_ttl=6 * 3600, kaynak="core", timeout=min(sorgu.timeout_s, 30), deneme=2)
        kayitlar = []
        for it in data.get("results") or []:
            if not isinstance(it, dict):
                continue
            k = self._kayit(it)
            if not k:
                continue
            if sorgu.yil_min is not None and (k.yil is None or k.yil < sorgu.yil_min):
                continue
            if sorgu.yil_max is not None and (k.yil is None or k.yil > sorgu.yil_max):
                continue
            kayitlar.append(k)
        return kayitlar, data.get("totalHits")

    def _kayit(self, it: dict) -> Kayit | None:
        baslik = it.get("title")
        if not baslik:
            return None
        yazarlar = []
        for a in it.get("authors") or []:
            if isinstance(a, dict) and a.get("name"):
                yazarlar.append(a["name"])
            elif isinstance(a, str):
                yazarlar.append(a)
        dergiler = it.get("journals") or []
        venue = None
        if isinstance(dergiler, list) and dergiler and isinstance(dergiler[0], dict):
            venue = dergiler[0].get("title")
        venue = venue or it.get("publisher")
        doi = normalize_doi(it.get("doi"))
        dl = it.get("downloadUrl")
        if not dl and isinstance(it.get("links"), list) and it.get("links") and isinstance(it.get("links")[0], dict):
            dl = it.get("links")[0].get("url")
        kaynak_url = it.get("sourceFulltextUrls")
        kaynak_url = kaynak_url if isinstance(kaynak_url, str) and kaynak_url.startswith(("http://", "https://")) else None
        k = Kayit(
            baslik=baslik,
            yazarlar=yazarlar,
            yil=yil_bul(it.get("yearPublished")),
            tur=None,
            dergi_yayinci=venue,
            ozet=html_temizle(it.get("abstract")),
            doi=doi,
            dis_kimlikler={},
            url=kaynak_url or (f"https://doi.org/{doi}" if doi else None),
            url_inis=kaynak_url,
            acik_erisim=True if dl else None,
            kaynaklar=["core"],
        )
        if isinstance(dl, str) and dl.startswith(("http://", "https://")):
            k.dosya_ekle(dl, "pdf" if url_pdf_mi(dl) else "other", True, "core")
        k.kanit_ekle("doi", doi, "core", k.url)
        return k

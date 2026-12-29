# -*- coding: utf-8 -*-
"""Dryad adaptörü (P2): araştırma verisi metadata'sı.

Canlı doğrulanmış uç (29 Ara 2026):
  GET https://datadryad.org/api/v2/search?q=<q>&per_page=10
Yanıt: {"total": N, "_embedded": {"stash:datasets": [ {id, identifier, title, authors[], abstract,
keywords[], publishedDate, license, _links{...}}, ... ]}}
Veri dosyaları arama yanıtında gelmez (versiyon dosya listesi ayrı uç) → v1'de dosya adayı yok.
"""
from __future__ import annotations

import urllib.parse

from .temel import Adaptor, AdaptorSonucu
from .ortak import lisans_birlestir, temiz_metin
from ..kayit import Kayit, Sorgu, html_temizle, normalize_doi, yil_bul


class DryadAdaptor(Adaptor):
    ad = "dryad"
    ad_tr = "Dryad"
    oncelik = "P2"
    kaynak_url = "https://datadryad.org"
    aciklama = "Araştırma verisi metadata'sı (veri seti DOI, yazar, lisans)"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d in (429, 503):
            return "Dryad geçici hata/istek sınırı verdi; biraz bekleyip tekrar dene veya --limit düşür."
        return super().ipucu(hata)

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        if sorgu.yil_min is not None or sorgu.yil_max is not None:
            kayitlar = [k for k in kayitlar if k.yil is not None and
                        (sorgu.yil_min is None or k.yil >= sorgu.yil_min) and
                        (sorgu.yil_max is None or k.yil <= sorgu.yil_max)]
        if sorgu.oa_only:
            kayitlar = [k for k in kayitlar if k.acik_erisim is True]
        if sorgu.turler:
            izinli = {str(t).strip().lower() for t in sorgu.turler}
            kayitlar = [k for k in kayitlar if not k.tur or k.tur in izinli]
        return AdaptorSonucu(kayitlar=kayitlar[: int(sorgu.limit)], toplam=toplam)

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        n = max(1, min(int(kalan), 50))
        url = "https://datadryad.org/api/v2/search?" + urllib.parse.urlencode({"q": ifade, "per_page": str(n)})
        data = istemci.json(url, headers={"Accept": "application/json"}, cache_ttl=6 * 3600, kaynak="dryad",
                            timeout=min(max(10, sorgu.timeout_s), 30), deneme=2)
        if not isinstance(data, dict):
            return [], None
        emb = data.get("_embedded") or {}
        items = emb.get("stash:datasets") if isinstance(emb, dict) else None
        if not isinstance(items, list):
            items = data.get("datasets") or []
        out = [self._kayit(it) for it in items if isinstance(it, dict)]
        toplam = data.get("total") if isinstance(data.get("total"), int) else None
        return [k for k in out if k], toplam

    def _kayit(self, it: dict) -> Kayit | None:
        baslik = temiz_metin(it.get("title"), 500)
        if not baslik:
            return None
        doi = normalize_doi(it.get("identifier") or it.get("doi"))
        yazarlar = []
        for a in it.get("authors") or []:
            if isinstance(a, dict):
                ad = " ".join(x for x in (str(a.get("firstName") or "").strip(), str(a.get("lastName") or "").strip()) if x)
                if not ad:
                    ad = str(a.get("name") or "").strip()
                if ad:
                    yazarlar.append(ad)
            elif isinstance(a, str) and a.strip():
                yazarlar.append(a.strip())
        lic_ham = it.get("license")
        lic_parca = []
        if isinstance(lic_ham, str):
            lic_parca = [lic_ham]
        elif isinstance(lic_ham, dict):
            lic_parca = [lic_ham.get("name") or lic_ham.get("title"), lic_ham.get("url")]
        lisans, _ = lisans_birlestir(lic_parca, "dryad")
        did = it.get("id")
        links = it.get("_links") or {}
        self_href = ((links.get("stash:self") or links.get("self") or {}).get("href")
                     if isinstance(links, dict) else None)
        url = f"https://doi.org/{doi}" if doi else (self_href or (f"https://datadryad.org/stash/dataset/{did}" if did else None))
        kw = it.get("keywords")
        if isinstance(kw, str):
            kw = [kw]
        k = Kayit(
            baslik=baslik,
            yazarlar=yazarlar,
            yil=yil_bul(it.get("publishedDate") or it.get("publicationDate")),
            tur="dataset",
            dergi_yayinci="Dryad",
            dil=it.get("language") if isinstance(it.get("language"), str) else None,
            ozet=html_temizle(it.get("abstract") or it.get("description")),
            anahtar_kelimeler=[str(x) for x in (kw or []) if isinstance(x, str)][:30],
            doi=doi,
            dis_kimlikler={"dryad": str(did)} if did is not None else {},
            url=url,
            url_inis=url,
            acik_erisim=True,
            lisans=lisans,
            kaynaklar=["dryad"],
        )
        k.kanit_ekle("dryad", did, "dryad", url)
        k.kanit_ekle("doi", doi, "dryad", url)
        k.kanit_ekle("lisans", lisans.get("ifade"), "dryad", url)
        return k

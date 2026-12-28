# -*- coding: utf-8 -*-
"""DataCite adaptörü (P0): veri seti/yazılım/rapor DOI metadata'sı (yavaş olabilir)."""
from __future__ import annotations

import urllib.parse

from .temel import Adaptor, AdaptorSonucu, yil_filtrele
from .ortak import lisans_birlestir, url_pdf_mi
from ..kayit import Kayit, Sorgu, tur_normalize, html_temizle, normalize_doi, yil_bul


class DataCiteAdaptor(Adaptor):
    ad = "datacite"
    ad_tr = "DataCite"
    oncelik = "P0"
    kaynak_url = "https://api.datacite.org"
    aciklama = "Araştırma çıktısı DOI metadata'sı (veri seti, yazılım, rapor)"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d is None:
            return "DataCite yavaş yanıt veriyor olabilir; --kaynak listesinden çıkarabilir veya sonra tekrar deneyebilirsin."
        return super().ipucu(hata)

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        n = max(1, min(int(kalan), 100))
        url = "https://api.datacite.org/dois?" + urllib.parse.urlencode({"query": ifade, "page[size]": str(n)})
        data = istemci.json(url, headers={"Accept": "application/json"}, cache_ttl=6 * 3600, kaynak="datacite",
                            timeout=min(sorgu.timeout_s, 15), deneme=1)
        kayitlar = [self._kayit(r) for r in (data.get("data") or []) if isinstance(r, dict)]
        kayitlar = [k for k in kayitlar if k]
        kayitlar = yil_filtrele(kayitlar, sorgu)
        if sorgu.oa_only:
            kayitlar = [k for k in kayitlar if k.acik_erisim is True]
        if sorgu.turler:
            izinli = {str(t).strip().lower() for t in sorgu.turler}
            kayitlar = [k for k in kayitlar if not k.tur or k.tur in izinli]
        return kayitlar, (data.get("meta") or {}).get("total")

    def _kayit(self, rec: dict) -> Kayit | None:
        a = rec.get("attributes") or {}
        basliklar = a.get("titles") or []
        baslik = None
        if isinstance(basliklar, list) and basliklar and isinstance(basliklar[0], dict):
            baslik = basliklar[0].get("title")
        if not baslik:
            baslik = rec.get("id")
        if not baslik:
            return None
        yazarlar = []
        for c in a.get("creators") or []:
            if not isinstance(c, dict):
                continue
            ad = c.get("name") or " ".join(x for x in (c.get("givenName"), c.get("familyName")) if x)
            if ad:
                yazarlar.append(ad)
        aciklama = None
        for d in a.get("descriptions") or []:
            if isinstance(d, dict) and d.get("description"):
                if str(d.get("descriptionType") or "").lower() == "abstract":
                    aciklama = d.get("description")
                    break
                aciklama = aciklama or d.get("description")
        lic = a.get("rightsList") or []
        lisans_parca = []
        if isinstance(lic, list):
            for l in lic[:3]:
                if isinstance(l, dict):
                    lisans_parca += [l.get("rights"), l.get("rightsUri"), l.get("rightsIdentifier")]
        lisans, analizler = lisans_birlestir(lisans_parca, "datacite")
        publisher = a.get("publisher")
        if isinstance(publisher, dict):
            publisher = publisher.get("name")
        konteyner = a.get("container") or {}
        venue = (konteyner.get("title") if isinstance(konteyner, dict) else None) or publisher
        doi = normalize_doi(a.get("doi") or rec.get("id"))
        icerik_url = a.get("contentUrl")
        url = a.get("url") or (f"https://doi.org/{doi}" if doi else None)
        k = Kayit(
            baslik=baslik,
            yazarlar=yazarlar,
            yil=yil_bul(a.get("publicationYear")),
            tur=tur_normalize((a.get("types") or {}).get("resourceTypeGeneral")),
            dergi_yayinci=venue,
            dil=a.get("language"),
            ozet=html_temizle(aciklama),
            anahtar_kelimeler=[s.get("subject") for s in (a.get("subjects") or []) if isinstance(s, dict) and s.get("subject")],
            atif_sayisi=a.get("citationCount") if isinstance(a.get("citationCount"), int) else None,
            doi=doi,
            dis_kimlikler={},
            url=url,
            url_inis=url,
            acik_erisim=True if analizler else None,
            lisans=lisans,
            kaynaklar=["datacite"],
        )
        for cand in (icerik_url,):
            if isinstance(cand, str) and url_pdf_mi(cand):
                k.dosya_ekle(cand, "pdf", True, "datacite")
        k.kanit_ekle("doi", doi, "datacite", url)
        k.kanit_ekle("lisans", lisans.get("ifade"), "datacite")
        return k

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam)

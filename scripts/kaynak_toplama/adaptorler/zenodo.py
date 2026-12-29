# -*- coding: utf-8 -*-
"""Zenodo adaptörü (P0): açık veri/yazılım/rapor/makale; files[].links.self doğrudan iner."""
from __future__ import annotations

import urllib.parse

from .temel import Adaptor, AdaptorSonucu
from .ortak import lisans_birlestir, soyad_ad, uzanti_bicim
from ..kayit import Kayit, Sorgu, tur_normalize, html_temizle, normalize_doi, yil_bul


class ZenodoAdaptor(Adaptor):
    ad = "zenodo"
    ad_tr = "Zenodo"
    oncelik = "P0"
    kaynak_url = "https://zenodo.org"
    aciklama = "Açık veri setleri, yazılım, rapor, makale"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d in (403, 429, 503):
            return "Zenodo zaman zaman 403/timeout verir; birkaç saniye sonra tekrar dene."
        return super().ipucu(hata)

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        n = max(1, min(int(kalan), 50))
        url = "https://zenodo.org/api/records?" + urllib.parse.urlencode({"q": ifade, "size": str(n), "sort": "bestmatch"})
        data = istemci.json(url, headers={"Accept": "application/json"}, cache_ttl=6 * 3600, kaynak="zenodo",
                            timeout=max(20, min(sorgu.timeout_s, 30)), deneme=2)
        hits = data.get("hits") or {}
        kayitlar = [self._kayit(r) for r in (hits.get("hits") or []) if isinstance(r, dict)]
        kayitlar = [k for k in kayitlar if k]
        out = []
        for k in kayitlar:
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
            out.append(k)
        return out, hits.get("total")

    def _kayit(self, r: dict) -> Kayit | None:
        m = r.get("metadata") or {}
        baslik = m.get("title")
        if not baslik:
            return None
        links = r.get("links") or {}
        erisim = str(m.get("access_right") or "").lower()
        acik = True if erisim == "open" else (False if erisim == "closed" else None)
        ipucu = "abonelik" if erisim in ("restricted", "embargoed") else None
        lisans_parca = []
        lic = m.get("license")
        if isinstance(lic, dict):
            lisans_parca = [lic.get("id"), lic.get("title"), lic.get("url")]
        elif isinstance(lic, str):
            lisans_parca = [lic]
        lisans, analizler = lisans_birlestir(lisans_parca, "zenodo")
        rtype = (m.get("resource_type") or {}).get("type") if isinstance(m.get("resource_type"), dict) else None
        rtype = (m.get("resource_type") or {}).get("subtype") if rtype == "publication" and isinstance(m.get("resource_type"), dict) else rtype
        k = Kayit(
            baslik=baslik,
            yazarlar=[soyad_ad(c.get("name") or "") for c in (m.get("creators") or []) if isinstance(c, dict)],
            yil=yil_bul(str(m.get("publication_date") or "")[:4]),
            tur=tur_normalize(rtype),
            dergi_yayinci=(m.get("journal_title") or m.get("publisher") or ((m.get("imprint") or {}).get("publisher"))),
            dil=m.get("language"),
            ozet=html_temizle(m.get("description")),
            anahtar_kelimeler=m.get("keywords") if isinstance(m.get("keywords"), list) else [],
            doi=normalize_doi(r.get("doi") or m.get("doi")),
            dis_kimlikler={},
            url=links.get("self_html") or (f"https://doi.org/{r.get('doi')}" if r.get("doi") else f"https://zenodo.org/records/{r.get('id')}"),
            url_inis=links.get("self_html") or f"https://zenodo.org/records/{r.get('id')}",
            acik_erisim=acik,
            lisans=lisans,
            erisim_ipucu=ipucu,
            kaynaklar=["zenodo"],
        )
        if erisim == "open":
            for f in r.get("files") or []:
                if not isinstance(f, dict):
                    continue
                key = f.get("key") or f.get("filename") or ""
                fu = (f.get("links") or {}).get("self")
                bicim = uzanti_bicim(key)
                if fu and bicim:
                    k.dosya_ekle(fu, bicim, True, "zenodo", boyut=f.get("size") if isinstance(f.get("size"), int) else None)
        k.kanit_ekle("doi", k.doi, "zenodo", k.url)
        k.kanit_ekle("lisans", lisans.get("ifade"), "zenodo", k.url)
        return k

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam)

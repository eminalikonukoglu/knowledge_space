# -*- coding: utf-8 -*-
"""OSF (Open Science Framework) adaptörü (P2): proje/depo metadata'sı.

Canlı doğrulanmış uç (29 Ara 2026):
  GET https://api.osf.io/v2/nodes/?filter[title]=<q>&page[size]=10
Yanıt JSON: data[] → {id, attributes{title, description, category, date_created, public}, links{html, self},
relationships{files{links{related{href}}}}}; meta.total. /v2/search 404 olduğu için başlık süzgeci kullanılır.
Dosya listesi ayrı uçtur (`/v2/nodes/{id}/files/`); v1'de dosya adayı yok.
"""
from __future__ import annotations

import urllib.parse

from .temel import Adaptor, AdaptorSonucu
from .ortak import temiz_metin
from ..kayit import Kayit, Sorgu, html_temizle, yil_bul


class OsfAdaptor(Adaptor):
    ad = "osf"
    ad_tr = "OSF"
    oncelik = "P2"
    kaynak_url = "https://osf.io"
    aciklama = "OSF proje/depo metadata'sı (başlık süzgeci; dosya listesi ayrı uç)"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d in (429, 503):
            return "OSF geçici hata/istek sınırı verdi; biraz bekleyip tekrar dene."
        if d == 400:
            return "OSF 400: filtre sözdizimi — filter[title] ve page[size] parametrelerini denetle."
        return super().ipucu(hata)

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        if sorgu.turler:
            izinli = {str(t).strip().lower() for t in sorgu.turler}
            if not ({"dataset", "other", "text"} & izinli):
                return AdaptorSonucu(kayitlar=[], toplam=0)
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        if sorgu.yil_min is not None or sorgu.yil_max is not None:
            kayitlar = [k for k in kayitlar if k.yil is not None and
                        (sorgu.yil_min is None or k.yil >= sorgu.yil_min) and
                        (sorgu.yil_max is None or k.yil <= sorgu.yil_max)]
        if sorgu.oa_only:
            kayitlar = [k for k in kayitlar if k.acik_erisim is True]
        return AdaptorSonucu(kayitlar=kayitlar[: int(sorgu.limit)], toplam=toplam)

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        n = max(1, min(int(kalan), 50))
        qs = urllib.parse.urlencode({"filter[title]": ifade, "page[size]": str(n)})
        url = "https://api.osf.io/v2/nodes/?" + qs
        data = istemci.json(url, headers={"Accept": "application/json"}, cache_ttl=6 * 3600, kaynak="osf",
                            timeout=min(max(15, sorgu.timeout_s), 30), deneme=2)
        if not isinstance(data, dict):
            return [], None
        meta = data.get("meta") or {}
        toplam = meta.get("total") if isinstance(meta.get("total"), int) else None
        out = [self._kayit(it) for it in (data.get("data") or []) if isinstance(it, dict)]
        return [k for k in out if k], toplam

    def _kayit(self, it: dict) -> Kayit | None:
        a = it.get("attributes") or {}
        baslik = temiz_metin(a.get("title"), 500)
        if not baslik:
            return None
        nid = str(it.get("id") or "").strip()
        links = it.get("links") or {}
        url = (links.get("html") if isinstance(links, dict) else None) or (f"https://osf.io/{nid}/" if nid else None)
        public = a.get("public")
        acik_erisim = True if public is True else (False if public is False else None)
        rel = it.get("relationships") or {}
        files_href = None
        try:
            files_href = rel["files"]["links"]["related"]["href"]
        except Exception:
            files_href = None
        k = Kayit(
            baslik=baslik,
            yazarlar=[],
            yil=yil_bul(a.get("date_created") or a.get("date_modified")),
            tur="other",
            dergi_yayinci="OSF",
            ozet=html_temizle(a.get("description")),
            anahtar_kelimeler=[str(a.get("category"))] if a.get("category") else [],
            dis_kimlikler={"osf": nid} if nid else {},
            url=url,
            url_inis=url,
            acik_erisim=acik_erisim,
            kaynaklar=["osf"],
            notlar=(f"dosyalar: {files_href}" if isinstance(files_href, str) and files_href.startswith("https://") else ""),
        )
        k.kanit_ekle("osf", nid, "osf", url)
        return k

# -*- coding: utf-8 -*-
"""Figshare adaptörü (P2): araştırma verisi / yazılım / makale / poster metadata'sı.

Canlı doğrulanmış uç (29 Ara 2026):
  POST https://api.figshare.com/v2/articles/search  gövde {"search_for": "<q>", "page_size": 10}
Yanıt JSON listedir: id, title, doi, url_public_html, published_date, defined_type_name / type_name...
Tam metin dosyaları arama yanıtında gelmez; `GET /v2/articles/{id}` → files[] (download_url) ile alınır
(katalog notu). v1'de adaptör yalnız metadata + sayfa bağlantısı üretir (dosya adayı yok).
"""
from __future__ import annotations

from .temel import Adaptor, AdaptorSonucu
from .ortak import temiz_metin
from ..kayit import Kayit, Sorgu, html_temizle, normalize_doi, tur_normalize, yil_bul

_TUR = {
    "journal contribution": "article", "conference contribution": "article", "preprint": "preprint",
    "book": "book", "chapter": "book_chapter", "book chapter": "book_chapter", "thesis": "thesis",
    "report": "report", "software": "software", "dataset": "dataset", "text": "text",
    "online resource": "other", "poster": "other", "presentation": "other", "figure": "image",
    "media": "other", "physical object": "other", "other": "other",
}


def _tur(deger) -> str | None:
    s = str(deger or "").strip().lower()
    if not s:
        return None
    if s in _TUR:
        return _TUR[s]
    return tur_normalize(s)


class FigshareAdaptor(Adaptor):
    ad = "figshare"
    ad_tr = "Figshare"
    oncelik = "P2"
    kaynak_url = "https://figshare.com"
    aciklama = "Araştırma verisi / yazılım / makale / poster metadata'sı (POST arama)"

    ARAMA_URL = "https://api.figshare.com/v2/articles/search"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d == 429:
            return "Figshare istek sınırı (429): --limit düşür veya biraz bekleyip tekrar dene."
        if d in (400, 422):
            return "Figshare arama gövdesi reddedildi (400/422): sorguyu sadeleştir."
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
        data = istemci.json(self.ARAMA_URL, method="POST", govde={"search_for": ifade, "page_size": n},
                            headers={"Accept": "application/json", "Content-Type": "application/json"},
                            kaynak="figshare", timeout=min(max(10, sorgu.timeout_s), 30), deneme=2)
        if isinstance(data, dict):  # beklenmeyen zarf → items/liste alanı dene
            data = data.get("items") or data.get("results") or []
        if not isinstance(data, list):
            return [], None
        out = [self._kayit(it) for it in data if isinstance(it, dict)]
        return [k for k in out if k], None

    def _kayit(self, it: dict) -> Kayit | None:
        baslik = temiz_metin(it.get("title"), 500)
        if not baslik:
            return None
        doi = normalize_doi(it.get("doi"))
        fid = it.get("id")
        url = it.get("url_public_html") or it.get("url") or (f"https://doi.org/{doi}" if doi else None) \
            or (f"https://figshare.com/articles/{fid}" if fid is not None else None)
        acik = it.get("is_public")
        acik_erisim = True if acik is None or acik is True else None
        if it.get("is_embargoed") is True:
            acik_erisim = None
        k = Kayit(
            baslik=baslik,
            yazarlar=[],
            yil=yil_bul(it.get("published_date")),
            tur=_tur(it.get("defined_type_name") or it.get("type_name") or it.get("defined_type")),
            dergi_yayinci="Figshare",
            ozet=html_temizle(it.get("description")),
            anahtar_kelimeler=[str(x) for x in (it.get("tags") or []) if isinstance(x, str)],
            doi=doi,
            dis_kimlikler={"figshare": str(fid)} if fid is not None else {},
            url=url,
            url_inis=url,
            acik_erisim=acik_erisim,
            erisim_ipucu="onizleme" if it.get("is_embargoed") is True else None,
            kaynaklar=["figshare"],
            notlar="figshare_id: %s" % fid if fid is not None else "",
        )
        k.kanit_ekle("figshare", fid, "figshare", url)
        k.kanit_ekle("doi", doi, "figshare", url)
        return k

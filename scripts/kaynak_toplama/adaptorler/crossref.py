# -*- coding: utf-8 -*-
"""Crossref adaptörü (P0): DOI ve yayıncı metadata'sının omurgası."""
from __future__ import annotations

import urllib.parse

from .temel import Adaptor, AdaptorSonucu, yil_filtrele
from .ortak import lisans_birlestir, url_pdf_mi
from ..kayit import Kayit, Sorgu, tur_normalize, html_temizle, normalize_doi, yil_bul

_SEC = ("DOI,title,author,issued,type,URL,abstract,link,resource,container-title,publisher,license,"
        "is-referenced-by-count")
_TUR_FILTRE = {"article": "journal-article,proceedings-article", "book": "book", "book_chapter": "book-chapter",
               "preprint": "posted-content", "dataset": "dataset", "report": "report", "thesis": "dissertation",
               "standard": "standard"}


class CrossrefAdaptor(Adaptor):
    ad = "crossref"
    ad_tr = "Crossref"
    oncelik = "P0"
    kaynak_url = "https://api.crossref.org"
    aciklama = "DOI metadata, lisans, yayıncı bağlantıları"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d == 400:
            return "Crossref 400: select/filter alanı geçersiz olabilir."
        if d == 429:
            return "Crossref 429: ILETISIM_EPOSTASI (mailto) ayarla; polite pool'a geç."
        return super().ipucu(hata)

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        n = max(1, min(int(kalan), 100))
        params = {"query": ifade, "rows": str(n), "select": _SEC}
        ep = sorgu.eposta or istemci.ayarlar.eposta_etkin() or (sorgu.eposta or "")
        if ep:
            params["mailto"] = ep
        filtreler = []
        if sorgu.yil_min:
            filtreler.append(f"from-pub-date:{int(sorgu.yil_min)}-01-01")
        if sorgu.yil_max:
            filtreler.append(f"until-pub-date:{int(sorgu.yil_max)}-12-31")
        if sorgu.turler:
            parcalar = []
            for t in sorgu.turler:
                v = _TUR_FILTRE.get(str(t).strip().lower())
                if v:
                    parcalar.append(v)
            if parcalar:
                filtreler.append("type:" + ",".join(parcalar))
        if filtreler:
            params["filter"] = ",".join(filtreler)
        url = "https://api.crossref.org/works?" + urllib.parse.urlencode(params)
        data = istemci.json(url, cache_ttl=6 * 3600, kaynak="crossref", timeout=min(sorgu.timeout_s, 30), deneme=2)
        msg = data.get("message") or {}
        kayitlar = [self._kayit(it) for it in (msg.get("items") or []) if isinstance(it, dict)]
        kayitlar = [k for k in kayitlar if k]
        if sorgu.turler:
            izinli = {str(t).strip().lower() for t in sorgu.turler}
            kayitlar = [k for k in kayitlar if (k.tur or "") in izinli or not k.tur]
        kayitlar = yil_filtrele(kayitlar, sorgu)
        if sorgu.oa_only:
            kayitlar = [k for k in kayitlar if k.acik_erisim is True]
        return kayitlar, msg.get("total-results")

    def _kayit(self, it: dict) -> Kayit | None:
        baslik = it.get("title")
        if isinstance(baslik, list):
            baslik = baslik[0] if baslik else None
        doi = normalize_doi(it.get("DOI"))
        if not baslik and not doi:
            return None
        lisans_urlleri = []
        for l in it.get("license") or []:
            if isinstance(l, dict) and l.get("URL"):
                lisans_urlleri.append(l.get("URL"))
        lisans, analizler = lisans_birlestir(lisans_urlleri, "crossref")
        cc_var = bool(analizler)
        yazarlar = []
        for a in it.get("author") or []:
            if not isinstance(a, dict):
                continue
            ad = a.get("name") or " ".join(x for x in (a.get("given"), a.get("family")) if x) or a.get("literal")
            if ad:
                yazarlar.append(ad)
        tarih = ((it.get("issued") or {}).get("date-parts") or [[None]])[0]
        yil = yil_bul(tarih[0]) if tarih else None
        kap = it.get("container-title")
        kap = kap[0] if isinstance(kap, list) and kap else kap
        k = Kayit(
            baslik=baslik or doi or "",
            yazarlar=yazarlar,
            yil=yil,
            tur=tur_normalize(it.get("type")),
            dergi_yayinci=kap or it.get("publisher"),
            ozet=html_temizle(it.get("abstract")),
            atif_sayisi=it.get("is-referenced-by-count"),
            doi=doi,
            dis_kimlikler={},
            url=it.get("URL") or ((it.get("resource") or {}).get("primary") or {}).get("URL") or
                (f"https://doi.org/{doi}" if doi else None),
            url_inis=it.get("URL"),
            acik_erisim=True if cc_var else None,
            lisans=lisans,
            kaynaklar=["crossref"],
        )
        for l in it.get("link") or []:
            if not isinstance(l, dict) or not l.get("URL"):
                continue
            ctype = str(l.get("content-type") or "")
            if (("pdf" in ctype.lower()) or url_pdf_mi(l.get("URL"))) and cc_var:
                k.dosya_ekle(l.get("URL"), "pdf", True, "crossref_link")
        k.kanit_ekle("doi", doi, "crossref", it.get("URL"))
        k.kanit_ekle("lisans", lisans.get("ifade"), "crossref")
        return k

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam)

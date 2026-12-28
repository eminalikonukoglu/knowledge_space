# -*- coding: utf-8 -*-
"""OpenAlex adaptörü (P0): birincil keşif + barındırılan OA PDF / Grobid TEI XML."""
from __future__ import annotations

import urllib.parse

from .temel import Adaptor, AdaptorSonucu, yil_filtrele
from ..kayit import Kayit, Sorgu, lisans_yap, tur_normalize, normalize_doi

_TUR = {"article": "article", "book": "book", "book-chapter": "book_chapter", "preprint": "preprint",
        "dataset": "dataset", "report": "report", "dissertation": "thesis", "review": "article",
        "proceedings-article": "article", "standard": "standard", "erratum": "other", "other": "other"}


def _inverted_metin(idx) -> str | None:
    if not isinstance(idx, dict):
        return None
    kelimeler = []
    for kelime, konumlar in idx.items():
        for p in konumlar or []:
            if isinstance(p, int) and 0 <= p < 200000:
                kelimeler.append((p, str(kelime)))
    if not kelimeler:
        return None
    kelimeler.sort()
    return " ".join(k for _, k in kelimeler).strip() or None


class OpenAlexAdaptor(Adaptor):
    ad = "openalex"
    ad_tr = "OpenAlex"
    oncelik = "P0"
    kaynak_url = "https://api.openalex.org"
    aciklama = "Açık akademik grafik: metadata + OA PDF/TEI içerik"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d == 429:
            return "OpenAlex anahtarsız ortak günlük kota bitti (429); OPENALEX_API_KEY ayarla (ücretsiz hesap günde 1 USD)."
        if d == 403:
            return "OpenAlex içerik erişimi reddedildi (403): anahtar/kota; content_urls için OpenAlex kredisi."
        return super().ipucu(hata)

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        n = max(1, min(int(kalan), 100))
        params = {"search": ifade, "per_page": str(n)}
        ep = sorgu.eposta or istemci.ayarlar.eposta_etkin()
        if ep:
            params["mailto"] = ep
        filtreler = []
        if sorgu.oa_only:
            filtreler.append("is_oa:true")
        if sorgu.yil_min:
            filtreler.append(f"from_publication_date:{int(sorgu.yil_min)}-01-01")
        if sorgu.yil_max:
            filtreler.append(f"to_publication_date:{int(sorgu.yil_max)}-12-31")
        if sorgu.dil:
            filtreler.append(f"language:{sorgu.dil}")
        if sorgu.turler:
            eslenen = sorted({_TUR.get(t.strip().lower(), tur_normalize(t)) for t in sorgu.turler})
            eslenen = [t for t in eslenen if t and t != "other"]
            if eslenen:
                filtreler.append("type:" + "|".join(eslenen))
        if filtreler:
            params["filter"] = ",".join(filtreler)
        url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
        ay = istemci.ayarlar
        basliklar = {"Authorization": "Bearer " + ay.openalex_key} if ay.openalex_key else {}
        data = istemci.json(url, headers=basliklar, cache_ttl=6 * 3600, kaynak="openalex", kota_usd=0.001,
                            deneme=3 if ay.openalex_key else 1, timeout=sorgu.timeout_s)
        kayitlar = [self._kayit(w) for w in (data.get("results") or []) if isinstance(w, dict)]
        kayitlar = yil_filtrele([k for k in kayitlar if k], sorgu)
        if sorgu.oa_only:
            kayitlar = [k for k in kayitlar if k.acik_erisim is True]
        if sorgu.turler:
            izinli = {str(t).strip().lower() for t in sorgu.turler}
            kayitlar = [k for k in kayitlar if not k.tur or k.tur in izinli]
        return kayitlar, (data.get("meta") or {}).get("count")

    def _kayit(self, w: dict) -> Kayit | None:
        baslik = w.get("title") or w.get("display_name")
        if not baslik:
            return None
        kimlik = str(w.get("id") or "").rsplit("/", 1)[-1] or None
        doi = normalize_doi(w.get("doi"))
        primer = w.get("primary_location") or {}
        best = w.get("best_oa_location") or {}
        kaynak_p = primer.get("source") or {}
        kaynak_b = best.get("source") or {}
        venue = kaynak_p.get("display_name") or kaynak_b.get("display_name")
        lisans_ifade = best.get("license") or primer.get("license")
        oa = w.get("open_access") or {}
        is_oa = oa.get("is_oa")
        acik = is_oa if isinstance(is_oa, bool) else None
        k = Kayit(
            baslik=baslik,
            yazarlar=[((a.get("author") or {}).get("display_name") or a.get("raw_author_name") or "")
                      for a in (w.get("authorships") or []) if isinstance(a, dict)],
            yil=w.get("publication_year"),
            tur=_TUR.get(str(w.get("type") or "").lower(), tur_normalize(w.get("type"))),
            dergi_yayinci=venue,
            dil=w.get("language"),
            ozet=(_inverted_metin(w.get("abstract_inverted_index")) or "")[:4000] or None,
            anahtar_kelimeler=[(x.get("display_name") or x.get("keyword")) for x in (w.get("keywords") or [])
                               if isinstance(x, dict)],
            atif_sayisi=w.get("cited_by_count"),
            doi=doi,
            dis_kimlikler={"openalex": kimlik},
            url=primer.get("landing_page_url") or (f"https://doi.org/{doi}" if doi else
                                                    (w.get("id") if str(w.get("id", "")).startswith("http") else None)),
            url_inis=oa.get("oa_url") or primer.get("landing_page_url"),
            acik_erisim=acik,
            acik_erisim_durumu=oa.get("oa_status"),
            lisans=lisans_yap(ifade=lisans_ifade, kaynak="openalex") if lisans_ifade else {},
            kaynaklar=["openalex"],
        )
        if isinstance(best, dict) and best.get("pdf_url"):
            k.dosya_ekle(best.get("pdf_url"), "pdf", True, "openalex_external")
        cu = w.get("content_urls") or {}
        if isinstance(cu, dict):
            if cu.get("pdf"):
                k.dosya_ekle(cu.get("pdf"), "pdf", True, "openalex_content", auth="openalex")
            if cu.get("grobid_xml"):
                k.dosya_ekle(cu.get("grobid_xml"), "xml-tei", True, "openalex_content", auth="openalex")
        wurl = f"https://api.openalex.org/works/{kimlik}" if kimlik else None
        k.kanit_ekle("doi", doi, "openalex", wurl)
        k.kanit_ekle("acik_erisim", k.acik_erisim, "openalex", wurl)
        k.kanit_ekle("lisans", lisans_ifade, "openalex", wurl)
        return k

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam)

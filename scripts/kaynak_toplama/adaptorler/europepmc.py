# -*- coding: utf-8 -*-
"""Europe PMC adaptörü (P0): biyomedikal metadata + açık JATS fullTextXML."""
from __future__ import annotations

import urllib.parse

from .temel import Adaptor, AdaptorSonucu, yil_filtrele
from ..kayit import Kayit, Sorgu, lisans_yap, tur_normalize, html_temizle, normalize_doi, yil_bul, normalize_pmcid, normalize_pmid


class EuropePmcAdaptor(Adaptor):
    ad = "europepmc"
    ad_tr = "Europe PMC"
    oncelik = "P0"
    kaynak_url = "https://europepmc.org"
    aciklama = "Biyomedikal/yaşam bilimi metadata + JATS tam metin XML"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d in (429, 503):
            return "Europe PMC geçici hata/timeout verdi; birkaç saniye sonra tekrar dene."
        return super().ipucu(hata)

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        n = max(1, min(int(kalan), 100))
        params = {"query": ifade, "format": "json", "pageSize": str(n), "resultType": "core"}
        url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(params)
        data = istemci.json(url, cache_ttl=6 * 3600, kaynak="europepmc", timeout=sorgu.timeout_s, deneme=2)
        kayitlar = []
        for it in ((data.get("resultList") or {}).get("result") or []):
            if isinstance(it, dict):
                k = self._kayit(it)
                if k:
                    kayitlar.append(k)
        kayitlar = yil_filtrele(kayitlar, sorgu)
        if sorgu.oa_only:
            kayitlar = [k for k in kayitlar if k.acik_erisim is True]
        if sorgu.turler:
            izinli = {str(t).strip().lower() for t in sorgu.turler}
            kayitlar = [k for k in kayitlar if (k.tur or "article") in izinli or (k.tur == "article" and "article" in izinli)]
        return kayitlar, data.get("hitCount")

    def _kayit(self, it: dict) -> Kayit | None:
        baslik = it.get("title")
        if not baslik:
            return None
        pmcid = normalize_pmcid(it.get("pmcid"))
        pmid = normalize_pmid(it.get("pmid"))
        doi = normalize_doi(it.get("doi"))
        al = (it.get("authorList") or {}).get("author") or []
        yazarlar = []
        for a in al:
            if isinstance(a, dict):
                ad = a.get("fullName") or a.get("collectiveName") or " ".join(
                    x for x in (a.get("firstName"), a.get("lastName")) if x)
                if ad:
                    yazarlar.append(ad)
        if not yazarlar and it.get("authorString"):
            yazarlar = [s.strip() for s in str(it.get("authorString")).split(",") if s.strip()]
        oa_ham = str(it.get("isOpenAccess") or "").upper()
        acik = True if oa_ham == "Y" else (False if oa_ham == "N" else None)
        lisans_ifade = it.get("license")
        lisans = lisans_yap(ifade=lisans_ifade, kaynak="europepmc") if lisans_ifade else {}
        tur_list = (it.get("pubTypeList") or {}).get("pubType") or []
        tur = tur_normalize(tur_list[0]) if isinstance(tur_list, list) and tur_list else "article"
        venue = it.get("journalTitle") or (it.get("bookOrReportDetails") or {}).get("publisher") or it.get("hostName")
        url = f"https://europepmc.org/article/{it.get('source') or 'MED'}/{it.get('id') or ''}"
        k = Kayit(
            baslik=baslik,
            yazarlar=yazarlar,
            yil=yil_bul(it.get("pubYear")) or (yil_bul(str(it.get("firstPublicationDate") or "")[:4])),
            tur=tur,
            dergi_yayinci=venue,
            dil=it.get("language"),
            ozet=html_temizle(it.get("abstractText")),
            anahtar_kelimeler=(it.get("keywordList") or {}).get("keyword") or [],
            atif_sayisi=it.get("citedByCount") if isinstance(it.get("citedByCount"), int) else None,
            doi=doi,
            dis_kimlikler={k2: v for k2, v in (("pmcid", pmcid), ("pmid", pmid)) if v},
            url=f"https://doi.org/{doi}" if doi else url,
            url_inis=url,
            acik_erisim=acik,
            lisans=lisans,
            kaynaklar=["europepmc"],
        )
        # tam metin adayları: yalnız açık/ücretsiz işaretliyse
        ft = (it.get("fullTextUrlList") or {}).get("fullTextUrl") or []
        if isinstance(ft, dict):
            ft = [ft]
        if acik is True and pmcid and str(it.get("inEPMC") or "Y").upper() == "Y":
            k.dosya_ekle(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML",
                         "xml-jats", True, "europepmc")
        for f in ft:
            if not isinstance(f, dict):
                continue
            if f.get("documentStyle") == "pdf" and str(f.get("availabilityCode") or "").upper() in ("OA", "F") and f.get("url"):
                k.dosya_ekle(f.get("url"), "pdf", True, "europepmc")
            elif f.get("documentStyle") == "html" and f.get("url") and acik is True:
                if not k.url_inis or "europepmc.org/article" in (k.url_inis or ""):
                    k.url_inis = f.get("url")
        k.kanit_ekle("doi", doi, "europepmc")
        k.kanit_ekle("pmcid", pmcid, "europepmc")
        k.kanit_ekle("lisans", lisans_ifade, "europepmc")
        return k

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam)


def xml_adayi_ekle(kayit) -> bool:
    """PMC kimliği olan ve lisansı tanınan kayda Europe PMC fullTextXML adayı ekler."""
    from .. import politika
    pmcid = (kayit.dis_kimlikler or {}).get("pmcid")
    if not pmcid:
        return False
    if any(f.get("bicim") == "xml-jats" for f in (kayit.dosyalar or [])):
        return False
    metin = " ; ".join(str((kayit.lisans or {}).get(a) or "") for a in ("ifade", "spdx", "url"))
    analizler = politika.lisans_analizleri(metin)
    if not analizler or any(a.get("nd") for a in analizler):
        return False
    kayit.dosya_ekle(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML",
                     "xml-jats", True, "europepmc")
    return True

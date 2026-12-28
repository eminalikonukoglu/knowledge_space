# -*- coding: utf-8 -*-
"""PubMed / NCBI E-utilities adaptörü (P1): biyomedikal metadata; PMC kimliği varsa Europe PMC'e devir."""
from __future__ import annotations

import urllib.parse

from .temel import Adaptor, AdaptorSonucu, yil_filtrele
from ..kayit import Kayit, Sorgu, normalize_doi, normalize_pmid, normalize_pmcid, yil_bul

_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


class PubMedAdaptor(Adaptor):
    ad = "pubmed"
    ad_tr = "PubMed"
    oncelik = "P1"
    kaynak_url = "https://pubmed.ncbi.nlm.nih.gov"
    aciklama = "Biyomedikal metadata (PMID, MeSH, özet); PMC → Europe PMC XML"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d == 429:
            return "NCBI 429: NCBI_API_KEY ayarla (3 → 10 istek/sn) veya çağrıları seyrelt."
        return super().ipucu(hata)

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        n = max(1, min(int(kalan), 100))
        ay = istemci.ayarlar
        ortak = {"tool": "kovan"}
        ep = sorgu.eposta or ay.eposta_etkin()
        if ep:
            ortak["email"] = ep
        if ay.ncbi_key:
            ortak["api_key"] = ay.ncbi_key
        p1 = {"db": "pubmed", "term": ifade, "retmode": "json", "retmax": str(n), "sort": "relevance", **ortak}
        url1 = f"{_BASE}/esearch.fcgi?" + urllib.parse.urlencode(p1)
        d = istemci.json(url1, cache_ttl=6 * 3600, kaynak="pubmed", timeout=min(sorgu.timeout_s, 25), deneme=2)
        es = d.get("esearchresult") or {}
        idler = [str(x) for x in (es.get("idlist") or []) if str(x).isdigit()]
        ham_sayi = str(es.get("count") or "")
        toplam = int(ham_sayi) if ham_sayi.isdigit() else None
        if not idler:
            return [], toplam
        p2 = {"db": "pubmed", "id": ",".join(idler), "retmode": "json", **ortak}
        url2 = f"{_BASE}/esummary.fcgi?" + urllib.parse.urlencode(p2)
        d2 = istemci.json(url2, cache_ttl=6 * 3600, kaynak="pubmed", timeout=min(sorgu.timeout_s, 25), deneme=2)
        res = d2.get("result") or {}
        kayitlar = []
        for uid in res.get("uids") or idler:
            it = res.get(uid)
            if isinstance(it, dict):
                k = self._kayit(it, uid)
                if k:
                    kayitlar.append(k)
        kayitlar = yil_filtrele(kayitlar, sorgu)
        if sorgu.oa_only:
            kayitlar = [k for k in kayitlar if k.acik_erisim is True]
        return kayitlar, toplam

    def _kayit(self, it: dict, uid: str) -> Kayit | None:
        baslik = (it.get("title") or "").rstrip(".")
        if not baslik:
            return None
        yazarlar = []
        for a in it.get("authors") or []:
            if isinstance(a, dict) and a.get("name"):
                yazarlar.append(a["name"])
        ids = it.get("articleids") or []
        doi, pmcid = None, None
        if isinstance(ids, list):
            for i in ids:
                if not isinstance(i, dict):
                    continue
                if i.get("idtype") == "doi":
                    doi = normalize_doi(i.get("value"))
                elif i.get("idtype") == "pmc":
                    pmcid = normalize_pmcid(i.get("value"))
        yil = yil_bul(it.get("pubdate")) or yil_bul(it.get("epubdate"))
        k = Kayit(
            baslik=baslik,
            yazarlar=yazarlar,
            yil=yil,
            tur="article",
            dergi_yayinci=it.get("fulljournalname") or it.get("source"),
            ozet=None,
            doi=doi,
            dis_kimlikler={k2: v for k2, v in (("pmid", normalize_pmid(uid)), ("pmcid", pmcid)) if v},
            url=f"https://pubmed.ncbi.nlm.nih.gov/{uid}/",
            url_inis=f"https://pubmed.ncbi.nlm.nih.gov/{uid}/",
            acik_erisim=None,
            erisim_ipucu=None,
            kaynaklar=["pubmed"],
            notlar="pubtype: " + ", ".join(it.get("pubtype") or []) if it.get("pubtype") else "",
        )
        if pmcid:
            k.url_inis = f"https://europepmc.org/article/PMC/{pmcid.replace('PMC', '')}"
            k.notlar = ((k.notlar + " · ") if k.notlar else "") + "PMC tam metni: europepmc zenginleştirmesi"
        k.kanit_ekle("pmid", uid, "pubmed", k.url)
        k.kanit_ekle("doi", doi, "pubmed", k.url)
        return k

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        if len(sorgu.ifade_listesi()) > 1:
            try:
                istemci._uyku(0.4)
            except Exception:
                pass
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam)

# -*- coding: utf-8 -*-
"""arXiv adaptörü (P0): ön baskılar; Atom/XML API + açık PDF."""
from __future__ import annotations

import urllib.parse
import xml.etree.ElementTree as ET

from .temel import Adaptor, AdaptorSonucu
from .ortak import ilk
from ..kayit import Kayit, Sorgu, lisans_yap, normalize_arxiv, yil_bul, normalize_doi

_ATOM = "{http://www.w3.org/2005/Atom}"


def _yerel(tag) -> str:
    return str(tag).rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _bul(el, ad: str):
    for c in el.iter():
        if _yerel(c.tag) == ad:
            return c
    return None


def _metin(el) -> str:
    return " ".join("".join(el.itertext()).split()) if el is not None else ""


def _cocuk_metin(el, ad: str) -> str | None:
    for c in list(el):
        if _yerel(c.tag) == ad:
            t = _metin(c)
            return t or None
    return None


class ArxivAdaptor(Adaptor):
    ad = "arxiv"
    ad_tr = "arXiv"
    oncelik = "P0"
    kaynak_url = "https://arxiv.org"
    aciklama = "Ön baskılar (fizik, matematik, bilgisayar, istatistik)"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d in (429, 503):
            return "arXiv geçici olarak yanıt vermedi (429/503); çağrılar arası birkaç saniye bekleyip tekrar dene."
        return super().ipucu(hata)

    def entrylerden_kayitlar(self, kok) -> list[Kayit]:
        """Atom XML kökünden arXiv entry'lerini Kayit listesine çevirir (arama ve id_list ortak)."""
        kayitlar: list[Kayit] = []
        for entry in kok.iter():
            if _yerel(entry.tag) != "entry":
                continue
            abs_url = _cocuk_metin(entry, "id") or ""
            if "/abs/" not in abs_url:
                continue
            ham_id = abs_url.rsplit("/abs/", 1)[-1].strip().rstrip("/")
            arxiv_id = normalize_arxiv(ham_id)
            if not arxiv_id:
                continue
            baslik = _cocuk_metin(entry, "title") or ham_id
            yazarlar = []
            for a in list(entry):
                if _yerel(a.tag) == "author":
                    ad = _cocuk_metin(a, "name")
                    if ad:
                        yazarlar.append(ad)
            yayin = _cocuk_metin(entry, "published")
            yil = yil_bul(yayin[:4]) if yayin else None
            ozet = _cocuk_metin(entry, "summary")
            pdf_url, alt_url = None, abs_url
            kategoriler = []
            for c in entry.iter():
                ad = _yerel(c.tag)
                if ad == "link":
                    if c.get("title") == "pdf" or c.get("type") == "application/pdf":
                        pdf_url = pdf_url or c.get("href")
                    elif c.get("rel") == "alternate" and c.get("href"):
                        alt_url = c.get("href")
                elif ad == "category" and c.get("term"):
                    kategoriler.append(c.get("term"))
            doi = normalize_doi(_bul(entry, "doi").text if _bul(entry, "doi") is not None else None)
            journal_ref = _bul(entry, "journal_ref")
            lisans_url = _bul(entry, "license")
            lisans_url = _metin(lisans_url) if lisans_url is not None else ""
            lisans = lisans_yap(url=lisans_url or None, kaynak="arxiv")
            k = Kayit(
                baslik=baslik,
                yazarlar=yazarlar,
                yil=yil,
                tur="preprint",
                dergi_yayinci=_metin(journal_ref) if journal_ref is not None else "arXiv",
                ozet=ozet,
                anahtar_kelimeler=kategoriler,
                doi=doi,
                dis_kimlikler={"arxiv": arxiv_id},
                url=alt_url,
                url_inis=alt_url,
                acik_erisim=True,
                acik_erisim_durumu="green",
                lisans=lisans,
                kaynaklar=["arxiv"],
                erisim_ipucu="arxiv",
            )
            if pdf_url:
                k.dosya_ekle(pdf_url, "pdf", True, "arxiv")
            k.kanit_ekle("arxiv", arxiv_id, "arxiv", alt_url)
            k.kanit_ekle("lisans", lisans_url or "arXiv non-exclusive license", "arxiv", alt_url)
            kayitlar.append(k)
        return kayitlar

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        if sorgu.turler and "preprint" not in {str(t).strip().lower() for t in sorgu.turler}:
            return [], 0
        n = max(1, min(int(kalan), 200))
        params = {"search_query": f'all:"{ifade}"', "start": "0", "max_results": str(n)}
        url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(params)
        xml = istemci.metin(url, cache_ttl=6 * 3600, timeout=min(max(sorgu.timeout_s, 20), 40), deneme=2)
        kok = ET.fromstring(xml.encode("utf-8"))
        toplam_el = None
        for c in kok.iter():
            if _yerel(c.tag) == "totalResults":
                toplam_el = c
                break
        ham_toplam = _metin(toplam_el) if toplam_el is not None else ""
        toplam = int(ham_toplam) if ham_toplam.isdigit() else None
        kayitlar = self.entrylerden_kayitlar(kok)
        # yerel yıl filtresi
        out = []
        for k in kayitlar:
            if sorgu.yil_min is not None and (k.yil is None or k.yil < sorgu.yil_min):
                continue
            if sorgu.yil_max is not None and (k.yil is None or k.yil > sorgu.yil_max):
                continue
            out.append(k)
        return out, toplam

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        if len(sorgu.ifade_listesi()) > 1:
            # arXiv nazik kullanım: ardışık istekler arasında kısa bekleme
            try:
                istemci._uyku(3.0)
            except Exception:
                pass
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam)

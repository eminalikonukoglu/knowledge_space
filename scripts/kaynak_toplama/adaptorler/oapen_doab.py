# -*- coding: utf-8 -*-
"""OAPEN / DOAB adaptörü (P2): açık erişimli akademik kitaplar — OAI-PMH (oai_dc).

Canlı doğrulanmış uçlar (29 Ara 2026):
  GET https://library.oapen.org/oai/request?verb=Identify → 200
  GET https://library.oapen.org/oai/request?verb=ListRecords&metadataPrefix=oai_dc → 200 (oai_dc kayıtları)
  GET https://directory.doabooks.org/oai/request?verb=Identify → 200
  GET https://directory.doabooks.org/oai/request?verb=ListRecords&metadataPrefix=oai_dc → 200 (tam sayfa kayıt)
  Not: DOAB'da `set=doabooks` HTTP 200 ama OAI gövdesi "No matches for the query" veriyor → set varsayılanı YOK.
DSpace REST uçları 404/403; OAI-PMH'da anahtar kelime araması yoktur. Adaptör ListRecords sayfalarını
çeker (from/until/isteğe bağlı set; en çok N sayfa) ve sorgu kelimelerini başlık+özet+konu üzerinde
YERELDE süzer. Ek parametreler (Sorgu.ek): oapen_kaynak = "ikisi" (varsayılan) | "oapen" | "doab",
oapen_maks_sayfa (varsayılan 1), oapen_from, oapen_until, oapen_set / doab_set.
"""
from __future__ import annotations

import re
import urllib.parse
import xml.etree.ElementTree as ET

from .temel import Adaptor, AdaptorSonucu
from .ortak import lisans_birlestir, temiz_metin
from ..kayit import Kayit, Sorgu, html_temizle, normalize_doi, tr_kucult, tur_normalize, yil_bul

_OAI = "{http://www.openarchives.org/OAI/2.0/}"
_DC = "{http://purl.org/dc/elements/1.1/}"
_KAYNAKLAR = {
    "oapen": {"ad": "OAPEN", "url": "https://library.oapen.org/oai/request", "set": None, "taban": "https://library.oapen.org"},
    "doab": {"ad": "DOAB", "url": "https://directory.doabooks.org/oai/request", "set": None,
             "taban": "https://directory.doabooks.org"},
}
_DURAK = {"the", "and", "for", "with", "from", "that", "this", "into", "using", "based", "via",
          "bir", "ile", "icin", "için", "veya", "olan", "daha"}


def _kelimeler(metin: str) -> set[str]:
    return {k for k in re.findall(r"[a-z0-9]{3,}", tr_kucult(metin)) if k not in _DURAK}


def _dc_degerler(dc: ET.Element, ad: str) -> list[str]:
    out = []
    for el in dc.findall(_DC + ad):
        t = " ".join(str(el.text or "").split())
        if t:
            out.append(t)
    return out


class OapenDoabAdaptor(Adaptor):
    ad = "oapen_doab"
    ad_tr = "OAPEN / DOAB"
    oncelik = "P2"
    kaynak_url = "https://library.oapen.org"
    aciklama = "Açık erişimli akademik kitaplar (OAI-PMH ListRecords + yerel başlık/özet süzgeci)"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d in (403, 404):
            return "OAPEN/DOAB OAI-PMH ucu yanıt vermedi; DSpace REST değil OAI-PMH kullanılır (verb=ListRecords)."
        if d in (429, 503):
            return "OAPEN/DOAB geçici hata verdi; biraz bekleyip tekrar dene."
        return super().ipucu(hata)

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        if sorgu.turler:
            izinli = {str(t).strip().lower() for t in sorgu.turler}
            if not ({"book", "book_chapter", "text", "other"} & izinli):
                return AdaptorSonucu(kayitlar=[], toplam=0)
        ek = sorgu.ek or {}
        secim = str(ek.get("oapen_kaynak") or "ikisi").strip().lower()
        if secim in ("oapen", "doab"):
            kaynaklar = [secim]
        else:
            kaynaklar = ["oapen", "doab"]
        try:
            maks_sayfa = max(1, min(int(ek.get("oapen_maks_sayfa") or 1), 20))
        except (TypeError, ValueError):
            maks_sayfa = 1
        istek_kelime: set[str] = set()
        for ifade in sorgu.ifade_listesi():
            istek_kelime |= _kelimeler(ifade)
        kayitlar: list[Kayit] = []
        gorulen: set[str] = set()
        toplam: int | None = None
        hata: str | None = None
        for kaynak_adi in kaynaklar:
            if len(kayitlar) >= int(sorgu.limit):
                break
            kk, kt, kh = self._kaynaktan(kaynak_adi, sorgu, istemci, maks_sayfa, istek_kelime, gorulen,
                                         int(sorgu.limit) - len(kayitlar))
            kayitlar.extend(kk)
            if kt is not None:
                toplam = (toplam or 0) + kt
            if kh:
                hata = kh
        if sorgu.turler:
            izinli = {str(t).strip().lower() for t in sorgu.turler}
            kayitlar = [k for k in kayitlar if not k.tur or k.tur in izinli]
        if sorgu.oa_only:
            kayitlar = [k for k in kayitlar if k.acik_erisim is True]
        kayitlar = kayitlar[: int(sorgu.limit)]
        if not kayitlar and hata and toplam is None:
            return AdaptorSonucu(kayitlar=[], toplam=None, hata=hata)
        ipucu = None
        if not kayitlar and not hata:
            ipucu = ("OAI-PMH anahtar kelime araması yoktur: ilk sayfa(lar) yerelde süzüldü; "
                     "oapen_maks_sayfa artırın veya from/until/set verin.")
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam, hata=hata if kayitlar else None, ipucu=ipucu)

    def _kaynaktan(self, kaynak_adi: str, sorgu: Sorgu, istemci, maks_sayfa: int, istek_kelime: set[str],
                   gorulen: set[str], kalan_limit: int):
        cfg = _KAYNAKLAR[kaynak_adi]
        ek = sorgu.ek or {}
        kayitlar: list[Kayit] = []
        toplam: int | None = None
        hata: str | None = None
        token: str | None = None
        for _sayfa in range(maks_sayfa):
            if len(kayitlar) >= kalan_limit:
                break
            qs = [("verb", "ListRecords")]
            if token:
                qs.append(("resumptionToken", token))
            else:
                qs.append(("metadataPrefix", "oai_dc"))
                set_ = ek.get("oapen_set") if kaynak_adi == "oapen" else (ek.get("doab_set") or ek.get("oapen_set"))
                set_ = set_ or cfg["set"]
                if set_:
                    qs.append(("set", str(set_)))
                if ek.get("oapen_from"):
                    qs.append(("from", str(ek["oapen_from"])))
                if ek.get("oapen_until"):
                    qs.append(("until", str(ek["oapen_until"])))
            url = cfg["url"] + "?" + urllib.parse.urlencode(qs)
            metin = istemci.metin(url, headers={"Accept": "application/xml, text/xml"}, cache_ttl=24 * 3600,
                                  kaynak="oapen_doab", timeout=min(max(15, sorgu.timeout_s), 40), deneme=2)
            try:
                kok = ET.fromstring(metin)
            except ET.ParseError as e:
                hata = f"{cfg['ad']}: OAI-PMH XML çözümlenemedi ({e})"
                break
            hata_el = kok.find(_OAI + "error")
            if hata_el is not None:
                hata = f"{cfg['ad']}: OAI-PMH hatası: {' '.join(str(hata_el.text or '').split())[:150]}"
                break
            for rec in kok.findall(f"{_OAI}ListRecords/{_OAI}record"):
                if len(kayitlar) >= kalan_limit:
                    break
                k = self._kayit(rec, kaynak_adi, istek_kelime, gorulen)
                if k:
                    kayitlar.append(k)
            rt = kok.find(f"{_OAI}ListRecords/{_OAI}resumptionToken")
            if rt is not None and isinstance(rt.get("completeListSize"), str) and rt.get("completeListSize").isdigit():
                toplam = (toplam or 0) + int(rt.get("completeListSize"))
            token = (rt.text or "").strip() if rt is not None and rt.text else None
            if not token:
                break
        return kayitlar, toplam, hata

    def _kayit(self, rec: ET.Element, kaynak_adi: str, istek_kelime: set[str], gorulen: set[str]) -> Kayit | None:
        cfg = _KAYNAKLAR[kaynak_adi]
        header = rec.find(_OAI + "header")
        if header is not None and str(header.get("status") or "").lower() == "deleted":
            return None
        oai_id = (header.findtext(_OAI + "identifier") or "").strip() if header is not None else ""
        meta = rec.find(_OAI + "metadata")
        if meta is None:
            return None
        dc = meta.find("{http://www.openarchives.org/OAI/2.0/oai_dc/}dc")
        if dc is None:
            dc = meta.find(".//" + _DC + "title/..")
        if dc is None:
            return None
        basliklar = _dc_degerler(dc, "title")
        baslik = temiz_metin(basliklar[0], 500) if basliklar else None
        if not baslik:
            return None
        aciklamalar = _dc_degerler(dc, "description")
        konular = _dc_degerler(dc, "subject")
        if istek_kelime:
            metin_kelime = _kelimeler(baslik + " " + " ".join(aciklamalar) + " " + " ".join(konular))
            if not (istek_kelime & metin_kelime):
                return None
        anahtar = f"{kaynak_adi}:{oai_id or baslik.lower()}"
        if anahtar in gorulen:
            return None
        gorulen.add(anahtar)
        yazarlar = _dc_degerler(dc, "creator") + _dc_degerler(dc, "contributor")
        tarihler = _dc_degerler(dc, "date")
        yil = None
        for t in tarihler:
            yil = yil_bul(t)
            if yil:
                break
        rights = _dc_degerler(dc, "rights")
        lisans, _ = lisans_birlestir(rights, "oapen_doab")
        tanimlayicilar = _dc_degerler(dc, "identifier")
        url = None
        for u in tanimlayicilar:
            if u.startswith("https://") and cfg["taban"].split("//", 1)[1] in u:
                url = u
                break
        if not url:
            url = next((u for u in tanimlayicilar if u.startswith("https://")), None) or \
                next((u for u in tanimlayicilar if u.startswith("http://")), None)
        doi = None
        for u in tanimlayicilar:
            doi = normalize_doi(u)
            if doi:
                break
        if not url:
            url = f"https://doi.org/{doi}" if doi else None
        turler = _dc_degerler(dc, "type")
        tur = "book"
        for t in turler:
            nt = tur_normalize(t)
            if nt in ("book", "book_chapter", "text", "report", "thesis"):
                tur = nt
                break
        en_uzun = max(aciklamalar, key=len) if aciklamalar else None
        k = Kayit(
            baslik=baslik,
            yazarlar=yazarlar[:50],
            yil=yil,
            tur=tur,
            dergi_yayinci=(_dc_degerler(dc, "publisher") or [cfg["ad"]])[0],
            dil=(_dc_degerler(dc, "language") or [None])[0],
            ozet=html_temizle(en_uzun),
            anahtar_kelimeler=konular,
            doi=doi,
            dis_kimlikler={kaynak_adi: oai_id} if oai_id else {},
            url=url,
            url_inis=url,
            acik_erisim=True,
            lisans=lisans,
            kaynaklar=["oapen_doab"],
        )
        for u in tanimlayicilar:
            if not u.startswith("https://"):
                continue
            yol = urllib.parse.urlsplit(u).path.lower()
            if yol.endswith(".pdf"):
                k.dosya_ekle(u, "pdf", True, "oapen_doab")
            elif yol.endswith(".epub"):
                k.dosya_ekle(u, "epub", True, "oapen_doab")
        k.kanit_ekle(kaynak_adi, oai_id, "oapen_doab", url)
        k.kanit_ekle("lisans", lisans.get("ifade"), "oapen_doab", url)
        return k

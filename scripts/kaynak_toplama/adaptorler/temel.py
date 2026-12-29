# -*- coding: utf-8 -*-
"""Adaptör tabanı ve ortak yardımcılar."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..kayit import Kayit, Sorgu, tur_normalize, yil_bul, html_temizle, normalize_doi
from ..http import HttpHatasi


@dataclass
class AdaptorSonucu:
    kayitlar: list[Kayit] = field(default_factory=list)
    toplam: int | None = None
    hata: str | None = None
    ipucu: str | None = None
    kota: dict | None = None
    sure_ms: int = 0


class Adaptor:
    ad: str = ""
    ad_tr: str = ""
    oncelik: str = "P0"
    kaynak_url: str = ""
    aciklama: str = ""
    ozel: bool = False  # True: yalnız açıkça --kaynak ile seçilirse çalışır (ör. biorxiv tarih modu)

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:  # pragma: no cover - soyut
        raise NotImplementedError

    def ipucu(self, hata: Exception) -> str | None:
        durum = getattr(hata, "durum", None)
        if durum == 429:
            return "HTTP 429 (istek sınırı/kota): anahtar veya iletişim e-postası ayarla; bir süre sonra tekrar dene."
        if durum in (401, 403):
            return "HTTP 401/403: anahtar gerekli ya da erişim reddedildi; zorlama yok."
        return None

    # ---- ortak: birden çok ifadeyi sırayla arar, kayıtları tekilleştirir
    def _ara_ifadeler(self, sorgu: Sorgu, istemci, tek_fn) -> tuple[list[Kayit], int | None]:
        kayitlar: list[Kayit] = []
        gorulen: set[str] = set()
        toplam: int | None = None
        for ifade in sorgu.ifade_listesi():
            kalan = max(0, int(sorgu.limit) - len(kayitlar))
            if kalan <= 0:
                break
            kayitlar_i, toplam_i = tek_fn(ifade, kalan, sorgu, istemci)
            if isinstance(toplam_i, int):
                toplam = max(toplam or 0, toplam_i)
            for k in kayitlar_i or []:
                anahtar = self._anahtar(k)
                if anahtar in gorulen:
                    continue
                gorulen.add(anahtar)
                k.sorgu = ifade
                kayitlar.append(k)
        return kayitlar[: int(sorgu.limit)], toplam

    @staticmethod
    def _anahtar(k: Kayit) -> str:
        if k.doi:
            return "doi:" + k.doi
        d = k.dis_kimlikler or {}
        for alan in ("openalex", "arxiv", "pmcid", "pmid", "semanticscholar",
                     "gutenberg", "googlebooks", "openlibrary", "ia", "hathitrust", "oclc", "lccn", "htid",
                     "isbn", "wikisource", "figshare", "dryad", "osf"):
            v = d.get(alan)
            if isinstance(v, (list, tuple)):
                v = next((x for x in v if x not in (None, "")), None)
            if v not in (None, "", []):
                return f"{alan}:{v}"
        return "baslik:" + " ".join(k.baslik.lower().split())


def yil_filtrele(kayitlar: list[Kayit], sorgu: Sorgu) -> list[Kayit]:
    """Yerel yıl filtresi (API filtresi olmayan adaptörler için)."""
    out = []
    for k in kayitlar:
        if sorgu.yil_min is not None and (k.yil is None or k.yil < sorgu.yil_min):
            continue
        if sorgu.yil_max is not None and (k.yil is None or k.yil > sorgu.yil_max):
            continue
        out.append(k)
    return out


__all__ = ["Adaptor", "AdaptorSonucu", "yil_filtrele", "HttpHatasi", "Kayit", "Sorgu",
           "tur_normalize", "yil_bul", "html_temizle", "normalize_doi"]

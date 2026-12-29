# -*- coding: utf-8 -*-
"""Adaptör kayıt defteri ve paralel arama orkestrasyonu.

Yalnız YASAL kaynaklar. Gölge/korsan kaynak adaptörü yoktur; kara_liste ile engellenir.
D27/D29 (29 Ara 2026): lisans bilgi amaçlıdır; varsayılan kaynak listesi = TÜM adaptörler
(VARSAYILAN_KAYNAKLAR = list(ADAPTORLER), 21 adaptör). P0/P1/P2 yalnız öncelik sırasıdır.
"hepsi"/"all" da tüm adaptörleri döndürür; özel adaptörler (biorxiv, hathitrust) parametre
verilmeden ağa çıkmadan hata + ipucu döndürür.
"""
from __future__ import annotations

import time
import traceback
from concurrent.futures import ThreadPoolExecutor

from .temel import Adaptor, AdaptorSonucu
from .ortak import kisalt_hata
from .openalex import OpenAlexAdaptor
from .crossref import CrossrefAdaptor
from .arxiv import ArxivAdaptor
from .europepmc import EuropePmcAdaptor
from .doaj import DoajAdaptor
from .openlibrary import OpenLibraryAdaptor
from .archive import ArchiveAdaptor
from .zenodo import ZenodoAdaptor
from .datacite import DataCiteAdaptor
from .pubmed import PubMedAdaptor
from .core import CoreAdaptor
from .semanticscholar import SemanticScholarAdaptor
from .biorxiv import BiorxivAdaptor
from .googlebooks import GoogleBooksAdaptor
from .gutendex import GutendexAdaptor
from .hathitrust import HathiTrustAdaptor
from .oapen_doab import OapenDoabAdaptor
from .wikisource import WikisourceAdaptor
from .figshare import FigshareAdaptor
from .dryad import DryadAdaptor
from .osf import OsfAdaptor

# Öncelik grupları (yalnız sıralama/etiket bilgisi; varsayılan = tümü).
P0_KAYNAKLAR = ["openalex", "crossref", "arxiv", "europepmc", "doaj", "openlibrary", "archive", "zenodo", "datacite"]
P1_KAYNAKLAR = ["pubmed", "core", "semanticscholar", "biorxiv", "googlebooks", "gutendex", "hathitrust"]
P2_KAYNAKLAR = ["oapen_doab", "wikisource", "figshare", "dryad", "osf"]

_ADAPTOR_LISTESI = [
    OpenAlexAdaptor(), CrossrefAdaptor(), ArxivAdaptor(), EuropePmcAdaptor(), DoajAdaptor(),
    OpenLibraryAdaptor(), ArchiveAdaptor(), ZenodoAdaptor(), DataCiteAdaptor(),
    PubMedAdaptor(), CoreAdaptor(), SemanticScholarAdaptor(), BiorxivAdaptor(),
    GoogleBooksAdaptor(), GutendexAdaptor(), HathiTrustAdaptor(),
    OapenDoabAdaptor(), WikisourceAdaptor(), FigshareAdaptor(), DryadAdaptor(), OsfAdaptor(),
]
ADAPTORLER: dict[str, Adaptor] = {a.ad: a for a in _ADAPTOR_LISTESI}
# D29: varsayılan = tüm adaptörler (21). P0/P1/P2 yalnız öncelik bilgisidir.
VARSAYILAN_KAYNAKLAR = list(ADAPTORLER)

ALIASES = {
    "s2": "semanticscholar", "semantic": "semanticscholar", "semanticscholar": "semanticscholar",
    "epmc": "europepmc", "pmc": "europepmc", "europepmc": "europepmc",
    "ia": "archive", "internetarchive": "archive", "archive": "archive",
    "ol": "openlibrary", "openlibrary": "openlibrary",
    "gb": "googlebooks", "google": "googlebooks", "googlebooks": "googlebooks",
    "gutenberg": "gutendex", "gutendex": "gutendex",
    "arxiv": "arxiv", "crossref": "crossref", "openalex": "openalex", "doaj": "doaj",
    "zenodo": "zenodo", "datacite": "datacite", "pubmed": "pubmed", "core": "core",
    "biorxiv": "biorxiv", "medrxiv": "biorxiv", "hathitrust": "hathitrust", "hathi": "hathitrust",
    "ws": "wikisource", "wikisource": "wikisource",
    "figshare": "figshare", "dryad": "dryad", "osf": "osf",
    "oapen": "oapen_doab", "doab": "oapen_doab", "oapen_doab": "oapen_doab", "oapen/doab": "oapen_doab",
}
_ALL_WORDS = {"hepsi", "all", "tumu", "tümü"}


def adaptor_sec(kaynaklar=None, hepsi: bool = False) -> list[Adaptor]:
    """Kaynak adı listesi → adaptör nesneleri (sıra korunur, tekrar yok).

    kaynaklar None → tüm adaptörler (VARSAYILAN_KAYNAKLAR = ADAPTORLER). "hepsi"/"all" → tüm adaptörler
    (özel adaptörler dahil; parametresiz özel adaptör ağa çıkmadan hata + ipucu döndürür).
    """
    if kaynaklar is None:
        adlar = list(VARSAYILAN_KAYNAKLAR)
    else:
        if isinstance(kaynaklar, str):
            kaynaklar = [x.strip() for x in kaynaklar.split(",") if x.strip()]
        adlar = []
        for ham in kaynaklar:
            t = str(ham).strip().lower()
            if not t:
                continue
            if t in _ALL_WORDS or hepsi:
                for ad in ADAPTORLER:
                    if ad not in adlar:
                        adlar.append(ad)
                continue
            ad = ALIASES.get(t, t)
            if ad not in ADAPTORLER:
                raise ValueError(f"Bilinmeyen kaynak: {ham}. Geçerli: {', '.join(ADAPTORLER)}")
            if ad not in adlar:
                adlar.append(ad)
    if not adlar:
        adlar = list(VARSAYILAN_KAYNAKLAR)
    out = []
    for ad in adlar:
        a = ADAPTORLER.get(ad)
        if a is not None and a not in out:
            out.append(a)
    return out


def adaptor_listesi() -> list[dict]:
    out = []
    for ad, a in ADAPTORLER.items():
        out.append({"anahtar": ad, "ad": a.ad_tr, "oncelik": a.oncelik, "ozel": a.ozel,
                    "kaynak_url": a.kaynak_url, "aciklama": a.aciklama,
                    "varsayilan": ad in VARSAYILAN_KAYNAKLAR})
    return out


def hepsini_ara(sorgu, adaptorler: list[Adaptor], istemci, isci: int | None = None) -> list[dict]:
    """Adaptörleri paralel çalıştırır; her biri için sonuç/istisna kaydı döndürür.

    Dönüş: [{anahtar, ad, tamam, kayitlar, toplam, hata, ipucu, sure_ms}]
    """
    isci = max(1, int(isci or getattr(istemci.ayarlar, "isci", 4) or 4))
    isci = min(isci, max(1, len(adaptorler)))

    def _bir(adaptor: Adaptor) -> dict:
        t0 = time.monotonic()
        try:
            sonuc = adaptor.arama(sorgu, istemci)
            if not isinstance(sonuc, AdaptorSonucu):
                sonuc = AdaptorSonucu(kayitlar=[], hata="adaptör sonuç döndürmedi")
            hata = sonuc.hata
            tamam = hata is None
            return {"anahtar": adaptor.ad, "ad": adaptor.ad_tr, "tamam": tamam,
                    "kayitlar": list(sonuc.kayitlar or []), "toplam": sonuc.toplam, "hata": hata,
                    "ipucu": sonuc.ipucu, "sure_ms": int((time.monotonic() - t0) * 1000)}
        except Exception as e:  # adaptör hatası diğerlerini durdurmaz
            return {"anahtar": adaptor.ad, "ad": adaptor.ad_tr, "tamam": False, "kayitlar": [],
                    "toplam": None, "hata": kisalt_hata(e), "ipucu": adaptor.ipucu(e),
                    "sure_ms": int((time.monotonic() - t0) * 1000), "_istisna": traceback.format_exc(limit=3)}

    if len(adaptorler) <= 1:
        return [_bir(a) for a in adaptorler]
    with ThreadPoolExecutor(max_workers=isci) as ex:
        return list(ex.map(_bir, adaptorler))


__all__ = ["Adaptor", "AdaptorSonucu", "ADAPTORLER", "ALIASES", "P0_KAYNAKLAR", "P1_KAYNAKLAR", "P2_KAYNAKLAR",
           "VARSAYILAN_KAYNAKLAR", "adaptor_sec", "adaptor_listesi", "hepsini_ara"]

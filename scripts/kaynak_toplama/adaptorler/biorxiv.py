# -*- coding: utf-8 -*-
"""bioRxiv / medRxiv adaptörü (P1): tarih aralığı firehose'u; konu süzgeci yerelde.

Konu araması API'si yoktur: --kaynak biorxiv --tarih-baslangic YYYY-MM-DD --tarih-bitis YYYY-MM-DD
ile tarih aralığındaki tüm ön baskılar çekilir, başlık+özet üzerinde sorgu kelimeleri süzülür.
"""
from __future__ import annotations

import os
import re
import urllib.parse

from .temel import Adaptor, AdaptorSonucu
from ..kayit import Kayit, Sorgu, lisans_yap, html_temizle, normalize_doi, yil_bul, tr_kucult

_DURAK = {"the", "and", "for", "with", "from", "that", "this", "with", "into", "using", "based", "via",
          "bir", "ile", "icin", "için", "veya", "olan", "daha"}


def _kelimeler(metin: str) -> set[str]:
    return {k for k in re.findall(r"[a-z0-9]{3,}", tr_kucult(metin)) if k not in _DURAK}


class BiorxivAdaptor(Adaptor):
    ad = "biorxiv"
    ad_tr = "bioRxiv / medRxiv"
    oncelik = "P1"
    ozel = True
    kaynak_url = "https://www.biorxiv.org"
    aciklama = "Tarih aralığı ön baskıları (konu süzgeci yerelde); --tarih-baslangic/--tarih-bitis gerekir"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d in (429, 503):
            return "bioRxiv API geçici hata verdi; aralığı daraltıp sonra tekrar dene."
        return super().ipucu(hata)

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        ek = sorgu.ek or {}
        bas = str(ek.get("biorxiv_baslangic") or ek.get("tarih_baslangic") or "").strip()
        bit = str(ek.get("biorxiv_bitis") or ek.get("tarih_bitis") or "").strip()
        sunucu = str(ek.get("biorxiv_sunucu") or "biorxiv").strip().lower()
        if sunucu not in ("biorxiv", "medrxiv"):
            sunucu = "biorxiv"
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", bas) or not re.match(r"^\d{4}-\d{2}-\d{2}$", bit):
            return AdaptorSonucu(kayitlar=[], hata="tarih aralığı yok",
                                 ipucu="bioRxiv konu araması yapmaz; --tarih-baslangic ve --tarih-bitis (YYYY-MM-DD) verin.")
        istek_kelime = set()
        for ifade in sorgu.ifade_listesi():
            istek_kelime |= _kelimeler(ifade)
        try:
            maks_sayfa = int(ek.get("biorxiv_maks_sayfa") or os.environ.get("KOVAN_BIORXIV_MAKS_SAYFA") or 5)
        except (TypeError, ValueError):
            maks_sayfa = 5
        maks_sayfa = max(1, min(maks_sayfa, 50))
        kayitlar: list[Kayit] = []
        gorulen: set[str] = set()
        cursor, sayfa, toplam = 0, 0, None
        while sayfa < maks_sayfa and len(kayitlar) < sorgu.limit:
            url = f"https://api.biorxiv.org/details/{sunucu}/{bas}/{bit}/{cursor}"
            data = istemci.json(url, cache_ttl=6 * 3600, kaynak="biorxiv", timeout=min(sorgu.timeout_s, 30), deneme=2)
            mesajlar = data.get("messages") or []
            if mesajlar and isinstance(mesajlar[0], dict):
                if toplam is None and str(mesajlar[0].get("total") or "").isdigit():
                    toplam = int(mesajlar[0]["total"])
                if str(mesajlar[0].get("status") or "ok").lower() not in ("ok", "success"):
                    break
            koleksiyon = data.get("collection") or []
            if not koleksiyon:
                break
            for it in koleksiyon:
                if not isinstance(it, dict):
                    continue
                doi = normalize_doi(it.get("doi"))
                if not doi or doi in gorulen:
                    continue
                baslik = it.get("title") or ""
                ozet = it.get("abstract") or ""
                if istek_kelime:
                    metin_kelime = _kelimeler(baslik + " " + ozet)
                    if not (istek_kelime & metin_kelime):
                        continue
                gorulen.add(doi)
                k = self._kayit(it, doi, sunucu)
                if k:
                    kayitlar.append(k)
                if len(kayitlar) >= sorgu.limit:
                    break
            cursor += len(koleksiyon)
            sayfa += 1
            if toplam is not None and cursor >= toplam:
                break
        kayitlar = kayitlar[: int(sorgu.limit)]
        if sorgu.oa_only:
            kayitlar = [k for k in kayitlar if k.acik_erisim is True]
        ipucu = None
        if (sayfa >= maks_sayfa and len(kayitlar) < int(sorgu.limit)
                and (toplam is None or cursor < toplam)):
            ipucu = (f"bioRxiv yerel süzgeci yalnız ilk {sayfa * 100} / {toplam or '?'} kaydı taradı "
                     f"(maks {maks_sayfa} sayfa); aralığı daraltın veya KOVAN_BIORXIV_MAKS_SAYFA artırın.")
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam, ipucu=ipucu)

    def _kayit(self, it: dict, doi: str, sunucu: str) -> Kayit | None:
        baslik = it.get("title")
        if not baslik:
            return None
        yazarlar = [y.strip() for y in str(it.get("authors") or "").split(",") if y.strip()]
        lisans_ham = str(it.get("license") or "").strip()
        lisans = lisans_yap(ifade=lisans_ham.replace("_", " "), kaynak="biorxiv") if lisans_ham else {}
        versiyon = it.get("version") or "1"
        sayfa_url = f"https://www.{sunucu}.org/content/{doi}v{versiyon}"
        k = Kayit(
            baslik=baslik,
            yazarlar=yazarlar,
            yil=yil_bul(it.get("date")),
            tur="preprint",
            dergi_yayinci=sunucu,
            ozet=html_temizle(it.get("abstract")),
            anahtar_kelimeler=[it.get("category")] if it.get("category") else [],
            doi=doi,
            dis_kimlikler={},
            url=sayfa_url,
            url_inis=sayfa_url,
            acik_erisim=True,
            lisans=lisans,
            kaynaklar=["biorxiv"],
            notlar=(f"yayın: {it.get('published')}" if it.get("published") and str(it.get("published")).lower() not in ("na", "") else ""),
        )
        jats = it.get("jatsxml")
        if isinstance(jats, str) and jats.startswith(("http://", "https://")):
            k.dosya_ekle(jats, "xml-jats", True, "biorxiv")
        k.kanit_ekle("doi", doi, "biorxiv", sayfa_url)
        return k

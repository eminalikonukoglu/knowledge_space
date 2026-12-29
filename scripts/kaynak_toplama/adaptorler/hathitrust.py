# -*- coding: utf-8 -*-
"""HathiTrust adaptörü (P1): yalnız kimlikle künye (anahtar kelime araması yok, indirme yok).

API: GET https://catalog.hathitrust.org/api/volumes/brief/json/<kimlik>
Kimlik önekli olmalıdır: oclc:424023, lccn:62009520, isbn:9780030110405, htid:mdp.39015025315527...
Öneksiz verilirse tahmin edilir: ISBN (10/13 hane) → isbn:, HTID (nokta + harf) → htid:,
1-9 hane → oclc:, diğer → lccn:.

Yanıt zarfı (canlı doğrulandı, 28 Ara 2026):
  {"<kimlik>": {"records": {"<rid>": {recordURL, titles, isbns, oclcs, lccns, publishDates,...}},
                "items": [{fromRecord, htid, itemURL, usRightsString, ...}]}}
Tam görünüm (Full view) olsa bile otomatik indirme yapılmaz; kullanıcıya kayıt bağlantısı verilir.
"""
from __future__ import annotations

import re
import urllib.parse

from .temel import Adaptor, AdaptorSonucu
from ..http import HttpHatasi
from ..kayit import Kayit, Sorgu, yil_bul


def kimlik_onekle(kimlik: str) -> str:
    """Öneksiz kimliğe tür öneki ekler (önekliyse normalleştirir)."""
    k = " ".join(str(kimlik or "").split())
    if not k:
        return ""
    if ":" in k:
        onek, _, kalan = k.partition(":")
        return f"{onek.strip().lower()}:{kalan.strip()}"
    sade = k.replace("-", "")
    if re.fullmatch(r"\d{13}", sade) or re.fullmatch(r"\d{9}[\dXx]", sade):
        return "isbn:" + sade.upper()
    if "." in k and re.search(r"[A-Za-z]", k):
        return "htid:" + k
    if re.fullmatch(r"\d{1,9}", k):
        return "oclc:" + k  # kısa sayısal kimlikler çoğunlukla OCLC; LCCN için 'lccn:' öneki verin
    return "lccn:" + k


def aday_onekler(ham: str) -> list[str]:
    """Öneksiz kimlik için denenecek önekli adaylar (ilk tahmin önce, sonra LCCN alternatifi).

    8-10 haneli öneksiz sayılar OCLC (1-9 hane kuralı) olarak yorumlanır; 0 kayıt dönerse
    aynı değer `lccn:` ile de denenir (eski LCCN'ler çoğunlukla 8-10 hanedir; ör. 62009520).
    Önekli kimliklerde ve diğer biçimlerde tek aday vardır (davranış değişmez).
    """
    k = " ".join(str(ham or "").split())
    if not k:
        return []
    ilk = kimlik_onekle(k)
    adaylar = [ilk]
    if ":" not in k and re.fullmatch(r"\d{8,10}", k) and ilk.startswith("oclc:"):
        adaylar.append("lccn:" + k)
    return adaylar


class HathiTrustAdaptor(Adaptor):
    ad = "hathitrust"
    ad_tr = "HathiTrust"
    oncelik = "P1"
    ozel = True
    kaynak_url = "https://www.hathitrust.org"
    aciklama = "Kimlikle katalog künyesi (oclc:..., lccn:..., isbn:..., htid:...); tam metin indirme yok"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d == 400:
            return ("HathiTrust kimliği önekli olmalı: oclc:424023, lccn:62009520, isbn:9780306406157, "
                    "htid:mdp.39015025315527")
        if d in (429, 503):
            return "HathiTrust API geçici hata verdi; bir süre sonra tekrar dene."
        return super().ipucu(hata)

    def _blok_coz(self, data: dict) -> tuple[list[Kayit], str | None]:
        """HathiTrust zarfını ({"<kimlik>": {"records": {...}, "items": [...]}}) Kayit listesine çevirir."""
        kayitlar: list[Kayit] = []
        gorulen: set[str] = set()
        for _anahtar, blok in data.items():
            if not isinstance(blok, dict):
                continue
            recs = blok.get("records") if isinstance(blok.get("records"), dict) else {}
            items = [i for i in (blok.get("items") or []) if isinstance(i, dict)] if isinstance(blok.get("items"), list) else []
            for rid, rec in recs.items():
                if not isinstance(rec, dict) or str(rid) in gorulen:
                    continue
                baslik = rec.get("titles")[0] if isinstance(rec.get("titles"), list) and rec.get("titles") else None
                if not baslik:
                    continue
                gorulen.add(str(rid))
                kendi = [i for i in items if str(i.get("fromRecord") or "") == str(rid)] or items
                haklar: list[str] = []
                for i in kendi:
                    h = str(i.get("usRightsString") or "").strip()
                    if h and h not in haklar:
                        haklar.append(h)
                tam = any("full view" in h.lower() for h in haklar)
                tarihler = rec.get("publishDates") if isinstance(rec.get("publishDates"), list) else []
                k = Kayit(
                    baslik=baslik,
                    yazarlar=[],
                    yil=yil_bul(tarihler[0]) if tarihler else None,
                    tur="book",
                    dergi_yayinci=None,
                    dis_kimlikler={
                        "hathitrust": [str(rid)],
                        "oclc": [str(x) for x in (rec.get("oclcs") or [])][:5],
                        "lccn": [str(x) for x in (rec.get("lccns") or [])][:5],
                        "isbn": [str(x) for x in (rec.get("isbns") or [])][:5],
                        "htid": [str(i.get("htid")) for i in kendi if i.get("htid")][:5],
                    },
                    url=rec.get("recordURL") or f"https://catalog.hathitrust.org/Record/{rid}",
                    url_inis=rec.get("recordURL"),
                    acik_erisim=None,
                    erisim_ipucu="kamu_mali" if tam else "onizleme",
                    kaynaklar=["hathitrust"],
                    notlar=("haklar: " + "; ".join(haklar))[:200] if haklar else "",
                )
                k.kanit_ekle("hathitrust", rid, "hathitrust", k.url)
                kayitlar.append(k)
        return kayitlar, None

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        ham = str((sorgu.ek or {}).get("hathi_identifier") or "").strip()
        if not ham:
            return AdaptorSonucu(kayitlar=[], hata="HathiTrust anahtar kelime araması yok",
                                 ipucu="Kimlikle künye için --hathi-kimlik oclc:424023|lccn:...|isbn:...|htid:... verin; dosya indirilmez.")
        adaylar = aday_onekler(ham)
        son_hata: Exception | None = None
        son_data: dict | None = None
        denenen: list[str] = []
        for kimlik in adaylar:
            denenen.append(kimlik)
            url = "https://catalog.hathitrust.org/api/volumes/brief/json/" + urllib.parse.quote(kimlik, safe=":")
            try:
                data = istemci.json(url, cache_ttl=24 * 3600, kaynak="hathitrust",
                                    timeout=min(sorgu.timeout_s, 20), deneme=2)
            except HttpHatasi as e:
                son_hata = e
                if len(adaylar) > 1 and getattr(e, "durum", None) in (400, 404):
                    continue  # önek denemesi reddedildi: sıradaki adayı dene
                raise
            if not isinstance(data, dict):
                return AdaptorSonucu(kayitlar=[], hata="HathiTrust: beklenmeyen yanıt biçimi")
            if data.get("message") and not any(isinstance(v, dict) and v.get("records") for v in data.values()):
                if len(adaylar) > 1 and ":" not in ham:
                    son_data = data
                    continue
                return AdaptorSonucu(kayitlar=[], hata="HathiTrust: " + str(data.get("message"))[:150],
                                     ipucu="Kimliği önekle verin: oclc:424023, lccn:62009520, isbn:9780306406157, htid:mdp.39015025315527")
            son_data = data
            kayitlar, _ = self._blok_coz(data)
            if kayitlar:
                # Hangi önekle bulunduğu kanıta yazılır (öneksiz LCCN geri dönüşü izlenebilsin).
                for k in kayitlar:
                    k.kanit_ekle("hathitrust_onek", kimlik, "hathitrust", k.url)
                return AdaptorSonucu(kayitlar=kayitlar[: int(sorgu.limit)], toplam=len(kayitlar))
        if son_hata is not None and son_data is None:
            raise son_hata
        ipucu = "HathiTrust bu kimlik için kayıt döndürmedi (kimlik önekini ve değeri kontrol edin)."
        if ":" not in ham and re.fullmatch(r"\d{8,10}", ham):
            ipucu += f" 8-10 haneli LCCN olabilir: 'lccn:{ham}' önekiyle deneyin."
        return AdaptorSonucu(kayitlar=[], toplam=0, ipucu=ipucu)

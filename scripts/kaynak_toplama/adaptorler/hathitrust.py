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


class HathiTrustAdaptor(Adaptor):
    ad = "hathitrust"
    ad_tr = "HathiTrust"
    oncelik = "P1"
    ozel = True
    kaynak_url = "https://www.hathitrust.org"
    aciklama = "Kimlikle katalog künyesi (oclc:..., lccn:..., isbn:..., htid:...); tam metin indirme yok"

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        ham = str((sorgu.ek or {}).get("hathi_identifier") or "").strip()
        if not ham:
            return AdaptorSonucu(kayitlar=[], hata="HathiTrust anahtar kelime araması yok",
                                 ipucu="Kimlikle künye için --hathi-kimlik oclc:424023|lccn:...|isbn:...|htid:... verin; dosya indirilmez.")
        kimlik = kimlik_onekle(ham)
        url = "https://catalog.hathitrust.org/api/volumes/brief/json/" + urllib.parse.quote(kimlik, safe=":")
        data = istemci.json(url, cache_ttl=24 * 3600, kaynak="hathitrust", timeout=min(sorgu.timeout_s, 20), deneme=2)
        if not isinstance(data, dict):
            return AdaptorSonucu(kayitlar=[], hata="HathiTrust: beklenmeyen yanıt biçimi")
        if data.get("message") and not any(isinstance(v, dict) and v.get("records") for v in data.values()):
            return AdaptorSonucu(kayitlar=[], hata="HathiTrust: " + str(data.get("message"))[:150],
                                 ipucu="Kimliği önekle verin: oclc:424023, lccn:62009520, isbn:9780306406157, htid:mdp.39015025315527")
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
        if not kayitlar:
            return AdaptorSonucu(kayitlar=[], toplam=0,
                                 ipucu="HathiTrust bu kimlik için kayıt döndürmedi (kimlik önekini ve değeri kontrol edin).")
        return AdaptorSonucu(kayitlar=kayitlar[: int(sorgu.limit)], toplam=len(kayitlar))

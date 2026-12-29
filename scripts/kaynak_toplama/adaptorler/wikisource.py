# -*- coding: utf-8 -*-
"""Wikisource adaptörü (P2): kamu malı / serbest lisanslı metinler (MediaWiki API).

Canlı doğrulanmış uç (29 Ara 2026):
  GET https://<dil>.wikisource.org/w/api.php?action=query&list=search&srsearch=<q>&format=json&srlimit=10
Metin adayı: https://<dil>.wikisource.org/w/index.php?title=<t>&action=raw → txt (gelen/<id>.txt).
Dil `--dil` / sorgu.dil ile seçilir (varsayılan en); wiki metinleri CC BY-SA, eski eserler kamu malıdır.
"""
from __future__ import annotations

import re
import urllib.parse

from .temel import Adaptor, AdaptorSonucu
from .ortak import lisans_birlestir
from ..kayit import Kayit, Sorgu, html_temizle, lisans_yap

_DIL_RE = re.compile(r"^[a-z][a-z0-9\-]{1,11}$")


def _dil_kodu(dil) -> str:
    d = str(dil or "en").strip().lower().replace("_", "-")
    if "-" in d:  # tr, en, de... vikisource çoğunlukla dil kodu; alt kodu at
        d = d.split("-", 1)[0]
    return d if _DIL_RE.match(d) else "en"


class WikisourceAdaptor(Adaptor):
    ad = "wikisource"
    ad_tr = "Wikisource"
    oncelik = "P2"
    kaynak_url = "https://wikisource.org"
    aciklama = "Kamu malı / serbest lisanslı metinler (MediaWiki API; dil --dil, varsayılan en)"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d == 429:
            return "Wikisource istek sınırı (429): --limit düşür veya birkaç saniye sonra tekrar dene."
        if d in (404, 400):
            return "Wikisource dil uç noktası bulunamadı: --dil tr|en|de... geçerli bir dil kodu ver."
        return super().ipucu(hata)

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        if sorgu.turler:
            izinli = {str(t).strip().lower() for t in sorgu.turler}
            if "text" not in izinli and "other" not in izinli:
                return AdaptorSonucu(kayitlar=[], toplam=0)
        dil = _dil_kodu(sorgu.dil)
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci,
                                                lambda ifade, kalan, s, ist: self._tek(ifade, kalan, s, ist, dil))
        if sorgu.yil_min is not None or sorgu.yil_max is not None:
            kayitlar = [k for k in kayitlar if k.yil is not None and
                        (sorgu.yil_min is None or k.yil >= sorgu.yil_min) and
                        (sorgu.yil_max is None or k.yil <= sorgu.yil_max)]
        return AdaptorSonucu(kayitlar=kayitlar[: int(sorgu.limit)], toplam=toplam)

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci, dil: str):
        n = max(1, min(int(kalan), 50))
        qs = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": ifade,
                                     "format": "json", "srlimit": str(n), "srprop": "snippet|wordcount|timestamp"})
        url = f"https://{dil}.wikisource.org/w/api.php?{qs}"
        data = istemci.json(url, headers={"Accept": "application/json"}, cache_ttl=6 * 3600, kaynak="wikisource",
                            timeout=min(max(10, sorgu.timeout_s), 30), deneme=2)
        if not isinstance(data, dict):
            return [], None
        q = data.get("query") or {}
        toplam = None
        si = q.get("searchinfo") or {}
        if isinstance(si.get("totalhits"), int):
            toplam = si["totalhits"]
        out: list[Kayit] = []
        for it in q.get("search") or []:
            if not isinstance(it, dict):
                continue
            k = self._kayit(it, dil)
            if k:
                out.append(k)
        return out, toplam

    def _kayit(self, it: dict, dil: str) -> Kayit | None:
        baslik = str(it.get("title") or "").strip()
        if not baslik or int(it.get("ns") or 0) != 0:
            return None
        sayfa = urllib.parse.quote(baslik.replace(" ", "_"), safe="()_,!'-")
        url = f"https://{dil}.wikisource.org/wiki/{sayfa}"
        ham = f"https://{dil}.wikisource.org/w/index.php?title={sayfa}&action=raw"
        lisans, _ = lisans_birlestir(["CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/"], "wikisource")
        if not lisans:
            lisans = lisans_yap(ifade="CC BY-SA 4.0", spdx="CC-BY-SA-4.0",
                                url="https://creativecommons.org/licenses/by-sa/4.0/", kaynak="wikisource")
        pageid = it.get("pageid")
        k = Kayit(
            baslik=baslik,
            yazarlar=[],
            yil=None,
            tur="text",
            dil=dil,
            ozet=html_temizle(it.get("snippet")),
            doi=None,
            dis_kimlikler={"wikisource": f"{dil}:{pageid}" if pageid is not None else f"{dil}:{baslik}"},
            url=url,
            url_inis=url,
            acik_erisim=True,
            lisans=lisans,
            kaynaklar=["wikisource"],
        )
        k.dosya_ekle(ham, "txt", True, "wikisource")
        k.kanit_ekle("wikisource", f"{dil}:{pageid}" if pageid is not None else baslik, "wikisource", url)
        return k

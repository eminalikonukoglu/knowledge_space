# -*- coding: utf-8 -*-
"""Gutendex / Project Gutenberg adaptörü (P1): kamu malı klasikler (yavaş olabilir)."""
from __future__ import annotations

import urllib.parse

from .temel import Adaptor, AdaptorSonucu
from .ortak import soyad_ad
from ..kayit import Kayit, Sorgu, lisans_yap


class GutendexAdaptor(Adaptor):
    ad = "gutendex"
    ad_tr = "Gutendex / Gutenberg"
    oncelik = "P1"
    kaynak_url = "https://www.gutenberg.org"
    aciklama = "Kamu malı kitaplar (TXT/EPUB/HTML; ABD telif kuralı)"

    def ipucu(self, hata):
        d = getattr(hata, "durum", None)
        if d is None:
            return "Gutendex yavaş/zaman aşımı verebilir; sonra tekrar dene veya --kaynak listesinden çıkar."
        return super().ipucu(hata)

    def _tek(self, ifade, kalan, sorgu: Sorgu, istemci):
        if sorgu.turler and "book" not in {str(t).strip().lower() for t in sorgu.turler}:
            return [], 0
        url = "https://gutendex.com/books/?" + urllib.parse.urlencode({"search": ifade})
        data = istemci.json(url, cache_ttl=6 * 3600, kaynak="gutendex", timeout=max(12, min(sorgu.timeout_s, 20)),
                            deneme=2)
        kayitlar = []
        for b in data.get("results") or []:
            if not isinstance(b, dict):
                continue
            k = self._kayit(b)
            if k:
                kayitlar.append(k)
        return kayitlar[: int(kalan)], data.get("count")

    def _kayit(self, b: dict) -> Kayit | None:
        baslik = b.get("title")
        if not baslik:
            return None
        fm = b.get("formats") or {}
        if not isinstance(fm, dict):
            fm = {}
        k = Kayit(
            baslik=baslik,
            yazarlar=[soyad_ad(a.get("name") or "") for a in (b.get("authors") or []) if isinstance(a, dict)],
            yil=None,
            tur="book",
            dergi_yayinci="Project Gutenberg",
            dil=", ".join(b.get("languages") or []) if isinstance(b.get("languages"), list) else b.get("languages"),
            anahtar_kelimeler=list(b.get("subjects") or [])[:30],
            dis_kimlikler={"gutenberg": b.get("id")},
            url=f"https://www.gutenberg.org/ebooks/{b.get('id')}",
            url_inis=f"https://www.gutenberg.org/ebooks/{b.get('id')}",
            acik_erisim=True,
            lisans=lisans_yap(ifade="Kamu malı (ABD) / Project Gutenberg", kaynak="gutendex"),
            erisim_ipucu="kamu_mali",
            kaynaklar=["gutendex"],
        )
        # TXT: utf-8 tercih, yoksa ilk text/plain
        txt_url = None
        for k2, v in fm.items():
            if str(k2).lower().startswith("text/plain") and "utf-8" in str(k2).lower() and v:
                txt_url = v
                break
        if not txt_url:
            for k2, v in fm.items():
                if str(k2).lower().startswith("text/plain") and v:
                    txt_url = v
                    break
        if txt_url:
            k.dosya_ekle(txt_url, "txt", True, "gutendex")
        for k2, v in fm.items():
            if str(k2).lower() == "application/epub+zip" and v:
                k.dosya_ekle(v, "epub", True, "gutendex")
            elif str(k2).lower() == "application/pdf" and v:
                k.dosya_ekle(v, "pdf", True, "gutendex")
        k.kanit_ekle("kamu_mali", True, "gutendex", k.url)
        return k

    def arama(self, sorgu: Sorgu, istemci) -> AdaptorSonucu:
        kayitlar, toplam = self._ara_ifadeler(sorgu, istemci, self._tek)
        return AdaptorSonucu(kayitlar=kayitlar, toplam=toplam)

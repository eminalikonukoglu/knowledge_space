# -*- coding: utf-8 -*-
"""Unpaywall zenginleştiricisi (P0): DOI → yasal açık erişim konumu (e-posta zorunlu)."""
from __future__ import annotations

import urllib.parse

from ..kayit import lisans_yap, normalize_doi, yil_bul


def uygula(kayit, data: dict, taban_url: str | None = None):
    """Unpaywall yanıt sözlüğünü kayda uygular (eksikleri doldurur; idempotent)."""
    if not isinstance(data, dict):
        return kayit
    is_oa = data.get("is_oa")
    if isinstance(is_oa, bool) and kayit.acik_erisim is None:
        kayit.acik_erisim = is_oa
    elif is_oa is True:
        kayit.acik_erisim = True
    if data.get("oa_status") and not kayit.acik_erisim_durumu:
        kayit.acik_erisim_durumu = str(data.get("oa_status"))
    best = data.get("best_oa_location") or {}
    if isinstance(best, dict):
        if best.get("url_for_pdf"):
            kayit.dosya_ekle(best.get("url_for_pdf"), "pdf", True, "unpaywall")
        lic = best.get("license")
        if lic and not (kayit.lisans or {}).get("ifade") and not (kayit.lisans or {}).get("spdx"):
            l = dict(kayit.lisans or {})
            l.update({"ifade": lic, "url": best.get("license_url") or l.get("url"), "kaynak": "unpaywall"})
            kayit.lisans = l
    for loc in (data.get("oa_locations") or [])[:4]:
        if isinstance(loc, dict) and loc.get("url_for_pdf"):
            kayit.dosya_ekle(loc.get("url_for_pdf"), "pdf", True, "unpaywall")
    if not kayit.dergi_yayinci:
        kayit.dergi_yayinci = data.get("journal_name") or data.get("publisher")
    if kayit.yil is None:
        kayit.yil = yil_bul(data.get("year"))
    if data.get("doi"):
        kayit.doi = kayit.doi or normalize_doi(data.get("doi"))
    if not kayit.baslik or kayit.baslik == kayit.doi:
        if data.get("title"):
            kayit.baslik = str(data.get("title"))[:500]
    if not kayit.yazarlar and isinstance(data.get("z_authors"), list):
        adlar = []
        for a in data.get("z_authors") or []:
            if isinstance(a, dict):
                ad = a.get("raw_author_name") or " ".join(x for x in (a.get("given"), a.get("family")) if x)
                if ad:
                    adlar.append(str(ad))
        if adlar:
            kayit.yazarlar = adlar[:50]
    kayit.lisans = dict(kayit.lisans or {})
    kayit.lisans["upw"] = True
    kayit.kanit_ekle("acik_erisim", is_oa, "unpaywall",
                     data.get("doi_url") or (taban_url.split("?")[0] if taban_url else None))
    return kayit


def zenginlestir(kayit, istemci, ayarlar=None):
    """Kaydı yerinde zenginleştirir (eksikleri doldurur; idempotent). Hata durumunda dokunmaz."""
    ay = ayarlar or istemci.ayarlar
    eposta = (ay.eposta_etkin() if ay else "") or ""
    if not kayit.doi or not eposta:
        return kayit
    if kayit.acik_erisim is True and any(f.get("bicim") == "pdf" and f.get("acik") for f in (kayit.dosyalar or [])):
        return kayit
    if (kayit.lisans or {}).get("upw"):
        return kayit
    url = ("https://api.unpaywall.org/v2/" + urllib.parse.quote(kayit.doi, safe="")
           + "?" + urllib.parse.urlencode({"email": eposta}))
    try:
        data = istemci.json(url, cache_ttl=3 * 24 * 3600, kaynak="unpaywall", timeout=15, deneme=2)
    except Exception:
        return kayit
    return uygula(kayit, data, url)

# -*- coding: utf-8 -*-
"""Adaptörler için ortak küçük yardımcılar."""
from __future__ import annotations

import re
import urllib.parse

from ..kayit import bosluk_sadelestir, kirp

_q = urllib.parse.quote


def ilk(deger, varsayilan=None):
    """Liste/demet ise ilk boş olmayan öğe, değilse kendisi."""
    if isinstance(deger, (list, tuple)):
        for x in deger:
            if x not in (None, ""):
                return x
        return varsayilan
    return deger if deger not in (None, "") else varsayilan


def temiz_metin(deger, n: int | None = None) -> str | None:
    s = bosluk_sadelestir(deger)
    if not s:
        return None
    return kirp(s, n) if n else s


def soyad_ad(deger: str) -> str:
    """'Soyad, Ad' → 'Ad Soyad' (Zenodo/NASA biçimi)."""
    s = bosluk_sadelestir(deger)
    if "," in s and s.count(",") == 1:
        a, b = [x.strip() for x in s.split(",", 1)]
        if a and b:
            return f"{b} {a}"
    return s


def birlestir_ifade(parcalar, n: int = 8) -> str | None:
    out = []
    for p in parcalar or []:
        s = bosluk_sadelestir(p)
        if s and s not in out:
            out.append(s)
        if len(out) >= n:
            break
    return " ; ".join(out) or None


def uzanti_bicim(ad: str | None) -> str | None:
    """Dosya adı/uzantıdan kanonik biçim: pdf, xml-jats, epub, txt veya None."""
    s = (ad or "").lower().strip()
    s = s.split("?")[0].split("#")[0]
    if s.endswith(".pdf"):
        return "pdf"
    if s.endswith(".epub"):
        return "epub"
    if s.endswith(".txt"):
        return "txt"
    if s.endswith(".xml") or s.endswith(".tei"):
        return "xml-jats"
    return None


def url_pdf_mi(url: str | None) -> bool:
    if not url:
        return False
    try:
        p = urllib.parse.urlsplit(str(url))
        return p.path.lower().endswith(".pdf")
    except Exception:
        return False


def kisalt_hata(e: Exception, n: int = 190) -> str:
    s = " ".join(str(e).replace("\n", " ").split())
    return s[:n] if len(s) > n else s


def lisans_birlestir(parcalar, kaynak: str) -> tuple[dict, list]:
    """Lisans metin/URL listesini analiz eder → (lisans_dict, analizler).

    Tek lisans → ifade/spdx/url doldurulur. Çoklu farklı lisans → ifade='çoklu: ...'
    (politika bunu çelişki sayar). Tanınmayan → boş sözlük.
    """
    from ..kayit import lisans_yap
    from .. import politika
    metin = " ; ".join(str(p) for p in (parcalar or []) if p)
    if not metin:
        return {}, []
    analizler = politika.lisans_analizleri(metin)
    url = next((str(p) for p in parcalar if str(p).startswith("http")), None)
    if len(analizler) == 1:
        a = analizler[0]
        return lisans_yap(ifade=a["ifade"], spdx=a["spdx"], url=url, kaynak=kaynak), analizler
    if len(analizler) > 1:
        return lisans_yap(ifade="çoklu: " + "; ".join(a["ifade"] for a in analizler), url=url, kaynak=kaynak), analizler
    return {}, []

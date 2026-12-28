# -*- coding: utf-8 -*-
"""JATS (Europe PMC / PubMed) ve TEI/Grobid XML → yapılandırılmış Markdown.

Güvenlik: DTD/ENTITY (XXE, billion laughs) içeren XML reddedilir; boyut ve düğüm
sayısı sınırlıdır; ağ/çalıştırma yoktur. Yalnız stdlib (xml.etree) kullanılır.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

MAX_XML_BAYT = 50 * 1024 * 1024
MAX_DUGUM = 2_000_000
MAX_DERINLIK = 200
MAX_ATIF = 200


class XmlHatasi(ValueError):
    """XML güvenlik/ayrıştırma hatası."""


def _yerel(tag) -> str:
    return str(tag).rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _bosluk(s) -> str:
    return " ".join(str(s or "").replace("\u00a0", " ").split())


def _metin(el) -> str:
    if el is None:
        return ""
    parcalar = []
    for t in el.itertext():
        parcalar.append(t)
    return _bosluk(" ".join(parcalar))


def _cocuklar(el, ad: str):
    return [c for c in list(el) if _yerel(c.tag) == ad]


def _ilk_cocuk(el, ad: str):
    for c in list(el or []):
        if _yerel(c.tag) == ad:
            return c
    return None


def _derin_hepsi(el, ad: str, limit: int = 200):
    out = []
    for c in el.iter():
        if _yerel(c.tag) == ad:
            out.append(c)
            if len(out) >= limit:
                break
    return out


def _ilk_derin(el, ad: str):
    for c in el.iter():
        if _yerel(c.tag) == ad:
            return c
    return None


def xml_guvenli_coz(xml_bytes: bytes) -> ET.Element:
    if not isinstance(xml_bytes, (bytes, bytearray)):
        raise XmlHatasi("XML bayt değil")
    if len(xml_bytes) > MAX_XML_BAYT:
        raise XmlHatasi("XML çok büyük")
    ilk = bytes(xml_bytes[:400_000]).lower()
    if b"<!doctype" in ilk or b"<!entity" in ilk:
        raise XmlHatasi("XML DTD/ENTITY içeriyor (reddedildi)")
    # Tamamında da ara (ilk 400 KB dışında kalmış olabilir; pahalı değil)
    if len(xml_bytes) > 400_000:
        tamam = bytes(xml_bytes).lower()
        if b"<!doctype" in tamam or b"<!entity" in tamam:
            raise XmlHatasi("XML DTD/ENTITY içeriyor (reddedildi)")
    try:
        kok = ET.fromstring(bytes(xml_bytes))
    except ET.ParseError as e:
        raise XmlHatasi(f"XML ayrıştırılamadı: {e}") from e
    # düğüm sayısı + derinlik denetimi (yığın kullanmadan)
    sayac, en_derin = 0, 0
    yigin = [(kok, 1)]
    while yigin:
        dugum, derinlik = yigin.pop()
        sayac += 1
        if sayac > MAX_DUGUM:
            raise XmlHatasi("XML düğüm sayısı sınırı aşıldı")
        if derinlik > MAX_DERINLIK:
            raise XmlHatasi("XML derinliği sınırı aşıldı")
        if derinlik > en_derin:
            en_derin = derinlik
        for c in list(dugum):
            yigin.append((c, derinlik + 1))
    return kok


def _baslik_temizle(s: str) -> str:
    s = _bosluk(s)
    return re.sub(r"^[#>*\-\s]+", "", s)[:500] or "Başlık yok"


# --------------------------------------------------------------------------- JATS

def _jats_yazarlar(kok) -> list[str]:
    out = []
    for c in kok.iter():
        if _yerel(c.tag) == "contrib":
            ad = ""
            sn = _ilk_derin(c, "surname")
            gn = _ilk_derin(c, "given-names")
            if sn is not None:
                ad = _bosluk((gn.text if gn is not None else "") + " " + (sn.text or ""))
            if not ad:
                ad = _metin(c)
            if ad and ad not in out:
                out.append(ad[:120])
            if len(out) >= 50:
                break
    return out


def _jats_govde(el, seviye: int = 2) -> list[str]:
    out: list[str] = []
    for c in list(el or []):
        ad = _yerel(c.tag)
        if ad == "sec":
            t = _ilk_cocuk(c, "title")
            if t is not None and _metin(t):
                out.append("\n" + "#" * min(max(seviye, 2), 6) + " " + _metin(t))
            out.extend(_jats_govde(c, seviye + 1))
        elif ad == "title":
            continue  # sec başlığı yukarıda işlendi
        elif ad == "p":
            t = _metin(c)
            if t:
                out.append(t)
        elif ad in ("fig", "table-wrap", "table-wrap-group", "boxed-text"):
            cap = _ilk_derin(c, "caption")
            if cap is None:
                cap = _ilk_derin(c, "label")
            etiket = "Şekil" if ad == "fig" else ("Tablo" if "table" in ad else "Kutu")
            t = _metin(cap) if cap is not None else ""
            if t:
                out.append(f"[{etiket}: {t[:600]}]")
        elif ad == "list":
            for li in _derin_hepsi(c, "list-item", 200):
                t = _metin(li)
                if t:
                    out.append("- " + t)
        elif ad in ("disp-quote", "statement", "speech", "verse-group", "def-list"):
            t = _metin(c)
            if t and len(t) < 5000:
                out.append(t)
        elif ad in ("sec-meta", "ref-list", "fn-group", "ack", "app-group", "glossary", "back",
                    "floats-group", "supplementary-material", "notes"):
            continue
        else:
            # sarmalayıcı (ör. <body> içindeki <p> dışı özel öğeler): çocuklarına in
            out.extend(_jats_govde(c, seviye))
    return out


def _jats_ozet(kok) -> str:
    for a in _derin_hepsi(kok, "abstract", 20):
        t = _metin(a)
        if t:
            return t[:6000]
    return ""


def _jats_atiflar(kok) -> list[str]:
    out = []
    for ref in _derin_hepsi(kok, "ref", MAX_ATIF * 2):
        # yalnız back/ref-list içindekiler tercih; yine de ilk MAX_ATIF
        t = _metin(ref)
        if t:
            out.append(t[:600])
        if len(out) >= MAX_ATIF:
            break
    return out


def jats_md(xml_bytes: bytes) -> str:
    kok = xml_guvenli_coz(xml_bytes)
    if _yerel(kok.tag) != "article":
        # bazı kaynaklar <pmc-articleset><article> sarar
        mak = _ilk_derin(kok, "article")
        if mak is None:
            raise XmlHatasi(f"JATS kökü 'article' değil: {_yerel(kok.tag)}")
        kok = mak
    baslik_el = None
    for c in kok.iter():
        if _yerel(c.tag) == "article-title":
            baslik_el = c
            break
    baslik = _baslik_temizle(_metin(baslik_el)) if baslik_el is not None else "Başlık yok"
    ozet = _jats_ozet(kok)
    govde_el = _ilk_derin(kok, "body")
    govde = _jats_govde(govde_el, 2) if govde_el is not None else []
    parcalar = [f"# {baslik}"]
    if ozet:
        parcalar += ["", "## Özet", "", ozet]
    if govde:
        parcalar += ["", "\n\n".join(govde)]
    atiflar = _jats_atiflar(kok)
    if atiflar:
        parcalar += ["", "## Kaynaklar", ""]
        for a in atiflar:
            temiz = re.sub(r"^\[?\d+\]?[.)]?\s*", "", a).strip()
            parcalar.append(f"- {temiz[:500]}")
    md = "\n".join(parcalar).strip() + "\n"
    if not ozet and not govde:
        raise XmlHatasi("JATS içinde özet/gövde metni yok")
    return md


# --------------------------------------------------------------------------- TEI

def _tei_govde(el, seviye: int = 2) -> list[str]:
    out: list[str] = []
    for c in list(el or []):
        ad = _yerel(c.tag)
        if ad in ("div", "body"):
            h = _ilk_cocuk(c, "head")
            if h is not None and _metin(h):
                out.append("\n" + "#" * min(max(seviye, 2), 6) + " " + _metin(h))
            out.extend(_tei_govde(c, seviye + 1))
        elif ad in ("head", "fw", "note", "figure"):
            if ad == "figure":
                d = _ilk_derin(c, "figDesc")
                if d is None:
                    d = _ilk_derin(c, "head")
                t = _metin(d) if d is not None else ""
                if t:
                    out.append(f"[Şekil: {t[:600]}]")
            continue
        elif ad in ("p", "ab", "quote", "epigraph", "said"):
            t = _metin(c)
            if t:
                out.append(t)
        elif ad == "list":
            for it in _derin_hepsi(c, "item", 200):
                t = _metin(it)
                if t:
                    out.append("- " + t)
        elif ad in ("table",):
            t = _metin(_ilk_derin(c, "head")) if _ilk_derin(c, "head") is not None else ""
            if t:
                out.append(f"[Tablo: {t[:600]}]")
        elif ad in ("note", "back", "front"):
            continue
        else:
            out.extend(_tei_govde(c, seviye))
    return out


def tei_md(xml_bytes: bytes) -> str:
    kok = xml_guvenli_coz(xml_bytes)
    if _yerel(kok.tag) != "TEI":
        tei = _ilk_derin(kok, "TEI")
        if tei is None:
            raise XmlHatasi(f"TEI kökü 'TEI' değil: {_yerel(kok.tag)}")
        kok = tei
    baslik = ""
    for c in kok.iter():
        if _yerel(c.tag) == "titleStmt":
            t = _ilk_derin(c, "title")
            if t is not None:
                baslik = _metin(t)
                break
    if not baslik:
        t = _ilk_derin(kok, "title")
        baslik = _metin(t) if t is not None else ""
    baslik = _baslik_temizle(baslik) if baslik else "Başlık yok"
    ozet_el = _ilk_derin(kok, "abstract")
    ozet = _metin(ozet_el)[:6000] if ozet_el is not None else ""
    govde_el = _ilk_derin(kok, "body")
    govde = _tei_govde(govde_el, 2) if govde_el is not None else []
    atiflar = []
    for b in _derin_hepsi(kok, "biblStruct", MAX_ATIF * 2) + _derin_hepsi(kok, "bibl", MAX_ATIF):
        t = _metin(b)
        if t:
            atiflar.append(t[:600])
        if len(atiflar) >= MAX_ATIF:
            break
    parcalar = [f"# {baslik}"]
    if ozet:
        parcalar += ["", "## Özet", "", ozet]
    if govde:
        parcalar += ["", "\n\n".join(govde)]
    if atiflar:
        parcalar += ["", "## Kaynaklar", ""] + [f"- {a}" for a in atiflar]
    md = "\n".join(parcalar).strip() + "\n"
    if not ozet and not govde:
        raise XmlHatasi("TEI içinde özet/gövde metni yok")
    return md


def md_uret(xml_bytes: bytes, bicim: str | None = None) -> str:
    """bicim: 'xml-jats' | 'xml-tei' | None (kök adına göre dener)."""
    b = (bicim or "").lower()
    if b == "xml-tei":
        return tei_md(xml_bytes)
    if b == "xml-jats":
        return jats_md(xml_bytes)
    try:
        return jats_md(xml_bytes)
    except XmlHatasi:
        return tei_md(xml_bytes)

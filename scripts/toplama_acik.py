# -*- coding: utf-8 -*-
"""Dosya adresini arama cevabında vermeyen açık kaynaklar: PubMed, OSF, Figshare, DataCite, Open Library.

Genel köprü (`toplama_kopru.adaptor_arama`) dosya adresi olmayan kaydı alamaz; bu kaynaklarda dosya ayrı bir servisten
öğrenilir. Aramada dosyanın bulunduğu kayıt adresi yazılır, `dosya_adresi` onu indirme anında PDF adresine çevirir.
"""
from __future__ import annotations

import json
import re
import urllib.parse

import toplama_yerel as yerel

PMC_ACIK = "pmc-oa-opendata.s3.amazonaws.com"            # NLM'nin otomatik indirme için açtığı PMC açık erişim deposu
_NCBI = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?"
_EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
_OSF = "https://api.osf.io/v2/"
_FIGSHARE = "https://api.figshare.com/v2/articles/"
_FIGSHARE_BELGE = {"journal contribution", "thesis", "preprint", "conference contribution", "book", "chapter", "report"}
FIGSHARE_AYRINTI = 15                                    # bir aramada dosyası sorulan en çok kayıt
_osf_lisans: dict = {}
_figshare_kayit: dict = {}


def _json(getir, url, sn=30.0, veri=None):
    if veri is not None:
        return json.loads(getir(url, sn, veri))
    try:
        return json.loads(getir(url, sn))
    except TypeError:                                    # tek argümanlı getir
        return json.loads(getir(url))


def _sorgu(ifade, **alan) -> str:
    return urllib.parse.urlencode({**alan, ifade[0]: ifade[1]})


def _sade(sorgu) -> str:
    """Arama dilinin işaretlerinden (tire, iki nokta, parantez) arınmış kelimeler."""
    return " ".join(re.findall(r"\w+", str(sorgu)))


def _uyar(baslik, sorgu) -> bool:
    k = [x for x in _sade(sorgu).lower().split() if len(x) > 3] or _sade(sorgu).lower().split()
    b = _sade(baslik).lower()
    return bool(k) and sum(x in b for x in k) * 2 >= len(k)


def _aday(*a, **kw):
    from toplama_kopru import aday_uret
    return aday_uret(*a, **kw)


def _lisans(metin):
    from toplama_kopru import lisans_coz
    return lisans_coz(metin)


def ara_pubmed(sorgu, getir):
    """PubMed'in uygunluk sırası; açık tam metni olanların künyesi, lisansı ve dosyası Europe PMC'den alınır."""
    from kaynak_toplama.adaptorler.europepmc import EuropePmcAdaptor
    d = _json(getir, _NCBI + _sorgu(("term", f'({_sade(sorgu)}) AND "pubmed pmc open access"[filter]'), db="pubmed", retmode="json",
                                    retmax=yerel.adet(), sort="relevance", tool="kaynak-arama"))
    no = [x for x in (d.get("esearchresult") or {}).get("idlist") or [] if str(x).isdigit()]
    if not no:
        return
    d = _json(getir, _EPMC + _sorgu(("query", "SRC:MED AND (" + " OR ".join(f"EXT_ID:{x}" for x in no) + ")"),
                                    format="json", resultType="core", pageSize=len(no)))
    for r in (d.get("resultList") or {}).get("result") or []:
        k = EuropePmcAdaptor()._kayit(r) if isinstance(r, dict) else None
        pmc = (k.dis_kimlikler or {}).get("pmcid") if k else None
        if not pmc or k.acik_erisim is not True:
            continue
        et, kul = _lisans((k.lisans or {}).get("ifade"))
        yield _aday("PubMed", f"https://europepmc.org/articles/{pmc}?pdf=render", k.baslik, "; ".join(k.yazarlar or []), k.yil,
                    et, kul, k.url, k.ozet or "", ["europepmc.org"])


def ara_osf(sorgu, getir):
    """OSF ön baskıları (PsyArXiv, SocArXiv, engrXiv…); başlıkta arar."""
    if not _osf_lisans:
        d = _json(getir, _OSF + "licenses/?" + _sorgu(("page[size]", 100)))
        _osf_lisans.update({x["id"]: x["attributes"]["name"] for x in d.get("data") or []})
    d = _json(getir, _OSF + "preprints/?" + _sorgu(("filter[title]", sorgu), **{"page[size]": yerel.adet()}))
    for r in d.get("data") or []:
        a, b = r.get("attributes") or {}, r.get("relationships") or {}
        dosya = (((b.get("primary_file") or {}).get("links") or {}).get("related") or {}).get("href") or ""
        if not a.get("title") or a.get("public") is False or a.get("date_withdrawn") or not dosya.startswith(_OSF + "files/"):
            continue
        et, kul = _lisans(_osf_lisans.get(((b.get("license") or {}).get("data") or {}).get("id")))
        yil = re.match(r"\d{4}", str(a.get("date_published") or ""))
        yield _aday("OSF", dosya, a["title"], "", int(yil[0]) if yil else None, et, kul,
                    f"https://osf.io/preprints/{r['id']}", a.get("description") or "", ["osf.io"])


def ara_figshare(sorgu, getir):
    """Figshare makale, tez, ön baskı ve kitapları; dosyası ve lisansı kayıttan okunur (veri seti ve şekil alınmaz)."""
    d, n = _json(getir, _FIGSHARE + "search", veri={"search_for": _sade(sorgu), "page_size": 100}), 0
    for r in d if isinstance(d, list) else []:
        if r.get("defined_type_name") not in _FIGSHARE_BELGE or not _uyar(r.get("title"), sorgu):
            continue
        no = str(r["id"])
        if no not in _figshare_kayit:
            if n >= FIGSHARE_AYRINTI:
                continue
            n += 1
            k = _json(getir, _FIGSHARE + no)
            pdf = next((f for f in k.get("files") or [] if str(f.get("name")).lower().endswith(".pdf")
                        and str(f.get("download_url")).startswith("https://ndownloader.figshare.com/")), None)
            _figshare_kayit[no] = pdf and (pdf["download_url"], k.get("authors") or [], k.get("license") or {}, k.get("description"))
        if not _figshare_kayit[no]:
            continue
        adres, yazar, lis, ozet = _figshare_kayit[no]
        et, kul = _lisans(f"{lis.get('name')} ; {lis.get('url')}")
        yil = re.match(r"\d{4}", str(r.get("published_date") or ""))
        yield _aday("Figshare", adres, r["title"], "; ".join(str(y.get("full_name")) for y in yazar), int(yil[0]) if yil else None,
                    et, kul, f"https://doi.org/{r['doi']}" if r.get("doi") else str(r.get("url_public_html") or ""),
                    re.sub(r"<[^>]+>", " ", str(ozet or "")), ["ndownloader.figshare.com"])


def ara_datacite(sorgu, getir):
    """DataCite'taki arXiv kayıtları, lisanslarıyla. Kayıtların dosyası yoktur; arXiv numarasından bulunur."""
    d = _json(getir, "https://api.datacite.org/dois?" + _sorgu(("query", f"({_sade(sorgu)}) AND prefix:10.48550"),
                                                               **{"page[size]": yerel.adet()}), 45.0)
    for r in d.get("data") or []:
        a = r.get("attributes") or {}
        m = re.fullmatch(r"10\.48550/arxiv\.(\d{4}\.\d{4,5}|[a-z.-]+/\d{7})", str(r.get("id") or "").lower())
        baslik = next((t.get("title") for t in a.get("titles") or [] if t.get("title")), None)
        if not m or not baslik:
            continue
        et, kul = _lisans(" ; ".join(f"{x.get('rights')} {x.get('rightsUri')}" for x in a.get("rightsList") or []))
        ozet = next((x.get("description") for x in a.get("descriptions") or [] if x.get("description")), "")
        c = _aday("arXiv", f"https://arxiv.org/pdf/{m[1]}", baslik, "; ".join(str(y.get("name")) for y in a.get("creators") or []),
                  a.get("publicationYear"), et, kul, f"https://arxiv.org/abs/{m[1]}", ozet, ["arxiv.org"])
        yield {**c, "lisans_bakildi": True} if kul == "acik" else c


def ara_openlibrary(sorgu, getir):
    """Open Library'nin herkese açık kitapları; dosyası Internet Archive'dadır, lisansı yazmadığı için onay bekler."""
    d = _json(getir, "https://openlibrary.org/search.json?" + _sorgu(
        ("q", f"{_sade(sorgu)} ebook_access:public"), limit=yerel.adet(),
        fields="key,title,author_name,first_publish_year,ebook_access,ia"))
    for r in d.get("docs") or []:
        no = next((x for x in r.get("ia") or [] if re.fullmatch(r"[\w.-]+", str(x))), None)
        if r.get("ebook_access") != "public" or not no or not r.get("title"):
            continue
        yield _aday("Open Library", f"https://archive.org/download/{no}", r["title"], "; ".join(r.get("author_name") or []),
                    r.get("first_publish_year"), "Belirsiz", "belirsiz", f"https://openlibrary.org{r.get('key') or ''}", "", ["archive.org"])


KAYNAKLAR = [("PubMed", "Tıp ve yaşam bilimleri makaleleri (açık tam metin)", ara_pubmed, (), 0.5),
             ("OSF", "Ön baskılar (PsyArXiv, SocArXiv, engrXiv)", ara_osf, (), 1.0),
             ("Figshare", "Makale, tez ve kitaplar", ara_figshare, (), 0.5),
             ("DataCite", "arXiv makaleleri, lisans bilgisiyle", ara_datacite, (), 1.0),
             ("Open Library", "Herkese açık kitaplar", ara_openlibrary, (), 0.5)]


def dosya_adresi(url, getir) -> str:
    """Kaydın adresini inecek dosyanın adresine çevirir; çevrilmesi gerekmeyen adres olduğu gibi döner."""
    m = re.search(r"^https://(?:europepmc\.org|(?:www|pmc)\.ncbi\.nlm\.nih\.gov)/.*\b(PMC\d+)", url)
    if m:       # Europe PMC'nin PDF adresi otomatik indirmeyi reddeder (403); aynı dosya PMC'nin açık deposundadır
        liste = getir(f"https://{PMC_ACIK}/?" + _sorgu(("prefix", m[1] + "."), **{"list-type": 2, "max-keys": 1000}))
        surum = [int(x) for x in re.findall(rf"<Key>{m[1]}\.(\d+)/{m[1]}\.\1\.pdf</Key>", liste)]
        return f"https://{PMC_ACIK}/{m[1]}.{max(surum)}/{m[1]}.{max(surum)}.pdf" if surum else url
    if url.startswith(_OSF + "files/"):
        adres = (((_json(getir, url).get("data") or {}).get("links") or {}).get("download")) or ""
        return adres if adres.startswith("https://osf.io/download/") else url
    return url

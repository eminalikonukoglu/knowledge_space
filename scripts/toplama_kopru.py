# -*- coding: utf-8 -*-
"""Collecting için ek yasal kaynak köprüsü (DOAJ, HuggingFace Papers + CLI motorunun tüm adaptörleri).

Yeni kaynak toplama motorunun adaptörlerini (kaynak_toplama) Collecting'in kaynak
sözleşmesine uyarlar:  (ad, açıklama, ara_fn, izinli_sunucular, bekleme)
ara_fn(sorgu, getir) → Collecting aday sözlükleri (toplama._aday şeması + izinli_hostlar).

Kaynaklar (S-4 — panel = CLI motorunun kapsamı):
  - DOAJ (anahtarsız, özel köprü): hakemli açık erişim dergi makaleleri; PDF bağlantısı yayıncı
    sunucusunda olabilir → aday bazlı `izinli_hostlar`.
  - HuggingFace Papers (anahtarsız): https://huggingface.co/api/papers/search ile
    topluluk oylamalı arXiv makaleleri; PDF arxiv.org'dan indirilir (lisans arXiv OAI).
  - kaynak_toplama.adaptorler.ADAPTORLER (registry dinamik dolaşılır; `adaptor_arama` genel köprüsü):
    Crossref, arXiv, Europe PMC, Open Library, Internet Archive, Zenodo, DataCite, PubMed, Gutendex
    ve Ajan 1'in eklediği yeni adaptörler (OAPEN/DOAB, Wikisource, Figshare, Dryad, OSF…) Collecting'e
    bağlanır; açık dosya adayı yoksa aday üretilmez. Ayrı ele alınanlar atlanır: OpenAlex (aşağıda),
    bioRxiv (tarih aralığı), HathiTrust (kimlikle arama) ve DOAJ (yukarıdaki özel köprü).
    Anahtar gerektirenler (CORE_API_KEY, S2_API_KEY/SEMANTIC_SCHOLAR_API_KEY, GOOGLE_BOOKS_API_KEY)
    yalnız ilgili ortam değişkeni doluysa eklenir.
  - OpenAlex (yalnız OPENALEX_API_KEY ortamda doluysa): content.openalex.org PDF'leri
    ve best_oa_location PDF'leri. İndirme sırasında content.openalex.org için api_key
    toplama.py tarafından eklenir (aday URL'sinde anahtar tutulmaz).

Güvenlik: aday yalnız https + kara listede olmayan + genel (özel/loopback olmayan) bir
hosta çözülüyorsa üretilir. İndirme ve eleme adımları `izinli_hostlar`ı ayrıca denetler.
Gölge/korsan alan adları kara_liste üzerinden reddedilir.
"""
from __future__ import annotations

import hashlib
import html
import ipaddress
import json
import os
import re
import socket
import time
import urllib.parse
from pathlib import Path

import toplama_acik
import toplama_yerel as yerel
from kaynak_toplama import kara_liste as _kara

# İndirme adayı seçim sırası (kaynak_toplama.indir.BICIM_ONCELIK ile aynı mantık)
_BICIM_SIRA = {"pdf": 0, "xml-jats": 1, "xml-tei": 1, "epub": 2, "txt": 3}


# --------------------------------------------------------------------------- yardımcılar

def _temiz(s, n: int = 300) -> str:
    s = html.unescape(re.sub(r"<[^>]+>", " ", str(s or "")))
    return re.sub(r"\s+", " ", s).strip()[:n]


def _yil(deger):
    if isinstance(deger, int):
        return deger if 1000 <= deger <= 2999 else None
    m = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", str(deger or ""))
    return int(m.group(1)) if m else None


def lisans_coz(lisans) -> tuple[str, str]:
    """Lisans metni/adresi → (etiket, kullanim). toplama.lisans_coz (plan L1–L14) ile aynı kural."""
    s = str(lisans or "").lower()
    if ("publicdomain" in s or "public domain" in s or re.search(r"\bcc0|cc-zero|zero/1", s)
            or "kamu mal" in s):
        return "Kamu malı", "acik"
    if "nonexclusive" in s or "non-exclusive" in s:
        return "arXiv non-exclusive license", "acik"
    m = re.search(r"(?:licenses/|cc[- ])(by(?:-(?:nc|nd|sa))*)", s)
    if m:
        tur = m.group(1)
        return "CC " + tur.upper(), "belirsiz" if "nd" in tur else "acik"
    for etiket, rx in (("MIT", r"(?<![a-z0-9])mit(?![a-z0-9])"),
                       ("Apache-2.0", r"apache"),
                       ("MPL-2.0", r"(?<![a-z0-9])mpl(?:[\s_-]?2)?(?![a-z0-9])|mozilla public licen[cs]e"),
                       ("OGL-3.0", r"(?<![a-z0-9])ogl(?![a-z0-9])|open government licen[cs]e"),
                       ("Etalab-2.0", r"etalab"),
                       ("LGPL-3.0", r"(?<![a-z0-9])lgpl(?:[\s_-]?3)?(?![a-z0-9])|gnu lesser general public licen[cs]e"),
                       ("AGPL-3.0", r"(?<![a-z0-9])agpl(?:[\s_-]?3)?(?![a-z0-9])|gnu affero general public licen[cs]e"),
                       ("GPL-3.0", r"(?<![a-z0-9])gpl(?:[\s_-]?3)?(?![a-z0-9])|gnu general public licen[cs]e"),
                       ("BSD", r"(?<![a-z0-9])bsd(?![a-z0-9])")):
        if re.search(rx, s):
            return etiket, "acik"
    return "Belirsiz", "belirsiz"


def _env_deger(ad: str) -> str:
    """Ortam değişkeni; yoksa runtime/.env içinden okur (dotenv bağımlılığı olmadan)."""
    v = (os.environ.get(ad) or "").strip()
    if v:
        return v
    try:
        env_yol = Path(__file__).resolve().parents[1] / ".env"
        if env_yol.is_file():
            for satir in env_yol.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = satir.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, _, d = s.partition("=")
                if k.strip() == ad:
                    return d.strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def _url_parca(url: str) -> tuple[str, str]:
    try:
        p = urllib.parse.urlsplit(str(url or "").strip())
        return (p.scheme or "").lower(), (p.hostname or "").lower()
    except Exception:
        return "", ""


def host_guvenli_mi(host: str) -> bool:
    """Host genel bir adrese çözülüyor mu ve kara listede değil mi? (https ayrıca denetlenir)"""
    h = (host or "").strip().lower().strip("[]").rstrip(".")
    if not h:
        return False
    if _kara.host_yasakli_mi(h)[0]:
        return False
    if h == "localhost" or h.endswith((".localhost", ".local", ".internal", ".lan", ".home")):
        return False
    try:
        bilgiler = socket.getaddrinfo(h, None, proto=socket.IPPROTO_TCP)
    except OSError:
        return False
    if not bilgiler:
        return False
    for bilgi in bilgiler:
        try:
            ip = ipaddress.ip_address(bilgi[4][0])
        except ValueError:
            return False
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved
                or ip.is_unspecified or not ip.is_global):
            return False
    return True


def aday_uret(site, url, eser, yazar, yil, lisans, kullanim, sayfa_url, ozet="", izinli_hostlar=None) -> dict:
    """Collecting aday sözlüğü (toplama._aday ile aynı anahtarlar + izinli_hostlar)."""
    return {"id": hashlib.sha1(str(url).encode("utf-8")).hexdigest()[:12], "eser": _temiz(eser),
            "yazar": _temiz(yazar, 160), "yil": yil, "site": site, "url": url,
            "sayfa_url": sayfa_url or "", "lisans": lisans, "kullanim": kullanim,
            "ozet": _temiz(ozet, 400), "durum": "aday", "not": "",
            "izinli_hostlar": sorted({str(h).lower() for h in (izinli_hostlar or []) if h})}


class _KopruAyarlar:
    """Adaptörlerin `istemci.ayarlar` üzerinden okuduğu alanlar (Collecting köprüsü için ince sarmalayıcı).

    Anahtarlar ortamdan, yoksa runtime/.env'den okunur (toplama_kopru._env_deger).
    """

    @staticmethod
    def eposta_etkin() -> str:
        return (_env_deger("ILETISIM_EPOSTASI") or _env_deger("CROSSREF_MAILTO") or "").strip()

    @property
    def openalex_key(self) -> str:
        return _env_deger("OPENALEX_API_KEY")

    @property
    def s2_key(self) -> str:
        return _env_deger("S2_API_KEY") or _env_deger("SEMANTIC_SCHOLAR_API_KEY")

    @property
    def core_key(self) -> str:
        return _env_deger("CORE_API_KEY")

    @property
    def googlebooks_key(self) -> str:
        return _env_deger("GOOGLE_BOOKS_API_KEY")

    @property
    def ncbi_key(self) -> str:
        return _env_deger("NCBI_API_KEY")


class _GetirIstemci:
    """Kaynak toplama adaptörlerine Collecting'in getir(url) fonksiyonunu json/metin istemcisi gibi sunar.

    Adaptörler `istemci.json/metin(url, headers=…, timeout=…, deneme=…)` çağırır; Collecting'in getir'i
    tek parametreli olabildiğinden kw'lar yok sayılır (tekrar/deneme Collecting'in kaynak düzeyinde yapılır).
    """

    def __init__(self, getir):
        self._getir = getir
        self.ayarlar = _KopruAyarlar()

    def json(self, url, **_kw):
        return json.loads(self._getir(url))

    def metin(self, url, **_kw):
        return self._getir(url)

    @staticmethod
    def _uyku(sn):
        # arXiv gibi ardışık istekler arasında bekleme isteyen adaptörler için (nazik kullanım).
        try:
            time.sleep(max(0.0, min(float(sn or 0), 5.0)))
        except Exception:
            pass


def adaptor_arama(adaptor_sinifi, site: str):
    """kaynak_toplama adaptörünü Collecting `ara(sorgu, getir)` sözleşmesine uyarlar.

    Adaptörün döndürdüğü Kayit'lardan açık (acik=True) ve HTTPS + güvenli hosttaki ilk dosya adayı seçilir
    (PDF > JATS/TEI XML > EPUB > TXT); lisans metni `lisans_coz` ile (etiket, kullanim) çiftine çevrilir.
    Adaptör hatası Collecting'in tek kaynağını düşürür (diğer kaynaklar çalışmaya devam eder).
    """

    def ara(sorgu: str, getir):
        try:
            from kaynak_toplama.kayit import Sorgu
            sonuc = adaptor_sinifi().arama(Sorgu(q=sorgu, limit=yerel.adet()), _GetirIstemci(getir))
        except Exception:
            if yerel.kati():
                raise
            return
        if yerel.kati() and getattr(sonuc, "hata", None) and not sonuc.kayitlar:
            raise RuntimeError(str(sonuc.hata)[:160])
        for k in (sonuc.kayitlar or []):
            try:
                dosyalar = [f for f in (k.dosyalar or []) if f.get("acik") and f.get("url")]
                dosyalar.sort(key=lambda f: _BICIM_SIRA.get(f.get("bicim"), 9))
                secilen = None
                for f in dosyalar:
                    sema, host = _url_parca(f["url"])
                    if sema == "https" and host and host_guvenli_mi(host):
                        secilen = (f["url"], host)
                        break
                if not secilen:
                    continue
                lisans_metni = " ; ".join(str((k.lisans or {}).get(a) or "") for a in ("ifade", "spdx", "url"))
                et, kul = lisans_coz(lisans_metni)
                yield aday_uret(site, secilen[0], k.baslik, "; ".join(k.yazarlar or []), k.yil, et, kul,
                                k.url or secilen[0], k.ozet or "", [secilen[1]])
            except Exception:
                continue

    return ara


# Köprüde ayrı ele alınan adaptörler: OpenAlex (anahtarlı özel ara_openalex), bioRxiv (tarih aralığı),
# HathiTrust (kimlikle arama) ve DOAJ (yukarıdaki özel ara_doaj köprüsü; dinamik listede tekrar etmesin).
# PubMed, OSF, Figshare, DataCite ve Open Library dosya adresini aramada vermez: `toplama_acik` ayrıca bulur.
_KOPRU_DISI = frozenset({"openalex", "biorxiv", "hathitrust", "doaj", "pubmed", "osf", "figshare", "datacite", "openlibrary"})

# Anahtar gerektiren adaptörler: yalnız ilgili ortam değişkeni (ortam ya da runtime/.env) doluysa eklenir.
_ANAHTAR_GEREKEN = {
    "core": ("CORE_API_KEY",),
    "semanticscholar": ("S2_API_KEY", "SEMANTIC_SCHOLAR_API_KEY"),
    "googlebooks": ("GOOGLE_BOOKS_API_KEY",),
}


def _anahtari_var(ad: str) -> bool:
    """Adaptör anahtar istiyorsa ilgili ortam değişkenlerinden biri dolu mu? (anahtarsızlar → True)"""
    gerekli = _ANAHTAR_GEREKEN.get(str(ad or "").lower())
    if not gerekli:
        return True
    return any(bool(_env_deger(degisken)) for degisken in gerekli)


def _ek_adaptor_kaynaklari() -> list[tuple]:
    """CLI motorunun (kaynak_toplama.adaptorler.ADAPTORLER) köprüye uygun tüm adaptörlerini Collecting'e ekler.

    Registry dinamik dolaşılır: CLI'ye eklenen yeni adaptörler (OAPEN/DOAB, Wikisource, Figshare, Dryad, OSF…)
    panelde kendiliğinden gelir. `_KOPRU_DISI` (openalex, biorxiv, hathitrust, doaj) atlanır; anahtar
    gerektirenler (`_ANAHTAR_GEREKEN`: core, semanticscholar, googlebooks) yalnız anahtar varsa eklenir.
    Sıra registry sırasıdır; kaynak adı adaptörün Türkçe adıdır (`ad_tr`).
    """
    try:
        from kaynak_toplama import adaptorler as adp
        registry = getattr(adp, "ADAPTORLER", None) or {}
    except Exception:
        return []
    out = []
    for ad, adaptor in list(registry.items()):
        ad = str(ad or "").lower()
        if not ad or ad in _KOPRU_DISI:
            continue
        if not _anahtari_var(ad):
            continue
        try:
            site = str(getattr(adaptor, "ad_tr", "") or ad)
            aciklama = str(getattr(adaptor, "aciklama", "") or site)
            fn = adaptor_arama(adaptor.__class__, site)
        except Exception:
            continue
        out.append((site, aciklama, fn, (), 0.3))
    return out


# --------------------------------------------------------------------------- DOAJ

def ara_doaj(sorgu: str, getir):
    """DOAJ: hakemli OA dergi makaleleri; PDF bağlantısı olanlar aday olur."""
    try:
        from kaynak_toplama.adaptorler.doaj import DoajAdaptor
        from kaynak_toplama.kayit import Sorgu
        sonuc = DoajAdaptor().arama(Sorgu(q=sorgu, limit=yerel.adet()), _GetirIstemci(getir))
    except Exception:
        if yerel.kati():
            raise
        return
    for k in sonuc.kayitlar or []:
        if k.acik_erisim is not True:
            continue
        secilen = None
        for f in k.dosyalar or []:
            if f.get("bicim") != "pdf" or not f.get("acik") or not f.get("url"):
                continue
            sema, host = _url_parca(f["url"])
            if sema == "https" and host and host_guvenli_mi(host):
                secilen = (f["url"], host)
                break
        if not secilen:
            continue
        et, kul = lisans_coz((k.lisans or {}).get("ifade"))
        yield aday_uret("DOAJ", secilen[0], k.baslik, "; ".join(k.yazarlar or []), k.yil, et, kul,
                        k.url or secilen[0], k.ozet or "", [secilen[1]])


# --------------------------------------------------------------------------- OpenAlex (opsiyonel)

def ara_openalex(sorgu: str, getir):
    """OpenAlex: yalnız OPENALEX_API_KEY varken çalışır; OA PDF adayları üretir."""
    anahtar = _env_deger("OPENALEX_API_KEY")
    if not anahtar:
        return
    params = {"search": sorgu, "per_page": str(yerel.adet()), "filter": "is_oa:true"}
    ep = _env_deger("ILETISIM_EPOSTASI") or _env_deger("CROSSREF_MAILTO")
    if ep:
        params["mailto"] = ep
    url = ("https://api.openalex.org/works?" + urllib.parse.urlencode(params)
           + "&api_key=" + urllib.parse.quote(anahtar, safe=""))
    try:
        data = json.loads(getir(url))
    except Exception:
        if yerel.kati():
            raise
        return
    for w in data.get("results") or []:
        if not isinstance(w, dict):
            continue
        oa = w.get("open_access") or {}
        if oa.get("is_oa") is not True:
            continue
        best = w.get("best_oa_location") or {}
        cu = w.get("content_urls") or {}
        primer = w.get("primary_location") or {}
        secilen = None
        for u in (cu.get("pdf"), best.get("pdf_url")):
            sema, host = _url_parca(u)
            if sema == "https" and host and (host == "content.openalex.org" or host_guvenli_mi(host)):
                secilen = (u, host)
                break
        if not secilen:
            continue
        doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", str(w.get("doi") or "").strip(), flags=re.I)
        sayfa_url = ("https://doi.org/" + doi) if doi else (
            primer.get("landing_page_url") or (w.get("id") if str(w.get("id", "")).startswith("http") else ""))
        et, kul = lisans_coz(best.get("license") or primer.get("license"))
        yazarlar = [((a.get("author") or {}).get("display_name") or "") for a in (w.get("authorships") or [])
                    if isinstance(a, dict)]
        yield aday_uret("OpenAlex", secilen[0], w.get("title") or w.get("display_name") or "",
                        "; ".join(y for y in yazarlar if y), _yil(w.get("publication_year")), et, kul,
                        sayfa_url, "", [secilen[1]])


# --------------------------------------------------------------------------- HuggingFace Papers

def ara_huggingface(sorgu: str, getir):
    """HuggingFace Papers: topluluğun oyladığı güncel arXiv makaleleri; PDF arxiv.org'dan indirilir.

    API: https://huggingface.co/api/papers/search?q=<sorgu>&limit=10 → [{paper: {id: "2401.12345", title, ...}}].
    Kayıt bir arXiv makalesidir; lisansı Collecting, arXiv OAI kaydından okur (sayfa_url .../papers/<id>).
    """
    try:
        data = json.loads(getir("https://huggingface.co/api/papers/search?q="
                                + urllib.parse.quote(sorgu) + f"&limit={yerel.adet()}"))
    except Exception:
        if yerel.kati():
            raise
        return
    if not isinstance(data, list):
        return
    for x in data:
        if not isinstance(x, dict):
            continue
        p = x.get("paper") if isinstance(x.get("paper"), dict) else {}
        kid = str(p.get("id") or "").strip()
        if not re.fullmatch(r"\d{4}\.\d{4,5}", kid):     # arXiv yeni kimlik biçimi (ör. 2301.07969)
            continue
        baslik = p.get("title") or x.get("title") or ""
        if not baslik:
            continue
        yazar = "; ".join(str(a.get("name")) for a in (p.get("authors") or [])
                          if isinstance(a, dict) and a.get("name"))
        yield aday_uret("HuggingFace", f"https://arxiv.org/pdf/{kid}", baslik, yazar,
                        _yil(p.get("publishedAt") or x.get("publishedAt")), "Belirsiz", "belirsiz",
                        f"https://huggingface.co/papers/{kid}", p.get("summary") or x.get("summary") or "",
                        ["arxiv.org"])


# --------------------------------------------------------------------------- kaynak listesi

def kaynaklar() -> list[tuple]:
    """Collecting KAYNAKLAR listesine eklenecek ek kaynak demetleri.

    Sıra: DOAJ + HuggingFace (özel köprü) → CLI motorunun dinamik adaptör listesi (registry sırası;
    anahtar gerektirenler yalnız anahtar varsa) → OPENALEX_API_KEY varsa OpenAlex. Böylece panel
    Collecting, CLI motorunun tüm uygun adaptörlerini tarar (S-4; özel: openalex, biorxiv, hathitrust, doaj).
    """
    out = [("DOAJ", "Hakemli açık erişim dergi makaleleri (PDF)", ara_doaj, (), 0.3),
           ("HuggingFace", "HuggingFace Papers: topluluk oylamalı arXiv makaleleri (PDF)", ara_huggingface, (), 0.3)]
    out += toplama_acik.KAYNAKLAR
    out += _ek_adaptor_kaynaklari()
    if _env_deger("OPENALEX_API_KEY"):
        out.append(("OpenAlex", "Açık erişimli çalışmalar (OpenAlex; API anahtarı)", ara_openalex,
                    ("content.openalex.org",), 0.3))
    return out

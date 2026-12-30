# -*- coding: utf-8 -*-
"""Kanonik kayıt (Kayit) ve sorgu (Sorgu) veri sınıfları + normalizasyon yardımcıları.

JSON anahtarları Türkçe-ASCII'dir (baslik, yazarlar, kosul, durum ...); dış kimlik
adları (doi, pmid, arxiv, isbn ...) standarttır. Ayrıntı: docs/kaynak_toplama.md §Şema.
"""
from __future__ import annotations

import json
import re
import tempfile
import unicodedata
from dataclasses import dataclass, field, fields, asdict
from datetime import datetime
from pathlib import Path
from typing import Any

import kaynak_veri as kv
from .ayarlar import maskele as _url_maskele

KOSUL_DEGERLERI = ("acik", "kisisel", "belirsiz")
TUR_DEGERLERI = ("article", "book", "book_chapter", "preprint", "dataset", "software", "report",
                 "thesis", "standard", "text", "image", "other")
BICIM_DEGERLERI = ("pdf", "xml-jats", "xml-tei", "epub", "txt", "md", "html", "other")

_TUR_ESLEME = {
    "journal-article": "article", "article": "article", "research-article": "article",
    "proceedings-article": "article", "conference-paper": "article", "review": "article",
    "book": "book", "monograph": "book", "edited-book": "book",
    "book-chapter": "book_chapter", "book-part": "book_chapter", "book-section": "book_chapter",
    "posted-content": "preprint", "preprint": "preprint", "working-paper": "preprint",
    "dataset": "dataset", "software": "software", "report": "report", "techreport": "report",
    "dissertation": "thesis", "thesis": "thesis", "standard": "standard",
    "text": "text", "image": "image",
}

_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")


class KayitHatasi(ValueError):
    """Kayıt/şema hatası."""


def simdi_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _fold(s: str) -> str:
    try:
        return kv.tr_katla(str(s or ""))
    except Exception:
        s = str(s or "").replace("İ", "i").replace("I", "i").replace("ı", "i")
        return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def slug_uret(deger: str, en_cok: int = 50) -> str:
    """ASCII küçük harf/rakam/tire slug; ID_DESENI'ne uygun."""
    s = _fold(deger).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    s = re.sub(r"-{2,}", "-", s)[:max(1, int(en_cok))].strip("-")
    if not s or not re.match(r"^[a-z0-9]", s):
        s = ("k" + s) if s else "kayit"
    return s


def kayit_id(baslik: str, yil: int | None = None, en_cok: int = 50) -> str:
    """slug(baslik) + '-' + (yil veya 'tarihsiz'); ID_DESENI'ne uyar (<=64 kar)."""
    s = slug_uret(baslik or "kayit", en_cok)
    y = str(yil) if isinstance(yil, int) and 1000 <= yil <= 2999 else "tarihsiz"
    kimlik = f"{s}-{y}"[:64].rstrip("-")
    return kimlik if kv.ID_DESENI.match(kimlik) else "kayit-" + y


def normalize_doi(deger) -> str | None:
    if not deger:
        return None
    s = str(deger).strip()
    s = re.sub(r"^https?://(dx\.)?doi\.org/", "", s, flags=re.I)
    s = re.sub(r"^doi:\s*", "", s, flags=re.I)
    s = s.strip().strip("<>").rstrip(".,;")
    s = s.lower()
    return s if _DOI_RE.match(s) else None


def normalize_arxiv(deger) -> str | None:
    if not deger:
        return None
    s = str(deger).strip()
    s = re.sub(r"^https?://(export\.)?arxiv\.org/(abs|pdf)/", "", s, flags=re.I)
    s = re.sub(r"^arxiv:\s*", "", s, flags=re.I)
    s = re.sub(r"\.pdf$", "", s, flags=re.I)
    s = s.strip().rstrip("/")
    if not re.match(r"^\d{4}\.\d{4,5}(v\d+)?$", s) and not re.match(r"^[a-z\-]+(\.[A-Z]{2})?/\d{7}(v\d+)?$", s):
        return None
    return s


def arxiv_temel(deger: str | None) -> str | None:
    """Sürüm ekini at (v1, v2...) — sürümler ayrı kayıttır, ilişki kurulur."""
    return re.sub(r"v\d+$", "", deger) if deger else None


def normalize_isbn(deger) -> str | None:
    s = re.sub(r"[^0-9Xx]", "", str(deger or "")).upper()
    if len(s) == 10:
        if not re.match(r"^\d{9}[\dX]$", s):
            return None
        toplam = sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(s))
        if toplam % 11 != 0:
            return None
        govde = "978" + s[:9]
        toplam13 = sum((1 if i % 2 == 0 else 3) * int(c) for i, c in enumerate(govde))
        return govde + str((10 - toplam13 % 10) % 10)
    if len(s) == 13 and re.match(r"^\d{13}$", s):
        toplam = sum((1 if i % 2 == 0 else 3) * int(c) for i, c in enumerate(s[:12]))
        if (10 - toplam % 10) % 10 != int(s[12]):
            return None
        return s
    return None


def normalize_pmid(deger) -> str | None:
    s = re.sub(r"\D", "", str(deger or ""))
    return s or None


def normalize_pmcid(deger) -> str | None:
    m = re.search(r"(\d+)", str(deger or ""))
    return ("PMC" + m.group(1)) if m else None


def yil_bul(deger) -> int | None:
    if deger is None:
        return None
    if isinstance(deger, int):
        return deger if 1000 <= deger <= 2999 else None
    if isinstance(deger, (list, tuple)):
        for x in deger:
            y = yil_bul(x)
            if y:
                return y
        return None
    m = re.search(r"(?<!\d)(1[5-9]\d\d|20\d\d|2100)(?!\d)", str(deger))
    return int(m.group(1)) if m else None


def tur_normalize(deger) -> str | None:
    if deger is None:
        return None
    s = str(deger).strip().lower()
    if not s:
        return None
    if s in _TUR_ESLEME:
        return _TUR_ESLEME[s]
    if any(k in s for k in ("article", "makale", "bildiri", "conference", "proceeding")):
        return "article"
    if "chapter" in s or "bölüm" in s:
        return "book_chapter"
    if "preprint" in s or "ön baskı" in s or "posted" in s:
        return "preprint"
    if "book" in s or "kitap" in s:
        return "book"
    if "dataset" in s or "veri" in s:
        return "dataset"
    if "software" in s or "yazılım" in s:
        return "software"
    if "report" in s or "rapor" in s:
        return "report"
    if "thesis" in s or "tez" in s or "dissertation" in s:
        return "thesis"
    if "standard" in s or "standart" in s:
        return "standard"
    if "text" in s or "metin" in s:
        return "text"
    return "other"


def tr_kucult(s: str) -> str:
    return _fold(s).lower()


def bosluk_sadelestir(s) -> str:
    return " ".join(str(s or "").replace("\u00a0", " ").split())


def kirp(s, n: int) -> str:
    t = bosluk_sadelestir(s)
    return t if len(t) <= n else t[: max(0, n - 1)].rstrip() + "…"


def html_temizle(deger, n: int | None = None) -> str | None:
    """JATS/HTML etiketlerini ve fazla boşlukları temizler; boşsa None."""
    if deger is None:
        return None
    import html as _html
    t = str(deger)
    t = re.sub(r"<(script|style)[^>]*>[\s\S]*?</\1>", " ", t, flags=re.I)
    t = re.sub(r"<br\s*/?>", " ", t, flags=re.I)
    t = re.sub(r"</(p|div|li|h[1-6]|tr|title|jats:p|jats:title|abstract)>", " ", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = _html.unescape(t)
    t = bosluk_sadelestir(t)
    if n:
        t = kirp(t, n)
    return t or None


def lisans_yap(ifade=None, spdx=None, url=None, kaynak=None, **ek) -> dict:
    d = {"ifade": (bosluk_sadelestir(ifade) or None) if ifade else None,
         "spdx": spdx or None, "url": url or None, "kaynak": kaynak or None}
    d.update(ek)
    return d


def guvenli_url(deger) -> str | None:
    if not deger:
        return None
    s = str(deger).strip()
    if re.match(r"^https?://", s, flags=re.I):
        return s
    return None


@dataclass
class Sorgu:
    q: str = ""
    ifadeler: list[str] = field(default_factory=list)
    limit: int = 10
    yil_min: int | None = None
    yil_max: int | None = None
    dil: str | None = None
    turler: list[str] | None = None
    oa_only: bool = False
    min_atif: int | None = None
    timeout_s: int = 25
    eposta: str | None = None
    kaynaklar: list[str] = field(default_factory=list)
    ek: dict = field(default_factory=dict)  # adaptöre özel parametreler (ör. biorxiv tarih aralığı)

    def __post_init__(self):
        self.q = bosluk_sadelestir(self.q)
        if not self.ifadeler and self.q:
            self.ifadeler = [self.q]
        self.ifadeler = [bosluk_sadelestir(x) for x in self.ifadeler if bosluk_sadelestir(x)]
        self.limit = max(1, min(int(self.limit or 10), 200))

    def ifade_listesi(self) -> list[str]:
        return list(dict.fromkeys(self.ifadeler or ([self.q] if self.q else [])))


@dataclass
class Kayit:
    id: str = ""
    baslik: str = ""
    yazarlar: list[str] = field(default_factory=list)
    yil: int | None = None
    tur: str | None = None
    dergi_yayinci: str | None = None
    dil: str | None = None
    ozet: str | None = None
    anahtar_kelimeler: list[str] = field(default_factory=list)
    atif_sayisi: int | None = None
    doi: str | None = None
    dis_kimlikler: dict = field(default_factory=dict)
    url: str | None = None
    url_inis: str | None = None
    acik_erisim: bool | None = None
    acik_erisim_durumu: str | None = None
    lisans: dict = field(default_factory=dict)
    kosul: str | None = None
    hukuki_durum: str | None = None
    kaynaklar: list[str] = field(default_factory=list)
    dosyalar: list[dict] = field(default_factory=list)
    dosya: dict | None = None
    kanit: list[dict] = field(default_factory=list)
    sorgu: str | None = None
    job_id: str | None = None
    getirilme_zamani: str = field(default_factory=simdi_iso)
    notlar: str = ""
    iliskili: list[dict] = field(default_factory=list)
    erisim_ipucu: str | None = None
    durum: str | None = None
    puan: float | None = None

    def __post_init__(self):
        self.baslik = kirp(self.baslik or "", 500) or "(Başlıksız)"
        self.yazarlar = [bosluk_sadelestir(y) for y in (self.yazarlar or []) if bosluk_sadelestir(y)][:50]
        self.anahtar_kelimeler = list(dict.fromkeys(k for k in (bosluk_sadelestir(x) for x in (self.anahtar_kelimeler or [])) if k))[:30]
        self.ozet = kirp(self.ozet, 4000) if self.ozet else None
        self.notlar = kirp(self.notlar, 1000) if self.notlar else ""
        self.doi = normalize_doi(self.doi) if self.doi else None
        self.kaynaklar = list(dict.fromkeys(self.kaynaklar or []))
        if not isinstance(self.dis_kimlikler, dict):
            self.dis_kimlikler = {}
        if not isinstance(self.lisans, dict):
            self.lisans = {}
        # Sır içeren sorgu parametreleri (api_key, key, token...) kayıt alanlarında asla saklanmaz.
        if isinstance(self.url, str) and self.url:
            self.url = _url_maskele(self.url)
        if isinstance(self.url_inis, str) and self.url_inis:
            self.url_inis = _url_maskele(self.url_inis)
        for f in self.dosyalar or []:
            if isinstance(f, dict) and isinstance(f.get("url"), str):
                f["url"] = _url_maskele(f["url"])

    # ---- dosya adayları
    def dosya_ekle(self, url, bicim="pdf", acik=True, saglayici=None, boyut=None, auth=None):
        u = guvenli_url(url)
        if not u:
            return
        u = _url_maskele(u)
        bicim = bicim if bicim in BICIM_DEGERLERI else "other"
        for f in self.dosyalar:
            if f.get("url") == u and f.get("bicim") == bicim:
                return
        self.dosyalar.append({"url": u, "bicim": bicim, "saglayici": saglayici, "acik": bool(acik),
                              "boyut": boyut if isinstance(boyut, int) else None, "auth": auth, "dogrulandi": False})

    def kanit_ekle(self, alan, deger, kaynak, url=None):
        if len(self.kanit) >= 30:
            return
        if deger in (None, "", [], {}):
            return
        self.kanit.append({"alan": alan, "deger": deger if not isinstance(deger, list) else list(deger)[:5],
                           "kaynak": kaynak, "url": url})

    def kopya(self) -> "Kayit":
        return Kayit.from_dict(asdict(self))

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Kayit":
        gecerli = {f.name for f in fields(cls)}
        veri = {k: v for k, v in (d or {}).items() if k in gecerli}
        return cls(**veri)


# --------------------------------------------------------------------------- G/Ç

def _yaz_atomik(yol: Path, metin: str) -> None:
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    fd, gec = tempfile.mkstemp(prefix=yol.name + ".", suffix=".tmp", dir=str(yol.parent))
    try:
        with open(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(metin)
        try:
            kv.replace_dayanikli(gec, yol)
        except Exception:
            os_replace(gec, yol)
    except BaseException:
        try:
            Path(gec).unlink()
        except OSError:
            pass
        raise


def os_replace(kaynak, hedef):
    import os
    os.replace(str(kaynak), str(hedef))


def jsonl_yaz(yol: Path, kayitlar: list[Kayit]) -> None:
    satirlar = []
    for k in kayitlar:
        d = k.to_dict() if isinstance(k, Kayit) else k
        satirlar.append(json.dumps(d, ensure_ascii=False))
    _yaz_atomik(Path(yol), "\n".join(satirlar) + ("\n" if satirlar else ""))


def jsonl_oku(yol: Path) -> list[Kayit]:
    out: list[Kayit] = []
    p = Path(yol)
    if not p.is_file():
        return out
    for satir in p.read_text(encoding="utf-8").split("\n"):      # splitlines metin içi U+2028'de de böler
        satir = satir.strip()
        if not satir:
            continue
        try:
            d = json.loads(satir)
        except ValueError:
            continue
        if isinstance(d, dict):
            out.append(Kayit.from_dict(d))
    return out


def json_yaz(yol: Path, veri: Any) -> None:
    _yaz_atomik(Path(yol), json.dumps(veri, ensure_ascii=False, indent=1) + "\n")


def json_oku(yol: Path, varsayilan=None):
    try:
        return json.loads(Path(yol).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return varsayilan

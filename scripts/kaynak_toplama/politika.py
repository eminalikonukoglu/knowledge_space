# -*- coding: utf-8 -*-
"""Lisans / koşul politikası (plan §7; D27 "lisans bilgi amaçlı").

L1–L14 karar tablosunun kod karşılığı (etiketler bilgi amaçlıdır):
- CC0 / kamu malı / ABD hükümet eseri → acik
- CC BY, CC BY-SA → acik; CC BY-NC, CC BY-NC-SA → acik (ticari_izni=False)
- CC BY-ND, CC BY-NC-ND → belirsiz (lisans_kisitli)
- arXiv dağıtım lisansı → acik
- Lisanssız serbest PDF / bronze OA → kisisel (acik_erisim_lisanssiz)
- Ön izleme / ödünç / abonelik / bilinmiyor → belirsiz
- Gölge/korsan alan adı (kara liste) → politika_disi (tek engel: asla inmez, istek atılmaz)

D27 (29 Ara 2026): lisans/koşul alanları yalnız rapor ve arayüz etiketidir; hiçbir aşamada
indirme/işleme/paket/cevap engeli değildir. `_indirme_nedeni(kayit, kisisel_dahil=True)` yalnız
`politika_disi` kaydı engeller. Eski "yalnız açık lisans iner" davranışı `kisisel_dahil=False`
(`--yalniz-acik`) ile isteğe bağlı korunur.
"""
from __future__ import annotations

import re
from copy import deepcopy

from . import kara_liste
from .kayit import Kayit, KOSUL_DEGERLERI, simdi_iso, guvenli_url

HUKUKI_DURUMLAR = ("acik_erisim", "kamu_mali", "acik_erisim_lisanssiz", "telifli_serbest_erisim",
                   "lisans_kisitli", "onizleme", "odunc_kisitli", "abonelik_gerekli", "bilinmiyor",
                   "politika_disi", "reddedildi")

_INMESIZ_HUKUKI = {"lisans_kisitli", "onizleme", "odunc_kisitli", "abonelik_gerekli", "bilinmiyor",
                   "politika_disi", "reddedildi"}

_PD_RE = re.compile(r"(publicdomain/(zero|mark)|creativecommons\.org/publicdomain|\bcc0\b|cc[-_ ]?zero|cc[-_ ]?0\b|"
                    r"public\s+domain|kamu\s+mal[ıi]|\bpdm\b)", re.I)
_CC_RE = re.compile(r"(?:licenses/|cc[\s_-]*)(by(?:[\s_-]*(?:nc|nd|sa)){0,3})\b"
                    r"(?:[\s_/.-]*v?(\.?\d\.\d))?", re.I)

# SPDX/OSI açık lisansları (CC/PD dışında): MIT, Apache-2.0, BSD, MPL-2.0, OGL-3.0, Etalab-2.0, GPL ailesi.
# Bu lisanslar "acik" sayılır (paylaşılabilir; atıf gerekli). Yalnız lisans alanı metnine uygulanır.
_SPDX_RELER = [
    ("MIT", re.compile(r"(?<![a-z0-9])(?:mit(?![a-z0-9])|expat)(?![a-z0-9])", re.I)),
    ("Apache-2.0", re.compile(r"(?<![a-z0-9])apache(?:[\s_-]*(?:license|licence|lisans))?(?:[\s_,/.-]*(?:v(?:ersion)?[\s_-]*)?2(?:\.0)?)?(?![a-z0-9])", re.I)),
    ("MPL-2.0", re.compile(r"(?<![a-z0-9])(?:mpl[\s_-]?2(?:\.0)?|mozilla\s+public\s+licen[cs]e)(?![a-z0-9])", re.I)),
    ("OGL-3.0", re.compile(r"(?<![a-z0-9])(?:ogl[\s_-]?(?:v)?3(?:\.0)?|open\s+government\s+licen[cs]e)(?![a-z0-9])", re.I)),
    ("Etalab-2.0", re.compile(r"(?<![a-z0-9])etalab(?![a-z0-9])", re.I)),
    ("AGPL-3.0", re.compile(r"(?<![a-z0-9])(?:agpl[\s_-]?(?:v)?3(?:\.0)?|gnu\s+affero\s+general\s+public\s+licen[cs]e)(?![a-z0-9])", re.I)),
    ("LGPL-3.0", re.compile(r"(?<![a-z0-9])(?:lgpl[\s_-]?(?:v)?3(?:\.0)?|gnu\s+lesser\s+general\s+public\s+licen[cs]e)(?![a-z0-9])", re.I)),
    ("GPL-3.0", re.compile(r"(?<![a-z0-9])(?:gpl[\s_-]?(?:v)?3(?:\.0)?|gnu\s+general\s+public\s+licen[cs]e)(?![a-z0-9])", re.I)),
]
_BSD_RE = re.compile(r"(?<![a-z0-9])bsd(?:[\s_-]*(?:licen[cs]e))?(?:[\s_-]*([23])[\s_-]*(?:clause)?|[\s_-]*([23])[\s_-]*clause)?(?![a-z0-9])", re.I)


def _cc_coz(govde: str, surum: str | None = None) -> dict | None:
    parcalar = [p for p in re.split(r"[^a-z]+", govde.lower()) if p]
    if not parcalar or parcalar[0] != "by":
        return None
    izinli = {"by", "nc", "nd", "sa"}
    if any(p not in izinli for p in parcalar):
        return None
    tur = "-".join(parcalar)
    nc = "nc" in parcalar
    nd = "nd" in parcalar
    sa = "sa" in parcalar
    if nc and sa and nd:
        return None
    spdx = "CC-" + "-".join(p.upper() for p in parcalar)
    ifade = ("CC BY" + ("-NC" if nc else "") + ("-SA" if sa else "") + ("-ND" if nd else "")).strip()
    s = (surum or "").lstrip(".").strip()
    s = s if re.fullmatch(r"\d\.\d", s) else "4.0"
    return {"tur": "cc", "spdx": f"{spdx}-{s}", "ifade": ifade, "nc": nc, "nd": nd, "sa": sa}


def lisans_analizleri(metin: str) -> list[dict]:
    """Metindeki tüm farklı lisans türlerini döndürür (çakışma tespiti için)."""
    s = str(metin or "")
    out: dict[str, dict] = {}
    if _PD_RE.search(s):
        zero = bool(re.search(r"publicdomain/zero|\bcc0\b|cc[-_ ]?zero|cc[-_ ]?0\b", s, re.I))
        d = {"tur": "pd", "spdx": "CC0-1.0" if zero else "PDM-1.0",
             "ifade": "CC0 1.0" if zero else "Kamu malı (Public Domain)", "nc": False, "nd": False, "sa": False}
        out[d["spdx"]] = d
    for m in _CC_RE.finditer(s):
        d = _cc_coz(m.group(1), m.group(2))
        if d:
            out[d["spdx"]] = d
    # SPDX/OSI ailesi (CC/PD ile çakışırsa çakışma olarak kalır: ikisi de listelenir)
    for spdx, rx in _SPDX_RELER:
        if rx.search(s):
            out.setdefault(spdx, {"tur": "spdx", "spdx": spdx, "ifade": spdx, "nc": False, "nd": False, "sa": False})
    mb = _BSD_RE.search(s)
    if mb:
        no = mb.group(1) or mb.group(2)
        spdx = f"BSD-{no}-Clause" if no in ("2", "3") else "BSD"
        out.setdefault(spdx, {"tur": "spdx", "spdx": spdx, "ifade": spdx, "nc": False, "nd": False, "sa": False})
    return list(out.values())


def _yalniz_bir_lisans(kayit: Kayit) -> dict | None:
    """Kaydın lisans alanlarından tek ve tutarlı lisans çıkarır; çakışmada None."""
    parca = []
    for k in ("ifade", "spdx", "url"):
        v = kayit.lisans.get(k)
        if v:
            parca.append(str(v))
    metin = " ; ".join(parca)
    analizler = lisans_analizleri(metin)
    if kayit.lisans.get("cakisma") or kayit.lisans.get("kaynak") == "coklu":
        return {"cakisma": True, "analizler": analizler}
    if len(analizler) == 1:
        return analizler[0]
    if len(analizler) > 1:
        return {"cakisma": True, "analizler": analizler}
    # lisans alanı boş ama metin ifadesi özel olabilir
    return None


def _lisans_uygula(kayit: Kayit, analiz: dict) -> None:
    """L1–L5 kurallarını uygular."""
    mevcut = dict(kayit.lisans or {})
    url = mevcut.get("url")
    kaynak = mevcut.get("kaynak")
    if analiz["tur"] == "spdx":
        # MIT / Apache-2.0 / BSD / MPL-2.0 / OGL-3.0 / Etalab-2.0 / GPL ailesi: OSI/SPDX açık lisans → acik
        mevcut.update({"ifade": analiz["ifade"], "spdx": analiz["spdx"], "url": url, "kaynak": kaynak,
                       "ticari_izni": True, "turev_izni": True, "atif_gerekli": True})
        kayit.lisans = mevcut
        kayit.kosul = "acik"
        kayit.hukuki_durum = "acik_erisim"
        return
    if analiz["tur"] == "pd":
        mevcut.update({"ifade": analiz["ifade"], "spdx": analiz["spdx"], "url": url, "kaynak": kaynak,
                       "ticari_izni": True, "turev_izni": True, "atif_gerekli": False})
        kayit.lisans = mevcut
        kayit.kosul = "acik"
        kayit.hukuki_durum = "kamu_mali"
        return
    if analiz.get("nd"):
        # L5: türev kısıtı (ND) — KOVAN'ın Markdown/özet türevi nedeniyle insan onayı gerekir
        mevcut.update({"ifade": analiz["ifade"], "spdx": analiz["spdx"], "url": url, "kaynak": kaynak,
                       "ticari_izni": not analiz.get("nc"), "turev_izni": False, "atif_gerekli": True})
        kayit.lisans = mevcut
        kayit.kosul = "belirsiz"
        kayit.hukuki_durum = "lisans_kisitli"
        return
    mevcut.update({"ifade": analiz["ifade"], "spdx": analiz["spdx"], "url": url, "kaynak": kaynak,
                   "ticari_izni": not analiz.get("nc"), "turev_izni": True, "atif_gerekli": True})
    kayit.lisans = mevcut
    kayit.kosul = "acik"
    kayit.hukuki_durum = "acik_erisim"


def _lisans_bayraklari(mevcut: dict, ticari=None, turev=None, atif=None) -> dict:
    d = dict(mevcut or {})
    d.setdefault("ticari_izni", ticari)
    d.setdefault("turev_izni", turev)
    d.setdefault("atif_gerekli", atif)
    return d


def _url_listesi(kayit: Kayit) -> list[str]:
    urls = [kayit.url, kayit.url_inis]
    urls += [f.get("url") for f in (kayit.dosyalar or [])]
    return [u for u in urls if u]


def yasak_url_var_mi(kayit: Kayit, ek_yol=None) -> str | None:
    """Kayıttaki herhangi bir URL kara listedeyse eşleşen deseni döndürür."""
    for u in _url_listesi(kayit):
        yasak, desen = kara_liste.url_yasakli_mi(u, ek_yol)
        if yasak:
            return desen
    return None


def siniflandir(kayit: Kayit, ek_kara_liste=None) -> Kayit:
    """Kaydı L1–L14 kurallarına göre sınıflandırır (yerinde değiştirir ve döndürür)."""
    # Kara liste her şeyden önce gelir.
    desen = yasak_url_var_mi(kayit, ek_kara_liste)
    if desen:
        kayit.kosul = "belirsiz"
        kayit.hukuki_durum = "politika_disi"
        l = dict(kayit.lisans or {})
        l["politika_disi_desen"] = desen
        kayit.lisans = l
        return kayit

    # İnsan onayı verilmiş kaydı yeniden sınıflandırma (onayı ezme).
    if isinstance(kayit.lisans, dict) and isinstance(kayit.lisans.get("onay"), dict):
        return kayit

    analiz = _yalniz_bir_lisans(kayit)
    if analiz and analiz.get("cakisma"):
        l = dict(kayit.lisans or {})
        l["cakisma"] = True
        l["ifade"] = "çoklu: " + "; ".join(a["ifade"] for a in analiz["analizler"])
        l.setdefault("ticari_izni", None)
        l.setdefault("turev_izni", None)
        l.setdefault("atif_gerekli", None)
        kayit.lisans = l
        kayit.kosul = "belirsiz"
        kayit.hukuki_durum = "lisans_kisitli"
        if "lisans çelişkisi" not in (kayit.notlar or ""):
            kayit.notlar = ((kayit.notlar + " · ") if kayit.notlar else "") + "lisans çelişkisi: insan onayı gerekir"
        return kayit

    if analiz:
        _lisans_uygula(kayit, analiz)
        return kayit

    ipucu = (kayit.erisim_ipucu or "").strip().lower()
    kaynaklar = set(kayit.kaynaklar or [])
    mevcut = dict(kayit.lisans or {})

    if ipucu in ("hukumet", "gov_public", "abd_hukumet"):
        mevcut.update({"ifade": mevcut.get("ifade") or "ABD hükümet eseri (kamu kullanımı)", "spdx": None,
                       "ticari_izni": True, "turev_izni": True, "atif_gerekli": False})
        kayit.lisans = mevcut
        kayit.kosul, kayit.hukuki_durum = "acik", "kamu_mali"
        return kayit

    if ipucu in ("kamu_mali", "public_domain"):
        mevcut.update({"ifade": mevcut.get("ifade") or "Kamu malı", "spdx": mevcut.get("spdx") or "PDM-1.0",
                       "ticari_izni": True, "turev_izni": True, "atif_gerekli": False})
        kayit.lisans = mevcut
        kayit.kosul, kayit.hukuki_durum = "acik", "kamu_mali"
        return kayit

    if ipucu == "arxiv" or ("arxiv" in kaynaklar and kayit.acik_erisim is True):
        mevcut.update({"ifade": mevcut.get("ifade") or "arXiv non-exclusive license", "url": mevcut.get("url"),
                       "kaynak": mevcut.get("kaynak") or "arxiv", "ticari_izni": None, "turev_izni": None,
                       "atif_gerekli": True})
        kayit.lisans = mevcut
        kayit.kosul, kayit.hukuki_durum = "acik", "acik_erisim"
        return kayit

    if ipucu in ("odunc", "borrowable", "odunc_kisitli"):
        kayit.lisans = _lisans_bayraklari(mevcut, None, None, None)
        kayit.kosul, kayit.hukuki_durum = "belirsiz", "odunc_kisitli"
        return kayit

    if ipucu in ("onizleme", "preview"):
        kayit.lisans = _lisans_bayraklari(mevcut, None, None, None)
        kayit.kosul, kayit.hukuki_durum = "belirsiz", "onizleme"
        return kayit

    if ipucu in ("abonelik", "subscription", "kapali") or kayit.acik_erisim is False:
        kayit.lisans = _lisans_bayraklari(mevcut, None, None, None)
        kayit.kosul, kayit.hukuki_durum = "belirsiz", "abonelik_gerekli"
        return kayit

    if ipucu in ("bronze",) or kayit.acik_erisim_durumu == "bronze":
        mevcut = _lisans_bayraklari(mevcut, None, None, True)
        mevcut.setdefault("ifade", None)
        kayit.lisans = mevcut
        kayit.kosul, kayit.hukuki_durum = "kisisel", "acik_erisim_lisanssiz"
        return kayit

    if ipucu in ("lisanssiz_serbest", "serbest", "kisisel"):
        kayit.lisans = _lisans_bayraklari(mevcut, None, None, True)
        kayit.kosul, kayit.hukuki_durum = "kisisel", "telifli_serbest_erisim"
        return kayit

    if kayit.acik_erisim is True:
        mevcut = _lisans_bayraklari(mevcut, None, None, True)
        kayit.lisans = mevcut
        kayit.kosul, kayit.hukuki_durum = "kisisel", "acik_erisim_lisanssiz"
        return kayit

    kayit.lisans = _lisans_bayraklari(mevcut, None, None, None)
    kayit.kosul, kayit.hukuki_durum = "belirsiz", "bilinmiyor"
    return kayit


def _indirme_nedeni(kayit: Kayit, kisisel_dahil: bool = True) -> str | None:
    """İndirme engeli nedeni (None = iner).

    Varsayılan (kisisel_dahil=True, D27): yalnız `politika_disi` (kara liste) engeldir;
    lisans/koşul etiketi (belirsiz/kisisel/bilinmiyor/abonelik...) indirmeyi engellemez.
    kisisel_dahil=False (--yalniz-acik): eski davranış — yalnız acik iner, kisisel → "yalniz-acik",
    belirsiz → eski neden tablosu.
    """
    if kayit.hukuki_durum == "politika_disi":
        return "politika-disi-alan-adi"
    if kisisel_dahil:
        return None
    if kayit.kosul == "acik" and kayit.hukuki_durum in ("acik_erisim", "kamu_mali"):
        return None
    if kayit.kosul == "kisisel":
        return "yalniz-acik"
    if kayit.kosul == "belirsiz":
        return {"lisans_kisitli": "lisans-kisitli", "abonelik_gerekli": "abonelik", "odunc_kisitli": "odunc",
                "onizleme": "onizleme", "reddedildi": "reddedildi"}.get(kayit.hukuki_durum or "", "lisans-bilinmiyor")
    return "lisans-bilinmiyor"


def indirilebilir_mi(kayit: Kayit, kisisel_dahil: bool = True) -> tuple[bool, str | None]:
    """(indirilebilir mi, red nedeni). Varsayılan: yalnız kara liste (politika_disi) engel."""
    neden = _indirme_nedeni(kayit, kisisel_dahil)
    return (neden is None), neden


def paylasim_uygun(kayit: Kayit) -> bool:
    """Paylaşım uygunluğu (D27): yalnız politika_disi değilse True (lisans etikettir)."""
    return kayit.hukuki_durum != "politika_disi"


def graf_llm_uygun(kayit: Kayit) -> bool:
    """Graf/LLM uygunluğu (D27): yalnız politika_disi değilse True."""
    return kayit.hukuki_durum != "politika_disi"


def onay_uygula(kayit: Kayit, yeni_kosul: str, not_: str, kanit_url: str | None = None,
                ek_kara_liste=None) -> Kayit:
    """İnsan onayı: belirsiz → kisisel | acik | reddet. Kaydın kopyasını döndürür.

    D27: `acik` onayında kanıt URL'si artık zorunlu değildir (lisans etiket bilgisidir); verilirse
    http(s) olmalı ve kara listede olmamalıdır. `onay` alanı her durumda yazılır.
    """
    yeni = (yeni_kosul or "").strip().lower()
    if yeni not in ("kisisel", "acik", "reddet"):
        raise ValueError("kosul kisisel|acik|reddet olmalı")
    gerekce = " ".join(str(not_ or "").split())
    if not gerekce:
        raise ValueError("onay için gerekçe (not) zorunlu")
    y = deepcopy(kayit)
    if y.hukuki_durum == "politika_disi":
        raise ValueError("politika dışı kayıt onaylanamaz")
    if yeni == "acik":
        kanit = None
        if kanit_url:
            kanit = guvenli_url(kanit_url)
            if not kanit:
                raise ValueError("kanıt URL'si http(s) olmalı")
            if kara_liste.url_yasakli_mi(kanit, ek_kara_liste)[0]:
                raise ValueError("kanıt URL'si kara listede")
        y.kosul = "acik"
        y.hukuki_durum = "acik_erisim"
    elif yeni == "kisisel":
        y.kosul = "kisisel"
        if y.hukuki_durum in ("bilinmiyor", "acik_erisim_lisanssiz", "onizleme", "odunc_kisitli",
                              "lisans_kisitli", "abonelik_gerekli", None):
            y.hukuki_durum = "telifli_serbest_erisim"
    else:
        y.kosul = "belirsiz"
        y.hukuki_durum = "reddedildi"
    l = dict(y.lisans or {})
    l["onay"] = {"kosul": yeni, "not": gerekce, "kanit_url": (guvenli_url(kanit_url) if yeni == "acik" else None),
                 "zaman": simdi_iso()}
    y.lisans = l
    return y


def politika_ozeti(kayit: Kayit, kisisel_dahil: bool = True) -> dict:
    ind, neden = indirilebilir_mi(kayit, kisisel_dahil)
    return {"kosul": kayit.kosul, "hukuki_durum": kayit.hukuki_durum, "indirilebilir": ind, "neden": neden,
            "paylasim": paylasim_uygun(kayit), "graf_llm": graf_llm_uygun(kayit)}

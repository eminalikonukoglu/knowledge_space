# -*- coding: utf-8 -*-
"""Tekilleştirme, birleştirme, sürüm ilişkisi ve deterministik sıralama (plan §5.2, §6).

Kurallar:
- Sert kimlikler (DOI, arXiv sürüm kimliği, PMID, PMCID, ISBN) aynıysa kayıtlar birleşir.
- Başlık benzerliği: Jaccard ≥ 0.92 ve |yıl farkı| ≤ 1 (biri yoksa Jaccard ≥ 0.96).
- Farklı DOI'li preprint/yayın sürümleri BİRLEŞMEZ; iliskili[] ile bağlanır.
- Birleştirmede: kaynaklar birleşim, en uzun özet, atıf max, OA true baskın, dosyalar birleşim,
  lisanslarda çelişki → "çoklu: ..." (politika belirsiz yapar).
"""
from __future__ import annotations

import math
import re
from datetime import datetime

import kaynak_veri as kv
from . import politika
from .kayit import Kayit, Sorgu, kayit_id, arxiv_temel, lisans_yap, tr_kucult

# Kitap/veri kimlikleri: birleştirmede liste olarak birleştirilir; _sert_anahtarlar'da sert anahtar sayılır.
_KITAP_KIMLIKLERI = ("gutenberg", "googlebooks", "openlibrary", "ia", "hathitrust", "oclc", "lccn", "htid")
_LISTE_ALANLAR = ("isbn", "issn") + _KITAP_KIMLIKLERI


def _deger_listesi(v) -> list:
    if v in (None, ""):
        return []
    if isinstance(v, (list, tuple, set)):
        return [x for x in v if x not in (None, "")]
    return [v]


def norm_baslik(b: str) -> str:
    return " ".join(kv.norm_tokenler(b or ""))


def baslik_jaccard(a: str, b: str) -> float:
    return kv.jaccard(kv.kelime_kumesi(a or ""), kv.kelime_kumesi(b or ""))


def _sert_anahtarlar(k: Kayit) -> list[str]:
    out = []
    if k.doi:
        out.append("doi:" + k.doi)
    d = k.dis_kimlikler or {}
    if d.get("arxiv"):
        out.append("arxiv:" + str(d["arxiv"]))
    if d.get("pmid"):
        out.append("pmid:" + str(d["pmid"]))
    if d.get("pmcid"):
        out.append("pmcid:" + str(d["pmcid"]))
    for x in (d.get("isbn") or [])[:5]:
        out.append("isbn:" + str(x))
    # Kitap/veri kimlikleri: aynı Gutenberg/Google Books/IA/Open Library/HathiTrust/OCLC/LCCN/HTID → aynı eser.
    for alan in _KITAP_KIMLIKLERI:
        for x in _deger_listesi(d.get(alan))[:5]:
            out.append(f"{alan}:{x}")
    return out


def _kimlik_anahtarlari(k: Kayit) -> set[str]:
    """Sıralama/alaka eşlemesi için kimlik anahtarları (başlık dahil)."""
    out = set(_sert_anahtarlar(k))
    nb = norm_baslik(k.baslik)
    if nb:
        out.add("baslik:" + nb + "|" + str(k.yil))
        out.add("baslik:" + nb)
    return out


def _tanimlayici_var(k: Kayit) -> bool:
    d = k.dis_kimlikler or {}
    if k.doi or d.get("arxiv") or d.get("pmid") or d.get("pmcid") or d.get("isbn"):
        return True
    return any(_deger_listesi(d.get(alan)) for alan in _KITAP_KIMLIKLERI)


def _baslik_benzer(a: Kayit, b: Kayit) -> float:
    return baslik_jaccard(a.baslik, b.baslik)


def _yil_uygun(a: Kayit, b: Kayit, j: float) -> bool:
    if a.yil is None or b.yil is None:
        return j >= 0.96
    return abs(int(a.yil) - int(b.yil)) <= 1


def _dis_kimlik_birlestir(a: dict, b: dict) -> dict:
    out = dict(a or {})
    for k, v in (b or {}).items():
        if v in (None, "", []):
            continue
        if k in _LISTE_ALANLAR:
            mevcut = _deger_listesi(out.get(k))
            for x in _deger_listesi(v):
                if x not in mevcut:
                    mevcut.append(x)
            out[k] = mevcut
        elif out.get(k) in (None, "", []):
            out[k] = v
    return out


def _lisans_birlestir(kayitlar: list[Kayit]) -> dict:
    """Kayıtların lisanslarını birleştirir.

    - Tek ve tutarlı lisans → ilk dolu alanlar + normalize ifade/spdx.
    - Farklı lisanslar veya biri tanınan biri tanınmayan ("all rights reserved" gibi) → "çoklu: ..." + cakisma.
    """
    parca: list[str] = []
    taninan: list[dict] = []
    taninmayan: list[str] = []
    for k in kayitlar:
        l = k.lisans or {}
        metin = " ; ".join(str(l[alan]) for alan in ("ifade", "spdx", "url") if l.get(alan)).strip()
        if not metin:
            continue
        parca.append(metin)
        analizler = politika.lisans_analizleri(metin)
        if analizler:
            for a in analizler:
                if all(a["spdx"] != x["spdx"] for x in taninan):
                    taninan.append(a)
        elif metin not in taninmayan:
            taninmayan.append(metin)
    if not parca:
        return {}
    if len(taninan) > 1 or (taninan and taninmayan):
        ifadeler = [a["ifade"] for a in taninan] + taninmayan
        return lisans_yap(ifade="çoklu: " + "; ".join(ifadeler), kaynak="coklu", cakisma=True)
    temel = dict(kayitlar[0].lisans or {})
    for k in kayitlar[1:]:
        for alan, deger in (k.lisans or {}).items():
            if alan in ("ticari_izni", "turev_izni", "atif_gerekli", "onay", "upw"):
                continue
            if temel.get(alan) in (None, "") and deger not in (None, ""):
                temel[alan] = deger
    if len(taninan) == 1:
        a = taninan[0]
        temel["ifade"] = a["ifade"]
        temel["spdx"] = a["spdx"]
    for k in kayitlar:
        if (k.lisans or {}).get("cakisma"):
            temel["cakisma"] = True
    return temel


def birlestir(kayitlar: list[Kayit]) -> Kayit:
    """Aynı esere ait kayıtları tek Kayit'ta birleştirir."""
    if not kayitlar:
        raise ValueError("boş küme")
    temel = kayitlar[0].kopya()
    for other in kayitlar[1:]:
        for s in other.kaynaklar or []:
            if s and s not in temel.kaynaklar:
                temel.kaynaklar.append(s)
        if other.ozet and (not temel.ozet or len(other.ozet) > len(temel.ozet)):
            temel.ozet = other.ozet
        if (not temel.yazarlar) and other.yazarlar:
            temel.yazarlar = list(other.yazarlar)
        for alan in ("yil", "tur", "dergi_yayinci", "dil", "doi", "url", "url_inis", "acik_erisim_durumu",
                     "erisim_ipucu", "sorgu", "job_id"):
            if temel.__dict__.get(alan) in (None, "") and other.__dict__.get(alan) not in (None, ""):
                temel.__dict__[alan] = other.__dict__.get(alan)
        if temel.atif_sayisi is None:
            temel.atif_sayisi = other.atif_sayisi
        elif other.atif_sayisi is not None:
            temel.atif_sayisi = max(int(temel.atif_sayisi), int(other.atif_sayisi))
        # OA: true baskın; hepsi false ise false; aksi None
        if other.acik_erisim is True:
            temel.acik_erisim = True
        elif temel.acik_erisim is None and other.acik_erisim is False:
            temel.acik_erisim = False
        temel.dis_kimlikler = _dis_kimlik_birlestir(temel.dis_kimlikler, other.dis_kimlikler)
        for kw in other.anahtar_kelimeler or []:
            if kw not in temel.anahtar_kelimeler and len(temel.anahtar_kelimeler) < 30:
                temel.anahtar_kelimeler.append(kw)
        for f in other.dosyalar or []:
            temel.dosya_ekle(f.get("url"), f.get("bicim"), bool(f.get("acik")), f.get("saglayici"),
                             f.get("boyut"), auth=f.get("auth"))
        for kan in other.kanit or []:
            if len(temel.kanit) < 30 and kan not in temel.kanit:
                temel.kanit.append(kan)
        if other.notlar and other.notlar not in (temel.notlar or ""):
            temel.notlar = ((temel.notlar + " · ") if temel.notlar else "") + other.notlar
        for il in other.iliskili or []:
            if il not in temel.iliskili:
                temel.iliskili.append(il)
        if temel.durum is None and other.durum:
            temel.durum = other.durum
    temel.lisans = _lisans_birlestir(kayitlar)
    return temel


def _id_ata(kayitlar: list[Kayit]) -> None:
    kullanilan: set[str] = set()
    for k in kayitlar:
        kok = kayit_id(k.baslik, k.yil)
        aday, n = kok, 2
        while aday in kullanilan:
            son = f"-{n}"
            aday = kok[:64 - len(son)].rstrip("-") + son
            n += 1
        kullanilan.add(aday)
        k.id = aday


def _iliskilendir(kayitlar: list[Kayit]) -> None:
    """Ayrı kalan ama aynı eserin sürümü/benzeri olan kayıtları iliskili[] ile bağlar."""
    n = len(kayitlar)
    for i in range(n):
        a = kayitlar[i]
        da = a.dis_kimlikler or {}
        for j in range(i + 1, n):
            b = kayitlar[j]
            db = b.dis_kimlikler or {}
            a_arxiv, b_arxiv = arxiv_temel(da.get("arxiv")), arxiv_temel(db.get("arxiv"))
            ayni_arxiv = bool(a_arxiv and b_arxiv and a_arxiv == b_arxiv)
            if not ayni_arxiv:
                jac = _baslik_benzer(a, b)
                if not (jac >= 0.92 and _yil_uygun(a, b, jac)):
                    continue
            # aynı DOI varsa zaten birleşmiş olmalıydı; farklı DOI veya biri DOI'siz → ilişki
            a_pre = a.tur == "preprint" or bool(da.get("arxiv"))
            b_pre = b.tur == "preprint" or bool(db.get("arxiv"))
            if ayni_arxiv and da.get("arxiv") != db.get("arxiv"):
                tur_a, tur_b = "yeni-surum", "onceki-surum"
            elif a_pre and not b_pre:
                tur_a, tur_b = "preprint-of", "published-version-of"
            elif b_pre and not a_pre:
                tur_a, tur_b = "published-version-of", "preprint-of"
            else:
                tur_a = tur_b = "benzer-baslik"
            if {"tur": tur_a, "id": b.id} not in a.iliskili:
                a.iliskili.append({"tur": tur_a, "id": b.id})
            if {"tur": tur_b, "id": a.id} not in b.iliskili:
                b.iliskili.append({"tur": tur_b, "id": a.id})


def tekillestir(kayitlar: list[Kayit]) -> list[Kayit]:
    """Kayıtları tekilleştirir; özgün sırayı korur (kopyalar üzerinde çalışır)."""
    ham = [k.kopya() for k in (kayitlar or []) if isinstance(k, Kayit) and (k.baslik or "").strip()]
    n = len(ham)
    if n == 0:
        return []
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i: int, j: int) -> None:
        ri, rj = find(i), find(j)
        if ri != rj:
            if ri < rj:
                parent[rj] = ri
            else:
                parent[ri] = rj

    # 1) sert kimlikler
    anahtar_indeks: dict[str, int] = {}
    for i, k in enumerate(ham):
        for key in _sert_anahtarlar(k):
            if key in anahtar_indeks:
                union(i, anahtar_indeks[key])
            else:
                anahtar_indeks[key] = i

    def kumeler() -> list[list[int]]:
        gruplar: dict[int, list[int]] = {}
        for i in range(n):
            gruplar.setdefault(find(i), []).append(i)
        return [gruplar[r] for r in sorted(gruplar)]

    # 2) tanımlayıcısı olmayan kümeleri başlık+yıl ile en iyi kümeye bağla
    #    (tanımlayıcılı kümeler yalnızca sert kimlikle birleşir; onlar için iliskili[] kullanılır)
    for _deneme in range(3):
        gruplar = kumeler()
        bilgi = []
        for g in gruplar:
            ks = [ham[i] for i in g]
            bilgi.append({"g": g, "tanim": any(_tanimlayici_var(k) for k in ks),
                          "basliklar": [(k.baslik, k.yil) for k in ks]})
        degisti = False
        for gi, b in enumerate(bilgi):
            if b["tanim"]:
                continue  # yalnız tanımlayıcısı olmayan kümeler bağlanır
            kok_a = find(b["g"][0])
            en_iyi, en_iyi_j = None, 0.0
            for gj, hedef in enumerate(bilgi):
                if gj == gi or find(hedef["g"][0]) == kok_a:
                    continue
                j_en = 0.0
                for (ba, ya) in b["basliklar"]:
                    for (bb, yb) in hedef["basliklar"]:
                        j = baslik_jaccard(ba, bb)
                        if j >= 0.92:
                            uygun = (abs(ya - yb) <= 1) if (ya is not None and yb is not None) else j >= 0.96
                            if uygun and j > j_en:
                                j_en = j
                if j_en > en_iyi_j:
                    en_iyi_j, en_iyi = j_en, gj
            if en_iyi is not None:
                union(b["g"][0], bilgi[en_iyi]["g"][0])
                degisti = True
        if not degisti:
            break

    sonuc: list[Kayit] = []
    for g in kumeler():
        ks = [ham[i] for i in g]
        sonuc.append(birlestir(ks) if len(ks) > 1 else ks[0])
    _id_ata(sonuc)
    _iliskilendir(sonuc)
    return sonuc


# --------------------------------------------------------------------------- filtre / sıralama

def _dil_uygun(k_dil: str | None, istenen: str) -> bool:
    if not k_dil:
        return False
    d = tr_kucult(k_dil)
    istek = tr_kucult(istenen).strip()
    parcalar = [p.strip() for p in re.split(r"[,;/]", d) if p.strip()]
    for p in parcalar:
        if p == istek or p.startswith(istek + "-") or p.startswith(istek + "_") or p.startswith(istek + " "):
            return True
        if len(istek) == 2 and p[:2] == istek:
            return True
        if istek == "tr" and p.startswith("turk"):
            return True
        if istek == "en" and p.startswith("eng"):
            return True
    return False


def filtrele(kayitlar: list[Kayit], sorgu: Sorgu) -> list[Kayit]:
    out = []
    turler = {str(t).strip().lower() for t in (sorgu.turler or []) if str(t).strip()}
    for k in kayitlar:
        if sorgu.yil_min is not None and (k.yil is None or k.yil < int(sorgu.yil_min)):
            continue
        if sorgu.yil_max is not None and (k.yil is None or k.yil > int(sorgu.yil_max)):
            continue
        if sorgu.dil and not _dil_uygun(k.dil, sorgu.dil):
            continue
        if turler and (k.tur or "") not in turler:
            continue
        if sorgu.oa_only and k.acik_erisim is not True:
            continue
        if sorgu.min_atif is not None and (k.atif_sayisi is None or int(k.atif_sayisi) < int(sorgu.min_atif)):
            continue
        out.append(k)
    return out


def puanla(kayitlar: list[Kayit], adaptor_sonuclari: list[dict] | None, sorgu: Sorgu | None = None) -> list[Kayit]:
    """Plan §5.2 deterministik sıralama; kayıtları puan alanına göre azalan sıralar."""
    simdi_yil = datetime.now().year
    alaka_haritasi: dict[str, float] = {}
    for sonuc in adaptor_sonuclari or []:
        ks = sonuc.get("kayitlar") or []
        toplam = len(ks)
        for i, k in enumerate(ks):
            oran = 1.0 if toplam <= 1 else 1.0 - (i / (toplam - 1))
            for key in _kimlik_anahtarlari(k):
                if oran > alaka_haritasi.get(key, -1.0):
                    alaka_haritasi[key] = oran
    turler = set((sorgu.turler or [])) if sorgu else set()
    for k in kayitlar:
        anahtarlar = _kimlik_anahtarlari(k)
        alaka = max((alaka_haritasi.get(x, 0.0) for x in anahtarlar), default=0.0)
        oa_p = 1.0 if k.acik_erisim is True else (0.3 if k.acik_erisim is None else 0.0)
        atif_p = min(1.0, math.log10(1 + max(0, int(k.atif_sayisi or 0))) / 4.0)
        if k.yil is None:
            gunc_p = 0.2
        else:
            gunc_p = max(0.0, min(1.0, 1.0 - max(0, simdi_yil - int(k.yil)) / 10.0))
        if turler:
            tur_p = 1.0 if (k.tur or "") in turler else 0.5
        else:
            tur_p = 0.5
        tam_p = 1.0 if any(f.get("acik") for f in (k.dosyalar or [])) else 0.0
        k.puan = round(0.40 * alaka + 0.20 * oa_p + 0.15 * atif_p + 0.10 * gunc_p + 0.10 * tur_p + 0.05 * tam_p, 4)
    kayitlar.sort(key=lambda x: (-(x.puan or 0.0), x.id))
    return kayitlar

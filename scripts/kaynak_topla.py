#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KOVAN — Kaynak toplama CLI (v1.0).

Yalnız YASAL kaynaklar: açık API'ler, açık erişim, kamu malı, açık metadata.
Gölge/korsan kütüphaneler, bot doğrulama aşma, hesap paylaşımı, DRM kaldırma YOKTUR.

Komutlar:
  ara       Yalnız araştır/raporla (dosya yazmaz; --kuru varsayılan)
  topla     Tam iş: ara → politika → (--indir) indir → gelen/ teslim → raporlar
  indir     Tamamlanmış işin kalan indirmelerini yap (--job)
  devam     Yarım kalan işi sürdür
  onayla    Onay kuyruğu: belirsiz → kisisel|acik|reddet (gerekçe zorunlu)
  rapor     rapor.md/durum.json/CSV/kuyruğu yeniden üret
  kaynaklar Kayıtlı adaptörler + kota
  toplu     Toplu ithalat: DOI/arXiv/URL listesi, BibTeX, RIS, CSV → kayıt + (--indir) indirme
  url       Tek URL ithalatı (doğrudan PDF/EPUB/TXT/XML adayı)
  klasor    Yerel klasörü gelen/ (inbox) kutusuna kopyala
  temizle   Sahipsiz .part artıkları / eski iş klasörleri

D27 (lisans bilgi amaçlı): varsayılan kaynaklar = tüm yasal adaptörler (21); lisans/koşul etiketi
indirmeyi engellemez (tek engel kara liste + güvenlik). Eski "yalnız açık" davranış --yalniz-acik'tedir.

Örnekler:
  python scripts/kaynak_topla.py ara "microplastics" --limit 10
  python scripts/kaynak_topla.py topla "microplastics" --kaynak openalex,crossref,arxiv,europepmc,doaj --limit 30 --indir --indirme-limiti 10
  python scripts/kaynak_topla.py topla "yaw damper" --kaynak arxiv,europepmc --limit 5 --indir --json
  python scripts/kaynak_topla.py topla "microplastics" --limit 10 --indir --indirme-limiti 5
  python scripts/kaynak_topla.py toplu listem.csv --tur csv --indir
  python scripts/kaynak_topla.py toplu kaynaklar.bib --indir
  python scripts/kaynak_topla.py url https://example.org/a.pdf --indir
  python scripts/kaynak_topla.py klasor ./belgelerim --petek <petek>
  python scripts/kaynak_topla.py onayla --job <job-id> --id <kayit-id> --kosul kisisel --not "gerekçe"
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_SCRIPTS = str(Path(__file__).resolve().parent)
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import kaynak_veri as kv  # noqa: E402
from kaynak_toplama import SURUM, akis, toplu  # noqa: E402
from kaynak_toplama import adaptorler as adp  # noqa: E402
from kaynak_toplama import rapor as rp  # noqa: E402
from kaynak_toplama.ayarlar import ayarlari_yukle, maskele_metin  # noqa: E402


def _yaz(metin=""):
    try:
        print(metin, flush=True)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        print(str(metin).encode(enc, "replace").decode(enc, "replace"), flush=True)


def _yaz_hata(metin):
    try:
        print(metin, file=sys.stderr, flush=True)
    except UnicodeEncodeError:
        enc = getattr(sys.stderr, "encoding", None) or "ascii"
        print(str(metin).encode(enc, "replace").decode(enc, "replace"), file=sys.stderr, flush=True)


def _ortak_argumanlar(p: argparse.ArgumentParser) -> None:
    p.add_argument("konu", nargs="?", help="Araştırma konusu / sorgu")
    p.add_argument("--kaynak", default=None,
                   help="Virgülle kaynak listesi (varsayılan: tüm yasal adaptörler (21); 'hepsi' = tümü, özel dahil)")
    p.add_argument("--limit", type=int, default=10, help="Kaynak başına en fazla kayıt (1-200; varsayılan 10)")
    p.add_argument("--yil", default=None, help="Yıl veya aralık: 2020 ya da 2015-2026")
    p.add_argument("--yil-min", type=int, default=None, help="En küçük yayın yılı")
    p.add_argument("--yil-max", type=int, default=None, help="En büyük yayın yılı")
    p.add_argument("--dil", default=None, help="Dil kodu (tr, en ...); Wikisource dil uç noktasını seçer")
    p.add_argument("--tur", default=None,
                   help="Tür listesi (12 tür): article,book,book_chapter,preprint,dataset,software,report,thesis,standard,text,image,other")
    p.add_argument("--oa", action="store_true", help="Yalnız açık erişim işaretli kayıtlar")
    p.add_argument("--min-atif", type=int, default=None, help="En az atıf sayısı")
    p.add_argument("--es-anlamli", action="append", default=[], help="Ek arama ifadesi (tekrarlanabilir; virgülle çoklu)")
    p.add_argument("--eposta", default=None, help="İletişim e-postası (polite pool / Unpaywall)")
    p.add_argument("--tarih-baslangic", default=None, help="bioRxiv/medRxiv için YYYY-MM-DD")
    p.add_argument("--tarih-bitis", default=None, help="bioRxiv/medRxiv için YYYY-MM-DD")
    p.add_argument("--biorxiv-sunucu", default="biorxiv", choices=["biorxiv", "medrxiv"])
    p.add_argument("--biorxiv-maks-sayfa", type=int, default=None,
                   help="bioRxiv firehose için en fazla sayfa (1-50; varsayılan 5 = 500 kayıt; KOVAN_BIORXIV_MAKS_SAYFA)")
    p.add_argument("--hathi-kimlik", default=None, help="HathiTrust kimlikle künye (OCLC/ISBN/LCCN/HTID)")
    p.add_argument("--zenginlestirme-yok", action="store_true", help="Unpaywall/IA/PMC zenginleştirmesini kapat")
    p.add_argument("--onbellek-yok", action="store_true", help="HTTP önbelleğini kullanma")
    p.add_argument("--json", action="store_true", dest="json_cikti", help="Makine-okunur JSON çıktısı")
    p.add_argument("--json-tam", action="store_true", dest="json_tam", help="JSON çıktısında tüm kayıtları ver (ilk 20 kırpması yok)")


def _ortak_degerler(a) -> dict:
    if not a.konu or not a.konu.strip():
        raise ValueError("konu eksik. Örnek: kaynak_topla.py ara \"microplastics\" --limit 10")
    limit = max(1, min(int(a.limit or 10), 200))
    yil_min, yil_max = a.yil_min, a.yil_max
    if a.yil:
        m = str(a.yil).strip()
        if "-" in m:
            p1, p2 = [x.strip() for x in m.split("-", 1)]
            yil_min = int(p1) if p1 else yil_min
            yil_max = int(p2) if p2 else yil_max
        else:
            yil_min = yil_max = int(m)
    if yil_min is not None and yil_max is not None and yil_min > yil_max:
        raise ValueError("--yil-min, --yil-max'tan büyük olamaz")
    turler = [t.strip().lower() for t in str(a.tur or "").split(",") if t.strip()] or None
    ifadeler = [a.konu.strip()]
    for grup in a.es_anlamli or []:
        for x in str(grup).replace(";", ",").split(","):
            x = x.strip()
            if x and x not in ifadeler:
                ifadeler.append(x)
    ifadeler = ifadeler[:8]
    ek = {"biorxiv_sunucu": getattr(a, "biorxiv_sunucu", "biorxiv")}
    if getattr(a, "tarih_baslangic", None):
        ek["biorxiv_baslangic"] = a.tarih_baslangic
    if getattr(a, "tarih_bitis", None):
        ek["biorxiv_bitis"] = a.tarih_bitis
    if getattr(a, "hathi_kimlik", None):
        ek["hathi_identifier"] = a.hathi_kimlik
    if getattr(a, "biorxiv_maks_sayfa", None):
        ek["biorxiv_maks_sayfa"] = int(a.biorxiv_maks_sayfa)
    try:
        adp.adaptor_sec(a.kaynak)  # bilinmeyen kaynağı erkenden bildir
    except ValueError as e:
        raise ValueError(str(e)) from None
    return {"sorgu": a.konu.strip(), "kaynaklar": a.kaynak, "limit": limit, "yil_min": yil_min, "yil_max": yil_max,
            "dil": a.dil, "turler": turler, "oa_only": bool(a.oa), "min_atif": a.min_atif, "ifadeler": ifadeler,
            "eposta": a.eposta, "ek": ek, "zenginlestir_et": not a.zenginlestirme_yok, "onbellek": not a.onbellek_yok}


def _json_temizle(veri):
    return json.loads(json.dumps(veri, ensure_ascii=False, default=str))


def _durum_satirlari(ham: list[dict]) -> list[dict]:
    return [rp.durum_satiri(r) for r in (ham or [])]


def _kayit_ozeti(k) -> dict:
    return {"id": k.id, "baslik": k.baslik, "yazarlar": k.yazarlar[:5], "yil": k.yil, "tur": k.tur,
            "doi": k.doi, "lisans": (k.lisans or {}).get("ifade") or (k.lisans or {}).get("spdx"),
            "kosul": k.kosul, "hukuki_durum": k.hukuki_durum, "acik_erisim": k.acik_erisim,
            "kaynaklar": k.kaynaklar, "dosya_sayisi": len([f for f in (k.dosyalar or []) if f.get("acik")]),
            "dosya": (k.dosya or {}).get("ad") if k.dosya else None, "durum": k.durum}


def _kisa_kayit_satiri(i: int, k) -> str:
    etiket = {"acik": "AÇIK", "kisisel": "KİŞİSEL", "belirsiz": "BELİRSİZ"}.get(k.kosul or "", "?")
    l = (k.lisans or {}).get("ifade") or (k.lisans or {}).get("spdx") or "-"
    doi = f" doi:{k.doi}" if k.doi else ""
    yil = f" ({k.yil})" if k.yil else ""
    return f"  {i:2d}. [{etiket}] {k.baslik[:95]}{yil} · {l}{doi} · {'+'.join(k.kaynaklar or [])}"


def _konsol_ozet(sorgu: str, kaynak_durumlari: list[dict], sayaclar: dict, uyarilar: list[str] | None = None,
                 job_id: str | None = None, is_dir: str | None = None) -> None:
    _yaz(f"Sorgu: {sorgu}" + (f" · iş: {job_id}" if job_id else ""))
    if is_dir:
        _yaz(f"İş klasörü: {is_dir}")
    _yaz("Kaynaklar:")
    for r in kaynak_durumlari or []:
        if r.get("tamam"):
            top = r.get("toplam") if r.get("toplam") is not None else r.get("toplam_eslesme")
            _yaz(f"  [ok]   {r.get('ad')}: {r.get('getirilen')} kayıt" + (f" / toplam {top}" if top is not None else "")
                 + f" ({r.get('sure_ms')} ms)")
        else:
            _yaz(f"  [hata] {r.get('ad')}: {r.get('hata')}" + (f" | İpucu: {r.get('ipucu')}" if r.get("ipucu") else ""))
    s = sayaclar or {}
    _yaz(f"Sayılar: ham {s.get('ham', '—')} → tekil {s.get('tekil', s.get('tekil_kayit', '—'))} · "
         f"acik {s.get('acik', 0)} · kisisel {s.get('kisisel', 0)} · belirsiz {s.get('belirsiz', 0)} · "
         f"indirilen/mevcut {s.get('indirilen', 0)} · red {s.get('red', 0)}")
    for u in uyarilar or []:
        _yaz(f"  ! {u}")


# --------------------------------------------------------------------------- komutlar

def cmd_ara(a) -> int:
    kw = _ortak_degerler(a)
    ay = ayarlari_yukle()
    sonuc = akis.ara(kw["sorgu"], kaynaklar=kw["kaynaklar"], limit=kw["limit"], yil_min=kw["yil_min"],
                     yil_max=kw["yil_max"], dil=kw["dil"], turler=kw["turler"], oa_only=kw["oa_only"],
                     min_atif=kw["min_atif"], ifadeler=kw["ifadeler"], eposta=kw["eposta"], ayarlar=ay,
                     zenginlestir_et=kw["zenginlestir_et"], ek=kw["ek"], onbellek=kw["onbellek"])
    kds = _durum_satirlari(sonuc["kaynaklar"])
    kayitlar = sonuc["kayitlar"]
    sayaclar = {"ham": sonuc["ham_kayit"], "tekil": len(kayitlar),
                "acik": sum(1 for k in kayitlar if k.kosul == "acik"),
                "kisisel": sum(1 for k in kayitlar if k.kosul == "kisisel"),
                "belirsiz": sum(1 for k in kayitlar if k.kosul == "belirsiz")}
    if a.json_cikti:
        gosterilecek = kayitlar if getattr(a, "json_tam", False) else kayitlar[:20]
        _yaz(json.dumps(_json_temizle({
            "tamam": True, "sorgu": sonuc["sorgu"], "kaynaklar": kds, "sayaclar": sayaclar,
            "kayitlar": [_kayit_ozeti(k) for k in gosterilecek], "toplam_tekil": len(kayitlar),
            "uyarilar": sonuc["uyarilar"], "sure_ms": sonuc["sure_ms"]}), ensure_ascii=False, indent=1))
        return 0
    _konsol_ozet(sonuc["sorgu"], kds, sayaclar, sonuc["uyarilar"])
    if not kayitlar:
        _yaz("Hiç sonuç gelmedi. Sağlayıcı hata/ipuçlarına ve sorguya bak.")
        return 0
    _yaz("İlk kayıtlar (ilk 15):")
    for i, k in enumerate(kayitlar[:15], 1):
        _yaz(_kisa_kayit_satiri(i, k))
    _yaz("Not: 'ara' hiçbir dosya yazmaz; indirmek ve raporları üretmek için 'topla' kullanın.")
    return 0


def cmd_topla(a) -> int:
    kw = _ortak_degerler(a)
    ay = ayarlari_yukle()
    sonuc = akis.topla(
        kw["sorgu"], kaynaklar=kw["kaynaklar"], limit=kw["limit"], yil_min=kw["yil_min"], yil_max=kw["yil_max"],
        dil=kw["dil"], turler=kw["turler"], oa_only=kw["oa_only"], min_atif=kw["min_atif"], ifadeler=kw["ifadeler"],
        eposta=kw["eposta"], indir=bool(a.indir), indirme_limiti=int(a.indirme_limiti), kisisel_dahil=not a.yalniz_acik,
        cikti=a.cikti, petek=a.petek, ayarlar=ay, zenginlestir_et=kw["zenginlestir_et"], ham_sakla=bool(a.ham_sakla),
        kimlik_zorunlu=bool(a.kimlik_zorunlu), eski_csv=a.eski_csv, kategori=a.kategori,
        manifest_onerisi_et=bool(a.manifest_onerisi), petek_senkron=bool(a.petek_senkron), grind=bool(a.grind),
        ek=kw["ek"], onbellek=kw["onbellek"])
    if a.json_cikti:
        gosterilecek = sonuc["kayitlar"] if getattr(a, "json_tam", False) else sonuc["kayitlar"][:20]
        _yaz(json.dumps(_json_temizle({
            "tamam": True, "job_id": sonuc["job_id"], "is_dir": sonuc["is_dir"], "sorgu": sonuc["sorgu"],
            "kaynaklar": sonuc["kaynaklar"], "sayaclar": sonuc["sayaclar"], "ciktilar": sonuc["ciktilar"],
            "uyarilar": sonuc["uyarilar"],
            "kayitlar": [_kayit_ozeti(k) for k in gosterilecek], "toplam_tekil": len(sonuc["kayitlar"]),
        }), ensure_ascii=False, indent=1))
        return 0
    _konsol_ozet(sonuc["sorgu"], sonuc["kaynaklar"], sonuc["sayaclar"], sonuc["uyarilar"],
                 sonuc["job_id"], sonuc["is_dir"])
    if sonuc["indirme_sonuclari"]:
        _yaz("İndirme sonuçları:")
        for r in sonuc["indirme_sonuclari"]:
            _yaz(f"  - {(r.get('baslik') or r.get('id') or '')[:70]}: {r.get('durum')}"
                 + (f" ({r.get('neden')})" if r.get("neden") else "")
                 + (f" → gelen/{r.get('dosya_adi')}" if r.get("dosya_adi") else ""))
    if sonuc.get("eski_csv"):
        _yaz(f"Eski CSV export: {sonuc['eski_csv']}")
    if sonuc.get("kimlik_senkron"):
        _yaz(f"Kimlik senkronu: {sonuc['kimlik_senkron']}")
    if sonuc.get("grind"):
        _yaz(f"Grind: {sonuc['grind']}")
    _yaz("Çıktılar: " + " | ".join(f"{k}: {v}" for k, v in (sonuc["ciktilar"] or {}).items()))
    _yaz("Sonraki adım (isterseniz): python scripts/kovan_grind.py --space <petek> --inbox \"" + str(ay.gelen_dir) + "\" --once")
    return 0


def cmd_indir(a) -> int:
    if not a.job:
        raise ValueError("--job zorunlu (iş kimliği veya iş klasörü)")
    res = akis.indir_job(a.job, kayit_id=a.kayit_id, indirme_limiti=a.indirme_limiti,
                         kisisel_dahil=False if a.yalniz_acik else None, kimlik_zorunlu=bool(a.kimlik_zorunlu))
    if a.json_cikti:
        _yaz(json.dumps(_json_temizle({k: v for k, v in res.items() if k != "indirme_sonuclari"}), ensure_ascii=False, indent=1))
        return 0
    _yaz(f"İş: {res['job_id']} · denenen {res.get('denenen', 0)} · başarılı/mevcut {res.get('basarili', 0)}")
    for r in res.get("indirme_sonuclari") or []:
        _yaz(f"  - {(r.get('baslik') or r.get('id') or '')[:70]}: {r.get('durum')}"
             + (f" ({r.get('neden')})" if r.get("neden") else "") + (f" → gelen/{r.get('dosya_adi')}" if r.get("dosya_adi") else ""))
    _yaz(f"Sayılar: {res.get('sayaclar')}")
    return 0


def cmd_devam(a) -> int:
    if not a.job:
        raise ValueError("--job zorunlu (iş kimliği veya iş klasörü)")
    res = akis.devam(a.job, indirme_limiti=a.indirme_limiti, kisisel_dahil=False if a.yalniz_acik else None,
                     kimlik_zorunlu=bool(a.kimlik_zorunlu))
    if a.json_cikti:
        _yaz(json.dumps(_json_temizle({k: v for k, v in res.items() if k != "indirme_sonuclari"}), ensure_ascii=False, indent=1))
        return 0
    _yaz(f"Devam: iş {res['job_id']} · denenen {res.get('denenen', 0)} · başarılı/mevcut {res.get('basarili', 0)} · sayılar {res.get('sayaclar')}")
    return 0


def cmd_onayla(a) -> int:
    if not a.job or not a.kayit_id or not a.kosul or not a.not_:
        raise ValueError("--job, --id, --kosul ve --not zorunlu")
    res = akis.onayla(a.job, a.kayit_id, a.kosul, a.not_, kanit_url=a.kanit_url, indir=bool(a.indir))
    if a.json_cikti:
        _yaz(json.dumps(_json_temizle(res), ensure_ascii=False, indent=1))
    else:
        _yaz(f"Onay: {res['id']} → kosul={res['kosul']} ({res['hukuki_durum']})"
             + (f" · indirme: {res['indirme'].get('sayaclar')}" if res.get("indirme") else ""))
    return 0


def cmd_rapor(a) -> int:
    if not a.job:
        raise ValueError("--job zorunlu")
    res = akis.rapor(a.job)
    if a.json_cikti:
        _yaz(json.dumps(_json_temizle(res), ensure_ascii=False, indent=1))
    else:
        _yaz(f"Rapor yenilendi: {res['is_dir']} · sayılar: {res.get('sayaclar')}")
    return 0


def cmd_kaynaklar(a) -> int:
    res = akis.kaynaklar_bilgisi(ayarlari_yukle())
    if a.json_cikti:
        _yaz(json.dumps(_json_temizle(res), ensure_ascii=False, indent=1))
        return 0
    _yaz("Kaynaklar (* = varsayılan):")
    for k in res["kaynaklar"]:
        _yaz(f"  {'*' if k['varsayilan'] else ' '} {k['anahtar']:<15} {k['oncelik']:<3} {k['ad']:<22} {k['aciklama']}")
    _yaz("Ayarlar (özet): " + json.dumps(res["ayarlar"], ensure_ascii=False))
    if res["kota"]:
        _yaz("Bugünkü kota kullanımı:")
        for q in res["kota"]:
            _yaz(f"  - {q['kaynak']}: {q['cagri']} çağrı" + (f", ~{q['tahmini_usd']} USD" if q.get("tahmini_usd") else ""))
    return 0


def _toplu_yazdir(sonuc: dict, json_tam: bool = False) -> None:
    """toplu/url/klasor sonucunu konsola (ya da --json ile) yazar."""
    _yaz(f"Toplu ithalat: iş {sonuc.get('job_id')} · klasör: {sonuc.get('is_dir')}")
    if sonuc.get("kok"):
        _yaz(f"  Kaynak klasör: {sonuc['kok']} → gelen/: {sonuc.get('gelen_dir')}")
        _yaz(f"  Kopyalanan: {sonuc.get('kopyalanan', 0)} · atlanan: {len(sonuc.get('atlanan') or [])}")
        for x in (sonuc.get("atlanan") or [])[:10]:
            _yaz(f"    - atlandı: {x.get('dosya')} ({x.get('neden')})")
    else:
        _yaz(f"  Girdi: {sonuc.get('girdi', 0)} · çözülen kayıt: {sonuc.get('cozulen', 0)} · atlanan: {sonuc.get('atlanan', 0)}")
    for k in (sonuc.get("kayitlar") or []):
        _yaz(_kisa_kayit_satiri(1, k) + (f" → {k.durum}" if k.durum else ""))
    for r in (sonuc.get("indirme_sonuclari") or []):
        _yaz(f"  - {(r.get('baslik') or r.get('id') or '')[:70]}: {r.get('durum')}"
             + (f" ({r.get('neden')})" if r.get("neden") else "")
             + (f" → gelen/{r.get('dosya_adi')}" if r.get("dosya_adi") else ""))
    for h in (sonuc.get("hatalar") or [])[:10]:
        _yaz(f"  ! atlandı: {str(h.get('ham') or h.get('deger') or '')[:80]} — {h.get('neden')}")
    for u in (sonuc.get("uyarilar") or []):
        _yaz(f"  ! {u}")
    if sonuc.get("grind"):
        _yaz(f"Grind: {sonuc['grind']}")
    _yaz("Çıktılar: " + " | ".join(f"{k}: {v}" for k, v in (sonuc.get("ciktilar") or {}).items()))


def _toplu_json_ozet(sonuc: dict, json_tam: bool = False) -> dict:
    kayitlar = sonuc.get("kayitlar") or []
    gosterilecek = kayitlar if json_tam else kayitlar[:20]
    return _json_temizle({
        "tamam": bool(sonuc.get("tamam", True)), "job_id": sonuc.get("job_id"), "is_dir": sonuc.get("is_dir"),
        "girdi": sonuc.get("girdi"), "cozulen": sonuc.get("cozulen"), "atlanan": sonuc.get("atlanan"),
        "kopyalanan": sonuc.get("kopyalanan"), "gelen_dir": sonuc.get("gelen_dir"),
        "hatalar": sonuc.get("hatalar") or [], "atlanan_dosyalar": sonuc.get("atlanan") or [],
        "kayitlar": [_kayit_ozeti(k) for k in gosterilecek], "toplam_tekil": len(kayitlar),
        "indirme_sonuclari": [{kk: vv for kk, vv in r.items()} for r in (sonuc.get("indirme_sonuclari") or [])],
        "sayaclar": sonuc.get("sayaclar"), "ciktilar": sonuc.get("ciktilar"), "uyarilar": sonuc.get("uyarilar"),
        "grind": sonuc.get("grind"),
    })


def cmd_toplu(a) -> int:
    ay = ayarlari_yukle()
    sonuc = toplu.toplu_isle(dosya=a.dosya, tur=a.tur, indir=bool(a.indir), cikti=a.cikti, petek=a.petek,
                             grind=bool(a.grind), eposta=a.eposta, ayarlar=ay)
    if a.json_cikti:
        _yaz(json.dumps(_toplu_json_ozet(sonuc, getattr(a, "json_tam", False)), ensure_ascii=False, indent=1))
        return 0
    _toplu_yazdir(sonuc, getattr(a, "json_tam", False))
    return 0


def cmd_url(a) -> int:
    ay = ayarlari_yukle()
    sonuc = toplu.url_isle(a.url, baslik=a.baslik, indir=bool(a.indir), cikti=a.cikti, eposta=a.eposta, ayarlar=ay)
    if a.json_cikti:
        _yaz(json.dumps(_toplu_json_ozet(sonuc, getattr(a, "json_tam", False)), ensure_ascii=False, indent=1))
        return 0
    _toplu_yazdir(sonuc)
    return 0


def cmd_klasor(a) -> int:
    ay = ayarlari_yukle()
    sonuc = toplu.klasor_isle(a.yol, petek=a.petek, grind=bool(a.grind), cikti=a.cikti, job_id=a.job_id,
                              yinelemeli=bool(a.yinelemeli), ayarlar=ay)
    if a.json_cikti:
        _yaz(json.dumps(_toplu_json_ozet(sonuc, getattr(a, "json_tam", False)), ensure_ascii=False, indent=1))
        return 0
    _toplu_yazdir(sonuc)
    return 0


def cmd_temizle(a) -> int:
    if not a.part and not a.isler:
        a.part = True
    res = akis.temizle(eski_gun=a.eski_gun, isleri_sil=bool(a.isler))
    if a.json_cikti:
        _yaz(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        _yaz(f"Temizlik: {res['part_silinen']} .part silindi" + (f", {res['is_silinen']} eski iş klasörü silindi" if a.isler else ""))
    return 0


# --------------------------------------------------------------------------- ayrıştırıcı

def _ayristirici() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kaynak_topla.py", description="KOVAN kaynak toplama — yalnız yasal kaynaklar (v" + SURUM + ")")
    sub = p.add_subparsers(dest="komut", metavar="komut")

    p_ara = sub.add_parser("ara", help="Yalnız ara (dosya yazmaz)")
    _ortak_argumanlar(p_ara)
    p_ara.set_defaults(fn=cmd_ara)

    p_top = sub.add_parser("topla", help="Ara + (isteğe bağlı) indir + gelen/ teslim + raporlar")
    _ortak_argumanlar(p_top)
    p_top.add_argument("--indir", action="store_true",
                       help="Kayıtların dosya adaylarını gelen/ kutusuna indir (lisans etiketi engel değil; kara liste engeller)")
    p_top.add_argument("--indirme-limiti", type=int, default=10, help="En fazla başarılı/mevcut dosya (varsayılan 10; 0 = sınırsız)")
    p_top.add_argument("--cikti", default=None, help="İş klasörü (varsayılan: <kaynak_dir>/isler/<job-id>)")
    p_top.add_argument("--petek", default=None, help="İlgili KOVAN petek yolu (senkron/grind için)")
    p_top.add_argument("--yalniz-acik", action="store_true",
                       help="Eski davranış: yalnız acik/kisisel iner, belirsiz inmez (varsayılan: lisans etiketi engel değil, tüm adaylar)")
    p_top.add_argument("--ham-sakla", action="store_true", help="XML→MD dönüşümünde ham XML'i iş klasöründe ham/ altına sakla")
    p_top.add_argument("--kimlik-zorunlu", action="store_true", help="PDF başlık uyumu doğrulanmazsa reddet")
    p_top.add_argument("--eski-csv", default=None, help="Doğrulanmış PDF'leri eski 13 sütunlu kuyruk CSV'sine aktar")
    p_top.add_argument("--kategori", default=None, help="--eski-csv için kaynak_veri.KATEGORILER'den kategori")
    p_top.add_argument("--manifest-onerisi", action="store_true", help="manifest_onerisi.yaml üret")
    p_top.add_argument("--petek-senkron", action="store_true", help="kimlikler.json'a sha256 eşleşmesiyle boş alan doldur (yedekli)")
    p_top.add_argument("--grind", action="store_true", help="İndirme sonrası kovan_grind.py --once çalıştır (--petek gerekir)")
    p_top.set_defaults(fn=cmd_topla)

    p_ind = sub.add_parser("indir", help="İşin kalan indirmelerini yap")
    p_ind.add_argument("--job", required=True, help="İş kimliği veya iş klasörü")
    p_ind.add_argument("--id", dest="kayit_id", default=None, help="Yalnız bu kayıt id'si")
    p_ind.add_argument("--indirme-limiti", type=int, default=None, help="En fazla başarılı/mevcut dosya")
    p_ind.add_argument("--yalniz-acik", action="store_true", help="Eski davranış: yalnız acik/kisisel iner")
    p_ind.add_argument("--kimlik-zorunlu", action="store_true")
    p_ind.add_argument("--json", action="store_true", dest="json_cikti")
    p_ind.set_defaults(fn=cmd_indir)

    p_dev = sub.add_parser("devam", help="Yarım kalan işi sürdür")
    p_dev.add_argument("--job", required=True)
    p_dev.add_argument("--indirme-limiti", type=int, default=None)
    p_dev.add_argument("--yalniz-acik", action="store_true", help="Eski davranış: yalnız acik/kisisel iner")
    p_dev.add_argument("--kimlik-zorunlu", action="store_true")
    p_dev.add_argument("--json", action="store_true", dest="json_cikti")
    p_dev.set_defaults(fn=cmd_devam)

    p_on = sub.add_parser("onayla", help="Onay kuyruğu kararı (belirsiz → kisisel|acik|reddet)")
    p_on.add_argument("--job", required=True)
    p_on.add_argument("--id", dest="kayit_id", required=True, help="Kayıt id'si (sonuclar.jsonl içindeki id)")
    p_on.add_argument("--kosul", required=True, choices=["kisisel", "acik", "reddet"])
    p_on.add_argument("--not", dest="not_", required=True, help="Gerekçe (zorunlu)")
    p_on.add_argument("--kanit-url", default=None,
                      help="acik onayı için isteğe bağlı lisans kanıtı http(s) URL (verilirse kara liste dışı olmalı)")
    p_on.add_argument("--indir", action="store_true", help="Onaydan sonra kaydı indirmeyi dene")
    p_on.add_argument("--json", action="store_true", dest="json_cikti")
    p_on.set_defaults(fn=cmd_onayla)

    p_rap = sub.add_parser("rapor", help="Rapor dosyalarını yeniden üret")
    p_rap.add_argument("--job", required=True)
    p_rap.add_argument("--json", action="store_true", dest="json_cikti")
    p_rap.set_defaults(fn=cmd_rapor)

    p_kay = sub.add_parser("kaynaklar", help="Kayıtlı adaptörler ve kota")
    p_kay.add_argument("--json", action="store_true", dest="json_cikti")
    p_kay.set_defaults(fn=cmd_kaynaklar)

    p_tpl = sub.add_parser("toplu", help="Toplu ithalat: DOI/arXiv/URL listesi, BibTeX, RIS, CSV")
    p_tpl.add_argument("dosya", help="Girdi dosyası (DOI/arXiv/URL listesi, .bib, .ris, .csv; '-' = stdin)")
    p_tpl.add_argument("--tur", default=None, choices=list(toplu.TURLER),
                       help="Girdi türü (varsayılan: uzantı/içerikten otomatik)")
    p_tpl.add_argument("--indir", action="store_true", help="Çözülen kayıtların dosya adaylarını gelen/ kutusuna indir")
    p_tpl.add_argument("--cikti", default=None, help="İş klasörü (varsayılan: <kaynak_dir>/isler/toplu-...)")
    p_tpl.add_argument("--petek", default=None, help="İlgili KOVAN petek yolu (--grind için)")
    p_tpl.add_argument("--grind", action="store_true", help="İndirme sonrası kovan_grind.py --once çalıştır (--petek gerekir)")
    p_tpl.add_argument("--eposta", default=None, help="İletişim e-postası (Unpaywall / polite pool)")
    p_tpl.add_argument("--json", action="store_true", dest="json_cikti")
    p_tpl.add_argument("--json-tam", action="store_true", dest="json_tam")
    p_tpl.set_defaults(fn=cmd_toplu)

    p_urlp = sub.add_parser("url", help="Tek URL ithalatı (doğrudan PDF/EPUB/TXT/XML adayı)")
    p_urlp.add_argument("url", help="http(s) doğrudan dosya adresi")
    p_urlp.add_argument("--baslik", default=None, help="Kayıt başlığı (varsayılan: dosya adı/URL)")
    p_urlp.add_argument("--indir", action="store_true", help="Dosyayı gelen/ kutusuna indir")
    p_urlp.add_argument("--cikti", default=None)
    p_urlp.add_argument("--eposta", default=None)
    p_urlp.add_argument("--json", action="store_true", dest="json_cikti")
    p_urlp.add_argument("--json-tam", action="store_true", dest="json_tam")
    p_urlp.set_defaults(fn=cmd_url)

    p_kls = sub.add_parser("klasor", help="Yerel klasörü gelen/ (inbox) kutusuna kopyala")
    p_kls.add_argument("yol", help="Yerel klasör yolu")
    p_kls.add_argument("--petek", default=None, help="İlgili KOVAN petek yolu (--grind için)")
    p_kls.add_argument("--grind", action="store_true", help="Kopyalama sonrası kovan_grind.py --once çalıştır")
    p_kls.add_argument("--yinelemeli", action="store_true", help="Alt klasörleri de tara")
    p_kls.add_argument("--cikti", default=None)
    p_kls.add_argument("--job-id", dest="job_id", default=None)
    p_kls.add_argument("--json", action="store_true", dest="json_cikti")
    p_kls.add_argument("--json-tam", action="store_true", dest="json_tam")
    p_kls.set_defaults(fn=cmd_klasor)

    p_tem = sub.add_parser("temizle", help="Sahipsiz .part artıkları / eski iş klasörleri")
    p_tem.add_argument("--part", action="store_true", help="gelen/*.part artıklarını sil")
    p_tem.add_argument("--isler", action="store_true", help="Eski iş klasörlerini sil (--eski-gun)")
    p_tem.add_argument("--eski-gun", type=int, default=7)
    p_tem.add_argument("--json", action="store_true", dest="json_cikti")
    p_tem.set_defaults(fn=cmd_temizle)
    return p


def main(argv=None) -> int:
    p = _ayristirici()
    a = p.parse_args(argv)
    if not getattr(a, "komut", None):
        p.print_help()
        return 2
    try:
        return int(a.fn(a) or 0)
    except (ValueError, FileNotFoundError, RuntimeError, kv.ListeHatasi) as e:  # kullanıcı/ayar hatası
        _yaz_hata("Hata: " + maskele_metin(str(e)))
        return 2
    except KeyboardInterrupt:
        _yaz_hata("Kesildi.")
        return 130
    except Exception as e:  # beklenmeyen iç hata
        _yaz_hata(f"Beklenmeyen hata: {type(e).__name__}: {maskele_metin(str(e))}")
        return 1


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-
"""kaynak_kuyrugu.jsonl üretimi ve eski kaynak_listesi.csv (13 sütun) export'u."""
from __future__ import annotations

import json
from pathlib import Path

import kaynak_veri as kv
from .kayit import Kayit, simdi_iso

KUYRUK_ALANLARI = ("id", "baslik", "yazarlar", "yil", "tur", "dergi_yayinci", "dil", "doi", "url_kaynak",
                   "url_kanonik", "lisans", "kosul", "hukuki_durum", "durum", "sha256", "sayfa", "dosya_adi",
                   "bicim", "boyut", "kaynak_saglayici", "kaynaklar", "job_id", "indirilme_zamani", "eser_slug", "not")


def kuyruk_satiri(kayit: Kayit) -> dict:
    d = kayit.dosya or {}
    l = kayit.lisans or {}
    url_kaynak = d.get("kaynak_url") or ""
    if not url_kaynak:
        for f in kayit.dosyalar or []:
            if f.get("acik") and f.get("url"):
                url_kaynak = f["url"]
                break
    return {
        "id": kayit.id, "baslik": kayit.baslik, "yazarlar": list(kayit.yazarlar or []), "yil": kayit.yil,
        "tur": kayit.tur, "dergi_yayinci": kayit.dergi_yayinci, "dil": kayit.dil, "doi": kayit.doi,
        "url_kaynak": url_kaynak, "url_kanonik": kayit.url, "lisans": l.get("ifade") or l.get("spdx"),
        "kosul": kayit.kosul, "hukuki_durum": kayit.hukuki_durum, "durum": kayit.durum or "planlandi",
        "sha256": d.get("sha256"), "sayfa": d.get("sayfa"), "dosya_adi": d.get("ad"), "bicim": d.get("bicim"),
        "boyut": d.get("boyut"), "kaynak_saglayici": (kayit.kaynaklar or [None])[0],
        "kaynaklar": list(kayit.kaynaklar or []), "job_id": kayit.job_id,
        "indirilme_zamani": d.get("indirilme_zamani") or simdi_iso(),
        "eser_slug": kayit.dosya.get("eser_slug") if kayit.dosya else None,
        "not": kayit.notlar or d.get("not") or "",
    }


def kuyruk_yaz(yol: Path, kayitlar: list[Kayit]) -> None:
    from .kayit import jsonl_yaz
    jsonl_yaz(yol, [kuyruk_satiri(k) for k in kayitlar])


def _eski_yazar(yazarlar: list[str]) -> str:
    y = [str(x).strip() for x in (yazarlar or []) if str(x).strip()]
    if not y:
        return ""
    if len(y) > 3:
        return ", ".join(y[:3]) + " vd."
    return ", ".join(y)


def eski_csv_export(hedef: Path | str, kayitlar: list[Kayit], kategori: str) -> int:
    """Doğrulanmış PDF kayıtlarını mevcut kaynak_listesi.csv şemasına aktarır.

    Dönüş: yazılan satır sayısı. Şema/doğrulama hatasında kv.ListeHatasi yükselir.
    """
    hedef = Path(hedef)
    if kategori not in kv.KATEGORILER:
        raise kv.ListeHatasi(f"kategori bilinmiyor: {kategori!r}; geçerli: {', '.join(kv.KATEGORILER)}")
    rows, gorulen_id, gorulen_url = [], set(), set()
    for k in kayitlar:
        d = k.dosya or {}
        if (k.durum or "") not in ("dogrulandi", "mevcut"):
            continue
        dosya_adi = d.get("dosya_adi") or d.get("ad")
        if d.get("bicim") != "pdf" or not dosya_adi or not d.get("sha256") or not d.get("sayfa"):
            continue
        if not kv.ID_DESENI.match(k.id or "") or k.id in gorulen_id:
            continue
        url = str(d.get("kaynak_url") or "")
        if "***" in url:
            url = str(k.url or "")
        if not kv.URL_DESENI.match(url) or url in gorulen_url:
            continue
        satir = {
            "id": k.id, "kategori": kategori, "baslik": k.baslik[:300], "yazar": _eski_yazar(k.yazarlar),
            "url": url, "beklenen_sayfa": str(int(d.get("sayfa"))), "oncelik": "1",
            "kosul": k.kosul if k.kosul in ("acik", "kisisel", "belirsiz") else "belirsiz",
            "durum": "dogrulandi", "sha256": str(d.get("sha256")), "sayfa": str(int(d.get("sayfa"))),
            "dosya_adi": str(dosya_adi),
            "not": f"kaynak toplama (job {k.job_id or '-'}); lisans: {((k.lisans or {}).get('ifade') or 'belirtilmemiş')}",
        }
        rows.append(satir)
        gorulen_id.add(k.id)
        gorulen_url.add(url)
    hatalar = kv.kuyruk_dogrula(rows) if rows else []
    if hatalar:
        raise kv.ListeHatasi("export şema hatası: " + "; ".join(hatalar[:5]))
    if rows:
        kv.yaz_atomik(hedef, rows)
    return len(rows)

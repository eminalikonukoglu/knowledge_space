# -*- coding: utf-8 -*-
"""Raporlama: durum.json, rapor.md, sonuclar.csv (UTF-8 BOM)."""
from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import datetime

from .ayarlar import maskele_metin
from .kayit import Kayit, simdi_iso

CSV_KOLONLARI = ["kaynaklar", "baslik", "yazarlar", "yil", "tur", "dergi_yayinci", "doi", "url", "pdf_url",
                 "xml_url", "metin_url", "epub_url", "acik_erisim", "lisans", "dil", "atif_sayisi",
                 "anahtar_kelimeler", "ozet", "kosul", "hukuki_durum", "id"]

_YASAL_YOLLAR = (
    "Erişilemeyen künyeler için yasal yollar: kütüphane/üniversite erişimi; yayıncının resmî TDM API'si "
    "(Elsevier, Springer Nature, Wiley, IEEE vb. — kendi sözleşmesine tabi); kütüphaneler arası ödünç (ILL); "
    "satın alma; yazar izni/e-posta; Unpaywall/OpenAlex/CORE/Europe PMC/arXiv açık kopyaları."
)


def _hucre(v) -> str:
    s = "" if v is None else str(v)
    return " ".join(s.replace("|", "/").split())


def csv_metni(kayitlar: list[Kayit]) -> str:
    buf = io.StringIO(newline="")
    buf.write("\ufeff")  # UTF-8 BOM: Excel'de Türkçe karakterler bozulmasın
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(CSV_KOLONLARI)

    def ilk_url(k: Kayit, bicimler):
        for f in k.dosyalar or []:
            if f.get("bicim") in bicimler and f.get("acik") is not False and f.get("url"):
                return maskele_metin(f["url"])
        return ""
    for k in kayitlar:
        l = k.lisans or {}
        w.writerow([
            "; ".join(k.kaynaklar or []), k.baslik, "; ".join(k.yazarlar or []), k.yil or "", k.tur or "",
            k.dergi_yayinci or "", k.doi or "", maskele_metin(k.url or ""),
            ilk_url(k, ("pdf",)), ilk_url(k, ("xml-jats", "xml-tei")), ilk_url(k, ("txt",)), ilk_url(k, ("epub",)),
            "evet" if k.acik_erisim is True else ("hayir" if k.acik_erisim is False else ""),
            l.get("ifade") or l.get("spdx") or "", k.dil or "", k.atif_sayisi if k.atif_sayisi is not None else "",
            "; ".join(k.anahtar_kelimeler or []), k.ozet or "", k.kosul or "", k.hukuki_durum or "", k.id or "",
        ])
    return buf.getvalue()


def durum_uret(kaynak_durumlari: list[dict], kayitlar: list[Kayit], indirme_sonuclari: list[dict] | None = None,
               uyarilar: list[str] | None = None, sorgu: str = "", job_id: str = "",
               parametreler: dict | None = None) -> dict:
    ind = list(indirme_sonuclari or [])
    kosul = Counter((k.kosul or "yok") for k in kayitlar)
    red = Counter()
    for r in ind:
        if r.get("durum") not in ("dogrulandi", "mevcut") and r.get("neden"):
            red[str(r.get("neden"))] += 1
    kaynaklar = []
    for r in kaynak_durumlari:
        ham_n = r.get("ham") if r.get("ham") is not None else (r.get("getirilen") if r.get("getirilen") is not None else len(r.get("kayitlar") or []))
        get_n = r.get("getirilen") if r.get("getirilen") is not None else len(r.get("kayitlar") or [])
        toplam = r.get("toplam") if r.get("toplam") is not None else r.get("toplam_eslesme")
        kaynaklar.append({
            "anahtar": r.get("anahtar"), "ad": r.get("ad"), "tamam": bool(r.get("tamam")),
            "getirilen": int(get_n), "ham": int(ham_n),
            "toplam": toplam, "toplam_eslesme": toplam, "sure_ms": r.get("sure_ms"), "hata": r.get("hata"),
            "ipucu": r.get("ipucu"), "kota": r.get("kota"),
        })
    return {
        "sorgu": sorgu, "job_id": job_id, "tarih": simdi_iso(), "surum": "1.0",
        "parametreler": parametreler or {},
        "kaynak_sayisi": len(kaynaklar), "kaynaklar": kaynaklar,
        "ham_kayit": sum(x["ham"] for x in kaynaklar), "tekil_kayit": len(kayitlar),
        "acik_erisim": sum(1 for k in kayitlar if k.acik_erisim is True),
        "kosul_dagilimi": {"acik": kosul.get("acik", 0), "kisisel": kosul.get("kisisel", 0),
                           "belirsiz": kosul.get("belirsiz", 0)},
        "indirilen_dosya": sum(1 for r in ind if r.get("durum") in ("dogrulandi", "mevcut")),
        "red_sayilari": dict(sorted(red.items())),
        "uyarilar": list(uyarilar or []),
    }


def durum_satiri(r: dict) -> dict:
    """Arama sonucu kaydından durum.json satırı için özet (kayıt nesneleri hariç)."""
    ks = r.get("kayitlar") or []
    return {"anahtar": r.get("anahtar"), "ad": r.get("ad"), "tamam": bool(r.get("tamam")),
            "getirilen": len(ks), "ham": len(ks), "toplam": r.get("toplam"), "toplam_eslesme": r.get("toplam"),
            "sure_ms": r.get("sure_ms"), "hata": r.get("hata"), "ipucu": r.get("ipucu"), "kota": r.get("kota")}


def md_rapor(sorgu: str, job_id: str, kaynak_durumlari: list[dict], kayitlar: list[Kayit],
             indirme_sonuclari: list[dict] | None = None, uyarilar: list[str] | None = None,
             parametreler: dict | None = None, en_cok_kayit: int = 60, onay_bekleyenler: list[Kayit] | None = None,
             dosya_haritasi: dict[str, dict] | None = None) -> str:
    """İnsan-okunur Markdown rapor (plan §10.4)."""
    ind = list(indirme_sonuclari or [])
    p = parametreler or {}
    L: list[str] = []
    L.append(f"# Kaynak toplama raporu: {sorgu}")
    L.append("")
    L.append(f"- **Job:** `{job_id}` · **Tarih:** {simdi_iso()}")
    L.append(f"- **Kaynak başına istek:** {p.get('limit', '—')} · **Kaynak sayısı:** {len(kaynak_durumlari)}")
    L.append(f"- **Tekilleştirme:** DOI / arXiv / PMID / PMCID / ISBN / başlık+yıl")
    if p:
        L.append("- **Parametreler:** `" + maskele_metin(", ".join(f"{k}={v}" for k, v in p.items() if v not in (None, ""))) + "`")
    L.append("")
    L.append("## Sağlayıcı durumu")
    L.append("")
    L.append("| Kaynak | İstenen | Getirilen | Toplam eşleşme | Süre (ms) | Durum |")
    L.append("|---|---:|---:|---:|---:|---|")
    for r in kaynak_durumlari:
        ks = r.get("kayitlar") or []
        getirilen = r.get("getirilen") if r.get("getirilen") is not None else len(ks)
        toplam = r.get("toplam") if r.get("toplam") is not None else r.get("toplam_eslesme")
        if r.get("tamam"):
            durum = "tamam"
        else:
            durum = "HATA: " + _hucre(r.get("hata") or "bilinmiyor")
            if r.get("ipucu"):
                durum += " — " + _hucre(r.get("ipucu"))
        L.append(f"| {_hucre(r.get('ad') or r.get('anahtar'))} | {p.get('limit', '—')} | {getirilen} | "
                 f"{toplam if toplam is not None else '—'} | {r.get('sure_ms', '—')} | {durum} |")
    L.append("")
    L.append("> \"Toplam eşleşme\" sağlayıcının bildirdiği tüm sonuç sayısıdır; bu iş her kaynaktan en fazla "
             "belirtilen limit kadarını getirdi (ilk N, tümü değil).")
    L.append("")
    kosul = Counter((k.kosul or "yok") for k in kayitlar)
    ham_toplam = sum((r.get("ham") if r.get("ham") is not None else len(r.get("kayitlar") or [])) for r in kaynak_durumlari)
    L.append("## Sayılar")
    L.append("")
    L.append(f"- Ham kayıt: **{ham_toplam}** · Tekilleştirilmiş: **{len(kayitlar)}**")
    L.append(f"- Açık erişim işaretli: **{sum(1 for k in kayitlar if k.acik_erisim is True)}** · "
             f"Koşul dağılımı: **acik {kosul.get('acik', 0)} · kisisel {kosul.get('kisisel', 0)} · belirsiz {kosul.get('belirsiz', 0)}**")
    if ind:
        basarili = sum(1 for r in ind if r.get("durum") in ("dogrulandi", "mevcut"))
        L.append(f"- İndirme denemesi: **{len(ind)}** · Başarılı/mevcut: **{basarili}**")
        red = Counter(str(r.get("neden")) for r in ind if r.get("durum") not in ("dogrulandi", "mevcut") and r.get("neden"))
        if red:
            L.append("- Ret nedenleri: " + ", ".join(f"`{k}` {v}" for k, v in sorted(red.items())))
    else:
        L.append("- İndirme yapılmadı (`--indir` verilmedi veya iş arama aşamasında).")
    L.append("")
    if ind:
        L.append("## İndirme sonuçları")
        L.append("")
        L.append("| Kayıt | Durum | Neden | Dosya | SHA-256 (ilk 12) |")
        L.append("|---|---|---|---|---|")
        for r in ind:
            L.append(f"| {_hucre(r.get('baslik') or r.get('id'))[:70]} | {_hucre(r.get('durum'))} | {_hucre(r.get('neden') or '—')} | "
                     f"{_hucre(r.get('dosya_adi') or '—')} | {_hucre((r.get('sha256') or '')[:12] or '—')} |")
        L.append("")
    onay = list(onay_bekleyenler if onay_bekleyenler is not None else [k for k in kayitlar if k.kosul == "belirsiz"])
    if onay:
        L.append("## Onay bekleyenler (bilgi: kosul=belirsiz; D27'de lisans etiketi indirme engeli değildir)")
        L.append("")
        L.append("| Kayıt | Yıl | Neden | Öneri |")
        L.append("|---|---:|---|---|")
        for k in onay[:25]:
            neden = k.hukuki_durum or "bilinmiyor"
            oneri = "kisisel" if neden in ("acik_erisim_lisanssiz", "telifli_serbest_erisim", "onizleme", "odunc_kisitli") else "insan incelemesi"
            L.append(f"| {_hucre(k.baslik)[:80]} | {k.yil or '—'} | {_hucre(neden)} | {oneri} |")
        if len(onay) > 25:
            L.append(f"| … ve {len(onay) - 25} kayıt daha | | | |")
        L.append("")
        L.append("Onay: `python scripts/kaynak_topla.py onayla --job <job-id> --id <kayit-id> --kosul kisisel|acik|reddet --not \"gerekçe\"`")
        L.append("")
    L.append("## Kayıtlar")
    L.append("")
    if not kayitlar:
        L.append("Hiç sonuç gelmedi. Sağlayıcı hata/ipuçlarına bak; İngilizce anahtar kelimelerle veya farklı `--kaynak` ile tekrar dene.")
        L.append("")
    for i, k in enumerate(kayitlar[:en_cok_kayit], 1):
        L.append(f"### {i}. {k.baslik}")
        L.append("")
        L.append(f"- **id:** `{k.id}` · **Kaynaklar:** {', '.join(k.kaynaklar or [])}"
                 + (f" · **Puan:** {k.puan}" if k.puan is not None else ""))
        if k.yazarlar:
            L.append("- **Yazarlar:** " + "; ".join(k.yazarlar[:8]) + (" vd." if len(k.yazarlar) > 8 else ""))
        meta = []
        if k.yil is not None:
            meta.append(str(k.yil))
        if k.tur:
            meta.append(k.tur)
        if k.dil:
            meta.append(k.dil)
        if k.acik_erisim is True:
            meta.append("açık erişim")
        elif k.acik_erisim is False:
            meta.append("kapalı")
        if k.atif_sayisi is not None:
            meta.append(f"atıf: {k.atif_sayisi}")
        if meta:
            L.append("- **Meta:** " + " · ".join(meta))
        if k.dergi_yayinci:
            L.append("- **Dergi/Yayıncı:** " + _hucre(k.dergi_yayinci))
        if k.doi:
            L.append(f"- **DOI:** [{k.doi}](https://doi.org/{k.doi})")
        if k.url:
            L.append(f"- **Bağlantı:** {maskele_metin(k.url)}")
        l = k.lisans or {}
        L.append(f"- **Lisans:** {_hucre(l.get('ifade') or l.get('spdx') or 'belirtilmemiş')} · "
                 f"**Koşul:** `{k.kosul or '—'}` ({k.hukuki_durum or '—'})"
                 + (f" · **Durum:** `{k.durum}`" if k.durum else ""))
        if k.dosya:
            L.append(f"- **Teslim:** `gelen/{k.dosya.get('ad')}` ({k.dosya.get('bicim')}, {k.dosya.get('boyut')} bayt, "
                     f"sha256 `{(k.dosya.get('sha256') or '')[:16]}…`)")
        for f in (k.dosyalar or [])[:4]:
            L.append(f"  - aday ({f.get('bicim')}): {maskele_metin(f.get('url'))}" + ("" if f.get("acik") else " [açık değil]"))
        if k.iliskili:
            L.append("- **İlişkili:** " + ", ".join(f"{x.get('tur')}: `{x.get('id')}`" for x in k.iliskili[:5]))
        if k.ozet:
            a = k.ozet if len(k.ozet) <= 500 else k.ozet[:500].rsplit(" ", 1)[0] + "…"
            L.append("")
            L.append("> " + _hucre(a))
        L.append("")
    if len(kayitlar) > en_cok_kayit:
        L.append(f"… ve {len(kayitlar) - en_cok_kayit} kayıt daha (`sonuclar.jsonl` içinde tamamı).")
        L.append("")
    L.append("## Erişilemeyenler ve yasal yollar")
    L.append("")
    L.append(_YASAL_YOLLAR)
    L.append("")
    L.append("## Uyarılar ve sınırlar")
    L.append("")
    if uyarilar:
        for u in uyarilar:
            L.append(f"- {_hucre(u)}")
    else:
        L.append("- Uyarı yok.")
    L.append("- Bu rapor yalnız yasal kaynakları kapsar; gölge/korsan kütüphaneler kullanılmaz ve engellenir.")
    L.append("- Lisans/koşul bilgisi bilgi amaçlıdır (D27): rapor/arayüz etiketi; indirme engeli değildir.")
    L.append("- Tek engel kara liste (politika_disi) ve güvenlik denetimidir; eski yalnız açık mod --yalniz-acik ile korunur.")
    L.append("")
    return "\n".join(L)


def rapor_ozeti(durum: dict) -> str:
    """Konsol için kısa özet."""
    satirlar = []
    for r in durum.get("kaynaklar", []):
        if r.get("tamam"):
            satirlar.append(f"  [ok]   {r.get('ad')}: {r.get('getirilen')} kayıt"
                            + (f" / toplam {r.get('toplam_eslesme')}" if r.get("toplam_eslesme") is not None else "")
                            + f" ({r.get('sure_ms')} ms)")
        else:
            satirlar.append(f"  [hata] {r.get('ad')}: {r.get('hata')}"
                            + (f" | İpucu: {r.get('ipucu')}" if r.get("ipucu") else ""))
    return "\n".join(satirlar)

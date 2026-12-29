# -*- coding: utf-8 -*-
"""KOVAN kaynak toplama — MCP / ajan araç köprüsü (stdlib; ek bağımlılık yok).

Araçlar (hepsi Türkçe docstring'li, hatalar istisna olarak yükselir, sır döndürmez):
  kaynak_ara      Arama + tekilleştirme + politika + sıralama özeti (iş klasörü/çıktı yazmaz)
  kaynak_topla    Tam iş: ara → (isteğe bağlı) indir → gelen/ teslim → raporlar
  kaynak_durum    İşin is.json + durum.json özeti (salt okunur)
  kaynak_listele  sonuclar.jsonl'dan süzülmüş kayıt özetleri (salt okunur)
  kaynak_onayla   İnsan onayı: belirsiz → kisisel|acik|reddet (KOVAN_MCP_ONAY=1 zorunlu)
  kaynak_rapor    Rapor dosyalarını yeniden üretir ve rapor.md metnini özetler

Stdio JSON döngüsü: her satırda {"arac": "<ad>", "parametreler": {...}} okur; her satıra
{"sonuc": ...} veya {"hata": "..."} yazar. Örnek:
  echo '{"arac":"kaynak_ara","parametreler":{"konu":"microplastics","limit":5}}' | python scripts/kaynak_toplama/mcp_araclari.py
Yardım: python scripts/kaynak_toplama/mcp_araclari.py --yardim

Kurallar:
  - Yalnız yasal kaynaklar (openalex, crossref, arxiv, ...); gölge/korsan kaynak yoktur.
  - Sırlar (API anahtarı, token, e-posta) döndürülmez; hata metinleri maskele_metin ile maskelenir.
  - `kaynak_ara` iş klasörü/çıktı dosyası yazmaz; motorun ortak HTTP önbelleği (onbellek.sqlite)
    ve kota sayacı akis.ara tarafından güncellenebilir.
  - `kaynak_topla` iş klasörünü ve (indir=True ise) dosya adaylarını gelen/ kutusuna yazar; D27 gereği
    lisans/koşul etiketi indirmeyi engellemez, tek engel kara liste + güvenlik denetimidir.
  - `kaynak_onayla` yalnız KOVAN_MCP_ONAY=1 iken açıktır; yine de karar insanındır.
"""
from __future__ import annotations

import sys
from pathlib import Path

_PAKET_DIZINI = Path(__file__).resolve().parent
_SCRIPTS = str(_PAKET_DIZINI.parent)
if __package__ in (None, ""):
    # Doğrudan betik olarak çalıştırıldığında sys.path'te paket dizini (scripts/kaynak_toplama)
    # bulunur; buradaki http.py stdlib'in http paketini gölgeler. Paket dizinine işaret eden
    # girdileri yoldan çıkarıp scripts/'i başa al (paket `kaynak_toplama.*` olarak içe aktarılır).
    _yeni_yol = []
    for _p in sys.path:
        try:
            if Path(_p or ".").resolve() == _PAKET_DIZINI:
                continue
        except OSError:
            pass
        _yeni_yol.append(_p)
    sys.path[:] = _yeni_yol
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import inspect  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402

from kaynak_toplama import akis, rapor  # noqa: E402
from kaynak_toplama.ayarlar import Ayarlar, ayarlari_yukle, maskele_metin  # noqa: E402
from kaynak_toplama.kayit import json_oku, jsonl_oku  # noqa: E402

SINIR_ARAMA_LIMIT = 50          # kaynak_ara / kaynak_topla: kaynak başına en fazla kayıt
SINIR_INDIRME_LIMIT = 20        # kaynak_topla: en fazla başarılı/mevcut dosya
SINIR_LISTE_LIMIT = 200         # kaynak_listele: en fazla döndürülen kayıt
KAYIT_OZET_LIMIT = 20           # özetlerde ilk N kayıt
RAPOR_KIRP = 6000               # kaynak_rapor: rapor.md metninin en fazla karakteri
KOSULLER = ("acik", "kisisel", "belirsiz")
_HER_SEY = ("hepsi", "tumu", "tümü", "all", "*")

__all__ = ["kaynak_ara", "kaynak_topla", "kaynak_durum", "kaynak_listele", "kaynak_onayla",
           "kaynak_rapor", "ARACLAR", "main"]


# --------------------------------------------------------------------------- yardımcılar

def _json_temizle(veri):
    """Nesneyi JSON-güvenli hale getirir (Path/datetime → str; demet → liste)."""
    return json.loads(json.dumps(veri, ensure_ascii=False, default=str))


def _sinirla(deger, varsayilan: int, en_az: int, en_cok: int, ad: str) -> int:
    """Tamsayı parametreyi [en_az, en_cok] aralığına kırpar; None/boş → varsayılan."""
    if deger is None or deger == "":
        return varsayilan
    if isinstance(deger, bool):
        raise ValueError(f"{ad} tam sayı olmalı: {deger!r}")
    try:
        n = int(deger)
    except (TypeError, ValueError):
        raise ValueError(f"{ad} tam sayı olmalı: {deger!r}") from None
    return max(en_az, min(n, en_cok))


def _konu_denetle(konu) -> str:
    """Arama konusunu doğrular; boş/boşluk değilse kırpılmış hâlini döndürür."""
    if not isinstance(konu, str) or not konu.strip():
        raise ValueError("konu boş olamaz (örnek: \"microplastics\")")
    return konu.strip()


def _yil_denetle(deger, ad: str = "yil") -> int | None:
    """Tek yılı doğrular (1000–2999); None/boş → None."""
    if deger is None or deger == "":
        return None
    if isinstance(deger, bool):
        raise ValueError(f"{ad} yıl olmalı: {deger!r}")
    try:
        y = int(str(deger).strip())
    except (TypeError, ValueError):
        raise ValueError(f"{ad} yıl olmalı: {deger!r}") from None
    if not (1000 <= y <= 2999):
        raise ValueError(f"{ad} 1000-2999 aralığında olmalı: {deger!r}")
    return y


def _yil_coz(yil) -> tuple[int | None, int | None]:
    """Yıl filtresini (yil_min, yil_max) çiftine çevirir.

    Kabul edilenler: None/"" → (None, None); 2020 ya da "2020" → (2020, 2020);
    "2015-2026" → (2015, 2026); "2020-" → (2020, None); "-2020" → (None, 2020);
    (2015, 2026) / [2015, 2026] → (2015, 2026); (2020,) → (2020, 2020).
    Geçersiz biçim, aralık dışı yıl ya da ters aralıkta ValueError yükselir.
    """
    if yil is None or yil == "":
        return None, None
    if isinstance(yil, bool):
        raise ValueError(f"yil biçimi geçersiz: {yil!r} ('2020', '2015-2026' veya (2015, 2026))")
    if isinstance(yil, int):
        y = _yil_denetle(yil)
        return y, y
    if isinstance(yil, (tuple, list)):
        if len(yil) == 0:
            return None, None
        if len(yil) == 1:
            y = _yil_denetle(yil[0])
            return y, y
        if len(yil) != 2:
            raise ValueError(f"yil demeti en fazla 2 öğe olmalı: {yil!r}")
        a = _yil_denetle(yil[0], "yil_min")
        b = _yil_denetle(yil[1], "yil_max")
    else:
        s = str(yil).strip()
        m = re.match(r"^(\d{4})\s*$", s)
        if m:
            y = _yil_denetle(m.group(1))
            return y, y
        m = re.match(r"^(\d{4})?\s*-\s*(\d{4})?$", s)
        if not m or (not m.group(1) and not m.group(2)):
            raise ValueError(f"yil biçimi geçersiz: {yil!r} ('2020', '2015-2026' veya (2015, 2026))")
        a = _yil_denetle(m.group(1), "yil_min") if m.group(1) else None
        b = _yil_denetle(m.group(2), "yil_max") if m.group(2) else None
    if a is not None and b is not None and a > b:
        raise ValueError(f"yil aralığı ters: {a} > {b}")
    return a, b


def _kayit_ozeti(k) -> dict:
    """Kayit nesnesini (ya da eşdeğer sözlüğü) ajan için kısa, JSON-güvenli sözlüğe indirger.

    Yazarlar en fazla 5; lisans tek alan (ifade ya da spdx); dosya yalnız teslim edilen dosyanın adı.
    """
    if isinstance(k, dict):
        l = k.get("lisans") or {}
        lisans = (l.get("ifade") or l.get("spdx")) if isinstance(l, dict) else (l or None)
        dosya = k.get("dosya")
        return {
            "id": k.get("id"), "baslik": k.get("baslik"), "yazarlar": list(k.get("yazarlar") or [])[:5],
            "yil": k.get("yil"), "tur": k.get("tur"), "doi": k.get("doi"), "lisans": lisans,
            "kosul": k.get("kosul"), "hukuki_durum": k.get("hukuki_durum"),
            "acik_erisim": k.get("acik_erisim"), "kaynaklar": list(k.get("kaynaklar") or []),
            "puan": k.get("puan"), "durum": k.get("durum"),
            "dosya": (dosya or {}).get("ad") if isinstance(dosya, dict) else dosya,
        }
    l = k.lisans or {}
    return {
        "id": k.id, "baslik": k.baslik, "yazarlar": list(k.yazarlar or [])[:5], "yil": k.yil,
        "tur": k.tur, "doi": k.doi, "lisans": l.get("ifade") or l.get("spdx"),
        "kosul": k.kosul, "hukuki_durum": k.hukuki_durum, "acik_erisim": k.acik_erisim,
        "kaynaklar": list(k.kaynaklar or []), "puan": k.puan, "durum": k.durum,
        "dosya": (k.dosya or {}).get("ad") if k.dosya else None,
    }


def _k_al(k, ad: str, varsayilan=None):
    """Kayit nesnesi ya da sözlükten alan okur."""
    return k.get(ad, varsayilan) if isinstance(k, dict) else getattr(k, ad, varsayilan)


def _sayaclar_ara(kayitlar: list) -> dict:
    """Arama özeti sayaçları: kosul dağılımı (acik, kisisel, belirsiz)."""
    return {
        "acik": sum(1 for k in kayitlar if _k_al(k, "kosul") == "acik"),
        "kisisel": sum(1 for k in kayitlar if _k_al(k, "kosul") == "kisisel"),
        "belirsiz": sum(1 for k in kayitlar if _k_al(k, "kosul") == "belirsiz"),
    }


# --------------------------------------------------------------------------- araçlar

def kaynak_ara(konu, kaynaklar=None, limit=10, yil=None, oa=False, ayarlar: Ayarlar | None = None) -> dict:
    """Yasal kaynaklarda arar; tekilleştirilmiş, politika etiketli kayıt özetlerini döndürür.

    İş klasörü, sonuç dosyası veya rapor yazmaz (motora `akis.ara` ile devredilir; motorun ortak
    HTTP önbelleği/kota sayacı `onbellek.sqlite` dosyasına dokunulabilir).

    Parametreler:
      konu (str): Arama konusu/ifadesi (zorunlu, boş olamaz).
      kaynaklar: None → tüm yasal adaptörler (21; D29); "openalex,crossref" ya da ["openalex", ...];
        "hepsi"/"all" → tümü (özel adaptörler dahil; parametresiz özel adaptör ağa çıkmadan hata+ipucu döner).
        Bilinmeyen kaynak adı ValueError yükseltir.
      limit (int): Kaynak başına en fazla kayıt; 1–50 aralığına kırpılır (varsayılan 10).
      yil: "2020" | "2015-2026" | (2015, 2026) | 2020 | None.
      oa (bool): True ise yalnız açık erişim işaretli kayıtlar.
      ayarlar (Ayarlar | None): Açıkça verilmezse ortam değişkenlerinden yüklenir.

    Dönüş (dict, JSON-güvenli):
      tamam (bool), sorgu (str), kaynaklar (rapor.durum_satiri listesi: anahtar, ad, tamam,
      getirilen, toplam_eslesme, sure_ms, hata, ipucu, kota), sayaclar (ham, tekil, acik, kisisel,
      belirsiz), kayitlar (ilk 20 özet: id, baslik, yazarlar[:5], yil, tur, doi, lisans, kosul,
      hukuki_durum, acik_erisim, kaynaklar, puan, durum, dosya), toplam_tekil, uyarilar, sure_ms.

    Hatalar: boş konu, geçersiz yıl/limit → ValueError; bilinmeyen kaynak → ValueError.
    Adaptör hataları istisna değildir; kaynaklar[].hata/ipucu ve uyarilar içinde raporlanır.
    """
    sorgu = _konu_denetle(konu)
    n = _sinirla(limit, 10, 1, SINIR_ARAMA_LIMIT, "limit")
    yil_min, yil_max = _yil_coz(yil)
    sonuc = akis.ara(sorgu, kaynaklar=kaynaklar, limit=n, yil_min=yil_min, yil_max=yil_max,
                     oa_only=bool(oa), ayarlar=ayarlar)
    kayitlar = list(sonuc.get("kayitlar") or [])
    sayaclar = {"ham": sonuc.get("ham_kayit"), "tekil": len(kayitlar)}
    sayaclar.update(_sayaclar_ara(kayitlar))
    return _json_temizle({
        "tamam": bool(sonuc.get("tamam", True)),
        "sorgu": sonuc.get("sorgu", sorgu),
        "kaynaklar": [rapor.durum_satiri(r) for r in (sonuc.get("kaynaklar") or [])],
        "sayaclar": sayaclar,
        "kayitlar": [_kayit_ozeti(k) for k in kayitlar[:KAYIT_OZET_LIMIT]],
        "toplam_tekil": len(kayitlar),
        "uyarilar": list(sonuc.get("uyarilar") or []),
        "sure_ms": sonuc.get("sure_ms"),
    })


def kaynak_topla(konu, kaynaklar=None, limit=10, indir=False, indirme_limiti=10, cikti=None, petek=None,
                 ayarlar: Ayarlar | None = None) -> dict:
    """Tam iş başlatır: ara → politika → (indir=True ise) indir → gelen/ teslim → raporlar.

    `akis.topla` çağrılır; iş klasörü (`<kaynak_dir>/isler/<job-id>` ya da `cikti`) ve çıktı
    dosyaları yazılır. D27: lisans/koşul etiketi (acik/kisisel/belirsiz) indirmeyi engellemez;
    `indir=True` iken kara listede olmayan (politika_disi olmayan) tüm kayıtların dosya adayları
    denenir; `politika_disi` kayıtlar atlanır. Onay kuyruğu (`onay_bekleyen.jsonl`) bilgi amaçlı
    yazılmaya devam eder. Eski `--yalniz-acik` kısıtı CLI'dadır; bu araçta yoktur.

    Parametreler:
      konu (str): Arama konusu (zorunlu).
      kaynaklar: None → tüm adaptörler (21); "a,b" ya da liste; "hepsi" → tümü (özel dahil).
      limit (int): Kaynak başına en fazla kayıt; 1–50 aralığına kırpılır (varsayılan 10).
      indir (bool): True ise dosya adayları `gelen/` kutusuna indirilir (lisans etiketi engel değil).
      indirme_limiti (int): En fazla başarılı/mevcut dosya; 1–20 aralığına kırpılır (varsayılan 10).
        0/sınırsız anlamı MCP'de yoktur (üst sınır 20'dir).
      cikti: İş klasörü yolu (None → `<kaynak_dir>/isler/<job-id>`).
      petek: İlgili KOVAN petek yolu (is.json'a yazılır; senkron/grind bu araçla yapılmaz).
      ayarlar (Ayarlar | None): Verilmezse ortam değişkenlerinden yüklenir.

    Dönüş (dict, JSON-güvenli):
      tamam, job_id, is_dir, sorgu, kaynaklar (durum satırları), sayaclar (ham, tekil, acik,
      kisisel, belirsiz, indirilen, red), ciktilar (jsonl, csv, rapor, durum, kuyruk,
      indirilenler, onay_bekleyen yolları), uyarilar, kayitlar (ilk 20 özet), toplam_tekil.

    Hatalar: boş konu / geçersiz limit → ValueError; iş klasörü kilitliyse RuntimeError;
    bilinmeyen kaynak → ValueError. Hatalar istisna olarak yükselir.
    """
    sorgu = _konu_denetle(konu)
    n = _sinirla(limit, 10, 1, SINIR_ARAMA_LIMIT, "limit")
    il = _sinirla(indirme_limiti, 10, 1, SINIR_INDIRME_LIMIT, "indirme_limiti")
    sonuc = akis.topla(sorgu, kaynaklar=kaynaklar, limit=n, indir=bool(indir), indirme_limiti=il,
                       cikti=cikti, petek=petek, ayarlar=ayarlar)
    kayitlar = list(sonuc.get("kayitlar") or [])
    return _json_temizle({
        "tamam": bool(sonuc.get("tamam", True)),
        "job_id": sonuc.get("job_id"),
        "is_dir": sonuc.get("is_dir"),
        "sorgu": sonuc.get("sorgu", sorgu),
        "kaynaklar": list(sonuc.get("kaynaklar") or []),
        "sayaclar": dict(sonuc.get("sayaclar") or {}),
        "ciktilar": dict(sonuc.get("ciktilar") or {}),
        "uyarilar": list(sonuc.get("uyarilar") or []),
        "kayitlar": [_kayit_ozeti(k) for k in kayitlar[:KAYIT_OZET_LIMIT]],
        "toplam_tekil": len(kayitlar),
    })


def kaynak_durum(job, ayarlar: Ayarlar | None = None) -> dict:
    """İşin is.json + durum.json özetini döndürür (salt okunur; hiçbir dosya yazmaz).

    Parametreler:
      job: İş kimliği (`<kaynak_dir>/isler/<job-id>`) ya da iş klasörü yolu.
      ayarlar (Ayarlar | None): Verilmezse ortam değişkenlerinden yüklenir.

    Dönüş (dict, JSON-güvenli):
      tamam, job_id, is_dir, durum (is.json aşama durumu), asamalar, olusturuldu, guncellendi,
      parametreler, sayaclar, kaynaklar (durum.json satırları; yoksa is.json kaynak_durumlari),
      ham_kayit, tekil_kayit, acik_erisim, kosul_dagilimi, indirilen_dosya, red_sayilari,
      onay_bekleyen (kosul=belirsiz ve politika_disi olmayan kayıt sayısı; motorun
      onay_bekleyen.jsonl listesiyle aynı — reddedilen kayıtlar da burada görünür), uyarilar, ciktilar.

    Hatalar: iş bulunamazsa FileNotFoundError; is.json okunamazsa ValueError.
    """
    ay0 = ayarlar or ayarlari_yukle()
    is_dir = akis._job_coz(job, ay0)
    st, kayitlar = akis._is_yukle(is_dir)
    durum = json_oku(is_dir / "durum.json", {}) or {}
    if not isinstance(durum, dict):
        durum = {}
    return _json_temizle({
        "tamam": True,
        "job_id": st.get("job_id") or is_dir.name,
        "is_dir": str(is_dir),
        "durum": st.get("durum"),
        "asamalar": dict(st.get("asamalar") or {}),
        "olusturuldu": st.get("olusturuldu"),
        "guncellendi": st.get("guncellendi"),
        "parametreler": dict(st.get("parametreler") or {}),
        "sayaclar": dict(st.get("sayaclar") or {}),
        "kaynaklar": list(durum.get("kaynaklar") or st.get("kaynak_durumlari") or []),
        "ham_kayit": durum.get("ham_kayit", st.get("ham_kayit")),
        "tekil_kayit": durum.get("tekil_kayit", len(kayitlar)),
        "acik_erisim": durum.get("acik_erisim"),
        "kosul_dagilimi": dict(durum.get("kosul_dagilimi") or {}),
        "indirilen_dosya": durum.get("indirilen_dosya"),
        "red_sayilari": dict(durum.get("red_sayilari") or {}),
        "onay_bekleyen": sum(1 for k in kayitlar if k.kosul == "belirsiz" and k.hukuki_durum != "politika_disi"),
        "uyarilar": list(durum.get("uyarilar") or st.get("uyarilar") or []),
        "ciktilar": dict(st.get("ciktilar") or {}),
    })


def kaynak_listele(job, kosul=None, durum=None, limit=50, ayarlar: Ayarlar | None = None) -> list[dict]:
    """İşin `sonuclar.jsonl` dosyasından süzülmüş kayıt özetlerini döndürür (salt okunur).

    Parametreler:
      job: İş kimliği ya da iş klasörü yolu.
      kosul: None/""/"hepsi" → süzgeç yok; "acik" | "kisisel" | "belirsiz" (büyük/küçük harf duyarsız).
        Başka bir değer ValueError yükseltir.
      durum: None/""/"hepsi" → süzgeç yok; "dogrulandi", "mevcut", "basarisiz", "elle", "kopya",
        "planlandi" gibi kayıt durumu (büyük/küçük harf duyarsız tam eşleşme; indirme durumu boş
        olan kayıtlar kuyruk semantiğiyle "planlandi" sayılır).
      limit (int): En fazla kayıt; 1–200 aralığına kırpılır (varsayılan 50).
      ayarlar (Ayarlar | None): Verilmezse ortam değişkenlerinden yüklenir.

    Dönüş: list[dict]; her öğe: id, baslik, yazarlar[:5], yil, tur, doi, lisans, kosul,
      hukuki_durum, acik_erisim, kaynaklar, puan, durum, dosya. `sonuclar.jsonl` yoksa [].

    Hatalar: iş bulunamazsa FileNotFoundError; geçersiz kosul/limit → ValueError.
    """
    ay0 = ayarlar or ayarlari_yukle()
    is_dir = akis._job_coz(job, ay0)
    n = _sinirla(limit, 50, 1, SINIR_LISTE_LIMIT, "limit")
    k_filtre = None
    if kosul is not None:
        k_ham = str(kosul).strip().lower()
        if k_ham and k_ham not in _HER_SEY:
            if k_ham not in KOSULLER:
                raise ValueError(f"kosul acik|kisisel|belirsiz olmalı: {kosul!r}")
            k_filtre = k_ham
    d_filtre = None
    if durum is not None:
        d_ham = str(durum).strip().lower()
        if d_ham and d_ham not in _HER_SEY:
            d_filtre = d_ham
    kayitlar = jsonl_oku(is_dir / "sonuclar.jsonl")
    out: list[dict] = []
    for k in kayitlar:
        if k_filtre is not None and (k.kosul or "") != k_filtre:
            continue
        if d_filtre is not None and str(k.durum or "planlandi").lower() != d_filtre:
            continue
        out.append(_kayit_ozeti(k))
        if len(out) >= n:
            break
    return _json_temizle(out)


def kaynak_onayla(job, id, kosul, not_, kanit_url=None, indir=False, ayarlar: Ayarlar | None = None) -> dict:
    """İnsan onayı kaydı: `belirsiz` → `kisisel` | `acik` | `reddet` (akis.onayla).

    Yalnız ortamda `KOVAN_MCP_ONAY=1` iken açıktır; değilse ValueError yükseltir. Karar insanındır:
    ajan yalnız insanın verdiği kararı ve gerekçeyi iletir. D27: `kosul="acik"` için `kanit_url`
    artık zorunlu değildir (lisans etikettir); verilirse http(s) olmalı ve kara listede olamaz.
    `not_` (gerekçe) her durumda zorunludur. Onay `onay_notlari.jsonl` günlüğüne yazılır, kayıt
    yeniden sınıflandırılır, raporlar yenilenir.

    Parametreler:
      job: İş kimliği ya da iş klasörü yolu.
      id (str): `sonuclar.jsonl` içindeki kayıt id'si.
      kosul (str): "kisisel" | "acik" | "reddet".
      not_ (str): Gerekçe (zorunlu, boş olamaz). Stdio JSON'da "not" anahtarı da kabul edilir.
      kanit_url (str | None): `acik` onayı için isteğe bağlı lisans kanıtı URL'si (http/https).
      indir (bool): True ise onaydan sonra kayıt indirilmeyi denenir (politika kuralları geçerli).
      ayarlar (Ayarlar | None): Verilmezse işin is.json'daki ayarları/ortam kullanılır.

    Dönüş (dict, JSON-güvenli):
      tamam, job_id, id, kosul (yeni), hukuki_durum (yeni), is_dir, indirme (None ya da
      {tamam, job_id, denenen, basarili, sayaclar, sonuclar:[{id, durum, neden, dosya_adi, red_yolu}]}).

    Hatalar: KOVAN_MCP_ONAY≠1 → ValueError("MCP onay kapalı: KOVAN_MCP_ONAY=1 gerekir");
    kayıt/iş bulunamazsa ValueError/FileNotFoundError; kanıt eksik/geçersizse ValueError;
    politika dışı kayıt → ValueError. Hatalar istisna olarak yükselir.
    """
    if (os.environ.get("KOVAN_MCP_ONAY") or "").strip() != "1":
        raise ValueError("MCP onay kapalı: KOVAN_MCP_ONAY=1 gerekir")
    sonuc = akis.onayla(job, id, kosul, not_, kanit_url=kanit_url, indir=bool(indir), ayarlar=ayarlar)
    is_dir_str = str(sonuc.get("is_dir") or "")
    st = json_oku(Path(is_dir_str) / "is.json", {}) if is_dir_str else {}
    jid = (st or {}).get("job_id") if isinstance(st, dict) else None
    if not jid and is_dir_str:
        jid = Path(is_dir_str).name
    ind = sonuc.get("indirme")
    ind_ozet = None
    if isinstance(ind, dict):
        ind_ozet = {
            "tamam": bool(ind.get("tamam", True)),
            "job_id": ind.get("job_id") or jid,
            "denenen": ind.get("denenen"),
            "basarili": ind.get("basarili"),
            "sayaclar": dict(ind.get("sayaclar") or {}),
            "sonuclar": [{"id": r.get("id"), "durum": r.get("durum"), "neden": r.get("neden"),
                          "dosya_adi": r.get("dosya_adi"), "red_yolu": r.get("red_yolu")}
                         for r in (ind.get("indirme_sonuclari") or []) if isinstance(r, dict)],
        }
    return _json_temizle({
        "tamam": bool(sonuc.get("tamam", True)),
        "job_id": jid,
        "id": sonuc.get("id"),
        "kosul": sonuc.get("kosul"),
        "hukuki_durum": sonuc.get("hukuki_durum"),
        "is_dir": is_dir_str or None,
        "indirme": ind_ozet,
    })


def kaynak_rapor(job, ayarlar: Ayarlar | None = None) -> dict:
    """Rapor dosyalarını yeniden üretir (akis.rapor) ve rapor.md metnini kısaltılmış döndürür.

    akis.rapor; `rapor.md`, `durum.json`, `sonuclar.csv`, `sonuclar.jsonl`, `kaynak_kuyrugu.jsonl`,
    `onay_bekleyen.jsonl`, `indirilenler.json` ve `is.json` dosyalarını mevcut durumdan yeniden yazar.

    Parametreler:
      job: İş kimliği ya da iş klasörü yolu.
      ayarlar (Ayarlar | None): Verilmezse ortam değişkenlerinden yüklenir.

    Dönüş (dict, JSON-güvenli):
      tamam, job_id, is_dir, sayaclar, durum (özet: tarih, kaynak_sayisi, ham_kayit, tekil_kayit,
      acik_erisim, kosul_dagilimi, indirilen_dosya, red_sayilari, uyarilar, kaynaklar),
      rapor_md (rapor.md metninin ilk RAPOR_KIRP=6000 karakteri; kırpıldıysa sonuna "…"),
      rapor_uzunluk (tam metin karakter sayısı), kirpildi (bool), rapor_yolu.

    Hatalar: iş bulunamazsa FileNotFoundError; is.json okunamazsa ValueError.
    """
    sonuc = akis.rapor(job, ayarlar=ayarlar)
    is_dir_str = str(sonuc.get("is_dir") or "")
    is_dir = Path(is_dir_str) if is_dir_str else None
    metin = ""
    if is_dir is not None:
        try:
            metin = (is_dir / "rapor.md").read_text(encoding="utf-8")
        except OSError:
            metin = ""
    durum = sonuc.get("durum") if isinstance(sonuc.get("durum"), dict) else {}
    kirpildi = len(metin) > RAPOR_KIRP
    return _json_temizle({
        "tamam": bool(sonuc.get("tamam", True)),
        "job_id": sonuc.get("job_id"),
        "is_dir": is_dir_str or None,
        "sayaclar": dict(sonuc.get("sayaclar") or {}),
        "durum": {
            "tarih": durum.get("tarih"),
            "kaynak_sayisi": durum.get("kaynak_sayisi"),
            "kaynaklar": list(durum.get("kaynaklar") or []),
            "ham_kayit": durum.get("ham_kayit"),
            "tekil_kayit": durum.get("tekil_kayit"),
            "acik_erisim": durum.get("acik_erisim"),
            "kosul_dagilimi": dict(durum.get("kosul_dagilimi") or {}),
            "indirilen_dosya": durum.get("indirilen_dosya"),
            "red_sayilari": dict(durum.get("red_sayilari") or {}),
            "uyarilar": list(durum.get("uyarilar") or []),
        },
        "rapor_md": metin[:RAPOR_KIRP] + ("…" if kirpildi else ""),
        "rapor_uzunluk": len(metin),
        "kirpildi": kirpildi,
        "rapor_yolu": str(is_dir / "rapor.md") if is_dir is not None else None,
    })


# --------------------------------------------------------------------------- stdio JSON döngüsü

ARACLAR = {
    "kaynak_ara": kaynak_ara,
    "kaynak_topla": kaynak_topla,
    "kaynak_durum": kaynak_durum,
    "kaynak_listele": kaynak_listele,
    "kaynak_onayla": kaynak_onayla,
    "kaynak_rapor": kaynak_rapor,
}

# JSON istemcileri için doğal anahtar → Python parametre adı (yalnız kaynak_onayla: "not" → "not_")
_ALAN_ESLEME = {"kaynak_onayla": {"not": "not_"}}


def _yardim_metni() -> str:
    """--yardim çıktısı: araç listesi, imzalar ve stdio protokolü."""
    L = [
        "KOVAN kaynak toplama — MCP / ajan araçları (stdio JSON satır döngüsü)",
        "",
        "Protokol: stdin'den her satırda bir istek okunur, stdout'a her satıra bir yanıt yazılır.",
        '  İstek : {"arac": "kaynak_ara", "parametreler": {"konu": "microplastics", "limit": 5}}',
        '  Yanıt : {"sonuc": {...}}  ya da  {"hata": "HataTuru: mesaj"}',
        "",
        "Araçlar:",
    ]
    for ad, fn in ARACLAR.items():
        doc = [s.strip() for s in (fn.__doc__ or "").strip().splitlines() if s.strip()]
        L.append(f"  {ad}{inspect.signature(fn)}")
        if doc:
            L.append(f"      {doc[0]}")
    L += [
        "",
        "Notlar:",
        "  - kaynak_onayla yalnız KOVAN_MCP_ONAY=1 iken açıktır; JSON'da 'not' anahtarı not_ olarak kabul edilir.",
        "  - Sınırlar: kaynak_ara/kaynak_topla limit 1-50 (kaynak başına); indirme_limiti 1-20; kaynak_listele limit 1-200.",
        "  - Sırlar (API anahtarları, token, e-posta) döndürülmez; hata metinleri maskelenir.",
        "  - Kaynaklar yalnız yasal adaptörlerdir (21; varsayılan tümü): openalex, crossref, arxiv, europepmc, doaj,",
        "    openlibrary, archive, zenodo, datacite, pubmed, core, semanticscholar, biorxiv, googlebooks, gutendex,",
        "    hathitrust, oapen_doab, wikisource, figshare, dryad, osf.",
        "  - D27: lisans/koşul etiketi bilgi amaçlıdır; indirmeyi engellemez (tek engel kara liste + güvenlik).",
    ]
    return "\n".join(L)


def _istek_calistir(istek) -> dict:
    """Tek stdio isteğini çalıştırır: {"arac", "parametreler"} → {"sonuc": ...}."""
    if not isinstance(istek, dict):
        raise ValueError('istek JSON nesnesi olmalı: {"arac": "...", "parametreler": {...}}')
    ad = istek.get("arac")
    if ad not in ARACLAR:
        raise ValueError(f"bilinmeyen araç: {ad!r}; geçerli: {', '.join(ARACLAR)}")
    prm = istek.get("parametreler")
    if prm is None:
        prm = {}
    if not isinstance(prm, dict):
        raise ValueError("parametreler JSON nesnesi olmalı")
    prm = dict(prm)
    for eski, yeni in _ALAN_ESLEME.get(ad, {}).items():
        if eski in prm and yeni not in prm:
            prm[yeni] = prm.pop(eski)
    return {"sonuc": _json_temizle(ARACLAR[ad](**prm))}


def _stdio_dongu(girdi=None, cikti=None) -> int:
    """Satır başına JSON okuyup {"sonuc": ...} / {"hata": ...} yazan stdio döngüsü."""
    g = girdi if girdi is not None else sys.stdin
    c = cikti if cikti is not None else sys.stdout
    for satir in g:
        ham = (satir or "").strip()
        if not ham:
            continue
        try:
            try:
                istek = json.loads(ham)
            except ValueError as e:
                raise ValueError(f"geçersiz JSON: {e}") from None
            yanit = _istek_calistir(istek)
        except Exception as e:  # her hata satır olarak döner; döngü sürer
            yanit = {"hata": maskele_metin(f"{type(e).__name__}: {e}")}
        c.write(json.dumps(yanit, ensure_ascii=False) + "\n")
        try:
            c.flush()
        except Exception:
            pass
    return 0


def _kodlama_ayarla() -> None:
    """Windows konsolunda UTF-8 giriş/çıkış (bozuk kod sayfası Türkçe JSON'u kırmasın)."""
    try:
        if sys.stdin is not None and hasattr(sys.stdin, "reconfigure"):
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    for ad in ("stdout", "stderr"):
        s = getattr(sys, ad, None)
        if s is not None and hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8")
            except Exception:
                pass


def main(argv=None) -> int:
    """Giriş noktası: --yardim/-h/--help → araç listesi; aksi hâlde stdio JSON döngüsü."""
    argv = list(sys.argv[1:] if argv is None else argv)
    _kodlama_ayarla()
    if any(a in ("--yardim", "-h", "--help") for a in argv):
        print(_yardim_metni())
        return 0
    return _stdio_dongu()


if __name__ == "__main__":
    sys.exit(main())

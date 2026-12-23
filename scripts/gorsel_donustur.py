# -*- coding: utf-8 -*-
"""KOVAN — görsel (resim) → ayrıntılı açıklama (harness model API'si, görsel destekli).

Keşif (2026-12-23, canlı deneme):
  ivmeX harness API'si `POST /api/session/:id/prompt` gövdesinde `files` alanıyla görsel kabul eder:
      {"text": "<istem>", "delivery": "queue",
       "files": [{"uri": "data:image/png;base64,<b64>"}]}
  640x320 sentetik test görseli (kırmızı dikdörtgen, mavi daire, "KOVAN GORSEL TESTI 42" yazısı,
  yeşil çizgi) model tarafından doğru tarif edildi (~2 sn). `kovan_llm.KovanLLM.ask(..., files=[...])`
  bu alanı iletir; gateway keşfi (4096 → service.json) aynen çalışır.

API:
  DESTEKLENEN                 : görsel uzantıları (png/jpg/jpeg/gif/bmp/webp/tiff/tif/heic/heif/avif)
  aciklama_uret(path, ...)    : {"metin": str, "hata": str|None, "meta": {...}}
  aciklama_uret_bytes(veri, ad="gorsel", uzanti=".png", istem=None, llm=None)
                              : bellekteki görsel baytlarını (ofis/pdf/ipynb/EPUB/HTML gömülü
                                görselleri gibi) geçici dosyaya yazmadan açıklar; aynı sözleşme
  md_kur(slug, ad, aciklama, meta) -> (md_metni, meta)
  isle(space, redo=False, sessiz=False) -> {"islenen","atlanan","hatali"}   (doğrudan CLI için)
  main(argv)                  : `python scripts/gorsel_donustur.py <space> [--redo]`
                                `python scripts/gorsel_donustur.py --tek <dosya>` (açıklama stdout'a)

`metin_donustur.isle()` görsel uzantılarını bu modüle devreder (kind "image"); API hata verirse
dosya yine kaybolmaz: hata notlu sayfa + `_meta.json` yazılır (--redo ile tekrar denenebilir).
Görsel dosyaları değiştirilmez (sources/raw'da ham kalır); metne dönüşen açıklama `redakte` süzgecinden geçer.

C3 (2026-12-23):
  - HEIC/HEIF/AVIF: `pillow_heif.register_heif_opener()` modül yüklenirken denenir. PIL açabiliyorsa
    `EK_DONUSTUR` (= HEIF/HEIC/AVIF) formatları modele HİÇ ham gönderilmez: her zaman yeniden kodlanır
    (RGB → JPEG q88, alfalı/paletli → PNG); `meta["format"]` orijinal ("HEIF"/"AVIF"), `meta["resized"]`
    ve `meta["encoded"]` True. Eklenti yoksa eski davranış: "görsel açılamadı".
  - GIF / çok kare: `KOVAN_GIF_KARE_MAX` (varsayılan 4; 1 = eski davranış: yalnız ilk kare + `not`).
    Limit > 1 ve kare > 1 ise eşit aralıklı en fazla N kare (ilk ve son kare dahil) ayrı ayrı modellenir;
    `metin` = ilk kare açıklaması + "\n\n### Kare 2/N\n…" blokları; `meta["kare_aciklama"] = K`,
    `meta["kare"] = N`, `meta["kare_indeksleri"]`. Kare bazında hata: "### Kare i/K — açıklama alınamadı: …".
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
import os
import re
import sys
import time
from pathlib import Path

try:  # HEIC/HEIF/AVIF (opsiyonel): PIL'e kaydol; yoksa bu uzantılar "görsel açılamadı" verir
    import pillow_heif as _pillow_heif
    _pillow_heif.register_heif_opener()
except Exception:  # pragma: no cover - eklenti yok
    _pillow_heif = None

DESTEKLENEN = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff", ".tif",
               ".heic", ".heif", ".avif")

_MIME = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
    ".bmp": "image/bmp", ".webp": "image/webp", ".tiff": "image/tiff", ".tif": "image/tiff",
    ".heic": "image/heic", ".heif": "image/heif", ".avif": "image/avif",
}

# Model görsele sorulacak ayrıntılı istem (Türkçe, nesnel, uydurmasız)
ISTEM = (
    "Bu görseli bir uzman bilgi tabanına (arama + soru-cevap) girecek şekilde AYRINTILI ve NESNEL "
    "olarak Türkçe betimle.\n"
    "Kurallar:\n"
    "- Görseldeki TÜM yazıları (başlık, etiket, denklem, formül, sayı, eksen adları, birimler, lejant, "
    "düğme/buton yazıları) olduğu gibi aktar.\n"
    "- Grafik/çizim/şema/akış diyagramı/tablo ise: türünü, eksenlerini, serilerini, eğilimleri, "
    "ilişkileri, öne çıkan değerleri ve varsa formülleri açıkla.\n"
    "- Fotoğraf/ekran görüntüsü ise: sahnedeki nesneleri, konumu, yapıyı, varsa teknik bağlamı betimle.\n"
    "- Okunamayan/çok küçük kısımlar için 'okunamıyor' de; emin olmadığın şeyi uydurma.\n"
    "- Sayıları, etiketleri ve yazıları HARFİYEN yaz; okuyamadığın/örtülen değerler için 'okunamıyor' de, "
    "tahmin etme; bir değeri pikselden çıkarıyorsan 'tahminen ~X' diye açıkça belirt.\n"
    "- Yanıtı madde madde, en az ~150 kelime olacak şekilde ver (boş/anlamsız görselde kısa tut).\n"
    "Yanıtı doğrudan açıklamayla başlat; giriş/nezaket cümlesi yazma."
)

# Gönderim öncesi görsel hazırlama eşikleri
EKRAN_MAX = 2000            # en uzun kenar (piksel) — daha büyüğü küçültülür
BOYUT_ESIK_BAYT = 4_000_000  # bundan büyük dosyalar yeniden kodlanır
# Modelin kabul ettiği biçimler (küçükse ham bayt gidebilir)
HAM_FORMATLAR = ("PNG", "JPEG", "WEBP", "GIF", "BMP", "TIFF")
# Modelin kabul etmeyebileceği egzotik formatlar: HER ZAMAN yeniden kodlanır (JPEG/PNG)
EK_DONUSTUR = {"HEIF", "HEIC", "AVIF"}
# GIF / çok kare: KOVAN_GIF_KARE_MAX (varsayılan 4; 1 = yalnız ilk kare, eski davranış)
GIF_KARE_MAX = 4


def _mime(path: Path) -> str:
    return _MIME.get(path.suffix.lower(), "application/octet-stream")


def _llm():
    """KovanLLM örneği (gateway keşfi dahil). Testlerde monkeypatch edilir."""
    from kovan_llm import KovanLLM
    return KovanLLM()


def _hazirla_bayt(ham: bytes, uzanti: str):
    """Görsel baytlarını API'ye gönderilecek baytlara + üstveriye çevirir (gerekirse küçültür).

    uzanti: ".png" gibi (nokta ile ya da noktasız kabul edilir). Dosya sistemine dokunmaz.
    Dönüş: {"bytes": bytes, "mime": str, "meta": {format,width,height,resized,bytes,kare}}
    Açılamayan/bozuk görselde ValueError.
    """
    uzanti = str(uzanti or "").lower()
    if uzanti and not uzanti.startswith("."):
        uzanti = "." + uzanti
    if not ham:
        raise ValueError("boş dosya")
    mime = _MIME.get(uzanti, "application/octet-stream")
    try:
        from PIL import Image
    except Exception:  # PIL yok: ham baytları dene
        meta = {"format": uzanti.lstrip(".").upper(), "width": None, "height": None,
                "resized": False, "bytes": len(ham), "kare": 1}
        return {"bytes": ham, "mime": mime, "meta": meta}
    try:
        im = Image.open(io.BytesIO(ham))
        im.load()
    except Exception as e:
        raise ValueError(f"görsel açılamadı: {type(e).__name__}: {e}") from e
    fmt = (im.format or uzanti.lstrip(".")).upper()
    w, h = im.size
    kare = int(getattr(im, "n_frames", 1) or 1)
    meta = {"format": fmt, "width": int(w), "height": int(h), "kare": kare, "resized": False, "bytes": len(ham)}
    # Modelin kabul ettiği biçimlerde ve küçükse ham baytları gönder (kalite kaybı yok).
    # EK_DONUSTUR (HEIF/HEIC/AVIF) her zaman yeniden kodlanır: model bu kapları çözemeyebilir.
    if (fmt in HAM_FORMATLAR and fmt not in EK_DONUSTUR
            and max(w, h) <= EKRAN_MAX and len(ham) <= BOYUT_ESIK_BAYT):
        return {"bytes": ham, "mime": _MIME.get("." + fmt.lower(), mime), "meta": meta}
    # küçült / yeniden kodla (ilk kare)
    try:
        im.seek(0)
    except Exception:
        pass
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        hedef = (min(w, EKRAN_MAX), min(h, EKRAN_MAX))
        im.thumbnail(hedef, Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="PNG", optimize=True)
        out_mime = "image/png"
    else:
        im = im.convert("RGB")
        im.thumbnail((EKRAN_MAX, EKRAN_MAX), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=88)
        out_mime = "image/jpeg"
    yeni = buf.getvalue()
    meta.update({"resized": True, "encoded": True, "bytes": len(yeni),
                 "gonderilen": [im.size[0], im.size[1]]})
    return {"bytes": yeni, "mime": out_mime, "meta": meta}


def gorsel_hazirla(path: Path):
    """Dosyadaki görseli API'ye gönderilecek baytlara + üstveriye çevirir (gerekirse küçültür).

    Dönüş: {"bytes": bytes, "mime": str, "meta": {format,width,height,resized,bytes,kare}}
    Açılamayan/bozuk görselde ValueError.
    """
    path = Path(path)
    return _hazirla_bayt(path.read_bytes(), path.suffix.lower())


def veri_uri(bayt: bytes, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(bayt).decode("ascii")


def kare_notu(meta: dict):
    """Çok kareli görselde (GIF vb.) istem/meta için not metni; tek kareliyse None."""
    try:
        kare = int(meta.get("kare") or 1)
    except Exception:
        kare = 1
    if kare <= 1:
        return None
    fmt = str(meta.get("format") or "GIF").upper()
    return f"{fmt}: {kare} kare (ilk kare işlendi)"


def gif_kare_max() -> int:
    """KOVAN_GIF_KARE_MAX (varsayılan 4; 1 = yalnız ilk kare). Geçersiz/boş → varsayılan."""
    v = str(os.environ.get("KOVAN_GIF_KARE_MAX", "") or "").strip()
    if not v:
        return GIF_KARE_MAX
    try:
        return max(1, int(v))
    except ValueError:
        return GIF_KARE_MAX


def _kare_indeksleri(kare: int, limit: int) -> list:
    """Çok kareli görselden eşit aralıklı en fazla `limit` kare indeksi (ilk ve son kare dahil).

    kare <= 1 ya da limit <= 1 ise [0] (yalnız ilk kare). limit >= kare ise tüm kareler.
    """
    try:
        kare, limit = int(kare), int(limit)
    except (TypeError, ValueError):
        return [0]
    if kare <= 1 or limit <= 1:
        return [0]
    k = min(kare, limit)
    if k >= kare:
        return list(range(kare))
    if k == 2:
        return [0, kare - 1]
    indeksler = []
    for i in range(k):
        idx = int(round(i * (kare - 1) / (k - 1)))
        idx = min(max(idx, 0), kare - 1)
        if not indeksler or idx != indeksler[-1]:
            indeksler.append(idx)
    return indeksler


def _tek_sor(istemci, istem: str, hazir: dict) -> dict:
    """Tek bir hazır görseli modele sorar: {"metin","hata","seconds"} (istisna fırlatmaz)."""
    uri = veri_uri(hazir["bytes"], hazir["mime"])
    try:
        r = istemci.ask(istem, files=[{"uri": uri}])
        if not isinstance(r, dict):
            raise RuntimeError("beklenmeyen yanıt tipi")
        if r.get("error"):
            raise RuntimeError(str(r.get("error")))
        metin = (r.get("text") or "").strip()
        if not metin:
            raise RuntimeError("boş açıklama döndü")
        return {"metin": metin, "hata": None, "seconds": r.get("seconds")}
    except Exception as e:
        return {"metin": "", "hata": f"{type(e).__name__}: {e}", "seconds": None}


def _kareleri_hazirla(ham: bytes, indeksler) -> list:
    """Çok kareli görselden seçilen kareleri tek karelik PNG/JPEG baytlarına çevirir.

    Dönüş: [{"indeks": i, "bytes": bytes, "mime": str, "hata": str|None}, ...] (istisna fırlatmaz;
    kare bazında hata `hata` alanında döner).
    """
    try:
        from PIL import Image
    except Exception as e:
        return [{"indeks": i, "bytes": b"", "mime": "", "hata": f"PIL yok: {e}"} for i in indeksler]
    try:
        im = Image.open(io.BytesIO(ham))
    except Exception as e:
        return [{"indeks": i, "bytes": b"", "mime": "",
                 "hata": f"görsel açılamadı: {type(e).__name__}: {e}"} for i in indeksler]
    out = []
    for idx in indeksler:
        try:
            im.seek(idx)
            if im.mode in ("RGBA", "LA", "P"):
                kare_im = im.convert("RGBA")
                if max(kare_im.size) > EKRAN_MAX:
                    kare_im.thumbnail((EKRAN_MAX, EKRAN_MAX), Image.LANCZOS)
                buf = io.BytesIO()
                kare_im.save(buf, format="PNG", optimize=True)
                mime = "image/png"
            else:
                kare_im = im.convert("RGB")
                if max(kare_im.size) > EKRAN_MAX:
                    kare_im.thumbnail((EKRAN_MAX, EKRAN_MAX), Image.LANCZOS)
                buf = io.BytesIO()
                kare_im.save(buf, format="JPEG", quality=88)
                mime = "image/jpeg"
            out.append({"indeks": idx, "bytes": buf.getvalue(), "mime": mime, "hata": None})
        except Exception as e:
            out.append({"indeks": idx, "bytes": b"", "mime": "", "hata": f"{type(e).__name__}: {e}"})
    return out


def _saniye_ekle(meta: dict, sure):
    try:
        if sure is None:
            return
        meta["seconds"] = round(float(meta.get("seconds") or 0) + float(sure), 3)
    except (TypeError, ValueError):
        pass


def _aciklama_cagir(hazir: dict, ext: str, istem=None, llm=None, ham=None) -> dict:
    """Hazır görseli (hazir = {"bytes","mime","meta"}) modele gönderir; sözleşme ortaktır.

    Çok kareli görselde (kare > 1) ve KOVAN_GIF_KARE_MAX > 1 ise eşit aralıklı en fazla N kare
    (ilk + son dahil) ayrı ayrı sorulur: metin = ilk kare açıklaması + "### Kare 2/N" blokları.
    `ham` orijinal görsel baytlarıdır (diğer kareleri çıkarmak için); yoksa yalnız ilk kare sorulur.
    İlk kare hatası → {"metin":"", "hata":…}; sonraki karelerde hata kare bloğuna yazılır.
    """
    meta = dict(hazir["meta"])
    meta["ext"] = ext
    try:
        kare = int(meta.get("kare") or 1)
    except (TypeError, ValueError):
        kare = 1
    indeksler = _kare_indeksleri(kare, gif_kare_max())
    cok_kare = kare > 1 and len(indeksler) > 1 and ham is not None
    fmt = str(meta.get("format") or "GIF").upper()
    if kare > 1:
        if cok_kare:
            meta["not"] = f"{fmt}: {kare} kare ({len(indeksler)} kare işlendi)"
        else:
            meta["not"] = kare_notu(meta)
    try:
        istemci = llm if llm is not None else _llm()
        gonderilen_istem = istem or ISTEM
        if meta.get("not"):
            gonderilen_istem = f"{gonderilen_istem}\n\nNot: {meta['not']}."
        ilk = _tek_sor(istemci, gonderilen_istem, hazir)
        if ilk["hata"]:
            return {"metin": "", "hata": ilk["hata"], "meta": meta}
        meta["seconds"] = ilk["seconds"]
        parcalar = [ilk["metin"]]
        if cok_kare:
            K = len(indeksler)
            meta["kare_aciklama"] = K
            meta["kare_indeksleri"] = list(indeksler)
            digerleri = _kareleri_hazirla(ham, indeksler[1:])
            for sira, kh in enumerate(digerleri, 2):
                ozgun = indeksler[sira - 1]
                if K == kare:
                    baslik = f"### Kare {sira}/{K}"
                else:
                    baslik = f"### Kare {sira}/{K} (özgün kare {ozgun + 1}/{kare})"
                if kh.get("hata"):
                    parcalar.append(f"{baslik} — açıklama alınamadı: {kh['hata']}")
                    continue
                kare_istemi = (
                    f"{istem or ISTEM}\n\nNot: Bu görsel, {kare} kareli {fmt} görselin "
                    f"{sira}/{K}. işlenen karesidir (özgün kare {ozgun + 1}/{kare}).")
                r2 = _tek_sor(istemci, kare_istemi, {"bytes": kh["bytes"], "mime": kh["mime"], "meta": {}})
                _saniye_ekle(meta, r2.get("seconds"))
                if r2["hata"]:
                    parcalar.append(f"{baslik} — açıklama alınamadı: {r2['hata']}")
                else:
                    parcalar.append(f"{baslik}\n{r2['metin']}")
        return {"metin": "\n\n".join(parcalar), "hata": None, "meta": meta}
    except Exception as e:
        return {"metin": "", "hata": f"{type(e).__name__}: {e}", "meta": meta}


def aciklama_uret(path, istem=None, llm=None) -> dict:
    """Görseli model API'sine gönderip ayrıntılı açıklamayı döndürür.

    Dönüş: {"metin": str, "hata": str|None, "meta": {"format","width","height","kare","resized","bytes",...}}
    Hiç istisna fırlatmaz (bozuk görsel/API hatası `hata` alanında döner).
    """
    path = Path(path)
    try:
        if path.suffix.lower() not in DESTEKLENEN:
            raise ValueError(f"desteklenmeyen görsel uzantısı: {path.suffix}")
        ham = path.read_bytes()
        hazir = _hazirla_bayt(ham, path.suffix.lower())
    except Exception as e:
        return {"metin": "", "hata": f"{type(e).__name__}: {e}", "meta": {"ext": path.suffix.lower()}}
    return _aciklama_cagir(hazir, path.suffix.lower(), istem=istem, llm=llm, ham=ham)


def aciklama_uret_bytes(veri: bytes, ad: str = "gorsel", uzanti: str = ".png",
                        istem=None, llm=None) -> dict:
    """Bellekteki görsel baytlarını geçici dosyaya yazmadan açıklar (aynı sözleşme).

    ofis/pdf/ipynb/EPUB/HTML gömülü görselleri gibi dosyasız baytlar için: PIL/BytesIO ile
    hazırlanır (gerekirse küçültülür), `aciklama_uret` ile aynı {"metin","hata","meta"} döner.
    `ad`: kaynak adı (meta["ad"]); `uzanti`: ".png" (nokta opsiyonel).
    Hiç istisna fırlatmaz (bozuk bayt/API hatası `hata` alanında döner).
    """
    u = str(uzanti or ".png").lower()
    if not u.startswith("."):
        u = "." + u
    try:
        if u not in DESTEKLENEN:
            raise ValueError(f"desteklenmeyen görsel uzantısı: {uzanti}")
        if veri is None:
            veri = b""
        elif isinstance(veri, (bytearray, memoryview)):
            veri = bytes(veri)
        elif not isinstance(veri, bytes):
            raise TypeError(f"veri bytes olmalı, {type(veri).__name__} geldi")
        hazir = _hazirla_bayt(veri, u)
    except Exception as e:
        return {"metin": "", "hata": f"{type(e).__name__}: {e}", "meta": {"ext": u, "ad": ad}}
    sonuc = _aciklama_cagir(hazir, u, istem=istem, llm=llm, ham=veri)
    sonuc["meta"]["ad"] = ad
    return sonuc


def _redakte(metin: str):
    """Gizlilik süzgeci varsa uygula; (metin, bulgu_sayısı)."""
    try:
        import gizlilik_tara
        r = gizlilik_tara.redakte(metin)
        return r.get("metin", metin), int(r.get("toplam", 0) or 0)
    except Exception:
        return metin, 0


def _bloklara_bol(metin: str, en_fazla: int = 2400) -> list:
    """Açıklamayı ≤ en_fazla kar bloklara böl (paragraf, gerekirse cümle/satır/karakter)."""
    metin = (metin or "").strip()
    if not metin:
        return [""]
    parcalar = []
    for p in re.split(r"\n\s*\n", metin):
        p = p.strip()
        if not p:
            continue
        if len(p) <= en_fazla:
            parcalar.append(p)
            continue
        # uzun paragraf: satır → cümle → kelime → karakter
        for satir in p.splitlines():
            satir = satir.strip()
            if not satir:
                continue
            if len(satir) <= en_fazla:
                parcalar.append(satir)
            else:
                for cumle in re.split(r"(?<=[.!?;:])\s+", satir):
                    cumle = cumle.strip()
                    if not cumle:
                        continue
                    if len(cumle) <= en_fazla:
                        parcalar.append(cumle)
                    else:
                        for i in range(0, len(cumle), en_fazla):
                            parcalar.append(cumle[i:i + en_fazla])
    # parçaları ≤ en_fazla olacak şekilde paketle
    bloklar, buf = [], ""
    for p in parcalar:
        aday = f"{buf}\n\n{p}" if buf else p
        if buf and len(aday) > en_fazla:
            bloklar.append(buf)
            buf = p
        else:
            buf = aday
    if buf:
        bloklar.append(buf)
    return bloklar or [""]


def md_kur(slug: str, ad: str, aciklama: str, meta: dict):
    """Açıklamadan cleaned md + meta üretir (her blok ≤2400 kar, tekil <!-- s.N -->).

    meta["not"] varsa başlık altına "> Not: …" yazılır (kare notu); "encoded"/"kare_aciklama"
    alanları _meta.json'a taşınır.
    """
    temiz, kirmizi = _redakte(aciklama or "")
    bloklar = _bloklara_bol(temiz, 2400)
    # not yalnız istemci/meta açıkça verdiyse yazılır: çok kare işlendiğinde "ilk kare işlendi"
    # notu otomatik eklenmez (eski davranış/tek kare notu meta["not"] ile gelir)
    notu = meta.get("not")
    satirlar = [f"# {ad}", ""]
    for i, b in enumerate(bloklar, 1):
        satirlar.append(f"<!-- s.{i} -->")
        if i == 1:
            satirlar.append("## Görsel açıklaması")
            satirlar.append("")
            if notu:
                satirlar.append(f"> Not: {notu}")
                satirlar.append("")
        satirlar.append(b)
        satirlar.append("")
    yeni_meta = {
        "kind": "image",
        "ext": meta.get("ext", ""),
        "redacted": kirmizi,
        "format": meta.get("format"),
        "width": meta.get("width"),
        "height": meta.get("height"),
        "kare": meta.get("kare", 1),
        "resized": bool(meta.get("resized")),
        "model": "harness-vision",
        "aciklama_kar": len(temiz),
        "sayfa": len(bloklar),
    }
    if notu:
        yeni_meta["not"] = notu
    if meta.get("encoded"):
        yeni_meta["encoded"] = True
    if meta.get("kare_aciklama") is not None:
        yeni_meta["kare_aciklama"] = meta.get("kare_aciklama")
    return "\n".join(satirlar).rstrip() + "\n", yeni_meta


def _slug_ata(src: Path, kullanilan: set, diger_sluglar: set) -> str:
    try:
        from metin_donustur import slugify
        base = slugify(src.stem)
    except Exception:
        t = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
                           "Ç": "c", "Ğ": "g", "İ": "i", "I": "i", "Ö": "o", "Ş": "s", "Ü": "u"})
        base = re.sub(r"[^a-z0-9]+", "-", str(src.stem).translate(t).lower()).strip("-") or "gorsel"
    aday, i = base, 2
    while aday in kullanilan or aday in diger_sluglar:
        aday = f"{base}-{i}"
        i += 1
    kullanilan.add(aday)
    return aday


def isle(space: Path, redo: bool = False, sessiz: bool = False, llm=None) -> dict:
    """sources/raw içindeki görselleri cleaned/<slug>/<slug>.md (kind=image) olarak işler.

    (Ana akışta metin_donustur.isle görselleri aciklama_uret/md_kur üzerinden işler; bu fonksiyon
    doğrudan CLI kullanımı ve test içindir. Resume: md var + mtime >= src mtime ise atla.)
    """
    space = Path(space)
    raw = space / "sources" / "raw"
    clean = space / "cleaned"
    logs = space / "outputs" / "logs"
    n = {"islenen": 0, "atlanan": 0, "hatali": 0}

    def say(msg):
        if not sessiz:
            print(msg, flush=True)
    if not raw.is_dir():
        say("gorsel_donustur: sources/raw yok (no-op)")
        return n
    kaynaklar = sorted((p for p in raw.iterdir() if p.is_file() and p.suffix.lower() in DESTEKLENEN),
                       key=lambda p: p.name.lower())
    if not kaynaklar:
        say("gorsel_donustur: görsel yok (no-op)")
        return n
    # başka hatların slug'larıyla çakışmama: raw'daki görsel olmayan dosyaların slug'ları
    # (mevcut cleaned klasörleri engel değil — aynı kaynak için resume aynı slug'ı bulmalı)
    diger = set()
    try:
        for p in raw.iterdir():
            if p.is_file() and p.suffix.lower() not in DESTEKLENEN:
                try:
                    from metin_donustur import slugify
                    diger.add(slugify(p.stem))
                except Exception:
                    pass
    except OSError:
        pass

    csv_path = logs / "gorsel_donustur.csv"
    csv_f = csv_w = None
    try:
        logs.mkdir(parents=True, exist_ok=True)
        yeni = not csv_path.exists()
        csv_f = open(csv_path, "a", newline="", encoding="utf-8")
        csv_w = csv.writer(csv_f)
        if yeni:
            csv_w.writerow(["file", "slug", "status", "note", "at"])
    except OSError:
        csv_f = csv_w = None

    def kaydet(src_name, slug, status, note=""):
        if csv_w is None:
            return
        try:
            csv_w.writerow([src_name, slug, status, note, time.strftime("%Y-%m-%d %H:%M:%S")])
            csv_f.flush()
        except OSError:
            pass

    kullanilan = set()
    for src in kaynaklar:
        slug = _slug_ata(src, kullanilan, diger)
        md = clean / slug / f"{slug}.md"
        try:
            if (not redo and md.is_file() and md.stat().st_size > 0
                    and md.stat().st_mtime >= src.stat().st_mtime):
                n["atlanan"] += 1
                kaydet(src.name, slug, "atlandi")
                say(f"ATLA (guncel): {src.name}")
                continue
            sonuc = aciklama_uret(src, llm=llm)
            if sonuc["hata"]:
                n["hatali"] += 1
                meta = dict(sonuc["meta"])
                md_metni, meta2 = md_kur(slug, src.name, "", meta)
                md_metni += f"\n<!-- s.2 -->\n## Açıklama alınamadı\n\n{sonuc['hata']}\n"
                meta2["aciklama"] = "hata"
                kaydet(src.name, slug, "hata", sonuc["hata"][:150])
                say(f"HATA {src.name}: {sonuc['hata']}")
            else:
                n["islenen"] += 1
                md_metni, meta2 = md_kur(slug, src.name, sonuc["metin"], sonuc["meta"])
                meta2["aciklama"] = "ok"
                kaydet(src.name, slug, "ok", f"{meta2.get('sayfa', 1)} sayfa")
                say(f"OK: {src.name} -> cleaned/{slug}/{slug}.md ({meta2.get('sayfa', 1)} sayfa)")
            md.parent.mkdir(parents=True, exist_ok=True)
            md.write_text(md_metni, encoding="utf-8", newline="\n")
            (md.parent / "_meta.json").write_text(json.dumps(meta2, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as e:
            n["hatali"] += 1
            kaydet(src.name, slug, "hata", f"{type(e).__name__}: {e}")
            say(f"HATA {src.name}: {type(e).__name__}: {e}")
    if csv_f is not None:
        try:
            csv_f.close()
        except OSError:
            pass
    say(f"GORSEL DONUSTUR: islenen={n['islenen']} atlanan={n['atlanan']} hatali={n['hatali']}")
    return n


def main(argv=None) -> int:
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="KOVAN görsel → ayrıntılı açıklama (harness model API'si)")
    ap.add_argument("space", nargs="?", default="", help="petek kök klasörü (boş: KOVAN_SPACE)")
    ap.add_argument("--redo", action="store_true", help="güncel olsa bile yeniden üret")
    ap.add_argument("--tek", metavar="DOSYA", default="",
                    help="tek görseli API'ye gönder, açıklamayı stdout'a yaz (space gerekmez; hata → stderr, rc 1)")
    args = ap.parse_args(argv)
    if args.tek:
        p = Path(args.tek).expanduser()
        if not p.is_file():
            print(f"HATA: dosya bulunamadı: {p}", file=sys.stderr)
            return 1
        sonuc = aciklama_uret(p)
        if sonuc.get("hata"):
            print(f"HATA: {sonuc['hata']}", file=sys.stderr)
            return 1
        print(sonuc["metin"])
        return 0
    if args.space:
        space = Path(args.space).expanduser()
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import kovan_paths as kp
        space = kp.space_root()
    try:
        space = space.resolve()
    except OSError:
        space = space.absolute()
    if not space.is_dir():
        print(f"HATA: space klasörü bulunamadı: {space}")
        return 2
    isle(space, redo=args.redo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

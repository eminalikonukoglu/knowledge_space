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
  DESTEKLENEN                 : görsel uzantıları (png/jpg/jpeg/gif/bmp/webp/tiff/tif/heic/avif)
  aciklama_uret(path, ...)    : {"metin": str, "hata": str|None, "meta": {...}}
  md_kur(slug, ad, aciklama, meta) -> (md_metni, meta)
  isle(space, redo=False, sessiz=False) -> {"islenen","atlanan","hatali"}   (doğrudan CLI için)
  main(argv)                  : `python scripts/gorsel_donustur.py <space> [--redo]`

`metin_donustur.isle()` görsel uzantılarını bu modüle devreder (kind "image"); API hata verirse
dosya yine kaybolmaz: hata notlu sayfa + `_meta.json` yazılır (--redo ile tekrar denenebilir).
Görsel dosyaları değiştirilmez (sources/raw'da ham kalır); metne dönüşen açıklama `redakte` süzgecinden geçer.
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
import re
import sys
import time
from pathlib import Path

DESTEKLENEN = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff", ".tif", ".heic", ".avif")

_MIME = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
    ".bmp": "image/bmp", ".webp": "image/webp", ".tiff": "image/tiff", ".tif": "image/tiff",
    ".heic": "image/heic", ".avif": "image/avif",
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
    "- Yanıtı madde madde, en az ~150 kelime olacak şekilde ver (boş/anlamsız görselde kısa tut).\n"
    "Yanıtı doğrudan açıklamayla başlat; giriş/nezaket cümlesi yazma."
)

# Gönderim öncesi görsel hazırlama eşikleri
EKRAN_MAX = 2000            # en uzun kenar (piksel) — daha büyüğü küçültülür
BOYUT_ESIK_BAYT = 4_000_000  # bundan büyük dosyalar yeniden kodlanır


def _mime(path: Path) -> str:
    return _MIME.get(path.suffix.lower(), "application/octet-stream")


def _llm():
    """KovanLLM örneği (gateway keşfi dahil). Testlerde monkeypatch edilir."""
    from kovan_llm import KovanLLM
    return KovanLLM()


def gorsel_hazirla(path: Path):
    """Görseli API'ye gönderilecek baytlara + üstveriye çevirir (gerekirse küçültür).

    Dönüş: {"bytes": bytes, "mime": str, "meta": {format,width,height,resized,bytes,kare}}
    Açılamayan/bozuk görselde ValueError.
    """
    path = Path(path)
    ham = path.read_bytes()
    if not ham:
        raise ValueError("boş dosya")
    mime = _mime(path)
    try:
        from PIL import Image
    except Exception:  # PIL yok: ham baytları dene
        meta = {"format": path.suffix.lower().lstrip(".").upper(), "width": None, "height": None,
                "resized": False, "bytes": len(ham), "kare": 1}
        return {"bytes": ham, "mime": mime, "meta": meta}
    try:
        im = Image.open(io.BytesIO(ham))
        im.load()
    except Exception as e:
        raise ValueError(f"görsel açılamadı: {type(e).__name__}: {e}") from e
    fmt = (im.format or path.suffix.lower().lstrip(".")).upper()
    w, h = im.size
    kare = int(getattr(im, "n_frames", 1) or 1)
    meta = {"format": fmt, "width": int(w), "height": int(h), "kare": kare, "resized": False, "bytes": len(ham)}
    # Modelin kabul ettiği biçimlerde ve küçükse ham baytları gönder (kalite kaybı yok)
    if fmt in ("PNG", "JPEG", "WEBP", "GIF", "BMP", "TIFF") and max(w, h) <= EKRAN_MAX and len(ham) <= BOYUT_ESIK_BAYT:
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
    meta.update({"resized": True, "bytes": len(yeni), "gonderilen": [im.size[0], im.size[1]]})
    return {"bytes": yeni, "mime": out_mime, "meta": meta}


def veri_uri(bayt: bytes, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(bayt).decode("ascii")


def aciklama_uret(path, istem=None, llm=None) -> dict:
    """Görseli model API'sine gönderip ayrıntılı açıklamayı döndürür.

    Dönüş: {"metin": str, "hata": str|None, "meta": {"format","width","height","kare","resized","bytes",...}}
    Hiç istisna fırlatmaz (bozuk görsel/API hatası `hata` alanında döner).
    """
    path = Path(path)
    try:
        if path.suffix.lower() not in DESTEKLENEN:
            raise ValueError(f"desteklenmeyen görsel uzantısı: {path.suffix}")
        hazir = gorsel_hazirla(path)
    except Exception as e:
        return {"metin": "", "hata": f"{type(e).__name__}: {e}", "meta": {"ext": path.suffix.lower()}}
    meta = dict(hazir["meta"])
    meta["ext"] = path.suffix.lower()
    uri = veri_uri(hazir["bytes"], hazir["mime"])
    try:
        istemci = llm if llm is not None else _llm()
        r = istemci.ask(istem or ISTEM, files=[{"uri": uri}])
        if not isinstance(r, dict):
            raise RuntimeError("beklenmeyen yanıt tipi")
        if r.get("error"):
            raise RuntimeError(str(r.get("error")))
        metin = (r.get("text") or "").strip()
        if not metin:
            raise RuntimeError("boş açıklama döndü")
        meta["seconds"] = r.get("seconds")
        return {"metin": metin, "hata": None, "meta": meta}
    except Exception as e:
        return {"metin": "", "hata": f"{type(e).__name__}: {e}", "meta": meta}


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
    """Açıklamadan cleaned md + meta üretir (her blok ≤2400 kar, tekil <!-- s.N -->)."""
    temiz, kirmizi = _redakte(aciklama or "")
    bloklar = _bloklara_bol(temiz, 2400)
    satirlar = [f"# {ad}", ""]
    for i, b in enumerate(bloklar, 1):
        satirlar.append(f"<!-- s.{i} -->")
        if i == 1:
            satirlar.append("## Görsel açıklaması")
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
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="KOVAN görsel → ayrıntılı açıklama (harness model API'si)")
    ap.add_argument("space", nargs="?", default="", help="petek kök klasörü (boş: KOVAN_SPACE)")
    ap.add_argument("--redo", action="store_true", help="güncel olsa bile yeniden üret")
    args = ap.parse_args(argv)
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

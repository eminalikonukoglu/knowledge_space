# -*- coding: utf-8 -*-
"""KOVAN — ses/video (medya) → medya bilgisi sayfası (ffprobe + faster-whisper transkripsiyonu).

Denetçi bulgusu B3 (2026-12-23): `.mp3/.wav/.mp4` gibi medya dosyaları önceden yalnız `binary`
katalog sayfasına düşüyordu (ad/boyut/sha256; süre/kodek/çözünürlük/etiket yok). Bu modül medya
dosyalarını `cleaned/<slug>/<slug>.md` (`kind: "media"`) + `_meta.json` biçiminde işler; üstveri
ffprobe ile (ffmpeg kuruluysa ffprobe da vardır), konuşma metni faster-whisper ile çıkarılır.

API:
  DESTEKLENEN                 : ses (mp3/wav/m4a/flac/ogg/oga/aac/opus/wma/aiff/aif) + video
                                (mp4/mkv/mov/avi/webm/wmv/mpg/mpeg/m4v/3gp/ogv/flv)
  ffprobe_bilgi(path)         : ffprobe JSON → {"sure_sn","format_name","format_long_name",
                                "bit_rate","size","tags","video","audio"} | None (ffprobe yok/başarısız)
  transkripsiyon(path, model_adi=None, dil=None) -> {"metin","dil","dil_olasilik","segment_sayisi",
                                "sure_sn","model","hata","atlandi","neden","gecen_sn","segmentler"}
  md_kur(slug, ad, bilgi, meta) -> (md_metni, meta)
  isle(space, redo=False, sessiz=False) -> {"islenen","atlanan","hatali"}
  main(argv)                  : `python scripts/medya_donustur.py <space> [--redo]`

Sayfa düzeni (md):
  <!-- s.1 --> + `# <ad>` + `## Medya bilgisi` + maddeler (Süre / Biçim / Bit hızı / Boyut /
  Video: codec WxH, fps / Ses: codec, N kanal, örnekleme Hz / Etiketler: k=v; ...) +
  `## Ses transkripsiyonu` + transkript (zaman damgalı `[mm:ss → mm:ss] satır`) + dil/model/süre
  satırı; konuşma yoksa "konuşma algılanmadı (müzik/sessizlik olabilir)"; atlandı/hata ise
  "Transkripsiyon yapılmadı: <neden>".
ffprobe yoksa/başarısızsa dosya yine kaybolmaz: `## Medya bilgisi` altında "ffprobe bulunamadı/
başarısız — medya üstverisi çıkarılamadı; dosya adı/boyut/sha256 kayda geçirildi." + dosya adı/
boyut/sha256; `_meta.json` `ffprobe: false`; sayaç `hatali` (--redo ile yeniden denenebilir).

C3 (2026-12-23) transkripsiyon:
  - faster-whisper (ctranslate2) lazy yüklenir; model `_MODEL_CACHE` ile süreç içinde bir kez yüklenir.
  - Env: KOVAN_MEDYA_TRANSKRIPSIYON (varsayılan "1"; "0" → atla), KOVAN_WHISPER_MODEL (varsayılan
    "small"; smoke için "tiny"), KOVAN_WHISPER_CIHAZ (varsayılan: torch.cuda varsa "cuda" değilse
    "cpu"), KOVAN_WHISPER_INDIRME (model önbellek dizini; varsayılan kovan_paths.hf_home()/whisper),
    KOVAN_WHISPER_COMPUTE_TYPE (varsayılan: cuda→"float16", cpu→"int8").
  - Ses akışı olan her medya dosyası (video dahil) transkribe edilir; ffprobe başarısızsa ya da ses
    akışı yoksa transkripsiyon atlanır (neden yazılır). Transkript gizlilik süzgecinden geçer.
  - `_meta.json`: `transkripsiyon: {"durum": "ok"|"bos"|"atlandi"|"hata", "dil", "model", "kar",
    "segment", "sure_sn", "gecen_sn"}`.

Kurallar:
  - Gizlilik: `gizlilik_tara.redakte` varsa md metnine (başlık + etiketler + transkript dahil) uygulanır →
    `meta["redacted"]`.
  - Resume: md var + mtime >= src mtime + `_meta.json` `kind == "media"` ise atla (eski `binary`
    katalog sayfası güncel sayılmaz, medya sayfasıyla değiştirilir; `--redo` zorlar).
  - Slug: `metin_donustur.slugify` (yoksa yerel eşdeğer); çakışmada `-2, -3 ...`; raw'daki medya
    olmayan dosyaların stem slug'larıyla çakışmaz (gorsel_donustur.isle ile aynı kural).
  - CSV: `outputs/logs/medya_donustur.csv` (`file,slug,status,note,at`).
  - Hata izolasyonu: bozuk/okunamayan dosya veya transkripsiyon hatası koşuyu öldürmez; istisna →
    `hatali` + CSV `hata`; transkripsiyon hatası sayfayı düşürmez (transkripsiyon durumu `hata`).
  - Kaynak dosyalar `sources/raw` içinde değişmez.

Kullanım:
  python scripts/medya_donustur.py <space> [--redo]
  (space verilmezse KOVAN_SPACE / kovan_paths.space_root())
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

SES_UZANTILARI = (".mp3", ".wav", ".m4a", ".flac", ".ogg", ".oga", ".aac", ".opus", ".wma",
                  ".aiff", ".aif")
VIDEO_UZANTILARI = (".mp4", ".mkv", ".mov", ".avi", ".webm", ".wmv", ".mpg", ".mpeg", ".m4v",
                    ".3gp", ".ogv", ".flv")
DESTEKLENEN = SES_UZANTILARI + VIDEO_UZANTILARI

# Eski not (uyumluluk için duruyor): artık transkripsiyon faster-whisper ile yapılır; bu metin yalnız
# faster-whisper kurulu değilken "neden" olarak kullanılır.
TRANSKRIPSIYON_NOTU = ("Transkripsiyon yapılmadı (faster-whisper kurulu değil; "
                       "ses içeriği henüz metne dökülmüyor)")

WHISPER_MODEL_VARSAYILAN = "small"
_MODEL_CACHE = {}          # (model_adi, cihaz, compute_type, indirme) → WhisperModel
_VAD_UYGUN = None          # None: denenmedi; True/False: onnxruntime (VAD) bu ortamda kullanılabilir mi
_KAPALI_DEGERLER = ("0", "false", "hayir", "kapali", "off", "no")

# Etiket sırası (md'de önce bunlar, sonra kalanlar alfabetik)
_ETIKET_SIRASI = ("title", "artist", "album", "album_artist", "comment", "date", "genre",
                  "track", "disc", "composer", "lyrics", "encoder")


# --------------------------------------------------------------------------- #
# ffprobe
# --------------------------------------------------------------------------- #
def _sayi(deger, tur=int):
    """Metin/sayı → int|float; boş/geçersizse None."""
    try:
        if deger is None or deger == "":
            return None
        return tur(float(deger)) if tur is int else tur(deger)
    except (TypeError, ValueError):
        return None


def _fps_coz(avg_frame_rate):
    """"30000/1001" / "30/1" → 29.97 / 30.0; "0/0" ya da geçersizse None."""
    try:
        s = str(avg_frame_rate or "").strip()
        if not s:
            return None
        if "/" in s:
            pay, payda = s.split("/", 1)
            pay_f, payda_f = float(pay), float(payda)
            if payda_f == 0:
                return None
            v = pay_f / payda_f
        else:
            v = float(s)
        if v <= 0:
            return None
        return round(v, 3)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def ffprobe_bilgi(path) -> dict | None:
    """ffprobe ile medya üstverisini çıkarır; ffprobe yoksa/başarısızsa None.

    Dönüş: {
      "sure_sn": float|None, "format_name": str|None, "format_long_name": str|None,
      "bit_rate": int|None, "size": int|None, "tags": {k: v},
      "video": {"codec","width","height","fps","avg_frame_rate"}|None,
      "audio": {"codec","channels","sample_rate",("channel_layout")}|None,
    }
    Kapak resmi akışları (disposition.attached_pic) video sayılmaz.
    """
    ff = shutil.which("ffprobe")
    if not ff:
        return None
    path = Path(path)
    try:
        r = subprocess.run(
            [ff, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        return None
    if r.returncode != 0 or not (r.stdout or "").strip():
        return None
    try:
        ham = json.loads(r.stdout)
    except Exception:
        return None
    if not isinstance(ham, dict):
        return None
    fmt = ham.get("format") if isinstance(ham.get("format"), dict) else {}
    akislar = ham.get("streams") if isinstance(ham.get("streams"), list) else []
    if not fmt and not akislar:
        return None

    sure = _sayi(fmt.get("duration"), float)
    if sure is None:
        sureler = [_sayi(a.get("duration"), float) for a in akislar if isinstance(a, dict)]
        sureler = [s for s in sureler if s is not None]
        sure = max(sureler) if sureler else None

    etiketler = {}
    ham_etiket = fmt.get("tags")
    if isinstance(ham_etiket, dict):
        for k, v in ham_etiket.items():
            if v is None:
                continue
            v = str(v).strip()
            if v:
                etiketler[str(k).lower()] = v

    video = audio = None
    for a in akislar:
        if not isinstance(a, dict):
            continue
        tip = a.get("codec_type")
        if tip == "video" and video is None:
            if (a.get("disposition") or {}).get("attached_pic"):
                continue  # kapak resmi (mp3/m4a) — video akışı sayılmaz
            fps_raw = a.get("avg_frame_rate") or a.get("r_frame_rate") or ""
            video = {
                "codec": a.get("codec_name"),
                "width": _sayi(a.get("width"), int),
                "height": _sayi(a.get("height"), int),
                "fps": _fps_coz(fps_raw),
                "avg_frame_rate": str(fps_raw),
            }
        elif tip == "audio" and audio is None:
            audio = {
                "codec": a.get("codec_name"),
                "channels": _sayi(a.get("channels"), int),
                "sample_rate": _sayi(a.get("sample_rate"), int),
            }
            if a.get("channel_layout"):
                audio["channel_layout"] = str(a.get("channel_layout"))

    boyut = _sayi(fmt.get("size"), int)
    if boyut is None:
        try:
            boyut = path.stat().st_size
        except OSError:
            boyut = None
    return {
        "sure_sn": round(sure, 3) if sure is not None else None,
        "format_name": fmt.get("format_name"),
        "format_long_name": fmt.get("format_long_name"),
        "bit_rate": _sayi(fmt.get("bit_rate"), int),
        "size": boyut,
        "tags": etiketler,
        "video": video,
        "audio": audio,
    }


# --------------------------------------------------------------------------- #
# Transkripsiyon (faster-whisper; model lazy yüklenir + süreç içi önbellek)
# --------------------------------------------------------------------------- #
def _env(name: str, varsayilan=None):
    """Ortam değişkeni (boş/yalnız boşluk → varsayılan)."""
    v = os.environ.get(name)
    if v is None:
        return varsayilan
    v = v.strip()
    return v if v else varsayilan


def transkripsiyon_acik() -> bool:
    """KOVAN_MEDYA_TRANSKRIPSIYON (varsayılan açık "1"; "0/false/hayir/kapali/off/no" → kapalı)."""
    return str(_env("KOVAN_MEDYA_TRANSKRIPSIYON", "1")).lower() not in _KAPALI_DEGERLER


def whisper_cihaz() -> str:
    """KOVAN_WHISPER_CIHAZ; tanımsızsa torch.cuda.is_available() → "cuda" değilse "cpu"."""
    v = _env("KOVAN_WHISPER_CIHAZ")
    if v:
        return v.lower()
    try:
        import torch
        if torch.cuda.is_available():
            return "cuda"
    except Exception:
        pass
    return "cpu"


def whisper_indirme_dizini() -> Path:
    """Model önbellek dizini: KOVAN_WHISPER_INDIRME → kovan_paths.hf_home()/whisper → HF_HOME/whisper."""
    v = _env("KOVAN_WHISPER_INDIRME")
    if v:
        return Path(v).expanduser()
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import kovan_paths as kp
        return kp.hf_home() / "whisper"
    except Exception:
        pass
    v = _env("HF_HOME")
    if v:
        return Path(v).expanduser() / "whisper"
    return Path.home() / ".cache" / "whisper"


def vad_kullanilabilir() -> bool:
    """onnxruntime (faster-whisper VAD filtresi) bu ortamda içe aktarılabiliyor mu? (tek sefer, önbellekli)

    onnxruntime içe aktarımı bazı Windows kurulumlarında süreç çökmesine (0xC0000005) yol açabildiği
    için aynı süreçte denenmez; alt süreçle bir kez bakılır. Alt süreç başarısızsa transcribe
    `vad_filter=False` ile çağrılır (transkripsiyon yine çalışır).
    """
    global _VAD_UYGUN
    if _VAD_UYGUN is not None:
        return _VAD_UYGUN
    try:
        r = subprocess.run([sys.executable, "-c", "import onnxruntime"], capture_output=True,
                           timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        _VAD_UYGUN = r.returncode == 0
    except Exception:
        _VAD_UYGUN = False
    return _VAD_UYGUN


def _whisper_model_getir(model_adi: str, cihaz: str, compute_type: str, indirme: str):
    """WhisperModel örneğini döndürür; aynı (model, cihaz, compute_type, dizin) için önbellekten."""
    anahtar = (str(model_adi), str(cihaz), str(compute_type), str(indirme))
    if anahtar in _MODEL_CACHE:
        return _MODEL_CACHE[anahtar]
    from faster_whisper import WhisperModel
    try:
        os.makedirs(indirme, exist_ok=True)
    except OSError:
        pass
    model = WhisperModel(model_adi, device=cihaz, compute_type=compute_type, download_root=indirme)
    _MODEL_CACHE[anahtar] = model
    return model


def tr_atlandi(neden: str, model: str | None = None) -> dict:
    """Transkripsiyon yapılmadı sonucu (atlandi=True) — `transkripsiyon` ile aynı anahtarlar."""
    return {
        "metin": "", "dil": None, "dil_olasilik": None, "segment_sayisi": 0,
        "sure_sn": None, "model": model or str(_env("KOVAN_WHISPER_MODEL", WHISPER_MODEL_VARSAYILAN)),
        "hata": None, "atlandi": True, "neden": neden, "gecen_sn": 0.0, "segmentler": [],
        "vad": None,
    }


def transkripsiyon(path, model_adi=None, dil=None) -> dict:
    """Ses/video dosyasını faster-whisper ile metne döker (hiç istisna fırlatmaz).

    Dönüş: {"metin","dil","dil_olasilik","segment_sayisi","sure_sn","model","hata","atlandi",
            "neden","gecen_sn","segmentler","vad"}
      - atlandi=True: KOVAN_MEDYA_TRANSKRIPSIYON kapalı (neden) ya da faster-whisper kurulu değil
        (hata="faster-whisper kurulu değil", neden). Bu bir hata değildir.
      - hata: model yüklenemedi/indirilemedi ya da transcribe hatası (atlandi=False).
      - metin boş + hata yok + atlandi değil → konuşma algılanmadı (müzik/sessizlik).
      - sure_sn: ses süresi (info.duration; yoksa son segment sonu); gecen_sn: işleme süresi (sn).
      - segmentler: [{"bas": sn, "son": sn, "metin": str}, ...] (zaman damgalı).
      - vad: vad_filter kullanılabildi mi (onnxruntime alt süreç probu; yoksa vad_filter=False).
    Model ilk çağrıda indirilir/yüklenir (KOVAN_WHISPER_MODEL, varsayılan "small"), `_MODEL_CACHE`
    ile aynı süreçte tekrar yüklenmez.
    """
    t0 = time.time()
    sonuc = {
        "metin": "", "dil": None, "dil_olasilik": None, "segment_sayisi": 0,
        "sure_sn": None,
        "model": str(model_adi or _env("KOVAN_WHISPER_MODEL", WHISPER_MODEL_VARSAYILAN)).strip() or WHISPER_MODEL_VARSAYILAN,
        "hata": None, "atlandi": False, "neden": None, "gecen_sn": None, "segmentler": [],
        "vad": None,
    }
    if not transkripsiyon_acik():
        sonuc["atlandi"] = True
        sonuc["neden"] = "KOVAN_MEDYA_TRANSKRIPSIYON=0 (transkripsiyon kapalı)"
        sonuc["gecen_sn"] = 0.0
        return sonuc
    try:
        from faster_whisper import WhisperModel  # noqa: F401
    except Exception as e:
        sonuc["atlandi"] = True
        sonuc["hata"] = "faster-whisper kurulu değil"
        sonuc["neden"] = f"faster-whisper kurulu değil ({type(e).__name__}: {e})"
        sonuc["gecen_sn"] = round(time.time() - t0, 3)
        return sonuc
    try:
        cihaz = whisper_cihaz()
        compute = str(_env("KOVAN_WHISPER_COMPUTE_TYPE") or
                      ("float16" if cihaz.startswith("cuda") else "int8"))
        indirme = str(whisper_indirme_dizini())
        model = _whisper_model_getir(sonuc["model"], cihaz, compute, indirme)
        vad = vad_kullanilabilir()
        sonuc["vad"] = bool(vad)
        kwargs = {"vad_filter": bool(vad)}
        if dil:
            kwargs["language"] = dil
        segmentler_it, info = model.transcribe(str(path), **kwargs)
        dil_k = getattr(info, "language", None)
        dil_p = getattr(info, "language_probability", None)
        sure = getattr(info, "duration", None)
        seglar, parcalar = [], []
        for seg in segmentler_it:  # generator: tüketmek gerekir (asıl iş burada yapılır)
            metin = (getattr(seg, "text", "") or "").strip()
            bas = _sayi(getattr(seg, "start", None), float)
            son = _sayi(getattr(seg, "end", None), float)
            seglar.append({"bas": bas, "son": son, "metin": metin})
            if metin:
                parcalar.append(metin)
        sonuc["segmentler"] = seglar
        sonuc["segment_sayisi"] = len(seglar)
        sonuc["metin"] = " ".join(parcalar).strip()
        sonuc["dil"] = str(dil_k) if dil_k else None
        if dil_p is not None:
            try:
                sonuc["dil_olasilik"] = round(float(dil_p), 4)
            except (TypeError, ValueError):
                sonuc["dil_olasilik"] = None
        sure_f = _sayi(sure, float)
        if sure_f is None and seglar:
            sonlar = [s["son"] for s in seglar if s.get("son") is not None]
            sure_f = max(sonlar) if sonlar else None
        sonuc["sure_sn"] = round(sure_f, 3) if sure_f is not None else None
    except Exception as e:
        sonuc["hata"] = f"{type(e).__name__}: {e}"
        sonuc["metin"] = ""
        sonuc["segmentler"] = []
        sonuc["segment_sayisi"] = 0
    finally:
        sonuc["gecen_sn"] = round(time.time() - t0, 3)
    return sonuc


# --------------------------------------------------------------------------- #
# Markdown + meta
# --------------------------------------------------------------------------- #
def _redakte(metin: str):
    """Gizlilik süzgeci varsa uygula; (metin, bulgu_sayısı)."""
    try:
        import gizlilik_tara
        r = gizlilik_tara.redakte(metin)
        return r.get("metin", metin), int(r.get("toplam", 0) or 0)
    except Exception:
        return metin, 0


def tr_durum(tr) -> str:
    """Transkripsiyon sonucundan özet durum: ok | bos | atlandi | hata."""
    if not tr:
        return "atlandi"
    if tr.get("atlandi"):
        return "atlandi"
    if tr.get("hata"):
        return "hata"
    if (tr.get("metin") or "").strip():
        return "ok"
    return "bos"


def _zaman_damgasi(sn) -> str:
    """Saniye → '[mm:ss]' biçimi için 'mm:ss' (saatler dakikaya eklenir; ör. 65:03)."""
    try:
        s = float(sn)
    except (TypeError, ValueError):
        return "??:??"
    if s < 0:
        s = 0.0
    toplam = int(s + 0.5)  # yarım yukarı yuvarlama (4.5 → 00:05; round() bankacı yuvarlar)
    dk, sn_k = divmod(toplam, 60)
    return f"{dk:02d}:{sn_k:02d}"


def _tr_baslik_satiri(tr: dict) -> str:
    """'_dil: tr (olasılık 0.98) · model: small · süre: 1.0 sn · 1 segment_' satırı."""
    parcalar = []
    dil = tr.get("dil")
    dil_m = f"dil: {dil}" if dil else "dil: bilinmiyor"
    oran = tr.get("dil_olasilik")
    if oran is not None:
        try:
            dil_m += f" (olasılık {float(oran):.2f})"
        except (TypeError, ValueError):
            pass
    parcalar.append(dil_m)
    parcalar.append(f"model: {tr.get('model') or '?'}")
    sure = tr.get("sure_sn")
    try:
        sure_m = f"süre: {float(sure):.1f} sn" if sure is not None else "süre: bilinmiyor"
    except (TypeError, ValueError):
        sure_m = "süre: bilinmiyor"
    parcalar.append(sure_m)
    parcalar.append(f"{int(tr.get('segment_sayisi') or 0)} segment")
    return "_" + " · ".join(parcalar) + "_"


def _tr_bolumu(tr) -> list:
    """`## Ses transkripsiyonu` bölümü satırları (tr: transkripsiyon() sonucu ya da None)."""
    satirlar = ["## Ses transkripsiyonu", ""]
    durum = tr_durum(tr)
    if durum == "atlandi":
        neden = (tr or {}).get("neden") or (tr or {}).get("hata") or "transkripsiyon çalıştırılmadı"
        satirlar.append(f"Transkripsiyon yapılmadı: {neden}")
        return satirlar
    if durum == "hata":
        satirlar.append(f"Transkripsiyon yapılmadı: {tr.get('hata')}")
        return satirlar
    satirlar.append(_tr_baslik_satiri(tr))
    satirlar.append("")
    if durum == "bos":
        satirlar.append("konuşma algılanmadı (müzik/sessizlik olabilir)")
        return satirlar
    seglar = tr.get("segmentler") or []
    yazildi = False
    for s in seglar:
        metin = str((s or {}).get("metin") or "").strip()
        if not metin:
            continue
        satirlar.append(f"[{_zaman_damgasi((s or {}).get('bas'))} → {_zaman_damgasi((s or {}).get('son'))}] {metin}")
        yazildi = True
    if not yazildi:
        satirlar.append(str(tr.get("metin") or "").strip())
    return satirlar


def _sn_metni(sure) -> str:
    """Süreyi '125.4 sn (2 dk 5.4 sn)' biçiminde yazar; yoksa 'bilinmiyor'."""
    if sure is None:
        return "bilinmiyor"
    try:
        s = float(sure)
    except (TypeError, ValueError):
        return "bilinmiyor"
    kisa = f"{s:.2f}".rstrip("0").rstrip(".") or "0"
    metin = f"{kisa} sn"
    if s >= 3600:
        sa = int(s // 3600)
        dk = int((s - sa * 3600) // 60)
        sn = s - sa * 3600 - dk * 60
        metin += f" ({sa} sa {dk} dk {sn:.1f} sn)"
    elif s >= 60:
        dk = int(s // 60)
        sn = s - dk * 60
        metin += f" ({dk} dk {sn:.1f} sn)"
    return metin


def _boyut_metni(bayt) -> str:
    if bayt is None:
        return "bilinmiyor"
    try:
        b = int(bayt)
    except (TypeError, ValueError):
        return "bilinmiyor"
    if b >= 1024 * 1024:
        return f"{b} bayt (~{b / (1024 * 1024):.2f} MB)"
    if b >= 1024:
        return f"{b} bayt (~{b / 1024:.1f} KB)"
    return f"{b} bayt"


def _bit_hizi_metni(br) -> str:
    if br is None:
        return "bilinmiyor"
    try:
        v = int(br)
    except (TypeError, ValueError):
        return "bilinmiyor"
    return f"{v} b/s (~{v / 1000:.0f} kbps)"


def _video_satiri(video: dict) -> str:
    codec = video.get("codec") or "?"
    w, h = video.get("width"), video.get("height")
    boyut = f"{w if w is not None else '?'}x{h if h is not None else '?'}"
    metin = f"- Video: {codec} {boyut}"
    fps = video.get("fps")
    if fps is None:
        fps = _fps_coz(video.get("avg_frame_rate"))
    if fps is not None:
        metin += f", {float(fps):g} fps"
    return metin


def _ses_satiri(audio: dict) -> str:
    codec = audio.get("codec") or "?"
    kanal = audio.get("channels")
    kanal_m = f"{kanal} kanal" if kanal is not None else "? kanal"
    sr = audio.get("sample_rate")
    sr_m = f"{sr} Hz" if sr is not None else "? Hz"
    metin = f"- Ses: {codec}, {kanal_m}, {sr_m}"
    if audio.get("channel_layout"):
        metin += f" ({audio['channel_layout']})"
    return metin


def _etiket_satiri(etiketler: dict) -> str:
    if not etiketler:
        return "- Etiketler: yok"
    anahtarlar = [k for k in _ETIKET_SIRASI if k in etiketler]
    anahtarlar += sorted(k for k in etiketler if k not in _ETIKET_SIRASI)
    return "- Etiketler: " + "; ".join(f"{k}={etiketler[k]}" for k in anahtarlar)


def md_kur(slug: str, ad: str, bilgi, meta: dict):
    """Medya bilgisinden cleaned md + meta üretir.

    bilgi: ffprobe_bilgi() sözlüğü ya da None (ffprobe yok/başarısız → "çıkarılamadı" sayfası).
    meta: {"ext", ("boyut"), ("sha256"), ("tr")} — "tr": transkripsiyon() sonucu (yoksa
      "Transkripsiyon yapılmadı: transkripsiyon çalıştırılmadı").
    Dönüş: (md_metni, yeni_meta) — `<!-- s.1 -->` tekil, gizlilik süzgeci uygulanmış; yeni_meta
      "transkripsiyon" özeti: {"durum","dil","model","kar","segment","sure_sn",...}.
    """
    meta = meta or {}
    ad = str(ad or slug)
    satirlar = ["<!-- s.1 -->", f"# {ad}", "", "## Medya bilgisi", ""]
    if bilgi:
        satirlar.append(f"- Süre: {_sn_metni(bilgi.get('sure_sn'))}")
        bicim = bilgi.get("format_name") or "bilinmiyor"
        if bilgi.get("format_long_name"):
            bicim += f" ({bilgi['format_long_name']})"
        satirlar.append(f"- Biçim: {bicim}")
        satirlar.append(f"- Bit hızı: {_bit_hizi_metni(bilgi.get('bit_rate'))}")
        boyut = bilgi.get("size")
        if boyut is None:
            boyut = meta.get("boyut")
        satirlar.append(f"- Boyut: {_boyut_metni(boyut)}")
        if bilgi.get("video"):
            satirlar.append(_video_satiri(bilgi["video"]))
        elif str(meta.get("ext") or "").lower() in VIDEO_UZANTILARI:
            satirlar.append("- Video: yok (video akışı bulunamadı)")
        if bilgi.get("audio"):
            satirlar.append(_ses_satiri(bilgi["audio"]))
        else:
            satirlar.append("- Ses: yok (ses akışı bulunamadı)")
        satirlar.append(_etiket_satiri(bilgi.get("tags") or {}))
    else:
        satirlar.append("ffprobe bulunamadı/başarısız — medya üstverisi çıkarılamadı; "
                        "dosya adı/boyut/sha256 kayda geçirildi.")
        satirlar.append("")
        satirlar.append(f"- Dosya adı: {ad}")
        satirlar.append(f"- Uzantı: {meta.get('ext') or ''}")
        satirlar.append(f"- Boyut: {_boyut_metni(meta.get('boyut'))}")
        satirlar.append(f"- SHA-256: {meta.get('sha256') or 'bilinmiyor'}")
    tr = meta.get("tr")
    satirlar.append("")
    satirlar.extend(_tr_bolumu(tr))
    metin = "\n".join(satirlar).rstrip() + "\n"
    metin, kirmizi = _redakte(metin)
    durum = tr_durum(tr)
    try:
        temiz_tr, _ = _redakte(str((tr or {}).get("metin") or ""))
        kar = len(temiz_tr.strip())
    except Exception:
        kar = len(str((tr or {}).get("metin") or "").strip())
    tr_ozet = {
        "durum": durum,
        "dil": (tr or {}).get("dil"),
        "model": (tr or {}).get("model"),
        "kar": kar,
        "segment": int((tr or {}).get("segment_sayisi") or 0),
        "sure_sn": (tr or {}).get("sure_sn"),
    }
    if tr and tr.get("gecen_sn") is not None:
        tr_ozet["gecen_sn"] = tr.get("gecen_sn")
    if tr and tr.get("hata"):
        tr_ozet["hata"] = tr.get("hata")
    if tr and tr.get("neden"):
        tr_ozet["neden"] = tr.get("neden")
    yeni_meta = {
        "kind": "media",
        "ext": meta.get("ext", ""),
        "sure_sn": bilgi.get("sure_sn") if bilgi else None,
        "format": bilgi.get("format_name") if bilgi else None,
        "ffprobe": bool(bilgi),
        "video": bilgi.get("video") if bilgi else None,
        "audio": bilgi.get("audio") if bilgi else None,
        "redacted": kirmizi,
        "sayfa": 1,
        "transkripsiyon": tr_ozet,
    }
    if meta.get("boyut") is not None:
        yeni_meta["boyut"] = meta.get("boyut")
    if meta.get("sha256"):
        yeni_meta["sha256"] = meta.get("sha256")
    return metin, yeni_meta


# --------------------------------------------------------------------------- #
# Toplu işleme
# --------------------------------------------------------------------------- #
def _slug_temizle(name: str) -> str:
    """metin_donustur.slugify (varsa) ya da yerel eşdeğeri; boşsa 'medya'."""
    try:
        from metin_donustur import slugify
        s = slugify(name)
        if s:
            return s
    except Exception:
        pass
    t = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
                       "Ç": "c", "Ğ": "g", "İ": "i", "I": "i", "Ö": "o", "Ş": "s", "Ü": "u"})
    s = re.sub(r"[^a-z0-9]+", "-", str(name or "").strip().lower().translate(t)).strip("-")
    return s or "medya"


def _slug_ata(src: Path, kullanilan: set, diger_sluglar: set) -> str:
    base = _slug_temizle(src.stem)
    aday, i = base, 2
    while aday in kullanilan or aday in diger_sluglar:
        aday = f"{base}-{i}"
        i += 1
    kullanilan.add(aday)
    return aday


def _dosya_ozeti(path: Path):
    """(boyut, sha256 hex) — parça parça okur."""
    h = hashlib.sha256()
    boyut = 0
    with open(path, "rb") as f:
        while True:
            parca = f.read(1024 * 1024)
            if not parca:
                break
            boyut += len(parca)
            h.update(parca)
    return boyut, h.hexdigest()


def _guncel_mi(md: Path, src: Path) -> bool:
    """Resume ölçütü: md var + boş değil + mtime >= src mtime + _meta.json kind == "media"."""
    try:
        if not (md.is_file() and md.stat().st_size > 0 and md.stat().st_mtime >= src.stat().st_mtime):
            return False
        meta_p = md.parent / "_meta.json"
        if not meta_p.is_file():
            return False
        m = json.loads(meta_p.read_text(encoding="utf-8"))
        return isinstance(m, dict) and m.get("kind") == "media"
    except Exception:
        return False


def isle(space: Path, redo: bool = False, sessiz: bool = False) -> dict:
    """sources/raw içindeki medya dosyalarını cleaned/<slug>/<slug>.md (kind=media) olarak işler.

    Hiç istisna fırlatmaz; bozuk dosya/ffprobe hatası koşuyu öldürmez (çıkarılamadı sayfası +
    hatali sayacı). Resume: md güncel + meta kind=media ise atla.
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
        say("medya_donustur: sources/raw yok (no-op)")
        return n
    try:
        kaynaklar = sorted((p for p in raw.iterdir() if p.is_file() and p.suffix.lower() in DESTEKLENEN),
                           key=lambda p: p.name.lower())
    except OSError as e:
        say(f"medya_donustur: sources/raw okunamadı: {e}")
        return n
    if not kaynaklar:
        say("medya_donustur: medya dosyası yok (no-op)")
        return n
    # başka hatların slug'larıyla çakışmama: raw'daki medya olmayan dosyaların slug'ları
    # (mevcut cleaned klasörleri engel değil — aynı kaynak için resume aynı slug'ı bulmalı)
    diger = set()
    try:
        for p in raw.iterdir():
            if p.is_file() and p.suffix.lower() not in DESTEKLENEN:
                try:
                    diger.add(_slug_temizle(p.stem))
                except Exception:
                    pass
    except OSError:
        pass

    csv_path = logs / "medya_donustur.csv"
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
            if not redo and _guncel_mi(md, src):
                n["atlanan"] += 1
                kaydet(src.name, slug, "atlandi")
                say(f"ATLA (guncel): {src.name}")
                continue
            boyut, ozet = _dosya_ozeti(src)
            meta_gir = {"ext": src.suffix.lower(), "boyut": boyut, "sha256": ozet}
            try:
                bilgi = ffprobe_bilgi(src)
            except Exception:
                bilgi = None
            if bilgi:
                # transkripsiyon: ses akışı varsa (video dahil) faster-whisper; yoksa atla (neden yazılır)
                if bilgi.get("audio"):
                    try:
                        tr = transkripsiyon(src)
                    except Exception as e:  # transkripsiyon asla sayfayı düşürmesin
                        tr = tr_atlandi("transkripsiyon hatası")
                        tr["atlandi"] = False
                        tr["hata"] = f"{type(e).__name__}: {e}"
                    if not isinstance(tr, dict):
                        tr = tr_atlandi("transkripsiyon sonucu yok")
                else:
                    tr = tr_atlandi("ses akışı yok")
                meta_gir["tr"] = tr
                md_metni, meta2 = md_kur(slug, src.name, bilgi, meta_gir)
                meta2["medya"] = "ok"
                n["islenen"] += 1
                t_ozet = meta2.get("transkripsiyon") or {}
                t_durum = t_ozet.get("durum")
                gecen = t_ozet.get("gecen_sn")
                note = f"süre={_sn_metni(bilgi.get('sure_sn'))}; transkripsiyon={t_durum}"
                if gecen is not None and t_durum in ("ok", "bos", "hata"):
                    note += f" ({gecen} sn)"
                kaydet(src.name, slug, "ok", note)
                say(f"OK: {src.name} -> cleaned/{slug}/{slug}.md ({note})")
                if not tr.get("atlandi"):
                    say(f"  transkripsiyon: durum={t_durum} dil={tr.get('dil')} model={tr.get('model')} "
                        f"segment={tr.get('segment_sayisi')} gecen={tr.get('gecen_sn')} sn")
            else:
                meta_gir["tr"] = tr_atlandi("ffprobe başarısız — medya bilgisi yok")
                md_metni, meta2 = md_kur(slug, src.name, None, meta_gir)
                meta2["medya"] = "cikarilamadi"
                n["hatali"] += 1
                note = "ffprobe yok/başarısız: medya bilgisi çıkarılamadı"
                kaydet(src.name, slug, "hata", note)
                say(f"HATA {src.name}: {note}")
            md.parent.mkdir(parents=True, exist_ok=True)
            md.write_text(md_metni, encoding="utf-8", newline="\n")
            (md.parent / "_meta.json").write_text(
                json.dumps(meta2, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        except Exception as e:  # bozuk dosya koşuyu öldürmez
            n["hatali"] += 1
            kaydet(src.name, slug, "hata", f"{type(e).__name__}: {e}")
            say(f"HATA {src.name}: {type(e).__name__}: {e}")
    if csv_f is not None:
        try:
            csv_f.close()
        except OSError:
            pass
    say(f"MEDYA DONUSTUR: islenen={n['islenen']} atlanan={n['atlanan']} hatali={n['hatali']}")
    return n


def main(argv=None) -> int:
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(
        description="KOVAN ses/video → medya bilgisi sayfası (ffprobe + faster-whisper transkripsiyonu)")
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
        print(f"HATA: space klasörü bulunamadı: {space}", file=sys.stderr)
        return 2
    isle(space, redo=args.redo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

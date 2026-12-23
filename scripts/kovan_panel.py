# -*- coding: utf-8 -*-
"""KOVAN Panel — hafif, stdlib tabanlı yerel arayüz (tarayıcıdan durum + kuyruk + yükleme).

Ne yapar
--------
- `http://127.0.0.1:8090/` adresinde tek sayfalık, çevrimdışı (CDN'siz) bir panel açar:
  * Kuyruk: inbox'ta bekleyen dosyalar/klasörler, öğütücü kilidi, son turun aşamaları,
    işlenme oranı (%), son hatalar.
  * Kaynaklar: CPU, RAM, GPU (varsa nvidia-smi), disk, çalışan KOVAN Python süreçleri.
  * Çıktılar: manifest.json'dan eser/chunk/varlık/ilişki/kart (+sembol/tablo/slayt/repo/kod),
    tür dağılımı, sayfaya eşleşen kenar %, kart→sayfa %, dosya boyutları, katmanlar, eser listesi.
  * Yükleme: her tür dosya (çoklu seçim, sürükle-bırak) ve klasör (web tarayıcının
    `webkitdirectory` özelliğiyle; klasör yapısı korunur → `inbox/<klasör>/...` → repo adayı)
    ve yapıştırılan metin (`inbox/yapistir-*.txt`) kuyruğa (`<space>/inbox/`) yazılır.
    Sunucu uzantıya göre REDDETMEZ; sınıflandırmayı öğütücü (`kovan_grind.py`) yapar.
- Yalnız stdlib (+ isteğe bağlı `psutil`, `nvidia-smi`) kullanır; GPU/model yüklemez; space'e
  yalnız `inbox/` altına dosya yazar (HTTP yükleme yolu). Varsayılan bağlantı 127.0.0.1'dir.

Güvenlik (H11 — bkz. docs/panel.md)
-----------------------------------
  * Host/Origin denetimi: yalnız `127.0.0.1:<port>` / `localhost:<port>` (ve --izinli-host /
    KOVAN_PANEL_IZINLI_HOST ile yapılandırılmış adlar). Yabancı Host veya Origin → 403
    (tarayıcı dışı istemcide Origin başlığı yoksa kabul edilir; Sec-Fetch-Site: cross-site → 403).
  * Oturum anahtarı (CSRF): açılışta rastgele üretilir (`--anahtar` / KOVAN_PANEL_ANAHTAR sabitler),
    HTML sayfasına gömülür; `/api/*` istekleri anahtarı `X-Kovan-Anahtar` başlığı, `?anahtar=`
    sorgu parametresi veya `kovan_panel_anahtar` çereziyle taşımalıdır; yoksa/yanlışsa 401.
  * Boyut sınırı: varsayılan 200 MB (`--max-boyut <MB>` / KOVAN_PANEL_MAX_BOYUT_MB). Content-Length
    sınırı aşıyorsa yazmadan 413; akış sırasında aşılırsa kesilir ve geçici dosya silinir.
  * Eksik yükleme: gövde Content-Length'ten kısa gelirse (istemci kesti) 400 + geçici dosya silinir;
    Content-Length yok / chunked / geçersizse 411/400. Eksik gövdeye asla "başarılı" denmez.
  * Dosya adı: `..`, mutlak yol, sürücü öneki, Windows'a özel karakterler ve ayrılmış adlar (CON,
    NUL, COM1…) temizlenir; baştaki nokta korunur (`.env` gizli kalır; gizlilik_tara yakalar).

Kullanım
--------
  python scripts/kovan_panel.py [--space <space>] [--port 8090] [--host 127.0.0.1]
       [--anahtar <metin>] [--max-boyut <MB>] [--izinli-host <ad> ...]
  (space verilmezse: KOVAN_SPACE → KOVAN_SPACES_DIR/ ilk config.yaml'lı klasör)
"""
from __future__ import annotations

import argparse
import html as _html
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

SURUM = "kovan-panel/2"
ASAMA_SIRASI = ("intake", "verify", "convert", "vector", "graph", "norm", "cards", "pack")
_YASAK_KAR = re.compile(r'[\x00-\x1f<>:"|?*]')
_AYRILMIS_AD = re.compile(r"^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?$", re.I)
ANAHTAR_BASLIK = "X-Kovan-Anahtar"
ANAHTAR_CEREZ = "kovan_panel_anahtar"
ANAHTAR_ENV = "KOVAN_PANEL_ANAHTAR"
MAX_BOYUT_ENV = "KOVAN_PANEL_MAX_BOYUT_MB"
IZINLI_HOST_ENV = "KOVAN_PANEL_IZINLI_HOST"
MAX_BOYUT_VARSAYILAN = 200 * 1024 * 1024  # 200 MB
IZINLI_HOST_VARSAYILAN = ("127.0.0.1", "localhost")


class YarimYukleme(Exception):
    """Gövde Content-Length'ten kısa geldi (istemci kesti / bağlantı kapandı)."""


class BoyutAsimi(Exception):
    """Akış sırasında yükleme boyutu sınırı aşıldı."""

_CACHE: dict = {}
_CACHE_KILIT = threading.Lock()
_GPU = {"zaman": 0.0, "deger": {"var": False}}


# --------------------------------------------------------------------------- #
# Küçük yardımcılar
# --------------------------------------------------------------------------- #
def _simdi() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def space_bul(arg=None) -> Path:
    """--space > KOVAN_SPACE > KOVAN_SPACES_DIR (veya runtime/spaces) altındaki ilk petek."""
    if arg:
        p = Path(arg).expanduser()
    elif os.environ.get("KOVAN_SPACE"):
        p = Path(os.environ["KOVAN_SPACE"]).expanduser()
    else:
        kok = Path(os.environ.get("KOVAN_SPACES_DIR")
                   or (Path(__file__).resolve().parent.parent / "spaces")).expanduser()
        p = None
        if kok.is_dir():
            try:
                for d in sorted(kok.iterdir()):
                    if d.is_dir() and (d / "config.yaml").is_file():
                        p = d
                        break
            except OSError:
                p = None
        if p is None:
            p = Path.cwd()
    try:
        return p.resolve()
    except OSError:
        return p.absolute()


def _say(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _json(p: Path, varsayilan=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return varsayilan


def _mb(bayt) -> float:
    try:
        return round(float(bayt) / 1048576.0, 1)
    except (TypeError, ValueError):
        return 0.0


def _dosya_mb(p: Path) -> float:
    try:
        return _mb(p.stat().st_size)
    except OSError:
        return 0.0


def _dizin_mb(p: Path, ttl: float = 20.0) -> float:
    if not p.is_dir():
        return 0.0
    simdi = time.time()
    anahtar = ("dizin", str(p))
    with _CACHE_KILIT:
        kayit = _CACHE.get(anahtar)
        if kayit and simdi - kayit[0] < ttl:
            return kayit[1]
    toplam = 0
    try:
        for kok, _d, dosyalar in os.walk(p):
            for f in dosyalar:
                try:
                    toplam += os.path.getsize(os.path.join(kok, f))
                except OSError:
                    pass
    except OSError:
        pass
    deger = _mb(toplam)
    with _CACHE_KILIT:
        _CACHE[anahtar] = (simdi, deger)
    return deger


def _satir_sayi(p: Path, ttl: float = 15.0):
    if not p.is_file():
        return None
    try:
        st = p.stat()
    except OSError:
        return None
    simdi = time.time()
    anahtar = ("satir", str(p), st.st_mtime_ns, st.st_size)
    with _CACHE_KILIT:
        kayit = _CACHE.get(anahtar)
        if kayit and simdi - kayit[0] < ttl:
            return kayit[1]
    n = 0
    try:
        with open(p, "rb") as f:
            for satir in f:
                if satir.strip():
                    n += 1
    except OSError:
        return None
    with _CACHE_KILIT:
        _CACHE[anahtar] = (simdi, n)
    return n


def _pid_var(pid) -> bool:
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    try:
        import psutil
        return psutil.pid_exists(pid)
    except Exception:
        return False


# --------------------------------------------------------------------------- #
# Kaynaklar (CPU / RAM / GPU / disk / süreçler)
# --------------------------------------------------------------------------- #
def _gpu_bilgi(ttl: float = 4.0) -> dict:
    simdi = time.time()
    if simdi - _GPU["zaman"] < ttl:
        return _GPU["deger"]
    deger = {"var": False}
    exe = shutil.which("nvidia-smi")
    if exe:
        try:
            r = subprocess.run(
                [exe, "--query-gpu=utilization.gpu,memory.used,memory.total",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=1.5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode == 0 and r.stdout.strip():
                par = [x.strip() for x in r.stdout.strip().splitlines()[0].split(",")]
                deger = {"var": True, "kullanim_yuzde": float(par[0]),
                         "vram_mb": float(par[1]), "vram_toplam_mb": float(par[2])}
        except Exception:
            deger = {"var": False}
    _GPU["zaman"] = simdi
    _GPU["deger"] = deger
    return deger


def _script_etiketi(cmd) -> str:
    for x in cmd:
        if x.lower().endswith(".py"):
            return Path(x).name
    return " ".join(cmd[-2:])[:60] if cmd else "python"


def _kaynaklar(space: Path) -> dict:
    bilgi = {"psutil": False, "cpu_yuzde": None, "ram": None, "disk": None,
             "gpu": _gpu_bilgi(), "surecler": []}
    try:
        import psutil
    except Exception:
        return bilgi
    bilgi["psutil"] = True
    try:
        bilgi["cpu_yuzde"] = round(float(psutil.cpu_percent(interval=0.1)), 1)
    except Exception:
        pass
    try:
        vm = psutil.virtual_memory()
        bilgi["ram"] = {"kullanilan_gb": round((vm.total - vm.available) / 1073741824, 2),
                        "toplam_gb": round(vm.total / 1073741824, 2), "yuzde": round(float(vm.percent), 1)}
    except Exception:
        pass
    try:
        du = psutil.disk_usage(str(space))
        bilgi["disk"] = {"bos_gb": round(du.free / 1073741824, 1),
                         "toplam_gb": round(du.total / 1073741824, 1),
                         "kullanilan_yuzde": round(float(du.percent), 1)}
    except Exception:
        pass
    surecler = []
    tek: dict = {}
    bizim_scriptler = {x.name for x in Path(__file__).resolve().parent.glob("*.py")}
    try:
        for p in psutil.process_iter(["pid", "name", "cmdline", "memory_info", "cpu_times"]):
            try:
                ad = (p.info.get("name") or "").lower()
                if "python" not in ad:
                    continue
                cmd = p.info.get("cmdline") or []
                etiket = _script_etiketi(cmd)
                if etiket not in bizim_scriptler:
                    continue
                mi = p.info.get("memory_info")
                ct = p.info.get("cpu_times")
                kayit = {"pid": p.info["pid"], "script": etiket,
                         "ram_mb": round((mi.rss if mi else 0) / 1048576, 0),
                         "cpu_sn": round((ct.user + ct.system) if ct else 0, 0)}
                # venv başlatıcı stub'ı ile gerçek yorumlayıcı aynı script için iki kez görünür:
                # her script adı için en yüksek RAM'li süreci tut (tekrarları gizle)
                anahtar = etiket
                eski = tek.get(anahtar)
                if eski is None or kayit["ram_mb"] > eski["ram_mb"]:
                    tek[anahtar] = kayit
            except Exception:
                continue
    except Exception:
        pass
    surecler = sorted(tek.values(), key=lambda x: -x["ram_mb"])
    bilgi["surecler"] = surecler[:8]
    return bilgi


# --------------------------------------------------------------------------- #
# Kuyruk
# --------------------------------------------------------------------------- #
def _kuyruk(space: Path) -> dict:
    inbox = space / "inbox"
    logs = space / "outputs" / "logs"
    dosyalar, klasorler = [], []
    if inbox.is_dir():
        try:
            ogeler = sorted(inbox.iterdir(), key=lambda x: x.name.lower())
        except OSError:
            ogeler = []
        for p in ogeler:
            if p.name.startswith(("_", ".")):
                continue
            if p.is_dir():
                try:
                    n = sum(1 for x in p.rglob("*") if x.is_file())
                except OSError:
                    n = 0
                klasorler.append({"ad": p.name, "dosya": n, "boyut_mb": _dizin_mb(p, ttl=5.0)})
            elif p.is_file():
                try:
                    dosyalar.append({"ad": p.name, "boyut_mb": _mb(p.stat().st_size),
                                     "zaman": time.strftime("%H:%M", time.localtime(p.stat().st_mtime))})
                except OSError:
                    pass
    bekleyen = len(dosyalar) + len(klasorler)

    # öğütücü kilidi
    kilit_yol = logs / "grind.lock"
    kilit_canli = False
    kilit_pid = None
    if kilit_yol.is_file():
        t = _say(kilit_yol).strip()
        try:
            j = json.loads(t)
            kilit_pid = j.get("pid") if isinstance(j, dict) else None
        except Exception:
            m = re.search(r"\d+", t)
            kilit_pid = int(m.group()) if m else None
        kilit_canli = _pid_var(kilit_pid) if kilit_pid else True

    st = _json(logs / "grind_status.json", {}) or {}
    if not isinstance(st, dict):
        st = {}
    current = st.get("current_stage")
    pid_canli = _pid_var(st.get("pid")) if st.get("pid") else False
    grinder_calisiyor = bool(kilit_canli or (pid_canli and current not in (None, "")))

    ham = st.get("stages") if isinstance(st.get("stages"), dict) else {}
    asamalar = []
    ok_s, den_s = 0, 0
    for ad in ASAMA_SIRASI:
        if ad in ham:
            v = ham.get(ad) or {}
            durum = "ok" if v.get("ok") else "hata"
            den_s += 1
            ok_s += 1 if durum == "ok" else 0
            asamalar.append({"ad": ad, "durum": durum, "not": str(v.get("note") or "")[:140]})
        elif grinder_calisiyor and current == ad:
            asamalar.append({"ad": ad, "durum": "calisiyor", "not": ""})
    if grinder_calisiyor:
        son_tur_yuzde = round(100.0 * ok_s / max(1, len(ASAMA_SIRASI)), 1)
    elif den_s:
        son_tur_yuzde = round(100.0 * ok_s / den_s, 1)
    else:
        son_tur_yuzde = 0.0

    cleaned = space / "cleaned"
    eser = 0
    if cleaned.is_dir():
        try:
            eser = sum(1 for d in cleaned.iterdir()
                       if d.is_dir() and (d / f"{d.name}.md").is_file())
        except OSError:
            eser = 0
    toplam = eser + bekleyen
    kuyruk_yuzde = round(100.0 * eser / toplam, 1) if toplam else 100.0

    raw = space / "sources" / "raw"
    raw_dosya = 0
    if raw.is_dir():
        try:
            raw_dosya = sum(1 for p in raw.iterdir()
                            if p.is_file() and not p.name.startswith(("_", ".")))
        except OSError:
            raw_dosya = 0

    hatalar = st.get("recent_errors") if isinstance(st.get("recent_errors"), list) else []
    return {
        "inbox_bekleyen": bekleyen,
        "inbox_dosyalar": dosyalar[:60],
        "inbox_klasorler": klasorler[:20],
        "grinder_calisiyor": bool(grinder_calisiyor),
        "kilit_pid": kilit_pid,
        "son_tur": {
            "cycle": st.get("cycle"), "mode": st.get("mode"), "updated_at": st.get("updated_at"),
            "current_stage": current, "pid": st.get("pid"),
        },
        "asamalar": asamalar,
        "son_tur_yuzde": son_tur_yuzde,
        "kuyruk_yuzde": kuyruk_yuzde,
        "eser_sayisi": eser,
        "raw_dosya": raw_dosya,
        "son_hatalar": [str(x)[:200] for x in hatalar[-6:]],
    }


# --------------------------------------------------------------------------- #
# Çıktılar
# --------------------------------------------------------------------------- #
def _tsv_edge(p: Path):
    """edge_pages.tsv → (satır, eşleşen, yüzde) veya None."""
    if not p.is_file():
        return None
    try:
        st = p.stat()
    except OSError:
        return None
    simdi = time.time()
    anahtar = ("edge", str(p), st.st_mtime_ns, st.st_size)
    with _CACHE_KILIT:
        kayit = _CACHE.get(anahtar)
        if kayit and simdi - kayit[0] < 30:
            return kayit[1]
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            hdr = f.readline().rstrip("\n").split("\t")
            mi = hdr.index("match_len") if "match_len" in hdr else None
            n, ok = 0, 0
            for satir in f:
                if not satir.strip():
                    continue
                n += 1
                if mi is not None:
                    par = satir.rstrip("\n").split("\t")
                    if len(par) > mi and par[mi].strip() not in ("", "0"):
                        ok += 1
        deger = {"satir": n, "eslesen": ok, "yuzde": round(100.0 * ok / n, 1) if n else 0.0}
    except OSError:
        deger = None
    with _CACHE_KILIT:
        _CACHE[anahtar] = (simdi, deger)
    return deger


def _ciktilar(space: Path) -> dict:
    idx = space / "index"
    logs = space / "outputs" / "logs"
    vec = idx / "vector"
    fc = idx / "fact_cards"
    mf = _json(space / "manifest.json", None)
    mf = mf if isinstance(mf, dict) else None

    if mf:
        counts = dict(mf.get("counts") or {})
        kinds = dict(mf.get("kinds") or {})
        layers_raw = mf.get("layers") or {}
        kitaplar = []
        for b in (mf.get("books") or []):
            if not isinstance(b, dict):
                continue
            kitaplar.append({"slug": b.get("slug", "?"), "kind": b.get("kind", "book"),
                             "chunks": b.get("chunks") or 0, "pages": b.get("pages") or 0,
                             "symbols": b.get("symbols") or 0, "sheets": b.get("sheets") or 0,
                             "slides": b.get("slides") or 0,
                             "has_raw_pdf": bool(b.get("has_raw_pdf"))})
        uretim = mf.get("generated_at")
        format_s = mf.get("format_version")
    else:
        # manifest yok: dosyalardan kaba sayım
        eserler = []
        cd = space / "cleaned"
        if cd.is_dir():
            for d in sorted(cd.iterdir()):
                if d.is_dir() and (d / f"{d.name}.md").is_file():
                    meta = _json(d / "_meta.json", {}) or {}
                    eserler.append({"slug": d.name, "kind": meta.get("kind", "book"),
                                    "chunks": 0, "pages": 0, "symbols": meta.get("symbols", 0) or 0,
                                    "sheets": 0, "slides": 0, "has_raw_pdf": False})
        counts = {
            "books": len(eserler),
            "chunks": _satir_sayi(vec / "_all.meta.jsonl") or 0,
            "entities": _satir_sayi(logs / "graph_entities_clean.jsonl") or 0,
            "relations": _satir_sayi(logs / "graph_edges_clean.jsonl") or 0,
            "cards": _satir_sayi(fc / "cards.jsonl") or 0,
            "symbols": 0, "tables": 0, "slides": 0, "repos": 0, "code_files": 0, "code_lines": 0,
        }
        kinds = {}
        for e in eserler:
            kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
        layers_raw = {}
        kitaplar = eserler
        uretim = None
        format_s = None

    katmanlar = []
    if isinstance(layers_raw, dict):
        for ad, v in layers_raw.items():
            if isinstance(v, dict):
                katmanlar.append({"ad": ad, "var": bool(v.get("exists", True)),
                                  "sayi": v.get("count") if v.get("count") is not None else None,
                                  "yol": str(v.get("path") or v.get("files") or "")[:120]})
            else:
                katmanlar.append({"ad": ad, "var": None, "sayi": None, "yol": str(v)[:120]})

    edge = _tsv_edge(idx / "edge_pages.tsv")
    kart_satir_ham = _satir_sayi(fc / "cards.pages.tsv")
    kart_satir = max(0, kart_satir_ham - 1) if kart_satir_ham else kart_satir_ham  # başlık satırı hariç
    kart_sayisi = counts.get("cards") or 0
    kart_yuzde = round(100.0 * kart_satir / kart_sayisi, 1) if kart_satir and kart_sayisi else None

    boyutlar = [
        {"ad": "vector/_all.npy", "mb": _dosya_mb(vec / "_all.npy")},
        {"ad": "vector/_all.meta.jsonl", "mb": _dosya_mb(vec / "_all.meta.jsonl")},
        {"ad": "cards.npy", "mb": _dosya_mb(fc / "cards.npy")},
        {"ad": "cards.jsonl", "mb": _dosya_mb(fc / "cards.jsonl")},
        {"ad": "edge_pages.tsv", "mb": _dosya_mb(idx / "edge_pages.tsv")},
        {"ad": "cleaned/", "mb": _dizin_mb(space / "cleaned")},
        {"ad": "index/", "mb": _dizin_mb(idx)},
        {"ad": "outputs/", "mb": _dizin_mb(space / "outputs")},
        {"ad": "sources/", "mb": _dizin_mb(space / "sources")},
    ]
    return {
        "format": format_s,
        "uretim": uretim,
        "counts": counts,
        "kinds": kinds,
        "kitaplar": kitaplar,
        "katmanlar": katmanlar,
        "sayfali_kenar": edge,
        "kart_sayfa": {"satir": kart_satir, "yuzde": kart_yuzde},
        "boyutlar": boyutlar,
    }


def durum_topla(space) -> dict:
    """Panelin tek JSON yanıtı: space + kuyruk + çıktılar + kaynaklar."""
    space = Path(space)
    return {
        "zaman": _simdi(),
        "panel": SURUM,
        "space": {"ad": space.name, "yol": str(space)},
        "kuyruk": _kuyruk(space),
        "ciktilar": _ciktilar(space),
        "kaynaklar": _kaynaklar(space),
    }


# --------------------------------------------------------------------------- #
# Yükleme (inbox'a güvenli yazım)
# --------------------------------------------------------------------------- #
def _ad_temizle(ad, yedek: str = "dosya.bin") -> str:
    """Tek dosya adı: yol ayırıcılarından yalnız taban ad, yasak karakterler '_', sondaki nokta/boşluk atılır.

    Baştaki nokta KORUNUR ('.env' gizli kalır; 'env' olup gizlilik_tara'yı atlatmaz). Windows'un
    ayrılmış aygıt adları (CON, NUL, COM1…) '_' önekiyle güvenli hale getirilir.
    """
    ad = str(ad or "").replace("\\", "/").split("/")[-1].strip()
    ad = _YASAK_KAR.sub("_", ad).rstrip(" .")
    if ad in ("", ".", ".."):
        ad = yedek
    if _AYRILMIS_AD.match(ad):
        ad = "_" + ad
    if len(ad) > 180:
        kok, uz = os.path.splitext(ad)
        ad = kok[:180 - len(uz)] + uz
    return ad


def _yol_temizle(goreli) -> list:
    parcalar = []
    for x in str(goreli or "").replace("\\", "/").split("/"):
        x = x.strip()
        if x in ("", ".", ".."):
            continue
        x = _YASAK_KAR.sub("_", x).rstrip(" .")
        if x in ("", ".", ".."):
            continue
        if _AYRILMIS_AD.match(x):
            x = "_" + x
        parcalar.append(x[:120])
    return parcalar[:8]


def yukle_kaydet(space, ad, goreli_yol, parcalar, max_boyut=None) -> dict:
    """Dosyayı <space>/inbox altına yazar (her tür kabul; uzantı/İçerik denetimi yok).

    goreli_yol verildiyse (klasör yüklemesi: 'klasor/alt/dosya.ext') klasör yapısı korunur.
    Aynı ad varsa '-2', '-3'… eklenir; yazım geçici dosya + os.replace ile atomiktir.
    max_boyut (bayt) verilirse akış sırasında aşılırsa BoyutAsimi fırlatılır, geçici dosya silinir.
    parcalar üreteci hata fırlatırsa (ör. YarimYukleme) geçici dosya silinir, istisna yukarı gider.
    """
    space = Path(space)
    inbox = (space / "inbox").resolve()
    inbox.mkdir(parents=True, exist_ok=True)
    parcalar_y = _yol_temizle(goreli_yol)
    if parcalar_y:
        ad2 = _ad_temizle(parcalar_y[-1], _ad_temizle(ad))
        hedef_dir = inbox.joinpath(*parcalar_y[:-1]) if len(parcalar_y) > 1 else inbox
    else:
        ad2 = _ad_temizle(ad)
        hedef_dir = inbox
    try:
        hedef_dir.resolve().relative_to(inbox)
    except (ValueError, OSError):
        raise ValueError("geçersiz hedef yol")
    hedef_dir.mkdir(parents=True, exist_ok=True)
    hedef = hedef_dir / ad2
    if hedef.exists():
        kok, uz = os.path.splitext(ad2)
        i = 2
        while (hedef_dir / f"{kok}-{i}{uz}").exists():
            i += 1
        hedef = hedef_dir / f"{kok}-{i}{uz}"
    gecici = hedef_dir / f".panel_{uuid.uuid4().hex}.tmp"
    yazilan = 0
    try:
        with open(gecici, "wb") as w:
            for parca in parcalar:
                if parca:
                    if max_boyut is not None and yazilan + len(parca) > int(max_boyut):
                        raise BoyutAsimi(f"boyut sınırı aşıldı ({yazilan + len(parca)} > {int(max_boyut)} bayt)")
                    w.write(parca)
                    yazilan += len(parca)
        os.replace(gecici, hedef)
    except Exception:
        try:
            gecici.unlink()
        except OSError:
            pass
        raise
    try:
        goreli = str(hedef.relative_to(inbox)).replace("\\", "/")
    except ValueError:
        goreli = hedef.name
    return {"ok": True, "dosya": goreli, "boyut": yazilan}


# --------------------------------------------------------------------------- #
# Güvenlik denetimleri (saf; test edilebilir)
# --------------------------------------------------------------------------- #
def izinli_hostlar_coz(host: str = "127.0.0.1", ek=None) -> set:
    """İzinli Host adları (küçük harf): 127.0.0.1, localhost, --host (0.0.0.0/:: değilse),
    ek liste ve KOVAN_PANEL_IZINLI_HOST (virgülle)."""
    out = set(IZINLI_HOST_VARSAYILAN)
    h = str(host or "").strip().lower()
    if h and h not in ("0.0.0.0", "::", "*"):
        out.add(h.strip("[]"))
    for kaynak in (ek or [], os.environ.get(IZINLI_HOST_ENV, "").split(",")):
        if isinstance(kaynak, str):
            kaynak = [kaynak]
        for x in kaynak:
            x = str(x or "").strip().lower().strip("[]")
            if x:
                out.add(x)
    return out


def host_gecerli(host_basligi, izinli_hostlar, port=None) -> bool:
    """Host başlığı izinli adlardan biri mi (ve verilmişse port dinlenen portla aynı mı)."""
    if not host_basligi or not isinstance(host_basligi, str):
        return False
    h = host_basligi.strip().lower()
    if not h or "," in h or " " in h:
        return False
    if h.startswith("["):
        son = h.find("]")
        if son < 0:
            return False
        ad, kalan = h[1:son], h[son + 1:]
    else:
        if ":" in h:
            ad, _, p = h.rpartition(":")
            kalan = ":" + p
        else:
            ad, kalan = h, ""
    if ad not in izinli_hostlar:
        return False
    if kalan:
        if not kalan.startswith(":"):
            return False
        try:
            p = int(kalan[1:])
        except ValueError:
            return False
        if port is not None and p != int(port):
            return False
    return True


def origin_gecerli(origin, izinli_hostlar, port) -> bool:
    """Origin başlığı: yok → True (tarayıcı dışı istemci); varsa http(s)://<izinli ad>:<port> olmalı."""
    if origin is None:
        return True
    o = str(origin).strip().lower()
    if not o or o == "null":
        return False
    u = urlparse(o)
    if u.scheme not in ("http", "https") or u.username or u.password:
        return False
    ad = (u.hostname or "").lower()
    if ad not in izinli_hostlar:
        return False
    try:
        p = u.port
    except ValueError:
        return False
    if p is None:
        p = 443 if u.scheme == "https" else 80
    if int(p) != int(port):
        return False
    return u.path in ("", "/")


def sayfa_html_uret(anahtar) -> str:
    """HTML'e oturum anahtarını gömer (meta etiketi + JS sabiti)."""
    js = json.dumps(str(anahtar)).replace("</", "<\\/")
    return (SAYFA_HTML.replace("__KOVAN_ANAHTAR_JSON__", js)
            .replace("__KOVAN_ANAHTAR__", _html.escape(str(anahtar), quote=True)))


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
class PanelHandler(BaseHTTPRequestHandler):
    server_version = "KovanPanel/2.0"
    protocol_version = "HTTP/1.1"
    timeout = 60  # yarım kalan istemci bağlantısı sonsuza kadar asılı kalmasın (H11)

    def log_message(self, fmt, *args):  # sessiz (konsol kirlenmesin)
        return

    def _gonder(self, kod: int, govde: bytes, tur: str, kapat: bool = False) -> None:
        self.send_response(kod)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(govde)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if kapat:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        try:
            self.wfile.write(govde)
        except OSError:
            pass

    def _json_gonder(self, kod: int, nesne, kapat: bool = False) -> None:
        self._gonder(kod, json.dumps(nesne, ensure_ascii=False).encode("utf-8"),
                     "application/json; charset=utf-8", kapat=kapat)

    def _sunucu_ayar(self):
        s = self.server
        return (getattr(s, "izinli_hostlar", set(IZINLI_HOST_VARSAYILAN)),
                getattr(s, "anahtar", ""),
                getattr(s, "max_boyut", MAX_BOYUT_VARSAYILAN))

    def _kaynak_denetimi(self) -> bool:
        """Host + Origin + Sec-Fetch-Site denetimi; başarısızsa 403 gönderir, False döner."""
        izinli, _anahtar, _max = self._sunucu_ayar()
        port = self.server.server_address[1] if self.server.server_address else None
        if not host_gecerli(self.headers.get("Host"), izinli, port):
            self._json_gonder(403, {"ok": False, "hata": "yasak host"}, kapat=True)
            return False
        if not origin_gecerli(self.headers.get("Origin"), izinli, port):
            self._json_gonder(403, {"ok": False, "hata": "yasak origin"}, kapat=True)
            return False
        if (self.headers.get("Sec-Fetch-Site") or "").strip().lower() == "cross-site":
            self._json_gonder(403, {"ok": False, "hata": "cross-site istek"}, kapat=True)
            return False
        return True

    def _anahtar_denetimi(self) -> bool:
        """Oturum anahtarı: X-Kovan-Anahtar başlığı | ?anahtar= | kovan_panel_anahtar çerezi."""
        _izinli, anahtar, _max = self._sunucu_ayar()
        verilen = self.headers.get(ANAHTAR_BASLIK)
        if not verilen:
            qs = parse_qs(urlparse(self.path).query)
            verilen = (qs.get("anahtar") or [None])[0]
        if not verilen:
            for parca in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = parca.strip().partition("=")
                if k.strip().lower() == ANAHTAR_CEREZ:
                    verilen = unquote(v.strip().strip('"'))
                    break
        if not verilen or not anahtar or not secrets.compare_digest(str(verilen), str(anahtar)):
            self._json_gonder(401, {"ok": False, "hata": "geçersiz veya eksik anahtar"}, kapat=True)
            return False
        return True

    def do_GET(self):
        if not self._kaynak_denetimi():
            return
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            _izinli, anahtar, _max = self._sunucu_ayar()
            self._gonder(200, sayfa_html_uret(anahtar).encode("utf-8"), "text/html; charset=utf-8")
            return
        if u.path in ("/api/durum", "/api/saglik"):
            if not self._anahtar_denetimi():
                return
            if u.path == "/api/durum":
                try:
                    self._json_gonder(200, durum_topla(self.server.space))
                except Exception as e:
                    self._json_gonder(500, {"hata": f"{type(e).__name__}: {e}"})
            else:
                self._json_gonder(200, {"ok": True, "panel": SURUM, "zaman": _simdi()})
            return
        self._json_gonder(404, {"hata": "bulunamadi"})

    def do_POST(self):
        if not self._kaynak_denetimi():
            return
        u = urlparse(self.path)
        if u.path != "/api/yukle":
            self._json_gonder(404, {"hata": "bulunamadi"})
            return
        if not self._anahtar_denetimi():
            return
        _izinli, _anahtar, max_boyut = self._sunucu_ayar()
        te = (self.headers.get("Transfer-Encoding") or "").strip().lower()
        if te and te != "identity":
            self._json_gonder(411, {"ok": False, "hata": "Transfer-Encoding desteklenmiyor; Content-Length gerekli"},
                              kapat=True)
            return
        cl_list = self.headers.get_all("Content-Length") or []
        if not cl_list:
            self._json_gonder(411, {"ok": False, "hata": "Content-Length gerekli"}, kapat=True)
            return
        if len({str(x).strip() for x in cl_list}) > 1:
            self._json_gonder(400, {"ok": False, "hata": "çelişkili Content-Length"}, kapat=True)
            return
        try:
            uzunluk = int(str(cl_list[0]).strip())
        except (TypeError, ValueError):
            self._json_gonder(400, {"ok": False, "hata": "geçersiz Content-Length"}, kapat=True)
            return
        if uzunluk <= 0:
            self._json_gonder(400, {"ok": False, "hata": "boş gövde"}, kapat=True)
            return
        if uzunluk > int(max_boyut):
            # gövdeyi okumadan/Diske yazmadan reddet
            self._json_gonder(413, {"ok": False,
                                    "hata": f"boyut sınırı aşıldı: {uzunluk} > {int(max_boyut)} bayt"}, kapat=True)
            return
        qs = parse_qs(u.query)
        ad = (qs.get("ad") or ["dosya.bin"])[0]
        yol = (qs.get("yol") or [""])[0]

        def parcalar():
            kalan = uzunluk
            while kalan > 0:
                try:
                    parca = self.rfile.read(min(1048576, kalan))
                except OSError as e:
                    raise YarimYukleme(f"eksik gövde: {uzunluk - kalan}/{uzunluk} bayt geldi ({type(e).__name__})")
                if not parca:
                    raise YarimYukleme(f"eksik gövde: {uzunluk - kalan}/{uzunluk} bayt geldi")
                kalan -= len(parca)
                yield parca

        try:
            sonuc = yukle_kaydet(self.server.space, ad, yol, parcalar(), max_boyut=max_boyut)
            self._json_gonder(200, sonuc)
        except YarimYukleme as e:
            self._json_gonder(400, {"ok": False, "hata": str(e)}, kapat=True)
        except BoyutAsimi as e:
            self._json_gonder(413, {"ok": False, "hata": str(e)}, kapat=True)
        except ValueError as e:
            self._json_gonder(400, {"ok": False, "hata": str(e)}, kapat=True)
        except Exception as e:
            self._json_gonder(500, {"ok": False, "hata": f"{type(e).__name__}: {e}"}, kapat=True)


def anahtar_uret() -> str:
    return secrets.token_urlsafe(24)


def max_boyut_env() -> int:
    """KOVAN_PANEL_MAX_BOYUT_MB (MB; ondalık kabul) → bayt; yoksa/geçersizse 200 MB."""
    ham = os.environ.get(MAX_BOYUT_ENV, "").strip()
    if not ham:
        return MAX_BOYUT_VARSAYILAN
    try:
        mb = float(ham.replace(",", "."))
    except ValueError:
        return MAX_BOYUT_VARSAYILAN
    if not (mb > 0) or mb != mb or mb == float("inf"):
        return MAX_BOYUT_VARSAYILAN
    return max(1, int(mb * 1048576))


class PanelSunucu(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, adres, handler, space, anahtar=None, max_boyut=None, izinli_hostlar=None):
        self.space = Path(space)
        self.anahtar = str(anahtar) if anahtar else anahtar_uret()
        self.max_boyut = int(max_boyut) if max_boyut is not None else max_boyut_env()
        self.izinli_hostlar = (set(x.lower() for x in izinli_hostlar) if izinli_hostlar is not None
                               else izinli_hostlar_coz(adres[0]))
        super().__init__(adres, handler)


def sunucu_kur(space, host: str = "127.0.0.1", port: int = 8090, anahtar=None,
               max_boyut=None, izinli_hostlar=None) -> PanelSunucu:
    """Panel sunucusu kurar. anahtar boşsa KOVAN_PANEL_ANAHTAR ya da rastgele üretilir;
    max_boyut bayt (boşsa KOVAN_PANEL_MAX_BOYUT_MB / 200 MB); izinli_hostlar ek adlar."""
    if anahtar is None:
        anahtar = os.environ.get(ANAHTAR_ENV, "").strip() or None
    izinli = izinli_hostlar_coz(host, izinli_hostlar)
    return PanelSunucu((host, int(port)), PanelHandler, space, anahtar=anahtar,
                       max_boyut=max_boyut, izinli_hostlar=izinli)


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="KOVAN Panel — hafif yerel arayüz (kuyruk + çıktılar + kaynaklar)")
    ap.add_argument("--space", default=None, help="petek kökü (boş: KOVAN_SPACE / KOVAN_SPACES_DIR)")
    ap.add_argument("--host", default="127.0.0.1", help="dinlenecek adres (varsayılan 127.0.0.1)")
    ap.add_argument("--port", type=int, default=8090, help="port (varsayılan 8090)")
    ap.add_argument("--anahtar", default=None,
                    help=f"oturum anahtarı (boş: {ANAHTAR_ENV} env değişkeni ya da rastgele üretilir)")
    ap.add_argument("--max-boyut", type=float, default=None, metavar="MB",
                    help=f"en fazla yükleme boyutu MB (varsayılan 200; {MAX_BOYUT_ENV})")
    ap.add_argument("--izinli-host", action="append", default=None,
                    help=f"ek izinli Host adı (tekrarlanabilir; {IZINLI_HOST_ENV} virgülle)")
    args = ap.parse_args(argv)
    space = space_bul(args.space)
    if not space.is_dir():
        print(f"HATA: space klasörü bulunamadı: {space}")
        return 2
    max_boyut = None
    if args.max_boyut is not None:
        if not (args.max_boyut > 0):
            print("HATA: --max-boyut pozitif olmalı (MB)")
            return 2
        max_boyut = max(1, int(args.max_boyut * 1048576))
    srv = sunucu_kur(space, args.host, args.port, anahtar=args.anahtar, max_boyut=max_boyut,
                     izinli_hostlar=args.izinli_host)
    print(f"KOVAN Panel: http://{args.host}:{args.port}/  ·  space: {space}", flush=True)
    print(f"Oturum anahtarı: {srv.anahtar}  (HTML sayfasına gömülü; API istekleri {ANAHTAR_BASLIK} "
          f"başlığı ya da ?anahtar= ister)", flush=True)
    print("Durdurmak için Ctrl+C", flush=True)
    try:
        srv.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        print("\nPanel kapatılıyor…", flush=True)
    finally:
        try:
            srv.server_close()
        except Exception:
            pass
    return 0


# --------------------------------------------------------------------------- #
# Tek sayfalık arayüz (CDN yok, çevrimdışı)
# --------------------------------------------------------------------------- #
SAYFA_HTML = r"""<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="kovan-anahtar" content="__KOVAN_ANAHTAR__">
<title>KOVAN Panel</title>
<style>
  :root{--bg:#f3f5f8;--kart:#ffffff;--cizgi:#e4e8ee;--yazi:#17212f;--soluk:#65758b;--mavi:#2563eb;--yesil:#16a34a;--sari:#d97706;--kirmizi:#dc2626;}
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--yazi);font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif;}
  .sar{max-width:1180px;margin:0 auto;padding:16px 16px 40px;}
  header{display:flex;justify-content:space-between;align-items:center;gap:12px;margin:6px 0 14px;flex-wrap:wrap}
  h1{font-size:21px;margin:0;font-weight:650}
  h2{font-size:15px;margin:0 0 10px;font-weight:650}
  .alt{color:var(--soluk);font-size:12.5px}
  .kucuk{color:var(--soluk);font-size:12px;font-weight:400}
  .pil{display:inline-block;padding:4px 11px;border-radius:999px;font-size:12.5px;font-weight:600;background:#e5e7eb;color:#374151}
  .pil.yesil{background:#dcfce7;color:#166534}.pil.sari{background:#fef3c7;color:#92400e}.pil.kirmizi{background:#fee2e2;color:#991b1b}
  .kart{background:var(--kart);border:1px solid var(--cizgi);border-radius:12px;padding:14px 16px;margin-bottom:14px;box-shadow:0 1px 2px rgba(16,24,40,.04)}
  .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:14px;margin-bottom:14px}
  .grid .kart{margin-bottom:0}
  .drop{border:2px dashed #b8c2d0;border-radius:10px;padding:20px 12px;text-align:center;cursor:pointer;background:#fafbfc}
  .drop.uzerinde{border-color:var(--mavi);background:#eff6ff}
  .drop-baslik{font-weight:600;margin-bottom:4px}
  .satir{display:flex;gap:8px;align-items:center;margin-top:10px;flex-wrap:wrap}
  button{font:inherit;padding:7px 13px;border-radius:8px;border:1px solid #cbd5e1;background:#fff;cursor:pointer}
  button:hover{background:#f8fafc}
  textarea{width:100%;margin-top:8px;font:inherit;border:1px solid #cbd5e1;border-radius:8px;padding:8px}
  details{margin-top:10px}
  summary{cursor:pointer;color:var(--mavi);font-size:13px}
  .yuklemeler{margin-top:8px;max-height:150px;overflow:auto;font-size:12.5px}
  .yuk-satir{padding:2px 0}
  .yuk-satir.ok{color:#166534}.yuk-satir.hata{color:#991b1b}
  .buyuk{font-size:17px;font-weight:650;margin-bottom:8px}
  .bar{height:9px;background:#e5e7eb;border-radius:999px;overflow:hidden;margin:4px 0 6px}
  .bar-ic{height:100%;width:0;background:var(--mavi);border-radius:999px;transition:width .4s}
  .kucuk-bar{height:6px}
  .cipler{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}
  .cip{display:inline-block;padding:2px 9px;border-radius:999px;background:#eef2f7;color:#334155;font-size:12px}
  .cip.ok{background:#dcfce7;color:#166534}
  .cip.hata{background:#fee2e2;color:#991b1b}
  .cip.calisiyor{background:#fef3c7;color:#92400e}
  .liste{margin-top:8px;font-size:12.5px}
  .liste div{padding:2px 0;border-bottom:1px dotted #eef0f3}
  .hatalar{margin-top:8px;font-size:12px;color:#991b1b;white-space:pre-wrap}
  .kaynak-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px;margin-bottom:10px}
  .k-et{font-size:12px;color:var(--soluk)}
  .k-deger{font-size:17px;font-weight:650}
  .kpi-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:10px}
  .kpi{background:#f8fafc;border:1px solid var(--cizgi);border-radius:10px;padding:9px 11px}
  .kpi-et{font-size:12px;color:var(--soluk)}
  .kpi-deger{font-size:21px;font-weight:700;letter-spacing:-.3px}
  .tbl{width:100%;border-collapse:collapse;font-size:12.5px}
  .tbl th{text-align:left;color:var(--soluk);font-weight:600;border-bottom:1px solid var(--cizgi);padding:4px 6px}
  .tbl td{padding:3px 6px;border-bottom:1px solid #f1f3f6}
  .scroll{max-height:330px;overflow:auto;border:1px solid #eef0f3;border-radius:8px}
  .ara{width:100%;font:inherit;padding:6px 9px;border:1px solid #cbd5e1;border-radius:8px;margin-bottom:8px}
  footer{margin-top:6px}
</style>
</head>
<body>
<div class="sar">
  <header>
    <div>
      <h1>KOVAN <span id="spaceAd">—</span></h1>
      <div class="alt" id="spaceYol"></div>
    </div>
    <div style="text-align:right">
      <span id="durumPil" class="pil">yükleniyor…</span>
      <div class="alt" id="zaman"></div>
    </div>
  </header>

  <section class="kart">
    <h2>Kuyruğa ekle <span class="kucuk">— her tür dosya ve klasör kabul edilir; sıraya alınır</span></h2>
    <div id="drop" class="drop">
      <div class="drop-baslik">Dosyaları buraya bırakın veya tıklayın</div>
      <div class="alt">PDF, Excel, PowerPoint, Word, kod, metin, HTML, EPUB, IPYNB, resim, arşiv… · klasör için alttaki "Klasör seç"</div>
      <input type="file" id="dosyaSec" multiple hidden>
      <input type="file" id="klasorSec" webkitdirectory directory multiple hidden>
    </div>
    <div class="satir">
      <button id="btnDosya">Dosya seç</button>
      <button id="btnKlasor">Klasör seç</button>
      <span class="alt" id="yukleDurum"></span>
    </div>
    <details>
      <summary>Metin yapıştır (inbox'a .txt olarak eklenir)</summary>
      <textarea id="metin" rows="3" placeholder="Metni buraya yapıştırın…"></textarea>
      <div class="satir"><button id="btnMetin">Metin olarak kuyruğa ekle</button></div>
    </details>
    <div id="yuklemeler" class="yuklemeler"></div>
  </section>

  <div class="grid">
    <section class="kart">
      <h2>Kuyruk</h2>
      <div class="buyuk" id="kuyrukOzet">—</div>
      <div class="bar"><div class="bar-ic" id="kuyrukBar"></div></div>
      <div class="alt" id="kuyrukAlt"></div>
      <div id="asamalar" class="cipler"></div>
      <div id="bekleyenler" class="liste"></div>
      <div id="hatalar" class="hatalar"></div>
    </section>

    <section class="kart">
      <h2>Kaynaklar</h2>
      <div class="kaynak-grid">
        <div><div class="k-et">CPU</div><div class="k-deger" id="cpu">—</div><div class="bar kucuk-bar"><div class="bar-ic" id="cpuBar"></div></div></div>
        <div><div class="k-et">RAM</div><div class="k-deger" id="ram">—</div><div class="bar kucuk-bar"><div class="bar-ic" id="ramBar"></div></div></div>
        <div><div class="k-et">GPU</div><div class="k-deger" id="gpu">—</div><div class="bar kucuk-bar"><div class="bar-ic" id="gpuBar"></div></div></div>
        <div><div class="k-et">Disk (boş)</div><div class="k-deger" id="disk">—</div><div class="bar kucuk-bar"><div class="bar-ic" id="diskBar"></div></div></div>
      </div>
      <table class="tbl" id="surecTbl"><thead><tr><th>KOVAN süreci</th><th>PID</th><th>RAM</th><th>CPU</th></tr></thead><tbody></tbody></table>
    </section>
  </div>

  <section class="kart">
    <h2>Çıktılar <span class="kucuk" id="ciktiZaman"></span></h2>
    <div class="kpi-grid" id="kpi"></div>
    <div class="alt" id="ciktiAlt" style="margin-top:10px"></div>
    <div id="boyutlar" class="cipler"></div>
  </section>

  <div class="grid">
    <section class="kart">
      <h2>Katmanlar</h2>
      <table class="tbl" id="katmanTbl"><thead><tr><th>Katman</th><th>Durum</th><th>Sayı</th><th>Yol</th></tr></thead><tbody></tbody></table>
    </section>
    <section class="kart">
      <h2>Eserler <span class="kucuk" id="eserSayisi"></span></h2>
      <input type="search" id="eserAra" placeholder="eser ara…" class="ara">
      <div class="scroll"><table class="tbl" id="eserTbl"><thead><tr><th>Eser</th><th>Tür</th><th>Chunk</th><th>Sayfa</th><th>Ham</th></tr></thead><tbody></tbody></table></div>
    </section>
  </div>
  <footer class="alt">Kaynak: /api/durum · 2,5 sn'de bir yenilenir · KOVAN Panel (stdlib, çevrimdışı)</footer>
</div>

<script>
const $ = (id) => document.getElementById(id);
// Oturum anahtarı (CSRF): sunucu HTML'e gömer; tüm /api/* istekleri X-Kovan-Anahtar başlığıyla gider.
const ANAHTAR = __KOVAN_ANAHTAR_JSON__;
function apiBaslik(ek){ const h = Object.assign({}, ek || {}); h['X-Kovan-Anahtar'] = ANAHTAR; return h; }
function bicim(n){ return (n===null || n===undefined) ? '—' : Number(n).toLocaleString('tr-TR'); }
function mbYaz(n){ return (Math.round(Number(n||0)*10)/10).toLocaleString('tr-TR') + ' MB'; }
function bar(id, yuzde, renk){ const e=$(id); if(!e) return; const y=Math.max(0,Math.min(100, Number(yuzde)||0)); e.style.width=y+'%'; if(renk) e.style.background=renk; }
function el(tur, sinif, metin){ const e=document.createElement(tur); if(sinif) e.className=sinif; if(metin!==undefined) e.textContent=metin; return e; }
let sonVeri = null;

function ciz(d){
  const k = d.kuyruk, c = d.ciktilar, r = d.kaynaklar;
  $('spaceAd').textContent = '— ' + d.space.ad;
  $('spaceYol').textContent = d.space.yol;
  $('zaman').textContent = 'son güncelleme: ' + d.zaman;
  const pil = $('durumPil');
  if (k.grinder_calisiyor){ pil.textContent = 'Grinder çalışıyor'; pil.className = 'pil sari'; }
  else if (k.inbox_bekleyen > 0){ pil.textContent = 'Kuyrukta ' + k.inbox_bekleyen + ' öğe bekliyor'; pil.className = 'pil sari'; }
  else { pil.textContent = 'Boşta'; pil.className = 'pil yesil'; }

  // Kuyruk
  $('kuyrukOzet').textContent = bicim(k.eser_sayisi) + ' eser işlenmiş · ' + k.inbox_bekleyen + ' bekliyor · ' + bicim(k.raw_dosya) + ' ham kaynak';
  bar('kuyrukBar', k.kuyruk_yuzde, k.kuyruk_yuzde >= 100 ? '#16a34a' : '#2563eb');
  const st = k.son_tur || {};
  $('kuyrukAlt').textContent = 'İşlenme oranı %' + (Math.round(k.kuyruk_yuzde*10)/10) + ' · son tur aşamaları %' + (Math.round(k.son_tur_yuzde*10)/10) +
    (st.cycle ? ' · tur #' + st.cycle : '') + (st.current_stage ? ' · şu an: ' + st.current_stage : '') +
    (st.updated_at ? ' · ' + st.updated_at : '');
  const as = $('asamalar'); as.innerHTML = '';
  (k.asamalar || []).forEach(a => { const s = el('span', 'cip ' + (a.durum === 'ok' ? 'ok' : a.durum === 'hata' ? 'hata' : 'calisiyor'), a.ad + (a.durum === 'ok' ? ' ✓' : a.durum === 'hata' ? ' ✗' : ' …')); if (a.not) s.title = a.not; as.appendChild(s); });
  const bl = $('bekleyenler'); bl.innerHTML = '';
  if ((k.inbox_dosyalar || []).length === 0 && (k.inbox_klasorler || []).length === 0) bl.appendChild(el('div', 'alt', 'Kuyruk boş — bekleyen dosya yok.'));
  (k.inbox_dosyalar || []).forEach(f => bl.appendChild(el('div', '', '• ' + f.ad + ' (' + mbYaz(f.boyut_mb) + (f.zaman ? ', ' + f.zaman : '') + ')')));
  (k.inbox_klasorler || []).forEach(f => bl.appendChild(el('div', '', '📁 ' + f.ad + '/ (' + f.dosya + ' dosya, ' + mbYaz(f.boyut_mb) + ')')));
  $('hatalar').textContent = (k.son_hatalar && k.son_hatalar.length) ? ('Son hatalar:\n' + k.son_hatalar.join('\n')) : '';

  // Kaynaklar
  if (r.cpu_yuzde !== null && r.cpu_yuzde !== undefined){ $('cpu').textContent = '%' + r.cpu_yuzde; bar('cpuBar', r.cpu_yuzde); } else { $('cpu').textContent = '—'; }
  if (r.ram){ $('ram').textContent = r.kullanilan_gb + ' / ' + r.toplam_gb + ' GB'; bar('ramBar', r.yuzde, r.yuzde > 85 ? '#dc2626' : '#2563eb'); } else { $('ram').textContent = '—'; }
  if (r.gpu && r.gpu.var){ $('gpu').textContent = '%' + r.gpu.kullanim_yuzde + ' · ' + Math.round(r.gpu.vram_mb/102.4)/10 + '/' + Math.round(r.gpu.vram_toplam_mb/102.4)/10 + ' GB'; bar('gpuBar', r.gpu.kullanim_yuzde, '#16a34a'); } else { $('gpu').textContent = 'yok'; bar('gpuBar', 0); }
  if (r.disk){ $('disk').textContent = r.bos_gb + ' / ' + r.toplam_gb + ' GB'; bar('diskBar', 100 - r.kullanilan_yuzde, '#16a34a'); } else { $('disk').textContent = '—'; }
  const tb = $('surecTbl').querySelector('tbody'); tb.innerHTML = '';
  const sc = r.surecler || [];
  if (!sc.length){ const tr = el('tr'); const td = el('td', 'alt', 'Çalışan KOVAN Python süreci yok'); td.colSpan = 4; tr.appendChild(td); tb.appendChild(tr); }
  sc.forEach(s => { const tr = el('tr'); tr.appendChild(el('td', '', s.script)); tr.appendChild(el('td', '', String(s.pid))); tr.appendChild(el('td', '', Math.round(s.ram_mb) + ' MB')); tr.appendChild(el('td', '', Math.round(s.cpu_sn) + ' sn')); tb.appendChild(tr); });

  // Çıktılar
  const kn = c.counts || {};
  const kpiler = [['Eser', kn.books], ['Chunk', kn.chunks], ['Varlık', kn.entities], ['İlişki (bağlantı)', kn.relations], ['Kart', kn.cards],
                  ['Sembol', kn.symbols], ['Tablo', kn.tables], ['Slayt', kn.slides], ['Repo', kn.repos], ['Kod dosya', kn.code_files], ['Kod satır', kn.code_lines]];
  const kg = $('kpi'); kg.innerHTML = '';
  kpiler.forEach(([et, deger]) => { const dv = el('div', 'kpi'); dv.appendChild(el('div', 'kpi-et', et)); dv.appendChild(el('div', 'kpi-deger', bicim(deger || 0))); kg.appendChild(dv); });
  const tr1 = Object.entries(c.kinds || {}).map(([a, b]) => a + ': ' + bicim(b)).join(' · ') || '—';
  const se = c.sayfali_kenar ? ('Sayfaya eşleşen kenar %' + c.sayfali_kenar.yuzde + ' (' + bicim(c.sayfali_kenar.eslesen) + '/' + bicim(c.sayfali_kenar.satir) + ')') : 'Sayfaya eşleşen kenar: —';
  const ks = (c.kart_sayfa && c.kart_sayfa.yuzde !== null && c.kart_sayfa.yuzde !== undefined) ? ('Kart→sayfa %' + c.kart_sayfa.yuzde + ' (' + bicim(c.kart_sayfa.satir) + ')') : 'Kart→sayfa: —';
  $('ciktiAlt').textContent = 'Türler: ' + tr1 + ' · ' + se + ' · ' + ks + (c.format ? ' · paket: ' + c.format : '');
  $('ciktiZaman').textContent = c.uretim ? ('— paket: ' + c.uretim) : '';
  const bd = $('boyutlar'); bd.innerHTML = '';
  (c.boyutlar || []).forEach(b => { if (b.mb > 0) bd.appendChild(el('span', 'cip', b.ad + ': ' + mbYaz(b.mb))); });

  // Katmanlar
  const kt = $('katmanTbl').querySelector('tbody'); kt.innerHTML = '';
  (c.katmanlar || []).forEach(km => { const tr = el('tr'); tr.appendChild(el('td', '', km.ad));
    const dur = km.var === null || km.var === undefined ? '•' : (km.var ? 'var' : 'yok');
    tr.appendChild(el('td', '', dur)); tr.appendChild(el('td', '', km.sayi === null || km.sayi === undefined ? '—' : bicim(km.sayi))); tr.appendChild(el('td', 'alt', km.yol || '')); kt.appendChild(tr); });

  // Eserler
  sonVeri = d; eserleriCiz();
}

function eserleriCiz(){
  if (!sonVeri) return;
  const q = ($('eserAra').value || '').toLocaleLowerCase('tr-TR');
  const ks = sonVeri.ciktilar.kitaplar || [];
  const tb = $('eserTbl').querySelector('tbody'); tb.innerHTML = '';
  let goster = 0;
  ks.forEach(b => {
    if (q && !String(b.slug).toLocaleLowerCase('tr-TR').includes(q)) return;
    goster++;
    const tr = el('tr'); tr.appendChild(el('td', '', b.slug)); tr.appendChild(el('td', '', b.kind || 'book'));
    tr.appendChild(el('td', '', bicim(b.chunks || 0))); tr.appendChild(el('td', '', bicim(b.pages || 0)));
    tr.appendChild(el('td', '', b.has_raw_pdf ? '✓' : '—')); tb.appendChild(tr);
  });
  $('eserSayisi').textContent = '— ' + bicim(goster) + ' / ' + bicim(ks.length);
}

// ---- yükleme ----
const drop = $('drop'), dosyaSec = $('dosyaSec'), klasorSec = $('klasorSec');
$('btnDosya').onclick = () => dosyaSec.click();
$('btnKlasor').onclick = () => klasorSec.click();
drop.onclick = () => dosyaSec.click();
['dragenter','dragover'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add('uzerinde'); }));
['dragleave','drop'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove('uzerinde'); }));
drop.addEventListener('drop', e => { if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) yukleListesi(Array.from(e.dataTransfer.files)); });
dosyaSec.onchange = () => { if (dosyaSec.files.length) yukleListesi(Array.from(dosyaSec.files)); dosyaSec.value = ''; };
klasorSec.onchange = () => { if (klasorSec.files.length) yukleListesi(Array.from(klasorSec.files)); klasorSec.value = ''; };
$('eserAra').oninput = eserleriCiz;

async function tekYukle(file){
  const yol = file.webkitRelativePath || '';
  const url = '/api/yukle?ad=' + encodeURIComponent(file.name) + '&yol=' + encodeURIComponent(yol);
  const r = await fetch(url, {method:'POST', body: file, headers: apiBaslik()});
  let j = null; try { j = await r.json(); } catch(e) { j = {hata: 'yanıt okunamadı'}; }
  if (!r.ok) throw new Error(j.hata || ('HTTP ' + r.status));
  return j;
}

async function yukleListesi(files){
  const kutu = $('yuklemeler'); kutu.innerHTML = '';
  let tamam = 0, hata = 0;
  for (const f of files){
    const ad = f.webkitRelativePath || f.name;
    const satir = el('div', 'yuk-satir', '⏳ ' + ad); kutu.appendChild(satir); kutu.scrollTop = kutu.scrollHeight;
    try { const j = await tekYukle(f); tamam++; satir.textContent = '✓ ' + j.dosya + ' (' + mbYaz(j.boyut/1048576) + ')'; satir.className = 'yuk-satir ok'; }
    catch(e){ hata++; satir.textContent = '✗ ' + ad + ' — ' + e.message; satir.className = 'yuk-satir hata'; }
    $('yukleDurum').textContent = tamam + ' yüklendi' + (hata ? ', ' + hata + ' hata' : '');
  }
  if (tamam) $('yukleDurum').textContent += ' — kuyruğa alındı';
  await yenile();
}

$('btnMetin').onclick = async () => {
  const t = $('metin').value;
  if (!t.trim()) return;
  const ad = 'yapistir-' + Date.now() + '.txt';
  try { await tekYukle(new File([t], ad, {type: 'text/plain'})); $('metin').value = ''; $('yukleDurum').textContent = 'Metin kuyruğa eklendi'; await yenile(); }
  catch(e){ $('yukleDurum').textContent = 'Metin eklenemedi: ' + e.message; }
};

async function yenile(){
  try {
    const r = await fetch('/api/durum', {cache:'no-store', headers: apiBaslik()});
    const d = await r.json();
    if (!r.ok) throw new Error(d.hata || 'hata');
    ciz(d);
  } catch(e){
    $('durumPil').textContent = 'Bağlantı yok'; $('durumPil').className = 'pil kirmizi';
  }
}
setInterval(yenile, 2500);
yenile();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    raise SystemExit(main())

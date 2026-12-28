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
import ctypes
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

# --------------------------------------------------------------------------- #
# Şifre (oturum anahtarı) denetimi — ŞİMDİLİK KAPALI (kullanıcı isteği, 2026-12-25)
# --------------------------------------------------------------------------- #
# Panel bir "araç" gibi anahtarsız çalışsın: /api/* istekleri oturum anahtarı istemez.
# İleride şifreli hâle döndürmek için aşağıdaki satırı True yapın (ya da KOVAN_PANEL_SIFRE=1).
# Eski davranış (SIFRE_DENETIMI_ACIK = True): HTML'e gömülü anahtar X-Kovan-Anahtar başlığı,
# ?anahtar= sorgusu veya kovan_panel_anahtar çereziyle gelmezse /api/* → 401.
SIFRE_DENETIMI_ACIK = False
SIFRE_ENV = "KOVAN_PANEL_SIFRE"
_KORPUS_KILIT = threading.Lock()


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
                vram, vtop = float(par[1]), float(par[2])
                deger = {"var": True, "kullanim_yuzde": float(par[0]),
                         "vram_mb": vram, "vram_toplam_mb": vtop,
                         "vram_yuzde": round(100.0 * vram / vtop, 1) if vtop > 0 else 0.0}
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


_SUrec_CPU: dict = {}  # pid → (son_örnek_zamanı, cpu_sn) — süreç başına anlık CPU % için


def _surec_listesi(psutil_mod=None) -> list:
    """KOVAN Python süreçleri (script adına göre tek kayıt: en yüksek RAM'li süreç).

    Dönen: [{"pid","script","ram_mb","cpu_sn"}...] — RAM'e göre azalan.
    venv başlatıcı stub'ı ile gerçek yorumlayıcı aynı script için iki kez görünür → tekrarları gizle.
    """
    if psutil_mod is None:
        import psutil as psutil_mod
    tek: dict = {}
    bizim_scriptler = {x.name for x in Path(__file__).resolve().parent.glob("*.py")}
    # Önce yalnız (pid, ad) gez (hızlı); cmdline/memory/cpu_times yalnız python süreçleri için çağrılır.
    for p in psutil_mod.process_iter(["pid", "name"]):
        try:
            ad = (p.info.get("name") or "").lower()
            if "python" not in ad:
                continue
            cmd = p.cmdline() or []
            etiket = _script_etiketi(cmd)
            if etiket not in bizim_scriptler:
                continue
            mi = p.memory_info()
            ct = p.cpu_times()
            kayit = {"pid": p.info["pid"], "script": etiket,
                     "ram_mb": round((mi.rss if mi else 0) / 1048576, 0),
                     "cpu_sn": round((ct.user + ct.system) if ct else 0, 1)}
            eski = tek.get(etiket)
            if eski is None or kayit["ram_mb"] > eski["ram_mb"]:
                tek[etiket] = kayit
        except Exception:
            continue
    return sorted(tek.values(), key=lambda x: -x["ram_mb"])


def _surec_cpu_yuzde(surecler: list, simdi: float) -> None:
    """Her süreç için önceki örneğe göre anlık CPU % (1 çekirdek = %100) ekler; _SUrec_CPU'yu günceller."""
    for s in surecler:
        pid, csn = s.get("pid"), float(s.get("cpu_sn") or 0.0)
        eski = _SUrec_CPU.get(pid)
        s["cpu_yuzde"] = None
        if eski is not None:
            dt = simdi - eski[0]
            if 0.2 <= dt <= 900:
                s["cpu_yuzde"] = round(max(0.0, 100.0 * (csn - eski[1]) / dt), 1)
        _SUrec_CPU[pid] = (simdi, csn)
    gorulen = {s.get("pid") for s in surecler}
    for pid in list(_SUrec_CPU.keys()):
        if pid not in gorulen:
            _SUrec_CPU.pop(pid, None)


def _ram_ozet(vm) -> dict:
    return {"kullanilan_gb": round((vm.total - vm.available) / 1073741824, 2),
            "toplam_gb": round(vm.total / 1073741824, 2), "yuzde": round(float(vm.percent), 1)}


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def _sanal_bilgi() -> dict | None:
    """Sanal bellek (commit / sayfa dosyası) kullanımı — Windows'ta GlobalMemoryStatusEx (anında).

    NOT: psutil.swap_memory() bu makinede çok yavaş/askıda kalabildiği için Windows'ta kullanılmaz;
    commit sınırı = fiziksel RAM + sayfa dosyası (Görev Yöneticisi 'Committed' ile aynı mantık).
    Diğer platformlarda psutil.swap_memory() kullanılır.
    """
    if os.name == "nt":
        try:
            st = _MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                toplam_b = int(st.ullTotalPageFile)
                kullanilan_b = max(0, toplam_b - int(st.ullAvailPageFile))
                return {"kullanilan_gb": round(kullanilan_b / 1073741824, 2),
                        "toplam_gb": round(toplam_b / 1073741824, 2),
                        "yuzde": round(100.0 * kullanilan_b / toplam_b, 1) if toplam_b > 0 else 0.0,
                        "kaynak": "commit"}
        except Exception:
            return None
    try:
        import psutil
        sm = psutil.swap_memory()
        toplam = round(sm.total / 1073741824, 2)
        return {"kullanilan_gb": round(sm.used / 1073741824, 2), "toplam_gb": toplam,
                "yuzde": round(float(sm.percent), 1) if toplam > 0 else 0.0, "kaynak": "swap"}
    except Exception:
        return None


def _kaynaklar(space: Path) -> dict:
    bilgi = {"psutil": False, "cpu_yuzde": None, "ram": None, "sanal": None, "disk": None,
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
        bilgi["ram"] = _ram_ozet(psutil.virtual_memory())
    except Exception:
        pass
    try:
        bilgi["sanal"] = _sanal_bilgi()
    except Exception:
        pass
    try:
        du = psutil.disk_usage(str(space))
        bilgi["disk"] = {"bos_gb": round(du.free / 1073741824, 1),
                         "toplam_gb": round(du.total / 1073741824, 1),
                         "kullanilan_yuzde": round(float(du.percent), 1)}
    except Exception:
        pass
    try:
        surecler = _surec_listesi(psutil)
        _surec_cpu_yuzde(surecler, time.time())
        bilgi["surecler"] = surecler[:8]
    except Exception:
        pass
    return bilgi


# --------------------------------------------------------------------------- #
# Kaynak geçmişi — outputs/logs/kaynak_gecmisi.jsonl (panel arka planında kaydeder)
# --------------------------------------------------------------------------- #
GECMIS_DOSYA = "kaynak_gecmisi.jsonl"
GECMIS_ARALIK_SN = 20          # örnekleme aralığı (KOVAN_PANEL_GECMIS_SN ile ezilir; 0 = kapalı)
GECMIS_MAX_SATIR = 4320        # ~24 saat (20 sn) — kırpınca korunan son satır sayısı
GECMIS_KIRP_BAYT = 2 * 1024 * 1024
GECMIS_PENCERE_DK = 60
_GECMIS_CACHE: dict = {}


def gecmis_yolu(space) -> Path:
    return Path(space) / "outputs" / "logs" / GECMIS_DOSYA


def _gecmis_kirp(yol: Path) -> None:
    """Dosya büyüyünce son GECMIS_MAX_SATIR kaydı tut (atomik: tmp + os.replace)."""
    try:
        with open(yol, encoding="utf-8", errors="replace") as f:
            satirlar = [ln for ln in f if ln.strip()]
        if len(satirlar) <= GECMIS_MAX_SATIR:
            return
        tmp = yol.with_name(yol.name + f".tmp{os.getpid()}")
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(satirlar[-GECMIS_MAX_SATIR:])
        os.replace(tmp, yol)
    except OSError:
        pass


def gecmis_ornek_al(space) -> dict:
    """Tek kaynak örneği alır (CPU / RAM / sanal bellek / GPU / disk + KOVAN süreçleri) ve JSONL'e ekler."""
    simdi = time.time()
    kayit = {"t": round(simdi, 1), "zaman": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "psutil": False}
    try:
        import psutil
    except Exception:
        psutil = None
    if psutil is not None:
        kayit["psutil"] = True
        try:
            kayit["cpu_yuzde"] = round(float(psutil.cpu_percent(interval=0.15)), 1)
        except Exception:
            kayit["cpu_yuzde"] = None
        try:
            kayit["ram"] = _ram_ozet(psutil.virtual_memory())
        except Exception:
            kayit["ram"] = None
        try:
            kayit["sanal"] = _sanal_bilgi()
        except Exception:
            kayit["sanal"] = None
        try:
            du = psutil.disk_usage(str(Path(space)))
            kayit["disk"] = {"bos_gb": round(du.free / 1073741824, 1),
                             "toplam_gb": round(du.total / 1073741824, 1),
                             "kullanilan_yuzde": round(float(du.percent), 1)}
        except Exception:
            kayit["disk"] = None
        try:
            kayit["surecler"] = _surec_listesi(psutil)
        except Exception:
            kayit["surecler"] = []
    g = _gpu_bilgi()
    kayit["gpu"] = ({"kullanim_yuzde": g.get("kullanim_yuzde"), "vram_mb": g.get("vram_mb"),
                     "vram_toplam_mb": g.get("vram_toplam_mb"), "vram_yuzde": g.get("vram_yuzde")}
                    if g.get("var") else None)
    yol = gecmis_yolu(space)
    try:
        yol.parent.mkdir(parents=True, exist_ok=True)
        with open(yol, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(kayit, ensure_ascii=False) + "\n")
        try:
            if yol.stat().st_size > GECMIS_KIRP_BAYT:
                _gecmis_kirp(yol)
        except OSError:
            pass
    except OSError:
        pass
    return kayit


def _gecmis_dongusu(space, aralik: float | None = None) -> None:
    """Arka plan örnekleyicisi (daemon iş parçacığı; main() başlatır). Hata döngüyü durdurmaz."""
    try:
        aralik = float(aralik if aralik is not None else (os.environ.get("KOVAN_PANEL_GECMIS_SN") or GECMIS_ARALIK_SN))
    except ValueError:
        aralik = float(GECMIS_ARALIK_SN)
    if aralik <= 0:
        return
    while True:
        try:
            gecmis_ornek_al(space)
        except Exception:
            pass
        time.sleep(aralik)


def _sayi_ort(xs):
    return round(sum(xs) / len(xs), 1) if xs else None


def _sayi_max(xs):
    return round(max(xs), 1) if xs else None


def gecmis_ozet(space, dakika: float = GECMIS_PENCERE_DK) -> dict:
    """Son `dakika` dakikanın kaynak geçmişi özeti (panel için; dosya değişmedikçe önbellekten)."""
    yol = gecmis_yolu(space)
    bos = {"dosya": GECMIS_DOSYA, "yol": str(yol), "var": False, "pencere_dk": dakika,
           "toplam_kayit": 0, "ornek_sayisi": 0, "ilk": None, "son": None,
           "cpu": None, "ram": None, "sanal": None, "gpu": None, "surecler": []}
    try:
        st = yol.stat()
    except OSError:
        return bos
    anahtar = (str(yol), st.st_mtime_ns, st.st_size, dakika)
    with _CACHE_KILIT:
        if _GECMIS_CACHE.get("anahtar") == anahtar:
            return _GECMIS_CACHE["deger"]
    kayitlar = []
    try:
        with open(yol, encoding="utf-8", errors="replace") as f:
            for ln in f:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    r = json.loads(ln)
                except Exception:
                    continue
                if isinstance(r, dict) and isinstance(r.get("t"), (int, float)):
                    kayitlar.append(r)
    except OSError:
        return bos
    toplam = len(kayitlar)
    if not kayitlar:
        return bos
    son_t = kayitlar[-1]["t"]
    pencere = [r for r in kayitlar if son_t - r["t"] <= dakika * 60.0]
    if not pencere:
        bos["toplam_kayit"] = toplam
        return bos
    ilk_t = pencere[0]["t"]
    sure_sn = max(0.0, son_t - ilk_t)

    def _zaman(r):
        z = r.get("zaman") or ""
        return z[11:19] if len(z) >= 19 else z

    cpu = [float(r["cpu_yuzde"]) for r in pencere if isinstance(r.get("cpu_yuzde"), (int, float))]
    ramlar = [r["ram"] for r in pencere if isinstance(r.get("ram"), dict)]
    sanallar = [r["sanal"] for r in pencere if isinstance(r.get("sanal"), dict)]
    gpular = [r["gpu"] for r in pencere if isinstance(r.get("gpu"), dict)]
    ozet = {
        "dosya": GECMIS_DOSYA, "yol": str(yol), "var": True, "pencere_dk": dakika,
        "toplam_kayit": toplam, "ornek_sayisi": len(pencere),
        "aralik_sn": round(sure_sn / max(1, len(pencere) - 1), 1) if len(pencere) > 1 else None,
        "ilk": _zaman(pencere[0]), "son": _zaman(pencere[-1]),
        "cpu": {"ort": _sayi_ort(cpu), "max": _sayi_max(cpu)} if cpu else None,
        "ram": ({"ort_yuzde": _sayi_ort([float(x.get("yuzde") or 0) for x in ramlar]),
                 "max_yuzde": _sayi_max([float(x.get("yuzde") or 0) for x in ramlar]),
                 "ort_gb": _sayi_ort([float(x.get("kullanilan_gb") or 0) for x in ramlar]),
                 "max_gb": _sayi_max([float(x.get("kullanilan_gb") or 0) for x in ramlar]),
                 "toplam_gb": ramlar[-1].get("toplam_gb")} if ramlar else None),
        "sanal": ({"ort_yuzde": _sayi_ort([float(x.get("yuzde") or 0) for x in sanallar]),
                   "max_yuzde": _sayi_max([float(x.get("yuzde") or 0) for x in sanallar]),
                   "ort_gb": _sayi_ort([float(x.get("kullanilan_gb") or 0) for x in sanallar]),
                   "max_gb": _sayi_max([float(x.get("kullanilan_gb") or 0) for x in sanallar]),
                   "toplam_gb": sanallar[-1].get("toplam_gb")} if sanallar else None),
        "gpu": ({"ort": _sayi_ort([float(x.get("kullanim_yuzde") or 0) for x in gpular]),
                 "max": _sayi_max([float(x.get("kullanim_yuzde") or 0) for x in gpular]),
                 "vram_max_mb": _sayi_max([float(x.get("vram_mb") or 0) for x in gpular]),
                 "vram_toplam_mb": gpular[-1].get("vram_toplam_mb")} if gpular else None),
    }
    # süreçler: script başına RAM ort/max, CPU ort/max (ardışık örnek farkından), CPU süresi, RAM·dk
    surec: dict = {}
    for r in pencere:
        t = float(r["t"])
        for s in (r.get("surecler") or []):
            if not isinstance(s, dict):
                continue
            ad = str(s.get("script") or "?")
            k = surec.setdefault(ad, {"ornekler": [], "ram": [], "cpu_seri": [], "pid_cpu": {}})
            ram_mb = float(s.get("ram_mb") or 0)
            cpu_sn = float(s.get("cpu_sn") or 0)
            pid = s.get("pid")
            k["ornekler"].append(t)
            k["ram"].append(ram_mb)
            k["cpu_seri"].append((t, pid, cpu_sn))
            gecmis = k["pid_cpu"].get(pid)
            if gecmis is not None:
                dt = t - gecmis[0]
                if dt >= 0.5:
                    k.setdefault("cpu_yuzde", []).append(max(0.0, 100.0 * (cpu_sn - gecmis[1]) / dt))
            k["pid_cpu"][pid] = (t, cpu_sn)
    surecler = []
    for ad, k in surec.items():
        ram_gb = [x / 1024.0 for x in k["ram"]]
        pid_toplam = {}
        for _t, pid, csn in k["cpu_seri"]:
            aralik = pid_toplam.setdefault(pid, [csn, csn])
            aralik[1] = csn
        cpu_sn = round(sum(max(0.0, b - a) for a, b in pid_toplam.values()), 1)
        ram_ort = sum(ram_gb) / len(ram_gb) if ram_gb else 0.0
        cpu_y = k.get("cpu_yuzde") or []
        ornek_sn = sure_sn if len(k["ornekler"]) > 1 else 0.0
        surecler.append({
            "script": ad, "ornek": len(k["ornekler"]),
            "ram_ort_gb": round(ram_ort, 2), "ram_max_gb": round(max(ram_gb), 2),
            "cpu_ort": _sayi_ort(cpu_y), "cpu_max": _sayi_max(cpu_y),
            "cpu_sn": cpu_sn, "ram_gb_dk": round(ram_ort * ornek_sn / 60.0, 1),
        })
    surecler.sort(key=lambda x: (-(x["ram_gb_dk"] or 0), -(x["cpu_sn"] or 0), x["script"]))
    ozet["surecler"] = surecler[:8]
    with _CACHE_KILIT:
        _GECMIS_CACHE["anahtar"] = anahtar
        _GECMIS_CACHE["deger"] = ozet
    return ozet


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


def _korpuslar(space) -> list:
    """Panelin 'Korpuslar' listesi (korpus_paketi.korpus_listesi; hata panelı düşürmez → [])."""
    try:
        import korpus_paketi as kk
        return kk.korpus_listesi(space)
    except Exception:
        return []


def durum_topla(space) -> dict:
    """Panelin tek JSON yanıtı: space + kuyruk + çıktılar + kaynaklar + korpuslar."""
    space = Path(space)
    return {
        "zaman": _simdi(),
        "panel": SURUM,
        "space": {"ad": space.name, "yol": str(space)},
        "kuyruk": _kuyruk(space),
        "ciktilar": _ciktilar(space),
        "kaynaklar": _kaynaklar(space),
        "gecmis": gecmis_ozet(space),
        "korpuslar": _korpuslar(space),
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
        """Oturum anahtarı: X-Kovan-Anahtar başlığı | ?anahtar= | kovan_panel_anahtar çerezi.

        ŞİMDİLİK KAPALI (SIFRE_DENETIMI_ACIK = False; kullanıcı isteği 2026-12-25): panel anahtarsız,
        araç gibi çalışır. Açmak için kovan_panel.py içinde SIFRE_DENETIMI_ACIK = True ya da
        KOVAN_PANEL_SIFRE=1 — aşağıdaki eski denetim aynen çalışır (yorumda değil, bayrağa bağlı).
        """
        if not getattr(self.server, "sifre_gerekli", sifre_denetimi_acik()):
            return True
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

    def _dosya_gonder(self, yol: Path, indirme_adi: str) -> None:
        """Dosyayı akış halinde indirmeye sunar (Content-Disposition: attachment)."""
        try:
            st = yol.stat()
            f = open(yol, "rb")
        except OSError as e:
            self._json_gonder(404, {"ok": False, "hata": f"dosya yok: {e}"})
            return
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(st.st_size))
            self.send_header("Content-Disposition", f'attachment; filename="{indirme_adi}"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            while True:
                parca = f.read(1024 * 1024)
                if not parca:
                    break
                self.wfile.write(parca)
        except OSError:
            pass
        finally:
            try:
                f.close()
            except OSError:
                pass

    def _korpus_indir(self, u) -> None:
        """GET /api/korpus/indir?ad=<slug>[&yenile=1] — korpus zip'ini indirir (yoksa/bayatsa isteğe bağlı üretir)."""
        qs = parse_qs(u.query)
        ad = (qs.get("ad") or [""])[0].strip()
        yenile = (qs.get("yenile") or ["0"])[0].strip().lower() in ("1", "true", "evet", "yes")
        try:
            import korpus_paketi as kk
            petek = kk.petek_bul(self.server.space, ad or None)
            if petek is None:
                self._json_gonder(404, {"ok": False, "hata": f"korpus bulunamadı: {ad or '(varsayılan)'}"})
                return
            slug = kk.tp._petek_slug(petek)
            zip_y = kk.korpus_zip_yolu(petek)
            if yenile or not zip_y.is_file():
                with _KORPUS_KILIT:
                    if yenile or not zip_y.is_file():
                        kk.korpus_uret(petek, kapsam="oto", sessiz=True)
                zip_y = kk.korpus_zip_yolu(petek)
            if not zip_y.is_file():
                self._json_gonder(404, {"ok": False, "hata": "korpus zip üretilemedi"})
                return
            self._dosya_gonder(zip_y, f"{slug}-korpus.zip")
        except Exception as e:
            self._json_gonder(500, {"ok": False, "hata": f"{type(e).__name__}: {e}"}, kapat=True)

    def _korpus_uret(self, u) -> None:
        """POST /api/korpus/uret?ad=<slug> — korpusu yeniden üretir (SKILL.md + klasör + zip)."""
        qs = parse_qs(u.query)
        ad = (qs.get("ad") or [""])[0].strip()
        try:
            import korpus_paketi as kk
            petek = kk.petek_bul(self.server.space, ad or None)
            if petek is None:
                self._json_gonder(404, {"ok": False, "hata": f"korpus bulunamadı: {ad or '(varsayılan)'}"})
                return
            with _KORPUS_KILIT:
                rapor = kk.korpus_uret(petek, kapsam="oto", sessiz=True)
            ozet = {k: rapor.get(k) for k in ("slug", "baslik", "kapsam", "eser_sayisi", "zip_boyut_mb",
                                              "sure_sn", "counts", "uyarilar", "fts5")}
            ozet["zip"] = Path(rapor["zip"]).name
            self._json_gonder(200, {"ok": True, "korpus": ozet, "korpuslar": _korpuslar(self.server.space)})
        except Exception as e:
            self._json_gonder(500, {"ok": False, "hata": f"{type(e).__name__}: {e}"})

    def _sor(self) -> None:
        """POST /api/sor {"soru": "..."} — cevap servisine sorar (ilk soruda modeller yüklenir)."""
        import cevap_servisi as cs
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            self._json_gonder(415, {"ok": False, "hata": "Content-Type application/json olmalı"}, kapat=True)
            return
        try:
            uzunluk = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            uzunluk = 0
        if not 0 < uzunluk <= 65536:
            self._json_gonder(400, {"ok": False, "hata": "geçersiz gövde boyutu"}, kapat=True)
            return
        try:
            veri = json.loads(self.rfile.read(uzunluk).decode("utf-8"))
            soru = veri.get("soru") if isinstance(veri, dict) else None
            if not isinstance(soru, str):
                raise ValueError("soru alanı gerekli")
            self._json_gonder(200, {"ok": True, "sonuc": self.server.servis.sor(soru)})
        except cs.ServisMesgul as e:
            self._json_gonder(409, {"ok": False, "hata": str(e)})
        except cs.ServisHatasi as e:
            self._json_gonder(503, {"ok": False, "hata": str(e)})
        except ValueError as e:
            self._json_gonder(400, {"ok": False, "hata": str(e)})

    def do_GET(self):
        if not self._kaynak_denetimi():
            return
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            _izinli, anahtar, _max = self._sunucu_ayar()
            self._gonder(200, sayfa_html_uret(anahtar).encode("utf-8"), "text/html; charset=utf-8")
            return
        if u.path == "/api/korpuslar":
            if not self._anahtar_denetimi():
                return
            self._json_gonder(200, {"korpuslar": _korpuslar(self.server.space)})
            return
        if u.path == "/api/korpus/indir":
            if not self._anahtar_denetimi():
                return
            self._korpus_indir(u)
            return
        if u.path in ("/api/durum", "/api/saglik"):
            if not self._anahtar_denetimi():
                return
            if u.path == "/api/durum":
                try:
                    d = durum_topla(self.server.space)
                    d["servis"] = self.server.servis.durum()
                    self._json_gonder(200, d)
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
        if u.path == "/api/korpus/uret":
            if not self._anahtar_denetimi():
                return
            self._korpus_uret(u)
            return
        if u.path in ("/api/sor", "/api/servis/kapat"):
            if not self._anahtar_denetimi():
                return
            if u.path == "/api/sor":
                self._sor()
            elif self.server.servis.kapat():
                self._json_gonder(200, {"ok": True})
            else:
                self._json_gonder(409, {"ok": False, "hata": "başka bir soru cevaplanıyor"})
            return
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


def sifre_denetimi_acik(deger=None) -> bool:
    """Şifre (oturum anahtarı) denetimi açık mı? Parametre > KOVAN_PANEL_SIFRE env > SIFRE_DENETIMI_ACIK.

    Varsayılan: KAPALI (SIFRE_DENETIMI_ACIK = False — panel araç modu). KOVAN_PANEL_SIFRE=1/true/evet
    ya da sunucu_kur(..., sifre_gerekli=True) ile eski 401 davranışı etkinleşir.
    """
    if deger is not None:
        return bool(deger)
    ham = os.environ.get(SIFRE_ENV, "").strip().lower()
    if ham in ("1", "true", "evet", "acik", "açık", "yes", "on"):
        return True
    if ham in ("0", "false", "hayir", "hayır", "kapali", "kapalı", "no", "off"):
        return False
    return bool(SIFRE_DENETIMI_ACIK)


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

    def __init__(self, adres, handler, space, anahtar=None, max_boyut=None, izinli_hostlar=None,
                 sifre_gerekli=None):
        self.space = Path(space)
        self.anahtar = str(anahtar) if anahtar else anahtar_uret()
        self.max_boyut = int(max_boyut) if max_boyut is not None else max_boyut_env()
        self.izinli_hostlar = (set(x.lower() for x in izinli_hostlar) if izinli_hostlar is not None
                               else izinli_hostlar_coz(adres[0]))
        self.sifre_gerekli = sifre_denetimi_acik(sifre_gerekli)  # varsayılan: KAPALI (araç modu)
        import cevap_servisi
        self.servis = cevap_servisi.CevapServisi(self.space)  # ilk soruya kadar süreç açmaz
        super().__init__(adres, handler)


def sunucu_kur(space, host: str = "127.0.0.1", port: int = 8090, anahtar=None,
               max_boyut=None, izinli_hostlar=None, sifre_gerekli=None) -> PanelSunucu:
    """Panel sunucusu kurar. anahtar boşsa KOVAN_PANEL_ANAHTAR ya da rastgele üretilir;
    max_boyut bayt (boşsa KOVAN_PANEL_MAX_BOYUT_MB / 200 MB); izinli_hostlar ek adlar;
    sifre_gerekli: None → KOVAN_PANEL_SIFRE / SIFRE_DENETIMI_ACIK (varsayılan KAPALI — araç modu)."""
    if anahtar is None:
        anahtar = os.environ.get(ANAHTAR_ENV, "").strip() or None
    izinli = izinli_hostlar_coz(host, izinli_hostlar)
    return PanelSunucu((host, int(port)), PanelHandler, space, anahtar=anahtar,
                       max_boyut=max_boyut, izinli_hostlar=izinli, sifre_gerekli=sifre_gerekli)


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
    if srv.sifre_gerekli:
        print(f"Oturum anahtarı: {srv.anahtar}  (HTML sayfasına gömülü; API istekleri {ANAHTAR_BASLIK} "
              f"başlığı ya da ?anahtar= ister)", flush=True)
    else:
        print("Şifre denetimi: KAPALI (araç modu — API anahtarsız). Açmak için: KOVAN_PANEL_SIFRE=1 "
              "ya da kovan_panel.py içinde SIFRE_DENETIMI_ACIK = True", flush=True)
    # Kaynak geçmişi kaydı (outputs/logs/kaynak_gecmisi.jsonl; 20 sn'de bir örnek; KOVAN_PANEL_GECMIS_SN=0 kapatır)
    try:
        _gec_sn = float(os.environ.get("KOVAN_PANEL_GECMIS_SN") or GECMIS_ARALIK_SN)
    except ValueError:
        _gec_sn = float(GECMIS_ARALIK_SN)
    if _gec_sn > 0:
        threading.Thread(target=_gecmis_dongusu, args=(space, _gec_sn), daemon=True,
                         name="kovan-kaynak-gecmisi").start()
        print(f"Kaynak geçmişi: {GECMIS_DOSYA} ({_gec_sn:g} sn'de bir; son {GECMIS_PENCERE_DK} dk özeti panelde)", flush=True)
    print("Durdurmak için Ctrl+C", flush=True)
    try:
        srv.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        print("\nPanel kapatılıyor…", flush=True)
    finally:
        try:
            srv.servis.kapat()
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
  .sekmeler{display:flex;gap:4px;border-bottom:1px solid #cbd5e1;margin-bottom:14px}
  .sekmeler a{padding:9px 16px;color:#475569;text-decoration:none;font-size:15px;font-weight:600;border-bottom:3px solid transparent;margin-bottom:-1px}
  .sekmeler a:hover{color:var(--yazi)}
  .sekmeler a[aria-current]{color:var(--mavi);border-bottom-color:var(--mavi)}
  .altmenu{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:14px}
  .altmenu a,.suzgec button{padding:6px 13px;border-radius:8px;border:1px solid #cbd5e1;background:#fff;color:#334155;text-decoration:none;font-size:14px}
  .altmenu a:hover{background:#f8fafc}
  .altmenu a[aria-current],.suzgec button[aria-pressed="true"]{background:#eff6ff;border-color:var(--mavi);color:#1d4ed8;font-weight:600}
  .suzgec{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px}
  .suzgec button{font-size:12.5px;padding:4px 10px}
  a:focus-visible,button:focus-visible{outline:2px solid var(--mavi);outline-offset:2px}
  .adimlar{list-style:none;margin:14px 0 0;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px}
  .adimlar li{border-top:4px solid #dbe1e9;padding-top:7px}
  .adimlar li.bitti{border-top-color:var(--yesil)}
  .adimlar li.suruyor{border-top-color:var(--mavi)}
  .adimlar li.hata{border-top-color:var(--kirmizi)}
  .adim-ad{font-weight:650}
  .bos{padding:26px 12px;text-align:center;color:var(--soluk)}
  .bos b{display:block;color:var(--yazi);font-size:15px;margin-bottom:4px}
  .ornek-serit{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;background:#fef3c7;color:#78350f;border-radius:8px;padding:8px 12px;margin-bottom:14px}
  .ornek-serit[hidden]{display:none}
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

  <nav class="sekmeler" aria-label="Ana menü">
    <a href="#petek" data-sekme="petek">Petek</a>
    <a href="#collecting" data-sekme="collecting">Collecting</a>
  </nav>

  <div id="sekme-collecting" hidden>
    <nav class="altmenu" aria-label="Collecting menüsü">
      <a href="#collecting" data-alt="arastirma">Araştırma</a>
      <a href="#collecting/sira" data-alt="sira">Sıradakiler</a>
      <a href="#collecting/yontemler" data-alt="yontemler">Yöntemler</a>
      <a href="#collecting/bulunanlar" data-alt="bulunanlar">Bulunanlar</a>
    </nav>
    <div class="ornek-serit" id="tOrnekSerit" hidden><span><b>Örnek veri.</b> Tasarımı göstermek içindir; gerçek bir toplama işi değildir.</span><button id="btnOrnekKapat">Örneği kapat</button></div>

    <div id="alt-arastirma" hidden>
      <section class="kart" id="tArastirma"></section>
      <section class="kart" id="tGunlukKart" hidden><h2>Son olaylar</h2><div class="liste" id="tGunluk"></div></section>
    </div>
    <div id="alt-sira" hidden><section class="kart"><h2>Sıradaki korpuslar</h2><div id="tSira"></div></section></div>
    <div id="alt-yontemler" hidden><section class="kart"><h2>Toplama yöntemleri</h2><div id="tYontem"></div></section></div>
    <div id="alt-bulunanlar" hidden>
      <section class="kart">
        <h2>Bulunan kaynaklar <span class="kucuk" id="tBulunanSayi"></span></h2>
        <div id="tSuzgecKutu"><input type="search" id="tAra" class="ara" placeholder="Eser veya site ara…" aria-label="Bulunanlarda ara"><div class="suzgec" id="tSuzgec"></div></div>
        <div id="tBulunan"></div>
      </section>
    </div>
  </div>

  <div id="sekme-petek">
  <section class="kart">
    <h2>Soru sor <span class="kucuk" id="servisDurum"></span></h2>
    <textarea id="soru" rows="2" maxlength="2000" placeholder="Sorunuzu yazın (Enter gönderir, Shift+Enter yeni satır)"></textarea>
    <div class="satir">
      <button id="btnSor">Sor</button>
      <button id="btnServisKapat" hidden>Modelleri bellekten çıkar</button>
      <span class="alt" id="soruDurum"></span>
    </div>
    <div id="cevap" hidden style="white-space:pre-wrap;overflow-wrap:anywhere;margin-top:12px;line-height:1.55"></div>
    <div id="cevapKaynak" class="alt" style="margin-top:10px"></div>
  </section>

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
        <div><div class="k-et">RAM (fiziksel)</div><div class="k-deger" id="ram">—</div><div class="bar kucuk-bar"><div class="bar-ic" id="ramBar"></div></div></div>
        <div><div class="k-et">Sanal bellek (pagefile)</div><div class="k-deger" id="sanal">—</div><div class="bar kucuk-bar"><div class="bar-ic" id="sanalBar"></div></div></div>
        <div><div class="k-et">GPU</div><div class="k-deger" id="gpu">—</div><div class="bar kucuk-bar"><div class="bar-ic" id="gpuBar"></div></div></div>
        <div><div class="k-et">Disk (boş)</div><div class="k-deger" id="disk">—</div><div class="bar kucuk-bar"><div class="bar-ic" id="diskBar"></div></div></div>
      </div>
      <table class="tbl" id="surecTbl"><thead><tr><th>KOVAN süreci</th><th>PID</th><th>RAM</th><th>CPU (toplam)</th><th>CPU % (anlık)</th></tr></thead><tbody></tbody></table>
      <div class="alt" id="gecmisOzet" style="margin-top:10px"></div>
      <table class="tbl" id="gecmisTbl" style="margin-top:6px"><thead><tr><th>Süreç — son 60 dk (kayıt: outputs/logs/kaynak_gecmisi.jsonl)</th><th>Örnek</th><th>RAM ort / max</th><th>CPU % ort / max</th><th>CPU süresi</th><th>RAM·dk</th></tr></thead><tbody></tbody></table>
    </section>
  </div>

  <section class="kart">
    <h2>Çıktılar <span class="kucuk" id="ciktiZaman"></span></h2>
    <div class="kpi-grid" id="kpi"></div>
    <div class="alt" id="ciktiAlt" style="margin-top:10px"></div>
    <div id="boyutlar" class="cipler"></div>
  </section>

  <section class="kart">
    <h2>Korpuslar <span class="kucuk">— ajan / RAG için indirilebilir korpus: SKILL.md + klasör (.zip)</span></h2>
    <div class="scroll"><table class="tbl" id="korpusTbl">
      <thead><tr><th>Korpus</th><th>Kapsam</th><th>Eser</th><th>Chunk</th><th>Kart</th><th>Zip</th><th>Durum</th><th>İndir</th></tr></thead>
      <tbody></tbody>
    </table></div>
    <div class="alt" style="margin-top:8px">Zip içeriği: <b>SKILL.md</b> (ajan kılavuzu — bu korpusta ne var, nasıl aranır, nasıl okunur, nasıl atıf verilir) + <b>&lt;korpus&gt;-korpus/</b> klasörü (tam metinler, lexical indeks, kavram kartları, graf, arama aracı <code>arac/space_explore.py</code>). Her şey klasörün içindedir; çevrimdışı, GPU'suz, Python 3 stdlib yeterli. Varsayılan kapsam: yalnız açık lisanslı eserler (<code>kimlikler.json</code>).</div>
    <div class="alt" id="korpusDurum" style="margin-top:4px"></div>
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
function yz(v){ return (v === null || v === undefined) ? '—' : ('%' + Number(v).toLocaleString('tr-TR')); }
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

  // Cevap servisi
  const sv = (d.servis || {}).durum;
  $('servisDurum').textContent = '— ' + ({kapali:'modeller kapalı', yukleniyor:'modeller yükleniyor', hazir:'modeller hazır', mesgul:'cevaplıyor'}[sv] || '');
  $('btnServisKapat').hidden = sv !== 'hazir';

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
  if (r.ram){ $('ram').textContent = yz(r.ram.yuzde) + ' · ' + r.ram.kullanilan_gb + ' / ' + r.ram.toplam_gb + ' GB'; bar('ramBar', r.ram.yuzde, r.ram.yuzde > 85 ? '#dc2626' : '#2563eb'); } else { $('ram').textContent = '—'; }
  if (r.sanal && r.sanal.toplam_gb > 0){ $('sanal').textContent = yz(r.sanal.yuzde) + ' · ' + r.sanal.kullanilan_gb + ' / ' + r.sanal.toplam_gb + ' GB'; bar('sanalBar', r.sanal.yuzde, r.sanal.yuzde > 85 ? '#dc2626' : '#2563eb'); } else { $('sanal').textContent = 'yok'; bar('sanalBar', 0); }
  if (r.gpu && r.gpu.var){ $('gpu').textContent = yz(r.gpu.kullanim_yuzde) + ' · VRAM ' + (Math.round(r.gpu.vram_mb/102.4)/10) + ' / ' + (Math.round(r.gpu.vram_toplam_mb/102.4)/10) + ' GB (' + yz(r.gpu.vram_yuzde) + ')'; bar('gpuBar', r.gpu.kullanim_yuzde, '#16a34a'); } else { $('gpu').textContent = 'yok'; bar('gpuBar', 0); }
  if (r.disk){ $('disk').textContent = 'boş ' + r.disk.bos_gb + ' / ' + r.disk.toplam_gb + ' GB · ' + yz(r.disk.kullanilan_yuzde) + ' dolu'; bar('diskBar', 100 - r.disk.kullanilan_yuzde, '#16a34a'); } else { $('disk').textContent = '—'; }
  const tb = $('surecTbl').querySelector('tbody'); tb.innerHTML = '';
  const sc = r.surecler || [];
  if (!sc.length){ const tr = el('tr'); const td = el('td', 'alt', 'Çalışan KOVAN Python süreci yok'); td.colSpan = 5; tr.appendChild(td); tb.appendChild(tr); }
  sc.forEach(s => { const tr = el('tr'); tr.appendChild(el('td', '', s.script)); tr.appendChild(el('td', '', String(s.pid))); tr.appendChild(el('td', '', Math.round(s.ram_mb) + ' MB')); tr.appendChild(el('td', '', Math.round(s.cpu_sn) + ' sn')); tr.appendChild(el('td', '', (s.cpu_yuzde === null || s.cpu_yuzde === undefined) ? '—' : ('%' + s.cpu_yuzde))); tb.appendChild(tr); });
  gecmisiCiz(d.gecmis || {});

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

  // Korpuslar (indirilebilir ajan korpusları)
  korpuslariCiz(d.korpuslar || []);

  // Eserler
  sonVeri = d; eserleriCiz();
  toplamaCiz(d.toplama);
}

// ---- kaynak geçmişi (son 60 dk özeti) ----
function gecmisiCiz(g){
  const oz = $('gecmisOzet'), tb = $('gecmisTbl').querySelector('tbody'); if (!oz || !tb) return;
  tb.innerHTML = '';
  if (!g || !g.var || !g.ornek_sayisi){
    oz.textContent = "Kaynak geçmişi: henüz kayıt yok — panel 20 sn'de bir outputs/logs/kaynak_gecmisi.jsonl dosyasına yazar.";
    return;
  }
  const p = [];
  if (g.cpu) p.push('CPU ort ' + yz(g.cpu.ort) + ' / max ' + yz(g.cpu.max));
  if (g.ram) p.push('RAM ort ' + yz(g.ram.ort_yuzde) + ' / max ' + yz(g.ram.max_yuzde) + ' (' + g.ram.max_gb + ' / ' + g.ram.toplam_gb + ' GB)');
  if (g.sanal) p.push('sanal ort ' + yz(g.sanal.ort_yuzde) + ' / max ' + yz(g.sanal.max_yuzde));
  if (g.gpu) p.push('GPU ort ' + yz(g.gpu.ort) + ' / max ' + yz(g.gpu.max));
  oz.textContent = 'Kaynak geçmişi — son ' + g.pencere_dk + ' dk: ' + bicim(g.ornek_sayisi) + ' örnek (' + g.ilk + '–' + g.son + ') · ' + p.join(' · ');
  (g.surecler || []).forEach(s => {
    const tr = el('tr');
    tr.appendChild(el('td', '', s.script));
    tr.appendChild(el('td', '', bicim(s.ornek)));
    tr.appendChild(el('td', '', s.ram_ort_gb + ' / ' + s.ram_max_gb + ' GB'));
    tr.appendChild(el('td', '', (s.cpu_ort === null || s.cpu_ort === undefined ? '—' : '%' + s.cpu_ort) + ' / ' + (s.cpu_max === null || s.cpu_max === undefined ? '—' : '%' + s.cpu_max)));
    tr.appendChild(el('td', '', bicim(Math.round(s.cpu_sn || 0)) + ' sn'));
    tr.appendChild(el('td', '', (s.ram_gb_dk || 0) + ' GB·dk'));
    tb.appendChild(tr);
  });
}

// ---- korpuslar (indir / üret) ----
function korpuslariCiz(list){
  const tb = $('korpusTbl').querySelector('tbody'); if (!tb) return;
  tb.innerHTML = '';
  if (!list.length){ const tr = el('tr'); const td = el('td', 'alt', 'Korpus bulunamadı'); td.colSpan = 8; tr.appendChild(td); tb.appendChild(tr); return; }
  list.forEach(k => {
    const tr = el('tr');
    tr.appendChild(el('td', '', k.slug + (k.baslik ? ' — ' + k.baslik : '')));
    tr.appendChild(el('td', '', k.kapsam || '—'));
    tr.appendChild(el('td', '', bicim(k.eser || 0)));
    tr.appendChild(el('td', '', (k.chunk === null || k.chunk === undefined) ? '—' : bicim(k.chunk)));
    tr.appendChild(el('td', '', (k.kart === null || k.kart === undefined) ? '—' : bicim(k.kart)));
    tr.appendChild(el('td', '', k.zip ? mbYaz(k.zip_boyut_mb) : '—'));
    let durum = k.hata ? ('hata: ' + k.hata) : (k.durum === 'hazir' ? 'hazır' : k.durum === 'eski' ? 'güncel değil — Yenile' : 'henüz üretilmedi');
    const tdD = el('td', '', durum);
    if (k.durum === 'hazir') tdD.style.color = '#166534';
    else if (k.durum === 'eski' || k.hata) tdD.style.color = '#991b1b';
    tr.appendChild(tdD);
    const tdB = el('td');
    const bInd = el('button', '', k.zip ? 'İndir' : 'İndir (üret)'); bInd.onclick = () => korpusIndir(k.slug, bInd);
    const bUret = el('button', '', k.durum === 'hazir' ? 'Yenile' : 'Üret'); bUret.style.marginLeft = '6px';
    bUret.title = 'Korpusu bu peteğin güncel hâlinden yeniden üret (SKILL.md + klasör + zip)';
    bUret.onclick = () => korpusUret(k.slug, bUret);
    tdB.appendChild(bInd); tdB.appendChild(bUret); tr.appendChild(tdB);
    tb.appendChild(tr);
  });
}
async function korpusIndir(slug, btn){
  const dur = $('korpusDurum'); const eski = btn.textContent; btn.disabled = true; btn.textContent = 'Hazırlanıyor…';
  // kaynak petek değiştiyse (durum: eski) indirmeden önce otomatik tazele
  const kayit = ((sonVeri && sonVeri.korpuslar) || []).find(k => k.slug === slug);
  const bayat = !!(kayit && kayit.durum === 'eski');
  const url = '/api/korpus/indir?ad=' + encodeURIComponent(slug) + (bayat ? '&yenile=1' : '');
  dur.textContent = bayat ? ('Korpus güncelleniyor (' + slug + ' — kaynak petek değişti)… ~1 dk')
                          : ('Korpus hazırlanıyor (' + slug + ')… ilk üretim ~1 dk sürebilir…');
  try {
    const r = await fetch(url, {cache:'no-store', headers: apiBaslik()});
    const ct = r.headers.get('Content-Type') || '';
    if (!r.ok || ct.indexOf('application/zip') < 0){
      let j = null; try { j = await r.json(); } catch(e) { j = {hata: 'HTTP ' + r.status}; }
      throw new Error(j.hata || ('HTTP ' + r.status));
    }
    const blob = await r.blob();
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = slug + '-korpus.zip';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    dur.textContent = 'İndirildi: ' + slug + '-korpus.zip (' + mbYaz(blob.size / 1048576) + ')';
    await yenile();
  } catch(e){ dur.textContent = 'Korpus indirilemedi: ' + e.message; }
  finally { btn.disabled = false; btn.textContent = eski; }
}
async function korpusUret(slug, btn){
  const dur = $('korpusDurum'); const eski = btn.textContent; btn.disabled = true; btn.textContent = 'Üretiliyor…';
  dur.textContent = 'Korpus üretiliyor (' + slug + ')… ~1 dk';
  try {
    const r = await fetch('/api/korpus/uret?ad=' + encodeURIComponent(slug), {method:'POST', headers: apiBaslik()});
    let j = null; try { j = await r.json(); } catch(e) { j = {hata: 'yanıt okunamadı'}; }
    if (!r.ok || !j.ok) throw new Error(j.hata || ('HTTP ' + r.status));
    const kp = j.korpus || {};
    dur.textContent = 'Korpus hazır: ' + slug + ' · ' + mbYaz(kp.zip_boyut_mb || 0) + ' · ' + bicim(kp.eser_sayisi || 0) + ' eser · ' + (kp.sure_sn || '?') + ' sn';
    await yenile();
  } catch(e){ dur.textContent = 'Korpus üretilemedi: ' + e.message; }
  finally { btn.disabled = false; btn.textContent = eski; }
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

// Başlık ve **kalın** biçimi; yalnız textContent kullanır (cevaptaki HTML çalışmaz).
function cevapCiz(kutu, metin){
  kutu.textContent = '';
  metin.split('\n').forEach(satir => {
    const b = satir.match(/^#{1,6}\s+(.*)$/), e = el('div');
    if (b){ e.style.fontWeight = '600'; e.style.fontSize = '1.08em'; }
    e.style.minHeight = '0.8em';
    (b ? b[1] : satir).split(/(\*\*[^*]+\*\*)/).forEach(p => {
      if (/^\*\*[^*]+\*\*$/.test(p)) e.appendChild(el('strong', '', p.slice(2, -2)));
      else if (p) e.appendChild(document.createTextNode(p));
    });
    kutu.appendChild(e);
  });
}

async function soruSor(){
  const soru = $('soru').value.trim();
  if (!soru) return;
  const b = $('btnSor'), t0 = Date.now();
  b.disabled = true; $('cevap').hidden = true; $('cevapKaynak').textContent = '';
  const say = setInterval(() => { $('soruDurum').textContent = 'Cevap hazırlanıyor… ' + Math.round((Date.now()-t0)/1000) + ' sn (ilk soruda modeller yüklenir)'; }, 500);
  try {
    const r = await fetch('/api/sor', {method:'POST', headers: apiBaslik({'Content-Type':'application/json'}), body: JSON.stringify({soru})});
    const j = await r.json();
    if (!r.ok) throw new Error(j.hata || ('HTTP ' + r.status));
    const s = j.sonuc || {};
    cevapCiz($('cevap'), s.text || ''); $('cevap').hidden = !s.text;
    (s.sources || []).forEach((k, i) => $('cevapKaynak').appendChild(el('div', '', 'K' + (i+1) + ' · ' + k)));
    if (!(s.sources || []).length && s.sources_note) $('cevapKaynak').textContent = s.sources_note;
    $('soruDurum').textContent = [s.hata ? ('Hata: ' + s.hata) : (s.etiket || ''), s.uyari, Math.round((Date.now()-t0)/1000) + ' sn'].filter(Boolean).join(' · ');
  } catch(e){ $('soruDurum').textContent = 'Cevap alınamadı: ' + e.message; }
  finally { clearInterval(say); b.disabled = false; }
}
$('btnSor').onclick = soruSor;
$('soru').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey){ e.preventDefault(); if (!$('btnSor').disabled) soruSor(); } });
$('btnServisKapat').onclick = async () => {
  try {
    const r = await fetch('/api/servis/kapat', {method:'POST', headers: apiBaslik()});
    const j = await r.json(); $('soruDurum').textContent = r.ok ? 'Modeller bellekten çıkarıldı' : j.hata;
  } catch(e){ $('soruDurum').textContent = 'Kapatılamadı: ' + e.message; }
};

$('btnMetin').onclick = async () => {
  const t = $('metin').value;
  if (!t.trim()) return;
  const ad = 'yapistir-' + Date.now() + '.txt';
  try { await tekYukle(new File([t], ad, {type: 'text/plain'})); $('metin').value = ''; $('yukleDurum').textContent = 'Metin kuyruğa eklendi'; await yenile(); }
  catch(e){ $('yukleDurum').textContent = 'Metin eklenemedi: ' + e.message; }
};

// ---- sekmeler (adres: #petek, #collecting, #collecting/sira …; yenileyince aynı yerde kalır) ----
function sekmeAc(){
  const [ana, alt] = location.hash.slice(1).split('/');
  const sekme = ana === 'collecting' ? 'collecting' : 'petek';
  const altSec = ['sira', 'yontemler', 'bulunanlar'].includes(alt) ? alt : 'arastirma';
  const isaretle = (a, acik) => { if (acik) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); };
  document.querySelectorAll('[data-sekme]').forEach(a => { isaretle(a, a.dataset.sekme === sekme); $('sekme-' + a.dataset.sekme).hidden = a.dataset.sekme !== sekme; });
  document.querySelectorAll('[data-alt]').forEach(a => { isaretle(a, a.dataset.alt === altSec); $('alt-' + a.dataset.alt).hidden = a.dataset.alt !== altSec; });
}
window.addEventListener('hashchange', sekmeAc);

// ---- Collecting: d.toplama verisini çizer (alanlar: docs/panel.md). Sunucu bu alanı henüz göndermiyor. ----
const T_ADIMLAR = [['kapsam','Kapsam'],['arama','Arama'],['eleme','Eleme'],['indirme','İndirme'],['dogrulama','Doğrulama'],['teslim','Kuyruğa teslim']];
const T_ADIM_DURUM = {bekliyor:'Bekliyor', suruyor:'Sürüyor', bitti:'Bitti', hata:'Hata'};
const T_DURUM = {aday:['Aday',''], indiriliyor:['İndiriliyor','calisiyor'], dogrulandi:['Doğrulandı','ok'], elle:['Elle indirilecek','calisiyor'], elendi:['Elendi','hata']};
const T_ORNEK = {
  aktif:{ad:'ornek-korpus', konu:'Örnek konu: kompozit yapılar', durum:'suruyor', baslangic:'10:20',
    adimlar:{kapsam:{durum:'bitti',not:'6 alt konu'}, arama:{durum:'bitti',not:'84 aday'}, eleme:{durum:'bitti',not:'31 uygun'}, indirme:{durum:'suruyor',not:'12 / 31'}, dogrulama:{durum:'bekliyor'}, teslim:{durum:'bekliyor'}}},
  sira:[{ad:'ornek-korpus-2', konu:'Örnek konu: itki sistemleri', not:'Kapsamı hazır'},{ad:'ornek-korpus-3', konu:'Örnek konu: aviyonik', not:'Kapsamı yazılacak'}],
  yontemler:[{ad:'Web tarama (scraping)', aciklama:'Sitelerdeki sayfaları gezip dosya bağlantılarını bulur', durum:'suruyor', bulunan:46},{ad:'Katalog / API', aciklama:'Açık arşivlerin arama servislerini sorgular', durum:'bitti', bulunan:38},{ad:'Elle ekleme', aciklama:'Kullanıcının verdiği dosya ve bağlantılar', durum:'bekliyor', bulunan:0}],
  bulunanlar:[{eser:'Örnek eser A', site:'arsiv.example', yontem:'Katalog / API', lisans:'Açık', durum:'dogrulandi'},{eser:'Örnek eser B', site:'universite.example', yontem:'Web tarama', lisans:'Kişisel kullanım', durum:'indiriliyor'},{eser:'Örnek eser C', site:'yayinci.example', yontem:'Web tarama', lisans:'Belirsiz', durum:'elle', not:'Site otomatik indirmeye izin vermiyor'},{eser:'Örnek eser D', site:'arsiv.example', yontem:'Katalog / API', lisans:'Açık', durum:'elendi', not:'Başlık içerikle uyuşmuyor'},{eser:'Örnek eser E', site:'arsiv.example', yontem:'Katalog / API', lisans:'Açık', durum:'aday'}],
  gunluk:[{zaman:'10:52', metin:'Örnek eser A doğrulandı'},{zaman:'10:49', metin:'Örnek eser C elle indirilecekler listesine alındı'},{zaman:'10:41', metin:'Eleme bitti: 84 adaydan 31 uygun'}]
};
let tVeri = {}, tOrnek = false, tSon = '', tSecili = '';
function bos(kutu, baslik, metin){ const e = el('div', 'bos'); e.appendChild(el('b', '', baslik)); e.appendChild(el('span', '', metin)); kutu.appendChild(e); return e; }
function tablo(kutu, basliklar, satirlar){
  const s = el('div', 'scroll'), t = el('table', 'tbl'), h = el('tr'), th = el('thead'), tb = el('tbody');
  basliklar.forEach(b => h.appendChild(el('th', '', b))); th.appendChild(h);
  satirlar.forEach(r => { const tr = el('tr'); r.forEach(v => { const td = el('td'); if (v instanceof Node) td.appendChild(v); else td.textContent = (v === undefined || v === null || v === '') ? '—' : v; tr.appendChild(td); }); tb.appendChild(tr); });
  t.append(th, tb); s.appendChild(t); kutu.appendChild(s);
}
function toplamaCiz(gelen){
  const v = tOrnek ? T_ORNEK : (gelen || {}), imza = JSON.stringify(v);
  if (imza === tSon) return;
  tSon = imza; tVeri = v;
  $('tOrnekSerit').hidden = !tOrnek;
  const ar = $('tArastirma'), a = v.aktif; ar.textContent = '';
  if (!a){
    const b = bos(ar, 'Şu an süren araştırma yok', 'Toplama yöntemi tanımlanınca süren ya da sıradaki korpusun araştırması burada görünecek.');
    const d = el('div', 'satir'), btn = el('button', '', 'Tasarımı örnek veriyle göster'); d.style.justifyContent = 'center';
    btn.onclick = () => { tOrnek = true; toplamaCiz(); }; d.appendChild(btn); b.appendChild(d);
  } else {
    ar.appendChild(el('h2', '', a.durum === 'sirada' ? 'Sıradaki korpusun araştırması' : 'Süren araştırma'));
    ar.appendChild(el('div', 'buyuk', a.konu || a.ad));
    ar.appendChild(el('div', 'alt', 'Korpus: ' + a.ad + (a.baslangic ? ' · başlangıç ' + a.baslangic : '')));
    const ol = el('ol', 'adimlar');
    T_ADIMLAR.forEach(([k, ad]) => { const x = (a.adimlar || {})[k] || {}, d = T_ADIM_DURUM[x.durum] ? x.durum : 'bekliyor', li = el('li', d);
      li.appendChild(el('div', 'adim-ad', ad)); li.appendChild(el('div', 'alt', T_ADIM_DURUM[d] + (x.not ? ' · ' + x.not : ''))); ol.appendChild(li); });
    ar.appendChild(ol);
  }
  const g = v.gunluk || []; $('tGunlukKart').hidden = !g.length; $('tGunluk').textContent = '';
  g.forEach(x => $('tGunluk').appendChild(el('div', '', x.zaman + '  ' + x.metin)));
  const s = $('tSira'); s.textContent = '';
  if ((v.sira || []).length) tablo(s, ['Sıra', 'Konu', 'Korpus', 'Hazırlık'], v.sira.map((x, i) => [String(i + 1), x.konu, x.ad, x.not]));
  else bos(s, 'Sırada korpus yok', 'Araştırılacak korpuslar işlenme sırasıyla burada listelenecek.');
  const y = $('tYontem'); y.textContent = '';
  if ((v.yontemler || []).length) tablo(y, ['Yöntem', 'Ne yapar', 'Durum', 'Bulunan'], v.yontemler.map(x => [x.ad, x.aciklama, T_ADIM_DURUM[x.durum], bicim(x.bulunan)]));
  else bos(y, 'Yöntem tanımlı değil', 'Web tarama ve diğer toplama yöntemleri, durumları ve buldukları kaynak sayısıyla burada görünecek.');
  bulunanCiz();
}
function bulunanCiz(){
  const hepsi = tVeri.bulunanlar || [], kutu = $('tBulunan'), sz = $('tSuzgec'); kutu.textContent = ''; sz.textContent = '';
  $('tSuzgecKutu').hidden = !hepsi.length; $('tBulunanSayi').textContent = '';
  if (!hepsi.length){ bos(kutu, 'Henüz kaynak bulunmadı', 'Bulunan eserler; sitesi, lisansı ve doğrulama durumuyla burada listelenecek.'); return; }
  [['', 'Tümü']].concat(Object.entries(T_DURUM).map(([k, d]) => [k, d[0]])).forEach(([k, ad]) => {
    const b = el('button', '', ad + ' ' + bicim(k ? hepsi.filter(x => x.durum === k).length : hepsi.length));
    b.setAttribute('aria-pressed', String(k === tSecili)); b.onclick = () => { tSecili = k; bulunanCiz(); $('tSuzgec').querySelector('[aria-pressed="true"]').focus(); }; sz.appendChild(b); });
  const q = $('tAra').value.toLocaleLowerCase('tr-TR');
  const l = hepsi.filter(x => (!tSecili || x.durum === tSecili) && (x.eser + ' ' + (x.site || '')).toLocaleLowerCase('tr-TR').includes(q));
  $('tBulunanSayi').textContent = '— ' + bicim(l.length) + ' / ' + bicim(hepsi.length);
  if (!l.length){ bos(kutu, 'Eşleşen kaynak yok', 'Aramayı veya durum seçimini değiştirin.'); return; }
  tablo(kutu, ['Eser', 'Site', 'Yöntem', 'Lisans', 'Durum', 'Not'], l.map(x => { const d = T_DURUM[x.durum] || [x.durum || '—', '']; return [x.eser, x.site, x.yontem, x.lisans, el('span', 'cip ' + d[1], d[0]), x.not]; }));
}
$('tAra').oninput = bulunanCiz;
$('btnOrnekKapat').onclick = () => { tOrnek = false; tSecili = ''; $('tAra').value = ''; toplamaCiz(sonVeri && sonVeri.toplama); };
sekmeAc(); toplamaCiz();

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

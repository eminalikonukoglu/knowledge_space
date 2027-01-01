# -*- coding: utf-8 -*-
"""UZAY (KOVAN paneli) — hafif, stdlib tabanlı yerel arayüz (tarayıcıdan durum + kuyruk + yükleme).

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
OTONOM_ENV = "KOVAN_PANEL_OTONOM"   # sunucu düzeyinde otonom işleyici (inbox → grind → pack → korpus): varsayılan AÇIK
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

    # --- kuyruk görselleştirmesi: son turda işlenen öğeler (grind.log intake satırları + cleaned) ---
    islenenler, ilerleme = [], None
    try:
        glog = logs / "grind.log"
        satirlar = []
        if glog.is_file():
            boyut = glog.stat().st_size
            with open(glog, "rb") as gf:
                if boyut > 400_000:
                    gf.seek(boyut - 400_000)
                satirlar = gf.read().decode("utf-8", "replace").splitlines()
        kalip = re.compile(r"\[tur (\d+)\] intake: alindi: (.+?) -> sources/raw/(.+?)\s+\(sha256=")
        tur_ogeler = {}
        for s in satirlar:
            m = kalip.search(s)
            if not m:
                continue
            no, ham_ad, hedef = int(m.group(1)), m.group(2).strip(), m.group(3).strip()
            slug = Path(hedef).stem
            if slug:
                tur_ogeler.setdefault(no, {}).setdefault(slug, {"slug": slug, "ad": ham_ad, "durum": "sirada"})
        # Güncel turda intake kaydı olmayabilir (ör. yarıda kalan turun devamı: inbox boş) →
        # intake kaydı olan en son turun öğelerini göster; güncel turun intake'si varsa onu kullan.
        guncel_tur = st.get("cycle") if isinstance(st.get("cycle"), int) else None
        if guncel_tur in tur_ogeler:
            secilen_tur = guncel_tur
        elif tur_ogeler:
            secilen_tur = max(tur_ogeler)
        else:
            secilen_tur = None
        ogeler = tur_ogeler.get(secilen_tur, {}) if secilen_tur is not None else {}
        if ogeler:
            sirali = sorted(ogeler.values(), key=lambda x: x["slug"])
            aktif_asama = current if grinder_calisiyor else None
            ilk_bekleyen = None
            for x in sirali:
                try:
                    bitmis = (cleaned / x["slug"]).is_dir() or (cleaned / x["slug"] / (x["slug"] + ".md")).is_file()
                except OSError:
                    bitmis = False
                if bitmis:
                    x["durum"] = "bitti"
                elif ilk_bekleyen is None:
                    ilk_bekleyen = x
            if grinder_calisiyor:
                if ilk_bekleyen is not None:
                    if aktif_asama == "convert" or aktif_asama is None:
                        ilk_bekleyen["durum"] = "isleniyor"
                    elif aktif_asama in ASAMA_SIRASI and ASAMA_SIRASI.index(aktif_asama) > ASAMA_SIRASI.index("convert"):
                        for x in sirali:
                            if x["durum"] == "sirada":
                                x["durum"] = "atlandi"
            else:
                for x in sirali:
                    if x["durum"] == "sirada":
                        x["durum"] = "atlandi"
            bitti_n = sum(1 for x in sirali if x["durum"] == "bitti")
            ilerleme = {
                "toplam": len(sirali), "bitti": bitti_n, "tur": secilen_tur,
                "yuzde": round(100.0 * bitti_n / len(sirali), 1) if sirali else 0.0,
                "asama": aktif_asama if grinder_calisiyor else (st.get("current_stage") or None),
                "grinder_calisiyor": bool(grinder_calisiyor),
                "isleniyor": (ilk_bekleyen or {}).get("slug") if (grinder_calisiyor and ilk_bekleyen is not None and ilk_bekleyen.get("durum") == "isleniyor") else None,
            }
            islenenler = sirali[:80]
    except Exception:
        islenenler, ilerleme = [], None

    son_islenenler = []
    try:
        if cleaned.is_dir():
            dizinler = sorted((d for d in cleaned.iterdir() if d.is_dir()),
                              key=lambda d: d.stat().st_mtime, reverse=True)[:6]
            for d in dizinler:
                son_islenenler.append({"slug": d.name,
                                       "zaman": time.strftime("%d %H:%M", time.localtime(d.stat().st_mtime)),
                                       "yeni": (time.time() - d.stat().st_mtime) < 3600})
    except OSError:
        son_islenenler = []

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
        "islenenler": islenenler,
        "ilerleme": ilerleme,
        "son_islenenler": son_islenenler,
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


def _kitaplik(space: Path) -> dict:
    """Bu bilgisayardaki tüm eserler (ad, yazar, sayfa, kullanım) ve toplam sayılar.

    `ciktilar.kitaplar` yalnız manifest'teki (paylaşılabilir) eserleri içerir; burası `cleaned/` altındaki hepsini sayar.
    """
    cd, kim_yol, mf_yol = space / "cleaned", space / "kimlikler.json", space / "manifest.json"
    imza = tuple(p.stat().st_mtime_ns if p.exists() else 0 for p in (cd, kim_yol, mf_yol))
    anahtar, simdi = ("kitaplik", str(space), imza), time.time()
    with _CACHE_KILIT:
        kayit = _CACHE.get(anahtar)
        if kayit and simdi - kayit[0] < 60:
            return kayit[1]
    kim = _json(kim_yol, None)
    kim = kim.get("eserler") if isinstance(kim, dict) else None
    kim = kim if isinstance(kim, dict) else {}
    mf = _json(mf_yol, None)
    mf = mf if isinstance(mf, dict) else {}
    eserler = []
    for d in (sorted(cd.iterdir()) if cd.is_dir() else []):
        if not (d.is_dir() and (d / f"{d.name}.md").is_file()):
            continue
        meta = _json(d / "_meta.json", None)
        k = kim.get(d.name)
        meta, k = (x if isinstance(x, dict) else {} for x in (meta, k))
        eserler.append({"slug": d.name, "baslik": k.get("baslik"), "yazar": k.get("yazar"), "yil": k.get("yil"),
                        "kullanim": k.get("kullanim"), "sayfa": meta.get("pages")})
    sayilar = mf.get("local_counts") or mf.get("counts") or {}
    deger = {"eserler": eserler, "sayilar": {a: sayilar.get(a) for a in ("chunks", "cards", "relations")}}
    with _CACHE_KILIT:
        _CACHE[anahtar] = (simdi, deger)
    return deger


def _korpuslar(space) -> list:
    """Panelin 'Korpuslar' listesi (korpus_paketi.korpus_listesi; hata panelı düşürmez → [])."""
    try:
        import korpus_paketi as kk
        return kk.korpus_listesi(space)
    except Exception:
        return []


def petek_listesi(space) -> list:
    """Korpus seçicinin seçenekleri: [{"slug" (klasör adı), "baslik", "eser" (aranabilen), "hazirlanan"}], ada göre.

    Arama korpusun ortak dizinini (_all) okur: ondan sonra dizinlenmiş eser henüz aranamaz, "hazırlanan" sayılır.
    """
    try:
        import korpus_paketi as kk
        out = []
        for p in kk.korpus_petekleri(space):
            c, d = p / "cleaned", p / "index" / "vector"
            cevrilen = {x.name for x in c.iterdir() if x.is_dir()} if c.is_dir() else set()
            yazim = {x.name[:-4]: x.stat().st_mtime for x in os.scandir(d) if x.name.endswith(".npy")} if d.is_dir() else {}
            aranan = {s for s in cevrilen if s in yazim and yazim[s] <= yazim.get("_all", 0)}
            out.append({"slug": p.name, "baslik": kk._slug_baslik(p)[1] or p.name,
                        "eser": len(aranan), "hazirlanan": len(cevrilen) - len(aranan)})
        return sorted(out, key=lambda x: x["baslik"].lower())
    except Exception:
        return []


# --------------------------------------------------------------------------- #
# Kaynak Toplama API yardımcıları (S-4 / D31): /api/kaynak_toplama
# --------------------------------------------------------------------------- #
KAYNAK_TOPLAMA_GOSTERILEN = 50      # ara/topla özetinde panele dönen en çok kayıt


def _kaynak_toplama_ozet(sonuc, n: int = KAYNAK_TOPLAMA_GOSTERILEN):
    """kaynak_toplama.akis sonucunu panel JSON'una uygun özete çevirir (Kayit nesneleri → to_dict)."""
    if not isinstance(sonuc, dict):
        return None
    ham_kayitlar = list(sonuc.get("kayitlar") or [])
    kayitlar = []
    for k in ham_kayitlar[:max(0, int(n))]:
        try:
            kayitlar.append(k.to_dict() if hasattr(k, "to_dict") else dict(k))
        except Exception:
            continue
    out = {}
    for alan in ("tamam", "job_id", "is_dir", "sorgu", "sayaclar", "ciktilar", "uyarilar", "kaynaklar",
                 "indirme_sonuclari", "durum", "ham_kayit", "tekil_kayit", "zenginlestirilen", "sure_ms"):
        if alan in sonuc:
            out[alan] = sonuc[alan]
    if isinstance(out.get("kaynaklar"), list):
        ozet_k = []
        for r in out["kaynaklar"]:
            if not isinstance(r, dict):
                continue
            if "kayitlar" in r:      # ara() ham kaynak sonucu: Kayit nesneleri panele gitmez
                ozet_k.append({**{a: r.get(a) for a in ("anahtar", "ad", "tamam", "toplam", "hata", "ipucu",
                                                         "sure_ms", "kota") if a in r},
                               "kayit_sayisi": len(r.get("kayitlar") or [])})
            else:
                ozet_k.append(r)
        out["kaynaklar"] = ozet_k
    out["kayit_sayisi"] = len(ham_kayitlar)
    out["gosterilen"] = len(kayitlar)
    out["kayitlar"] = kayitlar
    out["ok"] = True
    return out


def _kaynak_toplama_sayaclar(ozet: dict) -> dict:
    kaynaklar = ozet.get("kaynaklar") or []
    return {"ham": ozet.get("ham_kayit"), "tekil": ozet.get("tekil_kayit"),
            "zenginlestirilen": ozet.get("zenginlestirilen"), "kayit": ozet.get("kayit_sayisi"),
            "kaynak_sayisi": len(kaynaklar),
            "basarili_kaynak": sum(1 for r in kaynaklar if isinstance(r, dict) and r.get("tamam")),
            "sure_ms": ozet.get("sure_ms")}


def _kaynak_toplama_isler(kaynak_dir) -> list:
    """kaynak_dir/isler altındaki iş klasörleri, en yeni önce: [(mtime, Path)]."""
    kok = Path(kaynak_dir) / "isler"
    out = []
    try:
        if not kok.is_dir():
            return []
        for d in kok.iterdir():
            if not d.is_dir():
                continue
            try:
                zaman = max([p.stat().st_mtime for p in (d / "is.json", d / "durum.json") if p.is_file()]
                            or [d.stat().st_mtime])
            except OSError:
                continue
            out.append((zaman, d))
    except OSError:
        return []
    out.sort(key=lambda x: x[0], reverse=True)
    return out


def _kaynak_toplama_is_ozeti(klasor: Path) -> dict | None:
    """Bir iş klasörünün özeti: is.json (yoksa durum.json); yoksa None."""
    for ad in ("is.json", "durum.json"):
        p = Path(klasor) / ad
        if p.is_file():
            d = _json(p, None)
            if isinstance(d, dict):
                d = dict(d)
                d["dosya"] = ad
                d.setdefault("job_id", Path(klasor).name)
                return d
    return None


def _kaynak_toplama_is_listesi(kaynak_dir, n: int = 20) -> list:
    """Son işlerin kısa listesi (panel 'Kaynak Toplama' sekmesi için)."""
    out = []
    for _zaman, d in _kaynak_toplama_isler(kaynak_dir)[:max(0, int(n))]:
        ozet = _kaynak_toplama_is_ozeti(d)
        if not ozet:
            continue
        prm = ozet.get("parametreler") if isinstance(ozet.get("parametreler"), dict) else {}
        out.append({"job_id": ozet.get("job_id") or d.name,
                    "sorgu": ozet.get("sorgu") or prm.get("sorgu") or "",
                    "durum": ozet.get("durum"),
                    "olusturuldu": ozet.get("olusturuldu") or ozet.get("tarih"),
                    "guncellendi": ozet.get("guncellendi"), "kaynak": ozet.get("dosya")})
    return out


def _kaynak_toplama_int(veri: dict, ad: str, varsayilan=None, alt=None, ust=None):
    v = veri.get(ad)
    if v is None or (isinstance(v, str) and not v.strip()):
        return varsayilan
    if isinstance(v, bool):
        raise ValueError(f"{ad} sayı olmalı")
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise ValueError(f"{ad} sayı olmalı")
    if alt is not None and n < alt:
        raise ValueError(f"{ad} en az {alt} olmalı")
    if ust is not None and n > ust:
        n = ust
    return n


def _kaynak_toplama_bool(v, varsayilan: bool = False) -> bool:
    if v is None or v == "":
        return varsayilan
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    return str(v).strip().lower() in ("1", "true", "evet", "yes", "on", "acik", "açık")


def _kaynak_toplama_parametreleri(veri: dict) -> dict:
    """POST /api/kaynak_toplama gövdesi → akis.ara/topla parametreleri (doğrulanmış)."""
    sorgu = veri.get("sorgu")
    if not isinstance(sorgu, str) or not sorgu.strip():
        raise ValueError("sorgu alanı gerekli")
    kaynaklar = veri.get("kaynaklar")
    if kaynaklar is not None:
        if isinstance(kaynaklar, str):
            kaynaklar = [x.strip() for x in kaynaklar.split(",") if x.strip()] or None
        elif isinstance(kaynaklar, list):
            kaynaklar = [str(x).strip() for x in kaynaklar if isinstance(x, (str, int, float))
                         and str(x).strip()] or None
        else:
            raise ValueError("kaynaklar liste ya da null olmalı")
    turler = veri.get("turler")
    if isinstance(turler, str):
        turler = [x.strip() for x in turler.split(",") if x.strip()] or None
    elif isinstance(turler, list):
        turler = [str(x).strip() for x in turler if str(x).strip()] or None
    else:
        turler = None
    dil = veri.get("dil")
    dil = str(dil).strip()[:12] if isinstance(dil, str) and dil.strip() else None
    eposta = veri.get("eposta")
    eposta = str(eposta).strip()[:200] if isinstance(eposta, str) and eposta.strip() else None
    yil_min = _kaynak_toplama_int(veri, "yil_min", None, 1000, 2999)
    yil_max = _kaynak_toplama_int(veri, "yil_max", None, 1000, 2999)
    if yil_min is not None and yil_max is not None and yil_min > yil_max:
        raise ValueError("yil_min, yil_max'tan büyük olamaz")
    return {"sorgu": sorgu.strip()[:500], "kaynaklar": kaynaklar,
            "limit": _kaynak_toplama_int(veri, "limit", 10, 1, 100),
            "yil_min": yil_min, "yil_max": yil_max, "dil": dil, "turler": turler,
            "oa_only": _kaynak_toplama_bool(veri.get("oa_only"), False),
            "min_atif": _kaynak_toplama_int(veri, "min_atif", None, 0, None),
            "eposta": eposta}


def durum_topla(space) -> dict:
    """Panelin tek JSON yanıtı: space + kuyruk + çıktılar + kaynaklar + korpuslar."""
    space = Path(space)
    return {
        "zaman": _simdi(),
        "panel": SURUM,
        "space": {"ad": space.name, "yol": str(space)},
        "kuyruk": _kuyruk(space),
        "ciktilar": _ciktilar(space),
        "kitaplik": _kitaplik(space),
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
            zip_y = kk.korpus_zip_yolu(petek)
            if yenile or not zip_y.is_file():
                with _KORPUS_KILIT:
                    if yenile or not zip_y.is_file():
                        # Henüz öğütülmemiş (inbox'ta bekleyen) açık eserler korpusa alınmaz; işlenmişlerle üretilir.
                        kk.korpus_uret(petek, kapsam="oto", sessiz=True, eksikleri_atla=True)
                zip_y = kk.korpus_zip_yolu(petek)
            if not zip_y.is_file():
                self._json_gonder(404, {"ok": False, "hata": "korpus zip üretilemedi"})
                return
            self._dosya_gonder(zip_y, zip_y.name)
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
                rapor = kk.korpus_uret(petek, kapsam="oto", sessiz=True, eksikleri_atla=True)
            ozet = {k: rapor.get(k) for k in ("slug", "baslik", "kapsam", "eser_sayisi", "zip_boyut_mb",
                                              "sure_sn", "counts", "uyarilar", "fts5")}
            ozet["zip"] = Path(rapor["zip"]).name
            self._json_gonder(200, {"ok": True, "korpus": ozet, "korpuslar": _korpuslar(self.server.space)})
        except Exception as e:
            self._json_gonder(500, {"ok": False, "hata": f"{type(e).__name__}: {e}"})

    def _json_govde(self, en_cok=65536):
        """application/json gövdesi (en çok `en_cok` bayt) → dict; hata yanıtı gönderildiyse None."""
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            self._json_gonder(415, {"ok": False, "hata": "Content-Type application/json olmalı"}, kapat=True)
            return
        try:
            uzunluk = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            uzunluk = 0
        if not 0 < uzunluk <= en_cok:
            self._json_gonder(400, {"ok": False, "hata": "geçersiz gövde boyutu"}, kapat=True)
            return
        try:
            veri = json.loads(self.rfile.read(uzunluk).decode("utf-8"))
        except ValueError:
            veri = None
        if not isinstance(veri, dict):
            self._json_gonder(400, {"ok": False, "hata": "geçersiz JSON gövdesi"})
            return None
        return veri

    def _toplama(self, yol: str) -> None:
        """POST /api/ayir {"soru"} — soruyu konulara ayırır; POST /api/toplama {"islem", ...} — Collecting komutu;
        POST /api/adimla {"metin"} — uzun/maddeli metni araştırma adımlarına böler (iş başlatmaz)."""
        import toplama as tp
        veri = self._json_govde(65536 if yol == "/api/ayir" else 16 * 1024 * 1024)
        if veri is None:
            return
        t = self.server.toplama
        try:
            if yol == "/api/ayir":
                self._json_gonder(200, {"ok": True, "ayrim": t.ayir(str(veri.get("soru") or ""))})
                return
            if yol == "/api/adimla":
                self._json_gonder(200, {"ok": True, "plan": t.adimla(veri.get("metin") if isinstance(veri.get("metin"), str) else "")})
                return
            islem, ek = veri.get("islem"), {}
            if islem == "baslat":
                anahtar_kelimeler = veri.get("anahtar_kelimeler")
                # S-8/D35 hedef petek: {"petek": "<slug>"} verilirse o korpusa eklenir (panel petek_listesi'nden);
                # yoksa eski davranış: hedef verilmezse araştırma kendi korpusunu açar.
                petek = veri.get("petek")
                if isinstance(petek, str) and petek.strip():
                    petek = petek.strip()
                    if petek not in {p["slug"] for p in petek_listesi(self.server.space)}:
                        raise tp.ToplamaHatasi("bilinmeyen petek")
                    hedef = petek
                else:
                    hedef = str(veri.get("hedef") or tp.YENI)
                ek = t.baslat(veri.get("konu"), veri.get("konular"), hedef=hedef,
                              anahtar_kelimeler=anahtar_kelimeler if isinstance(anahtar_kelimeler, list) else None)
            elif islem == "indir":
                idler = veri.get("idler")
                t.indir([str(i) for i in idler] if isinstance(idler, list) else idler if idler == "tumu" else [])
            elif islem == "al":
                t.al(str(veri.get("id")))
            elif islem == "durdur":
                t.durdur()
            elif islem == "kapat":
                t.kapat()
            elif islem == "toplu_baslat":
                ek = t.toplu_baslat(veri.get("baslik"), veri.get("adimlar"), veri.get("baglam"),
                                    hedef=str(veri.get("hedef") or tp.YENI))
            elif islem == "toplu_devam":
                t.toplu_devam()
            elif islem == "toplu_cikar":
                t.toplu_cikar(str(veri.get("id")))
            elif islem == "cikar":
                t.siradan_cikar(str(veri.get("id")))
            else:
                raise tp.ToplamaHatasi("bilinmeyen işlem")
            self._json_gonder(200, {"ok": True, **ek, "toplama": t.durum()})
        except tp.ToplamaHatasi as e:
            self._json_gonder(409, {"ok": False, "hata": str(e)})
        except OSError as e:
            self._json_gonder(500, {"ok": False, "hata": f"{type(e).__name__}: {e}"})

    def _toplama_oku(self, u) -> None:
        """GET /api/toplama/eserler | /terimler (süzgeç: durum, adim, ara, terim, sayfa) · /api/toplama/liste.csv"""
        import toplama as tp
        t, qs = self.server.toplama, parse_qs(u.query)
        al = lambda ad: (qs.get(ad) or [""])[0].strip()
        sayi = lambda ad: int(al(ad)) if al(ad).isdigit() and len(al(ad)) < 10 else 0
        try:
            if u.path.endswith("/liste.csv"):
                self._gonder(200, t.toplu_csv(), "text/csv; charset=utf-8")
            elif u.path.endswith("/terimler"):
                self._json_gonder(200, {"ok": True, **t.toplu_terimler(adim=al("adim"), ara=al("ara"), sayfa=sayi("sayfa") or 1)})
            else:
                self._json_gonder(200, {"ok": True, **t.toplu_eserler(durum=al("durum"), adim=al("adim"), ara=al("ara"),
                                                                      terim=sayi("terim"), sayfa=sayi("sayfa") or 1)})
        except tp.ToplamaHatasi as e:
            self._json_gonder(404, {"ok": False, "hata": str(e)})

    def _petek(self) -> None:
        """POST /api/petek {"slug"} — Kitaplık'ta açık rafı (ve yüklemelerin gideceği korpusu) değiştirir."""
        veri = self._json_govde()
        if veri is None:
            return
        try:
            self.server.petek_sec(str(veri.get("slug") or ""))
            self._json_gonder(200, {"ok": True, "petek": self.server.space.name})
        except KeyError:
            self._json_gonder(404, {"ok": False, "hata": "korpus bulunamadı"})

    def _sor(self) -> None:
        """POST /api/sor {"soru": "..."} — cevap servisine sorar (ilk soruda modeller yüklenir)."""
        import cevap_servisi as cs
        veri = self._json_govde()
        if veri is None:
            return
        try:
            soru = veri.get("soru")
            if not isinstance(soru, str):
                raise ValueError("soru alanı gerekli")
            servis = self.server.soru_servisi(soru)
            sonuc = servis.sor(soru)
            petek, l = servis.space, petek_listesi(servis.space)
            # kaynak adları cevabın korpusundan gelir (Kitaplık'ta başka raf açık olabilir)
            slugler = {re.sub(r"( s\.\d+-\d+)?( \(rr=[\d.]+\))?$", "", str(x)) for x in (sonuc.get("sources") or [])}
            eserler = {e["slug"]: {"baslik": e["baslik"], "yazar": e["yazar"]}
                       for e in _kitaplik(petek)["eserler"] if e["slug"] in slugler}
            self._json_gonder(200, {"ok": True, "sonuc": sonuc, "petek": petek.name, "eserler": eserler,
                                    "korpus": next((p["baslik"] for p in l if p["slug"] == petek.name), petek.name)})
        except cs.ServisMesgul as e:
            self._json_gonder(409, {"ok": False, "hata": str(e)})
        except cs.ServisHatasi as e:
            self._json_gonder(503, {"ok": False, "hata": str(e)})
        except ValueError as e:
            self._json_gonder(400, {"ok": False, "hata": str(e)})

    # ---- Kaynak Toplama (S-4 / D31): GET ?islem=kaynaklar|durum, POST {islem:"ara"|"topla", ...}
    def _kaynak_toplama_get(self, u) -> None:
        qs = parse_qs(u.query)
        islem = (qs.get("islem") or [""])[0].strip().lower()
        if islem == "kaynaklar":
            try:
                import kaynak_toplama.akis as akis
                bilgi = akis.kaynaklar_bilgisi()
            except Exception as e:
                self._json_gonder(500, {"ok": False, "hata": f"{type(e).__name__}: {e}"})
                return
            bilgi = bilgi if isinstance(bilgi, dict) else {}
            cevap = {"ok": True, "islem": "kaynaklar", "zaman": _simdi(),
                     "sayi": len(bilgi.get("kaynaklar") or [])}
            cevap.update(bilgi)
            self._json_gonder(200, cevap)
            return
        if islem == "durum":
            self._kaynak_toplama_durum_gonder()
            return
        self._json_gonder(400, {"ok": False, "hata": "bilinmeyen işlem (kaynaklar|durum)"})

    def _kaynak_toplama_durum_gonder(self) -> None:
        """Son iş özeti: bellek (arka plan 'topla' sonucu) + kaynak_dir/isler'deki en yeni iş dosyası."""
        durum = getattr(self.server, "kaynak_toplama_durumu", None) or {}
        cevap = {"ok": True, "islem": "durum", "zaman": _simdi(),
                 "calisiyor": bool(durum.get("calisiyor")), "sorgu": durum.get("sorgu"),
                 "job_id": durum.get("job_id"), "baslangic": durum.get("baslangic"),
                 "bitti": durum.get("bitti"), "sonuc": durum.get("sonuc"), "hata": durum.get("hata"),
                 "is": None, "isler": []}
        try:
            import kaynak_toplama.akis as akis
            kaynak_dir = Path(akis.ayarlari_yukle().kaynak_dir)
            cevap["kaynak_dir"] = str(kaynak_dir)
            isler = _kaynak_toplama_isler(kaynak_dir)
            if isler:
                cevap["is"] = _kaynak_toplama_is_ozeti(isler[0][1])
            cevap["isler"] = _kaynak_toplama_is_listesi(kaynak_dir)
        except Exception as e:      # disk okunamasa da bellek durumu döner
            cevap["disk_hata"] = f"{type(e).__name__}: {e}"
        self._json_gonder(200, cevap)

    def _kaynak_toplama_post(self) -> None:
        veri = self._json_govde()
        if veri is None:
            return
        islem = str(veri.get("islem") or "").strip().lower()
        if islem not in ("ara", "topla", "toplu"):
            self._json_gonder(400, {"ok": False, "hata": "bilinmeyen işlem (ara|topla|toplu)"})
            return
        if islem == "toplu":
            self._kaynak_toplama_toplu(veri)
            return
        try:
            import kaynak_toplama.akis as akis
        except Exception as e:
            self._json_gonder(500, {"ok": False, "hata": f"kaynak_toplama yok: {type(e).__name__}: {e}"})
            return
        try:
            prm = _kaynak_toplama_parametreleri(veri)
        except ValueError as e:
            self._json_gonder(400, {"ok": False, "hata": str(e)})
            return
        sorgu = prm.pop("sorgu")
        if islem == "ara":
            try:
                r = akis.ara(sorgu, **prm)      # senkron; dosya yazmaz
            except ValueError as e:             # ör. bilinmeyen kaynak adı
                self._json_gonder(400, {"ok": False, "hata": str(e)})
                return
            except Exception as e:
                self._json_gonder(500, {"ok": False, "hata": f"{type(e).__name__}: {e}"})
                return
            ozet = _kaynak_toplama_ozet(r) or {"ok": True, "kayitlar": [], "kayit_sayisi": 0}
            if "sayaclar" not in ozet:
                ozet["sayaclar"] = _kaynak_toplama_sayaclar(ozet)
            ozet["islem"] = "ara"
            self._json_gonder(200, ozet)
            return
        # topla: arka plan (daemon) iş parçacığı; hemen "başladı" döner, sonuç durum ucundaki `sonuc`ta
        indir = _kaynak_toplama_bool(veri.get("indir"), False)
        try:
            indirme_limiti = _kaynak_toplama_int(veri, "indirme_limiti", 10, 0, 1000)
        except ValueError as e:
            self._json_gonder(400, {"ok": False, "hata": str(e)})
            return
        petek = veri.get("petek")
        petek = str(petek).strip()[:80] if isinstance(petek, str) and petek.strip() else None
        kisisel_dahil = _kaynak_toplama_bool(veri.get("kisisel_dahil"), True)
        durum = getattr(self.server, "kaynak_toplama_durumu", None)
        kilit = getattr(self.server, "kaynak_toplama_kilidi", None)
        if durum is None or kilit is None:
            self._json_gonder(500, {"ok": False, "hata": "kaynak toplama durumu hazır değil"})
            return
        with kilit:
            if durum.get("calisiyor"):
                self._json_gonder(409, {"ok": False, "hata": "kaynak toplama işi sürüyor",
                                        "job_id": durum.get("job_id")})
                return
            durum.update({"calisiyor": True, "baslangic": _simdi(), "bitti": None, "sonuc": None,
                          "hata": None, "job_id": None, "sorgu": sorgu})

        def _kos():
            try:
                # cikti verilmez: akis.topla iş klasörünü kaynak_dir/isler altında açar
                r = akis.topla(sorgu, indir=indir, indirme_limiti=indirme_limiti, petek=petek,
                               kisisel_dahil=kisisel_dahil, **prm)
                ozet = _kaynak_toplama_ozet(r) or {"ok": True}
                with kilit:
                    durum.update({"calisiyor": False, "bitti": _simdi(), "sonuc": ozet, "hata": None,
                                  "job_id": ozet.get("job_id"), "is_dir": ozet.get("is_dir")})
            except Exception as e:
                with kilit:
                    durum.update({"calisiyor": False, "bitti": _simdi(), "sonuc": None,
                                  "hata": f"{type(e).__name__}: {e}"})

        try:
            th = threading.Thread(target=_kos, daemon=True, name="kovan-kaynak-toplama")
            self.server.kaynak_toplama_thread = th
            th.start()
        except Exception as e:
            with kilit:
                durum.update({"calisiyor": False, "bitti": _simdi(),
                              "hata": f"{type(e).__name__}: {e}"})
            self._json_gonder(500, {"ok": False, "hata": f"iş parçacığı başlatılamadı: {e}"})
            return
        self._json_gonder(200, {"ok": True, "tamam": True, "basladi": True, "islem": "topla",
                                "sorgu": sorgu, "indir": indir})

    def _kaynak_toplama_toplu(self, veri: dict) -> None:
        """POST /api/kaynak_toplama {"islem":"toplu","tur":...,"icerik":...} → A1'in toplu.py'si (dinamik import).

        Modül yoksa 501 döner (panel çalışmaya devam eder); toplu_isle senkron çalışır, iş klasörünü
        kaynak_dir/isler altında açar.
        """
        try:
            from kaynak_toplama import toplu as toplu_mod
            toplu_isle = getattr(toplu_mod, "toplu_isle", None)
        except Exception:
            toplu_isle = None
        if not callable(toplu_isle):
            self._json_gonder(501, {"ok": False, "hata": "toplu ithalat modülü yok (kaynak_toplama.toplu)"})
            return
        icerik = veri.get("icerik")
        if not isinstance(icerik, str) or not icerik.strip():
            self._json_gonder(400, {"ok": False, "hata": "icerik alanı gerekli"})
            return
        if len(icerik) > 60000:          # gövde sınırı 64 KB; başlık/JSON payı düşülür
            self._json_gonder(400, {"ok": False, "hata": "icerik çok büyük (en çok 60000 karakter)"})
            return
        tur = veri.get("tur")
        tur = str(tur).strip().lower()[:20] if isinstance(tur, str) and tur.strip() else None
        indir = _kaynak_toplama_bool(veri.get("indir"), False)
        petek = veri.get("petek")
        petek = str(petek).strip()[:80] if isinstance(petek, str) and petek.strip() else None
        try:
            r = toplu_isle(icerik, tur=tur, indir=indir, petek=petek)
        except ValueError as e:
            self._json_gonder(400, {"ok": False, "hata": str(e)})
            return
        except Exception as e:
            self._json_gonder(500, {"ok": False, "hata": f"{type(e).__name__}: {e}"})
            return
        ozet = _kaynak_toplama_ozet(r) or {"ok": True}
        ozet["islem"] = "toplu"
        self._json_gonder(200, ozet)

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
        if u.path == "/api/petekler":
            if not self._anahtar_denetimi():
                return
            self._json_gonder(200, {"ok": True, "petek": self.server.space.name,
                                    "petekler": petek_listesi(self.server.space)})
            return
        if u.path == "/api/kaynak_toplama":
            if self._anahtar_denetimi():
                self._kaynak_toplama_get(u)
            return
        if u.path in ("/api/toplama/eserler", "/api/toplama/terimler", "/api/toplama/liste.csv"):
            if self._anahtar_denetimi():
                self._toplama_oku(u)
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
                    d["petek"], d["petekler"] = self.server.space.name, petek_listesi(self.server.space)
                    d["servis"] = self.server.servis.durum()
                    d["toplama"] = self.server.toplama.durum()
                    otonom = getattr(self.server, "otonom", None)
                    d["otonom_isleyici"] = otonom.durum() if otonom is not None else None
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
        if u.path == "/api/petek":
            if self._anahtar_denetimi():
                self._petek()
            return
        if u.path in ("/api/ayir", "/api/adimla", "/api/toplama"):
            if self._anahtar_denetimi():
                self._toplama(u.path)
            return
        if u.path == "/api/kaynak_toplama":
            if self._anahtar_denetimi():
                self._kaynak_toplama_post()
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


def otonom_isle_acik(deger=None) -> bool:
    """Sunucu düzeyindeki otonom işleyici (inbox → grind → pack → korpus) açık mı?

    Parametre > KOVAN_PANEL_OTONOM env. Varsayılan AÇIK; 0/false/off (hayir/hayır/kapali/kapalı/no)
    ile kapatılır.
    """
    if deger is not None:
        return bool(deger)
    ham = os.environ.get(OTONOM_ENV, "").strip().lower()
    return ham not in ("0", "false", "off", "hayir", "hayır", "kapali", "kapalı", "no")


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


OTONOM_POLL = 5.0   # otonom işleyicinin boşta bekleme aralığı (sn)


class PanelSunucu(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, adres, handler, space, anahtar=None, max_boyut=None, izinli_hostlar=None,
                 sifre_gerekli=None, otomatik_isle=None):
        self.space = Path(space)
        self.anahtar = str(anahtar) if anahtar else anahtar_uret()
        self.max_boyut = int(max_boyut) if max_boyut is not None else max_boyut_env()
        self.izinli_hostlar = (set(x.lower() for x in izinli_hostlar) if izinli_hostlar is not None
                               else izinli_hostlar_coz(adres[0]))
        self.sifre_gerekli = sifre_denetimi_acik(sifre_gerekli)  # varsayılan: KAPALI (araç modu)
        self.otomatik_isle = otonom_isle_acik(otomatik_isle)   # varsayılan: AÇIK (KOVAN_PANEL_OTONOM=0 kapatır)
        import cevap_servisi
        self.servis = cevap_servisi.CevapServisi(self.space)  # ilk soruya kadar süreç açmaz
        import toplama
        # toplama'nın kendi otomatik hattı KAPALI kalır (varsayılan): otonom işlemeyi sunucu düzeyindeki
        # OtonomIsleyici yürütür; iki hat çakışmasın.
        # Araştırma kaydı açılış korpusunda durur (seçim değişse de sürer); eserler işin kendi korpusuna gider.
        self.toplama = toplama.Toplama(self.space, petek_acildi=self._otonom_ekle)
        self.otonomlar = {}                    # korpus klasör adı → OtonomIsleyici
        self.otonom_hata = None
        # Kaynak Toplama API'si (S-4): arka plan "topla" işinin bellekteki durumu (durum ucu okur)
        self.kaynak_toplama_kilidi = threading.Lock()
        self.kaynak_toplama_durumu = {"calisiyor": False, "baslangic": None, "bitti": None, "job_id": None,
                                      "sorgu": None, "sonuc": None, "hata": None}
        self.kaynak_toplama_thread = None
        self._petek_kilidi = threading.Lock()
        self._otonom_sirasi = threading.Lock()  # iki korpus aynı anda işlenip ekran kartını paylaşmasın
        super().__init__(adres, handler)
        if self.otomatik_isle:
            self._otonom_ekle(self.space)
            for p in petek_listesi(self.space):
                self._otonom_ekle(self.space.parent / p["slug"])

    def _otonom_ekle(self, space):
        """Korpusun işleyicisini başlatır (varsa dokunmaz); kurulamazsa panel yine açık kalır."""
        space = Path(space)
        if not self.otomatik_isle or space.name in self.otonomlar:
            return
        try:
            import otonom_isleyici
            o = otonom_isleyici.OtonomIsleyici(space, poll=OTONOM_POLL, sira=self._otonom_sirasi)
            o.basla()
            self.otonomlar[space.name] = o
        except Exception as e:
            self.otonom_hata = f"{type(e).__name__}: {e}"

    @property
    def otonom(self):
        """Gösterilecek işleyici: o an çalışan, yoksa seçili korpusunki."""
        for o in list(self.otonomlar.values()):
            if (getattr(o, "v", None) or {}).get("aktif"):
                return o
        return self.otonomlar.get(self.space.name)

    def petek_sec(self, slug: str) -> None:
        """Kitaplık'ta açık rafı değiştirir (soru korpusunu etkilemez). Bulunamazsa KeyError."""
        with self._petek_kilidi:
            if slug not in {p["slug"] for p in petek_listesi(self.space)}:
                raise KeyError(slug)
            self.space = self.space.parent / slug

    def _korpus_llm(self, istem):
        from kovan_llm import KovanLLM
        r = KovanLLM(poll_timeout=25).ask(istem) or {}
        return "" if r.get("error") else r.get("text")

    def soru_servisi(self, soru: str):
        """Sorunun korpusunu bulur ve o korpusun cevap servisini döndürür (korpus değişirse modeller yeniden açılır)."""
        import cevap_servisi
        import korpus_bul
        if not soru.strip() or len(soru) > cevap_servisi.SORU_MAX_KAR or self.servis.durum().get("durum") in ("mesgul", "yukleniyor"):
            return self.servis                      # hatayı ya da "meşgul" yanıtını servis verir
        slug = korpus_bul.bul(soru, petek_listesi(self.servis.space), self.servis.space.parent,
                              simdiki=self.servis.space.name, sor=self._korpus_llm)
        with self._petek_kilidi:
            if slug and slug != self.servis.space.name:
                if not self.servis.kapat():
                    raise cevap_servisi.ServisMesgul("başka bir soru cevaplanıyor")
                self.servis = cevap_servisi.CevapServisi(self.servis.space.parent / slug)
            return self.servis

    def server_close(self):
        if not getattr(self, "_otonom_durdu", False):
            self._otonom_durdu = True
            for o in list(getattr(self, "otonomlar", {}).values()):
                try:
                    o.durdur()
                except Exception:
                    pass
        super().server_close()


def sunucu_kur(space, host: str = "127.0.0.1", port: int = 8090, anahtar=None,
               max_boyut=None, izinli_hostlar=None, sifre_gerekli=None,
               otomatik_isle=None) -> PanelSunucu:
    """Panel sunucusu kurar. anahtar boşsa KOVAN_PANEL_ANAHTAR ya da rastgele üretilir;
    max_boyut bayt (boşsa KOVAN_PANEL_MAX_BOYUT_MB / 200 MB); izinli_hostlar ek adlar;
    sifre_gerekli: None → KOVAN_PANEL_SIFRE / SIFRE_DENETIMI_ACIK (varsayılan KAPALI — araç modu);
    otomatik_isle: None → KOVAN_PANEL_OTONOM (varsayılan AÇIK; 0/false/off kapatır)."""
    if anahtar is None:
        anahtar = os.environ.get(ANAHTAR_ENV, "").strip() or None
    izinli = izinli_hostlar_coz(host, izinli_hostlar)
    return PanelSunucu((host, int(port)), PanelHandler, space, anahtar=anahtar,
                       max_boyut=max_boyut, izinli_hostlar=izinli, sifre_gerekli=sifre_gerekli,
                       otomatik_isle=otomatik_isle)


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="UZAY — hafif yerel arayüz (kuyruk + çıktılar + kaynaklar)")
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
    print(f"UZAY: http://{args.host}:{args.port}/  ·  space: {space}", flush=True)
    if srv.sifre_gerekli:
        print(f"Oturum anahtarı: {srv.anahtar}  (HTML sayfasına gömülü; API istekleri {ANAHTAR_BASLIK} "
              f"başlığı ya da ?anahtar= ister)", flush=True)
    else:
        print("Şifre denetimi: KAPALI (araç modu — API anahtarsız). Açmak için: KOVAN_PANEL_SIFRE=1 "
              "ya da kovan_panel.py içinde SIFRE_DENETIMI_ACIK = True", flush=True)
    print(f"Otonom işleyici (inbox → grind → pack → korpus): {'AÇIK' if srv.otonom is not None else 'KAPALI'}"
          f" ({OTONOM_ENV}=0 kapatır)", flush=True)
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
        if srv.toplama.kendisi_devam():
            print("Yarıda kalan toplu araştırma sürüyor", flush=True)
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
<title>UZAY</title>
<style>
  :root{color-scheme:light;--zemin:#f4f5f8;--kart:#fff;--yazi:#1b2230;--soluk:#5b6677;--cizgi:#e2e6ec;--gri:#e6e9ef;
    --bal:#f7b521;--bal-acik:#fff2cf;--bal-koyu:#7d5200;--yesil:#1c7f53;--yesil-acik:#dff3e9;--kirmizi:#b93232;--kirmizi-acik:#fbe5e5;}
  *{box-sizing:border-box}
  [hidden]{display:none!important}
  html{overflow-y:scroll}
  body{margin:0;background:var(--zemin);color:var(--yazi);font:15px/1.5 "Segoe UI Variable Text","Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif}
  h1,h2,p,ol,ul{margin:0}
  h1{font:650 30px/1.2 "Segoe UI Variable Display","Segoe UI",system-ui,sans-serif;letter-spacing:-.02em}
  h2{font-size:16px;font-weight:650}
  svg.i{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round;flex:none}
  .soluk{color:var(--soluk)} .kucuk{font-size:13px}
  a:focus-visible,button:focus-visible,summary:focus-visible,input:focus-visible,textarea:focus-visible{outline:2px solid var(--yazi);outline-offset:2px}
  button{font:inherit;font-weight:600;color:var(--yazi);display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:40px;padding:0 15px;border:1px solid var(--cizgi);border-radius:10px;background:#fff;cursor:pointer}
  button:hover{background:#f4f5f8} button:disabled{opacity:.55;cursor:default}
  button.ana{background:var(--bal);border-color:var(--bal)} button.ana:hover{background:#eaa50d}
  button.ikon{width:40px;padding:0}

  /* Üst menü: işin akış sırası */
  .ust{background:#fff;border-bottom:1px solid var(--cizgi)}
  .ust-ic{max-width:1160px;margin:0 auto;padding:12px 20px;display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:16px}
  .marka{display:flex;align-items:center;gap:10px;min-width:0}
  .tp-bas select,.ay-hedef select{font:inherit;font-size:14px;color:var(--yazi);background:#fff;border:1px solid var(--cizgi);border-radius:10px;padding:8px 10px;cursor:pointer}
  .raflar{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:20px} .raflar button{display:grid;justify-items:start;gap:0;text-align:left;padding:10px 16px;min-height:0;max-width:300px;border-radius:14px}
  .raflar button b{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap} .raflar button[aria-pressed="true"]{border-color:var(--bal);background:var(--bal-acik)}
  .ay-hedef{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:8px} .ay-hedef select,.ay-hedef input{width:100%;min-width:0} .ay-hedef input[hidden]{display:none}
  .marka b{font:700 22px/1 "Segoe UI Variable Display","Segoe UI",sans-serif;letter-spacing:.04em}
  .hex{display:grid;place-items:center;width:38px;height:44px;clip-path:polygon(50% 0,100% 25%,100% 75%,50% 100%,0 75%,0 25%);background:var(--gri);color:var(--soluk);flex:none}
  .akis{display:flex}
  .ist{position:relative;width:118px;display:flex;flex-direction:column;align-items:center;text-decoration:none;color:var(--soluk);border-radius:10px}
  .akis .ist+.ist::before{content:"";position:absolute;top:21px;right:calc(50% + 27px);width:64px;height:2px;background:var(--gri)}
  .ist b{font-size:14px;font-weight:600;margin-top:5px;line-height:1.25}
  .ist small{font-size:12px;line-height:1.3;min-height:16px}
  .ist:hover .hex{background:#d8dde6} .ist:hover b{color:var(--yazi)}
  .ist[aria-current] .hex{background:var(--bal);color:var(--yazi)} .ist[aria-current] b{color:var(--yazi)}
  .ist.sis{justify-self:end;width:84px}
  .sar{max-width:1160px;margin:0 auto;padding:32px 20px 56px}
  .baslik{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:20px}
  .kart{background:var(--kart);border:1px solid var(--cizgi);border-radius:16px;padding:20px}

  /* Sor */
  #s-sor{max-width:760px;margin:0 auto}
  #s-sor.bos-hal{padding-top:11vh}
  #s-sor.bos-hal h1{text-align:center;font-size:38px;margin-bottom:24px}
  #s-sor:not(.bos-hal){max-width:none} #s-sor:not(.bos-hal) h1{display:none}
  .sorkutu{display:flex;align-items:flex-end;gap:8px;background:#fff;border:1.5px solid #cfd5de;border-radius:18px;padding:8px 8px 8px 18px;max-width:760px;margin:0 auto}
  .sorkutu:focus-within{border-color:var(--yazi)}
  .sorkutu textarea{flex:1;min-width:0;border:0;outline:0;resize:none;font:inherit;font-size:17px;line-height:24px;padding:10px 0;max-height:180px;background:none;color:inherit}
  .sorkutu textarea::placeholder{color:#6b7585}
  .sorkutu button{width:44px;height:44px;padding:0;border-radius:12px}
  .hazirlik{display:flex;justify-content:center;align-items:center;gap:8px;margin-top:14px;color:var(--soluk);font-size:13.5px;min-height:22px}
  .nokta{width:9px;height:9px;border-radius:50%;background:#aab3c0;flex:none} .nokta.acik{background:var(--yesil)} .nokta.is{background:var(--bal)}
  .cevap-duzen{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:20px;margin-top:26px;align-items:start}
  .cevap{padding:28px 32px;font-size:16px;line-height:1.65;overflow-wrap:anywhere}
  .cevap .soru{font:650 22px/1.3 "Segoe UI Variable Display","Segoe UI",sans-serif;margin-bottom:16px}
  .cevap h3{font-size:17px;margin:22px 0 6px;line-height:1.35} .cevap p{margin:0 0 12px} .cevap ul,.cevap ol{margin:0 0 12px;padding-left:22px} .cevap li{margin-bottom:6px}
  .cevap .denk{overflow:auto hidden;padding:4px 0;margin:10px 0;font-size:1.1em} .cevap code{font-family:Consolas,monospace;font-size:.92em;background:var(--zemin);padding:1px 5px;border-radius:5px}
  .cevap table{border-collapse:collapse;font-size:14px;margin-bottom:12px;display:block;overflow-x:auto} .cevap td,.cevap th{border:1px solid var(--cizgi);padding:6px 10px;text-align:left}
  .atif{min-height:0;display:inline-block;padding:0 6px;margin:0 1px;border:0;border-radius:6px;font-size:12px;line-height:19px;font-weight:700;background:var(--bal-acik);color:var(--bal-koyu);vertical-align:1px}
  .atif:hover{background:var(--bal)} .atif.kart-atif{background:var(--gri);color:var(--soluk);cursor:help}
  .kaynaklar{display:grid;gap:10px;position:sticky;top:16px}
  .kaynak{display:grid;grid-template-columns:auto 1fr;gap:12px;background:#fff;border:1px solid var(--cizgi);border-radius:14px;padding:12px 14px}
  .kaynak .hex{width:30px;height:35px;font-size:12px;font-weight:700;background:var(--bal-acik);color:var(--bal-koyu)}
  .kaynak.vurgu{border-color:var(--bal);background:#fffaf0} .kaynak.vurgu .hex{background:var(--bal)}
  .kaynak b{display:block;font-size:14px;line-height:1.35;overflow-wrap:anywhere} .kaynak span{font-size:13px}
  .uyari{display:flex;gap:10px;align-items:flex-start;background:var(--bal-acik);color:#5c3d00;border-radius:12px;padding:10px 14px;margin-bottom:16px;font-size:14px}
  .uyari.hata{background:var(--kirmizi-acik);color:#8a2020}
  .ariyor .nokta{animation:nabiz 1s infinite alternate} @keyframes nabiz{to{opacity:.25}}

  .ayrim{max-width:760px;margin:22px auto 0;display:grid;gap:14px}
  .ay-sat{display:grid;grid-template-columns:20px 145px minmax(0,1fr);gap:10px;align-items:start} .ay-sat>.i{margin-top:5px;color:var(--soluk)} .ay-sat>b{font-size:14px;line-height:30px}
  .ay-govde{min-width:0;display:grid;gap:8px}
  .cipler{display:flex;flex-wrap:wrap;gap:6px} .cip{font-size:14px;line-height:30px;padding:0 12px;border-radius:9px;background:var(--gri);color:#414b5b}
  .ay-cip{display:inline-flex;align-items:center;gap:2px;padding:0 3px 0 12px} .cip-sil{min-height:24px;width:24px;padding:0;border:0;border-radius:7px;background:none;color:var(--soluk);font-size:16px;line-height:1;font-weight:600} .cip-sil:hover{background:#d3d9e2;color:var(--yazi)}
  .konu-cip{display:inline-flex;align-items:stretch;border:1px solid var(--cizgi);border-radius:9px;background:#fff;overflow:hidden}
  .konu{min-height:30px;font-size:14px;line-height:1.3;padding:5px 12px 5px 9px;gap:6px;text-align:left;border-color:var(--cizgi);color:var(--soluk)} .konu .i{width:15px;height:15px;visibility:hidden}
  .konu[aria-pressed="true"]{background:var(--bal-acik);border-color:var(--bal);color:#5c3d00} .konu[aria-pressed="true"] .i{visibility:visible}
  .konu-cip[data-sec="1"]{border-color:var(--bal);background:var(--bal-acik)} .konu-cip .konu{border:0;border-radius:0} .konu-cip .konu:hover{background:rgba(92,61,0,.06)}
  .konu-cip .cip-sil{width:28px;min-height:30px;border-radius:0;border-left:1px solid var(--cizgi);font-size:15px} .konu-cip[data-sec="1"] .cip-sil{border-left-color:#efd18c} .konu-cip .cip-sil:hover{background:rgba(92,61,0,.1);color:var(--yazi)}
  .ay-ekle{display:flex;flex-wrap:wrap;gap:6px;align-items:center} .ay-ekle input{font:inherit;font-size:14px;height:32px;min-width:0;flex:1 1 120px;border:1px solid #cfd5de;border-radius:9px;padding:0 10px;background:#fff;color:var(--yazi)} .ay-ekle input:focus{border-color:var(--yazi)} .ay-ekle input:disabled{background:var(--zemin);opacity:.6} .ay-ekle button{min-height:32px;padding:0 13px;font-size:14px;border-radius:9px}
  .ay-alt{display:flex;align-items:center;justify-content:flex-end;gap:12px;flex-wrap:wrap} #aySayac{margin-right:auto}

  /* Kitaplık */
  .iki{display:grid;grid-template-columns:300px minmax(0,1fr);gap:20px;align-items:start}
  .drop{display:grid;justify-items:center;gap:8px;text-align:center;border:2px dashed #c4ccd8;border-radius:16px;padding:26px 14px;background:#fff;cursor:pointer}
  .drop .hex{width:52px;height:60px;background:var(--bal-acik);color:var(--bal-koyu)} .drop .hex svg{width:26px;height:26px}
  .drop:hover,.drop.uzerinde{border-color:var(--bal);background:#fffaf0} .drop.uzerinde .hex{background:var(--bal)}
  .uclu{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:8px} .uclu button{padding:0 6px;font-size:14px}
  .metinkutu{margin-top:8px;display:grid;gap:8px} .metinkutu textarea{font:inherit;width:100%;border:1px solid #cfd5de;border-radius:10px;padding:10px;resize:vertical}
  .kuyruk{margin-top:20px} .kuyruk .bas{display:flex;align-items:center;gap:12px} .kuyruk .hex.tamam{background:var(--yesil-acik);color:var(--yesil)} .kuyruk .hex.is{background:var(--bal)}
  .ufak-liste{font-size:13px;margin-top:10px;display:grid;gap:5px;max-height:190px;overflow:auto;overflow-wrap:anywhere} .ufak-liste:empty{display:none}
  .ky-asamalar{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}.ky-asama{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:600;padding:4px 9px;border-radius:999px;background:var(--gri);color:var(--soluk);border:1px solid transparent}.ky-asama.ok{background:var(--yesil-acik);color:var(--yesil)}.ky-asama.simdi{background:var(--bal-acik);color:var(--bal-koyu);border-color:var(--bal)}.ky-asama.hata{background:var(--kirmizi-acik);color:var(--kirmizi)}.ky-asama .n{font-variant-numeric:tabular-nums;opacity:.7}
  .ky-ilerleme{margin-top:10px}.ky-bar{height:8px;border-radius:999px;background:var(--gri);overflow:hidden}.ky-bar span{display:block;height:100%;width:0;background:var(--bal);border-radius:999px;transition:width .4s ease}.ky-ilerleme .kucuk{margin-top:5px}
  .ky-liste{margin-top:10px;display:grid;gap:4px;max-height:230px;overflow:auto;font-size:13px}.ky-liste:empty{display:none}.ky-sat{display:grid;grid-template-columns:18px 1fr auto;gap:8px;align-items:center;padding:3px 4px;border-radius:6px}.ky-sat .ad{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.ky-sat .dz{font-size:12px;color:var(--soluk);white-space:nowrap}.ky-sat.bitti .ik{color:var(--yesil)}.ky-sat.isleniyor .ik{color:var(--bal-koyu);display:inline-block;animation:ky-don 1.1s linear infinite}.ky-sat.isleniyor{background:var(--bal-acik)}.ky-sat.atlandi .ik{color:var(--kirmizi)}.ky-sat.sirada .ik{color:var(--soluk)}@keyframes ky-don{to{transform:rotate(360deg)}}
  .ok{color:var(--yesil)} .hata-yazi{color:var(--kirmizi);white-space:pre-wrap;overflow-wrap:anywhere}
  .sayilar{display:flex;flex-wrap:wrap;gap:8px 34px;margin-bottom:18px} .sayilar b{display:block;font:650 26px/1.15 "Segoe UI Variable Display","Segoe UI",sans-serif;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
  .aracubuk{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:6px}
  .ara{flex:1 1 200px;display:flex;align-items:center;gap:8px;border:1px solid #cfd5de;border-radius:10px;padding:0 12px;color:var(--soluk);background:#fff} .ara:focus-within{border-color:var(--yazi)}
  .ara input{flex:1;min-width:0;border:0;outline:0;font:inherit;height:38px;background:none;color:var(--yazi)}
  .secim{display:inline-flex;flex-wrap:wrap;background:var(--gri);border-radius:11px;padding:3px;gap:2px} .secim>*{min-height:34px;display:inline-flex;align-items:center;gap:6px;padding:0 13px;border:0;border-radius:8px;background:none;color:var(--soluk);font-size:14px;font-weight:600;text-decoration:none}
  .secim>:hover{background:none;color:var(--yazi)} .secim>[aria-current],.secim>[aria-pressed="true"]{background:#fff;color:var(--yazi)}
  .eser{display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:14px;align-items:center;padding:11px 2px;border-bottom:1px solid var(--cizgi)} .eser:last-child{border:0}
  .eser b{display:block;font-weight:600;line-height:1.35;overflow-wrap:anywhere} .eser span{font-size:13px} .eser .i{width:18px;height:18px;color:#8a94a3} .eser .i.acik{color:var(--yesil)}

  /* Paylaş */
  .paketler{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:20px}
  .paket{display:flex;flex-direction:column;gap:16px} .paket .bas{display:flex;gap:14px;align-items:center} .paket .hex{width:48px;height:55px;background:var(--bal-acik);color:var(--bal-koyu)} .paket .hex svg{width:24px;height:24px}
  .paket .sayilar{margin:0} .paket .sayilar b{font-size:21px} .paket .alt{display:flex;gap:8px;margin-top:auto} .paket .alt .ana{flex:1}
  .rozet{display:inline-flex;align-items:center;gap:6px;border-radius:99px;padding:3px 11px 3px 8px;font-size:13px;font-weight:600;background:var(--gri);color:#475163;white-space:nowrap} .rozet .i{width:15px;height:15px}
  .rozet.ok{background:var(--yesil-acik);color:#14603e} .rozet.is{background:var(--bal-acik);color:var(--bal-koyu)} .rozet.hata{background:var(--kirmizi-acik);color:#8a2020}

  /* Sistem */
  .olcerler{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:16px;margin-bottom:20px}
  .olcer .deger{font:650 28px/1.2 "Segoe UI Variable Display","Segoe UI",sans-serif;letter-spacing:-.02em;margin:4px 0 10px}
  .bar{height:8px;background:var(--gri);border-radius:9px;overflow:hidden;margin-bottom:8px} .bar i{display:block;height:100%;width:0;background:var(--yesil);border-radius:9px;transition:width .4s} .bar i.dolu{background:var(--kirmizi)}
  .modeller{display:flex;align-items:center;gap:12px;margin-bottom:20px} .modeller div{flex:1}
  details{border-top:1px solid var(--cizgi);padding:4px 0} details:first-of-type{border:0} summary{cursor:pointer;font-weight:600;padding:10px 0}
  .kaydir{overflow-x:auto} table.t{width:100%;border-collapse:collapse;font-size:13.5px} .t th{text-align:left;color:var(--soluk);font-weight:600;padding:6px 12px 6px 0;border-bottom:1px solid var(--cizgi)} .t td{padding:7px 12px 7px 0;border-bottom:1px solid var(--cizgi);vertical-align:top} .t tr:last-child td{border:0}

  /* Collecting */
  .yalin{border:0;background:none;color:var(--soluk);text-decoration:underline;min-height:28px;padding:0 6px;font-size:14px}
  .toplu{max-width:860px;margin:18px auto 0;text-align:left} .tp-bas{display:flex;gap:8px;flex-wrap:wrap} .tp-bas input{flex:1 1 260px;font-weight:600} .tp-bas select{flex:0 1 220px;min-width:0}
  .tp-bas input,.tp-ad,.tp-metin{font:inherit;border:1px solid var(--cizgi);border-radius:9px;padding:8px 12px;min-width:0;background:#fff;color:inherit}
  .tp-liste{list-style:none;padding:0;margin:14px 0} .tp-liste li{display:grid;grid-template-columns:34px minmax(0,1fr) auto;gap:4px 10px;align-items:center;padding:9px 0;border-top:1px solid var(--cizgi)}
  .tp-liste .hex{width:32px;height:36px;font-size:13px} .tp-liste .hex svg{width:16px;height:16px} .tp-ad{width:100%;border-color:transparent;padding:6px 8px;font-weight:600} .tp-ad:hover,.tp-ad:focus{border-color:var(--cizgi)}
  .tp-alt{grid-column:2/-1;padding-left:8px} .tp-alt .cip{font-size:13px;line-height:24px;padding:0 9px} .tp-metin{width:100%;margin-top:6px;font-size:14px;resize:vertical} .tp-alt summary{font-size:13px;color:var(--soluk);cursor:pointer}
  .tp-dugme{display:flex;gap:2px} .tp-liste .bitti .hex{background:var(--yesil-acik);color:var(--yesil)} .tp-liste .suruyor .hex{background:var(--bal);color:var(--yazi)} .tp-liste .hata .hex{background:var(--kirmizi-acik);color:var(--kirmizi)}
  .toplu .tp-liste{max-height:58vh;overflow:auto} .tp-sec{all:unset;cursor:pointer;font-weight:600;border-radius:6px} .tp-sec:hover{text-decoration:underline} .tp-sec:focus-visible{outline:2px solid var(--bal)}
  .tp-liste li[data-sec="1"]{background:var(--gri);border-radius:10px} .tp-liste .tarandi .hex{background:var(--bal-acik);color:var(--bal-koyu)} .sayfala{display:flex;gap:8px;align-items:center;justify-content:center;padding-top:14px}
  .kel-say{all:unset;cursor:pointer;font-weight:600;text-decoration:underline;text-underline-offset:3px} .kel-sorgu summary{cursor:pointer;color:var(--soluk)} .kel-sorgu ul{margin:6px 0 0;padding-left:18px;font-size:14px}
  .tp-kuyruk{max-height:440px;overflow:auto} .tp-kuyruk .soluk{font-size:14px} .tp-cubuk{height:6px;border-radius:3px;background:var(--gri);overflow:hidden;margin-top:14px} .tp-cubuk span{display:block;height:100%;background:var(--bal)}
  .adimlar{list-style:none;padding:0;display:grid;grid-template-columns:repeat(6,1fr);margin-top:22px}
  .adimlar li{position:relative;display:grid;justify-items:center;text-align:center;gap:2px;color:var(--soluk)}
  .adimlar li+li::before{content:"";position:absolute;top:31px;right:calc(50% + 38px);left:calc(-50% + 38px);height:2px;background:var(--gri)}
  .adimlar .hex{width:56px;height:64px;margin-bottom:6px} .adimlar .hex svg{width:25px;height:25px} .adimlar small{font-size:13px;min-height:19px}
  .adimlar .bitti .hex{background:var(--yesil-acik);color:var(--yesil)} .adimlar .bitti+li::before{background:#9fd3ba}
  .adimlar .suruyor .hex{background:var(--bal);color:var(--yazi)} .adimlar .suruyor b,.adimlar .bitti b{color:var(--yazi)} .adimlar .hata .hex{background:var(--kirmizi-acik);color:var(--kirmizi)}
  .t td.sec{width:34px} .t input[type=checkbox]{width:18px;height:18px;accent-color:#b97f00;margin:0;display:block} .t a{color:inherit;font-weight:600;text-underline-offset:3px;text-decoration-color:#b5bdc9} .t a:hover{text-decoration-color:currentColor}
  .t .alt-yazi{display:block;color:var(--soluk);font-size:13px} .t button{min-height:32px;font-size:13px;padding:0 11px} .lis{display:inline-flex;align-items:center;gap:6px;white-space:nowrap} .lis .i{width:16px;height:16px;color:#8a94a3} .lis .i.acik{color:var(--yesil)}
  .dugmeler{display:flex;gap:8px;flex-wrap:wrap}
  .otonom{margin-top:14px;font-size:14px} .otonom-sat{display:flex;align-items:center;gap:8px;flex-wrap:wrap} .otonom .i{width:18px;height:18px;color:var(--soluk)} .otonom b{font-weight:650} .otonom .hata-yazi{color:var(--kirmizi)}
  .bos{display:grid;justify-items:center;gap:8px;text-align:center;padding:34px 12px;color:var(--soluk)} .bos .i{width:30px;height:30px;stroke-width:1.5}

  @media(max-width:900px){.ust-ic{grid-template-columns:1fr auto;padding:10px 16px} .akis{grid-column:1/-1;grid-row:2;justify-content:space-between} .akis .ist{flex:1;width:auto} .akis .ist+.ist::before{width:auto;left:calc(-50% + 24px);right:calc(50% + 24px)}
    .iki,.cevap-duzen{grid-template-columns:minmax(0,1fr)} .kaynaklar{position:static} .sar{padding:22px 16px 40px} .cevap{padding:20px}}
  @media(max-width:620px){.ay-sat{grid-template-columns:20px minmax(0,1fr)} .ay-sat .ay-govde{grid-column:1/-1} .adimlar{grid-template-columns:repeat(3,1fr);row-gap:20px} .adimlar li:nth-child(4)::before{display:none} #s-sor.bos-hal{padding-top:6vh} #s-sor.bos-hal h1{font-size:30px} .ist b{font-size:13px} .paketler{grid-template-columns:minmax(0,1fr)}}
  @media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style>
</head>
<body>
<svg width="0" height="0" style="position:absolute" aria-hidden="true">
  <symbol id="i-topla" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3.5 6 3.5 9s-.5 6-3.5 9c-3-3-3.5-6-3.5-9S9 6 12 3"/></symbol>
  <symbol id="i-kitap" viewBox="0 0 24 24"><path d="M5 4v16M9.5 4v16M14 4.5l4.5 15M3 20h18M5 4h4.5M9.5 8H5"/></symbol>
  <symbol id="i-sor" viewBox="0 0 24 24"><path d="M4 5h16v11h-8l-5 4v-4H4z"/><path d="M8.5 10.5h7"/></symbol>
  <symbol id="i-paket" viewBox="0 0 24 24"><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9"/></symbol>
  <symbol id="i-sistem" viewBox="0 0 24 24"><path d="M3 12h4l3-8 4 16 3-8h4"/></symbol>
  <symbol id="i-gonder" viewBox="0 0 24 24"><path d="M12 20V5M6 11l6-6 6 6"/></symbol>
  <symbol id="i-ekle" viewBox="0 0 24 24"><path d="M12 16V4M7 9l5-5 5 5M4 16v4h16v-4"/></symbol>
  <symbol id="i-indir" viewBox="0 0 24 24"><path d="M12 4v12M7 11l5 5 5-5M4 20h16"/></symbol>
  <symbol id="i-yenile" viewBox="0 0 24 24"><path d="M20 11a8 8 0 1 0-2 6M20 5v6h-6"/></symbol>
  <symbol id="i-ara" viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/></symbol>
  <symbol id="i-tamam" viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5"/></symbol>
  <symbol id="i-bekle" viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3.5 2"/></symbol>
  <symbol id="i-uyari" viewBox="0 0 24 24"><path d="M12 4l9 16H3zM12 10v4M12 17v.1"/></symbol>
  <symbol id="i-kilit" viewBox="0 0 24 24"><path d="M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3"/></symbol>
  <symbol id="i-acik" viewBox="0 0 24 24"><path d="M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 6.8-1.2"/></symbol>
  <symbol id="i-hedef" viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="3.5"/></symbol>
  <symbol id="i-suz" viewBox="0 0 24 24"><path d="M4 5h16l-6 8v6l-4-2v-4z"/></symbol>
  <symbol id="i-kalkan" viewBox="0 0 24 24"><path d="M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z"/><path d="M8.8 12l2.3 2.3 4.2-4.4"/></symbol>
</svg>

<header class="ust"><div class="ust-ic">
  <div class="marka"><span class="hex" style="background:var(--yazi);color:var(--bal)"><svg class="i"><use href="#i-hedef"/></svg></span><b>UZAY</b></div>
  <nav class="akis" aria-label="Ana menü">
    <a class="ist" href="#sor" data-sekme="sor"><span class="hex"><svg class="i"><use href="#i-sor"/></svg></span><b>Sor</b><small id="nSor"></small></a>
    <a class="ist" href="#collecting" data-sekme="collecting"><span class="hex"><svg class="i"><use href="#i-topla"/></svg></span><b>Collecting</b><small id="nCollecting"></small></a>
    <a class="ist" href="#kitaplik" data-sekme="kitaplik"><span class="hex"><svg class="i"><use href="#i-kitap"/></svg></span><b>Kitaplık</b><small id="nKitaplik"></small></a>
    <a class="ist" href="#paylas" data-sekme="paylas"><span class="hex"><svg class="i"><use href="#i-paket"/></svg></span><b>Paylaş</b><small id="nPaylas"></small></a>
  </nav>
  <a class="ist sis" href="#sistem" data-sekme="sistem"><span class="hex"><svg class="i"><use href="#i-sistem"/></svg></span><b>Sistem</b><small id="nSistem"></small></a>
</div></header>

<main class="sar">
  <div class="uyari hata" id="baglanti" role="alert" hidden><svg class="i"><use href="#i-uyari"/></svg><span>Panele ulaşılamıyor. Program kapanmış olabilir.</span></div>

  <section id="s-sor" class="bos-hal" hidden>
    <h1>Kitaplığa sor</h1>
    <div class="sorkutu"><textarea id="soru" rows="1" maxlength="2000000" placeholder="Sorunuzu ya da araştırma listenizi yazın" aria-label="Sorunuz"></textarea><button id="btnSor" class="ana" aria-label="Sor" title="Sor (Enter)"><svg class="i"><use href="#i-gonder"/></svg></button></div>
    <div class="hazirlik" id="hazirlik" role="status"><span class="nokta" id="servisNokta"></span><span id="soruDurum"></span><button id="btnTekSoru" type="button" class="yalin" hidden>Tek soru olarak sor</button></div>
    <div class="kart toplu" id="toplu" aria-live="polite" hidden>
      <div class="tp-bas"><input id="tpAd" type="text" maxlength="90" placeholder="Korpus adı" aria-label="Araştırmanın adı" autocomplete="off"><select id="tpHedef" aria-label="Eserler hangi korpusa eklensin"></select></div>
      <ol class="tp-liste" id="tpListe"></ol>
      <div class="ay-alt"><button id="tpEkle" type="button"><svg class="i"><use href="#i-ekle"/></svg><span>Adım ekle</span></button><span class="kucuk soluk" id="tpDurum" role="status"></span><button id="tpBasla" class="ana"><svg class="i"><use href="#i-topla"/></svg><span>Toplamayı başlat</span></button></div>
    </div>
    <div class="kart ayrim" id="ayrim" aria-live="polite" hidden>
      <div class="ay-sat"><svg class="i"><use href="#i-ara"/></svg><b>Anahtar kelimeler</b><div class="ay-govde"><div id="ayKelime" class="cipler"></div><div class="ay-ekle"><input id="ayKelimeGirdi" type="text" maxlength="60" placeholder="Yeni anahtar kelime" aria-label="Yeni anahtar kelime" autocomplete="off"><button id="ayKelimeEkle" type="button">Ekle</button></div></div></div>
      <div class="ay-sat"><svg class="i"><use href="#i-hedef"/></svg><b>Araştırma konuları</b><div class="ay-govde"><div id="ayKonu" class="cipler"></div><div class="ay-ekle"><input id="ayKonuAd" type="text" maxlength="80" placeholder="Konu adı" aria-label="Yeni konu adı" autocomplete="off"><input id="ayKonuSorgu" type="text" maxlength="160" placeholder="Sorgu: microplastics review; microplastics methods" aria-label="Yeni konu sorgusu" autocomplete="off"><button id="ayKonuEkle" type="button">Ekle</button></div></div></div>
      <div class="ay-sat"><svg class="i"><use href="#i-kitap"/></svg><b>Korpus</b><div class="ay-govde ay-hedef"><select id="ayHedef" aria-label="Eserler hangi korpusa eklensin"></select><input id="ayAd" type="text" maxlength="90" placeholder="Korpus adı" aria-label="Yeni korpusun adı" autocomplete="off"></div></div>
      <div class="ay-alt"><span class="kucuk soluk" id="aySayac"></span><span class="kucuk soluk" id="ayDurum" role="status"></span><button id="btnTopla" class="ana"><svg class="i"><use href="#i-topla"/></svg><span>Kaynak topla</span></button></div>
    </div>
    <div class="cevap-duzen" id="cevapDuzen" hidden>
      <article class="kart cevap"><div class="soluk kucuk" id="cevapKorpus"></div><div class="soru" id="cevapSoru"></div><div id="cevapUyari"></div><div id="cevap"></div></article>
      <aside class="kaynaklar" id="cevapKaynak" aria-label="Kaynaklar"></aside>
    </div>
  </section>

  <section id="s-kitaplik" hidden>
    <div class="raflar" id="raflar" role="group" aria-label="Raflar" hidden></div>
    <div class="iki">
      <div>
        <div id="drop" class="drop" role="button" tabindex="0" aria-label="Kuyruğa ekle: dosya seç veya bırak"><span class="hex"><svg class="i"><use href="#i-ekle"/></svg></span><b id="dropAd">Dosya bırak</b><span class="soluk kucuk">PDF, Office, metin, kod, görsel, zip</span></div>
        <input type="file" id="dosyaSec" multiple hidden><input type="file" id="klasorSec" webkitdirectory directory multiple hidden>
        <div class="uclu"><button id="btnDosya">Dosya</button><button id="btnKlasor">Klasör</button><button id="btnMetinAc" aria-expanded="false" aria-controls="metinKutu">Metin</button></div>
        <div class="metinkutu" id="metinKutu" hidden><textarea id="metin" rows="4" placeholder="Metni yapıştırın" aria-label="Eklenecek metin"></textarea><button id="btnMetin" class="ana">Ekle</button></div>
        <div class="soluk kucuk" id="yukleDurum" role="status" style="margin-top:8px"></div><div id="yuklemeler" class="ufak-liste"></div>
        <div class="kart kuyruk"><div class="bas"><span class="hex" id="kuyrukHex"><svg class="i"><use id="kuyrukIkon" href="#i-tamam"/></svg></span><div><h2>Kuyruk</h2><div class="soluk kucuk" id="kuyrukOzet"></div></div></div>
          <div id="kuyrukAsama" class="ky-asamalar" role="list" aria-label="Öğütücü aşamaları" hidden></div>
          <div id="kuyrukIlerleme" class="ky-ilerleme" hidden><div class="ky-bar" id="kuyrukBarKutu" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><span id="kuyrukBar"></span></div><div class="soluk kucuk" id="kuyrukIlerlemeYazi"></div></div>
          <div id="kuyrukIslenenler" class="ky-liste" aria-live="polite"></div>
          <div id="bekleyenler" class="ufak-liste"></div><div id="kuyrukSon" class="ufak-liste"></div><div id="hatalar" class="ufak-liste hata-yazi"></div></div>
      </div>
      <div class="kart">
        <div class="sayilar" id="sayilar"></div>
        <div class="aracubuk"><label class="ara"><svg class="i"><use href="#i-ara"/></svg><input type="search" id="eserAra" placeholder="Eser veya yazar" aria-label="Eserlerde ara"></label><div class="secim" id="eserSecim"></div></div>
        <div id="eserler" aria-label="Eserler"></div>
      </div>
    </div>
  </section>

  <section id="s-paylas" hidden>
    <div class="baslik"><h1>Korpuslar</h1><span class="soluk" id="korpusDurum" role="status"></span></div>
    <div class="paketler" id="korpusTbl"></div>
  </section>

  <section id="s-sistem" hidden>
    <div class="baslik"><h1>Kaynaklar</h1><span class="soluk kucuk" id="zaman"></span></div>
    <div class="olcerler" id="olcerler"></div>
    <div class="kart modeller"><span class="nokta" id="modelNokta"></span><div><h2>Cevap modelleri</h2><span class="soluk kucuk" id="servisDurum"></span></div><button id="btnServisKapat" hidden>Bellekten çıkar</button></div>
    <div class="kart">
      <details open><summary>Çalışan süreçler</summary><div class="kaydir" id="surecTbl"></div></details>
      <details><summary>Son 60 dakika</summary><p class="soluk kucuk" id="gecmisOzet"></p><div class="kaydir" id="gecmisTbl"></div></details>
      <details><summary>Son işleme turu</summary><p class="soluk kucuk" id="turOzet"></p><div class="kaydir" id="asamalar"></div></details>
      <details><summary>Çıktılar</summary><p class="soluk kucuk" id="spaceYol"></p><div class="kaydir" id="boyutlar"></div></details>
      <details><summary>Katmanlar</summary><div class="kaydir" id="katmanTbl"></div></details>
    </div>
  </section>

  <section id="s-collecting" hidden>
    <div class="uyari hata" id="tHata" role="alert" hidden><svg class="i"><use href="#i-uyari"/></svg><span></span></div>
    <div class="kart" id="tPlan" style="margin-bottom:20px" hidden></div>
    <div class="kart" id="tArastirma"></div>
    <div class="kart otonom" id="tOtonom" hidden></div>
    <div class="kart" style="margin-top:20px">
      <nav class="secim" aria-label="Collecting menüsü" style="margin-bottom:14px">
        <a href="#collecting" data-alt="bulunanlar">Bulunanlar</a><a href="#collecting/kelimeler" data-alt="kelimeler" id="tKelSekme" hidden>Anahtar kelimeler</a><a href="#collecting/sira" data-alt="sira">Sıradakiler</a><a href="#collecting/yontemler" data-alt="yontemler">Kaynaklar</a><a href="#collecting/olaylar" data-alt="olaylar">Olaylar</a>
      </nav>
      <div id="alt-bulunanlar"><div class="aracubuk" id="tSuzgecKutu"><label class="ara"><svg class="i"><use href="#i-ara"/></svg><input type="search" id="tAra" placeholder="Eser veya site" aria-label="Bulunanlarda ara"></label><button id="tTumunuSec" type="button">Tümünü seç</button><button id="tSecimiTemizle" type="button">Seçimi temizle</button><button id="tCsv" type="button" hidden><svg class="i"><use href="#i-indir"/></svg><span>Listeyi indir</span></button></div><div class="secim" id="tSuzgec" style="margin:6px 0 10px"></div><div class="kaydir" id="tBulunan"></div><div class="sayfala" id="tSayfala"></div></div>
      <div id="alt-kelimeler" hidden><div class="aracubuk"><label class="ara"><svg class="i"><use href="#i-ara"/></svg><input type="search" id="kAra" placeholder="Anahtar kelime veya sorgu" aria-label="Anahtar kelimelerde ara"></label></div><div class="kaydir" id="tKelime"></div><div class="sayfala" id="kSayfala"></div></div>
      <div id="alt-sira" class="kaydir" hidden></div><div id="alt-yontemler" class="kaydir" hidden></div><div id="alt-olaylar" class="kaydir" hidden></div>
    </div>
  </section>
</main>

<script>
const $ = (id) => document.getElementById(id);
// Oturum anahtarı (CSRF): sunucu HTML'e gömer; tüm /api/* istekleri X-Kovan-Anahtar başlığıyla gider.
const ANAHTAR = __KOVAN_ANAHTAR_JSON__;
function apiBaslik(ek){ const h = Object.assign({}, ek || {}); h['X-Kovan-Anahtar'] = ANAHTAR; return h; }
const yokMu = (v) => v === null || v === undefined;
function bicim(n){ return yokMu(n) ? '—' : Number(n).toLocaleString('tr-TR'); }
function mbYaz(n){ n = Number(n || 0); const s = (x, b) => x.toLocaleString('tr-TR', {maximumFractionDigits: 1}) + b; return n >= 1024 ? s(n / 1024, ' GB') : s(n, ' MB'); }
function yz(v){ return yokMu(v) ? '—' : '%' + Math.round(Number(v)).toLocaleString('tr-TR'); }
function el(tur, sinif, metin){ const e = document.createElement(tur); if (sinif) e.className = sinif; if (!yokMu(metin)) e.textContent = metin; return e; }
function ikon(ad, sinif){ const n = 'http://www.w3.org/2000/svg', s = document.createElementNS(n, 'svg'), u = document.createElementNS(n, 'use'); s.setAttribute('class', 'i ' + (sinif || '')); s.setAttribute('aria-hidden', 'true'); u.setAttribute('href', '#i-' + ad); s.appendChild(u); return s; }
function hex(ic, sinif){ const h = el('span', 'hex ' + (sinif || '')); h.append(ic); return h; }
function bos(ad, metin){ const b = el('div', 'bos'); b.append(ikon(ad), el('span', '', metin)); return b; }
function tablo(kutu, basliklar, satirlar, yoksa){
  kutu.textContent = '';
  if (!satirlar.length){ kutu.appendChild(el('p', 'soluk kucuk', yoksa || 'Kayıt yok')); return; }
  const t = el('table', 't'), h = el('tr'), th = el('thead'), tb = el('tbody');
  basliklar.forEach(b => h.appendChild(el('th', '', b))); th.appendChild(h);
  satirlar.forEach(r => { const tr = el('tr'); r.forEach(v => { const td = el('td'); if (v instanceof Node) td.appendChild(v); else td.textContent = yokMu(v) || v === '' ? '—' : v; tr.appendChild(td); }); tb.appendChild(tr); });
  t.append(th, tb); kutu.appendChild(t);
}
// Yalnız verisi değişen bölüm yeniden çizilir (odak ve kaydırma korunur).
const _imza = {};
function degisti(ad, veri){ const s = JSON.stringify(veri === undefined ? null : veri); if (_imza[ad] === s) return false; _imza[ad] = s; return true; }
let sonVeri = null;

// ---- sekmeler (adres: #sor, #kitaplik, #collecting/sira …; yenileyince aynı yerde kalır) ----
const SEKMELER = ['collecting', 'kitaplik', 'sor', 'paylas', 'sistem'];
function sekmeAc(){
  const [ana, alt] = location.hash.slice(1).split('/');
  const sekme = SEKMELER.includes(ana) ? ana : 'sor', altSec = ['sira', 'yontemler', 'olaylar', 'kelimeler'].includes(alt) ? alt : 'bulunanlar';
  const isaretle = (a, acik) => { if (acik) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); };
  document.querySelectorAll('[data-sekme]').forEach(a => { isaretle(a, a.dataset.sekme === sekme); $('s-' + a.dataset.sekme).hidden = a.dataset.sekme !== sekme; });
  document.querySelectorAll('[data-alt]').forEach(a => { isaretle(a, a.dataset.alt === altSec); $('alt-' + a.dataset.alt).hidden = a.dataset.alt !== altSec; });
}
window.addEventListener('hashchange', () => { sekmeAc(); planKelime(); });

function ciz(d){
  sonVeri = d;
  const k = d.kuyruk, r = d.kaynaklar, kt = d.kitaplik || {}, kp = d.korpuslar || [], oi = d.otonom_isleyici || null;
  $('nKitaplik').textContent = k.grinder_calisiyor ? 'işleniyor' : k.inbox_bekleyen ? k.inbox_bekleyen + ' bekliyor' : bicim((d.petekler || []).reduce((t, p) => t + p.eser, 0) || (kt.eserler || []).length) + ' eser';
  $('nPaylas').textContent = kp.length + ' korpus';
  $('nSistem').textContent = r.ram ? 'RAM ' + yz(r.ram.yuzde) : '';
  servisCiz((d.servis || {}).durum);
  if (degisti('petek', [d.petek, d.petekler])) petekCiz(d.petek, d.petekler || []);
  if (degisti('kuyruk', [k, oi])) kuyrukCiz(k, oi);
  if (degisti('kitaplik', kt)) kitaplikCiz();
  if (degisti('korpus', kp)) korpuslariCiz(kp);
  sistemCiz(d); toplamaCiz(d.toplama, oi);
}

// ---- korpuslar: Kitaplık'ta raf, araştırmada hedef (soruda korpusu sunucu bulur) ----
function petekCiz(secili, l){
  const r = $('raflar'), h = $('ayHedef'), eski = h.value; r.textContent = ''; h.textContent = '';
  const sec = (kutu, deger, yazi) => { const o = el('option', '', yazi); o.value = deger; kutu.appendChild(o); };
  sec(h, 'yeni', 'Yeni korpus aç');
  l.forEach(p => {
    const b = dugme('', '', async () => { try { await postJson('/api/petek', {slug: p.slug}); } catch(e){ $('yukleDurum').textContent = e.message; } await yenile(); });
    b.replaceChildren(el('b', '', p.baslik), el('span', 'soluk kucuk', bicim(p.eser) + ' eser' + (p.hazirlanan ? ' · ' + bicim(p.hazirlanan) + ' hazırlanıyor' : ''))); b.title = p.baslik; b.setAttribute('aria-pressed', String(p.slug === secili)); r.appendChild(b); sec(h, p.slug, 'Ekle: ' + p.baslik); });
  r.hidden = l.length < 2; $('dropAd').textContent = l.length < 2 ? 'Dosya bırak' : 'Bu rafa dosya bırak';
  const t = $('tpHedef'), te = t.value; t.replaceChildren(...[...h.options].map(o => o.cloneNode(true))); t.value = l.some(p => p.slug === te) ? te : 'yeni';
  h.value = l.some(p => p.slug === eski) ? eski : 'yeni'; hedefCiz();
}
function hedefCiz(){ $('ayAd').hidden = $('ayHedef').value !== 'yeni'; }
$('ayHedef').onchange = hedefCiz;

// ---- cevap servisi durumu ----
let soruyor = false;
function servisCiz(sv){
  const acik = sv === 'hazir', is = sv === 'yukleniyor' || sv === 'mesgul';
  ['servisNokta', 'modelNokta'].forEach(i => { $(i).className = 'nokta' + (acik ? ' acik' : is ? ' is' : ''); });
  $('servisDurum').textContent = {kapali:'Kapalı, ilk soruda açılır', yukleniyor:'Açılıyor', hazir:'Açık', mesgul:'Cevaplıyor'}[sv] || '—';
  $('nSor').textContent = {yukleniyor:'açılıyor', hazir:'hazır', mesgul:'cevaplıyor'}[sv] || '';
  $('btnServisKapat').hidden = !acik;
  if (!soruyor && !$('hazirlik').dataset.sabit) $('soruDurum').textContent = acik ? 'Hazır' : is ? 'Modeller meşgul' : 'İlk cevap 1-2 dakika sürebilir';
}

// ---- kitaplık ----
// Kuyruk özeti: otonom işleyici açıkken kullanıcı asla "işleyici kapalı" görmez.
function kuyrukOzetMetni(k, oi){
  const st = k.son_tur || {}, n = k.inbox_bekleyen || 0;
  if (k.grinder_calisiyor) return 'İşleniyor' + (st.current_stage ? ': ' + st.current_stage : '') + (n ? ' · ' + n + ' bekliyor' : '');
  if (!n) return 'Bekleyen dosya yok';
  if (!oi) return n + ' öğe bekliyor, işleyici kapalı';
  if (oi.aktif || oi.son_durum === 'suruyor') return 'Otomatik işleniyor' + (oi.asama ? ': ' + (O_ASAMA_AD[oi.asama] || oi.asama) : '');
  if (oi.son_durum === 'pasif') return n + ' öğe bekliyor · başka bir otonom işleyici çalışıyor';
  const bekleme = Math.max(0, Math.round(Number(oi.bekleme_sn) || 0));
  if (oi.son_durum === 'hata') return n + ' öğe bekliyor · işleyici hatası: ' + tKirp(oi.son_hata || 'bilinmeyen hata', 80) + (bekleme ? ' (yeniden deneme ' + bekleme + ' sn sonra)' : '');
  return n + ' öğe bekliyor · işleyici otomatik başlatacak' + (bekleme ? ' (bekleme ' + bekleme + ' sn)' : '');
}
// Kuyruk görselleştirmesi: aşama çipleri + ilerleme çubuğu + işlenen öğe listesi (işlem sırasında canlı).
const KY_ASAMA = [['intake','Intake'],['verify','Verify'],['convert','Convert'],['vector','Vektör'],['graph','Graf'],['norm','Norm'],['cards','Kartlar'],['pack','Paket']];
const KY_AD = Object.fromEntries(KY_ASAMA);
const KY_DURUM = {bitti:'Bitti', isleniyor:'İşleniyor…', sirada:'Sırada', atlandi:'Atlandı'};
function kuyrukCiz(k, oi){
  const is = k.grinder_calisiyor || k.inbox_bekleyen > 0;
  $('kuyrukHex').className = 'hex ' + (is ? 'is' : 'tamam'); $('kuyrukIkon').setAttribute('href', is ? '#i-bekle' : '#i-tamam');
  $('kuyrukOzet').textContent = kuyrukOzetMetni(k, oi);
  const calisiyor = !!k.grinder_calisiyor, cur = (k.son_tur || {}).current_stage || '';
  const durumlar = {}; (k.asamalar || []).forEach(a => { durumlar[a.ad] = a; });
  const as = $('kuyrukAsama'); as.textContent = '';
  if (calisiyor || (k.asamalar || []).length){
    as.hidden = false; const curIdx = KY_ASAMA.findIndex(x => x[0] === cur);
    KY_ASAMA.forEach(([kod, ad], i) => {
      let dur = 'bekliyor';
      if (calisiyor){
        if (i < curIdx) dur = (durumlar[kod] && durumlar[kod].durum === 'hata') ? 'hata' : 'ok';
        else if (i === curIdx) dur = 'simdi';
        else dur = (durumlar[kod] && durumlar[kod].durum === 'hata') ? 'hata' : 'bekliyor';
      } else if (durumlar[kod]) dur = durumlar[kod].durum === 'ok' ? 'ok' : 'hata';
      const c = el('span', 'ky-asama ' + dur); c.setAttribute('role', 'listitem');
      c.append(el('span', 'n', String(i + 1)), el('span', '', ad));
      c.title = (durumlar[kod] && durumlar[kod].not) || ad;
      as.appendChild(c);
    });
  } else as.hidden = true;
  const ip = k.ilerleme, ik = $('kuyrukIlerleme'), cubuk = $('kuyrukBar');
  if (ip && ip.toplam > 0){
    ik.hidden = false; const y = Math.max(0, Math.min(100, Number(ip.yuzde) || 0));
    cubuk.style.width = y.toFixed(1) + '%'; $('kuyrukBarKutu').setAttribute('aria-valuenow', String(Math.round(y)));
    const asamaAd = ip.grinder_calisiyor ? (KY_AD[ip.asama] || ip.asama || 'İşleniyor') + ': ' : 'Son tur: ';
    const su = ip.isleniyor ? ' — işleniyor: ' + slugAd(ip.isleniyor) : '';
    $('kuyrukIlerlemeYazi').textContent = asamaAd + ip.bitti + ' / ' + ip.toplam + ' eser (%' + (Math.round(y * 10) / 10).toLocaleString('tr-TR') + ')' + su;
  } else if (calisiyor){
    ik.hidden = false; cubuk.style.width = '4%'; $('kuyrukBarKutu').setAttribute('aria-valuenow', '0');
    $('kuyrukIlerlemeYazi').textContent = (KY_AD[cur] || cur || 'İşleniyor') + ' sürüyor…';
  } else ik.hidden = true;
  const il = $('kuyrukIslenenler'); il.textContent = '';
  const ogeler = k.islenenler || [];
  if (ogeler.length){
    ogeler.slice(0, 40).forEach(x => {
      const d = x.durum || 'sirada';
      const r = el('div', 'ky-sat ' + d), ikn = el('span', 'ik', d === 'bitti' ? '✓' : d === 'isleniyor' ? '…' : d === 'atlandi' ? '✗' : '·');
      ikn.setAttribute('aria-hidden', 'true');
      r.append(ikn, el('span', 'ad', slugAd(x.slug || x.ad || '')), el('span', 'dz', KY_DURUM[d] || d));
      r.title = x.ad || x.slug || '';
      il.appendChild(r);
    });
    if (ogeler.length > 40) il.appendChild(el('div', 'soluk kucuk', '+ ' + (ogeler.length - 40) + ' öğe daha'));
  }
  const b = $('bekleyenler'); b.textContent = '';
  (k.inbox_klasorler || []).forEach(f => b.appendChild(el('div', '', f.ad + '/ · ' + f.dosya + ' dosya')));
  (k.inbox_dosyalar || []).forEach(f => b.appendChild(el('div', '', f.ad + ' · ' + mbYaz(f.boyut_mb))));
  const son = $('kuyrukSon'); son.textContent = '';
  const sisl = k.son_islenenler || [];
  if (sisl.length && !ogeler.some(x => x.durum === 'isleniyor')){
    const bas = el('div', 'soluk kucuk', 'Son işlenenler:'); son.appendChild(bas);
    sisl.slice(0, 5).forEach(x => son.appendChild(el('div', '', '✓ ' + slugAd(x.slug) + ' · ' + x.zaman)));
  }
  $('hatalar').textContent = (k.son_hatalar || []).join('\n');
}
let eserSuz = '';
const slugAd = (s) => { const t = String(s).replace(/-/g, ' '); return t.charAt(0).toLocaleUpperCase('tr-TR') + t.slice(1); };
function sayiCiz(kutu, liste){ kutu.textContent = ''; liste.forEach(([ad, n]) => { const x = el('div'); x.append(el('b', '', bicim(n)), el('span', 'soluk kucuk', ad)); kutu.appendChild(x); }); }
function kitaplikCiz(){
  const kt = (sonVeri || {}).kitaplik || {}, s = kt.sayilar || {}, hepsi = kt.eserler || [];
  sayiCiz($('sayilar'), [['eser', hepsi.length], ['metin parçası', s.chunks], ['bilgi kartı', s.cards], ['bağlantı', s.relations]]);
  const sec = $('eserSecim'), lisansli = hepsi.some(e => e.kullanim); sec.textContent = ''; sec.hidden = !lisansli;
  [['', 'Tümü'], ['acik', 'Paylaşılabilir']].forEach(([k, ad]) => { const b = el('button', '', ad); b.setAttribute('aria-pressed', String(eserSuz === k)); b.onclick = () => { eserSuz = k; kitaplikCiz(); $('eserSecim').querySelector('[aria-pressed="true"]').focus(); }; sec.appendChild(b); });
  const q = $('eserAra').value.trim().toLocaleLowerCase('tr-TR'), kutu = $('eserler'); kutu.textContent = '';
  const l = hepsi.filter(e => (!eserSuz || e.kullanim === eserSuz) && [e.slug, e.baslik, e.yazar].join(' ').toLocaleLowerCase('tr-TR').includes(q));
  if (!l.length){ kutu.appendChild(bos(hepsi.length ? 'ara' : 'kitap', hepsi.length ? 'Eşleşen eser yok' : 'Kitaplık boş')); return; }
  l.forEach(e => { const x = el('div', 'eser'), a = el('div'); a.append(el('b', '', e.baslik || slugAd(e.slug)), el('span', 'soluk', [e.yazar, e.yil].filter(Boolean).join(' · '))); x.title = e.slug; x.append(a, el('span', 'soluk', e.sayfa ? bicim(e.sayfa) + ' s.' : ''));
    const i = el('span'); if (e.kullanim){ const acik = e.kullanim === 'acik'; i.appendChild(ikon(acik ? 'acik' : 'kilit', acik ? 'acik' : '')); i.title = acik ? 'Paylaşılabilir' : 'Yalnız bu bilgisayarda'; i.setAttribute('role', 'img'); i.setAttribute('aria-label', i.title); } x.appendChild(i); kutu.appendChild(x); });
}
$('eserAra').oninput = kitaplikCiz;

const drop = $('drop'), dosyaSec = $('dosyaSec'), klasorSec = $('klasorSec');
$('btnDosya').onclick = drop.onclick = () => dosyaSec.click();
drop.onkeydown = e => { if (e.key === 'Enter' || e.key === ' '){ e.preventDefault(); dosyaSec.click(); } };
$('btnKlasor').onclick = () => klasorSec.click();
$('btnMetinAc').onclick = () => { const k = $('metinKutu'); k.hidden = !k.hidden; $('btnMetinAc').setAttribute('aria-expanded', String(!k.hidden)); if (!k.hidden) $('metin').focus(); };
['dragenter','dragover'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add('uzerinde'); }));
['dragleave','drop'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove('uzerinde'); }));
drop.addEventListener('drop', e => { if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) yukleListesi(Array.from(e.dataTransfer.files)); });
[dosyaSec, klasorSec].forEach(s => { s.onchange = () => { if (s.files.length) yukleListesi(Array.from(s.files)); s.value = ''; }; });
async function tekYukle(file){
  const url = '/api/yukle?ad=' + encodeURIComponent(file.name) + '&yol=' + encodeURIComponent(file.webkitRelativePath || '');
  const r = await fetch(url, {method:'POST', body: file, headers: apiBaslik()});
  let j = null; try { j = await r.json(); } catch(e) { j = {hata: 'yanıt okunamadı'}; }
  if (!r.ok) throw new Error(j.hata || ('HTTP ' + r.status));
  return j;
}
async function yukleListesi(files){
  const kutu = $('yuklemeler'); kutu.textContent = ''; let tamam = 0, hata = 0;
  for (const f of files){
    const ad = f.webkitRelativePath || f.name, satir = el('div', '', ad + ' yükleniyor'); kutu.appendChild(satir); kutu.scrollTop = kutu.scrollHeight;
    try { const j = await tekYukle(f); tamam++; satir.textContent = '✓ ' + j.dosya; satir.className = 'ok'; }
    catch(e){ hata++; satir.textContent = '✗ ' + ad + ': ' + e.message; satir.className = 'hata-yazi'; }
    $('yukleDurum').textContent = tamam + ' / ' + files.length + ' kuyruğa eklendi' + (hata ? ', ' + hata + ' hata' : '');
  }
  await yenile();
}
$('btnMetin').onclick = async () => {
  const t = $('metin').value; if (!t.trim()) return;
  try { await tekYukle(new File([t], 'yapistir-' + Date.now() + '.txt', {type: 'text/plain'})); $('metin').value = ''; $('yukleDurum').textContent = 'Metin kuyruğa eklendi'; await yenile(); }
  catch(e){ $('yukleDurum').textContent = 'Metin eklenemedi: ' + e.message; }
};

// ---- korpuslar (indir / üret) ----
function rozet(ad, metin, sinif){ const x = el('span', 'rozet ' + (sinif || '')); x.append(ikon(ad), metin); return x; }
function korpuslariCiz(list){
  const kutu = $('korpusTbl'); kutu.textContent = '';
  if (!list.length){ kutu.appendChild(bos('paket', 'Korpus yok')); return; }
  list.forEach(k => {
    const c = el('div', 'kart paket'), b = el('div', 'bas'), ad = el('div'); ad.append(el('h2', '', k.baslik || slugAd(k.slug)), el('span', 'soluk kucuk', k.slug)); b.append(hex(ikon('paket')), ad);
    const s = el('div', 'sayilar'); sayiCiz(s, [['eser', k.eser], ['parça', k.chunk], ['kart', k.kart]]);
    const rz = el('div'); rz.style.cssText = 'display:flex;gap:6px;flex-wrap:wrap'; const guvenli = k.kapsam === 'acik';
    const l = rozet(guvenli ? 'acik' : 'uyari', guvenli ? 'Paylaşıma uygun' : 'Lisans denetlenmedi', guvenli ? 'ok' : 'is'); l.title = k.kapsam_notu || ''; rz.appendChild(l);
    if (k.hata) rz.appendChild(rozet('uyari', 'Hata: ' + k.hata, 'hata')); else if (k.durum === 'eski') rz.appendChild(rozet('yenile', 'Güncel değil', 'is'));
    const a = el('div', 'alt'), ind = el('button', 'ana'), ur = el('button', 'ikon'); ind.append(ikon('indir'), el('span', '', k.zip ? 'İndir · ' + mbYaz(k.zip_boyut_mb) : 'Üret ve indir')); ind.onclick = () => korpusIndir(k.slug, ind);
    ur.appendChild(ikon('yenile')); ur.title = 'Yeniden üret'; ur.setAttribute('aria-label', 'Yeniden üret: ' + k.slug); ur.onclick = () => korpusUret(k.slug, ur); a.append(ind, ur);
    c.append(b, s, rz, a); kutu.appendChild(c);
  });
}
async function korpusIndir(slug, btn){
  const dur = $('korpusDurum'), kayit = ((sonVeri && sonVeri.korpuslar) || []).find(k => k.slug === slug), bayat = !!(kayit && kayit.durum === 'eski');
  btn.disabled = true; dur.textContent = bayat || !(kayit && kayit.zip) ? 'Üretiliyor, yaklaşık 1 dakika' : 'İndiriliyor';
  try {
    // kaynak petek değiştiyse (durum: eski) indirmeden önce otomatik tazele
    const r = await fetch('/api/korpus/indir?ad=' + encodeURIComponent(slug) + (bayat ? '&yenile=1' : ''), {cache:'no-store', headers: apiBaslik()});
    if (!r.ok || (r.headers.get('Content-Type') || '').indexOf('application/zip') < 0){ let j = null; try { j = await r.json(); } catch(e) { j = {}; } throw new Error(j.hata || ('HTTP ' + r.status)); }
    const blob = await r.blob(), a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = ((r.headers.get('Content-Disposition') || '').match(/filename="([^"]+)"/) || [0, slug + '-korpus.zip'])[1];
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    dur.textContent = 'İndirildi: ' + a.download; await yenile();
  } catch(e){ dur.textContent = 'İndirilemedi: ' + e.message; } finally { btn.disabled = false; }
}
async function korpusUret(slug, btn){
  const dur = $('korpusDurum'); btn.disabled = true; dur.textContent = 'Üretiliyor, yaklaşık 1 dakika';
  try {
    const r = await fetch('/api/korpus/uret?ad=' + encodeURIComponent(slug), {method:'POST', headers: apiBaslik()});
    let j = null; try { j = await r.json(); } catch(e) { j = {hata: 'yanıt okunamadı'}; }
    if (!r.ok || !j.ok) throw new Error(j.hata || ('HTTP ' + r.status));
    dur.textContent = 'Hazır: ' + slug; await yenile();
  } catch(e){ dur.textContent = 'Üretilemedi: ' + e.message; } finally { btn.disabled = false; }
}

// ---- sistem ----
function sistemCiz(d){
  const r = d.kaynaklar, c = d.ciktilar, g = d.gecmis || {}, st = d.kuyruk.son_tur || {}, gb = (a, b) => bicim(a) + ' / ' + bicim(b) + ' GB';
  $('zaman').textContent = String(d.zaman).slice(11); $('spaceYol').textContent = d.space.yol;
  const o = [['İşlemci', r.cpu_yuzde, '']];
  if (r.ram) o.push(['RAM', r.ram.yuzde, gb(r.ram.kullanilan_gb, r.ram.toplam_gb)]);
  if (r.sanal && r.sanal.toplam_gb > 0) o.push(['Sanal bellek', r.sanal.yuzde, gb(r.sanal.kullanilan_gb, r.sanal.toplam_gb)]);
  if (r.gpu && r.gpu.var) o.push(['Ekran kartı belleği', r.gpu.vram_yuzde, gb(Math.round(r.gpu.vram_mb / 102.4) / 10, Math.round(r.gpu.vram_toplam_mb / 102.4) / 10) + ' · yük ' + yz(r.gpu.kullanim_yuzde)]);
  if (r.disk) o.push(['Disk', r.disk.kullanilan_yuzde, bicim(Math.round(r.disk.bos_gb)) + ' GB boş']);
  if (degisti('olcer', o)){ const k = $('olcerler'); k.textContent = ''; o.forEach(([ad, y, alt]) => { const x = el('div', 'kart olcer'), b = el('div', 'bar'), i = el('i', y > 85 ? 'dolu' : ''); i.style.width = Math.max(0, Math.min(100, Number(y) || 0)) + '%'; b.appendChild(i); x.append(el('h2', '', ad), el('div', 'deger', yz(y)), b, el('span', 'soluk kucuk', alt || '\u00a0')); k.appendChild(x); }); }
  if (degisti('surec', r.surecler)) tablo($('surecTbl'), ['Süreç', 'PID', 'RAM', 'CPU süresi', 'CPU % (anlık)'], (r.surecler || []).map(s => [s.script, String(s.pid), mbYaz(s.ram_mb), bicim(Math.round(s.cpu_sn)) + ' sn', yz(s.cpu_yuzde)]), 'Çalışan süreç yok');
  if (degisti('gecmis', g)) gecmisiCiz(g);
  if (degisti('tur', d.kuyruk)){ $('turOzet').textContent = st.cycle ? 'Tur ' + st.cycle + ' · ' + String(st.updated_at || '').slice(0, 16).replace('T', ' ') : 'Henüz tur yok';
    tablo($('asamalar'), ['Aşama', 'Durum', 'Not'], (d.kuyruk.asamalar || []).map(a => [a.ad, a.durum === 'ok' ? rozet('tamam', 'Bitti', 'ok') : a.durum === 'hata' ? rozet('uyari', 'Hata', 'hata') : rozet('bekle', 'Sürüyor', 'is'), a.not])); }
  if (degisti('cikti', [c.boyutlar, c.katmanlar])){ tablo($('boyutlar'), ['Dosya', 'Boyut'], (c.boyutlar || []).filter(b => b.mb > 0).map(b => [b.ad, mbYaz(b.mb)])); tablo($('katmanTbl'), ['Katman', 'Yol'], (c.katmanlar || []).map(k => [k.ad + (k.var === false ? ' (yok)' : ''), k.yol])); }
}
function gecmisiCiz(g){
  if (!g.var || !g.ornek_sayisi){ $('gecmisOzet').textContent = 'Henüz kayıt yok'; $('gecmisTbl').textContent = ''; return; }
  const p = []; if (g.cpu) p.push('İşlemci en çok ' + yz(g.cpu.max)); if (g.ram) p.push('RAM en çok ' + yz(g.ram.max_yuzde)); if (g.sanal) p.push('sanal bellek en çok ' + yz(g.sanal.max_yuzde)); if (g.gpu) p.push('ekran kartı en çok ' + yz(g.gpu.max));
  $('gecmisOzet').textContent = p.join(' · ');
  tablo($('gecmisTbl'), ['Süreç', 'RAM ort / en çok', 'CPU ort / en çok'], (g.surecler || []).map(s => [s.script, s.ram_ort_gb + ' / ' + s.ram_max_gb + ' GB', yz(s.cpu_ort) + ' / ' + yz(s.cpu_max)]));
}
$('btnServisKapat').onclick = async () => {
  try { const r = await fetch('/api/servis/kapat', {method:'POST', headers: apiBaslik()}), j = await r.json(); if (!r.ok) throw new Error(j.hata); await yenile(); }
  catch(e){ $('servisDurum').textContent = 'Kapatılamadı: ' + e.message; }
};

// ---- formül: TeX'in sık kullanılan bölümü → MathML (çevrimdışı; tanımadığını ham bırakır) ----
const TEX_SIM = {alpha:'α',beta:'β',gamma:'γ',delta:'δ',epsilon:'ϵ',varepsilon:'ε',zeta:'ζ',eta:'η',theta:'θ',vartheta:'ϑ',iota:'ι',kappa:'κ',lambda:'λ',mu:'μ',nu:'ν',xi:'ξ',pi:'π',rho:'ρ',sigma:'σ',tau:'τ',upsilon:'υ',phi:'ϕ',varphi:'φ',chi:'χ',psi:'ψ',omega:'ω',Gamma:'Γ',Delta:'Δ',Theta:'Θ',Lambda:'Λ',Xi:'Ξ',Pi:'Π',Sigma:'Σ',Phi:'Φ',Psi:'Ψ',Omega:'Ω',infty:'∞',partial:'∂',nabla:'∇',ell:'ℓ',hbar:'ℏ',Re:'ℜ',Im:'ℑ',emptyset:'∅',varsigma:'ς',aleph:'ℵ',degree:'°',circ:'∘',prime:'′'};
const TEX_OP = {cdot:'⋅',times:'×',div:'÷',pm:'±',mp:'∓',le:'≤',leq:'≤',ge:'≥',geq:'≥',ne:'≠',neq:'≠',approx:'≈',simeq:'≃',sim:'∼',equiv:'≡',propto:'∝',ll:'≪',gg:'≫',succeq:'⪰',succ:'≻',preceq:'⪯',prec:'≺',cong:'≅',ddagger:'‡',dagger:'†',setminus:'∖',land:'∧',lor:'∨',neg:'¬',top:'⊤',bot:'⊥',longleftrightarrow:'⟷',Longleftrightarrow:'⟺',lesssim:'≲',gtrsim:'≳',to:'→',rightarrow:'→',longrightarrow:'⟶',leftarrow:'←',Rightarrow:'⇒',Longrightarrow:'⟹',implies:'⟹',Leftrightarrow:'⇔',iff:'⟺',leftrightarrow:'↔',mapsto:'↦',uparrow:'↑',downarrow:'↓',in:'∈',notin:'∉',subset:'⊂',subseteq:'⊆',cup:'∪',cap:'∩',forall:'∀',exists:'∃',mid:'|',vert:'|',lvert:'|',rvert:'|',Vert:'‖',lVert:'‖',rVert:'‖',langle:'⟨',rangle:'⟩',ldots:'…',dots:'…',cdots:'⋯',vdots:'⋮',ddots:'⋱',colon:':',ast:'∗',star:'⋆',otimes:'⊗',oplus:'⊕',perp:'⊥',parallel:'∥',angle:'∠',lbrace:'{',rbrace:'}',lfloor:'⌊',rfloor:'⌋',lceil:'⌈',rceil:'⌉',triangleq:'≜',therefore:'∴',bullet:'•',lbrack:'[',rbrack:']'};
const TEX_BUYUK = {sum:'∑',prod:'∏',int:'∫',iint:'∬',iiint:'∭',oint:'∮'}, TEX_AKSAN = {hat:'^',widehat:'^',dot:'˙',ddot:'¨',bar:'¯',overline:'¯',tilde:'~',widetilde:'~',vec:'→',underline:'_'};
const TEX_FONK = ['sin','cos','tan','cot','sec','csc','arcsin','arccos','arctan','sinh','cosh','tanh','log','ln','exp','min','max','det','lim','sup','inf','arg','dim','ker','rank','sgn'];
const TEX_BOSLUK = {',':'.17em',':':'.22em',';':'.28em',' ':'.25em','!':'0',quad:'1em',qquad:'2em',enspace:'.5em',thinspace:'.17em'};
function mm(t, ic, oz){ const e = document.createElementNS('http://www.w3.org/1998/Math/MathML', t); if (Array.isArray(ic)) e.append(...ic); else if (!yokMu(ic)) e.textContent = ic; Object.entries(oz || {}).forEach(([k, v]) => e.setAttribute(k, v)); return e; }
function texMathml(kaynak, blok){
  const T = kaynak.match(/\\[a-zA-Z]+\*?|\\[\s\S]|\d+(?:\.\d+)?|\s+|[\s\S]/g) || []; let i = 0;
  const atla = () => { while (i < T.length && /^\s+$/.test(T[i])) i++; };
  const ham = () => { atla(); if (T[i] !== '{'){ return T[i++] || ''; } let d = 0, s = ''; do { if (T[i] === '{' && d++ === 0){ i++; continue; } if (T[i] === '}' && --d === 0){ i++; break; } if (i >= T.length) throw 0; s += T[i++]; } while (true); return s; };
  const grup = () => { atla(); if (T[i] === '{'){ i++; const s = sira(['}']); i++; return mm('mrow', s); } const a = atom(); if (!a) throw 0; return a; };
  const ayrac = () => { atla(); const t = T[i++]; if (t === '.') return ''; const a = t && t[0] === '\\' ? (TEX_OP[t.slice(1)] || {'{':'{','}':'}','|':'‖'}[t.slice(1)]) : t; if (!a) throw 0; return a; };
  function ortam(ad){
    const satirlar = [[]]; if (ad === 'array') ham();
    while (true){ satirlar[satirlar.length - 1].push(mm('mtd', sira(['&', '\\\\', '\\end']))); const t = T[i++]; if (t === '&') continue; if (t === '\\\\'){ satirlar.push([]); continue; } if (t === '\\end'){ ham(); break; } throw 0; }
    const hiza = /align|split|gather/.test(ad), tb = mm('mtable', satirlar.map(s => mm('mtr', s)), hiza ? {displaystyle:'true'} : {});
    if (hiza) tb.querySelectorAll('mtr').forEach(s => Array.from(s.children).forEach((h, n) => { h.style.textAlign = n % 2 ? 'left' : 'right'; h.style.paddingInline = '1px'; }));
    if (ad === 'cases') tb.querySelectorAll('mtd').forEach(h => { h.style.textAlign = 'left'; });
    const a = {pmatrix:'()', bmatrix:'[]', vmatrix:'||', cases:'{ '}[ad]; if (!a && !hiza && !['matrix','array','smallmatrix','equation'].includes(ad.replace('*', ''))) throw 0;
    return a ? mm('mrow', [mm('mo', a[0], {stretchy:'true'}), tb].concat(a[1] === ' ' ? [] : [mm('mo', a[1], {stretchy:'true'})])) : tb;
  }
  function atom(){
    atla(); const t = T[i++]; if (t === undefined) return null;
    if (t === '{'){ const s = sira(['}']); i++; return mm('mrow', s); }
    if (/^\d/.test(t)) return mm('mn', t);
    if (t[0] !== '\\'){ if (/[&}^_]/.test(t)) throw 0; if (t === "'") return mm('mo', '′'); if (t === '~') return mm('mspace', null, {width:'.3em'}); return /\p{L}/u.test(t) ? mm('mi', t) : mm('mo', t === '-' ? '−' : t, /[()[\]|]/.test(t) ? {stretchy:'false'} : {}); }
    const k = t.slice(1);
    if (TEX_SIM[k]) return mm('mi', TEX_SIM[k], /^[A-Z]/.test(k) ? {mathvariant:'normal'} : {});
    if (TEX_OP[k]) return mm('mo', TEX_OP[k], /vert|Vert|mid|angle$/.test(k) ? {stretchy:'false'} : {});
    if (TEX_BUYUK[k]) return mm('mo', TEX_BUYUK[k], {largeop:'true'});
    if (TEX_FONK.includes(k)) return mm('mrow', [mm('mi', k), mm('mspace', null, {width:'.12em'})]);
    if (k in TEX_BOSLUK) return mm('mspace', null, {width: TEX_BOSLUK[k]});
    if ('%{}#&$_'.includes(k)) return mm('mo', k, {stretchy:'false'}); if (k === '|') return mm('mo', '‖', {stretchy:'false'});
    if (/^[dtc]?frac$/.test(k)) return mm('mfrac', [grup(), grup()]);
    if (k === 'sqrt'){ atla(); if (T[i] === '['){ i++; const n = mm('mrow', sira([']'])); i++; return mm('mroot', [grup(), n]); } return mm('msqrt', [grup()]); }
    if (/^(text|mathrm|textrm|textbf|textit|operatorname\*?|mathsf|mathtt|mbox)$/.test(k)) return mm('mtext', ham().replace(/\\([,; ])/g, ' ').replace(/\\([_%&])/g, '$1'));
    if (/^(mathbf|boldsymbol|bm)$/.test(k)){ const g = grup(); g.style.fontWeight = '700'; return g; }
    if (/^(mathcal|mathbb|mathit|mathfrak|displaystyle|textstyle|limits|nolimits|big[lr]?|Big[lr]?|bigg[lr]?|Bigg[lr]?)$/.test(k)) return mm('mrow', []);
    if (TEX_AKSAN[k]) return mm(k === 'underline' ? 'munder' : 'mover', [grup(), mm('mo', TEX_AKSAN[k], {stretchy: /^(over|wide|under)/.test(k) ? 'true' : 'false'})], {accent:'true'});
    if (k === 'underbrace' || k === 'overbrace') return mm(k === 'underbrace' ? 'munder' : 'mover', [grup(), mm('mo', k === 'underbrace' ? '⏟' : '⏞', {stretchy:'true'})]);
    if (k === 'left'){ const a = ayrac(), s = sira(['\\right']); i++; const b = ayrac(); return mm('mrow', [mm('mo', a, {stretchy:'true', fence:'true'}), ...s, mm('mo', b, {stretchy:'true', fence:'true'})]); }
    if (k === 'middle') return mm('mo', ayrac(), {stretchy:'true'});
    if (k === 'boxed') return grup(); if (k === 'tag') return mm('mtext', '\u2003(' + ham() + ')'); if (k === 'begin') return ortam(ham());
    throw 0;
  }
  function sira(son){
    const l = [];
    while (true){ atla(); if (i >= T.length){ if (son) throw 0; return l; } if (son && son.includes(T[i])) return l; if (T[i] === '\\\\' ){ i++; l.push(mm('mspace', null, {linebreak:'newline'})); continue; }
      const kom = T[i], a = (T[i] === '^' || T[i] === '_') ? mm('mrow', []) : atom(); let alt = null, ust = null; atla();
      while (T[i] === '^' || T[i] === '_' || (T[i] === "'" && !ust)){ const im = T[i]; if (im === "'"){ let u = ''; while (T[i] === "'"){ u += '′'; i++; } ust = mm('mo', u); } else { i++; if (im === '^') ust = ust ? mm('mrow', [ust, grup()]) : grup(); else alt = grup(); } atla(); }
      const sinir = blok && /^\\(sum|prod|lim|max|min|sup|inf|underbrace|overbrace)$/.test(kom), o = sinir ? ['munder', 'mover', 'munderover'] : ['msub', 'msup', 'msubsup'];
      l.push(alt && ust ? mm(o[2], [a, alt, ust]) : alt ? mm(o[0], [a, alt]) : ust ? mm(o[1], [a, ust]) : a); }
  }
  try { return mm('math', [mm('mrow', sira(null))], blok ? {display:'block'} : {}); } catch(e){ return null; }
}

// Cevap biçimi: başlık, liste, tablo, kalın, formül, atıf. innerHTML kullanılmaz (cevaptaki HTML çalışmaz).
function cevapCiz(kutu, metin){
  kutu.textContent = ''; const F = [];
  metin = metin.replace(/\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)|\$([^$\n]+?)\$/g, (h, a, b, c, d) => { F.push([(a || b || c || d).trim(), !!(a || b)]); return '\u0001' + (F.length - 1) + '\u0001'; });
  const formul = (n) => { const [t, blok] = F[n], m = texMathml(t, blok) || el('code', '', t); if (!blok) return m; const d = el('div', 'denk'); d.appendChild(m); return d; };
  const satirIci = (e, s) => { s.split(/(\*\*.+?\*\*|`[^`]+`|\u0001\d+\u0001|\[[KG]\d+(?:\s*[,;]\s*[KG]?\d+)*\])/).forEach(p => {
    if (!p) return; let m;
    if (/^\*\*.+\*\*$/.test(p)){ const b = el('strong'); satirIci(b, p.slice(2, -2)); e.appendChild(b); }
    else if (/^`.+`$/.test(p)) e.appendChild(el('code', '', p.slice(1, -1)));
    else if ((m = p.match(/^\u0001(\d+)\u0001$/))) e.appendChild(formul(+m[1]));
    else if (/^\[[KG]\d/.test(p)) p.slice(1, -1).split(/\s*[,;]\s*/).forEach(a => { const kart = a[0] === 'G', b = el(kart ? 'span' : 'button', 'atif' + (kart ? ' kart-atif' : ''), a); if (kart) b.title = 'Bilgi kartı'; else { b.setAttribute('aria-label', 'Kaynak ' + a.replace('K', '')); b.onclick = () => kaynakVurgula(a); } e.appendChild(b); });
    else e.appendChild(document.createTextNode(p.replace(/(^|\s)\*([^*\s][^*]*)\*(?=\W|$)/g, '$1$2')));
  }); };
  const S = metin.split('\n'); let liste = null, par = null;
  for (let i = 0; i < S.length; i++){
    const s = S[i].trim(); let m;
    if (!s){ par = null; continue; }
    if (/^\|.*\|$/.test(s) && /^\|[\s:|-]+\|$/.test((S[i + 1] || '').trim())){
      const t = el('table'), h = (x) => x.trim().slice(1, -1).split('|'); const sat = (x, tur) => { const r = el('tr'); h(x).forEach(v => { const c = el(tur); satirIci(c, v.trim()); r.appendChild(c); }); t.appendChild(r); };
      sat(s, 'th'); i += 2; while (i < S.length && /^\|.*\|$/.test(S[i].trim())) sat(S[i++], 'td'); i--; kutu.appendChild(t); liste = par = null; continue; }
    if ((m = s.match(/^#{1,6}\s+(.*)$/))){ const b = el('h3'); satirIci(b, m[1]); kutu.appendChild(b); liste = par = null; }
    else if (/^(-{3,}|\*{3,})$/.test(s)){ liste = par = null; }
    else if ((m = s.match(/^(?:[-*•]|(\d+)[.)])\s+(.*)$/))){ const tur = m[1] ? 'ol' : 'ul'; if (!liste || liste.localName !== tur){ liste = el(tur); if (m[1]) liste.start = +m[1]; kutu.appendChild(liste); } par = el('li'); satirIci(par, m[2]); liste.appendChild(par); }
    else if (par){ par.appendChild(document.createTextNode(' ')); satirIci(par, s); }
    else { liste = null; par = el('p'); satirIci(par, s); kutu.appendChild(par); }
  }
}
function kaynakVurgula(ad){ document.querySelectorAll('.kaynak').forEach(k => k.classList.toggle('vurgu', k.dataset.k === ad)); const k = document.querySelector('.kaynak[data-k="' + ad + '"]'); if (k) k.scrollIntoView({block:'nearest', behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth'}); }
function kaynakCiz(kaynaklar, not, eserler){
  const kutu = $('cevapKaynak'); kutu.textContent = '';
  (kaynaklar || []).forEach((s, i) => { const m = String(s).match(/^(.*?)(?: s\.(\d+)-(\d+))?(?: \(rr=([\d.]+)\))?$/), e = (eserler || {})[m[1]], x = el('div', 'kaynak'), a = el('div'); x.dataset.k = 'K' + (i + 1); x.title = s;
    a.append(el('b', '', (e && e.baslik) || slugAd(m[1])), el('span', 'soluk', [e && e.yazar, m[2] && ('s. ' + (m[2] === m[3] ? m[2] : m[2] + '–' + m[3]))].filter(Boolean).join(' · '))); x.append(hex('K' + (i + 1)), a); kutu.appendChild(x); });
  if (!(kaynaklar || []).length && not) kutu.appendChild(el('p', 'soluk kucuk', not));
}

// ---- soru ----
const soruBoy = () => { const t = $('soru'); t.style.height = 'auto'; t.style.height = t.scrollHeight + 'px'; };
// Uzun ya da maddeli metin tek soru değildir: adımlara bölünüp toplama kuyruğuna girer.
const topluMu = (m) => { const l = m.split('\n').filter(x => x.trim()); return m.length > 700 || l.length >= 3 || l.filter(x => /^\s*(?:[-*•]|\(?\d{1,3}[.)]|#{1,6})\s+\S/.test(x)).length >= 2; };
function topluIpucu(){ const m = $('soru').value.trim(), t = topluMu(m); $('btnTekSoru').hidden = !t || m.length > 2000; $('btnSor').title = t ? 'Adımlara böl (Enter)' : 'Sor (Enter)'; }
async function soruSor(tek){
  const soru = $('soru').value.trim(); if (!soru || soruyor) return;
  if (tek !== true && topluMu(soru)) return adimlaSor(soru);
  $('toplu').hidden = true; tpNo++;
  const b = $('btnSor'), t0 = Date.now(), sn = () => Math.round((Date.now() - t0) / 1000), h = $('hazirlik');
  soruAyir(soru); $('s-sor').classList.remove('bos-hal');
  soruyor = b.disabled = true; h.classList.add('ariyor'); $('servisNokta').className = 'nokta is'; $('cevapDuzen').hidden = true; $('cevapUyari').textContent = '';
  const yaz = () => { const sv = ((sonVeri || {}).servis || {}).durum; $('soruDurum').textContent = (sv === 'kapali' || sv === 'yukleniyor' ? 'Modeller açılıyor' : 'Kaynaklar okunuyor') + ' · ' + sn() + ' sn'; }; yaz();
  const say = setInterval(yaz, 500), uyar = (m, hata) => { if (!m) return; const u = el('div', 'uyari' + (hata ? ' hata' : '')); u.append(ikon('uyari'), el('span', '', m)); $('cevapUyari').appendChild(u); };
  let son = '';
  try {
    const r = await fetch('/api/sor', {method:'POST', headers: apiBaslik({'Content-Type':'application/json'}), body: JSON.stringify({soru})}), j = await r.json();
    if (!r.ok) throw new Error(j.hata || ('HTTP ' + r.status));
    const s = j.sonuc || {}; $('cevapSoru').textContent = soru; $('cevapKorpus').textContent = j.korpus || '';
    if (s.hata) uyar('Cevap alınamadı: ' + s.hata, true); else if (s.ret) uyar('Kitaplıkta yeterli kaynak bulunamadı'); uyar(s.uyari);
    cevapCiz($('cevap'), s.text || ''); kaynakCiz(s.sources, s.sources_note, j.eserler); h.title = s.etiket || ''; son = sn() + ' saniyede cevaplandı';
  } catch(e){ $('cevapKorpus').textContent = ''; $('cevapSoru').textContent = soru; $('cevap').textContent = ''; kaynakCiz([]); uyar('Cevap alınamadı: ' + e.message, true); }
  finally { clearInterval(say); soruyor = b.disabled = false; h.classList.remove('ariyor'); h.dataset.sabit = '1'; $('soruDurum').textContent = son; $('s-sor').classList.remove('bos-hal'); $('cevapDuzen').hidden = false; yenile(); }
}
$('btnSor').onclick = () => soruSor(); $('btnTekSoru').onclick = () => soruSor(true);
$('soru').addEventListener('input', () => { soruBoy(); topluIpucu(); });

// ---- toplu metin → adım listesi (düzenlenir, sonra kuyruk başlar) ----
let tp = null, tpNo = 0;
function tpCiz(){
  const l = $('tpListe'); l.textContent = ''; if (!tp) return;
  tp.adimlar.forEach((a, i) => {
    const li = el('li'), ad = el('input', 'tp-ad'), db = el('div', 'tp-dugme'), alt = el('div', 'tp-alt'), ay = el('details'), m = el('textarea', 'tp-metin');
    ad.value = a.baslik; ad.maxLength = 220; ad.setAttribute('aria-label', (i + 1) + '. adımın başlığı'); ad.oninput = () => { a.baslik = ad.value; };
    const git = (n) => { const x = tp.adimlar.splice(i, 1)[0]; tp.adimlar.splice(n, 0, x); tpCiz(); };
    const kucuk = (yazi, ipucu, fn, kapali) => { const b = el('button', 'cip-sil', yazi); b.type = 'button'; b.title = ipucu; b.setAttribute('aria-label', ipucu + ': ' + a.baslik); b.disabled = !!kapali; b.onclick = fn; db.appendChild(b); };
    kucuk('↑', 'Yukarı taşı', () => git(i - 1), !i); kucuk('↓', 'Aşağı taşı', () => git(i + 1), i === tp.adimlar.length - 1); kucuk('×', 'Adımı sil', () => { tp.adimlar.splice(i, 1); tpCiz(); });
    if ((a.terimler || []).length){ const c = el('div', 'cipler'); a.terimler.forEach(t => c.appendChild(el('span', 'cip', t))); alt.appendChild(c); }
    m.value = a.metin; m.rows = 4; m.maxLength = 2800; m.setAttribute('aria-label', (i + 1) + '. adımın metni'); m.oninput = () => { a.metin = m.value; };
    ay.append(el('summary', '', 'Metin'), m); alt.appendChild(ay); li.append(hex(String(i + 1)), ad, db, alt); l.appendChild(li);
  });
  const kel = tp.adimlar.reduce((t, a) => t + (a.terimler || []).length, 0), tek = (tp.terim || {}).tekrar;
  $('tpDurum').textContent = bicim(tp.adimlar.length) + ' adım · ' + bicim(kel) + ' anahtar kelime' + (tek ? ' · ' + tek + ' tekrar birleşecek' : ''); $('tpBasla').disabled = !tp.adimlar.length;
}
async function adimlaSor(metin){
  const no = ++tpNo; ayNo++; tp = null; $('ayrim').hidden = $('cevapDuzen').hidden = true; $('toplu').hidden = false; $('s-sor').classList.remove('bos-hal');
  $('tpListe').textContent = ''; $('tpAd').value = ''; $('tpBasla').disabled = $('tpEkle').disabled = true; $('tpDurum').textContent = 'Adımlara bölünüyor';
  let p; try { p = (await postJson('/api/adimla', {metin})).plan; } catch(e){ if (no === tpNo) $('tpDurum').textContent = 'Bölünemedi: ' + e.message; return; }
  if (no !== tpNo) return;
  tp = p; $('tpAd').value = p.baslik; $('tpHedef').value = 'yeni'; $('tpEkle').disabled = false; tpCiz();
}
$('tpEkle').onclick = () => { if (!tp) return; tp.adimlar.push({baslik:'', metin:'', terimler:[]}); tpCiz(); $('tpListe').lastElementChild.querySelector('.tp-ad').focus(); };
$('tpBasla').onclick = async () => {
  if (!tp) return; const b = $('tpBasla'); b.disabled = true;
  try {
    const j = await postJson('/api/toplama', {islem:'toplu_baslat', baslik: $('tpAd').value.trim() || tp.baslik, baglam: tp.baglam, hedef: $('tpHedef').value, adimlar: tp.adimlar.map(a => ({baslik: a.baslik, metin: a.metin}))});
    tp = null; $('toplu').hidden = true; $('soru').value = ''; soruBoy(); topluIpucu(); toplamaCiz(j.toplama, tSunucuOtonom); location.hash = j.sirada ? '#collecting/sira' : '#collecting';
  } catch(e){ $('tpDurum').textContent = 'Başlatılamadı: ' + e.message; b.disabled = false; }
};
$('soru').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing){ e.preventDefault(); soruSor(); } });

// ---- Collecting (iş: scripts/toplama.py; alanlar: docs/panel.md) ----
const T_ADIMLAR = [['kapsam','Kapsam','hedef'],['arama','Arama','ara'],['eleme','Eleme','suz'],['indirme','İndirme','indir'],['dogrulama','Doğrulama','kalkan'],['teslim','Kitaplığa','kitap']];
const T_ADIM_DURUM = {bekliyor:['Bekliyor','bekle',''], suruyor:['Sürüyor','bekle','is'], bitti:['Bitti','tamam','ok'], hata:['Hata','uyari','hata']};
const T_DURUM = {aday:['Uygun','hedef',''], indiriliyor:['İndiriliyor','indir','is'], kontrol:['Kontrol gerekli','uyari','is'], teslim:['Eklendi','tamam','ok'], elle:['İnmedi','uyari','hata'], elendi:['Elendi','suz','']};
const O_ASAMA_AD = {grind:'Grind', pack:'Pack', korpus:'Korpus'};
const T_OTONOM_ADIM = [['grind', 'Grind'], ['pack', 'Pack'], ['korpus', 'Korpus']];
// Aşama kodu: ✓ bitti · ✗ hata · ! kısmi · … sürüyor · – bekliyor/atlandı/çalışmadı
const T_OTONOM_KOD = (d) => ['bitti', 'ok', 'tamam', 'basarili', 'başarılı'].includes(d) ? '✓' : ['hata', 'fail', 'failed', 'basarisiz', 'başarısız'].includes(d) ? '✗' : d === 'kismi' ? '!' : (d && d !== 'bekliyor' && d !== 'atlandi') ? '…' : '–';
let tVeri = {}, tSecili = '', tSec = new Set(), tSecIs = '', tSunucuOtonom = null;
const tRozet = (tablosu, d) => { const x = tablosu[d]; return x ? rozet(x[1], x[0], x[2]) : '—'; };
const tKirp = (m, n) => { m = String(m === null || m === undefined ? '' : m).replace(/\s+/g, ' ').trim(); return m.length > n ? m.slice(0, n - 1) + '…' : m; };
// Seçilebilir kayıt: durum aday/elle ya da uygun=true (backend: uygun = durum=="aday").
const tSecilebilir = (x) => !!x && (x.durum === 'aday' || x.durum === 'elle' || x.uygun === true);
async function postJson(yol, veri){ const r = await fetch(yol, {method:'POST', headers: apiBaslik({'Content-Type':'application/json'}), body: JSON.stringify(veri)}); let j = {}; try { j = await r.json(); } catch(e){} if (!r.ok) throw new Error(j.hata || ('HTTP ' + r.status)); return j; }
async function toplaKomut(veri){
  const h = $('tHata'); h.hidden = true;
  try { const j = await postJson('/api/toplama', veri); toplamaCiz(j.toplama, tSunucuOtonom); return j; }
  catch(e){ h.lastElementChild.textContent = e.message; h.hidden = false; return null; }
}
function dugme(metin, sinif, fn, ik){ const b = el('button', sinif || ''); if (ik) b.append(ikon(ik)); b.append(el('span', '', metin)); b.onclick = () => { b.disabled = true; Promise.resolve(fn()).finally(() => { b.disabled = false; }); }; return b; }
// Otonom görünümü: önce Collecting işinin otonom hattı (v.otonom); yoksa sunucu düzeyindeki otonom
// işleyici (sunucu_otonom); ikisi de yoksa kısa sağlık özeti (v.saglik).
function otonomSatir(ikonAd, baslik, parca, not, hata){
  const sat = el('div', 'otonom-sat'); sat.append(ikon(ikonAd), el('b', '', baslik));
  if (parca) sat.append(el('span', '', parca));
  if (not) sat.append(el('span', hata ? 'hata-yazi' : 'soluk', not));
  return sat;
}
function otonomCiz(v, so){
  const k = $('tOtonom'), o = v && v.otonom, s = v && v.saglik; k.textContent = '';
  if (o && typeof o === 'object'){
    const adim = o.adimlar || {};
    const bas = {suruyor:'Otomatik işleme sürüyor', bitti:'Otomatik işleme tamamlandı', kismi:'Otomatik işleme kısmen tamamlandı', hata:'Otomatik işlemede hata'}[o.durum] || 'Otomatik işleme';
    const parca = T_OTONOM_ADIM.map(([a, ad]) => ad + ' ' + T_OTONOM_KOD((adim[a] || {}).durum)).join(' · ');
    let not = '', hata = false;
    if (o.durum === 'bitti') not = 'Kitaplığa otomatik işlendi';
    else if (o.durum === 'suruyor') not = 'Kitaplığa otomatik işleniyor';
    else if (o.durum === 'kismi') not = 'Kitaplığa kısmen işlendi; kalan adımlar için Kitaplık ve Sistem’e bakın';
    else if (o.durum === 'hata'){ const h = o.hata || ((T_OTONOM_ADIM.map(([a]) => adim[a] || {}).find(x => x.durum === 'hata') || {}).not) || ''; not = 'Hata' + (h ? ': ' + tKirp(h, 160) : ''); hata = true; }
    k.append(otonomSatir(o.durum === 'hata' ? 'uyari' : o.durum === 'bitti' ? 'tamam' : 'yenile', bas + ':', parca, not, hata));
    k.hidden = false; return;
  }
  if (so && typeof so === 'object'){
    const adim = so.adimlar || {}, d = so.aktif ? 'suruyor' : (so.son_durum || 'bekliyor'), calisiyor = d === 'suruyor';
    const bas = {suruyor:'Otomatik işleyici çalışıyor', bitti:'Otomatik işleyici: son işlem tamamlandı', kismi:'Otomatik işleyici: son işlem kısmen tamamlandı', hata:'Otomatik işleyicide hata', pasif:'Otomatik işleyici pasif', bekliyor:'Otomatik işleyici bekliyor'}[d] || 'Otomatik işleyici';
    const p = [];
    if (calisiyor) p.push('aşama: ' + (O_ASAMA_AD[so.asama] || so.asama || 'hazırlanıyor'));
    if (so.bekleyen > 0) p.push(so.bekleyen + ' öğe bekliyor');
    const sorgu = so.sorgu || (so.son_tur && so.son_tur.sorgu) || '';
    if (sorgu) p.push('sorgu: ' + tKirp(sorgu, 60));
    const parca = (so.son_tur || calisiyor) ? T_OTONOM_ADIM.map(([a, ad]) => ad + ' ' + (calisiyor && so.asama === a && !((adim[a] || {}).durum) ? '…' : T_OTONOM_KOD((adim[a] || {}).durum))).join(' · ') : '';
    let not = '', hata = false;
    if (d === 'hata'){ const h = so.son_hata || ((T_OTONOM_ADIM.map(([a]) => adim[a] || {}).find(x => x.durum === 'hata') || {}).not) || ''; const sn = Math.round(Number(so.bekleme_sn) || 0); not = 'Hata' + (h ? ': ' + tKirp(h, 120) : '') + (sn ? ' (yeniden deneme ' + sn + ' sn sonra)' : ''); hata = true; }
    else if (d === 'pasif') not = tKirp(so.son_hata || 'başka bir otonom işleyici çalışıyor', 120);
    else if (calisiyor && (((so.son_tur || {}).adimlar || {}).korpus || {}).durum === 'hata'){ not = 'Son paket üretilemedi, tur sonunda yeniden denenecek'; hata = true; }
    else if (!calisiyor && so.bekleyen > 0) not = so.grinder_calisiyor ? 'öğütücü çalışıyor, bitince sürecek' : 'otomatik başlatacak';
    else if (d === 'bekliyor' && !so.son_tur) not = 'bekleyen dosya yok';
    k.append(otonomSatir(d === 'hata' ? 'uyari' : d === 'pasif' ? 'bekle' : 'yenile', bas + ':', [p.join(' · '), parca].filter(Boolean).join(' — '), not, hata));
    k.hidden = false; return;
  }
  if (s && typeof s === 'object'){
    const p = [];
    if (!yokMu(s.disk_bos_gb)) p.push('disk ' + bicim(s.disk_bos_gb) + ' GB boş');
    if (s.llm_harici === true) p.push('LLM harici/gateway'); else if (s.llm_harici === false) p.push('LLM yerel');
    if (s.inbox_yazilabilir === false) p.push('inbox yazılamıyor');
    if (!p.length){ k.hidden = true; return; }
    const sat = otonomSatir('sistem', 'Sağlık:', p.join(' · '), '', false);
    let ipucu = ''; if (s.zaman) ipucu = 'Son ölçüm: ' + s.zaman; if (typeof s.son_otonom === 'string' && s.son_otonom) ipucu += (ipucu ? ' · ' : '') + 'Son otomatik işleme: ' + s.son_otonom;
    if (ipucu) sat.title = ipucu;
    k.appendChild(sat); k.hidden = false; return;
  }
  k.hidden = true;
}
function toplamaCiz(gelen, sunucuOtonom){
  const v = gelen || {}, so = sunucuOtonom || null;
  if (!degisti('toplama', [v, so])) return;
  tVeri = v; tSunucuOtonom = so; const a = v.aktif, hepsi = v.bulunanlar || [];
  // eleme bitince (a.durum !== 'suruyor') tüm uygun eserler (uygun===true ya da durum==='aday') seçili gelir;
  // aynı iş içindeki sonraki yenilemelerde kullanıcının seçimi korunur (tSecIs === a.id).
  if (a && a.durum !== 'suruyor' && hepsi.length && tSecIs !== a.id){ tSecIs = a.id; tSec = new Set(hepsi.filter(x => x.uygun === true || x.durum === 'aday').map(x => x.id)); tSecili = ''; }
  const p = v.plan; $('tKelSekme').hidden = !p; $('tCsv').hidden = !(p && p.liste);
  if ((p ? p.id : '') !== tPlanId){ tPlanId = p ? p.id : ''; tL = {adim:'', terim:'', terimAd:'', sayfa:1}; tKs = 1; tSayfa = tKel = null; tSec = new Set(); tSecili = ''; if (!p && location.hash === '#collecting/kelimeler') location.hash = '#collecting'; }
  otonomCiz(v, so); planCiz();
  aktifCiz();
  const liste = (id, ik, yok, bas, sat) => { const e = $(id); e.textContent = ''; if (sat.length) tablo(e, bas, sat); else e.appendChild(bos(ik, yok)); };
  liste('alt-sira', 'bekle', 'Sırada araştırma yok', ['', 'Araştırma', 'Konular', ''], (v.sira || []).map((x, i) => [String(i + 1), x.konu, (x.alt || []).join(', '), dugme('Çıkar', '', () => toplaKomut({islem:'cikar', id: x.id}))]));
  liste('alt-yontemler', 'topla', 'Kaynak yok', ['Kaynak', 'İçerik', 'Durum', 'Sonuç'], (v.yontemler || []).map(x => [x.ad, x.aciklama, tRozet(T_ADIM_DURUM, x.durum), bicim(x.bulunan)]));
  liste('alt-olaylar', 'bekle', 'Olay yok', ['Saat', 'Olay'], (v.gunluk || []).map(x => [x.zaman, x.metin]));
  if (p){ planListe(); planKelime(); } else bulunanCiz();
}
// Toplu araştırma: eserler ve anahtar kelimeler sunucudan sayfa sayfa gelir (binlerce kayıt durum yanıtına konmaz)
let tL = {adim:'', terim:'', terimAd:'', sayfa:1}, tKs = 1, tSayfa = null, tKel = null, tLNo = 0, tKNo = 0, tPlanId = '';
async function getJson(yol, sor){ const r = await fetch(yol + '?' + new URLSearchParams(sor), {cache:'no-store', headers: apiBaslik()}); const j = await r.json(); if (!r.ok) throw new Error(j.hata || ('HTTP ' + r.status)); return j; }
async function planListe(){
  if (!tVeri.plan) return; const no = ++tLNo; let s = null;
  try { s = await getJson('/api/toplama/eserler', {durum: tSecili, adim: tL.adim, terim: tL.terim, ara: $('tAra').value.trim(), sayfa: tL.sayfa}); } catch(e){}
  if (no !== tLNo) return; tSayfa = s;
  if (s && !s.kayitlar.length && tL.sayfa > 1){ tL.sayfa = 1; return planListe(); }
  bulunanCiz();
}
function sayfala(kutu, s, git){
  const k = $(kutu), son = s ? Math.max(1, Math.ceil(s.toplam / s.boy)) : 1; k.textContent = ''; if (son < 2) return;
  const b = (yazi, ad, n, kapali) => { const x = dugme(yazi, '', () => git(n)); x.setAttribute('aria-label', ad); x.disabled = kapali; return x; };
  k.append(b('‹', 'Önceki sayfa', s.sayfa - 1, s.sayfa < 2), el('span', 'soluk', bicim(s.sayfa) + ' / ' + bicim(son)), b('›', 'Sonraki sayfa', s.sayfa + 1, s.sayfa >= son));
}
function planSuz(ek){ Object.assign(tL, {sayfa:1}, ek); tSecili = ''; planCiz(); if (location.hash !== '#collecting') location.hash = '#collecting'; return planListe(); }
async function planKelime(){
  if (!tVeri.plan || $('alt-kelimeler').hidden || $('s-collecting').hidden) return; const no = ++tKNo; let s = null;
  try { s = await getJson('/api/toplama/terimler', {ara: $('kAra').value.trim(), adim: tL.adim, sayfa: tKs}); } catch(e){}
  if (no !== tKNo) return; if (JSON.stringify(s) === JSON.stringify(tKel) && $('tKelime').childElementCount) return; tKel = s;
  const k = $('tKelime'), acik = new Set([...k.querySelectorAll('details[open]')].map(d => d.dataset.no)); k.textContent = '';
  if (!s || !s.kayitlar.length){ k.appendChild(bos('hedef', $('kAra').value.trim() ? 'Eşleşen kelime yok' : 'Anahtar kelimeler hazırlanıyor')); sayfala('kSayfala', null); return; }
  const sira = {}; tVeri.plan.adimlar.forEach((a, i) => { sira[a.id] = i + 1; });
  const not = (x) => ({ham:'Sırada', atla:'Araştırma konusu değil, aranmadı', hata:'Genişletilemedi', basit:'Yazıldığı gibi arandı', tekrar: (sira[x.asil_adim] || '') + '. adımda da var, bir kez arandı'})[x.durum] || '';
  tablo(k, ['Adım', 'Anahtar kelime', 'Genişletme', 'Sorgular', 'Eser'], s.kayitlar.map(x => {
    const t = el('div'), g = el('span', 'kucuk', [x.en].concat(x.es).filter((y, i, l) => y && y.toLowerCase() !== x.terim.toLowerCase() && l.indexOf(y) === i).join(', ')); t.append(el('b', '', x.terim)); if (not(x)) t.append(el('span', 'alt-yazi', not(x)));
    let q = ''; if (x.sorgular.length){ q = el('details', 'kel-sorgu'); q.dataset.no = x.adim + '-' + x.no; q.open = acik.has(q.dataset.no); const u = el('ul'); x.sorgular.forEach(y => u.appendChild(el('li', '', y))); q.append(el('summary', '', x.sorgular.length + ' sorgu'), u); }
    let n = '0'; if (x.bulunan){ n = el('button', 'kel-say', bicim(x.bulunan)); n.setAttribute('aria-label', x.terim + ': bulunan ' + x.bulunan + ' eseri göster'); n.onclick = () => planSuz({adim:'', terim: x.no, terimAd: x.terim}); }
    return [String(sira[x.adim] || ''), t, g, q, n]; }));
  sayfala('kSayfala', s, (n) => { tKs = n; return planKelime(); });
}
let kBekle = 0; $('kAra').oninput = () => { clearTimeout(kBekle); kBekle = setTimeout(() => { tKs = 1; planKelime(); }, 250); };
$('tCsv').onclick = async () => {
  const b = $('tCsv'); b.disabled = true;
  try { const r = await fetch('/api/toplama/liste.csv', {cache:'no-store', headers: apiBaslik()}); if (!r.ok) throw new Error('HTTP ' + r.status);
    const u = URL.createObjectURL(await r.blob()), a = el('a'); a.href = u; a.download = (tVeri.plan ? tVeri.plan.baslik : 'liste').replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '') + '.csv'; a.click(); setTimeout(() => URL.revokeObjectURL(u), 10000); }
  catch(e){ const h = $('tHata'); h.lastElementChild.textContent = 'Liste indirilemedi: ' + e.message; h.hidden = false; }
  b.disabled = false;
};
function planCiz(){
  const p = tVeri.plan, k = $('tPlan'), eski = k.querySelector('.tp-kuyruk'), kay = eski ? eski.scrollTop : 0; k.textContent = ''; k.hidden = !p; if (!p) return;
  const biten = p.adimlar.filter(a => a.durum === 'bitti').length, tarandi = p.adimlar.filter(a => a.durum === 'tarandi').length, kalan = (p.durum === 'durdu' || p.eksik || p.adimlar.some(a => a.durum !== 'bitti')), top = p.adimlar.length, bas = el('div', 'baslik'), sol = el('div'), c = el('div', 'tp-cubuk'), d = el('span'), ol = el('ol', 'tp-liste tp-kuyruk');
  bas.style.margin = '0'; sol.append(el('h1', '', p.baslik), el('span', 'soluk', (p.asama === 'tarama' ? tarandi + ' / ' + top + ' adım tarandı' : biten + ' / ' + top + ' adım') + ' · ' + bicim(p.liste || 0) + ' eser bulundu · ' + bicim((p.sayilar || {}).teslim || 0) + ' eklendi' + (p.durum === 'durdu' ? (p.otomatik ? ' · Durdu, birazdan kendiliğinden sürecek' : ' · Durdu') : ''))); bas.appendChild(sol);
  if (p.durum !== 'suruyor' && kalan) bas.appendChild(dugme(p.durum === 'durdu' ? 'Devam et' : p.eksik ? 'Eksik aramaları tamamla' : 'Hatalıları yeniden dene', 'ana', () => toplaKomut({islem:'toplu_devam'}), 'yenile'));
  d.style.width = (top ? 100 * (biten + tarandi / 2) / top : 0) + '%'; c.appendChild(d);
  p.adimlar.forEach((a, i) => {
    const li = el('li', a.durum), o = el('div'), sil = el('div');
    const b = el('button', 'tp-sec', a.baslik), sec = tL.adim === a.id; b.type = 'button'; b.setAttribute('aria-pressed', String(sec)); b.onclick = () => planSuz({adim: sec ? '' : a.id, terim:'', terimAd:''}); if (sec) li.dataset.sec = '1';
    o.append(b, el('div', 'soluk', [a.terim_sayisi && a.terim_sayisi + ' kelime', a.sorgu_sayisi && bicim(a.sorgu_sayisi) + ' sorgu', a.bulunan && bicim(a.bulunan) + ' eser', a.eklenen && bicim(a.eklenen) + ' eklendi', a.not].filter(Boolean).join(' · ')));
    if (a.durum === 'bekliyor' || a.durum === 'hata') sil.appendChild(dugme('Çıkar', '', () => toplaKomut({islem:'toplu_cikar', id: a.id})));
    li.append(hex(a.durum === 'bitti' ? ikon('tamam') : a.durum === 'hata' ? ikon('uyari') : String(i + 1)), o, sil); ol.appendChild(li);
  });
  k.append(bas, c, ol); ol.scrollTop = kay;
}
function aktifCiz(){
  const a = tVeri.aktif, hepsi = tVeri.bulunanlar || [], kutu = $('tArastirma'), bas = el('div', 'baslik'), sol = el('div'), dg = el('div', 'dugmeler'); kutu.textContent = ''; bas.style.margin = '0';
  const suruyor = a && a.durum === 'suruyor', ad = {suruyor:'Sürüyor', onay:'İndirmek için onayınızı bekliyor', bitti:'Bitti', durdu:'Durdu'};
  const pk = a && ((sonVeri || {}).petekler || []).find(p => p.slug === a.petek), nereye = !a ? '' : a.petek ? ' · Korpus: ' + (pk ? pk.baslik : a.petek) : a.hedef === 'yeni' ? ' · Yeni korpus açılacak' : '';
  sol.append(el('h1', '', a ? a.konu : 'Araştırma yok'), el('span', 'soluk', a ? (ad[a.durum] || '') + nereye : 'Bir soru sorun, konularını burada toplayın'));
  if (!a) dg.append(dugme('Soru sor', 'ana', () => { location.hash = '#sor'; $('soru').focus(); }, 'sor'));
  else if (suruyor) dg.append(dugme('Durdur', '', () => toplaKomut({islem:'durdur'})));
  else {
    const secili = hepsi.filter(x => tSec.has(x.id) && tSecilebilir(x)), n = secili.length;
    dg.append(dugme((tVeri.sira || []).length ? 'Sıradakine geç' : 'Kapat', '', () => { const p = tVeri.plan, n = p && p.durum === 'durdu' ? p.adimlar.filter(x => x.durum !== 'bitti').length : 0; if (n && !confirm('Kalan ' + n + ' adım kuyruktan silinecek. Kapatılsın mı?')) return; return toplaKomut({islem:'kapat'}); }));
    const pl = tVeri.plan, bekleyen = pl && pl.durum === 'bitti' ? ((pl.sayilar || {}).aday || 0) + ((pl.sayilar || {}).elle || 0) : 0;
    if (pl && tSec.size) dg.append(dugme('Seçilenleri indir · ' + bicim(tSec.size), 'ana', () => { const l = [...tSec]; tSec = new Set(); return toplaKomut({islem:'indir', idler: l}); }, 'indir'));
    else if (bekleyen) dg.append(dugme('Kalanları indir · ' + bicim(bekleyen), 'ana', () => toplaKomut({islem:'indir', idler: 'tumu'}), 'indir'));
    else if (n) dg.append(dugme('İndir · ' + n, 'ana', () => toplaKomut({islem:'indir', idler: secili.map(x => x.id)}), 'indir'));
    else if (hepsi.some(x => x.durum === 'teslim') || (pl && (pl.sayilar || {}).teslim)) dg.append(dugme('Kitaplığa git', 'ana', () => { location.hash = '#kitaplik'; }, 'kitap'));
  }
  bas.append(sol, dg); const ol = el('ol', 'adimlar'); let suren = '';
  T_ADIMLAR.forEach(([k, ad, ik]) => { const x = ((a || {}).adimlar || {})[k] || {}, d = T_ADIM_DURUM[x.durum] ? x.durum : 'bekliyor', li = el('li', d); if (d === 'suruyor' && !suren) suren = ad;
    li.append(hex(ikon(d === 'bitti' ? 'tamam' : d === 'hata' ? 'uyari' : ik)), el('b', '', ad), el('small', '', x.not || '')); if (a) li.title = T_ADIM_DURUM[d][0]; ol.appendChild(li); });
  kutu.append(bas, ol); const pl = tVeri.plan; $('nCollecting').textContent = suruyor && pl ? (['algilama', 'genisletme'].includes(pl.asama) ? 'kelimeler' : (pl.asama || 'adım') + ' ' + Math.min(pl.adimlar.length, pl.adimlar.filter(x => x.durum === 'bitti' || x.durum === 'hata' || (pl.asama === 'tarama' && x.durum === 'tarandi')).length + 1) + ' / ' + pl.adimlar.length) : suruyor ? suren.toLocaleLowerCase('tr-TR') : a && a.durum === 'onay' ? 'onay bekliyor' : '';
}
const tGorunen = () => tVeri.plan ? (tSayfa || {}).kayitlar || [] : tVeri.bulunanlar || [];
function tSecDugmeCiz(){
  const hepsi = tGorunen(), bosta = !!(tVeri.aktif && tVeri.aktif.durum !== 'suruyor'), secilebilir = hepsi.filter(tSecilebilir);
  $('tTumunuSec').disabled = !(bosta && secilebilir.length);
  $('tSecimiTemizle').disabled = !(bosta && (tVeri.plan ? tSec.size : secilebilir.some(x => tSec.has(x.id))));
}
function bulunanCiz(){
  const plan = tVeri.plan, hepsi = tGorunen(), kutu = $('tBulunan'), sz = $('tSuzgec'), bosta = !!(tVeri.aktif && tVeri.aktif.durum !== 'suruyor'); kutu.textContent = ''; sz.textContent = '';
  $('tSuzgecKutu').hidden = sz.hidden = !(plan ? tSayfa && plan.liste : hepsi.length); sayfala('tSayfala', plan ? tSayfa : null, (n) => { tL.sayfa = n; $('tSuzgecKutu').scrollIntoView({block:'nearest'}); return planListe(); });
  tSecDugmeCiz();
  if (plan && tSayfa){
    const s = tSayfa.sayilar, suzulu = tL.adim || tL.terim;
    [['', 'Tümü']].concat(Object.entries(T_DURUM).filter(([k]) => s[k]).map(([k, d]) => [k, d[0]])).forEach(([k, ad]) => {
      const b = el('button', '', ad + ' ' + bicim(k ? s[k] : Object.entries(s).reduce((t, [d, n]) => t + (['elendi', 'ham'].includes(d) ? 0 : n), 0)));
      b.setAttribute('aria-pressed', String(k === tSecili)); b.onclick = () => { tSecili = k; tL.sayfa = 1; return planListe(); }; sz.appendChild(b); });
    if (suzulu) sz.appendChild(dugme((tL.terim ? tL.terimAd : tKirp((plan.adimlar.find(a => a.id === tL.adim) || {}).baslik, 60)) + ' ×', '', () => planSuz({adim:'', terim:'', terimAd:''})));
    if (!hepsi.length){ kutu.appendChild(bos('ara', suzulu || tSecili || $('tAra').value.trim() ? 'Eşleşen kaynak yok' : bosta ? 'Henüz kaynak yok' : 'Aranıyor')); return; }
    kutu.appendChild(el('div')); satirCiz(kutu.lastElementChild, hepsi, bosta); return;
  }
  if (!hepsi.length){ kutu.appendChild(bos('ara', tVeri.aktif && !bosta ? 'Aranıyor' : 'Henüz kaynak yok')); return; }
  const say = (k) => hepsi.filter(x => x.durum === k).length; if (tSecili && !say(tSecili)) tSecili = '';
  [['', 'Tümü']].concat(Object.entries(T_DURUM).filter(([k]) => say(k)).map(([k, d]) => [k, d[0]])).forEach(([k, ad]) => {
    const b = el('button', '', ad + ' ' + bicim(k ? say(k) : hepsi.length));
    b.setAttribute('aria-pressed', String(k === tSecili)); b.onclick = () => { tSecili = k; bulunanCiz(); $('tSuzgec').querySelector('[aria-pressed="true"]').focus(); }; sz.appendChild(b); });
  const q = $('tAra').value.trim().toLocaleLowerCase('tr-TR'), l = hepsi.filter(x => (!tSecili || x.durum === tSecili) && [x.eser, x.yazar, x.site].join(' ').toLocaleLowerCase('tr-TR').includes(q));
  if (!l.length){ kutu.appendChild(bos('ara', 'Eşleşen kaynak yok')); return; }
  satirCiz(kutu, l, bosta);
}
function satirCiz(kutu, l, bosta){
  tablo(kutu, ['', 'Eser', 'Kaynak', 'Lisans', 'Durum'], l.map(x => {
    let sec = ''; if (tSecilebilir(x)){ sec = el('input'); sec.type = 'checkbox'; sec.checked = tSec.has(x.id); sec.disabled = !bosta; sec.setAttribute('aria-label', 'Seç: ' + x.eser); sec.onchange = () => { if (sec.checked) tSec.add(x.id); else tSec.delete(x.id); aktifCiz(); tSecDugmeCiz(); }; } else sec = el('span');
    const e = el('div'), guvenli = /^https:\/\//.test(x.sayfa_url || ''), ad = el(guvenli ? 'a' : 'b', '', x.eser); if (guvenli){ ad.href = x.sayfa_url; ad.target = '_blank'; ad.rel = 'noopener noreferrer'; } e.append(ad, el('span', 'alt-yazi', [x.yazar, x.yil].filter(Boolean).join(' · ')));
    const acik = x.kullanim === 'acik', li = el('span', 'lis'); li.append(ikon(acik ? 'acik' : 'kilit', acik ? 'acik' : ''), x.lisans); li.title = acik ? 'Paylaşılabilir' : 'Yalnız bu bilgisayarda aranır, cevaplarda kullanılmaz';
    const du = el('div'); du.append(tRozet(T_DURUM, x.durum)); if (x.not) du.append(el('span', 'alt-yazi', x.not)); if (x.durum === 'kontrol' && bosta) du.append(dugme('Yine de ekle', '', () => toplaKomut({islem:'al', id: x.id})));
    return [sec, e, el('span', 'lis', x.site), li, du]; }));
}
let aBekle = 0; $('tAra').oninput = () => { if (!tVeri.plan) return bulunanCiz(); clearTimeout(aBekle); aBekle = setTimeout(() => { tL.sayfa = 1; planListe(); }, 250); };
$('tTumunuSec').onclick = () => { const l = tGorunen().filter(tSecilebilir).map(x => x.id); tSec = new Set(tVeri.plan ? [...tSec, ...l] : l); aktifCiz(); bulunanCiz(); };
$('tSecimiTemizle').onclick = () => { tSec.clear(); aktifCiz(); bulunanCiz(); };

// ---- soru → anahtar kelimeler + araştırma konuları (düzenlenebilir; kullanıcı verisi textContent/el ile) ----
const AY_KELIME_EN_COK = 24, AY_KONU_EN_COK = 20;
let ayrim = null, ayNo = 0;
const ayKucuk = (s) => String(s).toLocaleLowerCase('tr-TR');
function aySayacCiz(){
  const kutu = $('aySayac');
  if (!ayrim){ kutu.textContent = ''; return; }
  const sec = ayrim.konular.filter(k => k.sec).length;
  kutu.textContent = ayrim.anahtar_kelimeler.length + ' anahtar kelime · ' + ayrim.konular.length + ' konu · ' + sec + ' seçili';
  $('btnTopla').disabled = !sec;
  const kelDolu = ayrim.anahtar_kelimeler.length >= AY_KELIME_EN_COK, konuDolu = ayrim.konular.length >= AY_KONU_EN_COK;
  $('ayKelimeGirdi').disabled = $('ayKelimeEkle').disabled = kelDolu;
  $('ayKonuAd').disabled = $('ayKonuSorgu').disabled = $('ayKonuEkle').disabled = konuDolu;
}
function ayKelimeCiz(){
  const kutu = $('ayKelime'); kutu.textContent = '';
  if (!ayrim) return;
  if (!ayrim.anahtar_kelimeler.length) kutu.appendChild(el('span', 'kucuk soluk', 'Anahtar kelime yok'));
  ayrim.anahtar_kelimeler.forEach((k, i) => {
    const c = el('span', 'cip ay-cip'); c.append(el('span', '', k));
    const x = el('button', 'cip-sil', '×'); x.type = 'button'; x.title = 'Kelimeyi sil'; x.setAttribute('aria-label', 'Kelimeyi sil: ' + k);
    x.onclick = () => { if (!ayrim) return; ayrim.anahtar_kelimeler.splice(i, 1); ayKelimeCiz(); $('ayKelimeGirdi').focus(); };
    c.appendChild(x); kutu.appendChild(c);
  });
  aySayacCiz();
}
function ayKonuCiz(){
  const kutu = $('ayKonu'); kutu.textContent = '';
  if (!ayrim) return;
  if (!ayrim.konular.length) kutu.appendChild(el('span', 'kucuk soluk', 'Araştırma konusu yok'));
  ayrim.konular.forEach((k, i) => {
    const c = el('span', 'konu-cip'), b = el('button', 'konu');
    c.dataset.sec = k.sec ? '1' : '0'; b.type = 'button'; b.append(ikon('tamam'), el('span', '', k.ad)); b.title = k.sorgu; b.setAttribute('aria-pressed', String(k.sec));
    b.onclick = () => { k.sec = !k.sec; b.setAttribute('aria-pressed', String(k.sec)); c.dataset.sec = k.sec ? '1' : '0'; aySayacCiz(); };
    const x = el('button', 'cip-sil', '×'); x.type = 'button'; x.title = 'Konuyu sil'; x.setAttribute('aria-label', 'Konuyu sil: ' + k.ad);
    x.onclick = () => { if (!ayrim) return; ayrim.konular.splice(i, 1); ayKonuCiz(); $('ayKonuAd').focus(); };
    c.append(b, x); kutu.appendChild(c);
  });
  aySayacCiz();
}
function ayKelimeEkleFn(){
  if (!ayrim) return; const g = $('ayKelimeGirdi'), k = g.value.trim();
  if (!k || ayrim.anahtar_kelimeler.length >= AY_KELIME_EN_COK || ayrim.anahtar_kelimeler.some(x => ayKucuk(x) === ayKucuk(k))){ g.focus(); return; }
  ayrim.anahtar_kelimeler.push(k); g.value = ''; ayKelimeCiz(); g.focus();
}
function ayKonuEkleFn(){
  if (!ayrim) return; const a = $('ayKonuAd'), s = $('ayKonuSorgu'), ad = a.value.trim(), sorgu = s.value.trim();
  if (!ad || !sorgu || ayrim.konular.length >= AY_KONU_EN_COK){ (ad ? s : a).focus(); return; }
  ayrim.konular.push({ad, sorgu, sec: true}); a.value = ''; s.value = ''; ayKonuCiz(); a.focus();
}
$('ayKelimeEkle').onclick = ayKelimeEkleFn;
$('ayKelimeGirdi').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing){ e.preventDefault(); ayKelimeEkleFn(); } });
$('ayKonuEkle').onclick = ayKonuEkleFn;
[$('ayKonuAd'), $('ayKonuSorgu')].forEach(g => g.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing){ e.preventDefault(); ayKonuEkleFn(); } }));
async function soruAyir(soru){
  const no = ++ayNo; ayrim = null; $('ayrim').hidden = false;
  $('ayKelime').textContent = ''; $('ayKonu').textContent = ''; $('aySayac').textContent = '';
  $('ayKelimeGirdi').value = ''; $('ayKonuAd').value = ''; $('ayKonuSorgu').value = '';
  ['ayKelimeGirdi', 'ayKelimeEkle', 'ayKonuAd', 'ayKonuSorgu', 'ayKonuEkle'].forEach(i => { $(i).disabled = true; });
  $('btnTopla').hidden = true; $('btnTopla').disabled = true; $('ayDurum').textContent = 'Konulara ayrılıyor';
  let a; try { a = (await postJson('/api/ayir', {soru})).ayrim; } catch(e){ if (no === ayNo) $('ayDurum').textContent = 'Konulara ayrılamadı: ' + e.message; return; }
  if (no !== ayNo) return;
  const kel = Array.isArray(a.anahtar_kelimeler) ? a.anahtar_kelimeler : [];
  const konular = Array.isArray(a.konular) ? a.konular : [];
  ayrim = {konu: a.konu || '', anahtar_kelimeler: kel.filter(k => typeof k === 'string' && k.trim()).map(k => k.trim()).slice(0, AY_KELIME_EN_COK),
    konular: konular.filter(k => k && k.ad).map(k => ({ad: String(k.ad), sorgu: String(k.sorgu || k.ad), sec: true})).slice(0, AY_KONU_EN_COK)};
  ayKelimeCiz(); ayKonuCiz(); $('ayAd').value = ayrim.konu; $('ayHedef').value = 'yeni'; hedefCiz();
  $('ayDurum').textContent = a.basit ? 'LLM bağlı değil, konular sorudan alındı' : ''; $('btnTopla').hidden = false; aySayacCiz();
}
$('btnTopla').onclick = async () => {
  if (!ayrim) return; const b = $('btnTopla'); b.disabled = true;
  const j = await toplaKomut({islem:'baslat', hedef: $('ayHedef').value, konu: ($('ayHedef').value === 'yeni' && $('ayAd').value.trim()) || ayrim.konu, konular: ayrim.konular.filter(k => k.sec).map(k => ({ad: k.ad, sorgu: k.sorgu})), anahtar_kelimeler: ayrim.anahtar_kelimeler.slice()});
  if (ayrim) aySayacCiz(); else b.disabled = false;
  location.hash = j && j.sirada ? '#collecting/sira' : '#collecting';
};

async function yenile(){
  let d;
  try { const r = await fetch('/api/durum', {cache:'no-store', headers: apiBaslik()}); d = await r.json(); if (!r.ok) throw new Error(d.hata || 'hata'); }
  catch(e){ $('baglanti').hidden = false; return; }
  $('baglanti').hidden = true; ciz(d);
}
sekmeAc(); toplamaCiz();
if (!$('s-sor').hidden) $('soru').focus();
setInterval(yenile, 2500);
yenile();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    raise SystemExit(main())

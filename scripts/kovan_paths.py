"""KOVAN - merkezi yol ve ortam cozumleyici (tasinabilirlik cekirdegi).

Tum KOVAN scriptleri kok/model/cihaz kararlarini buradan alir; hicbir scriptte
makineye ozel gomulu yol olmaz. Yalnizca stdlib kullanir (torch vb. tembel yuklenir).

Ortam degiskenleri (hepsi istege bagli):
  KOVAN_HOME        runtime koku           (varsayilan: bu dosyanin iki ust dizini)
  KOVAN_SPACES_DIR  peteklerin ust dizini  (varsayilan: <runtime>/spaces)
  KOVAN_SPACE       aktif petek koku       (mutlak yol; orn. .../spaces/<petek>)
  KOVAN_SPACE_NAME  KOVAN_SPACE yokken secilecek petek adi
  KOVAN_MODELS_DIR  model koku             (yoksa HF_HOME, o da yoksa <runtime>/models/hf)
  KOVAN_DEVICE      cuda | cpu             (yoksa otomatik: torch CUDA varsa cuda)
  KOVAN_CPU_HIZLI   CPU hizli mod: auto (varsayilan; CPU'da acik, CUDA'da kapali) |
                    1/true/evet/acik/on (zorla ac) | 0/false/off/hayir/no (zorla kapat)
  KOVAN_ENV_FILE    oncelikli .env dosyasi
  KOVAN_MODEL_DIR   (uyumluluk) tek model klasoru / ek arama koku
  KOVAN_RAM_LIMIT_GB  surec basina RAM butcesi (GB; or. 4). Tanimliysa: agir isler oncesi
                      ram_uygun() kontrolu + arka plan bekcisi (RSS limiti asarsa kirpar).
                      .env dosyasindan da okunur. Tanimsiz/0 = limitsiz.
  KOVAN_RAM_LIMIT_ASIM kirp (varsayilan) | durdur (israrla asilirsa os._exit(3))
  KOVAN_RAM_LIMIT_SERT 1 -> ek olarak OS seviyesinde sert commit tavani (CUDA sureclerinde
                      KULLANMAYIN; torch ~9 GB commit rezerve eder)
  KOVAN_RAM_LIMIT_BEKCI 0 -> arka plan bekcisini kapat

Varsayilan petek: KOVAN_SPACE -> KOVAN_SPACE_NAME -> SPACES_DIR icinde
config.yaml iceren ilk klasor -> SPACES_DIR.
"""
import os
import sys
import time
from pathlib import Path

__all__ = [
    "RUNTIME_ROOT", "SPACES_DIR", "MODEL_EMB_REPO", "MODEL_RERANKER_REPO",
    "spaces_dir", "space_root", "hf_home", "hub_cache",
    "resolve_model_dir", "embedding_model_dir", "reranker_model_dir",
    "device", "torch_device", "cpu_hizli", "ensure_dir", "ensure_dirs",
    "env_file", "env_files",
    "ram_limit_gb", "ram_durum", "ram_uygun", "ram_bekci_baslat", "agir_is_denetimi", "ram_sert_limit_uygula",
]

MODEL_EMB_REPO = "BAAI/bge-m3"
MODEL_RERANKER_REPO = "BAAI/bge-reranker-v2-m3"
_GLOB_CHARS = set("*?[")
_MISSING = object()


def _env(name):
    v = os.environ.get(name, "").strip()
    return v or None


# ---------------------------------------------------------------- kok dizinler

RUNTIME_ROOT = (Path(_env("KOVAN_HOME")).expanduser()
                if _env("KOVAN_HOME") else Path(__file__).resolve().parents[1])


def spaces_dir():
    """Peteklerin ust dizini (KOVAN_SPACES_DIR; varsayilan <runtime>/spaces)."""
    v = _env("KOVAN_SPACES_DIR")
    return Path(v).expanduser() if v else RUNTIME_ROOT / "spaces"


SPACES_DIR = spaces_dir()


def _has_config(d):
    try:
        return d.is_dir() and (d / "config.yaml").is_file()
    except OSError:
        return False


def space_root(ad=None):
    """Petek koku (Path).

    ad verilirse: mutlak yol ise o; tek parca ad ise <SPACES_DIR>/<ad>.
    ad yoksa: KOVAN_SPACE -> KOVAN_SPACE_NAME -> SPACES_DIR'de config.yaml
    iceren ilk klasor -> SPACES_DIR.
    """
    if ad:
        p = Path(ad).expanduser()
        if p.is_absolute() or len(p.parts) > 1:
            return p
        return spaces_dir() / p
    v = _env("KOVAN_SPACE")
    if v:
        p = Path(v).expanduser()
        return p if p.is_absolute() else spaces_dir() / p
    name = _env("KOVAN_SPACE_NAME")
    if name:
        return spaces_dir() / name
    base = spaces_dir()
    try:
        for d in sorted(base.iterdir()):
            if _has_config(d):
                return d
    except OSError:
        pass
    return base


# -------------------------------------------------------------------- modeller

def hf_home():
    """Model koku: KOVAN_MODELS_DIR -> HF_HOME -> <runtime>/models/hf."""
    v = _env("KOVAN_MODELS_DIR") or _env("HF_HOME")
    return Path(v).expanduser() if v else RUNTIME_ROOT / "models" / "hf"


def hub_cache():
    """HF hub cache dizini (HF_HUB_CACHE veya <hf_home>/hub)."""
    v = _env("HF_HUB_CACHE")
    return Path(v).expanduser() if v else hf_home() / "hub"


def _looks_like_model(d):
    if not d.is_dir():
        return False
    for f in ("config.json", "modules.json", "model.safetensors", "pytorch_model.bin"):
        if (d / f).is_file():
            return True
    return False


def _nonempty(d):
    try:
        return next(d.iterdir(), None) is not None
    except OSError:
        return False


def _best_snapshot(cache_dir):
    """HF cache klasorunden en iyi snapshot: refs/main -> tam -> en yeni."""
    snaps = cache_dir / "snapshots"
    if not snaps.is_dir():
        return None
    try:
        dirs = [d for d in snaps.iterdir() if d.is_dir() and _nonempty(d)]
    except OSError:
        return None
    if not dirs:
        return None
    ref = cache_dir / "refs" / "main"
    try:
        if ref.is_file():
            h = ref.read_text(encoding="utf-8", errors="ignore").strip()
            if h and (snaps / h).is_dir() and _nonempty(snaps / h):
                return snaps / h
    except OSError:
        pass

    def _key(d):
        try:
            files = [f for f in d.iterdir() if f.is_file()]
            size = sum(f.stat().st_size for f in files)
        except OSError:
            files, size = [], 0
        return (1 if _looks_like_model(d) else 0, len(files), size)

    return max(dirs, key=_key)


def _resolve_path(p):
    """Acikca verilmis dizin: HF cache ise snapshot'u, degilse kendisi."""
    p = Path(p).expanduser()
    if (p / "snapshots").is_dir():
        snap = _best_snapshot(p)
        if snap is not None:
            return snap
    return p


def _candidate_names(s):
    names = [s]
    if s.startswith("models--"):
        return names
    if "/" in s or "\\" in s:
        if not (set(s) & _GLOB_CHARS):
            names.append("models--" + s.replace("/", "--").replace("\\", "--"))
    else:
        if not (set(s) & _GLOB_CHARS):
            names.append("models--" + s)
        names.append("*" + s.strip("*") + "*")
    return names


def _search_bases():
    bases = []
    for b in (hub_cache(), hf_home()):
        if b not in bases:
            bases.append(b)
    named = _env("KOVAN_MODEL_DIR")
    if named:
        b = Path(named).expanduser()
        if b not in bases:
            bases.append(b)
    return bases


def resolve_model_dir(pattern_or_repo=None, default=_MISSING):
    """En iyi eslesen model/snapshot klasorunu bul (hash sabitlemeden).

    pattern_or_repo: repo id ("BAAI/bge-m3"), cache adi ("models--BAAI--bge-m3"),
    kisa ad ("bge-m3"), glob ("*bge-m3*"), mevcut dizin yolu veya None (bge-m3).
    Bulunamazsa: default verildiyse onu, verilmediyse FileNotFoundError.
    """
    if pattern_or_repo is None:
        pattern_or_repo = MODEL_EMB_REPO
    if isinstance(pattern_or_repo, Path):
        if pattern_or_repo.is_dir():
            return _resolve_path(pattern_or_repo)
    s = str(pattern_or_repo).strip()
    p = Path(s).expanduser()
    if p.is_dir() and (p.is_absolute() or os.sep in s or "/" in s or "\\" in s):
        return _resolve_path(p)

    bases = _search_bases()
    names = _candidate_names(s)
    for base in bases:
        if not base.is_dir():
            continue
        for nm in names:
            if set(nm) & _GLOB_CHARS:
                try:
                    matches = sorted(base.glob(nm))
                except OSError:
                    matches = []
            else:
                cand = base / nm
                matches = [cand] if cand.is_dir() else []
            for m in matches:
                if not m.is_dir():
                    continue
                if (m / "snapshots").is_dir():
                    snap = _best_snapshot(m)
                    if snap is not None:
                        return snap
                elif _looks_like_model(m) or _nonempty(m):
                    return m
        # KOVAN_MODEL_DIR dogrudan model klasoru olabilir
        if _looks_like_model(base):
            short = s.rstrip("/").split("--")[-1].split("/")[-1].lower()
            if short and short in base.name.lower():
                return base

    if default is not _MISSING:
        return default
    raise FileNotFoundError(
        f"Model bulunamadi: {s!r} (aranan kokler: {[str(b) for b in bases]}). "
        f"Indirmek icin: python scripts/kur_kovan.py --models")


def embedding_model_dir():
    """bge-m3 snapshot klasoru (yoksa FileNotFoundError)."""
    return resolve_model_dir(MODEL_EMB_REPO)


def reranker_model_dir():
    """bge-reranker-v2-m3 snapshot klasoru (yoksa FileNotFoundError)."""
    return resolve_model_dir(MODEL_RERANKER_REPO)


# ----------------------------------------------------------------- cihaz (GPU)

def device():
    """KOVAN_DEVICE (cuda|cpu); tanimsizsa torch CUDA varsa cuda, yoksa cpu."""
    v = _env("KOVAN_DEVICE")
    if v:
        low = v.lower()
        if low in ("cuda", "gpu"):
            return "cuda"
        if low == "cpu":
            return "cpu"
        if low.startswith("cuda:"):
            return low
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def torch_device():
    """torch.device nesnesi (torch kurulu degilse ImportError)."""
    import torch
    return torch.device(device())


# ---------------------------------------------------------- CPU hizli mod (KOVAN_CPU_HIZLI)
_CPU_HIZLI_ACIK = ("1", "true", "evet", "acik", "on")
_CPU_HIZLI_KAPALI = ("0", "false", "off", "hayir", "no")


def _tr_ascii_kucuk(s):
    return (str(s or "").strip().lower()
            .replace("ı", "i").replace("i̇", "i").replace("İ", "i")
            .replace("ç", "c").replace("ş", "s").replace("ö", "o")
            .replace("ü", "u").replace("ğ", "g"))


def cpu_hizli():
    """CPU hizli mod acik mi? (KOVAN_CPU_HIZLI ortam degiskeni)

    - Deger yok / bos / "auto" (ya da taninmayan bir deger): device() != "cuda"
      (yani GPU yoksa/CPU secildiyse otomatik ACIK, CUDA varsa otomatik KAPALI).
    - "0", "false", "off", "hayir", "no": False (CPU'da da kapatir).
    - "1", "true", "evet", "acik", "on": True (GPU'da da zorla acar).
    - Baska deger: auto gibi davranilir.

    CPU hizli modda cevap hatti daha az reranker adayi (cand=12) ve tek reranker
    penceresi kullanir; torch CPU iplik sayisi da sinirlanir (bkz. ask_kovan.py).
    """
    v = _tr_ascii_kucuk(os.environ.get("KOVAN_CPU_HIZLI", ""))
    if v and v != "auto":
        if v in _CPU_HIZLI_KAPALI:
            return False
        if v in _CPU_HIZLI_ACIK:
            return True
    try:
        dev = str(device() or "").strip().lower()
    except Exception:
        return True
    return not dev.startswith("cuda")


# ------------------------------------------------------------------ yardimcilar

def ensure_dir(p):
    """Dizini (ust dizinleriyle) olusturur ve Path olarak dondurur."""
    p = Path(p)
    p.mkdir(parents=True, exist_ok=True)
    return p


def ensure_dirs(*paths):
    """Birden cok dizini olusturur; Path listesi dondurur."""
    return [ensure_dir(p) for p in paths]


def env_files():
    """Aday .env dosyalari (oncelik sirasi): KOVAN_ENV_FILE, <runtime>/.env,
    eski ev duzeni (<hf_home>/../.env; orn. <ev>/models/hf -> <ev>/.env)."""
    out = []
    v = _env("KOVAN_ENV_FILE")
    if v:
        out.append(Path(v).expanduser())
    primary = RUNTIME_ROOT / ".env"
    if primary not in out:
        out.append(primary)
    hh = hf_home()
    if hh.name.lower() == "hf" and hh.parent.name.lower() == "models" and len(hh.parents) > 1:
        legacy = hh.parents[1] / ".env"
        if legacy != primary and legacy not in out:
            out.append(legacy)
    return out


def env_file():
    """Yazma/olusturma icin birincil .env yolu."""
    return env_files()[0]


# ------------------------------------------------------------ kaynak / RAM butcesi
# Parametrik bellek limiti (KOVAN_RAM_LIMIT_GB): surec basina RAM butcesi.
#   - ram_uygun(gerekli_gb): agir is oncesi kontrol (limit ve bos RAM)
#   - ram_bekci_baslat(): arka plan thread'i; RSS > limit ise gc + working-set kirpma;
#     KOVAN_RAM_LIMIT_ASIM=durdur ise israrla asimda os._exit(3)
#   - ram_sert_limit_uygula(): OS seviyesinde sert commit tavani (Windows Job Object /
#     POSIX RLIMIT_AS). CUDA surecleri yuksek commit rezerve ettiginden dikkatli kullanilmali.
_RAM_BEKCI = {"thread": None, "uyari": 0}
_RAM_SERT_JOB = None  # Job Object tutamacini canli tut


def _dotenv_ram_limit():
    """KOVAN_RAM_LIMIT_GB yalnizca .env dosyalarindan (os.environ'da yoksa)."""
    if os.environ.get("KOVAN_RAM_LIMIT_GB"):
        return None
    cands = []
    v = _env("KOVAN_ENV_FILE")
    if v:
        cands.append(Path(v).expanduser())
    cands.append(RUNTIME_ROOT / ".env")
    try:
        hh = hf_home()
        if hh.name.lower() == "hf" and hh.parent.name.lower() == "models" and len(hh.parents) > 1:
            legacy = hh.parents[1] / ".env"
            if legacy not in cands:
                cands.append(legacy)
    except Exception:
        pass
    for p in cands:
        try:
            for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = ln.strip()
                if s.startswith("KOVAN_RAM_LIMIT_GB="):
                    val = s.split("=", 1)[1].split("#")[0].strip()
                    if val:
                        return val
        except OSError:
            continue
    return None


def ram_limit_gb():
    """KOVAN_RAM_LIMIT_GB (GB, float) veya None (limitsiz). os.environ oncelikli, sonra .env."""
    v = _env("KOVAN_RAM_LIMIT_GB") or _dotenv_ram_limit()
    if not v:
        return None
    try:
        f = float(str(v).strip().split()[0])
    except Exception:
        return None
    return f if f > 0 else None


def ram_durum():
    """Anlik bellek durumu: {limit_gb, rss_gb, commit_gb, available_gb, total_gb} (psutil yoksa None)."""
    try:
        import psutil
        p = psutil.Process()
        mi = p.memory_info()
        vm = psutil.virtual_memory()
        rss = getattr(mi, "rss", 0) / 1073741824.0
        commit_b = getattr(mi, "private", None)
        if commit_b is None:
            commit_b = getattr(mi, "pagefile", 0) or 0
        return {"limit_gb": ram_limit_gb(), "rss_gb": round(rss, 2),
                "commit_gb": round(commit_b / 1073741824.0, 2),
                "available_gb": round(vm.available / 1073741824.0, 2),
                "total_gb": round(vm.total / 1073741824.0, 2)}
    except Exception:
        return None


def ram_uygun(gerekli_gb, amac="", bos_gb=None):
    """Bir is icin RAM butcesi/yeterlilik kontrolu: (uygun: bool, mesaj: str).

    Kosullar: (1) gerekli <= KOVAN_RAM_LIMIT_GB (limit varsa),
              (2) gerekli <= bos fiziksel RAM (psutil; bos_gb verilirse o).
    """
    etiket = f" [{amac}]" if amac else ""
    limit = ram_limit_gb()
    if limit is not None and gerekli_gb > limit:
        return False, f"limit-yetersiz{etiket}: gerekli ~{gerekli_gb} GB > limit {limit} GB"
    if bos_gb is None:
        try:
            import psutil
            bos_gb = psutil.virtual_memory().available / 1073741824.0
        except Exception:
            bos_gb = None
    if bos_gb is not None and bos_gb < gerekli_gb:
        return False, f"ram-yetersiz{etiket}: bos {bos_gb:.1f} GB < gerekli ~{gerekli_gb} GB"
    return True, f"uygun{etiket} (gerekli ~{gerekli_gb} GB)"


# Model yukleyen surecin olculen tepe degerleri (2026-12-28): GPU RSS 3,5 / commit 10,6 GB;
# CPU RSS 5,4 / commit 8,4 GB.
AGIR_IS_GB = {"cuda": (4.0, 11.0), "cpu": (6.0, 9.0)}


def _bos_bellek_gb():
    """(bos fiziksel RAM, bos commit) GB; olculemeyen deger None."""
    ram = commit = None
    try:
        import psutil
        ram = psutil.virtual_memory().available / 1073741824.0
    except Exception:
        pass
    if os.name == "nt":
        try:
            import ctypes

            class _MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + [
                    (n, ctypes.c_ulonglong) for n in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile",
                                                      "ullAvailPageFile", "ullTotalVirtual", "ullAvailVirtual",
                                                      "ullAvailExtendedVirtual")]
            st = _MS()
            st.dwLength = ctypes.sizeof(_MS)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                commit = st.ullAvailPageFile / 1073741824.0
        except Exception:
            pass
    return ram, commit


def agir_is_denetimi(amac, bekle_sn=None, olc=None, uyku=time.sleep):
    """Model yukleyen isten once TUM bilgisayarin bos bellegine bakar: (uygun, mesaj).

    KOVAN_RAM_LIMIT_GB yalnizca bu surecin RSS'ini kirpar; baska programlarin doldurdugu bellegi gormez.
    - Bos RAM yetmiyorsa KOVAN_BELLEK_BEKLE_SN (varsayilan 120) sn bekler, hala yetmiyorsa (False, neden).
    - Bos commit azsa yalnizca uyarir: Windows sayfa dosyasini buyutebildigi icin kesin engel degildir.
    KOVAN_BELLEK_DENETIM=0 denetimi kapatir.
    """
    if os.environ.get("KOVAN_BELLEK_DENETIM", "1").strip() == "0":
        return True, "denetim kapali"
    g_ram, g_commit = AGIR_IS_GB["cpu" if device() == "cpu" else "cuda"]
    olc = olc or _bos_bellek_gb
    if bekle_sn is None:
        try:
            bekle_sn = float(os.environ.get("KOVAN_BELLEK_BEKLE_SN") or 120)
        except ValueError:
            bekle_sn = 120.0
    kalan = max(0.0, float(bekle_sn))
    ram, commit = olc()
    while ram is not None and ram < g_ram and kalan > 0:
        adim = min(5.0, kalan)
        uyku(adim)
        kalan -= adim
        ram, commit = olc()
    if ram is not None and ram < g_ram:
        return False, (f"bellek yetersiz [{amac}]: boş RAM {ram:.1f} GB, gereken yaklaşık {g_ram:g} GB. "
                       "Başka programları kapatıp yeniden deneyin (denetimi kapatmak: KOVAN_BELLEK_DENETIM=0)")
    if commit is not None and commit < g_commit:
        mesaj = (f"UYARI [{amac}]: ayrılabilir bellek az ({commit:.1f} GB, gereken yaklaşık {g_commit:g} GB); "
                 "iş yavaşlayabilir ya da bellek hatası verebilir")
        print(f"[kovan_kaynak] {mesaj}", file=sys.stderr, flush=True)
        return True, mesaj
    return True, f"uygun [{amac}]"


def _ws_kirp():
    """Calisma kumesini kucultmeye calis (Windows EmptyWorkingSet / POSIX malloc_trim)."""
    try:
        import ctypes
        if os.name == "nt":
            k32 = ctypes.WinDLL("kernel32")
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            psapi = ctypes.WinDLL("psapi")
            psapi.EmptyWorkingSet.argtypes = [ctypes.c_void_p]
            psapi.EmptyWorkingSet(k32.GetCurrentProcess())
        else:
            libc = ctypes.CDLL("libc.so.6")
            libc.malloc_trim(0)
    except Exception:
        pass


def ram_bekci_baslat(limit_gb=None, aralik_sn=2.0):
    """Arka plan bekcisi: surec RSS'i limiti asarsa gc + working-set kirpma.

    KOVAN_RAM_LIMIT_ASIM=durdur ise asim israrla surdugunde os._exit(3).
    Zaten calisiyorsa / limit yoksa / KOVAN_RAM_LIMIT_BEKCI=0 ise False doner.
    """
    limit = limit_gb if limit_gb is not None else ram_limit_gb()
    if limit is None or _RAM_BEKCI["thread"] is not None:
        return False
    if os.environ.get("KOVAN_RAM_LIMIT_BEKCI", "1").strip() == "0":
        return False
    try:
        import psutil
    except Exception:
        return False
    import threading

    durdur = os.environ.get("KOVAN_RAM_LIMIT_ASIM", "kirp").strip().lower() == "durdur"

    def _dongu():
        proc = psutil.Process()
        asim = 0
        while True:
            try:
                time.sleep(aralik_sn)
                rss = proc.memory_info().rss / 1073741824.0
                if rss <= limit:
                    asim = 0
                    continue
                asim += 1
                try:
                    import gc
                    gc.collect()
                except Exception:
                    pass
                _ws_kirp()
                yeni = proc.memory_info().rss / 1073741824.0
                _RAM_BEKCI["uyari"] += 1
                if _RAM_BEKCI["uyari"] <= 3 or _RAM_BEKCI["uyari"] % 10 == 0:
                    print(f"[kovan_kaynak] RAM limiti asildi: RSS {rss:.2f} GB > limit {limit} GB "
                          f"-> kirpildi (simdi {yeni:.2f} GB)", file=sys.stderr, flush=True)
                if durdur and yeni > limit and asim >= 2:
                    print(f"[kovan_kaynak] RAM limiti asildi (RSS {yeni:.2f} GB > {limit} GB) -> durduruldu",
                          file=sys.stderr, flush=True)
                    os._exit(3)
            except Exception:
                time.sleep(max(1.0, aralik_sn))

    th = threading.Thread(target=_dongu, name="kovan-ram-bekci", daemon=True)
    th.start()
    _RAM_BEKCI["thread"] = th
    return True


def ram_sert_limit_uygula(limit_gb=None):
    """OS seviyesinde sert commit tavani (Windows Job Object PROCESS+JOB_MEMORY; POSIX RLIMIT_AS).

    Hata metni ya da basarida None doner. DIKKAT: commit (private) bellegi sinirlar; torch/CUDA
    surecleri yuksek commit rezerve ettiginden (~9 GB) CUDA sureclerinde kullanilmamalidir.
    """
    global _RAM_SERT_JOB
    limit = limit_gb if limit_gb is not None else ram_limit_gb()
    if limit is None:
        return "KOVAN_RAM_LIMIT_GB tanimsiz"
    lim = int(limit * 1073741824)
    if os.name == "nt":
        try:
            import ctypes, ctypes.wintypes as wt
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateJobObjectW.restype = wt.HANDLE
            k32.CreateJobObjectW.argtypes = [wt.LPVOID, wt.LPCWSTR]
            k32.GetCurrentProcess.restype = wt.HANDLE
            k32.SetInformationJobObject.argtypes = [wt.HANDLE, ctypes.c_int, wt.LPVOID, wt.DWORD]
            k32.AssignProcessToJobObject.argtypes = [wt.HANDLE, wt.HANDLE]

            class _BASIC(ctypes.Structure):
                _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                            ("LimitFlags", wt.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                            ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wt.DWORD),
                            ("Affinity", ctypes.c_size_t), ("PriorityClass", wt.DWORD), ("SchedulingClass", wt.DWORD)]

            class _IO(ctypes.Structure):
                _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount",
                                                           "OtherOperationCount", "ReadTransferCount",
                                                           "WriteTransferCount", "OtherTransferCount")]

            class _EXT(ctypes.Structure):
                _fields_ = [("BasicLimitInformation", _BASIC), ("IoInfo", _IO),
                            ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                            ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

            job = k32.CreateJobObjectW(None, None)
            if not job:
                return f"CreateJobObject hata {ctypes.get_last_error()}"
            info = _EXT()
            info.BasicLimitInformation.LimitFlags = 0x100 | 0x200  # PROCESS_MEMORY | JOB_MEMORY
            info.ProcessMemoryLimit = ctypes.c_size_t(lim)
            info.JobMemoryLimit = ctypes.c_size_t(lim)
            if not k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
                return f"SetInformationJobObject hata {ctypes.get_last_error()}"
            if not k32.AssignProcessToJobObject(job, k32.GetCurrentProcess()):
                return f"AssignProcessToJobObject hata {ctypes.get_last_error()}"
            _RAM_SERT_JOB = job
            return None
        except Exception as e:
            return f"{type(e).__name__}: {e}"
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
        return None
    except Exception as e:
        return f"{type(e).__name__}: {e}"


def _ram_otomatik_baslat():
    """Import aninda: limit tanimliysa bekciyi baslat; KOVAN_RAM_LIMIT_SERT=1 ise sert tavani uygula."""
    try:
        if ram_limit_gb() is not None:
            ram_bekci_baslat()
            if os.environ.get("KOVAN_RAM_LIMIT_SERT", "0").strip() == "1":
                err = ram_sert_limit_uygula()
                if err:
                    print(f"[kovan_kaynak] sert limit uygulanamadi: {err}", file=sys.stderr, flush=True)
    except Exception:
        pass


_ram_otomatik_baslat()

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
  KOVAN_ENV_FILE    oncelikli .env dosyasi
  KOVAN_MODEL_DIR   (uyumluluk) tek model klasoru / ek arama koku

Varsayilan petek: KOVAN_SPACE -> KOVAN_SPACE_NAME -> SPACES_DIR icinde
config.yaml iceren ilk klasor -> SPACES_DIR.
"""
import os
from pathlib import Path

__all__ = [
    "RUNTIME_ROOT", "SPACES_DIR", "MODEL_EMB_REPO", "MODEL_RERANKER_REPO",
    "spaces_dir", "space_root", "hf_home", "hub_cache",
    "resolve_model_dir", "embedding_model_dir", "reranker_model_dir",
    "device", "torch_device", "ensure_dir", "ensure_dirs",
    "env_file", "env_files",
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

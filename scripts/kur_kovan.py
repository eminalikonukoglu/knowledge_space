"""KOVAN - kurulum ve dogrulama araci (stdlib + opsiyonel importlar).

Kullanim:
  python scripts/kur_kovan.py --check     # ortam/paket/model/yol denetimi (PASS/WARN/FAIL)
  python scripts/kur_kovan.py --env       # <runtime>/.env yoksa .env.example'dan olustur
  python scripts/kur_kovan.py --models    # eksik modelleri indir (huggingface_hub)
  python scripts/kur_kovan.py --kur       # requirements.txt'i kur (uv varsa uv, yoksa pip)
  python scripts/kur_kovan.py --kur --kuru  # yalniz cozumleme (dry-run; indirmez)
  python scripts/kur_kovan.py --all       # env + models + check (argumansiz varsayilan)

`--kur`, requirements.txt'teki --extra-index-url (PyTorch cu126 kanali) satirini
kullanir; uv icin gerekli --index-strategy unsafe-best-match bayragini kendisi ekler.
`--check` ayrica requirements.txt tutarliligi (tam pin, torch kanali) satirini denetler.

Cikis kodu: FAIL varsa 1, yoksa 0. Windows ve Linux'ta ayni sekilde calisir.
Tum yollar kovan_paths'ten gelir (KOVAN_HOME, KOVAN_SPACE, KOVAN_SPACES_DIR,
KOVAN_MODELS_DIR, HF_HOME, KOVAN_DEVICE).
"""
import argparse
import importlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"
MODELS = (("bge-m3", kp.MODEL_EMB_REPO),
          ("bge-reranker-v2-m3", kp.MODEL_RERANKER_REPO))
CORE_PKGS = (("numpy", "dizi/vektor islemleri"),
             ("yaml", "config/ontology okuma"),
             ("pypdf", "PDF metin cikarma"),
             ("pypdfium2", "PDF yedek okuyucu"))
OPTIONAL_PKGS = (("dotenv", "python-dotenv (.env yukleme)"),
                 ("openai", "eski kalibrasyon scripti"),
                 ("lightrag", "LightRAG fallback"),
                 ("huggingface_hub", "model indirme (--models)"),
                 ("fastapi", "opsiyonel API katmani"),
                 ("uvicorn", "opsiyonel API sunucusu"),
                 # ofis / medya / kod (8. tur ekleri; requirements.txt'te pinli)
                 ("openpyxl", "xlsx ofis donusturucu"),
                 ("pptx", "python-pptx (.pptx)"),
                 ("docx", "python-docx (.docx)"),
                 ("mammoth", "mammoth (docx -> html)"),
                 ("python_calamine", "xls/ods okuma"),
                 ("faster_whisper", "medya transkripsiyonu"),
                 ("ctranslate2", "faster-whisper altyapisi"),
                 ("onnxruntime", "faster-whisper/ctranslate2 altyapisi"),
                 ("av", "medya cozme (PyAV)"),
                 ("PIL", "pillow (gorsel)"),
                 ("pillow_heif", "HEIC/HEIF/AVIF gorsel"),
                 ("tree_sitter", "kod ayristirma"),
                 ("tree_sitter_language_pack", "tree-sitter dil paketi"))

REQ_DOSYA_ADI = "requirements.txt"
TORCH_PIN = "torch==2.7.1+cu126"
TORCH_KANAL = "--extra-index-url https://download.pytorch.org/whl/cu126"
_PIN_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9][A-Za-z0-9._+!-]*)$")
_YASAK_SECENEK = ("--index-url", "--trusted-host", "--find-links", "-e ", "--editable",
                  "-f ", "-r ", "-c ", "--constraint")


def _add(rows, status, name, detail):
    rows.append((status, name, detail))


def requirements_yolu(yol=None) -> Path:
    """KOVAN_HOME/requirements.txt (veya verilen yol)."""
    return Path(yol) if yol else kp.RUNTIME_ROOT / REQ_DOSYA_ADI


def requirements_denetle(yol=None) -> dict:
    """requirements.txt tutarlilik denetimi (ag YOK; saf dosya taramasi).

    Donus: {"yol", "pin_sayisi", "extra_index", "hata": [str, ...]}
      - her satir ya bos/yorum ya `--extra-index-url <url>` ya da `ad==surum` olmali,
      - ayni paket iki kez pinlenmemis olmali (ad kucuk harf, _ -> -),
      - TORCH_KANAL (pytorch cu126) ve TORCH_PIN bulunmali; torch baska pinlenmemis olmali,
      - --index-url / --trusted-host / -e / yerel yol gibi yasak satirlar olmamali.
    """
    p = requirements_yolu(yol)
    sonuc = {"yol": str(p), "pin_sayisi": 0, "extra_index": [], "hata": []}
    try:
        satirlar = p.read_text(encoding="utf-8").splitlines()
    except OSError as e:
        sonuc["hata"].append(f"okunamadi: {type(e).__name__}: {e}")
        return sonuc
    pinler = {}
    for no, ham in enumerate(satirlar, 1):
        s = ham.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("-"):
            if s.startswith("--extra-index-url"):
                sonuc["extra_index"].append(s)
            elif any(s.startswith(y) for y in _YASAK_SECENEK):
                sonuc["hata"].append(f"satir {no}: yasak secenek: {s}")
            else:
                sonuc["hata"].append(f"satir {no}: taninmayan secenek: {s}")
            continue
        m = _PIN_RE.match(s)
        if not m:
            sonuc["hata"].append(f"satir {no}: tam pin degil: {s}")
            continue
        ad = m.group(1).lower().replace("_", "-")
        if ad in pinler:
            sonuc["hata"].append(f"satir {no}: cift pin: {ad} (once satir {pinler[ad]})")
            continue
        pinler[ad] = no
        sonuc["pin_sayisi"] += 1
    if TORCH_KANAL not in sonuc["extra_index"]:
        sonuc["hata"].append(f"eksik: {TORCH_KANAL}")
    torch_pinleri = []
    for no, ham in enumerate(satirlar, 1):
        s = ham.strip()
        if not s or s.startswith("#") or s.startswith("-"):
            continue
        m = _PIN_RE.match(s)
        if m and m.group(1).lower().replace("_", "-") == "torch":
            torch_pinleri.append(s)
    if torch_pinleri != [TORCH_PIN]:
        sonuc["hata"].append(f"torch pini tek ve {TORCH_PIN} olmali; bulunan: {torch_pinleri}")
    return sonuc


def check_requirements(rows, yol=None):
    """--check satiri: requirements.txt tutarliligi (PASS/FAIL)."""
    r = requirements_denetle(yol)
    if r["hata"]:
        _add(rows, FAIL, "kurulum:requirements.txt", "; ".join(r["hata"][:4]))
    else:
        _add(rows, PASS, "kurulum:requirements.txt",
             f"{r['pin_sayisi']} tam pin · {TORCH_KANAL} · torch cu126 kanali tanimli")
    return r


def _try_import(name):
    """(modul, hata_metni)."""
    try:
        return importlib.import_module(name), None
    except Exception as e:  # ImportError dahil her sey: denetim cokmesin
        return None, f"{type(e).__name__}: {e}"


def _has_module(name):
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def check_python(rows):
    v = sys.version_info
    vs = f"{v.major}.{v.minor}.{v.micro}"
    if v >= (3, 10):
        _add(rows, PASS, "python", f"{vs} ({sys.executable})")
    elif v >= (3, 9):
        _add(rows, WARN, "python", f"{vs} - 3.10+ onerilir ({sys.executable})")
    else:
        _add(rows, FAIL, "python", f"{vs} - en az 3.10 gerekli ({sys.executable})")


def check_packages(rows):
    """Cekirdek + retrieval + opsiyonel paketler; torch modulunu dondurur."""
    for mod, desc in CORE_PKGS:
        m, err = _try_import(mod)
        if m is not None:
            ver = getattr(m, "__version__", "?")
            _add(rows, PASS, f"paket:{mod}", f"{ver} ({desc})")
        else:
            _add(rows, FAIL, f"paket:{mod}", f"yok/import hatasi - {desc} [{err}]")

    torch_mod, torch_err = _try_import("torch")
    if torch_mod is None:
        _add(rows, FAIL, "paket:torch", f"yok/import hatasi - embedding/reranker altyapisi [{torch_err}]")
    else:
        _add(rows, PASS, "paket:torch", f"{getattr(torch_mod, '__version__', '?')} (embedding/reranker altyapisi)")
    if _has_module("sentence_transformers"):
        _add(rows, PASS, "paket:sentence_transformers", "var (bge-m3 + reranker)")
    else:
        _add(rows, FAIL, "paket:sentence_transformers", "yok - retrieval icin gerekli")

    for mod, desc in OPTIONAL_PKGS:
        if _has_module(mod):
            _add(rows, PASS, f"opsiyonel:{mod}", f"var ({desc})")
        else:
            _add(rows, WARN, f"opsiyonel:{mod}", f"yok ({desc})")
    return torch_mod


def check_device(rows, torch_mod):
    dev = kp.device()
    env_dev = os.environ.get("KOVAN_DEVICE", "").strip()
    cuda_name = None
    if torch_mod is not None:
        try:
            if torch_mod.cuda.is_available():
                cuda_name = torch_mod.cuda.get_device_name(0)
        except Exception:
            cuda_name = "?"
    if dev.startswith("cuda"):
        if cuda_name:
            extra = f" [KOVAN_DEVICE={env_dev}]" if env_dev else ""
            _add(rows, PASS, "cihaz", f"cuda ({cuda_name}){extra}")
        else:
            _add(rows, WARN, "cihaz", "cuda secildi ama torch CUDA gormuyor - KOVAN_DEVICE=cpu deneyin")
    else:
        if cuda_name:
            _add(rows, WARN, "cihaz", f"cpu secildi (KOVAN_DEVICE={env_dev}); CUDA mevcut: {cuda_name}")
        else:
            _add(rows, WARN, "cihaz", "cpu - CUDA yok; yavas calisir ama calisir")


def check_models(rows):
    hh = kp.hf_home()
    for label, repo in MODELS:
        p = kp.resolve_model_dir(repo, default=None)
        if p is not None:
            _add(rows, PASS, f"model:{label}", f"{p}")
        else:
            _add(rows, FAIL, f"model:{label}",
                 f"eksik (aranan kok: {hh}) - indir: python scripts/kur_kovan.py --models")


def check_env(rows):
    envp = kp.RUNTIME_ROOT / ".env"
    if not envp.exists():
        _add(rows, WARN, ".env", f"yok: {envp} - olustur: python scripts/kur_kovan.py --env")
        return
    vals = {}
    try:
        for ln in envp.read_text(encoding="utf-8", errors="ignore").splitlines():
            ln = ln.strip()
            if not ln or ln.startswith("#") or "=" not in ln:
                continue
            k, _, v = ln.partition("=")
            vals[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    llm_keys = ("KOVAN_GATEWAY_PASSWORD", "OPENCODE_PASSWORD", "GENEL_API_KEY")
    llm_ok = any(vals.get(k) for k in llm_keys)
    detail = f"{envp} ({len(vals)} anahtar)"
    if llm_ok:
        _add(rows, PASS, ".env", detail + " | LLM kanali tanimli")
    else:
        _add(rows, WARN, ".env", detail + " | LLM kanali bos olabilir (KOVAN_GATEWAY_PASSWORD / GENEL_API_KEY)")


def check_space(rows):
    sdir = kp.spaces_dir()
    active = kp.space_root()
    explicit = (os.environ.get("KOVAN_SPACE", "").strip()
                or os.environ.get("KOVAN_SPACE_NAME", "").strip())
    if not sdir.is_dir():
        _add(rows, WARN, "spaces", f"dizin yok: {sdir} - yeni petek: python scripts/yeni_petek.py <ad>")
        return
    if (active / "config.yaml").is_file():
        _add(rows, PASS, "petek", f"aktif: {active.name} ({active}) | spaces: {sdir}")
        idx = active / "index" / "vector" / "_all.npy"
        if idx.exists():
            _add(rows, PASS, "petek:vektor", f"index/vector/_all.npy mevcut ({idx.stat().st_size / 1e6:.1f} MB)")
        else:
            _add(rows, WARN, "petek:vektor", "index/vector/_all.npy yok - once build_vector_index.py")
    elif explicit:
        _add(rows, FAIL, "petek", f"KOVAN_SPACE/KOVAN_SPACE_NAME tanimli ama config.yaml yok: {active}")
    else:
        _add(rows, WARN, "spaces", f"dizin var ama config.yaml iceren petek yok: {sdir}")


def cmd_check():
    rows = []
    check_python(rows)
    torch_mod = check_packages(rows)
    check_device(rows, torch_mod)
    check_models(rows)
    check_env(rows)
    check_space(rows)
    check_requirements(rows)

    print("KOVAN ortam denetimi - " + time.strftime("%Y-%m-%d %H:%M"))
    print(f"runtime : {kp.RUNTIME_ROOT}")
    print(f"spaces  : {kp.spaces_dir()}")
    print(f"hf_home : {kp.hf_home()}")
    print(f"cihaz   : {kp.device()}")
    print()
    w = max(len(n) for _, n, _ in rows) + 2
    print(f"[DURUM] {'KONTROL'.ljust(w)} AYRINTI")
    print("-" * 100)
    for st, name, detail in rows:
        print(f"{st:<7} {name.ljust(w)} {detail}")
    print("-" * 100)
    npass = sum(1 for r in rows if r[0] == PASS)
    nwarn = sum(1 for r in rows if r[0] == WARN)
    nfail = sum(1 for r in rows if r[0] == FAIL)
    print(f"OZET: {npass} PASS | {nwarn} WARN | {nfail} FAIL")
    return 1 if nfail else 0


def cmd_env():
    dst = kp.RUNTIME_ROOT / ".env"
    src = kp.RUNTIME_ROOT / ".env.example"
    if dst.exists():
        print(f"PASS .env zaten var: {dst}")
        return 0
    if not src.exists():
        print(f"FAIL .env.example bulunamadi: {src}")
        return 1
    kp.ensure_dir(kp.RUNTIME_ROOT)
    shutil.copyfile(src, dst)
    print(f"OK .env olusturuldu: {dst}")
    print("UYARI: .env icindeki degerleri doldurun (LLM kanali, KOVAN_MAX_CONCURRENCY vb.).")
    try:
        txt = dst.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"(?m)^\s*(HF_HOME|SENTENCE_TRANSFORMERS_HOME)\s*=\s*[A-Za-z]:[\\/]", txt):
            print("UYARI: .env.example'daki HF_HOME mutlak yol iceriyor; bu makinede farkliysa silin "
                  "(varsayilan: <runtime>/models/hf) veya kendi model dizininizi yazin.")
    except OSError:
        pass
    return 0


def cmd_models():
    missing = [(label, repo) for label, repo in MODELS
               if kp.resolve_model_dir(repo, default=None) is None]
    if not missing:
        print("PASS modeller hazir: " + ", ".join(label for label, _ in MODELS))
        return 0
    truthy = ("1", "true", "yes", "on")
    offline = (os.environ.get("HF_HUB_OFFLINE", "").strip().lower() in truthy
               or os.environ.get("TRANSFORMERS_OFFLINE", "").strip().lower() in truthy)
    if offline:
        print("UYARI: HF_HUB_OFFLINE/TRANSFORMERS_OFFLINE acik - indirme atlandi.")
        print("       Indirmek icin bu degiskenleri kaldirip tekrar calistirin.")
        for label, repo in missing:
            print(f"  eksik: {label} ({repo})")
        return 1
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        print("FAIL huggingface_hub yok: pip install huggingface_hub")
        return 1
    cache = kp.ensure_dir(kp.hub_cache())
    rc = 0
    for label, repo in missing:
        print(f"indiriliyor: {label} ({repo}) -> {cache}", flush=True)
        try:
            path = snapshot_download(repo_id=repo, cache_dir=str(cache))
            print(f"PASS indirildi: {path}")
        except Exception as e:
            print(f"FAIL indirilemedi {repo}: {type(e).__name__}: {e}")
            rc = 1
    return rc


def kur_komutu(requirements=None, kuru=False, uv_var=None):
    """requirements.txt kurulum komutu (uv varsa uv + unsafe-best-match, yoksa pip).

    Donus: (argv listesi, arac adi). kuru=True -> --dry-run (indirmez/cozumler).
    """
    req = str(requirements_yolu(requirements))
    uv = shutil.which("uv") if uv_var is None else (str(uv_var) if uv_var else None)
    if uv:
        # --python: kabukta baska bir VIRTUAL_ENV acik olsa bile bu yorumlayicinin ortamina coz
        cmd = [uv, "pip", "install", "--python", sys.executable,
               "--index-strategy", "unsafe-best-match"]
        if kuru:
            cmd.append("--dry-run")
        cmd += ["-r", req]
        return cmd, "uv"
    cmd = [sys.executable, "-m", "pip", "install", "-r", req]
    if kuru:
        cmd.append("--dry-run")
    return cmd, "pip"


def cmd_kur(requirements=None, kuru=False):
    r = requirements_denetle(requirements)
    if r["hata"]:
        print("FAIL requirements.txt gecersiz: " + "; ".join(r["hata"][:4]))
        return 1
    cmd, arac = kur_komutu(requirements, kuru=kuru)
    print(("KURU COZUMLEME: " if kuru else "KURULUM: ") + " ".join(cmd), flush=True)
    try:
        rc = subprocess.run(cmd).returncode
    except OSError as e:
        print(f"FAIL komut calistirilamadi: {type(e).__name__}: {e}")
        return 1
    if rc == 0:
        print(("PASS cozumlendi (kuru)" if kuru else "PASS kuruldu") + f" · arac={arac}", flush=True)
    else:
        print(f"FAIL {arac} cikis kodu {rc}", flush=True)
    return 0 if rc == 0 else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="KOVAN kurulum ve dogrulama araci")
    ap.add_argument("--check", action="store_true", help="ortam/paket/model/yol denetimi (PASS/WARN/FAIL)")
    ap.add_argument("--env", action="store_true", help="runtime/.env yoksa .env.example'dan olustur")
    ap.add_argument("--models", action="store_true", help="eksik modelleri indir (huggingface_hub)")
    ap.add_argument("--kur", action="store_true", help="requirements.txt'i kur (uv varsa uv, yoksa pip)")
    ap.add_argument("--kuru", action="store_true", help="--kur ile: yalniz cozumleme (dry-run), indirmez")
    ap.add_argument("--all", action="store_true", help="env + models + check (argumansiz varsayilan)")
    a = ap.parse_args(argv)
    if a.kuru and not a.kur:
        ap.error("--kuru yalniz --kur ile kullanilir")
    if not (a.check or a.env or a.models or a.all or a.kur):
        a.all = True
    rc = 0
    if a.env or a.all:
        rc |= cmd_env()
    if a.models or a.all:
        rc |= cmd_models()
    if a.check or a.all:
        rc |= cmd_check()
    if a.kur:
        rc |= cmd_kur(kuru=a.kuru)
    return 1 if rc else 0


if __name__ == "__main__":
    sys.exit(main())

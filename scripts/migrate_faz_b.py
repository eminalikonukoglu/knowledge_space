"""KOVAN — Faz B gocu: repo TEK GERCEK KAYNAK, agir veri eski ev diskinde.

Iki junction hedefi (Windows directory junction; admin gerekmez; Linux'ta symlink):
  1) <runtime>/spaces                  ->  <LEGACY_HOME>/spaces
     (petek verisi diskte kalir, repo icinden tek yol ile gorunur)
  2) <LEGACY_HOME>/shared/ingest       ->  <runtime>/scripts
     (calistirma noktasi artik repo scripts; Copy-Item senkronu tarih olur)

LEGACY_HOME cozumu: KOVAN_LEGACY_HOME env'i -> HF_HOME/KOVAN_MODELS_DIR
(<ev>/models/hf ise <ev>) -> mevcut spaces junction hedefinin ust dizini -> runtime.
Yollar kovan_paths'ten gelir; KOVAN_LEGACY_SPACES / KOVAN_LEGACY_INGEST ile ezilebilir.

Kullanim:
  py migrate_faz_b.py            (dry-run: plan gosterir)
  py migrate_faz_b.py --apply    (gerceklestirir)
  py migrate_faz_b.py --apply --force   (kosan surec kontrolunu atlar)

Guvenlik: apply oncesi ingest dizinini kullanan python sureci varsa durur.
Geri alma: ingest_bak klasoru saklanir.
"""
import argparse, os, re, shutil, stat, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

REPO = kp.RUNTIME_ROOT
REPO_SPACES = kp.SPACES_DIR
SCRIPTS = kp.RUNTIME_ROOT / "scripts"


def _legacy_home() -> Path:
    env = os.environ.get("KOVAN_LEGACY_HOME", "").strip()
    if env:
        return Path(env).expanduser()
    hh = kp.hf_home()
    if hh.name.lower() == "hf" and hh.parent.name.lower() == "models" and len(hh.parents) > 1:
        home = hh.parents[1]
        if home != kp.RUNTIME_ROOT:
            return home
    real_spaces = Path(os.path.realpath(str(REPO_SPACES)))
    if real_spaces != REPO_SPACES:
        return real_spaces.parent
    return REPO


LEGACY_HOME = _legacy_home()
D_SPACES = Path(os.environ.get("KOVAN_LEGACY_SPACES", str(LEGACY_HOME / "spaces"))).expanduser()
ING = Path(os.environ.get("KOVAN_LEGACY_INGEST", str(LEGACY_HOME / "shared" / "ingest"))).expanduser()
ING_BAK = ING.with_name(ING.name + "_bak")


def is_junction(p: Path) -> bool:
    if not p.exists():
        return False
    if os.path.islink(str(p)):
        return True
    try:
        attrs = getattr(os.lstat(str(p)), "st_file_attributes", 0)
        return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))
    except OSError:
        return False


def target_of(p: Path):
    try:
        t = os.readlink(str(p))
        if t.startswith("\\\\?\\"):
            t = t[4:]
        return Path(t)
    except OSError:
        return None


def busy_processes():
    if os.name != "nt":
        return []
    pat = "|".join(re.escape(str(p)) for p in (ING, D_SPACES))
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
        "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
        f"Where-Object {{ $_.CommandLine -match '{pat}' }} | "
        "Select-Object -ExpandProperty ProcessId"],
        capture_output=True, text=True)
    return [int(x) for x in out.stdout.split() if x.strip().isdigit()]


def mklink_junction(link: Path, target: Path):
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True,
                       capture_output=True)
    else:
        os.symlink(str(target), str(link), target_is_directory=True)


def plan():
    tgt1 = str(target_of(REPO_SPACES)) if is_junction(REPO_SPACES) else "junction yapilacak"
    tgt2 = str(target_of(ING)) if is_junction(ING) else "junction yapilacak (eski icerik ingest_bak'a)"
    lines = ["Plan:",
             f"  LEGACY_HOME: {LEGACY_HOME}",
             f"  1) {REPO_SPACES} -> {tgt1}",
             f"  2) {ING} -> {tgt2}"]
    return "\n".join(lines)


def apply(force=False):
    if not force:
        busy = busy_processes()
        if busy:
            print(f"DURDUR: ingest/spaces kullanan python surecleri: {busy}")
            print("Isler bitince tekrar dene (--force ile override).")
            return 1
    # 1) <runtime>/spaces -> <LEGACY_HOME>/spaces
    if not is_junction(REPO_SPACES):
        D_SPACES.mkdir(parents=True, exist_ok=True)
        if REPO_SPACES.exists():
            dst_merge = D_SPACES / "_runtime_spaces_merge"
            print(f"  mevcut {REPO_SPACES} -> {dst_merge} tasiniyor")
            if dst_merge.exists():
                shutil.rmtree(dst_merge)
            shutil.move(str(REPO_SPACES), str(dst_merge))
        mklink_junction(REPO_SPACES, D_SPACES)
        print(f"  junction OK: {REPO_SPACES} -> {D_SPACES}")
    else:
        print(f"  atla (zaten junction): {REPO_SPACES}")
    # 2) <LEGACY_HOME>/shared/ingest -> repo scripts
    if not is_junction(ING):
        if not ING.exists():
            print(f"  atla (kaynak yok): {ING}")
        else:
            if ING_BAK.exists():
                shutil.rmtree(ING_BAK)
            ING.rename(ING_BAK)
            mklink_junction(ING, SCRIPTS)
            print(f"  junction OK: {ING} -> {SCRIPTS}")
            print(f"  yedek: {ING_BAK} (dogrulama sonrasi silebilirsin)")
    else:
        print(f"  atla (zaten junction): {ING}")
    # dogrulama
    ok1 = REPO_SPACES.is_dir() and (any(REPO_SPACES.glob("*/config.yaml"))
                                    or (REPO_SPACES / "aero-control").exists())
    ok2 = (ING / "kovan_llm.py").exists()
    print("dogrulama: spaces", "OK" if ok1 else "HATA", "| ingest->scripts", "OK" if ok2 else "HATA")
    return 0 if (ok1 and ok2) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    print(plan())
    if a.apply:
        sys.exit(apply(a.force))
    else:
        print("(dry-run; uygulamak icin --apply)")

if __name__ == "__main__":
    main()

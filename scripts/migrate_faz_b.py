"""KOVAN — Faz B gocu: repo TEK GERCEK KAYNAK, agir veri D: uzerinde.

Iki junction hedefi (Windows directory junction; admin gerekmez):
  1) knowledge_space/runtime/spaces  ->  D:/kovan/spaces
     (petek verisi diskte kalir, repo icinden tek yol ile gorunur)
  2) D:/kovan/shared/ingest          ->  <repo>/knowledge_space/runtime/scripts
     (calistirma noktasi artik repo scripts; Copy-Item senkronu tarih olur)

Kullanim:
  py migrate_faz_b.py            (dry-run: plan gosterir)
  py migrate_faz_b.py --apply    (gerceklestirir)
  py migrate_faz_b.py --apply --force   (kosan surec kontrolunu atlar)

Guvenlik: apply oncesi ingest dizinini kullanan python sureci varsa durur.
Geri alma: ingest_bak klasoru saklanir.
"""
import argparse, os, shutil, subprocess, sys
from pathlib import Path

REPO = Path("C:/Users/108097/Desktop/KOVAN_2.0TEST/knowledge_space/runtime")
REPO_SPACES = REPO / "spaces"
D_SPACES = Path("D:/kovan/spaces")
ING = Path("D:/kovan/shared/ingest")
SCRIPTS = REPO / "scripts"
ING_BAK = Path("D:/kovan/shared/ingest_bak")

def is_junction(p: Path) -> bool:
    return p.exists() and p.is_dir() and os.path.realpath(str(p)) != str(p.resolve())

def target_of(p: Path):
    try:
        return Path(os.readlink(str(p)))
    except OSError:
        return None

def busy_processes():
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
        "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
        "Where-Object { $_.CommandLine -match 'shared.ingest|D:.kovan.spaces' } | "
        "Select-Object -ExpandProperty ProcessId"],
        capture_output=True, text=True)
    return [int(x) for x in out.stdout.split() if x.strip().isdigit()]

def mklink_junction(link: Path, target: Path):
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True,
                   capture_output=True)

def plan():
    tgt1 = str(target_of(REPO_SPACES)) if is_junction(REPO_SPACES) else "junction yapilacak"
    tgt2 = str(target_of(ING)) if is_junction(ING) else "junction yapilacak (eski icerik ingest_bak'a)"
    lines = ["Plan:",
             f"  1) {REPO_SPACES} -> {tgt1}",
             f"  2) {ING} -> {tgt2}"]
    return "\n".join(lines)

def apply(force=False):
    if not force:
        busy = busy_processes()
        if busy:
            print(f"DURDUR: ingest/spaces kullanan python surecleri: {busy}")
            print("Isler bitince tekrar dene (--force ileoverride).")
            return 1
    # 1) runtime\spaces -> D:\kovan\spaces
    if not is_junction(REPO_SPACES):
        if REPO_SPACES.exists():
            dst_merge = D_SPACES / "_runtime_spaces_merge"
            print(f"  mevcut {REPO_SPACES} -> {dst_merge} tasiniyor")
            if dst_merge.exists():
                shutil.rmtree(dst_merge)
            shutil.move(str(REPO_SPACES), str(dst_merge))
        D_SPACES.mkdir(parents=True, exist_ok=True)
        mklink_junction(REPO_SPACES, D_SPACES)
        print(f"  junction OK: {REPO_SPACES} -> {D_SPACES}")
    else:
        print(f"  atla (zaten junction): {REPO_SPACES}")
    # 2) D:\kovan\shared\ingest -> repo scripts
    if not is_junction(ING):
        if ING_BAK.exists():
            shutil.rmtree(ING_BAK)
        ING.rename(ING_BAK)
        mklink_junction(ING, SCRIPTS)
        print(f"  junction OK: {ING} -> {SCRIPTS}")
        print(f"  yedek: {ING_BAK} (dogrulama sonrasi silebilirsin)")
    else:
        print(f"  atla (zaten junction): {ING}")
    # dogrulama
    ok1 = (REPO_SPACES / "aero-control").exists()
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

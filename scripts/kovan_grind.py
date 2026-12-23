#!/usr/bin/env python3
"""KOVAN - Ogutucu: kesintisiz toplu isleme orkestratoru (P2).

Tek giris noktasi:
  inbox -> intake (on kontroller + sha256 dedupe + repo klasoru) -> dogrulama ->
  PDF->MD (marker_runner) + metin/ofis/docx->MD (metin_donustur) + .py (kod_donustur) +
  repo (repo_donustur) -> vektor -> graf -> norm (graf_norm + kanit_sayfa) ->
  kartlar (build_fact_cards + kart_sayfa) -> paket -> durum

Intake (7. tur — "her seyi isle"): .pdf, .py, .zip + metin_donustur.DESTEKLENEN (temel/office/genel
metin/gorsel: txt md docx xlsx xlsm xls ods pptx csv tsv html htm epub ipynb json yaml toml ini log
xml sql js ts c cpp java go rs sh ps1 tex rst rtf png jpg ...). `inbox/<klasor>` (adi `_` ile
baslamayan) repo adayidir: sources/repos/<slug>/ altina tasinir ve repo_donustur ile islenir.
`.zip` dosyalari repo_donustur.zip_coz ile guvenli acilir -> sources/repos/<slug>/ + arsiv
sources/repos/<slug>.zip. Taninmayan uzantilar (.bin .exe .iso ...) da sources/raw'a KABUL edilir
(metin_donustur ikili katalog sayfasi yazar); `_desteklenmeyen` klasoru artik kullanilmaz.
Gizli adli dosyalar (.env, id_rsa, *.pem ...) icerik okunmadan sources/raw/rejected/gizli/ altina gider.

Kullanim:
  python kovan_grind.py --space <petek-koku> [--inbox <klasor>] [--once | --watch]
                        [--poll 20] [--max-cycles N] [--skip-vector] [--skip-graph]
                        [--skip-cards] [--workers 12] [--status]
                        [--stages intake,verify,convert,vector,graph,norm,cards,pack,status]
                        [--stage-timeout 10800] [--scripts-dir <klasor>]

Sadece stdlib + subprocess (torch/numpy import edilmez; agir isler ayri scriptlerde).
"""
from __future__ import annotations

import argparse
import ast
import collections
import hashlib
import importlib
import json
import os
import queue
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path

ALL_STAGES = ["intake", "verify", "convert", "vector", "graph", "norm", "cards", "pack", "status"]
LOG_MAX_BYTES = 5 * 1024 * 1024
DEFAULT_TIMEOUT_S = 3 * 3600
BATCH_SIZE = 5
# 7. tur: desteklenen uzantilar modullerden gelir (metin_donustur.DESTEKLENEN: temel + ofis + genel
# metin + gorsel; ofis_donustur.DESTEKLENEN: xls/ods dahil). Modul yoksa yedek liste kullanilir.
_METIN_YEDEK = (".txt", ".md", ".docx", ".xlsx", ".xlsm", ".xls", ".ods", ".pptx", ".csv", ".tsv",
                ".html", ".htm", ".epub", ".ipynb", ".json", ".yaml", ".yml", ".toml", ".ini", ".log",
                ".xml", ".sql", ".js", ".ts", ".c", ".cpp", ".java", ".go", ".rs", ".sh", ".ps1",
                ".tex", ".rst", ".rtf", ".graphql", ".proto", ".jsonl", ".svg",
                ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff", ".tif", ".heic", ".avif")
_OFIS_YEDEK = (".xlsx", ".xlsm", ".xls", ".ods", ".pptx", ".csv", ".tsv", ".html", ".htm", ".epub", ".ipynb")

try:
    _bu_dizin = str(Path(__file__).resolve().parent)
    if _bu_dizin not in sys.path:
        sys.path.insert(0, _bu_dizin)
    import metin_donustur as _metin_mod
except Exception:  # pragma: no cover - izole kopya
    _metin_mod = None
try:
    import ofis_donustur as _ofis_mod
except Exception:  # pragma: no cover
    _ofis_mod = None

METIN_DESTEKLENEN = tuple(getattr(_metin_mod, "DESTEKLENEN", ()) or _METIN_YEDEK)
OFIS_EXTS = tuple(getattr(_ofis_mod, "DESTEKLENEN", ()) or _OFIS_YEDEK)
SUPPORTED_EXTS = tuple(dict.fromkeys((".pdf", ".py", ".zip") + METIN_DESTEKLENEN))
# gizlilik_tara.dosya_denetle bu ofis uzantilarinda uygulanir; .xls eski OLE basligi normaldir -> HARIC
OFIS_DENETLE_EXTS = (".xlsx", ".xlsm", ".pptx", ".csv", ".tsv", ".html", ".htm", ".epub", ".ipynb", ".ods")


# --------------------------------------------------------------------------- #
# Yardimcilar
# --------------------------------------------------------------------------- #
def now_str() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def iso_now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def safe_print(text: str) -> None:
    try:
        print(text, flush=True)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        print(text.encode(enc, errors="replace").decode(enc, errors="replace"), flush=True)


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _replace(src: Path, dst: Path) -> None:
    last: Exception | None = None
    for i in range(5):
        try:
            os.replace(src, dst)
            return
        except PermissionError as e:  # Windows'ta gecici kilit olabilir
            last = e
            time.sleep(0.1 * (i + 1))
    if last is not None:
        raise last


def atomic_write_json(path: Path, obj) -> None:
    """tmp dosyaya yaz + os.replace ile atomik gecis."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp.{os.getpid()}")
    data = json.dumps(obj, ensure_ascii=False, indent=1)
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(data)
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            pass
    try:
        _replace(tmp, path)
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def unique_dest(folder: Path, name: str) -> Path:
    """folder/name bos degilse name_2, name_3 ... bulur."""
    folder.mkdir(parents=True, exist_ok=True)
    if not (folder / name).exists():
        return folder / name
    p = Path(name)
    stem, suf = p.stem, p.suffix
    i = 2
    while True:
        cand = folder / f"{stem}_{i}{suf}"
        if not cand.exists():
            return cand
        i += 1


def move_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))


def _load_helper(name: str):
    """scripts/<name>.py yardimci modulunu lazy yukle (bulunamazsa/bozuksa None; stdlib)."""
    try:
        return importlib.import_module(name)
    except Exception:
        pass
    try:
        here = str(Path(__file__).resolve().parent)
        if here not in sys.path:
            sys.path.insert(0, here)
        return importlib.import_module(name)
    except Exception:
        return None


def _slugify_fallback(name: str) -> str:
    """metin_donustur.slugify yoksa ayni kuralin kucuk kopyasi (TR harfler -> ASCII)."""
    tr = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
                        "Ç": "c", "Ğ": "g", "İ": "i", "Ö": "o", "Ş": "s", "Ü": "u"})
    import unicodedata
    s = (name or "").strip().lower().translate(tr)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "belge"


def count_lines(path: Path) -> int:
    if not path.is_file():
        return 0
    try:
        n = 0
        last = b"\n"
        with open(path, "rb") as f:
            while True:
                b = f.read(1 << 20)
                if not b:
                    break
                n += b.count(b"\n")
                last = b[-1:]
        if last not in (b"\n", b"\r"):
            n += 1
        return n
    except OSError:
        return 0


# --------------------------------------------------------------------------- #
# Kilit (single-instance)
# --------------------------------------------------------------------------- #
def pid_alive(pid) -> bool:
    """Windows + Linux uyumlu: pid canli mi? (Windows'ta os.kill(pid,0) kullanilmaz)"""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            k32.GetExitCodeProcess.restype = wintypes.BOOL
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            k32.CloseHandle.restype = wintypes.BOOL
            h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not h:
                # 5 = ERROR_ACCESS_DENIED: surec var ama yetki yok -> canli say
                return ctypes.get_last_error() == 5
            try:
                code = wintypes.DWORD(0)
                if k32.GetExitCodeProcess(h, ctypes.byref(code)):
                    return code.value == STILL_ACTIVE
                return False
            finally:
                k32.CloseHandle(h)
        except Exception:
            return False
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


class LockHeld(Exception):
    def __init__(self, pid=None, started_at=None, host=None):
        super().__init__(f"baska kosu aktif (pid={pid})")
        self.pid = pid
        self.started_at = started_at
        self.host = host


def lock_path(logs_dir: Path) -> Path:
    return logs_dir / "grind.lock"


def acquire_lock(logs_dir: Path) -> Path:
    """grind.lock olusturur. Canli pid varsa LockHeld firlatir; bayat kilit ezilir."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    path = lock_path(logs_dir)
    payload = {"pid": os.getpid(), "started_at": iso_now(), "host": socket.gethostname()}
    blob = json.dumps(payload, ensure_ascii=False, indent=1)
    for _ in range(3):
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            info = load_json(path, {})
            if not isinstance(info, dict):
                info = {}
            pid = info.get("pid")
            if pid_alive(pid):
                raise LockHeld(pid, info.get("started_at"), info.get("host"))
            # bayat kilit (pid yok / surec olmus / bozuk json) -> sil, yeniden dene
            try:
                path.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                time.sleep(0.1)
            continue
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(blob)
        except Exception:
            try:
                path.unlink()
            except OSError:
                pass
            raise
        return path
    info = load_json(path, {})
    if not isinstance(info, dict):
        info = {}
    raise LockHeld(info.get("pid"), info.get("started_at"), info.get("host"))


def release_lock(logs_dir: Path) -> None:
    """Yalnizca kendi pid'imize ait kilidi siler."""
    path = lock_path(logs_dir)
    info = load_json(path, None)
    if isinstance(info, dict) and info.get("pid") not in (None, os.getpid()):
        return
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass


# --------------------------------------------------------------------------- #
# Log (kalici + rotasyon)
# --------------------------------------------------------------------------- #
class GrindLog:
    def __init__(self, path: Path, echo: bool = True):
        self.path = path
        self.echo = echo

    def rotate_if_needed(self) -> None:
        try:
            if self.path.exists() and self.path.stat().st_size > LOG_MAX_BYTES:
                rot = self.path.with_name(self.path.name + ".1")
                if rot.exists():
                    rot.unlink()
                os.replace(self.path, rot)
        except OSError:
            pass

    def write(self, msg: str, tag: str = "") -> None:
        self.rotate_if_needed()
        text = msg.rstrip("\r\n")
        line = f"{now_str()} {tag + ' ' if tag else ''}{text}"
        try:
            with open(self.path, "a", encoding="utf-8", newline="\n") as f:
                f.write(line + "\n")
        except OSError:
            pass
        if self.echo and not text.startswith("    | "):
            safe_print(line)


# --------------------------------------------------------------------------- #
# Alt surec kosucusu (zaman asimi + satir satir log + surec agaci oldurme)
# --------------------------------------------------------------------------- #
def kill_tree(proc: subprocess.Popen) -> None:
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=20)
        else:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                proc.kill()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def run_script(script: Path, args, env: dict, timeout_s: float, log: GrindLog, tag: str = "") -> dict:
    """Asama scriptini ayni python (sys.executable) ile mutlak yoldan kosar."""
    if not script.is_file():
        return {"ok": False, "rc": None, "note": f"script yok: {script.name}", "error": True}
    cmd = [sys.executable, str(script)] + [str(a) for a in args]
    log.write("komut: " + " ".join(cmd), tag)
    t0 = time.time()
    popen_kw: dict = {}
    if os.name != "nt":
        popen_kw["start_new_session"] = True
    try:
        proc = subprocess.Popen(
            cmd, cwd=str(script.parent), env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1, **popen_kw,
        )
    except OSError as e:
        return {"ok": False, "rc": None, "note": f"baslatilamadi: {e}", "error": True}

    lines_q: queue.Queue = queue.Queue()

    def _reader() -> None:
        try:
            assert proc.stdout is not None
            for ln in proc.stdout:
                lines_q.put(ln.rstrip("\r\n"))
        except Exception:
            pass
        finally:
            lines_q.put(None)

    th = threading.Thread(target=_reader, daemon=True)
    th.start()
    tail: collections.deque = collections.deque(maxlen=6)
    eof = False
    timed_out = False
    exit_seen = None
    deadline = (t0 + timeout_s) if (timeout_s and timeout_s > 0) else None
    rc = None
    try:
        while True:
            while True:
                try:
                    item = lines_q.get_nowait()
                except queue.Empty:
                    break
                if item is None:
                    eof = True
                else:
                    tail.append(item)
                    log.write("    | " + item, tag)
            rc = proc.poll()
            if rc is not None:
                if exit_seen is None:
                    exit_seen = time.time()
                if eof or (time.time() - exit_seen) > 5.0:
                    break
            if deadline is not None and time.time() > deadline:
                timed_out = True
                break
            time.sleep(0.05)
        if timed_out:
            kill_tree(proc)
            try:
                proc.wait(timeout=10)
            except Exception:
                pass
    except KeyboardInterrupt:
        kill_tree(proc)
        try:
            proc.wait(timeout=5)
        except Exception:
            pass
        raise
    finally:
        try:
            th.join(timeout=1.0)
        except Exception:
            pass
        try:
            if proc.stdout is not None:
                proc.stdout.close()
        except Exception:
            pass
    dur = round(time.time() - t0, 3)
    log.write(f"script bitti: {script.name} rc={rc} sure={dur}s" + (" (zaman asimi)" if timed_out else ""), tag)
    if timed_out:
        return {"ok": False, "rc": None, "note": f"zaman asimi ({int(timeout_s)} sn)", "error": True}
    if rc == 0:
        return {"ok": True, "rc": 0, "note": "tamam", "error": False}
    last = ""
    for x in reversed(tail):
        if x.strip():
            last = x.strip()[:160]
            break
    note = f"rc={rc}" + (f" | son satir: {last}" if last else "")
    return {"ok": False, "rc": rc, "note": note, "error": True}


# --------------------------------------------------------------------------- #
# Sayimlar / state
# --------------------------------------------------------------------------- #
def inbox_files(inbox: Path) -> list:
    if not inbox.is_dir():
        return []
    try:
        return sorted((p for p in inbox.iterdir() if p.is_file()), key=lambda p: p.name.lower())
    except OSError:
        return []


def inbox_repo_dirs(inbox: Path) -> list:
    """inbox ust duzey repo adaylari: adi '_' ile baslamayan dizinler (alt klasorler dahil)."""
    if not inbox.is_dir():
        return []
    try:
        return sorted((p for p in inbox.iterdir() if p.is_dir() and not p.name.startswith("_")),
                      key=lambda p: p.name.lower())
    except OSError:
        return []


def inbox_pending_items(inbox: Path) -> list:
    """status sayimi: bekleyen dosyalar + repo klasorleri (underscore klasorler sayilmaz)."""
    return list(inbox_files(inbox)) + list(inbox_repo_dirs(inbox))


def _repo_hedef_slug(space: Path, ad: str) -> str:
    """inbox repo klasoru -> sources/repos/<slug> (repo_donustur slug kurali; cakismada -2, -3...)."""
    kd = _load_helper("kod_donustur")
    md = _load_helper("metin_donustur")
    base = ""
    try:
        if kd is not None and hasattr(kd, "slugify"):
            base = kd.slugify(ad)
        elif md is not None and hasattr(md, "slugify"):
            base = md.slugify(ad)
    except Exception:
        base = ""
    if not base:
        base = _slugify_fallback(ad)
    repos_dir = space / "sources" / "repos"
    cleaned = space / "cleaned"
    i = 1
    while True:
        cand = base if i == 1 else f"{base}-{i}"
        if not (repos_dir / cand).exists() and not (cleaned / cand).exists():
            return cand
        i += 1


def compute_counts(space: Path) -> dict:
    raw = space / "sources" / "raw"
    raw_pdf = 0
    raw_docs = 0
    if raw.is_dir():
        try:
            for p in raw.iterdir():
                if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS:
                    raw_docs += 1
                    if p.suffix.lower() == ".pdf":
                        raw_pdf += 1
        except OSError:
            raw_pdf = raw_docs = 0
    cleaned = space / "cleaned"
    cleaned_md = 0
    if cleaned.is_dir():
        try:
            cleaned_md = sum(1 for p in cleaned.rglob("*.md") if p.is_file())
        except OSError:
            cleaned_md = 0
    vec = space / "index" / "vector"
    chunks = count_lines(vec / "_all.meta.jsonl")
    if chunks == 0 and vec.is_dir():
        try:
            for p in vec.glob("*.meta.jsonl"):
                if p.name != "_all.meta.jsonl":
                    chunks += count_lines(p)
        except OSError:
            pass
    logs = space / "outputs" / "logs"
    entities = count_lines(logs / "graph_entities_clean.jsonl") or count_lines(logs / "graph_entities.jsonl")
    cards = count_lines(space / "index" / "fact_cards" / "cards.jsonl")
    return {"raw_pdf": raw_pdf, "raw_docs": raw_docs, "cleaned_md": cleaned_md, "chunks": chunks,
            "entities": entities, "cards": cards}


def cleaned_books(space: Path) -> list:
    """cleaned/<slug>/<slug>.md olan kitaplarin adlari (build_vector_index ile ayni kural)."""
    cd = space / "cleaned"
    if not cd.is_dir():
        return []
    out = []
    try:
        for d in cd.iterdir():
            if d.is_dir() and (d / f"{d.name}.md").is_file():
                out.append(d.name)
    except OSError:
        return []
    return sorted(out)


def state_path(space: Path) -> Path:
    return space / "outputs" / "logs" / "grind_state.json"


def load_state(space: Path) -> dict:
    st = load_json(state_path(space), {})
    if not isinstance(st, dict):
        st = {}
    if not isinstance(st.get("recent_errors"), list):
        st["recent_errors"] = []
    return st


def save_state(space: Path, state: dict) -> None:
    atomic_write_json(state_path(space), state)


def build_status(ctx: "Ctx", cycle: int, results: dict, current_stage, recent_errors: list) -> dict:
    return {
        "updated_at": iso_now(),
        "pid": os.getpid(),
        "cycle": cycle,
        "mode": ctx.mode,
        "stages": results,
        "inbox_pending": len(inbox_pending_items(ctx.inbox)),
        "counts": compute_counts(ctx.space),
        "recent_errors": list(recent_errors)[-5:],
        "current_stage": current_stage,
    }


def write_status(ctx: "Ctx", cycle: int, results: dict, current_stage, recent_errors: list) -> dict:
    st = build_status(ctx, cycle, results, current_stage, recent_errors)
    atomic_write_json(ctx.logs_dir / "grind_status.json", st)
    return st


# --------------------------------------------------------------------------- #
# Asamalar
# --------------------------------------------------------------------------- #
class Ctx:
    def __init__(self, space: Path, inbox: Path, logs_dir: Path, scripts_dir: Path,
                 args: argparse.Namespace, stages: list, mode: str, log: GrindLog, env: dict, timeout: float):
        self.space = space
        self.inbox = inbox
        self.logs_dir = logs_dir
        self.scripts_dir = scripts_dir
        self.args = args
        self.stages = stages
        self.mode = mode
        self.log = log
        self.env = env
        self.timeout = timeout


def _skip(flag: str) -> dict:
    return {"ok": True, "rc": None, "note": f"atlandi ({flag})", "error": False}


def _docx_imzasi_gecerli(path: Path) -> tuple:
    """(gecerli_mi, neden): zip imzasi (PK) + word/document.xml var mi."""
    try:
        with open(path, "rb") as f:
            head = f.read(4)
    except OSError as e:
        return False, f"okunamadi: {e}"
    if not head.startswith(b"PK"):
        return False, "zip imzasi yok"
    try:
        with zipfile.ZipFile(path) as z:
            if "word/document.xml" not in z.namelist():
                return False, "word/document.xml yok"
    except zipfile.BadZipFile:
        return False, "zip okunamadi"
    except OSError as e:
        return False, f"zip okunamadi: {e}"
    return True, ""


def stage_intake(ctx: Ctx, state: dict, results: dict, cycle_no: int) -> dict:
    """inbox ust duzey ogeleri: on kontroller -> sha256 dedupe -> sources/raw; repo/zip -> sources/repos.

    7. tur: taninmayan uzantilar da sources/raw'a kabul edilir (metin_donustur ikili katalog yazar);
    `.zip` guvenli acilir (repo_donustur.zip_coz) -> sources/repos/<slug>/ + arsiv <slug>.zip.
    `_desteklenmeyen` klasoru kullanilmaz (eski klasore dokunulmaz); note'daki `desteklenmeyen=0`
    alani geriye uyum icin korunur.
    """
    inbox = ctx.inbox
    tag = f"[tur {cycle_no}]"
    log = ctx.log
    if not inbox.is_dir():
        log.write(f"intake: inbox yok, bos gecildi: {inbox}", tag)
        return {"ok": True, "rc": 0, "note": "inbox yok, bos", "error": False}
    files = inbox_files(inbox)
    repo_dirs = inbox_repo_dirs(inbox)
    if not files and not repo_dirs:
        log.write("intake: inbox bos", tag)
        return {"ok": True, "rc": 0, "note": "bos", "error": False}

    space = ctx.space
    raw = space / "sources" / "raw"
    onkontrol = raw / "rejected" / "on_kontrol"
    gizli_dir = raw / "rejected" / "gizli"
    repos_dir = space / "sources" / "repos"
    kopyalar = inbox / "_kopyalar"
    raw.mkdir(parents=True, exist_ok=True)

    # lazy yardimcilar (modul yoksa eski minimal kontroller devrede kalir)
    giz = _load_helper("gizlilik_tara")
    mt = _load_helper("metin_donustur")
    of = _load_helper("ofis_donustur")
    kd = _load_helper("kod_donustur")
    rd = _load_helper("repo_donustur")
    if mt is None:
        mt_destek = set(METIN_DESTEKLENEN)
        uzantisiz_adlar = frozenset()
    else:
        mt_destek = set(getattr(mt, "DESTEKLENEN", ()) or METIN_DESTEKLENEN)
        uzantisiz_adlar = frozenset(getattr(mt, "UZANTISIZ_ADLAR", ()) or ())

    n = {"alinan": 0, "kopya": 0, "red": 0, "desteklenmeyen": 0, "repo": 0, "hata": 0}
    known_hashes = None  # {sha256: raw_dosya_adi} - ilk desteklenen dosyada tembel kurulur
    if repo_dirs:
        log.write(f"intake: {len(files)} dosya + {len(repo_dirs)} repo klasoru bulundu", tag)
    else:
        log.write(f"intake: {len(files)} dosya bulundu", tag)

    def reddet(src: Path, neden: str, gizli: bool = False) -> None:
        hedef = gizli_dir if gizli else onkontrol
        dst = unique_dest(hedef, src.name)
        move_file(src, dst)
        n["red"] += 1
        if gizli:
            log.write(f"intake: RED gizli: {src.name} ({neden}) -> rejected/gizli/{dst.name}", tag)
        else:
            log.write(f"intake: RED {neden}: {src.name} -> rejected/on_kontrol/{dst.name}", tag)

    # 1) repo klasorleri: inbox/<klasor> -> sources/repos/<slug>/ (alt klasorler dahil tasinir)
    for kaynak in repo_dirs:
        try:
            slug = _repo_hedef_slug(space, kaynak.name)
            repos_dir.mkdir(parents=True, exist_ok=True)
            dst = repos_dir / slug
            shutil.move(str(kaynak), str(dst))
            n["repo"] += 1
            log.write(f"intake: repo alindi: {kaynak.name} -> sources/repos/{slug}/", tag)
        except Exception as e:
            n["hata"] += 1
            log.write(f"intake: HATA repo {kaynak.name}: {type(e).__name__}: {e}", tag)

    # 2) dosyalar
    for src in files:
        try:
            # 2.0 gizli dosya adlari (.env, id_rsa, *.pem ...): icerik okunmadan red
            if giz is not None and hasattr(giz, "dosya_adi_reddi"):
                try:
                    gizli_mi, gizli_neden = giz.dosya_adi_reddi(src)
                except Exception:
                    gizli_mi, gizli_neden = False, ""
                if gizli_mi:
                    reddet(src, gizli_neden or "gizli dosya adi", gizli=True)
                    continue

            ext = src.suffix.lower()
            uzantisiz_metin = bool(uzantisiz_adlar and src.name.casefold() in uzantisiz_adlar)
            bilinmeyen = (ext not in SUPPORTED_EXTS) and not uzantisiz_metin

            try:
                size = src.stat().st_size
            except OSError as e:
                raise RuntimeError(f"boyut okunamadi: {e}") from e

            if size == 0:
                reddet(src, "bos dosya (0 byte)")
                continue

            uyarilar = []
            red_neden = None
            zip_sonuc = None
            if ext == ".pdf":
                with open(src, "rb") as f:
                    head = f.read(1024)
                if b"%PDF-" not in head:
                    red_neden = "PDF imzasi yok"
            elif ext == ".zip":
                if rd is None or not hasattr(rd, "zip_coz"):
                    red_neden = "zip destegi yok (repo_donustur.zip_coz bulunamadi)"
                else:
                    slug = _repo_hedef_slug(space, src.stem)
                    hedef = repos_dir / slug
                    try:
                        zip_sonuc = rd.zip_coz(src, hedef)
                        zip_sonuc["_slug"] = slug
                        zip_sonuc["_hedef"] = hedef
                    except ValueError as e:
                        shutil.rmtree(hedef, ignore_errors=True)  # yarim kalan hedef klasoru temizle
                        red_neden = f"gecersiz zip ({e})"
                    except Exception:
                        shutil.rmtree(hedef, ignore_errors=True)
                        raise
            elif ext == ".docx":
                if mt is not None and hasattr(mt, "intake_dogrula"):
                    kabul, neden = mt.intake_dogrula(src)
                    if not kabul:
                        red_neden = f"DOCX gecersiz ({neden})"
                else:
                    ok_docx, neden = _docx_imzasi_gecerli(src)
                    if not ok_docx:
                        red_neden = f"DOCX gecersiz ({neden})"
            elif ext == ".py":
                text = ""
                try:
                    if kd is not None and hasattr(kd, "kaynak_oku"):
                        text, _enc = kd.kaynak_oku(src)
                    else:
                        text = src.read_text(encoding="utf-8")
                except (ValueError, UnicodeDecodeError) as e:
                    red_neden = f"gecersiz Python ({e})"
                if red_neden is None:
                    if not text.strip():
                        red_neden = "bos dosya (yalniz bosluk)"
                    else:
                        try:
                            ast.parse(text)
                        except SyntaxError as e:
                            red_neden = f"gecersiz Python (SyntaxError: satir {e.lineno})"
            elif ext in OFIS_EXTS:
                if of is not None and hasattr(of, "intake_dogrula"):
                    kabul, neden = of.intake_dogrula(src)
                    if not kabul:
                        red_neden = f"ofis gecersiz ({neden})"
                # .xls HARIC: eski OLE basligi normaldir; denetim yalniz yeni ofis uzantilarinda
                if (red_neden is None and ext in OFIS_DENETLE_EXTS
                        and giz is not None and hasattr(giz, "dosya_denetle")):
                    try:
                        denetim = giz.dosya_denetle(src)
                    except Exception:
                        denetim = {}
                    if isinstance(denetim, dict):
                        if denetim.get("karar") == "red":
                            red_neden = f"on kontrol: {denetim.get('neden') or 'red'}"
                        elif denetim.get("uyarilar"):
                            uyarilar = [str(x) for x in denetim.get("uyarilar") or []]
            elif (ext in mt_destek or ext in (".txt", ".md") or uzantisiz_metin):
                # temel metin + genel metin + gorseller (metin_donustur.intake_dogrula)
                if mt is not None and hasattr(mt, "intake_dogrula"):
                    kabul, neden = mt.intake_dogrula(src)
                    if not kabul:
                        red_neden = neden
                elif ext in (".txt", ".md"):  # yalniz bosluktan olusan icerik bos sayilir
                    try:
                        data = src.read_bytes()
                    except OSError as e:
                        raise RuntimeError(f"okunamadi: {e}") from e
                    if not data.strip():
                        red_neden = "bos dosya (yalniz bosluk)"
            # else: bilinmeyen uzanti -> on kontrol yok; sources/raw'a kabul (ikili katalog adayi)

            if red_neden:
                reddet(src, red_neden)
                continue
            for u in uyarilar:
                log.write(f"intake: UYARI {src.name}: {u}", tag)

            if ext == ".zip" and zip_sonuc is not None:
                slug = zip_sonuc["_slug"]
                hedef = zip_sonuc["_hedef"]
                try:
                    repos_dir.mkdir(parents=True, exist_ok=True)
                    arsiv = repos_dir / f"{slug}.zip"
                    if arsiv.exists():
                        arsiv = unique_dest(repos_dir, f"{slug}.zip")
                    move_file(src, arsiv)  # zip sources/raw'a DUSMEZ; repo klasorunun yanina arsivlenir
                except Exception:
                    shutil.rmtree(hedef, ignore_errors=True)
                    raise
                n["repo"] += 1
                atlanan = zip_sonuc.get("atlanan") or []
                log.write(
                    f"intake: zip alindi: {src.name} -> sources/repos/{slug}/ "
                    f"({zip_sonuc.get('dosya', 0)} dosya, {zip_sonuc.get('bayt', 0)} bayt, "
                    f"kok_kirpildi={bool(zip_sonuc.get('kok_kirpildi'))}"
                    + (f", atlanan={len(atlanan)}" if atlanan else "")
                    + f"; arsiv: sources/repos/{arsiv.name})", tag)
                continue

            digest = sha256_file(src)
            if known_hashes is None:
                known_hashes = {}
                for p in sorted(raw.iterdir()):
                    if p.is_file():
                        try:
                            known_hashes.setdefault(sha256_file(p), p.name)
                        except OSError:
                            pass
                log.write(f"intake: mevcut {len(known_hashes)} dosya ozeti tarandi", tag)

            if digest in known_hashes:
                dst = unique_dest(kopyalar, src.name)
                move_file(src, dst)
                n["kopya"] += 1
                log.write(f"intake: kopya, atla: {src.name} (ayni icerik: {known_hashes[digest]}) -> _kopyalar/{dst.name}", tag)
                continue

            dst = raw / src.name
            if dst.exists():
                dst = unique_dest(raw, src.name)
                log.write(f"intake: ad cakismasi: {src.name} -> {dst.name}", tag)
            move_file(src, dst)
            known_hashes[digest] = dst.name
            n["alinan"] += 1
            if bilinmeyen:
                log.write(f"intake: alindi (bilinmeyen uzanti, ikili katalog adayi): {src.name} -> "
                          f"sources/raw/{dst.name} (sha256={digest[:12]})", tag)
            else:
                log.write(f"intake: alindi: {src.name} -> sources/raw/{dst.name} (sha256={digest[:12]})", tag)
        except Exception as e:
            n["hata"] += 1
            log.write(f"intake: HATA {src.name}: {type(e).__name__}: {e}", tag)

    note = (f"alinan={n['alinan']} kopya={n['kopya']} red={n['red']} "
            f"desteklenmeyen={n['desteklenmeyen']}")
    if n["repo"]:
        note += f" repo={n['repo']}"
    if n["hata"]:
        note += f" hata={n['hata']}"
        return {"ok": False, "rc": 1, "note": note, "error": True}
    return {"ok": True, "rc": 0, "note": note, "error": False}


def _script_stage(script_name: str):
    def _run(ctx: Ctx, state: dict, results: dict, cycle_no: int) -> dict:
        return run_script(ctx.scripts_dir / script_name, [], ctx.env, ctx.timeout, ctx.log, f"[tur {cycle_no}]")
    return _run


stage_verify = _script_stage("korpus_zemin.py")


def _alt_adimlari_birlestir(parcalar: list) -> dict:
    """[(etiket, sonuc)] -> tek asama sonucu: hepsi ok ise 'tamam', degilse 'etiket: not | ...'."""
    if all(r.get("ok") for _e, r in parcalar):
        return {"ok": True, "rc": 0, "note": "tamam", "error": False}
    parts = [f"{et}: {r.get('note', '')}" for et, r in parcalar if not r.get("ok")]
    rc = None
    for _et, r in parcalar:
        if not r.get("ok") and r.get("rc") not in (None, 0):
            rc = r.get("rc")
            break
    error = any(bool(r.get("error")) for _et, r in parcalar if not r.get("ok"))
    return {"ok": False, "rc": rc, "note": " | ".join(parts) or "hata", "error": error}


def stage_norm(ctx: Ctx, state: dict, results: dict, cycle_no: int) -> dict:
    """graf_norm.py ardindan kanit_sayfa.py <space> (varsa). Sonuc tek 'norm' kaydinda birlesir."""
    tag = f"[tur {cycle_no}]"
    r_norm = run_script(ctx.scripts_dir / "graf_norm.py", [], ctx.env, ctx.timeout, ctx.log, tag)
    if not r_norm.get("ok"):
        return r_norm
    kanit = ctx.scripts_dir / "kanit_sayfa.py"
    if not kanit.is_file():
        return r_norm
    r_kanit = run_script(kanit, [str(ctx.space)], ctx.env, ctx.timeout, ctx.log, tag)
    if r_kanit.get("ok"):
        return {"ok": True, "rc": 0, "note": "tamam", "error": False}
    return {"ok": False, "rc": r_kanit.get("rc"),
            "note": f"norm: {r_norm.get('note', 'tamam')} | kanit: {r_kanit.get('note', '')}",
            "error": bool(r_kanit.get("error"))}


def stage_convert(ctx: Ctx, state: dict, results: dict, cycle_no: int) -> dict:
    """PDF (marker_runner) + metin/ofis/docx (metin_donustur) + .py (kod_donustur) + repo (repo_donustur).

    Alt adimlar sirayla denenir; biri hata verse digerleri kosar. kod_donustur.py /
    repo_donustur.py scripti yoksa atlanir (hata sayilmaz). Sonuc tek 'convert' kaydinda
    birlesir: hepsi basariliysa note='tamam', degilse hatali alt adimlar
    'pdf: ... | metin: ... | kod: ... | repo: ...' biciminde raporlanir.
    """
    tag = f"[tur {cycle_no}]"
    parcalar = []
    r_pdf = run_script(ctx.scripts_dir / "marker_runner.py", [], ctx.env, ctx.timeout, ctx.log, tag)
    parcalar.append(("pdf", r_pdf))
    r_txt = run_script(ctx.scripts_dir / "metin_donustur.py", [str(ctx.space)], ctx.env,
                       ctx.timeout, ctx.log, tag)
    parcalar.append(("metin", r_txt))
    for etiket, ad in (("kod", "kod_donustur.py"), ("repo", "repo_donustur.py")):
        script = ctx.scripts_dir / ad
        if script.is_file():
            parcalar.append((etiket, run_script(script, [str(ctx.space)], ctx.env, ctx.timeout, ctx.log, tag)))
    return _alt_adimlari_birlestir(parcalar)


def stage_vector(ctx: Ctx, state: dict, results: dict, cycle_no: int) -> dict:
    if ctx.args.skip_vector:
        return _skip("--skip-vector")
    return run_script(ctx.scripts_dir / "build_vector_index.py", [], ctx.env, ctx.timeout, ctx.log, f"[tur {cycle_no}]")


def stage_graph(ctx: Ctx, state: dict, results: dict, cycle_no: int) -> dict:
    if ctx.args.skip_graph:
        return _skip("--skip-graph")
    vec = results.get("vector")
    if vec is not None and not vec.get("ok"):
        # vector denendi ve basarisiz oldu -> graf eski vektor uzerinden yanlis kurulmasin
        return {"ok": False, "rc": None, "note": "atlandi: vector basarisiz", "error": False}
    cmd_args = ["--batch-size", str(BATCH_SIZE), "--workers", str(ctx.args.workers)]
    return run_script(ctx.scripts_dir / "batch_extract.py", cmd_args, ctx.env, ctx.timeout, ctx.log, f"[tur {cycle_no}]")


def cleaned_md_hashes(space: Path) -> dict:
    """{slug: sha1(cleaned/<slug>/<slug>.md)} — kart tazelik karsilastirmasi icin."""
    out = {}
    for slug in cleaned_books(space):
        p = space / "cleaned" / slug / f"{slug}.md"
        try:
            out[slug] = hashlib.sha1(p.read_bytes()).hexdigest()
        except OSError:
            pass
    return out


def stage_cards(ctx: Ctx, state: dict, results: dict, cycle_no: int) -> dict:
    """Kartlar TAM yeniden uretilir (~11 dk): (a) yeni eser, (b) cleaned md sha1 degisti, (c) cards.npy yok.

    Basari: build_fact_cards.py ardindan kart_sayfa.py <space> (varsa); state["cards"] =
    {books, hashes, built_at}. Eski state'te `hashes` yoksa geriye uyum: yeni eser yoksa
    "gerek yok"; ilk kez temel alirken hashes de yazilir.
    """
    if ctx.args.skip_cards:
        return _skip("--skip-cards")
    space = ctx.space
    npy = space / "index" / "fact_cards" / "cards.npy"
    js = space / "index" / "fact_cards" / "cards.jsonl"
    cards_state = state.get("cards") if isinstance(state.get("cards"), dict) else None
    baseline = cards_state.get("books") if isinstance(cards_state, dict) else None
    if not isinstance(baseline, list):
        baseline = None
    old_hashes = cards_state.get("hashes") if isinstance(cards_state, dict) else None
    if not isinstance(old_hashes, dict):
        old_hashes = None
    current = cleaned_books(space)
    cur_hashes = cleaned_md_hashes(space)

    reason = ""
    if not npy.is_file() or npy.stat().st_size == 0:
        reason = "cards.npy yok"
    elif not js.is_file():
        reason = "cards.jsonl yok"
    elif baseline is None:
        # Mevcut kartlar korunur; ancak cleaned md'ler cards.npy'den daha yeniyse kartlar bayat
        # olabilir (araya kitap eklendiyse) -> yeniden uret.
        newest_md = 0.0
        try:
            for md in (space / "cleaned").glob("*/*.md"):
                try:
                    newest_md = max(newest_md, md.stat().st_mtime)
                except OSError:
                    pass
        except OSError:
            pass
        if newest_md > npy.stat().st_mtime + 1.0:
            reason = "kartlar bayat (cleaned md cards.npy'den yeni)"
        else:
            # mevcut kartlar korunur; bu kitap listesi + md ozetleri temel alinir
            state["cards"] = {"books": current, "hashes": cur_hashes, "built_at": iso_now()}
            save_state(space, state)
            return {"ok": True, "rc": None, "note": f"gerek yok (temel alindi: {len(current)} kitap)", "error": False}
    else:
        new_books = sorted(set(current) - set(baseline))
        if new_books:
            reason = "yeni kitap: " + ", ".join(new_books[:3]) + (" ..." if len(new_books) > 3 else "")
        elif old_hashes is not None:
            changed = sorted(s for s in current if old_hashes.get(s) != cur_hashes.get(s))
            if changed:
                reason = "md degisti: " + ", ".join(changed[:3]) + (" ..." if len(changed) > 3 else "")

    if not reason:
        return {"ok": True, "rc": None, "note": "gerek yok (yeni kitap/md degisikligi yok)", "error": False}

    tag = f"[tur {cycle_no}]"
    ctx.log.write(f"cards: calisiyor ({reason})", tag)
    res = run_script(ctx.scripts_dir / "build_fact_cards.py", [], ctx.env, ctx.timeout, ctx.log, tag)
    if not res.get("ok"):
        return res
    kart = ctx.scripts_dir / "kart_sayfa.py"
    if kart.is_file():
        r_kart = run_script(kart, [str(space)], ctx.env, ctx.timeout, ctx.log, tag)
        if not r_kart.get("ok"):
            return {"ok": False, "rc": r_kart.get("rc"),
                    "note": f"kart: {res.get('note', 'tamam')} | kart_sayfa: {r_kart.get('note', '')}",
                    "error": bool(r_kart.get("error"))}
    state["cards"] = {"books": cleaned_books(space), "hashes": cleaned_md_hashes(space), "built_at": iso_now()}
    save_state(space, state)
    res["note"] = f"yeniden uretildi ({reason})"
    return res


def stage_pack(ctx: Ctx, state: dict, results: dict, cycle_no: int) -> dict:
    script = ctx.scripts_dir / "space_pack.py"
    if not script.is_file():
        return {"ok": True, "rc": None, "note": "space_pack.py yok, atlandi", "error": False}
    return run_script(script, [str(ctx.space)], ctx.env, ctx.timeout, ctx.log, f"[tur {cycle_no}]")


STAGES = {
    "intake": stage_intake,
    "verify": stage_verify,
    "convert": stage_convert,
    "vector": stage_vector,
    "graph": stage_graph,
    "norm": stage_norm,
    "cards": stage_cards,
    "pack": stage_pack,
}


# --------------------------------------------------------------------------- #
# Tur / dongu
# --------------------------------------------------------------------------- #
def run_cycle(ctx: Ctx, cycle_no: int) -> None:
    tag = f"[tur {cycle_no}]"
    log = ctx.log
    state = load_state(ctx.space)
    state["cycle"] = cycle_no
    state["last_cycle_at"] = iso_now()
    save_state(ctx.space, state)
    results: dict = {}
    want_status = "status" in ctx.stages

    def heartbeat(cur):
        if not want_status:
            return
        try:
            write_status(ctx, cycle_no, results, cur, state["recent_errors"])
        except Exception as e:  # heartbeat asla turu oldurmez
            log.write(f"status: heartbeat yazilamadi: {type(e).__name__}: {e}", tag)

    def add_error(name: str, rc, note: str) -> None:
        state["recent_errors"] = (state["recent_errors"] + [
            {"at": iso_now(), "cycle": cycle_no, "stage": name, "rc": rc, "note": note}
        ])[-5:]
        save_state(ctx.space, state)

    log.write(f"tur {cycle_no} basladi | asamalar: {','.join(ctx.stages)}", tag)

    for name in ctx.stages:
        if name == "status":
            started = iso_now()
            t0 = time.time()
            dur = round(time.time() - t0, 3)
            results["status"] = {"ok": True, "started": started, "duration_s": dur, "rc": 0,
                                 "note": "grind_status.json yazildi"}
            if want_status:
                write_status(ctx, cycle_no, results, None, state["recent_errors"])
            log.write(f"status: OK | sure={dur}s -> {ctx.logs_dir / 'grind_status.json'}", tag)
            continue

        heartbeat(name)
        log.write(f"{name}: basliyor", tag)
        started = iso_now()
        t0 = time.time()
        try:
            res = STAGES[name](ctx, state, results, cycle_no)
        except KeyboardInterrupt:
            entry = {"ok": False, "started": started, "duration_s": round(time.time() - t0, 3),
                     "rc": None, "note": "kesildi (CTRL-C)"}
            results[name] = entry
            add_error(name, None, entry["note"])
            heartbeat(None)
            log.write(f"{name}: KESILDI (CTRL-C)", tag)
            raise
        except Exception as e:
            res = {"ok": False, "rc": None, "note": f"istisna: {type(e).__name__}: {e}", "error": True}
        dur = round(time.time() - t0, 3)
        entry = {"ok": bool(res.get("ok")), "started": started, "duration_s": dur,
                 "rc": res.get("rc"), "note": str(res.get("note", ""))}
        results[name] = entry
        log.write(f"{name}: {'OK' if entry['ok'] else 'HATA'} | sure={dur}s rc={entry['rc']} | {entry['note']}", tag)
        if res.get("error"):
            add_error(name, entry["rc"], entry["note"])

    save_state(ctx.space, state)
    log.write(f"tur {cycle_no} bitti", tag)


def run_loop(ctx: Ctx) -> int:
    state = load_state(ctx.space)
    try:
        start_cycle = int(state.get("cycle") or 0)
    except Exception:
        start_cycle = 0
    if ctx.mode == "once":
        total = 1
    else:
        total = ctx.args.max_cycles if (ctx.args.max_cycles and ctx.args.max_cycles > 0) else None
    i = 0
    while True:
        if total is not None and i >= total:
            break
        cycle_no = start_cycle + i + 1
        try:
            run_cycle(ctx, cycle_no)
        except KeyboardInterrupt:
            raise
        except Exception as e:  # beklenmeyen hata: turu logla, watch devam eder
            ctx.log.write(f"[tur {cycle_no}] BEKLENMEYEN HATA: {type(e).__name__}: {e}")
        i += 1
        if total is not None and i >= total:
            break
        if ctx.mode == "watch":
            time.sleep(max(0.0, float(ctx.args.poll)))
    return 0


# --------------------------------------------------------------------------- #
# --status
# --------------------------------------------------------------------------- #
def cmd_status(space: Path, inbox: Path) -> int:
    logs_dir = space / "outputs" / "logs"
    status_file = logs_dir / "grind_status.json"
    lines = [f"KOVAN ogutucu durum: {space}"]
    st = load_json(status_file, None)
    if isinstance(st, dict):
        lines.append(f"  son guncelleme: {st.get('updated_at')} | pid={st.get('pid')} | "
                     f"tur={st.get('cycle')} | mod={st.get('mode')}")
        stages = st.get("stages") if isinstance(st.get("stages"), dict) else {}
        lines.append("  asamalar (son tur):")
        if stages:
            for name, e in stages.items():
                if isinstance(e, dict):
                    lines.append(f"    {name:<8} {'OK' if e.get('ok') else 'HATA'} sure={e.get('duration_s')}s "
                                 f"rc={e.get('rc')} not={e.get('note', '')}")
        else:
            lines.append("    (henuz asama kaydi yok)")
        c = st.get("counts") if isinstance(st.get("counts"), dict) else {}
        lines.append("  sayimlar: " + " ".join(f"{k}={c.get(k, 0)}" for k in
                                                ("raw_pdf", "raw_docs", "cleaned_md", "chunks", "entities", "cards")))
        errs = st.get("recent_errors") if isinstance(st.get("recent_errors"), list) else []
        lines.append(f"  son hatalar ({len(errs)}):")
        for er in errs:
            if isinstance(er, dict):
                lines.append(f"    - {er.get('at')} tur={er.get('cycle')} {er.get('stage')} "
                             f"rc={er.get('rc')} {er.get('note')}")
            else:
                lines.append(f"    - {er}")
        if st.get("current_stage"):
            lines.append(f"  su an calisan asama: {st.get('current_stage')}")
    else:
        lines.append("  grind_status.json henuz yok (henuz kosu yapilmamis).")
        c = compute_counts(space)
        lines.append("  canli sayimlar: " + " ".join(f"{k}={c.get(k, 0)}" for k in
                                                    ("raw_pdf", "raw_docs", "cleaned_md", "chunks", "entities", "cards")))

    pend = inbox_pending_items(inbox)
    if inbox.is_dir():
        lines.append(f"  inbox: {inbox} | bekleyen: {len(pend)} (dosya + repo klasoru)")
        for p in pend[:20]:
            lines.append(f"    - {p.name}{'/' if p.is_dir() else ''}")
        if len(pend) > 20:
            lines.append(f"    ... (+{len(pend) - 20} oge)")
    else:
        lines.append(f"  inbox: {inbox} | yok (bekleyen: 0)")

    lock = lock_path(logs_dir)
    if lock.exists():
        info = load_json(lock, {})
        pid = info.get("pid") if isinstance(info, dict) else None
        lines.append(f"  kilit: VAR pid={pid} canli={pid_alive(pid)}")
    else:
        lines.append("  kilit: yok")
    safe_print("\n".join(lines))
    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def parse_stages(spec: str) -> list:
    if not spec or not spec.strip():
        return list(ALL_STAGES)
    names = [s.strip().lower() for s in spec.split(",") if s.strip()]
    if not names:
        return list(ALL_STAGES)
    bad = [s for s in names if s not in ALL_STAGES]
    if bad:
        raise ValueError(f"bilinmeyen asama: {', '.join(bad)} (gecerli: {', '.join(ALL_STAGES)})")
    return [s for s in ALL_STAGES if s in names]  # her zaman kanonik sira


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="kovan_grind.py",
                                 description="KOVAN ogutucu: kesintisiz toplu isleme orkestratoru")
    ap.add_argument("--space", required=True, help="petek kok klasoru (zorunlu, gomulu varsayilan yok)")
    ap.add_argument("--inbox", default=None, help="gelen dosya klasoru (varsayilan: <space>/inbox)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--once", action="store_true", help="tek tur kos ve cik (varsayilan)")
    g.add_argument("--watch", action="store_true", help="sonsuz dongu: tur -> durum -> bekle")
    ap.add_argument("--poll", type=float, default=20.0, help="watch modunda turlar arasi bekleme sn (varsayilan 20)")
    ap.add_argument("--max-cycles", type=int, default=0, help="en fazla tur sayisi (0=sinirsiz; test icin)")
    ap.add_argument("--skip-vector", action="store_true", help="vektor indeks asamasini atla")
    ap.add_argument("--skip-graph", action="store_true", help="graf cikarim asamasini atla")
    ap.add_argument("--skip-cards", action="store_true", help="kart uretim asamasini atla")
    ap.add_argument("--workers", type=int, default=12, help="batch_extract paralel isci sayisi (varsayilan 12)")
    ap.add_argument("--status", action="store_true", help="asama kosmadan durum ozeti bas ve cik")
    ap.add_argument("--stages", default="",
                    help="virgullu asama listesi (varsayilan hepsi: " + ",".join(ALL_STAGES) + ")")
    ap.add_argument("--stage-timeout", type=float, default=DEFAULT_TIMEOUT_S,
                    help="asama basina zaman asimi sn (varsayilan 10800 = 3 saat)")
    ap.add_argument("--scripts-dir", default=None,
                    help="asama scriptlerinin klasoru (varsayilan: bu dosyanin klasoru)")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    try:
        args = parse_args(argv)
    except SystemExit as e:
        return int(e.code) if isinstance(e.code, int) else 2

    space = Path(args.space).expanduser()
    try:
        space = space.resolve()
    except OSError:
        space = space.absolute()
    if not space.is_dir():
        safe_print(f"HATA: space klasoru bulunamadi: {space}")
        return 2

    if args.inbox:
        inbox = Path(args.inbox).expanduser()
        try:
            inbox = inbox.resolve()
        except OSError:
            inbox = inbox.absolute()
    else:
        inbox = space / "inbox"

    if args.status:
        return cmd_status(space, inbox)

    try:
        selected = parse_stages(args.stages)
    except ValueError as e:
        safe_print(f"HATA: {e}")
        return 2
    if args.workers is None or args.workers < 1:
        safe_print("HATA: --workers en az 1 olmali")
        return 2

    scripts_dir = Path(args.scripts_dir).expanduser().resolve() if args.scripts_dir else Path(__file__).resolve().parent
    if not scripts_dir.is_dir():
        safe_print(f"HATA: scripts klasoru bulunamadi: {scripts_dir}")
        return 2

    logs_dir = space / "outputs" / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    try:
        acquire_lock(logs_dir)
    except LockHeld as e:
        safe_print(f"KOVAN ogutucu: baska kosu aktif (pid={e.pid}, baslangic={e.started_at}, "
                   f"host={e.host}). Bu kosu reddedildi.")
        return 2

    log = GrindLog(logs_dir / "grind.log")
    mode = "watch" if args.watch else "once"
    env = os.environ.copy()
    env["KOVAN_SPACE"] = str(space)
    env["PYTHONIOENCODING"] = "utf-8"
    ctx = Ctx(space=space, inbox=inbox, logs_dir=logs_dir, scripts_dir=scripts_dir, args=args,
              stages=selected, mode=mode, log=log, env=env, timeout=float(args.stage_timeout))
    rc = 0
    try:
        log.write(f"OGUTUCU BASLADI space={space} mod={mode} pid={os.getpid()} asamalar={','.join(selected)}")
        rc = run_loop(ctx)
        log.write(f"OGUTUCU BITTI rc={rc}")
    except KeyboardInterrupt:
        log.write("CTRL-C: kesiliyor, kilit birakiliyor")
        rc = 130
    finally:
        release_lock(logs_dir)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())

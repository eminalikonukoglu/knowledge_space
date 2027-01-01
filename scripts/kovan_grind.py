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
sources/repos/<slug>.zip. 8. tur: `.tar/.tar.gz/.tgz` guvenli acilir (tarfile), `.gz` tek dosya
sources/raw/<stem>'e acilir; arsiv/repo agacindaki ic ice zipler (<=2 seviye) acilir ve ofis/pdf/
gorsel belgeler sources/raw/<slug>__<duz-ad>.<uzanti> olarak kopyalanir (metin/office/gorsel
hatlarinda islenir). Taninmayan uzantilar (.bin .exe .iso .7z .rar ...) da sources/raw'a KABUL
edilir (metin_donustur ikili katalog sayfasi yazar); `_desteklenmeyen` klasoru artik kullanilmaz.
Gizli adli dosyalar (.env, id_rsa, *.pem ...) icerik okunmadan sources/raw/rejected/gizli/ altina gider.

Kullanim:
  python kovan_grind.py --space <petek-koku> [--inbox <klasor>] [--once | --watch]
                        [--poll 20] [--max-cycles N] [--skip-vector] [--skip-graph]
                        [--skip-cards] [--workers 12] [--status]
                        [--stages intake,verify,convert,vector,graph,norm,cards,pack,status]
                        [--stage-timeout 10800] [--scripts-dir <klasor>]
                        [--convert-parca 200] [--allow-partial]

S-7 (D37): bir veya daha fazla asama ok=False ise cikis kodu 1'dir (eski rc=0 davranisi
`--allow-partial` ile korunur). convert: bekleyen PDF'ler `--convert-parca N` (varsayilan 200)
buyuklugunde parcalarla islenir; her parca ayri cagri + state kaydi, zaman asiminda dongu durur
ve sonraki cagri kalanlarla devam eder.
S-6 (D34): cards kapisi md imzasi + kitap listesi + temiz graf imzasina (graph_sig) bakar.

Sadece stdlib + subprocess (torch/numpy import edilmez; agir isler ayri scriptlerde).
"""
from __future__ import annotations

import argparse
import ast
import bz2
import collections
import contextlib
import gzip
import lzma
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
import tarfile
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path

ALL_STAGES = ["intake", "verify", "convert", "vector", "graph", "norm", "cards", "pack", "status"]
LOG_MAX_BYTES = 5 * 1024 * 1024
DEFAULT_TIMEOUT_S = 3 * 3600
BATCH_SIZE = 5
ARKA_PLAN_ARALIK = 30.0     # sn; ceviri surerken yeni eser bu arayla sayilir
ARKA_PLAN_EN_AZ = 40        # arka plan gecisi en az bu kadar yeni eser birikince baslar...
ARKA_PLAN_PAYI = 20         # ...ve hazir eserlerin en az yirmide biri kadar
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
GORSEL_EXTS = tuple(getattr(_metin_mod, "GORSEL_UZANTILARI",
                            (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff", ".tif", ".heic", ".avif")))
# 8. tur + C2 + M12: arsiv uzantilari (tar.gz/bz2/xz + tek gz/bz2/xz + 7z/rar) desteklenen kumede
SUPPORTED_EXTS = tuple(dict.fromkeys(
    (".pdf", ".py", ".zip", ".tar", ".tgz", ".tar.gz", ".tbz2", ".tbz", ".tar.bz2",
     ".txz", ".tar.xz", ".gz", ".bz2", ".xz", ".7z", ".rar") + METIN_DESTEKLENEN))
# gizlilik_tara.dosya_denetle bu ofis uzantilarinda uygulanir; .xls eski OLE basligi normaldir -> HARIC
OFIS_DENETLE_EXTS = (".xlsx", ".xlsm", ".pptx", ".csv", ".tsv", ".html", ".htm", ".epub", ".ipynb", ".ods")
# zip/repo içinden raw'a kopyalanacak belge/görsel uzantıları (OFIS_EXTS + .pdf + GORSEL_EXTS)
IC_BELGE_EXTS = tuple(dict.fromkeys(tuple(OFIS_EXTS) + (".pdf",) + tuple(GORSEL_EXTS)))
ARSIV_MAX_UYE = 5000
ARSIV_MAX_MB = 200
IC_ARSIV_DERINLIK = 3     # iç içe arşiv taraması: kök + 2 alt klasör (4. seviye açılmaz)
ARSIV_MAX_IC_SEVIYE = IC_ARSIV_DERINLIK  # geriye uyum adı
GZ_MAX_BAYT = ARSIV_MAX_MB * 1024 * 1024
IC_ARSIV_UZANTILARI = (".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tbz",
                        ".tar.xz", ".txz", ".gz", ".bz2", ".xz", ".7z", ".rar")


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


def raw_ozetleri(space: Path, raw: Path) -> dict:
    """{sha256: dosya adi}. Boyutu ve degisme zamani ayni kalan dosya yeniden okunmaz.

    Binlerce PDF'li korpusta her tur butun dosyalari bastan okumak tur basina onlarca GB demekti.
    """
    yol = space / "outputs" / "logs" / "raw_ozet.json"
    eski = load_json(yol, {})
    eski = eski if isinstance(eski, dict) else {}
    yeni, out = {}, {}
    for p in sorted(raw.iterdir()):
        try:
            if not p.is_file():
                continue
            st, k = p.stat(), eski.get(p.name)
            ayni = isinstance(k, list) and len(k) == 3 and k[:2] == [st.st_size, st.st_mtime_ns]
            sha = k[2] if ayni else sha256_file(p)
        except OSError:
            continue
        yeni[p.name] = [st.st_size, st.st_mtime_ns, sha]
        out.setdefault(sha, p.name)
    if yeni != eski:
        try:
            atomic_write_json(yol, yeni)
        except OSError:                 # onbellek yazilamadiysa sonraki tur yeniden okur
            pass
    return out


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


def graf_imzasi(logs_dir: Path):
    """Temiz graf imzasi (D34/S-6): entities/edges clean satir sayisi + kisa sha1.

    build_fact_cards.graf_imzasi ile birebir ayni algoritma (stdlib kopya; torch/numpy yok).
    Dosyalar yoksa None; varsa {"entities_n", "edges_n", "sha1", "kaynak": [...]}.
    """
    logs = Path(logs_dir)
    h = hashlib.sha1()
    kaynak = []
    sayilar = {"entities_n": 0, "edges_n": 0}
    for ad, anahtar in (("graph_entities_clean.jsonl", "entities_n"),
                        ("graph_edges_clean.jsonl", "edges_n")):
        p = logs / ad
        if p.is_file():
            try:
                veri = p.read_bytes()
            except OSError:
                veri = b""
            kaynak.append(ad)
            sayilar[anahtar] = len(veri.splitlines())
            h.update(ad.encode("utf-8"))
            h.update(b"\0")
            h.update(veri)
            h.update(b"\0")
    if not kaynak:
        return None
    return {"entities_n": sayilar["entities_n"], "edges_n": sayilar["edges_n"],
            "sha1": h.hexdigest()[:12], "kaynak": kaynak}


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
        self._kilit = threading.Lock()      # ceviri surerken arka plan isi de yazar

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
        text = msg.rstrip("\r\n")
        line = f"{now_str()} {tag + ' ' if tag else ''}{text}"
        with self._kilit:
            self.rotate_if_needed()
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


def run_script(script: Path, args, env: dict, timeout_s: float, log: GrindLog, tag: str = "",
               iptal: threading.Event | None = None) -> dict:
    """Asama scriptini ayni python (sys.executable) ile mutlak yoldan kosar. iptal kurulursa surec oldurulur."""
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
            if iptal is not None and iptal.is_set():
                kill_tree(proc)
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


def intake_sirasi(space: Path, files: list) -> list:
    """Kuyruk bir tura sigmayinca alma sirasi: once doğrudan konudaki eserler ve puansizlar (elle birakilan dosya),
    sonra ilgili eserler; kendi icinde en eski gelen once. Puan okunamazsa sira yalniz gelise goredir."""
    tl = _load_helper("toplu_liste")
    puan = tl.teslim_puanlari(Path(space).resolve().parent) if tl is not None else {}
    try:
        eserler = json.loads((space / "kimlikler.json").read_text(encoding="utf-8"))["eserler"] if puan else {}
    except (OSError, ValueError, KeyError, TypeError):
        eserler = {}

    def sira(p):
        try:
            geldi = p.stat().st_mtime
        except OSError:
            geldi = 0.0
        return puan.get((eserler.get(p.stem) or {}).get("sha256"), 3) < 3, geldi

    return sorted(files, key=sira)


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


# --------------------------------------------------------------------------- #
# 8. tur: arşiv çıkarma (zip/tar/gz) + arşiv/repo içi belge yönlendirme
# --------------------------------------------------------------------------- #
def _arsiv_turu(ad: str):
    """Dosya adına göre arşiv türü: 'zip'|'tar'|'gz'|'bz2'|'xz'|'7z'|'rar'|None.

    Çok parçalı tar uzantıları (.tar.gz/.tgz/.tar.bz2/.tbz2/.tbz/.tar.xz/.txz) → 'tar';
    tek dosya sıkıştırmalar (.gz/.bz2/.xz) → kendi adları.
    """
    a = (ad or "").lower()
    if a.endswith(".zip"):
        return "zip"
    if (a.endswith(".tar.gz") or a.endswith(".tgz") or a.endswith(".tar.bz2")
            or a.endswith(".tbz2") or a.endswith(".tbz") or a.endswith(".tar.xz")
            or a.endswith(".txz") or a.endswith(".tar")):
        return "tar"
    if a.endswith(".7z"):
        return "7z"
    if a.endswith(".rar"):
        return "rar"
    if a.endswith(".gz"):
        return "gz"
    if a.endswith(".bz2"):
        return "bz2"
    if a.endswith(".xz"):
        return "xz"
    return None


_TAR_UZANTILARI = (".tar.bz2", ".tar.xz", ".tar.gz", ".tbz2", ".tbz", ".txz", ".tgz", ".tar")


def _arsiv_govde(ad: str) -> str:
    """Arşiv adından uzantıları atılmış gövde: 'a.tar.bz2' → 'a', 'veri.xml.bz2' → 'veri.xml'."""
    a = ad or ""
    low = a.lower()
    for uz in _TAR_UZANTILARI + (".zip", ".7z", ".rar", ".gz", ".bz2", ".xz"):
        if low.endswith(uz):
            return a[: -len(uz)]
    return Path(a).stem


def _arsiv_uzantisi(ad: str) -> str:
    """Arşiv dosyasının korunacak uzantısı (.tar.bz2 → '.tar.bz2', .tbz2 → '.tbz2', .7z → '.7z')."""
    low = (ad or "").lower()
    for uz in _TAR_UZANTILARI + (".zip", ".7z", ".rar"):
        if low.endswith(uz):
            return uz
    return Path(ad).suffix.lower() or ".arsiv"


def _tekil_dizin(klasor: Path, ad: str) -> Path:
    """klasor/ad yolunda henüz var olmayan tekil dizin yolu (çakışmada ad-2, ad-3…)."""
    aday = klasor / ad
    if not aday.exists():
        return aday
    i = 2
    while True:
        cand = klasor / f"{ad}-{i}"
        if not cand.exists():
            return cand
        i += 1


def _tar_guvenli_yol(ad: str):
    """tar üye adı → (parçalar|None, atlama nedeni). Mutlak/sürücü/.. yolları ve çöp dosyaları atar."""
    ad = (ad or "").replace("\\", "/")
    if not ad:
        return None, "bos-ad"
    if ad.startswith("/") or re.match(r"^[A-Za-z]:", ad):
        return None, ad
    parcalar = []
    for p in ad.split("/"):
        if p in ("", "."):
            continue
        if p == "..":
            return None, ad
        parcalar.append(p)
    if not parcalar:
        return None, ad
    if parcalar[0] == "__MACOSX" or parcalar[-1] in (".DS_Store", "Thumbs.db"):
        return None, ad
    return parcalar, None


def _tar_coz(tar_path, hedef_dir, max_uyeler: int = ARSIV_MAX_UYE,
             max_boyut_mb: int = ARSIV_MAX_MB) -> dict:
    """Güvenli tar/tar.gz/tgz açıcı (stdlib tarfile; zip_coz ile aynı dönüş şekli).

    Limitler: üye > 5000 veya açılmış toplam > 200 MB → ValueError. Symlink/hardlink/aygıt/fifo
    üyeleri, `..`/mutlak/sürücü yollu üyeler, __MACOSX/.DS_Store/Thumbs.db atlanır; tek kök klasör
    kırpılır; var olan dosyanın üzerine yazılmaz. Bozuk/okunamayan arşiv → ValueError.
    """
    tar_path, hedef_dir = Path(tar_path), Path(hedef_dir)
    max_bayt = int(float(max_boyut_mb) * 1024 * 1024)
    try:
        tf = tarfile.open(str(tar_path), mode="r:*")
    except (tarfile.TarError, OSError, EOFError) as e:
        raise ValueError(f"geçersiz tar: {e}") from e
    with tf:
        try:
            uyeler = tf.getmembers()
        except (tarfile.TarError, OSError, EOFError) as e:
            raise ValueError(f"geçersiz tar: {e}") from e
        if len(uyeler) > max_uyeler:
            raise ValueError(f"tar çok büyük: {len(uyeler)} üye")
        bildirilen = sum(max(0, int(getattr(m, "size", 0) or 0)) for m in uyeler if m.isfile())
        if bildirilen > max_bayt:
            raise ValueError(f"tar çok büyük: {bildirilen / 1048576:.1f} MB")
        atlanan = []
        adaylar = []
        for m in uyeler:
            if m.isdir():
                continue
            if not m.isfile():  # symlink / hardlink / aygıt / fifo → atla
                atlanan.append(f"{m.name} (link/aygit uye atlandi)")
                continue
            parcalar, neden = _tar_guvenli_yol(m.name)
            if parcalar is None:
                atlanan.append(neden or m.name)
                continue
            adaylar.append((m, parcalar))
        kok_kirpildi = False
        if adaylar and all(len(p) >= 2 for _m, p in adaylar):
            if len({p[0] for _m, p in adaylar}) == 1:
                kok_kirpildi = True
                adaylar = [(m, p[1:]) for m, p in adaylar]
        hedef_dir.mkdir(parents=True, exist_ok=True)
        kok_r = hedef_dir.resolve()
        dosya = 0
        toplam = 0
        for m, parcalar in adaylar:
            try:
                hedef = (kok_r / Path(*parcalar)).resolve()
                hedef.relative_to(kok_r)
            except (ValueError, OSError):
                atlanan.append(m.name)
                continue
            if hedef.exists():  # üzerine yazma: tekil ad
                i = 2
                while True:
                    cand = hedef.with_name(f"{hedef.stem}-{i}{hedef.suffix}")
                    if not cand.exists():
                        hedef = cand
                        break
                    i += 1
            try:
                hedef.parent.mkdir(parents=True, exist_ok=True)
                kaynak = tf.extractfile(m)
                if kaynak is None:
                    atlanan.append(m.name)
                    continue
                try:
                    with open(hedef, "wb") as out:
                        while True:
                            parca = kaynak.read(65536)
                            if not parca:
                                break
                            toplam += len(parca)
                            if toplam > max_bayt:
                                raise ValueError(f"tar çok büyük: açılmış > {max_boyut_mb} MB")
                            out.write(parca)
                except ValueError:
                    try:
                        hedef.unlink()
                    except OSError:
                        pass
                    raise
                dosya += 1
            except ValueError:
                raise
            except (tarfile.TarError, OSError, EOFError) as e:
                raise ValueError(f"geçersiz tar: {e}") from e
    return {"dosya": dosya, "bayt": toplam, "atlanan": atlanan[:20], "kok_kirpildi": kok_kirpildi}


def _tek_ac(src: Path, raw_dir: Path, tur: str = "gz", max_bayt: int = GZ_MAX_BAYT) -> Path:
    """Tek dosyalık sıkıştırılmış arşivi (.gz/.bz2/.xz) güvenle açar → raw_dir/<govde> (atomik).

    `gzip.open`/`bz2.open`/`lzma.open` ile 64 KB parça kopyalama; açılmış boyut > max_bayt
    (varsayılan 200 MB) → ValueError("arşiv çok büyük: …"); bozuk/şifreli veri → ValueError/OSError;
    geçici dosya (`.<ad>.tmp_<tur>_<pid>`) hata halinde silinir; var olan hedefe çakışmada `_2`.
    """
    uz = {"gz": ".gz", "bz2": ".bz2", "xz": ".xz"}.get(tur)
    if uz is None:
        raise ValueError(f"bilinmeyen tek arşiv türü: {tur}")
    ad = src.name[: -len(uz)] if src.name.lower().endswith(uz) else src.name
    ad = ad.strip()
    if not ad or ad in (".", "..") or "/" in ad or "\\" in ad:
        raise ValueError(f"geçersiz {tur} çıktı adı")
    raw_dir.mkdir(parents=True, exist_ok=True)
    gecici = raw_dir / f".{ad}.tmp_{tur}_{os.getpid()}"
    acici = {"gz": gzip.open, "bz2": bz2.open, "xz": lzma.open}[tur]
    try:
        toplam = 0
        with acici(str(src), "rb") as girdi, open(gecici, "wb") as cikti:
            while True:
                parca = girdi.read(65536)
                if not parca:
                    break
                toplam += len(parca)
                if toplam > max_bayt:
                    raise ValueError(f"arşiv çok büyük: {tur} açılmış > {max_bayt // 1048576} MB")
                cikti.write(parca)
        hedef = raw_dir / ad
        if hedef.exists():
            hedef = unique_dest(raw_dir, ad)
        _replace(gecici, hedef)
        return hedef
    except Exception:
        try:
            gecici.unlink()
        except OSError:
            pass
        raise


def _gz_ac(src: Path, raw_dir: Path, max_bayt: int = GZ_MAX_BAYT) -> Path:
    """Tek dosyalık .gz'yi güvenle açar → sources/raw/<stem> (geçici dosya + atomik ad)."""
    return _tek_ac(src, raw_dir, "gz", max_bayt)


def _bz2_ac(src: Path, raw_dir: Path, max_bayt: int = GZ_MAX_BAYT) -> Path:
    """Tek dosyalık .bz2'yi güvenle açar → raw_dir/<stem> (bkz. `_tek_ac`)."""
    return _tek_ac(src, raw_dir, "bz2", max_bayt)


def _xz_ac(src: Path, raw_dir: Path, max_bayt: int = GZ_MAX_BAYT) -> Path:
    """Tek dosyalık .xz'yi güvenle açar → raw_dir/<stem> (bkz. `_tek_ac`)."""
    return _tek_ac(src, raw_dir, "xz", max_bayt)


def _7z_exe():
    """7z.exe yolu: KOVAN_7Z_EXE env → PATH (7z/7za) → Program Files 7-Zip; yoksa None."""
    adaylar = [os.environ.get("KOVAN_7Z_EXE", ""), shutil.which("7z") or "", shutil.which("7za") or ""]
    pf = os.environ.get("ProgramFiles") or r"C:\Program Files"
    pf86 = os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)"
    adaylar += [str(Path(pf) / "7-Zip" / "7z.exe"), str(Path(pf86) / "7-Zip" / "7z.exe")]
    for aday in adaylar:
        try:
            if aday and Path(aday).is_file():
                return str(aday)
        except OSError:
            continue
    return None


def _7z_liste_ayristir(cikti: str) -> list:
    """`7z l -slt -ba` çıktısını [{Path, Size, Attributes, ...}, ...] bloklarına ayırır."""
    uyeler, blok = [], {}
    for satir in (cikti or "").splitlines():
        if not satir.strip():
            if blok:
                uyeler.append(blok)
                blok = {}
            continue
        if " = " in satir:
            k, v = satir.split(" = ", 1)
            blok[k.strip()] = v.strip()
    if blok:
        uyeler.append(blok)
    return uyeler


def _7z_coz(arsiv, hedef_dir, max_uyeler: int = ARSIV_MAX_UYE,
            max_boyut_mb: int = ARSIV_MAX_MB, timeout: int = 300) -> dict:
    """7z.exe ile güvenli .7z/.rar açıcı (zip_coz/_tar_coz ile aynı dönüş şekli + "hedef").

    7z yoksa ValueError("7z bulunamadı"). Limitler: üye > max_uyeler veya açılmış toplam >
    max_boyut_mb → ValueError; `..`/mutlak/sürücü yollu ve symlink/hardlink üyeleri atlanır
    (çıkarılan ağaçta symlink'ler ayrıca silinir, hedef dışına kaçış reddedilir); tek kök klasör
    kırpılır; geçici `.tmp7z_<pid>` hedefine çıkarılıp atomik taşınır (çakışmada `-2`).
    Bozuk/şifreli arşiv veya 7z hatası → ValueError.
    """
    arsiv, hedef_dir = Path(arsiv), Path(hedef_dir)
    exe = _7z_exe()
    if not exe:
        raise ValueError("7z bulunamadı")
    max_bayt = int(float(max_boyut_mb) * 1024 * 1024)
    no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        p = subprocess.run([exe, "l", "-slt", "-ba", "-sccUTF-8", str(arsiv)],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=min(120, max(1, int(timeout))), creationflags=no_win)
    except subprocess.TimeoutExpired as e:
        raise ValueError("7z listeleme zaman aşımı") from e
    except OSError as e:
        raise ValueError(f"7z çalıştırılamadı: {e}") from e
    cikti = (p.stdout or b"").decode("utf-8", errors="replace")
    if p.returncode != 0:
        son = next((s.strip() for s in reversed(cikti.splitlines()) if s.strip()), "")
        raise ValueError(f"7z arşiv okunamadı: rc={p.returncode}" + (f" ({son[:120]})" if son else ""))
    uyeler = _7z_liste_ayristir(cikti)
    if len(uyeler) > max_uyeler:
        raise ValueError(f"arşiv çok büyük: {len(uyeler)} üye")
    atlanan = []
    bildirilen = 0
    for b in uyeler:
        yol = (b.get("Path") or "").strip()
        if not yol:
            continue
        attr = (b.get("Attributes") or "").strip()
        if b.get("Folder") == "+" or attr.startswith("D"):
            continue  # dizin
        if ("Symbolic Link" in b) or ("Hard Link" in b):
            atlanan.append(f"{yol} (link uye atlandi)")
            continue
        if not _tar_guvenli_yol(yol)[0]:
            atlanan.append(yol)
            continue
        try:
            bildirilen += max(0, int(float(b.get("Size") or 0)))
        except (TypeError, ValueError):
            pass
        if bildirilen > max_bayt:
            raise ValueError(f"arşiv çok büyük: {bildirilen / 1048576:.1f} MB")

    tmp = hedef_dir.parent / f"{hedef_dir.name}.tmp7z_{os.getpid()}"
    if tmp.exists():
        shutil.rmtree(tmp, ignore_errors=True)
    hedef_dir.parent.mkdir(parents=True, exist_ok=True)
    try:
        try:
            p2 = subprocess.run([exe, "x", "-y", "-bd", "-bso0", "-bsp0", "-sccUTF-8",
                                 f"-o{tmp}", str(arsiv)],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                timeout=timeout, creationflags=no_win)
        except subprocess.TimeoutExpired as e:
            raise ValueError("7z çıkarma zaman aşımı") from e
        except OSError as e:
            raise ValueError(f"7z çalıştırılamadı: {e}") from e
        if p2.returncode != 0:
            cikti2 = (p2.stdout or b"").decode("utf-8", errors="replace")
            son = next((s.strip() for s in reversed(cikti2.splitlines()) if s.strip()), "")
            raise ValueError(f"7z çıkarma başarısız: rc={p2.returncode}" + (f" ({son[:120]})" if son else ""))
        if not tmp.is_dir():
            raise ValueError("7z çıktı klasörü yok")
        tmp_r = tmp.resolve()
        # güvenlik: symlink'leri kaldır, tmp dışına çıkan yolu reddet
        for p in list(tmp.rglob("*")):
            try:
                if p.is_symlink():
                    atlanan.append(p.relative_to(tmp).as_posix() + " (link atlandi)")
                    p.unlink()
                    continue
                p.resolve().relative_to(tmp_r)
            except (ValueError, OSError):
                raise ValueError("7z güvenlik ihlali: hedef dışına çıkan yol")
        # tek kök klasör kırp
        ustler = list(tmp.iterdir())
        kok_kirpildi = False
        if len(ustler) == 1 and ustler[0].is_dir() and not ustler[0].is_symlink():
            kok = ustler[0]
            for c in list(kok.iterdir()):
                shutil.move(str(c), str(tmp / c.name))
            try:
                kok.rmdir()
            except OSError:
                pass
            kok_kirpildi = True
        dosya = bayt = 0
        for f in tmp.rglob("*"):
            try:
                if f.is_file() and not f.is_symlink():
                    dosya += 1
                    bayt += f.stat().st_size
            except OSError:
                continue
        if bayt > max_bayt:
            raise ValueError(f"arşiv çok büyük: açılmış {bayt / 1048576:.1f} MB")
        if hedef_dir.exists():
            hedef_dir = _tekil_dizin(hedef_dir.parent, hedef_dir.name)
        shutil.move(str(tmp), str(hedef_dir))
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return {"dosya": dosya, "bayt": bayt, "atlanan": atlanan[:20],
            "kok_kirpildi": kok_kirpildi, "hedef": str(hedef_dir)}


def _guvenli_ad_parcasi(s: str) -> str:
    """raw kopya adı için parça temizliği: boşluk→'-', güvenli olmayan karakter→'-'."""
    s = (s or "").replace(" ", "-")
    s = re.sub(r"[^\w.\-]+", "-", s, flags=re.UNICODE)
    s = re.sub(r"-{2,}", "-", s).strip("-._")
    return s or "belge"


def _ic_raw_adi(slug: str, rel_yol: str, uzanti: str) -> str:
    """sources/repos/<slug>/ içindeki göreli yolu raw adına çevirir: <slug>__<düz-ad><uzantı>.

    Ör. 'src/docs/rapor final.xlsx' → '<slug>__src__docs__rapor-final.xlsx'; gövde ≤ 90 kar.
    """
    parcalar = [p for p in str(rel_yol).replace("\\", "/").split("/") if p and p not in (".", "..")]
    if not parcalar:
        parcalar = ["belge"]
    son = Path(parcalar[-1])
    parcalar[-1] = son.stem if son.suffix else parcalar[-1]
    duz = "__".join(_guvenli_ad_parcasi(x) for x in parcalar)
    uz = re.sub(r"[^A-Za-z0-9.]+", "", uzanti or "").lower()
    if uz and not uz.startswith("."):
        uz = "." + uz
    if len(duz) > 90:
        duz = duz[:90].rstrip("-._")
    return f"{slug}__{duz}{uz}"


def _ic_belgeleri_rawa_yonlendir(space: Path, slug: str, hedef_dir: Path, n: dict,
                                 log: "GrindLog", tag: str) -> int:
    """Arşiv/repo ağacındaki ofis/pdf/görsel dosyalarını sources/raw/<slug>__<düz-ad>.<uz> kopyalar.

    Dosyalar repo klasöründe kalır (repo_donustur 'atlandi' der); raw kopyası convert aşamasında
    normal hatlarla (metin_donustur/ofis_donustur/marker_runner/gorsel) işlenir. Sayaç: n["ic_belge"].
    """
    raw = space / "sources" / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    try:
        dosyalar = sorted((p for p in hedef_dir.rglob("*") if p.is_file()),
                          key=lambda p: p.as_posix().lower())
    except OSError:
        return 0
    kopya = 0
    for p in dosyalar:
        try:
            ext = p.suffix.lower()
            if ext not in IC_BELGE_EXTS:
                continue
            rel = p.relative_to(hedef_dir).as_posix()
            ad = _ic_raw_adi(slug, rel, ext)
            dst = raw / ad
            if dst.exists():
                dst = unique_dest(raw, ad)
            shutil.copy2(str(p), str(dst))
            kopya += 1
            n["ic_belge"] = int(n.get("ic_belge", 0)) + 1
            log.write(f"intake: zip içi belge → raw: {slug}/{rel} -> sources/raw/{dst.name}", tag)
        except Exception as e:
            log.write(f"intake: UYARI iç belge kopyalanamadı: {slug}/{p.name}: {type(e).__name__}: {e}", tag)
    return kopya


def _ic_arsiv_isle(space: Path, slug: str, hedef_dir: Path, n: dict, log: "GrindLog", tag: str,
                   rd=None, derinlik: int = IC_ARSIV_DERINLIK) -> None:
    """Çıkarılan ağaçta iç içe arşivleri açar (zip/tar/tar.gz/tgz/gz/7z/rar; en fazla `derinlik`
    seviye: kök + 2 alt = 3; 4. seviye arşiv açılmaz), sonra belgeleri raw'a yönlendirir.

    Her arşiv kendi yanındaki klasöre açılır (`<govde>/`, çakışmada `-2`…); `.gz` tek dosya
    `<govde>` olarak aynı klasöre çıkar (ör. `veri.xml.gz` → `veri.xml`). Hatalar `UYARI` loglanır,
    intake koşusunu öldürmez; aynı arşiv iki kez açılmaz (`islenen` seti).
    """
    if rd is None:
        rd = _load_helper("repo_donustur")
    derinlik = max(1, int(derinlik))
    islenen = set()
    for _tur in range(derinlik):
        try:
            adaylar = []
            for zp in sorted((p for p in hedef_dir.rglob("*") if p.is_file()),
                             key=lambda p: p.as_posix().lower()):
                if zp in islenen or _arsiv_turu(zp.name) is None:
                    continue
                try:
                    rel = zp.relative_to(hedef_dir)
                except ValueError:
                    continue
                if len(rel.parts) > derinlik:   # kök dosyası 1; kök+2 alt sınır
                    continue
                adaylar.append(zp)
        except OSError:
            break
        if not adaylar:
            break
        for zp in adaylar:
            islenen.add(zp)
            tur = _arsiv_turu(zp.name)
            rel_s = zp.relative_to(hedef_dir).as_posix()
            if tur in ("gz", "bz2", "xz"):
                try:
                    hedef_dosya = _tek_ac(zp, zp.parent, tur)
                    try:
                        rel_h = hedef_dosya.relative_to(hedef_dir).as_posix()
                    except ValueError:
                        rel_h = hedef_dosya.name
                    log.write(f"intake: iç içe {tur} açıldı: {slug}/{rel_s} -> {rel_h} "
                              f"({hedef_dosya.stat().st_size} bayt)", tag)
                except Exception as e:
                    log.write(f"intake: UYARI iç içe {tur} açılamadı: {slug}/{rel_s} "
                              f"({type(e).__name__}: {e})", tag)
                continue
            hedef2 = None
            try:
                hedef2 = _tekil_dizin(zp.parent, _arsiv_govde(zp.name))
                if tur == "zip":
                    if rd is None or not hasattr(rd, "zip_coz"):
                        raise ValueError("zip destegi yok (repo_donustur.zip_coz bulunamadi)")
                    r2 = rd.zip_coz(zp, hedef2)
                elif tur == "tar":
                    r2 = _tar_coz(zp, hedef2)
                else:  # 7z / rar
                    r2 = _7z_coz(zp, hedef2)
                    if r2.get("hedef"):
                        hedef2 = Path(r2["hedef"])
                try:
                    hedef2_rel = hedef2.relative_to(hedef_dir).as_posix()
                except ValueError:
                    hedef2_rel = hedef2.name
                log.write(f"intake: iç içe {tur} açıldı: {slug}/{rel_s} -> {hedef2_rel}/ "
                          f"({r2.get('dosya', 0)} dosya, {r2.get('bayt', 0)} bayt)", tag)
            except ValueError as e:
                if hedef2 is not None:
                    shutil.rmtree(hedef2, ignore_errors=True)
                log.write(f"intake: UYARI iç içe {tur} açılamadı: {slug}/{rel_s} ({e})", tag)
            except Exception as e:
                if hedef2 is not None:
                    shutil.rmtree(hedef2, ignore_errors=True)
                log.write(f"intake: UYARI iç içe {tur} açılamadı: {slug}/{rel_s} "
                          f"({type(e).__name__}: {e})", tag)
    _ic_belgeleri_rawa_yonlendir(space, slug, hedef_dir, n, log, tag)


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


def bekleyen_pdf_sayisi(space: Path) -> int:
    """sources/raw/*.pdf icinden cleaned md'si yok/bayat (bekleyen) PDF sayisi.

    marker_runner.done ile ayni kural: md mevcut, >0 bayt ve mtime >= pdf mtime.
    """
    raw = space / "sources" / "raw"
    if not raw.is_dir():
        return 0
    n = 0
    try:
        for pdf in raw.glob("*.pdf"):
            slug = pdf.stem
            md = space / "cleaned" / slug / f"{slug}.md"
            try:
                if md.is_file() and md.stat().st_size > 0 and md.stat().st_mtime >= pdf.stat().st_mtime:
                    continue
            except OSError:
                pass
            n += 1
    except OSError:
        return 0
    return n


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

    sinir, bekleyen = int(getattr(ctx.args, "intake_en_cok", 0) or 0), 0
    if sinir and len(files) > sinir:        # kalan inbox'ta sonraki turu bekler
        bekleyen = len(files) - sinir
        files = intake_sirasi(ctx.space, files)[:sinir]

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

    n = {"alinan": 0, "kopya": 0, "red": 0, "desteklenmeyen": 0, "repo": 0, "ic_belge": 0, "hata": 0}
    known_hashes = None  # {sha256: raw_dosya_adi} - ilk desteklenen dosyada tembel kurulur
    if repo_dirs:
        log.write(f"intake: {len(files)} dosya + {len(repo_dirs)} repo klasoru bulundu", tag)
    else:
        log.write(f"intake: {len(files)} dosya bulundu", tag)
    if bekleyen:
        log.write(f"intake: {bekleyen} dosya sonraki tura kaldi (tur basina en cok {sinir})", tag)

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
    #    ardindan ic ice zipler acilir + ofis/pdf/gorsel belgeler sources/raw'a kopyalanir (8. tur)
    for kaynak in repo_dirs:
        try:
            slug = _repo_hedef_slug(space, kaynak.name)
            repos_dir.mkdir(parents=True, exist_ok=True)
            dst = repos_dir / slug
            shutil.move(str(kaynak), str(dst))
            n["repo"] += 1
            log.write(f"intake: repo alindi: {kaynak.name} -> sources/repos/{slug}/", tag)
            try:
                _ic_arsiv_isle(space, slug, dst, n, log, tag, rd=rd)
            except Exception as e:
                log.write(f"intake: UYARI repo içi arşiv/belge işlenemedi: {kaynak.name}: {type(e).__name__}: {e}", tag)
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
            arsiv_turu = _arsiv_turu(src.name)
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
            arsiv_sonuc = None
            tek_hedef = None
            if ext == ".pdf":
                with open(src, "rb") as f:
                    head = f.read(1024)
                if b"%PDF-" not in head:
                    red_neden = "PDF imzasi yok"
            elif arsiv_turu == "zip":
                if rd is None or not hasattr(rd, "zip_coz"):
                    red_neden = "zip destegi yok (repo_donustur.zip_coz bulunamadi)"
                else:
                    slug = _repo_hedef_slug(space, _arsiv_govde(src.name))
                    hedef = repos_dir / slug
                    try:
                        arsiv_sonuc = rd.zip_coz(src, hedef)
                        arsiv_sonuc.update({"_slug": slug, "_hedef": hedef, "_etiket": "zip"})
                    except ValueError as e:
                        shutil.rmtree(hedef, ignore_errors=True)  # yarim kalan hedef klasoru temizle
                        red_neden = f"gecersiz zip ({e})"
                    except Exception:
                        shutil.rmtree(hedef, ignore_errors=True)
                        raise
            elif arsiv_turu == "tar":
                slug = _repo_hedef_slug(space, _arsiv_govde(src.name))
                hedef = repos_dir / slug
                try:
                    arsiv_sonuc = _tar_coz(src, hedef)
                    arsiv_sonuc.update({"_slug": slug, "_hedef": hedef, "_etiket": "tar"})
                except ValueError as e:
                    shutil.rmtree(hedef, ignore_errors=True)
                    red_neden = f"gecersiz tar ({e})"
                except Exception:
                    shutil.rmtree(hedef, ignore_errors=True)
                    raise
            elif arsiv_turu in ("7z", "rar"):
                if _7z_exe() is None:
                    # 7z yok: red etme; eski davranis → sources/raw → metin_donustur ikili katalog
                    log.write(f"intake: UYARI: 7z yok, arşiv katalog olarak alındı: {src.name}", tag)
                else:
                    slug = _repo_hedef_slug(space, _arsiv_govde(src.name))
                    hedef = repos_dir / slug
                    try:
                        arsiv_sonuc = _7z_coz(src, hedef)
                        if arsiv_sonuc.get("hedef"):
                            hedef = Path(arsiv_sonuc["hedef"])
                        arsiv_sonuc.update({"_slug": slug, "_hedef": hedef, "_etiket": arsiv_turu})
                    except ValueError as e:
                        shutil.rmtree(hedef, ignore_errors=True)
                        red_neden = f"gecersiz {arsiv_turu} ({e})"
                    except Exception:
                        shutil.rmtree(hedef, ignore_errors=True)
                        raise
            elif arsiv_turu in ("gz", "bz2", "xz"):
                try:
                    tek_hedef = _tek_ac(src, raw, arsiv_turu)
                except ValueError as e:
                    red_neden = f"gecersiz {arsiv_turu} ({e})"
                except Exception as e:
                    red_neden = f"gecersiz {arsiv_turu} ({type(e).__name__}: {e})"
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

            if arsiv_sonuc is not None:
                slug = arsiv_sonuc["_slug"]
                hedef = arsiv_sonuc["_hedef"]
                etiket = arsiv_sonuc.get("_etiket", "zip")
                try:
                    # ic ice zipler (<=2 seviye) + ofis/pdf/gorsel belgeler -> sources/raw/<slug>__…
                    _ic_arsiv_isle(space, slug, hedef, n, log, tag, rd=rd)
                    repos_dir.mkdir(parents=True, exist_ok=True)
                    arsiv = repos_dir / f"{slug}{_arsiv_uzantisi(src.name)}"
                    if arsiv.exists():
                        arsiv = unique_dest(repos_dir, f"{slug}{_arsiv_uzantisi(src.name)}")
                    move_file(src, arsiv)  # arsiv sources/raw'a DUSMEZ; repo klasorunun yanina arsivlenir
                except Exception:
                    shutil.rmtree(hedef, ignore_errors=True)
                    raise
                n["repo"] += 1
                atlanan = arsiv_sonuc.get("atlanan") or []
                log.write(
                    f"intake: {etiket} alindi: {src.name} -> sources/repos/{slug}/ "
                    f"({arsiv_sonuc.get('dosya', 0)} dosya, {arsiv_sonuc.get('bayt', 0)} bayt, "
                    f"kok_kirpildi={bool(arsiv_sonuc.get('kok_kirpildi'))}"
                    + (f", atlanan={len(atlanan)}" if atlanan else "")
                    + f"; arsiv: sources/repos/{arsiv.name})", tag)
                continue

            if tek_hedef is not None:
                try:
                    arsiv_klasor = raw / "_arsivler"
                    arsiv = unique_dest(arsiv_klasor, src.name)
                    move_file(src, arsiv)  # orijinal .gz/.bz2/.xz raw/_arsivler altinda saklanir
                except Exception:
                    try:
                        tek_hedef.unlink()
                    except OSError:
                        pass
                    raise
                n["alinan"] += 1
                log.write(f"intake: {arsiv_turu} alindi: {src.name} -> sources/raw/{tek_hedef.name} "
                          f"({tek_hedef.stat().st_size} bayt; arsiv: sources/raw/_arsivler/{arsiv.name})", tag)
                continue

            digest = sha256_file(src)
            if known_hashes is None:
                known_hashes = raw_ozetleri(space, raw)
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
    if n.get("ic_belge"):
        note += f" ic_belge={n['ic_belge']}"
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


class ArkaPlan:
    """PDF cevirisi surerken bitmis eserleri aranabilir yapar ve bilgi haritalarini cikarir.

    Ceviri islemci ve ekran kartinda, harita yapay zeka servisinde bekler; sirayla kosunca biri calisirken digeri bostu.
    Ayni scriptleri kosar, durum dosyalarina dokunmaz: hata verirse ya da yarida kalirsa asil vector/graph asamasi
    kalani tamamlar (ikisi de yalniz eksigi isler).
    """

    def __init__(self, ctx: "Ctx", tag: str):
        self.ctx, self.tag = ctx, tag
        self._ilk = len(cleaned_books(ctx.space))
        self._bitti, self._iptal = threading.Event(), threading.Event()
        self._is = threading.Thread(target=self._kos, name="kovan-arka-plan", daemon=True)

    @staticmethod
    def gerekli(ctx: "Ctx", bekleyen: int, parca: int) -> bool:
        return (bekleyen > min(parca, ARKA_PLAN_EN_AZ) and {"vector", "graph"} <= set(ctx.stages)
                and not ctx.args.skip_vector and not ctx.args.skip_graph)

    def _kos(self) -> None:
        ctx = self.ctx
        onceki = self._ilk
        while not self._bitti.wait(ARKA_PLAN_ARALIK):
            simdi = len(cleaned_books(ctx.space))
            # Her gecis butun dizini gozden gecirir: buyuk korpusta daha cok eser birikmesi beklenir
            if simdi - onceki < max(ARKA_PLAN_EN_AZ, self._ilk // ARKA_PLAN_PAYI):
                continue
            onceki = simdi
            for ad, args in (("build_vector_index.py", []),
                             ("batch_extract.py", ["--batch-size", str(BATCH_SIZE), "--workers", str(ctx.args.workers)])):
                if self._bitti.is_set() or not run_script(ctx.scripts_dir / ad, args, ctx.env, ctx.timeout, ctx.log,
                                                          f"{self.tag} arka plan:", self._iptal)["ok"]:
                    return

    def __enter__(self) -> "ArkaPlan":
        self._is.start()
        return self

    def __exit__(self, tur, *_):
        """Suren script biter, yenisi baslamaz; ceviri kesildiyse (CTRL-C, istisna) script de kesilir."""
        self._bitti.set()
        if tur is not None:
            self._iptal.set()
        while self._is.is_alive():
            try:
                self._is.join(1.0)
            except KeyboardInterrupt:
                self._iptal.set()
                self._is.join(10)
                raise


def _pdf_alt_adimi(ctx: Ctx, tag: str, state: dict) -> dict:
    """marker_runner alt adimi: `--convert-parca N` (S-7/D37).

    N > 0 ve bekleyen PDF varsa marker_runner `--parca N` ile cagrilir; her parca ayri
    run_script cagrisidir (ctx.timeout parca basina gecerli). Parca sonunda
    state["convert_parca"] guncellenir + kaydedilir. Hata/zaman asiminda ya da ilerleme
    olmadiginda dongu durur; tamamlanan belgeler (cleaned md) sonraki cagrida atlanir ve
    kalanlarla devam edilir. Bekleyen PDF yoksa / N<=0 ise eski davranis: tek cagri, argumansiz.
    """
    marker = ctx.scripts_dir / "marker_runner.py"
    parca = int(getattr(ctx.args, "convert_parca", 0) or 0)
    onceki = bekleyen_pdf_sayisi(ctx.space)
    if parca <= 0 or onceki <= 0:
        return run_script(marker, [], ctx.env, ctx.timeout, ctx.log, tag)
    with ArkaPlan(ctx, tag) if ArkaPlan.gerekli(ctx, onceki, parca) else contextlib.nullcontext():
        return _pdf_parcalari(ctx, tag, state, marker, parca, onceki)


def _pdf_parcalari(ctx: Ctx, tag: str, state: dict, marker: Path, parca: int, onceki: int) -> dict:
    pdf_args = ["--parca", str(parca)]
    parcalar = []
    tur = 0
    while True:
        tur += 1
        r = run_script(marker, pdf_args, ctx.env, ctx.timeout, ctx.log, tag)
        parcalar.append(r)
        kalan = bekleyen_pdf_sayisi(ctx.space)
        try:
            state["convert_parca"] = {"tur": tur, "onceki": onceki, "kalan": kalan,
                                      "ok": bool(r.get("ok")), "at": iso_now()}
            save_state(ctx.space, state)
        except Exception:
            pass
        ctx.log.write(f"convert: pdf parcasi {tur} bitti | bekleyen {onceki} -> {kalan} | "
                      f"{'OK' if r.get('ok') else 'HATA'}", tag)
        if not r.get("ok"):
            break
        if kalan <= 0 or kalan >= onceki:
            break
        onceki = kalan
        if tur >= 10000:  # guvenlik siniri (sonsuz dongu olmaz)
            break
    if all(p.get("ok") for p in parcalar):
        return {"ok": True, "rc": 0, "note": "tamam", "error": False}
    for p in parcalar:
        if not p.get("ok"):
            return p
    return parcalar[-1]


def stage_convert(ctx: Ctx, state: dict, results: dict, cycle_no: int) -> dict:
    """PDF (marker_runner) + metin/ofis/docx (metin_donustur) + .py (kod_donustur) + repo (repo_donustur) + medya (medya_donustur).

    Alt adimlar sirayla denenir; biri hata verse digerleri kosar. kod_donustur.py /
    repo_donustur.py / medya_donustur.py scripti yoksa atlanir (hata sayilmaz). Sonuc tek
    'convert' kaydinda birlesir: hepsi basariliysa note='tamam', degilse hatali alt adimlar
    'pdf: ... | metin: ... | kod: ... | repo: ... | medya: ...' biciminde raporlanir.
    PDF alt adimi `--convert-parca N` ile parcali kosar (bkz. _pdf_alt_adimi).
    """
    tag = f"[tur {cycle_no}]"
    parcalar = []
    r_pdf = _pdf_alt_adimi(ctx, tag, state)
    parcalar.append(("pdf", r_pdf))
    r_txt = run_script(ctx.scripts_dir / "metin_donustur.py", [str(ctx.space)], ctx.env,
                       ctx.timeout, ctx.log, tag)
    parcalar.append(("metin", r_txt))
    for etiket, ad in (("kod", "kod_donustur.py"), ("repo", "repo_donustur.py"),
                       ("medya", "medya_donustur.py")):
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
    """{slug: sha1(cleaned/<slug>/<slug>.md)} — kart tazelik karsilastirmasi icin.

    Boyutu ve degisme zamani ayni kalan md yeniden okunmaz (raw_ozetleri gibi)."""
    yol = space / "outputs" / "logs" / "md_ozet.json"
    eski = load_json(yol, {})
    eski = eski if isinstance(eski, dict) else {}
    yeni = {}
    for slug in cleaned_books(space):
        p = space / "cleaned" / slug / f"{slug}.md"
        try:
            st, k = p.stat(), eski.get(slug)
            ayni = isinstance(k, list) and len(k) == 3 and k[:2] == [st.st_size, st.st_mtime_ns]
            yeni[slug] = [st.st_size, st.st_mtime_ns, k[2] if ayni else hashlib.sha1(p.read_bytes()).hexdigest()]
        except OSError:
            pass
    if yeni != eski:
        try:
            atomic_write_json(yol, yeni)
        except OSError:                 # onbellek yazilamadiysa sonraki tur yeniden okur
            pass
    return {slug: k[2] for slug, k in yeni.items()}


def stage_cards(ctx: Ctx, state: dict, results: dict, cycle_no: int) -> dict:
    """Kartlar TAM yeniden uretilir (~11 dk): (a) yeni eser, (b) cleaned md sha1 degisti, (c) cards.npy yok,
    (d) temiz graf imzasi (graph_sig, D34/S-6) degisti.

    Basari: build_fact_cards.py ardindan kart_sayfa.py <space> (varsa); state["cards"] =
    {books, hashes, graph_sig, built_at}. Eski state'te `hashes` yoksa geriye uyum: yeni eser yoksa
    "gerek yok"; ilk kez temel alirken hashes de yazilir. Graf imzasi (entities/edges clean satir
    sayilari + kisa sha1) state'tekinden farkliysa kartlar yeniden uretilir.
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
    old_graph = cards_state.get("graph_sig") if isinstance(cards_state, dict) else None
    current = cleaned_books(space)
    cur_hashes = cleaned_md_hashes(space)
    cur_graph = graf_imzasi(space / "outputs" / "logs")

    reason = ""
    if not npy.is_file() or npy.stat().st_size == 0:
        reason = "cards.npy yok"
    elif not js.is_file():
        reason = "cards.jsonl yok"
    elif baseline is None:
        # Mevcut kartlar korunur; ancak cleaned md'ler cards.npy'den daha yeniyse kartlar bayat
        # olabilir (araya kitap eklendiyse) -> yeniden uret. Graf imzasi temel alinmamissa da yenile.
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
        elif cur_graph is not None and old_graph != cur_graph:
            reason = "graf imzasi temel alinmadi (mevcut kartlar graf imzasiz)"
        else:
            # mevcut kartlar korunur; bu kitap listesi + md ozetleri + graf imzasi temel alinir
            state["cards"] = {"books": current, "hashes": cur_hashes, "graph_sig": cur_graph,
                              "built_at": iso_now()}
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
        if not reason and old_graph != cur_graph:
            eski_sha = old_graph.get("sha1") if isinstance(old_graph, dict) else None
            yeni_sha = cur_graph.get("sha1") if isinstance(cur_graph, dict) else None
            reason = f"graf degisti ({eski_sha} -> {yeni_sha})"

    if not reason:
        return {"ok": True, "rc": None, "note": "gerek yok (yeni kitap/md/graf degisikligi yok)", "error": False}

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
    state["cards"] = {"books": cleaned_books(space), "hashes": cleaned_md_hashes(space),
                      "graph_sig": graf_imzasi(space / "outputs" / "logs"), "built_at": iso_now()}
    save_state(space, state)
    res["note"] = f"yeniden uretildi ({reason})"
    return res


def stage_pack(ctx: Ctx, state: dict, results: dict, cycle_no: int) -> dict:
    script = ctx.scripts_dir / "space_pack.py"
    if not script.is_file():
        return {"ok": True, "rc": None, "note": "space_pack.py yok, atlandi", "error": False}
    return run_script(script, [str(ctx.space), "--onbellek"], ctx.env, ctx.timeout, ctx.log, f"[tur {cycle_no}]")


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
def run_cycle(ctx: Ctx, cycle_no: int) -> dict:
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
    return results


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
    any_fail = False
    while True:
        if total is not None and i >= total:
            break
        cycle_no = start_cycle + i + 1
        try:
            sonuc = run_cycle(ctx, cycle_no)
            if isinstance(sonuc, dict) and any(
                    isinstance(e, dict) and not e.get("ok") for e in sonuc.values()):
                any_fail = True
        except KeyboardInterrupt:
            raise
        except Exception as e:  # beklenmeyen hata: turu logla, watch devam eder
            any_fail = True
            ctx.log.write(f"[tur {cycle_no}] BEKLENMEYEN HATA: {type(e).__name__}: {e}")
        i += 1
        if total is not None and i >= total:
            break
        if ctx.mode == "watch":
            time.sleep(max(0.0, float(ctx.args.poll)))
    # S-7: bir veya daha fazla asama ok=False ise rc=1 (eski rc=0 davranisi --allow-partial).
    if any_fail and not getattr(ctx.args, "allow_partial", False):
        return 1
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
    ap.add_argument("--workers", type=int, default=48, help="batch_extract paralel istek sayisi (varsayilan 48)")
    ap.add_argument("--status", action="store_true", help="asama kosmadan durum ozeti bas ve cik")
    ap.add_argument("--stages", default="",
                    help="virgullu asama listesi (varsayilan hepsi: " + ",".join(ALL_STAGES) + ")")
    ap.add_argument("--stage-timeout", type=float, default=DEFAULT_TIMEOUT_S,
                    help="asama basina zaman asimi sn (varsayilan 10800 = 3 saat)")
    ap.add_argument("--scripts-dir", default=None,
                    help="asama scriptlerinin klasoru (varsayilan: bu dosyanin klasoru)")
    ap.add_argument("--convert-parca", type=int, default=200,
                    help="convert: bekleyen PDF'leri en fazla N'lik parcalarla isle "
                         "(varsayilan 200: tarama okumayla ayni anda yurur, grup buyudukce birbirini daha az bekler; "
                         "0 = tek cagri/eski davranis)")
    ap.add_argument("--intake-en-cok", type=int, default=0,
                    help="intake: bir turda inbox'tan en cok N dosya al, kalani sonraki tura birak "
                         "(varsayilan 0 = hepsi)")
    ap.add_argument("--allow-partial", action="store_true",
                    help="eski davranis: bir asama ok=False olsa bile cikis kodu 0 dondur")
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
    if getattr(args, "convert_parca", 40) is None or args.convert_parca < 0:
        safe_print("HATA: --convert-parca en az 0 olmali")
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

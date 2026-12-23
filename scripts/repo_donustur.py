"""KOVAN — hafif repo dönüştürücüsü: repo klasörü -> cleaned/<slug> + repo haritası (stdlib).

Girdi:
  --repo <klasör> [--ad <slug>]   ya da  space/sources/repos/* klasörleri (repo_dir=None)
Çıktı:
  sources/repos/<slug>/            repo klasörün kopyası (zaten oradaysa yerinde; .git/.venv/.env kopyalanmaz)
  cleaned/<slug>/<slug>.md         `# <slug>` + dosya sırasına göre `## <yol>` + tekil artan `<!-- s.N -->`
                                   (her blok ≤ 2400 kar; .py sembol sembol, metin/config düz sayfa)
  cleaned/<slug>/symbols.jsonl     {no,path,name,type,container,line_start,line_end,signature,doc_chars,doc}
  cleaned/<slug>/_meta.json        {"kind":"repo","redacted":N,"files":N,"langs":{...},"loc":N,"symbols":N}
  index/repos/<slug>.json          {slug,files,loc,langs,entry_points,top_symbols,hot_files,imports,generated_at}
  index/repo_map.md                tüm repoların agent-okunur özeti (≤ 6 KB; her repo bölümü `## <slug>`)
  index/files.tsv                  path\tlang\tloc\tsha256\tkind\tconverted  (path = `<slug>/<repo-göreli yol>`)
  index/symbols.tsv                sembol_indeksi.yaz(space) ile yeniden üretilir

Dosya listesi: `.git` varsa `git -C <dir> ls-files -z` (git yoksa/hata → os.walk); yoksa os.walk +
kök `.gitignore` desenleri (`!` hariç basit fnmatch). Atlananlar: venv/.venv/node_modules/__pycache__/
.git/build/dist/.tox/... dizinleri, ikili uzantılar, *.min.js/*.map, > max_dosya_mb, > max_dosya,
gizli dosya adları (.env, .env.*, id_rsa*, *.pem, *.key, *.p12, *.pfx, credentials*.json,
service_account*.json, *.kdbx ...). Gizli dosyaların içeriği ASLA okunmaz/yazılmaz; files.tsv'de
kind=secret, converted=0 görünür.

Sınıflandırma: .py → kod_donustur (AST sembol); .py çözümlenemezse (SyntaxError) düz metin sayfası;
geniş metin/kod ailesi (METIN_UZANTILAR + OZEL_ADLAR; .md .txt .rst .json .jsonl .yaml .yml .toml
.ini .log .xml .svg .sql .js .ts .c .h .cpp .go .rs .sh .ps1 .tex .rtf ...; 7. tur: metin_donustur
.GENEL_METIN_UZANTILARI / UZANTISIZ_ADLAR varsa birleştirilir) → `## <yol>` + içerik (≤2400 blok);
ikili uzantılar ve tanınmayanlar atlanır (files.tsv kind=atlandi). `gizlilik_tara` varsa md + sembol
doc/imzası redakte edilir (meta["redacted"]).

Güvenli zip: zip_coz(zip_path, hedef_dir, max_uyeler=5000, max_boyut_mb=200) → {dosya, bayt,
atlanan, kok_kirpildi}; U5 intake'i .zip dosyalarını sources/repos/<slug>/'e bununla açar, sonra
repo_donustur normal repo gibi işler.

Kullanım:
  python repo_donustur.py [<space>] --repo <klasör> [--ad <slug>] [--max-dosya-mb 5] [--max-dosya 5000]
  python repo_donustur.py [<space>]          (space/sources/repos/* klasörlerini işler)
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kod_donustur as kd
try:
    import kovan_paths as kp
except Exception:
    kp = None

MAX_KAR = kd.MAX_KAR
FILES_BASLIK = ["path", "lang", "loc", "sha256", "kind", "converted"]
HARITA_SINIR = 6144  # bayt (≤ 6 KB)

DIR_ATLA = {
    "venv", ".venv", "node_modules", "__pycache__", ".git", "build", "dist", ".tox",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", ".hg", ".svn", ".eggs", ".idea", ".vscode",
    "htmlcov", ".next", ".cache", ".parcel-cache",
}

IKILI_UZANTILAR = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".tif", ".tiff",
    ".pdf", ".zip", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".tar", ".whl", ".egg",
    ".exe", ".dll", ".so", ".dylib", ".pyd", ".pyc", ".pyo", ".pdb", ".class", ".jar", ".war",
    ".o", ".a", ".lib", ".obj", ".npy", ".npz", ".pt", ".pth", ".ckpt", ".bin", ".onnx", ".pb",
    ".h5", ".hdf5", ".parquet", ".feather", ".arrow", ".pkl", ".pickle", ".joblib",
    ".woff", ".woff2", ".ttf", ".otf", ".eot", ".mp3", ".mp4", ".mov", ".avi", ".mkv", ".wav",
    ".ogg", ".flac", ".webm", ".db", ".sqlite", ".sqlite3", ".lock", ".map", ".swp", ".DS_Store",
    ".doc", ".xls", ".ppt", ".odt", ".ods", ".odp",
}

# Geniş metin/kod ailesi (7. tur): .py disindaki tum kod/metin/yapilandirma/belge uzantilari
# duz metin sayfasi olur (AST sembolu yok; cok dil sembolleri P1 tree-sitter). Deger = kisa dil etiketi.
METIN_UZANTILAR = {
    # belge / duz metin
    ".md": "md", ".markdown": "md", ".mdx": "md", ".txt": "txt", ".text": "txt", ".rst": "rst",
    ".adoc": "adoc", ".asciidoc": "adoc", ".org": "org", ".textile": "textile", ".wiki": "wiki",
    ".rtf": "rtf", ".log": "log", ".tex": "tex", ".sty": "tex", ".cls": "tex", ".bib": "bib",
    ".vtt": "vtt", ".srt": "srt", ".diff": "diff", ".patch": "diff",
    # veri / yapilandirma
    ".json": "json", ".jsonc": "json", ".json5": "json", ".jsonl": "jsonl", ".ndjson": "jsonl",
    ".yaml": "yaml", ".yml": "yaml", ".toml": "toml", ".ini": "ini", ".cfg": "ini", ".conf": "ini",
    ".properties": "ini", ".csv": "csv", ".tsv": "tsv", ".ipynb": "ipynb",
    ".xml": "xml", ".xsd": "xml", ".xsl": "xml", ".xslt": "xml", ".svg": "svg", ".plist": "xml",
    # web
    ".html": "html", ".htm": "html", ".css": "css", ".scss": "css", ".less": "css",
    ".js": "js", ".mjs": "js", ".cjs": "js", ".jsx": "jsx", ".ts": "ts", ".tsx": "tsx",
    ".vue": "vue", ".svelte": "svelte", ".graphql": "graphql", ".gql": "graphql",
    # veritabani / sema
    ".sql": "sql", ".proto": "proto",
    # kabuk / betik
    ".sh": "sh", ".bash": "sh", ".zsh": "sh", ".bat": "bat", ".cmd": "bat", ".ps1": "ps1",
    # derlenen diller
    ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".hpp": "cpp", ".hh": "cpp",
    ".hxx": "cpp", ".java": "java", ".kt": "kotlin", ".kts": "kotlin", ".scala": "scala",
    ".go": "go", ".rs": "rs", ".rb": "rb", ".php": "php", ".cs": "cs", ".swift": "swift",
    ".m": "objc", ".mm": "objc", ".dart": "dart", ".jl": "julia", ".lua": "lua",
    ".pl": "pl", ".pm": "pl", ".r": "r",
    ".f": "fortran", ".f90": "fortran", ".f95": "fortran", ".for": "fortran",
    ".vhd": "vhdl", ".vhdl": "vhdl", ".sv": "sv", ".asm": "asm", ".s": "asm",
}

# Uzantisiz bilinen adlar (kucuk harf basename) -> "text"; citation.cff uzantili oldugu icin yaml kalir.
OZEL_ADLAR = {
    "makefile": "text", "gnumakefile": "text", "dockerfile": "text", "containerfile": "text",
    "readme": "text", "license": "text", "licence": "text", "copying": "text", "notice": "text",
    "authors": "text", "changelog": "text", "changes": "text", "contributing": "text",
    "gemfile": "text", "rakefile": "text", "procfile": "text", "vagrantfile": "text",
    "justfile": "text", "brewfile": "text", "jenkinsfile": "text", "pipfile": "text",
    ".gitignore": "text", ".gitattributes": "text", ".dockerignore": "text", ".editorconfig": "text",
    ".npmrc": "text", ".prettierrc": "text", ".babelrc": "text", ".eslintrc": "text",
    ".flake8": "text", ".coveragerc": "text", ".mailmap": "text", "citation.cff": "yaml",
}


def _uyum_etiketi(deger, ext: str = "") -> str:
    """metin_donustur sabitlerindeki degeri kisa dil etiketine cevir (uygun degilse uzantidan turet)."""
    if isinstance(deger, str):
        s = deger.strip().lower()
        if s and len(s) <= 24 and " " not in s:
            return s
    return ext.lstrip(".").lower() or "text"


def _uyum_listeleri(yerel_uzanti: dict, yerel_adlar: dict) -> tuple[dict, dict]:
    """Yerel METIN_UZANTILAR/OZEL_ADLAR + varsa metin_donustur.GENEL_METIN_UZANTILARI/UZANTISIZ_ADLAR.

    Boylece U1'in genel metin ailesi listesiyle iki taraf senkron kalir (import yoksa/bozuksa yerel
    listeler yeter). U1'in sozlugu deger (dil etiketi) veya yalniz uzanti koleksiyonu olabilir.
    """
    uzanti = dict(yerel_uzanti)
    adlar = dict(yerel_adlar)
    try:
        import metin_donustur as _md
    except Exception:
        return uzanti, adlar
    genel = getattr(_md, "GENEL_METIN_UZANTILARI", None)
    if isinstance(genel, dict):
        for k, v in genel.items():
            ext = "." + str(k).strip().lower().lstrip(".")
            if ext not in uzanti:
                uzanti[ext] = _uyum_etiketi(v, ext)
    elif genel:
        try:
            for k in genel:
                ext = "." + str(k).strip().lower().lstrip(".")
                if ext not in uzanti:
                    uzanti[ext] = _uyum_etiketi(None, ext)
        except TypeError:
            pass
    adsiz = getattr(_md, "UZANTISIZ_ADLAR", None)
    if isinstance(adsiz, dict):
        for k, v in adsiz.items():
            ad = str(k).strip().lower()
            if ad and ad not in adlar:
                adlar[ad] = _uyum_etiketi(v, "")
    elif adsiz:
        try:
            for k in adsiz:
                ad = str(k).strip().lower()
                if ad and ad not in adlar:
                    adlar[ad] = "text"
        except TypeError:
            pass
    return uzanti, adlar


METIN_UZANTILAR, OZEL_ADLAR = _uyum_listeleri(METIN_UZANTILAR, OZEL_ADLAR)

GIRIS_ADLARI = {"main.py", "app.py", "__main__.py"}
# Gizli ad kurali (gizlilik_tara.dosya_adi_reddi ile ayni kume; modul yoksa yedek liste devrede):
# .env, .env.*, id_rsa(.*), id_ed25519(.*), *.pem, *.key, *.p12, *.pfx, *.kdbx,
# credentials*.json, service_account*.json. (.npmrc vb. metin sayfasidir; icerik redakte edilir.)
GIZLI_ADLAR = {".env"}
GIZLI_ONEKLER = ("id_rsa", "id_ed25519")
GIZLI_SONLAR = (".pem", ".key", ".p12", ".pfx", ".kdbx")


# --------------------------------------------------------------------------- #
# Gizli dosya adı + dil algılama
# --------------------------------------------------------------------------- #
def _gizli_ad(rel: str) -> tuple[bool, str]:
    """Gizli dosya adı mı? (içerik okunmaz). Önce gizlilik_tara.dosya_adi_reddi, yoksa minimal liste."""
    ad = rel.rsplit("/", 1)[-1]
    try:
        import gizlilik_tara as gt
        fn = getattr(gt, "dosya_adi_reddi", None)
        if callable(fn):
            try:
                sonuc = fn(Path(rel))
                if isinstance(sonuc, tuple) and len(sonuc) >= 2:
                    return bool(sonuc[0]), str(sonuc[1] or "gizli dosya adi")
            except Exception:
                pass
    except Exception:
        pass
    low = ad.lower().rstrip(" .")
    if low in GIZLI_ADLAR or low.startswith(".env."):
        return True, "gizli dosya adi (.env/.env.*)"
    if any(low == p or low.startswith(p + ".") for p in GIZLI_ONEKLER):
        return True, "gizli anahtar dosyasi (id_rsa/id_ed25519)"
    uz = Path(low).suffix
    if uz in GIZLI_SONLAR:
        return True, "gizli anahtar/sertifika uzantisi"
    if low.startswith("credentials") and low.endswith(".json"):
        return True, "kimlik bilgisi json (credentials*.json)"
    if low.startswith("service_account") and low.endswith(".json"):
        return True, "servis hesabi anahtari json (service_account*.json)"
    return False, ""


def _uzanti(rel: str) -> str:
    ad = rel.rsplit("/", 1)[-1].lower()
    return ("." + ad.rsplit(".", 1)[-1]) if "." in ad else ""


def _dil_bul(rel: str) -> tuple[str | None, str]:
    """(lang, sinif) — sinif: 'kod' (.py), 'metin' (metin/config/diger kod), None → atla."""
    ad = rel.rsplit("/", 1)[-1].lower()
    if ad in OZEL_ADLAR:
        return OZEL_ADLAR[ad], "metin"
    ext = _uzanti(rel)
    if ext == ".py":
        return "py", "kod"
    if ext in METIN_UZANTILAR:
        return METIN_UZANTILAR[ext], "metin"
    return None, ""


def _ikili_uzanti(rel: str) -> bool:
    """Ikili/kisaltilmis dosya mi? Metin/kod listesi (METIN_UZANTILAR + OZEL_ADLAR) her zaman onceliklidir."""
    low = rel.lower()
    if low.endswith(".min.js") or low.endswith(".min.css"):
        return True
    ad = low.rsplit("/", 1)[-1]
    if ad in OZEL_ADLAR:
        return False
    ext = _uzanti(rel)
    if ext == ".py" or ext in METIN_UZANTILAR:
        return False
    return ext in IKILI_UZANTILAR


# --------------------------------------------------------------------------- #
# Git + dosya listesi
# --------------------------------------------------------------------------- #
def _git_calistir(repo_dir: Path, args: list[str], timeout: int = 30) -> bytes | None:
    try:
        r = subprocess.run(["git", "-C", str(repo_dir), *args], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return r.stdout


def _git_dosyalar(repo_dir: Path) -> list[str] | None:
    """`.git` varsa `git ls-files -z`; git yoksa/hata → None."""
    if not (repo_dir / ".git").exists():
        return None
    out = _git_calistir(repo_dir, ["ls-files", "-z"])
    if out is None:
        return None
    files = []
    for b in out.split(b"\x00"):
        if not b:
            continue
        rel = b.decode("utf-8", errors="replace").replace("\\", "/")
        while rel.startswith("./"):
            rel = rel[2:]
        if not rel:
            continue
        try:
            if (repo_dir / rel).is_file():
                files.append(rel)
        except OSError:
            continue
    return sorted(set(files), key=lambda s: (s.lower(), s))


def _git_sicak(repo_dir: Path, izinli: set[str]) -> list[dict]:
    """`git log --numstat --format= -n 200` → [{path, commits}] (en çok değişen 20 dosya)."""
    if not (repo_dir / ".git").exists():
        return []
    out = _git_calistir(repo_dir, ["log", "--numstat", "--format=", "-n", "200"], timeout=30)
    if out is None:
        return []
    say: dict[str, int] = {}
    for line in out.decode("utf-8", errors="replace").splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        yol = "\t".join(parts[2:]).strip()
        if not yol:
            continue
        if yol.startswith('"') and yol.endswith('"'):
            yol = yol[1:-1]
        if " => " in yol:
            m = re.search(r"\{([^{}]*) => ([^{}]*)\}", yol)
            if m:
                yol = yol[:m.start()] + m.group(2) + yol[m.end():]
            else:
                yol = yol.split(" => ", 1)[1]
        yol = yol.replace("\\", "/")
        if izinli and yol not in izinli:
            continue
        say[yol] = say.get(yol, 0) + 1
    sirali = sorted(say.items(), key=lambda kv: (-kv[1], kv[0].lower(), kv[0]))
    return [{"path": p, "commits": c} for p, c in sirali[:20]]


def _gitignore_desenleri(repo_dir: Path) -> list[str]:
    gi = repo_dir / ".gitignore"
    if not gi.is_file():
        return []
    try:
        text = gi.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    out = []
    for ham in text.splitlines():
        s = ham.strip()
        if not s or s.startswith("#") or s.startswith("!"):
            continue
        s = s.rstrip("/")
        if s:
            out.append(s.replace("\\", "/"))
    return out


def _gitignore_uyar(rel: str, desenler: list[str]) -> bool:
    rel = rel.replace("\\", "/").lstrip("./")
    if not rel:
        return False
    parcalar = rel.split("/")
    for d in desenler:
        d2 = d.lstrip("/")
        if not d2:
            continue
        if "/" in d2:
            if fnmatch.fnmatchcase(rel, d2) or rel == d2 or rel.startswith(d2 + "/"):
                return True
        else:
            for p in parcalar:
                if fnmatch.fnmatchcase(p, d2):
                    return True
    return False


def _dizin_atla_mi(rel_dir: str) -> bool:
    ad = rel_dir.rsplit("/", 1)[-1].lower()
    return ad in DIR_ATLA or ad.endswith(".egg-info")


def _dosya_listesi(repo_dir: Path) -> tuple[list[str], bool]:
    """(repo-göreli posix yollar, git_kullanildi). .git varsa git ls-files; yoksa os.walk + .gitignore."""
    g = _git_dosyalar(repo_dir)
    if g:
        return [r for r in g if not any(_dizin_atla_mi(p) for p in r.split("/")[:-1])], True
    desenler = _gitignore_desenleri(repo_dir)
    out: list[str] = []
    for kok, dizinler, dosyalar in os.walk(repo_dir):
        kok_p = Path(kok)
        yeni = []
        for d in dizinler:
            if d.lower() in DIR_ATLA or d.lower().endswith(".egg-info"):
                continue
            try:
                rel_d = (kok_p / d).relative_to(repo_dir).as_posix()
            except ValueError:
                continue
            if _gitignore_uyar(rel_d, desenler):
                continue
            yeni.append(d)
        dizinler[:] = sorted(yeni, key=lambda s: (s.lower(), s))
        for f in sorted(dosyalar, key=lambda s: (s.lower(), s)):
            if f.lower() in (".git", ".hg", ".svn"):
                continue
            try:
                rel = (kok_p / f).relative_to(repo_dir).as_posix()
            except ValueError:
                continue
            if _gitignore_uyar(rel, desenler):
                continue
            out.append(rel)
    out = sorted(set(out), key=lambda s: (s.lower(), s))
    return out, False


# --------------------------------------------------------------------------- #
# Metin okuma + kopyalama
# --------------------------------------------------------------------------- #
def _metin_coz(raw: bytes) -> str:
    """UTF-8 (BOM) → cp1254 → utf-8 replace; satır sonları '\\n'."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw.decode("cp1254")
        except UnicodeDecodeError:
            text = raw.decode("utf-8-sig", errors="replace")
    if text.startswith("\ufeff"):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _kopya_yoksay(kaynak: Path):
    def _ig(dizin, adlar):
        yoksay = set()
        for ad in adlar:
            low = ad.lower()
            if low in DIR_ATLA or low.endswith(".egg-info") or low in (".pyc", ".pyo"):
                yoksay.add(ad)
                continue
            try:
                rel = (Path(dizin) / ad).relative_to(kaynak).as_posix()
            except ValueError:
                rel = ad
            if _gizli_ad(rel)[0]:
                yoksay.add(ad)
        return yoksay
    return _ig


def _repo_kopyala(space: Path, repo_dir: Path, slug: str, uyarilar: list[str]) -> Path:
    """sources/repos/<slug>/ hedefi repo_dir değilse kopyala (gizli/atlanan dosyalar hariç)."""
    hedef = space / "sources" / "repos" / slug
    try:
        kaynak_r = repo_dir.resolve()
        hedef_r = hedef.resolve()
    except OSError:
        kaynak_r, hedef_r = repo_dir, hedef
    if kaynak_r == hedef_r:
        return hedef
    try:
        hedef_r.relative_to(kaynak_r)
        uyarilar.append(f"kopya atlandi: hedef kaynak klasorun icinde ({hedef})")
        return repo_dir
    except ValueError:
        pass
    try:
        kaynak_r.relative_to(hedef_r)
    except ValueError:
        pass
    else:
        uyarilar.append(f"kopya atlandi: kaynak hedef klasorun icinde ({hedef})")
        return repo_dir
    try:
        hedef.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(repo_dir, hedef, ignore=_kopya_yoksay(repo_dir), dirs_exist_ok=True)
    except (OSError, shutil.Error) as e:
        uyarilar.append(f"kopya hatasi ({type(e).__name__}: {e}) — kaynak klasorden devam edildi")
        return repo_dir
    return hedef


# --------------------------------------------------------------------------- #
# Guvenli zip acma (U5 intake: .zip -> sources/repos/<slug>/)
# --------------------------------------------------------------------------- #
ZIP_PARCA = 64 * 1024
ZIP_MAKS_ORAN = 100.0
ZIP_ORAN_ESIK_BAYT = 10 * 1024 * 1024
ZIP_ATLANAN_MAX = 20


def _zip_mb(bayt: int) -> str:
    return f"{bayt / 1048576:.1f}"


def _zip_guvenli_yol(ad: str) -> tuple:
    """Zip uye adini guvenli parcalara cevir: (parcalar | None, atlama_nedeni).

    `\\` -> `/`; mutlak yol/surucu (`/x`, `C:/x`) ve `..` bileseni -> None (atlanir);
    `.` ve bos parcalar atilir; `__MACOSX/`, `.DS_Store`, `Thumbs.db` -> None.
    """
    s = (ad or "").replace("\\", "/")
    if s.startswith("/") or re.match(r"^[A-Za-z]:", s):
        return None, f"{ad} (mutlak yol)"
    parcalar: list[str] = []
    for p in s.split("/"):
        if p in ("", "."):
            continue
        if p == "..":
            return None, f"{ad} (ust dizin)"
        parcalar.append(p)
    if not parcalar:
        return None, f"{ad} (bos ad)"
    if any(p.lower() in (".ds_store", "thumbs.db") for p in parcalar):
        return None, ad
    if "__MACOSX" in parcalar:
        return None, ad
    return parcalar, ""


def zip_coz(zip_path: Path, hedef_dir: Path, max_uyeler: int = 5000, max_boyut_mb: int = 200) -> dict:
    """Guvenli zip acici (stdlib zipfile): tum guvenlik kontrolleri burada.

    Limitler / kontroller:
      - Bozuk veya acilamayan zip -> ValueError("geçersiz zip: …")
      - Uye sayisi > max_uyeler veya acilmis toplam boyut > max_boyut_mb ->
        ValueError("zip çok büyük: N üye / M MB")
      - Sıkıştırma oranı > 100x (acilmis/sikistirilmis > 100 ve acilmis > 10 MB) ->
        ValueError("zip bomb şüphesi")
      - Şifreli uye (flag_bits & 0x1) -> ValueError("zip şifreli")
      - Yol guvenligi: `\\` -> `/`; `..` bileseni, mutlak yol/surucu (`/x`, `C:/x`) -> uye atlanir;
        yalniz dosya uyeleri (dizinler sessizce atlanir); `__MACOSX/`, `.DS_Store`, `Thumbs.db` atlanir.
      - Tek kok klasor: tum gecerli dosyalar tek bir ust klasorun altindaysa (ör. `proje-main/...`)
        o klasor kirpilir (icerik dogrudan hedef_dir'e cikar), `kok_kirpildi=True`.
      - Parca parca (64 KB) kopyalama; hedef yol `hedef_dir.resolve()` altinda mi dogrulanir;
        var olan dosyanin uzerine yazilmaz, tekil ad uretilir (`ad-2`, `ad-3`…).

    Donus: {"dosya": int, "bayt": int, "atlanan": [uye adlari…] (en fazla 20), "kok_kirpildi": bool}
    """
    zip_path = Path(zip_path)
    hedef_dir = Path(hedef_dir)
    try:
        max_uye = int(max_uyeler)
    except (TypeError, ValueError):
        max_uye = 5000
    try:
        max_bayt = int(float(max_boyut_mb) * 1024 * 1024)
    except (TypeError, ValueError):
        max_bayt = 200 * 1024 * 1024
    max_bayt = max(0, max_bayt)
    try:
        zf = zipfile.ZipFile(zip_path, "r")
    except (zipfile.BadZipFile, OSError, ValueError) as e:
        raise ValueError(f"geçersiz zip: {e}") from e
    with zf:
        try:
            infolar = zf.infolist()
        except Exception as e:
            raise ValueError(f"geçersiz zip: {e}") from e
        n_uye = len(infolar)
        bildirilen = sum(max(0, int(i.file_size or 0)) for i in infolar)
        if n_uye > max_uye or bildirilen > max_bayt:
            raise ValueError(f"zip çok büyük: {n_uye} üye / {_zip_mb(bildirilen)} MB")
        for info in infolar:
            if int(getattr(info, "flag_bits", 0) or 0) & 0x1:
                raise ValueError("zip şifreli")
        for info in infolar:
            if info.is_dir():
                continue
            boyut = max(0, int(info.file_size or 0))
            sikis = max(0, int(info.compress_size or 0))
            if boyut > ZIP_ORAN_ESIK_BAYT and (sikis == 0 or (boyut / sikis) > ZIP_MAKS_ORAN):
                raise ValueError("zip bomb şüphesi")
        atlanan: list[str] = []
        adaylar: list[tuple] = []
        for info in infolar:
            if info.is_dir():
                continue
            parcalar, neden = _zip_guvenli_yol(info.filename)
            if parcalar is None:
                atlanan.append(neden or info.filename)
                continue
            adaylar.append((info, parcalar))
        kok_kirpildi = False
        if adaylar and all(len(p) >= 2 for _i, p in adaylar):
            if len({p[0] for _i, p in adaylar}) == 1:
                kok_kirpildi = True
                adaylar = [(i, p[1:]) for i, p in adaylar]
        hedef_dir.mkdir(parents=True, exist_ok=True)
        kok_r = hedef_dir.resolve()
        dosya = 0
        toplam = 0
        for info, parcalar in adaylar:
            try:
                hedef = (kok_r / Path(*parcalar)).resolve()
                hedef.relative_to(kok_r)
            except (ValueError, OSError):
                atlanan.append(info.filename)
                continue
            if hedef == kok_r or hedef.is_dir():
                atlanan.append(info.filename)
                continue
            if hedef.exists():
                kok_ad, uzanti = hedef.stem, hedef.suffix
                i = 2
                while True:
                    aday = hedef.with_name(f"{kok_ad}-{i}{uzanti}")
                    if not aday.exists():
                        hedef = aday
                        break
                    i += 1
            try:
                hedef.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as kaynak, open(hedef, "wb") as cikis:
                    while True:
                        parca = kaynak.read(ZIP_PARCA)
                        if not parca:
                            break
                        if toplam + len(parca) > max_bayt:
                            cikis.close()
                            try:
                                hedef.unlink()
                            except OSError:
                                pass
                            raise ValueError(
                                f"zip çok büyük: {n_uye} üye / {_zip_mb(toplam + len(parca))} MB")
                        cikis.write(parca)
                        toplam += len(parca)
                dosya += 1
            except ValueError:
                raise
            except RuntimeError as e:
                if "encrypted" in str(e).lower() or "şifre" in str(e).lower():
                    raise ValueError("zip şifreli") from e
                atlanan.append(info.filename)
            except NotImplementedError:
                atlanan.append(info.filename)
            except (zipfile.BadZipFile, EOFError) as e:
                raise ValueError(f"geçersiz zip: {e}") from e
            except OSError:
                atlanan.append(info.filename)
    return {"dosya": dosya, "bayt": toplam, "atlanan": atlanan[:ZIP_ATLANAN_MAX],
            "kok_kirpildi": kok_kirpildi}


# --------------------------------------------------------------------------- #
# Siniflandirma + md kurulumu
# --------------------------------------------------------------------------- #
def _bos_kayit(rel: str, slug: str, kind: str, lang: str) -> dict:
    return {"rel": rel, "path": f"{slug}/{rel}", "lang": lang, "loc": 0, "sha256": "",
            "kind": kind, "converted": 0, "text": None, "symbols": None, "kod_yedek": False,
            "parse_hatasi": ""}


def _dosya_isle(repo_dir: Path, rel: str, slug: str, max_bayt: int) -> dict:
    lang_tahmin = _dil_bul(rel)[0] or (_uzanti(rel).lstrip(".") or "-")
    gizli, _neden = _gizli_ad(rel)
    if gizli:
        r = _bos_kayit(rel, slug, "secret", lang_tahmin)
        return r
    # metin/kod listesi oncelikli: listede olan uzanti ikili listesinde de olsa metin sayfasi olur
    low = rel.lower()
    if low.endswith(".min.js") or low.endswith(".min.css"):
        return _bos_kayit(rel, slug, "atlandi", _uzanti(rel).lstrip(".") or "-")
    dil, sinif = _dil_bul(rel)
    if dil is None:
        return _bos_kayit(rel, slug, "atlandi", (_uzanti(rel).lstrip(".") or "-") if _ikili_uzanti(rel) else lang_tahmin)
    p = repo_dir / rel
    try:
        st = p.stat()
    except OSError:
        return _bos_kayit(rel, slug, "atlandi", dil)
    if st.st_size > max_bayt:
        return _bos_kayit(rel, slug, "atlandi", dil)
    try:
        raw = p.read_bytes()
    except OSError:
        return _bos_kayit(rel, slug, "atlandi", dil)
    if not raw.strip():
        return _bos_kayit(rel, slug, "atlandi", dil)
    if b"\x00" in raw[:8192]:
        return _bos_kayit(rel, slug, "atlandi", dil)
    text = _metin_coz(raw)
    rec = {"rel": rel, "path": f"{slug}/{rel}", "lang": dil,
           "loc": kd._satir_sayisi(text), "sha256": hashlib.sha256(raw).hexdigest(),
           "kind": "text", "converted": 1, "text": text, "symbols": [],
           "kod_yedek": False, "parse_hatasi": ""}
    if sinif == "kod":
        try:
            rec["symbols"] = kd.sembol_cikar_metin(text, rel)
            rec["kind"] = "code"
        except SyntaxError as e:
            rec["kod_yedek"] = True
            rec["parse_hatasi"] = f"SyntaxError: {getattr(e, 'msg', str(e))} (satır {getattr(e, 'lineno', '?')})"
        except ValueError as e:
            rec["kod_yedek"] = True
            rec["parse_hatasi"] = f"ValueError: {e}"
    return rec


def _kod_intro(rel: str, loc: int, text: str, symbols: list[dict]) -> str:
    parcalar = [f"## {rel}", f"_(py, {loc} satır, {len(symbols)} sembol)_"]
    try:
        tree = ast.parse(text)
        doc = ast.get_docstring(tree, clean=True) or ""
    except Exception:
        doc = ""
    if doc.strip():
        parcalar.append(doc.strip("\n"))
    imp = kd.import_satirlari_metin(text)
    if imp:
        parcalar.append("**Importlar:** " + " · ".join(f"`{x}`" for x in imp))
    if symbols:
        satirlar = []
        for s in symbols:
            etiket = f"{s['container']}.{s['name']}" if s["container"] else s["name"]
            satirlar.append(f"- {s['type']} `{etiket}` (L{s['line_start']}-L{s['line_end']})")
        parcalar.append("**Semboller:**\n" + "\n".join(satirlar))
    return "\n\n".join(parcalar)


def _md_kur(slug: str, kayitlar: list[dict], limit: int) -> tuple[str, list[dict], int]:
    """Donusturulen dosyalardan (sirali) repo md'sini kurar: (md, symbol_rows, blok_sayisi)."""
    bloklar: list[str] = []
    rows: list[dict] = []
    for rec in kayitlar:
        rel, text, lang = rec["rel"], rec["text"], rec["lang"]
        if rec["kind"] == "code" and rec["symbols"]:
            intro = _kod_intro(rel, rec["loc"], text, rec["symbols"])
            bloklar.extend(kd._govde_bloklari(intro, "", f"## {rel} (devam)", limit))
            # 8. tur: modül düzeyi kod (tam sabitler, __main__, yorumlar) — kod_donustur ile aynı kural
            bloklar.extend(kd.modul_kodu_bloklari(text, limit, baslik=f"## {rel} · modül kodu",
                                                   alt=f"dosya: {rel}"))
            satirlar = text.split("\n")
            for sym in rec["symbols"]:
                ls, le = sym["line_start"], sym["line_end"]
                kod = "\n".join(satirlar[ls - 1: le])
                etiket = f"{sym['container']}.{sym['name']}" if sym["container"] else sym["name"]
                blks = kd._kod_bloklari(f"## {sym['type']} {etiket} (L{ls}-L{le})", sym["signature"],
                                         sym["doc"], kod, limit, alt=f"dosya: {rel}")
                for _b in blks:
                    bloklar.append(_b)
                    rows.append({
                        "no": len(bloklar), "path": rel, "name": sym["name"], "type": sym["type"],
                        "container": sym["container"], "line_start": ls, "line_end": le,
                        "signature": sym["signature"], "doc_chars": len(sym["doc"]), "doc": sym["doc"],
                    })
        elif rec["kind"] == "code":
            meta_satir = f"_(py, {rec['loc']} satır, 0 sembol)_"
            bloklar.extend(kd._kod_bloklari(f"## {rel}", "", meta_satir, text, limit))
        elif rec.get("kod_yedek"):
            uyari = rec.get("parse_hatasi") or "AST çözümlenemedi"
            meta_satir = f"_(py, {rec['loc']} satır — AST çözümlenemedi: {uyari}; düz metin)_"
            bloklar.extend(kd._kod_bloklari(f"## {rel}", "", meta_satir, text, limit))
        else:
            ilk = f"## {rel}\n_({lang}, {rec['loc']} satır)_"
            bloklar.extend(kd._govde_bloklari(text, ilk, f"## {rel} (devam)", limit))
    md = "\n\n".join(f"<!-- s.{i} -->\n{b}" for i, b in enumerate(bloklar, 1)) + "\n"
    return md, rows, len(bloklar)


# --------------------------------------------------------------------------- #
# Index dosyalari: files.tsv (slug/ onekli), repos/<slug>.json, repo_map.md
# --------------------------------------------------------------------------- #
def _tsv(x) -> str:
    return str("" if x is None else x).replace("\t", " ").replace("\r", " ").replace("\n", " ")


def _files_tsv_guncelle(space: Path, slug: str, yeni: list[list]) -> None:
    """files.tsv'de `slug/` onekli eski satirlari cikar, yenileri ekle, path'e gore sirala (atomik)."""
    p = space / "index" / "files.tsv"
    eski: list[list[str]] = []
    if p.is_file():
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                baslik = f.readline().rstrip("\r\n").split("\t")
                if baslik == FILES_BASLIK:
                    for line in f:
                        parts = line.rstrip("\r\n").split("\t")
                        if len(parts) == len(FILES_BASLIK) and not parts[0].startswith(slug + "/"):
                            eski.append(parts)
        except OSError:
            eski = []
    tum = eski + [[str(x) for x in r] for r in yeni]
    tum.sort(key=lambda r: (r[0].lower(), r[0]))
    metin = "\t".join(FILES_BASLIK) + "\n" + "".join(
        "\t".join(_tsv(x) for x in r) + "\n" for r in tum)
    kd._yaz_atomik(p, metin)


def _repo_ozet_satirlari(m: dict, butce: int) -> list[str]:
    slug = str(m.get("slug") or "?")
    out: list[str] = []

    def uzunluk(ls: list[str]) -> int:
        return len("\n".join(ls).encode("utf-8"))

    def ekle(satir: str) -> bool:
        if uzunluk(out + [satir]) <= butce:
            out.append(satir)
            return True
        s = satir
        while len(s) > 12 and uzunluk(out + [s + "…"]) > butce:
            s = s[:-1]
        if len(s) > 12 and uzunluk(out + [s.rstrip() + "…"]) <= butce:
            out.append(s.rstrip() + "…")
        return False

    if not out and len(f"## {slug}".encode("utf-8")) > butce:
        return [slug.encode("utf-8")[:max(1, butce)].decode("utf-8", errors="ignore") or "?"]
    ekle(f"## {slug}")
    diller = ", ".join(f"{k} {v}" for k, v in (m.get("langs") or {}).items()) or "-"
    ekle(f"dosya: {m.get('files', 0)} dönüştürülen · LOC: {m.get('loc', 0)} · diller: {diller} · "
         f"üretim: {m.get('generated_at', '?')}")
    giris = m.get("entry_points") or []
    if giris:
        ekle("giriş noktaları: " + ", ".join(str(x) for x in giris[:12])
             + (f" … +{len(giris) - 12}" if len(giris) > 12 else ""))
    else:
        ekle("giriş noktaları: yok")
    top = m.get("top_symbols") or []
    if top:
        if ekle("en çok sembollü dosyalar:"):
            for i, t in enumerate(top[:20], 1):
                if not ekle(f"  {i}. {t.get('path')} ({t.get('count', 0)} sembol)"):
                    break
    hot = m.get("hot_files") or []
    if hot:
        if ekle("sıcak dosyalar (git son 200 commit):"):
            for i, h in enumerate(hot[:15], 1):
                if not ekle(f"  {i}. {h.get('path')} ({h.get('commits', 0)} değişiklik)"):
                    break
    else:
        ekle("sıcak dosyalar: yok (git geçmişi yok)")
    imp = m.get("imports") or {}
    if imp:
        ekle("importlar: " + ", ".join(f"{k} ({v})" for k, v in list(imp.items())[:15]))
    return out


def _repo_map_yaz(space: Path) -> str:
    """index/repos/*.json → index/repo_map.md (tüm repolar, toplam ≤ 6 KB, atomik)."""
    rdir = space / "index" / "repos"
    metas: list[dict] = []
    if rdir.is_dir():
        try:
            adaylar = sorted(rdir.glob("*.json"), key=lambda p: (p.name.lower(), p.name))
        except OSError:
            adaylar = []
        for p in adaylar:
            try:
                m = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(m, dict) and m.get("slug"):
                metas.append(m)
    if not metas:
        metin = "# Repo haritası\n\n(kayıtlı repo yok)\n"
        kd._yaz_atomik(space / "index" / "repo_map.md", metin)
        return metin
    bas = "# Repo haritası\n\n"
    n = len(metas)
    pay = max(80, (HARITA_SINIR - len(bas.encode("utf-8")) - 2 * (n - 1) - 1) // n)
    bolumler = []
    for m in metas:
        satirlar = _repo_ozet_satirlari(m, pay)
        metin_b = "\n".join(satirlar)
        while len(metin_b.encode("utf-8")) > pay and len(satirlar) > 1:
            satirlar.pop()
            metin_b = "\n".join(satirlar)
        if len(metin_b.encode("utf-8")) > pay:
            kod = metin_b.encode("utf-8")[: max(0, pay - 3)]
            metin_b = kod.decode("utf-8", errors="ignore").rstrip() + "…"
        bolumler.append(metin_b)
    metin = bas + "\n\n".join(bolumler) + "\n"
    while len(metin.encode("utf-8")) > HARITA_SINIR and len(bolumler) > 1:
        bolumler.pop()
        metin = bas + "\n\n".join(bolumler) + "\n"
    if len(metin.encode("utf-8")) > HARITA_SINIR:
        metin = metin.encode("utf-8")[: HARITA_SINIR - 4].decode("utf-8", errors="ignore").rstrip() + "\n"
    kd._yaz_atomik(space / "index" / "repo_map.md", metin)
    return metin


# --------------------------------------------------------------------------- #
# Tek repo isleme + toplu isleme
# --------------------------------------------------------------------------- #
def _bizim_repo_mu(cdir: Path) -> bool:
    try:
        d = json.loads((cdir / "_meta.json").read_text(encoding="utf-8"))
        return isinstance(d, dict) and d.get("kind") == "repo"
    except Exception:
        return False


def _slug_bul(space: Path, repo_dir: Path, ad) -> str:
    """--ad / klasor adi -> slug; cleaned'de baska tur varsa -2, -3... (kendi repo ciktisi ezilir)."""
    cleaned = space / "cleaned"
    base = kd.slugify(ad if ad else repo_dir.name)
    aday, i = base, 2
    while True:
        cdir = cleaned / aday
        if cdir.exists() and not _bizim_repo_mu(cdir):
            aday = f"{base}-{i}"
            i += 1
            continue
        return aday


def _tek_repo(space: Path, repo_dir, ad, max_dosya_mb, max_dosya, sessiz: bool) -> dict:
    t0 = time.time()

    def say(msg: str) -> None:
        if not sessiz:
            print(msg, flush=True)

    repo_dir = Path(repo_dir)
    uyarilar: list[str] = []
    if not repo_dir.is_dir():
        return {"durum": "hata", "hata": f"repo klasörü bulunamadı: {repo_dir}", "uyarilar": []}
    slug = _slug_bul(space, repo_dir, ad)
    try:
        max_bayt = int(float(max_dosya_mb) * 1024 * 1024)
    except (TypeError, ValueError):
        max_bayt = 5 * 1024 * 1024
    max_bayt = max(1, max_bayt)
    try:
        max_dosya = max(1, int(max_dosya))
    except (TypeError, ValueError):
        max_dosya = 5000
    say(f"repo_donustur: {repo_dir.name} -> slug={slug}")
    _repo_kopyala(space, repo_dir, slug, uyarilar)
    dosyalar, git_mi = _dosya_listesi(repo_dir)
    kirpilan = 0
    if len(dosyalar) > max_dosya:
        kirpilan = len(dosyalar) - max_dosya
        dosyalar = dosyalar[:max_dosya]
    kayitlar = [_dosya_isle(repo_dir, rel, slug, max_bayt) for rel in dosyalar]
    kayitlar.sort(key=lambda r: (r["path"].lower(), r["path"]))
    donusen = [r for r in kayitlar if r["converted"] == 1]

    md, rows, nblok, red = "", [], 0, 0
    for limit in (MAX_KAR, 2360, 2300, 2200, 2000, 1800):
        md0, rows0, nblok0 = _md_kur(slug, donusen, limit)
        md1, red0 = kd._gizlilik_redakte(md0)
        if kd._en_buyuk_blok(md1) <= MAX_KAR or limit == 1800:
            md, rows, nblok, red = md1, rows0, nblok0, red0
            break
    if red:
        for r in rows:
            d2, _ = kd._gizlilik_redakte(r["doc"])
            if d2 != r["doc"]:
                r["doc"] = d2
                r["doc_chars"] = len(d2)
            s2, _ = kd._gizlilik_redakte(r["signature"])
            if s2 != r["signature"]:
                r["signature"] = s2

    langs: dict[str, int] = {}
    loc_toplam = 0
    entry_points: list[str] = []
    imports_say: dict[str, int] = {}
    for r in donusen:
        langs[r["lang"]] = langs.get(r["lang"], 0) + 1
        loc_toplam += r["loc"]
        if r["lang"] == "py" and r.get("text"):
            ad_base = r["rel"].rsplit("/", 1)[-1].lower()
            if ad_base in GIRIS_ADLARI or re.search(
                    r"^\s*if\s+__name__\s*==\s*['\"]__main__['\"]\s*:", r["text"], re.M):
                entry_points.append(r["rel"])
            for mod in kd.import_modulleri(r["text"]):
                imports_say[mod] = imports_say.get(mod, 0) + 1
    langs = dict(sorted(langs.items(), key=lambda kv: (-kv[1], kv[0])))
    izinli = {r["rel"] for r in kayitlar}
    hot = _git_sicak(repo_dir, izinli)
    if not hot and not (repo_dir / ".git").exists():
        # sources/repos kopyasinda .git yoktur; onceki kosunun git sicak listesini koru
        try:
            eski_repo = json.loads((space / "index" / "repos" / f"{slug}.json").read_text(encoding="utf-8"))
            eski_hot = eski_repo.get("hot_files") if isinstance(eski_repo, dict) else None
            if isinstance(eski_hot, list) and eski_hot:
                hot = [h for h in eski_hot if isinstance(h, dict) and h.get("path") in izinli]
        except Exception:
            pass
    tanim: dict[str, set] = {}
    for r in rows:
        tanim.setdefault(r["path"], set()).add((r["name"], r["type"], r["container"], r["line_start"]))
    top = sorted(((p, len(s)) for p, s in tanim.items()), key=lambda x: (-x[1], x[0].lower(), x[0]))[:20]
    imports_top = dict(sorted(imports_say.items(), key=lambda kv: (-kv[1], kv[0]))[:30])

    meta = {"kind": "repo", "redacted": int(red), "files": len(donusen), "langs": langs,
            "loc": int(loc_toplam), "symbols": len(rows)}
    meta_repo = {
        "slug": slug,
        "files": len(donusen),
        "loc": int(loc_toplam),
        "langs": langs,
        "entry_points": sorted(entry_points, key=lambda s: (s.lower(), s)),
        "top_symbols": [{"path": p, "count": c} for p, c in top],
        "hot_files": hot,
        "imports": imports_top,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    hedef = space / "cleaned" / slug
    kd._yaz_atomik(hedef / f"{slug}.md", f"# {slug}\n\n{md}")
    kd._yaz_atomik(hedef / "symbols.jsonl",
                   "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    kd._yaz_atomik(hedef / "_meta.json", json.dumps(meta, ensure_ascii=False) + "\n")
    kd._yaz_atomik(space / "index" / "repos" / f"{slug}.json",
                   json.dumps(meta_repo, ensure_ascii=False, indent=1) + "\n")
    _repo_map_yaz(space)
    yeni_ft = [[r["path"], r["lang"], str(r["loc"]), r["sha256"], r["kind"],
                "1" if r["converted"] else "0"] for r in kayitlar]
    _files_tsv_guncelle(space, slug, yeni_ft)
    try:
        import sembol_indeksi as _si
        _si.yaz(space)
    except Exception as e:
        uyarilar.append(f"sembol_indeksi: {type(e).__name__}: {e}")

    n_secret = sum(1 for r in kayitlar if r["kind"] == "secret")
    n_atl = len(kayitlar) - len(donusen) - n_secret
    sonuc = {"durum": "ok", "slug": slug, "cleaned": f"cleaned/{slug}/{slug}.md",
             "files": len(donusen), "atlanan": n_atl, "secret": n_secret, "loc": int(loc_toplam),
             "symbols": len(rows), "bloklar": nblok, "redacted": int(red), "git": bool(git_mi),
             "kirpilan": kirpilan, "uyarilar": uyarilar, "sure_sn": round(time.time() - t0, 3)}
    say(f"REPO DONUSTUR: {slug} dosya={len(donusen)} atlanan={n_atl} secret={n_secret} "
        f"loc={loc_toplam} sembol={len(rows)} blok={nblok} redacted={red} ({sonuc['sure_sn']} sn)")
    for u in uyarilar:
        say(f"  uyari: {u}")
    return sonuc


def isle(space, repo_dir=None, slug=None, max_dosya_mb=5, max_dosya=5000, sessiz=False) -> dict:
    """Repo(lar)ı dönüştür. repo_dir verilmezse space/sources/repos/* klasörlerini işler."""
    space = Path(space)
    if repo_dir is not None:
        return _tek_repo(space, Path(repo_dir), slug, max_dosya_mb, max_dosya, sessiz)
    kok = space / "sources" / "repos"
    if not kok.is_dir():
        if not sessiz:
            print("repo_donustur: sources/repos yok, yapilacak is yok")
        return {"durum": "yok", "repolar": []}
    try:
        klasorler = sorted((d for d in kok.iterdir() if d.is_dir() and not d.name.startswith(".")),
                           key=lambda p: p.name.lower())
    except OSError as e:
        if not sessiz:
            print(f"repo_donustur: sources/repos okunamadi: {e}")
        return {"durum": "hata", "hata": str(e), "repolar": []}
    if not klasorler:
        if not sessiz:
            print("repo_donustur: sources/repos altinda klasor yok (no-op)")
        return {"durum": "yok", "repolar": []}
    sonuclar = [_tek_repo(space, d, slug if (len(klasorler) == 1 and slug) else None,
                          max_dosya_mb, max_dosya, sessiz) for d in klasorler]
    return {"durum": "ok", "repolar": sonuclar}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="KOVAN hafif repo dönüştürücüsü (stdlib)")
    ap.add_argument("space", nargs="?", default="",
                    help="petek kok klasoru (bos: KOVAN_SPACE / kovan_paths.space_root())")
    ap.add_argument("--repo", default=None, help="repo klasörü (verilmezse sources/repos/* işlenir)")
    ap.add_argument("--ad", default=None, help="repo slug adı (varsayılan: klasör adı)")
    ap.add_argument("--max-dosya-mb", type=float, default=5.0, help="dosya boyutu üst sınırı MB (varsayılan 5)")
    ap.add_argument("--max-dosya", type=int, default=5000, help="en fazla dosya sayısı (varsayılan 5000)")
    ap.add_argument("--sessiz", action="store_true", help="çıktı yazma")
    args = ap.parse_args(argv)
    if args.space:
        space = Path(args.space).expanduser()
    elif kp is not None:
        space = Path(kp.space_root())
    else:
        space = Path(os.environ.get("KOVAN_SPACE", ".")).expanduser()
    try:
        space = space.resolve()
    except OSError:
        space = space.absolute()
    if not space.is_dir():
        print(f"HATA: space klasoru bulunamadi: {space}")
        return 2
    if args.repo:
        repo_dir = Path(args.repo).expanduser()
        if not repo_dir.is_dir():
            print(f"HATA: repo klasoru bulunamadi: {repo_dir}")
            return 2
        sonuc = isle(space, repo_dir=repo_dir, slug=args.ad, max_dosya_mb=args.max_dosya_mb,
                     max_dosya=args.max_dosya, sessiz=args.sessiz)
        if sonuc.get("durum") == "hata":
            print(f"HATA: {sonuc.get('hata')}")
            return 1
        return 0
    sonuc = isle(space, max_dosya_mb=args.max_dosya_mb, max_dosya=args.max_dosya, sessiz=args.sessiz)
    if sonuc.get("durum") == "hata":
        print(f"HATA: {sonuc.get('hata')}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

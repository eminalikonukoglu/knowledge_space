#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KOVAN — taşınabilir paket üretici (tek komut).

Bir KOVAN peteğini (ör. aero-control) tek klasöre paketler: yalnız seçilen kapsamdaki
eserlerin verisi (cleaned, vektör, kartlar, graf, lexical), modeller (bge-m3 +
bge-reranker-v2-m3, yalnız gerekli dosyalar; safetensors tercih edilir), standalone
CPython + pinli paketler, BASLAT.bat / ayarlar.env / BENIOKU.txt ve arama arayüzü.

Kullanım:
  python scripts/tasinabilir_paket.py --kaynak <petek> --hedef <klasor> [secenekler]

Kapsam (D27/D28/S-3):
  tum   (VARSAYILAN) tüm eserler (cleaned/<eser>/<eser>.md olanlar); kullanım/lisans etiketi bilgi amaçlıdır,
        paket kapsamını sınırlamaz
  acik  ESKİ davranış: yalnız kimlikler.json'da kullanim == "acik" eserler (paylaşım filtresi)
  yerel kimlikler.json'daki tüm eserler (eski ad; kişisel/belirsiz/mevcut dahil)

Notlar:
  - Kaynak petek salt okunur; hedef doluysa --uzerine-yaz yoksa hata verilir.
  - Kapsam dışı eser adları (slug) paketin hiçbir metin dosyasına sızmaz; SPACE_GUIDE.md ve
    esik_kalibrasyon.json gibi metin kopyalarında kapsam dışı slug'lar "kapsam-disi-eser"
    ile değiştirilir.
  - --kuru hiçbir şey yazmaz; plan/sayım/boyut tahmini basar.
  - Pakete __pycache__/*.pyc ve yerel log girmez (uv kurulum log'u hedefin yanına,
    <hedef>.kurulum.log olarak yazılır; BASLAT.bat PYTHONDONTWRITEBYTECODE=1 ayarlar).
  - Windows'ta Visual C++ 2015-2022 x64 çalışma zamanı DLL'leri System32'den python/ içine
    kopyalanır (manifest.json -> msvc_runtime); torch hedef PC'de ek kurulum istemez.
  - Üretim sonunda ve --dogrula'da şifre/yerel iz taraması yapılır (test123, dolu API anahtarı,
    kullanıcı klasörü yolları, kullanıcı adı, servis token'ı vb.); bulunursa paket doğrulanmaz.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

_SCRIPT_DIZINI = Path(__file__).resolve().parent
if str(_SCRIPT_DIZINI) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIZINI))

import kovan_paths as kp  # noqa: E402
import lexical_indeks as lexical  # noqa: E402

try:
    import numpy as np
except Exception:  # pragma: no cover - numpy yoksa net hata
    np = None

FORMAT_VERSION = "kovan-tasinabilir/1"
GENERATOR = "tasina_paket"

# runtime/scripts icine kopyalanan arama programi (bu script'in yanindaki guncel surumler)
TASINABILIR_SCRIPTS = (
    "space_explore.py", "lexical_indeks.py", "ask_kovan.py", "hybrid_ask.py",
    "kovan_llm.py", "kovan_paths.py", "tasinabilir_ara.py", "vektor_dosya.py",
)
SABLONLAR = ("BASLAT.bat", "BENIOKU.txt", "ayarlar.env")
_SABLON_DIZINI = _SCRIPT_DIZINI.parent / "templates" / "tasinabilir"

# Model dosyalari: yalniz gerekli olanlar kopyalanir (onnx/, imgs/, README, .gitattributes haric)
BGE_M3_DOSYALAR = (
    "model.safetensors", "config.json", "config_sentence_transformers.json", "modules.json",
    "sentence_bert_config.json", "special_tokens_map.json", "tokenizer.json",
    "tokenizer_config.json", "sentencepiece.bpe.model", "1_Pooling/config.json",
    "colbert_linear.pt", "sparse_linear.pt",
)
BGE_M3_ZORUNLU = ("model.safetensors", "config.json", "modules.json", "tokenizer.json")
RERANKER_DOSYALAR = (
    "model.safetensors", "config.json", "config_sentence_transformers.json",
    "sentencepiece.bpe.model", "special_tokens_map.json", "tokenizer.json",
    "tokenizer_config.json",
)
RERANKER_ZORUNLU = ("model.safetensors", "config.json", "tokenizer.json")

# Python kurulumu: torch surumu/indeksi runtime'a gore; digerleri venv surumleriyle pinli
TORCH_SURUM = {"cpu": "torch==2.7.1+cpu", "cuda": "torch==2.7.1+cu126"}
TORCH_INDEX = {
    "cpu": "https://download.pytorch.org/whl/cpu",
    "cuda": "https://download.pytorch.org/whl/cu126",
}
PAKET_PINLERI = (
    "transformers==5.24.1",
    "tokenizers==0.23.3",
    "safetensors==0.8.0",
    "huggingface-hub==1.33.0",
    "sentence-transformers==6.3.0",
    "numpy==2.4.6",
    "scipy==1.17.1",
    "scikit-learn==1.9.1",
    "narwhals==2.31.0",
    "PyYAML==6.0.5",
    "tqdm==4.70.2",
    "Pillow==13.0.0",
    "filelock==4.6.1",
    "packaging==26.4",
    "typing-extensions==4.16.0",
    "regex==2026.12.10",
    "requests==2.34.2",
    "python-dotenv==1.2.4",
    "joblib==1.6.0",
    "threadpoolctl==3.8.0",
)
UV_ZAMAN_ASIMI = 3600

# Visual C++ 2015-2022 x64 Redistributable calisma zamani DLL'leri. torch/lib/*.dll (c10.dll,
# torch_cpu.dll, torch_python.dll) MSVCP140.dll / VCRUNTIME140.dll / VCRUNTIME140_1.dll'e bagimlidir.
# Kaynak PC'de System32'den paketin python/ dizinine (python.exe'nin yanina) kopyalanir; Windows DLL
# arama sirasinda uygulama dizini ilk siradadir, hedef PC'de VC++ Redistributable kurulu olmasa da
# torch yuklenir. Yeniden dagitimi serbesttir. Kopyalananlar manifest.json -> msvc_runtime alanina yazilir.
MSVC_RUNTIME_DLLLERI = (
    "msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll",
    "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_atomic_wait.dll",
    "msvcp140_codecvt_ids.dll", "concrt140.dll", "vcomp140.dll",
)
MSVC_RUNTIME_ZORUNLU = ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll")
VC_REDIST_URL = "https://aka.ms/vs/17/release/vc_redist.x64.exe"

# Paket dogrulamasinda aranan sifre / yerel iz desenleri: (etiket, derlenmis regex).
# Etiketler rapora yazilir; eslesen gizli deger asla rapora yazilmaz.
SIFRE_IZ_DESENLERI = (
    ("test123", re.compile(r"test123", re.IGNORECASE)),
    ("OPENCODE_PASSWORD=", re.compile(r"OPENCODE_PASSWORD\s*=", re.IGNORECASE)),
    ("KOVAN_GATEWAY_PASSWORD=", re.compile(r"KOVAN_GATEWAY_PASSWORD\s*=", re.IGNORECASE)),
    # JSON icinde ters bolu cift yazilir (C:\\Users\\...): tek veya cift ters bolu eslesir
    ("C:\\Users\\", re.compile(r"C:(?:\\{1,2}|/)Users(?:\\{1,2}|/)", re.IGNORECASE)),
    ("D:\\kovan", re.compile(r"D:(?:\\{1,2}|/)kovan", re.IGNORECASE)),
    ("108097", re.compile(r"108097")),
    ("service.json-parola", re.compile(r"""["']?password["']?\s*[:=]\s*["'][^"'\r\n]{6,}["']""",
                                       re.IGNORECASE)),
)
KOVAN_LLM_ANAHTAR_RX = re.compile(r"KOVAN_LLM_API_KEY\s*=([^\r\n#]*)")

# 'C:\\Users\\' deseni: yalniz BU makinenin kullanici klasoru (home.name) sizintidir; baska kullanici adlari
# (ör. yayimlanmis bir makalenin kod ciktisindaki 'C:\\Users\\2060x\\...') belge icerigidir (korpus_paketi ile ayni kural).
_EV_KULLANICI = Path.home().name or ""
_EV_KULLANICI_RX = (re.compile(r"C:(?:\\{1,2}|/)Users(?:\\{1,2}|/)" + re.escape(_EV_KULLANICI) + r"(?![\w.-])",
                               re.IGNORECASE)
                    if _EV_KULLANICI else None)


def _ev_kullanici_yolu_var(metin: str) -> bool:
    """Metinde BU makinenin kullanıcı klasörü (kullanıcı adı home.name; düz ya da ters bölüyle) geçiyor mu?"""
    return bool(_EV_KULLANICI_RX and _EV_KULLANICI_RX.search(metin))


# Eser metni ve ondan türeyen dizin dosyaları: yayımlanmış içerik (ayar / üst veri dosyaları bu kümede değildir).
_ESER_ICERIGI_RX = re.compile(r"(?:^|/)(?:cleaned/[^/]+/[^/]+\.md|index/(?:[^/]+/)*[^/]+\.(?:jsonl|tsv)"
                              r"|outputs/logs/graph_[^/]+\.jsonl)$", re.IGNORECASE)


def _belge_icerigi_ele(bulunan: list, metin: str, goreli: str) -> tuple:
    """Belge içeriği olan eşleşmeleri ayırır: (sızıntılar, belge içeriği sayılanlar).

    - 'C:\\Users\\' yalnız BU makinenin kullanıcı klasörüyse sızıntıdır.
    - Genel parola kalıbı (password: "...") eser metninde örnek veridir (ör. araç çağırma makaleleri). Bu PC'nin
      gerçek parola / anahtar değerleri ayrı aranır ('yerel-sir:...') ve eser metninde de sızıntı sayılır.
    """
    icerik = set()
    if "C:\\Users\\" in bulunan and not _ev_kullanici_yolu_var(metin):
        icerik.add("C:\\Users\\")
    if "service.json-parola" in bulunan and _ESER_ICERIGI_RX.search(goreli):
        icerik.add("service.json-parola")
    return [b for b in bulunan if b not in icerik], sorted(icerik)


_METIN_UZANTILARI = frozenset((
    ".py", ".txt", ".bat", ".env", ".json", ".jsonl", ".md", ".yaml", ".yml", ".tsv", ".csv",
    ".cfg", ".ini", ".toml", ".xml", ".html", ".js", ".css", ".rst", ".tex", ".log", ".cmd",
    ".sh", ".ps1", ".pyw",
))

# --kuru boyut tahmini (MB): kurulu torch + bagimliliklari (standalone python dizini ayrica olculur)
PY_EK_TAHMIN_MB = {"cpu": 1050, "cuda": 5210}

PYTHON_DOGRULAMA_KODU = (
    "import json, sqlite3\n"
    "import torch, transformers, sentence_transformers, yaml, numpy, dotenv\n"
    "c = sqlite3.connect(':memory:')\n"
    "fts = True\n"
    "try:\n"
    "    c.execute('CREATE VIRTUAL TABLE t USING fts5(x)')\n"
    "except Exception:\n"
    "    fts = False\n"
    "print(json.dumps({'torch': str(torch.__version__), 'cuda': bool(torch.cuda.is_available()), "
    "'transformers': str(transformers.__version__), 'st': str(sentence_transformers.__version__), "
    "'numpy': str(numpy.__version__), 'fts5': bool(fts)}))\n"
)


class PaketHatasi(Exception):
    """Taşınabilir paket üretiminde kullanıcıya gösterilecek net hata."""


# =========================================================================== #
# Küçük yardımcılar
# =========================================================================== #
def _mb(bayt) -> float:
    return round(float(bayt) / 1048576.0, 1)


def _mb_yaz(mb: float) -> str:
    return f"{float(mb):,.1f}".replace(",", "X").replace(".", ",").replace("X", ".") + " MB"


def _dosya_var(p: Path) -> bool:
    try:
        return p.is_file() and p.stat().st_size > 0
    except OSError:
        return False


def _dizin_boyut(p) -> int:
    p = Path(p)
    try:
        if not p.exists():
            return 0
        if p.is_file():
            return p.stat().st_size
    except OSError:
        return 0
    toplam = 0
    for kok, _d, dosyalar in os.walk(p):
        for ad in dosyalar:
            try:
                toplam += os.path.getsize(os.path.join(kok, ad))
            except OSError:
                pass
    return toplam


def _yaz_metin_atomik(p: Path, metin: str, crlf: bool = False) -> None:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    if crlf:
        metin = metin.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")
    tmp = p.with_name(p.name + f".tmp{os.getpid()}")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(metin)
    os.replace(tmp, p)


def _rmtree(p: Path) -> None:
    """Salt-okunur dosyalar dahil dizini siler (Windows'ta model cache dosyalari kilitli olabilir)."""
    def _hata(func, yol, _exc):
        try:
            os.chmod(yol, stat.S_IWRITE)
            func(yol)
        except Exception:
            raise
    try:
        shutil.rmtree(p, onexc=_hata)
    except TypeError:  # Python < 3.12
        shutil.rmtree(p, onerror=lambda f, y, e: _hata(f, y, e))


def _slug_regex(yasak):
    yasak = sorted({str(s) for s in yasak if str(s)}, key=len, reverse=True)
    if not yasak:
        return None
    return re.compile("|".join(re.escape(s) for s in yasak))


def _kapsam_disi_temizle(metin: str, rx, yerine: str = "kapsam-disi-eser") -> str:
    return rx.sub(yerine, metin) if rx is not None else metin


# Metaveri metin kopyalarindaki kisisel makine yollari (JSON kacisli cift ters bolu dahil)
_YEREL_IZ_RX = re.compile(
    r"(?P<users>[A-Za-z]:[\\/]{1,2}Users[\\/]{1,2}[^\\/\s\"']+)"
    r"|(?P<kovan>[A-Za-z]:[\\/]{1,2}kovan(?=[\\/\s\"']|$))",
    re.IGNORECASE,
)


def _yerel_iz_temizle(metin: str) -> str:
    """Metin kopyalarindaki kisisel makine yollarini notr yer tutucuyla degistirir.

    C:\\Users\\<kullanici> -> <kullanici-klasoru>; D:\\kovan (JSON kacisli D:\\\\kovan dahil) ->
    <kovan-kok>. Boylece pakete kopyalanan metadata (ör. esik_kalibrasyon.json 'space' alani,
    gercek petekte "D:\\\\kovan\\\\spaces\\\\aero-control") yerel yol / kullanici adi tasimaz.
    """
    def _deg(m):
        return "<kullanici-klasoru>" if m.group("users") else "<kovan-kok>"
    return _YEREL_IZ_RX.sub(_deg, metin)


def kurulum_log_yolu(hedef) -> Path:
    """uv pip install log'u PAKET DISINA yazilir: <hedef>.kurulum.log (hedef klasörünün yanina).

    Log kendi PC'mizin yollarini tasir (uv komutu, python.exe yolu); paket klasörünün icine
    (runtime/paket_kurulum.log) yazilmaz.
    """
    hedef = Path(hedef)
    return hedef.parent / (hedef.name + ".kurulum.log")


def _script_kopyala(src: Path, dst_dir: Path) -> None:
    """Tek runtime script dosyasini kopyalar; kaynak scripts/ altindaki __pycache__ / *.pyc asla pakete girmez."""
    src = Path(src)
    if src.suffix.lower() in (".pyc", ".pyo") or "__pycache__" in src.parts:
        return
    dst = Path(dst_dir) / src.name
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def _runtime_pycache_temizle(hedef) -> list:
    """Paket runtime/ altinda olusan __pycache__ dizinlerini ve *.pyc/*.pyo kalintilarini siler."""
    hedef = Path(hedef)
    silinen = []
    rt = hedef / "runtime"
    if not rt.is_dir():
        return silinen
    for kok, dizinler, dosyalar in os.walk(rt):
        for d in list(dizinler):
            if d == "__pycache__":
                p = Path(kok) / d
                try:
                    _rmtree(p)
                    silinen.append(p.relative_to(hedef).as_posix())
                except Exception:
                    pass
                if d in dizinler:
                    dizinler.remove(d)
        for ad in dosyalar:
            if ad.lower().endswith((".pyc", ".pyo")):
                p = Path(kok) / ad
                try:
                    p.unlink()
                    silinen.append(p.relative_to(hedef).as_posix())
                except OSError:
                    pass
    return silinen


def msvc_runtime_kopyala(py_dizini) -> list:
    """Windows'ta System32'deki Visual C++ calisma zamani DLL'lerini python/ icine kopyalar.

    torch/lib/*.dll (c10.dll, torch_cpu.dll, torch_python.dll) MSVCP140.dll, VCRUNTIME140.dll ve
    VCRUNTIME140_1.dll'e bagimlidir. Kopyalar python.exe'nin yaninda durur (Windows DLL arama
    sirasi: uygulama dizini -> System32); hedef PC'de VC++ 2015-2022 x64 Redistributable kurulu
    olmasa da torch yuklenir. Kaynakta olmayan DLL'ler atlanir. Donen: kopyalanan DLL adlari.
    """
    py_dizini = Path(py_dizini)
    if os.name != "nt" or not py_dizini.is_dir():
        return []
    sys32 = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32"
    kopyalanan = []
    for ad in MSVC_RUNTIME_DLLLERI:
        kaynak = sys32 / ad
        if not _dosya_var(kaynak):
            continue
        hedef_dll = py_dizini / ad
        try:
            shutil.copy2(kaynak, hedef_dll)
        except OSError:
            continue
        if _dosya_var(hedef_dll):
            kopyalanan.append(ad)
    return kopyalanan


def _yerel_sirlar() -> list:
    """Bu PC'ye ait bilinen sir degerleri: [(etiket, deger), ...] (pakette aranir; deger loglanmaz).

    Kaynaklar: ~/.local/state/ivmex/service.json (password) ve kovan_paths.env_files() icindeki
    .env dosyasindaki parola/anahtar satirlari. Deger en az 6 karakterse taranir.
    """
    out = []
    try:
        sj = Path.home() / ".local" / "state" / "ivmex" / "service.json"
        if sj.is_file():
            d = json.loads(sj.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                pw = str(d.get("password") or "").strip()
                if len(pw) >= 6:
                    out.append(("service.json", pw))
    except Exception:
        pass
    try:
        for ef in kp.env_files():
            p = Path(ef)
            if not p.is_file():
                continue
            try:
                satirlar = p.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for ln in satirlar:
                s = ln.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                k = k.strip().upper()
                v = v.strip().strip('"').strip("'")
                if k in ("KOVAN_GATEWAY_PASSWORD", "OPENCODE_PASSWORD", "GENEL_API_KEY",
                         "KOVAN_LLM_API_KEY") and len(v) >= 6 and not _anahtar_placeholder_mi(v):
                    out.append((f".env:{k}", v))
            break
    except Exception:
        pass
    return out


def _anahtar_placeholder_mi(deger: str) -> bool:
    """KOVAN_LLM_API_KEY=... degeri ornek/yer tutucu mu (bos, <...>, ... gibi)?"""
    v = str(deger or "").strip().strip('"').strip("'")
    if not v:
        return True
    if v in ("...", "…", "-"):
        return True
    if len(v) >= 2 and v.startswith("<") and v.endswith(">"):
        return True
    if set(v) <= set(".…"):
        return True
    return False


def _dosyada_bayt_ara(p: Path, desen: bytes, parca: int = 4 * 1024 * 1024) -> bool:
    """Dosyada bayt dizisini parca parca arar (buyuk ikili dosyalarda bellek sismez)."""
    if not desen:
        return False
    kuyruk = b""
    try:
        with open(p, "rb") as f:
            while True:
                blok = f.read(parca)
                if not blok:
                    return False
                veri = kuyruk + blok
                if desen in veri:
                    return True
                kuyruk = veri[-(len(desen) - 1):] if len(desen) > 1 else b""
    except OSError:
        return False


def _metin_sizinti_desenleri(metin: str, sirlar) -> list:
    """Metinde bulunan sifre/yerel iz desenlerinin etiket listesi (gizli deger yazilmaz)."""
    bulunan = []
    for etiket, rx in SIFRE_IZ_DESENLERI:
        if rx.search(metin):
            bulunan.append(etiket)
    for m in KOVAN_LLM_ANAHTAR_RX.finditer(metin):
        if not _anahtar_placeholder_mi(m.group(1)):
            bulunan.append("KOVAN_LLM_API_KEY=<dolu>")
            break
    for etiket, deger in (sirlar or []):
        if deger and len(deger) >= 6 and deger in metin:
            bulunan.append(f"yerel-sir:{etiket}")
    return sorted(set(bulunan))


def _sifre_iz_tara(hedef: Path, ek_sirlar=None) -> list:
    """Paketteki sifre / yerel yol izlerini arar. Donen: ['<goreli dosya>: <desen>, ...', ...].

    Taranan metin dosyalari: kokteki *.txt/*.bat/*.env, runtime/ altindaki tum metin uzantilari
    (scripts/*.py, spaces metadata: manifest/kimlikler/config/SPACE_GUIDE/persona/graf/esik/
    cleaned *.md + _meta.json, ...), python/ kokundeki metin/pyc dosyalari. runtime/ altindaki
    ikili dosyalarda (npy, sqlite vb.) ve python/ kokundeki *.pyc'lerde 'test123' bayt dizisi aranir.
    models/ (üçüncü taraf HF dosyalari) ve python/ site-packages taranmaz.
    """
    hedef = Path(hedef)
    sirlar = list(_yerel_sirlar() if ek_sirlar is None else ek_sirlar)
    sorunlar = []

    def _goreli(p: Path) -> str:
        try:
            return p.relative_to(hedef).as_posix()
        except ValueError:
            return str(p)

    def tara_metin(p: Path):
        try:
            metin = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        bulunan, _icerik = _belge_icerigi_ele(_metin_sizinti_desenleri(metin, sirlar), metin, _goreli(p))
        if bulunan:
            sorunlar.append(f"{_goreli(p)}: {', '.join(bulunan)}")

    def tara_bayt(p: Path):
        if _dosyada_bayt_ara(p, b"test123"):
            sorunlar.append(f"{_goreli(p)}: test123 (ikili)")

    if hedef.is_dir():
        for p in sorted(hedef.iterdir()):
            if not p.is_file():
                continue
            if p.suffix.lower() in _METIN_UZANTILARI:
                tara_metin(p)
            else:
                tara_bayt(p)
    rt = hedef / "runtime"
    if rt.is_dir():
        for kok, _dizinler, dosyalar in os.walk(rt):
            for ad in dosyalar:
                p = Path(kok) / ad
                if p.suffix.lower() in _METIN_UZANTILARI:
                    tara_metin(p)
                else:
                    tara_bayt(p)
    pyd = hedef / "python"
    if pyd.is_dir():
        for p in sorted(pyd.iterdir()):
            if not p.is_file():
                continue
            uz = p.suffix.lower()
            if uz in (".pyc", ".pyo"):
                tara_bayt(p)
            elif uz in _METIN_UZANTILARI:
                tara_metin(p)
    return sorted(set(sorunlar))


# =========================================================================== #
# Kaynak petek doğrulama ve kapsam
# =========================================================================== #
def kaynak_dogrula(kaynak) -> dict:
    """Kaynak peteğin gerekli dosyaları ve satır tutarlılığı (meta==npy, cards==npy)."""
    if np is None:
        raise PaketHatasi("numpy bulunamadı (paketleyici için gerekli)")
    kaynak = Path(kaynak).expanduser().resolve()
    if not kaynak.is_dir():
        raise PaketHatasi(f"kaynak petek bulunamadı: {kaynak}")
    # kimlikler.json burada zorunlu değil: D28 varsayılan kapsam "tum" etiket dosyası olmadan da çalışır;
    # eski "acik"/"yerel" kapsamları için zorunluluğu kapsam_eserleri() uygular.
    gerekli = (
        "config.yaml",
        "index/vector/_all.meta.jsonl", "index/vector/_all.npy",
        "index/fact_cards/cards.jsonl", "index/fact_cards/cards.npy",
    )
    eksik = [g for g in gerekli if not (kaynak / g).is_file()]
    if eksik:
        raise PaketHatasi(f"kaynak petek eksik: {', '.join(eksik)} dosyaları yok ({kaynak})")

    meta_p = kaynak / "index" / "vector" / "_all.meta.jsonl"
    npy_p = kaynak / "index" / "vector" / "_all.npy"
    with open(meta_p, "rb") as f:
        meta_satir = sum(1 for _ in f)
    E = np.load(npy_p, mmap_mode="r")
    npy_satir = int(E.shape[0])
    npy_sutun = int(E.shape[1]) if E.ndim > 1 else 0
    npy_dtype = str(E.dtype)
    del E
    if meta_satir != npy_satir:
        raise PaketHatasi(
            f"kaynak petek tutarsız: _all.meta.jsonl satır sayısı ({meta_satir}) != "
            f"_all.npy satır sayısı ({npy_satir}) — önce kart/indeks tazeleyin")

    cards_p = kaynak / "index" / "fact_cards" / "cards.jsonl"
    cnpy_p = kaynak / "index" / "fact_cards" / "cards.npy"
    with open(cards_p, "rb") as f:
        cards_satir = sum(1 for _ in f)
    C = np.load(cnpy_p, mmap_mode="r")
    cards_npy_satir = int(C.shape[0])
    cards_sutun = int(C.shape[1]) if C.ndim > 1 else 0
    cards_dtype = str(C.dtype)
    del C
    if cards_satir != cards_npy_satir:
        raise PaketHatasi(
            f"kaynak petek tutarsız: cards.jsonl satır sayısı ({cards_satir}) != "
            f"cards.npy satır sayısı ({cards_npy_satir}) — önce kart/indeks tazeleyin")

    lex_p = kaynak / "index" / "lexical.sqlite"
    return {
        "kaynak": str(kaynak),
        "meta_satir": meta_satir, "npy_satir": npy_satir,
        "npy_sutun": npy_sutun, "npy_dtype": npy_dtype,
        "meta_bytes": meta_p.stat().st_size,
        "cards_satir": cards_satir, "cards_npy_satir": cards_npy_satir,
        "cards_sutun": cards_sutun, "cards_dtype": cards_dtype,
        "cards_bytes": cards_p.stat().st_size,
        "lexical_bytes": lex_p.stat().st_size if lex_p.is_file() else 0,
    }


KAPSAM_GECERLI = ("tum", "acik", "yerel")
KAPSAM_VARSAYILAN = "tum"


def kapsam_eserleri(kaynak, kapsam: str = KAPSAM_VARSAYILAN):
    """(kapsam_set, kimlikler_json).

    - tum (VARSAYILAN, D28): tüm eserler — cleaned/<eser>/<eser>.md olan eserler; kullanım/lisans
      etiketi engel değildir. kimlikler.json varsa olduğu gibi (etiket bilgisi) döner; yok/bozuksa
      kapsam eserleri için sade bir kimlikler sözlüğü üretilir.
    - acik (ESKİ): yalnız kimlikler.json'da kullanim == "acik" eserler (kimlikler.json zorunlu).
    - yerel (ESKİ): kimlikler.json'daki tüm eserler (kimlikler.json zorunlu).
    """
    if kapsam not in KAPSAM_GECERLI:
        raise PaketHatasi(f"geçersiz kapsam: {kapsam!r} ({'|'.join(KAPSAM_GECERLI)})")
    kaynak = Path(kaynak)
    kp_p = kaynak / "kimlikler.json"
    veri = None
    if kp_p.is_file():
        try:
            ham = json.loads(kp_p.read_text(encoding="utf-8"))
            if isinstance(ham, dict) and isinstance(ham.get("eserler"), dict) and ham["eserler"]:
                veri = ham
            elif kapsam != "tum":
                raise PaketHatasi("kimlikler.json içinde 'eserler' sözlüğü yok veya boş")
        except PaketHatasi:
            raise
        except Exception as e:
            if kapsam != "tum":
                raise PaketHatasi(f"kimlikler.json okunamadı: {type(e).__name__}: {e}")
    if kapsam == "tum":
        cl = kaynak / "cleaned"
        if not cl.is_dir():
            raise PaketHatasi(f"cleaned klasörü yok: {cl}")
        secili = {d.name for d in cl.iterdir() if d.is_dir() and (d / f"{d.name}.md").is_file()}
        if not secili:
            raise PaketHatasi("kapsam 'tum': cleaned içinde eser yok")
        if veri is None:
            veri = {"surum": 1,
                    "eserler": {s: {"slug": s, "kullanim": "bilinmiyor"} for s in sorted(secili)}}
        return secili, veri
    if not kp_p.is_file():
        raise PaketHatasi(
            f"kimlikler.json bulunamadı: {kp_p} — kapsam filtrelemesi için kimlikler.json gerekli "
            f"(önce kimlik üretin veya --kaynak yolunu kontrol edin)")
    if veri is None:
        try:
            json.loads(kp_p.read_text(encoding="utf-8"))
        except Exception as e:
            raise PaketHatasi(f"kimlikler.json okunamadı: {type(e).__name__}: {e}")
        raise PaketHatasi("kimlikler.json içinde 'eserler' sözlüğü yok veya boş")
    eserler = veri["eserler"]
    if kapsam == "acik":
        secili = {
            str(s) for s, v in eserler.items()
            if isinstance(v, dict) and str(v.get("kullanim") or "").strip().lower() == "acik"
        }
        if not secili:
            raise PaketHatasi("kapsam 'acik': kimlikler.json içinde kullanim='acik' eser yok")
    else:
        secili = {str(s) for s in eserler.keys()}
    return secili, veri


def paylasim_ozeti(kapsam: str, kapsam_set: set, kimlikler: dict, tum_eserler: set) -> dict:
    """Manifest `paylasim` bloğu (D28/S-3): kapsamdaki eser sayısı, dışarıda kalanlar + neden."""
    n = len(kapsam_set)
    if kapsam == KAPSAM_VARSAYILAN:
        return {"kapsam": "tum", "kapsamdaki_eser": n, "paylasilabilir_eser": n,
                "disarida": 0, "disarida_neden": {}, "not": _kapsam_notu("tum", n)}
    disarida = set(tum_eserler) - set(kapsam_set)
    neden = {}
    eserler = (kimlikler or {}).get("eserler") if isinstance(kimlikler, dict) else {}
    for s in disarida:
        v = (eserler or {}).get(s) if isinstance(eserler, dict) else None
        k = str((v or {}).get("kullanim") or "").strip().lower() if isinstance(v, dict) else ""
        neden[k or "bilinmeyen"] = neden.get(k or "bilinmeyen", 0) + 1
    return {"kapsam": kapsam, "kapsamdaki_eser": n, "paylasilabilir_eser": n,
            "disarida": len(disarida), "disarida_neden": neden,
            "not": _kapsam_notu(kapsam, n)}


def _petek_slug(kaynak: Path) -> str:
    try:
        m = json.loads((kaynak / "manifest.json").read_text(encoding="utf-8"))
        s = str(m.get("slug") or "").strip()
        if s:
            return re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-.") or "petek"
    except Exception:
        pass
    try:
        for ln in (kaynak / "config.yaml").read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"\s*slug\s*:\s*(.+?)\s*$", ln.split("#", 1)[0])
            if m:
                s = m.group(1).strip().strip("\"'")
                return re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-.") or "petek"
    except Exception:
        pass
    return re.sub(r"[^A-Za-z0-9._-]+", "-", kaynak.name).strip("-.") or "petek"


def _petek_baslik(kaynak: Path) -> str:
    try:
        m = json.loads((kaynak / "manifest.json").read_text(encoding="utf-8"))
        s = str(m.get("title") or "").strip()
        if s:
            return s
    except Exception:
        pass
    try:
        for ln in (kaynak / "config.yaml").read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"\s*title\s*:\s*(.+?)\s*$", ln.split("#", 1)[0])
            if m:
                return m.group(1).strip().strip("\"'")
    except Exception:
        pass
    return _petek_slug(kaynak)


# =========================================================================== #
# Veri filtreleri (hedef None ise yalnız sayım/tahmin — --kuru)
# =========================================================================== #
def _meta_filtrele(src: Path, hedef: Path | None, kapsam_set: set) -> dict:
    secili = []
    bayt = 0
    tmp = None
    out = None
    hedef.parent.mkdir(parents=True, exist_ok=True) if hedef is not None else None
    if hedef is not None:
        tmp = hedef.with_name(hedef.name + f".tmp{os.getpid()}")
        out = open(tmp, "wb")
    try:
        with open(src, "rb") as f:
            for idx, ham in enumerate(f):
                if not ham.strip():
                    raise PaketHatasi(
                        f"kaynak petek tutarsız: _all.meta.jsonl boş satır (satır {idx + 1}) — önce kart/indeks tazeleyin")
                try:
                    r = json.loads(ham.decode("utf-8"))
                except Exception:
                    raise PaketHatasi(
                        f"kaynak petek tutarsız: _all.meta.jsonl geçersiz JSON (satır {idx + 1}) — önce kart/indeks tazeleyin")
                book = str(r.get("book") or "").strip() if isinstance(r, dict) else ""
                if book in kapsam_set:
                    secili.append(idx)
                    satir = ham if ham.endswith(b"\n") else ham + b"\n"
                    bayt += len(satir)
                    if out is not None:
                        out.write(satir)
    finally:
        if out is not None:
            out.close()
    if hedef is not None and tmp is not None:
        os.replace(tmp, hedef)
    return {"satir": len(secili), "bytes": bayt, "indeksler": secili}


def _kart_kitaplari(kart: dict) -> set:
    kk = set()
    lst = kart.get("kaynak_kitaplar")
    if isinstance(lst, list):
        kk |= {str(x).strip() for x in lst if str(x).strip()}
    bs = kart.get("books")
    if isinstance(bs, str):
        kk |= {x.strip() for x in bs.split(",") if x.strip()}
    elif isinstance(bs, (list, tuple)):
        kk |= {str(x).strip() for x in bs if str(x).strip()}
    return kk


def _kart_filtrele(src: Path, hedef: Path | None, kapsam_set: set) -> dict:
    satirlar, adlar = [], set()
    bayt = 0
    tmp = None
    out = None
    if hedef is not None:
        hedef.parent.mkdir(parents=True, exist_ok=True)
        tmp = hedef.with_name(hedef.name + f".tmp{os.getpid()}")
        out = open(tmp, "w", encoding="utf-8", newline="\n")
    try:
        with open(src, encoding="utf-8") as f:
            for idx, ln in enumerate(f):
                if not ln.strip():
                    continue
                try:
                    r = json.loads(ln)
                except Exception:
                    raise PaketHatasi(f"kaynak petek tutarsız: cards.jsonl geçersiz JSON (satır {idx + 1})")
                if not isinstance(r, dict):
                    continue
                kk = _kart_kitaplari(r)
                # karışık kaynaklı veya kaynağı belirsiz kart düşer (kapsam dışı ad sızmasın)
                if not kk or not (kk <= kapsam_set):
                    continue
                ad = str(r.get("name") or "")
                s = json.dumps(r, ensure_ascii=False) + "\n"
                satirlar.append(idx)
                adlar.add(ad)
                bayt += len(s.encode("utf-8"))
                if out is not None:
                    out.write(s)
    finally:
        if out is not None:
            out.close()
    if hedef is not None and tmp is not None:
        os.replace(tmp, hedef)
    return {"satir": len(satirlar), "bytes": bayt, "adlar": adlar, "satirlar": satirlar}


def _pages_filtrele(src: Path, hedef: Path | None, kapsam_set: set, adlar: set) -> dict | None:
    if not src.is_file():
        return None
    satir = 0
    bayt = 0
    tmp = None
    out = None
    if hedef is not None:
        hedef.parent.mkdir(parents=True, exist_ok=True)
        tmp = hedef.with_name(hedef.name + f".tmp{os.getpid()}")
        out = open(tmp, "w", encoding="utf-8", newline="\n")
    try:
        with open(src, encoding="utf-8") as f:
            for i, ln in enumerate(f):
                if i == 0:
                    if out is not None:
                        out.write(ln if ln.endswith("\n") else ln + "\n")
                    bayt += len(ln.encode("utf-8"))
                    continue
                if not ln.strip():
                    continue
                parts = ln.rstrip("\r\n").split("\t")
                if len(parts) < 3 or parts[0] not in adlar:
                    continue
                sayfalar = [e.strip() for e in parts[2].split(",") if e.strip()]
                süz = [e for e in sayfalar if e.split(":", 1)[0].strip() in kapsam_set]
                if not süz:
                    continue
                yeni = f"{parts[0]}\t{parts[1]}\t{','.join(süz)}\n"
                satir += 1
                bayt += len(yeni.encode("utf-8"))
                if out is not None:
                    out.write(yeni)
    finally:
        if out is not None:
            out.close()
    if hedef is not None and tmp is not None:
        os.replace(tmp, hedef)
    return {"satir": satir, "bytes": bayt}


def _entity_filtrele(src: Path, hedef: Path | None, kapsam_set: set) -> dict | None:
    if not src.is_file():
        return None
    satir = 0
    bayt = 0
    tmp = None
    out = None
    if hedef is not None:
        hedef.parent.mkdir(parents=True, exist_ok=True)
        tmp = hedef.with_name(hedef.name + f".tmp{os.getpid()}")
        out = open(tmp, "w", encoding="utf-8", newline="\n")
    try:
        with open(src, encoding="utf-8") as f:
            for i, ln in enumerate(f):
                if i == 0:
                    if out is not None:
                        out.write(ln if ln.endswith("\n") else ln + "\n")
                    bayt += len(ln.encode("utf-8"))
                    continue
                if not ln.strip():
                    continue
                parts = ln.rstrip("\r\n").split("\t")
                if len(parts) < 4:
                    continue
                bks = [b.strip() for b in parts[3].split(",") if b.strip()]
                kalan = [b for b in bks if b in kapsam_set]
                if not kalan:
                    continue
                parts[3] = ", ".join(kalan)
                yeni = "\t".join(parts) + "\n"
                satir += 1
                bayt += len(yeni.encode("utf-8"))
                if out is not None:
                    out.write(yeni)
    finally:
        if out is not None:
            out.close()
    if hedef is not None and tmp is not None:
        os.replace(tmp, hedef)
    return {"satir": satir, "bytes": bayt}


def _toc_filtrele(src: Path, hedef: Path | None, kapsam_set: set) -> dict | None:
    if not src.is_file():
        return None
    satir = 0
    bayt = 0
    tmp = None
    out = None
    if hedef is not None:
        hedef.parent.mkdir(parents=True, exist_ok=True)
        tmp = hedef.with_name(hedef.name + f".tmp{os.getpid()}")
        out = open(tmp, "wb")
    try:
        with open(src, "rb") as f:
            for ln in f:
                if not ln.strip():
                    continue
                try:
                    r = json.loads(ln.decode("utf-8"))
                except Exception:
                    continue
                if not isinstance(r, dict) or str(r.get("book") or "").strip() not in kapsam_set:
                    continue
                satir += 1
                bayt += len(ln)
                if out is not None:
                    out.write(ln if ln.endswith(b"\n") else ln + b"\n")
    finally:
        if out is not None:
            out.close()
    if hedef is not None and tmp is not None:
        os.replace(tmp, hedef)
    return {"satir": satir, "bytes": bayt}


def _graf_kaydi_filtrele(r: dict, kapsam_set: set) -> dict | None:
    """Kenar/varlık kaydı: file kapsam içi, kitaplar (tümü) kapsam içi; kaynaklar süzülür."""
    if not isinstance(r, dict):
        return None
    file_ = str(r.get("file") or "").strip()
    if not file_ or file_ not in kapsam_set:
        return None
    kitaplar = []
    kh = r.get("kitaplar")
    if isinstance(kh, list):
        for x in kh:
            s = str(x).strip()
            if s and s not in kitaplar:
                kitaplar.append(s)
    kaynaklar_ham = r.get("kaynaklar")
    kaynaklar = kaynaklar_ham if isinstance(kaynaklar_ham, list) else []
    if not kitaplar:
        for kk in kaynaklar:
            if isinstance(kk, dict):
                s = str(kk.get("book") or "").strip()
                if s and s not in kitaplar:
                    kitaplar.append(s)
    if any(b not in kapsam_set for b in kitaplar):
        return None
    yeni = dict(r)
    if isinstance(kaynaklar_ham, list):
        yeni_k = []
        for kk in kaynaklar:
            if isinstance(kk, dict):
                b = str(kk.get("book") or "").strip()
                if b and b not in kapsam_set:
                    continue
            yeni_k.append(kk)
        yeni["kaynaklar"] = yeni_k
        if "kaynak_sayisi" in yeni:
            yeni["kaynak_sayisi"] = len(yeni_k)
    if isinstance(kh, list):
        yeni["kitaplar"] = [str(x).strip() for x in kh if str(x).strip() in kapsam_set]
    return yeni


def _graf_filtrele(src: Path, hedef: Path | None, kapsam_set: set) -> dict | None:
    if not src.is_file():
        return None
    satir = 0
    bayt = 0
    tmp = None
    out = None
    if hedef is not None:
        hedef.parent.mkdir(parents=True, exist_ok=True)
        tmp = hedef.with_name(hedef.name + f".tmp{os.getpid()}")
        out = open(tmp, "w", encoding="utf-8", newline="\n")
    try:
        with open(src, encoding="utf-8") as f:
            for ln in f:
                if not ln.strip():
                    continue
                try:
                    r = json.loads(ln)
                except Exception:
                    continue
                y = _graf_kaydi_filtrele(r, kapsam_set)
                if y is None:
                    continue
                s = json.dumps(y, ensure_ascii=False) + "\n"
                satir += 1
                bayt += len(s.encode("utf-8"))
                if out is not None:
                    out.write(s)
    finally:
        if out is not None:
            out.close()
    if hedef is not None and tmp is not None:
        os.replace(tmp, hedef)
    return {"satir": satir, "bytes": bayt}


def _npy_satir_kopyala(kaynak_npy: Path, hedef_npy: Path, indeksler: list) -> dict:
    """Kaynak npy'dan seçilen satırları dtype koruyarak yeni npy'ye yazar (atomik)."""
    if np is None:
        raise PaketHatasi("numpy bulunamadı")
    E = np.load(kaynak_npy, mmap_mode="r")
    n = len(indeksler)
    kuyruk = tuple(int(x) for x in E.shape[1:])
    dtype = E.dtype
    hedef_npy.parent.mkdir(parents=True, exist_ok=True)
    tmp = hedef_npy.with_name(hedef_npy.name + f".tmp{os.getpid()}.npy")
    if n == 0:
        np.save(str(tmp), np.zeros((0,) + kuyruk, dtype=dtype))
    else:
        out = np.lib.format.open_memmap(str(tmp), mode="w+", dtype=dtype, shape=(n,) + kuyruk)
        adim = 4096
        for bas in range(0, n, adim):
            sec = indeksler[bas:bas + adim]
            out[bas:bas + len(sec)] = E[sec]
        out.flush()
        del out
    del E
    os.replace(tmp, hedef_npy)
    return {"satir": n, "sutun": kuyruk[0] if kuyruk else 0, "dtype": str(dtype)}


def _kimlik_filtrele(veri: dict, kapsam_set: set) -> dict:
    out = dict(veri)
    eserler = veri.get("eserler") if isinstance(veri.get("eserler"), dict) else {}
    out["eserler"] = {s: v for s, v in eserler.items() if s in kapsam_set}
    if "ayrilan" in veri:
        a = veri.get("ayrilan")
        if isinstance(a, dict):
            out["ayrilan"] = {s: v for s, v in a.items() if s in kapsam_set}
        elif isinstance(a, list):
            yeni = []
            for x in a:
                if isinstance(x, dict):
                    s = x.get("slug") or x.get("eser") or x.get("book")
                    if s in kapsam_set:
                        yeni.append(x)
                elif x in kapsam_set:
                    yeni.append(x)
            out["ayrilan"] = yeni
    return out


def _metin_kopyala(kaynak_dosya: Path, hedef_dosya: Path, rx) -> bool:
    if not kaynak_dosya.is_file():
        return False
    metin = kaynak_dosya.read_text(encoding="utf-8", errors="replace")
    metin = _yerel_iz_temizle(_kapsam_disi_temizle(metin, rx))
    _yaz_metin_atomik(hedef_dosya, metin)
    return True


# =========================================================================== #
# Modeller
# =========================================================================== #
def _repo_dizini(hf_kok: Path, cache_adi: str) -> Path | None:
    for cand in (hf_kok / "hub" / cache_adi, hf_kok / cache_adi):
        if (cand / "snapshots").is_dir():
            return cand
    return None


def _snapshotlari_sirala(mdir: Path) -> list:
    snaps = mdir / "snapshots"
    if not snaps.is_dir():
        return []
    ds = [d for d in snaps.iterdir() if d.is_dir()]

    def _anahtar(d: Path):
        st = _dosya_var(d / "model.safetensors")
        cfg = (d / "config.json").is_file()
        bn = _dosya_var(d / "pytorch_model.bin")
        try:
            dosyalar = [f for f in d.iterdir() if f.is_file()]
            boyut = sum(f.stat().st_size for f in dosyalar)
        except OSError:
            dosyalar, boyut = [], 0
        return (1 if st else 0, 1 if cfg else 0, 1 if bn else 0, len(dosyalar), boyut)

    return sorted(ds, key=_anahtar, reverse=True)


def _model_plani(hf_kok: Path, repo_id: str, dosyalar, zorunlu) -> dict:
    cache_adi = "models--" + repo_id.replace("/", "--")
    mdir = _repo_dizini(Path(hf_kok), cache_adi)
    if mdir is None:
        raise PaketHatasi(
            f"model kaynağı bulunamadı: {cache_adi} ({hf_kok} altında hub/ altında yok) — "
            f"--model-kaynak <hf dizini> verin veya --model-kopyala yok kullanın")
    snaps = _snapshotlari_sirala(mdir)
    if not snaps:
        raise PaketHatasi(f"model kaynağı bulunamadı: {cache_adi} içinde snapshots/ boş ({mdir})")
    st_snap = next((s for s in snaps if _dosya_var(s / "model.safetensors")), None)
    uyari = None
    if st_snap is not None:
        agirlik = "model.safetensors"
        ilk = st_snap
    else:
        bin_snap = next((s for s in snaps if _dosya_var(s / "pytorch_model.bin")), None)
        if bin_snap is None:
            raise PaketHatasi(
                f"model ağırlığı yok: {cache_adi} snapshot'larında model.safetensors / "
                f"pytorch_model.bin bulunamadı ({mdir})")
        agirlik = "pytorch_model.bin"
        ilk = bin_snap
        uyari = "model.safetensors bulunamadı; pytorch_model.bin kopyalandı (CPU'da yavaş yüklenir)"
    sira = [ilk] + [s for s in snaps if s != ilk]
    istenen = [agirlik if d == "model.safetensors" else d for d in dosyalar]
    secim = {}
    for rel in istenen:
        for s in sira:
            p = s / rel
            if _dosya_var(p):
                secim[rel] = (s, p)
                break
    eksik_zorunlu = [
        d for d in zorunlu
        if (agirlik if d == "model.safetensors" else d) not in secim
    ]
    if eksik_zorunlu:
        raise PaketHatasi(
            f"model eksik: {repo_id} içinde zorunlu dosyalar yok: {', '.join(eksik_zorunlu)} ({mdir})")
    kullanilan = {snap for snap, _p in secim.values()}
    snap_adi = next(iter(kullanilan)).name if len(kullanilan) == 1 else "paket"
    return {
        "repo": repo_id, "cache_adi": cache_adi, "kaynak_cache": str(mdir),
        "snap_adi": snap_adi, "kaynak_snapshotlar": sorted(s.name for s in kullanilan),
        "dosyalar": {rel: src for rel, (_s, src) in secim.items()},
        "agirlik": agirlik, "boyut_b": sum(src.stat().st_size for _s, src in secim.values()),
        "uyari": uyari,
    }


def _model_planlari(hf_kok) -> list:
    return [
        _model_plani(Path(hf_kok), kp.MODEL_EMB_REPO, BGE_M3_DOSYALAR, BGE_M3_ZORUNLU),
        _model_plani(Path(hf_kok), kp.MODEL_RERANKER_REPO, RERANKER_DOSYALAR, RERANKER_ZORUNLU),
    ]


def modelleri_kopyala(hf_kok, hedef) -> dict:
    """bge-m3 + bge-reranker-v2-m3 gerekli dosyalarını hedef/models/hf altına kopyalar."""
    hedef = Path(hedef)
    planlar = _model_planlari(hf_kok)
    sonuc = []
    toplam_b = 0
    for plan in planlar:
        dst_cache = hedef / "models" / "hf" / "hub" / plan["cache_adi"]
        dst_snap = dst_cache / "snapshots" / plan["snap_adi"]
        kopyalanan = []
        for rel, src in plan["dosyalar"].items():
            dst = dst_snap / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            if not _dosya_var(dst) or dst.stat().st_size != src.stat().st_size:
                raise PaketHatasi(f"model kopyalama doğrulanamadı: {dst}")
            kopyalanan.append(rel)
        (dst_cache / "refs").mkdir(parents=True, exist_ok=True)
        (dst_cache / "refs" / "main").write_text(plan["snap_adi"] + "\n", encoding="utf-8")
        toplam_b += plan["boyut_b"]
        sonuc.append({
            "repo": plan["repo"], "snapshot": plan["snap_adi"],
            "kaynak_snapshotlar": plan["kaynak_snapshotlar"],
            "dosyalar": sorted(kopyalanan),
            "boyut_mb": _mb(plan["boyut_b"]), "uyari": plan["uyari"],
        })
    return {"atlandi": False, "modeller": sonuc, "boyut_mb": _mb(toplam_b)}


# =========================================================================== #
# Python (standalone CPython + uv pip install)
# =========================================================================== #
def python_kaynak_bul(python_kaynak=None) -> Path:
    """Standalone CPython 3.11 dizinini bul: --python-kaynak -> uv python dizini."""
    if python_kaynak is not None:
        p = Path(python_kaynak).expanduser()
        if not (p / "python.exe").is_file():
            raise PaketHatasi(f"python kaynağı bulunamadı: {p} (python.exe yok) — --python-kaynak değerini kontrol edin")
        return p.resolve()
    adaylar = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        uv_py = Path(appdata) / "uv" / "python"
        adaylar += [
            uv_py / "cpython-3.11.18-windows-x86_64-none",
            uv_py / "cpython-3.11-windows-x86_64-none",
        ]
        if uv_py.is_dir():
            adaylar += sorted(uv_py.glob("cpython-3.11*"))
    try:
        r = subprocess.run(["uv", "python", "dir"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=30)
        if r.returncode == 0 and (r.stdout or "").strip():
            d = Path(r.stdout.strip().splitlines()[-1].strip())
            adaylar += [
                d / "cpython-3.11.18-windows-x86_64-none",
                d / "cpython-3.11-windows-x86_64-none",
            ]
            if d.is_dir():
                adaylar += sorted(d.glob("cpython-3.11*"))
    except Exception:
        pass
    for a in adaylar:
        try:
            if (a / "python.exe").is_file():
                return a.resolve()
        except OSError:
            continue
    raise PaketHatasi(
        "standalone Python 3.11 bulunamadı (uv python dizini). "
        "--python-kaynak <cpython dizini> verin veya --python-kurulum yok kullanın")


def uv_pip_komutu(python_exe, runtime: str = "cpu") -> list:
    if runtime not in TORCH_SURUM:
        raise PaketHatasi(f"geçersiz runtime: {runtime!r} (cpu|cuda)")
    uv = shutil.which("uv")
    if not uv:
        raise PaketHatasi("uv bulunamadı (PATH'te yok). uv kurun veya --python-kurulum yok kullanın")
    return [
        uv, "pip", "install", "--python", str(python_exe),
        "--break-system-packages",
        "--index-strategy", "unsafe-best-match",
        "--extra-index-url", TORCH_INDEX[runtime],
        TORCH_SURUM[runtime], *PAKET_PINLERI,
    ]


def python_dogrula(py_exe) -> dict:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"   # dogrulama sirasinda pyc yazma (pakette __pycache__ olusmasin)
    env["HF_HUB_OFFLINE"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"
    try:
        r = subprocess.run([str(py_exe), "-c", PYTHON_DOGRULAMA_KODU], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=900, env=env)
    except Exception as e:
        raise PaketHatasi(f"python doğrulaması çalıştırılamadı: {type(e).__name__}: {e}")
    if r.returncode != 0:
        kuyruk = ((r.stderr or "") + "\n" + (r.stdout or "")).strip()[-700:]
        raise PaketHatasi(f"python doğrulaması başarısız (çıkış kodu {r.returncode}): {kuyruk}")
    bilgi = None
    for ln in reversed((r.stdout or "").strip().splitlines()):
        try:
            bilgi = json.loads(ln)
            break
        except Exception:
            continue
    if not isinstance(bilgi, dict):
        raise PaketHatasi("python doğrulaması: çıktı okunamadı")
    if not bilgi.get("fts5"):
        raise PaketHatasi("python doğrulaması: sqlite FTS5 desteklenmiyor — kelime araması çalışmaz")
    return bilgi


def python_kopyala(py_kaynak, hedef, runtime: str = "cpu", log_yolu=None) -> dict:
    py_kaynak = Path(py_kaynak)
    hedef = Path(hedef)
    dst = hedef / "python"
    shutil.copytree(py_kaynak, dst,
                    ignore=shutil.ignore_patterns("__pycache__", ".temp", "*.pyc", "*.pyo"))
    py_exe = dst / "python.exe"
    if not py_exe.is_file():
        raise PaketHatasi(f"python kopyalanamadı: {py_exe} yok")
    # Visual C++ calisma zamani DLL'leri python.exe'nin yanina (tarayici bagimliligi: torch/lib/*.dll)
    msvc = msvc_runtime_kopyala(dst)
    komut = uv_pip_komutu(py_exe, runtime)
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        r = subprocess.run(komut, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=UV_ZAMAN_ASIMI, env=env)
    except subprocess.TimeoutExpired:
        raise PaketHatasi(f"uv pip install zaman aşımı ({UV_ZAMAN_ASIMI} sn) — ağ bağlantısını kontrol edin")
    except Exception as e:
        raise PaketHatasi(f"uv pip install çalıştırılamadı: {type(e).__name__}: {e}")
    log_metin = ("$ " + " ".join(str(x) for x in komut) + "\n\n--- stdout ---\n" + (r.stdout or "") +
                 "\n--- stderr ---\n" + (r.stderr or ""))
    if log_yolu is not None:
        try:
            _yaz_metin_atomik(Path(log_yolu), log_metin)
        except Exception:
            pass
    if r.returncode != 0:
        kuyruk = ((r.stderr or "") + "\n" + (r.stdout or "")).strip()[-900:]
        raise PaketHatasi(f"uv pip install başarısız (çıkış kodu {r.returncode}): {kuyruk}")
    dog = python_dogrula(py_exe)
    return {
        "atlandi": False, "kaynak": str(py_kaynak), "runtime": runtime,
        "uv_komutu": [str(x) for x in komut], "dogrulama": dog,
        "log": str(log_yolu) if log_yolu is not None else None,
        "msvc_runtime": list(msvc),
    }


# =========================================================================== #
# Şablonlar ve boyut
# =========================================================================== #
def _sablon_metni(ad: str, degisim: dict | None = None) -> str:
    p = _SABLON_DIZINI / ad
    if not p.is_file():
        raise PaketHatasi(f"şablon eksik: {p}")
    metin = p.read_text(encoding="utf-8")
    for k, v in (degisim or {}).items():
        metin = metin.replace(k, str(v))
    return metin


def _kapsam_notu(kapsam: str, eser_sayisi: int) -> str:
    if kapsam == "acik":
        return (f"Bu paket 'acik' kapsamındadır (eski davranış): yalnız açık lisanslı {eser_sayisi} eser vardır. "
                f"Kapsam dışı eserler (kişisel/belirsiz/mevcut) pakete hiçbir yerde girmez.")
    if kapsam == "tum":
        return (f"Bu paket 'tum' kapsamındadır (varsayılan): tüm {eser_sayisi} eser vardır; kullanım/lisans "
                f"etiketi (acik/kisisel/belirsiz/mevcut) bilgi amaçlıdır, paket kapsamını sınırlamaz. "
                f"Eski yalnız-açık davranış için --kapsam acik; yalnız kendi bilgisayarınızda kullanın, "
                f"ham petek klasörünü paylaşmayın.")
    return (f"Bu paket 'yerel' kapsamındadır: tüm {eser_sayisi} eser (kişisel/belirsiz dahil) vardır; "
            f"yalnız kendi bilgisayarınızda kullanın, paylaşmayın.")


def _boyut_metni(sizes_mb: dict) -> str:
    gb = f"{float(sizes_mb.get('toplam', 0)) / 1024.0:.1f}".replace(".", ",")
    return (f"Veri: {_mb_yaz(sizes_mb.get('veri', 0))} · Modeller: {_mb_yaz(sizes_mb.get('modeller', 0))} · "
            f"Python: {_mb_yaz(sizes_mb.get('python', 0))} · Toplam: {_mb_yaz(sizes_mb.get('toplam', 0))} "
            f"(≈ {gb} GB)")


def boyut_raporu(hedef) -> dict:
    hedef = Path(hedef)
    veri = _dizin_boyut(hedef / "runtime")
    model = _dizin_boyut(hedef / "models")
    py = _dizin_boyut(hedef / "python")
    toplam = _dizin_boyut(hedef)
    return {
        "veri_mb": _mb(veri), "modeller_mb": _mb(model), "python_mb": _mb(py), "toplam_mb": _mb(toplam),
        "veri_b": veri, "modeller_b": model, "python_b": py, "toplam_b": toplam,
        "sizes_mb": {"veri": _mb(veri), "modeller": _mb(model), "python": _mb(py), "toplam": _mb(toplam)},
    }


# =========================================================================== #
# --kuru planı
# =========================================================================== #
def _kuru_plan(kaynak: Path, src: dict, kapsam_set: set, runtime: str,
               model_kopyala: str, python_kurulum: str, hf_kok, py_kaynak) -> dict:
    cleaned_b = sum(_dizin_boyut(kaynak / "cleaned" / s) for s in kapsam_set)
    mv = _meta_filtrele(kaynak / "index" / "vector" / "_all.meta.jsonl", None, kapsam_set)
    npy_b = mv["satir"] * src["npy_sutun"] * max(1, int(np.dtype(src["npy_dtype"]).itemsize))
    lex_b = int(mv["bytes"] * (max(1.0, src["lexical_bytes"] / max(1, src["meta_bytes"]))))
    kr = _kart_filtrele(kaynak / "index" / "fact_cards" / "cards.jsonl", None, kapsam_set)
    cards_npy_b = kr["satir"] * src["cards_sutun"] * max(1, int(np.dtype(src["cards_dtype"]).itemsize))
    pg = _pages_filtrele(kaynak / "index" / "fact_cards" / "cards.pages.tsv", None, kapsam_set, kr["adlar"])
    en = _entity_filtrele(kaynak / "index" / "entity_index.tsv", None, kapsam_set)
    tc = _toc_filtrele(kaynak / "index" / "toc.jsonl", None, kapsam_set)
    gr = _graf_filtrele(kaynak / "outputs" / "logs" / "graph_edges_clean.jsonl", None, kapsam_set)
    vr = _graf_filtrele(kaynak / "outputs" / "logs" / "graph_entities_clean.jsonl", None, kapsam_set)
    sablon_b = sum((_SABLON_DIZINI / a).stat().st_size for a in SABLONLAR if (_SABLON_DIZINI / a).is_file())
    veri_b = (cleaned_b + mv["bytes"] + npy_b + lex_b + kr["bytes"] + cards_npy_b +
              (pg["bytes"] if pg else 0) + (en["bytes"] if en else 0) + (tc["bytes"] if tc else 0) +
              (gr["bytes"] if gr else 0) + (vr["bytes"] if vr else 0) + sablon_b + 8192)
    model_b = 0
    model_plani = []
    if model_kopyala == "kopyala":
        planlar = _model_planlari(hf_kok)
        model_b = sum(p["boyut_b"] for p in planlar)
        model_plani = [{"repo": p["repo"], "snapshot": p["snap_adi"], "dosya": len(p["dosyalar"]),
                        "boyut_mb": _mb(p["boyut_b"]), "uyari": p["uyari"]} for p in planlar]
    py_b = 0
    if python_kurulum == "kopyala":
        py_b = _dizin_boyut(py_kaynak) + int(PY_EK_TAHMIN_MB[runtime] * 1048576)
    toplam_b = veri_b + model_b + py_b
    counts = {
        "books": len(kapsam_set), "chunks": mv["satir"],
        "entities": vr["satir"] if vr is not None else None,
        "relations": gr["satir"] if gr is not None else 0,
        "cards": kr["satir"],
    }
    return {
        "kuru": True, "counts": counts,
        "tahmini_sizes_mb": {"veri": _mb(veri_b), "modeller": _mb(model_b), "python": _mb(py_b), "toplam": _mb(toplam_b)},
        "tahmini_bayt": {"veri": veri_b, "modeller": model_b, "python": py_b, "toplam": toplam_b},
        "plan": {
            "cleaned_mb": _mb(cleaned_b), "meta_mb": _mb(mv["bytes"]), "vector_npy_mb": _mb(npy_b),
            "lexical_mb": _mb(lex_b), "cards_mb": _mb(kr["bytes"] + cards_npy_b),
            "pages_mb": _mb(pg["bytes"] if pg else 0), "entity_index_mb": _mb(en["bytes"] if en else 0),
            "toc_mb": _mb(tc["bytes"] if tc else 0), "graf_mb": _mb((gr["bytes"] if gr else 0) + (vr["bytes"] if vr else 0)),
            "model_plani": model_plani,
            "python_kaynak_mb": _mb(_dizin_boyut(py_kaynak)) if py_kaynak is not None else 0.0,
            "python_ek_tahmin_mb": PY_EK_TAHMIN_MB[runtime] if python_kurulum == "kopyala" else 0,
        },
    }


# =========================================================================== #
# Paket doğrulama (--dogrula)
# =========================================================================== #
def _sizinti_tara(hedef: Path, petek: Path, yasak: set) -> list:
    if not yasak:
        return []
    rx = _slug_regex(yasak)
    sorunlar = []
    rt = hedef / "runtime"
    if rt.is_dir():
        for kok, dizinler, dosyalar in os.walk(rt):
            for ad in list(dizinler) + list(dosyalar):
                if any(s in ad for s in yasak):
                    try:
                        goreli = Path(kok).relative_to(hedef).as_posix()
                    except ValueError:
                        goreli = kok
                    sorunlar.append(f"ad: {goreli}/{ad}")
    # Not: _all.meta / cards / pages / entity_index / toc / graf dosyalarındaki KİTAP METNİ alanları
    # (text, desc, evidence, kanitlar, title, name) taranmaz — kapsam içi bir kitabın düz metninde
    # "aeroelasticity" gibi sıradan bir kelime kapsam dışı bir kitabın slug'ıyla aynı olabilir.
    # Bu dosyaların kitap referansları paketi_dogrula içinde yapısal olarak (book/file/kitaplar/
    # kaynaklar/books) kapsam içi diye ayrıca denetlenir.
    taranacak = [
        petek / "manifest.json", petek / "kimlikler.json", petek / "config.yaml",
        petek / "persona.md", petek / "ontology.yaml", petek / "SPACE_GUIDE.md",
        petek / "outputs" / "logs" / "esik_kalibrasyon.json",
        hedef / "BASLAT.bat", hedef / "BENIOKU.txt", hedef / "ayarlar.env",
    ]
    if (petek / "cleaned").is_dir():
        taranacak += sorted((petek / "cleaned").glob("*/_meta.json"))
    if (rt / "scripts").is_dir():
        taranacak += sorted((rt / "scripts").glob("*.py"))
    for p in taranacak:
        if not p.is_file():
            continue
        try:
            metin = p.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        bulunan = sorted(set(rx.findall(metin)))
        if bulunan:
            try:
                goreli = p.relative_to(hedef).as_posix()
            except ValueError:
                goreli = str(p)
            sorunlar.append(f"{goreli}: {', '.join(bulunan[:5])}")
    return sorunlar


def paketi_dogrula(hedef, kaynak=None) -> dict:
    """Paket tutarlılığı: satır sayıları, lexical, kartlar, cleaned, kapsam sızıntısı, manifest."""
    hedef = Path(hedef).expanduser().resolve()
    kontroller, hatalar = [], []

    def kontrol(ad: str, ok: bool, detay: str = ""):
        kontroller.append({"ad": ad, "ok": bool(ok), "detay": str(detay)})
        if not ok:
            hatalar.append(f"{ad}: {detay}" if detay else ad)
        return bool(ok)

    def _sonuc():
        return {"tamam": all(k["ok"] for k in kontroller), "petek": str(petek) if "petek" in locals() else None,
                "kontroller": kontroller, "hatalar": hatalar}

    if np is None:
        kontrol("numpy", False, "numpy bulunamadı")
        return {"tamam": False, "petek": None, "kontroller": kontroller, "hatalar": hatalar}
    spaces_dir = hedef / "runtime" / "spaces"
    petekler = ([d for d in sorted(spaces_dir.iterdir()) if d.is_dir() and (d / "config.yaml").is_file()]
                if spaces_dir.is_dir() else [])
    if len(petekler) != 1:
        kontrol("petek_dizini", False, f"runtime/spaces altında tek petek bekleniyordu, bulunan: {len(petekler)}")
        return {"tamam": False, "petek": None, "kontroller": kontroller, "hatalar": hatalar}
    petek = petekler[0]
    try:
        manifest = json.loads((petek / "manifest.json").read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError("sözlük değil")
    except Exception as e:
        kontrol("manifest", False, f"manifest.json okunamadı: {e}")
        return _sonuc()
    zorunlu_alanlar = ("format_version", "slug", "title", "generated_at", "generator",
                       "kapsam", "counts", "sizes_mb", "kaynak_petek", "notes", "msvc_runtime")
    eksik = [k for k in zorunlu_alanlar if k not in manifest]
    kontrol("manifest_alanlari", not eksik, f"eksik alan: {eksik}")
    kontrol("manifest_generator", manifest.get("generator") == GENERATOR, str(manifest.get("generator")))
    kapsam = manifest.get("kapsam")
    kontrol("kapsam", kapsam in KAPSAM_GECERLI, str(kapsam))

    eserler = {}
    try:
        kim = json.loads((petek / "kimlikler.json").read_text(encoding="utf-8"))
        eserler = kim.get("eserler") if isinstance(kim, dict) and isinstance(kim.get("eserler"), dict) else {}
        kontrol("kimlikler", bool(eserler), f"{len(eserler)} eser")
    except Exception as e:
        kontrol("kimlikler", False, f"kimlikler.json okunamadı: {e}")
    kapsam_set = set(eserler.keys())
    if kapsam == "acik" and eserler:
        acik_degil = [
            s for s, v in eserler.items()
            if not (isinstance(v, dict) and str(v.get("kullanim") or "").strip().lower() == "acik")
        ]
        kontrol("kapsam_acik_kimlikler", not acik_degil, f"acik olmayan eserler: {acik_degil[:5]}")

    cld = petek / "cleaned"
    cleaned_dirs = {d.name for d in cld.iterdir() if d.is_dir()} if cld.is_dir() else set()
    kontrol("cleaned_dizinleri", cleaned_dirs == kapsam_set,
            f"cleaned={len(cleaned_dirs)} kapsam={len(kapsam_set)}; eksik={sorted(kapsam_set - cleaned_dirs)[:5]} "
            f"fazla={sorted(cleaned_dirs - kapsam_set)[:5]}")
    eksik_md = sorted(s for s in kapsam_set if not (cld / s / f"{s}.md").is_file())
    kontrol("cleaned_md", not eksik_md, f"eksik md: {eksik_md[:5]}")

    # meta <-> npy
    meta_p = petek / "index" / "vector" / "_all.meta.jsonl"
    npy_p = petek / "index" / "vector" / "_all.npy"
    meta_satir, meta_books, meta_ok = 0, set(), True
    try:
        with open(meta_p, encoding="utf-8") as f:
            for ln in f:
                if not ln.strip():
                    continue
                r = json.loads(ln)
                meta_satir += 1
                meta_books.add(str(r.get("book") or "").strip())
    except Exception as e:
        meta_ok = False
        kontrol("meta_okunabilir", False, str(e))
    if meta_ok:
        kontrol("meta_books_kapsam", meta_books <= kapsam_set and bool(meta_books),
                f"kapsam dışı book: {sorted(meta_books - kapsam_set)[:5]}")
    npy_satir = None
    try:
        E = np.load(npy_p, mmap_mode="r")
        npy_satir = int(E.shape[0])
        del E
    except Exception as e:
        kontrol("npy_okunabilir", False, str(e))
    kontrol("meta_npy_satir", npy_satir == meta_satir, f"meta={meta_satir} npy={npy_satir}")

    # lexical
    lx_p = petek / "index" / "lexical.sqlite"
    chunk_db, lx_meta = None, {}
    if lx_p.is_file():
        try:
            con = sqlite3.connect(str(lx_p))
            try:
                chunk_db = int(con.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])
                lx_meta = {k: v for k, v in con.execute("SELECT anahtar, deger FROM meta").fetchall()}
            finally:
                con.close()
        except Exception as e:
            kontrol("lexical_okunabilir", False, str(e))
    else:
        kontrol("lexical_var", False, "index/lexical.sqlite yok")
    if chunk_db is not None:
        kontrol("lexical_chunk_meta",
                chunk_db == meta_satir and str(lx_meta.get("chunk")) == str(meta_satir),
                f"db chunk={chunk_db} meta.chunk={lx_meta.get('chunk')} meta_satir={meta_satir}")
        try:
            guncel = bool(lexical.db_hazir_mi(petek))
            kontrol("lexical_guncel", guncel,
                    "" if guncel else "lexical kaynak imzası güncel değil veya FTS5 yok (yeniden kurun)")
        except Exception as e:
            kontrol("lexical_guncel", False, f"lexical.db_hazir_mi hata: {type(e).__name__}: {e}")

    # kartlar (yapısal: kaynak_kitaplar/books ve kaynaklar[].book kapsam içi)
    cards_satir, kart_kapsam_ok, kart_disi = 0, True, []
    try:
        with open(petek / "index" / "fact_cards" / "cards.jsonl", encoding="utf-8") as f:
            for ln in f:
                if not ln.strip():
                    continue
                r = json.loads(ln)
                cards_satir += 1
                kk = _kart_kitaplari(r)
                kkay = set()
                if isinstance(r.get("kaynaklar"), list):
                    for x in r["kaynaklar"]:
                        if isinstance(x, dict) and str(x.get("book") or "").strip():
                            kkay.add(str(x.get("book")).strip())
                if not kk or not (kk <= kapsam_set) or not (kkay <= kapsam_set):
                    kart_kapsam_ok = False
                    if len(kart_disi) < 5:
                        kart_disi.append(r.get("name"))
    except Exception as e:
        kontrol("cards_okunabilir", False, str(e))
    kontrol("cards_kapsam", kart_kapsam_ok, f"kapsam dışı kaynaklı kart: {kart_disi}")
    c_npy = None
    try:
        C = np.load(petek / "index" / "fact_cards" / "cards.npy", mmap_mode="r")
        c_npy = int(C.shape[0])
        del C
    except Exception as e:
        kontrol("cards_npy_okunabilir", False, str(e))
    kontrol("cards_satir", c_npy == cards_satir, f"cards.jsonl={cards_satir} cards.npy={c_npy}")

    # cards.pages.tsv (yapısal: sayfa kitap referansları kapsam içi)
    pages_p = petek / "index" / "fact_cards" / "cards.pages.tsv"
    if pages_p.is_file():
        pages_disi = []
        try:
            with open(pages_p, encoding="utf-8") as f:
                next(f, None)  # başlık
                for ln in f:
                    if not ln.strip():
                        continue
                    parts = ln.rstrip("\r\n").split("\t")
                    if len(parts) < 3:
                        continue
                    for e in parts[2].split(","):
                        b = e.split(":", 1)[0].strip()
                        if b and b not in kapsam_set and b not in pages_disi:
                            pages_disi.append(b)
        except Exception as e:
            kontrol("pages_okunabilir", False, str(e))
        kontrol("pages_kapsam", not pages_disi, f"kapsam dışı kitap referansı: {pages_disi[:5]}")

    # entity_index.tsv (yapısal: books sütunu kapsam içi)
    ei_p = petek / "index" / "entity_index.tsv"
    if ei_p.is_file():
        ei_disi = []
        try:
            with open(ei_p, encoding="utf-8") as f:
                next(f, None)
                for ln in f:
                    if not ln.strip():
                        continue
                    parts = ln.rstrip("\r\n").split("\t")
                    if len(parts) < 4:
                        continue
                    bks = [b.strip() for b in parts[3].split(",") if b.strip()]
                    if not bks or any(b not in kapsam_set for b in bks):
                        ei_disi.extend(b for b in bks if b not in kapsam_set)
        except Exception as e:
            kontrol("entity_index_okunabilir", False, str(e))
        kontrol("entity_index_kapsam", not ei_disi, f"kapsam dışı kitap: {sorted(set(ei_disi))[:5]}")

    # toc.jsonl (yapısal: book kapsam içi)
    toc_p = petek / "index" / "toc.jsonl"
    toc_disi = []
    if toc_p.is_file():
        try:
            with open(toc_p, encoding="utf-8") as f:
                for ln in f:
                    if not ln.strip():
                        continue
                    r = json.loads(ln)
                    b = str(r.get("book") or "").strip() if isinstance(r, dict) else ""
                    if b not in kapsam_set and b not in toc_disi:
                        toc_disi.append(b)
        except Exception as e:
            kontrol("toc_okunabilir", False, str(e))
        kontrol("toc_kapsam", not toc_disi, f"kapsam dışı book: {toc_disi[:5]}")

    def _say(dosya: Path):
        if not dosya.is_file():
            return None
        n = 0
        with open(dosya, encoding="utf-8") as f:
            for ln in f:
                if ln.strip():
                    n += 1
        return n

    # graf (yapısal: file, kitaplar, kaynaklar[].book kapsam içi)
    graf_disi = []

    def _graf_denetle(dosya: Path):
        if not dosya.is_file():
            return
        with open(dosya, encoding="utf-8") as f:
            for ln in f:
                if not ln.strip():
                    continue
                r = json.loads(ln)
                if not isinstance(r, dict):
                    continue
                if str(r.get("file") or "").strip() not in kapsam_set:
                    graf_disi.append(f"file={r.get('file')}")
                kitaplar = r.get("kitaplar") if isinstance(r.get("kitaplar"), list) else []
                for b in kitaplar:
                    if str(b).strip() not in kapsam_set:
                        graf_disi.append(f"kitap={b}")
                if isinstance(r.get("kaynaklar"), list):
                    for x in r["kaynaklar"]:
                        if isinstance(x, dict):
                            b = str(x.get("book") or "").strip()
                            if b and b not in kapsam_set:
                                graf_disi.append(f"kaynak={b}")

    try:
        _graf_denetle(petek / "outputs" / "logs" / "graph_edges_clean.jsonl")
        _graf_denetle(petek / "outputs" / "logs" / "graph_entities_clean.jsonl")
    except Exception as e:
        kontrol("graf_okunabilir", False, str(e))
    kontrol("graf_kapsam", not graf_disi, f"kapsam dışı kitap referansı: {sorted(set(graf_disi))[:5]}")

    edges_s = _say(petek / "outputs" / "logs" / "graph_edges_clean.jsonl")
    ent_s = _say(petek / "outputs" / "logs" / "graph_entities_clean.jsonl")
    counts = manifest.get("counts") if isinstance(manifest.get("counts"), dict) else {}
    olculen = {"books": len(cleaned_dirs), "chunks": meta_satir, "entities": ent_s,
               "relations": edges_s, "cards": cards_satir}
    kontrol("manifest_counts", counts == olculen, f"manifest={counts} olculen={olculen}")

    # kapsam dışı slug sızıntısı
    yasak = set()
    if kaynak is not None:
        try:
            tum, _ = kapsam_eserleri(kaynak, "yerel")
            yasak = set(tum) - kapsam_set
        except Exception:
            yasak = set()
    sizinti = _sizinti_tara(hedef, petek, yasak)
    kontrol("kapsam_disi_slug_yok", not sizinti, "; ".join(sizinti[:5]))

    # sifre / yerel iz sizintisi: test123, OPENCODE_PASSWORD=, KOVAN_GATEWAY_PASSWORD=, dolu
    # KOVAN_LLM_API_KEY=, Windows kullanici klasoru yollari, D surucusundeki kovan yolu,
    # kullanici adi 108097, service.json/.env sir degerleri (desenler SIFRE_IZ_DESENLERI'nde)
    iz_sorunlari = _sifre_iz_tara(hedef)
    kontrol("sifre_yerel_iz_yok", not iz_sorunlari, "; ".join(iz_sorunlari[:8]))

    # paket icine yerel log / bytecode kalintisi girmemis olmali
    rt_d = hedef / "runtime"
    pycache_kalinti, log_kalinti = [], []
    if rt_d.is_dir():
        for kok, dizinler, dosyalar in os.walk(rt_d):
            for d in dizinler:
                if d == "__pycache__":
                    pycache_kalinti.append((Path(kok) / d).relative_to(hedef).as_posix())
            for ad in dosyalar:
                p = Path(kok) / ad
                if ad.lower().endswith((".pyc", ".pyo")):
                    pycache_kalinti.append(p.relative_to(hedef).as_posix())
                if ad.lower().endswith(".log"):
                    log_kalinti.append(p.relative_to(hedef).as_posix())
    for p in sorted(hedef.glob("*.log")):
        if p.is_file():
            log_kalinti.append(p.name)
    kontrol("pycache_yok", not pycache_kalinti, ", ".join(sorted(set(pycache_kalinti))[:5]))
    kontrol("yerel_log_yok", not log_kalinti, ", ".join(sorted(set(log_kalinti))[:5]))

    # Visual C++ calisma zamani DLL'leri (python/ yaninda; yalniz python kopyalandiysa ve Windows'ta)
    if manifest.get("python_kopyalandi") and os.name == "nt":
        py_d = hedef / "python"
        eksik_dll = [ad for ad in MSVC_RUNTIME_ZORUNLU if not _dosya_var(py_d / ad)]
        kontrol("msvc_runtime_dll", not eksik_dll,
                f"python/ altinda eksik/boş: {', '.join(eksik_dll)}" if eksik_dll
                else ", ".join(MSVC_RUNTIME_ZORUNLU))
    else:
        kontrol("msvc_runtime_dll", True,
                "python kopyalanmadı — atlandı" if not manifest.get("python_kopyalandi")
                else "Windows dışı — atlandı")
    return _sonuc()


def cleaned_kopyala(kaynak_cleaned: Path, adlar, hedef_cleaned: Path) -> None:
    """Eser klasörlerini yan yana kopyalar (sabit diskte binlerce küçük dosya tek tek çok yavaş); hata olursa yükseltir."""
    disla = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "*.log", "*.tmp")
    with ThreadPoolExecutor(16) as havuz:
        for _ in havuz.map(lambda s: shutil.copytree(Path(kaynak_cleaned) / s, Path(hedef_cleaned) / s, ignore=disla),
                           sorted(adlar)):
            pass


def yol_siniri(kaynak_cleaned: Path, adlar, hedef_cleaned: Path, sinir: int = 260) -> None:
    """Windows'ta 260 karakteri aşan yol yazılamaz ve paketi alan bilgisayarda açılamaz: kopyalamadan önce denetlenir."""
    if os.name != "nt":
        return
    en_uzun = max((len(ad) + 1 + len(e.name) for ad in adlar for e in os.scandir(Path(kaynak_cleaned) / ad)), default=0)
    fazla = len(str(hedef_cleaned)) + 1 + en_uzun - (sinir - 1)
    if fazla > 0:
        raise PaketHatasi(f"hedef klasörün yolu çok uzun: en uzun eser dosyası Windows'un {sinir} karakter sınırını "
                          f"{fazla} karakter aşıyor. Daha kısa bir klasör seçin: {hedef_cleaned}")


# =========================================================================== #
# Ana akış
# =========================================================================== #
def paket_uret(kaynak, hedef, kapsam: str = KAPSAM_VARSAYILAN, runtime: str = "cpu", model_kaynak=None,
               python_kaynak=None, python_kurulum: str = "kopyala", model_kopyala: str = "kopyala",
               kuru: bool = False, uzerine_yaz: bool = False, dogrula: bool = False) -> dict:
    """Taşınabilir paketi üretir; rapor sözlüğü döner (hatalarda PaketHatasi fırlatır)."""
    if kapsam not in KAPSAM_GECERLI:
        raise PaketHatasi(f"geçersiz kapsam: {kapsam!r} ({'|'.join(KAPSAM_GECERLI)})")
    if runtime not in ("cpu", "cuda"):
        raise PaketHatasi(f"geçersiz runtime: {runtime!r} (cpu|cuda)")
    if python_kurulum not in ("kopyala", "yok"):
        raise PaketHatasi(f"geçersiz python kurulumu: {python_kurulum!r} (kopyala|yok)")
    if model_kopyala not in ("kopyala", "yok"):
        raise PaketHatasi(f"geçersiz model kopyalama: {model_kopyala!r} (kopyala|yok)")

    kaynak = Path(kaynak).expanduser().resolve()
    hedef = Path(hedef).expanduser().resolve()
    if hedef == kaynak or hedef in kaynak.parents or kaynak in hedef.parents:
        raise PaketHatasi(f"hedef ile kaynak petek iç içe olamaz (kaynak={kaynak}, hedef={hedef})")

    src = kaynak_dogrula(kaynak)
    kapsam_set, kimlikler = kapsam_eserleri(kaynak, kapsam)
    eksik_cleaned = [s for s in sorted(kapsam_set) if not (kaynak / "cleaned" / s / f"{s}.md").is_file()]
    if eksik_cleaned:
        raise PaketHatasi(
            "kaynak petek eksik: cleaned/<eser>/<eser>.md yok: " + ", ".join(eksik_cleaned[:5]) +
            (" ..." if len(eksik_cleaned) > 5 else ""))
    tum_eserler = set((kimlikler.get("eserler") or {}).keys())
    yasak = tum_eserler - kapsam_set
    rx = _slug_regex(yasak)
    slug = _petek_slug(kaynak)
    baslik = _kapsam_disi_temizle(_petek_baslik(kaynak), rx)

    dolu = False
    if hedef.exists():
        if not hedef.is_dir():
            raise PaketHatasi(f"hedef bir dizin değil: {hedef}")
        dolu = any(hedef.iterdir())
        if dolu and not uzerine_yaz and not kuru:
            raise PaketHatasi(f"hedef dolu: {hedef} — üzerine yazmak için --uzerine-yaz verin")

    # kopyalanacak kaynaklar önceden çözülür (hata erken ve net olsun)
    py_kaynak = python_kaynak_bul(python_kaynak) if python_kurulum == "kopyala" else None
    hf_kok = None
    if model_kopyala == "kopyala":
        hf_kok = (Path(model_kaynak).expanduser() if model_kaynak is not None else Path(kp.hf_home()))
        _model_planlari(hf_kok)  # model kaynağı doğrulama (eksikse PaketHatasi)

    if kuru:
        plan = _kuru_plan(kaynak, src, kapsam_set, runtime, model_kopyala, python_kurulum, hf_kok, py_kaynak)
        plan.update({
            "kaynak": str(kaynak), "hedef": str(hedef), "slug": slug, "baslik": baslik,
            "kapsam": kapsam, "runtime": runtime, "hedef_dolu": dolu,
            "paylasim": paylasim_ozeti(kapsam, kapsam_set, kimlikler, tum_eserler),
            "uyari": ("hedef dolu; gerçek üretim için --uzerine-yaz gerekli" if dolu and not uzerine_yaz else None),
        })
        return plan

    yol_siniri(kaynak / "cleaned", kapsam_set, hedef / "runtime" / "spaces" / slug / "cleaned")
    # ---------------------------------------------------------------- hedef hazırlığı
    if hedef.exists() and dolu and uzerine_yaz:
        _rmtree(hedef)
    hedef.mkdir(parents=True, exist_ok=True)
    runtime_dir = hedef / "runtime"
    petek = runtime_dir / "spaces" / slug
    vec_dst = petek / "index" / "vector"
    fc_dst = petek / "index" / "fact_cards"
    logs_dst = petek / "outputs" / "logs"
    for d in (runtime_dir / "scripts", petek / "cleaned", vec_dst, fc_dst, logs_dst):
        d.mkdir(parents=True, exist_ok=True)
    uyarilar = []

    # runtime scriptleri (güncel arama programı kopyası; __pycache__ / *.pyc asla kopyalanmaz)
    for ad in TASINABILIR_SCRIPTS:
        s = _SCRIPT_DIZINI / ad
        if not s.is_file():
            raise PaketHatasi(f"runtime script eksik: {s} (paketleyici ile aynı scripts/ dizininde olmalı)")
        _script_kopyala(s, runtime_dir / "scripts")

    # cleaned (yerel log / bytecode kalıntıları kopyalanmaz)
    cleaned_kopyala(kaynak / "cleaned", kapsam_set, petek / "cleaned")

    # vektör + meta (satır sırası korunur)
    mv = _meta_filtrele(kaynak / "index" / "vector" / "_all.meta.jsonl", vec_dst / "_all.meta.jsonl", kapsam_set)
    if mv["satir"] == 0:
        raise PaketHatasi("kapsamda chunk yok: filtrelenmiş _all.meta.jsonl boş")
    nv = _npy_satir_kopyala(kaynak / "index" / "vector" / "_all.npy", vec_dst / "_all.npy", mv["indeksler"])

    # kartlar
    kr = _kart_filtrele(kaynak / "index" / "fact_cards" / "cards.jsonl", fc_dst / "cards.jsonl", kapsam_set)
    cnv = _npy_satir_kopyala(kaynak / "index" / "fact_cards" / "cards.npy", fc_dst / "cards.npy", kr["satirlar"])
    pg = _pages_filtrele(kaynak / "index" / "fact_cards" / "cards.pages.tsv", fc_dst / "cards.pages.tsv",
                         kapsam_set, kr["adlar"])
    if pg is None:
        uyarilar.append("kaynakta cards.pages.tsv yok; pakete eklenmedi")

    # entity_index, toc
    en = _entity_filtrele(kaynak / "index" / "entity_index.tsv", petek / "index" / "entity_index.tsv", kapsam_set)
    if en is None:
        uyarilar.append("kaynakta index/entity_index.tsv yok; pakete eklenmedi")
    tc = _toc_filtrele(kaynak / "index" / "toc.jsonl", petek / "index" / "toc.jsonl", kapsam_set)
    if tc is None:
        uyarilar.append("kaynakta index/toc.jsonl yok; pakete eklenmedi")

    # graf
    gr = _graf_filtrele(kaynak / "outputs" / "logs" / "graph_edges_clean.jsonl",
                        logs_dst / "graph_edges_clean.jsonl", kapsam_set)
    if gr is None:
        raise PaketHatasi("kaynak petek eksik: outputs/logs/graph_edges_clean.jsonl yok")
    vr = _graf_filtrele(kaynak / "outputs" / "logs" / "graph_entities_clean.jsonl",
                        logs_dst / "graph_entities_clean.jsonl", kapsam_set)
    n_varlik = vr["satir"] if vr is not None else None
    if vr is None:
        uyarilar.append("kaynakta outputs/logs/graph_entities_clean.jsonl yok; entities=null")

    # kimlikler + metin kopyaları (kapsam dışı slug'lar temizlenir)
    kim_f = _kimlik_filtrele(kimlikler, kapsam_set)
    _yaz_metin_atomik(petek / "kimlikler.json", json.dumps(kim_f, ensure_ascii=False, indent=2) + "\n")
    for ad, zorunlu in (("config.yaml", True), ("persona.md", False),
                        ("ontology.yaml", False), ("SPACE_GUIDE.md", False)):
        ok = _metin_kopyala(kaynak / ad, petek / ad, rx)
        if not ok:
            if zorunlu:
                raise PaketHatasi(f"kaynak petek eksik: {ad} yok")
            uyarilar.append(f"kaynakta {ad} yok; pakete eklenmedi")
    if (kaynak / "outputs" / "logs" / "esik_kalibrasyon.json").is_file():
        _metin_kopyala(kaynak / "outputs" / "logs" / "esik_kalibrasyon.json",
                       logs_dst / "esik_kalibrasyon.json", rx)
    else:
        uyarilar.append("kaynakta outputs/logs/esik_kalibrasyon.json yok; eşik varsayılanı kullanılacak")

    # lexical indeks (filtrelenmiş meta'dan YENİDEN kurulur)
    try:
        lx_sonuc = lexical.kur(petek, sessiz=True, zorla=True)
    except Exception as e:
        raise PaketHatasi(f"lexical indeks kurulamadı: {type(e).__name__}: {e}")
    if not (petek / "index" / "lexical.sqlite").is_file():
        raise PaketHatasi("lexical indeks kurulamadı: index/lexical.sqlite oluşmadı (sqlite FTS5 desteği?)")

    # modeller
    if model_kopyala == "kopyala":
        model_sonuc = modelleri_kopyala(hf_kok, hedef)
        for m in model_sonuc.get("modeller", []):
            if m.get("uyari"):
                uyarilar.append(f"{m['repo']}: {m['uyari']}")
    else:
        model_sonuc = {"atlandi": True, "modeller": [], "boyut_mb": 0.0}
        uyarilar.append("modeller kopyalanmadı (--model-kopyala yok); arama için models/hf gerekir")

    # python (uv kurulum log'u PAKET DISINA: <hedef>.kurulum.log; log paket içine girmez)
    if python_kurulum == "kopyala":
        py_sonuc = python_kopyala(py_kaynak, hedef, runtime=runtime,
                                  log_yolu=kurulum_log_yolu(hedef))
        if os.name == "nt":
            eksik_msvc = [d for d in MSVC_RUNTIME_ZORUNLU if d not in (py_sonuc.get("msvc_runtime") or [])]
            if eksik_msvc:
                uyarilar.append(
                    f"Visual C++ çalışma zamanı DLL'leri System32'de bulunamadı: {', '.join(eksik_msvc)} — "
                    f"hedef PC'de VC++ 2015-2022 x64 Redistributable gerekebilir ({VC_REDIST_URL})")
    else:
        py_sonuc = {"atlandi": True, "msvc_runtime": []}
        uyarilar.append("python kopyalanmadı (--python-kurulum yok); BASLAT.bat için python/ gerekir")

    # runtime/ altında oluşmuş olabilecek __pycache__ / *.pyc kalıntılarını temizle (pakete girmez)
    _runtime_pycache_temizle(hedef)

    # şablonlar: ayarlar.env + BASLAT.bat (BENIOKU boyutlarla birlikte en son)
    _yaz_metin_atomik(hedef / "ayarlar.env", _sablon_metni("ayarlar.env"))
    _yaz_metin_atomik(hedef / "BASLAT.bat", _sablon_metni("BASLAT.bat", {"@@SLUG@@": slug}), crlf=True)

    # manifest + BENIOKU + boyutlar
    counts = {
        "books": len(kapsam_set), "chunks": mv["satir"], "entities": n_varlik,
        "relations": gr["satir"], "cards": kr["satir"],
    }
    notlar = [_kapsam_notu(kapsam, len(kapsam_set)),
              "Atıflı cevap için ayarlar.env dosyasına KOVAN_LLM_API_KEY yazın; anahtar yokken yalnız yerel arama çalışır.",
              "index/lexical.sqlite filtrelenmiş _all.meta.jsonl'dan yeniden kuruldu."]
    if model_kopyala != "kopyala":
        notlar.append("Modeller kopyalanmadı (--model-kopyala yok).")
    if python_kurulum != "kopyala":
        notlar.append("Python kopyalanmadı (--python-kurulum yok).")
    msvc_liste = list(py_sonuc.get("msvc_runtime") or [])
    if msvc_liste:
        notlar.append("Visual C++ 2015-2022 x64 çalışma zamanı DLL'leri python/ içine gömüldü (msvc_runtime).")
    manifest = {
        "format_version": FORMAT_VERSION,
        "slug": slug,
        "title": baslik,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "generator": GENERATOR,
        "kapsam": kapsam,
        "paylasim": paylasim_ozeti(kapsam, kapsam_set, kimlikler, tum_eserler),
        "counts": counts,
        "sizes_mb": {"veri": 0.0, "modeller": 0.0, "python": 0.0, "toplam": 0.0},
        "kaynak_petek": _petek_slug(kaynak),
        "runtime": runtime,
        "model_kopyalandi": model_kopyala == "kopyala",
        "python_kopyalandi": python_kurulum == "kopyala",
        "msvc_runtime": msvc_liste,
        "notes": notlar,
    }
    manifest_p = petek / "manifest.json"
    sizes = boyut_raporu(hedef)
    manifest["sizes_mb"] = dict(sizes["sizes_mb"])
    _yaz_metin_atomik(manifest_p, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    benio = _sablon_metni("BENIOKU.txt", {
        "@@BASLIK@@": baslik, "@@SLUG@@": slug,
        "@@KAPSAM_NOTU@@": _kapsam_notu(kapsam, len(kapsam_set)),
        "@@BOYUT@@": _boyut_metni(manifest["sizes_mb"]),
    })
    _yaz_metin_atomik(hedef / "BENIOKU.txt", benio, crlf=True)
    for _ in range(4):
        sizes = boyut_raporu(hedef)
        if sizes["sizes_mb"] == manifest["sizes_mb"]:
            break
        manifest["sizes_mb"] = dict(sizes["sizes_mb"])
        _yaz_metin_atomik(manifest_p, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    sizes = boyut_raporu(hedef)

    # üretim sonu güvenlik taraması: şifre / yerel iz sızıntısı varsa paket tamam sayılmaz
    iz_sorunlari = _sifre_iz_tara(hedef)
    if iz_sorunlari:
        raise PaketHatasi("pakette şifre/yerel iz sızıntısı: " + "; ".join(iz_sorunlari[:8]))

    rapor = {
        "tamam": True, "kuru": False, "kaynak": str(kaynak), "hedef": str(hedef),
        "slug": slug, "baslik": baslik, "kapsam": kapsam, "runtime": runtime,
        "counts": counts, "sizes_mb": dict(sizes["sizes_mb"]), "boyutlar": sizes,
        "lexical": lx_sonuc,
        "veri": {
            "meta": mv["satir"], "vector_npy": nv, "kart": kr["satir"], "cards_npy": cnv,
            "pages": pg["satir"] if pg else 0, "entity_index": en["satir"] if en else None,
            "toc": tc["satir"] if tc else None, "edges": gr["satir"], "entities": n_varlik,
        },
        "modeller": model_sonuc, "python": py_sonuc, "manifest": manifest, "uyarilar": uyarilar,
    }
    if dogrula:
        dog = paketi_dogrula(hedef, kaynak=kaynak)
        rapor["dogrulama"] = dog
        rapor["tamam"] = bool(dog.get("tamam"))
    return rapor


# =========================================================================== #
# CLI
# =========================================================================== #
def _yazdir_rapor(rapor: dict) -> None:
    if rapor.get("kuru"):
        c = rapor["counts"]
        t = rapor["tahmini_sizes_mb"]
        print("KOVAN taşınabilir paket — KURU ÇALIŞMA (hiçbir şey yazılmadı)")
        print(f"  kaynak : {rapor['kaynak']}")
        print(f"  hedef  : {rapor['hedef']}")
        print(f"  petek  : {rapor['slug']} — {rapor['baslik']}")
        print(f"  kapsam : {rapor['kapsam']} · runtime: {rapor['runtime']}")
        print(f"  sayım  : eser={c['books']} chunk={c['chunks']} kart={c['cards']} "
              f"ilişki={c['relations']} varlık={c['entities']}")
        p = rapor.get("plan") or {}
        if p:
            print(f"  veri   : cleaned {_mb_yaz(p.get('cleaned_mb', 0))} · meta {_mb_yaz(p.get('meta_mb', 0))} · "
                  f"vektör {_mb_yaz(p.get('vector_npy_mb', 0))} · lexical ~{_mb_yaz(p.get('lexical_mb', 0))} · "
                  f"kart {_mb_yaz(p.get('cards_mb', 0))} · graf {_mb_yaz(p.get('graf_mb', 0))}")
            for mp in p.get("model_plani") or []:
                print(f"  model  : {mp['repo']} -> snapshot {mp['snapshot']} ({mp['dosya']} dosya, {_mb_yaz(mp['boyut_mb'])})")
            if p.get("python_ek_tahmin_mb"):
                print(f"  python : taban {_mb_yaz(p.get('python_kaynak_mb', 0))} + paketler ~{_mb_yaz(p['python_ek_tahmin_mb'])}")
        gb = f"{t['toplam'] / 1024.0:.1f}".replace(".", ",")
        print(f"  TAHMİNİ BOYUT: veri {_mb_yaz(t['veri'])} · modeller {_mb_yaz(t['modeller'])} · "
              f"python {_mb_yaz(t['python'])} · TOPLAM {_mb_yaz(t['toplam'])} (≈ {gb} GB)")
        if rapor.get("uyari"):
            print(f"  uyarı  : {rapor['uyari']}")
        return
    c = rapor["counts"]
    s = rapor["sizes_mb"]
    print("KOVAN taşınabilir paket üretildi")
    print(f"  hedef  : {rapor['hedef']}")
    print(f"  petek  : {rapor['slug']} — {rapor['baslik']} (kapsam: {rapor['kapsam']}, runtime: {rapor['runtime']})")
    print(f"  sayım  : eser={c['books']} chunk={c['chunks']} kart={c['cards']} "
          f"ilişki={c['relations']} varlık={c['entities']}")
    lx = rapor.get("lexical") or {}
    print(f"  lexical: {lx.get('chunk', '?')} chunk · {_mb_yaz(lx.get('boyut_mb', 0))}")
    for m in (rapor.get("modeller") or {}).get("modeller", []):
        print(f"  model  : {m['repo']} -> {m['snapshot']} ({_mb_yaz(m['boyut_mb'])}, {len(m['dosyalar'])} dosya)")
    py = rapor.get("python") or {}
    if py.get("atlandi"):
        print("  python : atlandı")
    elif py.get("dogrulama"):
        d = py["dogrulama"]
        msvc = py.get("msvc_runtime") or []
        print(f"  python : torch {d.get('torch')} (cuda={d.get('cuda')}) · transformers {d.get('transformers')} · "
              f"sentence-transformers {d.get('st')} · FTS5={'var' if d.get('fts5') else 'YOK'} · "
              f"VC++ DLL {len(msvc)}/{len(MSVC_RUNTIME_DLLLERI)}"
              + (f" · kurulum log: {py.get('log')}" if py.get("log") else ""))
    gb = f"{s['toplam'] / 1024.0:.1f}".replace(".", ",")
    print(f"  BOYUT  : veri {_mb_yaz(s['veri'])} · modeller {_mb_yaz(s['modeller'])} · "
          f"python {_mb_yaz(s['python'])} · TOPLAM {_mb_yaz(s['toplam'])} (≈ {gb} GB)")
    for u in rapor.get("uyarilar") or []:
        print(f"  uyarı  : {u}")
    dog = rapor.get("dogrulama")
    if dog is not None:
        if dog.get("tamam"):
            print(f"  doğrulama: TAMAM ({len(dog.get('kontroller') or [])} kontrol geçti)")
        else:
            print("  doğrulama: BAŞARISIZ")
            for h in dog.get("hatalar") or []:
                print(f"    - {h}")


def main(argv=None) -> int:
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(
        prog="tasinabilir_paket.py",
        description="KOVAN peteğini tek komutla taşınabilir pakete (veri + modeller + Python + BASLAT.bat) dönüştürür.")
    ap.add_argument("--kaynak", required=True, help="kaynak KOVAN petek klasörü (ör. .../spaces/aero-control)")
    ap.add_argument("--hedef", required=True, help="hedef paket klasörü (ör. .../tasınabilir/aero-control)")
    ap.add_argument("--kapsam", choices=list(KAPSAM_GECERLI), default=KAPSAM_VARSAYILAN,
                    help="tum (varsayılan): tüm eserler (kullanım/lisans etiketi bilgi amaçlı); "
                         "acik: eski davranış, yalnız kullanim=acik eserler; yerel: kimlikler.json'daki tüm eserler")
    ap.add_argument("--runtime", choices=["cpu", "cuda"], default="cpu",
                    help="torch derlemesi: cpu (varsayılan) veya cuda (cu126)")
    ap.add_argument("--model-kaynak", default=None,
                    help="HF model kökü (içinde hub/models--BAAI--bge-m3 ...); varsayılan: kovan_paths.hf_home()")
    ap.add_argument("--python-kaynak", default=None,
                    help="kopyalanacak standalone CPython 3.11 dizini (varsayılan: uv python dizini)")
    ap.add_argument("--python-kurulum", choices=["kopyala", "yok"], default="kopyala",
                    help="python/ kopyalanıp paketler kurulsun mu (varsayılan kopyala)")
    ap.add_argument("--model-kopyala", choices=["kopyala", "yok"], default="kopyala",
                    help="modeller kopyalansın mı (varsayılan kopyala)")
    ap.add_argument("--kuru", action="store_true", help="hiçbir şey yazma; plan/sayım/boyut tahmini bas")
    ap.add_argument("--uzerine-yaz", action="store_true", help="hedef doluysa silip üzerine yaz")
    ap.add_argument("--dogrula", action="store_true", help="üretimden sonra paket tutarlılığını doğrula")
    args = ap.parse_args(argv)
    t0 = time.time()
    try:
        rapor = paket_uret(
            kaynak=args.kaynak, hedef=args.hedef, kapsam=args.kapsam, runtime=args.runtime,
            model_kaynak=args.model_kaynak, python_kaynak=args.python_kaynak,
            python_kurulum=args.python_kurulum, model_kopyala=args.model_kopyala,
            kuru=args.kuru, uzerine_yaz=args.uzerine_yaz, dogrula=args.dogrula,
        )
    except PaketHatasi as e:
        print(f"hata: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("hata: kullanıcı iptal etti", file=sys.stderr)
        return 130
    except Exception as e:
        print(f"hata: beklenmeyen {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    _yazdir_rapor(rapor)
    if rapor.get("kuru"):
        return 0
    print(f"(süre {time.time() - t0:.1f} sn)")
    return 0 if rapor.get("tamam") else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KOVAN — indirilebilir ajan korpusu: SKILL.md + <slug>-korpus/ klasörü → .zip.

Ne üretir
---------
Panelin "Korpuslar" bölümü (ve bu CLI) bir KOVAN peteğinden **ajan/RAG için hazır,
kendi kendine yeterli** bir korpus kopyası çıkarır:

  <slug>-korpus.zip
  ├─ SKILL.md                 ← kökte: ajan kullanım kılavuzu ("skill": ne var, nasıl aranır, nasıl atıf verilir)
  └─ <slug>-korpus/           ← klasör: her şey içinde
       manifest.json · cleaned/<eser>/<eser>.md (+_meta.json)
       index/lexical.sqlite · index/vector/_all.meta.jsonl · index/toc.jsonl · index/entity_index.tsv
       index/space_map.json · index/fact_cards/cards.jsonl (+ cards.pages.tsv)
       outputs/logs/graph_entities_clean.jsonl · graph_edges_clean.jsonl
       arac/space_explore.py · arac/lexical_indeks.py   (stdlib; GPU'suz)
       kimlikler.json · config.yaml · README.md · SPACE_GUIDE.md

Kapsam (D27/D28/S-3)
--------------------
  * `tum` (VARSAYILAN): tüm eserler — kullanım/lisans etiketi (`kullanim`: acik/kisisel/belirsiz/mevcut)
    bilgi amaçlıdır, korpus kapsamını sınırlamaz. `kimlikler.json` varsa yalnız etiket bilgisi olarak okunur.
  * `oto`: `tum` ile aynı (eski ad; `kimlikler.json` varsa eskiden `acik`e düşerdi — artık tüm eserler).
  * `tumu`: `tum` ile aynı (eski ad).
  * `acik`: ESKİ DAVRANIŞ — yalnız `kullanim == "acik"` eserler (kimlikler.json zorunlu; kapsam dışı
    eserler hiçbir dosyaya girmez).
  * `yerel`: kimlikler.json'daki tüm eserler (eski ad; `tum` varsayılanıyla aynı kapsam, farklı not).

Güvenlik / doğrulama
--------------------
  * Filtrasyon `tasinabilir_paket.py` yardımcılarıyla (kapsam_set) yapılır: cleaned, _all.meta.jsonl,
    cards, graph, kimlikler süzülür; lexical indeks filtrelenmiş meta'dan YENİDEN kurulur.
  * Üretim sonunda zorunlu doğrulama (`dogrula`): kapsam dışı sızıntı (dosya/kitap adı, kart, graf,
    meta), kapsam dışı slug taraması (manifest/space_map/toc/entity_index/cards), şifre/yerel iz
    taraması (`test123`, `C:\\Users\\`, `D:\\kovan`, dolu API anahtarı, yerel sırlar), FTS5/lexical
    hazırlığı ve örnek arama. Başarısızsa eski korpus korunur, yeni kopya yayımlanmaz.

Yazma yeri
----------
  Varsayılan: <petek>/outputs/korpus/<slug>-korpus/ ve <slug>-korpus.zip (KOVAN_KORPUS_DIR ile kök değişir).
  Kaynak peteğe yazılmaz. Atomik yayım: önce `.tmp-...` klasörü kurulur, doğrulanır, sonra yerine geçer.

Kullanım
--------
  python scripts/korpus_paketi.py --space D:\\kovan\\spaces\\aero-control [--kapsam tum|acik|yerel|tumu|oto]
  python scripts/korpus_paketi.py --space ... --liste [--json]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

_SCRIPT_DIZINI = Path(__file__).resolve().parent
if str(_SCRIPT_DIZINI) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIZINI))

import tasinabilir_paket as tp  # noqa: E402
import lexical_indeks as lexical  # noqa: E402
from kaynak_veri import replace_dayanikli  # noqa: E402


def _tasi(kaynak, hedef):
    """Yeni yazılan klasörü Windows'ta virüs tarayıcısı bir an açık tutabilir (WinError 5): ~10 sn boyunca yeniden denenir."""
    replace_dayanikli(kaynak, hedef, (0.1, 0.3, 1, 2, 3, 4, 0))


FORMAT = "kovan-korpus/1"
GENERATOR = "korpus_paketi.py"
SON_EK = "-korpus"
AD_EN_UZUN = 24         # klasör adındaki korpus adı: eser yolları Windows'un 260 karakter sınırına sığsın
KORPUS_DIR_ENV = "KOVAN_KORPUS_DIR"
SABLON_YOLU = _SCRIPT_DIZINI.parent / "templates" / "korpus" / "SKILL.template.md"
ARAC_DOSYALARI = ("space_explore.py", "lexical_indeks.py")
KAPSAM_GECERLI = ("tum", "oto", "acik", "yerel", "tumu")
KAPSAM_VARSAYILAN = "tum"
PAYLASIM_NOT = ("'acik' kapsamı (eski davranış): yalnız kullanim == 'acik' eserler. 'mevcut' (lisansı "
                "doğrulanmadı), 'kisisel', 'belirsiz' ve tanımsız eserler bu korpusa GİRMEZ.")
PAYLASIM_TUM_NOT = ("Kapsam tum (varsayılan): tüm eserler korpustadır; kullanım/lisans etiketi "
                    "(acik/kisisel/belirsiz/mevcut) bilgi amaçlıdır, korpus kapsamını sınırlamaz (D27/D28). "
                    "Eski yalnız-açık davranış: --kapsam acik.")
# Bayatlık imzası: kaynak peteğin bu dosyalarının [boyut, mtime_ns] damgası (içerik değişince değişir).
IMZA_DOSYALARI = (
    "manifest.json", "kimlikler.json",
    "index/vector/_all.meta.jsonl",
    "index/fact_cards/cards.jsonl", "index/fact_cards/cards.pages.tsv",
    "outputs/logs/graph_entities_clean.jsonl", "outputs/logs/graph_edges_clean.jsonl",
)
_METIN_UZANTILARI = frozenset((
    ".py", ".md", ".txt", ".json", ".jsonl", ".tsv", ".yaml", ".yml", ".bat", ".env",
    ".cfg", ".ini", ".toml",
))
MAX_TABLO_SATIR = 40
_STOP = frozenset((
    "the", "and", "for", "with", "of", "to", "in", "a", "an", "on", "bir", "ve", "ile",
    "icin", "için", "bu", "da", "de", "is", "are", "as", "by", "or", "from", "at",
))


class KorpusHatasi(Exception):
    """Korpus üretiminde kullanıcıya gösterilecek net hata."""


# --------------------------------------------------------------------------- #
# Yol / ad yardımcıları
# --------------------------------------------------------------------------- #
def korpus_dizini(space) -> Path:
    """Korpus çıktı kökü: KOVAN_KORPUS_DIR ya da <petek>/outputs/korpus."""
    env = os.environ.get(KORPUS_DIR_ENV, "").strip()
    if env:
        return Path(env).expanduser()
    return Path(space).expanduser() / "outputs" / "korpus"


def _slug_baslik(space: Path) -> tuple:
    return tp._petek_slug(space), tp._petek_baslik(space)


def klasor_adi(slug: str) -> str:
    """Paket klasörünün (ve zip'in) adı; uzun korpus adı kelime sınırından kısaltılır."""
    if len(slug) > AD_EN_UZUN:
        slug = slug[:AD_EN_UZUN + 1].rpartition("-")[0] or slug[:AD_EN_UZUN]
    return slug + SON_EK


def korpus_klasor_yolu(space) -> Path:
    space = Path(space).expanduser()
    slug, _ = _slug_baslik(space)
    return korpus_dizini(space) / klasor_adi(slug)


def korpus_zip_yolu(space) -> Path:
    space = Path(space).expanduser()
    slug, _ = _slug_baslik(space)
    return korpus_dizini(space) / f"{klasor_adi(slug)}.zip"


def kaynak_imza(space) -> dict:
    """Kaynak peteğin bayatlık imzası: {göreli_yol: [boyut, mtime_ns]} (yalnız var olan dosyalar)."""
    space = Path(space)
    imza = {}
    for rel in IMZA_DOSYALARI:
        p = space / rel
        try:
            if p.is_file():
                st = p.stat()
                imza[rel] = [int(st.st_size), int(st.st_mtime_ns)]
        except OSError:
            pass
    return imza


# --------------------------------------------------------------------------- #
# Kapsam planı (D27/D28/S-3: varsayılan = tum; acik = eski isteğe bağlı filtre)
# --------------------------------------------------------------------------- #
def _fold(s) -> str:
    return str(s or "").strip().lower().replace("i̇", "i")


def _kimlikler_oku(space: Path):
    """<space>/kimlikler.json → (veri|None, eserler|None). Dosya yok/bozuksa (None, None)."""
    p = space / "kimlikler.json"
    if not p.is_file():
        return None, None
    try:
        veri = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None, None
    if not isinstance(veri, dict) or not isinstance(veri.get("eserler"), dict) or not veri["eserler"]:
        return None, None
    return veri, veri["eserler"]


def kapsam_plani(space, kapsam: str = KAPSAM_VARSAYILAN) -> dict:
    """{kapsam, islem, kapsam_set, kimlikler, paylasim, uyarilar, kapsam_notu}.

    - tum (varsayılan) / oto / tumu: tüm eserler — cleaned'daki eserler ∪ kimlikler.json'daki eserler.
      Kullanım/lisans etiketi engel değildir (yalnız bilgi); `kimlikler.json` varsa kimlikler döner.
    - acik: ESKİ davranış — yalnız `kullanim == "acik"` eserler (kimlikler.json zorunlu).
    - yerel: kimlikler.json'daki tüm eserler (eski davranış).
    """
    if kapsam not in KAPSAM_GECERLI:
        raise KorpusHatasi(f"geçersiz kapsam: {kapsam!r} ({'|'.join(KAPSAM_GECERLI)})")
    space = Path(space).expanduser()
    kimlik_p = space / "kimlikler.json"
    islem = {"oto": "tum", "tumu": "tum"}.get(kapsam, kapsam)
    uyarilar = []
    kimlikler = None
    if islem in ("acik", "yerel"):
        try:
            kapsam_set, kimlikler = tp.kapsam_eserleri(space, islem)
        except tp.PaketHatasi as e:
            raise KorpusHatasi(str(e))
        eserler = (kimlikler or {}).get("eserler") or {}
        acik = set()
        neden = {}
        for s, v in eserler.items():
            if not isinstance(v, dict):
                continue
            k = _fold(v.get("kullanim"))
            if k == "acik":
                acik.add(str(s))
            else:
                neden[k or "bilinmeyen"] = neden.get(k or "bilinmeyen", 0) + 1
        if islem == "acik":
            sirali = {k: neden[k] for k in ("mevcut", "kisisel", "belirsiz") if k in neden}
            sirali.update({k: v for k, v in sorted(neden.items()) if k not in sirali})
            disarida = max(0, len(set(eserler) - kapsam_set))
            paylasim = {
                "kapsam": "acik",
                "kapsamdaki_eser": len(kapsam_set),
                "paylasilabilir_eser": len(kapsam_set),
                "disarida": disarida,
                "disarida_neden": sirali,
                "not": PAYLASIM_NOT,
            }
            kapsam_notu = (f"açık lisanslı eserler (--kapsam acik: yalnız kullanim=acik; {len(kapsam_set)} eser; "
                           f"kaynak petekte {disarida} eser kapsam dışı bırakıldı)")
        else:
            paylasim = {
                "kapsam": "yerel",
                "kapsamdaki_eser": len(kapsam_set),
                "paylasilabilir_eser": len(kapsam_set),
                "disarida": 0,
                "disarida_neden": {},
                "not": "Yerel kapsam: kişisel/belirsiz/mevcut eserler dahil — yalnız kendi PC'niz için; paylaşmayın.",
            }
            uyarilar.append("yerel kapsam: kişisel/belirsiz/mevcut eserler dahil — bu kopyayı paylaşmayın")
            kapsam_notu = (f"yerel kopya — tüm eserler ({len(kapsam_set)} eser; kişisel/belirsiz/mevcut dahil); "
                           f"yalnız kendi kullanımınız için")
    else:  # tum (varsayılan): tüm eserler; kullanım/lisans etiketi bilgi amaçlı
        cl = space / "cleaned"
        if not cl.is_dir():
            raise KorpusHatasi(f"cleaned klasörü yok: {cl}")
        kapsam_set = {d.name for d in cl.iterdir() if d.is_dir() and (d / f"{d.name}.md").is_file()}
        if not kapsam_set:
            raise KorpusHatasi(f"cleaned içinde eser yok: {cl}")
        kimlikler, eserler = _kimlikler_oku(space)
        if eserler:
            # kimlikler.json'daki henüz işlenmemiş eserler de kapsamdadır (eksikse hata / --eksikleri-atla)
            kapsam_set |= {str(s) for s in eserler.keys()}
        paylasim = {
            "kapsam": "tum",
            "kapsamdaki_eser": len(kapsam_set),
            "paylasilabilir_eser": len(kapsam_set),
            "disarida": 0,
            "disarida_neden": {},
            "not": PAYLASIM_TUM_NOT,
        }
        kapsam_notu = (f"tüm eserler ({len(kapsam_set)} eser; kullanım/lisans etiketi bilgi amaçlıdır, "
                       f"kapsamı sınırlamaz; varsayılan kapsam tum)")
    return {
        "kapsam": paylasim["kapsam"], "islem": islem, "kapsam_set": set(kapsam_set),
        "kimlikler": kimlikler, "paylasim": paylasim, "uyarilar": uyarilar, "kapsam_notu": kapsam_notu,
    }


# --------------------------------------------------------------------------- #
# Küçük yardımcılar
# --------------------------------------------------------------------------- #
def _yaz(p: Path, metin: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(metin, encoding="utf-8", newline="\n")


def _dizin_mb(p: Path) -> float:
    toplam = 0
    for f in Path(p).rglob("*"):
        try:
            if f.is_file():
                toplam += f.stat().st_size
        except OSError:
            pass
    return round(toplam / 1048576.0, 1)


def _dosya_mb(p) -> float:
    p = Path(p)
    return round(p.stat().st_size / 1048576.0, 1) if p.is_file() else 0.0


def _sub_env() -> dict:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env.setdefault("PYTHONUTF8", "1")
    return env


def _arac_calistir(petek: Path, args: list, timeout: int = 300) -> subprocess.CompletedProcess:
    """<petek>/arac/space_explore.py <petek> <args...> (stdout/stderr metin; pycache yazmaz)."""
    return subprocess.run(
        [sys.executable, str(petek / "arac" / "space_explore.py"), str(petek), *[str(a) for a in args]],
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=_sub_env(), timeout=timeout)


def _pycache_temizle(kok: Path) -> None:
    for p in list(kok.rglob("__pycache__")):
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
    for p in list(kok.rglob("*.pyc")) + list(kok.rglob("*.pyo")):
        try:
            p.unlink()
        except OSError:
            pass


def _doldur(tpl: str, degerler: dict) -> str:
    return re.sub(r"@@([A-Z_]+)@@", lambda m: str(degerler.get(m.group(1), m.group(0))), tpl)


def _kisalt(metin: str, en_fazla_satir: int, en_fazla_kar: int) -> str:
    satirlar = (metin or "").rstrip("\n").splitlines()
    out = []
    uz = 0
    for ln in satirlar[:en_fazla_satir]:
        if uz + len(ln) + 1 > en_fazla_kar and out:
            break
        out.append(ln)
        uz += len(ln) + 1
    if len(out) < len(satirlar) or uz < len((metin or "").rstrip("\n")):
        out.append("…")
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# Örnek oturum (gerçek çıktıdan)
# --------------------------------------------------------------------------- #
def _ornek_sorgu(petek: Path, kitap: str) -> str:
    md_p = petek / "cleaned" / kitap / f"{kitap}.md"
    try:
        md = md_p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        md = ""
    kat = re.compile(r"[^\W\d_][\w'-]{2,}", re.UNICODE)
    for ln in md.splitlines():
        s = ln.strip()
        if s.startswith("#"):
            t = re.sub(r"^#+\s*", "", s)
            t = re.sub(r"[*_`#\[\]()|]", " ", t)
            kel = [w for w in kat.findall(t) if w.lower() not in _STOP]
            if len(kel) >= 2:
                return " ".join(kel[:4])
    for ln in md.splitlines():
        s = re.sub(r"<!--.*?-->", "", ln).strip()
        if len(s) >= 20 and not s.startswith(("{", "|", "```")):
            kel = [w for w in kat.findall(s) if w.lower() not in _STOP]
            if len(kel) >= 2:
                return " ".join(kel[:4])
    kel = [w for w in kitap.split("-") if w and w not in _STOP]
    return " ".join(kel[:3])


def _ornek_oturum(petek: Path, kitaplar: list) -> dict:
    """Korpusun kendi aracıyla gerçek bir arama + okuma örneği üretir (SKILL.md §5)."""
    ornek = {"soru": "", "arama": "", "okuma": "", "kitap": "", "sayfa": ""}
    if not kitaplar:
        return ornek
    ilk = kitaplar[0].get("slug") or ""
    if not ilk:
        return ornek
    sorgu = _ornek_sorgu(petek, ilk)
    if not sorgu:
        return ornek
    ornek["soru"] = sorgu
    try:
        r = _arac_calistir(petek, ["search", sorgu, "--k", "3", "--max-tokens", "700"], timeout=180)
    except Exception:
        r = None
    arama = (getattr(r, "stdout", "") or "").strip() if r is not None and getattr(r, "returncode", 1) == 0 else ""
    if not arama:
        # yedek sorgu: ikinci kitabın slug kelimeleri
        for b in kitaplar[1:4]:
            s2 = " ".join((b.get("slug") or "").split("-")[:3])
            if not s2:
                continue
            try:
                r = _arac_calistir(petek, ["search", s2, "--k", "3", "--max-tokens", "700"], timeout=180)
            except Exception:
                r = None
            arama = (getattr(r, "stdout", "") or "").strip() if r is not None and getattr(r, "returncode", 1) == 0 else ""
            if arama:
                ornek["soru"] = s2
                break
    if not arama:
        return ornek
    ornek["arama"] = _kisalt(arama, 16, 1900)
    m = re.search(r"(?m)^\s*1\.\s+\[[^\]]*\]\s+(\S+)\s+s\.(\d+)", arama)
    if m:
        kitap, sayfa = m.group(1), m.group(2)
    else:
        m2 = re.search(r"(?m)^\s*1\.\s+\[[^\]]*\]\s+(\S+)", arama)
        kitap, sayfa = (m2.group(1) if m2 else ilk), "1"
    ornek["kitap"], ornek["sayfa"] = kitap, sayfa
    try:
        r2 = _arac_calistir(petek, ["read", kitap, sayfa, "--max-tokens", "420"], timeout=120)
        okuma = (r2.stdout or "").strip() if r2.returncode == 0 else ""
    except Exception:
        okuma = ""
    ornek["okuma"] = _kisalt(okuma, 16, 1300) if okuma else "(read çıktısı alınamadı — komutu elle deneyin)"
    return ornek


# --------------------------------------------------------------------------- #
# Güvenlik taraması + doğrulama (staging klasörü üzerinde)
# --------------------------------------------------------------------------- #
def _metin_dosyalari(kok: Path):
    for p in sorted(kok.rglob("*")):
        if p.is_file() and p.suffix.lower() in _METIN_UZANTILARI:
            yield p


_EV_KULLANICI = Path.home().name or ""
_EV_KULLANICI_RX = (re.compile(r"C:(?:\\{1,2}|/)Users(?:\\{1,2}|/)" + re.escape(_EV_KULLANICI) + r"(?![\w.-])",
                               re.IGNORECASE)
                    if _EV_KULLANICI else None)


def _ev_kullanici_yolu_var(metin: str) -> bool:
    """Metinde BU makinenin kullanıcı klasörü (kullanıcı adı home.name; düz ya da ters bölüyle) geçiyor mu?"""
    return bool(_EV_KULLANICI_RX and _EV_KULLANICI_RX.search(metin))


def _korpus_sizintilari(metin: str, sirlar) -> list:
    """Korpus için sızıntı desenleri: 'C:\\Users\\' yalnız BU makinenin kullanıcısına aitse sorun sayılır.

    Başka kullanıcı adları (ör. yayınlanmış bir makalenin kod çıktısındaki 'C:\\Users\\2060x\\...') belge
    içeriğidir, sızıntı değildir; bu makinenin kullanıcı adı ('108097') zaten ayrı desenle yakalanır.
    """
    bul = tp._metin_sizinti_desenleri(metin, sirlar)
    if "C:\\Users\\" in bul and not _ev_kullanici_yolu_var(metin):
        bul = [b for b in bul if b != "C:\\Users\\"]
    return bul


def _sizinti_tara(kok: Path, skill_metni: str = "") -> list:
    """Şifre / yerel iz taraması (metin dosyaları + SKILL.md + lexical.sqlite bayt)."""
    try:
        sirlar = tp._yerel_sirlar()
    except Exception:
        sirlar = []
    sorunlar = []
    for p in _metin_dosyalari(kok):
        try:
            metin = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        bul = _korpus_sizintilari(metin, sirlar)
        if bul:
            sorunlar.append(f"{p.relative_to(kok).as_posix()}: {', '.join(bul)}")
    if skill_metni:
        bul = _korpus_sizintilari(skill_metni, sirlar)
        if bul:
            sorunlar.append(f"SKILL.md: {', '.join(bul)}")
    for ikili in (kok / "index" / "lexical.sqlite",):
        try:
            if ikili.is_file() and tp._dosyada_bayt_ara(ikili, b"test123"):
                sorunlar.append(f"{ikili.relative_to(kok).as_posix()}: test123 (ikili)")
        except OSError:
            pass
    return sorunlar


def _yasak_ad(metin: str, adlar: set) -> str | None:
    """Metinde tam sözcük olarak geçen ilk yasak ad. Süre ad sayısına bağlı değildir."""
    for m in re.finditer(r"[\w-]+", metin):
        if m.group() in adlar:
            return m.group()
    ozel = [s for s in sorted(adlar) if not re.fullmatch(r"[\w-]+", s)]       # nokta, boşluk vb. içeren adlar
    m = re.search(r"(?<![\w-])(?:" + "|".join(map(re.escape, ozel)) + r")(?![\w-])", metin) if ozel else None
    return m.group() if m else None


def dogrula(petek, kapsam_set: set, yasak_set: set | None = None, skill_metni: str = "") -> dict:
    """Korpus klasörü doğrulaması: kapsam sızıntısı + şifre/yerel iz + lexical. {tamam, kontroller, sorunlar}."""
    petek = Path(petek)
    kapsam_set = set(kapsam_set)
    yasak_set = set(yasak_set or ())
    sorunlar = []
    kontroller = {}

    def kontrol(ad: str, ok: bool, detay: str = ""):
        kontroller[ad] = {"ok": bool(ok), "detay": detay}
        if not ok:
            sorunlar.append(f"{ad}: {detay}" if detay else ad)

    # 1) cleaned klasörleri yalnız kapsam içi
    cl = petek / "cleaned"
    disk = {d.name for d in cl.iterdir() if d.is_dir()} if cl.is_dir() else set()
    kontrol("cleaned_kapsam", disk == kapsam_set,
            f"fazla={sorted(disk - kapsam_set)[:3]} eksik={sorted(kapsam_set - disk)[:3]}")

    # 2) meta: her satırın book alanı kapsam içi; satır sayısı > 0
    meta_p = petek / "index" / "vector" / "_all.meta.jsonl"
    meta_n, meta_disi = 0, 0
    try:
        with open(meta_p, encoding="utf-8") as f:
            for ln in f:
                if not ln.strip():
                    continue
                meta_n += 1
                try:
                    r = json.loads(ln)
                except Exception:
                    meta_disi += 1
                    continue
                if str(r.get("book") or "") not in kapsam_set:
                    meta_disi += 1
    except OSError:
        pass
    kontrol("meta_kapsam", meta_n > 0 and meta_disi == 0, f"satir={meta_n} kapsam_disi={meta_disi}")

    # 3) kartlar: kaynak kitapların tümü kapsam içi ve boş değil
    cards_p = petek / "index" / "fact_cards" / "cards.jsonl"
    kart_n, kart_disi = 0, 0
    if cards_p.is_file():
        with open(cards_p, encoding="utf-8") as f:
            for ln in f:
                if not ln.strip():
                    continue
                kart_n += 1
                try:
                    r = json.loads(ln)
                except Exception:
                    kart_disi += 1
                    continue
                kk = set()
                lst = r.get("kaynak_kitaplar")
                if isinstance(lst, list):
                    kk |= {str(x).strip() for x in lst if str(x).strip()}
                bs = r.get("books")
                if isinstance(bs, str):
                    kk |= {x.strip() for x in bs.split(",") if x.strip()}
                elif isinstance(bs, (list, tuple)):
                    kk |= {str(x).strip() for x in bs if str(x).strip()}
                if not kk or not (kk <= kapsam_set):
                    kart_disi += 1
    kontrol("kart_kapsam", kart_disi == 0, f"kart={kart_n} kapsam_disi={kart_disi}")

    # 4) graf: file alanı kapsam içi
    for ad, rel in (("graf_varlik", "outputs/logs/graph_entities_clean.jsonl"),
                    ("graf_iliski", "outputs/logs/graph_edges_clean.jsonl")):
        gp = petek / rel
        n, disi = 0, 0
        if gp.is_file():
            with open(gp, encoding="utf-8") as f:
                for ln in f:
                    if not ln.strip():
                        continue
                    n += 1
                    try:
                        r = json.loads(ln)
                    except Exception:
                        disi += 1
                        continue
                    if str(r.get("file") or "") not in kapsam_set:
                        disi += 1
        kontrol(f"{ad}_kapsam", disi == 0, f"satir={n} kapsam_disi={disi}")

    # 5) kapsam dışı slug taraması (index dosyalarında ad geçiyor mu)
    if yasak_set:
        hedefler = ["manifest.json", "index/space_map.json", "index/toc.jsonl", "index/entity_index.tsv",
                    "index/fact_cards/cards.jsonl", "index/fact_cards/cards.pages.tsv",
                    "outputs/logs/graph_entities_clean.jsonl", "outputs/logs/graph_edges_clean.jsonl"]
        bulunan = []
        for rel in hedefler:
            p = petek / rel
            if not p.is_file():
                continue
            try:
                metin = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            ad = _yasak_ad(metin, yasak_set)
            if ad:
                bulunan.append(f"{rel}: {ad}")
        kontrol("yasak_slug_taramasi", not bulunan, "; ".join(bulunan[:4]))

    # 6) lexical indeks
    try:
        lx_ok = bool(lexical.db_hazir_mi(petek))
    except Exception as e:
        lx_ok = False
        kontroller["lexical_hazir"] = {"ok": False, "detay": f"{type(e).__name__}: {e}"}
    if "lexical_hazir" not in kontroller:
        kontrol("lexical_hazir", lx_ok,
                "" if lx_ok else "index/lexical.sqlite güncel değil (FTS5 yok ya da imza uyuşmuyor)")
    kontrol("lexical_dosya", (petek / "index" / "lexical.sqlite").is_file())
    kontrol("arac_dosyalari", all((petek / "arac" / a).is_file() for a in ARAC_DOSYALARI))

    # 7) şifre / yerel iz
    iz = _sizinti_tara(petek, skill_metni)
    kontrol("sifre_iz_taramasi", not iz, "; ".join(iz[:4]))

    # 8) pycache / pyc yok
    artik = list(petek.rglob("__pycache__")) + list(petek.rglob("*.pyc"))
    kontrol("pycache_yok", not artik, f"{len(artik)} kalıntı")

    return {"tamam": not sorunlar, "kontroller": kontroller, "sorunlar": sorunlar}


# --------------------------------------------------------------------------- #
# Üretim
# --------------------------------------------------------------------------- #
def korpus_uret(space, kapsam: str = KAPSAM_VARSAYILAN, hedef=None, sessiz: bool = False,
                dogrula_zorunlu: bool = True, eksikleri_atla: bool = False) -> dict:
    """Korpusu üretir (staging → doğrula → atomik yayım + zip). Rapor sözlüğü döner.

    eksikleri_atla=True: kapsamdaki (ör. Collecting ile yeni eklenmiş, henüz öğütülmemiş) bir eserin
    cleaned/<eser>/<eser>.md dosyası yoksa hata vermek yerine o eserler korpusa alınmaz (uyarı yazılır);
    kalan eserlerle korpus üretilir. Varsayılan False: eksik varsa KorpusHatasi (eski davranış).
    """
    t0 = time.time()
    space = Path(space).expanduser().resolve()
    if not space.is_dir():
        raise KorpusHatasi(f"petek bulunamadı: {space}")
    src_man = {}
    try:
        m = json.loads((space / "manifest.json").read_text(encoding="utf-8"))
        src_man = m if isinstance(m, dict) else {}
    except Exception:
        src_man = {}
    slug, baslik = _slug_baslik(space)
    plan = kapsam_plani(space, kapsam)
    kapsam_set = set(plan["kapsam_set"])
    kimlikler = plan["kimlikler"]
    uyarilar = list(plan["uyarilar"])
    yasak_set = set()
    if kimlikler and isinstance(kimlikler.get("eserler"), dict):
        yasak_set = {str(s) for s in kimlikler["eserler"].keys()} - kapsam_set

    eksik = [s for s in sorted(kapsam_set) if not (space / "cleaned" / s / f"{s}.md").is_file()]
    if eksik and eksikleri_atla:
        # Henüz işlenmemiş (inbox/kuyrukta bekleyen) eserler korpusa alınmaz; işlenmiş kalanlarla üretilir.
        # Gizli değildirler: adları kapsam dışı taramasına girmez (binlerce ad taramayı saatlere çıkarır, tek kelimelik
        # bir ad da başka eserin metninde geçip paketi haksız yere reddettirirdi). Verileri zaten kapsam_set ile süzülür.
        kapsam_set -= set(eksik)
        # Uyarıya eser adları YAZILMAZ: manifest.json'a girer ve kapsam dışı slug taramasını (dogrula) takardı.
        uyarilar.append(f"{len(eksik)} eser henüz işlenmedi (cleaned/<eser>/<eser>.md yok); korpusa alınmadı")
        if not kapsam_set:
            raise KorpusHatasi("kapsamdaki eserlerin hiçbiri henüz işlenmemiş (cleaned yok): " + ", ".join(eksik[:5]))
        plan["paylasim"] = {**plan["paylasim"], "kapsamdaki_eser": len(kapsam_set),
                            "paylasilabilir_eser": len(kapsam_set)}
        if plan["kapsam"] == "acik":
            plan["kapsam_notu"] = (f"açık lisanslı eserler (--kapsam acik: yalnız kullanim=acik; {len(kapsam_set)} eser "
                                   f"korpusa alındı; {len(eksik)} eser henüz işlenmedi, korpusa alınmadı; kaynak petekte "
                                   f"{plan['paylasim'].get('disarida', 0)} eser kapsam dışı)")
        else:
            plan["kapsam_notu"] = (f"tüm eserler ({len(kapsam_set)} eser korpusa alındı; {len(eksik)} eser henüz "
                                   f"işlenmedi, korpusa alınmadı; kullanım/lisans etiketi bilgi amaçlıdır)")
    elif eksik:
        raise KorpusHatasi("kaynak petek eksik: cleaned/<eser>/<eser>.md yok: " + ", ".join(eksik[:5]))
    meta_k = space / "index" / "vector" / "_all.meta.jsonl"
    if not meta_k.is_file():
        raise KorpusHatasi(f"kaynak petek eksik: {meta_k}")
    sablon_p = SABLON_YOLU
    if not sablon_p.is_file():
        raise KorpusHatasi(f"SKILL şablonu yok: {sablon_p}")
    for ad in ARAC_DOSYALARI:
        if not (_SCRIPT_DIZINI / ad).is_file():
            raise KorpusHatasi(f"araç eksik: {_SCRIPT_DIZINI / ad}")

    kok = Path(hedef).expanduser().resolve() if hedef else korpus_dizini(space).resolve()
    if kok.is_file():
        raise KorpusHatasi(f"hedef bir dosya: {kok}")
    kok.mkdir(parents=True, exist_ok=True)
    son_ad = klasor_adi(slug)
    son_hedef = kok / son_ad
    zip_yolu = kok / f"{son_ad}.zip"
    pid = os.getpid()
    tmp_hedef = kok / f".tmp-{pid}"
    tmp_zip = zip_yolu.with_name(zip_yolu.name + f".tmp{pid}")

    def log(*a):
        if not sessiz:
            print(*a, flush=True)

    try:
        tp.yol_siniri(space / "cleaned", kapsam_set, son_hedef / "cleaned")
    except tp.PaketHatasi as e:
        raise KorpusHatasi(str(e))
    if tmp_hedef.exists():
        shutil.rmtree(tmp_hedef, ignore_errors=True)
    try:
        for d in ("cleaned", "index/vector", "index/fact_cards", "outputs/logs", "arac"):
            (tmp_hedef / d).mkdir(parents=True, exist_ok=True)

        # 1) cleaned (kapsam içi; log/pycache kopyalanmaz)
        tp.cleaned_kopyala(space / "cleaned", kapsam_set, tmp_hedef / "cleaned")
        log(f"cleaned: {len(kapsam_set)} eser")

        # 2) filtrelenmiş chunk meta
        mv = tp._meta_filtrele(meta_k, tmp_hedef / "index" / "vector" / "_all.meta.jsonl", kapsam_set)
        if mv["satir"] == 0:
            raise KorpusHatasi("kapsamda chunk yok: filtrelenmiş _all.meta.jsonl boş")
        log(f"meta: {mv['satir']} chunk")

        # 3) kartlar + sayfa önerileri
        cards_k = space / "index" / "fact_cards" / "cards.jsonl"
        kr = {"satir": 0, "adlar": set()}
        if cards_k.is_file():
            kr = tp._kart_filtrele(cards_k, tmp_hedef / "index" / "fact_cards" / "cards.jsonl", kapsam_set)
            pages_k = space / "index" / "fact_cards" / "cards.pages.tsv"
            if pages_k.is_file():
                tp._pages_filtrele(pages_k, tmp_hedef / "index" / "fact_cards" / "cards.pages.tsv",
                                   kapsam_set, kr["adlar"])
        else:
            uyarilar.append("kaynakta cards.jsonl yok; kartlar korpusa eklenmedi")
        log(f"kart: {kr['satir']}")

        # 4) graf (varlık + ilişki; kanıt metinli)
        ge = tp._graf_filtrele(space / "outputs" / "logs" / "graph_edges_clean.jsonl",
                               tmp_hedef / "outputs" / "logs" / "graph_edges_clean.jsonl", kapsam_set)
        gv = tp._graf_filtrele(space / "outputs" / "logs" / "graph_entities_clean.jsonl",
                               tmp_hedef / "outputs" / "logs" / "graph_entities_clean.jsonl", kapsam_set)
        if ge is None or gv is None:
            uyarilar.append("kaynakta graf dosyaları eksik; graf korpusa eklenmedi")
        log(f"graf: {gv['satir'] if gv else 0} varlık · {ge['satir'] if ge else 0} ilişki")

        # 5) minimal config.yaml (space_pack slug/başlık okusun)
        baslik_y = baslik.replace('"', "'")
        _yaz(tmp_hedef / "config.yaml",
             f"# KOVAN korpus kopyası — kaynak petek: {slug}\nslug: {slug}\ntitle: \"{baslik_y}\"\n")

        # 6) standart space paketi (manifest, toc, entity_index, space_map, SPACE_GUIDE, README)
        # NOT: kimlikler.json bu adımdan SONRA yazılır — space_pack kendi kapsam filtresini uygulamasın
        # (kapsam filtresi zaten yukarıda uygulandı; paket varsayılanı tum, cleande'da yalnız kapsam içi eserler var).
        sp = subprocess.run([sys.executable, str(_SCRIPT_DIZINI / "space_pack.py"), str(tmp_hedef),
                             "--kapsam", "tum"],
                            capture_output=True, text=True, encoding="utf-8", errors="replace",
                            env=_sub_env(), timeout=3 * 3600)
        if sp.returncode != 0:
            raise KorpusHatasi(f"space_pack başarısız (rc={sp.returncode}): "
                               f"{(sp.stderr or sp.stdout or '')[-400:]}")
        if kimlikler is not None:
            kim_f = tp._kimlik_filtrele(kimlikler, kapsam_set)
            _yaz(tmp_hedef / "kimlikler.json", json.dumps(kim_f, ensure_ascii=False, indent=2) + "\n")
        sp_guide = tmp_hedef / "SPACE_GUIDE.md"
        if sp_guide.is_file():
            # şablon "runtime/scripts" yolunu anar → korpus düzenine çevir
            g = sp_guide.read_text(encoding="utf-8", errors="replace")
            g2 = g.replace("`python ..\\runtime\\scripts\\space_explore.py . <komut>`",
                           "`python arac/space_explore.py . <komut>`")
            g2 = g2.replace("python ..\\runtime\\scripts\\space_explore.py .", "python arac/space_explore.py .")
            g2 = re.sub(r"Script runtime'[ıi]n `scripts/` klas[öo]r[üu]ndedir[^\n]*\n[^\n]*\n",
                        "Script bu korpusun `arac/space_explore.py` dosyasındadır:\n"
                        "`python arac/space_explore.py . <komut>` (kök argümanı `.` ya da klasör yolu).\n", g2)
            if g2 != g:
                _yaz(sp_guide, g2)
        _yaz(tmp_hedef / "README.md", _readme_metni(slug, baslik, plan))

        # 7) lexical indeks (filtrelenmiş meta'dan YENİDEN)
        try:
            lx = lexical.kur(tmp_hedef, sessiz=True, zorla=True)
        except Exception as e:
            raise KorpusHatasi(f"lexical indeks kurulamadı: {type(e).__name__}: {e}")
        if not (tmp_hedef / "index" / "lexical.sqlite").is_file():
            raise KorpusHatasi("lexical indeks kurulamadı: index/lexical.sqlite oluşmadı (sqlite FTS5?)")
        fts_ok = bool(lexical.db_hazir_mi(tmp_hedef))
        if not fts_ok:
            uyarilar.append("lexical indeks hazır doğrulanamadı (FTS5 yok) — arama yavaş BM25 yoluyla çalışır")

        # 8) araçlar (stdlib, tek dosyalar)
        for ad in ARAC_DOSYALARI:
            shutil.copyfile(_SCRIPT_DIZINI / ad, tmp_hedef / "arac" / ad)
        _pycache_temizle(tmp_hedef)

        # 9) manifest: korpus bloğu + boyutlar
        try:
            man = json.loads((tmp_hedef / "manifest.json").read_text(encoding="utf-8"))
        except Exception as e:
            raise KorpusHatasi(f"space_pack manifest.json yazmadı/okunamadı: {e}")
        counts = dict(man.get("counts") or {})
        now = datetime.now()
        uretim = now.strftime("%Y-%m-%d %H:%M")
        man["korpus"] = {
            "format": FORMAT, "generator": GENERATOR, "generated_at": now.isoformat(timespec="seconds"),
            "kapsam": plan["kapsam"], "paylasim": plan["paylasim"],
            "kaynak_petek": slug, "kaynak_manifest_generated_at": src_man.get("generated_at"),
            "kaynak_paylasim": src_man.get("paylasim"),
            "kaynak_imza": kaynak_imza(space),
            "kaynak_imza_notu": "kaynak dosyaların [boyut, mtime_ns] damgası; eşleşmiyorsa korpus bayattır (Yenile)",
            "skill": "SKILL.md", "araclar": [f"arac/{a}" for a in ARAC_DOSYALARI],
            "uyarilar": uyarilar,
        }
        # space_pack'in filtrelenmiş kopyaya göre yazdığı paylaşım notu kaynak peteğe göre anlamsız kalır
        # ("paylaşım dışı eser yok", "ham petek…"): paylaşım bloğunu ve ilgili notları kaynak görünümüyle değiştir.
        man["paylasim"] = dict(plan["paylasim"])
        man["notes"] = [n for n in (man.get("notes") or [])
                        if not ("paylaşım filtresi" in n or "paylaşmak için" in n or "Ham petek klasörü" in n)]
        man["notes"] = ([f"Kapsam: {plan['kapsam_notu']}."] + list(man["notes"]) + [
            "Bu bir KOVAN korpus indirme paketidir: ajan kullanım kılavuzu üst klasördeki (zip kökü) SKILL.md; "
            "araçlar arac/ altında → python arac/space_explore.py . overview",
        ])
        man_p = tmp_hedef / "manifest.json"
        man["sizes_mb"] = {"sources": 0.0, "cleaned": _dizin_mb(tmp_hedef / "cleaned"),
                           "index": _dizin_mb(tmp_hedef / "index"), "outputs": _dizin_mb(tmp_hedef / "outputs")}
        _yaz(man_p, json.dumps(man, ensure_ascii=False, indent=2) + "\n")

        # 10) örnek oturum (gerçek çıktı) + SKILL.md
        kitaplar = man.get("books") or []
        ornek = _ornek_oturum(tmp_hedef, kitaplar)
        tablo = []
        for b in kitaplar[:MAX_TABLO_SATIR]:
            tablo.append("| `{}` | {} | {} | {} |".format(
                b.get("slug") or "?", b.get("chunks") or 0, b.get("pages") or 0,
                round((b.get("md_bytes") or 0) / 1024)))
        if len(kitaplar) > MAX_TABLO_SATIR:
            tablo.append(f"| … +{len(kitaplar) - MAX_TABLO_SATIR} eser daha (`manifest.json` → `books`) | | | |")
        fts_notu = ("FTS5 hızlı yol etkin (`index/lexical.sqlite` güncel; `search` FTS5 MATCH + bm25 kullanır)."
                    if fts_ok else
                    "Bu Python'un sqlite3'ünde FTS5 yok/indeks hazır değil; `search` otomatik olarak yavaş "
                    "BM25 yolundan çalışır (yine doğru sonuç verir, biraz yavaştır).")
        temel = {
            "BASLIK": baslik, "SLUG": slug, "KLASOR": son_ad, "KAPSAM": plan["kapsam"], "KAPSAM_NOTU": plan["kapsam_notu"],
            "ESER_SAYISI": str(counts.get("books", len(kapsam_set))),
            "CHUNK": str(counts.get("chunks", mv["satir"])),
            "KART": str(counts.get("cards", kr["satir"])),
            "VARLIK": str(counts.get("entities", gv["satir"] if gv else 0)),
            "ILISKI": str(counts.get("relations", ge["satir"] if ge else 0)),
            "URETIM": uretim, "ESER_TABLOSU": "\n".join(tablo) if tablo else "| — | | | |",
            "ORNEK_SORU": ornek["soru"] or (kitaplar[0].get("slug") if kitaplar else slug),
            "ORNEK_ARAMA": ornek["arama"] or "(örnek arama çalıştırılamadı; komutu elle deneyin)",
            "ORNEK_OKUMA": ornek["okuma"] or "(örnek okuma çalıştırılamadı; komutu elle deneyin)",
            "ORNEK_KITAP": ornek["kitap"] or "<kitap>",
            "ORNEK_SAYFA": str(ornek["sayfa"] or "<sayfa>"),
            "FTS_NOTU": fts_notu,
            "BOYUT": str(_dizin_mb(tmp_hedef)),
            "ZIP_BOYUT": "—",
        }
        tpl = sablon_p.read_text(encoding="utf-8")
        skill = _doldur(tpl, temel)

        # 11) zorunlu doğrulama (leak + kapsam + lexical)
        tmp_hedef_temiz = True
        dog = dogrula(tmp_hedef, kapsam_set, yasak_set, skill_metni=skill)
        if not dog["tamam"] and dogrula_zorunlu:
            raise KorpusHatasi("korpus doğrulama başarısız: " + "; ".join(dog["sorunlar"][:6]))
        _pycache_temizle(tmp_hedef)  # örnek oturum space_explore çalıştırdı → pycache oluşmuş olabilir

        # 12) zip (iki geçiş: boyut SKILL.md'ye yazılır)
        def _zip_yaz(skill_metni: str) -> int:
            if tmp_zip.exists():
                tmp_zip.unlink()
            with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
                zf.writestr("SKILL.md", skill_metni.encode("utf-8"))
                for p in sorted(tmp_hedef.rglob("*")):
                    if p.is_file():
                        rel = p.relative_to(tmp_hedef).as_posix()
                        zf.write(p, f"{son_ad}/{rel}")
            return tmp_zip.stat().st_size

        boyut = _zip_yaz(skill)
        temel["ZIP_BOYUT"] = str(round(boyut / 1048576.0, 2))
        skill2 = _doldur(tpl, temel)
        if skill2 != skill:
            boyut = _zip_yaz(skill2)
            skill = skill2

        # 13) atomik yayım: eski klasörü kenara al → yeni klasörü koy → zip'i değiştir
        eski = kok / f".eski-{pid}"
        if eski.exists():
            shutil.rmtree(eski, ignore_errors=True)
        if son_hedef.exists():
            _tasi(son_hedef, eski)
        try:
            _tasi(tmp_hedef, son_hedef)
        except OSError:
            if eski.exists() and not son_hedef.exists():
                os.rename(eski, son_hedef)
            raise
        _tasi(tmp_zip, zip_yolu)
        if eski.exists():
            shutil.rmtree(eski, ignore_errors=True)
        _pycache_temizle(son_hedef)

        sure = round(time.time() - t0, 1)
        boyut_mb = round(boyut / 1048576.0, 2)
        log(f"korpus hazır: {son_hedef} · zip {boyut_mb} MB · {sure} sn")
        return {
            "tamam": True, "slug": slug, "baslik": baslik, "kapsam": plan["kapsam"],
            "eser_sayisi": len(kapsam_set), "hedef": str(son_hedef), "zip": str(zip_yolu),
            "zip_boyut_mb": boyut_mb, "sure_sn": sure,
            "counts": counts, "dosyalar": {"meta": mv["satir"], "kart": kr["satir"],
                                           "varlik": gv["satir"] if gv else 0,
                                           "iliski": ge["satir"] if ge else 0},
            "eserler": [b.get("slug") for b in kitaplar if isinstance(b, dict)],
            "uyarilar": uyarilar, "dogrulama": dog, "lexical": lx, "fts5": fts_ok,
            "ornek": {"soru": ornek["soru"], "kitap": ornek["kitap"], "sayfa": ornek["sayfa"]},
            "tmp_temiz": tmp_hedef_temiz,
        }
    except Exception:
        try:
            if tmp_hedef.exists():
                shutil.rmtree(tmp_hedef, ignore_errors=True)
        except Exception:
            pass
        try:
            if tmp_zip.exists():
                tmp_zip.unlink()
        except OSError:
            pass
        raise


def _readme_metni(slug: str, baslik: str, plan: dict) -> str:
    return (f"# {baslik}\n\n"
            f"Bu klasör bir **KOVAN korpus kopyasıdır** (`{slug}` · kapsam: `{plan['kapsam']}`).\n\n"
            f"- **Nasıl kullanılır:** üst klasördeki (zip kökü) `SKILL.md` dosyasını okuyun — ajanlar için "
            f"arama, okuma ve atıf kılavuzu.\n"
            f"- **Hızlı başlangıç:** `python arac/space_explore.py . overview` · "
            f"`python arac/space_explore.py . search \"<sorgu>\" --k 5` · "
            f"`python arac/space_explore.py . read <kitap> <sayfa>`\n"
            f"- **Kapsam notu:** {plan['kapsam_notu']}\n"
            f"- Arama için gereken her şey bu klasördedir (metinler, lexical indeks, kartlar, graf, araçlar); "
            f"CPU'da, çevrimdışı, yalnız Python 3 stdlib ile çalışır.\n")


# --------------------------------------------------------------------------- #
# Durum / listeleme (panel için; hızlı, yazma yok)
# --------------------------------------------------------------------------- #
def korpus_durum(space) -> dict:
    """Tek petek için korpus durumu (panel/liste). Hata fırlatmaz (hata alanı döner)."""
    space = Path(space).expanduser()
    try:
        slug, baslik = _slug_baslik(space)
        plan = kapsam_plani(space, "oto")
        src_man = {}
        try:
            m = json.loads((space / "manifest.json").read_text(encoding="utf-8"))
            src_man = m if isinstance(m, dict) else {}
        except Exception:
            src_man = {}
        counts = src_man.get("counts") if isinstance(src_man.get("counts"), dict) else {}
        kor_kok = korpus_dizini(space)
        klasor = kor_kok / klasor_adi(slug)
        zip_y = kor_kok / f"{klasor_adi(slug)}.zip"
        bilgi = {
            "slug": slug, "baslik": baslik, "yol": str(space), "kapsam": plan["kapsam"],
            "kapsam_notu": plan["kapsam_notu"], "uyarilar": plan["uyarilar"],
            "eser": len(plan["kapsam_set"]), "chunk": counts.get("chunks"),
            "kart": counts.get("cards"), "varlik": counts.get("entities"),
            "iliski": counts.get("relations"),
            "zip": False, "zip_boyut_mb": 0.0, "zip_zaman": None,
            "uretim": None, "guncel": False, "durum": "yok", "hata": None,
        }
        if zip_y.is_file():
            st = zip_y.stat()
            bilgi.update({"zip": True, "zip_boyut_mb": round(st.st_size / 1048576.0, 2),
                          "zip_zaman": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")})
        km = None
        mp = klasor / "manifest.json"
        if mp.is_file():
            try:
                m2 = json.loads(mp.read_text(encoding="utf-8"))
                km = m2 if isinstance(m2, dict) and isinstance(m2.get("korpus"), dict) else None
            except Exception:
                km = None
        if km:
            kb = km.get("korpus") or {}
            kc = km.get("counts") if isinstance(km.get("counts"), dict) else {}
            bilgi["uretim"] = kb.get("generated_at")
            if kc:
                bilgi.update({"eser": kc.get("books", bilgi["eser"]), "chunk": kc.get("chunks", bilgi["chunk"]),
                              "kart": kc.get("cards", bilgi["kart"]), "varlik": kc.get("entities", bilgi["varlik"]),
                              "iliski": kc.get("relations", bilgi["iliski"])})
            guncel = bool(zip_y.is_file() and kb.get("kaynak_imza") == kaynak_imza(space))
            bilgi["guncel"] = guncel
            bilgi["durum"] = "hazir" if guncel else "eski"
        return bilgi
    except Exception as e:
        return {"slug": space.name, "baslik": space.name, "yol": str(space), "kapsam": None, "eser": 0,
                "chunk": None, "kart": None, "varlik": None, "iliski": None, "zip": False,
                "zip_boyut_mb": 0.0, "zip_zaman": None, "uretim": None, "guncel": False,
                "durum": "yok", "hata": f"{type(e).__name__}: {e}"}


def korpus_petekleri(space) -> list:
    """Sunulan petekler: mevcut petek + aynı üst klasördeki diğer KOVAN petekleri (cleaned/ ya da manifest.json)."""
    try:
        space = Path(space).expanduser().resolve()
    except OSError:
        space = Path(space).expanduser()
    adaylar = []
    if space.is_dir():
        adaylar.append(space)
        try:
            for d in sorted(space.parent.iterdir(), key=lambda x: x.name.lower()):
                if d.is_dir() and d != space and ((d / "cleaned").is_dir() or (d / "manifest.json").is_file()):
                    adaylar.append(d)
        except OSError:
            pass
    return adaylar


def korpus_listesi(space) -> list:
    """Panelin 'Korpuslar' listesi: her petek için korpus_durum."""
    return [korpus_durum(d) for d in korpus_petekleri(space)]


def petek_bul(space, slug: str | None = None):
    """slug'a göre sunulan peteklerden birini bul; slug boşsa mevcut petek. Bulunamazsa None."""
    petekler = korpus_petekleri(space)
    if not slug:
        return petekler[0] if petekler else None
    slug = str(slug).strip()
    for d in petekler:
        try:
            if tp._petek_slug(d) == slug or d.name == slug:
                return d
        except Exception:
            continue
    return None


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(
        description="KOVAN — indirilebilir ajan korpusu (SKILL.md + <slug>-korpus/ → .zip; stdlib).")
    ap.add_argument("--space", required=True, help="kaynak petek klasörü")
    ap.add_argument("--kapsam", default=KAPSAM_VARSAYILAN, choices=list(KAPSAM_GECERLI),
                    help="tum (varsayılan): tüm eserler (kullanım/lisans etiketi bilgi amaçlı) | "
                         "acik (eski: yalnız kullanim=acik) | yerel | tumu/oto (tum ile aynı)")
    ap.add_argument("--hedef", default=None, help="korpus çıktı kökü (varsayılan: <petek>/outputs/korpus; "
                                                   "KOVAN_KORPUS_DIR)")
    ap.add_argument("--dogrula", action="store_true", help="doğrulamayı ayrıca yazdır (üretimde zaten zorunlu)")
    ap.add_argument("--eksikleri-atla", action="store_true",
                    help="cleaned dosyası henüz olmayan kapsam eserlerini korpusa almadan üret (kalanlarla)")
    ap.add_argument("--liste", action="store_true", help="korpusları listele (üretim yapmaz)")
    ap.add_argument("--json", action="store_true", help="raporu JSON yazdır")
    ap.add_argument("--sessiz", action="store_true")
    args = ap.parse_args(argv)
    if args.liste:
        l = korpus_listesi(args.space)
        if args.json:
            print(json.dumps(l, ensure_ascii=False, indent=2))
        else:
            for k in l:
                print(f"{k['slug']}: {k['durum']} · kapsam={k['kapsam']} · eser={k['eser']} · "
                      f"chunk={k['chunk']} · zip={k['zip_boyut_mb']} MB · {k.get('zip_zaman') or '-'}"
                      + (f" · HATA {k['hata']}" if k.get("hata") else ""))
        return 0
    try:
        rapor = korpus_uret(args.space, kapsam=args.kapsam, hedef=args.hedef, sessiz=args.sessiz,
                            eksikleri_atla=args.eksikleri_atla)
    except KorpusHatasi as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(rapor, ensure_ascii=False, indent=2))
    else:
        c = rapor["counts"]
        print(f"KOVAN korpus — {rapor['baslik']} ({rapor['slug']}) · kapsam: {rapor['kapsam']}")
        print(f"  klasör : {rapor['hedef']}")
        print(f"  zip    : {rapor['zip']} ({rapor['zip_boyut_mb']} MB)")
        print(f"  sayılar: {c.get('books')} eser · {c.get('chunks')} chunk · {c.get('cards')} kart · "
              f"{c.get('entities')} varlık · {c.get('relations')} ilişki")
        print(f"  süre   : {rapor['sure_sn']} sn · doğrulama: "
              f"{'TAMAM' if rapor['dogrulama']['tamam'] else 'HATA'} · FTS5: {rapor['fts5']}")
        for u in rapor["uyarilar"]:
            print(f"  uyarı  : {u}")
        if args.dogrula:
            for ad, k in rapor["dogrulama"]["kontroller"].items():
                print(f"    [{'OK' if k['ok'] else 'HATA'}] {ad}" + (f" — {k['detay']}" if k["detay"] else ""))
        if rapor["ornek"]["soru"]:
            print(f"  örnek  : search \"{rapor['ornek']['soru']}\" → {rapor['ornek']['kitap']} s.{rapor['ornek']['sayfa']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

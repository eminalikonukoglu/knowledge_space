"""KOVAN — Python kaynak dosyalarını sembol-bazlı Markdown'a çeviren dönüştürücü.

sources/raw/*.py (üst düzey; alt klasörler taranmaz)
  -> cleaned/<slug>/<slug>.md        (§3.2 py biçimi: <!-- s.N --> blokları, her blok ≤ 2400 kar)
     cleaned/<slug>/_meta.json       {"kind":"py","redacted":N,"symbols":N,"lines":LOC,"lang":"py"}
     cleaned/<slug>/symbols.jsonl    satır başına {no,name,type,container,line_start,line_end,signature,doc_chars,doc}

Kurallar:
  - Sembol = üst düzey `def` / `async def` / `class` + sınıfların doğrudan metotları (property,
    staticmethod, classmethod, async metot dahil). İç içe fonksiyon/sınıflar ayrı sembol DEĞİLDİR;
    üst sembolün gövdesinde kalır.
  - Satır aralığı: line_start = dekoratörün ilk satırı (varsa), yoksa def/class satırı;
    line_end = ast `end_lineno` (gövdenin son satırı).
  - `s.1` modül özeti: `# <modül>` + docstring + import listesi + üst düzey sabit ÖZETİ (60 kar).
    Hemen ardından `## Modül kodu` bloğu (8. tur): üst düzey `def`/`async def`/`class` gövdeleri ve
    modül docstring'i dışındaki TÜM kaynak satırları orijinal haliyle kod çiti içinde — `if __name__
    == "__main__":` gövdesi, top-level print/çağrılar, küçük harfli modül değişkenleri, importlar,
    yorumlar ve ALL_CAPS sabitlerin TAM değeri (60 kar kırpma yok; ≤2400 kar bloklara bölünür).
    Kod yoksa (boş/yalnız docstring'li dosya) bu blok yazılmaz. Sonra her sembol: `## <tür> <ad>
    (Lx-Ly)` (metot: `## method Sınıf.metot (Lx-Ly)`) + imza + docstring + ```python gövde.
    Sembol > 2400 kar ise ardışık `s.N, s.N+1…` bloklarına bölünür; aynı `name` her blokta
    symbols.jsonl'de ayrı satırdır, `no` tekil artar (modül özeti + modül kodu bloklarından SONRA;
    `no` = md'deki gerçek `s.N`, `read <kitap> <no>` ile birebir okunur).
  - `gizlilik_tara.redakte` import edilebiliyorsa md ve sembol doc/imzası yazılmadan önce redakte
    edilir, `meta["redacted"]` md'deki bulgu sayısıdır (modül yoksa no-op).
  - Resume: md + meta + symbols var, md mtime >= kaynak mtime ve `redo` değilse atlanır.
  - Boş dosya, ikili dosya (NUL), SyntaxError, çözülemeyen kodlama → `hata` loglanır, dosya
    atlanır, koşu ölmez; çıkış kodu 0.
  - Log: outputs/logs/kod_donustur.csv (`file,slug,status,note,at`).
  - Koşu sonunda `sembol_indeksi.yaz(space)` çağrılır (index/symbols.tsv güncel kalır).

Sadece stdlib (ast, tokenize, ...). GPU/torch/ağ yok.

Kullanım:
  python kod_donustur.py <space> [--redo]
  (space verilmezse KOVAN_SPACE / kovan_paths.space_root())
"""
from __future__ import annotations

import argparse
import ast
import csv
import io
import json
import os
import re
import sys
import time
import tokenize
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import kovan_paths as kp
except Exception:  # kovan_paths yoksa yalniz KOVAN_SPACE / arg ile calisir
    kp = None

DESTEKLENEN = (".py",)
MAX_KAR = 2400
MARKER_RE = re.compile(r"^<!--\s*s\.(\d+)\s*-->$", re.M)
_TR_MAP = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u",
                         "â": "a", "î": "i", "û": "u"})


# --------------------------------------------------------------------------- #
# Slug + kaynak okuma
# --------------------------------------------------------------------------- #
def slugify(name: str) -> str:
    """Dosya adi/kokunden ASCII slug (metin_donustur.slugify ile ayni mantik)."""
    s = (name or "").strip().lower().translate(_TR_MAP)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "belge"


def _satir_sayisi(text: str) -> int:
    """LOC: fiziksel satir sayisi (sondaki yeni satir hayalet satir sayilmaz)."""
    if not text:
        return 0
    return text.count("\n") + (1 if not text.endswith("\n") else 0)


def kaynak_oku(src) -> tuple[str, str]:
    """Kaynağı tokenize.detect_encoding ile çöz; (metin, kodlama) döndür.

    NUL baytı → ValueError("ikili dosya (NUL bayt)"). Satır sonları '\\n'e normalize edilir.
    """
    src = Path(src)
    raw = src.read_bytes()
    if b"\x00" in raw:
        raise ValueError("ikili dosya (NUL bayt)")
    if not raw:
        return "", "utf-8"
    try:
        enc, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
    except (SyntaxError, LookupError) as e:
        raise ValueError(f"kaynak kodlama cozulemedi: {e}") from e
    try:
        text = raw.decode(enc)
    except (UnicodeDecodeError, LookupError) as e:
        raise ValueError(f"kaynak {enc} ile cozulemedi: {e}") from e
    if text.startswith("\ufeff"):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text, enc


# --------------------------------------------------------------------------- #
# AST: imza, docstring, importlar, sabitler
# --------------------------------------------------------------------------- #
def _ksalt(s: str, n: int) -> str:
    s = re.sub(r"\s+", " ", (s or "")).strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def _imza(node) -> str:
    """Tek satır, dekoratörsüz imza: `def ad(arg, x=1) -> Donus` / `class Ad(Base)`."""
    try:
        if isinstance(node, ast.ClassDef):
            parcalar = [ast.unparse(b) for b in node.bases]
            for kw in getattr(node, "keywords", []) or []:
                parcalar.append(f"{kw.arg}={ast.unparse(kw.value)}" if kw.arg else f"**{ast.unparse(kw.value)}")
            s = f"class {node.name}" + (f"({', '.join(parcalar)})" if parcalar else "")
        else:
            onek = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
            try:
                arglar = ast.unparse(node.args)
            except Exception:
                arglar = ""
            s = f"{onek}{node.name}({arglar})"
            if node.returns is not None:
                try:
                    s += f" -> {ast.unparse(node.returns)}"
                except Exception:
                    pass
    except Exception:
        s = getattr(node, "name", "?")
    return _ksalt(s, 400)


def _dugum_kaydi(node, tip: str, container: str) -> dict:
    dec = getattr(node, "decorator_list", None) or []
    ls = min([d.lineno for d in dec] + [node.lineno])
    le = getattr(node, "end_lineno", None) or node.lineno
    doc = ast.get_docstring(node, clean=True) or ""
    return {
        "no": 0,
        "name": node.name,
        "type": tip,
        "container": container,
        "line_start": int(ls),
        "line_end": int(le),
        "signature": _imza(node),
        "doc_chars": len(doc),
        "doc": doc,
    }


def _semboller_agac(tree: ast.Module, dosya: str = "<string>") -> list[dict]:
    out: list[dict] = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            out.append(_dugum_kaydi(node, "def", ""))
        elif isinstance(node, ast.AsyncFunctionDef):
            out.append(_dugum_kaydi(node, "async def", ""))
        elif isinstance(node, ast.ClassDef):
            out.append(_dugum_kaydi(node, "class", ""))
            for ch in node.body:
                if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    out.append(_dugum_kaydi(ch, "method", node.name))
    for i, r in enumerate(out, 1):
        r["no"] = i
    return out


def _import_dugumleri(govde) -> list:
    """Üst düzey ifadelerdeki (try/if bloklari dahil, fonksiyon/sinif haric) Import/ImportFrom dugumleri."""
    out = []
    for node in govde:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            out.append(node)
        elif isinstance(node, ast.Try):
            out.extend(_import_dugumleri(node.body))
            for h in node.handlers:
                out.extend(_import_dugumleri(h.body))
            out.extend(_import_dugumleri(node.orelse))
            out.extend(_import_dugumleri(node.finalbody))
        elif isinstance(node, ast.If):
            out.extend(_import_dugumleri(node.body))
            out.extend(_import_dugumleri(node.orelse))
    return out


def _import_satirlari(tree: ast.Module) -> list[str]:
    out = []
    for node in _import_dugumleri(tree.body):
        if isinstance(node, ast.Import):
            for a in node.names:
                out.append("import " + a.name + (f" as {a.asname}" if a.asname else ""))
        else:
            mod = "." * node.level + (node.module or "")
            adlar = ", ".join(a.name + (f" as {a.asname}" if a.asname else "") for a in node.names)
            out.append(f"from {mod} import {adlar}")
    return out


def import_satirlari_metin(text: str) -> list[str]:
    """Metindeki üst düzey importlari kaynak satiri olarak dondur (cozulemezse [])."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    return _import_satirlari(tree)


def import_modulleri(text: str) -> list[str]:
    """Metindeki üst düzey importlarin kök modül adlari (repo import sayimi icin)."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    out = []
    for node in _import_dugumleri(tree.body):
        if isinstance(node, ast.Import):
            for a in node.names:
                kok = (a.name or "").split(".")[0]
                if kok:
                    out.append(kok)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                kok = node.module.split(".")[0]
                if kok:
                    out.append(kok)
    return out


def _sabit_ozeti(tree: ast.Module) -> list[str]:
    """Üst düzey ALL_CAPS atamalari: 'AD = deger' (deger 60 kar'a kisaltilir)."""
    sabit_re = re.compile(r"^_?[A-Z][A-Z0-9_]*$")
    out = []
    for node in tree.body:
        adlar: list[str] = []
        deger = ""
        if isinstance(node, ast.Assign):
            adlar = [t.id for t in node.targets if isinstance(t, ast.Name)]
            try:
                deger = ast.unparse(node.value)
            except Exception:
                deger = ""
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            adlar = [node.target.id]
            try:
                deger = ast.unparse(node.value)
            except Exception:
                deger = ""
        for ad in adlar:
            if ad.startswith("__") and ad.endswith("__"):
                continue
            if not sabit_re.match(ad):
                continue
            d = _ksalt(deger, 60)
            out.append(f"{ad} = {d}" if d else ad)
    return out


def _modul_icerigi(stem: str, tree: ast.Module, doc: str) -> str:
    parcalar = [f"# {stem}"]
    if doc and doc.strip():
        parcalar.append(doc.strip("\n"))
    imp = _import_satirlari(tree)
    if imp:
        parcalar.append("## Importlar\n" + "\n".join(f"- `{x}`" for x in imp))
    sabit = _sabit_ozeti(tree)
    if sabit:
        parcalar.append("## Sabitler (özet; tam değerler: Modül kodu)\n"
                        + "\n".join(f"- `{x}`" for x in sabit))
    return "\n\n".join(parcalar)


# --------------------------------------------------------------------------- #
# Modul kodu (8. tur): ust duzey calistirilabilir/atanmis ifadelerin tamami
# --------------------------------------------------------------------------- #
def _modul_kodu_metni_agac(tree: ast.Module, satirlar: list[str]) -> tuple[str, int]:
    """Üst düzey `def`/`async def`/`class` gövdeleri ve modül docstring'i dışındaki TÜM kaynak satırları.

    `if __name__ == "__main__":` gövdesi, top-level print/çağrılar, ALL_CAPS sabitlerin tam değeri,
    küçük harfli modül değişkenleri, importlar, yorumlar ve docstring dışı tüm üst düzey ifadeler
    orijinal satırlarıyla döner (yalnız boşluk/önemsiz satırlar kırpılır). Döndür: (kod, ifade_sayısı);
    kod yoksa ("", 0). Sembol tanımları ayrıca kendi bloklarında kalır (bilinçli tekrar).
    """
    n_satir = len(satirlar)
    doc_node = None
    if tree.body and isinstance(tree.body[0], ast.Expr) and isinstance(tree.body[0].value, ast.Constant) \
            and isinstance(tree.body[0].value.value, str):
        doc_node = tree.body[0]
    disla: list[tuple[int, int]] = []
    if doc_node is not None:
        ls = max(1, int(getattr(doc_node, "lineno", 1) or 1))
        le = min(n_satir, int(getattr(doc_node, "end_lineno", ls) or ls))
        disla.append((ls, le))
    ifade = 0
    for node in tree.body:
        if node is doc_node:
            continue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            dec = getattr(node, "decorator_list", None) or []
            ls = min([int(d.lineno) for d in dec] + [int(node.lineno)])
            le = int(getattr(node, "end_lineno", node.lineno) or node.lineno)
            # def/class'in hemen ustundeki bitisik yorum satirlari da tanima aittir
            while ls > 1 and satirlar[ls - 2].lstrip().startswith("#"):
                ls -= 1
            disla.append((max(1, ls), min(n_satir, le)))
        else:
            ifade += 1
    disla.sort()
    birlesik: list[tuple[int, int]] = []
    for ls, le in disla:
        if birlesik and ls <= birlesik[-1][1] + 1:
            birlesik[-1] = (birlesik[-1][0], max(birlesik[-1][1], le))
        else:
            birlesik.append((ls, le))
    kept: list[str] = []
    bosluk = False
    i = 0
    for no in range(1, n_satir + 1):
        while i < len(birlesik) and no > birlesik[i][1]:
            i += 1
        if i < len(birlesik) and birlesik[i][0] <= no <= birlesik[i][1]:
            bosluk = True
            continue
        satir = satirlar[no - 1]
        if bosluk and kept and kept[-1].strip() and satir.strip():
            kept.append("")
        bosluk = False
        kept.append(satir)
    while kept and not kept[0].strip():
        kept.pop(0)
    while kept and not kept[-1].strip():
        kept.pop()
    if not any(l.strip() and not l.lstrip().startswith("#") for l in kept):
        return "", 0
    return "\n".join(kept), ifade


def _modul_kodu_bloklari_agac(tree: ast.Module, satirlar: list[str], limit: int = MAX_KAR,
                               baslik: str = "## Modül kodu", alt: str = "") -> list[str]:
    """Modül kodunu (≤ limit) kod çiti bloklarına çevirir; kod yoksa []."""
    kod, ifade = _modul_kodu_metni_agac(tree, satirlar)
    if not kod:
        return []
    satir_say = kod.count("\n") + 1
    aciklama = (f"_(üst düzey kod: {ifade} ifade, {satir_say} satır; tam sabit değerleri, "
                f"`__main__` ve yorumlar dahil)_")
    return _kod_bloklari(baslik, "", aciklama, kod, limit, alt=alt)


def modul_kodu_bloklari(text: str, limit: int = MAX_KAR, baslik: str = "## Modül kodu",
                        alt: str = "") -> list[str]:
    """Metindeki üst düzey def/class dışı kodu ≤ limit'lik bloklara çevirir (repo_donustur kullanır).

    Döndürülen bloklar `## Modül kodu` (veya verilen baslik) + açıklama + ```python gövde biçimindedir;
    devam bloklarında başlık `· parça k` olur, kod çiti her blokta açılıp kapanır. Kod yoksa [].
    """
    metin = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    try:
        tree = ast.parse(metin)
    except (SyntaxError, ValueError):
        return []
    return _modul_kodu_bloklari_agac(tree, metin.split("\n"), limit, baslik, alt)


# --------------------------------------------------------------------------- #
# Bloklama yardimcilari (her blok <= MAX_KAR; satir sinirindan, satir uzunsa karakterden)
# --------------------------------------------------------------------------- #
def _govde_bloklari(metin: str, ilk_baslik: str = "", devam_baslik: str = "",
                    max_kar: int = MAX_KAR) -> list[str]:
    """Düz metin/satirlari <= max_kar bloklara böler; ilk blok ilk_baslik, sonrakiler devam_baslik alir."""
    metin = (metin or "").replace("\r\n", "\n").replace("\r", "\n")
    satirlar = metin.split("\n")
    while satirlar and not satirlar[-1].strip():
        satirlar.pop()
    while satirlar and not satirlar[0].strip():
        satirlar.pop(0)
    sonuc: list[str] = []
    cur: list[str] = []
    cur_uzunluk = 0

    def baslik(i: int) -> str:
        b = ilk_baslik if i == 0 else devam_baslik
        if not b:
            return ""
        sinir = max(20, max_kar - 20)
        if len(b) > sinir:
            b = b[: sinir - 1].rstrip() + "…"
        return b + "\n"

    for satir in satirlar:
        while True:
            h = baslik(len(sonuc))
            avail = max_kar - len(h) - cur_uzunluk
            gerek = len(satir) + (1 if cur else 0)
            if gerek <= avail:
                if cur:
                    cur_uzunluk += 1
                cur.append(satir)
                cur_uzunluk += len(satir)
                break
            if cur:
                sonuc.append(h + "\n".join(cur))
                cur, cur_uzunluk = [], 0
                continue
            parca_uz = max(1, max_kar - len(h))
            sonuc.append(h + satir[:parca_uz])
            satir = satir[parca_uz:]
            if not satir:
                break
    if cur:
        sonuc.append(baslik(len(sonuc)) + "\n".join(cur))
    return sonuc


def _kod_bloklari(header_base: str, sig: str, doc: str, code: str, max_kar: int = MAX_KAR,
                  alt: str = "") -> list[str]:
    """Kod sembolünü (baslik + [alt] + imza + docstring + ```python gövde) <= max_kar bloklara böler.

    Her blokta kod citi yeniden acilip kapanir; devam bloklarinda baslik `… · parça k` olur.
    """
    header_base = _ksalt(header_base, 160)
    alt = _ksalt(alt, 140)
    sig = _ksalt(sig, 400)
    kapanis = "\n```"

    def prelude_ilk(doc_md: str) -> str:
        parcalar = [header_base]
        if alt:
            parcalar.append(alt)
        if sig:
            parcalar.append(sig)
        if doc_md:
            parcalar.append(doc_md)
        parcalar.append("```python")
        return "\n".join(parcalar) + "\n"

    doc_full = (doc or "").replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    doc_md = ""
    if doc_full.strip():
        if len(prelude_ilk(doc_full)) + len(kapanis) + 200 <= max_kar:
            doc_md = doc_full
        else:
            kalan = max_kar - (len(prelude_ilk("")) - 1) - len(kapanis) - 200 - 1
            if kalan > 20:
                doc_md = doc_full[: kalan - 1].rstrip() + "…"

    def prelude(i: int) -> str:
        if i == 0:
            return prelude_ilk(doc_md)
        parcalar = [f"{header_base} · parça {i + 1}"]
        if alt:
            parcalar.append(alt)
        if sig:
            parcalar.append(sig)
        parcalar.append("```python")
        return "\n".join(parcalar) + "\n"

    satirlar = (code or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    kod_parcalari: list[str] = []
    cur: list[str] = []
    cur_uzunluk = 0
    for satir in satirlar:
        while True:
            i = len(kod_parcalari)
            avail = max_kar - len(prelude(i)) - len(kapanis) - cur_uzunluk
            gerek = len(satir) + (1 if cur else 0)
            if gerek <= avail:
                if cur:
                    cur_uzunluk += 1
                cur.append(satir)
                cur_uzunluk += len(satir)
                break
            if cur:
                kod_parcalari.append("\n".join(cur))
                cur, cur_uzunluk = [], 0
                continue
            parca_uz = max(1, avail)
            kod_parcalari.append(satir[:parca_uz])
            satir = satir[parca_uz:]
            if not satir:
                break
    if cur or not kod_parcalari:
        kod_parcalari.append("\n".join(cur))
    return [prelude(i) + g + kapanis for i, g in enumerate(kod_parcalari)]


# --------------------------------------------------------------------------- #
# Gizlilik hook'u (opsiyonel) + blok olcum
# --------------------------------------------------------------------------- #
def _gizlilik_redakte(metin: str) -> tuple[str, int]:
    """gizlilik_tara.redakte varsa uygula; yoksa/hata verirse metni aynen dondur."""
    try:
        import gizlilik_tara as gt
    except Exception:
        return metin, 0
    try:
        r = gt.redakte(metin)
        if not isinstance(r, dict):
            return metin, 0
        yeni = r.get("metin", metin)
        return (yeni if isinstance(yeni, str) else metin), int(r.get("toplam", 0) or 0)
    except Exception:
        return metin, 0


def _en_buyuk_blok(md: str) -> int:
    parts = MARKER_RE.split(md)
    bloklar = [parts[i].strip() for i in range(2, len(parts), 2)]
    return max((len(b) for b in bloklar), default=len(md))


# --------------------------------------------------------------------------- #
# Sembol cikarma + donusturme (saf; diske yazmaz)
# --------------------------------------------------------------------------- #
def sembol_cikar_metin(text: str, dosya: str = "<string>") -> list[dict]:
    """Kaynak metninden sembol listesi (no = 1..n sembol sirasi; SyntaxError yukari)."""
    tree = ast.parse(text, filename=dosya)
    return _semboller_agac(tree, dosya)


def sembol_cikar(src) -> list[dict]:
    """Python dosyasindan sembolleri cikarir: [{no,name,type,container,line_start,line_end,signature,doc_chars,doc}]."""
    src = Path(src)
    text, _enc = kaynak_oku(src)
    return sembol_cikar_metin(text, str(src))


def _eser_kur(src: Path, text: str, tree: ast.Module, limit: int) -> tuple[str, list[dict], int]:
    satirlar = text.split("\n")
    bloklar: list[str] = []
    satirlar_out: list[dict] = []
    mod_doc = ast.get_docstring(tree, clean=True) or ""
    ozet = _modul_icerigi(src.stem, tree, mod_doc)
    bloklar.extend(_govde_bloklari(ozet, "", f"# {src.stem} (devam)", limit))
    # 8. tur: modül düzeyi çalıştırılabilir/atanmış ifadeler (tam sabitler, __main__, yorumlar)
    bloklar.extend(_modul_kodu_bloklari_agac(tree, satirlar, limit))
    for sym in _semboller_agac(tree, str(src)):
        ls, le = sym["line_start"], sym["line_end"]
        kod = "\n".join(satirlar[ls - 1: le])
        etiket = f"{sym['container']}.{sym['name']}" if sym["container"] else sym["name"]
        baslik = f"## {sym['type']} {etiket} (L{ls}-L{le})"
        blks = _kod_bloklari(baslik, sym["signature"], sym["doc"], kod, limit)
        for _b in blks:
            bloklar.append(_b)
            satirlar_out.append({
                "no": len(bloklar),
                "name": sym["name"],
                "type": sym["type"],
                "container": sym["container"],
                "line_start": ls,
                "line_end": le,
                "signature": sym["signature"],
                "doc_chars": len(sym["doc"]),
                "doc": sym["doc"],
            })
    md = "\n\n".join(f"<!-- s.{i} -->\n{b}" for i, b in enumerate(bloklar, 1)) + "\n"
    return md, satirlar_out, len(bloklar)


def donustur_eser(src, slug: str = "") -> dict:
    """Tek .py dosyasini saf olarak dönüştür: {"md","meta","symbols"} (diske yazmaz)."""
    src = Path(src)
    text, _enc = kaynak_oku(src)
    tree = ast.parse(text, filename=str(src))
    md, rows, nblok, red = "", [], 0, 0
    for limit in (MAX_KAR, 2360, 2300, 2200, 2000, 1800):
        md0, rows0, nblok0 = _eser_kur(src, text, tree, limit)
        md1, red0 = _gizlilik_redakte(md0)
        if _en_buyuk_blok(md1) <= MAX_KAR or limit == 1800:
            md, rows, nblok, red = md1, rows0, nblok0, red0
            break
    if red:
        for r in rows:
            d2, _ = _gizlilik_redakte(r["doc"])
            if d2 != r["doc"]:
                r["doc"] = d2
                r["doc_chars"] = len(d2)
            s2, _ = _gizlilik_redakte(r["signature"])
            if s2 != r["signature"]:
                r["signature"] = s2
    meta = {"kind": "py", "redacted": int(red), "symbols": int(nblok),
            "lines": _satir_sayisi(text), "lang": "py"}
    return {"md": md, "meta": meta, "symbols": rows}


# --------------------------------------------------------------------------- #
# Isleyici (sources/raw/*.py -> cleaned/<slug>/...)
# --------------------------------------------------------------------------- #
def _yaz_atomik(path: Path, metin: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(metin, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _bizim_py_mi(cdir: Path) -> bool:
    """cleaned/<slug> daha once kod_donustur tarafindan uretildi mi (kind=py + symbols.jsonl)?"""
    try:
        d = json.loads((cdir / "_meta.json").read_text(encoding="utf-8"))
        return isinstance(d, dict) and d.get("kind") == "py" and (cdir / "symbols.jsonl").is_file()
    except Exception:
        return False


def _slug_ata(src: Path, kullanilan: set, pdf_sluglari: set, diger_raw: set, cleaned: Path) -> str:
    """metin_donustur._slug_ata mantigi + mevcut cleaned klasorleri (baska tur) ile cakisma yok."""
    base = slugify(src.stem)
    aday, i = base, 2
    while True:
        cdir = cleaned / aday
        if aday in kullanilan or aday in pdf_sluglari or aday in diger_raw:
            aday = f"{base}-{i}"
            i += 1
            continue
        if cdir.exists() and not _bizim_py_mi(cdir):
            aday = f"{base}-{i}"
            i += 1
            continue
        kullanilan.add(aday)
        return aday


def isle(space, redo: bool = False, sessiz: bool = False) -> dict:
    """sources/raw/*.py -> cleaned/<slug>/{<slug>.md,_meta.json,symbols.jsonl}. Sayim sozlugu dondurur."""
    space = Path(space)
    raw = space / "sources" / "raw"
    clean = space / "cleaned"
    logs = space / "outputs" / "logs"
    n = {"islenen": 0, "atlanan": 0, "hatali": 0, "semboller": 0}
    kaynaklar: list[Path] = []

    def say(msg: str) -> None:
        if not sessiz:
            print(msg, flush=True)

    if not raw.is_dir():
        say("kod_donustur: sources/raw yok, yapilacak is yok")
        return n
    try:
        kaynaklar = sorted(
            (p for p in raw.iterdir() if p.is_file() and p.suffix.lower() == ".py"),
            key=lambda p: p.name.lower())
    except OSError as e:
        say(f"kod_donustur: sources/raw okunamadi: {e}")
        return n
    if not kaynaklar:
        say("kod_donustur: donusturulecek .py yok (no-op)")
        return n

    pdf_sluglari: set = set()
    diger_raw: set = set()
    try:
        for p in raw.iterdir():
            if not p.is_file():
                continue
            ext = p.suffix.lower()
            if ext == ".pdf":
                pdf_sluglari.add(p.stem)
                pdf_sluglari.add(slugify(p.stem))
            elif ext != ".py":
                diger_raw.add(slugify(p.stem))
    except OSError:
        pass

    csv_path = logs / "kod_donustur.csv"
    csv_ok = True
    csv_f = csv_w = None
    try:
        logs.mkdir(parents=True, exist_ok=True)
        yeni = not csv_path.exists()
        csv_f = open(csv_path, "a", newline="", encoding="utf-8")
        csv_w = csv.writer(csv_f)
        if yeni:
            csv_w.writerow(["file", "slug", "status", "note", "at"])
    except OSError:
        csv_f, csv_w, csv_ok = None, None, False

    def kaydet(src_name: str, slug: str, status: str, note: str = "") -> None:
        if not csv_ok or csv_w is None:
            return
        try:
            csv_w.writerow([src_name, slug, status, note, time.strftime("%Y-%m-%d %H:%M:%S")])
            csv_f.flush()
        except OSError:
            pass

    kullanilan: set = set()
    say(f"kod_donustur: {len(kaynaklar)} kaynak (.py)")
    try:
        for idx, src in enumerate(kaynaklar, 1):
            slug = _slug_ata(src, kullanilan, pdf_sluglari, diger_raw, clean)
            hedef = clean / slug
            md_p = hedef / f"{slug}.md"
            meta_p = hedef / "_meta.json"
            sym_p = hedef / "symbols.jsonl"
            try:
                if (not redo and md_p.is_file() and meta_p.is_file() and sym_p.is_file()
                        and md_p.stat().st_size > 0
                        and md_p.stat().st_mtime >= src.stat().st_mtime):
                    n["atlanan"] += 1
                    kaydet(src.name, slug, "atlandi")
                    say(f"[{idx}/{len(kaynaklar)}] ATLA (guncel): {src.name}")
                    continue
                metin, _enc = kaynak_oku(src)
                if not metin.strip():
                    raise ValueError("bos dosya")
                eser = donustur_eser(src, slug)
                _yaz_atomik(md_p, eser["md"])
                _yaz_atomik(sym_p, "".join(json.dumps(r, ensure_ascii=False) + "\n"
                                           for r in eser["symbols"]))
                _yaz_atomik(meta_p, json.dumps(eser["meta"], ensure_ascii=False) + "\n")
                n["islenen"] += 1
                n["semboller"] += len(eser["symbols"])
                notu = f"{eser['meta']['symbols']} blok, {len(eser['symbols'])} sembol"
                kaydet(src.name, slug, "ok", notu)
                say(f"[{idx}/{len(kaynaklar)}] OK: {src.name} -> cleaned/{slug}/{slug}.md ({notu})")
            except Exception as e:  # bozuk dosya kosuyu oldurmez
                n["hatali"] += 1
                kaydet(src.name, slug, "hata", f"{type(e).__name__}: {e}")
                say(f"[{idx}/{len(kaynaklar)}] HATA {src.name}: {type(e).__name__}: {e}")
    finally:
        if csv_f is not None:
            try:
                csv_f.close()
            except OSError:
                pass

    try:
        import sembol_indeksi as _si
        _si.yaz(space)
    except Exception as e:
        say(f"kod_donustur: sembol indeksi guncellenemedi: {type(e).__name__}: {e}")

    say(f"KOD DONUSTUR: islenen={n['islenen']} atlanan={n['atlanan']} hatali={n['hatali']} "
        f"sembol={n['semboller']}")
    return n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="KOVAN Python (.py) -> sembol bazli Markdown donusturucu")
    ap.add_argument("space", nargs="?", default="",
                    help="petek kok klasoru (bos: KOVAN_SPACE / kovan_paths.space_root())")
    ap.add_argument("--redo", action="store_true", help="hedef guncel olsa bile yeniden uret")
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
    isle(space, redo=args.redo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

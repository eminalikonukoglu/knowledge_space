# -*- coding: utf-8 -*-
"""KOVAN — Hibrit toplu PDF->Markdown dönüştürücü.

Dijital PDF (metin seçilebilir, >=600 kare/sayfa VE metin kalitesi temiz) -> pypdf native
Taranmış / bozuk OCR metin katmanlı PDF -> marker_single (Surya OCR, GPU)
  - büyük taranmış PDF (>=100 sayfa) veya RAM yetersizse -> marker_dilimli.py (dilim 25,
    VLLM_GPU_MEMORY_UTILIZATION=0.60, SURYA_INFERENCE_PARALLEL=8)

sources/raw/*.pdf (rejected haric) -> cleaned/<slug>/<slug>.md
Zaten dönüştürülenleri (taze md) atlar; hata loglanır, koşu devam eder.
Çıkış kodu: 0 = tüm PDF'ler başarılı/atlandı; 2 = en az bir PDF başarısız/atlandı (hata).

Kullanım:
  py marker_runner.py [--limit N] [--redo <slug>] [--kuru-kosu]
"""
import argparse, csv, os, re, shutil, subprocess, sys, time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root()
RAW = ROOT / "sources" / "raw"
CLEAN = ROOT / "cleaned"
LOG = ROOT / "outputs" / "logs" / "marker_run.csv"

HERE = Path(__file__).resolve().parent
DILIMLI = HERE / "marker_dilimli.py"
DILIMLI_DILIM = 25
#: docs/naval_ocr.md §4.3 önerisi (12 GB VRAM + 6 GB WSL VM)
DILIMLI_ENV = {"VLLM_GPU_MEMORY_UTILIZATION": "0.60", "SURYA_INFERENCE_PARALLEL": "8"}
BUYUK_SAYFA_ESIK = 100          # bu sayfa sayısından itibaren taranmış PDF dilimli OCR'a gider
LOG_BASLIK = ["file", "minutes", "status"]
RC_HATA = 2
BASARILI_DURUMLAR = ("ok", "native-ok", "marker-ok", "dilimli-ok")

# ---------------------------------------------------------------- native kalite kapısı
# K2 kalibrasyonu (docs/butunluk_duzeltmeleri.md): 5 bozuk OCR ("native" görünen) kitap
# reddedilir, 58+ temiz native kitap + 18 yeni native PDF geçer. Ölçütler tüm metin
# üzerindendir; kar/sayfa mevcut native_quality tanımıyla ilk 15 sayfadır.
MIN_KAR_SAYFA = 600.0
MAX_UZUN_TOKEN_ORANI = 0.02      # >=22 harfli token oranı (convex-optimization ~0.008)
MAX_KARISIK_TEKIL_ORANI = 0.005  # düzeltilmiş hapax karışık harf oranı (OCR bozukluk izi)
MAX_SESSIZ5_ORANI = 0.006        # >=6 harf, 5+ ardışık sessiz harf içeren token oranı
MIN_TOKEN = 200                  # bundan az metin güvenilir değerlendirilemez
_TOKEN_RE = re.compile(r"[^\W\d_]+", re.UNICODE)
_SESSIZ5_RE = re.compile(r"[^aeiouy]{5,}", re.IGNORECASE)


def _marker_exe() -> str:
    """marker_single: once venv'in Scripts/bin dizini (sys.executable yani), sonra PATH."""
    bindir = Path(sys.executable).parent
    names = ("marker_single.exe", "marker_single") if os.name == "nt" else ("marker_single",)
    for nm in names:
        cand = bindir / nm
        if cand.exists():
            return str(cand)
    return shutil.which("marker_single") or str(bindir / names[0])


EXE = _marker_exe()
# HF_HOME kovan_paths'ten; TORCH_DEVICE alt surec baslarken kp.device() ile eklenir
# (import aninda torch yuklenmesin diye burada yok).
ENV_EXTRA = {"HF_HOME": str(kp.hf_home()),
             "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
             "HF_HUB_DISABLE_SYMLINKS_WARNING": "1"}


def subprocess_env() -> dict:
    """marker_single icin ortam: os.environ + ENV_EXTRA + TORCH_DEVICE (cuda|cpu)."""
    return {**os.environ, **ENV_EXTRA, "TORCH_DEVICE": kp.device()}


def out_md(pdf: Path) -> Path:
    return CLEAN / pdf.stem / f"{pdf.stem}.md"


# ---------------------------------------------------------------- log (başlık farkındalıklı)
def _log_durumlari(log_yol) -> list:
    """marker_run.csv satırlarını (file, status) olarak döndürür.

    Eski dosyada 4 kolonlu başlık (`file,pages,minutes,status`) ve 3 kolonlu yeni
    satırlar bir arada olabilir. Başlıkla aynı uzunluktaki satırlarda `status`
    sütunu adıyla, uyumsuz satırlarda durum son sütun kabul edilir.
    """
    p = Path(log_yol)
    if not p.exists():
        return []
    out = []
    try:
        with open(p, newline="", encoding="utf-8", errors="replace") as f:
            baslik = None
            for satir in csv.reader(f):
                if not satir or not any((c or "").strip() for c in satir):
                    continue
                ilk = (satir[0] or "").strip().casefold()
                if baslik is None and ilk == "file":
                    baslik = [(c or "").strip().casefold() for c in satir]
                    continue
                if baslik and len(satir) == len(baslik) and "status" in baslik:
                    durum = satir[baslik.index("status")]
                else:
                    durum = satir[-1] if len(satir) >= 2 else ""
                out.append(((satir[0] or "").strip(), (durum or "").strip()))
    except Exception:
        return out
    return out


def _basarili_mi(durum: str) -> bool:
    """Durum metni başarılı mı? `"ok" in durum` YANLIŞI: `cikti-yok` içinde `ok` var!

    Durumun ilk kelimesi (parantez öncesi) BASARILI_DURUMLAR içinde olmalı:
    `ok`, `native-ok`, `marker-ok`, `dilimli-ok`. `cikti-yok rc=1`, `timeout`,
    `limit-yetersiz`, `dilimli-kismi rc=2` başarısız sayılır.
    """
    d = (durum or "").strip().casefold()
    if not d:
        return False
    ilk = d.split()[0].split("(")[0].strip(";,")
    return ilk in BASARILI_DURUMLAR


def _log_ok(stem: str) -> bool:
    """marker_run.csv'de bu dosya icin basarili (ok/native-ok/marker-ok/dilimli-ok) kayit var mi?"""
    if not LOG.exists():
        return False
    try:
        for dosya, durum in _log_durumlari(LOG):
            if dosya == stem and _basarili_mi(durum):
                return True
    except Exception:
        return False
    return False


def _log_hazirla(log_yol) -> Path:
    """Log dosyasını tutarlı şemayla hazırlar.

    Yoksa/boşsa `file,minutes,status` başlığı yazar. Eski farklı başlıklı dosya
    (örn. 4 kolonlu `file,pages,minutes,status`) zaman damgalı yedeğe taşınır
    (`marker_run_eski_<ts>.csv`) ve yeni şemayla başlanır.
    """
    p = Path(log_yol)
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists() and p.stat().st_size > 0:
        try:
            with open(p, newline="", encoding="utf-8", errors="replace") as f:
                ilk = next(csv.reader(f), [])
        except Exception:
            ilk = []
        if [c.strip().casefold() for c in ilk] == LOG_BASLIK:
            return p
        damga = time.strftime("%Y%m%d_%H%M%S")
        yedek = p.with_name(f"{p.stem}_eski_{damga}{p.suffix}")
        i = 1
        while yedek.exists():
            yedek = p.with_name(f"{p.stem}_eski_{damga}_{i}{p.suffix}")
            i += 1
        os.replace(p, yedek)
    with open(p, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(LOG_BASLIK)
    return p


def done(pdf: Path) -> bool:
    """Bitti say: md mevcut, boş değil (>0 bayt) VE bayat değil (md mtime >= pdf mtime).

    Eski/bayat veya boş/kısmi md "bitti" sayılmaz; yeniden dönüştürülür.
    md hiç yoksa eski davranış korunur: log'da başarılı kayıt varsa bitti sayılır
    (md başka araçla üretilmiş/taşınmış olabilir).
    """
    md = out_md(pdf)
    try:
        if md.exists():
            st = md.stat()
            if st.st_size <= 0:
                return False
            try:
                pdf_mtime = pdf.stat().st_mtime
            except OSError:
                return True
            return st.st_mtime >= pdf_mtime
    except OSError:
        pass
    return _log_ok(pdf.stem)


def extract_pages(pdf: Path):
    """pypdf denenir; LimitReached vb. hatalarda pypdfium2'ye düşer."""
    try:
        from pypdf import PdfReader
        return [pg.extract_text() or "" for pg in PdfReader(str(pdf)).pages]
    except Exception:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(pdf))
        out = []
        for i in range(len(doc)):
            pg = doc[i]
            tp = pg.get_textpage()
            out.append(tp.get_text_range() or "")
            tp.close()
            pg.close()
        return out


def native_quality(pdf: Path) -> float:
    try:
        pages = extract_pages(pdf)
        n = min(len(pages), 15)
        return sum(len(p) for p in pages[:n]) / max(1, n)
    except Exception:
        return 0.0


def _karisik_mi(token: str) -> bool:
    """Token içinde 0-dışı büyük harften sonra küçük harf gelmesi (bozuk OCR izi).

    Örn. `PREsaples`, `AEROELASTICnY`, `equatIons`. Normal başlık/cümle başı
    büyük harfi (0. konum) sayılmaz; camelCase/Matematik gibi tekrar eden
    token'lar `karisik_tekil` ölçütünde hapax olmadıkları için elenir.
    """
    return any(ch.isupper() and i > 0 and any(x.islower() for x in token[i + 1:])
               for i, ch in enumerate(token))


def metin_skoru(sayfalar) -> dict:
    """Sayfa metinlerinden native kalite kapısı ölçütleri (saf; PDF/OCR gerektirmez).

    Dönüş sözlüğü:
      uygun (bool), skor (float = kar/sayfa), neden (str),
      kar_sayfa, token, uzun22, karisik, karisik_tekil, karisik_duzeltilmis, sessiz5
    Uygunluk: kar/sayfa >= 600 VE token >= 200 VE
      uzun22 <= 0.02, karisik_duzeltilmis <= 0.005, sessiz5 <= 0.006.

    `karisik_duzeltilmis` = (tek geçen karışık harfli token sayısı − >=22 harfli token
    sayısı) / token: boşluksuz birleşik yazım (örn. `usingMatlab`) kaynaklı CamelCase
    kirliliğini düşer; gerçek OCR bozukluğu (örn. `equatIons`, `PREsaples`) kalır.
    """
    sayfalar = [p or "" for p in (sayfalar or [])]
    ilk = sayfalar[:15]
    kar_sayfa = (sum(len(p) for p in ilk) / max(1, len(ilk))) if ilk else 0.0
    toks = _TOKEN_RE.findall("\n".join(sayfalar))
    n = len(toks)
    if n == 0:
        m = {"kar_sayfa": round(kar_sayfa, 2), "token": 0, "uzun22": 0.0, "karisik": 0.0,
             "karisik_tekil": 0.0, "karisik_duzeltilmis": 0.0, "sessiz5": 0.0}
        return {**m, "uygun": False, "skor": round(kar_sayfa, 2), "neden": "red: metin-yok"}

    sayac = Counter(toks)
    uzun = sum(1 for t in toks if len(t) >= 22)
    karisik = [t for t in toks if _karisik_mi(t)]
    karisik_tekil = sum(1 for t in set(karisik) if sayac[t] == 1)
    karisik_duzeltilmis = max(0, karisik_tekil - uzun)
    sessiz5 = sum(1 for t in toks if len(t) >= 6 and _SESSIZ5_RE.search(t))
    m = {
        "kar_sayfa": round(kar_sayfa, 2),
        "token": n,
        "uzun22": round(uzun / n, 5),
        "karisik": round(len(karisik) / n, 5),
        "karisik_tekil": round(karisik_tekil / n, 5),
        "karisik_duzeltilmis": round(karisik_duzeltilmis / n, 5),
        "sessiz5": round(sessiz5 / n, 5),
    }
    nedenler = []
    if kar_sayfa < MIN_KAR_SAYFA:
        nedenler.append(f"kar/sayfa {kar_sayfa:.0f} < {MIN_KAR_SAYFA:.0f}")
    if n < MIN_TOKEN:
        nedenler.append(f"metin-cok-kisa (token {n} < {MIN_TOKEN})")
    else:
        if m["uzun22"] > MAX_UZUN_TOKEN_ORANI:
            nedenler.append(f"uzun-token(>=22) {m['uzun22']:.4f} > {MAX_UZUN_TOKEN_ORANI}")
        if m["karisik_duzeltilmis"] > MAX_KARISIK_TEKIL_ORANI:
            nedenler.append(
                f"bozuk-OCR: karisik-duzeltilmis {m['karisik_duzeltilmis']:.4f} > "
                f"{MAX_KARISIK_TEKIL_ORANI} (ham karisik-tekil {m['karisik_tekil']:.4f})")
        if m["sessiz5"] > MAX_SESSIZ5_ORANI:
            nedenler.append(f"sessiz-yigin {m['sessiz5']:.4f} > {MAX_SESSIZ5_ORANI}")
    uygun = not nedenler
    if uygun:
        neden = (f"uygun: kar/sayfa={kar_sayfa:.0f}, uzun22={m['uzun22']:.4f}, "
                 f"karisik-duzeltilmis={m['karisik_duzeltilmis']:.4f}, sessiz5={m['sessiz5']:.4f}")
    else:
        neden = "red: " + "; ".join(nedenler)
    return {**m, "uygun": uygun, "skor": round(kar_sayfa, 2), "neden": neden}


def native_kalite(pdf: Path, sayfalar=None):
    """Native metin kalite kapısı: (uygun: bool, skor: float, neden: str).

    Metin `extract_pages(pdf)` ile çıkarılır (hazır sayfa listesi verilebilir);
    kar/sayfa ilk 15 sayfadan, bozuk-OCR göstergeleri tüm metinden hesaplanır.
    """
    try:
        if sayfalar is None:
            sayfalar = extract_pages(pdf)
        m = metin_skoru(sayfalar)
        return bool(m["uygun"]), float(m["skor"]), str(m["neden"])
    except Exception as e:
        return False, 0.0, f"red: extract-hata: {type(e).__name__}"


# ---------------------------------------------------------------- RAM korumasi (OCR)
# Taranmis PDF OCR'i (marker_single / surya) sayfa sayisiyla buyuren cok yuksek RAM kullanir:
# 420 sayfalik naval taramasinda ~7-9 GB olculdu (docs/ram_analizi.md). Bellek sikisikken
# baslatmak sureci oldurur; bu yuzden marker oncesi bos RAM kontrol edilir. Artik RAM
# yetmezse atlanmaz: dilimli OCR'a (marker_dilimli.py, 25 sayfalik dilimler) gecilir.
def _bos_ram_gb():
    """Kullanilabilir (available) RAM, GB. psutil yoksa None."""
    try:
        import psutil
        return psutil.virtual_memory().available / 1073741824.0
    except Exception:
        return None


def _sayfa_sayisi(pdf: Path) -> int:
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(pdf)).pages)
    except Exception:
        return 0


def ocr_ram_gerekli_gb(sayfa: int) -> float:
    """Taranmis PDF OCR icin kaba RAM ihtiyaci (GB): ~1.5 + 0.018*sayfa (420 s. ~ 9.1 GB)."""
    return round(1.5 + 0.018 * max(0, sayfa), 1)


def ram_yeterli(bos_gb, sayfa: int, min_ram_gb=None):
    """(yeterli: bool, gerekli_gb: float). min_ram_gb verilirse taban olarak o kullanilir."""
    gerekli = ocr_ram_gerekli_gb(sayfa)
    if min_ram_gb is not None:
        gerekli = max(gerekli, float(min_ram_gb))
    if bos_gb is None:
        return True, gerekli
    return bos_gb >= gerekli, gerekli


def _ram_guard_acik() -> bool:
    return os.environ.get("KOVAN_MARKER_RAM_GUARD", "1").strip() != "0"


def _min_ram_env():
    ham = os.environ.get("KOVAN_MARKER_MIN_RAM_GB", "").strip()
    if not ham:
        return None
    try:
        return float(ham)
    except ValueError:
        return None


def ocr_plani(pdf: Path, sayfa: int, bos_gb=None, limit_gb=None, min_ram_gb=None,
              dilimli_yol=None, marker_exe=None) -> dict:
    """OCR yolu planı (saf; süreç başlatmaz, diske yazmaz).

    Dönüş: {"yol": "marker_single"|"marker_dilimli"|"hata", "cmd": list|None,
            "env": dict, "neden": str}
      - sayfa >= BUYUK_SAYFA_ESIK (100) -> marker_dilimli (büyük taranmış PDF)
      - RAM yetersiz (limit veya boş RAM) -> marker_dilimli (eskiden atlanıyordu)
      - aksi halde marker_single
      - seçilen marker_dilimli yoksa -> yol "hata" (sessiz rc=0 yok)
    """
    pdf = Path(pdf)
    dilimli_yol = Path(dilimli_yol) if dilimli_yol is not None else DILIMLI
    yeterli, gerekli = ram_yeterli(bos_gb, sayfa, min_ram_gb)
    ram_neden = ""
    if limit_gb is not None and gerekli > float(limit_gb):
        ram_neden = (f"limit-yetersiz (gerekli ~{gerekli} GB > limit {limit_gb} GB; "
                     f"{sayfa} sayfa OCR)")
    elif not yeterli:
        ram_neden = (f"ram-yetersiz (bos {bos_gb:.1f} GB < gerekli ~{gerekli} GB; "
                     f"{sayfa} sayfa OCR)")
    buyuk = sayfa >= BUYUK_SAYFA_ESIK
    if buyuk or ram_neden:
        nedenler = []
        if buyuk:
            nedenler.append(f"buyuk-taranmis ({sayfa} >= {BUYUK_SAYFA_ESIK} sayfa)")
        if ram_neden:
            nedenler.append(ram_neden)
        if not dilimli_yol.exists():
            return {"yol": "hata", "cmd": None, "env": {},
                    "neden": f"marker_dilimli yok: {dilimli_yol}"}
        cmd = [sys.executable, str(dilimli_yol), str(pdf),
               "--out", str(out_md(pdf)), "--dilim", str(DILIMLI_DILIM)]
        env = {**subprocess_env(), **DILIMLI_ENV}
        return {"yol": "marker_dilimli", "cmd": cmd, "env": env, "neden": "; ".join(nedenler)}
    exe = marker_exe if marker_exe is not None else EXE
    cmd = [str(exe), str(pdf), "--output_dir", str(CLEAN), "--output_format", "markdown"]
    return {"yol": "marker_single", "cmd": cmd, "env": subprocess_env(), "neden": "ram-yeterli"}


def _ocr_zaman_asimi(sayfa: int, yol: str) -> int:
    """Alt süreç zaman aşımı (sn). marker_single eski sabit 3600; dilimli sayfaya göre ölçekli."""
    if yol == "marker_dilimli":
        return max(3600, 600 + 20 * max(0, sayfa))
    return 3600


def _hata_stderr_yaz(pdf: Path, on_ek: str, stderr: str) -> None:
    try:
        hedef = LOG.parent / f"{on_ek}_err_{pdf.stem}.txt"
        hedef.write_text(stderr[-4000:], encoding="utf-8")
    except Exception:
        pass


def native_extract(pdf: Path, sayfalar=None) -> None:
    """Native pypdf çıkarımı: `# slug` + her sayfa `<!-- s.N -->` bloğu (atomik yazım)."""
    pages = sayfalar if sayfalar is not None else extract_pages(pdf)
    parts = [f"# {pdf.stem}\n"]
    for i, t in enumerate(pages, 1):
        parts.append(f"\n\n<!-- s.{i} -->\n{(t or '').strip()}")
    md = out_md(pdf)
    md.parent.mkdir(parents=True, exist_ok=True)
    tmp = md.with_name(md.name + ".tmp")
    tmp.write_text("\n".join(parts), encoding="utf-8")
    os.replace(tmp, md)


def _komut_metni(cmd) -> str:
    try:
        return subprocess.list2cmdline([str(c) for c in cmd])
    except Exception:
        return " ".join(str(c) for c in cmd)


def _plan_yaz(pdf: Path, plan: dict, ms: dict, out=print) -> None:
    """--kuru-kosu: tek PDF için planlanan yolu/komutu/ortamı yazdırır (çalıştırmaz)."""
    out(f"  yol: {plan['yol']}")
    out(f"  neden: native-red ({ms.get('neden', '')}); ocr ({plan['neden']})")
    if plan.get("cmd"):
        out("  cmd: " + _komut_metni(plan["cmd"]))
        if plan["yol"] == "marker_dilimli":
            for k, v in DILIMLI_ENV.items():
                out(f"  env: {k}={v}")
        else:
            for k, v in ENV_EXTRA.items():
                out(f"  env: {k}={v}")
            out(f"  env: TORCH_DEVICE={plan['env'].get('TORCH_DEVICE', '')}")
    else:
        out("  hata: marker_dilimli yok")


def kuru_kosu(pdfs, redo: bool = False, out=print) -> int:
    """--kuru-kosu: PDF'ler için planlanan komutları yazdırır, GERÇEK OCR BAŞLATMAZ.

    Native kapı pypdf metin çıkarımıyla değerlendirilir (OCR değil); hiçbir dosya
    yazılmaz, alt süreç çalıştırılmaz.
    """
    for i, pdf in enumerate(pdfs, 1):
        if not redo and done(pdf):
            out(f"[{i}/{len(pdfs)}] ZATEN VAR: {pdf.stem}")
            continue
        sayfalar = None
        try:
            sayfalar = extract_pages(pdf)
            ms = metin_skoru(sayfalar)
            sayfa = len(sayfalar)
        except Exception as e:
            sayfa = _sayfa_sayisi(pdf)
            ms = {"uygun": False, "skor": 0.0, "kar_sayfa": 0.0,
                  "neden": f"red: extract-hata: {type(e).__name__}"}
        out(f"[{i}/{len(pdfs)}] PLAN: {pdf.stem}")
        if ms.get("uygun"):
            out("  yol: native")
            out(f"  neden: {ms['neden']}")
            continue
        guard = _ram_guard_acik()
        bos = _bos_ram_gb() if guard else None
        limit = kp.ram_limit_gb() if guard else None
        plan = ocr_plani(pdf, sayfa, bos, limit, _min_ram_env(), DILIMLI)
        _plan_yaz(pdf, plan, ms, out=out)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--redo", default="")
    ap.add_argument("--kuru-kosu", action="store_true",
                    help="planlanan komutları yazdır; OCR başlatma, hiçbir şey yazma")
    args = ap.parse_args(argv)
    pdfs = sorted(RAW.glob("*.pdf"))
    if args.redo:
        pdfs = [p for p in pdfs if p.stem == args.redo]
    elif args.limit:
        pdfs = pdfs[: args.limit]

    if args.kuru_kosu:
        return kuru_kosu(pdfs, redo=bool(args.redo))

    CLEAN.mkdir(parents=True, exist_ok=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    _log_hazirla(LOG)
    logf = open(LOG, "a", newline="", encoding="utf-8")
    wr = csv.writer(logf)
    hatali = 0
    for i, pdf in enumerate(pdfs, 1):
        if not args.redo and done(pdf):
            print(f"[{i}/{len(pdfs)}] ZATEN VAR: {pdf.stem}", flush=True)
            continue
        t0 = time.time()
        sayfalar = None
        try:
            sayfalar = extract_pages(pdf)
            ms = metin_skoru(sayfalar)
        except Exception as e:
            ms = {"uygun": False, "skor": 0.0, "kar_sayfa": 0.0,
                  "neden": f"red: extract-hata: {type(e).__name__}"}
        q = float(ms.get("kar_sayfa", 0.0) or 0.0)
        stat = ""
        if ms.get("uygun"):
            try:
                native_extract(pdf, sayfalar)
                stat = f"native-ok (kare/sayfa {q:.0f}; {ms['neden']})"
            except Exception as e:
                stat = ""
                print(f"  native hata: {type(e).__name__} -> OCR'a dusecek", flush=True)
        if not stat:
            sayfa = len(sayfalar) if sayfalar is not None else _sayfa_sayisi(pdf)
            guard = _ram_guard_acik()
            bos = _bos_ram_gb() if guard else None
            limit = kp.ram_limit_gb() if guard else None
            plan = ocr_plani(pdf, sayfa, bos, limit, _min_ram_env(), DILIMLI)
            if plan["yol"] == "hata":
                stat = f"dilimli-yok ({plan['neden']})"
                print(f"[{i}/{len(pdfs)}] HATA: {pdf.stem}: {plan['neden']}", flush=True)
            else:
                etiket = "MARKER_DILIMLI" if plan["yol"] == "marker_dilimli" else "MARKER"
                print(f"[{i}/{len(pdfs)}] {etiket}: {pdf.stem} "
                      f"(kar/sayfa={q:.0f}; {plan['neden']}; native: {ms.get('neden', '')}) ...",
                      flush=True)
                try:
                    r = subprocess.run(
                        plan["cmd"], env=plan["env"], capture_output=True, text=True,
                        timeout=_ocr_zaman_asimi(sayfa, plan["yol"]),
                        encoding="utf-8", errors="replace")
                    if plan["yol"] == "marker_dilimli":
                        if done(pdf) and r.returncode == 0:
                            stat = "dilimli-ok"
                        elif r.returncode == 2:
                            stat = "dilimli-kismi rc=2"
                        else:
                            stat = f"dilimli-hata rc={r.returncode}"
                        if stat != "dilimli-ok" and r.stderr:
                            _hata_stderr_yaz(pdf, "marker_dilimli", r.stderr)
                    else:
                        if done(pdf):
                            stat = "marker-ok"
                        else:
                            stat = f"cikti-yok rc={r.returncode}"
                            if r.stderr:
                                _hata_stderr_yaz(pdf, "marker", r.stderr)
                except subprocess.TimeoutExpired:
                    stat = "timeout"
                except OSError as e:
                    stat = f"calistirilamadi: {type(e).__name__}"
        if not _basarili_mi(stat):
            hatali += 1
        mins = round((time.time() - t0) / 60, 1)
        wr.writerow([pdf.stem, mins, stat])
        logf.flush()
        print(f"    -> {stat} ({mins} dk)", flush=True)
    logf.close()
    print(f"MARKER BITTI hata={hatali}", flush=True)
    return RC_HATA if hatali else 0


if __name__ == "__main__":
    sys.exit(main())

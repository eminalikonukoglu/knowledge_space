# -*- coding: utf-8 -*-
"""KOVAN — Hibrit toplu PDF->Markdown dönüştürücü.

Dijital PDF (metin seçilebilir, >=600 kare/sayfa VE metin kalitesi temiz) -> pypdf native
  - metin: pypdf extract_text (fallback pypdfium2)
  - tablolar: pdfplumber.extract_tables -> sayfa sonuna "### Tablolar" pipe tablo
  - gömülü görseller: pypdf page.images -> sources/figures/<slug>/s<N>_g<K>.<ext>
    + kayıtlıysa gorsel_donustur.aciklama_uret ile tasvir (varsayılan açık; 40 görsel/kitap)
  - denklemler: pypdf çıkaramaz -> denklem yoğun PDF için `--ocr-zorla <slug>` (OCR yolu)
Taranmış / bozuk OCR metin katmanlı PDF -> marker_single (Surya OCR, GPU); okumayla aynı anda, tek sunucuyu paylaşarak
  - büyük taranmış PDF (>=100 sayfa) veya RAM yetersizse -> marker_dilimli.py (dilim 25,
    VLLM_GPU_MEMORY_UTILIZATION=0.60, SURYA_INFERENCE_PARALLEL=8)

sources/raw/*.pdf (rejected haric) -> cleaned/<slug>/<slug>.md
Zaten dönüştürülenleri (taze md) atlar; `--bozuklari-dene` taze md olsa bile native_kalite
reddeden PDF'leri OCR yoluna planlar/işler. Hata loglanır, koşu devam eder.
Çıkış kodu: 0 = tüm PDF'ler başarılı/atlandı; 2 = en az bir PDF başarısız/atlandı (hata).

Ortam değişkenleri:
  KOVAN_GOMULU_GORSEL_TASVIR=0   gömülü görsel tasvirini kapatır (varsayılan açık)
  KOVAN_GOMULU_GORSEL_MAX=N      kitap başına en fazla tasvir (varsayılan 40)
  KOVAN_CEVIRME_PARALEL=N        aynı anda metne çevrilen PDF (varsayılan: işlemci ve boş belleğe göre en çok 6)

Kullanım:
  py marker_runner.py [--limit N] [--parca N] [--redo <slug>] [--ocr-zorla <slug>]
                      [--bozuklari-dene] [--kuru-kosu]

`--parca N` (S-7/D37): yalnız BEKLEYEN (done olmayan) PDF'lerden en fazla N tanesini işler;
kovan_grind convert aşaması bunu çağrı başına parça olarak kullanır (0 = eski davranış).
"""
import argparse, csv, io, os, re, shutil, subprocess, sys, threading, time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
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


def dilimli_env() -> dict:
    """marker_dilimli ortam varsayilanlari (DILIMLI_ENV); kullanicinin ortam degiskeni
    verdiyse o deger kazanir. GPU'daki baska surecler VRAM'i paylasiyorsa
    VLLM_GPU_MEMORY_UTILIZATION dusurulur (docs/naval_ocr.md: 0.85 WSL VM'ini donduruyor)."""
    return {k: str(os.environ.get(k) or v) for k, v in DILIMLI_ENV.items()}


#: Taramaların ortak sunucusu (vLLM konteyneri). Açılışı ~4,5 dk, bir makalenin okunması ~15 sn: her PDF'te yeniden
#: açılmaz; `--parca` ile sırada PDF kalıyorsa sonraki çağrıya da açık bırakılır, son grup ya da hata kapatır. Bellek değerleri docs/ocr5_kalan_4_2026-12-24.md: 6 GB'lık WSL'de sayfa önbelleği
#: açıkken ~100 sayfada donuyordu, bu ayarla aynı sunucu 900 sayfayı okudu. Sabit kapı, konteynerin adını da sabitler.
OCR_SUNUCU_KAPI = "18777"
OCR_SUNUCU_ENV = {"SURYA_INFERENCE_KEEP_ALIVE": "1", "SURYA_INFERENCE_PORT": OCR_SUNUCU_KAPI,
                  "SURYA_INFERENCE_PARALLEL": "8", "SURYA_INFERENCE_TIMEOUT_SECONDS": "240",
                  "VLLM_GPU_MEMORY_UTILIZATION": "0.45", "VLLM_EXTRA_ARGS": "--mm-processor-cache-gb 0"}


def ortak_sunucu_env() -> dict:
    """Taramalar tek sunucuyu paylaşsın diye eklenecek ortam; {} = paylaşım yok.

    Yalnız ekran kartında (vLLM). Kullanıcı sunucuyu kendisi ayarladıysa (adres, kapı, açık tutma) karışılmaz."""
    if (not str(kp.device()).startswith("cuda") or (os.environ.get("SURYA_INFERENCE_BACKEND") or "vllm") != "vllm"
            or any(os.environ.get(k) for k in ("SURYA_INFERENCE_URL", "SURYA_INFERENCE_PORT", "SURYA_INFERENCE_KEEP_ALIVE"))):
        return {}
    return {k: os.environ.get(k) or v for k, v in OCR_SUNUCU_ENV.items()}


def ortak_sunucu_kapat() -> None:
    """Ortak sunucuyu durdurur, ekran kartı belleği boşalır. Önceki, yarıda kesilmiş bir koşudan kalanı da kapatır."""
    exe = shutil.which(os.environ.get("SURYA_CONTAINER_RUNTIME") or "docker") or shutil.which("podman")
    if exe:
        try:
            subprocess.run([exe, "stop", f"surya-vllm-{OCR_SUNUCU_KAPI}"], capture_output=True, timeout=90)
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"UYARI: tarama sunucusu kapatilamadi: {type(e).__name__}", flush=True)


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
              dilimli_yol=None, marker_exe=None, zorla: bool = False) -> dict:
    """OCR yolu planı (saf; süreç başlatmaz, diske yazmaz).

    Dönüş: {"yol": "marker_single"|"marker_dilimli"|"hata", "cmd": list|None,
            "env": dict, "neden": str}
      - sayfa >= BUYUK_SAYFA_ESIK (100) -> marker_dilimli (büyük taranmış PDF)
      - RAM yetersiz (limit veya boş RAM) -> marker_dilimli (eskiden atlanıyordu)
      - aksi halde marker_single
      - seçilen marker_dilimli yoksa -> yol "hata" (sessiz rc=0 yok)
      - zorla=True (`--ocr-zorla`): native metin temiz olsa bile OCR planı; neden'e
        "ocr-zorla" eklenir.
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
        if zorla:
            nedenler.append("ocr-zorla")
        if buyuk:
            nedenler.append(f"buyuk-taranmis ({sayfa} >= {BUYUK_SAYFA_ESIK} sayfa)")
        if ram_neden:
            nedenler.append(ram_neden)
        if not dilimli_yol.exists():
            return {"yol": "hata", "cmd": None, "env": {},
                    "neden": f"marker_dilimli yok: {dilimli_yol}"}
        cmd = [sys.executable, str(dilimli_yol), str(pdf),
               "--out", str(out_md(pdf)), "--dilim", str(DILIMLI_DILIM)]
        env = {**subprocess_env(), **dilimli_env()}
        return {"yol": "marker_dilimli", "cmd": cmd, "env": env, "neden": "; ".join(nedenler)}
    exe = marker_exe if marker_exe is not None else EXE
    cmd = [str(exe), str(pdf), "--output_dir", str(CLEAN), "--output_format", "markdown"]
    return {"yol": "marker_single", "cmd": cmd, "env": subprocess_env(),
            "neden": "ocr-zorla; ram-yeterli" if zorla else "ram-yeterli"}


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


# ---------------------------------------------------------------- yapısal native çıkarım (tablo/görsel)
# Native pypdf yolu düz metindir; ek olarak pdfplumber tabloları ve pypdf gömülü görselleri
# çıkarılır. Denklemler native çıkarılamaz (OCR/marker yolu: --ocr-zorla).
TABLO_BASLIK = "### Tablolar"
GORSEL_TASVIR_ENV = "KOVAN_GOMULU_GORSEL_TASVIR"
GORSEL_MAX_ENV = "KOVAN_GOMULU_GORSEL_MAX"
GORSEL_PARALEL = 8
NATIVE_PARALEL = 6              # ayni anda metin katmanindan cevrilen PDF
OCR_RAM_PAYI = 3.0              # GB: ayni anda yuruyen tarama (OCR) icin ayrilir
NATIVE_RAM = 1.0                # GB: okuma sureci basina; olculen tepe 0,1-1,4 GB, hepsi ayni anda tepede olmaz
GORSEL_TASVIR_VARSAYILAN_MAX = 40
GORSEL_MIN_KENAR = 64           # herhangi bir kenarı bundan küçük görseller atlanır


def _gomulu_gorsel_tasvir_acik() -> bool:
    """KOVAN_GOMULU_GORSEL_TASVIR: varsayılan açık; 0/false/off/hayir kapatır."""
    ham = os.environ.get(GORSEL_TASVIR_ENV, "1").strip().casefold()
    return ham not in ("0", "false", "off", "no", "hayir", "hayır")


def _gomulu_gorsel_max() -> int:
    """KOVAN_GOMULU_GORSEL_MAX: kitap başına en fazla tasvir (varsayılan 40)."""
    ham = os.environ.get(GORSEL_MAX_ENV, "").strip()
    if not ham:
        return GORSEL_TASVIR_VARSAYILAN_MAX
    try:
        return max(0, int(ham))
    except ValueError:
        return GORSEL_TASVIR_VARSAYILAN_MAX


def _hucre_temizle(hucre) -> str:
    """Tablo hücresi: satır sonu/boşluk -> tek boşluk; `|` -> `\\|`."""
    if hucre is None:
        return ""
    s = str(hucre).replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s.replace("|", "\\|")


def tablolari_md(rows) -> str:
    """pdfplumber tablo satırlarını (list[list[str|None]]) pipe tabloya çevirir.

    - Hücrelerde `\\n`/boşluk -> tek boşluk, `|` -> `\\|` (kaçış).
    - Tamamen boş satırlar atılır; satır sonundaki boş hücreler kırpılır.
    - En az 2 satır x 2 sütun değilse "" döner (tek satır/sütun tablo yazılmaz).
    - İlk satır başlık kabul edilir; `| a | b |` + `| --- | --- |` + satırlar.
    """
    if not rows:
        return ""
    temiz = []
    for satir in rows:
        if satir is None:
            continue
        if not isinstance(satir, (list, tuple)):
            satir = [satir]
        hucreler = [_hucre_temizle(c) for c in satir]
        while hucreler and hucreler[-1] == "":
            hucreler.pop()
        if not hucreler or all(c == "" for c in hucreler):
            continue
        temiz.append(hucreler)
    if len(temiz) < 2:
        return ""
    genislik = max(len(r) for r in temiz)
    if genislik < 2:
        return ""
    temiz = [r + [""] * (genislik - len(r)) for r in temiz]

    def _satir(r):
        return "| " + " | ".join(r) + " |"

    out = [_satir(temiz[0]), "| " + " | ".join(["---"] * genislik) + " |"]
    out.extend(_satir(r) for r in temiz[1:])
    return "\n".join(out)


def tablolari_cikar(pdf: Path):
    """pdfplumber ile sayfa başına tablolar: [[tablo, ...], ...] (1. eleman 1. sayfa).

    pdfplumber yoksa veya çıkarma hata verirse [] döner (native_extract metni aynen yazar).
    """
    try:
        import pdfplumber
    except Exception:
        return []
    try:
        with pdfplumber.open(str(pdf)) as pdfp:
            sonuc = []
            for sayfa in pdfp.pages:
                try:
                    tablolar = sayfa.extract_tables() or []
                except Exception:
                    tablolar = []
                sonuc.append([t for t in tablolar if t])
                sayfa.close()           # sayfa nesneleri bellekte birikmesin
            return sonuc
    except Exception:
        return []


def _gorsel_bicim(pil, img, ham: bytes):
    """(uzantı, bayt): png/jpg; bilinmeyen/egzotik biçim PIL ile PNG'ye çevrilir."""
    fmt = (getattr(pil, "format", None) or "").upper()
    ad = (getattr(img, "name", "") or "").lower()
    if fmt in ("JPEG", "JPG"):
        return "jpg", ham
    if fmt == "PNG":
        return "png", ham
    if not fmt:
        if ad.endswith((".jpg", ".jpeg")):
            return "jpg", ham
        if ad.endswith(".png"):
            return "png", ham
    try:
        im = pil
        if im.mode not in ("RGB", "RGBA", "L", "P"):
            im = im.convert("RGB")
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return "png", buf.getvalue()
    except Exception:
        return None, None


def gorselleri_cikar(pdf: Path, slug: str) -> dict:
    """pypdf `page.images` ile gömülü görselleri `sources/figures/<slug>/` altına kaydeder.

    Dönüş: {sayfa_no (1-tabanlı): [{"etiket","goreli","yol","w","h","ext"}, ...]}
    - Dosya adı: `s<N>_g<K>.<png|jpg>` (N sayfa 1-tabanlı, K o sayfadaki kaydedilen görsel sırası).
    - Herhangi bir kenarı < 64 px veya bozuk (PIL açılamayan/boş bayt) görseller atlanır.
    - pypdf yoksa/PDF açılamazsa {} döner (çökme yok).
    """
    try:
        from pypdf import PdfReader
    except Exception:
        return {}
    try:
        okuyucu = PdfReader(str(pdf))
    except Exception:
        return {}
    hedef_dizin = ROOT / "sources" / "figures" / slug
    sonuc = {}
    for sayfa_no, sayfa in enumerate(okuyucu.pages, 1):
        try:
            gorseller = list(sayfa.images)
        except Exception:
            continue
        kayitlar = []
        g = 0
        for img in gorseller:
            try:
                pil = img.image
                if pil is None:
                    continue
                w, h = pil.size
                if min(int(w), int(h)) < GORSEL_MIN_KENAR:
                    continue
                ham = img.data
                if not isinstance(ham, (bytes, bytearray)) or not ham:
                    continue
                ext, bayt = _gorsel_bicim(pil, img, bytes(ham))
                if not ext or not bayt:
                    continue
                g += 1
                ad = f"s{sayfa_no}_g{g}.{ext}"
                goreli = f"sources/figures/{slug}/{ad}"
                yol = hedef_dizin / ad
                hedef_dizin.mkdir(parents=True, exist_ok=True)
                yol.write_bytes(bayt)
                kayitlar.append({"etiket": f"s{sayfa_no}-g{g}", "goreli": goreli,
                                 "yol": yol, "w": int(w), "h": int(h), "ext": ext})
            except Exception:
                continue
        if kayitlar:
            sonuc[sayfa_no] = kayitlar
    return sonuc


def _tasvir_redakte(metin: str) -> str:
    """Görsel tasvirini gizlilik süzgecinden geçirir (modül varsa; yoksa aynen)."""
    try:
        import gizlilik_tara
        sonuc = gizlilik_tara.redakte(metin)
        return sonuc.get("metin", metin)
    except Exception:
        return metin


def _gorsel_tasvir_uret(yol: Path):
    """gorsel_donustur.aciklama_uret'i lazy çağırır; hata/boşsa "" döner (istisna yok)."""
    try:
        import gorsel_donustur
        sonuc = gorsel_donustur.aciklama_uret(Path(yol))
    except Exception:
        return ""
    if not isinstance(sonuc, dict) or sonuc.get("hata"):
        return ""
    metin = re.sub(r"\s+", " ", str(sonuc.get("metin") or "")).strip()
    if not metin:
        return ""
    return _tasvir_redakte(metin)


def native_extract(pdf: Path, sayfalar=None) -> None:
    """Native çıkarım: `# slug` + her sayfa `<!-- s.N -->` bloğu (atomik yazım).

    Sayfa bloğu = metin + (varsa) `### Tablolar` pipe tabloları + (varsa) gömülü görseller.
    Tablolar `pdfplumber.extract_tables` ile, görseller pypdf `page.images` ile çıkarılır
    (`sources/figures/<slug>/s<N>_g<K>.<ext>`); tasvir `gorsel_donustur.aciklama_uret` ile
    yapılır (lazy; `KOVAN_GOMULU_GORSEL_TASVIR=0` kapatır, `KOVAN_GOMULU_GORSEL_MAX` =
    kitap başına en fazla tasvir, varsayılan 40). Araç yoksa/hatalıysa metin aynen kalır.
    """
    pages = sayfalar if sayfalar is not None else extract_pages(pdf)
    slug = pdf.stem
    tablolar = tablolari_cikar(pdf)
    try:
        gomulu = gorselleri_cikar(pdf, slug)
    except Exception:
        gomulu = {}
    tasvir_acik = _gomulu_gorsel_tasvir_acik()
    # tasvirler birlikte istenir: her biri 10-30 sn süren ağ beklemesidir, sırayla istenince çevirme saatler alır
    sirali = [k for i in range(1, len(pages) + 1) for k in gomulu.get(i, ())][:_gomulu_gorsel_max()] if tasvir_acik else []
    with ThreadPoolExecutor(GORSEL_PARALEL) as havuz:
        tasvirler = dict(zip((k["etiket"] for k in sirali), havuz.map(lambda k: _gorsel_tasvir_uret(k["yol"]), sirali)))

    parts = [f"# {slug}\n"]
    for i, t in enumerate(pages, 1):
        bolumler = []
        metin = (t or "").strip()
        if metin:
            bolumler.append(metin)
        if i - 1 < len(tablolar) and tablolar[i - 1]:
            md_tablolar = [md for md in (tablolari_md(tb) for tb in tablolar[i - 1]) if md]
            if md_tablolar:
                bolumler.append(TABLO_BASLIK + "\n" + "\n\n".join(md_tablolar))
        if i in gomulu:
            satirlar = []
            for k in gomulu[i]:
                tasvir = tasvirler.get(k["etiket"])
                if tasvir:
                    satirlar.append(f"**Görsel {k['etiket']}:** "
                                    f"({k['w']}x{k['h']}, {k['goreli']}) — {tasvir}")
                else:
                    satirlar.append(f"[görsel: {k['etiket']} ({k['w']}x{k['h']})]")
            if satirlar:
                bolumler.append("\n\n".join(satirlar))
        parts.append(f"\n\n<!-- s.{i} -->\n" + "\n\n".join(bolumler))
    md = out_md(pdf)
    md.parent.mkdir(parents=True, exist_ok=True)
    tmp = md.with_name(md.name + ".tmp")
    tmp.write_text(_yazilabilir("\n".join(parts)), encoding="utf-8")
    os.replace(tmp, md)


def _yazilabilir(metin: str) -> str:
    """PDF'ten iki yarım (surrogate) olarak gelen karakterleri birleştirir, eşi olmayanı U+FFFD yapar.

    UTF-8 yarım karakteri yazamaz: metni sağlam PDF'ler bu yüzden dakikalar süren OCR'a düşüyordu.
    """
    return metin.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _komut_metni(cmd) -> str:
    try:
        return subprocess.list2cmdline([str(c) for c in cmd])
    except Exception:
        return " ".join(str(c) for c in cmd)


def _plan_yaz(pdf: Path, plan: dict, ms: dict, out=print) -> None:
    """--kuru-kosu: tek PDF için planlanan yolu/komutu/ortamı yazdırır (çalıştırmaz)."""
    out(f"  yol: {plan['yol']}")
    native_etiket = "native-uygun" if ms.get("uygun") else "native-red"
    out(f"  neden: {native_etiket} ({ms.get('neden', '')}); ocr ({plan['neden']})")
    if plan.get("cmd"):
        out("  cmd: " + _komut_metni(plan["cmd"]))
        if plan["yol"] == "marker_dilimli":
            for k, v in dilimli_env().items():
                out(f"  env: {k}={v}")
        else:
            for k, v in ENV_EXTRA.items():
                out(f"  env: {k}={v}")
            out(f"  env: TORCH_DEVICE={plan['env'].get('TORCH_DEVICE', '')}")
    else:
        out("  hata: marker_dilimli yok")


def _bozuk_ocr_karari(pdf: Path):
    """`--bozuklari-dene`: native_kalite(pdf) sonucu -> (uygun, skor, neden).

    Yalnız **bozuk metin katmanı** olan PDF'ler (neden `bozuk-OCR`/karisik/sessiz vb.)
    OCR yoluna alınır. `metin-yok` (taranmış PDF; metin katmanı hiç yok) ve md taze ise
    md zaten OCR çıktısı varsayılır -> "dokunma" (uygun=True) döner ("ZATEN VAR").
    Taranmış PDF'yi yine de OCR'a zorlamak için `--ocr-zorla <slug>` / `--redo <slug>`.
    """
    try:
        uygun, skor, neden = native_kalite(pdf)
        uygun, skor, neden = bool(uygun), float(skor or 0.0), str(neden or "")
        if not uygun and "metin-yok" in neden:
            return True, skor, neden
        return uygun, skor, neden
    except Exception as e:
        return False, 0.0, f"red: native-kalite-hata: {type(e).__name__}"


def kuru_kosu(pdfs, redo: bool = False, out=print, ocr_zorla: str = "",
              bozuklari_dene: bool = False) -> int:
    """--kuru-kosu: PDF'ler için planlanan komutları yazdırır, GERÇEK OCR BAŞLATMAZ.

    Native kapı pypdf metin çıkarımıyla değerlendirilir (OCR değil); hiçbir dosya
    yazılmaz, alt süreç çalıştırılmaz.
    - bozuklari_dene: md taze olsa bile native_kalite reddeden PDF için OCR planı üretir.
    - ocr_zorla: bu slug için md taze/native temiz olsa bile OCR planı zorlar.
    """
    for i, pdf in enumerate(pdfs, 1):
        zorla = bool(ocr_zorla) and pdf.stem == ocr_zorla
        if not redo and not zorla and done(pdf):
            if not bozuklari_dene:
                out(f"[{i}/{len(pdfs)}] ZATEN VAR: {pdf.stem}")
                continue
            uygun, skor, neden = _bozuk_ocr_karari(pdf)
            if uygun:
                out(f"[{i}/{len(pdfs)}] ZATEN VAR: {pdf.stem}")
                continue
            sayfa = _sayfa_sayisi(pdf)
            ms = {"uygun": False, "skor": skor, "kar_sayfa": skor, "neden": neden}
            out(f"[{i}/{len(pdfs)}] PLAN: {pdf.stem}")
            guard = _ram_guard_acik()
            bos = _bos_ram_gb() if guard else None
            limit = kp.ram_limit_gb() if guard else None
            plan = ocr_plani(pdf, sayfa, bos, limit, _min_ram_env(), DILIMLI)
            _plan_yaz(pdf, plan, ms, out=out)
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
        if ms.get("uygun") and not zorla:
            out("  yol: native")
            out(f"  neden: {ms['neden']}")
            continue
        guard = _ram_guard_acik()
        bos = _bos_ram_gb() if guard else None
        limit = kp.ram_limit_gb() if guard else None
        plan = ocr_plani(pdf, sayfa, bos, limit, _min_ram_env(), DILIMLI, zorla=zorla)
        _plan_yaz(pdf, plan, ms, out=out)
    return 0


def _native_paralel(n: int) -> int:
    """Aynı anda metne çevrilecek PDF: işlemcinin dörtte biri, taramanın payı düşülen boş belleğin NATIVE_RAM'ına bir süreç,
    en çok NATIVE_PARALEL."""
    elle = os.environ.get("KOVAN_CEVIRME_PARALEL", "").strip()
    if elle.isdigit():
        return max(1, min(int(elle), n))
    bos = _bos_ram_gb()
    return max(1, min(NATIVE_PARALEL, n, (os.cpu_count() or 1) // 4, int((bos - OCR_RAM_PAYI) // NATIVE_RAM) if bos is not None else 1))


def _native_dene(pdf: Path, zorla: bool = False) -> tuple:
    """Tek PDF'i metin katmanından çevirir: (durum, metin skoru, sayfa sayısı, sn). Durum boşsa OCR gerekir."""
    t0, stat, sayfalar = time.time(), "", None
    try:
        sayfalar = extract_pages(pdf)
        ms = metin_skoru(sayfalar)
    except Exception as e:
        ms = {"uygun": False, "skor": 0.0, "kar_sayfa": 0.0, "neden": f"red: extract-hata: {type(e).__name__}"}
    if ms.get("uygun") and not zorla:
        try:
            native_extract(pdf, sayfalar)
            stat = f"native-ok (kare/sayfa {float(ms.get('kar_sayfa') or 0):.0f}; {ms['neden']})"
        except Exception as e:
            print(f"  native hata: {type(e).__name__} -> OCR'a dusecek", flush=True)
    return stat, ms, len(sayfalar) if sayfalar is not None else _sayfa_sayisi(pdf), time.time() - t0


def _native_hepsi(isler, zorla: bool, paralel: int):
    """(iş, _native_dene sonucu) çiftleri, bittikçe. Bir PDF süreci çökertirse kalanlar kendi süreçlerinde yinelenir."""
    if paralel <= 1:
        for x in isler:
            yield x, _native_dene(x[1], zorla)
        return
    yarim = []
    with ProcessPoolExecutor(paralel) as havuz:
        bekleyen = {havuz.submit(_native_dene, x[1], zorla): x for x in isler}
        for f in as_completed(bekleyen):
            try:
                yield bekleyen[f], f.result()
            except BrokenProcessPool:
                yarim.append(bekleyen[f])
    for x in yarim:
        with ProcessPoolExecutor(1) as havuz:
            try:
                sonuc = havuz.submit(_native_dene, x[1], zorla).result()
            except BrokenProcessPool:
                sonuc = "", {"uygun": False, "skor": 0.0, "kar_sayfa": 0.0, "neden": "red: surec-coktu"}, _sayfa_sayisi(x[1]), 0.0
        yield x, sonuc


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--parca", type=int, default=0,
                    help="bekleyen (done olmayan) PDF'lerden en fazla N tanesini isle (0 = hepsi); sirada PDF kalirsa "
                         "tarama sunucusu sonraki cagri icin acik birakilir")
    ap.add_argument("--redo", default="")
    ap.add_argument("--ocr-zorla", default="",
                    help="bu slug'i native olsa bile OCR yoluna (marker_single/dilimli) zorla")
    ap.add_argument("--bozuklari-dene", action="store_true",
                    help="md taze olsa bile native_kalite reddeden PDF'leri OCR yoluna al")
    ap.add_argument("--kuru-kosu", action="store_true",
                    help="planlanan komutları yazdır; OCR başlatma, hiçbir şey yazma")
    args = ap.parse_args(argv)
    pdfs = sorted(RAW.glob("*.pdf"))
    if args.redo:
        pdfs = [p for p in pdfs if p.stem == args.redo]
    elif args.ocr_zorla:
        pdfs = [p for p in pdfs if p.stem == args.ocr_zorla]
        if not pdfs:
            print(f"UYARI: PDF bulunamadi: {args.ocr_zorla}", flush=True)
    elif args.limit:
        pdfs = pdfs[: args.limit]
    sirada = 0                          # bu çağrıdan sonra bekleyen PDF
    if args.parca and args.parca > 0 and not (args.redo or args.ocr_zorla):
        bekleyen = [p for p in pdfs if not done(p)]
        secilen = bekleyen[: args.parca]
        sirada = len(bekleyen) - len(secilen)
        print(f"PARCA: bekleyen={len(bekleyen)} islenecek={len(secilen)} (parca={args.parca})", flush=True)
        pdfs = secilen

    if args.kuru_kosu:
        return kuru_kosu(pdfs, redo=bool(args.redo), ocr_zorla=args.ocr_zorla,
                         bozuklari_dene=bool(args.bozuklari_dene))

    CLEAN.mkdir(parents=True, exist_ok=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    _log_hazirla(LOG)
    logf = open(LOG, "a", newline="", encoding="utf-8")
    wr = csv.writer(logf)
    hatali = 0
    kilit = threading.Lock()            # kayıt ve çıktı satırları: okuma ile tarama aynı anda yazar

    def bitti(pdf, stat, sn):
        nonlocal hatali
        mins = round(sn / 60, 1)
        with kilit:
            if not _basarili_mi(stat):
                hatali += 1
            wr.writerow([pdf.stem, mins, stat])
            logf.flush()
            print(f"    -> {stat} ({mins} dk) {pdf.stem}", flush=True)

    denenecek, ocr = [], []             # ocr: (sira, pdf, metin skoru, sayfa sayisi, gecen sn)
    for i, pdf in enumerate(pdfs, 1):
        if not args.redo and not (args.ocr_zorla and pdf.stem == args.ocr_zorla) and done(pdf):
            uygun, skor, neden = _bozuk_ocr_karari(pdf) if args.bozuklari_dene else (True, 0.0, "")
            if uygun:
                print(f"[{i}/{len(pdfs)}] ZATEN VAR: {pdf.stem}", flush=True)
                continue
            print(f"[{i}/{len(pdfs)}] BOZUK-OCR: {pdf.stem} ({neden}) -> OCR", flush=True)
            ocr.append((i, pdf, {"uygun": False, "skor": skor, "kar_sayfa": skor, "neden": neden}, _sayfa_sayisi(pdf), 0.0))
        else:
            denenecek.append((i, pdf))
    ortak = ortak_sunucu_env()
    kosan = []                          # ortak sunucuyu kullanan taramalar
    devam = False                       # sunucu sıradaki grup için açık kalsın mı

    def tara(i, pdf, ms, sayfa, once, es_zamanli=False) -> bool:
        """Tek PDF'i OCR ile çevirir. Okuma sürerken (es_zamanli) yalnız hafif yol koşar: dilimli yol ayrı bir sanal
        makine ister, bellek de geçici olarak dolu olabilir; öyleyse dokunmadan False döner, iş okuma bitince yapılır."""
        t0 = time.time() - once
        zorla = bool(args.ocr_zorla)
        q = float(ms.get("kar_sayfa", 0.0) or 0.0)
        guard = _ram_guard_acik()
        bos = _bos_ram_gb() if guard else None
        limit = kp.ram_limit_gb() if guard else None
        plan = ocr_plani(pdf, sayfa, bos, limit, _min_ram_env(), DILIMLI, zorla=zorla)
        if es_zamanli and plan["yol"] != "marker_single":
            return False
        if plan["yol"] == "hata":
            stat = f"dilimli-yok ({plan['neden']})"
            print(f"[{i}/{len(pdfs)}] HATA: {pdf.stem}: {plan['neden']}", flush=True)
        else:
            etiket = "MARKER_DILIMLI" if plan["yol"] == "marker_dilimli" else "MARKER"
            with kilit:
                print(f"[{i}/{len(pdfs)}] {etiket}: {pdf.stem} "
                      f"(kar/sayfa={q:.0f}; {plan['neden']}; native: {ms.get('neden', '')}) ...",
                      flush=True)
            kosan.append(pdf.stem)
            try:
                r = subprocess.run(
                    plan["cmd"], env={**plan["env"], **ortak}, capture_output=True, text=True,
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
            if ortak and not _basarili_mi(stat):
                ortak_sunucu_kapat()    # takılmış sunucu sıradaki taramaları da düşürmesin
        bitti(pdf, stat, time.time() - t0)
        return True

    # Tarama ekran kartında, okuma işlemcide koşar: aynı anda yürürler. Ekran kartı tek olduğundan taramalar sırayla.
    try:
        with ThreadPoolExecutor(1) as tek:
            taranan = [(x, tek.submit(tara, *x, True)) for x in ocr]
            for (i, pdf), (stat, ms, sayfa, sn) in _native_hepsi(denenecek, bool(args.ocr_zorla), _native_paralel(len(denenecek))):
                if stat:
                    bitti(pdf, stat, sn)
                else:
                    x = (i, pdf, ms, sayfa, sn)
                    taranan.append((x, tek.submit(tara, *x, True)))
        for x in sorted((x for x, f in taranan if not f.result()), key=lambda x: x[0]):
            tara(*x)
        devam = sirada > 0 and not hatali
    finally:
        if ortak and not devam and (kosan or args.parca):
            ortak_sunucu_kapat()
    logf.close()
    print(f"MARKER BITTI hata={hatali}", flush=True)
    return RC_HATA if hatali else 0


if __name__ == "__main__":
    sys.exit(main())

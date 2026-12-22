# -*- coding: utf-8 -*-
"""KOVAN - marker dilimli OCR: tek surecte sayfa araligi dongusu (marker Python API).

Neden bu arac var?
  marker_single (CLI) her cagrida Surya VLM motorunu sifirdan baslatir/yukler
  (GPU'da Docker vLLM sunucusu + Indra ONNX; olculen ~4 dk, sistem yukune gore
  8-9 dk'ya cikabilir). Taranmis buyuk bir PDF'i CLI ile sayfa araliklarina bolmek
  her dilim icin bu yukleme bedelini oder. Ustelik tum PDF tek seferde verilince
  marker tum sayfalarin gorsellerini ve bloklarini ayni belge agacinda tuttugu icin
  surec bellegi sayfa sayisiyla buyur (420 sayfada 7-9 GB WS, cokme).

  Bu arac marker Python API'sini kullanir:
    1. Model sozlugu (Indra ONNX + Surya VLM istemcisi) BIR KEZ olusturulur.
    2. PDF, 0-tabanli [ilk..son] araliginda `--dilim` sayfalik dilimlere bolunur;
       her dilim ayni model sozluguyle `PdfConverter(config={"page_range": ...})`
       ile donusturulur (istenirse hata olan dilim tekrar denenir).
    3. Her dilimden sonra gc + (varsa) torch.cuda.empty_cache(); dilim ciktisi ve
       olcumler calisma dizinine kaydedilir (--devam ile yeniden kullanilabilir).
    4. Dilimler KOVAN sayfa isaretli (<!-- s.N -->, 1-tabanli, PDF sayfa sirasi)
       tek markdown'a birlestirilir: `# <baslik>` + her sayfa icin isaret.

Sayfa isaretleri nasil elde edilir?
  marker'in markdown ciktisi varsayilan olarak sayfa siniri icermez. Renderer'a
  `paginate_output=True` ve ozel bir `page_separator` verilir; marker her sayfanin
  basina `{page_id}<ayirici>` yazar (page_id = orijinal PDF'te 0-tabanli sayfa
  indeksi; page_range ile dilimlese bile korunur). `dilim_md_birlestir` bu
  ayiricilari `<!-- s.<page_id+1> -->` isaretlerine cevirir. Boylece dilim icinde
  de sayfa sayfa isaret cikar. Gorsel cikarimi kapalidir (extract_images=False):
  md icinde gorsel referansi olusmaz, cleaned klasorundeki eski _page_* dosyalariyla
  cakisma olmaz.

Kullanim:
  python scripts/marker_dilimli.py <pdf> --out <cleaned.md> [--dilim 25]
         [--ilk-sayfa 0] [--son-sayfa 419] [--mod auto] [--baslik ...]
         [--calisma-dizini DIR] [--devam] [--tekrar 2]

Ornek:
  python scripts/marker_dilimli.py sources/raw/kitap.pdf --out cleaned/kitap/kitap.md --dilim 25

Cihaz / bellek:
  - Cihaz kovan_paths.device() / KOVAN_DEVICE ile belirlenir (cuda|cpu); marker'in
    TORCH_DEVICE'si bu degerle ayarlanir. GPU yoksa/CPU secildiyse mod varsayilani
    'fast' (Indra ONNX, surec ici) olur; GPU'da 'balanced' (Surya VLM).
  - KOVAN_RAM_LIMIT_GB tanimliysa (kovan_paths.ram_limit_gb) dilim icin tahmini
    tepe RSS hesaplanir; limiti asiyorsa dilim boyu otomatik kucultulur ve durum
    loglanir. kovan_paths'in arka plan RAM bekcisi (kirp modu) yine devrededir.
    Sinirli bellek butcesiyle tam hizli kosu icin: KOVAN_RAM_LIMIT_GB=0.
  - GPU'da Surya VLM ayri bir Docker vLLM sunucusunda kosar. 12 GB VRAM + 6 GB WSL
    VM'li makinede olculen oneriler (docs/naval_ocr.md):
      VLLM_GPU_MEMORY_UTILIZATION=0.60  (varsayilan 0.85 VRAM'i doyurup WSL belleğini sisiriyor)
      SURYA_INFERENCE_PARALLEL=8        (istemci es zamanli istek sayisi; 16 yerine 8)
      SURYA_INFERENCE_TIMEOUT_SECONDS=240
      SURYA_INFERENCE_KEEP_ALIVE=1      (sunucu cikistan sonra da yasar; --devam ayni sunucuya baglanir)
    Varsayilan modda arac cikista kendi baslattigi sunucuyu shutdown_models ile durdurur.

Cikti bicimi (KOVAN page-marker convention):
  # <baslik>

  <!-- s.1 -->
  ...1. sayfa metni...

  <!-- s.2 -->
  ...2. sayfa metni...

Cikis kodu: 0 = tum dilimler basarili; 2 = en az bir dilim kalici basarisiz
(o aralik atlanir, md'de isareti yoktur; rapor loglanir); 1 = kullanim/on kosul hatasi.
"""
import argparse
import gc
import json
import os
import re
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp  # noqa: E402

# Marker'in paginate_output ciktisinda sayfa basina yazdigi ayirici. Metinde
# gecme olasiligi yok denecek kadar dusuk bir dizgi; `{N}<ayirici>` bicimiyle gelir.
SAYFA_AYIRICI = "@@KOVAN_SAYFA_SINIRI@@"
MARKDOWN_RENDERER = "marker.renderers.markdown.MarkdownRenderer"

# Kaba RAM modeli (dilim icin tepe RSS = taban + sayfa_basi * dilim_sayfa).
# Naval 420 s. kosusundaki olcumler (docs/naval_ocr.md): surec tabani ~0.48 GB;
# 6 sayfalik dilim tepe ~0.90 GB; 25 sayfalik dilim tepe 1.16-1.26 GB.  Yukaridaki
# 0.70 + 0.045*sayfa modeli olculenin ~%8-45 uzerinde (guvenli tarafta) kalir;
# 4 GB limitinde 25 sayfalik dilim rahat sigar, otomatik kucultme tetiklenmez.
TABAN_RAM_GB = 0.7
SAYFA_BASI_RAM_GB = 0.045
MIN_DILIM = 4

_KOVAN_ISARET_RE = re.compile(r"<!--\s*s\.\s*(\d+)\s*-->")
_KOVAN_ISARET_KALIP = "<!-- s.{} -->"


# ---------------------------------------------------------------------------
# Saf fonksiyonlar (marker/GPU GEREKTIRMEZ; birim testleri bunlari kullanir)
# ---------------------------------------------------------------------------

def dilim_sinirlari(ilk_sayfa, son_sayfa, dilim):
    """0-tabanli dahil [ilk_sayfa..son_sayfa] araligini dilim boyutunda boler.

    Doner: [(bas, son), ...] (her ikisi de dahil, 0-tabanli). Son dilim kisa olabilir.
    Hatali degerlerde ValueError.
    """
    if int(dilim) < 1:
        raise ValueError("dilim >= 1 olmali")
    ilk = int(ilk_sayfa)
    son = int(son_sayfa)
    if ilk < 0:
        raise ValueError("ilk_sayfa >= 0 olmali")
    if son < ilk:
        raise ValueError(f"son_sayfa ({son}) < ilk_sayfa ({ilk})")
    out = []
    a = ilk
    d = int(dilim)
    while a <= son:
        b = min(a + d - 1, son)
        out.append((a, b))
        a = b + 1
    return out


def sayfa_ayirici_ayikla(ham_md, ayirici=SAYFA_AYIRICI):
    """Marker'in paginate_output ciktisini [(page_id, sayfa_metni), ...] yapar.

    `ham_md` icinde `{page_id}<ayirici>` kalibi aranir; page_id 0-tabanli orijinal
    PDF sayfa indeksidir. Ayirici yoksa bos liste doner. Ilk ayiricidan onceki
    olasi artik (bosluk vb.) atilir.
    """
    if not ham_md or not ayirici or ayirici not in ham_md:
        return []
    rx = re.compile(r"\{(\d+)\}" + re.escape(ayirici))
    hits = list(rx.finditer(ham_md))
    if not hits:
        return []
    out = []
    for i, m in enumerate(hits):
        pid = int(m.group(1))
        bas = m.end()
        son = hits[i + 1].start() if i + 1 < len(hits) else len(ham_md)
        out.append((pid, ham_md[bas:son].strip()))
    return out


def kovan_isaretleri_ayikla(md):
    """Metindeki KOVAN sayfa isaretlerini [(N, metin), ...] dondurur (N 1-tabanli).

    `<!-- s.5 -->`, `<!--s.5-->`, `<!--  s.5  -->` gibi varyantlari tanir.
    Isaret yoksa bos liste doner. Ilk isaretten onceki olasi baslik/artik atilir.
    """
    if not md:
        return []
    hits = list(_KOVAN_ISARET_RE.finditer(md))
    if not hits:
        return []
    out = []
    for i, m in enumerate(hits):
        n = int(m.group(1))
        bas = m.end()
        son = hits[i + 1].start() if i + 1 < len(hits) else len(md)
        out.append((n, md[bas:son].strip()))
    return out


def kovan_isaretleri_normallestir(md):
    """Tum KOVAN sayfa isaretlerini kanonik `<!-- s.N -->` bicimine cevirir (saf metin)."""
    if not md:
        return md or ""
    return _KOVAN_ISARET_RE.sub(lambda m: _KOVAN_ISARET_KALIP.format(int(m.group(1))), md)


def kovan_isaret_sayilari(md):
    """Metindeki KOVAN sayfa isaretlerinin N listesi (1-tabanli, sirayla)."""
    return [int(m.group(1)) for m in _KOVAN_ISARET_RE.finditer(md or "")]


def eksik_sayfalar(md, ilk_sayfa, son_sayfa):
    """[ilk_sayfa..son_sayfa] (0-tabanli) araliginda isareti olmayan sayfalarin
    1-tabanli numaralari (artan sirada)."""
    var = set(kovan_isaret_sayilari(md))
    return [p + 1 for p in range(int(ilk_sayfa), int(son_sayfa) + 1) if (p + 1) not in var]


def aralik_ozeti(sayilar, en_fazla=12):
    """[1,2,3,7,9,10] -> '1-3, 7, 9-10' (kayip/atlanan sayfalari kisa raporlamak icin)."""
    sayilar = sorted(set(int(x) for x in sayilar))
    if not sayilar:
        return ""
    parcalar = []
    bas = onceki = sayilar[0]
    for x in sayilar[1:]:
        if x == onceki + 1:
            onceki = x
            continue
        parcalar.append(f"{bas}-{onceki}" if bas != onceki else f"{bas}")
        bas = onceki = x
    parcalar.append(f"{bas}-{onceki}" if bas != onceki else f"{bas}")
    if len(parcalar) > en_fazla:
        return ", ".join(parcalar[:en_fazla]) + f", ... (+{len(parcalar) - en_fazla} aralik)"
    return ", ".join(parcalar)


def _blok_ekle(bloklar, n, metin):
    """(N, metin) blokunu sirali listeye ekler.

    - Ayni N tekrar gelirse (or. ust uste binen dilimler) metinler birlestirilir.
    - Kucuk N gelirse (zaten kapsanmis sayfa) yok sayilir; sira bozulmaz.
    """
    metin = (metin or "").strip()
    n = int(n)
    if n < 1:
        return
    if bloklar and n == bloklar[-1][0]:
        if metin:
            eski = bloklar[-1][1]
            bloklar[-1] = (n, (eski + "\n\n" + metin).strip() if eski else metin)
        return
    if bloklar and n < bloklar[-1][0]:
        return
    bloklar.append((n, metin))


def dilim_md_birlestir(dilimler, baslik=None, ayirici=SAYFA_AYIRICI):
    """Dilim sonuclarini KOVAN sayfa isaretli tek markdown'a birlestirir (saf fonksiyon).

    dilimler: [(ilk_sayfa_0tabanli, ham_md), ...] sirali (orn. [(0, md0), (25, md1)]).
              Ardisik ayni sayfalar tekrar ederse birlestirilir; geri giden sayfa
              bloklari (zaten kapsanmis) atlanir.
    baslik:   md basina `# <baslik>` (None/bos ise baslik yazilmaz).
    ayirici:  marker renderer'a verilen page_separator.

    Her dilim icin sayfa bloklari su sirayla cozulur:
      1) `{page_id}<ayirici>` varsa: page_id'ler kesin artan ve ilk page_id >= ilk_sayfa
         ise dogrudan `s.<page_id+1>`; page_id'ler 0'dan basliyorsa (yerel numaralama)
         `s.<ilk_sayfa + page_id + 1>`; diger tutarsiz durumda sirayla `s.<ilk_sayfa+i+1>`.
      2) Ayirici yok ama mevcut KOVAN isaretleri (`<!-- s.N -->`) varsa: onlar
         kullanilir (kanonik bicime normalize edilir; baslik satiri korunmaz).
      3) Ikisi de yoksa: tum dilim metni tek sayfa kabul edilir -> `s.<ilk_sayfa+1>`.
    Bos/whitespace dilim hicbir sey katmaz (isaret de uretmez).

    Doner: "# baslik\\n\\n<!-- s.1 -->\\n...\\n\\n<!-- s.2 -->\\n...\\n" (baslik yoksa
    dogrudan ilk isaretle baslar). Hic blok yoksa baslik varsa "# baslik\\n", yoksa "".
    """
    bloklar = []
    for parca in dilimler or []:
        if not parca:
            continue
        ilk = int(parca[0])
        ham = parca[1] if len(parca) > 1 else ""
        if ham is None:
            continue
        ham = str(ham)
        if not ham.strip():
            continue
        sayfalar = sayfa_ayirici_ayikla(ham, ayirici)
        if sayfalar:
            pid_list = [p for p, _ in sayfalar]
            artan = all(b > a for a, b in zip(pid_list, pid_list[1:]))
            if artan and pid_list[0] >= ilk:
                ciftler = [(p + 1, t) for p, t in sayfalar]
            elif artan and pid_list[0] == 0:
                ciftler = [(ilk + p + 1, t) for p, t in sayfalar]
            else:
                ciftler = [(ilk + i + 1, t) for i, (_, t) in enumerate(sayfalar)]
        else:
            mevcut = kovan_isaretleri_ayikla(ham)
            if mevcut:
                ciftler = mevcut
            else:
                ciftler = [(ilk + 1, ham)]
        for n, metin in ciftler:
            _blok_ekle(bloklar, n, metin)

    out = []
    if baslik:
        out.append(f"# {str(baslik).strip()}")
    for n, metin in bloklar:
        if metin:
            out.append(f"<!-- s.{n} -->\n{metin}")
        else:
            out.append(f"<!-- s.{n} -->")
    if not out:
        return ""
    return "\n\n".join(out) + "\n"


def tahmini_ram_gb(dilim_sayfa, taban_gb=TABAN_RAM_GB, sayfa_basi_gb=SAYFA_BASI_RAM_GB):
    """Dilim icin kaba tepe RSS tahmini (GB): taban + sayfa_basi * dilim_sayfa."""
    return round(float(taban_gb) + float(sayfa_basi_gb) * max(0, int(dilim_sayfa)), 2)


def ram_plani(dilim_sayfa, limit_gb=None, bos_gb=None,
              taban_gb=TABAN_RAM_GB, sayfa_basi_gb=SAYFA_BASI_RAM_GB, min_dilim=MIN_DILIM):
    """Dilim boyu icin RAM butcesi degerlendirmesi (saf fonksiyon).

    KOVAN_RAM_LIMIT_GB (limit_gb) ve bos sistem RAM'i (bos_gb) verilirse tahmini
    tepe RSS ile karsilastirir; limit asiliyorsa sigacak `onerilen_dilim` hesaplar.
    Doner: {"tahmini_gb", "limit_gb", "bos_gb", "uygun", "onerilen_dilim", "mesaj"}.
    """
    d = max(1, int(dilim_sayfa))
    tah = tahmini_ram_gb(d, taban_gb, sayfa_basi_gb)
    onerilen = d
    uygun = True
    notlar = []
    if limit_gb is not None:
        if tah > float(limit_gb):
            uygun = False
            pay = float(limit_gb) - float(taban_gb)
            if sayfa_basi_gb and pay > 0:
                # kayan nokta artigi (or. 2.4/0.05 = 47.9999...) icin kucuk tolerans
                o = int(pay / float(sayfa_basi_gb) + 1e-9)
            else:
                o = int(min_dilim)
            onerilen = min(d, max(int(min_dilim), o))
            notlar.append(f"tahmini ~{tah} GB > KOVAN_RAM_LIMIT_GB={limit_gb} GB "
                          f"-> onerilen dilim {onerilen}")
        else:
            notlar.append(f"tahmini ~{tah} GB <= KOVAN_RAM_LIMIT_GB={limit_gb} GB (uygun)")
    else:
        notlar.append(f"KOVAN_RAM_LIMIT_GB tanimsiz (limitsiz); tahmini ~{tah} GB")
    if bos_gb is not None and tah > float(bos_gb):
        uygun = False
        notlar.append(f"bos RAM {bos_gb} GB < tahmini ~{tah} GB (bellek sikisik)")
    return {"tahmini_gb": tah, "limit_gb": limit_gb, "bos_gb": bos_gb,
            "uygun": uygun, "onerilen_dilim": onerilen, "mesaj": "; ".join(notlar)}


def mod_coz(mod, cihaz):
    """'auto' -> GPU'da 'balanced', CPU'da 'fast'. Gecerli mod adini dondurur."""
    gecerli = ("balanced", "fast", "vllm", "surya", "accurate", "no_ocr", "indra")
    m = (mod or "auto").strip().lower()
    if m == "auto":
        return "balanced" if str(cihaz).strip().lower().startswith("cuda") else "fast"
    if m not in gecerli:
        raise ValueError(f"bilinmeyen mod {mod!r}; gecerli: auto, {', '.join(gecerli)}")
    return m


# ---------------------------------------------------------------------------
# Yardimcilar (olcum, gunluk, dosya)
# ---------------------------------------------------------------------------

def _bellek():
    """Surec/sistem bellek anlik goruntusu (psutil yoksa bos dict)."""
    try:
        import psutil
        p = psutil.Process()
        mi = p.memory_info()
        vm = psutil.virtual_memory()
        tepe = getattr(mi, "peak_wset", None)
        if tepe is None:
            try:
                import resource
                tepe = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
            except Exception:
                tepe = None
        commit = getattr(mi, "private", None)
        if commit is None:
            commit = getattr(mi, "pagefile", 0) or 0
        return {"rss_gb": round(mi.rss / 2 ** 30, 2),
                "commit_gb": round(commit / 2 ** 30, 2),
                "peak_rss_gb": round(tepe / 2 ** 30, 2) if tepe else None,
                "sys_avail_gb": round(vm.available / 2 ** 30, 2),
                "sys_total_gb": round(vm.total / 2 ** 30, 2)}
    except Exception:
        return {}


class _TepeIzleyici:
    """Bir dilim donusumu sirasinda surec RSS'ini ornekleyip dilim tepe degerini olcer.

    `with _TepeIzleyici() as iz: ...` -> iz.tepe_gb (GB). psutil yoksa 0.0 kalir.
    """

    def __init__(self, aralik_sn=0.5):
        self.aralik_sn = float(aralik_sn)
        self.tepe_gb = 0.0
        self._dur = threading.Event()
        self._th = None

    def __enter__(self):
        try:
            import psutil
            proc = psutil.Process()
        except Exception:
            return self

        def _dongu():
            while not self._dur.is_set():
                try:
                    rss = proc.memory_info().rss / 2 ** 30
                    if rss > self.tepe_gb:
                        self.tepe_gb = rss
                except Exception:
                    return
                self._dur.wait(self.aralik_sn)

        self._th = threading.Thread(target=_dongu, name="kovan-rss-tepe", daemon=True)
        self._th.start()
        return self

    def __exit__(self, *_):
        self._dur.set()
        if self._th is not None:
            self._th.join(timeout=2)
        return False


def _cuda_bosalt():
    """torch zaten yukluyse CUDA onbellek havuzunu bosalt (yeni import tetikleme)."""
    try:
        if "torch" in sys.modules:
            torch = sys.modules["torch"]
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
    except Exception:
        pass


def _temizle():
    gc.collect()
    _cuda_bosalt()


def _yaz_atomik(yol, metin):
    """Metni once gecici dosyaya, sonra os.replace ile hedefe yazar."""
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name(yol.name + ".tmp")
    gecici.write_text(metin, encoding="utf-8")
    os.replace(gecici, yol)


def pdf_sayfa_sayisi(pdf):
    """PDF sayfa sayisi (pypdf -> pypdfium2 -> 0)."""
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(pdf)).pages)
    except Exception:
        pass
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(pdf))
        try:
            return len(doc)
        finally:
            doc.close()
    except Exception:
        return 0


class _Gunluk:
    """Ekrana (flush) ve istege bagli kosu.log dosyasina yazar."""

    def __init__(self, yol=None):
        self.yol = Path(yol) if yol else None
        if self.yol:
            self.yol.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, mesaj):
        satir = f"[{time.strftime('%H:%M:%S')}] {mesaj}"
        print(satir, flush=True)
        if self.yol:
            try:
                with open(self.yol, "a", encoding="utf-8") as f:
                    f.write(satir + "\n")
            except OSError:
                pass


# ---------------------------------------------------------------------------
# Marker koprusu (tembel import; model/GPU burada kullanilir)
# ---------------------------------------------------------------------------

def marker_ortami(cihaz):
    """marker/surya ayarlari icin ortam degiskenlerini kovan_paths kararlarina gore ayarlar.

    Import'tan ONCE cagrilmali: HF_HOME, offline bayraklari, TORCH_DEVICE.
    """
    os.environ["HF_HOME"] = str(kp.hf_home())
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    os.environ["TORCH_DEVICE"] = str(cihaz)


def model_sozlugu_olustur(mod, log=None):
    """marker.create_model_dict(...) ile model sozlugunu BIR KEZ olusturur (tembel yukleme)."""
    from marker.models import create_model_dict
    load_indra = mod not in ("vllm", "surya", "accurate")
    no_server = mod in ("fast", "indra", "no_ocr")
    t0 = time.time()
    models = create_model_dict(load_indra=load_indra, no_server=no_server)
    if log:
        log(f"model sozlugu hazir: mod={mod} load_indra={load_indra} no_server={no_server} "
            f"({time.time() - t0:.1f} sn) bellek={_bellek()}")
    return models


def _surya_sifirla(models):
    """Basarisiz dilim sonrasi Surya istemci/sunucu tutamacini birakir.

    Sonraki deneme `generate` cagirdiginda backend yeniden baslar: sunucu saglikliysa
    ona baglanir, degilse yeni sunucu baslatir (standart modda eski konteyner de durur).
    """
    try:
        from marker.models import shutdown_models
        shutdown_models(models)
    except Exception:
        pass


def dilim_donustur(models, pdf, ilk, son, mod):
    """Tek dilimi [ilk..son] (0-tabanli, dahil) ayni model sozluguyle donusturur.

    Doner: {"md": ham_markdown, "page_ids": [...], "images": N}
    """
    from marker.converters.pdf import PdfConverter
    config = {
        "mode": mod,
        "extract_images": False,
        "page_range": list(range(int(ilk), int(son) + 1)),
        "paginate_output": True,
        "page_separator": SAYFA_AYIRICI,
        "output_format": "markdown",
    }
    if mod == "no_ocr":
        config["disable_ocr"] = True
    converter = PdfConverter(config=config, artifact_dict=models, renderer=MARKDOWN_RENDERER)
    rendered = converter(str(pdf))
    md = getattr(rendered, "markdown", "") or ""
    meta = getattr(rendered, "metadata", {}) or {}
    pids = [ps.get("page_id") for ps in meta.get("page_stats", []) if isinstance(ps, dict)]
    return {"md": md, "page_ids": pids, "images": len(getattr(rendered, "images", None) or {})}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _arguman_ayristirici():
    ap = argparse.ArgumentParser(
        prog="marker_dilimli.py",
        description=(
            "KOVAN - marker dilimli OCR: model sozlugunu bir kez yukler, PDF'i sayfa "
            "araliklarina bolup ayni modellerle donusturur ve KOVAN sayfa isaretli "
            "(<!-- s.N -->) tek markdown yazar."),
        epilog=(
            "Ornek: python scripts/marker_dilimli.py kitap.pdf --out kitap.md --dilim 25 "
            "--ilk-sayfa 0 --son-sayfa 419\n"
            "Notlar: sayfa numaralari 0-tabanlidir (marker page_range gibi). Cikti "
            "isaretleri 1-tabanlidir (<!-- s.1 --> = PDF'in ilk sayfasi). GPU'da Surya "
            "VLM Docker vLLM sunucusu ilk dilimde bir kez baslar (olculen ~4 dk; sistem "
            "yukune gore 8-9 dk); sunucuyu cikistan sonra da tutmak icin "
            "SURYA_INFERENCE_KEEP_ALIVE=1. 12 GB VRAM + 6 GB WSL VM icin onerilen: "
            "VLLM_GPU_MEMORY_UTILIZATION=0.60, SURYA_INFERENCE_PARALLEL=8, "
            "SURYA_INFERENCE_TIMEOUT_SECONDS=240 (docs/naval_ocr.md). RAM butcesi: "
            "KOVAN_RAM_LIMIT_GB (tanimliysa dilim boyu otomatik kucultulur; yok saymak "
            "icin KOVAN_RAM_LIMIT_GB=0)."),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("pdf", help="Kaynak PDF yolu")
    ap.add_argument("--out", required=True, help="Yazilacak cleaned markdown yolu")
    ap.add_argument("--dilim", type=int, default=25,
                    help="Dilim basina sayfa sayisi (varsayilan 25; RAM limiti varsa kucultulebilir)")
    ap.add_argument("--ilk-sayfa", type=int, default=0,
                    help="Ilk sayfa, 0-tabanli dahil (varsayilan 0)")
    ap.add_argument("--son-sayfa", type=int, default=None,
                    help="Son sayfa, 0-tabanli dahil (varsayilan: PDF'in son sayfasi)")
    ap.add_argument("--mod", default="auto",
                    help="marker modu: auto|balanced|fast|vllm|surya|accurate|no_ocr|indra "
                         "(auto: GPU'da balanced, CPU'da fast)")
    ap.add_argument("--baslik", default=None,
                    help="Markdown basina '# <baslik>' (varsayilan: PDF dosya adi)")
    ap.add_argument("--calisma-dizini", default=None,
                    help="Dilim ciktisi/olcum/checkpoint dizini (varsayilan: sistem temp / "
                         "kovan_marker_dilimli/<out.stem>)")
    ap.add_argument("--devam", action="store_true",
                    help="Calisma dizininde kayitli tamamlanmis dilimleri yeniden kullan")
    ap.add_argument("--tekrar", type=int, default=2,
                    help="Basarisiz dilim icin ek deneme sayisi (varsayilan 2)")
    return ap


def main(argv=None):
    args = _arguman_ayristirici().parse_args(argv)
    pdf = Path(args.pdf).expanduser().resolve()
    out = Path(args.out).expanduser().resolve()
    if not pdf.is_file():
        print(f"HATA: PDF bulunamadi: {pdf}", file=sys.stderr)
        return 1
    if args.dilim < 1:
        print("HATA: --dilim >= 1 olmali", file=sys.stderr)
        return 1
    if args.ilk_sayfa < 0:
        print("HATA: --ilk-sayfa >= 0 olmali", file=sys.stderr)
        return 1

    sayfa_sayisi = pdf_sayfa_sayisi(pdf)
    son = args.son_sayfa if args.son_sayfa is not None else (sayfa_sayisi - 1)
    if son < 0 and sayfa_sayisi == 0:
        print("HATA: PDF sayfa sayisi okunamadi; --son-sayfa verin", file=sys.stderr)
        return 1
    if args.ilk_sayfa > son:
        print(f"HATA: --ilk-sayfa ({args.ilk_sayfa}) > son sayfa ({son})", file=sys.stderr)
        return 1

    calisma = (Path(args.calisma_dizini).expanduser().resolve() if args.calisma_dizini
               else Path(tempfile.gettempdir()) / "kovan_marker_dilimli" / out.stem)
    calisma.mkdir(parents=True, exist_ok=True)
    log = _Gunluk(calisma / "kosu.log")
    baslik = args.baslik if args.baslik is not None else pdf.stem

    cihaz = kp.device()
    try:
        mod = mod_coz(args.mod, cihaz)
    except ValueError as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 1

    # --- RAM butcesi: KOVAN_RAM_LIMIT_GB'ye saygili dilim boyu ---
    limit = kp.ram_limit_gb()
    bel0 = _bellek()
    bos_gb = bel0.get("sys_avail_gb")
    dilim = int(args.dilim)
    plan = ram_plani(dilim, limit, bos_gb)
    if plan["onerilen_dilim"] < dilim:
        log(f"RAM butcesi: {plan['mesaj']} -> dilim {dilim} yerine {plan['onerilen_dilim']} kullanilacak")
        dilim = plan["onerilen_dilim"]
        plan = ram_plani(dilim, limit, bos_gb)
    else:
        log(f"RAM butcesi: {plan['mesaj']} (dilim={dilim}, bos RAM={bos_gb} GB)")
    if not plan["uygun"]:
        log("UYARI: " + plan["mesaj"] + " (yine de devam edilecek; kovan_paths bekcisi "
            "RSS limiti asarsa calisma kumesini kirpar. Tam hiz icin KOVAN_RAM_LIMIT_GB=0)")

    araliklar = dilim_sinirlari(args.ilk_sayfa, son, dilim)
    log(f"KOVAN marker_dilimli basladi: pdf={pdf.name} sayfa={sayfa_sayisi} aralik=[{args.ilk_sayfa}..{son}] "
        f"dilim={dilim} ({len(araliklar)} dilim) cihaz={cihaz} mod={mod} out={out}")
    log(f"calisma_dizini={calisma}")
    log(f"baslangic bellek: {bel0}")

    # --- marker ortami + model sozlugu (bir kez) ---
    marker_ortami(cihaz)
    t_yukle = time.time()
    try:
        models = model_sozlugu_olustur(mod, log)
    except ImportError as e:
        print(f"HATA: marker Python paketi yuklenemedi ({e}). Bu arac KOVAN venv'inde "
              f"marker-pdf ister.", file=sys.stderr)
        return 1
    t_yukle = time.time() - t_yukle
    genel_tepe = 0.0

    # --- dilim dongusu ---
    dilim_sonuclari = []   # [(ilk, ham_md)]
    dilim_kayitlari = []
    basarisiz = []
    t_basla = time.time()
    n = len(araliklar)
    for si, (a, b) in enumerate(araliklar, 1):
        kayit_md = calisma / f"dilim_{a:04d}_{b:04d}.md"
        kayit_json = calisma / f"dilim_{a:04d}_{b:04d}.json"
        if args.devam and kayit_md.is_file() and kayit_md.stat().st_size > 0:
            ham = kayit_md.read_text(encoding="utf-8", errors="replace")
            dilim_sonuclari.append((a, ham))
            onceki = {}
            try:
                onceki = json.loads(kayit_json.read_text(encoding="utf-8"))
            except Exception:
                pass
            dilim_kayitlari.append({"ilk": a, "son": b, "sayfa": b - a + 1,
                                    "sure_sn": onceki.get("sure_sn", 0.0),
                                    "rss_gb": onceki.get("rss_gb"), "peak_rss_gb": onceki.get("peak_rss_gb"),
                                    "dilim_tepe_rss_gb": onceki.get("dilim_tepe_rss_gb"),
                                    "durum": "kayitli"})
            log(f"[{si}/{n}] dilim {a}-{b}: kayitli sonuc kullanildi ({len(ham)} kr)")
            continue
        son_hata = None
        basarili_mi = False
        deneme_sayisi = max(0, int(args.tekrar)) + 1
        for deneme in range(1, deneme_sayisi + 1):
            t0 = time.time()
            izleyici = _TepeIzleyici()
            try:
                with izleyici:
                    sonuc = dilim_donustur(models, pdf, a, b, mod)
                sure = time.time() - t0
                bel = _bellek()
                dilim_tepe = round(max(izleyici.tepe_gb, bel.get("rss_gb") or 0.0), 2)
                tepe = bel.get("peak_rss_gb") or 0.0
                genel_tepe = max(genel_tepe, tepe, dilim_tepe)
                if not sonuc["md"].strip():
                    raise RuntimeError("bos markdown ciktisi")
                _yaz_atomik(kayit_md, sonuc["md"])
                kayit = {"ilk_sayfa": a, "son_sayfa": b, "sayfa": b - a + 1,
                         "sure_sn": round(sure, 1), "rss_gb": bel.get("rss_gb"),
                         "commit_gb": bel.get("commit_gb"), "dilim_tepe_rss_gb": dilim_tepe,
                         "peak_rss_gb": bel.get("peak_rss_gb"),
                         "sys_avail_gb": bel.get("sys_avail_gb"),
                         "page_ids": sonuc["page_ids"], "images": sonuc["images"],
                         "chars": len(sonuc["md"]), "deneme": deneme, "durum": "ok"}
                _yaz_atomik(kayit_json, json.dumps(kayit, indent=2, ensure_ascii=False))
                dilim_sonuclari.append((a, sonuc["md"]))
                dilim_kayitlari.append(kayit)
                log(f"[{si}/{n}] dilim {a}-{b} ({b - a + 1} s.) OK: {sure:.1f} sn "
                    f"({sure / max(1, b - a + 1):.2f} sn/sayfa) md={len(sonuc['md'])} kr "
                    f"RSS={bel.get('rss_gb')} GB commit={bel.get('commit_gb')} GB "
                    f"dilim_tepe={dilim_tepe} GB surec_tepe={bel.get('peak_rss_gb')} GB "
                    f"bosRAM={bel.get('sys_avail_gb')} GB "
                    f"page_ids={sonuc['page_ids'][:1]}..{sonuc['page_ids'][-1:]}")
                if limit is not None and dilim_tepe > limit:
                    log(f"  UYARI: dilim {a}-{b} tepe RSS {dilim_tepe} GB > KOVAN_RAM_LIMIT_GB={limit} GB")
                beklenen = list(range(a, b + 1))
                if sonuc["page_ids"] and sonuc["page_ids"] != beklenen:
                    log(f"  UYARI: dilim {a}-{b} page_ids beklenenden farkli: "
                        f"{sonuc['page_ids']} (beklenen {beklenen[0]}..{beklenen[-1]})")
                son_hata = None
                basarili_mi = True
            except Exception as e:
                sure = time.time() - t0
                son_hata = f"{type(e).__name__}: {e}"
                log(f"[{si}/{n}] dilim {a}-{b} deneme {deneme}/{deneme_sayisi} HATA "
                    f"({sure:.1f} sn): {son_hata}")
                for satir in traceback.format_exc(limit=4).strip().splitlines()[-4:]:
                    log("    " + satir)
                # sonraki deneme taze baglanti/sunucuyla baslasin (takili kalan istemci olmasin)
                if deneme < deneme_sayisi:
                    _surya_sifirla(models)
                    log("  Surya backend tutamaci sifirlandi; sonraki deneme yeniden baglanacak")
            finally:
                # sonuc/converter referanslarini birak, bellegi geri ver
                try:
                    del sonuc
                except Exception:
                    pass
                _temizle()
            if basarili_mi:
                break
        if not basarili_mi:
            # bu dilim kalici basarisiz: atla, raporla (md'de isareti olmaz)
            basarisiz.append({"ilk": a, "son": b, "hata": son_hata})
            dilim_kayitlari.append({"ilk": a, "son": b, "sayfa": b - a + 1, "durum": "BASARISIZ",
                                    "hata": son_hata})
            log(f"[{si}/{n}] dilim {a}-{b} KALICI BASARISIZ -> atlandi ({son_hata})")

    toplam_sure = time.time() - t_basla
    # --- birlestir + yaz ---
    md = dilim_md_birlestir(dilim_sonuclari, baslik=baslik)
    _yaz_atomik(out, md)
    isaretler = kovan_isaret_sayilari(md)
    eksik = eksik_sayfalar(md, args.ilk_sayfa, son)
    boyut = out.stat().st_size

    log("---- DILIM OZETI ----")
    for k in dilim_kayitlari:
        k_ilk = k.get("ilk", k.get("ilk_sayfa"))
        k_son = k.get("son", k.get("son_sayfa"))
        k_sayfa = k.get("sayfa", 0)
        if k.get("durum") == "BASARISIZ":
            log(f"  {k_ilk:>4}-{k_son:<4} {k_sayfa:>3} s  BASARISIZ  {k.get('hata')}")
        else:
            log(f"  {k_ilk:>4}-{k_son:<4} {k_sayfa:>3} s  {str(k.get('sure_sn', 0)):>7} sn  "
                f"RSS {k.get('rss_gb')} GB  dilim_tepe {k.get('dilim_tepe_rss_gb')} GB  "
                f"tepe {k.get('peak_rss_gb')} GB  {k.get('durum')}")
    log(f"BITTI: {len(araliklar) - len(basarisiz)}/{len(araliklar)} dilim basarili | "
        f"model_yukleme={t_yukle:.1f} sn | dilim_toplam={toplam_sure:.1f} sn | toplam={t_yukle + toplam_sure:.1f} sn")
    log(f"cikti: {out} ({boyut} bayt, {len(md)} karakter) | sayfa isareti: {len(isaretler)} "
        f"(ilk {isaretler[0] if isaretler else '-'}, son {isaretler[-1] if isaretler else '-'}) | "
        f"tepe RSS: {genel_tepe} GB")
    if eksik:
        log(f"EKSIK SAYFA ({len(eksik)}): {aralik_ozeti(eksik)}")
    else:
        log(f"tum sayfalar isaretli: s.{args.ilk_sayfa + 1}..s.{son + 1}")
    if basarisiz:
        for k in basarisiz:
            log(f"BASARISIZ DILIM: {k['ilk']}-{k['son']} -> {k['hata']}")
    # Bu surecin baslattigi Surya VLM sunucusunu kapat (attach/keep_alive ise no-op).
    try:
        from marker.models import shutdown_models
        shutdown_models(models)
        log("shutdown_models cagrildi (bu surecin baslattigi sunucu varsa durduruldu)")
    except Exception as e:
        log(f"shutdown_models uyari: {type(e).__name__}: {e}")
    return 0 if not basarisiz else 2


if __name__ == "__main__":
    sys.exit(main())

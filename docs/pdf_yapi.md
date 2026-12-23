# KOVAN — PDF Native Çıkarımının Yapısı: Tablo, Görsel, Denklem Sınırı ve Bozuk OCR Planı

**Tarih:** 2026-12-23 · **Ajan:** U4 · **Kapsam:** 8. tur içerik bütünlüğü (denetçi raporu `docs/tam_icerik_analizi_2026-12-23.md` §3.4)
**Dosya:** `scripts/marker_runner.py` · **Testler:** `tests/test_marker_dilimli.py` (77 test; 58 eski + 19 yeni), `tests/test_marker_ram.py` (6), `tests/test_fixes.py` (14), `tests/test_grinder.py` (31)
**Kural:** Mevcut 90 kitap yeniden dönüştürülmez; bu geliştirme **yeni dönüşümler** (yeni PDF'ler / `--redo` / `--ocr-zorla` / `--bozuklari-dene`) içindir. Gerçek space'e yazılmadı; bu belgedeki plan çıktıları salt okunur `--kuru-kosu` ile alındı.

---

## 1. Native çıkarım akışı

Native PDF (metin seçilebilir, `kar/sayfa >= 600` ve metin kalitesi temiz) için `native_extract(pdf)` sayfa başına şu bloğu üretir:

```
# <slug>

<!-- s.1 -->
<pypdf extract_text metni>

### Tablolar
| Ad | Değer |
| --- | --- |
| Alfa | 12.5 |

**Görsel s1-g1:** (160x100, sources/figures/<slug>/s1_g1.png) — <görsel tasviri>

<!-- s.2 -->
...
```

Sıra: **metin → `### Tablolar` → görseller**. Yazım aynı dizine `.tmp` + `os.replace` ile atomiktir; dosya `cleaned/<slug>/<slug>.md`'dir.

| Aşama | Araç | Çıktı | Araç yoksa / hata |
|---|---|---|---|
| Metin | `pypdf` `page.extract_text()`; hata olursa `pypdfium2` `get_text_range()` (`extract_pages`) | Sayfa metni | `extract_pages` istisna verir; `metin_skoru` reddeder → OCR yolu |
| Tablolar | `pdfplumber` `page.extract_tables()` (`tablolari_cikar`) | Sayfa sonunda `### Tablolar` + pipe tablo(lar) | `tablolari_cikar` `[]` döner; sayfa metni **aynen** kalır |
| Gömülü görseller | `pypdf` `page.images` (`ImageFile.name/data/image`) | `sources/figures/<slug>/s<N>_g<K>.<png\|jpg>` + md satırı | Görsel çıkarılamazsa/bozuksa atlanır; çökme yok |
| Görsel tasviri | `gorsel_donustur.aciklama_uret(Path)` (lazy import) | `**Görsel s<N>-g<K>:** (WxH, kaynak) — <tasvir>` | Modül yok / API hata / boş metin → `[görsel: s<N>-g<K> (WxH)]` |
| Denklem | — (native çıkaramaz) | Düz metin/bozuk sembol | `--ocr-zorla <slug>` ile OCR yolu (bkz. §4) |

`extract_pages(pdf)` **düz metin** döndürmeye devam eder (`native_quality`, `metin_skoru`, `--kuru-kosu` kalite kapısı bunu kullanır); tablo/görsel zenginleştirmesi yalnız `native_extract` çıktısındadır.

## 2. Tablolar (`tablolari_md`, `tablolari_cikar`)

- **Saf yardımcı:** `tablolari_md(rows) -> str` (`rows`: `list[list[str|None]]`):
  - hücrelerde `\r\n`/`\r`/`\n` ve ardışık boşluklar → tek boşluk; `|` → `\|` (kaçış);
  - tamamen boş satırlar atılır, satır sonundaki boş hücreler kırpılır;
  - satırlar en geniş satıra `""` ile tamamlanır; ilk satır başlık kabul edilir (`| a | b |` + `| --- | --- |` + satırlar);
  - **en az 2 satır × 2 sütun** değilse `""` döner (tek satır/sütun tablo yazılmaz).
- **Çıkarma:** `tablolari_cikar(pdf) -> [[tablo, ...], ...]` (1. eleman 1. sayfa). `pdfplumber.open` + sayfa başına `extract_tables()`. `pdfplumber` yoksa ya da açma/çıkarma hata verirse `[]` döner; `native_extract` yalnız metni yazar (graceful).
- Sayfada birden çok tablo varsa `### Tablolar` başlığı bir kez yazılır, tablolar `\n\n` ile ayrılır. Sayfa 2'nin tablosu sayfa 2'nin `<!-- s.2 -->` bloğunun sonundadır.
- **Test:** `YapiCikarimTest` fitz (PyMuPDF) ile çizgili 3×2 tablo içeren 2 sayfalık PDF üretir; `tablolari_cikar` ve `native_extract` çıktısında `| Ad | Deger |`, `| Alfa | 12.5 |` vb. doğrulanır; `sys.modules["pdfplumber"]=None` ile metnin aynen kaldığı test edilir.

## 3. Gömülü görseller ve tasvir (`gorselleri_cikar`)

- **Çıkarma:** `pypdf.PdfReader(pdf).pages` üzerinden her sayfada `page.images` dolaşılır. Her `ImageFile` için:
  - PIL görüntüsü (`img.image`) açılır; herhangi bir kenar **< 64 px** ise atlanır; boş/bozuk bayt veya PIL hatası atlanır.
  - Uzantı: `pil.format` `JPEG/JPG` → `.jpg`, `PNG` → `.png`; biçim boşsa `img.name` uzantısına bakılır; bilinmeyen/egzotik biçim PIL ile PNG'ye çevrilir. Baytlar `img.data`'dan alınır.
  - Hedef: `sources/figures/<slug>/s<N>_g<K>.<png|jpg>` — `N` 1-tabanlı sayfa no, `K` o sayfada **kaydedilen** görsellerin sırası (1-tabanlı; atlananlar sayılmaz). Yalnız o sayfada en az bir görsel kaydedilirse klasör oluşturulur.
  - `pypdf` yoksa/PDF açılamazsa `{}` döner (çökme yok).
- **md satırı** (sayfa bloğunun sonuna, tablolardan sonra eklenir):
  - Tasvir başarılıysa: `**Görsel s<N>-g<K>:** (<W>x<H>, sources/figures/<slug>/s<N>_g<K>.<ext>) — <tasvir>`
  - Tasvir kapalı / modül yok / hata / boş / limit aşıldıysa: `[görsel: s<N>-g<K> (<W>x<H>)]`
- **Tasvir:** `gorsel_donustur.aciklama_uret(Path)` lazy import ile çağrılır (modül yoksa sessiz fallback).
  - `KOVAN_GOMULU_GORSEL_TASVIR`: **varsayılan açık**; `0` (ayrıca `false/off/no/hayir`) kapatır → hiç API çağrılmaz, yalnız fallback satırı yazılır.
  - `KOVAN_GOMULU_GORSEL_MAX`: kitap başına en fazla tasvir sayısı, **varsayılan 40**; geçersiz değer 40'a düşer, negatif 0 sayılır. Aşan görseller dosyaya kaydedilir ve `[görsel: …]` ile etiketlenir; API çağrılmaz.
  - Tasvir metnindeki satır sonları/boşluklar tek satıra indirilir; `gizlilik_tara.redakte` varsa tasvire uygulanır (ham gizli değer md'ye yazılmaz).
  - Tasvir model çıktısıdır (piksel-birebir OCR değil); sayı/etiket okuma hataları olabilir.
- **Test:** `YapiCikarimTest` fitz `page.insert_image(rect, filename=...)` + PIL PNG ile PDF üretir; `gorsel_donustur` **mock** edilir (gerçek API yok). Doğrulananlar: dosya kaydı (`s1_g1.png`, PNG imzası), md satırı, tablo+görsel sırası, `KOVAN_GOMULU_GORSEL_TASVIR=0` fallback + API çağrılmaması, `KOVAN_GOMULU_GORSEL_MAX=1` ile 2 sayfada 1 tasvir + 1 fallback, API hata fallback'i, modül yok fallback'i, 32×32 küçük görselin atlanması, tasvirin gizlilik redaksiyonundan geçmesi.

### 3.1 Ortam değişkenleri (özet)

| Değişken | Varsayılan | Etki |
|---|---|---|
| `KOVAN_GOMULU_GORSEL_TASVIR` | `1` (açık) | `0`/`false`/`off`/`no`/`hayir` → gömülü görsel tasviri kapalı (fallback etiketi) |
| `KOVAN_GOMULU_GORSEL_MAX` | `40` | kitap başına en fazla tasvir çağrısı |
| `KOVAN_MARKER_RAM_GUARD` | `1` | `0` → RAM kontrolü kapalı (≥100 sayfa kuralı yine geçerli) |
| `KOVAN_RAM_LIMIT_GB` | — (yoksa limitsiz) | OCR RAM bütçesi; `gerekli > limit` → `marker_dilimli` |
| `KOVAN_MARKER_MIN_RAM_GB` | — | OCR için taban RAM gereksinimi |
| `VLLM_GPU_MEMORY_UTILIZATION` | alt sürece `0.60` | `marker_dilimli` alt süreç ortamı (naval_ocr §4.3) |
| `SURYA_INFERENCE_PARALLEL` | alt sürece `8` | `marker_dilimli` alt süreç ortamı |

## 4. Denklem sınırı ve `--ocr-zorla <slug>`

- **Sınır:** Native pypdf/pdfplumber yolu denklemleri **LaTeX/yapı olarak çıkaramaz**; PDF metin katmanındaki düz metin/sembol kalır (denetçi: 56 kitapta 13.423 Eq. referansı, 52 kitapta 13.204'ü LaTeX'siz). Denklem yoğun PDF'lerde marker OCR yolu (`extract_images=False`, Surya VLM) daha iyi LaTeX üretir; ancak GPU/RAM maliyeti vardır ve bu turda GPU koşusu yapılmaz.
- **Bayrak:** `--ocr-zorla <slug>` o PDF'yi (md taze olsa ve native metin temiz olsa bile) OCR yoluna zorlar:
  - `main`: `done()` atlanır, `native_kalite` uygun olsa bile native yazım yapılmaz; `ocr_plani(..., zorla=True)` devreye girer.
  - Seçim: PDF sayısı `>= 100` veya RAM yetersiz → `marker_dilimli.py --dilim 25` (+ `VLLM_GPU_MEMORY_UTILIZATION=0.60`, `SURYA_INFERENCE_PARALLEL=8`); aksi halde `marker_single`.
  - Yalnız bu slug işlenir; eşleşen PDF yoksa `UYARI: PDF bulunamadi: <slug>`.
  - `--kuru-kosu --ocr-zorla <slug>` yalnız planı yazar (OCR başlatmaz, dosya yazmaz); `neden` alanında `ocr-zorla` görünür.
  - Örnek: `python scripts/marker_runner.py --kuru-kosu --ocr-zorla adaptive-control` → `yol: marker_dilimli`, `--dilim 25`, `VLLM_GPU_MEMORY_UTILIZATION=0.60`, `SURYA_INFERENCE_PARALLEL=8`.
  - İşlem öncesi mevcut md'nin yedeğinin alınması önerilir (OCR çıktısı `cleaned/<slug>/<slug>.md`'nin üzerine atomik yazar).

## 5. Bozuk OCR kitapları ve `--bozuklari-dene`

K2'nin 5 bozuk OCR kitabı `native_kalite` ile reddedilir; ancak md'leri (eski bozuk md) PDF'ten taze olduğu için `done(pdf)` "ZATEN VAR" deyip atlıyordu.

| Kitap | Sayfa | `karisik_duzeltilmis` | Gerekli RAM (formül) | Plan (limit 4 GB) |
|---|---:|---:|---:|---|
| aircraft-flight-dynamics-and-control | 378 | 0.02919 | ~8.3 GB | `marker_dilimli` |
| adaptive-control | 461 | 0.00872 | **9.8 GB** | `marker_dilimli` |
| nonlinear-systems | 575 | 0.01044 | ~11.8 GB | `marker_dilimli` |
| optimal-state-estimation | 372 | 0.00717 | ~8.2 GB | `marker_dilimli` |
| aeroelasticity | 532 | 0.00536 | ~11.1 GB | `marker_dilimli` |

- **Bayrak:** `--bozuklari-dene` (`main` ve `--kuru-kosu`):
  - md taze olsa bile `native_kalite(pdf)` çağrılır; **yalnız bozuk metin katmanı olan kitaplar** (neden `bozuk-OCR`/karisik/sessiz vb. — PDF'te metin VAR ama kalitesi bozuk) OCR planına alınır (sayfa ≥100 veya RAM yetersiz → `marker_dilimli`, aksi halde `marker_single`). Uygun olan kitaplar "ZATEN VAR" ile atlanır.
  - Neden `metin-yok` (taranmış PDF; metin katmanı hiç yok) ve md taze ise md zaten OCR çıktısı varsayılır → **"ZATEN VAR"** (yeniden OCR yok). Taranmış PDF'yi yine de OCR'a zorlamak için `--ocr-zorla <slug>` / `--redo <slug>` kullanılır.
  - Varsayılan davranış (bayrak yok) değişmez: taze md "ZATEN VAR".
  - `--kuru-kosu --bozuklari-dene`: hiçbir şey yazmaz, OCR başlatmaz; yalnız bozuk metin katmanlı kitaplar için `PLAN: <slug>`, `yol: marker_dilimli`, `--dilim 25`, ortam satırları basılır. Diğer kitaplar (uygun + `metin-yok`/taranmış) `ZATEN VAR`. (Gerçek space'te 90 PDF'den yalnız 5'i — aircraft-flight-dynamics-and-control, adaptive-control, nonlinear-systems, optimal-state-estimation, aeroelasticity — PLAN; `aerodynamics-for-naval-aviators` ve `optimal-estimation-frank-lewis` `metin-yok` + taze md → ZATEN VAR.)
  - Gerçek OCR gece işidir: dilim 25 ile süreç tepe RSS ~0.7–1.5 GB (RAM limiti 4 GB'a sığar); GPU vLLM ayarları `docs/naval_ocr.md` §4.3 (`VLLM_GPU_MEMORY_UTILIZATION=0.60`, `SURYA_INFERENCE_PARALLEL=8`). Bu görevde **GPU'lu OCR çalıştırılmadı**; testler yalnız plan/dry-run ve mock'lu fallback doğrular.
- **Yeniden OCR komut örnekleri (gece işi; bu oturumda çalıştırılmaz):**

```powershell
# Önce salt okunur plan (5 kitap + komut/dilim/ortam)
$env:PYTHONIOENCODING='utf-8'
python scripts/marker_runner.py --kuru-kosu --bozuklari-dene

# Tek kitap (örnek: adaptive-control; 461 s -> marker_dilimli, dilim 25)
python scripts/marker_runner.py --ocr-zorla adaptive-control

# Beş kitabın tamamı (yalnız bozuk metin katmanlılar işlenir; uygun + metin-yok/taranmış ZATEN VAR)
python scripts/marker_runner.py --bozuklari-dene
#   alt süreç ortamı otomatik: VLLM_GPU_MEMORY_UTILIZATION=0.60, SURYA_INFERENCE_PARALLEL=8
#   RAM limiti 4 GB iken 5 kitap da marker_dilimli (--dilim 25) planlanır.

# Tek kitabı zorla yeniden işlemenin alternatifi (native_kalite reddi zaten OCR'a yönlendirir):
python scripts/marker_runner.py --redo adaptive-control
```

- **Not:** `--bozuklari-dene` kalite kapısını **PDF'in metin katmanına** uygular; yeniden OCR ile iyi md üretilse bile PDF'in eski metin katmanı hâlâ reddedilir. Bu yüzden yeniden OCR koşusundan sonra normal çalıştırın (bayraksız: taze md "ZATEN VAR"); bayrak yalnız bilinçli yeniden OCR için kullanılmalıdır. Marker dilimli çıktısı `cleaned/<slug>/<slug>.md`'ye yazılır; `marker_dilimli` rc=2 (kısmi dilim) başarısız sayılır (`dilimli-kismi rc=2`, `main` rc=2).
- **Gerçek space doğrulaması (2026-12-23, salt okunur):** `python scripts/marker_runner.py --kuru-kosu --bozuklari-dene` (KOVAN_SPACE=D:\kovan\spaces\aero-control, limit 4 GB) → 87 PDF'ten **82 ZATEN VAR, 5 PLAN**: adaptive-control (461 s.), aeroelasticity (532 s.), aircraft-flight-dynamics-and-control (378 s.), nonlinear-systems (575 s.), optimal-state-estimation (372 s.) — beşi de `marker_dilimli`, `--dilim 25`, `VLLM_GPU_MEMORY_UTILIZATION=0.60`, `SURYA_INFERENCE_PARALLEL=8`. `aerodynamics-for-naval-aviators` ve `optimal-estimation-frank-lewis` dâhil taranmış PDF'ler `red: metin-yok` + taze md → **ZATEN VAR**. Koşu ~14,6 dk sürdü (87 PDF'in tüm sayfaları için `native_kalite` metin çıkarımı yapar; yazma/OCR yok).

## 6. Testler

```powershell
$env:PYTHONIOENCODING='utf-8'
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_marker_dilimli.py"   # 77 OK
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_marker_ram.py"      # 6 OK
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_fixes.py"           # 14 OK
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_grinder.py"         # 31 OK
```

Yeni testler (`tests/test_marker_dilimli.py`; toplam 80 test): `YapiCikarimTest` (10 test: saf `tablolari_md`, pdfplumber tablo + `native_extract` pipe tablo, pdfplumber yok/hatalı graceful, görsel kaydı + tasvirli md, `KOVAN_GOMULU_GORSEL_TASVIR=0`, `KOVAN_GOMULU_GORSEL_MAX=1`, API hata fallback, modül yok fallback, <64 px atlama, tasvir gizlilik redaksiyonu), `OcrPlaniTest.test_zorla_ocr_nedeni_ve_yol_secimi`, `KuruKosuTest` (11 test: `--bozuklari-dene` bozuk metin katmanında plan, RAM yeterli `marker_single`, bayrak kapalı `ZATEN VAR`, native uygun `ZATEN VAR`, `metin-yok` + md taze → `ZATEN VAR` (kuru + `main`), `metin-yok` + `--ocr-zorla` → PLAN, gerçek CLI `--kuru-kosu --bozuklari-dene`, `--ocr-zorla` native temizde OCR planı + 105 sayfa dilimli, CLI `--ocr-zorla` yalnız slug, `main --bozuklari-dene` dilimli yoksa rc=2). Testlerde `gorsel_donustur.aciklama_uret` mock'tur; fitz/PIL yoksa ilgili testler `skipTest` ile atlanır (bu makinede kurulu, çalışıyor). GPU/LLM/ağ/gerçek OCR yoktur.

## 7. Sınırlar ve açık işler

- **Mevcut 90 kitap:** Yeniden dönüştürülmedi; eski md'lerde tablo/görsel çıkarımı yoktur (denetçi: 87 kitapta 0 görsel). Bu özellikler yalnız yeni dönüşümlerde (`--redo`, yeni PDF, `--ocr-zorla`, `--bozuklari-dene`) devreye girer.
- **OCR yolu görselleri:** `marker_single`/`marker_dilimli` `extract_images=False` ile çalışır; taranmış/OCR kitapların gömülü görselleri çıkarılmaz (naval 420 s. md'de 0 görsel). Bu tur kapsamı dışı (ileri iş: marker görselleri veya sayfa render + görsel tasviri).
- **Tablolar:** pdfplumber çizgili/ızgara tabloları iyi yakalar; çizgisiz/akan tablolar kaçabilir; birleşik hücreler düzleştirilir; tablo içeriği yalnız md'ye eklenir (`index/tables/tables.jsonl` üretilmez — bu ofis dönüştürücüsünün işi).
- **Denklemler:** Native çıkarım denklem yapısını vermez; `--ocr-zorla` tam OCR maliyetlidir ve GPU gerektirir. Denklem yoğun PDF'ler için 7. tur/gece işi önerilir.
- **Görsel tasviri:** Model çıktısı piksel-birebir değildir; kitap başına 40 tasvir sınırı maliyet içindir; tasvirler `cleaned/<slug>/<slug>.md` içine metin olarak girer (ayrı görsel chunk/indeks yok; dosyalar `sources/figures/<slug>/` altında saklanır).
- **`--bozuklari-dene` tekrarı:** Bayrak her çalıştırmada **bozuk metin katmanlı** kitapları yeniden OCR'a sokar (metin katmanı düzeltilmediği için; yukarıdaki not); `metin-yok`/taranmış kitaplar md taze olduğu sürece `ZATEN VAR` ile atlanır. Koşu sonrası bayraksız çalıştırılmalıdır; taranmış bir PDF'yi yeniden OCR için `--ocr-zorla <slug>` / `--redo <slug>` kullanılır.
- **Entegrasyon:** `kovan_grind.stage_convert` aynı `marker_runner.py`'yi argümansız çağırır; varsayılan akış değişmediği için grinder'da değişiklik gerekmez. Yeni bayraklar (`--ocr-zorla`, `--bozuklari-dene`) manuel/gece koşusu içindir. `--kuru-kosu` salt okunur plan içindir.

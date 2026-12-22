# KOVAN — Naval OCR: marker Python API ile tek süreçte dilimli OCR (İş Paketi C1, 2026-12-22)

**Hedef:** `sources/raw/aerodynamics-for-naval-aviators.pdf` — 420 sayfa, Google Books taraması, pypdf metin katmanı 0 (H. H. Hurt, *Aerodynamics for Naval Aviators*, NAVWEPS 00-80T-80, 1960).
**Araç (yeni, kalıcı):** `scripts/marker_dilimli.py` · **Testler:** `tests/test_marker_dilimli.py` (38 test, model/GPU gerektirmez)
**Sonuç:** **420/420 sayfa**, **17/17 dilim başarılı**, kalıcı başarısız dilim yok. Birleşik md **944.377 bayt / 936.562 karakter**, **420 sayfa işareti** (`<!-- s.1 -->` … `<!-- s.420 -->`, kesin artan, tekil, eksiksiz). Eski 57.399 baytlık kısmi md'nin yerine yazıldı; yedek: `Temp\ivmex\veri_yedek_2026-12-22\naval_oncesi2\`.
**Test:** `python -m unittest tests.test_marker_dilimli -v` → **38 OK** · `python -m unittest discover -s tests` → **227 OK** (portability dahil).

---

## 1. Neden CLI dilimleme değil? (marker 2.2.1 API bulguları)

Kurulu paket yapısı beklenenden farklı (2.2.1): `marker.scripts.convert_single` / `marker.scripts.convert`, `marker.converters.pdf.PdfConverter`, `marker.renderers.markdown.MarkdownRenderer`, `marker.models.create_model_dict` / `shutdown_models`, `marker.output.save_output` / `text_from_rendered`.

| Bulgu | Kanıt / sonuç |
|---|---|
| CLI her çağrıda Surya VLM motorunu yeniden başlatıyor | `marker_single --page_range 5-8` (4 sayfa) → **514,3 sn**, 15,3 KB md (`naval_slice_test.log`). Sürenin ~500 sn'si model yükleme; dilimleme CLI ile pratik değil. |
| Ağır yükleme `create_model_dict`'te değil, **ilk `generate()` çağrısında** | `create_model_dict(load_indra=True, no_server=False)` = **1,4 sn** (Indra ONNX + Surya istemcisi; süreç RSS ~0,24 GB). Gerçek yükleme: GPU'da `surya.inference` → **Docker `vllm/vllm-openai:v0.25.1`** konteyneri (`surya-vllm-<port>`), model `datalab-to/surya-ocr-2.5` (~1,3 GB ağırlık, `~/.cache/huggingface`'ten). Ölçülen açılış: **~3,9–4 dk** (232 sn; ilk soğuk açılışta 251,7 sn'lik dilimin ~226 sn'si). |
| `page_range` 0-tabanlı sayfa listesi; `page_id` orijinal PDF indeksi | `marker.util.parse_range_str("5-10")` → `[5..10]`; `config["page_range"] = [...]`. `DocumentBuilder` sayfayı `page_id=p` ile kurar (dilimde de korunur). CLI testi `--page_range 5-8` meta'sında `page_stats[].page_id = 5,6,7,8`. |
| Varsayılan markdown çıktısında sayfa sınırı **yok** | CLI 5-8 çıktısında: `<span id=` 0, `<img` 0, `_page_` 0. `MarkdownRenderer.paginate_output=False` varsayılan. |
| Sayfa sınırı API'de açılabilir | Renderer config: `paginate_output=True` + özel `page_separator` → marker her sayfanın başına `{page_id}<ayirici>` yazar (`Markdownify.convert_div`). `page_separator="@@KOVAN_SAYFA_SINIRI@@"` → `dilim_md_birlestir` bunu `<!-- s.<page_id+1> -->`'ya çevirir; böylece **dilim içinde de** sayfa sayfa işaret çıkar. |
| Görsel çıkarımı kapatılabilir | `extract_images=False` (CLI `--disable_image_extraction` karşılığı) → md'de görsel referansı yok (çıktıda `_page_*` / `<img>` = 0), eski `_page_*.jpeg` dosyalarıyla çakışma yok. |
| Modlar | GPU'da varsayılan `balanced`: taranmış sayfalar tam sayfa **Surya VLM OCR** (her sayfa tek istek; tablo onarımı ek istekler). CPU'da varsayılan `fast`: süreç içi **Indra ONNX**, Docker/vLLM yok. `marker_dilimli.py` `auto` → GPU'da `balanced`, CPU'da `fast` (`kovan_paths.device()` / `KOVAN_DEVICE`). |
| Sayfa belleği neden patlıyordu | Tek seferde 420 sayfa: belge ağacı tüm sayfaların lowres (96 dpi) + highres (192 dpi) görüntülerini ve bloklarını tutar → 7–9 GB WS (önceki çökmeler). 25 sayfalık dilimde süreç tepe RSS'i **1,16–1,53 GB**'da kalır. |

---

## 2. Yaklaşım: tek süreç — model bir kez, dilim döngüsü

`scripts/marker_dilimli.py` akışı:

1. `kovan_paths` kararları: `kp.device()` → `TORCH_DEVICE`; `kp.hf_home()` → `HF_HOME`; offline bayrakları; `kp.ram_limit_gb()` → dilim RAM planı; `--mod auto` → cihaza göre `balanced`/`fast`.
2. `marker.models.create_model_dict(...)` **bir kez** (süreç başına 0,5–2,2 sn).
3. `dilim_sinirlari(ilk, son, dilim)` → 0-tabanlı dahil aralıklar (naval: `0..419`, dilim 25 → 17 dilim; son dilim 20 sayfa).
4. Her dilim için `PdfConverter(config={mode, extract_images: False, page_range: [a..b], paginate_output: True, page_separator: SAYFA_AYIRICI, output_format: "markdown"}, artifact_dict=models, renderer=MarkdownRenderer)` → `rendered.markdown` alınır.
5. Dilim çıktısı **hemen** çalışma dizinine atomik yazılır (`dilim_XXXX_YYYY.md` + `.json`: süre, RSS, commit, dilim tepe RSS, süreç tepe RSS, `page_ids`, karakter) → `--devam` ile yeniden kullanılabilir (checkpoint).
6. Dilimden sonra `gc.collect()` + (torch yüklüyse) `torch.cuda.empty_cache()`; `_TepeIzleyici` dilim süresince RSS'i 0,5 sn'de bir örnekleyip **dilim tepe RSS**'ini ölçer; hata olan dilimde `_surya_sifirla` (backend tutamacı bırakılır; sonraki deneme yeniden bağlanır/başlatır) + `--tekrar` (varsayılan 2 ek deneme).
7. Dilimler `dilim_md_birlestir([(ilk_sayfa, ham_md), ...], baslik=pdf.stem)` ile birleştirilir: `# aerodynamics-for-naval-aviators` + `<!-- s.N -->` + sayfa metni; `os.replace` ile `--out`'a yazılır. Çıkış kodu: 0 tüm dilimler OK, 2 kalıcı başarısız dilim var (delik raporlanır), 1 kullanım/ön koşul hatası.
8. Çıkışta `shutdown_models(models)`: bu sürecin başlattığı vLLM konteyneri durur (attach/`SURYA_INFERENCE_KEEP_ALIVE=1` modunda no-op).

Saf fonksiyonlar (test edilebilir, model/GPU gerektirmez): `dilim_sinirlari`, `sayfa_ayirici_ayikla`, `kovan_isaretleri_ayikla`, `kovan_isaretleri_normallestir`, `kovan_isaret_sayilari`, `eksik_sayfalar`, `aralik_ozeti`, `dilim_md_birlestir`, `tahmini_ram_gb`, `ram_plani`, `mod_coz`.

---

## 3. Küçük doğrulama (s.5–10, 6 sayfa)

| Koşu | Süre | Çıktı | Bellek (süreç) | Not |
|---|---:|---|---|---|
| Prototip (`Temp\ivmex\naval_api_proto.py`, soğuk) | **251,7 sn** (sunucu açılışı ~226 sn + 6 sayfa VLM ~24 sn) | 23.630 kr, 0 görsel, `page_id` 5..10 (6 ayırıcı) | RSS 0,28 GB | GPU 11.894 MiB dolu / 104 MiB boş (varsayılan `VLLM_GPU_MEMORY_UTILIZATION=0.85`!). Import 11,7 sn, `create_model_dict` 1,4 sn. |
| Üretim aracı (sıcak sunucuya attach) `--dilim 6 --ilk-sayfa 5 --son-sayfa 10` | **15,7 sn** (2,61 sn/sayfa) | 24.001 kr; birleşik md 24.281 bayt / 23.952 kr; **6 işaret: s.6…s.11**; başlık `# aerodynamics-for-naval-aviators`; 0 görsel ref | RSS 0,68 GB, **tepe 0,90 GB**, commit 2,33 GB | `--devam` ile ikinci koşu 0,6 sn. `exit 0`. |

**Kalite karşılaştırması:** CLI dilimi (s.5–8, 4 sayfa) 15.305 kr (3,8 KB/sayfa) ↔ yeni araç 6 sayfa 24.001 kr (4,0 KB/sayfa). Prototip ile üretim aracı çıktısı satır bazında **%99,2 benzer** (fark yalnız tablo ayırıcı satırı biçimi); CLI dilimindeki 209 ayırt edici kelimenin **%100'ü** yeni çıktıda var. İşaretler `s.6`…`s.11` doğru sayfalarda (0-tabanlı 5..10 → 1-tabanlı 6..11).

---

## 4. Tam koşu (420 sayfa, 17 dilim × 25 sayfa)

### 4.1 Dilim tablosu (checkpoint `naval_dilimler\dilim_*.json`)

| # | Sayfa (0-tab.) | Sayfa | Süre (sn) | sn/sayfa | md (bin kr) | Dilim tepe RSS (GB) | RSS sonra (GB) | Commit (GB) | Not |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | 0–24 | 25 | 71,7 | 2,87 | 71,0 | 1,48 | 0,70 | 2,34 | eski vLLM ayarları (0.85 / 16) |
| 2 | 25–49 | 25 | 80,2 | 3,21 | 44,4 | 1,53 | 0,74 | 2,38 | " |
| 3 | 50–74 | 25 | 85,4 | 3,42 | 50,3 | 1,52 | 0,74 | 2,39 | " |
| 4 | 75–99 | 25 | 265,8 | 10,63 | 44,3 | 1,24 | 0,70 | 2,34 | **vLLM sunucu açılışı (~232 sn) + VLM 34 sn**; ayarlı (0.60 / 8) |
| 5 | 100–124 | 25 | 36,0 | 1,44 | 55,3 | 1,25 | 0,69 | 2,33 | sıcak |
| 6 | 125–149 | 25 | 30,9 | 1,24 | 63,5 | 1,26 | 0,73 | 2,38 | |
| 7 | 150–174 | 25 | 33,9 | 1,36 | 58,8 | 1,24 | 0,71 | 2,35 | |
| 8 | 175–199 | 25 | 29,6 | 1,18 | 66,7 | 1,25 | 0,74 | 2,38 | |
| 9 | 200–224 | 25 | 24,1 | 0,96 | 44,4 | 1,25 | 0,72 | 2,36 | |
| 10 | 225–249 | 25 | 25,9 | 1,04 | 42,5 | 1,24 | 0,69 | 2,34 | |
| 11 | 250–274 | 25 | 24,0 | 0,96 | 44,8 | 1,23 | 0,72 | 2,36 | |
| 12 | 275–299 | 25 | 26,2 | 1,05 | 53,2 | 1,25 | 0,72 | 2,37 | |
| 13 | 300–324 | 25 | 35,1 | 1,40 | 60,0 | 1,25 | 0,70 | 2,35 | |
| 14 | 325–349 | 25 | 41,4 | 1,66 | 54,9 | 1,26 | 0,73 | 2,37 | |
| 15 | 350–374 | 25 | 32,1 | 1,28 | 57,9 | 1,26 | 0,73 | 2,37 | |
| 16 | 375–399 | 25 | 32,8 | 1,31 | 70,9 | 1,25 | 0,70 | 2,35 | |
| 17 | 400–419 | 20 | 26,7 | 1,33 | 59,4 | 1,16 | 0,72 | 2,36 | son dilim |

- Kayıtlı dilim süreleri toplamı: **901,8 sn = 15,0 dk** (dilim 4'ün 265,8 sn'si dahil; onun ~232 sn'si sunucu açılışı, VLM 25 sayfa **34 sn**).
- **Sıcak dilimler** (100–419, 13 dilim): ort **30,7 sn**, min 24,0, max 41,4 → **~1,3 sn/sayfa**.
- **Süreç bellek tepe değeri: 1,53 GB** (dilim 25–49); ayarlı sunucuyla 1,16–1,26 GB / 25 sayfa; dilim sonrası RSS 0,69–0,74 GB, commit 2,33–2,39 GB. Dilim başına artış yok (17 dilim boyunca sabit).
- Başarısız dilim: **0 kalıcı** (dilim 75–99 ilk denemede VM donmasıyla kesildi, ayar sonrası tek seferde tamamlandı — §4.3).

### 4.2 Toplam süre (duvar saati) ve koşu düzeni

| Aşama | Saat | Süre |
|---|---|---:|
| 1. koşu başlangıcı (sıcak sunucuya attach) → dilim 0–74 | 11:43:46 → 11:47:45 | 4,0 dk (3 dilim: 71,7 + 80,2 + 85,4 sn) |
| **Dilim 75–99 takılması** (WSL VM donması, §4.3) | 11:47:46 → ~12:03 | ~15 dk (teşhis + VM/Docker kurtarma) |
| Ayarlı yeni koşu: sunucu açılışı + dilim 75–99 | 12:04:09 → 12:08:38 | 4,5 dk (açılış ~232 sn + çıkarım 34 sn) |
| Partiler: dilim 100–419 (13 dilim, aynı sıcak sunucu, `--devam`) | 12:10:41 → 12:18:05 | 7,4 dk (toplam 398,7 sn çıkarım) |
| Final birleştirme (`--devam`, tüm checkpoint'ler) | 12:19:10 → 12:19:19 | 6,8 sn (model sözlüğü 1,8 sn; çıkarım yok) |

**İlk başlangıçtan bitişe:** 11:43:46 → 12:18:05 = **34 dk 19 sn** (donma + kurtarma + sunucu yeniden açılışı dahil). Donma olmasaydı ayarlı ayarlarla beklenen: sunucu açılışı ~4 dk + 17 dilim × ~32 sn ≈ **~13–14 dk**.

### 4.3 Koşu sırasında WSL VM donması — neden, kanıt, çözüm (dürüst rapor)

**Olay:** Dilim 75–99 11:47:46'da başladı ("Surya VLM inference 0/25") ve ilerlemedi. Belirtiler: `http://127.0.0.1:51660/health` zaman aşımı; `docker logs` → `500 Internal Server Error`; `docker ps` asılı kalıyor; `wsl -d docker-desktop sh -c "free -m"` → **Mem 5921 total / 5551 used / 74 free / 105 available; Swap 4096 / 4096 used / 0 free**; `/proc/pressure/memory` → `some avg10=59,25 full avg10=59,20`. WSL VM 6 GB RAM + 4 GB swap ile tamamen tıkanmış (thrash).

**Kök neden:** İlk vLLM sunucusu **varsayılan** `VLLM_GPU_MEMORY_UTILIZATION=0.85` ile açılmıştı: `nvidia-smi` → **11.894 MiB kullanılan / 104 MiB boş** (12.282 MiB kartın neredeyse tamamı). VRAM'de yer kalmayınca WDDM GPU ayırmalarını WSL VM belleğine taşır; buna vLLM host sürecinin kendisi (~4,7 GB: CUDA/torch kütüphaneleri, modelin CPU kopyası, mm işleme) + kardeş konteynerler eklenince 6 GB'lık VM sınırı aşılır (başlangıçta ~1 GB swap, ~90 sayfa sonra 4 GB swap dolu). Bu, daha önceki tam-doküman `marker_single` çökmeleriyle **aynı kök**: 7–9 GB WS + ~11,9 GB VRAM.

**Müdahale (kardeş projeye etki):**
1. Takılı istemci süreci durduruldu (dilim 0–74 checkpoint'te güvendeydi; en fazla uçuştaki dilim kaybedilir).
2. `wsl --terminate docker-desktop` (4,5 sn) — ancak Docker motoru kendiliğinden gelmedi; Docker Desktop süreçleri kapatılıp `Docker Desktop.exe` yeniden başlatıldı (~12:03'te `docker ps` yanıt verdi).
3. Kardeş KOVAN 2.0 konteynerleri (`kovan-postgres`, `kovan-temporal`, `kovan-temporal-ui`) restart politikalarıyla **otomatik geri geldi** (`kovan-postgres`/`kovan-temporal` healthy). Takılı `surya-vllm-51660` konteyneri `--rm` olduğu için VM ile birlikte gitti; bayat sentinel (`~/.cache/datalab/surya/vllm_server.json`) silindi.

**Ayar (12 GB VRAM + 6 GB WSL VM için öneri):**

```
VLLM_GPU_MEMORY_UTILIZATION=0.60     # vLLM VRAM hedefi ~7,4 GB; ölçülen kullanım ~8,7–9,3 GB / kart 12,3 GB (2,7–3,3 GB boş)
SURYA_INFERENCE_PARALLEL=8           # istemci eşzamanlı istek 16 yerine 8
SURYA_INFERENCE_TIMEOUT_SECONDS=240  # takılan istekte 10 dk yerine 4 dk'da hata (retry + _surya_sifirla devreye girer)
SURYA_INFERENCE_KEEP_ALIVE=1         # sunucu süreç çıkışında da yaşar; --devam sonraki koşu aynı sunucuya bağlanır
```

**Ayarlı koşu (12:04:09–12:18:05):** Yeni sunucu (`surya-vllm-62824`) ~232 sn'de açıldı; VM içi `free -m` izlemesi: yükleme sırasında swap 0,1 GB; dilim 75–99 sonrası swap 1,1 GB; dilim 100–124 sonrası 2,9 GB; dilim 125–149 sonrası 3,0 GB; sonrasında **~4,0 GB swap kullanılı / ~0,4–0,8 GB boş RAM'de sabit** kalarak 15 dilim (~345 sayfa) hiç ek donma olmadan tamamlandı. GPU: dilim sonrası 8,7–9,25 GB kullanılan / 2,7–3,3 GB boş.

**Ders:** Süreç RSS'i (1,3–1,5 GB) sorun değildi; dar boğaz **WSL VM'in 6 GB RAM + 4 GB swap sınırı ile vLLM'in VRAM doygunluğu** idi. `KOVAN_RAM_LIMIT_GB` bu VM belleğini kapsamaz; `docs/ram_analizi.md` §5–6'daki "tek süreçte sayfa-aralığı döngüsü" fikri doğruydu, tamamlayıcı koşul vLLM VRAM tavanını düşürmektir.

---

## 5. `KOVAN_RAM_LIMIT_GB` (4 GB) ile ilişki

- **Tam koşu varsayılan limitle koşuldu:** `KOVAN_RAM_LIMIT_GB=4` (`.env`). İlk koşu logu: `RAM butcesi: tahmini ~2.73 GB <= KOVAN_RAM_LIMIT_GB=4.0 GB (uygun) (dilim=25, bos RAM=5.97 GB)` — koşu anındaki muhafazakâr sabitlerle (1,6 + 0,045×sayfa). Ölçümden sonra sabitler güncellendi: **0,7 + 0,045×sayfa** (25 sayfa → **1,82 GB** tahmin; 6 sayfa → 0,97 GB; ölçülen: 1,23–1,53 GB / 25 sayfa, 0,90 GB / 6 sayfa → tahmin güvenli tarafta). Final birleştirme logu: `tahmini ~1.82 GB <= KOVAN_RAM_LIMIT_GB=4.0 GB (uygun)`.
- `kovan_paths` arka plan bekçisi **hiç tetiklenmedi** (süreç RSS'i ≤ 1,53 GB); dilim boyu otomatik küçültülmedi. Limit daha küçük olsaydı (ör. 1,5 GB) `ram_plani` dilimi `(limit−0,7)/0,045` sayfaya indirir ve loglardı; limit aşılırsa her dilimde `UYARI: dilim X-Y tepe RSS ... > KOVAN_RAM_LIMIT_GB=...` yazılır.
- **`KOVAN_RAM_LIMIT_GB=0` yalnız prototip + 6 sayfalık ilk doğrulama koşularında kullanıldı** (kısa denemelerde bekçi kırpması karışmasın diye). Tam koşu, partiler ve final birleştirme **limit=4 aktif** iken yapıldı.
- Limit yalnız **süreç** RSS'ini (Python: 0,7 GB ortalama, 1,53 GB tepe) kapsar; Surya VLM'in Docker/WSL VM içindeki belleğini kapsamaz (bkz. §4.3). `KOVAN_RAM_LIMIT_GB=0` bu VM sorununu çözmez; çözüm vLLM VRAM ayarıdır.

---

## 6. Eski (kısmi) md → yeni md

| Ölçüt | Eski (kısmi) | Yeni |
|---|---:|---:|
| Bayt | 57.399 | **944.377** (16,5×) |
| Karakter | 57.313 | **936.562** |
| Sayfa işareti `<!-- s.N -->` | 28 (seyrek: 1,3,5,6,9,…,42) | **420** (s.1…s.420; kesin artan, tekil, eksik 0) |
| Kapsanan sayfa | ~42 sayfaya dağınık, Google Books ön yazısı ağırlıklı | 420/420 (0-tabanlı 0…419) |
| Görsel referansı (`_page_*` / `<img>`) | 29 jpeg referansı | **0** (görsel çıkarımı kapalı) |
| Başlık | yok | `# aerodynamics-for-naval-aviators` (sonra `<!-- s.1 -->`: kitap ana sayfası) |
| Satır / tablo satırı / başlık | — | 7.074 satır · 900 tablo satırı · 158 `#/##/###` başlık |

Sayfa uzunlukları (işaret arası kırpılmış metin): ort 2.213 kr, medyan 3.322 kr, max 8.392 kr (s.21); 237 sayfa ≥ 1.000 kr. **19 sayfa 0 kr** (boş sayfalar: s.2, 19, 42, 86, 136, 138, 159, 178, 201, 234, 282, 312, 322, 333, 342, 352, 360, 368, 390) ve **34 sayfa 1–39 kr** (yalnız şekil başlığı kalan şekil sayfaları: ör. s.50 "Figure 1.14 Drag Characteristics of Typical Airfoil Sections", s.150 "Figure 2.18 Principles of Propellers", s.250 "Figure 4.2 Dynamic Stability", s.350 "Figure 5.7 Examples of Fatigue Failures"). İşareti olan sayfa metinleri toplamı 929.515 kr.

Anahtar kelime sayımları (büyük/küçük harf duyarsız): drag 567 · angle of attack 429 · thrust 402 · stall 325 · lift coefficient 256 · airfoil 186 · Mach 149 · glide 130 · boundary layer 122 · sweepback 91 · high lift 79 · pitching moment 61 · center of pressure 17.

Dosyalar: cleaned md `D:\kovan\spaces\aero-control\cleaned\aerodynamics-for-naval-aviators\aerodynamics-for-naval-aviators.md` (sha256 `EFD0FD71…71DA6`); eski md yedeği `Temp\ivmex\veri_yedek_2026-12-22\naval_oncesi2\` (sha256 `7610A9F8…C8BA`, yazmadan önce doğrulandı). `_meta.json` ve eski `_page_*.jpeg` dosyalarına **dokunulmadı** (eski meta artık yeni md'yi tam tanımlamaz; lead gerekirse yeniler). `outputs/logs/marker_run.csv`'ye dokunulmadı.

---

## 7. Örnek alıntılar (yeni md'den)

**s.1 (kitap ana sayfası):**
```
<!-- s.1 -->
# AERODYNAMICS FOR NAVAL AVIATORS

BY  
H. H. HURT, JR.  
UNIVERSITY OF SOUTHERN CALIFORNIA

ISSUED BY  
THE OFFICE OF THE CHIEF OF NAVAL OPERATIONS  
AVIATION TRAINING DIVISION

U.S. NAVY, 1960

NAVWEPS 00-80T-80
```

**s.3:** `## **PREFACE**` — "The purpose of this textbook is to present the elements of applied aerodynamics and aeronautical engineering which…"

**s.6 (İçindekiler tablosu, sayfa işaretleri arası):**
```
<!-- s.6 -->
| <b>Interpretation of the lift equation.....</b> | <b>Page</b><br><b>23</b> |
| Lift coefficient versus angle of attack         |                          |
| Stall speed and angle of attack                 |                          |
...
```

**s.100 (yaklaşık 100 civarı; kenar kırpılması gürültüsü görünür):**
> `## QUIRED THRUST AND POWER TIONS the principal items of flight perform-olve steady state flight conditions and lum of the airplane. For the airplane in in steady level flight, equilibrium obtained by a lift equal to the air-eight and a powerplant thrust equal to plane drag.` … (bu sayfada taramanın sol kenarı kırpıldığı için satır başları eksik; aynı dilimdeki s.101–s.124 normal akıcılıkta).

**s.101 (formüller LaTeX):**
> `Thus, induced power required will vary with lift, aspect ratio, altitude, etc., in the same manner as the induced drag. … $$\frac{Pr_{i_2}}{Pr_{i_1}} = \frac{V_1}{V_2}$$ where $Pr_{i_1}$ = induced power required corresponding to some original speed, $V_1$ $Pr_{i_2}$ = induced power required correspondi…`

**s.300–301 (şekil sayfaları):** `**Figure 4.27. Static Lateral Stability**` · `*Figure 4.28. Contribution of Components to Lateral Stability*`

**s.395 (düz metin, frenler):**
> `brakes does not produce the maximum coefficient of friction. The incipient skid condition will produce the maximum coefficient of friction but this peak is difficult to recognize and maintain without an antiskid system. Judicious use of the brakes is necessary to obtain the peak coefficient of friction but not develop a skid or locked wheel which could cause tire failure, loss of control, or considerable reduction in the friction coefficient.`

**s.419–420 (dizin tabloları):** `| endurance | | | off-optimum. . . . . | 172 | landing gear configuration stability. . . . 305 | ...`

---

## 8. Kalıcı kullanım: `scripts\marker_dilimli.py`

```
python scripts\marker_dilimli.py <pdf> --out <cleaned.md> [--dilim 25]
       [--ilk-sayfa 0] [--son-sayfa 419] [--mod auto] [--baslik ...]
       [--calisma-dizini DIR] [--devam] [--tekrar 2]
```

| Argüman | Anlam |
|---|---|
| `pdf`, `--out` | Kaynak PDF; yazılacak KOVAN sayfa işaretli markdown (atomik yazım) |
| `--dilim` | Dilim başına sayfa (varsayılan 25; RAM bütçesi yetmezse otomatik küçültülür, loglanır) |
| `--ilk-sayfa`, `--son-sayfa` | 0-tabanlı dahil aralık (marker `page_range` gibi); `--son-sayfa` verilmezse PDF sonu |
| `--mod` | `auto` (GPU→`balanced`, CPU→`fast`), `balanced`, `fast`, `vllm`, `surya`, `accurate`, `no_ocr`, `indra` |
| `--calisma-dizini` | Dilim checkpoint + `kosu.log` dizini (varsayılan: sistem temp / `kovan_marker_dilimli/<out.stem>`) |
| `--devam` | Kayıtlı tamamlanmış dilimleri yeniden kullan (kesilen koşuyu sürdürme) |
| `--tekrar` | Başarısız dilim için ek deneme sayısı (varsayılan 2; denemeler arası `_surya_sifirla`) |

- Cihaz/cihaz kararları: `KOVAN_DEVICE` → `kp.device()`; modeller `kp.hf_home()`; RAM bütçesi `kp.ram_limit_gb()`. Kodda gömülü makine yolu yok (`tests/test_portability.py` PASS).
- Naval için kullanılan komut (özet):
  ```
  set KOVAN_RAM_LIMIT_GB=4 & set VLLM_GPU_MEMORY_UTILIZATION=0.60 & set SURYA_INFERENCE_PARALLEL=8
  set SURYA_INFERENCE_TIMEOUT_SECONDS=240 & set SURYA_INFERENCE_KEEP_ALIVE=1
  python scripts\marker_dilimli.py sources\raw\aerodynamics-for-naval-aviators.pdf ^
         --out cleaned\aerodynamics-for-naval-aviators\aerodynamics-for-naval-aviators.md ^
         --dilim 25 --ilk-sayfa 0 --son-sayfa 419 --calisma-dizini <temp>\naval_dilimler --devam
  ```
  (`KOVAN_RAM_LIMIT_GB=0` yalnız kısa denemelerde bekçiyi susturmak için; varsayılan 4 GB ile de sorunsuz.)
- Çıktı biçimi: `# <başlık>\n\n<!-- s.1 -->\n...\n\n<!-- s.2 -->\n...\n` — KOVAN `marker_runner.native_extract` biçimiyle aynı işaret kuralı (1-tabanlı, PDF sırası).
- Koşu artefaktları (bu çalışmada, `Temp\ivmex\`): `naval_dilimler\` (17 `dilim_*.md` + `.json`, `kosu.log`), `naval_tam\aerodynamics-for-naval-aviators.md` (birleşik), `naval_b1..b5.out/err.log`, `naval_final_merge.log`, `naval_api_test\`, `naval_api_proto.py`, `naval_analiz.py`, `naval_analiz_cikti.txt`, `naval_test_marker_dilimli.log`, `naval_test_discover.log`.

**Testler:** `tests/test_marker_dilimli.py` — 38 test: `dilim_sinirlari` (tam bölünme, kalan, naval 420/25 → 17 dilim, hatalı girdiler), `sayfa_ayirici_ayikla`, `dilim_md_birlestir` (başlık + işaretler, dilim başı doğru sayfa, boş dilim, boş sayfa işareti, mevcut `<!-- s.N -->` normalizasyonu, yerel 0-tabanlı `page_id` kaydırma, eksik `page_id`'de kaymama, üst üste binen/geri giden dilimler), `kovan_isaretleri_*`, `eksik_sayfalar`, `aralik_ozeti`, `ram_plani` (limit altı/üstü, min dilim, boş RAM), `mod_coz`, CLI `--help` ve hatalı PDF çıkış kodu. `python -m unittest discover -s tests` → **227 test OK**.

---

## 9. Sınırlar

- **OCR gürültüsü (taranmış kitap):** Sayfa başlığı/altlık parçaları metne karışabilir; sol/sağ kenarı kırpılmış taramalarda satır başları eksik çıkar (s.100 örneği); şekil içi yazılar ve grafik etiketleri çoğunlukla okunmaz (şekil sayfalarında yalnız başlık kalır — 34 sayfa <40 kr, 19 sayfa boş); formüller `$$…$$`/`$…$` LaTeX olarak gelir, bazıları bozuk olabilir; tablolar markdown pipe tablosu içinde `<b>`/`<br>` HTML etiketleri taşıyabilir.
- **Sayfa başlığı/altlık ayıklama:** marker varsayılan `keep_pageheader_in_output=False` / `keep_pagefooter_in_output=False` ile üst/alt bilgi bloklarını çıkarır; yine de kalanlar gürültü olabilir. `--keep_headers_footers` bu araçta açılmadı.
- **Görseller çıkarılmadı** (0 jpeg). Eski `_page_*.jpeg` dosyaları yeni md'de referanssız (lead isterse temizler veya `extract_images=True` ile yeniden üretir).
- **Hız:** Ayarlı sıcak sunucuda ~1,0–1,7 sn/sayfa (25 sayfa ≈ 24–41 sn); ilk soğuk açılış ~4 dk (yük altında 8–9 dk'ya çıkabilir). Ayarsız varsayılan vLLM ile ~3 sn/sayfa + VM donma riski. CPU (`fast`/Indra) modu bu kitapta ölçülmedi (daha yavaş ve farklı kalite beklenir).
- **Donanım varsayımı:** 12 GB VRAM + 6 GB WSL VM için `VLLM_GPU_MEMORY_UTILIZATION=0.60`, `SURYA_INFERENCE_PARALLEL=8` gerekli; farklı GPU/RAM'de yeniden ölçülmeli. WSL VM 6 GB sınırı `.wslconfig`'te; bu çalışmada değiştirilmedi. WSL VM takılırsa: istemciyi durdur → `wsl --terminate docker-desktop` → gerekirse Docker Desktop'ı yeniden başlat → kardeş konteynerler restart politikasıyla geri gelir → `--devam` ile sürdür (checkpoint'ler kayıpsız).
- **Kapsam:** Bu iş paketinde yalnız cleaned md güncellendi; `_meta.json`, eski jpeg'ler, `marker_run.csv`, vektör/graf/fact-card'lara dokunulmadı (lead pipeline koşacak).

---

## 10. `marker_runner` entegrasyon önerisi (lead yapacak)

Mevcut `marker_runner.py` OCR'ı `marker_single` alt süreciyle yapıyor ve `ocr_ram_gerekli_gb(sayfa) = 1.5 + 0.018 × sayfa` (420 s → 9,1 GB) ile tek-seferlik tam-doküman bellek ihtiyacını modelliyor; `KOVAN_RAM_LIMIT_GB=4` ile bu yüzden `limit-yetersiz` yazıp atlıyor. Dilimli araç bu ihtiyacı sayfa sayısından bağımsız hale getiriyor:

1. **Yeni ihtiyaç formülü:** `dilimli_ram_gb(dilim) = 0.7 + 0.045 × dilim` (25 s. → ~1,8 GB tahmin; ölçülen tepe 1,16–1,53 GB). Sayfa sayısı arttıkça artmaz. Koşul: `bos_ram >= 2.5 GB` ve (`limit is None` veya `limit >= 1.8 GB`). Ek donanım koşulu: GPU yolu için VRAM'de ~3 GB boş + WSL VM'de vLLM host'u için ~4 GB alan (naval'de WSL 6 GB sınırında `VLLM_GPU_MEMORY_UTILIZATION=0.60` ile karşılandı).
2. **Çağrı:** `q < 600` (taranmış) PDF'te `marker_single` yerine (veya `limit-yetersiz`/`ram-yetersiz` durumunda) alt süreç:
   `[sys.executable, str(SCRIPTS/"marker_dilimli.py"), str(pdf), "--out", str(out_md(pdf)), "--dilim", "25"]`
   ortam: `subprocess_env()` + GPU'da `VLLM_GPU_MEMORY_UTILIZATION=0.60`, `SURYA_INFERENCE_PARALLEL=8`, `SURYA_INFERENCE_TIMEOUT_SECONDS=240` (`KOVAN_RAM_LIMIT_GB` olduğu gibi bırakılır; araç auto-shrink/raporlar). `--calisma-dizini` verilmezse temp'e yazar; istenirse `outputs/ocr_dilimleri/<slug>` verilerek `--devam` ile sürdürme sağlanır.
   Zaman aşımı: `timeout = max(1800, 600 + 30 * sayfa)` sn (soğuk açılış + ~3 sn/sayfa üst sınırı).
3. **Sonuç eşleme:** `rc == 0` → `marker-dilimli-ok` (log'a süre; `done(pdf)` md'yi görür). `rc == 2` → kısmi md (delikli) yazılmıştır: `marker-dilimli-kismi (N dilim atlandı)` olarak logla; `done()`'ın yanlışlıkla "tamam" saymaması için ya eski md'yi geri koy ya da kabul eşiğini (ör. `eksik sayfa ≤ %10`) açıkça uygula — lead kararı. `rc == 1` → ön koşul hatası (logla, OCR'ı atla).
4. **`marker_run.csv`:** lead isterse `marker-dilimli-ok` satırlarını işleyebilir; bu pakette CSV'ye dokunulmadı.
5. İsteğe bağlı: CPU'da (`KOVAN_DEVICE=cpu`) araç `fast`/Indra moduyla ve Docker'sız çalışır; taranmış PDF'ler için kalite/hız ölçülüp eşik buna göre ayarlanmalı.

---

## 11. Değişen / eklenen dosyalar

| Dosya | Durum |
|---|---|
| `scripts/marker_dilimli.py` | **YENİ** — kalıcı dilimli OCR aracı (stdlib + kovan_paths + tembel marker API) |
| `tests/test_marker_dilimli.py` | **YENİ** — 38 birim test (model/GPU gerektirmez) |
| `docs/naval_ocr.md` | **YENİ** — bu rapor |
| `spaces/aero-control/cleaned/aerodynamics-for-naval-aviators/aerodynamics-for-naval-aviators.md` | **GÜNCELLENDİ** (57.399 → 944.377 bayt); yedek `Temp\ivmex\veri_yedek_2026-12-22\naval_oncesi2\` |
| `Temp\ivmex\naval_dilimler\*`, `naval_tam\*`, `naval_*.log`, `naval_api_test\*`, `naval_api_proto.py`, `naval_analiz.py`, `wsl_diag.sh` | Geçici çalışma/kanıt dosyaları (Temp) |
| `_meta.json`, `_page_*.jpeg`, `outputs/logs/marker_run.csv`, `.env`, `marker_runner.py`, README | **Dokunulmadı** |

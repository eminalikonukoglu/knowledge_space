# KOVAN — Sistem RAM Analizi (2026-12-22, anlık görüntü + bileşen profili)

**Ölçüm:** `python scripts/ram_analizi.py --json outputs/logs/ram_anlik_2026-12-22.json`
**Anlık görüntü zamanı:** 2026-12-22 10:21:29 (naval OCR + 2. dalga graf çıkarımı koşarken)
**Makine:** 31,7 GB fiziksel RAM · Windows · RTX 4070 SUPER 12 GB (GPU ayrı)

---

## 1. Sistem özeti (10:21:29)

| Ölçüt | Değer | Yorum |
|---|---:|---|
| Fiziksel RAM | **29,37 / 31,71 GB kullanılıyor (%92,6)** | boş yalnız **2,35 GB** — sistem sıkışık |
| Swap / pagefile | 2,59 / 36,21 GB (%7,1) | henüz taşma yok ama pay file büyük (37 GB) |
| Süreç sayısı | 445 | |
| Bellek sıkıştırma | ~0,55 GB | Windows sıkıştırma devrede |
| Python başlatma gecikmesi | ~5–10 sn → 30 sn+ zaman aşımları | RAM baskısının pratik belirtisi (küçük komutlar bile yavaşladı) |

## 2. Kaynak bazında dağılım (commit/private — en anlamlı ölçü; WS = çalışma kümesi)

| Kategori | Adet | Private (GB) | WS (GB) | Not |
|---|---:|---:|---:|---|
| **WSL / Docker VM** (`vmmemWSL`) | 11 | **17,09** | 5,87 | `docker-desktop` WSL2 VM çalışıyor; `.wslconfig` memory=6GB, swap=4GB, autoMemoryReclaim=gradual. Private(commit) 17 GB — WSL VM commit rezervasyonu; fiziksel karşılığı ~5,8 GB |
| **KOVAN (python)** | 12 | **14,13** | 7,79 | Aşağıda ayrıştırıldı — en büyüğü **marker OCR 9,27 GB** + eski KOVAN v1 backend 2,86 GB |
| IDE / tarayıcı / kabuk | 93 | 11,62 | 9,24 | VS Code 23 süreç 5,11 GB · Chrome 29 süreç 2,90 GB · claude 1,11 · PowerShell 1,00 · ChatGPT 0,95 · copilotapp 0,48 |
| Diğer | 324 | 8,00 | 8,46 | xagt (Intel) 1,42 · svchost 0,56 · dotnet 0,45 · Everything 0,42 · diğer sistem/uygulama |
| ivmeX (harness/CLI) | 5 | 2,90 | 1,21 | 2 sunucu (32344 `serve --service` 762 MB, 4096 `serve --port 4096` 544 MB) + 3 CLI oturumu (~505–608 MB) |

### Tek tek en büyük 8 süreç

| PID | Süreç | Private (MB) | WS (MB) | Ne |
|---:|---|---:|---:|---|
| 28580 | `vmmemWSL` | 17.472 | 5.906 | Docker Desktop WSL2 VM |
| **7052** | python (`marker_single` → uv python) | **9.270** | **7.226** | **KOVAN: naval PDF OCR** (420 sayfalık taranmış Google Books PDF; surya OCR) |
| 10612 | python (`Desktop\KOVAN\backend\gomulu_kos.py sunucu --port 8000`) | 2.856 | 234 | **Eski KOVAN v1 masaüstü uygulaması** sunucusu (bu runtime'la ilgisi yok; boşta duruyor) |
| 22084 | python (`marker_runner.py --redo naval`) | 1.427 | 343 | OCR'ı başlatan runner (parent) |
| 8096 | `xagt.exe` | 1.031 | 623 | Intel grafik ajanı |
| 19608 | `ivme.exe serve --service` | 762 | 341 | ivmeX arka plan servisi (32344) |
| 36144 | python (`shim_server.py --port 8787`) | 761 | 26 | KOVAN embedding/chat köprüsü (model tembel yüklenir; private commit torch importundan) |
| 21116 / 22020 / 19320 | `ivme.exe` (CLI oturumları) | 607 / 551 / 504 | ~600 toplam | ivmeX CLI süreçleri |

## 3. KOVAN bileşenleri — RAM profili

### 3.1 Ölçülen (bu makinede)

| Bileşen | Ölçülen RAM | Açıklama |
|---|---|---|
| **`marker_single` (taranmış PDF OCR)** | **7,2 GB WS / 9,3 GB private** (420 sayfa) | **KOVAN'ın en obur işi.** Yalnız taranmış (metin katmanı olmayan) PDF'lerde tetiklenir (`native_quality < 600 kar/sayfa`). Sayfa sayısıyla büyür; GPU'da ~11,9 GB VRAM de eşlik etti. Tek başına koşmalı. |
| `marker_runner` (native — metin katmanlı PDF) | ihmal edilebilir | 12 yeni PDF / 276 sayfa **29 sn**, GPU/OCR yok. |
| `batch_extract.py` (4 worker) | **93 MB WS / 133 MB private** (ebeveyn) | 13.639 chunk metni RAM'de (~100 MB); LLM çağrıları HTTP; GPU yok. |
| `shim_server.py` (boşta) | 26 MB WS / 761 MB private | bge-m3 modeli ilk istekte yüklenir → host'ta ~1,5–2 GB + VRAM 2,3 GB (LightRAG fallback kullanınca). |
| `ask_kovan.retrieve` (olcek_bench ölçümü) | `_all.npy` tam yükleme: **RSS 125 MB**; mmap+chunk: **16 MB tampon** | `_all.npy` 91,3 MB (23.380×1024 float32); meta 13,3 MB dosya → Python dict ~50-70 MB. |
| `ask_kovan` modelleri | bge-m3: host ~1,5–2 GB (yükleme anı) + **VRAM 2,3 GB** · reranker: host ~0,5–1 GB + **VRAM 1,1 GB** | Süreç ömrü boyunca kalır (eval süreci ~2–3 GB RSS). |
| `ask_kovan.retrieve_cards` | kartlar **mmap** (217 MB dosya, tembel) + 32 MB blok tampon | `_card_sims`: 8.192 satırlık bloklarla float16 → float32 → matmul. |
| `space_explore.py` | < ~40 MB | stdlib, satır satır akış. |
| `olcek_bench.py` | RSS 125 MB (tam yükleme) / 16 MB (mmap) | LanceDB tablosu 87 MB (disk/temp); ANN IVF-PQ 31 MB. |
| `kovan_grind.py` | ~30–60 MB (koordinatör) | Aşamaları **sıralı** koşar → aynı anda tek ağır aşama (tasarım gereği RAM dostu). |

### 3.2 Veri katmanı (diskte, MB — RAM'e nasıl girdiği)

| Dosya | Disk (MB) | RAM'e girişi |
|---|---:|---|
| `index/vector/_all.npy` | 91,3 | `ask_kovan.retrieve`: **tam yükleme** (91 MB); `olcek_bench` mmap seçeneği 16 MB tampon |
| `index/vector/_all.meta.jsonl` | 13,3 | Python liste/dict olarak ~50–70 MB |
| `index/fact_cards/cards.npy` | 217,0 (float16) | `ask_kovan`: **mmap** (tembel; blok blok) |
| `index/fact_cards/cards.jsonl` | 53,9 | `_cards_data`: tamamı Python dict listesi (~300–400 MB) — kartlar sayfa-sayfa erişilirken liste bellekte durur |
| `index/fact_cards/cards.pages.tsv` | 7,5 | `space_explore card` satır satır akış (RAM ~0) |
| `index/entity_index.tsv` | 15,3 | akış |
| `index/edge_pages.tsv` | 3,5 | akış |
| `graph_entities_clean.jsonl` / `graph_edges_clean.jsonl` | 22,9 / 25,0 | `build_fact_cards` ikisini de Python objelerine yükler (~0,5–1 GB geçici) |
| `cleaned/` | 54,3 | `batch_extract` chunk'ları RAM'de (~100 MB); `space_explore` akış |

**Tahmini tepe noktaları (ölçülen + bileşen hesabı):**
- `ask_kovan`/`hybrid_ask` tek süreç: soğuk yüklemede ~2,5–3,5 GB (iki model host kopyası + veri); ısındıktan sonra ~2–3 GB (modeller + 91 MB dizi + ~50-70 MB meta + kart listesi ~300 MB).
- `hybrid_ask --eval` (fallback tetiklenirse): süreç (~2–3 GB) + `shim_server` içindeki ikinci bge-m3 (~1,5–2 GB host) → **~4–5 GB** toplam.
- `build_fact_cards.py` (111.122 kart): kart listesi (~300–400 MB) + `encode()` çıktısı float32 (111k×1024×4 = **455 MB**) → float16 (217 MB) + bge-m3 (~1,5–2 GB) → **tepe ~2,5–3,5 GB** (726 sn).
- `build_vector_index.py`: 91 MB dizi + model (~1,5–2 GB).
- `marker_single` (taranmış PDF): **7–9+ GB** (sayfa sayısıyla büyür) — tek başına.

## 4. Sonuç ve öneriler ("belli bir kaynaktan fazla kullanmamalı")

### Şu anki tabloda RAM'i yiyen 5 kaynak (commit/private GB)
1. **WSL / Docker VM — 17,1 GB commit (5,8 GB fiziksel)** · Docker Desktop kullanılmadığında `wsl --shutdown` ~5,8 GB fiziksel RAM'i anında boşaltır; kalıcı olarak `.wslconfig` içinde `memory=6GB` zaten var, istenirse `memory=4GB` yapılabilir.
2. **KOVAN naval OCR (`marker_single`) — 9,3 GB commit / 7,2 GB WS** — geçici (iş bitince düşer) ama bu sırada başka ağır KOVAN aşaması (kart yeniden üretimi, eval) koşulmamalı; aksi halde 31,7 GB'a sığmaz, pagefile'a taşar.
3. **Eski KOVAN v1 masaüstü backend'i (pid 10612) — 2,86 GB commit** · Bu runtime'la ilgisi yok (port 8000, `Desktop\KOVAN\backend\gomulu_kos.py`); kapatılırsa ~2,9 GB commit boşalır.
4. **IDE + tarayıcı + asistanlar — 11,6 GB commit (9,2 GB WS)** · VS Code 5,1 GB (23 süreç), Chrome 2,9 GB (29 süreç), claude/ChatGPT/copilot ~2,5 GB. Normal kullanım; ağır KOVAN işi öncesi birkaç pencere kapatmak en kolay kazanç.
5. **ivmeX süreçleri — 2,9 GB commit** · 2 sunucu + 3 CLI oturumu; normal (4096 + 32344 sunucuları KOVAN için gerekli; fazladan CLI oturumları kapatılabilir).

### KOVAN tarafı — "tek kaynaktan fazla kullanmama" kuralları
- **Aynı anda tek ağır aşama:** `ocr (taranmış PDF)` · `cards (build_fact_cards)` · `vector` · `eval (ask/hybrid)` aynı anda koşmamalı. `kovan_grind` bunu zaten sıralı yapar; manuel koşularda önce `python scripts/ram_analizi.py` (veya `--json`) ile boş RAM'e bakılmalı — **boş RAM < 2,5 GB ise ağır aşamayı başlatmayın**.
- **Taranmış PDF OCR'ı (marker_single) yalnız başına koşsun**; 420 sayfalık naval denemesi 9,3 GB commit + 11,9 GB VRAM kullandı. Taranmış dev PDF'ler sayfa aralıklarına bölünerek OCR edilmeli (veya daha hafif bir OCR aracı).
- **Kart yeniden üretimi (~111k kart):** `build_fact_cards` önce tüm grafı + kart listesini yükler, sonra 455 MB'lık float32 matrisi üretip float16'ya çevirir. Boş RAM ~3,5 GB altındayken koşulmamalı. (İyileştirme fırsatı: encode çıktısını blok blok float16'ya yazmak → ~455 MB tepe tasarrufu.)
- **`ask_kovan.retrieve`:** `_all.npy`'yi tam yüklemek yerine mmap + bloklu dot (ölçüm: 16 MB tampon, 3,3 ms — tam yükleme 125 MB RSS / 3,5 ms) → süreç başına ~80–90 MB tasarruf. Düşük riskli, önerilir.
- **`shim_server`:** LightRAG fallback için ikinci bir bge-m3 kopyası tutar (host ~1,5–2 GB). Fallback kullanılmayan koşularda (salt native eval) shim kapalı tutulabilir.
- **Zaten uygulanan bellek dostu tasarımlar:** `cards.npy` mmap + bloklu float32 hesabı (`_card_sims`), `space_explore`/`space_pack` akış (streaming), `olcek_bench` mmap modu, `kovan_grind` sıralı aşamalar, `kanit_sayfa`/`kart_sayfa` disk-ten akış.

### Pratik özet
- Şu anki %92,6 doluluk **KOVAN'ın kendi başına değil**, makinedeki **Docker/WSL VM (17 GB commit) + OCR (9,3 GB) + eski KOVAN v1 backend (2,9 GB) + IDE/tarayıcı (11,6 GB)** birleşiminden geliyor.
- KOVAN'ın normal (OCR'suz) tepe kullanımı **~2–5 GB**; tek gerçek obur adım **taranmış PDF OCR'ı (7–9 GB, geçici)**.
- Naval OCR bittikten sonra ~9 GB commit kendiliğinden düşer; kart yeniden üretimi için yer açılır. Docker gerekmiyorsa `wsl --shutdown` en büyük ek kazanç.

---

## 5. Güncelleme (2026-12-22 ~10:45) — Docker sınırı, eski KOVAN kapatıldı, OCR RAM koruması

### 5.1 Docker/WSL sınırı var mıydı? → **Var ve çalışıyor**
- `%USERPROFILE%\.wslconfig`: `[wsl2] memory=6GB`, `swap=4GB`, `[experimental] autoMemoryReclaim=gradual`.
- Anlık görüntüde `vmmemWSL` **WS 5,77 GB** — yani **6 GB sınırının tam dibinde** (Docker yoğunken sınır devrede). Tablodaki **17,09 GB "private" = commit rezervasyonu** (WSL VM'in sanal taahhüdü), fiziksel RAM tüketimi değil; fiziksel karşılığı WS'tir.
- autoMemoryReclaim sonrası vmmemWSL şu an **2,8 GB**'a indi.
- Docker Desktop içinde **KOVAN 2.0'ın kendi container'ları** çalışıyor: `kovan-temporal` (healthy), `kovan-postgres` (healthy), `kovan-temporal-ui` — bunlar bu runtime'ın değil, kardeş KOVAN 2.0 projesinin. `wsl --shutdown` bunları durdurur; gerekmedikçe yapılmadı. Daha fazla yer gerekirse `.wslconfig` içinde `memory=4GB` yapılabilir (Docker Desktop yeniden başlatılınca etkinleşir).

### 5.2 Eski KOVAN v1 kapatıldı (uygulanan aksiyon)
- `Desktop\KOVAN\backend\gomulu_kos.py sunucu --port 8000` (2,86 GB commit) kapatıldı → **port 8000 boş**.
- Daha önce sadece process öldürülünce 4 dakika sonra geri gelmişti; kaynağı bulundu: **zamanlanmış görev `KOVAN-Dalga4-Yeniden-Dogus`** (5 dakikada bir `yeniden_dogus.ps1` → `backend_start.bat` + watchdog/onarım nöbeti başlatıyor). Görev **devre dışı bırakıldı** (`Disable-ScheduledTask -TaskName 'KOVAN-Dalga4-Yeniden-Dogus'`).
- Geri açmak istersen: `Enable-ScheduledTask -TaskName 'KOVAN-Dalga4-Yeniden-Dogus'` (eski KOVAN'ın kendi watchdog'unu da yeniden başlatır).
- RAM kazancı: ~2,6–2,9 GB commit anında boşaldı; boş fiziksel RAM 10,5 → **13,1 GB**'a çıktı (naval OCR yeniden başlatılmadan önceki ölçüm).

### 5.3 OCR süreci için çözüm
1. **Ölçüm/teşhis:** `marker_single` (surya OCR) 420 sayfalık taranmış naval PDF'inde **WS 7,0–9,3 GB + VRAM ~11,9 GB** kullanıyor; 2. deneme belleğin %92 dolu olduğu anda (boş 2,35 GB) çöktü/kesildi. Sorun OCR'ın kendisi değil, **bellek baskısı altında başlatılması** ve çok büyük taranmış PDF.
2. **Dilimleme denemesi (`--page_range`):** 4 sayfa (5-8) `--page_range 5-8` ile ayrı CLI çağrısında **540 sn** sürdü — sürenin ~500 sn'si model yükleme; her dilim yeni süreç = yeni model yükleme demek → **CLI dilimleme pratik değil**. (Çıktı kalitesi iyi: 4 sayfadan 15 KB anlamlı Markdown.)
3. **Uygulanan kod çözümü — `marker_runner.py` OCR RAM koruması:**
   - `ocr_ram_gerekli_gb(sayfa) = 1.5 + 0.018 × sayfa` (420 s. → 9,1 GB; ölçüm ~9,3 GB).
   - Taranmış PDF'te (`native_quality < 600`) marker başlatılmadan önce `psutil.virtual_memory().available` kontrol edilir; **boş RAM < gerekli ise OCR atlanır** ve log'a `ram-yetersiz (bos X GB < gerekli ~Y GB; N sayfa OCR)` yazılır (çökme yok; RAM yeterli olunca sonraki koşuda otomatik denenir).
   - Kapatma: `KOVAN_MARKER_RAM_GUARD=0`; taban eşik: `KOVAN_MARKER_MIN_RAM_GB=5`.
   - Testler: `tests/test_marker_ram.py` (6 test, model/GPU gerektirmez).
   - Metin katmanlı PDF'ler zaten OCR'a girmez (native çıkarım: 12 kitap/276 sayfa 29 sn, ihmal edilebilir RAM).
4. **Koşu kuralı:** OCR tek başına; aynı anda `cards`/`vector`/`eval` başlatılmaz (`kovan_grind` zaten sıralı). Eski KOVAN kapatıldıktan sonra (boş 13 GB) naval OCR 3. kez başlatıldı; tamamlanırsa mevcut 57 KB'lik kısmi md'nin yerine marker çıktısı alınacak (yedek: `Temp\ivmex\veri_yedek_2026-12-22\naval_oncesi\`).
5. **Kalıcı öneri (ileri):** taranmış dev PDF'ler için tek süreçte sayfa-aralığı döngüsü (marker Python API) ya da daha hafif OCR; WSL sınırını 4 GB'a çekmek; ağır KOVAN işi öncesi `ram_analizi.py` ile boş RAM kontrolü.

---

## 6. Parametrik RAM limiti — `KOVAN_RAM_LIMIT_GB` (uygulandı, 2026-12-22)

Kullanıcı isteği: "limit belirlense, parametrik olsa — ör. 4 GB — ona göre kaynak tüketsin; sanal ya da normal bellekte limit aşılmamalı."
Uygulama: `scripts/kovan_paths.py` içinde merkezi kaynak bütçesi (tüm KOVAN script'leri bu modülü import eder → otomatik devreye girer).

### 6.1 Ortam değişkenleri

| Değişken | Anlam | Varsayılan |
|---|---|---|
| `KOVAN_RAM_LIMIT_GB` | **Süreç başına RAM bütçesi (GB)** — ör. `4`. `os.environ` öncelikli, yoksa `runtime/.env` / eski ev `.env`'den okunur. `0`/boş = limitsiz. **`.env`'de şu an `4` olarak tanımlı**; `.env.example`'da örnekli. | 4 (`.env`) |
| `KOVAN_RAM_LIMIT_ASIM` | `kirp` = limit aşılınca `gc` + working-set kırp + uyarı (varsayılan) · `durdur` = ısrarlı aşımda `os._exit(3)` | `kirp` |
| `KOVAN_RAM_LIMIT_SERT` | `1` = OS seviyesinde **sert commit tavanı** (Windows Job Object `ProcessMemoryLimit+JobMemoryLimit`; POSIX `RLIMIT_AS`). **CUDA/torch süreçlerinde kullanılmaz** (torch ~9 GB commit rezerve eder; sert tavan onu da keser). CPU/stdlib alt süreçlerde kanıtlanmış çalışır. | `0` |
| `KOVAN_RAM_LIMIT_BEKCI` | `0` = arka plan bekçi thread'ini kapat | `1` |

### 6.2 API (`kovan_paths`)

| Fonksiyon | Ne yapar |
|---|---|
| `ram_limit_gb()` | Bütçeyi (GB float) ya da `None` döndürür. |
| `ram_durum()` | `{limit_gb, rss_gb, commit_gb, available_gb, total_gb}` (psutil). |
| `ram_uygun(gerekli_gb, amac="", bos_gb=None)` | `(uygun, mesaj)`: `gerekli > limit` → `limit-yetersiz ...`; `gerekli > boş RAM` → `ram-yetersiz ...` |
| `ram_bekci_baslat(limit_gb=None, aralik_sn=2.0)` | Arka plan (daemon) thread: süreç RSS'i limiti aşarsa `gc.collect()` + `EmptyWorkingSet` (Windows) / `malloc_trim` (POSIX) ile kırpar, `stderr`'a `[kovan_kaynak] RAM limiti asildi ...` yazar; `ASIM=durdur` ise ısrarlı aşımda çıkış 3. |
| `ram_sert_limit_uygula(limit_gb=None)` | OS seviyesinde sert commit tavanı kurar (Windows Job Object). Hata metni / `None`. |
| *(import)* `_ram_otomatik_baslat()` | `kovan_paths` import edilince limit tanımlıysa bekçiyi başlatır; `KOVAN_RAM_LIMIT_SERT=1` ise sert tavanı uygular. Tüm KOVAN script'leri kovan_paths import ettiğinden otomatik devreye girer. |

### 6.3 Hangi bileşen nasıl davranır (limit = 4 GB ile)

| Bileşen | Tipik tepe (ölçüm/tahmin) | 4 GB bütçede davranış |
|---|---|---|
| `batch_extract` | 0,13–0,4 GB | rahat |
| `space_explore`/`space_pack`/`kanit_sayfa`/`kart_sayfa` | < 0,3 GB | rahat |
| `shim_server` (boşta / yüklü) | 0,03–2 GB | rahat (watchdog sadece uyarır) |
| `ask_kovan` / `hybrid_ask` eval | WS 2,74 GB (tepe 4,08 GB) | sınırda — bekçi 4 GB üstünde çalışma kümesini kırpar (eval akışı bozulmaz); commit ~9 GB (CUDA) tavan dışı |
| `build_vector_index` / `build_fact_cards` | ~2,5–4 GB (bge-m3 + veri) | sınırda; 4 GB yeterli, daha düşük limit (ör. 3) kırpma/uyarı üretir — kart yeniden üretimi için ≥4 önerilir |
| **`marker_single` taranmış PDF OCR** | `1.5 + 0.018×sayfa` GB (420 s. → 9,1 GB) | **`marker_runner` `kp.ram_limit_gb()` ile karşılaştırır → gerekli > limit ise OCR hiç başlatılmaz** (`limit-yetersiz (gerekli ~9.1 GB > limit 4 GB; 420 sayfa OCR)`); ayrıca boş RAM < gerekli ise `ram-yetersiz`. Metin katmanlı PDF'ler (native çıkarım, ~0 RAM) etkilenmez. |

### 6.4 Doğrulama
- `tests/test_ram_limit.py` (6 test): env override/0/bozuk değer; `ram_uygun` limit & boş RAM senaryoları; `ram_durum`; bekçi thread tekilliği; **Windows Job Object sert tavanı alt süreçte**: `KOVAN_RAM_LIMIT_GB=0.12` + `KOVAN_RAM_LIMIT_SERT=1` ile import edilen süreçte 10 MB'lık bloklarla 120 MB commit aşılınca `MemoryError` → `LIMIT_OK` ✓.
- `tests/test_marker_ram.py` (6 test): OCR gerekli-RAM formülü (420 s. → 9,1 GB), sınır durumları, `min_ram_gb` tabanı, env anahtarı.
- Sert tavan prototipi (80 MB job limit): ~70 MB ayrıldıktan sonra `MemoryError`; bloklar serbest bırakılınca yeniden ayrılabiliyor (bellek sızıntısı yok).
- Not: CUDA süreçlerinde sert commit tavanı yerine **RSS bütçesi + bekçi + iş öncesi guard** kullanılır; "sanal bellek" tarafı için Windows Job Object tavanı CPU süreçlerinde devrede, CUDA'da commit rezervasyonu fiziksel kullanımın çok üstünde olduğundan bu ayrım belgede açıkça yazılıdır.

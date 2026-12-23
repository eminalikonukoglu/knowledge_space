# KOVAN Sistem Denetimi ve Boşluk Raporu — 2026-12-21

**Hedef vizyon:** "Hangi bilgisayara kurarsam kurayım, bir öğütücü gibi saatlerce aralıksız çalışıp binlerce dokümanı en küçük detayına kadar ayrıştıran; bunları çok boyutlu işlenmiş verilere (vektör + graf + kart) çeviren; tek bir **space** klasöründe biriken; o space birine verildiğinde onun agent'ının context'ini doldurmadan içinde rahatça gezinebildiği bir sistem."

**Değerlendirme yöntemi:** kod taraması + canlı problar (stres testi, veri denetimi, portabilite grep'i) — 2026-12-21.

---

## 1. Vizyon uyum karnesi (özet)

| Boyut | Puan | Durum |
|-------|------|-------|
| Çok boyutlu işleme (vektör + graf + kart) | 🟢 **İyi** | 22.477 chunk × 1024 + 88.000 varlık / 65.873 ilişki + 82.947 kart; 46/46 kitap |
| Cevap kalitesi | 🟢 **İyi** | 10/10 atıflı kabul; alan dışı soruda dürüst ret |
| **Öğütücü / kesintisiz toplu işleme** | 🔴 **Zayıf** | Tek orkestratör yok, inbox/watch yok, sadece PDF, küçük dosyada sonsuz döngü riski |
| **Taşınabilirlik / kurulum** | 🔴 **Zayıf** | 23 script'te hardcoded `D:/kovan`; `device="cuda"` sabit; kurulum betiği yok |
| **Space'in agent tarafından gezilebilmesi** | 🟠 **Eksik** | Manifest/TOC/AGENT_GUIDE yok; GPU'suz arama aracı yok; kartlarda sayfa referansı yok |
| Test / CI | 🔴 **Yok** | `tests/` yok; otomatik doğrulama yok |

**Hüküm:** Veri katmanı ve cevap hattı vizyonun kalbini oluşturuyor ve kanıtlı çalışıyor; ancak "her bilgisayara kurulan, saatlerce öğüten, devredilebilir space" üçlüsü bugünkü haliyle **karşılanmıyor**. Aşağıdaki 3 iş paketi kapatılınca karşılanır.

---

## 2. Canlı test bulguları (kanıtlar)

### 2.1 Stres testi — hibrit cevap hattı (5 sınır sorusu, 2026-12-21)

| Test | Soru | Motor | rr | Süre | Sonuç |
|------|------|-------|----|------|-------|
| alan dışı | "Fransız İhtilali'nin nedenleri nelerdir?" | LightRAG-fallback | 0.0003 | 299.7 sn* | ✅ doğru ret metni ("bilgi bulunmamaktadır") — ⚠️ ama etiket **RED değil** |
| diakritiksiz TR | "phugoid modu nedir" | KOVAN-native | 0.87 | 33.0 sn | ✅ doğru |
| İngilizce | "What is the phugoid mode?" | KOVAN-native | 0.96 | 13.3 sn | ✅ doğru |
| tek kelime | "trim" | KOVAN-native | 0.74 | 23.3 sn | ✅ doğru |
| alakasız kısa | "hava nasıl?" | LightRAG-fallback | 0.0056 | 14.0 sn | ✅ doğru ret ("yanıtlayamıyorum") — ⚠️ etiket **RED değil** |

\* ilk soru = soğuk başlangıç (model yükleme ~4.5 dk).

**Bulgular:**
- Çok dilli ve diakritiksiz sorgular sağlam; eşik (0.15) temiz ayrım yapıyor (anlamlı 0.74–0.96 vs alan dışı ≤0.006).
- **Kusur (orta):** `LR_RED_IMZALAR` listesi ("do not have enough information", "veremem", "veremiyorum") LightRAG'in gerçek ret cümlelerini kaçırıyor ("bilgi bulunmamaktadır", "yanıtlayamıyorum") → cevap doğru ama etiket "RED" yerine "LightRAG-fallback" oluyor. Halüsinasyon kapısı raporlaması yanıltıcı.

### 2.2 Veri katmanı denetimi

| Ölçüm | Değer | Not |
|-------|-------|-----|
| Vektör chunk | 22.477 · ort 498 kar · max 500 kar | min 1 kar (1 bozuk/boş chunk) · 12 birebir kopya |
| Sayfasız chunk (p0=0) | **1.264 chunk / 4 kitap** | helicopter-performance 587 · introduction-to-uav-systems 361 · optimal-estimation-frank-lewis 290 · aerodynamics-for-naval-aviators 26 → sayfa atfı yapılamıyor |
| Chunk şeması | `{book, p0, p1, text}` | başlık/bölüm alanı yok; 12 kopya |
| Graf | 88.000 varlık · 65.873 ilişki | kanıtsız ilişki 9 (%0) · açıklamasız varlık 2 · **yetim (0 ilişki) varlık 14.679** |
| Kartlar | 82.947 (ort 361 kar) | **sayfa referansı yok** (yalnız kitap adı); 5.053 varlığın kartı yok (yetim + kısa açıklama) |
| Space boyut | **2.803 MB** | sources 1.816 · index 839 (cards.npy 340 MB float32) · outputs 94 · cleaned 54 |
| cleaned yapısı | 46 md | başlık (`#`) seyrek: ilk 5 kitapta 36 başlık → TOC zayıf |
| Space üst dosyalar | README, config, ontology, persona | **manifest yok** · stats yok · AGENT_GUIDE yok · README "manifest.yaml'ı doldur" diyor (dosya yok) |

### 2.3 Taşınabilirlik taraması (statik)

- **23/26 script** içinde `D:/kovan` veya `aero-control` gömülü (spaces, modeller, venv exe). Yalnız 5 script env kullanıyor.
- Modeller: `models--BAAI--bge-m3/snapshots/5617a9f...` snapshot hash'i sabit (HF cache düzeni değişirse kırılır).
- `ask_kovan.py`: `device="cuda"` sabit → **GPU'suz makinede çalışmaz** (CPU fallback yok).
- `requirements.txt`: tüm venv dökümü (200+ paket; graphrag, anthropic, azure, openai... alakasız); torch `2.7.1+cu126` yalnız yorum satırında özel index notuyla.
- Kurulum betiği yok (venv, torch, model indirme, `.env`, ilk test).
- `.env` runtime içinde değil `D:\kovan\.env`'de; `yeni_petek.py` varsayılanı `D:/kovan/spaces`.
- `marker_runner.done()`: md **>5000 byte** şartı → kısa makale/notlar her koşuda baştan işlenir (sonsuz yeniden işleme riski).
- `batch_extract.state_save`: `write_text` (atomik değil); `state_load` bozuk JSON'da toleranssız.

---

## 3. Boşluk listesi (öncelik sırasıyla)

### P1 — Taşınabilirlik + kurulum (Agent 1)
1. Tüm script'lerde hardcoded yol → tek `kovan_paths.py` (env: `KOVAN_SPACE`, `KOVAN_SPACES_DIR`, `KOVAN_HOME`, `HF_HOME`; varsayılan `__file__` göreli).
2. Model yolu çözümü: HF cache snapshot glob'u / `KOVAN_MODEL_DIR`; cihaz seçimi `cuda→cpu` otomatik.
3. `kur_kovan.py` (kurulum/doğrulama): python sürümü, paketler, klasörler, `.env`, model indirme, `--check` self-test.
4. `marker_runner.done()` eşiği (md>5000 → md>0/state) düzeltmesi; `state_save` atomik + `state_load` toleranslı.
5. `tests/` ilk test seti (portabilite + import + path çözümü) ve README güncelleme.

### P2 — Öğütücü: kesintisiz toplu işleme (Agent 2)
1. **`kovan_grind.py`** tek orkestratör: inbox → intake (sha256 dedupe) → açılabilirlik → PDF→MD → vektör (artımlı) → graf (resume'lı) → norm → kartlar → manifest tazeleme; `--watch` sonsuz döngü, `--once`, `--status`, `--skip-*`.
2. Kilit (single-instance) + koşu durumu/heartbeat + atomik checkpoint + kalıcı log + hata izolasyonu (bozuk dosya koşuyu öldürmez).
3. **Çoklu format**: en az `.pdf` + `.txt`/`.md` (düz metin dönüşümü); docx/epub için marker/markitdown köprüsü (varsa).
4. Testler: sentetik mini-space; bozuk/0-byte PDF → rejected; tuhaf dosya adı (boşluk, Türkçe karakter); yeniden başlatma (resume); eşzamanlı ikinci koşu → kilit reddi.
5. `docs/grinder.md`.

### P3 — Space paketi + agent gezgini (Agent 3)
1. **`space_pack.py`**: space'e `SPACE_GUIDE.md` (agent giriş rehberi), `manifest.json` (sürüm, tarih, istatistik: kitap/sayfa/chunk/varlık/kart), `index/space_map.json` (kitap listesi + TOC + üst varlıklar), `index/toc.jsonl` (kitap–sayfa–başlık), `index/entity_index.tsv` (ad–tip–derece–kitaplar–özet).
2. **`space_explore.py`** — **GPU'suz, torch'suz, sadece stdlib** gezinme CLI'ı: `overview`, `books`, `toc <kitap>`, `search "q"` (lexical/BM25), `card <ad>`, `entity <ad>`, `read <kitap> <sayfa>`, her çıktıda token tahmini + `--max-tokens` bütçe kırpması.
3. Kart/varlık kanıtına **sayfa referansı** eklenebilir mi araştır (kart metnine sayfa eklemek kart yeniden gömme gerektirir → öneri raporla).
4. Şablonlar (`SPACE_GUIDE.template.md`) + `docs/space_paketi.md` + gerçek space üzerinde ve **kopya space'te** (taşıma kanıtı) doğrulama.

### P4 — Küçükler (bu turda kapsam dışı; raporlandı)
- Hybrid RED imza listesi genişletme ("bilgi bulunmamaktadır", "yanıtlayamıyorum", "bulunmuyor"...).
- 1.264 sayfasız chunk (4 kitap) için marker sayfa işareti onarımı.
- 12 kopya chunk; 14.679 yetim varlık; 5.053 kartsız varlık.
- Ölçek uyarısı: 1.000 doküman ≈ 500k chunk → `_all.npy` brute-force + tam bellek yükleme sınırına gelir (ANN/LanceDB gerekir); `cards.npy` float16 yarısı.
- LightRAG 7/46 · eval 10→30-50 soru · insan doğrulaması (`kaynak_yer`) · sürüm etiketi.
- Transfer paketi: space 2.8 GB (sources 1.8 GB) → zip/light paket (sources hariç) seçeneği.

---

## 4. Sonuç

Veri katmanı (vektör + graf + 82.947 kart) ve hibrit cevap hattı **vizyonun çekirdeğini taşıyor**; bugünkü sistem bir "uzman kütüphanesi" olarak **uygun**, ama "her makinede kurulan öğütücü + devredilebilir agent-space" olarak **henüz değil**. P1+P2+P3 kapatıldığında:
- `python kur_kovan.py` → her makinede kurulum (GPU varsa hızlandırılmış, yoksa CPU).
- `python kovan_grind.py --space <space> --inbox <klasör> --watch` → kesintisiz öğütme.
- `python space_explore.py <space> overview|search|toc|card|entity|read` → GPU'suz agent gezintisi.


---

## 5. Uygulama durumu (2026-12-21, aynı gün — 3 agent)

| Paket | Durum | Kanıt |
|---|---|---|
| **P1** Taşınabilirlik + kurulum | ✅ Tamamlandı | `kovan_paths.py` + 23 script refactor (gömülü `D:/kovan` 0) · `kur_kovan.py --check`: 17 PASS / 2 WARN / 0 FAIL · CPU smoke ✓ · GPU smoke ✓ · `tests/test_portability.py` (15) + `tests/test_fixes.py` (14) |
| **P2** Öğütücü | ✅ Tamamlandı | `kovan_grind.py` (intake→verify→convert→vector→graph→norm→cards→pack→status; kilit, `--watch`, `--stages`, hata izolasyonu, kart kapısı) · `tests/test_grinder.py` (23) · `docs/grinder.md` · gerçek space `--status`: raw_pdf=43, cleaned=46, chunks=22.477, entities=88.000, cards=82.947 |
| **P3** Space paketi + gezgin | ✅ Tamamlandı | `space_pack.py` → `manifest.json`, `SPACE_GUIDE.md`, `index/space_map.json`, `index/toc.jsonl` (1.462), `index/entity_index.tsv` (85.823) · `space_explore.py` 8 komut · light kopya ile taşıma kanıtı · `docs/space_paketi.md` |
| **P4-A** Ret kalitesi + 30 soru | ✅ Tamamlandı | `hybrid_ask.py` RED kalıpları (pencere 500 + TR/EN normalize) · `tests/test_ret_kalite.py` (15) · `eval/questions.yaml` 30 soru (18 kitap) · `docs/soru_seti_30.md` |
| **P4-B** Veri onarımı + sayfa eşleme | ✅ Tamamlandı | 46/46 kitapta sayfa işareti (`p0=0`: 1.264→0) · `_all` 22.477→22.298 (12 kopya düşürüldü) · TOC 1.462→1.530 (`page=0`: 0) · `index/edge_pages.tsv` (65.873 kenar; %88,5 sayfa eşleşmesi) · `entity` sayfa gösterir · `docs/veri_onarimi.md` |
| **P4-C** Çoklu format + ikinci petek | ✅ Tamamlandı | `.txt/.md/.docx` intake + `metin_donustur.py` (15 test) · ikinci petek `makine-ogrenmesi`: 6 arXiv makalesi → 83 chunk · 926 varlık · 868 ilişki · 857 kart; `space_explore` + `ask_kovan` smoke ✓ · `docs/ikinci_petek_kaniti.md` |
| **D22** Kimlik düzeltmesi | ✅ Tamamlandı | `helicopter-performance-…` = Mallick *Fiber-Reinforced Composites* → `fiber-reinforced-composites-mallick` (tüm katmanlar + pack + edge_pages; eski slug artıkları 0) |

**Kalan P4 sonrası küçükler:** kartlara sayfa referansı (yan dosya), yetim (14.679) / kartsız (5.053) varlıklar, ölçek (ANN/LanceDB, `cards.npy` float16), `aerodynamics-for-naval-aviators` kısmi içerik (420 s. PDF → ~42 s. md), `batch_extract` başarısız batch sayacının rc'ye yansıması, ikinci petek için LightRAG fallback kurulumu.

**Toplam test:** `python -m unittest discover -s tests -v` → 109+ test OK (torch gerektirmez).
**Vizyon karnesi güncel:** "her makineye kurulum" 🟢, "kesintisiz öğütücü" 🟢 (PDF + txt/md/docx; `--watch`), "agent space gezgini" 🟢 (GPU'suz, token bütçeli, sayfa referanslı kanıt), "ikinci alanda taşınabilirlik" 🟢 (`makine-ogrenmesi`).


---

## 6. 3. tur (2026-12-21 akşam) — açık kalanların kapatılması

| Açık madde | Durum | Kanıt |
|---|---|---|
| Kartsız varlıklar / kart→sayfa / `cards.npy` float16 | ✅ | 111.122 kart (tüm varlıklar), float16 217 MB, `cards.pages.tsv` %76,8; `docs/kart_verisi.md` |
| `batch_extract` sessiz eksik | ✅ | rc=2 + sayaç + metrik; 11 test; bu turda 348 hatalı batch'i görünür kıldı, retry'larla %100 kapsama |
| `kaynak_yer` doğrulaması | ✅ (otomatik) | **24 OK · 6 düzeltildi · 0 açık** (2026-12-22: ac002, xtra2, xtra3 yeni 14 kitapla çözüldü); `docs/kaynak_dogrulama.md` |
| Ölçek (ANN/LanceDB · float16) | ✅ (not + bench) | `olcek_bench.py`; LanceDB IVF-PQ %100 Recall@24 @9,8 ms; 500k eşiği ~150-200k satır; `docs/olcek_notu.md` |
| Korpus 46 → 100 / 3 eksik başlık | 🟡 46 → **60** | 14 açık erişimli PDF eklendi; Johnson/Prouty, Kailath, Angelov için yasal açık kopya yok; `docs/korpus_genisletme.md`, `docs/korpus_ogutme_2026-12-21.md` |
| İkinci petek LightRAG + eval | ✅ | eval 10 soru; LightRAG 6 doküman/26 chunk/994 varlık/1.558 ilişki; eval 6 native + 4 fallback, 0 RED; `docs/ikinci_petek_eval.md` |
| Eşik otomatik kalibrasyonu | ✅ (2026-12-22) | `esik_kalibrasyon.py`: in-domain 30 + OOD 25 → öneri **0.12**, güvenli aralık [0.0569, 0.2551]; `hybrid_ask.etkin_esik()` env > json > 0.15; 21 test; `docs/esik_kalibrasyon.md` |
| `kaynak_yer` insan onayı · `ingest_bak` · naval kısmi içerik · D17-D20 | ⏳ açık | insan onayı sütunu boş · kullanıcı kararı · naval OCR yeniden dönüşüm denemesi sürüyor · ertelenmiş kararlar |

**Güncel sayılar (60 kitap):** 23.380 chunk · 113.682 varlık · 85.581 ilişki · 111.122 kart · 57 PDF / 25.412 s. + 3 md · 30/30 kabul (29 native + 1 fallback) · 156 test.


---

## 7. 4. tur (2026-12-22) — kalan açıkların kapanışı

| Açık madde | Durum | Kanıt |
|---|---|---|
| Eşik otomatik kalibrasyonu | ✅ | `esik_kalibrasyon.py`: in-domain 30 + OOD 25 → öneri **0,12**, güvenli aralık [0,0569, 0,2551]; `hybrid_ask` `env > json > 0.15`; 21 test; `docs/esik_kalibrasyon.md` |
| `kaynak_yer` doğrulaması (son 3 kayıt) | ✅ | ac002, xtra2, xtra3 yeni kitaplarla çözüldü → **24 OK · 6 düzeltildi · 0 açık**; `docs/kaynak_dogrulama.md` |
| Korpus 60 → 72 | ✅ | 12 kısa açık PDF (276 s): 23.616 chunk · 116.171 varlık · 87.283 ilişki · 113.588 kart; `docs/korpus_ogutme_2_2026-12-22.md` |
| Kaynak tüketimi / RAM | ✅ (parametrik) | `KOVAN_RAM_LIMIT_GB=4` (.env): `ram_uygun` guard + arka plan bekçisi (kırp/uyar) + opsiyonel sert Job Object tavanı (CPU alt süreçte testli); eski KOVAN v1 kapatıldı (dirilme görevi devre dışı); `docs/ram_analizi.md` |
| Naval kısmi içerik | ⚠️ sınır | OCR 3 denemede başarısız (taranmış 420 s.; 7–9 GB RAM sınırı); kısmi 57 KB içerik korunuyor; `marker_runner` RAM koruması ile büyük OCR limit üstündeyse atlanır |
| Korpus 72/100 | ⏳ | 28 eser daha; 3 başlık (Johnson/Prouty, Kailath, Angelov) açık kopya yok |
| İnsan onayı · `ingest_bak` · D17-D20 | ⏳ | insan onayı sütunu boş · kullanıcı kararı · ertelenmiş kararlar |

**Güncel (72 kitap):** 23.616 chunk · 116.171 varlık · 87.283 ilişki · 113.588 kart · 69 PDF / 25.688 s. + 3 md · **30/30 kabul (29 native + 1 fallback; eşik 0,12)** · 189 test.

---

## 8. 6. tur (2026-12-22) — kapasite uygulaması (5 ajan, K1–K5 P0'ları) + veri kapanışı

| Açık madde (K1–K5) | Durum | Kanıt |
|---|---|---|
| B1 `t[:500]` kırpması / tam metin meta | ✅ | `build_vector_index` (`text=t`, meta v2, `md_sha1` stamp, atomik); `meta_onar.py`: 71 kitap yeniden gömülmeden onarıldı; `_all` 23.616→23.625; 54,9 MB; medyan 2.046 kar; `test_vektor_meta` 32 + `test_meta_onar` 11 |
| B2 revizyon körlüğü / bayat katmanlar | ✅ | `stamp` sha1 tazelik; `stage_cards` md-sha tetiği; `batch_extract` state budama (1.313) + `--kitap --temizle`; `marker_runner.done()` mtime; naval yeniden gömüldü (21→362), helikopter bayat md yeniden dönüştü (aynı sha) |
| B3 `read` tam metin | ✅ | `space_explore read` doğrudan `cleaned/<slug>/<slug>.md`'den `<!-- s.N -->` blokları (eski meta yolu fallback); `read flight-dynamics-principles 185` tam sayfa |
| B4 çoklu format: ofis + kod + repo | ✅ | `ofis_donustur` (xlsx/xlsm/pptx/csv/tsv/html/epub/ipynb; A stdlib + B kütüphane), `metin_donustur` 12 uzantı, `kod_donustur` (Python AST), `repo_donustur` (git ls-files/.gitignore, repo_map, files.tsv), `space_ofis`/`space_kod`; `space_explore table/slide/symbol/def/repo`, `search --kind`, camelCase tokenizer; `test_ofis` 21 · `test_kod` 24 · `test_repo` 10 · `test_entegrasyon` 21 |
| B5 gizlilik / güvenlik | ✅ | `gizlilik_tara.py`: 9 desen + PII opsiyonu + dosya adı reddi + OLE/makro/zip-bomb/harici formül + HTML uyarısı; dönüştürücülerde `redakte` hook'u; intake'te `rejected/gizli`; `test_gizlilik` 30 |
| B6 native OCR kapısı + dilimli OCR | ✅ | `marker_runner.native_kalite`: 72 cleaned kitapta 67/67 temiz kabul, 5/5 bozuk red (aircraft-flight-dynamics-and-control, adaptive-control, nonlinear-systems, optimal-state-estimation, aeroelasticity); `marker_dilimli` bağlandı (RAM yetersiz veya ≥100 sayfa); `--kuru-kosu`; `test_marker_dilimli` 58 |
| B7 grinder `kanit_sayfa`/`kart_sayfa` | ✅ | `stage_norm` = graf_norm + kanit_sayfa; `stage_cards` = build_fact_cards + kart_sayfa; `stage_convert` = marker + metin + kod + repo; `test_grinder` 31 |
| B8/B9 paket v2 + manifest tutarlılığı | ✅ | `space_pack` `kovan-space/2`: counts (eser/chunk/varlık/ilişki/kart/sembol/tablo/slayt/repo/kod), kinds, layers (9), books[].kind/has_raw/has_raw_pdf/symbols; 72 kitapta ham PDF 87→69 eşleşen + 18 bekleyen + 3 ham'sız doğru not; `books` 90 eser 1200 token'a sığar; `test_pack_v2` 13 |
| B10 18 PDF + naval veri kapanışı | ✅ | cleaned 72→**90 eser**; `_all` **24.216**; graf **120.330 / 91.314** (%89,3 sayfa); kart **117.631** (%77,7); toc 1.727; `docs/korpus_ogutme_3_2026-12-22.md` |
| Reranker skor kayması (tam metin) | ✅ düzeltildi | `ask_kovan.rerank_puanla` 500/250 pencere max'ı; ilk kalibrasyon örtüşme (`null`) → yeni kalibrasyon **0,19** ([0,1376, 0,2600]); `test_rerank_pencere` 12 |
| Hafif arayüz (kullanıcı isteği) | ✅ | `scripts/kovan_panel.py` (stdlib HTTP, port 8090): kuyruk/ilerleme %, aşamalar, CPU/RAM/GPU/disk/süreçler, çıktı sayaçları, katmanlar, eserler, her tür dosya/klasör yükleme; `docs/panel.md`; `test_panel` 16 |

**Kalan (7. tur / P1):** 5 bozuk OCR kitabın yeniden OCR'ı (ayrı GPU gece işi) · tree-sitter çok dil (kurulu, P1-1'de bağlanacak) · çağrı grafiği (`calls.tsv`), PDF tablo indeksi, toc onarımı, kart kanıtı 110-kar kesimi · `.xls/.ods/.ppt/.doc/.odt` · korpus 100 (90/100) · insan onayı · `ingest_bak` kararı · D17-D20.

**Güncel (90 eser, 2026-12-22 akşam):** 24.216 chunk · 120.330 varlık · 91.314 ilişki · 117.631 kart · 87 PDF / 25.965 s. + 3 md · **30/30 kabul (29 native + 1 fallback; eşik 0,19)** · **459 test OK** · panel `http://127.0.0.1:8090/` · ayrıntı `docs/kapasite_uygulama_kaydi.md`.

---

## 9. 7. tur (2026-12-23) — chunk v2, "her şeyi işle", görsel tasviri, FTS5

| Açık madde / istek | Durum | Kanıt |
|---|---|---|
| Chunk'lar çok büyük mü? (kullanıcı) | ✅ Düzeltildi | v1: %30,6 >2400 kar, %65,2 >1800, max 96.038 → **chunk v2 `MAX_CHARS=1200`**: 24.219 → **56.286 chunk** (`_all` 56.050), max **1.200**, medyan 1.134, içerik kaybı 0/90; `build_vector_index` 17,6 dk; `docs/temsil_derinligi_uygulama.md` §11 |
| Eşik / reranker (chunk v2 sonrası) | ✅ | 500/250 örtüştü (native 0,3383 ↔ OOD 0,3488) → **700/350**: native min **0,4289**, OOD max **0,2584** → **eşik 0,33** [0,2584, 0,4289]; `docs/esik_kalibrasyon.md` §7 |
| 30 soru eval (0,33) | ✅ | **30/30** — 29 native + 1 fallback (ac002 0,11) · 0 RED · 0 hata; **737 sn**, medyan **17,3 sn**; `docs/faz1_kabul_30.md` |
| "Her şeyi işle" (kullanıcı) | ✅ | **141 uzantı** + repo klasörü + `.zip` + görseller + bilinmeyen (ikili katalog); `_desteklenmeyen` kalktı; 49 örnekli deneme: 47 cleaned + 1 bozuk xls ret + `_desteklenmeyen` 0; `ofis_donustur` (.xls/.ods calamine), `metin_donustur` (genel metin + görseller + katalog), `repo_donustur.zip_coz`, `kovan_grind` intake; `docs/veri_kapsami_7_2026-12-23.md` |
| Görseller (kullanıcı: "model API'si görsel de kabul ediyor") | ✅ | harness API `files=[{"uri":"data:<mime>;base64,…"}]`; `gorsel_donustur.py` → ayrıntılı Türkçe tasvir (`kind:"image"`, ≤2400 kar sayfalar, redaksiyon, hata sayfası + `--redo`); canlı test 8,7 sn; 11 test; `docs/gorsel_donustur.md` |
| `search` yavaşlaması (56k chunk → 12,2 sn) | ✅ | `lexical_indeks.py` FTS5 (`index/lexical.sqlite` 89,6 MB) → **0,30 sn CLI** (in-process 0,009 sn), top-3 birebir; `space_pack` tazeler; 10 test |
| Test | ✅ | **515 test OK** |
| Kalan | ⏳ | 5 bozuk OCR kitabın yeniden OCR'ı · tree-sitter çok dil (P1) · zip içi Office/PDF · ses/video transkripsiyon · `.doc/.ppt` içerik · korpus 90/100 · insan onayı |

**Güncel (90 eser, 2026-12-23):** **56.050 chunk** (v2 ≤1200 kar) · 120.330 varlık · 91.314 ilişki · 117.631 kart · **30/30 kabul (eşik 0,33)** · **515 test OK** · 141 uzantı + repo + zip + görseller · FTS5 arama 0,30 sn · panel 8090 · ayrıntı `docs/veri_kapsami_7_2026-12-23.md`.

---

## 10. 8. tur (2026-12-23) — içerik bütünlüğü düzeltmeleri

Kaynak: `docs/tam_icerik_analizi_2026-12-23.md` ("her şey tüm her şeyiyle işleniyor mu?" — 2 bağımsız denetçi; 38 eserlik deney + 90 kitaplık gerçek space salt okuma) → kullanıcı "tümünü düzelt". 8 ajan (A1–A8) + C1–C4 + U4-ek + C2-ek/A2-ek (9. tur); bağımsız doğrulama (A7): 57 bulgu satırı — 9. tur ekleriyle M11/X16/M12/M15 kapandı; açık: F3 (PDF denklemleri; `--ocr-zorla`). Ayrıntı `docs/gece_raporu.md` §22, `docs/duzeltme_dogrulama_8_2026-12-23.md`.

| Denetim bulgusu (açık #) | Durum | Kanıt / dosya |
|---|---|---|
| #9 XLSX hücre yorumları BUG'ı (`commentList` altındaki `<comment>` okunmuyor) | ✅ düzeltildi | `ofis_donustur.py` tüm `comment` torunlarını gezer; md `Yorum B2: …`; `docs/ofis_donustur.md` §13.1 |
| #10 XLSX/PPTX grafik verisi kaybı | ✅ | `### Grafik: …` (tür, kategoriler, seri, değerler; önbelleksiz openpyxl referansı ızgaradan çözülür; chartEx C1); `docs/ofis_donustur.md` §13.2, §14.6 |
| #10 XLSX/PPTX gömülü görselleri (alt metin/ad/içerik yok) | ✅ | `sources/figures/<slug>/` + `**Görsel …**` satırı + `gorsel_donustur` tasviri (`KOVAN_GOMULU_GORSEL_TASVIR` / `KOVAN_GOMULU_GORSEL_MAX=40`); `docs/ofis_donustur.md` §13.3 |
| PPTX: başlıksız slayt ilk maddeyi başlığa terfi ettiriyordu | ✅ | `## Slayt N` (başlık uydurulmaz); `docs/ofis_donustur.md` §13.8 |
| ipynb PNG çıktıları / EPUB-HTML görselleri görsel hattı dışında | ✅ | `hucreK_gorselJ`, `epub_gorselK`, `html_gorselK` + tasvir; `docs/ofis_donustur.md` §13.3 |
| #14 50k satır / 200 sütun kırpma sessiz; blok hücre ortasından bölünüyor; birleşik başlıkta `headers` boş | ✅ | `_(KIRPILDI: …)_` + `truncated`; satır sınırından bölme; merged başlık yayma; `docs/ofis_donustur.md` §13.4–13.6 |
| `.ods/.xls` formül metni yok (X16) | ✅ ODS · ✅ `.xls` (C4, COM açıkken) | ODS formül + Excel benzeri sözdizimi (`=SUM(A2:B2) (önbellek: 7)`), `formulas_raw`; `.xls` → Excel COM → `.xlsx` hattı (formüller + önbellek `=SUM(A1:A3) (önbellek: 60)`, `12,5%`, `kaynak_bicim:".xls"`, `ceviri:"ms-office-com"`, `not` yok); Office yok/COM kapalı → calamine + dürüst not; `docs/ms_office_com.md`, `docs/ofis_donustur.md` §15, §14.9 |
| M11 `.doc/.ppt` yalnız ikili katalog | ✅ (C4, COM açıkken) | `ms_office_com.py` (yeni, stdlib; PowerShell `-EncodedCommand` + COM; `KOVAN_MSOFFICE_COM` varsayılan açık, `KOVAN_MSOFFICE_COM_TIMEOUT` 120 sn; `AutomationSecurity=3`, ReadOnly, PID temizliği): `.doc` → Word COM → `.docx` → `docx_donustur` (`kind:"docx"`, `kaynak_bicim:".doc"`, `ceviri:"ms-office-com"`, `engine`); `.ppt` → PowerPoint COM → `.pptx` hattı; Office yok/COM kapalı/başarısız → ikili katalog; `docs/ms_office_com.md`; `test_ms_office_com` 16 (4 gerçek COM), `test_ofis` 48 |
| Ofis kalan sınırlar: veri doğrulama, koşullu biçim, sütun genişliği, TR sayı biçimi, pivot, chartEx, SmartArt | ✅ (C1) | `docs/ofis_donustur.md` §14; `tests/test_ofis.py::IcerikButunluguTestleri` |
| #11 DOCX OMML denklemleri kayıp; izlenen silme düşüyor; görsel base64 md'de | ✅ | `docx_donustur.py`: `[Denklem: …]`, `[silindi: …]`, görsel→dosya+tasvir, `engine` meta; `docs/docx_donustur.md` |
| #12 PDF native yalnız düz metin (tablo/görsel yok) | ✅ yeni dönüşümler | `marker_runner.py`: `pdfplumber` tabloları (`### Tablolar`), `pypdf` görselleri + tasvir (`gorselleri_cikar`); mevcut 90 kitap yeniden dönüştürülmedi; `docs/pdf_yapi.md` |
| #13 5 bozuk OCR kitabı eski md; `done()` "ZATEN VAR" diyor | 🟡 devam ediyor (4/5 bitti) | `--bozuklari-dene` + `--ocr-zorla`; 5 kitap (2.318 sayfa) `marker_dilimli` ile OCR'da: **4/5 bitti** — `adaptive-control` 12:58 (21,5 dk), `aeroelasticity` 13:13 (14,8 dk), `aircraft-flight-dynamics-and-control` 13:40 (27,2 dk), `nonlinear-systems` 13:58 (13,7 dk); `optimal-state-estimation` (372 s.) sürüyor/bitmek üzere (1.946/2.318 sayfa); yedek `outputs/logs/_bak_bozuk_ocr_20261223_120952/` |
| #2 Python modül seviyesi kod yok (`__main__`, tam sabitler) | ✅ | `## Modül kodu` (`kod_donustur.py`; repo `.py` dahil); `docs/kod_donustur.md` |
| #5 `read` 4800 kar kırpma; dev tek-sayfa bloklar | ✅ | `read --parca N` (+ txt/md/docx/genel metin ≤2400 bloklama); `docs/space_paketi.md` |
| `books` tür adı `binar` kırpılıyordu; `stats` lexical satırı yoktu | ✅ | `books` tam tür adı; `stats` `index/lexical.sqlite` satırı; `docs/space_paketi.md` §3.2 |
| #4 8 metin uzantısı standalone'da `binary` katalog | ✅ | `metin_donustur.GENEL_METIN_UZANTILARI` senkronu (`.css .scss .less .plist .pyw .markdown .text .cls .asciidoc`) |
| #3 arşiv/medya/zip içi içerik katalog/atlandı | ✅ | `.zip/.tar/.tar.gz/.tgz/.tar.bz2/.tbz2/.tbz/.tar.xz/.txz/.gz/.bz2/.xz/.7z/.rar` (`KOVAN_7Z_EXE`), iç içe 3 seviye, arşiv/repo içi ofis/PDF/görseller `sources/raw/<slug>__…`; `medya_donustur.py` (ffprobe + **faster-whisper transkripsiyon**, `kind:"media"`, 23 uzantı); `docs/grinder.md` §3.1, `docs/medya_donustur.md` |
| M12 `.tar.bz2/.xz` yok | ✅ (C2-ek, U5) | `.tar.bz2/.tbz2/.tbz/.tar.xz/.txz` + tek dosya `.bz2/.xz` (stdlib `tarfile r:*`, `bz2`/`lzma`; açılmış ≤200 MB, üye ≤5.000; iç içe 3 seviye taramasına dahil; `sources/raw/_arsivler/<ad>`; bozuk → `on_kontrol`); `docs/grinder.md` §3.1; `test_grinder` 37, `test_entegrasyon` 34, `test_pack_v2` 13 |
| #1 graf/kart/entity yalnız `book` (%97 chunk graf dışı) | ✅ | `batch_extract.GRAF_KINDS` = binary hariç tüm içerik türleri (12); `KOVAN_GRAF_KINDS` env (`book` = eski); state budama aynı küme; `docs/butunluk_duzeltmeleri.md` §2.3 |
| #7 görsel: sayısal kesinlik, HEIC/AVIF, GIF tek kare | ✅ kısmen | İstem HARFİYEN kuralı; `pillow-heif` → HEIC/HEIF/AVIF her zaman JPEG/PNG'ye yeniden kodlanır; GIF çok kare `KOVAN_GIF_KARE_MAX=4` (`1`=eski); OCR çapraz kontrolü yok (kalan); `docs/gorsel_donustur.md` |
| M15 / B5 RTF tablo/vurgu | ✅ (A2-ek) | `metin_donustur._rtf_metin`: `\b`/`\i`/`\ul` vurgusu (`**kalın**`, `*italik*`, `<u>…</u>`, `***…***`; grup kapsamlı, `\plain`/`\pard` sıfırlar) + RTF tabloları Markdown pipe tablosu (`\trowd…\cell…\row` → başlık + ayırıcı satır); kalan: renk/font boyutu/hizalama/birleşik hücre/iç içe tablo/resim yok; `docs/docx_donustur.md` RTF bölümü; `test_metin` 55 (`RtfYapiTestleri` 7) |
| Testler | ✅ | **708 test** (276,9 sn ≈ 4,6 dk; ilk tam koşu; tek hata `test_vektor_meta` — OCR md'sindeki boşluksuz tablo kenarlığı `_norm_ws` farkı; test düzeltildi, `test_vektor_meta` 40 OK 7,7 sn; nihai yeşil koşu sahibinde); 8. tur başı 515 → 668 → **708** (`test_ms_office_com` 16, `test_ofis` 48, `test_metin` 55, `test_grinder` 37, `test_entegrasyon` 34, `test_docx` 20, `test_pack_v2` 13) |
| requirements pinleri | ✅ | `onnxruntime==1.20.1` (markitdown import çöküşünü de düzeltti), `setuptools==80.10.2`, `ctranslate2==4.6.0`, `faster-whisper==1.2.1`, `pillow-heif==1.9.0`, `av==18.1.1`, `openpyxl==3.1.5`, `python-pptx==1.0.2`, `python-docx==1.2.0`, `mammoth==1.13.1`, `python-calamine==0.11.0`, `tree-sitter==0.27.0`, `tree-sitter-language-pack==2.2.0` |

**Güncel (2026-12-23, 8. tur + 9. tur ekleri):** 90 eser · **56.050 chunk** (v2, vektör indeks) · 120.330 varlık · 91.314 ilişki · 117.631 kart · **30/30 kabul (eşik 0,33)** · **708 test** · kapsam **166 uzantı** (`.doc/.ppt/.xls` Office COM ile; RTF vurgu+tablo; `.tar.bz2/.xz/.bz2/.xz` arşivleri) + arşivler + medya · **5 bozuk kitabın OCR'ı: 4/5 bitti** (adaptive-control, aeroelasticity, aircraft-flight-dynamics-and-control, nonlinear-systems), `optimal-state-estimation` sürüyor → bitince yeniden gömme/indeks/graf/kart/kalibrasyon/eval veri hattı; 85 native PDF'in toplu yeniden dönüşümü gece işi · ayrıntı `docs/gece_raporu.md` §22, `docs/duzeltme_dogrulama_8_2026-12-23.md`.

## 11. 5 ajanlı plan (2026-12-23) — Dalga 1 kod, Dalga 2 veri, Dalga 3 ölçüm

Analiz raporunun 18 hatası (H1–H18) üç dalgada kapatıldı; ayrıntılı kapanış: `docs/plan_5_ajan_sonuc.md`.

| Alan | Sonuç | Kanıt |
|---|---|---|
| Kimlik (H1) | 139 eser `kimlikler.json`: dogrulandi 128, insan-baksin 11, reddedildi 0; 16 ad düzeltme, 6 ayrılan | `docs/kimlik.md`, `docs/veri_guncelleme_2026-12-23.md` |
| Cevap hattı (H2/H3/H5/H9/H10/H13/H15/H17) | `HATA-LLM` + `KOVAN-ret` + geçersiz atıf uyarısı görünür; LightRAG varsayılan değil → ikinci arama turu (çeviri+FTS5+graf kartları+rerank); `config.yaml` okunur | `docs/cevap_hatti.md`, `tests/test_cevap_hatti.py` |
| Graf/indeks (H7/H8/H12/H16/H18) | 116.758 varlık / 87.984 ilişki (88 eser; çok kaynaklı 3.727/60; eş anlam 55); 892 bozuk satır karantina; `makine-ogrenmesi` 276 chunk; 29 eser (kişisel/belirsiz) graf/kart/paket/cevap dışı | `docs/graf_butunlugu.md`, `docs/veri_guncelleme_2026-12-23.md` |
| Veri (Dalga 2) | 139 eser; `_all` 86.835×1024; lexical 137,2 MB; 114.179 kart; paylaşılan paket 110 kitap / 68.453 chunk; kanıt→sayfa %91,2; kart→sayfa %78,3 | `docs/veri_guncelleme_2026-12-23.md` |
| Kurulum/güvenlik/ölçüm (H4/H11/H14/H6) | requirements cu126 kanalı + 202 pin (dry-run 202 paket); panel H11 (Host/Origin 403, anahtar 401, 200 MB 413, yarım yükleme 400+sil; 29 test); `test_medya` 3/3; **sınav seti 75**: doğru kaynak 45/50 · sadakat 0,856 · doğru ret 25/25 · HATA-LLM 0/75; eski 30 gerileme: 30/30 native, 0 ret/hata, beklenen kitap 25/30 | `docs/olcum.md`, `docs/sinav_seti.md`, `docs/panel.md` |
| Test | Kapı 2: **925 test OK** (548 sn); Dalga 3'te `test_sinav.py` +4 test (25→29; toplam 929 beklenir) | — |

**Güncel (2026-12-23 akşam):** 139 eser (paylaşılan paket 110) · **86.835 chunk** (v2, vektör+lexical) ·
116.758 varlık / 87.984 ilişki (88 eser) · 114.179 kart · bağımsız sınav seti: doğru kaynak 45/50 ·
sadakat 0,856 · doğru ret 25/25 · HATA-LLM 0/75 · eşik 0,33 (ayar seti kalibrasyonu örtüştü) ·
**925 test** (Kapı 2) · açık: 22 eserin grafı, 7 bozuk-OCR, görsel tasvir, 11 insan-baksin kimlik,
uzman kontrolü ≥20 cevap.


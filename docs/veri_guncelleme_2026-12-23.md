# Veri güncelleme — 23 Aralık 2026 (Dalga 2, Ajan 4)

Bu rapor `D:\kovan\spaces\aero-control` ve `D:\kovan\spaces\makine-ogrenmesi` peteklerinde
23 Aralık 2026 akşamı yapılan gerçek veri işlerini (taşıma sonuçları, 55 yeni eser, indeksler,
graf/kart/paket) ve kararlarını belgeler. Kod tarafı Dalga 1'de `docs/graf_butunlugu.md`'de anlatıldı.

## Özet

| Ölçü | Önce (taşıma öncesi) | Sonra |
| --- | --- | --- |
| `aero-control` cleaned eser | 90 | **139** (84 mevcut + 55 yeni) |
| Paylaşılan pakete giren eser | 90 | **110** (84 mevcut + 26 acik); 29 eser (12 kisisel + 17 belirsiz) paket dışı |
| `_all` vektör/meta satırı | 56.050 (8. tur) → taşıma sonrası 49.247 | **86.835** |
| `lexical.sqlite` | 80,2 MB | **137,2 MB · 86.835 chunk** |
| Temiz graf varlık / ilişki | 120.330 / 91.314 (22 Aralık) → taşıma sonrası 108.889 / 81.851 | **116.758 / 87.984** (88 eser) |
| Kart | 117.631 (22 Aralık) → taşıma sonrası 106.667 | **114.179** |
| `makine-ogrenmesi` chunk / kart | 83 / — | **276 / 905** |

## 0. Yedek ve arka plan çıkarımının bitişi

- Taze yedek: `D:\kovan\_bak\dalga2_20261223_1549\aero-control` (1.051 dosya, 4.772,4 MB) ve
  `...\makine-ogrenmesi` (71 dosya, 37,1 MB). Graf çıkarımı sürerken başlatıldı, bittikten sonra
  4 değişen dosya senkronlandı; kaynak ve yedek dosya sayısı/boyutu birebir eşit.
- `C:\Users\108097\AppData\Local\Temp\ivmex\k9_ocr8_s02.log`: `STAGE 2 BITTI` görüldü (23.12 ~15:50).
  - İlk tur (batch-size=5, workers=6, 14:13:44): rc=2; `eksik-chunk:3/5=1, hata:None=8, json:JSONDecodeError=9`
    (18 başarısız batch); `BITTI. state: 14228 chunk islendi.`
  - Retry turu (batch-size=2, workers=6, 15:38:18): rc=0; `batch: 44 | ok: 44 | basarisiz: 0 | chunk: 88/88`;
    `BITTI. state: 14316 chunk islendi.`

## 1. Yeni 55 eserin slug haritası ve koşul tablosu

- `D:\kovan\gelen\slug_esleme.csv` (`id, slug, baslik, yazar, kullanim, sha256, sayfa, url, oncelik, kategori`)
  ve `D:\kovan\gelen\kosul_tablosu.csv` (`slug, kullanim, kaynak_adresi, baslik, yazar`) yazıldı.
- 55 slug `<yazarsoyadi>-<kisa-baslik>` biçiminde, ASCII küçük harf/tire; mevcut 90 + 16 yeni ad + 6 ayrılan
  adıyla çakışma yok (programla doğrulandı). Örnek: `caughey-introduction-to-aircraft-stability-and-control`,
  `marchman-aerodynamics-and-aircraft-performance`, `faa-phak-pilots-handbook-of-aeronautical-knowledge`.
- `kaynak_listesi.csv` 55 `dogrulandi` satır: `acik` 26, `kisisel` 12, `belirsiz` 17; öncelik 1: 41, öncelik 2: 14;
  `gelen\<id>.pdf` 55 dosyanın tamamı mevcut ve sha256 dolu.

## 2. `kimlikler.json` (taşıma öncesi)

`kimlik_uret.py D:\kovan\spaces\aero-control --cikti ...\kimlikler.json` → **90 eser**:
`durum` dogrulandi 82, reddedildi 6 (ayrılanlar), insan-baksin 2 (mevcut eserler
`aircraft-performance-and-design`, `robust-adaptive-control`); `kullanim` mevcut 90; `ayrilan` 6.

## 3. Taşıma (`kimlik_tasi.py`)

- Kuru çalışma (`tasima_kuru.txt`): 96 dosya adı, 24.071 vektör kaydı, 180.444 graf satırı, 44.315 kart,
  23 toc, 34.791 edge_pages, 44.171 entity_index; `_all.npy`'dan 7.899 vektör satırı çıkarılacak;
  `eval`'de ayrılan referansı 2 (dokunulmaz).
- `--uygula`: aynı sayılarla uygulandı; yedek `outputs/logs/_bak_tasima_20261223_155355` (90 dosya + `TASIMA.json`).
- Doğrulama:
  - `cleaned/`: **84** eser; yeni adlar yerinde (`adaptive-control` → `jpl-85-29-flexible-space-structures-workshop`,
    `dynamics-of-atmospheric-flight` → `etkin-reid-dynamics-of-flight`, `aircraft-flight-dynamics-and-control` →
    `agard-cp-470-flight-in-adverse-conditions`, `aeroelasticity` adı değişmedi); eski 16/ayrılan ad cleaned'da yok.
  - `sources/ayrilan/`: 6 eser (`fundamentals-of-flight`, `optimal-state-estimation`,
    `aircraft-design-a-conceptual-approach`, `computer-controlled-systems`, `kalman-filtering-theory-and-practice`,
    `probabilistic-robotics`) — her birinde `NEDEN.md`, `neden.json`, `cleaned/`, `index/`, `raw/`.
  - `index/vector/`: 84 npy + 84 meta + 84 stamp; `_all.meta.jsonl` 49.247 satır = `_all.npy` (49.247, 1024);
    per-book toplam 49.263 satır (16 birebir aynı metin `_all`'da tekilleşti); `_all`'da eski slug yok.
  - Ham graf `file` alanlarında eski slug 0; yeni slug'lar yerinde (ör. `etkin-reid-dynamics-of-flight`,
    `jpl-85-29-flexible-space-structures-workshop`, `sadraey-aircraft-design`).
  - `lexical.sqlite` taşımada yeniden kuruldu (80,2 MB).
  - `eval/questions.yaml`'daki 2 ayrılan referansına (xtra3 → probabilistic-robotics, xtra18 → optimal-state-estimation)
    dokunulmadı; eski 30 soruluk gerileme seti için not: bu iki soru artık ayrılan esere işaret ediyor (Ajan 5 / Dalga 3).

## 4. Beş OCR kitabı (H18) kontrolü

Yeniden OCR edilen 5 kitap: `jpl-85-29-flexible-space-structures-workshop` (eski `adaptive-control`),
`aeroelasticity`, `agard-cp-470-flight-in-adverse-conditions` (eski `aircraft-flight-dynamics-and-control`),
`davis-nonlinear-differential-integral-equations` (eski `nonlinear-systems`), `optimal-state-estimation`.

- İlk 4'ü cleaned'da; **`optimal-state-estimation` karar tablosu gereği ayrılan 6 eserden biri** (Lewis
  `optimal-estimation-frank-lewis` ile aynı eser; metni daha temiz olan kaldı) → `sources/ayrilan/optimal-state-estimation`.
- State kapsaması (4000/200 pencere): jpl 207/207, aeroelasticity 309/309, agard 284/284, davis 307/307,
  optimal-estimation-frank-lewis 178/178 → **eksik chunk 0** (ek `batch_extract` gerekmedi).
- Graf satırları (ham): jpl 2316 varlık/1449 ilişki; aeroelasticity 3696/2371; agard 4004/2499; davis 2129/1203;
  optimal-estimation-frank-lewis 3720/2381. Taşımayla adları güncellendi.
- Kalite kapısı: bu 5 kitabın md'leri 23 Aralık'ta `marker_dilimli` ile `dilimli-ok` üretildi; yeniden OCR gerekmedi.

## 5. Yeni 55 eser

### 5.1 PDF metin katmanı kalite taraması (salt okuma, `marker_runner.metin_skoru`)

55 PDF, 16.687 sayfa (beklenen sayfa toplamıyla birebir aynı), tarama 84 sn:

| Sınıf | Adet | Eserler |
| --- | --- | --- |
| uygun (native temiz) | **48** | — |
| bozuk-OCR (karışık harf oranı > 0.005) | **5** | `barfoot-state-estimation-for-robotics` (0.0116, ayrıca sessiz5 0.0123), `duke-linear-aircraft-model` (0.0111), `heffley-mnich-minimum-complexity-helicopter-model` (0.0120), `nguyen-stall-post-stall-simulator-study` (0.0162), `luukkonen-modelling-and-control-of-quadcopter` (0.0053) |
| sessiz-yigin (5+ ardışık sessiz > 0.006) | **2** | `diebel-representing-attitude` (0.0176), `maine-iliff-identification-of-dynamic-systems` (0.0076) |
| metin-yok (taranmış) | **0** | — |

Bozuk-OCR/sessiz-yigin olan 7 PDF **yeniden OCR'a sokulmadı** (GPU'da saatler süreceği için karar
koordinatörün); native metin katmanıyla alındı ve `cleaned/<slug>/_meta.json` içindeki
`kalite.uygun=false, ocr_yapilmadi=true` ile `marker_run.csv` satırında not düşüldü.

### 5.2 Görsel tasviri kararı

3 eserlik denemede `KOVAN_GOMULU_GORSEL_TASVIR` açık (varsayılan) ile başlandı; ilk kitapta
(`johnson-comprehensive-model-of-rotorcraft`, 160 gömülü görsel → en fazla 40 tasvir) tek bir görsel
tasviri çağrısı 180 saniyede yanıt vermedi ve kitap 8+ dakika takıldı (`gorsel_donustur.aciklama_uret`).
Süreç durduruldu; **tüm 55 eser `KOVAN_GOMULU_GORSEL_TASVIR=0` ile dönüştürüldü** (görseller
`sources/figures/<slug>/` altına çıkarıldı, md'de `[görsel: sN_gK (WxH)]` işaretleri var; **0 görsel
tasvir çağrısı**). Görsel tasviri istenirse acik 26 eser için ayrı bir koşuda açılabilir.

### 5.3 3 eserlik deneme (öncelik 1, acik; biri uzun)

| Eser | Sayfa | PDF MB | Süre | md KB | chunk v2 | 4000-kar pencere | görsel dosya |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `johnson-comprehensive-model-of-rotorcraft` | 450 | 10,3 | 75,0 sn | 350 | 374 | 92 | 450 |
| `marchman-aerodynamics-and-aircraft-performance` | 255 | 25,0 | 53,9 sn | 526 | 542 | 139 | 142 |
| `faa-phak-pilots-handbook-of-aeronautical-knowledge` | 522 | 74,0 | 406,5 sn | 2.018 | 1.943 | 530 | 331 |

Üçü de `native-ok`; toplam 1.227 sayfa, 535 sn (0,44 sn/sayfa seri); md 2,82 MB; 2.859 chunk v2;
761 graf penceresi. `faa-phak` (resimli büyük FAA el kitabı) tablo/görsel çıkarımında en yavaş adım.
Sonuç başarılı → 55'in tamamına geçildi.

### 5.4 55 eserin intake + dönüşümü

- Intake: `D:\kovan\gelen\<id>.pdf` → `inbox\<slug>.pdf` → `kovan_grind --stages intake --once`:
  deneme 3 (`alinan=3 kopya=0 red=0`, 7,2 sn) + kalan 52 (`alinan=52 kopya=0 red=0`, 20,8 sn);
  tüm PDF'ler `sources/raw/<slug>.pdf`'ye düştü, sha256'lar `kaynak_listesi.csv` ile uyumlu.
- Dönüşüm: `marker_runner.native_extract` (native sayfa metni + pdfplumber tabloları + pypdf görselleri;
  tasvir kapalı), her esere `cleaned/<slug>/<slug>.md` + `_meta.json` (kind=book, sayfa, kalite) +
  `marker_run.csv` `native-ok` satırı. Deneme 3 seri; kalan 52 **4 paralel süreçle 19,4 dk** (hata 0).

| Koşul | Eser | Sayfa | md MB | chunk v2 | 4000-kar pencere | seri dönüşüm dk |
| --- | --- | --- | --- | --- | --- | --- |
| acik | 26 | 7.612 | 18,86 | 19.206 | 5.080 | 50,2 |
| kisisel | 12 | 5.493 | 10,65 | 11.339 | 2.775 | 12,1 |
| belirsiz | 17 | 3.582 | 6,65 | 7.086 | 1.743 | 7,2 |
| **toplam** | **55** | **16.687** | **36,16** | **37.631** | **9.598** | **69,4** (duvar 19,4) |

- Görsel dosyası toplamı: 8.169 (`sources/figures/<slug>/`). 139 cleaned eserin tamamında md ve `_meta.json` var.
- Coğrafi değil ama işlem olarak: dönüşüm sonunda `cleaned/` **139** eser (84 eski + 55 yeni).

### 5.5 Son `kimlikler.json`

`kimlik_uret.py D:\kovan\spaces\aero-control --cikti ...\kimlikler.json --kosul-tablosu D:\kovan\gelen\kosul_tablosu.csv`
→ **139 eser**: `kullanim` mevcut 84, acik 26, kisisel 12, belirsiz 17; `durum` dogrulandi 128,
insan-baksin 11, reddedildi 0; `ayrilan` 0 (6 ayrılan `sources/ayrilan/` altında).

- Yeni 55: dogrulandi 46, insan-baksin 9. İnsan-baksin olanlar (kullanım koşulları yine kosul tablosundan):
  `astrom-murray-feedback-systems` (kisisel), `faa-iph-instrument-procedures-handbook` (acik),
  `lemmon-advanced-control-systems` (belirsiz), `liberzon-calculus-of-variations-and-optimal-control-theory` (belirsiz),
  `optimal-and-learning-control-for-autonomous-robots` (belirsiz; yazar alanı boş),
  `rawlings-model-predictive-control` (kisisel), `sola-a-micro-lie-theory` (belirsiz),
  `sola-quaternion-kinematics-for-the-error-state-kf` (belirsiz), `sontag-mathematical-control-theory` (belirsiz).
  Neden: başlık/yazar ilk 5 sayfada birebir bulunamadı (ör. "2. baskı" / "taslak" ekleri, kapak sayfası farkı).
- Eski 84'ten insan-baksin 2: `aircraft-performance-and-design`, `robust-adaptive-control` (mevcut).
- Eski eserlerde 3 kayıtta `sha256` yok, eski arXiv kayıtlarında `kaynak_adresi` yok (taşıma öncesi durum).

## 6. İndeksler (`aero-control`)

### 6.1 Vektör indeksi (`build_vector_index.py`, GPU)

- 1. koşu: 138 eser (o anda `faa-airframe` henüz dönüşmemişti) — `INDEX TAMAM: (83.280, 1024) | 1576 sn`
  (~26,3 dk; model yükleme 15 sn; ~52 chunk/sn). 139 stamp'ı eski biçimde (`chunk_surum` yok) olduğundan
  84 eski eser de yeniden gömüldü.
- 2. koşu (artımlı): `[45/139] faa-airframe-maintenance-handbook: 3555 chunk (70 sn)`, 138 eser `ATLA`,
  `INDEX TAMAM: (86.835, 1024) | 88 sn` (toplam 194 sn).
- Sonuç: `_all.meta.jsonl` **86.835** satır = `_all.npy` (86.835, 1024) float32, 339,2 MB; **139 kitap**;
  per-book toplam 86.894 satır (59 birebir aynı metin `_all`'da tekilleşti; 0 tekrar kalan); chunk uzunluk
  min 4 / ort 939,2 / max 1200 kar; 139 stamp'ın tamamı `chunk_surum=v2, model=bge-m3`.
- 139 eser: 84 mevcut 49.263 chunk + 55 yeni 37.631 chunk = 86.894 per-book.

### 6.2 Kelime indeksi (`lexical_indeks.py --zorla`)

`lexical: 86.835 chunk · 137,2 MB · 19,50 sn` → `index/lexical.sqlite`. Vektör `_all` satırı (86.835) =
FTS chunk sayısı (86.835) = meta satırı (86.835) — eşit.

### 6.3 Graf

| Adım | Sonuç |
| --- | --- |
| Ham graf (yeniden çıkarım sonrası) | 150.207 geçerli varlık / 90.452 geçerli ilişki; 892 bozuk satır (534 varlık + 358 ilişki) |
| H16 karantina (`graph_bozuk.jsonl`) | 892 kayıt; hepsinin `h` alanı komşu geçerli satırdan (`onceki-satir`) çıkarıldı (satır içinde `h` yok); 439 benzersiz chunk hash'i |
| Yeniden çıkarım işareti | `graph_karantina_hashler.json`: 439 hash; ilk `graf_norm` 379 hash'i state'ten düşürdü (60'ı state'te yoktu) |
| Karantina chunk'ları | 379/379 yeniden çıkarıldı: `planning-algorithms` 207/207, `bartoszewicz-robust-control-theory-applications` 172/172 (ilk turda 20'si JSON/hata:None ile başarısız oldu, batch-size=2 retry turu 10/10 + 10/10 tamamladı; ikinci `graf_norm` `yeni istek: 0` — işaret idempotent) |
| Ontoloji dışı ilişki | 31 (`graph_edges_ontoloji_disi.jsonl`; ham 316'dan eşlenen typho/bileşik tipler `MODELLENIR→MODELLENER` vb.); tipler: UCUS_ARACI 10, boş 6, SEZER 5, OLGU_KOSUL 3, diğer 7 |
| Temiz graf (`graph_entities/edges_clean.jsonl`) | **116.758 varlık / 87.984 ilişki** (88 eser: 84 eski + 4 yeni); 33.428 varlık + 2.411 ilişki kaynağıyla birleştirildi; **çok kaynaklı 3.727 varlık / 60 ilişki**; eş anlamla birleşen 55 kayıt (`Uçak`←`Aircraft`, `Mach sayısı`←`Mach number` vb.) |
| İlişki tipleri (temiz) | KOSULLAR 20.799, DENETLENIR 15.827, BELGELER 14.466, DUYAR 12.812, MODELLENER 12.422, ETKILER 11.658 (yalnız ontology tipleri) |
| H18 kimlik filtresi | `kimlik: 29 eser paylasim disi (kisisel/belirsiz) -> temiz grafa alinmadi (varlik 0, iliski 0)` — bu eserlerden hiç graf çıkarılmadığı için atılan satır 0 |
| `kanit_sayfa.py` | 87.984 kenar; eşleşen 80.235 (**%91,2** sayfalı); `index/edge_pages.tsv` 4.079,9 KB |
| `extract_state.json` | 12.407 anahtar; geçerli chunk 21.863: state = eski 84 eser 12.265 + yeni acik 142 (4 eser); bayat 0 |

**Graf çıkarımı kararı (yeni eserler):** Yeni `acik` 26 eserin toplam graf penceresi **5.080**
(4000-kar pencere); kisisel+belirsiz 29 eser H18 gereği graf dışı (4.518 pencere). Stage 2 hızı ~13,6
chunk/dk ölçüldü; 5.080 pencere ≈ **6,2 saat** > 40 dk eşiği. Bu yüzden Dalga 2'de graf çıkarımı
**karantina chunk'ları (379) tamamlanacak + öncelik-1 `acik` eserlerden küçükten büyüğe bir alt kümeyle
sınırlandı**: `britting-strapdown-navigation-equations` (7/7 chunk), `duke-linear-aircraft-model` (36/36),
`heffley-mnich-minimum-complexity-helicopter-model` (36/36), `johnson-dynamics-of-advanced-rotor-systems`
(63/63; ilk turda 5 chunk JSON hatası → batch-size=2 retry 5/5). Bu 4 eser temiz grafa ve kartlara girdi
(varlık/ilişki: britting 83/46, duke 289/255, heffley 404/312, johnson-dynamics 880/703).
Kalan 22 `acik` eserin **4.938 penceresi** state'te yok → `batch_extract.py` devam koşusuyla (öncelik 1
önce) çıkarılmalı; `kisisel`/`belirsiz` 29 eser (4.518 pencere) otomatik atlanır.

## 7. Kartlar, sayfa önerileri ve paket

- `build_fact_cards.py` (GPU): okunan 116.758 varlık / 87.984 ilişki (bozuk 0);
  `kimlik: 29 eser paylasim disi (kisisel/belirsiz) -> kartlara alinmadi (varlik 0, iliski 0)`;
  kart hazırlığı 64 sn → **114.179 kart** (metin ort. 367 kar); embedding `(114.179, 1024)` float16, 223,0 MB,
  NaN 0, 741 sn (toplam 918 sn ≈ 15,3 dk).
- Kart alanları: 114.179 kartın tamamında `kaynaklar` (kaynak listesi) ve `kaynak_kitaplar` var;
  çok kaynaklı kart 4.147; ortalama kaynak kitap 1,06. `es_anlamli` alanı eş anlamla birleşen adlarda dolu.
- `kart_sayfa.py`: 87.984 kenar; sayfalı kenar (`edge_pages`) 80.235 (%91,2); varlık adı 115.309;
  sayfası bulunan ad 90.496 (%78,5), 115.603 çift; kart 114.179, **sayfası bulunan kart 89.429 (%78,3)**;
  `cards.pages.tsv` 8.554,1 KB.
- `space_pack.py`: **110 kitap** (84 mevcut + 26 acik; 29 kisisel/belirsiz dışarıda), **68.453 chunk**
  (paylaşılan eserlerin chunk'ı; toplam 86.835 − 29 eserin 18.382 chunk'ı), 116.758 varlık, 87.984 ilişki,
  114.179 kart; `kinds: book 110`; toc 3.229 satır (22/110 kitapta bölüm başlığı); `manifest.json` 35,9 KB,
  `space_map.json` 48,2 KB, `toc.jsonl` 350,4 KB, `entity_index.tsv` 16,6 MB (114.179 satır).
  Manifest notu: `paylaşım dışı: 29 eser (kimlikler.json kullanım koşulu 'kisisel'/'belirsiz') paylaşılan
  pakete (manifest, space_map, SPACE_GUIDE, README, toc.jsonl, entity_index.tsv) alınmadı; yerel indeksler
  (index/vector, index/lexical.sqlite, index/fact_cards) değiştirilmedi.`
  Paket dosyalarında (manifest, SPACE_GUIDE, README, space_map, toc, entity_index) kisisel/belirsiz slug
  sızıntısı yok (programla kontrol: 29 slug'ın hiçbiri geçmiyor). Yerel `index/vector` (86.835 satır, 139 kitap),
  `index/lexical.sqlite` (86.835 chunk, 139 kitap; 18.382 chunk kisisel/belirsiz eserlerden) ve
  `index/fact_cards` (114.179 kart) yerel aramada bu eserleri koruyor; lexical tazelik imzası güncel
  olduğu için `space_pack` yeniden kurmadı.
- `space_explore` doğrulaması (`KOVAN_SPACE=aero-control`):
  - `card "Uçak"`: `[1] Uçak · UCUS_ARACI · deg 538 · aerodynamics-for-naval-aviators, sadraey-aircraft-design,
    etkin-reid-dynamics-of-flight · eş anlamlı: Aircraft, aircraft` + `kaynaklar (34 kitap): ...`
    (taşıma öncesi 32 olan kaynak kitap sayısı 34'e çıktı; `sadraey-aircraft-design`,
    `etkin-reid-dynamics-of-flight`, `agard-cp-470-flight-in-adverse-conditions`, `jpl-85-29-...` adlarıyla
    güncel + yeni `duke-linear-aircraft-model`). `card "Aircraft"` aynı karta gider.
  - `card "Mach number"`: `Mach sayısı · OLCU_BIRIM · deg 134 ... eş anlamlı: Mach number, Mach Number`
    (27 kaynak kitap).
  - `entity "Uçak"`: `1065 varlık, 538 ilişki`; `1. Uçak [UCUS_ARACI] · kaynaklar (34): ...`.
  - `books`: `110 eser (manifest.json; ... türler: book 110)`; `overview`: `110 eser · 68.453 chunk ·
    116.758 varlık · 87.984 ilişki · 114.179 kart · 0 sembol · 0 tablo · 0 slayt · 0 repo` (son 3 eski ofis
    katmanı taşıma/kapsam gereği yok; tüm kitaplar `book`).
  - `search "flight stability"`: 19.124 eşleşme, 0,03 sn (FTS5 hızlı yolu, 86.835 chunk).
    `search "uçak kararlılığı"` → 0 eşleşme (chunk'lar İngilizce; Türkçe sorgu çevirisi cevap hattındadır /
    Ajan 3; `card`/`entity` komutları Türkçe adla çalışır).
- `Uçak` kartının 34 kaynak kitabı (`kaynak_kitaplar`):
aerodynamics-for-naval-aviators, sadraey-aircraft-design, etkin-reid-dynamics-of-flight, flight-dynamics-principles, etkin-dynamics-of-atmospheric-flight, agard-cp-470-flight-in-adverse-conditions, introduction-to-flight, understanding-flight, flight-vehicle-aerodynamics, synthesis-of-subsonic-airplane-design, siouris-missile-guidance-and-control-systems, aircraft-performance-and-design, labbe-kalman-and-bayesian-filters-in-python, optimal-estimation-frank-lewis, bartoszewicz-robust-control-theory-applications, duke-linear-aircraft-model, applied-nonlinear-control, kuethe-chow-foundations-of-aerodynamics, fundamentals-of-aerodynamics, usaf-afm-52-31-guided-missiles-fundamentals, optimal-control-linear-quadratic-methods, arxiv-2206-05596-neural-network-flight-control-systems, aeroelasticity, helicopter-flight-dynamics, nasa-adaptive-control-allocation-actuator-failures-2010, modern-control-engineering, robust-adaptive-control, introduction-to-uav-systems, planning-algorithms, arxiv-2103-07820-uas-detect-and-avoid-control-allocation, countering-unmanned-aircraft-systems, fiber-reinforced-composites-mallick, jpl-85-29-flexible-space-structures-workshop, category-theory-for-the-sciences.

## 8. `makine-ogrenmesi` peteği (H8)

- `build_vector_index.py` (KOVAN_SPACE=makine-ogrenmesi): stampsız 6 eser `yeniden_gom` → 43+39+63+56+47+28
  = **276 chunk** (eski 83, 500-kar kesik); `INDEX TAMAM: (276, 1024) | 7 sn` (toplam 139 sn);
  yeni stamp'lar `chunk_surum=v2, model=bge-m3`.
- `lexical_indeks.kur`: 276 chunk · 0,5 MB · 0,34 sn.
- `graf_norm.py`: 926 varlık / 868 ilişki (434 varlık + 129 ilişki birleşti; çok kaynaklı 27 varlık, 3 ilişki).
- `kanit_sayfa.py`: 868 kenar; eşleşen 826 (**%95,2**); `edge_pages.tsv` 41,3 KB.
- `build_fact_cards.py`: 905 kart (cards.npy float16 1024d, 1,8 MB; NaN 0; toplam 139 sn).
- `kart_sayfa.py`: 771/905 kart sayfalı (**%85,2**); 965 çift.
- `space_pack.py`: 6 kitap · 276 chunk · 926 varlık · 868 ilişki · 905 kart; manifest/space_map/guide güncel.
- `kimlikler.json` yok → kısıt yok (eski davranış).

## 9. Bekleyenler / sınırlar

1. **Yeni acik 22 eserin grafı** (4.938 pencere) çıkarılmadı — `batch_extract.py` (öncelik 1 acik eserler
   önce; `--book` veya toplu) ile devam ettirilmeli; bitince `graf_norm` → `kanit_sayfa` → `build_fact_cards`
   → `kart_sayfa` → `space_pack` yeniden koşulmalı (kartlar yalnız grafi olan eserler için üretildi).
2. **Görsel tasvirleri** kapalı (`KOVAN_GOMULU_GORSEL_TASVIR=0`): 8.169 görsel dosyası var, md'de yalnız
   `[görsel: ...]` işareti; tasvir metni yok (vision çağrısı 180 sn'de yanıt vermedi).
3. **7 bozuk-OCR/sessiz-yigin PDF** yeniden OCR edilmedi; native metinle indeksli (kalite notu `_meta.json`).
4. 9 yeni eser + 2 eski eser `kimlikler.json`'da `durum=insan-baksin` (kullanım koşulu doğru; başlık/yazar
   kanıtı elle bakılmalı).
5. `eval/questions.yaml`'daki 2 ayrılan eser referansı (xtra3, xtra18) dokunulmadı — eski 30 soruluk set.
6. `docs/grinder.md`, `docs/space_paketi.md`, `templates/SPACE_GUIDE.template.md` güncellemeleri Ajan 5 kapsamı.

## Ek — 55 yeni eser dönüşüm tablosu

| # | slug | koşul | öncelik | sayfa | kalite kapısı | md KB | chunk v2 | 4000-kar pencere | dk |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `caughey-introduction-to-aircraft-stability-and-control` | belirsiz | 1 | 153 | uygun | 276 | 293 | 70 | 0.4 |
| 2 | `marchman-aerodynamics-and-aircraft-performance` | acik | 1 | 255 | uygun | 522 | 542 | 139 | 0.9 |
| 3 | `ruijgrok-elements-of-airplane-performance` | acik | 1 | 433 | uygun | 748 | 789 | 194 | 0.8 |
| 4 | `talay-introduction-to-the-aerodynamics-of-flight` | acik | 1 | 212 | uygun | 276 | 292 | 73 | 1.0 |
| 5 | `abbott-summary-of-airfoil-data-naca-824` | acik | 1 | 261 | uygun | 727 | 692 | 184 | 2.9 |
| 6 | `maine-iliff-identification-of-dynamic-systems` | acik | 1 | 137 | sessiz-yigin | 471 | 458 | 126 | 0.6 |
| 7 | `maine-iliff-parameter-estimation-output-error` | acik | 1 | 177 | uygun | 553 | 539 | 147 | 1.2 |
| 8 | `duke-linear-aircraft-model` | acik | 1 | 108 | bozuk-OCR | 133 | 147 | 36 | 0.6 |
| 9 | `nguyen-stall-post-stall-simulator-study` | acik | 1 | 233 | bozuk-OCR | 287 | 276 | 74 | 1.2 |
| 10 | `tomayko-computers-take-flight` | acik | 2 | 197 | uygun | 481 | 488 | 126 | 0.4 |
| 11 | `chambers-modeling-flight` | acik | 2 | 202 | uygun | 553 | 553 | 145 | 1.4 |
| 12 | `loftin-quest-for-performance` | acik | 2 | 559 | uygun | 1034 | 1134 | 273 | 1.4 |
| 13 | `astrom-murray-feedback-systems` | kisisel | 1 | 573 | uygun | 1403 | 1423 | 362 | 1.6 |
| 14 | `rawlings-model-predictive-control` | kisisel | 1 | 821 | uygun | 1546 | 1612 | 394 | 0.9 |
| 15 | `borrelli-predictive-control-for-linear-and-hybrid-systems` | kisisel | 1 | 448 | uygun | 870 | 880 | 218 | 0.8 |
| 16 | `doyle-feedback-control-theory` | belirsiz | 1 | 219 | uygun | 348 | 359 | 88 | 0.3 |
| 17 | `liberzon-calculus-of-variations-and-optimal-control-theory` | belirsiz | 1 | 200 | uygun | 543 | 539 | 139 | 0.4 |
| 18 | `sontag-mathematical-control-theory` | belirsiz | 1 | 544 | uygun | 1116 | 1171 | 284 | 0.6 |
| 19 | `basar-control-system-theory-and-design` | belirsiz | 1 | 238 | uygun | 307 | 346 | 79 | 0.2 |
| 20 | `lemmon-advanced-control-systems` | belirsiz | 1 | 346 | uygun | 543 | 607 | 138 | 0.4 |
| 21 | `murray-optimization-based-control` | kisisel | 1 | 165 | uygun | 358 | 369 | 92 | 0.3 |
| 22 | `boyd-linear-matrix-inequalities` | kisisel | 1 | 205 | uygun | 471 | 466 | 121 | 0.3 |
| 23 | `boyd-barratt-linear-controller-design` | belirsiz | 1 | 426 | uygun | 778 | 815 | 201 | 0.6 |
| 24 | `optimal-and-learning-control-for-autonomous-robots` | belirsiz | 2 | 101 | uygun | 195 | 199 | 49 | 0.3 |
| 25 | `boyd-vandenberghe-applied-linear-algebra` | belirsiz | 2 | 473 | uygun | 942 | 964 | 244 | 0.9 |
| 26 | `martins-ning-engineering-design-optimization` | kisisel | 2 | 642 | uygun | 1393 | 1394 | 340 | 1.3 |
| 27 | `barfoot-state-estimation-for-robotics` | kisisel | 1 | 580 | bozuk-OCR | 1096 | 1159 | 273 | 0.8 |
| 28 | `sarkka-bayesian-filtering-and-smoothing` | kisisel | 1 | 252 | uygun | 451 | 496 | 119 | 0.3 |
| 29 | `anderson-moore-optimal-filtering` | kisisel | 1 | 367 | uygun | 727 | 770 | 190 | 2.0 |
| 30 | `sola-quaternion-kinematics-for-the-error-state-kf` | belirsiz | 1 | 95 | uygun | 174 | 185 | 44 | 0.1 |
| 31 | `sola-a-micro-lie-theory` | belirsiz | 1 | 17 | uygun | 82 | 74 | 21 | 0.1 |
| 32 | `kok-inertial-sensors-for-position-and-orientation` | belirsiz | 1 | 90 | uygun | 246 | 237 | 63 | 0.2 |
| 33 | `woodman-an-introduction-to-inertial-navigation` | belirsiz | 1 | 37 | uygun | 72 | 72 | 19 | 0.1 |
| 34 | `diebel-representing-attitude` | belirsiz | 1 | 35 | sessiz-yigin | 102 | 95 | 25 | 0.1 |
| 35 | `britting-strapdown-navigation-equations` | acik | 1 | 31 | uygun | 20 | 27 | 7 | 0.2 |
| 36 | `esa-gnss-data-processing-vol1` | belirsiz | 1 | 238 | uygun | 522 | 537 | 134 | 0.8 |
| 37 | `esa-gnss-data-processing-vol2` | belirsiz | 2 | 344 | uygun | 522 | 548 | 134 | 1.4 |
| 38 | `sarkka-solin-applied-stochastic-differential-equations` | kisisel | 2 | 324 | uygun | 573 | 631 | 150 | 1.0 |
| 39 | `lynch-park-modern-robotics` | kisisel | 2 | 642 | uygun | 1167 | 1234 | 300 | 1.8 |
| 40 | `murray-robotic-manipulation` | kisisel | 2 | 474 | uygun | 850 | 905 | 216 | 1.0 |
| 41 | `padfield-rotorcraft-certification-by-simulation` | acik | 1 | 249 | uygun | 573 | 576 | 150 | 0.6 |
| 42 | `song-trajectory-planning-and-guidance-for-launch-vehicles` | acik | 1 | 229 | uygun | 492 | 508 | 129 | 3.8 |
| 43 | `johnson-comprehensive-model-of-rotorcraft` | acik | 1 | 450 | uygun | 348 | 374 | 92 | 1.2 |
| 44 | `johnson-ndarc-theory` | acik | 1 | 324 | uygun | 645 | 658 | 166 | 0.6 |
| 45 | `johnson-dynamics-of-advanced-rotor-systems` | acik | 1 | 117 | uygun | 236 | 237 | 63 | 0.5 |
| 46 | `heffley-mnich-minimum-complexity-helicopter-model` | acik | 1 | 102 | bozuk-OCR | 133 | 142 | 36 | 0.8 |
| 47 | `luukkonen-modelling-and-control-of-quadcopter` | belirsiz | 1 | 26 | bozuk-OCR | 41 | 45 | 11 | 0.2 |
| 48 | `faa-phak-pilots-handbook-of-aeronautical-knowledge` | acik | 1 | 522 | uygun | 2017 | 1943 | 530 | 6.8 |
| 49 | `faa-hfh-helicopter-flying-handbook` | acik | 1 | 203 | uygun | 758 | 728 | 201 | 5.1 |
| 50 | `faa-afh-airplane-flying-handbook` | acik | 1 | 406 | uygun | 1229 | 1231 | 328 | 1.8 |
| 51 | `faa-wb-aircraft-weight-and-balance-handbook` | acik | 1 | 114 | uygun | 297 | 296 | 79 | 0.7 |
| 52 | `faa-ifh-instrument-flying-handbook` | acik | 2 | 371 | uygun | 1198 | 1142 | 313 | 4.3 |
| 53 | `faa-iph-instrument-procedures-handbook` | acik | 2 | 312 | uygun | 901 | 867 | 238 | 3.6 |
| 54 | `faa-airframe-maintenance-handbook` | acik | 2 | 1052 | uygun | 3697 | 3555 | 972 | 7.3 |
| 55 | `nasa-se-systems-engineering-handbook` | acik | 2 | 356 | uygun | 983 | 1012 | 259 | 0.4 |


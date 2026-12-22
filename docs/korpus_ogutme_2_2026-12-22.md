# Korpus Öğütme Raporu — 2. dalga: 12 yeni PDF, 60 → 72 kitap (2026-12-22)

**Space:** `D:\kovan\spaces\aero-control` · **Motor:** `kovan_grind.py` (intake→verify→convert, sonra aşamalı) + resume/retry'lar
**Kaynak listesi:** `docs/korpus_genisletme_2.md` (12 PDF / 276 sayfa / 45,5 MB — 10 NASA NTRS + 2 arXiv; hepsi açık erişimli, metin katmanlı)

## Öncesi / sonrası

| Katman | Önce (60 kitap) | Sonra (**72 kitap**) |
|---|---|---|
| Ham PDF (`sources/raw`) | 57 | **69** (+12) |
| Markdown (`cleaned`) | 60 (60/60 sayfa işaretli) | **72 (72/72 sayfa işaretli)** |
| Vektör (`_all`) | 23.380 chunk | **23.616 chunk** (+236; tekil metin 23.616/23.616 — kopya yok) |
| Graf (temiz) | 113.682 varlık / 85.581 ilişki | **116.171 varlık / 87.283 ilişki** |
| Graf (ham) | 147.757 / 88.291 | 150.896 / 90.033 |
| `edge_pages.tsv` | 85.581 kenar (%88,9) | **87.283 kenar → 77.708 eşleşme (%89,0)** |
| Fact-card | 111.122 (float16) | **113.588 (float16, 222 MB)** |
| `cards.pages.tsv` | 85.978 satır | **87.846 satır** (kartların %76,8'inde sayfa) |
| TOC | 1.544 | **1.556** |
| `entity_index.tsv` | 110.650 satır | **113.114 satır** |
| Boyut | index 740,8 MB | sources 1.825,5 MB · cleaned 55,1 MB · **index 749,7 MB** · outputs 116,7 MB |
| Sayfa (PDF) | 25.412 (57 PDF) | **25.688** (69 PDF) |

## Aşama aşama

| Aşama | Süre | Sonuç |
|---|---:|---|
| **intake** | 5,2 sn | 12 dosya → 12/12 alındı; kopya 0, red 0 |
| **verify** (`korpus_zemin`) | 1,3 sn | tüm PDF'ler açılabilir |
| **convert** (`marker_runner` native + `metin_donustur`) | 29,3 sn | 12/12 **native** (metin katmanlı; OCR/GPU yok) → 72 cleaned md |
| **graph** (`batch_extract`, 4→3 worker) | ~1,5 sa (kesintili) | 13.639 chunk'ın tamamı (%100) — 214 yeni chunk; ayrıntı aşağıda |
| **norm** (`graf_norm`) | ~10 sn | 116.171 varlık / 87.283 ilişki |
| **vector** (`build_vector_index`) | 28 sn (+model yükleme) | 12 kitap +236 chunk; `_all` 23.616 (dedupe kodda) |
| **kanit_sayfa** | 42,3 sn | 87.283 kenar; %89,0 sayfa eşleşmesi |
| **cards** (`build_fact_cards`) | 764 sn | **113.588 kart × 1024 float16** (221,9 MB); NaN 0 |
| **kart_sayfa** | 3,1 sn | 87.846 satır (kart %76,8) |
| **pack** (`space_pack`) | 5,7 sn | manifest / space_map / toc 1.556 / entity_index 113.114 / guide |

## Graf çıkarımı — 2. dalga notları
- 214 yeni chunk → 43 batch (5'li, 4 worker). İlk koşu **sunucu yeniden başlatmasıyla kesildi** (09:57); resume edildi (state atomik kaydedildiği için iş kaybı yok, 3 batch tamamlanmıştı).
- Resume koşusu: 36 ok / 7 başarısız (181/214 chunk) — `batch_extract rc=2` (hata sayacı görünür kıldı). Retry 1 (7 batch, 3 worker): 6 ok / 1 başarısız → 28/33. Retry 2 (`--batch-size 1`, 5 tekli batch): **5/5 ok → todo=0**. Hata türleri: `hata:None` (LLM boş yanıt), `json:JSONDecodeError`, `eksik-chunk`.
- Ders (1. dalgayla aynı): başarısız batch'ler stokastik; resume + küçük batch boyu ile %100 kapsama.

## Naval OCR girişimi (kısmi içerik — kapanmadı, belgelendi)
- `aerodynamics-for-naval-aviators.pdf` (420 s., Google Books taraması): **pypdf metin katmanı 0** (ilk 12 örnek sayfada 0 kar). Mevcut md 57 KB / 28 sayfa işaretli kısmi içerik (2026-12-21 onarımından) korunuyor.
- OCR ile yeniden dönüştürme 3 kez denendi: (1) 2026-12-21 akşam — sunucu yeniden başlatması kesti; (2) 2026-12-22 ~10:02–10:22 — sistem RAM'i %92 doluyken (boş 2,35 GB) süreç exit 1 ile öldü (WS 7,2 GB); (3) 10:35–10:50 — eski KOVAN kapatılıp boş RAM 13 GB'a çıkmasına rağmen ~13 dk sonra yine exit 1 (WS ~7-9 GB, VRAM ~11,9 GB sınırında). Marker CLI `--page_range 5-8` testi: 4 sayfa 540 sn (≈500 sn model yükleme → dilimleme pratik değil; çıktı kalitesi iyi: 15 KB).
- Sonuç: naval için OCR yolu bu makinede kapatıldı; **`marker_runner.py`'ye OCR RAM koruması** eklendi (`ocr_ram_gerekli_gb = 1.5 + 0.018×sayfa`; boş RAM yetersizse OCR atlanır, log'a `ram-yetersiz` yazılır; `KOVAN_MARKER_RAM_GUARD=0` ile kapatılır; `tests/test_marker_ram.py` 6 test). Ayrıntı: `docs/ram_analizi.md` §5.
- Gelecek çözüm: taranmış dev PDF'ler için tek süreçte sayfa-aralığı döngüsü (marker Python API) veya daha hafif OCR aracı; bu kitap 72 kitabın 1'i (içerik kısmi).

## Yeni kitapların vektör chunk dağılımı

| Kitap | Chunk |
|---|---:|
| nasa-l1-adaptive-rohrs-counterexample-flight-2010 | 32 |
| nasa-tm-2007-autonomous-soaring-uav-guidance-control | 27 |
| nasa-sliding-mode-reconfigurable-flight-control-2002 | 26 |
| arxiv-1606-05830-slam-survey-robust-perception | 25 |
| nasa-ingenuity-inflight-system-identification-2025 | 23 |
| arxiv-1708-03852-vins-mono-visual-inertial-estimator | 17 |
| nasa-low-reynolds-airfoil-mars-helicopter-rotor-2018 | 17 |
| nasa-robust-direction-preserving-control-allocation-2026 | 17 |
| nasa-tm-2015-ins-gps-integration-tutorial | 17 |
| nasa-adaptive-control-allocation-actuator-failures-2010 | 15 |
| nasa-tm-107689-hypersonic-hinf-mu-synthesis-1992 | 10 |
| nasa-utm-flight-test-multiple-bvlos-operations-2017 | 10 |
| **Toplam yeni** | **236** |

## Doğrulama (kanıt)

```
space_explore.py D:\kovan\spaces\aero-control overview
sayılar: 72 kitap · 23.616 chunk · 116.171 varlık · 87.283 ilişki · 113.588 kart
metin   cleaned/<kitap>/<kitap>.md   (72/72 kitapta sayfa işareti <!-- s.N -->)
cards   index/fact_cards/cards.*     (113.588 kart; sayfa önerileri cards.pages.tsv)
ham     sources/raw/*.pdf            (69 PDF)
```
- `python -m unittest discover -s tests` → **183 test OK**
- Kaynak listesi/lisanslar: `docs/korpus_genisletme_2.md`

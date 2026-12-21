# Korpus Öğütme Raporu — 14 yeni PDF, 46 → 60 kitap (2026-12-21 akşam)

**Space:** `D:\kovan\spaces\aero-control` · **Motor:** `kovan_grind.py` (gerçek öğütücü) + resume/retry'lar
**Kaynak listesi:** `docs/korpus_genisletme.md` (14 PDF / 1.235 sayfa / 50,4 MB — Stepniewski & Keys NASA CR-3082/3083 + 6 NASA NTRS + 6 arXiv; hepsi açık erişimli)

## Öncesi / sonrası

| Katman | Önce (46 kitap) | Sonra (**60 kitap**) |
|---|---|---|
| Ham PDF (`sources/raw`) | 43 | **57** (+14) |
| Markdown (`cleaned`) | 46 (46/46 sayfa işaretli) | **60 (60/60 sayfa işaretli)** |
| Vektör (`_all`) | 22.298 chunk | **23.380 chunk** (+1.082; 12 kopya `_all`'dan düşüldü) |
| Graf (temiz) | 88.000 varlık / 65.873 ilişki | **113.682 varlık / 85.581 ilişki** |
| Graf (ham) | 113.423 varlık satırı | 147.757 varlık / 88.291 ilişki satırı |
| `edge_pages.tsv` | 65.873 kenar (%88,5 eşleşme) | **85.581 kenar (%88,9 eşleşme = 76.070)** |
| Fact-card | 86.171 (float16) | **111.122 (float16, 217 MB)** |
| `cards.pages.tsv` | 66.448 satır | **85.978 satır** (kartların %76,8'inde sayfa) |
| TOC (`toc.jsonl`) | 1.530 | **1.544** |
| `entity_index.tsv` | 85.823 satır | **110.650 satır** |
| Boyut | index 663,5 MB | index 740,8 MB · sources 1.780 MB · cleaned 54,3 MB · outputs 114,3 MB |

## Aşama aşama (gerçek koşu)

| Aşama | Süre | Sonuç |
|---|---:|---|
| **intake** | 8,4 sn | 14 dosya bulundu → 14/14 alındı (`sources/raw`), kopya 0, red 0, desteklenmeyen 0 |
| **verify** (`korpus_zemin`) | 2,1 sn | tüm PDF'ler açılabilir |
| **convert** (`marker_runner` + `metin_donustur`) | 55,5 sn | 14/14 PDF → md (marker **native** çıkarım — hepsinde metin katmanı vardı), 60 cleaned md |
| **vector** (`build_vector_index`) | 103,1 sn | 14 yeni kitap +1.094 chunk gömüldü; `_all` 60 kitap; **12 birebir kopya chunk** `_all`'da yeniden oluştu → ayrı temizlik (23.392 → 23.380) + `build_vector_index.py`'ye kalıcı dedupe eklendi |
| **graph** (`batch_extract`) | ~3 sa (kesintili) | 13.425 chunk'ın tamamı işlendi (aşağıya bak) |
| **norm** (`graf_norm`) | 9,7 sn | 113.682 temiz varlık / 85.581 temiz ilişki; bozuk satır atma: 534 varlık / 358 ilişki |
| **cards** (`build_fact_cards`) | 726 sn | 111.122 kart × 1024 **float16** (217 MB); NaN 0; jsonl = npy = 111.122 |
| **kanit_sayfa** | 20,6 sn | `edge_pages.tsv` 85.581 kenar; %88,9 sayfa eşleşmesi |
| **kart_sayfa** | 2,9 sn | `cards.pages.tsv` 85.978 satır (kart %76,8) |
| **pack** (`space_pack`) | 3,9 sn | manifest / space_map / toc 1.544 / entity_index 110.650 / SPACE_GUIDE |

## Graf çıkarımı: kesinti, hata sayacı ve retry'lar (dürüstlük notu)

1. **1. deneme (tur 2):** `batch_extract --workers 6`, 584 batch / 2.920 yeni chunk. Batch'ler ~100 sn sürdü; 3 saatlik kabuk zaman aşımına takılınca süreç ağacı kesildi (580/584 batch tamamlanmıştı). Bu sırada 4096'daki `ivme serve` bir kez çöktü (bun crash raporu) → `kovan_llm` **gateway keşfi** devreye girip 32344'e geçti; `batch_extract` kesintisiz devam etti. 4096 yeniden başlatıldı.
2. **2. deneme (tur 3, resume):** kalan **530 chunk / 106 batch** (workers 6). Çıktı: `batch_extract rc=2` — yeni hata sayacı sayesinde sessiz kalmadı; başarısız batch'lerin chunk'ları state'e yazılmadı. Norm/cards/pack yine de koştu; ancak `cards` kapısı "temel alındı (60 kitap)" diyerek **eski 46 kitaplık kartları atlamıştı** — bu bir kapı hatasıydı: `kovan_grind.py` kart kapısına "cleaned md `cards.npy`'den yeniyse kartlar bayat → yeniden üret" kontrolü eklendi (+ mevcut 2 kart kapısı testi geçiyor). Kartlar ayrıca elle yeniden üretildi.
3. **Retry'lar (resume):** her başarısız batch bir sonraki çağrıda yeniden denenir (LLM hatası stokastik):
   - retry1 (26 batch, 4 worker): 18 ok / 8 hata → 90/130 chunk
   - retry2 (8 batch, 2 worker): 5 ok / 3 hata → 25/40
   - retry3 (3 batch, 1 worker): 2 ok / 1 hata → 10/15
   - retry4 (1 batch): 0/5 — kalan 5 chunk `understanding-flight` **dizin/ek sayfaları**; LLM bu içerikte sürekli boş yanıt (`hata:None`) döndü
   - retry5 (`--batch-size 1`): **5/5 ok** → **todo = 0** (13.425/13.425 chunk, %100 kapsama)
   - Hata türleri: `hata:None` (LLM boş yanıt — en sık), `json:JSONDecodeError`, `hata:timeout`. Bu turun toplam `extract_metrics.csv` satırı 3.181 (tüm geçmiş); bu turda başarısız batch oranı ~%15-20, retry'larla %0'a indi.
4. **Ders:** (a) `batch_extract` rc=2 doğru çalıştı — eksik sessiz kalmadı; (b) büyük prompt'lu index/ek sayfalarında `--batch-size 1` kurtarıcı; (c) kart kapısı bayatlık kontrolü gerekliydi; (d) gateway keşfi canlıda bir çöküşü sorunsuz atlattı.

## Yeni kitapların chunk dağılımı (vektör)

| Kitap | Chunk |
|---|---:|
| stepniewski-rotary-wing-aerodynamics-vol1-1979 | 352 |
| keys-stepniewski-rotary-wing-aerodynamics-vol2-1979 | 210 |
| arxiv-2206-05596-neural-network-flight-control-systems | 163 |
| nasa-tp-navigation-filter-best-practices-2025 | 146 |
| nasa-tp-sr71-stability-control-estimation-2002 | 51 |
| arxiv-2108-08462-l1-adaptive-learn-to-fly | 32 |
| arxiv-2103-07820-uas-detect-and-avoid-control-allocation | 30 |
| arxiv-1910-03558-kalman-filter-derivation-tutorial | 24 |
| nasa-tm-2021-learn-to-fly-adaptive-flight-control | 15 |
| nasa-rotorcraft-flight-dynamics-controls-2014 | 15 |
| arxiv-2005-09858-quadrotor-control-survey | 14 |
| nasa-daidalus-detect-and-avoid-uas-2015 | 12 |
| nasa-lpv-gain-scheduling-control-2002 | 10 |
| arxiv-2011-11104-mpc-micro-aerial-vehicles-survey | 8 |
| **Toplam yeni** | **1.082** (birleşik `_all`: 23.380) |

## Yedekler / geri alma

- `_all` dedupe öncesi: `Temp\ivmex\veri_yedek_2026-12-21\all_dedupe\` (`_all.npy`, `_all.meta.jsonl`)
- Kartlar (A1): `Temp\ivmex\veri_yedek_2026-12-21\cards_v2\` (eski 86.171'lik kartlar; yeni kartlar bu iş paketiyle üretildi)
- Soru seti: `Temp\ivmex\veri_yedek_2026-12-21\questions_once.yaml`

## Doğrulama (kanıt)

```
space_explore.py D:\kovan\spaces\aero-control overview
sayılar: 60 kitap · 23.380 chunk · 113.682 varlık · 85.581 ilişki · 111.122 kart
metin   cleaned/<kitap>/<kitap>.md   (60/60 kitapta sayfa işareti <!-- s.N -->)
cards   index/fact_cards/cards.*     (111.122 kart; sayfa önerileri cards.pages.tsv)
ham     sources/raw/*.pdf            (57 PDF)
```
- `python -m unittest discover -s tests` → **156 test OK**
- Ayrıntılı yeni kitap listesi ve lisanslar: `docs/korpus_genisletme.md`

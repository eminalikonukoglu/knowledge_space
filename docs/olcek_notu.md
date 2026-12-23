# KOVAN — Ölçek Benchmark Notu (aero-control, 2026-12-21 akşam)

Amaç: "1.000 doküman ≈ 500.000 chunk" projeksiyonunda mevcut brute-force numpy aramanın sınırlarını ölçmek ve LanceDB/ANN seçeneğini sayıyla göstermek. GPU/model/LLM çağrısı yapılmadı; yalnız numpy + LanceDB (0.24.3) + pyarrow (22.0.0).

- Script: `scripts\olcek_bench.py <space> [--out rapor.md] [--json-out sonuc.json] [--lance-dir DIZIN] [--chunk-rows 4096] [--queries 5] [--topk 24] [--skip-lance] [--skip-ann]`
- Kanonik koşu: 2026-12-21 17:49:30, `D:\kovan\spaces\aero-control`, numpy 2.4.6 · Python 3.11.18 · 28 mantıksal CPU · toplam süre **37,8 sn** (tekrar koşulabilir; LanceDB yalnız `%TEMP%\ivmex\olcek_lance` altına yazar, space'e yazmaz; süre 10–40 sn arası değişebilir).
- Komut (runtime kökünden): `D:/kovan/.venv/Scripts/python.exe scripts/olcek_bench.py D:\kovan\spaces\aero-control --out rapor.md`
- Sorgular: `_all.npy` satırlarından `seed=42` ile seçilmiş **5 gerçek chunk vektörü** (satır 1989, 9655, 9785, 14594, 17255); top-24; tüm yollarda aynı 5 sorgu; ilk çağrı ısınma turu (ölçülmez).
- Vektörler birim normlu (min=max=1.0000) → iç çarpım sıralaması = cosine = L2 sıralaması.

> Not: Kanonik koşuda `index\fact_cards\cards.npy` **float16** olarak ölçüldü (86.171 × 1024, 168,3 MB). A1 ajanı kartları float16'ya çevirmişti; benchmark dtype'ı dosyadan okur, float32 olsaydı aynı script float32 ölçerdi (o durumda boyut/RAM 2×, matmul float32 hızında olurdu — aşağıda karşılaştırma var). Koşular arasında süreler ±%10–30 oynayabilir (BLAS/CPU yükü, önbellek); LanceDB IVF_PQ indeks kurulumu 7–31 sn arasında gözlendi.

## 1. Katman tablosu (ölçülen)

| Katman | Boyut (dosya / RAM) | dtype | Tam yükleme RAM (RSS tepe) | (a) Brute-force tam yükleme (ort / medyan) | (b) mmap + chunk (ort / medyan) | (b) mmap uygulama tamponu / RSS tepe | (d) LanceDB düz (ort / medyan · Recall@24) | (d) LanceDB IVF_PQ + refine (ort · Recall@24) |
|---|---|---|---|---|---|---|---|---|
| `index\vector\_all.npy` (22.298 × 1024) | 87,1 MB / 87,1 MB | float32 | 125,2 MB süreç RSS (taban 37,6 MB; `np.load` 27,0 ms) | **3,5 ms / 3,5 ms** | **3,3 ms / 3,2 ms** | 16,1 MB (chunk 4096 satır = 16,0 MB + skor vektörü 0,09 MB) / RSS tepe 125,2 MB* | **61,1 ms / 61,9 ms · %100** | nprobes=16, refine=5: **9,8 ms · %100**; nprobes=64, refine=20: 14,4 ms · %100 |
| `index\fact_cards\cards.npy` (86.171 × 1024) | 168,3 MB / 168,3 MB | **float16** (dosyadan) | 206,4 MB süreç RSS (taban 38,1 MB; `np.load` 57,3 ms) | **166,4 ms / 164,3 ms** (native float16) | — | — | — | — |
| `cards.npy` float32 dökümüyle (karşılaştırma) | 336,6 MB olurdu (2×) | float16→float32 | döküm 95 ms bir kez (+168 MB geçici) | **13,7 ms / sorgu** (top-24 örtüşmesi %99) | — | — | — | — |
| LanceDB tablosu `chunks` (22.298 satır: idx, vector, book, p0, p1) | disk 87,4 MB (tablo) → 90,5 MB (IVF_PQ indeksli) | float32 (vektör) | — | — | — | — | `create_table` 2,14 sn; düz tarama 61,1 ms | indeks kurulumu 31,2 sn (bu koşuda), nprobes=1/4/16/64: 12,6 / 12,4 / 13,5 / 11,0 ms · Recall %55 / %62 / %63 / %63 |

\* mmap'te uygulamanın kendi tahsisi 16,1 MB tampondur; RSS çalışma kümesi dokunulan mmap dosya sayfalarını da içerdiği için dosya boyutuna yakın görünür (OS sayfa önbelleği; ölçülen tepe 125,2 MB). mmap top-24 sonuçları tam yükleme ile **5/5 sorguda birebir aynı**.

### LanceDB IVF_PQ nprobes / refine ayrıntısı (22.298 satır, 5 sorgu ortalaması)

| Ayar | Süre (ort / medyan) | Recall@24 |
|---|---|---|
| Düz (indeks yok) | 61,1 / 61,9 ms | %100 |
| IVF_PQ · nprobes=1 | 12,6 / 12,4 ms | %55 |
| IVF_PQ · nprobes=4 | 12,4 / 12,3 ms | %62 |
| IVF_PQ · nprobes=16 | 13,5 / 13,2 ms | %63 |
| IVF_PQ · nprobes=64 | 11,0 / 11,0 ms | %63 |
| IVF_PQ · nprobes=16, refine=5 | **9,8 / 9,8 ms** | **%100** |
| IVF_PQ · nprobes=64, refine=5 | 10,6 / 10,5 ms | %100 |
| IVF_PQ · nprobes=64, refine=20 | 14,4 / 14,3 ms | %100 |

Yorum: 22k satırda IVF-PQ tek başına (refine'sız) PQ sıkıştırma hatası yüzünden Recall@24'ü ~%63'te bırakıyor; `refine_factor=5` tam vektörle yeniden sıralama yaparak %100'e çıkarıyor ve süre ~10 ms. Bu ölçekte **numpy tam yükleme brute-force (3,5 ms) LanceDB düz taramadan (61 ms) ve indeksli aramadan (10 ms) hâlâ daha hızlıdır**; çünkü veri RAM'e sığıyor ve numpy 28 çekirdekli BLAS kullanıyor. LanceDB'nin avantajı ölçekte (RAM'e sığmayan veri, disk/ANN, filtreli id sorguları) ortaya çıkar.

## 2. 1.000 doküman ≈ 500.000 satır projeksiyonu (lineer ekstrapolasyon, ×22,42)

Ölçek: 500.000 / 22.298 = **22,42×**. Kartların chunk'larla doğru orantılı büyüdüğü varsayıldı (86.171 kart → ~1.932.258 kart).

| Metrik | Bugün (ölçülen) | 500.000 satır projeksiyonu | Kat |
|---|---|---|---|
| `_all.npy` dosya boyutu | 87,1 MB | **1,9 GB** | 22,4× |
| Tam yükleme RAM (`_all.npy`) | 87,1 MB | **1,9 GB** | 22,4× |
| (a) brute-force sorgu (ort.) | 3,5 ms | **78 ms** | 22,4× |
| (b) mmap+chunk sorgu (ort.) | 3,3 ms | **74 ms** | 22,4× |
| (b) mmap uygulama tamponu | 16,1 MB (+ sayfa önbelleği) | **~16 MB (sabit)** | 1× |
| `cards.npy` dosya boyutu (**float16**) | 168,3 MB | **3,7 GB** | 22,4× |
| `cards.npy` tam yükleme RAM (float16) | 168,3 MB | **3,7 GB** | 22,4× |
| (c) cards brute-force (native float16) | 166,4 ms | **3.732 ms** | 22,4× |
| (c) cards float32 dökümüyle sorgu | 13,7 ms (+ döküm 95 ms bir kez) | **306 ms** (+ döküm ~2,1 sn bir kez) | 22,4× |
| `_all` + `cards` birlikte tam yükleme RAM | 255,4 MB | **~5,6 GB** | 22,4× |
| (d) LanceDB düz sorgu (ort.) | 61,1 ms | ~1.369 ms (lineer varsayım) | 22,4× |
| (d) LanceDB IVF_PQ + refine (nprobes=16, refine=5) | 9,8 ms · Recall %100 | ölçülmedi (ANN alt-lineer; 500k'da gerçek ölçüm gerekir) | — |
| (d) LanceDB disk (tablo + indeks) | 90,5 MB | ~2,0 GB (lineer varsayım) | 22,4× |

### Eşikler (bu makinede ölçülen hızlardan türetildi)

| Eşik | Değer | Hesap |
|---|---|---|
| Tam yükleme brute-force 100 ms/sorgu | **≈ 639.000 satır** | 100 ms ÷ (3,5 ms / 22.298) |
| Tam yükleme brute-force 250 ms/sorgu | **≈ 1.598.000 satır** | 250 ms ÷ aynı satır başına süre |
| `_all` + `cards` RAM 2 GB | **≈ 178.800 satır** | 2 GB ÷ (255,4 MB / 22.298) |
| `_all` + `cards` RAM 4 GB | **≈ 357.600 satır** | 4 GB ÷ aynı |
| Yalnız `_all.npy` RAM 2 GB | ≈ 524.288 satır | 2 GB ÷ 4 KB/satır |
| `cards.npy` float16 tek başına 500k | 3,7 GB (float32 olsaydı 7,4 GB) | 22,42 × 168,3 MB |

## 3. Net öneri

1. **Şu anki ölçek (22.298 chunk / 86.171 kart):** numpy tam yükleme brute-force **fazlasıyla yeterli** — `_all` taraması sorgu başına ~3,5 ms, 87 MB RAM; `cards` (float16) 168 MB RAM, native float16 matmul 166 ms/sorgu (float32 dökümle 14 ms/sorgu). GPU/model gerekmez. Bu ölçekte LanceDB'ye geçmek için hız gerekçesi yok (düz LanceDB 61 ms, IVF-PQ+refine ~10 ms; numpy 3,5 ms).
2. **Ne zaman ANN/LanceDB'ye geçilmeli:** Tam yükleme brute-force'un **RAM eşiği ≈ 180k satır (2 GB)** ve **gecikme eşiği ≈ 640k satır (100 ms/sorgu)**. Pratik kural: **~150.000–200.000 satırı geçince** (veya bellek bütçesi 2 GB'ın altındaysa) ya (i) **mmap + chunk'lı dot** (uygulama tamponu ~16 MB; sorgu süresi ~aynı, sayfa önbelleği/disk I/O'ya bağlı) ya da (ii) **LanceDB IVF_PQ + refine_factor** (disk tabanlı, RAM'den bağımsız; 22k'da 9,8 ms ve Recall@24 %100; `refine_factor=5` şart, yoksa recall ~%63). 500.000 satır projeksiyonunda: `_all` 1,9 GB + `cards` float16 3,7 GB → toplam ~5,6 GB RAM; brute-force `_all` ~78 ms/sorgu. Bu noktada **LanceDB/ANN (veya en azından mmap+chunk)** önerilir; 500k'da ANN parametreleri (nprobes/refine) gerçek veriyle yeniden kalibre edilmelidir.
3. **`cards.npy` float16 kazancı:** float16 dosya/RAM'i yarıya indirir (168,3 MB ↔ 336,6 MB bugün; 500k'da 3,7 GB ↔ 7,4 GB). **Diskte ve bellekte float16 kalmalı.** Ancak CPU'da numpy float16 matmul BLAS float32 yolunu kullanmadığı için yavaş (166 ms/sorgu); float32'ye döküp aramak 12× hızlı (döküm 95 ms bir kez + 13,7 ms/sorgu; top-24 örtüşmesi %99). CPU brute-force kart araması yapılacaksa yükleme sonrası float32'ye dökülmeli (RAM'de geçici 2×) ya da kartlar chunk'lı float32'ye çevrilerek taranmalı; GPU'lu `ask_kovan` yolu zaten float32'ye cast ederek hesaplıyorsa ek maliyet yoktur.
4. **500k'ya geçiş planı:** (a) `_all.npy` için LanceDB IVF_PQ indeksi + `refine_factor` (recall'ı %100'e çıkarmak için) veya mmap+chunk; (b) `cards.npy` float16 üretime devam + arama yolunda float32 cast/chunk; (c) eşikler bu makineye özgüdür — hedef donanımda `olcek_bench.py` yeniden koşulmalıdır.

## 4. Sınırlar

- **Ölçüm ortamı:** 28 mantıksal çekirdekli CPU, numpy 2.4.6 (çok çekirdekli BLAS). Daha az çekirdekli makinede numpy süreleri uzayabilir; LanceDB düz taraması ~61 ms (tek/az çekirdek) daha az etkilenir. Süreler soğuk başlangıç değildir (ısınma turu yapılır), koşular arası ±%10–30 oynama gözlendi.
- **mmap RAM ölçümü:** Windows'ta dokunulan mmap sayfaları süreç çalışma kümesine (RSS) yansır; bu nedenle RSS tepe ~dosya boyutu kadar görünür. Gerçek kazanç, tam kopya (`np.load`) yerine yalnız ~16 MB chunk tamponu + skor vektörü tahsis edilmesidir; mmap sayfaları dosya destekli (page cache) olup OS baskısı altında tahliye edilebilir. mmap ölçümü sayfa önbelleği sıcakken yapıldı; soğuk diskte I/O maliyeti eklenir.
- **Sorgu dağılımı:** Sorgular `_all.npy` satırlarından seçilmiş gerçek chunk embedding'leridir (model çağrısı yok); rastgele veya farklı dağılımlı sorgularda ANN Recall@24 değişebilir. 5 sorgu küçük bir örnektir; kesin recall için daha fazla sorgu gerekir.
- **LanceDB:** IVF_PQ parametreleri sabit (`num_partitions=√N≈149`, `num_sub_vectors=64`, PQ 8-bit, metric=cosine); farklı parametrelerle hız/recall değişir. İndeks kurulumu 7–31 sn arasında ölçüldü (sistem yüküne duyarlı). `table.search` süreleri Python `to_list()` dönüşümünü içerir (24 satır, ihmal edilebilir).
- **Kartlar:** `cards.npy` koşu anında **float16** idi (A1 dönüşümü sonrası; 86.171 × 1024). Kart sayısı `manifest.json`'daki 82.947'den farklı olabilir (kartlar başka bir ajan tarafından yeniden üretilmiş olabilir); script dosyayı olduğu gibi okur. Kartların chunk'larla doğru orantılı büyüdüğü varsayımı projeksiyonda ayrıca belirtilmiştir.
- **Projeksiyon:** 500k değerleri saf lineer ekstrapolasyondur (dosya, RAM, sorgu süresi, disk). Gerçek 500k'da BLAS ölçeklenmesi, disk I/O, indeks kurulum süresi ve ANN recall'ı farklı olabilir; ANN 500k'da ölçülmedi.
- **Yazma güvenliği:** Script space içine yazmaz; LanceDB dizini geçici dizin altındadır (`%TEMP%\ivmex\olcek_lance`) ve her koşuda yeniden yaratılır.

## 5. 6. tur güncellemesi (2026-12-22) — tam metin meta sonrası güncel boyutlar

P0-1 (`t[:500]` kaldırıldı) ve 5. tur verisi (18 PDF + naval OCR) sonrası gerçek boyutlar (`aero-control`, 90 eser):

| Dosya | Önce (72 kitap) | Şimdi (90 eser) |
|---|---|---|
| `index/vector/_all.npy` (float32 1024d) | 87,1 MB (22.298) → 94,6 MB (24.216 satır, v1) | **218,9 MB** (56.050 satır, **chunk v2**) |
| `index/vector/_all.meta.jsonl` | 13,5 MB (metin 500 kar) | **57,0 MB** (tam metin; medyan 1.134 kar, chunk v2) |
| `index/fact_cards/cards.npy` (float16) | 221,9 MB (113.588 kart) | **229,7 MB** (117.631 kart) |
| `index/fact_cards/cards.jsonl` | 55,1 MB | **57,4 MB** |
| `cleaned/` | 52,0 MB | **56,6 MB** (90 eser) |

Tam metin meta dosya boyutunu ~4× büyüttü (13,5 → 57,0 MB); chunk v2 (≤1200 kar) ile satır sayısı 56.050'e, `_all.npy` 218,9 MB'a çıktı (150–200k satır eşiğinin ~%28–37'si; hâlâ numpy brute-force sınırları içinde, eşik aşıldığında yukarıdaki mmap/LanceDB önerileri geçerli). `search` (BM25 tam tarama) chunk v2'de 12,2 sn'ye çıkmıştı → **§5.1 FTS5 indeksi** ile 0,30 sn (CLI; in-process 0,009 sn).

### 5.1 Lexical arama — SQLite FTS5 (`index/lexical.sqlite`, 23 Aralık 2026)

Chunk v2 (56.050 chunk, `_all.meta.jsonl` 59,8 MB tam metin) sonrası `space_explore search` her çağrıda 57 MB'ı JSON parse
edip tokenize ettiğinden "phugoid mode" ~12,2 sn sürüyordu. Çözüm: stdlib `sqlite3` + FTS5 ile `index/lexical.sqlite`
(`scripts/lexical_indeks.py`; contentless `chunks_fts`, `unicode61`; `chunks` tablosunda tam metin + `kind/loc/dl`;
`space_explore.tokens` aynı tokenizer; `space_pack` meta imzası değişince tazeler; db yoksa eski BM25 fallback).

| Ölçüm (geçici kopya, 56.050 chunk) | Değer |
|---|---:|
| `lexical_indeks.kur` süresi | **~15,2 sn** |
| `index/lexical.sqlite` boyutu | **~89,6 MB** (tam metin `chunks.text` + FTS dizini) |
| FTS5 `ara("phugoid mode")` (3 koşu ort.) | **~0,003 sn** (0,002–0,003 sn) |
| in-process `space_explore search` (FTS5) | **~0,009 sn** |
| eski fallback aynı sorgu | **~12,2 sn** |
| doğruluk | N=56.050, df `phugoid 287 / mode 1.381`, 1.500 eşleşme, ilk 3 sonuç (kitap/sayfa) birebir aynı |

Ölçek: 56k chunk'ta db ~90 MB (meta'nın ~1,5×'i); 100–200k chunk'ta ~160–320 MB beklenir, kurulum meta boyutuna doğrusal
(~15 sn → ~30–60 sn). Arama FTS5 ters indeksle sorgu terimlerinin posting listelerine indiğinden chunk sayısıyla neredeyse
sabit kalır (< 0,5 sn hedefi). `space_pack` süresine tazeleme yalnız meta değiştiğinde eklenir (~15 sn); değişmediyse 0.
Skor ölçeği FTS5 `bm25()`'in negatifidir (dışa `-bm25`, pozitif = iyi); eski el yazımı BM25 sabitleriyle birebir aynı değil,
sıralama korunur.

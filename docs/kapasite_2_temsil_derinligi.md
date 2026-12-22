# KOVAN 2.0 — Kapasite Analizi 2/5: Temsil Derinliği ve Bilgi Kaybı ("her zerresine kadar" denetimi)

**Tarih:** 2026-12-22 öğleden sonra · **Ajan:** 2/5 · **Kapsam:** `knowledge_space/runtime` (git HEAD `9bb9144`) + space `D:\kovan\spaces\aero-control` (anlık görüntü)
**Tür:** SALT OKUNUR ölçüm + deney. Kaynak kodu/space verisi değiştirilmedi; GPU/model/LLM yüklü çağrılmadı (tokenizer bile yüklenmedi — 512-token etkisi tahmin olarak işaretlendi). Tüm ölçüm çıktıları `C:\Users\108097\AppData\Local\Temp\ivmex\k5_2\` altındadır (dosya adları §7'de).

**Kullanıcı sorusu:** *"KOVAN sistemi şu an her çeşit kodu, repoyu, dosyayı, Excel'i, PowerPoint'i her zerresine kadar işleyip uzayını genişletebiliyor mu? Tüm eksiklerini, hatalarını, açıklarını bulsunlar."*

**Bu raporun tek cümlelik cevabı:** **Hayır.** Uzay "her zerresine kadar" temsil etmiyor: metnin en zengin katmanı `cleaned/*.md` (52,57 M kar) olsa da, **arama + sayfa okuma + reranker + LLM cevabı yalnız chunk başına ilk 500 karakteri görüyor** — bu, hizalanmış 68 kitapta tam chunk metninin **%76,6'sının** hiçbir soru-cevap/gezinme yolundan görünmemesi demek. Üstüne: 5 "native" kitap aslında bozuk OCR metin katmanıyla dolu (%7,7 metin), 67/72 kitapta içindekiler yok, grafa ham metnin yalnız ~%18,7'si tekil kanıt olarak giriyor, yeni OCR'lanan naval (936 KB) hiçbir vektör/graf/kart/toc katmanında yok ve intake yalnız `.pdf/.txt/.md/.docx` kabul ediyor (Excel, PowerPoint, kod, repo, zip, görsel, HTML/JSON/CSV yok).

---

## 0. Bulgu özeti (önem sıralı)

| # | Önem | Bulgu | Kanıt (özet) |
|---|---|---|---|
| K1 | **Kritik** | **`text[:500]` kırpması:** `_all.meta.jsonl`'a chunk'ın yalnız ilk 500 karakteri yazılıyor; `space_explore search` (BM25), `space_explore read`, `ask_kovan.retrieve` reranker'ı ve LLM cevap bağlamı bu 500 karakteri kullanıyor | `build_vector_index.py:93`; 23.616 satırın **23.458'i (%99,3) tam 500'de kesik**, max 500. Hizalanmış 68 kitap: tam chunk **47.031.340** kar ↔ meta **10.997.003** kar = **%23,4 korunuyor, %76,6 kayıp**; chunk'ların **%99,4'ü** >500 kar (medyan 2.021) |
| K2 | **Kritik** | **`read <kitap> <sayfa>` "sayfanın tam metni" değil:** meta'daki 500-kar kırpığını döndürür; `--max-tokens` artırmak çare değil. Çok sayfalı chunk'ta sonraki sayfa istenir­se önceki sayfanın ilk 500 karakteri gelir | Deney: `read flight-dynamics-principles 185` → 500 kar, cümle ortasında bitiyor ("The reduction in gain is a"); `--max-tokens 4000` aynı 500 kar. `read fundamentals-of-aerodynamics 19` → s.18 içindekiler (19'un metni chunk'ta 2.068. karakterde). 71 kitapta 26.616 sayfanın **%9,8'inde** (2.606) istenen sayfanın metni hiç gelmiyor; toplam sayfa metninin yalnız **%23,0'ı** read ile görülebilir. `SPACE_GUIDE.md:35,53` ve `docs/space_paketi.md:126` "tam metin" diyor |
| K3 | **Kritik** | **Embedding de tam chunk'ı görmüyor:** `model.max_seq_length = 512`; chunk'ların medyanı 349 kelime, p90'ı 522 kelime, %11,1'i >512 kelime. 512 token ≈ 1.790–2.300 kar tahminiyle chunk'ların ~%33–62'si sınırı aşıyor; `_all.npy` vektörü metnin ~%80–88'ini temsil ediyor (tahmin) | `build_vector_index.py:67,87-89`; `ask_kovan.py:34,45`; ölçüm §2.7. Tek sayfa >2400 kar bölünmediği için 7.278 chunk >2400 kar, en büyüğü **96.038 kar** (tek vektör = ilk 512 token) |
| K4 | **Kritik** | **Revizyon körlüğü / bayat katmanlar:** `build_vector_index` kitap `.npy`+`.meta.jsonl` varsa md değişse bile **atlıyor**; `batch_extract` değişen md için yeni hash'leri ekliyor ama eski satırları silmiyor; `stage_cards` yalnız **yeni kitap** eklenince tetikleniyor. Sonuç: 12:19'da yazılan yeni naval md (936.562 kar, 420 s.) katmanların hiçbirinde yok | Naval: meta **21 eski satır** (eski 57 KB md'den; yeni md 362 chunk / 929.593 kar eder = **%1,1** oran); `_all.meta` 10:58, graph 10:47, toc/manifest 11:12 ↔ naval md 12:19. `build_vector_index.py:78`, `kovan_grind.py:718-769`, `batch_extract.py:199-200` |
| K5 | **Kritik** | **Native OCR kalite kapısı yalnız karakter/sayfa sayıyor:** `native_quality >= 600` kontrolü bozuk OCR metin katmanını "native" sayıyor. **5 taranmış kitap** (4,06 M kar = %7,7; 1.833 chunk; 5.824 kenar) bozuk OCR metniyle indekste | `marker_runner.py:94-100,174`. Edge match: aircraft-flight-dynamics-and-control **%32,6**, adaptive-control **%65,1**, nonlinear-systems **%66,0**, optimal-state-estimation **%77,8**, aeroelasticity **%79,5** ↔ diğer 58 native kitap ≥%81,2 (synthesis-of-subsonic %79,6 ama metni temiz: LLM kanıt kısaltması). md örneği: *"PREsaples OF AEROELASTICnY… vanablc… a prion"*
| O1 | Orta | **Graf ham metnin küçük bir kısmını tutuyor:** 87.283 kenarın tekil evidence'ı **9,81 M kar = md'nin %18,7'si**; `desc` medyan 60 kar LLM özeti (toplam 7,25 M kar); denklem/tablo/şekil yapısı yok (evidence'da LaTeX %0,06, `=`/Equation %16,6, tablo/şekil atfı %3,1) | `graph_edges_clean.jsonl`, `graph_entities_clean.jsonl`; `batch_extract.py:35-47` (desc "kısa", evidence "kaynak cümle") |
| O2 | Orta | **Kanıt→sayfa %89,0; kanıt→kart kesimi:** 9.575 kenar (%11,0) md'de eşleşmiyor → sayfasız. Kartlarda evidence **110 kar'da** (48.897 kenar = %56,0 >110 kar) ve `desc` 260 kar'da ortada kesiliyor; kart metinleri sözcük ortasında biten alıntılarla dolu | `kanit_sayfa.py:36-38`, `build_fact_cards.py:45,85,95`; örnek kart: *"…bumps w; Kontrol yüzeyi sapması —[DENETLENİR]→ …control surfaces deflections and bumps w"* |
| O3 | Orta | **Graf/kart yetimliği:** 113.114 tekil adın **19.052'si (%16,8)** ilişkisiz (derece 0); 113.588 kartın **19.187'si (%16,9)** `deg==0`; 26.377 kart (%23,2) sayfa önersiz | `graph_edges_clean`, `cards.jsonl`, `cards.pages.tsv` (§3, §5) |
| O4 | Orta | **İçindekiler yok:** 72 kitabın **67'sinde** toc yalnız belge başlığı (`# slug`); 5 kitapta çok satır var, biri (naval, 32 satır) **eski Google Books `_meta.json`'undan bayat**, yeni md'nin 173 başlığından habersiz ("Usage guidelines", "About Google Book Search") | `index/toc.jsonl`, `space_explore.py:401-430`, `space_pack.py:303-348` |
| O5 | Orta | **`space_explore` sınırları:** `books` varsayılan 1200 token bütçesinde **56/72 kitapta kırpılıyor**; `card` yalnız **ad** içinde substring arar (kart metnindeki ifadeyi bulamaz: `card "uzun dönem boyunasal"` → 0); `card` top-3 / 1100 kar, `entity` 6 varlık + 10 ilişki / desc 160 + kanıt 110 kar | `space_explore.py:31,34-37,98-117,614,748-766`; canlı deneyler §5.4 |
| O6 | Orta | **Format sınırı:** intake yalnız `.pdf, .txt, .md, .docx`; Excel/PPT/kod/repo/HTML/JSON/CSV/zip/görsel/medya `inbox/_desteklenmeyen/`'e; **inbox alt klasörleri taranmaz** (repo klasörü sessizce yok sayılır); docx'te OMML denklemleri okunmaz (yalnız `w:t`) | `kovan_grind.py:42,418-425,589-594`; `metin_donustur.py:38,91-102`; §7 |
| O7 | Orta | **Native pypdf çıkarımının sınırları:** 68 native kitapta LaTeX 0 (2 kitapta 1'er `$$`), formüller düz metin/bozuk; 5 kitapta **2.530 `/H11xxx` Symbol-font artığı** (ω/φ → `/H1100230`); tablo yapısı düz metin; **görsel/şekil çıkarımı 0**; 31 kitapta 69.841 ligatür (arama `casefold` ile tolere ediyor — denendi, sorun değil) | §4; örnek: `R = V 2 0 g tan φ (2.24) /H11001…`; `marker_runner.py:142-149` |
| O8 | Orta | **Katmanlar farklı pencereler görüyor:** vektör 23.616 chunk (sayfa-hizalı, ≤2400 hedef; medyan 2.021 kar) ↔ graf **13.871 pencere** (4000/200 kar, sayfa sınırı yok, girdi 55,33 M kar = md'nin %105,2'si) ↔ reranker/LLM/read 500 kar ↔ kart 321 kar medyan özet | §1.1, §3.4 |
| O9 | Orta | **Büyüme maliyeti:** graf LLM ölçümü **12,6 sn/chunk** (tek işçi; başarılı batch medyanı 56,2 sn / 5 chunk) → 13.871 chunk ≈ **48 işçi-saat** (4 işçi ~12 sa, 12 işçi ~4 sa); kartlar tam yeniden üretim **764 sn** / 113.588 kart; graph geçmişi: 3.243 batch'in 369'u (%11,4) hatalı; OCR 420 s. ≈ 13–14 dk | `extract_metrics.csv`, `korpus_ogutme_2_2026-12-22.md`, `naval_ocr.md` |
| D1 | Düşük | `_all` tekilleştirmesi **ilk 500 karakter** üzerinden: 12 chunk düşmüş (CCS 9, atmos 1, missile 2). İncelendi: CCS'teki 9'un kuyruğu da aynı lisans metni → içerik kaybı yok; ama yöntem kırılgan (farklı kuyruklu chunk'lar sessizce düşebilir) | `build_vector_index.py:72,102-111`; §2.2 |
| D2 | Düşük | Tek sayfa >2400 kar bölünmüyor (7.278 chunk >2400; max 96.038 kar) → bir sayfa = bir vektör (ilk 512 token), tek chunk | §2.7 |
| D3 | Düşük | Naval yeniden paketlenirse eski `_meta.json` TOC'u (Google Books, s.1–39) yeni md'nin gerçek başlıklarıyla (s.1–420) karışır; ayrıca yeni md'nin `##` başlıkları TOC sayfalarında da geçiyor (s.8 "CHAPTER 2…" içindekiler satırı) | §5.3 |
| D4 | Düşük | Ontoloji dışı artık ilişki tipleri: 309 kenar (%0,35; `MODELLENIR` 149, `BELGELERS` 25…); 2 artık varlık tipi kaydı | §3.2 |

---

## 1. Anlık görüntü ve veri hattı: her katman metnin ne kadarını görüyor?

### 1.1 Katman katman temsil (ölçülen)

Space anlık görüntüsü: **72 kitap · 23.616 chunk · 116.171 varlık · 87.283 ilişki · 113.588 kart**; disk **2.788,4 MB** (sources 1.866,1 · cleaned 55,9 · index 749,7 · outputs 116,7); raw'da **87 PDF** (25.965 sayfa), cleaned'da **72 md** (52.572.316 kar). 3 kitap md-kökenli (ham PDF'i yok: `category-theory-for-the-sciences`, `countering-unmanned-aircraft-systems`, `linear-system-theory-rugh`); 18 PDF (40,6 MB / 277 sayfa) henüz cleaned'a dönüşmemiş.

| Katman / tüketici | Gördüğü metin | Kapsam (md'ye göre) | Nerede |
|---|---|---|---|
| `cleaned/<kitap>/<kitap>.md` | Tam metin + `<!-- s.N -->` işaretleri | **%100** · 52,57 M kar | disk |
| Graf çıkarımı (LLM) `batch_extract.chunk_file` | 4000 kar pencere + 200 kar örtüşme (sayfa sınırı yok) | **%100** (55,33 M kar = %105,2, örtüşme +%5,2) | `batch_extract.py:49-53` |
| Embedding `_all.npy` | Tam chunk + `"kitap \| "` öneki; **ama `max_seq_length=512` token** → kuyruk kesilir (tahmin: metnin ~%80–88'i) | ~%80–88 (tahmin) | `build_vector_index.py:67,87-89` |
| **`_all.meta.jsonl` → BM25 `search`** | **`t[:500]`** | **%22,6 (11,77 M kar / 52,09 M; hizalanmış 68 kitapta %23,4)** | `build_vector_index.py:93`, `space_explore.py:483,527` |
| **`space_explore read`** | Aynı `t[:500]` | **%23,0'ı sayfa metninden** (71 kitap; §2.6) | `space_explore.py:836` |
| **Reranker** (bge-reranker, `max_length=512`) | Aynı `t[:500]` | %22,6 | `ask_kovan.py:34,57` |
| **LLM cevap bağlamı** `[K1..K5]` | Aynı `t[:500]` × top-5 | en fazla ~2.500 kar (md'nin %0,005'i; her chunk'ın ilk %23'ü) | `ask_kovan.py:124` |
| Kartlar `cards.jsonl` | Graf türevi özet: 2 desc (≤260 kar) + ≤5 ilişki (kanıt ≤110 kar) + kaynak kitaplar | 113.588 kart · medyan 321 kar · toplam 40,37 M kar (türev) | `build_fact_cards.py:45,85,95` |
| `entity_index.tsv` | 113.114 tekil ad; `desc` 90 kar | %10,3'ü 90'da `…` ile kırpık | `space_pack.py:878` |
| `toc.jsonl` | 1.556 satır; 67/72 kitapta 1 satır | bölüm başlığı 4/72 kitapta işlevsel | §5.3 |

> Not: Hizalanmış 68 kitap = 4 uyumsuz kitap hariç (naval: meta 21 ↔ yeni md 362; atmos: 387↔388, CCS: 595↔604, missile: 564↔566 — son 12'si `_all`'dan düşürülen kopyalar). Aksi belirtilmedikçe oranlar 68 kitap / 22.049 chunk / 47,03 M kar üzerindendir. 72 kitabın tamamında (yeni naval dahil) tam chunk 52,09 M kar ↔ meta 11,77 M kar = %22,6.

### 1.2 Anlık geçiş durumu (neden "şu an" tam temsil yok)

| Katman | mtime | naval yeni md'ye göre |
|---|---|---|
| `cleaned/aerodynamics-for-naval-aviators/...md` (yeni OCR) | 12:19:19 · 922 KB | — |
| `index/vector/_all.meta.jsonl` + `_all.npy` | 10:58:14 | **81 dk eski** (naval: 21 satır, eski kısmi md) |
| `outputs/logs/graph_*_clean.jsonl` | 10:47:43 | **92 dk eski** (naval: 222 varlık / 125 ilişki) |
| `index/toc.jsonl`, `manifest.json`, `entity_index.tsv`, `space_map.json` | 11:12:50 | **66 dk eski** (naval TOC 32 satır, eski Google Books) |
| `index/fact_cards/cards.jsonl` | 10:59:49 | 79 dk eski (naval kartları eski graf türevi) |
| `index/vector/naval.npy` / `.meta.jsonl` | 2026-12-21 15:17 | eski kısmi md |
| `sources/raw` | 18 yeni PDF, 11:54 intake | cleaned'a dönüşmemiş (grind tur 5 yalnız intake+verify koşmuş: `grind_status.json`) |

Naval: yeni md 936.562 kar, 420 sayfa işareti, 362 vektör chunk'ı / 247 graf penceresi eder; indekste **21 eski satır = 10.035 kar** var (yeni md'nin **%1,1'i**; yeni chunk'ların hiçbirinin ilk 500'ü eski 21 satırla eşleşmiyor: 0/362). `extract_state.json`: 14.937 kayıt = 13.624 mevcut md chunk'ıyla eşleşen + 1.313 bayat hash (önceki/onarılmış md sürümlerinden); ayrıca mevcut 13.871 chunk'ın **247'si state'te yok = işlenmemiş (tamamı yeni naval)**. Manifest hâlâ "69 PDF / raw 69 PDF" diyor (gerçek 87).

---

## 2. KRİTİK — `text[:500]` kırpması: zincir, ölçüm, deney, etki

### 2.1 Kod yolu (tek satır, dört tüketici)

- `build_vector_index.py:22` `MAX_CHARS = 2400`; `chunk_book` (`:24-59`) md'yi `<!-- s.N -->` işaretleriyle **sayfa sınırlı** biriktirir: sayfalar toplamı 2400'ü aşınca yeni chunk; **tek sayfa 2400'ü aşarsa bölünmez** (o sayfa tek chunk olur). Örtüşme yok.
- `:87-89` embedding'e giden metin **tam chunk**: `texts = [f"{d.name} | {t}" ...]`, `model.max_seq_length = 512` (`:67`).
- `:91-94` **meta'ya yazılan:** `{"book": b, "p0": a, "p1": z, "text": t[:500]}`.
- Tüketiciler hep bu 500 karakteri okur:
  - `ask_kovan.py:52-57` meta'yı okur; `pairs = [(q, meta[i]["text"]) for i in top]` → **reranker'a 500 kar**; `:60-61` top-k olarak yine meta döner.
  - `ask_kovan.py:122-124` LLM prompt'una `f"[K{i}] ({src}) {mt['text']}"` → **LLM'e 500 kar**.
  - `space_explore.py:123-128,473-493` `search` yalnız `_all.meta.jsonl` satırlarının `text`'ini tokenize eder; `:527` bağlam penceresi de aynı 500 karın içinden kesilir.
  - `space_explore.py:834-836` `read <kitap> <sayfa>` eşleşen chunk'ın `r["text"]`'ini basar → **500 kar**.
- `build_vector_index.py:120-146` altın-soru raporu `retrieval_full.md` yalnız **embedding** benzerliğiyle ölçer (reranker/LLM yolu değil) → rapor iyi görünse bile cevap hattı aynı metni görmez.
- `hybrid_ask.py:208-226`: en iyi rerank skoru (`rr`) eşiğin (varsayılan 0,15; `esik_kalibrasyon.json` varsa ondan) altındaysa LightRAG fallback/RED. Yani **kırpık başlığa göre** verilen rerank kararı, cevabın tail'de olduğu sorularda yanlışlıkla fallback/RED'e düşürebilir.

### 2.2 Ölçüm — meta vs tam chunk

`_all.meta.jsonl` (23.616 satır, 72 kitap):

| Ölçüt | Değer |
|---|---|
| `text` uzunluk min / p25 / medyan / ort / p75 / p99 / max | 1 / 500 / 500 / 498,5 / 500 / 500 / **500** |
| `== 500` | **23.458 (%99,3)** |
| `< 500` | 158 (%0,7 — kısa/boş sayfa chunk'ları) |
| `> 500` | **0** |
| meta toplam karakter | 11.771.826 |

`chunk_book` ile cleaned md'lerden yeniden kurulan tam chunk'lar (72 kitap): **23.969 chunk · 52.088.962 kar**; meta 11.771.826 → **kayıp 40.317.136 kar (%77,4)**. (Uyumsuzluk: yeni naval 362↔21, atmos 388↔387, CCS 604↔595, missile 566↔564; son 12 = bilinen kopya düşümü, 341 = yeni naval.)

**Hizalanmış 68 kitap (birebir doğrulama: `meta.text == full[:500]` 22.049/22.049):**

| Ölçüt | Değer |
|---|---|
| chunk / tam kar / meta kar | 22.049 / **47.031.340** / **10.997.003** |
| korunan / kayıp | **%23,4 / %76,6** (36,03 M kar kayıp) |
| tam chunk uzunluk: min / medyan / ort / p75 / p90 / p95 / max | 1 / **2.021** / 2.133 / 2.485 / 3.145 / 3.544 / 14.774 |
| >500 kar (kırpılan) | **21.916 / 22.049 (%99,4)** |
| >1000 / >1500 / >2000 / >2400 / >3000 / >5000 / >10000 | 21.268 / 17.841 / 11.327 / 6.151 / 2.761 / 176 / 5 (72 kitapta: 22.979 / 19.431 / 12.699 / 7.278 / 3.497 / 192 / —) |
| kelime/chunk: medyan / ort / p75 / p90 / max | 349 / 365,8 / 432 / 522 / 2.927 |
| ilk 500 kar'daki kelime ortalaması | 86,3 (tam ort. 365,8 → **kelimelerin %23,6'sı** görünür) |

En az korunan kitaplar (meta %): arxiv-1606-05830 **%7,4** · nasa-utm-flight-test **%8,5** · arxiv-2011-11104 **%8,5** · arxiv-2005-09858 **%10,2** · arxiv-1708-03852 **%10,8** · naval **%1,1** (bayat). En iyi: linear-system-theory-and-design %30,6 · robust-adaptive-control %30,1. Tipik büyük kitaplar: fundamentals-of-flight %23,5 (ort. chunk 2.117), fundamentals-of-aerodynamics %23,3, flight-dynamics-principles %23,3, planning-algorithms %20,9, computer-controlled-systems %17,1 (tek chunk max **96.038** kar).

### 2.3 Temsili chunk (tam metin ↔ meta 500)

`flight-dynamics-principles`, chunk #178, **s.185** (1 sayfa), tam metin **3.886 kar**:

- **Meta'daki (ve `read`'in döndürdüğü) 500 kar** şöyle bitiyor: `…until the inﬂuence of break frequency ω3 comes into play. The reduction in gain is a` — cümle ortada.
- **Kayıp: 3.386 kar (%87,1).** Tam metinde 1.009. karakterde gelen cümle: *"Once the output–input gain ratio drops below unity, or 0 dB, the aeroplane appears to behave like an attenuator. The frequency at which the gain becomes sufﬁciently small … is called the bandwidth frequency…"*
- `space_explore search "attenuator"` → **df 0, 0 eşleşme** (§2.4).
- `space_explore read flight-dynamics-principles 185` → tam o 500 kar, "…gain is a" ile bitiyor; `--max-tokens 4000` da aynı.

### 2.4 Deney — BM25 `search` chunk ortasını göremiyor (canlı çıktı)

68 kitabın tam metni üzerinden "hiçbir chunk'ın ilk 500 karakterinde geçmeyen" (yalnız-kuyruk) ve tek chunk'ta geçen terimler seçildi; hepsi temiz şekilde cleaned md'de cümle içinde:

| Sorgu | cleaned md'de yeri | `space_explore search` sonucu |
|---|---|---|
| `attenuator` | flight-dynamics-principles s.185, chunk içi **1.009/3.886** | **df 0 · 0 eşleşme** |
| `trimmability` | flight-dynamics-principles s.55, **1.171/3.082** | **df 0 · 0 eşleşme** |
| `overcorrect` | modern-control-engineering s.19, **2.574/3.759** | **df 0 · 0 eşleşme** |
| `binatorics` | planning-algorithms s.11, **812/2.666** | **df 0 · 0 eşleşme** |
| `unfactorised` | flight-dynamics-principles s.216, **1.751/2.266** | **df 0 · 0 eşleşme** |
| **kontrol:** `break frequency` | flight-dynamics-principles s.185 (aynı chunk!) | **835 eşleşme**, s.185 **2. sırada** (bağlam ilk 500'den) |

Yani aynı chunk'a başka bir terimle ulaşan motor, o chunk'ın 1.009. karakterindeki terimi hiç bulamıyor: "bulunamadı" mesajı da yanıltıcı ("chunk metinleri ağırlıklı İngilizcedir…" önerisi veriyor, oysa terim kitapta var).

**Sözcük dağarcığı kaybı (68 kitap, tam metin ↔ meta 500):**

| Ölçüt | Tam metin | İlk 500 (aranabilir) | Kayıp |
|---|---|---|---|
| token occurrence | 8.333.027 | 2.113.901 (%25,4) | %74,6 |
| tekil token | 167.976 | 74.441 | **99.790 (%59,4) hiçbir ilk-500'de yok** |
| içerik sözcüğü (≥5 harf, alpha) | 94.736 | — | **57.865 (%61,1) yalnız-kuyruk** |
| uzun sözcük (≥8 harf, alpha) | 50.965 | — | **31.246 (%61,3) yalnız-kuyruk** |

Nüans: yalnız-kuyruk sözcükler nadir sözcüklerdir (occurrence'ın %1,8'i); sık kelimeler bir yerlerde başta geçer. Ama **özgül bir terim, sayı, isim, formül adı, tablo başlığı** aramada ~%60 olasılıkla hiç yok; sözcük dağarcığı en büyük 12 kitapta yalnız-kuyruk oranı %15,5 (planning-algorithms) ile %58,7 (aircraft-flight-dynamics-and-control) arasında.

Ek: `fold` ligatürleri `casefold` ile düzeltiyor — `search "flow"` ve `search "ﬂow"` ikisi de df 2.694; `coefficient`/`coefﬁcient` ikisi de df 786 (negatif kontrol, sorun değil).

### 2.5 `search`'in diğer yapısal kayıpları

- BM25 uzunluk normalizasyonu 500-kar metne göre hesaplanır (dl ort. ~86 kelime) → skorlar chunk'ın tamamının değil, başının uzunluğuna göre kalibre; başında terim tekrarlanan chunk'lar kayırılır.
- Tokenizasyon `[^\W_]+` + fold: `+`, `=`, `-`, `>`, `²`, `ω`, `Δ` gibi semboller token değil; `R = V 2 0 g tan φ (2.24)` gibi native denklem satırları anlamsız token yığını; `1.5898` gibi ondalıklar `1` + `5898` diye bölünür ve **tek karakterli token (`1`) sorguda atılır** (`space_explore.py:463`) → `search "1.5898"` yalnız `5898` arar: df 3, 3 eşleşme, hepsi başka kitaplardaki sayısal tablolar (hedef flight-dynamics-principles s.216 yok; deney §5.5 senaryo 2). Denklem/nümerik tablo araması pratikte mümkün değil.
- `context` penceresi 300 kar (`space_explore.py:33,436-449`), her zaman 500-kar metnin içinden.

### 2.6 `read <kitap> <sayfa>`: "sayfanın tam metni" iddiası ile kod çelişiyor

- `SPACE_GUIDE.md:35` "read … # sayfanın tam metni", `:53` "ilgili sayfanın tam chunk metni"; `docs/space_paketi.md:126` "chunk(lar)ın tam metni". Kod (`space_explore.py:834-836`) meta `text`'i basıyor = **en fazla 500 kar**.
- Canlı örnek (yukarıda): `read flight-dynamics-principles 185` → 500 kar, cümle ortası; `read fundamentals-of-aerodynamics 19 --max-tokens 3000` → chunk `s.18-19`'un **ilk 500 karakteri = s.18 içindekiler** ("Contents xvii … 16.3.5 Reynolds Analogy 945…"); s.19'un metni chunk'ta **2.068. karakterde** başlıyor → istenen sayfadan **0 kar** geliyor.
- Sayfa erişim ölçümü (71 kitap, naval hariç; `chunk_book` + meta hizası):

| Ölçüt | Değer |
|---|---|
| dolu sayfa (metni olan) | 26.616 |
| sayfa metni chunk'ın ilk 500'ünde **başlayan** | 24.010 (%90,2) |
| başlangıcı 500+'ta → `read` **o sayfanın hiçbir metnini göstermez** | **2.606 (%9,8)** |
| `read`'in döndürdüğü sayfa metni / toplam sayfa metni (51,15 M kar) | **11,77 M kar (%23,0)** |
| ulaşılan bir sayfada gösterilen oran (ort.) | **%26,8** (sayfanın yalnız başı) |

En çok ulaşılamayan sayfa: low-speed-aerodynamics %55 (363 sayfanın 201'i), category-theory %30, adaptive-control %26, atmospheric-and-space-flight %24, dynamics-of-atmospheric-flight %22, modern-control-engineering %17 (904 sayfanın 151'i). `--max-tokens` bu sınırı aşamaz; `read`'in tek çaresi cleaned md'yi doğrudan açmak — ki `SPACE_GUIDE` "büyük dosyaları doğrudan okuma" diyor ve md 1–2,4 MB'lık dosyalar.

### 2.7 Embedding da "tam chunk" değil: 512 token sınırı

- `build_vector_index.py:67` ve `ask_kovan.py:45`: `max_seq_length = 512`; `texts = f"{kitap} | {t}"` (kitap adı öneki dahil). Tokenizer'ı aşan kuyruk **sessizce kesilir** (sentence-transformers davranışı).
- Chunk istatistiği (68 kitap): kelime medyan **349**, ort 365,8, p75 432, p90 **522**, >512 kelime %11,1; kelime başına 1,3–1,5 token (İngilizce akademik metin, XLM-R tipi tokenizer) → tipik 512 token ≈ **~370–400 kelime**.
- Kar/token duyarlılık tahmini (**ölçülmedi; tokenizer yüklenmedi**): 3,8–4,6 kar/token → 512 token ≈ 1.945–2.355 kar; chunk'ların **%30,6–54,9'u** sınırı aşıyor; embedding'in gördüğü metin **~%82–90**. Medyan chunk (2.021 kar) tam sınırda.
- Tek sayfa >2400 kar bölünmediğinden dev chunk'lar tek vektöre sıkışıyor: **7.278 chunk >2400 kar** (72 kitap), 673 >4000, 192 >5000; en büyük **96.038 kar** (computer-controlled-systems), optimal-estimation'da 14.774 kar. Bunlarda embedding yalnız ilk ~%2–8'i görür.
- Sonuç: "embedding tam chunk'tan üretildi, meta kırpık" bile kısmen doğru; **embedding** dar anlamda daha iyi (tahminen %80–88), **reranker/LLM/BM25/read** ise %22–23.

### 2.8 Reranker/LLM etkisi (yorum)

1. **Aday getirme** embedding ile yapılır (top-24). Alakalı bilgi tail'deyse embedding onu yakalayabilir (tam metne yakın). Ama:
2. **Reranker** (CrossEncoder, `max_length=512`) adayı **yalnız 500-kar başıyla** puanlar → tail'deki kanıtın skora katkısı yok; doğru chunk yanlış chunk'ların (başları soruyla ilgili) gerisine düşer, top-5 dışına çıkar veya `rr < eşik` → LightRAG fallback/RED. Reranker skor dağılımı da 500-kar başlarına göre kalibre (eşik 0,15 / `esik_kalibrasyon.json`).
3. **LLM** top-5 chunk'ın her birinden 500 kar (toplam ≤2.500 kar ≈ 450–500 kelime) görür → cevap üretemez ya da eksik/yanlış atıf verir; "kaynaklarda yok" der (kendi kaynağında var olduğu halde).
4. **GPU'suz ajan yolu** (space_explore) aynı kırpığa mahkûm: `search` bulamaz, `read` göstermez, `card`/`entity` 110–160 kar kanıt verir. Agent'ın tek çıkışı cleaned md'yi doğrudan okumak; bu da rehberin söylediğinin tersi ve token bütçesiyle uyumsuz.

### 2.9 Kapatmak için ne gerekir (öneri)

- **P0 (yeniden gömme gerektirmez):** `build_vector_index.py:93` `"text": t` (tam chunk) yaz; `_all.meta.jsonl` + `<kitap>.meta.jsonl`'ı cleaned md'den **yeniden üret** (`_all.npy` vektörleri zaten tam chunk'tan; değişmez). Meta 13,5 MB → ~55 MB (kabul edilebilir). `space_explore` BM25 maliyeti 11,8 M → 52 M kar (~4,4×; ölçüm gerekir, token önbelleği/posting ile hızlandırılabilir).
- `space_explore read` doğrudan `cleaned/<kitap>/<kitap>.md`'den ilgili sayfa bloğunu okusun (chunk'ın 500'ünü değil, istenen sayfanın tümünü; `<!-- s.N -->` blokları zaten sayfa-sınırlı).
- `ask_kovan.retrieve`: reranker'a ve LLM'e tam chunk (veya chunk'ı ≤~1.500 kar parçalara bölüp her parçayı ayrı aday yap); reranker `max_length` 512 sınırını aşan chunk'lar için parçalı puanlama; eşik kalibrasyonunu yenile.
- Chunk'ı `~800–1.200 kar` (≤~300 kelime, 512 token'a rahat sığar) yap veya embedding modelinde uzun bağlam kullan; tek sayfa >2400 kar ise paragraf sınırından böl (p0=p1=o sayfa).
- Dedupe'u tam metin hash'iyle yap; `retrieval_full.md` testine reranker+LLM yolunu da ekle; `SPACE_GUIDE`/`space_paketi` "tam metin" ifadesini kodla uyumla.

---

## 3. Graf çıkarım katmanı

### 3.1 Girdi ve kapsam

- `batch_extract.chunk_file(path, size=4000, overlap=200)` (`batch_extract.py:49-53`) cleaned md'yi **sayfa sınırı gözetmeden** 4000'lik pencerelere böler; sayfa işaretleri (`<!-- s.N -->`) pencerenin içinde metin olarak kalır.
- 72 md (yeni naval dahil): **13.871 pencere**, toplam **55.332.116 kar** (md 52.572.316 karın %105,2'si; 200 kar overlap +%5,2 tekrar). Sayfa-hizalı vektör chunk'ı 23.969 ↔ graf penceresi 13.871 (72 kitap; oran 1,73).
- `extract_state.json`: 14.937 kayıt = **13.624 mevcut md chunk'ı işlenmiş** + 1.313 bayat (eski md sürümlerinden); bunlara ek olarak mevcut 13.871 chunk'ın **247'si state'te yok = işlenmemiş (tamamı yeni naval)**. Yani mevcut md için graf kapsamı **%98,2**; naval yeni md **%0** (grafı eski kısmi md'den: 222 varlık / 125 ilişki).
- Batch: 5 chunk (≈19.700 kar) + ontoloji şablonu ≈ **21,4 bin kar ≈ 5,3 bin token** tek LLM çağrısında; çıktı şeması `{name, type, desc:"kısa"}` + `{from, to, type, evidence:"kaynak cümle"}` (`batch_extract.py:35-47`). Yani LLM metni **özetleyip tiplere indirger**; ham cümleler grafa girmez.

### 3.2 Çıktı kalitesi (temiz graf: 116.171 varlık, 87.283 ilişki)

| Ölçüt | Değer |
|---|---|
| Varlık `desc` uzunluk | boş 2 · medyan **60** · ort 62,4 · p90 91 · p99 127 · max 257 · ≤90 kar %89,8 |
| `desc` içinde rakam / `=` | %21,5 / 8.509 kayıt (%7,3) · LaTeX `$` 16 kayıt |
| **Evidence** uzunluk (87.283) | boş 9 · medyan **118** · ort 125,1 · p90 195 · p99 285 · max 926 |
| Evidence > 110 kar (kartta kesilecek) | **48.897 (%56,0)** · ≤20 kar: 294 (%0,3) |
| Evidence tekil (fold) | 78.944 / 87.274 (**%90,5**) |
| **Tekil evidence toplamı** | **9,81 M kar = md'nin %18,7'si** (tüm evidence 10,92 M = %20,8) |
| Evidence içerik türü | rakam %48,5 · `=`/Equation/(n.m) %16,6 · **LaTeX/math %0,06** · Table/Figure atfı %3,1 · pipe/tablo %1,1 |
| Varlık tipleri | OLGU_KOSUL 28.462 · KONTROL_YONTEMI 20.063 · OLCU_BIRIM 20.037 · DINAMIK_MOD 17.823 · DONGU_YAPISI 10.837 · KAYNAK_KISI 10.448 · UCUS_ARACI 8.499 (+2 artık: `BELGE_KOSUL_YEDEK`, `KOSULLAR_YOK`) |
| İlişki tipleri | KOSULLAR 20.399 · DENETLENIR 15.391 · BELGELER 15.337 · MODELLENER 12.178 · DUYAR 12.146 · ETKILER 11.523 (=86.974, %99,65) · **ontoloji dışı 309 (%0,35)** (`MODELLENIR` 149, `BELGELERS` 25…) |
| Yetim varlık (derece 0, fold) | **19.052 / 113.114 (%16,8)** — kayıt bazında 19.179 (%16,5); derece 1: 53.952 ad; medyan 1, p90 3, p99 8, max 391 |
| Ham → temiz graf | 150.896 varlık / 90.033 ilişki → 116.171 / 87.283 (norm elemesi %23 varlık, %3 ilişki) |

Grafa **girmeyen yapılar:** denklemler (LaTeX evidence'da %0,06; native kitaplarda zaten bozuk), tablolar (yalnız satır içi bir cümle evidence olabilir; tablo bütünlüğü yok), sayısal çizelgeler/grafik değerleri, şekil/diyagram açıklamaları (görseller hiç yok), kod benzeri içerik (native OCR'da zaten bozuk). Evidence'ın %48,5'i rakam içerse de bu tek tek cümle alıntılarıdır; medyan 118 kar, **tam metnin %81,3'ü grafa hiç uğramaz** (tekilleştirilmiş kanıt %18,7).

### 3.3 Kartlaşma ve kanıt→sayfa

- `kanit_sayfa.py` (kanıtın ilk 10/9/8/7/6 token öneki; bulunamazsa 1–4 token kaydırılmış 8'lik pencere): **87.283 kenar → 77.708 eşleşme (%89,0)**; 9.575 (%11,0) sayfasız. `match_len`: 10→62.457 · 9→2.820 · 8→6.990 · 7→2.625 · 6→2.816. Eşleşenlerin evidence ort. 128,3 kar; eşleşmeyenlerin 99,5 kar (LLM kısaltmış/özetlemiş veya sayfa-işaretsiz/simgeli).
- En düşük eşleşme oranları (K5'teki bozuk OCR kitaplarıyla örtüşür): aircraft-flight-dynamics-and-control %32,6 · adaptive-control %65,1 · nonlinear-systems %66,0 · optimal-state-estimation %77,8 · aeroelasticity %79,5 · synthesis-of-subsonic %79,6 (bu son kitabın metni temiz; LLM'in kanıtı kısaltması).
- `cards.pages.tsv`: 87.846 satır; **87.211 / 113.588 kart (%76,8)** sayfa önerisi alır; 26.377 kart (%23,2) almaz; kart başına ort. 1,30 çift, en fazla 6 çift / 220 kar (`kart_sayfa.py:39-40`).
- `space_explore entity` örneği (`entity "Phugoid"`): 95 varlık, 22 ilişki, ilk 10 ilişki + 6 varlık gösterir; 5. ilişkide kanıt 110'da kesik: `"lambda_s, lambda_p and their complex conjugates lambda_s*, lambda_p* are the eigenvalues corresponding to the…"`. İlişkiler arasında dizin sayfası artıkları da var: `Pilot force —[DENETLENIR]→ Phugoid · "Pilot force, 279–80, 644–5, 671, 714; Phugoid, 279, 644–6"` (indeks satırından çıkarılmış "ilişki").
- Grafik maliyeti: `extract_metrics.csv` (birikimli): 3.243 batch satırı, 2.874 ok / 369 hata (%11,4; `json:JSONDecodeError` 196, `hata:None` 165, timeout 6…); ok batch süre ort. **62,5 sn**, medyan 56,2, p90 116,5 (paralel işçi yükü altında); **chunk başına 12,6 sn**. 13.871 chunk'lık tam graf ≈ **48,5 işçi-saat** (4 işçi ~12 sa; 12 işçi ~4 sa) — büyüme doğrusal.

### 3.4 Vektör chunk'ı ↔ graf penceresi ↔ kart tutarsızlığı

| | Vektör (`chunk_book`) | Graf (`chunk_file`) | Kart (graf türevi) |
|---|---|---|---|
| Pencere | sayfa-hizalı, hedef ≤2400 kar (aşan tek sayfa bölünmez), örtüşme 0 | sabit 4000 kar + 200 örtüşme, sayfa sınırı yok | varlık başına 1 özet |
| Adet (72 kitap) | 23.969 yeniden kurulan (indekste 23.616) | 13.871 pencere | 113.588 kart |
| Girdi metni | tamamı (52,09 M kar) | tamamı (55,33 M, +%5,2) | — |
| **Tüketicinin gördüğü** | embedding ~%80–88 (512 token); **meta/BM25/rerank/LLM/read %22,6** | LLM %100 → çıktı: tekil evidence %18,7 + desc özeti | medyan 321 kar; kanıt 110 kar'da kesik |
| Sayfa atfı | p0–p1 (chunk aralığı) | yok (`h` = 4000'lik pencere hash'i) → `kanit_sayfa` sonradan %89 | `cards.pages.tsv` %76,8 |

Aynı kitap için örnek: flight-dynamics-principles vektör **466 chunk** ↔ graf **266 pencere**; naval vektör **21 (eski)** ↔ graf **247 pencere (yeni md, işlenmemiş)**.

---

## 4. MD / OCR kalitesi: kaynak metne ne oluyor?

### 4.1 cleaned envanteri

72 md (52,57 M kar); 4 `_meta.json` (marker çıktısı: `aerodynamics-for-naval-aviators`, `fiber-reinforced-composites-mallick`, `introduction-to-uav-systems`, `optimal-estimation-frank-lewis`); 54 jpeg (naval 29 **eski, referanssız** + intro-uav 25 referanslı); 0 png/webp.

### 4.2 Marker kitapları (4 kitap, 3,64 M kar)

| Ölçüt | Değer |
|---|---|
| `$` / `$$` / LaTeX komutu (`\frac`, `\begin{`, `\alpha`…) | 15.671 / 2.858 / 2.171 (4 kitapta; toplam `$$` 2.860'ın 2'si native kitaplarda) |
| Tablo | `|` satırı çok (naval 900, fiber 2.032, intro-uav 639, optimal 600); naval'da satır içi HTML: `<b>` 55, `<br>` 52, `<i>` 16, `<sup>` 12, `<sub>` 10; `<table>` 0 |
| Görsel referansı `![…](…)` / `_page_` / `<img>` | **25** (yalnız intro-uav); diğer 3 marker kitabında 0 |
| Ligatür / `/H11` / `\ufffd` | 0 / 0 / 0 |

Naval yeni md (docs/naval_ocr.md + benim taramam): 936.562 kar, **420/420 sayfa işareti**, 173 başlık satırı (H1 6, `##` 116, `###` 36, H4 14, H5 1), 3.218 `$`, 456 `$$`, 443 LaTeX komutu, 900 pipe satırı, **0 görsel** (extract_images=False; görseller çıkarılmadı). Örnek kalite (naval_ocr.md §7): s.101 `$$\frac{Pr_{i_2}}{Pr_{i_1}} = \frac{V_1}{V_2}$$`; s.6 TOC `| <b>Interpretation of the lift equation…..</b> | <b>Page</b><br><b>23</b> |`; s.100 sol kenar kırpma gürültüsü (*"## QUIRED THRUST AND POWER TIONS…"*). Sınırlar: 19 sayfa 0 kar (boş), 34 sayfa 1–39 kar (yalnız şekil başlığı; şekil içi yazılar/grafik etiketleri yok). Yani OCR metni iyi ama **diyagram/grafik bilgisi yok**.

### 4.3 Native (pypdf) kitapları (68 kitap, 48,93 M kar)

- **LaTeX pratikte yok:** `$$` yalnız 2 kitapta 1'er kez; LaTeX komutu 3 kitapta birkaç; `$` görülen 39 kitabın çoğu OCR gürültüsü/para birimi (`$light`, `r$rtn`, `$9-the`). Denklemler düz metin/simge: `R = V 2 0 g tan φ (2.24) /H11001Radius of turn R Lift L mg mV0 2 R f Figure 2.8…` (flight-dynamics-principles).
- **Symbol-font artıkları `/H11xxx`:** **2.530** (5 kitap: modern-control-engineering 1.316, flight-dynamics-principles 545, fundamentals-of-flight 447, fundamentals-of-aerodynamics 197, kalman-filter-for-beginners 25) — Yunan harfleri/operatörler (ω, φ, −) metinde kayıp. `search` sonucunda da görünür: `Frequency w (rad/s) … /H1100230 /H1100220` (s.189).
- **Tablo yapısı yok:** 49 kitapta 7.485 pipe benzeri satır olsa da pypdf sütun sırasını garanti etmez; tablolar akan metne dönüşür.
- **Görsel yok:** 68 native kitapta 0 görsel referansı; şekil/diyagram/grafik hiç çıkarılmaz (yalnız "Figure 2.8 Aircraft in a steady banked turn" gibi altyazı metni).
- **Ligatürler:** 31 kitapta **69.841** (ﬂ, ﬁ, ﬀ…). Arama etkilenmez: `space_explore.fold` `casefold` ligatürleri düzleştirir (`flow` = `ﬂow` df 2.694; `coefficient` = `coefﬁcient` df 786). Metin gösteriminde ve embedding'de hafif gürültü.

### 4.4 KRİTİK: "native" kapısı bozuk OCR'ı geçiriyor (5 kitap)

`marker_runner.native_quality` (`:94-100`) ilk 15 sayfanın **karakter/sayfa ortalaması**; `q >= 600` ise pypdf native (`:174`), değilse OCR. Bu kapı **metnin kalitesine bakmaz**: taranmış PDF'nin kötü OCR metin katmanı da 600+ kar/sayfa üretir.

| Kitap | PDF s. | kar/sayfa (kapı) | Karar | Kenar eşleşme % | md örneği (pypdf çıktısı) |
|---|---:|---:|---|---:|---|
| aircraft-flight-dynamics-and-control | 378 | **2.492** | native ✗ | **32,6** | s.2 *"NORIM I AT 11tCT)WATY OROANIZATION AWA%'SORY OROLI' FOR At-iRSOS-…"*; s.30 *"SysteMatic analysts of wind shear effects on flight sfety require the use of siutltt technics…"* |
| adaptive-control | 461 | 1.240 | native ✗ | 65,1 | s.80 *"Column matrices X, C, R, r , and u are now defined as follows ]I ~ [-\ iz -'3 l [~;] ~s W Tx S (19)…"* |
| nonlinear-systems | 575 | 1.698 | native ✗ | 66,0 | s.2 *"Publulicd in Canada bjf C«ifral Publishing Com- pany…"*; s.80 *"ax where ;p=7i+2. We now make a second transformation as follows: 1 , u=—— » a Ui…"* |
| optimal-state-estimation | 372 | 831 | native ✗ | 77,8 | s.60 *"Consider two measurements of a scalar unknown random vanablc X… a X IS known a prion to be (X…"* |
| aeroelasticity | 532 | 1.536 | native ✗ | 79,5 | s.60 *"PREsaPLES OF AEROELASTICnY … represents the static stabihty phenomenon… AEROELASUCITY"* |
| *(kontrol)* synthesis-of-subsonic | 623 | 1.540 | native ✓ (metin temiz) | 79,6 | *"a. fillets mainly on lower wing surface…"* (yalnız LLM kanıt kısaltması) |
| *(kontrol)* diğer 58 native kitap | — | ≥600 | native ✓ | **≥81,2** | — |

Etki: bu 5 kitap **4.060.108 kar (%7,7)**, **1.833 vektör chunk'ı (%7,8)**, **5.824 kenar (%6,7)** — tüm katmanlarda (vektör, graf, kart, kanıt→sayfa) bozuk metinle temsil ediliyor; OCR ile düzeltilmedikçe "her zerresine kadar" bu kitaplarda kaynakta zaten yanlış. Ayrıca `extract_state.json` 14.937 kaydın 13.624'ü mevcut md chunk'larıyla eşleşiyor, 1.313'ü bayat (eski/onarılmış md sürümlerinin artığı); 247 mevcut chunk ise state'te hiç yok (yeni naval).

Ek veri bozukluğu: **convex-optimization** md'sinde kelimeler bitişik (≥22 harf kelime oranı **%1,64**, ort. kelime uzunluğu 7,43; ör. `weareinterestedincomputinganupperboundontheprobability`, `aspecialclassofmathematicaloptimiza`) → BM25 tek dev token görür, içindeki terimler aranamaz. Diğer kitaplarda ≥22 harf oranı ≤%0,89.

---

## 5. Kart ve gezinme katmanı

### 5.1 `cards.jsonl` (113.588 kart)

| Ölçüt | Değer |
|---|---|
| `text` uzunluk min / p25 / medyan / ort / p75 / p90 / p99 / max | 57 / 264 / **321** / 355,4 / 439 / 565 / 942 / **1.290** |
| ≤120 kar kart | 4.893 (%4,3) |
| "İlişkiler:" içeren kart | 94.401 (%83,1) |
| `deg == 0` kart | **19.187 (%16,9)** |
| 2 desc birleşmiş (`\| `) kart | 2.501 (%2,2) |
| Ne desc ne ilişki (yalnız ad+tip[+Kaynak]) | 0 (ama 4.893 kart ≤120 kar: ör. `Vmu (OLCU_BIRIM). Vmu hızı. Kaynak: understanding-flight.`) |

Kart **içeriği**: `Ad (TİP). desc1 | desc2. İlişkiler: diğer —[TİP]→ kanıt(kısaltılmış, ≤110 kar); … (en fazla 5). Kaynak: en sık 3 kitap.` (`build_fact_cards.py:85-107`). "Her zerresine kadar" için yetersizlik: (a) kart bir **özet**; ham metin yok, sayfa yok (sayfalar ayrı `cards.pages.tsv`'de, ilk 6 çift), (b) ilişki kanıtları **sözcük ortasında 110 kar'da** kesiliyor (`…bumps w;`, `…the former lea;`, `…speed stabi;`), (c) desc 260 kar'da kesiliyor (2 desc birleşimi), (d) 19.187 kartın hiç ilişkisi yok, 26.377 kartın sayfa önerisi yok, (e) denklem/tablo/şekil yok, (f) yalnız 3 kitap adı (`most_common(3)`), (g) metin İngilizce alıntı + Türkçe özet karışık.

Canlı örnek (`card "Phugoid"`, 1,79 sn, 3.820 kar = ~951 token): 91 karttan ilk 3; 1. kart `Phugoid · DINAMIK_MOD · deg 22`; ilişki kanıtları: *"Only a condensed account of the dynamic stability with fixed controls will be given here. The overall dynamic ;"*, *"…response to control surfaces deflections and bumps w;"*, *"…lambda_p* are the eigenvalues corresponding to the ;"*; 2. kartta sayfa satırı 160 kar'da kırpık (`… airplane-performance-stability-and-control s.669 · atm…`).

### 5.2 `entity_index.tsv` ve `space_map.json`

- `entity_index.tsv`: `name, type, degree, books (≤2), desc (90 kar)`; 113.114 satır; desc medyan 61, ort 60,9, max 90; **%10,3'ü (11.620) 90'da `…` ile kırpık**; degree 0 satır 19.052 (%16,8); medyan 1, max 391.
- `space_map.json`: 28 KB; en yüksek dereceli **yalnız 100 varlık** (`TOP_N=100`, `space_pack.py:31,733-735`), kitap tablosu, katman özeti, 6 ipucu. 100 varlık dışındaki 113k varlık yalnız `entity_index.tsv`'de (16 MB, satır satır).

### 5.3 `toc.jsonl` (1.556 satır, 72/72 kitapta satır)

| Grup | Kitap | Satır |
|---|---:|---:|
| Yalnız belge başlığı (`# slug`) | **67 / 72 (%93)** | 67 |
| Çok satırlı | 5 | 1.489 |
| — fiber-reinforced-composites-mallick | | 602 |
| — optimal-estimation-frank-lewis | | 498 |
| — introduction-to-uav-systems | | 355 |
| — aerodynamics-for-naval-aviators (**eski `_meta.json`'dan bayat**) | | 32 (Google Books: "Usage guidelines", "About Google Book Search", "TEXTBOOK OF NAVAL AERONAUTICS"…) |
| — kalman-filter-for-beginners | | 2 (belge + 1 H3) |

Seviye dağılımı: H1 75 · H2 1.444 · H3 29 · H4 8; `page=0` satır 0. Belge başlığı dışında ≥2 başlığı olan kitap **4/72**. Native md'lerde başlık zaten yok (pypdf düz metin); `space_pack.extract_toc` sayfa işaretinden sonraki `#` satırlarını "kod/OCR artığı" sayıp atar (`:344-345`) — doğru karar ama sonuç: **67 kitapta bölüm başlığı/içindekiler yok**. Naval yeni md'de 173 başlık varken toc 32 eski satır; ayrıca yeni md'nin `## CHAPTER 2…` başlıklarından bazıları TOC sayfasında (s.8) geçiyor → yeniden paketlemeden önce `_meta.json` temizlenmeli, yoksa iki sayfa numaralandırma sistemi karışır (D3).

### 5.4 `space_explore` 8 komutun sınırları (ölçülen çıktı boyutları)

| Komut | Sınır / davranış | Bugünkü çıktı |
|---|---|---|
| `overview` | 1200 token = 4.800 kar | 2.435 kar (~605 token) ✓ |
| `books` | aynı bütçe | **kırpılıyor: 56/72 kitap** (`... [kırpıldı — --max-tokens 1200]`) → `--max-tokens 1600+` gerekir |
| `toc <kitap>` | toc.jsonl; 67 kitapta 1 satır | fdp 207 kar; naval 1.619 kar (32 eski satır, bayat) |
| `search` | yalnız meta 500 kar; BM25; k=5; bağlam ~300 kar | 5/5 tail terimi df 0; kontrol 835 eşleşme; 0,63–0,65 sn |
| `card` | **yalnız `name` içinde fold substring** (`:614`); top-3; kart başına 1100 kar; sayfa satırı 160 kar; `cards.pages.tsv` yoksa kitap adı | `card "Phugoid"` 3.820 kar; `card "flow"` 420 kart (ad eşleşmesi: "Flow separation"…); **`card "uzun dönem boyunasal"` → "kart bulunamadı"** (ifade kart metninde birebir var) |
| `entity` | `graph_entities_clean` ad substring; 6 varlık (desc 160 kar) + 10 ilişki (kanıt 110 kar, sayfa `edge_pages.tsv`'den) | `entity "Phugoid"` 2.566 kar (~638 token): 95 varlık, 22 ilişki; ilk 10 ilişki |
| `read` | meta `text` = 500 kar/chunk; sayfa aralığı p0..p1; p0=0 ise "sayfa yok" | s.185 → 500 kar; s.19 → s.18 içindekiler; `--max-tokens 3000/4000` fark etmez |
| `stats` | dosya sayımları | 1.261 kar ✓ |

### 5.5 Bir ajan "gezerek öğrenme"de nerede tıkanır — 5 somut senaryo

1. **"Aerodinamik kazanç 0 dB altına düşünce uçak nasıl davranır; bant genişliği nedir?"**
   Ajan: `search "attenuator"` → **0 eşleşme** (df 0). `search "break frequency"` → s.185 bulunur (2. sıra). `read flight-dynamics-principles 185` → *"…until the inﬂuence of break frequency ω3 comes into play. The reduction in gain is a"* ile biter; "attenuator / bandwidth frequency" cümlesi 1.009. karakterde, **hiçbir komutla görünmez**. `card "attenuator"` → *"kart bulunamadı"* (denendi). Tıkanır; ancak cleaned md'yi doğrudan açarsa bulur.
2. **"Karakteristik denklemi (unfactorised) yaz / Δ(s) = s⁴ + 1.5898s³ + … katsayılarını doğrula"**
   flight-dynamics-principles s.216, chunk içi 1.751/2.266: `search "unfactorised"` → **0**. `search "1.5898"` → sorgu tokenizasyonu `1` + `5898`; tek karakterli `1` atılıyor (`space_explore.py:463`), yalnız `5898` aranıyor: df 3, 3 eşleşme — hepsi ilgisiz sayısal tablolar (computer-controlled-systems s.519, nonlinear-systems s.514-515 ve s.508-509); hedef s.216 yok. `search "characteristic equation"` → 3.233 eşleşme, ilk 2: flight-dynamics-principles s.167 ve s.250 (s.216 değil). `read s.216` ilk 500'de denklem yok. Kart/entity tanımı 60–160 kar özet, denklem içermez. Grafa da denklem girmez (LaTeX evidence %0,06). Tıkanır.
3. **"Kitabın 3. bölümünde ne anlatılıyor?" (herhangi bir native kitap, ör. fundamentals-of-flight)**
   `toc fundamentals-of-flight` → 1 satır (`# fundamentals-of-flight`). `search "chapter 3"` → başlıklar ilk 500'de nadiren; sayfa sırası bilinmiyor. Agent bölüm sınırlarını/başlıklarını göremez; ancak rastgele `search`+`read` ile parça toplayabilir. 67/72 kitapta aynı durum; naval'da toc eski Google Books sayfaları (s.1–39) yeni 420 sayfalık kitabın gerçek bölümleriyle uyuşmaz.
4. **"X kavramının tanımı + kanıt sayfası + bağlamı"**
   `card "Phugoid"` → 3 özet (kanıtlar 110'da kesik, sayfa listesi 6 çift / 160 kar'da kırpık). `cards.pages.tsv`'nin önerdiği sayfalardan biri `flight-dynamics-principles s.203` olsun: `read flight-dynamics-principles 203` → chunk `s.202-203`'ün ilk 500'ü gelir (s.202'nin başı); s.203'ün metni chunk'ta **1.113. karakterde** başlar → istenen sayfadan **0 kar**. Tek sayfalık chunk'ta bile (ör. s.169 = tek chunk) yalnız ilk 500 kar gelir; tanım cümlenin ortasında/500 sonrasındaysa görünmez. `deg == 0` olan 19.187 kartta ilişki de sayfa da yok → `search` (500 kar) + `read` (500 kar) çıkmazı; 26.377 kartın (%23,2) sayfa önerisi yok.
5. **"Şekil 4.27'deki diyagramı/grafiği açıkla" veya "Naval s.50'deki şekli oku"**
   68 native kitapta görsel referansı 0, görsel çıkarımı yok; naval yeni md'de 0 görsel, 34 sayfa yalnız şekil başlığı, 19 sayfa boş; eski 29 jpeg referanssız ve `space_explore`'un görsel komutu yok. Yalnız "Figure 4.27. Static Lateral Stability" altyazısı görülür; diyagram içeriği (eksenler, eğriler, değerler) hiçbir katmanda yok. Tıkanır.
6. *(Format)* **"Şu Excel'i / PowerPoint'i / kod reposunu ekle, içinden soru cevapla"** → intake uzantıyı `_desteklenmeyen/`e taşır; repo klasörü inbox'ta hiç görülmez (`iterdir` yalnız dosya); `.py`'yi `.txt` yapsan bile dosya = 1 sayfa = 1 chunk, `read` ilk 500 kar (§6.2).

---

## 6. Uzayı genişletme: otomatik büyüme neye yarıyor, nerede duruyor?

### 6.1 Grinder aşamaları ve bugünkü durum

`intake → verify → convert (marker_runner + metin_donustur) → vector → graph → norm → cards → pack` (`kovan_grind.py:38,779-788`). Yeni kitap eklenince otomatik çalışır ✓ (18 yeni PDF intake+verify oldu; tur 5 11:54'te durdu — convert henüz yok). Ama:

- **Revizyon (mevcut kitabın md'si değişince):** `stage_vector` `build_vector_index`'i çağırır; `build_vector_index.py:78` `if npy.exists() and met.exists(): ATLA` → değişen md **yeniden gömülmez** (naval: 12:19 md ↔ 12-21 npy). `stage_graph` yeni hash'leri işler ama eski hash'lerin satırlarını **silmez** → aynı kitabın eski + yeni grafı karışır. `stage_cards` yalnız `set(current) - set(baseline)` (yeni kitap) varsa tetiklenir (`:756`), md değişimini görmez. `toc`/`manifest` yalnız `pack` koşunca tazelenir (son pack 11:12, naval'dan önce).
- **Yeni kitap** için de zincir sıralı ve pahalı: 18 PDF → convert (native saniyeler; OCR ~1,3 sn/sayfa sıcak + ~4 dk soğuk açılış; RAM guard 1.5+0.018×sayfa GB) → vektör (28 sn/236 chunk + model yükleme) → graf (12,6 sn/chunk/işçi) → kartlar (tam yeniden üretim **764 sn**, çünkü `build_fact_cards` her seferinde tüm kartları baştan üretip yeniden gömer; yalnız yeni kitapla sınırlı değil) → 42–45 sn kanıt-sayfa → pack.

### 6.2 Hangi içerik uzaya hiç giremez (format sınırı)

| Tür | Bugün | Nerede |
|---|---|---|
| PDF (metin katmanlı) | ✓ native pypdf; tablo/formül/şekil yapısı yok; bozuk OCR katmanı "native" geçebiliyor (K5) | `marker_runner.py` |
| PDF (taranmış) | ◐ OCR yalnız marker_single (RAM oburu) veya elle `marker_dilimli.py`; grinder'a dilimli araç henüz bağlı değil; görsel çıkarımı kapalı | `marker_runner.py:183-200`, `naval_ocr.md` §10 |
| TXT / MD | ✓ düz metin; `\f` yoksa 1 sayfa; UTF-8 dışı cp1254; UTF-16 bozulabilir | `metin_donustur.py` |
| DOCX | ◐ yalnız paragraf + tablo satırı (`hücre | hücre`) + Heading stilleri; **OMML denklem, resim, grafik, dipnot, üstbilgi yok**; tek sayfa | `metin_donustur.py:91-183` |
| **XLSX/XLS/CSV** | ✗ intake `_desteklenmeyen/` | `kovan_grind.py:42,589-594` |
| **PPTX/PPT** | ✗ | " |
| **Kod / repo** (.py, .js, .ts, .json, .yaml, .zip, klasör) | ✗ (klasör inbox'ta hiç listelenmez: `inbox_files` yalnız üst düzey dosya, `:418-425`) | " |
| HTML, XML, EPUB, RTF, görsel, ses/video | ✗ | " |
| E-posta, arşiv (zip/tar) | ✗ | " |

Sonuç: "her çeşit kod, repo, Excel, PowerPoint" **bugün 0 destek**. Kod/repo tarafının ayrıntılı analizi `docs/kapasite_3_kod_repo.md`'de (bu raporun dışı); buradaki temsil açısından kritik nokta şudur: Excel/PPT için bile mevcut **ortak şema (md + `<!-- s.N -->` + chunk + meta)** hücre/slayt yapısını taşıyamaz — bir xlsx sayfası 1 md sayfası olur, `chunk_book` tek sayfayı bölmez → 1 chunk, `read` ilk 500 kar → tablonun %98'i görünmez. Ortak şema en az `unit (sheet/slide/sayfa) + satır/aralık + yapısal hücre (JSON)` alanları ister.

### 6.3 Ölçek ve maliyet sınırları (mevcut ölçümler + büyüme)

- **Vektör arama:** 23.616 satır × 1024 float32 = 92,3 MB; brute-force 3,5 ms (olcek_notu). RAM eşiği ~178.800 satır (2 GB) / ~357.600 (4 GB); gecikme eşiği ~639.000 satır (100 ms). **150–200k satır sonrası ANN (LanceDB IVF-PQ + refine) veya mmap+chunk** gerekir (olcek_notu §2–3). Bugünkü 23.616 satırın ~8×'i.
- **Kartlar:** 113.588 × 1024 float16 = 221,9 MB dosya; 500k chunk projeksiyonunda ~1,93 M kart → ~3,7 GB (float16) / ~5,6 GB RAM (`_all`+`cards`) → 4 GB bütçede kartların parça parça aranması/mmap zorunlu; kart brute-force CPU'da yavaş (86k kartta 166 ms → 1,93 M kartta ~3,7 sn; float32'ye dökünce ~12× hızlı). Kart yeniden üretimi **doğrusal** (764 sn / 113,6k kart; ~4× kartta ~50 dk GPU + 1,5–2 GB model).
- **Graf:** 116.171 varlık / 87.283 ilişki; 13.871 pencere; 12,6 sn/chunk → 500k chunk mertebesinde **~73 gün-tek-işçi ≈ 6 gün × 12 işçi** (LLM API hızına bağlı). %11,4 batch hatası resume/retry ile telafi ediliyor; her hata yeniden deneniyor.
- **RAM 4 GB bütçesi:** OCR (marker_single 7–9 GB) engelli; `marker_dilimli` 25 sayfalık dilim ≈ 1,2–1,5 GB ile bu bütçeye sığar ama grinder'a bağlı değil; `build_fact_cards` (2,5–3,5 GB) ve `ask_kovan` (2,7–4 GB) sınırda; `space_explore` <40 MB rahat.
- **Uzay boyutu:** 2,79 GB (sources 1,87 GB %67; index 750 MB; outputs 117 MB; cleaned 56 MB). sources ağırlık PDF; `index/lightrag` 234 MB eski fallback deposu (temsil derinliğine katkısı rapor kapsamı dışı; bayat olabilir).
- **Uzayı genişletme vizyonu için yetersiz katmanlar:** (1) `_all.meta` 500 kar (K1) — her formatın metni buraya düşüyor; (2) tek sayfa = tek chunk (xlsx sayfası, uzun docx/md, kod dosyası) → embedding 512 token, meta 500 kar; (3) `toc` başlıksız native md (içindekiler yok); (4) kart/graf yalnız uçuş ontolojisi tipleri (OLGU_KOSUL, KONTROL_YONTEMI…) — Excel hücresi, slayt, kod sembolü, tablo satırı için varlık/ilişki tipi yok; (5) intake 4 uzantı + düz dosya; (6) `space_explore` 8 komut; tablo/slayt/sembol/şekil komutu yok.

---

## 7. Ölçüm artefaktları, tekrar üretim ve sınırlar

**Temp klasörü:** `C:\Users\108097\AppData\Local\Temp\ivmex\k5_2\`

| Dosya | İçerik |
|---|---|
| `m1_meta.py` / `m1_meta.out.txt` / `m1_meta_ozet.json` | `_all.meta` istatistikleri, 72 kitap tam chunk yeniden kurulumu, kitap tablosu |
| `m1b_aligned.py` / `m1b_aligned.out.txt` | Hizalanmış 68 kitap 500-kar kaybı, kelime/token tahmini, naval, bekleyen 18 PDF |
| `m2_search_vocab.py`, `m2_candidates.json`, `m2_search_vocab.out.txt` | Sözcük dağarcığı (yalnız-kuyruk %59,4), deney adayları |
| `m2_ctx.py` / `m2_ctx.out.txt`; `m3_search_deney.out.txt`; `m3_read_deney.out.txt` | 5 terim deneyi (df 0), kontrol sorgusu, `read` 500-kar çıktıları |
| `m4_graph.py` / `m4_graph.out.txt` / `m4_graph_ozet.json` | Graf girdisi 13.871 pencere, state, desc/evidence, yetimler, edge_pages |
| `m5_cards_nav.py` / `m5_cards_nav.out.txt` | Kart, pages.tsv, entity_index, toc, boyutlar, manifest |
| `m6_md_quality.py` / `m6_md_quality.out.txt` / `.json` | MD LaTeX/tablo/görsel/HTML/H11/ligatür taraması |
| `m7_layers_check.py` / `.out.txt` | Katman mtime'ları, naval toc/meta, HTML etiketleri, ligatür |
| `m8_quality_scan.py` / `.out.txt` / `.json` | Kitap bazında metin bozukluk göstergeleri + edge match; bozuk OCR örnekleri |
| `m9_native_quality.py` / `.out2.txt` | pypdf `native_quality` (kar/sayfa) ↔ edge match; ligatür |
| `m10_explore_deney.py` / `ex_*.txt` | space_explore canlı deneyleri (overview, stats, toc, search, card, entity, read) |
| `m12_read_page_offset.py`, `m12b_read_coverage.py`, `m12c.py` (+ `.out.txt`) | `read` sayfa erişim ölçümü (%9,8 ulaşılamaz, %23,0 metin) |
| `m13_growth.py` / `.out.txt` | 18 bekleyen PDF, extract_metrics, maliyet, bayatlık |
| `m15_dupe_tail.py` / `.out.txt`; `m17*.py`; `m18_thresh.py`; `m19.py`; `m20_misc_check.out.txt`; `ex_search_15898.txt` | 500-önek dedupe incelemesi; naval başlık sayfa konumları; hizalanmış eşik sayımları; s.169 chunk kontrolü; ek canlı deneyler (`card "attenuator"`, `search "1.5898"`, `search "characteristic equation"`, `toc fundamentals-of-flight`) |

**Sınırlar / dürüst notlar:**
- **512 token etkisi ölçülmedi** (tokenizer yüklenmedi, model çağrılmadı): kar/token 3,8–4,6 varsayımıyla tahmindir; gerçek oran bge-m3 XLM-R tokenizer'ıyla ölçülmeli.
- "Bozuk OCR" tespiti örnek sayfa alıntıları + edge-match korelasyonu + `/H11`/sesli harf istatistikleriyle konuldu; kitap bazında insan gözüyle taranmadı (5 kitabın tamamından örnek sayfa alındı, üçü temiz kontrolle karşılaştırıldı).
- Edge-match düşüklüğü tek başına OCR bozukluğunun kanıtı değildir (LLM'in kanıtı kısaltması da düşürür: synthesis-of-subsonic %79,6 temiz metin); bu yüzden K5'te metin örnekleri de verildi.
- `m1` kitap tablosundaki `>4000/>5000` sayıları 72 kitap (yeni naval dahil); hizalanmış 68 kitap oranları ayrıca belirtildi.
- Kartlarda "ne desc ne ilişki" ölçümü regex ile kaba yapıldı (0 çıktı; 4.893 kart ≤120 kar).
- `extract_metrics.csv` süreleri eşzamanlı işçi yükü altında ölçülmüş duvar süreleridir; "tek işçi" varsayımıyla çarpma yapılmadı, işçi-saat olarak verildi.
- Bu rapor yazılırken `docs/kapasite_1..5` dosyaları başka ajanlarca oluşturulmuştu; bulgular bağımsız ölçümlerle üretildi, dosyalarına dokunulmadı.

---

## 8. Kapatma yol haritası (bu raporun kapsamına giren öneriler)

| Öncelik | İş | Etki | Maliyet |
|---|---|---|---|
| **P0-1** | `text[:500]` → tam `text`; `_all.meta.jsonl` + per-book meta'yı cleaned'dan yeniden üret (yeniden gömme yok, `_all.npy` aynı kalır); dedupe'u tam metin hash'ine çevir | Arama/read/rerank/LLM kapsamı **%23 → ~%100** (embedding hariç); K1, K2, O5'in search ayağı düzelir | 0,5 gün; meta 13,5→~55 MB; BM25 ~4,4× yavaşlar (önbellek/posting gerekebilir) |
| **P0-2** | `space_explore read` doğrudan `cleaned/<kitap>/<kitap>.md` sayfa bloğunu okusun; `SPACE_GUIDE`/`space_paketi` düzelt; `books` için `--max-tokens` notu veya varsayılanı büyüt | K2, O5 | 0,5 gün |
| **P0-3** | Vektör tazelik: `npy/meta` yanına `md_sha1` veya `mtime >= md mtime`; değişen kitap yeniden gömülsün; `_all` yeniden kurulsun; naval'ı şimdi yeniden indeksle (21 → 362) | K4 (naval %1,1 → %100), her revizyon | 0,5 gün + naval encode (~1 dk GPU) |
| **P0-4** | Native kapıya **kalite** kontrolü ekle (ör. sözlük-dışı/sesli-harf oranı, edge-match veya pypdf metninin LLM'siz dil sezgisi); şüpheli 5 kitabı `marker_dilimli` ile OCR'la (aynı OCR RAM bütçesiyle) ve `_meta.json`/toc'u üret | K5: %7,7 bozuk metin düzelir | 5 kitap × ~13 dk OCR + yeniden indeks |
| **P1-1** | Graf/chunk hizasını tek şemaya bağla: sayfa-hizalı, ~800–1.200 kar chunk (≤512 token), aynı chunk kimliği vektör+graf için; graf çıktısına `chunk_id` + `page` yaz (kanit_sayfa'ya %11 kayıp azalır) | O1, O2, O8; reranker 512 token'a sığar (K3) | 2–3 gün + tam graf yeniden çıkarımı (~12 sa × 4 işçi) |
| **P1-2** | Kart kanıtlarını 110'da kesme (tam cümle veya 240 kar, kelime sınırından); `cards.pages.tsv`'ye daha çok çift; `card` komutuna metin araması (`--text`) veya ayrı `search_card` | O2, O5; kart kullanılabilirliği | 1 gün (kart metni değişirse yeniden gömme 764 sn) |
| **P1-3** | TOC: naval `_meta.json`'u temizle/yenile, yeniden pack; OCR kitaplarında TOC sayfası başlıklarını ayıkla; native kitaplar için başlık tespiti (büyük harf/numaralı satır sezgisi) veya "bölüm yok" bilgisini açıkça söyle | O4 | 1–2 gün |
| **P1-4** | Grafik maliyeti: `batch_extract` çıktısını değişen chunk'larla sınırla (eski hash satırlarını sil), `cards`'ı yeni kitapla sınırlı artımlı üret (tüm 113k'yı yeniden gömmek yerine yalnız yeni/değişen) | O9; büyüme | 1–2 gün |
| **P2** | Format genişletme: xlsx/pptx/csv/html/kod için dönüştürücüler + ortak `unit (sayfa/sheet/slide/dosya) + yapısal blok` şeması; inbox'ta klasör/zip; docx OMML; görsel çıkarımı ve şekil/grafik katmanı | O6, O7, "her çeşit" vizyonu | Ayrı iş paketleri (bkz. kapasite_1/3 raporları) |

---

*Bu rapor salt okunur analizdir; hiçbir script, space dosyası veya başka ajanın raporu değiştirilmemiştir. Tek yazılan dosya bu rapordur.*

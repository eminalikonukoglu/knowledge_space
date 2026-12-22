# İkinci Petek Eval Genişletme (3→10) ve LightRAG Fallback — `makine-ogrenmesi` (İş Paketi A3)

**Tarih:** 2026-12-21 akşam · **Petek:** `D:\kovan\spaces\makine-ogrenmesi`
**Amaç:** (a) `eval\questions.yaml` altın soru setini 3 → **10** soruya büyütmek (6 makalenin tamamı
kapsanacak, her soru `space_explore.py` ile doğrulanacak); (b) ikinci petek için **LightRAG
fallback**'ini kurmak (`index\lightrag`), seçili pencerelerle indekslemek ve hibrit yönlendiriciyi
(`hybrid_ask.py`: KOVAN-native → LightRAG fallback) hem alan dışı hem alan içi sorularla kanıtlamak.

**Özet sonuç:**
- Eval: **10 soru** (ml001–ml010; mevcut ml001–ml003 aynen korundu, yeni ml004–ml010). Kapsam:
  Attention (ml001), ResNet (ml002, ml010), Adam (ml003), GAN (ml004, ml005), Dropout (ml006, ml007),
  BERT (ml008, ml009). YAML doğrulandı (10 kayıt, tekil id, 6 alan tam).
- LightRAG (`index\lightrag`): **6 doküman · 26 chunk · 994 varlık · 1.558 ilişki** · 24,8 MB ·
  toplam ~31,7 dk indeksleme (6 seçili pencere, 110.198 karakter).
- Fallback kanıtı: alan dışı 2 soru → `[MOTOR: RED — kaynak yetersiz]` (dürüst ret; best_rr ≈ 0,00002);
  doğrudan LightRAG sorgusu 2 alan içi soruda doğru cevap (GAN optimal ayırıcı; Dropout mean network).
- `hybrid_ask.py --eval` (10 soru): **6 KOVAN-native · 4 LightRAG-fallback (ml005–ml008) · 0 RED**;
  toplam 236,2 sn; rapor `outputs\testler\hibrit_eval.md`. Fallback'e düşen 4 sorunun 4'ü de LightRAG
  tarafından indekslenen pencerelerden doğru yanıtlandı.

---

## 1. Eval seti 3 → 10 (`D:\kovan\spaces\makine-ogrenmesi\eval\questions.yaml`)

Şema aynı: `id, tip, soru, beklenen_kisa, kaynak_eser, kaynak_yer`. `kaynak_yer` = `cleaned\<slug>\<slug>.md`
içindeki `<!-- s.N -->` sayfa işareti (= PDF sayfası). **Not:** ml001–ml003 "aynen" korunduğu için
`kaynak_eser` alanlarında eski biçim (dosya adı, `.pdf` uzantılı) duruyor; yeni ml004–ml010'da
`space_explore books`'un gösterdiği gerçek makale slug'ı (uzantısız) kullanıldı.

| id | tip | soru (kısaltılmış) | beklenen_kisa (kısaltılmış) | kaynak_eser | kaynak_yer |
|---|---|---|---|---|---|
| ml001 | detay | Transformer'da scaled dot-product attention nasıl tanımlanır ve neden √d_k'ye bölünür? | softmax(QK^T/√d_k)V; d_k büyüdükçe nokta çarpımlar büyür, softmax doygunlaşıp küçük gradyan üretir | attention-is-all-you-need.pdf | bölüm 3.2.1, s.4 |
| ml002 | tematik | ResNet'te artık (residual) öğrenme neden derin ağlarda optimizasyonu kolaylaştırır? | degradation sorunu; H(x) yerine F(x)=H(x)−x öğrenmek identity eşlemeyi kolaylaştırır | deep-residual-learning-for-image-recognition.pdf | bölüm 3.1, s.3 |
| ml003 | iliski | Adam optimizasyonu momentum ile RMSProp'un katkılarını nasıl birleştirir? | 1. ve 2. moment kestirimleri (m_t, v_t), yanlılık düzeltmesi sonrası m_t/(√v_t+ε) adımı | adam-a-method-for-stochastic-optimization.pdf | s.2 (Algorithm 1), s.4-5 |
| **ml004** | detay | GAN'de sabit G için optimal ayırt edici D*_G(x) nedir ve global minimum hangi koşulda ve hangi değerde sağlanır? | D*_G(x) = p_data/(p_data+p_g); C(G) = −log 4 + 2·JSD(p_data‖p_g); global min −log 4 yalnız p_g = p_data iken (D = 1/2) | generative-adversarial-nets | bölüm 4.1, s.4-5 (Proposition 1, Theorem 1, Eq. 2-6) |
| **ml005** | tematik | GAN makalesinde 'Helvetica scenario' (mode collapse) nasıl tanımlanır ve bölüm 6'da hangi diğer dezavantajla birlikte anılır? | G çok fazla z'yi aynı x'e eşleyip çeşitliliği kaybeder; D ile G senkron tutulmalı, G D güncellenmeden fazla eğitilmemeli; ayrıca p_g(x)'in açık temsili yoktur | generative-adversarial-nets | bölüm 6, s.7 (Advantages and disadvantages) |
| **ml006** | tematik | Dropout neden 'co-adaptation'ı engeller ve makalede model ortalaması olarak nasıl yorumlanır? | Her eğitim örneğinde gizli birimlerin yarısı rastgele atılır; bir birim belirli diğer birimlerle birlikte işe yaramaz hale gelir; dropout 2^N alt ağın öngörülerini ortalamaya çok verimli bir yaklaşımdır | dropout-preventing-co-adaptation | s.1-2 (özet; model averaging paragrafı) |
| **ml007** | detay | Test zamanında kullanılan 'mean network' nasıl elde edilir ve tek gizli katmanlı softmax ağında hangi ağların ortalamasına tam eşdeğerdir? | Tüm gizli birimler aktif, giden ağırlıklar yarıya indirilir (p=0.5); tek gizli katmanlı softmax ağında 2^N olası dropout ağının olasılık dağılımlarının geometrik ortalamasına tam eşdeğer | dropout-preventing-co-adaptation | s.2 (mean network; geometric mean of 2^N networks) |
| **ml008** | detay | BERT Masked LM ön eğitiminde seçilen token'lara uygulanan maskeleme prosedürü nedir (oranlar) ve bu karışım neden kullanılır? | Token'ların %15'i seçilir; %80 [MASK], %10 rastgele token, %10 değiştirilmeden; [MASK]'in ince ayarda görünmemesinden doğan pre-train/fine-tune uyumsuzluğunu azaltmak ve encoder'ı dağılımsal bağlamsal temsil tutmaya zorlamak | bert-pre-training-of-deep-bidirectional-transformers | bölüm 3.1, s.4 (Masked LM) ve Appendix A.1, s.12 (80/10/10 örneği) |
| **ml009** | tematik | BERT girdi temsili hangi üç gömmün toplamından oluşur; [CLS] ve [SEP] token'larının işlevi nedir? | Token + segment (cümle A/B) + pozisyon gömüleri toplamı; WordPiece 30.000 sözlük; [CLS] ilk token ve sınıflandırma için toplu dizi temsili; [SEP] cümle çiftlerini ayırır | bert-pre-training-of-deep-bidirectional-transformers | bölüm 3, s.4-5 (BERT input representation, Fig. 2) |
| **ml010** | uygulama | ResNet-50/101/152'de kullanılan bottleneck bloğu nasıl kurgulanır ve parametresiz identity shortcut bu bloklarda neden özellikle önemlidir? | 3 katman: 1x1 (boyutu indirir), 3x3 (dar boyutlu 'bottleneck'), 1x1 (boyutu geri yükseltir); identity shortcut projeksiyonla değiştirilirse zaman karmaşıklığı ve model boyutu ikiye katlanır | deep-residual-learning-for-image-recognition | bölüm 4.1, s.6-7 (Deeper Bottleneck Architectures, Fig. 5) |

**YAML doğrulaması:** `yaml.safe_load` → 10 kayıt; id'ler `ml001…ml010` tekil; her kayıtta 6 alan
tam, fazladan alan yok. (Doğrulama betiği: `%TEMP%\ivmex\val_yaml.py`.)

**Makale kapsaması:** 6/6 makale en az 1 soru (GAN, Dropout, BERT, ResNet 2'şer; Attention, Adam 1'er).

### 1.1 Doğrulama notları (soru ↔ kaynak)

1. **Tam metin sayfa doğrulaması:** `cleaned\<slug>\<slug>.md` sayfa bloklarında aranan ifadeler
   (12 kontrol grubu, 34 ifade) **33/34 birebir**, 1'i satır sonu tirelemesi nedeniyle ("segmenta-
   tion embeddings" → normalize metinde "segmenta- tion"; anlamca doğru, s.5 Fig. 2 altyazısı).
   Örnekler: GAN s.4 "Proposition 1 … D∗G(x) = pdata(x)/(pdata(x)+pg(x))", s.5 "Theorem 1 … −log 4,
   Jensen–Shannon"; GAN s.7 "Helvetica scenario / no explicit representation / synchronized well";
   Dropout s.1 "randomly omitting half … co-adaptations … model averaging", s.2 "mean network …
   outgoing weights halved … geometric mean of the probability distributions"; BERT s.4 "mask 15% …
   [MASK] token 80% … random token 10% … unchanged i-th token 10%", s.12 "80% of the time … 10% of
   the time"; BERT s.4-5 "[CLS] … [SEP] … WordPiece embeddings 30,000 token vocabulary … sum of the
   token embeddings … position embeddings"; ResNet s.6 "bottleneck … 1×1, 3×3, and 1×1 convolutions …
   parameter-free identity shortcuts", s.7 "3-layer bottleneck block … 50-layer ResNet".
2. **`space_explore.py … search/card/entity/read` ile doğrulama** (tam log: `%TEMP%\ivmex\ml_eval_dogrulama.log`):
   - ml004: `search "Theorem 1 global minimum -log 4"` → **1. [16.17] generative-adversarial-nets s.5**
     (Theorem 1 metni birebir); `search "optimal discriminator"` → s.4; `read generative-adversarial-nets 5`
     Theorem 1 + Jensen–Shannon terimini verir.
   - ml005: `search "Helvetica scenario"` → **1. [4.65] generative-adversarial-nets s.7**; `entity "Helvetica"`
     → 1 varlık, 1 ilişki; `card "Helvetica"` → 1 kart (SINIRLAR ilişkisi: "G must not be trained too
     much without updating D…").
   - ml006: `search "co-adaptation feature detectors"` → dropout s.1 (2. sıra; 1. sıra GAN'ın kaynakçası);
     `card "dropout"` → 15 kart ("Dropout · YONTEM · deg 21"; "dropout neural network · MODEL · deg 14";
     "Dropout ile ince ayar · YONTEM" — co-adaptation ilişkisi kanıt metinli).
   - ml007: `card "mean network"` → **1 kart** ("mean network · YONTEM · deg 3 · dropout-preventing-co-adaptation";
     "Tüm gizli birimlerin bulunduğu, giden ağırlıkları yarıya indirilmiş test ağı" + geometric mean
     kanıtı); `entity "mean network"` → 1 varlık, 3 ilişki.
   - ml008: `card "masked language model"` → 1 kart (MLM tanımı + BERT ilişkileri); `search "Masked LM"`
     → bert s.3 (Fig. 1) ; s.4/s.12 tam metin doğrulaması yukarıda.
   - ml009: `search "BERT input representation"` → **1. [9.08] bert s.5**; `search "segment embeddings"`
     → bert s.5; `read bert… 5` Fig. 2 altyazısını ("sum of the token embeddings, the segmentation
     embeddings and the position embeddings") verir.
   - ml010: `card "bottleneck"` → **1 kart** ("Bottleneck tasarımı (3 katmanlı blok) · YONTEM · deg 4";
     "1×1, 3×3 ve 1×1 evrişimler…"; ResNet-50/101/152 KULLANIR ilişkileri); `search "bottleneck"` →
     1. [3.98] deep-residual-learning s.7; `search "identity shortcuts"` → s.2.
3. **Bilinen sınır (bu peteğin mevcut indeks özelliği):** `build_vector_index.py` satır 92 gereği
   `index\vector\*_all.meta.jsonl` içindeki `text` alanı **ilk 500 karaktere** kırpıktır (`t[:500]`);
   vektörler tam sayfa metninden hesaplanır ama `space_explore read` ve reranker/LLM'e giden pasaj
   500 karakterdir. Bu yüzden sayfa ortasındaki bazı ifadeler BM25 `search`'te ilk sıraya çıkmaz
   (ör. "model averaging", "mean network" aramaları başka sayfaya düşer) ve `space_explore read`
   sayfanın yalnız başını gösterir. Bu sorularda doğrulama **kart/varlık + cleaned md tam metni** ile
   yapıldı; LightRAG pencereleri ise tam sayfa metnini indeksler (bkz. §2–§3). `retrieval_full.md`
   yeniden üretilmedi (vektör indeksi değişmedi; eski rapor 3+3 soruyu kapsar).

---

## 2. LightRAG kurulumu (`index\lightrag`)

**Ortam / akış:** `KOVAN_SPACE=D:\kovan\spaces\makine-ogrenmesi` + `HF_HOME=D:/kovan/models/hf`,
`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`. `lightrag_ingest.build_rag()` (LightRAG **1.5.8**)
kullanıldı: `working_dir = <space>\index\lightrag`, LLM = `KovanLLM` (harness gateway, cost 0,
`llm_model_max_async=4`), embedding = shim `http://127.0.0.1:8787/v1/embeddings` (bge-m3, 1024d).
Shim ve gateway build öncesi probe ile doğrulandı (embed 1024d, LLM yanıtı "OK").

**Sürücü:** Repoya script eklenmedi; geçici sürücüler `%TEMP%\ivmex\lightrag_build_ml.py` (ilk koşu:
GAN tam + Dropout s.1-7) ve `%TEMP%\ivmex\lightrag_build_ml2.py` (kalan 4 makale, eval sorularının
tam olarak geçtiği sayfalara daraltılmış pencereler). `cleaned\<slug>\<slug>.md` sayfa işaretlerinden
seçilen sayfalar `<!-- s.N -->` işaretleri korunarak birleştirilip `rag.ainsert(...)` ile eklendi.

### 2.1 İndekslenen pencereler ve süreler

| Sıra | Makale (slug) | Sayfalar | Karakter | Chunk | Süre | Kümülatif varlık / ilişki | Gerekçe (eval soruları) |
|---:|---|---|---:|---:|---:|---|---|
| 1 | generative-adversarial-nets | s.1–9 (tam) | 29.179 | 7 | 546,5 sn | 296 / 452 | ml004 (s.3-5), ml005 (s.7) + bağlam |
| 2 | dropout-preventing-co-adaptation | s.1–7 | 18.228 | 4 | 364,8 sn | 440 / 716 | ml006 (s.1-2), ml007 (s.2) |
| 3 | adam-a-method-for-stochastic-optimization | s.2–5 | 15.713 | 4 | 383,9 sn | 557 / 918 | ml003 (s.2 Algorithm 1, s.3 bias correction, s.4-5) |
| 4 | bert-pre-training-of-deep-bidirectional-transformers | s.2, 4, 5, 12 | 17.237 | 4 | 223,7 sn | 753 / 1.198 | ml008 (s.4 + s.12), ml009 (s.4-5) |
| 5 | attention-is-all-you-need | s.4–6 | 9.254 | 2 | 203,5 sn | 825 / 1.295 | ml001 (s.4 scaled dot-product; s.5 multi-head; s.6 positional) |
| 6 | deep-residual-learning-for-image-recognition | s.2–3, 6–7 | 20.587 | 5 | 172,7 sn | **994 / 1.558** | ml002 (s.2-3), ml010 (s.6-7) |
| | **TOPLAM** | **31 / 85 sayfa** | **110.198** | **26** | **1.903,2 sn ≈ 31,7 dk** | **994 varlık · 1.558 ilişki** | 10/10 eval sorusunun cevap bölgesi kapsandı |

- Koşu 1 (17:25:14 başladı): GAN 546,5 sn + Dropout 364,8 sn = 911,3 sn; ardından 3. makaleye
  (Adam, tam s.1-5) geçilmişken süreyi kısaltmak için durduruldu (PID 48024). Yarım kalan Adam
  doküman kaydı (`doc-8ef8fb68…`, status `processing`) `kv_store_doc_status.json` ve
  `kv_store_full_docs.json`'dan temizlendi (0 stale chunk; `clean_stale_doc.py`).
- Koşu 2 (17:41:02–17:57:35): kalan 4 makale daraltılmış pencerelerle **991,9 sn**; son sayımlar
  6 doküman / 26 chunk / 994 varlık / 1.558 ilişki. Toplam duvar: 17:25:14 → 17:57:35 ≈ **32,4 dk**.
- LLM maliyeti: 48 LLM yanıt kaydı (`kv_store_llm_response_cache.json`, 1,46 MB). Çıkarım "cömert":
  26 chunk'tan 994 varlık + 1.558 ilişki (chunk başına ~38 varlık / 60 ilişki). Bir chunk'ta LLM
  format uyarısı görüldü (`doc-1a907f4a…-chunk-000: found 2/5 fields on RELATION 'Script:'~'N/A'`);
  chunk yine 35 varlık + 50 ilişki ile işlendi.

### 2.2 Son durum (`index\lightrag`, 24,8 MB)

| Dosya / ölçüm | Değer |
|---|---|
| `kv_store_doc_status.json` | 6 doküman, **6/6 `processed`** (sayfa aralıkları: GAN 7, Dropout 4, Adam 4, BERT 4, Attention 2, ResNet 5 chunk) |
| `kv_store_text_chunks.json` / `vdb_chunks.json` | **26 chunk** (1024d embedding) |
| `graph_chunk_entity_relation.graphml` | **994 düğüm (varlık) · 1.558 kenar (ilişki)** (1,16 MB) |
| `vdb_entities.json` / `vdb_relationships.json` | 994 varlık (8,12 MB) · 1.558 ilişki (12,71 MB) |
| `kv_store_full_entities.json` / `full_relations.json` | doc-bazlı atıf listeleri: 1.052 varlık adı / 1.559 ilişki çifti (dedupe öncesi) |
| `kv_store_llm_response_cache.json` | 48 kayıt (1,46 MB) |
| Toplam `index\lightrag` | **24,8 MB** |

Sorgu tarafı yükleme logu (fallback testi): graph 994 düğüm / 1.558 kenar, full_docs 6, text_chunks 26,
entity_chunks 994, relation_chunks 1.558, vdb_entities 994, vdb_relationships 1.558, vdb_chunks 26.

---

## 3. Fallback testi (LightRAG-fallback kanıtı)

Komut: `%TEMP%\ivmex\run_fallback_test.py` (`KOVAN_SPACE=makine-ogrenmesi`, shim + gateway açık,
HF offline). Toplam koşu 126,9 sn (ilk `retrieve` soğuk model yüklemesi 82,3 sn). Kayıt:
`%TEMP%\ivmex\fallback_test_sonuc.json`.

| Test | Soru | Etiket / motor | best_rr | Arama sn | Üretim sn | Toplam sn | Sonuç |
|---|---|---|---:|---:|---:|---:|---|
| `ask_hibrit` alan dışı #1 | "Fransız İhtilali'nin nedenleri nelerdir?" | `[MOTOR: RED — kaynak yetersiz]` | 0,0000175 | 82,3 | 6,2 | 96,4 | LightRAG: "…sağlanan bilgi kaynaklarında … herhangi bir bilgi bulunmamaktadır… yanıtlayamıyorum"; `lr_red_mi` → **RED** |
| `ask_hibrit` alan dışı #2 | "hava nasıl?" | `[MOTOR: RED — kaynak yetersiz]` | 0,0000294 | 0,6 | 5,5 | 8,6 | LightRAG: "sağlanan bağlamda hava durumuyla ilgili herhangi bir bilgi bulunmuyor… yanıtlayamıyorum" → **RED** |
| `lightrag_cevap` (doğrudan) | "GAN'de sabit G için optimal ayırıcı D*_G(x) nedir ve global minimum hangi değerde sağlanır?" | `[MOTOR: LightRAG-fallback (doğrudan sorgu)]` | — | — | 9,6 | 10,1 | Doğru: "Proposition 1 … D*_G(x) = p_data(x)/(p_data(x)+p_g(x)) … p_g = p_data iken D*_G = 1/2, C(G) = −log 4; C(G) = −log 4 + 2·JSD" |
| `lightrag_cevap` (doğrudan) | "Dropout makalesinde test zamanı kullanılan 'mean network' nedir ve nasıl elde edilir?" | `[MOTOR: LightRAG-fallback (doğrudan sorgu)]` | — | — | 11,0 | 11,9 | Doğru: "tüm gizli birimler var, giden ağırlıklar yarıya indirilir … 2^N olası ağın … geometrik ortalamasına tam eşdeğer" |

- `ask_hibrit` alan dışı sorularda `best_rr` ≈ 0 (eşik 0,15'in çok altı) → LightRAG'e düştü; LightRAG
  grafiğinde bu konular yok → kaynak yetersizliği retti → etiket **RED** (P4-A ret kalıpları Türkçe
  "bilgi bulunmamaktadır / yanıtlayamıyorum" ifadelerini yakaladı).
- Doğrudan `lightrag_cevap` çağrıları, indekslenen pencerelerden gelen bilgiyle (grafik + 26 chunk)
  alan içi soruların doğru yanıtlandığını gösterir; sorgu süreleri 10–12 sn.

---

## 4. `hybrid_ask.py --eval` — 10 soru, gerçek yönlendirme

> **Güncelleme (2026-12-22, 4. tur sonrası):** Bu bölümdeki koşu 2026-12-21/22'de varsayılan 0,15 eşiğiyle yapılmıştır (tarihsel). İkinci petek için ayrı eşik kalibrasyonu çalıştırıldı: `makine-ogrenmesi/outputs/logs/esik_kalibrasyon.json` → **önerilen eşik 0,03** (güvenli aralık [0,0034, 0,1847]). `hybrid_ask.etkin_esik()` ikinci petekte bu dosyayı okur; 0,03 ile ml008 (rr=0,0945) native'e döner (6 native + 4 fallback → 7 native + 3 fallback). Aşağıdaki "0,15" ifadeleri o günkü koşuya aittir.

Komut:

```powershell
$env:PYTHONIOENCODING='utf-8'; $env:HF_HOME='D:/kovan/models/hf'; $env:HF_HUB_OFFLINE='1'; $env:TRANSFORMERS_OFFLINE='1'
$env:KOVAN_SPACE='D:\kovan\spaces\makine-ogrenmesi'
& "D:/kovan/.venv/Scripts/python.exe" "C:\Users\108097\Desktop\KOVAN_2.0TEST\knowledge_space\runtime\scripts\hybrid_ask.py" --eval
```

Rapor: `D:\kovan\spaces\makine-ogrenmesi\outputs\testler\hibrit_eval.md` (34.725 bayt, 10 sorunun tam
cevaplarıyla). Başlık tablosu:

| Soru | Motor | En iyi rr | Arama sn | Üretim sn | Toplam sn |
|---|---|---:|---:|---:|---:|
| [ml001] Transformer'da scaled dot-product attention… | KOVAN-native | 0,31 | 37,5 | 20,27 | 58,4 |
| [ml002] ResNet'te artık (residual) öğrenme… | KOVAN-native | 0,41 | 0,3 | 28,97 | 29,5 |
| [ml003] Adam optimizasyonu momentum ile RMSProp… | KOVAN-native | 0,18 | 0,6 | 35,99 | 36,8 |
| [ml004] GAN'de sabit G için optimal ayırt edici… | KOVAN-native | 0,71 | 0,7 | 7,67 | 8,5 |
| [ml005] GAN 'Helvetica scenario' (mode collapse)… | **LightRAG-fallback** | 0,00 | 0,6 | 10,4 | 13,2 |
| [ml006] Dropout 'co-adaptation' ve model ortalaması… | **LightRAG-fallback** | 0,02 | 0,5 | 17,0 | 17,7 |
| [ml007] 'mean network' nasıl elde edilir… | **LightRAG-fallback** | 0,00 | 0,6 | 10,3 | 11,1 |
| [ml008] BERT Masked LM maskeleme prosedürü (oranlar)… | **LightRAG-fallback** | 0,09 | 0,5 | 16,5 | 18,0 |
| [ml009] BERT girdi temsili, [CLS]/[SEP]… | KOVAN-native | 0,76 | 0,5 | 13,77 | 14,4 |
| [ml010] ResNet bottleneck bloğu ve identity shortcut… | KOVAN-native | 0,34 | 0,4 | 27,98 | 28,6 |

**Fallback tetiklenen soru: 4/10 · RED: 0 · toplam süre: 236,2 sn (≈ 3,9 dk; ilk arama 37,5 sn soğuk
yükleme dahil).**

- Yönlendirme eşiği (0,15) temiz ayrıştı: native kalanlar 0,18–0,76; fallback'e düşenler 0,00–0,09.
  En sınırda olan ml003 (rr=0,18) native kaldı; ml008 (rr=0,09) fallback'e düştü.
- **Fallback cevaplarının kalitesi:** 4/4 doğru ve kaynaklı.
  - ml005: "Helvetica senaryosu … G'nin çok fazla z değerini aynı x'e çökertmesi … D'yi güncellemeden
    G'yi fazla eğitmemek … p_g(x)'in açık temsili yok" + bölüm 6 dezavantajları — beklenen cevapla uyumlu.
  - ml006: "0,5 olasılıkla rastgele ağdan çıkarır … co-adaptation'ı önler … model averaging'in çok
    verimli bir yolu … mean network (giden ağırlıklar yarıya) … 2^N ağın geometrik ortalaması" — uyumlu.
  - ml007: "tüm gizli birimler … giden ağırlıklar yarıya indirilir … 2^N olası ağın etiket
    dağılımlarının geometrik ortalaması" — uyumlu.
  - ml008: "%15 … %80 [MASK], %10 rastgele token, %10 değiştirilmeden … [MASK] ince ayarda görünmediği
    için uyumsuzluğu azaltmak …" — uyumlu.
- **Native cevaplarda görülen sınır:** 500 karakterlik chunk pasajı nedeniyle bazı native cevaplar
  dürüstçe "formül/gerekçe sağlanan parçada kesilmiş, doğrulanamadı" diyor (ör. ml001'de "neden √d_k"
  gerekçesi, ml010'da bottleneck iç düzeni). Fallback'e düşen 4 soruda LightRAG tam sayfa penceresini
  gördüğü için bu boşluk kapanıyor; yani iki motor bu petekte birbirini tamamlıyor.
- Not: `fallback` etiketi raporda "EVET (rr < 0.15)" olarak 4 soruda işaretli; diğer 6'sında "hayır".

---

## 5. Sınırlar

- **LightRAG kapsamı tüm makaleler değil, seçili pencerelerdir:** 85 sayfanın 31'i (110.198 /
  273.747 karakter ≈ %40). GAN tam (9/9); Dropout 7/18; Adam 4/15; BERT 4/16; Attention 3/15;
  ResNet 4/12. Pencereler dışındaki sayfalar (ör. Attention sonuç/ekler, ResNet deneysel ayrıntılar,
  Adam yakınsama analizi) LightRAG'de yoktur; bu konularda fallback ya RED verir ya eksik cevaplar.
- **LightRAG cevap atıfları** geneldir (referans listesi [1] kitap adı); KOVAN-native gibi `[K: kitap, s.X]`
  sayfa atfı vermez. Sayfa doğrulaması için `space_explore` veya `cleaned` md kullanılmalı.
- **İndeks maliyeti:** 6 pencere için ~32 dk LLM süresi (48 LLM yanıt kaydı); harness gateway'e bağımlı.
  İlk koşu yarıda kesilip yeniden başlatıldı (kalan 4 makale kısaltılmış pencerelerle); resume
  otomatik değil, yarım doküman kaydı elle temizlendi (`clean_stale_doc.py`) — LightRAG bu sürümde
  kesilen ainsert için temiz bir resume sunmuyor.
- **Graf gürültüsü:** LLM chunk başına çok sayıda varlık/ilişki çıkardı (994 / 1.558); isim
  varyantları olabilir. Bu turda norm/temizleme yapılmadı (kapsam dışı).
- **Petek katmanına dokunulmadı:** `cleaned/`, `sources/`, `index/vector`, `index/fact_cards`,
  `manifest.json`, `SPACE_GUIDE.md`, graf çıktıları değiştirilmedi; `retrieval_full.md` yeniden
  üretilmedi (eski 3+3 soru raporu duruyor). Yalnız `eval/questions.yaml`, `index/lightrag/*` ve
  `outputs/testler/hibrit_eval.md` yazıldı.
- **Eval seti hâlâ küçük:** 10 soru; 6 makale için dengeli ama 30–50 soru hedefinin altında.
  `kaynak_yer` insan doğrulaması bu turda cleaned md tam metin + space_explore ile yapıldı.

---

## 6. Bu iş paketinde `makine-ogrenmesi` içinde üretilen/değişen dosyalar

```
D:\kovan\spaces\makine-ogrenmesi\
  eval\questions.yaml                    (3 -> 10 soru; ml001-ml003 aynen, ml004-ml010 yeni)
  index\lightrag\*                       (YENİ: LightRAG 1.5.8 deposu; 24,8 MB: graphml, vdb_*, kv_store_*)
  outputs\testler\hibrit_eval.md         (YENİ: hybrid_ask.py --eval raporu; 10 soru, 4 fallback, 0 RED)
```

Geçici (repoda değil, `%TEMP%\ivmex\`): `val_yaml.py`, `verify_ml_eval.py`, `ml_eval_dogrulama.log`,
`lightrag_build_ml.py`, `lightrag_build_ml2.py`, `lightrag_ml_build*.log`, `clean_stale_doc.py`,
`lightrag_ozet.py`, `run_fallback_test.py`, `fallback_test_sonuc.json`, `fallback_test.out.log`,
`hybrid_eval_ml.out.log`.

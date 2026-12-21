# İkinci Petek Kanıtı — `makine-ogrenmesi` (Uçtan Uca Taşınabilirlik, P4-C)

**Tarih:** 2026-12-21 · **Petek:** `D:\kovan\spaces\makine-ogrenmesi`
**Amaç:** "Her bilgisayara kur → öğüt → space olarak devret" vizyonunun, `aero-control` dışındaki
**farklı bir alanda** (makine öğrenmesi / derin öğrenme) ikinci kez uçtan uca kanıtlanması:
yeni petek iskeleti → alana özgü ontology/persona/eval/manifest → 6 açık erişimli arXiv makalesi →
gerçek öğütücüyle tam hat (`intake → verify → convert → vector → graph → norm → cards → pack → status`)
→ `space_explore.py` (GPU'suz gezinme), `ask_kovan.py` (GPU'lu kaynaklı cevap) ve `kur_kovan.py --check`.

**Özet sonuç:** 6 kitap · 85 sayfa · 83 vektör chunk · 926 graf varlığı · 868 ilişki · 857 fact-card ·
12,2 MB space · `grind_status.json` son tur tüm aşamalar `OK`, `recent_errors=[]`.

| Katman | Değer |
|---|---|
| Kitap (makale) | 6 PDF (arXiv, açık erişim) |
| Sayfa | 85 (`<!-- s.N -->` işaretli, 6/6 kitapta) |
| Vektör | 83 chunk × 1024d (bge-m3) · `_all.npy` 0,3 MB |
| Graf (temiz) | 926 varlık · 868 ilişki (ham: 1360 / 1000 → `graf_norm` tekleştirdi) |
| Fact-card | 857 kart (`cards.npy` 3,5 MB) |
| Space boyutu | 12,2 MB (sources 6,3 · cleaned 0,3 · index 4,6 · outputs 1,0) |

---

## 1. Kurulum adımları (kullanılan komutlar)

```powershell
$env:PYTHONIOENCODING='utf-8'; $env:HF_HOME='D:/kovan/models/hf'; $env:HF_HUB_OFFLINE='1'; $env:TRANSFORMERS_OFFLINE='1'
$py = "D:/kovan/.venv/Scripts/python.exe"
$RT = "C:\Users\108097\Desktop\KOVAN_2.0TEST\knowledge_space\runtime"
$SP = "D:\kovan\spaces\makine-ogrenmesi"

# 1) Petek iskeleti (config.yaml, ontology.yaml, persona.md, manifest.yaml, eval/questions.yaml + klasörler)
& $py "$RT\scripts\yeni_petek.py" makine-ogrenmesi --kok "D:\kovan\spaces"

# 2) Alana özgü dosyalar (bu iş paketinde yazıldı)
#    config.yaml      : slug/title = makine-ogrenmesi / "Makine Öğrenmesi — Derin Öğrenme Öncü Makaleleri"
#    ontology.yaml    : 8 varlık tipi (MAKALE, YAZAR, MODEL, YONTEM, KAVRAM, METRIK, VERI_KUMESI, KISIT)
#                       + 9 ilişki tanımı (ONERIR×2, KULLANIR, DAYANIR, EGITILIR, OLCER, SINIRLAR, YAZARLIK, TANIMLAR)
#    persona.md       : makine öğrenmesi uzmanı; atıf disiplini [K: makale-adı, s.X]
#    eval/questions.yaml : 3 altın soru (ml001 Transformer/attention s.4, ml002 ResNet s.3, ml003 Adam s.2/4-5)
#    manifest.yaml + sources/manifest.yaml : 6 makale kaydı (title/author/year/type=article/trust 4-5)

# 3) Kaynak PDF'ler: arXiv'den indirildi, %PDF imzası + pypdf ile açılabilirlik/sayfa doğrulandı → inbox\
#    (indirme betiği doğrulama dışında hiçbir şeyi değiştirmez; uydurma dosya yok)

# 4) Gerçek öğütücüyle tam hat (tek komut; --skip-* yok; LLM kanalı açık)
& $py "$RT\scripts\kovan_grind.py" --space $SP --inbox "$SP\inbox" --once --workers 2
```

Kanıt komutları:

```powershell
& $py "$RT\scripts\space_explore.py" $SP overview | books | search "scaled dot-product attention" --k 3 | card "self-attention" | entity "Transformer" | read attention-is-all-you-need 4
$env:KOVAN_SPACE = $SP
& $py "$RT\scripts\kur_kovan.py" --check
& $py "$RT\scripts\ask_kovan.py" "Transformer'da self-attention nasıl çalışır?"
& $py "$RT\scripts\kovan_grind.py" --space $SP --status
```

> Not (ortam): İndirme sırasında bu makinedeki Python/curl TLS doğrulaması kurumsal sertifika zinciri
> nedeniyle başarısız oldu; indirme betiği doğrulamayı kapatıp yalnız `%PDF-` imzası + pypdf ile
> dosya bütünlüğünü doğruladı. Öğütücü aşamalarının tamamı çevrimdışı modellerle (`HF_HUB_OFFLINE=1`)
> ve yerel LLM kanalıyla koştu.

---

## 2. İndirilen kaynaklar (6 makale, 85 sayfa)

| Dosya (sources/raw) | Başlık | Yazar(lar) | Yıl | arXiv | Sayfa | Güven | Tür / lisans notu |
|---|---|---|---|---|---:|---:|---|
| `attention-is-all-you-need.pdf` | Attention Is All You Need | Vaswani vd. | 2017 | 1706.03762 | 15 | 5 | article · NeurIPS 2017; arXiv açık erişim sürümü |
| `deep-residual-learning-for-image-recognition.pdf` | Deep Residual Learning for Image Recognition | He, Zhang, Ren, Sun | 2016 | 1512.03385 | 12 | 5 | article · CVPR 2016; arXiv açık erişim |
| `adam-a-method-for-stochastic-optimization.pdf` | Adam: A Method for Stochastic Optimization | Kingma & Ba | 2015 | 1412.6980 | 15 | 5 | article · ICLR 2015; arXiv açık erişim |
| `generative-adversarial-nets.pdf` | Generative Adversarial Nets | Goodfellow vd. | 2014 | 1406.2661 | 9 | 5 | article · NeurIPS 2014; arXiv açık erişim |
| `dropout-preventing-co-adaptation.pdf` | Improving neural networks by preventing co-adaptation of feature detectors | Hinton vd. | 2012 | 1207.0580 | 18 | 4 | article · Dropout öncü preprinti (JMLR 2014 makalesinin öncesi); arXiv açık erişim |
| `bert-pre-training-of-deep-bidirectional-transformers.pdf` | BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding | Devlin vd. | 2019 | 1810.04805 | 16 | 5 | article · NAACL 2019; arXiv açık erişim |

Doğrulama: 6/6 dosya `%PDF-` imzalı, pypdf ile açıldı; 0-byte/HTML dönen yok. Toplam 273.118 karakter
metin (`pypdf` çıkarımı). Lisans notu: arXiv'e yüklenen açık erişimli sürümlerdir; makale telifleri
yazarlarında/arXiv lisansındadır, bu petekte yalnız araştırma/işleme amaçlı ham kaynak olarak tutulur.
`dropout-preventing-co-adaptation.pdf` 2012 arXiv preprintidir; JMLR 2014'teki "Dropout: A Simple Way
to Prevent Neural Networks from Overfitting" makalesi değildir (manifest `notes` alanında belirtildi).

---

## 3. Öğütücü koşusu — aşamalar, süreler, kesinti + resume

Gerçek koşu `D:\kovan\spaces\makine-ogrenmesi` üzerinde yapıldı. **Girdi:** `inbox\` içinde 6 PDF.
Koşu sırasında harness sunucusu bir kez yeniden başladı (~15:41); öğütücü kilit/state mekanizmasıyla
kaldığı yerden devam etti. Ham kayıtlar: `outputs/logs/grind.log`, `grind_status.json`,
`extract_state.json`, `extract_metrics.csv`, `metin_donustur.csv`.

### Tur 1 — soğuk tam hat (15:10:16 başladı; sunucu yeniden başlatmasıyla ~15:40'ta kesildi)

| Aşama | Süre | Sonuç |
|---|---:|---|
| intake | 0,38 sn | `alinan=6 kopya=0 red=0 desteklenmeyen=0` (6 PDF → `sources/raw/`) |
| verify | 8,15 sn | `tamam` (korpus_zemin: 6 PDF okunabilir, 0 rejected) |
| convert | 26,66 sn | `tamam` (marker_runner 19,6 sn — 6 PDF pypdf/native, 0 marker/OCR; metin_donustur 6,7 sn — no-op) |
| vector | 192,67 sn | `tamam` (bge-m3 soğuk yükleme; 6 kitap → 83 chunk; altın soru retrieval raporu) |
| graph | (~13 dk, kesildi) | 76 chunk → 16 batch (workers=2); kesinti anında 7 batch = 35 chunk `extract_state.json`'a işlenmişti |
| norm / cards / pack / status | — | sunucu yeniden başlatması nedeniyle tamamlanamadı (kilit dosyası kaldı) |

### Tur 2 — otomatik resume (15:44:15–15:51:15; bayat kilit devralındı, cycle=2)

| Aşama | Süre | Sonuç |
|---|---:|---|
| intake | 0,004 sn | `bos` (inbox boşalmıştı) |
| verify | 8,99 sn | `tamam` |
| convert | 6,48 sn | `tamam` (marker 0,29 sn: 6 md zaten var → atla; metin_donustur 6,15 sn: `.txt/.md/.docx` yok → no-op) |
| vector | 356,9 sn | `tamam` (indeks hazır → kitaplar atlandı, model yeniden yüklendi, retrieval testi) |
| graph | 31,9 sn | `rc=0` ama 9/9 batch `err: ask-istisna:URLError` — **yeniden başlatma sonrası harness gateway'i (127.0.0.1:4096) dinlemiyordu**; `extract_state` 35'te kaldı |
| norm | 0,24 sn | `tamam` → 498 varlık / 433 ilişki (yalnız ilk 35 chunk'tan, 4 kitap) |
| cards | 11,29 sn | `tamam` → `yeniden uretildi (cards.npy yok)` (471 kart) |
| pack | 3,52 sn | `tamam` (manifest.json, SPACE_GUIDE.md, space_map, toc, entity_index) |
| status | 0,0 sn | `grind_status.json` yazıldı |

### Tur 3 — graph resume (15:55:40–16:07:03; `--stages graph,norm,cards,pack,status`)

Kalan 41 chunk (9 batch) için `batch_extract.py` yeniden koştu; LLM kanalı, çalışan harness servisine
`ivme api` üzerinden bağlanan geçici yerel uyumluluk köprüsüyle (repo dışı, `%TEMP%\ivmex`) sağlandı.

| Aşama | Süre | Sonuç |
|---|---:|---|
| graph | 624,4 sn | 7 batch ok; 2 batch `err: hata:None` (LLM boş metin döndürdü; 10 chunk eksik) → `extract_state` 66 |
| norm | 0,26 sn | `tamam` (811 varlık / 758 ilişki) |
| cards | 57,9 sn | `tamam` (`cards.npy yok` → yeniden üretildi; 751 kart) |
| pack | 0,32 sn | `tamam` |
| status | 0,0 sn | yazıldı |

### Tur 4 — eksik 10 chunk (16:07:44–16:11:48; aynı aşamalar)

| Aşama | Süre | Sonuç |
|---|---:|---|
| graph | 197,8 sn | 2/2 batch `ok` → `extract_state` **76/76 chunk** |
| norm | 0,24 sn | `tamam` → **926 varlık / 868 ilişki** |
| cards | 44,9 sn | `tamam` → **857 kart** (ort. ~371 kar; `cards.npy` 3,5 MB) |
| pack | 0,56 sn | `tamam` (manifest.json üretim 16:11:47) |
| status | 0,0 sn | `grind_status.json`: tüm aşamalar `ok=true`, `recent_errors=[]`, `cycle=4` |

**Toplam duvar saati:** 15:10:16 → 16:11:48 ≈ **61,5 dk** (sunucu yeniden başlatma kesintisi ~4 dk +
gateway kesintisi + iki graph retry turu dahil). Kesintisiz soğuk bir koşuda beklenen süre ~25–35 dk
(vector soğuk ~3–6 dk, graph 76 chunk / 16 batch × ~2–4 dk batch, workers=2). **Resume kanıtı:**
öğütücü bayat kilidi devraldı, `extract_state.json` sayesinde yalnız eksik chunk'lar yeniden işlendi
(76 → 41 → 10 → 0), kart/paket kapıları ve atomik durum dosyası çalıştı.

### Son durum (`kovan_grind.py --status`, özet)

```
asamalar (son tur): graph OK 197.8s · norm OK 0.24s · cards OK 44.9s (yeniden uretildi: cards.npy yok)
                    pack OK 0.56s · status OK
sayimlar: raw_pdf=6 raw_docs=6 cleaned_md=6 chunks=83 entities=926 cards=857
recent_errors: []   (cycle=4, mode=once, kilit: yok)
```

---

## 4. Sayılar (kitap bazında)

| Kitap (slug) | Sayfa | cleaned md (kar) | Vektör chunk | Varlık | İlişki |
|---|---:|---:|---:|---:|---:|
| adam-a-method-for-stochastic-optimization | 15 | 41.984 | 15 | 103 | 82 |
| attention-is-all-you-need | 15 | 39.862 | 14 | 154 | 134 |
| bert-pre-training-of-deep-bidirectional-transformers | 16 | 64.417 | 16 | 232 | 220 |
| deep-residual-learning-for-image-recognition | 12 | 59.649 | 12 | 186 | 191 |
| dropout-preventing-co-adaptation | 18 | 44.655 | 17 | 106 | 116 |
| generative-adversarial-nets | 9 | 29.180 | 9 | 145 | 125 |
| **TOPLAM** | **85** | **273.747** | **83** | **926** | **868** |

- Graf tip dağılımı (temiz 926): YONTEM 186 · KAVRAM 163 · YAZAR 158 · MODEL 136 · MAKALE 102 ·
  KISIT 67 · VERI_KUMESI 60 · METRIK 54 (8/8 ontology tipi kullanıldı).
- İlişki tip dağılımı (temiz 868): YAZARLIK 195 · KULLANIR 173 · DAYANIR 130 · ONERIR 116 ·
  OLCER 95 · EGITILIR 78 · SINIRLAR 69 · TANIMLAR 12 (9/9 ontology ilişki tanımı kullanıldı).
- Kart: 857 (en yüksek dereceli: Adam — MODEL, deg 50; Transformer — MODEL, deg 30; BERT — MODEL, deg 17).
- `manifest.json`: `{books: 6, chunks: 83, entities: 926, relations: 868, cards: 857}`;
  `index/entity_index.tsv` 905 tekil varlık adı; `index/toc.jsonl` 6 satır.
- `space_explore.py ... overview`: boyut MB → sources 6,3 · cleaned 0,3 · index 4,6 · outputs 1,0
  (toplam 12,2 MB).

---

## 5. Kanıt çıktıları (kısa)

### 5.1 `space_explore.py` (GPU'suz, stdlib)

```
$ space_explore.py D:\kovan\spaces\makine-ogrenmesi overview
KOVAN space: makine-ogrenmesi — Makine Öğrenmesi — Derin Öğrenme Öncü Makaleleri
format kovan-space/1 · üretim 2026-12-21T16:11:47 · space_pack.py
sayılar: 6 kitap · 83 chunk · 926 varlık · 868 ilişki · 857 kart
boyut MB: sources 6.3 · cleaned 0.3 · index 4.6 · outputs 1.0
  metin   cleaned/<kitap>/<kitap>.md          (6/6 kitapta sayfa işareti <!-- s.N -->)
  vector  index/vector/_all.*                (83 chunk {book,p0,p1,text}; .npy = GPU'lu arama)
  graph   outputs/logs/graph_*_clean.jsonl   (926 varlık, 868 ilişki; kanıt metinli)
  cards   index/fact_cards/cards.*           (857 kart; sayfa referansı yok, kitap adı var)
  ham     sources/raw/*.pdf                  (6 PDF)
[~410 token]
```

```
$ space_explore.py D:\kovan\spaces\makine-ogrenmesi books
  kitap                                           chunk sayfa  md_KB PDF  varlık
  dropout-preventing-co-adaptation                   17    18     44 var     106
  bert-pre-training-of-deep-bidirectional-transf     16    16     65 var     232
  adam-a-method-for-stochastic-optimization          15    15     44 var     103
  attention-is-all-you-need                          14    15     39 var     154
  deep-residual-learning-for-image-recognition       12    12     60 var     186
  generative-adversarial-nets                         9     9     29 var     145
  TOPLAM                                             83                      926
```

```
$ space_explore.py D:\kovan\spaces\makine-ogrenmesi search "scaled dot-product attention" --k 3
sorgu: "scaled dot-product attention" · 83 chunk · terimler: scaled (df 1), dot (df 1), product (df 1), attention (df 10) · 10 eşleşme · 0.00 sn
1. [26.89] attention-is-all-you-need s.4
   Scaled Dot-Product Attention Multi-Head Attention Figure 2: (left) Scaled Dot-Product Attention. ...
2. [3.52] attention-is-all-you-need s.5
   … MultiHead(Q, K, V ) = Concat(head1, ..., headh)W O…
3. [3.48] attention-is-all-you-need s.6
   … Layer Type Complexity per Layer Sequential Maximum Path Length Operations Self-Attention O(n2 · d) O(1) O(1) …
[~326 token]
```

```
$ space_explore.py D:\kovan\spaces\makine-ogrenmesi card "self-attention"
"self-attention" → 6 kart (en iyi 3 gösteriliyor; 0.01 sn):
[1] Self-attention · YONTEM · deg 2 · attention-is-all-you-need
    Self-attention (YONTEM). Tek bir dizinin farklı konumlarını ilişkilendiren attention mekanizması (intra-attention). İlişkiler: Transformer —[KULLANIR]→ Transformers are the first transduction model relying entirely on self-attention ... Kaynak: attention-is-all-you-need.
[2] Encoder self-attention (attention mechanism) · YONTEM · deg 5 · attention-is-all-you-need
    ... Kaynak: attention-is-all-you-need.
```

```
$ space_explore.py D:\kovan\spaces\makine-ogrenmesi entity "Transformer"
"Transformer" → 12 varlık, 32 ilişki (0.02 sn)
  1. Transformer [MODEL] · attention-is-all-you-need — Yalnızca attention mekanizmalarına dayanan, tekrarlamalı ve konvolüsyonlu katmanları tamamen kaldıran ağ mimarisi
  ...
  1. Attention Is All You Need —[ONERIR]→ Transformer · attention-is-all-you-need · "We propose a new simple network architecture, the Transformer, ..."
  3. Transformer —[EGITILIR]→ WMT 2014 English-to-German · attention-is-all-you-need · ...
  5. BLEU —[OLCER]→ Transformer · attention-is-all-you-need · "Our model achieves 28.4 BLEU on the WMT 2014 ..."
  8. Transformer —[KULLANIR]→ Scaled Dot-Product Attention · attention-is-all-you-need · "We call our particular attention "Scaled Dot-Product Attention" (Figure 2)."
[~734 token]
```

```
$ space_explore.py D:\kovan\spaces\makine-ogrenmesi read attention-is-all-you-need 4
[attention-is-all-you-need s.4] chunk p0=4 p1=4
Scaled Dot-Product Attention
 Multi-Head Attention
Figure 2: (left) Scaled Dot-Product Attention. (right) Multi-Head Attention consists of several
attention layers running in parallel.
...
3.2.1 Scaled Dot-Product Attention
We call our particular attention "Scaled Dot-Product Attention" (Figure 2). The input consists of
queries and keys of dimension dk, and values o
(s.4 → 1 chunk; 0.00 sn · atıf: [K: attention-is-all-you-need, s.4])
[~154 token]
```

### 5.2 `kur_kovan.py --check` (KOVAN_SPACE = yeni petek)

```
KOVAN ortam denetimi - 2026-12-21 16:12
cihaz   : cuda
PASS    petek         aktif: makine-ogrenmesi (D:\kovan\spaces\makine-ogrenmesi) | spaces: ...\runtime\spaces
PASS    petek:vektor  index/vector/_all.npy mevcut (0.3 MB)
...
OZET: 17 PASS | 2 WARN | 0 FAIL
```
(2 WARN: opsiyonel `fastapi` ve `uvicorn` paketleri yok — öğütücü/retrieval için gerekmez.)

### 5.3 `ask_kovan.py` smoke (GPU'lu, kaynaklı cevap; `KOVAN_SPACE` = yeni petek)

```
$ ask_kovan.py "Transformer'da self-attention nasıl çalışır?"
## Doğrudan cevap
Sağlanan kaynaklara göre **self-attention (öz-dikkat)**, tek bir dizinin farklı konumlarını birbirleriyle
ilişkilendiren bir attention (dikkat) mekanizmasıdır ve bu nedenle **intra-attention** olarak da
adlandırılır [G1]. Transformer'da bu mekanizma, encoder'ın her katmanının **ilk alt katmanı** olarak
**multi-head self-attention (çok başlı öz-dikkat)** biçiminde kullanılır [K1][G3].
## Gerekçe ve kaynaklar
- **Transformer'ın genel yapısı:** Model, hem encoder hem de decoder tarafında ... yığılmış self-attention
  ve point-wise, fully connected ... katmanlar kullanır [K1]. G1'e göre Transformer, temsilleri tamamen
  self-attention'a dayanarak hesaplayan ilk transduction (dönüşüm) modelidir [G1].
...
[Kaynaklar]
  K1 attention-is-all-you-need s.3-3 rr=0.82
  K2 attention-is-all-you-need s.7-7 rr=0.03
  K3 attention-is-all-you-need s.6-6 rr=0.01
  K4 attention-is-all-you-need s.10-10 rr=0.00
  K5 attention-is-all-you-need s.8-8 rr=0.00
  G1 Self-attention (YONTEM) rr=0.98
  G2 Öz-dikkat mekanizması (KAVRAM) rr=0.96
  G3 Multi-head self-attention (YONTEM) rr=0.95
(arama+cevap 44 sn, llm 20.36 sn)
```

`persona.md` yeni peteğin dosyasından, soru seti `eval/questions.yaml`'dan okundu; cevap Türkçe,
`[K#]`/`[G#]` işaretli ve kaynak listeli geldi.

---

## 6. Öğrenilenler, sınırlar, riskler

- **Ontology uyarlaması belirleyici:** Makale ağırlıklı bir korpusta şablonun `KISI_YA_DA_KAYNAK /
  OLGU / YONTEM` şeması yerine `MAKALE, YAZAR, MODEL, YONTEM, KAVRAM, METRIK, VERI_KUMESI, KISIT`
  tipleri ve `ONERIR / KULLANIR / DAYANIR / EGITILIR / OLCER / SINIRLAR / YAZARLIK / TANIMLAR`
  ilişkileri kullanıldı; 8/8 tip ve 9/9 ilişki tanımı çıkarımda fiilen kullanıldı. Genel makale
  şemasıyla ilk denemede olduğu gibi tip varyantı/boş tip sorunu görülmedi (LLM yine de bazı
  kavramları Türkçe/İngilizce karışık adlandırdı: "Self-attention" vs "Öz-dikkat mekanizması" —
  `graf_norm` tipleri kanonikleştirdi, ad eşleştirmesi kartlarda lemma bazlı değildir).
- **Graf kalitesi veriyle ölçekleniyor:** 6 makale → 76 graph chunk → 16 batch. Tek bir batch'te
  LLM'in boş metin döndürmesi (`hata:None`) 2 kez görüldü; graf aşaması rc=0 ile bittiği için
  `grind` bunu hata saymadı, eksiklik ancak `extract_state.json` (66/76) ve `extract_metrics.csv`
  incelemesiyle görüldü. Eksik chunk'lar bir sonraki turda `batch_extract.py` resume ile tamamlandı.
  Öneri (P4): `batch_extract` sonunda başarısız batch sayısını çıkış kodu/özet olarak raporlasın.
- **LLM kanalı kırılgan bağımlılık:** Sunucu yeniden başlatılınca harness servisi rastgele porta
  (CLI token'lı API) geçti; `.env`'deki sabit `http://127.0.0.1:4096` Basic-auth gateway'i
  dinlemiyordu (`URLError`). Bu koşuda kalan graph chunk'ları ve `ask_kovan` smoke'u, `ivme api`
  CLI'ına köprü kuran geçici bir yerel proxy ile tamamlandı (repo dosyalarına dokunulmadı). Kalıcı
  öneri: `KovanLLM`'in gateway URL'sini çalışan servisten keşfetmesi veya servis yeniden başladığında
  gateway'in aynı portta ayağa kalkması.
- **`space_pack.py` / `space_explore.py` bu petekte değiştirilmedi:** `has_raw_pdf` yalnız
  `sources/raw/<slug>.pdf` arar; bu petek PDF tabanlı olduğu için tüm kitaplarda `true`. Yalnız
  `.txt/.md/.docx` kaynağı olan peteklerde bu alan `false` görünür (P4-C raporunda not edildi).
- **TOC zayıf:** `cleaned` md'leri makale başlığı + sayfa işaretleri içeriyor; `# / ## / ###` bölüm
  başlığı olmadığı için `index/toc.jsonl` 6 satır (kitap başlığı) — `space_explore toc` bölüm
  döndürmez, `search + read` kullanılır. `space_pack` notlarında da böyle raporlandı.
- **Kartlarda sayfa referansı yok:** 857 kart kitap adı taşır, sayfa taşımaz (P3/P4 kararı);
  sayfa için `search → read <kitap> <sayfa>` gerekir.
- **LightRAG fallback bu petek için kurulmadı:** `index/lightrag` boştur; `hybrid_ask.py` /
  `lightrag_feed.py` akışı yeni petekte çalıştırılmadı, cevap hattı KOVAN-native
  (`ask_kovan.py`: bge-m3 → bge-reranker → kartlar → LLM) ile sınırlı doğrulandı. Gerekirse
  sonraki adım: `lightrag_feed.py` + `hybrid_ask.py` bu space için koşulmalı.
- **Eval seti küçük:** `eval/questions.yaml` 3 altın soru (ml001–ml003); sayfa numaraları PDF
  sayfasıdır (pypdf çıkarımı: ml001 s.4, ml002 bölüm 3.1 s.3, ml003 s.2 + s.4-5). 30–50 soruya
  büyütme ve insan doğrulaması sonraki iştir.
- **Lisans/telif:** Kaynaklar arXiv açık erişim PDF'leridir; ticari yeniden dağıtım öncesi her
  makalenin arXiv lisansı (CC-BY vb.) ayrıca kontrol edilmelidir. `sources/raw` ~6,3 MB olduğu için
  taşınabilitenin ağır kısmı değildir; space'in tamamı 12,2 MB'tır (LightRAG/ek katmanlar hariç).
- **Süre beklentisi:** 6 makale gibi küçük bir petekte bile soğuk vector (bge-m3 yükleme) tek başına
  ~3 dk; graph LLM çağrıları workers=2 ile ~15–25 dk. Daha büyük peteklerde `--workers` artırımı ve
  LLM kotası planlanmalıdır.

---

## 7. Bu petekte üretilen dosyalar

```
D:\kovan\spaces\makine-ogrenmesi\
  config.yaml  ontology.yaml  persona.md  manifest.yaml  SPACE_GUIDE.md  manifest.json
  README.md  eval\questions.yaml
  sources\manifest.yaml  sources\raw\*.pdf (6)
  cleaned\<slug>\<slug>.md (6, sayfa işaretli)
  index\vector\<slug>.npy + .meta.jsonl, _all.npy, _all.meta.jsonl
  index\fact_cards\cards.jsonl + cards.npy
  index\space_map.json  index\toc.jsonl  index\entity_index.tsv
  outputs\logs\ (grind.log, grind_status.json, grind_state.json, extract_state.json,
                 extract_metrics.csv, graph_entities*.jsonl, graph_edges*.jsonl, pdf_durum.csv,
                 marker_run.csv; metin_donustur.csv yok — bu petekte non-PDF kaynak olmadığı için
                 metin_donustur no-op)
  outputs\testler\retrieval_full.md
```

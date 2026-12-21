# KOVAN A1 — Kart Verisi: Tüm Varlıklar, float16, Kart→Sayfa Eşlemesi (2026-12-21)

**Space:** `D:\kovan\spaces\aero-control` · **Runtime:** `runtime/` · **Durum:** tamamlandı, yeni testler 29/29 OK, tam suite 156/156 OK.

Bu iş paketinde (3. tur, A1) fact-card üretimi tüm graf varlıklarını kapsayacak şekilde genişletildi,
`cards.npy` float16 kaydedildi, kart→sayfa yan dosyası (`cards.pages.tsv`) üretildi ve `space_explore.py card`
sayfa önerisi göstermeye başladı. Kart şeması (`{name,type,text,books,deg}`) ve mevcut 82.947 kartın formülü/içeriği
korundu; `cards.pages.tsv` kart metnine ve embedding'e dokunmaz.

---

## 1. Özet — öncesi / sonrası

| Ölçüt | Önce | Sonra |
|---|---|---|
| Varlık kaydı (`graph_entities_clean.jsonl`) | 88.000 | 88.000 (değişmedi) |
| Tekil ad anahtarı (`name.lower()`) | 86.171 | 86.171 (değişmedi) |
| Kart (`cards.jsonl` satır) | 82.947 | **86.171** (+3.224) |
| Kartsız kalan varlık anahtarı | 3.224 (3.225 kayıt) | **0** |
| Kartların kapsadığı varlık kaydı | 84.775 / 88.000 | **88.000 / 88.000** |
| `cards.jsonl` boyut / sha256 (ilk 16) | 42.500.667 bayt · `531f561e983a01c4` | 43.341.297 bayt · `75a5862596b5938e` |
| `cards.npy` biçim | (82.947, 1024) **float32** | **(86.171, 1024) float16** |
| `cards.npy` boyut | 339.751.040 bayt (324,0 MiB) | **176.478.336 bayt (168,3 MiB)** — −163,3 MB (%48,1 küçük) |
| NaN / Inf / ortalama satır normu | — | 0 / 0 / 1,00000 |
| Kart metni uzunluk (min / ort / maks) | ort 361 kar | 57 / 351 / 1.290 kar |
| `deg == 0` / `deg >= 1` kart | 11.387 / 71.560 | 14.611 / 71.560 |
| `index/fact_cards/cards.pages.tsv` | yok | **66.448 satır + başlık · 5.951.110 bayt (5,7 MiB)** |
| Sayfa önerisi olan kart | — | **65.783 / 86.171 (%76,3)** |
| `ask_kovan.retrieve_cards` | `E @ qv` (float32) | float16 mmap + blok blok float32 (`_card_sims`) |
| `space_explore.py card` | yalnız kitap adı; "sayfa referansı yok" notu | `cards.pages.tsv` varsa kart altında `sayfa: ...` satırı |
| `manifest.json` kart sayısı / index MB | 82.947 · 812,7 MB | **86.171 · 663,5 MB** (`space_pack.py` yeniden koşuldu) |

`index/toc.jsonl` (164.338 bayt) ve `index/entity_index.tsv` (12.384.896 bayt) `space_pack.py` koşusundan sonra
yedekle **bayt bayt aynı** (sha256 eşit). `cards.pages.tsv` sha256: `B5213904674B71421EC185E247B16C2FC591C5F51E8FD07CB1310BF9C669F6D0`.

### 1.1 Kart sayısı neden 88.000 değil 86.171?

Denetim raporundaki "5.053 varlığın kartı yok" sayısı `88.000 − 82.947` çıkarmasından gelir; ancak mevcut
`build_fact_cards.py` varlıkları `name.lower()` ile gruplar (aynı adın büyük/küçük harf varyantları tek kartta):
88.000 kayıt → **86.171 tekil anahtar**. Eski seçim süzgeci (`deg >= 1 veya açıklama >= 40 kar`) bu 86.171 anahtarın
**3.224'ünü** dışarıda bırakmıştı (88.000 − 82.947 = 5.053'ün 1.829'u, 1.604 anahtarın altında zaten kartı olan
varyant kayıtlardır: ör. `Phugoid`/`phugoid`, `Statik stabilite`/`Statik Stabilite`).

Bu iş paketinde süzgeç kaldırıldı → **82.947 eski kart + 3.224 yeni kart = 86.171 kart**; 88.000 kaydın tamamı
bir kartla temsil edilir (1.604 anahtar, 3.433 kaydı tek kartında gruplar; 1.829 kayıt kartını kardeş kaydıyla paylaşır).
88.000 satırlık birebir kart listesi ancak bu 1.604 kartı bölmekle (mevcut kartların %1,9'unun içeriğini değiştirmekle)
mümkün olurdu; "mevcut 82.947 kartı koru, yalnız dışarıda kalanları ekle" kuralı gereği yapılmadı.

---

## 2. `build_fact_cards.py` değişiklikleri

- **Seçim:** `if deg == 0 and len(dtext) < 40: continue` satırı kaldırıldı; her `name.lower()` anahtarı kart olur.
- **Korunan formül:** ad = en sık varyant, tip = en sık tip, açıklama = ilk 2 açıklama `" | "` ile (≤ 260 kar),
  `deg` = uçta geçen kenar sayısı, en fazla 5 ilişki (kanıtlılar önce, `—[TIP]→ kanıt` ≤ 110 kar, tekrar atma aynı),
  kitaplar = en sık 3 kitap `", "` ile, sıralama = `-(deg*2 + min(len(text),400)/50), name.lower()`.
- **Kartsız varlıkların metni** (örnekler):
  - açıklamalı: `Upwash (OLGU_KOSUL). Yukarı akım. Kaynak: understanding-flight.`
  - kısa açıklamalı: `Yalnız kısa (OLGU_KOSUL). kısa açıklama. Kaynak: book-a.`
  - açıklamasız: `Açıklamasız (OLCU_BIRIM). Kaynak: book-c.` · kitap da yoksa: `Issız (?).` (ad + tip)
  - eklenen 3.224 kartın tamamı `deg == 0`; metin uzunlukları 57 / 106 / 232 (min/ort/maks).
- **`save_card_vectors(path, E)` + `EMB_DTYPE = np.float16`:** `cards.npy` float16 yazılır; `main()` çıktısı
  `embedding: (86171, 1024) dtype float16 | 168.3 MB | NaN 0 | ...` ve satır eşitliği doğrulaması basar.
- `build_cards(..., logs_dir=None)` testler için isteğe bağlı klasör parametresi aldı; `load_jsonl` dosyayı `with` ile kapatır.
- **Gerçek koşu:** bge-m3, RTX 4070 SUPER, `max_seq_length=512`, `batch_size=64`, normalize; encode **588 sn**,
  toplam **620 sn** (model yükleme ~9 sn, paylaşımlı GPU). Çıktı: 86.171 satır `cards.jsonl`, `(86.171, 1024) float16` npy.

**Eski kartların korunumu (kuru doğrulama + canlı doğrulama):** eski 82.947 kartın tamamı yeni dosyada aynı
`name.lower()` anahtarıyla var; **ad / tip / metin / deg 82.947/82.947 birebir aynı**. `books` alanı 82.017 kartta
birebir aynı; 930 kartta yalnız boşluk farkı var: eski dosyada önceki bir rename yamasının bıraktığı
`"kitap-a,    kitap-b"` artığı, taze üretimde `"kitap-a, kitap-b"` oldu (metin aynı, `text` etkilenmedi).
Eski dosyanın satır sırası formül sırasıyla birebir örtüşmüyordu (3.473 komşu çift formül sırasına aykırıydı);
yeni dosya formül sırasına göre deterministik sıralıdır.

---

## 3. float16 gerekçesi ve kalite kontrolü

- **Gerekçe:** `cards.npy` 82.947 × 1024 float32 = 324 MiB idi; tüm kart vektörlerini belleğe/GPU'ya almadan mmap
  ile aramada float16 yarıya indirir (168,3 MiB; 86.171 satırla birlikte net −163 MB). Vektörler L2-normalize ve
  değerler `[-1, 1]` aralığında olduğundan float16 yuvarlama hatası küçüktür; nihai sıralamayı cross-encoder
  reranker yapar, eşik 0.05 reranker skoruna uygulanır.
- **Depolama ölçümü:** aynı 80 kart metni modelle yeniden float32 encode edilip `cards.npy`'deki float16 satırlarla
  karşılaştırıldı: kosinüs **ort 1,0000000 · min 0,9999999**; eleman başına max |fark| 0,000117 (ort 4,2e-6).
- **Bütünlük:** 86.171 satır × 1024; NaN **0**, Inf **0**; ortalama satır normu 1,00000 (örnekler 0,99998–1,00003);
  ilk 86.171 satırın tamamı float16; `cards.jsonl` satır sayısı = `cards.npy` satır sayısı (86.171).
- **GPU smoke (`ask_kovan.retrieve_cards`, gerçek space, eşik 0.05):** model yükleme embedding 9 sn + reranker 13 sn;
  sorgu başına 2 çağrı (esik 0.05 ve 0.0) 0,5–1,0 sn.

| Soru | Eşik 0.05 ile dönen top-3 (isim · tip · rerank skoru) | Ham top-3 (esik 0.0) | Eleme |
|---|---|---|---|
| "Phugoid modu nedir?" | 1. **Phugoid modu** · DINAMIK_MOD · **0.9958** · 2. **Phugoid mode (σph ± iωph)** · DONGU_YAPISI · **0.9948** · 3. **Phugoid (uzun periyotlu yunuslama modu)** · DINAMIK_MOD · **0.9944** | aynı 3 kart | yok (hepsi ≥ 0.05) |
| "Kalman filtresinde Q ve R matrisleri" | 1. **Q ve R spektral yoğunluk matrisleri** · OLGU_KOSUL · **0.9899** · 2. **Kalman Filtre Ayarlama (Tuning)** · KONTROL_YONTEMI · **0.9755** · 3. **Ölçüm Parametreleri (H, R)** · OLCU_BIRIM · **0.9671** | aynı 3 kart | yok |
| "Fransız İhtilali'nin nedenleri nelerdir?" (alan dışı) | **0 kart** | Açık Kapak/Zayıf Mürettebat Disiplini Koşulu 0.0007 · Haberleşme Karartması 0.0002 · İç hatlara hava baskını 0.0001 | 3/3 elendi (< 0.05) |

İlk iki soruda top-3 kartlar doğrudan konuyla ilgili; alan dışı soruda tüm skorlar 0.05'in çok altında kalıp
eşik tarafından elendi. (Kartlar Türkçe özet içerir; Türkçe soruların eşleşmesi bu sayede güçlü.)

---

## 4. `ask_kovan.py` float16 uyumu

- `_cards_data()` değişmedi (mmap ile `cards.npy` + `cards.jsonl`; float16 veya eski float32 kabul eder); açık dosya
  `with` ile kapatılır. Docstring float16'yı belirtir.
- Yeni `_card_sims(E, qv, chunk=8192)`: `cards.npy`'yi 8.192 satırlık bloklarla `float32`'ye çevirip `blk @ qv` yapar,
  sonucu `float32` vektör olarak döndürür (float16 mmap tümüyle float32'ye kopyalanmaz; float32 npy'de de aynı sonuç).
- `retrieve_cards()` yalnız `sims = _card_sims(E, qv)` satırıyla değişti; ön-seçim (cand=12), rerank, `top_k=3`,
  `esik=0.05` davranışı aynı. `retrieve()` (chunk araması, `_all.npy`) ve `answer()` / `run_one()` **değişmedi**.

---

## 5. Kart→sayfa yan dosyası (`scripts/kart_sayfa.py` → `index/fact_cards/cards.pages.tsv`)

**Kullanım:** `python scripts/kart_sayfa.py <space_kökü>` — yalnız stdlib (GPU/torch/numpy yok); gerçek space'te **2,1–2,3 sn**.

**Girdi:** `outputs/logs/graph_edges_clean.jsonl` (fiziksel satır sırası = `edge_idx`), `index/edge_pages.tsv`
(`kanit_sayfa.py`: `edge_idx, book, page, match_len`; yalnız `page > 0` satırları), `outputs/logs/graph_entities_clean.jsonl`
(görünen ad + tip için; yoksa kenar uçları kullanılır).

**Algoritma:**
1. Adlar `kanit_sayfa.py`'deki Türkçe-duyarlı `fold` ile eşlenir (`Uçak == ucak == UÇAK`; `fold` doğrudan
   `kanit_sayfa`'dan import edilir). Satır başına tek anahtar (fold) vardır. `name` en sık görünen varyanttır
   (eşitlikte diakritikli, sonra alfabetik), `type` en sık tiptir; entity kaydı olmayan kenar uçlarında tip `?`.
2. Kenar dosyası fiziksel satır sırasıyla okunur; `edge_idx` için `edge_pages.tsv`'de sayfa varsa o kenarın
   `from` ve `to` uçlarına `(kitap, sayfa)` çifti için **1 oy** yazılır (self-loop tek oy; `match_len` toplamı
   eşitlik bozmada kullanılır).
3. Sıralama: oy sayısı azalan → toplam `match_len` azalan → kitap adı → sayfa. En iyi **6 çift**; `pages` hücresi
   **220 karakteri** geçmeyecek şekilde sıradan eklenir (en az 1 çift yazılır).
4. En az bir sayfa çifti olan adlar yazılır (sayfası bulunamayanlar satır almaz); satırlar fold anahtarına göre sıralı,
   yazım atomiktir (`.tmp` → `replace`), deterministiktir (iki koşu aynı baytlar).

**Biçim (TSV, UTF-8, LF):** başlık `name\ttype\tpages`; `pages = kitap:s.N,kitap:s.N,...` (virgülle, tekrarsız).
Lookup **`fold(name)`** iledir (`space_explore.py card` kart adını `fold(clean_text(name))` yapıp arar).
Örnek satırlar:

```text
name	type	pages
Phugoid	DINAMIK_MOD	synthesis-of-subsonic-airplane-design:s.78,flight-dynamics-principles:s.169,flight-dynamics-principles:s.148,flight-dynamics-principles:s.195,atmospheric-and-space-flight-dynamics:s.410
Phugoid modu	DINAMIK_MOD	flight-dynamics:s.299,helicopter-flight-dynamics:s.297,helicopter-flight-dynamics:s.296,dynamics-of-atmospheric-flight:s.242,airplane-performance-stability-and-control:s.669,atmospheric-and-space-flight-dynamics:s.388
Uçak	UCUS_ARACI	dynamics-of-atmospheric-flight:s.105,flight-vehicle-aerodynamics:s.152,synthesis-of-subsonic-airplane-design:s.388,tactical-and-strategic-missile-guidance:s.363,understanding-flight:s.42
```

**Kapsam istatistiği (gerçek space):**

| Ölçüt | Değer |
|---|---:|
| Kenar / sayfalı kenar (`edge_pages.tsv`) | 65.873 / 58.310 (%88,5) |
| Ad sözlüğü (fold; entity + kenar uçları) | 86.887 |
| `cards.pages.tsv` satırı (sayfası bulunan ad) | **66.448 (%76,5)** — 46 kitaptan sayfa önerisi |
| Kartlardaki fold anahtarı | 85.823 |
| `cards.pages.tsv` satırı olup kart fold anahtarında olmayan (yalnız kenar ucu) | 984 |
| Toplam çift | 86.862 (ad başına ort. 1,31) |
| Çift sayısı dağılımı | 1: 52.742 · 2: 10.161 · 3: 1.825 · 4: 764 · 5: 469 · 6: 487 |
| `pages` hücresi en uzun | 220 kar |
| **Sayfası bulunan kart** | **65.783 / 86.171 (%76,3)** |
| — `deg >= 1` / `deg == 0` (fold paylaşımıyla) | 65.708 / 75 |
| Sayfası bulunmayan kart | 20.388 (14.536'sı ilişkisiz `deg == 0`; 5.852'si `deg >= 1` ama kenar kanıtı sayfaya eşleşmemiş) |
| Dosya | 66.449 satır (başlık dahil) · 5.951.110 bayt (5.811,6 KB) · koşu 2,1–2,3 sn |

Not: 3.224 yeni eklenen kartın tamamı `deg == 0` olduğundan sayfa önerisi almaz (75 `deg == 0` kart, aynı fold
anahtarını paylaştığı başka bir kartın sayfalarını görür). Sayfa önerileri `edge_pages.tsv`'deki kanıt→sayfa
eşlemesine dayanır; yanlış/eksik eşleme riski `veri_onarimi.md` §6'daki sınırlarla aynıdır.

---

## 6. `space_explore.py card` sayfa gösterimi

- Yeni `load_card_pages(space)`: `index/fact_cards/cards.pages.tsv` varsa `{fold(ad): [(kitap, sayfa), ...]}`;
  dosya yoksa `{}` → **çıktı eski davranışla birebir aynı** (eski not dahil). Bozuk satır/sayfa atlanır, aynı çift tekilleşir.
- Yeni `format_card_pages(pairs)`: kitapları ilk görülme sırasına göre gruplar → `sayfa: kitap s.174, s.180 · kitap2 s.12`;
  satır `CARD_PAGE_LINE_CHARS = 160` karaktere kırpılır (`…`).
- `cmd_card` arama/sıralama mantığı **değişmedi**; `card_pages` doluysa her eşleşen kartın metninden sonra
  `    sayfa: ...` satırı eklenir, sonda not `not: sayfa önerileri kanıt→sayfa eşlemesinden (cards.pages.tsv; en sık sayfa önce); tam metin için read <kitap> <sayfa>.`
  olur. `per_text` bütçesinden `CARD_PAGE_LINE_CHARS + 6` düşülür (varsayılan 1200 token'da per_text yine 1100);
  `finish()` `--max-tokens` sınırını kesin uygular.
- `entity`, `search`, `read`, `toc`, `books`, `stats`, `overview` komutlarına dokunulmadı.

Gerçek çıktı (`space_explore.py D:\kovan\spaces\aero-control card "Phugoid"`, 954 token, 1,63 sn):

```text
"Phugoid" → 84 kart (en iyi 3 gösteriliyor; 1.63 sn):
[1] Phugoid · DINAMIK_MOD · deg 20 · flight-dynamics-principles, synthesis-of-subsonic-airplane-design
    Phugoid (DINAMIK_MOD). Uzun dönem boyunasal uçuş dinamiği modu (ζp, ωp ile tanımlanır) | Uzun periyotlu boyuna salınım döngüsü; … Kaynak: flight-dynamics-principles, synthesis-of-subsonic-airplane-design.
    sayfa: synthesis-of-subsonic-airplane-design s.78 · flight-dynamics-principles s.169, s.148, s.195 · atmospheric-and-space-flight-dynamics s.410
[2] Phugoid modu · DINAMIK_MOD · deg 78 · flight-dynamics-principles, dynamics-of-atmospheric-flight
    Phugoid modu (DINAMIK_MOD). Karakteristik polinomun düşük frekanslı boyuna stabilite modu | … Kaynak: flight-dynamics-principles, dynamics-of-atmospheric-flight.
    sayfa: flight-dynamics s.299 · helicopter-flight-dynamics s.297, s.296 · dynamics-of-atmospheric-flight s.242 · airplane-performance-stability-and-control s.669 · atm…
[3] Phugoid mode · DINAMIK_MOD · deg 25 · flight-dynamics-principles, helicopter-flight-dynamics
    Phugoid mode (DINAMIK_MOD). Uzlamalı uzun periyot modu, ζp=0.0532, ωp=0.145 rad/s | … Kaynak: flight-dynamics-principles, helicopter-flight-dynamics.
    sayfa: atmospheric-and-space-flight-dynamics s.317, s.444, s.308, s.347 · flight-dynamics-principles s.310
not: sayfa önerileri kanıt→sayfa eşlemesinden (cards.pages.tsv; en sık sayfa önce); tam metin için read <kitap> <sayfa>.
[~954 token]
```

`card "Kalman filtresi" --max-tokens 260` → 247 token, `... [kırpıldı — --max-tokens 260 ...]`; `entity "Phugoid"`
çıktısı eski biçimde (88 varlık, 20 ilişki, sayfa gösterimi `edge_pages.tsv`'den) çalışmaya devam ediyor.

---

## 7. Paket (`space_pack.py`) ve space dosyaları

`python scripts/space_pack.py D:\kovan\spaces\aero-control` (6,8 sn, `generated_at` 2026-12-21T17:49:27):

- `manifest.json`: `counts = {books 46, chunks 22.298, entities 88.000, relations 65.873, cards 86.171}`;
  `sizes_mb = {sources 1731.9, cleaned 51.9, index 663.5, outputs 89.4}` (önce index 812,7).
- `index/toc.jsonl` ve `index/entity_index.tsv`: yedekle **bayt bayt aynı** (sha256 eşit; 164.338 / 12.384.896 bayt).
- `index/space_map.json` 24.585 bayt, `manifest.json` 10.067 bayt, `SPACE_GUIDE.md` 4.157 bayt, `README.md` 2.079 bayt
  (kart sayısı 86.171; boyutlar güncel).
- `overview` çıktısı: `46 kitap · 22.298 chunk · 88.000 varlık · 65.873 ilişki · 86.171 kart`; `index 663.5` MB.

**Bilinen doküman artığı (bu iş paketinin dosya kapsamı dışında):** `space_pack.py` ve
`templates/SPACE_GUIDE.template.md` sabit metinlerinde kartlar için "sayfa referansı yok" ifadesi geçer
(`manifest.json` `notes`, `index/space_map.json` `layers.cards.what` / `tips`, `SPACE_GUIDE.md` ve `README.md`
kart satırı; `space_explore.py overview` çıktısındaki kart satırı da sabittir). Bu dosyalar A1'in yazma kapsamı
dışında bırakıldığı için değiştirilmedi; kart sayısı/boyutlar doğru, yalnız bu açıklama cümlesi eskidir.
`cards.pages.tsv` varlığında kart sayfa önerisi `card` komutuyla gelir.

---

## 8. Testler

- **Yeni:** `tests/test_kart_sayfa.py` (14 test) — `load_edge_pages` ayrıştırma; `build_card_pages`: TSV başlık/satırlar,
  fold birleştirme (`Uçak/Ucak`), self-loop tek oy, oy/match_len sıralaması, `max_pairs`/`max_chars`, kart kapsama
  istatistiği, özel yollar, deterministlik (idempotent bayt), eksik dosya hataları, `main()` rc 0/1/2;
  `space_explore card`: `cards.pages.tsv` yokken eski çıktı birebir, varken kart altında `sayfa:` satırı (yalnız
  eşleşen kartta), fold lookup, sıralamanın değişmediği, dosya silinince eski çıktı, `--max-tokens` bütçesi,
  `load_card_pages`/`format_card_pages` birimleri.
- **Yeni:** `tests/test_fact_cards.py` (15 test) — `build_cards`: tüm varlıklar (süzgeç yok), şema
  `{name,type,text,books,deg}`, kısa açıklamalı/açıklamasız/ilişkisiz kart metinleri, `name.lower()` gruplama,
  ilişki biçimi + self-loop derecesi, sıralama formülü + determinizm, açıklama/kitap sınırları; `save_card_vectors`
  float16 dtype/boyut/roundtrip; `main --limit` (embedding atlanır); `ask_kovan._card_sims` float16 mmap ↔ float32
  (blok sınırı dahil), `_cards_data` + `retrieve_cards` sahte modelle float16 npy üzerinde eşik 0.05 / sıra / top_k,
  eski float32 npy uyumu, eksik dosyada boş liste.
- `python -m unittest tests.test_kart_sayfa tests.test_fact_cards -v` → **Ran 29 tests — OK** (boşta 2,3 sn; yüklü makinede 52,5 sn).
- `python -m unittest discover -s tests` (runtime kökünde; diğer ajanların `test_batch_extract`, `test_grinder`,
  `test_kovan_llm` vb. dahil) → **Ran 156 tests — OK** (iki koşu: 30,0 sn ve 144,4 sn; ikinci koşu diğer ajan yükü altında).

---

## 9. Değiştirilen / eklenen dosyalar

**Repo (`knowledge_space/runtime`):**

| Dosya | İşlem |
|---|---|
| `scripts\build_fact_cards.py` | Süzgeç kaldırıldı (tüm varlıklar); `logs_dir` parametresi; `save_card_vectors` + `EMB_DTYPE = float16`; docstring/çıktı güncellendi; `load_jsonl` `with` |
| `scripts\ask_kovan.py` | Yalnız kart yükleme/float16 uyumu: `_card_sims` (blok blok float32), `retrieve_cards` bunu kullanır, `_cards_data` docstring + `with`; `retrieve()` değişmedi |
| `scripts\kart_sayfa.py` | **YENİ** — kart→sayfa yan dosyası üretici (stdlib) |
| `scripts\space_explore.py` | Yalnız `card`: `load_card_pages`, `format_card_pages`, `CARD_PAGE_LINE_CHARS`, `cmd_card` sayfa satırı + koşullu not; docstring/USAGE satırı |
| `tests\test_kart_sayfa.py` | **YENİ** — 14 test |
| `tests\test_fact_cards.py` | **YENİ** — 15 test |
| `docs\kart_verisi.md` | **YENİ** — bu doküman |
| `docs\space_paketi.md` | §6'ya kısa A1 durum notu |

**Space (`D:\kovan\spaces\aero-control`):**

| Dosya | İşlem |
|---|---|
| `index\fact_cards\cards.jsonl` | Yeniden üretildi: 82.947 → 86.171 kart (43.341.297 bayt) |
| `index\fact_cards\cards.npy` | Yeniden üretildi: (82.947, 1024) float32 → (86.171, 1024) float16 (176.478.336 bayt) |
| `index\fact_cards\cards.pages.tsv` | **YENİ** — 66.448 satır + başlık (5.951.110 bayt) |
| `manifest.json`, `SPACE_GUIDE.md`, `README.md`, `index\space_map.json` | `space_pack.py` ile yeniden üretildi (kart 86.171; index 663,5 MB) |
| `index\toc.jsonl`, `index\entity_index.tsv` | `space_pack.py` yazdı; içerik yedekle birebir aynı |

**Dokunulmayanlar:** `graph_entities_clean.jsonl`, `graph_edges_clean.jsonl`, `index\edge_pages.tsv`,
`index\vector\*`, `index\lightrag\*`, `cleaned\*`, `eval\questions.yaml`, `outputs\testler\*`, `outputs\raporlar\*`,
`outputs\logs\*`, `docs\soru_seti_30.md`, `docs\ikinci_petek*`, `scripts\batch_extract.py`, `scripts\kovan_llm.py`,
`scripts\hybrid_ask.py`, `scripts\space_pack.py`, `templates\*`, `.env`, `D:\kovan\shared\ingest_bak`, README.md
(runtime). Git commit/push yapılmadı.

**Yedek:** `C:\Users\108097\AppData\Local\Temp\ivmex\veri_yedek_2026-12-21\cards_v2\`
— `cards.jsonl`, `cards.npy` (eski, sha256 doğrulamalı), `pack_before\` (manifest.json, SPACE_GUIDE.md, README.md,
space_map.json, toc.jsonl, entity_index.tsv) ve `backup_manifest.json` (sha256/boyutlar + geri alma adımları).

---

## 10. Geri alma adımları

1. `...\veri_yedek_2026-12-21\cards_v2\cards.jsonl` → `D:\kovan\spaces\aero-control\index\fact_cards\cards.jsonl`
   (üzerine yaz); aynı şekilde `cards.npy` → `...\index\fact_cards\cards.npy`.
2. `...\index\fact_cards\cards.pages.tsv` dosyasını **sil** (önce yoktu; silinince `space_explore.py card` eski çıktıya döner).
3. `...\cards_v2\pack_before\*` → `manifest.json`, `SPACE_GUIDE.md`, `README.md` space köküne;
   `space_map.json`, `toc.jsonl`, `entity_index.tsv` → `index\` altına kopyala (üzerine yaz; istenirse
   `space_pack.py` yeniden koşulur).
4. Script tarafı: `scripts\kart_sayfa.py`, `tests\test_kart_sayfa.py`, `tests\test_fact_cards.py`,
   `docs\kart_verisi.md` kaldırılır; `build_fact_cards.py` süzgeci geri konur + float16 yerine float32;
   `space_explore.py` eski sürümüne döner. (Yeni `ask_kovan.py` eski float32 `cards.npy` ile de doğru çalışır;
   `cards.pages.tsv` yoksa yeni `space_explore.py` eski çıktıyı birebir verir — yani veri geri alındığında kod
   değişiklikleri zararsızdır.)
5. Doğrulama: `cards.jsonl` 82.947 satır, `cards.npy` `(82.947, 1024)` float32 339.751.040 bayt
   (`backup_manifest.json` sha256'larıyla karşılaştır).

Yedek geçici `AppData\Local\Temp\ivmex` altındadır; kalıcı gerekiyorsa başka yere kopyalayın.

---

## 11. Sınırlar / riskler

1. **Kart sayısı 86.171 (88.000 değil):** mevcut `name.lower()` gruplaması korunduğu için 88.000 kayıt 86.171 karta
   karşılık gelir (§1.1). Her varlık kaydının en az bir kartı vardır; birebir 88.000 satır istenirse 1.604 çok kayıtlı
   kartın bölünmesi gerekir (mevcut kart içeriği/formülü değişir; yapılmadı).
2. **Eski `books` boşluk artığı düzeldi:** 930 kartta `books` alanı `",    "` → `", "` oldu (metin/embedding etkilenmez;
   metin aynı kaldı). Eski dosyanın satır sırası formül sırasına göre yenilendi; kart sırasına göre pozisyon birebir
   korunmaz (içerik aynı).
3. **float16:** ~1e-3 mertebesinde kosinüs gürültüsü (ölçülen min kosinüs 0,9999999); çok küçük skor farklarında
   top-12 ön-seçim sırası oynayabilir; reranker nihai sıralamayı ve 0.05 eşiğini belirlediğinden etki ihmal edilebilir.
   İstenirse `build_fact_cards.EMB_DTYPE = np.float32` ile eski biçime dönülür (`ask_kovan` ikisini de okur).
4. **Kart→sayfa kapsaması %76,3 (kart bazında):** 20.388 kartta sayfa önerisi yok — 14.536'sı ilişkisiz (`deg == 0`,
   yeni eklenenlerin tamamı dahil) olduğu için kanıtı yok; 5.852'si `deg >= 1` ama kenar kanıtı `edge_pages.tsv`'de
   sayfaya eşleşmemiş (7.563 eşleşmeyen kenarın etkisi). Öneriler "ilk eşleşme" kuralına dayanır; 6 token'lık
   eşleşmelerde yanlış sayfa riski `veri_onarimi.md` §6'daki gibi sürer. Sayfa listesi en sık geçen 6 çifte sınırlıdır
   (220 kar); ilk sıradaki en sık sayfa değil, oy sırasına göre ilk çifttir.
5. **`cards.pages.tsv` fold anahtarlıdır:** aynı fold anahtarını paylaşan iki kart (ör. `Uçak` ve `Ucak` gibi
   büyük/küçük harf varyantı ayrı `name.lower()` kartları) aynı sayfa önerilerini görür; 75 `deg == 0` kart bu yolla
   sayfa önerisi alır. 984 `cards.pages.tsv` satırı yalnız kenar ucudur (kartı yoktur).
6. **Doküman/template artığı:** `space_pack.py` ve `SPACE_GUIDE.template.md` içindeki "sayfa referansı yok" sabit
   metinleri (manifest notes, space_map layers/tips, SPACE_GUIDE/README kart satırı, `space_explore overview` kart
   satırı) güncellenmedi — bu dosyalar A1'in yazma kapsamı dışındaydı; lead isterse `space_pack.py` + template + 
   `space_explore.cmd_overview` satırında küçük bir metin güncellemesi yapmalı ve `space_pack.py` yeniden koşulmalı.
7. **GPU paylaşımı:** encode 588 sn sürdü (bge-m3, paylaşımlı RTX 4070 SUPER; başka süreçler %100 GPU kullanıyordu);
   smoke yüklemesi bu koşuda hızlıydı (embedding 9 sn, reranker 13 sn). Süreler makine yüküne göre değişir.
8. **Yedek geçici klasörde:** `AppData\Local\Temp\ivmex\veri_yedek_2026-12-21\cards_v2` kalıcı değildir.
9. **Başka bir lead adımı kartları yeniden üretirse** (`kovan_grind.py` / build_fact_cards): `cards.jsonl`,
   `cards.npy` (float16) ve `cards.pages.tsv` (kart adları değişmediyse) geçerli kalır; `kart_sayfa.py` yeni
   graf/edge_pages ile yeniden koşulabilir; `space_pack.py` kart sayısını tazeler.

---

## 12. Yeniden üretim komutları

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$env:KOVAN_SPACE = 'D:\kovan\spaces\aero-control'
$env:HF_HOME = 'D:/kovan/models/hf'; $env:HF_HUB_OFFLINE = '1'; $env:TRANSFORMERS_OFFLINE = '1'
$py = 'D:/kovan/.venv/Scripts/python.exe'
$space = 'D:\kovan\spaces\aero-control'
$rt = 'C:\Users\108097\Desktop\KOVAN_2.0TEST\knowledge_space\runtime'

# 1) kartlar + float16 embedding (bge-m3, GPU; ~10 dk)
& $py "$rt\scripts\build_fact_cards.py"

# 2) kart→sayfa yan dosyası (stdlib, GPU'suz; ~2 sn)
& $py "$rt\scripts\kart_sayfa.py" $space

# 3) paket (stdlib; ~7 sn; manifest/space_map/README/SPACE_GUIDE/toc/entity_index)
& $py "$rt\scripts\space_pack.py" $space

# 4) testler
Set-Location $rt
& $py -m unittest tests.test_kart_sayfa tests.test_fact_cards -v
& $py -m unittest discover -s tests
```

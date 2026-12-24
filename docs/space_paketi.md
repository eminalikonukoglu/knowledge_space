# KOVAN Space Paketi + Agent Gezgini (P3)

**Tarih:** 2026-12-21 · **Durum:** tamamlandı ve `D:\kovan\spaces\aero-control` + temp light kopya üzerinde doğrulandı.

Bir KOVAN space'i (kitaplar + chunk'lar + graf + fact-card'lar) bir agent'a devredildiğinde, agent'ın büyük
jsonl/npy dosyalarını context'ine doldurmadan içinde gezinebilmesi için iki araç ve altı hafif dosya eklendi:

| Parça | Yol | Ne yapar |
|---|---|---|
| Paket üretici | `runtime/scripts/space_pack.py` | Space köküne 6 gezinme dosyası yazar (stdlib; GPU'suz; gömülü yol yok) |
| Gezgin CLI | `runtime/scripts/space_explore.py` | `overview/books/toc/search/card/entity/read/stats` (stdlib; GPU'suz; token bütçeli) |
| Rehber şablonu | `runtime/templates/SPACE_GUIDE.template.md` | `SPACE_GUIDE.md`'nin `{{...}}` yer tutuculu kaynağı |
| Bu doküman | `runtime/docs/space_paketi.md` | Paket, taşıma, iş akışı, sayfa referansı araştırması |

**Space içinde üretilen 6 dosya:** `manifest.json`, `SPACE_GUIDE.md`, `README.md`, `index/space_map.json`,
`index/toc.jsonl`, `index/entity_index.tsv`. Başka hiçbir space dosyası değiştirilmez.

---

## 1. Üretilen dosyalar (aero-control ölçümleri)

| Dosya | Boyut | İçerik |
|---|---|---|
| `manifest.json` | 9,8 KB (10.028 bayt) | `format_version:"kovan-space/1"`, `slug`, `title` (config.yaml'dan regex ile), `generated_at`, `generator`, `counts{books,chunks,entities,relations,cards}`, `sizes_mb{sources,cleaned,index,outputs}`, `books[{slug,chunks,entities,has_raw_pdf,md_bytes,pages}]`, `layers{vector,graph,cards}`, `notes[]` |
| `index/space_map.json` | 23,9 KB (24.493 bayt) | Agent'ın ilk bakacağı kompakt harita: manifest özeti (sayılar/boyutlar), 6 katmanın yolu + açıklaması, **en yüksek dereceli 100 varlık** `{name,type,degree,books}`, kitaplar `{slug,chunks,pages,md_bytes,has_raw_pdf}`, toc/entity_index özeti, komut listesi, 6 kullanım ipucu |
| `index/toc.jsonl` | 154,8 KB (158.554 bayt) · 1.462 satır | `{"book","page","level","title"}` — kitap sıralı, sayfa işaretleri (`<!-- s.N -->`) izlenerek |
| `index/entity_index.tsv` | 11,8 MiB (12.397.091 bayt) · 85.823 satır | Başlık: `name\ttype\tdegree\tbooks\tdesc`; dereceye göre azalan; kitaplar en fazla 2 (virgülle); `desc` 90 kar; sekme/satır sonu temiz |
| `SPACE_GUIDE.md` | 4,1 KB (4.166 bayt) | Agent giriş rehberi (Türkçe, kısa): ne var, hangi komut, token bütçesi, atıf biçimi, GPU'lu ask notu |
| `README.md` | 2,0 KB (2.079 bayt) | Space README'si: güncel klasör tablosu; `SPACE_GUIDE.md` ve `space_explore.py`'ye işaret eder; eski "manifest.yaml'ı doldur" ifadesi kaldırıldı |

`space_pack.py` ayrıca `sizes_mb.index`'i yazacağı yeni paket dosyalarıyla birlikte hesaplar; `manifest.json`'daki
boyutlar `space_explore.py stats` çıktısıyla birebir aynıdır (1731.9 · 51.9 · 811.7 · 89.5 MB).

### 1.1 TOC kuralları (`index/toc.jsonl`)

- Kaynak: `cleaned/<slug>/<slug>.md`. Her kitap için `#`, `##`, `###` başlıkları toplanır; başlık, kendisinden önceki
  son `<!-- s.N -->` işaretinin sayfasını alır. Sayfa işareti olmayan dosyalarda `page=0` (chunk `p0=0` kuralıyla uyumlu).
- Başlık temizliği: HTML etiketi, link/görsel markdown'ı, `*_`~ vurguları, kapanış `#`'ları atılır; 200 karaktere kırpılır;
  harf içermeyen başlıklar (`"`, `#`, `•`…) atlanır; kod çitleri (``` / ~~~) içindeki satırlar başlık sayılmaz.
- **Sayfa işaretli (pypdf/native) dosyalarda** `#` (H1) düzeyi yalnızca belge başlığıdır (`# <slug>`, işaretlerden önce).
  İşaretlerden sonra gelen `#` satırları kod/OCR artığıdır (ör. `# define N 3`, `# weight of 165`) → atlanır.
- Başlığı olmayan kitap için `toc.jsonl`'a satır yazılmaz; sayı manifest `notes`'a yazılır (bu space'te başlıksız kitap yok).

**aero-control TOC gerçeği (dürüst tablo):** 1.462 satırın çoğu belge başlığıdır.
- 41/46 kitapta yalnız belge başlığı var (`s.1 # <slug>`) → `toc <kitap>` bunu söyler ve `search/read` önerir.
- 5/46 kitapta bölüm başlığı var: `helicopter-performance-stability-and-control` (521), `optimal-estimation-frank-lewis` (500),
  `introduction-to-uav-systems` (369), `aerodynamics-for-naval-aviators` (29), `kalman-filter-for-beginners` (1 gerçek H3) —
  bunların hepsi sayfa işaretsiz (OCR/marker) kitaplar olduğu için `page=0`.
- Yani TOC, bu korpusta zayıf bir gezinme yoludur; asıl yol `search` + `read`. (P4: marker çıktısına sayfa işareti eklenirse düzelir.)

### 1.2 `entity_index.tsv` kuralları

- Varlıklar `graph_entities_clean.jsonl`'dan **ada göre birleştirilir** (Türkçe-duyarlı `fold`: `İ/I/ı/i→i`, `ş→s, ğ→g, ü→u, ç→c, ö→o`).
  88.000 kayıt → **85.823 tekil ad** (ör. `Uçak` + `Ucak` tek satırda; görünen ad en sık varyant, eşitlikte diakritikli olan).
- `degree`: `graph_edges_clean.jsonl`'de adı geçen kenar sayısı (uçta geçme; `from`/`to` fold edilerek eşlenir).
  Kartlardaki `deg` alanı `name.lower()` ile hesaplandığından küçük farklar olabilir (ör. `Uçak`: kart 342, indeks 356).
- `books`: varlık kayıtlarının en sık geçtiği en fazla 2 kitap, `", "` ile. `desc`: en sık kitaptaki ilk açıklama, 90 karaktere kırpılır.
- `--max-entities N` ile satır sayısı sınırlanabilir (varsayılan hepsi).

---

## 2. `space_pack.py` — üretim

```powershell
$env:PYTHONIOENCODING='utf-8'
python space_pack.py D:\kovan\spaces\aero-control            # hepsi (aero-control: ~6 sn iç işlem, ~12 sn duvar)
python space_pack.py D:\kovan\spaces\aero-control --max-entities 5000
```

- Yalnız stdlib (`argparse, json, re, pathlib, collections, datetime, unicodedata`); torch/numpy yok; gömülü yol yok —
  space kökü argümandan gelir, şablon `script/../templates/SPACE_GUIDE.template.md`'den okunur (yoksa gömülü kopya).
- UTF-8 yazar; `generated_at` dışında **deterministiktir** ve tekrar koşulabilir (idempotent): 2 ardışık koşuda 6 dosyanın
  hash'leri (zaman damgası normalize edilince) birebir aynı çıktı.
- Eksik dosyalara toleranslıdır: meta yoksa kitaplar cleaned'dan, graf yoksa ilgili bölümler boş sayılır; `index/` yoksa oluşturur.
- **Manifest v2 (6. tur, U5a):** `format_version="kovan-space/2"`; v1 alanları korunur + `counts.{symbols,tables,slides,repos,code_files,code_lines}`,
  `kinds` (kitap/ofis/kod/repo dağılımı), `layers` (`metin, vector, graph, cards` + `symbols/tables/slides/repo_map` `{path,exists,size,count}` + `package`; v1 `cleaned/sources/pack` de durur),
  `books[].{kind, has_raw, has_raw_pdf, symbols, sheets, slides}`. Tür `cleaned/<slug>/_meta.json`'dan; yok/bozuksa `book` sayılır + notta uyarı.
  Ham ama henüz dönüştürülmemiş PDF'ler kitap sayılmaz; `sources/raw` notunda "convert bekliyor" listelenir.
  `index/space_map.json`: `kinds`, `komutlar`/`komut_kullanim`, 9 katman (her birinde `command`), `top_symbol_files`, `notes`, v2 `books[]`.
- `notes` alanına şunlar yazılır: TOC özeti (bölüm başlıklı/başlıksız kitaplar), `p0=0` chunk sayısı ve kitapları,
  `sources/raw` PDF sayısı/eşleşen/bekleyen ve ham PDF'i olmayan kitaplar, kartlarda sayfa referansı olmaması, entity_index yöntemi,
  gezinme komutu + v2 notları (paket v2, tam chunk/read, tür dağılımı, yeni katman sayıları, bozuk `_meta.json` uyarısı).

---

## 3. `space_explore.py` — GPU'suz gezinme

```text
kullanım: python space_explore.py <space_kökü> <komut> [seçenekler]
  overview                              space özeti (manifest v2: kinds + 9 katman + yeni komutlar; yoksa anlık hesap)
  books                                 eser listesi: slug, tür (kind), chunk, sayfa/blok (72 eser 1200 tok'a sığar)
  toc <kitap> [--page N]                kitabın başlıkları (index/toc.jsonl)
  search "<sorgu>" [--k N] [--kind K]   lexical BM25 araması (_all.meta.jsonl; GPU'suz; K=code→py+repo)
  card "<ad>"                           fact-card arama (cards.jsonl; en fazla 3)
  entity "<ad>"                         graf varlığı + ilişkileri (en fazla 10 ilişki)
  read <kitap> <sayfa> [--parca N]      cleaned md'deki sayfa/blok'un TAM metni; sayfa > max_tokens*4 kar
                                        ise parçalı (varsayılan 1. parça + devam ipucu; yoksa eski meta yolu)
  table <kitap> <sayfa|sheet> [--range A1:D10] [--formula]   tablo/sheet kesiti (space_ofis)
  slide <deck> <no>                     slayt: başlık, maddeler, notlar (space_ofis)
  symbol "<ad>" | def "<ad>" [--limit N]  sembol yeri/tanımı (space_kod; index/symbols.tsv)
  repo <ad> [--tree] [--hot] [--file <yol>] [--symbols <ad>]  repo haritası / dilim (space_kod)
  stats                                 dosya bazlı sayımlar (yeni katman dosyaları + lexical.sqlite; yoksa YOK)
  --max-tokens N                        çıktı bütçesi (varsayılan 1200; ~4 kar = 1 token)
  --parca N                             read: uzun sayfada N. parça (1-tabanlı; parça boyu --max-tokens*4 kar)
```

- **Yeni komutlar (6. tur):** `table`/`slide` `space_ofis`'e, `symbol`/`def`/`repo` `space_kod`'a lazy import ile
  devredilir (space_explore stdlib-only kalır, bu modüllerden bağımsız küçük yardımcılarla çalışır); dönen metin
  `hata:` ile başlarsa stderr'e yazılır + **rc 1**, değilse `finish()` token bütçesiyle basılır.
- **`read` artık cleaned md'den:** `cleaned/<slug>/<slug>.md` içindeki `<!-- s.N -->` blokları regex ile bölünür;
  `no == sayfa` olan tüm bloklar `[book s.N] cleaned/<book>/<book>.md` başlığıyla tam metin olarak verilir.
  md yoksa veya sayfa işareti yoksa eski meta yolu çalışır. **8. tur — `--parca N`:** sayfa metni (aynı `s.N`'li
  bloklar `\n\n` ile birleştirilir) `max_tokens*4` kar'lık parçalara bölünür (varsayılan 1200 → 4800 kar).
  Metin ≤ parça boyu ise çıktı **eskisi gibi** tek parçadır (parça notu yok). Uzunsa `--parca` yokken 1. parça +
  sonunda `… (devamı var: kalan <N> kar; sonraki parça: read <kitap> <sayfa> --parca 2)`; `--parca K` ile K. dilim +
  `(parça K/M · önceki: --parca K-1 · sonraki: --parca K+1)` (uçlarda `yok`); `K<1` veya `K>M` → `hata: …` + **rc 2**.
  Parçaların birleşimi tüm metni verir (kayıp yok); `finish()` çift kırpmaz (başlık/not/atıf için etkin bütçe
  çıktı uzunluğuna göre yükseltilir, gövde dilimi ≤ `max_tokens*4`). `--max-tokens 5000` gibi büyük bütçede tek
  seferde tüm metin gelir. Başlık `[book s.N] cleaned/...`, atıf satırı `(s.N → k blok; … sn · atıf: [K: book, s.N])`
  ve `[~N token]` biçimi korunur; meta yolunda da aynı parçalama uygulanır (kısa metinde çıktı eskiyle birebir).
  `SPACE_GUIDE.md` ve `index/space_map.json` (`komut_kullanim.read` + `notes`/`tips`) bu ipucunu
  `read <kitap> <sayfa> [--parca N]` olarak taşır (C2).

- **Token bütçesi:** her komut sonunda `[~N token]` (`len(metin)//4`) basılır. `--max-tokens N` kesin uygulanır: metin
  `N*4` karakteri geçemez, son satırdan kesilir ve `... [kırpıldı — --max-tokens N ...]` notu düşülür (ör. `toc introduction-to-uav-systems --max-tokens 80` → 78 token).
  `--max-tokens` hem komuttan önce hem sonra kabul edilir.
- **Hatalı argüman:** anlaşılır Türkçe kullanım mesajı + **rc 2** (komut yok, bilinmeyen komut, kitap bulunamadı,
  sayfa tam sayı değil/0, boş sorgu/ad, `--k 0`, `--max-tokens 0`). Eksik veri dosyası → rc 1 + açıklama.
- **Türkçe katlama:** `casefold()` + diakritik tablosu + `ı→i`, `İ`'nin `casefold` artığı U+0307 silinir → `ucak == Uçak`,
  `phugoid == Phugoid`, `UÇUŞ == ucus`. Tüm komutlarda (search, card, entity, kitap adı çözümü, toc) aynı `fold` kullanılır.
- **Kitap adı çözümü:** tam ad → fold eşleşmesi → tekil substring (`toc uav`, `read uav 10` çalışır); belirsizse aday listesi + rc 2.

### 3.1 `search` — lexical BM25 (SQLite FTS5 hızlı yolu + meta fallback)

- **Hızlı yol — `index/lexical.sqlite` (SQLite FTS5; yalnız stdlib `sqlite3`, ek paket yok):**
  `scripts/lexical_indeks.py` meta dosyalarını (`space_explore.meta_files` sırası: `_all.meta.jsonl` varsa yalnız o,
  yoksa `*.meta.jsonl`) aynı tokenizer (`space_explore.tokens`) ile indeksler: `chunks(id, book, p0, p1, text, kind, loc, dl)`
  (id = meta satır sırası; fallback `idx` ile aynı), `chunks_fts USING fts5(tokens, content='', tokenize='unicode61')`
  (contentless), `meta(surum, chunk, toplam_dl, kaynak_imza, olusturma)`. `kaynak_imza` = meta dosyalarının ad+boyut+mtime_ns
  birleşimi. Yazım atomik (`lexical.sqlite.tmp_<pid>` + `os.replace`), WAL yok (`journal_mode=DELETE`).
  `space_pack.py` her paketlemede imza değiştiyse db'yi tazeler (`lexical: N chunk · X MB · Y sn` satırı; hata paketi bozmaz;
  meta yoksa no-op). Elle: `python scripts/lexical_indeks.py <space> [--zorla] [--sessiz]`.
  `space_explore search` db güncelse (`gerekli_mi == False`) `li.ara()` ile FTS5 `bm25(chunks_fts)` kullanır; db yoksa,
  imza eskiyse veya FTS5 yoksa/hatalıysa **eski yavaş yola (fallback)** sessizce düşer. Not: metin `text` yine tam metin
  olarak `chunks` tablosunda durur (bağlam `make_context` orijinal metinden üretilir).
- **Sorgu/çıktı biçimi aynı:** `sorgu: "<sorgu>" · {N} chunk [· [kind=K]] · terimler: t (df X), ... · {eşleşme} eşleşme · {süre} sn`;
  sonuç satırı `{sıra}. [{skor:.2f}] {kitap} {s.X|s.X-Y} [· [kind=...]] [· loc]` + ~300 kar bağlam; eksik terim notu, "ilk k / N"
  satırı, atıf satırı, `--kind K` (`code` → `py` + `repo`; aksi tam eşleşme) ve "Bulunamadı" önerileri aynen korunur.
- **Skor:** FTS5 `bm25(chunks_fts)` negatiftir (küçük = daha iyi); dışa `skor = -bm25` (pozitif, büyük = daha iyi) verilir.
  FTS5'in BM25 sabitleri eski el yazımı BM25'ten (`k1=1.5, b=0.75`) farklı olduğundan skor değerleri birebir aynı ölçekte
  değildir; sıralama/çıktı tutarlılığı esastır (aero-control'da "phugoid mode" ilk 3 sonuç birebir aynı çıktı).
- **Tokenizasyon:** `fold` (Türkçe-duyarlı) + `[^\W_]+` + camelCase sınırları (`chunk_book`→chunk, book; `getHTTPResponse`→
  get, http, response, gethttpresponse); düz sözcüklerde değişmez; hem FTS kurulumu hem fallback hem `make_context` aynı
  `tokens()` fonksiyonunu kullanır.
- **Hız (ölçüldü, 23 Aralık 2026, geçici kopya):** 56.050 chunk / `_all.meta.jsonl` 59,8 MB (tam metin) üzerinde
  `lexical_indeks.kur` **~15,2 sn**, `lexical.sqlite` **~89,6 MB**; FTS5 `ara("phugoid mode")` **~0,003 sn** (3 koşu ort.;
  0,002–0,003 sn), in-process `space_explore search` ~0,009 sn; eski fallback aynı sorguda **~12,2 sn**. N=56.050,
  df `phugoid 287 / mode 1.381`, 1.500 eşleşme ve ilk 3 sonuç (kitap/sayfa) FTS5 ile fallback'te birebir aynı.
  (Python başlangıcı ayrıca ~4,5–6 sn sürer; `space_explore` içi süre < 0,5 sn hedefi fazlasıyla karşılanır.)
- **Önemli veri gerçeği:** chunk metinleri İngilizce kitaplardan gelir; `search "uçuş kontrolü"` gibi Türkçe sorgular 0 eşleşme döndürür
  (bu durum test edildi ve "Bulunamadı + öneriler" mesajı verir). Türkçe kavram adları için `card` / `entity` kullanılmalıdır (kartlar Türkçe özet içerir).

### 3.2 `card`, `entity`, `read`, diğerleri

- `card "<ad>"`: `cards.jsonl` üzerinde fold'lu substring araması (dosya bir kez fold edilip satırlara bölünür; yalnız eşleşen satırlar JSON'lanır).
  Sıralama: tam ad → ön ek → içeren; grup içinde `deg` azalan, kısa ad, alfabetik. En fazla 3 kart: `ad · tip · deg · kitaplar` + metin
  (kart başına ≤ 1100 kar). Örnek: `"Phugoid"` → 81 kart, ilk 3: `Phugoid (deg 20)`, `Phugoid modu (deg 78)`, `Phugoid mode (deg 25)` (1,3–1,7 sn).
- `entity "<ad>"`: `graph_entities_clean`'de fold'lu substring (tam eşleşme varsa ilişkiler yalnız **tam ad** uçlu kenarlardan alınır;
  yoksa substring). En fazla 6 varlık (`ad [tip] · kitap — desc≤160 kar`) + en fazla 10 ilişki (`from —[tip]→ to · kitap · "kanıt"≤110 kar`),
  toplam sayılar ve süre. Örnek: `"Phugoid"` → 88 varlık, 20 ilişki (1,7 sn); `"ucak"` → 767 varlık, 356 ilişki, ilk sırada `Uçak`.
- `read <kitap> <sayfa> [--parca N]`: **önce cleaned md** — `cleaned/<slug>/<slug>.md`'deki `<!-- s.N -->` bloğu(ları) tam metin olarak
  `[kitap s.N] cleaned/<kitap>/<kitap>.md` başlığı + `(s.N → k blok; … sn · atıf: [K: kitap, s.N])` satırıyla döner
  (birden çok parça varsa hepsi). md yoksa eski meta yolu (p0<=sayfa<=p1 chunk metni). Sayfa yoksa meta'daki aralıkla
  "bulunamadı … (sayfa/blok aralığı 1–N)"; kitapta hiç sayfa işareti yoksa (`p0=0`) "sayfa bilgisi yok … `[K: kitap]` kullanın".
- `books`: manifest v2'den (yoksa anlık hesap; `_meta.json`'dan kind/symbols/sheets/slides) kompakt tablo; **tür (kind)** sütunu;
  chunk'a göre azalan; sayfa = p1 maksimumu. **Tür adı kısaltılmaz** (`binary`, `docx`, `pptx`, `repo`, `book`… tam ad; 8. tur:
  eski `kind[:5]` → `binar` kırpması kaldırıldı), tür sütunu genişliği en uzun türe göre dinamiktir; kitap adı sütunu
  bütçeye göre daraltılır → 90 eser de varsayılan `--max-tokens 1200`'de kırpılmadan sığar (test: 90 eser, 9 tür,
  `binary` dahil; başlıkta türler özeti, sonda TOPLAM satırı).
- `toc <kitap> [--page N]`: sayfa sıralı başlıklar; `s.0 # ## ### title`; tek satırlık (yalnız belge başlığı) kitaplarda `search/read` notu;
  `--page N` sonuç vermezse toc.jsonl'daki mevcut sayfaları listeler.
- `stats`: 12 mevcut dosya + `index/symbols.tsv`, `index/lexical.sqlite` (8. tur; varsa boyut, yoksa `YOK`),
  `index/tables/tables.jsonl`, `index/slides.jsonl`, `index/repo_map.md` (varsa satır; yoksa `YOK`) + cleaned md +
  raw PDF + klasör toplamları.
- `overview`: manifest v2'den tür dağılımı, yeni katmanlar (`sembol/tablo/slayt/repo`: var/yok + sayı), yeni sayımlar ve
  yeni komutlar; notlar özet (ilk 4, 130 kar; tam liste manifest.json'da) → varsayılan 1200 token bütçesinde kırpılmaz.
  v1 manifest'le de çalışır (eksik `kinds`/yeni `layers`/`counts` alanları diskten tamamlanır); manifest yoksa
  meta + graf + cleaned'dan anlık hesaplar ve "manifest.json yok — paket için `space_pack.py`" uyarısı verir.
- `collect_books` (manifest yokken): cleaned `<slug>/_meta.json`'dan `kind`, `symbols`, `sheets`, `slides` okur; `has_raw`/`has_raw_pdf` hesaplar.

### 3.3 Doğrulama çıktıları (gerçek space — ilk satırlar)

```text
> python space_explore.py D:\kovan\spaces\aero-control overview      (589 token)
KOVAN space: aero-control — Uçuş Kontrol ve Uçuş Dinamiği (UAV odaklı)
format kovan-space/1 · üretim 2026-12-21T13:49:37 · space_pack.py
sayılar: 46 kitap · 22.477 chunk · 88.000 varlık · 65.873 ilişki · 82.947 kart
boyut MB: sources 1731.9 · cleaned 51.9 · index 811.7 · outputs 89.5
katmanlar:
  metin   cleaned/<kitap>/<kitap>.md          (42/46 kitapta sayfa işareti <!-- s.N -->)
  ...

> python space_explore.py ... books                                  (996 token)
46 kitap (manifest.json; chunk'a göre azalan):
  kitap                                           chunk sayfa  md_KB PDF  varlık
  fundamentals-of-flight                           1068  1154   2337 var    3257
  fundamentals-of-aerodynamics                     1047  1131   2314 var    4036
  planning-algorithms                               992  1023   2415 var    3937

> python space_explore.py ... toc flight-dynamics-principles         (48 token)
flight-dynamics-principles → 1 başlık (toc.jsonl)
  s.1    #   flight-dynamics-principles
not: bu kitapta yalnız belge başlığı var (bölüm başlığı yok); arama için search, metin için read kullan.

> python space_explore.py ... search "phugoid mode"                  (497 token; sorgu içi 0.71 sn)
sorgu: "phugoid mode" · 22.477 chunk · terimler: phugoid (df 88), mode (df 348) · 390 eşleşme · 0.71 sn
1. [19.31] airplane-performance-stability-and-control s.669
   646 Aircraft Design Table 12.10 Phugoid mode requirement Level of acceptability Requirement 1 Damping ratio…
2. [16.63] dynamics-of-atmospheric-flight s.190-192
   Chapter Mach number (a) Phugoid mode 2t Period (s) 0 1 I 1 I I I 0.4 0.5 0.6 0.7 0.8 0.9 1 Mach number (b) Short-period mode…
3. [16.05] flight-dynamics-principles s.174
   …27.tex 20/6/2007 16: 34 Page 151 Longitudinal Dynamics 151 Steady trim Phugoid excited mg mg h L V q Le V0 Horizontal datum Figure 6.4…
```

```text
> python space_explore.py ... card "Phugoid"                         (840 token)
"Phugoid" → 81 kart (en iyi 3 gösteriliyor; 1.54 sn):
[1] Phugoid · DINAMIK_MOD · deg 20 · flight-dynamics-principles, synthesis-of-subsonic-airplane-design
    Phugoid (DINAMIK_MOD). Uzun dönem boyunasal uçuş dinamiği modu (ζp, ωp ile tanımlanır) | Uzun periyotlu boyuna salınım döngüsü; …
[2] Phugoid modu · DINAMIK_MOD · deg 78 · flight-dynamics-principles, dynamics-of-atmospheric-flight
    Phugoid modu (DINAMIK_MOD). Karakteristik polinomun düşük frekanslı boyuna stabilite modu | Düşük frekanslı, hafif sönümlü uzun…
[3] Phugoid mode · DINAMIK_MOD · deg 25 · flight-dynamics-principles, helicopter-flight-dynamics
    ...

> python space_explore.py ... entity "Phugoid"                       (627 token)
"Phugoid" → 88 varlık, 20 ilişki (1.74 sn)
varlıklar:
  1. Phugoid [DINAMIK_MOD] · flight-dynamics-principles — Uzun dönem boyunasal uçuş dinamiği modu (ζp, ωp ile tanımlanır)
  2. Phugoid [DONGU_YAPISI] · synthesis-of-subsonic-airplane-design — Uzun periyotlu boyuna salınım döngüsü; 57, 317, 323, 582.
  3. Phugoid mode [DINAMIK_MOD] · flight-dynamics-principles — Uzlamalı uzun periyot modu, ζp=0.0532, ωp=0.145 rad/s
  ...
ilişkiler (ilk 10 / 20):
  1. Jetstream aircraft —[MODELLENER]→ phugoid · flight-dynamics-principles · "the aerodynamic, or basic airframe, phugoid modified by…"
  ...

> python space_explore.py ... read flight-dynamics-principles 174    (157 token)
[flight-dynamics-principles s.174] chunk p0=174 p1=174
Ch06-H6927.tex 20/6/2007 16: 34 Page 151
Longitudinal Dynamics 151
Steady trim Phugoid excited
...
6.3.2 The phugoid mode approximation
A reduced order model of the aircraft retaining only the phugoid dynamics is very
...
(s.174 → 1 chunk; 0.11 sn · atıf: [K: flight-dynamics-principles, s.174])
```

Token özeti (gerçek çıktılar): overview 589 · books 996 · toc (uav, kırpılmış) 1191 · search 497 · card 840 · entity 627 · read 157 · stats 311.
Hepsi varsayılan 1200 bütçesinin altında; `--max-tokens` ile daha da kısılabilir.

**8. tur doğrulaması (`tests/test_read_parca.py`, 10 test OK):** 7000 kar tek blok → varsayılan `read` ilk 4800 kar +
`… (devamı var: kalan 2200 kar; sonraki parça: read uzun-txt 1 --parca 2)`; `--parca 2` kalan 2200 kar (kuyruk görünür),
ikisinin birleşimi 7000 kar tam; `--max-tokens 1750` (7000 kar = parça boyu) tek seferde tamamı, `--max-tokens 1749`
2 parça (6996 + 4); 3 bloklu (5000+5000+3000 aynı `s.1`) sayfa → 3 parça (4800+4800+3404), `--parca 0/4/9/-1` → rc 2
`hata:`; kısa sayfa eski çıktı (parça notu yok); meta yolu da parçalı; `books` 90 eser / 9 tür (binary, docx, pptx…)
varsayılan 1200 token'a kırpılmadan sığar; `stats` `index/lexical.sqlite` satırı (varsa boyut, yoksa YOK) gösterir.

---

## 4. Space nasıl taşınır?

Space bir klasördür; çalışması için kayıtlı yol, servis veya GPU gerekmez. Paket dosyaları (`manifest.json`, `SPACE_GUIDE.md`,
`index/space_map.json`, `index/toc.jsonl`, `index/entity_index.tsv`) space ile birlikte taşınır.

| Paket | İçerik | Boyut (aero-control) | Ne yapar |
|---|---|---|---|
| **Tam kopya** | her şey (`sources/`, `index/` tümü, `cleaned/`, `outputs/`, kök dosyalar) | 2.685 MB (sources 1.731,9 · index 811,7 · outputs 89,5 · cleaned 51,9) | Gerekirse paketi yeniden üretmek, GPU'lu ask, LightRAG |
| **Light kopya** | `sources/` yok, `index/lightrag/` yok, `*.npy` yok, `outputs/{raporlar,testler}` yok, `outputs/logs` yalnız `graph_*_clean.jsonl`; `cleaned/` + `index/vector/*.meta.jsonl` + `index/fact_cards/cards.jsonl` + paket dosyaları + kök dosyalar var | **166,8 MB** (164 dosya: cleaned 51,9 · index 78,2 · outputs 36,6) | GPU'suz gezinme: overview, books, toc, search, card, entity, read, stats |

**Taşıma adımları**
1. Klasörü kopyala (veya zip'le): `robocopy D:\kovan\spaces\aero-control E:\hedef\aero-control /E` · ya da light için `sources`, `*.npy`, `index\lightrag`, `outputs\raporlar`, `outputs\testler` klasörlerini dışarıda bırak.
2. Alıcıda `python space_explore.py E:\hedef\aero-control overview` → çalışıyorsa tamam. (İstenirse `python space_pack.py E:\hedef\aero-control` paketi tazeler; bu 6 dosyayı yeniden yazar, başkasına dokunmaz.)
3. Alıcıda yalnız Python 3.9+ (stdlib) gerekir; `space_explore.py` tek dosyadır, space klasörünün yanına kopyalanabilir veya runtime `scripts/` klasöründen çağrılır. `space_pack.py` yalnız paketi yeniden üretmek için gerekir (opsiyonel).

**Taşıma kanıtı (2026-12-21):** space'in light kopyası `shutil.copytree(ignore=...)` ile
`C:\Users\108097\AppData\Local\Temp\ivmex\light_space\aero-control` altına alındı (166,8 MB, 164 dosya, 13,6 sn).
Kopyada çalıştırılanlar (hepsi rc=0):

| Komut | Sonuç |
|---|---|
| `overview` | 46 kitap · 22.477 chunk · 88.000 varlık · 65.873 ilişki · 82.947 kart (manifest'ten) |
| `search "phugoid mode"` | 390 eşleşme, ilk 3 aynı (airplane-performance… s.669 · dynamics-of-atmospheric… s.190-192 · flight-dynamics-principles s.174), sorgu içi 0,97 sn |
| `card "Phugoid"` | 81 kart, ilk 3 aynı (1,69 sn) |
| `entity "Phugoid"` | 88 varlık, 20 ilişki (1,58 sn) |
| `read flight-dynamics-principles 174` | aynı chunk metni |
| `stats` | `_all.npy` ve `cards.npy` "YOK" (light kopyada beklendiği gibi), diğer sayımlar tam |
| `manifest.json` geçici olarak kaldırılıp `overview` + `books` | rc=0; sayılar anlık hesaplandı (46 kitap · 22.477 chunk · 88.000 varlık · 65.873 ilişki · 82.947 kart), "manifest.json yok" uyarısı |

Yani yol gömülü değildir: space nerede olursa olsun `space_explore.py <yol>` çalışır; `sources/` ve `.npy` olmadan da GPU'suz akışın tamamı çalışır.

**GPU'lu soru-cevap için (isteğe bağlı):** light kopyada çalışmaz; şunlar gerekir: (1) `index/vector/_all.npy` + `index/fact_cards/cards.npy`
(tam kopyada var), (2) runtime (`scripts/ask_kovan.py`, `hybrid_ask.py`; LightRAG fallback için `index/lightrag/`), (3) torch + `BAAI/bge-m3` +
`BAAI/bge-reranker-v2-m3` (GPU önerilir; P1'de `cuda→cpu` otomatik seçim ve `kovan_paths` ile yolların elden geçirilmesi planlandı), (4) `.env` (LLM anahtarı).
Bu makinede bu yollar hâlâ `D:/kovan/...` sabitlidir; runtime'ı başka makineye taşımak P1'in işidir.

---

## 5. Alıcı agent iş akışı (GPU'suz)

1. `SPACE_GUIDE.md` (4 KB) oku → `overview` (589 token) ile sayıları/katmanları gör.
2. `books` (996 token) ile kitap listesini al; `toc <kitap>` yalnız bölüm başlığı olan 5 kitapta işe yarar.
3. `search "<soru>" --k 5` (≈500 token): skor + `kitap s.X` + 300 kar bağlam. Sonuç yoksa önerileri izle (İngilizce terim / `card` / `entity`).
4. `card "<kavram>"` (≈840 token) ve/veya `entity "<kavram>"` (≈630 token): tanım, kitaplar, ilişkiler + kanıt alıntısı.
5. `read <kitap> <sayfa>` (≈160–400 token): bağlamın tam metni. `p0=0` kitapta "sayfa bilgisi yok" uyarısı gelir.
6. Cevabı `[K: kitap, s.X]` (sayfa yoksa `[K: kitap]`) atıflarıyla yaz. Token bütçesini `--max-tokens 600–1200` ile koru.
7. Büyük dosyaları (`_all.meta.jsonl`, `cards.jsonl`, graf jsonl'leri, `entity_index.tsv`) doğrudan okuma; gereken tek şey `space_explore.py` çıktısıdır.

---

## 6. P3.3 — Kart/varlık kanıtına sayfa referansı eklenebilir mi? (araştırma + öneri)

**Bugünkü durum:** `cards.jsonl` şeması `{name,type,text,books,deg}` — sayfa alanı yok, `text` içinde de sayfa geçmez
(yalnız `Kaynak: kitap(lar)`). `graph_edges_clean.jsonl` şeması `{h,file,from,to,type,evidence}` — `h` bir pencere/batch
hash'idir (10.625 farklı değer), sayfa değildir. `graph_entities_clean.jsonl` de `{h,file,name,type,desc}`.

**Ölçüm (post-hoc çıkarılabilirlik):** 65.873 ilişkinin 61.443'ü sayfa işaretli 42 kitaba ait. Bu kitaplardan rastgele 400 kenar
örnekleminde (`evidence` ≥ 40 kar) kanıtın ilk kelimeleri `cleaned/<kitap>/<kitap>.md` içinde fold + `\W+` esnek regex ile arandı:

| Kanıtın ilk N kelimesi | Bulunan | Bulunanların hepsinde önceki `<!-- s.N -->` var mı? |
|---|---|---|
| 6 kelime | 336 / 400 (**%84**) | Evet — 336/336 sayfa numarası çıkarılabilir |
| 8 kelime | 319 / 400 (%80) | Evet |
| 10 kelime | 303 / 400 (%76) | Evet |

Örnek: `Trim koşulu —[KOSULLAR]→ Trim yönelim dönüşüm yöntemi · helicopter-flight-dynamics` → kanıt `"The trim condition is defined in terms of the trim velocity Vfe…"` → md'de eşleşme → önceki işaret **s.331**.
Kalan ~%4–16: sayfa işaretsiz 4 kitap (zaten sayfası yok), OCR farkları, LLM'in kanıtı kısaltmış/özetlemiş olması veya ilk kelimelerin formül/şekil metni olması.

**Kart metnine sayfa eklemenin maliyeti:** `text` değişirse `cards.npy`'deki 82.947 × 1024 vektörün tamamı yeniden gömülmeli
(bge-m3, GPU'da dakikalar; `build_fact_cards.py` tüm kartları baştan üretir) ve benzerlik skorları değişir — mevcut
kalibre edilmiş eşikler (0.15) ve testler etkilenir. Ayrıca kart metni zaten ~1100+ karaktere sıkıştırılmış; sayfa eklemek
onun için bir kazanç sağlamaz. **Öneri: kart metnini/npy'yi değiştirmeyin.**

**Önerilen yol (yeniden gömme gerektirmez):**
1. **Kısa vadede (P4 adayı):** `space_explore.py entity` yalnız yazdırdığı ≤10 ilişki için kanıt→sayfa eşlemesini lazy yapsın
   (kitabın cleaned md'si fold edilip bellek içi önbelleğe alınır; kanıtın ilk 6–8 kelimesi aranır, bulunan konumdan önceki
   `<!-- s.N -->` sayfayı verir; ~0,1–0,3 sn/kitap). Böylece `entity "Phugoid"` çıktısı `…→ Phugoid · flight-dynamics-principles s.174 · "kanıt…"` olur ve `read` ile doğrudan sayfaya gidilir.
2. **Orta vadede:** `index/fact_cards/cards.pages.jsonl` yan dosyası `{name, book, page}` (kart metnine ve `cards.npy`'ye dokunmaz);
   `card` ve `search` sonuçlarında sayfa göstermek için okunur. Maliyeti: 82.947 kart × kelime araması toplu iş olarak koşulur (~dakikalar).
3. **Kart yeniden üretilirse:** `build_fact_cards.py` kart şemasına `pages` alanı eklesin (ör. en iyi 2 kanıtın sayfası) ama bunu
   `text`'e **katmasın**; `text` değişmezse `cards.npy` aynı kalır.

Riskler: aynı kanıt birden çok sayfada geçebilir (ilk eşleşme + `file` filtresi kullanılmalı), OCR/ligatür farkları, sayfa
işareti olmayan 4 kitapta (1.264 chunk) sayfa çıkarılamaz.

**Durum notu (2026-12-21, P4-B — uygulandı):** Yukarıdaki araştırma uygulamaya geçti; bu bölümdeki "bugünkü durum"
ve riskler kısmen eskidi. 4 sayfa işaretsiz kitabın md'leri onarıldı (42/46 → **46/46** kitapta sayfa işareti;
`_all` 22.477 → **22.298** chunk, `p0=0` chunk 1.264 → **0**; 12 birebir kopya `_all`'dan düşürüldü; vektörler
bge-m3 ile yenilendi). Kanıt→sayfa eşlemesi `runtime/scripts/kanit_sayfa.py` ile toplu üretildi →
`index/edge_pages.tsv` (65.873 kenar; **58.310 eşleşen = %88,5**, tamamı sayfalı; 7.563 eşleşmeyen). `space_explore.py entity`
`edge_pages.tsv` varsa ilişkileri `· kitap s.N · "kanıt"` biçiminde gösterir (sayfa yoksa eski biçim). TOC,
`_meta.json` `table_of_contents` ile zenginleştirildi (1.462 → **1.530** satır; `page=0` satır: 0). Kartlara ve
`cards.npy`'ye dokunulmadı; 2. maddedeki kart sayfası yan dosyası yapılmadı. Ayrıntı, öncesi/sonrası tablo, geri alma
ve kalan sınırlar: `runtime/docs/veri_onarimi.md` (space kopyası: `outputs/raporlar/veri_onarimi_2026-12-21.md`).

**Durum notu (2026-12-21, A1 — kart verisi, uygulandı):** Kartlar tüm varlıkları kapsayacak şekilde genişletildi
(`cards.jsonl` 82.947 → **86.171 kart**; 88.000 varlık kaydının tamamı; seçim dışı kalan 3.224 anahtar eklendi, eski
82.947 kartın ad/tip/metin/`deg` içeriği korundu — 88.000 kayıt `name.lower()` ile 86.171 karta gruplanır) ve
`cards.npy` **float16** kaydedildi (339,8 MB → 176,5 MB; `ask_kovan.py` blok blok float32'ye çevirip kullanır;
NaN 0, smoke top-3 alâkalı, alan dışı skorlar < 0.05). 2. maddedeki kart→sayfa yan dosyası bu kez üretildi:
`runtime/scripts/kart_sayfa.py` → `index/fact_cards/cards.pages.tsv` (66.448 ad satırı; biçim `name\ttype\tpages`,
`pages=kitap:s.N,...`, en iyi 6 çift / 220 kar; **86.171 kartın 65.783'ünde (%76,3)** sayfa önerisi).
`space_explore.py card` `cards.pages.tsv` varsa her eşleşen kartın altında `sayfa: kitap s.N, s.M · …` satırı gösterir
(dosya yoksa eski çıktı birebir). `space_pack.py` yeniden koşuldu (`manifest.json` kart 86.171, index 663,5 MB;
`toc.jsonl`/`entity_index.tsv` bayt bayt aynı). `space_pack.py` ve `SPACE_GUIDE.template.md` içindeki sabit
"sayfa referansı yok" metinleri A1'in dosya kapsamı dışında kaldığı için güncellenmedi (bilinen doküman artığı).
Ayrıntı, öncesi/sonrası, smoke kanıtları, geri alma: `runtime/docs/kart_verisi.md`.

---

## 7. Bilinen sınırlar / notlar

- **U5b (6. tur) özeti:** `space_pack` v2 (`kovan-space/2`) + `templates/SPACE_GUIDE.template.md` yeni komut/atıf satırları
  (sembol/tablo/slayt/repo, `[K: kitap, s.Formuller!C2]`, `[K: sunum, slayt 4]`, `[K: repo/scripts/x.py, L199-L293]`);
  `space_explore` yeni komutlar (`table/slide/symbol/def/repo`), `read` cleaned md'den tam sayfa, `search --kind` +
  camelCase/snake_case tokenizer, `books` tür sütunu ve 72 eserin 1200 tok'a sığması, `overview` v2, `stats` yeni dosyalar.
  Sayısal raporlar (gerçek space ölçümleri) Dalga C'de güncellenir.
- **TOC zayıf:** 41/46 kitapta bölüm başlığı yok (kaynak md'ler pypdf ile düz metin olarak üretilmiş, yalnız `# <slug>` var);
  5 kitapta başlıklar var ama sayfa işareti olmadığı için `page=0`. `kalman-filter-for-beginners` TOC'unda 1 gerçek H3 (`compute mean via UKF`, s.329) vardır;
  pypdf kitaplarındaki `#` artıkları (kod yorumları) ayıklanmıştır. Kalıcı çözüm: marker çıktısına sayfa işareti eklemek (P4).
- **Sayfa bilgisi olmayan 4 kitap** (`aerodynamics-for-naval-aviators`, `helicopter-performance-stability-and-control`,
  `introduction-to-uav-systems`, `optimal-estimation-frank-lewis`; 1.264 chunk) → `read` "sayfa bilgisi yok" der, `search` `s.0 (sayfa yok)` gösterir, atıf `[K: kitap]`.
- **`entity_index.tsv` 11,8 MiB** (12.397.091 bayt, 85.823 satır; spec'teki "birkaç MB" beklentisinin üstünde — satır başına ~145 bayt). Gerekirse `--max-entities 10000` ile küçültülebilir; varsayılan hepsi.
  `space_map.json` 23,9 KB (< 200 KB hedefi), `manifest.json` 9,8 KB.
- **`search` lexical'dir:** çekim/ek farkı yok (`modu` ≠ `mode`), eş anlamlı yok; chunk metinleri İngilizce olduğundan Türkçe sorgular çoğu kez 0 sonuç verir (öneri mesajı Türkçe `card`/`entity`'ye yönlendirir). Vektör araması GPU'lu `ask_kovan.py`'dedir.
- **`card`/`entity` substring araması:** kısa sorgular çok eşleşme üretir (`"ucak"` → 745 kart, 767 varlık); en iyi 3 kart / 6 varlık / 10 ilişki gösterilir.
- **Kart `deg` ile `entity_index` `degree` farkı:** kartlar `name.lower()` ile (Uçak 342), indeks Türkçe fold ile (Uçak 356) hesaplar; ikisi de kendi kaynağında tutarlıdır.
- **Python başlangıç süresi:** bu makinede `D:\kovan\.venv\Scripts\python.exe -c pass` ≈ 4,6 sn; komut duvar süreleri bu yüzden 6–10 sn görünür, script içi süreler 0,1–2 sn'dir.
- **Light kopyada** `sources/` olmadığı için `books` tablosunda PDF sütunu `-`, `sources` boyutu 0; `stats` `.npy` satırlarını "YOK" gösterir; `overview` manifest'ten okur.
- Çıktılar UTF-8'e zorlanır (`sys.stdout.reconfigure`); Windows'ta yönlendirilmiş çıktıda da Türkçe bozulmaz.
- Script'ler mevcut `runtime/scripts/*.py` dosyalarına dokunmaz; Agent 1'in `kovan_paths` refactor'ı bunları etkilemez (gömülü yol yok).

---

## 8. Paylaşım filtresi (denetim düzeltmesi 2026-12-24)

**Kural: paylaşılabilir = yalnız `kimlikler.json` içinde `kullanim == "acik"` olan eserler.**
`space_pack.py` paket çıktılarını (`manifest.json` `counts`/`kinds`/`books`/`notes`, `index/space_map.json`,
`SPACE_GUIDE.md`, paket içi `README.md`, `index/toc.jsonl`, `index/entity_index.tsv`) yalnız **acik** eserlerden
üretir. `mevcut` (eski 84 eser; lisansları doğrulanmadı, ticari olabilir), `kisisel`, `belirsiz` ve tanımsız/boş
`kullanim` değerleri paylaşım **dışıdır** — paket çıktılarında bu eserlerin slug'ı/grafik kaydı/kartı/tablo/slayt/
sembolü görünmez.

- **Neden `mevcut` da dışarıda?** Denetçi bulgusu: eski 84 eserin lisansı doğrulanmadı ve ticari kitap olabilir;
  "paylaşılabilir" sayılamaz. Yalnız lisansı açık olduğu belgelenmiş 26 eser paylaşılabilir (gerçek petekte
  139 eser: 26 acik + 84 mevcut + 12 kisisel + 17 belirsiz; paket 26 kitap / 19.612 chunk).
- **`local_counts` DEĞİŞMEZ:** tüm yerel eserler (gerçek petekte 139 eser / 87.241 chunk) sayılır; `counts` ise
  paylaşılan paket kapsamıdır (26 eser). Kullanıcı kararı: kişisel/belirsiz eserler yerel aramada kalır
  (silinmez); `cleaned/`, `sources/`, `index/vector`, `index/lexical.sqlite`, `index/fact_cards` dosyalarına
  dokunulmaz. **Ham petek klasörü tam metinleri içerir — ham petek klasörünü paylaşmayın.**
- **Manifest `paylasim` bloğu** (kimlikler.json okunduysa):

  ```json
  "paylasim": {
    "kapsam": "acik",
    "paylasilabilir_eser": 26,
    "disarida": 113,
    "disarida_neden": {"mevcut": 84, "kisisel": 12, "belirsiz": 17},
    "not": "Bu klasör yerel tam metinleri (cleaned/, sources/, index/) içerir; ham petek klasörünü paylaşmayın. Paylaşmak için: python scripts/tasinabilir_paket.py --kapsam acik"
  }
  ```

  `notes` satırı: `paylaşım dışı: 113 eser (84 mevcut [lisans doğrulanmadı] + 12 kisisel + 17 belirsiz) paylaşılan
  pakete (manifest, space_map, SPACE_GUIDE, README, toc.jsonl, entity_index.tsv) alınmadı; yalnız kullanım koşulu
  'acik' eserler paylaşılabilir. Kişisel/belirsiz eserler yerel aramada kalır (silinmez); yerel indeksler …
  değiştirilmedi. Ham petek klasörü tam metinleri … içerir — paylaşmak için: python scripts/tasinabilir_paket.py
  --kapsam acik`.
- **`kimlikler.json` yok/bozuk/boş:** kısıt uygulanamaz → eski davranış korunur (tüm yerel eserler pakete girer),
  stdout'a `uyarı: kimlikler.json yok → paylaşım filtresi uygulanamadı; …` basılır, `notes`'a uyarı eklenir,
  `manifest.paylasim.kapsam = "filtre-yok"`, `disarida = 0`. Bu durumda paket **paylaşıma hazır değildir**;
  önce `kimlikler.json` eklenip `space_pack.py` yeniden koşulmalıdır.
- **Tüm eserler acik ise:** `paylasim.disarida = 0`, `disarida_neden = {}`, notes'ta `paylaşım filtresi: … tüm
  eserler kullanım koşulu 'acik'`.
- **Paylaşmak için:** `python scripts/tasinabilir_paket.py --kapsam acik` (taşınabilir paket yalnız acik eserleri
  alır) — ham petek klasörünü olduğu gibi kopyalamayın. Testler: `tests/test_pack_v2.py`
  (`PackPaylasimDisi`: 4 tür acik/mevcut/kisisel/belirsiz, tanımsız kullanim, tümü acik, kimlikler.json yok/bozuk/boş).
- **Kapsam notu:** bu filtre `space_pack.py` paket çıktıları içindir; cevap hattındaki (`ask_kovan`/`hybrid_ask`)
  ve veri hattındaki (`batch_extract`, `graf_norm`, `build_fact_cards`) `kisisel`/`belirsiz` filtreleri ayrıdır
  (onlar yerel arama/cevap üretimi içindir, paylaşım paketi değildir).

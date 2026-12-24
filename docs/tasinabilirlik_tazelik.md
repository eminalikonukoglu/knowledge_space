# Taşınabilirlik — tazelik + özet (Paket P1)

Taşınabilir KOVAN paketinde (kopyalanan/taşınan petek) karşılaşılan iki sorunun çözümü:

- **(a) Hızlı lexical indeks taşınınca devre dışı kalıyordu.** `lexical_indeks.kaynak_imza` meta
  dosyalarının `mtime_ns`'ine bakıyordu; kopyalama mtime'ı değiştirince db "eski" sayılıyor,
  `space_explore search` 0,44 sn yerine ~18 sn'lik yavaş BM25 yoluna düşüyordu. Cevap yolu
  (`hybrid_ask.lexical_adaylar`) da db eskiyse kurmayı deneyip başarısızsa **uyarı vermeden**
  lexical aramayı atlıyordu.
- **(b) Manifest özeti "eski" sanılıyordu.** `manifest.json` `counts` paylaşım kapsamını
  (110 eser / 68.453 chunk) gösterirken yerel petekte 139 eser / 86.835 chunk vardı.

## 1. İçerik tabanlı kaynak imzası (`scripts/lexical_indeks.py`, `SURUM = "2"`)

`kaynak_imza(space)` artık meta dosyalarının **içeriğinden** türetilir:

```
icerik:<ad>:<boyut>:<sha256_ilk16>|icerik:<ad>:<boyut>:<sha256_ilk16>|...
```

- Her meta dosyası 1 MB'lık parçalarla `hashlib.sha256` ile okunur; özetin ilk 16 hex hanesi
  kullanılır (`f"{p.name}:{st.st_size}:{digest[:16]}"`), dosyalar `|` ile birleşir, sabit
  `"icerik:"` öneki vardır.
- **`mtime_ns` imzaya girmez.** Yalnız süreç-içi özet önbelleğinin anahtarıdır:
  `_OZET_ONBELLEK[(str(p), st.st_size, st.st_mtime_ns)] → digest`. İkinci ve sonraki çağrılar
  yalnız `stat` + sözlük bakışıdır (~0 ms). Dosya değişince boyut ya da mtime değişir → anahtar
  değişir → yeniden hash edilir. (Aynı dosyanın eski anahtarları önbellekten atılır; önbellek
  sınırsız büyümez.)
- `gerekli_mi` / `db_hazir_mi` / `kur` mantığı aynıdır: db `meta.kaynak_imza` değeri içerik
  imzasıyla karşılaştırılır; `kur` imzayı `kaynak_imza(space)`'ten alıp meta'ya yazar. Eski
  biçim (mtime tabanlı `ad:boyut:mtime_ns`) eşleşmez → `gerekli_mi` True → ilk kurulumda tazelenir.
- Ölçüm (`D:\kovan\spaces\aero-control`, `_all.meta.jsonl` = 93.905.700 bayt, salt okuma):
  soğuk `kaynak_imza` **~68 ms**, önbellekten **~0,11 ms**. Eski db (`surum=1`) imzası
  `_all.meta.jsonl:93905700:1798034735740951700`; yeni içerik imzası
  `icerik:_all.meta.jsonl:93905700:ff54ba429fa694be` — eşleşmez, tazeleme gerekir.

## 2. Kopya senaryosu

- Uzay başka bir klasöre kopyalanır/taşınır; meta dosyalarının mtime'ı değişir, içerik aynıdır:
  `kaynak_imza(kopya) == kaynak_imza(kaynak)` → `gerekli_mi` False, `db_hazir_mi` True →
  `space_explore search` FTS5 hızlı yoluyla çalışır, db yeniden kurulmaz.
- İçerik değişirse (meta'ya satır eklenmesi ya da aynı bayt boyutunda farklı içerik + farklı
  mtime) imza değişir → `gerekli_mi` True → `kur` tazeler.
- Kapsanan testler (`tests/test_lexical_indeks.py`): yalnız mtime değişimi (imza aynı, db taze),
  içerik ekleme (imza değişir, kur sonrası taze), aynı boyut + farklı içerik (önbellek yeniden
  hash eder), farklı mtime'lı temp kopya (`db_hazir_mi` True + hızlı arama), eski mtime imzalı
  db'nin tazelenmesi, db meta `kaynak_imza` biçimi (`^icerik:_all\.meta\.jsonl:\d+:[0-9a-f]{16}$`,
  `surum="2"`).

## 3. Lexical atlama uyarısı (`scripts/hybrid_ask.py`)

- `lexical_adaylar(terimler, k=LEXICAL_K, root=None, uyari=None)` (geriye uyumlu):
  - db yok/eskiyse (`gerekli_mi`) `lexical_indeks.kur(kok, sessiz=True)` denenir;
  - kur hata verirse, db hâlâ yoksa ya da `ara` istisna fırlatırsa (FTS5 yok dahil) lexical arama
    atlanır: `uyari.append("lexical arama atlandı: <neden>")` ve `[]` döner;
  - `uyari=None` ise eski davranış korunur (sessiz `[]`).
- `ikinci_tur(...)` dönen dict'e `"lexical_uyari"` ekler: uyarıların `"; "` ile birleşik metni,
  yoksa `None`.
- `ask_hibrit(...)` sonucunda üst düzey `"lexical_uyari"` alanı vardır (`ikinci_tur` özetinde de
  taşınır). **Birleştirme kuralı:** ikinci turda `lexical_uyari` varsa `uyari` alanına (varsa
  geçersiz atıf uyarısının ardına, `"; "` ile) birleştirilir; böylece eval raporundaki `Uyarı`
  sütununda ve `**Uyarı:**` bloğunda görünür. Temiz akışta `lexical_uyari` ve `uyari` None kalır
  (geçersiz atıf yoksa `uyari` yalnız lexical atlama uyarısını taşır).
- `run_one` çıktısına varsa `Lexical uyarı: lexical arama atlandı: ...` satırı eklenir; birleşik
  `uyari` iki kez basılmaz.
- `lightrag` dalı `lexical_adaylar`'ı kullanmaz; sonucunda `lexical_uyari: None` bulunur.

## 4. Yavaş yol uyarısı (`scripts/space_explore.py search`)

FTS5 hızlı yolu kullanılamıyorsa (db yok / içerik imzası eski / FTS5 yok / arama hatası) eski
yavaş BM25 yolu çalışır ve çıktı başlığının hemen altına görünür bir `not:` satırı eklenir:

```
not: lexical indeks taze değil (<neden>); yavaş BM25 yolu kullanıldı. Kurmak için: python scripts/lexical_indeks.py <space>
```

FTS5 yoksa neden ayrıca yazılır (`sqlite FTS5 yok ... bu Python'un sqlite3'ü FTS5 desteklemiyor,
lexical indeks kurulamaz`) ve kurulum komutu önerilmez. Hızlı yolda bu satır basılmaz; mevcut
çıktı biçimi ve sayılar değişmez.

## 5. Manifest yerel sayımlar (`scripts/space_pack.py`)

`manifest.json`'a `"local_counts"` alanı eklendi — **paylaşım filtresi/kimlikler.json dahil**
yerel petek sayıları:

| alan | kaynak | yoksa |
|---|---|---|
| `books` | `cleaned/<slug>/<slug>.md` olan eser klasörü sayısı (tüm türler) | 0 |
| `chunks` | `index/vector/_all.meta.jsonl` satır sayısı; yoksa per-book `*.meta.jsonl` toplamı | 0 |
| `entities` | `outputs/logs/graph_entities_clean.jsonl` satır sayısı | `null` |
| `relations` | `outputs/logs/graph_edges_clean.jsonl` satır sayısı | `null` |
| `cards` | `index/fact_cards/cards.jsonl` satır sayısı | `null` |
| `lexical_chunks` | `index/lexical.sqlite` `meta.chunk` değeri (salt okunur) | `null` |

- `counts` (paylaşılan paket kapsamı; `kimlikler.json` `kisisel`/`belirsiz` hariç) **değişmedi**.
- `notes`'a dinamik satır eklenir:
  `yerel indeks (paylaşım filtresi dahil): 139 eser, 86.835 chunk, 116.758 varlık, 87.984 ilişki, 114.179 kart — manifest 'counts' paylaşılan paket kapsamıdır (110 eser/68.453 chunk).`
- Lexical tazeleme artık paket dosyaları/manifest yazılmadan önce koşar: ilk pack'te kurulan db
  aynı manifestteki `local_counts.lexical_chunks` değerine yansır (ikinci koşuyla fark oluşmaz;
  idempotentlik korunur; `sizes_mb.index` zaten `lexical.sqlite`'ı hariç tutar).
- `aero-control` gerçek değerleri (salt okuma): `counts` 110 eser / 68.453 chunk;
  `local_counts` 139 eser, 86.835 chunk, 116.758 varlık, 87.984 ilişki, 114.179 kart,
  `lexical_chunks` 86.835.

## 6. Sınırlar / notlar

- İçerik değişmediyse kopya her zaman "taze"dir (mtime ne olursa olsun). Önbellek anahtarı
  `(yol, boyut, mtime_ns)` olduğundan, aynı süreç içinde bir dosya **aynı boyutla ve aynı
  mtime_ns ile** değiştirilirse (pratikte yok denecek kadar ender) eski özet dönebilir; boyut
  değişen her düzenleme ya da mtime değişimi yeniden hash'i garanti eder.
- Gerçek petekteki `index/lexical.sqlite` şu an `surum=1` (mtime tabanlı) imzayla kayıtlıdır;
  yeni kod ilk `gerekli_mi`/`db_hazir_mi`/pack temasında onu eski sayar ve tazeler. Merge
  sonrası bir kez `python scripts/lexical_indeks.py <space> --zorla` çalıştırılması önerilir
  (gerçek peteğe bu dalda yazılmadı).
- `hybrid_ask._kart_indeksi` (cards.jsonl bayt-offset dizini) hâlâ `mtime_ns` tabanlı **süreç-içi**
  bir önbellektir; tazelik kapısı değildir, doğruluk etkisi yoktur: dosya kopyalanınca mtime
  değişir → ilk çağrıda dizin yeniden kurulur; aynı süreçte mtime'ı değişmeden içerik değişirse
  süreç yeniden başlayınca düzelir. (Bu pakette değiştirilmedi; yalnız not.)
- İçerik imzası ilk soğuk çağrıda 94 MB'lık `_all.meta.jsonl` için ~70 ms sürer; süreç-içi
  önbellek sayesinde sonraki `gerekli_mi`/`db_hazir_mi` kontrolleri ~0 ms'dir.

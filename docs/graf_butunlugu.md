# Graf ve indeks bütünlüğü (Ajan 4 — H7, H8, H12, H16, H18 kod tarafı)

Bu belge Dalga 1'de kodlanan davranışı anlatır. Gerçek petek verisine uygulama
(`D:\kovan\spaces\aero-control` ve `makine-ogrenmesi`) Dalga 2'dedir.

## H7 — Graf temizliği kitaplar arası bağı korur (`scripts/graf_norm.py`)

Tekilleştirme artık ilk kaydı tutup diğerlerini atmaz; `seen` sözlüktür ve kaynaklar birleştirilir.

**Temiz varlık kaydı** (`outputs/logs/graph_entities_clean.jsonl`):

| Alan | Anlam |
| --- | --- |
| `kaynaklar` | `[{"book": <slug>, "page": <sayfa veya null>}, ...]` — tüm kaynak kitaplar/sayfalar, tekrar yok |
| `kaynak_sayisi` | `len(kaynaklar)` |
| `kitaplar` | Benzersiz kitap slug'ları (ilk görülme sırası) |
| `ek_aciklamalar` | Aynı varlık için sonraki kayıtlardan gelen farklı açıklamalar (en fazla 5; ilk kaydın `desc`'i boşsa doldurulur) |
| `es_anlamli` | Eş anlam tablosuyla birleşen diğer adlar (yalnız varsa) |

Anahtar: `(fold(ad), tip)`. `fold` Türkçe büyük/küçük harf ve diakritik duyarsızdır
(`Uçak` = `uçak`, `İHA` = `iha`). Aynı adın farklı tipi ayrı varlık kalır (eski davranış).

**Temiz ilişki kaydı** (`outputs/logs/graph_edges_clean.jsonl`): aynı kural `(fold(from), fold(to), tip)`
anahtarıyla uygulanır. Ek alanlar: `kaynaklar`, `kaynak_sayisi`, `kitaplar`, `kanitlar` (tüm benzersiz
kanıt metinleri), `kanit_sayisi`. `evidence` alanı **en uzun** (en bilgilendirici) kanıtı taşır; eşit
uzunlukta ilk kanıt korunur.

**Elle onaylı TR/EN eş anlam tablosu** (`scripts/es_anlam.json`): `{"gruplar": [{"kanonik": "...", "es": [...]}]}`.
Otomatik birleştirme yoktur. Örnek: `Mach sayısı` = `Mach number`, `Hücum açısı` = `Angle of attack`,
`Uçak` = `Aircraft`, `Kalman filtresi` = `Kalman filter`. Bir gruptaki adlar aynı anahtara düşer;
görünen ad tablodaki `kanonik` addır, diğer adlar `es_anlamli` alanına yazılır; ilişki uçları
(`from`/`to`) da kanonik ada çevrilir. Eşleşme fold iledir (`mach sayisi` = `Mach sayısı`).
Bir ad iki grupta olamaz (`es_anlam_yukle` hata verir).

**Kartlar** (`scripts/build_fact_cards.py`, `index/fact_cards/cards.jsonl`): eski alanlar
`name, type, text, books, deg` korunur. Yeni alanlar:

- `kaynaklar`: varlık kayıtları + komşu ilişkilerden birleşik `[{"book","page"}]` (tekrar yok);
- `kaynak_kitaplar`: **tüm** kaynak kitap slug'ları (sıklık sırası, sonra ilk görülme);
- `kaynak_sayisi`: `len(kaynaklar)`;
- `es_anlamli`: eş anlamlı adlar (yoksa `[]`).

`books` alanı geriye uyum için ilk 3 kitaptır; metindeki `Kaynak: ...` satırı ilk 3 kitabı verir,
3'ten fazlaysa `(+N kitap)` eklenir. Örnek (deneme kopyası): `Uçak` kartı `kaynak_sayisi=32`,
`kaynak_kitaplar` 32 kitabın tamamını listeler, `es_anlamli=["Aircraft", "aircraft"]`.

**Gezgin** (`scripts/space_explore.py`): `card "<ad>"` yeni kartlarda `    kaynaklar (N kitap): kitap-a · kitap-b ...`
satırını basar ve `es_anlamli` adlarla da arama yapar (`card "Aircraft"` → `Uçak` kartı); `entity "<ad>"`
varlık satırında `kaynaklar (N): ...` ve `eş anlamlı: ...`, birden çok kitaplı ilişkide
`kaynaklar (N): ...` gösterir. `kaynaklar`/`kaynak_kitaplar` alanı olmayan eski kart/grafik kayıtlarında
çıktı eskisiyle birebir aynıdır.

## H8 — Tazelik damgası: chunk sürümü + model adı (`scripts/build_vector_index.py`)

`<kitap>.stamp.json` alanları: `md_sha1, md_mtime, chunks, model, chunk_surum, seq, built_at`.
`CHUNK_SURUM = "v2"` (chunk v2, `MAX_CHARS=1200`). `model` = `model_adi()`: `MODELDIR` /
`kp.embedding_model_dir()` yolundan çıkarılan mantıksal ad (ör. `bge-m3`; snapshot hash'li yollarda
`bge-m3` sabitine düşer).

`tazelik_karari` sırası (`"atla"` yalnız aşağıdaki koşulların tümü sağlanınca):

1. `npy` veya `meta` yoksa → `"yeniden_gom"`.
2. Stamp dosyası yoksa → `"yeniden_gom"` (stampsız eski indeksin hangi chunk sürümü/model ile
   üretildiği bilinmez; ör. `makine-ogrenmesi` peteği — mtime'a bakılıp atlanmaz).
3. `chunk_surum != "v2"` ya da `model != model_adi()` → `"yeniden_gom"` (eski stamp'larda bu
   alanlar yoktur → yeniden gömülür; H8'in amacı budur).
4. `stamp.md_sha1 != md sha1` → `"yeniden_gom"` (metin değişmiş).
5. Aksi halde `"atla"` (metin aynı; mtime değişse bile).

`--yenile <slug>` stamp'ten bağımsız yeniden gömer. Desteklenen model dışına çıkıldığında da
(ör. başka embedding modeli) stamp `model` alanı farklı olacağından eser yeniden gömülür. Sonuç:
Dalga 2'de eski stamp'lı 90 eser (stamp'larda `chunk_surum` yok) ve `makine-ogrenmesi` peteği
(stampsız; 83 chunk, 500 kar) yeniden indekslenir.

## H12 — Hata varsa sıfırdan farklı çıkış kodu, eski indeks korunur

`_indeksle` hata durumlarını `hatalar` listesine yazar: encode istisnası (`gomme hatasi: ...`),
`npy okunamadi`, `meta okunamadi`, `satir uyumsuzlugu` (`meta N != npy M`), bozuk meta satırı.

- Per-book `npy`/`meta`/`stamp` yalnız **başarılı encode sonrası** atomik yazılır (yarım dosya kalmaz).
- `_all.npy` / `_all.meta.jsonl` **yalnız hiç hata yoksa** yazılır.
- En az bir hata varsa `_all` dosyalarına dokunulmaz (önceki başarılı `_all` bayt bayt korunur), mesaj:
  `HATA: eski _all korundu, hatali eserler: [slug1, slug2] (...)`. Özet: `hatalar`, `all_yazildi=False`,
  `all_korundu=True`, `all_satir=0`, `all_boyut=None`.
- `main` hata varsa ya da hiç geçerli eser/chunk yoksa `1`, tümü başarılıysa `0` döndürür; hatalı eserler
  ayrıca `HATA: N eser indekslenemedi: ...` satırında listelenir.

## H16 — Bozuk satırlar + ontoloji dışı ilişkiler (`scripts/graf_norm.py`)

**Karantina** (`outputs/logs/graph_bozuk.jsonl`): Ham `graph_entities.jsonl` / `graph_edges.jsonl`
içindeki JSON çözülemeyen (veya nesne olmayan) satırlar atılmaz; her biri şu kayıtla yazılır:

`{"dosya": "graph_entities.jsonl"|"graph_edges.jsonl", "satir_no": <1-tabanlı fiziksel satır>, "neden": "<HataTürü>: <mesaj>", "ham": "<satır>", "h": "<12 hex chunk hash>"|null, "h_kaynak": "satir"|"onceki-satir"|"sonraki-satir"|null}`

`h`, satırda `"h"` alanı varsa oradan; yoksa en yakın geçerli komşu satırın `h` alanından çıkarılır
(önce önceki satır, yoksa sonraki). Bulunan hash'ler varsayılan olarak
`outputs/logs/extract_state.json`'dan **düşürülür** (atomik yazım) → `batch_extract.py` sonraki koşuda
bu chunk'ları yeniden çıkarır. Her koşuda aynı satırlar tekrar düşürülmesin diye istenen hash'ler
`outputs/logs/graph_karantina_hashler.json` dosyasına yazılır (idempotent: yeniden çıkarılan chunk'ın
hash'i state'e döndüğünde bir daha silinmez). `--yeniden-cikar-yok` state'e ve işarete dokunmaz;
`--yeniden-cikar-zorla` işareti yok sayıp yeniden düşürür. Sayımlar `outputs/logs/graph_norm_raporu.json`
içindedir (`bozuk_satir`, `yeniden_cikarilacak_hash`, `yeniden_cikarim_istenen`, `state_den_dusen`).
Not: mevcut veride bozuk satırlar uzun bir kaydın kuyruk fragmanıdır; satırda `h` yoktur ve komşu satır
hash'i sezgiseldir (fazla yeniden çıkarım zararsızdır: H7 aynı kaynağı tekrar eklemez). Bozuk satırlar
ham dosyadan silinmez; `graph_bozuk.jsonl` her koşuda ham dosyaların güncel hâlinin karantina anlık
görüntüsüdür. Bozuk satırı içeren varlık/ilişki kaydı da kısmen kaybolmuş olabileceğinden yeniden
çıkarım chunk'ı tümüyle tazeler.

**Ontoloji dışı ilişkiler** (`outputs/logs/graph_edges_ontoloji_disi.jsonl`): `ontology.yaml`
ilişki adları kanonik kümedir. `canonical_rel` sırası: birebir → `tr_upper` (İ/ı/i → I vb.) →
`REL_FIX` yazım tablosu (`MODELLENIR`, `MODELLEREN`, `BELGELERS`, `ETKIER`, `DUYYAR`, ...) → yapısal
bileşik tipteki tek kanonik token (`UCUS_ARACI-MODELLENER->DINAMIK_MOD` → `MODELLENER`,
`KOSULLAR_HATA` → `KOSULLAR`) → tek düzenleme mesafeli (≤2) tek aday. Düz cümle tipler (boşluklu,
küçük harfli sözcük içeren) ve eşlenemeyenler (ör. `SEZER`, tip yerine yazılmış varlık tipi `OLGU_KOSUL`,
boş tip) ayrı dosyaya yazılır. `graph_edges_clean.jsonl`'a **yalnız** ontology ilişki tipleri girer.
Entity tipleri bu değişikliğin dışındadır (eski `canonical_type` korunur).

**Rapor** (`outputs/logs/graph_norm_raporu.json`): ham/temiz sayılar, birleşen varlık/ilişki, çok
kaynaklı varlık/ilişki, eş anlam birleşen, bozuk satır, yeniden çıkarılacak hash, state'ten düşen,
ontoloji dışı ilişki ve tipleri, kimlik filtresi sayıları, tip dağılımları.

Deneme kopyası (23 Aralık 2026, salt-okunur kopya): 151.807 ham varlık / 90.927 ham ilişki →
116.540 varlık / 88.411 ilişki; 35.246 varlık + 2.455 ilişki birleştirildi; çok kaynaklı 4.178 varlık,
111 ilişki; 892 bozuk satır → 439 yeniden çıkarılacak chunk, 379'u state'te bulundu; ontoloji dışı
36 ilişki ayrıldı (önceki 316'nın 280'i kanonik tipe eşlendi). Gerçek petekte arka plan çıkarımı
bittiğindeki sayılar değişecektir.

## H18 — Kimlik filtresi (`kimlikler.json`: `kisisel` / `belirsiz`)

Sözleşme: `<petek>/kimlikler.json` → `{"eserler": {"<slug>": {..., "kullanim": "mevcut"|"acik"|"kisisel"|"belirsiz"}}}`.
`kullanim` (fold ile; `Kişisel` = `kisisel`) `kisisel` veya `belirsiz` olan eserler kullanıcı onayı
gelene kadar yalnız yerel vektör + kelime indeksine girer. Dosya yoksa eski davranış (kısıt yok);
dosya bozuksa uyarı basılır ve kısıt uygulanmaz.

| Bileşen | Davranış |
| --- | --- |
| `batch_extract.py` | `load_chunks` bu eserleri atlar; `main` `kimlik: N eser paylasim disi (kisisel/belirsiz) -> graf cikarimi atlandi: ...` basar; state budama bu hash'leri geçersiz sayar (eski state hash'leri silinir). `--kitap <slug> --temizle` tür/kimlik filtresiz (`_load_chunks_raw`). |
| `graf_norm.py` | Bu eserlerin varlık/ilişki satırları temiz grafa ve ontoloji dışı dosyaya alınmaz (`kimlik_haric` raporda). |
| `build_fact_cards.py` | Bu eserlerin varlık/ilişki satırları kartlara alınmaz (`haric_sluglar` parametresiyle açıkça geçersiz kılınabilir). |
| `space_pack.py` | Paylaşılan paket çıktılarından (manifest.json, index/space_map.json, SPACE_GUIDE.md, README.md, index/toc.jsonl, index/entity_index.tsv) eser, chunk, varlık, ilişki, kart, sembol, tablo, slayt, repo ve ham PDF sayıları çıkarılır; notlara `paylaşım dışı: N eser ...` yazılır (slug adları pakete yazılmaz). |
| Yerel indeksler | `index/vector/*`, `index/lexical.sqlite`, `index/fact_cards/*` dokunulmaz; kişisel eserler yerel arama/kelime indeksinde kalır. Cevap üretiminde kullanılmama filtresi Ajan 3'ün işidir. |

## Sınırlar

- Eş anlam birleştirme yalnız `scripts/es_anlam.json` ile elle yapılır; otomatik çeviri/benzerlik yoktur.
- Varlık/ilişki anahtarı `(ad, tip)` çiftidir; aynı kavram farklı tiplerle ayrı kayıt kalabilir.
- Bozuk satırın `h`'si satırda yoksa komşu satır hash'i sezgiseldir; fazla yeniden çıkarım olabilir
  (maliyet dışında veri kaybı yok; H7 tekrarı birleştirir).
- `entity_index.tsv` `books` sütunu eski biçimde en fazla 2 kitap kalır; tam liste kart `kaynak_kitaplar`
  alanında ve `entity` çıktısındadır.
- `space_pack` filtresi paylaşılan paket dosyalarını etkiler; petek klasörünün tamamı (cleaned, sources,
  yerel index) paylaşılmadan önce ayrıca ayıklanmalıdır.
- Ontoloji dışı entity tipleri (ör. `BELGE_KOSUL_YEDEK`, `KOSULLAR_YOK`) bu iş kapsamında ayrılmadı.
- `docs/grinder.md` ve `docs/space_paketi.md` güncellemeleri Ajan 5'in kapsamındadır.

---
name: kovan-korpus-@@SLUG@@
description: "@@BASLIK@@ — KOVAN bilgi korpusu (RAG): @@ESER_SAYISI@@ eser, @@CHUNK@@ chunk, @@KART@@ kavram kartı, @@VARLIK@@ varlık. Bir soruyu bu korpustan kaynaklı yanıtlamak, alıntılı arama yapmak veya kavram/ilişki bulmak gerektiğinde kullan. Klasör: @@SLUG@@-korpus/ (çevrimdışı; Python 3 stdlib yeterli)."
---

# KOVAN Korpus Skill — @@BASLIK@@

Bu dosya bir **kullanım kılavuzudur (skill)**: yanındaki `@@SLUG@@-korpus/` klasöründeki bilgi korpusunu bir yapay zekâ ajanı olarak **en verimli nasıl arayacağını, okuyacağını ve kaynak göstereceğini** anlatır. Korpus çevrimdışıdır; arama için gereken **her şey** (metinler, lexical indeks, kavram kartları, graf, arama aracı) klasörün içindedir. İnternet, GPU, LLM anahtarı veya ek paket gerekmez — yalnız **Python 3** (standart kütüphane; `sqlite3` FTS5 varsa hızlı, yoksa otomatik yavaş yol) yeterlidir.

> **İlk kural:** Bu dosyayı okuduysan işe `overview` ile başla, soruyu `search` ile ara, bulduğun sayfayı `read` ile **tam metinden doğrula**, cevabı kaynak göstererek yaz. Korpusun söylemediğini uydurma.

## 0. 30 saniyede başla

```bash
# 1) Korpusun özeti (eser sayısı, katmanlar, komutlar)
python @@SLUG@@-korpus/arac/space_explore.py @@SLUG@@-korpus overview

# 2) Sorunun anahtar kelimeleriyle lexical arama (Türkçe-duyarlı BM25; en iyi 5 parça)
python @@SLUG@@-korpus/arac/space_explore.py @@SLUG@@-korpus search "uçak kararlılığı stability" --k 5

# 3) Bulduğun sayfanın TAM metnini oku (kitap = slug, sayfa = aramadaki s.N)
python @@SLUG@@-korpus/arac/space_explore.py @@SLUG@@-korpus read <kitap> <sayfa>

# 4) Kavram özeti ve ilişkiler
python @@SLUG@@-korpus/arac/space_explore.py @@SLUG@@-korpus card "kararlılık"
python @@SLUG@@-korpus/arac/space_explore.py @@SLUG@@-korpus entity "Uçak"
```

- Windows'ta `python` çalışmazsa `py` ya da `python3` deneyin (komutlar aynıdır). Yolu tırnak içine almak için: `"C:\...\@@SLUG@@-korpus\arac\space_explore.py" "C:\...\@@SLUG@@-korpus" search "..."`.
- Bu klasör nerede olursa olsun çalışır (taşınabilir; mutlak yol gömülü değildir).

## 1. Bu korpusta ne var?

| Özellik | Değer |
|---|---|
| Başlık | @@BASLIK@@ |
| Kapsam | @@KAPSAM_NOTU@@ |
| Eser | **@@ESER_SAYISI@@** |
| Chunk (parça) | **@@CHUNK@@** |
| Kavram kartı | **@@KART@@** |
| Graf | **@@VARLIK@@** varlık · **@@ILISKI@@** ilişki |
| Üretim | @@URETIM@@ · KOVAN `korpus_paketi.py` (`kovan-korpus/1`) |
| Boyut | klasör ≈ @@BOYUT@@ MB · zip ≈ @@ZIP_BOYUT@@ MB |

### Eserler

| Eser (slug) | Chunk | Sayfa | Markdown KB |
|---|---:|---:|---:|
@@ESER_TABLOSU@@

## 2. Klasör yapısı — her şey `@@SLUG@@-korpus/` içinde

```text
@@SLUG@@-korpus/
├─ arac/space_explore.py        ← arama/okuma aracı (tek dosya; yalnız stdlib)
├─ arac/lexical_indeks.py       ← FTS5 hızlı arama modülü (space_explore otomatik kullanır)
├─ manifest.json                ← sayılar, eserler, katmanlar, kapsam/paylaşım bilgisi
├─ cleaned/<eser>/<eser>.md     ← eserin TAM metni (Markdown; sayfa başı işaretleri <!-- s.N -->)
├─ cleaned/<eser>/_meta.json    ← kaynak türü, dönüştürücü (ocr / pypdf …)
├─ index/lexical.sqlite         ← FTS5 BM25 indeksi (chunks + chunks_fts + meta)
├─ index/vector/_all.meta.jsonl ← @@CHUNK@@ chunk kaydı: {"book","p0","p1","text","kind","loc"}
├─ index/fact_cards/cards.jsonl ← kavram kartları (LLM özeti; kaynak kitaplar + derece)
├─ index/fact_cards/cards.pages.tsv ← kart → önerilen sayfa(lar)
├─ index/toc.jsonl              ← kitap – sayfa – başlık
├─ index/entity_index.tsv       ← varlık adı, tür, derece, kitaplar, 90 karakter açıklama
├─ index/space_map.json         ← kompakt harita (katmanlar, komutlar, en yüksek dereceli varlıklar)
├─ outputs/logs/graph_entities_clean.jsonl ← graf varlıkları {"h","file","name","type","desc"}
├─ outputs/logs/graph_edges_clean.jsonl    ← graf ilişkileri {"h","file","from","to","type","evidence"}
├─ kimlikler.json               ← eser kimliği / kullanım hakkı kayıtları (bu kopyada yalnız bu eserler)
└─ README.md                    ← kısa özet (bu dosyaya ve araca işaret eder)
```

`SKILL.md` (bu dosya) zip kökünde, `@@SLUG@@-korpus/` klasörünün **yanındadır**. Klasörü taşısanız da çalışır; komutlarda klasör yolunu güncel tutun.

## 3. Arama stratejisi — en verimli kullanım

Korpusta iki tamamlayıcı yol vardır:

1. **Lexical arama** (`search`, `read`) — kelime eşleşmesi, BM25/FTS5 sıralaması; hızlı, deterministik, alıntı için sayfa verir.
2. **Kavram katmanı** (`card`, `entity`, `toc`, `books`) — LLM'in çıkardığı kavram özetleri, sayfa önerileri, graf ilişkileri.

Anlamsal (embedding) arama bu korpusta **yoktur**. Onun yerine sorguyu zenginleştirin ve kavram katmanını kullanın.

### 3.1 Doğru sorgu yazma (Türkçe ↔ İngilizce köprü)

- Metinlerin çoğu İngilizcedir. Türkçe terimi **İngilizcesiyle birlikte** yazın:
  `search "otorotasyon autorotation"`, `search "kararlılık stability"`, `search "kontrol yüzeyi control surface"`.
- Türkçe karakterler sadeleştirilir (`Uçak` = `ucak`, `kararlılık` = `kararlilik`); büyük/küçük harf ve `camelCase`/`snake_case` bölünür (`getHTTPResponse` → `get`, `http`, `response`).
- Teknik özel adları tam yazın: `Routh-Hurwitz`, `Kalman filtresi`, `PID`, `autorotation`.
- Çok genel kelimeler (sistem, kontrol, denklem, model) tek başına gürültü getirir; yanına **ayırt edici** bir terim ekleyin.
- Sonuç azsa eş anlamlıları deneyin: `trim` ↔ `trimming`, `stall` ↔ `stall speed`, `kontrol yüzeyi` ↔ `control surface`, `otorotasyon` ↔ `autorotation`.
- `--k 5` iyi bir başlangıçtır (3 = hızlı bakış, 8 = kapsamlı tarama). `--kind book` varsayılandır.
- `search` çıktısında eşleşmeyen terimler `not:` satırında görünür; o terimi çıkarıp başka sözcük deneyin.

### 3.2 Önerilen akış

1. **`overview`** → kaç eser, hangi katmanlar.
2. **`search "<sorgu>"`** → en iyi 5 chunk: skor, `kitap s.N` (p0–p1) ve ~300 karakter bağlam.
3. En umut verici 1–2 sonucu **`read <kitap> <sayfa>`** ile **tam sayfa bloğunda** okuyun (arama yalnız özet gösterir; karar için tam sayfa gerekir; uzun sayfada `--parca 2` ile devam).
4. Kavram tanımı için **`card "<kavram>"`** (özet + kaynak kitaplar + sayfa önerisi), kavramın komşuları için **`entity "<ad>"`**.
5. Gerekirse `cleaned/<kitap>/<kitap>.md` dosyasını doğrudan açın / `rg -i "terim" @@SLUG@@-korpus/cleaned` ile grep'leyin.
6. Cevabı yazın ve **her iddia için kaynak gösterin** (§3.4).

### 3.3 Token disiplini

- `space_explore.py` çıktıları varsayılan **1200 token** bütçesiyle sınırlıdır; sonunda `[~N token]` yazar. Gerekmedikçe `--max-tokens` büyütmeyin.
- Büyük dosyaları (`_all.meta.jsonl`, `cards.jsonl`, `graph_*.jsonl`, `lexical.sqlite`) **doğrudan okumayın**; komutları kullanın.
- Önce `search --k 3`, sonra seçtiğiniz 1–2 sayfayı `read` — tüm kitabı okumak yerine bu akış yeterlidir.
- `toc <kitap>` çoğu kitapta yalnız belge başlığını döndürür; asıl yol `search` + `read`'dir.

### 3.4 Kaynak gösterme (zorunlu)

Cevabınızın sonunda kullandığınız her kaynağı şöyle listeleyin:

```text
Kaynaklar:
[K1] <kitap-slug>, s.<sayfa> — "<kısa alıntı>" (search/read)
[K2] ...
```

- Sayfa numarası `search`/`read` çıktısındaki `s.N` değeridir (markdown'daki `<!-- s.N -->` işaretinden gelir).
- Kart kullandıysanız: `[K1] card: <kart adı> → <kitap>, s.<sayfa> (cards.pages.tsv önerisi)`.
- Bir iddiayı `read` ile tam metinden doğrulayamadıysanız bunu belirtin ("özet/kart bilgisi; tam metinde doğrulanmadı").
- Bulamadığınız konuda **"Bu konuda korpusta yeterli bilgi yok"** deyin; ne aradığınızı (denenen terimler) yazın. Uydurma cevap yasaktır.
- Sayfa `0` ise (sayfa işareti olmayan eser) `s.0` yazmayın; başlık adı veya `cleaned/<kitap>` konumunu belirtin.

## 4. Komut kartı — `space_explore.py`

Kullanım: `python @@SLUG@@-korpus/arac/space_explore.py @@SLUG@@-korpus <komut> [seçenekler]`

| Komut | Ne yapar | Örnek |
|---|---|---|
| `overview` | sayılar, türler, katmanlar, komutlar | `overview` |
| `books` | eser listesi: slug, tür, chunk, sayfa | `books` |
| `toc <kitap> [--page N]` | kitabın başlıkları (`index/toc.jsonl`) | `toc routh-hurwitz` |
| `search "<sorgu>" [--k N] [--kind K]` | lexical BM25 (FTS5 hızlı yol; gerekirse yavaş yol) | `search "uçak kararlılığı stability" --k 5` |
| `read <kitap> <sayfa> [--parca N]` | cleaned md'deki sayfa bloğunun **tam metni** | `read faa-hfh-helicopter-flying-handbook 142` |
| `card "<ad>"` | kavram kartı (en fazla 3) + sayfa önerisi | `card "kararlılık"` |
| `entity "<ad>"` | graf varlığı + ilişkiler (en fazla 10), kanıt sayfası | `entity "Uçak"` |
| `stats` | dosya bazlı sayımlar | `stats` |

Seçenekler: `--max-tokens N` (çıktı bütçesi, varsayılan 1200), `--kind K` (arama türü; bu korpusta kitaplar `book`), `--parca N` (`read`: uzun sayfanın N. dilimi), `-h/--help`.

İpuçları:
- Çıktı sonundaki `[~N token]` bir maliyet göstergesidir; ajan bağlamınızı buna göre yönetin.
- `search` sonucunda skorlar kendi aralarında karşılaştırılır; mutlak bir "doğruluk" değildir. İlk sonuç her zaman en iyi cevap değildir — başlığa ve `read` metnine bakın.
- `read` sayfa boyu uzunsa `[kırpıldı]` notu ve `--parca K` ipucu verir.

## 5. Örnek oturum (bu korpustan gerçek çıktı)

**Örnek soru:** "@@ORNEK_SORU@@"

```text
$ python @@SLUG@@-korpus/arac/space_explore.py @@SLUG@@-korpus search "@@ORNEK_SORU@@" --k 3
@@ORNEK_ARAMA@@
```

```text
$ python @@SLUG@@-korpus/arac/space_explore.py @@SLUG@@-korpus read @@ORNEK_KITAP@@ @@ORNEK_SAYFA@@ --max-tokens 400
@@ORNEK_OKUMA@@
```

→ Cevap: yukarıdaki `read` metnine dayanarak yazılır ve sonunda `Kaynaklar: [K1] @@ORNEK_KITAP@@, s.@@ORNEK_SAYFA@@` verilir.

**Korpusta olmayan soru:** `search` 0 eşleşme, `card`/`entity` sonuç yok → "Bu konuda korpusta yeterli bilgi yok" → **uydurma yok**.

## 6. Veri alanları (gerekirse)

| Dosya | Kayıt biçimi |
|---|---|
| `index/vector/_all.meta.jsonl` | her satır bir chunk: `{"book","p0","p1","text","kind","loc"}` (p0–p1 = sayfa aralığı) |
| `cleaned/<eser>/<eser>.md` | Markdown; sayfa başları `<!-- s.N -->`; `_meta.json`: `{"kaynak":"ocr"\|"pypdf", "donusturucu", ...}` |
| `index/fact_cards/cards.jsonl` | `{"name","type","text","books"/"kaynak_kitaplar","deg",...}` |
| `outputs/logs/graph_entities_clean.jsonl` | `{"h","file","name","type","desc"}` |
| `outputs/logs/graph_edges_clean.jsonl` | `{"h","file","from","to","type","evidence"}` |
| `index/lexical.sqlite` | `chunks(id, book, p0, p1, text, kind, loc, dl)`, `chunks_fts(tokens)` (FTS5 contentless, unicode61), `meta(anahtar, deger)` |
| `manifest.json` | `format_version`, `slug`, `title`, `counts`, `books[]`, `layers`, `paylasim`, `korpus` (bu kopyanın kapsamı/üretim imzası) |

`lexical.sqlite`'ı kendiniz sorgulamak isterseniz: `SELECT ... FROM chunks_fts JOIN chunks ON chunks.id = chunks_fts.rowid WHERE chunks_fts MATCH ? ORDER BY bm25(chunks_fts)` (token'lar `space_explore.fold` ile sadeleştirilir; hazır yol için `arac/lexical_indeks.py` → `ara()`).

## 7. Sınırlar ve dürüst notlar

- **Kapsam:** Bu kopyada yalnız yukarıdaki **@@ESER_SAYISI@@ eser** vardır (kapsam: @@KAPSAM@@). Başka eserler bu korpusta yoktur; olmayan bir şeyi "korpusta var" diye anlatmayın.
- **Anlamsal arama yok:** embedding tabanlı benzerlik araması bu korpusta yoktur; lexical + kart + graf ile çalışın. Gerektiğinde sorguyu eş anlamlılarla genişletin.
- **OCR gürültüsü:** bazı eserler OCR'dan gelir; tek tük bozuk sözcük/sayı olabilir. Sayı, formül ve tarihleri mümkünse `read` ile tam sayfadan doğrulayın.
- **Kartlar LLM özetidir:** `card`/`entity` çıktıları eserin kendisi değildir; kritik iddiaları `read` ile metinden doğrulayın.
- **Hızlı yol notu:** @@FTS_NOTU@@
- **Kendi kendine yeterlilik:** Arama için gereken her şey (`arac/` + veri) bu klasördedir; internet, GPU, ek kurulum veya KOVAN çalışma zamanı gerekmez.
- **Gizlilik/kullanım:** Kapsam notu: @@KAPSAM_NOTU@@

## 8. Yenileme / bakım

- Bu kopya **@@URETIM@@** tarihlidir. Kaynak petek güncellendiyse (yeni eser, yeni OCR, yeni kart/graf) KOVAN panelinde **Korpuslar → Yenile** ile ya da:
  `python scripts/korpus_paketi.py --space <petek> --dogrula`
  komutuyla yeniden üretin. `manifest.json → korpus.kaynak_imza` bayatlığı yakalamak içindir.
- Korpus üretimi kaynak peteğe **yazmaz**; yalnız okur ve `<petek>/outputs/korpus/` altına yeni kopya bırakır.

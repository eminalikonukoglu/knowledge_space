# KOVAN 2.0 — "Her Şey Tüm Her Şeyiyle İşleniyor mu?" İçerik Bütünlüğü Analizi (2026-12-23)

> **8. tur güncellemesi (2026-12-23):** Bu rapordaki açıkların çoğu aynı gün düzeltildi; bağımsız doğrulama: docs/duzeltme_dogrulama_8_2026-12-23.md.

**Soru (kullanıcı):** *"peki her şey gerçekten tüm her şeyi ile işlenebiliyor mu? analiz et"*
**Taban:** HEAD `54c1b1c` (7. tur sonu) · **Yöntem:** 2 bağımsız denetçi ajan, temp space'lerde gerçek dosya üretip dönüştürme + indeks + katman deneyleri (gerçek space'e yazılmadı, kod değiştirilmedi). Ham raporlar: `k8_analiz_A.md`, `k8_analiz_B.md` (deney artefaktları `Temp\ivmex\k8_A`, `k8_B`).

## 0. Tek cümlelik cevap

**Hayır — "her dosya kabul edilir ve uzaya bir kayıt olarak girer" doğru; "her dosyanın tüm içeriği her katmanda eksiksiz işlenir" değil.**
Depolama + arama katmanı (vektör, FTS5 `search`, `read`, `search --kind`) **tüm türleri** kapsıyor ve metin ailelerinin çoğu birebir tam. Ancak: (1) **LLM grafı + fact-card + `card`/`entity` yalnız `kind=="book"`** (PDF/txt/md) için çalışıyor — docx/xlsx/pptx/csv/html/epub/ipynb/py/repo/text/image/binary eserleri graf/kart katmanında **yok** (deneyde 38 eserin 594/614 chunk'ı = %97 graf dışı); (2) **ofis/PDF'te yapısal içerik kaybı:** xlsx hücre yorumları BUG (commentList), *grafikler ve görseller* (xlsx+pptx), `.ods/.xls` formülleri, docx **OMML denklemleri**, PDF'te **şekil/tablo/denklem** (native pypdf düz metin; 87 kitapta 0 görsel; 29.331 Figure ref, 2.369 Table ref'in çoğu tablosuz, 13.423 Eq. ref'in çoğu LaTeX'siz); 5 bozuk OCR kitabı hâlâ eski md; 50k satır / 200 sütun kırpma; (3) **metin/kod tarafı:** Python'da modül seviyesi çalıştırılabilir kod yok, RTF tablo/vurgu, ipynb PNG çıktıları, EPUB/HTML görselleri, `read` varsayılan 4800 kar kırpma; (4) arşiv/medya/eski Office ve zip içi ofis/PDF/görsel yalnız katalog/atlandı. Bugünkü gerçek korpus **%100 `book`** (90 PDF/md) olduğundan bu açıklar mevcut `aero-control` verisinde kısmen görünür (PDF yapı kaybı + 5 bozuk OCR kitabı); yeni tür yüklendiğinde graf/kart ve ofis açıkları da eklenir. Görsel tasviri canlı testte güvenilir (başlık/eksen/12/45/not kutusu birebir; örtülen "88" okunamadı → dürüst tahmin).

## 1. Bugünkü gerçek korpus bağlamı

| Space | kinds | counts |
|---|---|---|
| `aero-control` | `{'book': 90}` | 90 eser · **56.050 chunk** · 120.330 varlık · 91.314 ilişki · 117.631 kart · sembol 0 · tablo 0 · slayt 0 · repo 0 |
| `makine-ogrenmesi` | (manifest kinds yok; 6 eser) | 6 eser · 83 chunk · 926 varlık · 868 ilişki · 857 kart |

## 2. Katman × kind matrisi (deney: 38 eser, 1.679 chunk, 11 kind)

| kind | cleaned md | vektör + FTS + `search` | `read` (s.N) | LLM grafı (`GRAF_KINDS=("book",)`) | kart / `card` / `entity` / `kanit_sayfa` | `symbols.tsv` | `tables.jsonl` |
|---|---|---|---|---|---|---|---|
| `book` (pdf/txt/md) | ✓ | ✓ | ✓ | **✓** | ✓ (graf varlığı varsa) | — | — |
| `docx` | ✓ | ✓ | ✓ | **✗** (kind `docx` ≠ `book`) | ✗ | — | — |
| `text` (json/yaml/xml/log/svg/rtf/js/ts/c/java/go/rs…) | ✓ | ✓ | ✓ | ✗ | ✗ | — | — |
| `csv` (csv/tsv) | ✓ | ✓ | ✓ | ✗ | ✗ | — | ✓ |
| `xlsx` (xlsx/xlsm/xls/ods) | ✓ | ✓ | ✓ | ✗ | ✗ | — | ✓ |
| `pptx` | ✓ | ✓ | ✓ | ✗ | ✗ | — | ✓ (tablolar) / slides.jsonl |
| `html` / `epub` / `ipynb` | ✓ | ✓ | ✓ | ✗ | ✗ | — | — |
| `py` | ✓ | ✓ | ✓ | ✗ | ✗ | ✓ | — |
| `repo` | ✓ | ✓ | ✓ | ✗ | ✗ | ✓ | — |
| `image` (görsel açıklaması) | ✓ | ✓ | ✓ | ✗ | ✗ | — | — |
| `binary` (mp3/wav/mp4/doc/ppt/tar/gz/7z/rar/bin) | ✓ (katalog) | ✓ | ✓ | ✗ | ✗ | — | — |

- **Vektör + FTS5 + `read` hepsi:** 38/38 eser, 1.679 chunk; `search --kind text|code|csv|xlsx|image|binary|py|repo|ipynb…` FTS5 hızlı yolda ve fallback'te doğru çalışıyor (`code` = py+repo). `overview`/`books`/manifest v2 kind'ları gösteriyor.
- **Graf dışı:** 594/614 chunk (**%97**), 34/38 eser (`batch_extract.GRAF_KINDS=("book",)`, `batch_extract.py:57`). `build_fact_cards` yalnız `graph_*_clean.jsonl` okur (`build_fact_cards.py:47-48`) → graf dışı türler için varlık kartı yok. Deney: xlsx'teki "Rüzgar türbini verimi" için `card "türbini"` → **bulunamadı**, `entity "turbini"` → **bulunamadı**; `search "türbini" --kind xlsx` → 1 eşleşme.

## 3. Ofis + PDF + DOCX içerik bütünlüğü — A denetimi

### 3.1 XLSX / XLS / ODS (`a_ozellikli.xlsx`, `a_buyuk.xlsx`, `a_genis.xlsx`, `a_ozellikli.ods`)

| Özellik | Durum | Kanıt / not |
|---|---|---|
| Hücre değerleri, formül + önbellek | ✅ | `=B3*C3 (önbellek: 21)`, `(önbellek yok)` |
| Tarih, birleşik hücre, gizli sayfa, adlandırılmış aralık, Excel tablosu (ListObject) | ✅ | md/meta |
| **Hücre yorumları** | ❌ **BUG** | Standart `xl/comments1.xml`'de `<comment>` → `<commentList>` altında; `ofis_donustur.py:720-726` yalnız kök çocuklarını gezdiği için **hiçbir yorum çıkmıyor** (md'de `Yorum` yok, meta `comments` boş). Test fixture'ında yorum yok → yakalanmamış |
| **Grafik (chart)** | ❌ | `GRAFIK-BASLIGI-KAYBOLDU`; eksen başlıkları/seri/değer yok; yalnız kaynak hücreler (`Oca/Şub/Mar`) duruyor |
| **Görsel (resim)** | ❌ | varlığı/sayısı/alt metni bile yok |
| Veri doğrulama, koşullu biçimlendirme, sütun genişliği, yüzde/para biçimi | ❌ | çıkmıyor |
| 50.100 satır × 3 sütun | ⚠️ | **50.000 satır** (100 satır kayıp; `kırpıldı` + `truncated:true`; kayıp miktarı yazılmıyor) |
| 210 sütun | ⚠️ | **200 sütun** (10 sütun kayıp) |
| Geniş sayfa blokları | ⚠️ | 2400 kar sınırında **hücre ortasından bölünüyor** (`K44` ikiye bölünmüş) |
| Birleşik başlık satırlı tabloda `tables.jsonl.headers` | ⚠️ | `['Satış Raporu','',…]` yanlış |
| `.ods` / `.xls` (calamine) | ⚠️ | yalnız **değer** (`12`, `21`), **formül metni yok** (`0 formül`) |

### 3.2 PPTX (`b_sunum.pptx`, 6 slayt)

| Özellik | Durum | Kanıt / not |
|---|---|---|
| Başlık, madde düzeyleri, tablo (+`tables.jsonl`), konuşmacı notu, grup içi metin, düz metin kutusu, gizli slayt işareti | ✅ | md/meta |
| **Grafik slaytı** | ❌ | `_(boş slayt)_` — kategoriler/seri/başlık/değerler yok |
| **Görsel** | ❌ | yalnız `_(1 görsel)_`; **alt metin (`ALT-METIN-KANAT-PROFILI`), ad ve içerik yok** (tasvir hattına girmiyor) |
| Başlıksız slayt | ⚠️ | ilk madde başlığa terfi ediyor (yapı kayması) |
| A yolu (stdlib) | ✅ | B ile aynı md |

### 3.3 DOCX (`c_rapor.docx`, XML enjeksiyonlu)

| Özellik | Durum | Kanıt / not |
|---|---|---|
| Başlık, kalın/italik, madde + numaralı liste, tablo, üstbilgi/altbilgi, dipnot, yorum, izlenen ekleme, metin kutusu, görsel alt metni | ✅ | mammoth/python-docx zengin yolu |
| **OMML denklem** (`x² + a/b`) | ❌ | tamamen kayıp — yalnız `Denklem:` satırı; mammoth `Unrecognised element … oMath` |
| İzlenen silme | ❌ | sessizce düşüyor |
| Görsel | ⚠️ | `data:image/png;base64,…` (2.467 kar) md'ye gömülüyor (metin aramada gürültü; tasvir yok) |
| Tablo başlık satırı | ⚠️ | boş başlık satırıyla geliyor |
| `_meta.json` engine alanı | ⚠️ | yok |
| A yolu (kütüphane yok) | ❌ | üstbilgi/altbilgi/dipnot/yorum/görsel/biçim tamamen gider; yalnız python-docx varsa izlenen ekleme + metin kutusu + görsel gider |

### 3.4 PDF (kod + gerçek space 90 kitap salt okuma)

- Native çıkarım **pypdf `extract_text()`** (fallback pypdfium2 `get_text_range()`) — **yalnız düz metin**; pdfplumber hiç kullanılmıyor; **tablo/görsel/denklem çıkarımı yok**; marker yalnız taranmış (OCR) yolunda (`extract_images=False`).

| Ölçüm (90 kitap / 27.684 sayfa) | Sonuç |
|---|---|
| Görsel linki (`![](`) | **25 link / 1 kitap** (UAV); naval'da 29 jpeg diskte **yetim** (md'de 0 link); **87 kitapta hiç görsel yok** |
| Figure/Fig. referansı | **29.331 ref / 88 kitap**; sayfaların **%43,8'i** (12.114/27.684) figure referanslı |
| Table referansı | **2.369 ref / 63 kitap**; gerçek pipe tablo yalnız **4 kitapta 462 satır** (marker yapısı); **59 kitapta 2.103 tablo referansı var, 0 tablo** |
| Denklem (Eq.) referansı | **13.423 ref / 56 kitap**; LaTeX yalnız **5 kitapta**; **52 kitapta 13.204 referans LaTeX'siz bozuk düz metin** |
| Taranmış 1 s. görüntü-PDF `--kuru-kosu` | `yol: marker_single` (`native-red: metin-yok`, RAM yeterli); 150 sayfa veya RAM 0.4 GB → `marker_dilimli` (dilim 25); `extract_images=False` |
| **5 bozuk OCR kitap** | `native_kalite` 5/5 red; ama md mtime ≥ pdf → `done()` "ZATEN VAR" deyip atlıyor → eski bozuk md'ler duruyor; `--redo adaptive-control` planı: `marker_dilimli`, 461 s., **gerekli 9.8 GB > limit 4 GB** (dilimle mümkün) |

## 5. Kayıp / kısmi içerik özeti — B denetimi (metin/kod/repo/zip/medya/görsel)

### 5.1 Tam olanlar (deneyle kanıtlı)

| Girdi | Sonuç |
|---|---|
| 7000 kar tek satırlı `.txt` (boşluksuz) | cleaned md'de **birebir** (7000/7000); `chunk_book` → 6 chunk ≤1200 (1200×5 + 1000), kayıp 0. *(Not: tek sayfa dev blok; `read` varsayılanı 4800 kar'da kırpar → `--max-tokens 5000` gerekir.)* |
| `.txt` 60.690 kar / 400 satır | depoda tam; md **tek blok** (60.690 kar); chunk'lar 56 × ≤1199; `read s.1` varsayılanı ~4.789 kar gösterir |
| `.csv` 5000×4, cp1254 | **5000/5000 satır**, 127 blok (max 2.389 kar), pipe tablo, `rows=5000`; `tables.jsonl` `A1:D5001`; Türkçe doğru |
| `.json` 1,82 M kar | md'de **birebir** (1.819.912 kar → 1300 chunk ≤1200) |
| `.yaml`, `.log`, `.xml`, `.svg`, `.md` (front-matter) | metin/etiket tam (svg: `<text>` + XML etiketleri) |
| `.html` | script/style/noscript atılmış; tablo pipe, `<pre>` fence, `img alt` → `![alt](src)` |
| `.epub` (2 bölüm) | metin tam; **görsel yalnız alt metin** |
| `.ipynb` | md + kod + **text çıktı** + hata var; **PNG/base64 çıktı yok** |
| `.py` (cp1254 çerezli) | encoding doğru; tüm fonksiyon/sınıf gövdeleri tam; `symbols.jsonl` ✓; **modül seviyesi çalıştırılabilir ifadeler yok** |
| Diğer diller (`.js .ts .c .java .go .rs`) | `kind:"text"` satır satır tam; sembol çıkarımı yok (P1 tree-sitter) |

### 5.2 Kısmi / kayıp (önem sırasıyla)

| # | Kayıp | Kanıt (deney) | Önem |
|---|---|---|---|
| B1 | **Graf → kart → entity yalnız `book`** | 38 eserin 594/614 chunk'ı (%97) graf dışı; `card`/`entity` xlsx kavramını bulamıyor, `search --kind xlsx` buluyor | **Kritik** (yeni türlerde) |
| B2 | **Python modül seviyesi kod yok** | `if __name__ == "__main__":` gövdesi, top-level print/atama/çağrı, ALL_CAPS olmayan modül değişkenleri md'de **yok** (tek dosya + repo `.py`); ALL_CAPS sabitler 60 kar özet | **Kritik/orta** |
| B3 | **Arşiv/medya/eski Office + zip içi** | `.tar/.tar.gz/.gz/.7z/.rar`, `.mp3/.wav/.mp4`, `.doc/.ppt` → yalnız `binary` katalog; zip içindeki `.xlsx/.docx/.pdf/.png` `repo_donustur`'da **atlandı**; iç içe zip açılmaz | **Kritik** |
| B4 | Standalone metin uzantısı boşlukları | `.css .scss .less .plist .pyw .markdown .text .cls .asciidoc` → `binary` katalog (repo içinde metin sayılıyor; `metin_donustur.GENEL_METIN_UZANTILARI` eksik) | Orta |
| B5 | RTF | vurgu (bold/italic) ve tablo yapısı kayıp (düz metin+unicode tam) | Orta |
| B6 | IPYNB görsel çıktıları | base64 PNG çıktıları yok (`<Figure ...>` / `[görsel çıktı]`); çıktı 600/1200 kar kırpılır | Orta |
| B7 | EPUB/HTML içi görseller | yalnız `![alt](src)`; görsel tasvir hattına girmiyor | Orta |
| B8 | `read` varsayılan kırpma | `finish()` = `max_tokens*4` kar; varsayılan 1200 token = **4800 kar**; 7000 kar txt `--max-tokens 5000` istedi; 60.690 kar ve 1,82 M kar dosyalar varsayılanla ilk ~4800 kar | Orta |
| B9 | `txt/md/docx/genel metin` md bloklama | ≤2400 blok kuralı bu hatta yok: 7000 kar tek blok, 1,82 M kar tek sayfa (vektör chunk'ları ≤1200 yine tam) | Orta |
| B10 | `.bozuk.py` (SyntaxError) | cleaned hiç üretilmez (intake reddi; orijinal `rejected/on_kontrol`'de kalır) | Orta |

### 5.3 Görsel tasviri kalitesi — 1 canlı çağrı (800×500 grafik benzeri PNG)

- **Sonuç:** hata yok · **2.455 kar / 365 kelime** · **8,68 sn** · 2 sayfa (2278 + 202 kar).
- **Birebir doğru:** başlık "Rüzgar Hızı – İtki Eğrisi" · y ekseni "İtki (N)" 0–100 (20'lik) · x ekseni "Hız (m/s)" 0–40 (5'lik) · mavi çubuk **12** · yeşil çubuk **45** · not kutusu "Not: Deney 3, 2026" · renkler ve eğilim (+33 N, ~+39 N, konveks).
- **Yakalanmayan:** turuncu çubuğun **"88"** etiketi — çizimde not kutusu etiketi gerçekten örtmüştü; model "okunamıyor, ~83–84 N (tepe pikselinden)" dedi (halüsinasyon yok, dürüst).
- **Yorum:** görsel→metin tasviri **güvenilir ve zengin**, ancak birebir OCR değil: örtülen/çok küçük metin ve pikselden okunan sayılar kesin değil; sayısal doğruluk için OCR/çapraz kontrol yok. `gorsel_hazirla` >2000 px veya >4 MB görseli küçültür/yeniden kodlar; GIF'in yalnız ilk karesi işlenir (`kare` sayılır); HEIC/AVIF PIL'in çözebilmesine bağlı; bozuk görselde API'siz "Açıklama alınamadı" sayfası.

## 6. Öncelikli açıklar ve çözüm yönleri

| # | Açık | Çözüm yönü | Efor |
|---|---|---|---|
| 1 | Graf/kart/entity yalnız `book` (docx dahil değil) | `GRAF_KINDS`'ı docx/xlsx/pptx/csv/html/epub/ipynb/py/repo için genişlet (maliyet ↑) **veya** kitap dışı türler için hafif/deterministik kart-entity üret; `docx`'in `book` sayılmaması kararı gözden geçir | M–L |
| 2 | Python modül seviyesi kod kaybı | `kod_donustur` modül sayfasına "## Modül kodu" bloğu (top-level çalıştırılabilir ifadeler, tüm sabitler) veya kaynak tam metnini yedek sayfa yap | S–M |
| 3 | Arşiv/medya/eski Office; zip içi Office/PDF/görsel; iç içe zip | Zip'ten çıkan ofis/PDF/görselleri normal hatlara yönlendir (özyinelemeli, limitli); `.tar/.gz` çıkarma; ses/video için transkripsiyon (faster-whisper) opsiyonu; `.doc/.ppt` için OLE çıkarıcı | L |
| 4 | Standalone `.css/.pyw/.plist…` katalog | `metin_donustur.GENEL_METIN_UZANTILARI`'nı `repo_donustur.METIN_UZANTILAR` ile senkronla (8 uzantı) | S |
| 5 | `read` 4800 kar varsayılan kırpma + dev tek-sayfa blokları | `read`'e sayfa/blok içi `--offset/--parca` veya `txt/md` hattına da ≤2400 bloklama; `--max-tokens` notu | S–M |
| 6 | ipynb PNG / EPUB-HTML görselleri | ipynb görsel çıktılarını ve EPUB/HTML `img` kaynaklarını `gorsel_donustur` hattına gönder (çıkar → tasvir) | M |
| 7 | Görsel tasvirde sayısal kesinlik / HEIC-AVIF / GIF | İsteğe bağlı OCR çapraz kontrolü (Surya/RapidOCR); çok kareli GIF'te kare seçimi; PIL heic/avif eklentisi | M |
| 8 | RTF tablo/vurgu | RTF'yi HTML'e çeviren küçük çözücü veya pandoc opsiyonu | S |

| 9 | **XLSX yorum BUG'ı** (`commentList` altındaki `<comment>` okunmuyor) | `ofis_donustur._xlsx_sayfa_yapi`: yorumları `.//{ns}comment` (tüm torunlar) gez veya `commentList`'e in; fixture'a yorum ekle | S |
| 10 | XLSX/PPTX grafik + görsel + üstveri (alt metin, ad) kaybı | Grafik XML'inden başlık/kategoriler/seriler/değerler çıkar (çubuk/pasta/çizgi); görselleri `sources/raw` gibi çıkarıp `gorsel_donustur` tasvirine gönder; en az alt metin+ad+sayı yaz | M–L |
| 11 | DOCX OMML denklem + izlenen silme | OMML'yi satır içi metne/LaTeX'e çevir (mammoth dönüştürücüsü veya `m:oMath` XML yürüyüşü); izlenen silmeyi işaretle; görsel base64 yerine `gorsel_donustur` tasviri | M |
| 12 | **PDF yapı kaybı** (native pypdf düz metin) | Native PDF'ler için de marker layout (`--mode fast`?) veya `pdfplumber.extract_tables` ile tablo, `pypdfium2` render + görsel tasviri/OCR; denklemler için OCR motoru | L |
| 13 | 5 bozuk OCR kitabın md'si eski; `done()` md mtime'a bakıp atlıyor | `--redo <slug>` ile `marker_dilimli` (dilim 25, RAM ~0.7–1.5 GB, 461 s → dilim dilim) gece koşusu; `done()` kalite kontrolünü de çağırsın (opsiyonel bayrak) | M–L (GPU koşu) |
| 14 | 50k satır/200 sütun kırpma raporu, hücre ortası bölme, tablo başlığı | Kayıp miktarını `_meta`/md notuna yaz (`… 100 satır kırpıldı`); blokları satır sınırından böl; birleşik başlıkta headers'ı temizle | S–M |

## 7. Sonuç

- **"Her dosya kabul edilir mi?"** Evet — 141 uzantı + uzantısız adlar + repo + zip + bilinmeyen (ikili katalog); `_desteklenmeyen` yok; yalnız güvenlik gereği (gizliler, bozuk/makrolu/şifreli arşiv) ret.
- **"Tüm her şeyiyle işlenir mi?"** **Kısmen.** Metin aileleri, CSV, ofis tabloları (kayıp detaylarla), Python sembolleri, PDF metni → tam/iyi; ancak **PDF şekil/tablo/denklem yapısı** (native pypdf düz metin; 87 kitapta 0 görsel; 5 bozuk OCR kitabı eski md), **xlsx yorum BUG'ı + xlsx/pptx grafik-görsel kaybı + .ods/.xls formülleri + docx OMML denklemi**, **50k satır / 200 sütun kırpma**, **graf-kart katmanı (kitap dışı türler)**, **arşiv/medya/eski Office/zip içi içerik**, **Python modül seviyesi kod**, **RTF tablo-vurgu**, **ipynb/EPUB görselleri**, **büyük tek-sayfa metinlerde `read` kırpması** açıkları duruyor. Ayrıntılı A/B tabloları yukarıda; öncelik sırası §6'dadır.

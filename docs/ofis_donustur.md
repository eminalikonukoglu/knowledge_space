# Ofis ve Format Dönüştürücüleri (`ofis_donustur.py`, `space_ofis.py`, `metin_donustur.py`)

**Tarih:** 2026-12-22 · **İş:** 6. tur P0-2 (U1) · **Durum:** uygulandı
**Dosyalar:** `scripts/ofis_donustur.py` (yeni), `scripts/space_ofis.py` (yeni), `scripts/metin_donustur.py` (güncellendi), `tests/test_ofis.py` (yeni), `tests/test_metin.py` (eklemeler), `docs/ofis_donustur.md`

## 1. Amaç ve kapsam

`sources/raw` içine giren **xlsx/xlsm, pptx, csv/tsv, html/htm, epub, ipynb** dosyaları sayfa/slayt/bölüm/hücre işaretli Markdown'a dönüştürülür; her eser `cleaned/<slug>/<slug>.md` + `cleaned/<slug>/_meta.json` üretir; tablolar `index/tables/tables.jsonl`, slaytlar `index/slides.jsonl` altında kitap bazlı atomik güncellenir. `metin_donustur.py` `.txt/.md/.docx` yolunu korur ve ofis uzantılarını aynı slug/resume/log kurallarıyla bu modüle devreder. **7. tur eklemeleri** (genel metin ailesi `kind:"text"`, `.xls`/`.ods` calamine, ikili katalog `kind:"binary"`, `.py`/`.pdf` hariç her dosya) için §11'e; **görsel açıklama hattı** (`kind:"image"`, `gorsel_donustur.py`) için §12'ye bakın.

| Uzantı | `kind` | Blok (s.<N>) başına kaynak | Özet |
|---|---|---|---|
| `.xlsx` `.xlsm` | `xlsx` | Excel sayfası (`## Sayfa N: Ad` + pipe tablo); >2400 kar satır sınırından bölünür, tablo başlığı her blokta yinelenir | formüller `=A2*B2 (önbellek: 12)` / `(önbellek yok)`, birleşik hücre notu, tarih, gizli sayfa, yorum/Excel tablosu/adlandırılmış aralık (varsa) |
| `.pptx` | `pptx` | Slayt (`## Slayt N: Başlık`, maddeler, tablolar, `**Notlar:**`); >2400 kar ise parçalı | başlık, madde düzeyi, tablo, görsel sayısı, konuşmacı notu |
| `.csv` `.tsv` | `csv` | 500 veri satırına / 2400 kara kadar blok (`## Satırlar a–b` + pipe tablo; başlık satırı her blokta) | ayırıcı algılama `, ; \t \|`, kodlama algılama (cp1254 dahil) |
| `.html` `.htm` | `html` | Tek kayıt, paragraf sınırından ≤2400 kar bloğa bölünür | `bs4` + `markdownify`; `<script>/<style>/<noscript>/<iframe>/<svg>` ve `on*`, `javascript:` atılır; `<title>` ilk `#` başlık olur |
| `.epub` | `epub` | Spine sırasındaki her bölüm (`# Bölüm Başlığı`); uzun bölüm parçalı | `container.xml` → OPF manifest/spine → XHTML → markdown |
| `.ipynb` | `ipynb` | Her hücre (`markdown`/`kod çiti`/`raw`); kod çıktısı `**Çıktı:**` özeti (≤600 kar) | hücre sayıları, kernel |
| `.txt` `.md` | `book` | `metin_donustur.sayfala` (form-feed) — değişmedi | `_meta.json`: `{"kind":"book","redacted":N,"ext":".txt"}` |
| `.docx` | `docx` | mammoth/python-docx varsa `docx_zengin`; yoksa eski `docx_metin` birebir | `_meta.json`: `{"kind":"docx","redacted":N,"ext":".docx"}` |

`kind` değerleri plan §3.1/§3.3 ile uyumludur (`book`, `docx`, `xlsx`, `pptx`, `csv`, `html`, `epub`, `ipynb`). `.tsv` de `kind="csv"`dir (ayırıcı `\t`, `meta["format"]="tsv"`).

## 2. A yolu ve B yolu

| Tür | A yolu (stdlib + kurulu yardımcılar) | B yolu (opsiyonel kütüphane) | Not |
|---|---|---|---|
| xlsx/xlsm | `zipfile` + `defusedxml.ElementTree.iterparse`: `xl/workbook.xml` (ad, sıra, `r:id`, `state`), `workbook.xml.rels`, `styles.xml` (tarih/sayı biçimi best-effort), `sharedStrings.xml`, `xl/worksheets/sheetN.xml` (`c@r,t,s`, `f`, `v`, `is`, paylaşılan formül), `mergeCells`, `comments`, `tableParts`, `definedNames` | `openpyxl` (`read_only=True`, iki geçiş: `data_only=False` formül + `data_only=True` önbellek) | B başarısız olursa A'ya düşülür; yapısal bilgi (merge/yorum/tablo/adlandırılmış aralık/gizli) iki yolda da ortak XML çözümleyicisinden gelir → **iki mod aynı md'yi üretir** (`meta["engine"]`: `"openpyxl"` / `"stdlib"`) |
| pptx | `zipfile` + `defusedxml`: `ppt/presentation.xml` + rels sırası, `slides/slideN.xml` (`a:t`, `a:p`/`a:pPr@lvl`, tablolar, `p:pic`), `notesSlides/notesSlideN.xml` | `python-pptx` (yer tutucu türü, madde düzeyi, tablo, görsel, not) | `meta["engine"]`: `"python-pptx"` / `"stdlib"`; iki mod aynı md'yi üretir |
| csv/tsv, html, epub, ipynb | stdlib (+ `charset-normalizer`, `bs4`+`markdownify`; yoksa `HTMLParser` yedeği) | — | |

Kütüphane yokken (`sys.modules`'tan bloklanmış testlerde) dönüşüm eksiksiz çalışır; testler A ve B modunda aynı md/meta/indeks sonucunu doğrular.

**Kodlama (`metin_coz` / `metin_donustur.oku_metin`):** UTF-8 BOM → UTF-16 BOM (LE/BE) → NUL reddi (ikili içerik, `ValueError`) → UTF-8 → cp1254 (Türkçe'ye özgü baytlar ya da tek-bayt tahmini varsa) → `charset-normalizer` → cp1254 → UTF-8 replace. Boş/yalnız boşluk metin `oku_metin`'de `ValueError` verir.

**`docx_zengin(path)`:** `mammoth.convert_to_html` → `markdownify` (dipnot/sonnot, listeler, izlenen değişiklik ayıklama) + `python-docx` üstbilgi/altbilgi + ham XML `word/comments.xml` (`## Yorumlar`), `## Dipnotlar` (yalnız mammoth kullanılamadıysa). Kütüphaneler yoksa/başarısızsa `metin_donustur.docx_metin`'e düşer (bozuk docx'te aynı `ValueError`). `metin_donustur.isle` docx için `ofis_donustur.zengin_var()` doğruysa `docx_zengin`, değilse `docx_metin` çağırır.

**Gizlilik kancası:** `gizlilik_tara.redakte(metin)` import edilebiliyorsa her eserin **tam md'si** yazılmadan önce redakte edilir; `meta["redacted"]` = `toplam`. Modül yoksa ham metin + 0. `gizlilik_tara.dosya_denetle` import edilebiliyorsa `intake_dogrula` sonunda onun `"red"` kararı da bağlayıcıdır (neden metni korunur).

## 3. Biçim kuralları

- Her metin bloğu **≤ 2400 kar** (`MAKS_BLOK`); her blok **ayrı ve tekil artan** `<!-- s.N -->` (1, 2, 3…). Aynı kaynağın (sayfa/slayt/bölüm) parçaları `_meta.json` içindeki `pages: [..]` listesiyle kaynağa bağlanır.
- md başlığı `# <slug>`, ardından `\n\n<!-- s.N -->\n<blok>` (mevcut `chunk_book` regex'i ve `page_markers` ile birebir uyumlu).
- Pipe tablo hücrelerinde `|` → `\|`, satır sonu → boşluk. Blok bölünmesinde tablo başlığı + ayırıcı satır (`| satır | A | … |`, `| --- | … |`) yinelenir.

XLSX örneği:
```markdown
<!-- s.2 -->
## Sayfa 2: Formuller
_(aralık A1:D3 · 3 satır × 4 sütun · 4 formül)_
| satır | A | B | C | D |
| --- | --- | --- | --- | --- |
| 1 | Ürün | Adet | Tutar | Toplam |
| 2 | Kalem | 5 | =A2*B2 (önbellek: 12) | =SUM(C2:C3) (önbellek: 42) |
| 3 | Defter | 6 | =A3*B3 (önbellek: 30) | =A3*B3 (önbellek yok) |

Birleşik hücre: A1:C1 = Başlık
Yorum C2: gözden geçir
Adlandırılmış aralık: ToplamAlan = Formuller!$C$2:$C$3
```
- Gizli sayfada başlıktan sonra `_(gizli sayfa)_` satırı, `meta.sheets[].hidden=true`. Boş sayfa `_(boş sayfa)_`.
- Sayfa aralığı gerçek dolu hücrelerden hesaplanır (`min_r..max_r`, `min_c..max_c`); `rows`/`cols` bu aralığın boyutudur (başlık satırı dahil). `MAKS_SATIR=50000`, `MAKS_KOLON=200` aşılırsa kırpılır, `meta.truncated=true` + `_(… kırpıldı)_`.

PPTX örneği:
```markdown
<!-- s.3 -->
## Slayt 3: Başlık 3
- Madde 3.1
  - Alt madde 3.1.1
- Madde 3.2

**Notlar:** Not satırı 1
Not satırı 2: vortex ring koruması
```
- Tablolar `**Tablo j:**` + pipe tablo; görsel varsa `_(N görsel)_`; hiçbir içerik yoksa `_(boş slayt)_`; `show="0"` ise `_(gizli slayt)_` + `meta.hidden=true` (yine de alınır).

CSV örneği:
```markdown
<!-- s.1 -->
## Satırlar 1–113
| Ürün | Adet | Birim |
| --- | --- | --- |
| ürün-1 | 1 | adet |
```
- Blok sınırı: en fazla `CSV_BLOK_SATIR=500` veri satırı **ve** ≤2400 kar (pratikte 2400 kar sınırı önce gelir). Başlık satırı her blokta yinelenir; `n_cols` = en geniş satır.

EPUB: her bölüm `<!-- s.N -->` + `# <bölüm başlığı>` (ilk markdown başlığı; yoksa `<title>`; yoksa `Bölüm N`). IPYNB: hücre başına bir blok; kod ```` ```python ```` çiti + `**Çıktı:**` + ```` ```text ```` özeti (stream / execute_result / display_data text/plain / error; görsel çıktı `[görsel çıktı]`; çıktı 600 kar, toplam 1200 kar sınırı). Boş hücreler atlanır.

## 4. `_meta.json` şemaları (`cleaned/<slug>/_meta.json`)

```json
{"kind":"xlsx","redacted":0,"engine":"openpyxl","sheets":[
  {"no":1,"name":"Özet","pages":[1],"range":"A1:C5","rows":5,"cols":3,"formulas":0,"hidden":false,"merges":1}
],"defined_names":[{"name":"ToplamAlan","ref":"Formuller!$C$2:$C$3"}]}
{"kind":"pptx","redacted":0,"engine":"python-pptx","slides":[
  {"no":1,"title":"Giriş","pages":[5],"bullets":4,"has_notes":true,"notes_chars":312,"images":1,"tables":0}]}
{"kind":"csv","redacted":0,"rows":1000,"cols":3,"encoding":"cp1254","delimiter":";","pages":[1,2],"blocks":2}
{"kind":"html","redacted":0,"title":"Deneme Sayfası","pages":1,"encoding":"utf-8"}
{"kind":"epub","redacted":0,"chapters":3,"title":"Örnek E-Kitap","pages":3,"chapter_titles":["Birinci Bölüm","İkinci Bölüm","Üçüncü Bölüm"]}
{"kind":"ipynb","redacted":0,"cells":2,"code_cells":1,"markdown_cells":1,"total_cells":2,"kernel":"python","pages":2}
{"kind":"book","redacted":0,"ext":".txt"}
{"kind":"docx","redacted":0,"ext":".docx"}
```
Ek alanlar (opsiyonel, geriye uyumlu): `engine` (xlsx/pptx), `defined_names`, `sheets[].merges/comments/tables/truncated`, `slides[].hidden`, `delimiter`/`format` (csv/tsv), `chapter_titles`, `code_cells`/`markdown_cells`/`total_cells`/`kernel`, `ext`.

## 5. İndeksler ve loglar

`index/tables/tables.jsonl` (her satır; `book` alanını `isle`/`indeks_guncelle` ekler — `donustur_eser` çıktısında yoktur):
```json
{"book":"deneme","table_id":"deneme:xlsx:2","kind":"xlsx","sheet":"Formuller","pages":[2],
 "range":"A1:D3","headers":["Ürün","Adet","Tutar","Toplam"],"n_rows":2,"n_cols":4,
 "formulas":4,"md_offset":412}
```
- `table_id`: `"<slug>:xlsx:<sayfa_no>"`, `"<slug>:csv"`, `"<slug>:pptx:<slayt_no>:<tablo_no>"`.
- `sheet`: xlsx'te sayfa adı, pptx'te `"Slayt N"`, csv'de `null`.
- `headers`: ilk satırın hücreleri (xlsx/pptx'te 1. satır, csv'de başlık satırı); `n_rows` **veri** satırı sayısı (başlık hariç); `range`: xlsx'te dolu aralık (`A1:D3`), csv'de `A1:<son_kolon><veri+1>`.
- `md_offset`: temizlenmiş (redakte sonrası) md içinde tablonun başladığı karakter ofseti: xlsx'te `| satır |` başlık satırı, csv'de başlık pipe satırı, pptx'te `**Tablo j:**` başlığı.
- `formulas`: xlsx'te formül hücresi sayısı, diğerlerinde 0.

`index/slides.jsonl`:
```json
{"book":"sunum","slide_no":3,"pages":[3],"title":"Başlık 3","bullets":3,"notes_chars":47,"images":0,"tables":0}
```

Güncelleme **kitap bazlı atomiktir** (`indeks_guncelle(space, slug, tables, slides)`): mevcut dosyadaki aynı `book` satırları çıkarılır, yenileri eklenir, `tmp + os.replace` ile yazılır. Yeniden dönüştürmede (`--redo`) mükerrer satır oluşmaz; bir kitabın tablosu/slaytı kalmazsa eski satırları silinir.

Loglar: `outputs/logs/ofis_donustur.csv` (`file,slug,kind,status,note,at`; durumlar `ok`/`atlandi`/`hata`; hata notu `intake red: …` veya `Tür: mesaj`). `metin_donustur.isle` ofis dosyalarını `metin_donustur.csv`'ye de (eski şema `file,slug,status,note,at` korunarak) yazar. `sources/raw` dokunulmaz; kuyruk/ret taşıması grinder'ın işidir.

## 6. Ön kontrol: `intake_dogrula(path) -> (bool, str)`

- Boş dosya (0 bayt), desteklenmeyen uzantı → red.
- Zip türleri (xlsx/xlsm/pptx/epub): ilk baytlar `D0 CF 11 E0` → `"sifreli/eski OLE (desteklenmiyor)"`; `PK` değil → `"gecersiz zip imzasi (PK yok)"`; bozuk zip → `"bozuk zip: …"`; üye > 20.000 / açılmış toplam > 200 MB / sıkıştırma oranı > 100× → `"zip bomb: …"`; şifreli zip üyesi; herhangi bir yolda `vbaProject.bin` → `"makro (vbaProject.bin) iceriyor"` (`.xlsm` makrolu ise reddedilir); beklenen iç dosya (`xl/workbook.xml`, `ppt/presentation.xml`, `META-INF/container.xml`) yoksa red; ana XML `defusedxml` ile ayrıştırılamazsa `"bozuk XML …"`.
- ipynb: metin çözümü (NUL reddi) + `json.loads` + `cells` (veya nbformat 3 `worksheets[].cells`) listesi.
- csv/tsv/html: metin çözümü + NUL reddi + boş/yalnız boşluk reddi.
- En sonda `gizlilik_tara.dosya_denetle` varsa çağrılır; `"red"` ise neden döndürülür.
- `metin_donustur.intake_dogrula`: `.txt/.md` için kodlama/NUL/boşluk kontrolü; `.docx` için zip/OLE/makro/zip-bomb + `word/document.xml` varlığı + XML geçerliliği; ofis uzantılarını `ofis_donustur.intake_dogrula`'ya devreder.
- `eser_yaz` yazmadan önce `intake_dogrula` çağırır; red → `ValueError("intake red: …")` → `isle` bunu `hata` olarak loglar, koşu sürer.

## 7. `space_ofis.py` (stdlib only)

`space_explore.py` bu modülden import etmez; U5 `space_explore` içinden lazy import ile çağırır. Kendi küçük yardımcıları vardır (`fold`, `temiz`, `kes`).

- `cmd_table(space, book, sheet, range_=None, formula=False) -> str`
  - `book`: slug veya fold'lu tekil substring (`"den"` → `deneme`). `_meta.json` `sheets` içinden sayfa **ad (fold)** ya da **no** ile seçilir (`""`/`None` → ilk sayfa). `cleaned/<slug>/<slug>.md` içindeki `pages` blokları okunur.
  - Özet satırı: `deneme · xlsx · sayfa 2/3: Formuller · s.2 · aralık A1:D3 · 3 satır × 4 sütun · 4 formül` (+ `· gizli`).
  - `--range A1:D10` (tek hücre `D2` de olur): yalnız dolu hücreler; düz değer `A2=Kalem`, formül `C2 =A2*B2 (önbellek: 12)`; boşsa `(boş aralık)` / `(formül yok)`.
  - `formula=True`: yalnız formül hücreleri (tüm sayfa; `--range` ile sınırlanabilir), `(önbellek yok)` dahil. Formülsüz sayfada `(formül yok)`.
  - `--range` yoksa ilk **40** veri satırı + `… N satır daha`; birleşik hücre/yorum notları en fazla 15 satır.
  - `kind="csv"`: tek tablo; sayfa argümanı yok sayılır (`""` verilebilir); `--range` satır 1 = başlık, satır 2+ = veri; `formula=True` → `formül yok (csv/tsv formül içermez)`.
  - PDF/metin/html gibi tablo olmayan kitapta `hata: '<slug>' bir tablo kitabı değil (tür: …); …`.
- `cmd_slide(space, book, no) -> str`
  - `no` 1-tabanlı slayt numarası. `_meta.json.slides` içinden `no` bulunur → `pages` blokları döndürülür; başta özet: `sunum · pptx · slayt 3/10 · 3 madde · not 47 kar · görsel 0 · tablo 0 · s.3`.
  - `_meta.json` yoksa/`slides` boşsa cleaned md'de `## Slayt N:` başlıklı bloklar aranır. Bulunamazsa `hata: …`.
- Tüm hata mesajları `hata: ` ile başlar ve `str` döner (istisna fırlatmaz). CLI: `python space_ofis.py <space> table <kitap> <sayfa> [--range A1:D10] [--formula]` · `python space_ofis.py <space> slide <kitap> <no>` (hata varsa rc=1).

## 8. Örnek komutlar

```powershell
# Dönüştürme (ofis uzantıları tek başına)
python scripts\ofis_donustur.py <space> [--redo]
# Metin + docx + ofis birlikte (grinder convert aşamasının çağırdığı yol)
python scripts\metin_donustur.py <space> [--redo]
# Gezgin (altyapı CLI; asıl arayüz space_explore.py)
python scripts\space_ofis.py <space> table deneme Formuller --formula
python scripts\space_ofis.py <space> table deneme Formuller --range A1:C3
python scripts\space_ofis.py <space> slide sunum 3
```

```python
import sys; sys.path.insert(0, "scripts")
import metin_donustur, ofis_donustur, space_ofis
n = metin_donustur.isle(space, redo=False)            # {"islenen":…, "atlanan":…, "hatali":…}
eser = ofis_donustur.donustur_eser(src, "slug")      # saf; {"md","meta","tables","slides"}
kabul, neden = ofis_donustur.intake_dogrula(src)
print(space_ofis.cmd_table(space, "deneme", "Formuller", range_="A1:C3"))
print(space_ofis.cmd_slide(space, "sunum", 3))
```

## 9. Sınırlar (bilinen ve kabul edilen)

- **`.xls` ve `.ods`** 7. turda `python-calamine` ile eklendi (bkz. §11); **`.ppt`, `.doc`, `.odt`, `.xlsb`** gibi diğer ikili Office/Office-dışı biçimler metin olarak çıkarılmaz — `metin_donustur` bunları **ikili katalog** sayfasına yazar (kind `binary`; `.doc`/`.ppt` OLE ise "eski Office ikili biçimi" notu). Gizli adlar (`.env*`, `*.pem`, `id_rsa`, `credentials*.json` …) hiç işlenmez (atlandı logu). A (stdlib) + B (openpyxl) yolları xlsx için yeterli; calamine yalnız `.xls`/`.ods` içindir.
- **Tarih/sayı biçimi:** yerleşik tarih kimlikleri (14–22, 45–47, 27–36, 50–58) ve özel kodlarda `y/d/h/s/m` harf sezgisi (tırnak/köşeli parantez/kaçışlar temizlenir). `date1904` desteklenir. Çok egzotik yerel biçimler (ör. yalnız `m`/`d` içeren özel saat kodları) yanlış sınıflanabilir; sayı biçimleri (ondalık ayırıcı, yüzde, para) uygulanmaz — hücrenin ham değeri yazılır. `[h]:mm` süre biçimi tarih olarak yorumlanabilir.
- **Paylaşılan formüller** (`t="shared"`): bağımlı hücrelerde üst formül metni olduğu gibi kullanılır (satır/sütun kaydırma uygulanmaz); önbellek değeri yine doğru okunur. Dizi formülleri metin olarak korunur.
- **Formül önbelleği:** dosyada `<v>` yoksa `(önbellek yok)` yazılır (ör. openpyxl ile üretilmiş dosyalar). Değerler asla hesaplanmaz/değerlendirilmez; `WEBSERVICE/DDE/CALL/EXEC` formülleri yalnız metindir (U4 `dosya_denetle` ayrıca uyarı üretir).
- **Görseller:** içerik/OCR/alt metin çıkarılmaz; yalnız pptx'te sayı (`images`) ve `_(N görsel)_` satırı. Word resim/alt metni mammoth'un ürettiği kadarıyla.
- **Akıllı sanat/SmartArt, grafikler (chart), pivot:** metin olarak alınmaz (pptx'te yalnız tablolar ve `p:pic` sayılır; graphicFrame içindeki chart tablo değilse atlanır).
- **xlsx güvenlik sınırı:** sayfa başına `MAKS_SATIR=50000` satır, `MAKS_KOLON=200` sütun; aşılırsa kırpılır + `truncated` işareti. Çok büyük sayfada `md` de büyür; `space_ofis table --range` kesit önerilir.
- **HTML/EPUB:** `<script>/<style>/…` ve `on*`/`javascript:` atılır; CSS/sınıf/medya (`img` data URI) kaybı bilinçlidir. `bs4`/`markdownify` yoksa kaba `HTMLParser` yedeği devreye girer (tablo hücreleri düz `|` ayrımlıdır).
- **EPUB:** spine dışındaki (linear olmayan) ekler ve nav/TOC ayrı bölüm sayılmaz; başlık ilk `h1–h6`/`<title>`'dan alınır; DRM'li (şifreli) EPUB okunamaz → hata loglanır.
- **IPYNB:** çıktılar kısaltılır (600 kar/hücre, 1200 kar toplam); ANSI/kod gürültüsü temizlenmez; görsel çıktılar `[görsel çıktı]` olur.
- **DOCX zengin yol:** mammoth yoksa eski `docx_metin` (gövde; üstbilgi/dipnot yok). `python-docx` tablolarında başlık satırı kavramı yoksa markdown başlığı boş kalır.
- **Redaksiyon** yalnız md'ye uygulanır; `_meta.json` içindeki sayfa/slayt adları ve `headers` (tablo başlıkları) ham kaynaktan gelir. Sayfa/slayt adında gerçek bir gizli değer varsa `gizlilik_tara --kuru-kosu` raporunda görünür; P0 kapsamında kabul edildi.
- **Bellek:** xlsx sayfa XML'i `iterparse` ile satır satır okunur ve temizlenir; sharedStrings ve pptx slaytları DOM'a alınır (pptx slaytları küçüktür). Zip-bomb denetimi üye boyutları beyanına göre yapılır (açma yok).

## 10. U5 entegrasyon notları

1. **`space_explore.py`**: `table`/`slide` komutları için lazy import:
   ```python
   try:
       import space_ofis
       out = space_ofis.cmd_table(space, book, sheet, range_=args.range, formula=args.formula)
   except ImportError:
       out = "hata: space_ofis modülü bulunamadı"
   ```
   `cmd_table` / `cmd_slide` `str` döndürür; `out.startswith("hata: ")` ise rc=1 önerilir. Çıktıda `#`, `|` ve `_meta` özeti hazırdır; ayrıca `finish(out, budget)` uygulanabilir.
2. **`metin_donustur.isle`** artık `.pdf` ve `.py` dışındaki **tüm** `sources/raw` dosyalarını işler (desteklenen + genel metin + tanınmayan/ikili → katalog) ve sıra dosya adına göre (`p.name.lower()`) tek havuzdur. `.pdf` marker_runner'a, `.py` kod_donustur'a aittir (`BASKA_HAT_UZANTILARI = (".pdf", ".py")`; isle bunları atlar, `intake_dogrula` reddeder). `kovan_grind.SUPPORTED_EXTS` `(".pdf", ".py") + metin_donustur.DESTEKLENEN` (veya U5'in genişlettiği liste) olmalı; `metin_donustur.DESTEKLENEN` = 14 temel + `GENEL_METIN_UZANTILARI` (~100 uzantı), `UZANTISIZ_ADLAR` (Makefile, .gitignore …) ayrı frozenset'tir.
3. **Intake**: grinder ofis/epub için `ofis_donustur.intake_dogrula`, txt/md/docx/genel metin için `metin_donustur.intake_dogrula` çağırabilir; **tanınmayan/ikili uzantılar ve `.zip` için `metin_donustur.intake_dogrula` `(True, "")` döner** (reddedilmez; isle katalog üretir). `.xls` için OLE başlığı geçerlidir: `ofis_donustur.intake_dogrula` `.xls`'te `gizlilik_tara.dosya_denetle` kaplamasını **uygulamaz**, calamine ile açılabilirliği esas alır (U5 `kovan_grind` intake'inde `.xls` için `gizlilik_tara.dosya_denetle`'nin OLE reddini devre dışı bırakmalı); `.ods`'te zip-bomb/OLE kaplaması uygulanır. `ofis_donustur.eser_yaz` zaten içeride tekrar `intake_dogrula` yapar (çift kontrol zararsız). `gizlilik_tara.dosya_adi_reddi` kararı `metin_donustur.isle` içinde de uygulanır (gizli ad `atlandi` loglanır, kataloglanmaz).
4. **Slug**: `ofis_donustur.isle` tek başına çağrıldığında bile slug planını `raw` içindeki **tüm** desteklenen kaynaklar (metin + ofis) üzerinden hesaplar → `metin_donustur.isle` ile aynı dosya aynı slug'ı alır (`not.txt` → `not`, `not.xlsx` → `not-2`). PDF slug'ları korunur.
5. **`_meta.json`** `kind`: `book` (txt/md), `docx`, `text` (genel metin ailesi + uzantısız adlar; `ext` = uzantı ya da dosya adı), `binary` (ikili katalog; `ext` = uzantı), `xlsx` (xls/xlsm/xls/ods dahil), `pptx`, `csv` (tsv dahil), `html`, `epub`, `ipynb`. `space_pack`/`build_vector_index` türü buradan okur; `_meta.json` yoksa eski kural geçerli (`book`). `redacted` her zaman sayıdır. `space_pack` `text`/`binary` kind'larını bilmiyorsa `books[].kind` olarak aynen göstermeli (yeni türler; özet sayımında `kinds` sözlüğüne eklenir).
6. **`index/tables/tables.jsonl`** ve **`index/slides.jsonl`**: `ofis_donustur.eser_yaz`/`indeks_guncelle` yazar; `space_pack` `counts.tables`/`counts.slides` ve `layers.tables`/`layers.slides` için bu dosyaların satır sayısını kullanabilir. Her satırda `book` alanı vardır. CSV satırlarında `sheet` `null`'dır; pptx tabloları da `tables.jsonl`'e `kind="pptx"`, `sheet="Slayt N"` ile girer (bir sunumda 1 tablo varsa `tables` sayısına dahildir).
7. **`outputs/logs/ofis_donustur.csv`** sütunları: `file,slug,kind,status,note,at` (`status`: `ok`/`atlandi`/`hata`). `metin_donustur.csv` şeması değişmedi.
8. **Grinder `convert`**: ek aşama gerekmez; `metin_donustur.py` çağrısı yeterlidir. `sources/raw` içindeki bozuk/reddedilen ofis dosyaları `hata` loglanır ve koşuyu öldürmez; istenirse grinder `intake_dogrula` sonucuna göre `rejected/on_kontrol/`e taşıyabilir (bu modül taşıma yapmaz).
9. **`metin_donustur.oku_metin`** davranış değişikliği: NUL içeren ikili içerik ve boş/yalnız boşluk metin artık `ValueError` fırlatır (önce mojibake/boş md üretiliyordu). `metin_donustur.intake_dogrula` aynı kuralları `(kabul, neden)` olarak verir.
10. **Test sayıları:** `test_ofis.py` 23 test (A/B modu, intake, redaksiyon kancası, uçtan uca `metin_donustur.isle` + `space_ofis`, CLI, `.ods`/calamine + ikili katalog uçtan uca), `test_metin.py` 32 test (UTF-16, ikili reddi, intake, `_meta.json`, redaksiyon, docx zengin/eski davranış, genel metin ailesi, RTF/SVG, ikili katalog, görsel açıklama ok/hata/retry, gizli ad atlama, izole kopya), `test_gorsel_donustur.py` 11 test. Koşum:
    `python -m unittest discover -s tests -p "test_ofis.py"` · `-p "test_metin.py"` · `-p "test_gorsel_donustur.py"` · `-p "test_entegrasyon.py"` · `-p "test_grinder.py"` · tam `discover`.

## 11. 7. tur kapsam genişletmesi: genel metin ailesi, `.xls/.ods`, ikili katalog

Amaç: kullanıcının "her şeyi işlesin, ne olursa olsun işlesin" kapsamı — `sources/raw` içindeki `.pdf` ve `.py` dışındaki **hiçbir dosya sessizce düşmez** (gizli adlar hariç; onlar `atlandi` loglanır ve işlenmez).

### 11.1 Genel metin ailesi (`kind: "text"`)
- **`GENEL_METIN_UZANTILARI`** (~100 uzantı): veri/yapılandırma (`.json .jsonl .ndjson .jsonc .json5 .yaml .yml .toml .ini .cfg .conf .properties .log .xml .xsd .xsl .xslt .sql .graphql .gql .proto .diff .patch`), betik/web (`.js .mjs .cjs .jsx .ts .tsx .vue .svelte .sh .bash .zsh .bat .cmd .ps1 .awk .sed`), derlenen diller (`.c .h .cpp .cc .cxx .hpp .hh .hxx .java .kt .kts .scala .go .rs .cs .fs .fsx .vb .swift .m .mm .d .f .f90 .f95 .f03 .for .vhd .vhdl .sv .asm .s .pas .zig .nim .ino .ld`), betik dilleri (`.rb .php .r .jl .lua .pl .pm .dart .ex .exs .erl .hs .clj .el .vim`), derleme/altyapı (`.mk .cmake .gradle .groovy .tf .tfvars .hcl .nix .csproj .sln`), belge/işaretleme/altyazı (`.tex .sty .bib .rst .adoc .org .textile .wiki .mdx .svg .rtf .vtt .srt`). **`.env*` bilinçli olarak yoktur** (gizli ad reddine girer).
- **`UZANTISIZ_ADLAR`** (frozenset, küçük harf): `makefile dockerfile containerfile readme license licence copying notice authors changelog contributing gemfile rakefile procfile vagrantfile justfile .gitignore .gitattributes .dockerignore .editorconfig .npmrc .prettierrc .babelrc .eslintrc .flake8 .pylintrc`.
- `DESTEKLENEN` = 14 temel uzantı (`.txt .md .docx .xlsx .xlsm .xls .ods .pptx .csv .tsv .html .htm .epub .ipynb`) + `GENEL_METIN_UZANTILARI`. Uzantısız adlar `DESTEKLENEN`'de değil `UZANTISIZ_ADLAR`'dadır; `isle()`/`intake_dogrula()` `_genel_metin_mi(path)` ile ikisini birlikte tanır.
- İşleme: `oku_metin`/`_metin_coz` (UTF-8/UTF-16 BOM → UTF-8 → cp1254 → charset-normalizer; NUL/ikili → `ValueError` → `hata` logu, koşu sürer) → `sayfala` (form-feed sayfaları) → `md_kur` → redaksiyon. `_meta.json`: `{"kind":"text","ext":<uzantı veya ad>,"redacted":N}` (ör. `".json"`, `"Makefile"`, `".gitignore"`).
- **`.rtf`**: `_rtf_metin` küçük stdlib çözücü — `\par/\line` → satır sonu, `\tab` → sekme, `\'xx` → `\ansicpg` (varsayılan cp1254), `\uN` (+ `\uc` fallback atlama), `\\ \{ \}`; `fonttbl/colortbl/stylesheet/info/pict/header*/footer*/fldinst/*` hedefleri atlanır; `{\rtf` ile başlamıyorsa ham metin döner; sonuç boşsa `hata`. Not: RTF tablo hücre sınırları düz satır/sütun olarak kalır (yapısal tablo değil).
- **`.svg`**: düz metin/XML olarak işlenir (`<text>` içerikleri aramada bulunur); görselleştirme yapılmaz.
- `.md/.txt` eski davranışı korunur (`kind: "book"`).

### 11.2 `.xls` ve `.ods` (`python-calamine`, `engine: "calamine"`)
- `ofis_donustur.DESTEKLENEN`'e `.xls`, `.ods` eklendi (`kind: "xlsx"`). `calamine_donustur(src, slug, ext=None)` (ortak), `xls_donustur(src, slug)`, `ods_donustur(src, slug)` sarmalayıcıları; `donustur_eser` uzantıya göre calamine yoluna gider. `isle()`/`eser_yaz` aynı akış (intake → md + `_meta.json` → `tables.jsonl` kitap bazlı atomik).
- Çıkarım: `python_calamine.load_workbook(str(path))` → `sheet_names` → `get_sheet_by_name(ad)` → `to_python()`; `sh.start` (0-tabanlı satır/kolon ofseti) ile Excel koordinatına çevrilir; `sheets_metadata[].visible` (`Hidden`/`VeryHidden`) → `hidden`; `merged_cell_ranges` (varsa) → birleşik hücre notu. Hücre biçimi: `None` → boş; `bool` → `TRUE/FALSE`; `datetime/date/time` → `YYYY-MM-DD` / `YYYY-MM-DD HH:MM:SS` / `HH:MM[:SS]`; tam sayı değerli `float` → `int` metni (`5.0 → 5`), diğer ondalıklar calamine'den geldiği gibi (`7.5`); diğer → `str`.
- Çıktı xlsx ile **aynı biçim**: `<!-- s.N -->` + `## Sayfa N: <ad>` + `_(aralık … · R satır × C sütun · 0 formül)_` + pipe tablo; >2400 kar satır sınırından bölünür, tablo başlığı her blokta yinelenir. `_meta.json`: `{"kind":"xlsx","redacted":N,"engine":"calamine","sheets":[{no,name,pages,range,rows,cols,formulas:0,hidden}],"ext":".xls"|".ods"}`; `tables`: `kind:"xlsx"`, `sheet`, `range`, `headers`, `formulas:0`, `md_offset`.
- **Sınırlar:** formül metni yoktur (calamine hücrenin önbellek/son değerini verir; `formulas: 0`, `space_ofis table --formula` → `(formül yok)`); hücre stili/sayı biçimi/renk/not/veri doğrulama yoktur; `merged_cell_ranges` ODS'te boş dönebilir (birleşik hücre notu düşer); grafik/pivot/görsel yok; çok büyük sayfalarda tüm ızgara bellekte tutulur (`to_python()`), xlsx'teki 50k satır/200 sütun kırpması calamine yolunda da uygulanır (`MAKS_SATIR`/`MAKS_KOLON`).
- **Ön kontrol**: `.xls` → OLE başlığı (`D0 CF 11 E0`) bu biçim için **geçerlidir, reddedilmez**; `python-calamine` ile açılır: `PasswordError` → `"sifreli xls"`, başka hata → `"bozuk xls: <Tür>: <mesaj>"`. `.xls`'te `gizlilik_tara.dosya_denetle` kaplaması **uygulanmaz** (OLE'yi reddeder). `.ods` → `PK` zip + `content.xml` + zip-bomb/makro/şifreli zip (`zip_denetle`) + `content.xml` XML geçerliliği + calamine ile açılış (`"sifreli ods"` / `"bozuk ods: …"`) + `gizlilik_tara.dosya_denetle` kaplaması (zip-bomb). `python-calamine` yoksa `.xls/.ods` intake reddi `"python-calamine yok (.xls/.ods okunamaz)"`, `isle` hata logu; koşu sürer.

### 11.3 İkili katalog (`kind: "binary"`)
- `metin_donustur.isle` `sources/raw` içindeki `.pdf` ve `.py` dışındaki **her** dosyayı alır: desteklenen uzantılar ve genel metin ailesi dönüştürülür; görseller (`GORSEL_UZANTILARI`) `gorsel_donustur` varsa **görsel açıklama** sayfasına (§12), modül yoksa kataloğa düşer; kalan tanınmayan/ikili dosyalar (`.ico .bin .exe .doc .ppt .mp3 .zip` …) için katalog sayfası üretilir (slug normal kurala göre; resume/redo/log aynı).
- Katalog md'si (tek blok, `<!-- s.1 -->`):
  ```markdown
  # resim.png
  - tür: ikili dosya (içerik çıkarılamadı)
  - uzantı: .png
  - boyut: 68 bayt
  - sha256: <64 hex>
  - görsel: PNG 1×1
  ```
  Ek satırlar: katalog yoluna düşen görsel uzantılarında (ör. `.ico` ya da `gorsel_donustur` yokken `.png`) PIL varsa `- görsel: <FORMAT> <W>×<H>` (PIL yok/çözülemezse `- görsel: (PIL yok veya görsel çözülemedi)`); `.doc`/`.ppt` ve dosya OLE (`D0 CF 11 E0`) ise `- not: eski Office ikili biçimi (OLE) — metin çıkarılamadı; .docx/.pptx olarak kaydedin`, OLE değilse `- not: eski Office uzantısı — içerik ikili değilse dönüştürüp yeniden yükleyin`; `.zip` ise `- not: zip arşivi — bu katalogda açılmaz (repo/arşiv olarak intake edin)`.
- `_meta.json`: `{"kind":"binary","ext":".png","redacted":0}`. İçerik (dosya baytları) md'ye **yazılmaz** — yalnız kimlik (ad, uzantı, boyut, sha256) ve notlar; redaksiyon md'ye uygulanır. Katalog md'si `metin` katmanına girer (vektör/graf/arama için dosyanın varlığından haberdar olunur), `tables/slides` indeksine satır eklemez.
- **Gizli adlar**: `gizlilik_tara.dosya_adi_reddi` (yoksa yerel desen listesi: `.env`/`.env.*`, `id_rsa`/`id_ed25519`, `*.pem`/`*.key`/`*.p12`/`*.pfx`/`*.kdbx`, `credentials*.json`, `service_account*.json`) ile eşleşen dosyalar `isle` tarafından **işlenmez**: `n["atlanan"]` artar, log'a `atlandi` + `gizli ad (islenmedi)` yazılır, `cleaned/` altında klasör açılmaz, içerik okunmaz.
- **`.pdf` ve `.py`**: `isle` kataloglama yapmaz (`BASKA_HAT_UZANTILARI`); `.pdf` marker_runner'ın, `.py` kod_donustur'un hattıdır. `metin_donustur.intake_dogrula` ikisini de reddeder (`(False, "pdf ayri hatta islenir (marker_runner)")` / `(False, "py ayri hatta islenir (kod_donustur)")`).
- `intake_dogrula`: bilinmeyen/ikili uzantılar ve `.zip` için boyut > 0 ise `(True, "")` döner (kabul; `isle` katalog üretir). Boş dosya (0 bayt) yine reddedilir (`"bos dosya (0 byte)"`).

### 11.4 `intake_dogrula` özet tablosu (`metin_donustur`)
| Girdi | Sonuç |
|---|---|
| `.txt .md` + genel metin uzantıları + `UZANTISIZ_ADLAR` | `(True, "ok")`; NUL/ikili → `(False, "ikili icerik (NUL bayti)")`; boş/boşluk → `(False, "bos/yalniz bosluk icerik")`; boş RTF → `(False, "bos/yalniz bosluk icerik (rtf)")` |
| `.docx` | zip/OLE/makro/zip-bomb + `word/document.xml` + XML geçerliliği (`"ok"`); bozuksa neden |
| ofis uzantıları (`.xlsx .xlsm .xls .ods .pptx .csv .tsv .html .htm .epub .ipynb`) | `ofis_donustur.intake_dogrula` devri (`"ok"` / neden); modül yoksa `(False, "ofis_donustur modülü yok")` |
| `.pdf`, `.py` | `(False, "<hat> ayri hatta islenir …")` |
| görsel uzantıları (`GORSEL_UZANTILARI`: `.png .jpg .jpeg .gif .bmp .webp .tiff .tif .heic .avif`) | boyut > 0 ise `(True, "")` — bozuk görsel/API hatası dönüşümde "Açıklama alınamadı" sayfasıyla yakalanır (bkz. §12) |
| diğer her şey (bilinmeyen uzantı, `.zip`, `.bin`, `.doc`, `.ppt` …) | boyut > 0 ise `(True, "")` |
| boş dosya (her tür) | `(False, "bos dosya (0 byte)")` |

## 12. Görseller (`gorsel_donustur.py` bağlantısı, `kind: "image"`)

Kullanıcı isteği ("model apisi görsel de kabul ediyo, en azından tasviri olsun detaylı olarak") ile görseller artık ikili katalog değil, **model API'siyle üretilen ayrıntılı Türkçe açıklama** sayfasına dönüşür. Modül: `scripts/gorsel_donustur.py` (ayrı dosya; `metin_donustur.py` ona lazy `_gorsel()` köprüsüyle bağlanır). Canlı doğrulama: harness API `POST /api/session/:id/prompt` gövdesinde `files: [{"uri": "data:image/png;base64,<b64>"}]` alanını kabul ediyor (`kovan_llm.KovanLLM.ask(..., files=[...])` iletir); 640×320 test görseli doğru tarif edildi (~8,7 sn).

### 12.1 Akış
- `metin_donustur.GORSEL_UZANTILARI = tuple(gorsel_donustur.DESTEKLENEN)` (modül yoksa sabit liste: `.png .jpg .jpeg .gif .bmp .webp .tiff .tif .heic .avif`); `DESTEKLENEN`'e eklenir (ofis/py/pdf listelerine değil). `intake_dogrula` görseller için `(True, "")` döner (bozuk görsel intake'te reddedilmez; dönüşümde hata sayfasına düşer).
- `metin_donustur.isle` görsel uzantısında (ve `gorsel_donustur` import edilebiliyorsa): `sonuc = gorsel_donustur.aciklama_uret(src)` → `md_metni, meta2 = gorsel_donustur.md_kur(slug, src.name, sonuc["metin"], sonuc["meta"])` → `cleaned/<slug>/<slug>.md` + `_meta.json`. Redaksiyon `md_kur` içinde yapılır (burada tekrar uygulanmaz). Resume/`--redo`, CSV log (`metin_donustur.csv`) ve slug kuralları diğer türlerle aynıdır.
- Başarı: `meta2["aciklama"] = "ok"`, `n["islenen"] += 1`, CSV `ok` + `"<N> sayfa"`.
- Hata (`sonuc["hata"]` — bozuk görsel, PIL yok, API kapalı, zaman aşımı…): sayfa yine yazılır:
  ```markdown
  # bozuk.png

  <!-- s.1 -->
  ## Görsel açıklaması

  <!-- s.2 -->
  ## Açıklama alınamadı

  API kapalı
  ```
  `meta2["aciklama"] = "hata"`, `n["hatali"] += 1`, CSV `hata` + hata metninin ilk 150 karı, stdout `HATA …`. Dosya kaybolmaz; hata sayfası md güncel sayıldığı için sonraki koşu atlar — yeniden denemek için `--redo` (`python scripts/metin_donustur.py <space> --redo`; tüm eserleri yeniler) ya da doğrudan `python scripts/gorsel_donustur.py <space> --redo` (yalnız görselleri işler).
- `gorsel_donustur` modülü yoksa (izole kopya): `_gorsel()` None döner, görseller **eski ikili katalog** davranışına düşer (kind `binary`, `- görsel: PNG W×H` vb.; §11.3).

### 12.2 `_meta.json` (kind `image`)
```json
{"kind":"image","ext":".png","redacted":0,"format":"PNG","width":640,"height":320,
 "kare":1,"resized":false,"model":"harness-vision","aciklama_kar":812,"sayfa":1,"aciklama":"ok"}
```
`redacted` = açıklama metnine uygulanan gizlilik redaksiyonu bulgu sayısı (`gizlilik_tara` varsa); `aciklama`: `"ok"` | `"hata"`; `sayfa` = açıklama blok sayısı (md'deki `<!-- s.N -->` sayısı; hata sayfasında md 2 işaret taşır, `sayfa` 1 kalır).

### 12.3 Sınırlar
- Görsel başına 1 model çağrısı (gecikme ~2–10 sn; çevrimdışı/API yoksa hata sayfası — koşu sürer, diğer dosyalar işlenir).
- `.heic`/`.avif`: PIL'in codec'i ve modelin MIME desteğine bağlı; açılamazsa/reddedilirse `hata` → "Açıklama alınamadı".
- PIL yoksa `gorsel_hazirla` ham bayt gönderir (boyut küçültme/yeniden kodlama yapılamaz; çok büyük görseller API sınırına takılabilir). `EKRAN_MAX=2000` üstü yeniden boyutlandırılır, çok büyük dosyalar (4 MB üstü) yeniden kodlanır.
- Açıklama modelin üretebileceği kadar ayrıntılıdır (yazılar, grafik/şema öğeleri); görselin kendisi `cleaned/`'e kopyalanmaz, `sources/raw`'da ham kalır. Görsel içeriği aramada açıklama metni üzerinden bulunur.
- Vektör/graf: `kind:"image"` chunk'ları normal metin gibi gömülür/aranır; LLM grafı yalnız `kind=="book"` chunk'larına uygulanır (U5 kuralı) → görsel açıklamaları graf dışında kalır.

### 12.4 U5 entegrasyon notları (görsel)
- `metin_donustur.DESTEKLENEN` artık görsel uzantılarını da içerir → `kovan_grind.SUPPORTED_EXTS` görselleri kabul etmeli (görsel dosyaları `intake`'te reddedilmemeli; `.heic/.avif` dahil). Gizli ad reddi (`gizlilik_tara.dosya_adi_reddi`) aynen geçerli.
- Grinder `convert` aşamasında ek adım gerekmez: `metin_donustur.py` görselleri `gorsel_donustur` üzerinden işler. LLM/API yoksa görseller hata sayfası + `hata` logu üretir; sonraki turda `--redo` ya da `gorsel_donustur.py --redo` ile yenilenir.
- `space_pack` / `space_explore` / `build_vector_index`: `_meta.json` `kind: "image"`, `sheets`/`slides` yok, `tables`/`slides` indekslerine satır eklemez; `books[].kind="image"` olarak görünmeli; `redacted`/`aciklama` alanları ek bilgi.
- Test: `tests/test_gorsel_donustur.py` (11 test, API çağrısı yapılmadan mock'lu) + `tests/test_metin.py` `test_gorsel_aciklama_ok_hata_ve_intake` (`aciklama_uret` mock'lu; ok → kind image/aciklama ok, hata → "Açıklama alınamadı" + aciklama hata + `hatali=1`, `--redo` retry).

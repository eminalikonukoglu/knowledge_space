# Ofis ve Format Dönüştürücüleri (`ofis_donustur.py`, `space_ofis.py`, `metin_donustur.py`)

**Tarih:** 2026-12-22 · **İş:** 6. tur P0-2 (U1) · **Durum:** uygulandı
**Dosyalar:** `scripts/ofis_donustur.py` (yeni), `scripts/space_ofis.py` (yeni), `scripts/metin_donustur.py` (güncellendi), `tests/test_ofis.py` (yeni), `tests/test_metin.py` (eklemeler), `docs/ofis_donustur.md`

## 1. Amaç ve kapsam

`sources/raw` içine giren **xlsx/xlsm, pptx, csv/tsv, html/htm, epub, ipynb** dosyaları sayfa/slayt/bölüm/hücre işaretli Markdown'a dönüştürülür; her eser `cleaned/<slug>/<slug>.md` + `cleaned/<slug>/_meta.json` üretir; tablolar `index/tables/tables.jsonl`, slaytlar `index/slides.jsonl` altında kitap bazlı atomik güncellenir. `metin_donustur.py` `.txt/.md/.docx` yolunu korur ve ofis uzantılarını aynı slug/resume/log kurallarıyla bu modüle devreder.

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

- **`.xls`, `.ods`, `.ppt`, `.doc`, `.odt`** desteklenmez (`DESTEKLENEN` dışı; grinder `_desteklenmeyen`e taşır). `python-calamine` opsiyonel hızlı yol olarak **bağlanmadı**: A (stdlib) + B (openpyxl) yolları xlsx için yeterli; üçüncü bir çıkarım yolu A/B tutarlılığını riske atardı.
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
2. **`metin_donustur.isle`** artık tüm `DESTEKLENEN` uzantılarını işler ve sıra dosya adına göre (`p.name.lower()`) tek havuzdur; dolayısıyla `kovan_grind.SUPPORTED_EXTS` bununla aynı listeyi kullanmalı:
   `(".pdf",".txt",".md",".docx",".xlsx",".xlsm",".pptx",".csv",".tsv",".html",".htm",".epub",".ipynb",".py")` (`.py` U3'ün).
3. **Intake**: grinder ofis/epub için `ofis_donustur.intake_dogrula`, txt/md/docx için `metin_donustur.intake_dogrula` çağırabilir; `ofis_donustur.eser_yaz` zaten içeride tekrar `intake_dogrula` yapar (çift kontrol zararsız). `gizlilik_tara.dosya_adi_reddi` + `dosya_denetle` kararları bizim `intake_dogrula`'mızda da birleşir.
4. **Slug**: `ofis_donustur.isle` tek başına çağrıldığında bile slug planını `raw` içindeki **tüm** desteklenen kaynaklar (metin + ofis) üzerinden hesaplar → `metin_donustur.isle` ile aynı dosya aynı slug'ı alır (`not.txt` → `not`, `not.xlsx` → `not-2`). PDF slug'ları korunur.
5. **`_meta.json`** `kind`: `book` (txt/md), `docx`, `xlsx`, `pptx`, `csv` (tsv dahil), `html`, `epub`, `ipynb`. `space_pack`/`build_vector_index` türü buradan okur; `_meta.json` yoksa eski kural geçerli (`book`). `redacted` her zaman sayıdır.
6. **`index/tables/tables.jsonl`** ve **`index/slides.jsonl`**: `ofis_donustur.eser_yaz`/`indeks_guncelle` yazar; `space_pack` `counts.tables`/`counts.slides` ve `layers.tables`/`layers.slides` için bu dosyaların satır sayısını kullanabilir. Her satırda `book` alanı vardır. CSV satırlarında `sheet` `null`'dır; pptx tabloları da `tables.jsonl`'e `kind="pptx"`, `sheet="Slayt N"` ile girer (bir sunumda 1 tablo varsa `tables` sayısına dahildir).
7. **`outputs/logs/ofis_donustur.csv`** sütunları: `file,slug,kind,status,note,at` (`status`: `ok`/`atlandi`/`hata`). `metin_donustur.csv` şeması değişmedi.
8. **Grinder `convert`**: ek aşama gerekmez; `metin_donustur.py` çağrısı yeterlidir. `sources/raw` içindeki bozuk/reddedilen ofis dosyaları `hata` loglanır ve koşuyu öldürmez; istenirse grinder `intake_dogrula` sonucuna göre `rejected/on_kontrol/`e taşıyabilir (bu modül taşıma yapmaz).
9. **`metin_donustur.oku_metin`** davranış değişikliği: NUL içeren ikili içerik ve boş/yalnız boşluk metin artık `ValueError` fırlatır (önce mojibake/boş md üretiliyordu). `metin_donustur.intake_dogrula` aynı kuralları `(kabul, neden)` olarak verir.
10. **Test sayıları:** `test_ofis.py` 21 test (A/B modu, intake, redaksiyon kancası, uçtan uca `metin_donustur.isle` + `space_ofis`, CLI), `test_metin.py` 15 → 23 test (UTF-16, ikili reddi, intake, `_meta.json`, redaksiyon, docx zengin/eski davranış). Koşum:
    `python -m unittest discover -s tests -p "test_ofis.py"` · `-p "test_metin.py"` · tam `discover`.

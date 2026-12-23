# Ofis ve Format Dönüştürücüleri (`ofis_donustur.py`, `space_ofis.py`, `metin_donustur.py`)

**Tarih:** 2026-12-22 · **İş:** 6. tur P0-2 (U1) · **Durum:** uygulandı
**Dosyalar:** `scripts/ofis_donustur.py` (yeni), `scripts/space_ofis.py` (yeni), `scripts/metin_donustur.py` (güncellendi), `tests/test_ofis.py` (yeni), `tests/test_metin.py` (eklemeler), `docs/ofis_donustur.md`

## 1. Amaç ve kapsam

`sources/raw` içine giren **xlsx/xlsm, xls, pptx, ppt, csv/tsv, html/htm, epub, ipynb** dosyaları sayfa/slayt/bölüm/hücre işaretli Markdown'a dönüştürülür; her eser `cleaned/<slug>/<slug>.md` + `cleaned/<slug>/_meta.json` üretir; tablolar `index/tables/tables.jsonl`, slaytlar `index/slides.jsonl` altında kitap bazlı atomik güncellenir. `metin_donustur.py` `.txt/.md/.docx` yolunu korur ve ofis uzantılarını aynı slug/resume/log kurallarıyla bu modüle devreder. **7. tur eklemeleri** (genel metin ailesi `kind:"text"`, `.xls`/`.ods` calamine, ikili katalog `kind:"binary"`, `.py`/`.pdf` hariç her dosya) için §11'e; **görsel açıklama hattı** (`kind:"image"`, `gorsel_donustur.py`) için §12'ye; **8. tur içerik bütünlüğü düzeltmeleri** (yorum, grafik, gömülü görseller, kırpma raporu, satır sınırı, ODS formül, PPTX başlıksız slayt) için §13'e; **9. tur (C1) kalan sınırlar** (veri doğrulama, koşullu biçim, genişlik/yükseklik, sayı biçimleri, pivot, chartEx, SmartArt, ODS formül çevirisi) için §14'e; **9. tur (C4) eski Office ikili biçimleri** (`.xls` COM-first + calamine fallback, `.ppt`, `.doc`; `ms_office_com.py`) için §15'e bakın.

| Uzantı | `kind` | Blok (s.<N>) başına kaynak | Özet |
|---|---|---|---|
| `.xlsx` `.xlsm` | `xlsx` | Excel sayfası (`## Sayfa N: Ad` + pipe tablo); >2400 kar satır sınırından bölünür, tablo başlığı her blokta yinelenir | formüller `=A2*B2 (önbellek: 12)` / `(önbellek yok)`, birleşik hücre notu, tarih, gizli sayfa, yorum/Excel tablosu/adlandırılmış aralık (varsa) |
| `.xls` | `xlsx` | **ms-office-com açıksa** geçici `.xlsx` → xlsx hattının tamamı (formüller, sayı biçimleri, yorum, grafik, görsel, pivot…); **yoksa/hatada** calamine (değer/önbellek + `xls: formül metni yok …` dürüst notu) | meta: `kaynak_bicim:".xls"`, `ceviri:"ms-office-com"` ya da `"yok"` (+ `ceviri_hata`); §15.1 |
| `.pptx` | `pptx` | Slayt (`## Slayt N: Başlık`, maddeler, tablolar, `**Notlar:**`); >2400 kar ise parçalı | başlık, madde düzeyi, tablo, görsel sayısı, konuşmacı notu |
| `.ppt` | `pptx` | **ms-office-com açıksa** geçici `.pptx` → pptx hattının tamamı; COM yok/başarısızsa `ValueError` (metin_donustur ikili katalog yazar + hatalı sayar) | meta: `kaynak_bicim:".ppt"`, `ceviri:"ms-office-com"`; §15.2 |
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
Ek alanlar (opsiyonel, geriye uyumlu): `engine` (xlsx/pptx), `defined_names`, `sheets[].merges/comments/tables/truncated`, `slides[].hidden`, `delimiter`/`format` (csv/tsv), `chapter_titles`, `code_cells`/`markdown_cells`/`total_cells`/`kernel`, `ext`; `.xls`/`.ppt` için `kaynak_bicim` (".xls"/".ppt"), `ceviri` (`"ms-office-com"` | `"yok"`) ve hata varsa `ceviri_hata` (§15).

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

- **`.xls` ve `.ods`** 7. turda `python-calamine` ile eklendi (bkz. §11); **9. tur (C4)**: `.xls` ve `.ppt` artık Microsoft Office COM açıkken (Windows + Office + `ms-office-com`, `scripts/ms_office_com.py`) geçici OOXML'e çevrilip xlsx/pptx hattına girer; `.doc` da `metin_donustur` içinde COM ile `.docx`'e çevrilip `docx_donustur` hattına girer (bkz. §15, `docs/ms_office_com.md`). COM kapalıysa/Office yoksa: `.xls` calamine + dürüst not, `.doc`/`.ppt` **ikili katalog** (`metin_donustur`; kind `binary`; OLE ise "eski Office ikili biçimi" notu). **`.odt`, `.xlsb`** gibi diğer ikili Office/Office-dışı biçimler hâlâ ikili katalogdur. Gizli adlar (`.env*`, `*.pem`, `id_rsa`, `credentials*.json` …) hiç işlenmez (atlandı logu). A (stdlib) + B (openpyxl) yolları xlsx için yeterli; calamine `.ods` ve COM'suz `.xls` içindir.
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
10. **Test sayıları:** `test_ofis.py` 40 test (A/B modu, intake, redaksiyon kancası, uçtan uca `metin_donustur.isle` + `space_ofis`, CLI, `.ods`/calamine + ikili katalog uçtan uca; `IcerikButunluguTestleri` 17 test — 8. tur: yorum, grafik, görsel/tasvir/env, kırpma raporu, satır sınırı bölme, merged header, ODS formül, PPTX grafik/görsel/başlıksız slayt, IPYNB/HTML/EPUB görsel; 9. tur: veri doğrulama + koşullu biçim + genişlikler, sayı biçimleri A/B, pivot, chartEx, SmartArt, ODS formül çevirici), `test_metin.py` (8. tur itibarıyla 42 test), `test_gorsel_donustur.py` (23 test). Koşum:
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

## 13. 8. tur içerik bütünlüğü düzeltmeleri (ofis hattı)

Denetçi raporu `docs/tam_icerik_analizi_2026-12-23.md` §3.1–3.2'deki ofis kayıpları kapatıldı. Tümü `ofis_donustur.py` içindedir; A (stdlib+XML) ve B (openpyxl/python-pptx) yolları **aynı ortak XML okuyucularını** kullanır → iki mod aynı md/meta üretir. Testler: `tests/test_ofis.py::IcerikButunluguTestleri` (11 test; `gorsel_donustur.aciklama_uret` mock'lu, gerçek API çağrısı yok).

### 13.1 XLSX hücre yorumları (BUG düzeltmesi)
`xl/commentsN.xml` (ve openpyxl'in `xl/comments/commentN.xml`) standart yapısında `<comment>` düğümleri `<commentList>` altındadır. `_xlsx_sayfa_yapi` artık yalnız kök çocuklarını değil **tüm `comment` torunlarını** (`croot.iter()`) gezer; `ref` + `<text>` içindeki tüm `<t>` parçaları birleştirilir. md: `Yorum B2: …`; `meta.sheets[].comments` = sayı. openpyxl `Comment(...)` ile üretilmiş dosyalar da aynı yoldan okunur.

### 13.2 XLSX grafikleri (`### Grafik: …`)
- Kaynak: sayfa XML'indeki `<drawing r:id>` → `xl/worksheets/_rels/sheetN.xml.rels` → `xl/drawings/drawingK.xml` → `xdr:graphicFrame` içindeki `c:chart r:id` → drawing rels → `xl/charts/chartM.xml`. Ortak çözücü: `_chart_xml_coz` (xlsx ve pptx aynı).
- Çıkarım: başlık (`c:title` → `a:t`, yoksa `c:v`), tür (`barChart/bar3DChart`→`bar`, `lineChart`→`line`, `pieChart/pie3DChart`→`pie`, `doughnutChart`→`doughnut`, `areaChart`→`area`, `scatterChart`→`scatter`, `radarChart`→`radar`, `bubbleChart`→`bubble`, `stockChart`→`stock`, `surfaceChart`→`surface`), kategori ekseni/değer ekseni başlıkları (`catAx/dateAx`/`valAx` → `c:title`), kategoriler (`c:cat`/`c:xVal`: `strCache`/`numCache`/`strLit`/`numLit` `pt`'leri `idx` sırasıyla), seri adı (`c:ser/c:tx`) ve değerleri (`c:val`/`c:yVal`).
- Biçim:
  ```markdown
  ### Grafik: Aylık Satış
  - tür: bar
  - kategori ekseni: Ay
  - kategoriler: Oca, Şub, Mar
  - değer ekseni: Adet
  - seri Satış: 10, 20, 30
  ```
  Başlık yoksa `### Grafik: (başlıksız)`; eksen başlığı yoksa o satır yazılmaz. Çoklu grafikte aralarına boş satır konur. Grafikler ait olduğu sayfa bloğunun sonuna (notlardan sonra, görsellerden önce) eklenir; `meta.sheets[].charts`, `meta.charts` (toplam).
- **Önbelleksiz grafikler (openpyxl):** openpyxl `BarChart/LineChart` çıktısında `c:strCache/numCache` yoktur, yalnız `c:f` referansı vardır (`'Satış'!$B$2:$B$4`). `_xlsx_grafik_coz`, eksik kategorileri/seri adını/değerleri `_xlsx_ref_coz` ile **sayfa ızgaralarından** çözer (tırnaklı sayfa adı, `$`, tek hücre/aralık, büyük-küçük harf toleransı). Çözülemezse `(kaynak: <ref>)` yazılır. Kategoriler sayısal (`numRef`) olsa bile ızgaradan metne çevrilir.
- **Sayfaya bağlanmamış grafik parçaları** (`xl/charts/chart*.xml` hiçbir drawing'e bağlı değilse): kitap sonuna ayrı bir `## Grafikler` bloğu (`<!-- s.N -->`; `meta.free_chart_pages`). Grafik içeren ama hücresi olmayan sayfa artık `_(boş sayfa)_` yazmaz.
- Sınırlar: `chartEx` (waterfall/treemap/sunburst vb. Office 2016+ uzantı grafikleri) okunmaz; SmartArt/mini-grafik yoktur; kombine grafikte `plotArea` içindeki her grafik türü ayrı `### Grafik` bloğu olur (aynı başlıkla); 3B türler düz türe eşlenir; pivot chart standart chart XML'i ise okunur.

### 13.3 Gömülü görseller — ortak kural (`sources/figures/<slug>/`)
- **Dosya yolu:** `<space>/sources/figures/<slug>/<etiket>.<uz>` (küçük harf uzantı: `png/jpg/gif/bmp/webp/tiff/emf/wmf/svg/...`). `eser_yaz` (dolayısıyla `metin_donustur.isle` / `ofis_donustur.isle`) bu klasörü `donustur_eser(src, slug, figures_dir=...)`'a geçirir. `donustur_eser` `figures_dir` verilmeden çağrılırsa **diske yazmaz ve tasvir çağırmaz**; md'de boyutlu yer tutucu (`[görsel: etiket (WxH)]`) yer alır, `meta.gorseller` yine sayılır.
- **Etiketler:** xlsx `sayfa{i}_gorsel{k}`, pptx `slayt{N}_gorsel{K}`, ipynb `hucre{K}_gorsel{J}` (K = yayılan hücre sırası = md'deki `s.N`), HTML `html_gorsel{k}`, EPUB `epub_gorsel{k}` (kitap genelinde artan).
- **Tasvir kuralları (`GorselKutu`):**
  - Yalnız PIL'in açabildiği raster görseller tasvir edilir; boyut PIL'den okunur (`WxH`).
  - **Herhangi bir kenar < 64 px** ise tasvir edilmez (yer tutucu).
  - Kitap başına en fazla **40** tasvir (`KOVAN_GOMULU_GORSEL_MAX` ile değiştirilir; `0` = kapalı).
  - `KOVAN_GOMULU_GORSEL_TASVIR=0` → tasvir üretilmez (dosya yine yazılır, md'de yer tutucu).
  - Tasvir: `gorsel_donustur.aciklama_uret(Path(dosya))` (lazy import, try/except; modül yoksa/API `hata` verirse/istisna olursa yalnız yer tutucu; istisna dışarı sızmaz; açıklama tek satıra düzleştirilir).
  - md satırı: `**Görsel <etiket>:** <alt metin varsa> (<W>x<H>) — <tasvir>`; tasvir yoksa `**Görsel <etiket>:** <alt> (<W>x<H>) — [görsel: <etiket> (<W>x<H>)]`. Boyut bilinmiyorsa (raster değil/bozuk) parantezler düşer: `[görsel: <etiket>]`.
- **`_meta.json`:** `gorseller: N` (çıkarılan görsel dosyası sayısı; xlsx/pptx/html/epub/ipynb'de her zaman), `sheets[].images`, `slides[].gorseller` (o slayttaki çıkarılan görsel). `slides.jsonl` şeması değişmedi (`images` = slayttaki `p:pic` sayısı).
- **XLSX:** `xl/media/*` + drawing `xdr:pic` + `a:blip r:embed` → drawing rels → medya; alt metin `xdr:cNvPr@descr` (jenerik `Picture/Image/Resim` ise boş; sonra anlamlı `name`). Drawing'deki `<c:chart>` ve `<xdr:pic>` belge sırasıyla işlenir. Drawing'e bağlı olmayan `xl/media` dosyaları çıkarılmaz.
- **PPTX:** slayt rels → `.../image` hedefleri (`ppt/media/*`); alt metin slayt XML'indeki `p:pic/p:nvPicPr/p:cNvPr@descr` (yoksa `title`, o da yoksa jenerik olmayan `name`) `r:embed` rid'iyle eşlenir. Slaytta `_(N görsel)_` satırı korunur, altına `**Görsel slaytN_gorselK:** …` satırları gelir. Aynı medya parçası birden çok slaytta/şekilde kullanılırsa her slayt için ilgili rels üzerinden bir kez çıkarılır (`images` sayacı `p:pic` sayısı olarak kalır).
- **IPYNB:** `outputs[]` içinde `output_type` `display_data`/`execute_result` ve `data["image/png"]` / `data["image/jpeg"]` (base64, satır listesi olabilir) → çözülür, `hucre{K}_gorsel{J}.png|jpg` yazılır; md: kod çiti + `**Çıktı:**` metin özeti (eskisi gibi) + `**Görsel: hücre K çıktısı** — <tasvir veya `[görsel: WxH]`>`. Çözülemeyen/başka `image/*` türleri (ör. SVG) metin özetinde `[görsel çıktı]` olarak kalır.
- **HTML:** `<img>` `src`'si `data:` URI ise base64 çözülür; göreli yerel yol ise **yalnız HTML dosyasının klasör ağacı içindeyse** (`..` ile dışarı çıkamaz) okunur; `http(s)://` / `//` / diğer şemalar indirilmez → markdown `![alt](url)` olarak kalır. Çıkarılan görselin `![alt](src)` markdown'ı `**Görsel html_gorselK:** …` satırıyla değiştirilir; data URI base64'ü md'ye girmez (eski sızıntı kapandı).
- **EPUB:** Bölüm XHTML'lerindeki `![alt](href)`'ler bölüm dosyasına göre zip içinde çözülür (`_zip_goreli`), `epub_gorselK` olarak yazılır/tasvir edilir. Bölümlerde referans verilmeyen `manifest` `image/*` öğeleri kitap sonuna `## Görseller` bloğu olarak eklenir (sayfa işareti artar; `chapters` değişmez). `image/svg+xml` gibi raster olmayanlar dosya olarak yazılır, tasvir edilmez.
- **U5 notları:** `sources/figures/` altındaki dosyalar `sources/raw` ham kaynaklarından ayrıdır; `space_pack` ham sayımı `sources/raw` üzerinden yapmaya devam eder (figures ham PDF/doküman sayılmaz). Görsel tasvirleri md'ye normal metin olarak girer → vektör/BM25/read aramasında bulunur; `kind` yine `xlsx/pptx/ipynb/html/epub` olarak kalır. `sources/figures` light kopyada `sources/` ile birlikte taşınır (yoksa md satırları yine okunur, dosya yolları bilgi amaçlıdır).

### 13.4 50k/200 kırpma raporu
- md başlığında (bilgi satırının altında, blok bölünmelerinde yinelenir):
  `_(KIRPILDI: 50.010 satırdan 50.000'i işlendi; 10 satır kırpıldı.)_` ve/veya
  `_(KIRPILDI: 210 sütundan 200'ü işlendi; 10 sütun kırpıldı.)_` (binlik ayırıcı `.`).
- `_meta.json` `sheets[]`: `truncated: {"rows": 10, "cols": 0}`, `rows_total`, `cols_total`, `rows_truncated`/`kayip_satir` (satır kırpıldıysa), `cols_truncated`/`kayip_sutun` (sütun kırpıldıysa). `rows`/`cols`/`range` işlenen (kırpılmış) boyutu gösterir; `tables.jsonl` `n_rows/n_cols` işlenen boyutla tutarlıdır.
- Kırpma yalnız güvenlik sınırıdır (`MAKS_SATIR=50000`, `MAKS_KOLON=200`); kayıp artık sessiz değildir.

### 13.5 Geniş sayfa blokları satır sınırından bölünür
`BlokYazici._satir` önceki sürümde satır mevcut bloğa sığmayınca satırı **kaldığı yerden** karakter sınırında bölüyordu (geniş sayfada `K44` hücresi ikiye bölünüyordu). Yeni davranış: satır mevcut bloğa sığmıyorsa **yeni blok açılır** (başlık + tablo başlığı/ayırıcı yinelenir); satır oraya tam sığıyorsa bütün olarak yazılır. Yalnız tek satır bir bloğun tüm kapasitesini aşıyorsa (ör. tek hücresi 2400 karı geçen satır) son çare olarak karakter sınırından bölünür. CSV'nin kendi bölümlemesi zaten satır sınırındadır.

### 13.6 Birleşik (merged) başlık satırı → `tables.jsonl.headers`
`_xlsx_merge_basliklar`: başlık satırı (`min_r`) ile kesişen her birleşik aralığın değeri (sol-üst hücre) aralığın başlık satırındaki tüm sütunlarına yayılır. Örn. `A1:C1 = "Satış Raporu"` → `headers = ["Satış Raporu","Satış Raporu","Satış Raporu"]`; `A1:B1="Bölge", C1:D1="Satış"` → `["Bölge","Bölge","Satış","Satış"]`. `n_cols`, `n_rows`, `range` değişmez. md'de `Birleşik hücre: A1:C1 = Satış Raporu` notu aynen kalır.

### 13.7 `.ods` formülleri (ve birleşik hücreler) — `.xls` dürüst notu
- **ODS:** calamine yalnız değer verir; `_ods_yapi` stdlib `zipfile` + `defusedxml` ile `content.xml`'i okur: her `table:table-cell`'in `table:formula` özniteliği (`of:=`/`oooc:` öneki ve baştaki `=` atılır) + önbellek değeri (`office:value-type`: float/percentage/currency → `office:value`, boolean → `TRUE/FALSE`, date → `YYYY-MM-DD[ HH:MM:SS]`, string → `office:string-value`/`text:p`). Hücre xlsx ile aynı biçimde yazılır: `=SUM([.A2:.B2]) (önbellek: 7)`; önbellek yoksa `=A2*B2 (önbellek yok)`. `sheets[].formulas` ve `tables.jsonl.formulas` sayılır; `space_ofis table --formula` çalışır. `number-columns-spanned`/`number-rows-spanned` → birleşik hücre notu + `meta.sheets[].merges` (calamine `merged_cell_ranges` boş dönse bile). `number-rows-repeated`/`number-columns-repeated` sınırlı açılır (`MAKS_SATIR`/`MAKS_KOLON` + pay); sayfa eşlemesi önce ad, olmazsa sıra iledir. `content.xml` okunamazsa md/meta notu "ods: formül metni çıkarılamadı; yalnız değerler". Formül metinleri OpenFormula sözdizimindedir (`[.A2:.B2]`), Excel sözdizimine çevrilmez.
- **XLS:** calamine formül metni vermez. md ilk sayfa başlığında `_(not: xls: formül metni yok (calamine yalnız değer/önbellek verir); stiller/biçim uygulanmaz)_`, `meta.not` aynı metin. Değerler calamine'den gelir; formül sayısı 0 görünür — bu bir eksiklik değil, biçimin sınırıdır. **9. tur (C4) güncellemesi:** ms-office-com açıksa `.xls` önce geçici `.xlsx`'e çevrilir ve xlsx hattının tamamı (formüller + önbellek, sayı biçimleri…) uygulanır; calamine + bu not yalnız COM kapalı/Office yok/`MsOfficeHata` durumunda devrededir — bkz. §15.1.

### 13.8 PPTX ek düzeltmeleri
- **Grafik slaytları:** slayt rels'inde `Type …/chart` olan hedefler (`ppt/charts/chart*.xml`) ortak `_chart_xml_coz` ile çözülür; slayt bloğuna görsellerden sonra `### Grafik: …` satırları eklenir. Grafik dışında içeriği olmayan slayt artık `_(boş slayt)_` değildir. `meta.slides[].charts`, `meta.charts`. (python-pptx grafikleri `strCache/numCache` taşır; önbelleksiz üreticilerde `(kaynak: ref)` yazılır — pptx'te ızgara çözümü yapılmaz.)
- **Görseller:** `slaytN_gorselK` kuralı §13.3'te; alt metin `p:cNvPr@descr`.
- **Başlıksız slayt:** eski davranış ilk maddeyi başlığa terfi ettiriyordu (yapı kayması). Artık başlık placeholder'ı yoksa başlık **uydurulmaz**: md başlığı `## Slayt N` (iki nokta ve başlık yok), tüm paragraflar madde olarak kalır; `meta.slides[].title = ""`, `slides.jsonl.title = ""`. Başlıklı slaytlar aynen `## Slayt N: Başlık` olarak kalır. `space_ofis.cmd_slide` meta'sız fallback'i `^## Slayt N(:|$)` deseniyle iki biçimi de bulur.

### 13.9 Hâlâ çıkarılmayanlar (dürüst sınır listesi)
Veri doğrulama, koşullu biçimlendirme, sütun genişliği/satır yüksekliği, hücre stili/renk/yüzde/para biçimi, pivot tablolar, xlsx'te drawing'e bağlı olmayan medya, chartEx/SmartArt, `.xls` formül metni, ODS formül sözdizimi çevirisi, `.doc`/`.ppt` (ikili katalog), DOCX OMML denklemi (bu ajanın dosyaları dışında — `docs/butunluk_duzeltmeleri.md` / `docs/tam_icerik_analizi_2026-12-23.md`).

> **Not:** Bu listenin ofis kısmı (veri doğrulama, koşullu biçimlendirme, genişlik/yükseklik, sayı biçimleri, pivot, chartEx, SmartArt, ODS formül çevirisi) **9. turda kapatıldı** → §14. `.xls` formül metni ve `.doc`/`.ppt` **9. tur (C4)** ile COM açıkken kapatıldı → §15. Kalan gerçek sınırlar §14.10 ve §15.5'tedir.

## 14. 9. tur (C1): kalan ofis sınırları — XLSX/ODS/PPTX derin çıkarım

Tümü `ofis_donustur.py` içinde; XLSX'in yeni yapısal alanları yine **ortak XML taramasından** gelir (A ve B yolu aynı md/meta üretir; sayı biçimleri iki yolda da ortak `_sayi_bicimle` ile biçimlenir). Testler: `tests/test_ofis.py::IcerikButunluguTestleri` (17 test; openpyxl/python-pptx varsa gerçek dosyayla, yoksa zip XML enjeksiyonu; `gorsel_donustur` mock'lu).

### 14.1 XLSX veri doğrulama (`sheets[].validations`, md `### Veri doğrulama`)
- Kaynak: `sheetN.xml` → `dataValidations/dataValidation` (`sqref`, `type`, `operator?`, `formula1?`, `formula2?`, `showDropDown="1"` ise `showDropDown: true`). `_meta.json` `sheets[].validations`: `[{"sqref":"B2:B10","type":"list","formula1":"\"Evet,Hayır\""}, {"sqref":"D2:D10","type":"whole","operator":"between","formula1":"1","formula2":"100"}]` (boşsa alan yok).
- md sayfa bloğunun sonuna:
  ```markdown
  ### Veri doğrulama
  - B2:B10: liste (Evet, Hayır)
  - C2:C10: liste (Formuller!$A$2:$A$5)
  - D2:D10: tam sayı (1–100)
  - E2:E10: ondalık (>0)
  ```
  Tür adları: `list`→liste, `whole`→tam sayı, `decimal`→ondalık, `date`→tarih, `time`→saat, `textLength`→metin uzunluğu, `custom`→özel formül. Satır içi liste (`"Evet,Hayır"`) tırnaklarından arındırılıp virgüllerden sonra boşlukla yazılır; aralık/formül referansları metin olarak korunur. Operatörler: `between` → `(1–100)`, `notBetween` → `(1–100 arasında değil)`, `equal/notEqual/greaterThan/lessThan/greaterThanOrEqual/lessThanOrEqual` → `= ≠ > < ≥ ≤` önekli (`(>0)`). Girdi/uyarı mesajları, `allowBlank`, `showErrorMessage` çıkarılmaz.

### 14.2 XLSX koşullu biçimlendirme (`sheets[].conditional_formats`, md `### Koşullu biçimlendirme`)
- Kaynak: `conditionalFormatting@sqref` + `cfRule@type,operator` + `formula` alt düğümleri → `[{"sqref":"A1:A10","type":"cellIs","operator":"greaterThan","formula":["5"]}, {"sqref":"B1:B10","type":"colorScale"}, {"sqref":"C1:C10","type":"dataBar"}, {"sqref":"D1:D10","type":"expression","formula":["$A11>0"]}]`. `type` neyse (`cellIs`, `expression`, `colorScale`, `dataBar`, `iconSet`, `top10`, `duplicateValues`, `containsText` …) adıyla yazılır; `formula` yalnız varsa (liste).
- md: `### Koşullu biçimlendirme` + `- A1:A10: cellIs greaterThan 5`, `- B1:B10: colorScale`, `- C1:C10: dataBar`, `- D1:D10: expression $A11>0`. `_meta.json` en fazla **20** kural (`conditional_formats`); fazlası varsa `conditional_formats_total` yazılır, md'de `… N kural daha` satırı. Renk ölçeği/veri çubuğu/ikon seti renk ve eşik değerleri çıkarılmaz (tür adı yeterli).

### 14.3 Sütun genişliği / satır yüksekliği (`column_widths`, `row_heights`)
- `<cols><col min max width customWidth>` → `sheets[].column_widths`: `[{"min":1,"max":1,"width":20.0,"custom":true}, {"min":2,"max":2,"width":12.5,"custom":true}]` (en fazla **30**; fazlası `column_widths_total`). `customWidth="1"` ise `"custom": true`.
- `<row r ht customHeight="1">` → `sheets[].row_heights`: `[{"row":2,"height":30.0}, {"row":5,"height":18.5}]` — **yalnız customHeight** satırlar, en fazla **20** (fazlası `row_heights_total`). Varsayılan yükseklikli satırlar yazılmaz.
- md'ye yazılmaz (üstveri); Excel'de açılış görünümü için değil, yapı envanteri içindir.

### 14.4 Sayı biçimleri — yüzde / para / binlik / ondalık (TR yerel)
- **Tek stil:** Türkçe yerel biçim — binlik ayırıcı `.`, ondalık `,`, yüzde `%` işaretin (kodda) durduğu yerde, negatif `-` önekli, yuvarlama **ROUND_HALF_UP** (2,5 → 3). Örnekler: `0.125` + `0.0%` → `12,5%`; `1234` + `#,##0` → `1.234`; `1234.5` + `$#,##0.00` → `$1.234,50`; `3.14159` + `0.00` → `3,14`; `1234.5` + `₺#,##0.00` → `₺1.234,50`; `1234.5` + `#,##0.00 " TL"` → `1.234,50 TL`; `-0.5` + `0%` → `-50%`; `1234567.891` + `#,##0.00` → `1.234.567,89`; `2.5` + `0.##` → `2,5`; `0.125` + `0.00%` → `12,50%`.
- **A yolu:** `styles.xml` `cellXfs[s]@numFmtId` → `numFmts` özel `formatCode` ya da yerleşik kod tablosu (`_YERLESIK_KOD`: 0 General, 1 `0`, 2 `0.00`, 3 `#,##0`, 4 `#,##0.00`, 9 `0%`, 10 `0.00%`, 37–40, 48, 49 `@` …). Tarih/saat tespiti (`_ozel_fmt_turu`, `Stiller.tur`) **korunur**; tarih değilse `_sayi_bicimle(float(deger), kod)` uygulanır. Formül önbelleği de aynı biçimden geçer.
- **B yolu:** openpyxl `cell.number_format` kodu aynı `_sayi_bicimle`'ye verilir (`_py_hucre_deger`). İki yol aynı md'yi üretir (test: openpyxl ile üretilmiş 10 biçim + General hücresi, B ve A modunda birebir aynı md/meta).
- **Kural:** `General`, `@` (metin), tarih/saat kodları, bilimsel (`E+`), kesir (`?/?`) ve tanınmayan kodlar → **ham değer** (eski davranış: `12`, `12.5`). Desteklenen öğeler: `%` (çoklu `%` dahil), binlik `,`, ondalık `0`/`#` (isteğe bağlı `#` sondaki sıfırları kırpar), para simgesi `$ ₺ € £` ve `[$€-2]`/`[$$-409]` köşeli para birimi, `"..."` tırnaklı ve `\x` kaçışlı literal ön/orta/son ekler (ör. `" TL"`), `[Red]`/koşul köşeli parçaları (yok sayılır), `_x`/`*x` dolgu belirteçleri (atlanır).
- **Sınırlar:** Kodun ikinci/üçüncü bölümü (negatif/ sıfır biçimi, ör. `(1.234,50)` parantezli negatif) uygulanmaz — yalnız ilk bölüm kullanılır, negatif `-` önek alır; renk/font uygulanmaz; bilimsel gösterim ham kalır; sondaki ölçekleme virgülü (`#,##0,` binlik kısaltma) yok sayılır; `?` yer tutucu `0` gibi işlenir; `[h]:mm` süre biçimleri tarih/saat yoluyla değerlendirilir (mevcut davranış).

### 14.5 Pivot tablolar (`sheets[].pivots`, md `### Pivot tablolar`)
- Kaynak: sayfa rels → `.../pivotTable` → `xl/pivotTables/pivotTable*.xml`; cache tanımı önce pivotTable rels (`.../pivotCacheDefinition`) ile, yoksa `workbook.xml` `<pivotCaches><pivotCache cacheId r:id>` + `workbook.xml.rels` üzerinden bulunur (`xl/pivotCache/pivotCacheDefinition*.xml`). `pivotCacheRecords` **okunmaz** (özet yeterli).
- `_meta.json` `sheets[].pivots`:
  ```json
  [{"ad":"PivotTable1","kaynak":"Veri!A1:D20","satirlar":["Bölge"],"sutunlar":["Ay"],
    "degerler":[{"alan":"Satış","islev":"sum","etiket":"Toplam Satış"},
                {"alan":"Satış","islev":"count","etiket":"Adet"}],"filtreler":["Ürün"]}]
  ```
  `kaynak` = `worksheetSource@sheet!@ref`; `satirlar`=`rowFields`, `sutunlar`=`colFields`, `filtreler`=`pageFields` (`fld`), `degerler`=`dataFields` (`fld` → cacheField adı `alan`, `subtotal` → `islev` (yoksa `sum`), `name` alandan farklıysa `etiket`). Alan adları `cacheFields/cacheField@name`'den. `filtreler` boşsa alan yok.
- md sayfa sonu: `### Pivot tablolar` + `- PivotTable1 (kaynak Veri!A1:D20): satır Bölge; sütun Ay; filtre Ürün; değer SUM(Satış), COUNT(Satış)` (parçalar `; ` ile; boş olanlar yazılmaz).
- Sayfa rels'i olmayan (hiçbir sayfaya bağlanmamış) pivotTable parçaları kitap sonuna `## Pivot tablolar` bloğu (`meta.free_pivot_pages`). Pivot özetinin sayısal hücre değerleri (pivotTable'ın kendi önbelleği) çıkarılmaz — yalnız yapı (alan/eksen/hesap) özeti.

### 14.6 chartEx (`xl/charts/chartEx*.xml`: waterfall / treemap / sunburst …)
- Drawing'deki `cx:chart r:id` (chartEx ilişkisi) ya da sayfaya bağlanmamış `xl/charts/chartEx*.xml` → `_chartex_xml_coz`: başlık (`cx:title` → `a:t`/`cx:v`), tür = `cx:series@layoutId` (`waterfall`, `treemap`, `sunburst`, `funnel`, `clusteredColumn` …), seri adı (`cx:tx/cx:txData/cx:v` ya da `cx:f`), kategoriler (`cx:data/cx:strDim` `cx:pt` değerleri), değerler (`cx:numDim` `cx:pt` değerleri; önbellek yoksa `cx:f` referansı).
- md, normal grafiklerle aynı biçim: `### Grafik: Gelir Akışı` + `- tür: waterfall` + `- kategoriler: Oca, Şub, Mar` + `- seri Gelir: 10, 20, 30`. `meta.charts` / `meta.sheets[].charts` / `free_chart_pages` sayımına dahildir.
- Çözülemeyen/boş chartEx dosyası kaybolmaz: `### Grafik: <ad>` + `- chartEx grafiği: xl/charts/chartEx2.xml` (varsa `(tür: …; başlık: …)`). Sınırlar: chartEx eksen/renk/stil/veri etiketi yok; tür adı `layoutId` olarak İngilizce kalır; `cx:title` dışındaki çok düzeyli etiketler (`cx:lvl` içindeki alt düzeyler) düzleştirilerek alınır (ilk düzey).

### 14.7 PPTX SmartArt / diyagram metni (`### Diyagram (SmartArt)`)
- Slayt rels → `.../diagramData` → `ppt/diagrams/data*.xml`; `dgm:dataModel` içindeki tüm `<a:t>` metinleri belge sırasıyla toplanır (ardışık tekrarlar tekleştirilir). md slayt bloğuna (maddelerden sonra, görsellerden önce):
  ```markdown
  ### Diyagram (SmartArt)
  - Kök Süreç
  - Dal A
  ```
  `meta.slides[].diagrams` = metin parçası sayısı. Diyagram dışında içeriği olmayan slayt artık `_(boş slayt)_` değildir.
- A/B yolları aynı sonucu verir (ekler slayt rels'inden ortak okuyucuyla çıkarılır). Sınırlar: diyagramın düzeni, bağlantı okları, hiyerarşisi, renkleri ve `diagramDrawing`/`diagramLayout` parçaları çıkarılmaz — yalnız metin dizisi; aynı slaytta birden çok diyagram tek başlık altında listelenir.

### 14.8 ODS formül sözdizimi (Excel benzeri)
- `_ods_formul_cevir`: OpenFormula → Excel benzeri: `[.A2:.B2]` → `A2:B2`, `[.A1]` → `A1`, `[$Sayfa2.A1:.A3]` → `Sayfa2!A1:A3`, `[.$A$1]` → `$A$1` (`$` korunur), tırnak dışı `;` argüman ayırıcısı → `,`, `"..."` string sabitleri (içindeki `;` ve `.`) korunur; `of:`/`oooc:` ve baştaki `=` zaten temizlenir.
- md: `=SUM(A2:B2) (önbellek: 7)` / `=A2*B2 (önbellek yok)` — xlsx ile aynı biçim; `space_ofis table --formula` bu metni gösterir. Orijinal formül `_meta.json` `sheets[].formulas_raw` sözlüğünde saklanır: `{"A3": "of:=SUM([.A2:.B2])", "B3": "of:=A2*B2"}` (yalnız formüllü sayfalarda).
- Sınırlar: yalnız sözdizimi dönüşümü — OpenFormula'ya özgü işlev adları/operatörleri (`COM.MICROSOFT.*`, `~` birleşim, `!` kesişim, `{1;2}` dizi sabitleri) olduğu gibi kalır; Excel'in anlamadığı adlar hesaplanmaz (zaten değer önbellekten gelir).

### 14.9 `.xls`
**9. tur (C4) güncellemesi — bkz. §15.1:** ms-office-com açıksa `.xls` geçici `.xlsx`'e çevrilir ve xlsx hattı (formüller + önbellek, sayı biçimleri, yorum, grafik, görsel, pivot…) uygulanır — formül metni artık vardır. COM kapalı / Office yok / `MsOfficeHata` durumunda calamine değerleri/tarihleri verir; formül metni yoktur (`meta.not` + md ilk sayfa notu "xls: formül metni yok …", `meta.ceviri="yok"`).

### 14.10 Kalan gerçek sınırlar (9. tur sonrası)
- `pivotCacheRecords` tam dökümü ve pivot tablonun kendi hücre önbelleği (pivot yapısı özetlenir, sayıları yok).
- Hücre renk/font/kenarlık/hizalama görselleştirmesi (sayı biçim kodları uygulanır; renk/font uygulanmaz), koşullu biçim renkleri/ikonları, veri doğrulama girdi/uyarı mesajları.
- `.xls` BIFF formül metni **yalnız COM yokken** (COM açıkken §15.1); xlsx'te drawing'e bağlı olmayan `xl/media`; chartEx eksen/renk/stil; SmartArt düzen/bağlantı bilgisi; otomatik filtre, sayfa dondurma, veri bağlantıları, makro (reddedilir), `.doc/.ppt` **yalnız COM yokken ikili katalog** (COM açıkken §15.2–15.3), DOCX OMML (bu ajanın dosyaları dışında).

## 15. 9. tur (C4): eski Office ikili biçimleri — `.xls` COM-first, `.ppt`, `.doc`

Denetim doğrulaması 8. turda M11 (`.doc/.ppt` ikili katalog) ve X16 (`.xls` formül metni yok) açık kalmıştı. Microsoft Office COM köprüsü (`scripts/ms_office_com.py`, ayrıntı: `docs/ms_office_com.md`) ile eski ikili biçimler modern OOXML'e çevrilip mevcut hatlara sokulur. Tasarım ilkesi: **COM açıksa modern hat (zengin içerik); COM kapalı/Office yok/`MsOfficeHata` ise eski davranış aynen korunur** (dürüst not ya da ikili katalog; dosya hiçbir durumda kaybolmaz). Ortam: `KOVAN_MSOFFICE_COM` (`0/false/off/hayir/no` → kapalı; varsayılan açık), `KOVAN_MSOFFICE_COM_TIMEOUT` (varsayılan 120 sn). Geçici dosyalar `kovan_com_*` dizininde üretilir ve her durumda (`finally`) silinir.

### 15.1 `.xls` — COM varsa xlsx hattı (formüller dahil), yoksa calamine + dürüst not
- `xls_donustur(src, slug, figures_dir=None)` (ve `donustur_eser` `.xls` dalı): `ms_office_com.komut_acik()` ise `cevir_gecici(src, ".xlsx", "excel")` → geçici `.xlsx` üzerinde `_xlsx_donustur(slug)` (A/B yolu, grafik/görsel/pivot/veri doğrulama/sayı biçimleri dahil tüm xlsx hattı; `figures_dir` korunur, slug değişmez) → meta: `"ext": ".xls"`, `"kaynak_bicim": ".xls"`, `"ceviri": "ms-office-com"`; **`meta.not` ("formüller yok") konmaz**, md'de `xls: formül metni yok` notu olmaz. Örnek (gerçek COM çıktısı): `=SUM(A1:A3) (önbellek: 60)`, `12,5%` (`0.0%` biçimi), `sheets[0].formulas=1`, `tables.jsonl` `formulas=1`, `kind:"xlsx"`.
- COM kapalı / Office yok / `cevir_gecici` ya da çevrilmiş xlsx'i işleme hatası (`MsOfficeHata` dahil her `Exception`): **mevcut calamine dalı** (`calamine_donustur(src, slug, ".xls")`) — değer/önbellek + `xls: formül metni yok (calamine yalnız değer/önbellek verir); stiller/biçim uygulanmaz` dürüst notu (`meta.not` + md); meta'ya ek olarak `"kaynak_bicim": ".xls"`, `"ceviri": "yok"`, hata varsa `"ceviri_hata": "<Tür>: <mesaj>"` (≤300 kar). Geçici dizin her durumda silinir.
- **Intake** değişmedi: `.xls` → OLE başlığı geçerlidir, `python-calamine` ile açılabilirlik (`"sifreli xls"` / `"bozuk xls: …"` / `"python-calamine yok …"`). COM ile açılabilirlik intake'te denenmez (pahalı).

### 15.2 `.ppt` — COM ile pptx hattı; COM yok/başarısızsa hata → `metin_donustur` ikili katalog
- `ofis_donustur.DESTEKLENEN`'e `.ppt` eklendi (`kind_algila(".ppt") == "pptx"`). `_ppt_donustur(src, slug, figures_dir=None)`: COM açıkken `cevir_gecici(src, ".pptx", "powerpoint")` → `_pptx_donustur` (slayt başlığı, maddeler, tablolar, notlar, görseller, grafikler, SmartArt metni; `figures_dir` korunur) → meta: `"ext": ".ppt"`, `"kaynak_bicim": ".ppt"`, `"ceviri": "ms-office-com"`. Gerçek COM çıktısı: `## Slayt 1: KOVAN Eski Sunum`, `- Birinci madde`, `- Ikinci madde`; `slides[0].bullets=2`; `index/slides.jsonl` satırı `book="eski-sunum"`.
- COM kapalı/Office yok → `ValueError("PPT: ms-office-com yok (Office COM kapalı veya Windows değil)")`; COM hatası/dönüşüm sonrası hata → `ValueError("PPT: ms-office-com başarısız: …")`. `ofis_donustur.isle` bunu `hata` olarak loglar (dosya sessizce düşmez). `metin_donustur.isle`: `.ppt` `OFIS_UZANTILARI`'nda olduğu için `eser_yaz` çağrılır; `ValueError` (COM yok/başarısız **ya da** intake reddi) `except` dalında yakalanır → **ikili katalog** yazılır (`_katalog_uret`: `kind:"binary"`, `ext:".ppt"`; meta ek `kaynak_bicim:".ppt"`, `ceviri:"yok"`, `ceviri_hata`; md'de OLE notu + `- not: ms-office-com ile çevrilemedi (…)`) ve `hatali` sayılır; CSV'de `hata`, `ofis_donustur.csv`'de `hata` satırı kalır. Böylece `.ppt` ne sessizce düşer ne de kaybolur.
- **Intake:** `.ppt` için tam OLE imzası `D0CF11E0A1B11AE1` + boyut > 0 → `(True, "ok")`; yarım imza → `"gecersiz ppt: eksik OLE imzasi (D0 CF 11 E0 A1 B1 1A E1 bekleniyordu)"`; imza yok → `"gecersiz ppt: OLE imzasi yok (D0 CF 11 E0 A1 B1 1A E1 bekleniyordu)"`. COM ile açılabilirlik intake'te denenmez. `gizlilik_tara.dosya_denetle` `.ppt`'ye uygulanmaz (`kovan_grind.OFIS_DENETLE_EXTS` listesinde yok; OLE'yi reddederdi).
- **Sahte OLE ön kontrolü:** OLE imzalı ama `PowerPoint Document` CFB akışını taşımayan dosya `ms_office_com.donustur` içinde Office başlatılmadan `MsOfficeHata("geçersiz eski Office dosyası: powerpoint akışı yok …")` ile reddedilir → hızlı katalog.

### 15.3 `.doc` — `metin_donustur` içinde COM ile `.docx` hattı
- `.doc` `metin_donustur.DESTEKLENEN`'e eklendi (OFIS_UZANTILARI'nda değil; `isle` içinde docx dalının yanında ele alınır). COM açıkken `cevir_gecici(src, ".docx", "word")` → `_docx_belgesi` (`docx_donustur.donustur(tmp_docx, space=space, slug=slug)`; modül yoksa `ofis_donustur.docx_zengin` / `docx_metin`) → docx ile aynı `sayfala`/`md_kur`/`_redakte_uygula` yolu → `_meta.json`: `{"kind":"docx","redacted":N,"ext":".doc","engine":"…","gorseller":N,"sayfa":N,"kaynak_bicim":".doc","ceviri":"ms-office-com"}`.
- COM kapalı/Office yok ya da dönüşüm/işleme hatası: **eski davranış** — `_katalog_uret` ikili katalog (`kind:"binary"`, `ext:".doc"`; meta ek `kaynak_bicim:".doc"`, `ceviri:"yok"`, hata varsa `ceviri_hata`; md'de OLE notu + `- not: ms-office-com …`), `islenen` sayılır, `ok` loglanır. Geçici dizin her durumda silinir.
- **Intake (`metin_donustur.intake_dogrula`):** `.doc` tam OLE imzası (`D0CF11E0A1B11AE1`) → `(True, "ok")`; değilse eski davranış `(True, "")` (boyut > 0 yeterli; isle COM dener — RTF/HTML içerikli `.doc`'u Word açabilir — olmazsa katalog yazar). `.ppt` `OFIS_UZANTILARI` üzerinden `ofis_donustur.intake_dogrula`'ya gider (§15.2).

### 15.4 Sözleşme özeti ve testler
- Meta alanları: `kaynak_bicim` (`.xls` | `.ppt` | `.doc`), `ceviri` (`"ms-office-com"` | `"yok"`), hata varsa `ceviri_hata`. `.xls` COM başarısında `not` alanı yoktur; calamine fallback'inde `not` korunur.
- Testler: `tests/test_ms_office_com.py` (yeni; 12 birim + 4 gerçek COM testi — Office yoksa COM sınıfı skip, gerçek COM testleri docx→doc→`metin_donustur.isle`, xlsx→xls→`ofis_donustur.isle` formül+yüzde, pptx→ppt→`metin_donustur.isle` slayt metni, gerçek xls ile calamine fallback), `tests/test_ofis.py::EskiOfficeComGeriDonusTestleri` (8 test, mock'lu: `.xls` COM kapalı/hatalı/başarılı/xlsx hatası, `.ppt` intake + COM yok/hatalı/başarılı, `metin_donustur.isle` `.ppt` kataloğu), `tests/test_metin.py::EskiOfficeFallbackTestleri` (6 test, COM'siz: listeler/intake, `.doc` COM kapalı/hatalı/docx hatası + geçici dizin temizliği, `.ppt` katalog + hata sayacı + mock hata + intake reddi). Mevcut testlerden COM'a bakanlar `KOVAN_MSOFFICE_COM=0` ile eski davranışı sabitler (`test_ods_xls_ve_ikili_katalog_metin_isle_uctan_uca`, `test_ikili_katalog_png_ole_bin_zip_ve_bilinmeyen`).

### 15.5 Kalan sınırlar (C4 sonrası)
- Office kurulu değilse / Windows dışı / `KOVAN_MSOFFICE_COM=0`: `.xls` calamine + dürüst not, `.doc`/`.ppt` ikili katalog (eski davranış).
- COM dönüşümü kayıplı olabilir (SmartArt/grafik sadeleşmesi, bazı efekt/animasyon/tema öğeleri; `.xls`'e eski işlev indirgemesi). Formül önbelleği Excel'in hesapladığı değerdir.
- `.odt`, `.xlsb`, `.pps` gibi diğer eski/ikili biçimler kapsam dışı (ikili katalog). `.doc` sanılan RTF/HTML OLE imzasızsa Word ile dönüşür; sahte OLE (akışsız) hızlı `MsOfficeHata` → katalog.
- Paralel COM çağrıları önerilmez (PID temizliği çağrı öncesi/sonrası yeni PID farkına dayanır); hatlar sıralı çalışır.

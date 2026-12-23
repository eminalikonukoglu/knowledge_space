# KOVAN — DOCX Dönüştürücü (`scripts/docx_donustur.py`)

**Ne:** `.docx` dosyalarını Markdown'a çeviren zengin modül. `metin_donustur.isle()` `.docx` dosyalarını
bu modüle devreder; modül yoksa (izole kopya) eski yol (`ofis_donustur.docx_zengin` / yerel
`docx_metin`) aynen devrededir.

**Neden (denetçi raporu `tam_icerik_analizi_2026-12-23.md` §3.3 / §5.2, açık #11):** eski docx hattında
(1) **OMML denklemler tamamen kayboluyordu** (mammoth `Unrecognised element … oMath`; md'de yalnız
`Denklem:` satırı kalıyordu), (2) **izlenen silme (`w:del`) sessizce düşüyordu**, (3) **gömülü görsel
`data:image/png;base64,…` olarak md'ye gömülüyordu** (metin aramada gürültü, tasvir yok), (4) **tablo boş
başlık satırıyla geliyordu** (`|  |  |`), (5) `_meta.json`'da `engine`/`gorseller` yoktu, (6) A yolu
(kütüphane yok) denklem/silme/görsel etiketini hiç bilmiyordu.

**Dosyalar:** `scripts/docx_donustur.py` (yeni), `tests/test_docx.py` (yeni), `docs/docx_donustur.md`
(yeni); `scripts/metin_donustur.py` (docx dalı, blok kuralı, genel uzantılar, medya atlama) ve
`tests/test_metin.py` güncellendi.

## API

| Fonksiyon | Ne |
|---|---|
| `donustur(path, space=None, slug=None, motor="auto", tasvir=True) -> dict` | Ana giriş. Dönüş: `{"govde": <markdown>, "engine": "mammoth+python-docx"\|"mammoth+xml"\|"python-docx+xml"\|"stdlib", "sayaclar": {"denklem","silindi","gorsel","gorsel_tasvir"}, "gorseller": [...]}`. `gorseller` kaydı: `{"etiket","veri"(bytes),"uzanti","alt","genislik","yukseklik","pil","dosya","tasvir"}`. `space`+`slug` verilmezse **saf**: diske yazmaz, API çağırmaz. Bozuk zip/XML `ValueError` yükseltir. |
| `stdlib_govde(path) -> str` | A yolu saf gövde metni (dosya yazmaz, API çağırmaz; görseller etiketli). `metin_donustur.docx_metin` bunu kullanır. |
| `omml_metin(el) -> str` / `denklem_etiketi(el) -> str` | OMML düğümünü (`m:oMath` / `m:oMathPara`) düz metne lineerleştirir / `[Denklem: …]` etiketi üretir. lxml ve stdlib ElementTree düğümüyle çalışır. |
| `tablolari_duzelt(md) -> str` | markdownify'ın boş başlık satırlı pipe tablolarını düzeltir (ilk veri satırını başlık yapar, ayıracı başlıkla aynı sütun sayısına getirir, hücre içi `\|` kaçışı). |
| `gorselleri_kaydet(records, space, slug, tasvir=True)` / `gorsel_metni(rec)` | Görselleri `<space>/sources/figures/<slug>/gorselK.<uzanti>` altına yazar + tasvir üretir / kaydı md satırına çevirir. |
| `tokenlari_uygula(metin, tokenlar)` | B yolunda mammoth çıktısındaki alfanumerik token'ları (denklem/silindi/görsel) gerçek metne çevirir; görsel satırını kendi paragrafına ayırır. |

`_meta.json` (docx): `{"kind": "docx", "redacted": N, "ext": ".docx", "engine": "...",
"gorseller": N, "sayfa": <blok sayısı>}`.

## İki yol (A / B)

| Yol | Ne zaman | Ne yapar |
|---|---|---|
| **B — `mammoth+python-docx`** | mammoth + lxml (+ python-docx) kuruluysa (varsayılan) | 1) `word/document.xml` + `word/footnotes.xml` + `word/endnotes.xml` **lxml ile ön-işlenir**: `w:del` → `[silindi: …]`, `m:oMath`/`m:oMathPara` → `[Denklem: …]`, `w:drawing`/`w:pict` görselleri → görsel token'ı. 2) Değiştirilmiş zip bellekte mammoth'a verilir; başlık, kalın/italik, listeler, tablolar, dipnotlar, metin kutuları mammoth'tan gelir (base64 görsel gömme engellenmiş olur). 3) python-docx (yoksa XML) ile üstbilgi/altbilgi, XML ile yorumlar eklenir. `engine`: `mammoth+python-docx` (python-docx varsa) ya da `mammoth+xml`. |
| **A — `stdlib`** | mammoth/python-docx yoksa (ör. `bloklu()` testleri, izole kopya) ya da `motor="stdlib"` | `zipfile` + `xml.etree.ElementTree` gövde yürüyüşü: başlık stilleri (`#`), paragraflar, tablolar (`a \| b` satırları), **OMML denklem**, **izlenen silme**, **gömülü görsel etiketi** (aynı XML okuyucular). Üstbilgi/altbilgi/dipnot/yorum **eklenmez** (eski `test_ofis` sözleşmesi korunur). |
| `python-docx+xml` | mammoth yok/olamadı ama python-docx var | Kaba gövde (python-docx `paragraphs`/`tables`) + üstbilgi/altbilgi (python-docx) + yorum ve dipnotlar (XML). Denklem/silme/görsel etiketi bu yedekte yoktur. |

B yolu ön-işleme ayrıntıları:
- `m:oMath` içeren paragraf/denklem dizisi, tablo hücresi ve dipnotlar işlenir; `m:oMathPara` içindeki
  birden çok `oMath` `, ` ile birleştirilir.
- `w:del` yalnız paragraf içeriğindeyse işlenir; `w:pPr/w:rPr/w:del` gibi **paragraf işareti silmesi**
  `[silindi]` üretmez (mammoth paragrafları birleştirir). İzlenen ekleme `w:ins` mammoth çıktısında
  zaten gelir (korunur).
- Görsel: `w:drawing` içinde `a:blip` (`r:embed`/`r:link`), `w:pict` içinde `v:imagedata` (`r:id`);
  `mc:AlternateContent` içindeki `mc:Fallback` kopyası atlanır (tek görsel sayılır). Görsel değilse
  (metin kutusu, şekil, grafik) dokunulmaz; metin kutusu metni mammoth/stdlib tarafından korunur.
- Token'lar `KOVNTK{tip}{sıra}Q` (tip: `EQ`, `DEL`, `IMG`) biçimindedir; belge XML'inde zaten varsa
  çakışmayacak şekilde atlanır ve markdownify'ın kaçışlarından etkilenmemesi için markdown'dan **sonra**
  gerçek metne çevrilir.

## OMML destek tablosu (lineerleştirme yaklaşık, LaTeX benzeri düz metin)

| OMML | Çıktı örneği | Not |
|---|---|---|
| `m:r` / `m:t` | `x+1` | düz metin; `m:rPr`, `m:ctrlPr`, `*Pr` özellikleri atlanır |
| `m:f` | `a/b`, karmaşıkta `(a+b)/(c-d)` | pay ve payda yalnız `[A-Za-z0-9.]+` ise parantezsiz |
| `m:sSup` | `x^(2)`, `(a+b)^(2)` | çok parçalı taban parantezlenir |
| `m:sSub` | `x_(i)` | |
| `m:sSubSup` | `x_(i)^(n)` | `m:sPre` → `_(alt)^(üst)taban` |
| `m:rad` | `√(x+1)`, `³√(x)`, `ⁿ√(x)` | derece `m:deg` yoksa/boşsa kök işareti; derece `⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ` ile üst yazılır, çevrilemezse `(derece)√(…)` |
| `m:nary` | `∑_(i=1)^(n) x_(i)`, `∫_(0)^(1) f(x)dx` | `m:chr` varsayılan `∫`; `subHide`/`supHide` dikkate alınır |
| `m:d` | `(a, b)`, `[x, y]` | `begChr`/`endChr`/`sepChr` (varsayılan `(`, `)`, `|`→`, `) |
| `m:m` | `[a, b; c, d]` | matris satırları `;`, hücreler `, ` |
| `m:func` | `sin(x)`, `lim_(x→0) f(x)` | `lim`/`max`/`min`/`det` veya `…_)` ile biten adlar boşlukla |
| `m:limLow` / `m:limUpp` | `lim_(x→0)`, `x^(2)` | |
| `m:acc` | `hat(x)`, `vec(x)`, `bar(x)`, `dot(x)`, `tilde(x)` … | bilinmeyen aksan: `acc[<karakter>](x)` |
| `m:bar` | `bar(x)` | üst/alt çizgi ayrımı yapılmaz |
| `m:eqArr` | `a ; b` | satırlar ` ; ` ile |
| `m:groupChr` | `⏟(x)` | |
| `m:box` / `m:borderBox` | `box(x)` / `borderBox(x)` | |
| `m:phant` | (boş) | görünmez yer tutucu |
| `m:oMathPara` | `[Denklem: x=1, y=2]` | birden çok `oMath` `, ` ile |
| bilinmeyen `m:*` | çocukların metni sırayla | çökmez |

Boş lineerleşen denklem `[Denklem]` olarak yazılır. Denklemler gövde paragrafları, tablo hücreleri,
dipnotlar (`word/footnotes.xml`) ve sonnotlarda (`word/endnotes.xml`) yakalanır; üstbilgi/altbilgi,
yorum ve metin kutusu içindeki denklemler bu turda lineerleştirilmez.

## İzlenen değişiklikler

| OOXML | md'de |
|---|---|
| `w:ins` (izlenen ekleme) | metin normal gelir (mammoth zaten işler; stdlib `w:t` okur) |
| `w:del` (izlenen silme, `w:delText`) | `[silindi: <metin>]` (paragraf/tablo hücresi/dipnot; B ve A yolu) |
| `w:del` boş metinliyse | `[silindi]` |
| `w:pPr/w:rPr/w:del`, `w:rPr/w:del` | işlenmez (paragraf işareti silmesi; yanlış `[silindi]` üretmez) |
| `w:moveFrom` / `w:moveTo` | bu turda özel işaretleme yok (mammoth davranışı geçerli) |

## Gömülü görsel kuralı (ortak kural — `ofis_donustur.GorselKutu` ile aynı biçim)

- Görsel dosyası: `<space>/sources/figures/<slug>/gorselK.<uzanti>` (`gorsel1`, `gorsel2`, … belge sırası;
  uzantı `word/media/imageN.*` dosyasından ya da PIL'in algıladığı biçimden; bilinmeyen biçim `.bin`).
  Kaynak zip'teki `word/media/...` yolu değişmez, `sources/raw`'a dokunulmaz.
- Markdown'da base64 / `data:image` **yoktur**; sade metin yazılır:
  - tasvir varsa: `**Görsel gorselK:** <varsa alt metin> (<W>x<H>) — <tasvir>`
  - tasvir yoksa: `**Görsel gorselK:** <varsa alt metin> (<W>x<H>) — [görsel: gorselK (<W>x<H>)]`
  - alt metin `wp:docPr/@descr` (yoksa `@title`) değeridir; boyut `wp:extent` EMU'dan px'e (9525 EMU = 1 px)
    çevrilir, yoksa PIL boyutudur (VML `style` genişlik/yüksekliği de okunur).
- Tasvir: `gorsel_donustur.aciklama_uret(Path)` — lazy import, try/except; yalnız şu koşulların hepsi
  doğruysa çağrılır: PIL görseli açabiliyor (raster), her iki kenar ≥ 64 px, uzantı `gorsel_donustur.DESTEKLENEN`
  içinde, `KOVAN_GOMULU_GORSEL_TASVIR` kapalı değil, dosya başına üretilen tasvir < `KOVAN_GOMULU_GORSEL_MAX`.
  Açıklama metni tek satıra sıkıştırılır (`\s+` → boşluk). API/istisna hatasında veya boş yanıtta tasvir yok
  sayılır, dosya yine kaydedilir ve yer tutucu satır yazılır.

| Ortam değişkeni | Varsayılan | Etki |
|---|---|---|
| `KOVAN_GOMULU_GORSEL_TASVIR` | açık | `0`/`false`/`off`/`no`/`hayir`/`kapali` → görsel tasviri üretilmez (API çağrılmaz); dosya + yer tutucu kalır |
| `KOVAN_GOMULU_GORSEL_MAX` | `40` | dosya başına en fazla tasvir sayısı (geçersiz değerde 40; `0` → tasvir yok) |

Testlerde `gorsel_donustur.aciklama_uret` **mock**'lanır; gerçek API çağrısı yapılmaz.

## Tablo başlığı

mammoth HTML'i `<th>` üretmediğinden markdownify tabloyu `|  |  |` + `| --- | --- |` + veri satırları
biçiminde yazar. `tablolari_duzelt` boş başlık satırını ilk veri satırıyla değiştirir, ayıracı başlıkla aynı
sütun sayısında yeniden kurar ve hücre içindeki kaçışsız `|` işaretini `\|` yapar (yalnız B/yedek yolu;
A yolu eski `a | b` düz satır biçimini korur). Dolu başlıklı tablolar değişmez; yalnız boş başlık + ayıraçtan
oluşan tablo düşürülür.

## `metin_donustur` entegrasyonu ve blok kuralı

- `isle()` `.docx` için: `docx_donustur.donustur(src, space=space, slug=slug)` → `metin` + `engine` +
  `gorseller` sayısı. Modül yoksa `ofis_donustur.docx_zengin` (varsa) ya da yerel `docx_metin`.
- `sayfala()` / `md_kur()` / `bloklara_bol()`: form-feed (`\f`) sayfaları korunur; her sayfa > **2400** kar
  ise **paragraf → satır → cümle → kelime → karakter** sınırından ≤ 2400'lük parçalara bölünür, parçalar
  `\n\n` ile paketlenir ve her parça ayrı, tekil artan `<!-- s.N -->` bloğu olur (sayfa no = blok sırası;
  `\f` sayfaları sırayla bloklara yayılır). ≤ 2400 kar metin eskisi gibi tek bloktur. İçerik kaybı yoktur
  (yalnız bölme sınırlarındaki boşluklar normalize edilir). `_meta.json`'a `sayfa` = blok sayısı eklenir
  (txt/md/genel metin/docx).
- `GENEL_METIN_UZANTILARI` `repo_donustur.METIN_UZANTILAR` ile senkron: `.css .scss .less .plist .pyw
  .markdown .text .cls .asciidoc` eklendi (standalone'da artık `kind:"text"`, `binary` katalog değil).
- Medya uzantıları (`MEDYA_UZANTILARI`: ses 11 + video 12 = 23; `.ts` **yok** — TypeScript metindir)
  `BASKA_HAT_UZANTILARI`'na eklendi: `metin_donustur.isle` onlara katalog yazmaz (medya hattı işler);
  `intake_dogrula` boyut > 0 ise `(True, "")` döner (0 bayt yine reddedilir).

## Sınırlar

- **SmartArt / grafik (`c:chart`) / OLE nesneleri** çıkarılmaz (mammoth da çıkarmaz); metin kutuları korunur.
- **OMML lineerleştirme yaklaşıktır**: görsel dizgi (kesir çizgisi, kök üstü çizgisi, matris parantezleri)
  düz metne dönüşür; çok katmanlı/nadir yapılar genel biçimle (`acc[…]`, `groupChr`, `eqArr`) gösterilir.
  LaTeX çıktısı değildir; arama/soru-cevap için okunur düz metindir.
- A yolu üstbilgi/altbilgi/dipnot/yorum içermez (eski `test_ofis` sözleşmesi); bunlar yalnız B/yedek yolda
  eklenir. A yolu tabloları eski `a | b` satır biçiminde yazar (pipe tablo başlığı düzeltmesi B yolu içindir).
- `python-docx+xml` yedeği denklem/silme/görsel etiketi üretmez (mammoth yoksa ve python-docx varsa).
- Üstbilgi/altbilgi/yorum/metin kutusu içindeki OMML denklemleri ve görseller bu turda işlenmez.
- Zip bombası / makro / şifreli dosya denetimi `metin_donustur.intake_dogrula` / `ofis_donustur.zip_denetle`
  tarafındadır; `donustur` doğrudan çağrılırsa yalnız zip/XML geçerliliğini kontrol eder.

## Eski `.doc` (OLE) → `.docx`: `ms-office-com` köprüsü (9. tur C4)

`metin_donustur.isle()` `.doc` için (docx dalının yanında): `ms_office_com.komut_acik()` ise
`ms_office_com.cevir_gecici(src, ".docx", "word")` → geçici `.docx` bu modülün `donustur(tmp_docx, space=space, slug=slug)`
çağrısına verilir (mammoth+python-docx / python-docx+xml / stdlib; modül yoksa `ofis_donustur.docx_zengin` /
`metin_donustur.docx_metin`). Gövde docx ile aynı `sayfala`/`md_kur`/`_redakte_uygula` yolundan geçer; `_meta.json`:
`{"kind":"docx","redacted":N,"ext":".doc","engine":"…","gorseller":N,"sayfa":N,"kaynak_bicim":".doc","ceviri":"ms-office-com"}`.
COM kapalı / Office yok / `MsOfficeHata` ya da dönüşüm sonrası hata: eski davranış → ikili katalog (`kind:"binary"`,
`ext:".doc"`, ek `kaynak_bicim:".doc"`, `ceviri:"yok"`, hata varsa `ceviri_hata`). Geçici dizin her durumda silinir.
Ayrıntılar: `docs/ms_office_com.md`, `docs/ofis_donustur.md` §15.3. Gerçek COM testi: `tests/test_ms_office_com.py::GercekComTestleri::test_01_word_docx_to_doc_ve_doc_isle`; COM'suz fallback testleri: `tests/test_metin.py::EskiOfficeFallbackTestleri`.

## RTF (`metin_donustur._rtf_metin`) — M15

`.rtf` genel metin ailesindedir (`kind:"text"`, `_meta.json {"kind":"text","ext":".rtf","redacted":N,"sayfa":N}`);
stdlib çözücü `{\rtf` ile başlamayan içeriği ham metin olarak döndürür, sonuç boşsa `isle` hatası / intake reddi olur.

| Desteklenen | Davranış |
|---|---|
| `\par` `\line` `\sect` `\page` | satır sonu (`\n`); tablo hücresi içinde boşluk (`\intbl` satır sonu üretmez) |
| `\tab` | sekme (`\t`); tablo hücresinde boşluk |
| `\'xx` / `\uN` (+ `\uc` fallback atlama) | `\ansicpg` kodlaması (varsayılan cp1254) / Unicode karakter |
| `\\` `\{` `\}` `\~` `\-` `\_`, `\bin` | kaçışlar, bölünmez boşluk, ikili atlama (eski davranış aynen) |
| `\b` / `\b0` | `**kalın**` |
| `\i` / `\i0` | `*italik*` |
| `\ul` (ve `\uld \uldb \ulw …`) / `\ulnone` / `\ul0` | `<u>…</u>` (isteğe bağlı destek) |
| Kalın + italik birlikte | `***metin***`; üçü birlikte `<u>***metin***</u>` |
| `\plain`, `\pard` | vurguyu sıfırlar (grup içindeyse `}` çıkışında grup öncesi vurgu geri gelir) |
| `\trowd` / `\intbl` … `\cell` … `\row` | Markdown pipe tablo (aşağıda) |
| Atlanan hedefler (`_RTF_ATLA`) | `fonttbl colortbl stylesheet info pict objdata header*/footer* fldinst listtable …` ve `\*` grupları: çıktı yok; skip sırasında vurgu değişimleri yok sayılır |

**Vurgu kuralları:** durum **grup kapsamlıdır** — `{` yığına `(skip, uc, vurgu)` ekler, `}` geri yükler;
`\b0`/`\i0` gelmeden grup kapanırsa kapanış markörü `}` anında salınır (`{\b x} y` → `**x** y`).
Markörler vurgulu aralığın ilk/son boş-olmayan karakterine yapışır, çevredeki boşluklar markörün dışında
kalır (`\b Kalin\b0  ve` → `**Kalin** ve`); yalnız boşluktan oluşan vurgulu aralık markörsüz yazılır.
Aynı tür ardışık vurgulu parçalar (arada gerçek boşluk yoksa) tek aralıkta birleşir (`{\b a}{\b b}` →
`**ab**`); arada boşluk varsa ayrı kalır (`**a** **b**`). İç içe farklı türler yuvalanır
(`\b Kalin \i italic\i0  devam\b0` → `**Kalin *italic* devam**`). `\par`/tablo sınırı açık vurguyu kapatır
(çok satırlı kalın `**a**\n**b**`).

**Tablo biçimi:** `\trowd` (veya `\intbl`) satırı başlatır, `\cellxN` vb. satır tanımları yok sayılır;
`\cell` hücreyi bitirir, `\row` satırı kapatır. Hücre metni: iç `\par`/`\line`/`\tab` → boşluk, çoklu
boşluk tek, baş/son boşluk kırpılır, `|` → `\|`; hücre içi vurgu da üretilir (`**Kalin**`). Toplanan ardışık
satırlar tek tablo bloğu olarak basılır: **ilk satır başlık**, altına hücre sayısı kadar `| --- | … |` ayracı,
sonra veri satırları; satırlar en geniş satırın sütun sayısına `""` ile eşitlenir. Bozuk RTF'te `\row`
gelmeden yeni `\cell`/`\trowd` gelirse mevcut hücre/satır kapatılır, yine hücre/satır sayılır; `\cell`
gelmeden `\row` gelirse açık hücre metni son hücre olur. Tablo bloğu, tablo dışı `\pard`, tablo dışı
metin/`\par` ya da belge sonunda `\n\n` ile ayrılarak basılır; sonra normal paragraf akışı sürer.
`\pard\intbl` (satır içi hücre paragrafı) tabloyu kapatmaz; `\pard` ardından `\intbl`/`\trowd` gelmiyorsa
kapatır.

**Sınırlar:** renk (`\cf`), font/`\fs` boyutu, hizalama (`\qc \qr \ql \qj`), girinti/boşluk, birleşik
hücreler (`\clmgf`/`\clmrg` span), iç içe tablolar (`\nestcell`/`\nestrow` düz metin olur), resim/nesne
(`\pict`, `\object` atlanır), üstbilgi/altbilgi/dipnot (`\header*`/`\footer*`/`\footnote` atlanır), köprü
alanları (`\fldinst` atlanır, görünen alan metni kalır), `\v` gizli metin, `\moveFrom`/`\moveTo` izlenen
değişiklikleri desteklenmez. Vurgu Markdown işaretlemesidir (görsel RTF dizgisi değil); `\par` sınırında
açık vurgu satır başına kapanır.

## Testler

`tests/test_docx.py` (20 test): OMML lineerleştirici birim testleri (üs/alt/kesir/kök/nary/parantez/matris/
fonksiyon/limit/aksan/bar/`oMathPara`/boş), kapsamlı sentetik docx ile B yolu (denklem gövde+dipnot, izlenen
silme/ekleme, görsel etiketi, tablo başlığı, üstbilgi/altbilgi/yorum, `_meta` sayaçları), A yolu stdlib (aynı
OMML/silme/görsel, üstbilgi/dipnot eklenmez), görsel kaydetme + tasvir mock + env'ler (kapalı/hata/<64 px/max),
AlternateContent tek görsel + metin kutusu, tablo düzeltme birim testleri, python-docx/stdlib yedek motorlar,
bozuk dosya `ValueError`, `metin_donustur.isle` entegrasyonu (`engine`/`gorseller`/`sayfa`, figures dosyası,
resume, bozuk dosya izolasyonu, >2400 kar docx bloklama).
`tests/test_metin.py`: blok ≤2400 testleri (7.000 kar tek satır → ≥3 blok, 60.690 kar → ~26 blok, kısa metin
tek blok, `\f` 3 sayfa, cümle/kelime sınırı, JSON), yeni genel uzantılar, medya atlama/intake testleri;
`RtfYapiTestleri` (7 test): kalın/italik/kalın+italik/altı çizili + boşluk kırpma, grup kapsamı/`\plain`/`\pard`/
skip, ardışık vurgu birleşme-ayrılma, gerçek örnek, 2×2 Türkçe kaçışlı (`\'xx`, `\uN`) + `|` kaçışı + satır
eşitleme, hücre içi vurgu/`\par`/`\tab`/bozuk RTF, `isle` ile cleaned md + `kind:"text"` + intake.

Kosu (runtime kökünden): `python -m unittest tests.test_docx tests.test_metin -v`

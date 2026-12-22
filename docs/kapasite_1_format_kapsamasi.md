# KOVAN Kapasite Analizi — 1/5: Format ve Kaynak Kapsaması

**Tarih:** 2026-12-22 (öğleden sonra) · **Ajan:** 1/5 · **Tür:** salt okunur analiz + geçici (temp) mini petek deneyleri
**Repo:** `C:\Users\108097\Desktop\KOVAN_2.0TEST\knowledge_space\runtime` · git HEAD `9bb9144` (çalışma ağacı bu rapor dışında temiz)
**Space (salt okunur):** `D:\kovan\spaces\aero-control` · **Python:** `D:/kovan/.venv/Scripts/python.exe` (3.11.18)
**Deney artıkları (temp):** `C:\Users\108097\AppData\Local\Temp\ivmex\k5_1\` (`ornekler\`, `spaces\k5-test\`, `*.py` kanıt scriptleri)

**Kullanıcı sorusu:** "KOVAN sistemi şu an her çeşit kodu, repoyu, dosyayı, Excel'i, PowerPoint'i her zerresine kadar işleyip uzayını genişletebiliyor mu? Tüm eksiklerini, hatalarını, açıklarını bulsunlar."

**Kısa hüküm:** Hayır. Uçtan uca hattan geçen **yalnız 4 uzantı** vardır: `.pdf`, `.txt`, `.md`, `.docx` (`scripts/kovan_grind.py:42`). Diğer her şey (Excel, PowerPoint, kod, JSON/YAML, HTML, CSV, EPUB, resim, arşiv, e-posta, ses/video, CAD) inbox'tan `inbox/_desteklenmeyen/` klasörüne taşınır ve **bir daha okunmaz**; inbox'a konan **klasör/repo ise sessizce yok sayılır** (log satırı bile yok). Desteklenen 4 türde de işlenen yalnız **metindir**: görsel/şekil, tablo-dışı yapı, üstbilgi/dipnot/yorum, formül, slayt notu yoktur. Kurulu `markitdown 0.1.10` bu makinede **import edilemiyor** (onnxruntime 1.32.0 access violation); magika stub'ıyla bile docx/xlsx/pptx bağımlılıkları eksik olduğu için hata veriyor.

---

## 0. Anlık gerçek space fotoğrafı (salt okunur ölçüm, 2026-12-22 ~13:00)

| Ölçüm | Değer | Kaynak |
|---|---|---|
| `sources/raw` üst düzey | **87 dosya, hepsi `.pdf`** (769,0 MB); `.txt/.md/.docx` **0** | `gercek_space_oku.py` |
| `sources/raw/rejected/drm` | 22 PDF | " |
| `inbox` üst düzey / `_desteklenmeyen` / `_kopyalar` | boş / yok / yok | " |
| `cleaned/<slug>/<slug>.md` | **72/72** klasörde var; 72/72'sinde `<!-- s.N -->` sayfa işareti var; boş md 0 | `gercek_space_oku3.py` |
| `cleaned`'da raw PDF'i olmayan (md-kökenli) 3 eser | `category-theory-for-the-sciences` (609 işaret), `countering-unmanned-aircraft-systems` (644), `linear-system-theory-rugh` (596) | " |
| raw'da PDF olup `cleaned`'da karşılığı olmayan | **18 PDF** (11:35–11:43 intake, convert bekliyor) → 87 − 18 = 69 PDF-kökenli + 3 md-kökenli = 72 | `gercek_space_oku2.py` |
| `cleaned` altındaki görsel dosya | 54 jpeg (naval 29 + introduction-to-uav-systems 25); md'de `![` görsel referansı 5 kitapta (en çok 25) | `gercek_space_oku.py`, `ek_kanit.py` |
| Marker/OCR kökenli kitap (`_meta.json` + LaTeX `$$`/`\frac` olan) | **4 kitap**: naval (`$$` 456, `\frac` 288, tablo satırı 900), fiber-reinforced-composites-mallick (686/445), introduction-to-uav-systems (168/115), optimal-estimation-frank-lewis (1548/657); 2'sinde ayrıca `_page_*.jpeg` var. Kalan: 65 PDF-kökenli native + 3 md-kökenli | `latex_envanter.py` |
| Naval yeni OCR md | 944.377 B / 936.562 kr / **420 işaret**; `_page_` 0, `<img` 0, `![` 0; mtime 2026-12-22 12:19:19 | " |
| Naval vektörü (eski) | `.npy` 86.144 B, **21 chunk**, mtime **2026-12-21 15:17**; meta ilk satırı hâlâ `![](_page_0_Picture_112.jpeg)` içeriyor → yeni md ile **uyumsuz** | `gercek_space_oku2.py` |
| `marker_run.csv` (tarihsel, 114 veri satırı) | native-ok 91 · marker-ok 5 · timeout 1 · `cikti-yok rc=1` 17 (DRM'li PDF'ler) | `ek_kanit2.py` |
| `manifest.json` | 72 kitap; `has_raw_pdf=false` olan **3** kitap (md-kökenli 3 eser) | `ek_kanit.py` |
| `grind_status.json` | tur 5, son aşamalar `intake` (alinan=18), `verify` (tamam), `status`; counts: raw_pdf 87, raw_docs 87, cleaned_md 72, chunks 23.616, entities 116.171, cards 113.588 | `gercek_space_oku.py` |

> Bağlam notu: "90 eser" = 87 raw PDF + 72 cleaned içindeki 3 md-kökenli eser (bunların raw kaynağı `sources/raw`'da yok). 18 yeni PDF convert bekliyor; naval md yeni OCR ama vektör/graf 21 chunk'lık eski hâlâ.

---

## 1. Şu an ne yapabiliyor? — kod kanıtlı uçtan uca format haritası

```
inbox (yalnız üst düzey dosyalar)
  └─ intake (kovan_grind.py): .pdf/.txt/.md/.docx; ön kontrol; sha256 dedupe; taşı
       sources/raw/<ad>.<uzantı>
         ├─ verify  : korpus_zemin.py   — YALNIZ *.pdf (açılabilirlik → rejected/drm)
         ├─ convert : marker_runner.py  — YALNIZ *.pdf (native pypdf ≥600 kar/sf | marker_single OCR)
         │            metin_donustur.py — YALNIZ .txt/.md/.docx
         │            → cleaned/<slug>/<slug>.md  (tek ortak arayüz: "# slug" + "<!-- s.N -->")
         ├─ vector  : build_vector_index.py — cleaned/<slug>/<slug>.md olan her klasör
         ├─ graph   : batch_extract.py      — cleaned/**/*.md (4000 kr + 200 overlap; tam metin)
         ├─ norm/cards : graf_norm.py / build_fact_cards.py — graf → kart
         └─ pack    : space_pack.py — has_raw_pdf YALNIZ sources/raw/<slug>.pdf
```

### 1.1 Intake (`scripts/kovan_grind.py`)

| Kural | Kanıt (satır) | Not / açık |
|---|---|---|
| Kabul edilen uzantılar: `(".pdf", ".txt", ".md", ".docx")` | `kovan_grind.py:42` | Başka hiçbir tür yok. Uzantı `.lower()` ile karşılaştırılır (`:588`). |
| Yalnız **üst düzey dosyalar** taranır (`p.is_file()`) | `:418-424`, `:565` | **Alt klasörler (repo/dizin) hiç görülmez**; ne `_desteklenmeyen`'e taşınır ne loglanır. `inbox_pending` de saymaz → sessiz kayıp (bkz. §2.3). |
| Uzantı listede değilse → `inbox/_desteklenmeyen/<ad>` + tek log satırı | `:589-594` | Geri dönüş yok; raporda/status'ta sayılmaz, `_desteklenmeyen`'i okuyan hiçbir script yok. |
| 0 byte → `sources/raw/rejected/on_kontrol/` ("RED bos dosya (0 byte)") | `:601-603` | — |
| `.pdf`: ilk 1024 byte'ta `%PDF-` yok → RED | `:605-610` | Sadece başlık imzası; kırık/DRM'li PDF `verify`'te `rejected/drm`'e gider (`korpus_zemin.py:49-55`). |
| `.docx`: `PK` + `word/document.xml` var mı → yoksa RED | `:537-554`, `:611-615` | `_docx_imzasi_gecerli`: zip imzası + document.xml varlığı. |
| `.txt/.md`: `data.strip()` boşsa RED ("yalniz bosluk") | `:616-623` | **İçerik/MIME kontrolü yok**: PNG/zip baytları `.txt`/`.md` adıyla gelirse kabul edilir (kanıt §2.4). Kodlama kontrolü de yok (UTF-16 sessizce bozulur). |
| sha256 dedupe: `sources/raw` üst düzeyindeki tüm dosyalara karşı | `:625-641` | Kopya → `inbox/_kopyalar/<ad>`. Aynı ad farklı içerik → `ad_2.<uzantı>`. |
| Kabul → `shutil.move` ile `sources/raw/<ad>` | `:643-650` | Özet: `alinan= kopya= red= desteklenmeyen=` (`:655-656`). |

### 1.2 Convert — PDF (`scripts/marker_runner.py`)

| Adım | Kural | Kanıt |
|---|---|---|
| Kaynak seçimi | `sources/raw/*.pdf` (yalnız üst düzey) | `marker_runner.py:163` |
| Resume | `cleaned/<stem>/<stem>.md` var ve **>0 byte** ise VEYA `marker_run.csv`'de `ok` kaydı varsa **atla** | `:47-48`, `:64-75`, `:169-171` |
| Kalite ölçütü | `native_quality` = **ilk 15 sayfanın** ortalama karakter/sayfa | `:94-100` |
| Native eşik | `q >= 600` → pypdf (hata olursa pypdfium2) düz metin → `# stem` + her sayfa `<!-- s.i -->` | `:77-92`, `:142-149`, `:174-180` |
| OCR yolu | `q < 600` → `marker_single.exe <pdf> --output_dir <cleaned> --output_format markdown` (Surya OCR, GPU) | `:24-32`, `:202-217` |
| RAM koruması | `gerek = 1.5 + 0.018×sayfa` GB; `KOVAN_RAM_LIMIT_GB` (4) aşılırsa `limit-yetersiz`, boş RAM < gerek ise `ram-yetersiz` → **atlanır** (log'a yazılır) | `:124-136`, `:183-200` |
| marker_dilimli | `marker_dilimli.py` (dilimli OCR, 420/420 naval kanıtı) **hatta bağlı değil**; sadece elle çağrılır (`grep marker_dilimli` → yalnız kendisi + test) | `marker_dilimli.py:32-38`, `tests/test_marker_dilimli.py` |
| Hata | marker çıktısı yoksa `cikti-yok rc=…` / `timeout` loglanır; diğer PDF'ler sürer | `:209-221` |

**PDF format kaybı (native):** pypdf düz metin çıkarır: düzen/çok kolon, tablo yapısı, denklem (metne karışır), şekil/görsel, başlık hiyerarşisi, TOC, metadata yoktur; OCR yoktur. **Karışık PDF açığı:** eşik tüm belge için ilk 15 sayfa ortalamasıdır; ilk 15 sayfası metin olan ama sonradan taranmış sayfaları bulunan PDF "native" sayılır, o sayfalar **boş** kalır. Taranmış PDF'nin md'si 1 byte bile olsa `done()` "bitti" sayar → bir daha OCR denenmez (naval'de eski 57 KB md bu yüzden yeni araçla elle yenilendi: `docs/korpus_ogutme_2_2026-12-22.md:44`).

**PDF format kaybı (marker OCR, naval md ölçümü):** `extract_images=False` (`marker_dilimli.py:28-30`) → md'de **0 görsel referansı**; `naval_ocr.md:143`: 19 sayfa 0 kr (boş), 34 sayfa yalnız şekil başlığı (1–39 kr). Buna karşılık marker tablo ve LaTeX üretir: naval md'de 900 tablo satırı, 456 `$$`, 288 `\frac` (`latex_envanter.py`). Naval `_meta.json` (306 page_stats, 32 TOC) eski md'ye ait (yeni md 420 sayfa).

### 1.3 Convert — metin/md/docx (`scripts/metin_donustur.py`)

| Kaynak | Destek | Sınır | Kanıt |
|---|---|---|---|
| `sources/raw/*.txt`, `*.md` | UTF-8-sig → cp1254 → utf-8 replace | **UTF-16/BOM-LE yok** (sessizce `\x00`'lı bozuk metin); MIME kontrolü yok | `metin_donustur.py:38`, `:56-65` |
| Sayfa | yalnız `\f` (form-feed) → her dilim `<!-- s.N -->`; yoksa tek `<!-- s.1 -->` | `\f` dışında bölme yok; uzun tek-sayfa docx/txt/md **1 sayfa = 1 chunk** (bkz. §5) | `:68-76`, `:79-84` |
| `.docx` | `zipfile`+`xml.etree` ile **yalnız `word/document.xml` gövdesi**: `w:p` paragrafları (`w:t`, `w:tab`→`\t`, `w:br/w:cr`→`\n`), `w:tbl` satırları `hücre \| hücre`, `Heading1..6`/`Title` → `#`; `w:sdt` sarmalı açılır | **Üstbilgi/altbilgi, dipnot/sonnot, yorum, resim+alt metin, sayfa sonu (`w:br type=page`), izlenen değişiklikler, liste/numaralandırma, köprü, metin kutusu dışı çizim, denklem (OMML) yok**; her docx **tek sayfa**; `w:lastRenderedPageBreak` bakılmaz | `:91-183`; `docs/grinder.md:311-315` |
| Resume | `cleaned/<slug>/<slug>.md` var, >0 byte ve `mtime(md) >= mtime(kaynak)` → atla (`--redo` zorlar) | — | `:262-267` |
| Slug | küçük harf, TR→ASCII, alnum-dışı `-`; PDF slug'ları korunur; çakışmada `-2`, `-3` | — | `:47-53`, `:189-196` |
| Hata izolasyonu | bozuk dosya → stdout + `outputs/logs/metin_donustur.csv`; diğerleri sürer; rc 0 | — | `:281-284` |

### 1.4 Sonraki katmanların format varsayımları

| Katman | Format davranışı | Kanıt |
|---|---|---|
| `build_vector_index.py` | `cleaned/<slug>/<slug>.md` olan her klasör; `<slug>.npy`+`.meta.jsonl` varsa **atla** (kaynak md değişse bile). `chunk_book`: `<!-- s.N -->` yoksa paragraf bazlı ≤2400 kr böler; **varsa tek sayfayı asla bölmez** → uzun tek-sayfa docx/txt/md = 1 chunk. Embedding `max_seq_length=512`; meta'ya `text[:500]` | `build_vector_index.py:22-59`, `:67`, `:70-77`, `:90-94` |
| `batch_extract.py` | `cleaned/**/*.md` **tam metin** (4000 kr + 200 overlap) — docx/txt tek-sayfa olsa da graf tüm metni görür | `batch_extract.py:49-61` |
| `space_pack.py` | `has_raw_pdf = (raw/<slug>.pdf).exists()`; `sources` katmanı `sources/raw/*.pdf`; `raw_slugs` yalnız `*.pdf` → md-kökenli 3 kitapta `has_raw_pdf=false`, notta "ham PDF'i olmayan 3 kitap" | `space_pack.py:611-614`, `:639`, `:698-700`, `:821` |
| `space_explore.py` / `sistem_durumu.py` | "ham" sayımı yalnız `sources/raw/*.pdf` | `space_explore.py:303,327,879-881`; `sistem_durumu.py:17-18` |
| Kaynak toplama | `pdf_bul_ve_indir.py`: `sources/kitap_listesi.csv` → web araması → **yalnız PDF** indirir (`%PDF` magic, sayfa oranı ≥0.55) | `pdf_bul_ve_indir.py:1-12,31-32` |

---

## 2. Deneysel kanıt — temp mini petek (`spaces\k5-test`, 22 sentetik dosya)

Kurulum: `yeni_petek.py k5-test --kok ...\k5_1\spaces` → `...\k5_1\ornekler\*` (22 dosya) `inbox`'a kopyalandı; `KOVAN_SPACE=<mini>`.
Komut 1: `kovan_grind.py --space <mini> --inbox <mini>\inbox --once --stages intake,status` → rc 0.
Komut 2: `kovan_grind.py --space <mini> --inbox <mini>\inbox --once --stages intake,verify,convert,status` → rc 0 (GPU/model yok; GPU işi tetiklenmedi).

### 2.1 Intake sonucu (tur 1) — log özeti

```
intake: 22 dosya bulundu
intake: OK | sure=0.642s rc=0 | alinan=4 kopya=1 red=3 desteklenmeyen=14
```

| # | Girdi dosya | Tür | Intake sonucu | Nereye | Convert sonucu (tur 2) |
|---:|---|---|---|---|---|
| 1 | `gecerli.pdf` (fitz, 1 s., 1304 kar/sf) | PDF | **alındı** | `sources/raw/gecerli.pdf` | `cleaned/gecerli/gecerli.md` — `native-ok (kare/sayfa 1304)` (`marker_run.csv`) |
| 2 | `kopya_txt.txt` (form-feed'li 2 sayfa) | TXT | **alındı** | `sources/raw/kopya_txt.txt` | `cleaned/kopya-txt/kopya-txt.md` — 2 sayfa (`<!-- s.1 -->`, `<!-- s.2 -->`) |
| 3 | `ornek.docx` (zengin sentetik) | DOCX | **alındı** | `sources/raw/ornek.docx` | `cleaned/ornek/ornek.md` — 1 sayfa, başlık `# Giris`, tablo `Parametre \| Deger` / `Itki \| 12 N` |
| 4 | `ornek.md` | MD | **alındı** | `sources/raw/ornek.md` | `cleaned/ornek-2/ornek-2.md` (slug çakışması → `-2`), 1 sayfa |
| 5 | `ornek.txt` (kopya_txt.txt ile aynı sha256) | TXT | kopya (`_kopyalar/ornek.txt`) | `inbox/_kopyalar/ornek.txt` | — |
| 6 | `bos.txt` (0 byte) | TXT | red: "bos dosya (0 byte)" | `sources/raw/rejected/on_kontrol/bos.txt` | — |
| 7 | `bosluk.md` (yalnız boşluk) | MD | red: "bos dosya (yalniz bosluk)" | `.../on_kontrol/bosluk.md` | — |
| 8 | `sahte.pdf` (`%PDF-` yok) | PDF | red: "PDF imzasi yok" | `.../on_kontrol/sahte.pdf` | — |
| 9 | `ornek.xlsx` | XLSX | **desteklenmeyen** | `inbox/_desteklenmeyen/ornek.xlsx` | — |
| 10 | `ornek.pptx` | PPTX | **desteklenmeyen** | `inbox/_desteklenmeyen/ornek.pptx` | — |
| 11 | `ornek.py` | PY | **desteklenmeyen** | `inbox/_desteklenmeyen/ornek.py` | — |
| 12 | `ornek.json` | JSON | **desteklenmeyen** | `inbox/_desteklenmeyen/ornek.json` | — |
| 13 | `ornek.csv` | CSV | **desteklenmeyen** | `inbox/_desteklenmeyen/ornek.csv` | — |
| 14 | `ornek.html` | HTML | **desteklenmeyen** | `inbox/_desteklenmeyen/ornek.html` | — |
| 15 | `ornek.yaml` | YAML | **desteklenmeyen** | `inbox/_desteklenmeyen/ornek.yaml` | — |
| 16 | `ornek.js` | JS | **desteklenmeyen** | `inbox/_desteklenmeyen/ornek.js` | — |
| 17 | `ornek.c` | C | **desteklenmeyen** | `inbox/_desteklenmeyen/ornek.c` | — |
| 18 | `ornek.tex` | TeX | **desteklenmeyen** | `inbox/_desteklenmeyen/ornek.tex` | — |
| 19 | `ornek.rtf` | RTF | **desteklenmeyen** | `inbox/_desteklenmeyen/ornek.rtf` | — |
| 20 | `ornek.epub` (minimal) | EPUB | **desteklenmeyen** | `inbox/_desteklenmeyen/ornek.epub` | — |
| 21 | `ornek.zip` | ZIP | **desteklenmeyen** | `inbox/_desteklenmeyen/ornek.zip` | — |
| 22 | `resim.png` (PIL 1×1) | PNG | **desteklenmeyen** | `inbox/_desteklenmeyen/resim.png` | — |

Tur 2: `intake: inbox bos` · `verify`: `okunabilir: 1 | sayfa: 1`, `DRM/corrupt -> rejected: 0` · `convert: OK | sure=1.112s | tamam` (`marker_runner` 0.221 s + `metin_donustur` 0.616 s) · `metin_donustur: 3 kaynak (.txt/.md/.docx)` → `islenen=3 atlanan=0 hatali=0` · `grind_status.counts = {raw_pdf: 1, raw_docs: 4, cleaned_md: 4, chunks: 0, entities: 0, cards: 0}`.
Yani **xlsx/pptx dâhil 14 tür hattan geçmedi**; `cleaned`'a yalnız 4 eser (PDF+TXT+DOCX+MD) döndü.

### 2.2 DOCX "her zerresine kadar" kaybı — aynı deneyin ölçümü

`ornek.docx` içine gömülen işaretler ve `cleaned/ornek/ornek.md` içindeki varlığı:

| docx parçası | `document.xml` konumu | cleaned md'de var mı? |
|---|---|---|
| Gövde paragrafı + Heading1 + tablo | `w:body` | **EVET** (`# Giris`, paragraf, `Parametre \| Deger`) |
| Üstbilgi `USTBILGI-GIZLI-BASLIK` | `word/header1.xml` (`w:headerReference`) | **HAYIR** |
| Altbilgi `ALTBILGI-SAYFA-NUMARASI` | `word/footer1.xml` | **HAYIR** |
| Dipnot `DIPNOT-ONEMLI-ACIKLAMA` | `word/footnotes.xml` (`w:footnoteReference`) | **HAYIR** |
| Yorum `YORUM-GOZDEN-GECIRME` | `word/comments.xml` (`w:commentReference`) | **HAYIR** |
| Resim + alt metin `KANAT_PROFILI_CIZIMI_ACIKLAMASI` | `w:drawing/wp:docPr descr` + `word/media/image1.png` | **HAYIR** |
| Sayfa sonu (`w:br w:type="page"`) | `w:p/w:r/w:br` | **HAYIR** → 2 paragraf tek `<!-- s.1 -->` (`kodlama_dene.py`: `sayfa-sonu: isaret=1`) |

### 2.3 Dizin / repo testi (tur 3)

`inbox/repo/src/main.py`, `inbox/repo/README.md`, `inbox/bos_klasor/` eklendi → `kovan_grind --stages intake,status`:
`intake: inbox bos | OK | sure=0.009s | bos`. Klasörler `inbox`'ta dokunulmadan kaldı; **hiçbir log/uyarı yok** (`kovan_grind.py:418-424` yalnız `is_file()`).

### 2.4 TXT/MD ön kontrol + kodlama testleri (`bin_txt_dene.py`, `kodlama_dene.py`)

| Girdi | Sonuç |
|---|---|
| `resim_gibi.txt` (PNG baytları) ve `zip_gibi.md` (zip baytları) | **intake alındı** (alinan=2, red=0) → `cleaned/resim-gibi.md` 279 kr mojibake (`# resim-gibi` + `PNG…IHDR…IDAT…`, ikili verideki `\x0c` yüzünden 3 sahte sayfa), `zip-gibi.md` 274 kr mojibake |
| `utf16.txt` (UTF-16LE BOM'lu) | `cleaned/utf16.md`: `ÿşK\x00O\x00V\x00A\x00N\x00…` — **sessiz bozulma** (hata/uyarı yok) |
| `utf8bom.txt` (UTF-8 BOM), `cp1254.txt` | doğru çözüldü (Türkçe karakterler korundu) |

---

## 3. Desteklenmeyen türler — bugün ne olur / önem / ne gerekir

Hepsi için **bugünkü davranış aynıdır**: `inbox/<ad>` → `inbox/_desteklenmeyen/<ad>` + `grind.log`'a tek satır `intake: desteklenmeyen format: <ad>`; içerik hiç okunmaz, `grind_status`/`manifest`/`space_explore`'da görünmez, hiçbir aşama yeniden denemez. (Yalnız uzantı bazlı; uzantısız dosya da aynı kaderi paylaşır.)

| Tür / uzantılar | Bugün ne olur | Önem | Ne gerekir (kısa) |
|---|---|---|---|
| **Excel**: `.xlsx .xlsm .xls .xlsb .ods` (tablo verisi `.csv .tsv`) | `_desteklenmeyen` | **Kritik** (kullanıcı açıkça soruyor) | `.xlsx`: stdlib `zipfile`+`xml.etree` (sharedStrings + sheet XML, `sheetData/row/c`, `<f>` formül, `<v>` değer; tüm sayfalar workbook.xml sırasıyla) **veya** `openpyxl`. `.xls`: `xlrd`. `.csv`: stdlib `csv` → Markdown tablo. Sayfa işareti: sayfa başına `<!-- s.SheetAdi -->` veya tek `s.1`. |
| **PowerPoint**: `.pptx .pptm .ppt .odp` | `_desteklenmeyen` | **Kritik** | `.pptx`: stdlib zip+XML (`ppt/presentation.xml` + rels sırası → `slideN.xml` içindeki `a:t`; `notesSlides` → konuşmacı notu; `a:tbl` tablo; `p:pic` alternatif metin) **veya** `python-pptx`. `.ppt`: LibreOffice/COM. Slayt başına `<!-- s.N -->`. |
| **Word varyantları**: `.doc .odt .rtf .dotx` | `_desteklenmeyen` | Orta | `.doc` eski ikili (antiword/LibreOffice); `.rtf` striprtf/LibreOffice; `.odt` zip+`content.xml` (stdlib). |
| **Kod dosyaları**: `.py .js .ts .tsx .jsx .c .cpp .cc .h .hpp .rs .go .java .kt .cs .rb .php .sh .ps1 .bat .sql .m .r .jl .swift .lua ...` + `Makefile/Dockerfile` (uzantısız) | `_desteklenmeyen` (uzantısızlar da) | **Kritik** ("her çeşit kod" sorusu) | Hızlı: içeriği düz metin gibi alıp `cleaned/<slug>/` + dil etiketi (`# slug`, `<!-- s.1 -->`, dosya başına 1 kitap) → vektör/graf hemen çalışır. Orta: sembol/import/çağrı çıkarımı (regex veya `tree-sitter`, kurulu değil). |
| **Yapılandırma/veri**: `.json .jsonl .yaml .yml .toml .xml .ini .cfg .properties .env*` | `_desteklenmeyen` | Orta | Düz metin kabulü (JSON/YAML için anahtar-yol başlıkları `## anahtar.yol` ile zenginleştirilebilir — stdlib `json`, `yaml` kurulu). |
| **Web**: `.html .htm .xhtml .css .svg` | `_desteklenmeyen` | Orta | HTML: `bs4` kurulu → başlık (`h1..h6`), paragraf, tablo (`<table>`→md), `<title>`, `<script>/<style>` at; linkler. SVG: XML metni + `text` düğümleri. |
| **E-kitap / belge**: `.epub .mobi .azw3 .fb2 .djvU .chm` | `_desteklenmeyen` | Orta (EPUB) / Düşük | EPUB: zip + `container.xml` + OPF spine + bs4 (markitdown'da hazır, §4). |
| **LaTeX / BibTeX**: `.tex .bib .sty .cls` | `_desteklenmeyen` | Orta (akademik kaynak) | Düz metin + `\section`→`#`, `\cite`/`\ref` koru; biblio `.bib` ayrıştır. |
| **Resim / şekil / diyagram / tarama**: `.png .jpg .jpeg .tif .tiff .bmp .webp .gif .heic` | `_desteklenmeyen` | **Kritik** (PDF içi şekiller de kayıp) | OCR (Surya/marker, tesseract yok) + görsel açıklama (VLM/LLM caption) + ayrı görsel vektör uzayı; grafik/şema için çok modlu model. |
| **Ses / video**: `.mp3 .wav .m4a .flac .mp4 .mkv .mov .webm` | `_desteklenmeyen` | Orta (büyük iş) | Transkripsiyon (whisper vb., kurulu değil; ffmpeg PATH'te var) → md; video kare örnekleme + OCR. |
| **Arşivler**: `.zip .tar .gz .tgz .bz2 .xz .7z .rar` | `_desteklenmeyen` | Orta | Zip: güvenli açma (boyut/dosya sayısı sınırı, zip-bomb, path traversal) + içindekileri aynı intake hattına besle (markitdown ZipConverter bunu yapıyor). 7z PATH'te yok (`C:\Program Files\7-Zip\7z.exe` var). |
| **Git repoları / dizinler** | **Sessizce yok sayılır** (ne log ne taşıma) | **Kritik** ("repoyu işleme" sorusu) | En az: intake'in klasör görünce log + `_desteklenmeyen/` uyarısı. Gerçek çözüm: repo tarayıcı (dosya ağacı, `.gitignore`, dil dağılımı, README/markdown'lar, `.git` log/commit/diff → ayrı "repo" eser türü), dosya başına kitap veya repo başına paket. |
| **E-posta**: `.eml .msg .mbox .pst` | `_desteklenmeyen` | Orta | `.eml`/`.mbox`: stdlib `email` → başlık/konu/gövde/ekler (ekler alt türlere). `.msg`: `olefile` (yok) / markitdown OutlookMsg. |
| **CAD / mühendislik / veri bilimi**: `.dxf .dwg .step .stp .stl .iges .mat .h5 .nc .parquet .feather .pkl` | `_desteklenmeyen` | Düşük–Orta (alan: aero-control) | `.dxf` metin; `.mat/.h5/.parquet`: pandas/pyarrow/h5py (kurulu değil) ile özet/şema çıkarımı; CAD ikili → ağır iş. |
| **Sunum/çizim**: `.drawio .vsdx .mm .xmind .pdf-form` | `_desteklenmeyen` | Düşük | drawio: deflate+XML (stdlib); vsdx: zip+XML; PDF form: pypdf alanları. |

**Önem gerekçesi (neden Kritik):** kullanıcının sorusu tam olarak "Excel, PowerPoint, kod, repo" diyor; bu 4'ü bugün **hiç** giremiyor. Ayrıca `_desteklenmeyen` sessiz bir çöplük: status'ta `inbox_pending=0` görünürken `_desteklenmeyen`'de 14 dosya durabilir; kullanıcı "işlendi mi?" diye baktığında hiçbir iz görmez.

---

## 4. `markitdown 0.1.10` fırsatı — ölçümlü değerlendirme

### 4.1 Kurulu durum (venv `D:\kovan\.venv`)

| Paket | Durum | Not |
|---|---|---|
| `markitdown==0.1.10` | **VAR** (ama `import` çöküyor) | Çekirdek bağımlılıklar: beautifulsoup4, certifi, charset-normalizer, defusedxml, **magika 1.0.3**, markdownify, requests |
| `magika==1.0.3` → `onnxruntime>=1.17.0` | **onnxruntime 1.32.0 VAR, import ÇÖKÜYOR** | `import onnxruntime` → **rc=-1073741819 / 3221225477 (0xC0000005 access violation)**, `onnxruntime/capi/_pybind_state.py:32` native modül yüklenirken (faulthandler). Teşhis: `onnxruntime-1.32.0.dist-info`; `D:\kovan\.venv\Lib\site-packages\onnxruntime` dosyaları yerinde (327 dosya). |
| `markitdown[docx]`: `mammoth`, `lxml` | mammoth **YOK**, lxml 6.2.1 var | DocxConverter `_docx_converter.py:17 import mammoth` |
| `markitdown[xlsx]`: `openpyxl`, `pandas` | openpyxl **YOK**, pandas 2.3.3 var | `_xlsx_converter.py:17-18`; `pandas.read_excel(ornek.xlsx)` → `ImportError: Missing optional dependency 'openpyxl'` |
| `markitdown[pptx]`: `python-pptx` | **YOK** | `_pptx_converter.py:21 import pptx` |
| `markitdown[pdf]`: `pdfminer.six`, `pdfplumber` | **VAR** (20260107 / 0.11.10) | PDF dönüştürücü çalışıyor |
| `markitdown[xls]`: `xlrd` / `[outlook]`: `olefile` | YOK / YOK | — |
| `markitdown.exe` (`D:\kovan\.venv\Scripts`) | VAR | Aynı import zinciri → o da çöker |
| `pip` modülü | **venv'de yok** (`No module named pip`) | `uv.EXE` PATH'te var (`C:\Users\...\astral-sh.uv_...\uv.EXE`); `ensurepip` var; `pipmaster*.exe` venv Scripts'te (pip değil) |

**Blokaj kanıtı (ayrı süreçler):**

```
rc=3221225477  import markitdown        (çıktı yok — access violation)
rc=3221225477  from markitdown import MarkItDown
rc=3221225477  import magika
rc=3221225477  import onnxruntime
```

Zincir: `markitdown/__init__.py` → `_markitdown.py:17 import magika` → `magika` → `onnxruntime` → native çökme.

### 4.2 `magika` stub'ı ile markitdown dönüştürücü tablosu

`sys.modules["magika"]`'ya `identify_stream → status="ok", label="unknown"` döndüren sahte modül kondu (magika yalnız dosya türü tahmini için; stub "bilinmiyor" deyince uzantı tabanlı tahmine düşüyor). `MarkItDown()` 18 converter kaydetti: Csv, Epub, OutlookMsg, Pdf, Ipynb, Image, Audio, Pptx, Xls, Xlsx, Docx, BingSerp, YouTube, Wikipedia, Rss, Html, Zip, PlainText.

| Dosya | markitdown sonucu (stub ile) | Çıktı / istisna (kısaltılmış) |
|---|---|---|
| `ornek.html` | **ÇALIŞIYOR** | `# Baslik\n\nParagraf **kalin** metin.\n\n\| A \| B \|\n\| --- \| --- \|\n\| 1 \| 2 \|` (script/style atıldı, tablo md) |
| `ornek.csv` | **ÇALIŞIYOR** | `\| ad \| deger \| birim \|\n\| --- \| --- \| --- \|\n\| motor \| 3 \| adet \|…` (md tablo) |
| `ornek.txt` / `ornek.md` | **ÇALIŞIYOR** | Düz metin aynen (form-feed korunur) |
| `gecerli.pdf` | **ÇALIŞIYOR** | Metin çıktı (pdfminer.six + pdfplumber kurulu olduğu için) |
| `resim.png` | "OK" ama **boş** | `text_content == ''` (llm_client/exiftool yok; OCR/görsel açıklama yok) |
| `ornek.json`, `ornek.py` | **ÇALIŞIYOR** (düz metin) | Yapı/AST analizi yok, sadece metin geçişi |
| `ornek.epub` | **ÇALIŞIYOR** | `**Title:** Ornek EPUB… # Bolum 1…` |
| `ornek.zip` | **ÇALIŞIYOR** | İçindeki dosyaları `## File: …` başlıklarıyla md'ye açar (ArchiveLimits ile) |
| `ornek.docx` | **HATA** | `FileConversionException: DocxConverter threw MissingDependencyException … include the optional dependency [docx] … pip install 'markitdown[docx]'` |
| `ornek.xlsx` | **HATA** | `… XlsxConverter threw MissingDependencyException … [xlsx] …` |
| `ornek.pptx` | **HATA** | `… PptxConverter threw MissingDependencyException … [pptx] …` |
| `ornek.yaml` | **HATA** | `UnsupportedFormatException: … No converter attempted a conversion` |
| `ornek.rtf` | **HATA** | `UnsupportedFormatException` (RTF dönüştürücüsü yok) |

**Yorum:** magika stub'ı olmasa markitdown bu makinede **hiç** kullanılamaz; stub ile bile kullanıcının sorduğu **Excel ve PowerPoint çalışmıyor**, docx için `mammoth` eksik. Çalışanlar (html/csv/epub/zip/pdf/metin) zaten küçük dönüştürücüler. Ayrıca markitdown çıktısı **sayfa işareti üretmez** (`<!-- s.N -->` yok) → KOVAN'a girecekse tek `<!-- s.1 -->` olarak sarılmalı veya sayfa-başına ayrı çağrı yapılmalı (PDF'te sayfa bilgisi kaybolur; zaten pypdf native hattı var).

### 4.3 Harici araçlar (PATH + bilinen yollar)

| Araç | Durum |
|---|---|
| `soffice` / LibreOffice | **YOK** (`PATH`'te yok; `C:\Program Files\LibreOffice\...` ve `Program Files (x86)` yok) |
| `pandoc`, `tesseract`, `pdftotext`, `antiword`, `catdoc`, `unoconv`, `gs`, `exiftool`, `7z` (PATH), `unzip` | YOK (`7z.exe` yalnız `C:\Program Files\7-Zip\7z.exe`'de var, PATH dışı) |
| `ffmpeg` | VAR (WinGet Gyan.FFmpeg 9.0.1) |
| `git`, `node`, `java`, `docker` | VAR |
| Microsoft Office Excel | `C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE` **var** (COM otomasyonu teorik olarak mümkün; ağır, Windows'a bağlı, önerilmez) |
| `uv` | PATH'te VAR (paket kurulumu `uv pip install ... --python D:/kovan/.venv/Scripts/python.exe` ile mümkün; `pip` yok) |

### 4.4 "KOVAN'a en hızlı çoklu-format ekleme yolu" önerisi

1. **Önce sıfır-bağımlılık stdlib genişletmesi (en hızlı, bugün çalışır):** `metin_donustur.py`'ye `.xlsx`, `.pptx`, `.html` (bs4 kurulu), `.csv`, `.epub` dönüştürücüleri ekle; `DESTEKLENEN` + `kovan_grind.SUPPORTED_EXTS` + intake ön kontrolleri (zip `PK` + `[Content_Types].xml`/`xl/workbook.xml` veya `ppt/presentation.xml`) güncelle. XLSX/PPTX zaten zip+XML; docx dönüştürücüsündeki `zipfile+ElementTree` deseni birebir kullanılabilir. Yeni paket, ağ, onnxruntime gerekmez; mevcut `cleaned/<slug>/<slug>.md` sözleşmesi ve `<!-- s.N -->` korunur (xlsx'te sayfa başına `<!-- s.Sheet -->`, pptx'te slayt başına).
2. **Paralel/ikinci motor olarak markitdown (isteğe bağlı):** önce ortam onarımı gerekir: (a) `uv pip install "onnxruntime==1.23.2"` (veya magika'nın desteklediği sağlam sürüm) ile 1.32.0 çökmesini gider **veya** `magika`yı opsiyonel yapan bir sarmalayıcı; (b) `uv pip install "markitdown[docx,xlsx,pptx]"` (mammoth, openpyxl, python-pptx, pandas zaten var) → docx/xlsx/pptx için hazır, olgun dönüştürücüler (konuşmacı notları, slayt resimleri, tablo, başlık). Yine de `<!-- s.N -->` sarmalayıcısı KOVAN tarafında yazılmalı.
3. **LibreOffice yolu (önerilmez):** kurulu değil, ~350 MB kurulum + headless dönüştürme; eski `.doc/.xls/.ppt/.odt` için ancak gerekirse.

---

## 5. "Her zerresine kadar" kayıp noktaları — format başına ve iş büyüklüğü

| Format | Şu an kayıp olan ("zerre" düzeyi) | Sınıf | En kısa çare |
|---|---|---|---|
| **PDF — native** (65/72 kitap) | Düzen/çift kolon, tablo yapısı, denklem (düz metne karışır; `$$`/`\frac` 0), şekil/diyagram, başlık hiyerarşisi, TOC, metadata; taranmış sayfalar (karışık PDF'te ilk 15 sayfa ortalaması ≥600 ise) | **Hızlı kazanım:** eşiği sayfa bazına indir (sayfa <X kar ise o sayfa için OCR/uyarı) · **Orta:** tablo/denklem çıkarımı (pdfplumber/camelot, marker) · **Büyük iş:** şekil anlama/vision embedding | `marker_runner.native_quality` ilk 15 sayfa yerine sayfa-başı ölçüm + `q_sayfa < eşik` sayfaları raporla; `marker_dilimli`'yi `ram-yetersiz` düşüşüne otomatik bağla |
| **PDF — marker OCR** (4 kitap) | Görseller (naval: 0 ref; 19 boş + 34 yalnız şekil başlığı sayfa), `_meta.json`/TOC eski, vektör eski (21 chunk), `done()` 1 byte md'yi "bitti" sayıyor, `marker_single` büyük taranmış PDF'te RAM'e takılıyor (mecburi elle `marker_dilimli`) | Hızlı: `extract_images` + sayfa görseli kaydı · Orta: marker_dilimli entegrasyonu, md mtime'a göre vektör invalidation, `done()` asgari içerik/kar eşiği | `build_vector_index`: `.npy` yanına kaynak md mtime/sha; `marker_runner`: `done()`'a `len(md) >= esik` veya `--redo` |
| **DOCX** | Üstbilgi, altbilgi, dipnot/sonnot, yorum, resim + alt metin, sayfa sonu/sayfa sayısı, izlenen değişiklikler, listeler/köprüler, denklem (OMML), metin kutuları dışındaki çizimler (kanıt §2.2) | **Hızlı kazanım:** başlık/dipnot/yorum/sayfa-sonu (aynı zip+XML deseni; `w:br type=page`→`<!-- s.N -->`), resim alt metni `docPr descr` · **Orta:** mammoth/markitdown[docx] ile tam dönüşüm + resim OCR | `metin_donustur.docx_metin`: `word/header*.xml`, `footer*.xml`, `footnotes.xml`, `comments.xml` ekle; `w:drawing` içindeki `docPr@descr`; `w:br[@w:type='page']` ve `w:lastRenderedPageBreak` sayfa böl |
| **TXT / MD** | UTF-16 sessiz bozulma; ikili dosya `.txt` adıyla kabul (mojibake + sahte sayfa); `\f` dışında sayfa yok; çok uzun tek sayfa = 1 vektör chunk'ı (ilk 512 token gömülür, meta ilk 500 kr) | **Hızlı kazanım** (hepsi küçük kod) | `oku_metin`: BOM `\xff\xfe`/`\xfe\xff` → utf-16; intake'te NUL/ikili oranı kontrolü; `chunk_book`: tek sayfa > `MAX_CHARS` ise paragraf bazlı böl (sayfa-içi mantıklı: p0=p1=N) |
| **XLSX / XLS / CSV** | Tamamı (formüller, çoklu sayfa, hücre biçimi, birleşik hücre, grafik, pivot, yorum, adlandırılmış aralıklar) | **Hızlı kazanım:** hücre değerleri + formül metni (`<f>`) + sayfa adları + md tablo · **Orta:** sayı biçimi/tarih, birleşik hücre, yorum · **Büyük iş:** grafik/pivot görselleştirme | stdlib xlsx okuyucu (sharedStrings+sheet XML; `f`→`=…` sütunu); CSV stdlib |
| **PPTX / PPT** | Tamamı (slayt metni, konuşmacı notu, görseller, tablo, grafik, akış diyagramı, slayt düzeni) | **Hızlı kazanım:** slayt metni + not + tablo (zip+XML) · **Orta:** resim + alt metin, slaytları `<!-- s.N -->` · **Büyük iş:** diagram/chart anlama | stdlib pptx okuyucu (`presentation.xml` sıra + `slideN.xml/a:t` + `notesSlideN.xml`); veya python-pptx |
| **Kod** | Tamamı: hiç girmiyor (dosya = eser değil); sembol/AST/import/çağrı grafiği yok | **Hızlı kazanım:** düz metin olarak kabul (dil etiketiyle) → vektör+graf hazır; **Orta:** regex/tree-sitter sembol-import-çağrı grafiği; **Büyük iş:** repo + commit geçmişi | `SUPPORTED_EXTS`'e kod uzantıları + `metin_donustur` kod dalı (başlık `# dosya.py`, ilk yorum/docstring) |
| **HTML** | Tamamı (yapı, başlık, tablo, link, meta) | **Hızlı kazanım:** bs4 ile md (title/h1-6/p/table) | `metin_donustur` html dalı |
| **EPUB** | Tamamı | **Hızlı kazanım:** zip+OPF spine+bs4, bölüm başına `<!-- s.N -->` | stdlib + bs4 |
| **Resim / şekil** | Tamamı: OCR yok, görsel açıklama yok, görsel vektörü yok (mevcut 54 jpeg de yalnız dosya olarak duruyor, dizine/grafa girmiyor) | **Orta:** OCR metni (Surya/marker sayfa görseli; tesseract kurulu değil) · **Büyük iş:** VLM caption + çok modlu gömme | PDF OCR yolunda `extract_images=False` yerine sayfa görseli/şekil çıkar → OCR metni md'ye `<!-- sekil -->` bloğu olarak ekle |
| **Arşiv / e-posta / ses-video / CAD** | Tamamı | Orta–Büyük iş | §3 tablosu |
| **Vektör/graf zindeliği (format sonrası)** | Tek-sayfa docx/txt/md → 1 chunk (kanıt: 24 bin kr tek sayfa → `chunk_book` 1 chunk; 15 form-feed sayfa → 15 chunk); meta `text[:500]`; npy varsa yenileme yok (naval 21 chunk eski md'den) | **Hızlı kazanım** | `chunk_book` tek-sayfa bölme; `npy` yanına md sha256/mtime; meta metin sınırını gözden geçir (500 kr örnekleme) |
| **Paket/gezgin raporlama** | `has_raw_pdf` yalnız `.pdf` (3 md-kökenli kitapta false); `space_explore`/`sistem_durumu` ham sayımı PDF-only; `raw_docs` yalnız 4 uzantı | **Hızlı kazanım** | `has_raw_pdf` → `has_raw_source` + `ext`; `raw_slugs` tüm desteklenen uzantılar |

---

## 6. Öncelikli öneriler (kısa yol haritası)

**P0 — bu hafta, düşük risk (mevcut stdlib ile):**
1. `metin_donustur.py`'ye **stdlib xlsx + pptx + csv + html(bs4) + epub** dönüştürücüleri; `SUPPORTED_EXTS = (".pdf", ".txt", ".md", ".docx", ".xlsx", ".pptx", ".csv", ".html", ".htm", ".epub", kod uzantıları…)`; intake'te bu türler için zip/imza ön kontrolü. (XLSX/PPTX/CSV/HTML/EPUB → kanıt §2.1: bugün 14/22 dosya çöpe gidiyor.)
2. **DOCX zenginleştirme:** üstbilgi/altbilgi/dipnot/yorum/resim alt metni/sayfa sonu (kanıt §2.2).
3. **TXT/MD kodlama + ikili kontrolü:** UTF-16 BOM, NUL-oranı; `.txt` adlı PNG artık kabul edilmesin (kanıt §2.4).
4. **Klasör/repo uyarısı:** `inbox`'ta alt klasör varsa intake loglasın (`desteklenmeyen klasor: repo/ (N dosya, derinlik)`), sessiz kalmasın (§2.3).
5. **Tek-sayfa chunk bölme** (`chunk_book`) + vektör tazeliği (npy yanında md sha/mtime) + `has_raw_pdf` düzeltmesi.
6. `_desteklenmeyen` görünürlüğü: `grind_status.json`'a `unsupported_by_ext`, `--status`'ta "desteklenmeyen 14 (xlsx 1, pptx 1, …)" satırı; hatta dosya başına "ne kurulmalı" önerisi.

**P1 — 1–2 hafta (orta iş):**
7. PDF: sayfa-bazlı OCR tetiği + `marker_dilimli`'yi otomatik düşüş olarak bağlama; marker çıktısında sayfa görseli/şekil çıkarımı; `done()` asgari içerik eşiği.
8. markitdown'u ikinci motor yapmak: `onnxruntime` sürüm çökmesini gidermek (uv ile 1.23.2 vb. veya magika'yı devre dışı bırakan ince yama) + `markitdown[docx,xlsx,pptx]`; gelince docx/xlsx/pptx için olgun dönüştürücüler.
9. `.eml/.mbox` (stdlib email) ve `.zip` (sınırlı, güvenli) girişi; `.doc/.xls/.ppt/.odt` için LibreOffice değerlendirmesi.
10. Kod için hafif yapısal çıkarım (regex: `def/class/import/function/…` + dosya başlığı/dil) → mevcut grafta "CodeFile/Function/Import" varlık tipleri.

**P2 — büyük iş (ayrı iş paketi):**
11. Repo türü (dosya ağacı + git geçmişi + diff), görsel/şekil anlama (VLM + görsel vektör), ses/video transkripsiyonu, Excel grafik/pivot, CAD, e-posta arşivleri.

---

## 7. Kanıt dosyaları ve komutlar (özet)

Deney/kanıt scriptleri (hepsi `C:\Users\108097\AppData\Local\Temp\ivmex\k5_1\` altında, gerçek space'e yalnız okuma):
`gercek_space_oku.py`, `gercek_space_oku2.py`, `gercek_space_oku3.py`, `latex_envanter.py`, `ek_kanit.py`, `ek_kanit2.py`, `sentetik_uret.py`, `mini_incele.py`, `kodlama_dene.py`, `bin_txt_dene.py`, `pdf_kalite_kontrol.py`, `env_kontrol.py`, `arac_kontrol.py`, `bagim_kontrol.py`, `markitdown_dene.py`, `markitdown_mesaj.py`, `dizin_ve_pip.py`, `matematik_ornek.py`.

```powershell
# 1) mini petek + sentetik dosyalar
python scripts\yeni_petek.py k5-test --kok C:\Users\108097\AppData\Local\Temp\ivmex\k5_1\spaces
# 2) intake (22 dosya) -> alinan=4 kopya=1 red=3 desteklenmeyen=14
python scripts\kovan_grind.py --space <mini> --inbox <mini>\inbox --once --stages intake,status
# 3) verify + convert (GPU'suz) -> 4 cleaned md (gecerli, kopya-txt, ornek, ornek-2)
python scripts\kovan_grind.py --space <mini> --inbox <mini>\inbox --once --stages intake,verify,convert,status
# 4) yalnız birim testleri (hafif, torch yok)
python -m unittest tests.test_metin   # Ran 15 tests in 1.315s — OK
# 5) markitdown: doğrudan import rc=3221225477; stub ile §4.2 tablosu
python ...\k5_1\markitdown_dene.py
```

**Doğrulama notları:**
- Gerçek space'e hiçbir yazma yapılmadı; `git status --short` HEAD `9bb9144` sonrası tek değişiklik bu rapor dosyasıdır.
- `scripts/kovan_grind.py`, `metin_donustur.py`, `marker_runner.py`, `build_vector_index.py`, `space_pack.py` değiştirilmedi; `KOVAN_SPACE` her deneyde temp mini peteğe verildi; GPU/model yüklenmedi, LLM çağrılmadı (marker OCR hiç tetiklenmedi: sentetik PDF 1304 kar/sf ≥ 600 → native).
- Önceki bilinen sınırlar (`docs/grinder.md:309-323`) bu raporla doğrulandı ve genişletildi; yeni bulgular: sessiz klasör yok sayma (§2.3), ikili dosyanın `.txt` kabulü + UTF-16 bozulması (§2.4), tek-sayfa docx/txt/md'nin vektörde 1 chunk'a sıkışması (§1.4/§5), markitdown'ın onnxruntime 1.32.0 yüzünden bu makinede hiç import edilememesi (§4.1), `has_raw_pdf=false` (3 kitap) ve naval vektörünün eski md'den kalması (§0).

---

## 8. En önemli bulgular (özet — 12 madde)

1. **Kapsam 4 uzantı:** `SUPPORTED_EXTS = (".pdf", ".txt", ".md", ".docx")` (`kovan_grind.py:42`); başka her tür `inbox/_desteklenmeyen/`'e taşınıp unutulur. Kanıt: 22 dosyalık deneyde **14 dosya** (xlsx, pptx, py, json, csv, html, yaml, js, c, tex, rtf, epub, zip, png) hattan geçmedi.
2. **Excel ve PowerPoint hiç giremiyor** — kullanıcının açıkça sorduğu iki tür (§2.1, §3). xlsx/pptx zip+XML olduğundan stdlib ile 1 günde eklenebilir (hızlı kazanım).
3. **Kod dosyaları ve repolar hiç giremiyor; klasör/repo inbox'a konunca sessizce yok sayılıyor** (`inbox_files` yalnız `is_file()`, `kovan_grind.py:418-424`; deney tur 3: `inbox bos`, log yok).
4. **DOCX "zerresine kadar" değil:** yalnız `word/document.xml` gövdesi; üstbilgi, altbilgi, dipnot, yorum, resim+alt metin, sayfa sonu **yok** (sentetik docx'te 5 işaret de cleaned md'de çıkmadı; `metin_donustur.py:153-183`).
5. **PDF native çıkarım düz metin:** denklem/şekil/tablo/düzen yok; eşik ilk 15 sayfa ortalaması ≥600 kar/sf → karışık PDF'lerin taranmış sayfaları boş kalır (`marker_runner.py:94-100,174`); `done()` 1 byte md'yi "bitti" sayar → bir daha OCR denenmez (`:64-75`).
6. **Taranmış büyük PDF'lerde hat hâlâ `marker_single` CLI'da:** RAM koruması atlıyor; 420/420 sayfa üreten `marker_dilimli.py` hatta bağlı değil (yalnız elle; naval md 944 KB/420 işaret ama **vektör 21 chunk, 12-21 tarihli** — npy varsa yenileme yok, `build_vector_index.py:78`).
7. **Naval OCR çıktısında görsel yok** (`extract_images=False`): 0 görsel referansı; 19 boş + 34 yalnız şekil başlığı sayfa; buna karşılık 456 `$$`/288 `\frac`/900 tablo satırı var (`naval_ocr.md:139-145`).
8. **TXT/MD ön kontrolü zayıf:** PNG/zip baytları `.txt/.md` adıyla kabul edilip mojibake cleaned md üretiyor; UTF-16LE dosya sessizce `\x00`'lı bozuk metne dönüşüyor (kanıt §2.4).
9. **Tek-sayfa docx/txt/md vektörde 1 chunk'a sıkışıyor:** `chunk_book` sayfa-içi bölme yapmıyor (kanıt: 24 bin kr tek sayfa → 1 chunk; 15 sayfa → 15 chunk); embedding 512 token'a, meta 500 karaktere kırpılıyor (`build_vector_index.py:24-59,67,93`). Graf (`batch_extract`) ise tam metni görüyor — asimetri.
10. **markitdown 0.1.10 bu makinede import edilemiyor:** `import onnxruntime` (1.32.0) → **0xC0000005 access violation**; `markitdown → magika → onnxruntime` zinciri; `markitdown.exe` de çöker. magika stub'ıyla: html/csv/txt/md/pdf/epub/zip/json/py çalışıyor; **docx/xlsx/pptx `MissingDependencyException`** (mammoth, openpyxl, python-pptx yok); yaml/rtf `UnsupportedFormatException`; resim boş çıktı. venv'de `pip` yok, `uv` PATH'te var.
11. **LibreOffice/pandoc/tesseract yok**; MS Excel exe var; ffmpeg/git/node/java/docker var. markitdown'u canlandırmanın bedeli: onnxruntime sürüm düzeltmesi + `markitdown[docx,xlsx,pptx]` kurulumu (uv ile); en hızlı çözüm yine stdlib dönüştürücüleri.
12. **Raporlama/keşif katmanı PDF-merkezli:** `has_raw_pdf` yalnız `sources/raw/<slug>.pdf` (3 md-kökenli kitapta `false`, `space_pack.py:639`); `space_explore.py`/`sistem_durumu.py` ham sayımı yalnız PDF; `_desteklenmeyen` hiçbir status/rapora girmiyor.

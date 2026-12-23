# KOVAN — Eski Office COM Köprüsü (`scripts/ms_office_com.py`)

**Tarih:** 2026-12-23 · **İş:** 9. tur C4 (8. tur doğrulaması M11 `.doc/.ppt`, X16 `.xls` formül metni) · **Durum:** uygulandı
**Dosyalar:** `scripts/ms_office_com.py` (yeni), `tests/test_ms_office_com.py` (yeni), `scripts/ofis_donustur.py` (`.xls` COM-first + `.ppt`), `scripts/metin_donustur.py` (`.doc` dalı + `.ppt` yönlendirme), `tests/test_ofis.py`, `tests/test_metin.py`, `docs/ms_office_com.md` (bu belge), `docs/ofis_donustur.md` (§15), `docs/docx_donustur.md` (`.doc` notu)

## 1. Amaç

Eski Office ikili biçimlerini (**`.doc` → `.docx`**, **`.xls` → `.xlsx`**, **`.ppt` → `.pptx`**) Microsoft Office COM otomasyonuyla modern OOXML'e çevirip mevcut KOVAN hatlarına sokar:

- `.doc` → `docx_donustur` (mammoth+python-docx / stdlib) → `kind:"docx"` (başlık, paragraf, tablo, denklem, görsel…).
- `.xls` → `ofis_donustur._xlsx_donustur` → `kind:"xlsx"` (formül metni + önbellek, sayı biçimleri, yorum, grafik, görsel, pivot, veri doğrulama… xlsx hattının tamamı).
- `.ppt` → `ofis_donustur._pptx_donustur` → `kind:"pptx"` (slayt başlığı, maddeler, tablolar, notlar, görseller, grafikler, SmartArt metni).

Böylece 8. tur doğrulamasında açık kalan **M11** (`.doc/.ppt` yalnız ikili katalog) kapanır; **X16** (`.xls` formül metni yok) COM açıkken kapanır (COM yoksa calamine + dürüst not korunur). Yalnız stdlib kullanılır; `pywin32` gerekmez.

## 2. API

| Öğe | Ne |
|---|---|
| `TUR_BICIM` | `{"word": 16, "excel": 51, "powerpoint": 24}` — `wdFormatDocumentDefault` (docx), `xlOpenXMLWorkbook` (xlsx), `ppSaveAsOpenXMLPresentation` (pptx) |
| `UZANTI_TUR` | `{".doc": "word", ".xls": "excel", ".ppt": "powerpoint"}` |
| `FORMAT_EK` | Hedef uzantısına göre SaveAs kodu (ters yön + test üretimi): `word: {.docx: 16, .doc: 0, .docm: 13, .rtf: 6, .txt: 2}`, `excel: {.xlsx: 51, .xls: 56, .xlsm: 52, .csv: 6}`, `powerpoint: {.pptx: 24, .ppt: 1, .pps: 1}` |
| `MsOfficeHata` / `HATA_SINIFI` | Tüm dönüşüm hataları (`Exception` alt sınıfı) |
| `komut_acik() -> bool` | `KOVAN_MSOFFICE_COM` kapalı değilse + `os.name == "nt"` + `shutil.which("powershell")` varsa `True` |
| `donustur(src, hedef, tur=None, timeout=None) -> Path` | Ana dönüşüm. Başarıda `hedef` (doğrulanmış) döner; hata/asetmi/geçersiz çıktıda `MsOfficeHata` |
| `cevir_gecici(src, hedef_uzanti, tur=None, timeout=None) -> (Path, str)` | `tempfile.mkdtemp(prefix="kovan_com_")` içine `<src.stem><hedef_uzanti>` çevirir; çağıran `shutil.rmtree(td, ignore_errors=True)` ile siler; hata olursa geçici dizini kendisi siler |
| `gecici_cevir(src, hedef_uzanti, tur=None, timeout=None)` | Aynısının contextmanager hali: `with gecici_cevir(src, ".docx", "word") as p:` — çıkışta/istisnada temizler |

**Tür ve format çıkarımı:** `tur` verilmezse kaynak uzantısı `UZANTI_TUR`'da ise o (`a.XLS` → `excel`), değilse modern OOXML kaynak (`_EKF_TUR`: `.docx/.docm` → `word`, `.xlsx/.xlsm` → `excel`, `.pptx` → `powerpoint`), o da yoksa hedef uzantısı `UZANTI_TUR`'da ise o; hiçbiri değilse `MsOfficeHata("desteklenmeyen tür: …")`. Format kodu hedef uzantısı `FORMAT_EK[tur]`'da varsa oradan, yoksa `TUR_BICIM[tur]`'dan gelir. Örnek: `donustur("a.docx", "a.doc")` → `tur="word"`, format **0** (`wdFormatDocument97`); `donustur("a.doc", "a.docx")` → format **16**.

## 3. Ortam değişkenleri

| Değişken | Varsayılan | Etki |
|---|---|---|
| `KOVAN_MSOFFICE_COM` | açık (`"1"`) | `"0"`, `"false"`, `"off"`, `"hayir"`, `"hayır"`, `"no"` (büyük/küçük harf, boşluk toleranslı) → `komut_acik()` `False`; tüm eski Office yolları fallback'e düşer |
| `KOVAN_MSOFFICE_COM_TIMEOUT` | `120` (saniye) | PowerShell alt süreci için zaman aşımı; geçersiz/≤0 değerde 120. `donustur(..., timeout=…)` bu değeri ezer |

Alt sürece geçirilen iç ortam değişkenleri: `KOVAN_COM_SRC`, `KOVAN_COM_DST`, `KOVAN_COM_FMT`, `KOVAN_COM_TUR` — dosya yolları ve parametreler **komut satırına gömülmez** (boşluk/kesme işareti/Unicode yol güvenliği), PowerShell `-EncodedCommand` (Base64 UTF-16LE) ile çalışır.

## 4. Format tablosu

| Kaynak | Hedef | COM uygulaması | SaveAs kodu | KOVAN hattı | `kind` |
|---|---|---|---|---|---|
| `.doc` (OLE) | `.docx` | `Word.Application` | `16` (`wdFormatDocumentDefault`) | `docx_donustur.donustur` | `docx` |
| `.xls` (OLE/BIFF) | `.xlsx` | `Excel.Application` | `51` (`xlOpenXMLWorkbook`) | `ofis_donustur._xlsx_donustur` | `xlsx` |
| `.ppt` (OLE) | `.pptx` | `PowerPoint.Application` | `24` (`ppSaveAsOpenXMLPresentation`) | `ofis_donustur._pptx_donustur` | `pptx` |
| `.docx` (ters yön, test/üretim) | `.doc` | `Word.Application` | `0` (`wdFormatDocument97`) | — | — |
| `.xlsx` (ters yön, test/üretim) | `.xls` | `Excel.Application` | `56` (`xlExcel8`) | — | — |
| `.pptx` (ters yön, test/üretim) | `.ppt` | `PowerPoint.Application` | `1` (`ppSaveAsPresentation`) | — | — |

## 5. PowerShell betiği ve güvenlik

Betik modülde sabittir (`_PS_KOMUT`); `word`/`excel`/`powerpoint` dalı seçilir. `$ErrorActionPreference='Stop'`, `try/catch/finally`:

- **Word:** `Visible=$false`, `DisplayAlerts=0`, `AutomationSecurity=3` (msoAutomationSecurityForceDisable), `Documents.Open($Src, $false, $true, $false)` (ConfirmConversions=false, **ReadOnly=true**, AddToRecentFiles=false), `SaveAs([ref]$Dst, [ref]$Fmt)`, `Close($false)`.
- **Excel:** `Visible=$false`, `DisplayAlerts=$false`, `AutomationSecurity=3`, `Workbooks.Open($Src, 0, $true)` (UpdateLinks=0, **ReadOnly**), `SaveAs($Dst, $Fmt)`, `Close($false)`.
- **PowerPoint:** `Presentations.Open($Src, $true, $false, $false)` (**ReadOnly**, Untitled=false, WithWindow=false), `SaveAs($Dst, $Fmt)`, `Close()`.
- `catch`: `Write-Output ("HATA " + $_.Exception.Message)` + `exit 1`. Başarıda tek satır `OK`.
- `finally`: açık belgeyi kapat, `Quit()`, `Marshal.FinalReleaseComObject`, `[GC]::Collect()` / `WaitForPendingFinalizers()`.
- Makro çalıştırılmaz (`AutomationSecurity=3`); belge salt okunur açılır; kaynak dosyaya yazılmaz (`sources/raw` dokunulmaz).
- PowerShell çıktısı UTF-8'e ayarlanır (`[Console]::OutputEncoding`); Python tarafı `encoding="utf-8", errors="replace"` ile okur. `creationflags=CREATE_NO_WINDOW` → konsol penceresi açılmaz.

**Sahte/bozuk OLE ön kontrolü (`_ole_akis_denetle`):** Kaynak `.doc/.xls/.ppt` OLE imzalıysa ve ≤128 MB ise dosyada beklenen CFB akış adının UTF-16LE hali aranır: Word `WordDocument`, Excel `Workbook`/`Book`, PowerPoint `PowerPoint Document`. Yoksa Office hiç başlatılmadan `MsOfficeHata("geçersiz eski Office dosyası: … akışı yok…")` verilir (Word rastgele baytları düz metin gibi açıp çöp içerik üretebiliyordu; ayrıca boşuna ~10–25 sn Office açılışı olmuyor). OLE imzası olmayan kaynak (ör. RTF/HTML içerikli `.doc`) bu kontrolden geçmez; Word açabiliyorsa dönüşür.

## 6. Artakalan süreç temizliği

`New-Object -ComObject` her çağrıda yeni Office süreci doğurur; PowerPoint `Quit()` sonrası bazen süreç bırakır. `donustur`:

1. Çağrı öncesi `tasklist /FI "IMAGENAME eq <EXE>" /FO CSV /NH` ile ilgili exe'nin (`WINWORD.EXE` / `EXCEL.EXE` / `POWERPNT.EXE`) mevcut PID kümesi alınır.
2. `subprocess.run(...)` — `TimeoutExpired` → `MsOfficeHata("zaman aşımı: …")`.
3. `finally` içinde (başarı, hata, zaman aşımı — her durumda): 0,2 sn bekleme sonrası aynı liste tekrar alınır; **yalnız önceden olmayan yeni PID'ler** `taskkill /PID <pid> /F /T` ile öldürülür. Kullanıcının önceden açık Office süreçlerine dokunulmaz.

Testlerde her gerçek COM testi öncesi/sonrası üç exe'nin PID kümesi karşılaştırılır (`tearDown` kısa bekleme ile yeni PID kalmadığını doğrular) ve `kovan_com_*` geçici dizini kalmadığı kontrol edilir.

## 7. Çıktı doğrulaması ve hatalar

- Başarı koşulu: alt süreç `rc=0` **ve** stdout'ta `OK` satırı.
- Hedef doğrulaması (`_cikti_gecerli`): dosya var, boyut > 0; hedef uzantısı zip tabanlıysa (`.docx/.docm/.xlsx/.xlsm/.pptx/.ppsx`) ilk 4 bayt `PK\x03\x04`, eski ikili hedefse (`.doc/.xls/.ppt/.pps`) tam OLE imzası `D0CF11E0A1B11AE1`. Değilse `MsOfficeHata("çıktı geçersiz: …")`.
- Alt süreç başarısızsa: `MsOfficeHata("office com dönüştürme başarısız (<tur>, rc=<rc>): <stdout/stderr kısaltılmış 300 kar>")`.
- Diğer: `"ms-office-com kapalı veya Windows değil"`, `"kaynak dosya yok: …"`, `"desteklenmeyen tür: …"`, `"zaman aşımı: <tur> dönüştürme <sn> sn içinde bitmedi (dosya)"`, `"powershell çalıştırılamadı (<tur>): …"`, `"geçersiz eski Office dosyası: …"`.

## 8. Ölçülen süreler (bu makine, Office 16, Python 3.11.18)

| İşlem | Süre |
|---|---|
| Word: `docx→doc` (oturumun ilk Word çağrısı / sıcak) | 15,9 sn / 11,1–11,8 sn |
| Word: `doc→docx` | 12,8 sn (sıcak test koşumlarında 11,4–12,4 sn) |
| Excel: `xlsx→xls` | 10,0–13,4 sn |
| Excel: `xls→xlsx` | 10,4–15,3 sn |
| PowerPoint: `pptx→ppt` | 7,4–11,8 sn |
| PowerPoint: `ppt→pptx` | 7,5–9,6 sn |
| `metin_donustur.isle` 3 dosya (`.doc` + `.ppt` + `.xls`, uçtan uca, md+meta+indeks) | 37,0 sn toplam (`islenen=3, hatali=0`) |
| `tests/test_ms_office_com.py` tam koşum (16 test: 12 birim + 4 gerçek COM) | 78,7–91,2 sn (iki koşum) |

Not: Soğuk makinede ilk Word açılışı ~35–40 sn'yi bulabilir (önceki ölçüm: 37 sn); bu yüzden varsayılan zaman aşımı 120 sn ve `KOVAN_MSOFFICE_COM_TIMEOUT` ile artırılabilir. Sahte OLE (akış adı yok) Office başlatmadan ~anında hata verir.

## 9. KOVAN hatlarına bağlantı (sözleşme özeti)

| Girdi | COM açık + başarılı | COM kapalı / Office yok / `MsOfficeHata` |
|---|---|---|
| `.doc` (`metin_donustur.isle`) | `cleaned/<slug>/<slug>.md` (docx hattı), `_meta.json`: `{"kind":"docx","redacted":N,"ext":".doc","engine":"…","gorseller":N,"sayfa":N,"kaynak_bicim":".doc","ceviri":"ms-office-com"}` | **eski davranış**: ikili katalog (`kind:"binary"`, `ext:".doc"`), meta ek alanları `kaynak_bicim:".doc"`, `ceviri:"yok"`, hata varsa `ceviri_hata` (≤300 kar); md'ye `- not: ms-office-com …` satırı; `islenen` sayılır, `ok` loglanır |
| `.xls` (`ofis_donustur.donustur_eser` / `xls_donustur`) | xlsx hattı (geçici `.xlsx`), meta: `kind:"xlsx"`, `ext:".xls"`, `kaynak_bicim:".xls"`, `ceviri:"ms-office-com"`; **`not` yok** (formüller var: `=SUM(A1:A3) (önbellek: 60)`, `12,5%`, `formulas` sayılır) | **calamine** dalı: değer/önbellek + `xls: formül metni yok …` dürüst notu (`meta.not` + md ilk sayfa notu); meta: `engine:"calamine"`, `ext:".xls"`, `kaynak_bicim:".xls"`, `ceviri:"yok"`, hata varsa `ceviri_hata` |
| `.ppt` (`ofis_donustur.isle` / `eser_yaz` / `donustur_eser`) | pptx hattı (geçici `.pptx`), meta: `kind:"pptx"`, `ext:".ppt"`, `kaynak_bicim:".ppt"`, `ceviri:"ms-office-com"`; `slides.jsonl` yazılır | `donustur_eser` → `ValueError("PPT: ms-office-com yok …")` / `ValueError("PPT: ms-office-com başarısız: …")`; `ofis_donustur.isle` hata loglar; `metin_donustur.isle` **ikili katalog yazar + `hatali` sayar** (meta: `kind:"binary"`, `ext:".ppt"`, `kaynak_bicim:".ppt"`, `ceviri:"yok"`, `ceviri_hata`; dosya kaybolmaz) |

Geçici dizin her durumda silinir (`finally: shutil.rmtree(td, ignore_errors=True)`). Ayrıntılar: `docs/ofis_donustur.md` §15, `docs/docx_donustur.md` (`.doc` notu).

## 10. Sınırlar

- **Office kurulu değilse / Windows değilse / `KOVAN_MSOFFICE_COM=0`:** COM yolu hiç denenmez; yukarıdaki fallback'ler geçerlidir (`.doc/.ppt` ikili katalog, `.xls` calamine + dürüst not).
- **Testlerde skip:** `tests/test_ms_office_com.py::GercekComTestleri` sınıfı `komut_acik()` False ise tamamen atlanır; ayrıca her test gerekli kütüphane (`python-docx`, `openpyxl`, `python-pptx`, `python-calamine`) yoksa tek tek skip edilir. Birim testleri (COM'suz, mock'lu) her ortamda koşar.
- **Makro çalıştırılmaz** (`AutomationSecurity=3`); makrolu eski dosya da makrosuz içerikle dönüşür. Şifreli eski dosyalar COM tarafından açılamaz → `MsOfficeHata` → fallback.
- **COM dönüşümü kayıplı olabilir:** eski formata (`docx→doc`, `xlsx→xls`, `pptx→ppt`) ve geri dönüşte SmartArt/diyagram, gelişmiş grafik stilleri, bazı efekt/animasyon/tema öğeleri sadeleşir; `.xls`'e yazarken bazı yeni işlevler (`XLOOKUP`, dinamik dizi…) eski işleve indirgenebilir. Formül önbelleği Excel'in hesapladığı değerdir (KOVAN formülleri değerlendirmez).
- **Ters yön** (`docx→doc` vb.) üretim hattı için değil, test/örnek üretimi ve gerekirse dışa aktarım içindir; hedef eski ikili imza (`OLE`) ile doğrulanır.
- **Eşzamanlılık:** Her çağrı kendi Office sürecini doğurur; aynı exe için paralel çağrılar önerilmez (PID temizliği "çağrı öncesi/sonrası yeni PID" farkına dayanır). Bu yüzden `metin_donustur.isle` / `ofis_donustur.isle` sıralı çalışır.
- **Word dışı kaynaklar:** `.doc` sanılan RTF/HTML (OLE imzasız) Word ile dönüşür; `.ppt`/`.xls` için OLE imzası şarttır (intake: `.ppt` tam OLE imzası + boyut > 0; `.xls` calamine ile açılabilirlik).
- **Büyük dosyalar:** OLE akış ön kontrolü ≤128 MB dosyada çalışır, üstünde atlanır (Office'e bırakılır); zaman aşımı 120 sn (env ile artırılabilir).

## 11. Testler

```powershell
$env:PYTHONIOENCODING = 'utf-8'
python -m unittest discover -s tests -p "test_ms_office_com.py" -v   # 16 test (12 birim + 4 gerçek COM; Office yoksa COM sınıfı skip)
python -m unittest discover -s tests -p "test_ofis.py"              # 48 test (EskiOfficeComGeriDonusTestleri dahil, mock'lu)
python -m unittest discover -s tests -p "test_metin.py"             # 48 test (EskiOfficeFallbackTestleri dahil, COM'siz)
python -m unittest discover -s tests -p "test_entegrasyon.py"
```

- **Birim (COM'suz):** sabitler/format tablosu, `komut_acik` env/ortam (0/false/off/hayir/no, powershell yok, posix), zaman aşımı env/mock (`TimeoutExpired` → `MsOfficeHata`, yolun komut satırına gömülmediği + `KOVAN_COM_*` env doğrulaması), bilinmeyen tür, kapalıyken `MsOfficeHata`, olmayan dosya + artakalan süreç yok, sahte OLE akış ön kontrolü (Office başlatmadan hata), çıktı imza doğrulaması, yeni PID'lerin öldürülmesi (önceden açık PID'lere dokunulmaz), `cevir_gecici`/`gecici_cevir` temizliği.
- **Gerçek COM (`@unittest.skipUnless(ms_office_com.komut_acik(), …)`):**
  1. `test_01_word_docx_to_doc_ve_doc_isle`: python-docx ile docx (Heading1 + paragraf + 2×2 tablo) → `donustur(docx, eski.doc)` (format 0, OLE imza) → `metin_donustur.isle` → md'de başlık/paragraf/tablo (`Ad/Deger/lr/0.001`), meta `kind:"docx"`, `ext:".doc"`, `kaynak_bicim:".doc"`, `ceviri:"ms-office-com"`, `engine` dolu.
  2. `test_02_excel_xlsx_to_xls_formul_ve_yuzde`: openpyxl xlsx (A1=10,A2=20,A3=30,A4=`=SUM(A1:A3)`, B1=0.125 `0.0%`) → `donustur(..., tur="excel")` → `ofis_donustur.isle` → md `=SUM(A1:A3) (önbellek: 60)`, `12,5%`, `1 formül`; `formül metni yok` yok; meta `kind:"xlsx"`, `ext:".xls"`, `kaynak_bicim:".xls"`, `ceviri:"ms-office-com"`, `not` yok; `tables.jsonl` `formulas=1`, `book="eski-tablo"`.
  3. `test_03_powerpoint_pptx_to_ppt_slayt_metni`: python-pptx (başlık + 2 madde) → `donustur(..., tur="powerpoint")` → `metin_donustur.isle` → md `## Slayt 1: KOVAN Eski Sunum`, `- Birinci madde`, `- Ikinci madde`; meta `kind:"pptx"`, `ext:".ppt"`, `kaynak_bicim:".ppt"`, `ceviri:"ms-office-com"`, `slides[0].bullets=2`; `slides.jsonl` satırı.
  4. `test_04_xls_com_yokken_calamine_ve_durust_not`: gerçek COM `.xls` → `KOVAN_MSOFFICE_COM=0` ile `metin_donustur.isle` → calamine + `xls: formül metni yok` notu, `ceviri:"yok"`, `ceviri_hata` yok; `donustur` mock'la `MsOfficeHata` → `ceviri_hata` dolu + not korunur.
- **Fallback (mock'lu):** `tests/test_ofis.py::EskiOfficeComGeriDonusTestleri` (8 test: `.xls` COM kapalı/hatalı/başarılı/çeviri sonrası hata, `.ppt` intake + COM yok/hatalı/başarılı, `metin_donustur.isle` `.ppt` kataloğu), `tests/test_metin.py::EskiOfficeFallbackTestleri` (6 test: listeler/intake OLE imzası, `.doc` COM kapalı, COM hatası, çeviri sonrası docx hatası + geçici dizin temizliği, `.ppt` COM kapalı katalog + hata sayacı, `.ppt` mock hatası + intake reddi).

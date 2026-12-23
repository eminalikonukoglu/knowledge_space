# KOVAN — Bütünlük Düzeltmeleri: `marker_runner` + `batch_extract` (U4)

**Tarih:** 2026-12-22 · **Ajan:** U4 — Güvenlik, Risk ve Bütünlük · **İşler:** P0-4 bütünlük (plan §3.6, §4 Ajan 4 madde 2–3; K4, K2)
**Dosyalar:** `scripts/marker_runner.py`, `scripts/batch_extract.py`, `tests/test_marker_dilimli.py` (ekleme), `tests/test_batch_extract.py` (ekleme)
**İlgili:** `docs/gizlilik_tara.md` (P0-4 gizlilik), `docs/naval_ocr.md §4.3` (GPU ortam değişkenleri)

---

## 0. Özet

| # | Sorun (K4/K2) | Düzeltme | Test |
|---|---|---|---|
| B6a | `done()` herhangi bir >0 bayt md'yi "bitti" sayıyor; bayat/kısmi md kabul | `md` var, **boyut >0** ve **`md.mtime >= pdf.mtime`**; bayat md log'da "ok" olsa bile `False` | `test_marker_dilimli.MarkerRunnerTazelikTest` |
| B6b | `_log_ok` CSV şema kayması (`status=None`), `"ok" in "cikti-yok"` yanlış eşleşmesi; log yazımı 3/4 kolon karışık | Başlık farkındalıklı `csv.reader` okuyucu; başarı = durumun ilk kelimesi `{ok, native-ok, marker-ok, dilimli-ok}`; `_log_hazirla` eski başlıklı log'u yedekleyip tutarlı `file,minutes,status` şemasına geçer | `MarkerRunnerTazelikTest.test_log_*` |
| B6c | Native kapı yalnız kar/sayfa ≥600; 5 bozuk OCR kitabı "native" geçiyor | `native_kalite(pdf) -> (uygun, skor, neden)` + saf `metin_skoru(sayfalar)`; kar/sayfa + `uzun22` + `karisik_duzeltilmis` + `sessiz5` eşikleri | `NativeKaliteTest` + gerçek 72 kitap/18 PDF kalibrasyonu |
| B6d | Büyük taranmış PDF'te RAM yetersizse `limit-yetersiz`/`ram-yetersiz` atlanıp **rc=0** dönüyor; `marker_dilimli` hiç çağrılmıyor | OCR yolu `ocr_plani`: RAM yetersiz **veya** sayfa ≥100 → `marker_dilimli.py --dilim 25` + `VLLM_GPU_MEMORY_UTILIZATION=0.60`, `SURYA_INFERENCE_PARALLEL=8`; `marker_dilimli` yoksa `dilimli-yok` + rc=2; başarısız PDF varsa `main` rc=2 | `OcrPlaniTest`, `KuruKosuTest` |
| B2/B8 | `batch_extract` state 1.313 bayat anahtar biriktiriyor; yeniden üretilen kitabın eski graf satırları kalıyor | `state_buda(state, gecerli_hashler)` + `main()` başında otomatik budama (`budanan=N`); `--kitap <slug> --temizle`: `_graf_bak_<ts>/` yedeği + atomik filtre + kitabın md chunk hash'lerini state'ten silme | `StateBudaTests`, `KitapTemizleTests` |
| — | `--kuru-kosu` yok; komut/ortam doğrulaması OCR başlatmadan yapılamıyor | `marker_runner.py --kuru-kosu`: PDF başına `yol: native\|marker_single\|marker_dilimli\|hata`, `cmd`, `env`, `neden` yazar; **alt süreç çalıştırmaz, dosya yazmaz** | `KuruKosuTest` |

---

## 1. `marker_runner.py`

### 1.1 `done(pdf)` — tazelik

```python
md = out_md(pdf)
if md.exists():
    if md.stat().st_size <= 0: return False
    return md.stat().st_mtime >= pdf.stat().st_mtime
return _log_ok(pdf.stem)      # yalnız md HİÇ yoksa eski log davranışı
```

- **Bayat md** (`md.mtime < pdf.mtime`): md dolu olsa ve log'da `native-ok` kaydı olsa bile `False` → PDF yeniden dönüştürülür.
- **Boş md** (0 bayt): `False`; log'a düşülmez.
- **Eşit mtime** (`>=`): kabul (dosya kopyalama/aynı saniye yazımı toleransı).
- **md yok + log'da başarılı kayıt**: eski davranış korunur (`test_fixes.TestMarkerDone.test_log_ok_kaydi_bitmis_sayilir` yeşil kalır).
- `--redo <slug>` `done()`'ı baypas eder (eski davranış).

### 1.2 Log şeması (`_log_ok`, `_log_durumlari`, `_log_hazirla`)

- **Yeni şema:** `file,minutes,status` (3 kolon). `main()` log'u `_log_hazirla(LOG)` ile açar:
  - dosya yoksa/boşsa başlık yazılır;
  - başlık zaten `file,minutes,status` ise dokunulmaz;
  - eski/farklı başlık (ör. 4 kolonlu `file,pages,minutes,status`) → dosya `outputs/logs/marker_run_eski_<YYYYmmdd_HHMMSS>.csv` yedeğine taşınır (taşınmazsa `_1` eki), yeni log taze başlıkla açılır. Böylece 3/4 kolon karışması biter.
- **Okuma (`_log_durumlari`)**: `csv.reader`; ilk hücresi `file` olan satır başlık kabul edilir. Satır uzunluğu başlıkla eşitse `status` **sütun adıyla** alınır; eşit değilse (eski karışık dosya) son sütun durum sayılır. Bu sayede mevcut `marker_run.csv`'deki 4 kolonlu eski satırlar ve 3 kolonlu yeni satırlar birlikte okunur.
- **Başarı ölçütü (`_basarili_mi`)**: durumun ilk kelimesi (parantez/`;` öncesi) şunlardan biri olmalı: `ok`, `native-ok`, `marker-ok`, `dilimli-ok`.
  - `native-ok (kare/sayfa 800; uygun: …)` → **başarılı**
  - `marker-ok`, `dilimli-ok` → **başarılı**
  - `cikti-yok rc=1` → **başarısız** (eski `"ok" in status` yanlış eşleşmesi giderildi)
  - `timeout`, `limit-yetersiz (…)`, `ram-yetersiz (…)`, `dilimli-kismi rc=2`, `dilimli-hata rc=…`, `dilimli-yok (…)`, `calistirilamadi: …` → **başarısız**

### 1.3 Native kalite kapısı (`metin_skoru`, `native_kalite`)

`native_quality(pdf)` (ilk 15 sayfa ortalama karakter/sayfa) **korunur**. Ek olarak:

```python
metin_skoru(sayfalar: list[str]) -> dict
# {"uygun": bool, "skor": kar/sayfa, "neden": str, "kar_sayfa", "token",
#  "uzun22", "karisik", "karisik_tekil", "karisik_duzeltilmis", "sessiz5"}

native_kalite(pdf, sayfalar=None) -> (uygun: bool, skor: float, neden: str)
# sayfalar verilmezse extract_pages(pdf) ile çıkarır; istisna -> (False, 0.0, "red: extract-hata: …")
```

`saf metin_skoru(sayfalar)` PDF/OCR gerektirmez; testte sentetik sayfa listesiyle doğrudan çağrılır.

**Ölçütler (tüm metin üzerinden; `kar_sayfa` ilk 15 sayfa):**

- Token: `re.findall(r"[^\W\d_]+", metin, re.UNICODE)` (harf dizileri; rakam/noktalama ayraç).
- `kar_sayfa`: ilk `min(15, N)` sayfanın ortalama karakter sayısı (mevcut `native_quality` tanımı).
- `uzun22`: uzunluğu **≥22 harf** olan token oranı (boşluksuz birleşik yazım göstergesi; örn. `convex-optimization`).
- `karisik`: token içinde **0-dışı** bir büyük harften sonra küçük harf gelmesi (`PREsaples`, `AEROELASTICnY`, `equatIons`). Başlık/cümle başı büyük harfi (0. konum) ve tamamen büyük token'lar sayılmaz.
- `karisik_tekil`: yalnız **bir kez** geçen (hapax) karışık harfli token sayısı / token. Tekrar eden camelCase/Matematik token'ları (`cShape`, `HkPk`) elenir; OCR bozukluğu çoğunlukla tekil bozuk token üretir.
- `karisik_duzeltilmis = max(0, karisik_tekil_adet − uzun_token_adet) / token`: boşluksuz birleşik yazımdan gelen CamelCase kirliliğini düşer. Örn. NASA `nasa-aeroelastic-mav-flight-control-2002` PDF'i temizdir ama `usingMatlab`, `moredetailedblockdiagramappearsintheAppendix` gibi birleşik token'lar ham `karisik_tekil=0.00601` üretir; `uzun22=0.00435` düşülünce `0.00166` kalır ve geçer.
- `sessiz5`: uzunluğu ≥6 ve en az **5 ardışık sessiz harf** içeren token oranı (`[^aeiouy]{5,}`; ek OCR bozukluk göstergesi).

**Eşikler (K2 kalibrasyonu):**

| Eşik | Değer | Gerekçe |
|---|---:|---|
| `MIN_KAR_SAYFA` | **600** | mevcut native kapı; taramalı PDF'ler (kar/sayfa ≈ 0) OCR yoluna gider |
| `MIN_TOKEN` | **200** | bundan az metin güvenilir değil (`metin-cok-kisa`) |
| `MAX_UZUN_TOKEN_ORANI` | **0.02** | temiz `convex-optimization` 0.00787 (K2 ölçümü %1,64); yanlış pozitif olmasın diye %2 |
| `MAX_KARISIK_TEKIL_ORANI` | **0.005** | `karisik_duzeltilmis` eşiği; 5 bozuk min 0.00536, temiz max 0.00433 (aşağıdaki tablo) |
| `MAX_SESSIZ5_ORANI` | **0.006** | temiz max 0.0041 (`arxiv-1910…`), `aircraft-…` 0.00754 |

`uygun = kar_sayfa >= 600 and token >= 200 and uzun22 <= 0.02 and karisik_duzeltilmis <= 0.005 and sessiz5 <= 0.006`.

**K2'nin 5 bozuk kitabı (gerçek veri, 2026-12-22, salt okunur; pypdf/cleaned md):**

| Kitap | kar/sayfa | `karisik_tekil` (ham) | `karisik_duzeltilmis` | `uzun22` | `sessiz5` | Karar |
|---|---:|---:|---:|---:|---:|---|
| aircraft-flight-dynamics-and-control | 2495 | 0.02933 | **0.02919** | 0.00014 | 0.00754 | **red** (bozuk-OCR) |
| adaptive-control | 1243 | 0.00874 | **0.00872** | 0.00002 | 0.00479 | **red** (bozuk-OCR) |
| nonlinear-systems | 1701 | 0.01074 | **0.01044** | 0.00030 | 0.00241 | **red** (bozuk-OCR) |
| optimal-state-estimation | 834 | 0.00718 | **0.00717** | 0.00001 | 0.00105 | **red** (bozuk-OCR) |
| aeroelasticity | 1538 | 0.00563 | **0.00536** | 0.00027 | 0.00182 | **red** (bozuk-OCR) |
| *temiz max:* stepniewski-rotary-wing-aerodynamics-vol1-1979 | 1311 | 0.00447 | **0.00433** | 0.00014 | 0.00148 | **kabul** |

**Kalibrasyon doğrulaması (salt okunur, yazma yok):**

- `cleaned/` 72 kitabın md'si `metin_skoru`'ndan geçirildi: **67/67 bozuk-olmayan kitap kabul** (K2'nin 58 temiz native kitabı dahil; 4 marker + 3 md-kökenli kitap da metin temizliği açısından kabul), **5/5 bozuk kitap red** (yukarıdaki tablo). `karisik_duzeltilmis` için temiz max **0.00433** (stepniewski), bozuk min **0.00536** (aeroelasticity).
- `sources/raw` içinde `cleaned/`'da karşılığı olmayan **18 yeni PDF** pypdf `extract_pages` + `metin_skoru` ile denendi: **18/18 kabul** (en yüksek `karisik_duzeltilmis` 0.0031; NASA aeroelastic MAV ham 0.00601 → düzeltilmiş 0.00166). Yani Dalga C'de 18 PDF'in tamamı native yoldan hızlı dönüştürülebilir.
- Taramalı PDF'ler (`aerodynamics-for-naval-aviators` gibi) `kar_sayfa=0` ile zaten OCR yoluna gider; marker çıktıları bu kapıdan geçmez.
- **Risk / insan kontrolü:** eşikler 72+18 kitap üzerinde kalibre edildi; `karisik_duzeltilmis` 0.0045–0.0055 bandındaki yeni bir kitap insan kontrolüne işaretlenmelidir. 5 bozuk kitabın yeniden OCR'ı bu tur kapsamı dışıdır (7. tur GPU gece işi); bu modül onları "native" saymaz, OCR yoluna yönlendirir.

### 1.4 `main()` akışı ve OCR kararı

```
her sources/raw/*.pdf için (--redo / --limit filtresi korunur):
  done(pdf) ve --redo yok  -> ZATEN VAR, atla (hata değil)
  sayfalar = extract_pages(pdf); ms = metin_skoru(sayfalar)   # istisna -> uygun=False
  uygunsa -> native_extract(pdf, sayfalar) (tmp + os.replace atomik)
             status = "native-ok (kare/sayfa N; uygun: …)"
  değilse / native yazım hatası -> OCR yolu:
             plan = ocr_plani(pdf, sayfa, bos_ram, limit, min_ram_env, DILIMLI)
             · sayfa >= 100 (BUYUK_SAYFA_ESIK)        -> marker_dilimli
             · RAM yetersiz (limit veya boş RAM)      -> marker_dilimli  (eskiden atlanıyordu)
             · aksi halde                             -> marker_single
             · seçilen marker_dilimli yoksa           -> "dilimli-yok (…)"  (rc=2)
             subprocess.run(cmd, env=env, timeout=…)
             marker_single: done(pdf) -> "marker-ok" yoksa "cikti-yok rc=N"
             marker_dilimli: rc=0 ve done(pdf) -> "dilimli-ok"; rc=2 -> "dilimli-kismi rc=2";
                             diğer -> "dilimli-hata rc=N"
  durum başarılı değilse hatali += 1; log satırı: [stem, dakika, durum]
main dönüşü: 0 (tümü başarılı/atlandı) | RC_HATA=2 (en az bir başarısız/atlanamayan PDF)
```

- **`marker_dilimli` komutu:** `[sys.executable, scripts/marker_dilimli.py, <pdf>, "--out", cleaned/<slug>/<slug>.md, "--dilim", "25"]`; ortam: `subprocess_env()` + `VLLM_GPU_MEMORY_UTILIZATION=0.60` + `SURYA_INFERENCE_PARALLEL=8` (naval_ocr §4.3; 12 GB VRAM + 6 GB WSL VM). `marker_dilimli.py` CLI argümanları dosyadan doğrulandı: `pdf`, `--out` (zorunlu), `--dilim` (varsayılan 25), `--ilk-sayfa/--son-sayfa/--mod/--calisma-dizini/--devam/--tekrar`.
- **RAM planı:** `ocr_ram_gerekli_gb(sayfa) = 1.5 + 0.018*sayfa` (mevcut formül korunur; 420 s. → 9.1 GB). `KOVAN_MARKER_RAM_GUARD=0` → RAM kontrolü kapalı (boş/limit yok sayılır) ama ≥100 sayfa kuralı yine dilimliye yönlendirir. `KOVAN_MARKER_MIN_RAM_GB` tabanı korunur.
- **RAM yetersizliği artık rc=0 "OK" değil:** RAM yetersizse PDF atlanmaz, `marker_dilimli`'ye verilir; `marker_dilimli.py` yoksa veya dilimli OCR başarısızsa durum `dilimli-yok` / `dilimli-kismi rc=2` / `dilimli-hata` / `timeout` olur, `main` **rc=2** döner. `marker_single` zaman aşımı 3600 sn (eski sabit); dilimli zaman aşımı `max(3600, 600 + 20*sayfa)` sn.
- **Hata stderr:** `outputs/logs/marker_err_<stem>.txt` (marker_single), `outputs/logs/marker_dilimli_err_<stem>.txt` (dilimli); son 4000 kar.
- **Atomik yazım:** `native_extract` aynı dizine `.tmp` yazıp `os.replace` ile değiştirir.
- **Log:** başlık `file,minutes,status`; satır `[pdf.stem, dakika, durum]`. Çıkışta `MARKER BITTI hata=<N>`.

### 1.5 `--kuru-kosu` (OCR başlatmadan plan)

```powershell
python scripts/marker_runner.py --kuru-kosu [--limit N] [--redo <slug>]
```

PDF başına:

```
[1/1] PLAN: kitap
  yol: marker_dilimli
  neden: native-red (red: …); ocr (buyuk-taranmis (420 >= 100 sayfa); ram-yetersiz (bos 2.0 GB < gerekli ~9.1 GB; 420 sayfa OCR))
  cmd: "D:\kovan\.venv\Scripts\python.exe" "…\scripts\marker_dilimli.py" "…\kitap.pdf" --out "…\cleaned\kitap\kitap.md" --dilim 25
  env: VLLM_GPU_MEMORY_UTILIZATION=0.60
  env: SURYA_INFERENCE_PARALLEL=8
```

- `yol`: `native` (uygun metin, alt süreç yok), `marker_single`, `marker_dilimli`, `hata` (marker_dilimli yok) veya `ZATEN VAR` (taze md).
- `--kuru-kosu` **hiçbir dosya yazmaz** (log/md/klasör oluşturmaz), **alt süreç çalıştırmaz** (subprocess çağrısı yok); yalnız `extract_pages` (pypdf) ile native kapıyı değerlendirir, `ocr_plani` saf fonksiyonunu çağırır. Testlerde `subprocess.run`/`Popen` çağrılmadığı mock ile doğrulanır; CLI testi 105 sayfalık sentetik PDF ile `marker_dilimli` planını ve yazma olmadığını doğrular.

---

## 2. `batch_extract.py`

### 2.1 `state_buda(state, gecerli_hashler) -> (yeni_state, budanan_sayi)`

- Saf fonksiyon; girdi sözlüğünü değiştirmez. `gecerli_hashler` kümesinde olmayan anahtarları siler, `(yeni, budanan)` döndürür; `state` dict değilse `({}, 0)`.
- **`main()` başında otomatik budama:** mevcut **tüm** `cleaned/**/*.md` chunk'larının `sha1(text)[:12]` kümesi hesaplanır (`chunk_hashleri`), `st, budanan = state_buda(st, gecerli_hashler)`; `budanan > 0` ise `state_save(st)` (atomik). stdout'a her koşuda `budanan=<N>` basılır (ardından eski `chunk=… todo=… batch=…` satırı).
- **`--book` / `--limit` budamayı daraltmaz:** filtreli koşuda `gecerli_hashler` yine tüm `cleaned/` chunk'larından hesaplanır; başka kitapların state kayıtları silinmez. `--limit` ile koşarken de aynı kural geçerlidir.
- Eski davranış (batch'ler, retry, rc=2, `--petek`, `--batch-size`, `--workers`, metrikler) değişmedi; `budanan=0` satırı eklenir.

### 2.2 `--kitap <slug> --temizle`

```powershell
python scripts/batch_extract.py --petek <space> --kitap <slug> --temizle
```

`kitap_temizle(slug, space=None)` adımları:

1. **State:** `cleaned/<slug>/` altındaki mevcut `.md` dosyalarının `chunk_file` (4000/200) hash'leri hesaplanır; `extract_state.json`'da bu hash'ler silinir (`state_silinen=K`). Böylece kitap bir sonraki `batch_extract` koşusunda `todo` olur ve yeniden çıkarılır. **Diğer kitapların hash'leri ve bayat anahtarlar bu komutta silinmez** (bayatlar otomatik `state_buda`'nın işi); state dosyası yoksa/değişiklik yoksa yazılmaz.
2. **Yedek:** `graph_entities.jsonl` ve/veya `graph_edges.jsonl` varsa `outputs/logs/_graf_bak_<YYYYmmdd_HHMMSS>/` dizini oluşturulur (çakışmada `_1`, `_2` eki) ve orijinal dosyalar `shutil.copy2` ile kopyalanır.
3. **Atomik filtre:** her iki JSONL dosyasında `{"file": slug, ...}` satırları çıkarılır (`_jsonl_kitap_suz`); diğer satırlar **birebir** korunur; **bozuk JSON satırlarına dokunulmaz**. Yazım aynı dizine `tempfile.mkstemp` + `fsync` + `os.replace` ile atomiktir.
4. **Özet (stdout):** `kitap=<slug> silinen_varlik=N silinen_iliski=M state_silinen=K` (ve yedek varsa `yedek=<dizin>`).
5. **Hata durumları:** `--temizle` tek başına (kitap yok) → argparse hatası **rc=2**; `--kitap` `--temizle` olmadan → hata; geçersiz slug (`../x`, `/`, `\`) → `HATA: gecersiz kitap slug`, **rc=1**. Graf dosyaları yoksa hata yok, `silinen_* = 0`; yedek dizini oluşturulmaz, dosya yaratılmaz. `--temizle` dalı LLM/ontology yüklemeden çalışır (`llm=None` ile test edilebilir).

**Kullanım örneği (yeniden dönüştürülen kitap):**

```powershell
# 1) kitabın eski graf kayıtlarını + state hash'lerini temizle (önce yedek alır)
python scripts/batch_extract.py --petek D:\kovan\spaces\aero-control --kitap aerodynamics-for-naval-aviators --temizle
# 2) normal çıkarım (yalnız o kitabın chunk'ları todo olur; diğerleri state'te kalır)
python scripts/batch_extract.py --petek D:\kovan\spaces\aero-control --batch-size 5 --workers 6
# 3) graf_norm / kanit_sayfa / build_fact_cards / kart_sayfa / space_pack (hub akışı)
```

Varsayılan davranış (`--temizle` yok) değişmedi.

### 2.3 LLM grafı tür filtresi — 8. tur: `GRAF_KINDS` genişletildi (eski: yalnız `book`)

`load_chunks` (ve `--kitap` filtresi) cleaned md'nin klasöründeki `_meta.json` içindeki `kind`'a bakar; `_meta.json` yoksa, bozuksa veya `kind` yoksa `"book"` sayılır.
- **Eski davranış (7. tur ve öncesi):** `GRAF_KINDS = ("book",)` → `docx/xlsx/pptx/csv/html/epub/ipynb/py/repo/text/image` chunk'ları LLM grafı dışındaydı; `build_fact_cards` yalnız graftan beslendiği için bu türlerin `card`/`entity` katmanı oluşmuyordu (içerik denetimi §5.2 B1).
- **Yeni varsayılan (8. tur):** `GRAF_KINDS = ("book", "docx", "xlsx", "pptx", "csv", "html", "epub", "ipynb", "text", "image", "py", "repo")` — **binary hariç tüm içerik türleri** LLM grafına girer. `binary` katalog sayfası içerik taşımadığından dışarıda kalır. **Maliyet uyarısı:** büyük repo/kod yükünde LLM çağrı/chunk sayısı artar; eski davranışa dönmek için `KOVAN_GRAF_KINDS=book` (çalışma anında okunur; virgülle kind listesi: `KOVAN_GRAF_KINDS=book,py` yalnız book+py). Boş/geçersiz env varsayılana düşer.
- State budama (`chunk_hashleri`) ve `load_chunks` aynı `aktif_graf_kinds()` kümesini kullanır: yeni varsayılanda tüm içerik türlerinin hash'leri geçerli sayılır; `KOVAN_GRAF_KINDS=book` iken eski davranış (book dışı hash'ler budanır) geri gelir. State biçimi/anahtarları değişmedi.
- `--kitap <slug> --temizle`, tür filtresinden bağımsız olarak `_load_chunks_raw` (tüm türler) ile eski graf satırlarını/state hash'lerini temizlemeye devam eder (`binary` dahil).

---

## 3. Testler ve komutlar

```powershell
$env:PYTHONIOENCODING='utf-8'
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_gizlilik.py"       # 30 OK
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_marker_dilimli.py"  # 58 OK (38 eski + 20 yeni)
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_batch_extract.py"   # 18 OK (10 eski + 8 yeni)
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_marker_ram.py"      # 6 OK (değişmedi)
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_grinder.py"         # 29 OK (değişmedi)
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_fixes.py"           # 14 OK (done/_log_ok uyumu korundu)
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests                               # tam suite yeşil
```

- Testler GPU/LLM/ağ/gerçek OCR kullanmaz; `subprocess.run` çağrılmadığı mock ile doğrulanır; tüm sentetik dosyalar `tempfile` altındadır. Sahte anahtarlar test kodunda **parça birleştirilerek** üretilir. `.env` okunmaz/yazılmaz (alt süreç testlerinde `KOVAN_ENV_FILE` temp'te olmayan yola verilir, `KOVAN_RAM_LIMIT_BEKCI=0`).
- Tam `discover` koşusu bu yazım sırasında (diğer ajanların eklemeleriyle birlikte) **403 test OK** (~355 sn; süre makine yüküne göre değişebilir). Diğer ajanlar test ekledikçe toplam sayı değişebilir; U4'e ait dosyaların sayıları yukarıdaki gibidir.
- Gerçek space'e yazılmadı: kalibrasyon ölçümleri yalnız okuma (`D:\kovan\spaces\aero-control\cleaned` + `sources/raw`); `gizlilik_tara --kuru-kosu` gerçek space'te çalıştırıldı, `outputs/` altında rapor oluşmadı.

---

## 4. U5 entegrasyon notları (grinder / intake / Dalga C)

1. **`marker_runner.main()` çıkış kodu artık anlamlı:** başarısız/atlanamayan PDF varsa **rc=2** döner (`MARKER BITTI hata=N`). `kovan_grind.stage_convert` `run_script` sonucunu `ok=False` olarak görür; convert aşaması sessizce "tamam" demez. `--kuru-kosu` rc=0 (bilgi amaçlı plan).
2. **Dalga C 18 PDF:** kalibrasyon doğrulamasına göre 18 yeni PDF'in 18'i `native` kabul edilir (hızlı pypdf yolu; OCR tetiklenmez). `marker_runner --kuru-kosu` ile önceden plan görülebilir.
3. **5 bozuk kitap:** `aircraft-flight-dynamics-and-control`, `adaptive-control`, `nonlinear-systems`, `optimal-state-estimation`, `aeroelasticity` mevcut md'leriyle "native" sayılmaz. Bu turda verilerine dokunulmaz (Dalga C kapsamı: naval + 18 PDF); yeniden OCR 7. tur GPU gece işidir. Gelecekte bu PDF'ler `sources/raw`'da `done()` için bayat/taze ms ile karşılaşılırsa OCR yoluna (dilimli/marker_single) yönlenir.
4. **Kitap bazlı graf temizliği:** yeniden dönüştürülen bir kitap için (naval Dalga C adım 5) `batch_extract.py --kitap <slug> --temizle` çağrısı **normal `batch_extract` çıkarımından önce** yapılmalıdır. `--temizle` yalnız `graph_entities.jsonl` / `graph_edges.jsonl` ham dosyalarını temizler; `graph_*_clean.jsonl` `graf_norm.py` ile yeniden üretilir, `kanit_sayfa.py`/`kart_sayfa.py` ardından koşmalıdır (hub sırası). State'in bayat anahtarları zaten her `batch_extract` koşusunun başında `state_buda` ile budanır; `--temizle` yalnız o kitabın mevcut md hash'lerini siler.
5. **Intake — `gizlilik_tara` çağrıları (U5):**
   - dosya adı reddi: `gizlilik_tara.dosya_adi_reddi(path)` → `rejected/gizli/` (içerik okunmaz);
   - dosya ön denetimi: `gizlilik_tara.dosya_denetle(path)` → `karar=="red"` ise `rejected/on_kontrol/`, `uyarilar` (`harici-formül:…`, `html-script`) convert/intake notuna;
   - dönüştürücüler: `gizlilik_tara.redakte(metin, pii=False)` → `cleaned/`'a `sonuc["metin"]`, `redacted = sonuc["toplam"]` (`_meta.json` alanı);
   - rapor: `gizlilik_tara.rapor_yaz(space, kayitlar)` → `outputs/logs/gizlilik_raporu.csv` (`file,slug,tur,satir,adet,at`; değer yok).
   - Ayrıntı ve örnekler: `docs/gizlilik_tara.md` §7.
6. **Audit:** yayın öncesi `python scripts/gizlilik_tara.py <space> --kuru-kosu` (salt okunur, yazma yok) ve `python scripts/marker_runner.py --kuru-kosu` (salt okunur, OCR yok) çalıştırılabilir.
7. **Dokunulmayan hub dosyaları:** `kovan_grind.py`, `space_explore.py`, `space_pack.py`, `metin_donustur.py`, `ofis_donustur.py`, `kod_donustur.py` U4 tarafından değiştirilmedi; U5 bağlar.

## 5. Açık sorunlar / notlar

- **`native_kalite` eşik bandı:** `karisik_duzeltilmis` 0.0045–0.0055 aralığında yeni bir kitap geldiğinde otomatik karar sınırda kalır; `--kuru-kosu` çıktısındaki `neden` ve `docs/butunluk_duzeltmeleri.md` tablosu insan kontrolüne temel olur. Kalibrasyon 72 mevcut + 18 yeni PDF ile sınırlıdır.
- **`marker_single` zaman aşımı:** 3600 sn sabiti korundu; ≥100 sayfalık taranmış PDF'ler artık dilimliye gider, ancak RAM yeterliyken <100 sayfalık yoğun taranmış bir PDF marker_single'da yavaş kalabilir (7. tur: sayfa başına ölçekleme veya dilimliyi varsayılan yapma).
- **`--temizle` kapsamı:** Yalnız ham graf (`graph_entities.jsonl`, `graph_edges.jsonl`) ve state temizlenir; `graph_*_clean.jsonl`, `cards.jsonl`, `index/vector` girdileri temizlenmez — hub akışı `graf_norm` + yeniden indeksleme ile tutarlı hale getirir. `extract_metrics.csv` birikimli kalır (zararsız).
- **`done()` kısmi md:** Zaman aşımında taze bir kısmi md yazılırsa yalnız `mtime >= pdf.mtime` ve `size>0` ile "bitti" sayılabilir; `marker_runner` marker_single çıktısını yalnız süreç normal döndükten sonra `done()` ile kontrol eder; dilimli yolda `rc==0` şartı vardır (`rc==2` kısmi → başarısız). Gelecekte sayfa işareti tamlığı (`<!-- s.N -->` sayısı = PDF sayfası) kontrolü eklenebilir (K4 önerisi; bu tur sözleşmesi mtime+boyut).
- **`test_fixes` uyumu:** `done()` md yoksa log'daki başarılı kaydı hâlâ kabul eder (mevcut test `test_log_ok_kaydi_bitmis_sayilir`); bayat/boş md varken log'a bakılmaz. Bu bilinçli uzlaşmadır; md varsa tazelik zorunludur.

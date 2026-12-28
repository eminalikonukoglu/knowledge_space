# KOVAN Taşınabilir Paket — paketleyici, başlatıcı ve arama arayüzü

Tek komutla bir KOVAN peteğini (ör. `aero-control`) **tek klasöre** paketler: yalnız seçilen
kapsamdaki eser verisi, arama programı, iki model (`bge-m3` + `bge-reranker-v2-m3`, yalnız gerekli
dosyalar) ve standalone Python + pinli paketler. Paket **BASLAT.bat** ile açılır; kelime ve
anlamsal arama **internetsiz** çalışır. Atıflı cevap için kullanıcı `ayarlar.env` dosyasına kendi
OpenAI-uyumlu LLM anahtarını yazar (anahtar yokken yalnız arama çalışır).

İlgili dosyalar:

| Dosya | Görev |
|---|---|
| `scripts/tasinabilir_paket.py` | Paketleyici (CLI + `paket_uret()`, `paketi_dogrula()`, `kaynak_dogrula()`, `_sifre_iz_tara()`) |
| `scripts/tasinabilir_ara.py` | BASLAT.bat'ın çalıştırdığı arama arayüzü (`anlamsal_ara`, `kelime_ara`, `cevapla`, `main`; zayıf sonuç uyarısı, geniş TR→EN sözlük, VC++ dostça hata) |
| `templates/tasinabilir/BASLAT.bat` | Çift tık başlatıcı (CRLF; `@@SLUG@@` paketleyici tarafından doldurulur; `PYTHONDONTWRITEBYTECODE=1`) |
| `templates/tasinabilir/ayarlar.env` | Kullanıcı ayarları (LLM adresi/anahtarı/modeli, `KOVAN_CPU_HIZLI`) |
| `templates/tasinabilir/BENIOKU.txt` | Kısa Türkçe kullanım notu (kapsam/boyut paketleyici tarafından doldurulur; Visual C++ notu) |
| `tests/test_tasinabilir_paket.py` | Sentetik mini petek ile hızlı testler (gerçek model/uv install YOK) |
| `docs/duzeltme_paket_2026-12-24.md` | Bağımsız denetim bulguları 1-4 için yapılan düzeltmeler, kanıtlar, kalan sınırlar |

## Tek komut kullanımı

```powershell
python scripts/tasinabilir_paket.py `
  --kaynak D:\...\spaces\aero-control `
  --hedef  D:\...\tasinabilir\aero-control `
  --kapsam acik `
  --model-kaynak D:\...\models\hf `
  --dogrula
```

Seçenekler:

| Bayrak | Varsayılan | Açıklama |
|---|---|---|
| `--kaynak` | (zorunlu) | Kaynak KOVAN peteği (salt okunur; `kimlikler.json`, `index/vector/_all.*`, `index/fact_cards/cards.*`, `cleaned/` gerekir) |
| `--hedef` | (zorunlu) | Hedef paket klasörü. Doluysa `--uzerine-yaz` yoksa hata. Kaynak ile iç içe olamaz. |
| `--kapsam` | `acik` | `acik`: yalnız `kimlikler.json` → `kullanim == "acik"` eserler (paylaşım için güvenli; gerçek petekte 26 eser). `yerel`: tüm eserler (139; kişisel/belirsiz/mevcut dahil; yalnız kendi PC'niz için). |
| `--runtime` | `cpu` | `cpu` → `torch==2.7.1+cpu` (`.../whl/cpu`); `cuda` → `torch==2.7.1+cu126` (`.../whl/cu126`). GPU varsa çalışma anında otomatik CUDA kullanılır; `cpu` paketi GPU'suz makineler içindir. |
| `--model-kaynak` | `kovan_paths.hf_home()` | HF model kökü (içinde `hub/models--BAAI--bge-m3` ve `hub/models--BAAI--bge-reranker-v2-m3`). Makineye özel yol gömülü değildir; gerekirse bu bayrak verilir. |
| `--python-kaynak` | uv python dizini | Kopyalanacak standalone CPython 3.11 dizini (`python.exe` içerir). Verilmezse `%APPDATA%\uv\python\cpython-3.11.18-windows-x86_64-none` → `cpython-3.11-windows-x86_64-none` → `uv python dir` altında `cpython-3.11*` aranır. |
| `--python-kurulum` | `kopyala` | `kopyala`: `python/` kopyalanır + `uv pip install` + doğrulama. `yok`: atlanır (testler). |
| `--model-kopyala` | `kopyala` | `kopyala`: iki modelin yalnız gerekli dosyaları kopyalanır. `yok`: atlanır (testler). |
| `--kuru` | kapalı | Hiçbir şey yazmaz; kapsam sayımlarını ve boyut tahminini basar. |
| `--uzerine-yaz` | kapalı | Dolu hedefi silip baştan üretir. |
| `--dogrula` | kapalı | Üretimden sonra `paketi_dogrula()` koşar (tutarlılık + kapsam sızıntısı + şifre/yerel iz taraması + `__pycache__`/log/VC++ DLL kontrolleri); başarısızsa çıkış kodu 1. |

Çıkış kodları: `0` başarı, `1` doğrulama başarısız / beklenmeyen hata, `2` `PaketHatasi` (kullanıcıya
`hata: ...` basılır; iz yığını yok).

### Ön kontroller (hızlı hata)

- `kimlikler.json` yoksa net hata (`kapsam filtrelemesi için kimlikler.json gerekli`).
- Kaynak tutarlılığı: `_all.meta.jsonl` satır sayısı == `_all.npy` satır sayısı; `cards.jsonl`
  satır sayısı == `cards.npy` satır sayısı. Değilse:
  `kaynak petek tutarsız: ... — önce kart/indeks tazeleyin` (`PaketHatasi`, hedef oluşturulmaz).
- Kapsam içi her eserin `cleaned/<eser>/<eser>.md` dosyası var mı.
- `--model-kopyala kopyala` ise model snapshot'ları/ağırlıkları, `--python-kurulum kopyala` ise
  `python.exe` önceden çözülür; eksikse veri yazılmadan hata verilir.

## Paket yapısı

```
<hedef>/
  BASLAT.bat                (CRLF; KOVAN_* ortamları, PYTHONDONTWRITEBYTECODE=1, ayarlar.env yükleme,
                             python çağrısı, çift tıkta pause)
  BENIOKU.txt               (kısa Türkçe kullanım; kapsam notu + boyut satırı + Visual C++ notu doldurulmuş)
  ayarlar.env               (KOVAN_LLM_API_URL/API_KEY/MODEL, KOVAN_CPU_HIZLI=auto)
  runtime/
    scripts/                space_explore.py, lexical_indeks.py, ask_kovan.py, hybrid_ask.py,
                            kovan_llm.py, kovan_paths.py, tasinabilir_ara.py
                            (__pycache__ / *.pyc KOPYALANMAZ; üretim sonunda varsa silinir)
    spaces/<slug>/
      cleaned/<eser>/<eser>.md + _meta.json        (kapsam içi eserler)
      index/vector/_all.meta.jsonl, _all.npy       (kapsam içi satırlar; satır sırası korunur, dtype korunur)
      index/lexical.sqlite                         (filtreli _all.meta.jsonl'dan YENİDEN kurulur)
      index/fact_cards/cards.jsonl, cards.npy, cards.pages.tsv
      index/entity_index.tsv, index/toc.jsonl
      outputs/logs/graph_edges_clean.jsonl, graph_entities_clean.jsonl, esik_kalibrasyon.json
      kimlikler.json, config.yaml, persona.md, ontology.yaml, SPACE_GUIDE.md
      manifest.json                               (YENİ; aşağıdaki alanlar)
  models/hf/hub/models--BAAI--bge-m3/snapshots/<ad>/ + refs/main
  models/hf/hub/models--BAAI--bge-reranker-v2-m3/snapshots/<ad>/ + refs/main
  python/                   (kopyalanmış standalone CPython + site-packages + Visual C++ çalışma zamanı
                             DLL'leri: msvcp140.dll, vcruntime140.dll, vcruntime140_1.dll, ...)
<hedef>.kurulum.log         (uv pip install log'u PAKET DIŞINDA, hedefin yanında; paket içine log girmez)
```

`<slug>`, kaynak `manifest.json` → `config.yaml` → dizin adı sırasıyla belirlenir (ör. `aero-control`).

**Paket hijyeni (Q1 2026-12-24):**
- `runtime/` altına `__pycache__` / `*.pyc` girmez: runtime scriptleri tek tek kopyalanır, cpythondan
  kopyalarken `__pycache__`/`*.pyc` atlanır, `python_dogrula` ve `uv pip` `PYTHONDONTWRITEBYTECODE=1`
  ile çalışır, üretim sonunda `runtime/scripts/__pycache__` (ve varsa runtime altındaki `*.pyc`)
  silinir; `BASLAT.bat` da `PYTHONDONTWRITEBYTECODE=1` ayarlar.
- Yerel log pakete girmez: `uv pip install` log'u `runtime/paket_kurulum.log` yerine hedefin yanına
  `<hedef>.kurulum.log` yazılır (`kurulum_log_yolu(hedef)`). `cleaned/` kopyası `*.log`/`*.pyc` hariç
  tutulur. Doğrulama paketteki herhangi bir `*.log` veya `__pycache__`/`*.pyc` kalıntısını reddeder.
- Metaveri metin kopyalarında (`config.yaml`, `persona.md`, `ontology.yaml`, `SPACE_GUIDE.md`,
  `esik_kalibrasyon.json`) kapsam dışı slug'lar `kapsam-disi-eser` ile, kişisel makine yolları
  (`C:\Users\<kullanıcı>`, `D:\kovan`; JSON kaçışlı çift ters bölü dahil) `<kullanici-klasoru>` /
  `<kovan-kok>` ile değiştirilir. Gerçek petekte `esik_kalibrasyon.json` içindeki
  `"space": "D:\\kovan\\spaces\\aero-control"` alanı bu yüzden pakete sızmaz.

### Kapsam filtreleri (kapsam dışı eser hiçbir yerde kalmaz)

| Katman | Kural |
|---|---|
| `cleaned/` | Yalnız kapsam içi eser dizinleri kopyalanır. |
| `_all.meta.jsonl` + `_all.npy` | `book` kapsam içi olan satırlar; meta satırı ve npy satırı aynı indeksle seçilir (mmap + `open_memmap`, float32/float16 dtype korunur, atomik tmp+replace). |
| `cards.jsonl` + `cards.npy` | `kaynak_kitaplar` (liste) ∪ `books` (virgülle string) kümesi **tamamen** kapsam içi olan kartlar kalır; karışık kaynaklı veya kaynağı belirsiz kart düşer (kapsam dışı ad sızmasın). `cards.npy` aynı maskeyle. |
| `cards.pages.tsv` | Adı kalan kartlardan olan satırlar; `pages` alanındaki `kitap:s.sayfa` kayıtlarından kapsam dışı kitaplar çıkarılır, boş kalan satır düşer. |
| `entity_index.tsv` | `books` sütunu kapsam içi kitaplara süzülür; hiç kalmayan satır düşer. |
| `toc.jsonl` | `book` kapsam içi satırlar. |
| `graph_edges_clean.jsonl`, `graph_entities_clean.jsonl` | `file` kapsam içi VE `kitaplar` listesinin tümü kapsam içi (boşsa `kaynaklar` kitaplarına bakılır) olan kayıtlar kalır; `kaynaklar` içindeki yabancı kitap kayıtları süzülür, `kaynak_sayisi` varsa yenilenir. |
| `kimlikler.json` | `eserler` yalnız kapsam içi; `ayrilan` (sözlük/liste) kapsam içine süzülür. |
| `SPACE_GUIDE.md`, `esik_kalibrasyon.json` | Metin kopyalarındaki kapsam dışı slug'lar `kapsam-disi-eser` ile değiştirilir (ör. gerçek petekte `SPACE_GUIDE.md` bir kapsam dışı kitabı, `esik_kalibrasyon.json` `ood.sorgular[].ilk_kaynak` alanında 21 kapsam dışı kitabı anıyordu). `yerel` kapsamda değişiklik yapılmaz. |
| `persona.md`, `ontology.yaml`, `config.yaml` | Kopyalanır (kapsam dışı slug taramasına dahil). |

### `manifest.json` alanları

```json
{
  "format_version": "kovan-tasinabilir/1",
  "slug": "aero-control",
  "title": "Uçuş Kontrol ve Uçuş Dinamiği (UAV odaklı)",
  "generated_at": "2026-12-24T12:00:00",
  "generator": "tasina_paket",
  "kapsam": "acik",
  "counts": {"books": 26, "chunks": 19612, "entities": 3821, "relations": 2871, "cards": 3722},
  "sizes_mb": {"veri": 162.8, "modeller": 0.0, "python": 0.0, "toplam": 162.8},
  "kaynak_petek": "aero-control",
  "runtime": "cpu",
  "model_kopyalandi": true,
  "python_kopyalandi": true,
  "msvc_runtime": ["msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll", "msvcp140_1.dll",
                   "msvcp140_2.dll", "msvcp140_atomic_wait.dll", "msvcp140_codecvt_ids.dll",
                   "concrt140.dll", "vcomp140.dll"],
  "notes": ["..."]
}
```

- `counts`: `books` = kapsamdaki cleaned eser sayısı; `chunks` = filtreli `_all.meta` satırı;
  `entities` = filtreli `graph_entities_clean.jsonl` satırı (kaynakta dosya yoksa `null`);
  `relations` = filtreli kenar sayısı; `cards` = filtreli kart sayısı.
- `sizes_mb`: gerçek disk ölçümü (`runtime/` = veri, `models/`, `python/`, hedefin tamamı = toplam).
- `kaynak_petek`: kaynak peteğin slug'ı (yerel yol yazılmaz).
- `msvc_runtime`: `python/` içine kopyalanan Visual C++ çalışma zamanı DLL'lerinin listesi
  (`--python-kurulum yok` veya Windows dışında `[]`). Zorunlu üçlü: `msvcp140.dll`,
  `vcruntime140.dll`, `vcruntime140_1.dll`. `--dogrula` bu alanın varlığını (`manifest_alanlari`)
  ve `python_kopyalandi=true` iken DLL'lerin `python/` altında boyut > 0 olduğunu denetler.

Gerçek `aero-control` için `acik` kapsamı sayıları (Q1 2026-12-24, güncel veriyle geçici hedefe
üretim + `--dogrula` TAMAM): `books=26, chunks=19612, entities=3821, relations=2871, cards=3722`,
veri 162,8 MB, lexical 31,9 MB. (Önceki 24 Aralık sabahı ölçümü: chunks=19206, entities=1656,
relations=1316, cards=1608 — OCR tazeleme sonrası artmıştır.)

## Model staging (safetensors tercih edilir)

- Kaynak: `--model-kaynak` yoksa `kovan_paths.hf_home()`. `hub/models--<org>--<ad>/snapshots/` altındaki
  snapshot'lar `(model.safetensors var mı, config.json var mı, pytorch_model.bin var mı, dosya sayısı,
  boyut)` sırasına göre dizilir.
- **bge-m3**: gerçek kurulumda iki snapshot vardır — `5617a9f...` (config/tokenizer + `pytorch_model.bin`)
  ve `9a0624b...` (yalnız `model.safetensors`). Paketleyici önce `model.safetensors` içeren snapshot'ı
  birincil seçer, diğer dosyaları (config/tokenizer/modules/1_Pooling/colbert/sparse) ikinci snapshot'tan
  tamamlar; sonuçta tek hedef snapshot adı `paket` olur ve `refs/main` içine `paket` yazılır. Böylece
  CPU'da hızlı yüklenen safetensors kullanılır, `pytorch_model.bin` kopyalanmaz.
- Kopyalanan bge-m3 dosyaları (varsa): `model.safetensors`, `config.json`,
  `config_sentence_transformers.json`, `modules.json`, `sentence_bert_config.json`,
  `special_tokens_map.json`, `tokenizer.json`, `tokenizer_config.json`, `sentencepiece.bpe.model`,
  `1_Pooling/config.json`, `colbert_linear.pt`, `sparse_linear.pt`. `onnx/`, `imgs/`, resimler,
  `README.md`, `.gitattributes` kopyalanmaz. Zorunlu: ağırlık + `config.json` + `modules.json` +
  `tokenizer.json`.
- **bge-reranker-v2-m3**: tek snapshot (`953dc6f...`) → aynı snapshot adı korunur; kopyalananlar:
  `model.safetensors`, `config.json`, `sentencepiece.bpe.model`, `special_tokens_map.json`,
  `tokenizer.json`, `tokenizer_config.json` (+ varsa `config_sentence_transformers.json`).
  Zorunlu: ağırlık + `config.json` + `tokenizer.json`.
- Hiçbir snapshot'ta `model.safetensors` yoksa `pytorch_model.bin`'e düşülür ve rapora uyarı eklenir.
- Her kopyalanan dosya için boyut > 0 ve kaynak boyutla eşitlik doğrulanır. Hedef `refs/main` dosyası
  yazıldığı için `kovan_paths.resolve_model_dir("BAAI/bge-m3")` paket içindeki snapshot'ı bulur.
- `--model-kopyala yok` → bu adım atlanır (`models/` oluşmaz, manifest `model_kopyalandi=false`).

## Python kurulumu (standalone CPython + uv)

1. `--python-kaynak` verilmezse uv python dizini aranır (yukarıdaki sıra); bulunamazsa net hata
   (`--python-kaynak verin veya --python-kurulum yok kullanın`).
2. Dizin `<hedef>/python` altına kopyalanır (`__pycache__`, `.temp`, `*.pyc`, `*.pyo` hariç).
   Ardından **Windows'ta Visual C++ çalışma zamanı DLL'leri** `System32`'den `python/` içine
   (python.exe'nin yanına) kopyalanır (`msvc_runtime_kopyala`): `msvcp140.dll`, `vcruntime140.dll`,
   `vcruntime140_1.dll`, `msvcp140_1.dll`, `msvcp140_2.dll`, `msvcp140_atomic_wait.dll`,
   `msvcp140_codecvt_ids.dll`, `concrt140.dll`, `vcomp140.dll` (kaynakta olmayanlar atlanır; Windows
   dışında boş liste). Neden: `torch/lib/*.dll` (`c10.dll`, `torch_cpu.dll`, `torch_python.dll`)
   `MSVCP140.dll` / `VCRUNTIME140.dll` / `VCRUNTIME140_1.dll` ister; Windows DLL arama sırasında
   uygulama dizini (python.exe'nin bulunduğu `python/`) ilk sıradadır, hedef PC'de VC++ 2015-2022 x64
   Redistributable kurulu olmasa da torch yüklenir. Kopyalananlar `manifest.msvc_runtime` alanına
   yazılır. Zorunlu üçlü System32'de bulunamazsa rapora uyarı eklenir (hedef PC'de `vc_redist` gerekir).
3. Paketler `uv` ile kurulur (uv PATH'te yoksa net hata):

```
uv pip install --python <hedef>/python/python.exe --break-system-packages ^
  --index-strategy unsafe-best-match ^
  --extra-index-url https://download.pytorch.org/whl/cpu ^
  torch==2.7.1+cpu transformers==5.24.1 tokenizers==0.23.3 safetensors==0.8.0 ^
  huggingface-hub==1.33.0 sentence-transformers==6.3.0 numpy==2.4.6 scipy==1.17.1 ^
  scikit-learn==1.9.1 narwhals==2.31.0 PyYAML==6.0.5 tqdm==4.70.2 Pillow==13.0.0 ^
  filelock==4.6.1 packaging==26.4 typing-extensions==4.16.0 regex==2026.12.10 ^
  requests==2.34.2 python-dotenv==1.2.4 joblib==1.6.0 threadpoolctl==3.8.0
```

`--runtime cuda` için `--extra-index-url https://download.pytorch.org/whl/cu126` ve
`torch==2.7.1+cu126` kullanılır. `--break-system-packages` zorunludur: uv'nin standalone Python'u
`EXTERNALLY-MANAGED` işaretlidir (standart `uv pip install --python` bu yüzden reddeder; bu worktree'de
küçük bir deneme paketiyle doğrulandı). `scikit-learn` listede vardır çünkü `sentence-transformers 6.3.0`
`scikit-learn>=1.1.0` ve `narwhals>=2.0.1` ister. Kalan bağımlılıklar (sympy, networkx, jinja2, fsspec,
typer, rich, httpx, hf-xet, ...) uv tarafından otomatik çözülür. `uv` çıktısı **paket dışına**,
hedefin yanındaki `<hedef>.kurulum.log` dosyasına yazılır (`kurulum_log_yolu(hedef)`; paket içinde
`runtime/paket_kurulum.log` oluşmaz). `uv pip` `PYTHONDONTWRITEBYTECODE=1` ortamıyla çağrılır.
Zaman aşımı 3600 sn.

4. Doğrulama: `<hedef>/python/python.exe -c "<kod>"` ile `sqlite3` (FTS5 sanal tablo denemesi), `torch`,
   `transformers`, `sentence_transformers`, `yaml`, `numpy`, `dotenv` içe aktarılır; sonuç JSON olarak
   okunur (`PYTHONDONTWRITEBYTECODE=1`, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` ortamıyla; pyc
   yazılmaz). İçe aktarma hatası veya **FTS5 yoksa** `PaketHatasi` (lexical arama çalışmaz). Bu makinede
   standalone CPython 3.11.18 + SQLite 3.54.1 FTS5 destekli (denendi). Doğrulama çıktısı raporda ve
   `manifest` dışı özet satırda (`torch sürümü, cuda=false, FTS5=var, VC++ DLL 9/9`) görünür.
   Python adımından sonra `_runtime_pycache_temizle(hedef)` runtime altındaki olası `__pycache__` /
   `*.pyc` kalıntılarını siler.
5. `--python-kurulum yok` → kopyalama/kurulum/doğrulama atlanır (testler ve hızlı veri denemeleri).

## BASLAT.bat / ayarlar.env / BENIOKU.txt

- `templates/tasinabilir/BASLAT.bat` (CRLF, ASCII): `@echo off`, `chcp 65001 >nul`, `setlocal`,
  `cd /d "%~dp0"`; `KOVAN_HOME=%~dp0runtime`, `KOVAN_SPACES_DIR=%~dp0runtime\spaces`,
  `KOVAN_SPACE=%~dp0runtime\spaces\<slug>`, `KOVAN_MODELS_DIR=%~dp0models\hf`,
  `KOVAN_ENV_FILE=%~dp0ayarlar.env`, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `PYTHONUTF8=1`,
  `PYTHONIOENCODING=utf-8`, `PYTHONDONTWRITEBYTECODE=1` (hedef PC'de de `runtime/scripts/__pycache__`
  oluşmaz). Ardından `ayarlar.env` satır satır yüklenir
  (`for /f "usebackq eol=# tokens=1,* delims==" ... set "%%A=%%B"`; boş değerler atlanır, mevcut ortamı
  ezmez), `"%~dp0python\python.exe" "%~dp0runtime\scripts\tasinabilir_ara.py" %*` çalıştırılır.
  Argümansız (çift tık) çalıştırmada çıkışta `pause` bekler. `python\python.exe` yoksa Türkçe hata basar.
  Paketleyici `@@SLUG@@` yerine petek slug'ını yazar ve satır sonlarını CRLF'e normalize eder.
- `templates/tasinabilir/ayarlar.env`: yorum başlığı + `KOVAN_LLM_API_URL=`, `KOVAN_LLM_API_KEY=`,
  `KOVAN_LLM_MODEL=`, `KOVAN_CPU_HIZLI=auto`. Kullanıcı anahtarını buraya yazar ve BASLAT.bat'ı yeniden açar.
- `templates/tasinabilir/BENIOKU.txt`: ne olduğu, çalıştırma, komutlar (`:yardim`, `:kitaplar`, `:q`),
  internetsiz arama (geniş TR→EN sözlük + zayıf sonuç uyarısı notu), **Windows çalışma zamanı
  (Visual C++)** bölümü: "gerekli Visual C++ çalışma zamanı DLL'leri (`msvcp140.dll`,
  `vcruntime140.dll`, `vcruntime140_1.dll` vb.) pakete gömülüdür (`python/`); yine de DLL hatası
  alırsanız Microsoft Visual C++ 2015-2022 x64 Redistributable kurun:
  https://aka.ms/vs/17/release/vc_redist.x64.exe", atıflı cevap için `ayarlar.env`'e
  `KOVAN_LLM_API_KEY=<kendi API anahtarınız>` (yer tutucu; örnek/gerçek parola yok), kapsam/lisans notu
  (`@@KAPSAM_NOTU@@`), GPU/CPU notu ve boyut (`@@BOYUT@@`). Paketleyici bu yer tutucuları doldurur.
  Şablonlar `--dogrula` şifre/yerel iz taramasından temiz geçer (bkz. aşağıdaki desenler).

## Arama arayüzü (`tasinabilir_ara.py`)

Açılışta `HF_HUB_OFFLINE=1` / `TRANSFORMERS_OFFLINE=1` varsayılan atanır; `kovan_paths` dışındaki
modüller tembel yüklenir (başlık hemen görünür, modeller ilk sorguda yüklenir). `KOVAN_ENV_FILE`
ayarlıysa `ayarlar.env` dotenv ile de yüklenir (BASLAT zaten ortamı doldurur).

Başlık:

```
================================================================
KOVAN taşınabilir arama — <başlık> (<slug>)
Eser: 26 · Chunk: 19.206 · Mod: CPU hızlı mod | CPU | GPU (CUDA)
LLM: LLM anahtarı yok — yalnız arama (atıflı cevap için ayarlar.env'e KOVAN_LLM_API_KEY yazın)
     veya: harici LLM: <KOVAN_LLM_MODEL>
Soru yazın (:yardim, :kitaplar, :q)
================================================================
```

- Mod: `kp.device() == "cuda"` → `GPU (CUDA)`; değilse `kp.cpu_hizli()` (yoksa varsayılan `True`) →
  `CPU hızlı mod` / `CPU`. Sayılar `manifest.json` `counts` alanından gelir.
- `anlamsal_ara(soru, k=5)`: `ask_kovan.emb_model()` sorgu vektörü, `_all.npy` (mmap) @ qv, ilk `cand`
  aday (`CPU hızlı modda ask_kovan.CAND_CPU_HIZLI` varsa o, yoksa 12; normal 24; `k > cand` ise `k`),
  `ask_kovan.rerank_model()` + `ask_kovan.rerank_puanla(rr, soru, metinler)` → en iyi `k`
  `(meta, rr_skor)`. **Kimlik filtresi uygulanmaz** (`ask_kovan.retrieve` kullanılmaz; paket kapsamı
  zaten süzülmüştür, `yerel` kapsamda kişisel eserler yerel aramada görünür).
  `ak.emb_model()` / `ak.rerank_model()` çağrıları `try/except (ImportError, OSError)` ile sarılıdır:
  PyTorch/VC++ DLL sorununda `RuntimeError("PyTorch yüklenemedi — Visual C++ 2015-2022 x64
  Redistributable eksik olabilir (https://aka.ms/vs/17/release/vc_redist.x64.exe). Ayrıntı: <e>")`
  fırlatır. `yerel_arama_metni` bunu yakalayıp traceback'siz uyarı basar, kelime araması yine çalışır
  (`--tek` ve REPL aynı).
- `kelime_ara(soru, k=5)`: terimler = `lexical_indeks._tokens(soru)` + `TR_EN_KISA` çevirisi
  (`ceviri_terimleri_kisa`); `lexical_indeks.ara(space, terimler, k)`; db yoksa
  `lexical_indeks.kur(space)` denenir, hâlâ yoksa uyarı; sonuç `(bm25, meta)` azalan sırada.
  **`TR_EN_KISA` (Q1 2026-12-24): 253 terim** (227 tek kelime + 26 çok kelimeli ifade): uçuş dinamiği,
  aerodinamik, kontrol, kestirim, helikopter, robotik, yapı/malzeme, optimizasyon alanları.
  Eşleşme kuralları (`_tr_kok_eslesir` / `_tr_en_esle`): (i) tam eşleşme (`uçak→aircraft`);
  (ii) ≥4 harfli anahtarda önek, fazlalık ≤4 harf (`otorotasyonu→otorotasyon`, `denetiminin→denetim`);
  (iii) Türkçe ünsüz yumuşaması k→g / p→b / t→d / ç→c (`kararlılığı` fold `kararliligi` →
  `kararlilik`→stability; `kanatçığı` fold `kanatcigi` → `kanatcik`→aileron); (iv) birden fazla anahtar
  eşleşirse **en uzunu** seçilir (`kanatcigi` → aileron, kanat/wing değil). 3 harfli anahtarlar
  (`hiz`, `aci`, `guc`, `iha`, `pil`, `jet`) yalnız tam eşleşir (`hizmet` → velocity değil).
  Çok kelimeli ifadeler token dizisinde ardışık eşlenir: `hücum açısı→angle attack`,
  `sinir katmanı→boundary layer`, `doğrusal olmayan→nonlinear`, `geri besleme→feedback`,
  `ileri besleme→feedforward`, `durum uzayı→state space`, `durum kestirimi→state estimation`,
  `en iyi→optimal`, `kararlılık payı→stability margin`, `faz payı→phase margin`,
  `kazanç payı→gain margin`, `kanat profili→airfoil`, `ağırlık merkezi→center gravity`,
  `yapay sinir ağı→neural network`, `makine öğrenmesi→machine learning`, `yörünge takibi→trajectory
  tracking`, `yörünge planlama→trajectory planning`, `yer istasyonu→ground station`, ...
  Örnekler: `otorotasyon nedir?` → `["otorotasyon","nedir","autorotation"]`; gerçek korpusta ilk sonuç
  `faa-hfh-helicopter-flying-handbook s.142-142` ("Autorotation with Turns", bm25 10.06) oldu;
  `kanatçığı nedir?` → aileron sayfaları; `hücum açısı nedir?` → angle of attack sayfaları.
- Sunum: her sonuç iki satır — `[S1] kitap-slug · s.<p0>-<p1> · skor <rr>` / `[L1] ... · bm25 <skor>`
  ve altında tek satıra sıkıştırılmış ~240 karakterlik metin (uzunsa `…`). Sonuç yoksa
  `sonuç bulunamadı` + öneri.
- **Zayıf sonuç uyarısı (Q1):** eşik `<space>/outputs/logs/esik_kalibrasyon.json` içindeki
  `onerilen_esik` (0<x<1; dosya yok/geçersizse `ZAYIF_ESIK_VARSAYILAN = 0.33`; `zayif_esik()`).
  Anlamsal sonuçların en iyi skoru eşiğin altındaysa (veya sonuç yoksa) görünür uyarı basılır:
  `UYARI: anlamsal sonuçlar zayıf (en iyi skor 0.00 < eşik 0.33) — bu sonuçlar ilgisiz olabilir;
  İngilizce anahtar kelimelerle kelime aramasını deneyin ya da ayarlar.env'e LLM anahtarı girip atıflı
  cevap alın.` Eşiğin altındaki her satırda skorun yanına `(zayıf)` eklenir (`skor 0.00 (zayıf)`).
  Sonuç yoksa: `UYARI: anlamsal sonuç yok (eşik 0.33) — <aynı öneri>`. `--tek` ve REPL aynı yolu
  kullanır; LLM anahtarı varsa atıflı cevap yolu zayıf semantikte de çalışır (yerel uyarı yine görünür).
- LLM anahtarı varsa (ve `--llm-yok` değilse): önce yerel sonuçlar basılır, sonra
  `hybrid_ask.ask_hibrit(soru, root=space)` çağrılır; `etiket`, cevap metni, `[Kaynaklar]` (`sources`
  veya `sources_note`), varsa `motor_uyari` / `uyari` / `lexical_uyari` yazılır.
  - `HATA-LLM` → etiket + `LLM hatası: <hata> — yalnız yerel arama sonuçları yukarıda`.
  - `KOVAN-ret` → etiket + ret metni + kaynak notu + `(kaynak yetersiz — yerel arama sonuçları yukarıda)`.
  - `ask_hibrit` beklenmeyen hata fırlatırsa `hata: LLM cevabı alınamadı: ... — yalnız yerel arama
    sonuçları yukarıda` (yerel sonuçlar korunur).
- Etkileşim: `Soru> ` istemi; `:yardim`, `:kitaplar` (cleaned + kimliklerden başlık/kullanım etiketiyle
  eser listesi), `:q` / `q` / `çık` / `exit` / EOF → çıkış; bilinmeyen `:komut` uyarısı; beklenmeyen
  hatada `hata: ...` basıp devam eder. `--tek "soru"` tek sorgu (etkileşimsiz, çıkış kodu 0),
  `--k N` (varsayılan 5), `--llm-yok` (anahtar olsa da cevap üretme).
- Test edilebilirlik: `anlamsal_ara`, `kelime_ara`, `cevapla`, `hibrit_sonuc_metni`, `main(argv, girdi,
  cikti)` modül düzeyindedir; testler `unittest.mock` ile model/hibrit fonksiyonlarını değiştirir.

## Boyut beklentisi

Ölçülen/tahmin edilen (gerçek `aero-control`, 1 MB = 1.048.576 bayt):

| Bileşen | `acik` (26 eser) | `yerel` (139 eser) | Not |
|---|---|---|---|
| Veri (`runtime/`) | ~152,7 MB (ölçüldü) | ~1.072,9 MB (ölçüldü) | acik: cleaned 18,9 + meta 20,6 + vektör 75,0 + lexical 32,0 + kart 4,2 + graf 1,4 MB. yerel: cleaned 86 + vektör 356 + lexical 137,2 + meta 94 + kartlar 81+234 + graf 100+ MB |
| Modeller | ~4.376 MB | ~4.376 MB | bge-m3 2.189 MB (12 dosya) + reranker 2.187 MB (6 dosya); diskte ~4,55 GB (10^9 bayt) |
| Python (`cpu`) | ~1,1 GB | ~1,1 GB | standalone CPython ~72 MB + torch 2.7.1+cpu (tekerlek 216 MB; kurulu ~0,6 GB) + diğer paketler ~0,4 GB |
| Python (`cuda`) | ~5,3 GB | ~5,3 GB | venv'de torch 2.7.1+cu126 = 4.755 MB + diğerleri; cpu'ya göre ~+4,2 GB |
| **Toplam (`cpu`)** | **~5,7 GB** | **~6,6 GB** | hedef aralık: cpu ~6,5–7,5 GB (yerel kapsam); acik kapsam veri küçük olduğu için ~5,5–6 GB |
| **Toplam (`cuda`)** | ~9,9 GB | ~10,8 GB | cuda'da torch ~+4 GB |

Kuru çalışma tahmini: `acik`: veri 152,0 MB · modeller 4.376,0 MB · python 1.121,9 MB · toplam ~5.650 MB
(≈ 5,5 GB). Gerçek petekle `--model-kopyala yok --python-kurulum yok` üretimi (bu worktree'de denendi):
`acik` → eser=26, chunk=19.206, kart=1.608, ilişki=1.316, varlık=1.656, veri 152,7 MB, lexical 32,0 MB,
`--dogrula` TAMAM; `yerel` → eser=139, chunk=86.835, kart=114.179, ilişki=87.984, varlık=116.758,
veri 1.072,9 MB, lexical 137,2 MB, `--dogrula` TAMAM. Gerçek kurulumdan sonra `manifest.sizes_mb`
gerçek disk ölçümünü taşır.

## `--dogrula` kontrolleri

`paketi_dogrula(hedef, kaynak=None)` şunları kontrol eder (rapor: `kontroller`, `hatalar`, `tamam`):

1. `runtime/spaces/` altında tek petek (`config.yaml` var).
2. `manifest.json` zorunlu alanları, `generator == "tasina_paket"`, `kapsam` geçerli.
3. `kimlikler.json` eserleri; `acik` kapsamda hepsi `kullanim == "acik"`.
4. `cleaned/` dizinleri == kapsam eserleri ve her eserin `<eser>.md` dosyası var.
5. `_all.meta.jsonl` satır sayısı == `_all.npy` satır sayısı; meta `book` değerleri kapsam içi.
6. `index/lexical.sqlite` var; `chunks` tablosu satır sayısı == meta satırı == `meta.chunk`;
   `lexical.db_hazir_mi` (kaynak imzası güncel).
7. `cards.jsonl` satır sayısı == `cards.npy` satır sayısı; her kartın `kaynak_kitaplar`/`books` ve
   `kaynaklar[].book` değerleri kapsam içi. `cards.pages.tsv` sayfa kitap referansları kapsam içi.
   `entity_index.tsv` `books` sütunu, `toc.jsonl` `book` alanı, graf `file` / `kitaplar` /
   `kaynaklar[].book` alanları kapsam içi (yapısal denetim).
8. `manifest.counts` diskteki ölçümlerle (books, chunks, cards, relations, entities) birebir aynı.
9. **Kapsam dışı slug sızıntısı yok**: kaynak `kimlikler.json`'daki kapsam dışı slug'lar paketteki
   metin/metadata dosyalarında (manifest, kimlikler, config, persona, ontology, SPACE_GUIDE,
   esik_kalibrasyon, cleaned `_meta.json`, runtime scriptleri, BASLAT/BENIOKU/ayarlar.env) ve
   `runtime/` altındaki dosya/dizin adlarında aranır. Kitap düz metni taşıyan alanlar (`_all.meta`
   `text`, `cards` `text`, `entity_index` `desc`, `toc` `title`, graf `evidence`/`kanitlar`, cleaned
   `.md`) ham taranmaz; bunların kitap referansları yukarıdaki yapısal denetimlerle doğrulanır.
   Gerekçe: gerçek petekte kapsam içi kitapların metninde `aeroelasticity` ve `convex-optimization`
   kelimeleri geçiyor (kapsam dışı kitapların slug'larıyla aynı sıradan kelimeler); ham tarama yanlış
   pozitif verirdi. Metadata kopyalarında (SPACE_GUIDE.md, esik_kalibrasyon.json) kapsam dışı slug'lar
   paketleme sırasında `kapsam-disi-eser` ile değiştirildiği için ham tarama temiz geçer.
10. **Şifre / yerel iz sızıntısı yok (`sifre_yerel_iz_yok`):** `_sifre_iz_tara(hedef)` kökteki
    `*.txt`/`*.bat`/`*.env` dosyalarını, `runtime/` altındaki tüm metin uzantılarını (`*.py`, `*.json`,
    `*.jsonl`, `*.md`, `*.yaml`, `*.tsv`, `*.log`, ... — scripts, templates, manifest, kimlikler,
    config, SPACE_GUIDE/persona/ontology, graf/esik, cleaned `*.md` + `_meta.json`) ve `python/`
    kökündeki metin/`*.pyc` dosyalarını tarar. Desenler (`SIFRE_IZ_DESENLERI`):
    `test123` (büyük/küçük harf duyarsız), `OPENCODE_PASSWORD=`, `KOVAN_GATEWAY_PASSWORD=`,
    **dolu** `KOVAN_LLM_API_KEY=<değer>` (boş / `...` / `<...>` yer tutucu değil), `C:\Users\…`
    (tek veya JSON kaçışlı çift ters bölü, `/` dahil), `D:\kovan`, kullanıcı adı `108097`,
    JSON `"password": "<6+ karakter>"` ve bu PC'nin bilinen sırları (`~/.local/state/ivmex/service.json`
    `password` alanı, `kovan_paths.env_files()` `.env` içindeki parola/anahtar değerleri; değer ≥6
    karakter). `runtime/` altındaki ikili dosyalarda (npy, sqlite vb.) ve `python/` kökündeki
    `*.pyc`'lerde ayrıca `test123` **bayt dizisi** aranır. Bulunursa hata `dosya: desen, ...`
    biçiminde listelenir; **sır değeri rapora yazılmaz**. Üretim sonunda da aynı tarama koşar; sızıntı
    varsa `PaketHatasi` fırlatılır. `models/` ve `python/` site-packages taranmaz.
11. **`__pycache__` / `*.pyc` yok (`pycache_yok`):** `runtime/` altında `__pycache__` dizini veya
    `*.pyc`/`*.pyo` dosyası bulunmamalı; üretim sonunda `_runtime_pycache_temizle(hedef)` temizler.
12. **Yerel log yok (`yerel_log_yok`):** `runtime/` altında ve paket kökünde `*.log`
    (`paket_kurulum.log`, `run.log` vb.) bulunmamalı; kurulum log'u `<hedef>.kurulum.log` olarak paket
    dışına yazılır.
13. **Visual C++ çalışma zamanı DLL'leri (`msvc_runtime_dll`):** `manifest.python_kopyalandi == true`
    ve Windows'ta `python/msvcp140.dll`, `python/vcruntime140.dll`, `python/vcruntime140_1.dll`
    dosyaları var ve boyut > 0 olmalı (`--python-kurulum yok` ise kontrol atlanır, rapor "atlandı" der).
14. **Lexical tazelik (`lexical_guncel`):** `lexical_indeks.db_hazir_mi(petek)` her zaman `True`
    döndürmeli; `False` veya istisna doğrulama hatasıdır.

Doğrulama başarısızsa CLI raporunda `doğrulama: BAŞARISIZ` ve hatalar listelenir; çıkış kodu 1.
Gerçek `aero-control` `acik` kapsamıyla geçici hedefe üretimde Q1 sonrası doğrulama **23 kontrol**
ile TAMAM verdi (2026-12-24).

## Tazelik, CPU hızlı mod, LLM (P1/P2 arayüzleri)

- **İçerik imzası (P1)**: paketleyici hedef petekte `lexical_indeks.kur(hedef_petek, sessiz=True,
  zorla=True)` çağırır. `lexical_indeks.py` içerik-tabanlı imza ile güncellendiğinde (P1 dalı) hedef
  `lexical.sqlite` `kaynak_imza` alanında dosya adı+boyut+mtime yerine meta içeriğinin imzasını taşır;
  `paketi_dogrula` `lexical_guncel` kontrolünü `lexical_indeks.db_hazir_mi(petek)` üzerinden yapar ve
  merge sonrası içerik imzası geçerli olur. `hybrid_ask.ask_hibrit` dönüşündeki `lexical_uyari` alanı
  varsa arayüz ekrana basar.
- **CPU hızlı mod (P2)**: `kovan_paths.cpu_hizli()` varsa arayüz başlıkta `CPU hızlı mod`/`CPU` seçer ve
  `anlamsal_ara` aday sayısını `ask_kovan.CAND_CPU_HIZLI` (varsa; yoksa 12) ile sınırlar; normal modda
  24 aday. `ask_kovan.py` bu worktree tabanında `CAND_CPU_HIZLI` tanımlamıyorsa `getattr` varsayılanı
  kullanılır; `kovan_paths.cpu_hizli` yoksa başlık varsayılanı `CPU hızlı mod`'dur (merge sonrası gerçek
  değer gelir).
- **Harici LLM (P2)**: `kovan_llm.py` `KOVAN_LLM_API_KEY`, `KOVAN_LLM_API_URL`, `KOVAN_LLM_MODEL`
  ortam değişkenleriyle OpenAI-uyumlu uç noktaya gider; `ayarlar.env` bu değişkenleri taşır ve
  BASLAT.bat yükler. Arayüz anahtar durumunu bu değişkenden okur; cevap üretimini değiştirmeden
  `hybrid_ask.ask_hibrit`'e devreder.

## Sınırlar

- **Windows x64** hedeflenir (standalone CPython `.exe`, BASLAT.bat, `uv` Windows tekerlekleri).
- **İnternet yalnız paket üretiminde gerekir** (`uv pip install` PyPI + PyTorch indeksi; modeller ve
  Python kaynağı yerelde hazır olmalıdır). Paket hedefte internetsiz çalışır; yalnız atıflı LLM cevabı
  (kullanıcı anahtar girdiyse) internet ister.
- `yerel` kapsamda kişisel/belirsiz eserler pakette ve yerel aramada görünür; cevap üretimi
  (`ask_kovan`/`hybrid_ask`) bunları `kimlikler.json` üzerinden ayrıca filtreler. Paylaşım için
  varsayılan `acik` kapsamı kullanılmalıdır.
- Tek petek / tek slug: hedef `runtime/spaces/<slug>` tek petek içerir.
- `--kapsam acik` yalnız `kimlikler.json` doğru sınıflandırılmışsa güvenlidir; kaynak peteğin
  `kimlikler.json`'ı yoksa paketleyici hata verir.
- Gerçek model kopyalama (~4,3 GB) ve `uv pip install` (torch indirmesi) paketleyici çalışırken zaman
  alır; testlerde bu adımlar `--model-kopyala yok --python-kurulum yok` ile atlanır.
- `graph_entities_clean.jsonl` kaynakta yoksa `manifest.counts.entities = null` olur.
- **Visual C++ DLL'leri temiz bir Windows PC'de gerçekten denenmedi** (bu geliştirme makinesinde
  System32'de VC++ 2015-2022 runtime zaten kurulu). `python/` içine gömülen DLL'ler (msvcp140,
  vcruntime140, vcruntime140_1 vb.) torch'un bağımlılıklarını uygulama dizininden karşılar; yine de
  eski Windows sürümlerinde veya farklı bir DLL bağımlılığında hata görülürse Microsoft Visual C++
  2015-2022 x64 Redistributable kurulmalıdır: https://aka.ms/vs/17/release/vc_redist.x64.exe
  (`tasinabilir_ara.py` bu durumda traceback yerine bu adresi içeren net mesaj basar, kelime araması
  çalışmaya devam eder).
- **Git geçmişi:** Eski commit'lerde kaldırılan şifre örneği geçmişte durur; geçmiş temizliği
  (force-push) ve yerel `.env` parola değişimi ayrı kullanıcı kararıdır (bkz.
  `docs/duzeltme_paket_2026-12-24.md`).

## Testler

```powershell
# yalnız bu paketin testleri (hızlı; sentetik mini petek, model/uv install YOK)
python -m unittest discover -s tests -p "test_tasinabilir_paket.py"

# taşınabilirlik (gömülü yol taraması, kovan_paths, py_compile, ask_kovan import)
python -m unittest discover -s tests -p "test_portability.py"
```

`test_tasinabilir_paket.py` kapsamı (**45 test**): şablon içerikleri/CRLF (`PYTHONDONTWRITEBYTECODE=1`
dahil), BENIOKU Visual C++ notu + yer tutucu anahtar, şablonlarda şifre/yerel iz yok; `acik` kapsam
filtreleri (cleaned, meta/npy satır sırası ve değerleri, kartlar [karışık kart düşer], pages,
entity_index, toc, graf [karışık kenar düşer, yabancı kaynak temizlenir], kimlikler, lexical.sqlite +
arama, metin temizleme [kapsam dışı slug + yerel yol nötrleştirme, esik_kalibrasyon.json `space` alanı],
manifest [`msvc_runtime` boş liste], render edilmiş şablonlar, sızıntı taraması); `yerel` kapsam;
`--kuru`; tutarsız kaynak (`cards.npy` / `_all.meta.jsonl`) → `PaketHatasi`; dolu hedef +
`--uzerine-yaz`; `kimlikler.json` yokluğu; iç içe hedef; `--dogrula` bozuk senaryoları (kapsam sızıntısı,
counts, lexical silme, fazla cleaned, meta'da kapsam dışı book, grafta kapsam dışı kaynak);
model kopyalama (sentetik HF cache: safetensors snapshot seçimi, `refs/main`, `kovan_paths` çözümü);
`uv pip` komut kurgusu (cpu/cuda); `python_kaynak_bul`; **şifre/yerel iz taraması**: `_metin_sizinti_desenleri`
birim testi (test123, OPENCODE_PASSWORD=, KOVAN_GATEWAY_PASSWORD=, dolu/boş/yer tutucu KOVAN_LLM_API_KEY,
C:\Users, D:\kovan [tek/çift ters bölü], 108097, JSON password, yerel sır), temiz paket geçer; BENIOKU'ya
`test123` → hata; ayarlar.env'e dolu anahtar → hata; manifest'e yol+kullanıcı adı → hata; SPACE_GUIDE'a
dinamik service.json sırrı → hata (sır rapora yazılmaz); üretim sonu sızıntı → `PaketHatasi`;
**üretim temizliği**: `lexical.kur` sırasında oluşturulan `runtime/scripts/__pycache__` + `*.pyc`
üretim sonunda silinir; sonradan konan `__pycache__/kovan_llm.cpython-311.pyc` (içinde `test123` baytı)
→ `pycache_yok` + `sifre_yerel_iz_yok`; `runtime/paket_kurulum.log` ve `run.log` → `yerel_log_yok`;
`kurulum_log_yolu` paket dışında (`<hedef>.kurulum.log`); **python kopyalama (Windows)**: sahte python
kaynağı + sahte uv/doğrulama ile log paket dışında, pakette `.log`/`.pyc` yok, `PYTHONDONTWRITEBYTECODE=1`
env, `msvc_runtime` manifest + `python/` içinde msvcp140/vcruntime140/vcruntime140_1 DLL'leri (boyut>0),
DLL silinince `msvc_runtime_dll` hatası, manifest alanı silinince şema hatası;
TR→EN geniş sözlük (150-260 terim, 253), morfoloji (`otorotasyonu`, `kararlılığı`, `kanatçığı`,
`kanatçıkların`, `denetiminin`, `uçak`), çok kelimeli ifadeler, kısa kök yanlış pozitif koruması;
`kelime_ara` gerçek sentetik lexical.sqlite, db yoksa yeniden kurma ve `otorotasyon nedir?` sentetik
petekte ilk sırada autorotation dokümanı; `anlamsal_ara` sahte modelle (kimlik filtresi yok, cand 12/24);
**zayıf sonuç uyarısı**: `zayif_esik` JSON/varsayılan, 0.0 skorlar → `UYARI` + `(zayıf)`, 0.9 skorlar →
uyarı yok, eşik JSON'dan 0.77 okununca 0.50 zayıf/0.90 değil, boş sonuç uyarısı, `--tek` ve REPL aynı,
LLM yolu zayıf semantikte de çalışır; **VC++ dostça hata**: `emb_model`/`rerank_model` OSError →
RuntimeError VC++ mesajı; `main --tek` ve REPL'de traceback yok, mesaj + `[L1]` kelime sonuçları var;
`cevapla` (anahtarsız, native, HATA-LLM, KOVAN-ret, istisna, `--llm-yok`, boş sonuç önerisi); başlık
mod/LLM varyantları; `--tek`; REPL (`:yardim`, `:kitaplar`, bilinmeyen komut, `:q`, `q`, `çık`, EOF,
hata sonrası devam).

Q1 (2026-12-24) koşu sonuçları: `test_tasinabilir_paket.py` **45 OK** (~66-76 sn),
`test_portability.py` **15 OK**, `test_kovan_llm.py` **17 OK**.

## v4 (2026-12-25 akşam) — D2 graf/kartları + `ret_mi` düzeltmesiyle son paketler

`D:\kovan\tasinabilir\` (kanonik adlar; eski 24 Aralık paketleri `_arsiv_20261224\` altında):

| Paket | Kapsam | runtime | Eser | Chunk | Kart | Varlık / İlişki | Süre | Boyut (veri + model + python = toplam) | `--dogrula` |
|---|---|---|---:|---:|---:|---|---:|---|---|
| `aero-control-acik-20261225` | acik | cpu | 26 | 19.752 | 45.494 | 47.009 / 36.915 | 626 sn | 319,2 + 4.376,0 + 1.539,1 = **6.234,3 MB (6,1 GB)** | TAMAM (23 kontrol) |
| `aero-control-acik-cuda-20261225` | acik | cuda | 26 | 19.752 | 45.494 | 47.009 / 36.915 | 918 sn | 319,2 + 4.376,0 + 5.116,8 = **9.811,9 MB (9,6 GB)** | TAMAM (23 kontrol) |
| `aero-control-yerel-20261225` | yerel | cpu | 139 | 87.953 | 158.065 | 162.111 / 123.583 | 693 sn | 1.229,9 + 4.376,0 + 1.539,1 = **7.145,0 MB (7,0 GB)** | TAMAM (22 kontrol) |

- Lexical: acik 19.752 chunk / 32,3 MB · yerel 87.953 chunk / 139,1 MB. Python: cpu `torch 2.7.1+cpu`, cuda `torch 2.7.1+cu126`
  (`cuda=True`), transformers 5.24.1, sentence-transformers 6.3.0, FTS5 var, **VC++ DLL 9/9** (üç pakette de `python/` içinde,
  `msvc_runtime` manifestte 9). Üretim logları paket dışında: `D:\kovan\tasinabilir\<paket>.kurulum.log`.
- Bağımsız doğrulama (koordinatör): `_sifre_iz_tara` üçünde **0**, `__pycache__` 0, paket içi `*.log` 0, `cleaned` 26 / 26 / 139,
  `cards.jsonl` satırı 45.494 / 45.494 / 158.065, `graph_entities_clean.jsonl` 47.009 / 47.009 / 162.111, `manifest.counts`
  beklendiği gibi. `BASLAT.bat` (`echo :q|`) başlığı: acik → "Eser: 26 · Chunk: 19.752 · **Mod: CPU hızlı mod**";
  cuda → "Eser: 26 · Chunk: 19.752 · **Mod: GPU (CUDA)**"; LLM anahtarı yokken "yalnız arama".
- İçerik farkı (v3 24 Aralık → v4): D2'nin eklediği 19 açık eserin graf/kartları (temiz graf 119.739/90.184 → **162.111/123.583**,
  kart 117.096 → **158.065**; açık kapsamda 4.637/3.516/4.835 → **47.009/36.915/48.069**, paket kart filtresiyle 45.494) +
  `hybrid_ask.ret_mi` ondalık-nokta düzeltmesi (`ac59048`). `_all.meta` / cleaned / lexical chunk sayıları değişmedi (26 eser 19.752;
  yerel 139 / 87.953). Ölçüm: `docs/olcum.md` §13–§14.

## v5 (2026-12-26) — `ret_mi` D8 + `atif_denetle` düzeltmeleriyle son paketler

Kod farkı: D8 `ret_mi` kapsam-dışı ret kuralı (`51aec3d`) + `atif_denetle`/`atif_listesi` kelime sınırı düzeltmesi (`28131d6`).
Veri değişmedi (D2 sonrası). `D:\kovan\tasinabilir\` (kanonik adlar; v4 paketleri `_arsiv_20261225_v4\` altında):

| Paket | Kapsam | runtime | Eser | Chunk | Kart | Varlık / İlişki | Süre | Boyut | `--dogrula` |
|---|---|---|---:|---:|---:|---|---:|---|---|
| `aero-control-acik-20261226` | acik | cpu | 26 | 19.752 | 45.494 | 47.009 / 36.915 | 2182 sn | **6.234,3 MB (6,1 GB)** | TAMAM (23 kontrol) |
| `aero-control-acik-cuda-20261226` | acik | cuda | 26 | 19.752 | 45.494 | 47.009 / 36.915 | 1811 sn | **9.811,9 MB (9,6 GB)** | TAMAM (23 kontrol) |
| `aero-control-yerel-20261226` | yerel | cpu | 139 | 87.953 | 158.065 | 162.111 / 123.583 | 1775 sn | **7.145,0 MB (7,0 GB)** | TAMAM (22 kontrol) |

- Süreler bu koşuda makine yükü nedeniyle uzun (acik, tam test suite ile eşzamanlı; python doğrulama adımı ~10-14 dk sürdü).
  İçerik/boyut v4 ile aynı (319,2 + 4.376,0 + 1.539,1 = 6.234,3 MB · cuda python 5.116,8 MB · yerel veri 1.229,9 MB).
- Bağımsız doğrulama (koordinatör): üçünde `_sifre_iz_tara` **0**, 9 MSVC DLL `python/` içinde (`msvc_runtime` 9), `__pycache__`/log 0,
  `cleaned` 26/26/139, `cards.jsonl` 45.494/45.494/158.065, `graph_entities_clean.jsonl` 47.009/47.009/162.111; paket kodunda
  D8 `ret_mi` kalıpları ve `ATIF_ETIKET_RE` var. `BASLAT.bat`: acik → "Eser: 26 · Chunk: 19.752 · **Mod: CPU hızlı mod**";
  cuda → "**Mod: GPU (CUDA)**". Tam test suite final main `2f2df8e`: **1056 OK / 1 skip**.

## v6 (2026-12-28) — D9 çeviri önbelleği dahil son paketler

Kod farkı: D9 çeviri önbelleği (`88ffb65`: `hybrid_ask.ceviri_terimleri` → `outputs/cache/ceviri_onbellek.json`;
2. tur terimleri/rr tekrarlı koşularda sabit; `docs/olcum.md` §16). Veri değişmedi (D2 sonrası).
`D:\kovan\tasinabilir\` (kanonik adlar; v5 paketleri `_arsiv_20261226_v5\` altında):

| Paket | Kapsam | runtime | Eser | Chunk | Kart | Varlık / İlişki | Süre | Boyut | `--dogrula` |
|---|---|---|---:|---:|---:|---|---:|---|---|
| `aero-control-acik-20261228` | acik | cpu | 26 | 19.752 | 45.494 | 47.009 / 36.915 | 415 sn | **6.234,3 MB (6,1 GB)** | TAMAM (23 kontrol) |
| `aero-control-acik-cuda-20261228` | acik | cuda | 26 | 19.752 | 45.494 | 47.009 / 36.915 | 1319 sn | **9.811,9 MB (9,6 GB)** | TAMAM (23 kontrol) |
| `aero-control-yerel-20261228` | yerel | cpu | 139 | 87.953 | 158.065 | 162.111 / 123.583 | 508 sn | **7.145,0 MB (7,0 GB)** | TAMAM (22 kontrol) |

- Bağımsız doğrulama (koordinatör): üçünde `_sifre_iz_tara` **0**, 9 MSVC DLL (`msvc_runtime` 9), `__pycache__`/log 0,
  `cleaned` 26/26/139, kart 45.494/45.494/158.065, graf varlık 47.009/47.009/162.111; paket `hybrid_ask.py` içinde
  `CEVIRI_ONBELLEK_DOSYA` (D9), `ask_kovan.py` içinde `ATIF_ETIKET_RE` (D8b), D8 `ret_mi` kalıpları var.
- Arşiv: `_arsiv_20261224\` (v3), `_arsiv_20261225_v4\` (v4), `_arsiv_20261226_v5\` (v5).

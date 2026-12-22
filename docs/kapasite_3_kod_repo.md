# Kapasite Analizi 3/5 — KOD VE REPO İŞLEME KAPASİTESİ

**Tarih:** 2026-12-22 (öğleden sonra) · **Kapsam:** KOVAN'ın "her çeşit kodu, repoyu, dosyayı … her zerresine kadar işleyip uzayını genişletme" iddiasının kod/repo (ve kısa Excel/PowerPoint) ayağı
**Yöntem:** Salt okunur kod incelemesi + gerçek `kovan_grind.py` / `metin_donustur.py` / `build_vector_index.chunk_book` / `batch_extract.chunk_file` / `space_explore.py` ile temp mini petek deneyleri. GPU/model/LLM çağrısı yok; bge-m3 **yalnız tokenizer.json** (CPU, ağırlık yüklemeden) ile token sayımı yapıldı. Gerçek space'e (`D:\kovan\spaces\aero-control`) ve repoya yazılmadı; `self_evolving_uav` reposu salt okunur (`git --no-optional-locks`) incelendi.
**Deney dosyaları:** `C:\Users\108097\AppData\Local\Temp\ivmex\k5_3\` (`make_inbox.py`, `intake_check.py`, `exp_chunk.py`, `exp_ast.py`, `exp_ast2.py`, `code_symbols.py`, `exp_retrieval.py`, `exp_flat_extra.py`, `exp_office.py`, `exp_xlsx_real.py`, `exp_repo.py`, `exp_final_stats.py` ve `*.out` çıktıları)
**Ortam:** Windows, Python 3.11.18 (`D:/kovan/.venv`), git ✓, rg ✓; `ast` ✓, pygments 2.21.0 ✓ (602 lexer), tokenizers 0.23.3 ✓, tiktoken ✓, pandas 2.3.3 ✓, numpy 2.4.6 ✓, networkx 3.6.1 ✓, xlsxwriter 3.3.6 ✓; **openpyxl YOK, xlrd YOK, python-pptx YOK, python-docx YOK, tree-sitter YOK, ctags YOK, pandoc YOK**; markitdown 0.1.10 kurulu ama **import edilemiyor** (aşağıda).

> **Tek satırlık hüküm:** KOVAN bugün kod/repo için **0 destek** verir — `.py/.js/.ts/.json/.yaml/.toml/...` intake'te `_desteklenmeyen/`'e gider, inbox'a atılan bir **repo klasörü tamamen sessizce yok sayılır**, `.zip` desteklenmez, git diye bir kavram yoktur. Bir kod dosyası bugünkü metin hattından geçirilse bile (`.txt`'e çevrilse) boru hattı onu **tek sayfalık düz metin** sayar: dosya başına 1 chunk, arama/rerank/`read` yalnız **ilk 500 karakteri** görür, embedding 512 token'da kesilir. 36 dosyalık gerçek `runtime/scripts` külliyatında 401 sembolün **%89.8'i embedding'de hiç görünmez**, adı arama meta'sında geçen sembol **18/401 (%4.5)**'tir. Buna karşılık stdlib `ast` ile 36 dosya **~0.5 sn**'de sembol-bazlı çıkarılabilir (401 sembol; 437 chunk; %81.5'i 512 token'a sığar; 639 çağrı kenarı) — yani eksik olan yetenek değil, **hattın kod için tasarlanmamış olması**dır.

---

## 1. Bugün ne var (kanıtla)

### 1.1 Intake yalnız `.pdf/.txt/.md/.docx` kabul eder

- `scripts/kovan_grind.py:42` → `SUPPORTED_EXTS = (".pdf", ".txt", ".md", ".docx")`; `:8` docstring: *"Intake: .pdf, .txt, .md, .docx kabul edilir (diger uzantilar inbox/_desteklenmeyen/)."*
- `scripts/kovan_grind.py:586-594`: uzantı `SUPPORTED_EXTS` dışındaysa dosya **içeriğine hiç bakılmadan** `inbox/_desteklenmeyen/`'e taşınır, log: `desteklenmeyen format: <ad>`.
- `scripts/kovan_grind.py:418-424` (`inbox_files`): yalnız `p.is_file()` — **dizinler listelenmez, loglanmaz, sayılmaz.**
- `scripts/metin_donustur.py:38` → `DESTEKLENEN = (".txt", ".md", ".docx")`; `:214-216` `raw.iterdir()` içinden yalnız bu uzantılar; `:221` aksi halde `donusturulecek .txt/.md/.docx yok (no-op)`.
- `docs/grinder.md:109`, `:309-310`: *"Çoklu format kapsamı: `.pdf` + `.txt` + `.md` + `.docx`. Eski `.doc`, `.odt`, `.epub`, `.xlsx` gibi biçimler desteklenmez → `inbox/_desteklenmeyen/`."* — kod/repo hiç konu edilmemiş; `README.md:213-235` yol haritasında da kod/repo/git maddesi yok.
- Repo/kaynak toplama araçları da yalnız PDF: `pdf_bul_ve_indir.py:79` (`nm.lower().endswith(".pdf")`), `korpus_zemin.py:49` (`RAW.glob("*.pdf")`), `marker_runner.py:163` (`pdfs = sorted(RAW.glob("*.pdf"))`). Git klonlama, dal/commit/diff çıkarma, repo tarama kodu **hiç yok** (repoda `git` yalnız `kur_kovan.py`/kurulum dokümanlarında araç olarak geçer).

### 1.2 Deney: 28 dosyalık karışık "repo + kod + belge" inbox'ı (gerçek `kovan_grind.py --once --stages intake,status`)

Temp petek: `...\k5_3\space_intake`. Inbox'a 28 üst düzey dosya + 1 repo klasörü (`uav-repo/` içinde `.git/config`, `src/app.py`, `README.md`, `.env`) kondu; ayrıca `.docx` sentetik, 23 desteklenmeyen dosya.

```
[tur 1] intake: 28 dosya bulundu
[tur 1] intake: desteklenmeyen format: .env -> _desteklenmeyen/.env
[tur 1] intake: desteklenmeyen format: app.py -> _desteklenmeyen/app.py
[tur 1] intake: desteklenmeyen format: app.ts -> _desteklenmeyen/app.ts
[tur 1] intake: desteklenmeyen format: config.yaml -> _desteklenmeyen/config.yaml
[tur 1] intake: desteklenmeyen format: data.csv -> _desteklenmeyen/data.csv
[tur 1] intake: desteklenmeyen format: data.xlsx -> _desteklenmeyen/data.xlsx
[tur 1] intake: desteklenmeyen format: Dockerfile -> _desteklenmeyen/Dockerfile
... (app.py, app.ts, config.yaml, data.csv, data.xlsx, Dockerfile, empty.py, id_rsa, index.html, index.js,
     lib.rs, main.c, main.go, Makefile, notebook.ipynb, package.json, photo.png, schema.sql, server.pem,
     slides.pptx, style.css, uav-repo.zip)
[tur 1] intake: mevcut 0 dosya ozeti tarandi
[tur 1] intake: alindi: notes.txt -> sources/raw/notes.txt (sha256=cea8b284f730)
[tur 1] intake: alindi: rapor.docx -> sources/raw/rapor.docx (sha256=3baae631c0f0)
[tur 1] intake: alindi: README.md -> sources/raw/README.md (sha256=eb41a4f6589f)
[tur 1] intake: alindi: requirements.txt -> sources/raw/requirements.txt (sha256=4a98741469aa)
[tur 1] intake: alindi: secrets.txt -> sources/raw/secrets.txt (sha256=ad8ba9df07aa)
[tur 1] intake: OK | sure=0.174s rc=0 | alinan=5 kopya=0 red=0 desteklenmeyen=23
```

Sonrası (`intake_check.py`):

| Soru | Sonuç |
|---|---|
| Kabul edilenler | `notes.txt`, `rapor.docx`, `README.md`, `requirements.txt`, `secrets.txt` (5/28) |
| `_desteklenmeyen/` | **23 dosya** — `.py/.js/.ts/.json/.yaml/.toml yok ama .yaml/.json/.sql/.html/.css/.c/.go/.rs/.ipynb/.env/id_rsa/server.pem/Makefile/Dockerfile/.zip/.png/.xlsx/.pptx/.csv` hepsi reddedildi |
| `uav-repo/` klasörü | **Hiç loglanmadı, taşınmadı; inbox'ta olduğu gibi kaldı** (`.git/config` ve `.env` dahil dokunulmadı) |
| `grind_status.json` | `counts={'raw_pdf':0,'raw_docs':5,'cleaned_md':0,...}`, `inbox_pending: 0` → `--status` "bekleyen: 0" der; oysa inbox'ta 1 repo klasörü duruyor (sessiz kayıp) |
| Kazara kabul | `requirements.txt` (bağımlılık listesi) ve `README.md` (kod çitli) **belge** olarak kabul edilir; `.py` kabul edilmez. Yani repo dosyalarının %16'sı kabul edilirken asıl kod %0 kabul edilir (aşağıda gerçek repo ölçümü) |
| Dönüştürme (`metin_donustur.py`) | 5 kaynağın hepsi tek sayfalık `cleaned/<slug>/<slug>.md` oldu; `.py` kaynağı `sources/raw`'a elle konsa bile `metin_donustur` onu görmez (DESTEKLENEN dışı) |
| Boşluk-only kod (`empty.py`) | Uzantı filtresi içerik kontrolünden önce çalıştığı için "boş dosya" değil "desteklenmeyen format" oldu (`kovan_grind.py:588-594` vs `:616-623`) |

### 1.3 Repo düzeyi: gerçek bir repo (yan yana duran `self_evolving_uav`) KOVAN için görünmez

Workspace'te `C:\Users\108097\Desktop\KOVAN_2.0TEST\self_evolving_uav` gerçek bir git reposu (salt okunur incelendi):

| Ölçüm | Değer |
|---|---|
| Git | 111 commit, 12 yerel + 16 uzak dal, 8 etiket, 3 yazar; ilk commit 2026-12-17, HEAD 2026-12-22; commit başına ort. 5.0 değişen dosya, toplam 553 değişiklik olayı |
| Takip edilen dosya | 202: **122 `.py`**, 32 `.md`, 22 `.json`, 6 uzantısız, 6 `.yml`, 5 `.jpeg`, 2 `.toml`, 2 `.sh`, 1 `.yaml/.txt/.cff/.mp4/.ps1`; 46 test dosyası; `.github/workflows/ci.yml`; `pyproject.toml`, `CITATION.cff`, `contracts/OWNERSHIP.toml` |
| KOVAN intake'in **bugün** kabul edeceği | **33/202 (%16)**: 32 `.md` + 1 `.txt` (README, CHANGELOG, docs, test README'leri...). 169 dosya (122 `.py` dahil) `_desteklenmeyen` |
| Repo **klasör olarak** inbox'a atılsa | 0 dosya işlenir (dizinler yok sayılır — §1.2'deki `uav-repo/` kanıtı); `.zip` olarak atılsa `_desteklenmeyen` (§1.2 `uav-repo.zip`) |
| Filtre gerektiren disk ağırlığı (takipsiz dahil) | `.venv` **14.857 dosya / 676.8 MB**, `artifacts` **1.801 dosya / 2.759 MB**, `.git` **389 dosya / 18.4 MB**, `.pytest_cache` 5, `.ruff_cache` 47, `snapshots` 17, `timelapse` 11 |

Yani gerçek bir repo, KOVAN için ne dosya ne de repo olarak mevcuttur; bu repo için kod tarafı **%0**, belge tarafı bile (klasör atıldığında) **%0** işlenir.

### 1.4 Güvenlik: intake'te secret redaksiyonu yok — kanıt

- `intake` ve `metin_donustur`'da "secret / redact / maske / `.env` / `pem` / `token`" mantığı **yoktur** (tüm `scripts/*.py` tarandı; `.env` yasağı yalnız agent davranış kuralıdır, kodda karşılığı yoktur).
- §1.2 deneyi: `secrets.txt` (`OPENAI_API_KEY=sk-proj-ORNEK…`, `DB_PASSWORD=hunter2`) intake'ten geçti → `cleaned/secrets/secrets.md` içinde **aynen** duruyor (kontrol: `"sk-proj-" in sec == True`, `"DB_PASSWORD" in sec == True`). Sonraki aşamalar bu metni:
  - `build_vector_index.py:87-94` ile vektörlenir ve `index/vector/_all.meta.jsonl`'a `text` olarak yazılır,
  - `batch_extract.py:49-53, 146-152` ile **LLM'e (kovan_llm) prompt içinde gönderilir**,
  - `build_fact_cards.py` ile kart metnine, `space_pack.py` ile paket dosyalarına girebilir.
- `.env` dosyası bugün yalnız `Path(".env").suffix == ""` olduğu için (uzantısız) "desteklenmeyen"e gider; secret tanıdığı için değil. `config.env`, `secrets.txt`, `notes.md`, `settings.py` (`.py` kabul edilseydi) secret-aware değildir.
- Gerçek repoda iz: takip edilen 202 dosyada **6 dosyada** `password/secret/api_key/token = "..."` deseni, **1 dosyada** `-----BEGIN … PRIVATE KEY-----` bloğu var (değerler yazdırılmadı; `tests/test_admin_*` ve `admin/assets.py` gibi test fixture'ları). Yani "desen varsa dosyayı tamamen at" yaklaşımı testleri kaybettirir; **maskeleme (redaksiyon) + "gizli dosya" tam engelleme** ayrımı gerekir.
- `.git/config` remote URL'lerinde gömülü kimlik bilgisi (`https://user:ghp_…@github.com/...`) taşıyabilir; `.git/` dizini intake'e hiç girmemeli, girse bile URL kimlik bilgileri maskelenmelidir. §1.2'deki `uav-repo.zip` içindeki `.git/config` bunun somut örneğiydi (bugün zip zaten reddediliyor).

---

## 2. Kod dosyası boru hattından geçirilse ne olur? (sayısal kanıt)

KOVAN'da bugün `.py` kabul edilmediği için deney şöyle kuruldu: **gerçek** `metin_donustur.py`'ye kod dosyaları `.txt` olarak verildi (kabul edilen tek metin yolu bu), **gerçek** `build_vector_index.chunk_book` ve **gerçek** `batch_extract.chunk_file` bu çıktılar üzerinde koşturuldu; bge-m3 tokenizer ile 512 token sınırı ölçüldü (`exp_chunk.py`).

### 2.1 `chunk_book` kodda neden yanlış? (mekanizma)

`scripts/build_vector_index.py:22-59`:

```python
MAX_CHARS = 2400
def chunk_book(md: Path):
    parts = re.split(r"<!--\s*s\.(\d+)\s*-->", text)      # :26  satır başına sabit DEĞİL, metin içinde her yerde arar
    ...
    if not pages:                                          # :30  sayfa işareti yoksa paragrafa göre 2400'lük böler
        ...
    for no, t in pages:                                    # :45  sayfa işaretliyse:
        if buf and sum(len(x) for x in buf) + len(t) > MAX_CHARS:
            chunks.append((p0, no - 1, "\n\n".join(buf))); buf, p0 = [t], no
        else:
            buf.append(t)                                  # :54  TEK SAYFA = TEK CHUNK; sayfa içi bölünme YOK
```

Kod açısından sonuçları:

1. **Tek sayfa = 1 dev chunk.** `metin_donustur.md_kur` (`metin_donustur.py:79-84`) txt/md/docx için `<!-- s.1 -->` üretir; kod dosyalarında form-feed olmadığından **tüm dosya tek sayfa** olur → `chunk_book` **tek chunk** döndürür (2400 karakter sınırı yalnız *sayfalar arasında* işler; sayfa 2400'den büyükse bölünmez). Yani 39.588 karakterlik `kovan_grind.py` → **1 chunk**; 41.267 karakterlik `space_explore.py` → **1 chunk**.
2. **`t[:500]` kırpması** (`build_vector_index.py:93`): `{"book": b, "p0": a, "p1": z, "text": t[:500]}`. `_all.meta.jsonl`'daki `text` alanı hem `space_explore search` BM25'inin (`space_explore.py:483`), hem `space_explore read`'in (`:836`), hem `ask_kovan.retrieve` reranker girdisinin (`ask_kovan.py:57`, `:104`) tek kaynağıdır → **hepsi chunk'ın yalnız ilk 500 karakterini görür.** `read <kitap> <sayfa>` bile 500 karakterde keser (gerçek çıktı: `space_explore.py <flat_petek> read metin-donustur 1` → 500 karakter, `impo` ortada bitiyor, `[~149 token]`).
3. **Embedding 512 token**: `build_vector_index.py:67` `model.max_seq_length = 512`; chunk metni tam verilir (`:87`) ama model ilk 512 token'ı görür. Kodda token/kar oranı yüksek olduğundan 512 token ≈ **1.400–1.740 karakter** (ölçüldü) — 40 KB'lık dosyada **ilk %4** ve çoğu zaman yalnız modül docstring'i.
4. **Sayfa işareti regex'i içerikle çakışır** (`:26`): dosyada/docstring'de literal `<!-- s.1 -->` geçerse (ör. `metin_donustur.py:10,80` ve `marker_dilimli.py` şablonu) `chunk_book` orada **sahte sayfa sınırı** açar. Deneyde `metin_donustur.py` (1 sayfa olmalıydı) `md sayfa=3` → `chunk_book` **2 chunk** `[646, 10239]` üretti; `marker_dilimli.py` 8 chunk'a bölündü (`[500, 20, 500, 10, 500, 12, 500, 500]` meta uzunlukları). KOVAN'ın kendi dokümanı/kodu bile bu tuzağa düşüyor.

### 2.2 Deney sonuçları — dosya bazında (kod `.txt` olarak `metin_donustur` → `chunk_book`)

| Dosya (.py) | Satır | Kar | bge-m3 token | md sayfa | `chunk_book` chunk | Chunk uzunlukları | Meta `t[:500]` görünen | 500 kar'da sembol (tam/kesik/hiç) | 512 token'da (tam/kesik/hiç) |
|---|---:|---:|---:|---:|---:|---|---|---|---|
| `ornek_parser.py` (39 satırlık örnek) | 39 | 1.372 | 429 | 1 | **1** | 1.371 | %36.5 | 1 / 2 / 2 (5 sembol) | 5 / 0 / 0 (dosya 429 token'a sığar) |
| `metin_donustur.py` | 316 | 10.910 | 3.823 | 3* | **2** | 646 + 10.239 | %9.2 | (sahte sayfa bölünmesi) | — |
| `build_vector_index.py` | 149 | 6.524 | 2.446 | 1 | **1** | 6.523 | %7.7 | 0 / 0 / 2 | 0 / 1 / 1 |
| `kovan_grind.py` | 1.059 | 39.588 | 12.799 | 1 | **1** | 39.587 | **%1.3** | 0 / 0 / **52** | 0 / 1 / **51** |
| `space_explore.py` | 962 | 41.267 | 13.787 | 1 | **1** | 41.266 | **%1.2** | 0 / 0 / **29** | 0 / 0 / **29** (ilk 1.740 kar = yalnız modül docstring'i!) |

\* `metin_donustur.py`'nin 3 sayfa görünmesi, docstring'indeki iki literal `<!-- s.1 -->` metninden; gerçek sayfa sayısı 1'di.

**Örnek `ornek_parser.py` (39 satır, 5 sembol) ayrıntısı:** `FlightDataParser` (class, kar 94-1199, 1105 kar) → `__init__` (183-316), `parse_flight_data` (317-874, 557 kar), `normalize_record` (875-1199), `parseFlightData` (1201-1372, 171 kar). Dosya 429 token olduğu için embedding tümünü görür; ancak **meta `t[:500]`** yalnız ilk 500 karakterdir: `FlightDataParser` sınıf başlığı görünür, `parse_flight_data`'nın yalnız ilk satırı görünür, `normalize_record` ve **`parseFlightData` hiç görünmez**. Gerçek `space_explore search "parseFlightData"` bu dosyada **0 eşleşme** verir (§3.2).

**Çok sayfalı simülasyon** (aynı `metin_donustur.py` kaynağı `\f` ile 45 satırlık 8 sayfaya bölündü → `chunk_book` 7 chunk: `[1660, 1536, 1241, 1397, 1506, 1686, 1814]`):
- 16 sembolden **13'ü tek chunk'ta**, **3'ü chunk sınırında bölünmüş**: `_hucre_metni` (chunk 2→3), `docx_metin` (chunk 3→4), `main` (6→2).
- Aynı chunk'ta kalanların meta'sında (ilk 500 kar): **tam 4, kesik 3, hiç yok 6** — yani sayfalama olsa bile `t[:500]` sembollerin yarısını görünmez kılar.

### 2.3 Toplu ölçüm — `runtime/scripts` (35 .py) + örnek dosya = 36 dosya (`exp_final_stats.py`)

| Ölçüm | Değer |
|---|---|
| Kaynak | 36 dosya · 10.069 satır · 416.342 kar · 148.873 bge-m3 token (ort. 4.135 token/dosya; **35/36 dosya > 512 token**) |
| Sembol (ast) | **401**: 338 function, 22 nested_function, 9 class, 29 method, 3 nested_class |
| Docstring | 161/401 sembolde (%40.1); modül docstring'i 36/36 |
| Sembol boyu | ort 902 kar, medyan 410, p90 2.250, max 17.058 (`space_pack.py::main`) |
| **Mevcut FLAT sema** (dosya=1 chunk, meta=`t[:500]`) | 36 dosya → 36 chunk (sayfa-işareti literal'i taşıyan 2 dosya ekstra bölününce 44 satır) |
| … 500 kar içinde sembol | **tam 1, kesik 6, hiç yok 394** (401 üzerinden) |
| … 512 token içinde sembol | **tam 23, kesik 18, hiç yok 360 → %89.8'i embedding'de hiç görünmez** |
| … adı meta'da geçen sembol | **18/401 (%4.5)** |
| … dosya başına meta'da görünen kar oranı | ort **%9.5** (en iyi %36.4, en kötü %1.2) |
| FLAT petek toplam meta | 20.542 kar / 416.342 kar = **%4.9** aranabilir |

**Sonuç:** Bugünkü boru hattı bir kod dosyasını kabul etse bile onu "belge" gibi işler: sembollerin ~%90'ı ne aramada ne rerank'ta ne embedding'de görünür; arama/RAG bir kod sorusuna dosya:satır + sembol atfıyla cevap veremez.

### 2.4 `batch_extract.chunk_file` (LLM graf çıkarımı) kod için neden uygun değil?

- `batch_extract.py:49-53`: `chunk_file(path, size=4000, overlap=200)` → sabit **4000 karakterlik kayan pencere**, sayfa/sembol sınırı gözetmez. Deney: `metin_donustur.py` 3 pencere → 16 sembolden **10'u (%62)** pencere sınırında kesik; `kovan_grind.py` 11 pencere → 52 sembolden **43'ü (%82)** kesik; `space_explore.py` 11 pencere → 29 sembolden **24'ü (%82)** kesik (ör. `_baslik_seviyesi`, `_blok_topla`, `docx_metin`, `pid_alive`, `acquire_lock`, `GrindLog`, `finish`, `load_manifest`…).
- `batch_extract.py:35-47, 63-67`: LLM'e "yalnız bu varlık/ilişki tiplerini kullan" denir; tipler peteğin `ontology.yaml`'sından gelir. `aero-control/ontology.yaml:1-46` uçuş alanına özgüdür: 7 varlık (`UCUS_ARACI, DINAMIK_MOD, KONTROL_YONTEMI, OLCOBIRIM, DONGU_YAPISI, OLGU_KOSUL, KAYNAK_KISI`), 6 ilişki (`MODELLENER, DENETLENIR, DUYAR, ETKILER, KOSULLAR, BELGELER`). `graf_norm.py:17-47` de tip düzeltmelerini bu tiplere göre yapar. Bir `DOSYA/FONKSIYON/CAGRIR` tipi **yoktur**; kod metni bu şemaya zorlanırsa anlamsız varlıklar üretir ya da tipleri düşer.
- Maliyet/doğruluk: 36 dosya ≈ `416.342 / 3.800 ≈ 110` pencere; `self_evolving_uav` (122 .py, 3,4 M kar) ≈ **896 pencere** = yüzlerce LLM çağrısı, olasılıksal ve token maliyetli. Oysa ast ile aynı repo **1.73 sn**'de, ücretsiz ve deterministik çıkarıldı (§4.4). LLM yalnız **docstring'siz %60 sembol için isteğe bağlı özet** olarak kullanılmalı; grafın kendisi AST'den gelmelidir.

---

## 3. Arama, graf, paket ve gezgin (kod açısından mevcut durum)

### 3.1 Tokenizasyon: snake_case bölünür, camelCase bölünmez

`space_explore.py:72` `TOKEN_RE = re.compile(r"[^\W_]+")`, `fold()` (`:75-77`) küçük harfe çevirir. `_` sözcük ayırıcı olduğu için `snake_case` zaten bölünür; **camelCase/PascalCase tek token kalır** ve büyük/küçük harf sınırı `fold()` içinde silinir:

| Tanımlayıcı | `fold()` | `TOKEN_RE.findall(fold())` | `split_ident(raw)` (öneri) |
|---|---|---|---|
| `parseFlightData` | `parseflightdata` | `['parseflightdata']` | `['parse','flight','data']` |
| `FlightDataParser` | `flightdataparser` | `['flightdataparser']` | `['flight','data','parser']` |
| `parse_flight_data` | `parse_flight_data` | `['parse','flight','data']` | `['parse','flight','data']` |
| `chunk_book` | `chunk_book` | `['chunk','book']` | `['chunk','book']` |
| `HTTPResponse` | `httpresponse` | `['httpresponse']` | `['http','response']` |
| `sha256sum` | `sha256sum` | `['sha256sum']` | `['sha','256','sum']` |
| `_slug_ata` | `_slug_ata` | `['slug','ata']` | `['slug','ata']` |

Ek olarak `space_explore.py:461-464`: tek karakterli terimler (`x`, `i`, `f`) sorgudan atılır (sorgu tek terimliyse hariç); `min`/`max` gibi kısa adlar zayıf kalır. `card`/`entity` komutları `cards.jsonl` / `graph_*_clean.jsonl` üzerinde **fold'lu substring** arar (`space_explore.py:592-647`, `:678-768`); kod için kart/graf katmanı üretilmediğinden bu komutlar kod sorusunda boş döner.

### 3.2 Gerçek `space_explore search` çıktıları (FLAT petek: 36 "kitap" = .py dosyaları, 44 chunk, meta 20.542 kar)

| Sorgu | Bugünkü sonuç (FLAT, `t[:500]`) | Sembol peteğinde (437 chunk, tam metin) |
|---|---|---|
| `parseFlightData` | **0 eşleşme** — `terimler: parseflightdata (df 0)` | 2 eşleşme; top1 `ornek-parser s.37-39` `# ornek_parser.py :: parseFlightData [function]` |
| `parse flight data` | 4 eşleşme; top1 `ornek-parser` (şans: `parse_flight_data` ilk 500'de başlıyor) | 62 eşleşme; top1 `ornek-parser s.37-39` |
| `FlightDataParser` | 1 eşleşme; top1 `ornek-parser` (sınıf ilk 500'de) | 6 eşleşme; top1 dosya özeti + sınıf chunk'ları |
| `normalize_record` | `normalize (df 1), record (df 0)` → 1 eşleşme (yalnız "normalize" docstring'de; metot görünmez) | top1 `ornek-parser s.30-34` `normalize_record [method]` |
| `slugify` | **0 eşleşme** (`df 0`) | 7 eşleşme; top1 `pdf-bul-ve-indir s.114-115`, `metin-donustur` top5'te |
| `chunk_book` | 9 eşleşme; top1 **`batch-extract`** (yanlış kitap; gerçek `chunk_book` `build-vector-index`'te ilk 500'de değil) | 56 eşleşme; top1 `retrieval-smoke s.29-52` (aynı adlı ikiz), `build-vector-index` top5'te |
| `docx_metin` | 5 eşleşme; top1 `kovan-grind` | 38 eşleşme; top1 `metin-donustur s.153-183` `docx_metin [function]` |
| `form feed` | 2 eşleşme; top1 `metin-donustur` (docstring sayesinde) | 5 eşleşme; top1 `metin-donustur s.68-76` `sayfala` |

Sembol peteğinde `space_explore` sorgu maliyeti 0.02–0.03 sn (437 chunk); FLAT petekte 44 chunk. Tek `parseFlightData` sorgusunun ilk çağrısı 0.83 sn (dosya okuma) idi.

### 3.3 Identifier splitting + sembol chunk + alan ağırlığı prototipi (11 kod sorusu, `exp_retrieval.py`)

11 kod sorusu (camelCase ad, doğal dil "parse flight data", "slugify dosya adı", "form feed sayfalara bol", "docx tablo hucre metni", "chunk book sayfa isaretleri", "pid canli mi kontrol", "paylasilan kilit alma", "fact card kart uret", "pdf toplama archive.org indir", "parseFlightData") + "git commit gecmisi" (beklenen: 0; KOVAN'da git yok):

| Kurulum | top-1 | top-5 |
|---|---|---|
| **BASELINE** — düz chunk, `t[:500]`, `TOKEN_RE` | 5/11 | 7/11 |
| SEMBOL chunk (tam metin) + `TOKEN_RE` (split yok) | 7/11 | 9/11 |
| **SEMBOL + identifier split + alan ağırlığı** (symbol_path×3, docstring, gövde) | **9/11** | **10/11** |

Kalan tek top-5 ıskası "fact card kart uret" → `build_cards` docstring'siz olduğu için `save_card_vectors` öne çıktı; top-1 ıskası "chunk book sayfa isaretleri" → aynı adlı `retrieval_smoke.chunk_book` ikizi (dosya adı ağırlığı artırılınca çözülür). `git commit gecmisi` sembol peteğinde 8 yanlış-pozitif kelime eşleşmesi döndürdü (`commit` kelimesi bir docstring'de) — **git katmanı olmadığı için gerçek cevap yok**.

### 3.4 `space_pack.py` ve `space_explore.py` kod kitaplarını ne sanır?

- `space_pack.py:609-614`: kitaplar `meta ∪ cleaned ∪ graf ∪ raw`; `raw_slugs` **yalnız** `raw_dir.glob("*.pdf")` (`:614`). `:639` `"has_raw_pdf": (raw_dir / f"{s}.pdf").exists()`. `:698-700` not: *"ham PDF'i olmayan N kitap: …"*. `:820-824` `sources` katmanı `"path": "sources/raw/*.pdf"`. Şablon (`:466, :470, :564`) da `sources/raw/*.pdf` der. → Kod kitapları (`.py`, `.md`, `.txt`, `.docx`) **"ham PDF'i olmayan kitap"** olarak listelenir; `has_raw_pdf=false`. (Aynı sınır `docs/grinder.md:316-320`'de `.txt/.md/.docx` için de not edilmiş.)
- `space_explore.py:260`: `b["has_raw_pdf"] = (raw / f"{slug}.pdf").exists()`; `:303` `n_pdf` yalnız `*.pdf`; `:322-329` katman açıklamaları `{book,p0,p1,text}` + "ham `sources/raw/*.pdf`".
- `space_explore.py:774-840` (`read <kitap> <sayfa>`): **sayfa** kavramı zorunlu (`page >= 1`); kod için doğal birim **satır aralığı / sembol** olduğundan `read kitap 47` gibi bir çağrı anlamsızdır; kodda `p0=p1=0` ya da dosya satırı gibi yorumlanamayan değerler üretilir. Yeni komutlar gerekir (`def`, `callers`, `file`, `symbol`).
- `space_pack.py:303-348` (`extract_toc`): sayfa işaretli dosyalarda işaretten **sonraki** `#` (H1) satırları "kod/OCR artığı" sayılıp atlanır (`:344-345`); kod dosyasındaki `# yorum` başlıkları zaten başlık değildir, `def/class` yapısı TOC'a hiç girmez.

---

## 4. Kod/Repo için gereken mimari (tasarım)

### 4.1 Dil algılama

- Bugün: uzantı listesi dışında hiçbir algılama yok (`kovan_grind.py:42, 588`).
- Öneri: (1) uzantı tablosu (`DIL_UZANTI`), (2) uzantısız dosyalar için shebang (`#!/usr/bin/env python3`) ve `pygments.lexers.get_lexer_for_filename` / `guess_lexer` — **pygments 2.21.0 kurulu, 602 lexer, saf Python, offline** (denendi: `get_lexer_for_filename("a.py")` → Python, `"a.ts"` → TypeScript). (3) `magika`/`markitdown` bu makinede **çalışmıyor** (onnxruntime import çökmesi, §5); kullanılmamalı.
- İkili dosya tespiti: ilk 8 KB'da NUL baytı / `filetype` benzeri sezgisel (dosya adı + uzantı + içerik). tree-sitter P1'de çok dil için; P0 Python `ast` + diğer diller için pygments + satır-tabanlı yedek.

### 4.2 Kod-dostu bölütleme: önerilen minimum şema

**Birim = sembol** (fonksiyon/metot/sınıf), ayrıca **dosya özeti chunk'ı** ve **README/docs chunk'ları** (başlık/paged). Her sembol chunk'ı için minimum JSONL kaydı (prototip çıktısı `symbol_index_ornek.jsonl`'de):

```json
{"book": "metin-donustur", "path": "scripts/metin_donustur.py", "lang": "python",
 "symbol_path": "isle", "symbol_type": "function", "start_line": 199, "end_line": 293,
 "signature": "isle(space: Path, redo: bool=False, sessiz: bool=False)",
 "decorators": [], "docstring": "sources/raw/*.txt|.md|.docx -> cleaned/<slug>/<slug>.md. Sayim sozlugu dondurur.",
 "imports": ["__future__:annotations", "argparse", "csv", "re", "sys", "time", "unicodedata", "zipfile", "xml.etree.ElementTree", "kovan_paths"],
 "calls": ["_slug_ata", "docx_metin", "md_kur", "oku_metin", "sayfala", "write_text"],
 "start_char": 5150, "end_char": 9120, "chars": 3970, "tokens": 1030,
 "chunk_id": "metin-donustur#isle", "kind": "symbol",
 "text": "# metin_donustur.py :: isle [function] satir 199-293\n\"\"\"...\"\"\"\n<kaynak>"}
```

- **Dosya özeti chunk'ı** (`kind: file_summary`): modül docstring'i + import'lar + sembol listesi (`L47-53 function slugify`, …). Arama "hangi dosyada?" sorusunda buraya, "fonksiyon ne yapar?" sorusunda sembole düşer.
- **Sınıf chunk'ı** (`symbol_type: class`): üst sınıflar (`bases`), docstring, metot listesi (metotlar ayrı chunk); **sabitler** (`ALL_CAPS`, ör. 158 adet) dosya özetine eklenir.
- **Sembol > 512 token ise** (401'de 74 sembol, %18.5; en büyüğü `space_pack.main` 6.235 token): chunk = `özet parçası` (ad + imza + docstring + ilk ~40 satır, ≤512 token) + `govde-1..n` alt chunk'ları (`chunk_id#p1`, `#p2`, satır aralıklı) veya `symbol` kaydı + ayrı `embed_text` (imza+docstring). Böylece %100'ü embedding penceresine sığar.
- **Önerilen meta**: `text` alanını **500 kar'a kırpmayı kaldır** (ör. `meta_text` = tam chunk veya en az 2.000–4.000 kar; `read` için `cleaned` dosyasından satır aralığıyla tam kaynak). `t[:500]` kaldırılmadıkça 401 sembolün 204'ü (%50.9) meta'da kesik kalır; oysa **ad+imza+docstring+çağrılar 395/401 (%98.5) sembolde 500 kar'a sığar** — yani arama için `search_text` = ad+imza+docstring+çağrılar (≤500 kar), `read` için tam kaynak ayrı tutulmalıdır. Bu iki alan ayrımı en az maliyetli çözümdür.
- **Prototip sonucu (36 dosya):** 401 sembol + 36 dosya özeti = **437 chunk**; metin toplamı 445.092 kar (ort. 1.018 kar/chunk); **327/401 (%81.5) sembol chunk'ı ≤ 512 token**; chunk metni > 500 kar olan 227/437 (%51.9) → `t[:500]` kaldırılmazsa yarısı kesilir.
- **Sayfa işareti regex'i** `^<!--\s*s\.(\d+)\s*-->$` (satır başı/sonu sabit, `re.M`) yapılmalı veya kod chunk'ları bu regex'ten bağımsız ayrı bir katmandan (`index/code_chunks.jsonl`) beslenmeli; aksi halde docstring'de `<!-- s.N -->` geçen dosyalar (KOVAN'ın kendi `metin_donustur.py`'si, `marker_dilimli.py`'si) sahte sayfalara bölünür.

### 4.3 Arama: ne gerekir?

1. **Identifier splitting** (fold'dan **önce**): `parseFlightData → parse flight data`, `HTTPResponse → http response`, `sha256sum → sha 256 sum`; snake_case zaten `_` ile bölünüyor. Sorgu tarafında da aynı bölme.
2. **Sembol indeksi** (`index/symbols.tsv` / `symbols.jsonl`): `symbol_path, symbol_type, path, lang, start_line, end_line, signature, docstring (kısa), token_sayısı, chunk_id`; bellek-içi sözlükle `def <ad>` O(1).
3. **Tam eşleşme öncelikli hibrit**: (a) sembol adı tam eşleşme (fold'suz ve fold'lu), (b) önek/alt-dizi, (c) identifier-split BM25 (alan ağırlıklı: ad ×3, docstring ×1, gövde ×1), (d) mevcut vektör araması + rerank. Kod tanımlayıcıları için tam eşleşme daima öne alınmalı.
4. **`entity`/`card` kod için yetersiz**: `cards.jsonl`/`graph_*_clean.jsonl` LLM çıkarımına dayanır (kod için üretilmez); substring araması `fold()` ile camelCase'i düzleştirir (`parseFlightData` → `parseflightdata`), `_` ayırıcı olduğundan `parse_flight_data` gibi parçalı aramalarda yanlış eşleşir. Kod sorguları `search` + yeni `def/callers/file/symbol` komutlarına gitmeli.
5. **Yeni `space_explore` komutları (öneri):**
   - `def <sembol>` → `dosya:satır-aralığı [tür] imza` + docstring + çağrılar (örnek çıktı: `def slugify: metin_donustur.py:47-53 [function] slugify(name: str) | "Dosya adi/kokunden ASCII slug: ..."`; `def chunk_book: build_vector_index.py:24-59`, `retrieval_smoke.py:29-52`);
   - `callers <sembol> [--depth N]` → `callers fold: 13 → ['kanit_sayfa.py::BookIndex.__init__', 'kanit_sayfa.py::tokens', 'kart_sayfa.py::build_card_pages', 'space_explore.py::cmd_card', ...]`; `callers write: 30`; `callers chunk_book: 2 → ['build_vector_index.py::main', 'retrieval_smoke.py::main']`;
   - `file <yol>` → repo-map satırı (aşağıda), `symbol <ad>` → benzer adlar, `read <kitap> --symbol <ad>` / `--lines A-B` → tam kaynak (500 kar sınırı olmadan).
   - `search` çıktısına `path:symbol satır A-B` biçiminde kod atfı eklenmeli (mevcut `[K: kitap, s.X]` yerine kod kitaplarında `[K: kitap, path:satır]`).

### 4.4 Graf: kod ontolojisi + deterministik AST grafiği (LLM'siz)

**Öneri tip seti** (petek `ontology.yaml`'ına `profile: code` bloğu ya da ayrı `code_ontology.yaml`; petek başına ontology olması doğru tasarım, kod için yeni tip seti gerekir):

| Varlık tipleri | İlişkiler |
|---|---|
| `DOSYA`, `MODUL`, `SINIF`, `FONKSIYON` (metot dahil), `TEST`, `KONFIG` (yaml/toml/json/pyproject/CI), `BAGIMLILIK` (dış paket), `SABIT` | `TANIMLAR` (DOSYA→SINIF/FONKSIYON), `CAGRIR` (FONKSIYON→FONKSIYON), `IMPORT_EDER` (DOSYA/MODUL→MODUL/BAGIMLILIK), `MIRAS_ALIR` (SINIF→SINIF), `TEST_EDER` (TEST→FONKSIYON/MODUL), `ICERIR` (MODUL→DOSYA), `KONFIGURUR` (KONFIG→MODUL) |

Bu tipler için LLM'e **gerek yok** — `ast` (Python) / tree-sitter (diğer diller) ile deterministik, ücretsiz, tam çıkarım. Prototipin `runtime/scripts` üzerindeki gerçek çıktısı (36 dosya, `exp_ast.py`):

- **İçe aktarma:** 300 import satırı; 28'i repo-içi (internal); 40 dış bağımlılık çeşidi (`pathlib` 36, `sys` 35, `json` 25, `time` 24, `argparse` 22, `re` 17, `os` 15, `shutil` 9, `numpy` 7, `collections` 7, `urllib` 6, `csv` 6 …).
- **Çağrı grafiği:** repoda tanımlı sembole çözülen **639 tekil çağrı kenarı**; en çok çağrılanlar `GrindLog.write (20), fold (13), _env (9), hf_home (8), finish (8), _y4 (8), device (8), run_script (7), meta_files (7), lightrag_answer.run (6)`. (Ad eşleşmesi tabanlı; 6 adda belirsizlik var: `run`, `_run`, `__init__`, `_dongu`, `_do`, `one` → `Class.method` bağlamıyla çözülür.)
- **Miras:** 2 sınıf (`LockHeld → Exception`, `Handler → BaseHTTPRequestHandler`); 158 `ALL_CAPS` sabit.
- **Testler:** `runtime/tests` 14 dosya, 406 sembol, **227 `test_*` fonksiyon/metot**; 11 `scripts` modülü doğrudan import edilmiş (`hybrid_ask, esik_kalibrasyon, build_fact_cards, ask_kovan, kanit_sayfa, space_explore, kart_sayfa, kovan_llm, marker_dilimli, marker_runner, kovan_paths`) → `TEST_EDER` kenarları için hazır kaynak.
- **Hız/ölçek:** 36 dosya AST+çıkarım **~0.51 sn**; `self_evolving_uav` (122 .py, 79.490 satır, 3,4 M kar) → **2.125 sembol**, 0 parse hatası, **1.73 sn** (token sayımı dahil). 10.000 dosyalık repo ≈ 1–2 dakika, CPU, tek süreç.
- **Docstring'siz semboller:** scripts'te %59.9, gerçek repoda %21. LLM özeti yalnız isteğe bağlı `desc` alanı için, yalnız bu sembollere ve toplu/maliyet sınırlı çağrılmalı; graf ve arama LLM'e bağımlı olmamalı.

### 4.5 Repo düzeyi: git geçmişi, repo haritası, filtreler

- **Git katmanı (yeni, P2):** `git log --format=… --name-only` → commit kayıtları `DOSYA` düğümlerine `DEGISTIRDI` kenarı olarak bağlanır (111 commit / 553 değişiklik olayı örneği); dal listesi (`main` + 15 dal), etiketler (8), yazar; `git diff` ile "hangi commit, hangi satırı, neden değiştirdi" sorusu; `git blame` ile satır→commit. "Bu fonksiyonu en son kim/ne zaman değiştirdi?" sorusu ancak bu katmanla cevaplanır. Depo klonlama/yerel repo kopyalama intake'te ayrı bir `repo` türü olmalı (`--repo <url|yol>`, `--ref <dal|commit>`); LLM/GPU gerekmez (`git` CLI ✓).
- **Repo haritası (`index/code_map.json` + `repo_map.md`, aider repo-map benzeri):** dosya → modül docstring'i + `L47-53 function slugify(name: str) — "Dosya adi…"` satırları. `metin_donustur.py` için prototip çıktısı 16 satır; 36 dosyalık scripts ~400 satır (≈16 KB) — LLM bağlamına sığar; `self_evolving_uav` 2.125 sembol için sembol-başına tek satır ~150 KB (dosya başına özet + top-k sembol seçimiyle 16–32 KB'a indirilebilir; arama sonucuyla budanır).
- **Filtreler (intake'te repo modu için zorunlu):** `.git/`, `.hg/`, `.svn/`, `.venv/`, `venv/`, `env/`, `node_modules/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `.mypy_cache/`, `dist/`, `build/`, `*.egg-info/`, `target/`, `vendor/`, `artifacts/`, `snapshots/` (proje-özel ağır dizinler yapılandırılabilir olmalı), ikili uzantılar (`.png/.jpg/.jpeg/.mp4/.pdf` ayrı akışa, `.pyc/.so/.dll/.exe/.whl/.tar/.gz/.zip`), `*.min.js`, `*.map`, lock dosyaları (`package-lock.json`, `poetry.lock`, `uv.lock`, `Cargo.lock`, `yarn.lock`), büyük dosyalar (>1–2 MB). **Kanıt:** `self_evolving_uav`'da bu filtreler olmasa 14.857 dosya/677 MB `.venv` + 1.801 dosya/2.759 MB `artifacts` + 389 dosya/18.4 MB `.git` işlenmeye çalışılırdı; takip edilen 202 dosyanın 169'u zaten bugün reddediliyor.
- **Repo türü dosyalar:** README/CHANGELOG/docs → mevcut `metin_donustur` yolu (kod değil), `pyproject.toml`/`requirements.txt`/`package.json` → `KONFIG`/`BAGIMLILIK` düğümleri, `.github/workflows/*.yml` → `KONFIG` (CI), `tests/` → `TEST` düğümleri, `LICENSE` → lisans etiketi (`space_pack` manifestine `license` alanı).

### 4.6 Güvenlik: secret dedektörü ve redaksiyon şart

Bugün intake/secrets arasında hiçbir bağ yok (§1.4 kanıtı: `secrets.txt` → `cleaned/secrets/secrets.md` → LLM'e gider). Kod/repo intake'inde **alınmadan önce** çalışacak dedektör:

1. **Dosya adı/uzantı engeli (içeriği hiç alma):** `.env`, `.env.*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `id_rsa`, `id_ed25519`, `*credentials*`, `secrets.*`, `.npmrc`, `.pypirc`, `.netrc`. Log: `GIZLI dosya atlandi (icerik alinmadi): <ad>` (içerik loglanmaz).
2. **İçerik dedektörü (al, maskele, devam et):** regex'ler — `-----BEGIN [A-Z ]*PRIVATE KEY-----`, `AKIA[0-9A-Z]{16}`, `sk-[A-Za-z0-9_-]{20,}` / `sk-proj-…`, `gh[pousr]_[A-Za-z0-9]{20,}`, `xox[baprs]-…`, `(?i)(password|passwd|secret|api_key|apikey|token)\s*[:=]\s*['"][^'"]{6,}['"]`, `https?://[^/\s:@]+:[^/\s@]+@`, JWT (`eyJ…\.eyJ…\.…`), yüksek entropili 20+ kar token'lar (Shannon entropi ≥ 4.0 + en az 2 karakter sınıfı). **Maskeleme:** `sk-proj-****` / `"<REDACTED:api_key>"`; satır numarası ve desen türü `outputs/logs/secret_rapor.csv`'ye yazılır (`path,line,kind,action`), değer **asla** yazılmaz. Redaksiyon `cleaned`/meta/LLM'e gitmeden **önce** yapılır.
3. **Gerçek repo taraması (kanıt):** 202 takipli dosyada `password_assign` 6 dosya, `private_key_block` 1 dosya (`tests/test_admin_*`, `admin/assets.py` — test fixture'ları). Yani desenler test kodunda da geçebiliyor: dosyayı tamamen reddetmek testleri kaybettirir → **maskeleme** doğru politika; gizli dosya adlarında ise **tam engelleme**.
4. **Git meta:** `.git/` alınmaz; alınırsa `.git/config` remote URL'lerindeki kullanıcı:parola maskelenir; commit mesajları ayrı taranır.
5. **Lisans:** `LICENSE`, `COPYING`, `NOTICE`, `CITATION.cff` tespit edilip `DOSYA` düğümü + manifest `license` alanına yazılır (kod alıntısı/atıf uyumu için).

### 4.7 Çıktı ve uzay katmanları (ne nereye yazılmalı)

```
sources/raw/<repo>/...                 # ham kopya (kilitli/.git/.venv HARİÇ; secret redakte edilmiş kopya veya orijinal + ayrı maskeli cleaned)
cleaned/<repo>/<dosya-yolu>.md         # insan-okur markdown (kod fence'li; dosya özeti + sembol başlıkları) — mevcut cleaned/<slug>/<slug>.md ile çakışmayacak ad alanı
index/symbols.tsv                      # symbol_id, repo, path, lang, symbol_type, symbol_path, start_line, end_line, signature, tokens, chunk_id
index/code_map.json                    # repo haritası: dosya → modül doc, sembol listesi, import/çağrı sayıları, git özeti
index/callgraph.jsonl                  # {from_symbol, to_symbol, kind: calls|imports|inherits|tests, file, line}
index/vector/code_<repo>.meta.jsonl/.npy   # mevcut {book,p0,p1,text} + ek alanlar (path, symbol_path, start_line, end_line, kind)
outputs/logs/secret_rapor.csv
space_pack.py manifest: layers["code"] = {...}; books[].has_raw_pdf yerine has_raw_source (veya tür alanı)
space_explore.py: def / callers / file / symbol / read --lines|--symbol  (mevcut komutlar bozulmadan)
```

- `space_pack.py:639` ve `space_explore.py:260`'taki `has_raw_pdf` yalnız `sources/raw/<slug>.pdf`'e baktığından kod kitapları "ham PDF'i olmayan" listesine düşer; `has_raw_source` (tür + uzantı) alanı eklenmeli, `counts`'a `code_files/symbols/tests` girmeli (`compute_counts`, `kovan_grind.py:427-460`).
- `kovan_grind.py`'ye yeni aşamalar: `code` (repo/kod intake + AST çıkarımı; hızlı, CPU) ve isteğe bağlı `code_graph` (çağrı grafiği → `graph_*` ile aynı şemaya kod ontolojisiyle yazılır; `batch_extract` atlanır). `cards` kapısı (`kovan_grind.py:718-769`) kod kitapları için LLM'siz `build_code_cards` benzeri bir üreticiye veya kart üretiminin atlanmasına bağlanmalı (bugün her yeni cleaned kitap `cards` aşamasını tetikler → 11 dakikalık LLM'siz embed; kod için gereksiz).

---

## 5. Excel / PowerPoint kısa bakışı (kod ajanı gözüyle)

### 5.1 Bugünkü durum — kanıtlı

| Kontrol | Sonuç |
|---|---|
| Intake | `.xlsx` / `.pptx` → `_desteklenmeyen/` (deney §1.2'de ikisi de reddedildi) |
| `openpyxl` / `xlrd` | **YOK** → `pandas.read_excel(ucus_test.xlsx)` → `ImportError: Missing optional dependency 'openpyxl'. Use pip or conda to install openpyxl.`; gerçek 306 KB `data.xlsx` için `pandas.ExcelFile` de aynı hata |
| `python-pptx` (`pptx`) | **YOK** |
| `markitdown` 0.1.10 | **KURULU AMA KULLANILAMAZ:** `from markitdown import MarkItDown` → süreç **0xC0000005 (rc 3221225477)** ile çöküyor; kaynak `onnxruntime` (ve `magika`) import'unda çöküyor (`impcheck.py`). Ayrıca `markitdown/_markitdown.py:17,183` magika zorunlu; `converters/_xlsx_converter.py:17-18` `pandas + openpyxl`; `converters/_pptx_converter.py:21` `pptx` istiyor — yani openpyxl/python-pptx olmadan xlsx/pptx zaten dönüştüremezdi. `sistem_denetimi_2026-12-21.md:80`'de "docx/epub için markitdown köprüsü" fikri geçiyor; **bu makinede markitdown güvenilir değil** |
| `xlsxwriter` 3.3.6 | **VAR** (üretim/Test için xlsx yazabildik) |
| `pandas` 2.3.3, `numpy` | VAR (ama xlsx okuma için openpyxl'siz işe yaramaz) |

### 5.2 Stdlib OOXML prototipi (docx_metin'in kardeşi) — çalışıyor

`metin_donustur.py:153-183` `docx_metin` zaten `zipfile + xml.etree` ile OOXML okuyor. Aynı desen xlsx/pptx için de yeterlidir (dış bağımlılık yok, offline):

- **xlsx (`exp_office.py`, `exp_xlsx_real.py`):** `xl/workbook.xml` + `xl/_rels/workbook.xml.rels` + `xl/sharedStrings.xml` + `xl/worksheets/sheetN.xml` (`<c r="B6" t="s"><v>…`, `<f>AVERAGE(C2:C5)</f>`). Üretilen `ucus_test.xlsx` (2 sayfa, hücreler + 2 formül: `=AVERAGE(C2:C5)`, `=COUNTA(UcusKayitlari!A2:A5)`) tam okundu. Gerçek dosya `self_evolving_uav\.venv\...\aerosandbox\library\datasets\turbine_engines\data.xlsx` (306.752 byte): **4 sayfa** (`Civilian Turboprops` 846 satır/8.418 hücre/23 formül; `Civilian Turbojets` 1.247/17.023/215; `Military Turboprops` 651/5.999/0; `Military Turbojets` 1.400/13.515/2), toplam **4.144 satır, 44.955 hücre, 240 formül, 6.693 paylaşılan metin**, **0.50 sn**'de okundu.
- **pptx:** gerçek dosya yok; en küçük OOXML yapısı elle kurulup `ppt/slides/slideN.xml` (`a:t` metinleri) ve `ppt/notesSlides/notesSlideN.xml` (konuşmacı notu) stdlib ile çıkarıldı: `{'slide': 1, 'paragraflar': ['Ucus Kontrolu - Ozet', 'PID kazanci 1.2'], 'gorsel': 0, 'not': 'Konusmaci notu: grafik ekle.'}`.

### 5.3 KOVAN'a en doğal entegrasyon (öneri)

Markitdown'ın düz metin dökümü yerine **yapısal şema** (kod için sembol chunk'ı ne ise xlsx için hücre/tablo, pptx için slayt):

- **xlsx → `cleaned/<slug>/<slug>.md` + `index/xlsx_meta.json`:** sayfa başlıkları, her sayfa için `dimension` (A1:P846), başlık satırı tespiti (ilk dolu satır), tablo aralıkları (`A1:D6`), hücreler `A1=değer` / formüller `B6==AVERAGE(C2:C5)` (önbellek değeri varsa `→ değer`), sayfa özeti chunk'ı ("Sayfa 'Ozet': 2 satır, 2 sütun; A1='Toplam kayit', B1==COUNTA(...)") + satır-gruplu chunk'lar (ör. 30–50 satırlık bloklar) → sayfa/aralık atfı `[K: dosya, Sayfa!A1:D6]`. Formüller ayrı `KONFIG`/formül listesi olarak da indekslenir ("toplam kayıt formülü hangi hücrede?"). `pandas` yalnız sayısal özet (min/max/ort) için opsiyonel.
- **pptx → `cleaned/<slug>/<slug>.md` + `index/pptx_meta.json`:** her slayt `## Slayt N — <başlık>`, madde işaretleri, konuşmacı notları `> Not: …`, görsel/diagram yer tutucuları (`[gorsel: 2]`), tablolar; chunk = slayt (başlık + maddeler + not) → atıf `[K: dosya, Slayt 4]`. Görsellerin içindeki metin (OCR) P2'ye bırakılabilir; slayt başlığı/madde/not yapısal olarak yeterli.
- **neden markitdown değil / openpyxl yokken:** (a) markitdown bu makinede import çökmesi veriyor, (b) openpyxl/python-pptx kurulu değil ve pip erişimi/offline kısıtı belirsizken stdlib `zipfile+ET` bugün çalışıyor, (c) yapısal metadata (sheet/cell/formula/slide/notes) markitdown'da yok. P1'de `openpyxl` opsiyonel olarak eklenirse grafik/pivot/tarih biçimi gibi ayrıntılar için kullanılır; yoksa stdlib okuyucu yeterli.
- **Not (excel/pptx "her zerresine kadar" sınırı):** xlsx'te grafik/pivot/resim, pptx'te SmartArt/animasyon/görsel OCR stdlib ile çıkarılmaz; bunlar `uyarılar` listesine yazılır (sessiz kayıp yok).

---

## 6. Yol haritası ve iş sınıflandırması (kod/repo odaklı)

### P0 — Hızlı kazanımlar (≤ 3–4 kişi-gün; "yanlış olanı düzelt + Python kodunu kabul et")

| # | İş | Sınıf | Efor |
|---|---|---|---|
| P0-1 | `t[:500]` kırpmasını kaldır: `_all.meta.jsonl`'a tam `text` (veya `search_text` + `read` kaynağı) yaz; `ask_kovan.py:57` reranker ve `space_explore.py:836` `read` düzelir. Mevcut petekler için meta'yı `cleaned`'dan yeniden üret (embedding değişmez). | Hızlı | 0.5 gün |
| P0-2 | Sayfa işareti regex'ini satıra sabitle (`re.M`, `^…$`) veya kod chunk'larını ayrı kaynaktan besle; literal `<!-- s.N -->` çakışmasını kapat. | Hızlı | 0.25 gün |
| P0-3 | Intake'e **kod uzantıları** (`py, js, ts, tsx, jsx, json, yaml, yml, toml, ini, cfg, sh, ps1, sql, html, css, c, h, cpp, hpp, go, rs, java, rb, php, cs, ipynb, ...`) + `repo` klasörü kabulü; **dizin yok sayma logu** (sessiz kayıp yok); desteklenmeyen dosya listesi raporu. | Orta | 1 gün |
| P0-4 | **Secret dedektörü + redaksiyon** (`secret_tara.py`, saf Python): dosya adı engeli, içerik regex+entropi, `secret_rapor.csv`; `metin_donustur` ve kod dönüştürücüden önce çalışır. | Orta | 1 gün |
| P0-5 | **`kod_donustur.py` (Python, `ast`)**: sembol-bazlı chunk + dosya özeti + `index/symbols.tsv` + `index/callgraph.jsonl` + `index/code_map.json`; `cleaned/<slug>/<slug>.md` (fence'li, insan-okur); AST hata izolasyonu (`SyntaxError` → dosya düz metin + uyarı). | Orta | 1.5–2 gün |
| P0-6 | `space_pack`: `has_raw_source`/tür alanı, `layers["code"]`, manifest `license`; `counts`'a `code_files,symbols`. | Hızlı | 0.5 gün |
| P0-7 | `space_explore`: identifier splitting (fold'dan önce), `def`, `callers`, `file`, `read --lines/--symbol`; `search` çıktısında `path:satır`. | Orta | 1 gün |
| P0-8 | Excel/PowerPoint stdlib dönüştürücü (`tablo_donustur.py`: xlsx sayfa/hücre/formül, pptx slayt/not) + intake kabulü. | Orta | 1.5 gün |

**P0 kabul testleri:**
1. `inbox`'a `ornek_parser.py` + `README.md` + `secrets.txt` at → `kovan_grind.py --once` → intake `alinan=3`; `cleaned/ornek-parser/ornek-parser.md` + `index/symbols.tsv` 5 sembol içerir; `cleaned/secrets/secrets.md` içinde `sk-proj-` **geçmez** (`<REDACTED:api_key>`), `secret_rapor.csv` 2 satır.
2. `space_explore.py <petek> def parseFlightData` → `ornek_parser.py:37-39 [function] parseFlightData(path, limit=0) | "Kisa yol: …"` + tam kaynak (171 kar, 500'e takılmaz).
3. `space_explore.py <petek> search "parseFlightData"` → top1 `ornek_parser.py:37-39`; `search "parse flight data"` → top1 aynı sembol; `search "slugify"` → top1 `metin_donustur.py:47-53` (ikiz `pdf_bul_ve_indir.slugify` top5'te).
4. `callers fold` → 13 çağıran; `callers chunk_book` → `build_vector_index.main`, `retrieval_smoke.main`.
5. 36 dosyalık `runtime/scripts` kopyası: 401 sembol, 437 chunk, `t[:500]` kaldırıldıktan sonra `search "pid canli mi"` top1 `pid_alive`; prompttaki 11 soruluk sette top5 ≥ 10/11.
6. xlsx: 2 sayfalı `ucus_test.xlsx` → `cleaned/ucus-test/ucus-test.md` içinde `UcusKayitlari`, `B6 =AVERAGE(C2:C5)`, `Ozet!B1 =COUNTA(...)`; `index/xlsx_meta.json` 2 sayfa, 2 formül. `data.xlsx` 0.5–1 sn'de 4 sayfa/44.955 hücre.
7. Regresyon: mevcut `tests/test_grinder.py`, `tests/test_metin.py`, `tests/test_fact_cards.py`, `tests/test_kanit_sayfa.py` yeşil; `aero-control` peteği yeniden indekslenmeden `search/read` önceki sonuçları korur (veya meta yeniden üretimi ayrı migrasyon adımı).

### P1 — Orta vadeli (≈ 1–2 hafta; çok dil + repo haritası + arama kalitesi)

| # | İş | Sınıf | Efor |
|---|---|---|---|
| P1-1 | **tree-sitter** çok dil (Python, JS/TS, Go, Rust, C/C++, Java, C#…): `pip install tree-sitter tree-sitter-language-pack`; **offline/erişim kısıtı** varsa: opsiyonel bağımlılık + yoksa pygments (kurulu, 602 lexer) + regex/satır yedeği; Python'da ast her zaman öncelikli. | Büyük/Orta | 3–5 gün |
| P1-2 | Repo intake: klasör/zip/`git clone` (P1'de yerel klasör + zip; klon P2), filtre listesi (§4.5), `.gitignore` farkındalığı, `repo_map.md` üretimi, README/docs mevcut metin hattına, `pyproject/requirements/package.json` → `KONFIG`/`BAGIMLILIK`, CI dosyaları → `KONFIG`, testler → `TEST`. | Orta | 3–4 gün |
| P1-3 | Kod ontolojisi (`code_ontology.yaml` + `profile: code`): `graph_entities/edges` şemasına AST'den deterministik yazım; `callers`/`calls` için `callgraph.jsonl`; `build_fact_cards` yerine kod için LLM'siz "sembol kartı" (ad + imza + docstring + çağrılar + çağıranlar + dosya:satır) ve `cards.npy`'ye opsiyonel embed. | Orta | 3–4 gün |
| P1-4 | Hibrit arama: sembol tam eşleşme > identifier-split BM25 > vektör + rerank; `space_explore search --code`; değerlendirme seti (30 kod sorusu, `runtime/scripts` + `self_evolving_uav`) ve Recall@5 ölçümü; büyük repolarda ANN/LanceDB'ye geçiş eşiği. | Orta | 3–4 gün |
| P1-5 | Excel/PPTX yapısal md + metadata (§5.3), sayfa/slayt atıflı `space_explore` okuma; `pandas` sayısal özet (opsiyonel). | Orta | 1–2 gün |
| P1-6 | Dokümantasyon + testler: `docs/grinder.md` güncellemesi, `tests/test_kod.py` (ast sembol sayımı, `parseFlightData` senaryosu, secret redaksiyonu, 500 kar sınırı), `tests/test_office.py` (stdlib xlsx/pptx). | Hızlı/Orta | 1–2 gün |

**P1 kabul testleri:**
1. `self_evolving_uav` klasörü (`--repo`) → 202 takipli dosyadan `.venv` 14.857 dosya, `artifacts` 1.801 dosya, `.git` 389 dosya **alınmaz** (rapor: `atlanan=…`); 122 `.py` → **2.125 sembol, 0 parse hatası, ≤ 5 sn** AST + indeks; 46 test dosyası `TEST` düğümü; `.github/workflows/ci.yml` `KONFIG`.
2. `space_explore def run_script` → `kovan_grind.py:316-412 [function] run_script(script: Path, args, env: dict, timeout_s: float, log: GrindLog, tag: str) -> dict`; `callers run_script` → 7 çağıran; `callers GrindLog.write` → 20 çağıran.
3. `git` gerektirmeyen repo haritası: `space_explore file metin_donustur.py` → 16 sembollük repo-map satırları + modül docstring'i + import özeti (≤ 1.200 token).
4. `.env`, `*.pem`, `id_rsa` repo içinde varsa intake'te hiç okunmaz; `tests/test_admin_tls.py` gibi dosyalarda özel anahtar bloğu `<REDACTED:private_key>` olur, test dosyası yine indekslenir; `secret_rapor.csv` satır sayısı ≥ 1.
5. Excel: `data.xlsx` → 4 sayfa, `Civilian Turbojets` 1.247 satır, 215 formül metadata'da; `space_explore search "AVERAGE C2:C5"` → `ucus-test` sayfası, `B6` atfı.

### P2 — Büyük iş (≈ 2–4 hafta; git geçmişi, etki analizi, ölçek)

| # | İş | Sınıf | Efor |
|---|---|---|---|
| P2-1 | **Git geçmişi katmanı:** `--repo <url|yol> --ref <dal|commit>` ile klonlama/checkout; commit düğümleri (`COMMIT`), `DEGISTIRDI`, `YAZAR`, `DAL`, `ETIKET`; commit mesajı + değişen dosya/sembol diff'i; `git blame` ile satır→commit; "hangi commit neden değiştirdi" kartları (`space_explore history <dosya|sembol>`). Ölçek örneği `self_evolving_uav`: 111 commit, 12 dal, 553 dosya-değişim olayı, 8 etiket. | Büyük | 5–8 gün |
| P2-2 | **Etki analizi:** `callers --depth 2+` (döngü kırma, belirsiz adları `Class.method` bağlamıyla çözme), `tests` → `TEST_EDER` ile "bu fonksiyonu değiştirirsem hangi testler kırılır", `git diff` → etkilenen semboller raporu. | Orta/Büyük | 4–6 gün |
| P2-3 | **LLM'siz graf + isteğe bağlı LLM zenginleştirme:** docstring'siz sembollere (scripts %60, repo %21) kısa `desc` üretimi; maliyet sınırı ve checkpoint; LLM çıktısı yalnız `desc`/`ozet` alanına yazılır, graf kenarları AST'den gelir. | Orta | 3–5 gün |
| P2-4 | **Ölçek ve kalite:** 10k+ dosyalı repolar için ANN/LanceDB (mevcut `olcek_bench.py` altyapısı), artımlı git-diff tabanlı yeniden indeksleme (tüm repo değil, yalnız değişen dosya/sembol), çoklu repo (monorepo/alt modül), kod için 30+ soruluk eval ve kalibrasyon. | Büyük | 5–10 gün |
| P2-5 | **Diğer dillerin derin desteği:** tree-sitter sorgularıyla çağrı/impor/miras çıkarımı (JS/TS, Go, Rust, C/C++, Java, C#), notebook (`.ipynb` hücre→sembol), SQL/HTML/CSS yapısal chunk. | Büyük | 5–10 gün |
| P2-6 | Excel/PPTX ileri: grafik/pivot/resim uyarı listesi, OCR (P2), xlsx formül bağımlılık grafiği (`B6 → C2:C5` `HESAPLAR` kenarı). | Orta | 2–4 gün |

**P2 kabul testleri:**
1. `space_explore history orchestrator/cli.py` → son 10 commit (hash, tarih, yazar, mesaj, değişen semboller); `history `run_script`` → son değiştiren commit + diff özeti; `git` olmayan ortamda aşama net hata verir/atlanır (koşuyu öldürmez).
2. `callers acquire_lock --depth 2` → `run_script/run_cycle/main` zinciri (kovan_grind içi); `etki "chunk_book"` → `build_vector_index.main`, `retrieval_smoke.main` + bunlara bağlı testler.
3. Artımlı indeks: repoda 1 dosya değişince yalnız o dosyanın sembolleri yeniden embed edilir (süre < 2 sn); eski `_all.npy` bozulmaz.
4. 30 kod sorusu eval: top-5 Recall ≥ %90, atıf doğruluğu (dosya:satır) %100 örneklemde doğrulanır; `git commit gecmisi` gibi kapsam dışı sorularda "kapsam dışı" cevabı (yanlış-pozitif kelime eşleşmesi yerine).

---

## 7. Bulgu tablosu (önem derecesi + kanıt)

| # | Önem | Bulgu | Kanıt |
|---|---|---|---|
| B1 | **Kritik** | Kod/repo desteği **0**: `.py/.js/.ts/.json/.yaml/.toml/.sql/.html/.css/...` intake'te `_desteklenmeyen/`'e gider; `.docx/.txt/.md/.pdf` dışı hiçbir tür kabul edilmez. | `kovan_grind.py:42, 586-594`; `metin_donustur.py:38, 214-216`; deney: 28 dosya → `alinan=5, desteklenmeyen=23` |
| B2 | **Kritik** | Inbox'a atılan **repo klasörü tamamen sessizce yok sayılır**: log yok, sayım yok, `inbox_pending=0` der; içindeki `.git/.env` dokunulmadan kalır; `.zip` repo `_desteklenmeyen`'e gider. | `kovan_grind.py:418-424` (`p.is_file()`); §1.2 deneyi (`uav-repo/` kaldı, `bekleyen: 0`) |
| B3 | **Kritik** | `t[:500]` kırpması: `_all.meta.jsonl`'daki `text` chunk'ın ilk 500 karı; BM25, `read`, reranker hep bunu görür; embedding 512 token (~1.400–1.740 kar) keser. 36 dosyalık scripts'te 401 sembolün **%89.8'i** embedding'de, **%95.5'inin adı** aramada görünmez; meta'da dosya metninin ort. **%90.5'i** yok (embedding ise yalnız ilk 512 token'ı görür). | `build_vector_index.py:67, 87-94`; `ask_kovan.py:45, 57, 104`; `space_explore.py:483, 836`; §2.2–2.3 ölçümleri (kovan_grind: 1 chunk 39.587 kar, meta %1.3; space_explore: ilk 1.740 kar = yalnız docstring) |
| B4 | **Kritik** | `chunk_book` kod için yapısal olarak yanlış: tek sayfa = tek dev chunk (2400 yalnız sayfalar arası); sayfa > 2400 bölünmez; kodda sembol/sınıf ortadan kesilir (çok sayfalı simülasyonda 16 sembolden 3'ü chunk sınırında bölündü; `batch_extract.chunk_file` 4000/200'de %62–82'si pencere sınırında kesik). | `build_vector_index.py:22-59`; `batch_extract.py:49-53`; §2.2, §2.4 |
| B5 | **Kritik** | **Secret redaksiyonu yok**: `secrets.txt` (`sk-proj-…`, `DB_PASSWORD=…`) intake'ten geçip `cleaned/secrets/secrets.md`'ye aynen yazıldı; sonraki aşamada LLM istemine gider. `.env` yasağı yalnız agent kuralı; kodda dedektör yok. | §1.4 deneyi (`"sk-proj-" in sec == True`); `grinder.md:109`; `batch_extract.py:146-152` |
| B6 | **Kritik** | Sayfa işareti regex'i içerikle çakışıyor: dosya/docstring içinde literal `<!-- s.1 -->` geçen kaynaklarda (`metin_donustur.py`, `marker_dilimli.py`) `chunk_book` sahte sayfa sınırı açıyor → 1 sayfa olması gereken dosya 2 chunk `[646, 10239]`, `marker_dilimli` 8 chunk. | `build_vector_index.py:26`; §2.1(4), §2.2 |
| B7 | **Orta** | Arama tokenizasyonu camelCase/PascalCase'i bölmez (`parseFlightData` → tek token `parseflightdata`; snake_case bölünür); gerçek `space_explore search` FLAT petekte `parseFlightData` → **0**, `slugify` → **0**, `chunk_book` → yanlış kitap (`batch-extract`). | `space_explore.py:72, 75-77, 461-464`; §3.1–3.2 çıktıları |
| B8 | **Orta** | LLM graf çıkarımı kod için uygun değil: `ontology.yaml` uçuş alanına özgü 7 varlık/6 ilişki; tip setinde DOSYA/FONKSIYON/CAGRIR yok; 4000/200 pencere + yüzlerce LLM çağrısı (scripts ≈110, `self_evolving_uav` ≈896 pencere) oysa `ast` ile 122 dosya **1.73 sn**, 2.125 sembol, 0 hata. | `ontology.yaml:1-46`; `batch_extract.py:35-53, 63-67`; `graf_norm.py:17-47`; §2.4, §4.4 |
| B9 | **Orta** | Tokenizasyon/sembol araması prototipi işe yarıyor: 11 kod sorusunda top1 **5/11 → 9/11**, top5 **7/11 → 10/11** (sembol chunk + identifier split + alan ağırlığı); ast grafı 639 çağrı kenarı, 28 iç import, 2 miras, 14 test dosyası/227 test fonksiyonu/11 modüle `TEST_EDER`; 401 sembolün %81.5'i 512 token'a sığar (437 chunk). | `exp_retrieval.py`, `exp_ast.py`, `exp_ast2.py`, `exp_final_stats.py` çıktıları |
| B10 | **Orta** | `space_pack`/`space_explore` kod kitaplarını "ham PDF'i olmayan kitap" sayar: `raw_slugs` yalnız `*.pdf`; `has_raw_pdf` yalnız `sources/raw/<slug>.pdf`; `sources` katmanı `sources/raw/*.pdf`; `read` sayfa (tam sayı) ister, satır/sembol kavramı yok; TOC `def/class` görmez. | `space_pack.py:609-614, 639, 698-700, 820-824, 303-348`; `space_explore.py:260, 303, 322-329, 774-840` |
| B11 | **Orta** | Excel/PowerPoint bugün 0 destek + ortam kırık: `openpyxl`/`xlrd`/`python-pptx` YOK (`pandas.read_excel` → `ImportError: Missing optional dependency 'openpyxl'`); `markitdown` 0.1.10 kurulu ama import'ta **0xC0000005** çöküyor (onnxruntime/magika); kaynak kodu xlsx için openpyxl, pptx için python-pptx istiyor. Stdlib `zipfile+ET` prototipi gerçek 306 KB xlsx'i **0.50 sn**'de (4 sayfa, 44.955 hücre, 240 formül) ve pptx slayt metni+notu okuyor. | §5.1–5.2; `exp_office.py`, `exp_xlsx_real.py`, `impcheck.py` |
| B12 | **Düşük/Orta** | Gerçek repo profili: `self_evolving_uav` 111 commit/12+16 dal/8 etiket/202 takipli dosya (122 `.py`) → KOVAN bugün %16'sını (33 belge) kabul eder, kodu %0; filtre olmadan `.venv` 14.857 dosya/677 MB, `artifacts` 1.801 dosya/2.759 MB, `.git` 389 dosya/18.4 MB. Secret taramasında 6 dosyada parola deseni, 1 dosyada özel anahtar bloğu (test fixture'ı) → maskeleme gerekli. | `exp_repo.py` çıktısı; §1.3, §4.6 |
| B13 | **Düşük** | Yol haritası/belgeler kod/repo'yu hiç içermiyor: `README.md:213-235` ve `docs/grinder.md` yalnız PDF/txt/md/docx'ten söz eder; `sistem_denetimi_2026-12-21.md:80` markitdown köprüsünü önermiş ama o bu makinede çalışmıyor. | `README.md:213-235`; `grinder.md:109, 309-310`; `impcheck.out` |

---

## 8. Özet — "KOVAN bugün her çeşit kodu/repoyu her zerresine kadar işleyip uzayını genişletebiliyor mu?"

**Hayır — kod/repo için sıfır destek; belge (txt/md/docx/pdf) ve kısa Excel/PPTX için de yapısal boşluk var.**
- **Bugün olan:** yalnız `.pdf/.txt/.md/.docx`; bunların içinde `.py` yok, klasör yok, zip yok, git yok. `requirements.txt`/`README.md` gibi repo dosyaları "belge" olarak kabul edilir; asıl kod reddedilir. Excel/PPTX reddedilir; pandas/markitdown bu makinede çalışmaz (openpyxl/python-pptx yok, markitdown import çökmesi).
- **Kırılma noktaları:** `t[:500]` (arama+rerank+read), 512 token embedding (tek sayfa = tek dev chunk), sayfa-işareti regex'inin içerikle çakışması, camelCase bölmeyen BM25, LLM'e bağımlı/uçuş-ontolojili graf, secret redaksiyonunun hiç olmaması.
- **Minimum gereken (P0):** `t[:500]` kaldır + satır-sabit regex + **`kod_donustur.py` (Python `ast` sembol chunk'ları, dosya özeti, `symbols.tsv`, `callgraph.jsonl`, `code_map.json`)** + intake'e kod uzantıları/kod klasörü + **secret redaksiyonu** + `space_explore def/callers` + identifier splitting + `space_pack` kod katmanı; Excel/PPTX için stdlib OOXML dönüştürücü. Bu P0 ile "bir `.py`/repo at → *X fonksiyonu nerede tanımlı, ne yapar, kim çağırır?* sorusuna `dosya:satır` + tam kaynak + docstring atfıyla cevap" çalışır hâle gelir (prototip: 36 dosya → 437 chunk, 11 soruda top5 10/11).
- **Sonra (P1–P2):** tree-sitter çok dil + repo haritası + filtreler (`.git/.venv/node_modules/artifacts/...`) + kod ontolojisiyle deterministik graf + git geçmişi/diff/blame + etki analizi (`callers`, `TEST_EDER`) + ölçek (ANN, artımlı indeks).

---

### Ek A — Ortam paket kontrolü (`probe.py`, `impcheck.py`)

- **VAR:** `ast` (stdlib), git CLI, rg, pygments 2.21.0 (602 lexer), tokenizers 0.23.3, tiktoken 0.14.0, pandas 2.3.3, numpy 2.4.6, xlsxwriter 3.3.6, yaml, fitz (PyMuPDF), bs4, lxml 6.2.1, PIL, networkx 3.6.1, pdfplumber 0.11.10, pypdf 7.4.0, markdownify 1.2.4, markitdown 0.1.10 (bozuk, aşağıda).
- **YOK:** openpyxl, xlrd, python-pptx (`pptx`), python-docx (`docx`), tree-sitter (+ `tree_sitter_languages`, `tree_sitter_python/js/ts`), ctags, pandoc, soffice, `magic`, `chardet`, `mammoth`, `odf`, `olefile`, `mistune`.
- **Import çökmesi (rc 3221225477 = 0xC0000005):** `onnxruntime`, `magika`, `markitdown`, `markitdown._markitdown`. `fitz/PIL/bs4/lxml/pandas/xlsxwriter/pygments/tokenizers/tiktoken/yaml` sorunsuz import edildi.
- **Not:** `sentence_transformers`/`torch` bu analizde hiç import edilmedi (kural: GPU/model çağrısı yok).

### Ek B — Kaynak dosya:satır dizini

- `scripts/kovan_grind.py`: 8, 42 (`SUPPORTED_EXTS`), 418-424 (`inbox_files`), 427-460 (`compute_counts`), 557-660 (`stage_intake`), 586-594 (desteklenmeyen), 601-623 (boş/imza kontrolleri), 673-698 (`stage_convert`), 707-715 (`stage_graph`), 718-769 (`stage_cards`), 772-776 (`stage_pack`).
- `scripts/metin_donustur.py`: 38 (`DESTEKLENEN`), 47-53 (`slugify`), 56-65 (`oku_metin`), 68-76 (`sayfala`), 79-84 (`md_kur`), 153-183 (`docx_metin`), 199-293 (`isle`).
- `scripts/build_vector_index.py`: 22 (`MAX_CHARS=2400`), 24-59 (`chunk_book`), 67 (`max_seq_length=512`), 87-94 (`texts`, meta `t[:500]`).
- `scripts/batch_extract.py`: 35-47 (SYSTEM/USER_TMPL), 49-53 (`chunk_file` 4000/200), 55-61 (`load_chunks`), 63-67 (`load_ontology`), 146-152 (`run_batch`).
- `scripts/space_explore.py`: 39-54 (USAGE), 72 (`TOKEN_RE`), 75-77 (`fold`), 260 (`has_raw_pdf`), 322-329 (katmanlar), 452-532 (`cmd_search`), 592-647 (`cmd_card`), 678-768 (`cmd_entity`), 774-840 (`cmd_read`).
- `scripts/space_pack.py`: 277-348 (`extract_toc`), 466/470/564 (şablon), 609-614 (`raw_slugs`), 639 (`has_raw_pdf`), 698-700 (not), 820-824 (`sources` katmanı).
- `scripts/ask_kovan.py`: 45 (`max_seq_length=512`), 57 (`meta[i]["text"]` reranker), 104.
- `scripts/graf_norm.py`: 17-47 (tip düzeltmeleri); `scripts/kovan_paths.py`: 200-255 (`resolve_model_dir` — salt yol çözümü, model yüklemez).
- `D:\kovan\spaces\aero-control\ontology.yaml`: 1-46 (7 varlık, 6 ilişki).
- `docs/grinder.md`: 109, 309-310, 316-320; `docs/sistem_denetimi_2026-12-21.md`: 80, 119; `README.md`: 213-235.
- `runtime/models/hf/hub/models--BAAI--bge-m3/snapshots/5617a9f6…/tokenizer.json` (yalnız tokenizer; token sayımı için).

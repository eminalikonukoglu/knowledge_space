# KOVAN 2.0 — 6. Tur Kapasite Uygulama Kaydı (5 ajan + veri hattı)

**Tarih:** 2026-12-22 · **Plan:** `docs/kapasite_uygulama_plani_5ajan.md` (D26) · **Temel:** `docs/kapasite_1..5_*.md` (commit `ee65a65`)
**Kod commit'leri:** `894fb08` (Dalga A) · `19238fd` (Dalga B) · veri/docs commit'i bu belgenin sonundadır.
**Kullanıcı isteği:** *"5 agent ile uygula"* — 5 ajanlık kapasite planının (P0-1…P0-4 + bütünlük + paket v2 + 5. tur veri kapanışı) uygulanması.

---

## 1. Özet

| Plan maddesi | Durum | Ana dosyalar | Testler |
|---|---|---|---|
| **P0-1** Tam metin meta + tazelik + `meta_onar` + prompt bütçesi | ✅ | `build_vector_index.py` (`text=t`, stamp, kind/loc/symbol, atomik), `meta_onar.py` (yeni), `ask_kovan.py` (1800 kar/chunk, 4000/8000 token bütçe) | `test_vektor_meta.py` 32 · `test_meta_onar.py` 11 |
| **P0-2** Ofis/tablo/slayt: xlsx, pptx, csv/tsv, html, epub, ipynb + `table`/`slide` | ✅ | `ofis_donustur.py` (yeni, stdlib A + openpyxl/pptx/calamine B), `space_ofis.py` (yeni), `metin_donustur.py` (12 uzantı, UTF-16/ikili ret, docx zengin) | `test_ofis.py` 21 · `test_metin.py` 24 |
| **P0-3** Kod/repo: Python AST sembol + `symbols.tsv` + repo haritası + `symbol`/`def`/`repo` | ✅ | `kod_donustur.py`, `repo_donustur.py`, `sembol_indeksi.py`, `space_kod.py` (hepsi yeni) | `test_kod.py` 24 · `test_repo.py` 10 |
| **P0-4** Gizlilik redaksiyonu + makro/şifreli OLE/zip-bomb/harici formül | ✅ | `gizlilik_tara.py` (yeni; 9 desen + PII opsiyonu, dosya adı reddi, `dosya_denetle`, `rapor_yaz`) | `test_gizlilik.py` 30 |
| **Bütünlük/tazelik** (K2·K4) | ✅ | `marker_runner.py` (done mtime, `_log_ok` düzeltme, `native_kalite` kapısı, `marker_dilimli` bağlama, `--kuru-kosu`), `batch_extract.py` (state budama, `--kitap --temizle`, `GRAF_KINDS=("book",)`) | `test_marker_dilimli.py` 58 · `test_batch_extract.py` 22 · `test_grinder.py` 31 |
| **Entegrasyon + paket v2** | ✅ | `kovan_grind.py` (14 uzantı, repo klasörü intake, gizlilik/makro kontrolleri, convert 4 alt adım, norm=graf_norm+kanit_sayfa, cards=kart_sayfa+md-sha tetiği), `space_explore.py` (`read` cleaned md'den tam sayfa, `table/slide/symbol/def/repo`, `search --kind`, camelCase tokenizer, `books` tür sütunu + tam sığma, `overview` v2), `space_pack.py` (`kovan-space/2`), `templates/SPACE_GUIDE.template.md` | `test_pack_v2.py` 13 · `test_entegrasyon.py` 21 · 144 regresyon |
| **5. tur veri kapanışı** (18 PDF + naval + meta onarım + graf/kart/pack + kalibrasyon + eval) | §5'te | gerçek space `D:\kovan\spaces\aero-control` | tam suite **459 test OK** (227 taban → +232) |

**Test sayısı:** 227 (taban) → 431 (Dalga B) → 443 (reranker pencere +12) → **459 OK** (panel +16; GPU/LLM'siz). Yeni test dosyaları: `test_ofis`, `test_vektor_meta`, `test_meta_onar`, `test_kod`, `test_repo`, `test_gizlilik`, `test_pack_v2`, `test_entegrasyon`, `test_rerank_pencere`, `test_panel`; genişletilenler: `test_metin`, `test_marker_dilimli`, `test_batch_extract`, `test_grinder`.

**Ek (kullanıcı isteği):** `scripts/kovan_panel.py` — hafif yerel arayüz (`docs/panel.md`): kuyruk (inbox bekleyen, aşamalar, ilerleme %, son hatalar), kaynaklar (CPU/RAM/GPU/disk/süreçler), çıktılar (manifest v2 sayaçları: eser/chunk/varlık/ilişki/kart + tür, eşleşme oranları, boyutlar, katmanlar, eser listesi) ve **her tür dosya/klasör** yükleme (`inbox/`'a; `--space`/`--port 8090`). Test: `test_panel.py` 16 test.

**Kurulan kütüphaneler (Dalga 0 — 7 üst düzey → 9 paket, 6 indirme; hepsi MIT/BSD):**
`openpyxl 3.1.5` · `python-calamine 0.11.0` · `python-pptx 1.0.2` · `python-docx 1.2.0` · `mammoth 1.13.1` · `tree-sitter 0.27.0` · `tree-sitter-language-pack 2.2.0` (+ `et-xmlfile 2.0.0`, `cobble 0.1.4`).
Kurulmayanlar (gerekçe plan §2.3): markitdown (onnxruntime import çöküşü), docling (ağır/torch), kreuzberg (opsiyonel yedek), unstructured, ebooklib/detect-secrets/oletools/trafilatura/nbformat (stdlib veya mevcutlar yeter), MinerU/trufflehog (AGPL).

---

## 2. Ajan ajan yapılanlar

### U1 — Ofis ve Format Ajanı (P0-2)
- **`scripts/ofis_donustur.py` (yeni):** `DESTEKLENEN = (xlsx, xlsm, pptx, csv, tsv, html, htm, epub, ipynb)`; `donustur_eser(src, slug)` (saf) + `isle(space, redo, sessiz)` + `main` + `intake_dogrula`.
  - **A yolu (stdlib):** `zipfile`+`defusedxml`; xlsx: sayfa/rel/styles/sharedStrings/hücre `t,s,f,v,is`, merge, yorum, tablo, gizli sayfa, adlandırılmış aralık, tarih (1900/1904); pptx: `presentation.xml` sırası, paragraf/düzey, tablo, görsel sayısı, notlar; csv/tsv: ayırıcı algılama + cp1254/UTF-16; html: bs4+markdownify (script/style/on* atılır); epub: container→OPF spine→bölüm; ipynb: hücre + kısa çıktı özeti.
  - **B yolu:** openpyxl `read_only` iki geçiş (formül + önbellek), python-pptx; A ve B aynı md/meta/indeksi üretir (`meta["engine"]` farkı).
  - Biçim: her blok ≤ 2400 kar, tekil artan `<!-- s.N -->`; `_meta.json` (kind, sheets[{no,name,pages,range,rows,cols,formulas,hidden}], slides[{no,title,pages,bullets,has_notes,notes_chars,images,tables}], …); `index/tables/tables.jsonl` + `index/slides.jsonl` kitap bazlı atomik güncelleme; `outputs/logs/ofis_donustur.csv`.
- **`scripts/metin_donustur.py`:** `DESTEKLENEN` 12 uzantı; ofis uzantıları `ofis_donustur`'a devreder; `oku_metin` BOM/UTF-16/cp1254/charset-normalizer + NUL/boş reddi; `intake_dogrula`; docx zengin (mammoth+python-docx, yoksa eski `docx_metin`); `_meta.json` (`kind`, `redacted`); `ofis_donustur` importu dayanıklı (`try/except` + lazy `_ofis()`; modül yoksa txt/md/docx aynen çalışır).
- **`scripts/space_ofis.py` (yeni, stdlib):** `cmd_table(space, book, sheet, range_=None, formula=False)` (fold/no ile sayfa, özet + ilk 40 satır veya `--range` hücre kesiti `A1=…` / `C2 =A2*B2 (önbellek: 12)`, `--formula`, csv desteği), `cmd_slide(space, book, no)` (başlık+maddeler+notlar+görsel/tablo sayısı). Hatalar `hata: …`.
- **Sınırlar:** `.xls/.ods/.ppt/.doc/.odt` yok; görsel/OCR yok; formül değerlendirilmez, değer önbellekten; tarih/sayı biçimi sezgisel; xlsx sayfa başına 50.000 satır / 200 sütun kırpma; CSV 500 satır/2400 kar blokları; redaksiyon md'ye uygulanır (ham `_meta` başlıkları ham kaynaktan).

### U2 — Temsil Derinliği ve Tazelik Ajanı (P0-1)
- **`scripts/build_vector_index.py`:** `"text": t` (tam metin; 500 kırpma kalktı); meta v2: `{book,p0,p1,text,kind,loc,symbol?,symbol_type?,lang?}` (`loc`: py `Lx-Ly`, repo `path:Lx-Ly`, xlsx `Sayfa!Aralık`, pptx `slayt N`, aralık `s.a-b`); `_all` dedupe `sha1(tam metin)`; `<slug>.stamp.json` (`md_sha1, md_mtime, chunks, model, seq, built_at`) ile tazelik; `--yenile <slug>`; npy/meta/stamp atomik; satır uyumsuzluğunda kitap `_all`'a alınmaz + `HATA`, rc=1; boş `_all` yazılmaz. `chunk_book` algoritması **değişmedi** (72 kitap → 23.628 chunk birebir). Kod chunk'ında gömme öneki `slug | symbol | text`.
- **`scripts/meta_onar.py` (yeni):** yeniden gömme yapmadan meta onarımı — `chunk_book(md)` ile satır sayısı `E.shape[0]` eşitse tam metinli meta + stamp yazar (npy'a dokunmaz); değilse `yeniden_gomme_gerekli` (dokunmaz, eski hizalı satırlarıyla `_all`'da kalır); `_all.meta.jsonl` + `_all.npy` aynı tam-metin maskesiyle atomik yeniden kurulur; yedek `index/vector/_meta_bak_<ts>/`; rapor `outputs/logs/meta_onar_<ts>.json`; `--kuru-kosu` hiçbir şey yazmaz; idempotent.
- **`scripts/ask_kovan.py`:** `_chunk_kirp` (≤1800 tam; uzun → baş 1200 + `\n…\n` + son 500), `_baglam_kur` (tahmini token = kar/4; hedef 4000 / sert 8000; kartlar dahil; düşük skorlu chunk/kart düşer), `_prompt_kur`; `answer/retrieve_cards` imzası ve çıktı biçimi korundu.
- **Not (açık nokta):** `meta_onar` yalnız satır sayısı + stamp sha çelişkisine bakar; stamp yokken aynı chunk sayısında kalan içerik değişimi görülmez → `build_vector_index --yenile <slug>`.

### U3 — Kod ve Repo Ajanı (P0-3 + hafif repo)
- **`scripts/kod_donustur.py` (yeni):** stdlib `ast` + `tokenize.detect_encoding`; üst düzey `def/async def/class` + sınıf metotları (property/staticmethod/classmethod/async dahil; dekoratörler satır aralığına dahil; iç içe tanımlar üst gövdede); `sembol_cikar`, `donustur_eser`, `isle`. Modül sayfası + sembol sayfaları (`## def ad (Lx-Ly)`, `## method Foo.bar (Lx-Ly)`), blok ≤ 2400 kar ve tekil `<!-- s.N -->`; uzun sembol ardışık bloklara bölünür (aynı ad, `symbols.jsonl`'de ayrı `no`); `gizlilik_tara.redakte` hook'u; `symbols.jsonl` şeması `{no,name,type,container,line_start,line_end,signature,doc_chars,doc}`; `outputs/logs/kod_donustur.csv`; SyntaxError/boş/ikili → hata logu, koşu ölmez; sonunda `sembol_indeksi.yaz`.
- **`scripts/repo_donustur.py` (yeni):** `isle(space, repo_dir=None, slug=None, …)`; `.git` varsa `git ls-files -z`, yoksa `os.walk` + `.gitignore`; atlanan dizinler/ikili/boyut (>5 MB)/dosya sayısı (>5000); gizli adlar (`gizlilik_tara.dosya_adi_reddi` veya minimal liste) içerik okunmadan atlanır (`files.tsv` kind=secret); `.py` sembol sembol, metin/config dosyaları `## <yol>` + içerik; `sources/repos/<slug>/` kopyası (.git/venv/gizli hariç); çıktı: `cleaned/<slug>/<slug>.md`, `symbols.jsonl` (path'li), `_meta.json` (kind=repo, files, langs, loc, symbols), `index/repos/<slug>.json`, `index/repo_map.md` (≤ 6 KB), `index/files.tsv` (6 sütun; `path="<slug>/<repo-göreli>"`), `sembol_indeksi.yaz`.
- **`scripts/sembol_indeksi.py` (yeni):** `cleaned/*/symbols.jsonl` → `index/symbols.tsv` (başlık: `book\tpath\tname\ttype\tcontainer\tline_start\tline_end\tsig\tdoc90\tno`; fold'lu sıralama, atomik); `oku(space)`.
- **`scripts/space_kod.py` (yeni, stdlib):** `cmd_symbol(space, ad, limit=10)` (fold + alt-dizi; tam ad → önek → alt-dizi; `oku: read <kitap> <no>` ipucu), `cmd_repo(space, ad, tree, symbols, hot, file)`.
- **Smoke:** runtime'ın 49 `.py` dosyası (HEAD `a5f5e39`) → **759 sembol, 0 hata** (K5 ölçümüyle birebir).
- **Sınırlar:** yalnız Python `ast` (JS/TS/Go/Rust/C… düz metin sayfası; tree-sitter kurulu, P1-1'de aktif); iç içe tanımlar ayrı sembol değil; sınıf bloğu metot gövdesini de içerir (metotlar ayrıca kendi bloklarında); repo kopyası ham; git geçmişi katmanı kapsam dışı.

### U4 — Güvenlik, Risk ve Bütünlük Ajanı (P0-4 + bütünlük)
- **`scripts/gizlilik_tara.py` (yeni, stdlib):** `redakte(metin, pii=False)` — PRIVATE_KEY, AWS_AKIA, OPENAI_SK, GITHUB, SLACK, GOOGLE_API, JWT, URL_KREDENS, PAROLA_ATAMA (TR `şifre/parola/anahtar` dahil) + opsiyonel PII_IBAN/PII_TCKN (mod-97/kontrol haneli); yalnız değer `[REDACTED:<TUR>]`; istisnalar (example/changeme/placeholder/xxx/\<...\>/${...}/os.environ/getenv/saf hex hash); idempotent; ham değer bulgu/raporda yok. `dosya_adi_reddi` (`.env`, `.env.*`, `id_rsa*`, `id_ed25519*`, `*.pem/.key/.p12/.pfx/.kdbx`, `credentials*.json`, `service_account*.json`). `dosya_denetle`: OLE başlığı → red; bozuk zip → red; zip-bomb (>20.000 üye, açılmış >200 MB, oran >100×), `..`/mutlak yol, şifreli zip, `vbaProject.bin` → red; `<f>` içinde WEBSERVICE(/DDE/CALL(/EXEC( → `harici-formül` uyarısı; HTML `<script`/` on*=` → `html-script` uyarısı. `rapor_yaz` CSV (`file,slug,tur,satir,adet,at` — değer yok). CLI: `--tara`, `--kuru-kosu`, `--pii`.
- **`scripts/marker_runner.py`:** `done(pdf)` tazelik (`md mtime >= pdf mtime`, >0 bayt; bayat/boş md kabul edilmez); `_log_ok` CSV başlık farkındalıklı okuma (başarı: `ok/native-ok/marker-ok/dilimli-ok`; `cikti-yok rc=1` başarısız); `_log_hazirla` eski log yedeği; `metin_skoru` + `native_kalite(pdf) -> (uygun, skor, neden)` — eşikler: kar/sayfa ≥600, token ≥200, `uzun22 ≤ 0.02`, `karisik_duzeltilmis ≤ 0.005`, `sessiz5 ≤ 0.006`; 72 cleaned kitapta **67/67 temiz kabul, 5/5 bozuk red** (bozuklar: aircraft-flight-dynamics-and-control, adaptive-control, nonlinear-systems, optimal-state-estimation, aeroelasticity). OCR kararı: native değilse ve RAM yetersiz **veya** sayfa ≥100 → `marker_dilimli.py --dilim 25` + `VLLM_GPU_MEMORY_UTILIZATION=0.60`, `SURYA_INFERENCE_PARALLEL=8`; aksi `marker_single`; başarısız PDF varsa `main` rc=2; `--kuru-kosu` planı yazar (alt süreç yok).
- **`scripts/batch_extract.py`:** `chunk_hashleri`, `state_buda(state, gecerli_hashler)` (main başında budama; `budanan=N`), `--kitap <slug> --temizle` (kitabın graf satırlarını `graph_entities.jsonl`/`graph_edges.jsonl`'dan çıkarır, önce `outputs/logs/_graf_bak_<ts>/` yedeği, atomik yazım, o kitabın state hash'lerini siler), `GRAF_KINDS=("book",)` — LLM grafı yalnız `kind=="book"` chunk'larına (ofis/kod/repo/… dışarıda; `_meta.json` yoksa/bozuksa `book`).
- **Sınırlar:** `karisik_duzeltilmis` 0.0045–0.0055 bandındaki yeni kitaplar sınırda (`--kuru-kosu` + insan kontrolü); `done()` taze ama kısmi md'yi yalnız mtime+boyutla kabul edebilir; `--temizle` yalnız ham graf + state temizler (clean/kart/pack hub akışıyla); `gizlilik_tara --tara` zip içi XML'leri ayrıca taramaz, çok satırlı tırnaklı parolalar yakalanmaz.

### U5 — Entegrasyon, Paket v2 Ajanı
- **`scripts/space_pack.py` → `FORMAT_VERSION = "kovan-space/2"`** (v1 alanları korunur):
  - `manifest.json`: `counts.{books,chunks,entities,relations,cards,symbols,tables,slides,repos,code_files,code_lines}`; `kinds`; `layers` (v1 `vector/graph/cards` + `metin`, `symbols`, `tables`, `slides`, `repo_map`, `package`); `books[].{kind, has_raw, has_raw_pdf, symbols, sheets, slides}` (+ mevcut alanlar); `notes` (v2 + `sources/raw` gerçek PDF sayısı ve bekleyenler).
  - `has_raw_pdf` düzeltmesi: `sources/raw/<slug>.pdf` birebir/normalize eşleşme; ham kaynakta 87 PDF → 69 eşleşen + 18 convert bekleyen + ham PDF'i olmayan 3 kitap (notta).
  - `index/space_map.json`: `kinds`, `komutlar`/`komut_kullanim` (`table, slide, symbol, def, repo` dahil), `layers` 9 katman, `top_symbol_files`, `books[]`, `notes`, `explore.commands`.
  - `SPACE_GUIDE.md`/`README.md` v2; `templates/SPACE_GUIDE.template.md` ↔ gömülü `FALLBACK_GUIDE_TEMPLATE` birebir eşit (test).
- **`scripts/kovan_grind.py`:** `SUPPORTED_EXTS` 14 uzantı; `inbox/<klasör>` → `sources/repos/<slug>/` (repo intake); intake sırası: `gizlilik_tara.dosya_adi_reddi` → `rejected/gizli/`; uzantı dışı → `_desteklenmeyen`; boş → red; `.pdf` `%PDF-`; `.docx/.txt/.md` `metin_donustur.intake_dogrula`; ofis `ofis_donustur.intake_dogrula` + `gizlilik_tara.dosya_denetle` (red → `on_kontrol`, uyarı → log); `.py` `kod_donustur.kaynak_oku` + `ast.parse`; sha256 dedupe aynı. `stage_convert`: `marker_runner` → `metin_donustur <space>` → `kod_donustur <space>` → `repo_donustur <space>` (biri hata verse diğerleri koşar; note `pdf: … | metin: … | kod: … | repo: …`). `stage_norm`: `graf_norm` → `kanit_sayfa <space>`. `stage_cards`: yeni eser **veya** `state["cards"]["hashes"]` (slug→md sha1) farkı **veya** kart dosyası yok → `build_fact_cards` → `kart_sayfa <space>`; başarıda `state["cards"]={books, hashes, built_at}`; eski state biçimiyle geriye uyum.
- **`scripts/space_explore.py`:** `read` önce `cleaned/<slug>/<slug>.md`'den `<!-- s.N -->` bloklarını (tam metin, bütçe `--max-tokens`) döndürür; md yoksa/sayfa işareti yoksa eski meta yolu. Yeni komutlar (lazy import): `table`, `slide`, `symbol`/`def` (`--limit`), `repo` (`--tree/--hot/--file/--symbols`); `hata:` → rc=1. `search --kind K` (`code` → py+repo; eksik kind → `book`), camelCase/snake_case tokenizer (`chunk_book`→chunk,book; `getHTTPResponse`→get,http,response), sonuçta kind/loc etiketi. `books`: tür sütunu + kompakt tablo → **72 eser 1200 token'a tam sığar** (kırpma yok). `overview`: v2 `kinds`, yeni `counts`, 9 katman, yeni komutlar, özet notlar. `collect_books` `_meta.json`'dan kind/symbols/sheets/slides okur. `cmd_stats` yeni indeks dosyaları.
- **Testler:** `test_pack_v2.py` 13 · `test_entegrasyon.py` 21 (temp space'te xlsx/pptx/txt/py/repo → dönüştür → pack → `space_explore` komutları; `stage_intake` gizli/makro/SyntaxError/repo klasörü; `stage_convert/norm/cards` çağrı sırası; md-sha kart tetiği) · `test_grinder.py` +2.

---

## 3. Değişen ortak davranışlar (özet)

1. **Tam metin:** `_all.meta.jsonl` artık chunk'ın tamamını taşır (medyan 2046 kar; eski 500 kırpma yok). BM25 `search`, reranker, LLM bağlamı ve `read` tam metni görür. `read` ayrıca cleaned md'den **tam sayfa bloğu** döndürür.
2. **Tazelik:** md değişince `build_vector_index` (stamp sha1) yeniden gömer; grinder `cards` hash farkıyla yeniden üretir; `batch_extract` state'i budar; `marker_runner.done()` bayat md'yi kabul etmez.
3. **Graf tür kısıtı:** LLM grafı yalnız `kind=="book"` (eski 72 kitap + txt/md). Ofis/kod/repo chunk'ları graf/kart dışı (tasarım; RAM/LLM maliyeti).
4. **Yeni türler:** `xlsx/xlsm/pptx/csv/tsv/html/htm/epub/ipynb/py` + repo klasörü; `space_explore` komutları `table/slide/symbol/def/repo`; `search --kind`.
5. **Güvenlik:** intake'te gizli dosya adı reddi + ofis güvenlik denetimi (makro/OLE/zip-bomb/harici formül uyarısı); tüm dönüştürücüler `cleaned/`'e yazmadan önce `redakte` uygular; `sources/raw` ham kalır (README uyarısı).
6. **Paket v2:** `manifest.json` `kovan-space/2`; `space_map.json` 9 katman + yeni komutlar; `SPACE_GUIDE.md` yeni komut/atıf biçimleri.

---

## 4. Bilinen sınırlar / 7. tura kalanlar

| Konu | Durum |
|---|---|
| 5 bozuk OCR kitabın yeniden OCR'ı | ⏳ 7. tur (ayrı GPU gece işi); `native_kalite` gate onları yakalıyor, verilerine bu turda dokunulmadı |
| tree-sitter çok dil (JS/TS/C/Go/Rust…) | Kurulu; P1-1'de `kod_donustur`'a bağlanacak (bu tur yalnız Python `ast`) |
| `.xls/.ods/.ppt/.doc/.odt`, görsel/OCR, formül değerlendirme | Kapsam dışı (B yolu opsiyonel; python-calamine bağlanmadı) |
| Çağrı grafiği (`calls.tsv`), PDF tablo indeksi, toc onarımı, kart kanıtı 110-kar kesimi | P1/P2 kuyruğu |
| `gizlilik_tara` zip içi XML taraması, çok satırlı tırnaklı parolalar | 7. tur iyileştirmesi |
| `makine-ogrenmesi` peteği | Bu turda verisine dokunulmadı; manşet eşiği 0,03 (`docs/ikinci_petek_eval.md` notu) |

---

## 5. Dalga C — veri hattı (gerçek space `aero-control`)

Ayrıntılı süreler/komutlar: `docs/korpus_ogutme_3_2026-12-22.md`; günlük: `docs/gece_raporu.md` §20; denetim: `docs/sistem_denetimi_2026-12-21.md` §8.

| Adım | Sonuç | Süre |
|---|---|---|
| `meta_onar` | 71 kitap onarıldı (npy'a dokunulmadı), naval yeniden gömme; `_all` 23.616 → **23.625**; 53,3 MB; medyan 2.046 kar; yedek `_meta_bak_20261222_160558` | 9,1 sn |
| `marker_runner` | 19/19 native (18 yeni PDF + bayat `helicopter-flight-dynamics`; md sha aynı); cleaned **72 → 90 eser** | ~2 dk |
| `build_vector_index` | 71 atlandı, 19 gömüldü (naval **362** + 18 kitap **250**); `_all` **24.216 × 1024** (24.219 − 3 kopya); 54,9 MB; 90 stamp (`_bak_naval_20261222_160753`) | 20 sn |
| `batch_extract` | naval eski 289 varlık/125 ilişki temizlendi (`_graf_bak_20261222_160908`); 442 pencere 3 turda (89+35+2 batch) = **442/442**; state 14.066; budanan 1.313 | ~41 dk |
| `graf_norm` | **120.330 varlık / 91.314 ilişki** (bozuk satır 534/358 atlandı; 38.669 elendi) | ~5 sn |
| `kanit_sayfa` | 91.314 kenar → **81.534 (%89,3)**; `edge_pages.tsv` 3,9 MB | 22,5 sn |
| `build_fact_cards` | **117.631 kart** (float16 229,7 MB; NaN 0; eski `_bak_20261222_170149`) | 785 sn |
| `kart_sayfa` | 91.381 satır (**%77,7**); 90.776 kart (%77,2) | 6,4 sn |
| `space_pack` v2 | manifest `kovan-space/2` 28,9 KB · space_map 42,4 KB · toc 1.727 · entity_index 117.126 · SPACE_GUIDE 5,6 KB | 7,2 sn |
| Kalibrasyon (1. deneme) | Reranker tam metin çöküşü: `max_ood=0,1186 ≥ min_native=0,0213` → **örtüşme, `null`**; yedek `_esik_bak_20261222_171542` | 103 sn |
| Reranker pencere düzeltmesi | `ask_kovan.pencere_bol` (500/250) + `rerank_puanla` (max) → xtra17 0,8461 geri geldi; 12 yeni test | — |
| Kalibrasyon (2. deneme) | 29 native-beklenen min **0,2600** (medyan 0,9004) · ac002 0,0633 · OOD 25 max **0,1376** → **güvenli [0,1376, 0,2600]**, önerilen **0,19** | 161 s |
| 30 soru eval (0,19) | **30/30 — 29 KOVAN-native + 1 LightRAG-fallback (ac002, rr 0,06) · 0 RED · 0 hata**; 1.574 sn (~26,2 dk), medyan 43,4 sn; native 29/29 `[K#]`+`[G#]`; 15/30 dürüstlük notu | 26 dk |
| Doküman + test | `faz1_kabul_30.md` yenilendi; README, gece_raporu §20, sistem_denetimi §8, esik_kalibrasyon §6, olcek_notu §5, ikinci_petek_eval notu, korpus_ogutme_3; **459 test OK** | — |

**Ara doğrulamalar:** `read flight-dynamics-principles 185` tam sayfa (cleaned md); `search "attenuator"` df **4** (önce 0 — K2 kuyruk bulgusu kapandı); `search "phugoid mode"` 24.216 chunk üzerinde çalışır (yüksüz ~2,7 sn; graf/eval yükü altında 10,9 sn ölçüldü — kabul sınırı 5 sn yüksüz koşuda geçerli); `space_explore books` 90 eser 1200 token'a tam sığar; `overview` 9 katman (symbols/tables/slides/repo_map yok = 0).

**Yedekler (silinmedi):** `index/vector/_meta_bak_20261222_160558/` · `index/vector/_bak_naval_20261222_160753/` · `outputs/logs/_graf_bak_20261222_160908/` · `index/fact_cards/_bak_20261222_170149/` · `outputs/logs/_esik_bak_20261222_171542/`.

**Panel:** `scripts/kovan_panel.py --space D:\kovan\spaces\aero-control --port 8090` → `http://127.0.0.1:8090/` (canlı; kuyruk 0 bekleyen, %100, 90 eser; çıktılar manifest v2'den). `docs/panel.md`.

**Sonuç:** 6. tur kapanışı — plan P0-1…P0-4 + bütünlük + paket v2 + 5. tur verisi tamam; **459 test OK**; 30/30 eval (eşik 0,19); 90 eser / 24.216 chunk / 120.330 varlık / 91.314 ilişki / 117.631 kart. Kalan işler §4 tablosunda (7. tur).

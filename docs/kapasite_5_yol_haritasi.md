# KOVAN Kapasite Analizi 5/5 — Kıyas ve Yol Haritası: "Her zerresine kadar işleyen uzay"a giden gap→çözüm planı

**Tarih:** 2026-12-22 (öğleden sonra) · **Kapsam:** salt okunur analiz + temp'te deneyler (kaynak/veri değişmedi; GPU/model/LLM çağrısı yok)
**Ortam:** `C:\Users\108097\Desktop\KOVAN_2.0TEST\knowledge_space\runtime` (git HEAD `9bb9144`, çalışma ağacı temiz) · Space `D:\kovan\spaces\aero-control` · Python 3.11.18 (`D:/kovan/.venv`)
**Not:** Bu rapor diğer 4 ajanın (`kapasite_1..4_*.md`) raporlarından **bağımsız** yazıldı; yazım başlarken o dosyalar `docs\` altında henüz yoktu ve beklenmedi. (Yazım sürerken `kapasite_1_format_kapsamasi.md`, `kapasite_3_kod_repo.md`, `kapasite_4_hata_risk.md` oluştu; başlık bulguları bağımsız olarak örtüşüyor: `t[:500]` → %77,4 kayıp, naval bayat vektör, markitdown import çökmesi, `metin_donustur`/`kovan_grind` 4 uzantı.) Tüm sayılar ya bu turda ölçüldü ya da kaynağı belirtilen mevcut raporlardan alındı. Deney dosyaları: `C:\Users\108097\AppData\Local\Temp\ivmex\k5_5\`.

---

## 0. Yönetici özeti (önce bunu oku)

KOVAN bugün **PDF/metin kitap uzayında** olgun (72 kitap · 23.616 chunk · 116.171 varlık · 87.283 ilişki · 113.588 kart · 30/30 atıflı kabul), ancak "her çeşit kod/repo/dosya/Excel/PowerPoint'i her zerresine kadar işleyip uzayını genişletme" hedefinin **çok formatlı kısmı henüz yok**, **var olan kısmında da tek satırlık bir kırpma tüm cevap hattını vuruyor**:

1. **En büyük bulgu (kanıtlandı):** `build_vector_index.py` satır 93 chunk metnini `text[:500]` ile saklıyor. `_all.meta.jsonl`'daki 23.616 chunk'ın **%99,3'ü tam 500 karakterde kesilmiş**; `chunk_book` ile hesaplanan **tam chunk metninin %77,4'ü (40,3 milyon karakter)** meta'da görünmüyor. Embedding tam metinden hesaplanmış, ama **reranker, LLM cevap bağlamı, `space_explore search` (BM25) ve `space_explore read` yalnız ilk 500 karakteri görüyor** (ör. `read flight-dynamics-principles 174` 1.666 karakterlik chunk'ın 500'ünü, "…6.3.2.1 The Lanche" ortasında kesip döndürüyor). Düzeltmek yeniden gömme gerektirmiyor → **P0-1**.
2. **Format boşluğu (kodla doğrulandı):** intake (`kovan_grind.SUPPORTED_EXTS`, satır 42) ve `metin_donustur.DESTEKLENEN` (satır 38) ikisi de yalnız `.pdf, .txt, .md, .docx` kabul ediyor. **xlsx, xls, csv/tsv, pptx, html, epub, ipynb, kod dosyaları (.py, .js, .ts, .c, …), repo/zip, resim/diyagram, ses/video** `inbox/_desteklenmeyen/`'e gidiyor. DOCX kısmi (gövde + Heading + ` | ` tablo; üstbilgi/dipnot/görsel/sayfa sonu yok, tek sayfa). → **P0-2, P0-3, P1**.
3. **Kurulu `markitdown 0.1.10` bu venv'de import edilemiyor:** `import markitdown` → `magika 1.0.3` → `onnxruntime 1.32.0` → `Windows fatal exception: access violation` (rc `-1073741819`, `onnxruntime\capi\_pybind_state.py:32`). `magika` stub'ıyla yapılan denemede: **txt, md, html, csv, pdf, epub, ipynb çalıştı**; **docx (`mammoth`), xlsx (`openpyxl`+pandas), pptx (`python-pptx`) `MissingDependencyException`** verdi. Yani markitdown bugünkü haliyle çekirdek yol olamaz; HTML/EPUB/ipynb için yardımcı olabilir → **§2, §5.1**.
4. **Hazır araçlar:** `soffice`, `pandoc`, `tesseract` **yok**; `git`, `node`, `ffmpeg`, `uv 0.13.13` **var**; Microsoft Office EXE'leri kurulu ama `pywin32` yok (COM önerilmez). venv'de `pip` yok; kurulum `uv pip install` ile. `uv --dry-run` 15 paketi (openpyxl, python-pptx, python-docx, mammoth, tree-sitter + 7 dil grameri, ebooklib) 3,2 sn'de çözdü → **ekleme eforu düşük** → **§5.2**.
5. **Kod tarafı:** Python `ast` stdlib ile runtime'daki 49 `.py` dosyasından **759 sembol** (379 fonksiyon + 60 sınıf + 320 metot) + 49 modül özeti = **~808 sembol chunk'ı** çıkarılabiliyor (parse hatası 0). Gerçek bir repo örneği `self_evolving_uav` (144 `.py`, 82.140 satır): **2.034 sembol → ~2.178 chunk**. LLM'siz, bedava, offline, Türkçe docstring'lerle uyumlu → **P0-3 / P1-1**.
6. **İşletim borcu:** naval OCR md'si (420 s., 944 KB, 12:19:19) indekste **yok**; eski meta 21 chunk, yeni `chunk_book` **362 chunk (+341)**. `build_vector_index` "npy+meta varsa atla" dediği için **bayat naval'ı atlar** (tazelik kontrolü yok); `manifest.json` da bayat (naval `md_bytes: 57399`, `chunks: 21`). Ayrıca `sources/raw`'da 87 PDF var, cleaned'da 72 eser → **18 PDF convert bekliyor**. → **P0-1 + P1-5**.
7. **"KOVAN ruhu" kararı:** Çekirdek dönüştürücüler **kendi kodumuz + stdlib-öncelikli** olmalı (xlsx/pptx/docx = `zipfile`+`ElementTree`; csv/txt/md = stdlib; html/epub = `bs4`+`markdownify`/`defusedxml` — üçü de kurulu); `openpyxl`/`python-pptx`/`mammoth`/`tree-sitter` **varsa zenginleştiren opsiyonel** katman (yoksa stdlib yolu çalışır). LibreOffice/pandoc/Docling/Unstructured/MinerU **eklenmemeli** (ağır, AGPL riskleri, tek space + GPU'suz gezgin felsefesine aykırı). Görsel/ses/video ve kod embedding'i **P2**; önce tam metin + ofis + Python kodu + secret filtresi.

**P0 listesi (4 madde, her biri §3'te ayrıntılı):**
- **P0-1** `t[:500]` kırpmasını kaldır + tam-metin dedupe + tazelik (mtime) kontrolü + mevcut space için yeniden-gömme-siz meta onarımı + naval yeniden indeksleme.
- **P0-2** Ofis/tablo/slayt dönüştürme: `metin_donustur`'a **xlsx, pptx, csv/tsv, html** (+docx zenginleştirme, epub/ipynb) + intake + `space_explore table/slide`.
- **P0-3** Kod: Python `ast` sembol-bazlı Markdown + `kind/symbol/loc` chunk şeması + `index/symbols.tsv` + intake `.py` + `space_explore symbol/def`.
- **P0-4** Secret redaksiyon filtresi + ofis/arşiv güvenlik ön kontrolleri (makro, şifreli OLE, zip bomb, harici formül).

---

## 1. Boşluk haritası (şu an desteklenen → kısmi → hiç yok)

### 1.1 Format / yetenek matrisi (kod satırıyla doğrulanmış)

| Yetenek | Durum | Kanıt (dosya:satır / ölçüm) | Sınır / not |
|---|---|---|---|
| PDF metin katmanı | ✓ **Destekli** | `marker_runner.py` native (pypdfium2/pypdf) → `cleaned/<slug>/<slug>.md`, `<!-- s.N -->`; 72/72 kitapta sayfa işareti | Kalite metin katmanına bağlı; native_quality < 600 → OCR yolu |
| Taranmış PDF OCR | ◐ **Kısmi (dilimli araç var, bağlı değil)** | `marker_dilimli.py` (25 s. dilim, 17 dilim/420 s., tepe RSS 1,53 GB, 936 KB md; `docs/naval_ocr.md`); `marker_runner.py` hâlâ `marker_single` + `ocr_ram_gerekli_gb = 1.5+0.018×sayfa` → 4 GB limitle 420 s. **atlanıyor** (`limit-yetersiz`) | `marker_dilimli` `marker_runner`'a **bağlanmadı** (naval_ocr.md §10 "lead yapacak"); naval md indekste değil |
| TXT / MD | ✓ **Destekli** | `metin_donustur.py` (UTF-8-sig → cp1254 → replace; `\f` = sayfa) | `\f` yoksa tek sayfa (`s.1`) |
| DOCX | ◐ **Kısmi** | `metin_donustur.docx_metin` (stdlib `zipfile`+`ET`): paragraf, `Heading1`/`Title` → `#`, `w:tbl` satırları `hücre \| hücre`, `w:sdt` | Üstbilgi/altbilgi, dipnot/sonnot, yorum, izlenen değişiklik, görsel/OCR, numaralandırma yok; **tek sayfa** (`s.1`); tablo pipe değil düz ` \| ` |
| XLSX / XLSM / XLS | ✗ **Yok** | `kovan_grind.SUPPORTED_EXTS` (satır 42), `metin_donustur.DESTEKLENEN` (satır 38) içinde yok → `inbox/_desteklenmeyen/` | Sayfa/hücre/formül/birleşik hücre/adlandırılmış aralık/tarih biçimi yok |
| CSV / TSV | ✗ **Yok** | aynı liste | Kod içinde `csv` modülü log okumada kullanılıyor; kaynak format olarak kabul edilmiyor |
| PPTX | ✗ **Yok** | aynı liste | Slayt/başlık/madde/not/görsel yok |
| HTML / HTM | ✗ **Yok** | aynı liste | `bs4 4.15`, `lxml 6.2`, `markdownify 1.2.4` **kurulu** → dönüşüm hazır |
| EPUB | ✗ **Yok** | aynı liste | `defusedxml` kurulu; markitdown stub'la epub'ı **çevirdi** (§5.1) |
| IPYNB (Jupyter) | ✗ **Yok** | aynı liste | markitdown stub'la çevirdi (§5.1) |
| Kod dosyaları (`.py`, `.js/.ts`, `.c/.h/.cpp`, `.java`, `.go`, `.rs` …) | ✗ **Yok** | `SUPPORTED_EXTS` | Sembol/ast/tree-sitter yok; `cleaned/`'e giremez |
| Repo / git geçmişi / klasör | ✗ **Yok** | `kovan_grind` intake yalnız **inbox üst düzey dosyaları** tarar (alt klasör yok; `stage_intake` satır 557-660); zip/klasör reddedilir | Commit/diff/blame, repo haritası, `.gitignore` farkındalığı yok |
| Arşiv (zip/tar) | ✗ **Yok** | aynı | Zip bomb koruması da yok |
| E-posta (.eml/.msg) | ✗ **Yok** | aynı | — |
| Resim / diyagram / şekil | ✗ **Yok** | `marker_dilimli` `extract_images=False`; `sources/raw` yalnız pdf/txt/md/docx; görsel çıkarma/CLIP/VLM yok | Şekil içi yazılar OCR'a girmez (naval: 34 sayfa yalnız şekil başlığı, 19 sayfa boş) |
| Ses / video | ✗ **Yok** | — | `ffmpeg` kurulu ama hat yok |
| Tablo / denklem **yapısal** temsil | ◐ **Kısmi (metin içinde)** | PDF: marker pipe tablosu + `$…$`/`$$…$$` LaTeX (naval 900 tablo satırı, 158 başlık); DOCX: ` \| ` satırları | Tablo katmanı/koordinat yok (`table` komutu yok); xlsx yok; PDF tabloları `tables.jsonl`'a çıkarılmıyor |
| Sayfa/konum atfı | ✓ (kitap) / ✗ (diğer) | `[K: kitap, s.X]`; `edge_pages.tsv` %89,0; `cards.pages.tsv` %76,8 | Slayt/hücre/sembol koordinatı için `p0/p1` yalnız sayı; `kind/loc` yok |
| Tam chunk metni saklama | ✗ **Kırpılıyor** | `build_vector_index.py:93` `"text": t[:500]`; `_all.meta.jsonl` max 500, medyan 500; **23.458/23.616 = %99,3 tam 500'de kesik**; tam metnin **%77,4'ü görünmez** (§5.4) | Reranker (`ask_kovan.py:57`, `CrossEncoder max_length=512`), LLM bağlamı (`ask_kovan.py:124`), BM25 `search` (`space_explore.py:483`) ve `read` (`space_explore.py:836`) 500 kar görüyor; **embedding** (tam metin) ve **graf** (`batch_extract.chunk_file` 4000 kar, `cleaned/`'den) tam metni görüyor |
| Chunk şeması | ◐ | `{book, p0, p1, text}` | `kind`, `loc`, `symbol`, `lang`, `section` yok; `config.yaml chunking.size: 1200/overlap: 200` **kodda yok sayılıyor** (`MAX_CHARS = 2400`, overlap 0, sayfa sınırlı) |
| Fine-grained chunk (fonksiyon/hücre) | ✗ | sayfa-bazlı birleştirme: 1 sayfa ≤2400 kar ise 1 chunk (`p0=p1`) → 23.616 chunk / 23.969 sayfa-chunk | Küçük slayt/hücre/sembol granularitesi için `p0/p1` yeterli ama dönüştürücü yok |
| Secret / PII redaksiyon | ✗ **Yok** | intake'te yalnız format/imza/boşluk kontrolü (`kovan_grind.py:586-624`) | API anahtarı/parola/private key içeren dosya olduğu gibi `cleaned/`'e girer |
| Ofis güvenlik kontrolleri | ✗ | `_docx_imzasi_gecerli` yalnız docx zip+`word/document.xml` | Makro (`vbaProject.bin`), şifreli OLE (`D0 CF 11 E0`), zip bomb, `WEBSERVICE()`/DDE formülü, HTML `<script>` kontrolü yok |
| Lexical arama | ◐ | `space_explore search` BM25 (`_all.meta.jsonl`; 0,68 sn / 23.616 chunk, 421 eşleşme) | 500 kar kırpması yüzünden chunk'ın geri kalanı **aranamıyor**; `TOKEN_RE = [^\W_]+` + fold → **camelCase/snake_case bölmez** (`chunkBook` → `chunkbook`, `chunk_book` → tek token `chunk_book`) |
| Vektör arama | ✓ | bge-m3 1024d, `_all.npy` 23.616×1024 (~91 MB); Cosine; `olcek_notu`: 3,5 ms brute-force; 150–200k satırda mmap/LanceDB | `max_seq_length=512` (kod chunk'larında uzun fonksiyonlar kesilebilir); kod için özel model yok |
| Bilgi grafiği | ✓ (metin) / ✗ (kod/ofis) | LLM ile ontology-constrained (`batch_extract` 4000 kar pencere, overlap 200), 116.171 varlık / 87.283 ilişki | Kod için LLM grafiği gereksiz/pahalı; AST deterministik grafı yok |
| Fact-cards | ✓ | 113.588 kart float16 (222 MB), `cards.pages.tsv` | Kartlar yalnız kitap metninden; hücre/slayt/sembol kartı yok |
| Agent gezgini | ◐ (8 komut) | `space_explore.py`: overview, books, toc, search, card, entity, read, stats (stdlib, 1200 token bütçe) | `table`, `slide`, `symbol/def`, `callers`, `repo`, `figure` yok; `read` 500 kar döndürüyor |
| Yeni petek/ontology | ✓ | `yeni_petek.py`, `templates/ontology.yaml` (7 varlık / 6 ilişki tipi) | Kod/ofis peteği için ayrı ontology şablonu yok |
| Değerlendirme seti | ✓ (kitap) / ✗ (diğer formatlar) | 30 altın soru (`eval/questions.yaml`), 30/30 kabul, eşik 0,12 kalibre | Excel/PPT/kod/repo için kabul seti yok |

**Lejant:** ✓ destekli · ◐ kısmi · ✗ yok.

### 1.2 Kesişen kök sorunlar (formatlardan bağımsız, hepsi kanıtlı)

| # | Kök sorun | Kanıt | Etki | Hangi P |
|---|---|---|---|---|
| K1 | **`text[:500]` kırpması** | `build_vector_index.py:93`; `_all.meta.jsonl` ortalama 498 / medyan 500 / max 500; tam metnin %77,4'ü kayıp; ör. `flight-dynamics-principles s.174`: tam 1.666 kar ↔ meta 500; `read` çıktısı 672 kar (başlık+atıf dahil) ve "6.3.2.1 The Lanche" ortasında bitiyor | Reranker/LLM/BM25/`read` her chunk'ın yalnız ilk ~%23'ünü görür; "her zerresine kadar" iddiası bugün **yanlış**; chunk ortasındaki formül, tablo, koşul, sonuç satırları cevaba giremez | **P0-1** |
| K2 | **Kırpılmış metinle dedupe** | `build_vector_index.py:103-110` `seen_texts` anahtarı `meta["text"]` (500 kar); `_all` 23.616 ↔ kitap meta toplamı 23.628 → 12 chunk düştü (atmospheric 1, computer-controlled 9, missile 2); ilk 500 karı aynı olan farklı chunk'lar yanlışlıkla kopya sayılabilir | Sessiz veri kaybı; K1 düzelince dedupe anahtarı da tam metin/hash olmalı | P0-1 |
| K3 | **Bayat resume** | `build_vector_index.py:78-81` `npy.exists() and met.exists()` → atla. naval md mtime 2026-12-22 12:19:19 > naval `npy/meta` 2026-12-21 15:17:12 > `_all.meta.jsonl` 10:58:14 > manifest 11:12:50 | OCR'la yenilenen naval `build_vector_index`'te **atlanır**; grafik/kart/pack da eski; `manifest.json` naval için `md_bytes: 57399`, `chunks: 21` (gerçek md 944.377 B, `chunk_book` 362) | P0-1 / P1-5 |
| K4 | **manifest/README bayatlığı** | `space_pack.py` `has_raw_pdf` yalnız `sources/raw/<slug>.pdf`'e bakıyor (docx/xlsx/code → `false`); naval OCR sonrası pack koşulmamış | Agent `overview`/`books` yanlış sayı görür | P1-5 |
| K5 | **config ↔ kod kayması** | `config.yaml`: `chunking.size: 1200`, `overlap: 200`, `query.context_budget_tokens: 4000`, `hard_cap_tokens: 8000`; kod: `MAX_CHARS=2400`, overlap 0, `top_k=5`, `cand=24`, `max_seq_length=512` | Doküman "1200/200 overlap" diyor, gerçek farklı; context bütçesi kodda uygulanmıyor; K1 düzelince prompt 5×2400 = 12.000 kar (~3.000 token) + kartlar → 4.000 token bütçesini **aşar** | P0-1 |
| K6 | **markitdown/onnxruntime kırığı** | `import markitdown` → access violation (onnxruntime 1.32.0 `_pybind_state.py:32`) | Kurulu markitdown "var" sanılıyor ama **hiç çalışmıyor**; magika kullanan her kütüphane aynı riskte | P0-2 / §5.1 |
| K7 | **Güvenlik/secret katmanı yok** | intake yalnız format imzasına bakıyor | Kod/ofis dosyaları geldiğinde `.env`, anahtar, parola, makro, zip bomb doğrudan uzaya girer | **P0-4** |
| K8 | **18 PDF + 1 OCR eseri sırada** | `sources/raw` 87 PDF, `cleaned/` 72 eser (69 PDF + 3 md) → 18 PDF cleaned'sız (13 arxiv/nasa + 5); inbox boş | Korpus 72 → 90 esere hazır ama convert/indeks koşulmamış | İşletim (P0-1 sonrası) |

---

## 2. Kıyas — yaklaşım ve kütüphane bazında

**Değerlendirme ölçütleri (KOVAN ruhu):** çevrimdışı çalışma (çalışma anında model/paket indirmesi yok), lisans (MIT uyumu: izin verici tercih; GPL/AGPL yalnız dikkatle), bakım (2026 itibarıyla canlı mı), Türkçe (Unicode + Türkçe OCR/metin), maliyet (indirme boyutu, VRAM/RAM, kurulum eforu), **stdlib dostu**, **tek space klasörü** ve **GPU'suz agent gezgini (stdlib)** felsefesine uyum.

### 2.1 Belge dönüştürme araçları

| Araç | Bu makinede durum | Ne verir | Lisans | Çevrimdışı | Türkçe | Bakım | KOVAN'a uyum / karar |
|---|---|---|---|---|---|---|---|
| **marker 2.2.1 + surya-ocr 0.24.1** | Kurulu (model Docker/vLLM ile GPU'da; soğuk açılış ~4 dk, tepe RSS 1,53 GB/25 s. dilim, VRAM 8,7–9,3 GB) | PDF → sayfa işaretli Markdown; tablo pipe, denklem LaTeX, OCR; `paginate_output=True` ile `<!-- s.N -->` | Kurulu metadata: **Apache-2.0** (surya da Apache-2.0) | Evet (modeller HF cache'te; Docker gerekli GPU modunda; CPU `fast`/Indra ONNX — **ancak bu venv'de onnxruntime çöküyor**) | Surya çok dilli (Türkçe taranmış belge bu makinede denenmedi; korpus İngilizce) | Aktif | **Çekirdek PDF/OCR motoru olarak kalır**; dilimli araç (`marker_dilimli.py`) `marker_runner`'a bağlanmalı (P1-5). Tablo/denklem markdown içinde metin olarak gelir |
| **markitdown 0.1.10** | **Kurulu ama import ÇÖKÜYOR** (magika→onnxruntime). Stub'la: txt/md/html/csv/pdf/epub/ipynb ✓; docx/xlsx/pptx ✗ (mammoth / openpyxl+pandas / python-pptx yok) | Dosya → düz Markdown (başlık, tablo pipe, liste); LLM caption opsiyonel (bulut) | MIT | Evet (ama magika/onnxruntime bağımlılığı kırık) | Unicode evet | Aktif (0.1.x) | **Çekirdek yol YAPMA**: (1) import çöküyor, (2) 3 ofis formatı için ekstra bağımlılık, (3) yapısal zenginlik düşük (formül/üstbilgi/not yok), (4) `\f` sayfa sonlarını kaybediyor (§5.1). **Epub/ipynb/html için yardımcı** ya da kendi 40 satırlık dönüştürücümüz |
| **LibreOffice headless (`soffice`)** | **YOK** (PATH + yaygın yollar) | xlsx/pptx/docx → pdf/html (görsel birebir) | MPL-2.0 | Evet | İyi | Aktif | **Ekleme**: ~300–400 MB, harici süreç, Windows'ta kırılgan, yapısal hücre/formül/slayt-not kaybı (PDF'e dönüşünce yapı ölür). Yalnız "son çare görsel" için düşünülebilir |
| **pandoc** | **YOK** | docx/odt/html/epub ↔ md (xlsx/pptx desteklemez) | GPL-2.0+ | Evet | İyi | Aktif | **Ekleme** (katkısı düşük: xlsx/pptx yok; docx'i stdlib zaten yapıyor) |
| **Docling (IBM)** | Kurulu değil (`uv` ile eklenebilir; torch modelleri GB'lar) | PDF/docx/pptx/xlsx/html → yapısal md/JSON (layout, tablo) | MIT | Evet (modeller indirilirse) | OCR için dil ayarı; metin Unicode | Aktif | **Araştırma/karşılaştırma** seviyesinde; marker + kendi dönüştürücülerimizle çakışır; GPU 12 GB'ı surya ile paylaşır; çekirdeğe almam |
| **Unstructured** | Kurulu değil (ağır bağımlılık ağacı) | 30+ format → "elements" (Title, Table, NarrativeText…) | Apache-2.0 (core; bazı ekstralar farklı) | Evet | Kural tabanlı, iyi | Aktif | **Ekleme** (hafiflik ilkesine aykırı; tablo kalitesi ileride kıyas noktası olabilir) |
| **MinerU** | Kurulu değil | PDF → md (Çince/İngilizce odak) | **AGPL-3.0** | Evet | Zayıf (TR) | Aktif | **Ekleme — lisans riski** (AGPL) |
| **MS Office COM** | EXCEL.EXE / POWERPNT.EXE var (`Program Files\Microsoft Office\root\Office16`); `pywin32` yok | Ofis uygulamasını sürerek dönüştürme | Ticari lisans | Evet | İyi | — | **Kullanma**: masaüstü otomasyonu kırılgan, bağımlılık `pywin32`, sunucu/headless uygun değil |

**Sonuç:** Dönüştürme iki eksenli olmalı: **(A) kendi dönüştürücülerimiz (stdlib + kurulu bs4/markdownify/defusedxml) — çekirdek**, **(B) opsiyonel zenginleştirme kütüphaneleri (openpyxl, python-pptx, python-docx/mammoth, tree-sitter) — varsa daha zengin çıktı, yoksa A yolu**. marker PDF/OCR'da kalır. markitdown çekirdekte olmaz.

### 2.2 Office yapısal çıkarma kütüphaneleri

| Kütüphane | Lisans | Kurulum (uv dry-run: 15 paket, 3,2 sn) | Sağladığı yapı | Sınır | Karar |
|---|---|---|---|---|---|
| **openpyxl 3.1.5** | MIT | 1 paket (+et-xmlfile) | xlsx/xlsm: sayfa listesi (gizli dahil), hücre değeri/formül (`data_only=False` formül, `True` önbellek — **iki geçiş**), birleşik hücre, adlandırılmış aralık, tablo (ListObject), yorum, biçim/tarih dönüşümü; `read_only=True` streaming | `.xls` (eski ikili) okumaz (xlrd gerekir); çizim/görsel sınırlı; 1M satırlık sayfada dolu aralık taraması yavaş | **Opsiyonel zengin yol** (kurulumu düşük efor) |
| **python-pptx 1.0.2** | MIT | 2 paket (Pillow, XlsxWriter, lxml zaten var) | Slayt, başlık, yer tutucu, madde, tablo, not (`slide.notes_slide`), görsel sayısı/alt metin, slayt düzeni | Animasyon/akıllı sanat sınırlı; grafik verisi ayrı okunmalı | **Opsiyonel zengin yol** |
| **python-docx 1.2.0** | MIT | 1 paket (+lxml) | Paragraf/stil, tablo, bölüm, üstbilgi/altbilgi, çekirdek özellikler | Dipnot/sonnot/yorum/izlenen değişiklik API'de yok (XML'e inmek gerekir) | Opsiyonel (mevcut stdlib docx yeterli; başlık+tablo iyileştirmesi için) |
| **mammoth 1.13.1** | BSD-2-Clause | 1 paket | docx → temiz semantik HTML (başlık, liste, tablo, dipnot/sonnot, yorum, izlenen değişiklikleri ayıklar) | md'ye çevirme `markdownify` ile | Opsiyonel (docx zengin yol / markitdown docx bağımlılığı) |
| **pandas 2.3.3** | BSD-3 | **Kurulu** | csv/tsv okuma (dtype, chunked), xlsx için openpyxl motoru | Ağır; CSV/TSV için stdlib `csv` + `charset-normalizer` yeterli | CSV'de gerekmez; xlsx'te gerekmez (openpyxl yeter) |
| **stdlib (zipfile+ET)** | — | 0 paket | **Kanıtlandı (§5.4c):** xlsx'te sayfa adları, paylaşılan metin, hücre değerleri, formüller + önbellek değerleri (`=A2*B2 → 12`, `=SUM(C2:C3) → 42`); pptx'te `ppt/slides/slideN.xml` `<a:t>` metinleri; docx'te zaten mevcut | Tarih/yüzde biçim kodları, birleşik hücre aralığı (mergeCell var ama uygulama yok), çizim/görsel, formül değerlendirme yok | **Çekirdek hızlı yol** (bağımlılık 0; 2.405 B sentetik xlsx'i doğru okudu) |

**Türkçe notu:** OOXML içeride her zaman UTF-8/Unicode'dur; Excel'de formül adları dosyada **İngilizce** saklanır (`=SUM`), görünen yerel ad (`=TOPLA`) yalnız arayüzdedir → dönüştürücüde TR/EN formül derdi yok. CSV'de kodlama algılama (`charset-normalizer` kurulu, cp1254/UTF-8) önemli. Sayfa adları Türkçe karakterli olabilir (`Özet`) → slug/atıf kaçışı test edilmeli.

### 2.3 Kod / repo araçları

| Yaklaşım | Lisans | Durum / kurulum | Ne verir | Sınır | Karar |
|---|---|---|---|---|---|
| **Python `ast` (stdlib)** | — | Kurulu, 0 paket | Fonksiyon/sınıf/metot, satır aralığı, imza, docstring, import, (opsiyonel) çağrı düğümleri; `self_evolving_uav` 144 dosyada 0 hata (§5.3) | Yalnız Python; tip çözümlemesi yok | **P0 çekirdek** |
| **tree-sitter 0.27 + gramerler** | MIT | `uv` dry-run: 8 paket (python, js, ts, c, java, go, rust wheel'leri) | Çok dilde AST; sorguyla sembol tanımı/çağrı/import; hızlı, artımlı | Sorgu yazmak dil başına iş; semantik tip yok | **P1 çok dil** |
| **universal-ctags** | GPL-2.0 (araç) | Yok | Tek exe, 100+ dil, `tags` dosyası | GPL; çağrı grafiği yok; ayrı indirme | Opsiyonel hızlı alternatif |
| **LSP / jedi / pyright** | MIT | Yok | Tanıma git / referans bul (tip çözümlemeli) | Dil sunucusu başına ayrı süreç; ağır; offline kurulum zahmetli | P2 |
| **aider repo-map** | Apache-2.0 | Yok (aider-chat + grep-ast + tree-sitter-language-pack) | Tree-sitter grafı + sayfalama ile "repo haritası" fikri | Ekstra ağır bağımlılık; LLM'siz de çalışır ama sadeleştirilebilir | **Fikir örnek alınır**, kendi mini repo-map'imiz (~150 satır: dosya→sembol sayısı, import edilme, LOC) |
| **Sourcegraph zoekt** | Apache-2.0 (Go) | Yok | Trigram kod arama motoru | Ayrı servis, ağır | Aşırı — kullanma |
| **git CLI** | GPL-2.0 | **Kurulu** (`C:\Users\108097\AppData\Local\Programs\Git\cmd\git.exe`) | `git ls-files` (`.gitignore`'a saygılı dosya listesi), `git log --numstat` (sıcak dosyalar), `git blame`, `git grep`; stdlib `subprocess` | Repo `.git` klasörü olmalı; büyük geçmişte sınır | **P1 repo paketi** |
| **pygments 2.21** | BSD-2 | **Kurulu** | Dil tespiti (`guess_lexer`), tokenizasyon | — | Opsiyonel yardımcı |
| **bge-m3 (mevcut)** | MIT | Kurulu | Çok dilli anlam; kod sembol isimlerinde orta | `max_seq_length=512`; kod için özel eğitilmemiş | Kısa vadede yeter; P2'de kod modeli |
| Kod embedding (bge-code / Qwen3-Embedding-0.6B / jina-code) | MIT/Apache-2.0 | Yok (~0.6–2.3 GB indirme) | Kod benzerliği | Ayrı model, VRAM (0.6B ~1.5 GB fp16), yeniden gömme | P2 (opsiyonel ikinci vektör) |

### 2.4 Görsel / tablo / medya

| Araç | Lisans | Durum | Ne yapar | KOVAN notu |
|---|---|---|---|---|
| **surya / marker layout + OCR** | Apache-2.0 (metadata) | Kurulu | Sayfa düzeni, tablo onarımı, denklem LaTeX; görsel çıkarma `extract_images=False` | Mevcut PDF hattı; şekil içi yazılar okunmuyor |
| **pypdfium2** | BSD-3/Apache-2.0 | Kurulu | PDF sayfa → PNG render (hafif, GPU'suz) | Görsel katman için doğru araç. **`fitz`/PyMuPDF 2.2 AGPL-3.0** → yeni bağımlılık yapma |
| **tesseract** | Apache-2.0 | **Yok** | Hafif CPU OCR; `tur.traineddata` dosyası ile Türkçe; tablo/formül yok | Dilimli OCR'a hafif alternatif (P2; kurulum ~100 MB) |
| **camelot** | MIT (+Ghostscript AGPL!) | Yok | PDF tablo çıkarma | Ghostscript AGPL riski; marker zaten pipe tablo veriyor → gerekmez |
| **CLIP** | MIT | Yok | Görsel-metin benzerliği (512d) | Şekil/diyagram anlamak için zayıf; P2 |
| **ColPali / ColQwen** | MIT/Apache (model kartına göre) | Yok | Sayfa görselini doğrudan vektörle | 12 GB VRAM'e sığar (2B sınıfı); ağır; P2 araştırma |
| **Yerel VLM** (Qwen2.5-VL-3B Q4, llama.cpp/Ollama) | Apache-2.0 | Yok | Diyagram/şekil açıklaması, tablo/foto OCR | 12 GB'da ~2,5 GB VRAM; ayrı süreç; RAM 4 GB bütçesi dışında; P2+ |
| **ffmpeg** | GPL/LGPL (araç) | **Kurulu** (9.0.1) | Ses/video → 16 kHz WAV, kare örnekleme | Ses/video hattının ön koşulu hazır |
| **faster-whisper** | MIT | Yok (small ~460 MB, medium ~1,5 GB) | Ses → zaman damgalı transkript | P2; GPU 12 GB'da rahat |

### 2.5 Arama / temsil

| Bileşen | Durum | Kod/ofis için değerlendirme | Öneri |
|---|---|---|---|
| **bge-m3 1024d** | Kurulu, `max_seq_length=512` | Çok dilli güçlü (TR diakritiksiz 0,87; EN 0,96); kod sembollerinde orta; 512 token ≈ 1.500–2.000 kar kod | Kitap/PDF/Office için kalır; kod sembolleri kısa tutulursa yeter; P2 kod modeli opsiyonel |
| **BM25 lexical** (`space_explore`) | Kurulu, 0,68 sn / 23.616 chunk (500 kar) | Tam metinle 52 M kar → tahmini 2–4 sn/sorgu (4,4×); `[^\W_]+` camelCase/snake_case bölmez | P0-1'den sonra hız ölçülmeli; P1'de tokenizer'a camelCase/snake_case bölme + `--kind` filtresi |
| **GraphRAG/LightRAG + LLM graf** | Kurulu; 116k varlık / 87k ilişki; 13.639 chunk ~1,5 sa, kartlar 764 sn | Kitap metninde değerli; **kod ve tabloda LLM grafiği gereksiz/pahalı ve yanlış olabilir** | Kod için **deterministik AST grafı** (P2); ofis için tablo/hücre yapısal katmanı (P1) |
| **Fact-cards (float16)** | Kurulu, 113.588 kart / 222 MB | Ölçek kuralı: 150–200k chunk eşiği; kartlar chunk'la doğrusal büyür (500k chunk → 3,7 GB) | Yeni formatlara LLM kart üretme; grafik yalnız kitaplarda kalsın → RAM dostu kalır |
| **LanceDB / mmap** | Kurulu (`lancedb 0.24.3`), bench: IVF-PQ+refine=5 → Recall@24 %100 @9,8 ms; mmap 16 MB tampon | Bugün 23,6k chunk'ta brute-force 3,5 ms; `_all` 1,9 GB @500k | 150–200k satırda mmap+chunk, sonra LanceDB; `ask_kovan.retrieve` şimdiden mmap'e alınabilir (RAM tasarrufu) |

### 2.6 Değerlendirme — 10 kısa öneri ("KOVAN ruhu" ile)

1. **Çekirdek dönüştürücüler kendi kodumuzda, stdlib-öncelikli** olsun: xlsx/pptx/docx = `zipfile`+`ElementTree`; csv/tsv/txt/md = stdlib; html = `bs4`+`markdownify`; epub = `zipfile`+`defusedxml`+`bs4`. Böylece çevrimdışı, 0 ek paket, tek space klasörü ilkesi korunur.
2. **Opsiyonel zenginleştirme katmanı:** `openpyxl` (formül/tarih/merge), `python-pptx` (not/görsel), `mammoth` (docx semantik), `tree-sitter`+gramerler (çok dil) → `try/except ImportError` ile; `uv pip install` ile 15 paket/3,2 sn (§5.2). Yokluğunda A yolu devreye girer, testler iki modda koşar.
3. **markitdown çekirdeğe girmez:** import çöküyor (onnxruntime), 3 ofis formatı bağımlılık istiyor, `\f` kaybediyor. Yalnız EPUB/IPYNB/HTML için "varsa dene" yardımcısı; onnxruntime onarımı (doğru sürüme sabitleme) ayrı iş.
4. **Kod için LLM grafı yok, AST var:** Python `ast` (P0) → tree-sitter (P1) → çağrı grafiği (P2); sembol-bazlı chunk + `index/symbols.tsv`; "sembol = sayfa" hilesiyle mevcut `p0/p1`, `read`, `toc`, `search` altyapısı **değişmeden** kullanılır.
5. **Office'e koordinatlı atıf:** `s.<SayfaAdı>!B2` (xlsx), `s.<slayt no>` (pptx), `L<baş>-<son>` (kod); chunk şemasına geriye uyumlu `kind`, `loc`, `symbol`, `lang` alanları.
6. **`t[:500]` kaldır (P0-1), dedupe'u tam metinle yap, resume'a mtime/hash tazelik kontrolü ekle** (naval vakası); `config.yaml`'daki chunking/context değerlerini ya koda bağla ya dokümanı düzelt.
7. **Secret redaksiyon + güvenlik ön kontrolleri zorunlu** (P0-4): bilinmeyen kod/ofis dosyaları gelmeden önce anahtar/parola/makro/şifreli dosya/zip bomb/harici formül taraması.
8. **RAM 4 GB dostu streaming:** openpyxl `read_only`, `ET.iterparse`, dosya-başına `ast`, `space_explore` satır-satır; aynı anda tek ağır aşama (mevcut `kovan_grind` sıralı tasarımı korunur). 150–200k chunk eşiğinde mmap/LanceDB, kartlar float16.
9. **Her yeni format için 5–10 soruluk "format kabul seti"** (Excel: hücre/formül/sayfa atfı; PPT: slayt/not; kod: sembol tanımı; HTML/EPUB: başlık/paragraf) + mevcut 30 altın soru regresyonu; eşik (0,12) K1 sonrası yeniden kalibre.
10. **Türkçe:** dönüştürücülerde UTF-8/cp1254; OOXML zaten Unicode; OCR'da Surya çok dilli ama Türkçe taranmış belge için ayrı kalite testi gerekir; tesseract eklenirse `tur.traineddata`.

---

## 3. Öncelikli yol haritası (P0 / P1 / P2)

**Efor ölçeği:** S = ≤ yarım gün · M = 1–2 gün · L = 3–5 gün (tek ajan, testler dahil).
Her maddede: **Hedef · Neden kritik · Nasıl (dosyalar) · Efor · Kabul testi · Riskler**.

### P0 — "Her zerresine kadar"ın ön koşulları (ilk hafta; 4 madde)

#### P0-1 — Tam chunk metni: `t[:500]` kırpmasını kaldır + doğru dedupe + tazelik + yeniden-gömme-siz onarım

- **Hedef:** `index/vector/*.meta.jsonl` ve `_all.meta.jsonl` içindeki `text` alanı chunk'ın **tamamını** taşısın; `_all` dedupe'u tam metinle yapılsın; `npy+meta` varsa atlama yerine `md mtime > meta mtime` (veya içerik sha1'i) tazelik kontrolü gelsin; mevcut space **yeniden gömülmeden** onarılsın; naval OCR md'si indekslensin.
- **Neden kritik:** Bugün tam metnin **%77,4'ü** (40,3 M kar) reranker'a, LLM'e, BM25 `search`'e ve `read`'e görünmüyor (K1); dedupe yanlış anahtarla 12 chunk düşürüyor (K2); naval güncel md'si resume yüzünden atlanacak (K3). Bu, format eklentilerinden bağımsız olarak **tüm mevcut 72 kitabın cevap kalitesini** doğrudan yükseltir — en yüksek getirili tek iş.
- **Nasıl:**
  - `scripts/build_vector_index.py`: (a) satır 93 `"text": t[:500]` → `"text": t`; (b) `seen_texts` anahtarını `hashlib.sha1(t.encode("utf-8")).hexdigest()` (tam metin) yap; (c) satır 78 `if npy.exists() and met.exists():` → `+ met.stat().st_mtime >= md.stat().st_mtime` (eskiyse yeniden göm; ya da meta'ya `"md_sha1"` yazıp karşılaştır); (d) `MAX_CHARS`'ı `config.yaml` `chunking.size`'dan oku (config 1200 diyor, kod 2400; ikisinden biri seçilip diğerine uyum yazılmalı — öneri: dokümanı "2400 kar, sayfa-sınırlı, overlap 0" diye düzeltmek, çünkü sayfa atfı buna dayalı); (e) `os.replace` ile atomik yazım (meta yarım kalmasın).
  - **Yeni `scripts/meta_onar.py`** (veya `build_vector_index.py --meta-yenile`): her kitap için `chunk_book(md)` ile tam metinleri üret; `<kitap>.meta.jsonl` satır sayısı `<kitap>.npy` satır sayısına eşitse **yalnız meta'yı** yeniden yaz (embedding dokunulmaz — zaten tam metinden hesaplanmıştı); eşit değilse o kitabı yeniden göm; `_all.meta.jsonl` + `_all.npy`'yi aynı tam-metin dedupe maskesiyle yeniden kur (12 kopya maskesi değişebilir; satır sırası korunur). Rapor: `outputs/logs/meta_onar_<tarih>.json`.
  - `scripts/ask_kovan.py`: `build_prompt`'ta parça başına üst sınır (`max_chunk_chars ≈ 1800`, ortadan kırpma: baş 1200 + son 500) veya `top_k=4`; `config.yaml query.context_budget_tokens: 4000` / `hard_cap_tokens: 8000` **kodda uygulanır** (tahmini token = kar/4; kartlar dahil). Reranker `max_length=512` (token) — tam metinle skorlar değişeceği için `esik_kalibrasyon.py` **yeniden koşulur**.
  - `scripts/space_explore.py`: `read` zaten meta'dan okuyor → otomatik tam metin döner; `search` 52 M kar tarayacak → token önbelleği (`index/lexical_tokens` veya bellek içi) ile 2–4 sn hedefi; `--max-tokens` davranışı aynı.
  - **İşletim (tek seferlik):** `meta_onar` → naval için `index/vector/aerodynamics-for-naval-aviators.{npy,meta.jsonl}`'ı **sil/yedekle** → `python scripts/build_vector_index.py` (naval 21 → 362 chunk; `_all` 23.616 → 23.957) → `batch_extract` (yeni 341 chunk, ~73 batch, ~20–30 dk) → `graf_norm` → `kanit_sayfa` → `build_fact_cards` (~15 dk) → `kart_sayfa` → `space_pack` → `hybrid_ask --eval`.
  - `docs/` güncelle: `space_paketi.md` (`read` artık gerçekten "tam metin"), `grinder.md`, `olcek_notu.md` (meta boyutu 13 MB → ~60 MB; light kopya 167 MB → ~215 MB).
- **Efor:** S (kod ~40 satır) + M (onarım + naval + eval + pack; yarım gün).
- **Kabul testi:**
  1. `_all.meta.jsonl`: medyan `len(text)` > 1.500, max ≈ 2.400; tam 500 olan satır oranı < %1.
  2. `space_explore read flight-dynamics-principles 174` → 1.666 kar chunk'ın tamamı ("…sinusoidal flight path." ile biter), eski çıktı 500 kar / "6.3.2.1 The Lanche" idi.
  3. `_all.npy` satır sayısı ve vektörler değişmedi (onarım yeniden gömme yapmadı); 30 altın soruda retrieval ilk-5 listesi aynı; `hybrid_ask --eval` ≥ 29/30, 0 RED (etiket dağılımı belgelenir).
  4. `search "phugoid mode" --k 3` top-3 aynı (airplane-performance s.669, dynamics-of-atmospheric s.190-192, flight-dynamics-principles s.174), süre < 5 sn.
  5. Naval: `books` 72 kitap · 362 chunk; `read aerodynamics-for-naval-aviators 395` fren paragrafını döndürür; `manifest.json` counts 23.957 chunk / yeni varlık-ilişki-kart sayıları.
  6. `chunk_book` sayısı = kitap meta satır toplamı (23.969 = 23.969), `_all` = toplam − tam-metin kopyaları.
- **Riskler:** Reranker skor dağılımı kayar → eşik 0,12 yeniden kalibre edilmeli (aksi halde fallback oranı artar/azalır); LLM prompt bütçesi (5×2.400 kar ≈ 3.000 token + kartlar 4.000 sınırında) → kırpma kuralı ve test; `search` süresi 4,4× (önbellek şart); `_all.meta.jsonl` 13 → ~60 MB (light kopya büyür, kabul edilebilir); kart/graf katmanları naval için yeniden üretilirken süre (toplam ~40–50 dk).

#### P0-2 — Ofis/tablo/slayt dönüştürme: xlsx, pptx, csv/tsv, html (+docx zenginleştirme, epub/ipynb)

- **Hedef:** `sources/raw`'a giren **xlsx, pptx, csv, tsv, html, epub, ipynb** dosyaları sayfa/koordinat işaretli Markdown'a dönüşsün; her biri `cleaned/<slug>/<slug>.md` + `_meta.json` (`kind`, sayfa adları/slayt başlıkları) üretsin; intake kabul etsin; agent `table`/`slide` komutlarıyla hücre/slayt düzeyinde gezebilsin.
- **Neden kritik:** Kullanıcı sorusunun doğrudan merkezi ("Excel'i, PowerPoint'i her zerresine kadar"); bugün ikisi de `_desteklenmeyen`'e gidiyor. Altyapı (metin→chunk→vektör→BM25→`read`→pack) **hazır**; eksik olan yalnız dönüştürücü + intake + iki gezgin komutu.
- **Nasıl:**
  - **Yeni `scripts/ofis_donustur.py`** (tek çatı; `metin_donustur.py`'nin `isle()` kalıbı — slug, resume, `outputs/logs/ofis_donustur.csv`, hata izolasyonu):
    - `xlsx_donustur(path)`: **A yolu (stdlib):** `zipfile`+`ET` → `xl/workbook.xml` (sayfa adları, `r:id`), `xl/_rels/workbook.xml.rels`, `xl/sharedStrings.xml`, `xl/worksheets/sheetN.xml` (hücre `r/t/f/v`, `inlineStr`), `mergeCells` (`mergeCell ref` → düz metne "A1:C1 = …" notu); **B yolu (varsa `openpyxl`, `read_only=True`, `data_only=False` + `data_only=True` ikinci geçiş):** tarih/sayı biçimi, gizli sayfalar, adlandırılmış aralıklar, tablolar (`ws.tables`), yorumlar, dolu aralık (`ws.calculate_dimension()`). Çıktı her sayfa için: `<!-- s.N -->`, `## Sayfa N: <Ad>`, `| | A | B | C |` pipe tablo (satır başına `| satır_no | değer | … |`), formüller `=A2*B2 (onbellek: 12)` biçiminde; sayfa > 2.400 kar ise satır bloklara bölünür (aynı `s.N`). `_meta.json`: `{"kind":"xlsx","sheets":[{"no":1,"name":"Ozet","range":"A1:C4","rows":4,"cols":3,"formulas":0}, …]}`.
    - `pptx_donustur(path)`: **A yolu (stdlib):** `ppt/presentation.xml` + `ppt/_rels/presentation.xml.rels` → slayt sırası; `ppt/slides/slideN.xml` `<a:t>` metinleri paragraflara göre; notlar `ppt/notesSlides/notesSlideN.xml`; **B yolu (varsa `python-pptx`):** başlık/yer tutucu/madde düzeyi/tablo/görsel sayısı/not. Çıktı: her slayt `<!-- s.N -->`, `## Slayt N: <başlık>`, maddeler, `**Notlar:** …`. `_meta.json`: `{"kind":"pptx","slides":[{"no":1,"title":"…","bullets":4,"has_notes":true,"images":1}]}`.
    - `csv_donustur(path)`: stdlib `csv` (ayırıcı algılama `,`/`;`/`\t`), kodlama `charset-normalizer` (varsa) → UTF-8/cp1254; `<!-- s.1 -->` (veya 500 satırlık bloklarda `s.N`), başlık satırı + `| tablo |`; `_meta.json`: satır/sütun/kodlama.
    - `html_donustur(path)`: `bs4`+`markdownify` (ikisi de kurulu) → başlık/paragraf/tablo/liste; `<script>/<style>` at; `<!-- s.1 -->`; `/html` çok sayfalıysa tek eser.
    - `epub_donustur(path)`: `zipfile`+`defusedxml`+`bs4` → spine sırası bölümler `<!-- s.N -->` (N=bölüm sırası), `# <bölüm başlığı>`; (varsa markitdown yardımcı) — **`ebooklib` (AGPL) kullanma**.
    - `ipynb_donustur(path)`: `json` → markdown hücreleri + kod hücreleri ```` ```python ```` + (varsa) çıktı özeti; hücre sınırı `<!-- s.N -->` (N=hücre no) veya tek sayfa.
    - `docx_donustur` zenginleştirme: mevcut `metin_donustur.docx_metin` korunur; tablolar pipe tablo; varsa `mammoth` (dipnot/sonnot/liste/izlenen değişiklik) veya `python-docx` (üstbilgi/altbilgi) ile `docx_zengin`; yoksa eski davranış (geriye uyumlu test).
  - `scripts/metin_donustur.py`: `DESTEKLENEN = (".txt", ".md", ".docx", ".xlsx", ".pptx", ".csv", ".tsv", ".html", ".htm", ".epub", ".ipynb")`; `isle()` içinde `ext` dallanması: `.txt/.md` mevcut yol; `.docx` mevcut (ya da zengin); diğerleri `ofis_donustur.<fn>`; hedef slug aynı (`cleaned/<slug>/<slug>.md` + `_meta.json`), resume mtime kuralı aynı, hata `HATA …` + CSV'ye `kind` sütunu. Docstring/başlık "txt/md/docx/ofis → Markdown".
  - `scripts/kovan_grind.py`: `SUPPORTED_EXTS = (".pdf", ".txt", ".md", ".docx", ".xlsx", ".xlsm", ".pptx", ".csv", ".tsv", ".html", ".htm", ".epub", ".ipynb")`; intake ön kontrolleri: xlsx/pptx/epub → zip imzası (`PK`) + beklenen iç dosya (`xl/workbook.xml`, `ppt/presentation.xml`, `META-INF/container.xml`); **şifreli OLE (`D0 CF 11 E0`) → red**; makro (`vbaProject.bin`) → red veya `--makro-izni` bayrağı (P0-4); csv/tsv/html/ipynb → boş/ikili değil; `counts`'a `raw_office` (opsiyonel); `convert` aşaması zaten `metin_donustur.py`'yi çağırıyor → ek aşama gerekmez.
  - `scripts/build_vector_index.py`: `chunk_book`'a `kind`/`loc` üretimi (kaynak: `cleaned/<kitap>/_meta.json` varsa `kind`; sayfa işareti `s.N` → xlsx'te `Ozet!A1:C4`, pptx'te slayt no, kitapta sayfa); meta satırı `{book, p0, p1, text, kind, loc}` (eski okuyucular `.get()` ile uyumlu).
  - `scripts/space_explore.py`: **`table <kitap> <sayfa|sheet> [--range A1:D10] [--formula]`** → `cleaned/<slug>/<slug>.md`'den ilgili `<!-- s.N -->` bloğunu (veya `_meta.json`'daki sheet adı→no eşlemesini) kesip döndürür, `_meta.json`'dan döngü/sütun/formül sayısı özeti; **`slide <kitap> <no>`** → slayt bloğu (başlık + maddeler + notlar); `search` sonuç başlığına `[slayt 3]` / `[Sayfa: Formuller]` etiketi; `books` tablosuna `tür` sütunu (pdf/xlsx/pptx/kod…).
  - `scripts/space_pack.py`: `books[].kind` (kaynak türü), `has_raw_pdf` → `has_raw` (herhangi kaynak dosya; geriye uyum için ikisi de yazılabilir), `manifest.counts`'a `tables, slides` (varsa), `layers`'a tablo/slayt satırı; `templates/SPACE_GUIDE.template.md` yeni komutlar.
  - **Bağımlılık:** çekirdek (A yolu) 0 paket; B yolu için `uv pip install openpyxl python-pptx python-docx mammoth` (kanıt: 3,2 sn dry-run); `test_ofis.py` iki modu da (B yokken A) koşturur.
- **Efor:** M (A yolu + intake + komutlar) – L (B yolu + testler + kenar durumları).
- **Kabul testi:**
  1. **xlsx:** 3 sayfalı, formüllü kitap (sentetik `deneme.xlsx` + gerçek bir ofis dosyası) → intake `alinan`; cleaned md'de `<!-- s.1 -->`…`<!-- s.3 -->`, sayfa adları, `=A2*B2 (onbellek: 12)`; "Formuller sayfasında C2'nin formülü ve değeri nedir?" → `=A2*B2`, 12, atıf `[K: <kitap>, s.Formuller!C2]`; birleşik hücre/tarih/boş sayfa testleri.
  2. **pptx:** 10 slayt + not + görsel → 10 işaret, `slide <kitap> 3` başlık+madde+not; `read <kitap> 3` aynı.
  3. **csv:** 1.000 satır, `;` ayırıcı, cp1254 Türkçe başlık → doğru kodlama, ilk/son satır, satır sayısı; **html:** tablo pipe, script atılmış.
  4. **docx/pptx/xlsx bozuk/şifreli/makrolu** → `rejected`/`_desteklenmeyen` + log (koşu ölmez); xlsx zip bomb (açılmış boyut > 200 MB veya oran > 100×) → red.
  5. `openpyxl/python-pptx` yokken (A yolu) temel içerik aynı; varken (B yolu) ek alanlar (tarih, not, merge) dolu — iki modda da testler yeşil.
  6. `space_explore overview` yeni katmanları/sayıları gösterir; `manifest.json` `books[].kind` doğru; mevcut 72 kitap testleri kırılmaz.
- **Riskler:** Büyük xlsx (1M satır) → dolu aralık sınırı + streaming (`read_only=True`); tarih/sayı biçimleri (stdlib yolunda ham seri numarası kalır → B yolu veya açık uyarı); formül önbelleği olmayan dosyalar (Excel'de kaydedilmemiş → `=A2*B2 (onbellek yok)`); sayfa adı↔`s.N` eşlemesi `_meta.json`'da tutulmazsa atıf kayar; TR Excel'de ondalık virgül/yerel tarih; büyük çıktı chunk sayısını artırır (aşağıda ölçek); güvenlik (makro/şifre) P0-4 ile birlikte.

#### P0-3 — Kod P0: Python `ast` ile sembol-bazlı Markdown + sembol indeksi + intake `.py` + `symbol/def` komutu

- **Hedef:** `.py` dosyaları (ve P1'de repo klasörleri) her üst düzey fonksiyon/sınıf/metot için ayrı "sembol sayfası" olacak şekilde `cleaned/<slug>/<slug>.md`'ye dönüşsün; `index/symbols.tsv` tüm sembolleri dosya:satır aralığı, imza, docstring ile listelesin; agent `symbol "<ad>"` / `def <ad>` ile **dosya:satır** bulsun, `read <kitap> <sembol-no>` gövdeyi tam döndürsün.
- **Neden kritik:** "Her çeşit kodu, repoyu" hedefinin ilk basamağı; **0 paket, 0 GPU, 0 LLM**; mevcut sayfa işareti + `p0/p1` + `chunk_book` + `read` + `toc` altyapısıyla %100 uyumlu. Ölçüm (§5.3): runtime 49 dosya → 759 sembol → ~808 chunk; `self_evolving_uav` → 2.034 sembol → ~2.178 chunk — 72 kitabın (23.616 chunk) yanında **küçük** bir yük.
- **Nasıl:**
  - **Yeni `scripts/kod_donustur.py`** (stdlib `ast`, `tokenize`; `metin_donustur.isle()` kalıbı):
    - Her `.py` için üst düzey fonksiyon/async fonksiyon/sınıf ve sınıf içi metotları sırayla çıkar; **her sembol bir "sayfa"** (`<!-- s.N -->`, N = 1-tabanlı sembol sırası; N=0 modül özeti `# <slug>` + modül docstring'i + import listesi + sabitler). Böylece `chunk_book`'un `<!-- s.(\d+) -->` regex'i, `p0 ≤ sayfa ≤ p1`, `space_explore read <kitap> <N>` ve `toc.jsonl` **değişmeden** çalışır.
    - Sembol bloğu: `## def isle (L199-L293)` + imza satırı + docstring (varsa) + gövde ```` ```python ```` bloğu; 2.400 karı aşan sembol aynı `s.N` altında birden çok paragraf/chunk olur (p0=p1=N; `read` hepsini döndürür). Dekoratörler (`@…`) imzaya dahil; iç içe fonksiyonlar üst sembolün gövdesinde kalır (ayrı sembol değil; `index/symbols.tsv`'de `parent` alanıyla not edilebilir).
    - `cleaned/<slug>/symbols.jsonl`: `{no, name, type: "def|async def|class|method", container, line_start, line_end, signature, doc_chars, doc}`.
    - `outputs/logs/kod_donustur.csv`: `file,slug,status,note,at`; `SyntaxError` → `HATA …` (dosya atlanır, koşu ölmez) + dosya `rejected/`'e değil, `sources/raw`'da kalır (ya da `on_kontrol`'e taşınır — intake'te `ast.parse` ön kontrolü).
    - Harici paket yok; B yolu (P1) `tree-sitter`.
  - `scripts/build_vector_index.py`: chunk meta'ya `kind: "code"`, `symbol: "<ad>"`, `symbol_type`, `lang: "py"`, `file`, `loc: "L199-L293"` ekle (kaynak `cleaned/<slug>/symbols.jsonl` + `_meta.json`); kod kitaplarında `MAX_CHARS`'ı 1.600'e düşür (bge-m3 512 token sınırı; 2.400 kar kod ≈ 600–800 token olabilir → kuyruk kaybı); embedding metnine önek: `f"{slug} | {symbol} | {t}"` (sembol adı vektöre güçlü sinyal).
  - `scripts/kovan_grind.py`: `SUPPORTED_EXTS`'e `.py`; intake'te `.py` için "UTF-8 çözülebiliyor + `ast.parse` geçiyor" (boş/ikili/bozuk → `rejected/on_kontrol`); `convert`'te `metin_donustur` yerine `kod_donustur` (ya da `metin_donustur` içinde `ext == ".py"` dalı — ikisi de olur; ayrı script `--stages convert` içinde `metin_donustur.py` + `kod_donustur.py` ardışık koşar).
  - **Yeni `scripts/sembol_indeksi.py`** (veya `kod_donustur --indeks`): `cleaned/*/symbols.jsonl` → `index/symbols.tsv` başlık: `book\tname\ttype\tcontainer\tline_start\tline_end\tsig\tdoc90`; çakışan adlar gruplanır (aynı ad birden çok dosyada); ad fold + substring araması.
  - `scripts/space_explore.py`: **`symbol "<ad>"`** (ve kısaltma **`def "<ad>"`**) → `index/symbols.tsv` fold'lu arama, en fazla 10 sonuç: `kitap: satır L199-L293 · def isle · docstring ilk 90 kar`; **`read <kitap> <sembol-no>`** zaten çalışıyor (sayfa = sembol no; kullanıcıya `symbol` çıktısında "oku: read <kitap> <no>" ipucu); `search` sonuç başlığında `kind=code` etiketi; **`books`** tablosunda `tür=kod`.
  - `scripts/space_pack.py`: `manifest.counts.symbols` (toplam sembol), `layers.symbols` (`index/symbols.tsv`), `books[].kind="code"`, `books[].symbols`; `space_map.json` `layers` + `komutlar`; `SPACE_GUIDE.template.md`.
  - `templates/ontology.yaml` (opsiyonel P1/P2): kod peteği için `MODUL, SINIF, FONKSIYON, TEST, KONFIG` varlık tipleri — LLM'siz deterministik graf için (P2-1).
- **Efor:** M (1–2 gün; dönüştürücü + indeks + komut + testler).
- **Kabul testi:**
  1. `runtime/scripts` (35 dosya) ingest → 337 fonksiyon + 8 sınıf + 26 metot + 35 modül ≈ 406 chunk; `symbol "isle"` → `metin_donustur.py L199-L293` (+ `kovan_grind.py`'deki `isle` varsa ikisi); `symbol "chunk_book"` → `build_vector_index.py L24-L59`.
  2. "xlsx uzantısını hangi fonksiyon/satır kabul ediyor?" → `metin_donustur.py` `isle`/`DESTEKLENEN` (kod sembolü) ilk sırada.
  3. `read <kitap> <sembol-no>` gövdeyi **kırpmadan** döndürür (P0-1 sonrası); 2.400 karı aşan sembol birden çok chunk döndürür, `--max-tokens` keser.
  4. `ast.parse` hatası olan dosya reddedilir + log; 0 çökme.
  5. `self_evolving_uav` (144 dosya) → ~2.178 chunk, 2.034 sembol; `symbol "morphology"`/`def __init__` gibi aramalar dosya:satır verir.
  6. Mevcut 30 altın soru ve 72 kitap testleri etkilenmez.
- **Riskler:** Çok büyük dosya/uzun sembol (ör. `admin\server.py` 2.959 satır, 113 sembol; tek metot 300+ satır) → `MAX_CHARS` bölme, aynı `s.N`; `ast` yalnız Python → P1'de tree-sitter; `@dataclass`/`property` gibi dekoratörlü üyeler (metot sayılır, `type` alanına dekoratör notu); docstring'siz fonksiyonlar (Türkçe yorum gövdede kalır — aranabilir); `index/symbols.tsv` boyutu (759 satır ≈ 100 KB; büyük repolarda 100k sembol → 15 MB, `--max-entities` benzeri sınır).

#### P0-4 — Secret redaksiyon filtresi + güvenlik ön kontrolleri

- **Hedef:** Kaynaktan `cleaned/`'e giden her metin (kod, ofis, metin) **redaksiyondan** geçsin: API anahtarı, parola, token, private key, JWT, `.env` değerleri `[REDACTED:<tür>]` ile değişsin; `.env`/`*.pem`/`id_rsa` gibi dosyalar reddedilsin; makro/şifreli/zip-bomb/harici-formül riskleri intake'te yakalansın.
- **Neden kritik:** Şu an intake yalnız format imzasına bakıyor (K7). Kod/ofis/repo geldiğinde parola/anahtar içeren dosya olduğu gibi `cleaned/`, vektör ve LLM prompt'una girer (bulut olmayan harness bile olsa space paylaşılabilir, light kopya 166 MB ile devredilebilir). "Her şeyi işleyen" sistemin olmazsa olmaz emniyet kemeri.
- **Nasıl:**
  - **Yeni `scripts/gizlilik_tara.py`** (stdlib `re`; `metin_donustur`/`kod_donustur`/`ofis_donustur` tarafından çağrılır + CLI `--tara <dosya>` / `--kuru-kosu`):
    - Desen kataloğu (ad + regex + öncelik): `PRIVATE_KEY` (`-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END …-----`), `AWS_AKIA` (`AKIA[0-9A-Z]{16}`), `OPENAI_SK` (`sk-[A-Za-z0-9_-]{20,}`, `sk-proj-`), `GITHUB` (`ghp_|gho_|ghu_|ghs_|github_pat_[A-Za-z0-9_]{20,}`), `SLACK` (`xox[baprs]-[A-Za-z0-9-]{10,}`), `GOOGLE_API` (`AIza[0-9A-Za-z_-]{35}`), `JWT` (`eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}`), `PAROLA_ATAMA` (`(?i)(password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|şifre|parola|anahtar)\s*[:=]\s*["']?([^\s"',;]{6,})`), `URL_KREDENS` (`://[^:/\s]+:[^@/\s]+@`), `IBAN`/`TCKN` opsiyonel (PII, `--pii` bayrağıyla).
    - Bağlam: eşleşme grubunun tamamı değil, **değer kısmı** `[REDACTED:<tür>]`; false-positive azaltma: hex/hash (yalnız `sha256` gibi 64 hex), örnek/test değerleri (`example`, `changeme`, `xxx`) istisna listesi; Türkçe büyük/küçük harf fold'lu anahtar sözcük.
    - Rapor: `outputs/logs/gizlilik_raporu.csv` (`file, slug, tur, satir, adet, at`) — **değer asla yazılmaz**; stdout'a özet `GIZLILIK: 3 dosya, 7 bulgu (4 PAROLA_ATAMA, 2 OPENAI_SK, 1 PRIVATE_KEY)`.
    - Dosya adı siyah listesi: `.env`, `.env.*`, `id_rsa`, `id_ed25519`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `credentials*.json`, `service_account*.json`, `*.kdbx` → `rejected/gizli/`.
  - `scripts/kovan_grind.py` intake: redaksiyon "dönüştürmeden önce" değil, **kaynak dosyaya dokunmadan** `rejected/gizli/` kararı ve `metin_donustur` çıktısının `cleaned/`'e yazılmadan önce süzülmesi (orijinal `sources/raw`'da kalır ama `cleaned/`, `index/`, `outputs/graph` temiz olur; istenirse `--kaynak-redakte` ile `sources/raw` kopyası da maskelenir). **Not:** `sources/raw` ham dosya taşımaya devam eder (tam kopya); light kopyada `sources/` yok → sızıntı yüzeyi `cleaned/`'dir; kullanıcı uyarısı README'ye.
  - `metin_donustur.py` / `kod_donustur.py` / `ofis_donustur.py`: `metin = gizlilik_tara.redakte(metin)["metin"]` tek çağrı; `_meta.json`'a `redacted: N` alanı.
  - Ofis güvenlik kontrolleri (`ofis_donustur.py` + intake): `xl/vbaProject.bin` veya `ppt/vbaProject.bin` varsa → `RED makro`; dosya başı `\xD0\xCF\x11\xE0` (şifreli OLE) → `RED sifreli ofis`; zip içi açılmış toplam boyut > 200 MB veya sıkıştırma oranı > 100× → `RED zip bomb`; `xl/workbook.xml` içinde `<definedName …>WEBSERVICE|DDE|HYPERLINK(` veya hücre formülünde `WEBSERVICE(`/`CALL(`/`EXEC(` → uyarı + nötrleştirme (`=WEBSERVICE(...)` yalnız metin olarak, asla değerlendirilmez); HTML'de `<script>`/`on*=` → at (bs4).
  - `tests/test_gizlilik.py`: sentetik `.env`, `ayarlar.py` (AWS key, JWT, `password = "…"`, private key), `makro.xlsx`, `sifreli.xlsx` (OLE başlığı) → redaksiyon + red + rapor doğrulaması; `--kuru-kosu` 0 yazma.
- **Efor:** S (yarım gün).
- **Kabul testi:** (1) `ayarlar.py` → `cleaned`'de `[REDACTED:OPENAI_SK]`, `[REDACTED:PAROLA_ATAMA]`; ham değer `cleaned/`, `_all.meta.jsonl`, `cards.jsonl` hiçbirinde yok (`grep` testi); (2) `.env` → `rejected/gizli/`; (3) `makro.xlsx` → `RED makro`; (4) rapor CSV'sinde değer sütunu yok; (5) 0 false positive: mevcut 72 kitapta `--kuru-kosu` taraması (beklenen ≤ birkaç hash/URL örneği; inceleme raporu).
- **Riskler:** False positive (hash/örnek anahtarlar) → istisna listesi + `--kuru-kosu`; false negative (özel format anahtarlar, base64) → "en iyi gayret" + README uyarısı; redaksiyon `cleaned` metnini değiştirdiği için `sources/raw` ile `cleaned` birebir uyumu kaybolur (belgelenmeli); Türkçe `şifre` kelimesi düz metinde nadir → bağlam (`[:=]` + değer) zorunlu.

---

### P1 — Çok dil, repo, yapısal katmanlar, paket v2 (2–4 hafta)

#### P1-1 — tree-sitter ile çok dil + repo harness (`repo_donustur.py`, `index/repo_map.*`, `space_explore repo`)

- **Hedef:** `.js/.jsx/.ts/.tsx/.c/.h/.cpp/.hpp/.java/.go/.rs` dosyaları sembol-bazlı dönüşsün; bir **klasör / zip / git repo** tek "eser" olarak alınabilsin (alt klasör taraması, `.gitignore` farkındalığı, ikili dosya atlama, git geçmişi özeti) ve `space_explore repo <ad> [--tree|--symbols|--hot|--file <yol>]` ile gezilebilsin.
- **Neden kritik:** "Repo" ancak klasör/geçmiş farkındalığıyla işlenir; bugün intake yalnız üst düzey dosya alıyor, inbox'a konan klasör sessizce yok sayılıyor (§1.1 "Repo / git geçmişi / klasör" satırı). `self_evolving_uav` gibi gerçek bir hedef (144 `.py`, 82.140 satır) tek tek dosya olarak değil, **repo** olarak anlamlı.
- **Nasıl:**
  - `uv pip install tree-sitter tree-sitter-python tree-sitter-javascript tree-sitter-typescript tree-sitter-c tree-sitter-go tree-sitter-java tree-sitter-rust` (8 paket; `uv` dry-run kanıtlı). `kod_donustur.py`'ye `TREE_SITTER_DILLERI = {".js": "javascript", …}`; ortak arayüz: `semboller(path) -> [{name, type, container, line_start, line_end, sig, doc}]`; Python yolu `ast` (hızlı, zengin), diğerleri tree-sitter sorguları (`(function_declaration) @fn`, `(class_declaration) @cls`, `(method_definition) @m`, `(call_expression) @call` …). Kurulu değilse: o uzantı reddedilmez, `kod_donustur` "tree-sitter yok → yalnız .py" loglar.
  - **Yeni `scripts/repo_donustur.py`:** girdi `--repo <klasör> [--ad <slug>] [--git-son <N>] [--max-dosya-mb 5] [--max-dosya 5000]`; `git -C <klasör> ls-files -z` (git repo ise; değilse `os.walk` + `.gitignore` basit desenleri) → dosya listesi; ikili atla (NUL baytı / uzantı listesi `.png .jpg .pdf .zip .exe .dll .pyc .npy …`); `sources/repos/<slug>/` altına kopyala (ya da `sources/raw/<slug>.zip` → `sources/repos/<slug>/` aç); tür sınıflandır: kod (kod_donustur), belge (README/*.md → metin_donustur mantığı), yapılandırma (json/yaml/toml/ini → düz metin), veri (csv → ofis), diğer (atla + `files.tsv`'de `atlandi` notu).
  - Çıktı: `cleaned/<repo>/<repo>.md` (dosya sırasına göre `# <repo>`, `## <yol>` ve her sembol `<!-- s.N -->` — N = küresel sembol no; `cleaned/<repo>/symbols.jsonl` + `_meta.json` `{"kind":"repo","files":N,"langs":{...},"loc":N}`); **`index/symbols.tsv`** (book=repo; `path` sütunu eklenir: `path`, `name`, `type`, `line_start`, `line_end`, `sig`, `doc90`); **`index/repos/<slug>.json` + `index/repo_map.md`** (~2–6 KB, agent-okunur): diller, dosya/LOC sayıları, giriş noktaları (`__main__`, `main.py`, `app.py`, `package.json` `main`), en çok sembollü 20 dosya, git'ten sıcak dosyalar (`git log --numstat --format= --since=…` → değişim sayısı + son commit tarihi), top-level modül bağımlılıkları (import grafı özeti). `index/files.tsv`: `path\tlang\tloc\tsha256\tkind\tconverted`.
  - `kovan_grind.py`: `--repo <klasör>` / `inbox/<ad>/` klasörü (alt klasörleri **yalnız repo modunda** tara; normal intake üst düzey kuralı korunur) ya da `inbox/<slug>.zip` (zip → `sources/repos/<slug>/`, zip-bomb korumalı); `convert` aşamasında `repo_donustur.py`.
  - `space_explore.py`: `repo <ad>` → `repo_map.md` özeti; `repo <ad> --tree [--derinlik 2]`; `repo <ad> --symbols "<ad>"`; `repo <ad> --hot`; `repo <ad> --file <yol>` → dosyanın chunk/sembol listesi; `symbol` komutu repo kitap adıyla da çalışır.
  - `space_pack.py`: `counts.repos`, `layers.repo_map`, `books[].kind="repo"`.
- **Efor:** L (3–4 gün; tree-sitter sorguları + repo harness + testler).
- **Kabul testi:** (1) `runtime` repo (49 `.py`, 14.801 satır) → `repo runtime --tree`, 808 chunk, `symbol "chunk_book"` → `scripts/build_vector_index.py L24-L59`; (2) `self_evolving_uav` (venv/git hariç 144 `.py`, 82.140 satır) → ~2.178 chunk, 2.034 sembol; `repo self_evolving_uav --hot` git'ten en sık değişen 10 dosyayı verir; (3) küçük bir JS/TS repo'su (sentetik 5 dosya) → semboller ve satır aralıkları doğru; (4) `.gitignore`'daki dosya alınmaz, ikili atlanır; (5) zip girdisi ve klasör girdisi aynı sonucu verir.
- **Riskler:** tree-sitter API sürüm farkları (wheel'ler dil başına ayrı paket → sürüm sabitleme); bazı dillerde sorgu kapsamı (ör. C makroları, TS dekoratörleri); repo boyutu (dosya sayısı sınırı, `--max-dosya`); git olmayan klasörlerde "hot files" boş; `sources/repos` disk maliyeti (kopya yerine sembolik dış referans seçeneği `--kopyasiz`).

#### P1-2 — Sembol indeksi v2 + kod-uyumlu lexical arama (`def`, `callers` temeli, camelCase/snake_case tokenizer, `search --kind`)

- **Hedef:** `index/symbols.tsv` global (kitap, ad, tür, kapsayıcı, dosya, satır aralığı, imza, docstring, yol); `space_explore def "<ad>"` ve `callers "<ad>"` (Python için `ast` ile çağrı düğümlerinden `calls.tsv`); `search` kod tanımlayıcılarını doğru bölsün; `search --kind code|table|slide|book` filtresi.
- **Neden kritik:** P0-3'ün `symbol` komutu dosya:satır bulur ama "kim çağırıyor / nerede tanımlı / hangi türde" soruları için global indeks + çağrı kenarları gerekir; BM25 bugün `chunkBook`'u tek kelime `chunkbook` yapıyor → kod araması zayıf.
- **Nasıl:**
  - `scripts/kod_donustur.py` içine `cagrilari_cikar(ast)`: her `Call` düğümünde `f.func.id` / `f.func.attr` → `(caller_symbol, callee_name, line)`; `index/calls.tsv`: `book\tcaller\tcallee\tline`. `space_explore callers "<ad>"` → çağıranlar (en fazla 15: `kitap: sembol (Lx)`), `callees "<ad>"` benzeri.
  - `scripts/space_explore.py` `TOKEN_RE`: fold sonrası kelimeyi `[a-z0-9]+` parçalarına ayır (zaten fold küçük harfe indiriyor; `chunkBook` → `chunk`, `book`; `chunk_book` → `chunk`, `book`; `getHTTPResponse` → `get`, `http`, `response` + birleşik hal de indekslenir) — kitap metinlerinde zararsız, kod aramasında kritik; `--kind` meta alanı `kind` üzerinden filtre (meta'da yoksa kitap türü `manifest.books[].kind`'den).
  - `tests/test_sembol.py` + `space_pack` `counts.symbols` / `layers.symbols`.
- **Efor:** M (1–2 gün).
- **Kabul testi:** `def "slugify"` → `metin_donustur.py:47-53`; `callers "slugify"` → `isle` (metin_donustur.py) çağırır; `search "chunk_book" --kind code` → `build_vector_index.py` sembol chunk'ı ilk sırada; kitap aramaları (30 altın soru BM25 top-5) değişmez.
- **Riskler:** Dinamik çağrılar (`getattr`, dekoratörler, `self.x()`) ad çözümü belirsiz → "en iyi gayret" + tür notu (`cagri_turu: ad|nitelikli`); büyük indekste `symbols.tsv` boyutu; tokenizer değişikliği mevcut BM25 skorlarını hafif kaydırır (eval ile doğrula).

#### P1-3 — Tablo/hücre yapısal katmanı (`index/tables/tables.jsonl`, `space_explore table`)

- **Hedef:** xlsx sayfaları, csv dosyaları, **PDF'lerin pipe tabloları** ve docx tabloları yapısal olarak listelensin: `{table_id, book, kind, sheet|page, range, headers[], n_rows, n_cols, formulas, md_path|offset}`; `space_explore table <kitap> <sheet|sayfa> [--range A1:D10] [--formula] [--csv]` hızlı kesit döndürsün.
- **Neden kritik:** P0-2 cleaned md'ye pipe tablo yazar (çalışır) ama (a) "kaç tablo var, hangi sayfada, kaç satır" özeti yok; (b) PDF'teki tablolar marker pipe tablosu olarak metinde duruyor ama tablo olarak indekslenmiyor; (c) büyük xlsx'te yalnız aralık okumak gerekir (context'i 2.400 kar blokları doldurmasın).
- **Nasıl:** Yeni `scripts/tablo_indeksi.py`: (1) `cleaned/*/_meta.json` `kind=xlsx/csv` → sayfa/aralık/başlık/satır-sütun/formül sayısı; (2) `cleaned/*/*.md` içinde ardışık `|` satır bloklarını tara (pipe tablo parser: ayırıcı satır `|---|`, ilk satır başlık, en az 2 satır) → `{book, page(önceki <!-- s.N -->), range:"md@offset", headers, n_rows, n_cols}`; PDF/docx tabloları bu yolla. `space_explore.py`: `table <kitap> <sayfa|sheet> [--range] [--formula]` — xlsx'te `_meta.json` sayfa adı→no → cleaned md bloğu; `--range A1:D10` hücreleri `A1=…` biçiminde kesit; `--formula` yalnız formül satırları; PDF'te sayfadaki tabloları `md@offset`'ten okur. `space_pack`: `counts.tables`; `layers.tables`.
- **Efor:** M (1–2 gün).
- **Kabul testi:** (1) sentetik xlsx: `table deneme Formuller --formula` → `C2 =A2*B2 (12)`, `D2 =SUM(C2:C3) (42)`, `C3 =A3*B3 (30)`; `--range A1:B3` yalnız o kesit; (2) naval md: sayfa 6/419'daki içindekiler tabloları `table aerodynamics-for-naval-aviators 6` ile satır satır (en az 5 tablo bulunur); (3) 72 kitapta tablo sayımı `manifest.counts.tables`'a yazılır (0 hata, ardışık düz metin yanlışlıkla tablo sayılmaz: en az 2 sütun + ayırıcı şartı).
- **Riskler:** Pipe tablo yanlış pozitifleri (MATLAB/ASCII tablolar, kod blokları) → kod çiti içi hariç, ayırıcı satır şartı; büyük tablolar (100k satır) → `--range` zorunlu / ilk 50 satır özet; hücre adı↔md bloğu eşlemesi `_meta.json` ile.

#### P1-4 — Slayt katmanı + EPUB/IPYNB/HTML ince ayar (`index/slides.jsonl`, `space_explore slide`)

- **Hedef:** pptx sunumları `index/slides.jsonl` (`book, slide_no, title, bullets, notes_chars, images, tables`) ile yapısal listelensin; `slide <deck> <no>` başlık/madde/not döndürsün; EPUB bölümleri ve IPYNB hücreleri `s.N` işaretleriyle cleaned md'ye girsin (P0-2'nin B yolu/tamamlayıcısı).
- **Neden kritik:** "PowerPoint'i her zerresine kadar" — slayt notları çoğu zaman asıl içeriktir; slayt sırası = `s.N` eşlemesi atıf için şart.
- **Nasıl:** `ofis_donustur.py` `pptx_donustur` çıktısına `_meta.json.slides` + `index/slides.jsonl` yazımı; `space_explore slide <deck> <no>` (cleaned md'den `<!-- s.N -->` bloğu + `_meta.json` özeti); `books` tablosunda `slayt` sayısı; EPUB `spine` sırası → `s.N` (bölüm başlığı `#`), IPYNB hücre sırası → `s.N` (markdown + kod + çıktı özeti).
- **Efor:** S–M.
- **Kabul testi:** 12 slaytlık sentetik sunum (2 slaytta not, 1 tablo, 1 görsel) → `slides.jsonl` 12 satır; `slide deck 4` başlık+maddeler+not; EPUB 3 bölüm → 3 işaret; IPYNB 2 hücre → 2 işaret; `manifest.counts.slides=12`.
- **Riskler:** python-pptx yoksa stdlib yolu notları `<a:t>` ile alır ama madde düzeyi/görsel sayısı kaybolur (B yolu önerilir); akıllı sanat/SmartArt; slayt gizli (`show=0`) ise yine alınır (not düşülür).

#### P1-5 — Paket/gezgin v2 (`space_pack.py`, `manifest.json`, `space_map.json`, `SPACE_GUIDE`) + `marker_dilimli` entegrasyonu

- **Hedef:** `manifest.json` `format_version: "kovan-space/2"` (geriye uyumlu ek alanlar): `counts.{books, chunks, entities, relations, cards, symbols, tables, slides, repos, code_files, code_lines}`; `layers.{metin, vector, graph, cards, symbols, tables, slides, repo_map, package}`; `books[].{slug, kind, chunks, pages|slides|sheets|symbols, md_bytes, has_raw, has_raw_pdf}`; `notes` güncel (K1 sonrası "text tam", naval sonrası sayılar). `space_explore overview` yeni katmanları yazsın; `SPACE_GUIDE.template.md` yeni komut tablosu + atıf biçimleri (`[K: kitap, s.Sheet!B2]`, `[K: repo/ dosya.py, L199-L293]`, `[K: deck, slayt 3]`). Ayrıca `marker_runner.py`: taranmış PDF'te (`native_quality < 600`) `marker_single` yerine `marker_dilimli.py` alt süreci (`--dilim 25`, RAM formülü `0.7+0.045×dilim`; GPU'da `VLLM_GPU_MEMORY_UTILIZATION=0.60` vb.; `rc==2` kısmi politikası); `done()` tazelik: `md mtime >= pdf mtime` (PDF güncellenirse yeniden işlenir).
- **Neden kritik:** Agent `overview`/`books`/`SPACE_GUIDE` ile uzaya girer; yeni katmanlar ve türler manifest'te görünmezse agent onları bulamaz; K3/K4 (bayat naval + `has_raw_pdf` yanlışı) burada kapanır; `marker_dilimli` bağlanmadan OCR'lı PDF'ler 4 GB limitte yine atlanır.
- **Nasıl:** `scripts/space_pack.py` (`scan_books` tür algılama: `cleaned/<slug>/_meta.json` → kind, yoksa uzantı; `layers`; `notes`; `books[]`); `templates/SPACE_GUIDE.template.md`; `scripts/marker_runner.py` (dilimli çağrı + testler `tests/test_marker_dilimli.py`'ye ek `marker_runner` entegrasyon testi, model/GPU'suz: `--kuru-kosu` bayrağı ile komut satırı doğrulaması); `scripts/space_explore.py` `overview` (manifest v1 ve v2'yi okuyabilir; v1'de eski çıktı).
- **Efor:** M (1–2 gün).
- **Kabul testi:** `space_explore overview` 72 kitapta yeni `layers` + `kinds` dağılımı; manifest v1 kopyada (eski space) kırılmaz; sentetik taranmış 30 sayfalık PDF → `marker_runner` `marker-dilimli-ok` loglar; `has_raw` xlsx/pptx/py için `true`.
- **Riskler:** `format_version` tüketicileri (testler v1 bekliyorsa güncelleme); `overview` token bütçesi (yeni satırlar ~150 token ekler, `--max-tokens` korur); marker_dilimli GPU ortam değişkenleri (12 GB VRAM + WSL 6 GB sınırı; naval_ocr.md §4.3).

---

### P2 — Derinleşme: grafik, görsel, medya, ölçek (4–8 hafta+)

#### P2-1 — Çağrı grafiği + kod ontolojisi (deterministik graf)
- **Hedef:** `index/calls.tsv` (caller, callee, line, kind: ad/nitelikli/import) Python + tree-sitter dilleri; `ontology.yaml` kod peteği şablonu (`MODUL, SINIF, FONKSIYON, TEST, KONFIG, API_UCNOKTASI`; `TANIMLAR, CAGIRIR, IMPORT_EDER, TEST_EDER`); LLM'siz graf üretici `outputs/logs/graph_entities_clean.jsonl` / `graph_edges_clean.jsonl` şemasına uyumlu (varlık `{name,type,desc,file}`, kenar `{from,to,type,evidence,file}`).
- **Neden:** "Bu fonksiyon neden değişti, kim çağırıyor, import döngüsü nerede" soruları; kart/entity altyapısı (isim, derece, `entity_index.tsv`) kodda da çalışır hale gelir.
- **Nasıl:** `kod_donustur.py` `cagrilari_cikar` (P1-2) + `import` düğümleri; tree-sitter `(call_expression)`/`(import_statement)` sorguları; `scripts/kod_graf.py` → deterministik graf + `space_explore callers/callees/imports`; `templates/kod_ontolojisi.yaml`.
- **Efor:** L. **Kabul:** `runtime` repo: `callers "isle"` en az 3 çağıran; import grafiği `metin_donustur` → `kovan_paths`; döngü tespiti raporu. **Risk:** dinamik çağrılar, `*args/**kwargs`, yeniden dışa aktarma (re-export) yanlış atıflar → tür etiketi.

#### P2-2 — Görsel/diyagram katmanı
- **Hedef:** PDF sayfalarından şekil/diyagram görüntüleri + altyazı + OCR metni: `index/figures.jsonl` (`book, page, bbox, caption, kind, ocr_text, image_path`), `space_explore figure <kitap> <sayfa>`; opsiyonel VLM caption; şekil sayfaları için "boş sayfa" oranı düşer (naval: 19 boş, 34 yalnız başlık).
- **Nasıl:** `pypdfium2` (kurulu; sayfa→PNG 150 dpi) + marker `extract_images=True` (veya surya layout bbox'ları; `marker_dilimli.py` şimdilik `extract_images=False` → bayrak) + `tesseract` (kurulursa; Apache-2.0, `tur.traineddata`) veya surya OCR; `scripts/gorsel_donustur.py`; chunk meta `kind: "figure"`, `loc: "s.50#fig1"`; P2+: yerel VLM (Qwen2.5-VL-3B Q4, llama.cpp; ~2,5 GB VRAM) ile diyagram açıklaması (LLM caption üretimi RAM/GPU maliyetli, ayrı süreç, isteğe bağlı).
- **Efor:** M–L. **Kabul:** naval s.300–301 şekil sayfaları `figure` → başlık + (varsa) OCR; sentetik matplotlib diyagramlı PDF → erişilebilir. **Risk:** GPU 12 GB'da surya+VLM paylaşımı; VLM halüsinasyonu → caption'lar "VLM özeti" etiketli, kaynak metinle ayrı; RAM 4 GB bütçesi dışı süreç → `kovan_paths.ram_uygun` benzeri ön kontrol.

#### P2-3 — Ses/video
- **Hedef:** mp3/wav/m4a/mp4 → zaman damgalı transkript: `cleaned/<slug>/<slug>.md` içinde `<!-- t.00:01:23 -->` (veya 30 sn'lik dilim = `s.N`), `kind: "transcript"`, `space_explore read <kitap> <dilim>`; video → ses + (P2+) 1 kare/60 sn görüntü.
- **Nasıl:** `ffmpeg` (kurulu 9.0.1) → 16 kHz mono WAV; `faster-whisper` (MIT; small ~460 MB CPU'da yavaş, GPU'da hızlı; `medium` ~1,5 GB); `scripts/ses_donustur.py`; `build_vector_index` `t.` işaretlerini `s.N`'e çeviren adaptör (veya `<!-- s.N -->` + `_meta.json` zaman eşlemesi — mevcut chunker'a uyum için `s.N` = 30 sn dilim, zaman damgası `_meta.json`'da).
- **Efor:** L. **Kabul:** 60 sn sentetik Türkçe TTS/mikrofon kaydı → 2 dilim, cümleler doğru; `search` transkriptte bulur. **Risk:** model indirme ~1 GB; Türkçe WER; GPU paylaşımı; sessiz/uzun kayıt; telif.

#### P2-4 — Kod/tablo embedding iyileştirmesi + hibrit ağırlık
- **Hedef:** Kod sembolleri için ikinci vektör (ör. `Qwen3-Embedding-0.6B` ~1.2 GB, Apache-2.0; veya `bge-code` sınıfı) **yalnız sembol özeti/imza/docstring** üzerinde; ikinci npy `index/vector_code/<kitap>.npy`; `ask_kovan` hibrit (bge-m3 kitap + kod modeli) ağırlıklı skor; tablolar için satır/başlık özeti embedding'i.
- **Neden:** bge-m3 genel amaçlı; `get_pitch_rate()` gibi tanımlayıcılarda anlam vektörü zayıf kalır; BM25 + sembol adı eşleşmesi kısa vadede yeterli, ölçekte kod modeli ayrışır.
- **Nasıl:** ayrı model yolu `kovan_paths`; `build_vector_index --kod-model`; `hybrid_ask` ağırlık kalibrasyonu; `olcek_bench` ile karşılaştırma.
- **Efor:** M–L. **Kabul:** 10 kod sorusu (tanım/amaç/çağıran) → ikinci model Recall@5 ≥ bge-m3 + %10. **Risk:** VRAM (0.6B ~1.5 GB fp16), RAM 4 GB süreç bütçesi (model + matris), model indirme; getiri belirsizse bırak (ölç, karar ver).

#### P2-5 — Ölçek: mmap, ANN, BM25 ters indeks, kart float16
- **Hedef:** 150–200k chunk eşiğine hazırlık: `ask_kovan.retrieve` `_all.npy`'yi mmap+bloklu okusun (olcek_bench: 16 MB tampon, 3,3 ms); `_all` + `cards` 2 GB RAM eşiğini aşınca LanceDB IVF-PQ (nprobes=16, refine=5 → Recall@24 %100 @9,8 ms) veya mmap; `space_explore search` için token/posting önbelleği (`index/lexical/postings.json` veya sqlite) — tam metinle 52 M kar taraması 2–4 sn'den <0,5 sn'ye.
- **Nasıl:** `scripts/ask_kovan.py` (`np.load(mmap_mode="r")` + 4096 satır blok dot), `scripts/build_lexical.py` (opsiyonel), `scripts/olcek_bench.py` güncelle; `cards.npy` float16 devam; kod/ofis chunk'ları için kart üretilmez (LLM grafiği yalnız kitaplarda) → kart sayısı 113.588'de kalır.
- **Efor:** M. **Kabul:** 100k sentetik satırla mmap/LanceDB testi; `search` 52 M kar < 0,5 sn; RAM 4 GB bütçesinde `ask_kovan` tepe RSS ölçümü. **Risk:** ANN parametreleri veriyle yeniden kalibre; mmap Windows'ta RSS'e yansır (olcek_notu §4).

#### P2-6 — Git geçmişi / değişim analizi
- **Hedef:** Repo kitabına `index/commits.jsonl` + `cleaned/<repo>/gecmis.md` (`kind: "git"`): son N commit özeti (tarih, yazar, mesaj, değişen dosyalar, `--numstat`), dosya başına değişim sıklığı (hot files), `git blame` ile satır→commit eşlemesi; `space_explore history <repo>`.
- **Nasıl:** `repo_donustur.py` `--git-son 200` (`git log --format=… --numstat -z`), `git blame --line-porcelain` sınırlı; commit mesajları+diff özetleri chunk (`kind: "commit"`), P1-1'in `hot` çıktısını besler.
- **Efor:** M. **Kabul:** `runtime` repo (git HEAD 9bb9144) → son commit "5. tur taban…", `history runtime --dosya scripts/kovan_grind.py` → 3 commit. **Risk:** büyük geçmiş (zaman aşımı, `--since`/`--max-count`), ikili diff, gizli bilgi commit mesajlarında (P0-4 redaksiyonu burada da).

#### P2-7 — Arşiv / e-posta + güvenlik olgunlaştırma
- **Hedef:** zip/tar/7z → güvenli açma + tür yönlendirme (zip bomb, yol kaçışı `../`, symlink yok); `.eml` (stdlib `email`) / `.msg` (markitdown Outlook, `olefile`) → başlık/gövde/ekler; `msoffcrypto` ile şifreli ofis tespiti; HTML sanitizasyonu; formül `WEBSERVICE/DDE/CALL/EXEC` uyarıları; `--kuru-kosu` intake.
- **Efor:** M. **Kabul:** sentetik zip bomb, `../` kaçışlı zip, eml+ek → güvenli/red + rapor. **Risk:** arşiv patlaması (açılmış boyut tavanı), antivirüs etkileşimi.

---

### Yol haritası özet tablosu

| Madde | Ne açar | Efor | Dosyalar (yeni / değişen) | Kabul özeti |
|---|---|---|---|---|
| **P0-1** | Tam chunk metni (77,4% geri), doğru dedupe, tazelik, naval indeks | S+M | `build_vector_index.py`, yeni `meta_onar.py`, `ask_kovan.py`, `space_explore.py`, `esik_kalibrasyon.py` (yeniden koşu) | `read s.174` 1.666 kar; eval ≥29/30; naval 362 chunk |
| **P0-2** | xlsx, pptx, csv/tsv, html, epub, ipynb; docx zengin | M–L | yeni `ofis_donustur.py`, `metin_donustur.py`, `kovan_grind.py`, `build_vector_index.py`, `space_explore.py`, `space_pack.py` | xlsx formül hücre atfı; pptx slayt+not; iki mod testi |
| **P0-3** | Python kodu sembol-bazlı; `symbols.tsv`; `symbol/def` | M | yeni `kod_donustur.py`, yeni `sembol_indeksi.py`, `build_vector_index.py`, `kovan_grind.py`, `space_explore.py`, `space_pack.py` | runtime 49 dosya→808 chunk; `symbol "isle"` → dosya:satır |
| **P0-4** | Secret redaksiyon + ofis güvenlik | S | yeni `gizlilik_tara.py`, `metin_donustur.py`, `kovan_grind.py`, `ofis_donustur.py` | `[REDACTED:*]`; `.env`/makro/şifreli red; rapor |
| **P1-1** | tree-sitter çok dil + repo harness + repo_map + `repo` | L | `kod_donustur.py`, yeni `repo_donustur.py`, `space_explore.py`, `space_pack.py` | self_evolving_uav 2.178 chunk; `repo --hot` |
| **P1-2** | `def/callers`, camelCase BM25, `--kind` | M | `kod_donustur.py`, `space_explore.py` | `callers "slugify"`; kod araması ilk sırada |
| **P1-3** | Tablo katmanı (xlsx/csv/PDF pipe tabloları) | M | yeni `tablo_indeksi.py`, `space_explore.py` | `table deneme Formuller --formula` → 3 formül |
| **P1-4** | Slayt katmanı + epub/ipynb ince ayar | S–M | `ofis_donustur.py`, `space_explore.py` | 12 slayt → `slides.jsonl`; `slide deck 4` |
| **P1-5** | Paket v2 + `marker_dilimli` entegrasyonu | M | `space_pack.py`, `SPACE_GUIDE.template.md`, `marker_runner.py`, `space_explore.py` | overview yeni katmanlar; taranmış PDF → dilimli OCR |
| **P2-1…7** | Çağrı grafı, görsel, ses/video, kod modeli, ölçek, git, arşiv | L/M | `kod_graf.py`, `gorsel_donustur.py`, `ses_donustur.py`, `build_lexical.py`, `repo_donustur.py` | her biri kendi kabul testi |

---

## 4. "Uzayı genişletme" mimarisi

### 4.1 Katman haritası — bugünkü 5 katman → önerilen 9 katman (hepsi tek space klasöründe)

| Katman | Bugün | Yeni (hedef) | Nerede durur | Üreten | Okuyan |
|---|---|---|---|---|---|
| 1. Metin | ✓ `cleaned/<slug>/<slug>.md` + `<!-- s.N -->` (72/72) | Aynı biçim **tüm türler için**: xlsx sayfa=`s.N` (ad `_meta.json.sheets`), pptx slayt=`s.N`, kod sembol=`s.N`, repo sembol=`s.N`, epub/ipynb bölüm/hücre=`s.N` | `cleaned/<slug>/<slug>.md` + **`_meta.json`** (`kind`, `sheets`/`slides`/`symbols`/`files`, sayfa adları) | `marker_runner`, `metin_donustur`, `ofis_donustur`, `kod_donustur`, `repo_donustur` | `space_explore read`, `build_vector_index`, `batch_extract`, `space_pack` |
| 2. Vektör | ✓ `index/vector/<kitap>.npy` + `.meta.jsonl`, `_all.*`; şema `{book,p0,p1,text}` **text 500 kar** | Şema: `{book, p0, p1, text(TAM), kind, loc, symbol?, symbol_type?, lang?}`; `_all` tam-metin dedupe; tazelik `md mtime` | `index/vector/` (+ P2-4 `index/vector_code/`) | `build_vector_index.py` (`meta_onar.py`) | `ask_kovan`, `hybrid_ask`, `space_explore` |
| 3. Graf | ✓ `outputs/logs/graph_entities_clean.jsonl` + `graph_edges_clean.jsonl`, `index/edge_pages.tsv` | Kitaplar aynı; **kod için deterministik AST grafı** (P2-1, aynı şema) | `outputs/logs/` | `batch_extract` + `graf_norm` (kitap); `kod_graf.py` (kod) | `space_explore entity`, `build_fact_cards` |
| 4. Kart | ✓ `index/fact_cards/cards.jsonl` + `cards.npy` (float16) + `cards.pages.tsv` | Aynı; yeni formatlara LLM kart **üretilmez** (RAM/LLM dostu) | `index/fact_cards/` | `build_fact_cards`, `kart_sayfa` | `ask_kovan.retrieve_cards`, `space_explore card` |
| 5. Paket | ✓ `manifest.json`, `index/space_map.json`, `index/toc.jsonl`, `index/entity_index.tsv`, `SPACE_GUIDE.md`, `README.md` | **v2**: `counts/layers/books[]` yeni alanlar (kind, symbols, tables, slides, has_raw…); `toc.jsonl` sınıf/slayt başlıklarını da alır | space kökü + `index/` | `space_pack.py` | Agent (ilk okuma), `space_explore overview/books/toc` |
| 6. **Sembol indeksi** | ✗ | `index/symbols.tsv`: `book path name type container line_start line_end sig doc90`; (P2) `index/calls.tsv`: `book caller callee line kind` | `index/` | `sembol_indeksi.py` / `kod_donustur.py` / `repo_donustur.py` | `space_explore symbol|def|callers|callees` |
| 7. **Tablo katmanı** | ✗ (veri pipe tablo olarak md'de) | `index/tables/tables.jsonl`: `{table_id, book, kind(xlsx|csv|pdf|docx), loc, range, headers, n_rows, n_cols, formulas, md_offset}` | `index/tables/` | `tablo_indeksi.py` (xlsx `_meta.json` + pipe tablo parser) | `space_explore table` |
| 8. **Slayt katmanı** | ✗ | `index/slides.jsonl`: `{book, slide_no, title, bullets, notes_chars, images, tables}` | `index/` | `ofis_donustur.py` | `space_explore slide` |
| 9. **Repo haritası** | ✗ | `index/repo_map.md` (~2–6 KB, agent-okunur) + `index/repos/<slug>.json` + `index/files.tsv` + `index/symbols.tsv` (yol sütunu) | `index/` | `repo_donustur.py` | `space_explore repo [--tree|--symbols|--hot|--file]` |
| (P2) Şekil | ✗ | `index/figures.jsonl` + `sources/figures/<kitap>/s.N_figK.png` | `index/` + `sources/figures/` | `gorsel_donustur.py` | `space_explore figure` |
| (P2) Transkript | ✗ | `cleaned/<slug>/<slug>.md` (`kind=transcript`) + `_meta.json` zaman eşlemesi | `cleaned/` | `ses_donustur.py` | `space_explore read/search` |

**Tek space kuralı korunur:** tüm yeni katmanlar `index/` altında **küçük metin/tsv/jsonl** dosyalarıdır (YAML/JSON/TSV; stdlib okur); büyük ikili (npy, kaynak) yine `index/vector/` ve `sources/`'ta. Light kopya (GPU'suz gezgin) bu dosyalarla tam çalışır: `symbols.tsv`, `tables.jsonl`, `slides.jsonl`, `repo_map.md` `sources/` ve `*.npy` olmadan da gezilebilir. `space_explore.py` stdlib-only kalır (satır-satır akış, RAM ~0).

### 4.2 Önerilen klasör düzeni (aero-control örneği)

```text
<space>/
  cleaned/<slug>/<slug>.md            # pdf, docx, xlsx, pptx, html, epub, ipynb, py, repo (hepsi)
  cleaned/<slug>/_meta.json           # {"kind":"xlsx|pptx|py|repo|...", "sheets":[...], "slides":[...], "symbols":N, ...}
  cleaned/<slug>/symbols.jsonl        # kod/repo: sembol no → dosya, satır aralığı, imza, doc
  index/
    vector/<slug>.npy + <slug>.meta.jsonl     # meta: {book,p0,p1,text,kind,loc,symbol?,lang?}
    vector/_all.npy + _all.meta.jsonl
    symbols.tsv                       # YENİ: book, path, name, type, container, line_start, line_end, sig, doc90
    calls.tsv                         # P2: book, caller, callee, line, kind
    tables/tables.jsonl               # YENİ: tablo/hücre üst verisi
    slides.jsonl                      # YENİ
    repos/<slug>.json                 # YENİ: repo haritası (makine)
    repo_map.md                       # YENİ: repo haritası (agent, ≤6 KB)
    files.tsv                         # YENİ: repo dosya envanteri
    toc.jsonl / entity_index.tsv / edge_pages.tsv / space_map.json / fact_cards/ (mevcut)
  outputs/logs/graph_*_clean.jsonl    # mevcut (+ kod grafı aynı şema)
  manifest.json / SPACE_GUIDE.md / README.md   # v2 alanlarıyla
  sources/raw/… (pdf, ofis, py, zip) ; sources/repos/<slug>/… (repo kopyası, taşımada çıkarılabilir)
```

### 4.3 `manifest.json` / `space_map.json` / `SPACE_GUIDE.md` güncellemeleri

- **`manifest.json`** (`format_version: "kovan-space/2"`; v1 okuyucular ek alanları yok sayar):
  ```json
  {"format_version": "kovan-space/2", "slug": "aero-control",
   "counts": {"books": 72, "chunks": 23957, "entities": 116171, "relations": 87283, "cards": 113588,
              "symbols": 0, "tables": 0, "slides": 0, "repos": 0, "code_files": 0, "code_lines": 0},
   "kinds": {"pdf": 69, "md": 3},
   "layers": {"metin": {...}, "vector": {...}, "graph": {...}, "cards": {...}, "symbols": {"path": "index/symbols.tsv", "count": 0},
              "tables": {"path": "index/tables/tables.jsonl", "count": 0}, "slides": {"path": "index/slides.jsonl", "count": 0},
              "repo_map": {"path": "index/repo_map.md", "count": 0},
              "package": {"files": ["manifest.json", "SPACE_GUIDE.md", "README.md", "index/space_map.json", "index/toc.jsonl", "index/entity_index.tsv"]}},
   "books": [{"slug": "adaptive-control", "kind": "pdf", "chunks": 321, "pages": 461, "md_bytes": 670945,
              "has_raw": true, "has_raw_pdf": true, "symbols": 0}],
   "notes": ["chunk metni tam (P0-1)", "naval OCR indekslendi: 362 chunk", "..."]}
  ```
- **`index/space_map.json`**: `layers` sözlüğü 9 katman + her biri için "hangi komutla gezilir"; `komutlar` listesine `table`, `slide`, `symbol`, `def`, `callers`, `repo`, `figure`; `kinds` dağılımı; `books[]` yeni alanlar; `notes` (token bütçesi, atıf biçimleri). Boyut hedefi < 200 KB (bugün 28,6 KB); en yüksek dereceli 100 varlık + en çok sembollü 20 dosya.
- **`SPACE_GUIDE.md`** (`templates/SPACE_GUIDE.template.md`): "Ne nerede?" tablosuna 4 yeni satır (sembol, tablo, slayt, repo); komut örneklerine:
  ```bash
  python space_explore.py . table deneme Formuller --range C2:D3 --formula
  python space_explore.py . slide sunum 4
  python space_explore.py . symbol "chunk_book"        # veya: def "chunk_book"
  python space_explore.py . repo runtime --hot
  ```
  Atıf biçimleri: `[K: kitap, s.174]` · `[K: kitap, s.Formuller!C2]` · `[K: sunum, slayt 4]` · `[K: repo/scripts/kovan_grind.py, L663-L666]` · `[K: kitap, s.12 "Şekil 4.2"]`.
  Uyarı satırı güncellenir: "`read` sayfanın **tam** chunk metnini verir (≤ ~2.400 kar); bütçe için `--max-tokens`".

### 4.4 `space_explore` yeni komutlar ve token bütçesi

| Komut | Veri kaynağı | Çıktı | Tipik token (varsayılan `--max-tokens 1200`) |
|---|---|---|---|
| `table <kitap> <sheet\|sayfa> [--range A1:D10] [--formula]` | `cleaned/<slug>/<slug>.md` + `_meta.json` (+ `tables.jsonl`) | sayfa başlığı, döngü/satır/formül sayısı; aralık kesiti; formüller `=… (önbellek)` | 250–500 (aralık 300–600) |
| `slide <kitap> <no>` | `cleaned` `<!-- s.N -->` + `_meta.json.slides` / `slides.jsonl` | başlık, maddeler, notlar, görsel sayısı | 200–350 |
| `symbol "<ad>"` / `def "<ad>"` | `index/symbols.tsv` | ≤10 sonuç: `kitap: yol Lx-Ly · tür ad · doc90` + `read <kitap> <no>` ipucu | 150–300 |
| `callers "<ad>"` / `callees "<ad>"` (P2) | `index/calls.tsv` | ≤15 çağıran/çağrılan `kitap: sembol (Lx)` | 200–400 |
| `repo <ad> [--tree\|--symbols\|--hot\|--file <yol>]` | `index/repo_map.md` / `repos/<ad>.json` / `files.tsv` | repo özeti veya istenen dilim | 400–800 |
| `read <kitap> <sayfa\|sembol-no>` | `_all.meta.jsonl` (artık **tam metin**) | chunk metni; 2.400 kar ≈ 600 token; 2 chunk'lı sayfa `--max-tokens` ile kesilir | 150–650 |
| `search "<q>" [--k N] [--kind K]` | `_all.meta.jsonl` | skor + `kitap s.X` + `kind` etiketi + 300 kar bağlam | 300–600 |
| `overview` / `books` | `manifest.json` (v2) | yeni katmanlar + tür dağılımı (+~150 token) | 650–1100 |

**Token bütçesi ilkesi:** varsayılan 1200 token (`N*4` kar sınırı, `--max-tokens` her komutta geçerli) korunur; yeni komutların hepsi "kesit" döndürür (tüm sayfa/tüm repo asla basılmaz); `read` K1 sonrası 500→~600 token (tek chunk) ama **eksiksiz**; ajan akışı: `overview → books → (search | symbol | table | slide | repo) → read → card/entity`.

### 4.5 Ölçek etkisi (chunk, ANN, RAM, kartlar)

**Chunk projeksiyonu (ölçüm + hesap):**

| Kaynak | Birim | Chunk/eser | 100 eser | Not |
|---|---|---:|---:|---|
| Kitap PDF (ort. 357 s.) | 72 kitap → 23.616 chunk | ~328 | ~32.800 | bugünkü ölçek; naval sonrası 23.957 |
| Excel (5 sayfa × 200 satır × 6 sütun ≈ 6.000 hücre ≈ 10–16 bin kar) | 1 çalışma kitabı | ~25–50 | ~2.500–5.000 | 2.400 kar blok/sayfa; büyük 10 MB xlsx (50k dolu hücre) ~250–500 chunk |
| PowerPoint (30 slayt, ~300 kar/slayt + not) | 1 sunum | ~30–45 | ~3.000–4.500 | 1 slayt = 1 chunk (`p0=p1=slayt no`) |
| Python repo (runtime: 49 dosya, 14.801 satır) | 1 repo | **808** (ölçüldü: 759 sembol + 49 modül) | — | `self_evolving_uav` (144 dosya, 82.140 satır) → **~2.178** |
| CSV/HTML/EPUB (orta boy) | 1 eser | 5–50 | 500–5.000 | uzunluğa bağlı |

- **Toplam senaryo:** 72 kitap + 100 ofis + 10 orta repo ≈ 23.957 + ~6.000 + ~8.000 ≈ **38.000 chunk** → `_all.npy` ~150 MB (float32 1024d), tam yükleme RAM ~180 MB; **eşik 150–200k satıra uzak** (4–5× büyüme payı). Kartlar: **yeni formatlara LLM grafiği/kart üretilmezse** 113.588'de kalır (222 MB float16); kitaplar da 3× büyürse kart ~340k → `olcek_notu` projeksiyonuyla ~2 GB RAM → mmap/LanceDB (P2-5) devreye girer.
- **BM25 maliyeti:** `search` metin uzunluğuyla doğrusal; 500 kar/23,6k chunk (11,8 M kar) bugün 0,68 sn → tam metinle 52,1 M kar ≈ **~3 sn/sorgu** (Python döngüsü); P0-1 kabulünde ölçülür, P1-2/P2-5'te token önbelleği/posting ile <0,5 sn hedeflenir. 38k chunk'ta +%60.
- **RAM 4 GB bütçesi:** tüm yeni dönüştürücüler streaming (openpyxl `read_only`, `ET.iterparse`, dosya-başına `ast`, zipfile üye-başına okuma); `space_explore` zaten satır-satır (~40 MB); `ask_kovan` bugün `_all.npy` tam yükleme + `cards` mmap → mmap'e geçiş (P2-5) ~80–90 MB tasarruf. Ağır işler (OCR, kart, yeniden gömme) sıralı ve tek.
- **Sayfa/koordinat:** `p0/p1` int kalır (sayfa/slayt/sembol sırası); xlsx için `loc` string (`Ozet!A1:C4`), kod için `L199-L293`; `kind` alanı sorgu filtresi (`--kind`) ve kart/graf üretiminden **dışlama** için kullanılır (LLM grafı yalnız `kind in {"book","pdf","md","epub"}`).

---

## 5. Kanıtlar — temp'te yapılan deneyler

Tüm deneyler `C:\Users\108097\AppData\Local\Temp\ivmex\k5_5\` altında; gerçek space'e **yazılmadı** (yalnız `space_explore.py` ile salt okuma komutları koşuldu), model/LLM/GPU çağrısı yok, paket kurulmadı (`uv --dry-run` yalnız çözümleme yaptı).

### 5.1 Deney (a) — `markitdown 0.1.10` ile sentetik dönüştürme (`p3a_ornekler.py`, `p3b_markitdown_deney.py`)

**Girdi:** stdlib ile üretilmiş 10 sentetik dosya (`ornekler/`): `deneme.csv` 97 B · `deneme.docx` 1.067 B (Heading1 + paragraf + tablo) · `deneme.epub` 1.044 B (tek bölüm) · `deneme.html` 330 B (başlık, paragraf, tablo, liste) · `deneme.ipynb` 392 B (1 md + 1 kod hücresi) · `deneme.md` 34 B · `deneme.pdf` 615 B (elle yazılmış tek sayfa: "KOVAN PDF deneme: phugoid mode 0.1 rad/s") · `deneme.pptx` 882 B (minimal paket) · `deneme.txt` 44 B (`\f` ile 2 sayfa) · `deneme.xlsx` 2.405 B (**2 sayfa:** `Ozet` 3×4 + `Formuller` 3×4, 3 formül: `=A2*B2` önbellek 12, `=SUM(C2:C3)` önbellek 42, `=A3*B3` önbellek 30; paylaşılan metin tablosu).

**Sonuç 1 — düz `import markitdown` (bu venv):**

```text
$ D:/kovan/.venv/Scripts/python.exe -X faulthandler p3b_markitdown_deney.py
Windows fatal exception: access violation
  ... File "D:/kovan/.venv/Lib/site-packages/markitdown/_markitdown.py", line 17: import magika
  ... File "D:/kovan/.venv/Lib/site-packages/magika/magika.py", line 29: import onnxruntime
  ... File "D:/kovan/.venv/Lib/site-packages/onnxruntime/__init__.py", line 26
  ... File "D:/kovan/.venv/Lib/site-packages/onnxruntime/capi/_pybind_state.py", line 32 in <module>
rc = -1073741819 (0xC0000005)
```

`import onnxruntime` **tek başına da** her çalışma dizininden aynı şekilde çöküyor (onnxruntime 1.32.0, `onnxruntime.dll` 22,6 MB + `onnxruntime_pybind11_state.pyd` 23,5 MB; magika 1.0.3). Yani sorun markitdown'da değil, **venv'deki onnxruntime kurulumunda**; magika/onnxruntime'ı import eden her kütüphane (marker'ın CPU `fast`/Indra ONNX modu dahil — bu turda denenmedi) risk altında. **Not:** `requirements.txt` bu iki paketi sabitliyor (`onnxruntime==1.32.0`, `magika==1.0.3`, `markitdown==0.1.10`).

**Sonuç 2 — `magika` stub'ı ile** (markitdown çalışsın diye `sys.modules["magika"]` sahte modül; `identify_stream` "error" döner → markitdown uzantı tabanlı tahmine düşer):

| Dosya | Sonuç | Süre | Çıktı özeti / hata mesajı |
|---|---|---:|---|
| txt | ✓ OK | 0,05 sn | `Birinci sayfa İkinci sayfa: phugoid modu.` — **`\f` kayboldu** (2 sayfa 1'e indi) → sayfalı txt için `metin_donustur` daha doğru |
| md | ✓ OK | 0,01 sn | `# Baslik - madde 1 - madde 2` (liste işaretleri düzleşti) |
| html | ✓ OK | 0,00 sn | `# Uçuş Kontrolü` + paragraf (kalın korunmuş) + pipe tablo (`Mod / Frekans / Phugoid / 0.1 rad/s`) + `* PID * LQR` |
| csv | ✓ OK | 0,00 sn | pipe tablo: `\| kitap \| yazar \| yil \| … \| Fundamentals of Flight \| Shevell \| 1989 \| …` |
| pdf | ✓ OK | 0,01 sn | `KOVAN PDF deneme: phugoid mode 0.1 rad/s` (pdfminer.six + pdfplumber kurulu olduğu için) |
| epub | ✓ OK | 0,00 sn | `**Title:** Deneme EPUB **Language:** tr **Identifier:** urn:uuid:1 # Bolum 1 Epub deneme metni.` (defusedxml + bs4 kurulu) |
| ipynb | ✓ OK | 0,00 sn | `# Not defteri Kp = 2.5 ```python def kp_hesapla(x): return 2.5 * x print(kp_hesapla(2)) ``` ` |
| **docx** | ✗ HATA | — | `FileConversionException: … DocxConverter threw MissingDependencyException … include the optional dependency [docx]` (gerekli: **mammoth**, lxml zaten var) |
| **xlsx** | ✗ HATA | — | `… XlsxConverter threw MissingDependencyException … optional dependency [xlsx]` (gerekli: **openpyxl + pandas**; pandas var) |
| **pptx** | ✗ HATA | — | `… PptxConverter threw MissingDependencyException … optional dependency [pptx]` (gerekli: **python-pptx**) |

Stub'la `import markitdown` 4,72 sn sürdü (ağır bağımlılık ağacı: requests, magika, pdfplumber, bs4…); dönüşümler 0,00–0,05 sn. **Yorum:** markitdown kurulu ama (1) olduğu gibi çalışmıyor, (2) docx/xlsx/pptx için yine ek paket gerekiyor, (3) formül/üstbilgi/not gibi yapısal zenginliği yok, (4) `\f` sayfa sınırını siliyor. Buna karşılık **HTML, EPUB, IPYNB, CSV, PDF-metin** için ek bağımlılık olmadan iyi bir "yardımcı dönüştürücü" — çekirdek yol olmamalı.

### 5.2 Deney (b) — hazır araçlar ve kurulum ortamı (`where`, yaygın yollar, paket envanteri, `uv --dry-run`)

| Araç | PATH | Yaygın yollar | Sonuç |
|---|---|---|---|
| `soffice` / `soffice.exe` / `libreoffice` / `libreoffice.exe` | yok | `C:\Program Files\LibreOffice\program\soffice.exe/.com`, `Program Files (x86)\…`, `C:\Program Files\LibreOffice` | **YOK** |
| `pandoc` | yok | `C:\Program Files\Pandoc\pandoc.exe` | **YOK** |
| `tesseract` | yok | `C:\Program Files\Tesseract-OCR\tesseract.exe`, `%LOCALAPPDATA%\Programs\Tesseract-OCR\…` | **YOK** |
| `ctags` / `universal-ctags` / `pdftotext` / `magick` | yok | — | YOK |
| **`git`** | **VAR** `C:\Users\108097\AppData\Local\Programs\Git\cmd\git.exe` | — | VAR |
| `node` / `npm` | VAR (Node.js) | — | VAR |
| **`ffmpeg`** | **VAR** (winget `Gyan.FFmpeg…ffmpeg-9.0.1-full_build`) | — | VAR |
| **`uv`** | **VAR** 0.13.13 (winget `astral-sh.uv`) | — | VAR |
| Microsoft Office (Excel/PowerPoint) | — | `C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE`, `POWERPNT.EXE` | **Kurulu** — ama `pywin32`/`win32com` yok ve COM otomasyonu önerilmez |

**Python ortamı (`D:/kovan/.venv`, 191 dağıtım):**
- **Kurulu (ilgili):** `markitdown 0.1.10`, `pandas 2.3.3`, `numpy 2.4.6`, `pdfplumber 0.11.10`, `pdfminer.six`, `pypdf 7.4.0`, `pypdfium2 5.10.1`, `pymupdf 2.2 (fitz)`, `beautifulsoup4 4.15.0`, `lxml 6.2.1`, `markdownify 1.2.4`, `defusedxml 0.7.1`, `charset-normalizer 3.5.3`, `xlsxwriter 3.3.6`, `tiktoken 0.14.0`, `tokenizers 0.23.3`, `pillow 13.0.0`, `pygments 2.21.0`, `networkx 3.6.1`, `onnxruntime 1.32.0` (**çöküyor**), `transformers 5.24.1`, `sentence-transformers 6.3.0`, `torch 2.7.1+cu126`, `safetensors`, `lancedb 0.24.3`, `pyarrow 22.0.0`, `pyyaml`, `psutil`, `requests`, `lightrag-hku 1.5.8`, `graphrag 3.0.6`, `marker-pdf 2.2.1`, `surya-ocr 0.24.1`, `indra-ocr`.
- **YOK (ilgili):** `openpyxl`, `python-pptx`, `python-docx`, `mammoth`, `tree-sitter` (+ tüm gramerler), `ebooklib`, `docling`, `unstructured`, `mineru`/`magic-pdf`, `camelot-py`, `tabula-py`, `odfpy`, `html2text`, `pytesseract`, `easyocr`, `rapidocr-onnxruntime`, `xlrd`, `pywin32`, `jedi`, `libcst`, `parso`, `radon`, `msoffcrypto-tool`, `duckdb`, `polars`, `chardet`.
- **pip yok:** `D:/kovan/.venv/Scripts/python.exe -m pip …` → `No module named pip`; kurulum yolu **`uv pip install --python D:/kovan/.venv/Scripts/python.exe …`** (docs'taki `uv venv`/`uv pip install` ile tutarlı).
- **`uv pip install --dry-run`** (kurulum yapmadı; 3,20 sn): *"Resolved 19 packages… Would download 12 packages… Would install 15 packages"*: `cobble 0.1.4`, `ebooklib 0.21`, `et-xmlfile 2.0.0`, `mammoth 1.13.1`, `openpyxl 3.1.5`, `python-docx 1.2.0`, `python-pptx 1.0.2`, `tree-sitter 0.27.0`, `tree-sitter-c 0.24.2`, `tree-sitter-go 0.25.0`, `tree-sitter-java 0.23.5`, `tree-sitter-javascript 0.25.0`, `tree-sitter-python 0.25.0`, `tree-sitter-rust 0.24.2`, `tree-sitter-typescript 0.23.2` (rc=0). → Ağ ve tekerlekler hazır; **ekleme eforu düşük**. (`ebooklib` AGPL-3.0 → listeye gerek yok; EPUB için stdlib+bs4 yeterli.)
- **Ağ notu:** `uv` çalışıyor (paket çözümlemesi); buna karşılık `urllib` ile `pypi.org/pypi/<paket>/json` sorgum 180 sn'de zaman aşımına uğradı (lisans bilgisi PyPI JSON'dan çekilemedi; lisanslar kurulu metadata + bilinen değerlerden verildi).

### 5.3 Deney (c) — Python `ast` ile sembol sayımı (`p4_ast_sembol.py`, `p7_repo_ast.py`)

**KOVAN runtime kodu (49 `.py`, 14.801 satır; parse hatası 0):**

| Grup | Dosya | Satır | Fonksiyon | Sınıf | Metot | Sembol toplamı | Docstring'li |
|---|---:|---:|---:|---:|---:|---:|---|
| `scripts/` | 35 | 10.065 | 337 | 8 | 26 | 371 | — |
| `tests/` | 14 | 4.736 | 42 | 52 | 294 | 388 | — |
| **Toplam** | **49** | **14.801** | **379** | **60** | **320** | **759** | fonksiyon 158/379 · sınıf 12/60 · metot 16/320 |
| `templates/` | 0 `.py` | — | — | — | — | — | — |

**Sembol chunk tahmini:** 49 modül özeti + 759 sembol = **808 chunk** (ortalama sembol ~19 satır / ~608 kar → 2.400 kar sınırının çok altında; 808 chunk, 72 kitabın 23.616 chunk'ının **%3,4'ü**).

**Örnek 4 script (istenen kanıt):**

| Script | Satır | Fonksiyon | Sınıf | Metot | Docstring'li | İlk semboller (örnek) |
|---|---:|---:|---:|---:|---:|---|
| `metin_donustur.py` | 317 | 14 | 0 | 0 | 9/14 | `slugify` L47-53 · `oku_metin` L56-65 · `sayfala` L69-76 · `md_kur` L79-84 · `docx_metin` L153-183 · `isle` L199-293 · `main` L296-312 |
| `build_vector_index.py` | 150 | 2 | 0 | 0 | 0/2 | `chunk_book` L24-59 (36 satır) · `main` L61-146 (86 satır) |
| `space_explore.py` | 963 | 29 | 0 | 0 | 10/29 | `fold` L75-77 · `cmd_search` · `cmd_card` · `cmd_entity` · `cmd_read` … (+15) |
| `kovan_grind.py` | 1.060 | 39 | 3 | 5 | 11/47 | `atomic_write_json` L84-103 · `sha256_file` L106-111 · `pid_alive` L157-195 · `LockHeld` L198-203 · `stage_intake` L557-660 · `stage_convert` L673-… |

**Gerçek repo örneği — `self_evolving_uav` (venv/git/pytest-cache hariç):** 144 `.py`, **82.140 satır**, 0 parse hatası → **1.570 fonksiyon + 113 sınıf + 351 metot = 2.034 sembol**, docstring'li 1.703 → **~2.178 sembol chunk** (144 modül + 2.034). En çok sembollü dosyalar: `admin\server.py` 113 sembol / 2.959 satır · `tests\test_engine_worker.py` 70 / 1.632 · `engine\store.py` 63 / 2.075 · `engine\tools.py` 53 / 2.206 · `airframe\morphology.py` 49 / 1.840. (Dizin: 17.123 dosya; `.py` dışında `.h` 1.260, `.hpp` 549, `.json` 1.137, `.xml` 630, `.csv` 297 → P1-1 tree-sitter + repo harness için gerçekçi hedef.)

### 5.4 Ek kanıtlar (aynı turda ölçüldü — `p5_kirpma_analizi.py`, `p5b_kitap_kiyas.py`, `p6_xlsx_stdlib.py`)

**(a) `t[:500]` kayıp ölçümü (gerçek space, salt okunur):**

```text
_all.meta.jsonl: 23.616 chunk / 72 kitap
text uzunluğu: min 1 · ort 498 · medyan 500 · max 500
tam 500 karakter: 23.458 chunk (%99,3)
kayıtlı toplam metin: 11.771.826 kar
chunk_book (güncel cleaned md) ile TAM chunk metni: 23.969 chunk · 52.088.962 kar
görünmeyen: 40.317.136 kar (%77,4)  — kayıplı kitap: 72/72
örnek: flight-dynamics-principles s.174 → TAM 1.666 kar ↔ meta 500 kar
  TAM son 120 kar: "…2gh (6.23) which describes the exchange of kinetic and potential energy as the aeroplane flies the sinusoidal flight path."
  meta son 120 kar: "…governing the characteristics of the mode. 6.3.2.1 The Lanche"
space_explore read flight-dynamics-principles 174 → 672 kar (başlık+atıf dahil), "6.3.2.1 The Lanche" ortasında bitiyor
```

- En çok kayıp: `planning-algorithms` 992 chunk, 2.367.708 kar → görünen 494.866 (%79 kayıp); `fundamentals-of-flight` 1.068 chunk %76; `fundamentals-of-aerodynamics` 1.047 %77; `computer-controlled-systems` 604 %83; `missile-guidance-and-control-systems` 566 %84.
- `chunk_book` 23.969 ↔ kitap `.meta.jsonl` toplamı 23.628 ↔ `_all` 23.616: fark = (a) **naval**: meta 21 ↔ yeni md `chunk_book` 362 (+341; md mtime 2026-12-22 12:19:19 > meta 2026-12-21 15:17:12) ve (b) kırpılmış metinle dedupe sonucu düşen 12 chunk (atmospheric 1, computer-controlled 9, missile 2).
- `space_explore search "phugoid mode" --k 3` (bu tur): 0,68 sn · `phugoid (df 88), mode (df 379)` · 421 eşleşme · top-3: `airplane-performance-stability-and-control s.669` [19,33] · `dynamics-of-atmospheric-flight s.190-192` [16,64] · `flight-dynamics-principles s.174` [16,08] — mevcut dokümanlarla uyumlu (regresyon tabanı).
- `sources/raw` 87 PDF · `cleaned/` 72 eser (69 PDF + 3 md) → **18 PDF cleaned'sız** (arxiv 6 + nasa 12: `arxiv-1802-04388-…`, `arxiv-2310-10597-…`, `arxiv-2408-05022-…`, `arxiv-2501-15768-…`, `arxiv-2607-12801-…`, `arxiv-2611-20266-…`, `nasa-aeroelastic-mav-flight-control-2002`, `nasa-aoa-aos-calibration-output-error-2013`, `nasa-argument-based-airworthiness-assurance-small-uas-2015`, `nasa-flight-test-approach-adaptive-control-research-2011`, `nasa-forced-oscillation-wind-tunnel-testing-faser-2012`, `nasa-gain-scheduling-orion-launch-abort-2011`, `nasa-gps-pitot-static-calibration-output-error-2011`, `nasa-noise-prediction-maneuvering-rotorcraft-2000`, `nasa-playbook-uas-ux-goal-oriented-planning-2018`, `nasa-proportional-navigation-guidance-systems-1952`, `nasa-spectral-lyapunov-function-ltv-2010`, `nasa-utm-tcl4-strategic-deconfliction-performance-2020`); `inbox/` boş.

**(b) stdlib xlsx PoC (`p6_xlsx_stdlib.py`) — `openpyxl` yokken `deneme.xlsx`:**

```text
[Ozet] 4 satir x 3 sutun · dolu hucre 11 · formul 0
   A1 = Parametre · B1 = Deger · C1 = Birim · A2 = Kp · B2 = 2.5 · C2 = boyutsuz · A3 = Hiz · B3 = 15 · C3 = m/s · A4 = Not · B4 = Sentetik ucus kontrolu ozeti
[Formuller] 3 satir x 4 sutun · dolu hucre 11 · formul 3
   C2 = =A2*B2 (onbellek 12) · D2 = =SUM(C2:C3) (onbellek 42) · C3 = A3*B3 (onbellek 30)
```

→ `zipfile` + `xml.etree.ElementTree` + `re` (≈90 satır) ile sayfa adları, paylaşılan metin, hücre değerleri ve formüller + önbellek değerleri doğru çıktı: **stdlib hızlı yolunun çekirdeği kanıtlandı** (P0-2'de temel; tarih/biçim/merge için openpyxl opsiyonel B yolu).

**(c) Lisans envanteri (kurulu metadata):** marker-pdf 2.2.1 → Apache-2.0; surya-ocr 0.24.1 → Apache-2.0; magika 1.0.3 → Apache-2.0; onnxruntime 1.32.0 → MIT; pandas 2.3.3 → BSD-3; pdfplumber 0.11.10 → MIT; pypdfium2 5.10.1 → BSD-3-Clause/Apache-2.0; pymupdf 2.2 → **AGPL-3.0/ticari** (yeni bağımlılık yapma); beautifulsoup4 4.15.0 → MIT; markdownify 1.2.4 → MIT; lxml 6.2.1 → BSD-3; tiktoken 0.14.0 → MIT; lightrag-hku 1.5.8 → MIT; graphrag 3.0.6 → MIT; lancedb 0.24.3 → Apache; torch 2.7.1 → BSD-3; transformers 5.24.1 → Apache-2.0; defusedxml 0.7.1 → PSF; psutil 7.2.2 → BSD-3; pyyaml 6.0.5 → MIT; charset-normalizer 3.5.3 → MIT. (Kurulu olmayanlar için bilinen lisanslar §2 tablolarında: openpyxl MIT, python-pptx MIT, python-docx MIT, markitdown MIT, tree-sitter MIT, LibreOffice MPL-2.0, pandoc GPL-2.0+, Docling MIT, Unstructured Apache-2.0, MinerU AGPL-3.0, ebooklib AGPL-3.0, camelot MIT (+Ghostscript AGPL), tesseract Apache-2.0, faster-whisper MIT.)

---

## 6. "Eğer 1 günün olsa sırayla şunları yapardım"

En yüksek getirili 5 adım (toplam ~10–13 saat; her adım kendi kabul testiyle kapanır):

1. **P0-1 — Tam chunk metni + onarım + naval (1,5–2 saat).** `build_vector_index.py`'de `text[:500]` → tam metin, tam-metin dedupe, `mtime` tazelik kontrolü; `meta_onar.py` ile **yeniden gömme yapmadan** 23.616 meta'yı yenile (embedding zaten tam metinden); naval'ın eski `npy/meta`'sını silip yeniden göm (21 → 362 chunk); `ask_kovan.py` prompt kırpma kuralı; `esik_kalibrasyon.py` + `hybrid_ask --eval` + `space_pack`. **Neden ilk:** Tek satırlık bir kusur tüm cevap kalitesini kırpıyor; format eklemekten bağımsız olarak bugünün 72 kitabına anında %77,4 daha fazla metin verir.
2. **P0-4 — Secret redaksiyon + güvenlik ön kontrolleri (1 saat).** `gizlilik_tara.py` (regex katalogu + dosya adı kara listesi + rapor), intake'e makro/şifreli OLE/zip-bomb kontrolleri, dönüştürücü çıkışına son süzgeç. **Neden ikinci:** Yeni formatları açmadan **önce** emniyet kemerini tak — ilk giren xlsx/kod dosyası `.env`/anahtar içerebilir.
3. **P0-2 — Ofis/tablo/slayt dönüştürme (3–4 saat).** `ofis_donustur.py`: xlsx (stdlib + varsa openpyxl), pptx (stdlib + varsa python-pptx), csv/tsv, html, epub, ipynb; `metin_donustur.DESTEKLENEN` + `kovan_grind.SUPPORTED_EXTS` genişletme + imza kontrolleri; `space_explore table/slide`; sentetik + gerçek bir xlsx/pptx ile mini-space'te uçtan uca (`--skip-graph --skip-cards`). **`uv pip install openpyxl python-pptx python-docx mammoth` (3 sn çözümleme)** — opsiyonel B yolu; markitdown'ı çekirdeğe koyma (import çöküyor).
4. **P0-3 — Python kodu sembol-bazlı (2–3 saat).** `kod_donustur.py` (`ast`; her sembol = `<!-- s.N -->`, `symbols.jsonl`), `sembol_indeksi.py` → `index/symbols.tsv`, intake `.py`, `build_vector_index` meta `kind/symbol/loc`, `space_explore symbol/def`; `runtime/scripts` üzerinde uçtan uca (406 chunk) + `symbol "isle"` → `metin_donustur.py L199-L293`.
5. **Paket v2 + kapanış (1 saat).** `space_pack.py` (`counts/layers/books[].kind/has_raw`, `format_version kovan-space/2`), `SPACE_GUIDE.template.md` yeni komutlar/atıf biçimleri, `manifest.json` tazeleme (naval sayıları), `space_explore overview`; `unittest discover` (mevcut 227 test + yeni testler) ve 30 altın soru regresyonu.

**Gün sonu hedef durum:** 72 kitap tam metinle + naval 362 chunk indekste; xlsx/pptx/csv/html/epub/ipynb/python kodu intake→cleaned→vektör→`space_explore` hattında; secret filtresi ve ofis güvenlik kontrolleri aktif; `table/slide/symbol/def` komutları; manifest v2. **Sonraki hafta:** P1-1 (tree-sitter + repo harness), P1-3 (tablo katmanı), P1-5 (paket + `marker_dilimli`), ardından P2.

---

## 7. Kaynaklar (bu turda okunan/doğrulanan)

- `README.md`, `docs/sistem_denetimi_2026-12-21.md` (§5–7), `docs/korpus_ogutme_2_2026-12-22.md`, `docs/naval_ocr.md`, `docs/space_paketi.md`, `docs/grinder.md`, `docs/olcek_notu.md`, `docs/ram_analizi.md`, `docs/isletim_rehberi.md`
- `scripts/metin_donustur.py`, `scripts/build_vector_index.py`, `scripts/kovan_grind.py` (intake/convert), `scripts/ask_kovan.py`, `scripts/hybrid_ask.py` (RED/esik), `scripts/space_explore.py` (search/read/bütçe), `scripts/space_pack.py` (layers/notes), `scripts/marker_runner.py` (done/OCR guard), `scripts/batch_extract.py` (chunk_file), `scripts/build_fact_cards.py`, `templates/SPACE_GUIDE.template.md`
- Space (salt okunur): `manifest.json`, `SPACE_GUIDE.md`, `config.yaml`, `ontology.yaml`, `index/vector/*.meta.jsonl` + `_all.meta.jsonl`, `cleaned/*/*.md` (naval dahil), `sources/raw` listesi
- Deney dosyaları (temp): `C:\Users\108097\AppData\Local\Temp\ivmex\k5_5\{p1_paketler.py, p1b_import.py, p2_markitdown.py, p3a_ornekler.py, p3b_markitdown_deney.py, p4_ast_sembol.py, p5_kirpma_analizi.py, p5b_kitap_kiyas.py, p6_xlsx_stdlib.py, p7_repo_ast.py, p8_lisans.py, p9_pypi_lisans.py, ornekler\*, read_174.txt}`





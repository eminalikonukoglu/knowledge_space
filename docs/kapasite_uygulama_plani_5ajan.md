# KOVAN 2.0 — Kapasite Uygulama Planı (6. Tur): 5 Ajanlık İş Paketi + Kütüphane Seçimleri

**Tarih:** 2026-12-22 · **Durum:** plan — uygulama henüz başlamadı (müdür onayı bekliyor) · **Karar:** D26
**Temel:** `docs/kapasite_1_format_kapsamasi.md` … `kapasite_5_yol_haritasi.md` (commit `ee65a65`) · **Kod tabanı:** `ee65a65` (HEAD = origin/main)
**Kullanıcı isteği:** *"5 ajana uygun plan yaz; web search de yap; yüksek yıldızlı ya da çok bilinen hazır kütüphane varsa onları da ekleriz gerekli ise."*

---

## 0. Yönetici özeti

5 ajanlık kapasite analizi (K1–K5) tek cümlede şunu söyledi: **KOVAN bugünkü haliyle "her çeşit dosya/kod/repo/Excel/PPT" ve "her zerresine kadar" iddiasını karşılamıyor.** En yüksek getirili dört P0 işi + K2'nin ek kritik bulguları (native OCR kapısı, revizyon körlüğü, bayat katmanlar) + 5. turun yarım kalan veri hattı (18 PDF + yeni naval md'si) bu planda **5 ajanlık iş paketine** bölündü.

**Yaklaşım:** Çekirdek dönüştürücüler **stdlib öncelikli** yazılır (0 paket, tek space, çevrimdışı); **7 küçük, izin verici lisanslı, yüksek yıldızlı kütüphane** (toplam 9 paket, 6 indirme) opsiyonel "zengin yol" olarak eklenir (yoksa da çalışır, varsa daha zengin çıktı). Ağır/ağır-bağımlılıklı veya AGPL araçlar (markitdown, docling, kreuzberg, ebooklib, detect-secrets) çekirdeğe **alınmaz**; gerekçeleri §2.3'te.

**Bitti sayılma (özet):**
1. `t[:500]` kırpması kalktı; `_all.meta.jsonl` tam metin (medyan > 1.500 kar, 500'de kesik < %1); `read` cleaned md'deki sayfa bloğunun **tam metnini** döndürüyor; naval 21 → ~362 chunk; 18 yeni PDF cleaned + indekste.
2. xlsx, pptx, csv/tsv, html, epub, ipynb, py ve repo klasörü dönüşüyor; `space_explore table|slide|symbol|def|repo` çalışıyor; intake kabul/red kararlarını veriyor.
3. Secret redaksiyon + `.env`/anahtar dosyası reddi + makro/şifreli OLE/zip-bomb/harici-formül kontrolleri devrede; raporda anahtar değeri asla yok.
4. Tazelik: md değişince vektör/graf/kart yenilenir; `batch_extract` state budar / kitap bazlı temizler; grinder `kanit_sayfa` + `kart_sayfa` koşar; `marker_runner` bozuk OCR metin katmanını "native" saymaz, gerekirse `marker_dilimli`'ye yönlendirir.
5. `manifest.json` v2 (`kind`, `symbols`, `tables`, `slides`, `repos`, `has_raw`, `layers`), `space_pack` bunu üretir, `overview/books` gösterir; testler **227 → ~330+ yeşil**; 30 altın soru **≥ 29/30 (hedef 30/30), 0 RED, 0 hata**; eşik yeniden kalibre; dokümanlar güncel; commit + push.

**Toplam efor:** ~2 iş günü (Dalga 0: 10 dk · Dalga A paralel 5 ajan: ~1,5 gün · Dalga B entegrasyon: ~0,5 gün · Dalga C veri+eval+yayın: ~0,5 gün).

**6. tur kapsamı DIŞI (7. tur / P1–P2 kuyruğu):** tree-sitter çok dil aktif kullanımı (kurulur, P1'de), çağrı grafiği (`calls.tsv`), PDF pipe tablolarının ayrı tablo indeksi, toc onarımı, kart kanıtı 110-kar kesiminin kaldırılması, 5 bozuk OCR kitabın yeniden OCR'ı (ayrı GPU gece işi), 100. kitap, ANN/LanceDB, ColPali/görsel katman.

---

## 1. Başlangıç durumu (2026-12-22, commit `ee65a65`)

| Katman | Bugün |
|---|---|
| cleaned | 72 kitap md (52,0 MB, 27.407 `<!-- s.N -->` işareti) · diskte 87 PDF + 3 md = 90 eser · 18 yeni PDF (277 s) convert bekliyor · naval yeni md 944.377 B / 936.562 kar / 420 s. işareti ama **hiçbir katmanda yok** |
| vektör | 72 kitap · 23.616 chunk · `_all.meta.jsonl` 11,77 M kar — **%99,3 chunk tam 500'de kesik** (gerçek metin 52,08 M kar → %77,4 görünmez) · naval vektörü eski 21 chunk |
| graf | 116.171 varlık · 87.283 ilişki · 13.871 pencere · 19.052 yetim varlık (%16,8) · 9.575 kenar sayfasız (%11,0) · naval eski 222 varlık/125 ilişki |
| kart | 113.588 kart (float16 222 MB) · `cards.pages.tsv` %76,8 · `toc.jsonl` 1.556 satır (67/72 kitapta yalnız belge başlığı) · `entity_index.tsv` 113.114 satır |
| kalite | 30/30 kabul (29 native + 1 LightRAG-fallback, eşik 0,12) · 227 test OK · 5 "native" kitap aslında bozuk OCR metin katmanı (4,06 M kar, 1.833 chunk, 5.824 kenar) |
| ikinci petek | `makine-ogrenmesi`: 6 kitap / 83 chunk / 926 varlık / 868 ilişki / 857 kart (eşik 0,03) — bu turda **verisine dokunulmaz**, yalnız uyumluluk smoke'u |

**Kapanacak 10 kritik bulgu → iş paketi eşlemesi**

| # | Bulgu (kaynak) | Kapatan iş |
|---|---|---|
| B1 | `build_vector_index.py:93` `t[:500]` → metnin %77,4'ü arama/rerank/LLM/read'e görünmez (K1·K2·K3·K4·K5) | A2 (P0-1) |
| B2 | Vektör resume yalnız dosya varlığına bakıyor; md değişimi görülmüyor; `batch_extract` bayat hash silmiyor; kart kapısı yeniden dönüşen kitabı tetiklemiyor (K2·K4) | A2 + A4 + A5 |
| B3 | `read` "tam metin" diyor ama meta'dan 500 kar okuyor; sayfa metninin yalnız %23,0'ı görülebilir (K2) | A2 + A5 (`read` doğrudan cleaned md'den) |
| B4 | Yalnız 4 uzantı (`.pdf .txt .md .docx`); Excel/PPT/kod/repo/CSV/HTML/EPUB/IPYNB yok; intake alt klasör/repo sessizce yok sayılıyor (K1·K2·K3) | A1 (ofis) + A3 (kod/repo) + A5 (intake) |
| B5 | Secret redaksiyonu yok; makro/şifreli OLE/zip-bomb/harici formül kontrolü yok (K3·K5) | A4 (P0-4) + A5 (intake bağlar) |
| B6 | Native OCR kapısı bozuk OCR'ı geçiriyor (5 kitap); `marker_runner.done()` bayat/kısmi md'yi kabul ediyor; `_log_ok` ölü; `marker_dilimli` bağlı değil (K2·K4) | A4 |
| B7 | Grinder `kanit_sayfa`/`kart_sayfa` koşmuyor (edge_pages sessizce bayatlıyor), `stage_cards` md değişimini görmüyor (K4) | A5 |
| B8 | `read` 500-kar; `space_explore` yeni komutlar (table/slide/symbol/def/repo) yok; `search` camelCase bölmüyor; `books` 56/72 kitapta kırpılıyor (K1·K3·K5) | A5 + A1 (`space_ofis`) + A3 (`space_kod`) |
| B9 | `manifest` 69 PDF diyor (gerçek 87), kind/layers yok; `space_pack` v1 (K2·K5) | A5 (v2) |
| B10 | 18 yeni PDF convert bekliyor; yeni naval md hiçbir katmanda yok (K2·K4) | A5 Dalga C |

---

## 2. Kütüphane araştırması (web search + GitHub + PyPI, 22 Aralık 2026)

### 2.1 Ölçütler ve yöntem
Web araması (belge dönüştürme karşılaştırmaları 2026: markdownconverters.com, faun.dev, sobalabs.ai, incube.club, menuagentic.com; PyPI + GitHub), `img.shields.io` yıldız/lisans uçları, PyPI JSON (sürüm/lisans/bağımlılık/tarih) ve `pypistats.org` (son 30 gün indirme) sorgulandı; adaylar `uv pip install --dry-run` ile bu makinenin venv'ine (Python 3.11.18, Windows) çözüldü. Ölçüt: **çevrimdışı, izin verici lisans (MIT/BSD/Apache; GPL/AGPL'den kaçın), Aralık 2026 itibarıyla bakım, düşük bağımlılık, 4 GB RAM dostu streaming, stdlib yedeğiyle çalışabilme, Türkçe/Unicode**.

### 2.2 EKLENECEK kütüphaneler (kurulacak set — 7 üst düzey paket, 9 paket kurulum)

| Kütüphane | Sürüm (tarih) | Lisans | GitHub yıldızı | Yaygınlık | KOVAN'daki rolü |
|---|---|---|---|---|---|
| **openpyxl** | 3.1.5 (2024-06-28) | MIT | ölçülemedi¹ | PyPI ~397 M indirme/ay | xlsx/xlsm **B yolu**: iki geçişli formül + önbellek, tarih/sayı biçimi, birleşik hücre, gizli sayfa, adlandırılmış aralık, tablo/yorum; `read_only=True` streaming |
| **python-pptx** | 1.0.2 (2024-08-07) | MIT | 3,6 k | ~112 M indirme/ay | pptx **B yolu**: başlık/yer tutucu/madde düzeyi, tablo, görsel sayısı, **slayt notları** (`notes_slide`) |
| **python-docx** | 1.2.0 (2025-06-16) | MIT | 5,8 k | ~160 M indirme/ay | docx **B yolu**: paragraf/stil, üstbilgi/altbilgi, bölüm, tablo |
| **mammoth** | 1.13.1 (2026-12-05) | BSD-2-Clause | 1,1 k | ~21 M indirme/ay | docx → semantik HTML: dipnot/sonnot, yorum, izlenen değişiklik ayıklama (docx zengin yol) |
| **python-calamine** | 0.11.0 (2026-12-17) | MIT | 529 | 0 bağımlılık | hızlı xlsx/xls/ods okuyucu (Rust calamine çekirdeği; **0 bağımlılık**; `xls` eski formatı için tek yol) |
| **tree-sitter** + **tree-sitter-language-pack** | 0.27.0 (2026-11-23) + 2.2.0 (2026-12-12) | MIT | py-tree-sitter 1,5 k · pack 503² | 426 dil, tek bağımlılık | çok dilli sembol çıkarma **P1-1'de aktif**; bu turda kurulur, Python yolu `ast` (stdlib) |
| *(kurulu, kullanılacak)* | — | — | — | — | `beautifulsoup4 4.15.0`, `lxml 6.2.1`, `markdownify 1.2.4` (HTML→md), `defusedxml 0.7.1` (güvenli XML), `charset-normalizer 3.5.3` (cp1254/UTF-16 algılama), `pygments 2.21.0`, `pypdf 7.4.0` / `pdfplumber 0.11.10` / `pymupdf4llm 2.2` (PDF), `pyyaml 6.0.5` |

¹ openpyxl'in ana deposu GitHub'da değil (Heptapod); GitHub yıldızı güvenilir ölçülemedi — yerine PyPI indirme sayısı verildi (en yaygın xlsx kütüphanesi).
² `tree-sitter-language-pack` deposu 2026'da `xberg-io/tree-sitter-language-pack` adına taşındı (Goldziher'den); 426 dil, Rust çekirdeği, ~3 MB wheel.

**Kurulum komutu (Dalga 0, müdür — tek sefer; `--dry-run` kanıtı: 13 çözüm / 9 kurulum / 6 indirme, < 1 sn):**
```powershell
uv pip install --python D:/kovan/.venv/Scripts/python.exe openpyxl python-calamine python-pptx python-docx mammoth tree-sitter tree-sitter-language-pack
# Kurulacak: cobble 0.1.4, et-xmlfile 2.0.0, mammoth 1.13.1, openpyxl 3.1.5, python-calamine 0.11.0,
#             python-docx 1.2.0, python-pptx 1.0.2, tree-sitter 0.27.0, tree-sitter-language-pack 2.2.0
```
Kurulum sonrası 227 test tekrar koşulur (yeşil olmalı); başarısız olursa kurulum geri alınır (`uv pip uninstall ...`).

### 2.3 Değerlendirilen ama EKLENMEYECEK olanlar

| Aday | Yıldız / yaygınlık | Lisans | Karar ve gerekçe |
|---|---|---|---|
| **markitdown** 0.1.10 (204 k★, ~36,6 M indirme/ay) | çok yüksek | MIT | **Çekirdeğe girmez:** bu venv'de import çöküyor (`magika → onnxruntime 0xC0000005`), 39 bağımlılık, `\f` sayfa sonlarını kaybediyor, yapısal zenginlik düşük (formül/not/üstbilgi yok). İleride ayrı izole venv'de "varsa dene" yardımcısı olabilir |
| **docling** 2.159.1 (72 k★) | çok yüksek | MIT | **Alınmaz:** torch + GB'larca model indirmesi, GPU 12 GB'ı surya ile paylaşır; 2026 kıyaslarında hafif ayrıştırıcıya göre ~27× yavaş; marker zaten PDF/OCR motoru |
| **kreuzberg** 4.10.4 (9,7 k★) | yüksek | MIT | **Şimdilik alınmaz, opsiyonel yedek:** 97+ formatı tek Rust çekirdeğinde okuyor (30 MB wheel, 0 ek bağımlılık). Ancak formül/not/koordinat kontrolü bizde olmalı; egzotik formatlar (odt/rtf/doc) için 7. turda pilot edilebilir |
| **unstructured** 16 k★ | yüksek | Apache-2.0 | Ağır bağımlılık ağacı; hafiflik ilkesine aykırı |
| **MinerU** 86 k★ | çok yüksek | **AGPL-3.0** | Lisans riski + Çince odak |
| **ebooklib** 0.21 (1,8 k★) | orta | **AGPL-3.0** | Lisans; EPUB zaten `zipfile` + `defusedxml` + `lxml/bs4` ile 40 satırda okunur |
| **detect-secrets** 1.5.0 (4,7 k★) | yüksek | Apache-2.0 | `easygui/colorclass` gibi gereksiz bağımlılıklar getiriyor; kendi stdlib regex kataloğumuz (`gizlilik_tara.py`) yeterli — desen listesi fikir kaynağı olarak kullanılır |
| **gitleaks** 32 k★ / **trufflehog** 30 k★ | çok yüksek | MIT / **AGPL-3.0** | Go ikilileri; P0 için gerekmez. gitleaks ileride CI/opsiyonel dış araç olarak eklenebilir |
| **oletools** 0.60.2 (3,5 k★) | yüksek | BSD | Eski OLE (doc/xls) makro analizi; OOXML'de `vbaProject.bin` kontrolü + OLE başlığı reddi P0 için yeterli (legacy OLE desteği gelirse düşünülür) |
| **nbformat** 5.11.1 (319★, BSD-3) | Jupyter standardı | BSD-3 | Gerekmez: ipynb düz JSON'dur, stdlib `json` yeter |
| **trafilatura** 2.4.0 (7,4 k★) | yüksek | Apache-2.0 | 42 bağımlılık; kurulu `bs4 + lxml + markdownify` yeter |
| **bm25s** 1.9 k★ (25 bağımlılık) · **sqlite-vec** 8,3 k★ · **faiss** 42 k★ · **hnswlib** 5,4 k★ | yüksek | MIT/Apache | Bu turda gerekmez: 23,6k chunk'ta numpy brute-force 3,5 ms; tam metin BM25 yavaşlarsa ölçülüp P1/P2'de (150–200k eşiği, `docs/olcek_notu.md`) seçilecek. LanceDB zaten kurulu (0.24.3) |
| **PaddleOCR** 95 k★ · **RapidOCR** 8,9 k★ · **olmOCR** 20 k★ | çok yüksek | Apache-2.0 | OCR motoru **marker 41 k★ + surya 22 k★** (kurulu, GPU'da çalışıyor); yenisi gerekmez |
| **PyMuPDF 2.3** (11 k★) | yüksek | **AGPL-3.0** | Zaten kurulu (marker bağımlılığı); yeni kullanım eklenmez; PDF metin işleri `pypdf`/`pdfplumber` (MIT/BSD) ile yapılır |
| **LightRAG** 1.5.8 (41 k★) | çok yüksek | MIT | Kurulu ve fallback motoru; değişiklik yok |

**Sonuç:** Çekirdek dönüştürücüler %100 stdlib + kurulu 6 yardımcı ile yazılır (A yolu); yukarıdaki 7 paket yalnız "varsa daha zengin" B yolunu açar (`try/except ImportError`). Yeni ağır bağımlılık, model indirmesi veya GPL/AGPL sınıfı eklenmez.

---

## 3. Mimari kararlar ve arayüz sözleşmeleri (Dalga A başlamadan DONAR)

> Bu bölümdeki adlar/biçimler U1–U4'ün aynı anda çakışmadan kod yazmasını sağlar. Değişiklik gerekiyorsa ajan müdüre **entegrasyon notu** yazar, ortak dosyaya dokunmaz.

### 3.1 `cleaned/<slug>/_meta.json` (tür başına)
```json
{"kind":"xlsx","redacted":0,"sheets":[{"no":1,"name":"Özet","pages":[1,2],"range":"A1:D12","rows":12,"cols":4,"formulas":2,"hidden":false}]}
{"kind":"pptx","redacted":0,"slides":[{"no":1,"title":"Giriş","pages":[5],"bullets":4,"has_notes":true,"notes_chars":312,"images":1,"tables":0}]}
{"kind":"csv","rows":1000,"cols":5,"encoding":"cp1254"}
{"kind":"py","symbols":12,"lines":320,"lang":"py"}
{"kind":"repo","files":49,"langs":{"py":49},"loc":14801,"symbols":759}
{"kind":"epub","chapters":3}  {"kind":"ipynb","cells":12}  {"kind":"html"}
```
PDF/MD kitaplarında `_meta.json` yoktur; **yoksa tür "book" (pdf) sayılır** (geriye uyum). `redacted` = o eserde değiştirilen bulgu sayısı.

### 3.2 cleaned md biçimi — "her blok ≤ 2400 kar, her blok ayrı `<!-- s.N -->`"
- Tüm yeni türler mevcut **`<!-- s.N -->`** işaretini kullanır; **N her blok için tekil ve artan** (1,2,3…). Bir ajanın/kaynağın (sayfa, slayt, sembol) birden çok bloğu varsa parçalar `_meta.json` / `symbols.jsonl` içinde `pages: [..]` ile o kaynağa bağlanır.
- **Neden tekil N:** `chunk_book`'un mevcut mantığı (sayfa gruplama, `p0..p1`) ve 72 kitabın 23.616 chunk'ı **değişmeden** kalır; aynı `s.N` tekrarı `p1 = no-1` gibi bozuk aralıklar üretirdi.
- **xlsx:** `<!-- s.1 -->` + `## Sayfa 1: Özet` + pipe tablo (`| satır | A | B | …`), formüller `=A2*B2 (önbellek: 12)`; önbellek yoksa `(önbellek yok)`; >2400 kar sayfa satır sınırından bölünür → `s.1, s.2…` `sheets[0].pages=[1,2]`.
- **pptx:** `<!-- s.5 -->` + `## Slayt 1: <başlık>` + maddeler + `**Notlar:** …`; uzun slayt parçalı.
- **csv/tsv:** 500 satırlık bloklar `s.1, s.2…` (başlık satırı her blokta tekrar).
- **html:** `bs4` + `markdownify`; `<script>/<style>/<on*>` atılır; tek veya çok blok.
- **epub:** spine sırası bölümler `s.N`, `# <bölüm başlığı>`.
- **ipynb:** her hücre/blok `s.N`; markdown + kod çiti + kısa çıktı özeti.
- **py:** `s.1` modül özeti (`# <modül>` + docstring + import + sabitler); sonra her fonksiyon/sınıf/metot:
  ```
  <!-- s.2 -->
  ## def slugify (L47-L53)
  <imza>
  <docstring>
  ```python
  <gövde>
  ```
  ```
  Dekoratörler imzaya dahil; iç içe fonksiyonlar üst sembolün gövdesinde kalır; >2400 kar sembol `s.2`, `s.3` diye bölünür (aynı `name`, `symbols.jsonl`'de iki satır).
- **repo:** dosya başlıkları `## <yol>`; kod dosyaları sembol sembol `s.N` (küresel artan); metin/yapılandırma dosyaları (README.md, json/yaml/toml/ini) `## <yol>` + içerik (stub: ilk 2400 kar blokları); ikili dosyalar atlanır.

### 3.3 Chunk meta v2 + tazelik damgası (`index/vector/`)
- `<slug>.meta.jsonl` ve `_all.meta.jsonl` satırı: `{"book","p0","p1","text": <TAM METİN>,"kind","loc","symbol"?,"symbol_type"?,"lang"?}` — eski okuyucular `.get()` ile uyumlu.
  - `kind`: `"book"` (pdf/md/txt/docx) | `"xlsx"|"pptx"|"csv"|"html"|"epub"|"ipynb"|"py"|"repo"` | `"docx"`. `_meta.json`'dan; yoksa `"book"`.
  - `loc`: `"s.174"` | `"s.174-176"` (aralık) | `"L199-L293"` | `"Formuller!A1:D10"` | `"slayt 4"`. Sayfa eşlemesi yoksa `null`.
  - `symbol`/`symbol_type`/`lang`: kod chunk'ında (`symbols.jsonl` eşlemesi; `p0==p1` ise o sembol, değilse `symbol: null`).
- **Tazelik:** her kitap için `index/vector/<slug>.stamp.json`: `{"md_sha1":"…","md_mtime":1234.5,"chunks":N,"model":"bge-m3","seq":512,"built_at":"ISO"}`. `build_vector_index`: npy+meta var **ve** stamp.md_sha1 == md sha1 → atla; stamp yok/eski → `md mtime > npy/ meta mtime` ise yeniden göm; değilse meta'yı yeniden yaz (gömme yok). Yazımlar `tmp + os.replace` ile atomik; npy satır sayısı ≠ meta satır sayısı durumu **hata olarak raporlanır ve o kitap `_all`'a alınmaz** (eski yanlış hizalama dalı kaldırılır).
- **Dedupe:** `_all` tekilleştirmesi `sha1(tam metin)` ile; `_all` satır sayısı = Σ per-kitap chunk − tam-metin kopyaları (tam metinle kopya sayısı 12'den farklı çıkabilir; raporda gösterilir).
- `MAX_CHARS = 2400` sabiti kalır (sayfa-affı buna dayalı); chunking dokümanı "2400 kar, sayfa-sınırlı, overlap 0, sayfa >2400 ise ≤2400 parça" diye düzeltilir.

### 3.4 Yeni indeks dosyaları (hepsi `index/` altında, stdlib okunur)
| Dosya | Şema |
|---|---|
| `index/symbols.tsv` | başlık: `book\tpath\tname\ttype\tcontainer\tline_start\tline_end\tsig\tdoc90\tno` |
| `index/tables/tables.jsonl` | `{table_id, book, kind, sheet, pages:[..], range, headers[], n_rows, n_cols, formulas, md_offset}` |
| `index/slides.jsonl` | `{book, slide_no, pages:[..], title, bullets, notes_chars, images, tables}` |
| `index/repos/<slug>.json` | repo haritası (makine): langs, loc, n_files, entry_points, top_symbols, hot_files, imports |
| `index/repo_map.md` | aynı bilginin agent-okunur özeti (≤ 6 KB) |
| `index/files.tsv` | `path\tlang\tloc\tsha256\tkind\tconverted` (repo dosya envanteri) |

### 3.5 Modül sözleşmeleri (yazar → çağıran)
- **U1 `scripts/ofis_donustur.py`**
  - `DESTEKLENEN = (".xlsx",".xlsm",".pptx",".csv",".tsv",".html",".htm",".epub",".ipynb")`
  - `donustur_eser(src: Path, slug: str) -> {"md": str, "meta": dict, "tables": list[dict], "slides": list[dict]}` (saf; diske yazmaz; `gizlilik_tara.redakte` varsa çağırır, yoksa ham metin döndürür)
  - `intake_dogrula(path: Path) -> (bool, str)` — tür imzası/bozukluk/şifreli/makro/zip-bomb ön kontrolü (gizlilik_tara yardımcıları varsa onları kullanır)
  - `isle(space, redo=False, sessiz=False) -> dict` — `sources/raw` ofis dosyalarını `cleaned/<slug>/<slug>.md` + `_meta.json`'a çevirir; `index/tables/tables.jsonl` + `index/slides.jsonl`'i **kitap bazlı değiştirir** (aynı `book` satırları çıkar + yenileri; atomik); log `outputs/logs/ofis_donustur.csv`; CSV şeması `file,slug,kind,status,note,at`.
  - `metin_donustur.py`: `isle()` ofis uzantılarını `ofis_donustur`'a devreder; `oku_metin` kodlama algılama (BOM/UTF-16/`charset-normalizer`) + ikili dosya reddi (`\x00`); docx zengin yolu (mammoth/python-docx varsa); `intake_dogrula(path)` metin/docx için.
- **U3 `scripts/kod_donustur.py` / `repo_donustur.py` / `sembol_indeksi.py` / `space_kod.py`**
  - `kod_donustur.sembol_cikar(src: Path) -> list[dict]` (`no,name,type,container,line_start,line_end,signature,doc_chars,doc`)
  - `kod_donustur.donustur_eser(src, slug) -> {"md","meta","symbols"}`; `isle(space, redo=False, sessiz=False) -> dict`
  - `repo_donustur.isle(space, repo_dir: Path, slug: str|None=None, repo_args=None) -> dict`; CLI `--repo <klasor> [--ad <slug>] [--max-dosya-mb 5] [--max-dosya 5000]`
  - `sembol_indeksi.yaz(space) -> int` — `cleaned/*/symbols.jsonl` → `index/symbols.tsv` (atomik)
  - `space_kod.cmd_symbol(space, ad, limit=10) -> str`; `space_kod.cmd_repo(space, ad, tree=False, symbols=None, hot=False, file=None) -> str` (stdlib; çıktı metni; hata `hata: …`)
- **U4 `scripts/gizlilik_tara.py`**
  - `redakte(metin: str) -> {"metin": str, "bulgular": [{"tur","adet","satir"}], "toplam": int}`
  - `dosya_adi_reddi(path: Path) -> (bool, str)` — `.env`, `.env.*`, `id_rsa`, `id_ed25519`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `credentials*.json`, `service_account*.json`, `*.kdbx`
  - `dosya_denetle(path: Path) -> {"karar":"kabul"|"red","neden":str,"uyarilar":[...]}` — zip-bomb (açılmış toplam > 200 MB veya oran > 100× veya > 20.000 üye), `vbaProject.bin` → red "makro", OLE başlığı `D0 CF 11 E0` → red "şifreli/eski OLE", harici formül (`WEBSERVICE(`, `DDE`, `CALL(`, `EXEC(`) → uyarı + nötrleştirme notu
  - `rapor_yaz(space, kayitlar)` → `outputs/logs/gizlilik_raporu.csv` (`file,slug,tur,satir,adet,at` — **değer sütunu yok**)
  - CLI: `python scripts/gizlilik_tara.py <space> --tara <dosya> | --kuru-kosu`
- **U2 `scripts/meta_onar.py`**: `isle(space, kuru_kosu=False) -> dict`; CLI `[space] [--kuru-kosu]`; rapor `outputs/logs/meta_onar_<YYYYmmdd_HHMMSS>.json`; yedek `index/vector/_meta_bak_<ts>/`.
- **U5 `scripts/space_ofis.py`/`space_kod.py` çağrıları `space_explore.py` içinden lazy import ile yapılır**; modüller `fold/cut/finish`'i kopyalamaz, `space_explore`'dan import etmez (bağımsız küçük yardımcılarla) — sözleşme: çıktı `str`, hata `hata: ...` ile başlar.

### 3.6 Grinder akışı (U5 hub — tek yazar)
- `SUPPORTED_EXTS = (".pdf",".txt",".md",".docx",".xlsx",".xlsm",".pptx",".csv",".tsv",".html",".htm",".epub",".ipynb",".py")`; `inbox/<klasör>` → repo adayı (`sources/repos/<slug>/`'e taşınır; repo modunda alt klasörler taranır).
- **intake ön kontrolleri:** `gizlilik_tara.dosya_adi_reddi` → `rejected/gizli/`; `dosya_denetle` (ofis/epub) → `rejected/on_kontrol/`; `ofis_donustur.intake_dogrula` / `metin_donustur.intake_dogrula`; `.py` → UTF-8 + `ast.parse`; boş/ikili dosyalar red.
- **convert:** `marker_runner.py` → `metin_donustur.py` → `kod_donustur.py` → `repo_donustur.py` (var olan dosyalar; biri hata verse diğerleri koşar; sonuç tek `convert` kaydında birleşir).
- **norm:** `graf_norm.py` + `kanit_sayfa.py` ardışık.
- **cards:** `build_fact_cards.py` + `kart_sayfa.py` ardışık; tetik: yeni kitap **veya** `state["cards"]["hashes"]` (slug→md_sha1) farkı (yeniden dönüştürülen kitap).
- **graph:** `batch_extract.py` (U4'ün state budama/temizleme davranışıyla), ardından norm.
- LLM grafı yalnız `kind=="book"` chunk'larına uygulanır (ofis/kod chunk'ları graf dışı; `kind` meta'dan okunur).
- `space_explore.py` rolleri: `read` **önce `cleaned/<slug>/<slug>.md`'den `<!-- s.N -->` bloğunu** döndürür (tam metin; bütçe `--max-tokens`; md yoksa eski meta yolu); `table|slide|symbol|def|repo` komutları; `search --kind`; camelCase/snake_case tokenizer (kitap sonuçları regresyona karşı test edilir); `books` tür sütunu; `overview` v2.

### 3.7 `manifest.json` v2 (U5)
`format_version: "kovan-space/2"` (v1 alanları korunur, ekler uyumlu):
`counts.{books, chunks, entities, relations, cards, symbols, tables, slides, repos, code_files, code_lines}`, `kinds.{book: 72, xlsx: …, py: …}`, `layers.{metin, vector, graph, cards, symbols, tables, slides, repo_map, package}`, `books[].{slug, kind, chunks, pages|slides|sheets|symbols, md_bytes, has_raw, has_raw_pdf}`, `notes` (tam metin, naval, v2). `space_map.json` layers + komutlar + kinds; `templates/SPACE_GUIDE.template.md` yeni komut/atıf satırları (`[K: kitap, s.Formuller!C2]`, `[K: repo/scripts/x.py, L199-L293]`, `[K: sunum, slayt 4]`).

### 3.8 Değişmez kurallar
1. `space_explore.py`, `space_ofis.py`, `space_kod.py`, `sembol_indeksi.py`, `gizlilik_tara.py` **yalnız stdlib** (opsiyonel zengin kütüphaneler yalnız dönüştürücülerde, `try/except ImportError` ile).
2. Streaming/RAM: `openpyxl read_only`, `ET.iterparse`/üye-başına okuma, dosya-başına `ast`, zip üye boyutu sınırı; 4 GB bütçesi (`KOVAN_RAM_LIMIT_GB`).
3. Gizli değerler `cleaned/`, `index/`, `cards`, `outputs/logs` ve LLM prompt'una yazılmaz; rapor CSV'sinde değer yok. `sources/raw` ham kalır (README uyarısı).
4. Testler GPU/LLM/ağ kullanmaz; sentetik dosyalar `tempfile` altında üretilir; sahte anahtarlar test kodunda **parça birleştirilerek** oluşturulur (repo taramasını tetiklememek için).
5. Gerçek space'e (`D:\kovan\spaces\…`) Dalga C'ye kadar **yazılmaz**; Dalga A/B yalnız `runtime` kodu + `Temp\ivmex\k6_<ajan>` kullanır. Veri dosyaları git'e girmez.
6. Ajanlar `git commit/push` yapmaz (müdür yapar); kendi dosya sahipliği dışına yazmaz; ortak dosya değişikliği gerekirse raporun "entegrasyon notu" bölümüne yazar.
7. Dil: doküman/çıktı Türkçe, mevcut docstring/kod stiliyle uyumlu; UTF-8.

---

## 4. 5 ajan — iş paketleri

**Ortak bağlam (her ajana aynen verilir):** Depo `C:\Users\108097\Desktop\KOVAN_2.0TEST\knowledge_space\runtime` (HEAD `ee65a65`, çalışma ağacı temiz). Python `D:/kovan/.venv/Scripts/python.exe` (3.11.18); test `& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests` (bugün 227 OK, ~35–45 s; GPU/LLM yok). PowerShell: `$env:PYTHONIOENCODING='utf-8'`. Geçici dizin `C:\Users\108097\AppData\Local\Temp\ivmex\k6_<ajan>\`. `.env` okuma/yazma yasak. `docs/kapasite_1..5_*.md` ve §3 sözleşmeleri bağlayıcı. Yeni dosya/docstring'ler Türkçe. Testler iki modda: kütüphaneler varken (B) ve `sys.modules`'tan bloklanmışken (A) aynı sonucu vermeli (opsiyonel zenginleştirme farkları belgelenir).

### Ajan 1 (U1) — "Ofis ve Format Ajanı" (K1 · P0-2)
- **Yazar (sahip):** `scripts/ofis_donustur.py` (yeni), `scripts/space_ofis.py` (yeni), `scripts/metin_donustur.py`, `tests/test_ofis.py` (yeni), `tests/test_metin.py` (ekleme), `docs/ofis_donustur.md` (yeni).
- **Bağımlılık:** yok (Dalga A'da başlar). `gizlilik_tara` yokken redaksiyon adımı no-op'tur (import `try/except`).
- **İşler:**
  1. **A yolu (stdlib, 0 paket):** xlsx (`zipfile`+`ET`: `xl/workbook.xml` sayfa adları+sıra+r:id, `xl/_rels/workbook.xml.rels`, `styles.xml` tarih/sayı ayarı best-effort, `sharedStrings.xml`, `sheetN.xml` hücre `r`, `t` (`s/inlineStr/str/b/n/e`), `f` formül + `v` önbellek, `mergeCells` → "A1:C1 = …" notu, gizli sayfa `state="hidden"`), pptx (`ppt/presentation.xml` + rels sıra, `slideN.xml` `<a:t>` paragrafları, `notesSlideN.xml` notlar, tablo satırları), csv/tsv (`csv` + ayırıcı algılama `, ; \t` + `charset-normalizer`/BOM UTF-16 → UTF-8/cp1254), html (`bs4` + `markdownify`; script/style/on* at), epub (`zipfile` + `defusedxml`/`lxml` + `container.xml` → OPF spine → bölüm XHTML → bs4), ipynb (`json`: markdown + kod + kısa çıktı özeti).
  2. **B yolu (kurulu 7 paket):** openpyxl `read_only=True` iki geçiş (formül + önbellek), merge/tarih/gizli sayfa/adlandırılmış aralık/tablo/yorum; python-pptx not/tablo/görsel sayısı; python-calamine hızlı yol + `.xls`/`.ods` (opsiyonel); mammoth + python-docx docx zenginleştirme (dipnot/üstbilgi); kütüphane yoksa A'ya düş.
  3. **`metin_donustur.py`:** `DESTEKLENEN` genişlet; `isle()` ofis uzantılarını `ofis_donustur`'a devret; `oku_metin` kodlama + ikili reddi; `_meta.json` yazımı (`kind`, `redacted`); `intake_dogrula` (txt/md/docx); `index/tables/tables.jsonl` + `index/slides.jsonl` kitap bazlı atomik güncelleme.
  4. **`space_ofis.py`:** `cmd_table(space, book, sheet, range_=None, formula=False)` — `_meta.json` sheet adı→sayfa no/pages; cleaned md'den kesit; `--range A1:D10` hücre hücre; `--formula` yalnız formül satırları; `cmd_slide(space, book, no)` — başlık + maddeler + notlar + görsel/tablo sayısı; token verimli; hata `hata: …`.
  5. **Testler:** sentetik xlsx (3 sayfa, formül+önbellek `=A2*B2 → 12`, `=SUM(C2:C3) → 42`, merge, tarih, "Özet"/"Formüller" Türkçe adlar), pptx (10 slayt, 2 not, 1 tablo, 1 görsel), cp1254 `;` csv, script'li html, 3 bölümlü epub, 2 hücreli ipynb; bozuk/şifreli/makrolu/zip-bomb red; A/B mod; `space_ofis` çıktı testleri; mevcut `test_metin` kırılmaz.
- **Bitti sayılma:** `python -m unittest discover -s tests -p "test_ofis.py"` + `-p "test_metin.py"` + tam `discover` yeşil; sentetik temp space'te `metin_donustur.isle(tmp)` → cleaned md'ler + `_meta.json` + `tables.jsonl`/`slides.jsonl` doğru; `docs/ofis_donustur.md` yazılmış (A/B yolları, sınırlar, örnek çıktılar, entegrasyon notları).
- **Efor:** M–L (1,5–2 gün). **Risk:** büyük xlsx'te RAM (read_only + satır streaming), tarih biçim kodları, cp1254, `s.N`↔sheet eşlemesi.

### Ajan 2 (U2) — "Temsil Derinliği ve Tazelik Ajanı" (K2·K4 · P0-1)
- **Yazar:** `scripts/build_vector_index.py`, `scripts/meta_onar.py` (yeni), `scripts/ask_kovan.py`, `tests/test_vektor_meta.py` (yeni), `tests/test_meta_onar.py` (yeni), `docs/temsil_derinligi_uygulama.md` (yeni).
- **İşler:**
  1. `build_vector_index.py`: `"text": t` (tam); dedupe `sha1(t)`; `chunk_book` **72 kitap için birebir aynı sonucu vermeli** (23.616 chunk; sayfa >2400 kar davranışı korunur, yalnız docstring/rapor düzeltilir); `<slug>.stamp.json` tazelik; `kind/loc/symbol/symbol_type/lang` meta alanları (`cleaned/<slug>/_meta.json` ve `symbols.jsonl` varsa); atomik yazım; satır uyumsuzluğunda kitabı atla + hata raporla (hizalama kaymaz); `--yenile <slug>` (isteğe bağlı); gömme öneki kod için `f"{slug} | {symbol} | {t}"` (sembol varsa).
  2. `meta_onar.py`: gerçek space'te **yeniden gömme yapmadan** meta onarımı: `chunk_book(md)` ile parçalar; `E.shape[0] == len(chunks)` ise `<slug>.meta.jsonl` tam metinle + tazelik damgasıyla yeniden yaz (yedek: `index/vector/_meta_bak_<ts>/`); eşit değilse dokunma, "yeniden-gömme-gerekli" raporla; `_all.meta.jsonl` + `_all.npy` aynı tam-metin dedupe maskesiyle yeniden kur (satır sırası korunur); `--kuru-kosu`; JSON rapor (`outputs/logs/meta_onar_<ts>.json`: kitap sayısı, satır sayıları, kopya sayısı, medyan metin uzunluğu, 500'de kesik oranı, süre).
  3. `ask_kovan.py`: prompt bütçesi — chunk başına en çok ~1800 kar (baş 1200 + son 500 ortadan kırpma; kısa chunk tam), toplam bağlam ~4000 token / sert tavan 8000 token (≈ kar/4 + kartlar); kaynak/atıf biçimi korunur; `_prompt_kur` test edilebilir saf fonksiyona ayrılır.
  4. Testler: tam metin meta (500'de kesik yok), stamp tazelik (md değişince yeniden gömme kararı), dedupe, `meta_onar` idempotent + satır sayıları + npy değişmezliği (sentetik 2 kitaplı temp space, sahte npy), prompt bütçesi.
- **Bitti sayılma:** yeni testler + tam `discover` yeşil; gerçek cleaned üzerinde **salt okunur** doğrulama: 72 kitap `chunk_book` toplamı 23.616 (yazma yok); `meta_onar` gerçek space'te çalıştırılmaz (Dalga C'de müdür/U2 çalıştırır); `docs/temsil_derinligi_uygulama.md` (değişen semantik, meta boyut beklentisi ~13→~55 MB, geri alma).
- **Efor:** M (0,5–1 gün). **Risk:** `_all` dedupe maskesinin değişmesi (12 kopya → tam metinle farklı sayı; raporda belgelenir), reranker skor kayması → eşik yeniden kalibrasyonu (Dalga C).

### Ajan 3 (U3) — "Kod ve Repo Ajanı" (K3 · P0-3 + hafif repo)
- **Yazar:** `scripts/kod_donustur.py`, `scripts/repo_donustur.py`, `scripts/sembol_indeksi.py`, `scripts/space_kod.py` (hepsi yeni), `tests/test_kod.py` (yeni), `tests/test_repo.py` (yeni), `docs/kod_donustur.md` (yeni).
- **İşler:**
  1. `kod_donustur.py`: Python `ast` (+`tokenize`, dekoratör; docstring; async; sınıf/metot; iç içe fonksiyon üst gövdede); `sembol_cikar`, `donustur_eser`, `isle`; `cleaned/<slug>/<slug>.md` (§3.2 py biçimi), `_meta.json` (`kind:"py"`, symbols, lines), `symbols.jsonl` (`no,name,type,container,line_start,line_end,signature,doc_chars,doc`), `outputs/logs/kod_donustur.csv` (`file,slug,status,note,at`); `SyntaxError`/bozuk dosya → log + atla (koşu ölmez); >2400 kar sembol parçalı (`s.N`, `s.N+1`); `gizlilik_tara.redakte` hook'u (try/except).
  2. `repo_donustur.py`: `--repo <klasor> [--ad <slug>] [--max-dosya-mb 5] [--max-dosya 5000]`; git varsa `git ls-files -z`, yoksa `os.walk` + basit `.gitignore`; `venv/ .venv/ node_modules/ __pycache__/ .git/ build/ dist/` atla; ikili atla (NUL / uzantı listesi); `sources/repos/<slug>/` kopyası (veya zaten oradaysa yerinde); kod dosyaları sembol sembol, metin/config dosyaları `## <yol>` + içerik; `cleaned/<slug>/<slug>.md` + `symbols.jsonl` (`path` alanlı) + `_meta.json` (`kind:"repo"`, files, langs, loc, symbols); `index/repos/<slug>.json`, `index/repo_map.md` (≤6 KB; diller, LOC, giriş noktaları, en çok sembollü 20 dosya, git'ten sıcak dosyalar, import özeti), `index/files.tsv`; `sembol_indeksi.yaz(space)` çağrısı.
  3. `sembol_indeksi.py`: `cleaned/*/symbols.jsonl` → `index/symbols.tsv` (§3.4 başlık; atomik; fold'lu sıralama).
  4. `space_kod.py`: `cmd_symbol(space, ad, limit=10)` — fold + substring; tam ad eşleşmeleri önce; satır: `kitap: yol Lx-Ly · def ad · doc90` + `oku: read kitap no`; `cmd_repo(space, ad, tree, symbols, hot, file)` — `repo_map.md`/`repos/<slug>.json`/`files.tsv` kesitleri; stdlib; `hata: …`.
  5. Testler: dekoratörlü/async/sınıf/metot/iç içe/uzun/Unicode semboller, SyntaxError, boş dosya; `sembol_indeksi`; `space_kod`; git'siz klasör + küçük git repo (git varsa); `runtime/scripts` salt okunur smoke: 49 `.py` → sembol sayısı raporlanır (K5 ölçümü: 759 sembol ≈ 808 chunk; kabul: ≥ 700 sembol, 0 hata).
- **Bitti sayılma:** `test_kod.py`, `test_repo.py`, tam `discover` yeşil; runtime smoke raporu; `docs/kod_donustur.md`.
- **Efor:** M–L (1,5–2 gün). **Risk:** çok büyük dosya/tek sembol (300+ satır) parçalama; `ast` yalnız Python (tree-sitter P1'e); repo kopya disk maliyeti.

### Ajan 4 (U4) — "Güvenlik, Risk ve Bütünlük Ajanı" (K4 · P0-4 + bütünlük)
- **Yazar:** `scripts/gizlilik_tara.py` (yeni), `scripts/marker_runner.py`, `scripts/batch_extract.py`, `tests/test_gizlilik.py` (yeni), `tests/test_marker_dilimli.py` (ekleme), `tests/test_batch_extract.py` (ekleme), `docs/gizlilik_tara.md` (yeni), `docs/butunluk_duzeltmeleri.md` (yeni).
- **İşler:**
  1. `gizlilik_tara.py` (§3.5 sözleşmesi): desen kataloğu — PRIVATE_KEY bloğu, AWS `AKIA[0-9A-Z]{16}`, OpenAI `sk-…` / `sk-proj-…`, GitHub `ghp_/gho_/ghu_/ghs_/github_pat_`, Slack `xox[baprs]-…`, Google `AIza…`, JWT `eyJ…`, atama (`password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|şifre|parola|anahtar` + `[:=]` + değer ≥6), URL kredensı `://user:pass@`; yalnız **değer** `[REDACTED:<TUR>]`; istisnalar (`example/changeme/xxx/placeholder`, saf hex hash, `os.environ` vb.); Türkçe `fold`; `--pii` opsiyonel (IBAN/TCKN). `dosya_adi_reddi`, `dosya_denetle` (zip-bomb/makro/OLE/harici formül; `docProps`? hayır), `rapor_yaz` (değer yok), CLI.
  2. `marker_runner.py`: `done(pdf)` tazelik (`md mtime >= pdf mtime`, md>0; kısmi/stale md kabul edilmez); `_log_ok` hatası düzelt (CSV şema uyumu; ölü kod kaldır/yeniden yaz); **native kalite kapısı** `native_kalite(pdf) -> (uygun, skor, neden)`: kar/sayfa ≥600 **ve** bozuk-OCR göstergeleri eşik altı (ör. ≥22 harfli sözcük oranı, sözlük-dışı/rastgele büyük-küçük harf oranı — K2'nin 5 kitabı bozuk, 58 native kitap temiz olacak şekilde eşik; sentetik örneklerle test); uygun değilse OCR yoluna; büyük taranmış PDF'te RAM yetersizse `marker_dilimli.py` alt süreci (`--dilim 25`, `VLLM_GPU_MEMORY_UTILIZATION=0.60`, `SURYA_INFERENCE_PARALLEL=8`; `--kuru-kosu` ile komut doğrulaması; RAM yetersizliğinde rc=0 "OK" **değil** anlamlı hata/atlandı durumu).
  3. `batch_extract.py`: state budama (mevcut chunk hash'leri dışındaki anahtarları sil; `state.json` "stale" raporu); `--kitap <slug> --temizle`: `graph_entities.jsonl`/`graph_edges.jsonl` içinde `"file": slug` satırlarını zaman damgalı yedek alıp atomik yeniden yazma + o kitabın state hash'lerini silme; varsayılan davranış değişmez; testler temp space'te.
  4. Testler: sentetik fake anahtarlar (parça birleştirilerek), `.env` reddi, rapor CSV'de değer yok, makro/şifreli/zip-bomb reddi, `--kuru-kosu` 0 yazma; gate testleri; batch state budama/temizleme; mevcut `test_grinder/test_marker_ram/test_batch_extract` kırılmaz.
- **Bitti sayılma:** ilgili test dosyaları + tam `discover` yeşil; `docs/gizlilik_tara.md` + `docs/butunluk_duzeltmeleri.md` (gate eşiği, 5 bozuk kitap listesi, entegrasyon notları).
- **Efor:** M–L (1–1,5 gün). **Risk:** false positive (hash/örnek) → istisna listesi + `--kuru-kosu`; gate eşiği yanlış kitapları eler (rapor + insan kontrolü); testte gerçekçi anahtar şekli → parça birleştirme.

### Ajan 5 (U5) — "Entegrasyon, Paket v2 ve Veri Hattı Ajanı" (K5 · P0-1/P0-2/P0-3/P0-4 bağlama + 5. tur kapanışı)
- **Yazar (hub dosyaların TEK sahibi):** `scripts/kovan_grind.py`, `scripts/space_explore.py`, `scripts/space_pack.py`, `templates/SPACE_GUIDE.template.md`, `tests/test_entegrasyon.py` (yeni), `tests/test_grinder.py` (ekleme), `tests/test_fixes.py`/`tests/test_ret_kalite.py` (gerekli eklemeler), `docs/kapasite_uygulama_kaydi.md` (yeni), `README.md`, `docs/gece_raporu.md`, `docs/sistem_denetimi_2026-12-21.md`, `docs/korpus_ogutme_3_2026-12-22.md`, `docs/space_paketi.md`, `docs/ikinci_petek_eval.md`, `docs/grinder.md` (sayı/not güncellemeleri), `docs/olcek_notu.md` (meta boyutu notu).
- **İş sırası ve bağımlılık:**
  - **5a (bağımsız, hemen):** `space_pack.py` v2 (§3.7) + `space_map.json` + `templates/SPACE_GUIDE.template.md` yeni komutlar + testler (v1 manifest uyumluluğu; eksik dosyalar 0; kind algılama `_meta.json` → yoksa book/pdf).
  - **5b (bağlı: U1–U4 modülleri):** `kovan_grind.py` akışı (§3.6), `space_explore.py` (read cleaned md'den; `table/slide/symbol/def/repo` dispatch; `--kind`; camelCase tokenizer; books tür; overview v2), entegrasyon testleri (temp space'te uçtan uca: xlsx/pptx/py/repo/txt → convert→chunk→pack→komutlar; LLM/GPU yok). Modüller gelmedikçe `try/except ImportError` ile iskelet; modüller gelince admin.
  - **5c (Dalga C — veri hattı, tüm testler yeşilken; müdür gözetiminde):**
    1. Yedekler: `meta_onar` kendi yedeğini alır; graf temizliği öncesi `outputs/logs/_graf_bak_<ts>/` kopyası.
    2. `meta_onar.py` → 72 kitap tam metin meta + `_all` (yeniden gömme yok; npy satırları sabit). Rapor değerleri kaydedilir (medyan metin, 500'de kesik oranı).
    3. 18 PDF convert: `kovan_grind --space D:\kovan\spaces\aero-control --once --stages convert,status` (KOVAN_SPACE env) → cleaned 90 eser; `marker_runner` tazeleme.
    4. Naval: eski `index/vector/aerodynamics-for-naval-aviators.{npy,meta.jsonl}` + stamp dosyası `_bak_naval_<ts>/`'e taşınır (silme yok) → `build_vector_index.py` naval yeni md'yi (420 s., ~362 chunk) gömçer; 18 PDF de aynı koşuda eklenir.
    5. Graf temizlik: `batch_extract.py --kitap aerodynamics-for-naval-aviators --temizle` (eski 222 varlık/125 ilişki gider, state budanır); `batch_extract.py --batch-size 5 --workers 6` (rc=2 ise kalanlar `--batch-size 1 --workers 1` ile retry; todo=0).
    6. `graf_norm.py` → `kanit_sayfa.py spaces/aero-control` → `build_fact_cards.py` (tam, ~14 dk) → `kart_sayfa.py spaces/aero-control` → `space_pack.py spaces/aero-control`.
    7. Doğrulama: `_all` sayısı = Σ kitap chunk − tam-metin kopya; manifest v2 counts; `edge_pages`/`cards.pages` satır sayıları güncel; `space_explore` örnek komutlar (read naval s.395, read flight-dynamics 174 tam, books tür, overview).
    8. Yeniden kalibrasyon: `esik_kalibrasyon.py` (aero-control, tam metin + yeni kitaplar) → yeni `önerilen_esik` `outputs/logs/esik_kalibrasyon.json`'a yazılır; değer gerekçesi raporlanır.
    9. 30 soru eval: `KOVAN_SPACE=D:\kovan\spaces\aero-control … hybrid_ask.py --eval` (shim 8787 ayakta) → hedef 30/30 (kabul ≥29/30), 0 RED, 0 hata; `faz1_kabul_30.md` üretici script ile yenilenir.
    10. Testler (tam `discover`), doküman sayıları (README → 90 eser/kitap sayısı, gece_raporu §20, sistem_denetimi §8, korpus_ogutme_3, space_paketi, olcek_notu, ikinci_petek_eval eşik notu), `docs/kapasite_uygulama_kaydi.md` (ne yapıldı, sayılar öncesi/sonrası, kalan işler).
- **Bitti sayılma:** 5a/5b testleri yeşil; Dalga C'nin 10 adımı tamam; eval sonucu hedefte; commit + push (müdür); `git status` temiz; `git ls-remote origin main` == HEAD.
- **Efor:** 5a S–M · 5b M · 5c ~2–4 saat + doküman (~1 saat). **Risk:** graf süresi (yeni ~450–650 pencere; 6 işçi ~30–60 dk; rc=2 retry), GPU/LLM servis kesintisi (shim 8787/4096 ayakta tutulur), kart tam rebuild ~13 dk, eval ~13 dk.

---

## 5. Dalga planı ve dosya sahipliği

| Dalga | Ne | Kim | Süre | Bağımlılık |
|---|---|---|---|---|
| **0** | 7 paket kurulumu + 227 test doğrulama + taban commit `ee65a65` | Müdür | ~15 dk | — |
| **A** | U1 (ofis), U2 (temsil), U3 (kod/repo), U4 (güvenlik/bütünlük), U5a (space_pack v2) — paralel, çakışmasız dosyalar | 5 ajan | ~1,5 gün | Dalga 0 |
| **B** | U5b: `kovan_grind` + `space_explore` + SPACE_GUIDE + entegrasyon testleri; U1–U4 destek/düzeltme | U5 (hub tek yazar) + destek | ~0,5 gün | Dalga A |
| **C** | Veri hattı (18 PDF + naval + graf + kart + pack) → kalibrasyon → eval → doküman → commit/push | U5/U2 + müdür | ~0,5 gün | Dalga B + tüm testler yeşil |

**Dosya sahipliği (çakışma önleme):**

| Dosya | Tek yazar |
|---|---|
| `scripts/ofis_donustur.py`, `scripts/space_ofis.py`, `scripts/metin_donustur.py`, `tests/test_ofis.py`, `tests/test_metin.py` | U1 |
| `scripts/build_vector_index.py`, `scripts/meta_onar.py`, `scripts/ask_kovan.py`, `tests/test_vektor_meta.py`, `tests/test_meta_onar.py` | U2 |
| `scripts/kod_donustur.py`, `scripts/repo_donustur.py`, `scripts/sembol_indeksi.py`, `scripts/space_kod.py`, `tests/test_kod.py`, `tests/test_repo.py` | U3 |
| `scripts/gizlilik_tara.py`, `scripts/marker_runner.py`, `scripts/batch_extract.py`, `tests/test_gizlilik.py`, `tests/test_marker_dilimli.py`, `tests/test_batch_extract.py` | U4 |
| `scripts/kovan_grind.py`, `scripts/space_explore.py`, `scripts/space_pack.py`, `templates/SPACE_GUIDE.template.md`, `tests/test_entegrasyon.py`, `README.md`, `docs/gece_raporu.md`, `docs/sistem_denetimi_2026-12-21.md`, … | U5 (hub) |

---

## 6. Test ve kabul kapıları

| Kapı | Ne | Komut / ölçüt |
|---|---|---|
| **K1 — birim** | 227 mevcut + ~100 yeni test yeşil; GPU/LLM'siz, < ~90 s | `python -m unittest discover -s tests` |
| **K2 — taşınabilirlik** | Sabit yol yok, portability testleri yeşil | `test_portability.py` |
| **K3 — uçtan uca sentetik** | temp space: xlsx/pptx/csv/html/epub/ipynb/py/repo/txt/md → convert → chunk → pack → `space_explore` komutları; gizlilik/makro/zip-bomb; manifest v2 | `tests/test_entegrasyon.py` + `test_gizlilik.py` |
| **K4 — veri** | `meta_onar` raporu: medyan metin > 1.500, 500'de kesik < %1, npy satırları değişmedi; naval ~362 chunk; 18 PDF cleaned + indekste; `_all` = Σ − tam-metin kopya; `edge_pages`/`cards.pages`/manifest v2 tutarlı | Dalga C raporları + `space_explore stats/overview/books` |
| **K5 — kalite** | 30 altın soru: ≥ 29/30 (hedef 30/30), 0 RED, 0 hata; eşik kalibrasyon dosyası güncel; `makine-ogrenmesi` salt-okunur smoke (overview/read/search) kırılmadı | `hybrid_ask.py --eval`; `faz1_kabul_30.md` |
| **K6 — yayın** | README/doküman sayıları güncel; `git status` temiz; veri dosyaları commit'te yok; `git ls-remote origin main` == HEAD | `git log/show --stat`, `git ls-remote` |

---

## 7. Riskler ve geri alma

| Risk | Etki | Önlem / geri alma |
|---|---|---|
| Tam metin meta büyümesi (13 → ~55 MB; `_all` ~55–60 MB; light kopya büyür) | disk | Kabul; `docs/olcek_notu.md` güncellenir; yedek `_meta_bak_<ts>/` iş sonunda silinmez (müdür kararı) |
| Reranker/LLM skor kayması (tam metin) | fallback oranı / eval | U2 prompt kırpma kuralı + test; Dalga C'de `esik_kalibrasyon.py` yeniden koşulur; eval kapısı ≥29/30 |
| BM25 `search` 0,68 sn → ~2–4 sn (52 M kar) | ajan gecikmesi | Ölçülür; kabul < 5 sn; aşılırsa P1'de token önbelleği/posting; şimdilik `--k` ve bağlam kısa |
| `_all` dedupe maskesi değişir (12 kopya → farklı sayı) | satır sayısı | `meta_onar` raporunda öncesi/sonrası; testte doğrulanır |
| Gerçek space'te veri kaybı | kritik | Dalga C'de her yıkıcı adım öncesi zaman damgalı yedek; `meta_onar --kuru-kosu` önce; atomik yazım; silme yok (taşıma/yedek) |
| Bozuk-OCR gate yanlış sınıflandırma | 5 kitap / 58 native | Eşik K2 ölçümleriyle kalibre + rapor; şüpheli kitap listesi insan kontrolüne; 5 kitabın yeniden OCR'ı ayrı GPU gece işi (bu tur kapsam dışı, sadece işaretlenir) |
| `marker_runner`/GPU: WSL 6 GB, 12 GB VRAM | OCR donması | `marker_dilimli` ayarları (`docs/naval_ocr.md §4.3`); Dalga C'de OCR yok; gate yalnız metin analizi |
| Deneyimli kütüphane uyumsuzluğu (python-pptx son commit 08/2024; python-calamine py≥3.11) | dönüştürme | B yolu opsiyonel import; A yolu (stdlib) her zaman; `uv` dry-run kanıtı; kurulum sonrası 227 test |
| Eşzamanlı dosya çatışması | birleştirme | Dosya sahipliği tablosu; hub dosyalara yalnız U5; ajanlar commit etmez |
| Ajan süresi / bağlam taşması | gecikme | İş paketleri 30–60 dk'lık adımlara bölünür (`isToplamDk` 240); U5'in 5b/5c'si ayrı iş kalemleri |

---

## 8. Müdür kararları (onay isteyen/önerilen) ve açık noktalar
1. **Kapsam:** 6. tur = P0-1…P0-4 + repo hafif + native gate/bütünlük + paket v2 + 5. tur veri kapanışı. 5 bozuk OCR kitabın yeniden OCR'ı 7. tura (ayrı GPU gece işi) — öneri: **evet**.
2. **Repo desteği** P0-3'e hafif sürümle dahil (Python ağırlıklı; `git ls-files` + `.gitignore`; çok dil tree-sitter P1) — öneri: **evet**.
3. **Ağır kütüphaneler** (docling, kreuzberg, markitdown, unstructured) bu turda eklenmez; yalnız 7 paketlik hafif set — öneri: **evet**.
4. **5. tur kapanışı** bu planın Dalga C'siyle birleştirilir; bekleyen `ivme_yonetim` görevi (`2026-12-22_01_kovan-5tur-kapanis`, PLAN.md şablon) bu planla güncellenir ya da kapatılır — öneri: Dalga A–C'yi bu planla yürütmek (5 ajan = U1–U5).
5. **Eval hedefi:** 30/30 hedef, ≥ 29/30 + 0 RED kabul kapısı; sonuç ne olursa olsun eşik değişimi ve etiket dağılımı `faz1_kabul_30.md`'ye yazılır.

---

## 9. Kaynaklar (22 Aralık 2026'da erişildi)
- GitHub/PyPI: `openpyxl` (PyPI 3.1.5, MIT), `scanny/python-pptx` (3,6 k★, MIT), `python-openxml/python-docx` (5,8 k★, MIT), `mwilliamson/python-mammoth` (1,1 k★, BSD-2), `dimastbk/python-calamine` (529★, MIT), `tree-sitter/py-tree-sitter` (1,5 k★, MIT), `xberg-io/tree-sitter-language-pack` (503★, MIT, 426 dil), `microsoft/markitdown` (204 k★, MIT), `docling-project/docling` (72 k★, MIT), `Goldziher/kreuzberg` (9,7 k★, MIT), `Yelp/detect-secrets` (4,7 k★, Apache-2.0), `gitleaks/gitleaks` (32 k★, MIT), `trufflesecurity/trufflehog` (30 k★, AGPL-3.0), `decalage2/oletools` (3,5 k★, BSD), `aerkalov/ebooklib` (1,8 k★, AGPL-3.0), `adbar/trafilatura` (7,4 k★, Apache-2.0), `HKUDS/LightRAG` (41 k★, MIT), `datalab-to/marker` (41 k★, Apache-2.0), `datalab-to/surya` (22 k★, Apache-2.0), `pymupdf/PyMuPDF` (11 k★, AGPL-3.0), `jsvine/pdfplumber` (11 k★, MIT), `py-pdf/pypdf` (10 k★), `xhluca/bm25s` (1,9 k★, MIT), `asg017/sqlite-vec` (8,3 k★), `facebookresearch/faiss` (42 k★), `nmslib/hnswlib` (5,4 k★), `astral-sh/uv` (94 k★, Apache-2.0).
- PyPI JSON + `pypistats.org` (son 30 gün): openpyxl ~397,5 M; python-docx ~160,6 M; python-pptx ~112,0 M; markitdown ~36,6 M; mammoth ~21,0 M; detect-secrets ~12,6 M indirme.
- `uv pip install --dry-run` (bu makine, Python 3.11.18): 7 üst düzey paket → 13 çözüm / 9 kurulum / 6 indirme.
- Web karşılaştırmaları: markdownconverters.com "MarkItDown vs Docling vs Marker (2026)" (Docling ~27× yavaş); faun.dev "Docling vs MarkItDown (2026)"; menuagentic.com "Marker vs MarkItDown vs MinerU vs Docling" (Kas 2026 yıldız: MarkItDown 193,3 k, MinerU 82,9 k, Docling 69,9 k); incube.club "Top 10 GitHub Repos for Document Parsing and RAG (2026)"; sobalabs.ai "MarkItDown leads the 8 most used AI document parsers"; PyPI `tree-sitter-language-pack` 2.2.0; docs.kreuzberg.dev.
- Kapasite raporları: `docs/kapasite_1_format_kapsamasi.md`, `kapasite_2_temsil_derinligi.md`, `kapasite_3_kod_repo.md`, `kapasite_4_hata_risk.md`, `kapasite_5_yol_haritasi.md` (commit `ee65a65`).

---

## Ek A — `ivme_yonetim` PLAN.md biçimine kısa eşleme (çalıştırma için)

| İş | Ajan | Yazar (özet) | Bağlı | Kontrol |
|---|---|---|---|---|
| 01 Ofis/format dönüştürücüleri + `space_ofis` | U1 | ofis_donustur.py, space_ofis.py, metin_donustur.py, tests, docs | — | `unittest discover -p "test_ofis.py"` + `test_metin.py` |
| 02 Tam metin meta + `meta_onar` + prompt bütçesi | U2 | build_vector_index.py, meta_onar.py, ask_kovan.py, tests | — | `test_vektor_meta.py`, `test_meta_onar.py` |
| 03 Kod/repo dönüştürücüleri + sembol indeksi + `space_kod` | U3 | kod_donustur.py, repo_donustur.py, sembol_indeksi.py, space_kod.py, tests | — | `test_kod.py`, `test_repo.py` |
| 04 Gizlilik filtresi + güvenlik + marker gate + batch bütünlük | U4 | gizlilik_tara.py, marker_runner.py, batch_extract.py, tests | — | `test_gizlilik.py`, `test_marker_dilimli.py`, `test_batch_extract.py` |
| 05 `space_pack` v2 + SPACE_GUIDE şablonu | U5 | space_pack.py, templates/SPACE_GUIDE.template.md, testler | — | `unittest discover -p "test_fixes.py"` |
| 06 Grinder + `space_explore` entegrasyonu + uçtan uca test | U5 | kovan_grind.py, space_explore.py, tests/test_entegrasyon.py | 01–05 | tam `unittest discover -s tests` |
| 07 Veri hattı + kalibrasyon + 30 soru eval + dokümanlar + commit | U5/U2 + müdür | docs/README/… | 06 | kapı K4–K6 |

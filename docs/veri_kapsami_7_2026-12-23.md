# Veri Kapsamı + Chunk v2 + Görsel Desteği — 7. tur (2026-12-23)

Kullanıcı istekleri: *"sayfalar çok az chunka bölünmüş, mantıklı mı?"* · *"kitaplar doğru işlenmiş mi; her şeyi işlesin ne olursa olsun işlesin özelliği kazandırılmış mı?"* ·
*"tümü desteklenene gitmeli; model API'si görsel de kabul ediyor, en azından tasviri olsun detaylı olarak."*

## 1. Özet (önce → sonra)

| Kalem | 6. tur sonu (2026-12-22) | 7. tur sonu (2026-12-23) |
|---|---|---|
| Chunk (kitap toplamı) | 24.219 (v1; 24.216 `_all`) | **56.286** (v2; `_all` **56.050**; 236 tam-metin kopya) |
| Chunk boyu | hedef 2400 kar ama gerçek değil (max **96.038**; %30,6 >2400) | **≤ 1200 sert tavan** (max 1200 · medyan 1.134 · p95 1.197 · min 5) |
| İçerik kaybı (chunk v2) | — | **0 / 90 eser** (yeniden kurma testi) |
| `index/vector/_all.meta.jsonl` | 54,9 MB | **57,0 MB** (tam metin) |
| `index/vector/_all.npy` | 94,6 MB (24.216×1024) | **218,9 MB** (56.050×1024) |
| Reranker penceresi | 500 kar / 250 adım | **700 / 350** (chunk v2 + kalibrasyon sonucu) |
| Etkin eşik | 0,19 | **0,33** (güvenli aralık [0,2584, 0,4289]) |
| 30 soru eval | 30/30 (29 native + 1 fallback; 1.574 sn; medyan 43,4 sn) | **30/30** (29 native + 1 fallback — ac002 rr 0,11; **737 sn**; medyan **17,3 sn**) |
| Desteklenen biçim | 14 uzantı + repo klasörü | **141 uzantı + repo klasörü + `.zip` + görseller + bilinmeyen** (ikili katalog); `_desteklenmeyen` kalktı |
| Lexical arama (`search`) | ~2,7 sn yüksüz / 12,2 sn (56k'da tam tarama) | **0,30 sn CLI** (FTS5 `index/lexical.sqlite`; in-process 0,009 sn) |
| Testler | 459 | **515 OK** |

## 2. Chunk v2 — neden, ne değişti, re-index

**Teşhis (90 eser, 24.219 chunk):** %30,62 chunk > 2400 kar (metnin %44,66'sı), %65,16 chunk > 1800 kar (LLM prompt
kırpma sınırı; metnin %77,85'i), %2,99 chunk > 4000 kar (725 chunk; metnin %6,91'i), max **96.038 kar**
(`computer-controlled-systems s.321`). Yoğun iki sütunlu arXiv/NASA PDF'lerinde sayfa blokları 4.200–6.800 kar →
her sayfa 1 dev chunk (ör. `arxiv-1606-05830`: 25 sayfa = 25 chunk, ort. 6.758 kar). bge-m3 512 token (~2.000 kar)
ve LLM bağlamı (≤1.800 kar) uzun chunk'ların kuyruğunu/ortasını göremiyordu. Kök neden: `chunk_book` sayfaları
2.400'e kadar grupluyor ama **2.400'ü aşan sayfayı bölmüyordu**.

**Chunk v2 (`build_vector_index.py`, `MAX_CHARS = 1200`):** her sayfa metni önce paragraf → cümle/satır → kelime →
karakter sınırından ≤1200'lük parçalara bölünür; sayfa içinde ≤1200 birimlere paketlenir; ardışık sayfaların
birimleri toplam ≤1200 ise aynı chunk'ta birleştirilir. Büyük sayfa birden çok chunk (`p0=p1=sayfa_no`), küçük
ardışık sayfalar tek chunk (`p0..p1`); sayfa işaretsiz md'de paragraf bazlı ≤1200 (`p0=p1=0`). Sonuç: **her chunk
≤1200 kar (~300 token)** → embedding (512 token) ve prompt (≤1800 kar) chunk'ın tamamını görür; `read` cleaned
md'den okumaya devam eder; graf (`batch_extract` 4000/200) ve kartlar (`build_fact_cards`) kendi pencerelerini
kullanır, etkilenmez.

**Re-index (gerçek space, 2026-12-23):**
- Yedek: `index/vector/_bak_chunkv2_20261223_102457/` (272 dosya: 90 npy + 91 meta + 90 stamp + …; silinmedi).
- `build_vector_index.py`: 90/90 kitap yeniden gömüldü; **`INDEX TAMAM: (56050, 1024) | 1056 sn`** (~17,6 dk; model yükleme 16 sn).
- Doğrulama: `_all.meta.jsonl` 56.050 satır = `_all.npy` (56.050, 1024); max metin 1.200; >1200 chunk **0**; 90 stamp;
  `meta_onar --kuru-kosu`: kitap 90 · onarilan 90 · yeniden_gomme_gerekli 0 · kitap_toplami 56.286 · kopya 236 ·
  medyan 1.134 · 500'de kesik %0,043.
- `space_pack`: manifest v2 → **90 kitap · 56.050 chunk · 120.330 varlık · 91.314 ilişki · 117.631 kart**
  (graf/kart değişmedi: aynı 14.066 pencere / 117.631 kart).

## 3. Reranker penceresi 700/350 + yeni eşik 0,33

Chunk v2 sonrası ilk kalibrasyon (pencere 500/250) örtüştü: native-beklenen min 0,3383 (xtra1) ↔ OOD max 0,3488
("Dünyanın en büyük okyanusu hangisidir?" → `tactical-and-strategic-missile-guidance s.635`) → `onerilen_esik=null`.
Pencere deneyi (400/500/600/700/900/1100) sonucu **W=700 / stride=350** seçildi (xtra1 0,4289 · ac002 0,1116 ·
okyanus 0,2584 · gökdelen 0,1001). `ask_kovan.RERANK_PENCERE_KAR=700`, `RERANK_ADIM_KAR=350`; `test_rerank_pencere.py`
güncellendi (12 OK). Yeni kalibrasyon (55 sorgu, 75,0 sn): in-domain native-beklenen 29 → min **0,4289** · medyan
0,8166 · max 0,9985; ac002 0,1116; OOD 25 → medyan 0,0023 · p95 0,0984 · max **0,2584** → **güvenli aralık
[0,2584, 0,4289] → önerilen eşik 0,33**. Ayrıntı: `docs/esik_kalibrasyon.md` §7; eski 0,19 (chunk v1) kalibrasyonu
`outputs/logs/_esik_bak_20261223_104715/` altında.

## 4. 30 soru eval (etkin eşik 0,33, 2026-12-23)

`hybrid_ask.py --eval`: **30/30 — 29 KOVAN-native + 1 LightRAG-fallback (ac002, rr 0,11) · 0 RED · 0 hata**.
Toplam **737 sn** (~12,3 dk) · medyan **17,3 sn** · native 29/29 `[K#]`+`[G#]` · 11/30 dürüstlük notu.
Rapor: `outputs/testler/faz1_kabul_30.md` · `docs/faz1_kabul_30.md`; tam cevaplar `outputs/testler/hibrit_eval.md` (180 KB).
(Eval süresi 1.574 → 737 sn: chunk'lar kısa olduğundan üretim de kısaldı; reranker 700/350 ~40–70 çift/sorgu.)

## 5. "Her şeyi işle" — kapsam 141 uzantı + repo + zip + görseller

**Önce (6. tur):** 49 örnek dosyalı denemede 12'si işlendi, **36'sı `_desteklenmeyen`**: json, yaml, toml, ini, cfg,
log, xml, sql, js, ts, c, cpp, h, java, go, rs, sh, ps1, bat, tex, rst, rtf, graphql, proto, jsonl, ndjson, svg,
png, zip, bin, doc, xls, ppt (+ rtf tekrar).

**Şimdi (7. tur):** aynı 49 dosyalı deneme (`kovan_grind --once --stages intake,convert,status`, temp space):

| Kategori | Örnek | Sonuç |
|---|---|---|
| Temel + ofis | txt, md, docx, xlsx, pptx, csv, tsv, html, epub, ipynb, xls, ods | `kind` = book/docx/xlsx/pptx/csv/html/epub/ipynb (xls/ods → calamine, `kind:"xlsx"`) |
| Genel metin ailesi (~50 uzantı + uzantısız adlar) | json, jsonl, yaml, yml, toml, ini, cfg, log, xml, sql, js, ts, c, cpp, h, java, go, rs, sh, ps1, bat, tex, rst, rtf, graphql, proto, svg, Makefile, .gitignore… | `kind:"text"` (sayfa-işaretli md; ≥2400 bloklara bölünür) |
| Kod (Python) | `.py` | `kind:"py"` (AST sembol sayfaları + `symbols.jsonl`) |
| Repo klasörü / `.zip` | `inbox/mini-repo/`, `proje.zip` | `sources/repos/<slug>/` → `kind:"repo"` (repo_map, files.tsv, semboller; `.env` okunmaz) |
| **Görseller** | png, jpg, jpeg, gif, bmp, webp, tiff, tif, heic, avif | `kind:"image"` — **ayrıntılı Türkçe açıklama** (aşağıda) |
| Bilinmeyen / ikili | `.bin`, `.xyz`, `.doc`, `.ppt`, `.xml.gz`… | `sources/raw`'a kabul → `kind:"binary"` katalog (ad, uzantı, boyut, sha256; resimse format+boyut; .doc/.ppt notu) |
| Reddedilen | `.env`/`*.pem` (gizli), 0 bayt, bozuk `.xls` (fake OLE), makrolu/zip-bomb/şifreli zip, SyntaxError'lu `.py`, geçersiz docx | `sources/raw/rejected/gizli|on_kontrol/` — güvenlik gereği (bilinçli) |
| `inbox/_desteklenmeyen` | — | **boş** (kaldırıldı) |

Deneme sonucu: 44 raw dosya + 3 repo (2 zip + 1 klasör) = **47 cleaned eser**; 1 ret: `at_eski.xls` (400 sıfır baytlık
sahte OLE → calamine "bozuk xls", doğru); `_desteklenmeyen`: **0**. `kind` dağılımı: **text 29**, binary 3
(`.xml.gz`, `.bin`, `.doc`), image 1 (bozuk PNG fixture'ı → 'Açıklama alınamadı' sayfası), repo 3, book 2, csv 2,
docx/xlsx/pptx/html/epub/ipynb/py 1'er.

**Görsel hattı (`scripts/gorsel_donustur.py`):** harness API `POST /api/session/:id/prompt` gövdesinde
`"files": [{"uri": "data:image/png;base64,<b64>"}]` kabul eder (doğrulama: `PromptInput.FileAttachment` → `uri` zorunlu).
`KovanLLM.ask(text, files=[…])` bu alanı iletir. Canlı test: 640×320 sentetik PNG (kırmızı dikdörtgen, mavi daire,
`KOVAN GORSEL TESTI 42`, yeşil çizgi) → model hepsini doğru tarif etti (~8,7 sn). Akış: ≤2000 px / ≤4 MB ham bayt (gerekirse
PIL ile orantılı küçültme) → istem ("tüm yazıları olduğu gibi aktar; grafik/şema/tablo ise yapıyı, eğilimleri, ilişkileri
açıkla; fotoğraf ise sahneyi betimle; okunamayana 'okunamıyor' de; uydurma; Türkçe, madde madde, ≥~150 kelime") →
açıklama ≤2400 kar sayfalara bölünür (`<!-- s.N -->`, tekil artan) → `cleaned/<slug>/<slug>.md` + `_meta.json`
(`kind:"image"`, format/width/height/kare/model, `aciklama:"ok"`); redaksiyon `gizlilik_tara.redakte` uygulanır.
API/bozuk görsel hatası: dosya kaybolmaz — `## Açıklama alınamadı` sayfası + `aciklama:"hata"`; `--redo` ile tekrar.
`metin_donustur.isle()` görselleri bu modüle devreder (`GORSEL_UZANTILARI`); grinder'da ek stage yok. 11 test (`test_gorsel_donustur.py`)
+ `test_metin` görsel testi.

**Sınırlar:** zip içindeki PDF/Office/görseller `repo_donustur` tarafından atlanır (yalnız kod + metin işlenir; `files.tsv`
`atlandi`); `.doc`/`.ppt` (eski ikili) katalog kaydıdır (içerik çıkarılmaz); `.xls/.ods` calamine ile değerler (formül yok);
ses/video katalog kaydıdır (transkripsiyon yok); HEIC/AVIF model/PIL desteğine bağlı; bozuk görsel "Açıklama alınamadı".

## 6. FTS5 lexical arama (`index/lexical.sqlite`)

Chunk v2 sonrası `space_explore search` (satır satır JSON+tokenize) "phugoid mode" için **12,2 sn** olmuştu.
Çözüm: `scripts/lexical_indeks.py` (stdlib `sqlite3` FTS5; contentless `chunks_fts` `unicode61`; `chunks(id, book, p0, p1, text, kind, loc, dl)`;
`space_explore.tokens` ile aynı camelCase/snake_case tokenizer; `space_pack` meta imzası değişince tazeler; db yoksa eski BM25 fallback).
Gerçek space: **56.050 chunk · 89,6 MB · kurulum 38,2 sn** (ilk kurulum; sıcak ~15 sn). Arama: **0,30 sn CLI** (Python başlatma dahil;
in-process 0,009 sn) — önce 12,2 sn; N/df/eşleşme/top-3 eski BM25 ile **birebir aynı** (`phugoid mode`: 1.500 eşleşme,
ilk 3: airplane-performance-stability-and-control s.669 · atmospheric-and-space-flight-dynamics s.310-311 · s.328-330).
`--kind code|book|py|repo|xlsx…` filtresi FTS yolunda da çalışır. 10 test (`test_lexical_indeks.py`). Ayrıntı: `docs/space_paketi.md` §3.1, `docs/olcek_notu.md` §5.1.

## 7. Testler, yedekler, geri alma

- **Testler:** 505 (kapsam/görsel/chunk v2) + 10 (FTS5) = **515 OK**. Yeni dosyalar: `test_gorsel_donustur.py` (11), `test_lexical_indeks.py` (10); genişletilenler: `test_metin` 32, `test_ofis` 23, `test_repo` 23, `test_entegrasyon` 25, `test_vektor_meta` 40, `test_rerank_pencere` 12, `test_meta_onar` 11, `test_grinder` 31.
- **Yedekler (silinmedi):** `index/vector/_bak_chunkv2_20261223_102457/` (chunk v1 vektör+meta+stamp, ~330 MB) · `outputs/logs/_esik_bak_20261223_104715/` (chunk v1 0,19 kalibrasyon JSON+MD) · `outputs/logs/_esik_bak_20261222_171542/` · `index/fact_cards/_bak_20261222_170149/` · `outputs/logs/_graf_bak_20261222_160908/` · `index/vector/_meta_bak_20261222_160558/` · `index/vector/_bak_naval_20261222_160753/`.
- **Geri alma (chunk v2):** `_bak_chunkv2_<ts>` içeriğini `index/vector/`'e geri kopyala; `esik_kalibrasyon.json`'u yedekten döndür; kod için `git` geçmişi (chunk v2 `build_vector_index.py` + `ask_kovan.py` 700/350 değişikliği).

## 8. Kalan işler

5 bozuk OCR kitabın yeniden OCR'ı (ayrı GPU gece işi) · çok dil tree-sitter (P1) · çağrı grafiği (`calls.tsv`) · zip içi Office/PDF dönüştürme · ses/video transkripsiyon · `.doc/.ppt` içerik çıkarımı · korpus 90/100 · insan onayı · `ingest_bak` kararı · D17-D20.

# KOVAN Runtime ÔÇö Derli Toplu Repo K├Âk├╝

> Tek giri┼ş noktas─▒. Plan & karar g├╝nl├╝─ş├╝: `..\knowledge_space_plan.md`

## Klas├Âr Haritas─▒

| Yol | Ne | Fiziksel yer |
|-----|----|--------------|
| `scripts\` | T├╝m ko┼şucular (kalibrasyon, PDF hatt─▒, provider ke┼şif) | burada (repo) |
| `D:\kovan\shared\ingest\` | ├çal─▒┼şt─▒rma noktas─▒ (junction ÔåÆ repo scripts\) | junction |
| `spaces\` | Petek verisi (raw/cleaned/index/outputs) | **junction ÔåÆ D:\kovan\spaces** (Faz-B) |
| `templates\` | Yeni petek ┼şablonlar─▒ (config, persona, ontoloji, manifest, eval) | burada |
| `venv\` | Python 3.11 sanal ortam─▒ | **junction ÔåÆ D:\kovan\.venv** |
| `models\` | bge-m3 + reranker a─ş─▒rl─▒klar─▒ | **junction ÔåÆ D:\kovan\models** |
| `outputs\logs\` ┬À `outputs\raporlar\` | T├╝m ko┼şu ├ğ─▒kt─▒lar─▒ buraya birikir | burada |
| `docs\` | ├£retilen raporlar (h─▒z kalibrasyonu vb.) | burada |
| `.env` | API ba─şlant─▒s─▒ (┼şablon: `.env.example`) | burada (git d─▒┼ş─▒!) |
| `requirements.txt` | Donmu┼ş ba─ş─▒ml─▒l─▒k listesi | burada |

**Kural:** Kod + ┼şablon + dok├╝man = repo (burada). B├╝y├╝k ikili veri (venv,
model a─ş─▒rl─▒klar─▒, ham PDF cache'i, indeks artefaktlar─▒) = D: diski, ├╝st├╝nden
junction g├Âr├╝l├╝r. Repoya `.gitignore` ile d─▒┼şlan─▒r.

## H─▒zl─▒ Komutlar

```bash
# Paket kurulumunu yeniden ├╝ret (yeni makine):
uv venv --python 3.11 && uv pip install -r requirements.txt
# (torch ├Âzel: uv pip install --index-url https://download.pytorch.org/whl/cu126 torch==2.7.1+cu126)

# E┼şzamanl─▒l─▒k kalibrasyonu (API anahtar─▒ gerekir):
scripts\calibrate_concurrency.py    ÔåÆ docs\hiz_kalibrasyon.md

# PDF korpus toplama (duman: --limit 3 ┬À tur-devam: --retry-failed):
scripts\pdf_bul_ve_indir.py        ÔåÆ outputs\raporlar\pdf_toplama_raporu.md

# Korpus b├╝t├╝nl├╝k denetimi (SHA256 kopya + derin-├Ârnekleme sahtelik taramas─▒):
scripts\verify_corpus.py           ÔåÆ outputs\raporlar\korpus_denetim.md

# Hibrit toplu PDFÔåÆMarkdown (dijital: pypdf saniyeler ┬À tarama: Marker/GPU):
scripts\marker_runner.py           ÔåÆ cleaned\<kitap>\<kitap>.md

# Tam korpus vekt├Âr indeksi (bge-m3, kitap-ba┼ş─▒na resume) + alt─▒n soru testi:
scripts\build_vector_index.py      ÔåÆ index\vector\ + outputs\testler\retrieval_full.md

# API'siz k├╝├ğ├╝k smoke (5 kitap):
scripts\retrieval_smoke.py         ÔåÆ outputs\testler\retrieval_smoke.md

# Canl─▒ sistem raporu:
scripts\sistem_durumu.py           ÔåÆ outputs\raporlar\sistem_durumu.md

# Faz-B migrasyon (ko┼şular susunca, dry-run: --apply'siz):
scripts\migrate_faz_b.py --apply
```

## Faz Durumu (canl─▒ ÔÇö 2026-12-18 sabah)

- [x] Faz 0: iskelet, venv, ┼şablonlar, kalibrasyon scripti
- [x] Petek #1: `spaces\aero-control` (u├ğu┼ş kontrol & dinami─şi) ÔÇö config+ontoloji+persona+eval haz─▒r
- [x] torch 2.7.1+cu126 + bge-m3 + reranker: GPU sa─şl─▒k testleri OK
- [x] Korpus: **44 do─şrulanm─▒┼ş PDF / 24.800+ sayfa** (SHA256 + derin ├Ârnekleme; 42 reddedilen: 17 DRM/EBX + 25 yanl─▒┼ş e┼şle┼şme/kapal─▒ PDF)
- [x] 44 kitap Markdown'a d├Ân├╝┼şt├╝r├╝ld├╝ (`cleaned\`, sayfa i┼şaretli)
- [x] **LLM kanal─▒: ivmeX harness ├╝zerinden GLM-5.3-Flash ÔÇö cost 0, 15 paralel / 0 hata** (`docs\api_kesif.md` + `kovan_llm.py`)
- [x] Tam korpus vekt├Âr indeksi: **21.574 chunk ├ù 1024** (resume'lu) ÔåÆ `index\vector\`
- [x] Bilgi grafi─şi: **29.037 varl─▒k / 22.178 ili┼şki** (14 kitap; ontology-constrained batch ├ğ─▒kar─▒m, `graf_norm` kanonikle┼ştirme)
- [x] U├ğtan uca cevap hatt─▒: `ask_kovan.py` (aramaÔåÆrerankÔåÆal─▒nt─▒l─▒ cevap) + hal├╝sinasyon kap─▒s─▒ kan─▒t─▒ (`outputs\testler\cevap_raporu.md`)
- [x] Faz 2 motor yar─▒┼ş─▒ (ilk ├Âl├ğ├╝m): KOVAN native vs LightRAG ÔÇö **iki motor 3/3**; karar: hibrit y├Ânlendirici (`docs\motor_yarisi_analiz.md`); LightRAG shim-├╝zerinden (5 kitap + hedefli pencereler)
- [x] Faz-B junction migrasyonu Ô£ô: `runtime\spaces` ÔåÆ `D:\kovan\spaces`, `D:\kovan\shared\ingest` ÔåÆ repo `scripts\` (ingest_bak yede─şi sakl─▒)
- [ ] 100/100 eser taramas─▒ kalan bo┼şluklar (archive.org --archive turu s├╝rd├╝r├╝lebilir)
- [ ] Hibrit y├Ânlendirici ├╝retim entegrasyonu (rerank-e┼şikli fallback) + 6 soruluk tam eval ko┼şusu

## Script Envanteri

| Script | G├Ârev |
|--------|-------|
| `pdf_bul_ve_indir.py` | jina-DDG arama ÔåÆ indirme ÔåÆ sayfa do─şrulama ÔåÆ oran filtresi; `pdf_durum.csv` resume |
| `verify_corpus.py` | SHA256 kopya tespiti + ├ğok-sayfa benzerlik denetimi ÔåÆ `rejected\` |
| `marker_runner.py` | dijital PDF: pypdfium2/pypdf; tarama: Marker (Surya OCR, GPU) |
| `retrieval_smoke.py` | 5-kitapl─▒k k├╝├ğ├╝k vekt├Âr arama testi |
| `build_vector_index.py` | tam korpus embedding + alt─▒n soru toplu testi |
| `sistem_durumu.py` | korpus + d├Ân├╝┼ş├╝m + katman sa─şl─▒─ş─▒ canl─▒ raporu |
| `batch_extract.py` | (API bekliyor) toplu varl─▒k/ili┼şki ├ğ─▒kar─▒m─▒ |
| `calibrate_concurrency.py` | (API bekliyor) e┼şzamanl─▒l─▒k rampa testi |
| `migrate_faz_b.py` | repo tekille┼ştirme junction'lar─▒ |
| `discover_provider.py` | provider/port ke┼şfi |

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
# Paket kurulumu (yeni makine; Python 3.11/3.12; torch cu126 kanali requirements.txt icindedir):
uv venv --python 3.11 && uv pip install --index-strategy unsafe-best-match -r requirements.txt
# (CPU-only: requirements.txt'teki cu126 kanalini cpu, torch pinini +cpu yapin; docs/olcum.md)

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

## Faz Durumu (guncel - 2026-12-24: D1 OCR4 + Dalga 4 olcum tazeleme)

- [x] Faz 0: iskelet, venv, sablonlar, kalibrasyon scripti
- [x] Petek #1: `spaces\aero-control` (ucus kontrol & dinamigi) - config+ontoloji+persona+eval hazir
- [x] torch 2.7.1+cu126 + bge-m3 + reranker: GPU saglik testleri OK; `requirements.txt` 202 tam pin, **temiz venv'de tam kurulum** (uv pip install, 300 sn, `uv pip check` uyumlu)
- [x] Korpus: **139 eser** (84 mevcut + 55 yeni; 16 ad duzeltme + 6 ayrilan `sources/ayrilan/`; paylasilan paket **110 kitap**: 84 mevcut + 26 acik; 29 eser kisisel/belirsiz kullanim disi)
- [x] `kimlikler.json`: 139 eser - **139/139 dogrulandi** (11 insan-baksin 2026-12-24 elle incelemeyle dogrulandi; kalan 0)
- [x] OCR4 (D1, 2026-12-24): 4 acik bozuk-OCR kitabi yeniden OCR (duke, heffley, nguyen, maine; 620 sayfa, 47,6 dk) -> `_all` 86.835 -> **87.241**; lexical **87.241 chunk / 138,5 MB**
- [x] Bilgi grafigi: **118.923 varlik / 89.539 iliski** (cok kaynakli 3.816 varlik / 59 iliski; 892 bozuk satir karantinada; 20 acik eserin 4.717 penceresi graf disi) + **116.293 kart** (float16; kart->sayfa %78,3; kanit->sayfa 81.746/89.539 = %91,3)
- [x] Paylasilan paket (`manifest.counts`): 110 kitap / **68.859 chunk**; `local_counts`: 139 eser / 87.241 / 118.923 / 89.539 / 116.293
- [x] LLM kanali: ivmeX harness uzerinden (cost 0; KovanLLM otomatik gateway kesfi) veya `KOVAN_LLM_API_URL` ile harici OpenAI-uyumlu uc - `docs\api_kesif.md`, `docs\tasinabilirlik_cpu_llm.md`
- [x] Cevap hatti: `ask_kovan.py` / `hybrid_ask.py` - KOVAN native + ikinci arama turu (ceviri + FTS5 + graf kartlari + rerank); LightRAG varsayilan degil; KOVAN-ret / HATA-LLM / gecersiz atif gorunur (`docs\cevap_hatti.md`)
- [x] Hafif panel (`scripts\kovan_panel.py`): H11 guvenligi (Host/Origin 403, oturum anahtari 401, 200 MB 413, yarim yukleme 400+sil) - 29 test (`docs\panel.md`)
- [x] Tasinabilir paket turu (2026-12-24): `acik` (26 eser, 6,0 GB CPU), `yerel` (139 eser, 6,9 GB), `acik-cuda` (9,5 GB) paketleri; P1 tazelik, P2 CPU hizli mod + harici LLM (`docs\tasinabilir_paket.md`, `docs\tasinabilirlik_cpu_llm.md`, `docs\tasinabilirlik_tazelik.md`) - **1002 test**
- [x] 5 ajanli plan - Dalga 3 (2026-12-23): ayar seti kalibrasyonu (ortusme -> esik 0,33 korundu); sinav seti 75: dogru kaynak 45/50, sadakat 0,856, dogru ret 25/25, HATA-LLM 0/75; eski 30 gerileme: 30/30 native, 0 ret/hata, beklenen kitap 25/30 (`docs\olcum.md`)
- [x] 5 ajanli plan - Dalga 4 (2026-12-24, yeni veriyle olcum tazeleme): kalibrasyon yine ortustu -> 0,33 korundu; sinav seti 75: dogru kaynak 44/50 (0,88), sadakat 0,831 (0-5: 4,15; 49/50), dogru ret 25/25, HATA-LLM 0/75 (onceki: 45/50, 0,856, 25/25); eski 30 gerileme: 29 native + 1 ret (ac002, yanlis ret), 0 hata, beklenen kitap 25/30; `uzman_kontrolu_20.md` tazelendi (`docs\olcum.md` §11)
- [ ] Kalan aciklar: 20 acik eserin grafi (4.717 pencere) - 3 bozuk-OCR kitabi (kisisel/belirsiz; native metinle) - gorsel tasvir kapali - uzman kontrolu >=20 cevap (insan; `uzman_kontrolu_20.md`) - GitHub CI ilk uzak kosusu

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

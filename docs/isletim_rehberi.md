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

## Faz Durumu (guncel - 5 ajanli plan sonrasi, 2026-12-23)

- [x] Faz 0: iskelet, venv, sablonlar, kalibrasyon scripti
- [x] Petek #1: `spaces\aero-control` (ucus kontrol & dinamigi) - config+ontoloji+persona+eval hazir
- [x] torch 2.7.1+cu126 + bge-m3 + reranker: GPU saglik testleri OK (`requirements.txt` cu126 kanalini ve 202 tam pini icerir; bos venv dry-run 202 paket)
- [x] Korpus: **139 eser** (84 mevcut + 55 yeni; 16 ad duzeltme + 6 ayrilan `sources/ayrilan/`; paylasilan paket **110 kitap**: 84 mevcut + 26 acik; 29 eser kisisel/belirsiz kullanim disi)
- [x] `kimlikler.json`: 139 eser - dogrulandi 128, insan-baksin 11, reddedildi 0
- [x] LLM kanali: ivmeX harness uzerinden (cost 0; 15 paralel / 0 hata; KovanLLM otomatik gateway kesfi) - `docs\api_kesif.md` + `kovan_llm.py`
- [x] Tam korpus vektor indeksi: **86.835 chunk x 1024** (139 eser; chunk v2; `_all` 339,2 MB); lexical FTS5 `index/lexical.sqlite` (86.835 chunk, 137,2 MB)
- [x] Bilgi grafigi: **116.758 varlik / 87.984 iliski** (88 eser; cok kaynakli 3.727 varlik / 60 iliski; 892 bozuk satir karantinada; 22 acik eserin grafi yok) + **114.179 kart** (float16; kart->sayfa %78,3; kanit->sayfa %91,2)
- [x] Cevap hatti: `ask_kovan.py` / `hybrid_ask.py` - KOVAN native + ikinci arama turu (ceviri + FTS5 + graf kartlari + rerank); LightRAG varsayilan degil; KOVAN-ret / HATA-LLM / gecersiz atif gorunur (`docs\cevap_hatti.md`)
- [x] Hafif panel (`scripts\kovan_panel.py`): kuyruk + kaynaklar + ciktilar + her tur yukleme; H11 guvenligi (Host/Origin 403, oturum anahtari 401, 200 MB 413, yarim yukleme 400+sil) - 29 test (`docs\panel.md`)
- [x] 8. tur: icerik butunlugu (ofis/PDF/DOCX/kod/arsiv/medya/COM) - 708 test (`docs\duzeltme_dogrulama_8_2026-12-23.md`)
- [x] 5 ajanli plan - Dalga 1 (kod): H1-H18 kod duzeltmeleri + testler; Dalga 2 (veri): 139 eser, 86.835 chunk, 116.758/87.984 graf, 114.179 kart, `makine-ogrenmesi` 276 chunk - 925 test (`docs\veri_guncelleme_2026-12-23.md`)
- [x] 5 ajanli plan - Dalga 3 (olcum): ayar seti kalibrasyonu (ortusme -> esik 0,33 korundu); sinav seti 75 soru: dogru kaynak 45/50, sadakat 0,856, dogru ret 25/25, HATA-LLM 0/75; eski 30 gerileme: 30/30 native, 0 ret/hata, beklenen kitap 25/30 (`docs\olcum.md`, `docs\plan_5_ajan_sonuc.md`)
- [ ] Kalan aciklar: 22 acik eserin grafi (4.938 pencere ~6,2 saat) - 7 bozuk-OCR kitabi native metinle - gorsel tasvir kapali (8.169 gorsel) - 11 insan-baksin kimlik - uzman kontrolu >=20 cevap (insan; `uzman_kontrolu_20.md`) - tam paket kurulumu / GitHub CI ilk kosusu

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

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

## Faz Durumu (guncel - 8. tur, 2026-12-23)

- [x] Faz 0: iskelet, venv, sablonlar, kalibrasyon scripti
- [x] Petek #1: `spaces\aero-control` (ucus kontrol & dinamigi) - config+ontoloji+persona+eval hazir
- [x] torch 2.7.1+cu126 + bge-m3 + reranker: GPU saglik testleri OK (`requirements.txt` cu126 kanalini ve tam pinleri icerir)
- [x] Korpus: **90 eser** (87 dogrulanmis PDF / 25.965 PDF sayfasi + 3 md-kokenli eser; SHA256 + derin ornekleme; DRM/yanlis eslesmeler `rejected\` altinda ayri)
- [x] 90 eser Markdown'a donusturuldu (`cleaned\`, sayfa isaretli; chunk v2 <=1200 kar)
- [x] LLM kanali: ivmeX harness uzerinden (cost 0; 15 paralel / 0 hata; KovanLLM otomatik gateway kesfi) - `docs\api_kesif.md` + `kovan_llm.py`
- [x] Tam korpus vektor indeksi: **56.050 chunk x 1024** (`index\vector\`); lexical FTS5 `index/lexical.sqlite` (56.050 chunk; arama ~0,30 sn)
- [x] Bilgi grafigi: **120.330 varlik / 91.314 iliski** (90 eser; `graf_norm` kanoniklestirme) + **117.631 kart** (117.631 x 1024d float16)
- [x] Uctan uca cevap hatti: `ask_kovan.py` / `hybrid_ask.py` (arama -> rerank -> alintili cevap); altin 30 soru eval 30/30 (29 native + 1 fallback; esik 0,33; `docs\faz1_kabul_30.md`)
- [x] Hafif panel (`scripts\kovan_panel.py`): kuyruk + kaynaklar + ciktilar + her tur yukleme; H11 guvenligi (`docs\panel.md`)
- [x] 8. tur: icerik butunlugu (ofis/PDF/DOCX/kod/arsiv/medya/COM) - **708 test** (`docs\duzeltme_dogrulama_8_2026-12-23.md`)
- [x] H6 olcum duzeni: `eval\ayar_seti.yaml` (28+22) - `eval\sinav_seti.yaml` (50+25) - `scripts\sinav_eval.py` - `scripts\hakem_puanla.py` - CI (`docs\olcum.md`, `docs\sinav_seti.md`)
- [ ] 100/100 eser hedefi -> 90 eser; Dalga 2: 55 yeni eser + 21 duzeltme/ayirma (plan: `..\knowledge_space_plan.md`)
- [ ] Dalga 3: sinav seti olcumu (gercek LLM + hakem), README veri sayilari guncellemesi, >=20 cevabin uzman kontrolu (insan)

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

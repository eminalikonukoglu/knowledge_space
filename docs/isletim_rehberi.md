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

## Faz Durumu (guncel - 2026-12-26: ret_mi D8 kapsam-disi ret kurali + denetci istemi + Dalga 8 olcum)

- [x] Faz 0: iskelet, venv, sablonlar, kalibrasyon scripti
- [x] Petek #1: `spaces\aero-control` (ucus kontrol & dinamigi) - config+ontoloji+persona+eval hazir
- [x] torch 2.7.1+cu126 + bge-m3 + reranker: GPU saglik testleri OK; `requirements.txt` 202 tam pin, temiz venv'de tam kurulum (uv pip install, `uv pip check` uyumlu)
- [x] Korpus: **139 eser** (84 mevcut + 55 yeni; 16 ad duzeltme + 6 ayrilan `sources/ayrilan/`; **139/139 dogrulandi**); **paylasilabilir 26 acik eser / 19.752 chunk**; 113 eser paylasim disi (84 mevcut + 12 kisisel + 17 belirsiz; `space_pack` filtresi yalniz `acik`; `manifest.paylasim` blogu)
- [x] OCR4 + OCR5 (2026-12-24): 8 bozuk-OCR kitabi yeniden OCR edildi -> **bozuk-OCR kalmadi**; barfoot/diebel/luukkonen (kisisel/belirsiz) yalniz yerel OCR'li, graf/kart disi
- [x] Vektor indeks: **87.953 chunk x 1024** (`_all` 343,6 MB; chunk v2); lexical FTS5 `index/lexical.sqlite` **87.953 chunk / 139,1 MB**
- [x] Bilgi grafigi (D2, 2026-12-25 — `docs\graf20_acik_2026-12-25.md`): **162.111 varlik / 123.583 iliski** (cok kaynakli 6.089/162; es anlam 60; 892 bozuk satir karantinada; **20 acik eserin grafi tamam** — 19 eser / 4.591 pencere + OCR5 maine-ident 150; `extract_state` **17.457** = tum chunk'lar) + **158.065 kart** (float16, 308,7 MB; kart->sayfa 124.009 = %78,5; kanit->sayfa 114.399/123.583 = %92,6)
- [x] Paylasilan paket (`manifest.counts`, yalniz acik): **26 kitap / 19.752 chunk** (**47.009 varlik / 36.915 iliski / 48.069 kart** — D2 sonrasi `manifest.json`; paket dosyalari koordinatorce yenilenecek); `local_counts`: 139 eser / 87.953 / 162.111 / 123.583 / 158.065 / 87.953
- [x] LLM kanali: ivmeX harness uzerinden (cost 0; KovanLLM otomatik gateway kesfi) veya `KOVAN_LLM_API_URL` ile harici OpenAI-uyumlu uc - `docs\api_kesif.md`, `docs\tasinabilirlik_cpu_llm.md`
- [x] Cevap hatti: `ask_kovan.py` / `hybrid_ask.py` - KOVAN native + ikinci arama turu (ceviri + FTS5 + graf kartlari + rerank); LightRAG varsayilan degil; KOVAN-ret / HATA-LLM / gecersiz atif / atifsiz uyari gorunur; Q2 ret baglam duzeltmesi (`docs\cevap_hatti.md`)
- [x] Hafif panel (`scripts\kovan_panel.py`): H11 guvenligi (Host/Origin 403, oturum anahtari 401, 200 MB 413, yarim yukleme 400+sil) - 29 test (`docs\panel.md`)
- [x] Tasinabilir paket turu + Q1/Q2 duzeltmeleri (2026-12-24): `acik` / `acik-cuda` / `yerel` paketleri (yeni sayilarla yeniden uretildi; sizinti taramasi temiz, 9 MSVC runtime DLL gomulu); P1 tazelik, P2 CPU hizli mod + harici LLM, Q1 sifre/hijyen + zayif uyari + TR sozluk 253 terim, Q2 atifsiz uyari + ret baglami + paylasim filtresi (`docs\tasinabilir_paket.md`, `docs\duzeltme_paket_2026-12-24.md`, `docs\duzeltme_denetim_2026-12-24.md`)
- [x] Test: güncel ağaçta **1035 test** — Windows tam suite (main `7a07d84`, koordinatör, `k14_tests.log`) 1035 OK / 1 skip; Linux CI konteynerinde (Q2 dalı) 1021 OK / 21 skip; **`ret_mi` ondalık-nokta düzeltmesi (`ac59048`) + testleri: `test_ret_kalite + test_cevap_hatti + test_sinav` 121 test OK**
- [x] 5 ajanli plan - Dalga 3/4 (2026-12-23/24): esik 0,33 korundu (kalibrasyonlar ortustu); sinav seti 75: Dalga 3 45/50 - 0,856 - 25/25; Dalga 4 44/50 - 0,831 - 25/25 (s046 yanlis ret); gerileme: 30/30 native -> 29 native + 1 ret (ac002)
- [x] 5 ajanli plan - Dalga 5 (2026-12-24 aksam, OCR5 + Q2 ret duzeltmesi): kalibrasyon yine ortustu -> 0,33; sinav seti 75: **dogru kaynak 44/50 (0,88), sadakat 0,858 (0-5: 4,29; 50/50), dogru ret 25/25, HATA-LLM 0/75, cevaplanabilir ret 0** (s046 `KOVAN-native`); gerileme: **30/30 native (ac002 2. tur), 0 ret/hata, beklenen kaynak 25/30**; `uzman_kontrolu_20.md` tazelendi (`docs\olcum.md` §12)
- [x] 5 ajanli plan - Dalga 6 (2026-12-25, D2 graf+kart tazeleme sonrasi): kalibrasyon yine ortustu -> **0,33** (`esik_kalibrasyon_dalga6_ortusuk.json|md`); sinav seti 75: **dogru kaynak 43/50 (0,86), sadakat 0,854 (0-5: 4,27; 50/50; JSON ozet 0,8569), dogru ret 24/25 (0,96), HATA-LLM 0/75, cevaplanabilir ret 0**; o006 `KOVAN-ret` -> `KOVAN-native` (cevap "kaynaklarda yok" diyor, hakem 5/5; `ret_mi` "karsiligi yok" kalibini kacirdi -> otomatik "uydurma"); s001, s004 ✓->✗; s009 ✗->✓; gerileme: **30/30 native (ac002 2. tur), 0 ret/hata, rr min 0,43 ort 0,799 max 1,00, beklenen kaynak 25/30**; `uzman_kontrolu_20.md` tazelendi (`docs\olcum.md` §13)
- [x] 5 ajanli plan - Dalga 7 (2026-12-25 aksam, `ret_mi` ondalik-nokta duzeltmesi `ac59048` sonrasi; veri degismedi): kalibrasyon yine ortustu -> **0,33** (`esik_kalibrasyon_dalga7_ortusuk.json|md`); sinav seti 75: **dogru kaynak 44/50 (0,88), sadakat 0,83 (0-5: 4,15; 50/50; JSON ozet 0,8275), dogru ret 24/25 (0,96), HATA-LLM 0/75, uydurma 1 (o009), cevaplanabilir ret 0**; **o006 `KOVAN-ret` ✓** (duzeltme calisti); o009 `KOVAN-ret` -> `KOVAN-native` (2. tur rr 0,107->0,371 oynakligi; cevap "kaynaklarda yok" diyor, hakem 3,5/5); s001, s004 ✗->✓; s005 ✓->✗; gerileme: **30/30 native (ac002 2. tur; rr 0,60->0,57), 0 ret/hata, rr min 0,43 ort 0,798 max 1,00, beklenen kaynak 25/30**; `uzman_kontrolu_20.md` tazelendi (`docs\olcum.md` §14)
- [x] 5 ajanli plan - Dalga 8 (2026-12-26, `ret_mi` D8 kapsam-disi ret kurali `51aec3d` + denetci istemiyle ikinci hakem gecisi; veri degismedi): kalibrasyon yine ortustu -> **0,33** (`esik_kalibrasyon_dalga8_ortusuk.json|md`); sinav seti 75: **dogru kaynak 44/50 (0,88), sadakat 0,848 (0-5: 4,24; 50/50; JSON ozet 0,851), dogru ret 24/25 (0,96), HATA-LLM 0/75, uydurma 1 (o015), cevaplanabilir ret 0**; **o009 `KOVAN-ret` ✓** (D8 kurali; 2. tur rr 0,198); o015 `KOVAN-ret` -> `KOVAN-native` (2. tur rr 0,521; LLM G-karttaki A380-100 262 ft'den ~79,9 m turetti; hakem 5/5 -> otomatik uydurma); denetci istemi (B3, 51 cevap): 0,851 -> 0,845 (4,255 -> 4,226; 16/51 satir fark, 7 yukari 9 asagi, sadakatsiz 0); gerileme: **30/30 native (ac002 2. tur; rr 0,57->0,53), 0 ret/hata, 1 gecersiz atif/uyari (xtra14 yanlis pozitif [K7]), rr min 0,43 ort 0,797 max 1,00, beklenen kaynak 25/30**; `uzman_kontrolu_20.md` tazelendi (`docs\olcum.md` §15)
- [ ] Kalan aciklar: gorsel tasvir kapali - uzman kontrolu >=20 cevap (insan; `uzman_kontrolu_20.md`) - 2. tur rr/LLM oynakligi (Dalga 8: o015 G-karttan turetilmis yanit, hakem 5/5 -> otomatik uydurma; 30 ikinci-tur satirinin 24'unde rr degisiyor) - bagimsiz hakem modeli icin dis uc (`KOVAN_HAKEM_URL`; denetci istemi ayni modelin ayri oturumu) - git gecmisindeki eski sabit parola + yerel `.env` parola degisimi (kullanici karari)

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

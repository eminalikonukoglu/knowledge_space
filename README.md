# KOVAN — Taşınabilir Uzman Bilgi Tabanı Motoru

![License: MIT](https://img.shields.io/badge/Lisans-MIT-green.svg)
![Python](https://img.shields.io/badge/Python-3.11-blue.svg)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux-lightgrey.svg)
![Status](https://img.shields.io/badge/Durum-%C3%87al%C4%B1%C5%9F%C4%B1yor-brightgreen.svg)

**Farklı alanlarda ("petek"), en iyi yöntemlerle taşınabilir bilgi tabanları oluşturmak.**
Uzman kitaplarını içeren bir bilgi alanını; doğrulanmış korpus → Markdown → vektör indeks +
bilgi grafiği → **alıntılı cevap veren hibrit retrieval motoru**na dönüştürür.

**Üç petek (29 Ara 2026):** **`aero-control`** — uçuş kontrolü ve uçuş dinamiği (UAV odaklı), **139 eser**
(84 mevcut + 55 yeni; hepsi kimlik doğrulamalı: **139/139 `dogrulandi`**) · **`gizli-latent-iletisim`** (26 eser) ·
**`difuzyon-modelleri`** (169 eser) → **toplam 334 eser**.
**Kapsam (29 Ara 2026 — "Her Şeyi Çek", D27/D28):** lisans etiketi artık **bilgi amaçlıdır**; hiçbir aşamada
engel değildir. `space_pack`, `korpus_paketi`, `tasinabilir_paket`, `space_explore`, graf/kart ve cevap hattı
varsayılan olarak **tüm eserleri** kapsar (334/334; `--kapsam acik` yalnız `acik` lisanslı 26 eser için isteğe
bağlı eski davranış; `docs/lisans_bilgi_karari.md`). Kaynak toplama motoru **21 adaptör** (+ Unpaywall) ile
varsayılan tümüdür; toplu ithalat (`toplu|url|klasor`) eklendi. Ek petek **`makine-ogrenmesi`** (6 arXiv
makalesi, 276 chunk) taşınabilirlik kanıtıdır. 28 Aralık taşınabilir paketleri (`D:\kovan\tasinabilir\aero-control-acik-20261228`,
`aero-control-acik-cuda-20261228`, `aero-control-yerel-20261228`) D2 graf/kartları + `ret_mi` D8 + `atif_denetle` + D9
çeviri önbelleğiyle yeniden üretildi (6,1 / 9,6 / 7,0 GB; `--dogrula` TAMAM); eski paketler `D:\kovan\tasinabilir\_arsiv_20261224\`,
`_arsiv_20261225_v4\` ve `_arsiv_20261226_v5\` altında (`docs/tasinabilir_paket.md`).

---

## Mimari

```
PDF Toplama ──► Bütünlük Denetimi ──► Markdown ──► Çift İndeks ──► Hibrit Yönlendirici ──► Cevap
(pdf_bul_ve_       (verify_corpus:       (marker_     ▼              ▼                  (ask_kovan /
 indir)             SHA256 + derin        runner)   vektör indeks   bilgi grafiği        hybrid_ask)
                    örnekleme)                      bge-m3 1024d    ontology-tipli
                                                                  7 varlık tipi
```

**Hibrit yönlendirici (proje kalbi):**
1. Vektör arama (bge-m3) + çapraz-encoder rerank (bge-reranker-v2-m3; chunk 700 kar / 350 adım pencerelerle taranır, skor = pencere max'ı) — `kimlikler.json` `kullanim` etiketi bilgi amaçlıdır (D27/D33): tüm eserler adaydır (eski davranış: `KOVAN_CEVAP_KAPSAM=acik-only`)
2. En iyi rerank skoru ≥ **etkin eşik** → **KOVAN native**: sayfa kanıtlı, `[K#]`/`[G#]` alıntılı cevap (`KOVAN_RR_ESIK` env > `outputs/logs/esik_kalibrasyon.json` > 0,15; aero-control **0,33**; `config.yaml` `top_k_after`, bağlam bütçesi, `query.cache` gerçekten okunur)
3. Skor < etkin eşik → **ikinci arama turu** (LightRAG **varsayılan değil**; `--motor lightrag` ile isteğe bağlı): TR→EN terim çevirisi + FTS5 kelime araması + graf komşusu kartları + rerank; yeni skor ≥ eşik → `KOVAN-native · 2. tur`
4. Hâlâ eşik altı → **dürüst ret** (`KOVAN-ret`: "Kaynaklarda yok…") — halüsinasyon kapısı; LLM hatası `HATA-LLM`, aralık dışı atıf `geçersiz atıf` uyarısı olarak görünür (`docs/cevap_hatti.md`)

## Kanıtlı Sonuçlar (aero-control peteği)

| Katman | Ölçüm | Doğrulama |
|--------|-------|-----------|
| Korpus | **3 petek · 334 eser:** `aero-control` **139** (84 mevcut + 55 yeni; 16 eser gerçek adına taşındı, 6 eser `sources/ayrilan/`) · `gizli-latent-iletisim` **26** · `difuzyon-modelleri` **169**. **Kapsam varsayılanı `tum` (29 Ara 2026 — D27/D28):** lisans etiketi bilgi amaçlı; graf/kart/paket/korpus/cevap 334/334 (eski `acik` filtresi isteğe bağlı: `--kapsam acik`). *D2 (25 Ara) ölçümü — `aero-control` paylaşılabilir 26 açık eser / 19.752 chunk (paket `counts`: 26 kitap, 47.009 varlık, 36.915 ilişki, 48.069 kart), 113 eser paylaşım dışı (84 mevcut + 12 kişisel + 17 belirsiz; H18).* | `kimlikler.json`: **139/139 `dogrulandi`** (11 `insan-baksin` 2026-12-24'te elle doğrulandı; kalan 0); **8 bozuk-OCR kitabı 2026-12-24'te yeniden OCR edildi** (OCR4: duke/heffley/nguyen/maine, 620 s.; OCR5: maine-iliff-identification + barfoot/diebel/luukkonen, 778 s.) → **bozuk-OCR kalmadı**; barfoot/diebel/luukkonen (kişisel/belirsiz) yalnız yerel OCR'lı, graf/kart dışı; `docs/veri_guncelleme_2026-12-23.md` · `docs/ocr4_acik_2026-12-24.md` · `docs/ocr5_kalan_4_2026-12-24.md` · `docs/kimlik.md` |
| Vektör indeks | **87.953 chunk × 1024** (139 eser; **chunk v2: her chunk ≤1200 kar**; `_all` 343,6 MB; 139/139 stamp `chunk_surum=v2, model=bge-m3`) | 87.241 → 87.953 (OCR5: luukkonen 45→52, diebel 95→163, maine-ident 458→598, barfoot 1159→1653; +712); per-book 88.009 − 56 birebir kopya; `build_vector_index.py` (`docs/ocr5_kalan_4_2026-12-24.md`) |
| Kapsam (her şeyi işle) | **166 uzantı** (`metin_donustur.DESTEKLENEN` 150 + `.pdf .py` + 14 arşiv: `.zip .tar .tar.gz .tgz .tar.bz2 .tbz2 .tbz .tar.xz .txz .gz .bz2 .xz .7z .rar`) + repo klasörü + arşivler + görseller + medya + bilinmeyen (ikili katalog) | ofis (xlsx/xlsm/xls/ods/pptx/ppt/csv/tsv/html/epub/ipynb: **yorum, grafik, gömülü görsel + alt metin + tasvir, veri doğrulama, koşullu biçim, TR sayı biçimi, pivot özeti, chartEx, SmartArt, ODS formül**), **eski Office `.doc/.ppt/.xls` → Office COM ile modern hatta** (Word/PowerPoint/Excel; Windows + Office kuruluysa otomatik, `KOVAN_MSOFFICE_COM=0` kapatır; yoksa `.xls` calamine, `.doc/.ppt` ikili katalog), DOCX (**OMML denklemi, izlenen silme, görsel→dosya+tasvir**), RTF (**vurgu + tablo**), genel metin (≤2400 blok), `.py` AST + **modül kodu**, repo, **arşiv: `.zip/.tar/.tar.gz/.tgz/.tar.bz2/.tbz2/.tbz/.tar.xz/.txz/.gz/.bz2/.xz/.7z/.rar` + iç içe 3 seviye + arşiv içi belgeler**, görseller (model API'siyle Türkçe tasvir; **HEIC/HEIF/AVIF, GIF çok kare**), **medya (ffprobe + faster-whisper transkripsiyon, `kind:"media"`)**; PDF native'de **pdfplumber tabloları + pypdf gömülü görselleri**; `_desteklenmeyen` kalktı; ayrıntı: `docs/ofis_donustur.md` · `docs/ms_office_com.md` · `docs/docx_donustur.md` · `docs/pdf_yapi.md` · `docs/medya_donustur.md` · `docs/grinder.md` · `docs/gorsel_donustur.md` · `docs/duzeltme_dogrulama_8_2026-12-23.md` |
| Lexical arama | **FTS5 `index/lexical.sqlite`** (87.953 chunk, 139,1 MB) — `search` ~0,03 sn (hızlı yol; eski BM25 12,2 sn) | `scripts/lexical_indeks.py`; `space_pack` otomatik tazeler; db yoksa eski BM25 fallback |
| Bilgi grafiği | **162.111 varlık / 123.583 ilişki** (%100 kanonik 6 ilişki tipi; çok kaynaklı **6.089 varlık / 162 ilişki**; eş anlamla birleşen 60 kayıt) | GPU'suz kanıt sütunlu çıkarım + `graf_norm` (kaynak birleştirme, `es_anlam.json`); 892 bozuk satır karantinada; **20 açık eserin grafı tamam** (D2, 2026-12-25: 19 eser / 4.591 pencere + OCR5 maine-ident 150 = 4.717 pencere; `extract_state` 17.457 = tüm chunk'lar; tüm 26 açık eser graf+kartta) (`docs/graf_butunlugu.md`, `docs/graf20_acik_2026-12-25.md`) |
| Kanıt→sayfa | **123.583 kenar → %92,6 sayfa eşleşmesi** (114.399; `index/edge_pages.tsv`) | `kanit_sayfa.py`; `entity` çıktısı `kitap s.N` gösterir |
| Fact-cards (Kaldıraç 3) | **158.065 varlık kartı × 1024d float16** (308,7 MB; her kartta `kaynaklar`/`kaynak_kitaplar`) | `build_fact_cards.py`; kart→sayfa `cards.pages.tsv` **124.009/158.065 = %78,5** |
| **Bağımsız ölçüm — sınav seti (75 soru)** | **Doğru kaynak 44/50 (%88) · sadakat 0,848 (0-5: 4,24; 50/50 cevaplanabilir; JSON özet 0,851 — 51 değerlendirme) · doğru ret 24/25 (%96) · `HATA-LLM` 0/75 · uydurma 1 (o015) · geçersiz atıf 0 · uyarı 0** · 2026-12-26 09:24–10:02 (37 dk 49 sn; `ret_mi` D8 kapsam-dışı ret kuralı + denetçi hakem geçişi; veri D2 sonrası) · eşik **0,33** · sınav seti = 50 cevaplanabilir + 25 konuya yakın cevapsız (32 eser); **eşik ayarında kullanılmadı** · ✗ 6 soru: s003, s005, s014, s031, s035, s047 (Dalga 7 ile aynı; ilk sırada 36; sayfa ±1 37) · **cevaplanabilir ret 0**; **o009 ✓** artık `KOVAN-ret` (2. tur; rr 0,198) · o015 `KOVAN-ret`→`KOVAN-native` (2. tur rr 0,52; LLM bu kez G-karttaki A380-100 262 ft'den ≈79,9 m türetti; hakem 5/5 → otomatik uydurma) · **denetçi istemi ikinci geçiş:** 0,851→0,845 (16 satır fark; sadakatsiz 0) · önceki: Dalga 7: 44/50 · 0,83 · 24/25 · uydurma 1 (o009), Dalga 6: 43/50 · 0,854 · 24/25 · uydurma 1 (o006), Dalga 5: 44/50 · 0,858 · 25/25 · 0, Dalga 4: 44/50 · 0,831 · 25/25, Dalga 3: 45/50 · 0,856 · 25/25 | `outputs/testler/sinav_eval_2026-12-26_d8.json` (ham cevaplar + kaynaklar + kaynak metinleri + puanlar) · `.md` · `hakem_denetci_2026-12-26_d8.json` · `docs/olcum.md` §15 · `docs/sinav_seti.md` §12 |
| Eşik kalibrasyonu (ayar seti 50 = 28 + 22) | 2026-12-23 ve 2026-12-24/25/26 (Dalga 4 + Dalga 5 + Dalga 6 + Dalga 7 + Dalga 8) ayar seti denemeleri: in-domain min 0,0715 · OOD max 0,7475 → **dağılımlar örtüştü, güvenli aralık yok; mevcut 0,33 korundu** (0,33 ile in-domain 24/28 native, OOD 19/22 fallback) | `outputs/logs/esik_kalibrasyon.json` (öneri **0,33**, aralık [0,2584, 0,4289] — 23 Aralık sabahı 90 eserlik koşu) · arşivler `outputs/logs/_esik_bak_dalga3_20261223_180421/`, `esik_kalibrasyon_dalga4_ortusuk.json|md`, `esik_kalibrasyon_dalga5_ortusuk.json|md`, `esik_kalibrasyon_dalga6_ortusuk.json|md`, `esik_kalibrasyon_dalga7_ortusuk.json|md`, `esik_kalibrasyon_dalga8_ortusuk.json|md` · `docs/esik_kalibrasyon.md` |
| Eski 30 soru (gerileme) | **30/30 KOVAN-native** (29 1. tur + **ac002 2. tur**; **D8b teyidi `28131d6`** (önbellek temizlenmeden, 2 koşu): **0 ret · 0 HATA · 0 geçersiz atıf · 0 uyarı** — xtra14 `[K7]` yanlış pozitifi kalktı; ac002 2. tur oynaklığı: koşu 2'de rr 0,43 [native], koşu 1'de rr 0,29 → `KOVAN-ret`; Dalga 8: rr 0,53) · rr min 0,43 · ort 0,79–0,80 · max 1,00 · beklenen kaynak **25/30** (4 kitap farkı + xtra18 ayrılan esere işaret) — eski "30/30 doğru" iddiası kullanılmıyor | `outputs/testler/hibrit_eval.md` (D8b) · `hibrit_eval_d8b_kosu1.md` · `docs/olcum.md` §15.6 |
| **Ek petek** (`makine-ogrenmesi`) | 6 arXiv makalesi → **276 chunk · 926 varlık · 868 ilişki · 905 kart** (chunk v2; kanıt→sayfa %95,2; kart→sayfa %85,2) | `docs/veri_guncelleme_2026-12-23.md` §8 |
| LLM maliyeti | **0** (harness kanalı, 15 paralel / 0 hata) | `docs/hiz_kalibrasyon.md` |

## Hızlı Başlangıç

Tüm scriptler kök, model ve cihaz kararlarını `scripts/kovan_paths.py` üzerinden alır;
makineye özel gömülü yol yoktur. Komutlar Windows ve Linux'ta aynıdır.

```bash
# 1) Ortam (Python 3.11/3.12; torch==2.7.1+cu126 ve PyTorch cu126 kanalı requirements.txt İÇİNDEDİR)
python -m venv .venv
# Windows: .venv\Scripts\activate        Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
# uv ile: uv pip install --index-strategy unsafe-best-match -r requirements.txt   (uv'nin "ilk index" kuralı için)
# CPU-only makinede: requirements.txt'teki cu126 kanalını cpu ve torch pinini +cpu yapın (docs/olcum.md)
# Çözümlemeyi indirmeden doğrula: python scripts/kur_kovan.py --kur --kuru

# 2) Yapılandırma ve modeller
python scripts/kur_kovan.py --env       # runtime/.env yoksa .env.example'dan kopyalar
python scripts/kur_kovan.py --models    # eksik bge-m3 + bge-reranker-v2-m3'ü indirir
python scripts/kur_kovan.py --check     # Python, paketler, GPU/CPU, modeller, .env, petek -> PASS/WARN/FAIL

# 3) Testler (tam suite ~1420 test; GPU'sız koşar; Windows'a özel COM/7z testleri diğer platformda skip; CI: .github/workflows/ci.yml)
python -m unittest discover -s tests -v
```

`kur_kovan.py --all` üç adımı sırayla dener; `--check` çıktısı FAIL içeriyorsa çıkış kodu 1'dir.
Argümansız `python scripts/kur_kovan.py` da `--all` gibi çalışır.

**Ortam değişkenleri** (hepsi isteğe bağlı):

| Değişken | Anlam | Varsayılan |
|---|---|---|
| `KOVAN_HOME` | runtime kökü | `kovan_paths.py`'nin iki üst dizini |
| `KOVAN_SPACE` | aktif petek kökü (mutlak yol) | aşağıdaki otomatik seçim |
| `KOVAN_SPACES_DIR` | peteklerin üst dizini | `<runtime>/spaces` |
| `KOVAN_SPACE_NAME` | `KOVAN_SPACE` yokken seçilecek petek adı | `config.yaml` içeren ilk klasör |
| `KOVAN_MODELS_DIR` | model kökü (HF cache) | `HF_HOME`, yoksa `<runtime>/models/hf` |
| `KOVAN_DEVICE` | `cuda` \| `cpu` | otomatik (`torch.cuda.is_available()` → cuda, değilse cpu) |
| `KOVAN_RAM_LIMIT_GB` | süreç başına RAM bütçesi (GB; ör. `4`; `.env`'den de okunur) | boş/0 = limitsiz (`.env.example` örneği: 4) |
| `KOVAN_RAM_LIMIT_ASIM` | `kirp` (working-set kırp + uyar) \| `durdur` (ısrar eden aşımda çıkış 3) | `kirp` |
| `KOVAN_RAM_LIMIT_SERT` | `1` → OS seviyesinde sert commit tavanı (Windows Job Object / POSIX RLIMIT_AS) | `0` (CUDA süreçlerinde kullanmayın) |
| `KOVAN_RAM_LIMIT_BEKCI` | `0` → arka plan RAM bekçisini kapat | `1` |
| `KOVAN_GRAF_KINDS` | LLM grafı tür listesi (virgülle; `book` = eski davranış) | binary hariç tüm içerik türleri (`book, docx, xlsx, pptx, csv, html, epub, ipynb, text, image, py, repo`) |
| `KOVAN_7Z_EXE` | `.7z/.rar` için `7z.exe` yolu | PATH (`7z`/`7za`) → `C:\Program Files\7-Zip\7z.exe` (yoksa arşiv ikili katalog) |
| `KOVAN_MSOFFICE_COM` | eski Office (`.doc/.ppt/.xls`) → Office COM köprüsü; `0`/`false`/`off`/`hayir`/`no` kapatır | açık (Windows + Office + PowerShell varsa) |
| `KOVAN_MSOFFICE_COM_TIMEOUT` | Office COM dönüşümü zaman aşımı (sn) | `120` |
| `KOVAN_GOMULU_GORSEL_TASVIR` | `0` → gömülü görsel tasviri kapalı (dosya + yer tutucu yine yazılır) | `1` (açık) |
| `KOVAN_GOMULU_GORSEL_MAX` | belge başına en fazla gömülü görsel tasviri | `40` |
| `KOVAN_MEDYA_TRANSKRIPSIYON` | `0` → ses transkripsiyonu atlanır (ffprobe üstverisi yine çıkar) | `1` (açık) |
| `KOVAN_WHISPER_MODEL` | faster-whisper modeli (`tiny` smoke; ilk kullanımda indirilir) | `small` (~460 MB) |
| `KOVAN_WHISPER_CIHAZ` / `KOVAN_WHISPER_COMPUTE_TYPE` / `KOVAN_WHISPER_INDIRME` | whisper cihazı · hesap tipi · model önbellek dizini | otomatik (`cuda`→`float16`, `cpu`→`int8`) · `kovan_paths.hf_home()/whisper` |
| `KOVAN_GIF_KARE_MAX` | GIF/çok kareli görselde açıklanacak kare sayısı (`1` = yalnız ilk kare) | `4` |
| `KOVAN_H18` | `1` → eski H18 kümesi: `kisisel`/`belirsiz` eserler graf ve kart dışı (D33 geri dönüşü) | boş (filtre yok; 334/334) |
| `KOVAN_CEVAP_KAPSAM` | `acik-only` → eski cevap kapsamı: yalnız `acik` lisanslı eserler cevap hattında (D33 geri dönüşü) | boş (tüm eserler) |
| `KOVAN_TOPLAMA_KAYNAK_SURE` | Collecting'de bir kaynağın arama süre sınırı (sn) | `180` |
| `KOVAN_BIORXIV_MAKS_SAYFA` | bioRxiv/medRxiv firehose için en fazla sayfa (1–50; sayfa başına 100 kayıt) | `5` |
| `KOVAN_KAYNAK_DOTENV` | `0` → kaynak motoru `.env` dosyalarını yüklemez | `1` (açık) |
| `KOVAN_OTONOM_GRIND_TIMEOUT` | Otonom işleyicinin `kovan_grind --stage-timeout` değeri (sn; `KOVAN_OTONOM_PACK_TIMEOUT` / `KOVAN_OTONOM_KORPUS_TIMEOUT` da var) | `10800` (3 saat) |

Model snapshot yolları hash'e sabitlenmez: `KOVAN_MODELS_DIR`/`HF_HOME` altındaki
`hub/models--*--*/snapshots/*` glob ile bulunur (öncelik `refs/main`). GPU yoksa
embedding/reranker CPU'da çalışır (yavaş ama çalışır); `marker_runner` cihazı
`TORCH_DEVICE` ile alt sürece geçirir.

**LLM kanalı:** `.env` içindeki `KOVAN_GATEWAY_URL` / `KOVAN_GATEWAY_USER` /
`KOVAN_GATEWAY_PASSWORD` (ivmeX harness Basic auth; şifre **yalnız ortam değişkeniyle** verilir,
sabit/varsayılan şifre bu repoda yazılmaz — `server_start.bat` → `ivme serve --port 4096` için
şifreyi kendiniz belirleyip `KOVAN_GATEWAY_PASSWORD`'a yazın). Adres cevapsız kalır veya
401/403 dönerse `kovan_llm.KovanLLM` `~/.local/state/ivmex/service.json` (`{"url","password"}`)
gibi ivmeX servis dosyalarından çalışan gateway'i **otomatik keşfeder** (özel yol:
`KOVAN_IVME_SERVICE_JSON`). Model, harness'ın varsayılan modelidir
(2026-12-21: `genel/deepseek`; KovanLLM model seçmez).

**Harici LLM modu (OpenAI / Anthropic uyumlu):** ivmeX harness yerine kullanıcının kendi model
uç noktası kullanılabilir: `KOVAN_LLM_API_KEY` (anahtar; **yalnız `.env`'de tutulur**, repoya/sohbete
yazılmaz), `KOVAN_LLM_API_URL`, `KOVAN_LLM_MODEL`, `KOVAN_LLM_PROTOKOL` (`openai` | `anthropic`),
`KOVAN_LLM_MAX_TOKENS`, `KOVAN_LLM_TIMEOUT`, `KOVAN_LLM_TEMPERATURE`. `KOVAN_LLM_PROTOKOL=openai`
(varsayılan) OpenAI-uyumlu `/chat/completions`, `anthropic` ise Anthropic-uyumlu `/v1/messages`
ucuna gider (ayrıntı: [`docs/llm_harici.md`](docs/llm_harici.md), [`docs/tasinabilirlik_cpu_llm.md`](docs/tasinabilirlik_cpu_llm.md)).

**Gizlilik — metinler dış LLM'e gider:** Cevap üretirken soruyla birlikte seçilen korpus
parçaları (kitap metinleri) ve graf bilgi kartları yukarıdaki **harici** LLM kanalına
(ivmeX harness → model sağlayıcısı) gönderilir; cevaplar yerel bir modelle üretilmez. Yerel
olarak yalnız embedding/rerank (bge-m3, bge-reranker-v2-m3) çalışır. Korpusa kişisel/hassas
belge koymadan önce bunu dikkate alın; gizli adlar/anahtarlar `gizlilik_tara.py` ile ayıklanır.

**Kaynak / RAM limiti (parametrik):** `KOVAN_RAM_LIMIT_GB=4` (`.env`'de tanımlı) her KOVAN sürecine
RAM bütçesi koyar: ağır işler öncesi `ram_uygun()` kontrolü (taranmış PDF OCR'ı gerekli ~RAM
bütçeyi aşarsa atlanır), arka planda bekçi thread (RSS limiti aşınca `gc` + working-set kırpma,
`KOVAN_RAM_LIMIT_ASIM=durdur` ile çıkış). İsteğe bağlı sert tavan: `KOVAN_RAM_LIMIT_SERT=1`
(Windows Job Object commit limiti; **CUDA süreçlerinde kullanılmaz** — torch yüksek commit rezerve
eder). Ayrıntı: [`docs/ram_analizi.md`](docs/ram_analizi.md).

**Collecting ve otonom işleme:** Panelin **Collecting** sekmesi bir soruyu 15+ anahtar kelime/konuya
ayırır; konular ve kelimeler paneldeki düzenlenebilir çiplerle eklenip silinebilir. Bulunan eserlerden
uygun olanlar otomatik seçilir, "Tümünü seç" düğmesi vardır ve indirme tek onayla başlar (onay
verilmeden dosya inmez). İndirilenler kitaplığın `inbox/` kutusuna düşer; otomatik işleme
(grind → pack → korpus) eseri kitaplığa/korpuslara işler (`KOVAN_PANEL_OTONOM=0` kapatır; testlerde
kapalıdır). Ayrıntı: [`docs/toplama_otonom.md`](docs/toplama_otonom.md).

```bash
# 4) Korpus hattı
python scripts/pdf_bul_ve_indir.py --archive      # archive.org API ile aday toplama
python scripts/verify_corpus.py                   # SHA256 + sahtelik denetimi
python scripts/marker_runner.py                   # PDF -> sayfa-işaretli Markdown (native kalite kapısı; taranmışta dilimli OCR; native'de pdfplumber tabloları + pypdf görselleri + tasvir)
python scripts/marker_runner.py --ocr-zorla <slug>   # PDF'i OCR yoluna zorla (denklem yoğun); --bozuklari-dene = yalnız bozuk metin katmanlılar (docs/pdf_yapi.md)
python scripts/metin_donustur.py                  # .txt/.md/.docx/.doc/.xlsx/.xls/.pptx/.ppt/.csv/.tsv/.html/.epub/.ipynb + genel metin (RTF vurgu+tablo dahil) + görseller -> sayfa-işaretli Markdown (docx_donustur buradan çağrılır; ayrı komut gerekmez)
#    eski Office (.doc/.ppt/.xls): Windows + Office kuruluysa Office COM ile otomatik modern hatta (KOVAN_MSOFFICE_COM=0 kapatır); yoksa .xls calamine + dürüst not, .doc/.ppt ikili katalog (docs/ms_office_com.md)
python scripts/medya_donustur.py                  # ses/video (23 uzantı) -> kind:"media": ffprobe üstverisi + faster-whisper transkripsiyon (KOVAN_MEDYA_TRANSKRIPSIYON=0 kapatır)
python scripts/kod_donustur.py                    # .py -> Python AST sembol sayfaları + ## Modül kodu (top-level ifadeler, tam sabitler) + symbols.jsonl (stdlib)
python scripts/repo_donustur.py --repo <klasör> --ad <slug>   # repo klasörü -> cleaned + repo_map + files.tsv
python scripts/gizlilik_tara.py spaces/aero-control --kuru-kosu   # secret redaksiyonu + makro/OLE/zip-bomb denetimi (salt okunur)
python scripts/gorsel_donustur.py spaces/aero-control   # görseller (HEIC/HEIF/AVIF, GIF çok kare) -> model API'siyle ayrıntılı Türkçe açıklama (kind:image); metin_donustur de çağırır

# 5) İndeksler
python scripts/meta_onar.py spaces/aero-control   # eski 500-kar meta -> tam metin (yeniden gömme yok; npy'a dokunmaz)
python scripts/build_vector_index.py              # bge-m3 embedding (chunk v2 ≤1200 kar; stamp/md_sha1 tazelikli)
python scripts/lexical_indeks.py spaces/aero-control   # FTS5 lexical arama indeksi (index/lexical.sqlite; space_pack de tazeler)
python scripts/batch_extract.py --workers 12      # ontology-constrained graf çıkarımı (varsayılan: binary hariç tüm içerik türleri; KOVAN_GRAF_KINDS=book = eski davranış)
python scripts/graf_norm.py                       # tip kanonikleştirme
python scripts/build_fact_cards.py                # Kaldıraç 3: graf → varlık kartları + embedding
python scripts/kanit_sayfa.py spaces/aero-control # graf kenarı → sayfa eşlemesi (index/edge_pages.tsv)
python scripts/kart_sayfa.py spaces/aero-control  # kart → sayfa önerileri (index/fact_cards/cards.pages.tsv)

# 6) Cevap
python scripts/ask_kovan.py "Phugoid modunun karakteristik özellikleri nelerdir?"
python scripts/hybrid_ask.py --eval               # 30 altın soru + otomatik fallback (etkin eşik: kalibrasyon)

# 7) Öğütücü — inbox'a atılan her tür dosyayı/klasörü (belgeler + arşivler (zip/tar/gz/7z/rar) + medya) kesintisiz işler (intake→...→kart→paket)
python scripts/kovan_grind.py --space spaces/aero-control --inbox gelen --watch --poll 60
python scripts/kovan_grind.py --space spaces/aero-control --once --skip-cards
python scripts/kovan_grind.py --space spaces/aero-control --status
#    arşivler: .zip/.tar/.tar.gz/.tgz/.tar.bz2/.tbz2/.tbz/.tar.xz/.txz/.gz/.bz2/.xz/.7z/.rar (iç içe 3 seviye, arşiv içi belgeler raw'a); 7z.exe yoksa .7z/.rar katalog (KOVAN_7Z_EXE)

# 8) Space paketi + GPU'suz agent gezgini (stdlib; torch/numpy gerekmez)
python scripts/space_pack.py spaces/aero-control           # manifest/space_map/toc/entity_index/SPACE_GUIDE
python scripts/space_explore.py spaces/aero-control overview
python scripts/space_explore.py spaces/aero-control search "phugoid mode" --k 5
python scripts/space_explore.py spaces/aero-control card "Phugoid"
python scripts/space_explore.py spaces/aero-control read flight-dynamics-principles 174   # cleaned md'den tam sayfa
python scripts/space_explore.py spaces/aero-control read <eser> 174 --parca 2   # uzun sayfayı --max-tokens*4 kar'lık parçalarda oku (1-tabanlı)
python scripts/space_explore.py spaces/aero-control table <eser> Formuller --formula
python scripts/space_explore.py spaces/aero-control slide <sunum> 3
python scripts/space_explore.py spaces/aero-control symbol "chunk_book"   # veya: def "chunk_book"
python scripts/space_explore.py spaces/aero-control repo <repo> --tree
python scripts/space_explore.py spaces/aero-control search "phugoid mode" --kind book

# 9) Panel — hafif yerel arayüz (kuyruk + kaynaklar + çıktılar + korpuslar + her tür yükleme; stdlib HTTP)
python scripts/kovan_panel.py --space spaces/aero-control --port 8090   # http://127.0.0.1:8090/
#    H11: yalnız 127.0.0.1/localhost Host+Origin (yabancı → 403); ŞİMDİLİK şifresiz (araç modu): oturum anahtarı
#    denetimi KAPALI (SIFRE_DENETIMI_ACIK = False; açmak: KOVAN_PANEL_SIFRE=1 → eski 401 davranışı); varsayılan
#    200 MB yükleme sınırı (--max-boyut MB / KOVAN_PANEL_MAX_BOYUT_MB → 413); yarım gelen yükleme 400 + dosya silinir
#    Kaynaklar: CPU % · RAM % + GB · sanal bellek (commit) % + GB · GPU % + VRAM · süreç başına RAM / CPU sn / anlık CPU %
#    + kaynak geçmişi (outputs/logs/kaynak_gecmisi.jsonl; 20 sn'de bir örnek; son 60 dk özeti) (docs/panel.md)

# 10) Korpus indirme — ajan/RAG için bir md (SKILL.md) + bir klasör (<slug>-korpus/) → tek zip
python scripts/korpus_paketi.py --space spaces/aero-control --dogrula   # → <petek>/outputs/korpus/aero-control-korpus.zip (kapsam tum: 139 eser)
#    Panelde "Korpuslar" bölümü: İndir / Yenile düğmeleri (GET /api/korpus/indir?ad=<slug>, POST /api/korpus/uret?ad=<slug>)
#    kapsam: varsayılan tum (tüm eserler; aero-control 139 — 29 Ara 2026 D28) | acik (eski: yalnız "acik" lisanslı 26 eser);
#    zip kökü: SKILL.md (skill: ne var, nasıl aranır/okunur, nasıl atıf verilir, gerçek örnek oturum) + <slug>-korpus/
#    (cleaned, lexical.sqlite, kartlar, graf, arac/space_explore.py) — her şey içinde; Python 3 stdlib yeterli (docs/korpus_paketi.md)

# 11) Taşınabilir paket — tek komutla başka PC'de (Python/kurulum/internet gerekmeden) çalışan klasör
python scripts/tasinabilir_paket.py --kaynak spaces/aero-control --hedef D:\kovan\tasinabilir\aero-control-tum-20261229 \
    --kapsam tum --runtime cpu --model-kaynak D:\kovan\models\hf --dogrula
#    kapsam: tum (VARSAYILAN; tüm eserler — aero-control 139; lisans etiketi bilgi amaçlı, D27/D28) | acik (yalnız "acik" lisanslı 26 eser) | yerel (eski ad)
#    runtime: cpu (torch 2.7.1+cpu, ~6 GB) | cuda (torch cu126, ~10 GB; GPU varsa kullanılır, yoksa CPU hızlı mod)
#    paket içeriği: yalnız arama verisi (~0,15-1,1 GB) + bge-m3/reranker (safetensors, 4,4 GB) + standalone Python + BASLAT.bat
#    BASLAT.bat: internetsiz kelime (FTS5) + anlamsal arama (CPU hızlı mod: cand 12, tek pencere ~4-5 sn/soru);
#    atıflı cevap için paket kökündeki ayarlar.env'e KOVAN_LLM_API_KEY / KOVAN_LLM_API_URL / KOVAN_LLM_MODEL yazın
#    tazelik içerik tabanlıdır (mtime değil): kopyalanan pakette lexical.sqlite hızlı yol açık kalır (docs/tasinabilir_paket.md)

# 12) Kaynak toplama — çok kaynaklı, yalnız yasal (21 adaptör + Unpaywall; varsayılan TÜMÜ; lisans etiketi bilgi amaçlı — D27/D29)
python scripts/kaynak_topla.py ara "microplastics" --limit 10        # yalnız ara (dosya yazmaz; 21 adaptör, --kaynak arxiv,doaj ile daraltılır)
python scripts/kaynak_topla.py topla "microplastics" --limit 30 --indir --indirme-limiti 10   # ara → politika (yalnız kara liste engeli) → indir → gelen/ → raporlar
python scripts/kaynak_topla.py indir --job <job-id>                  # tamamlanmış işin kalan indirmeleri
python scripts/kaynak_topla.py devam --job <job-id>                  # yarım kalan işi sürdür
python scripts/kaynak_topla.py onayla --job <job-id> --id <kayit-id> --kosul kisisel --not "gerekçe"   # belirsiz → kisisel|acik|reddet (etiket)
#    onayla: --not gerekçe zorunlu; --kosul acik artık --kanit-url zorunlu değil (lisans etiketi bilgi amaçlı)
#    eski davranış: --yalniz-acik (yalnız acik/kisisel iner; belirsiz inmez) — docs/lisans_bilgi_karari.md
python scripts/kaynak_topla.py toplu listem.csv --tur doi --indir --petek aero-control   # toplu ithalat: doi|arxiv|url|bibtex|ris|csv
python scripts/kaynak_topla.py url https://ornek.org/makale.pdf --indir                   # tek URL → gelen/
python scripts/kaynak_topla.py klasor .\makaleler --petek aero-control                   # yerel klasör → inbox/
python scripts/kaynak_topla.py rapor --job <job-id>                  # rapor.md / durum.json / CSV / kuyruğu yenile
python scripts/kaynak_topla.py kaynaklar                             # kayıtlı 21 adaptör + kota
python scripts/kaynak_topla.py temizle                               # sahipsiz .part artıkları (--isler: eski iş klasörleri)
#    teslim: uygun dosyalar gelen/ kutusuna düşer → mevcut öğütücü:
python scripts/kovan_grind.py --space spaces/aero-control --inbox gelen --once
#    gölge/korsan kütüphaneler (LibGen, Sci-Hub, Z-Library, Anna's Archive, WeLib…) yoktur; kara listeyle engellenir (docs/kaynak_toplama.md)
```

**Devir teslim:** Space klasörünü (en az `cleaned/`, `index/` meta+jsonl+kartlar, `outputs/logs/graph_*_clean.jsonl`,
kök dosyalar) verdiğinizde alıcı agent `SPACE_GUIDE.md` → `space_explore.py` akışıyla GPU'suz gezebilir;
her komut varsayılan ~1200 token bütçesiyle sınırlıdır (`--max-tokens N` ile değiştirilir/kısılır). GPU'lu soru-cevap için runtime'daki
`ask_kovan.py`/`hybrid_ask.py` gerekir (bkz. `docs/space_paketi.md`). **Başka bir PC'ye taşınabilir paket** için
`scripts/tasinabilir_paket.py` tek komutla yalnız arama verisini + programı + modelleri (bge-m3, reranker; safetensors) + standalone
Python'u tek klasöre koyar; alıcı `BASLAT.bat`'ı açar, kelime+anlamsal arama internetsiz çalışır (CPU hızlı mod; GPU varsa cuda
runtime), atıflı cevap için `ayarlar.env`'e kendi OpenAI-uyumlu LLM anahtarını yazar (`docs/tasinabilir_paket.md`).

> **Linux notu:** Bu makinedeki `runtime\spaces`, `runtime\models`, `runtime\venv`
> junction'ları D: düzenine işaret eder; başka bir makinede `KOVAN_SPACES_DIR`,
> `KOVAN_MODELS_DIR` / `HF_HOME` ve `KOVAN_SPACE` ile kendi dizinlerinizi gösterin
> (ya da `spaces/`, `models/` klasörlerini doğrudan runtime altına koyun). `.env`
> içindeki `HF_HOME` mutlak yolunu kendi ortamınıza göre düzeltin.

## Petek Kavramı

Her bilgi alanı **izole bir "petek"**: kendi korpusu, grafiği, indeksi, persona'sı ve
eval seti. Yeni petek açmak için:

```bash
python scripts/yeni_petek.py <isim>      # templates/ şablonlarından iskelet üretir
```

`templates/` içinde: `config.yaml`, `ontology.yaml` (varlık/ilişki şeması), `persona.md`,
`eval/questions.yaml`, `manifest.yaml`.

## Repo Yapısı

```
knowledge_space/
├── scripts/        # tüm koşucular (toplama→öğütücü→indeks→graf→cevap→gezgin)
│   ├── kovan_paths.py    # yol/ortam sözleşmesi (KOVAN_SPACE, KOVAN_MODELS_DIR, cihaz)
│   ├── kur_kovan.py      # kurulum + --check doğrulama
│   ├── kovan_grind.py    # öğütücü orkestratörü (inbox → vektör → graf → kart → paket; ofis/kod/repo/gizlilik)
│   ├── metin_donustur.py # .txt/.md/.docx (+ofis devri) → sayfa-işaretli Markdown (stdlib + opsiyonel kütüphaneler)
│   ├── docx_donustur.py  # .docx → OMML denklemi, izlenen silme, görsel→dosya+tasvir (metin_donustur içinden çağrılır)
│   ├── ofis_donustur.py  # xlsx/pptx/csv/html/epub/ipynb: formül, grafik, gömülü görsel+tasvir, validasyon, pivot, chartEx, SmartArt + tables/slides indeksleri
│   ├── medya_donustur.py # ses/video → kind:"media": ffprobe üstverisi + faster-whisper transkripsiyon
│   ├── kod_donustur.py   # .py → Python AST sembol sayfaları + symbols.jsonl (stdlib)
│   ├── repo_donustur.py  # repo klasörü → repo_map + files.tsv + semboller (git ls-files / .gitignore)
│   ├── sembol_indeksi.py # cleaned/*/symbols.jsonl → index/symbols.tsv
│   ├── meta_onar.py      # eski 500-kar meta → tam metin onarımı (yeniden gömme yok)
│   ├── gizlilik_tara.py  # secret redaksiyonu + dosya adı reddi + makro/OLE/zip-bomb denetimi
│   ├── kanit_sayfa.py    # graf kenarı → sayfa eşlemesi (edge_pages.tsv)
│   ├── kart_sayfa.py     # kart → sayfa önerileri (cards.pages.tsv)
│   ├── olcek_bench.py    # ölçek benchmark'ı (brute-force / mmap / LanceDB)
│   ├── ram_analizi.py    # sistem RAM anlık görüntüsü + kaynak bazlı dağılım (psutil)
│   ├── space_pack.py     # space paketi v2 (manifest kovan-space/2, harita, TOC, varlık indeksi, rehber)
│   ├── space_explore.py  # GPU'suz agent gezgini (overview/search/read/card/entity/table/slide/symbol/repo…)
│   ├── kovan_panel.py    # hafif yerel arayüz (stdlib HTTP: kuyruk + kaynaklar + çıktılar + korpuslar + yükleme; H11 denetimleri; şifre denetimi şimdilik kapalı)
│   ├── korpus_paketi.py  # indirilebilir ajan korpusu: SKILL.md + <slug>-korpus/ → .zip (kapsam filtresi, doğrulama, bayatlık imzası)
│   ├── goc_kapsam_tum.py # "Her Şeyi Çek" veri göçü: 3 petekte grind → space_pack → korpus (tum) → tasinabilir (tum); --dry-run
│   ├── sinav_eval.py     # H6 sınav seti ölçücüsü: doğru kaynak + sadakat + doğru ret (ham cevaplarla JSON/MD)
│   └── hakem_puanla.py   # H6 hakem (ikinci model/istem) sadakat puanı 0-5
├── eval/           # ayar_seti.yaml (eşik ayarı) · sinav_seti.yaml (ölçüm; Dalga 3) · questions.yaml (eski 30, gerileme)
├── tests/          # unittest — tam suite ~1420 test (GPU'sız koşar; Windows'a özel COM/7z testleri diğer platformda skip)
├── .github/workflows/ci.yml  # CI: kurulum çözümlemesi (uv dry-run) + GPU'suz birim testleri
├── templates/      # yeni petek şablonları + SPACE_GUIDE.template.md
├── docs/           # kanıt raporları + operasyon rehberi
├── README.md       # bu dosya
├── PATHS.md        # depolama/junction düzeni
└── LICENSE         # MIT
```

## Dokümanlar

| Belge | İçerik |
|-------|--------|
| [`docs/isletim_rehberi.md`](docs/isletim_rehberi.md) | Klasör haritası, komut referansı, faz durumu |
| [`docs/api_kesif.md`](docs/api_kesif.md) | LLM kanalı keşfi (harness kimlik doğrulama) + gotcha'lar |
| [`docs/hiz_kalibrasyon.md`](docs/hiz_kalibrasyon.md) | Eşzamanlılık rampası: 2→15 worker, 1.82 istek/sn |
| [`docs/motor_yarisi_analiz.md`](docs/motor_yarisi_analiz.md) | KOVAN native vs LightRAG ölçümü + hibrit karar |
| [`docs/gece_raporu.md`](docs/gece_raporu.md) | Sıfırdan-çalışan-sisteme tam inşa günlüğü + katman denetimi |
| [`docs/faz1_kabul_30.md`](docs/faz1_kabul_30.md) | **Faz 1 kabul (30 soru, tarihsel — döngüsel düzen):** 30/30 atıflı doğru · 29 native + 1 fallback · bağımsız ölçüm için `docs/olcum.md` |
| [`docs/faz1_kabul.md`](docs/faz1_kabul.md) | İlk kabul koşusu (10 soru, tarihsel): 10/10 atıflı doğru |
| [`docs/soru_seti_30.md`](docs/soru_seti_30.md) | 30 altın soru: kaynak, doğrulama, kapsam dağılımı |
| [`docs/veri_onarimi.md`](docs/veri_onarimi.md) | Sayfa işaretleri, kopya temizliği, TOC, kanıt→sayfa eşlemesi (öncesi/sonrası) |
| [`docs/ikinci_petek_kaniti.md`](docs/ikinci_petek_kaniti.md) | İkinci petek `makine-ogrenmesi`: sıfırdan kurulum → öğütme → gezme → soru |
| [`docs/ikinci_petek_eval.md`](docs/ikinci_petek_eval.md) | İkinci petek eval (10 soru) + LightRAG fallback kurulumu ve sonuçları |
| [`docs/kart_verisi.md`](docs/kart_verisi.md) | Kart verisi: tüm varlıklar, float16, kart→sayfa (`cards.pages.tsv`) |
| [`docs/kaynak_dogrulama.md`](docs/kaynak_dogrulama.md) | 30 altın sorunun `kaynak_yer` otomatik doğrulaması (24 OK · 6 düzeltildi · 0 açık) |
| [`docs/esik_kalibrasyon.md`](docs/esik_kalibrasyon.md) | Hibrit rr eşiği otomatik kalibrasyonu: 7. tur (chunk v2 ≤1200 + pencere 700/350) → öneri **0,33**, güvenli aralık [0,258, 0,429] (önceki 0,19 → 0,12); ikinci petek 0,03 |
| [`docs/olcek_notu.md`](docs/olcek_notu.md) | Ölçek benchmark'ı: brute-force / mmap / LanceDB IVF-PQ + 500k projeksiyonu; §5 boyutlar (chunk v2) + §5.1 FTS5 lexical arama |
| [`docs/veri_kapsami_7_2026-12-23.md`](docs/veri_kapsami_7_2026-12-23.md) | **7. tur:** chunk v2 (≤1200 kar; 24.216 → 56.286 chunk) · kapsam 141 uzantı + repo + zip + görseller + ikili katalog · görsel tasviri (model API) · FTS5 arama · eşik 0,33 · eval 30/30 · 515 test |
| [`docs/tam_icerik_analizi_2026-12-23.md`](docs/tam_icerik_analizi_2026-12-23.md) | **8. tur denetimi:** "her şey tüm her şeyiyle işleniyor mu?" — ofis/PDF/DOCX + metin/kod/repo/zip/medya/görsel deneyleri; tam/kısmi/kayıp matrisi + 14 açık ve çözüm yönü (8. tur güncelleme notu → doğrulama) |
| [`docs/duzeltme_dogrulama_8_2026-12-23.md`](docs/duzeltme_dogrulama_8_2026-12-23.md) | **8. tur bağımsız doğrulaması (A7):** 57 bulgu satırı — gerçek dönüştürücülerle geçici space deneyleri, kapanan/kısmi/açık matrisi + dürüst kalan sınırlar; 9. tur ekleriyle (C4 COM, C2-ek arşiv, A2-ek RTF) M11/X16/M12/M15 kapandı; açık: F3 (PDF denklemleri) |
| [`docs/pdf_yapi.md`](docs/pdf_yapi.md) | **8. tur — PDF native yapı (`marker_runner.py`):** `pdfplumber` tabloları (`### Tablolar`), `pypdf` gömülü görselleri + tasvir (`sources/figures/<slug>/`, `KOVAN_GOMULU_GORSEL_TASVIR`/`_MAX`), `--ocr-zorla <slug>`, `--bozuklari-dene` (5 bozuk kitap planı; 2.318 sayfa) |
| [`docs/docx_donustur.md`](docs/docx_donustur.md) | **8. tur — DOCX dönüştürücü (`docx_donustur.py`):** OMML denklem lineerleştirme (`[Denklem: …]`), izlenen silme (`[silindi: …]`), görsel base64 → dosya+tasvir, `engine` meta; A (stdlib) / B (mammoth+python-docx) yolları; metin hattı blok kuralı (≤2400); **9. tur:** `.doc` COM köprüsü (`kaynak_bicim`/`ceviri`) + RTF vurgu/tablo bölümü |
| [`docs/medya_donustur.md`](docs/medya_donustur.md) | **8. tur + C3 — Medya dönüştürücü (`medya_donustur.py`):** ses 11 + video 12 = 23 uzantı → `kind:"media"`; ffprobe üstverisi; faster-whisper transkripsiyonu (`KOVAN_MEDYA_TRANSKRIPSIYON`, `KOVAN_WHISPER_MODEL=small`, cihaz/compute/indirme env'leri; VAD alt süreç probu) |
| [`docs/ram_analizi.md`](docs/ram_analizi.md) | Sistem RAM analizi: kaynak bazlı dağılım, KOVAN bileşen profili, kurallar (`scripts/ram_analizi.py`) |
| [`docs/korpus_genisletme.md`](docs/korpus_genisletme.md) | Korpus genişletme 1. dalga: 14 yeni açık erişimli PDF + eksik başlık araştırması |
| [`docs/korpus_genisletme_2.md`](docs/korpus_genisletme_2.md) | Korpus genişletme 2. dalga: 12 kısa açık erişimli PDF (276 sayfa; NASA NTRS + arXiv) |
| [`docs/korpus_ogutme_2026-12-21.md`](docs/korpus_ogutme_2026-12-21.md) | 14 PDF'in öğütücüyle işlenmesi: 46 → 60 kitap, aşama süreleri, retry'lar, öncesi/sonrası |
| [`docs/korpus_ogutme_2_2026-12-22.md`](docs/korpus_ogutme_2_2026-12-22.md) | 2. dalga öğütme: 12 PDF → 60 → **72 kitap**, aşama süreleri, retry'lar, naval OCR notu |
| [`docs/grinder.md`](docs/grinder.md) | Öğütücü (`kovan_grind.py`): aşamalar, çoklu format, gizlilik/makro kontrolleri, repo intake, kilit, `--watch`, hata izolasyonu; **8. tur + C2 + C2-ek:** `.tar/.tar.gz/.tgz/.tar.bz2/.tbz2/.tbz/.tar.xz/.txz/.gz/.bz2/.xz/.7z/.rar` + iç içe 3 seviye + arşiv içi belge yönlendirme (`sources/raw/<slug>__…`) + medya adımı |
| [`docs/space_paketi.md`](docs/space_paketi.md) | Space paketi v2 + agent gezgini: şemalar, taşıma, token bütçesi, `table/slide/symbol/repo` komutları; **8. tur:** `read --parca N`, `books` tam tür adı, `stats` lexical satırı |
| [`docs/panel.md`](docs/panel.md) | **KOVAN Panel** (`scripts/kovan_panel.py`): hafif yerel arayüz — kuyruk, kaynaklar, çıktılar, her tür yükleme; **H11 güvenlik:** Host/Origin denetimi (403), oturum anahtarı (401; HTML'e gömülü `X-Kovan-Anahtar`), 200 MB boyut sınırı (413), yarım yükleme reddi (400 + sil), dosya adı sertleştirme |
| [`docs/korpus_paketi.md`](docs/korpus_paketi.md) | **İndirilebilir ajan korpusu** (`scripts/korpus_paketi.py`, panel "Korpuslar"): `SKILL.md` + `<slug>-korpus/` → zip; kapsam (29 Ara 2026: varsayılan **`tum`**; `acik` eski — §D28), doğrulama (kapsam sızıntısı + şifre/yerel iz), bayatlık imzası (`kaynak_imza`), panel uçları, gerçek üretim (D2 sonrası aero-control 26 eser · 45.494 kart · 37,82 MB · 95,6 sn; önce 26 eser · 4.525 kart · 25,98 MB · 49 sn) |
| [`docs/olcum.md`](docs/olcum.md) | **H6 ölçüm düzeni + Dalga 3/4/5/6/7/8 sonuçları:** ayar seti ↔ sınav seti ayrımı, üç puan, hakem, `sinav_eval.py` / `hakem_puanla.py`, kalibrasyon (altı kez örtüşme → 0,33 korundu), **Dalga 8 (`ret_mi` D8 kapsam-dışı ret kuralı + denetçi istemiyle ikinci hakem geçişi): 44/50 · 0,848 · 24/25 · HATA-LLM 0/75 · uydurma 1 (o015, G-karttan türetilmiş yanıt; hakem 5/5) · o009 `KOVAN-ret` ✓ · cevaplanabilir ret 0** · denetçi istemi 0,845 (16 satır fark, sadakatsiz 0) (Dalga 7: 44/50 · 0,83 · 24/25 · uydurma 1 (o009); Dalga 6: 43/50 · 0,854 · 24/25 · uydurma 1 (o006); Dalga 5: 44/50 · 0,858 · 25/25 · 0; Dalga 4: 44/50 · 0,831 · 25/25; Dalga 3: 45/50 · 0,856 · 25/25), eski 30 gerileme, CI, uzman kontrolü (≥20 — açık iş), H4/H11/H14/H6 kabul çıktıları |
| [`docs/sinav_seti.md`](docs/sinav_seti.md) | **Sınav seti (`eval/sinav_seti.yaml`):** 50 cevaplanabilir + 25 cevapsiz, 32 eser, kalıcı slug kuralı, nasıl üretildi, sayılar, **Dalga 3–8 koşu sonuçları**; **ayar seti (`eval/ayar_seti.yaml`)** 28 + 22 |
| [`docs/plan_5_ajan_sonuc.md`](docs/plan_5_ajan_sonuc.md) | **5 ajanlı plan kapanışı:** H1–H18 durum tablosu (kanıt dosya/test/çıktı), planın bitiş ölçütleri (dürüst kısmi/✅), kalan açıklar ve komutlar |
| [`docs/duzeltme_paket_2026-12-24.md`](docs/duzeltme_paket_2026-12-24.md) · [`docs/duzeltme_denetim_2026-12-24.md`](docs/duzeltme_denetim_2026-12-24.md) | **Denetim düzeltmeleri (2026-12-24):** Q1 — şifre/sızıntı taraması, 9 MSVC runtime DLL, zayıf sonuç uyarısı, TR→EN sözlük 253 terim/morfoloji, paket hijyeni; Q2 — atıfsız cevap uyarısı, bağlam duyarlı `ret_mi`, paylaşım filtresi yalnız `acik`, Linux CI 1021 test (21 skip), Windows tam suite 1035 OK / 1 skip; Q3 — kalan 4 bozuk-OCR kitabı |
| [`docs/veri_guncelleme_2026-12-23.md`](docs/veri_guncelleme_2026-12-23.md) | **Dalga 2 veri işi (Ajan 4):** taşıma (16 ad + 6 ayrılan), 5 OCR kitabı, 55 yeni eser (koşul/öncelik), vektör 86.835, lexical 137,2 MB, graf 116.758/87.984, kart 114.179, paket 110 kitap / 68.453 chunk, `makine-ogrenmesi` 276 chunk |
| [`docs/ocr4_acik_2026-12-24.md`](docs/ocr4_acik_2026-12-24.md) | **D1 — 4 açık bozuk-OCR kitabının yeniden OCR'ı (2026-12-24):** 620 sayfa, 47,6 dk; `_all` 86.835 → **87.241**; lexical 138,5 MB; graf **118.923 / 89.539**; kart **116.293**; paket **68.859** chunk; 20 açık eserin 4.717 penceresi graf kuyruğu; 3 bozuk kitap kullanım dışı |
| [`docs/ocr5_kalan_4_2026-12-24.md`](docs/ocr5_kalan_4_2026-12-24.md) | **Q3 — kalan 4 bozuk-OCR kitabının yeniden OCR'ı (2026-12-24):** maine-iliff-identification (acik, 137 s.; graf/kart dahil), barfoot (580 s.), diebel (35 s.), luukkonen (26 s.) — 778 sayfa; `_all` 87.241 → **87.953**; lexical 139,1 MB; graf **119.739 / 90.184**; kart **117.096**; WSL donması kök nedeni + `--mm-processor-cache-gb 0` çözümü; `dilimli_env` düzeltmesi |
| [`docs/graf20_acik_2026-12-25.md`](docs/graf20_acik_2026-12-25.md) | **D2 — 20 açık eserin graf çıkarımı + norm/kanıt/kart/paket tazeleme (2026-12-25):** 19 eser / 4.591 pencere bu koşuda + OCR5'te maine-ident (150 pencere) = plan listesi **20 eser / 4.717 pencere**; `extract_state` **17.457** (tüm chunk'lar); temiz graf **119.739/90.184 → 162.111/123.583** (+42.372/+33.399); kanıt→sayfa **114.399/123.583 = %92,6**; kart **117.096 → 158.065** (kart→sayfa 124.009 = %78,5); paket `counts` **26 kitap / 19.752 chunk / 47.009 varlık / 36.915 ilişki / 48.069 kart**; `local_counts` 139/87.953/162.111/123.583/158.065/87.953; `_all`/lexical/cleaned değişmedi |
| [`docs/cevap_hatti.md`](docs/cevap_hatti.md) | **Cevap hattı (Ajan 3 — H2/H3/H5/H9/H10/H13/H15/H17):** ikinci arama turu (çeviri+FTS5+graf kartları+rerank), `KOVAN-native` / `KOVAN-ret` / `HATA-LLM` etiketleri, ret ve atıf denetimi, `config.yaml` anahtarları, `kimlikler.json` filtresi |
| [`docs/graf_butunlugu.md`](docs/graf_butunlugu.md) | **Graf/indeks bütünlüğü (Ajan 4 — H7/H8/H12/H16/H18):** kaynak birleştirme + eş anlam, tazelik damgası (chunk v2 + model), hata → çıkış kodu + `_all` koruma, karantina + ontoloji dışı ilişkiler, kimlik filtresi |
| [`docs/kimlik.md`](docs/kimlik.md) | **Kitap kimliği (Ajan 1 — H1):** başlık+yazar kararı, karar tablosu (16 ad + 6 ayrılan), `kimlik_uret.py` / `kimlik_tasi.py`, `verify_corpus.py` |
| [`docs/indirici.md`](docs/indirici.md) | **Kaynak indirici (Ajan 2):** onaylı liste (`kaynak_listesi.csv`), `%PDF`/boyut/kimlik doğrulaması, `.part` sürdürme, SHA-256 kopya eleme, `certifi` |
| [`docs/kapasite_uygulama_plani_5ajan.md`](docs/kapasite_uygulama_plani_5ajan.md) | 6. tur kapasite uygulama planı (5 ajan, P0-1…P0-4) + kütüphane araştırması (D26) |
| [`docs/kapasite_uygulama_kaydi.md`](docs/kapasite_uygulama_kaydi.md) | 6. tur uygulama kaydı: ajan teslimleri, şemalar, veri hattı, sınırlar |
| [`docs/ofis_donustur.md`](docs/ofis_donustur.md) | Ofis dönüştürücüleri: xlsx/pptx/csv/tsv/html/epub/ipynb (stdlib A + kütüphane B); **8. tur:** yorum BUG, grafik, gömülü görsel+tasvir, kırpma raporu, satır sınırından bölme, merged başlık, `.ods` formülü; **C1:** veri doğrulama, koşullu biçim, sütun genişliği, TR sayı biçimleri, pivot özeti, chartEx, SmartArt, ODS→Excel formül; **C4 (§15):** `.ppt` + `.xls` COM-first (formüller dahil; Office yoksa calamine + dürüst not) |
| [`docs/ms_office_com.md`](docs/ms_office_com.md) | **C4 — Eski Office COM köprüsü (`ms_office_com.py`, stdlib):** `.doc`→`.docx` (Word), `.ppt`→`.pptx` (PowerPoint), `.xls`→`.xlsx` (Excel; formüller dahil) — PowerShell `-EncodedCommand` + COM, `KOVAN_MSOFFICE_COM` (varsayılan açık) / `KOVAN_MSOFFICE_COM_TIMEOUT` (120 sn), `AutomationSecurity=3`, ReadOnly, PID temizliği; Office yoksa eski davranış (calamine / ikili katalog) |
| [`docs/kod_donustur.md`](docs/kod_donustur.md) | Kod/repo: Python AST sembol sayfaları, `symbols.tsv`, repo haritası, `symbol/def/repo`; **8. tur: `## Modül kodu` (top-level ifadeler, `__main__`, tam sabitler)** |
| [`docs/gizlilik_tara.md`](docs/gizlilik_tara.md) | Gizlilik tarayıcısı: secret redaksiyonu, dosya adı reddi, makro/OLE/zip-bomb/harici formül |
| [`docs/butunluk_duzeltmeleri.md`](docs/butunluk_duzeltmeleri.md) | `marker_runner` tazelik + native kalite kapısı + dilimli OCR; `batch_extract` state budama/temizleme/kind filtresi; **8. tur: `GRAF_KINDS` genişletildi (binary hariç tüm içerik türleri; `KOVAN_GRAF_KINDS`)** |
| [`docs/temsil_derinligi_uygulama.md`](docs/temsil_derinligi_uygulama.md) | Tam metin meta, tazelik damgası, `meta_onar`, prompt bütçesi, **chunk v2 (≤1200 kar)**, reranker pencere düzeltmesi (700/350) |
| [`docs/gorsel_donustur.md`](docs/gorsel_donustur.md) | Görsel dönüştürücü: harness model API'si `files=[{"uri": "data:…"}]` ile ayrıntılı Türkçe tasvir (`kind:"image"`), hata sayfası, `--redo`; **8. tur:** HARFİYEN kural, `aciklama_uret_bytes` (gömülü görseller), `--tek`; **C3:** HEIC/HEIF/AVIF → JPEG/PNG'ye yeniden kodlama, GIF çok kare (`KOVAN_GIF_KARE_MAX=4`) |
| [`docs/korpus_ogutme_3_2026-12-22.md`](docs/korpus_ogutme_3_2026-12-22.md) | 6. tur veri kapanışı: 18 PDF + naval OCR + tam metin + graf/kart + kalibrasyon + eval (72 → 90 eser) |
| [`docs/sistem_denetimi_2026-12-21.md`](docs/sistem_denetimi_2026-12-21.md) | Vizyon uyum denetimi + boşluk listesi (P1-P4) + canlı test bulguları |
| [`docs/tasinabilir_paket.md`](docs/tasinabilir_paket.md) | **Taşınabilir paket (`tasinabilir_paket.py` + `tasinabilir_ara.py` + `BASLAT.bat`):** tek komutla veri+program+model+Python tek klasör (28 Ara 2026: kapsam `acik` 26 eser ≈6 GB / `yerel` 139 eser ≈6,6 GB; 29 Ara 2026'dan itibaren varsayılan kapsam **`tum`** — D28; `--runtime cpu|cuda`); internetsiz kelime+anlamsal arama; `ayarlar.env`'e LLM anahtarı → atıflı cevap; `--dogrula` sızıntı/tutarlılık denetimi |
| [`docs/tasinabilirlik_tazelik.md`](docs/tasinabilirlik_tazelik.md) | **İçerik tabanlı tazelik + manifest:** `lexical_indeks.kaynak_imza` sha256 (mtime değil; kopyada taze kalır), `lexical_uyari` (cevap yolu atlamayı gizlemez), yavaş-yol `not:` satırı, `manifest.local_counts` |
| [`docs/tasinabilirlik_cpu_llm.md`](docs/tasinabilirlik_cpu_llm.md) | **CPU hızlı mod + harici LLM:** `KOVAN_CPU_HIZLI` (cand 12, tek pencere, `CPU_HIZLI_IPLIK=20`; TR 13,4→3,8 sn / EN 19,6→4,9 sn), soğuk yükleme bulgusu; `KOVAN_LLM_API_KEY/API_URL/MODEL` OpenAI-uyumlu mod + hata sözleşmesi |
| [`docs/kaynak_toplama_entegrasyon_plani.md`](docs/kaynak_toplama_entegrasyon_plani.md) | **Kaynak toplama entegrasyon planı:** yalnız yasal çok kaynaklı keşif → tekilleştirme → lisans/koşul politikası → `gelen/` teslimi → `kovan_grind`; adaptör şartnameleri, kara liste, test ve kabul listesi |
| [`docs/kaynak_toplama.md`](docs/kaynak_toplama.md) | **Kaynak toplama operasyon rehberi (`scripts/kaynak_topla.py` + `scripts/kaynak_toplama/`):** mimari, CLI komutları ve `--json`, ortam değişkenleri, depolama/çıktı şemaları, L1–L14 lisans politikası, **21 adaptör** + Unpaywall (5 yeni: OAPEN/DOAB, Wikisource, Figshare, Dryad, OSF — §17), lisans bilgi kararı (D27), toplu ithalat (`toplu\|url\|klasor`), ajan arayüzü, `gelen/` → `kovan_grind`, canlı doğrulama günlüğü |
| [`docs/lisans_bilgi_karari.md`](docs/lisans_bilgi_karari.md) | **D27 — lisans etiketi bilgi amaçlıdır:** hiçbir aşamada engel değil; eski davranış bayrakları (`--yalniz-acik`, `--kapsam acik`, `KOVAN_H18=1`, `KOVAN_CEVAP_KAPSAM=acik-only`); değişmeyen sınır (kara liste, DRM, paywall, captcha) |
| [`docs/kaynak_toplama_kaydi.md`](docs/kaynak_toplama_kaydi.md) | **Kaynak toplama kapanış kaydı:** eklenen/değişen dosyalar, test komutları ve ölçülen sonuçlar, canlı doğrulama şablonu (LLM smoke · kaynak smoke · Collecting E2E), bilinen sınırlar, sonraki adımlar |
| [`docs/toplama_otonom.md`](docs/toplama_otonom.md) | **Collecting — otonom kapsam, otomatik işleme, sağlık (`scripts/toplama.py`):** soru → 15+ anahtar kelime/konu (LLM + deterministik tamamlama), `baslat(..., anahtar_kelimeler)`, `durum()`/`saglik()`, `otomatik_isle` (grind → pack → korpus; hat, hata/retry, `otonom` şeması); **§11 Her Şeyi Çek:** panel köprüsü 17–19 kaynak, kapsam `tum`, otonom `--stages`/eksik aşama |
| [`docs/llm_harici.md`](docs/llm_harici.md) | **Harici LLM (Anthropic uyumlu uç):** `KOVAN_LLM_PROTOKOL=anthropic` (`/v1/messages`, `x-api-key`, `anthropic-version`), `KOVAN_LLM_MAX_TOKENS` (varsayılan 4096), ortam değişkenleri/yükleme sırası, canlı doğrulama (2026-12-28), güvenlik notları |
| [`templates/ajan/kaynak_ajani.md`](templates/ajan/kaynak_ajani.md) · [`kaynak_katalog.json`](kaynak_katalog.json) | **Kaynak ajanı talimatı** (yalnız yasal kaynaklar, değişmez kurallar, araç kullanımı) + **yasal kaynak kataloğu** (21 adaptör, zenginleştirici, uç noktalar, kota, lisans notları) |

## Yol Haritası

- [x] Graf kapsamını **46/46 kitaba** tamamlamak (11.803 chunk → 88.000 varlık / 65.873 ilişki)
- [x] **Faz 1 kabul (tarihsel — döngüsel düzen; bağımsız ölçüm: `docs/olcum.md`):** 10 soruluk altın set → **10/10 atıflı doğru** (hedef ≥7/10) · **30 soruluk genişletilmiş set → 30/30** (29 native + 1 fallback, 0 RED; 60 kitaplık korpusta)
- [x] **Kaldıraç 3 fact-cards** (82.947 kart) + **persona wiring**
- [x] **P1 — Taşınabilirlik + kurulum:** `kovan_paths.py`, `kur_kovan.py`, gömülü yol yok, CPU fallback, `tests/`
- [x] **P2 — Öğütücü:** `kovan_grind.py` (inbox → intake → verify → convert → vector → graph → norm → cards → pack; `--watch`, kilit, hata izolasyonu)
- [x] **P3 — Space paketi + agent gezgini:** `space_pack.py` (manifest, space_map, toc, entity_index, SPACE_GUIDE) + `space_explore.py` (GPU'suz, token bütçeli)
- [x] **P4-A — Ret kalitesi + 30 soruluk altın set:** RED imza kalıpları (`hybrid_ask.py`), `tests/test_ret_kalite.py`, `eval/questions.yaml` 30 soru (18 kitap)
- [x] **P4-B — Veri onarımı + kanıt→sayfa:** 46/46 sayfa işaretli kitap (`p0=0`: 0), `_all` 22.298 chunk, TOC 1.530, `edge_pages.tsv` (%88,5), `entity` çıktısında `s.N`
- [x] **P4-C — Çoklu format + ikinci petek:** `.txt/.md/.docx` (`metin_donustur.py`), `makine-ogrenmesi` peteği uçtan uca kanıtlandı
- [x] **D22 — Kimlik düzeltmesi:** `fiber-reinforced-composites-mallick` (eski `helicopter-performance-…`), eski slug artığı 0
- [x] **P4-sonrası — kart verisi:** tüm varlıklar kapsanır (111.122 kart), `cards.npy` float16, kart→sayfa `cards.pages.tsv`, `space_explore card` sayfa gösterir
- [x] **P4-sonrası — dayanıklılık + doğrulama + ölçek:** `batch_extract` rc=2; `kaynak_yer` otomatik doğrulama (21 OK · 6 düzeltildi · 3 açık); `olcek_bench.py` (mmap/LanceDB IVF-PQ Recall@24 %100 @9,8 ms)
- [x] **Korpus 46 → 60 → 72 kitap:** 1. dalga 14 PDF (Stepniewski & Keys NASA CR-3082/3083 + 6 NASA + 6 arXiv) + 2. dalga 12 kısa açık PDF (10 NASA NTRS + 2 arXiv; kontrol tahsisi, L1 adaptif, sliding mode, H∞/μ, sistem tanılama, soaring, BVLOS, INS/GPS, VINS/SLAM) gerçek öğütücüyle işlendi (`docs/korpus_ogutme*.md`)
- [x] **İkinci petek:** eval 10 soru + LightRAG fallback (6 doküman · 26 chunk · 994 varlık · 1.558 ilişki; eval 6 native + 4 fallback, 0 RED)
- [x] **D23 — Gateway dayanıklılığı:** `kovan_llm` otomatik gateway keşfi + Desktop `server_start` düzeltmesi (canlıda 4096 çöküşünü atlattı)
- [x] **6. tur — Kapasite uygulaması (5 ajan):** P0-1 tam metin meta (`t[:500]` kaldırıldı, `meta_onar` ile yeniden gömmeden onarım) · P0-2 ofis dönüştürücüleri + `table/slide` · P0-3 Python AST sembol + repo haritası + `symbol/def/repo` · P0-4 `gizlilik_tara` + güvenlik kontrolleri · `marker_runner` native kalite kapısı + `batch_extract` bütünlük/kind filtresi · `space_pack` v2 (`kovan-space/2`) · `space_explore` `read` cleaned md'den tam sayfa, camelCase tokenizer, `books` tümü sığar · reranker pencere düzeltmesi · **459 test** (`docs/kapasite_uygulama_kaydi.md`)
- [x] **Korpus 72 → 90 eser (6. tur):** 18 açık PDF (12 NASA + 6 arXiv, 277 s.) + naval OCR md (420 s., 362 chunk) → 24.216 chunk · 120.330 varlık · 91.314 ilişki · 117.631 kart; eşik **0,19**; eval 30/30 (29 native + 1 fallback) (`docs/korpus_ogutme_3_2026-12-22.md`)
- [x] **Hafif panel:** `scripts/kovan_panel.py` — kuyruk, kaynaklar (CPU/RAM/GPU/disk/süreçler), çıktılar, her tür dosya/klasör yükleme (`docs/panel.md`)
- [x] **Korpusu 100 eser planına ulaştırmak → 139 eser** (Dalga 2: 55 yeni eser + 16 ad düzeltme + 6 ayrılan; paylaşılan paket 110 kitap)
- [x] **7. tur — Chunk v2 + her şeyi işle + görsel + FTS5 (2026-12-23):** `MAX_CHARS 1200` (24.216 → **56.286 chunk**, `_all` 56.050; max 1.200; içerik kaybı 0) · kapsam **141 uzantı** + repo + `.zip` + **görseller (model API'siyle ayrıntılı Türkçe tasvir, `kind:"image"`)** + bilinmeyen (ikili katalog) — `_desteklenmeyen` kalktı · `gorsel_donustur.py` · `lexical_indeks.py` (FTS5; `search` 12,2 → 0,30 sn) · reranker pencere 700/350 → eşik **0,33** · eval **30/30** · **515 test** (`docs/veri_kapsami_7_2026-12-23.md`)
- [x] **8. tur — İçerik bütünlüğü düzeltmeleri (8 ajan + C1–C4 + ekler, 2026-12-23):** ofis (xlsx yorum BUG, grafik, gömülü görseller + alt metin + tasvir, 50k/200 kırpma raporu, satır sınırından bölme, merged başlık, ODS formül → Excel sözdizimi, başlıksız slayt, ipynb PNG, EPUB/HTML görselleri; C1: veri doğrulama, koşullu biçim, sütun genişliği, TR sayı biçimleri, pivot özeti, chartEx, SmartArt) · **C4: eski Office `.doc/.ppt/.xls` → Office COM köprüsü** (`ms_office_com.py`; `.xls` formülleri dahil; `KOVAN_MSOFFICE_COM=0` kapatır; yoksa calamine/ikili katalog) · DOCX (OMML denklem, izlenen silme, görsel→dosya+tasvir, `engine` meta) + **RTF (vurgu + tablo)** + metin hattı (≤2400 blok, eksik 8 uzantı, medya atlama) · PDF (pdfplumber tabloları, pypdf gömülü görselleri + tasvir, `--ocr-zorla`, `--bozuklari-dene`) · Python `## Modül kodu` · `space_explore read --parca N` · `books` tam tür adı · `stats` lexical satırı · arşivler (`.zip/.tar/.tar.gz/.tgz/.tar.bz2/.tbz2/.tbz/.tar.xz/.txz/.gz/.bz2/.xz/.7z/.rar`, iç içe 3 seviye, arşiv içi belgeler `sources/raw/<slug>__…`) · `GRAF_KINDS` genişletme (binary hariç tüm içerik türleri; `KOVAN_GRAF_KINDS`) · medya (`medya_donustur.py`: ffprobe + faster-whisper transkripsiyon, `kind:"media"`) · HEIC/HEIF/AVIF + GIF çok kare · **708 test** (`docs/duzeltme_dogrulama_8_2026-12-23.md`)
- [ ] **8. tur kalanları:** 5 bozuk kitabın OCR'ı — **4/5 bitti** (`adaptive-control` 12:58, `aeroelasticity` 13:13, `aircraft-flight-dynamics-and-control` 13:40, `nonlinear-systems` 13:58; yedek `outputs/logs/_bak_bozuk_ocr_20261223_120952/`), `optimal-state-estimation` (372 s.) sürüyor → sonrası veri hattı (yeniden gömme/indeks/graf/kart/kalibrasyon/eval) · 85 native PDF'in toplu yeniden dönüşümü (gece işi; komutlar `docs/pdf_yapi.md`) · native PDF denklemleri (`--ocr-zorla`; F3) · 4. seviye arşiv · varsayılan whisper `small` modeli ilk indirme (~460 MB) · Office COM yoksa `.doc/.ppt/.xls` eski davranış (ikili katalog / calamine) · tree-sitter çok dil (P1-1) · çağrı grafiği / toc onarımı / kart kanıtı (P1)
- [x] **Hibrit eşik otomatik kalibrasyonu (tarihsel):** `esik_kalibrasyon.py` (in-domain 30 + OOD 25 sorgu) → öneri 0.12 → sonra 0,19 → chunk v2 + pencere 700/350 ile **0,33** (güvenli aralık [0,2584, 0,4289]); güncel eşik **0,33**'tür (Dalga 3 ayar seti denemesi örtüştü, korundu — `docs/olcum.md` §4); `hybrid_ask` etkin eşiği `env > kalibrasyon json > 0.15` önceliğiyle okur
- [x] **`kaynak_yer` doğrulaması:** 24 OK · 6 düzeltildi · 0 açık (ac002, xtra2, xtra3 yeni 14 kitapla çözüldü)
- [ ] `kaynak_yer` insan onayı (otomatik doğrulama tamam; insan onayı sütunu boş) · eval setini 30→50 soruya büyütme
- [x] **H4/H11/H14/H6 (Dalga 1, 2026-12-23):** `requirements.txt` `--extra-index-url https://download.pytorch.org/whl/cu126` + eksik ofis/medya pinleri (temiz dry-run: 202 paket; `kur_kovan.py --kur --kuru`) · panel güvenliği (Host/Origin 403, oturum anahtarı 401, 200 MB 413, yarım yükleme 400+sil; 29 test) · `test_medya` süre eşitliği yok (3/3 koşu OK) · `eval/ayar_seti.yaml` (28+22; eşik ayarı) + `eval/sinav_seti.yaml` (50+25; ölçüm; 32 eser) · `scripts/sinav_eval.py` (üç puan) + `scripts/hakem_puanla.py` · `.github/workflows/ci.yml` (`docs/olcum.md`, `docs/sinav_seti.md`)
- [x] **5 ajanlı plan — Dalga 2 (veri, 2026-12-23):** 16 eser gerçek adına + 6 eser `sources/ayrilan/` · 5 OCR kitabı yeniden OCR (4 cleaned + `optimal-state-estimation` ayrıldı) · 55 yeni eser (26 açık + 29 kişisel/belirsiz kullanım dışı) → **139 eser**: `_all` **86.835**×1024 · lexical 86.835 chunk / 137,2 MB · temiz graf 116.758 varlık / 87.984 ilişki (88 eser) · 114.179 kart · paylaşılan paket 110 kitap / 68.453 chunk · `makine-ogrenmesi` 276 chunk · **925 test** (`docs/veri_guncelleme_2026-12-23.md`)
- [x] **5 ajanlı plan — Dalga 3 (ölçüm, 2026-12-23 akşam):** ayar seti kalibrasyonu (örtüşme → 0,33 korundu) · sınav seti 75 soru gerçek LLM + hakem: **doğru kaynak 45/50 · sadakat 0,856 · doğru ret 25/25 · HATA-LLM 0/75** · eski 30 gerileme: 30/30 native, 0 ret/hata, beklenen kitap 25/30 · `uzman_kontrolu_20.md` hazır (`docs/olcum.md`, `docs/plan_5_ajan_sonuc.md`)
- [x] **Taşınabilir paket turu (2026-12-24):** P1 tazelik (lexical içerik imzası, mtime bağımsız) · P2 CPU hızlı mod + harici OpenAI-uyumlu LLM · P3 `tasinabilir_paket.py` + `tasinabilir_ara.py` + `BASLAT.bat` · paketler: `acik` 26 eser (6,0 GB CPU), `yerel` 139 eser (6,9 GB), `acik-cuda` (9,5 GB) · **temiz venv'de tam kurulum: 202 paket, `uv pip check` uyumlu** · **1002 test** (`docs/tasinabilir_paket.md`, `docs/gece_raporu.md` §24)
- [x] **D1 OCR4 + Dalga 4 ölçüm tazeleme (2026-12-24):** 4 açık bozuk-OCR kitabı yeniden OCR (duke, heffley, nguyen, maine; 620 sayfa, 47,6 dk) → `_all` **87.241** (86.835→87.241) · lexical 87.241 chunk / 138,5 MB · graf **118.923 / 89.539** · **116.293 kart** · paylaşılan paket **110 kitap / 68.859 chunk** · `kimlikler.json` **139/139 dogrulandi** (11 `insan-baksin` elle doğrulandı) · kalibrasyon yine örtüştü → 0,33 korundu · sınav seti 75: **doğru kaynak 44/50 · sadakat 0,831 · doğru ret 25/25 · HATA-LLM 0/75** (önceki: 45/50 · 0,856 · 25/25) · eski 30 gerileme: 29 native + 1 ret (ac002, yanlış ret), 0 hata, beklenen kitap 25/30 (`docs/ocr4_acik_2026-12-24.md`, `docs/olcum.md` §11)
- [x] **Denetim düzeltmeleri (Q1–Q3) + Dalga 5 (2026-12-24 akşam):** Q1 şifre/sızıntı taraması (repo çalışma ağacında eski sabit parola yok; git geçmişindeki eski kayıt + yerel `.env` parola değişimi kullanıcı kararı) + 9 MSVC runtime DLL + zayıf sonuç uyarısı + TR→EN sözlük 253 terim/morfoloji · Q2 atıfsız cevap uyarısı + `ret_mi` bağlam düzeltmesi (s046 ve ac002 yeniden `KOVAN-native`) + paylaşım filtresi **yalnız `acik`** (26 eser / 19.752 chunk; 113 eser dışarıda) + Linux CI konteynerinde **1021 test OK (21 skip)** (Q2 dalı; Q1'in +14 testi sonrası güncel ağaçta Windows tam suite **1035 test OK / 1 skip**) · Q3 kalan 4 bozuk-OCR kitabı yeniden OCR (maine-ident + barfoot + diebel + luukkonen; 778 sayfa) → `_all` **87.953** · lexical 139,1 MB · graf **119.739 / 90.184** · **117.096 kart** · kalibrasyon yine örtüştü → 0,33 · sınav seti 75: **44/50 · 0,858 · 25/25 · HATA-LLM 0/75** (ret 0) · gerileme 30/30 native, 0 ret/hata, beklenen kitap 25/30 (`docs/ocr5_kalan_4_2026-12-24.md`, `docs/duzeltme_paket_2026-12-24.md`, `docs/duzeltme_denetim_2026-12-24.md`, `docs/olcum.md` §12)
- [x] **Panel araç modu + korpus indirme + kaynak geçmişi (2026-12-25):** şifre/oturum anahtarı denetimi şimdilik KAPALI (`SIFRE_DENETIMI_ACIK = False`; `KOVAN_PANEL_SIFRE=1` ile eski 401 döner) · RAM "undefined" hatası düzeltildi; RAM ve sanal bellek (commit) **yüzde + GB + bar** · süreç başına anlık CPU % · `kaynak_gecmisi.jsonl` (20 sn'de bir; son 60 dk özeti: CPU/RAM/sanal/GPU ort–max + süreç başına RAM ort/max, CPU %, CPU süresi, RAM·dk) · **Korpuslar**: `korpus_paketi.py` + panel bölümü → `SKILL.md` + `<slug>-korpus/` zip (aero-control açık 26 eser/19.752 chunk/4.525 kart → 25,98 MB; makine-ogrenmesi 6 eser → 0,68 MB) · testler: test_panel 38 OK + test_korpus_paketi 8 OK (`docs/korpus_paketi.md`, `docs/panel.md`)
- [x] **D2 graf + Dalga 6–7 + paket v4 (2026-12-25 akşam):** **20 açık eserin grafı** (19 eser/4.591 + OCR5 maine-ident 150 = 4.717 pencere; `extract_state` **17.457** = tüm chunk'lar) → temiz graf **162.111/123.583**, kanıt→sayfa %92,6, kart **158.065** (kart→sayfa %78,5), manifest `counts` 26 / 19.752 / 47.009 / 36.915 / 48.069, `local_counts` 139 / 87.953 / 162.111 / 123.583 / 158.065 (`docs/graf20_acik_2026-12-25.md`) · Dalga 6: **43/50 (0,86) · 0,854 · 24/25** (o006 ret imzası: "12.5" ondalık noktası) → `ret_mi` ondalık-nokta düzeltmesi (`ac59048`; 3 kalıp `(?:[^.]|\.(?=\d))`; 121 test OK; Dalga 6'da tek flip o006, önceki setler 0) → **Dalga 7: 44/50 (0,88) · sadakat 0,83 · doğru ret 24/25 (o009: dürüst ret, hakem 3,5/5 — 2. tur rr 0,107→0,371 oynaklığı) · HATA-LLM 0/75 · uydurma 1 (o009) · atıfsız 0**; gerileme 30/30 native, beklenen kaynak 25/30 (`docs/olcum.md` §13–§14) · korpus `aero-control` D2 sonrası tazelendi (45.494 kart · 37,82 MB) · **paket v4**: `aero-control-acik-20261225` (6,1 GB; 26 eser · 19.752 chunk · 45.494 kart; 626 sn) · `aero-control-acik-cuda-20261225` (9,6 GB; 918 sn) · `aero-control-yerel-20261225` (7,0 GB; 139 eser · 87.953 chunk · 158.065 kart; 693 sn) — `--dogrula` TAMAM, 9 MSVC DLL, `_sifre_iz_tara` 0, BASLAT "CPU hızlı mod"/"GPU (CUDA)"
- [x] **ret_mi D8 + Dalga 8 + denetçi hakem geçişi (2026-12-26):** `51aec3d` — `ret_mi` kapsam-dışı ret girişi (`bilgi uzay… dışında`, `korpus… dışında`) + "ancak … karşılıyor/cevaplıyor/yanıtlıyor/açıklıyor" karşıtlığı (s043 korunur; Dalga 7 JSON'unda tek flip o009; 123 test OK) → **Dalga 8: 44/50 (0,88) · sadakat 0,848 (4,24; JSON özet 0,851) · doğru ret 24/25 (o015: G-karttaki A380-100 262 ft'den ≈79,9 m türetilmiş yanıt, hakem 5/5 → otomatik uydurma; o009 artık `KOVAN-ret` ✓) · HATA-LLM 0/75 · atıfsız 0 · cevaplanabilir ret 0**; denetçi istemiyle ikinci hakem geçişi (51 cevap): 0,851→0,845 (4,255→4,226; 16/51 satır fark, 7 yukarı 9 aşağı; sadakatsiz 0 her iki istemde) — aynı modelin ayrı oturumu, bağımsız model değil; gerileme: 30/30 native (ac002 2. tur), 0 ret/hata, 1 geçersiz atıf uyarısı (xtra14: `[K1, Örnek 7-2]` → yanlış pozitif `[K7]`), beklenen kaynak 25/30; `uzman_kontrolu_20.md` taze; kalibrasyon yine örtüştü → 0,33 (`esik_kalibrasyon_dalga8_ortusuk.json|md`); `docs/olcum.md` §15 · **D8b (`28131d6`):** `atif_denetle` kelime sınırı düzeltmesi (`(?<!\w)([KG])\s*(\d+)`; 123 test OK) → gerileme teyidi 30/30 native, 0 geçersiz atıf / 0 uyarı (xtra14 `[K7]` uyarısı kalktı); sınav/kalibrasyon yeniden koşulmadı (sınavda geçersiz atıf 0)
- [x] **Paket v5 (2026-12-26):** `aero-control-acik-20261226` (6,1 GB · 6.234,3 MB; 23 kontrol) · `aero-control-acik-cuda-20261226` (9,6 GB · 9.811,9 MB; 23 kontrol) · `aero-control-yerel-20261226` (7,0 GB · 7.145,0 MB; 22 kontrol) — D2 verisi (47.009/36.915/45.494 · yerel 162.111/123.583/158.065) + D8 `ret_mi` + `atif_denetle` düzeltmeleri paket kodunda doğrulandı; `_sifre_iz_tara` üçünde 0, 9 MSVC DLL, `__pycache__`/log 0; BASLAT "Eser: 26 · Chunk: 19.752 · CPU hızlı mod" / "GPU (CUDA)"; süreler (makine yüküyle): acik 2182 sn · yerel 1775 sn · cuda 1811 sn; v4 paketleri `_arsiv_20261225_v4\` altında (`docs/tasinabilir_paket.md`)
- [x] **Paket v6 (2026-12-28):** `aero-control-acik-20261228` (6,1 GB · 6.234,3 MB; 23 kontrol; 415 sn) · `aero-control-acik-cuda-20261228` (9,6 GB · 9.811,9 MB; 23 kontrol; 1319 sn) · `aero-control-yerel-20261228` (7,0 GB · 7.145,0 MB; 22 kontrol; 508 sn) — D9 çeviri önbelleği + D8 `ret_mi` + `atif_denetle` paket kodunda doğrulandı; `_sifre_iz_tara` üçünde 0, 9 MSVC DLL, `__pycache__`/log 0; veri D2 sonrası (47.009/36.915/45.494 · yerel 162.111/123.583/158.065); v5 paketleri `_arsiv_20261226_v5\` altında (`docs/tasinabilir_paket.md`)
- [x] **D9 — çeviri önbelleği: 2. tur determinizmi (2026-12-28):** `88ffb65` — `ceviri_terimleri(q)` sorgu başına `outputs/cache/ceviri_onbellek.json`'dan (sha256(soru) → terimler; `query.cache` açıkken; hata önbelleklenmez; 500 kayıt; cevap önbelleğinden ayrı dosya) → aynı sorunun LLM çevirisi bir kez örneklenir (ilki ~4–6 sn, sonrakiler ~0,0 sn). Aynı soru üç ardışık çağrıda üç farklı terim listesi veriyordu (ac002: cascade/cascaded, velocity/airspeed/bandwidth…); artık `ikinci_tur` iki ardışık çağrıda **aynı terimler + aynı hits/rr** (`introduction-to-uav-systems 0,9121 / 0,83 / 0,668`; 1. tur rr 0,1928 → 2. tur). Soğuk cevap önbelleği temizliğinde `ceviri_onbellek.json` korunur. `TestCeviriOnbellek` 3 test; `test_cevap_hatti + test_ret_kalite + test_paket_modu` 120 OK (`docs/olcum.md` §16, `docs/gece_raporu.md` §30)
- [x] **"Her Şeyi Çek" güncellemesi (29 Ara 2026 — D27–D38, 5 ajan):** lisans etiketi bilgi amaçlı (D27; kara liste/DRM/paywall/captcha değişmedi) · varsayılan **21 adaptör** (5 yeni: OAPEN/DOAB, Wikisource, Figshare, Dryad, OSF) + toplu ithalat (`toplu|url|klasor`) · kapsam varsayılanı **`tum`** (3 petek: aero-control 139 · gizli-latent-iletisim 26 · difuzyon-modelleri 169 = **334 eser**) · H18/cevap filtreleri kalktı (graf/kart/cevap 334/334) · kart kapısı `graph_sig` · convert parçalı (`--convert-parca`) + aşama rc≠0 + otonom `--stages` · panel köprüsü 17–19 kaynak · veri göçü `scripts/goc_kapsam_tum.py` (önce `--dry-run`; `_bak` yedeği + lead onayı; sayılar Dalga C'de `analiz_5ajan/UYGULAMA_SONUCU.md`) · dokümanlar: `docs/lisans_bilgi_karari.md`, `docs/kaynak_toplama.md` §17, `docs/toplama_otonom.md` §11
- [ ] **Kalan açıklar:** görsel tasvir kapalı (8.169 görsel) · uzman kontrolü ≥20 cevap (insan; `uzman_kontrolu_20.md` Dalga 8 ile taze) · git geçmişindeki eski sabit parola + yerel `.env` parola değişimi (kullanıcı kararı) · ~~otomatik ret ölçütü o009 tipi~~ → **D8 kuralıyla kapandı** (`51aec3d`; Dalga 8'de o009 `KOVAN-ret` ✓) · **2. tur oynaklığı — retrieval tarafı D9 çeviri önbelleğiyle sabitlenir** (`88ffb65`: ısınmış `ceviri_onbellek.json` ile ikinci-tur terimleri/rr tekrarlı koşularda aynı); kalan: ilk çeviri hâlâ LLM örneklemesi (soğuk ilk koşu), cevap metni LLM örneklemesi (soğuk cevap önbelleği) ve OOD'da sınırdaki vakalar (Dalga 8: o015 G-karttan türetilmiş yanıt, hakem 5/5 → otomatik "uydurma"; doğru ret 24↔25 oynayabiliyor) · **bağımsız hakem modeli için dış uç** (`KOVAN_HAKEM_URL`/`KOVAN_HAKEM_API_KEY`/`KOVAN_HAKEM_MODEL`; denetçi istemi aynı modelin ayrı oturumu — bağımsız model değil) · ~~`atif_denetle` kelime sınırı~~ → **D8b ile kapandı** (`28131d6`: `(?<!\w)([KG])\s*(\d+)`; D8b gerilemesinde 0 geçersiz atıf / 0 uyarı, xtra14 uyarısı kalktı) · barfoot/diebel/luukkonen (kişisel/belirsiz) yerel OCR'lı, graf/kart dışı · GitHub CI ✅ (son koşular `succeeded`; Linux konteynerinde 1021 OK / 21 skip; Windows tam suite **1059 OK / 1 skip** — final main `322ca13`, 236,2 sn; önceki 1056 OK `2f2df8e`))
- [x] **Naval OCR tamamlandı:** `marker_dilimli.py` (dilimli OCR) → 420 sayfa, 944 KB md, **362 chunk**; graf 2.333 varlık / 2.365 ilişki (`docs/naval_ocr.md`)
- [ ] *(ertelendi — karar günlüğü D17-D20)* Kaldıraç 2/4, GraphRAG yarışı, LightRAG külliyat genişletme

## Lisans

[MIT](LICENSE) — © 2026 Emin Ali Okonukoğlu

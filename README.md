# KOVAN — Taşınabilir Uzman Bilgi Tabanı Motoru

![License: MIT](https://img.shields.io/badge/Lisans-MIT-green.svg)
![Python](https://img.shields.io/badge/Python-3.11-blue.svg)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux-lightgrey.svg)
![Status](https://img.shields.io/badge/Durum-%C3%87al%C4%B1%C5%9F%C4%B1yor-brightgreen.svg)

**Farklı alanlarda ("petek"), en iyi yöntemlerle taşınabilir bilgi tabanları oluşturmak.**
Uzman kitaplarını içeren bir bilgi alanını; doğrulanmış korpus → Markdown → vektör indeks +
bilgi grafiği → **alıntılı cevap veren hibrit retrieval motoru**na dönüştürür.

İlk petek: **`aero-control`** — uçuş kontrolü ve uçuş dinamiği (UAV odaklı), **90 eserle**
(87 PDF + 3 md; 25.965 PDF sayfası) canlı olarak kanıtlandı; ikinci petek **`makine-ogrenmesi`** (6 arXiv makalesi)
ile taşınabilirlik kanıtı.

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
1. Vektör arama (bge-m3) + çapraz-encoder rerank (bge-reranker-v2-m3; chunk 700 kar / 350 adım pencerelerle taranır, skor = pencere max'ı)
2. En iyi rerank skoru ≥ **etkin eşik** → **KOVAN native**: sayfa kanıtlı, `[K1..K5]` alıntılı cevap (`KOVAN_RR_ESIK` env > `outputs/logs/esik_kalibrasyon.json` > 0,15; aero-control **0,33**, makine-ogrenmesi **0,03**)
3. Skor < etkin eşik → **LightRAG fallback**: graf-topluluk sentezi (OpenAI-uyumlu shim üzerinden)
4. İkisi de boşsa → **dürüst red** ("kaynaklarda yok") — halüsinasyon kapısı

## Kanıtlı Sonuçlar (aero-control peteği)

| Katman | Ölçüm | Doğrulama |
|--------|-------|-----------|
| Korpus | **90 eser** — 87 doğrulanmış PDF / 25.965 sayfa + 3 md-kökenli eser | SHA256 örnekleme; DRM/yanlış eşleşmeler `rejected\` altında ayrı; 44 açık erişimli PDF 3 dalgada eklendi (`korpus_genisletme*.md`); naval OCR 420 s. (`docs/naval_ocr.md`) |
| Vektör indeks | **56.050 chunk × 1024** (90 eser, **90/90 sayfa/blok işaretli**, tam metin meta, **chunk v2: her chunk ≤1200 kar**) | md↔indeks 90/90 uyum; `_all` tekil (56.286 − 236 kopya); meta 57,0 MB · npy 218,9 MB |
| Kapsam (her şeyi işle) | **166 uzantı** (`metin_donustur.DESTEKLENEN` 150 + `.pdf .py` + 14 arşiv: `.zip .tar .tar.gz .tgz .tar.bz2 .tbz2 .tbz .tar.xz .txz .gz .bz2 .xz .7z .rar`) + repo klasörü + arşivler + görseller + medya + bilinmeyen (ikili katalog) | ofis (xlsx/xlsm/xls/ods/pptx/ppt/csv/tsv/html/epub/ipynb: **yorum, grafik, gömülü görsel + alt metin + tasvir, veri doğrulama, koşullu biçim, TR sayı biçimi, pivot özeti, chartEx, SmartArt, ODS formül**), **eski Office `.doc/.ppt/.xls` → Office COM ile modern hatta** (Word/PowerPoint/Excel; Windows + Office kuruluysa otomatik, `KOVAN_MSOFFICE_COM=0` kapatır; yoksa `.xls` calamine, `.doc/.ppt` ikili katalog), DOCX (**OMML denklemi, izlenen silme, görsel→dosya+tasvir**), RTF (**vurgu + tablo**), genel metin (≤2400 blok), `.py` AST + **modül kodu**, repo, **arşiv: `.zip/.tar/.tar.gz/.tgz/.tar.bz2/.tbz2/.tbz/.tar.xz/.txz/.gz/.bz2/.xz/.7z/.rar` + iç içe 3 seviye + arşiv içi belgeler**, görseller (model API'siyle Türkçe tasvir; **HEIC/HEIF/AVIF, GIF çok kare**), **medya (ffprobe + faster-whisper transkripsiyon, `kind:"media"`)**; PDF native'de **pdfplumber tabloları + pypdf gömülü görselleri**; `_desteklenmeyen` kalktı; ayrıntı: `docs/ofis_donustur.md` · `docs/ms_office_com.md` · `docs/docx_donustur.md` · `docs/pdf_yapi.md` · `docs/medya_donustur.md` · `docs/grinder.md` · `docs/gorsel_donustur.md` · `docs/duzeltme_dogrulama_8_2026-12-23.md` |
| Lexical arama | **FTS5 `index/lexical.sqlite`** (56.050 chunk, 89,6 MB) — `search` **0,30 sn** (önce 12,2 sn) | `scripts/lexical_indeks.py`; `space_pack` otomatik tazeler; db yoksa eski BM25 fallback |
| Bilgi grafiği | **120.330 varlık / 91.314 ilişki** (90 eser, %100 kanonik tip) | 14.066 `kind=book` penceresinden kanıt sütunlu çıkarım + `graf_norm` (mevcut graf `book` pencerelerinden; 8. tur: `GRAF_KINDS` binary hariç tüm içerik türleri — `KOVAN_GRAF_KINDS=book` eski davranış) |
| Kanıt→sayfa | **91.314 kenar → %89,3 sayfa eşleşmesi** (81.534; `index/edge_pages.tsv`) | `kanit_sayfa.py`; `entity` çıktısı `kitap s.N` gösterir |
| Fact-cards (Kaldıraç 3) | **117.631 varlık kartı × 1024d float16** (229,7 MB) | tüm varlıklar kapsanır; kart→sayfa `cards.pages.tsv` (91.381 satır, %77,7) |
| Altın soru eval | **30/30 atıflı doğru · 29 native + 1 fallback · 0 RED · 0 hata** (medyan 17,3 sn/soru; 90 eserli korpus; etkin eşik **0,33**) | `outputs/testler/faz1_kabul_30.md` · `docs/faz1_kabul_30.md` |
| **İkinci petek** (`makine-ogrenmesi`) | 6 arXiv makalesi → **83 chunk · 926 varlık · 868 ilişki · 857 kart**; eval **10 soru: 6 native + 4 LightRAG-fallback, 0 RED** | `docs/ikinci_petek_kaniti.md` · `docs/ikinci_petek_eval.md` |
| Motor yarışı | KOVAN native ↔ LightRAG: **ikisi de 3/3** | tamamlayıcı motorlar analizi (`docs/motor_yarisi_analiz.md`) |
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

# 3) Testler (708 test; GPU'sız koşar; Windows'a özel COM/7z testleri diğer platformda skip; CI: .github/workflows/ci.yml)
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

# 9) Panel — hafif yerel arayüz (kuyruk + kaynaklar + çıktılar + her tür yükleme; stdlib HTTP)
python scripts/kovan_panel.py --space spaces/aero-control --port 8090   # http://127.0.0.1:8090/
#    H11: yalnız 127.0.0.1/localhost Host+Origin (yabancı → 403); /api/* oturum anahtarı ister (HTML'e
#    gömülü; X-Kovan-Anahtar başlığı / ?anahtar= / çerez; yoksa 401); varsayılan 200 MB yükleme sınırı
#    (--max-boyut MB / KOVAN_PANEL_MAX_BOYUT_MB → 413); yarım gelen yükleme 400 + dosya silinir (docs/panel.md)
```

**Devir teslim:** Space klasörünü (en az `cleaned/`, `index/` meta+jsonl+kartlar, `outputs/logs/graph_*_clean.jsonl`,
kök dosyalar) verdiğinizde alıcı agent `SPACE_GUIDE.md` → `space_explore.py` akışıyla GPU'suz gezebilir;
her komut varsayılan ~1200 token bütçesiyle sınırlıdır (`--max-tokens N` ile değiştirilir/kısılır). GPU'lu soru-cevap için runtime'daki
`ask_kovan.py`/`hybrid_ask.py` gerekir (bkz. `docs/space_paketi.md`).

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
│   ├── kovan_panel.py    # hafif yerel arayüz (stdlib HTTP: kuyruk + kaynaklar + çıktılar + yükleme; H11 güvenlik)
│   ├── sinav_eval.py     # H6 sınav seti ölçücüsü: doğru kaynak + sadakat + doğru ret (ham cevaplarla JSON/MD)
│   └── hakem_puanla.py   # H6 hakem (ikinci model/istem) sadakat puanı 0-5
├── eval/           # ayar_seti.yaml (eşik ayarı) · sinav_seti.yaml (ölçüm; Dalga 3) · questions.yaml (eski 30, gerileme)
├── tests/          # unittest — 708 test (GPU'sız koşar; Windows'a özel COM/7z testleri diğer platformda skip)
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
| [`docs/faz1_kabul_30.md`](docs/faz1_kabul_30.md) | **Faz 1 kabul (30 soru): 30/30 atıflı doğru** · 29 native + 1 fallback · 0 RED |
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
| [`docs/olcum.md`](docs/olcum.md) | **H6 ölçüm düzeni:** ayar seti ↔ sınav seti ayrımı, üç puan (doğru kaynak · sadakat · doğru ret), hakem (ikinci model/istem), `sinav_eval.py` / `hakem_puanla.py`, CI, uzman kontrolü (≥20 cevap — insan, açık iş); H4/H11/H14/H6 kabul çıktıları |
| [`docs/sinav_seti.md`](docs/sinav_seti.md) | **Sınav seti (`eval/sinav_seti.yaml`):** 50 cevaplanabilir + 25 cevapsiz, 32 eser, kalıcı slug kuralı, nasıl üretildi, sayılar; **ayar seti (`eval/ayar_seti.yaml`)** 28 + 22 |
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

## Yol Haritası

- [x] Graf kapsamını **46/46 kitaba** tamamlamak (11.803 chunk → 88.000 varlık / 65.873 ilişki)
- [x] **Faz 1 kabul:** 10 soruluk altın set → **10/10 atıflı doğru** (hedef ≥7/10) · **30 soruluk genişletilmiş set → 30/30** (29 native + 1 fallback, 0 RED; 60 kitaplık korpusta)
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
- [ ] Korpusu 100 eser planına ulaştırmak — **90/100** (Johnson/Prouty, Kailath, Angelov için açık kopya yok — kanıtlı)
- [x] **7. tur — Chunk v2 + her şeyi işle + görsel + FTS5 (2026-12-23):** `MAX_CHARS 1200` (24.216 → **56.286 chunk**, `_all` 56.050; max 1.200; içerik kaybı 0) · kapsam **141 uzantı** + repo + `.zip` + **görseller (model API'siyle ayrıntılı Türkçe tasvir, `kind:"image"`)** + bilinmeyen (ikili katalog) — `_desteklenmeyen` kalktı · `gorsel_donustur.py` · `lexical_indeks.py` (FTS5; `search` 12,2 → 0,30 sn) · reranker pencere 700/350 → eşik **0,33** · eval **30/30** · **515 test** (`docs/veri_kapsami_7_2026-12-23.md`)
- [x] **8. tur — İçerik bütünlüğü düzeltmeleri (8 ajan + C1–C4 + ekler, 2026-12-23):** ofis (xlsx yorum BUG, grafik, gömülü görseller + alt metin + tasvir, 50k/200 kırpma raporu, satır sınırından bölme, merged başlık, ODS formül → Excel sözdizimi, başlıksız slayt, ipynb PNG, EPUB/HTML görselleri; C1: veri doğrulama, koşullu biçim, sütun genişliği, TR sayı biçimleri, pivot özeti, chartEx, SmartArt) · **C4: eski Office `.doc/.ppt/.xls` → Office COM köprüsü** (`ms_office_com.py`; `.xls` formülleri dahil; `KOVAN_MSOFFICE_COM=0` kapatır; yoksa calamine/ikili katalog) · DOCX (OMML denklem, izlenen silme, görsel→dosya+tasvir, `engine` meta) + **RTF (vurgu + tablo)** + metin hattı (≤2400 blok, eksik 8 uzantı, medya atlama) · PDF (pdfplumber tabloları, pypdf gömülü görselleri + tasvir, `--ocr-zorla`, `--bozuklari-dene`) · Python `## Modül kodu` · `space_explore read --parca N` · `books` tam tür adı · `stats` lexical satırı · arşivler (`.zip/.tar/.tar.gz/.tgz/.tar.bz2/.tbz2/.tbz/.tar.xz/.txz/.gz/.bz2/.xz/.7z/.rar`, iç içe 3 seviye, arşiv içi belgeler `sources/raw/<slug>__…`) · `GRAF_KINDS` genişletme (binary hariç tüm içerik türleri; `KOVAN_GRAF_KINDS`) · medya (`medya_donustur.py`: ffprobe + faster-whisper transkripsiyon, `kind:"media"`) · HEIC/HEIF/AVIF + GIF çok kare · **708 test** (`docs/duzeltme_dogrulama_8_2026-12-23.md`)
- [ ] **8. tur kalanları:** 5 bozuk kitabın OCR'ı — **4/5 bitti** (`adaptive-control` 12:58, `aeroelasticity` 13:13, `aircraft-flight-dynamics-and-control` 13:40, `nonlinear-systems` 13:58; yedek `outputs/logs/_bak_bozuk_ocr_20261223_120952/`), `optimal-state-estimation` (372 s.) sürüyor → sonrası veri hattı (yeniden gömme/indeks/graf/kart/kalibrasyon/eval) · 85 native PDF'in toplu yeniden dönüşümü (gece işi; komutlar `docs/pdf_yapi.md`) · native PDF denklemleri (`--ocr-zorla`; F3) · 4. seviye arşiv · varsayılan whisper `small` modeli ilk indirme (~460 MB) · Office COM yoksa `.doc/.ppt/.xls` eski davranış (ikili katalog / calamine) · tree-sitter çok dil (P1-1) · çağrı grafiği / toc onarımı / kart kanıtı (P1)
- [x] **Hibrit eşik otomatik kalibrasyonu:** `esik_kalibrasyon.py` (in-domain 30 + OOD 25 sorgu) → öneri **0.12**, güvenli aralık [0.0569, 0.2551]; `hybrid_ask` etkin eşiği `env > kalibrasyon json > 0.15` önceliğiyle okur; 21 test
- [x] **`kaynak_yer` doğrulaması:** 24 OK · 6 düzeltildi · 0 açık (ac002, xtra2, xtra3 yeni 14 kitapla çözüldü)
- [ ] `kaynak_yer` insan onayı (otomatik doğrulama tamam; insan onayı sütunu boş) · eval setini 30→50 soruya büyütme
- [x] **H4/H11/H14/H6 (Dalga 1, 2026-12-23):** `requirements.txt` `--extra-index-url https://download.pytorch.org/whl/cu126` + eksik ofis/medya pinleri (temiz dry-run: 202 paket; `kur_kovan.py --kur --kuru`) · panel güvenliği (Host/Origin 403, oturum anahtarı 401, 200 MB 413, yarım yükleme 400+sil; 29 test) · `test_medya` süre eşitliği yok (3/3 koşu OK) · `eval/ayar_seti.yaml` (28+22; eşik ayarı) + `eval/sinav_seti.yaml` (50+25; ölçüm; 32 eser) · `scripts/sinav_eval.py` (üç puan) + `scripts/hakem_puanla.py` · `.github/workflows/ci.yml` (`docs/olcum.md`, `docs/sinav_seti.md`)
- [ ] **Dalga 3 ölçümü:** sınav seti gerçek LLM ile (`sinav_eval.py` + hakem) → ham cevaplar + `docs/olcum.md` sonuçları; ≥20 cevabın uzman (insan) kontrolü — açık iş
- [x] **Naval OCR tamamlandı:** `marker_dilimli.py` (dilimli OCR) → 420 sayfa, 944 KB md, **362 chunk**; graf 2.333 varlık / 2.365 ilişki (`docs/naval_ocr.md`)
- [ ] *(ertelendi — karar günlüğü D17-D20)* Kaldıraç 2/4, GraphRAG yarışı, LightRAG külliyat genişletme

## Lisans

[MIT](LICENSE) — © 2026 Emin Ali Okonukoğlu

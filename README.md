# KOVAN — Taşınabilir Uzman Bilgi Tabanı Motoru

![License: MIT](https://img.shields.io/badge/Lisans-MIT-green.svg)
![Python](https://img.shields.io/badge/Python-3.11-blue.svg)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux-lightgrey.svg)
![Status](https://img.shields.io/badge/Durum-%C3%87al%C4%B1%C5%9F%C4%B1yor-brightgreen.svg)

**Farklı alanlarda ("petek"), en iyi yöntemlerle taşınabilir bilgi tabanları oluşturmak.**
Uzman kitaplarını içeren bir bilgi alanını; doğrulanmış korpus → Markdown → vektör indeks +
bilgi grafiği → **alıntılı cevap veren hibrit retrieval motoru**na dönüştürür.

İlk petek: **`aero-control`** — uçuş kontrolü ve uçuş dinamiği (UAV odaklı), 72 kitapla
(69 PDF + 3 md) canlı olarak kanıtlandı; ikinci petek **`makine-ogrenmesi`** (6 arXiv makalesi)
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
1. Vektör arama (bge-m3) + çapraz-encoder rerank (bge-reranker-v2-m3)
2. En iyi rerank skoru ≥ 0.15 → **KOVAN native**: sayfa kanıtlı, `[K1..K5]` alıntılı cevap
3. Skor < 0.15 → **LightRAG fallback**: graf-topluluk sentezi (OpenAI-uyumlu shim üzerinden)
4. İkisi de boşsa → **dürüst red** ("kaynaklarda yok") — halüsinasyon kapısı

## Kanıtlı Sonuçlar (aero-control peteği)

| Katman | Ölçüm | Doğrulama |
|--------|-------|-----------|
| Korpus | **72 kitap** — 69 doğrulanmış PDF / 25.688 sayfa + 3 md-kökenli kitap | SHA256 örnekleme; DRM/yanlış eşleşmeler `rejected\` altında ayrı; 26 açık erişimli PDF 2 dalgada eklendi (`korpus_genisletme*.md`) |
| Vektör indeks | **23.616 chunk × 1024** (72 kitap, **72/72 sayfa işaretli**, 0 sayfasız) | md↔indeks 72/72 birebir uyum; birebir kopyalar `_all`'da düşürülür |
| Bilgi grafiği | **116.171 varlık / 87.283 ilişki** (72/72 kitap, %100 kanonik tip) | 13.639 chunk'dan kanıt sütunlu çıkarım + `graf_norm` |
| Kanıt→sayfa | **87.283 kenar → %89,0 sayfa eşleşmesi** (77.708; `index/edge_pages.tsv`) | `kanit_sayfa.py`; `entity` çıktısı `kitap s.N` gösterir |
| Fact-cards (Kaldıraç 3) | **113.588 varlık kartı × 1024d float16** (222 MB) | tüm varlıklar kapsanır; kart→sayfa `cards.pages.tsv` (87.846 satır, %76,8) |
| Altın soru eval | **30/30 atıflı doğru · 29 native + 1 fallback · 0 RED · 0 hata** (medyan 21,7 sn/soru; 72 kitaplık korpus; etkin eşik **0,12**) | `outputs/testler/faz1_kabul_30.md` · `docs/faz1_kabul_30.md` |
| **İkinci petek** (`makine-ogrenmesi`) | 6 arXiv makalesi → **83 chunk · 926 varlık · 868 ilişki · 857 kart**; eval **10 soru: 6 native + 4 LightRAG-fallback, 0 RED** | `docs/ikinci_petek_kaniti.md` · `docs/ikinci_petek_eval.md` |
| Motor yarışı | KOVAN native ↔ LightRAG: **ikisi de 3/3** | tamamlayıcı motorlar analizi (`docs/motor_yarisi_analiz.md`) |
| LLM maliyeti | **0** (harness kanalı, 15 paralel / 0 hata) | `docs/hiz_kalibrasyon.md` |

## Hızlı Başlangıç

Tüm scriptler kök, model ve cihaz kararlarını `scripts/kovan_paths.py` üzerinden alır;
makineye özel gömülü yol yoktur. Komutlar Windows ve Linux'ta aynıdır.

```bash
# 1) Ortam (CUDA'lı torch ayrıca kurulur; bkz. .env.example)
python -m venv .venv
# Windows: .venv\Scripts\activate        Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
# GPU (opsiyonel): pip install torch --index-url https://download.pytorch.org/whl/cu126

# 2) Yapılandırma ve modeller
python scripts/kur_kovan.py --env       # runtime/.env yoksa .env.example'dan kopyalar
python scripts/kur_kovan.py --models    # eksik bge-m3 + bge-reranker-v2-m3'ü indirir
python scripts/kur_kovan.py --check     # Python, paketler, GPU/CPU, modeller, .env, petek -> PASS/WARN/FAIL

# 3) Testler (torch gerektirmez)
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

Model snapshot yolları hash'e sabitlenmez: `KOVAN_MODELS_DIR`/`HF_HOME` altındaki
`hub/models--*--*/snapshots/*` glob ile bulunur (öncelik `refs/main`). GPU yoksa
embedding/reranker CPU'da çalışır (yavaş ama çalışır); `marker_runner` cihazı
`TORCH_DEVICE` ile alt sürece geçirir.

**LLM kanalı:** `.env` içindeki `KOVAN_GATEWAY_URL` / `KOVAN_GATEWAY_USER` /
`KOVAN_GATEWAY_PASSWORD` (ivmeX harness Basic auth; örn. Desktop `server_start.bat` →
`ivme serve --port 4096`, şifre `test123`). Adres cevapsız kalır veya 401/403 dönerse
`kovan_llm.KovanLLM` `~/.local/state/ivmex/service.json` (`{"url","password"}`) gibi
ivmeX servis dosyalarından çalışan gateway'i **otomatik keşfeder** (özel yol:
`KOVAN_IVME_SERVICE_JSON`). Model, harness'ın varsayılan modelidir
(2026-12-21: `genel/deepseek`; KovanLLM model seçmez).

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
python scripts/marker_runner.py                   # PDF -> sayfa-işaretli Markdown
python scripts/metin_donustur.py                  # .txt/.md/.docx -> sayfa-işaretli Markdown

# 5) İndeksler
python scripts/build_vector_index.py              # bge-m3 embedding (resume'lu)
python scripts/batch_extract.py --workers 12      # ontology-constrained graf çıkarımı
python scripts/graf_norm.py                       # tip kanonikleştirme
python scripts/build_fact_cards.py                # Kaldıraç 3: graf → varlık kartları + embedding
python scripts/kanit_sayfa.py spaces/aero-control # graf kenarı → sayfa eşlemesi (index/edge_pages.tsv)
python scripts/kart_sayfa.py spaces/aero-control  # kart → sayfa önerileri (index/fact_cards/cards.pages.tsv)

# 6) Cevap
python scripts/ask_kovan.py "Phugoid modunun karakteristik özellikleri nelerdir?"
python scripts/hybrid_ask.py --eval               # 30 altın soru + otomatik fallback (etkin eşik: kalibrasyon)

# 7) Öğütücü — inbox'a atılan PDF/txt/md/docx dosyalarını kesintisiz işler (intake→...→kart→paket)
python scripts/kovan_grind.py --space spaces/aero-control --inbox gelen --watch --poll 60
python scripts/kovan_grind.py --space spaces/aero-control --once --skip-cards
python scripts/kovan_grind.py --space spaces/aero-control --status

# 8) Space paketi + GPU'suz agent gezgini (stdlib; torch/numpy gerekmez)
python scripts/space_pack.py spaces/aero-control           # manifest/space_map/toc/entity_index/SPACE_GUIDE
python scripts/space_explore.py spaces/aero-control overview
python scripts/space_explore.py spaces/aero-control search "phugoid mode" --k 5
python scripts/space_explore.py spaces/aero-control card "Phugoid"
python scripts/space_explore.py spaces/aero-control read flight-dynamics-principles 174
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
│   ├── kovan_grind.py    # öğütücü orkestratörü (inbox → vektör → graf → kart → paket)
│   ├── metin_donustur.py # .txt/.md/.docx → sayfa-işaretli Markdown (stdlib)
│   ├── kanit_sayfa.py    # graf kenarı → sayfa eşlemesi (edge_pages.tsv)
│   ├── kart_sayfa.py     # kart → sayfa önerileri (cards.pages.tsv)
│   ├── olcek_bench.py    # ölçek benchmark'ı (brute-force / mmap / LanceDB)
│   ├── ram_analizi.py    # sistem RAM anlık görüntüsü + kaynak bazlı dağılım (psutil)
│   ├── space_pack.py     # space paketi (manifest, harita, TOC, varlık indeksi, rehber)
│   └── space_explore.py  # GPU'suz agent gezgini (overview/search/card/entity/read…)
├── tests/          # unittest (torch gerektirmez): portabilite, düzeltmeler, öğütücü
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
| [`docs/esik_kalibrasyon.md`](docs/esik_kalibrasyon.md) | Hibrit rr eşiği otomatik kalibrasyonu: in-domain 30 + OOD 25 → öneri 0.12, güvenli aralık [0.057, 0.255] |
| [`docs/olcek_notu.md`](docs/olcek_notu.md) | Ölçek benchmark'ı: brute-force / mmap / LanceDB IVF-PQ + 500k projeksiyonu |
| [`docs/ram_analizi.md`](docs/ram_analizi.md) | Sistem RAM analizi: kaynak bazlı dağılım, KOVAN bileşen profili, kurallar (`scripts/ram_analizi.py`) |
| [`docs/korpus_genisletme.md`](docs/korpus_genisletme.md) | Korpus genişletme 1. dalga: 14 yeni açık erişimli PDF + eksik başlık araştırması |
| [`docs/korpus_genisletme_2.md`](docs/korpus_genisletme_2.md) | Korpus genişletme 2. dalga: 12 kısa açık erişimli PDF (276 sayfa; NASA NTRS + arXiv) |
| [`docs/korpus_ogutme_2026-12-21.md`](docs/korpus_ogutme_2026-12-21.md) | 14 PDF'in öğütücüyle işlenmesi: 46 → 60 kitap, aşama süreleri, retry'lar, öncesi/sonrası |
| [`docs/korpus_ogutme_2_2026-12-22.md`](docs/korpus_ogutme_2_2026-12-22.md) | 2. dalga öğütme: 12 PDF → 60 → **72 kitap**, aşama süreleri, retry'lar, naval OCR notu |
| [`docs/grinder.md`](docs/grinder.md) | Öğütücü (`kovan_grind.py`): aşamalar, çoklu format, kilit, `--watch`, hata izolasyonu |
| [`docs/space_paketi.md`](docs/space_paketi.md) | Space paketi + agent gezgini: şemalar, taşıma, token bütçesi |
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
- [ ] Korpusu 100 eser planına ulaştırmak — **72/100** (Johnson/Prouty, Kailath, Angelov için açık kopya yok — kanıtlı)
- [x] **Hibrit eşik otomatik kalibrasyonu:** `esik_kalibrasyon.py` (in-domain 30 + OOD 25 sorgu) → öneri **0.12**, güvenli aralık [0.0569, 0.2551]; `hybrid_ask` etkin eşiği `env > kalibrasyon json > 0.15` önceliğiyle okur; 21 test
- [x] **`kaynak_yer` doğrulaması:** 24 OK · 6 düzeltildi · 0 açık (ac002, xtra2, xtra3 yeni 14 kitapla çözüldü)
- [ ] `kaynak_yer` insan onayı (otomatik doğrulama tamam; insan onayı sütunu boş) · eval setini 30→50 soruya büyütme
- [ ] Kısmi içerikli `aerodynamics-for-naval-aviators` (PDF 420 s. → md ~42 s.)
- [ ] *(ertelendi — karar günlüğü D17-D20)* Kaldıraç 2/4, GraphRAG yarışı, LightRAG külliyat genişletme

## Lisans

[MIT](LICENSE) — © 2026 Emin Ali Okonukoğlu

# KOVAN — Taşınabilir Uzman Bilgi Tabanı Motoru

![License: MIT](https://img.shields.io/badge/Lisans-MIT-green.svg)
![Python](https://img.shields.io/badge/Python-3.11-blue.svg)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux-lightgrey.svg)
![Status](https://img.shields.io/badge/Durum-%C3%87al%C4%B1%C5%9F%C4%B1yor-brightgreen.svg)

**Farklı alanlarda ("petek"), en iyi yöntemlerle taşınabilir bilgi tabanları oluşturmak.**
Uzman kitaplarını içeren bir bilgi alanını; doğrulanmış korpus → Markdown → vektör indeks +
bilgi grafiği → **alıntılı cevap veren hibrit retrieval motoru**na dönüştürür.

İlk petek: **`aero-control`** — uçuş kontrolü ve uçuş dinamiği (UAV odaklı), 40+ klasik
ders kitabıyla canlı olarak kanıtlandı.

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
| Korpus | **46 kitap** — 43 doğrulanmış PDF / 24.177 sayfa + 3 md-kökenli kitap | SHA256 örnekleme; DRM/yanlış eşleşmeler `rejected\` altında ayrı |
| Vektör indeks | **22.477 chunk × 1024** (46 kitap) | md↔indeks 46/46 birebir uyum |
| Bilgi grafiği | **88.000 varlık / 65.873 ilişki** (46/46 kitap, %100 kanonik tip) | 11.803 chunk'dan kanıt sütunlu çıkarım + `graf_norm` |
| Fact-cards (Kaldıraç 3) | **82.947 varlık kartı × 1024d** | 8/8 native yanıt [G#] kartlarını kullandı |
| Altın soru eval | **10/10 atıflı doğru · 2/10 fallback · 0 RED** (kabul kriteri ≥7/10) | `outputs/testler/faz1_kabul.md` |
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

Model snapshot yolları hash'e sabitlenmez: `KOVAN_MODELS_DIR`/`HF_HOME` altındaki
`hub/models--*--*/snapshots/*` glob ile bulunur (öncelik `refs/main`). GPU yoksa
embedding/reranker CPU'da çalışır (yavaş ama çalışır); `marker_runner` cihazı
`TORCH_DEVICE` ile alt sürece geçirir.

```bash
# 4) Korpus hattı
python scripts/pdf_bul_ve_indir.py --archive      # archive.org API ile aday toplama
python scripts/verify_corpus.py                   # SHA256 + sahtelik denetimi
python scripts/marker_runner.py                   # PDF -> sayfa-işaretli Markdown

# 5) İndeksler
python scripts/build_vector_index.py              # bge-m3 embedding (resume'lu)
python scripts/batch_extract.py --workers 12      # ontology-constrained graf çıkarımı
python scripts/graf_norm.py                       # tip kanonikleştirme
python scripts/build_fact_cards.py                # Kaldıraç 3: graf → varlık kartları + embedding

# 6) Cevap
python scripts/ask_kovan.py "Phugoid modunun karakteristik özellikleri nelerdir?"
python scripts/hybrid_ask.py --eval               # 10 altın soru + otomatik fallback

# 7) Öğütücü — inbox'a atılan PDF'leri kesintisiz işler (intake→...→kart→paket)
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
| [`docs/faz1_kabul.md`](docs/faz1_kabul.md) | Faz 1 kabul koşusu: 10 altın soru, 10/10 atıflı doğru |
| [`docs/grinder.md`](docs/grinder.md) | Öğütücü (`kovan_grind.py`): aşamalar, kilit, `--watch`, hata izolasyonu |
| [`docs/space_paketi.md`](docs/space_paketi.md) | Space paketi + agent gezgini: şemalar, taşıma, token bütçesi |
| [`docs/sistem_denetimi_2026-12-21.md`](docs/sistem_denetimi_2026-12-21.md) | Vizyon uyum denetimi + boşluk listesi (P1-P4) + canlı test bulguları |

## Yol Haritası

- [x] Graf kapsamını **46/46 kitaba** tamamlamak (11.803 chunk → 88.000 varlık / 65.873 ilişki)
- [x] **Faz 1 kabul:** 10 soruluk altın set → **10/10 atıflı doğru** (hedef ≥7/10)
- [x] **Kaldıraç 3 fact-cards** (82.947 kart) + **persona wiring**
- [x] **P1 — Taşınabilirlik + kurulum:** `kovan_paths.py`, `kur_kovan.py`, gömülü yol yok, CPU fallback, `tests/`
- [x] **P2 — Öğütücü:** `kovan_grind.py` (inbox → intake → verify → convert → vector → graph → norm → cards → pack; `--watch`, kilit, hata izolasyonu)
- [x] **P3 — Space paketi + agent gezgini:** `space_pack.py` (manifest, space_map, toc, entity_index, SPACE_GUIDE) + `space_explore.py` (GPU'suz, token bütçeli)
- [ ] P4 küçükler: RED imza listesi, 1.264 sayfasız chunk, sayfa referanslı kart/kanıt eşlemesi, yetim/kartsız varlıklar
- [ ] Korpusu 100 eser planına ulaştırmak (archive.org turu sürdürülebilir; 3 başlık için açılabilir kopya aranıyor)
- [ ] Hibrit yönlendiriciyi otomatik eşik-kalibrasyonuyla bağlamak
- [ ] İkinci petek (aday: robottik/havacılık dışı alan) ile taşınabilirlik kanıtı
- [ ] *(ertelendi — karar günlüğü D17-D20)* Kaldıraç 2/4, GraphRAG yarışı, LightRAG külliyat genişletme

## Lisans

[MIT](LICENSE) — © 2026 Emin Ali Okonukoğlu

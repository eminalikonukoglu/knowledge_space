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

```bash
# 1) Ortam (CUDA'lı torch ayrıca kurulur; bkz. .env.example)
python -m venv .venv && pip install -r requirements.txt

# 2) Yapılandırma
cp .env.example .env    # LLM kanalı + model yollarını girin

# 3) Korpus hattı
python scripts/pdf_bul_ve_indir.py --archive      # archive.org API ile aday toplama
python scripts/verify_corpus.py                   # SHA256 + sahtelik denetimi
python scripts/marker_runner.py                   # PDF -> sayfa-işaretli Markdown

# 4) İndeksler
python scripts/build_vector_index.py              # bge-m3 embedding (resume'lu)
python scripts/batch_extract.py --workers 12      # ontology-constrained graf çıkarımı
python scripts/graf_norm.py                       # tip kanonikleştirme
python scripts/build_fact_cards.py                # Kaldıraç 3: graf → varlık kartları + embedding

# 5) Cevap
python scripts/ask_kovan.py "Phugoid modunun karakteristik özellikleri nelerdir?"
python scripts/hybrid_ask.py --eval               # 6 altın soru + otomatik fallback
```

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
├── scripts/        # tüm koşucular (toplama→denetim→dönüşüm→indeks→graf→cevap)
├── templates/      # yeni petek şablonları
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

## Yol Haritası

- [x] Graf kapsamını **46/46 kitaba** tamamlamak (11.803 chunk → 88.000 varlık / 65.873 ilişki)
- [x] **Faz 1 kabul:** 10 soruluk altın set → **10/10 atıflı doğru** (hedef ≥7/10)
- [x] **Kaldıraç 3 fact-cards** (82.947 kart) + **persona wiring**
- [ ] Korpusu 100 eser planına ulaştırmak (archive.org turu sürdürülebilir; 3 başlık için açılabilir kopya aranıyor)
- [ ] Hibrit yönlendiriciyi otomatik eşik-kalibrasyonuyla bağlamak
- [ ] İkinci petek (aday: robottik/havacılık dışı alan) ile taşınabilirlik kanıtı
- [ ] *(ertelendi — karar günlüğü D17-D20)* Kaldıraç 2/4, GraphRAG yarışı, LightRAG külliyat genişletme

## Lisans

[MIT](LICENSE) — © 2026 Emin Ali Okonukoğlu

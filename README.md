# KOVAN Runtime — Derli Toplu Repo Kökü

> Tek giriş noktası. Plan & karar günlüğü: `..\knowledge_space_plan.md`

## Klasör Haritası

| Yol | Ne | Fiziksel yer |
|-----|----|--------------|
| `scripts\` | Tüm koşucular (kalibrasyon, PDF hattı, provider keşif) | burada (repo) |
| `D:\kovan\shared\ingest\` | Çalıştırma noktası (junction → repo scripts\) | junction |
| `spaces\` | Petek verisi (raw/cleaned/index/outputs) | **junction → D:\kovan\spaces** (Faz-B) |
| `templates\` | Yeni petek şablonları (config, persona, ontoloji, manifest, eval) | burada |
| `venv\` | Python 3.11 sanal ortamı | **junction → D:\kovan\.venv** |
| `models\` | bge-m3 + reranker ağırlıkları | **junction → D:\kovan\models** |
| `outputs\logs\` · `outputs\raporlar\` | Tüm koşu çıktıları buraya birikir | burada |
| `docs\` | Üretilen raporlar (hız kalibrasyonu vb.) | burada |
| `.env` | API bağlantısı (şablon: `.env.example`) | burada (git dışı!) |
| `requirements.txt` | Donmuş bağımlılık listesi | burada |

**Kural:** Kod + şablon + doküman = repo (burada). Büyük ikili veri (venv,
model ağırlıkları, ham PDF cache'i, indeks artefaktları) = D: diski, üstünden
junction görülür. Repoya `.gitignore` ile dışlanır.

## Hızlı Komutlar

```bash
# Paket kurulumunu yeniden üret (yeni makine):
uv venv --python 3.11 && uv pip install -r requirements.txt
# (torch özel: uv pip install --index-url https://download.pytorch.org/whl/cu126 torch==2.7.1+cu126)

# Eşzamanlılık kalibrasyonu (API anahtarı gerekir):
scripts\calibrate_concurrency.py    → docs\hiz_kalibrasyon.md

# PDF korpus toplama (duman: --limit 3 · tur-devam: --retry-failed):
scripts\pdf_bul_ve_indir.py        → outputs\raporlar\pdf_toplama_raporu.md

# Korpus bütünlük denetimi (SHA256 kopya + derin-örnekleme sahtelik taraması):
scripts\verify_corpus.py           → outputs\raporlar\korpus_denetim.md

# Hibrit toplu PDF→Markdown (dijital: pypdf saniyeler · tarama: Marker/GPU):
scripts\marker_runner.py           → cleaned\<kitap>\<kitap>.md

# Tam korpus vektör indeksi (bge-m3, kitap-başına resume) + altın soru testi:
scripts\build_vector_index.py      → index\vector\ + outputs\testler\retrieval_full.md

# API'siz küçük smoke (5 kitap):
scripts\retrieval_smoke.py         → outputs\testler\retrieval_smoke.md

# Canlı sistem raporu:
scripts\sistem_durumu.py           → outputs\raporlar\sistem_durumu.md

# Faz-B migrasyon (koşular susunca, dry-run: --apply'siz):
scripts\migrate_faz_b.py --apply
```

## Faz Durumu (canlı — 2026-12-18 sabah)

- [x] Faz 0: iskelet, venv, şablonlar, kalibrasyon scripti
- [x] Petek #1: `spaces\aero-control` (uçuş kontrol & dinamiği) — config+ontoloji+persona+eval hazır
- [x] torch 2.7.1+cu126 + bge-m3 + reranker: GPU sağlık testleri OK
- [x] Korpus: **44 doğrulanmış PDF / 24.800+ sayfa** (SHA256 + derin örnekleme; 42 reddedilen: 17 DRM/EBX + 25 yanlış eşleşme/kapalı PDF)
- [x] 44 kitap Markdown'a dönüştürüldü (`cleaned\`, sayfa işaretli)
- [x] **LLM kanalı: ivmeX harness üzerinden GLM-5.3-Flash — cost 0, 15 paralel / 0 hata** (`docs\api_kesif.md` + `kovan_llm.py`)
- [x] Tam korpus vektör indeksi: **21.574 chunk × 1024** (resume'lu) → `index\vector\`
- [x] Bilgi grafiği: **29.037 varlık / 22.178 ilişki** (14 kitap; ontology-constrained batch çıkarım, `graf_norm` kanonikleştirme)
- [x] Uçtan uca cevap hattı: `ask_kovan.py` (arama→rerank→alıntılı cevap) + halüsinasyon kapısı kanıtı (`outputs\testler\cevap_raporu.md`)
- [x] Faz 2 motor yarışı (ilk ölçüm): KOVAN native vs LightRAG — **iki motor 3/3**; karar: hibrit yönlendirici (`docs\motor_yarisi_analiz.md`); LightRAG shim-üzerinden (5 kitap + hedefli pencereler)
- [x] Faz-B junction migrasyonu ✓: `runtime\spaces` → `D:\kovan\spaces`, `D:\kovan\shared\ingest` → repo `scripts\` (ingest_bak yedeği saklı)
- [ ] 100/100 eser taraması kalan boşluklar (archive.org --archive turu sürdürülebilir)
- [ ] Hibrit yönlendirici üretim entegrasyonu (rerank-eşikli fallback) + 6 soruluk tam eval koşusu

## Script Envanteri

| Script | Görev |
|--------|-------|
| `pdf_bul_ve_indir.py` | jina-DDG arama → indirme → sayfa doğrulama → oran filtresi; `pdf_durum.csv` resume |
| `verify_corpus.py` | SHA256 kopya tespiti + çok-sayfa benzerlik denetimi → `rejected\` |
| `marker_runner.py` | dijital PDF: pypdfium2/pypdf; tarama: Marker (Surya OCR, GPU) |
| `retrieval_smoke.py` | 5-kitaplık küçük vektör arama testi |
| `build_vector_index.py` | tam korpus embedding + altın soru toplu testi |
| `sistem_durumu.py` | korpus + dönüşüm + katman sağlığı canlı raporu |
| `batch_extract.py` | (API bekliyor) toplu varlık/ilişki çıkarımı |
| `calibrate_concurrency.py` | (API bekliyor) eşzamanlılık rampa testi |
| `migrate_faz_b.py` | repo tekilleştirme junction'ları |
| `discover_provider.py` | provider/port keşfi |

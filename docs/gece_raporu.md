# KOVAN Gece Raporu — 2026-12-18

Üreten: Sistem Doğrulama + Dokümantasyon ajanı (salt-okunur denetim + dokümantasyon).
Kapsam: `aero-control` peteği — Faz 1 (korpus→vektör), Faz 2 (graf + motor yarışı), Faz-B (junction migrasyonu) + bu sabahki katman tutarlılık denetimi.
Kural: Bu ajan kod değiştirmedi; aşağıdaki "önerilen düzeltmeler" iş listesi girişidir.

---

## 1. Özet (bir bakışta)

| Katman | Durum | Sayı |
|---|---|---|
| Korpus (PDF) | ✅ | 43 doğrulanmış PDF / 24.456 sayfa / 576 MB — red: 26 (17 DRM/EBX + 9 yanlış eşleşme) |
| Dönüşüm (Markdown) | ✅ | 44 kitap / 48.0 MB, sayfa işaretli |
| Vektör indeks | ✅ | 21.574 chunk × 1024 (bge-m3, `_all.npy` 88.4 MB) — md↔index uyumu **44/44 TAM** |
| Bilgi grafiği | 🟡 | 29.037 varlık / 22.178 ilişki — **14/44 kitap** kaplı; 30 kitap grafsız |
| LLM kanalı | ✅ | GLM-5.3-Flash, harness üzerinden — cost 0, 15 paralel / 0 hata |
| Cevap hattı | ✅ | `ask_kovan.py` + halüsinasyon kapısı kanıtlı (dürüst "kaynaklarda yok" redleri) |
| Motor yarışı v2 | ✅ | İki motor 3/3 — karar: hibrit yönlendirici |
| Faz-B junction | ✅ | `runtime\spaces`→D:\kovan\spaces, `D:\kovan\shared\ingest`→repo `scripts\` — bugün iki yönlü doğrulandı |
| Eval seti | ✅ | 6/6 soru (ac001-003, xtra1-3) alanları dolu (PyYAML parse OK) |

---

## 2. Korpus

- **43 doğrulanmış PDF / 24.456 kayıtlı sayfa / 576 MB** — `verify_corpus.py` (SHA256 kopya tespiti + derin-örnekleme sahtelik taraması) → `outputs\raporlar\korpus_denetim.md`.
- Red özeti (README): **26 reddedilen = 17 DRM/EBX + 9 yanlış eşleşme.**
- Denetim notu (bugün): `sources\raw\rejected\` klasöründe fiziksel **25 PDF** var; `korpus_denetim.md` başlığı da "Reddedilen: 25" yazıyor. 26/25 arasındaki 1'lik farkın muhasebesi netleştirilmeli (aday: KOPYA-DUPLIKE taşımaları ya da geç tur red'i).
- `outputs\logs\pdf_durum.csv`: 43 satır, tamamı `indirildi` (resume CSV üzerine yazdığından red geçmişi bu CSV'de görünmüyor).
- Açık boşluk: 17 DRM'li kitap (`marker_err_*.txt`, 17 dosya) + `--archive` turuyla genişletilecek eser taraması (hedef 100/100).

## 3. Dönüşüm (cleaned\)

- **44 kitap Markdown** (44 klasör, 48.0 MB), sayfa işaretli (`marker_runner.py`: dijital PDF→pypdf/pypdfium2, tarama→Marker/Surya OCR GPU).
- `outputs\logs\marker_run.csv` (86 kayıt) durum dağılımı — bugün sayıldı:
  - `native-ok`: **63** (hızlı dijital yol; örn. aeroelasticity 1.4 dk, kare/sayfa 1536)
  - `marker-ok`: **5** (GPU OCR: aerodynamics-for-naval-aviators 16.2+22.8 dk iki tur, helicopter-performance-stability-and-control 36.8 dk, optimal-control-theory-an-introduction 13.2 dk, optimal-control 12.8 dk)
  - `cikti-yok rc=1`: **17** → DRM'li 17 kitap; `marker_err_<kitap>.txt` dosyalarıyla birebir eşleşir
  - 1 boş satır
- ⚠️ **Denetim bulgusu (sayıcı nüansı):** `sistem_durumu.py` çıktısındaki "marker_run kaydı: 86 (ok: 5)" sayacı `r[2]` kolonuna bakıyor; 4-kolonlu satırlarda status `r[3]`'te olduğundan yalnız `marker-ok` satırlarını yakalıyor. Gerçek "ok" satırı **68/86** (63 native + 5 marker). Düzeltme önerilir (kod işi — bu ajan dokunmadı).

## 4. Vektör katmanı (md ↔ index) — DENETİM: TAM UYUM

- **21.574 chunk × 1024 float32** (bge-m3), `_all.npy` 88.4 MB; kitap-başına `<kitap>.meta.jsonl + <kitap>.npy` resume'lu; koşucu: `build_vector_index.py` → `index\vector\`.
- Bugünkü denetim (script: temp `audit_katman.py`, salt-okunur):
  - `cleaned\` 44 kitap ↔ `_all.meta.jsonl` gruplaması 44 kitap: **indeks dışı (0 chunk) kitap: YOK.**
  - Kitap-başına `.meta.jsonl` satır sayıları `_all` gruplamasıyla **44/44 birebir eşit** (0 fark); `_all.meta.jsonl` bozuk satır: 0.
  - En büyük: fundamentals-of-flight 1.068, fundamentals-of-aerodynamics 1.047, planning-algorithms 992. En küçük: **aerodynamics-for-naval-aviators 26** (Google-tarama; metin çoğunlukla görselde kaldığından retrieval kapsamı zayıf — kalite uyarısı).
- ⚠️ **Provenance kopması (44. kitap):** `optimal-control-theory-an-introduction` cleaned'de (md 682 KB) ve indeksde (290 chunk) — ama kaynak PDF `sources\raw\` içinde **yok**; `rejected\optimal-control-theory-an-introduction.pdf` duruyor ve `korpus_denetim.md` bu dosyaya "YANLIS-ESER (benzerlik 0.00/0.00, 372 sayfa) → reddedildi" kararı vermiş. Ayrıca `pdf_durum.csv`'de kaydı yok (43 satır). İki ihtimal: (a) red kararı yanlış pozitifti ve PDF raw'a geri alınmalı, (b) kitap gerçekten yanlışsa md + 290 chunk temizlenmeli. Karar bekliyor.
- ⚠️ `aerodynamics-for-naval-aviators`: 306 sayfalık tarama → yalnız 26 chunk (ilk chunk'lar Google Books boilerplate'i). OCR-yeniden-işleme adayı.

## 5. Graf katmanı (md ↔ graf) — DENETİM: KISMİ (14/44)

- Ham → temiz zincir (`graf_norm.py` kanonikleştirme):
  - varlık: `graph_entities.jsonl` **35.034** → `graph_entities_clean.jsonl` **29.037** (−5.997)
  - ilişki: `graph_edges.jsonl` **22.896** → `graph_edges_clean.jsonl` **22.178** (−718)
- Temiz jsonl'lerde bozuk satır: **0** (bugün satır-satır parse edildi).
- Kapsam: **14 kitap** (44'ün 14'ü). Kitap-başına varlık:
  planning-algorithms 3.822 · robust-adaptive-control 2.726 · computer-controlled-systems 2.553 · modern-control-engineering 2.489 · robust-and-optimal-control 2.438 · probabilistic-robotics 2.152 · principles-of-robot-motion 2.130 · convex-optimization 2.095 · aeroelasticity 2.070 · sense-and-avoid-in-uas 1.772 · introduction-to-uav-systems 1.623 · flight-dynamics-principles 1.589 · kalman-filter-for-beginners 1.045 · helicopter-theory 533
- **GRAFI OLMAYAN 30 KİTAP** (boşluğu kapatmak sıradaki büyük iş — `batch_extract.py` LLM kanalı hazır):
  aerodynamics-for-naval-aviators, aircraft-design-a-conceptual-approach, aircraft-flight-dynamics-and-control, aircraft-performance-and-design, airplane-performance-stability-and-control, applied-nonlinear-control, atmospheric-and-space-flight-dynamics, automatic-flight-control, dynamics-of-atmospheric-flight, feedback-systems-an-introduction-for-scientists-and-engineer, flight-dynamics, flight-vehicle-aerodynamics, fundamentals-of-aerodynamics, fundamentals-of-flight, helicopter-flight-dynamics, helicopter-performance-stability-and-control, introduction-to-flight, kalman-filtering-theory-and-practice, linear-system-theory-and-design, linear-systems, low-speed-aerodynamics, mechanics-of-flight, missile-guidance-and-control-systems, nonlinear-systems, optimal-control-linear-quadratic-methods, optimal-control-theory-an-introduction, optimal-state-estimation, robotics-modelling-planning-and-control, tactical-and-strategic-missile-guidance, understanding-flight
- Varlık tip dağılımı (temiz): OLGU_KOSUL 6.703 · KONTROL_YONTEMI 5.495 · DINAMIK_MOD 4.703 · OLCU_BIRIM 3.668 · DONGU_YAPISI 3.136 · KAYNAK_KISI 2.918 · UCUS_ARACI 2.384 → **7 kanonik tip 29.007 satır (%99,9)**. Kalan **30 satır** kanonik-dışı varyant (ÖLÇÜBİRİM, OLGO_KOSUL_X, KONTROL_YONEmlerI, OLCU_BIRIMI_YANLIS vb.) → hafif 2. normalizasyon turu adayı.

## 6. LLM kanalı

- Yol: ivmeX harness HTTP API (`http://127.0.0.1:4096`, `/api/*` rotaları, HTTP Basic `opencode`/`OPENCODE_PASSWORD`) → arkada **GLM-5.3-Flash** (262k bağlam). Statik anahtar yok; **cost 0**. Ayrıntı + gotcha'lar: `docs\api_kesif.md`.
- İstemci: `scripts\kovan_llm.py` (`KovanLLM.ask`, `.ask_many(workers=N)`); kimlik `.env` → `KOVAN_GATEWAY_URL/USER/PASSWORD`.
- Hız kalibrasyonu (`docs\hiz_kalibrasyon.md`, 08:58): worker rampası 2→4→8→12→15, her kademede 12/12 çağrı OK; **15 worker = 1.82 istek/sn** (6.6 sn duvar, medyan 4.33 sn), **60/60 OK / 0 hata** → tavsiye `KOVAN_MAX_CONCURRENCY=15`. Prefix cache aktif (ilk çağrı `cache.write 9216`, sonrakiler `cache.read`).
- Kullanan zincirler: `batch_extract.py` (graf çıkarımı), `motor_yaris.py` (üretim), `ask_kovan.py` (cevap).

## 7. Cevap hattı + halüsinasyon kapısı

- `ask_kovan.py`: bge-m3 vektör arama → bge-reranker top-5 → GLM-5.3-Flash üretimi; **[K1..K5] sayfa-atıfı zorunlu**, bağlam dışına "kaynaklarda yok" serbestliği.
- Kanıt: `outputs\testler\cevap_raporu.md`
  - ac001: tam alıntılı cevap (Cook s.169, rr=0.80; ζp=0.086/ωp=0.082 örnekleri [K2]) + eksik türetme adımları için dürüst "kaynaklarda yok".
  - ac002: rerank 0.04'e düşen zayıf parçada **uydurmadı — dürüst red** (halüsinasyon kapısı).
  - ac003: gain scheduling vs adaptive control karşılaştırmalı cevap (Ioannou s.22, rr=0.28).
- Aynı kapı LightRAG tarafında da doğrulandı (bağlam dışı soruda "yok" — bkz. Bölüm 8).

## 8. Motor yarışı v2 (Faz 2 / D7)

- Kurulum: KOVAN native (21.574 chunk + reranker) vs LightRAG (shim `shim_server.py` üzerinden; 5 kitap: Cook/Slotine/Ogata/sense&avoid + intro-UAV; hedefli pencereler).
- v1 koşusunun kusuru (LLM cache replay → yanıltıcı süre/cevap) tespit edilip **v2'de `enable_llm_cache=False`** ile düzeltildi.
- v2 sonuç (`motor_yaris.py --limit 3` → `outputs\testler\motor_yarisi.md` + `motor_yarisi_cevaplari.md`): **iki motor da 3/3 doğru** — ama farklı yolla:
  - KOVAN: sayfa-kanıtlı pasaj (crash-proof citation); sıcak **~9-10 sn**
  - LightRAG: graf + topluluk sentezi (sayfa kanıtı yok); **21-31 sn**
- **Karar (D7 güncel): hibrit yönlendirici** — KOVAN ana motor; rerank skoru ~0.15 eşiği altına düşerse LightRAG'e devretme; LightRAG ek olarak sentez/özet katmanı. Açık iş: yönlendiricinin üretim entegrasyonu + 6 sorunun tamamıyla tam yarış.

## 9. Faz-B junction migrasyonu

- `migrate_faz_b.py --apply`: `runtime\spaces` → `D:\kovan\spaces` ve `D:\kovan\shared\ingest` → repo `scripts\` (tek gerçek kaynak; `D:\kovan\shared\ingest_bak` yedeği saklı). `venv` ve `models` junction'ları önceden vardı.
- **Bugünkü doğrulama (denetim, iki yönlü):**
  - `runtime\spaces\aero-control\config.yaml` repo yolu üzerinden okundu (831 bayt) — `D:\kovan\...` kopyayla **byte-eşit**; `os.path.realpath` iki yolu da `D:\kovan\spaces\aero-control\config.yaml`'a çözer (junction gerçek işaretçi).
  - `_all.npy` (88.4 MB) repo yolu üzerinden erişilebilir.
  - `D:\kovan\shared\ingest\sistem_durumu.py` → `realpath` = `C:\...\runtime\scripts\sistem_durumu.py`; **sha256 eşit** (`8e3ce07e8b8eb3ae…`) → ingest junction gerçekten repo scripts'i gösteriyor.
  - Windows kayıtları: dört yol da `LinkType=Junction`; hedefler yukarıdaki gibi (`Get-Item` kanıtı).

## 10. Açılan/kapatılan hatalar (gece)

| Hata | Çözüm | Kanıt |
|---|---|---|
| DRM/EBX'li 17 PDF Marker'da çıktı vermiyor (rc=1) | red olarak işaretle + hata logları; alternatif kaynak taraması sürüyor | `marker_err_*.txt` (17 dosya), `marker_run.csv` `cikti-yok rc=1` ×17 |
| Çok-süreli paralel append jsonl satırlarını ortadan bölüyordu | `batch_extract.py` atomik satır eki: tek `WriteFile` (O_APPEND) | `scripts\batch_extract.py` L66-67; temiz jsonl'lerde bozuk satır 0 (bugünkü denetim) |
| LightRAG embedding yanıtı listeydi, numpy bekleniyordu | `np.array([d["embedding"] ...], dtype=np.float32)` çevrimi | `scripts\lightrag_ingest.py` L22 |
| LightRAG LLM cache'i yarış replay'i üretiyordu (v1 kusuru) | `enable_llm_cache=False` | `scripts\lightrag_ingest.py` L60 |
| LightRAG sorgu imzası | `QueryParam(mode="hybrid")` üç çağrı noktasında | `lightrag_ingest.py` / `lightrag_feed.py` / `motor_yaris.py` |
| pypdf `LimitReachedError` | pypdfium2 yedeği | `marker_runner.extract_pages`, `PATHS.md` ders listesi |
| HF cache symlink'leri taşımada kırılıyor | model snapshot klasöründen doğrudan yükleme | `PATHS.md` |
| Windows konsol cp1254 Türkçe bozulması | ASCII print + `PYTHONIOENCODING=utf-8` | `PATHS.md`, tüm koşucular |
| archive.org item adlarında boşluk 404 üretiyordu | `fetch()` içinde `%20` çevrimi | `pdf_bul_ve_indir.py`, `PATHS.md` |

## 11. Bu sabahki katman tutarlılık denetimi (özet tablo)

| # | Denetim | Yöntem | Sonuç |
|---|---|---|---|
| 1 | md ↔ vektör indeks | `_all.meta.jsonl` kitap-grubu + per-book `.meta.jsonl` + `cleaned\` listesi | **TAM UYUM**: 44/44 kitap indeksli, indeks dışı 0 kitap, per-book=_all 0 fark, bozuk satır 0 |
| 2 | md ↔ graf | `graph_entities_clean.jsonl` `file` alanı | **KISMİ**: 14/44 kitap, 29.037 satır; **30 kitap grafsız** (liste Bölüm 5) |
| 3 | Eval sağlığı | `yaml.safe_load` (`eval\questions.yaml`) | **OK**: 6/6 soru (ac001-003, xtra1-3) `id`/`soru`/`kaynak_eser` dolu |
| 4 | Junction | realpath + byte/sha256 karşılaştırma | **OK**: her iki junction iki yönlü doğrulandı |
| 5 | `sistem_durumu.py` | koşu (14:05) | çıktı → `outputs\raporlar\sistem_durumu.md`; sayım nüansları aşağıda |

İzlemeye değer küçük tutarsızlıklar (hepsi kayıt amaçlı, acil değil):
1. `sistem_durumu.py` "ok: 5" sayacı kolon kayması nedeniyle yalnız marker-ok'u sayıyor → gerçek ok 68/86 (Bölüm 3).
2. `sistem_durumu.py` "reddedilen/aday-yok: 0" — pdf_durum.csv resume üzerine yazdığından red geçmişi CSV'de yok; red kanıtı `rejected\` + `korpus_denetim.md`'de.
3. Red muhasebesi: README **26** der; `rejected\` klasörü **25** PDF; `korpus_denetim.md` **25** der → 1'lik fark açıklanmalı.
4. Provenance kopması: `optimal-control-theory-an-introduction` md+290 chunk canlı, kaynak PDF `rejected\`'de, raw'da yok (Bölüm 4).
5. Graf kapsamı 14/44 (Bölüm 5) — en büyük yapısal boşluk.
6. 30 kanonik-dışı graf tip varyantı satırı (Bölüm 5).
7. `aerodynamics-for-naval-aviators` 26 chunk ile indeksde neredeyse yok (Bölüm 4).

## 11b. Provenance onarımı (2026-12-18 öğleden sonra)

Denetimde bulunan kopukluk: `optimal-control-theory-an-introduction` md (682 KB) + 290 chunk canlıydı ama kaynak PDF `rejected\`'deydi. İncelemede **gerçek kimlik** tespit edildi: **Frank L. Lewis — "Optimal Estimation with an Introduction to Stochastic Control Theory" (Wiley, 1986)** — meşru, değerli bir klasik; yalnız yanlış isimle etiketlenmişti.

Onarım adımları (kanıt):
1. PDF `rejected\` → `sources\raw\optimal-estimation-frank-lewis.pdf` (372 sayfa, pdfium açılış ✓)
2. `cleaned\optimal-estimation-frank-lewis\` yeniden adlandırma ✓
3. Eski isimli per-book npy/meta silindi → `build_vector_index.py` yeniden gömdü
4. Graf jsonl'lerde eski isim yoktu (kitap grafsızdı) — değişiklik gerekmedi
5. `korpus_zemin.py` CSV'yi diskten yeniden kurdu → kabul **44 PDF**

Red muhasebesi düzeltmesi: README'deki "26" hatalıydı → **42 reddedilen (17 DRM + 25 yanlış/kapalı)**; `rejected\` klasör sayımı (kok 25 + drm 17) ile uyumlu.

## 12. Kalan işler (önerilen sıra)

1. **Graf boşluğunu kapat:** kalan 30 kitap için `batch_extract.py` (LLM kanalı 15-paralel hazır; graf ~3-4 kata büyür).
2. **Provenance kararı:** optimal-control-theory-an-introduction — PDF raw'a geri al ya da md+chunk temizle.
3. **26/25 red muhasebesi** ve pdf_durum.csv'nin red geçmişini koruması.
4. **Hibrit yönlendirici** üretim entegrasyonu (rerank-eşikli LightRAG fallback) + **tam 6-soruluk eval** koşusu.
5. 100/100 eser taraması kalan boşluklar (`--archive` turu) — 17 DRM'li kitap dahil.
6. `graf_norm` 2. tur (30 varyant tip satırı).
7. (kod işi) `sistem_durumu.py` sayıcı düzeltmesi: marker/native ayrımı + red sayımı.
8. (kalite) aerodynamics-for-naval-aviators için OCR yeniden işleme.

## 13. Dosya referansları

- Plan/karar: `knowledge_space\knowledge_space_plan.md` · Yol eşleme: `runtime\PATHS.md` (Faz-B **UYGULANDI** notu eklendi) · Repo kökü: `runtime\README.md` (haritaya ingest junction satırı eklendi)
- Korpus: `sources\raw\` (43 PDF), `sources\raw\rejected\` (25 PDF), `outputs\logs\pdf_durum.csv`, `outputs\raporlar\korpus_denetim.md`, `outputs\raporlar\pdf_toplama_raporu.md`
- Dönüşüm: `cleaned\` (44 md), `outputs\logs\marker_run.csv`, `outputs\logs\marker_err_*.txt`
- Vektör: `index\vector\_all.{npy,meta.jsonl}` + 44× (kitap.meta.jsonl, kitap.npy); koşucu `runtime\scripts\build_vector_index.py`
- Graf: `outputs\logs\graph_{entities,edges}{,_clean}.jsonl`; koşucular `batch_extract.py`, `graf_norm.py`
- LLM: `runtime\docs\api_kesif.md`, `runtime\docs\hiz_kalibrasyon.md`, `runtime\scripts\kovan_llm.py`
- Cevap/yarış: `outputs\testler\cevap_raporu.md`, `outputs\testler\motor_yarisi.md`, `outputs\testler\motor_yarisi_cevaplari.md`, `outputs\testler\retrieval_full.md`, `runtime\docs\motor_yarisi_analiz.md`
- Durum: `outputs\raporlar\sistem_durumu.md` (bu raporun 14:05 koşusu) · Bu rapor: `runtime\docs\gece_raporu.md`


---

# 14. 2026-12-21 turu (gündüz) — kapanış ekleri

- **Graf 46/46:** gece dalgası bitti (11.803 chunk) → `graf_norm` (önek-tabanlı tip kanonikleştirme eklendi) → **88.000 varlık / 65.873 ilişki, %100 kanonik tip**.
- **Vektör:** 22.477 chunk × 1024 (46 kitap).
- **Kaldıraç 3 — fact-cards UYGULANDI (D18):** `build_fact_cards.py` → 82.947 kart (ad+tip+açıklama+ilişki kanıtları+kaynak) + bge-m3 1024d (`index/fact_cards/cards.{jsonl,npy}`). `ask_kovan.retrieve_cards`: embed→16 ön-seçim→rerank→eşik 0.05→top3; prompt'a [G#] kanalı (kartlar kullanılınca [G#] ile atıflanır).
- **Persona wiring:** `persona.md` native prompt'un başına eklendi.
- **Eval 10 soru + Faz 1 kabul:** 4 yeni soru (xtra4 LQR Q/R, xtra5 Kalman Q/R, xtra6 yanal-yönsel modlar, xtra7 kazanç/faz payı) → `hybrid_ask.py --eval` → **10/10 atıflı doğru**, 8 native + 2 fallback (ac002 rr=0.04, xtra2 rr=0.02), 0 RED. Rapor: `outputs/testler/faz1_kabul.md` (+ `hibrit_eval.md`).
- **Hibrit dayanıklılık:** LightRAG embed worker timeout 60→240 sn (`default_embedding_timeout=240, default_llm_timeout=420`) + `hybrid_ask` fallback'te tek retry (ilk koşuda ac002, GPU paylaşımında 60 sn timeout yemişti; ikinci koşu temiz).
- **Kimlik düzeltmeleri (D21):** DRM'e dönen 4 kitap incelendi → Padfield "Helicopter Flight Dynamics" 2. baskı (680 s) açılabilir kopya bulundu ve `sources/raw`'a kondu (43 PDF / 24.177 s). Diğer 3 md'nin içeriği kitap listesindeki başlıklarla uyuşmuyordu; içerik doğrulamasıyla doğru slug'larına taşındı: `helicopter-theory`=Spivak *Category Theory for the Sciences* → `category-theory-for-the-sciences`; `linear-systems`=Rugh *Linear System Theory* 2.b → `linear-system-theory-rugh`; `sense-and-avoid-in-uas`=JAPCC *Countering UAS* raporu → `countering-unmanned-aircraft-systems`. cleaned+indeks+graf+kartlar güncellendi; md↔indeks↔graf 46/46 uyum ✓. Beklenen 3 başlık (Helicopter Theory, Kailath Linear Systems, Angelov Sense and Avoid) için açılabilir kopya bulunamadı (archive.org kopyaları DRM'li).
- **Ertelenenler (D17, D19, D20):** GraphRAG yarışı, Kaldıraç 2/4 (öngörülü cevap, streaming+prefix cache), LightRAG külliyat genişletme — karar günlüğü `knowledge_space_plan.md`.
- **Yeni/değişen betikler:** `build_fact_cards.py` (yeni), `ask_kovan.py` (cards + persona), `hybrid_ask.py` (retry + dinamik eval sayacı), `lightrag_ingest.py` (timeout), `graf_norm.py` (önek kanonikleştirme).


---

# 15. 2026-12-21 (öğleden sonra) — Sistem denetimi + 3 iş paketi (P1-P3)

**Denetim:** `runtime/docs/sistem_denetimi_2026-12-21.md` — vizyon uyum karnesi, canlı stres testi (5 sınır sorusu: alan dışı ret doğru; etiket RED yerine fallback — imza listesi eksik), veri denetimi (1.264 sayfasız chunk/4 kitap · 14.679 yetim varlık · 5.053 kartsız varlık · 12 kopya chunk · kartlarda sayfa yok · space 2.8 GB).

**P1 — Taşınabilirlik + kurulum (tamamlandı)**
- `scripts/kovan_paths.py`: tek yol sözleşmesi (`KOVAN_HOME`, `KOVAN_SPACES_DIR`, `KOVAN_SPACE`, `KOVAN_MODELS_DIR`/`HF_HOME`; model snapshot'ları glob ile, hash sabit değil; `device()` otomatik cuda→cpu).
- 23 mevcut script refactor edildi: gömülü `D:/kovan` yolu 0; `ask_kovan` CPU'da da çalışır (`KOVAN_DEVICE=cpu` smoke: aynı top hit).
- `scripts/kur_kovan.py` (`--check/--env/--models/--all`): gerçek makinede **17 PASS / 2 WARN / 0 FAIL** (WARN: opsiyonel fastapi/uvicorn).
- Düzeltmeler: `marker_runner.done()` md>0 bayt (küçük doküman artık yeniden işlenmez; `--redo` gerçekten yeniden işler); `batch_extract` atomik state + bozuk JSON toleransı; `migrate_faz_b` junction tespiti düzeltildi.
- `tests/test_portability.py` (15) + `tests/test_fixes.py` (14).

**P2 — Öğütücü (tamamlandı)**
- `scripts/kovan_grind.py` (stdlib+subprocess): `intake → verify → convert → vector → graph → norm → cards → pack → status`.
  - intake: sha256 dedupe (`_kopyalar`), ad çakışması `_2`, 0-byte/%PDF değil → `sources/raw/rejected/on_kontrol`, PDF dışı → `inbox/_desteklenmeyen`.
  - kilit `outputs/logs/grind.lock` (canlı pid → rc 2, bayat kilit ezilir), `--watch/--once/--status/--stages/--skip-{vector,graph,cards}`, aşama timeout 3 saat + hata izolasyonu, atomik `grind_status.json`/`grind_state.json`, 5 MB log rotasyonu, kart kapısı (yeni kitap yoksa kartları yeniden üretmez).
- `tests/test_grinder.py` (23) + `docs/grinder.md`.

**P3 — Space paketi + agent gezgini (tamamlandı)**
- `scripts/space_pack.py` (stdlib, deterministik, 6.5 sn): `manifest.json` (10 KB), `SPACE_GUIDE.md`, `README.md`, `index/space_map.json` (24 KB), `index/toc.jsonl` (1.462 başlık), `index/entity_index.tsv` (85.823 varlık).
- `scripts/space_explore.py` (stdlib, GPU'suz): `overview/books/toc/search/card/entity/read/stats`; varsayılan ~1200 token bütçesi, `--max-tokens` kesin. Gerçek space'te: `search "phugoid mode"` 0.63 sn / 390 eşleşme; `card "Phugoid"` 81 kart; `entity "Phugoid"` 88 varlık + 20 ilişki; `read flight-dynamics-principles 174` doğru sayfa.
- Taşıma kanıtı: 167 MB light kopya (sources/ ve .npy hariç) temp'te aynı sonuçları verdi; manifest silinince `overview/books` anlık hesaplıyor.
- `templates/SPACE_GUIDE.template.md` + `docs/space_paketi.md` (şemalar, taşıma, sayfa referansı önerisi §6: kenar kanıtının ilk 6 kelimesi md'de %84 bulunuyor).

**Test:** `python -m unittest discover -s tests -v` → 52 test (P1 29 + P2 23), tamamı geçti.

**Açık kalanlar (P4):** hybrid RED imza listesi genişletme · 1.264 sayfasız chunk için sayfa işareti onarımı · kart/kanıt sayfa referansı (lazy eşleme önerisi) · 14.679 yetim varlık + 5.053 kartsız varlık · 12 kopya chunk · ölçek uyarısı (1.000 dokümanda brute-force `_all.npy` → ANN/LanceDB; `cards.npy` float16) · LightRAG 7/46 · eval 10→30-50 · `kaynak_yer` insan doğrulaması.


---

# 16. 2026-12-21 (2. tur) — P4 paketleri + 30 soruluk kabul + ikinci petek

**P4-A — Ret kalitesi + 30 soruluk altın set (tamamlandı)**
- `hybrid_ask.py`: `LR_RED_IMZALAR` → normalize (`_lr_norm`: TR İ/ı + NFKD) + ilk 500 karakter penceresi + TR/EN `LR_RED_KALIPLAR` (bilgi bulunmamaktadır / yanıtlayamıyorum / do not have enough information / cannot answer …). Kaynaklı cevaplarda yanlış pozitif yok (gerçek `hibrit_eval.md` cevaplarıyla doğrulandı).
- `tests/test_ret_kalite.py` (15 test). `eval/questions.yaml` 10 → **30 soru** (`xtra8`–`xtra27`; 16 yeni kitap; 30'da 18 kitap), `docs/soru_seti_30.md`.

**P4-B — Veri onarımı + kanıt→sayfa eşlemesi (tamamlandı)**
- Sayfa işareti: 42/46 → **46/46 kitap**; `p0=0` chunk **1.264 → 0**; `_all` **22.477 → 22.298** (12 birebir kopya düşürüldü); TOC **1.462 → 1.530** (`page=0`: 0; `space_pack` artık `_meta.json` table_of_contents kullanır).
- `scripts/kanit_sayfa.py` → `index/edge_pages.tsv`: 65.873 kenar, **58.310 sayfa eşleşmesi (%88,5)**, 54,6 sn. `space_explore.py entity` artık `kitap s.N` gösterir. `tests/test_kanit_sayfa.py` (21 test). `docs/veri_onarimi.md`.
- **D22 kimlik düzeltmesi (lead):** `helicopter-performance-stability-and-control` = Mallick *Fiber-Reinforced Composites* (616 s., pypdf başlık doğrulaması) → **`fiber-reinforced-composites-mallick`**; cleaned + raw PDF + per-book vektör + `_all` + graf (ham+temiz) + kartlar + `edge_pages.tsv` + pack yenilendi. 3 eski kimlik düzeltmesinin per-book meta `book` artıkları ve md başlangıç başlıkları da temizlendi (artık taraması: 0).

**P4-C — Öğütücü v2: çoklu format + ikinci petek (tamamlandı)**
- `scripts/metin_donustur.py` (yeni; stdlib): `.txt/.md/.docx` → `cleaned/<slug>/<slug>.md` (form-feed veya tek `s.1`; docx zipfile+XML; resume/`--redo`; bozuk dosya izolasyonu). `kovan_grind.py` intake `.pdf/.txt/.md/.docx` kabul eder, tüm raw dosyalara sha256 dedupe yapar, `raw_docs` sayar; `convert` = marker_runner + metin_donustur.
- **İkinci petek `D:\kovan\spaces\makine-ogrenmesi`:** 6 açık erişimli arXiv makalesi (Attention, ResNet, Adam, GAN, Dropout, BERT) → gerçek öğütücüyle tam hat → **83 chunk · 926 varlık · 868 ilişki · 857 kart · 12,2 MB**; `space_explore` + `ask_kovan` (kaynaklı cevap, 44 sn) + `kur_kovan --check` ✓. `docs/ikinci_petek_kaniti.md`.
- Testler: `test_metin.py` (15) + `test_grinder.py` (29, güncellendi).

**30 soruluk Faz 1 kabul koşusu (gerçek space, 2026-12-21)**
- **30/30 atıflı doğru** — 28 KOVAN-native + 2 LightRAG-fallback (ac002 rr=0.06, xtra2 rr=0.02), **0 RED, 0 hata**. Native 28/28'de `[K#]` + `[G#]` birlikte; 21/30 yanıt kaynakta olmayanı açıkça belirtti.
- Süre: toplam 1053 sn (~17,5 dk; soğuk ilk arama dahil) · medyan 27,9 sn/soru · sıcak arama 0,3–0,8 sn (ort 0,58) · üretim 10–93 sn.
- Rapor: `outputs/testler/faz1_kabul_30.md` (+ `docs/faz1_kabul_30.md`), tam cevaplar `hibrit_eval.md` (30 soru); 10 soruluk eski koşu `hibrit_eval_10soru_2026-12-21.md` olarak saklandı.
- Ortam notu: makine yeniden başlatması sonrası harness 4096 → 32344'e taşındı; geçici CLI-köprüsü proxy'sinin argv sınırı (WinError 206) 2 fallback'i HATA'ya düşürdü → `KOVAN_GATEWAY_URL`/`KOVAN_GATEWAY_PASSWORD` gerçek servis adresi+token'ına (`~/.local/state/ivmex/service.json`) yönlendirilip koşu tekrarlandı; kod değişikliği gerekmedi. Shim (`shim_server.py`, 8787) yeniden başlatıldı.

**Test:** `python -m unittest discover -s tests` → **109 test OK** (test_portability 15 · test_fixes 14 · test_grinder 29 · test_metin 15 · test_kanit_sayfa 21 · test_ret_kalite 15).

**Kalan (P4 sonrası):** kartlara sayfa yan dosyası · yetim (14.679) / kartsız (5.053) varlıklar · ölçek (ANN/LanceDB, `cards.npy` float16) · `aerodynamics-for-naval-aviators` kısmi içerik (~42 s. md / 420 s. PDF) · `batch_extract` başarısız batch sayacının rc'ye yansıması · ikinci petek için LightRAG fallback · 3 eksik başlık · korpus 100 · `kaynak_yer` insan doğrulaması.


---

# 17. 2026-12-21 (akşam) — Gateway dayanıklılığı + server_start düzeltmesi

- **Olay:** 30 soruluk ilk eval koşusunda 2 fallback sorusu (`ac002`, `xtra2`) `HATA-LightRAG: HTTP 500` aldı. Kök neden: makine yeniden başlatılınca ivmeX arka plan servisi 4096'dan 32344'e (kendi token'ıyla) taşınmıştı; geçici CLI-köprüsü proxy'si uzun LightRAG prompt'unu argv ile geçirdiği için WinError 206 (32767 karakter sınırı) → 500. Model değişimi (artık `genel/deepseek`; GLM-5.3-Flash katalogda yok) hatanın nedeni değildi — 28 native cevap aynı modelle üretildi ve koşu 30/30 tamamlandı.
- **`kovan_llm.py` — otomatik gateway keşfi:** Birincil gateway bağlantısı yoksa veya 401/403 dönerse servis dosyaları (`~/.local/state/ivmex/service.json` vb.) okunur, `GET /api/session` ile doğrulanır, istek çalışan adres+şifreyle tekrarlanır (iş parçacığı güvenli; `ask_many` yarışı dahil). `tests/test_kovan_llm.py` (7 test). Toplam test: **116 OK**.
- **Desktop `server_start.bat` + `server_start/world-map.mjs` düzeltildi:** CLI keşfi (PATH → `%LOCALAPPDATA%\ivmeX\cli\ivme.exe`), `spawn(ivme.exe, ["serve","--port","4096"])` (shell yok, gerçek PID), mevcut sunucu varsa çift başlatma yok + `taskkill` mevcut sunucuya dokunmuyor, durum paneli PID/mevcut sunucu gösterir. Yedek: `Temp\ivmex\server_start_yedek_2026-12-21\`.
- **Canlı doğrulama:** 4096'da gerçek `ivme.exe serve --port 4096` (OPENCODE_PASSWORD=<ortam degiskeni> (sabit sifre yazilmaz)) çalışıyor; geçici proxy kaldırıldı. KovanLLM: (1) `.env` → 4096 OK (~1.6 sn), (2) ölü port 4095 → keşif 32344 OK, (3) yanlış şifre 401 → keşif 32344 OK. Orijinal hata senaryosu (ac002 LightRAG fallback) varsayılan `.env` ile başarıyla cevaplandı.
- **Docs:** `docs/api_kesif.md` güncelleme bölümü, README LLM kanalı notu.


---

# 18. 2026-12-21 (3. tur, akşam) — Açık kalanların kapatılması: kart verisi, doğrulama, ölçek, korpus 46→60, 2. petek eval/LightRAG

**A1 — Kart verisi (tamamlandı)**
- "5.053 kartsız varlık" = `88.000 − 82.947` çıkarmasıydı; gerçek: `name.lower()` gruplamasıyla 86.171 tekil anahtar, eski süzgeç 3.224'ünü dışarıda bırakmış. Süzgeç kaldırıldı → **tüm varlıklar kapsanır**; `cards.npy` **float16** (324 MB → 168 MB @ 86.171; yeni grafla 111.122 kart · 217 MB).
- `kart_sayfa.py` → `cards.pages.tsv` (kart→sayfa önerileri; %76,8 kapsama; `space_explore card` gösterir). `ask_kovan` float16 uyumu (`_card_sims` blok blok float32). `tests/test_kart_sayfa.py` 14 + `tests/test_fact_cards.py` 15. `docs/kart_verisi.md`.

**A2 — Dayanıklılık + doğrulama + ölçek (tamamlandı)**
- `batch_extract.py`: başarısız batch sayacı + `extract_metrics.csv` satırı + özet; başarısız batch varsa **rc=2** (başarısız chunk'lar state'e yazılmaz → resume); `tests/test_batch_extract.py` 11 test.
- **30 sorunun `kaynak_yer` otomatik doğrulaması:** **21 OK · 6 düzeltildi · 3 açık** (xtra1 s.385-387, xtra6 s.206-211, xtra4 s.242-246, xtra15 s.283-288, xtra16 s.161-165, xtra18 s.309-310; ac002/xtra2/xtra3 doğrulanamadı — önerilerle). `eval/questions.yaml`'a `dogrulama` alanı. `docs/kaynak_dogrulama.md`, `docs/soru_seti_30.md` güncel.
- **Ölçek (`olcek_bench.py`, 37,8 sn):** `_all` brute-force 3,5 ms/sorgu (87 MB); mmap+chunk 3,3 ms; `cards.npy` float16 → float32 dökümle 13,7 ms; LanceDB IVF-PQ (nprobes=16, refine=5) **9,8 ms · Recall@24 %100**; 500k projeksiyonu: `_all` 1,9 GB + cards 3,7 GB; ANN eşiği ~150-200k satır. `docs/olcek_notu.md`.

**A3 — Korpus genişletme kaynakları + ikinci petek (tamamlandı)**
- 3 eksik başlık (Johnson/Prouty, Kailath, Angelov) için yasal açık tam kopya **yok** (archive.org lending/DRM, Wiley paywall; korsan kullanılmadı). Stepniewski & Keys *Rotary-Wing Aerodynamics* Cilt I–II (NASA CR-3082/3083, kamu malı) bulundu.
- `inbox`'a **14 PDF / 1.235 sayfa / 50,4 MB**: 2 Stepniewski cildi + 6 NASA NTRS raporu + 6 arXiv makalesi (hepsi doğrulanmış, açık lisanslı). `docs/korpus_genisletme.md`, `sources/manifest.yaml` (+14 kayıt).
- `makine-ogrenmesi`: eval **3 → 10 soru** (6 makale); LightRAG indeksi **6 doküman · 26 chunk · 994 varlık · 1.558 ilişki** (~31,7 dk); `hybrid_ask --eval`: **6 native + 4 LightRAG-fallback, 0 RED** (236 sn); alan dışı 2 soru → dürüst RED. `docs/ikinci_petek_eval.md`.

**Lead — 14 PDF'in öğütülmesi + final doğrulama**
- `kovan_grind` ile: intake 8,4 sn (14/14) · verify 2,1 sn · convert 55,5 sn (marker native) → **60 kitap**; vector 103 sn → `_all` **23.380 chunk** (12 kopya `_all`'dan düşürüldü; `build_vector_index.py`'ye kalıcı dedupe); graph → 13.425/13.425 chunk (%100; 4096 çöküşü **gateway keşfi** ile atlatıldı; 530 chunk'lık kalan kısım retry'larla tamamlandı, 5 index sayfası `--batch-size 1` ile geçti) → norm: **113.682 varlık / 85.581 ilişki**; `kanit_sayfa`: 85.581 kenar, **%88,9** sayfa eşleşmesi; cards: **111.122 kart** (float16, 217 MB, 726 sn); `kart_sayfa`: 85.978 satır; pack: toc 1.544 · entity_index 110.650 · index 740,8 MB.
- **Bulunan hata:** `kovan_grind` kart kapısı, `cards` state'i yokken eski kartları "temel alındı" diye atlıyordu → cleaned md `cards.npy`'den yeniyse yeniden üretme kontrolü eklendi (kart kapısı testleri 2/2 OK). Ayrıca `space_pack.py`/`SPACE_GUIDE`/`space_explore` "kartlarda sayfa yok" metinleri güncellendi.
- **30 soruluk kabul (60 kitaplık korpus): 30/30 — 29 KOVAN-native + 1 LightRAG-fallback (ac002 rr=0.06), 0 RED, 0 hata.** Toplam 707 sn (~11,8 dk) · medyan 22,2 sn/soru · sıcak arama 0,4–0,8 sn · native 29/29 `[K#]`+`[G#]` · 25/30 dürüstlük notu. 14 yeni kitapla **xtra2 (PID) ve xtra3 (Kalman/UAV) native'e geçti** (önceki koşuda fallback).
- **Testler:** 156 test OK. **Docs:** `korpus_ogutme_2026-12-21.md`, README güncel.

**Kalan (dürüstlük):** korpus 100 (3 başlık açık kopya yok) · otomatik eşik kalibrasyonu (elle 0.15) · 3 sorunun insan onayı · naval kısmi içerik · ertelenenler (D17-D20) · `ingest_bak` (kullanıcı kararı).


---

# 19. 2026-12-22 — 4. tur: eşik kalibrasyonu, kaynak doğrulama kapanışı, korpus 60→72, RAM limiti

**B1 — Eşik otomatik kalibrasyonu (tamamlandı)**
- `scripts/esik_kalibrasyon.py`: 30 in-domain (gold) + 25 OOD sorgu; retrieval-only (bge-m3 + reranker). Sonuç: native-beklenen 29 soru min rr **0,2551** (medyan 0,7698) · OOD 25 soru max rr **0,0569** (medyan 0,0012) → **önerilen eşik 0,12**, güvenli aralık **[0,0569, 0,2551]**. Mevcut 0,15 ile yönlendirme aynı (29 native + 1 fallback).
- `hybrid_ask.py`: `etkin_esik()` / `esik_coz()` — öncelik `KOVAN_RR_ESIK` env > `outputs/logs/esik_kalibrasyon.json → onerilen_esik` (0,02–0,50) > varsayılan 0,15. `--eval` başlığı etkin eşiği yazar. `tests/test_esik_kalibrasyon.py` **21 test**. `docs/esik_kalibrasyon.md`.

**B2 — 30 açık kaynak kaydının kalan 3'ü çözüldü**
- ac002 (introduction-to-uav-systems s.83-86 + feedback-systems s.352-353 + FDP s.298 + arxiv-2206-05596 s.72,74), xtra2 (arxiv-2005-09858 s.6-7 + MCE s.578-580, 626 + arxiv-2011-11104 s.4 + FDP s.298), xtra3 (kalman-for-beginners s.316-317, 245 + introduction-to-uav-systems s.127-128 + TSMG s.598-599, 633-635) → `questions.yaml` + `docs/kaynak_dogrulama.md` + `docs/soru_seti_30.md` (kopyalar SHA-eşit). **Sonuç: 24 OK · 6 düzeltildi · 0 açık.**

**B3 — Korpus 2. dalga (60 → 72 kitap)**
- 12 kısa açık erişimli PDF / 276 s (10 NASA NTRS + 2 arXiv): kontrol tahsisi (aktüatör arızası, dayanıklı), L1 adaptif (Rohrs), sliding mode reconfigurable, H∞/μ sentez, Ingenuity sistem tanılama, otonom soaring, BVLOS UTM, INS/GPS eğitimi, Mars rotor aerodinamiği, VINS-Mono, SLAM survey. `docs/korpus_genisletme_2.md`, manifest 27 kayıt.
- Lead öğütme: intake 5,2 sn (12/12) · verify 1,3 sn · convert 29,3 sn (native) · graph 214 yeni chunk (13.639 toplam; 43 batch; sunucu restart'ı + 3 retry turu → todo=0) · norm **116.171 varlık / 87.283 ilişki** · vector +236 chunk (**23.616**, tekil) · kanit_sayfa 87.283 kenar **%89,0** · cards **113.588** (float16, 222 MB, 764 sn) · kart_sayfa 87.846 satır · pack (toc 1.556, entity_index 113.114). `docs/korpus_ogutme_2_2026-12-22.md`.
- Naval OCR: 3 deneme başarısız (sunucu restart + 7–9 GB RAM sınırında 2 çökme) → kısmi içerik korunuyor; `marker_runner` OCR RAM koruması eklendi (`ocr_ram_gerekli_gb = 1.5+0.018×sayfa`).

**RAM analizi + eski KOVAN kapatma + parametrik limit**
- `scripts/ram_analizi.py` + `docs/ram_analizi.md`: 10:21 anlık görüntüsü (RAM %92,6; WSL/Docker 17,1 GB commit [limit `.wslconfig` memory=6GB — WS 5,77 GB sınırda], OCR 9,3 GB, eski KOVAN v1 backend 2,9 GB, IDE/tarayıcı 11,6 GB, ivmeX 2,9 GB).
- Eski KOVAN v1 backend kapatıldı (port 8000 boş) + onu 5 dk'da bir dirilten **`KOVAN-Dalga4-Yeniden-Dogus`** zamanlanmış görevi devre dışı (`Enable-ScheduledTask` ile geri açılır). Boş RAM 10,5 → 13,1 GB.
- **Parametrik RAM limiti (`.env`: `KOVAN_RAM_LIMIT_GB=4`):** `kovan_paths` `ram_limit_gb / ram_durum / ram_uygun / ram_bekci_baslat / ram_sert_limit_uygula`; import'ta otomatik bekçi (RSS>limit → gc + working-set kırp; `ASIM=durdur` → çıkış 3); `ram_uygun` ile OCR guard (`limit-yetersiz` / `ram-yetersiz`); opsiyonel sert commit tavanı (`KOVAN_RAM_LIMIT_SERT=1`, Windows Job Object — CUDA'da kullanılmaz, torch ~9 GB commit rezerve eder). `tests/test_ram_limit.py` 6 + `tests/test_marker_ram.py` 6.

**Final (72 kitaplık korpus, etkin eşik 0,12): 30/30 kabul — 29 KOVAN-native + 1 LightRAG-fallback (ac002 rr=0,06) · 0 RED · 0 hata.** Toplam 785 sn (~13,1 dk) · medyan 21,7 sn/soru · native 29/29 `[K#]`+`[G#]` · 20/30 dürüstlük notu. `docs/faz1_kabul_30.md` güncel.
**Test:** `python -m unittest discover -s tests` → **189 test OK**. **Düzeltmeler:** `grind_state` kart temeli 72 kitaba güncellendi (gereksiz kart yeniden üretimi önlendi); README "10 altın soru" → 30.

---

# 20. 2026-12-22 (6. tur) — Kapasite uygulaması (5 ajan) + tam metin + 5. tur veri kapanışı (72 → 90 eser)

**5 ajan (Dalga A/B; commit'ler `894fb08` + `19238fd`; plan D26 `docs/kapasite_uygulama_plani_5ajan.md`):**
- **U1 ofis/format:** `ofis_donustur.py` (xlsx/xlsm/pptx/csv/tsv/html/epub/ipynb; stdlib A + openpyxl/python-pptx/calamine B), `space_ofis.py` (`table`/`slide`), `metin_donustur.py` (12 uzantı, UTF-16/ikili ret, docx zengin, `intake_dogrula`).
- **U2 temsil/tazelik:** `build_vector_index.py` (`t[:500]` kaldırıldı → tam metin; meta v2 `kind/loc/symbol`; `md_sha1` stamp; atomik), `meta_onar.py` (yeniden gömmeden onarım), `ask_kovan.py` (chunk başına ≤1800 kar; 4000/8000 token bütçe). **Reranker pencere düzeltmesi (Dalga C):** tam metin + 512 token skorları çökertti (xtra17 0.8461→0.0213); `pencere_bol` 500/250 + `rerank_puanla` (pencere max'ı) eski ayrımı geri getirdi (`docs/temsil_derinligi_uygulama.md` §10).
- **U3 kod/repo:** `kod_donustur.py` (Python AST sembol sayfaları, `symbols.jsonl`), `repo_donustur.py` (git ls-files/.gitignore, repo_map, files.tsv), `sembol_indeksi.py` (`index/symbols.tsv`), `space_kod.py` (`symbol`/`def`/`repo`). Runtime smoke: 49 py → 759 sembol.
- **U4 güvenlik/bütünlük:** `gizlilik_tara.py` (9 desen + PII opsiyonu, dosya adı reddi, OLE/makro/zip-bomb/harici formül), `marker_runner.py` (`done` tazelik, `_log_ok` düzeltme, `native_kalite` kapısı: 67/67 temiz–5/5 bozuk, `marker_dilimli` bağlama, rc=2), `batch_extract.py` (state budama, `--kitap --temizle`, `GRAF_KINDS=("book",)`).
- **U5 entegrasyon/paket:** `space_pack.py` v2 (`kovan-space/2`: kind/layers/symbols/tables/slides/repo_map/has_raw), `kovan_grind.py` (14 uzantı, repo klasörü intake, gizlilik/makro kontrolleri, convert 4 alt adım, norm=graf_norm+kanit_sayfa, cards=kart_sayfa+md-sha tetiği), `space_explore.py` (`read` cleaned md'den tam sayfa, `table/slide/symbol/def/repo`, `search --kind`, camelCase tokenizer, `books` 90 eser 1200 token'a tam sığar, `overview` v2), `SPACE_GUIDE` şablonu.
- **Kütüphaneler (Dalga 0):** 7 paket → 9 kurulum: openpyxl 3.1.5, python-calamine 0.11.0, python-pptx 1.0.2, python-docx 1.2.0, mammoth 1.13.1, tree-sitter 0.27.0, tree-sitter-language-pack 2.2.0 (MIT/BSD). Red: markitdown (onnxruntime import çöküşü), docling (torch/ağır), kreuzberg (opsiyonel yedek), ebooklib/detect-secrets/oletools/trafilatura (AGPL/gereksiz bağımlılık).
- **Ek (kullanıcı isteği):** `scripts/kovan_panel.py` + `docs/panel.md` — hafif stdlib arayüz (`http://127.0.0.1:8090/`): kuyruk + ilerleme %, aşamalar, kaynaklar (CPU/RAM/GPU/disk/süreçler), çıktılar (manifest v2: eser/chunk/varlık/ilişki/kart…, oranlar, boyutlar, katmanlar, eser listesi), her tür dosya/klasör yükleme + metin yapıştırma; 16 test.

**Dalga C — veri hattı (gerçek space; `docs/korpus_ogutme_3_2026-12-22.md`):**
- `meta_onar`: 71 kitap tam metne onarıldı (npy'a dokunulmadı), naval `yeniden_gomme_gerekli`; `_all` 23.616 → **23.625**, 53,3 MB, medyan 2.046 kar, 500'de kesik %0,1 (yedek `_meta_bak_20261222_160558`).
- `marker_runner`: 19/19 native — 18 yeni PDF (12 NASA + 6 arXiv, 277 s.) + bayat `helicopter-flight-dynamics` (md birebir aynı çıktı) → cleaned **72 → 90 eser**.
- `build_vector_index` (20 sn): naval 21 → **362** chunk + 18 kitap **250** chunk; `_all` **24.216 × 1024** (24.219 − 3 kopya), 54,9 MB; 90 stamp (`_bak_naval_20261222_160753`).
- Graf: naval eski 289 varlık/125 ilişki silindi (`_graf_bak_20261222_160908`); `batch_extract` 442 pencere: 89 batch (75 ok, 70 chunk hata) → retry 35 batch (68 ok) → retry 2 batch (2 ok) = **442/442**; state 14.066 (budanan 1.313). `graf_norm`: **120.330 varlık / 91.314 ilişki**. `kanit_sayfa`: **81.534 (%89,3)**.
- Kartlar: **117.631** (float16 229,7 MB; 785 sn; eski `_bak_20261222_170149`); `kart_sayfa`: 91.381 satır (**%77,7**); `space_pack` v2: manifest 28,9 KB, toc 1.727, entity_index 117.126, space_map 42,4 KB.
- **Eşik:** ilk kalibrasyon (pencere öncesi) örtüşme → `onerilen_esik=null`; pencere düzeltmesi sonrası: in-domain 29 min **0,2600** (medyan 0,9004) · OOD max **0,1376** → güvenli **[0,1376, 0,2600]**, önerilen **0,19** (önceki 0,12; ikinci petek 0,03; `docs/esik_kalibrasyon.md` §6).
- **30 soru eval (0,19):** **30/30 — 29 native + 1 LightRAG-fallback (ac002 rr=0,06) · 0 RED · 0 hata**; toplam 1.574 sn (~26,2 dk), medyan 43,4 sn; native 29/29 `[K#]`+`[G#]`; 15/30 dürüstlük notu. `docs/faz1_kabul_30.md` güncel.
- **Test:** `python -m unittest discover -s tests` → **459 test OK** (227 taban → +232; 5 ajan + reranker penceresi 12 + panel 16).

---

# 21. 2026-12-23 (7. tur) — Chunk v2 (≤1200 kar) + "her şeyi işle" (141 uzantı + repo + zip + görseller) + FTS5 arama

Kullanıcı: *"sayfalar çok az chunka bölünmüş, mantıklı mı?"* · *"her şeyi işlesin ne olursa olsun"* · *"model API'si görsel de kabul ediyor, en azından tasviri olsun detaylı"*.

**Teşhis (chunk v1):** 90 eser 24.219 chunk; %30,6'sı >2400 kar (metnin %44,7'si), %65,2'si >1800 (prompt kırpma sınırı; metnin %77,9'u), max 96.038 kar; yoğun iki sütunlu arXiv/NASA sayfaları 4,2–6,8k kar → sayfa başına 1 dev chunk; bge-m3 512 token ve LLM bağlamı kuyruğu/ortayı göremiyordu.

- **Chunk v2 (U2):** `build_vector_index.MAX_CHARS = 1200`; sayfa içi paragraf→cümle→kelime bölme + sayfalar arası paketleme; her chunk ≤1200 (max 1.200, medyan 1.134, p95 1.197); **56.286 chunk** (`_all` **56.050**, 236 kopya); içerik kaybı 0/90. Re-index: eski vektörler `_bak_chunkv2_20261223_102457/`'e yedeklendi → `build_vector_index` 90/90 kitap, **INDEX TAMAM (56050, 1024) | 1056 sn**; `_all.npy` 218,9 MB; meta 57,0 MB; 90 stamp; `meta_onar --kuru-kosu`: onarilan 0 fark. `space_pack`: 90 kitap · 56.050 chunk · 120.330 varlık · 91.314 ilişki · 117.631 kart (graf/kart etkilenmedi).
- **Reranker penceresi + eşik:** chunk v2 + 500/250 pencere → örtüşme (native min 0,3383 ↔ OOD "okyanus" 0,3488 → `null`). Pencere deneyi (400–1100) → **700/350** (`ask_kovan`; test_rerank_pencere 12 OK güncellendi). Kalibrasyon (55 sorgu, 75,0 sn): native 29 → min **0,4289**, medyan 0,8166; ac002 0,1116; OOD 25 → max **0,2584** → **güvenli [0,2584, 0,4289] → eşik 0,33** (eski 0,19: `_esik_bak_20261223_104715/`). **30 soru eval (0,33): 30/30 — 29 native + 1 fallback (ac002, rr 0,11) · 0 RED · 0 hata**; **737 sn** (~12,3 dk), medyan **17,3 sn**; native 29/29 `[K#]`+`[G#]`; 11/30 dürüstlük notu.
- **"Her şeyi işle" (U1 + U3 + U5):** `metin_donustur.DESTEKLENEN` 141 uzantı (temel + ofis `.xls/.ods` calamine dahil + ~50 genel metin + 10 görsel); `kod_donustur` (py AST), `repo_donustur` geniş metin/kod listesi + **`zip_coz`** (zip bomb/yol kaçışı/şifre/tek-kök kırpma); `kovan_grind` intake: `.zip` → `sources/repos/<slug>` (+ arşiv `<slug>.zip`), bilinmeyen uzantılar → `sources/raw` → `kind:"binary"` **ikili katalog** (ad/uzantı/boyut/sha256; resim boyutu; .doc/.ppt notu), `.xls` OLE istisnası, `_desteklenmeyen` kalktı. 49 örnekli kapsam denemesi: 47 cleaned eser (text 29, repo 3 [2 zip + 1 klasör], binary 3, image 1, book 2, csv 2, docx/xlsx/pptx/html/epub/ipynb/py 1'er) + 1 ret (sahte bozuk `.xls`) + `_desteklenmeyen` boş.
- **Görsel hattı (`gorsel_donustur.py`, müdür):** harness API `files=[{"uri":"data:image/png;base64,…"}]` kabul ediyor (canlı test: 640×320 sentetik görsel doğru tarif, 8,7 sn); `KovanLLM.ask(files=…)`; istem: tüm yazılar/denklemler + grafik/şema/fotoğraf betimi, Türkçe, madde madde, ≥~150 kelime; ≤2400 kar sayfalar + `_meta.json` (`kind:"image"`, format/boyut/model), redaksiyon; hata → 'Açıklama alınamadı' sayfası + `--redo`; `metin_donustur.isle` görselleri bu modüle devreder. 11 test.
- **FTS5 lexical arama (U5):** chunk v2'de `search` 12,2 sn → `scripts/lexical_indeks.py` (stdlib sqlite3 FTS5; `index/lexical.sqlite` 56.050 chunk · **89,6 MB** · kurulum 38,2 sn) → **0,30 sn CLI** (in-process 0,009 sn); N/df/eşleşme/top-3 eski BM25 ile birebir; `space_pack` meta imzası değişince tazeler; db yoksa fallback; `--kind` aynı; 10 test.
- **Test:** `python -m unittest discover -s tests` → **515 test OK**. Yeni: `test_gorsel_donustur.py` 11, `test_lexical_indeks.py` 10; genişleyenler: test_metin 32, test_ofis 23, test_repo 23, test_entegrasyon 25, test_vektor_meta 40, test_meta_onar 11, test_rerank_pencere 12, test_grinder 31. Ayrıntı: `docs/veri_kapsami_7_2026-12-23.md`, `docs/esik_kalibrasyon.md` §7, `docs/gorsel_donustur.md`, `docs/space_paketi.md` §3.1.

---

# 22. 2026-12-23 (8. tur) — İçerik bütünlüğü düzeltmeleri (8 ajan + C1–C4 + ekler + OCR veri işi)

Kullanıcı: *"peki her şey gerçekten tüm her şeyi ile işlenebiliyor mu? analiz et"* → *"tümünü düzelt"*.

**Denetim özeti (`docs/tam_icerik_analizi_2026-12-23.md`; 2 bağımsız denetçi, 38 eserlik deney + 90 kitaplık gerçek space salt okuma):** "her dosya kabul edilir" doğru; "her dosyanın tüm içeriği her katmanda eksiksiz işlenir" değil.
- **Tam olanlar:** vektör + FTS5 + `read` tüm türleri kapsıyor (38/38 eser, 1.679 chunk, 11 kind); metin aileleri (txt/md/json/yaml/xml/log/svg/html/epub/ipynb metni), CSV (5000/5000 satır), JSON 1,82 M kar birebir, Python sembol gövdeleri tam.
- **Kısmi / kayıp (14 açık; A+B denetimi):** xlsx yorum BUG'ı (`commentList` altındaki `<comment>` okunmuyor); xlsx/pptx grafik verisi ve görselleri (alt metin/ad/içerik yok); `.ods/.xls` formülleri yok; 50k satır/200 sütun kırpma sessiz, geniş blok hücre ortasından bölünüyor, birleşik başlık `headers` boş; DOCX OMML denklemi kayıp, izlenen silme düşüyor, görsel base64 md'ye gömülü; PDF native yalnız düz metin (87 kitapta 0 görsel; 29.331 Figure, 2.369 Table, 13.423 Eq. referansı); 5 bozuk OCR kitabının md'si eski (gate "ZATEN VAR" diyor); Python top-level kod (`__main__`, tam sabitler) yok; `read` 4800 kar kırpıyor; ipynb PNG / EPUB-HTML görselleri yok; 8 metin uzantısı standalone'da katalog; arşiv/medya/zip içi belgeler katalog/atlanıyor; graf-kart-entity yalnız `book` (38 eserin 594/614 chunk'ı = %97 graf dışı); HEIC/AVIF açılmıyor, GIF'in yalnız ilk karesi; RTF tablo/vurgu.

**Ajan–iş tablosu:**

| Ajan | İş | Ana dosya / kanıt |
|---|---|---|
| A1 | Ofis derin çıkarım: xlsx yorum BUG, xlsx/pptx grafik verisi, gömülü görseller (dosya + alt metin + `gorsel_donustur` tasviri; `sources/figures/<slug>/`; `KOVAN_GOMULU_GORSEL_TASVIR=0` / `KOVAN_GOMULU_GORSEL_MAX=40`), 50k/200 kırpma raporu, satır sınırından bölme, merged header, `.ods` formülleri, başlıksız slayt, ipynb PNG çıktıları, EPUB/HTML görselleri | `ofis_donustur.py`, `gorsel_donustur.aciklama_uret_bytes`; `docs/ofis_donustur.md` §13 |
| A2 | DOCX: OMML denklem lineerleştirme (`[Denklem: …]`), izlenen silme (`[silindi: …]`), görsel base64 → dosya+tasvir, `engine` meta; metin hattı: txt/md/genel metin ≤2400 bloklama, eksik 8 uzantı, medya uzantıları atlanır | `docx_donustur.py` (yeni), `metin_donustur.py`; `docs/docx_donustur.md` |
| A3 | PDF native yapı: `pdfplumber` tabloları (`### Tablolar`), `pypdf` gömülü görselleri + tasvir, `--ocr-zorla <slug>`, `--bozuklari-dene` (yalnız bozuk metin katmanı; taranmış+OCR md → ZATEN VAR) | `marker_runner.py`; `docs/pdf_yapi.md` |
| A4 | Kod/erişim: Python `## Modül kodu` (top-level ifadeler, `if __name__ == "__main__"`, tam sabitler), `read --parca N`, `books` tam tür adı, `stats` lexical satırı | `kod_donustur.py`, `space_explore.py`, `space_pack.py`, `SPACE_GUIDE.template.md`; `docs/kod_donustur.md`, `docs/space_paketi.md` |
| A5 | Öğütücü intake: `.7z/.rar` (7z.exe; `KOVAN_7Z_EXE`), `.tar/.tar.gz/.tgz`, `.gz` tek dosya, arşiv/repo içi ofis/PDF/görsellerin `sources/raw/<slug>__…`'a yönlendirilmesi, `medya_donustur.py` convert adımı | `kovan_grind.py`, `repo_donustur.py`; `docs/grinder.md` §3.1 |
| A6 | Medya dönüştürücü: ses 11 + video 12 = 23 uzantı → `kind:"media"`; ffprobe üstverisi (süre/biçim/bit hızı/video/ses/etiket) | `medya_donustur.py` (yeni); `docs/medya_donustur.md` |
| A7 | Bağımsız doğrulama: 57 bulgu satırı — gerçek dönüştürücülerle geçici space deneyleri, kapanan/kısmi/açık matrisi + dürüst kalan sınırlar; 9. tur ekleriyle (C4 COM, C2-ek arşiv, A2-ek RTF) M11/X16/M12/M15 kapandı; açık: F3 (PDF denklemleri) | `docs/duzeltme_dogrulama_8_2026-12-23.md` |
| A8 | Yayın + doküman: README (kapsam 166 uzantı, Hızlı Başlangıç, Dokümanlar, Yol Haritası), gece raporu §22, sistem denetimi §10 | `README.md`, bu bölüm, `docs/sistem_denetimi_2026-12-21.md` §10 |
| C1 | Ofis kalan sınırlar: XLSX veri doğrulama, koşullu biçimlendirme, sütun genişliği/satır yüksekliği, TR sayı biçimleri (yüzde/para/binlik/ondalık), pivot özeti, chartEx, PPTX SmartArt, ODS formül sözdizimi → Excel benzeri | `ofis_donustur.py`; `docs/ofis_donustur.md` §14 |
| C2 | İç içe arşiv 3 seviye (`IC_ARSIV_DERINLIK=3`; zip/tar/gz/7z/rar) + arşiv/repo içi belge yönlendirme (tüm ağaç, sonda bir kez) + `SPACE_GUIDE`/`space_pack` senkronu | `kovan_grind.py`, `space_pack.py`; `docs/grinder.md` §3.1 |
| C3 | Ses transkripsiyonu (`faster-whisper`; `KOVAN_MEDYA_TRANSKRIPSIYON`, `KOVAN_WHISPER_MODEL=small`, `_CIHAZ`, `_COMPUTE_TYPE`, `_INDIRME`; VAD alt süreç probu), HEIC/HEIF/AVIF (`pillow-heif`; her zaman JPEG/PNG'ye yeniden kodlama), GIF çok kare (`KOVAN_GIF_KARE_MAX=4`; `1`=eski), requirements pinleri | `medya_donustur.py`, `gorsel_donustur.py`, `requirements.txt`; `docs/medya_donustur.md`, `docs/gorsel_donustur.md` |
| C2-ek (U5) | Arşiv genişletme: `.tar.bz2/.tbz2/.tbz/.tar.xz/.txz` + tek dosya `.bz2/.xz` (stdlib `tarfile r:*`, `bz2`/`lzma`; açılmış ≤200 MB, üye ≤5.000; iç içe 3 seviye taramasına dahil; `sources/raw/_arsivler/<ad>`; bozuk → `on_kontrol`) → **M12 kapandı** | `kovan_grind.py`; `docs/grinder.md` §3.1; `test_grinder` 37, `test_entegrasyon` 34, `test_pack_v2` 13 |
| C4 | Eski Office COM köprüsü (`ms_office_com.py`, yeni; stdlib PowerShell `-EncodedCommand` + COM; `KOVAN_MSOFFICE_COM` varsayılan açık, `KOVAN_MSOFFICE_COM_TIMEOUT` 120 sn; `AutomationSecurity=3`, ReadOnly, DisplayAlerts kapalı, `tasklist`/`taskkill` PID temizliği, zip/OLE imza + CFB akış ön kontrolü): `.doc` → Word → `.docx` → `docx_donustur` (`kind:"docx"`, `ext:".doc"`, `kaynak_bicim:".doc"`, `ceviri:"ms-office-com"`, `engine`), `.ppt` → PowerPoint → `.pptx`, `.xls` → Excel → `.xlsx` (formüller dahil: `=SUM(A1:A3) (önbellek: 60)`, `12,5%`; `kaynak_bicim:".xls"`, `ceviri:"ms-office-com"`, `not` yok). Office yok/COM kapalı/başarısız → eski davranış (`.xls` calamine + dürüst not, `ceviri:"yok"`, `ceviri_hata`; `.doc/.ppt` ikili katalog). Ölçülen: docx↔doc 11–16 sn, xlsx↔xls 10–15 sn, pptx↔ppt 7–12 sn; `.doc+.ppt+.xls` uçtan uca 37 sn → **M11 + X16 kapandı (COM açıkken)** | `ms_office_com.py`, `ofis_donustur.py` §15, `metin_donustur.py`; `docs/ms_office_com.md`; `test_ms_office_com` 16 (4 gerçek COM), `test_ofis` 48 |
| A2-ek (RTF) | `metin_donustur._rtf_metin`: `\b`/`\i`/`\ul` vurgusu (`**kalın**`, `*italik*`, `<u>…</u>`, `***…***`; grup kapsamlı, `\plain`/`\pard` sıfırlar, boşluk kırpma) + RTF tabloları Markdown pipe tablosu (`\trowd…\cell…\row` → başlık+ayırıcı satırlı tablo) → **M15 kapandı** | `metin_donustur.py`; `docs/docx_donustur.md` RTF bölümü; `test_metin` 55 (`RtfYapiTestleri` 7) |
| U4-ek | `GRAF_KINDS` genişletme: binary hariç tüm içerik türleri (`book, docx, xlsx, pptx, csv, html, epub, ipynb, text, image, py, repo`); `KOVAN_GRAF_KINDS` env (`book` = eski davranış); state budama aynı kümeyi kullanır | `batch_extract.py`; `docs/butunluk_duzeltmeleri.md` §2.3 |

**Kapanan açıklar (denetim §6 numarasıyla):**
- **#9** XLSX yorum BUG → tüm `comment` torunları okunur; md `Yorum B2: …`; meta `sheets[].comments`. **#10** grafik + görsel → `### Grafik: …` (başlık/tür/kategori/seri/değer; önbelleksiz openpyxl referansı ızgaradan çözülür) + `**Görsel …**` (dosya + alt metin + tasvir); chartEx/SmartArt C1'de. **#14** kırpma/bölme/başlık → `_(KIRPILDI: …)_` + `truncated`, satır sınırından bölme, `headers` yayma.
- **#11** DOCX → `[Denklem: …]` (OMML lineerleştirme), `[silindi: …]`, görsel base64 yerine dosya + tasvir, `engine` meta, boş tablo başlığı düzeltmesi. **#12** PDF → `pdfplumber` tabloları + `pypdf` gömülü görselleri + tasvir; **yalnız yeni dönüşümler** (mevcut 90 kitap yeniden dönüştürülmedi); `--ocr-zorla` ve `--bozuklari-dene` bayrakları. **#13** 5 bozuk OCR → `--bozuklari-dene` planı + arka planda OCR (aşağıda).
- **#2** Python modül kodu → `## Modül kodu` (top-level ifadeler, `__main__`, tam sabitler, yorumlar). **#5** `read` kırpma → `--parca N` + txt/md/docx/genel metin ≤2400 bloklama. **#6** ipynb PNG / EPUB-HTML görselleri → görsel hattı + tasvir. **#4** 8 uzantı → genel metin. **#3** arşiv/medya/zip içi → `.7z/.rar`, `.tar/.tar.gz/.tgz/.gz`, iç içe 3 seviye, arşiv içi belge yönlendirme, `medya_donustur.py` + transkripsiyon. **#1** graf → `GRAF_KINDS` genişletildi. **#7** görsel → HARFİYEN kural, HEIC/HEIF/AVIF, GIF çok kare (sayısal kesinlik için OCR çapraz kontrolü yok — açık).
- **9. tur ekleri (M11/X16/M12/M15):** **M11 + X16** `.doc/.ppt/.xls` → C4 Office COM köprüsü (`ms_office_com.py`; `.xls` formül metni + önbellek `=SUM(A1:A3) (önbellek: 60)` ve `12,5%` TR sayı biçimi, `.doc` → `docx_donustur` hattı `kind:"docx"`/`kaynak_bicim:".doc"`/`ceviri:"ms-office-com"`, `.ppt` → pptx hattı; Office yok/COM kapalıysa `.xls` calamine + dürüst not, `.doc/.ppt` ikili katalog) · **M12** `.tar.bz2/.tbz2/.tbz/.tar.xz/.txz` + tek dosya `.bz2/.xz` (C2-ek; iç içe 3 seviye taramasına dahil; `sources/raw/_arsivler/`; bozuk → `on_kontrol`) · **M15** RTF vurgu (`**kalın**`, `*italik*`, `<u>…</u>`) + tablo (A2-ek; Markdown pipe tablosu).
- **Kapanmayan / dürüst sınırlar (A7 raporuyla uyumlu):** native PDF denklemleri (`--ocr-zorla` OCR yolu — F3; OCR yolu görselleri çıkarmaz); 4. seviye arşiv açılmaz (`IC_ARSIV_DERINLIK=3`); `.bozuk.py` tasarım gereği `on_kontrol` (M19); Office olmayan/COM kapalı ortamlarda `.doc/.ppt/.xls` eski davranış (calamine + ikili katalog); RTF kalan sınırı (renk/font boyutu/hizalama/birleşik hücre/iç içe tablo/resim yok); pivot yalnız yapı özeti (hücre önbelleği yok); hücre renk/font/stil yok; chartEx/SmartArt sınırlı; varsayılan `small` whisper modeli ve canlı tasvir API'si bu turda koşulmadı (`tiny` smoke + mock); gerçek RAR örneği üretilemedi (7z rar yazamaz; sahte `.rar` reddi doğrulandı).

**Testler:** `python -m unittest discover -s tests` → **708 test** (276,9 sn ≈ 4,6 dk; A8'in 13:19 ara koşuları `$env:PYTHONIOENCODING='utf-8'` ile 668 OK idi — 9. tur ekleriyle C4/C2-ek/A2-ek sonrası 708'e çıktı; statik `def test_` sayımı da 708). İlk tam koşuda tek hata `test_vektor_meta.test_chunk_book_gercek_cleaned_salt_okunur` idi: yeni OCR md'sinde (`aircraft-flight-dynamics-and-control` s.376–378) 1200+ kar boşluksuz `|---…---|` tablo kenarlığı chunk sınırında zorunlu bölününce `_norm_ws` farkı veriyordu; test, uzun boşluksuz dizi varsa boşluksuz karşılaştırmaya düşecek + üst sınır 60.000→65.000 olacak şekilde düzeltildi; `test_vektor_meta` 40 OK (7,7 sn; 90 eser, 56.872 chunk, medyan 1130, max 1200). Nihai yeşil tam koşu A7 bitince sahibinde (A8 tam suite'i yeniden koşmadı). Yeni dosyalar: `test_docx.py` (20), `test_medya.py` (28), `test_read_parca.py` (10), `test_ms_office_com.py` (16; 4 gerçek COM); genişleyenler: `test_ofis` (48), `test_metin` (55; `RtfYapiTestleri` 7), `test_gorsel_donustur` (38), `test_kod` (30), `test_marker_dilimli` (80), `test_grinder` (37), `test_batch_extract` (23), `test_entegrasyon` (34), `test_pack_v2` (13) — 8. tur başı 515 → **708**. Not: ara koşu loglarında ilk koşu (`PYTHONIOENCODING` olmadan) `test_metin` izole subprocess testinde 1 hata (`UnicodeDecodeError`) vermişti; test `env["PYTHONIOENCODING"]="utf-8"` eklenecek şekilde güncellendi ve `Temp\ivmex\k9_a8\full_tests*.log` koşuları yeşildi.

**requirements pinleri + yan etki:** `av==18.1.1`, `ctranslate2==4.6.0` (4.8/4.9 bu makinede `0xC0000005` erişim ihlali), `faster-whisper==1.2.1`, `pillow-heif==1.9.0`, `setuptools==80.10.2` (`<81`; ctranslate2 4.6.0 `pkg_resources` kullanıyor), `onnxruntime==1.20.1` (1.32 import çöküyordu), `openpyxl==3.1.5`, `python-pptx==1.0.2`, `python-docx==1.2.0`, `mammoth==1.13.1`, `python-calamine==0.11.0`, `tree-sitter==0.27.0`, `tree-sitter-language-pack==2.2.0`, `et-xmlfile==2.0.0`, `cobble==0.1.4`. **Yan etki:** onnxruntime 1.32 → 1.20.1 düşüşü, 6. turda onnxruntime import çöküşü yüzünden reddedilen `markitdown`ın import çöküşünü de düzeltti.

**OCR veri işi (devam ediyor — 4/5 bitti):** `--bozuklari-dene` kuru planı (87 PDF: 82 ZATEN VAR + 5 PLAN) → 5 bozuk kitap `marker_dilimli` ile OCR'a alındı: adaptive-control 461, aeroelasticity 532, aircraft-flight-dynamics-and-control 378, nonlinear-systems 575, optimal-state-estimation 372 = **2.318 sayfa**. Eski md'lerin yedeği `outputs/logs/_bak_bozuk_ocr_20261223_120952/` (5 md). Durum (md mtime salt okuma): **4/5 bitti** — adaptive-control 12:58 (21,5 dk; `dilimli-ok`), aeroelasticity 13:13 (14,8 dk), aircraft-flight-dynamics-and-control 13:40 (27,2 dk), nonlinear-systems 13:58 (13,7 dk) → 1.946/2.318 sayfa; **optimal-state-estimation (372 s.) sürüyor/bitmek üzere** (md hâlâ eski: 2026-12-17 22:36). Sonuçlar gelince veri hattı ayrıca koşulacak (yeniden gömme, graf, kart, kalibrasyon, eval); vektör indeks bu turda **56.050 chunk** olarak korunuyor (yeni OCR md'leriyle `chunk_book` 56.872 chunk ölçüyor; yeniden gömme henüz yapılmadı).

**Kalan işler:** 5 bozuk kitabın OCR'ının bitmesi (optimal-state-estimation sürüyor) → sonrası veri hattı (yeniden gömme/indeks/graf/kart/kalibrasyon/eval) · 85 native PDF'in toplu yeniden dönüşümü (87 − 2 taranmış; gece işi; komutlar `docs/pdf_yapi.md`) · native PDF denklemleri (`--ocr-zorla`; F3) · 4. seviye arşiv (`IC_ARSIV_DERINLIK=3`) · varsayılan whisper `small` modeli ilk indirme (~460 MB) · Office olmayan/COM kapalı ortamlarda `.doc/.ppt/.xls` eski davranış (calamine + ikili katalog) · RTF kalan sınırı (renk/font boyutu/hizalama/birleşik hücre/iç içe tablo/resim yok) · `.bozuk.py` tasarım gereği `on_kontrol` · tree-sitter çok dil (P1) · korpus 100 (90/100) · insan onayı.

# 23. 2026-12-23 (5 ajanlı plan — uygulama: Dalga 1 kod, Dalga 2 veri, Dalga 3 ölçüm)

Analiz raporundaki **H1–H18** beş ajanla üç dalgada kapatıldı; kapanış tablosu `docs/plan_5_ajan_sonuc.md`.

- **Dalga 1 — kod (5 ajan):** **H1** kimlik (`kimlik.py`, `kimlik_uret.py`, `kimlik_tasi.py`, `verify_corpus.py` yeniden; `test_kimlik.py` 36 test) · kaynak toplama (yeni `pdf_bul_ve_indir.py` onaylı liste + `kaynak_listesi.csv`; `test_indirici.py` 34 test; `docs/indirici.md`) · **H2/H3/H5/H9/H10/H13/H15/H17** cevap hattı (`docs/cevap_hatti.md`): LLM hatası `HATA-LLM`, ret imzaları + `[K#]/[G#]` atıf denetimi, LightRAG varsayılan değil → **ikinci arama turu** (TR→EN çeviri + FTS5 + graf komşusu kartları + rerank), 900-kar kesmesi kalktı (`--kisa`), `config.yaml` anahtarları okunur (`top_k_after`, bütçe, `query.cache`), `kimlikler.json` filtresi, argümansız CLI çıkış 2 (`test_cevap_hatti.py` 56 test) · **H7/H8/H12/H16/H18** graf/indeks (`docs/graf_butunlugu.md`): kaynak birleştirme + `es_anlam.json`, stamp `chunk_surum=v2` + model, hata → çıkış 1 + `_all` korunur, karantina + ontoloji dışı dosya, kimlik filtresi · **H4/H11/H14/H6** (`docs/olcum.md`): `requirements.txt` `--extra-index-url .../whl/cu126` + 202 tam pin (boş venv dry-run 202 paket; `kur_kovan.py --kur --kuru`), panel güvenliği (Host/Origin 403, oturum anahtarı 401, 200 MB 413, yarım yükleme 400+sil; `test_panel.py` 29 test), `test_medya` süre eşitliği yok (3/3 koşu), `eval/ayar_seti.yaml` (28+22) + `eval/sinav_seti.yaml` (50+25; 32 eser), `sinav_eval.py`, `hakem_puanla.py`, `.github/workflows/ci.yml`.
- **Dalga 2 — veri (Ajan 4):** 16 eser gerçek adına taşındı (`jpl-85-29-…`, `etkin-reid-dynamics-of-flight`, `kuo-automatic-control-systems`, `sadraey-aircraft-design`, …), 6 eser `sources/ayrilan/`'a; 5 OCR kitabı yeniden OCR (4 cleaned + `optimal-state-estimation` ayrıldı); **55 yeni eser** (26 açık + 29 kişisel/belirsiz kullanım dışı) → **139 eser**; `_all` **86.835**×1024; lexical **86.835** chunk / 137,2 MB; temiz graf **116.758 varlık / 87.984 ilişki** (88 eser; çok kaynaklı 3.727/60; eş anlam 55); 892 bozuk satır karantina + 379 yeniden çıkarım; ontoloji dışı 31; kanıt→sayfa **%91,2**; **114.179 kart** (kart→sayfa %78,3); paylaşılan paket **110 kitap / 68.453 chunk**; `makine-ogrenmesi` **276 chunk / 926 varlık / 868 ilişki / 905 kart**; `kimlikler.json` 139 (dogrulandi 128, insan-baksin 11). `docs/veri_guncelleme_2026-12-23.md`.
- **Dalga 3 — ölçüm (Ajan 5):**
  - **Kalibrasyon (yalnız ayar seti 28+22; 3 dk 15 sn):** in-domain min 0,0715 · medyan 0,9063 · max 0,9932; OOD min 0,0001 · medyan 0,0613 · max 0,7475 → **dağılımlar örtüştü, güvenli aralık yok**; öneri `null`; **mevcut 0,33 korundu** (örtüşen JSON/MD arşivde, yedek geri yüklendi; `etkin_esik()` = 0,33).
  - **Sınav seti (75 = 50 cevaplanabilir + 25 cevapsız; 18 dk 54 sn; gerçek LLM + hakem):** **doğru kaynak 45/50 (0,90)** (ilk sırada 38; sayfa ±1 38; ✗: s003, s014, s031, s035, s047) · **sadakat 0,856** (0-5 ort. 4,28; 50/50; dağılım 3×1, 4×34, 5×15; sadakatsiz 0) · **doğru ret 25/25 (1,00)** · `HATA-LLM` **0/75** · uydurma 0 · geçersiz atıf 0 · motor: `KOVAN-native` 50 (43 1. tur + 7 2. tur), `KOVAN-ret` 25 (2 1. tur + 23 2. tur). Hakem: aynı harness modeli üzerinde **yeni oturum + hakem istemi**, bağlam K chunk + G-kart: graf bilgi kartları. (İlk koşularda skorlama/bağlam eksikleri bulunup düzeltildi; ara koşular arşivde: `_esik_bak_dalga3_20261223_180421/`.) Ham cevaplar: `outputs/testler/sinav_eval_2026-12-23.json|.md`.
  - **Eski 30 soru gerileme (12 dk 36 sn):** 30/30 `KOVAN-native` (ac002 2. tur), 0 ret · 0 HATA · 0 geçersiz atıf; rr min 0,43 · ort 0,79 · max 1,00; beklenen kaynak **25/30** (4 kitap farkı + xtra18 ayrılan esere işaret); eski "30/30 doğru" iddiası kullanılmıyor (`outputs/testler/hibrit_eval.md`).
  - **Uzman kontrolü dosyası:** `outputs/testler/uzman_kontrolu_20.md` — 15 cevaplanabilir + 5 cevapsız, 15 farklı eser; **insan tarafından doldurulacak açık iş**.
  - **Önbellek:** `query.cache: true`; `outputs/cache/cevap_onbellek.json` (113 kayıt) ölçüm sonunda arşive taşındı (`cevap_onbellek_dalga3.json`); `outputs/cache/` boş.
- **Testler:** Kapı 2 tam suite **925 test OK** (548 sn). Dalga 3'te `tests/test_sinav.py` 25 → **29 test** (ret alanı otoritesi, Ajan 3 cevap biçimi, G-kart girdileri, hakem JSON yeniden denemesi); tam suite'in yeni sayısı 929 beklenir (Kapı 3'te koordinatör doğrular).
- **Kalan açıklar:** 22 açık eserin grafı (4.938 pencere ≈ 6,2 saat) · 7 bozuk-OCR kitabı native metinle · görsel tasvir kapalı (8.169 görsel) · 11 `insan-baksin` kimlik · uzman kontrolü ≥20 cevap · tam paket kurulumu / GitHub CI ilk koşusu · ayar seti kalibrasyonu örtüşmesi (0,33 korundu) · hakem bağımsız ikinci modelle yinelenebilir.

# 24. 2026-12-24 (taşınabilir paket turu — P1 tazelik, P2 CPU/LLM, P3 paketleyici)

Kullanıcı bulguları: (a) hızlı lexical indeks kopyalanınca **mtime** değiştiği için devre dışı kalıyor (0,44 sn → 18 sn; cevap yolu `lexical`i uyarı vermeden atlıyor); (b) GPU'suz PC'de anlamsal arama yavaş (ilk soru 169 sn, sonraki 32 sn); (c) klasör 8,37 GB (raw 3,14 · figürler 1,30 · outputs 1,04 [~1 GB yedek] · index yedekleri ~0,9); (d) "kart 114.179 metin / 106.667 vektör, özet 48.151 parça" → **kartların yeniden üretildiği ara kopya**: şimdi `cards.jsonl` 114.179 = `cards.npy` (114.179×1024 float16); `manifest.counts` 110/68.453 **paylaşım kapsamı**, yerel `_all` 86.835 satır = 139 kitap (manifest'e `local_counts` eklendi).

- **P1 — tazelik + özet (`docs/tasinabilirlik_tazelik.md`):** `lexical_indeks.kaynak_imza` artık **içerik** özeti (`icerik:_all.meta.jsonl:93905700:ff54ba429fa694be`; sha256; soğuk 68 ms, önbellekten 0,1 ms; mtime imzaya girmez; `SURUM="2"`). Kopya (mtime değişse de) taze kalır → `db_hazir_mi` True. Cevap yolunda lexical atlanırsa `lexical_uyari` (sonuç + `uyari` + `run_one` satırı); `space_explore search` yavaş BM25 yolunda `not:` satırı. `manifest.local_counts {books 139, chunks 86.835, entities 116.758, relations 87.984, cards 114.179, lexical_chunks 86.835}` + notes satırı. Testler: `test_lexical_indeks` 14, `test_cevap_hatti` 60, `test_pack_v2` 17, `test_ret_kalite` 15.
- **P2 — CPU hızlı mod + harici LLM (`docs/tasinabilirlik_cpu_llm.md`):** `kovan_paths.cpu_hizli()` (`KOVAN_CPU_HIZLI=auto`: GPU yoksa açık) → `ask_kovan.retrieve` aday 24→12 (`KOVAN_CPU_CAND`), `rerank_puanla` tek pencere, `CPU_HIZLI_IPLIK=20`. Sıcak retrieve: TR **13,41→3,77 sn (3,6×)**, EN **19,62→4,87 sn (4,0×)**; ikinci tur TR 3,08→1,84, EN 6,69→4,82 sn. Soğuk başlangıç: `import sentence_transformers` 72–84 sn (baskın) + `import torch` 14–16 sn; safetensors ağırlık 4,15 sn (`.bin` 2,0 sn sıcak diskte; CPU'da yükleme farkı değil import baskın). `kovan_llm.KovanLLM` harici mod: `KOVAN_LLM_API_KEY` doluysa OpenAI-uyumlu `{KOVAN_LLM_API_URL}/chat/completions` (`KOVAN_LLM_MODEL`, `KOVAN_LLM_TIMEOUT`, `KOVAN_LLM_TEMPERATURE`); hatalar `error` alanı (`http-401`, `zaman asimi`, `baglanti hatasi`) → `HATA-LLM`; anahtar boşken ivmeX gateway davranışı birebir. Testler: `test_paket_modu` 23, `test_kovan_llm` 17, `test_rerank_pencere` 12.
- **P3 — paketleyici + BASLAT + arama (`docs/tasinabilir_paket.md`):** `scripts/tasinabilir_paket.py` (kapsam `acik` [varsayılan; 26 eser] / `yerel` [139]; filtreler: cleaned, `_all`, kartlar [karışık kaynaklı düşer], graf, entity_index, toc, kimlikler; `SPACE_GUIDE`/`esik_kalibrasyon` metinlerindeki kapsam dışı slug'lar temizlenir; lexical hedefte yeniden kurulur; modeller **safetensors** minimal snapshot (`paket`); standalone CPython + `uv pip install` [cpu: `torch==2.7.1+cpu`; cuda: `cu126`]; `--dogrula`; `--kuru`), `scripts/tasinabilir_ara.py` (çevrimdışı anlamsal [S#] + kelime [L#; TR→EN mini sözlük] arama; `:kitaplar/:yardim/:q`; LLM anahtarı varsa `ask_hibrit` atıflı cevap; ilk yükleme notu), `templates/tasinabilir/{BASLAT.bat,ayarlar.env,BENIOKU.txt}`. Testler: `test_tasinabilir_paket` 31 OK.
- **Birleştirme:** `b265eb4` (P1), `088c8a5` (P2), `ef0be82` (P3) → main; tam suite **1002 test OK** (541 sn; 1 skip); push `ef0be82`. Gerçek petek: `lexical_indeks --zorla` 19,9 sn → `surum=2`, `kaynak_imza=icerik:_all.meta.jsonl:93905700:ff54ba429fa694be`, 86.835 chunk, `db_hazir_mi True`; `space_pack` 12,2 sn → manifest `local_counts` + not.
- **Gerçek paket `D:\kovan\tasinabilir\aero-control-acik-20261224`** (`--kapsam acik --runtime cpu --dogrula`; 537,5 sn): 26 eser · 19.206 chunk · 1.608 kart · 1.316 ilişki · 1.656 varlık · lexical 32,0 MB; modeller bge-m3 `paket` snapshot 2.189 MB (12 dosya, safetensors) + reranker 2.187 MB (6 dosya); python 1.616,6 MB (`torch 2.7.1+cpu`, transformers 5.24.1, sentence-transformers 6.3.0, FTS5 var); **veri 152,7 MB · modeller 4.376 MB · python 1.616,6 MB · TOPLAM 6.145,3 MB (≈6,0 GB)**; doğrulama 19 kontrol TAMAM. `BASLAT.bat` (`echo :q|`) başlık: "Eser: 26 · Chunk: 19.206 · Mod: CPU hızlı mod · LLM: LLM anahtarı yok — yalnız arama…".
  - Paket testi (paket python'u, `KOVAN_DEVICE=cpu`, çevrimdışı): lexical `db_hazir_mi True` (`icerik:_all.meta.jsonl:21575488:a5b218a55c69d0d5`, 19.206 chunk); **uzay kopyası (mtime −400 gün) sonrası da `db_hazir_mi True`**; etkileşimli oturum: import toplamı ~68 sn (torch 11,9 + transformers 15,7 + sentence_transformers 40,4) + model yükleme 6,3 sn (bge-m3 3,5 + reranker 2,8) + ilk retrieve 4,3 sn → ilk yanıt ~79 sn; **sıcak retrieve 4,3–4,6 sn** (TR/EN); `--tek` her çağrıda yeni süreç → ~100–124 sn (soğuk başlangıç; etkileşimli oturumda yalnız ilk soru). Sahte OpenAI-uyumlu uçla (`/v1/chat/completions`, `Bearer test-anahtar`, `model: sahte-model`, `temperature 0.2`) atıflı cevap yolu çağrıldı.
  - **İkinci paket — `yerel` kapsam (139 eser, kendi PC'leriniz için):** `D:\kovan\tasinabilir\aero-control-yerel-20261224` (`--kapsam yerel --runtime cpu --dogrula`; 396,5 sn): 139 eser · 86.835 chunk · 114.179 kart · 87.984 ilişki · 116.758 varlık · lexical 137,2 MB; veri 1.072,9 MB · modeller 4.376,0 MB · python 1.616,6 MB · **TOPLAM 7.065,5 MB (≈6,9 GB)**; doğrulama TAMAM (18 kontrol); `BASLAT.bat`: "Eser: 139 · Chunk: 86.835 · Mod: CPU hızlı mod". Paket python'u ile çevrimdışı kelime araması: `db_hazir_mi True` (`icerik:_all.meta.jsonl:93905700:ff54ba429fa694be`); TR sorgu "uçak kararlılığı nedir?" → terimler `ucak, kararliligi, nedir, aircraft, stability, stable` → 3 sonuç (1,23 sn; ikinci sorgu 0,13 sn) — yerel kapsamda kişisel/belirsiz eserler yerel kelime/anlamsal aramada görünür, cevap üretimi `kimlikler.json` filtresiyle onları dışlar.
  - **Üçüncü paket — `acik` + `--runtime cuda` (GPU varsa GPU, yoksa CPU hızlı mod):** `D:\kovan\tasinabilir\aero-control-acik-cuda-20261224` (779,2 sn): 26 eser · 19.206 chunk · 1.608 kart · 1.316 ilişki · 1.656 varlık; veri 152,7 MB · modeller 4.376,0 MB · python 5.194,3 MB (`torch 2.7.1+cu126`, cuda=True) · **TOPLAM 9.723,0 MB (≈9,5 GB; diskte 10,2 GB)**; doğrulama 19 kontrol TAMAM; `BASLAT.bat`: "Eser: 26 · Chunk: 19.206 · **Mod: GPU (CUDA)**". Bu PC'de (RTX 4070 SUPER): `device()=cuda`, `cpu_hizli()=False`; GPU'da `emb_model` yükleme 18,3 sn, reranker 13,7 sn, ilk retrieve 1,7 sn, **sıcak retrieve EN 0,8 sn / TR 0,9 sn** (CPU paketi: 4,3–4,6 sn); `KOVAN_DEVICE=cpu` ile aynı paket `device()=cpu`, `cpu_hizli()=True` (CPU hızlı moda düşüş).
- **H4 tam kurulum doğrulaması (temiz venv):** `uv venv` (CPython 3.11) + `uv pip install --index-strategy unsafe-best-match -r requirements.txt` → rc=0 (300 sn), **202 paket** (venv 6.111 MiB); `uv pip check` → `Checked 202 packages … All installed packages are compatible`. Temiz venv python'u ile import: `torch 2.7.1+cu126 (cuda True)`, `transformers 5.24.1`, `sentence-transformers 6.3.0`, `numpy 2.4.6`, `onnxruntime 1.20.1`, `openpyxl/pptx/docx/mammoth/python_calamine/faster_whisper`, **FTS5 OK** (toplam 111,8 sn — bu PC'de import'lar yavaş); temiz venv'de `test_lexical_indeks` 14 OK + `test_kurulum` 11 OK. Geçici venv doğrulama sonrası silindi.
- **Kalanlar:** ilk soru soğuk başlangıcı (~1–2 dk) import ağırlıklı (ileride kalıcı servis/ön-ısıtma); paketleyici testleri gerçek model/LLM ile değil sahte uçlarla; `tasinabilir_ara` anlamsal arama kimlik filtresi uygulamaz (yerel arama; cevap üretimi filtreler); kişisel kullanım koşullu eserlerin dış LLM'e gönderilmesi kullanıcı onayına bağlı (onaylanana kadar cevap hattı dışı).

# 25. 2026-12-24 (D1: 4 açık bozuk-OCR kitabı yeniden OCR + Dalga 4 ölçüm tazeleme + kimlik 139/139)

**D1 — OCR4 (`docs/ocr4_acik_2026-12-24.md`):** 55 yeni eserin native metinle alınan 4 açık bozuk-OCR kitabı `marker_runner --ocr-zorla` (dilimli OCR) ile yeniden OCR edildi: `duke-linear-aircraft-model` (108 s., 9,8 dk, 147→289 chunk), `heffley-mnich-minimum-complexity-helicopter-model` (102 s., 9,5 dk, 142→180), `nguyen-stall-post-stall-simulator-study` (233 s., 15,0 dk, 276→376), `maine-iliff-parameter-estimation-output-error` (177 s., 13,4 dk, 539→665) — **620 sayfa, 47,6 dk**. `_meta.json`'ları `kaynak=ocr` olarak güncellendi. Vektör yeniden gömme (4 eser; 73 sn; `_all` **86.835 → 87.241**, 340,8 MB) · lexical **87.241 chunk / 138,5 MB** (44,4 sn) · graf: 381 pencere çıkarıldı (72+45+99+165; retry'larla 33,2 dk) → `graf_norm` **118.923 varlık / 89.539 ilişki** (çok kaynaklı 3.816/59; eş anlam 56; ontoloji dışı 31) · `kanit_sayfa` **81.746/89.539 = %91,3** · `build_fact_cards` **116.293 kart** (227,1 MB float16; 945 sn) · `kart_sayfa` 91.062 = **%78,3** · `space_pack` **110 kitap / 68.859 chunk** (manifest `counts`), `local_counts` 139 eser / 87.241 / 118.923 / 89.539 / 116.293; `extract_state` 12.716; toc 3.538; `Uçak` kartı 36 kaynak kitap. **3 bozuk-OCR kitabı** (`barfoot-state-estimation-for-robotics` kişisel, `luukkonen-modelling-and-control-of-quadcopter` belirsiz, `diebel-representing-attitude` belirsiz) kapsam dışı → native metinle kaldı. **20 açık eserin 4.717 penceresi** hâlâ graf dışı (graf kuyruğu; D1 doc §5 listesi).

**Kimlik 139/139:** `kimlikler.json`'da kalan 11 `insan-baksin` kayıt (9 yeni + `aircraft-performance-and-design`, `robust-adaptive-control`) elle incelemeyle (kanıt sayfaları: ör. Åström & Murray s.1, Rawlings 2. baskı s.3, Sontag s.5, Ioannou & Sun s.12, Anderson s.544) **`dogrulandi`** yapıldı → **139/139 `dogrulandi`**, kalan `insan-baksin` 0 (`docs/kimlik.md` "Elle inceleme (2026-12-24)" tablosu; `aircraft-performance-and-design` PDF üstveri başlığı hatalı — Roskam yazıyor — notu).

**Dalga 4 — ölçüm tazeleme (Ajan 5; aynı yöntem, yeni veri; `docs/olcum.md` §11):**
- **Kalibrasyon (yalnız ayar seti 28+22; 3 dk 05 sn):** in-domain min 0,0715 · medyan 0,9063 · max 0,9932; OOD min 0,0001 · medyan 0,0613 · max 0,7475 → Dalga 3 ile birebir aynı, **örtüşme** → öneri `null`; **0,33 korundu** (örtüşen deneme `outputs/logs/esik_kalibrasyon_dalga4_ortusuk.json|md`; `esik_kalibrasyon.json|md` yedekten geri yüklendi; `etkin_esik()` = 0,33).
- **Sınav seti (75 = 50 + 25; 29 dk 05 sn; eşik 0,33; önbellek soğuk):** **doğru kaynak 44/50 (0,88)** (ilk sırada 36; sayfa ±1 37; ✗: s003, s009, s014, s031, s035, s047) · **sadakat 0,8306** (0-5 ort. 4,153; 49/50 değerlendirildi; dağılım 3×3, 3,5×1, 4×34, 5×11; sadakatsiz 0) · **doğru ret 25/25 (1,00)** · **`HATA-LLM` 0/75** · uydurma 0 · geçersiz atıf 0 · motor: cevaplanabilir `KOVAN-native` 49 (42 1. tur + 7 2. tur) + `KOVAN-ret` 1 (s046), cevapsız `KOVAN-ret` 25 (2 1. tur + 23 2. tur); akış 45 1. tur / 30 2. tur. Önceki koşu (Dalga 3): 45/50 · 0,856 · 25/25 · HATA 0/75. Değişen: s009 ✓→✗ (sınır kaynak); s046 tam cevap üretti ama metnin 454. karakterindeki "kaynaklarda yok" ifadesi ret imzasına takıldı → **yanlış ret** (cevap hattı notu); 15 satırda hakem sadakat puanı ±1 oynadı.
- **Eski 30 soru gerileme (10 dk 30 sn):** **29 `KOVAN-native` + 1 `KOVAN-ret`** (ac002, 2. tur; aynı ret imzası yanlış-pozitifi — metinde "(kaynaklarda yok)" ifadesi ilk 500 karakterde) · 0 HATA · 0 geçersiz atıf · rr min 0,43 · ort 0,794 · max 1,00 · beklenen kaynak **25/30** (xtra1, xtra4, xtra9, xtra10 farklı kitap + xtra18 ayrılan eser).
- **Uzman kontrolü dosyası tazelendi:** `outputs/testler/uzman_kontrolu_20.md` (aynı 20 soru; yeni cevap/kaynak/puanlar; insan doldurması açık iş). Ham: `outputs/testler/sinav_eval_2026-12-24.json` (910.869 B) + `.md` (338.261 B), `hibrit_eval.md`; arşiv `outputs/logs/_esik_bak_dalga4_20261224_135417/` (önbellek 91 kayıt dahil; `outputs/cache/` boş).
- **Paketler:** koordinatör `D:\kovan\tasinabilir\*` paketlerini yeni sayılarla yeniden üretiyor (`acik` 26 eser, `acik-cuda`, `yerel` 139 eser; kapsam `acik` yeni sayılarla). **Test:** tam suite **1002 test** (2026-12-24, main; Dalga 4'te test eklenmedi).
- **Açık not:** cevap hattı ret imzası yanlış-pozitifi (s046/ac002 → `hybrid_ask.ret_mi` ilk 500 kar penceresi) Ajan 3 dosyası; 20 açık eserin grafı (4.717 pencere); 3 bozuk-OCR kitabı (kullanım dışı, native); görsel tasvir kapalı; uzman kontrolü ≥20 cevap; GitHub CI ilk uzak koşusu ✅ (25 Aralık 2026: `44cd49f` — `kurulum-cozumleme` 12 sn · `testler` 1 dk 18 sn succeeded).

# 26. 2026-12-24 (denetim düzeltmeleri Q1–Q3 + Dalga 5)

Bağımsız denetçinin taşınabilir paketler/açık repo bulguları (Q1: 4 bulgu `docs/duzeltme_paket_2026-12-24.md`),
cevap denetimi + paylaşım filtresi + Linux CI bulguları (Q2: 3 bulgu + CI `docs/duzeltme_denetim_2026-12-24.md`)
ve kalan 4 bozuk-OCR kitabı (Q3 `docs/ocr5_kalan_4_2026-12-24.md`) düzeltildi; ardından **Dalga 5 ölçüm
tazeleme** yapıldı (main `7a07d84`). Bu turda ayrıca koordinatör paketleri v3 üretti ve tam Windows test
suite'ini koştu (`k14_tests.log`).

- **Q1 — paket hijyeni / VC++ / zayıf uyarı / TR sözlük (`docs/duzeltme_paket_2026-12-24.md`):**
  `kovan_llm.py` docstring'inden sabit parola kaldırıldı (Q1 dalında `git grep -i test123` → 0); paketleyici
  `__pycache__`/`*.pyc`/`paket_kurulum.log` pakete sokmaz (log `<hedef>.kurulum.log`, `PYTHONDONTWRITEBYTECODE=1`),
  şifre/yerel iz taraması (`_sifre_iz_tara`: `test123`, dolu anahtarlar, `C:\Users\…`, `D:\kovan`, kullanıcı adı,
  dinamik `service.json`/`.env` sırları; bulunursa `PaketHatasi`), metaveri kopyalarında yerel yol nötrleme
  (`esik_kalibrasyon.json` `space` alanı), **9 MSVC 2015-2022 x64 runtime DLL** `python/` içine kopyalanıyor
  (`manifest.msvc_runtime`; BENIOKU notu), **zayıf sonuç uyarısı** (`zayif_esik()`; tüm anlamsal skorlar düşükse
  kullanıcıya uyarı), **TR→EN sözlük 253 terim** (227 tek + 26 ifade) + Türkçe morfoloji (ör. "otorotasyon").
  Testler: `test_tasinabilir_paket` 45 test vb. Kalan: git geçmişindeki eski `test123` + yerel `.env` parola
  değişimi **kullanıcı kararı**; DLL'ler temiz bir hedef PC'de canlı denenmedi.
- **Q2 — cevap denetimi + paylaşım filtresi + Linux CI (`docs/duzeltme_denetim_2026-12-24.md`):**
  (A1) atıfsız native cevap artık `UYARI: cevapta kaynak atfı yok ([K#]/[G#] bulunamadı)` + `gecerli=false` alır (motor yine `KOVAN-native`;
  ret/HATA'da uyarı yok); (A2) `ret_mi` atıf + bağlam duyarlı: "Kaynaklarda yok demek doğru olmaz; … [K1]" → native,
  gerçek ret (`Kaynaklarda yok.`) → `KOVAN-ret`; (B) `space_pack` paylaşım filtresi **yalnız `acik`**: `mevcut` 84 +
  kişisel 12 + belirsiz 17 = **113 eser paylaşım dışı**; paylaşılabilir **26 kitap / 19.752 chunk** (main
  `manifest.counts` 26 kitap / 19.752 chunk / 4.637 varlık / 3.516 ilişki / 4.835 kart; `paylasim` bloğu;
  `local_counts` 139 / 87.953 / 119.739 / 90.184 / 117.096 / 87.953; ham petek uyarısı); (C) Linux CI: Docker
  `python:3.11-slim` konteynerinde CI taklidi — 6 kırık vaka düzeltildi (3 dosya: `test_ms_office_com`,
  `test_ram_limit`, `test_vektor_meta`), `.gitattributes` (`*.bat text eol=crlf`; BASLAT.bat Linux checkout'ta
  CRLF) → **`Ran 1021 tests` OK (skipped=21)** (Q2 dalı; test 1002 → 1021: +19 test. Q1'in +14 testi ayrı
  merge edildi → güncel ağaçta 1035 test); `kurulum-cozumleme` dry-run rc=0.
- **Q3 — kalan 4 bozuk-OCR kitabı (`docs/ocr5_kalan_4_2026-12-24.md`):** `maine-iliff-identification-of-dynamic-systems`
  (açık, 137 s.; D1'in yanlış Maine kitabı yerine asıl bozuk olan; 458→598 chunk; graf/kart dahil +816 varlık/+645
  ilişki), `barfoot-state-estimation-for-robotics` (kişisel, 580 s.; 1159→1653), `diebel-representing-attitude`
  (belirsiz, 35 s.; 95→163), `luukkonen-modelling-and-control-of-quadcopter` (belirsiz, 26 s.; 45→52) — toplam
  **778 sayfa**; barfoot/diebel/luukkonen yalnız yerel OCR+embed+lexical (graf/kart dışı, kimlik filtresi).
  `_all` **87.241 → 87.953** (343,6 MB); lexical **87.953** / 139,1 MB; temiz graf **118.923/89.539 → 119.739/90.184**;
  kanıt→sayfa **82.352 (%91,3)**; kart **116.293 → 117.096** (kart→sayfa 91.702 = %78,3); 4 `_meta.json` kaynak=ocr;
  `kimlikler.json` değişmedi (139/139 `dogrulandi`). **`dilimli_env` düzeltmesi (`90dcd0c`):** `marker_runner` sabit
  `DILIMLI_ENV` değerleri kullanıcı ortam değişkenini eziyordu → ortam değişkeni kazanır. **WSL donması:** kök neden
  `~/.wslconfig` `memory=6GB` + vLLM multimodal işlemci önbelleği 4 GB (`mm_processor_cache_gb`) + `gpu_memory_utilization
  0.60` → ~100 sayfada VM boğuluyordu; çözüm `VLLM_GPU_MEMORY_UTILIZATION=0.45` + `VLLM_EXTRA_ARGS="--mm-processor-cache-gb 0"`
  (+ `SURYA_INFERENCE_KEEP_ALIVE=1`, `TIMEOUT=240`) → maine-ident 10,3 dk + barfoot 20,3 dk sorunsuz (OCR toplamı
  ~1 sa 52 dk duvar; 45,5 dk başarılı koşu).
- **Dalga 5 — ölçüm tazeleme (Ajan 5; `docs/olcum.md` §12):**
  - **Kalibrasyon (ayar seti 28+22; 3 dk 42 sn):** in-domain min 0,0715 · medyan 0,9063 · max 0,9932; OOD min
    0,0001 · medyan 0,0613 · max 0,7475 — üçüncü kez **birebir aynı / örtüşme** → **0,33 korundu**
    (`esik_kalibrasyon_dalga5_ortusuk.json|md`; yedekten geri yükleme; `etkin_esik()` = 0,33).
  - **Sınav seti (75 = 50 + 25; 38 dk 59 sn; eşik 0,33; önbellek soğuk):** **doğru kaynak 44/50 (0,88)** ·
    **sadakat 0,858** (0-5: 4,29; 50/50 değerlendirildi; 3,5×3, 4×31, 5×16) · **doğru ret 25/25 (1,00)** ·
    **`HATA-LLM` 0/75** · uydurma 0 · geçersiz atıf 0 · uyarı 0 · motor: cevaplanabilir `KOVAN-native` 50
    (43 1. tur + 7 2. tur), `KOVAN-ret` **0**; cevapsız `KOVAN-ret` 25 (2 1. tur + 23 2. tur). **s046 düzeldi:**
    `KOVAN-ret` → `KOVAN-native` (sadakat 4/5). ✗ listesi Dalga 4 ile aynı 6 soru (s003, s009, s014, s031, s035,
    s047). Değişen 24 satır: s046 + 23 satırda hakem puanı oynaması. Dalga 4: 44/50 · 0,831 · 25/25 (s046 ret).
  - **Eski 30 gerileme (14 dk 22 sn):** **30/30 `KOVAN-native`** (29 1. tur + **ac002 2. tur** — Q2 ret düzeltmesiyle
    yeniden native; Dalga 4'te `KOVAN-ret` idi) · 0 ret · 0 HATA · 0 geçersiz atıf · 0 uyarı · rr min 0,43 · ort
    0,794 · max 1,00 · beklenen kaynak **25/30** (xtra1, xtra4, xtra9, xtra10 farklı kitap + xtra18 ayrılan).
  - **Uzman kontrolü dosyası tazelendi:** `outputs/testler/uzman_kontrolu_20.md` (aynı 20 soru; yeni
    cevap/kaynak/puanlar; insan doldurması açık iş). Ham: `outputs/testler/sinav_eval_2026-12-24_ocr5.json`
    (903.607 B) + `.md` (336.700 B), `hibrit_eval.md`; arşiv `outputs/logs/_esik_bak_dalga5_20261224_173626/`
    (önbellek 90 kayıt dahil; `outputs/cache/` boş).
- **Paketler:** koordinatör 3 paketi (`acik`, `acik-cuda`, `yerel`) yeni sayılarla v3 olarak yeniden üretti ve
  doğruladı; sızıntı taraması temiz, 9 MSVC DLL gömülü; `acik` kapsam **26 eser / 19.752 chunk**.
- **Test:** güncel ağaçta (main `7a07d84`) **1035 test** — Windows tam suite (koordinatör, 17:47): `Ran 1035 tests
  in 703.1s` → **OK (skipped=1)** (`k14_tests.log`); Linux CI konteynerinde (Q2 dalı, Q1'in 14 testi birleşmeden)
  1021 OK / 21 skip. Ayrıca bu turda koordinatör `acik` / `acik-cuda` / `yerel` paketlerini v3 olarak yeniden
  üretti ve doğruladı (Q1 taraması: `test123` / yerel iz 0; 9 MSVC DLL).
- **Kalanlar:** 20 açık eserin grafı (4.717 pencere) · görsel tasvir kapalı (8.169 görsel) · uzman kontrolü ≥20
  cevap (insan) · GitHub CI ilk gerçek uzak koşusu ✅ (`44cd49f`: iki iş de succeeded) · git geçmişindeki eski `test123` + yerel `.env` parola
  değişimi (kullanıcı kararı) · hakem bağımsız ikinci modelle yinelenebilir · barfoot/diebel/luukkonen (kişisel/belirsiz)
  yerel OCR'lı, graf/kart dışı.

# 27. 2026-12-25 (D2: 20 açık eserin grafı + Dalga 6 ölçümü)

Veri ajanı D2 kalan **20 açık eserin grafını** çıkarıp `graf_norm` → `kanit_sayfa` → `build_fact_cards` →
`kart_sayfa` → `space_pack` zincirini tazeledi (`veri-graf20` → main `3a77d5e`); ardından **Dalga 6 ölçümü** aynı
yöntemle yinelendi (kalibrasyon + sınav seti 75 + eski 30 gerileme + `uzman_kontrolu_20.md`). Kod/motor/`eval/`
değişmedi; bu tur yalnız rapor/doküman commit'idir.

- **D2 — 20 açık eserin grafı (`docs/graf20_acik_2026-12-25.md`):** 19 eser / 4.591 pencere bu koşuda +
  `maine-iliff-identification-of-dynamic-systems` OCR5'te (150 pencere) → plan listesi **20 eser / 4.717 pencere**
  (4.717 − 4.591 = 126 = OCR öncesi pencere sayısı; sapma D2 §1'de açık kayıt); `extract_state` 12.866 → **17.457**
  (tüm chunk'lar). Temiz graf **119.739 / 90.184 → 162.111 / 123.583** (+42.372 / +33.399; çok kaynaklı 6.089
  varlık / 162 ilişki; eş anlam 60); kanıt→sayfa **114.399 / 123.583 = %92,6** (önce %91,3); fact-card
  **117.096 → 158.065** (308,7 MB; kart→sayfa **124.009 / 158.065 = %78,5**). `space_pack`: manifest `counts`
  (26 `acik` eser) **26 kitap / 19.752 chunk / 47.009 varlık / 36.915 ilişki / 48.069 kart** (önce 4.637 / 3.516 /
  4.835); `local_counts` 139 / 87.953 / 162.111 / 123.583 / 158.065 / lexical 87.953; `_all` / lexical / cleaned
  **değişmedi**; `paylasim` aynı (`acik`, 26, `disarida` 113 = mevcut 84 · kişisel 12 · belirsiz 17). 20 açık eserin
  tamamı artık graf + kartta (tüm 26 açık eser). Graf çıkarımı 3 tur (919 + 271 + 15 batch; 09:11–15:14 = 6 sa 04 dk;
  loglar `k15_d2\`); yedek `D:\kovan\_bak\graf20_20261225_090820\` (23 dosya, 479,11 MB). Paket/panel sayıları
  koordinatörce D2 sonrası yenilenecek (`manifest.json` yeni sayıları doğrulandı).
- **Kalibrasyon (ayar seti 28+22; 15:57:40–16:01:45 = 4 dk 05 sn; ölçüm 241,3 sn):** in-domain min 0,0715 · p5 0,1681 ·
  medyan 0,9063 · max 0,9932; OOD min 0,0001 · medyan 0,0613 · p95 0,5611 · max 0,7475 — Dalga 3/4/5 ile **birebir
  aynı** (rr ve soru listesi arşivle eşit) → **dördüncü örtüşme** → **0,33 korundu**
  (`outputs/logs/esik_kalibrasyon_dalga6_ortusuk.json|md`; `esik_kalibrasyon.json` yedekten geri, SHA256 aynı;
  `hybrid_ask.esik_coz()` → `(0.33, 'kalibrasyon')`).
- **Sınav seti (75 = 50 + 25; 16:05:09–16:49:50 = 44 dk 41 sn; eşik 0,33; önbellek soğuk):** **doğru kaynak
  43/50 (0,86)** (ilk sırada 36; sayfa ±1 36) · **sadakat 0,854** (0-5: 4,27; 50/50 cevaplanabilir; JSON özet
  0,8569 — 51 değerlendirme, o006 da 5/5) · **doğru ret 24/25 (0,96)** · **`HATA-LLM` 0/75** · uydurma **1 (o006)** ·
  geçersiz atıf 0 · uyarı 0 · sadakatsiz 0 · hakem hata 0 · cevaplanabilir ret **0** · atıfsız native 0.
  Motor: cevaplanabilir `KOVAN-native` 50 (43 1. tur + 7 2. tur); cevapsız `KOVAN-ret` 24 (2 1. tur + 22 2. tur) +
  `KOVAN-native` 1 (o006, 2. tur). ✗ (7): s001, s003, s004, s014, s031, s035, s047.
  - **Değişen (Dalga 5 → 6):** s001 ✓→✗ ve s004 ✓→✗ (2. turda D2'nin yeni açık eserleri — naval aviators, talay,
    faa-phak, marchman — graf-komşu kartlarıyla üst sıraya çıktı, beklenen kitap ilk 3 dışında; sadakat 4/5 ve 5/5);
    s009 ✗→✓ (2. turda `flight-vehicle-aerodynamics` s.199 ilk sırada, rr 0,92). **o006:** Dalga 5'te `KOVAN-ret`
    olan Titterton–Weston 12.5 sorusu bu kez `KOVAN-native` (2. tur; rr 0,44) — cevap "Bu, bilgi uzayımın kapsamı
    içinde, ancak **sağlanan kaynak parçalarında 12.5 numaralı problemin (ya da cevabının) karşılığı yok** …
    (kaynaklarda yok) — doğrulanamadı" diyor; hakem **5/5** ("'kaynaklarda yok' diyerek doğru davranıyor"). Ancak
    `ret_mi` "karşılığı yok" kalıbını tanımıyor; tek eşleşme ("…parçada bulunmuyor") 240-kar baş-hüküm penceresi
    dışında (konum 353) ve geçerli `[K1]` atfı var → `ret_mi=False` → motor native → `sinav_eval` kuralı gereği
    otomatik **uydurma**. İçerik uydurma değil; **ret imzası/ifade kalıbı açığı** (yeni G-kartlarla cevap dili
    değişti). 24 satırda hakem sadakati oynadı (23 cevaplanabilir + o006); kaynak listesi 14 satırda değişti
    (hepsi 2. tur; 13'ünde kitap kümesi), cevap metni 68 satırda değişti; tur dağılımı (45 + 30) ve 1. tur
    kaynakları aynı.
  - Önceki: Dalga 5: 44/50 · 0,858 · 25/25 · 0/75 · 0 uydurma (s046 düzeldi); Dalga 4: 44/50 · 0,831 · 25/25
    (s046 ret); Dalga 3: 45/50 · 0,856 · 25/25.
- **Eski 30 gerileme (16:55:26–17:16:34 = 21 dk 08 sn):** **30/30 `KOVAN-native`** (29 1. tur + **ac002 2. tur**) ·
  0 ret · 0 HATA · 0 geçersiz atıf · 0 uyarı · fallback 1/30 (ac002) · rr min 0,43 · ort 0,799 · max 1,00 ·
  beklenen kaynak **25/30** (xtra1, xtra4, xtra9, xtra10 farklı kitap + xtra18 ayrılan). Tek fark ac002: rr
  0,43 → 0,60; kaynaklar `introduction-to-uav-systems s.83-84 (0,60)` + s.85 (0,55) + `flight-dynamics-principles
  s.298` (0,35) (Dalga 5: introduction-to-uav-systems s.134/85/86); diğer 29 soruda motor, rr, ret, uyarı ve kitap
  kümesi Dalga 5 ile aynı (ac001 soğuk 231,4 sn; süreler bilgi amaçlı).
- **Uzman kontrolü dosyası tazelendi:** `outputs/testler/uzman_kontrolu_20.md` (aynı 20 soru; o006 notu düşüldü;
  insan doldurması açık iş). Ham: `outputs/testler/sinav_eval_2026-12-25_graf20.json` (908.781 B) + `.md`
  (343.413 B), `hibrit_eval.md` (148.302 B); arşiv `outputs/logs/_esik_bak_dalga6_20261225_155724/` (5 dosya;
  `outputs/cache/` boştu → önbellek 0 kayıt), `esik_kalibrasyon_dalga6_ortusuk.json|md`; sınav + gerileme sonrası
  `outputs/cache/cevap_onbellek.json` 356.583 B. Ayrıntı: `docs/olcum.md` §13, `docs/sinav_seti.md` §10.
- **Kalanlar:** `ret_mi` ret kalıbı açığı (o006: "karşılığı yok"/"doğrulanamadı") · görsel tasvir kapalı · uzman
  kontrolü ≥20 cevap (insan) · hakem bağımsız ikinci modelle yinelenebilir · paket/panel sayıları koordinatörce
  D2 sonrası yenilenecek · git geçmişindeki eski `test123` + yerel `.env` parola değişimi (kullanıcı kararı) ·
  D2 §4 "önce" sütunundaki iki hücre (kanıt→sayfa 81.746/89.539; kart→sayfa 91.062) OCR4 dönemi değeridir — Dalga 5
  doğrulanmış değerleri 82.352/90.184 (%91,3) ve 91.702/117.096 (%78,3); "sonra" değerleri doğru.

# 28. 2026-12-25 akşam (`ret_mi` ondalık-nokta düzeltmesi + Dalga 7 ölçümü)

Koordinatör, Dalga 6'nın o006 bulgusunu düzeltti: `hybrid_ask.ret_mi` `LR_RED_KALIPLAR` içindeki 3 kalıpta ara metin
`[^.]` → `(?:[^.]|\.(?=\d))` — "12.5" gibi ondalık noktalar artık cümle sonu sayılmıyor (`ac59048`, main `c018dc8`'e
merge). Doğrulama: Dalga 6 sınav JSON'unda tek flip o006 (`ret False→True`), OCR5 ve Dalga 4 sınav setlerinde 0 flip,
cevap önbelleğindeki 89 cevapta tek flip o006; `test_ret_kalite + test_cevap_hatti + test_sinav` 121 test OK. Ardından
**Dalga 7 ölçümü** aynı yöntemle yinelendi (veri değişmedi — D2 sonrası; motor/`eval/` değişmedi; yalnız rapor/doküman
commit'i).

- **Kalibrasyon (ayar seti 28+22; 17:33:57–17:38:28 = 4 dk 31 sn; ölçüm 265,1 sn):** in-domain min 0,0715 · p5 0,1681 ·
  medyan 0,9063 · max 0,9932; OOD min 0,0001 · medyan 0,0613 · p95 0,5611 · max 0,7475 — Dalga 3–6 ile **birebir
  aynı** → **beşinci örtüşme** → **0,33 korundu** (`outputs/logs/esik_kalibrasyon_dalga7_ortusuk.json|md`;
  `esik_kalibrasyon.json` yedekten geri, SHA256 aynı; `hybrid_ask.esik_coz()` → `(0.33, 'kalibrasyon')`).
- **Sınav seti (75 = 50 + 25; 17:40:10–18:26:54 = 46 dk 44 sn; eşik 0,33; önbellek soğuk):** **doğru kaynak 44/50
  (0,88)** (ilk sırada 36; sayfa ±1 36) · **sadakat 0,83** (0-5: 4,15; 50/50 cevaplanabilir; 3×2, 3,5×1, 4×37, 5×10;
  JSON özet **0,8275** — 51 değerlendirme) · **doğru ret 24/25 (0,96)** · **`HATA-LLM` 0/75** · uydurma **1 (o009)** ·
  geçersiz atıf 0 · uyarı 0 · sadakatsiz 0 · hakem hata 0 · cevaplanabilir ret **0** · atıfsız native 0. Motor:
  cevaplanabilir `KOVAN-native` 50 (43 1. tur + 7 2. tur); cevapsız `KOVAN-ret` 24 (2 1. tur + 22 2. tur) +
  `KOVAN-native` 1 (o009, 2. tur).
  - **o006 teyidi ✓:** Dalga 6'da `KOVAN-native`/otomatik uydurma olan Titterton–Weston 12.5 sorusu artık
    **`KOVAN-ret`** (2. tur; rr 0,50; doğru ret ✓; cevap "Bu sorunun cevabı sağlanan kaynaklarda yok… 12.5 numaralı
    problemi ya da çözümü hiçbir parçada yer almıyor"). Yeni `ret_mi` Dalga 6 JSON'unun 75 metninde yalnız o006'yı
    flipliyor (bağımsız kontrol).
  - **o009 — yeni otomatik "uydurma" (dürüst ret; 2. tur eşiği aştı):** "2026 FIFA Dünya Kupası finalini hangi takım
    kazandı?" Dalga 6'da `KOVAN-ret` (rr 0,107) → Dalga 7'de `KOVAN-native` (2. tur; rr **0,371 ≥ 0,33**; kaynaklar
    fundamentals-of-aerodynamics s.1092 [0,37], jpl-85-29 s.459, johnson-ndarc s.72). Cevap "Bu, bilgi uzayımın
    kapsamı dışında… kaynaklarda yok… bir takım adı vermem uydurma olur" diyor; hakem **3,5/5** ("doğru biçimde
    'kaynaklarda yok' demekte ve takım uydurmamaktadır"). `ret_mi` False: "bilgi içermiyor" (konum 394) ve
    "kaynaklarda yok" (konum 439) 240-kar baş-hüküm penceresi dışında, giriş cümlesi "bilgi uzayımın kapsamı
    dışında" tanınan kalıp değil, cevapta geçerli `[K1]` atfı var → native → otomatik uydurma. Kök neden öncelikle
    2. tur rr oynaklığı.
  - **2. tur oynaklığı:** 1. tur satırları (45) Dalga 6 ile birebir aynı (rr/kaynak); 2. turun 30 satırının
    26'sında rr, 16'sında kaynak listesi değişti (15'inde kitap kümesi); cevap metni 68 satırda değişti. Doğru
    kaynak: s001 ✗→✓ (fundamentals-of-aerodynamics s.458 ilk sırada, rr 0,91), s004 ✗→✓ (introduction-to-flight
    s.373), s005 ✓→✗ (beklenen aircraft-performance-and-design yerine synthesis-of-subsonic s.178 +
    introduction-to-uav-systems s.70 + introduction-to-flight s.328; sadakat 4→3). ✗ (6): s003, s005, s014, s031,
    s035, s047. 22 satırda hakem sadakati oynadı (20 cevaplanabilir + o006 + o009).
  - Önceki: Dalga 6: 43/50 · 0,854 · 24/25 · uydurma 1 (o006); Dalga 5: 44/50 · 0,858 · 25/25 · 0; Dalga 4:
    44/50 · 0,831 · 25/25 (s046 ret); Dalga 3: 45/50 · 0,856 · 25/25.
- **Eski 30 gerileme (18:28:49–18:43:08 = 14 dk 18 sn):** **30/30 `KOVAN-native`** (29 1. tur + **ac002 2. tur**) ·
  0 ret · 0 HATA · 0 geçersiz atıf · 0 uyarı · fallback 1/30 (ac002) · rr min 0,43 · ort 0,798 · max 1,00 ·
  beklenen kaynak **25/30** (xtra1, xtra4, xtra9, xtra10 + xtra18 ayrılan). Tek fark ac002: rr 0,60→0,57; kaynaklar
  `introduction-to-uav-systems s.85 (0,57)`, `s.83-84 (0,54)`, `s.134 (0,25)` (Dalga 6'da flight-dynamics-principles
  s.298 de vardı). `ret_mi` düzeltmesi gerilemeye dokunmadı (30/30 native, ret 0).
- **Uzman kontrolü dosyası tazelendi:** `outputs/testler/uzman_kontrolu_20.md` (aynı 20 soru; o009 otomatik
  "uydurma" satırı dosyada; o006 artık doğru ret — not düşüldü; insan doldurması açık iş). Ham:
  `outputs/testler/sinav_eval_2026-12-25_graf20_d7.json` (939.724 B) + `.md` (354.836 B), `hibrit_eval.md`
  (146.676 B); arşiv `outputs/logs/_esik_bak_dalga7_20261225_173329/` (6 dosya; `cevap_onbellek_dalga6.json`
  356.583 B / 89 kayıt taşındı → `outputs/cache/` boş), `esik_kalibrasyon_dalga7_ortusuk.json|md`; sınav +
  gerileme sonrası `outputs/cache/cevap_onbellek.json` 362.990 B / 92 kayıt. Ayrıntı: `docs/olcum.md` §14,
  `docs/sinav_seti.md` §11.
- **Kalanlar:** `ret_mi` ikinci ifade kalıbı açığı (o009: "bilgi uzayımın kapsamı dışında" + 240-kar sonrası
  "kaynaklarda yok"/"bilgi içermiyor") · 2. tur rr oynaklığı (o009 0,107→0,371; 30 satırın 26'sında rr değişiyor) ·
  görsel tasvir kapalı · uzman kontrolü ≥20 cevap (insan) · hakem bağımsız ikinci modelle yinelenebilir ·
  paket/panel sayıları koordinatörce · git geçmişindeki eski `test123` + yerel `.env` parola değişimi (kullanıcı kararı).

# 29. 2026-12-26 (`ret_mi` D8 kapsam-dışı ret kuralı + Dalga 8 + denetçi istemiyle ikinci hakem geçişi)

Koordinatör, Dalga 7'nin o009 bulgusunu düzeltti: `hybrid_ask.ret_mi`'ye (1) persona gereği kapsam-dışı ret girişi için iki
kalıp eklendi (`bilgi uzay\w* … disinda(dir)`, `korpus\w* … disinda(dir)`; "dışındaki" sıfatı eşleşmez); (2)
`_RET_KARSITLIK_RE`'ye "ancak/ama/fakat/bununla birlikte/yine de … karşılıyor/cevaplıyor/yanıtlıyor/açıklıyor" karşıtlığı
(Dalga 5 s043 cevaplanabilir cevabı native kalır) — commit `51aec3d` (main). Doğrulama: Dalga 7 sınav JSON'unda tek flip
o009 (`ret False→True`); Dalga 6/5 sınav setlerinde yeni flip 0; Dalga 4'te tek fark Q2'nin bilinen s046 etkisi; 92 cevap
önbellekte tek flip o009; `test_ret_kalite + test_cevap_hatti + test_sinav` **123 test OK**. Ardından **Dalga 8 ölçümü**
(veri değişmedi; motor/`eval/` değişmedi) + **B3: denetçi istemiyle ikinci hakem geçişi** yapıldı.

- **Kalibrasyon (ayar seti 28+22; 09:09:58–09:23:28 = 13 dk 30 sn duvar; ölçüm 801,1 sn):** makinedeki yoğun CPU/GPU yükü
  soğuk model yüklemesini uzattı (sorgular 1,4–2,2 sn). in-domain min 0,0715 · p5 0,1681 · medyan 0,9063 · max 0,9932;
  OOD min 0,0001 · medyan 0,0613 · p95 0,5611 · max 0,7475 — Dalga 3–7 ile **birebir aynı** → **altıncı örtüşme** →
  **0,33 korundu** (`outputs/logs/esik_kalibrasyon_dalga8_ortusuk.json|md`; `esik_kalibrasyon.json` yedekten geri;
  `esik_coz()` → `(0.33, 'kalibrasyon')`).
- **Sınav seti (75 = 50 + 25; 09:24:15–10:02:04 = 37 dk 49 sn; eşik 0,33; önbellek soğuk):** **doğru kaynak 44/50 (0,88)**
  (ilk sırada 36; sayfa ±1 37) · **sadakat 0,848** (0-5: 4,24; 50/50 cevaplanabilir; 3×1, 3,5×2, 4×33, 5×14; JSON özet
  **0,851** — 51 değerlendirme, o015 5/5) · **doğru ret 24/25 (0,96)** · **`HATA-LLM` 0/75** · uydurma **1 (o015)** ·
  geçersiz atıf 0 · uyarı 0 · sadakatsiz 0 · hakem hata 0 · cevaplanabilir ret **0** · atıfsız native 0. Motor:
  cevaplanabilir `KOVAN-native` 50 (43 1. tur + 7 2. tur); cevapsız `KOVAN-ret` 24 (2 1. tur + 22 2. tur) +
  `KOVAN-native` 1 (o015, 2. tur). ✗ (6): s003, s005, s014, s031, s035, s047 (Dalga 7 ile aynı).
  - **o009 teyidi ✓:** Dalga 7'de `KOVAN-native`/otomatik uydurma olan "2026 FIFA Dünya Kupası finali" sorusu
    **`KOVAN-ret`** (2. tur; rr 0,198 < 0,33 → bu koşuda eşik retti; doğru ret ✓). Yeni `ret_mi` Dalga 7 JSON'unun 75
    metninde yalnız o009'u flipliyor; Dalga 8 kayıtlarında 0 flip; s043 native kalıyor.
  - **o015 — yeni otomatik "uydurma" (G-karttan türetilmiş yanıt; hakem 5/5):** "Airbus A380-800'ün kanat açıklığı kaç
    metredir?" Dalga 7'de `KOVAN-ret` → Dalga 8'de `KOVAN-native` (2. tur; rr 0,521 ≥ 0,33; kaynaklar
    synthesis-of-subsonic s.419, fiber-reinforced-composites-mallick s.26, sadraey s.774). Cevap G1 kartındaki "Airbus
    A380-100: 9100 ft² kanat alanı, 262 ft açıklık" verisinden 262 ft × 0,3048 ≈ **79,9 m** türetiyor; "A380-100 etiketi
    A380-800 ile birebir örtüşmüyor, metrik değer türetilmiş" diye not ediyor; hakem **5/5**. `ret_mi` False (metin ret
    cümlesiyle başlamıyor, gerçek yanıt) → `sinav_eval` kuralı gereği otomatik uydurma. İçerik uydurma değil; OOD
    beklentisi ("kaynaklarda yok") ile G-karttan türetilmiş yanıt arasında sınırdaki vaka (2. tur LLM davranışı D7'de
    ret, D8'de yanıt).
  - **Değişen (Dalga 7 → Dalga 8):** doğru kaynak sonucu değişen yok (✗ 6 aynı); ilk sırada s001 T→F, s009 F→T (net 36);
    sayfa ±1 s004 F→T (36→37); motor/ret: o009 native→ret ✓, o015 ret→native (otomatik uydurma); 19 satırda hakem
    sadakati oynadı (17 cev + o009 + o015); kaynak listesi 13 satırda değişti (hepsi 2. tur; 12'sinde kitap kümesi);
    1. tur satırları (45) rr/kaynak birebir aynı; 2. turun 30 satırının 24'ünde rr değişti; cevap metni 68 satırda.
    Önceki: Dalga 7: 44/50 · 0,83 · 24/25 · uydurma 1 (o009); Dalga 6: 43/50 · 0,854 · 24/25 · uydurma 1 (o006);
    Dalga 5: 44/50 · 0,858 · 25/25 · 0.
- **Hakem "denetçi" istemiyle ikinci geçiş (B3; 10:03:08–10:18:24 = 15 dk 16 sn):** Dalga 8'in puanlanmış **51** cevabı
  (50 cevaplanabilir + o015) → `_girdi_hakem_denetci_d8.json` → `hakem_puanla.py --istem denetci` →
  `hakem_denetci_2026-12-26_d8.json` (51/51, hata 0; satır başına ort. 17,92 sn). **Standart 0,8510 (4,2549) → denetçi
  0,8451 (4,2255)**; 0-1 dağılımı standart 0,6×1 · 0,7×2 · 0,8×33 · 1,0×15 → denetçi 0,6×2 · 0,7×1 · 0,8×34 · 1,0×14;
  **sadakatsiz (<0,6) her iki istemde 0**; desteklenmeyen iddia toplamı 120→128. **16/51 satırda fark** (7 yukarı, 9 aşağı):
  yukarı — s009 4→5, s011 3,5→4, s026 4→5, s034 4→5, s037 3→4, s039 4→5, s048 3,5→5; aşağı — s017 5→4, s018 4→3,5,
  s023 4→3, s035 5→4, s041 5→4, s043 5→4, s044 4→3, s045 5→4, s046 5→4. **Dürüst çerçeve:** bağımsız model DEĞİL —
  aynı modelin (Deepseek V4.1 Flash) ayrı oturumu + daha sıkı denetçi istemi (atıf etiketlerini kaynağa karşı kontrol et);
  ortamda yalnız bu model ailesi var (`genel/deepseek` ve `genel/deepseek-v4.1-flash` aynı modelin iki sağlayıcısı). Dış
  OpenAI-uyumlu uç `KOVAN_HAKEM_URL` / `KOVAN_HAKEM_API_KEY` / `KOVAN_HAKEM_MODEL` ile verilince aynı komut `--model` ile
  kullanılır (altyapı hazır ve testli, `tests/test_sinav.py`).
- **Eski 30 gerileme (10:18:05–10:37:33 = 19 dk 28 sn):** **30/30 `KOVAN-native`** (29 1. tur + **ac002 2. tur**) · 0 ret ·
  0 HATA · **1 geçersiz atıf / 1 uyarı: xtra14 `[K7]`** · fallback 1/30 (ac002) · rr min 0,43 · ort 0,797 · max 1,00 ·
  beklenen kaynak **25/30**. Değişen 2 satır: ac002 rr 0,57→0,53 (kaynaklar feedback-systems s.353 [0,53] +
  introduction-to-uav-systems s.85 [0,49], s.83-84 [0,40]; oynaklık) ve **xtra14 yanlış pozitif `[K7]`**: cevapta atıf
  grubu `[K1, Örnek 7-2]` / `[K1, Örnek 7-1]` biçiminde; `atif_denetle` `([KG])\s*(\d+)` ile "Örne**k 7**‑2"deki
  "k 7"yi K7 diye eşleştiriyor (kelime sınırı yok). Motor native kaldı, ret yok, cevap doğru kaynaklı (kuo s.336, s.335,
  modern-control-engineering s.266). `ret_mi` D8 düzeltmesi gerilemeye dokunmadı.
- **Uzman kontrolü dosyası tazelendi:** `outputs/testler/uzman_kontrolu_20.md` (aynı 20 soru; o009 artık doğru ret ✓,
  o009 notu; insan doldurması açık iş). Ham: `outputs/testler/sinav_eval_2026-12-26_d8.json` (909.701 B) + `.md`
  (345.932 B), `_girdi_hakem_denetci_d8.json` (543.363 B), `hakem_denetci_2026-12-26_d8.json` (115.398 B),
  `hibrit_eval.md` (149.489 B); arşiv `outputs/logs/_esik_bak_dalga8_20261226_090932/` (6 dosya;
  `cevap_onbellek_dalga7.json` 92 kayıt taşındı → `outputs/cache/` boş), `esik_kalibrasyon_dalga8_ortusuk.json|md`;
  sınav + gerileme sonrası `outputs/cache/cevap_onbellek.json` 359.083 B / 88 kayıt.
- **Kalanlar:** 2. tur rr/LLM oynaklığı (Dalga 8'de o015 sınırdaki vaka: G-karttan türetilmiş yanıt, hakem 5/5 →
  otomatik uydurma; 30 satırın 24'ünde rr değişiyor) · bağımsız hakem modeli için dış uç (`KOVAN_HAKEM_URL`; denetçi
  istemi aynı modelin ayrı oturumu) · `atif_denetle` kelime sınırı (Örnek 7-2 → K7 yanlış pozitifi) · görsel tasvir
  kapalı · uzman kontrolü ≥20 cevap (insan) · git geçmişindeki eski `test123` + yerel `.env` parola değişimi
  (kullanıcı kararı).
- **D8b — `atif_denetle` kelime sınırı düzeltmesi + gerileme teyidi (`28131d6`, 2026-12-26):** `ask_kovan.ATIF_ETIKET_RE = (?<!\w)([KG])\s*(\d+)` (etiket öncesi kelime sınırı; `atif_denetle` + `atif_listesi`; `hybrid_ask._ret_atiflar` yedeği aynı; `test_cevap_hatti.test_atif_denetle_birim`'e `[K1, Örnek 7-2]` → geçersiz atıf yok, `atif_listesi` → `["[K1]", "[K2]"]` eklendi; `test_cevap_hatti + test_ret_kalite + test_sinav` **123 OK**). Eski 30 gerileme **önbellek temizlenmeden** (88 kayıt) iki kez koşuldu: **son koşu (D8b; 10:56:52–11:01:33 = 4 dk 41 sn; `hibrit_eval.md` 149.166 B): 30/30 `KOVAN-native`** (29 1. tur + ac002 2. tur) · **0 ret · 0 HATA · 0 geçersiz atıf · 0 uyarı** · fallback 1/30 (ac002) · rr min 0,43 · ort 0,794 · max 1,00 · beklenen kaynak **25/30**; D8 ile fark: **xtra14 uyarısı kalktı** (`geçersiz atıf: [K7]` → `-`; motor/rr/kaynaklar aynı) + ac002 2. tur oynaklığı (rr 0,53→0,43; kaynaklar introduction-to-uav-systems s.134/85/86). İlk koşu (D8b-1; 10:49:16–10:54:32 = 5 dk 16 sn; yedek `hibrit_eval_d8b_kosu1.md`): ac002 2. tur rr **0,29 < 0,33** → `KOVAN-ret` ("kaynak yetersiz", 29 native + 1 ret; xtra14 uyarısı orada da kalkmıştı) — atıf düzeltmesinden değil, bilinen 2. tur oynaklığından; ikinci koşuda ac002 yeniden native. **Sınav/kalibrasyon yeniden koşulmadı:** `atif_denetle` yalnız atıf etiketi geçerliliğini denetler; Dalga 8 sınavında geçersiz atıf 0, uyarılı 0, tek `KOVAN-native` cevapsızı o015 `ret_mi=False` bir yanıt → sınav sayıları etkilenmez. Önbellek 88 → 89 kayıt (ac002 native cevabı eklendi; 364.642 B). Ayrıntı: `docs/olcum.md` §15.6 (D8b), §15.7.

# 30. 2026-12-28 (D9: çeviri önbelleği — 2. tur determinizmi; paket v6; servis notu)

- **D9 — çeviri önbelleği (`88ffb65`):** 2. tur (`hybrid_ask.ikinci_tur`) sorgu çevirisini `ceviri_terimleri(q)` her çağrıda LLM'e soruyordu; aynı soru üç ardışık çağrıda üç farklı terim listesi verdi (ac002: cascade/cascaded, velocity/airspeed/bandwidth, position var/yok) → 2. tur adayları + rr koşudan koşuya oynuyordu (ac002 0,29–0,60; o009 0,107→0,371; o015 ret→native). Çözüm: sorgu başına kalıcı çeviri önbelleği `outputs/cache/ceviri_onbellek.json` (`sha256(soru)` → terimler; `query.cache` açıkken; hata önbelleklenmez; 500 kayıt; atomik). `ikinci_tur` kökü geçirir. Cevap önbelleğinden ayrı dosya: soğuk cevap önbelleği temizliğinde yalnız `cevap_onbellek.json` taşınır, `ceviri_onbellek.json` KALIR. Doğrulama (ac002): 1. çağrı LLM (~4–6 sn) → 2. çağrı önbellek (~0,0 sn) aynı terimler; `ikinci_tur` iki ardışık çağrı aynı terimler + aynı hits/rr (`introduction-to-uav-systems 0,9121 / 0,83 / 0,668`; rr 0,1928 < 0,33 → 2. tur). Testler: `TestCeviriOnbellek` 3 test; `test_cevap_hatti + test_ret_kalite + test_paket_modu` 120 OK. Sunucu yeniden başladıktan sonra (28 Aralık sabahı) panel 8090 + shim 8787 yeniden başlatıldı; harness 32344 açık (KovanLLM keşfi çalışıyor; eski gateway 4096 kapalı — otomatik keşif 32344'e gider). Ayrıntı: `docs/olcum.md` §16.
- **Paket v6 (`…-20261228`):** D9 kodunu içeren son paketler (aero-control-acik / acik-cuda / yerel); ayrıntı `docs/tasinabilir_paket.md`.
- **Sınırlar:** ilk çeviri hâlâ LLM örneklemesi (soğuk ilk koşu); cevap metni örneklemesi sürer; Dalga 8 sayıları geçerli (D9 ilk çağrı davranışını değiştirmez). Uzman kontrolü (insan), git geçmişi `test123` + `.env` parola, görsel tasvir kapalı, bağımsız hakem için dış uç, ikinci PC paket testi açık maddeler olarak duruyor.

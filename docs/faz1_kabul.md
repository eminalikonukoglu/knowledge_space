> **Not:** Bu, 10 soruluk ilk kabul koşusudur (tarihsel). Genişletilmiş 30 soruluk güncel kabul: [`faz1_kabul_30.md`](faz1_kabul_30.md) — 30/30.

# Faz 1 Kabul Raporu — aero-control (10 altın soru)

Tarih: 2026-12-21 · Motor: hibrit yönlendirici (`hybrid_ask.py`, eşik rr < 0.15 → LightRAG fallback)
· Fact-cards (Kaldıraç 3) AÇIK · Persona wiring AÇIK · Soru seti: 10 (`eval/questions.yaml`)

## Kabul kriteri

> 10 altın soruda ≥ 7/10 kaynak atıflı, doğru cevap.

**Sonuç: 10/10 — SAĞLANDI.**

## Koşu tablosu (hibrit_eval.md, 2026-12-21)

| Soru | Motor | En iyi rr | Arama sn | Üretim sn | Toplam sn | Atıf | Değerlendirme |
|---|---|---|---|---|---|---|---|
| ac001 Phugoid özellikleri | KOVAN-native | 0.80 | 156.0* | 17.75 | 194.2* | [K1-5] [G1-3] | ✅ doğru |
| ac002 döngü katmanları | LightRAG-fallback | 0.04 | 1.0 | 25.9 | 37.7 | LR [1..] | ✅ doğru |
| ac003 GS vs adaptive | KOVAN-native | 0.28 | 0.6 | 22.3 | 23.1 | [K1-5] [G1-3] | ✅ doğru |
| xtra1 roll damping | KOVAN-native | 0.26 | 0.6 | 18.75 | 19.6 | [K1-5] [G1-3] | ✅ doğru |
| xtra2 PID yeterliliği | LightRAG-fallback | 0.02 | 0.6 | 36.2 | 39.4 | LR [1..] | ✅ doğru |
| xtra3 Kalman UAV navigasyonu | KOVAN-native | 0.33 | 0.7 | 11.62 | 12.5 | [K1-5] [G1-3] | ✅ doğru |
| **xtra4** LQR Q/R rolü (yeni) | KOVAN-native | 0.63 | 0.7 | 26.37 | 27.3 | [K1-5] [G1-3] | ✅ doğru |
| **xtra5** Kalman Q/R (yeni) | KOVAN-native | 1.00 | 3.9 | 19.79 | 24.8 | [K1-5] [G1-3] | ✅ doğru |
| **xtra6** Dutch roll / spiral / roll (yeni) | KOVAN-native | 0.45 | 2.5 | 62.61 | 66.7 | [K1-5] [G1-3] | ✅ doğru |
| **xtra7** kazanç/faz payı (yeni) | KOVAN-native | 0.46 | 2.5 | 23.85 | 28.7 | [K1-5] [G1-3] | ✅ doğru |

\* ac001 soğuk başlangıç: süreç içinde bge-m3 + reranker ilk kez yüklenir (~150 sn). Sıcak aramalar 0.6–3.9 sn.

**Fallback tetiklenen:** 2/10 (ac002, xtra2) — ikisi de LightRAG senteziyle cevaplandı. **RED: 0 · hata: 0.**

## Değerlendirme yöntemi

- Her cevap: (a) `beklenen_kisa` ile anlam uyumu, (b) kaynak atıflarının varlığı (native: [K#] + [G#]; LightRAG: [n]), (c) uydurma/çelişki taraması — agent incelemesiyle değerlendirildi.
- `kaynak_yer` alanlarındaki insan doğrulaması hâlâ açıktır (10 sorunun 4'ü bugün eklendi).

## Bu koşuya giren yenilikler

1. **Fact-cards (Kaldıraç 3):** `build_fact_cards.py` → 82.947 varlık kartı × 1024d (`index/fact_cards/`).
   - 8/8 native yanıt [G1..G3] kartlarına atıf yaptı; kartlar somut sayısal veri taşıdı (örn. xtra6'da B-747 özdeğerleri `-0.03301 ± 0.94655i`, `-0.56248`, `-0.0072973`).
   - Kart araması: embed → 16 ön-seçim → rerank → eşik 0.05 → ilk 3 kart (~0.2 sn sıcak).
2. **Persona wiring:** `persona.md` her native prompt'un başına eklendi (uzman kimliği + cevap disiplini).
3. **Eval 6 → 10 soru:** xtra4–xtra7 (LQR, Kalman Q/R, yanal-yönsel modlar, kazanç/faz payı).
4. **Hibrit dayanıklılık:** ilk koşuda ac002, LightRAG embed worker'ının 60 sn timeout'una takıldı (GPU paylaşımı: eval süreci + shim aynı kartta). Düzeltme: `lightrag_ingest.build_rag` → `default_embedding_timeout=240, default_llm_timeout=420`; `hybrid_ask` → fallback'te tek retry. Yeniden koşu temiz (10/10).

## Notlar

- Toplam süre (soğuk ilk soru dahil): ~7 dk; sıcak ortalama uçtan uca ≈ 30 sn (arama 1-4 sn + üretim 12-63 sn).
- Yeni 4 sorunun tamamı native yolda cevaplandı (rr 0.45-1.00); eşik kalibrasyonu bu sorularda da tutarlı.
- Cevapların tam metni: `hibrit_eval.md`. Kaynak atıf listeleri her cevabın altında.

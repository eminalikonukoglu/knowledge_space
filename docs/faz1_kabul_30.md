# Faz 1 Kabul Raporu (30 soru) — aero-control

Tarih: 2026-12-21 · Motor: hibrit yönlendirici (`hybrid_ask.py`, eşik rr < 0.15 → LightRAG fallback)
· Fact-cards (Kaldıraç 3) AÇIK · Persona wiring AÇIK · Soru seti: **30** (`eval/questions.yaml`; 18 farklı kitap)
· Veri: 46 kitap · 22.298 chunk (46/46 sayfa işaretli, 0 sayfasız) · 88.000 varlık · 65.873 ilişki · 82.947 kart · `edge_pages.tsv` %88,5

## Kabul kriteri

> Altın sorularda ≥ 7/10 kaynak atıflı, doğru cevap.

**Sonuç: 30/30 — SAĞLANDI.** 28 KOVAN-native · 2 LightRAG-fallback · **RED: 0** · **hata: 0**

- Native yanıtların **28/28**'i hem `[K#]` (korpus parçası) hem `[G#]` (fact-card) atfı içeriyor.
- **21/30** yanıt, kaynaklarda bulunmayan kısmı açıkça belirtiyor (dürüstlük filtresi).
- Süre: toplam **1053 sn** (~17.5 dk, soğuk ilk arama dahil) · soru başına medyan **27.9 sn** · sıcak arama 0.3–0.8 sn (ort 0.58 sn) · üretim 10–93 sn.

## Koşu tablosu (`hibrit_eval.md`, 2026-12-21)

| # | Soru | Motor | En iyi rr | Arama sn | Üretim sn | Toplam sn | [K#]/[G#] |
|---|---|---|---|---|---|---|---|
| 1 | [ac001] Phugoid modun karakteristik özellikleri nelerdir ve hangi varsayıml… | KOVAN-native | 0.80 | 45.2 | 29.47 | 78.1 | 5/3 |
| 2 | [ac002] UAV autopilotunda döngü katmanları (açı hızı → açı → hız → pozisyon… | LightRAG-fallback | 0.06 | 0.6 | 26.2 | 30.8 | LR [n] |
| 3 | [ac003] Gain scheduling ile adaptive control arasındaki temel fark nedir? | KOVAN-native | 0.28 | 0.7 | 27.03 | 27.9 | 5/3 |
| 4 | [xtra1] roll damping nedir ve hangi parametreler etkiler? | KOVAN-native | 0.26 | 0.3 | 41.0 | 41.5 | 5/3 |
| 5 | [xtra2] PID kontrolörü uçan araçta neden yeterli olur ya da olmaz? | LightRAG-fallback | 0.02 | 0.3 | 75.7 | 78.7 | LR [n] |
| 6 | [xtra3] Kalman filtresi UAV navigasyonunda nerede kullanılır? | KOVAN-native | 0.33 | 0.6 | 14.21 | 15.0 | 5/3 |
| 7 | [xtra4] LQR tasarımında Q ve R matrislerinin rolü nedir? | KOVAN-native | 0.63 | 0.6 | 31.57 | 32.3 | 5/3 |
| 8 | [xtra5] Kalman filtresinde süreç gürültüsü Q ve ölçüm gürültüsü R matrisler… | KOVAN-native | 1.00 | 0.7 | 16.85 | 17.7 | 5/3 |
| 9 | [xtra6] Uçağın yanal-yönsel hareketinde Dutch roll, spiral ve roll modları … | KOVAN-native | 0.45 | 0.3 | 30.06 | 30.6 | 5/3 |
| 10 | [xtra7] Faz ve kazanç payı (gain margin, phase margin) nedir ve kararlılık … | KOVAN-native | 0.46 | 0.5 | 24.45 | 25.2 | 5/3 |
| 11 | [xtra8] İndüklenmiş sürükleme katsayısı, eliptik taşıma dağılımı varsayımıy… | KOVAN-native | 0.52 | 0.6 | 11.73 | 12.6 | 4/3 |
| 12 | [xtra9] Pervaneli ve jet motorlu uçaklarda maksimum havada kalış (endurance… | KOVAN-native | 0.68 | 0.6 | 33.08 | 33.9 | 5/3 |
| 13 | [xtra10] Maksimum taşıma katsayısı C_L,max stall hızını nasıl etkiler ve kan… | KOVAN-native | 0.62 | 0.5 | 25.5 | 26.2 | 5/3 |
| 14 | [xtra11] Küçük bozunum (small perturbation) varsayımıyla uçağın hareket denk… | KOVAN-native | 0.26 | 0.6 | 27.53 | 28.3 | 4/3 |
| 15 | [xtra12] Kararlılık türevleri (stability derivatives) uçuş dinamiği denkleml… | KOVAN-native | 0.63 | 0.6 | 24.01 | 24.8 | 5/3 |
| 16 | [xtra13] Kök yer eğrisi (root locus) çiziminde karakteristik denklemden çıka… | KOVAN-native | 0.36 | 0.4 | 68.67 | 69.3 | 5/3 |
| 17 | [xtra14] Routh-Hurwitz kriterinde kararlılık, Routh dizisinin ilk sütunundak… | KOVAN-native | 0.86 | 0.7 | 93.0 | 93.9 | 5/3 |
| 18 | [xtra15] Nyquist kararlılık kriteri, açık çevrim L(jω) eğrisinin kritik (-1)… | KOVAN-native | 0.33 | 0.5 | 18.37 | 19.2 | 5/3 |
| 19 | [xtra16] Zamanla değişmeyen doğrusal bir durum denklemi için kontrol edilebi… | KOVAN-native | 0.92 | 0.6 | 52.53 | 53.2 | 5/3 |
| 20 | [xtra17] Tam-mertebe durum gözlemcisi kullanan durum geri beslemeli bir sist… | KOVAN-native | 0.85 | 0.5 | 15.83 | 16.5 | 5/3 |
| 21 | [xtra18] LQG (doğrusal-kuadratik-Gauss) problemi ayrıştırma ilkesiyle (separ… | KOVAN-native | 0.56 | 0.6 | 14.3 | 15.1 | 5/3 |
| 22 | [xtra19] Model referanslı adaptif kontrol (MRAC) şemasının temel bileşenleri… | KOVAN-native | 0.91 | 0.7 | 16.3 | 17.2 | 4/2 |
| 23 | [xtra20] Yapısal olmayan belirsizlik altında kararlılığı incelemek için küçü… | KOVAN-native | 0.99 | 0.7 | 16.23 | 17.2 | 4/3 |
| 24 | [xtra21] MIMO geri beslemeli doğrusallaştırmada (input-output linearization)… | KOVAN-native | 0.90 | 0.8 | 16.65 | 17.6 | 5/3 |
| 25 | [xtra22] Lyapunov doğrudan yönteminde (Direct Method) bir V(x) fonksiyonunun… | KOVAN-native | 0.93 | 0.8 | 21.99 | 22.9 | 5/2 |
| 26 | [xtra23] Bir uçağın trim (dengeli uçuş) koşulunun sağlanması için kuvvetler … | KOVAN-native | 0.91 | 0.5 | 10.25 | 10.9 | 4/3 |
| 27 | [xtra24] Helikopter rotor kanadının flapping (çırpınma) tepkisi neden 90° fa… | KOVAN-native | 0.98 | 0.6 | 71.4 | 72.2 | 5/3 |
| 28 | [xtra25] Uzun menzilli bir seyir füzesinde GPS ve INS entegrasyonu navigasyo… | KOVAN-native | 0.77 | 0.6 | 30.63 | 31.4 | 5/3 |
| 29 | [xtra26] Unscented Kalman filtresinde (UKF) unscented transform ve sigma nok… | KOVAN-native | 0.95 | 0.6 | 16.3 | 17.2 | 5/3 |
| 30 | [xtra27] Modern bir UAV sisteminde otopilotun 'iç kontrol döngüsünü' otomati… | KOVAN-native | 0.84 | 0.6 | 74.49 | 75.3 | 5/3 |

- ac001 ilk soru: süreç içinde bge-m3 + reranker soğuk yüklemesi (~45 sn arama); sonraki aramalar 0.3–0.8 sn.
- Fallback tetiklenen 2 soru: ac002 (rr=0.06 → 30.8 sn) ve xtra2 (rr=0.02 → 78.7 sn) — ikisi de LightRAG senteziyle, kaynaklı ve temkinli dille cevaplandı.
- **28/30 soru KOVAN-native** yolda cevaplandı; native rr aralığı 0.26–1.00. Eşik (0.15) bu sette de temiz ayrım yaptı.

## Değerlendirme yöntemi

- Her cevap agent incelemesiyle değerlendirildi: (a) `beklenen_kisa` ile anlam uyumu, (b) kaynak atıflarının varlığı (native `[K#]` + `[G#]`; fallback `[n]`), (c) uydurma/çelişki taraması, (d) kaynakta olmayan kısımların açıkça belirtilmesi.
- **30/30 doğru ve atıflı** değerlendirildi. Örnek güçlü yanıtlar: xtra5 (rr=1.00; Q/R matrislerinin rolü + kovaryans ilerletme denklemi), xtra24 (rr=0.98; ω_RF > 1 → faz gecikmesi 90°'nin altına iner), xtra20 (rr=0.99; small-gain yeterli koşul + Nyquist ilişkisi), xtra16 (rr=0.92; Rugh rank koşulları).
- İnsan doğrulaması bekleyenler: `kaynak_yer` alanlarındaki sayfa numaraları **indeks sayfasıdır** (basılı sayfadan farklı olabilir); xtra9/14/15/18/26'da formül/ifadelerin bir kısmı standart bilgiyle tamamlandı (bkz. `docs/soru_seti_30.md` §sınırlar); OCR kaynaklı formül bozulmaları (π→7T vb.) cevaplarda düzeltilerek yazıldı.

## Bu koşuya giren yenilikler (2. tur)

1. **Altın set 10 → 30 soru:** 20 yeni soru (`xtra8`–`xtra27`), 16 farklı yeni kitap; 30 soruda 18 kitap, kapsam: aerodinamik, performans, uçuş dinamiği, kararlılık türevleri, klasik/modern kontrol, LQR/LQG, MRAC, small-gain, MIMO doğrusallaştırma, Lyapunov, trim, helikopter, GPS/INS, UKF, UAV otopilot.
2. **Ret kalitesi:** `hybrid_ask.py` RED kalıpları TR+EN genişletildi (normalize + ilk 500 karakter penceresi); `tests/test_ret_kalite.py` 15 test. Bu koşuda yanlış RED yok.
3. **Veri onarımı:** 46/46 kitapta sayfa işareti (p0=0 chunk 1.264→0), 12 kopya chunk düşürüldü (22.477→22.298), TOC 1.462→1.530, `edge_pages.tsv` (65.873 kenar; %88,5 sayfa eşleşmesi; `entity` çıktısı `s.t` gösterir).
4. **Kimlik düzeltmesi (D22):** `helicopter-performance-…` → `fiber-reinforced-composites-mallick` (Mallick, kompozitler); eski slug artığı 0.
5. **Ortam notu:** Makine yeniden başlatması sonrası harness servisi 32344 portuna taşındı; ilk denemede geçici köprü proxy'sinin Windows komut satırı sınırı (WinError 206) yüzünden 2 fallback sorusu HATA-LightRAG döndü. `KOVAN_GATEWAY_URL`/`KOVAN_GATEWAY_PASSWORD` servisin gerçek adresi+token'ına yönlendirilerek temiz koşu alındı (kod değişikliği gerekmedi).

## Dosyalar

- Tam cevap metinleri + kaynak listeleri: `outputs/testler/hibrit_eval.md`
- 10 soruluk önceki kabul (tarihsel): `outputs/testler/hibrit_eval_10soru_2026-12-21.md`, `faz1_kabul.md`
- Soru seti ve doğrulama notları: `docs/soru_seti_30.md`
- Veri onarımı: `docs/veri_onarimi.md`

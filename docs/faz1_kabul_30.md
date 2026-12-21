# Faz 1 Kabul Raporu (30 soru) — aero-control

Tarih: 2026-12-21 · Motor: hibrit yönlendirici (`hybrid_ask.py`, eşik rr < 0.15 → LightRAG fallback)
· Fact-cards (Kaldıraç 3) AÇIK · Persona wiring AÇIK · Soru seti: **30** (`eval/questions.yaml`; 18 farklı kitap)
· Veri (2026-12-21 akşam): **60 kitap** · 23.380 chunk (60/60 sayfa işaretli, 0 sayfasız) · 113.682 varlık · 85.581 ilişki · 111.122 kart (float16) · `edge_pages.tsv` %88,9 · `cards.pages.tsv` %76,8

## Kabul kriteri

> Altın sorularda ≥ 7/10 kaynak atıflı, doğru cevap.

**Sonuç: 30/30 — SAĞLANDI.** 29 KOVAN-native · 1 LightRAG-fallback · **RED: 0** · **hata: 0**

- Native yanıtların **29/29**'i hem `[K#]` (korpus parçası) hem `[G#]` (fact-card) atfı içeriyor.
- **25/30** yanıt, kaynaklarda bulunmayan kısmı açıkça belirtiyor (dürüstlük filtresi).
- Süre: toplam **707 sn** (~11.8 dk, soğuk ilk arama dahil) · soru başına medyan **22.2 sn** · sıcak arama 0.4–0.8 sn (ort 0.58 sn) · üretim 7–44 sn.

## Koşu tablosu (`hibrit_eval.md`, 2026-12-21)

| # | Soru | Motor | En iyi rr | Arama sn | Üretim sn | Toplam sn | [K#]/[G#] |
|---|---|---|---|---|---|---|---|
| 1 | [ac001] Phugoid modun karakteristik özellikleri nelerdir ve hangi varsayıml… | KOVAN-native | 0.80 | 21.3 | 33.97 | 56.2 | 5/3 |
| 2 | [ac002] UAV autopilotunda döngü katmanları (açı hızı → açı → hız → pozisyon… | LightRAG-fallback | 0.06 | 0.5 | 27.6 | 33.3 | LR [n] |
| 3 | [ac003] Gain scheduling ile adaptive control arasındaki temel fark nedir? | KOVAN-native | 0.28 | 0.6 | 16.62 | 17.6 | 5/3 |
| 4 | [xtra1] roll damping nedir ve hangi parametreler etkiler? | KOVAN-native | 0.26 | 0.5 | 25.24 | 26.1 | 5/3 |
| 5 | [xtra2] PID kontrolörü uçan araçta neden yeterli olur ya da olmaz? | KOVAN-native | 0.35 | 0.6 | 21.16 | 22.1 | 5/3 |
| 6 | [xtra3] Kalman filtresi UAV navigasyonunda nerede kullanılır? | KOVAN-native | 0.78 | 0.6 | 24.77 | 25.7 | 5/3 |
| 7 | [xtra4] LQR tasarımında Q ve R matrislerinin rolü nedir? | KOVAN-native | 0.63 | 0.7 | 33.38 | 34.4 | 5/3 |
| 8 | [xtra5] Kalman filtresinde süreç gürültüsü Q ve ölçüm gürültüsü R matrisler… | KOVAN-native | 1.00 | 0.8 | 33.84 | 34.9 | 5/3 |
| 9 | [xtra6] Uçağın yanal-yönsel hareketinde Dutch roll, spiral ve roll modları … | KOVAN-native | 0.45 | 0.6 | 40.87 | 41.8 | 5/3 |
| 10 | [xtra7] Faz ve kazanç payı (gain margin, phase margin) nedir ve kararlılık … | KOVAN-native | 0.46 | 0.6 | 21.29 | 22.2 | 5/3 |
| 11 | [xtra8] İndüklenmiş sürükleme katsayısı, eliptik taşıma dağılımı varsayımıy… | KOVAN-native | 0.52 | 0.6 | 7.05 | 8.0 | 5/3 |
| 12 | [xtra9] Pervaneli ve jet motorlu uçaklarda maksimum havada kalış (endurance… | KOVAN-native | 0.68 | 0.6 | 9.61 | 10.5 | 5/3 |
| 13 | [xtra10] Maksimum taşıma katsayısı C_L,max stall hızını nasıl etkiler ve kan… | KOVAN-native | 0.62 | 0.6 | 18.21 | 19.1 | 5/3 |
| 14 | [xtra11] Küçük bozunum (small perturbation) varsayımıyla uçağın hareket denk… | KOVAN-native | 0.26 | 0.6 | 22.26 | 23.1 | 5/3 |
| 15 | [xtra12] Kararlılık türevleri (stability derivatives) uçuş dinamiği denkleml… | KOVAN-native | 0.63 | 0.6 | 44.46 | 45.3 | 5/3 |
| 16 | [xtra13] Kök yer eğrisi (root locus) çiziminde karakteristik denklemden çıka… | KOVAN-native | 0.36 | 0.6 | 24.69 | 25.7 | 5/3 |
| 17 | [xtra14] Routh-Hurwitz kriterinde kararlılık, Routh dizisinin ilk sütunundak… | KOVAN-native | 0.86 | 0.5 | 30.88 | 31.7 | 5/3 |
| 18 | [xtra15] Nyquist kararlılık kriteri, açık çevrim L(jω) eğrisinin kritik (-1)… | KOVAN-native | 0.33 | 0.6 | 28.26 | 29.2 | 5/3 |
| 19 | [xtra16] Zamanla değişmeyen doğrusal bir durum denklemi için kontrol edilebi… | KOVAN-native | 0.92 | 0.5 | 20.17 | 21.0 | 5/3 |
| 20 | [xtra17] Tam-mertebe durum gözlemcisi kullanan durum geri beslemeli bir sist… | KOVAN-native | 0.85 | 0.5 | 12.67 | 13.5 | 5/3 |
| 21 | [xtra18] LQG (doğrusal-kuadratik-Gauss) problemi ayrıştırma ilkesiyle (separ… | KOVAN-native | 0.56 | 0.4 | 10.12 | 10.9 | 5/4 |
| 22 | [xtra19] Model referanslı adaptif kontrol (MRAC) şemasının temel bileşenleri… | KOVAN-native | 0.91 | 0.5 | 9.09 | 9.9 | 5/2 |
| 23 | [xtra20] Yapısal olmayan belirsizlik altında kararlılığı incelemek için küçü… | KOVAN-native | 0.99 | 0.6 | 26.87 | 27.9 | 5/3 |
| 24 | [xtra21] MIMO geri beslemeli doğrusallaştırmada (input-output linearization)… | KOVAN-native | 0.90 | 0.6 | 12.69 | 13.6 | 2/3 |
| 25 | [xtra22] Lyapunov doğrudan yönteminde (Direct Method) bir V(x) fonksiyonunun… | KOVAN-native | 0.93 | 0.6 | 21.23 | 22.2 | 5/3 |
| 26 | [xtra23] Bir uçağın trim (dengeli uçuş) koşulunun sağlanması için kuvvetler … | KOVAN-native | 0.91 | 0.5 | 12.13 | 13.0 | 5/2 |
| 27 | [xtra24] Helikopter rotor kanadının flapping (çırpınma) tepkisi neden 90° fa… | KOVAN-native | 0.98 | 0.6 | 16.75 | 17.6 | 5/3 |
| 28 | [xtra25] Uzun menzilli bir seyir füzesinde GPS ve INS entegrasyonu navigasyo… | KOVAN-native | 0.77 | 0.6 | 14.22 | 15.1 | 4/3 |
| 29 | [xtra26] Unscented Kalman filtresinde (UKF) unscented transform ve sigma nok… | KOVAN-native | 0.95 | 0.7 | 10.65 | 11.7 | 5/3 |
| 30 | [xtra27] Modern bir UAV sisteminde otopilotun 'iç kontrol döngüsünü' otomati… | KOVAN-native | 0.84 | 0.6 | 22.72 | 23.6 | 5/3 |

- ac001 ilk soru: süreç içinde bge-m3 + reranker soğuk yüklemesi (~21 sn arama); sonraki aramalar 0.4–0.8 sn.
- Fallback tetiklenen 1 soru: ac002 (rr=0.06 → 33.3 sn) — LightRAG senteziyle, kaynaklı ve temkinli dille cevaplandı.
- **29/30 soru KOVAN-native** yolda cevaplandı; native rr aralığı 0.26–1.00. Eşik (0.15) bu sette de temiz ayrım yaptı. 14 yeni kitapla xtra2 (PID) ve xtra3 (Kalman/UAV) native'e geçti (önceki koşuda fallback idiler).

## Değerlendirme yöntemi

- Her cevap agent incelemesiyle değerlendirildi: (a) `beklenen_kisa` ile anlam uyumu, (b) kaynak atıflarının varlığı (native `[K#]` + `[G#]`; fallback `[n]`), (c) uydurma/çelişki taraması, (d) kaynakta olmayan kısımların açıkça belirtilmesi.
- **30/30 doğru ve atıflı** değerlendirildi. Örnek güçlü yanıtlar: xtra5 (rr=1.00; Q/R matrislerinin rolü + kovaryans ilerletme denklemi), xtra24 (rr=0.98; ω_RF > 1 → faz gecikmesi 90°'nin altına iner), xtra20 (rr=0.99; small-gain yeterli koşul + Nyquist ilişkisi), xtra16 (rr=0.92; Rugh rank koşulları).
- İnsan doğrulaması bekleyenler: `kaynak_yer` alanlarındaki sayfa numaraları **indeks sayfasıdır** (basılı sayfadan farklı olabilir); xtra9/14/15/18/26'da formül/ifadelerin bir kısmı standart bilgiyle tamamlandı (bkz. `docs/soru_seti_30.md` §sınırlar); OCR kaynaklı formül bozulmaları (π→7T vb.) cevaplarda düzeltilerek yazıldı.

## Bu koşuya giren yenilikler (3. tur — 60 kitaplık korpus)

1. **Korpus 46 → 60 kitap:** 14 açık erişimli PDF (Stepniewski & Keys NASA CR-3082/3083 + 6 NASA NTRS raporu + 6 arXiv makalesi; 1.235 sayfa) gerçek öğütücüyle işlendi — ayrıntı `docs/korpus_ogutme_2026-12-21.md`.
2. **Graf %100:** 13.425/13.425 chunk işlendi (retry'larla); 113.682 varlık / 85.581 ilişki; `edge_pages.tsv` %88,9 sayfa eşleşmesi.
3. **Kartlar:** tüm varlıklar kapsanır (111.122 kart, float16 217 MB); `cards.pages.tsv` ile kart→sayfa önerisi (%76,8); `space_explore card` sayfa gösterir.
4. **30 sorunun kaynak doğrulaması:** 21 OK · 6 `kaynak_yer` düzeltmesi · 3 açık (ac002, xtra2, xtra3 — `docs/kaynak_dogrulama.md`).
5. **Ret kalitesi (2. tur):** RED kalıpları TR+EN + 500 karakter penceresi; bu koşuda yanlış RED yok.
6. **Ölçek notu:** `docs/olcek_notu.md` (22k chunk brute-force 3,5 ms; LanceDB IVF-PQ Recall@24 %100 @9,8 ms; 500k projeksiyonu).

## Dosyalar

- Tam cevap metinleri + kaynak listeleri: `outputs/testler/hibrit_eval.md`
- 10 soruluk önceki kabul (tarihsel): `outputs/testler/hibrit_eval_10soru_2026-12-21.md`, `faz1_kabul.md`
- Soru seti ve doğrulama notları: `docs/soru_seti_30.md`
- Veri onarımı: `docs/veri_onarimi.md`

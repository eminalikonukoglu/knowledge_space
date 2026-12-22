# Faz 1 Kabul Raporu (30 soru) — aero-control

Tarih: 2026-12-22 · Motor: hibrit yönlendirici (`hybrid_ask.py`, etkin eşik rr < 0.12 → LightRAG fallback)
· Fact-cards (Kaldıraç 3) AÇIK · Persona wiring AÇIK · Soru seti: **30** (`eval/questions.yaml`; 18 farklı kitap)
· Veri (2026-12-22): **72 kitap** · 23.616 chunk (72/72 sayfa işaretli, 0 sayfasız) · 116.171 varlık · 87.283 ilişki · 113.588 kart (float16) · `edge_pages.tsv` %89,0 · `cards.pages.tsv` %76,8
· Etkin yönlendirme eşiği: **0,12** (otomatik kalibrasyon: in-domain 30 + OOD 25 → güvenli aralık [0,0569, 0,2551]; `outputs/logs/esik_kalibrasyon.json`)

## Kabul kriteri

> Altın sorularda ≥ 7/10 kaynak atıflı, doğru cevap.

**Sonuç: 30/30 — SAĞLANDI.** 29 KOVAN-native · 1 LightRAG-fallback · **RED: 0** · **hata: 0**

- Native yanıtların **29/29**'i hem `[K#]` (korpus parçası) hem `[G#]` (fact-card) atfı içeriyor.
- **20/30** yanıt, kaynaklarda bulunmayan kısmı açıkça belirtiyor (dürüstlük filtresi).
- Süre: toplam **785 sn** (~13.1 dk, soğuk ilk arama dahil) · soru başına medyan **21.7 sn** · sıcak arama 0.5–0.9 sn (ort 0.64 sn) · üretim 8–82 sn.

## Koşu tablosu (`hibrit_eval.md`, 2026-12-22)

| # | Soru | Motor | En iyi rr | Arama sn | Üretim sn | Toplam sn | [K#]/[G#] |
|---|---|---|---|---|---|---|---|
| 1 | [ac001] Phugoid modun karakteristik özellikleri nelerdir ve hangi varsayıml… | KOVAN-native | 0.80 | 24.2 | 25.95 | 51.2 | 5/3 |
| 2 | [ac002] UAV autopilotunda döngü katmanları (açı hızı → açı → hız → pozisyon… | LightRAG-fallback | 0.06 | 0.5 | 25.2 | 37.1 | LR [n] |
| 3 | [ac003] Gain scheduling ile adaptive control arasındaki temel fark nedir? | KOVAN-native | 0.28 | 0.5 | 13.29 | 14.2 | 5/3 |
| 4 | [xtra1] roll damping nedir ve hangi parametreler etkiler? | KOVAN-native | 0.26 | 0.6 | 20.83 | 21.8 | 5/3 |
| 5 | [xtra2] PID kontrolörü uçan araçta neden yeterli olur ya da olmaz? | KOVAN-native | 0.35 | 0.6 | 16.27 | 17.3 | 5/3 |
| 6 | [xtra3] Kalman filtresi UAV navigasyonunda nerede kullanılır? | KOVAN-native | 0.78 | 0.6 | 14.69 | 15.6 | 5/3 |
| 7 | [xtra4] LQR tasarımında Q ve R matrislerinin rolü nedir? | KOVAN-native | 0.63 | 0.6 | 15.39 | 16.3 | 5/3 |
| 8 | [xtra5] Kalman filtresinde süreç gürültüsü Q ve ölçüm gürültüsü R matrisler… | KOVAN-native | 1.00 | 0.7 | 21.56 | 22.6 | 5/3 |
| 9 | [xtra6] Uçağın yanal-yönsel hareketinde Dutch roll, spiral ve roll modları … | KOVAN-native | 0.45 | 0.6 | 35.29 | 36.3 | 5/3 |
| 10 | [xtra7] Faz ve kazanç payı (gain margin, phase margin) nedir ve kararlılık … | KOVAN-native | 0.46 | 0.8 | 20.49 | 21.7 | 5/3 |
| 11 | [xtra8] İndüklenmiş sürükleme katsayısı, eliptik taşıma dağılımı varsayımıy… | KOVAN-native | 0.52 | 0.7 | 7.63 | 8.7 | 5/3 |
| 12 | [xtra9] Pervaneli ve jet motorlu uçaklarda maksimum havada kalış (endurance… | KOVAN-native | 0.68 | 0.7 | 17.37 | 18.4 | 5/3 |
| 13 | [xtra10] Maksimum taşıma katsayısı C_L,max stall hızını nasıl etkiler ve kan… | KOVAN-native | 0.62 | 0.6 | 12.31 | 13.3 | 5/3 |
| 14 | [xtra11] Küçük bozunum (small perturbation) varsayımıyla uçağın hareket denk… | KOVAN-native | 0.26 | 0.6 | 27.52 | 28.6 | 5/3 |
| 15 | [xtra12] Kararlılık türevleri (stability derivatives) uçuş dinamiği denkleml… | KOVAN-native | 0.63 | 0.6 | 19.48 | 20.4 | 5/3 |
| 16 | [xtra13] Kök yer eğrisi (root locus) çiziminde karakteristik denklemden çıka… | KOVAN-native | 0.36 | 0.6 | 81.5 | 82.5 | 5/3 |
| 17 | [xtra14] Routh-Hurwitz kriterinde kararlılık, Routh dizisinin ilk sütunundak… | KOVAN-native | 0.86 | 0.6 | 37.58 | 38.6 | 5/3 |
| 18 | [xtra15] Nyquist kararlılık kriteri, açık çevrim L(jω) eğrisinin kritik (-1)… | KOVAN-native | 0.33 | 0.6 | 13.78 | 14.8 | 5/3 |
| 19 | [xtra16] Zamanla değişmeyen doğrusal bir durum denklemi için kontrol edilebi… | KOVAN-native | 0.92 | 0.6 | 13.19 | 14.1 | 5/3 |
| 20 | [xtra17] Tam-mertebe durum gözlemcisi kullanan durum geri beslemeli bir sist… | KOVAN-native | 0.85 | 0.7 | 14.24 | 15.2 | 5/3 |
| 21 | [xtra18] LQG (doğrusal-kuadratik-Gauss) problemi ayrıştırma ilkesiyle (separ… | KOVAN-native | 0.56 | 0.9 | 13.75 | 15.1 | 4/3 |
| 22 | [xtra19] Model referanslı adaptif kontrol (MRAC) şemasının temel bileşenleri… | KOVAN-native | 0.91 | 0.5 | 13.81 | 14.7 | 5/3 |
| 23 | [xtra20] Yapısal olmayan belirsizlik altında kararlılığı incelemek için küçü… | KOVAN-native | 0.99 | 0.6 | 67.26 | 68.3 | 5/3 |
| 24 | [xtra21] MIMO geri beslemeli doğrusallaştırmada (input-output linearization)… | KOVAN-native | 0.90 | 0.8 | 22.79 | 23.9 | 3/3 |
| 25 | [xtra22] Lyapunov doğrudan yönteminde (Direct Method) bir V(x) fonksiyonunun… | KOVAN-native | 0.93 | 0.6 | 32.63 | 33.6 | 5/2 |
| 26 | [xtra23] Bir uçağın trim (dengeli uçuş) koşulunun sağlanması için kuvvetler … | KOVAN-native | 0.91 | 0.6 | 15.77 | 16.7 | 5/3 |
| 27 | [xtra24] Helikopter rotor kanadının flapping (çırpınma) tepkisi neden 90° fa… | KOVAN-native | 0.98 | 0.7 | 26.9 | 27.9 | 5/3 |
| 28 | [xtra25] Uzun menzilli bir seyir füzesinde GPS ve INS entegrasyonu navigasyo… | KOVAN-native | 0.88 | 0.6 | 13.74 | 14.7 | 5/3 |
| 29 | [xtra26] Unscented Kalman filtresinde (UKF) unscented transform ve sigma nok… | KOVAN-native | 0.95 | 0.8 | 32.01 | 33.1 | 5/3 |
| 30 | [xtra27] Modern bir UAV sisteminde otopilotun 'iç kontrol döngüsünü' otomati… | KOVAN-native | 0.84 | 0.6 | 27.42 | 28.4 | 5/3 |

- ac001 ilk soru: süreç içinde bge-m3 + reranker soğuk yüklemesi (~21 sn arama); sonraki aramalar 0.4–0.8 sn.
- Fallback tetiklenen 1 soru: ac002 (rr=0.06 → 37.1 sn) — LightRAG senteziyle, kaynaklı ve temkinli dille cevaplandı.
- **29/30 soru KOVAN-native** yolda cevaplandı; native rr aralığı 0.26–1.00. Eşik (0.15) bu sette de temiz ayrım yaptı. 14 yeni kitapla xtra2 (PID) ve xtra3 (Kalman/UAV) native'e geçti (önceki koşuda fallback idiler).

## Değerlendirme yöntemi

- Her cevap agent incelemesiyle değerlendirildi: (a) `beklenen_kisa` ile anlam uyumu, (b) kaynak atıflarının varlığı (native `[K#]` + `[G#]`; fallback `[n]`), (c) uydurma/çelişki taraması, (d) kaynakta olmayan kısımların açıkça belirtilmesi.
- **30/30 doğru ve atıflı** değerlendirildi. Örnek güçlü yanıtlar: xtra5 (rr=1.00; Q/R matrislerinin rolü + kovaryans ilerletme denklemi), xtra24 (rr=0.98; ω_RF > 1 → faz gecikmesi 90°'nin altına iner), xtra20 (rr=0.99; small-gain yeterli koşul + Nyquist ilişkisi), xtra16 (rr=0.92; Rugh rank koşulları).
- İnsan doğrulaması bekleyenler: `kaynak_yer` alanlarındaki sayfa numaraları **indeks sayfasıdır** (basılı sayfadan farklı olabilir); xtra9/14/15/18/26'da formül/ifadelerin bir kısmı standart bilgiyle tamamlandı (bkz. `docs/soru_seti_30.md` §sınırlar); OCR kaynaklı formül bozulmaları (π→7T vb.) cevaplarda düzeltilerek yazıldı.

## Bu koşuya giren yenilikler (4. tur — 72 kitaplık korpus)

1. **Korpus 60 → 72 kitap:** 12 kısa açık erişimli PDF (10 NASA NTRS + 2 arXiv; 276 sayfa: kontrol tahsisi, L1 adaptif, sliding mode, H∞/μ, sistem tanılama, soaring, BVLOS UTM, INS/GPS eğitimi, Mars rotor aerodinamiği, VINS-Mono, SLAM survey) gerçek öğütücüyle işlendi — ayrıntı `docs/korpus_ogutme_2_2026-12-22.md`.
2. **Graf %100:** 13.639/13.639 chunk işlendi (retry'larla); 116.171 varlık / 87.283 ilişki; `edge_pages.tsv` %89,0 sayfa eşleşmesi.
3. **Kartlar:** 113.588 kart (float16 222 MB); `cards.pages.tsv` 87.846 satır (%76,8); `space_explore card` sayfa gösterir.
4. **Otomatik eşik kalibrasyonu:** in-domain 30 + OOD 25 sorgu → öneri **0,12**, güvenli aralık [0,0569, 0,2551]; `hybrid_ask` etkin eşiği `env > kalibrasyon json > 0.15` önceliğiyle okur (`docs/esik_kalibrasyon.md`). Bu koşu 0,12 ile yapıldı.
5. **30 sorunun kaynak doğrulaması (2026-12-22 güncel):** **24 OK · 6 `kaynak_yer` düzeltmesi · 0 açık** (ac002, xtra2, xtra3 yeni kitaplarla çözüldü — `docs/kaynak_dogrulama.md`).
6. **Parametrik RAM limiti:** `.env` `KOVAN_RAM_LIMIT_GB=4` (guard + bekçi + opsiyonel sert tavan; `docs/ram_analizi.md` §6).

## Dosyalar

- Tam cevap metinleri + kaynak listeleri: `outputs/testler/hibrit_eval.md`
- 10 soruluk önceki kabul (tarihsel): `outputs/testler/hibrit_eval_10soru_2026-12-21.md`, `faz1_kabul.md`
- Soru seti ve doğrulama notları: `docs/soru_seti_30.md`
- Veri onarımı: `docs/veri_onarimi.md`

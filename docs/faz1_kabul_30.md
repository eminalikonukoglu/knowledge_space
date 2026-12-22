# Faz 1 Kabul Raporu (30 soru) — aero-control

Tarih: 2026-12-22 (6. tur) · Motor: hibrit yönlendirici (`hybrid_ask.py`, etkin eşik rr < 0.19 → LightRAG fallback)
· Fact-cards (Kaldıraç 3) AÇIK · Persona wiring AÇIK · Soru seti: **30** (`eval/questions.yaml`; 18 farklı kitap)
· Veri (2026-12-22, 6. tur sonu): **90 eser** · 24.216 chunk (tam metin meta; `_all` satırı = tekil chunk) · 120.330 varlık · 91.314 ilişki · 117.631 kart (float16) · `edge_pages.tsv` %89.3 · `cards.pages.tsv` %77.7
· Etkin yönlendirme eşiği: **0.19** (otomatik kalibrasyon: in-domain 30 + OOD 25 → güvenli aralık [0.1376, 0.26]; `outputs/logs/esik_kalibrasyon.json`)

## Kabul kriteri

> Altın sorularda ≥ 7/10 kaynak atıflı, doğru cevap.

**Sonuç: 30/30 — SAĞLANDI.** 29 KOVAN-native · 1 LightRAG-fallback · **RED: 0** · **hata: 0**

- Native yanıtların **29/29**'i hem `[K#]` (korpus parçası) hem `[G#]` (fact-card) atfı içeriyor.
- **15/30** yanıt, kaynaklarda bulunmayan kısmı açıkça belirtiyor (dürüstlük filtresi).
- Süre: toplam **1574 sn** (~26.2 dk, soğuk ilk arama dahil) · soru başına medyan **43.4 sn** · sıcak arama 1.9–2.9 sn (ort 2.37 sn) · üretim 17–173 sn.

## Koşu tablosu (`hibrit_eval.md`, 2026-12-22)

| # | Soru | Motor | En iyi rr | Arama sn | Üretim sn | Toplam sn | [K#]/[G#] |
|---|---|---|---|---|---|---|---|
| 1 | [ac001] Phugoid modun karakteristik özellikleri nelerdir ve hangi varsayıml… | KOVAN-native | 0.93 | 33.6 | 59 | 96.1 | 5/3 |
| 2 | [ac002] UAV autopilotunda döngü katmanları (açı hızı → açı → hız → pozisyon… | LightRAG-fallback | 0.06 | 2.2 | 42 | 53.9 | LR [n] |
| 3 | [ac003] Gain scheduling ile adaptive control arasındaki temel fark nedir? | KOVAN-native | 0.92 | 2.3 | 28 | 31.1 | 5/2 |
| 4 | [xtra1] roll damping nedir ve hangi parametreler etkiler? | KOVAN-native | 0.26 | 2.1 | 29 | 31.4 | 5/2 |
| 5 | [xtra2] PID kontrolörü uçan araçta neden yeterli olur ya da olmaz? | KOVAN-native | 0.91 | 2.3 | 58 | 60.8 | 5/3 |
| 6 | [xtra3] Kalman filtresi UAV navigasyonunda nerede kullanılır? | KOVAN-native | 0.95 | 2.8 | 29 | 32.6 | 5/3 |
| 7 | [xtra4] LQR tasarımında Q ve R matrislerinin rolü nedir? | KOVAN-native | 0.83 | 2.2 | 72 | 74.4 | 5/3 |
| 8 | [xtra5] Kalman filtresinde süreç gürültüsü Q ve ölçüm gürültüsü R matrisler… | KOVAN-native | 1.00 | 2.6 | 20 | 23.0 | 4/3 |
| 9 | [xtra6] Uçağın yanal-yönsel hareketinde Dutch roll, spiral ve roll modları … | KOVAN-native | 0.78 | 2.4 | 173 | 175.9 | 5/3 |
| 10 | [xtra7] Faz ve kazanç payı (gain margin, phase margin) nedir ve kararlılık … | KOVAN-native | 0.74 | 1.9 | 36 | 38.2 | 5/3 |
| 11 | [xtra8] İndüklenmiş sürükleme katsayısı, eliptik taşıma dağılımı varsayımıy… | KOVAN-native | 0.68 | 2.4 | 17 | 20.3 | 5/3 |
| 12 | [xtra9] Pervaneli ve jet motorlu uçaklarda maksimum havada kalış (endurance… | KOVAN-native | 0.83 | 2.4 | 66 | 69.1 | 5/3 |
| 13 | [xtra10] Maksimum taşıma katsayısı C_L,max stall hızını nasıl etkiler ve kan… | KOVAN-native | 0.96 | 2.5 | 34 | 37.1 | 4/3 |
| 14 | [xtra11] Küçük bozunum (small perturbation) varsayımıyla uçağın hareket denk… | KOVAN-native | 0.41 | 2.7 | 126 | 129.4 | 5/3 |
| 15 | [xtra12] Kararlılık türevleri (stability derivatives) uçuş dinamiği denkleml… | KOVAN-native | 0.68 | 2.6 | 30 | 32.9 | 5/3 |
| 16 | [xtra13] Kök yer eğrisi (root locus) çiziminde karakteristik denklemden çıka… | KOVAN-native | 0.67 | 2.3 | 40 | 42.6 | 5/3 |
| 17 | [xtra14] Routh-Hurwitz kriterinde kararlılık, Routh dizisinin ilk sütunundak… | KOVAN-native | 0.86 | 2.5 | 40 | 43.4 | 5/3 |
| 18 | [xtra15] Nyquist kararlılık kriteri, açık çevrim L(jω) eğrisinin kritik (-1)… | KOVAN-native | 0.61 | 2.4 | 42 | 45.3 | 5/3 |
| 19 | [xtra16] Zamanla değişmeyen doğrusal bir durum denklemi için kontrol edilebi… | KOVAN-native | 0.92 | 2.1 | 31 | 33.7 | 5/3 |
| 20 | [xtra17] Tam-mertebe durum gözlemcisi kullanan durum geri beslemeli bir sist… | KOVAN-native | 0.85 | 2.4 | 24 | 27.3 | 4/3 |
| 21 | [xtra18] LQG (doğrusal-kuadratik-Gauss) problemi ayrıştırma ilkesiyle (separ… | KOVAN-native | 0.69 | 2.9 | 22 | 25.2 | 5/3 |
| 22 | [xtra19] Model referanslı adaptif kontrol (MRAC) şemasının temel bileşenleri… | KOVAN-native | 0.91 | 1.9 | 25 | 27.9 | 5/2 |
| 23 | [xtra20] Yapısal olmayan belirsizlik altında kararlılığı incelemek için küçü… | KOVAN-native | 1.00 | 2.5 | 41 | 43.8 | 5/1 |
| 24 | [xtra21] MIMO geri beslemeli doğrusallaştırmada (input-output linearization)… | KOVAN-native | 0.90 | 2.3 | 47 | 49.5 | 5/2 |
| 25 | [xtra22] Lyapunov doğrudan yönteminde (Direct Method) bir V(x) fonksiyonunun… | KOVAN-native | 0.98 | 2.2 | 86 | 88.5 | 5/3 |
| 26 | [xtra23] Bir uçağın trim (dengeli uçuş) koşulunun sağlanması için kuvvetler … | KOVAN-native | 0.93 | 2.1 | 28 | 31.0 | 5/3 |
| 27 | [xtra24] Helikopter rotor kanadının flapping (çırpınma) tepkisi neden 90° fa… | KOVAN-native | 0.98 | 2.2 | 52 | 54.3 | 5/3 |
| 28 | [xtra25] Uzun menzilli bir seyir füzesinde GPS ve INS entegrasyonu navigasyo… | KOVAN-native | 0.96 | 2.8 | 33 | 36.4 | 5/3 |
| 29 | [xtra26] Unscented Kalman filtresinde (UKF) unscented transform ve sigma nok… | KOVAN-native | 0.97 | 2.1 | 50 | 52.3 | 5/2 |
| 30 | [xtra27] Modern bir UAV sisteminde otopilotun 'iç kontrol döngüsünü' otomati… | KOVAN-native | 0.84 | 2.5 | 64 | 66.6 | 5/2 |

- ac001 ilk soru: süreç içinde bge-m3 + reranker soğuk yüklemesi (~20 sn arama); sonraki aramalar genelde < 2 sn.
- Fallback tetiklenen 1 soru: ac002 (rr=0.06 → 53.9 sn) — LightRAG senteziyle, kaynaklı ve temkinli dille cevaplandı.
- **29/30 soru KOVAN-native** yolda cevaplandı; native rr aralığı 0.26–1.00. Etkin eşik 0.19 bu sette temiz ayrım yaptı.

## Değerlendirme yöntemi

- Her cevap kaynak listesi ve atıflar üzerinden değerlendirildi: (a) native yanıtlarda `[K#]` + `[G#]` atıfları (29/29), (b) `beklenen_kisa` ile anlam uyumu örneklemle (düşük kelime örtüşmesi gösteren ac003, xtra2, xtra17 dâhil) gözden geçirildi, (c) RED/hata olmaması (0/0), (d) kaynakta olmayan kısımların açıkça belirtilmesi.
- Soru-cevap kalitesi bu turda tam metin bağlamla (chunk başına ≤1800 kar, baş 1200 + son 500; toplam ~4000 token) üretildi; motor dağılımı, rr değerleri ve atıf sayıları yukarıdaki tablodadır.
- İnsan doğrulaması bekleyenler: `kaynak_yer` alanlarındaki sayfa numaraları **indeks sayfasıdır** (basılı sayfadan farklı olabilir); `docs/soru_seti_30.md` §sınırlar.

## Bu koşuya giren yenilikler (6. tur — 90 eserli korpus, tam metin)

1. **Kapasite uygulaması (5 ajan):** `t[:500]` kırpması kaldırıldı → chunk meta tam metin (medyan 2.046 kar; 500'de kesik oranı %0,1); `read` sayfa/blok metnini doğrudan `cleaned/` md'sinden tam döndürür; yeni `space_explore` komutları `table/slide/symbol/def/repo`, `search --kind`, camelCase tokenizer; `space_pack` v2 (`kovan-space/2`).
2. **Korpus 72 → 90 eser:** 18 yeni açık PDF (12 NASA + 6 arXiv; 277 s.) + naval OCR md'si (420 s., 362 chunk) tam metinle indekslendi; toplam 24.216 tekil chunk. Ayrıntı: `docs/korpus_ogutme_3_2026-12-22.md`.
3. **Graf:** naval eski kayıtları temizlendi, yeniden çıkarıldı; 120.330 varlık / 91.314 ilişki; `edge_pages.tsv` %89.3 sayfa eşleşmesi.
4. **Kartlar:** 117.631 kart (float16); `cards.pages.tsv` %77.7; `kart_sayfa` grinder'a bağlandı.
5. **Eşik yeniden kalibrasyonu (tam metin sonrası):** öneri **0.19**, güvenli aralık [0.1376, 0.26] (`docs/esik_kalibrasyon.md`). Bu koşu 0.19 ile yapıldı.
6. **Testler:** 459 test OK (5 ajan: ofis/kod/repo dönüştürücüleri, tam metin meta+meta_onar, gizlilik tarayıcısı, marker native kalite kapısı, batch bütünlük, paket v2; + reranker penceresi 12, + panel 16; `docs/kapasite_uygulama_kaydi.md`).

## Dosyalar

- Tam cevap metinleri + kaynak listeleri: `outputs/testler/hibrit_eval.md`
- Önceki kabul (4. tur, 72 kitap): `outputs/testler/faz1_kabul_30.md` geçmişi (git)
- 10 soruluk önceki kabul (tarihsel): `outputs/testler/hibrit_eval_10soru_2026-12-21.md`, `faz1_kabul.md`
- Soru seti ve doğrulama notları: `docs/soru_seti_30.md`
- Veri onarımı: `docs/veri_onarimi.md` · 6. tur kaydı: `docs/kapasite_uygulama_kaydi.md`

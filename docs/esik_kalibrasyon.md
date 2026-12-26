# Hibrit Yönlendirici Eşik Otomatik Kalibrasyonu (rr eşiği)

Tarih: 2026-12-22 · İş paketi: **B1** · Script: `scripts/esik_kalibrasyon.py` · Test: `tests/test_esik_kalibrasyon.py`
Space: `D:\kovan\spaces\aero-control` (60 kitap · 23.380 chunk) · Retrieval-only: **bge-m3 + bge-reranker-v2-m3** (LLM / LightRAG yok) · Cihaz: cuda
Çıktı: `outputs/logs/esik_kalibrasyon.json` · Rapor kopyası: `outputs/testler/esik_kalibrasyon.md`

## Sonuç (özet)

| Öğe | Değer |
|---|---|
| Mevcut eşik (`hybrid_ask.RR_ESIK`) | **0.15** (elle) |
| **Önerilen eşik** (`onerilen_esik`) | **0.12** (geometrik orta; `sqrt(0.0569 × 0.2551) = 0.1205 → 0.12`) |
| **Güvenli aralık** (`guvenli_aralik`) | **[0.0569, 0.2551]** — `(max_ood, min_native]` (alt dışarıda, üst dahil) |
| Bu aralıkta yönlendirme | 29/29 native-beklenen **native** · 25/25 OOD **fallback** · ac002 (0.0633) **fallback** |
| Mevcut 0.15 ile fark | **Yönlendirme değişmez** (aynı 29 native + 1 fallback; OOD 25/25 fallback) |

- Güvenli aralıkta herhangi bir eşik aynı yönlendirmeyi verir: `max_ood < t <= min_native`.
  Önerilen 0.12 aralığın geometrik ortasıdır; OOD tarafına 0.0631, native tarafına 0.1351 marj bırakır.
- Mevcut 0.15 de güvenli aralığın içindedir (OOD marjı 0.0931, native marjı 0.1051); kalibrasyon
  "mevcut eşik zaten güvenli bölgede" sonucunu verir, ancak eşik artık veriden hesaplanan dosyadan
  (`esik_kalibrasyon.json → onerilen_esik`) okunur ve ileride veri değişince yeniden kalibre edilebilir.
- `ac002` (rr = 0.0633) tasarım gereği fallback beklenen zayıf sorudur ve kalibrasyon ayrımına dahil
  edilmemiştir; önerilen 0.12'de (ve 0.15'te) fallback'te kalır. Alt sınır `fallback_beklenen` dahil
  edilerek alınsaydı aralık `(0.0633, 0.2551]` olurdu; önerilen 0.12 her iki tanımda da güvenlidir.

## Yöntem

1. **Alan içi (in-domain):** `eval/questions.yaml` (30 soru). Önceki eval tablosu
   (`outputs/testler/hibrit_eval.md`, 2026-12-21) motor sütununa göre ayrıldı:
   - `native_beklenen`: 29 soru (önceki motor `KOVAN-native`) — kalibrasyon ayrımının üst tarafı.
   - `fallback_beklenen`: 1 soru (`ac002`, önceki motor `LightRAG-fallback`; rr ≈ 0.06) — ayrım dışı,
     eşik altında kalması beklenir; üstte kalırsa rapor uyarı üretir.
2. **Alan dışı (OOD):** 25 sabit soru (script içindeki `OOD_LIST`; gerekçeli):
   genel 2 (stres testinden "Fransız İhtilali'nin nedenleri nelerdir?", "hava nasıl?"), tarih 3,
   coğrafya 3, yemek 2, spor 2, ekonomi 2, hukuk 2, genel kültür 3, sağlık/teknoloji/astronomi 3,
   **komşu ama kapsam dışı 3** (denizaltı pervanesi kavitasyonu, rüzgar türbini kanadı aerodinamiği,
   gökdelenlerde rüzgar yükü).
   - Not: "roket motoru itki denklemi" gibi bir komşu soru OOD listesine **konmadı** — korpusta
     `introduction-to-flight` §9.9 "The Rocket Equation" (s.533-534) ve "rocket equation" geçen 2 chunk
     var; yani bu korpus için kapsam içidir (OOD sayılmaz).
3. **Ölçüm:** her sorgu için yalnızca `ask_kovan.retrieve(q)` (bge-m3 top-24 → bge-reranker top-5);
   en iyi rr = `hits[0][1]`. `ask_hibrit` / LLM / LightRAG çağrılmadı.
   55 sorgu (30 + 25) toplam **108.8 sn** (ilk sorguda model soğuk yükleme 88.1 sn; sonraki sorgular
   0.3–0.5 sn). rr değerleri 4 ondalığa yuvarlandı.
4. **Karar kuralı (saf fonksiyon `oneri_hesapla`):**
   - `max_ood < min_native` ise `guvenli_aralik = [max_ood, min_native]`; `onerilen_esik` bu aralıkta
     geometrik orta `sqrt(max_ood × min_native)` (max_ood ≤ 0 ise aritmetik orta), 2 ondalığa yuvarlanıp
     aralığa kırpılır.
   - `max_ood >= min_native` ise dağılımlar örtüşür → `guvenli_aralik = []`, `onerilen_esik = null`, uyarı.
   - Deterministik: aynı rr girdileri (4 ondalık) aynı öneriyi/aralığı verir.

## rr dağılımları

| Küme | n | min | p5 | medyan | p95 | max |
|---|---|---|---|---|---|---|
| in-domain `native_beklenen` | 29 | 0.2551 | 0.2672 | 0.7698 | 0.9891 | 0.9964 |
| in-domain `fallback_beklenen` (ac002) | 1 | 0.0633 | — | 0.0633 | — | 0.0633 |
| OOD (tümü) | 25 | 0.0000 | 0.0000 | 0.0012 | 0.0326 | 0.0569 |

- Ayrım boşluğu: **max OOD 0.0569** ile **min native 0.2551** arasında **0.1982**'lik geniş boşluk var.
- OOD'un en yüksek 5'i (hepsi < 0.06):
  | rr | Kategori | Soru | İlk kaynak |
  |---|---|---|---|
  | 0.0569 | tarih | İkinci Dünya Savaşı ne zaman başladı? | aerodynamics-for-naval-aviators s.25-25 |
  | 0.0344 | komşu | Rüzgar türbini kanatlarının aerodinamik tasarımı nasıl yapılır? | synthesis-of-subsonic-airplane-design s.269-269 |
  | 0.0256 | coğrafya | Dünyanın en büyük okyanusu hangisidir? | aircraft-design-a-conceptual-approach s.31-31 |
  | 0.0216 | genel kültür | Müzikte nota isimleri nelerdir? | aircraft-performance-and-design s.384-385 |
  | 0.0168 | komşu | Gökdelenlerde rüzgar yükü nasıl hesaplanır? | helicopter-flight-dynamics s.135-135 |
- Alan içinde sınıra en yakın native-beklenen sorular: xtra11 **0.2551**, xtra1 **0.2600**,
  ac003 **0.2781**, xtra15 **0.3290**, xtra2 **0.3535**; en yüksek: xtra5 **0.9964**, xtra20 **0.9927**,
  xtra24 **0.9838**.

## Mevcut 0.15 ile karşılaştırma

| Eşik | in-domain native | in-domain fallback | OOD fallback | OOD native | Yönlendirme |
|---|---|---|---|---|---|
| mevcut **0.15** | 29/30 | 1/30 (ac002) | 25/25 | 0/25 | — |
| önerilen **0.12** | 29/30 | 1/30 (ac002) | 25/25 | 0/25 | **değişmez** |

- Mevcut 0.15'te: native-beklenen 29/29 native, fallback-beklenen 1/1 fallback, OOD 25/25 fallback
  (OOD native 0).
- 0.15 ile 0.12 arasında hiçbir ölçülen rr yok (aralık 0.0569–0.2551 boş); bu nedenle yönlendirme
  birebir aynıdır ve 30 soruluk tam eval'in yeniden koşulmasına gerek yoktur (LLM'siz yönlendirme
  değişimi bu setlerle kanıtlandı).
- Önerilen 0.12'nin gerekçesi: güvenli aralığın geometrik ortası; iki sınıra da göreli olarak dengeli
  mesafe (0.0631 / 0.1351). Mevcut 0.15 de güvenli aralıktadır; öneri muhafazakâr biçimde "davranışı
  değiştirmeyen" tarafta kalır.

## hybrid_ask entegrasyonu

`hybrid_ask.etkin_esik()` çalışma anında şu öncelikle çözülür (import sırasında dosya okunmaz):

1. `KOVAN_RR_ESIK` ortam değişkeni (sonlu float; test / elle override),
2. `<ROOT>/outputs/logs/esik_kalibrasyon.json` → `onerilen_esik` (geçerli sayı ve **0.02–0.50** aralığında),
3. varsayılan `RR_ESIK = 0.15`.

- Dosya yok / bozuk JSON / geçersiz veya aralık dışı değer → sessizce 0.15'e düşülür.
- `ask_hibrit` karşılaştırması: `best_rr >= etkin_esik()`; motor/etiket metinleri (`en iyi rr=`) aynı kaldı.
- `--eval` raporu başlığı ve fallback satırı etkin eşiği yazar (`Eşik: best_rr < {esik} → fallback`).
- Kalibrasyon dosyası space'e özgüdür: başka petek kendi `outputs/logs/esik_kalibrasyon.json` dosyasını
  üretmedikçe varsayılan 0.15 ile çalışır.

**Doğrulama (gerçek space, kalibrasyon JSON'u yazıldıktan sonra):**

```
RR_ESIK sabiti: 0.15
kalibrasyon dosyasi onerilen_esik: 0.12
etkin_esik (dosya ile): 0.12 | kaynak: kalibrasyon
KOVAN_RR_ESIK=0.5 -> etkin_esik: 0.5 | kaynak: env | etkin_esik(): 0.5
```

**Testler (model/GPU gerektirmez):**

- `python -m unittest tests.test_esik_kalibrasyon tests.test_ret_kalite -v` → **Ran 36 tests … OK**
  (yeni 21 test + mevcut 15 ret kalite testi; kalibrasyon dosyası mevcutken de geçer).
- `python -m unittest discover -s tests` → **Ran 177 tests … OK** (tüm mevcut testler + yeni testler).

## Sınırlar ve riskler

- **Tek petek / tek model:** ölçüm yalnızca `aero-control` (60 kitap · 23.380 chunk) ve tek model çifti
  (bge-m3 + bge-reranker-v2-m3, top-24 aday → en iyi rr) içindir. Başka petek, yeni kitap/indeks veya
  model değişikliğinde eşik yeniden kalibre edilmelidir.
- **OOD listesi özneldir:** 25 soru ağırlıklı olarak açık alan dışı + 3 komşu mühendislik sorusudur;
  liste script içinde sabittir. Farklı bir OOD listesi `max_ood`'u değiştirebilir (bu koşuda 0.0569).
  Boşluk geniş olduğundan (0.057 ↔ 0.255) bu oynama öneriyi hemen etkilemez.
- **Eşik seçimi:** öneri, iki dağılım arasındaki boşlukta (anlamlı-güvenli aralık) geometrik orta olarak
  seçildi; tek bir "optimal" istatistiksel eşik iddiası değildir. GPU float yuvarlaması / indeks
  güncellemeleri rr'yi ~±0.005 oynatabilir; 0.12 aralığın ortasında olduğundan bu oynama yönlendirmeyi
  değiştirmez.
- **Fallback beklenen sorular:** `ac002` gibi zayıf/fallback tasarımlı sorular ayrım dışıdır; önerilen
  eşiğin üstüne çıkarlarsa JSON'da uyarı üretilir. Fallback grubunun da korunması istenirse alt sınır
  `max(max_ood, max_fallback_beklenen)` alınmalıdır (bu koşuda 0.0633; 0.12 yine güvenli).
- **Yeniden kalibre:** ileride eval sonuçları düşerse (yeni korpus/indeks/model, soruların zorlaşması,
  `min_native` düşmesi veya OOD yükselmesi) `python scripts\esik_kalibrasyon.py` yeniden koşulup JSON
  güncellenmelidir; `hybrid_ask` dosyayı çalışma anında okuduğu için ek kod değişikliği gerekmez.
  Bu iş paketinde 30 soruluk LLM'li tam eval koşulmadı (yönlendirme değişmediği için gerek görülmedi).

## Ek — tam tablolar

### Alan içi 30 soru (rr'ye göre artan)

| id | Soru | Önceki motor | Grup | rr | İlk kaynak |
|---|---|---|---|---|---|
| ac002 | UAV autopilotunda döngü katmanları (açı hızı → açı → hız → pozisyon) neden bu sıradadır? | LightRAG-fallback | fallback_beklenen | 0.0633 | introduction-to-uav-systems s.134-134 |
| xtra11 | Küçük bozunum (small perturbation) varsayımıyla uçağın hareket denklemleri boyuna ve yanal-yönsel olarak neden iki ayrı gruba ayrılabilir? | KOVAN-native | native_beklenen | 0.2551 | flight-dynamics-principles s.30-30 |
| xtra1 | roll damping nedir ve hangi parametreler etkiler? | KOVAN-native | native_beklenen | 0.2600 | helicopter-flight-dynamics s.418-418 |
| ac003 | Gain scheduling ile adaptive control arasındaki temel fark nedir? | KOVAN-native | native_beklenen | 0.2781 | robust-adaptive-control s.22-22 |
| xtra15 | Nyquist kararlılık kriteri, açık çevrim L(jω) eğrisinin kritik (-1) noktası etrafındaki dolanmalarını nasıl yorumlar? | KOVAN-native | native_beklenen | 0.3290 | automatic-flight-control s.354-354 |
| xtra2 | PID kontrolörü uçan araçta neden yeterli olur ya da olmaz? | KOVAN-native | native_beklenen | 0.3535 | arxiv-2005-09858-quadrotor-control-survey s.6-6 |
| xtra13 | Kök yer eğrisi (root locus) çiziminde karakteristik denklemden çıkan açı ve büyüklük koşulları nelerdir? | KOVAN-native | native_beklenen | 0.3643 | automatic-flight-control s.420-420 |
| xtra6 | Uçağın yanal-yönsel hareketinde Dutch roll, spiral ve roll modları nasıl ayırt edilir? | KOVAN-native | native_beklenen | 0.4460 | flight-dynamics-principles s.327-327 |
| xtra7 | Faz ve kazanç payı (gain margin, phase margin) nedir ve kararlılık için neden önemlidir? | KOVAN-native | native_beklenen | 0.4576 | feedback-systems-an-introduction-for-scientists-and-engineer s.291-291 |
| xtra8 | İndüklenmiş sürükleme katsayısı, eliptik taşıma dağılımı varsayımıyla hangi formülle ifade edilir ve bu dağılım hangi kanat planformunda ortaya çıkar? | KOVAN-native | native_beklenen | 0.5162 | introduction-to-flight s.240-240 |
| xtra18 | LQG (doğrusal-kuadratik-Gauss) problemi ayrıştırma ilkesiyle (separation principle) hangi iki alt probleme indirgenir? | KOVAN-native | native_beklenen | 0.5616 | optimal-state-estimation s.310-310 |
| xtra10 | Maksimum taşıma katsayısı C_L,max stall hızını nasıl etkiler ve kanat profili seçiminde bu neden önemlidir? | KOVAN-native | native_beklenen | 0.6197 | airplane-performance-stability-and-control s.204-204 |
| xtra4 | LQR tasarımında Q ve R matrislerinin rolü nedir? | KOVAN-native | native_beklenen | 0.6301 | linear-system-theory-and-design s.245-245 |
| xtra12 | Kararlılık türevleri (stability derivatives) uçuş dinamiği denklemlerinde hangi rolü oynar ve neden merkezi öneme sahiptir? | KOVAN-native | native_beklenen | 0.6306 | dynamics-of-atmospheric-flight s.141-141 |
| xtra9 | Pervaneli ve jet motorlu uçaklarda maksimum havada kalış (endurance) için gereken uçuş koşulları nasıl farklılaşır? | KOVAN-native | native_beklenen | 0.6832 | understanding-flight s.199-199 |
| xtra25 | Uzun menzilli bir seyir füzesinde GPS ve INS entegrasyonu navigasyona ne kazandırır ve Kalman filtresi burada hangi rolde kullanılır? | KOVAN-native | native_beklenen | 0.7698 | tactical-and-strategic-missile-guidance s.589-589 |
| xtra3 | Kalman filtresi UAV navigasyonunda nerede kullanılır? | KOVAN-native | native_beklenen | 0.7784 | nasa-tp-navigation-filter-best-practices-2025 s.37-37 |
| ac001 | Phugoid modun karakteristik özellikleri nelerdir ve hangi varsayımlarla türetilir? | KOVAN-native | native_beklenen | 0.8010 | flight-dynamics-principles s.169-169 |
| xtra27 | Modern bir UAV sisteminde otopilotun 'iç kontrol döngüsünü' otomatikleştirmesi ne anlama gelir ve hangi uçuş büyüklükleri hangi girdilere göre korunur? | KOVAN-native | native_beklenen | 0.8443 | introduction-to-uav-systems s.134-134 |
| xtra17 | Tam-mertebe durum gözlemcisi kullanan durum geri beslemeli bir sistemde kutup yerleştirme ve gözlemci tasarımı neden birbirinden bağımsız yapılabilir? | KOVAN-native | native_beklenen | 0.8461 | modern-control-engineering s.784-784 |
| xtra14 | Routh-Hurwitz kriterinde kararlılık, Routh dizisinin ilk sütunundaki elemanlara ve Hurwitz determinantlarına göre nasıl belirlenir? | KOVAN-native | native_beklenen | 0.8608 | automatic-flight-control s.336-336 |
| xtra21 | MIMO geri beslemeli doğrusallaştırmada (input-output linearization) ayrıştırma (decoupling) matrisi E'nin tersinir olması neden gereklidir ve E tekil olduğunda ne yapılır? | KOVAN-native | native_beklenen | 0.9004 | applied-nonlinear-control s.282-282 |
| xtra19 | Model referanslı adaptif kontrol (MRAC) şemasının temel bileşenleri ve izleme hatası nasıl tanımlanır? | KOVAN-native | native_beklenen | 0.9108 | robust-adaptive-control s.327-327 |
| xtra23 | Bir uçağın trim (dengeli uçuş) koşulunun sağlanması için kuvvetler ve momentler açısından ne gereklidir? | KOVAN-native | native_beklenen | 0.9117 | flight-dynamics-principles s.80-80 |
| xtra16 | Zamanla değişmeyen doğrusal bir durum denklemi için kontrol edilebilirlik ve gözlenebilirlik rank koşulları nasıl ifade edilir? | KOVAN-native | native_beklenen | 0.9184 | linear-system-theory-rugh s.163-163 |
| xtra22 | Lyapunov doğrudan yönteminde (Direct Method) bir V(x) fonksiyonunun pozitif tanımlı olması ve türevinin işareti yerel kararlılık hakkında ne söyler? | KOVAN-native | native_beklenen | 0.9304 | applied-nonlinear-control s.78-78 |
| xtra26 | Unscented Kalman filtresinde (UKF) unscented transform ve sigma noktaları doğrusal olmayan fonksiyonun ortalama ve kovaryansına nasıl aktarılır? | KOVAN-native | native_beklenen | 0.9470 | kalman-filter-for-beginners s.334-334 |
| xtra24 | Helikopter rotor kanadının flapping (çırpınma) tepkisi neden 90° faz gecikmesi gösterir ve flap frekansı ω_RF > 1 olduğunda bu gecikme nasıl değişir? | KOVAN-native | native_beklenen | 0.9838 | flight-dynamics s.133-133 |
| xtra20 | Yapısal olmayan belirsizlik altında kararlılığı incelemek için küçük kazanç teoremi (small-gain theorem) hangi koşulu sağlar ve bu koşulun Nyquist kriteriyle ilişkisi nedir? | KOVAN-native | native_beklenen | 0.9927 | modern-control-engineering s.820-820 |
| xtra5 | Kalman filtresinde süreç gürültüsü Q ve ölçüm gürültüsü R matrisleri neyi ifade eder? | KOVAN-native | native_beklenen | 0.9964 | kalman-filter-for-beginners s.170-170 |

### Alan dışı (OOD) 25 soru (rr'ye göre azalan)

| # | Kategori | Soru | rr | İlk kaynak |
|---|---|---|---|---|
| 1 | tarih | İkinci Dünya Savaşı ne zaman başladı? | 0.0569 | aerodynamics-for-naval-aviators s.25-25 |
| 2 | komsu | Rüzgar türbini kanatlarının aerodinamik tasarımı nasıl yapılır? | 0.0344 | synthesis-of-subsonic-airplane-design s.269-269 |
| 3 | cografya | Dünyanın en büyük okyanusu hangisidir? | 0.0256 | aircraft-design-a-conceptual-approach s.31-31 |
| 4 | genel_kultur | Müzikte nota isimleri nelerdir? | 0.0216 | aircraft-performance-and-design s.384-385 |
| 5 | komsu | Gökdelenlerde rüzgar yükü nasıl hesaplanır? | 0.0168 | helicopter-flight-dynamics s.135-135 |
| 6 | tarih | İstanbul'un fethi hangi yılda gerçekleşti? | 0.0082 | missile-guidance-and-control-systems s.485-485 |
| 7 | genel_kultur | Rönesans nedir? | 0.0078 | introduction-to-uav-systems s.49-49 |
| 8 | genel | hava nasıl? | 0.0056 | aircraft-performance-and-design s.549-549 |
| 9 | astronomi | Güneş Sistemi'ndeki gezegenler hangileridir? | 0.0038 | nonlinear-systems s.571-571 |
| 10 | cografya | Amazon Nehri hangi kıtadadır? | 0.0020 | countering-unmanned-aircraft-systems s.633-635 |
| 11 | spor | Basketbolda üç saniye kuralı nedir? | 0.0020 | kalman-filter-for-beginners s.271-272 |
| 12 | cografya | Türkiye'nin en yüksek dağı hangisidir? | 0.0015 | introduction-to-flight s.67-67 |
| 13 | teknoloji | Python'da liste ile demet arasındaki fark nedir? | 0.0012 | category-theory-for-the-sciences s.167-167 |
| 14 | yemek | Baklava hamuru nasıl hazırlanır? | 0.0008 | fiber-reinforced-composites-mallick s.440-440 |
| 15 | genel_kultur | Suç ve Ceza romanının konusu nedir? | 0.0005 | nonlinear-systems s.563-563 |
| 16 | spor | Futbolda ofsayt kuralı nedir? | 0.0004 | convex-optimization s.555-555 |
| 17 | tarih | Osmanlı İmparatorluğu ne zaman kuruldu? | 0.0003 | introduction-to-flight s.430-431 |
| 18 | ekonomi | Enflasyon ile faiz arasındaki ilişki nedir? | 0.0003 | feedback-systems-an-introduction-for-scientists-and-engineer s.26-26 |
| 19 | saglik | Grip nasıl geçer? | 0.0003 | aircraft-flight-dynamics-and-control s.304-304 |
| 20 | genel | Fransız İhtilali'nin nedenleri nelerdir? | 0.0002 | fundamentals-of-flight s.329-329 |
| 21 | komsu | Denizaltı pervanesi kavitasyonu nedir? | 0.0002 | tactical-and-strategic-missile-guidance s.532-532 |
| 22 | hukuk | Kira sözleşmesi nasıl feshedilir? | 0.0001 | aircraft-design-a-conceptual-approach s.167-167 |
| 23 | yemek | Mercimek çorbası nasıl yapılır? | 0.0000 | fiber-reinforced-composites-mallick s.95-95 |
| 24 | ekonomi | Borsa nedir? | 0.0000 | computer-controlled-systems s.80-80 |
| 25 | hukuk | Miras hukukunda saklı pay nedir? | 0.0000 | kalman-filtering-theory-and-practice s.190-190 |

### Kalibrasyon JSON şeması (özet)

`outputs/logs/esik_kalibrasyon.json` üst düzey alanlar: `baslik`, `tarih`, `space`, `mevcut_esik`,
`onerilen_esik`, `guvenli_aralik`, `guvenli_aralik_kural`, `kabul_araligi`, `guvenli`, `max_ood`,
`min_native`, `uyarilar`, `karar`, `in_domain{n, native_beklenen[], fallback_beklenen[], min, p5, medyan,
max, fallback_min, fallback_max, kaynak, sorular[]}`, `ood{n, min, medyan, p95, max, sorgular[]}`,
`mevcut_esik_analizi`, `onerilen_esik_analizi`, `yonlendirme_degisir_mi`.
`hybrid_ask.etkin_esik()` bu dosyadan yalnızca `onerilen_esik` alanını okur.

---

## 6. tur (2026-12-22) — tam metin + reranker pencere düzeltmesi sonrası yeniden kalibrasyon

P0-1 ile chunk meta tam metne dönünce (`t[:500]` kalktı) reranker'a giden metin 500 karakterden 2400+ karaktere çıktı; `CrossEncoder(max_length=512)` uzun pasajlarda skorları çökertti (ör. xtra17 native-beklenen: **0.8461 → 0.0213**; xtra11 0.2551 → 0.1678; OOD "Gökdelenlerde rüzgar yükü…" 0.1186) ve ilk kalibrasyon **örtüşme** verdi (`max_ood=0.1186 ≥ min_native=0.0213` → `onerilen_esik=null` uyarısı). O hatalı çıktı `outputs/logs/_esik_bak_20261222_171542/` altında saklıdır (eski 72-kitaplık 0.12 kalibrasyonu da aynı yedekte).

**Çözüm:** `ask_kovan.rerank_puanla` — aday chunk 500 kar / 250 adım pencerelere bölünür, tüm (soru, pencere) çiftleri tek partide skorlanır, adayın skoru **pencerelerinin maksimumu**dur (`docs/temsil_derinligi_uygulama.md` §10). Pencere skorları eski ayrımı geri getirdi (xtra17 0.8461, xtra11 0.4096, ac001 0.4207, xtra2 0.9097; OOD gökdelen 0.0248, rüzgar türbini 0.0559). Sorgu başına ~157–243 çift ≈ 1,5–2,2 sn (GPU).

**Yeni kalibrasyon (90 eser, 24.216 tekil chunk, 55 sorgu, 161,3 sn; `--mevcut-esik 0.12`):**

| Küme | n | Özet |
|---|---|---|
| In-domain native-beklenen | 29 | min **0,2600** · p5 0,4898 · medyan 0,9004 · max 0,9964 |
| In-domain fallback-beklenen (ac002) | 1 | rr 0,0633 |
| OOD | 25 | min 0,0001 · medyan 0,0034 · p95 0,0943 · max **0,1376** |

- **Güvenli aralık [0,1376, 0,2600] · önerilen eşik 0,19** (geometrik orta; `outputs/logs/esik_kalibrasyon.json`; rapor kopyası `outputs/testler/esik_kalibrasyon.md`).
- Mevcut 0,12 ile: in-domain 29/30 native, fallback 1/30; OOD 24/25 fallback (1 OOD native — `max_ood=0.1376 > 0.12`). Yeni 0,19 ile: native-beklenen **29/29 native**, OOD **25/25 fallback** → yönlendirme değişir; eşik dosyası bu yüzden 0,19'a güncellendi.
- 30 soruluk eval ve `faz1_kabul_30.md` bu eşikle (0,19) üretildi; ayrıntılar `docs/korpus_ogutme_3_2026-12-22.md` ve `docs/kapasite_uygulama_kaydi.md` §5.

---

## 7. tur (2026-12-23) — chunk v2 (≤1200 kar) sonrası yeniden kalibrasyon + pencere 700/350

Chunk v2 (`MAX_CHARS = 1200`; 24.216 → **56.286** chunk, `_all` 56.050) reranker skor dağılımını değiştirdi. İlk kalibrasyon (pencere 500/250, chunk v2) **örtüşme** verdi: native-beklenen min **0,3383** (xtra1) ↔ OOD max **0,3488** ("Dünyanın en büyük okyanusu hangisidir?" → `tactical-and-strategic-missile-guidance s.635`, Pasifik/Okyanus bağlamı); ac002 0,176; `onerilen_esik=null`. Eski (chunk v1, 0,19) kalibrasyon `outputs/logs/_esik_bak_20261223_104715/` altında yedeklidir.

Pencere boyu deneyi (W/stride; aynı chunk v2 indeksi):

| W/stride | xtra1 (native min) | ac002 (fallback-beklenen) | OOD "okyanus" | OOD "gökdelen" |
|---|---:|---:|---:|---:|
| 400/200 | 0,3950 | 0,0722 | 0,2397 | 0,1521 |
| 500/250 | 0,3383 | 0,1760 | 0,3488 | 0,1693 |
| 600/300 | 0,2977 | 0,1134 | 0,3984 | 0,0450 |
| **700/350** | **0,4289** | **0,1116** | **0,2584** | **0,1001** |
| 900/450 | 0,3963 | 0,1279 | 0,1677 | 0,0243 |
| 1100/550 | 0,4120 | 0,0648 | 0,1186 | 0,0243 |

**Seçim: `RERANK_PENCERE_KAR = 700`, `RERANK_ADIM_KAR = 350`** (`ask_kovan.py`; `test_rerank_pencere.py` 12 test güncellendi). 1200 kar chunk'ta 1–3 pencere; sorgu başına ~40–70 çift (hızlı).

**Yeni kalibrasyon (chunk v2 + pencere 700/350; 55 sorgu, 75,0 sn):**

| Küme | n | Özet |
|---|---|---|
| In-domain native-beklenen | 29 | min **0,4289** · p5 0,5313 · medyan 0,8166 · max 0,9985 |
| In-domain fallback-beklenen (ac002) | 1 | rr 0,1116 |
| OOD | 25 | min 0,0000 · medyan 0,0023 · p95 0,0984 · max **0,2584** |

- **Güvenli aralık [0,2584, 0,4289] · önerilen eşik 0,33** (geometrik orta; `outputs/logs/esik_kalibrasyon.json`, rapor `outputs/testler/esik_kalibrasyon.md`).
- 0,33 ile: native-beklenen **29/29 native**, fallback-beklenen ac002 fallback, OOD **25/25 fallback**. Eski 0,19 ile chunk v2'de 1 OOD ("okyanus", 0,3488) native'e düşüyordu → eşik 0,33'e güncellendi; 30 soru eval ve `faz1_kabul_30.md` bu eşikle üretildi.

## H6 güncelleme notu (2026-12-23, Ajan 5 — Dalga 1)

> Yukarıdaki rapor **tarihseldir** (2026-12-22, 60 kitap, eski `eval/questions.yaml` + sabit `OOD_LIST`).

- `scripts/esik_kalibrasyon.py` artık varsayılan olarak **`eval/ayar_seti.yaml`** okur
  (`tip: cevaplanabilir` = 28 in-domain, `tip: cevapsiz` = 22 OOD; dosya `<space>/eval/` yoksa depo
  kökü `eval/`). Eski 30 soruluk `eval/questions.yaml` yalnız `--questions` ile açıkça verilirse
  kullanılır (o dosyada `tip` alanları konu türüdür → hepsi in-domain sayılır, OOD için `OOD_LIST`).
- `eval/sinav_seti.yaml` (50 + 25) **ölçüm** setidir; eşik ayarında kullanılamaz — betik bu dosyayı
  `--questions` ile alırsa hata verir. Eşik yalnız ayar setiyle seçilir; sınav seti Dalga 3'te açılır.
- Çıktı JSON'una `sorular_dosyasi` ve `sinav_seti_kullanilmadi: true` alanları eklendi.
- Ayrıntılar: `docs/olcum.md` §1-2, `docs/sinav_seti.md`.

## Dalga 3 ayar seti denemesi (2026-12-23 akşam, Ajan 5)

İlk kez yeni **ayar seti** (`eval/ayar_seti.yaml`: 28 cevaplanabilir + 22 cevapsiz) ile koşuldu
(sinav seti kullanılmadı; `sorular_dosyasi: ayar_seti.yaml`, `sinav_seti_kullanilmadi: true`;
3 dk 15 sn; arşiv: `outputs/logs/_esik_bak_dalga3_20261223_180421/esik_kalibrasyon_dalga3_ortusuk.json|.md`):

| Öğe | Değer |
|---|---|
| in-domain (n=28) | min **0,0715** (a018) · p5 0,1681 · medyan 0,9063 · max 0,9932 |
| OOD (n=22) | min 0,0001 · medyan 0,0613 · p95 0,5611 · max **0,7475** (Rafale azami hızı sorusu) |
| Güvenli aralık | **yok** (max_ood 0,7475 ≥ min_native 0,0715) · önerilen eşik `null` |
| Mevcut 0,33 ile | in-domain **24/28** native (a018 0,0715 · a022 0,1635 · a011 0,1765 · a020 0,315 2. tura düşer) · OOD **19/22** fallback (3'ü eşik üstü: 0,3594 Leishman alıştırması · 0,5717 dizel BMEP · 0,7475 Rafale) |

**Karar:** örtüşen deneme JSON/MD'si arşive alındı ve **mevcut 0,33 korundu** (yukarıdaki 2026-12-23
sabahı 90 eserlik koşunun JSON/MD'si yedekten geri yüklendi: `onerilen_esik 0.33`, aralık
[0.2584, 0.4289]; `hybrid_ask.etkin_esik()` → 0,33 'kalibrasyon'). Sınav seti ölçümü bu eşikle
yapıldı (bkz. `docs/olcum.md` §4-5).

## Dalga 4 ayar seti denemesi (2026-12-24, Ajan 5 — OCR4 verisiyle)

Yeni veriyle (`_all` 87.241 chunk; 4 açık kitap yeniden OCR) ayar seti (`eval/ayar_seti.yaml` 28+22)
tekrar koşuldu (3 dk 05 sn; ölçüm 182,0 sn; `sorular_dosyasi: ayar_seti.yaml`,
`sinav_seti_kullanilmadi: true`):

| Öğe | Dalga 4 (2026-12-24) | Dalga 3 (2026-12-23) |
|---|---|---|
| in-domain (n=28) | min **0,0715** · p5 0,1681 · medyan 0,9063 · max 0,9932 | aynı |
| OOD (n=22) | min 0,0001 · medyan 0,0613 · p95 0,5611 · max **0,7475** | aynı |
| Güvenli aralık / öneri | **yok** / `null` (örtüşme) | yok / `null` |
| 0,33 ile | in-domain 24/28 native · OOD 19/22 fallback (3 eşik üstü) | aynı |

**Karar:** dağılımlar yine örtüştü → **0,33 korundu**. Örtüşen deneme
`outputs/logs/esik_kalibrasyon_dalga4_ortusuk.json` + `outputs/logs/esik_kalibrasyon_dalga4_ortusuk.md`
olarak arşivlendi; `outputs/logs/esik_kalibrasyon.json` ve `outputs/testler/esik_kalibrasyon.md`
yedekten geri yüklendi (`onerilen_esik 0.33`, aralık [0.2584, 0.4289], 23 Aralık sabahı 90 eserlik
koşu); `hybrid_ask.etkin_esik()` → 0,33 (`kalibrasyon`). Sınav seti bu eşikle 24 Aralık'ta koşuldu
(`docs/olcum.md` §11).

## Dalga 5 ayar seti denemesi (2026-12-24 akşam, Ajan 5 — OCR5 verisiyle)

Yeni veriyle (`_all` 87.953 chunk; kalan 4 bozuk-OCR kitabı yeniden OCR) ayar seti (28+22) tekrar
koşuldu (3 dk 42 sn; ölçüm 218,8 sn): in-domain min **0,0715** · p5 0,1681 · medyan 0,9063 · max
0,9932; OOD min 0,0001 · medyan 0,0613 · p95 0,5611 · max **0,7475** — Dalga 3 ve 4 ile **birebir
aynı**. Güvenli aralık yok, öneri `null` → **0,33 korundu** (üçüncü örtüşme). Örtüşen deneme
`outputs/logs/esik_kalibrasyon_dalga5_ortusuk.json|md`; `esik_kalibrasyon.json` +
`outputs/testler/esik_kalibrasyon.md` yedekten geri yüklendi (`onerilen_esik 0.33`, aralık
[0.2584, 0.4289]); `hybrid_ask.etkin_esik()` → 0,33 (`kalibrasyon`). Sınav seti bu eşikle koşuldu
(`docs/olcum.md` §12).

## Dalga 6 ayar seti denemesi (2026-12-25, Ajan 5 — D2: 20 açık eserin grafı + kart tazeleme sonrası)

Veri değişmedi (`_all` 87.953 chunk; cleaned/lexical aynı; D2 yalnız graf + kanıt→sayfa + kart + `space_pack`:
temiz graf 119.739/90.184 → **162.111/123.583**, kart 117.096 → **158.065**, `extract_state` **17.457**) ve ayar
seti (28+22) tekrar koşuldu (15:57:40–16:01:45 = 4 dk 05 sn; ölçüm 241,3 sn): in-domain min **0,0715** · p5 0,1681 ·
medyan 0,9063 · max 0,9932; OOD min 0,0001 · medyan 0,0613 · p95 0,5611 · max **0,7475** — Dalga 3, 4 ve 5 ile
**birebir aynı** (28+22 rr ve soru listesi Dalga 5 arşiviyle birebir eşit). Güvenli aralık yok, öneri `null` →
**0,33 korundu** (dördüncü örtüşme). Örtüşen deneme `outputs/logs/esik_kalibrasyon_dalga6_ortusuk.json|md`;
`outputs/logs/esik_kalibrasyon.json` yedekten geri yüklendi (17.903 B, SHA256 `AA23D602…C807B`; `onerilen_esik 0.33`,
aralık [0.2584, 0.4289]); `hybrid_ask.esik_coz()` → `(0.33, 'kalibrasyon')`. Sınav seti bu eşikle koşuldu
(`docs/olcum.md` §13).

## Dalga 7 ayar seti denemesi (2026-12-25 akşam, Ajan 5 — `ret_mi` ondalık-nokta düzeltmesi sonrası)

Veri değişmedi (D2 sonrası: manifest 26 / 19.752 / 47.009 / 36.915 / 48.069; `local_counts` 139 / 87.953 / 162.111 /
123.583 / 158.065; `extract_state` 17.457); kod düzeltmesi `ret_mi` (retrieval-only kalibrasyonu etkilemez) sonrası
ayar seti (28+22) tekrar koşuldu (17:33:57–17:38:28 = 4 dk 31 sn; ölçüm 265,1 sn): in-domain min **0,0715** · p5 0,1681 ·
medyan 0,9063 · max 0,9932; OOD min 0,0001 · medyan 0,0613 · p95 0,5611 · max **0,7475** — Dalga 3–6 ile **birebir
aynı** (28+22 rr ve soru listeleri Dalga 6 arşiviyle eşit). Güvenli aralık yok, öneri `null` → **0,33 korundu**
(beşinci örtüşme). Örtüşen deneme `outputs/logs/esik_kalibrasyon_dalga7_ortusuk.json|md`; `outputs/logs/esik_kalibrasyon.json`
yedekten geri yüklendi (17.903 B, SHA256 `AA23D602…C807B`; `onerilen_esik 0.33`, aralık [0.2584, 0.4289]);
`hybrid_ask.esik_coz()` → `(0.33, 'kalibrasyon')`. Sınav seti bu eşikle koşuldu (`docs/olcum.md` §14).

## Dalga 8 ayar seti denemesi (2026-12-26, Ajan 5 — `ret_mi` D8 kapsam-dışı ret kuralı sonrası)

Veri değişmedi (D2 sonrası: manifest 26 / 19.752 / 47.009 / 36.915 / 48.069; `local_counts` 139 / 87.953 / 162.111 /
123.583 / 158.065; `extract_state` 17.457); `ret_mi` D8 düzeltmesi (`51aec3d`; retrieval-only kalibrasyonu etkilemez)
sonrası ayar seti (28+22) tekrar koşuldu (09:09:58–09:23:28 = 13 dk 30 sn duvar; ölçüm 801,1 sn — makinedeki yoğun
CPU/GPU yükü nedeniyle soğuk model yüklemesi uzadı, sorgu başına süreler normal 1,4–2,2 sn): in-domain min **0,0715** ·
p5 0,1681 · medyan 0,9063 · max 0,9932; OOD min 0,0001 · medyan 0,0613 · p95 0,5611 · max **0,7475** — Dalga 3–7 ile
**birebir aynı** (28+22 rr ve soru listeleri Dalga 7 arşiviyle eşit). Güvenli aralık yok, öneri `null` → **0,33 korundu**
(altıncı örtüşme). Örtüşen deneme `outputs/logs/esik_kalibrasyon_dalga8_ortusuk.json|md`; `outputs/logs/esik_kalibrasyon.json`
yedekten geri yüklendi (17.903 B, SHA256 `AA23D602…C807B`; `onerilen_esik 0.33`, aralık [0.2584, 0.4289]);
`hybrid_ask.esik_coz()` → `(0.33, 'kalibrasyon')`. Sınav seti bu eşikle koşuldu (`docs/olcum.md` §15).


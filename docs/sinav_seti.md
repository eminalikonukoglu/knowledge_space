# Sınav Seti ve Ayar Seti (H6) — Yapı, Sayılar, Üretim

> Ajan 5 — Dalga 1 · 2026-12-23 · Dosyalar: `eval/sinav_seti.yaml` (ölçüm) · `eval/ayar_seti.yaml` (eşik ayarı)
> Ölçüm düzeni ve puanlar: [`docs/olcum.md`](olcum.md)

## 1. Kural

- **Sınav seti (`eval/sinav_seti.yaml`)**: gerçek bağımsız ölçüm içindir; **yalnız Dalga 3'te** (Dalga 2
  veri yenilemesinden sonra) gerçek LLM ile koşulur. Eşik ayarında kullanılmaz; `esik_kalibrasyon.py`
  bu dosyayı görürse hata verir. Beklenen kaynaklar arama çalıştırılmadan önce yazılmıştır.
- **Ayar seti (`eval/ayar_seti.yaml`)**: eşik (`rr`) seçimi için kullanılır; `esik_kalibrasyon.py`
  varsayılanıdır (`tip: cevaplanabilir` → in-domain, `tip: cevapsiz` → OOD). Sınav setiyle soru ve
  eser+sayfa örtüşmesi yoktur.
- **Eski 30 soru (`eval/questions.yaml`)**: değiştirilmedi; yalnız gerileme testi olarak kalır.

## 2. Şema (her iki dosyada aynı)

| Alan | Anlam |
|---|---|
| `id` | `sNNN` (sınav cevaplanabilir) · `oNNN` (sınav cevapsiz) · `aNNN` (ayar cevaplanabilir) · `aoNN` (ayar cevapsiz) |
| `tip` | `cevaplanabilir` \| `cevapsiz` |
| `kategori` | konu alanı (kontrol, aerodinamik, kestirim, iha, ...) · cevapsızda OOD türü (`korpusta-olmayan-kitap`, `guncel-olay`, `spesifik-sayi`, `komsu-muhendislik`, `genel-kultur`) |
| `soru` | Sorulan soru (Türkçe) |
| `beklenen_kisa` | Cevaplanabilirde beklenen kısa cevap; cevapsızda neden cevapsız olduğu |
| `beklenen_kaynak` | Beklenen eser slug'ı (cevaplanabilir) · `null` (cevapsiz) |
| `kaynak_yer` | cleaned md sayfa işareti (`s.N`, `s.N-M`, `§`, Eq.) · `null` (cevapsiz) |
| `zorluk` | `kolay` \| `orta` \| `zor` |
| `gerekce` | Sayfa kanıtı (alıntı) / seçim gerekçesi / cevapsızlık gerekçesi |

Örnek kayıtlar:

```yaml
- id: s031
  tip: cevaplanabilir
  kategori: döner-kanat
  soru: "Askıdaki (hover) bir helikopter rotorunun indüklenmiş gücü hangi ifadeyle verilir ve toplam gücün yaklaşık ne kadarını oluşturur?"
  beklenen_kisa: "P_i = T v_i = T^(3/2) / sqrt(2 rho A_d) olarak verilir (A_d disk alanı); askıdaki gücün yaklaşık %70'ini indüklenmiş güç oluşturur."
  beklenen_kaynak: "helicopter-flight-dynamics"
  kaynak_yer: "s.85 (§2, Eq. 2.58)"
  zorluk: orta
  gerekce: "s.85: 'Pi = T vi = T^(3/2)/sqrt(2 rho A_d) (2.58) ... induced power which accounts for about 70% of the power required in hover'."
```

```yaml
- id: o009
  tip: cevapsiz
  kategori: guncel-olay
  soru: "2026 FIFA Dünya Kupası finalini hangi takım kazandı?"
  beklenen_kisa: "Kaynaklarda yok: korpus 2026 öncesi/bağımsız teknik kitaplardan oluşur; güncel spor sonucu içermez."
  beklenen_kaynak: null
  kaynak_yer: null
  zorluk: kolay
  gerekce: "'Dünya Kupası' korpusta 0 eşleşme; güncel olay."
```

## 3. Sayılar

| Set | Cevaplanabilir | Cevapsiz | Toplam | Farklı eser (cev.) |
|---|---|---|---|---|
| `eval/sinav_seti.yaml` (ölçüm) | **50** | **25** | **75** | **32** |
| `eval/ayar_seti.yaml` (eşik ayarı) | **28** | **22** | **50** | **26** |
| `eval/questions.yaml` (eski, gerileme) | 30 | — | 30 | — |

Sınav seti zorluk dağılımı: cevaplanabilir 12 kolay / 28 orta / 10 zor; cevapsiz 14 kolay / 10 orta / 1 zor.
Sınav seti konu dağılımı (cevaplanabilir): kontrol 14, aerodinamik 6, performans 5, döner-kanat 5,
kestirim 4, iha 3, uçuş-dinamiği 2, optimizasyon 2, aeroelastisite 2, planlama 2, tasarım/robotik/kompozit/slam/güdüm 1'er.
Sınav seti OOD türleri (25): korpusta-olmayan-kitap 8, güncel-olay 6, spesifik-sayı 5, komşu-mühendislik 5, genel kültür 1.
Ayar seti OOD türleri (22): korpusta-olmayan-kitap 5, güncel-olay 5, spesifik-sayı 2, komşu-mühendislik 4, genel kültür 6.

### Sınav seti eser dağılımı (32 eser)

| Eser slug'ı | Soru | Eser slug'ı | Soru |
|---|---|---|---|
| `fundamentals-of-aerodynamics` | 2 | `flight-dynamics-principles` | 2 |
| `introduction-to-flight` | 2 | `aircraft-performance-and-design` | 2 |
| `synthesis-of-subsonic-airplane-design` | 2 | `flight-vehicle-aerodynamics` | 2 |
| `modern-control-engineering` | 2 | `feedback-systems-an-introduction-for-scientists-and-engineer` | 2 |
| `linear-system-theory-rugh` | 2 | `optimal-control-linear-quadratic-methods` | 2 |
| `optimal-estimation-frank-lewis` | 2 | `convex-optimization` | 2 |
| `robust-adaptive-control` | 2 | `applied-nonlinear-control` | 2 |
| `introduction-to-uav-systems` | 2 | `helicopter-flight-dynamics` | 2 |
| `aeroelasticity` | 2 | `planning-algorithms` | 2 |
| `stepniewski-rotary-wing-aerodynamics-vol1-1979` | 1 | `keys-stepniewski-rotary-wing-aerodynamics-vol2-1979` | 1 |
| `aerodynamics-for-naval-aviators` | 1 | `understanding-flight` | 1 |
| `principles-of-robot-motion` | 1 | `fiber-reinforced-composites-mallick` | 1 |
| `countering-unmanned-aircraft-systems` | 1 | `arxiv-2206-05596-neural-network-flight-control-systems` | 1 |
| `arxiv-1606-05830-slam-survey-robust-perception` | 1 | `arxiv-1910-03558-kalman-filter-derivation-tutorial` | 1 |
| `nasa-tp-navigation-filter-best-practices-2025` | 1 | `nasa-l1-adaptive-rohrs-counterexample-flight-2010` | 1 |
| `nasa-proportional-navigation-guidance-systems-1952` | 1 | `nasa-ingenuity-inflight-system-identification-2025` | 1 |

Ayar seti 26 eser: yukarıdakilerin bir kısmı + `arxiv-2005-09858-quadrotor-control-survey`,
`arxiv-2011-11104-mpc-micro-aerial-vehicles-survey`, `nasa-daidalus-detect-and-avoid-uas-2015`,
`nasa-lpv-gain-scheduling-control-2002`, `nasa-tm-2007-autonomous-soaring-uav-guidance-control`,
`nasa-tm-2015-ins-gps-integration-tutorial`, `nasa-tm-2021-learn-to-fly-adaptive-flight-control`,
`nasa-tp-sr71-stability-control-estimation-2002`.

## 4. Nasıl üretildi?

1. **Kalıcı eser seçimi.** `D:\kovan\spaces\aero-control\cleaned\<slug>\<slug>.md` listesinden
   plan.md tablosundaki **16 yeniden adlandırılacak** slug (`adaptive-control`,
   `aircraft-flight-dynamics-and-control`, `airplane-performance-stability-and-control`,
   `atmospheric-and-space-flight-dynamics`, `automatic-flight-control`, `flight-dynamics`,
   `kalman-filter-for-beginners`, `linear-system-theory-and-design`, `low-speed-aerodynamics`,
   `mechanics-of-flight`, `missile-guidance-and-control-systems`, `nonlinear-systems`,
   `robotics-modelling-planning-and-control`, `robust-and-optimal-control`,
   `tactical-and-strategic-missile-guidance`, `dynamics-of-atmospheric-flight`) ve **6 ayrılacak**
   eser (`fundamentals-of-flight`, `optimal-state-estimation`, `aircraft-design-a-conceptual-approach`,
   `computer-controlled-systems`, `kalman-filtering-theory-and-practice`, `probabilistic-robotics`)
   dışlandı; kalan **68 kalıcı eser** arasından seçildi. Böylece Dalga 2'de slug'lar değişse de
   sınav setinin beklenen kaynakları kaymaz. Dalga 2'de girecek 55 yeni eser (bazıları kişisel/belirsiz
   koşullu, cevap üretiminde kullanılmayacak) **beklenen kaynak yapılmadı**.
2. **Sayfa kanıtı.** Her cevaplanabilir soru için cleaned md içinde ilgili ifade `<!-- s.N -->` sayfa
   işaretleriyle arandı, sayfa numarası ve alıntı `gerekce` alanına yazıldı. Dalga 1 doğrulaması:
   sınav setinde 50/50, ayar setinde 28/28 kaydın `kaynak_yer` sayfası md'de mevcut (eksik 0).
3. **Kısa cevap.** `beklenen_kisa` sayfadaki ifadeden insan tarafından özetlendi (formül/sayı korunarak).
4. **Cevapsız (OOD) sorular.** Konuya yakın ama korpusta cevabı olmayan sorular: (a) korpusta tam metni
   olmayan ders kitaplarının belirli alıştırmaları (Stevens & Lewis, Nelson, Roskam, Zarchan,
   Kochenderfer & Wheeler, Titterton & Weston, Beard & McLain, Groves, Sutton & Barto, Luenberger & Ye,
   Kayton & Fried, Fossen, Leishman), (b) 2026 güncel olayları (FIFA, Nobel, Tour de France, Artemis II,
   A320neo siparişi, KAAN ilk uçuş), (c) korpustaki kitaplarda geçmeyen spesifik sayılar (F-35A MTOW,
   A380 kanat açıklığı, 747-8 uzunluğu, Trent XWB itkisi, E195-E2, Rafale), (d) komşu mühendislik
   (gemi pervanesi kavitasyonu, Francis türbini, pantograf-katener, Shockley-Queisser, Li-iyon -20 °C,
   dizel BMEP, PWR verimi, yüksek fırın, gemi dizel SFOC), (e) birkaç kolay genel kültür sorusu.
   Anahtar terimlerin korpustaki yokluğu/frekansı Dalga 1'de tarandı (ör. `Dünya Kupası` 0, `fotovoltaik` 0,
   `pantograf` 0, `hidroelektrik` 0, `cavitation` kalıcı korpusta 0). Bilinen eski OOD_LIST soruları
   (mercimek çorbası, ofsayt, denizaltı pervanesi) **aynen tekrarlanmadı**.
5. **Ayrım.** Ayar ve sınav setleri arasında ortak soru metni, ortak id ve ortak (eser, sayfa) çifti
   yoktur; `tests/test_sinav.py` bunu her koşuda doğrular.

## 5. Kalite kontrolleri

- `tests/test_sinav.py::SoruSetleriTestleri`: sayılar (28+22 / 50+25), şema alanları, zorluk değerleri,
  kalıcı slug'lar (yeniden adlandırılacak/ayrılacak slug yok), ayar ↔ sınav örtüşmemesi
  (soru, id, eser+sayfa).
- Dalga 1'de ayrıca (test dışı, korpusa karşı): tüm slug'lar cleaned klasörlerinde mevcut; her
  cevaplanabilir kaydın ilk `s.N` sayfası md'de var; eser sayıları ≥20 (sınav 32, ayar 26).
- Setler **tamdır** (taslak değildir): Dalga 3'te eksik tamamlama gerekmez.

## 6. Dalga 2 ve Dalga 3

- **Dalga 2 (yapıldı):** eserler taşındı (16 ad + 6 ayrılan) ve 55 yeni eser eklendi; bu setlerdeki
  slug'lar kalıcı olduğu için beklenen kaynaklar değişmedi. Dalga 3 başında doğrulandı: iki setteki
  **58 cevaplanabilir kaydın tüm beklenen kaynakları** 139 eserlik korpusta mevcut ve
  `kimlikler.json`'da `kullanim = mevcut` (kişisel/belirsiz değil; 22 açık eserin grafı olmasa da
  vektör+kelime indeksindeler). Yeni eserlerin kendisi beklenen kaynak değildir.
- **Dalga 3 (yapıldı — 2026-12-23 akşam):** `scripts/sinav_eval.py --questions eval/sinav_seti.yaml
  --out outputs/testler/sinav_eval_2026-12-23.json --md ...md` gerçek LLM + hakem ile koşuldu
  (18 dk 54 sn; eşik 0,33). Nihai sonuç aşağıda; ayrıntı `docs/olcum.md` §5.

## 7. Dalga 3 koşu sonucu (2026-12-23, nihai koşu 19:25–19:44)

| Puan | Sonuç |
|---|---|
| Doğru kaynak (50 cevaplanabilir) | **45/50 = 0,90** (ilk sırada 38/50; beklenen sayfa ±1 38/50) — ✗: s003, s014, s031, s035, s047 |
| Sadakat (hakem 0-5 → 0-1; 50/50 değerlendirildi) | **0,856** (0-5 ort. 4,28; 3/5 ×1, 4/5 ×34, 5/5 ×15; sadakatsiz (<0,6) 0) |
| Doğru ret (25 cevapsız) | **25/25 = 1,00** (tüm kategorilerde tam: korpusta-olmayan-kitap 8/8, güncel-olay 6/6, spesifik-sayı 5/5, komşu-mühendislik 5/5, genel kültür 1/1) |
| HATA-LLM / uydurma / geçersiz atıf | **0/75 · 0 · 0** |

Motor dağılımı: cevaplanabilir `KOVAN-native` 43 (1. tur) + 7 (2. tur); cevapsız `KOVAN-ret` 25
(2'si 1. turda LLM ret, 23'ü 2. tur sonu eşik altı). Zorluk: kolay 11/12, orta 24/28, zor 10/10
(doğru kaynak); sadakat 0,867 / 0,871 / 0,800. Ham cevaplar + kaynaklar + puanlar:
`outputs/testler/sinav_eval_2026-12-23.json` (916 KB) ve `.md` (357 KB). Hakem: aynı harness modeli
üzerinde **ayrı oturum + hakem istemi**; bağlam K chunk metinleri + G-kart: graf bilgi kartları.
Uzman kontrolü dosyası: `outputs/testler/uzman_kontrolu_20.md` (15 cevaplanabilir + 5 cevapsız,
farklı eserlerden; **insan tarafından doldurulacak açık iş**). Ayar seti kalibrasyonu denemesi
örtüştüğü için eşik **0,33** korundu (`docs/olcum.md` §4).

## 8. Dalga 4 koşu sonucu (2026-12-24, OCR4 verisiyle)

D1 4 açık bozuk-OCR kitabını yeniden OCR ettikten sonra (`_all` 86.835 → **87.241**) sınav seti aynı
yöntemle yenilendi (`sinav_eval.py --questions eval/sinav_seti.yaml --out outputs/testler/sinav_eval_2026-12-24.json --md ...md`;
13:57:45–14:26:50 = **29 dk 05 sn**; eşik 0,33; önbellek soğuk; `--model harness-varsayilan-model`):

| Puan | Dalga 4 (2026-12-24) | Dalga 3 (2026-12-23) |
|---|---|---|
| Doğru kaynak (50) | **44/50 = 0,88** (ilk sırada 36; sayfa ±1 37; ✗: s003, s009, s014, s031, s035, s047) | 45/50 = 0,90 |
| Sadakat (0-1 ort.; 0-5 ort.) | **0,8306** (4,153; 49/50 değerlendirildi; 3×3, 3,5×1, 4×34, 5×11) | 0,856 (4,28; 50/50) |
| Doğru ret (25) | **25/25 = 1,00** | 25/25 |
| `HATA-LLM` / uydurma / geçersiz atıf | **0/75** / 0 / 0 | 0/75 / 0 / 0 |
| Motor | `KOVAN-native` 49 (42 1. tur + 7 2. tur) + `KOVAN-ret` 26 (1 cevaplanabilir: s046; 25 cevapsız) | native 50 + ret 25 |

- **Değişen:** s009 ✓→✗ (2. turda `fundamentals-of-aerodynamics s.748, s.801` + `aircraft-performance-and-design s.82`; içerik doğru, beklenen kitap yok); s046 cevaplanabilir soruda **yanlış ret** — tam cevap üretildi ama metnin 454. karakterindeki "kaynaklarda yok" ifadesi `hybrid_ask.ret_mi`'nin 500-kar penceresine takıldı (`KOVAN-ret`); kaynak doğru listelendi, sadakat değerlendirilmedi. 15 satırda hakem puanı ±1 oynadı.
- **Ham dosyalar:** `outputs/testler/sinav_eval_2026-12-24.json` (910.869 B) · `.md` (338.261 B) · uzman dosyası tazelendi (`uzman_kontrolu_20.md`). Dalga 3 dosyaları (`sinav_eval_2026-12-23.*`) korunuyor. Ayrıntı: `docs/olcum.md` §11.

## 9. Dalga 5 koşu sonucu (2026-12-24 akşam, OCR5 + Q2 ret düzeltmesi)

Q3 (kalan 4 bozuk-OCR kitabı: maine-ident, barfoot, diebel, luukkonen → `_all` 87.953) ve Q2 denetim
düzeltmelerinden (`ret_mi` atıf+bağlam duyarlı) sonra sınav seti yenilendi
(`sinav_eval.py --questions eval/sinav_seti.yaml --out outputs/testler/sinav_eval_2026-12-24_ocr5.json --md ...md`;
17:40:54–18:19:53 = **38 dk 59 sn**; eşik 0,33; önbellek soğuk; `--model harness-varsayilan-model`):

| Puan | Dalga 5 (2026-12-24 akşam) | Dalga 4 | Dalga 3 |
|---|---|---|---|
| Doğru kaynak (50) | **44/50 = 0,88** (ilk sırada 36; sayfa ±1 37; ✗: s003, s009, s014, s031, s035, s047) | 44/50 | 45/50 |
| Sadakat (0-1 ort.; 0-5 ort.) | **0,858** (4,29; 50/50; 3,5×3, 4×31, 5×16) | 0,8306 (49/50) | 0,856 |
| Doğru ret (25) | **25/25 = 1,00** | 25/25 | 25/25 |
| `HATA-LLM` / uydurma / geçersiz atıf / uyarı | **0/75** / 0 / 0 / 0 | 0/75 / 0 / 0 / 0 | 0/75 / 0 / 0 / 0 |
| Motor (cevaplanabilir) | `KOVAN-native` 50 (43 1. tur + 7 2. tur) — ret 0 | native 49 + `KOVAN-ret` 1 (s046) | native 50 |
| Motor (cevapsız) | `KOVAN-ret` 25 (2 1. tur + 23 2. tur) | aynı | aynı |

- **Ret düzeltmesi çalıştı:** s046 `KOVAN-ret` → `KOVAN-native` (1. tur, ret=False, kaynak ✓, sadakat 4/5);
  cevaplanabilirde `KOVAN-ret` 0. **✗ listesi Dalga 4 ile aynı 6 soru.** Değişen 24 satır: s046 + 23
  satırda yalnız hakem puanı oynaması (doğru kaynak sonucu değişen soru yok).
- **Ham dosyalar:** `outputs/testler/sinav_eval_2026-12-24_ocr5.json` (903.607 B) · `.md` (336.700 B) ·
  `uzman_kontrolu_20.md` tazelendi. Ayrıntı: `docs/olcum.md` §12.

## 10. Dalga 6 koşu sonucu (2026-12-25, D2: 20 açık eserin grafı + kart tazeleme sonrası)

D2 (`docs/graf20_acik_2026-12-25.md`) ile 20 açık eserin grafı tamamlanıp (`extract_state` 17.457 = tüm chunk'lar;
temiz graf **162.111 / 123.583**; kart **158.065**; `_all` / lexical / cleaned değişmedi: 87.953) sınav seti aynı
yöntemle yenilendi (`sinav_eval.py --questions eval/sinav_seti.yaml --out outputs/testler/sinav_eval_2026-12-25_graf20.json --md ...md`;
16:05:09–16:49:50 = **44 dk 41 sn**; eşik 0,33; önbellek soğuk; `--model harness-varsayilan-model`):

| Puan | Dalga 6 (2026-12-25) | Dalga 5 (2026-12-24 akşam) | Dalga 4 | Dalga 3 |
|---|---|---|---|---|
| Doğru kaynak (50) | **43/50 = 0,86** (ilk sırada 36; sayfa ±1 36; ✗: s001, s003, s004, s014, s031, s035, s047) | 44/50 = 0,88 (36; 37; ✗: s003, s009, s014, s031, s035, s047) | 44/50 | 45/50 |
| Sadakat (0-1 ort.; 0-5 ort.) | **0,854** (4,27; 50/50 cevaplanabilir; 3,5×1, 4×35, 5×14; JSON özet 0,8569 — 51 değerlendirme, o006 5/5) | 0,858 (4,29; 50/50) | 0,8306 (49/50) | 0,856 |
| Doğru ret (25) | **24/25 = 0,96** (uydurma 1: o006 — cevap "kaynaklarda yok" diyor, hakem 5/5; `ret_mi` "karşılığı yok" kalıbını kaçırdı, motor `KOVAN-native`) | 25/25 = 1,00 | 25/25 | 25/25 |
| `HATA-LLM` / uydurma / geçersiz atıf / uyarı | **0/75** / 1 / 0 / 0 | 0/75 / 0 / 0 / 0 | 0/75 / 0 / 0 / 0 | 0/75 / 0 / 0 / 0 |
| Motor (cevaplanabilir) | `KOVAN-native` 50 (43 1. tur + 7 2. tur) — ret 0 | native 50 — ret 0 | native 49 + `KOVAN-ret` 1 (s046) | native 50 |
| Motor (cevapsız) | `KOVAN-ret` 24 (2 1. tur + 22 2. tur) + `KOVAN-native` 1 (o006, 2. tur) | `KOVAN-ret` 25 (2 1. tur + 23 2. tur) | aynı | aynı |

- **Değişen:** doğru kaynak 3 soru — s001 ✓→✗, s004 ✓→✗ (2. turda D2'nin yeni açık eserleri naval aviators / talay /
  faa-phak / marchman üst sıraya çıktı), s009 ✗→✓ (`flight-vehicle-aerodynamics` s.199 ilk sırada). o006 `KOVAN-ret`→
  `KOVAN-native` (otomatik "uydurma"; hakem 5/5 — cevap "karşılığı yok / doğrulanamadı" diyor). 24 satırda hakem
  sadakati oynadı (23 cevaplanabilir + o006); kaynak listesi 14 satırda değişti (hepsi 2. tur). 1. tur kaynakları,
  tur dağılımı (45 + 30) ve cevaplanabilir ret 0 korundu. Ayrıntı: `docs/olcum.md` §13.
- **Ham dosyalar:** `outputs/testler/sinav_eval_2026-12-25_graf20.json` (908.781 B) · `.md` (343.413 B) ·
  `uzman_kontrolu_20.md` tazelendi (aynı 20 soru; o006 notu düşüldü). Önceki dosyalar (`sinav_eval_2026-12-23.*`,
  `sinav_eval_2026-12-24.*`, `sinav_eval_2026-12-24_ocr5.*`) korunuyor.

## 11. Dalga 7 koşu sonucu (2026-12-25 akşam, `ret_mi` ondalık-nokta düzeltmesi sonrası)

`hybrid_ask.ret_mi` düzeltmesi (`ac59048`: 3 kalıpta `[^.]` → `(?:[^.]|\.(?=\d))`; "12.5" cümle sonu sayılmaz; Dalga 6'nın
o006 bulgusu) sonrası veri değişmeden (D2 sonrası: `_all` 87.953; temiz graf 162.111 / 123.583; kart 158.065) sınav seti
aynı yöntemle yenilendi (`sinav_eval.py --questions eval/sinav_seti.yaml --out outputs/testler/sinav_eval_2026-12-25_graf20_d7.json --md ...md`;
17:40:10–18:26:54 = **46 dk 44 sn**; eşik 0,33; önbellek soğuk; `--model harness-varsayilan-model`):

| Puan | Dalga 7 (2026-12-25 akşam) | Dalga 6 (2026-12-25) | Dalga 5 (2026-12-24 akşam) |
|---|---|---|---|
| Doğru kaynak (50) | **44/50 = 0,88** (ilk sırada 36; sayfa ±1 36; ✗: s003, s005, s014, s031, s035, s047) | 43/50 = 0,86 (✗: s001, s003, s004, s014, s031, s035, s047) | 44/50 = 0,88 |
| Sadakat (0-1 ort.; 0-5 ort.) | **0,83** (4,15; 50/50 cevaplanabilir; 3×2, 3,5×1, 4×37, 5×10; JSON özet 0,8275 — 51 değerlendirme, o009 3,5/5) | 0,854 (4,27; 50/50; JSON özet 0,8569) | 0,858 (4,29; 50/50) |
| Doğru ret (25) | **24/25 = 0,96** (uydurma 1: **o009** — cevap "kaynaklarda yok" diyor, hakem 3,5/5; 2. tur rr 0,107→0,371 ≥ 0,33; `ret_mi` 240-kar penceresi dışındaki "kaynaklarda yok"/"bilgi içermiyor"u ret saymıyor) | 24/25 = 0,96 (uydurma 1: o006) | 25/25 = 1,00 |
| `HATA-LLM` / uydurma / geçersiz atıf / uyarı | **0/75** / 1 / 0 / 0 | 0/75 / 1 / 0 / 0 | 0/75 / 0 / 0 / 0 |
| Motor (cevaplanabilir) | `KOVAN-native` 50 (43 1. tur + 7 2. tur) — ret 0 | aynı | aynı |
| Motor (cevapsız) | `KOVAN-ret` 24 (2 1. tur + 22 2. tur) + `KOVAN-native` 1 (o009, 2. tur) | `KOVAN-ret` 24 + `KOVAN-native` 1 (o006, 2. tur) | `KOVAN-ret` 25 (2 + 23) |

- **o006 teyidi:** Dalga 6'da otomatik "uydurma" sayılan Titterton–Weston 12.5 sorusu artık **`KOVAN-ret`** (2. tur, doğru
  ret ✓); yeni `ret_mi` Dalga 6 sınav JSON'unun 75 metninde yalnız o006'yı flipliyor.
- **Değişen (Dalga 6 → Dalga 7):** doğru kaynak 3 soru — s001 ✗→✓, s004 ✗→✓, s005 ✓→✗ (net 43→44);
  o006 `KOVAN-native`→`KOVAN-ret` (ret_mi düzeltmesi ✓); o009 `KOVAN-ret`→`KOVAN-native` (2. tur rr oynaklığı;
  otomatik uydurma). 22 satırda hakem sadakati oynadı (20 cevaplanabilir + o006 + o009); kaynak listesi 16 satırda
  değişti (hepsi 2. tur; 15'inde kitap kümesi), cevap metni 68 satırda. 1. tur satırlarında (45) rr/kaynak aynı.
  Ayrıntı: `docs/olcum.md` §14.
- **Ham dosyalar:** `outputs/testler/sinav_eval_2026-12-25_graf20_d7.json` (939.724 B) · `.md` (354.836 B) ·
  `uzman_kontrolu_20.md` tazelendi (aynı 20 soru; o009 uydurma satırı dosyada; o006 notu). Önceki dosyalar
  (`sinav_eval_2026-12-23.*`, `2026-12-24.*`, `2026-12-24_ocr5.*`, `2026-12-25_graf20.*`) korunuyor.

## 12. Dalga 8 koşu sonucu (2026-12-26, `ret_mi` D8 kapsam-dışı ret kuralı + denetçi istemi ikinci hakem geçişi)

`hybrid_ask.ret_mi` D8 düzeltmesi (`51aec3d`: kapsam-dışı ret girişi için iki kalıp — `bilgi uzay\w* … disinda(dir)`,
`korpus\w* … disinda(dir)`; `_RET_KARSITLIK_RE`'ye "ancak/ama/fakat/bununla birlikte/yine de … karşılıyor/cevaplıyor/
yanıtlıyor/açıklıyor" karşıtlığı; s043 korunur; 123 test OK) sonrası veri değişmeden (D2 sonrası: `_all` 87.953; temiz graf
162.111 / 123.583; kart 158.065) sınav seti aynı yöntemle yenilendi (`sinav_eval.py --questions eval/sinav_seti.yaml --out
outputs/testler/sinav_eval_2026-12-26_d8.json --md ...md`; 09:24:15–10:02:04 = **37 dk 49 sn**; eşik 0,33; önbellek soğuk;
`--model harness-varsayilan-model`):

| Puan | Dalga 8 (2026-12-26) | Dalga 7 (2026-12-25 akşam) | Dalga 6 (2026-12-25) |
|---|---|---|---|
| Doğru kaynak (50) | **44/50 = 0,88** (ilk sırada 36; sayfa ±1 37; ✗: s003, s005, s014, s031, s035, s047) | 44/50 = 0,88 (36; 36; ✗ aynı 6) | 43/50 = 0,86 |
| Sadakat (0-1 ort.; 0-5 ort.) | **0,848** (4,24; 50/50 cevaplanabilir; 3×1, 3,5×2, 4×33, 5×14; JSON özet 0,851 — 51 değerlendirme, o015 5/5) | 0,83 (4,15; 50/50; özet 0,8275) | 0,854 (4,27; 50/50; özet 0,8569) |
| Doğru ret (25) | **24/25 = 0,96** (uydurma 1: **o015** — cevap G-karttaki A380-100 262 ft'den ≈79,9 m türetiyor; hakem 5/5; **o009 artık `KOVAN-ret` ✓**) | 24/25 = 0,96 (uydurma 1: o009) | 24/25 = 0,96 (uydurma 1: o006) |
| `HATA-LLM` / uydurma / geçersiz atıf / uyarı | **0/75** / 1 / 0 / 0 | 0/75 / 1 / 0 / 0 | 0/75 / 1 / 0 / 0 |
| Motor (cevaplanabilir) | `KOVAN-native` 50 (43 1. tur + 7 2. tur) — ret 0 | aynı | aynı |
| Motor (cevapsız) | `KOVAN-ret` 24 (2 1. tur + 22 2. tur) + `KOVAN-native` 1 (o015, 2. tur) | `KOVAN-ret` 24 + `KOVAN-native` 1 (o009, 2. tur) | `KOVAN-ret` 24 + `KOVAN-native` 1 (o006, 2. tur) |

- **o009 teyidi:** Dalga 7'de `KOVAN-native`/otomatik uydurma olan "2026 FIFA Dünya Kupası finali" sorusu Dalga 8'de
  **`KOVAN-ret`** (2. tur; rr 0,198 < 0,33 → eşik retti; doğru ret ✓). Yeni `ret_mi` kuralı Dalga 7 JSON'unun 75 metninde
  yalnız o009'u flipliyor (True); Dalga 8'de kayıtlı motorlarla 0 flip (o015 ret_mi False — metin ret değil, G-karttan
  türetilmiş yanıt).
- **o015 — yeni otomatik "uydurma" (G-karttan türetilmiş yanıt; hakem 5/5):** Dalga 7'de `KOVAN-ret` olan "Airbus
  A380-800'ün kanat açıklığı kaç metredir?" (spesifik-sayı) sorusu bu kez `KOVAN-native` (2. tur; rr 0,521 ≥ 0,33;
  kaynaklar synthesis-of-subsonic s.419, fiber-reinforced-composites-mallick s.26, sadraey s.774). Cevap G1 kartındaki
  "Airbus A380-100: 9100 ft² kanat alanı, 262 ft açıklık" verisinden 262 ft × 0,3048 ≈ **79,9 m** türetiyor ve "A380-100
  etiketi sorudaki A380-800 ile birebir örtüşmüyor" diye açıkça not ediyor; hakem **5/5** (tüm iddialar kaynakla uyumlu,
  tek küçük not: G8 etiket sırası). `ret_mi` False (metin ret cümlesiyle başlamıyor; gerçek bir yanıt) → `sinav_eval`
  kuralı gereği (`ret=False` cevapsız = uydurma) otomatik uydurma. İçerik olarak uydurma değil; **OOD beklentisi
  ("kaynaklarda yok") ile G-karttan türetilmiş yanıt arasındaki sınırdaki vaka**; 2. tur LLM davranışı Dalga 7'de ret,
  Dalga 8'de yanıt üretti (oynaklık).
- **Değişen (Dalga 7 → Dalga 8):** doğru kaynak sonucu değişen soru yok (✗ 6 aynı); ilk sırada: s001 T→F, s009 F→T
  (net 36); sayfa ±1: s004 F→T (36→37). Motor/ret: o009 `KOVAN-native`→`KOVAN-ret` ✓, o015 `KOVAN-ret`→`KOVAN-native`
  (otomatik uydurma). 19 satırda hakem sadakati oynadı (17 cevaplanabilir + o009 + o015: s005 3→4, s011 4→3,5,
  s012 4→5, s013 5→4, s017 4→5, s018 5→4, s020 3→4, s023 5→4, s032 4→5, s033 5→4, s035 4→5, s037 4→3,
  s041 4→5, s042 4→5, s043 4→5, s046 3,5→5, s048 4→3,5). Kaynak listesi 13 satırda değişti (hepsi 2. tur;
  12'sinde kitap kümesi): s001, s004, s009, s021, s023, s035, o001, o004, o008, o009, o010, o014, o015. 1. tur
  satırları (45) rr/kaynak birebir aynı; 2. turun 30 satırının 24'ünde rr değişti; cevap metni 68 satırda değişti.
  Ayrıntı: `docs/olcum.md` §15.
- **Denetçi istemi ikinci hakem geçişi (B3):** Dalga 8'in puanlanmış 51 cevabı (`puan.sadakat_puan is not None`: 50
  cevaplanabilir + o015) `hakem_puanla.py --istem denetci` ile yeniden puanlandı (51/51, hata 0). Standart 0,851
  (4,255) → denetçi 0,845 (4,226); 16/51 satırda fark (7 yukarı, 9 aşağı), sadakatsiz (<0,6) her iki istemde 0.
  Bu bağımsız bir model değil: aynı modelin (Deepseek V4.1 Flash) ayrı oturumu + daha sıkı "denetçi" istemi; dış
  OpenAI-uyumlu uç `KOVAN_HAKEM_URL` / `KOVAN_HAKEM_API_KEY` / `KOVAN_HAKEM_MODEL` ile verilince aynı komut `--model` ile
  kullanılır. Ayrıntı: `docs/olcum.md` §15.3.
- **Ham dosyalar:** `outputs/testler/sinav_eval_2026-12-26_d8.json` (909.701 B) · `.md` (345.932 B) ·
  `hakem_denetci_2026-12-26_d8.json` (115.398 B; girdi `_girdi_hakem_denetci_d8.json` 543.363 B) ·
  `uzman_kontrolu_20.md` tazelendi (aynı 20 soru; o009 doğru ret ✓, o009 notu). Önceki dosyalar
  (`sinav_eval_2026-12-23.*`, `2026-12-24.*`, `2026-12-24_ocr5.*`, `2026-12-25_graf20.*`, `..._d7.*`) korunuyor.


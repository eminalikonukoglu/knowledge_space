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

- **Dalga 2:** eserler taşınır/eklenir; bu setlerdeki slug'lar kalıcı olduğu için beklenen kaynaklar
  değişmez. Yeni eserlerin kendisi beklenen kaynak değildir. Veri yenileme sırasında mevcut eserlerin
  cleaned md sayfa yapısı korunursa `kaynak_yer` değerleri de değişmez (koordinatör isterse Dalga 3
  başında kısa bir doğrulama koşusu yapılabilir).
- **Dalga 3:** `scripts/sinav_eval.py --questions eval/sinav_seti.yaml --out outputs/testler/sinav_eval_<ts>.json`
  ile gerçek LLM + hakem; sonuçlar `docs/olcum.md` ve README'ye işlenir; ≥20 cevabın uzman (insan)
  kontrolü açık iş olarak kalır. Koşum komutları: `docs/olcum.md` §4.

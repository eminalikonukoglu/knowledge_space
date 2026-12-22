# Korpus Genişletme 3. Dalga — Açık Erişimli Kısa Eserler (İş Paketi C2)

**Tarih:** 2026-12-22 öğlen · **Petek:** `D:\kovan\spaces\aero-control`
**Kapsam:** aero-control alanına içerik katan, açık lisanslı (NASA NTRS kamu malı / izinli, arXiv)
**KISA** yeni PDF'ler: **14–18 eser**, toplam **≤ 500 sayfa** (ortalama ≤ 30 s/doküman, tek doküman ≤ 55 s),
metin katmanlı, 0-byte/HTML/DRM'siz. Önceki dalgalar: `docs/korpus_genisletme.md` (A3, 14 PDF) ve
`docs/korpus_genisletme_2.md` (B3, 12 PDF); oradaki elenen/verilmeyen adaylar bu turda **tekrar
denenmedi**; 3–4 eksik başlık (Johnson/Prouty, Kailath, Angelov) için talimat gereği **tekrar arama
yapılmadı**.
**Teslim edilen:** `D:\kovan\spaces\aero-control\inbox\` içinde **18 PDF** (42,60 MB = 42.603.311 bayt) —
**12 NASA NTRS** raporu/bildirisi + **6 arXiv** makalesi. Toplam **277 sayfa** (ort. **15,4 s**; en büyük
**37 s**, en küçük **6 s**). Tümü `%PDF-` imzalı, `pypdf` ile açıldı (şifreli değil), ilk sayfa + orta sayfa
metni çıkarıldı, sha256 tekilleştirmesi yapıldı (mevcut `sources/raw` PDF'leriyle çakışma 0, 2. dalga
staging'i (`%TEMP%\ivmex\b3\stage`) ile çakışma 0, kendi aralarında çakışma 0). `inbox\` yalnızca bu 18
PDF'i içeriyor. `sources\manifest.yaml`'a 18 yeni kayıt eklendi (toplam **45 kayıt**; eski 27 kayıt
birebir korundu; `yaml.safe_load` OK). **Ağır işlem (grinder/marker/LLM/embedding) yapılmadı.**

---

## 1. `inbox\`a eklenen PDF'ler — tam tablo (18 dosya)

`sha256 (ilk 12)` = dosyanın sha256 özetinin ilk 12 hex karakteri. `NTRS` = NASA Technical Reports
Server. Tüm dosyalar düz ASCII adlı, UTF-8 belge. İndirme URL'leri resmî uçlardan:
`https://ntrs.nasa.gov/api/citations/<id>/downloads/...` ve `https://arxiv.org/pdf/<id>`.

| # | Dosya adı | Başlık | Yazar / kurum | Yıl | Tür | Lisans / açık erişim kanıtı | Sayfa | sha256 (ilk 12) | Metin katmanı | Domain alaka notu | Güven |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `nasa-proportional-navigation-guidance-systems-1952.pdf` | Theoretical Investigation of the Performance of Proportional Navigation Guidance Systems: Effect of Method of Positioning the Radar Antenna on the Speed of Response | Abramovitz, M. (NACA Ames Aeronautical Laboratory) | 1952 | report / NACA RM A52E27 | NTRS **19630002663**; `GOV_PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/19630002663/downloads/19630002663.pdf` | 37 | `b2ac804d95ec` | evet (eski OCR) | **(a) Güdüm — oransal seyrüsefer (PN):** üç güdüm sistemi (anten konumlandırma yöntemleri), sistem transfer fonksiyonları, LOS dönüş hızına basamak cevabı, analog bilgisayarda geçici tepki analizi; PN güdümünün klasik temel metni. | 4 |
| 2 | `arxiv-2611-20266-3d-impact-angle-control-guidance-fov-constraint.pdf` | Three-Dimensional Impact Angle Control Guidance Law with Field-of-View Constraint | Menon, A. D.; Pal, S.; Hota, S. | 2026 | article / arXiv ön baskı (20 s) | arXiv **2611.20266**; arXiv lisansı **CC BY 4.0** (abs sayfası); `arxiv.org/pdf/2611.20266` | 20 | `d2edea4d0a90` | evet | **(a) Güdüm — çarpma açısı kontrollü güdüm yasası:** 3B geometride istenen çarpma açısı + arayıcı görüş alanı (FOV) kısıtı + ivme sürekliliği; iki fazlı güdüm yasası türetimi ve benzetim. | 3 |
| 3 | `arxiv-2607-12801-tracking-terminal-guidance-moving-targets-fixed-wing-uav.pdf` | Autonomous Tracking and Terminal Guidance of Moving Targets for Fixed-Wing UAVs | Liou, W.-H.; Cheng, T.-H. | 2026 | article / arXiv ön baskı (14 s) | arXiv **2607.12801**; arXiv lisansı `nonexclusive-distrib 1.0` (abs sayfası); `arxiv.org/pdf/2607.12801` | 14 | `98f9ace0b2b3` | evet | **(a) Güdüm — UAV terminal güdümü:** pan-tilt kameralı sabit kanatlı UAV için hedef tespitinden terminal güdüme birleşik kontrol çerçevesi; hareketli hedef takibi, güdüm yasası ve benzetim. | 3 |
| 4 | `nasa-argument-based-airworthiness-assurance-small-uas-2015.pdf` | Argument-Based Airworthiness Assurance of Small UAS | Denney, E.; Pai, G. (SGT / NASA Ames Research Center) | 2015 | report / konferans bildirisi | NTRS **20160011328**; `PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20160011328/downloads/20160011328.pdf` | 15 | `e50ffd448a4d` | evet | **(b)+(g) Hava elverişliliği / sertifikasyon:** küçük UAS için yapılı güvenlik argümanlarıyla hava elverişliliği güvencesi; COA/SAC/istisna yolları, güvenlik risk yönetimi (SRM), sertifikasyon gerekçeleri. | 4 |
| 5 | `nasa-flight-test-approach-adaptive-control-research-2011.pdf` | Flight Test Approach to Adaptive Control Research | Pavlock, K. M.; Less, J. L.; Larson, D. N. (NASA Dryden Flight Research Center) | 2011 | report / konferans bildirisi | NTRS **20110024034**; `GOV_PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20110024034/downloads/20110024034.pdf` | 15 | `eba02546cc5f` | evet | **(b) Uçuş testi / V&V:** F-18 testbed üzerinde adaptif kontrol araştırmasının uçuş testi yaklaşımı; test mühendisliği, güvenlik/temkinlilik (envelope expansion), doğrulama ve değerlendirme süreci. | 4 |
| 6 | `nasa-gps-pitot-static-calibration-output-error-2011.pdf` | Flight Test Results of a GPS-Based Pitot-Static Calibration Method Using Output-Error Optimization for a Light Twin-Engine Airplane | Martos, B.; Kiszely, P.; Foster, J. V. (Univ. of Tennessee Space Institute; NASA) | 2011 | report / AIAA 2011 bildirisi | NTRS **20110015011**; `PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20110015011/downloads/20110015011.pdf` | 15 | `9ab7ebafb79d` | evet | **(c) Sensörler — pitot/statik hava verisi:** GPS yer hızı + statik/toplam basınç ölçümleriyle output-error optimizasyonu kullanan uçuş-içi pitot-statik kalibrasyonu; basınç hatası modelleri, güven bantları, uçuş testi sonuçları. | 4 |
| 7 | `nasa-aoa-aos-calibration-output-error-2013.pdf` | Flight Test Results of an Angle of Attack and Angle of Sideslip Calibration Method Using Output-Error Optimization | Siu, M.-M.; Martos, B.; Foster, J. V. (Univ. of Tennessee Space Institute; NASA) | 2013 | report / AIAA 2013 bildirisi | NTRS **20140002449**; `PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20140002449/downloads/20140002449.pdf` | 15 | `12aaa9016a69` | evet | **(c) Sensörler — hücum açısı (AOA) / yan kayma açısı (AOS):** GPS tabanlı uçuş testi verisiyle output-error optimizasyonu; akış açısı kalibrasyon fonksiyonları, hata modelleri ve güven aralıkları. | 4 |
| 8 | `arxiv-1802-04388-statistical-sensor-fusion-9dof-mems-imu-indoor-navigation.pdf` | Statistical Sensor Fusion of a 9-DoF MEMS IMU for Indoor Navigation | Chow, J. C. K. (Xsens Technologies) | 2018 | article / ISPRS Archives 2017 (arXiv 2018) | arXiv **1802.04388**; arXiv lisansı **CC BY 4.0** (abs sayfası); `arxiv.org/pdf/1802.04388` | 6 | `ae0445616dcf` | evet | **(c) Sensörler — MEMS IMU:** 9-DoF MEMS IMU (ivmeölçer + jiroskop + manyetometre) istatistiksel sensör füzyonu; manyetik bozulmalara dayanıklı 3B tutum kestirimi, kapalı-çevrim EKF yaklaşımı. | 4 |
| 9 | `arxiv-2310-10597-revisiting-multignss-navigation-uavs-equivariant-filtering.pdf` | Revisiting multi-GNSS Navigation for UAVs -- An Equivariant Filtering Approach | Scheiber, M.; Fornasier, A.; Brommer, C.; Weiss, S. | 2023 | article / IEEE ICAR 2023 ön baskısı | arXiv **2310.10597**; arXiv lisansı `nonexclusive-distrib 1.0` (abs sayfası); `arxiv.org/pdf/2310.10597` | 8 | `6d5fa54eec84` | evet | **(c) Sensörler — GNSS alıcıları / çoklu-GNSS:** UAV için çoklu-GNSS seyrüseferi ve eşdeğerlik (equivariant) filtreleme; MEKF ile karşılaştırma, IMU/GNSS füzyonu, saha deneyleri. | 4 |
| 10 | `nasa-gain-scheduling-orion-launch-abort-2011.pdf` | Gain Scheduling for the Orion Launch Abort Vehicle Controller | McNamara, S. J.; Restrepo, C. I.; Madsen, J. M.; Medina, E. A.; Proud, R. W.; Whitley, R. J. (NASA Johnson Space Center) | 2011 | report / konferans bildirisi | NTRS **20110013502**; `GOV_PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20110013502/downloads/20110013502.pdf` | 18 | `b40aa674e02c` | evet | **(d) Kontrol — kazanç çizelgeleme (gain scheduling) uygulaması:** Orion fırlatma iptal aracı (LAV) kontrolörü için kazanç tasarımı ve çizelgeleme; farklı araç konfigürasyonları ve geniş uçuş zarfı boyunca kazanç geçişleri. | 4 |
| 11 | `arxiv-2408-05022-robust-backstepping-control-quadrotor-colored-noises.pdf` | Robust Backstepping Control of a Quadrotor Unmanned Aerial Vehicle Under Colored Noises | Karahan, M. | 2024 | article / Computers, Materials & Continua 82(1), 2025 (arXiv v1 2024) | arXiv **2408.05022**; arXiv lisansı **CC BY 4.0** (abs sayfası); `arxiv.org/pdf/2408.05022` | 22 | `91b1c1911a41` | evet | **(d) Kontrol — backstepping uygulaması:** renkli gürültü (colored noise) altında quadrotor UAV için dayanıklı geri adımlama kontrolörü; konum/tutum döngüleri, Lyapunov kararlılık analizi, benzetim karşılaştırmaları. | 4 |
| 12 | `arxiv-2501-15768-error-state-lqr-quadrotor-trajectory-tracking.pdf` | Error-State LQR Formulation for Quadrotor UAV Trajectory Tracking | Reich, M. I. (Carnegie Mellon Univ.) | 2025 | article / arXiv (v1 2025, v3 2026) | arXiv **2501.15768**; arXiv lisansı **CC0 1.0** (abs sayfası); `arxiv.org/pdf/2501.15768` | 7 | `4ce7b6aaef34` | evet | **(d) Kontrol — LQR uygulaması:** quadrotor UAV yörünge takibi için hata-durumu (error-state) LQR formülasyonu; eksponansiyel koordinatlar, geometrik hata dinamiği, kazanç tasarımı. | 3 |
| 13 | `nasa-aeroelastic-mav-flight-control-2002.pdf` | Simulation and Flight Control of an Aeroelastic Fixed Wing Micro Aerial Vehicle | Waszak, M. R.; Davidson, J. B.; Ifju, P. G. (NASA Langley; Univ. of Florida) | 2002 | report / AIAA 2002-4875 bildirisi | NTRS **20030005489**; `PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20030005489/downloads/20030005489.pdf` | 12 | `2fc01b3c7949` | evet | **(e) Aerodinamik — aeroelastisite + uçuş kontrolü:** aeroelastik membran kanatlı sabit kanatlı MAV; yapısal/aeroelastik model, benzetim ve uçuş kontrolörü tasarımı; esnek kanat dinamiğinin kontrol üzerindeki etkisi. | 4 |
| 14 | `nasa-forced-oscillation-wind-tunnel-testing-faser-2012.pdf` | Forced Oscillation Wind Tunnel Testing for FASER Flight Research Aircraft | Hoe, G.; Owens, D. B.; Denham, C. (Boeing; NASA Langley; MIT) | 2012 | report / AIAA 2012 bildirisi | NTRS **20120014506**; `PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20120014506/downloads/20120014506.pdf` | 12 | `fc4f300af735` | evet | **(e) Aerodinamik — rüzgâr tüneli:** FASER araştırma uçağı için zorlanmış salınım (forced oscillation) rüzgâr tüneli testi; yüksek hücum açısı/hızda kararsız aerodinamik türevlerin (stall/post-stall) çıkarılması ve 6-DOF modele eklenmesi. | 4 |
| 15 | `nasa-playbook-uas-ux-goal-oriented-planning-2018.pdf` | Playbook for UAS: UX of Goal-Oriented Planning & Execution | Gale, J.; Karasinski, J.; Hillenius, S. (SJSU Research Foundation; NASA Ames) | 2018 | report / konferans bildirisi | NTRS **20180004773**; `PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20180004773/downloads/20180004773.pdf` | 13 | `776dda300420` | evet | **(f) İnsan faktörleri / operatör arayüzü:** afet yardımı ve UAS sürüsü görevleri için hedef-odaklı planlama ve yürütme arayüzü (Playbook) kullanılabilirlik değerlendirmesi; operatörün görev delegasyonu, UI/UX tasarımı. | 3 |
| 16 | `nasa-utm-tcl4-strategic-deconfliction-performance-2020.pdf` | Strategic Deconfliction Performance: Results and Analysis from the NASA UTM Technical Capability Level 4 Demonstration | Rios, J. L.; Homola, J.; Craven, N.; Verma, P.; Baskaran, V. (NASA Ames; Millennium Eng.; USRA; SGT) | 2020 | report / NASA/TM-20205006337 | NTRS **20205006337**; `PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20205006337/downloads/...pdf` | 26 | `cdf92fddafdd` | evet | **(g) Hava trafiği / UTM:** UTM Teknik Yetenek Seviyesi 4 (TCL4) gösteriminde stratejik çakışma giderme (strategic deconfliction) performansı; çoklu operasyon verileri, ölçümler ve analiz sonuçları. | 4 |
| 17 | `nasa-noise-prediction-maneuvering-rotorcraft-2000.pdf` | Noise Prediction for Maneuvering Rotorcraft | Brentner, K. S.; Jones, H. E. (NASA Langley; US Army AFDD) | 2000 | report / AIAA 2000-2031 preprint | NTRS **20000075259**; `PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20000075259/downloads/20000075259.pdf` | 14 | `c9f61120c998` | evet | **(h) Rotorcraft — gürültü/aerodinamik:** manevra yapan rotorcraft için ilk-ilkelerden gürültü kestirimi; CAMRAD 2 ile aeromekanik analiz, akustik formülasyon (Brentner), manevra uçuş koşullarında rotor gürültüsü. | 4 |
| 18 | `nasa-spectral-lyapunov-function-ltv-2010.pdf` | A Spectral Lyapunov Function for Exponentially Stable LTV Systems | Zhu, J. J.; Liu, Y.; Hang, R. | 2010 | report / konferans bildirisi | NTRS **20100023312**; `PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20100023312/downloads/20100023312.pdf` | 8 | `47a3de2519b1` | evet | **(i) Matematik aracı — Lyapunov:** doğrusal zamanla değişen (LTV) sistemler için spektral Lyapunov fonksiyonu; PD-spektrum ve PD-özvektörlerle Lyapunov denkleminin çözümü; Lyapunov'un birinci ve ikinci yöntemleri arasında köprü. | 4 |

**Yıl/lisans notları:** #2 (Kasım 2026) ve #3 (Temmuz 2026) çok yeni arXiv ön baskılarıdır (hakem
süreci belirsiz; güven 3). #8 arXiv'e 2018'de kondu, dergi sürümü ISPRS Archives 2017'dir. #11 arXiv
v1 2024, dergi sürümü *Computers, Materials & Continua* 82(1):777–798 (2025), CC BY 4.0. #12 arXiv v1
2025 (Ocak), bu sürüm v3 2026; arXiv lisansı **CC0 1.0** (kamu malına adanma). #1 NACA RM A52E27
(1952) eski OCR'dır; belgede tarihî "CONFIDENTIAL/SECURITY INFORMATION" damgaları görünür, NTRS
kaydı `GOV_PUBLIC_USE_PERMITTED` (günümüzde kamu kullanımına açık). #10 konferans adı NTRS üst
verisinde ayrıca yazmıyor; NASA JSC yazarları ve AIAA formatındadır.

---

## 2. Toplam ve dağılım

| Ölçüt | Hedef | Gerçekleşen |
|---|---:|---:|
| Dosya sayısı | 14–18 | **18** |
| Toplam sayfa | ≤ 500 | **277** (ort. **15,4 s/kitap**) |
| Tek doküman sayfa | ≤ 55 | en büyük **37** (#1), en küçük **6** (#8) |
| Toplam boyut | — | **42,60 MB** (42.603.311 bayt; 40,63 MiB) |
| Lisans | açık erişim | **12 NASA NTRS** (3 `GOV_PUBLIC_USE_PERMITTED` + 9 `PUBLIC_USE_PERMITTED`) + **6 arXiv** (3 CC BY 4.0, 1 CC0 1.0, 2 `nonexclusive-distrib 1.0`) |
| Metin katmanı | ilk + orta sayfa okunabilir | 18/18 ✓ (pypdf; taranmış görüntü-only PDF yok) |
| Sayfa dağılımı | — | NASA NTRS 200 s (12 dosya, ort. 16,7), arXiv 77 s (6 dosya, ort. 12,8) |

**İçerik boşluğu kapanışı (hedef (a)–(i)):**

| Boşluk | Bu dalgada eklenen eserler | Sayfa |
|---|---|---:|
| (a) Güdüm / guidance: PN, çarpma açısı, UAV terminal güdüm | #1 PN klasik NACA RM (1952), #2 3B çarpma açısı kontrollü güdüm yasası + FOV kısıtı, #3 sabit kanatlı UAV izleme + terminal güdüm | 71 |
| (b) Uçuş testi / V&V / hava elverişliliği | #4 küçük UAS hava elverişliliği güvencesi (argüman tabanlı), #5 adaptif kontrol araştırmasında uçuş testi yaklaşımı (F-18) | 30 |
| (c) Sensörler: pitot/statik, AOA/AOS, MEMS IMU, çoklu-GNSS | #6 GPS tabanlı pitot-statik kalibrasyon, #7 AOA/AOS kalibrasyonu, #8 9-DoF MEMS IMU füzyonu, #9 UAV çoklu-GNSS eşdeğerlik filtresi | 44 |
| (d) Kontrol: gain scheduling, backstepping, LQR | #10 Orion LAV kazanç çizelgeleme, #11 quadrotor dayanıklı backstepping, #12 quadrotor hata-durumu LQR | 47 |
| (e) Aerodinamik: aeroelastisite, rüzgâr tüneli | #13 aeroelastik sabit kanatlı MAV simülasyonu + uçuş kontrolü, #14 FASER zorlanmış salınım rüzgâr tüneli testi | 24 |
| (f) İnsan faktörleri / arayüz / operatör | #15 Playbook for UAS: hedef-odaklı planlama/yürütme UX'i | 13 |
| (g) Hava trafiği / UTM / regülasyon | #16 UTM TCL4 stratejik çakışma giderme performansı (TM); (#4 sertifikasyon/hava elverişliliği düzenlemesini de kapsar) | 26 |
| (h) Helikopter / rotorcraft: gürültü | #17 manevra yapan rotorcraft için gürültü kestirimi (AIAA 2000-2031) | 14 |
| (i) İstatistik/matematik araçları: Lyapunov | #18 LTV sistemler için spektral Lyapunov fonksiyonu | 8 |

---

## 3. Doğrulama (indirme sonrası, dosya başına)

Yöntem: (1) ilk baytlarda `%PDF-` imzası; (2) `pypdf.PdfReader` ile açma + `len(pages)` +
`is_encrypted` kontrolü (hepsi `False`); (3) ilk sayfa metninden başlık/yazar doğrulaması; (4) orta
sayfa (`s. n//2`) ve **tüm sayfaların** metin uzunluğu (metin katmanı testi; `<40` karakter = "boş
sayfa"); (5) sha256 → `aero-control\sources\raw\**\*.pdf` (95 tekil sha; `rejected/` dâhil) ile, 2. dalga
staging'i (`%TEMP%\ivmex\b3\stage`, 24 PDF) ile ve kendi aralarında karşılaştırma (çakışma **0**,
kopya **0**); (6) `inbox\` kopyasının sha256'sının staging dosyasıyla aynı olduğunun doğrulanması
(18/18 ✓). İndirme: Python `urllib` + kurumsal sertifika zinciri nedeniyle doğrulamasız SSL bağlamı
(önceki turlarla aynı ortam kısıtı); kaynaklar yalnızca resmî **ntrs.nasa.gov** ve **arxiv.org**
uçları. arXiv lisansları `arxiv.org/abs/<id>` sayfalarındaki lisans bağlantısından okundu
(`creativecommons.org/licenses/by/4.0/`, `creativecommons.org/publicdomain/zero/1.0/`,
`arxiv.org/licenses/nonexclusive-distrib/1.0/`).

| Dosya | `%PDF-` | pypdf sayfa | İlk sayfa (kısaltılmış) | t0 / tmid / medyan kar | Boş sayfa | sha256 inbox = staging |
|---|---|---:|---|---|---:|---:|
| nasa-proportional-navigation-guidance-systems-1952.pdf | ✓ | 37 | "RESEARCH MEMORANDUM — EFFECT OF METHOD OF POSITIONING THE RADAR ANTENNA ON THE SPEED OF RESPONSE — By Marvin Abramovitz, Ames Aeronautical Laboratory…" (s.3: NACA RM A52E27) | 257 / 1892 / 1297 | 0 | ✓ |
| arxiv-2611-20266-3d-impact-angle-control-guidance-fov-constraint.pdf | ✓ | 20 | "Three-Dimensional Impact Angle Control Guidance Law with Field-of-View Constraint — Aswin D Menon, Sayantan Pal, Sikha Hota" | 1596 / 2352 / 1838 | 0 | ✓ |
| arxiv-2607-12801-tracking-terminal-guidance-moving-targets-fixed-wing-uav.pdf | ✓ | 14 | "Autonomous Tracking and Terminal Guidance of Moving Targets for Fixed-Wing UAVs — Wei-Hao Liou and Teng-Hu Cheng" | 4723 / 3798 / 3841 | 0 | ✓ |
| nasa-argument-based-airworthiness-assurance-small-uas-2015.pdf | ✓ | 15 | "ARGUMENT-BASED AIRWORTHINESS ASSURANCE OF SMALL UAS — Ewen Denney and Ganesh Pai, SGT / NASA Ames Research Center" | 4667 / 4822 / 4441 | 0 | ✓ |
| nasa-flight-test-approach-adaptive-control-research-2011.pdf | ✓ | 15 | "FLIGHT TEST APPROACH TO ADAPTIVE CONTROL RESEARCH — Kate M. Pavlock, David N. Larson, James L. Less, NASA Dryden Flight Research Center" | 1045 / 2064 / 1944 | 0 | ✓ |
| nasa-gps-pitot-static-calibration-output-error-2011.pdf | ✓ | 15 | "Flight Test Results of a GPS-Based Pitot-Static Calibration Method Using Output-Error Optimization for a Light Twin-Engine Airplane — Borja Martos, Paul Kiszely, John V. Foster" | 2845 / 958 / 2305 | 0 | ✓ |
| nasa-aoa-aos-calibration-output-error-2013.pdf | ✓ | 15 | "Flight Test Results of an Angle of Attack and Angle of Sideslip Calibration Method Using Output-Error Optimization — Marie-Michèle Siu, Borja Martos, John V. Foster" | 2908 / 722 / 2679 | 0 | ✓ |
| arxiv-1802-04388-statistical-sensor-fusion-9dof-mems-imu-indoor-navigation.pdf | ✓ | 6 | "STATISTICAL SENSOR FUSION OF A 9-DOF MEMS IMU FOR INDOOR NAVIGATION — J. C. K. Chow, Xsens Technologies" | 5543 / 4652 / 5009 | 0 | ✓ |
| arxiv-2310-10597-revisiting-multignss-navigation-uavs-equivariant-filtering.pdf | ✓ | 8 | "Revisiting multi-GNSS Navigation for UAVs – An Equivariant Filtering Approach — Martin Scheiber, Alessandro Fornasier, Christian Brommer, Stephan Weiss" | 5955 / 3115 / 5062 | 0 | ✓ |
| nasa-gain-scheduling-orion-launch-abort-2011.pdf | ✓ | 18 | "Gain Scheduling for the Orion Launch Abort Vehicle Controller — Sara J. McNamara, Carolina I. Restrepo, … NASA Johnson Space Center" | 3303 / 3403 / 3303 | 0 | ✓ |
| arxiv-2408-05022-robust-backstepping-control-quadrotor-colored-noises.pdf | ✓ | 22 | "Copyright © 2025 The Author. Published by Tech Science Press… Robust Backstepping Control of a Quadrotor Unmanned Aerial Vehicle Under Colored Noises — Mehmet Karahan" | 3003 / 1913 / 1778 | 0 | ✓ |
| arxiv-2501-15768-error-state-lqr-quadrotor-trajectory-tracking.pdf | ✓ | 7 | "Error-State LQR Formulation for Quadrotor UAV Trajectory Tracking — Micah Reich, Carnegie Mellon University" | 2617 / 1566 / 1408 | 0 | ✓ |
| nasa-aeroelastic-mav-flight-control-2002.pdf | ✓ | 12 | "AIAA 2002-4875 Simulation and Flight Control of an Aeroelastic Fixed Wing Micro Aerial Vehicle — Martin R. Waszak, John B. Davidson (NASA Langley), Peter G. Ifju (Univ. of Florida)" | 544 / 3098 / 3786 | 0 | ✓ |
| nasa-forced-oscillation-wind-tunnel-testing-faser-2012.pdf | ✓ | 12 | "Forced Oscillation Wind Tunnel Testing for FASER Flight Research Aircraft — Garrison Hoe (Boeing), D. Bruce Owens (NASA Langley), Casey Denham (MIT)" | 2397 / 1447 / 2244 | 0 | ✓ |
| nasa-playbook-uas-ux-goal-oriented-planning-2018.pdf | ✓ | 13 | "Playbook for UAS: UX of Goal-Oriented Planning & Execution — Jack Gale, John Karasinski, Steve Hillenius (SJSU Research Foundation; NASA Ames)" | 2624 / 1678 / 3127 | 0 | ✓ |
| nasa-utm-tcl4-strategic-deconfliction-performance-2020.pdf | ✓ | 26 | "NASA/TM-20205006337 Strategic Deconfliction Performance — Results and Analysis from the NASA UTM Technical Capability Level 4 Demonstration — Joseph L. Rios, Jeffrey Homola, …" | 513 / 2463 / 2176 | 0 | ✓ |
| nasa-noise-prediction-maneuvering-rotorcraft-2000.pdf | ✓ | 14 | "AIAA 2000-2031 Noise Prediction For Maneuvering Rotorcraft — Kenneth S. Brentner (NASA Langley), Henry E. Jones (U.S. Army AFDD)" | 503 / 4210 / 2983 | 2 | ✓ |
| nasa-spectral-lyapunov-function-ltv-2010.pdf | ✓ | 8 | "A Spectral Lyapunov Function for Exponentially Stable LTV Systems — J. Jim Zhu, Yong Liu and Rui Hang" | 4587 / 5030 / 4587 | 0 | ✓ |

Notlar: `t0 / tmid / medyan kar` = ilk sayfa / orta sayfa / tüm sayfaların medyanı `pypdf` metin
karakter sayısı. Kapak sayfaları kısa olduğundan bazı NASA TM/bildirilerinde t0 düşüktür (257–544 kar;
#1, #13, #16, #17); orta sayfalar ve medyan yüksektir (1297–5062 kar). "Boş sayfa": yalnız #17'de 2
(şekil/tam sayfa grafik). Tüm dosyalar metin katmanlıdır; OCR adımı gerekmez. `pypdf` bazı eski NTRS
PDF'lerinde uyarı bastı ama hiçbiri açmayı/sayfa saymayı engellemedi (18/18 açıldı). Ayrıntılı makine
çıktısı geçici klasörde: `%TEMP%\ivmex\b5\verify.json`, `%TEMP%\ivmex\b5\final.json` (kalıcı değil;
özet bu tabloda ve manifestte).

---

## 4. `sources\manifest.yaml` güncellemesi

`D:\kovan\spaces\aero-control\sources\manifest.yaml` mevcut **27 kaydı** (1 örnek + A3'ün 14'ü + B3'ün
12'si) **hiçbir satırı değiştirilmeden** korundu; dosyanın sonuna `# --- 2026-12-22 C2 (Is Paketi C2) ...`
başlığıyla **18 yeni kayıt** eklendi. Her kayıt `file, title, author, year, type, language, trust, notes`
alanlı (NTRS ID + telif kodu + sayfa notta). Önceki dosyanın yedeği geçici klasörde:
`%TEMP%\ivmex\b5\manifest_once.yaml`. `yaml.safe_load` doğrulaması:

- kayıt sayısı **45** (27 eski + 18 yeni), tip `list`, dosya adları tekil (45/45);
- ilk 27 kaydın dosya adları sırası ve içerikleri **birebir aynı** (`d[:27] == onceki` → `True`);
- `inbox\` içindeki 18 PDF adı ↔ manifestteki 18 yeni `file` adı **birebir eşleşiyor** (eksik/fazla 0);
- yeni kayıtların tamamında 8 alan mevcut; dosya UTF-8 (BOM yok), satır sonları LF (CRLF 0); boyut
  23.032 bayt (önceki 13.138 → +9.894 bayt);
- yeni blokta tek non-ASCII karakter `—` (em dash; eski kayıtlarda da kullanılıyor).

Yeni dosyalar `sources/raw`'a değil **`inbox/`** içine kondu; `sources/raw`, `cleaned`, `index`,
`outputs`, `eval` bu iş paketinde **değiştirilmedi**. Lead `kovan_grind.py` koşturunca intake
dosyaları `sources/raw/<aynı ad>.pdf` yapar ve slug'ı dosya adından türetir:

`nasa-proportional-navigation-guidance-systems-1952`, `arxiv-2611-20266-3d-impact-angle-control-guidance-fov-constraint`,
`arxiv-2607-12801-tracking-terminal-guidance-moving-targets-fixed-wing-uav`, `nasa-argument-based-airworthiness-assurance-small-uas-2015`,
`nasa-flight-test-approach-adaptive-control-research-2011`, `nasa-gps-pitot-static-calibration-output-error-2011`,
`nasa-aoa-aos-calibration-output-error-2013`, `arxiv-1802-04388-statistical-sensor-fusion-9dof-mems-imu-indoor-navigation`,
`arxiv-2310-10597-revisiting-multignss-navigation-uavs-equivariant-filtering`, `nasa-gain-scheduling-orion-launch-abort-2011`,
`arxiv-2408-05022-robust-backstepping-control-quadrotor-colored-noises`, `arxiv-2501-15768-error-state-lqr-quadrotor-trajectory-tracking`,
`nasa-aeroelastic-mav-flight-control-2002`, `nasa-forced-oscillation-wind-tunnel-testing-faser-2012`,
`nasa-playbook-uas-ux-goal-oriented-planning-2018`, `nasa-utm-tcl4-strategic-deconfliction-performance-2020`,
`nasa-noise-prediction-maneuvering-rotorcraft-2000`, `nasa-spectral-lyapunov-function-ltv-2010`.

---

## 5. Lead için sonraki adım (öğütücü komutu ve beklenti)

`inbox\` şu an **yalnızca bu 18 PDF** ile dolu (önceki dalgaların 26 PDF'i `sources/raw`'da ve
öğütülmüş; `cleaned` 72 kitap). Önerilen komut (ortam: `docs/grinder.md`):

```powershell
$env:PYTHONIOENCODING='utf-8'; $env:HF_HOME='D:/kovan/models/hf'; $env:HF_HUB_OFFLINE='1'; $env:TRANSFORMERS_OFFLINE='1'
$py  = "D:/kovan/.venv/Scripts/python.exe"
$RT  = "C:\Users\108097\Desktop\KOVAN_2.0TEST\knowledge_space\runtime"
$SP  = "D:\kovan\spaces\aero-control"

# Durum / kuyruk önizleme (koşmaz, dosya yazmaz):
& $py "$RT\scripts\kovan_grind.py" --space $SP --status

# Tek tur tam hat (inbox -> intake -> verify -> convert -> vector -> graph -> norm -> cards -> pack -> status):
& $py "$RT\scripts\kovan_grind.py" --space $SP --inbox "$SP\inbox" --once --workers 4
```

- Alternatif kademeli koşu: önce `--stages intake,verify,convert` (hızlı kabul + dönüşüm; 18 PDF,
  277 s, hepsi kısa ve metin katmanlı → marker native çıkarım hızlı olmalı), sonra
  `--stages vector,graph,norm,cards,pack,status`.
- `intake` dosyaları `inbox\`tan `sources/raw\`'a **taşır**; koşudan sonra `inbox\` boşalır
  (72 → **90 kitap** beklenir).
- **Chunk tahmini (lead formülü):** 277 s × 1,5 ≈ **416 chunk** (kitap başına yukarı yuvarlanmış
  toplam 419). Kitaplara göre (×1,5): #1 56, #2 30, #3 21, #4 23, #5 23, #6 23, #7 23, #8 9, #9 12,
  #10 27, #11 33, #12 11, #13 18, #14 18, #15 20, #16 39, #17 21, #18 12. Önceki dalganın gözlenen
  oranı ~0,7–1,0 chunk/sayfa idi (ör. 22 s NASA TM → 15 chunk; 34 s arXiv → 32 chunk); bu oranla
  gerçekleşme ~**195–280 chunk** olabilir.
- **Süre tahmini (yalnız graf çıkarımı; ~6–8 sn/worker/chunk):**
  416 chunk → tek worker **41,6–55,5 dk**, 2 worker **20,8–27,7 dk**, 4 worker **10,4–13,9 dk**.
  Önceki dalga deneyimine göre ~%15–20 başarısız batch/retry payı eklenirse: tek worker **~48–67 dk**,
  2 worker **~24–33 dk**, 4 worker **~12–17 dk** (195–280 chunk gerçekleşirse tek worker ~20–37 dk,
  2 worker ~10–19 dk, 4 worker ~5–9 dk). `convert`/`vector`/`norm`/`cards`/`pack` toplamı (~5–7 dk)
  bunun üzerine eklenir; kartlar birkaç dakika sürer. `graph` aşaması LLM'e bağlıdır (checkpoint/retry
  davranışı `docs/grinder.md` §6).
- Bu turda `aero-control` eval setine (`eval\questions.yaml`) **dokunulmadı**; yeni kitaplar
  öğütüldükten sonra ör. PN güdüm kestirimleri (#1), çarpma açısı/FOV kısıtlı güdüm (#2), sabit kanatlı
  UAV terminal güdümü (#3), küçük UAS hava elverişliliği argümanları (#4), adaptif kontrol uçuş testi
  yaklaşımı (#5), pitot-statik / AOA-AOS uçuş-içi kalibrasyon (#6–#7), MEMS IMU ve çoklu-GNSS füzyonu
  (#8–#9), Orion kazanç çizelgeleme (#10), quadrotor backstepping/LQR (#11–#12), aeroelastik MAV
  kontrolü (#13), zorlanmış salınım rüzgâr tüneli (#14), UAS UX/operatör arayüzü (#15), UTM TCL4
  deconfliction (#16), rotorcraft gürültü kestirimi (#17), spektral Lyapunov (#18) başlıklarından altın
  sorular eklenebilir.

---

## 6. Elenen adaylar ve nedenler

### 6.1 İndirilen + doğrulanan, ancak `inbox\`a alınmayan açık adaylar (yedekler)

Hepsi `%PDF-` imzalı, `pypdf` ile açıldı, metin katmanı ve sha256 doğrulandı; staging'de
(`%TEMP%\ivmex\b5\stage`) duruyor; `inbox`'a konmadı, manifest'e eklenmedi. İhtiyaç halinde takas
edilebilir (dosya adları staging adlarıdır; NTRS ID / arXiv ID parantez içinde).

| Aday dosyası (staging) | Kaynak / başlık | Sayfa | sha256 (ilk 12) | Metin (medyan kar / boş s.) | Neden alınmadı |
|---|---|---:|---|---|---|
| `nasa-inflight-pitot-static-calibration-2016.pdf` | NTRS 20160004234 — In-Flight Pitot-Static Calibration (Foster & Cunningham; **ABD patenti US 9,285,387**, `GOV_PUBLIC_USE_PERMITTED`) | 14 | `7aa652c8a6a9` | 606 / 0 | Patent metni; aynı yöntemin uçuş testli AIAA bildirileri #6 ve #7 tercih edildi. Güçlü yedek. |
| `nasa-review-classification-civil-uas-2014.pdf` | NTRS 20140011501 — A Review of Current and Prospective Factors for Classification of Civil UAS (NASA/TM-2014-218511; Hayhurst vd., 2014) `PUBLIC_USE_PERMITTED` | 51 | `0855e96fc155` | 3953 / 0 | 51 s ile 55 s sınırına yakın ve sayfa bütçesini zorluyor; (b)/(g) için #4 ve #16 tercih edildi. Yedek. |
| `nasa-simulation-to-flight-test-uav-controls-testbed-2006.pdf` | NTRS 20060022552 — Simulation to Flight Test for a UAV Controls Testbed (Motter vd., NASA Langley; FLiC, 2006) `GOV_PUBLIC_USE_PERMITTED` | 5 | `0d923b9d46b6` | 2693 / 0 | 5 s ile çok kısa; #5 tercih edildi. Yedek. |
| `nasa-l1-adaptive-flight-evaluation-technology-transition-2010.pdf` | NTRS 20100017522 — L1 Adaptive Flight Control System: Flight Evaluation and Technology Transition (Xargay vd., 2010) `PUBLIC_USE_PERMITTED` | 16 | `aa8ee8dbf545` | 3034 / 0 | L1 adaptif konusu 2. dalga #3 (Rohrs uçuş doğrulaması) ile örtüşüyor; yedek. |
| `nasa-neural-network-flight-control-nf15b-2006.pdf` | NTRS 20060049153 — Development and Flight Testing of a Neural Network Based Flight Control System on the NF-15B Aircraft (Bomben vd., NASA Dryden, 2006) `GOV_PUBLIC_USE_PERMITTED` | 33 | `dd71abb9ab0c` | 2262 / 0 | (d) kontrol kotası #10–#12 ile doldu; güçlü yedek (eski OCR, metin sağlam). |
| `nasa-eigenstructure-assignment-fault-tolerant-control-2002.pdf` | NTRS 20020023592 — Eigenstructure Assignment for Fault Tolerant Flight Control Design (NASA FAR raporu, 2002) `GOV_PUBLIC_USE_PERMITTED` | 31 | `03c45abe3e1c` | 711 / 0 | Eski OCR rapor (medyan 711); arıza toleransı 2. dalgada kapsandı; yedek. |
| `nasa-aeroelastic-airworthiness-adaptive-compliant-trailing-edge-2015.pdf` | NTRS 20150020459 — Aeroelastic Airworthiness Assessment of the Adaptive Compliant Trailing Edge Flaps (Herrera vd., NASA AFRC; SFTE 2015) `PUBLIC_USE_PERMITTED` | 18 | `c27f3331a665` | 693 / 0 | SFTE sempozyum sunumu (madde işaretli, OCR); temiz metinli #13 tercih edildi. Yedek. |
| `nasa-aeroelastic-optimization-x56a-2014.pdf` | NTRS 20140010469 — Aeroelastic Optimization Study Based on X-56A Model (Li & Pak, NASA Armstrong, 2014) `GOV_PUBLIC_USE_PERMITTED` | 23 | `8efe413691b5` | 922 / 0 | (e) için #13 + #14 tercih edildi; yedek. |
| `nasa-low-speed-airfoil-design-analysis-1979.pdf` | NTRS 19790011865 — Low Speed Airfoil Design and Analysis (Eppler & Somers, 1979) `GOV_PUBLIC_USE_PERMITTED` | 27 | `9a96c2622ce4` | 653 / 3 | Eski OCR, 3 boş sayfa; kanat profili 2. dalga #10 ile kısmen kapsandı; yedek. |
| `nasa-uas-pilot-evaluations-suggestive-guidance-daa-displays-2016.pdf` | NTRS 20160011388 — UAS Pilot Evaluations of Suggestive Guidance on Detect-and-Avoid Displays (Monk & Roberts, NASA Ames, 2016) `PUBLIC_USE_PERMITTED` | 5 | `7eb2e8059bff` | 4664 / 0 | 5 s; insan faktörleri için daha uzun #15 tercih edildi. Yedek. |
| `nasa-noise-vibration-control-rotorcraft-transmissions-2016.pdf` | NTRS 20160012296 — A Review of Noise and Vibration Control Technologies for Rotorcraft Transmissions (Scheidler & Asnani, 2016) `PUBLIC_USE_PERMITTED` | 12 | `cdb66d16445e` | 4197 / 0 | (h) için #17 tercih edildi; rotorcraft titreşim ikinci çalışma olarak güçlü yedek. |
| `nasa-acoustic-snapshot-arrays-rotorcraft-noise-2022.pdf` | NTRS 20220010469 — Evaluation of Acoustic Snapshot Arrays for Rotorcraft Source Noise Characterization (Stephenson vd., 2022) `PUBLIC_USE_PERMITTED` | 14 | `a84c65e72d72` | 3772 / 0 | 20 MB (büyük) + (h) kotası; yedek. |
| `nasa-calibrating-3axis-accelerometer-part1-2020.pdf` | NTRS 20205005041 — Calibrating a 3-Axis Accelerometer Instrument with a Less Accurate Calibration Device Part 1: Mathematical Methodology (NASA/TM-2020-5005041; Soto, 2020) `GOV_PUBLIC_USE_PERMITTED` | 38 | `c9f78f22f7cc` | 1897 / 0 | (c) için MEMS IMU #8 tercih edildi; güçlü yedek (ivmeölçer kalibrasyon metodolojisi). |
| `nasa-realtime-attitude-independent-magnetometer-calibration-2003.pdf` | NTRS 20040031762 — Real-Time Attitude Independent Three Axis Magnetometer Calibration (Crassidis & Lai, 2003) `GOV_PUBLIC_USE_PERMITTED` | 16 | `fdbd98a69cda` | 2120 / 0 | (c) kotası; yedek. |
| `nasa-remote-pilot-handoffs-large-uas-multivehicle-2023.pdf` | NTRS 20230009532 — Remote Pilot Handoffs in Large UAS Multi-Vehicle Operations (Wolter & Davikoff, 2023) `PUBLIC_USE_PERMITTED` | 7 | `0277873fd06e` | 4589 / 0 | (f) için #15 tercih edildi; yedek. |
| `nasa-autonomous-suas-separation-workload-situation-awareness-trust-2021.pdf` | NTRS 20205010513 — Effects of Autonomous sUAS Separation Methods on Subjective Workload, Situation Awareness, and Trust (Politowicz vd., 2021) `GOV_PUBLIC_USE_PERMITTED` | 9 | `35bf78798baa` | 3558 / 0 | (f) kotası; yedek. |
| `nasa-adaptable-nextgen-interface-uas-ground-control-station-2016.pdf` | NTRS 20180002163 — Demonstration of an Adaptable NextGen Interface for the UAS Ground Control Station (Murphy vd., NASA Ames, 2016) `PUBLIC_USE_PERMITTED` | 11 | `7ddf851e35cc` | 3392 / 0 | (f) kotası; yedek. |
| `nasa-utm-tcl2-flight-demonstration-description-2017.pdf` | NTRS 20190002007 — Technical Capability Level 2 UAS Traffic Management (UTM) Flight Demonstration: Description and Analysis (Homola vd., 2017) `PUBLIC_USE_PERMITTED` | 10 | `0893b951695c` | 5082 / 0 | (g) için #16 tercih edildi; yedek. |
| `nasa-computational-approaches-rapid-aerodynamic-assessment-small-uavs-2014.pdf` | NTRS 20140006172 — Comparison of Computational Approaches for Rapid Aerodynamic Assessment of Small UAVs (Shafer vd., 2014) `PUBLIC_USE_PERMITTED` | 18 | `a7d02f37634d` | 3143 / 0 | (e) kotası; yedek. |
| `nasa-realtime-uav-trajectory-prediction-safety-monitoring-2019.pdf` | NTRS 20190027599 — Real-Time UAV Trajectory Prediction for Safety Monitoring in Low-Altitude Airspace (Corbetta & Banerjee, 2019) `PUBLIC_USE_PERMITTED` | 17 | `99de57e1bcfb` | 2704 / 0 | (g) kotası; yedek. |
| `arxiv-1911-01063-integrated-guidance-control-waypoint-miniature-aircraft.pdf` | arXiv 1911.01063 — Integrated guidance and control framework for the waypoint navigation of a miniature aircraft with highly coupled longitudinal and lateral dynamics (Harikumar vd., 2019; **CC BY 4.0**) | 22 | `ec3c1867b091` | 1591 / 0 | (a) kotası (#1–#3); güçlü yedek (PPN + MAV dinamikleri + SOF kontrolör). |
| `arxiv-2604-03371-surrogate-gain-selection-approach-angle-pure-proportional-navigation.pdf` | arXiv 2604.03371 — Surrogate Model-Based Near-Optimal Gain Selection for Approach-Angle-Constrained Two-Phase Pure Proportional Navigation (Roy vd., 2026; **CC BY 4.0**) | 6 | `907324f05218` | 5110 / 0 | (a) kotası; yedek. |
| `arxiv-2605-13669-bounded-input-true-proportional-navigation-impact-time.pdf` | arXiv 2605.13669 — Bounded-Input True Proportional Navigation for Impact-Time Control (Gopikannan vd., 2026; **CC BY-NC-ND 4.0**) | 8 | `5f7bad57f859` | 4255 / 0 | NC-ND lisans (ticari türev kısıtlı) + (a) kotası; yedek. |
| `arxiv-2610-13576-direct-vector-field-guidance-path-following.pdf` | arXiv 2610.13576 — Direct Vector Field Guidance for Path Following (Shivam vd., 2026; `nonexclusive-distrib 1.0`) | 6 | `e0d82c404712` | 4916 / 0 | (a) kotası; yedek. |
| `arxiv-2601-12987-guiding-vector-field-wind-disturbance-tailsitter-uav.pdf` | arXiv 2601.12987 — Guiding vector field-based guidance under wind disturbances applied to a tailsitter UAV (Ntouros & Smeur, 2026; **CC BY 4.0**) | 11 | `28bd6e6a3ee2` | 4846 / 0 | (a) kotası; yedek. |
| `arxiv-2611-39844-data-driven-flutter-suppression-pitch-plunge-aeroelastic.pdf` | arXiv 2611.39844 — Data-Driven Flutter Suppression in a Pitch–Plunge Aeroelastic System (Moody vd., 2026; `nonexclusive-distrib 1.0`) | 11 | `9fede44f34ea` | 2372 / 0 | (e) kotası; yedek. |
| `arxiv-2610-35165-quadrotor-controller-comparison-tuning-reference-preview.pdf` | arXiv 2610.35165 — How Tuning, Reference Preview, Actuator Modeling, and Fallback Policies Change Quadrotor Controller Comparisons (Dao, 2026; `nonexclusive-distrib 1.0`) | 20 | `f54218a04b28` | 4151 / 0 | (d) kotası; yedek. |
| `arxiv-2602-08273-pitot-aided-attitude-air-velocity-estimation.pdf` | arXiv 2602.08273 — Pitot-Aided Attitude and Air Velocity Estimation with Almost Global Asymptotic Stability Guarantees (Tchonkeu vd., 2026; **CC BY 4.0**) | 8 | `d34d9cd0ad7c` | 4575 / 0 | (c) kotası; yedek (pitot destekli tutum/hava hızı kestirimi). |
| `arxiv-2512-06133-nonlinear-observer-air-velocity-attitude-pitot-barometric.pdf` | arXiv 2512.06133 — A Nonlinear Observer for Air-Velocity and Attitude Estimation Using Pitot and Barometric Measurements (Tchonkeu vd., 2025; **CC BY 4.0**) | 8 | `aff9a1147dba` | 4992 / 0 | (c) kotası; yedek. |
| `arxiv-2407-07175-adaptive-backstepping-nonsingular-sliding-mode-quadrotor.pdf` | arXiv 2407.07175 — Adaptive Backstepping and Non-singular Sliding Mode Control for Quadrotor UAVs (2024; `nonexclusive-distrib 1.0`) | 8 | `692701f3c40a` | 4897 / 0 | (d) kotası; yedek. |
| `arxiv-2606-06308-attitude-aided-linear-calibration-triaxial-accelerometers.pdf` | arXiv 2606.06308 — Attitude-Aided Linear Calibration of Triaxial Accelerometers (Yu vd., 2026; **CC BY 4.0**) | 14 | `8a2825cbf219` | 4100 / 0 | (c) kotası; yedek. |

### 6.2 İndirilen + doğrulanan, ancak elenen adaylar

| Aday dosyası (staging) | Kaynak / başlık | Sayfa | sha256 (ilk 12) | Metin (medyan kar / boş s.) | Eleme nedeni |
|---|---|---:|---|---|---|
| `nasa-design-requirements-unmanned-rotorcraft-low-risk-2016.pdf` | NTRS 20160014852 — Design Requirements for Unmanned Rotorcraft Used in Low-Risk Concepts of Operation (NASA/TM-2016-219345) | 106 | `e36ace6544f1` | 4108 / 0 | **106 s > 55 s** tek doküman sınırı. |
| `nasa-small-uav-automatic-ground-collision-avoidance-2015.pdf` | NTRS 20150014106 — Small UAV Automatic Ground Collision Avoidance System Design Considerations and Flight Test Results (NASA/TM-2015-218732) | 135 | `5cf764ccd3a6` | 2355 / 1 | **135 s > 55 s**. |
| `nasa-higher-harmonic-blade-feathering-oh6a-1986.pdf` | NTRS 19870005742 — Application of Higher Harmonic Blade Feathering on the OH-6A Helicopter for Vibration Reduction (NASA CR-4031) | 190 | `4ccd756c682f` | 681 / 7 | **190 s > 55 s** + 15,7 MB + ağır OCR. |
| `nasa-model-rotor-hover-performance-low-reynolds-number-2020.pdf` | NTRS 20205001147 — Model Rotor Hover Performance at Low Reynolds Number (NASA/CR-20205001147) | 94 | `ea2dc3288d4e` | 1014 / 26 | **94 s > 55 s** + 26 boş sayfa. |
| `nasa-vv-adaptive-intelligent-systems-flight-test-2009.pdf` | NTRS 20090015898 — Verification and Validation of Adaptive and Intelligent Systems with Flight Test Results (Burken & Larson, NASA Dryden, 2009) | 42 | `82fd863416a4` | 291 / 4 | Sunum/OCR gürültüsü (medyan 291 kar, 4 boş sayfa); metin katmanı zayıf. |
| `nasa-armstrong-airworthiness-flight-safety-review-process-2017.pdf` | NTRS 20170005549 — NASA Armstrong Flight Research Center Airworthiness and Flight Safety Review Process Overview (Neal, 2017) | 25 | `d5eed05e0a31` | 508 / 0 | OCR'lu sunum (medyan 508, t0 218); düşük metin yoğunluğu. |
| `nasa-leading-human-factors-deficiencies-uas-2017.pdf` | NTRS 20170005590 — The Leading Human Factors Deficiencies in Unmanned Aircraft Systems (Howe, NASA Armstrong, 2017) | 29 | `0d463188a096` | 589 / 0 | OCR'lu sunum (medyan 589, t0 170); düşük metin yoğunluğu. |
| `nasa-human-factors-remotely-piloted-aircraft-2014.pdf` | NTRS 20140010930 — Human Factors of Remotely Piloted Aircraft (Hobbs, 2014) | 27 | `6a52ad4f8da2` | 236 / 2 | Sunum, çok zayıf metin (medyan 236, orta sayfa 16 kar, 2 boş). |
| `nasa-human-factors-unmanned-aviation-pilot-incident-reports-2015.pdf` | NTRS 20150023007 — Identification of Human Factors in Unmanned Aviation Via Pilot Incident Reports (Hobbs vd., 2015) | 17 | `f06b667dd0b3` | 201 / 3 | Sunum, zayıf metin (medyan 201, 3 boş). |
| `nasa-human-factors-guidelines-uas-control-stations-2014.pdf` | NTRS 20140010931 — The Development of Human Factor Guidelines for Unmanned Aircraft System Control Stations (Hobbs, 2014) | 22 | `e8b553e32c24` | 315 / 4 | Sunum, zayıf metin (medyan 315, 4 boş). |
| `nasa-human-factors-guidelines-uas-nas-2013.pdf` | NTRS 20140010517 — Human Factors Guidelines for UAS in the National Airspace System (Hobbs, 2013) | 1 | `da0c0ec21840` | 3738 / 0 | Tek sayfalık özet/afiş. |
| `nasa-pilot-critical-incident-reports-human-factors-rpa-2016.pdf` | NTRS 20160006104 — Pilot Critical Incident Reports as a Means to Identify Human Factors of Remotely Piloted Aircraft (Hobbs vd., 2016) | 17 | `f388cf4f3cc6` | 383 / 0 | OCR'lu sunum (medyan 383); düşük metin yoğunluğu. |
| `nasa-utm-safely-enabling-uas-low-altitude-airspace-2016.pdf` | NTRS 20170003879 — UAS Traffic Management (UTM): Safely Enabling UAS Operations in Low-Altitude Airspace (Kopardekar vd., 2016) | 18 | `12ff103bd39b` | 536 / 0 | Sunum (medyan 536, t0 173); düşük metin yoğunluğu. |
| `nasa-utm-uas-traffic-management-2024.pdf` | NTRS 20240013848 — UTM: UAS Traffic Management (2024) | 51 | `482ce63ffc91` | 114 / 14 | Sunum, 14 boş sayfa; metin yok denecek kadar zayıf. |
| `nasa-unmanned-aircraft-systems-traffic-management-utm-2018.pdf` | NTRS 20180001972 — Unmanned Aircraft Systems Traffic Management (UTM) (2018) | 25 | `780a1a4dc88d` | 257 / 0 | Sunum (medyan 257); düşük metin yoğunluğu. |
| `nasa-uas-pilot-workload-acceptability-radar-declaration-ranges-2020.pdf` | NTRS 20205008013 — An Evaluation of UAS Pilot Workload and Acceptability Ratings with Four Simulated Radar Declaration Ranges (2020) | 16 | `66774bde3a87` | 458 / 2 | 18,5 MB, t0 boş, 2 boş sayfa, grafik ağırlıklı sunum/OCR. |
| `nasa-autonomous-path-following-tilt-wing-dep-vtol-2018.pdf` | NTRS 20180007915 — Autonomous Path-Following for a Tilting-Wing, Distributed Electric Propulsion, VTOL… (2018) | 16 | `255559363fab` | 0 / 15 | **Metin katmanı yok** (15/16 sayfa boş; taranmış/görsel-only PDF) → OCR gerekir, elendi. |
| `nasa-xtm-overview-2022.pdf` | NTRS 20210025636 — Overview of NASA's Extensible Traffic Management (xTM) Work (2022) | — | `c5db1c6cc542` | — | 25,6 MB; `pypdf` açamadı (bozuk/çok büyük PDF); elendi. |
| `nasa-iterative-magnetometer-calibration-2006.pdf` | NTRS 20060021582 — Iterative Magnetometer Calibration (Sedlak, NASA GSFC, 2006) | 3 | `abb61b75143d` | 2374 / 0 | 3 sayfalık kısa bildiri; graf için çok ince. |
| `arxiv-2511-14934-martian-helicopter-rotor-airfoils-clf5605-roamx-0201.pdf` | arXiv 2511.14934 — Computational and Experimental Comparison of CLF5605 and roamx-0201 Martian Helicopter Rotor Airfoils (2025; `nonexclusive-distrib 1.0`) | 45 | `30854d5982f9` | 1359 / 0 | **45,8 MB** (çok büyük) + 2. dalga Mars Heli rotor kanat profili (#10) ile örtüşme. |

### 6.3 Lisans / indirme düzeyinde elenenler (indirilmedi)

- **Lisans kodu uygun değil (indirme öncesi elendi):** NTRS 20240003806 (Extremal Control and Modified
  Explicit Guidance for Autonomous UAVs), 20260002929 (Explicit Guidance with Chebyshev Polynomials for
  UAVs), 20240000223 (IMPACT multirotor platform), 20240013453 (Octocopter aerodynamic/power modeling),
  20205002447 (UTM TCL3 flight demonstration) → `MAY_INCLUDE_COPYRIGHT_MATERIAL`; NTRS 20220014964
  (Flapped Slotted Natural-Laminar-Flow Airfoil), 20220006205 (Remote human-in-the-loop multi-drone
  delivery) → `GOV_PERMITTED`; NTRS 20030064157 (Airfoil Design and Rotorcraft Performance),
  19850049853 (active helicopter vibration controller), 19920046460 (Gain scheduling – hazards),
  19900059330 (low Reynolds number RPV design) → `OTHER`. Bu adaylar NTRS'te açıkça
  `PUBLIC_USE_PERMITTED` / `GOV_PUBLIC_USE_PERMITTED` olmadığı için listeye alınmadı.
- **İndirilemedi / PDF yok:** NTRS 20210010271 (UTM Conflict Management) → HTTP 404; NTRS 20210020046
  (Fault Detection and Performance Monitoring of Propellers in Electric UAV) → NTRS kaydında indirme
  bağlantısı yok (PDF yok).
- **Kapsam dışı / örtüşme nedeniyle aranmayanlar:** 3–4 eksik başlık (Johnson *Helicopter Theory*,
  Prouty *Helicopter Performance, Stability, and Control*, Kailath *Linear Systems*, Angelov *Sense and
  Avoid in UAS*) için önceki dalgalarda yasal açık kopya bulunamadığı belgelenmişti; talimat gereği
  **tekrar aranmadı**. 2. dalganın `docs/korpus_genisletme_2.md` §6.1'deki 12 yedeği (ör. TM-106847
  56 s, TM-2000-210117 69 s, nonlinear dynamic inversion 4 s vb.) ve §6.2'deki arama düzeyi elemeleri
  bu turda **tekrar denenmedi**.
- **Korsan/izinsiz kaynaklar:** libgen, sci-hub, Z-Library, şüpheli dosya paylaşım siteleri bu turda
  da **hiç kullanılmadı**; yalnızca NTRS (`ntrs.nasa.gov/api/citations/...`) ve arXiv
  (`arxiv.org/abs|pdf/...`) resmî uçlarından indirildi.

---

## 7. Sınırlar ve riskler

- **Eski OCR metinli NASA PDF'leri:** #1 (NACA RM A52E27, 1952) eski OCR'dır; metin katmanı vardır ve
  okunabilir (medyan 1297 kar) ancak OCR gürültüsü (ör. "RESEARCH M EMORAN DUM", formül bozulmaları)
  ve tarihî "CONFIDENTIAL/SECURITY INFORMATION" damgaları içerir. NTRS telif kodu
  `GOV_PUBLIC_USE_PERMITTED`'dır (kamu kullanımına açık). Graf çıkarımında denklem/şekil çevresinde
  daha az veya bozuk varlık üretilebilir; `cleaned` çıktısı öğütme sonrası gözle kontrol edilmeli.
- **Çok yeni arXiv ön baskıları:** #2 (Kasım 2026) ve #3 (Temmuz 2026) hakem süreci belirsiz ön
  baskılardır (güven 3); #12 de v3'ü 2026 tarihlidir (v1 Ocak 2025). İçerikleri açık erişimlidir
  (CC BY 4.0 / nonexclusive-distrib 1.0 / CC0 1.0) ancak hakemli dergi sürümüyle birebir aynı olmayabilir.
- **arXiv lisans nüansı:** #3 ve #9 `nonexclusive-distrib 1.0` (ücretsiz açık erişim, CC BY değil;
  ticari yeniden dağıtım öncesi yazarlardan/arXiv'dan teyit gerekir — önceki dalgalardaki arXiv
  kayıtlarıyla aynı durum). #8, #11, #2 CC BY 4.0; #12 CC0 1.0. Seçilmeyen yedeklerden arXiv 2605.13669
  CC BY-NC-ND olduğu için alınmadı.
- **NASA telif kodları:** 12 NTRS kaydının 3'ü `GOV_PUBLIC_USE_PERMITTED`, 9'u `PUBLIC_USE_PERMITTED`;
  2. dalga raporundaki gibi bunlar açık kaynak lisansı değil, NASA'nın kamu kullanımına izin veren
  telif kodu değerlendirmesidir.
- **Tazelik / kaynak türü:** #1 1952 NACA araştırma memorandumu; #10 NASA JSC konferans bildirisi
  (NTRS'te konferans adı ayrıca yazmıyor); #16 NASA/TM; #17 AIAA 2000-2031 preprint. #13 ve #14 eski
  AIAA bildirileridir (2002, 2012) ama metin katmanları temizdir (medyan 3786 / 2244).
- **Boş sayfa:** yalnız #17'de 2 sayfa `<40` karakter (tam sayfa şekil); metin katmanı açısından sorun
  değil, OCR gerektirmiyor. Diğer 17 dosyada boş sayfa yok.
- **İndirme doğrulaması:** TLS sertifika doğrulaması bu makinede kurumsal zincir nedeniyle kapalı
  yapıldı (önceki tur notuyla aynı ortam kısıtı); yalnızca `ntrs.nasa.gov` ve `arxiv.org` uçları
  kullanıldı; dosyalar `%PDF-` + pypdf + başlık + metin katmanı + sha256 + inbox=staging eşitliği ile
  doğrulandı (18/18).
- **`inbox\` durumu:** 18 PDF `inbox\`ta bekliyor, `sources/raw`'a taşınmadı, öğütülmedi;
  `space_explore` hâlâ **72 kitap** gösterir (normal). `cleaned/index/outputs/eval` değiştirilmedi;
  `kovan_grind.py` bu space üzerinde bu iş paketinde koşulmadı. `inbox\`ta bu 18 dosya dışında dosya
  yok; lead koşusunda intake yalnızca bunları alır.
- **Kota/bütçe:** 18/18 dosya (üst sınır dolu), 277/500 sayfa (223 s sayfa boşluğu var ama dosya
  sayısı sınırı dolu). Farklı bir tercih için §6.1'deki yedekler (ör. arXiv 1911.01063 22 s,
  `nasa-calibrating-3axis-accelerometer-part1-2020` 38 s, `nasa-noise-vibration-control-rotorcraft-transmissions-2016`
  12 s, `nasa-review-classification-civil-uas-2014` 51 s, `nasa-utm-tcl2-flight-demonstration-description-2017`
  10 s) aynı inbox/manifest düzenine eklenebilir; eklenirse `inbox\`ta 18'den fazla dosya olacağından
  manifest ve bu raporun güncellenmesi gerekir.
- **Tekrarlanabilirlik:** İndirme/doğrulama/kopyalama/manifest betikleri geçici klasörde tutuldu
  (`%TEMP%\ivmex\b5\`: `ntrs_q.py`, `ntrs_fetch.py`, `arxiv_fetch.py`, `arxiv_abs2.py`, `arxiv_lic.py`,
  `arxiv_dates.py`, `finalize.py`, `manifest_add.py`, `check_manifest.py`, `peek.py`, `summary.py`,
  `show_meta.py`, `q1.json`–`q3.json`, `cand1.json`–`cand3.json`, `arxiv1.json`, `verify.json`,
  `final.json`, `manifest_once.yaml` (önceki manifest yedeği), `manifest_append.txt`, `stage/`);
  repoya yeni script eklenmedi. Kaynak URL'ler ve NTRS/arXiv ID'leri tabloda ve
  `sources\manifest.yaml` notlarında kayıtlıdır.

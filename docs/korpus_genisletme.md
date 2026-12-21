# Korpus Genişletme Kaynakları — Açık Erişim Araştırması ve `inbox` Adayları (İş Paketi A3)

**Tarih:** 2026-12-21 akşam · **Petek:** `D:\kovan\spaces\aero-control`
**Kapsam:** (Görev 1) 3 eksik başlık için yasal/açık erişimli kopya araştırması; (Görev 2) aero-control
alanını zenginleştiren 6–12 açık lisanslı yeni PDF'in indirilmesi, doğrulanması ve `inbox\`a konması;
`inbox\`a giren her aday için `sources\manifest.yaml` kaydı.
**Teslim edilen:** `D:\kovan\spaces\aero-control\inbox\` içinde **14 PDF** (50,4 MB) — Görev 1'den
2 cilt (Stepniewski & Keys, NASA CR-3082/3083) + Görev 2'den **12 yeni eser** (6 NASA NTRS raporu +
6 arXiv makalesi). Tümü `%PDF-` imzalı, `pypdf` ile açıldı, ilk sayfa başlığı doğrulandı, sha256
tekilleştirmesi yapıldı (mevcut `sources/raw/*.pdf` ile çakışma 0, kendi aralarında çakışma 0).
**Yapılmayanlar (dürüstlük):** Johnson *Helicopter Theory*, Prouty *Helicopter Performance, Stability,
and Control*, Kailath *Linear Systems* ve Angelov (ed.) *Sense and Avoid in UAS* için **yasal açık
tam kopya bulunamadı** (archive.org kopyaları ödünç/DRM'li; korsan/izinsiz kopyalar kullanılmadı).
Stepniewski'nin rotorcraft klasiği ise NASA NTRS'te kamu malı olarak açık erişimli bulundu (aşağıda).

---

## 1. Görev 1 — 3 eksik başlık araştırma tablosu

| # | Aranan başlık | Denenen kaynaklar / URL | Sonuç |
|---|---|---|---|
| 1a | **W. Z. Stepniewski & C. N. Keys — *Rotary-Wing Aerodynamics*** (Cilt I: Basic Theories of Rotor Aerodynamics, Cilt II: Performance Prediction of Helicopters; NASA CR-3082 / CR-3083, 1979; Dover 1984 baskısının özgün metni) | NTRS arama (API): `ntrs.nasa.gov/api/citations/search?q=Rotary-Wing+Aerodynamics+Stepniewski` → kayıt **19790013868** (Cilt I) ve **19790009640** (Cilt II). İndirme: `https://ntrs.nasa.gov/api/citations/19790013868/downloads/19790013868.pdf` ve `.../19790009640/downloads/19790009640.pdf` | ✅ **İNDİRİLDİ** → `inbox\stepniewski-rotary-wing-aerodynamics-vol1-1979.pdf` (380 s) ve `inbox\keys-stepniewski-rotary-wing-aerodynamics-vol2-1979.pdf` (243 s). Telif kodu `GOV_PUBLIC_USE_PERMITTED` (ABD kamu malı). İlk sayfa: "NASA Contractor Report 3082 — Rotary-Wing Aerodynamics Volume I…" / "NASA Contractor Report 3083 — Rotary-Wing Aerodynamics Volume II…". **Not:** Bu, Stepniewski'nin rotorcraft klasiğinin açık erişimli **özgün NASA sürümüdür**; Johnson'ın *Helicopter Theory*'si veya Prouty'nin kitabı değildir (aynı alanda, kamu malı, tam metin). |
| 1b | **W. Johnson — *Helicopter Theory*** (Princeton Univ. Press 1980; Dover 1994) | archive.org metadata (`archive.org/metadata/<id>`): `helicoptertheory0000john_y9s0` (1980) ve `helicoptertheory0000john` (1994) → `access-restricted-item=true`, koleksiyon `internetarchivebooks / printdisabled / inlibrary` (ödünç/lending, DRM). Google Books `books.google.com/books/about/Helicopter_Theory.html?id=OqBD9bhRShUC` (yalnız önizleme). Web aramasında çıkan blog/üniversite alan adı kopyaları (`aerocastle.wordpress.com/...helicopter_theory.pdf`, `pamleads.unifatecie.edu.br/...pdf`) izinsiz/şüpheli barındırma → **kullanılmadı**. | ❌ **Bulunamadı** (yasal açık tam kopya yok). archive.org lending/DRM; izinsiz kopyalar elendi. Yerine 1a (Stepniewski CR-3082/3083) eklendi. |
| 1c | **R. W. Prouty — *Helicopter Performance, Stability, and Control*** (Krieger 2002) | archive.org advanced search `creator:(Prouty)` → 0 kayıt; web aramaları yalnız satış sayfaları (Krieger/Amazon), ders izlenceleri (ör. TUM Modülhandbuch, TUHH) ve yukarıdaki şüpheli `pamleads.unifatecie.edu.br` kopyası. | ❌ **Bulunamadı** (açık yasal kopya yok; şüpheli kopya elendi). Alternatif rotorcraft içerik: 1a + Görev 2'deki NASA rotorcraft raporu. |
| 2 | **T. Kailath — *Linear Systems*** (Prentice-Hall, 1980) | archive.org metadata: `linearsystems0000kail` → `access-restricted-item=true`, koleksiyon `internetarchivebooks / printdisabled` (lending/DRM). Web aramaları: yalnız ders izlenceleri/kaynakçalar (PTU, BUAA, ND *Control Systems Handbook*, AICTE) ve satılık baskılar; açık tam metin yok. | ❌ **Bulunamadı** (archive.org lending/DRM). |
| 3 | **P. Angelov (ed.) — *Sense and Avoid in UAS: Research and Applications*** (Wiley, Mart 2012, 384 s, ISBN 978-1-119-96784-2) | Wiley ürün sayfası: `wiley.com/en-ie/sense-and-avoid-in-uas-research-and-applications-p-9781119967842` — e-kitap €97.99 / ciltli €103.95; yalnız Excerpt, Index, chapter 01, TOC PDF'leri ücretsiz. Wiley Online Library kitap sayfası (`onlinelibrary.wiley.com/doi/book/10.1002/9781119964049`) isteğimize **403** döndü (bölümler kurumsal/abonelik). Torrossa: satılık e-kitap (5,25 MB). archive.org `senseavoidinuasr0000unse` → `access-restricted-item=true` (`internetarchivebooks / printdisabled`). Z-Library kopyası → korsan, **kullanılmadı**. | ❌ **Bulunamadı** (Wiley paywall + archive.org lending). Açık alternatifler Görev 2'de eklendi: **NASA DAIDALUS** (`nasa-daidalus-detect-and-avoid-uas-2015.pdf`) ve **arXiv:2103.07820** (`arxiv-2103-07820-uas-detect-and-avoid-control-allocation.pdf`, CC BY 4.0). |

**Görev 1 özeti:** 3 eksik başlıktan hiçbirinin *birebir aynı baskısı* yasal açık erişimde yok; ancak
eksik (1) rotorcraft başlığı için **Stepniewski & Keys — Rotary-Wing Aerodynamics Cilt I–II (NASA CR-3082/3083)**
kamu malı olarak NTRS'ten indirildi ve `inbox\`a kondu. Eksik (3) sense-and-avoid için iki açık
alternatif eklendi; eksik (2) doğrusal sistemler için bu turda açık alternatif eklenmedi (korpus'ta
`linear-system-theory-and-design`, `linear-system-theory-rugh`, `modern-control-engineering`,
`convex-optimization`, `optimal-control-linear-quadratic-methods` zaten var).

---

## 2. `inbox\`a eklenen PDF'ler — tam tablo (14 dosya)

Sıra: önce Görev 1 (2), sonra Görev 2 (12). `sha256(ilk 12)` = dosyanın sha256 özetinin ilk 12 hex
karakteri. `NTRS` = NASA Technical Reports Server. Tüm dosyalar düz ASCII adlıdır.

### 2.1 Görev 1 — eksik başlık karşılığı (Stepniewski & Keys, 1979)

| Dosya adı | Başlık | Yazar / kurum | Yıl | Tür | Lisans / açık erişim kanıtı | Sayfa | sha256 (ilk 12) | Domain alaka notu | Güven |
|---|---|---|---|---:|---|---|---:|---|---|---:|
| `stepniewski-rotary-wing-aerodynamics-vol1-1979.pdf` | Rotary-Wing Aerodynamics. Volume I: Basic Theories of Rotor Aerodynamics (With Application to Helicopters) | W. Z. Stepniewski (Boeing Vertol / NASA Ames, NAS2-7007) | 1979 | book / NASA CR-3082 | NASA NTRS **19790013868**; telif kodu `GOV_PUBLIC_USE_PERMITTED` (kamu malı); indirme URL'si `ntrs.nasa.gov/api/citations/19790013868/downloads/19790013868.pdf` | 380 | `6f5757046839` | Rotorcraft aerodinamiği ve teorisi: eksik rotorcraft başlıklarının (Johnson/Prouty) yerine açık, kapsamlı temel eser; rotor, pervane elemanı teorisi, iniş/performans temelleri. | 5 |
| `keys-stepniewski-rotary-wing-aerodynamics-vol2-1979.pdf` | Rotary-Wing Aerodynamics. Volume II: Performance Prediction of Helicopters | C. N. Keys; W. Z. Stepniewski (ed.) (NASA CR-3083) | 1979 | book / NASA CR-3083 | NASA NTRS **19790009640**; `GOV_PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/19790009640/downloads/19790009640.pdf` | 243 | `07f93fb325c9` | Helikopter performans kestirimi (hover, tırmanış, menzil, özgül enerji yöntemleri) — helicopter performance gap'i. | 4 |

### 2.2 Görev 2 — 12 yeni açık erişimli eser

| # | Dosya adı | Başlık | Yazar / kurum | Yıl | Tür | Lisans / açık erişim kanıtı | Sayfa | sha256 (ilk 12) | Domain alaka notu | Güven |
|---|---|---|---|---|---:|---|---|---:|---|---|---:|
| 1 | `nasa-tm-2021-learn-to-fly-adaptive-flight-control.pdf` | A Learn-to-Fly Approach for Adaptively Tuning Flight Control Systems | J. A. Grauer (NASA Langley) | 2021 | report / NASA TM-20210021941 | NTRS **20210021941**, `GOV_PUBLIC_USE_PERMITTED` | 22 | `4bafc8afd38a` | Uçuş kontrolü: Learn-to-Fly ile model tabanlı adaptif kontrol ayarı, sistem tanılama + kontrol tasarımı; adaptif kontrol/UAV otopilot konularına doğrudan katkı. | 4 |
| 2 | `nasa-daidalus-detect-and-avoid-uas-2015.pdf` | DAIDALUS: Detect and Avoid Alerting Logic for Unmanned Systems | C. Muñoz, A. Narkawicz, G. Hagen, J. Upchurch, A. Dutle, M. Consiglio, J. Chamberlain (NASA Langley) | 2015 | report / konferans bildirisi (DASC 2015) | NTRS **20160007498**, `PUBLIC_USE_PERMITTED` | 12 | `eae1f73d7529` | UAS detect-and-avoid: iyi ayrılmışlık, uyarı seviyeleri, çakışma çözüm mantığı — Angelov *Sense and Avoid in UAS* eksik başlığının açık kapsam karşılığı. | 4 |
| 3 | `nasa-lpv-gain-scheduling-control-2002.pdf` | LPV Controller Interpolation for Improved Gain-Scheduling Control Performance | F. Wu, S. Kim (NC State / NASA Langley; AIAA 2002-4759) | 2002 | report / konferans bildirisi | NTRS **20030002264**, `PUBLIC_USE_PERMITTED` | 10 | `5b22dad59432` | Kazanç çizelgeleme (gain scheduling) ve LPV kontrol: çalışma noktasına göre değişen kontrolörlerin interpolasyonu; ac003 "gain scheduling vs adaptive control" sorusuna teorik derinlik. | 4 |
| 4 | `nasa-rotorcraft-flight-dynamics-controls-2014.pdf` | Rotorcraft Flight Dynamics and Controls Research at NASA | C. R. Theodore, C. A. Malpica, B. Lawrence (NASA Ames) | 2014 | report / konferans bildirisi | NTRS **20190027087**, `GOV_PUBLIC_USE_PERMITTED` | 15 | `9591f526a465` | Rotorcraft uçuş dinamiği ve kontrolü araştırmaları (NASA): helikopter kontrol yasaları, simülasyon, uçuş testi — rotorcraft boşluğunu destekler. | 4 |
| 5 | `nasa-tp-sr71-stability-control-estimation-2002.pdf` | Stability and Control Estimation Flight Test Results for the SR-71 Aircraft With Externally Mounted Experiments | T. R. Moes, K. W. Iliff (NASA Dryden) | 2002 | report / NASA TP-2002-210718 | NTRS **20020057965**, `GOV_PUBLIC_USE_PERMITTED` | 96 | `4ce2eb366360` | Kararlılık ve kontrol türevlerinin uçuş verisinden kestirimi (maksimum olabilirlik / output-error): uçuş dinamiği parametre kestirimi, S&C türevleri. | 4 |
| 6 | `nasa-tp-navigation-filter-best-practices-2025.pdf` | Navigation Filter Best Practices | J. R. Carpenter, C. N. D'Souza (ed.) (NASA GSFC / JSC) | 2025 | report / NASA TP-2018-219822/Rev | NTRS **20250002787**, `GOV_PUBLIC_USE_PERMITTED` | 176 | `a1867e47868c` | Navigasyon filtreleri (Kalman/EKF/UKF, modelleme, tutarlılık, ayar): Kalman filtresi ve INS/GPS füzyonu konularına pratik mühendislik referansı. | 4 |
| 7 | `arxiv-2005-09858-quadrotor-control-survey.pdf` | A Comprehensive Survey of Control Strategies for Autonomous Quadrotors | J. Kim, S. A. Gadsden, S. A. Wilkerson | 2020 | article (derleme) | arXiv **2005.09858**; arXiv lisansı `nonexclusive-distrib 1.0` (açık erişim); ayrıca IEEE CJECE 43(1) yayını | 14 | `d178ba58764b` | Quadrotor/UAV kontrol stratejileri derlemesi (PID, LQR, geri adımlama, sliding mode, adaptif, MPC, akıllı kontrol) — UAV kontrolüne geniş bakış. | 4 |
| 8 | `arxiv-2011-11104-mpc-micro-aerial-vehicles-survey.pdf` | Model Predictive Control for Micro Aerial Vehicles: A Survey | H. Nguyen, M. Kamel, K. Alexis, R. Siegwart | 2020 | article (derleme) | arXiv **2011.11104**; `nonexclusive-distrib 1.0` | 8 | `8887f5c7e1bb` | Mikro hava araçları için MPC tasarımı/uygulamaları (doğrusal/nonlinear, tüketim, engel kaçınma) — modern UAV kontrolü. | 4 |
| 9 | `arxiv-2206-05596-neural-network-flight-control-systems.pdf` | Neural Network-based Flight Control Systems: Present and Future | S. A. Emami, P. Castaldi, A. Banazadeh | 2022 | article (derleme) | arXiv **2206.05596**; **CC BY 4.0** (arXiv abs sayfası); ayrıca *Annual Reviews in Control* 53 (2022) | 163 | `bd34daa16a5f` | Sinir ağı tabanlı uçuş kontrol sistemleri: adaptif/öğrenmeli uçuş kontrolü, kontrol tahsisi, hata toleransı — aero-control'e modern kontrol katkısı. | 4 |
| 10 | `arxiv-1910-03558-kalman-filter-derivation-tutorial.pdf` | A Step by Step Mathematical Derivation and Tutorial on Kalman Filters | H. Masnadi-Shirazi, A. Masnadi-Shirazi, M.-A. Dastgheib | 2019 | article (öğretici) | arXiv **1910.03558**; `nonexclusive-distrib 1.0` | 32 | `fdbbdccdf8d1` | Kalman filtresinin adım adım türetimi (dik izdüşüm ve Bayes yaklaşımları) — tahmin/navigasyon ders notu niteliğinde. | 3 |
| 11 | `arxiv-2108-08462-l1-adaptive-learn-to-fly.pdf` | L1 Adaptive Control with Switched Reference Models: Application to Learn-to-Fly | S. Snyder (NASA Langley), P. Zhao, N. Hovakimyan (UIUC) | 2021 | article | arXiv **2108.08462**; `nonexclusive-distrib 1.0` | 34 | `bac5e24941a5` | L1 adaptif kontrolü + değişen referans modelleri; Learn-to-Fly uçuş kontrolüne uygulama — adaptif kontrol (ac003) ve NASA Learn-to-Fly hattıyla uyumlu. | 4 |
| 12 | `arxiv-2103-07820-uas-detect-and-avoid-control-allocation.pdf` | Dynamic Control Allocation between Onboard and Delayed Remote Control for Unmanned Aircraft System Detect-and-Avoid | A. Tabassum, H. Bai (Oklahoma State Univ.) | 2021 | article | arXiv **2103.07820**; **CC BY 4.0** | 30 | `c1df34ba1007` | UAS detect-and-avoid'de gecikmeli uzaktan pilot ile otonom kontrol arasında dinamik kontrol tahsisi — sense-and-avoid + kontrol teorisi kesişimi. | 4 |

**Toplam:** 14 PDF · 50,4 MB · 1.235 sayfa (pypdf). Görev 2'deki 12 adayın tamamı ≤ 200 sayfa hedefi
içindedir (en büyük: 176 s; en küçük: 8 s). Lisans dağılımı (Görev 2): 6 NASA (kamu malı, NTRS),
2 arXiv CC BY 4.0, 4 arXiv `nonexclusive-distrib 1.0` (açık erişim; ticari yeniden dağıtım öncesi
yazar/arXiv lisansı ayrıca kontrol edilmeli). Görev 1: 2 NASA CR (kamu malı).

---

## 3. Doğrulama (indirme sonrası, dosya başına)

Yöntem: (1) ilk 1024 baytta `%PDF-` imzası; (2) `pypdf.PdfReader` ile açma + `len(pages)`; (3) ilk
sayfa metninden başlık/yazar okuma; (4) sha256 → `aero-control\sources\raw\**\*.pdf` (mevcut 89 dosya,
69 tekil hash) ile ve kendi aralarında karşılaştırma; (5) `inbox\` kopyasının sha256'sının staging
dosyasıyla aynı olduğunun doğrulanması. İndirme: Python `urllib` + kurumsal sertifika zinciri nedeniyle
doğrulamasız SSL bağlamı (önceki tur notuyla aynı ortam kısıtı); kaynaklar resmî NTRS / arXiv uçlarıdır.

| Dosya | `%PDF-` | pypdf sayfa | İlk sayfa (kısaltılmış) | sha256 inbox = staging |
|---|---|---|---|---:|
| stepniewski-rotary-wing-aerodynamics-vol1-1979.pdf | ✓ | 380 | "N79-22039 ROTARY-WING AERODYNAMICS - VOLUME I BASIC THEORIES OF ROTOR AERODYNAMICS (WITH APPLICATION TO HELICOPTERS) … Jan 79" (s.3: "NASA Contractor Report 3082 … W. Z. Stepniewski … NAS2-7007") | ✓ |
| keys-stepniewski-rotary-wing-aerodynamics-vol2-1979.pdf | ✓ | 243 | "NASA Contractor Report 3083 Rotary-Wing Aerodynamics Volume II - Performance Prediction of Helicopters C. N. Keys CONTRACT NAS2-7007 JANUARY 1979" | ✓ |
| nasa-tm-2021-learn-to-fly-adaptive-flight-control.pdf | ✓ | 22 | "NASA/TM–20210021941 A Learn-to-Fly Approach for Adaptively Tuning Flight Control Systems Jared A. Grauer Langley Research Center … October 2021" | ✓ |
| nasa-daidalus-detect-and-avoid-uas-2015.pdf | ✓ | 12 | "DAIDALUS: DETECT AND AVOID ALERTING LOGIC FOR UNMANNED SYSTEMS César Muñoz, Anthony Narkawicz, … NASA Langley Research Center" | ✓ |
| nasa-lpv-gain-scheduling-control-2002.pdf | ✓ | 10 | "AIAA 2002-4759 LPV Controller Interpolation for Improved Gain-Scheduling Control Performance Fen Wu … SungWan Kim … NASA Langley" | ✓ |
| nasa-rotorcraft-flight-dynamics-controls-2014.pdf | ✓ | 15 | "Presented at the 8th Australian Pacific Vertiflite Conference on Helicopter Technology and 3rd Asian-Australian Rotorcraft Forum (ARF), Melbourne, Australia, December 18-19, 2014…" (s.1: Theodore, Malpica, Lawrence — NTRS üst verisi) | ✓ |
| nasa-tp-sr71-stability-control-estimation-2002.pdf | ✓ | 96 | "NASA/TP-2002-210718 Stability and Control Estimation Flight Test Results for the SR-71 Aircraft With Externally Mounted Experiments Timothy R. Moes and Kenneth Iliff NASA Dryden Flight Research Center June 2002" | ✓ |
| nasa-tp-navigation-filter-best-practices-2025.pdf | ✓ | 176 | "NASA/TP–2018–219822/Revision Navigation Filter Best Practices Edited By J. Russell Carpenter … Christopher N. D'Souza … March 2025" | ✓ |
| arxiv-2005-09858-quadrotor-control-survey.pdf | ✓ | 14 | "A Comprehensive Survey of Control Strategies for Autonomous Quadrotors Jinho Kim, S. Andrew Gadsden, Stephen A. Wilkerson" | ✓ |
| arxiv-2011-11104-mpc-micro-aerial-vehicles-survey.pdf | ✓ | 8 | "arXiv:2011.11104v1 [cs.RO] 22 Nov 2020 Model Predictive Control for Micro Aerial Vehicles: A Survey Huan Nguyen, Mina Kamel, Kostas Alexis, Roland Siegwart" | ✓ |
| arxiv-2206-05596-neural-network-flight-control-systems.pdf | ✓ | 163 | "arXiv:2206.05596v2 [eess.SY] 14 Jun 2022 Neural Network-based Flight Control Systems: Present and Future Seyyed Ali Emami, Paolo Castaldi, Afshin Banazadeh" | ✓ |
| arxiv-1910-03558-kalman-filter-derivation-tutorial.pdf | ✓ | 32 | "A Step by Step Mathematical Derivation and Tutorial on Kalman Filters Hamed Masnadi-Shirazi … October 9, 2019" | ✓ |
| arxiv-2108-08462-l1-adaptive-learn-to-fly.pdf | ✓ | 34 | "L1 Adaptive Control with Switched Reference Models: Application to Learn-to-Fly Steven Snyder NASA Langley … Pan Zhao … Naira Hovakimyan" | ✓ |
| arxiv-2103-07820-uas-detect-and-avoid-control-allocation.pdf | ✓ | 30 | "Dynamic Control Allocation between Onboard and Delayed Remote Control for Unmanned Aircraft System Detect-and-Avoid Asma Tabassum, He Bai … Oklahoma State University" | ✓ |

Not: `pypdf` bazı NASA PDF'lerinde ("Multiple definitions in dictionary … /Length", "incorrect startxref
pointer (1)") uyarıları bastı; **hiçbiri açmayı/sayfa saymayı engellemedi** (14/14 açıldı). Listede
"sha256 inbox = staging" tümü ✓ (kopyalama sonrası yeniden hesaplandı). Ayrıntılı makine çıktısı:
`%TEMP%\ivmex\adaylar_ozet.json` ve `%TEMP%\ivmex\inbox_ozet.json` (geçici; bu rapor için kalıcı
değil).

---

## 4. `sources\manifest.yaml` güncellemesi

`D:\kovan\spaces\aero-control\sources\manifest.yaml` mevcut örnek kaydı korunarak (hiçbir satırı
bozulmadan) **14 yeni kayıt** eklendi: her biri `file, title, author, year, type, language, trust,
notes` alanlı (ör. `file: "stepniewski-rotary-wing-aerodynamics-vol1-1979.pdf"`, `trust: 5`, notta
NTRS ID + telif kodu + sayfa). YAML `yaml.safe_load` ile doğrulandı → **15 kayıt** (1 örnek + 14 yeni).
Dosya UTF-8, LF. Yeni dosya `sources/raw`'a değil **`inbox/`** içine kondu; `sources/raw` ve öğütülmüş
katmanlar (cleaned/index/outputs/eval) bu iş paketinde **değiştirilmedi**.

Kayıtların dosya adları `inbox\` içindeki adlarla birebir aynıdır; lead `kovan_grind.py` koşturunca
intake dosyaları `sources/raw/<aynı ad>.pdf` yaparak slug'ı dosya adından türetir
(`stepniewski-rotary-wing-aerodynamics-vol1-1979`, `arxiv-2005-09858-quadrotor-control-survey`, …).

---

## 5. Lead için sonraki adım (öğütücü komutu)

`inbox\` şu an **14 PDF** ile dolu (öğütülmemiş). Önerilen komut (ortam: `docs/grinder.md`):

```powershell
$env:PYTHONIOENCODING='utf-8'; $env:HF_HOME='D:/kovan/models/hf'; $env:HF_HUB_OFFLINE='1'; $env:TRANSFORMERS_OFFLINE='1'
$py  = "D:/kovan/.venv/Scripts/python.exe"
$RT  = "C:\Users\108097\Desktop\KOVAN_2.0TEST\knowledge_space\runtime"
$SP  = "D:\kovan\spaces\aero-control"

# Durum / kuyruk önizleme (koşmaz, dosya yazmaz):
& $py "$RT\scripts\kovan_grind.py" --space $SP --status

# Tek tur tam hat (inbox -> intake -> verify -> convert -> vector -> graph -> norm -> cards -> pack -> status):
& $py "$RT\scripts\kovan_grind.py" --space $SP --inbox "$SP\inbox" --once --workers 2
```

- Alternatif kademeli koşu: önce `--stages intake,verify,convert` ile kabul+dönüşüm (Stepniewski
  Cilt I 380 s + Cilt II 243 s taranmış PDF olduğu için marker/OCR süresi uzun olabilir), sonra
  `--stages vector,graph,norm,cards,pack,status`. Graf aşaması 14 yeni kitap için LLM'e bağlıdır
  (workers/checkpoint davranışı `docs/grinder.md` §6).
- `intake` dosyaları `inbox\`tan `sources/raw\`'a **taşır**; yani koşudan sonra `inbox\` boşalır.
- Beklenen slug'lar (dosya adlarından): `stepniewski-rotary-wing-aerodynamics-vol1-1979`,
  `keys-stepniewski-rotary-wing-aerodynamics-vol2-1979`, `nasa-tm-2021-learn-to-fly-adaptive-flight-control`,
  `nasa-daidalus-detect-and-avoid-uas-2015`, `nasa-lpv-gain-scheduling-control-2002`,
  `nasa-rotorcraft-flight-dynamics-controls-2014`, `nasa-tp-sr71-stability-control-estimation-2002`,
  `nasa-tp-navigation-filter-best-practices-2025`, `arxiv-2005-09858-quadrotor-control-survey`,
  `arxiv-2011-11104-mpc-micro-aerial-vehicles-survey`, `arxiv-2206-05596-neural-network-flight-control-systems`,
  `arxiv-1910-03558-kalman-filter-derivation-tutorial`, `arxiv-2108-08462-l1-adaptive-learn-to-fly`,
  `arxiv-2103-07820-uas-detect-and-avoid-control-allocation`.
- `aero-control` eval setine (`eval\questions.yaml`) bu turda **dokunulmadı**; yeni kitaplar
  öğütüldükten sonra bu başlıklardan yeni altın sorular (ör. Stepniewski rotor teorisi, DAIDALUS
  uyarı mantığı, LPV gain scheduling, learn-to-fly adaptif ayar) eklenebilir.

---

## 6. Elenen adaylar ve nedenler

### 6.1 Doğrulanan ama `inbox\`a eklenmeyen açık adaylar (12 sınırı / boyut tercihi)

| Aday (NTRS) | Başlık | Sayfa / boyut | Neden eklenmedi |
|---|---|---:|---|
| NTRS 19750010173 | Description and Flight Test Results of the NASA F-8 Digital Fly-by-Wire Control System (1975, NASA SP / konferans bildirileri derlemesi) | 200 s / 24,1 MB | Çok değerli bir fly-by-wire klasiği; ancak 24 MB + 200 sayfa ile "≤200 sayfa" hedefinin tam sınırında ve Görev 2 kotası (12) doldu. Doğrulandı (`%PDF-`, pypdf 200 s, `GOV_PUBLIC_USE_PERMITTED`); sonraki tur için güçlü yedek. |
| NTRS 19890006554 | Estimation of Longitudinal Stability and Control Derivatives for an Icing Research Aircraft From Flight Data (NASA TM-4099, 1989) | 24 s / 1,2 MB | İçerik uygun (uçuş verisinden S&C türevleri; adım-adım regresyon + maksimum olabilirlik) ama SR-71 TP (96 s) ile konu örtüşmesi nedeniyle kota dışı bırakıldı. Doğrulandı (`GOV_PUBLIC_USE_PERMITTED`). |
| NTRS 20180007018 | Intelligent UAS Sense-and-Avoid Utilizing Global Constraints (NASA Ames, 2014) | 8 s / 2,4 MB | İçerik uygun (UAS sense-and-avoid); DAIDALUS + arXiv:2103.07820 ile aynı konuyu iki kez kapsamamak için kota dışı. Doğrulandı (`PUBLIC_USE_PERMITTED`). |
| NTRS 20160007770 | Application of an ADS-B Sense and Avoid Algorithm (2016) | — | İndirilmedi/doğrulanmadı; DAIDALUS ile konu benzeri. |

### 6.2 Elenen kaynak türleri (kullanılmadı)

- **Korsan / izinsiz kopya siteleri:** Z-Library (Angelov kitabı), `aerocastle.wordpress.com`
  (Johnson *Helicopter Theory* taraması), `pamleads.unifatecie.edu.br/indeks.jsp/...` (Prouty PDF'i
  andıran şüpheli üniversite alan adı barındırması), genel dosya paylaşım siteleri (udrop vb.) —
  hiçbiri kaynak olarak **kullanılmadı**, dosya indirilmedi.
- **archive.org ödünç (lending/DRM) kopyaları:** Johnson *Helicopter Theory* (1980, 1994), Kailath
  *Linear Systems* (1980), Angelov *Sense and Avoid in UAS* (2012) — `access-restricted-item=true`;
  tam PDF indirme yok (yalnız ödünç okuma). Bu turda da açılabilir kopya çıkmadı.
- **Wiley / Torrossa / yayınevi satış sayfaları:** Angelov kitabı — paywall (€97.99 e-kitap;
  onlinelibrary 403); yalnız ön sayfalar/Index/chapter 01 örnek PDF'leri ücretsiz, tam kitap değil.
- **Google Books:** Johnson *Helicopter Theory* — kısmi önizleme; indirilebilir tam metin değil.
- **Ders izlenceleri / kaynakça PDF'leri:** Kailath *Linear Systems* atıfları (PTU, BUAA, ND,
  AICTE vb.) — kitabın kendisi değil, yalnız kaynakça; elendi.

---

## 7. Sınırlar ve riskler

- **Stepniewski ciltleri taranmış OCR PDF'lerdir** (380 s + 243 s, 13,5 + 12,4 MB): `marker_runner`
  dönüşümü diğer kitaplardan uzun sürebilir; sayfa işaretleri/OCR kalitesi kitaba göre değişebilir
  (öğütme sonrası `cleaned` kontrol edilmeli).
- **Lisans nüansı:** NASA NTRS kayıtları kamu malıdır (`GOV_PUBLIC_USE_PERMITTED` /
  `PUBLIC_USE_PERMITTED`). arXiv makalelerinden 2'si CC BY 4.0 (Emami vd.; Tabassum & Bai), diğer
  4'ü arXiv `nonexclusive-distrib 1.0` (ücretsiz açık erişim, ancak CC BY değil; ticari yeniden
  dağıtım öncesi yazarlardan/arXiv lisansından teyit gerekir). Bu turda korsan kaynak kullanılmadı.
- **Birebir eksik başlıklar hâlâ eksik:** Johnson *Helicopter Theory*, Prouty *Helicopter
  Performance, Stability, and Control*, Kailath *Linear Systems*, Angelov *Sense and Avoid in UAS*
  için yasal açık kopya yok; Stepniewski CR-3082/3083 ve DAIDALUS/arXiv DAA makaleleri kapsam
  alternatifidir, aynı kitap değildir.
- **İndirme doğrulaması:** TLS sertifika doğrulaması bu makinede kurumsal zincir nedeniyle kapalı
  yapıldı (önceki turdaki arXiv indirme notuyla aynı); dosyalar `%PDF-` + pypdf + başlık + sha256 ile
  doğrulandı. NTRS/arXiv uçları dışında ayna kullanılmadı.
- **`inbox\` durumu:** Dosyalar `inbox\`ta bekliyor, `sources/raw`'a taşınmadı; `space_explore books`
  hâlâ 46 kitap gösterir (normal). `aero-control` cleaned/index/outputs/eval bu iş paketinde
  değiştirilmedi; `kovan_grind.py` bu space üzerinde koşulmadı.
- **Tekrarlanabilirlik:** İndirme/doğrulama/kopyalama betikleri geçici klasörde tutuldu
  (`%TEMP%\ivmex\fetch_candidates.py`, `fetch_stepniewski.py`, `fetch_vol2_arxiv_lic.py`,
  `inbox_kur.py`, `manifest_ekle.py`); repoya yeni script eklenmedi. Kaynak URL'ler yukarıdaki
  tablolarda ve `sources\manifest.yaml` notlarında kayıtlıdır.

# Korpus Genişletme 2. Dalga — Açık Erişimli Kısa Eserler (İş Paketi B3)

**Tarih:** 2026-12-22 sabah · **Petek:** `D:\kovan\spaces\aero-control`
**Kapsam:** aero-control alanına içerik katan, açık lisanslı (NASA NTRS kamu malı / arXiv),
**KISA** yeni PDF'ler: **8–12 eser**, toplam **≤ 350 sayfa** (ortalama ≤ 35 s, tek doküman ≤ 60 s),
metin katmanlı, 0-byte/HTML/DRM'siz. Graf çıkarım yükü makul kalsın diye kısa eserler seçildi
(önceki dalga: `docs/korpus_genisletme.md`; öğütme dersi: `docs/korpus_ogutme_2026-12-21.md`).
**Teslim edilen:** `D:\kovan\spaces\aero-control\inbox\` içinde **12 PDF** (47,73 MB) —
**10 NASA NTRS** raporu/bildirisi + **2 arXiv** makalesi. Toplam **276 sayfa** (ort. 23,0 s;
en büyük 46 s, en küçük 10 s). Tümü `%PDF-` imzalı, `pypdf` ile açıldı (şifreli değil), ilk sayfa +
orta sayfa metni çıkarıldı, sha256 tekilleştirmesi yapıldı (mevcut `sources/raw` PDF'leriyle çakışma 0,
kendi aralarında çakışma 0). `inbox\` başka dosya içermiyor (önceki dalganın 14 PDF'i öğütülmüş,
`sources/raw\` içinde). `sources\manifest.yaml`'a 12 yeni kayıt eklendi (toplam 27 kayıt; eski 15
kayıt aynen korundu; `yaml.safe_load` OK). **Ağır işlem (grinder/marker/LLM/embedding) yapılmadı.**

---

## 1. `inbox\`a eklenen PDF'ler — tam tablo (12 dosya)

`sha256 (ilk 12)` = dosyanın sha256 özetinin ilk 12 hex karakteri. `NTRS` = NASA Technical Reports
Server. Tüm dosyalar düz ASCII adlı, UTF-8 belge. İndirme URL'leri resmî uçlardan:
`https://ntrs.nasa.gov/api/citations/<id>/downloads/<dosya>` ve `https://arxiv.org/pdf/<id>`.

| # | Dosya adı | Başlık | Yazar / kurum | Yıl | Tür | Lisans / açık erişim kanıtı | Sayfa | sha256 (ilk 12) | Metin katmanı | Domain alaka notu | Güven |
|---|---|---|---|---|---:|---|---|---:|---|---|---|---|---:|
| 1 | `nasa-adaptive-control-allocation-actuator-failures-2010.pdf` | Adaptive Control Allocation in the Presence of Actuator Failures | Liu, Y.; Crespo, L. G. (NASA Langley) | 2010 | report / AIAA GNC 2010 bildirisi | NTRS **20110009999**; telif kodu `PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20110009999/downloads/20110009999.pdf` | 20 | `e8914d7f65d2` | evet | **(a) Kontrol tahsisi + arıza toleransı:** etkinlik kaybı ve sabit büyüklüklü aktüatör arızaları altında adaptif kontrol tahsisi; ortak aktüatör gruplama, kapalı çevrim kararlılık/izleme kanıtı. | 4 |
| 2 | `nasa-robust-direction-preserving-control-allocation-2026.pdf` | Robust Direction-Preserving Control Allocation | Nakamura-Zimmerer, T.; Miller, L. J. (NASA Langley) | 2026 | report / AIAA SciTech 2026 bildirisi | NTRS **20250011126**; `GOV_PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20250011126/downloads/RDPCPpaperv4.pdf` | 18 | `ce6b23d97b55` | evet | **(a) Kontrol tahsisi:** parametrik model belirsizliği altında dayanıklı doğrusal kontrol tahsisi; yön koruyan kısıtla SOCP formülasyonu, F-18 HARV örneği, gerçek zamanlı çözüm. | 4 |
| 3 | `nasa-l1-adaptive-rohrs-counterexample-flight-2010.pdf` | Experimental Validation of L1 Adaptive Control: Rohrs' Counterexample in Flight | Xargay, E.; Hovakimyan, N.; Dobrokhodov, V.; Kaminer, I.; Kitsios, I.; Cao, C. | 2010 | report / AIAA GNC 2010 preprint | NTRS **20110016345**; `PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20110016345/downloads/20110016345.pdf` | 35 | `8bf733884a2a` | evet | **(a) L1 adaptif kontrol:** Rohrs karşı-örneği çerçevesiyle doğrulama; küçük bir UAV üzerinde HIL simülasyonu + uçuş testi; adaptif uçuş kontrolü doğrulama metodolojisi. | 4 |
| 4 | `nasa-sliding-mode-reconfigurable-flight-control-2002.pdf` | Sliding Mode Control Applied to Reconfigurable Flight Control Design | Hess, R. A.; Wells, S. R. (Univ. of California, Davis) | 2002 | report / araştırma bildirisi | NTRS **20020087011**; `GOV_PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20020087011/downloads/20020087011.pdf` | 46 | `f3c03b38fb73` | evet | **(f)+(a) Kayan kipli kontrol + yeniden yapılandırılabilir uçuş kontrolü:** asimptotik gözlemciler, kontrol "hedging", aktüatör dinamiği/gövde hasarı altında dayanıklılık; arıza toleranslı kontrol tasarımı. | 4 |
| 5 | `nasa-tm-107689-hypersonic-hinf-mu-synthesis-1992.pdf` | Hypersonic Vehicle Control Law Development Using H-infinity and mu-Synthesis | Gregory, I. M.; Chowdhry, R. S.; McMinn, J. D.; Shaughnessy, J. D. (NASA Langley) | 1992 | report / NASA TM-107689 (AIAA 1992) | NTRS **19930003880**; `GOV_PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/19930003880/downloads/19930003880.pdf` | 12 | `b8adb6ed8bc6` | evet | **(f) Klasik/ileri kontrol — H∞ ve μ-sentez uygulaması:** hipersonik araca ivme/irtifa performans ağırlıkları, belirsizlik modellemesi, H∞ ve μ-sentez ile kontrol yasası geliştirme. | 4 |
| 6 | `nasa-ingenuity-inflight-system-identification-2025.pdf` | In-flight System Identification of the Ingenuity Mars Helicopter | Ågren, T. S.; Ruan, A. W.; Malpica, C.; Withrow-Maser, S.; Meyn, L. (NASA Ames / Science and Technology Corp.) | 2025 | report / AIAA SciTech 2025 bildirisi | NTRS **20240014856**; `PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20240014856/downloads/1763_Aagren_Final_112024.pdf` | 23 | `3d523e0b28b8` | evet | **(c)+(h) Sistem tanılama + rotorcraft:** Ingenuity'nin 68. ve 69. uçuşlarında swashplate cyclic'e chirp girdileri; Direct Method ve Joint-Input-Output ile ileri uçuş kararlılık/kontrol türevleri; simülasyon modeliyle karşılaştırma. | 4 |
| 7 | `nasa-tm-2007-autonomous-soaring-uav-guidance-control.pdf` | Guidance and Control of an Autonomous Soaring UAV | Allen, M. J.; Lin, V. (NASA Dryden Flight Research Center) | 2007 | report / NASA/TM-2007-214611/REV1 | NTRS **20070022339**; `GOV_PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20070022339/downloads/20070022339.pdf` | 31 | `7cec65858918` | evet | **(d) Rüzgâr/termal/süzülüş:** termal (yükselen hava) tespiti, toplam enerji durumu ile otonom soaring dış-çevrim yönlendirme/kontrolü, motorglider UAV uçuş testi. | 4 |
| 8 | `nasa-utm-flight-test-multiple-bvlos-operations-2017.pdf` | Flight Test Evaluation of an Unmanned Aircraft System Traffic Management (UTM) Concept for Multiple Beyond-Visual-Line-of-Sight Operations | Johnson, M.; Jung, J.; Rios, J.; Mercer, J.; Homola, J.; Prevot, T. (NASA Ames) | 2017 | report / ATM2017 (12. USA/Europe ATM R&D Seminar) | NTRS **20170011344**; `GOV_PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20170011344/downloads/20170011344.pdf` | 10 | `8a8bd47769d4` | evet | **(e) UAV operasyonları — BVLOS / hava trafik entegrasyonu:** 5 günlük uçuş kampanyası, 11 hava aracı, eşzamanlı çoklu BVLOS misyonları, UTM konseptinin saha değerlendirmesi ve öneriler. | 4 |
| 9 | `nasa-tm-2015-ins-gps-integration-tutorial.pdf` | A Short Tutorial on Inertial Navigation System and Global Positioning System Integration | Smalling, K. M. (Northrop Grumman); Eure, K. W. (NASA Langley) | 2015 | report / NASA/TM-2015-218803 | NTRS **20150018921**; `PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20150018921/downloads/20150018921.pdf` | 22 | `e38b83c08ffc` | evet | **(b) Durum kestirimi/sensör füzyonu — GPS/INS:** ham ivmeölçer/manyetometre verisinden DCM ile tutum, dead reckoning, Kalman filtresi ile GPS güncellemesi; 2B uygulamalı eğitim. | 4 |
| 10 | `nasa-low-reynolds-airfoil-mars-helicopter-rotor-2018.pdf` | Low Reynolds Number Airfoil Evaluation for the Mars Helicopter Rotor | Koning, W. J. F.; Romander, E. A.; Johnson, W. (NASA Ames) | 2018 | report / AHS 74. Annual Forum bildirisi | NTRS **20180008702**; `PUBLIC_USE_PERMITTED`; `ntrs.nasa.gov/api/citations/20180008702/downloads/20180008702.pdf` | 17 | `347b40e3eb13` | evet | **(g)+(h) Kanat profili aerodinamiği + rotorcraft:** düşük Reynolds sayılı (Re ~ 10³–10⁴) kanat profili değerlendirmesi, laminar ayrılma, Mars Helikopteri rotoru için performans modeli. | 4 |
| 11 | `arxiv-1708-03852-vins-mono-visual-inertial-estimator.pdf` | VINS-Mono: A Robust and Versatile Monocular Visual-Inertial State Estimator | Qin, T.; Li, P.; Shen, S. (HKUST) | 2017 | article / IEEE T-RO 2018 (arXiv sürümü) | arXiv **1708.03852**; arXiv lisansı `nonexclusive-distrib 1.0` (açık erişim); `arxiv.org/pdf/1708.03852` | 17 | `1f44f92f057c` | evet | **(b) VIO:** monoküler kamera + düşük maliyetli IMU ile 6-DOF durum kestirimi; IMU ön-integrasyonu, başlatma, gevşek/bağlı optimizasyon, döngü kapatma, çevrimdışı/çevrimiçi haritalama. | 4 |
| 12 | `arxiv-1606-05830-slam-survey-robust-perception.pdf` | Past, Present, and Future of Simultaneous Localization and Mapping: Towards the Robust-Perception Age | Cadena, C.; Carlone, L.; Carrillo, H.; Latif, Y.; Scaramuzza, D.; Neira, J.; Reid, I.; Leonard, J. J. | 2016 | article (derleme) / IEEE T-RO 32(6):1309–1332 | arXiv **1606.05830**; arXiv lisansı `nonexclusive-distrib 1.0` (açık erişim); `arxiv.org/pdf/1606.05830` | 25 | `df97dd92e818` | evet | **(b) SLAM:** SLAM tanımı/tarihçesi, durum kestirimi, haritalama, belirsizlik, ölçeklenebilirlik ve açık problemler; VIO ile birlikte UAV lokalizasyonu için kavramsal çerçeve. | 4 |

**Yıl notu:** #11 VINS-Mono arXiv'te 2017 (v1), IEEE T-RO'da 2018'de yayınlandı (manifest yılı = 2017 arXiv).
#2 NTRS dağıtım tarihi 2026-01-12 (AIAA SciTech 2026). #6 NTRS dağıtım tarihi 2025-01-06 (AIAA SciTech 2025).

---

## 2. Toplam ve dağılım

| Ölçüt | Hedef | Gerçekleşen |
|---|---:|---:|
| Dosya sayısı | 8–12 | **12** |
| Toplam sayfa | ≤ 350 | **276** (ort. **23,0 s/kitap**) |
| Tek doküman sayfa | ≤ 60 | en büyük **46** (#4), en küçük **10** (#8) |
| Toplam boyut | — | **47,73 MB** (47.733.602 bayt) |
| Lisans | açık erişim | **10 NASA NTRS** (6 `GOV_PUBLIC_USE_PERMITTED` + 4 `PUBLIC_USE_PERMITTED`) + **2 arXiv** (`nonexclusive-distrib 1.0`) |
| Metin katmanı | ilk + orta sayfa okunabilir | 12/12 ✓ (pypdf; taranmış görüntü-only PDF yok) |

**İçerik boşluğu kapanışı (hedef (a)–(h)):**

| Boşluk | Bu dalgada eklenen eserler | Sayfa |
|---|---|---:|
| (a) Aktüatör arıza toleranslı kontrol, kontrol tahsisi, L1 | #1 adaptif kontrol tahsisi (aktüatör arızaları), #2 dayanıklı kontrol tahsisi, #3 L1 adaptif (Rohrs uçuş doğrulaması), #4 sliding mode + yeniden yapılandırılabilir kontrol | 119 |
| (b) Durum kestirimi / sensör füzyonu: GPS/INS, VIO, SLAM | #9 INS/GPS Kalman entegrasyonu eğitimi, #11 VINS-Mono (VIO), #12 SLAM derlemesi | 64 |
| (c) Sistem tanılama (uçuş) | #6 Ingenuity uçuş-içi sistem tanılama | 23 |
| (d) Rüzgâr / termal / süzülüş | #7 otonom soaring UAV (termal tespiti, enerji durumu) | 31 |
| (e) UAV operasyonları: BVLOS / hava trafiği entegrasyonu | #8 çoklu BVLOS UTM uçuş testi | 10 |
| (f) Klasik/ileri kontrol: H∞/μ, sliding mode | #5 H∞ ve μ-sentez (TM-107689), #4 sliding mode | 58 |
| (g) Aerodinamik: kanat profili tasarımı/değerlendirmesi | #10 düşük Reynolds sayılı kanat profili (Mars Heli rotoru) | 17 |
| (h) Helikopter / rotorcraft | #6 Ingenuity (rotorcraft sistem tanılama), #10 Mars Heli rotoru kanat profili | (aynı) |

---

## 3. Doğrulama (indirme sonrası, dosya başına)

Yöntem: (1) ilk baytlarda `%PDF-` imzası; (2) `pypdf.PdfReader` ile açma + `len(pages)` +
`is_encrypted` kontrolü (hepsi `False`); (3) ilk sayfa metninden başlık/yazar okuma; (4) orta sayfa
(`s. n//2`) ve **tüm sayfaların** metin uzunluğu (metin katmanı testi; `<40` karakter = "boş sayfa");
(5) sha256 → `aero-control\sources\raw\**\*.pdf` (57 kabul PDF'i + `rejected/` alt klasörü; doğrulama
sırasında 83–103 PDF — `rejected/` başka süreçlerce de değişebiliyor) ile ve staging içinde kendi
aralarında karşılaştırma (çakışma **0**, kendi aralarında kopya **0**);
(6) `inbox\` kopyasının sha256'sının staging dosyasıyla aynı olduğunun doğrulanması (12/12 ✓).
İndirme: Python `urllib` + kurumsal sertifika zinciri nedeniyle doğrulamasız SSL bağlamı (önceki
tur notuyla aynı ortam kısıtı); kaynaklar yalnızca resmî **ntrs.nasa.gov** ve **arxiv.org** uçları
(arXiv API `429` verdiği için arXiv aramasında `arxiv.org/search` HTML sayfası kullanıldı).

| Dosya | `%PDF-` | pypdf sayfa | İlk sayfa (kısaltılmış) | t0 / tmid / medyan kar | Boş sayfa | sha256 inbox = staging |
|---|---|---:|---|---|---:|---:|
| nasa-adaptive-control-allocation-actuator-failures-2010.pdf | ✓ | 20 | "Adaptive Control Allocation in the Presence of Actuator Failures — Yu Liu and Luis G. Crespo … In this paper, a novel adaptive control allocation framework is proposed." | 4240 / 3757 / 3057 | 0 | ✓ |
| nasa-robust-direction-preserving-control-allocation-2026.pdf | ✓ | 18 | "Robust Direction-Preserving Control Allocation — Tenavi Nakamura-Zimmerer and Luke J. Miller, NASA's Langley Research Center … This paper investigates robust linear control allocation…" | 2608 / 3363 / 2513 | 0 | ✓ |
| nasa-l1-adaptive-rohrs-counterexample-flight-2010.pdf | ✓ | 35 | "Experimental Validation of L1 Adaptive Control: Rohrs' Counterexample in Flight — Enric Xargay (UIUC), Vladimir Dobrokhodov (NPS) …" | 2838 / 2779 / 2754 | 0 | ✓ |
| nasa-sliding-mode-reconfigurable-flight-control-2002.pdf | ✓ | 46 | "Sliding Mode Control Applied to Reconfigurable Flight Control Design — R. A. Hess, S. R. Wells, Dept. of Mechanical and Aeronautical Engineering, Univ. of California, Davis" (başlık sayfasında hafif OCR gürültüsü) | 1438 / 1829 / 1093 | 0 | ✓ |
| nasa-tm-107689-hypersonic-hinf-mu-synthesis-1992.pdf | ✓ | 12 | "NASA Technical Memorandum 107689 — Hypersonic Vehicle Control Law Development Using H∞ and μ-Synthesis — Irene M. Gregory, Rajiv S. Chowdhry, John D. McMinn, John D. Shaughnessy — October 1992" | 406 / 2158 / 3552 | 1 | ✓ |
| nasa-ingenuity-inflight-system-identification-2025.pdf | ✓ | 23 | "In-flight System Identification of the Ingenuity Mars Helicopter — Tove S. Ågren, Allen W. Ruan (Science and Technology Corp., NASA Ames) …" | 2694 / 1648 / 2366 | 0 | ✓ |
| nasa-tm-2007-autonomous-soaring-uav-guidance-control.pdf | ✓ | 31 | "NASA/TM-2007-214611/REV1 — Guidance and Control of an Autonomous Soaring UAV — Michael J. Allen, Victor Lin, NASA Dryden Flight Research Center, April 2007" | 173 / 1441 / 1556 | 0 | ✓ |
| nasa-utm-flight-test-multiple-bvlos-operations-2017.pdf | ✓ | 10 | "Twelfth USA/Europe Air Traffic Management Research and Development Seminar (ATM2017) — Flight Test Evaluation of an Unmanned Aircraft System Traffic Management (UTM) Concept for Multiple Beyond-Visual-Line-of-Sight Operations" | 5514 / 7293 / 6063 | 0 | ✓ |
| nasa-tm-2015-ins-gps-integration-tutorial.pdf | ✓ | 22 | "September 2015 — NASA/TM–2015-218803 — A Short Tutorial on Inertial Navigation System and Global Positioning System Integration — Kyle M. Smalling (Northrop Grumman), Kenneth W. Eure (Langley)" | 364 / 857 / 1724 | 0 | ✓ |
| nasa-low-reynolds-airfoil-mars-helicopter-rotor-2018.pdf | ✓ | 17 | "Low Reynolds Number Airfoil Evaluation for the Mars Helicopter Rotor — Witold J. F. Koning, Ethan A. Romander, Wayne Johnson (NASA Ames)" | 2939 / 3169 / 3868 | 1 | ✓ |
| arxiv-1708-03852-vins-mono-visual-inertial-estimator.pdf | ✓ | 17 | "VINS-Mono: A Robust and Versatile Monocular Visual-Inertial State Estimator — Tong Qin, Peiliang Li, and Shaojie Shen" | 4618 / 5348 / 4618 | 0 | ✓ |
| arxiv-1606-05830-slam-survey-robust-perception.pdf | ✓ | 25 | "This paper has been accepted for publication in IEEE Transactions on Robotics. DOI: 10.1109/TRO.2016.2624754 … C. Cadena, L. Carlone, …" | 904 / 6289 / 6744 | 0 | ✓ |

Notlar: `t0 / tmid / medyan kar` = ilk sayfa / orta sayfa / tüm sayfaların medyanı `pypdf` metin
karakter sayısı. Kapak sayfaları kısa olduğundan t0 bazı NASA TM'lerinde düşüktür (173–450 kar);
orta sayfalar ve medyan yüksektir (857–7293 kar). "Boş sayfa": TM-107689'da 1 (şekil/arka sayfa),
Mars airfoil makalesinde 1 (tam sayfa grafik) — metin katmanı açısından sorun değil, OCR
gerektirmiyor. `pypdf` bazı NASA PDF'lerinde ("Multiple definitions in dictionary … /Length",
"incorrect startxref pointer") uyarıları bastı; **hiçbiri açmayı/sayfa saymayı engellemedi**
(12/12 açıldı). Ayrıntılı makine çıktısı geçici klasörde: `%TEMP%\ivmex\b3\verify.json`,
`%TEMP%\ivmex\b3\final.json` (bu rapor için kalıcı değil; özet bu tabloda ve manifestte).

---

## 4. `sources\manifest.yaml` güncellemesi

`D:\kovan\spaces\aero-control\sources\manifest.yaml` mevcut 15 kaydı (1 örnek + A3'ün 14 kaydı)
**hiçbir satırı değiştirilmeden** korundu; dosyanın sonuna `# --- 2026-12-22 B3 ...` başlığıyla
**12 yeni kayıt** eklendi. Her kayıt `file, title, author, year, type, language, trust, notes`
alanlı (NTRS ID + telif kodu + sayfa notta). `yaml.safe_load` doğrulaması:

- kayıt sayısı **27** (15 eski + 12 yeni), tip `list`, dosya adları tekil;
- eski 15 kaydın dosya adları ilk 15 sırada **birebir aynı**;
- `inbox\` içindeki 12 PDF adı ↔ manifestteki 12 yeni `file` adı **birebir eşleşiyor** (eksik/fazla 0);
- dosya UTF-8 (BOM yok), satır sonları LF (CRLF 0); yeni kayıtların tamamında 8 alan mevcut.

Yeni dosya `sources/raw`'a değil **`inbox/`** içine kondu; `sources/raw`, `cleaned`, `index`,
`outputs`, `eval` bu iş paketinde **değiştirilmedi**. Lead `kovan_grind.py` koşturunca intake
dosyaları `sources/raw/<aynı ad>.pdf` yapar ve slug'ı dosya adından türetir:

`nasa-adaptive-control-allocation-actuator-failures-2010`, `nasa-robust-direction-preserving-control-allocation-2026`,
`nasa-l1-adaptive-rohrs-counterexample-flight-2010`, `nasa-sliding-mode-reconfigurable-flight-control-2002`,
`nasa-tm-107689-hypersonic-hinf-mu-synthesis-1992`, `nasa-ingenuity-inflight-system-identification-2025`,
`nasa-tm-2007-autonomous-soaring-uav-guidance-control`, `nasa-utm-flight-test-multiple-bvlos-operations-2017`,
`nasa-tm-2015-ins-gps-integration-tutorial`, `nasa-low-reynolds-airfoil-mars-helicopter-rotor-2018`,
`arxiv-1708-03852-vins-mono-visual-inertial-estimator`, `arxiv-1606-05830-slam-survey-robust-perception`.

---

## 5. Lead için sonraki adım (öğütücü komutu ve beklenti)

`inbox\` şu an **yalnızca bu 12 PDF** ile dolu (önceki dalganın 14 PDF'i zaten `sources/raw`'da ve
öğütülmüş; `cleaned` 60 kitap). Önerilen komut (ortam: `docs/grinder.md`):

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

- Alternatif kademeli koşu: önce `--stages intake,verify,convert` (hızlı kabul + dönüşüm; 12 PDF,
  276 s, hepsi metin katmanlı → marker native çıkarım hızlı olmalı), sonra
  `--stages vector,graph,norm,cards,pack,status`.
- `intake` dosyaları `inbox\`tan `sources/raw\`'a **taşır**; koşudan sonra `inbox\` boşalır
  (60 → **72 kitap** beklenir).
- **Chunk tahmini:** lead formülüyle 276 s × 1,5 ≈ **414 chunk**. Önceki dalganın gözlenen oranı
  ~0,7–1,0 chunk/sayfa idi (ör. 22 s NASA TM → 15 chunk; 34 s arXiv → 32 chunk; 176 s TP → 146 chunk);
  bu oranla gerçekleşme ~**200–280 chunk** olabilir. Kitaplara göre kaba tahmin (×1,5):
  #1 30, #2 27, #3 53, #4 69, #5 18, #6 35, #7 47, #8 15, #9 33, #10 26, #11 26, #12 38.
- **Süre tahmini (yalnız graf çıkarımı; ~6–8 sn/worker/chunk):**
  414 chunk → tek worker **41–55 dk**, 2 worker **21–28 dk**, 4 worker **10–14 dk**.
  Önceki dalga deneyimine göre ~%15–20 başarısız batch/retry payı eklenirse: tek worker **~50–66 dk**,
  2 worker **~25–33 dk**, 4 worker **~12–17 dk** (200–280 chunk gerçekleşirse tek worker ~20–37 dk,
  2 worker ~10–19 dk). `convert`/`vector`/`norm`/`cards`/`pack` toplamı (~5–7 dk) bunun üzerine eklenir;
  kartlar birkaç dakika sürer. `graph` aşaması LLM'e bağlıdır (checkpoint/retry davranışı `docs/grinder.md` §6).
- Bu turda `aero-control` eval setine (`eval\questions.yaml`) **dokunulmadı**; yeni kitaplar
  öğütüldükten sonra ör. kontrol tahsisi (SOCP/yön koruyan), L1 Rohrs uçuş doğrulaması, H∞/μ-sentez
  (TM-107689), Ingenuity sistem tanılama, otonom soaring/termal tespiti, BVLOS UTM uçuş testi,
  INS/GPS Kalman eğitimi, VINS-Mono, SLAM derlemesi başlıklarından altın sorular eklenebilir.

---

## 6. Elenen adaylar ve nedenler

### 6.1 İndirilen + doğrulanan, ancak `inbox\`a alınmayan açık adaylar (12 yedek)

Hepsi `%PDF-`, `pypdf` ile açıldı, metin katmanı ve sha256 doğrulandı (staging'de duruyor; `inbox`'a
konmadı, manifest'e eklenmedi). İhtiyaç halinde takas edilebilir; dosya adları staging adlarıdır.

| Aday dosyası (staging) | NTRS / başlık | Sayfa | sha256 (ilk 12) | Metin (medyan kar / boş s.) | Neden alınmadı |
|---|---|---:|---|---|---|
| `nasa-optimal-control-prediction-control-allocation-2018.pdf` | 20200002585 — Optimal Control Prediction Method for Control Allocation (Acheson, NASA Langley, 2018) `GOV_PUBLIC_USE_PERMITTED` | 28 | `4b1284084027` | 2740 / 0 | Kontrol tahsisi konusunda #1 ve #2 ile örtüşme + 12 kayıt kotası; güçlü yedek. |
| `nasa-octocopter-hover-system-identification-2025.pdf` | 20250010439 — System Identification of an Octocopter in Hover using Full-Harmonic Orthogonal Multisine Inputs (Matt & Altamirano, NASA Langley; J. Aircraft kabul edilmiş makale, 2026) `GOV_PUBLIC_USE_PERMITTED` | 42 | `1e5298857065` | 2358 / 0 | 42 s ile toplam/kota bütçesini zorluyor; sistem tanılama boşluğu #6 (Ingenuity) ile kapatıldı; yedek. |
| `nasa-evtol-system-identification-simulated-flight-2022.pdf` | 20210024304 — System Identification for eVTOL Aircraft Using Simulated Flight Data (Simmons, NASA Langley, 2022) `GOV_PUBLIC_USE_PERMITTED` | 22 | `edc39cc4f422` | 2918 / 0 | 12 kayıt kotası; #6 ile aynı boşluk (sistem tanılama); yedek. |
| `nasa-tm-stable-hinf-controller-longitudinal-aircraft-1995.pdf` | 19950016537 — Stable H(infinity) Controller Design for the Longitudinal Dynamics of an Aircraft (NASA TM-106847; Ozbay & Garg, 1995) `GOV_PUBLIC_USE_PERMITTED` | 56 | `14f24010c99a` | 644 / 3 | 56 s (sınırda) + eski OCR metni gürültülü (medyan 644 kar, 3 boş sayfa); H∞/μ için 12 s'lik TM-107689 tercih edildi; alternatif. |
| `nasa-hypersonic-hinf-mu-synthesis-control-1993.pdf` | 19940020622 — Hypersonic Vehicle Control Law Development Using H(infinity) and mu-synthesis (1993 NASA LaRC Workshop **sunum slaytları**) `GOV_PUBLIC_USE_PERMITTED` | 16 | `8e73a325630e` | 813 / 0 | Slayt formatı (parçalı metin, "previous slides"); aynı içeriğin hakemli TM/bildiri sürümü olan 19930003880 (TM-107689, 12 s) alındı. |
| `nasa-designing-for-damage-sliding-mode-control-2002.pdf` | 20020077985 — Designing for Damage: Robust Flight Control Design using Sliding Mode Techniques (Vetter, Wells, Hess vd., UC Davis, 2002) `GOV_PUBLIC_USE_PERMITTED` | 50 | `51c161bbd0b1` | 477 / 1 | 50 s + ağır OCR gürültüsü (medyan 477 kar, kapak OCR'ı bozuk); sliding mode için #4 (Hess & Wells, 46 s) tercih edildi. |
| `nasa-tm-low-order-equivalent-system-identification-2000.pdf` | 20000085030 — Identification of Low Order Equivalent System Models From Flight Test Data (NASA/TM-2000-210117; Morelli, NASA Langley) `GOV_PUBLIC_USE_PERMITTED` | 69 | `6a022eec30ce` | 1511 / 0 | **69 s > 60 s** tek doküman sınırı; elendi. |
| `nasa-preliminary-airfoil-design-low-reynolds-2022.pdf` | 20220006782 — Preliminary Airfoil Design for Low Reynolds Numbers (Koning vd., NASA Ames, 2022) `PUBLIC_USE_PERMITTED` | 16 | `3bab1e43ca78` | 3910 / 0 | #10 (Mars Heli rotoru kanat profili) ile konu örtüşmesi + kota; yedek. |
| `nasa-nonlinear-dynamic-inversion-control-2010.pdf` | 20110008197 — Success Stories in Control: Nonlinear Dynamic Inversion Control (NASA, 2010) `GOV_PUBLIC_USE_PERMITTED` | 4 | `0ad8239d839d` | 782 / 2 | 4 sayfalık tanıtım özeti; 4 sayfanın 2'si boş metin — graf için çok ince; elendi. |
| `nasa-rotorcraft-handling-qualities-conceptual-design-2014.pdf` | 20140013447 — Incorporating Handling Qualities Analysis into Rotorcraft Conceptual Design (Lawrence, 2014) `PUBLIC_USE_PERMITTED` | 23 | `12290a8148a1` | 3506 / 0 | Kota; rotorcraft boşluğu #6 ve #10 ile desteklendi; güçlü yedek. |
| `nasa-output-feedback-mmrac-backstepping-2014.pdf` | 20140011532 — Output Feedback M-MRAC Backstepping With Aerospace Applications (Stepanyan & Krishnakumar, 2014) `PUBLIC_USE_PERMITTED` | 14 | `11f92bd45537` | 2382 / 0 | Kota; backstepping konusu #4/#5 ile kısmen kapsandı; yedek. |
| `nasa-utm-national-campaign-2-2018.pdf` | 20180000682 — Unmanned Aircraft Systems (UAS) Traffic Management (UTM) National Campaign II (Aweiss vd., NASA Ames, 2018) `PUBLIC_USE_PERMITTED` | 16 | `acb06c887047` | 2976 / 0 | Kota + #8 (BVLOS UTM uçuş testi) ile örtüşme; yedek. |

### 6.2 Arama düzeyinde elenenler / bu turda indirilmeyenler

- **Önceki dalganın kapattığı başlıklar:** Johnson *Helicopter Theory*, Prouty *Helicopter
  Performance, Stability, and Control*, Kailath *Linear Systems*, Angelov *Sense and Avoid in UAS*
  için yasal açık tam kopya yokluğu önceki raporda belgelendi; talimat gereği **tekrar aranmadı**.
- **Önceki dalganın yedekleri:** NTRS 19750010173 (NASA F-8 Digital Fly-by-Wire, 200 s / 24,1 MB)
  ve NTRS 19890006554 (Icing Research Aircraft S&C türevleri, 24 s) bu dalgada da alınmadı:
  F-8 200 s ile 60 s sınırının çok üzerinde; Icing raporu (24 s) kısa olsa da (c) boşluğu #6 ile
  kapatıldığı ve 12 kayıt kotası dolduğu için listede yok.
- **arXiv tarama düzeyi (indirilmedi/doğrulanmadı):** "A Review of Control Algorithms for Autonomous
  Quadrotors" (arXiv:1602.02622, 10 s) — önceki dalgadaki quadrotor kontrol derlemesiyle (arXiv:2005.09858)
  örtüşüyor; "Robust Adaptive Sliding-Mode Control for Damaged Fixed-Wing UAVs" (arXiv:2602.17504, 8 s,
  ICUAS 2026) — çok yeni, lisansı doğrulanmadı, NASA klasikleri tercih edildi; arXiv:2506.14195
  (backstepping-tabanlı sliding mode) — yazar yorumu "derivation error" içerdiğini belirtiyor;
  arXiv:2603.17443 (H∞ gust load alleviation, 11 s, Aralık 2026) — hakem süreci belirsiz, çok yeni.
  arXiv API (`export.arxiv.org`) bu makinede `429/Timeout` verdi; arama `arxiv.org/search` HTML ile
  yapıldı, seçilen iki makalenin lisansı `arxiv.org/abs/...` sayfasından okundu
  (`nonexclusive-distrib 1.0`).
- **Korsan/izinsiz kaynaklar:** libgen, sci-hub, Z-Library, şüpheli dosya paylaşım siteleri bu turda
  da **hiç kullanılmadı**; yalnızca NTRS ve arXiv resmî uçlarından indirildi.

---

## 7. Sınırlar ve riskler

- **Eski OCR metinli NASA PDF'leri:** #4 (Hess & Wells, 2002) ve #5 (TM-107689, 1992) eski NTRS
  PDF'leridir; metin katmanı vardır (pypdf ilk/orta sayfadan metin çıkarır, OCR adımı gerekmez) ancak
  OCR/aritmetik gürültüsü içerir (ör. #4 başlık sayfasında "t oi o", #5 kapakta "Hoo and _-Synthesis";
  #5'in 12 sayfasından 1'i, #10'un 17 sayfasından 1'i görsel/boş metin). Graf çıkarımında matematik
  sembolleri/şekiller etrafında daha az veya bozuk varlık üretilebilir; `cleaned` çıktısı öğütme
  sonrası gözle kontrol edilmeli.
- **arXiv lisansı:** #11 ve #12 `nonexclusive-distrib 1.0` (ücretsiz açık erişim, CC BY değil);
  ticari yeniden dağıtım öncesi yazarlardan/arXiv'dan teyit gerekir (önceki dalgadaki 4 arXiv kaydıyla
  aynı durum). Her ikisi de IEEE T-RO'ya kabul edilmiş arXiv sürümleridir.
- **NASA telif kodları:** 10 NTRS kaydının 6'sı `GOV_PUBLIC_USE_PERMITTED`, 4'ü `PUBLIC_USE_PERMITTED`;
  NTRS üst verisinde `containsThirdPartyMaterial: false` (üçüncü taraf telif içermediği beyanı).
  Bunlar açık kaynak lisansı değil, NASA'nın kamu kullanımına izin veren telif kodu değerlendirmesidir.
- **Tazelik:** #2 AIAA SciTech 2026 bildirisi (NTRS dağıtım 2026-01-12) ve #6 AIAA SciTech 2025
  bildirisi (2025-01-06) yeni eserlerdir; hakem süreci konferans bildirisi düzeyindedir.
- **İndirme doğrulaması:** TLS sertifika doğrulaması bu makinede kurumsal zincir nedeniyle kapalı
  yapıldı (önceki tur notuyla aynı); yalnızca `ntrs.nasa.gov` ve `arxiv.org` uçları kullanıldı;
  dosyalar `%PDF-` + pypdf + başlık + metin katmanı + sha256 + inbox=staging eşitliği ile doğrulandı.
- **`inbox\` durumu:** 12 PDF `inbox\`ta bekliyor, `sources/raw`'a taşınmadı, öğütülmedi;
  `space_explore` hâlâ **60 kitap** gösterir (normal). `cleaned/index/outputs/eval` değiştirilmedi;
  `kovan_grind.py` bu space üzerinde bu iş paketinde koşulmadı. `inbox\`ta bu 12 dosya dışında
  dosya yok; lead koşusunda intake yalnızca bunları alır.
- **Kota/bütçe:** 12/12 dosya, 276/350 sayfa (74 s sayfa boşluğu var ama dosya sayısı sınırı dolu).
  Farklı bir tercih için §6.1'deki yedekler (ör. TM-106847 56 s, rotorcraft handling qualities 23 s,
  eVTOL sysID 22 s, backstepping 14 s) aynı inbox/manifest düzenine eklenebilir; eklenirse
  `inbox\`ta 12'den fazla dosya olacağından manifest ve bu raporun güncellenmesi gerekir.
- **Tekrarlanabilirlik:** İndirme/doğrulama/kopyalama betikleri geçici klasörde tutuldu
  (`%TEMP%\ivmex\b3\`: `fetch.py`, `fetch2.py`, `verify.py`, `finalize.py`, `check_manifest.py`,
  `ntrs_batch.py`, `ntrs_get.py`, `arxiv_html.py`, `arxiv_abs.py`); repoya yeni script eklenmedi.
  Kaynak URL'ler ve NTRS ID'leri tabloda ve `sources\manifest.yaml` notlarında kayıtlıdır.

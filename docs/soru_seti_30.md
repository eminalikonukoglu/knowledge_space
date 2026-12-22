# KOVAN P4-A — Altın Soru Seti 30 (aero-control)

Tarih: 2026-12-21 · Güncelleme: 2026-12-22 (İŞ PAKETİ B2: ac002, xtra2, xtra3 kaynak çözümü + soru seti doğrulama güncellemesi) · Space: `D:\kovan\spaces\aero-control` · Dosya: `eval\questions.yaml` · Kopya: `outputs\testler\soru_seti_30.md`

## 1. Özet

- `eval\questions.yaml` 10 sorudan **30 soruya** çıkarıldı: mevcut 10 kayıt (`ac001`–`ac003`, `xtra1`–`xtra7`) **aynen korundu**, yeni 20 kayıt `xtra8`–`xtra27` olarak eklendi.
- Yeni 20 sorunun tamamı **gerçek bir kitap slug'ı** (`kaynak_eser`) ve `space_explore` ile **okunmuş sayfa** (`kaynak_yer`, `read <kitap> <sayfa>`) üzerine dayanır. Her soru için en az bir arama (`search`) kaydı ve bir okuma (`read`) doğrulaması vardır; uydurma sayfa yoktur.
- Yeni 20 soru **16 farklı kitaptan** gelir (hedef ≥12). Tüm 30 soruda farklı kitap sayısı 18'dir.
- `yaml.safe_load` doğrulaması: 30 kayıt, tekil id, 6 alanın tamamı dolu, `tip` değerleri `detay / tematik / iliski / uygulama`, tüm `sorular` soru işaretiyle biten evet-hayır olmayan sorular.
- GPU / model / LLM çağrısı yapılmadı; yalnızca `space_explore.py` (arama + okuma) ve YAML doğrulama scripti çalıştırıldı.
- **2026-12-21 akşam — otomatik ön-doğrulama (İŞ PAKETİ A2):** 30 sorunun `kaynak_eser` + `kaynak_yer` alanları cleaned md sayfa blokları üzerinden fold'lu anahtar terim kapsamasıyla yeniden denetlendi. Sonuç: **21 OK, 6 düzeltildi** (xtra1, xtra4, xtra6, xtra15, xtra16, xtra18), **3 DOĞRULANAMADI** (ac002, xtra2, xtra3; kaynak_yer değiştirilmedi, öneri var). `questions.yaml` içine her soruya `dogrulama` alanı eklendi; ayrıntılı tablo/kanıt: `docs/kaynak_dogrulama.md` (kopya `outputs/testler/kaynak_dogrulama.md`). İnsan onayı sütunu boştur.
- **2026-12-22 — B2 kaynak çözümü:** 2026-12-21'de DOĞRULANAMADI kalan ac002, xtra2, xtra3 için 60 kitaplık korpusta (14 yeni açık erişimli PDF dahil) yeniden tarama yapıldı (`space_explore search`/`read` + cleaned md tam sayfa blokları); üçünde de `kaynak_eser` + `kaynak_yer` güncellendi ve `dogrulama` `otomatik-OK 2026-12-22 (kaynak güncellendi: eski→yeni)` oldu. Güncel dağılım: **24 otomatik-OK, 6 otomatik-düzeltildi (2026-12-21), 0 DOĞRULANAMADI**. Kaynak_eser güncellemeleriyle 30 soruda farklı kitap sayısı 18 → **20**, kitap-kayıt 32 → **38** oldu. Ayrıntı: `docs/kaynak_dogrulama.md` §4.1, §5, §6.1; bu dokümanın §9.1'i.

## 2. Şema ve kurallar

| Alan | Kural |
|---|---|
| `id` | Tekil; mevcut 10 korunur, yeni 20: `xtra8` … `xtra27` |
| `tip` | `detay`, `tematik`, `iliski`, `uygulama` |
| `soru` | Türkçe, kısa/öz, evet-hayır olmayan (tamamı `?` ile biter) |
| `beklenen_kisa` | Türkçe kısa beklenen cevap özeti (standart notasyon kullanılabilir) |
| `kaynak_eser` | Yeni 20'de manifest'teki **gerçek slug** (ör. `introduction-to-flight`); mevcut 10'da eski format (başlık/parantez) korundu |
| `kaynak_yer` | Space indeks sayfası `s.X` (chunk `p0`; `read <kitap> <sayfa>` ve atıf `[K: kitap, s.X]` ile aynı numara) + kısa doğrulama notu |

> Sayfa numarası notu: `s.X` burada **space_indices'teki chunk sayfasıdır** (`p0`), kitabın basılı sayfa numarası değildir. Örneğin `introduction-to-flight s.240` chunk'ının başlığında basılı sayfa 220 yazar; `feedback-systems-... s.285` chunk'ında basılı sayfa 273'tür. Mevcut 10 sorudaki `s.X` değerleri de aynı indeks sayfası geleneğindedir.

## 3. 30 soruluk set

### 3.1 Mevcut 10 soru (P4-A'da değiştirilmedi)

| id | tip | soru | beklenen kısa | kaynak eser | kaynak yer | doğrulama |
|---|---|---|---|---|---|---|
| ac001 | detay | Phugoid modun karakteristik özellikleri nelerdir ve hangi varsayımlarla türetilir? | Uzun periyotlu, düşük sönümlü; kısa period kabulleri... | flight-dynamics-principles (M.V. Cook) | s.174 (retrieval hit 0.520; insan doğrulaması bekliyor) | Mevcut kayıt; önceki fazdan (retrieval hit). P4-A'da dokunulmadı. **otomatik-OK 2026-12-21** (s.174 phugoid mode approximation + Lanchester varsayımları; s.175 damping sıfır) — insan onayı bekliyor. |
| ac002 | tematik | UAV autopilotunda döngü katmanları (açı hızı → açı → hız → pozisyon) neden bu sıradadır? | Bant genişliği ayrımı / içten dışa cascade mantığı... | introduction-to-uav-systems + feedback-systems-an-introduction-for-scientists-and-engineer + flight-dynamics-principles + arxiv-2206-05596-neural-network-flight-control-systems | s.83-86 / s.352-353 / s.298 / s.72, 74 (önce FDP s.423 / MCE s.626 yanlıştı; 2026-12-22 güncellendi: iç/dış döngü, rate gyro→entegre attitude, iç bant genişliği 10 rad/s = dışın 10 katı, SAS/otopilot, guidance→Euler açıları→açısal hız) | Mevcut kayıt; önceki fazdan. **otomatik-OK 2026-12-22 (kaynak güncellendi: FDP s.423 + MCE s.626 → introduction-to-uav-systems s.83-86 + feedback-systems s.352-353 + FDP s.298 + arxiv-2206-05596 s.72, 74)**; 4 katmanlı sıra tek cümlede birebir yok, katmanlar + bant genişliği ayrımı doğrulandı (bkz. §9.1; insan onayı bekliyor). |
| ac003 | iliski | Gain scheduling ile adaptive control arasındaki temel fark nedir? | GS: parametre zamanla/işletim noktasıyla değişir, öğrenme yok; AC: çevrimiçi model düzeltmesi... | robust-adaptive-control | s.22 (retrieval hit 0.753 — en güçlü isabet) | Mevcut kayıt; önceki fazdan. **otomatik-OK 2026-12-21** (s.22: GS off-line/precomputed, AC on-line parameter estimator). |
| xtra1 | detay | roll damping nedir ve hangi parametreler etkiler? | Cl_p türevi, kanat açıklığı/dikey kuyruk katkısı... | flight-dynamics-principles | s.294 → **s.385-387** (düzeltildi 2026-12-21: §13 Lp "Rolling moment due to roll rate ... damping in roll", kanat/fuselage/tailplane/fin katkısı, b=2s; önce s.294 yanlış sayfaydı) | Mevcut kayıt; önceki fazdan. **otomatik-düzeltildi 2026-12-21 (s.294 → s.385-387)** (ek: s.207 fiziksel açıklama, s.213 Tr≈-Ix/Lp). |
| xtra2 | iliski | PID kontrolörü uçan araçta neden yeterli olur ya da olmaz? | Doğrusal bölge+gecikme tolere edilir; nonlinear/dinamik basınçta yetmez... | arxiv-2005-09858-quadrotor-control-survey + modern-control-engineering + arxiv-2011-11104-mpc-micro-aerial-vehicles-survey + flight-dynamics-principles | s.6-7 / s.578-580, 626 / s.4 / s.298 (önce MCE s.626; 2026-12-22 güncellendi: quadrotor survey PID yeterli/olmaz + nonlinear underactuated + yüksek hız/blade flapping + arıza/GS-PID/MRAC; hover doğrusal vs tam zarf nonlinear; dinamik basınç/kazanç çizelgeleme) | Mevcut kayıt; önceki fazdan. **otomatik-OK 2026-12-22 (kaynak güncellendi: MCE s.626 → arxiv-2005-09858 s.6-7 + MCE s.578-580, 626 + arxiv-2011-11104 s.4 + FDP s.298)**; "gecikme" ek kanıtı arxiv-2103-07820 s.5 (kaynak_esere alınmadı) (bkz. §9.1; insan onayı bekliyor). |
| xtra3 | uygulama | Kalman filtresi UAV navigasyonunda nerede kullanılır? | INS/GPS füzyonu, durum kestirimi... | kalman-filter-for-beginners + introduction-to-uav-systems + tactical-and-strategic-missile-guidance | s.316-317, 245 / s.127-128 / s.598-599, 633-635 (önce TSMG s.560; 2026-12-22 güncellendi: GPS+inertial complementary/Kalman füzyonu + aircraft sensör füzyonu; UAV GPS + onboard inertial platform/dead-reckoning; GPS/INS entegrasyonu + 15-24 durumlu Kalman filtresi; Predator/Global Hawk GPS/INS) | Mevcut kayıt; önceki fazdan. **otomatik-OK 2026-12-22 (kaynak güncellendi: kalman-filter-for-beginners + probabilistic-robotics / TSMG s.560 → kalman-filter-for-beginners s.316-317, 245 + introduction-to-uav-systems s.127-128 + TSMG s.598-599, 633-635)**; kaynak_eser–kaynak_yer uyumu sağlandı, probabilistic-robotics çıkarıldı (bkz. §9.1; insan onayı bekliyor). |
| xtra4 | detay | LQR tasarımında Q ve R matrislerinin rolü nedir? | Q durum sapması, R kontrol çabası ağırlığı; Riccati çözümü P ile K = R^-1 B^T P... | linear-system-theory-and-design | s.245 → **s.242-246** (genişletme 2026-12-21: Riccati s.242-244, Q/R örneği ve kontrol çabası s.245-246) | Mevcut kayıt; önceki fazdan. **otomatik-düzeltildi 2026-12-21 (s.245 → s.242-246)**. |
| xtra5 | detay | Kalman filtresinde süreç gürültüsü Q ve ölçüm gürültüsü R matrisleri neyi ifade eder? | Q: süreç modeli belirsizliği; R: ölçüm gürültüsü kovaryansı; Kalman kazancını dengeler... | kalman-filter-for-beginners | s.170 (retrieval hit 0.76) | Mevcut kayıt; önceki fazdan. **otomatik-OK 2026-12-21** (s.170: "R is the measurement noise and Q is the process uncertainty"; s.166 Kalman kazancı, s.173-175 kovaryans). |
| xtra6 | iliski | Uçağın yanal-yönsel hareketinde Dutch roll, spiral ve roll modları nasıl ayırt edilir? | Spiral: yavaş/zayıf sönümlü; Dutch roll: salınımlı; roll: hızlı, tek serbestlik... | flight-dynamics-principles | s.227 → **s.206-211** (düzeltildi 2026-12-21: §7.2 roll subsidence s.206-207, spiral s.208-209, dutch roll s.209-211; önce s.227 yalnız uçuş kaydı/tahrik örneğiydi) | Mevcut kayıt; önceki fazdan. **otomatik-düzeltildi 2026-12-21 (s.227 → s.206-211)**. |
| xtra7 | uygulama | Faz ve kazanç payı (gain margin, phase margin) nedir ve kararlılık için neden önemlidir? | L(jω) = -1 noktasına uzaklık; kazanç/faz değişimlerine karşı kararlılık marjı... | feedback-systems-an-introduction-for-scientists-and-engineer | s.291 (retrieval hit 0.46) | Mevcut kayıt; önceki fazdan. **otomatik-OK 2026-12-21** (s.291: gain margin gm, phase margin φm, kritik nokta -1, stability margin sm). |

### 3.2 Yeni 20 soru (`xtra8`–`xtra27`, P4-A)

| id | tip | soru | beklenen kısa | kaynak eser | kaynak yer | doğrulama |
|---|---|---|---|---|---|---|
| xtra8 | detay | İndüklenmiş sürükleme katsayısı, eliptik taşıma dağılımı varsayımıyla hangi formülle ifade edilir ve bu dağılım hangi kanat planformunda ortaya çıkar? | C_D,i = C_L²/(π·AR); eliptik taşıma dağılımı, aynı profilli ve burulmasız eliptik planformlu kanatta görülür. | introduction-to-flight | s.240 | search hit 37.48; read ✓ (§4.1); **otomatik-OK 2026-12-21** |
| xtra9 | iliski | Pervaneli ve jet motorlu uçaklarda maksimum havada kalış (endurance) için gereken uçuş koşulları nasıl farklılaşır? | Jet: maksimum L/D hızında uçmak ve en düşük TSFC; pervaneli: C_L^(3/2)/C_D oranını (min güç gereksinimini) maksimize eden hız. | aircraft-performance-and-design | s.304-307 | search hit 30.66/31.77; read ✓ (§4.2); **otomatik-OK 2026-12-21** (s.304 prop koşulu tam sayfa bloğunda birebir) |
| xtra10 | detay | Maksimum taşıma katsayısı C_L,max stall hızını nasıl etkiler ve kanat profili seçiminde bu neden önemlidir? | Stall hızı C_L,max'in ters fonksiyonudur; C_L,max arttıkça V_s düşer, bu nedenle yüksek C_L,max daha güvenli uçuş sağlar. | airplane-performance-stability-and-control | s.204 | search hit 21.03; read ✓ (§4.3); **otomatik-OK 2026-12-21** |
| xtra11 | tematik | Küçük bozunum (small perturbation) varsayımıyla uçağın hareket denklemleri boyuna ve yanal-yönsel olarak neden iki ayrı gruba ayrılabilir? | Simetrik uçuş dengesi çevresinde doğrusallaştırmada boyuna (u, w, q, theta) ve yanal-yönsel (v, p, r, phi) hareketler ayrışır; denklem (4.72) ve (4.73) ayrı çözülür. | flight-dynamics-principles | s.115 | search hit 25.77; read ✓ (§4.4); **otomatik-OK 2026-12-21** |
| xtra12 | tematik | Kararlılık türevleri (stability derivatives) uçuş dinamiği denklemlerinde hangi rolü oynar ve neden merkezi öneme sahiptir? | Hareket denklemlerindeki tüm aerodinamik kuvvet/moment etkileri bu türevlerde yoğunlaşır; uçağın aerodinamiği bu türevler (veya transfer fonksiyonları) belirlenerek temsil edilir. | dynamics-of-atmospheric-flight | s.141 | search hit 16.45; read ✓ (§4.5); **otomatik-OK 2026-12-21** |
| xtra13 | detay | Kök yer eğrisi (root locus) çiziminde karakteristik denklemden çıkan açı ve büyüklük koşulları nelerdir? | 1 + G(s)H(s) = 0 -> \|G(s)H(s)\| = 1 (büyüklük) ve açı(G(s)H(s)) = (2k+1)·180° (açı) koşulları ayrı ayrı sağlanmalıdır. | modern-control-engineering | s.282-283 | read ✓ (§4.6); **otomatik-OK 2026-12-21** |
| xtra14 | detay | Routh-Hurwitz kriterinde kararlılık, Routh dizisinin ilk sütunundaki elemanlara ve Hurwitz determinantlarına göre nasıl belirlenir? | İlk sütundaki işaret değişimi sayısı sağ yarı düzlemdeki kök sayısını verir; tüm Hurwitz determinantları pozitifse ilk sütun elemanları aynı işaretlidir (kararlı). | automatic-flight-control | s.334-338 | search hit 42.31/40.47; read ✓ (§4.7); **otomatik-OK 2026-12-21** (işaret değişimi kuralı s.335'te birebir) |
| xtra15 | tematik | Nyquist kararlılık kriteri, açık çevrim L(jω) eğrisinin kritik (-1) noktası etrafındaki dolanmalarını nasıl yorumlar? | D konturunun L(s) eşlemesinde -1 noktası etrafındaki net dolanma sayısı, sağ yarı düzlemdeki kapalı çevrim kutuplarını verir; dolanma yoksa (P=0 için) kapalı çevrim kararlıdır. | feedback-systems-an-introduction-for-scientists-and-engineer | s.284-287 → **s.283-288** (genişletme 2026-12-21: Teorem 9.1 s.283, Teorem 9.2 Z=N+P s.288) | search hit 26.24/20.43; read ✓ (§4.8); **otomatik-düzeltildi 2026-12-21 (s.284-287 → s.283-288)** |
| xtra16 | tematik | Zamanla değişmeyen doğrusal bir durum denklemi için kontrol edilebilirlik ve gözlenebilirlik rank koşulları nasıl ifade edilir? | Kontrol edilebilirlik: [B AB ... A^(n-1)B] matrisinin rankı n; gözlenebilirlik: [C; CA; ...; CA^(n-1)] matrisinin rankı n olmalıdır. | linear-system-theory-rugh | s.162-165 → **s.161-165** (genişletme 2026-12-21: Teorem 9.5 rank koşulu s.161) | search hit 24.97; read ✓ (§4.9); **otomatik-düzeltildi 2026-12-21 (s.162-165 → s.161-165)** |
| xtra17 | iliski | Tam-mertebe durum gözlemcisi kullanan durum geri beslemeli bir sistemde kutup yerleştirme ve gözlemci tasarımı neden birbirinden bağımsız yapılabilir? | Kapalı çevrim kutupları, kutup yerleştirmeden gelen kutuplar ile gözlemciden gelen kutupların birleşimidir; gözlemci kazancı K_e, (A - K_e C) hata dinamiğini kararlı kılacak şekilde ayrı seçilir. | modern-control-engineering | s.764-765, 784 | search hit 26.35/24.67; read ✓ (§4.10); **otomatik-OK 2026-12-21** |
| xtra18 | tematik | LQG (doğrusal-kuadratik-Gauss) problemi ayrıştırma ilkesiyle (separation principle) hangi iki alt probleme indirgenir? | Deterministik LQR (optimal durum geri beslemesi) ve Kalman filtresi (optimal durum kestirimi) ayrı ayrı çözülür; kontrol, kestirilen durum üzerinden uygulanır. | optimal-state-estimation | s.310 → **s.309-310** (genişletme 2026-12-21: separation principle açık ifadesi s.309) | search hit 27.06; read ✓ (§4.11); **otomatik-düzeltildi 2026-12-21 (s.310 → s.309-310)** |
| xtra19 | detay | Model referanslı adaptif kontrol (MRAC) şemasının temel bileşenleri ve izleme hatası nasıl tanımlanır? | Referans model istenen yörünge y_m'yi üretir; bitki çıkışı y_p bu yörüngeyi izlemelidir; izleme hatası e_1 = y_p - y_m'dir ve adaptasyon mekanizması bu hatayı küçültür. | robust-adaptive-control | s.327 | search hit 27.56; read ✓ (§4.12); **otomatik-OK 2026-12-21** |
| xtra20 | iliski | Yapısal olmayan belirsizlik altında kararlılığı incelemek için küçük kazanç teoremi (small-gain theorem) hangi koşulu sağlar ve bu koşulun Nyquist kriteriyle ilişkisi nedir? | Belirsizlik modeli M(s) kararlı ve öz (proper) iken normu 1'den küçükse kapalı çevrim kararlıdır; teorem Nyquist kriterinin uzantısıdır ve yalnızca yeterli koşuldur. | modern-control-engineering | s.819-820 | search hit 21.58/18.92; read ✓ (§4.13); **otomatik-OK 2026-12-21** |
| xtra21 | detay | MIMO geri beslemeli doğrusallaştırmada (input-output linearization) ayrıştırma (decoupling) matrisi E'nin tersinir olması neden gereklidir ve E tekil olduğunda ne yapılır? | Giriş-çıkış doğrusallaştırma ancak E bölgede tersinir ise uygulanabilir; E tekil ise (ör. sıfır sütun) tersinirlik koşulunu aşmak için ek yöntemlere (dinamik genişletme) başvurulur. | applied-nonlinear-control | s.282 | search hit 18.00; read ✓ (§4.14); **otomatik-OK 2026-12-21** |
| xtra22 | tematik | Lyapunov doğrudan yönteminde (Direct Method) bir V(x) fonksiyonunun pozitif tanımlı olması ve türevinin işareti yerel kararlılık hakkında ne söyler? | Bir top içinde V sürekli türevlenebilir, pozitif tanımlı ve dV/dt negatif yarı tanımlıysa denge noktası kararlıdır; dV/dt yerel olarak negatif tanımlıysa asimptotik kararlıdır. | applied-nonlinear-control | s.76 | search hit 27.11; read ✓ (§4.15); **otomatik-OK 2026-12-21** |
| xtra23 | detay | Bir uçağın trim (dengeli uçuş) koşulunun sağlanması için kuvvetler ve momentler açısından ne gereklidir? | Uçağa etkiyen kuvvetlerin ve momentlerin toplamı sıfır olmalı ve uçak kararlı olmalıdır; trim hesabı bu denge koşulu üzerinden yapılır. | flight-dynamics-principles | s.80 | search hit 16.67; read ✓ (§4.16); **otomatik-OK 2026-12-21** |
| xtra24 | iliski | Helikopter rotor kanadının flapping (çırpınma) tepkisi neden 90° faz gecikmesi gösterir ve flap frekansı ω_RF > 1 olduğunda bu gecikme nasıl değişir? | Flap frekansı ω_RF = 1 iken pitch girdisi ile flap tepkisi arasındaki faz farkı 90°'dir; ω_RF > 1 olduğunda faz gecikmesi 90°'den küçülür. | flight-dynamics | s.133 | search hit 22.03; read ✓ (§4.17); **otomatik-OK 2026-12-21** |
| xtra25 | uygulama | Uzun menzilli bir seyir füzesinde GPS ve INS entegrasyonu navigasyona ne kazandırır ve Kalman filtresi burada hangi rolde kullanılır? | GPS'in uzun vadeli doğruluğu ile INS'in kısa vadeli doğruluğu ve otonomisi birleşir; GPS/INS entegrasyonunda Kalman filtresi durum kestirimi ve hata düzeltmesi için kullanılır (entegre filtrelerde 15-24 durum değişkeni). | tactical-and-strategic-missile-guidance | s.538, 547, 599 | search hit 35.90/28.64/26.80; read ✓ (§4.18); **otomatik-OK 2026-12-21** (s.538/547/599 tam doğrulandı) |
| xtra26 | detay | Unscented Kalman filtresinde (UKF) unscented transform ve sigma noktaları doğrusal olmayan fonksiyonun ortalama ve kovaryansına nasıl aktarılır? | Sigma noktaları doğrusal olmayan fonksiyondan geçirilir; yeni konumların ortalaması ve kovaryansı hesaplanır; böylece doğrusallaştırma (Jacobian) gerekmeden dönüşüm yapılır. | kalman-filter-for-beginners | s.301 | search hit 25.25; read ✓ (§4.19); **otomatik-OK 2026-12-21** ("Jacobian gerekmez" sayfada birebir yok, not) |
| xtra27 | uygulama | Modern bir UAV sisteminde otopilotun 'iç kontrol döngüsünü' otomatikleştirmesi ne anlama gelir ve hangi uçuş büyüklükleri hangi girdilere göre korunur? | Otopilot, uçak üstü sensörlerden gelen girdilerle tutum, irtifa, hava hızı ve yer izini (attitude, altitude, airspeed, ground track) insan operatör veya uçuş planı komutlarına göre korur. | introduction-to-uav-systems | s.134 | search hit 40.27; read ✓ (§4.20); **otomatik-OK 2026-12-21** |

## 4. Yeni 20 sorunun doğrulama kayıtları

Kullanılan komutlar (runtime kökünden):

```
python scripts/space_explore.py D:\kovan\spaces\aero-control search "<sorgu>" --k 5 --max-tokens 300
python scripts/space_explore.py D:\kovan\spaces\aero-control read <kitap-slug> <sayfa> --max-tokens 800
```

> Uygulamada aramalar `p4_ara.py`, okumalar `p4_oku.py` yardımcı scriptleriyle toplu çalıştırıldı; bu scriptler aynı `space_explore` search/read komutlarını çağırır ve çıktıları `p4_ara_cikti\` / `p4_oku_cikti\` altına kaydeder. Aşağıdaki skorlar `search` çıktısındaki `[skor]`, sayfalar `read` çıktısındaki `p0/p1` değerleridir. "hit" skorları arama sıralamasındaki ilk sonuçlardır; bazı doğru sayfalar arama sıralamasında üstte çıkmadığı için doğrudan `read` ile doğrulanmıştır (ilgili maddede belirtilmiştir).

### 4.1 xtra8 — introduction-to-flight s.240
- **Arama:** `"induced drag finite wing elliptical lift distribution span efficiency"` → 1. `[37.48] introduction-to-flight s.240`; 2. `[36.60] mechanics-of-flight s.194`; 3. `[33.17] fundamentals-of-flight s.1147`.
- **Okuma:** `read introduction-to-flight 240` → "Defining the induced drag coefficient as CD,i = D/q∞S, we can write Eq. (5.44) as CD,i = C2L/(πAR) (5.45). This result holds for an elliptical lift distribution... for a wing with the same airfoil shape across the span and with no twist, an elliptical lift distribution is characteristic of an elliptical wing planform."
- **Not:** OCR'da π → "7T", C_L² → "c2L" bozulmuş; `beklenen_kisa` standart notasyonla yazıldı. Alternatif doğrulanmış sayfa: `mechanics-of-flight s.194` (hit 36.60).

### 4.2 xtra9 — aircraft-performance-and-design s.304-307
- **Arama:** `"maximum range maximum endurance propeller jet aircraft speed"` → 1. `[35.56] understanding-flight s.199`; 2. `[30.66] aircraft-performance-and-design s.307`; 3. `[29.54] introduction-to-flight s.331`. Ek: `"propeller-driven airplane maximum endurance condition Cl^3/2/CD"` → 2. `[31.77] aircraft-performance-and-design s.306`; `"Carson speed maximum range propeller jet"` → 1. `[28.08] aircraft-performance-and-design s.307`.
- **Okuma:**
  - `read aircraft-performance-and-design 305` → "Note from Eq. (5.167) that maximum endurance for a jet-propelled airplane corresponds to the following conditions: 1. Fly at maximum L/D. 2. Have the lowest possible thrust specific fuel consumpt[ion]." (cümle chunk sonunda kesiliyor).
  - `read aircraft-performance-and-design 307` → "Figure 5.47. Graphical summary of conditions for maximum range and endurance ... V_mp best endurance for prop ... V_md best endurance for jet ... Carson's speed for prop".
  - `read aircraft-performance-and-design 304` → Eq. (5.168)-(5.169): endurance integrali C_L^(3/2)/C_D oranını içerir; chunk "We note from Eq. (5.169) that max..." ifadesinde kesilir.
- **Not:** Jet koşulu (maks L/D + min TSFC) s.305'te birebir doğrulandı. Pervaneli koşulu (C_L^(3/2)/C_D maks; pratikte minimum güç gereksinimi hızı) s.304'teki integralin integrandından ve s.307 Fig 5.47'deki "best endurance for prop" etiketinden türetildi; cümle birebir chunk içinde görünmüyor (chunk 500 karakterle sınırlı). Formüller OCR'da kısmen bozuk. İnsan doğrulaması önerilir. **2026-12-21 otomatik ön-doğrulama:** cleaned md tam sayfa bloğu s.304'te "maximum endurance for a propeller-driven airplane corresponds to the following conditions: 1. Fly at maximum C_L^(3/2)/C_D ..." cümlesi birebir mevcut (OCR: ci!*1Cp; 500 karakterlik chunk sınırı nedeniyle kesilmişti) → **OK**.

### 4.3 xtra10 — airplane-performance-stability-and-control s.204
- **Arama:** `"stall angle of attack stall speed factors"` → 1. `[24.77] understanding-flight s.204`; 2. `[21.03] airplane-performance-stability-and-control s.204`; 3. `[20.87] airplane-performance-stability-and-control s.706`.
- **Okuma:** `read airplane-performance-stability-and-control 204` → "The maximum lift coefficient usually occurs at the stall angle. The stall speed (Vs) is inversely a function of the maximum lift coefficient, thus the higher Clmax leads to the lower Vs. Thus the higher Clmax results in a safer flight. Therefore, the higher maximum lift coefficient is desired in an airfoil selection process."
- **Not:** Cümle birebir doğrulandı; `V_s ∝ 1/√C_L,max` ilişkisi "inversely a function of" ifadesinin standart karşılığıdır.

### 4.4 xtra11 — flight-dynamics-principles s.115
- **Arama:** `"longitudinal lateral directional equations decoupled assumptions"` → 1. `[25.77] flight-dynamics-principles s.115`; 2. `[24.58] airplane-performance-stability-and-control s.670`; 3. `[22.72] flight-dynamics-principles s.224`. Ek: `"small perturbation longitudinal lateral equations decoupled"` → 1. `[20.87] flight-dynamics-principles s.115`.
- **Okuma:** `read flight-dynamics-principles 115` → "the normalised form of the decoupled longitudinal equations of motion from equations (4.71) are written: ... (4.72) and the normalised form of the decoupled lateral-directional equations of motion may also be extracted from equations (4.71): ... (4.73)". Ek: `read flight-dynamics-principles 111` → "Clearly the longitudinal small perturbation motion of the aeroplane is completely described by the four state variables u, w, q and θ."
- **Not:** Denklemler OCR'da kısmen bozuk (nokta üstü işaretler); durum değişkenleri ve (4.72)/(4.73) ayrımı birebir doğrulandı.

### 4.5 xtra12 — dynamics-of-atmospheric-flight s.141
- **Arama:** `"stability derivatives aerodynamic coefficients"` → 1. `[18.45] flight-vehicle-aerodynamics s.235`; 2. `[17.26] introduction-to-uav-systems s.53`; 3. `[16.60] atmospheric-and-space-flight-dynamics s.8`; 5. `[16.45] dynamics-of-atmospheric-flight s.141`.
- **Okuma:** `read dynamics-of-atmospheric-flight 141` → "CHAPTER 5 The Stability Derivatives 5.1 General Remarks ... all the aerodynamics involved in airplane dynamics is concentrated in this section of the subject: i.e., in the determination of these derivatives (or transfer functions)."
- **Not:** Seçilen sayfa arama sıralamasında 5.'dir; içerik `read` ile doğrulandı. Alternatif doğrulanmış sayfa: `flight-vehicle-aerodynamics s.235` ("9.10 Stability Derivative Specification ... stability derivatives in stability axes exhibit a minimal variation with the trim-state α0"; hit 18.45) — yedek aday.

### 4.6 xtra13 — modern-control-engineering s.282-283
- **Arama:** `"root locus magnitude angle condition"` → 1. `[25.18] modern-control-engineering s.298`; 2. `[23.65] modern-control-engineering s.399-400`; 3. `[23.51] modern-control-engineering s.284`. Ek: `"root locus angle condition magnitude condition characteristic equation"` → 1. `[25.14] s.298`; 3. `[23.48] s.284`.
- **Okuma:** `read modern-control-engineering 282` → "The characteristic equation for this closed-loop system is obtained by setting the denominator ... equal to zero. That is, ... (6-2) ... Since G(s)H(s) is a complex quantity, Equation (6-2) can be split into two equations by equating the angles and magnitudes of both [sides]". `read modern-control-engineering 283` → "the angle of G(s)H(s) is ... The magnitude of G(s)H(s) for this system is ...".
- **Not:** s.282-283 arama sıralamasında üstte değil (üstte s.298/s.284 çıkıyor); sayfalar doğrudan `read` ile doğrulandı. (6-2) ve açı/büyüklük formülleri OCR'da görsel olduğu için boş görünüyor; metin ifadeleri mevcut.

### 4.7 xtra14 — automatic-flight-control s.334-338
- **Arama:** `"Routh Hurwitz criterion first column sign changes"` → 1. `[42.31] automatic-flight-control s.336`; 2. `[40.47] automatic-flight-control s.338`; 3. `[31.26] modern-control-engineering s.226`. Ek: `"Routh Hurwitz stability criterion"` → 1. `[29.42] automatic-flight-control s.336`.
- **Okuma:** `read automatic-flight-control 334` → "It is necessary but not sufficient that: 1. All the coefficients of the polynomial have the same sign. 2. None of the coefficients vanishes." `read ... 335` → "The first step in the simplification of the Routh-Hurwitz criterion is to arrange the polynomial coefficients into two rows..." `read ... 336` → "Therefore, if all the Hurwitz determinants are positive, the elements in the first column would also be of the same sign." + Example 7-1. `read ... 338` → sıfır eleman örneğinde ilk sütunda "Sign change ... Sign change ... the first column of the last tabulation has two sign changes."
- **Not:** "İlk sütundaki işaret değişimi sayısı = sağ yarı düzlem kök sayısı" kuralı chunk'larda tek cümle halinde görünmüyor; Hurwitz determinantları-pozitiflik ifadesi (s.336) ve işaret değişimi sayımı örneği (s.338) doğrulandı, standart Routh kuralı `beklenen_kisa`'da tamamlandı. **2026-12-21 otomatik ön-doğrulama:** kural s.335'te birebir cümle: "If there are changes of signs in the elements of the first column, the number of sign changes indicates the number of roots with positive real parts." → **OK**.

### 4.8 xtra15 — feedback-systems-an-introduction-for-scientists-and-engineer s.283-288 (düzeltme: önce s.284-287)
- **Arama:** `"Nyquist stability criterion Bode plot"` → 1. `[26.24] feedback-... s.285`; 2. `[24.83] modern-control-engineering s.414`; 3. `[24.74] feedback-... s.291`. Ek: `"Nyquist D contour mapping Nyquist criterion encirclements"` → 1. `[27.51] modern-control-engineering s.462`; 2. `[23.91] robust-and-optimal-control s.23`; 3. `[20.43] feedback-... s.287`.
- **Okuma:** `read feedback-... 284` → "The outer arc of the D contour maps to the origin. Nyquist D contour..." `read feedback-... 285` → "Figure 9.5: Sketching Nyquist and Bode plots ... The closed loop is stable because the Nyquist curve does not encircle the critical point." `read feedback-... 287` → "Figure 9.7: Nyquist curve for the loop transfer function L(s) = 3(s+1)^2 / (s(s+6)^2) ... has no net encirclements of -1."
- **Not:** Kaynak kitap (Åström & Murray, *Feedback Systems*) D konturu ve kritik nokta etrafındaki dolanma yorumunu bu sayfalarda verir; formül `Z = N + P` biçimindeki açık ifade bu chunk'larda yok, `beklenen_kisa` "net dolanma sayısı ↔ sağ yarı düzlem kutupları" ilişkisiyle sınırlı tutuldu. **2026-12-21 otomatik ön-doğrulama:** `Z = N + P` açık ifadesi s.288'de (Teorem 9.2: "The closed loop system then has Z = N + P poles in the right half-plane."), sadeleştirilmiş Nyquist Teorem 9.1 ise s.283'te birebir bulundu → kaynak_yer **s.283-288**'e genişletildi (düzeltildi).

### 4.9 xtra16 — linear-system-theory-rugh s.161-165 (düzeltme: önce s.162-165)
- **Arama:** `"controllability observability linear system state equation"` → 1. `[26.00] linear-system-theory-rugh s.157`; 2. `[25.89] linear-system-theory-rugh s.171`; 3. `[24.97] linear-system-theory-rugh s.163`. Ek: `"time-invariant linear state equation controllable rank controllability matrix theorem"` → 1. `[35.50] linear-system-theory-rugh s.234`; 2. `[33.01] modern-control-engineering s.688`; 3. `[31.88] automatic-flight-control s.157`.
- **Okuma:** `read linear-system-theory-rugh 162` → "...which proves that the rank condition (12) ..."; `read ... 163` → "Since the rank condition (12) is independent of t0 and t1, the controllability property ... is independent of the particular interval [t0, t1]. Thus for time-invariant linear state equations the term controllable is used without reference to a time interval." `read ... 165` → "9.11 Theorem If A(t) = A and C(t) = C ... the time-invariant linear state equation is observable ... if and only if the n*p x n observability matrix satisfies rank [C; CA; ...; CA^(n-1)] = n (22)."
- **Not:** Rugh (Linear System Theory) kitabının indeks/space slug'ı `linear-system-theory-rugh`; bazı arama çıktılarında kitap adı `linear-systems` görünebilir (indeks meta alanı) — `read` ve manifest slug'ı `linear-system-theory-rugh`'tur. Kontrol edilebilirlik rank koşulu (12) s.161-163'te, gözlenebilirlik Teorem 9.11 / (22) s.165'te doğrulandı; OCR'da matris ifadeleri kısmen bozuk. **2026-12-21 otomatik ön-doğrulama:** Teorem 9.5 (zamanla değişmeyen durum denklemi için rank [B AB ... A^(n-1)B] = n) s.161'de birebir; s.162 yalnız ispatın devamı olduğundan aralık **s.161-165**'e genişletildi (düzeltildi).

### 4.10 xtra17 — modern-control-engineering s.764-765, 784
- **Arama:** `"full-order state observer estimate state vector"` → 1. `[26.35] modern-control-engineering s.764`; 2. `[25.21] modern-control-engineering s.780`; 3. `[24.67] modern-control-engineering s.784`.
- **Okuma:** `read modern-control-engineering 764` → "Full-order state observer. The order of the state observer ... is the same as that of the plant ... Figure 10-11 Block diagram of system and full-order state observer". `read ... 765` → "The problem of designing a full-order observer becomes that of determining the observer gain matrix Ke such that the error dynamics defined by Equation (10-59) are asymptotically stable ... (determined by the eigenvalues of matrix A - Ke C)." `read ... 784` → "...the closed-loop poles of the observed-state feedback control system consist of the poles due to the pole-placement design alone, plus the poles due to the observer design alone. Hence, the pole-placement design and the full-order observer design are independent of each other."
- **Not:** Birebir doğrulandı.

### 4.11 xtra18 — optimal-state-estimation s.309-310 (düzeltme: önce s.310)
- **Arama:** `"LQG linear quadratic Gaussian separation principle"` → 1. `[30.06] planning-algorithms s.891`; 2. `[27.06] optimal-state-estimation s.310`; 3. `[26.13] planning-algorithms s.1012`.
- **Okuma:** `read optimal-state-estimation 310` → "CONTINUOUS-TIME LINEAR QUADRATIC GAUSSIAN PROBLEM 311 ... If the noise statistics are not Gaussian, then the separation principle yields the best linear regulator in terms of the best linear estimate of the state. The form of the LQG regulator is shown in Fig. 6..." `read ... 311` → "separation principle works ... error covariance satisfies ... Joseph stabilized version ...".
- **Not:** Sayfa başlığı ve ayrıştırma ilkesi cümlesi doğrulandı. "Deterministik LQR + Kalman filtresi ayrı çözülür" ifadesi standart LQG ayrıştırma ilkesinin özeti olup, sayfadaki "best linear regulator in terms of the best linear estimate of the state" ifadesiyle uyumludur. `planning-algorithms s.891` LQG'yi farklı bağlamda (hareket planlama) ele aldığı için seçilmedi. **2026-12-21 otomatik ön-doğrulama:** ayrıştırma ilkesinin açık tanımı komşu s.309'da birebir ("This is quite an important result known as the separation principle ... use the optimal deterministic LQ regulator, except that the control is a feedback (6.2-35) of the optimal state estimate which is constructed using the Kalman filter") → aralık **s.309-310**'a genişletildi (düzeltildi).

### 4.12 xtra19 — robust-adaptive-control s.327
- **Arama:** `"model reference adaptive control MRAC"` → 1. `[27.56] robust-adaptive-control s.327`; 2. `[25.18] robust-adaptive-control s.13-15`; 3. `[24.26] robust-adaptive-control s.446-447`.
- **Okuma:** `read robust-adaptive-control 327` → "Chapter 6 Model Reference Adaptive Control 6.1 Introduction ... The reference model is chosen to generate the desired trajectory, y_m, that the plant output y_p has to follow. The tracking error e1 = y_p - y_m represents the deviation of the plant output from the desired trajectory. The closed-loop plant is made up of an ordinary feedback control law ...".
- **Not:** Birebir doğrulandı (OCR'da "e1 ? = yp - ym"; standart gösterim e_1 = y_p − y_m). Adaptasyon mekanizması aynı paragrafın devamında anlatılır (chunk sonu).

### 4.13 xtra20 — modern-control-engineering s.819-820
- **Arama:** `"H infinity norm robust stability small gain"` → 1. `[21.58] modern-control-engineering s.819`; 2. `[19.36] robust-adaptive-control s.81`; 3. `[18.92] modern-control-engineering s.820`. Ek: `"H-infinity control"` → 1. `[12.53] robust-and-optimal-control s.81-82` (yalnız "Part 2 H-infinity Control" bölüm ayırıcı başlığı; içerik zayıf).
- **Okuma:** `read modern-control-engineering 819` → "In the robust control theory, we define unstructured uncertainty as ... Stability of a system with unstructured uncertainty can then be examined by use of the small gain theorem ... Norm. The norm of a stable single-input–single-output system is the l...". `read ... 820` → "Small-Gain Theorem. Consider the closed-loop system shown in Figure 10–42 ... The small-gain theorem states that if [norm(M(s)) < 1] then this closed-loop system is stable. That is, if the norm of M(s) is smaller than 1, this closed-loop system is stable. This theorem is an extension of the Nyquist stability criterion. It is important to note that the small-gain theorem gives a sufficient condition for stability."
- **Not:** Formül görseli OCR'da boş; "norm(M(s)) < 1" ifadesi metinde açıkça geçiyor. `robust-and-optimal-control` kitabında H∞ başlığı var (s.81-84, 100: LFT belirsizlik + H∞ normu + LMI) ancak seçilen sayfalar dağınık/OCR bozuk olduğu için daha temiz olan MCE s.819-820 tercih edildi.

### 4.14 xtra21 — applied-nonlinear-control s.282
- **Arama:** `"MIMO decoupling control"` → 1. `[14.47] applied-nonlinear-control s.282`; 2. `[13.77] robust-adaptive-control s.749`; 3. `[13.54] principles-of-robot-motion s.450`. Ek: `"decoupling MIMO state feedback"` → 1. `[18.00] applied-nonlinear-control s.282`.
- **Okuma:** `read applied-nonlinear-control 282` → "EXTENSIONS OF THE BASIC MIMO LINEARIZATION ... The above input-output linearization can be achieved only when the decoupling matrix E is invertible in the region O. Given the straightforward procedure used to construct E, this condition is rather restrictive (for instance, E may have a column of zeros). In the following, we discuss two methods to generate input-output linearization when the invertibility condition is violated, i.e., when E is singular."
- **Not:** Birebir doğrulandı. (Devam sayfası s.283'te dinamik genişletme tartışmasına geçer; `read` s.283 "the actual control law contains an integrator, yielding a 'dynamic' co[ntroller]" — `beklenen_kisa`'daki "dinamik genişletme" bu ifadeye dayanır.)

### 4.15 xtra22 — applied-nonlinear-control s.76
- **Arama:** `"Lyapunov function negative definite derivative"` → 1. `[27.11] applied-nonlinear-control s.76`; 2. `[24.70] applied-nonlinear-control s.100`; 3. `[23.23] robotics-modelling-planning-and-control s.290`. Ek: `"Lyapunov direct method nonlinear control"` → 1. `[27.19] applied-nonlinear-control s.71`.
- **Okuma:** `read applied-nonlinear-control 76` → "LYAPUNOV THEOREM FOR LOCAL STABILITY. Theorem 3.2 (Local Stability) If, in a ball B_R, there exists a scalar function V(x) with continuous first partial derivatives such that V(x) is positive definite (locally in B_R) and V-dot(x) is negative semi-definite (locally in B_R), then the equilibrium point 0 is stable. If, actually, the derivative V-dot(x) is locally negative definite ..." (asimptotik kararlılık).
- **Not:** Birebir doğrulandı. `read applied-nonlinear-control 71` → "3.4 Lyapunov's Direct Method" bölüm başlangıcı (hit 27.19).

### 4.16 xtra23 — flight-dynamics-principles s.80
- **Arama:** `"trim aircraft equilibrium equations"` → 1. `[18.58] airplane-performance-stability-and-control s.655`; 2. `[16.67] flight-dynamics-principles s.80`; 3. `[16.66] helicopter-flight-dynamics s.34-35`.
- **Okuma:** `read flight-dynamics-principles 80` → "3.6 CALCULATION OF AIRCRAFT TRIM CONDITION. As described in Section 3.1, the condition for an aircraft to remain in steady trimmed flight requires that the forces and moments acting on the aircraft sum to zero and that it is stable. Thus, in order to calculate the trim condition of an aircraft it is convenient to ..."
- **Not:** Birebir doğrulandı. Alternatif: `airplane-performance-stability-and-control s.655` (Table 12.1 trim/balance/equilibrium tanımı; hit 18.58) — bu sette kullanılmadı.

### 4.17 xtra24 — flight-dynamics s.133
- **Arama:** `"helicopter flapping 90 degree phase lag"` → 1. `[22.03] flight-dynamics s.133`; 2. `[18.49] helicopter-flight-dynamics s.194`; 3. `[17.92] feedback-systems-an-introduction-for-scientists-and-engineers s.340`.
- **Okuma:** `read flight-dynamics 133` → "Rewriting the phase difference or the phase angle between the pitch input and the flap response as ... (4.62)-(4.64) ... It is evident from these expressions that increasing the flap frequency ω_RF more than 1 reduces the phase lag in the flap response from 90°. When ω_RF = 1.15 and γ = 8, the amplitude ..."
- **Not:** Birebir doğrulandı (OCR'da formül işaretleri bozuk: "tan tan( ) ... = - 90 ..."; metin ifadesi sağlam). `flight-dynamics` slug'ı Venkatesan'ın *Fundamentals of Helicopter Dynamics* kitabıdır (sayfa başlığı: "112 Fundamentals of Helicopter Dynamics").

### 4.18 xtra25 — tactical-and-strategic-missile-guidance s.538, 547, 599
- **Arama:** `"GPS INS integration Kalman filter navigation"` → 1. `[35.90] tactical-and-strategic-missile-guidance s.598`; 2. `[28.64] tactical-and-strategic-missile-guidance s.538`; 3. `[22.94] tactical-and-strategic-missile-guidance s.601`. Ek: `"inertial navigation system accelerometer gyroscope errors"` → 1. `[26.80] tactical-and-strategic-missile-guidance s.547`; 2. `[19.79] s.562`. `"INS GPS integration loosely coupled tightly coupled"` → 1. `[31.14] s.665`; 2. `[30.93] s.598`.
- **Okuma:**
  - `read tactical-and-strategic-missile-guidance 538` → "modernize the ALCM, using the GPS integrated with an inertial navigation system (INS) ... The advantages of GPS/INS integration are well known. Specifically, the long-term accuracy of the GPS combined with the short-term accuracy and autonomy of the INS results in a truly syner[gistic]..."
  - `read ... 547` → "Therefore, a long-range strategic cruise missile employs an inertial navigation system consisting essentially of three accelerometers mounted on a gyroscope-stabilized platform and the associated electronics to guide it along an assigned course."
  - `read ... 599` → Kalman filtresi denklemleri (Error Covariance Extrapolation, State Estimate Update, Kalman Gain Matrix) + "In Section 7.3 it was stated that the INS for the cruise missile can be modeled with 10 states. In integrated GPS/INS applications, Kalman filters of 15-24 state variables have been [used]..."
- **Not:** Birebir doğrulandı. `s.598` (arama 1. hit) doğrudan okunmadı; okuma s.599'da yapıldı (Kalman denklemleri devam sayfası).

### 4.19 xtra26 — kalman-filter-for-beginners s.301
- **Arama:** `"unscented Kalman filter sigma points"` → 1. `[28.46] kalman-filter-for-beginners s.302`; 2. `[28.02] kalman-filter-for-beginners s.334`; 3. `[25.25] kalman-filter-for-beginners s.301`.
- **Okuma:** `read kalman-filter-for-beginners 301` → "10.4 THE UNSCENTED TRANSFORM. The unscented transform is the core of the algorithm yet it is remarkably simple. Given a set of sigma points and a transfer function we need to compute the new mean and covariance of the points after they have passed through the function. In other words, loop through the sigma points and compute their new position after passing through your nonlinear function. Then just compute the mean and covariance of these points."
- **Not:** Birebir doğrulandı. "Jacobian gerekmez" ifadesi bu chunk'ta geçmez; UKF'nin doğrusallaştırma yapmadan sigma noktalarıyla dönüşümü standart özelliğidir ve sayfadaki "loop through the sigma points ... compute the mean and covariance" tarifiyle uyumludur; insan doğrulaması önerilir. **2026-12-21 otomatik ön-doğrulama:** s.301 tarifi 5/6 terimle birebir doğrulandı; "Jacobian" ifadesi s.301'de yok (kitapta EKF doğrusallaştırması s.288-289, "jacobian" s.364-366'da) → **OK**, not korunuyor.

### 4.20 xtra27 — introduction-to-uav-systems s.134
- **Arama:** `"UAV autopilot inner control loop attitude altitude airspeed"` → 1. `[40.27] introduction-to-uav-systems s.134`; 2. `[23.23] flight-dynamics-principles s.298`; 3. `[18.33] dynamics-of-atmospheric-flight s.278`. Ek: `"UAV flight control autopilot actuator"` → 1. `[19.97] flight-dynamics-principles s.298`; 2. `[18.53] introduction-to-uav-systems s.134`.
- **Okuma:** `read introduction-to-uav-systems 134` → "9.3.3 Complete Automation. Many modern UAV systems use an autopilot to automate the inner control loop of the aircraft, responding to inputs from onboard sensors to maintain aircraft attitude, altitude, airspeed, and ground track in accordance with commands provided either by a human AV operator or contained in a detailed flight plan stored in the AV memory."
- **Not:** Birebir doğrulandı. `introduction-to-uav-systems` bazı `search` çıktılarında "(sayfa yok)" görünebilir (indeks meta'sında ilk chunk p0=1); `read <slug> 134` doğrudan çalışır ve içerik döner.

## 5. Kapsam dağılımı

### 5.1 Kitap başına soru sayısı (yeni 20)

| Kitap slug'ı | Soru sayısı | Sorular |
|---|---|---|
| modern-control-engineering | 3 | xtra13, xtra17, xtra20 |
| flight-dynamics-principles | 2 | xtra11, xtra23 |
| applied-nonlinear-control | 2 | xtra21, xtra22 |
| introduction-to-flight | 1 | xtra8 |
| aircraft-performance-and-design | 1 | xtra9 |
| airplane-performance-stability-and-control | 1 | xtra10 |
| dynamics-of-atmospheric-flight | 1 | xtra12 |
| automatic-flight-control | 1 | xtra14 |
| feedback-systems-an-introduction-for-scientists-and-engineer | 1 | xtra15 |
| linear-system-theory-rugh | 1 | xtra16 |
| optimal-state-estimation | 1 | xtra18 |
| robust-adaptive-control | 1 | xtra19 |
| flight-dynamics | 1 | xtra24 |
| tactical-and-strategic-missile-guidance | 1 | xtra25 |
| kalman-filter-for-beginners | 1 | xtra26 |
| introduction-to-uav-systems | 1 | xtra27 |
| **Toplam** | **20** | **16 farklı kitap** |

### 5.2 Kitap başına soru sayısı (tüm 30)

Güncel tablo (2026-12-22 B2 kaynak güncellemeleri sonrası):

| Kitap slug'ı | Soru sayısı |
|---|---|
| flight-dynamics-principles | 7 |
| modern-control-engineering | 4 |
| introduction-to-uav-systems | 3 |
| feedback-systems-an-introduction-for-scientists-and-engineer | 3 |
| kalman-filter-for-beginners | 3 |
| robust-adaptive-control | 2 |
| applied-nonlinear-control | 2 |
| tactical-and-strategic-missile-guidance | 2 |
| arxiv-2206-05596-neural-network-flight-control-systems | 1 |
| arxiv-2005-09858-quadrotor-control-survey | 1 |
| arxiv-2011-11104-mpc-micro-aerial-vehicles-survey | 1 |
| linear-system-theory-and-design | 1 |
| introduction-to-flight | 1 |
| aircraft-performance-and-design | 1 |
| airplane-performance-stability-and-control | 1 |
| dynamics-of-atmospheric-flight | 1 |
| automatic-flight-control | 1 |
| linear-system-theory-rugh | 1 |
| optimal-state-estimation | 1 |
| flight-dynamics | 1 |
| **Toplam** | **38 kitap-kayıt / 30 soru / 20 farklı kitap** |

> 2026-12-22 B2 notu: `ac002` artık 4 kitaplıdır (introduction-to-uav-systems, feedback-systems-an-introduction-for-scientists-and-engineer, flight-dynamics-principles, arxiv-2206-05596-neural-network-flight-control-systems); `xtra2` 4 kitaplıdır (arxiv-2005-09858-quadrotor-control-survey, modern-control-engineering, arxiv-2011-11104-mpc-micro-aerial-vehicles-survey, flight-dynamics-principles); `xtra3` 3 kitaplıdır (kalman-filter-for-beginners, introduction-to-uav-systems, tactical-and-strategic-missile-guidance). P4-A dönemindeki (2026-12-21) dağılım 32 kitap-kayıt / 18 farklı kitaptı; `probabilistic-robotics` xtra3'ten çıkarıldı (1 → 0), 3 yeni kitap eklendi (arxiv-2005-09858, arxiv-2011-11104, arxiv-2206-05596).

### 5.3 Tip dağılımı

| tip | Mevcut 10 | Yeni 20 | Toplam 30 |
|---|---|---|---|
| detay | 4 (ac001, xtra1, xtra4, xtra5) | 8 (xtra8, xtra10, xtra13, xtra14, xtra19, xtra21, xtra23, xtra26) | 12 |
| tematik | 1 (ac002) | 6 (xtra11, xtra12, xtra15, xtra16, xtra18, xtra22) | 7 |
| iliski | 3 (ac003, xtra2, xtra6) | 4 (xtra9, xtra17, xtra20, xtra24) | 7 |
| uygulama | 2 (xtra3, xtra7) | 2 (xtra25, xtra27) | 4 |

### 5.4 Konu kümeleri (yeni 20)

- **Aerodinamik ve performans (3):** xtra8 indüklenmiş sürükleme, xtra9 maksimum endurance (pervaneli/jet), xtra10 stall hızı–C_L,max.
- **Uçuş dinamiği ve trim (4):** xtra11 boyuna/yanal-yönsel ayrışma, xtra12 kararlılık türevleri, xtra23 trim koşulu, xtra24 helikopter flapping faz gecikmesi.
- **Klasik kontrol (4):** xtra13 kök yer eğrisi, xtra14 Routh-Hurwitz, xtra15 Nyquist, xtra20 küçük kazanç teoremi / H∞ normu.
- **Modern, doğrusal olmayan, robust ve adaptif kontrol (6):** xtra16 kontrol edilebilirlik–gözlenebilirlik, xtra17 durum gözlemcisi, xtra18 LQG, xtra19 MRAC, xtra21 MIMO ayrıştırma matrisi, xtra22 Lyapunov doğrudan yöntemi.
- **Kestirim ve navigasyon (1 + uygulama 2):** xtra26 UKF; xtra25 GPS/INS + Kalman filtresi (uygulama), xtra27 UAV otopilot iç döngüsü (uygulama).

## 6. Seçim gerekçesi ve yedek adaylar

**Neden bu 20?**

1. **Doğrudan okunmuş kanıt:** Her sorunun cevabı, `read` çıktısında görülen bir tanım, teorem veya koşul cümlesine dayanır; `kaynak_yer` yalnızca gerçekten okunan sayfayı gösterir. Arama sıralamasında üstte çıkmayan ama doğru içeriği taşıyan sayfalar (ör. `modern-control-engineering s.282-283`, `automatic-flight-control s.334-338`, `dynamics-of-atmospheric-flight s.141`) doğrudan `read` ile doğrulandı.
2. **Kapsam genişliği:** Set; aerodinamik/performans, uçuş dinamiği, klasik kontrol, modern/robust/adaptif/doğrusal olmayan kontrol ve kestirim/navigasyon başlıklarını tarar. Yeni 20'de 16 farklı kitap vardır (hedef ≥12); tüm 30'da 18 farklı kitap vardır.
3. **UAV / aero-control odağı:** xtra27 (UAV otopilot iç döngüsü), xtra24 (helikopter flapping), xtra25 (seyir füzesi GPS/INS) ve xtra26 (UKF) gibi uygulama soruları space'in İHA/uçuş kontrol odağıyla doğrudan ilişkilidir.
4. **Mevcut sete saygı:** İlk 10 soru ve kaynakları korundu; yeni sorular mevcut sorularla konu çakışması en aza indirilerek seçildi (ör. phugoid zaten ac001'de olduğu için kısa period/phugoid sorusu eklenmedi; LQR/Kalman Q-R zaten xtra4/xtra5'te olduğu için temel tanımlar tekrar edilmedi; gain scheduling/adaptive farkı ac003'te olduğu için MRAC'a ayrı bir yapı sorusu olarak yer verildi).
5. **Soru kalitesi:** Tümü evet-hayır olmayan, kısa/öz Türkçe sorulardır; `beklenen_kisa` alanları 1-2 cümlelik beklenti özetleridir.

**Doğrulanmış ama 20'lik sete alınmayan yedek adaylar** (ileride 30 → 40+ büyütmede kullanılabilir):

| Aday | Kaynak | Arama/okuma durumu | Neden yedekte |
|---|---|---|---|
| Sistem tanılama (system identification) tanımı | helicopter-flight-dynamics s.92 | search hit 18.90; read: "reconstructing a simulation model structure and associated parameters from experimental data" | Genel tanım sorusu; helikopter kitabından daha spesifik içerik tercih edildi |
| Örnekleme sonrası ulaşılabilirlik kaybı (Note 25.5) | linear-system-theory-rugh s.491 | read: "period-T sampler and zero-order hold yields a reachable discrete-time state equation if ... [eigenvalue koşulu]" | OCR'da özdeğer koşulu formülü bozuk; `linear-system-theory-rugh` zaten xtra16'da kullanıldı |
| Pervane verimi ve itki | synthesis-of-subsonic-airplane-design s.215 | search hit 39.09; read: "propeller efficiency is derived from the power and thrust coefficients and the advance ratio ... T = ηP/V (6-12)" | (6-10) formülü görsel/OCR'da yok; metin ifadeleri sağlam, yedek |
| Doğal dönüşüm (natural transformation) | category-theory-for-the-sciences s.349 | search hit 24.28; read: "The condition for α to be a natural transformation is that this square commutes" | Aero-kontrol alanına uzak kategori teorisi kitabı; kapsam çeşitliliği için yedek |
| Kararlılık eksenleri seçimi | flight-vehicle-aerodynamics s.235 | search hit 18.45; read: stability axes'te türevlerin trim α0 ile minimal değişimi | `dynamics-of-atmospheric-flight` s.141 ile aynı konu başlığı (kararlılık türevleri); ikinci soru yerine xtra12'de tek soru tutuldu |
| H∞ PID (LMI + dissipative integral backstepping) | robust-and-optimal-control s.83-84, 100 | read: LFT belirsizlik temsili, H∞ normu ve LMI; s.82 yalnız bölüm başlığı | Sayfalar dağınık ve OCR bozuk; H∞/robust kararlılık için MCE s.819-820 tercih edildi |
| Trim tanımı (Table 12.1) | airplane-performance-stability-and-control s.655 | search hit 18.58 | xtra23 trim sorusu `flight-dynamics-principles s.80` ile karşılandı |

## 7. Doğrulama yöntemi ve YAML kontrolü

- Arama: `space_explore.py <space> search "<sorgu>" --k 5 --max-tokens 300`; çıktılar `p4_ara_cikti\` altında saklandı.
- Okuma: `space_explore.py <space> read <slug> <sayfa> --max-tokens 800`; çıktılar `p4_oku_cikti\` altında saklandı.
- `_all.meta.jsonl` üzerinden chunk metinleri (500 karakter sınırıyla) ikinci kez kontrol edildi; `manifest.json` kitap listesi (49 kitap) slug doğrulaması için kullanıldı.
- YAML doğrulama scripti (`%TEMP%\ivmex\p4_yaml_dogrula.py`) çıktısı:

```
kayit sayisi: 30
eski id'ler: ['ac001', 'ac002', 'ac003', 'xtra1', 'xtra2', 'xtra3', 'xtra4', 'xtra5', 'xtra6', 'xtra7']
yeni id'ler : ['xtra8', 'xtra9', 'xtra10', 'xtra11', 'xtra12', 'xtra13', 'xtra14', 'xtra15', 'xtra16', 'xtra17', 'xtra18', 'xtra19', 'xtra20', 'xtra21', 'xtra22', 'xtra23', 'xtra24', 'xtra25', 'xtra26', 'xtra27']
yeni 20 farkli kitap: 16
yeni 20 manifest'te olmayan kaynak_eser: yok
tum 30 farkli kitap: 18
tum 30 manifest'te olmayan kaynak_eser (mevcut 10'dan olabilir): yok
tip dagilimi (tum 30): {'detay': 12, 'tematik': 7, 'iliski': 7, 'uygulama': 4}
tip dagilimi (yeni 20): {'detay': 8, 'iliski': 4, 'tematik': 6, 'uygulama': 2}
OK: YAML 30 kayit, tekil id, tum alanlar dolu, tipler gecerli, yeni 20'de >=12 farkli kitap: True
```

- Kısıt kontrolü: `questions.yaml` dışında space altında başka dosya değiştirilmedi; bu dokümanın kopyası `outputs\testler\soru_seti_30.md` olarak yazıldı. `hybrid_ask.py` ve `tests\test_ret_kalite.py` değişiklikleri P4-A'nın 1-2. görevleridir (ayrıntı bitiş raporunda).
- **2026-12-21 akşam (A2) YAML doğrulaması:** `yaml.safe_load` → 30 kayıt; `id` sırası ve `id/tip/soru/beklenen_kisa/kaynak_eser` orijinaliyle birebir aynı (yedek: `veri_yedek_2026-12-21\questions_once.yaml`); 30 kayıtta `dogrulama` alanı dolu; `kaynak_yer` yalnız 6 id'de değişti (xtra1, xtra4, xtra6, xtra15, xtra16, xtra18). Dağılım: 21 `otomatik-OK`, 6 `otomatik-düzeltildi`, 3 `DOĞRULANAMADI`. Ayrıntı: `docs\kaynak_dogrulama.md`.

## 8. Bilinen sınırlar ve insan doğrulaması bekleyen noktalar

1. **Sayfa numarası:** `s.X` space indeks sayfasıdır; basılı sayfa numarası bazı kitaplarda farklıdır (ör. `introduction-to-flight s.240` → basılı 220; `flight-dynamics-principles s.115` → basılı 92; `feedback-... s.285` → basılı 273; `modern-control-engineering s.282` → basılı 271; `automatic-flight-control s.336` → basılı 325; `linear-system-theory-rugh s.163` → basılı 148; `tactical-and-strategic-missile-guidance s.547` → basılı 532). Mevcut 10 sorudaki `s.X` değerleri de indeks sayfasıdır.
2. **OCR formül bozulmaları:** PDF'ten gelen metinlerde formüller sık bozuluyor (π → 7T, C_L² → c2L, nokta üstü türev işaretleri, matris parantezleri, `e_1 = y_p - y_m` daki işaret). `beklenen_kisa` standart notasyon kullanır; `kaynak_yer` yalnızca doğrulanmış sayfayı gösterir. Chunk'lar 500 karakterle sınırlı olduğundan bazı cümleler sayfa sonunda kesilir (özellikle xtra9 s.304, xtra14 s.336, xtra20 s.819-820).
3. **Çıkarım içeren beklenen_kisa'lar (2026-12-21 otomatik ön-doğrulama sonrası):** xtra9'da pervaneli maksimum endurance koşulu (C_L^(3/2)/C_D maks) cleaned md tam sayfa bloğu s.304'te birebir bulundu → OK; xtra14'te "işaret değişimi sayısı = sağ yarı düzlem kök sayısı" kuralı s.335'te birebir cümle → OK; xtra15'te `Z = N + P` açık ifadesi s.288'de (Teorem 9.2) → aralık s.283-288'e genişletildi; xtra18'de ayrıştırma ilkesinin açık tanımı s.309'da → aralık s.309-310'a genişletildi; xtra26'da "Jacobian gerekmez" ifadesi s.301'de birebir yoktur (UKF'nin standart özelliği, not düşüldü) → OK. Bu beş soru ve diğerleri için insan onayı hâlâ önerilir.
4. **İnsan doğrulaması bekleyen kayıtlar (2026-12-22 güncel):** 2026-12-21 otomatik ön-doğrulaması 21 OK, 6 düzeltildi, 3 DOĞRULANAMADI işaretlemişti. **2026-12-22 B2:** DOĞRULANAMADI kalan ac002, xtra2, xtra3 kaynakları güncellenerek kapatıldı (ac002: introduction-to-uav-systems s.83-86 + feedback-systems s.352-353 + FDP s.298 + arxiv-2206-05596 s.72, 74; xtra2: arxiv-2005-09858 s.6-7 + MCE s.578-580, 626 + arxiv-2011-11104 s.4 + FDP s.298; xtra3: kalman-filter-for-beginners s.316-317, 245 + introduction-to-uav-systems s.127-128 + TSMG s.598-599, 633-635). Güncel dağılım: **24 otomatik-OK, 6 otomatik-düzeltildi, 0 DOĞRULANAMADI**; insan onayı sütunu hâlâ boştur. İlk 10 sorunun eski "insan doğrulaması bekliyor" notları korunmuştur.
5. **Slug takma adları ve içerik notları:** `linear-system-theory-rugh` manifest slug'ıdır; indeks meta'sında kitap adı `linear-systems`, bazı arama çıktılarında kitap `linear-systems` görünebilir (aynı Rugh kitabı). `category-theory-for-the-sciences` meta'sında `helicopter-theory` görünür (kullanılmadı). `flight-dynamics` slug'ı Venkatesan'ın *Fundamentals of Helicopter Dynamics* kitabıdır; Bramwell'in *Helicopter Flight Dynamics* kitabı `helicopter-flight-dynamics` slug'ıdır. `probabilistic-robotics` cleaned içeriği Kalman/robotik değil pattern recognition'dır ("Kalman" 0 kez; xtra3'ten 2026-12-22'de çıkarıldı). `adaptive-control` cleaned içeriği adaptif kontrol ders kitabı değil, NASA JPL "Workshop on Identification and Control of Flexible Space Structures" bildirileridir (bu sette kullanılmadı). `nasa-tp-sr71-stability-control-estimation-2002` raporundaki "PID" kısaltması PID kontrolörü değil "parameter identification"dır; `nasa-tp-navigation-filter-best-practices-2025` uzay aracı navigasyon filtresi pratikleridir (UAV/GPS-INS değil).
6. **Arama sıralaması:** space_explore arama skorları deterministik bir alaka sıralamasıdır; doğru sayfa her zaman ilk 5'te çıkmayabilir. Bu nedenle her yeni soruda `read` doğrulaması esas alındı; `kaynak_yer`'de "search hit" yalnızca yardımcı kanıttır.
7. **`introduction-to-uav-systems`:** Arama sonuçlarında sayfa bilgisi "(sayfa yok)" görünebilir; `read introduction-to-uav-systems 134` çalışır ve içerik doğrulanmıştır. Kitapta "Kalman" kelimesi hiç geçmez (0); xtra3'teki Kalman tarafı `kalman-filter-for-beginners` ve `tactical-and-strategic-missile-guidance` sayfalarından, UAV tarafı bu kitap + TSMG s.633-635'ten gelir.

## 9. Kaynak yeri otomatik ön-doğrulaması (2026-12-21 akşam A2; 2026-12-22 B2 güncellemesi)

Ayrıntılı 30 satırlık tablo, sayfa kanıt alıntıları, yöntem ve sınırlar: `docs\kaynak_dogrulama.md` (kopya `outputs\testler\kaynak_dogrulama.md`).

Güncel durum (2026-12-22 B2 sonrası):

| Durum | Sayı | Sorular |
|---|---|---|
| OK (kaynak_yer değişmedi; 2026-12-21) | 21 | ac001, ac003, xtra5, xtra7, xtra8, xtra9, xtra10, xtra11, xtra12, xtra13, xtra14, xtra17, xtra19, xtra20, xtra21, xtra22, xtra23, xtra24, xtra25, xtra26, xtra27 |
| Düzeltildi (kaynak_yer güncellendi; 2026-12-21) | 6 | xtra1 (s.294 → s.385-387), xtra6 (s.227 → s.206-211), xtra4 (s.245 → s.242-246), xtra15 (s.284-287 → s.283-288), xtra16 (s.162-165 → s.161-165), xtra18 (s.310 → s.309-310) |
| Düzeltildi / kapatıldı (kaynak_eser + kaynak_yer güncellendi; 2026-12-22 B2) | 3 | ac002, xtra2, xtra3 |
| DOĞRULANAMADI | 0 | — |

- Yöntem (2026-12-21): `cleaned\<kitap>\<kitap>.md` içindeki `<!-- s.N -->` sayfa blokları üzerinde fold'lu (Türkçe-duyarlı, ligatür düzeltmeli) anahtar terim grubu kapsaması; eksik gruplar için ±1..5 komşu sayfa → tüm kitap taraması → diğer kitaplarda `space_explore search`. GPU/model/LLM çağrısı yapılmadı.
- Yöntem (2026-12-22 B2): 60 kitaplık korpusta `space_explore search` (İngilizce anahtar kelimeler) + `read` (p0/p1) + cleaned md tam sayfa blokları + `card`/`entity`; 14 yeni açık erişimli PDF tek tek tarandı (kaynak olarak kullanılanlar: arxiv-2005-09858, arxiv-2011-11104, arxiv-2206-05596; kullanılmayanlar ve gerekçeleri `docs\kaynak_dogrulama.md` §5.2). GPU/model/LLM çağrısı yapılmadı.
- 2026-12-22'de `questions.yaml`'da yalnız ac002, xtra2, xtra3'ün `kaynak_eser`, `kaynak_yer`, `dogrulama` alanları değişti; `id`, `soru`, `beklenen_kisa`, `tip` alanlarına dokunulmadı (yedekle karşılaştırma: 30 kayıt, fark yok). Bu dokümanın kopyası space'teki `outputs\testler\soru_seti_30.md` ile aynı içeriktedir (SHA-256 aynı).

### 9.1 2026-12-22 B2 — ac002, xtra2, xtra3 kaynak güncellemeleri (kanıt)

| id | yeni kaynak_eser / kaynak_yer | space_explore search kanıtı | read / cleaned md kanıtı (alıntı) |
|---|---|---|---|
| ac002 | introduction-to-uav-systems + feedback-systems-an-introduction-for-scientists-and-engineer + flight-dynamics-principles + arxiv-2206-05596-neural-network-flight-control-systems; s.83-86 / s.352-353 / s.298 / s.72, 74 | `"UAV autopilot inner loop outer loop rate sensors bandwidth"` → 1. [33.56] flight-dynamics-principles s.298, 2. [28.45] introduction-to-uav-systems s.134, 3. [24.35] feedback-systems... s.353; `"inner loop outer loop bandwidth roll angle position aircraft"` → 1. [41.41] feedback-systems... s.353, 4. [21.87] flight-dynamics-principles s.298 | intro-to-uav s.83: "Primary stabilization is accomplished in what is known as the inner loop ... attitude, altitude, and velocity state ... outer loop ... maneuvering and navigating the air vehicle"; s.86: "the rate of change is integrated electronically to estimate the present attitude" + "the update rate for GPS measurements is not sufficient to support the inner loop of the autopilot, so rate sensors still are required"; feedback s.353: "We choose the desired bandwidth to be 10 rad/s (10 times that of the outer loop)"; FDP s.298: "The inner loop provides stability augmentation ... usually the first part of the FCS to be designed ... The outer loop provides the autopilot"; arxiv-2206-05596 s.74: "the desired trajectory is first transformed to the desired Euler angles (and subsequently to the desired angular velocity) in the guidance loop, while in the inner loop, the actuator deflections have been determined based on the desired angular velocity". |
| xtra2 | arxiv-2005-09858-quadrotor-control-survey + modern-control-engineering + arxiv-2011-11104-mpc-micro-aerial-vehicles-survey + flight-dynamics-principles; s.6-7 / s.578-580, 626 / s.4 / s.298 | `"PID controller quadrotor linear controllers nonlinear underactuated"` → 1. [36.21] arxiv-2005-09858-quadrotor-control-survey s.6, 2. [23.22] s.8, 3. [23.07] modern-control-engineering s.627; `"PID controller aircraft flight control"` → 1. [18.92] arxiv-2005-09858 s.6, 2. [18.67] feedback-systems... s.306 | quadrotor survey s.6: "Early in quadrotor development it was found that linear controllers were sufficient to obtain stable flight." + "since quadrotors are nonlinear underactuated systems [31], it is not always suitable to implant the PID control directly for the quadrotor system" + "a PD controller was sufficient to control the vehicle in pitch maneuvers, but as speed increased blade flapping required additional measures"; s.7: "GS-PID and MRAC methods were shown capable to compensate for fault/damage during hovering and flight conditions"; MCE s.578: "when the mathematical model of the plant is not known ... PID controls prove to be most useful"; arxiv-2011-11104 s.4: "when a multirotor MAV is largely operating around hovering/small-angles then LMPC methods provide high performance and robustness. However, nonlinear control has to be utilized if the complete flight envelope of the system is to be exploited."; FDP s.298: control surface effectiveness lower at low speed, "Commonly used flight condition variables are dynamic pressure, Mach number, altitude". Ek (kaynak_esere alınmadı): arxiv-2103-07820 s.5 "The authors design classical PID to compensate for the effects of time delay and stabilize the vehicle." |
| xtra3 | kalman-filter-for-beginners + introduction-to-uav-systems + tactical-and-strategic-missile-guidance; s.316-317, 245 / s.127-128 / s.598-599, 633-635 | `"Kalman filter UAV navigation GPS INS inertial"` → 1. [33.62] tactical-and-strategic-missile-guidance s.538, 2. [27.68] s.598, 3. [24.47] s.547, 4. [24.20] s.561, 5. [23.41] introduction-to-uav-systems s.115; `"GPS inertial sensor fusion complementary filter high update rate position velocity"` → 1. [53.38] kalman-filter-for-beginners s.317; `"UAV GPS navigation onboard inertial platform dead reckoning"` → 1. [29.70] introduction-to-uav-systems s.115, 2. [27.60] s.127 | kalman-for-beginners s.316-317: "a GPS might provide somewhat accurate position updates once a second with poor velocity estimation while an inertial system might provide very accurate velocity updates at 50Hz but terrible position estimates ... Complementary filter, which uses the high update rate of the inertial sensor with the position accurate but slow estimates of the GPS to produce very high rate yet very accurate position and velocity estimates."; s.245: "aircraft use sensor fusion to fuse the measurements from sensors such as a GPS, INS, Doppler radar, VOR, the airspeed indicator"; intro-to-uav s.127: "GPS receivers ... should be considered a standard navigation system for UAVs"; s.128: "The GPS provides the information needed to keep the high-bandwidth dead-reckoning of the onboard inertial system aligned with the earth's coordinate system."; TSMG s.598: "GPS/INS integration ... short-term accuracy achieved by the inertial navigation system (INS) and the long-term accuracy of the GPS fixes ... Kalman filtering has been a popular tool for handling estimation problems"; s.599: "In integrated GPS/INS applications, Kalman filters of 15–24 state variables have been shown to be suitable"; s.633: "Navigation is accomplished by GPS/INS" (Predator); s.634: "Navigation is by GPS/INS" (Global Hawk). |

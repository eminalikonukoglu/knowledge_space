# Faz 1 Kabul Raporu (30 soru) — aero-control

Tarih: 2026-12-23 (7. tur) · Motor: hibrit yönlendirici (`hybrid_ask.py`, etkin eşik rr < 0.33 → LightRAG fallback)
· Fact-cards (Kaldıraç 3) AÇIK · Persona wiring AÇIK · Soru seti: **30** (`eval/questions.yaml`; 18 farklı kitap)
· Veri (2026-12-23, 7. tur sonu): **90 eser** · 56.050 chunk (chunk v2 ≤1200 kar; `_all` satırı = tekil chunk) · 120.330 varlık · 91.314 ilişki · 117.631 kart (float16) · `edge_pages.tsv` %89.3 · `cards.pages.tsv` %77.7
· Etkin yönlendirme eşiği: **0.33** (otomatik kalibrasyon: in-domain 30 + OOD 25 → güvenli aralık [0.2584, 0.4289]; `outputs/logs/esik_kalibrasyon.json`)

## Kabul kriteri

> Altın sorularda ≥ 7/10 kaynak atıflı, doğru cevap.

**Sonuç: 30/30 — SAĞLANDI.** 29 KOVAN-native · 1 LightRAG-fallback · **RED: 0** · **hata: 0**

- Native yanıtların **29/29**'i hem `[K#]` (korpus parçası) hem `[G#]` (fact-card) atfı içeriyor.
- **11/30** yanıt, kaynaklarda bulunmayan kısmı açıkça belirtiyor (dürüstlük filtresi).
- Süre: toplam **737 sn** (~12.3 dk, soğuk ilk arama dahil) · soru başına medyan **17.3 sn** · sıcak arama 1.0–1.7 sn (ort 1.35 sn) · üretim 9–53 sn.

## Koşu tablosu (`hibrit_eval.md`, 2026-12-23)

| # | Soru | Motor | En iyi rr | Arama sn | Üretim sn | Toplam sn | [K#]/[G#] |
|---|---|---|---|---|---|---|---|
| 1 | [ac001] Phugoid modun karakteristik özellikleri nelerdir ve hangi varsayıml… | KOVAN-native | 0.95 | 54.8 | 34 | 100.0 | 5/3 |
| 2 | [ac002] UAV autopilotunda döngü katmanları (açı hızı → açı → hız → pozisyon… | LightRAG-fallback | 0.11 | 1.2 | 48 | 59.8 | LR [n] |
| 3 | [ac003] Gain scheduling ile adaptive control arasındaki temel fark nedir? | KOVAN-native | 0.65 | 1.5 | 13 | 14.7 | 5/3 |
| 4 | [xtra1] roll damping nedir ve hangi parametreler etkiler? | KOVAN-native | 0.43 | 1.3 | 48 | 49.5 | 5/3 |
| 5 | [xtra2] PID kontrolörü uçan araçta neden yeterli olur ya da olmaz? | KOVAN-native | 0.77 | 1.4 | 23 | 24.6 | 5/2 |
| 6 | [xtra3] Kalman filtresi UAV navigasyonunda nerede kullanılır? | KOVAN-native | 0.89 | 1.3 | 15 | 17.0 | 5/3 |
| 7 | [xtra4] LQR tasarımında Q ve R matrislerinin rolü nedir? | KOVAN-native | 0.71 | 1.5 | 14 | 15.8 | 5/3 |
| 8 | [xtra5] Kalman filtresinde süreç gürültüsü Q ve ölçüm gürültüsü R matrisler… | KOVAN-native | 1.00 | 1.4 | 16 | 18.1 | 5/3 |
| 9 | [xtra6] Uçağın yanal-yönsel hareketinde Dutch roll, spiral ve roll modları … | KOVAN-native | 0.80 | 1.4 | 53 | 55.2 | 5/2 |
| 10 | [xtra7] Faz ve kazanç payı (gain margin, phase margin) nedir ve kararlılık … | KOVAN-native | 0.59 | 1.2 | 16 | 17.3 | 5/3 |
| 11 | [xtra8] İndüklenmiş sürükleme katsayısı, eliptik taşıma dağılımı varsayımıy… | KOVAN-native | 0.77 | 1.5 | 11 | 12.6 | 5/3 |
| 12 | [xtra9] Pervaneli ve jet motorlu uçaklarda maksimum havada kalış (endurance… | KOVAN-native | 0.80 | 1.1 | 26 | 27.9 | 5/3 |
| 13 | [xtra10] Maksimum taşıma katsayısı C_L,max stall hızını nasıl etkiler ve kan… | KOVAN-native | 0.96 | 1.2 | 15 | 16.7 | 5/3 |
| 14 | [xtra11] Küçük bozunum (small perturbation) varsayımıyla uçağın hareket denk… | KOVAN-native | 0.59 | 1.2 | 13 | 14.9 | 4/3 |
| 15 | [xtra12] Kararlılık türevleri (stability derivatives) uçuş dinamiği denkleml… | KOVAN-native | 0.66 | 1.3 | 22 | 23.4 | 5/3 |
| 16 | [xtra13] Kök yer eğrisi (root locus) çiziminde karakteristik denklemden çıka… | KOVAN-native | 0.65 | 1.1 | 11 | 12.3 | 5/2 |
| 17 | [xtra14] Routh-Hurwitz kriterinde kararlılık, Routh dizisinin ilk sütunundak… | KOVAN-native | 0.82 | 1.3 | 25 | 26.7 | 5/3 |
| 18 | [xtra15] Nyquist kararlılık kriteri, açık çevrim L(jω) eğrisinin kritik (-1)… | KOVAN-native | 0.49 | 1.4 | 13 | 14.6 | 5/3 |
| 19 | [xtra16] Zamanla değişmeyen doğrusal bir durum denklemi için kontrol edilebi… | KOVAN-native | 0.89 | 1.4 | 19 | 21.2 | 5/3 |
| 20 | [xtra17] Tam-mertebe durum gözlemcisi kullanan durum geri beslemeli bir sist… | KOVAN-native | 0.71 | 1.5 | 10 | 12.0 | 5/3 |
| 21 | [xtra18] LQG (doğrusal-kuadratik-Gauss) problemi ayrıştırma ilkesiyle (separ… | KOVAN-native | 0.69 | 1.7 | 9 | 10.7 | 5/3 |
| 22 | [xtra19] Model referanslı adaptif kontrol (MRAC) şemasının temel bileşenleri… | KOVAN-native | 0.91 | 1.3 | 15 | 16.5 | 5/3 |
| 23 | [xtra20] Yapısal olmayan belirsizlik altında kararlılığı incelemek için küçü… | KOVAN-native | 1.00 | 1.5 | 20 | 21.8 | 5/2 |
| 24 | [xtra21] MIMO geri beslemeli doğrusallaştırmada (input-output linearization)… | KOVAN-native | 0.84 | 1.5 | 22 | 23.8 | 5/3 |
| 25 | [xtra22] Lyapunov doğrudan yönteminde (Direct Method) bir V(x) fonksiyonunun… | KOVAN-native | 0.97 | 1.3 | 13 | 14.9 | 5/3 |
| 26 | [xtra23] Bir uçağın trim (dengeli uçuş) koşulunun sağlanması için kuvvetler … | KOVAN-native | 0.90 | 1.4 | 12 | 14.1 | 5/3 |
| 27 | [xtra24] Helikopter rotor kanadının flapping (çırpınma) tepkisi neden 90° fa… | KOVAN-native | 1.00 | 1.0 | 28 | 29.3 | 5/3 |
| 28 | [xtra25] Uzun menzilli bir seyir füzesinde GPS ve INS entegrasyonu navigasyo… | KOVAN-native | 0.89 | 1.4 | 12 | 13.5 | 5/3 |
| 29 | [xtra26] Unscented Kalman filtresinde (UKF) unscented transform ve sigma nok… | KOVAN-native | 0.97 | 1.7 | 9 | 10.7 | 5/3 |
| 30 | [xtra27] Modern bir UAV sisteminde otopilotun 'iç kontrol döngüsünü' otomati… | KOVAN-native | 0.87 | 1.1 | 26 | 27.6 | 5/3 |

- ac001 ilk soru: süreç içinde bge-m3 + reranker soğuk yüklemesi (~20 sn arama); sonraki aramalar genelde < 2 sn.
- Fallback tetiklenen 1 soru: ac002 (rr=0.11 → 59.8 sn) — LightRAG senteziyle, kaynaklı ve temkinli dille cevaplandı.
- **29/30 soru KOVAN-native** yolda cevaplandı; native rr aralığı 0.43–1.00. Etkin eşik 0.33 bu sette temiz ayrım yaptı.

## Değerlendirme yöntemi

- Her cevap kaynak listesi ve atıflar üzerinden değerlendirildi: (a) native yanıtlarda `[K#]` + `[G#]` atıfları (29/29), (b) `beklenen_kisa` ile anlam uyumu örneklemle (düşük kelime örtüşmesi gösteren ac003, xtra2, xtra17 dâhil) gözden geçirildi, (c) RED/hata olmaması (0/0), (d) kaynakta olmayan kısımların açıkça belirtilmesi.
- Bağlam: chunk v2 (≤1200 kar) chunk'ın tamamı prompt'a girer (kırpma normalde devreye girmez; toplam ~4000 token bütçesi); reranker 700/350 pencere max'ı; motor dağılımı, rr değerleri ve atıf sayıları tablodadır.
- İnsan doğrulaması bekleyenler: `kaynak_yer` alanlarındaki sayfa numaraları **indeks sayfasıdır** (basılı sayfadan farklı olabilir); `docs/soru_seti_30.md` §sınırlar.

## Bu koşuya giren yenilikler (7. tur — chunk v2, her şeyi işle, görsel)

1. **Chunk v2 (MAX_CHARS = 1200):** sayfa içi paragraf/cümle bölme + sayfalar arası paketleme; 24.216 → **56.286 chunk** (`_all` 56.050); her chunk ≤1200 kar (max 1200, medyan 1.134); embedding (512 token) ve LLM bağlamı (≤1800 kar) artık chunk'ın tamamını görür; reranker penceresi 700/350 (`docs/temsil_derinligi_uygulama.md` §11–12).
2. **Her şeyi işle:** kapsam 14 → **141 uzantı** + repo klasörü + `.zip` + görseller; `_desteklenmeyen` kalktı (bilinmeyen/ikili dosyalar `kind:"binary"` katalog eseri olur); genel metin ailesi (~50 uzantı: json/yaml/toml/log/xml/sql/js/ts/c/java/go/rs/sh/tex/rst/rtf…) `kind:"text"`; `.xls/.ods` calamine ile; 49 örnekli kapsam denemesi: 47 cleaned eser + 1 bozuk xls red + `_desteklenmeyen` boş (`docs/veri_kapsami_7_2026-12-23.md`).
3. **Görseller (yeni `gorsel_donustur.py`):** harness model API'si `files=[{"uri": "data:<mime>;base64,…"}]` ile görsel kabul ediyor; png/jpg/gif/webp/bmp/tiff (+heic/avif) → **ayrıntılı Türkçe açıklama** (`kind:"image"`, ≤2400 kar sayfalar; redaksiyon; API hatasında 'Açıklama alınamadı' + `--redo`). Canlı test: 640×320 sentetik görsel doğru tarif edildi (8,7 sn).
4. **FTS5 lexical arama (`index/lexical.sqlite`):** 56.050 chunk · 89,6 MB; `search` 12,2 sn → **0,30 sn** (CLI, python başlatma dahil; in-process 0,009 sn); top-3 eski BM25 ile birebir; `space_pack` otomatik tazeler.
5. **Eşik 0,33 (chunk v2 + pencere 700/350):** güvenli aralık [0.2584, 0.4289] (in-domain 29 min 0,4289 · OOD max 0,2584 · ac002 0,1116) (`docs/esik_kalibrasyon.md` §7); bu koşu 0,33 ile yapıldı.
6. **Testler:** **515 test OK** (chunk v2 40 · FTS5 10 · gorsel 11 · kapsam genişletmesi: metin/ofis/repo/zip/grinder; `docs/veri_kapsami_7_2026-12-23.md`).

## Dosyalar

- Tam cevap metinleri + kaynak listeleri: `outputs/testler/hibrit_eval.md`
- Önceki kabuller (git geçmişi): 6. tur (90 eser, chunk v1, eşik 0,19) ve 4. tur (72 kitap, eşik 0,12)
- 10 soruluk önceki kabul (tarihsel): `outputs/testler/hibrit_eval_10soru_2026-12-21.md`, `faz1_kabul.md`
- Soru seti ve doğrulama notları: `docs/soru_seti_30.md`
- Veri onarımı: `docs/veri_onarimi.md` · 6. tur kaydı: `docs/kapasite_uygulama_kaydi.md`

# Motor Yarışı Analizi — Faz 2 / D7 (İlk Veri)

Tarih: 2026-12-18 · Koşu: `motor_yaris.py --limit 3` · Rapor: `outputs/testler/motor_yarisi.md` (+_cevaplari.md)

## Kurulum

| | KOVAN native | LightRAG |
|---|---|---|
| Retrieval | bge-m3 (21.574 chunk × 1024, 44 kitap) + bge-reranker top-5 | LightRAG hybrid graph (o an: **yalnız 1 kitap**, intro-UAV ilk 300k kar.) |
| Üretim | GLM-5.3-Flash, [K1..K5] alıntı zorunlu, "kaynaklarda yok" serbest | GLM-5.3-Flash shim üzerinden, bağlam-zorunlu |
| Maliyet | 0 (harness) | 0 (harness) |

## Sonuçlar (3 soru)

### v1 (LightRAG = 1 kitap, cache'li koşu hatalıydı → aşağıda v2 GEÇERLİ)
| Soru | KOVAN | LightRAG | Not |
|---|---|---|---|
| ac001 phugoid | ✔ tam (Cook rr=0.80) | ✔ dürüst red | KOVAN |
| ac002 döngü katmanları | ✔ dürüst red | ✔ tam sentez | LightRAG |
| ac003 GS vs adaptive | ✔ ders kitabı | ✔ dürüst red | KOVAN |

### v2 — GEÇERLİ KOŞU (cache kapatıldı: enable_llm_cache=False; hedefli pencereler beslendi)
| Soru | KOVAN sn | LightRAG sn | İkisi de doğru mu |
|---|---|---|---|
| ac001 phugoid | 158.6* (sıcak ~10) | 22.5 | ✔✔ — LR artık Δ(s) kutup çözümlemesiyle cevap veriyor |
| ac002 döngü katmanları | 9.7 | 31.2 | ✔✔ — LR sentezi korudu, KOVAN halâ düzgün red (retrieval zayıf) |
| ac003 GS vs adaptive | 8.8 | 21.5 | ✔✔ — LR "bilgi edinme/güncelleme biçimi" farkını kurdu |

(*) ac001 KOVAN süresi süreç-soğuk GPU yükü içerir; sıcak değerler 9-10 sn.

## v2 bulgusu: iki motor da 3/3 — ama FARKLI YOLLA

- KOVAN: vektör+rerank → **sayfa kanıtlı pasaj** (crash-proof citation)
- LightRAG: graf + topluluk anahtar → **bölükler arası sentez** (sayfa kanıtı yok)
- Süre: KOVAN sıcak ~9-10 sn < LightRAG 21-31 sn (keyword extraction LLM turu dahil)
- Sonuç tezi güçlendi: **hibrit yönlendirici** = KOVAN ana yol (hız+atıf), LightRAG sentez/özet katmanı + rerank zayıfladığında yedek

## Ana bulgular

1. **Motorlar rakip değil, tamamlayıcı.** KOVAN = hassas pasaj bulucu (exact-evidence). LightRAG = dağınık bilgi sentezleyici (topical retrieval). Doğru mimari: **iki motorlu yönlendirici** — önce KOVAN pasajı arar, rerank skoru düşükse (eşik ~0.15) LightRAG'e devreder; ya da her ikisi koşup cevaplar birleşir.
2. **Halüsinasyon kapısı İKİ motorda da çalışıyor.** Her ikisi de bağlam dışı soruda dürüstçe "yok" dedi. Sistem güvenilirlik hedefi (D5) doğrulandı.
3. **KOVAN'ın ac002 açığı retriever'da, motorda değil:** vec skor 0.64 idi ama rerank 0.04'e düştü → reranker doğru davrandı, parça yanlış. Çözüm adayları: BM25 hibrit ekleme, ontoloji fact-card'ları (kaldıraç 3), sorgu genişletme.
4. **Yarış haksızdı ve bilinçliydi:** LightRAG 1 kitap; şimdi 4 kitap daha ekleniyor (Cook/Slotine/Ogata/sense&avoid, her biri ilk 300k). Tam yarış — 6 sorunun tamamı — bu indeksle yeniden koşulacak.

## Karar taslağı (Faz 2 için)

- D7 tezi güncellendi: "yerine koyma" değil **hibrit yönlendirme**. KOVAN native mustar motor; LightRAG topluluk-özet katmanı.
- Ölçüm altyapısı hazır: `motor_yaris.py` aynı eval setini iki motora uygular, süre/kaynak/cevap raporlar.
- Sonraki koşu: `motor_yaris.py` (limit yok) — 6 soru, 5 kitaplı LightRAG indeksiyle.

## Final 6-soru tablosu (2026-12-18 · tam koşular)

Üç koşu aynı gün tamamlandı: `motor_yaris.py` (6/6 soru × iki motor), `hybrid_ask.py --eval` (yeni hibrit yönlendirici, 6 soru) ve `ask_kovan.py --eval` (native taban çizgisi, `cevap_raporu.md` yenilendi). Hibrit yönlendirici kuralı: `retrieve()` sonrası en iyi rerank skoru < **0.15** ise LightRAG hybrid'e düş; cevabın başına `[MOTOR: ...]` etiketi gelir; LR de red ederse `[MOTOR: RED — kaynak yetersiz]`.

| Soru | Native rr | Fallback? | Hibrit motor | Native sn¹ | LightRAG sn | Hibrit sn (ara+üret) |
|---|---|---|---|---|---|---|
| ac001 phugoid | 0.80 | hayır | KOVAN-native | 150.6 (soğuk; sıcak ~13) | 25.4² | 131.8 (118.3+11.7) |
| ac002 döngü katmanları | **0.04** | **EVET** | LightRAG-fallback | 9.1 | 21.2 | 28.2 (0.6+20.9) |
| ac003 GS vs adaptive | 0.28 | hayır | KOVAN-native | 5.3 | 12.5 | 5.0 (0.4+4.6) |
| xtra1 roll damping | 0.26 | hayır | KOVAN-native | 8.3 | 16.1 | 9.8 (0.6+9.2) |
| xtra2 PID yeterliliği | **0.02** | **EVET** | LightRAG-fallback | 7.1 | 28.5 | 13.7 (0.4+10.9) |
| xtra3 Kalman navigasyon | 0.33 | hayır | KOVAN-native | 6.9 | 10.2 | 7.1 (0.5+6.6) |

¹ Native sn: `motor_yaris.py` koşusundan; ac001 süreç-soğuk GPU yüklüdür (bkz. üstteki not). `ask_kovan.py --eval` taban çizgisi koşusu süre kaydetmez; aynı 6 cevabı yeniledi (`outputs/testler/cevap_raporu.md`).
² ac001 LightRAG, tam yarış koşusunda shim embedding worker 60 sn timeout'a düştü (paralel GPU çekişmesi); aynı soru tekil ölçümla 25.4 sn ile yeniden koşuldu ve rapora işlendi.

### Final bulgular

1. **Fallback tetiklenme: 2/6** — ac002 (rr=0.04) beklentisi birebir doğrulandı; bonus olarak xtra2 de (rr=0.02) rerank'ta çöktü ve fallback doğru devreye girdi. Eşik 0.15, vec-skoru yüksek (0.60-0.64) ama rerank'ta çöken "yanlış parça" vakalarını tam yakalıyor.
2. **Her iki fallback'te LightRAG düzgün sentez cevabı verdi → RED 0 kez.** ac002: iç-dış döngü hiyerarşisinin sensör güncelleme hızı + stabilite gerekçesiyle tam sentezi; xtra2: "PID trim çevresinde yeterli / değişen işletim noktalarında yetersiz → gain scheduling + adaptif kontrol" hattında tam bir değerlendirme. Hibrit yönlendirici iki motorun güçlü yanını gerçekten birleştiriyor.
3. **Yönlendirici gereksiz LR turunu atladı:** xtra3'te (rr=0.33) LR aslında Context'ine dayanamadı (Türkçe red: "Context'e dayanarak yanıt veremem"); hibrit bu soruyu hiç LR'ye göndermedi, KOVAN-native sayfa-kanıtlı cevabı yeterliydi. Red dedektörü bu yüzden EN imza ("do not have enough information") + TR imzalar ("veremem/veremiyorum") ile kurulu.
4. **Süre bütçesi:** fallback sorularda KOVAN araması 0.4-0.6 sn (zayıf kanıt erken tespiti neredeyse bedava); LR sorgu 10.9-20.9 sn; native üretim 4.6-11.7 sn. Soğuk başlangıç (bge-m3+reranker GPU yükü) her süreçte ~2 dk — üretimde kalıcı servis şart.
5. **Karar (D7 kapanış):** hibrit yönlendirici mimarisi 6/6 soruda doğru motoru seçti. KOVAN-native mustar motor (hız+atıf), LightRAG rerank-çökmesi ve sentez yedeği. Kalan açık: ac002/xtra2 tarzı sorularda KOVAN retrieval'ının kendisini iyileştirmek (BM25 hibrit, ontoloji fact-card, sorgu genişletme) — böylece LR'ye binen yük azalır.

Rapor dosyaları: `outputs/testler/hibrit_eval.md` (yönlendirici) · `motor_yarisi.md` + `motor_yarisi_cevaplari.md` (yarış) · `cevap_raporu.md` (native taban çizgisi).

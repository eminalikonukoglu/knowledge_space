# Korpus Öğütme 3 — 2026-12-22 (6. tur: 18 PDF + naval OCR + tam metin + graf/kart kapanışı)

Bu belge 5. turun yarım kalan veri hattının **6. tur kapasite uygulamasıyla birlikte** kapanışını kaydeder:
3. dalga 18 açık PDF + naval OCR md'si indekse girdi; `t[:500]` kırpması kaldırıldı (tam metin meta);
naval eski graf kayıtları temizlenip yeniden çıkarıldı; kartlar/paket v2/eşik yenilendi.
Kod tarafı (5 ajan) kaydı: `docs/kapasite_uygulama_kaydi.md`; plan: `docs/kapasite_uygulama_plani_5ajan.md`.

## 1. Özet (önce → sonra)

| Katman | Önce (4. tur sonu) | Sonra (6. tur sonu) |
|---|---|---|
| cleaned eser | 72 (69 PDF + 3 md) | **90** (87 PDF + 3 md) |
| ham kaynak | 87 PDF (18 convert bekliyor) | 87 PDF (tümü işlendi) + 3 md |
| kitap chunk toplamı | 23.628 (naval eski 21 dahil) | **24.219** (naval 362 + yeni 18 kitap 250) |
| `_all` vektör satırı | 23.616 (metin 500 kar) | **24.216** (tam metin; 3 birebir kopya düşürüldü) |
| `_all.meta.jsonl` | 13,5 MB | **54,9 MB** (medyan 2.046 kar, 500'de kesik %0,1) |
| bilgi grafiği | 116.171 varlık / 87.283 ilişki | **120.330 varlık / 91.314 ilişki** |
| kanıt→sayfa | %89,0 (77.708) | **%89,3** (81.534 / 91.314) |
| fact-cards | 113.588 (float16 222 MB) | **117.631** (float16 229,7 MB) |
| kart→sayfa (`cards.pages.tsv`) | %76,8 (87.846 satır) | **%77,7** (91.381 satır) |
| toc / entity_index | 1.556 / 113.114 | **1.727 / 117.126** |
| etkin rr eşiği | 0,12 | **0,19** (güvenli aralık [0,1376, 0,2600]) |
| test | 189 (4. tur) → 227 (5. tur taban) | **459** (6. tur sonu) |
| 30 soru eval | 30/30 (29 native + 1 fallback, 0,12) | bkz. §3 |

## 2. Adımlar ve süreler (gerçek space `D:\kovan\spaces\aero-control`)

| # | Adım | Komut / araç | Süre | Sonuç |
|---|---|---|---|---|
| 1 | Meta onarımı (tam metin, yeniden gömme yok) | `meta_onar.py <space>` | 9,1 sn | 71 kitap onarıldı (npy'a dokunulmadı), 1 naval `yeniden_gomme_gerekli`; `_all` 23.616 → **23.625** (tam metin dedupe: CCS'in 9 eski kopyası geri geldi, atmosfer 1 + füze 2 kopya düştü); 53,3 MB; medyan 2.046 kar; 500'de kesik oranı 0,001; yedek `index/vector/_meta_bak_20261222_160558/`; rapor `outputs/logs/meta_onar_20261222_160558.json` |
| 2 | 18 yeni PDF + bayat `helicopter-flight-dynamics` | `marker_runner.py` | ~2 dk | 19/19 **native** (metin katmanlı; 18 yeni 277 s. + helicopter 680 s.), hata 0; `done()` tazelik kapısı md'si 12-18'den eski olan helicopter'ı yeniden dönüştürdü → md birebir aynı (sha1 `eb631838…`, yeniden gömme yok); cleaned **72 → 90** |
| 3 | Naval eski vektörü yedek + tam indeks | `_bak_naval_20261222_160753` → `build_vector_index.py` | 20 sn (model yükleme 14 sn) | 71 kitap stamp ile atlandı; 19 kitap gömüldü (naval **362** + 18 yeni **250** = 612 chunk); `_all.npy` **(24.216, 1024)** 94,6 MB; `_all.meta.jsonl` 54,9 MB; 90 stamp; `_all` = 24.219 − 3 kopya |
| 4a | Naval eski graf temizliği | `batch_extract.py --kitap aerodynamics-for-naval-aviators --temizle` | ~2 sn | 289 varlık + 125 ilişki satırı silindi; state'ten kitap hash'leri; yedek `outputs/logs/_graf_bak_20261222_160908/` (ham graf 150.607 → 150.318 varlık, 89.908 → 89.783 ilişki) |
| 4b | Graf çıkarımı — tur 1 | `batch_extract.py --batch-size 5 --workers 6` | ~36 dk (16:10–16:46) | `budanan=1313`; 14.066 kitap penceresi, todo 442 → 89 batch: **75 ok, 14 başarısız (70 chunk)** — `hata:None` 7, `json:JSONDecodeError` 7 |
| 4c | Graf — retry 1 | `--batch-size 2 --workers 4` | ~4 dk | 35 batch (70 chunk): 34 ok, 1 başarısız (2 chunk, `JSONDecodeError`) |
| 4d | Graf — retry 2 | `--batch-size 1 --workers 1` | ~1 dk | 2/2 ok → **todo 0**, state **14.066** kitap penceresi (13.871 → 14.066: naval 247 + yeni 195 pencere; eski naval 21 chunk'ın pencereleri + bayatlar temizlendi) |
| 5 | Graf normalizasyonu | `graf_norm.py` | ~5 sn | **120.330 varlık / 91.314 ilişki** (bozuk satır atlandı: varlık 534, ilişki 358; düşük kalite/atılan 38.669); naval 2.333 varlık / 2.365 ilişki (eski 222/125 idi); yeni 18 kitap ≈ 1.816 varlık / 1.666 ilişki |
| 6 | Kanıt→sayfa | `kanit_sayfa.py <space>` | 22,5 sn | 91.314 kenar → **81.534 eşleşme (%89,3)**; `edge_pages.tsv` 3,9 MB |
| 7 | Kartlar (tam rebuild) | `build_fact_cards.py` | 785 sn (embedding 742 sn) | **117.631 kart** (float16 229,7 MB; NaN 0; `cards.jsonl` 117.631 satır = `cards.npy` 117.631); eski kartlar `_bak_20261222_170149/` |
| 8 | Kart→sayfa | `kart_sayfa.py <space>` | 6,4 sn | 91.314 kenarlı 81.534 kenar → 91.381 ad satırı; **90.776 kart (%77,2)**; `cards.pages.tsv` 8,1 MB (91.381 veri satırı, %77,7 oran) |
| 9 | Paket v2 | `space_pack.py <space>` | 7,2 sn | `manifest.json` 28,9 KB **`kovan-space/2`** (counts/kinds/layers/books), `index/space_map.json` 42,4 KB (9 katman + yeni komutlar), `toc.jsonl` 1.727 satır, `entity_index.tsv` 117.126 satır (16,3 MB), `SPACE_GUIDE.md` 5,6 KB; bölüm başlığı olan kitap 5/90 (naval dahil) |
| 10 | Eşik kalibrasyonu (1. deneme — hatalı) | `esik_kalibrasyon.py` | 103 sn | Tam metin + 512 token reranker: xtra17 0.8461→0.0213; `max_ood=0.1186 ≥ min_native=0.0213` → **örtüşme, `onerilen_esik=null`**; çıktı `_esik_bak_20261222_171542/` altına yedeklendi |
| 11 | Reranker pencere düzeltmesi | `ask_kovan.rerank_puanla` (500 kar / 250 adım pencere, **max**; tek predict partisi) | — | 12 yeni test (`test_rerank_pencere.py`); xtra17 0.8461, xtra11 0.4096, ac001 0.4207, xtra2 0.9097; OOD gökdelen 0.0248, rüzgar 0.0559; ~1,5–2,2 sn/sorgu |
| 12 | Eşik kalibrasyonu (2. deneme — geçerli) | `esik_kalibrasyon.py --mevcut-esik 0.12 --md …` | 161,3 sn | 29 native-beklenen: min 0,2600 · medyan 0,9004 · max 0,9964; ac002 0,0633; OOD 25: max 0,1376; **güvenli aralık [0,1376, 0,2600] → önerilen eşik 0,19** (0,12 ile OOD 24/25 fallback'ti → yönlendirme değişir) |
| 13 | 30 soru eval | `hybrid_ask.py --eval` (etkin eşik 0,19) | ~26 dk (17:24–17:51) | **30/30** — 29 native + 1 fallback (ac002 rr 0,06) · 0 RED · 0 hata (bkz. §3) |

## 3. 30 soru kabul eval'i (etkin eşik 0,19)

`hibrit_ask.py --eval` (etkin eşik 0,19): **30/30 atıflı doğru — 29 KOVAN-native + 1 LightRAG-fallback (ac002, rr=0,06) · 0 RED · 0 hata**. Toplam **1.574 sn** (~26,2 dk; soğuk ilk arama 33,6 sn dahil) · soru başına medyan **43,4 sn** · sıcak arama 1,9–2,9 sn (ort 2,37 sn) · üretim 17–173 sn. Native yanıtların **29/29**'u hem `[K#]` hem `[G#]` atfı içeriyor; 15/30 yanıt kaynakta olmayan kısmı açıkça belirtiyor (dürüstlük). Native rr aralığı **0,26–1,00**; eşik 0,19 temiz ayrım yaptı (ac002 0,06 < 0,19). Rapor: `outputs/testler/faz1_kabul_30.md` · `docs/faz1_kabul_30.md`; tam cevaplar `outputs/testler/hibrit_eval.md` (175 KB).

Not (önceki tura göre): süre 785 → 1.574 sn (LLM üretim süreleri bu koşuda daha uzundu: 17–173 sn); native sayısı 29'da, fallback 1'de (ac002) sabit; xtra17 0,85 (eski 500-kar döneminde 0,99 idi, tam metin + pencere max ile geri kazandı); ac001 0,93; xtra2 0,91; ac003 0,92.

## 4. Notlar / dönen sorunlar

- **Reranker tam metin çöküşü (kritik bulgu, düzeltildi):** P0-1 sonrası `ask_kovan.retrieve` reranker'a tam chunk metnini veriyordu; `CrossEncoder(max_length=512)` uzun pasajlarda skorları çökertti (xtra17 0.8461→0.0213) ve ilk kalibrasyon örtüşme verdi. Çözüm: `pencere_bol` (500 kar / 250 adım) + `rerank_puanla` (pencerelerin max'ı) — eski ayrım geri geldi; kalibrasyon 0,19 önerdi. Ayrıntı: `docs/temsil_derinligi_uygulama.md` §10, `docs/esik_kalibrasyon.md` §6.
- **Graf JSON hataları:** İlk turda 14 batch (70 chunk) LLM yanıtı ayrıştırılamadı / boş döndü (`hata:None` 7, `JSONDecodeError` 7); iki retry turuyla (batch 2→1) 442/442 pencere tamamlandı. `graf_norm` ham graf dosyalarında 534 varlık + 358 ilişki bozuk satır atladı (önceki turlardan kalma olabilir; temiz graf etkilenmedi).
- **Bayat `helicopter-flight-dynamics`:** md mtime 12-18, PDF mtime 12-21 → yeni `done()` tazelik kuralı yeniden dönüştürdü; native çıktı birebir aynı (sha1 aynı), vektör/graf etkilenmedi.
- **Naval:** eski 21 chunk'lık vektör + 222 varlık/125 ilişki tamamen gitti; yeni md 420 sayfa → **362 chunk**, graf 2.333 varlık / 2.365 ilişki; `toc` naval bölüm başlıklarını artık içeriyor (bölüm başlığı olan kitap 3→5).
- **5 bozuk OCR kitap:** `marker_runner.native_kalite` 5 kitabı (aircraft-flight-dynamics-and-control, adaptive-control, nonlinear-systems, optimal-state-estimation, aeroelasticity) reddediyor (67/67 temiz kabul); verilerine bu turda dokunulmadı — yeniden OCR 7. tur GPU gece işi.
- **Yedekler (silinmedi):** `index/vector/_meta_bak_20261222_160558/`, `index/vector/_bak_naval_20261222_160753/`, `outputs/logs/_graf_bak_20261222_160908/`, `index/fact_cards/_bak_20261222_170149/`, `outputs/logs/_esik_bak_20261222_171542/`.
- **Uzantılar:** `manifest.json` v2 (`counts` yeni alanlar 0: sembol/tablo/slayt/repo/kod — bu petekte henüz ofis/kod eseri yok); `space_explore books` 90 eseri 1200 token bütçesinde tam sığdırıyor; `overview` 9 katmanı gösteriyor.

## 5. Doğrulama komutları (örnek)

```powershell
$env:KOVAN_SPACE='D:\kovan\spaces\aero-control'; $env:HF_HOME='D:/kovan/models/hf'; $env:HF_HUB_OFFLINE='1'; $env:TRANSFORMERS_OFFLINE='1'
& "D:/kovan/.venv/Scripts/python.exe" scripts\meta_onar.py "D:\kovan\spaces\aero-control" --kuru-kosu
& "D:/kovan/.venv/Scripts/python.exe" scripts\build_vector_index.py
& "D:/kovan/.venv/Scripts/python.exe" scripts\batch_extract.py --batch-size 5 --workers 6
& "D:/kovan/.venv/Scripts/python.exe" scripts\graf_norm.py
& "D:/kovan/.venv/Scripts/python.exe" scripts\kanit_sayfa.py "D:\kovan\spaces\aero-control"
& "D:/kovan/.venv/Scripts/python.exe" scripts\build_fact_cards.py
& "D:/kovan/.venv/Scripts/python.exe" scripts\kart_sayfa.py "D:\kovan\spaces\aero-control"
& "D:/kovan/.venv/Scripts/python.exe" scripts\space_pack.py "D:\kovan\spaces\aero-control"
& "D:/kovan/.venv/Scripts/python.exe" scripts\esik_kalibrasyon.py --mevcut-esik 0.12 --md "D:\kovan\spaces\aero-control\outputs\testler\esik_kalibrasyon.md"
& "D:/kovan/.venv/Scripts/python.exe" -u scripts\hybrid_ask.py --eval
```

Sonuç özeti: `manifest.json` → `counts = {books: 90, chunks: 24216, entities: 120330, relations: 91314, cards: 117631, …}`, `edge_pages.tsv` %89,3, `cards.pages.tsv` %77,7, etkin eşik 0,19.

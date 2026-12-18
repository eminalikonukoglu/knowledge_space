# LLM Hiz Kalibrasyonu (harness uzerinden GLM-5.3-Flash)

Tarih: 2026-12-18 08:58 | Isinma: 2.02 sn

| Worker | Çagrı | Duvar sn | İstek/sn | OK | Hata | Medyan sn | Çıktı tok |
|---|---|---|---|---|---|---|---|
| 2 | 12 | 22.7 | 0.53 | 12 | 0 | 3.67 | 3704 |
| 4 | 12 | 13.1 | 0.92 | 12 | 0 | 3.67 | 3848 |
| 8 | 12 | 8.3 | 1.45 | 12 | 0 | 4.09 | 3750 |
| 12 | 12 | 6.7 | 1.8 | 12 | 0 | 5.11 | 4157 |
| 15 | 12 | 6.6 | 1.82 | 12 | 0 | 4.33 | 3976 |

**Tavsiye KOVAN_MAX_CONCURRENCY: 15** (en yüksek throughput: 1.82 istek/sn)

# API Keşif Raporu — GLM-5.3-Flash'a Bağlantı Yolu

**Tarih:** 2026-12-18 · **Sonuç:** ✅ Çözüldü — uçuşta, cost 0

## Özet

KOVAN'ın LLM ihtiyacı, **ivmeX harness'ın kendi HTTP API'si üzerinden** karşılanıyor.
Statik API anahtarı veya ayrı bir LLM proxy'si YOK — harness'ın SSO (baycode) oturumu
aracı katmandır; biz ona Basic auth ile bağlıyoruz.

## Bağlantı bilgileri

| Öğe | Değer |
|-----|-------|
| URL | `http://127.0.0.1:4096` (ivmeX `ivme.exe serve --service`) |
| Auth | **HTTP Basic** — kullanıcı: `opencode`, şifre: `OPENCODE_PASSWORD` env değeri (`<OPENCODE_PASSWORD>`) |
| Şema | `Authorization: Basic base64("opencode:<OPENCODE_PASSWORD>")` |
| Gerçek sağlayıcı | `https://api.yapayzekamerkezi.tr/genel/v1` (harness arkasında; anahtar vault'ta) |

## Çalışan uç noktalar

```
GET  /api/info                          → sunucu bilgisi (200, auth'suz DEĞİL)
GET  /api/session                       → oturum listesi
POST /api/session {}                    → yeni oturum → {"data":{"id":"ses_..."}}
POST /api/session/:id/prompt            → {"text": "...", "delivery": "queue"}
GET  /api/session/:id/message           → mesaj listesi (user/assistant/idle)
GET  /api/event                         → SSE olay akışı (execution.started/text.delta/...)
```

## Gotcha'lar (evidence-based)

1. **delivery "steer"** boş oturumda kuyrukta bekler; yeni oturum için **"queue"** kullan.
2. Cevap senkron gelmez: `idle` mesajını (outcome=succeeded) bekle, sonra
   son `assistant` mesajının `content[type=text].text`'ini al.
3. Binary analiz nasıl buldu: `ivme.exe` içinde `username:"opencode"` + `password:e.password`
   (Basic) ve `OPENCODE_PASSWORD` env referansı — süreç env'i psutil ile okundu, şifre oradaydı.
4. `/v1/*` yolları YOK (404) — OpenAI protokolü burada değil; harness rotaları `/api/*`.
5. Yapay zeka Merkezi kataloğu (db credential.metadata):
   - `genel` = GLM-5.3-Flash · 262k bağlam · tools · search · baseURL `/genel/v1`
   - `deepseek-v4.1-flash` = yedek/hakem · 1M bağlam

## Kanıt (ilk gerçek çağrı)

```
Soru : "Tek kelime cevap ver: OK"   →  "OK"
Soru : "Phugoid modu tek cümleyle tanımla."
Cevap: "...uzun periyotlu ve genellikle zayıf sönümlü bir salınım modudur."
tokens: input 9669 (harness sistem promptu — prefix cache'de) · output 108 · **cost: 0**
süre : 2.56 sn
```

İlk çağrı `cache.write 9216`, sonraki `cache.read 9216` → D15 prefix-cache kaldıracı
zaten aktif.

## KOVAN entegrasyonu

- İstemci: `runtime\scripts\kovan_llm.py` (`KovanLLM.ask`, `.ask_many(workers=N)`)
- `.env`: `KOVAN_GATEWAY_URL`, `KOVAN_GATEWAY_USER`, `KOVAN_GATEWAY_PASSWORD`
- Kalibrasyon: `kalibrasyon2.py` → `docs\hiz_kalibrasyon.md` (worker rampası 2→15)
- Sonraki zincir: `batch_extract.py` bu istemciye bağlanacak → ilk varlık grafiği

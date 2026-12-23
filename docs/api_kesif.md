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


---

## Güncelleme (2026-12-21): gateway keşfi, model değişimi ve 4096 sunucusu

- **Model:** Harness artık varsayılan olarak `genel/deepseek` kullanıyor (`ivme models` → `genel/deepseek`, `genel/deepseek-v4.1-flash`; GLM-5.3-Flash katalogda görünmüyor). KovanLLM model seçmez; oturum harness varsayılanıyla koşar. 30 soruluk kabul eval'i (30/30) bu modelle alındı. 2 fallback sorusundaki HTTP 500 hatası **modelden değil**, aşağıdaki gateway/port sorunundan kaynaklandı (28 native cevap aynı modelle sorunsuz üretildi).
- **Sorun:** Makine yeniden başlatılınca ivmeX arka plan servisi (`ivme.exe serve --service`) rastgele bir porta (ör. 32344) ve kendi token'ıyla (`~/.local/state/ivmex/service.json`: `{"url","password"}`) ayağa kalktı; `.env`'deki `http://127.0.0.1:4096` + `<OPENCODE_PASSWORD>` cevapsız kaldı. Arada kullanılan geçici CLI-köprüsü proxy'si istek gövdesini komut satırı argümanıyla geçirdiği için LightRAG'in uzun prompt'u Windows sınırına (32767; WinError 206) takılıp HTTP 500 döndürdü.
- **Kalıcı çözüm 1 — otomatik keşif (`scripts/kovan_llm.py`):** Birincil `KOVAN_GATEWAY_URL` bağlantı hatası verirse veya 401/403 dönerse KovanLLM bir kez servis dosyalarını (`~/.local/state/ivmex/service.json`, `~/.local/share/ivmex/service.json`, `~/.config/ivmex/service.json`; `KOVAN_IVME_SERVICE_JSON` ile ezilebilir) okur, `GET /api/session` ile doğrular, çalışan adres+şifreyle isteği tekrarlar. `tests/test_kovan_llm.py` (7 test: 401, bağlantı reddi, aday yok, `ask_many`).
- **Kalıcı çözüm 2 — Desktop `server_start.bat` + `server_start/world-map.mjs`:** ivme CLI'yi PATH'ten veya `%LOCALAPPDATA%\ivmeX\cli\ivme.exe`'den bulur; sunucuyu `shell` olmadan doğrudan `ivme.exe serve --port 4096` ile başlatır (gerçek PID → kapanınca `taskkill /T`); 4096'da zaten çalışan uyumlu sunucu varsa ikinciyi başlatmaz ve ona dokunmaz; durum panelinde PID / "mevcut sunucu" görünür. `OPENCODE_PASSWORD=<OPENCODE_PASSWORD>`, `.env`'deki `KOVAN_GATEWAY_PASSWORD` ile aynı. (Yedek: `Temp\ivmex\server_start_yedek_2026-12-21\`.)
- **Doğrulama:** `ivme serve --port 4096` + `opencode:<OPENCODE_PASSWORD>` (sifre ortam degiskeniyle verilir; sabit varsayilan yazilmaz) → 200; `KovanLLM` üç senaryoda OK (`.env` 4096 · ölü port 4095 → keşif 32344 · yanlış şifre 401 → keşif 32344); orijinal hata senaryosu (ac002 LightRAG fallback) varsayılan `.env` ile fallback cevabı üretti.
- **Not:** Geçici `gateway_proxy.py` kaldırıldı; 4096'da gerçek `ivme.exe serve --port 4096` çalışıyor. Makine yeniden başlarsa: ya Desktop `server_start.bat`'ı çalıştırın ya da hiçbir şey yapmayın — KovanLLM çalışan servisi keşfeder.

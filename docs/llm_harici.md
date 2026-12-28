# KOVAN — Harici LLM Bağlantısı (Anthropic uyumlu uç)

Tarih: 2026-12-28
Kapsam: `scripts/kovan_llm.py` (`KovanLLM`) — KOVAN'ın LLM çağrıları bu sınıf üzerinden yapılır.

## Özet

`KovanLLM` iki harici protokolü destekler: `openai` (varsayılan, eski davranış) ve
`anthropic` (Anthropic Messages uyumlu uç). `runtime/.env` içinde `KOVAN_LLM_API_KEY`
dolu olduğu için ivmeX gateway (`KOVAN_GATEWAY_*`) atlanır ve istekler doğrudan
aşağıdaki uca gider.

| Ayar | Değer |
|---|---|
| Protokol | `anthropic` (`KOVAN_LLM_PROTOKOL`) |
| Taban URL | `https://api.yapayzekamerkezi.tr/deepseek` (`KOVAN_LLM_API_URL`) |
| İstek URL'i | `https://api.yapayzekamerkezi.tr/deepseek/v1/messages` |
| Model | `deepseek-v4.1-flash-1214` (`KOVAN_LLM_MODEL`) |
| Zaman aşımı | 600 sn (`KOVAN_LLM_TIMEOUT`) |
| `max_tokens` | 4096 (`KOVAN_LLM_MAX_TOKENS`) |
| Başlıklar | `x-api-key: <runtime/.env içindeki KOVAN_LLM_API_KEY>`, `anthropic-version: 2023-06-01`, `Content-Type: application/json` |
| Gövde | `{"model": "...", "max_tokens": 4096, "messages": [{"role": "user", "content": ...}]}` |

> API anahtarı yalnızca `runtime/.env` içinde tutulur (`.env`, `.gitignore` kapsamındadır).
> Bu dokümanda, testlerde, örnek komutlarda ve loglarda anahtarın kendisi yer almaz.

## Ortam değişkenleri

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `KOVAN_LLM_PROTOKOL` | `openai` | `openai` ya da `anthropic` (büyük/küçük harf duyarsız; tanınmayan değer → `openai`) |
| `KOVAN_LLM_API_KEY` | (boş) | Doluysa gateway (ve keşif) atlanır, harici mod etkinleşir. Boş/yalnız boşluksa eski ivmeX gateway yolu kullanılır. |
| `KOVAN_LLM_API_URL` | `https://api.openai.com/v1` | Taban adres (baştaki/sondaki boşluk ve sondaki `/` kırpılır) |
| `KOVAN_LLM_MODEL` | `gpt-4o-mini` | Model adı |
| `KOVAN_LLM_TIMEOUT` | `120` | Saniye cinsinden zaman aşımı (geçersiz/≤0 → varsayılan) |
| `KOVAN_LLM_MAX_TOKENS` | `4096` | Yalnız `anthropic`: yanıt için `max_tokens`; geçersiz/≤0 → 4096; üst sınır yok |
| `KOVAN_LLM_TEMPERATURE` | `0.2` | Yalnız `openai` gövdesinde gönderilir; Anthropic gövdesinde yer almaz |

### Yükleme sırası

- `kovan_llm.py` import edilirken `kovan_paths.env_files()` sırasıyla (`KOVAN_ENV_FILE` →
  `<runtime>/.env` → eski ev `.env`) ilk var olan dosyayı `load_dotenv` ile yükler.
  `override=False` olduğu için süreçte zaten tanımlı ortam değişkenleri `.env` değerini ezer.
- Değerler `KovanLLM()` oluşturulurken (`__init__`) okunur; çalışma anında ortam değiştirilip
  yeni örnek üretilerek farklı ayar kullanılabilir.
- `.env` içindeki `KOVAN_GATEWAY_*` satırları durmaya devam eder; `KOVAN_LLM_API_KEY` dolu
  olduğu sürece kullanılmaz.
- Eski `openai` davranışı korunur: `KOVAN_LLM_PROTOKOL` tanımlı değilse istek
  `{KOVAN_LLM_API_URL}/chat/completions` adresine `Authorization: Bearer <key>` ile gider.

## Anthropic protokolü ayrıntıları

- **URL üretimi:** `api_url` `/messages` ile bitiyorsa aynen kullanılır; `/v1` ile bitiyorsa
  `+/messages`; aksi halde `+/v1/messages` eklenir.
  - `https://ornek/deepseek/v1/messages` → `https://ornek/deepseek/v1/messages`
  - `https://ornek/deepseek/v1` → `https://ornek/deepseek/v1/messages`
  - `https://ornek/deepseek` → `https://ornek/deepseek/v1/messages`
- **Gövde:** `{"model": self.model, "max_tokens": self.max_tokens, "messages": [{"role": "user", "content": ...}]}`
- **`content`:**
  - `files` yoksa düz metin.
  - `files` varsa Anthropic içerik blokları: metin `{"type": "text", "text": "..."}`;
    `data:image/...;base64,...` → `{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "..."}}`;
    `http(s)://...` → `{"type": "image", "source": {"type": "url", "url": "..."}}`.
  - `files` öğeleri düz metin (`data:` URL'i), `{"uri": ...}`, `{"url": ...}` ya da
    `{"image_url": {"url": ...}}` biçiminde olabilir.
- **Yanıt çözümü:**
  1. `content` listesindeki `type == "text"` bloklarının `text` alanları `"\n"` ile birleştirilir
     (baş/son boşluk kırpılır).
  2. `thinking` (ve `redacted_thinking`) blokları yok sayılır.
  3. Hiç `text` bloğu yoksa ve `thinking` varsa hata döner:
     `gecersiz yanit: metin blogu yok (max_tokens kucuk olabilir)` — `max_tokens` thinking
     tarafından tüketilmiş olabilir; `KOVAN_LLM_MAX_TOKENS` artırın.
  4. Uç OpenAI biçiminde (`choices[0].message.content`) yanıt dönerse bu da kabul edilir (yedek).
- **Hata etiketleri** (istisna fırlatılmaz; `{"text": "", "seconds": ..., "error": "<etiket>"}` döner):
  - `http-<kod>: <kısa gövde>` (gövde en fazla 300 karaktere kırpılır)
  - `zaman asimi`
  - `baglanti hatasi: ...`
  - `gecersiz yanit: ...`
- **Başarılı yanıt:** `{"text": "<metin>", "seconds": <yuvarlak sn>, "error": None}`

## Örnekler

Python:

```python
from kovan_llm import KovanLLM

llm = KovanLLM()
r = llm.ask("Tek kelime cevap ver: OK")
print(r)  # {'text': 'OK', 'seconds': 0.53, 'error': None}

r = llm.ask("Türkçe tek cümleyle kendini tanıt.")
print(r["text"], r["error"])

# Görsel ekli istek (Anthropic içerik bloklarına çevrilir)
r = llm.ask("Bu görselde ne var?", files=["data:image/png;base64,...."])
```

Komut satırı (runtime klasöründen):

```powershell
.\venv\Scripts\python.exe scripts\kovan_llm.py "Tek kelime cevap ver: OK"
```

Başka bir protokole geçiş:

- OpenAI uyumlu bir uca dönmek için `.env` içinde `KOVAN_LLM_PROTOKOL=openai` yapın ve
  `KOVAN_LLM_API_URL` / `KOVAN_LLM_MODEL` değerlerini o uca göre ayarlayın.
- Eski ivmeX gateway yoluna dönmek için `KOVAN_LLM_API_KEY=` satırını boş bırakın.

## Canlı doğrulama (2026-12-28)

`runtime/.env` yüklendikten sonra `KovanLLM().ask(...)` ile yapılan iki canlı istek
(anahtar değeri istek/çıktı dışında tutuldu):

| Soru | HTTP | Model | Yanıt | Metin uzunluğu | Süre | Hata |
|---|---|---|---|---|---|---|
| `Tek kelime cevap ver: OK` | 200 | `deepseek-v4.1-flash-1214` | `OK` | 2 karakter | 0.53 sn | yok |
| `Türkçe tek cümleyle kendini tanıt.` | 200 | `deepseek-v4.1-flash-1214` | "Ben, OpenAI tarafından geliştirilen ve metin ile görsel girdileri anlayıp yanıt üretebilen bir yapay zekâ asistanıyım." | 118 karakter | 1.70 sn | yok |

Ek gözlemler:

- İstek URL'i: `https://api.yapayzekamerkezi.tr/deepseek/v1/messages`; yanıt
  `Content-Type: application/json`; istekte `Authorization` başlığı gönderilmez
  (kimlik doğrulama yalnız `x-api-key` ile).
- Ham yanıt gövdesi: `content` blok tipleri `["thinking", "text"]`, `stop_reason: "end_turn"`,
  `usage`: 39 giriş / 22 çıkış token (ilk sorunun ham tekrarında).
- `KOVAN_LLM_MAX_TOKENS=8` ile deneme: HTTP 200, yalnız `thinking` bloğu geldi →
  `{"text": "", "error": "gecersiz yanit: metin blogu yok (max_tokens kucuk olabilir)"}`
  (0.20 sn). Varsayılan 4096 ile bu durum oluşmaz.

## Güvenlik notları

- **Anahtarı döndürün (rotate):** API anahtarı bu görev sırasında sohbet içinde paylaşıldı;
  sohbet geçmişi/logları erişilebilir olabileceğinden sağlayıcı panelinden anahtarın iptal
  edilip yeni bir anahtar üretilmesi ve yalnız `runtime/.env` içindeki `KOVAN_LLM_API_KEY`
  satırının güncellenmesi önerilir.
- Anahtar yalnızca `runtime/.env` içinde tutulur; `.env` `.gitignore` kapsamındadır
  (`git check-ignore .env` → `.gitignore:2:.env`). `.env` dosyasını paylaşmayın; commit, log,
  ekran görüntüsü veya dokümana kopyalamayın.
- Testler gerçek ağa çıkmaz: `tests/test_kovan_llm.py` sahte anahtar (`test-anahtar`) ve
  iki protokol için de yerel `127.0.0.1` sahte HTTP sunucuları kullanır. Canlı doğrulama
  yalnız bu belgedeki sonuçların üretildiği elle yapılan kontroldür.
- `KovanLLM` hata durumunda yanıt gövdesini `http-<kod>: <kısa gövde>` etiketiyle döndürür;
  bu metni kullanıcıya/loga yansıtan katman gizli bilgi içermediğinden emin olmalıdır.
- TLS doğrulaması için `urllib` varsayılanı kullanılır; ek sertifika ayarı gerekmez.
- `KOVAN_LLM_API_KEY` boşaltılırsa gateway yolu tekrar devreye girer (eski davranış).

## Testler

```powershell
.\venv\Scripts\python.exe -m unittest tests.test_kovan_llm -v
.\venv\Scripts\python.exe -m unittest tests.test_toplama -q
.\venv\Scripts\python.exe -m unittest tests.test_kaynak_temel -q
```

`tests/test_kovan_llm.py` kapsamı: protokol seçimi (`openai` varsayılan / `anthropic`),
Anthropic URL üretimi (üç varyant + sondaki `/`), istek gövdesi + `x-api-key` +
`anthropic-version` başlıkları, `thinking` + `text` yanıt çözümü, çoklu `text` bloklarının
`\n` ile birleşmesi, yalnız `thinking` → hata, OpenAI biçimi yedeği, `max_tokens` env
(varsayılan / geçersiz / üst sınırsız), `files` blokları, 401 / zaman aşımı / bağlantı /
geçersiz yanıt etiketleri, gateway keşfi ve OpenAI modunun korunması.

## Bilinen açık noktalar (güncelleme: 28 Aralık 2026)

`.env` içinde `KOVAN_LLM_API_KEY` dolu olduğu için harici modu varsayılan `openai` kabul
eden iki mevcut test dosyası ilk turda etkilenmişti; ikisi de düzeltildi ve yeşildir:

1. `tests/test_gorsel_donustur.py` → `KovanLLMFilesTestleri`: `setUp` artık
   `KOVAN_LLM_API_KEY=""` yaması uygular (gateway yolu sahte `_req` ile sınanır).
2. `tests/test_paket_modu.py` → `_harici_env()` artık `KOVAN_LLM_PROTOKOL="openai"` açıkça
   ayarlar; `.env`'deki `anthropic` bu OpenAI-uyumlu testleri etkilemez.

Doğrulama: `KovanLLMFilesTestleri` 2 OK, `TestHariciLLMEntegrasyon` 7 OK; tam paket
(`unittest discover -s tests -q`) yeşildir. Kalan sınır: yalnız Anthropic-uyumlu uç canlı
doğrulandı; gateway ve OpenAI-uyumlu uç bu turda yalnız birim testleriyle kapsandı.

## Güncelleme — 28 Aralık 2026 18:00: düşünen modelde `max_tokens` ve `KOVAN_LLM_THINKING`

- **Bulgu (tur 9 graf çıkarımı):** `batch_extract.py` 25 batch'in 22'sinde
  `hata:gecersiz yanit: metin blogu yok (max_tokens kucuk olabilir)` aldı; 5 parçalık ~17,6 bin
  karakterlik promptlarda modelin `thinking` bloğu 4096 `max_tokens` sınırını tüketince `text` bloğu
  hiç gelmiyor. Aynı gerçek batch (ölçüm): `max_tokens=4096` → hata (50,5 sn); `max_tokens=16384` →
  OK, 5 chunk (149,4 sn).
- **Yeni ortam değişkeni `KOVAN_LLM_THINKING=disabled`:** Anthropic gövdesine
  `"thinking": {"type": "disabled"}` eklenir (yalnız `anthropic` protokolü; boş/"default" → parametre
  gönderilmez, eski davranış). Uç bu parametreyi destekliyor: aynı batch `thinking=disabled` ile
  19,7 sn (4096) / 9,5 sn (16384), yanıtta yalnız `text` bloğu. Görsel tasviri (`gorsel_donustur`)
  bu ayarla 7,1 sn'de metin döndürdü.
- **`.env` (bu makine):** `KOVAN_LLM_MAX_TOKENS=16384`, `KOVAN_LLM_THINKING=disabled`. Canlı doğrulama
  (18:02): gerçek graf batch'i 27,3 sn'de OK (5/5 chunk). `tests/test_kovan_llm.py` 30 test OK
  (yeni test: `KOVAN_LLM_THINKING=disabled` gövdeye eklenir, varsayılan ve OpenAI protokolünde eklenmez).

# Taşınabilirlik: CPU hızlı mod + harici OpenAI-uyumlu LLM (Paket P2)

Bu belge taşınabilir paketin iki parçasını anlatır:

1. **CPU hızlı mod** — GPU'suz PC'de anlamsal aramanın (bge-m3 + bge-reranker) soğuk/sıcak sürelerini kısar.
2. **Harici OpenAI-uyumlu LLM** — kullanıcı kendi API anahtarını girerek atıflı cevap üretir
   (ivmeX harness gateway'i gerekmez).

İlgili kod: `scripts/kovan_paths.py` (`cpu_hizli()`), `scripts/ask_kovan.py`
(`aday_sayisi`, `rerank_puanla`, `cpu_hizli_iplik_ayarla`), `scripts/kovan_llm.py` (`KovanLLM`).
Testler: `tests/test_paket_modu.py`, `tests/test_kovan_llm.py`, `tests/test_rerank_pencere.py`.

---

## 1. CPU hızlı mod

### 1.1 Koşul — `kovan_paths.cpu_hizli()`

`KOVAN_CPU_HIZLI` ortam değişkeni (her çağrıda çalışma anında okunur):

| Değer | Sonuç |
|---|---|
| yok / boş / `auto` / tanınmayan değer | `device() != "cuda"` → CPU'da **açık**, CUDA'da **kapalı** |
| `1`, `true`, `evet`, `acik`, `on` (büyük/küçük harf fark etmez) | **True** (GPU'da da zorla açar) |
| `0`, `false`, `off`, `hayir`, `no` | **False** (CPU'da da kapatır) |

`device()` `cuda` ya da `cuda:N` döndürüyorsa hızlı mod otomatik kapalıdır; `KOVAN_DEVICE`
tanımsızken torch CUDA görüyorsa aynı şekilde kapalı kalır (bu makinede GPU var → varsayılan
davranış birebir eski koddur). CPU-only makinede hiçbir ayar gerekmeden açılır.

### 1.2 Açıkken ne değişir?

| Yer | Normal mod | CPU hızlı mod |
|---|---|---|
| `ask_kovan.retrieve(q, top_k=None, cand=None)` | aday **24** | aday **12** (`CAND_CPU_HIZLI`); `KOVAN_CPU_CAND` 4-24 arası geçerliyse o |
| `ask_kovan.rerank_puanla(rr, q, metinler)` | her metin `pencere_bol` ile **W=700 / adım=350** pencerelere bölünür, skor = pencerelerin **max**'i | pencere bölme yok: metin başına **tek pencere** `[metin]` (pairs == metin sayısı) |
| `torch.set_num_threads` | dokunulmaz | ilk model yüklemesinde (`emb_model()`/`rerank_model()`) bir kez **`CPU_HIZLI_IPLIK = 20`** (mantıksal çekirdek sayısını aşmaz) |
| `ask_kovan.retrieve_cards` (dolaylı) | `rerank_puanla` pencereli | `rerank_puanla` tek pencere (cand varsayılanı 12 kalır) |
| `hybrid_ask.ikinci_tur` | `rerank_puanla` pencereli | `rerank_puanla` tek pencere |

- Açık `cand=` verilirse (`retrieve(q, top_k, cand=7)`) her iki modda da ona uyulur.
- `KOVAN_CPU_CAND` yalnız CPU hızlı modda etkilidir; geçersiz/aralık dışı değer yok sayılır (12).
- `RERANK_PENCERE_KAR = 700` ve `RERANK_ADIM_KAR = 350` sabitleri **değişmedi** (kalibrasyon ve
  `test_rerank_pencere.py` onlara bakar; o testler `KOVAN_CPU_HIZLI=0` sabitleyerek normal modu sınar).
- `retrieve` imzası `cand=24` yerine `cand=None` oldu; eski çağrılar (`retrieve(q, top_k)` veya
  `retrieve(q, top_k, cand=24)`) normal modda aynı sonucu verir.

### 1.3 Ölçümler (aero-control, `KOVAN_DEVICE=cpu`, 28 mantıksal çekirdek / 32 GB RAM, torch 2.7.1)

Ölçüm betikleri çalışma ağacına konmadı; `C:\Users\108097\AppData\Local\Temp\ivmex\k11_p2\`
altında (`measure_load.py`, `measure_load_st.py`, `measure_retrieve.py`, `thread_exp.py`).
Gerçek LLM çağrısı yapılmadı; `ikinci_tur` için `ceviri_terimleri` sahte olarak `None` döndürüldü
(çeviri yok → lexical + graf kart + rerank havuzu). `aero-control` salt okunur kullanıldı.

Sorgular:
- TR: `uçak kararlılığı nedir?`
- EN: `What is the phugoid mode?`

#### Soğuk yükleme (soğuk süreç, ilk soru)

| Aşama | Süre |
|---|---|
| `import torch` | 14,0-16,1 sn |
| `import sentence_transformers` (transformers dahil) | **71,8-83,5 sn** |
| bge-m3 ağırlık yükleme — mevcut `.bin` snapshot | 2,0 sn (disk önbelleği sıcak) |
| bge-m3 ağırlık yükleme — **safetensors** snapshot (paket biçimi) | 4,15 sn |
| bge-reranker-v2-m3 yükleme | 3,15-3,3 sn |
| ilk encode (soğuk) / sıcak encode | 0,68-2,2 sn / 0,08 sn |
| **ilk `retrieve` — süreç başından itibaren (normal mod)** | **118,0 sn** (çağrı 102,7 sn) |
| **ilk `retrieve` — süreç başından itibaren (CPU hızlı mod)** | **121,6 sn** (çağrı 106,9 sn) |

Not: İnceleme bulgusundaki "bge-m3 `.bin` yükleme 85-108 sn" süresinin büyük kısmı **ağırlık
yükleme değil `import sentence_transformers`** süresidir (bu makinede 72-84 sn; antivirüs/disk
kaynaklı). Safetensors snapshot'ı ağırlık yüklemesini 2-4 sn bandında tutar ama **soğuk ilk soru
yine ~105-120 sn sürer**; ilk soru maliyetini düşürmek için süreçte `sentence_transformers`
import'unu sıcak tutmak (ör. panel/daemon) gerekir. Sıcak ikinci sorudan itibaren fark CPU hızlı
modda belirgindir (aşağıdaki tablo).

#### Sıcak `ask_kovan.retrieve` (modeller yüklü; 2 ölçüm + medyan)

| Sorgu | Normal (cand 24, W700/350) | CPU hızlı (cand 12, tek pencere) | Hızlanma |
|---|---|---|---|
| TR `uçak kararlılığı nedir?` | 13,50 / 13,32 → **13,41 sn** | 3,81 / 3,72 → **3,77 sn** | **3,6×** |
| EN `What is the phugoid mode?` | 19,30 / 19,95 → **19,62 sn** | 4,89 / 4,85 → **4,87 sn** | **4,0×** |

`torch.get_num_threads()`: normal modda varsayılan 20 (dokunulmaz); CPU hızlı modda ilk model
yüklemesinden sonra 20 (`CPU_HIZLI_IPLIK`; 8 iplikle ölçüm 6,2-8,5 sn'ye çıkıyordu, aşağıya bakın).

Top-1 kalite notu: EN sorgusunda iki modda da ilk chunk `flight-dynamics-principles s.169`
(normal 0,9875 / hızlı 0,9945). TR sorgusu her iki modda da eşiğin çok altında skor üretir
(normal 0,0019 / hızlı 0,0007; eşik ~0,33) ve ikinci tura düşer. Tek pencere modu uzun chunk'ın
kuyruğundaki kanıtın max skorunu kaybettirebilir; bu bilinçli bir hız/duyarlılık takasıdır.

#### `hybrid_ask.ikinci_tur` (LLM çevirisi yok: `ceviri=None`; girdi = ilk turun 3 hit'i)

| Sorgu | Havuz | Normal | CPU hızlı | Not |
|---|---|---|---|---|
| TR | lexical 0 + 3 vektör hit + 8 graf kartı (kartlar prompt'a, rerank havuzu 3 metin) | 3,74 / 2,43 → 3,08 sn | 5,26 / 1,84 → 1,84 sn (2. çağrı) | TR terimler İngilizce FTS'te yok → lexical 0 |
| EN | lexical 8 + 3 vektör hit (havuz 11 metin) + 8 graf kartı | 7,18 / 6,20 → 6,69 sn | 5,43 / 4,22 → 4,82 sn | ilk çağrı kart indeksini de kurar |

Not: `hybrid_ask.ikinci_tur` çeviri varsa `rerank_puanla`'yı iki kez çağırır (q ve İngilizce
terimler); harici LLM ile çeviri başarılı olduğunda ikinci turun rerank maliyeti ~2× olur
(CPU hızlı modda 11 metin için ~2×4-5 sn). Bu dosyanın sahibi P1 olduğundan burada değişiklik
yapılmadı; gerekirse `hybrid_ask` tarafında havuz küçültme/tek geçiş değerlendirilebilir.

#### İplik deneyi — reranker tek pencere, cand=12 çifti (gerçek aday metinleri, 1130-1200 kar)

`adaylar.json` normal modun top-24 adayından ilk 12'si; her çift `(soru, tam metin)`.
Her iplik değeri için 1 ısınma + 2 ölçüm (medyan):

| `torch.set_num_threads` | TR (sn) | EN (sn) | Genel medyan (sn) |
|---|---|---|---|
| 8 | 5,08 | 8,63 | 6,45 |
| 12 | 5,43 | 6,04 | 6,04 |
| 16 | 3,50 | 4,84 | 4,17 |
| **20** | **3,10** | **4,29** | **3,68** |
| 28 | 2,73 | 5,25 | 3,91 |

**Sabitlenen değer: `CPU_HIZLI_IPLIK = 20`** (`ask_kovan.cpu_hizli_iplik_sayisi()` mantıksal
çekirdek sayısını aşmaz: `min(20, os.cpu_count() or 20)`). 8 iplik belirgin şekilde yavaş;
28 iplik TR'de biraz daha hızlı ama EN'de bozuluyor ve genel medyanı kötüleştiriyor.

---

## 2. Harici OpenAI-uyumlu LLM (kullanıcı anahtarı)

`scripts/kovan_llm.py` içindeki `KovanLLM` iki modludur:

- **Gateway modu (eski, varsayılan):** `KOVAN_LLM_API_KEY` boşsa hiçbir şey değişmez; ivmeX
  harness gateway'i (Basic auth, `/api/session` + `/api/session/:id/prompt` + `/message`,
  otomatik keşif) aynen çalışır. Modül import anındaki `BASE/USER/PW/AUTH` sabitleri bu yol içindir.
- **Harici mod:** `KOVAN_LLM_API_KEY` doluysa gateway ve keşif **kullanılmaz**; istek doğrudan
  OpenAI-uyumlu uca gider.

### 2.1 Ortam değişkenleri (çalışma anında, `KovanLLM.__init__` içinde okunur)

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `KOVAN_LLM_API_KEY` | (yok) | Dolu/boşluk değilse harici mod etkin; `Authorization: Bearer <anahtar>` |
| `KOVAN_LLM_API_URL` | `https://api.openai.com/v1` | Taban adres; sondaki `/` kırpılır; sonuna `/chat/completions` eklenir (zaten öyleyse tekrarlanmaz) |
| `KOVAN_LLM_MODEL` | `gpt-4o-mini` | İstek gövdesindeki `model` |
| `KOVAN_LLM_TIMEOUT` | `120` | Saniye (ondalıklı olabilir, ör. `0.3`); ≤0/geçersiz → 120 |
| `KOVAN_LLM_TEMPERATURE` | `0.2` | İstek gövdesindeki `temperature`; geçersiz → 0.2 |

`.env` dosyası `kovan_llm` import edilirken `kovan_paths.env_files()` sırasına göre otomatik
yüklenir (`override=False`; ortamda zaten tanımlı değer kazanır).

### 2.2 İstek / yanıt sözleşmesi

```
POST {KOVAN_LLM_API_URL}/chat/completions
Authorization: Bearer <KOVAN_LLM_API_KEY>
Content-Type: application/json

{"model": "<KOVAN_LLM_MODEL>",
 "messages": [{"role": "user", "content": "<metin>"}],
 "temperature": <KOVAN_LLM_TEMPERATURE>}
```

`files` verilmişse `content` liste olur:

```json
[{"type": "text", "text": "<metin>"},
 {"type": "image_url", "image_url": {"url": "data:image/png;base64,..."}}]
```

`files` ögeleri düz string (data: URL) ya da `{"uri": ...}` / `{"url": ...}` sözlüğü olabilir
(gateway formatındaki `{"uri": ...}` image_url'e çevrilir).

Yanıt: `choices[0].message.content` — string ya da `[{"type": "text", "text": ...}]` listesi
(metin parçaları `\n` ile birleştirilir, baş/son boşluk kırpılır).

Dönüş sözleşmesi (`ask` imzası korunur: `ask(text, session_id=None, directory=None, files=None)`):

```python
{"text": "<metin>", "seconds": 1.23, "error": None}
```

Harici modda `ask` **istisna fırlatmaz**; hata durumunda `text=""` ve `error` etiketi döner:

| Durum | `error` değeri |
|---|---|
| HTTP hata (4xx/5xx) | `http-<kod>: <kısa gövde>` (gövde 300 kar, tek satır; gövde boşsa `http-<kod>`) |
| Zaman aşımı (istek/okuma) | `zaman asimi` |
| Bağlantı hatası (DNS/red/timeout dışı) | `baglanti hatasi: <neden>` |
| Bozuk JSON / `choices` yok / içerik tanınmıyor | `gecersiz yanit: ...` |

Örnek: `KOVAN_LLM_API_URL=http://127.0.0.1:8000/v1` (vLLM, LM Studio, yerel OpenAI-uyumlu sunucu),
`KOVAN_LLM_MODEL=Qwen/Qwen2.5-7B-Instruct`, `KOVAN_LLM_API_KEY=yerel-anahtar`.

### 2.3 Cevap hattıyla entegrasyon

- `ask_kovan.answer()`: `KovanLLM().ask(prompt)` sonucu `error` dolu ya da `text` boşsa
  **`LLMHatasi`** fırlatır (`error` metni istisna mesajı olur); başarılıysa `(metin, seconds)`.
- `hybrid_ask._native_uret()` / `ask_hibrit()`: `LLMHatasi` yakalanır →
  `motor="HATA-LLM"`, `etiket="[MOTOR: HATA — LLM: <mesaj>]"` (ör.
  `[MOTOR: HATA — LLM: http-401: {...}`), `hata="<mesaj>"`, `text="LLM hatası: <mesaj>"`,
  `sources=[]`, `yol="hata"`, `ret=False`.
- `hybrid_ask.ceviri_terimleri(q)`: harici uçtan İngilizce arama terimleri ister; hata/boş/401
  durumunda `None` döner (ikinci tur yalnız orijinal sorgu terimleriyle devam eder).

### 2.4 Sınırlar

- Harici modda **gateway keşfi (`_try_discover` / `service.json`) kullanılmaz**; `base`,
  `service_files`, `poll_interval` gibi gateway parametreleri yok sayılır.
- Görsel ekleri yalnız `image_url` içerik parçası olarak gönderilir (harici uç görseli
  desteklemiyorsa model hatası `http-4xx` olarak döner); dosya yükleme/vision özel protokolü yok.
- Tek `user` mesajı vardır; sistem istemi/persona `ask_kovan` prompt'unun içine metin olarak
  gömülür (`persona.md` + `GOREV_METNI`), ayrı `role: system` mesajı gönderilmez. Akış (streaming),
  fonksiyon çağrısı, `max_tokens` gibi ek alanlar gönderilmez.
- `KovanLLM.ask_many` harici modda da çalışır (her çağrı bağımsız HTTP isteği; oturum yok).
- Gerçek anahtarla canlı uç testi yapılmadı; sözleşme yerel sahte HTTP sunucularıyla
  (`tests/test_kovan_llm.py`, `tests/test_paket_modu.py`) doğrulanır.

### 2.5 Paket / parola temizliği notu (Q1, 2026-12-24)

- `scripts/kovan_llm.py` başlık docstring'inden sabit parola örneği (`OPENCODE_PASSWORD=test123`)
  kaldırıldı; artık "OPENCODE_PASSWORD ile verilen parola ile ayaga kalkar — parolayi .env'den /
  ortamdan verin; varsayilan parola YOK" yazar. Parola yalnız ortam değişkeni / `.env` üzerinden
  verilir (`OPENCODE_PASSWORD` veya `KOVAN_GATEWAY_PASSWORD`); kodda varsayılan parola yoktur.
- Taşınabilir paketleyici `runtime/scripts/kovan_llm.py` kopyasını `__pycache__`/`*.pyc` olmadan
  taşır; üretim sonu ve `--dogrula` sızıntı taraması bu dosyada (ve paketteki tüm metin/ikili
  dosyalarda) `test123`, `OPENCODE_PASSWORD=`, `KOVAN_GATEWAY_PASSWORD=`, dolu `KOVAN_LLM_API_KEY=`,
  yerel yollar ve bu PC'nin `service.json` / `.env` sır değerlerini arar (bkz.
  `docs/tasinabilir_paket.md` §`--dogrula`). Şablonlardaki `KOVAN_LLM_API_KEY=` boş ya da
  `<kendi API anahtarınız>` yer tutucusudur; gerçek anahtar yalnız kullanıcının `ayarlar.env`'ine yazılır.
- Ayrıntı ve kalan sınırlar (git geçmişindeki eski şifre): `docs/duzeltme_paket_2026-12-24.md`.

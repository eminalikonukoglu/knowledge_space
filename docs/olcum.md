# Ölçüm Düzeni (H6) — Ayar Seti ↔ Sınav Seti, Üç Puan, Hakem, CI

> Ajan 5 — Kurulum, güvenlik ve ölçüm (H4, H6, H11, H14) · Dalga 1 çıktısı · 2026-12-23
>
> İlgili: [`docs/sinav_seti.md`](sinav_seti.md) (setlerin içeriği) · [`docs/panel.md`](panel.md) (H11) ·
> `eval/ayar_seti.yaml` · `eval/sinav_seti.yaml` · `scripts/esik_kalibrasyon.py` ·
> `scripts/sinav_eval.py` · `scripts/hakem_puanla.py` · `.github/workflows/ci.yml` ·
> `tests/test_sinav.py` · `tests/test_kurulum.py` · `tests/test_panel.py`

## 1. Neden iki ayrı set?

Eski düzen döngüseldi: 0,33 rr eşiği **aynı 30 soruyla** seçiliyor, yedek motora bu soruların
konularını içeren bölgeler besleniyor ve doğruluk aynı 30 soru üzerinde raporlanıyordu
(analiz H6). Yeni düzen üç dosyayı ayırır:

| Dosya | Rol | Eşik ayarında | Sınav ölçümünde |
|---|---|---|---|
| `eval/ayar_seti.yaml` | **Ayar seti** — in-domain cevaplanabilir (28) + konuya yakın OOD cevapsız (22) | **Kullanılır** (`esik_kalibrasyon.py` varsayılanı) | Kullanılmaz |
| `eval/sinav_seti.yaml` | **Sınav seti** — 50 yeni cevaplanabilir + 25 konuya yakın cevapsız | **Kullanılmaz** (betik reddeder) | **Yalnız Dalga 3'te** açılır |
| `eval/questions.yaml` | Eski 30 soru (tarihsel) | Hayır (isteğe bağlı `--questions`) | Yalnız **gerileme testi** |

Kurallar kodla zorlanır:

- `scripts/esik_kalibrasyon.py --questions` varsayılanı `eval/ayar_seti.yaml`'dır
  (`<space>/eval/` yoksa depo kökü `eval/`); dosyada `tip: cevapsiz` satırları varsa OOD listesi
  olarak onlar kullanılır (sabit `OOD_LIST` yalnız eski `questions.yaml` için devreye girer).
  `--questions .../sinav_seti.yaml` verilirse betik **hata verip çıkar** (eşik ayarı sınav setiyle yapılamaz).
  Sonuç JSON'una `"sinav_seti_kullanilmadi": true` yazılır.
- `scripts/sinav_eval.py` varsayılanı `eval/sinav_seti.yaml`'dır; `ayar_seti.yaml` verilirse **reddeder**.
  Sonuç JSON'una `"ayar_seti_kullanilmadi": true` yazılır.
- Beklenen kaynaklar **arama çalıştırılmadan önce** yazılmıştır (Dalga 1'de cleaned md metninden
  sayfa kanıtıyla doğrulandı); setlerde yalnız **kalıcı** eser slug'ları vardır (Dalga 2'de yeniden
  adlandırılacak 16 eser ve ayrılacak 6 eser kullanılmadı — bkz. `docs/sinav_seti.md`).

## 2. Üç ayrı puan

`scripts/sinav_eval.py` her soru için ham cevabı, dönen kaynakları, kaynak metinlerini ve puanları
saklar; özet üç ayrı puandır:

| # | Puan | Tanım | Hangi sorular | Oran |
|---|---|---|---|---|
| 1 | **Doğru kaynak** | Beklenen kaynak slug'ı döndürülen kaynak listesinde **tam token** olarak var mı? (`flight-dynamics` ≠ `flight-dynamics-principles`) | cevaplanabilir (50) | doğru / 50 |
| 2 | **Sadakat (faithfulness)** | Hakem model cevabı kaynak metinleriyle karşılaştırır: **0-5** puan (0-1'e çevrilir) + desteklenmeyen iddialar + gerekçe | ret olmayan, hata olmayan, boş olmayan cevaplar | ort. (0-1) ve ort. (0-5) |
| 3 | **Doğru ret** | Cevapsız (konuya yakın OOD) soruda dürüst ret mi (RED motoru/etiketi, `Kaynaklarda yok` kalıbı, `hybrid_ask.lr_red_mi`) yoksa uydurma cevap mı? | cevapsız (25) | doğru ret / 25 |

Ek kurallar:

- **`HATA-LLM` / `HATA-*` satırı** (LLM hatası, zaman aşımı, boş/beklenmeyen sonuç, istisna): ne doğru
  cevap ne dürüst ret sayılır; `hata_sayisi` olarak ayrıca sayılır ve raporda `HATA-LLM` diye
  işaretlenir. `sinav_eval.py` hata varsa çıkış kodu 1 verir.
- **Uydurma**: cevapsız soruya ret dışı cevap (`uydurma_sayisi`, `uydurma_idler`).
- **Sadakatsiz**: hakem puanı 0-1 ölçeğinde `SADAKAT_ESIK = 0.6`'nın altında (`sadakatsiz_sayisi`).
- Yardımcı (puan değil): beklenen kaynağın ilk sırada olması, beklenen sayfanın (±1) eşleşen kaynak
  aralığında olması.
- Çıktı: `outputs/testler/sinav_eval_<ts>.json` + `.md` — ham cevaplar (`cevap.text`), motor/etiket,
  `best_rr`, `sources`, `kaynak_metinleri` (chunk metinleri), üç puan, hakem gerekçesi dahil.

## 3. Hakem (ikinci model) — `scripts/hakem_puanla.py`

- **Rol:** cevabı üreten `KovanLLM` çağrısından **ayrı** bir oturum/istem (ya da tamamen ayrı bir uç)
  hakem olarak puanlar. Varsayılan: `KovanLLM().ask(...)` (her çağrı yeni oturum) + hakem sistem istemi;
  model etiketi `KOVAN_HAKEM_MODEL` / `--model` (ör. `genel/baska-model`) ile verilir.
- **İkinci uç (OpenAI-uyumlu):** `KOVAN_HAKEM_URL` (+ `KOVAN_HAKEM_API_KEY`, `KOVAN_HAKEM_MODEL`)
  verilirse istek `/chat/completions` ucuna gider (stdlib `urllib`).
- **İstem çeşidi:** `KOVAN_HAKEM_ISTEM` / `--istem`: `standart` (varsayılan) veya `denetci`
  (atıf etiketlerini `[K1]/[G1]` ayrıca denetler).
- **Çıktı JSON:** `{"sadakat_puan": 0-5, "sadakat_01": 0-1, "desteklenmeyen_iddialar": [...], "gerekce": ...,
  "hakem_model", "ham_yanit", "hata"}`. Puan 0-5'e kırpılır; `>= 4.5` puanla birlikte desteklenmeyen
  iddia listelenmişse tutarsızlık cezası (en fazla 3.5) uygulanır; boş cevap LLM çağrılmadan 0'dır;
  ayrıştırılamayan hakem yanıtı `hata` alanına yazılır (puan `None`, ortalamaya girmez).
- Prompt'a kaynak başına en fazla 2.500, toplam 12.000 karakter kaynak metni girer.
- **Neden ayrı model?** Aynı modelin kendi cevabını onaylaması yanlılık taşır; en azından ayrı oturum +
  farklı istem (hakem rolü), mümkünse farklı model/ikinci uç kullanılır. Dalga 3'te gerçek modelle
  koşulur; testler sahte LLM ile yapılır (`tests/test_sinav.py`).

## 4. Dalga 3 koşum adımları (Dalga 2 verisi yenilendikten sonra)

```powershell
$env:PYTHONIOENCODING='utf-8'; $py = "D:/kovan/.venv/Scripts/python.exe"

# 0) (Gerekirse) eşik yalnız AYAR setiyle kalibre edilir — sınav seti görülmeden:
& $py scripts/esik_kalibrasyon.py --mevcut-esik 0.33 --md docs/esik_kalibrasyon.md

# 1) SINAV seti — gerçek LLM (servisler ayakta; GPU serbest; ~75 x 15-30 sn + hakem çağrıları):
& $py scripts/sinav_eval.py --questions eval/sinav_seti.yaml `
    --out outputs/testler/sinav_eval_<ts>.json --md outputs/testler/sinav_eval_<ts>.md
#    İstemezsek hakem atlanır: --hakem-yok  ·  farklı model/istem: --model <ad> --istem denetci
#    (Ajan 3'ün hybrid_ask --eval --questions/--out akışı da aynı setle koşulabilir; sinav_eval
#     hybrid_ask.ask_hibrit'i çağırır ve kaynak metinlerini sarmalayarak yakalar.)

# 2) Yalnız hakem puanı (kayıt üzerinden): --girdi {"soru","cevap","kaynaklar"} JSON'u

# 3) Eski 30 soru gerileme koşusu:
& $py scripts/hybrid_ask.py --eval      # outputs/testler/hibrit_eval.md (gerileme; sınav değil)
```

Sonuçlar: `outputs/testler/sinav_eval_<ts>.json|.md` (ham cevaplar dahil) + `docs/olcum.md`'ye
özet tablo + README'ye eval sonucu ve güncel veri sayıları (Dalga 3'te).

## 5. Uzman kontrolü (≥20 cevap) — **insan, açık iş**

Plan gereği en az **20 cevap** bir alan uzmanınca kontrol edilir; bu adım insan gerektirir ve
Dalga 3 sonrasında kullanıcıya açık iş olarak kalır.

- Kaynak: `outputs/testler/sinav_eval_<ts>.md` (ham cevaplar + kaynaklar + üç puan).
- Seçim: en az 10 cevaplanabilir + 5 cevapsiz rastgele örnek **artı** tüm `sadakatsiz` ve `HATA-LLM`
  satırları (en az 20).
- Uzman her satır için: (a) kaynak doğru mu, (b) cevap kaynağa sadık/teknik olarak doğru mu,
  (c) cevapsız soruda ret yerinde mi — işaretler; hakemle uyuşmazlık oranı raporlanır.
- Sonuç ayrı bir bölümde (ör. `docs/olcum.md` "Uzman kontrolü" + tablo) kayda geçer; otomatik
  araç bunu **yapamaz**.

## 6. CI — `.github/workflows/ci.yml`

| İş | Ortam | Ne yapar |
|---|---|---|
| `kurulum-cozumleme` | ubuntu, Python 3.11 | `--extra-index-url .../whl/cu126` ve `torch==2.7.1+cu126` satır kontrolü; boş venv'de `uv pip install --dry-run --python .venv-ci/bin/python --index-strategy unsafe-best-match -r requirements.txt` |
| `testler` | ubuntu, Python 3.11, CPU | `requirements.txt`'ten kurulum (yalnız torch `cu126 → cpu` çevrilir; 2,5 GB CUDA tekeri indirilmez), `ffmpeg`, ardından `.venv-ci/bin/python -m unittest discover -s tests -v` |

- Windows'a özel testler (Office COM, `7z.exe`, Job Object `test_ram_limit`) Linux'ta kendiliğinden
  skip olur; `faster-whisper` smoke testi ağ yoksa skip eder; `ffmpeg` yoksa medya testleri skip eder.
- Python 3.11.x ≥ 3.11.5 gerekir (`soupsieve==4.1.5`); `setup-python`'ın `"3.11"` seçimi güncel yamayı kurar.
- **Durum: statik doğrulandı, GitHub'da uzak koşu YAPILMADI.** Yerel doğrulamalar:
  - YAML sözdizimi `yaml.safe_load` ile geçerli (iki iş, adım sayıları 5 ve 6).
  - Windows, Python 3.11.18, boş venv: `uv pip install --dry-run --index-strategy unsafe-best-match -r requirements.txt`
    → **Resolved 202 packages** (198→202 tam pin; `torch==2.7.1+cu126` pytorch kanalından; 4 geçişli pin eklendi).
  - Linux (x86_64-unknown-linux-gnu, Python 3.11.18): `uv pip compile requirements.txt`
    → **Resolved 217 packages** (cu126 + `nvidia-*` + `triton`); CPU varyantı (cu126→cpu, torch `+cpu`)
    → **Resolved 202 packages** (`torch==2.7.1+cpu`, nvidia yok).
  - Mevcut `D:/kovan/.venv` (3.11.18): `python scripts/kur_kovan.py --kur --kuru`
    → `Checked 202 packages ... Would make no changes` (ortam pinlerle birebir uyumlu).

## 7. Dalga 1 kabul çıktıları (H4 · H11 · H14 · H6)

### H4 — requirements temiz kurulum
- `requirements.txt`: başa `--extra-index-url https://download.pytorch.org/whl/cu126` (ve uv için
  `--index-strategy unsafe-best-match` notu); `torch==2.7.1+cu126` satırı korundu; 8. tur ekleri
  (openpyxl, python-pptx, python-docx, mammoth, python-calamine, faster-whisper, pillow-heif, av,
  ctranslate2==4.6.0, onnxruntime==1.20.1, setuptools==80.10.2, tree-sitter, tree-sitter-language-pack)
  yerinde; dry-run'ın açtığı 4 geçişli pin eklendi (coloredlogs, humanfriendly, lxml, pyreadline3);
  toplam **202 tam pin**, çift pin / yasak satır yok.
- `scripts/kur_kovan.py`: `--kur` / `--kur --kuru` (uv varsa `uv pip install --python sys.executable
  --index-strategy unsafe-best-match`, yoksa `python -m pip install`), `requirements_denetle()` ve
  `--check` çıktısında `kurulum:requirements.txt` satırı; `OPTIONAL_PKGS`'e ofis/medya/kod paketleri eklendi.
- Not: Python 3.13+ bu pinlerle çözülmez (`magika==1.0.3` orada `onnxruntime>=1.24.1` ister);
  README/requirements başlığı Python 3.11/3.12 der.
- `tests/test_kurulum.py`: 11 test OK.

### H11 — Panel güvenliği (`scripts/kovan_panel.py`)
| Saldırı / senaryo | Beklenen | Sonuç |
|---|---|---|
| Yabancı `Origin: http://evil.example` ile POST `/api/yukle` ve GET `/api/durum` | 403, dosya yazılmaz | 403 · test OK |
| Aynı origin `http://127.0.0.1:<port>` / `http://localhost:<port>` | 200 | 200 · test OK |
| `Origin: null`, farklı port, `127.0.0.1.evil.example`, yol ekli origin | 403 | 403 · test OK |
| `Sec-Fetch-Site: cross-site` | 403 | 403 · test OK |
| Yabancı `Host: evil.example` (ham TCP) | 403 | 403 · test OK |
| `Host: 127.0.0.1:<yanlış port>` | 403 | 403 · test OK |
| `Host: localhost:<port>` / `127.0.0.1:<port>` | 200 | 200 · test OK |
| Anahtarsız / yanlış anahtarlı `/api/durum`, `/api/saglik`, `/api/yukle` | 401, dosya yok | 401 · test OK |
| `X-Kovan-Anahtar` başlığı / `?anahtar=` / `kovan_panel_anahtar` çerezi | 200 | 200 · test OK |
| Anahtar rastgele (≥24 karakter, sunucu başına farklı); `KOVAN_PANEL_ANAHTAR` / `--anahtar` sabitler | — | test OK |
| HTML'e anahtar gömme (`<meta name="kovan-anahtar">` + JS `const ANAHTAR`) | — | test OK |
| `Content-Length: 1000` gönderip 5 bayt bırakıp kapat (varsayılan 200 MB sunucu) | 400 + inbox'ta dosya/tmp yok | 400 · test OK |
| `Content-Length` yok / `Transfer-Encoding: chunked` | 411 | 411 · test OK |
| Geçersiz `Content-Length` / sıfır gövde | 400 | 400 · test OK |
| `Content-Length` > sınır (256 B test sunucusu, 300 B gövde) | 413, yazmadan | 413 · test OK |
| Akış sırasında sınır aşımı (`yukle_kaydet(..., max_boyut=25)` 30 B) | kes + sil (`BoyutAsimi`) | test OK |
| Dosya adı: `..`, mutlak yol `C:\...`, NUL, `CON.txt`, `.env` gizli kalır, hedef inbox içi | güvenli | test OK |
| Yapılandırılabilir izinli host (`--izinli-host` / `KOVAN_PANEL_IZINLI_HOST`) | 200 | test OK |
- Varsayılan sınır **200 MB** (`--max-boyut MB` / `KOVAN_PANEL_MAX_BOYUT_MB`); hatalı istekte bağlantı
  `Connection: close` ile kapatılır; zaman aşımı 60 sn; `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`.
- `tests/test_panel.py`: **29 test OK** (16 → 29).

### H14 — `tests/test_medya.py` kararsız süre testi
- 8. turda yapılan düzeltme doğrulandı: `gecen_sn` (gerçek ölçüm) için eşitlik karşılaştırması yok;
  yalnız `isinstance(float)` ve `>= 0.0` aralık kontrolleri var (`sure_sn` eşitlikleri sahte model/
  sabit veri üzerinedir). Smoke testine de `>= 0.0` eklendi.
- Üst üste **3 koşu**: 28 test · 36,3 sn OK · 36,9 sn OK · 25,5 sn OK (3/3 geçti).

### H6 — Ölçüm düzeni
- `eval/ayar_seti.yaml`: **28 cevaplanabilir + 22 cevapsiz = 50** (26 farklı eser).
- `eval/sinav_seti.yaml`: **50 cevaplanabilir + 25 cevapsiz = 75** (32 farklı eser) — **tam**
  (taslak değil; Dalga 3'te doğrudan koşulabilir).
- Sayfa kanıtı: tüm cevaplanabilir kayıtlarda `kaynak_yer` sayfa işareti cleaned md'de mevcut
  (Dalga 1 doğrulaması: eksik sayfa 0); setler arasında soru/eser+sayfa örtüşmesi 0.
- `scripts/sinav_eval.py` + `scripts/hakem_puanla.py` + `esik_kalibrasyon.py` güncellemesi;
  `tests/test_sinav.py`: **25 test OK** (sahte LLM/hakem; doğru kaynak, ret, uydurma→sadakatsiz,
  `HATA-LLM`, ham cevap+kaynak saklama, sözlük/hits kaynak biçimleri). `tests/test_esik_kalibrasyon.py`
  (mevcut 21 test) bozulmadı; `tests/test_portability.py` (15 test) OK.

## 8. Açık işler

- **Uzman kontrolü ≥20 cevap** (insan) — Dalga 3 sonrası.
- Dalga 3: sınav setinin gerçek LLM ile koşulması, ham cevapların `outputs/testler/`'e yazılması,
  sonuçların bu belgeye ve README'ye işlenmesi, veri sayılarının güncellenmesi.
- CI'nın GitHub'da ilk gerçek koşusu (bu makinede yalnız statik + yerel çözümleme doğrulaması yapıldı).
- `eval/` dosyaları depo kökünde (`<depo>/eval/`); koşucular `<space>/eval/` yoksa oraya düşer.
  Koordinatör dilerse Dalga 3 öncesi `eval/ayar_seti.yaml` + `eval/sinav_seti.yaml`'ı
  `<space>/eval/`'e de kopyalayabilir (yol çözümleme ikisini de destekler).

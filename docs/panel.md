# KOVAN Panel — hafif yerel arayüz (`scripts/kovan_panel.py`)

**Ne:** Tek dosyalık, stdlib tabanlı, çevrimdışı bir yerel web paneli: kuyruk (inbox), öğütücü durumu,
kaynak kullanımı (CPU/RAM/GPU/disk/süreçler), çıktı sayaçları (eser, chunk, varlık, ilişki, kart,
sembol, tablo, slayt, repo, kod) ve her tür dosya/klasör yükleme. GPU/model yüklemez; CDN kullanmaz.

## Çalıştırma

```powershell
$env:PYTHONIOENCODING='utf-8'
& "D:/kovan/.venv/Scripts/python.exe" scripts\kovan_panel.py --space D:\kovan\spaces\aero-control --port 8090
# tarayıcı: http://127.0.0.1:8090/
```

- `--space` verilmezse `KOVAN_SPACE` → `KOVAN_SPACES_DIR` (veya `runtime/spaces`) altındaki ilk `config.yaml`'lı petek seçilir.
- `--host` varsayılan `127.0.0.1` (yalnız yerel), `--port` varsayılan `8090`.
- **Güvenlik seçenekleri (H11):** `--anahtar <metin>` (boş: `KOVAN_PANEL_ANAHTAR` ya da rastgele üretilir),
  `--max-boyut <MB>` (varsayılan 200; `KOVAN_PANEL_MAX_BOYUT_MB`), `--izinli-host <ad>` (tekrarlanabilir;
  `KOVAN_PANEL_IZINLI_HOST` virgülle). Açılışta oturum anahtarı konsola yazılır ve HTML sayfasına gömülür.
- Panel yalnız **gösterir** ve `inbox/`'a **yazar**; işlemeyi öğütücü yapar (ayrı süreç):
  ```powershell
  & "D:/kovan/.venv/Scripts/python.exe" scripts\kovan_grind.py --space spaces/aero-control --watch --poll 30
  # veya tek tur:
  & "D:/kovan/.venv/Scripts/python.exe" scripts\kovan_grind.py --space spaces/aero-control --once
  ```

## Ekran bölümleri

| Bölüm | Ne gösterir | Kaynak |
|---|---|---|
| **Kuyruk** | bekleyen dosya/klasör sayısı ve listesi, işlenme oranı (%), son turun aşamaları (✓/✗/…), şu anki aşama, son hatalar | `<space>/inbox/`, `outputs/logs/grind.lock`, `grind_status.json`, `cleaned/` |
| **Kaynaklar** | CPU %, RAM (kullanılan/toplam GB + bar), GPU (kullanım % + VRAM; `nvidia-smi` varsa), disk (boş/toplam), RAM'e göre ilk 8 KOVAN Python süreci (script, PID, RAM MB, CPU sn) | `psutil` (varsa) + `nvidia-smi` (varsa) |
| **Çıktılar** | Eser, **Chunk**, Varlık, **İlişki (bağlantı)**, Kart, Sembol, Tablo, Slayt, Repo, Kod dosya/satır; tür dağılımı; sayfaya eşleşen kenar %; kart→sayfa %; dosya boyutları (chips) | `manifest.json` (v2; yoksa dosyalardan kaba sayım), `edge_pages.tsv`, `cards.pages.tsv`, dosya boyutları |
| **Katmanlar** | metin, vector, graph, cards, symbols, tables, slides, repo_map, package — var/yok, sayı, yol | `manifest.json → layers` |
| **Eserler** | tüm eserler (tür, chunk, sayfa, ham var mı) + anlık arama | `manifest.json → books` (yoksa `cleaned/`) |

Yenileme: tarayıcı 2,5 sn'de bir `GET /api/durum` çeker (tek JSON). Kuyruk yüzdesi = `eser / (eser + bekleyen)` × 100
(bekleyen yoksa %100). `son_tur_yuzde` = son turda başarılı aşama / o turda denenmiş aşama (grinder çalışırken 8 aşamaya oran).

## Yükleme — "her şeyi kabul etsin"

- **Dosya seç / sürükle-bırak:** çoklu dosya; **her uzantı ve içerik kabul edilir** (PDF, Office, kod, metin, resim, arşiv, bilinmeyen…).
  Tarayıcı dosyayı `POST /api/yukle?ad=<ad>` ham gövdeyle gönderir; panel `inbox/<ad>`'a yazar.
  Aynı ad varsa `ad-2.ext`, `ad-3.ext`… olur. Uzantı/içerik reddi **yoktur**; öğütücü intake'i (7. tur) desteklenen her şeyi
  (`pdf`, `py`, ofis `xls/ods` dahil, genel metin, görsel, `.zip`) ve **bilinmeyen uzantıları da** kabul eder
  (`sources/raw` → `metin_donustur` ikili katalog sayfası, `kind="binary"`); `.zip` güvenli açılıp `sources/repos/<slug>/`e
  çıkarılır. `inbox/_desteklenmeyen/` artık kullanılmaz; yalnız gizli adlar (`.env`, `*.pem`…) içerik okunmadan
  `sources/raw/rejected/gizli/`ye, bozuk/makrolu/şifreli dosyalar `sources/raw/rejected/on_kontrol/`e taşınır.
- **Klasör seç (`webkitdirectory`):** klasör yapısı korunur → `inbox/<klasör>/alt/dosya…`. Öğütücü intake'i üst düzey
  klasörü repo adayı olarak `sources/repos/<slug>/`'e taşır (yalnız `kind=="book"` dışındaki repo/kod chunk'ları graf dışıdır).
  Sürükle-bırak klasörü tarayıcıya göre düz dosya listesi gelebilir; klasör için **"Klasör seç"** kullanın.
- **Tür dağılımı (`kinds`):** manifest v2 `kinds` artık `book` yanında `text`, `image`, `binary`, `docx`, `xlsx`, `pptx`,
  `csv`, `html`, `epub`, `ipynb`, `py`, `repo` değerlerini de içerebilir (görsel = model API açıklaması, binary = ikili katalog).
- **Metin yapıştır:** `inbox/yapistir-<zaman>.txt` olarak yazılır.
- **Güvenlik (dosya adı — H11):** hedef her zaman `inbox/` altındadır — `..` bileşenleri atılır, `<>:"|?*`, NUL ve
  kontrol karakterleri `_` yapılır, mutlak yol/sürücü öneki yalnız taban adı bırakır (`/etc/passwd` → `passwd`,
  `C:\Windows\...\evil.dll` → `evil.dll`), Windows'un ayrılmış aygıt adları (`CON`, `NUL`, `COM1`…) `_` öneki alır
  (`_CON.txt`), **baştaki nokta korunur** (`.env` gizli kalır → gizlilik tarayıcısı yakalar; `env`'e çevrilmez),
  yazım `.panel_<uuid>.tmp` + `os.replace` ile atomiktir. Uzantı reddi yoktur (her tür kabul; sınıflandırmayı öğütücü yapar).

## Güvenlik (H11 — tarayıcıdan gelen kötü istekler)

| Tehdit | Önlem | Kod |
|---|---|---|
| Ziyaret edilen yabancı site `inbox`'a dosya bırakır (CSRF) | **`Origin` denetimi:** yalnız `http(s)://127.0.0.1:<port>` / `http(s)://localhost:<port>` (ve izinli adlar). `Origin` yoksa (curl/test) kabul; `Origin: null`, farklı port/ad, yol ekli origin → ret. `Sec-Fetch-Site: cross-site` → ret | 403 |
| DNS rebinding / yanlış hedef | **`Host` denetimi:** yalnız `127.0.0.1:<port>`, `localhost:<port>` (port yoksa kabul; port verilmişse dinlenen portla aynı olmalı) + `--izinli-host` / `KOVAN_PANEL_IZINLI_HOST` | 403 |
| Anahtarsız / yabancı istek | **Oturum anahtarı:** açılışta `secrets.token_urlsafe(24)` (ya da `--anahtar` / `KOVAN_PANEL_ANAHTAR`). HTML'e gömülür (`<meta name="kovan-anahtar">` + JS `const ANAHTAR`); JS tüm `/api/*` isteklerine `X-Kovan-Anahtar` başlığı ekler. Anahtar `X-Kovan-Anahtar` başlığı, `?anahtar=` sorgusu veya `kovan_panel_anahtar` çereziyle gelmeli; karşılaştırma `secrets.compare_digest` | 401 |
| Disk doldurma | **Boyut sınırı:** `Content-Length` > sınır (varsayılan **200 MB**; `--max-boyut MB` / `KOVAN_PANEL_MAX_BOYUT_MB`) → gövde okunmadan/Diske yazmadan ret; akış sırasında aşılırsa (`yukle_kaydet(..., max_boyut=...)`) kesilir, `BoyutAsimi`, geçici dosya silinir | 413 |
| İstemcinin kestiği yükleme "başarılı" görünür | **Yarım gövde:** `Content-Length`'ten az bayt gelirse (EOF / bağlantı kapanması) `YarimYukleme` → hata, geçici dosya silinir, "başarılı" denmez | 400 |
| Eksik/uyumsuz gövde çerçevesi | `Content-Length` yok ya da `Transfer-Encoding: chunked` | 411 |
| Bozuk istek | Geçersiz/çelişkili `Content-Length`, sıfır gövde, geçersiz hedef | 400 |

Hata yanıtlarında `Connection: close` gönderilir; `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`,
`Cache-Control: no-store`, `X-Content-Type-Options: nosniff` başlıkları her yanıtta vardır; istek zaman
aşımı 60 sn'dir. Not: anahtar yerel kullanıcıya karşı değil, tarayıcıdan gelen yabancı isteklere karşıdır
(yine de `--host` varsayılanı `127.0.0.1`'dir; dışa açmayın).

## HTTP uçları

| Uç | Yöntem | Anahtar | Dönüş |
|---|---|---|---|
| `/` , `/index.html` | GET | gerekmez (Host/Origin denetimi var) | tek sayfalık HTML (gömülü CSS/JS + oturum anahtarı, çevrimdışı) |
| `/api/durum` | GET | **gerekir** | `{zaman, panel, space{ad,yol}, kuyruk{…}, ciktilar{counts,kinds,kitaplar,katmanlar,sayfali_kenar,kart_sayfa,boyutlar}, kaynaklar{cpu_yuzde,ram,disk,gpu,surecler}}` |
| `/api/saglik` | GET | **gerekir** | `{ok: true, panel, zaman}` |
| `/api/yukle?ad=<ad>&yol=<göreli/yol>` | POST | **gerekir** | gövde = dosya baytları → `{ok, dosya, boyut}` · hata: 4xx/5xx `{ok:false,hata}` (400 yarım/bozuk gövde · 401 anahtar · 403 Host/Origin · 411 Content-Length yok/chunked · 413 boyut sınırı) |

Örnek: `curl -H "X-Kovan-Anahtar: <anahtar>" http://127.0.0.1:8090/api/saglik`

## Testler

```powershell
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_panel.py"
# Ran 29 tests ... OK  (durum toplama, manifest v2/fallback, kilit, yükleme güvenliği, HTTP GET/POST,
#   H11: yabancı Origin/Host → 403, anahtarsız → 401, anahtar başlık/sorgu/çerez → 200, boyut → 413,
#   yarım yükleme → 400 + dosya yok, Content-Length yok/chunked → 411, dosya adı regresyonu)
```

## Sınırlar / notlar

- Panel öğütücüyü **başlatmaz**; kuyruğa eklenen dosyalar bir sonraki `kovan_grind` turunda işlenir (watch modunda otomatik).
- `grind_status.json` aşama sonlarında güncellenir; uzun bir aşama (ör. graf, kart) sürerken yüzde o aşamanın başında kalır
  (aşama içi ilerleme panelde yoktur; çıktı sayaçları manifest'ten gelir ve `space_pack` sonrası tazelenir).
- GPU bilgisi `nvidia-smi` yoksa "yok" görünür; RAM/CPU/süreçler `psutil` yoksa "—" kalır (panel yine çalışır).
- Büyük dosya yükleme tarayıcı→panel arasında tek HTTP isteğidir; varsayılan üst sınır **200 MB**'tır
  (daha büyüğü için `--max-boyut` / `KOVAN_PANEL_MAX_BOYUT_MB` artırılmalı; tarayıcı belleği de sınır olabilir).
- Panelin eski sürümüyle (anahtarsız) açık bir sekme varken sunucu güncellenirse sayfa bir kez yenilenmelidir;
  anahtar HTML'e gömülüdür, eski sekmenin istekleri 401 alır.
- Manifest yoksa panel dosyalardan kaba sayım yapar (chunk/cards/entities/relations satır sayımı); katman listesi boş görünür.

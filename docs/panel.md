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
- `--host` varsayılan `127.0.0.1` (yalnız yerel; kimlik doğrulama yoktur, dışa açmayın), `--port` varsayılan `8090`.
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
- **Güvenlik:** hedef her zaman `inbox/` altındadır — `..` bileşenleri atılır, `<>:"|?*` ve kontrol karakterleri `_` yapılır,
  mutlak yol/kök kabul edilmez, yazım `.panel_<uuid>.tmp` + `os.replace` ile atomiktir. Boyut sınırı yoktur (disk sınırı).

## HTTP uçları

| Uç | Yöntem | Dönüş |
|---|---|---|
| `/` | GET | tek sayfalık HTML (gömülü CSS/JS, çevrimdışı) |
| `/api/durum` | GET | `{zaman, panel, space{ad,yol}, kuyruk{…}, ciktilar{counts,kinds,kitaplar,katmanlar,sayfali_kenar,kart_sayfa,boyutlar}, kaynaklar{cpu_yuzde,ram,disk,gpu,surecler}}` |
| `/api/saglik` | GET | `{ok: true, panel, zaman}` |
| `/api/yukle?ad=<ad>&yol=<göreli/yol>` | POST | gövde = dosya baytları → `{ok, dosya, boyut}` (hata: 4xx/5xx `{ok:false,hata}`) |

## Testler

```powershell
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_panel.py"
# Ran 16 tests ... OK  (durum toplama, manifest v2/fallback, kilit, yükleme güvenliği, HTTP GET/POST)
```

## Sınırlar / notlar

- Panel öğütücüyü **başlatmaz**; kuyruğa eklenen dosyalar bir sonraki `kovan_grind` turunda işlenir (watch modunda otomatik).
- `grind_status.json` aşama sonlarında güncellenir; uzun bir aşama (ör. graf, kart) sürerken yüzde o aşamanın başında kalır
  (aşama içi ilerleme panelde yoktur; çıktı sayaçları manifest'ten gelir ve `space_pack` sonrası tazelenir).
- GPU bilgisi `nvidia-smi` yoksa "yok" görünür; RAM/CPU/süreçler `psutil` yoksa "—" kalır (panel yine çalışır).
- Büyük dosya yükleme tarayıcı→panel arasında tek HTTP isteğidir; çok büyük dosyalarda (GB'lar) tarayıcı belleği sınırı olabilir.
- Manifest yoksa panel dosyalardan kaba sayım yapar (chunk/cards/entities/relations satır sayımı); katman listesi boş görünür.

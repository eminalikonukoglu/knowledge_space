# UZAY (KOVAN paneli) — hafif yerel arayüz (`scripts/kovan_panel.py`)

**Ne:** Tek dosyalık, stdlib tabanlı, çevrimdışı bir yerel web paneli: kuyruk (inbox), öğütücü durumu,
kaynak kullanımı (CPU/RAM/sanal bellek/GPU/disk/süreçler + **kaynak geçmişi**), çıktı sayaçları
(eser, chunk, varlık, ilişki, kart, sembol, tablo, slayt, repo, kod), **indirilebilir korpuslar**
(`SKILL.md` + klasör → zip; `docs/korpus_paketi.md`) ve her tür dosya/klasör yükleme.
GPU/model yüklemez; CDN kullanmaz.

> **Şifre notu (2026-12-25):** Panel şimdilik **şifresiz / anahtarsız** çalışır ("araç modu"). Eski oturum
> anahtarı denetimi kodda durur ama **kapalıdır**: `kovan_panel.py` içinde `SIFRE_DENETIMI_ACIK = False`.
> İleride şifreli hâle döndürmek için o satırı `True` yapın ya da `KOVAN_PANEL_SIFRE=1` verin (eski 401 davranışı aynen döner).

## Çalıştırma

```powershell
$env:PYTHONIOENCODING='utf-8'
& "D:/kovan/.venv/Scripts/python.exe" scripts\kovan_panel.py --space D:\kovan\spaces\aero-control --port 8090
# tarayıcı: http://127.0.0.1:8090/
```

- `--space` verilmezse `KOVAN_SPACE` → `KOVAN_SPACES_DIR` (veya `runtime/spaces`) altındaki ilk `config.yaml`'lı petek seçilir.
- `--host` varsayılan `127.0.0.1` (yalnız yerel), `--port` varsayılan `8090`.
- **Güvenlik seçenekleri (H11):** `--anahtar <metin>` (boş: `KOVAN_PANEL_ANAHTAR` ya da rastgele üretilir; denetim
  yalnız `KOVAN_PANEL_SIFRE=1` / `SIFRE_DENETIMI_ACIK=True` iken uygulanır), `--max-boyut <MB>` (varsayılan 200;
  `KOVAN_PANEL_MAX_BOYUT_MB`), `--izinli-host <ad>` (tekrarlanabilir; `KOVAN_PANEL_IZINLI_HOST` virgülle).
  Açılışta anahtar HTML sayfasına gömülür; şifre denetimi kapalıyken konsola "Şifre denetimi: KAPALI (araç modu)" yazılır.
- **Kaynak geçmişi:** panel açılışta bir arka plan iş parçacığı başlatır; `KOVAN_PANEL_GECMIS_SN` (varsayılan 20 sn;
  `0` = kapalı) aralıkla CPU / RAM / sanal bellek / GPU / disk + KOVAN süreçlerini (script, pid, RAM MB, toplam CPU sn)
  `<space>/outputs/logs/kaynak_gecmisi.jsonl` dosyasına ekler (satır başına bir JSON; 2 MB'ı aşınca son 4320 kayıt kalır
  ≈ 24 saat). Panel, son 60 dk özetini (ort/max yüzdeler, süreç başına RAM ort/max, CPU ort/max, CPU süresi, RAM·dk) gösterir.
- Panel yalnız **gösterir** ve `inbox/`'a **yazar**; işlemeyi öğütücü yapar (ayrı süreç):
  ```powershell
  & "D:/kovan/.venv/Scripts/python.exe" scripts\kovan_grind.py --space spaces/aero-control --watch --poll 30
  # veya tek tur:
  & "D:/kovan/.venv/Scripts/python.exe" scripts\kovan_grind.py --space spaces/aero-control --once
  ```

## Sekmeler

Üst menü işin akış sırasını izler; açılışta **Sor** gelir. Adres sekmeyi tutar (`#sor`, `#kitaplik`, `#collecting/sira` …).

| Sekme | Ne yapılır |
|---|---|
| **Sor** | soru kutusu; soru **anahtar kelimelere ve araştırma konularına** ayrılır (konular tıklanarak seçilir), "Kaynak topla" Collecting'i başlatır; altında cevap (formüller MathML, atıf tıklanınca kaynak vurgulanır) |
| **Collecting** | seçilen konular için açık kaynaklarda arama, eleme, onayla indirme, kimlik doğrulama; Bulunanlar, Sıradakiler, Kaynaklar, Olaylar |
| **Kitaplık** | dosya / klasör / metin ekleme, kuyruk, tüm eserler (ad, yazar, sayfa, paylaşılabilir mi) ve arama |
| **Paylaş** | korpusları indirme ve yeniden üretme |
| **Sistem** | işlemci, RAM, sanal bellek, ekran kartı, disk; modelleri bellekten çıkarma; süreçler, geçmiş, son tur, çıktılar, katmanlar |

Kitaplık listesi `/api/durum → kitaplik` alanından gelir ve `cleaned/` altındaki **tüm** eserleri içerir
(`ciktilar.kitaplar` yalnız manifest'teki paylaşılabilir eserlerdir).

### Collecting (`scripts/toplama.py`)

Adımlar: Kapsam → Arama → Eleme → **kullanıcı onayı** → İndirme → Doğrulama → Kitaplığa (`inbox/`).

- **Hedef korpus:** her araştırma varsayılan olarak **kendi korpusunu** açar (`<petekler>/<konu-slug>/`; ilk eser doğrulanınca).
  Kartta "Ekle: …" seçilirse eserler var olan korpusa gider. "Zaten var" elemesi yalnız hedef korpusa bakar.
- **Kaynaklar (29 Ara 2026 — D31/S-4):** panel köprüsü (`toplama_kopru.py`) CLI adaptörlerinin tamamını kullanır
  (**17–19 kaynak**: NASA NTRS, arXiv, HAL, Zenodo, Internet Archive, DOAJ, HuggingFace, Crossref, Europe PMC, DataCite,
  Gutendex, Open Library, PubMed, CORE / Semantic Scholar / Google Books (anahtarlıysa) + 5 yeni adaptör — OAPEN/DOAB,
  Wikisource, Figshare, Dryad, OSF; `OPENALEX_API_KEY` varsa OpenAlex = +1). Özel `biorxiv`/`hathitrust` panelde yoktur.
  Yalnız bu servislerin sunucularından, https ile indirilir; dosya başına üst sınır 200 MB. Ayrıntı: `docs/toplama_otonom.md` §11.
  *(Önce: 11 anahtarsız + OpenAlex = 12 kaynak.)*
- **Eleme:** kitaplıkta olan başlıklar düşer; kalanları LLM puanlar (LLM yoksa sorgu kelimeleri). Doğrudan
  konuyla ilgili olanlar seçili gelir; "İndir" düğmesine basılmadan hiçbir dosya inmez.
- **Doğrulama:** başlık/yazar PDF'in ilk sayfalarında aranır (`docs/kimlik.md`). Uymayan elenir, okunamayan "Kontrol gerekli" olur
  ve ancak "Yine de ekle" ile kitaplığa girer.
- **Lisans (D27 — bilgi amaçlı):** `kimlikler.json`'a `acik` / `kisisel` / `belirsiz` **etiket** olarak yazılır; hiçbir aşamada
  engel değildir, cevap hattı tüm eserleri kapsar (`KOVAN_CEVAP_KAPSAM=acik-only` eski davranış; `docs/lisans_bilgi_karari.md`).
  `kimlikler.json` olmayan petekte dosya oluşturulmaz.
- **İşleme otomatiktir:** panel her korpus için bir işleyici açar (`otonom_isleyici.py`); korpuslar sırayla işlenir.
- Durum `outputs/collecting/arastirma.json`, biten araştırmalar `outputs/collecting/gecmis/`.
- API: `POST /api/ayir {soru}`; `POST /api/toplama {islem: baslat|indir|al|durdur|kapat|cikar, …}` (`baslat` için `hedef`: `"yeni"`
  (varsayılan) ya da korpus klasör adı); durum `/api/durum → toplama`.
- **Uzun liste:** Sor'a yapıştırılan liste adımlara ve anahtar kelimelere ayrılır; her kelime genişletilip bütün kaynaklarda
  aranır. Collecting'de adıma basınca liste o adıma süzülür, "Anahtar kelimeler" sekmesi her kelimenin sorgularını ve
  bulduğu eser sayısını gösterir, "Listeyi indir" Excel'de açılan CSV verir. Ayrıntı: `docs/toplama_otonom.md` §12.

### Korpus seçimi yok, raflar var

Soruda korpus seçilmez: `korpus_bul.py` soruyu korpus adları ve örnek eserlerle LLM'e gösterip en uygun korpusu bulur
(LLM yoksa kelime eşleşmesi, o da ayırt etmezse son kullanılan korpus). Korpus değişirse modeller yeniden açılır.
`/api/sor` cevabı `petek`, `korpus` (başlık) ve kaynakların `eserler` {slug: baslik, yazar} bilgisini taşır.
Kitaplık'ta korpuslar raf olarak durur (`POST /api/petek {slug}`); yüklenen dosya açık rafa gider. Soru, açık rafı
değiştirmez. Karışmış bir korpusu bölmek için: `scripts/korpus_ayir.py`.

## Veri bölümleri ve kaynakları

| Bölüm | Ne gösterir | Kaynak |
|---|---|---|
| **Kuyruk** | bekleyen dosya/klasör sayısı ve listesi, işlenme oranı (%), son turun aşamaları (✓/✗/…), şu anki aşama, son hatalar | `<space>/inbox/`, `outputs/logs/grind.lock`, `grind_status.json`, `cleaned/` |
| **Kaynaklar** | CPU %; **RAM (fiziksel)**: kullanım % + kullanılan/toplam GB + bar; **Sanal bellek (pagefile/commit)**: kullanım % + kullanılan/toplam GB + bar (Windows: `GlobalMemoryStatusEx` — anında; `psutil.swap_memory` bu PC'de askıda kaldığı için kullanılmaz, diğer platformlarda psutil); GPU: kullanım % · VRAM kullanılan/toplam GB (VRAM %) + bar; disk: boş/toplam GB · % dolu; KOVAN Python süreçleri (script, PID, RAM MB, toplam CPU sn, **anlık CPU %** — 1 çekirdek = %100, önceki yanıta göre fark); **kaynak geçmişi** tablosu (son 60 dk: örnek sayısı, CPU/RAM/sanal/GPU ort–max, süreç başına RAM ort/max, CPU % ort/max, CPU süresi, RAM·dk) | `psutil` (varsa) + `nvidia-smi` (varsa) + `kaynak_gecmisi.jsonl` |
| **Çıktılar** | Eser, **Chunk**, Varlık, **İlişki (bağlantı)**, Kart, Sembol, Tablo, Slayt, Repo, Kod dosya/satır; tür dağılımı; sayfaya eşleşen kenar %; kart→sayfa %; dosya boyutları (chips) | `manifest.json` (v2; yoksa dosyalardan kaba sayım), `edge_pages.tsv`, `cards.pages.tsv`, dosya boyutları |
| **Korpuslar** | sunulan petekler (mevcut petek + aynı üst klasördeki KOVAN petekleri): kapsam (tum — varsayılan, 29 Ara 2026 / acik — eski / filtre-yok), eser, chunk, kart, zip MB, durum (hazır / güncel değil — Yenile / henüz üretilmedi); **İndir** (`<slug>-korpus.zip`: kökte `SKILL.md` + `<slug>-korpus/` klasörü — metinler, lexical indeks, kartlar, graf, `arac/space_explore.py`) ve **Yenile/Üret** düğmeleri | `korpus_paketi.py` (`<space>/outputs/korpus/`; `docs/korpus_paketi.md`) |
| **Katmanlar** | metin, vector, graph, cards, symbols, tables, slides, repo_map, package — var/yok, sayı, yol | `manifest.json → layers` |
| **Eserler** | tüm eserler (ad, yazar, yıl, sayfa, paylaşılabilir mi) + anlık arama | `cleaned/` + `kimlikler.json` |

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
| Anahtarsız / yabancı istek | **Oturum anahtarı (CSRF) — ŞİMDİLİK KAPALI (araç modu, 2026-12-25):** `SIFRE_DENETIMI_ACIK = False`; `/api/*` anahtarsız kabul edilir. **Açıkken** (satırı `True` yapın ya da `KOVAN_PANEL_SIFRE=1`): açılışta `secrets.token_urlsafe(24)` (ya da `--anahtar` / `KOVAN_PANEL_ANAHTAR`); HTML'e gömülür (`<meta name="kovan-anahtar">` + JS `const ANAHTAR`); JS tüm `/api/*` isteklerine `X-Kovan-Anahtar` başlığı ekler; anahtar `X-Kovan-Anahtar` başlığı, `?anahtar=` sorgusu veya `kovan_panel_anahtar` çereziyle gelmeli; karşılaştırma `secrets.compare_digest` | kapalıyken — · açıkken 401 |
| Disk doldurma | **Boyut sınırı:** `Content-Length` > sınır (varsayılan **200 MB**; `--max-boyut MB` / `KOVAN_PANEL_MAX_BOYUT_MB`) → gövde okunmadan/Diske yazmadan ret; akış sırasında aşılırsa (`yukle_kaydet(..., max_boyut=...)`) kesilir, `BoyutAsimi`, geçici dosya silinir | 413 |
| İstemcinin kestiği yükleme "başarılı" görünür | **Yarım gövde:** `Content-Length`'ten az bayt gelirse (EOF / bağlantı kapanması) `YarimYukleme` → hata, geçici dosya silinir, "başarılı" denmez | 400 |
| Eksik/uyumsuz gövde çerçevesi | `Content-Length` yok ya da `Transfer-Encoding: chunked` | 411 |
| Bozuk istek | Geçersiz/çelişkili `Content-Length`, sıfır gövde, geçersiz hedef | 400 |

Hata yanıtlarında `Connection: close` gönderilir; `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`,
`Cache-Control: no-store`, `X-Content-Type-Options: nosniff` başlıkları her yanıtta vardır; istek zaman
aşımı 60 sn'dir. Not: anahtar (açıkken) yerel kullanıcıya karşı değil, tarayıcıdan gelen yabancı isteklere karşıdır
(yine de `--host` varsayılanı `127.0.0.1`'dir; dışa açmayın). Anahtar kapalıyken bile Host/Origin/Sec-Fetch-Site
denetimi (403) ve yükleme boyut/yarım gövde denetimleri (413/411/400) aynen sürer.

## HTTP uçları

"Anahtar" sütunu: **şimdilik kapalı** (araç modu) — `KOVAN_PANEL_SIFRE=1` / `SIFRE_DENETIMI_ACIK=True` iken "gerekir" olur.

| Uç | Yöntem | Anahtar | Dönüş |
|---|---|---|---|
| `/` , `/index.html` | GET | gerekmez (Host/Origin denetimi var) | tek sayfalık HTML (gömülü CSS/JS + oturum anahtarı, çevrimdışı) |
| `/api/durum` | GET | kapalı | `{zaman, panel, space{ad,yol}, kuyruk{…}, ciktilar{counts,kinds,kitaplar,katmanlar,sayfali_kenar,kart_sayfa,boyutlar}, kaynaklar{cpu_yuzde,ram{kullanilan_gb,toplam_gb,yuzde},sanal{…,kaynak},disk,gpu{…,vram_yuzde},surecler[{pid,script,ram_mb,cpu_sn,cpu_yuzde}]}, gecmis{var,ornek_sayisi,cpu,ram,sanal,gpu,surecler[]}, korpuslar[…]}` |
| `/api/saglik` | GET | kapalı | `{ok: true, panel, zaman}` |
| `/api/yukle?ad=<ad>&yol=<göreli/yol>` | POST | kapalı | gövde = dosya baytları → `{ok, dosya, boyut}` · hata: 4xx/5xx `{ok:false,hata}` (400 yarım/bozuk gövde · 401 anahtar [açıkken] · 403 Host/Origin · 411 Content-Length yok/chunked · 413 boyut sınırı) |
| `/api/korpuslar` | GET | kapalı | `{korpuslar:[{slug,baslik,yol,kapsam,kapsam_notu,eser,chunk,kart,varlik,iliski,zip,zip_boyut_mb,zip_zaman,uretim,guncel,durum,uyarilar,hata}]}` |
| `/api/korpus/uret?ad=<slug>` | POST | kapalı | korpusu yeniden üretir → `{ok, korpus{slug,baslik,kapsam,eser_sayisi,zip,zip_boyut_mb,sure_sn,counts,uyarilar,fts5}, korpuslar[…]}` · bilinmeyen slug → 404 |
| `/api/korpus/indir?ad=<slug>[&yenile=1]` | GET | kapalı | `application/zip` akışı (`Content-Disposition: attachment; filename="<slug>-korpus.zip"`, 1 MB parçalar); zip yoksa / `yenile=1` ise önce üretir · bilinmeyen slug → 404 JSON |

Örnek: `curl http://127.0.0.1:8090/api/saglik` (anahtar kapalıyken) · `curl -OJ "http://127.0.0.1:8090/api/korpus/indir?ad=aero-control"`

## Testler

```powershell
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_panel.py"
# Ran 38 tests ... OK  (durum toplama, manifest v2/fallback, kilit, yükleme güvenliği, HTTP GET/POST,
#   H11: yabancı Origin/Host → 403, anahtar (sifre_gerekli=True / KOVAN_PANEL_SIFRE=1) → 401, başlık/sorgu/çerez → 200,
#   varsayılan şifre KAPALI → anahtarsız /api/* 200, boyut → 413, yarım yükleme → 400 + dosya yok,
#   Content-Length yok/chunked → 411, dosya adı regresyonu;
#   KorpusHttpTestleri: /api/korpuslar, POST /api/korpus/uret, GET /api/korpus/indir (zip), otomatik üretim, 404, arayüz;
#   GecmisTestleri: kaynak geçmişi özet matematiği, örnek alma, süreç CPU % farkı)
# + tests/test_korpus_paketi.py (8 test) → docs/korpus_paketi.md §6
```

## Sınırlar / notlar

- Panel öğütücüyü **başlatmaz**; kuyruğa eklenen dosyalar bir sonraki `kovan_grind` turunda işlenir (watch modunda otomatik).
- `grind_status.json` aşama sonlarında güncellenir; uzun bir aşama (ör. graf, kart) sürerken yüzde o aşamanın başında kalır
  (aşama içi ilerleme panelde yoktur; çıktı sayaçları manifest'ten gelir ve `space_pack` sonrası tazelenir).
- GPU bilgisi `nvidia-smi` yoksa "yok" görünür; RAM/CPU/süreçler `psutil` yoksa "—" kalır (panel yine çalışır).
- Büyük dosya yükleme tarayıcı→panel arasında tek HTTP isteğidir; varsayılan üst sınır **200 MB**'tır
  (daha büyüğü için `--max-boyut` / `KOVAN_PANEL_MAX_BOYUT_MB` artırılmalı; tarayıcı belleği de sınır olabilir).
- Panelin eski sürümüyle açık bir sekme varken sunucu güncellenirse sayfa bir kez yenilenmelidir; şifre denetimi
  açıkken anahtar HTML'e gömülüdür, eski sekmenin istekleri 401 alır (şu an kapalı — araç modu).
- RAM "undefined / undefined GB" hatası (2026-12-25 öncesi): JS `r.kullanilan_gb` yerine `r.ram.kullanilan_gb`
  okumalıydı; düzeltildi ve RAM/sanal bellek artık **yüzde + GB + bar** olarak gösteriliyor.
- `psutil.swap_memory()` bu Windows makinesinde askıda kalabildiği için sanal bellek (commit) okuması Windows'ta
  `ctypes` + `GlobalMemoryStatusEx` ile yapılır (anında); `_surec_listesi` yalnız python süreçleri için
  cmdline/memory/cpu çağırır (süreç taraması ~1,3 sn → ~0,02 sn).
- Manifest yoksa panel dosyalardan kaba sayım yapar (chunk/cards/entities/relations satır sayımı); katman listesi boş görünür.

## Soru sor (cevap servisi, 2026-12-28)

- Panelin üstündeki kutu `POST /api/sor` (`{"soru": "..."}`, `Content-Type: application/json`) ile `scripts/cevap_servisi.py`
  alt sürecine sorar. Süreç ilk soruda açılır, modelleri ve indeksi bellekte tutar; ağ portu açmaz.
- Boşta 15 dakika kalınca kapanır (`KOVAN_SERVIS_BOSTA_SN`). "Modelleri bellekten çıkar" düğmesi hemen kapatır
  (`POST /api/servis/kapat`). Aynı anda tek soru: ikincisi 409 alır. Günlük: `outputs/logs/cevap_servisi.log`.
- Yüklemeden önce boş RAM denetlenir (`kovan_paths.agir_is_denetimi`): GPU'da ~4 GB, CPU'da ~6 GB gerekir; yoksa panel
  nedeni gösterir. `build_vector_index` ve `build_fact_cards` aynı denetimi yapar, 120 sn bekler (`KOVAN_BELLEK_BEKLE_SN`),
  yer açılmazsa 3 koduyla durur. Kapatmak: `KOVAN_BELLEK_DENETIM=0`.
- `KOVAN_RAM_LIMIT_GB` gerçek bir tavan değildir: yalnız o sürecin RAM'deki kısmını kırpar, ayrılan belleği sınırlamaz.

# KOVAN — Kaynak Toplama Bağımsız Canlı Doğrulama Raporu (28 Aralık 2026)

> **Doğrulayan:** Ajan 7 (bağımsız doğrulama ve kapanış ajanı) · **Tarih:** 28 Aralık 2026, ~15:57–16:10 (yerel)
> **Klasör:** `C:\Users\108097\Desktop\KOVAN_2.0TEST\knowledge_space\runtime` · **Python:** `.\venv\Scripts\python.exe` (3.11.18), `-X utf8`
> **Kısıtlar:** Kod dosyalarına dokunulmadı; git commit/push yapılmadı; panelden yalnız HTTP GET ile
> durum okundu. 16:12:54'e kadar canlı panel (127.0.0.1:8090), otonom işleyici ve `kovan_grind.py`
> süreçlerine dokunulmadı; **ancak 16:12:54'te bu süreçlerin canlılığını kontrol etmek için çağrılan
> `os.kill(pid, 0)` Windows'ta hedef süreci sonlandırdığı için panel (PID 15908), otonom işleyici
> (PID 29456) ve grind (PID 11796) durdu — bkz. §6.6 (OLAY).** API anahtarı değeri hiçbir komut
> çıktısına, belgeye veya loga yazılmadı.
> **İlgili belgeler:** [`docs/kaynak_toplama.md`](kaynak_toplama.md) §12 (canlı günlük) ·
> [`docs/kaynak_toplama_kaydi.md`](kaynak_toplama_kaydi.md) (kapanış kaydı) · [`kaynak_katalog.json`](../kaynak_katalog.json).

## 1. Özet

| Alan | Sonuç |
|---|---|
| Tam test paketi (`unittest discover -s tests -q`) | **PASS** — `Ran 1334 tests in 250.679s — OK (skipped=2)`, çıkış 0 |
| Modül koşuları (kaynak 8 dosya + canlı) | **PASS** — 166 OK + 1 opt-in atlandı (`Ran 167 tests in 8.177s — OK (skipped=1)`) |
| Collecting / otonom / LLM / panel / regresyon | **PASS** — toplama 35, köprü 12, otonom 17, LLM 29, panel 56, görsel 2, paket 7 = 158 OK |
| `tests.test_kaynak_canli` (`KOVAN_CANLI_TEST=1`, geçici dizinler) | **PASS** — `Ran 1 test in 4.517s — OK`; geçici `kt`/`gelen` dizinleri oluşmadı |
| Canlı kaynak smoke (16 adaptör) | **KISMİ** — 10 adaptör kayıt döndürdü, biorxiv 0 eşleşme ile yanıt verdi; 5 hata/atlama (openalex 429, semanticscholar 429, googlebooks 429, gutendex zaman aşımı, core anahtarsız); **hathitrust adaptör kusuru** (API 200, adaptör 0 kayıt) |
| `kaynaklar --json` | **PASS** — 16 adaptör (9 P0 varsayılan + 7 P1), 8858 bayt, anahtar değeri yok |
| MCP köprüsü (salt-okunur stdio smoke) | **PASS (sınırlı)** — `--yardim` 6 araç; onay kapalıyken `kaynak_onayla` reddi; bilinmeyen araç/olmayan iş hataları; sır yok. Kalıcı birim testi yok |
| LLM canlı smoke (anthropic) | **PASS** — `harici=True, protokol=anthropic, model=deepseek-v4.1-flash-1214, text='OK', error=None, seconds=0.24`; ikinci istek `error=None, seconds=1.41, 104 karakter` |
| `docs/llm_harici.md` çapraz kontrolü | **PASS (bir güncellik notuyla)** — ayarlar ve canlı sonuç tutarlı; belgenin sonundaki "Bilinen açık noktalar" bölümü güncelliğini yitirmiş (testler düzeltildi, yeşil) |
| Panel `/api/durum` + `GET /` | **PASS** — HTTP 200; `otonom_isleyici` var; `toplama.yontemler` içinde DOAJ var; kuyruk alanları dolu; HTML'de 8 gerekli id mevcut |
| Otonom işleyici / kuyruk canlı durumu | **16:08:50'ye kadar DEVAM EDİYOR** — 16:01:38'de 7/26 (%26,9), 16:04:36'da 8/26 (%30,8), 16:08:50 ve 16:12:54'te 8/26; aşama `convert`; korpus zip 25 Aralık'tan beri güncellenmedi |
| **OLAY — 16:12:54** | **FAIL (Ajan 7 hatası):** Süreç canlılık kontrolü için `os.kill(pid, 0)` kullanıldı; Windows'ta bu çağrı hedef süreci sonlandırır. PID 29456 (otonom işleyici), 11796 (kovan_grind) ve 15908 (panel) bu çağrıyla öldü; panel 8090 kapandı, grind 8/26'da kesildi. Süreçler yeniden başlatılmadı (talimat gereği); kurtarma adımları §6.6'da |
| `otonom_isleyici.py --durum` | **KISMİ / kusur** — çıkış 0 ama kayıtlı durumu göstermiyor (kendi PID'i + `bekliyor`); kayıtlı dosya: `pasif`, `son_hata="başka bir otonom işleyici çalışıyor"` |
| Hijyen: API anahtarı taraması | **PASS** — 264 aday dosyada (187 izlenen + 77 izlenmeyen; `.env` hariç) anahtar öneki yok; yalnız `.env`'de 1 kez |
| `git check-ignore .env` | **PASS** — `.gitignore:2:.env` |
| Korsan alan adı taraması | **PASS** — yalnız `kara_liste.py` ve yasak bağlamındaki anmalar (bağlantı/kaynak yok) |
| Kod değişikliği / commit | Yok — yalnız bu belge, `docs/kaynak_toplama_kaydi.md`, `docs/kaynak_toplama.md` §12 ve `kaynak_katalog.json` `son_dogrulama` alanları |

## 2. Tam test paketi

Komut (kanıt dosyası: `C:\Users\108097\AppData\Local\Temp\ivmex\ajan7_tam_test.txt`, 12570 bayt,
15:57:10–16:01:21):

```powershell
cd C:\Users\108097\Desktop\KOVAN_2.0TEST\knowledge_space\runtime
.\venv\Scripts\python.exe -m unittest discover -s tests -q *> C:\Users\108097\AppData\Local\Temp\ivmex\ajan7_tam_test.txt
```

Sonuç (dosyanın son satırları): `Ran 1334 tests in 250.679s` / `OK (skipped=2)`, çıkış kodu 0.
Önceki tam koşu 1330 test OK (skipped=2) idi; artış +4 panel testinden (52 → 56) geliyor. Atlanan 2 testten
biri opt-in `tests.test_kaynak_canli`; diğeri ortam koşuluna bağlı mevcut bir atlama (önceki tam koşuyla
aynı sayı; `-q` çıktısı test adı vermediğinden adı burada iddia edilmiyor). Tam suite canlı panel/grinder
çalışırken koşturuldu; 250,68 sn sürdü.

### 2.1 Modül koşuları (28 Ara 2026, 15:58–16:08; `-q`, `-X utf8`)

| Komut | Sonuç | Süre | Çıkış |
|---|---|---|---|
| `python -m unittest tests.test_kaynak_temel` | 30 test OK | 0,064 sn | 0 |
| `python -m unittest tests.test_kaynak_politika` | 20 test OK | 0,003 sn | 0 |
| `python -m unittest tests.test_kaynak_esle` | 12 test OK | 0,002 sn | 0 |
| `python -m unittest tests.test_kaynak_jats` | 11 test OK | 0,006 sn | 0 |
| `python -m unittest tests.test_kaynak_indir` | 30 test OK | 1,826 sn | 0 |
| `python -m unittest tests.test_kaynak_adaptorleri` | 25 test OK | 0,058 sn | 0 |
| `python -m unittest tests.test_kaynak_akis` | 22 test OK | 3,326 sn | 0 |
| `python -m unittest tests.test_kaynak_guvenlik` | 16 test OK | 0,275 sn | 0 |
| Bu 8 modül + `test_kaynak_canli` birlikte | 167 test — OK (skipped=1) | 8,177 sn | 0 |
| `python -m unittest tests.test_kaynak_canli` (varsayılan) | 1 test atlandı (`skipped=1`) | 0,000 sn | 0 |
| `KOVAN_CANLI_TEST=1` + geçici `KOVAN_KAYNAK_DIR`/`KOVAN_GELEN_DIR` ile `-v` | **1 test OK** | 4,517 sn | 0 |
| `python -m unittest tests.test_toplama` | 35 test OK | 6,069 sn | 0 |
| `python -m unittest tests.test_toplama_kopru` | 12 test OK | 0,122 sn | 0 |
| `python -m unittest tests.test_otonom_isleyici` | 17 test OK | 1,292 sn | 0 |
| `python -m unittest tests.test_kovan_llm` | 29 test OK | 20,335 sn | 0 |
| `python -m unittest tests.test_panel` | **56 test OK** | 17,020 sn | 0 |
| `python -m unittest tests.test_gorsel_donustur.KovanLLMFilesTestleri` | 2 test OK | 0,023 sn | 0 |
| `python -m unittest tests.test_paket_modu.TestHariciLLMEntegrasyon` | 7 test OK | 3,099 sn | 0 |

`KOVAN_CANLI_TEST=1` koşusu (geçici dizinler: `…\Temp\ivmex\ajan7_canli_kt`, `…\ajan7_canli_gelen`):

```text
test_kaynaklar_bilgisi_ve_kucuk_arama (tests.test_kaynak_canli.CanliSmokeTest...) ... ok
Ran 1 test in 4.517s
OK
EXIT=0 SURE_SN=5.23
GEÇİCİ KT VAR MI: False GELEN VAR MI: False
```

## 3. Canlı kaynak smoke (salt-okunur; `--onbellek-yok --zenginlestirme-yok --json`)

Tüm komutlar `runtime` klasöründen `.\venv\Scripts\python.exe -X utf8 scripts\kaynak_topla.py …` ile
koşturuldu; hiçbiri iş klasörü/önbellek/`gelen/` yazmadı (`ara` dosya yazmaz; `--onbellek-yok`).
JSON çıktıları PowerShell yönlendirmesiyle UTF-16 olarak kaydedildi ve UTF-16 olarak okundu.

### 3.1 Ana smoke — 5 kaynak (`microplastics`, `--limit 2`)

```powershell
.\venv\Scripts\python.exe scripts\kaynak_topla.py ara "microplastics" --kaynak crossref,arxiv,europepmc,doaj,datacite --limit 2 --zenginlestirme-yok --onbellek-yok --json
```

Çıkış 0; duvar süresi 46,37 sn; `tamam=true`, `toplam_tekil=10`, `sure_ms=45827`;
`sayaclar = {"ham": 10, "tekil": 10, "acik": 5, "kisisel": 2, "belirsiz": 3}`;
`uyarilar = ["ILETISIM_EPOSTASI yok: polite pool ve Unpaywall zenginleştirmesi sınırlı/atlanır."]`;
çıktıda API anahtarı yok. Kanıt: `…\Temp\ivmex\ajan7_ara_smoke.json` (14700 bayt, 15:58:06).

| Kaynak | `tamam` | `getirilen` | `toplam_eslesme` | `sure_ms` | `hata` | `ipucu` |
|---|---|---|---|---|---|---|
| `crossref` | true | 2 | 29807 | 4312 | null | null |
| `arxiv` | true | 2 | 115 | 577 | null | null |
| `europepmc` | true | 2 | 33755 | 625 | null | null |
| `doaj` | true | 2 | 7559 | 45827 | null | null |
| `datacite` | true | 2 | 11172 | 4204 | null | null |

Kayıtlardan örnek alanlar: 10 kayıt tekil; `acik` 5, `kisisel` 2, `belirsiz` 3 (ör. doaj kayıtları
`kisisel`, arxiv ön baskıları `acik`, datacite kayıtları `belirsiz`). `job_id`/dosya alanı yok (dosya
yazılmadı).

### 3.2 Diğer 11 adaptör (ayrı koşular, aynı gün)

| Kaynak(lar) | Komut özeti | Çıkış | Süre | Sonuç | Kanıt |
|---|---|---|---|---|---|
| openalex, openlibrary, archive, zenodo, pubmed, hathitrust | `ara "microplastics" --kaynak openalex,openlibrary,archive,zenodo,pubmed,hathitrust --limit 2 --zenginlestirme-yok --onbellek-yok --json` | 0 | `sure_ms=31546` | 6 kayıt (openlibrary 2, archive 2, pubmed 2); hatalar aşağıda | `…\ajan7_ara_grup1.json` |
| zenodo (tekrar) | `ara "microplastics" --kaynak zenodo --limit 2 --zenginlestirme-yok --onbellek-yok --json` | 0 | `sure_ms=21764` | **ok**, 2 kayıt, `toplam=3380`, ikisi de `acik` | `…\ajan7_ara_zenodo2.json` |
| core, semanticscholar, googlebooks, gutendex | `ara "microplastics" --kaynak core,semanticscholar,googlebooks,gutendex --limit 2 --zenginlestirme-yok --onbellek-yok --json` | 0 | `sure_ms=25436` | 0 kayıt; 4 hata/atlama | `…\ajan7_ara_grup2.json` |
| biorxiv | `ara "microplastics" --kaynak biorxiv --tarih-baslangic 2026-12-01 --tarih-bitis 2026-12-28 --limit 2 --zenginlestirme-yok --onbellek-yok --json` | 0 | `sure_ms=13875` | `tamam=true`, `getirilen=0`, `toplam_eslesme=6169` | `…\ajan7_ara_biorxiv.json` |
| hathitrust (kimlikle) | `ara "kimlik" --kaynak hathitrust --hathi-kimlik <değer> --limit 2 …` | 0 | 0,4–0,6 sn / istek | Öneksiz kimlikler HTTP 400; `oclc:424023` adaptörde 0 kayıt (API 200 + kayıt var) | `…\ajan7_ara_hathi*.json` |

Kaynak başına ayrıntı:

| Kaynak | Uç (GET) | Sonuç | Hata / not |
|---|---|---|---|
| `openalex` | `https://api.openalex.org/works` | **HATA** | `HTTP 429: {"error":"Rate limit exceeded","message":"Insufficient budget. This request has no API key, so it counts against the free daily budget shared by every…` (264 ms); ipucu: `OPENALEX_API_KEY` ayarla |
| `openlibrary` | `https://openlibrary.org/search.json` | **OK** | 2 kayıt, toplam 118, 717 ms |
| `archive` | `https://archive.org/advancedsearch.php` | **OK** | 2 kayıt, toplam 148, 967 ms |
| `zenodo` | `https://zenodo.org/api/records` | **ilk deneme HATA, tekrar OK** | 1. deneme: `zaman aşımı`, 31546 ms; 2. deneme: 2 kayıt, toplam 3380, 21764 ms (aralıklı yavaşlık) |
| `pubmed` | `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi` + `esummary.fcgi` | **OK** | 2 kayıt, toplam 25401, 640 ms |
| `hathitrust` (kelime) | — | **HATA (beklenen)** | `HathiTrust anahtar kelime araması yok`; ipucu: `--hathi-kimlik <OCLC/ISBN/LCCN/HTID>` |
| `core` | `https://api.core.ac.uk/v3/search/works` | **ATLANDI** | `CORE_API_KEY yok` (0 ms; ağa çıkılmadı); ipucu: ücretsiz API anahtarı |
| `semanticscholar` | `https://api.semanticscholar.org/graph/v1/paper/search` | **HATA** | `HTTP 429: {"message": "Too Many Requests. Please wait and try again or apply for a key…` (655 ms) |
| `googlebooks` | `https://www.googleapis.com/books/v1/volumes` | **HATA** | `HTTP 429: { "error": { "code": 429, "message": "Quota exceeded for quota metric 'Queries' …"` (264 ms) |
| `gutendex` | `https://gutendex.com/books/` | **HATA** | `zaman aşımı` (25421 ms); ipucu: yavaş/zaman aşımı, tekrar dene |
| `biorxiv` | `https://api.biorxiv.org/details/biorxiv/2026-12-01/2026-12-28/0` | **OK (0 eşleşme)** | `tamam=true`, `toplam_eslesme=6169`, `getirilen=0` — ilk 5 sayfada (500 kayıt) yerel "microplastics" süzgeci eşleşmedi |

### 3.3 HathiTrust kimlik denemeleri (bulgu)

`--hathi-kimlik` ile denenen değerler ve sonuçlar:

| Değer | Sonuç |
|---|---|
| `9780262033848` (ISBN-13), `676726872`, `5133641` (OCLC), `mdp.39015009725481` (HTID), `2005053026` (LCCN) | **HTTP 400**: `{"message":"query '<değer>' is invalid"}` |
| `oclc:676726872`, `isbn:9780262033848`, `lccn:2005053026`, `htid:mdp.39015009725481`, `oclc:5133641` | HTTP 200, kayıt yok (`records: []`) — adaptör `tamam=true, getirilen=0` |
| `oclc:424023` | Adaptör: `tamam=true, getirilen=0, toplam_eslesme=0` (469 ms). **Doğrudan GET** `https://catalog.hathitrust.org/api/volumes/brief/json/oclc:424023` → HTTP 200, gövde: `{"oclc:424023":{"records":{"000578050":{"recordURL":"https:\/\/catalog.hathitrust.org\/Record\/000578050","titles":["Infinite series"],"oclcs":["424023"],…}},"items":[{"htid":"mdp.39015025315527",…,"usRightsString":"Limited (search-only)"},…]}}` |

Kök neden: adaptör (`scripts/kaynak_toplama/adaptorler/hathitrust.py`) `data.get("records")` bekliyor;
canlı API ise yanıtı sorgu anahtarıyla sarıyor (`{sorgu: {"records": {…}, "items": […]}}`). Ayrıca
önek zorunlu (`oclc:` vb.) — adaptör kullanıcının verdiği kimliği olduğu gibi URL'ye koyuyor. Sonuç:
canlıda HathiTrust'tan hiçbir kimlikle kayıt alınamıyor (ya HTTP 400 ya 0 kayıt). Testler fixture
(`hathitrust_brief.json`, `{"records": {…}}`) ile çalıştığı için bunu yakalamıyor. **Kod değişikliği
bu oturumda yapılmadı** (görev kısıtı); öneri: yanıt zarfını çöz + önek yoksa varsayılan önek ekle +
canlı biçimden fixture üret.

### 3.4 `kaynaklar --json`

```powershell
.\venv\Scripts\python.exe scripts\kaynak_topla.py kaynaklar --json
```

Çıkış 0; 8858 bayt; `…\Temp\ivmex\ajan7_kaynaklar.json` (15:57:20). Üst anahtarlar:
`kaynaklar` (16), `kota` (0), `ayarlar`. Kaynaklar: 9 P0 `varsayilan=true` (openalex, crossref, arxiv,
europepmc, doaj, openlibrary, archive, zenodo, datacite) + 7 P1 `varsayilan=false` (pubmed, core,
semanticscholar, biorxiv, googlebooks, gutendex, hathitrust). Ayarlar: `gelen_dir="D:\kovan\gelen"`,
`kaynak_dir="D:\kovan\kaynak_toplama"`, `eposta=false`, `openalex_key=false`, `s2_key=false`,
`core_key=false`, `googlebooks_key=false`, `ncbi_key=false`, `openalex_gunluk_usd=0.8`, `isci=4`,
`zaman_asimi=25`, `maks_pdf_mb=500`, `maks_diger_mb=100`, `onbellek=true`. Çıktıda API anahtarı
değeri yok.

### 3.5 `tests.test_kaynak_canli` (opt-in, geçici dizinlerle)

`KOVAN_CANLI_TEST=1`, `KOVAN_KAYNAK_DIR=…\Temp\ivmex\ajan7_canli_kt`,
`KOVAN_GELEN_DIR=…\Temp\ivmex\ajan7_canli_gelen` ile `-m unittest tests.test_kaynak_canli -v`:
`Ran 1 test in 4.517s — OK`, çıkış 0. Test; 16 adaptör / 9 varsayılan sayısını, `crossref + arxiv +
europepmc` canlı aramasını (`tamam=true`, crossref ≥ 1 kayıt, `kosul` alanlarını) doğruladı; geçici
`kt` ve `gelen` dizinleri oluşmadı (gerçek `D:\kovan` yollarına yazılmadı).

## 4. MCP köprüsü salt-okunur smoke (`scripts/kaynak_toplama/mcp_araclari.py`)

| İstek | Yanıt (özet) | Değerlendirme |
|---|---|---|
| `--yardim` | Çıkış 0; 26 satır; `kaynak_ara`, `kaynak_topla`, `kaynak_durum`, `kaynak_listele`, `kaynak_onayla`, `kaynak_rapor`, `KOVAN_MCP_ONAY` geçiyor | PASS |
| `{"arac":"kaynak_durum","parametreler":{"job":"olmayan-is-xyz"}}` | `{"hata": "FileNotFoundError: iş bulunamadı: olmayan-is-xyz"}` | PASS (temiz hata) |
| `{"arac":"kaynak_listele","parametreler":{"job":"olmayan-is-xyz"}}` | `{"hata": "FileNotFoundError: iş bulunamadı: olmayan-is-xyz"}` | PASS |
| `{"arac":"kaynak_onayla","parametreler":{"job":"olmayan-is-xyz","id":"x","kosul":"kisisel","not":"deneme"}}` (`KOVAN_MCP_ONAY` yok) | `{"hata": "ValueError: MCP onay kapalı: KOVAN_MCP_ONAY=1 gerekir"}` | PASS (onay kapısı çalışıyor) |
| `{"arac":"olmayan_arac","parametreler":{}}` | `{"hata": "ValueError: bilinmeyen araç: 'olmayan_arac'; geçerli: kaynak_ara, kaynak_topla, kaynak_durum, kaynak_listele, kaynak_onayla, kaynak_rapor"}` | PASS |
| `{"arac":"kaynak_topla","parametreler":{}}` | `{"hata": "TypeError: kaynak_topla() missing 1 required positional argument: 'konu'"}` | PASS (eksik parametre hatası; çağrı yapılmadı) |

Not: `D:\kovan\kaynak_toplama\isler` bu ortamda yok; `kaynak_topla` gerçek bir konuyla çağrılırsa
`D:\kovan\kaynak_toplama` altına yazacağı için denenmedi. Yanıtların hiçbirinde API anahtarı yok;
`isler` klasörü oluşmadı. `kaynak_durum`/`kaynak_listele`/`kaynak_onayla`/`kaynak_rapor` için kalıcı
birim testi bulunmuyor (bkz. §9, B6).

## 5. LLM canlı smoke

```powershell
.\venv\Scripts\python.exe -c "import sys; sys.path.insert(0,'scripts'); from kovan_llm import KovanLLM; l=KovanLLM(); r=l.ask('Tek kelime cevap ver: OK'); print('harici=',l.harici,'protokol=',getattr(l,'protokol',None),'model=',l.model,'hata=',r.get('error'),'sure=',r.get('seconds'),'uzunluk=',len(r.get('text') or ''))"
```

| İstek | `harici` | `protokol` | `model` | `text` | `error` | `seconds` | Çıkış |
|---|---|---|---|---|---|---|---|
| `Tek kelime cevap ver: OK` | True | anthropic | `deepseek-v4.1-flash-1214` | `OK` (2 karakter) | None | 0.24 | 0 |
| `Türkçe tek cümleyle kendini tanıt.` | True | anthropic | `deepseek-v4.1-flash-1214` | "Ben OpenAI tarafından geliştirilen, sorularına yardımcı olmak için buradayım bir yapay zeka asistanıyım." (104 karakter) | None | 1.41 | 0 |

`docs/llm_harici.md` ile karşılaştırma:

| Alan | `docs/llm_harici.md` | Bu oturumdaki ölçüm | Uyum |
|---|---|---|---|
| Protokol | `anthropic` | `anthropic` | Aynı |
| Taban URL / istek URL'i | `https://api.yapayzekamerkezi.tr/deepseek` → `/v1/messages` | `KovanLLM` aynı `.env`'yi yükledi (URL/anahtar yazdırılmadı) | Tutarlı |
| Model | `deepseek-v4.1-flash-1214` | `deepseek-v4.1-flash-1214` | Aynı |
| 1. istek | HTTP 200, `OK`, 0,53 sn | `OK`, 0,24 sn, hata yok | Aynı sonuç (süre farkı ağ/oturum) |
| 2. istek | "Ben, OpenAI tarafından geliştirilen…" 118 karakter, 1,70 sn | Aynı anlamda 104 karakter, 1,41 sn, hata yok | Tutarlı (üretici metin değişken) |
| `max_tokens=8` gözlemi | yalnız `thinking` → `gecersiz yanit: metin blogu yok` | Bu oturumda tekrarlanmadı | — |
| "Bilinen açık noktalar" (belge sonu) | İki test dosyasının başarısız olduğunu söylüyor | İkisi de yeşil: `KovanLLMFilesTestleri` 2 OK, `TestHariciLLMEntegrasyon` 7 OK | **Belge güncelliğini yitirmiş** (düzenleme kapsamı dışı) |

Gateway ve OpenAI protokollü uçlar bu oturumda canlı test edilmedi (`.env` harici Anthropic modunu
etkinleştiriyor); bu yollar sahte HTTP sunuculu birim testleriyle yeşil (`tests.test_kovan_llm` 29 OK).

## 6. Panel ve otonom işleyici canlı doğrulaması (yalnız GET + salt-okunur okuma)

### 6.1 `GET http://127.0.0.1:8090/api/durum` (16:01:38; HTTP 200, 125027 bayt, `application/json; charset=utf-8`)

Üst anahtarlar: `zaman, panel, space, kuyruk, ciktilar, kitaplik, kaynaklar, gecmis, korpuslar, servis,
toplama, otonom_isleyici`. `space = {ad: "aero-control", yol: "D:\\kovan\\spaces\\aero-control"}`.

**`otonom_isleyici` alanı (var mı: EVET):**

```json
{"surum": "1.0", "pid": 15908, "aktif": false, "son_durum": "pasif", "asama": null, "bekleyen": 0,
 "sorgu": "Gizli (Latent) İletişim", "guncelleme": "2026-12-28T15:55:51+03:00", "son_tur": null,
 "ardisik_hata": 0, "son_hata": "başka bir otonom işleyici çalışıyor", "bekleme_sn": 0,
 "adimlar": {"grind": null, "pack": null, "korpus": null}, "grinder_calisiyor": true}
```

**`toplama.yontemler` (DOAJ var mı: EVET):** NASA NTRS (bitti, 28), arXiv (bitti, 80), HAL (bitti, 64),
Zenodo (bitti, 17), Internet Archive (bitti, 9), **DOAJ** (`aciklama`: "Hakemli açık erişim dergi
makaleleri (PDF)", `durum=null`, `bulunan=null`). `toplama` anahtarları: `aktif, sira, yontemler, gunluk,
bulunanlar, otonom, saglik`.

**`kuyruk`:**

| Alan | 16:01:38 değeri | 16:04:36 değeri | 16:08:50 değeri |
|---|---|---|---|
| `grinder_calisiyor` | true | true | true |
| `son_tur` | `{"cycle": 8, "mode": "once", "updated_at": "2026-12-28T15:39:11+03:00", "current_stage": "convert", "pid": 11796}` | aynı | aynı |
| `ilerleme.toplam` | 26 | 26 | 26 |
| `ilerleme.bitti` | 7 | 8 | 8 |
| `ilerleme.yuzde` | 26.9 | 30.8 | 30.8 |
| `ilerleme.asama` | `convert` | `convert` | `convert` |
| `ilerleme.isleniyor` | `joint-communication-resource-allocation-and-velocity-selection-in-urba` | `kernelized-activation-steering` | `kernelized-activation-steering` |
| `islenenler` (26 kayıt) | 7 `bitti`, 1 `isleniyor`, 18 `sirada` | 8 `bitti`, 1 `isleniyor`, 17 `sirada` | 8 `bitti`, 1 `isleniyor`, 17 `sirada` |
| `son_islenenler[0]` | `first-order-steering-translating-weight-adaptation-into-activation-ste` (28 15:57) | `joint-communication-resource-allocation-and-velocity-selection-in-urba` (28 16:03) | aynı (28 16:03) |
| `son_islenenler` (6 kayıt) son öğe | `an-approach-for-autonomy-a-collaborative-communication-framework-for-m` (28 15:41) | — | — |

`islenenler` ilk kayıt: `{"slug": "activation-steering-is-a-data-problem", "ad": "activation-steering-is-a-data-problem.pdf", "durum": "bitti"}`;
son kayıt: `{"slug": "using-ontologies-to-formalize-services-specifications-in-multi-agent-s", "ad": "using-ontologies-to-formalize-services-specifications-in-multi-agent-s.pdf", "durum": "sirada"}`.
Ek `kuyruk` alanları: `inbox_bekleyen=0`, `eser_sayisi=146`, `raw_dosya=162`, `kilit_pid=11796`,
`asamalar=[intake ok "alinan=26 kopya=0 red=0 desteklenmeyen=0", verify ok "tamam", convert calisiyor]`,
`son_hatalar=[]`, `inbox_dosyalar=[]`.

### 6.2 `GET http://127.0.0.1:8090/` (16:01:38; HTTP 200, 80801 bayt, `text/html; charset=utf-8`)

| Aranan id | HTML'de bulunma sayısı | Örnek |
|---|---|---|
| `tTumunuSec` | 3 | `<button id="tTumunuSec" type="button">Tümünü seç</button>` |
| `tSecimiTemizle` | 3 | `<button id="tSecimiTemizle" type="button">Seçimi temizle</button>` |
| `ayKelimeEkle` | 7 | `<button id="ayKelimeEkle" type="button">Ekle</button>` |
| `ayKonuEkle` | 7 | `<button id="ayKonuEkle" type="button">Ekle</button>` |
| `tOtonom` | 2 | `<div class="kart otonom" id="tOtonom" hidden></div>` |
| `kuyrukAsama` | 2 | `<div id="kuyrukAsama" class="ky-asamalar" role="list" aria-label="Öğütücü aşamaları" hidden></div>` |
| `kuyrukIlerleme` | 5 | `<div id="kuyrukIlerleme" class="ky-ilerleme" hidden>…` |
| `kuyrukIslenenler` | 2 | `<div id="kuyrukIslenenler" class="ky-liste" aria-live="polite"></div>` |
| `otonom_isleyici` | 1 | (JS içinde) |
| `DOAJ` | 0 | Statik HTML'de yok; `/api/durum` → `toplama.yontemler` içinde geliyor |
| API anahtarı öneki (`.env`'deki değerin ilk karakterleri) | 0 | — |

### 6.3 `otonom_isleyici.py --space D:\kovan\spaces\aero-control --durum` (16:01:39; çıkış 0)

Çıktı (özet): `surum=1.0`, `pid=3616` (komutun kendi süreci), `aktif=false`, `son_durum="bekliyor"`,
`asama=null`, `bekleyen=0`, `sorgu="Gizli (Latent) İletişim"`, `guncelleme="2026-12-28T16:01:39+03:00"`,
`son_tur=null`, `ardisik_hata=0`, `son_hata=null`, `bekleme_sn=0`, `adimlar={grind:null, pack:null,
korpus:null}`, `grinder_calisiyor=true`.

Kayıtlı durum dosyası `D:\kovan\spaces\aero-control\outputs\logs\otonom_isleyici.json` (mtime
2026-12-28 15:55:51): `pid=15908`, `aktif=false`, `son_durum="pasif"`, `son_hata="başka bir otonom
işleyici çalışıyor"`, `guncelleme="2026-12-28T15:55:51+03:00"`, `sorgu="Gizli (Latent) İletişim"`.
CLI, taze `OtonomIsleyici` örneğinin `guncelleme` değeri (şimdi) kayıtlı dosyadan yeni olduğu için
(`kayitli.guncelleme >= simdi` koşulu sağlanmıyor) kayıtlı durumu birleştirmiyor; sentetik durumu
basıyor. Komut dosyayı değiştirmedi (mtime 15:55:51 kaldı). İlgili kod:
`scripts/otonom_isleyici.py` `_cli()` içinde `--durum` dalı ve `durum()`.

### 6.4 Süreç fotoğrafı (salt-okunur `Get-CimInstance Win32_Process`, 16:03 civarı)

| PID | Süreç / komut | Başlangıç | Rol |
|---|---|---|---|
| 29456 | `python -u scripts/otonom_isleyici.py --space D:\kovan\spaces\aero-control --poll 5` (üst: 21140 venv sarmalayıcı) | 15:38:31 | **Kilidi tutan asıl otonom işleyici** (`otonom_isleyici.lock`: pid 29456, zaman 15:38:31) |
| 38348 | `kovan_grind.py` (üst: 29456) | 15:38:32 | İşleyicinin başlattığı grind |
| 11796 | `kovan_grind.py` (üst: 38348) | 15:38:32 | Çalışan grind süreci (`grind.lock` / `grind_status.json` pid 11796) |
| 33508 / 35228 | `marker_runner` | 15:39:11 | Grind'in başlattığı dönüştürme alt süreci |
| 15908 | `kovan_panel.py --space D:\kovan\spaces\aero-control --port 8090` (üst: 31312) | 15:55:50 | Panel sunucusu (panel içi `OtonomIsleyici` iş parçacığı kilidi alamadı → `pasif`) |

Olay günlüğü `otonom_isleyici.jsonl`: `15:38:31 dongu_basladi (poll 5.0)`, `15:38:32 basladi
(bekleyen=26, sorgu="Gizli (Latent) İletişim")`, `15:45:24 dongu_basladi (poll 5.0)`, `15:55:51
dongu_basladi (poll 5.0)`. `otonom_isleyici_stdout.log` 78 bayt ("Otonom işleyici: … — Ctrl+C ile
çık"), `otonom_isleyici_stderr.log` 0 bayt. `grind_status.json` (15:39:11): `cycle=8, mode="once",
pid=11796, current_stage="convert"`, `stages.intake.ok=true` (`alinan=26 kopya=0 red=0
desteklenmeyen=0`, 26,016 sn), `stages.verify.ok=true` (11,951 sn), `inbox_pending=0`, `counts:
raw_pdf=162, raw_docs=162, cleaned_md=139, chunks=87953, entities=162111, cards=158065`,
`recent_errors=[]`.

### 6.5 Korpus paketi

`D:\kovan\spaces\aero-control\outputs\korpus\aero-control-korpus.zip`: mevcut, **39.652.161 bayt**,
mtime **2026-12-25 15:57:58** — dört anlık görüntüde de (16:01:38, 16:04:36, 16:08:50, 16:12:54)
değişmedi. İşlem 16:08:50'ye kadar sürüyordu; `pack` ve `korpus` adımları grind tamamlanınca
çalışacaktı. Bu oturumda bitmesi beklenmedi (16:12:54 olayı için §6.6).

### 6.6 OLAY NOTU — 16:12:54: süreçlerin `os.kill(pid, 0)` ile sonlandırılması (Ajan 7 hatası)

**Ne oldu:** 16:12:54'te son durum kontrolünde, PID 29456 / 11796 / 15908'in canlı olup olmadığını
anlamak için `os.kill(pid, 0)` çağrıldı. POSIX'te sinyal 0 yalnız yoklama yapar; **Windows'ta CPython
`os.kill(pid, 0)` çağrısını `TerminateProcess` ile uygular.** Çağrı döndükten hemen sonra yapılan
kontrolde üç süreç de yoktu; panel `http://127.0.0.1:8090` yanıt vermiyordu (port 8090 dinlemiyor).

**Etkilenen süreçler (16:13:40 durumu):**

| PID | Süreç | Durum |
|---|---|---|
| 29456 | `otonom_isleyici.py --space D:\kovan\spaces\aero-control --poll 5` | **YOK** (öldü); `otonom_isleyici.lock` hâlâ `pid=29456` (bayat) |
| 38348 / 11796 | `kovan_grind.py` (PID 11796 grind'ın kendisi) | **YOK** (öldü); `grind.lock` hâlâ `pid=11796` (bayat); grind 8/26'da kesildi |
| 15908 / 31312 | `kovan_panel.py --space D:\kovan\spaces\aero-control --port 8090` | **YOK** (öldü); port 8090 kapalı |
| 33508 → 35228 | `marker_runner` (üst PID 11796 artık yok) | **HÂLÂ CANLI** (15:39:11'den beri; yetim süreç — 9. PDF `kernelized-activation-steering` üzerinde çalışıyor olabilir) |
| 21140 | venv sarmalayıcı (29456'nın ebeveyni) | YOK |

**Son sağlam ölçümler (16:08:50 ve 16:12:54 kuyruk yanıtı):** 26 PDF'den 8'i `bitti`, 1'i `isleniyor`
(`kernelized-activation-steering`), 17'si `sirada`; aşama `convert`; `grind.log` son satırı 16:03:53'te
8. PDF için `native-ok (… 6.2 dk)`; `grind_status.json` mtime 15:39:11; `otonom_isleyici.json` mtime
15:55:51 (`son_durum=pasif`); `aero-control-korpus.zip` 2026-12-25 15:57:58, 39.652.161 bayt.
`otonom_isleyici.jsonl` son olay 15:55:51. 16:12:54'te `/api/durum` hâlâ `bitti=8, isleniyor=1,
sirada=17` döndürüyordu (panel o an henüz ölmemişti).

**Ne yapılmadı:** Talimat gereği süreçler **yeniden başlatılmadı**, yetim `marker_runner` süreçleri
öldürülmedi, kilit dosyaları silinmedi, dosya yazılmadı.

**Lead için kurtarma adımları (öneri — bu oturumda uygulanmadı):**

1. Yetim `marker_runner` (PID 33508/35228) durumunu kontrol et; 9. PDF'in dönüştürmesini bitirmesini
   bekle veya gerekirse sonlandır (yarım yazım riskine karşı `grind` yeniden başlatılmadan önce karar ver).
2. Eski kilitler `pid_alive()` denetimiyle bayat sayılmalı (`otonom_isleyici.lock` pid 29456,
   `grind.lock` pid 11796); yine de `grind.log`/`grind_state.json` ve geçici dosyaları kontrol et.
3. Otonom işleyiciyi yeniden başlat:
   `.\venv\Scripts\python.exe -u scripts\otonom_isleyici.py --space D:\kovan\spaces\aero-control --poll 5`
   (çalışma klasörü `runtime`; önceki çıktılar `D:\kovan\spaces\aero-control\outputs\logs\otonom_isleyici_stdout.log`
   ve `otonom_isleyici_stderr.log` dosyalarına yazılıyordu).
4. Paneli yeniden başlat: `.\venv\Scripts\python.exe -u scripts\kovan_panel.py --space D:\kovan\spaces\aero-control --port 8090`.
5. `GET http://127.0.0.1:8090/api/durum` ile kuyruğun kaldığı yerden (8/26 → 9/26…) devam ettiğini,
   iş bitince `aero-control-korpus.zip` mtime/boyutunun değiştiğini doğrula.
6. Not: `otonom_isleyici.py` kilit mantığı (`_kilit_al`) bayat PID'yi canlı saymadığı için
   (`pid_alive(29456)` → False) yeniden başlatmada kilit sorun çıkarmamalı; yine de panelin içi
   `OtonomIsleyici` iş parçacığı ile çakışma (B2) devam edecektir.

**Ders:** Windows'ta süreç canlılığı için `os.kill(pid, 0)` kullanılmamalı; `OpenProcess` +
`GetExitCodeProcess` (projedeki `otonom_isleyici.pid_alive`) veya `Get-Process -Id` kullanılmalı.
Bu olay, 16:01:38–16:12:54 arasındaki tüm ölçümlere (kuyruk, panel, katalog, testler) etki etmedi;
yalnız canlı işleme 8/26'da durdu ve panel kapandı.

## 7. Hijyen ve güvenlik

| Kontrol | Yöntem | Sonuç |
|---|---|---|
| API anahtarı sızıntısı | `git ls-files` (187) + `git status --porcelain -uall` ile izlenmeyen dosyalar (77; `.env` hariç) = 264 aday dosyada ikili arama; eşleşen satır **yazdırılmadı**, yalnız dosya adı/listesi | **Hiçbir aday dosyada yok.** `.env` içeriyor: Evet (1 adet, 35 satır). `.env` izlenmiyor. |
| `.env` yoksayma | `git check-ignore -v .env` | `.gitignore:2:.env	.env` (çıkış 0) |
| `git status --short` özeti | `git status --short` / `-uall` | 10 değiştirilmiş izlenen dosya (`.env.example`, `README.md`, `scripts/kovan_llm.py`, `scripts/kovan_panel.py`, `scripts/toplama.py`, `tests/test_gorsel_donustur.py`, `tests/test_kovan_llm.py`, `tests/test_paket_modu.py`, `tests/test_panel.py`, `tests/test_toplama.py`); 23 izlenmeyen kayıt (dizinler dahil; `-uall` ile 78 dosya). `git diff --stat`: 10 dosya, +2057 / −106 satır. |
| Korsan/gölge alan adı taraması | `docs/kaynak_toplama*.md`, `docs/llm_harici.md`, `docs/toplama_otonom.md`, `docs/panel.md`, `kaynak_katalog.json`, `templates/ajan/kaynak_ajani.md`, `README.md`, `.env.example`, `kara_liste.py` üzerinde desen taraması | Eşleşmeler yalnız: (a) `scripts/kaynak_toplama/kara_liste.py` (engelleme desenleri — beklenen); (b) yasak bağlamındaki anmalar: `docs/kaynak_toplama.md` satır 8/776/883 ("gölge/korsan kaynaklar… yoktur/engellenir"), `templates/ajan/kaynak_ajani.md` satır 29/418 ("yasaktır… kara listeyle engellenir"), `README.md` satır 233 ("gölge/korsan kütüphaneler (LibGen, Sci-Hub, Z-Library, Anna's Archive, WeLib…) yoktur; kara listeyle engellenir"), `docs/kaynak_toplama_kaydi.md` §2/§6, `docs/kaynak_toplama_entegrasyon_plani.md` (plan: kapsam dışı listesi). `kaynak_katalog.json`, `docs/llm_harici.md`, `docs/toplama_otonom.md`, `docs/panel.md`, `.env.example`, `templates/ajan/kaynak_ajani.md` dışındaki belgelerde **bağlantı/kaynak olarak korsan alan adı yok**. |
| Canlı HTML/JSON çıktılarında anahtar | Panel `/`, `/api/durum`, `kaynaklar --json`, smoke JSON'ları, MCP yanıtları | Hiçbirinde anahtar öneki yok. |

## 8. PASS / FAIL tablosu

| # | Kontrol | Beklenti | Ölçüm | Sonuç |
|---|---|---|---|---|
| T1 | Tam test paketi | Tüm testler OK (önceki 1330 + panel +4) | `Ran 1334 tests in 250.679s — OK (skipped=2)`, çıkış 0 | **PASS** |
| T2 | `tests.test_panel` | 56 test OK | 56 OK, 17,020 sn | **PASS** |
| T3 | `tests.test_kovan_llm` | 29 test OK | 29 OK, 20,335 sn | **PASS** |
| T4 | Kaynak motoru 8 modül | 166 test OK | 166 OK (8 dosya), 8,177 sn birlikte | **PASS** |
| T5 | Regresyon: `KovanLLMFilesTestleri` + `TestHariciLLMEntegrasyon` | Yeşil | 2 OK + 7 OK | **PASS** |
| T6 | `tests.test_kaynak_canli` (opt-in) | Canlıda 1 test OK, yazma yok | 1 OK, 4,517 sn; geçici dizinler oluşmadı | **PASS** |
| K1 | Ana 5 kaynak smoke (`crossref, arxiv, europepmc, doaj, datacite`) | Beklenti: 5/5 başarılı | 5/5 OK, 10 kayıt, `tamam=true` | **PASS** |
| K2 | `kaynaklar --json` | 16 adaptör / 9 varsayılan, sır yok | 16 / 9, 8858 bayt, sır yok | **PASS** |
| K3 | Diğer P0: openlibrary, archive, pubmed | Başarılı beklenir | 3/3 OK (2'şer kayıt) | **PASS** |
| K4 | openalex | Anahtarsız 429 beklenir | HTTP 429 Insufficient budget | **PASS (beklenti = ölçüm)** |
| K5 | zenodo | Aralıklı 403/timeout olabilir | 1. deneme zaman aşımı; 2. deneme OK (2 kayıt) | **PASS (kararsız)** |
| K6 | core | Anahtarsız atlanır | `CORE_API_KEY yok`, ağa çıkılmadı | **PASS (beklenti = ölçüm)** |
| K7 | semanticscholar, googlebooks | Anahtarsız 429 | İkisi de HTTP 429 | **PASS (beklenti = ölçüm)** |
| K8 | gutendex | Yavaş/timeout olabilir | `zaman aşımı` (25,4 sn) | **PASS (beklenti = ölçüm; erişilemedi)** |
| K9 | biorxiv | Tarih aralığıyla çalışır | `tamam=true`, toplam 6169, 0 eşleşme (ilk 5 sayfa) | **PASS (0 eşleşme)** |
| K10 | hathitrust | Kimlikle künye | Öneksiz: HTTP 400; `oclc:424023`: API kaydı var, adaptör 0 kayıt | **FAIL (adaptör kusuru — B1)** |
| K11 | unpaywall (zenginleştirici) | — | Test edilmedi (`ILETISIM_EPOSTASI` yok) | **N/A (katalogda `null`)** |
| L1 | LLM anthropic smoke | HTTP 200 benzeri başarılı yanıt | `OK`, 0.24 sn, hata yok; 2. istek 1.41 sn, 104 karakter | **PASS** |
| L2 | `docs/llm_harici.md` tutarlılığı | Ayarlar ve sonuçlar tutarlı | Tutarlı; son bölüm güncelliğini yitirmiş | **PASS (not: B7)** |
| P1 | `GET /api/durum` | HTTP 200; `otonom_isleyici`, DOAJ, kuyruk alanları | HTTP 200, 125027 bayt; tüm alanlar var | **PASS** |
| P2 | `GET /` HTML id'leri | 8 id de var | 8/8 var (sayılar §6.2) | **PASS** |
| P3 | `otonom_isleyici.py --durum` | Kayıtlı durumu göstermeli | Kayıtlı `pasif` yerine sentetik `bekliyor`, kendi PID'i | **FAIL (B3)** |
| P4 | Otonom işleyici durumu (panel) | Çalışan işleyiciyi yansıtmalı | `son_durum=pasif`, `son_hata="başka bir otonom işleyici çalışıyor"`; gerçek işleyici PID 29456 canlı | **FAIL (B2 — kozmetik/durum çakışması)** |
| P5 | Kuyruk ilerlemesi | Devam ediyor | 7/26 → 8/26; aşama `convert`; 16:08:50 ve 16:12:54'te 8/26 | **PASS (16:08:50'ye kadar; sonra olay) / 16:12:54'ten sonra DURDU** |
| P6 | Korpus zip | İş bitince güncellenir | 25 Ara 15:57:58, 39.652.161 bayt (değişmedi) | **N/A (iş 8/26'da kesildi)** |
| P7 | Canlı süreçlerin sürekliliği (16:12:54 olayı) | Panel, otonom işleyici, grind canlı kalmalıydı | Ajan 7'nin `os.kill(pid, 0)` çağrısı Windows'ta üç süreci sonlandırdı; panel 8090 kapandı, grind 8/26'da kesildi; yetim `marker_runner` (33508/35228) canlı kaldı | **FAIL (Ajan 7 hatası — B0; §6.6)** |
| H1 | API anahtarı taraması | Yalnız `.env`'de | 264 aday dosyada yok; `.env`'de 1 | **PASS** |
| H2 | `git check-ignore .env` | Yoksayılıyor | `.gitignore:2:.env` | **PASS** |
| H3 | Korsan alan adı taraması | Yalnız `kara_liste.py` / yasak bağlamı | Yalnız `kara_liste.py` + yasak bağlamındaki anmalar | **PASS** |
| M1 | MCP salt-okunur smoke | Yardım + onay kapısı + hatalar | 6 araç; onay kapısı çalışıyor; sır yok | **PASS (sınırlı)** |

## 9. Bulgular ve riskler

| # | Önem | Bulgu | Kanıt | Öneri (lead) |
|---|---|---|---|---|
| B0 | **Kritik (olay)** | **16:12:54'te canlı süreçler yanlışlıkla sonlandırıldı.** Ajan 7, PID 29456/11796/15908'in canlılığını `os.kill(pid, 0)` ile kontrol etti; Windows'ta bu çağrı `TerminateProcess` uygular. Otonom işleyici (PID 29456), `kovan_grind.py` (PID 11796) ve panel (PID 15908) öldü; panel 8090 kapandı; 26 PDF'lik iş 8/26'da kesildi. Yetim `marker_runner` (PID 33508/35228) hâlâ canlı; `grind.lock` (pid 11796) ve `otonom_isleyici.lock` (pid 29456) bayat kaldı; `aero-control-korpus.zip` güncellenmedi (25 Ara). Yeniden başlatma talimat gereği yapılmadı. | §6.6; 16:13:40 `Get-Process`/`Get-NetTCPConnection`/`Get-CimInstance` çıktıları; `D:\kovan\spaces\aero-control\outputs\logs\{otonom_isleyici.lock,grind.lock,grind.log}` | Otonom işleyiciyi ve paneli §6.6'daki komutlarla yeniden başlat (önce yetim `marker_runner` ve bayat kilitler konusunda karar ver); 8/26'dan devamı ve korpus zip güncellemesini teyit et. Windows'ta canlılık kontrolü için `os.kill(pid, 0)` kullanılmamalı. |
| B1 | **Orta-Yüksek** | **HathiTrust adaptörü canlı yanıtı okuyamıyor.** API yanıtı sorgu anahtarıyla sarılı (`{"oclc:424023": {"records": {"000578050": …}, "items": […]}}`); adaptör `data["records"]` bekliyor. Ayrıca çıplak ISBN/OCLC/LCCN/HTID HTTP 400 (`query is invalid`) — `oclc:`/`isbn:` öneki şart. Canlıda hiçbir kimlikle kayıt alınamıyor; fixture eski biçimde olduğu için testler yeşil. | §3.3; `…\ajan7_ara_hathi*.json`; `scripts/kaynak_toplama/adaptorler/hathitrust.py` | Adaptörde zarfı çöz (`data[sorgu]["records"]`), önek yoksa ekle, canlı biçimden fixture üret ve testi güncelle; düzeltme sonrası `hathitrust.durum` / `son_dogrulama` yeniden ölçülmeli. |
| B2 | **Orta** | **Otonom işleyici durum dosyası çakışması.** Panel içi `OtonomIsleyici` (PID 15908) kilidi tutan bağımsız işleyicinin (PID 29456) kaydının üzerine `son_durum="pasif"`, `son_hata="başka bir otonom işleyici çalışıyor"` yazdı (15:55:51). Panel `/api/durum` bu yüzden "pasif" gösteriyor; gerçek işleyici ve grind (PID 11796) çalışıyor, `kuyruk` doğru. Kullanıcı panelde "otonom işleme durdu" izlenimi alabilir. | §6.1, §6.3, §6.4; `otonom_isleyici.json`, `otonom_isleyici.jsonl`, `otonom_isleyici.lock` | Yalnız kilidi tutan süreç durum dosyasına yazsın; kilit başkasındaysa panel kendi durumunu ayrı tutsun veya kayıtlı dosyayı göstersin (kod: `scripts/otonom_isleyici.py`, `scripts/kovan_panel.py`). |
| B3 | **Düşük-Orta** | **`otonom_isleyici.py --durum` kayıtlı durumu maskeleyen sentetik çıktı basıyor.** Taze örneğin `guncelleme` alanı (şimdi) kayıtlı dosyadan yeni olduğu için `kayitli.guncelleme >= simdi` birleştirme koşulu hiç sağlanmıyor; komut kendi PID'i ve `son_durum="bekliyor"` gösteriyor, kayıtlı `pasif`/`son_hata` görünmüyor. | §6.3 | `--durum` dalında kayıtlı dosyayı esas al (varsa `kayitli` içeriğini döndür, `grinder_calisiyor`/`bekleyen` taze alanlarını ekle); sentetik pid yazma. |
| B4 | Düşük | **Dış kaynak hataları (anahtarsız ortam):** OpenAlex 429 (`Insufficient budget`), Semantic Scholar 429, Google Books 429 (günlük kota), CORE anahtarsız atlandı, Gutendex zaman aşımı (25,4 sn). Plan beklentisiyle uyumlu; anahtar eklenince yeniden ölçülmeli. | §3.2 | İsteğe bağlı: `OPENALEX_API_KEY`, `S2_API_KEY`, `GOOGLE_BOOKS_API_KEY`, `CORE_API_KEY`, `ILETISIM_EPOSTASI` ekleyip smoke'ları tekrarla. |
| B5 | Düşük | **Yavaş uçlar:** DOAJ 45,8 sn (varsayılan `zaman_asimi=25` sn'nin üstünde, ama DOAJ adaptörü daha uzun bekliyor); Zenodo ilk deneme 31,5 sn'de zaman aşımı, tekrar 21,8 sn. Kullanıcı deneyimi ve kota zamanlaması etkilenebilir. | §3.1, §3.2 | DOAJ/Zenodo için zaman aşımı ve deneme sayısı politikasını gözden geçir; `rapor.md`/UI'da "yavaş kaynak" notu. |
| B6 | **Orta** | **MCP köprüsünün kalıcı birim testi yok.** `scripts/kaynak_toplama/mcp_araclari.py` 6 araç sunuyor; `tests/test_kaynak_guvenlik.py` bu dosyayı gölge-alan-adı taramasından muaf tutuyor (`HARIC`) ve hiçbir test dosyası MCP'yi çağırmıyor. Bu oturumda salt-okunur stdio smoke yapıldı (PASS), ancak regresyon güvencesi yok. | §4; `tests/test_kaynak_guvenlik.py:29` | `tests/test_kaynak_mcp.py` ekle (araç listesi, onay kapısı, bilinmeyen araç, sır maskeleme, olmayan iş); `mcp_araclari.py` için gölge taramasını kapsama al (bilinçli istisnalar hariç). |
| B7 | Düşük | **`docs/llm_harici.md` sonu güncel değil:** "Bilinen açık noktalar (bu görevin dosya kapsamı dışı)" bölümü iki test dosyasının başarısız olduğunu söylüyor; oysa `KovanLLMFilesTestleri` (2 OK) ve `TestHariciLLMEntegrasyon` (7 OK) bu oturumda yeşil. | §5; `docs/llm_harici.md` satır 164–183 | Bölümü kaldır/güncelle (bu oturumun düzenleme kapsamı dışıydı). |
| B8 | Düşük | **Canlı kapsam boşlukları:** Canlı indirme smoke'u (`topla … --indir`) ve panelden yeni uçtan uca Collecting koşusu bu oturumda yapılmadı (canlı sürece dokunmama kuralı); `tests.test_kaynak_canli` yalnız aramayı kapsıyor; bulut CI koşusu görülmedi. | §2, §3.5, kapanış kaydı §5.3, §6 | Lead onayıyla geçici dizinlerde indirme smoke'u; iş bitince korpus zip ve kuyruk son durumunun teyidi; CI sonucunun işlenmesi. |
| B9 | Düşük | **bioRxiv süzgeci sınırlı:** 6169 kayıtlık tarih aralığında yerel süzgeç yalnız ilk 5 sayfayı (500 kayıt) tarıyor; "microplastics" için 0 eşleşme. Tasarım sınırı; kullanıcı "sonuç yok" sanabilir. | §3.2 | İpuçlarına/raporda "yalnız ilk 500 kayıt tarandı" notu veya sayfa sınırını parametreleştirme. |

## 10. Kanıt dosyaları ve sınırlamalar

Geçici kanıt dosyaları (`C:\Users\108097\AppData\Local\Temp\ivmex\`, oturum sonunda temizlenebilir;
kalıcı kanıt bu belge ve `docs/kaynak_toplama.md` §12'deki özetlerdir):

- `ajan7_tam_test.txt` — tam suite çıktısı (12570 bayt; `Ran 1334 tests in 250.679s`, `OK (skipped=2)`).
- `ajan7_ara_smoke.json` — ana 5 kaynak smoke (14700 bayt); `ajan7_kaynaklar.json` — `kaynaklar --json` (8858 bayt).
- `ajan7_ara_grup1.json`, `ajan7_ara_zenodo2.json`, `ajan7_ara_grup2.json`, `ajan7_ara_biorxiv.json`,
  `ajan7_ara_hathi.json`, `ajan7_ara_hathi2.json`, `ajan7_ara_hathi3.json`, `ajan7_ara_hathi_oclc424023.json`.
- `ajan7_panel_durum.bin` (125027 bayt, `/api/durum` 16:01:38), `ajan7_panel_kok.bin` (80801 bayt, `GET /` 16:01:38).
- `ajan7_katalog_once.json` — `kaynak_katalog.json` düzenleme öncesi yedek; `ajan7_katalog_guncelleme.py` — yalnız `son_dogrulama` alanlarını güncelleyen betik (16/16 kayıt; diff +16/−16 satır).
- `D:\kovan\spaces\aero-control\outputs\logs\` — `otonom_isleyici.json`, `otonom_isleyici.jsonl`, `otonom_isleyici.lock`, `otonom_isleyici_stdout.log`, `otonom_isleyici_stderr.log`, `grind_status.json` (salt-okunur).

Bu oturumda **güncellenen dosyalar** (yalnız izin verilenler): `docs/kaynak_toplama.md` (§12),
`docs/kaynak_toplama_kaydi.md`, `kaynak_katalog.json` (yalnız 16 `son_dogrulama` alanı),
`docs/kaynak_toplama_dogrulama.md` (bu belge, yeni). Kod dosyaları, testler, `README.md`,
`.env.example`, `docs/llm_harici.md` değiştirilmedi; commit/push yapılmadı.

**Son anlık durum:** 16:08:50'de aero-control "Gizli (Latent) İletişim" işlemesi **devam ediyordu** —
26 PDF'den 8'i `bitti`, 1'i `isleniyor` (`kernelized-activation-steering`), 17'si `sirada`; aşama
`convert`; `aero-control-korpus.zip` hâlâ 2026-12-25 15:57:58 (39.652.161 bayt). 16:12:54'te
`/api/durum` aynı değerleri (8/26) döndürdü; hemen ardından Ajan 7'nin `os.kill(pid, 0)` çağrısı
panel, otonom işleyici ve grind'ı sonlandırdı (§6.6). İşlem bu oturumda bitmedi; 16:13:40 itibarıyla
panel kapalı, otonom işleyici ve grind durmuş, yetim `marker_runner` (33508/35228) canlı, bayat
kilitler yerinde. Kurtarma lead'in yeniden başlatmasına bağlıdır.

---

## 11. Lead güncellemesi — olay sonrası kurtarma ve düzeltmeler (28 Aralık 2026, 16:17–16:25)

> Bu bölüm, Ajan 7 raporundan sonra lead tarafından eklenmiştir. Ajan 7'nin ölçümleri (16:01–16:12)
> geçerlidir; aşağıdakiler olay sonrası yapılan kurtarma ve düzeltmelerin kanıtıdır.

1. **Kurtarma (olay §6.6):** Yetim `marker_runner` süreçleri (PID 35228 ve 33508) `Stop-Process` ile
   durduruldu; ölü PID'lere ait bayat `grind.lock` (pid 11796) ve `otonom_isleyici.lock` (pid 29456)
   silindi. `grind_status.json` KORUNDU (cycle 8; `intake`/`verify` ok, `convert` eksik, updated_at
   15:39:11) — yarım kalan turun otomatik algılanması için gerekliydi. Süreç canlılığı bu turda
   `Get-Process`, `Get-CimInstance`, `otonom_isleyici.pid_alive` (Windows'ta `OpenProcess` +
   `GetExitCodeProcess`) ile denetlendi; **hiçbir yerde `os.kill(pid, 0)` kullanılmadı.**
2. **Otonom işleyici v1.1 (`scripts/otonom_isleyici.py`)** — B2/B3 + otomatik sürdürme:
   - `yarim_kalmis_mi(space)`: son 24 saat içindeki `grind_status.json`'da süreç ölü ve zorunlu 8 aşamadan
     (`intake, verify, convert, vector, graph, norm, cards, pack`) biri eksik/başarısızsa `True`.
   - `tek_tur(zorla=True, sebep="yarim")`: inbox boş olsa da grind → pack → korpus hattını çalıştırır;
     `_dongu` bunu otomatik tetikler (ardışık hata yoksa). Olay sonrası kanıt: `otonom_isleyici.jsonl` →
     `16:19:13 {"tur":"basladi","bekleyen":0,"sebep":"yarim"}`; `grind_status.json` → `cycle=9, pid=37512,
     updated_at=16:19:13` (verify → convert).
   - B2: kilit başka süreçteyken pasif kopya `otonom_isleyici.json`'a YAZMAZ; `durum()` kilit sahibi
     başka süreçse onun durum dosyasını gösterir (`baska_isleyici=True`, `kilidi_ben_tutuyorum=False`).
   - B3: `otonom_isleyici.py --durum` artık kayıtlı gerçek durumu basar (canlı `bekleyen` ve
     `grinder_calisiyor` alanları tazelenir).
3. **Panel (yeniden başlatıldı, 8090):** Kuyruk görselleştirmesi eklendi (aşama çipleri + ilerleme
   çubuğu + işlenenler listesi + son işlenenler; `_kuyruk()` → `islenenler/ilerleme/son_islenenler`).
   Devam turlarında (inbox'a yeni öğe girmeden süren cycle 9 gibi) ilerleme, intake kaydı olan son turdan
   (cycle 8) hesaplanır (`ilerleme.tur=8`). 16:20 anlık görüntüsü: `GET /api/durum` →
   `kuyruk.grinder_calisiyor=true`, `current_stage="convert"`, `ilerleme={toplam:26, bitti:8, yuzde:30.8,
   isleniyor:"kernelized-activation-steering"}`, `otonom_isleyici={son_durum:"suruyor", asama:"grind",
   baska_isleyici:true}`, `toplama.yontemler` 6 kaynak (DOAJ dahil); `GET /` HTML'de
   `kuyrukAsama/kuyrukIlerleme/kuyrukIslenenler/KY_ASAMA` var.
4. **HathiTrust (B1) düzeltildi:** `adaptorler/hathitrust.py` gerçek zarfı okuyacak biçimde yenilendi
   (`{kimlik: {records: {rid: {...}}, items: [...]}}`), önek normalizasyonu eklendi (`oclc:`, `lccn:`,
   `isbn:`, `htid:`; öneksiz 10/13 hane→isbn, noktalı harfli→htid, 1-9 hane→oclc, diğer→lccn).
   Fixture (`hathitrust_brief.json`) gerçek biçime çevrildi; testler güncellendi (`P1AdaptorTest.test_hathitrust`,
   `test_hathitrust_onek_tahmini_ve_hata`). Canlı doğrulama (28 Ara 2026, lead):
   `ara "hathitrust" --kaynak hathitrust --hathi-kimlik oclc:424023 --limit 2 --json` → `tamam=true`,
   `getirilen=1`, `baslik="Infinite series"`, `yil=1962`, `kosul="belirsiz"`, `hukuki_durum="onizleme"`;
   `kaynak_katalog.json` hathitrust `son_dogrulama` ve `api.not` güncellendi.
5. **Diğer düzeltmeler:** `docs/llm_harici.md` sonundaki "Bilinen açık noktalar" bölümü güncellendi (B7).
   `esle._LISTE_ALANLAR`'a `lccn, htid, issn` eklendi (birleştirmede liste birleşimi).
6. **Testler:** `tests.test_otonom_isleyici` 21 OK, `tests.test_panel` (KuyrukGorselTestleri + PanelOtonomTestleri
   dahil) OK, `tests.test_kaynak_adaptorleri/esle/akis/guvenlik` 76 OK. Tam paket yeniden koşusu
   (lead, 16:22–16:27): **`Ran 1341 tests in 253.654s — OK (skipped=2)`**. Bu koşudan sonra
   `tests/test_kaynak_mcp.py` (9 test) eklendi ve `mcp_araclari.py` güvenlik taramasına dahil edildi:
   `test_kaynak_mcp` + `test_kaynak_guvenlik` birlikte 25 OK; `discover` güncel toplam **1350 test**
   (B6 kapandı).
7. **Canlı indirme smoke'u (B8, 16:41–16:42):** Geçici `KOVAN_KAYNAK_DIR`/`KOVAN_GELEN_DIR`
   (`…\Temp\ivmex\b8_smoke\{kaynak,gelen}`, `KOVAN_KAYNAK_ONBELLEK=0`) ile `kaynak_topla.py topla …
   --kaynak zenodo --indir --indirme-limiti 1 --json` koşturuldu; canlı `D:\kovan\gelen`'e dokunulmadı:
   - "bees pollination" (limit 3): 3 kayıt (3 `acik`), 1 indirme → `gelen/data-from-crop-pollination-services-complementary-2020.txt`
     (2.621 bayt, sha256 `9055b267…4d4b50` dosya özetiyle aynı, `.part` yok).
   - "aeroelastic flutter wing" (limit 5): 5 kayıt (5 `acik`), 1 indirme → `gelen/cfd-based-comparison-of-flutter-effect-in-superson-2024.pdf`
     (4.634.116 bayt, `%PDF-`, 29 sayfa, `kimlik_uyumu=true`, `durum=dogrulandi`, sha256 `3bfeed67…c081cc5`).
   - arXiv "phugoid longitudinal stability aircraft" (limit 2): o an `zaman aşımı` (51,4 sn, 0 kayıt) —
     uç nokta yavaşlığı; görev `tamam=true` ile kapandı. `kovan_grind --once` zinciri bu smoke'a dahil
     edilmedi (teslim → dönüştürme akışı canlı otomatik işleyiciyle ve `test_kaynak_akis` ile doğrulanıyor).
8. **CI:** Push sonrası GitHub Actions **CI #28** (commit `9282157`, `main`) **başarılı** — 1 dk 48 sn
   (GitHub Actions "All workflow runs" sayfası; 28 Ara 2026).
9. **Otonom işleyici dayanıklılığı (v1.1+):** `KOVAN_OTONOM_GRIND_TIMEOUT` / `_PACK_TIMEOUT` /
   `_KORPUS_TIMEOUT` ortam değişkenleri aşama zaman aşımını uzatır (`_zaman_asimi`; varsayılan
   10800/900/1800 sn). `_dongu`: inbox boşken grind zaman aşımına uğrar ya da hata verirse ve tur yarım kalmışsa geri
   çekilme (`bekleme_sn`) dolunca `tek_tur(zorla=True, sebep="yarim")` yeniden denenir (önceden
   `ardisik_hata` yüzünden "hata"da takılı kalıyordu). `tests/test_otonom_isleyici.py` **25 OK** (3 yeni
   test), `tests/test_panel.py` **57 OK**, `discover` toplam **1353 test**. Not: 16:19'da başlatılan
   canlı işleyici bu değişiklikten önceki kodu yüklü taşır; 3 saatlik grind zaman aşımı (19:19:13) dolarsa
   kurtarma planı: `grind_status.json` + `otonom_isleyici.jsonl` oku → yetim alt süreç kaldıysa durdur →
   bayat `grind.lock` sil → yeni kodla işleyici (gerekirse `KOVAN_OTONOM_GRIND_TIMEOUT` ile) başlat;
   `yarim_kalmis_mi` turu kaldığı yerden sürdürür.
10. **Devam eden:** 26 PDF'in işlenmesi (cycle 9 convert). 16:39 anlık görüntüsü: 9/26 bitti;
   16:46: 11/26 (`latent-communication-in-artificial-neural-networks` işleniyor). Kalan 15 PDF için
   PyMuPDF taramasıyla kaba tahmin ~88 dk convert (bitiş ~18:12); ardından vector/graph/norm/cards/pack.
   3 saatlik grind zaman aşımı 19:19:13'te dolar — graf aşaması uzarsa yukarıdaki kurtarma planı
   uygulanır. İş bitince pack + korpus otomatik tamamlanacak; korpus zip mtime'ının güncellenmesi iş
   bitince teyit edilmeli. Kalan işler: anahtar rotasyonu (kullanıcı "token aynı kalsın" dedi; karar
   kullanıcının), anahtar gerektiren canlı smoke'lar. B6 (MCP testleri), B8 (indirme smoke'u), CI,
   commit/push tamamlandı.

# KOVAN — Kaynak Toplama Kapanış Kaydı

> **Sürüm:** 1.0 (kapanış) · **Tarih:** 28 Aralık 2026 · **Durum:** Tamamlandı — bağımsız doğrulama
> ve kapanış kaydı Ajan 7 tarafından 28 Aralık 2026'da yapıldı: tam test paketi yeşil (1334 test, 2
> atlama), 16 adaptörün tamamı canlıda denendi, panel/otonom işleyici canlıda salt-okunur doğrulandı,
> belgeler ve `kaynak_katalog.json` `son_dogrulama` alanları gerçek ölçümlerle güncellendi.
> **AÇIK OLAY (16:12:54):** Ajan 7, süreç canlılığını `os.kill(pid, 0)` ile kontrol ederken (Windows'ta
> bu çağrı süreci sonlandırır) panel (PID 15908), otonom işleyici (PID 29456) ve `kovan_grind.py`
> (PID 11796) süreçlerini yanlışlıkla durdurdu; 26 PDF'lik iş 8/26'da kesildi. Süreçler talimat gereği
> yeniden başlatılmadı. Ayrıntı, kalan süreçler ve kurtarma adımları:
> [`docs/kaynak_toplama_dogrulama.md`](kaynak_toplama_dogrulama.md) §6.6. Kapanışı engellemeyen diğer
> açık işler §6 (bilinen sınırlar) ve §7'de (lead'in yapması gerekenler) listelidir.
> **İlgili belgeler:** plan [`docs/kaynak_toplama_entegrasyon_plani.md`](kaynak_toplama_entegrasyon_plani.md) ·
> rehber [`docs/kaynak_toplama.md`](kaynak_toplama.md) · doğrulama raporu
> [`docs/kaynak_toplama_dogrulama.md`](kaynak_toplama_dogrulama.md) · [`docs/toplama_otonom.md`](toplama_otonom.md) ·
> [`docs/llm_harici.md`](llm_harici.md) · [`templates/ajan/kaynak_ajani.md`](../templates/ajan/kaynak_ajani.md) ·
> [`kaynak_katalog.json`](../kaynak_katalog.json) · [`README.md`](../README.md) · [`.env.example`](../.env.example)

---

## 1. Amaç

KOVAN'a, bir konu verildiğinde **yalnız yasal çok kaynaklı keşif → tekilleştirme → lisans/koşul
sınıflandırması → doğrulanmış açık tam metin indirme → `gelen/` teslimi → mevcut `kovan_grind.py`
hattı** akışını tek komutla (ve ajan/panel üzerinden) çalıştıran ön kapıyı eklemek. Bu kayıt,
uygulamanın kapanışında ne eklendiğini, neyin ölçüldüğünü ve nelerin açık kaldığını tek yerde toplar.

## 2. Kapsam (yalnız yasal)

- **Dâhil:** açık API'ler, açık erişim, kamu malı ve açık metadata (OpenAlex, Crossref, arXiv,
  Europe PMC, DOAJ, Open Library, Internet Archive, Zenodo, DataCite + PubMed, CORE, Semantic Scholar,
  bioRxiv/medRxiv, Google Books, Gutendex, HathiTrust; Unpaywall yalnız zenginleştirme).
- **Dışarıda:** gölge/korsan kütüphaneler (Anna's Archive, WeLib, LibGen, Z-Library, Sci-Hub ve
  benzerleri), Tor alan adları, captcha aşma, hesap paylaşımı, DRM kaldırma. Bu alan adları
  `scripts/kaynak_toplama/kara_liste.py` içindeki sabit desenlerle engellenir; indirme öncesi ve
  yönlendirmelerden sonra denetlenir (`politika-disi-alan-adi`).
- **Korunan:** mevcut `pdf_bul_ve_indir.py` + `kaynak_listesi.csv` onaylı liste indiricisi olduğu
  gibi kalır; yeni sistem onun alternatifi değil, ön keşif/üretim katmanıdır ve aynı `gelen/`
  sözleşmesine yazar.
- **Lisans politikası:** `acik` (paylaşılabilir + graf/LLM), `kisisel` (yalnız yerel arama;
  paylaşım/LLM/graf dışı), `belirsiz` (otomatik inmez; insan onayı kuyruğu). Belirsiz kayıt
  `onayla` ile `kisisel|acik|reddet` yapılır; `acik` kararı için `--kanit-url` (http(s) lisans
  kanıtı) zorunludur.

## 3. Eklenen / değişen dosyalar

> Durumlar 28 Ara 2026 ~16:10'da görülen hâli yansıtır. Tüm dosyalar repoda mevcuttur; `git status`
> özeti: **10 değiştirilmiş izlenen dosya + 23 izlenmeyen kayıt** (dizinler dahil; `git status -uall`
> ile 78 dosya). Commit/push yapılmadı. Korsan/gölge alan adı taraması yalnız `kara_liste.py` ile
> yasak bağlamındaki anmalarda (README, rehber, kapanış kaydı, plan, ajan şablonu) eşleşir; bağlantı
> veya kaynak olarak kullanılmaz.

### 3.1 Çekirdek kaynak toplama motoru

| Dosya | Durum | Ne yapıyor / not |
|---|---|---|
| `scripts/kaynak_topla.py` | YENİ | CLI: `ara`, `topla`, `indir`, `devam`, `onayla`, `rapor`, `kaynaklar`, `temizle`; `--json` çıktısı; `topla --indir`, `--grind`, `--eski-csv`, `--manifest-onerisi`, `--petek-senkron` |
| `scripts/kaynak_toplama/__init__.py` | YENİ | Paket (`SURUM = 1.0.0`), `scripts/` dizinini içe aktarma yoluna ekler |
| `scripts/kaynak_toplama/akis.py` | YENİ | Akış: `ara()`, `topla()`, `indir_job()`, `devam()`, `onayla()`, `rapor()`, `kaynaklar_bilgisi()`, `temizle()`; iş klasörü, `.kilit`, rapor üretimi, isteğe bağlı `kovan_grind` çağrısı |
| `scripts/kaynak_toplama/ayarlar.py` | YENİ | Ortam/ayar çözümü (`KOVAN_KAYNAK_*`, `KOVAN_GELEN_DIR`, API anahtarları), `genel_bakis()`, URL/log maskeleme |
| `scripts/kaynak_toplama/http.py` | YENİ | `certifi` TLS, UA, host kapısı, retry/backoff, SQLite önbellek, kota sayacı |
| `scripts/kaynak_toplama/kayit.py` | YENİ | `Kayit`/`Sorgu` veri sınıfları, normalizasyon, slug/id üretimi, atomik yazım |
| `scripts/kaynak_toplama/esle.py` | YENİ | Tekilleştirme, birleştirme, sürüm ilişkisi, filtreleme, deterministik sıralama |
| `scripts/kaynak_toplama/politika.py` | YENİ | L1–L14 lisans/koşul karar tablosu, `indirilebilir_mi`, `onay_uygula` (kanıt URL zorunluluğu) |
| `scripts/kaynak_toplama/kara_liste.py` | YENİ | Gölge/korsan alan adı ve Tor desenleri (`YASAK_DESENLER`), isteğe bağlı `kara_liste.json` genişletmesi |
| `scripts/kaynak_toplama/jats.py` | YENİ | JATS / TEI XML → Markdown; DTD/ENTITY (XXE) reddi |
| `scripts/kaynak_toplama/indir.py` | YENİ | Güvenli indirme: yalnız HTTPS, `.part` + Range, doğrulama, `_red/`, kopya/çakışma denetimi, `gelen/` teslimi |
| `scripts/kaynak_toplama/rapor.py` | YENİ | `rapor.md`, `durum.json`, `sonuclar.csv` (UTF-8 BOM) |
| `scripts/kaynak_toplama/kuyruk.py` | YENİ | `kaynak_kuyrugu.jsonl` üretimi + eski 13 sütunlu `kaynak_listesi.csv` export'u |
| `scripts/kaynak_toplama/entegrasyon.py` | YENİ | `kimlikler.json` senkronu (yalnız boş alan, yedekli) + `manifest_onerisi.yaml` |
| `scripts/kaynak_toplama/mcp_araclari.py` | YENİ | Ajan/MCP araç köprüsü (stdio JSON): `kaynak_ara`, `kaynak_topla`, `kaynak_durum`, `kaynak_listele`, `kaynak_onayla` (`KOVAN_MCP_ONAY=1` zorunlu), `kaynak_rapor`; sır döndürmez |
| `scripts/kaynak_toplama/adaptorler/` | YENİ | 16 adaptör (9 P0: openalex, crossref, arxiv, europepmc, doaj, openlibrary, archive, zenodo, datacite; 7 P1: pubmed, core, semanticscholar, biorxiv, googlebooks, gutendex, hathitrust) + `unpaywall.py` (zenginleştirme) + `ortak.py`, `temel.py`, `__init__.py` |
| `kaynak_katalog.json` | YENİ | Yalnız yasal kaynak kataloğu (`surum 1.0`, `guncelleme 2026-12-28`): 16 kaynak, 1 zenginleştirici (Unpaywall; `son_dogrulama=null` — test edilmedi), 1 yardımcı; uç noktalar, öncelik, durum, lisans notları; 16 adaptörün `son_dogrulama` alanı 28 Ara 2026 canlı sonuçlarıyla dolu |
| `templates/ajan/kaynak_ajani.md` | YENİ | KOVAN Kaynak Ajanı sistem talimatı (yalnız yasal kaynaklar, değişmez kurallar, araç/onay/sır sınırları, rapor biçimi) |
| `tests/test_kaynak_temel.py` · `test_kaynak_politika.py` · `test_kaynak_esle.py` · `test_kaynak_jats.py` · `test_kaynak_indir.py` · `test_kaynak_adaptorleri.py` · `test_kaynak_akis.py` · `test_kaynak_guvenlik.py` | YENİ | Ağsız birim/sözleşme/yerel HTTP testleri — toplam **166 test OK** (30 + 20 + 12 + 11 + 30 + 25 + 22 + 16) |
| `tests/test_kaynak_canli.py` | YENİ (opt-in) | Yalnız `KOVAN_CANLI_TEST=1` iken çalışır (16 kaynak / 9 varsayılan + crossref/arxiv/europepmc canlı arama); varsayılan koşuda atlanır; 28 Ara 2026'da `KOVAN_CANLI_TEST=1` + geçici dizinlerle **1 test OK** (4,517 sn) |
| `tests/fixtures/kaynak_toplama/` | YENİ | 22 fixture (adaptör yanıtları, `sample_jats.xml`, `sample_tei.xml`, `xxe.xml`) |
| `docs/kaynak_toplama_entegrasyon_plani.md` | YENİ | Entegrasyon planı (kapsam, adaptör şartnameleri, politika, test/kabul listesi) |
| `docs/kaynak_toplama.md` | YENİ | Operasyon rehberi: mimari, CLI komutları/`--json`, ortam değişkenleri, depolama ve çıktı şemaları, L1–L14 politikası, 16 adaptör + Unpaywall, ajan arayüzü, `gelen/` → `kovan_grind`, canlı doğrulama günlüğü (§12 — 28 Ara 2026 gerçek koşu sonuçlarıyla dolu) |
| `docs/toplama_otonom.md` | YENİ | Collecting: `ayir` (≥15 konu / ≥15 kelime), `baslat`, `durum()`/`saglik()`, `otomatik_isle` (grind → pack → korpus; hata/retry, `otonom` şeması) |
| `docs/llm_harici.md` | YENİ | Harici LLM (Anthropic uyumlu uç): protokol, env tablosu, istek/yanıt ayrıntıları, canlı doğrulama kaydı (2026-12-28), güvenlik notları |
| `docs/kaynak_toplama_dogrulama.md` | YENİ | Bağımsız doğrulama raporu (Ajan 7, 28 Ara 2026): komutlar, çıktı özetleri, PASS/FAIL tablosu, bulgular/riskler |
| `docs/kaynak_toplama_kaydi.md` | YENİ | Bu kapanış kaydı (sürüm 1.0) |

### 3.2 Paralel ajanların değiştirdiği mevcut dosyalar

| Dosya | Durum | Not |
|---|---|---|
| `scripts/toplama.py` | DEĞİŞTİ | 15+ anahtar kelime/konu (`EN_AZ_KONU=15`, `EN_AZ_KELIME=15`, üst sınır 20/24; LLM yoksa/eksikse deterministik tamamlama), `baslat(..., anahtar_kelimeler)`, `saglik()`, `durum()` içinde `uygun`/`otonom`/`saglik`, `otomatik_isle` (varsayılan `False`) |
| `scripts/toplama_kopru.py` | YENİ | Collecting için ek yasal kaynak köprüsü: DOAJ (anahtarsız) + OpenAlex (yalnız `OPENALEX_API_KEY` doluysa); aday bazlı izinli host + kara liste denetimi |
| `scripts/otonom_isleyici.py` | YENİ | Otonom işleyici: `inbox/` → `kovan_grind.py --once` → `space_pack.py` → `korpus_paketi.py`; durum `outputs/logs/otonom_isleyici.json` (+ `.jsonl` olay günlüğü); CLI `--space`, `--tek-tur`, `--durum` |
| `scripts/kovan_panel.py` | DEĞİŞTİ | Collecting: düzenlenebilir çiplerle anahtar kelime/konu ekleme-silme, otomatik seçim + "Tümünü seç" / "Seçimi temizle", otonom durum kartı, `durum` içinde `otonom_isleyici`; `KOVAN_PANEL_OTONOM` (varsayılan açık, `0` kapatır; panel `OtonomIsleyici` çalıştırır); kuyruk görselleştirmesi (`kuyrukAsama`, `kuyrukIlerleme`, `kuyrukIslenenler`, `kuyrukSon`; `_kuyruk()` → `islenenler`, `ilerleme`, `son_islenenler`, `asamalar`) |
| `scripts/kovan_llm.py` | DEĞİŞTİ | `KOVAN_LLM_PROTOKOL` (`openai` varsayılan \| `anthropic`), `KOVAN_LLM_MAX_TOKENS` (varsayılan 4096); `anthropic` modu `/v1/messages`, `x-api-key`, `anthropic-version: 2023-06-01`; anahtar yalnız `.env`'de |
| `tests/test_toplama.py` · `tests/test_otonom_isleyici.py` · `tests/test_toplama_kopru.py` · `tests/test_kovan_llm.py` · `tests/test_panel.py` | DEĞİŞTİ / YENİ | Collecting (35), otonom işleyici (17), köprü (12), harici LLM (29) ve panel (56; Collecting/otonom/kuyruk görselleştirmesi testleri dahil) |
| `tests/test_gorsel_donustur.py` · `tests/test_paket_modu.py` | DEĞİŞTİ | `KOVAN_LLM_API_KEY` ortam izolasyonu (`.env`'de anahtar dolu olsa bile gateway yolu testleri sahte `_req` ile sınanır); `KovanLLMFilesTestleri` 2 test OK, `TestHariciLLMEntegrasyon` 7 test OK |
| `README.md` | DEĞİŞTİ (hedefli) | Komut listesine `# 12) Kaynak toplama — çok kaynaklı, yalnız yasal`; "Dokümanlar" tablosuna kaynak toplama satırları; LLM kanalı paragrafına harici OpenAI/Anthropic modu ve "anahtar yalnız `.env`'de" notu; Collecting/otonom işleme notu; yasal sınır cümlesi |
| `.env.example` | DEĞİŞTİ (hedefli) | `KOVAN_LLM_PROTOKOL`, `KOVAN_LLM_MAX_TOKENS` (mevcut `KOVAN_LLM_API_URL/MODEL/TIMEOUT` ile); `OPENALEX_API_KEY`, `S2_API_KEY`, `CORE_API_KEY`, `GOOGLE_BOOKS_API_KEY`, `NCBI_API_KEY`, `ILETISIM_EPOSTASI`; `KOVAN_KAYNAK_*`, `KOVAN_CANLI_TEST`, `KOVAN_PANEL_OTONOM` (boş/örnek değerli, yorumlu; gerçek anahtar yok) |

### 3.3 Planlanan ek test dosyaları — kapanış durumu

Planlanan dört ayrı test dosyası (`tests/test_kaynak_mcp.py`, `test_kaynak_e2e.py`, `test_kaynak_panel.py`,
`test_kaynak_kuyruk.py`) **ayrı dosya olarak eklenmedi**; kapsam mevcut dosyalarda karşılanıyor:

| Planlanan kapsam | Nerede karşılanıyor | Durum / not |
|---|---|---|
| MCP araç köprüsü (`mcp_araclari.py`) | **Ayrı birim testi yok**; `test_kaynak_guvenlik.py` MCP dosyasını gölge-alan-adı taramasının dışında tutuyor (`HARIC`). 28 Ara 2026'da salt-okunur stdio smoke yapıldı: `--yardim` 6 aracı listeledi; bilinmeyen araç `ValueError` döndürdü; `kaynak_onayla` `KOVAN_MCP_ONAY=1` olmadan `MCP onay kapalı` hatası verdi; olmayan iş `FileNotFoundError: iş bulunamadı` döndürdü; çıktılarda sır yok | **Açık:** kalıcı birim testi eklenmeli (lead) |
| Kaynak E2E / kuyruk export | `test_kaynak_akis.py` (22 test): `ara`/`topla`/`onayla`/`indir_job`/`devam`, `kaynak_kuyrugu.jsonl` + eski CSV export, köprü/entegrasyon, sır maskeleme, CLI; `test_kaynak_indir.py` (30 test) yerel HTTP ile gerçek indirme akışı | Karşılandı (yerel HTTP + fixture; canlı indirme smoke'u ayrıca yapılmadı) |
| Panel kaynak/Collecting entegrasyonu | `test_panel.py` (56 test) + `test_toplama.py` (35 test) + `test_toplama_kopru.py` (12 test) | Karşılandı |
| Kuyruk görselleştirmesi | `test_panel.py` (56 test; `_kuyruk()`/`kuyrukAsama`/`ilerleme`/`islenenler`/`son_islenenler` alanları) + canlı panel GET doğrulaması (`docs/kaynak_toplama_dogrulama.md` §4) | Karşılandı |
| Otonom işleyici | `test_otonom_isleyici.py` (17 test; sahte komut çalıştırıcı) + canlı durum okuması (`otonom_isleyici.py --durum`, panel `/api/durum`) | Karşılandı; canlıda bulunan durum dosyası çakışması §6'da |

## 4. Test komutları ve sonuçlar (28 Aralık 2026 — Ajan 7 son koşuları)

Ölçüm ortamı: `venv\Scripts\python.exe` (Python 3.11.18), Windows, `PYTHONIOENCODING=utf-8`,
`-X utf8`. Tam suite 15:57:10–16:01:21 arasında koşturuldu (kanıt:
`C:\Users\108097\AppData\Local\Temp\ivmex\ajan7_tam_test.txt`); modül koşuları 15:58–16:08 arasında
tekrarlanmıştır. Canlı panel/grinder süreçleri çalışırken ölçülmüştür.

| Komut | Sonuç | Süre | Not |
|---|---|---|---|
| `python -m unittest discover -s tests -q` (tam suite) | **Ran 1334 tests — OK (skipped=2)**, çıkış 0 | 250,68 sn | Önceki 1330 → +4 (panel 52 → 56). Atlanan 2: biri opt-in `test_kaynak_canli`; diğeri ortam koşuluna bağlı mevcut bir skip (önceki tam koşuyla aynı sayı; `-q` çıktısı ad vermiyor) |
| `python -m unittest tests.test_kaynak_temel` | 30 test OK | 0,064 sn | Ayar, kara liste, kayıt, HTTP |
| `python -m unittest tests.test_kaynak_politika` | 20 test OK | 0,003 sn | Lisans tablosu + onay |
| `python -m unittest tests.test_kaynak_esle` | 12 test OK | 0,002 sn | Tekilleştirme, filtre, sıralama |
| `python -m unittest tests.test_kaynak_jats` | 11 test OK | 0,006 sn | JATS / TEI → Markdown |
| `python -m unittest tests.test_kaynak_indir` | 30 test OK | 1,826 sn | Yerel HTTP ile indirme akışı, `.part`, doğrulama, kopya/çakışma |
| `python -m unittest tests.test_kaynak_adaptorleri` | 25 test OK | 0,058 sn | 9 P0 + P1 + Unpaywall + kayıt defteri |
| `python -m unittest tests.test_kaynak_akis` | 22 test OK | 3,326 sn | `ara`/`topla`/`onayla`/`indir_job`/`devam`, eski CSV, kuyruk, köprü/entegrasyon, sır maskeleme, CLI |
| `python -m unittest tests.test_kaynak_guvenlik` | 16 test OK | 0,275 sn | TLS, kara liste, SSRF/özel IP, prompt injection, maskeleme |
| `python -m unittest tests.test_kaynak_canli` (varsayılan) | 1 test **atlandı** (`skipped=1`) | 0,000 sn | Opt-in: `KOVAN_CANLI_TEST=1` değilken ağa çıkmaz |
| `KOVAN_CANLI_TEST=1` + geçici `KOVAN_KAYNAK_DIR`/`KOVAN_GELEN_DIR` ile `python -m unittest tests.test_kaynak_canli -v` | **1 test OK** | 4,517 sn | 16 adaptör / 9 varsayılan; crossref+arxiv+europepmc canlı arama (limit 2) başarılı; geçici dizinler oluşmadı |
| `python -m unittest tests.test_toplama` | 35 test OK | 6,069 sn | Collecting: 15+ konu/kelime, sağlık, otonom hat |
| `python -m unittest tests.test_toplama_kopru` | 12 test OK | 0,122 sn | DOAJ + OpenAlex köprüsü |
| `python -m unittest tests.test_otonom_isleyici` | 17 test OK | 1,292 sn | Otonom işleyici (sahte komut çalıştırıcı) |
| `python -m unittest tests.test_kovan_llm` | 29 test OK | 20,335 sn | Gateway keşfi + OpenAI + Anthropic protokolü |
| `python -m unittest tests.test_panel` | **56 test OK** | 17,020 sn | Panel (Collecting/otonom/kuyruk görselleştirmesi dahil; testlerde `KOVAN_PANEL_OTONOM=0`) |
| `python -m unittest tests.test_gorsel_donustur.KovanLLMFilesTestleri` | 2 test OK | 0,023 sn | `.env`'de `KOVAN_LLM_API_KEY` dolu olsa bile gateway yolu (ortam izolasyonu) |
| `python -m unittest tests.test_paket_modu.TestHariciLLMEntegrasyon` | 7 test OK | 3,099 sn | Harici LLM entegrasyonu (401 davranışı dahil) |
| `python scripts/kaynak_topla.py kaynaklar --json` | 16 adaptör (9 P0 `varsayilan=true` + 7 P1), çıkış 0 | — | 8858 bayt; ayarlar: `eposta=false`, tüm API anahtarı bayrakları `false`, `isci=4`, `zaman_asimi=25`; çıktıda API anahtarı değeri yok |
| Canlı kaynak smoke (16 adaptör, ayrıntı §5.2) | 11 adaptör yanıt verdi (10'unda kayıt var, biorxiv 0 eşleşme); 5 hata/atlama: openalex 429, semanticscholar 429, googlebooks 429, gutendex zaman aşımı, core anahtarsız atlandı; hathitrust adaptör kusuru (API 200, adaptör 0 kayıt) | ~46 sn (en uzun: doaj 45,8 sn) | Bkz. §5.2 ve `docs/kaynak_toplama_dogrulama.md` |
| CI (`.github/workflows/ci.yml`) | **OK** — CI #28, commit `9282157`, **başarılı** (28 Ara 2026, GitHub Actions) | 1 dk 48 sn | Lead güncellemesi: push sonrası bulut CI koşusu yeşil (§8) |

Özet (bu kayıtta ölçülen): kaynak toplama tarafı **167 test** (166 OK + 1 opt-in atlandı; 8 dosya) +
Collecting/otonom/LLM/panel/regresyon tarafı **158 test OK** (toplama 35 + köprü 12 + otonom 17 + LLM 29
+ panel 56 + görsel 2 + paket 7) = **324 test OK + 1 atlandı** (yukarıdaki modül koşuları); tam suite
**1334 test — OK (skipped=2)**. Bu kayıtta ölçülmeyen hiçbir sonuç "geçti" olarak yazılmamıştır.

## 5. Canlı doğrulama (28 Aralık 2026 — Ajan 7 ölçümleri)

> Tüm satırlar 28 Aralık 2026'da `runtime` klasöründen ölçülmüştür. API anahtarı değerleri hiçbir
> komut çıktısına, belgeye veya loga yazılmadı (yalnız `.env`'de; `git check-ignore .env` →
> `.gitignore:2:.env`). 16:12:54'e kadar panel/otonom işleyici/grinder süreçlerine dokunulmadı, yalnız
> HTTP GET ve salt-okunur dosya okumaları yapıldı; **16:12:54'te süreç canlılığı için kullanılan
> `os.kill(pid, 0)` çağrısı (Windows'ta `TerminateProcess`) panel, otonom işleyici ve grind'ı
> sonlandırdı** (aşağıdaki "OLAY" satırı; ayrıntı `docs/kaynak_toplama_dogrulama.md` §6.6).

### 5.1 LLM smoke

Komut (token yazmadan yalnız alanlar yazdırılır):

```powershell
.\venv\Scripts\python.exe -X utf8 -c "import sys; sys.path.insert(0,'scripts'); from kovan_llm import KovanLLM; l=KovanLLM(); r=l.ask('Tek kelime cevap ver: OK'); print('harici=',l.harici,'protokol=',getattr(l,'protokol',None),'model=',l.model,'hata=',r.get('error'),'sure=',r.get('seconds'),'uzunluk=',len(r.get('text') or ''))"
```

| Tarih | Protokol | Uç / model | Sonuç (`text`, `error`, `seconds`) | Not |
|---|---|---|---|---|
| 2026-12-28 15:57 | gateway | — | **Bu oturumda canlı test edilmedi** | `.env`'de `KOVAN_LLM_API_KEY` dolu olduğu için `KovanLLM` harici moda geçiyor; gateway yolu `tests.test_kovan_llm` içinde sahte HTTP sunucusuyla sınanıyor (29 test OK) |
| 2026-12-28 15:57 | openai | — | **Bu oturumda canlı test edilmedi** | Harici uç `KOVAN_LLM_PROTOKOL=anthropic` olarak yapılandırılmış; OpenAI protokolü birim testlerinde yeşil |
| 2026-12-28 15:57 | anthropic | `https://api.yapayzekamerkezi.tr/deepseek` → `/v1/messages` · model `deepseek-v4.1-flash-1214` | `harici=True`, `protokol=anthropic`, `text='OK'` (2 karakter), `error=None`, `seconds=0.24` | Çıkış 0. İkinci istek: `Türkçe tek cümleyle kendini tanıt.` → `error=None`, `seconds=1.41`, 104 karakter ("Ben OpenAI tarafından geliştirilen, sorularına yardımcı olmak için buradayım bir yapay zeka asistanıyım.") |

`docs/llm_harici.md` doğrulaması: belgedeki ayar tablosu (protokol `anthropic`, taban URL
`https://api.yapayzekamerkezi.tr/deepseek`, istek URL'i `/v1/messages`, model
`deepseek-v4.1-flash-1214`, zaman aşımı 600, `max_tokens` 4096, başlıklar `x-api-key` +
`anthropic-version: 2023-06-01`) ile bu oturumdaki `KovanLLM` alanları tutarlıdır. Belgenin "Canlı
doğrulama (2026-12-28)" tablosundaki iki istek (HTTP 200; 0,53 sn ve 1,70 sn; 118 karakter) bu
oturumda bağımsız olarak yeniden üretildi (0,24 sn ve 1,41 sn; ikinci yanıt 104 karakter, aynı
anlamda farklı ifade). **Not:** `docs/llm_harici.md` sonundaki "Bilinen açık noktalar (bu görevin
dosya kapsamı dışı)" bölümü güncelliğini yitirmiştir — andığı iki test dosyası düzeltilmiş ve bu
oturumda yeşildir (`KovanLLMFilesTestleri` 2 OK, `TestHariciLLMEntegrasyon` 7 OK); belge bu görevin
düzenleme kapsamı dışında olduğu için değiştirilmedi (§7).

### 5.2 Kaynak smoke (opt-in ve salt-okunur arama)

Komutlar (hepsi `--limit 2 --zenginlestirme-yok --onbellek-yok --json`; dosya yazmaz):

```powershell
.\venv\Scripts\python.exe -X utf8 scripts\kaynak_topla.py ara "microplastics" --kaynak crossref,arxiv,europepmc,doaj,datacite --limit 2 --zenginlestirme-yok --onbellek-yok --json
.\venv\Scripts\python.exe -X utf8 scripts\kaynak_topla.py ara "microplastics" --kaynak openalex,openlibrary,archive,zenodo,pubmed,hathitrust --limit 2 --zenginlestirme-yok --onbellek-yok --json
.\venv\Scripts\python.exe -X utf8 scripts\kaynak_topla.py ara "microplastics" --kaynak zenodo --limit 2 --zenginlestirme-yok --onbellek-yok --json
.\venv\Scripts\python.exe -X utf8 scripts\kaynak_topla.py ara "microplastics" --kaynak core,semanticscholar,googlebooks,gutendex --limit 2 --zenginlestirme-yok --onbellek-yok --json
.\venv\Scripts\python.exe -X utf8 scripts\kaynak_topla.py ara "microplastics" --kaynak biorxiv --tarih-baslangic 2026-12-01 --tarih-bitis 2026-12-28 --limit 2 --zenginlestirme-yok --onbellek-yok --json
.\venv\Scripts\python.exe -X utf8 scripts\kaynak_topla.py ara "kimlik" --kaynak hathitrust --hathi-kimlik oclc:424023 --limit 2 --zenginlestirme-yok --onbellek-yok --json
$env:KOVAN_CANLI_TEST = "1"; .\venv\Scripts\python.exe -m unittest tests.test_kaynak_canli -v; Remove-Item Env:KOVAN_CANLI_TEST
```

| Tarih (yerel) | Kaynak | Test edilen uç (GET) | Sonuç | Kanıt (geçici dosya) |
|---|---|---|---|---|
| 2026-12-28 15:58:06 | `crossref` | `https://api.crossref.org/works` | **OK** — 2 kayıt, toplam 29807 eşleşme, 4,3 sn | `…\Temp\ivmex\ajan7_ara_smoke.json` |
| 2026-12-28 15:58:06 | `arxiv` | `https://export.arxiv.org/api/query` | **OK** — 2 kayıt, toplam 115, 0,6 sn | aynı |
| 2026-12-28 15:58:06 | `europepmc` | `https://www.ebi.ac.uk/europepmc/webservices/rest/search` | **OK** — 2 kayıt, toplam 33755, 0,6 sn | aynı |
| 2026-12-28 15:58:06 | `doaj` | `https://doaj.org/api/search/articles/microplastics` | **OK (yavaş)** — 2 kayıt, toplam 7559, 45,8 sn | aynı |
| 2026-12-28 15:58:06 | `datacite` | `https://api.datacite.org/dois` | **OK** — 2 kayıt, toplam 11172, 4,2 sn | aynı |
| 2026-12-28 16:00:02 | `openalex` | `https://api.openalex.org/works` | **HATA** — HTTP 429 `Rate limit exceeded / Insufficient budget` (anahtarsız) | `…\ajan7_ara_grup1.json` |
| 2026-12-28 16:00:02 | `openlibrary` | `https://openlibrary.org/search.json` | **OK** — 2 kayıt, toplam 118, 0,7 sn | aynı |
| 2026-12-28 16:00:02 | `archive` | `https://archive.org/advancedsearch.php` | **OK** — 2 kayıt, toplam 148, 1,0 sn | aynı |
| 2026-12-28 16:00:02 | `zenodo` | `https://zenodo.org/api/records` | **HATA** — `zaman aşımı` (31,5 sn); tekrar denemede **OK** (aşağıda) | aynı |
| 2026-12-28 16:00:02 | `pubmed` | `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi` + `esummary.fcgi` | **OK** — 2 kayıt, toplam 25401, 0,6 sn | aynı |
| 2026-12-28 16:00:02 | `hathitrust` | `https://catalog.hathitrust.org/api/volumes/brief/json/{identifier}` | **HATA** — `HathiTrust anahtar kelime araması yok` (kimlikle aranır) | aynı |
| 2026-12-28 16:00:37 | `zenodo` (tekrar) | `https://zenodo.org/api/records` | **OK** — 2 kayıt, toplam 3380, 21,8 sn | `…\ajan7_ara_zenodo2.json` |
| 2026-12-28 15:59:56 | `core` | `https://api.core.ac.uk/v3/search/works` | **ATLANDI** — `CORE_API_KEY yok` (ağa çıkılmadı) | `…\ajan7_ara_grup2.json` |
| 2026-12-28 15:59:56 | `semanticscholar` | `https://api.semanticscholar.org/graph/v1/paper/search` | **HATA** — HTTP 429 `Too Many Requests` (anahtarsız) | aynı |
| 2026-12-28 15:59:56 | `googlebooks` | `https://www.googleapis.com/books/v1/volumes` | **HATA** — HTTP 429 `Quota exceeded` (günlük kota) | aynı |
| 2026-12-28 15:59:56 | `gutendex` | `https://gutendex.com/books/` | **HATA** — `zaman aşımı` (25,4 sn) | aynı |
| 2026-12-28 15:59:45 | `biorxiv` | `https://api.biorxiv.org/details/biorxiv/2026-12-01/2026-12-28/0` | **OK (0 eşleşme)** — `toplam=6169`, `getirilen=0`, 13,9 sn | `…\ajan7_ara_biorxiv.json` |
| 2026-12-28 16:00:45–16:01:40 | `hathitrust` (kimlikle) | `…/brief/json/{identifier}` | Öneksiz ISBN/OCLC/LCCN/HTID: **HTTP 400** `query is invalid`; `oclc:424023`: **API HTTP 200 + kayıt `000578050`**, ancak adaptör **0 kayıt** raporladı (yanıt zarfı uyuşmuyor) | `…\ajan7_ara_hathi*.json` |
| 2026-12-28 15:58–15:59 | `tests.test_kaynak_canli` (`KOVAN_CANLI_TEST=1`) | crossref + arxiv + europepmc | **1 test OK** (4,517 sn); 16 adaptör / 9 varsayılan; geçici dizinler oluşmadı | komut çıktısı |
| 2026-12-28 15:57:20 | `kaynaklar --json` | — | **OK** — 16 adaptör (9 P0 + 7 P1), çıkış 0, 8858 bayt; `kota=[]`; anahtar değeri yok | `…\ajan7_kaynaklar.json` |

Özet: ana 5 kaynak smoke'u (`crossref, arxiv, europepmc, doaj, datacite`) **5/5 OK**, 10 tekil kayıt
(açık 5 / kişisel 2 / belirsiz 3), `tamam=true`, `sure_ms=45827`. Kalan 11 adaptör de ayrı koşularla
denendi: 6'sı kayıt döndürdü (openlibrary, archive, pubmed, zenodo [tekrar], biorxiv [0 eşleşme]),
5'i hata/atlama verdi (openalex 429, semanticscholar 429, googlebooks 429, gutendex zaman aşımı, core
anahtarsız); hathitrust API'den kayıt alamadı (adaptör kusuru — §6). `unpaywall` zenginleştirmesi test
edilmedi. Ayrıntılı tablo ve hata metinleri: `docs/kaynak_toplama.md` §12, `kaynak_katalog.json`
`son_dogrulama` alanları.

### 5.3 Collecting E2E / panel canlı doğrulaması

Komutlar (yalnız HTTP GET + salt-okunur):

```powershell
# Panel uçları (token yok):
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8090/api/durum   # HTTP 200, 125027 bayt JSON
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8090/            # HTTP 200, 80801 bayt HTML
.\venv\Scripts\python.exe -X utf8 scripts\otonom_isleyici.py --space D:\kovan\spaces\aero-control --durum
Get-Item D:\kovan\spaces\aero-control\outputs\korpus\aero-control-korpus.zip | Select Length,LastWriteTime
```

| Tarih (yerel) | Akış | Sonuç | Kanıt (dosya / ekran / log) | Not |
|---|---|---|---|---|
| 2026-12-28 16:01:38 | Panel `GET /api/durum` ve `GET /` | **OK** — `/api/durum` HTTP 200 (125027 bayt); `otonom_isleyici` alanı var; `toplama.yontemler` içinde **DOAJ** var (6 yöntem: NASA NTRS, arXiv, HAL, Zenodo, Internet Archive, DOAJ); `kuyruk` alanları dolu (`grinder_calisiyor=true`, `son_tur`, `ilerleme`, `islenenler` 26 kayıt, `son_islenenler` 6 kayıt). `GET /` HTTP 200 (80801 bayt); HTML'de `tTumunuSec`, `tSecimiTemizle`, `ayKelimeEkle`, `ayKonuEkle`, `tOtonom`, `kuyrukAsama`, `kuyrukIlerleme`, `kuyrukIslenenler` id'leri var | `…\Temp\ivmex\ajan7_panel_durum.bin`, `…\ajan7_panel_kok.bin` | HTML'de API anahtarı yok |
| 2026-12-28 16:01:38 → 16:08:50 | Otomatik işleme (canlı süreç, arka planda) | **Devam ediyor:** 16:01:38'da 7/26 (%26,9, aşama `convert`, işlenen `joint-communication-resource-allocation-and-velocity-selection-in-urba`); 16:04:36'da 8/26 (%30,8, işlenen `kernelized-activation-steering`); 16:08:50'da 8/26 (%30,8, aynı işleniyor; 8 bitti + 1 işleniyor + 17 sırada). `son_islenenler` en yenisi `joint-communication-resource-allocation-…` (28 16:03) | `GET /api/durum` (yukarıdaki komut), `D:\kovan\spaces\aero-control\outputs\logs\grind_status.json` (stage intake ok: `alinan=26 kopya=0 red=0 desteklenmeyen=0`; verify ok), `otonom_isleyici.jsonl` (`15:38:31 dongu_basladi`, `15:38:32 basladi bekleyen=26 sorgu="Gizli (Latent) İletişim"`) | Süreç fotoğrafı: PID 29456 `otonom_isleyici.py --space D:\kovan\spaces\aero-control --poll 5` (15:38:31, kilidi tutuyor) → PID 38348/11796 `kovan_grind.py` (15:38:32) → marker_runner (15:39:11); panel PID 15908 (15:55:50) |
| 2026-12-28 16:01:38 → 16:08:50 | `otonom_isleyici.py --durum` (CLI) | Çıkış 0; çıktı: `pid=3616` (komutun kendi süreci), `aktif=false`, `son_durum="bekliyor"`, `guncelleme="2026-12-28T16:01:39+03:00"`, `son_hata=null`, `grinder_calisiyor=true`. Kayıtlı durum dosyası (`otonom_isleyici.json`, mtime 15:55:51): `pid=15908`, `son_durum="pasif"`, `son_hata="başka bir otonom işleyici çalışıyor"` — CLI bunu **göstermiyor** | `otonom_isleyici.json`, `otonom_isleyici.lock` (pid 29456), `otonom_isleyici_stdout.log` | **Bulgu:** `--durum` taze örnek üretip kayıtlı durumu yalnız `kayitli.guncelleme >= simdi` ise birleştiriyor; bu hiç sağlanmadığı için kayıtlı durum maskeleniyor |
| 2026-12-28 16:01:38 → 16:08:50 | Panel `otonom_isleyici` alanı | `aktif=false`, `son_durum="pasif"`, `son_hata="başka bir otonom işleyici çalışıyor"`, `pid=15908` (panel süreci), `guncelleme=15:55:51`, `grinder_calisiyor=true`. Panelin işleyici iş parçacığı kilidi (PID 29456) alamadığı için pasif; çalışan asıl işleyici PID 29456 | `GET /api/durum` | **Bulgu:** Panel içi `OtonomIsleyici` ile bağımsız `otonom_isleyici.py` aynı durum dosyasını paylaşıyor; pasif panel thread'i aktif işleyicinin kaydının üzerine yazmış |
| 2026-12-28 16:01:38 → 16:08:50 | Korpus paketi | `D:\kovan\spaces\aero-control\outputs\korpus\aero-control-korpus.zip` — **39.652.161 bayt**, mtime **2026-12-25 15:57:58** (bu koşuda henüz güncellenmedi) | `Get-Item` | İşlem bitmedi; `pack`/`korpus` adımları grind tamamlanınca çalışacak |
| **2026-12-28 16:12:54** | **OLAY — süreç canlılık kontrolü (Ajan 7 hatası)** | **FAIL:** `os.kill(pid, 0)` Windows'ta hedef süreci sonlandırdığı için PID 29456 (`otonom_isleyici.py`), PID 11796 (`kovan_grind.py`) ve PID 15908 (`kovan_panel.py`) öldü; panel `http://127.0.0.1:8090` kapandı (port dinlemiyor); 26 PDF'lik iş 8/26'da kesildi. Yetim `marker_runner` (PID 33508→35228) 16:13:40'ta hâlâ canlı; `otonom_isleyici.lock` (pid 29456) ve `grind.lock` (pid 11796) bayat kaldı. Süreçler talimat gereği **yeniden başlatılmadı** | 16:13:40 `Get-Process`/`Get-NetTCPConnection`/`Get-CimInstance`; `grind.log` son satır 16:03:53 (`native-ok … 6.2 dk`); `otonom_isleyici.json` mtime 15:55:51; `aero-control-korpus.zip` 25 Ara 15:57:58, 39.652.161 bayt | Kurtarma adımları `docs/kaynak_toplama_dogrulama.md` §6.6'da; lead'in otonom işleyiciyi ve paneli yeniden başlatması gerekiyor |
| — | Panel üzerinden yeni soru → indirme → otomatik işleme (uçtan uca) | **Bu oturumda canlıda yeni başlatılmadı** (canlı sürece dokunmama kuralı; yalnız GET) | — | Akış 28 Ara 2026'da başka bir oturumda başlatılmıştı ve 16:08:50'ye kadar sürüyordu (yukarıdaki satırlar); 16:12:54 olayıyla kesildi; yeni bir uçtan uca koşu için lead onayı gerekir |
| 2026-12-28 16:42 (lead) | CLI `topla --indir` → `gelen/` (geçici dizinler) | **OK** — `KOVAN_KAYNAK_DIR`/`KOVAN_GELEN_DIR` = `…\Temp\ivmex\b8_smoke\{kaynak,gelen}`: "bees pollination" (Zenodo, limit 3) → 1 TXT (2.621 bayt) teslim; "aeroelastic flutter wing" (Zenodo, limit 5) → 1 PDF (4.634.116 bayt, 29 sayfa) teslim; ikisi de `dogrulandi`, sha256 dosya özetiyle aynı, `.part` yok, canlı `D:\kovan\gelen`'e dokunulmadı | `b8_smoke\gelen\`, `b8_smoke\kaynak\isler\<job>\indirilenler.json` | Ayrıntı §8; arXiv araması o an `zaman aşımı` (51,4 sn) verdi, Zenodo 530 ms |

## 6. Bilinen sınırlar

- **Gölge/korsan kaynak yoktur:** LibGen, Sci-Hub, Z-Library, Anna's Archive, WeLib ve Tor alan adları
  `kara_liste.py` ile engellenir; captcha aşma, hesap paylaşımı, DRM kaldırma yoktur.
- **Belirsiz lisans otomatik inmez:** `belirsiz` kayıtlar onay kuyruğuna düşer (`onay_bekleyen.jsonl`);
  `onayla` gerekçe ister, `acik` kararı için http(s) lisans kanıtı (`--kanit-url`) zorunludur.
- **Otomatik işleme panelde açık, testlerde kapalıdır:** Panel `KOVAN_PANEL_OTONOM` ile açıktır
  (varsayılan açık; `0` kapatır), testler bu değişkeni `0` yapar; `toplama.Toplama` içinde
  `otomatik_isle` varsayılanı kapalıdır.
- **Canlı testler opt-in:** `KOVAN_CANLI_TEST=1` olmadan canlı smoke atlanır; normal test koşusunda ağa
  çıkılmaz (yerel HTTP sunucusu ve fixture'larla çalışılır).
- **MCP onay aracı:** `kaynak_onayla` yalnız `KOVAN_MCP_ONAY=1` iken açıktır (plan §12); 28 Ara 2026
  salt-okunur smoke'ta kapalıyken `MCP onay kapalı: KOVAN_MCP_ONAY=1 gerekir` döndü. MCP köprüsünün
  kalıcı birim testi yoktur (§3.3).
- **API anahtarları isteğe bağlıdır ve bu ortamda tanımlı değildir:** OpenAlex, Semantic Scholar,
  Google Books anahtarsız 429; CORE anahtarsız atlanır; Gutendex zaman aşımına uğradı; `ILETISIM_EPOSTASI`
  tanımlı olmadığı için polite pool/Unpaywall zenginleştirmesi çalışmadı (28 Ara 2026 ölçümü). Anahtarlar
  yalnız `.env`'de tutulur, çıktı/log/raporda maskelenir.
- **Adaptör kapsamı:** 16 adaptör (9 P0 + 7 P1) + Unpaywall zenginleştirme; plan P2 kaynakları
  (OAPEN/DOAB, Wikisource, Figshare/Dryad/OSF) bu sürümde yoktur.
- **HathiTrust adaptörü canlı API yanıtını okuyamıyor (28 Ara 2026 bulgusu):** API yanıtı sorgu
  anahtarıyla sarılı (`{"oclc:424023": {"records": {...}, "items": [...]}}`) ve çıplak ISBN/OCLC/LCCN/HTID
  reddediliyor (HTTP 400 `query is invalid`); adaptör `data["records"]` beklediği için `oclc:424023`
  gibi geçerli bir sorguda bile 0 kayıt raporluyor (`adaptorler/hathitrust.py`). Düzeltme kod değişikliği
  gerektirir; bu oturumda kod dosyalarına dokunulmadı.
- **Kaynak bazlı sınırlar:** HathiTrust yalnız kimlikle künye verir (tam metin indirmez); Google Books /
  Gutendex ABD telif kuralına tabidir; bioRxiv/medRxiv tarih aralığı ister (`--tarih-baslangic/--tarih-bitis`)
  ve yerel süzgeç yalnız ilk 5 sayfayı (500 kayıt) tarar; DOAJ yanıtı ~46 sn, Zenodo aralıklı yavaş
  (ilk deneme 31,5 sn zaman aşımı, tekrar 21,8 sn) ölçüldü.
- **Collecting köprüsü:** DOAJ anahtarsız; OpenAlex Collecting köprüsü yalnız `OPENALEX_API_KEY` doluysa
  çalışır; LLM yoksa/eksik cevap verirse 15+ konu/kelime İngilizce yön şablonlarıyla tamamlanır (gerçek
  çeviri değil; arama sonuçları sınırlı kalabilir — `docs/toplama_otonom.md` §7).
- **Otonom işleyici durum dosyası paylaşımı (28 Ara 2026 canlı bulgusu):** Panel içi `OtonomIsleyici`
  ile bağımsız `otonom_isleyici.py` süreci aynı `outputs/logs/otonom_isleyici.json` dosyasını yazar.
  Kilit canlı başka bir süreçteyken (PID 29456) panel thread'i `son_durum="pasif"`,
  `son_hata="başka bir otonom işleyici çalışıyor"` yazıp aktif işleyicinin kaydının üzerine yazdı;
  panel `/api/durum` bu nedenle "pasif" gösterirken `kuyruk` alanları işlemin sürdüğünü doğru gösteriyor.
  Ayrıca `otonom_isleyici.py --durum` kayıtlı durumu birleştirme koşulu (`kayitli.guncelleme >= simdi`)
  hiç sağlanmadığı için kayıtlı durum yerine kendi PID'i ve `son_durum="bekliyor"` ile sentetik durum basıyor.
- **Otonom işleme süresi:** `otomatik_isle=True` üretimde gerçek `kovan_grind.py`, `space_pack.py`,
  `korpus_paketi.py` çalıştırır (zaman aşımları 3600/600/900 sn); iptal, çalışan alt süreci ortada
  kesmez. Testlerde bu komutlar hiç çalıştırılmaz.
- **Harici LLM:** `KOVAN_LLM_PROTOKOL=anthropic` iken `max_tokens` çok küçükse (ör. 8) yanıt yalnız
  `thinking` bloğu içerebilir ve `gecersiz yanit: metin blogu yok` döner (varsayılan 4096'da gözlenmedi —
  `docs/llm_harici.md`). Gateway ve OpenAI protokollü uçlar bu oturumda canlı test edilmedi (yalnız
  birim testleri). `docs/llm_harici.md` sonundaki "Bilinen açık noktalar" bölümü güncelliğini yitirdi
  (andığı testler düzeltildi ve yeşil).
- **Canlı kapsam boşlukları:** `tests.test_kaynak_canli` yalnız arama yolunu kapsar (canlı indirme/onay
  yok); canlı ortamda panel üzerinden yeni bir Collecting→indirme→otomatik işleme koşusu bu oturumda
  başlatılmadı; bulut CI koşusu bu oturumda görülmedi.
- **Mevcut indirici korunur:** `pdf_bul_ve_indir.py` + `kaynak_listesi.csv` onaylı listesi değişmedi.

## 7. Sonraki adımlar

Ajan 7 tarafından tamamlananlar (28 Ara 2026):

- [x] Tam test paketi koşturuldu: `Ran 1334 tests in 250.679s — OK (skipped=2)`, çıkış 0; §4 tablosu
      gerçek ölçümlerle dolduruldu.
- [x] §5 canlı doğrulama tabloları gerçek koşularla dolduruldu: LLM smoke (anthropic — iki istek;
      gateway/openai canlı test edilmedi olarak işlendi), kaynak smoke (16 adaptör + `kaynaklar --json`
      + `KOVAN_CANLI_TEST=1`), Collecting panel/kuyruk/otonom işleyici anlık durumu (devam ediyor).
- [x] `docs/kaynak_toplama.md` §12 günlüğü ve `kaynak_katalog.json` `son_dogrulama` alanları (16
      adaptör; `unpaywall` `null`) aynı koşularla güncellendi.
- [x] `docs/kaynak_toplama_dogrulama.md` (yeni) yazıldı: komutlar, çıktı özetleri, PASS/FAIL tablosu,
      bulgular/riskler.
- [x] Kalan test dosyaları konusu netleştirildi (§3.3): dört ayrı dosya eklenmedi; kapsam mevcut
      dosyalarda karşılanıyor; tek açık kalem MCP köprüsünün kalıcı birim testi.
- [x] Hijyen/güvenlik: API anahtarı değeri yalnız `.env`'de (264 aday dosyanın hiçbirinde geçmiyor;
      `git check-ignore .env` → `.gitignore:2:.env`); korsan alan adı taraması yalnız yasak bağlamında.

Lead'in yapması gerekenler:

- [x] **ACİL — 16:12:54 olayı (Ajan 7 hatası):** Kurtarıldı (lead, 16:17–16:25): yetim `marker_runner`
      (PID 35228/33508) `Stop-Process` ile durduruldu, bayat `grind.lock` (pid 11796) ve
      `otonom_isleyici.lock` (pid 29456) silindi, `grind_status.json` korundu; otonom işleyici v1.1
      `yarim_kalmis_mi()` + `tek_tur(zorla=True, sebep="yarim")` ile tur 9'u 16:19:13'te kendisi
      başlattı, panel 8090 yeni kodla açıldı. Ayrıntı: `docs/kaynak_toplama_dogrulama.md` §11.
- [x] **HathiTrust adaptörü:** Düzeltildi (gerçek zarf + önek normalizasyonu; fixture/test güncel;
      canlı `oclc:424023` → "Infinite series", 1962; katalog `son_dogrulama` güncel) — §8.
- [x] **Otonom işleyici durum dosyası:** Düzeltildi (kilit sahibi olmayan kopya durum dosyasını ezmez;
      `durum()` kilit sahibi başka süreçse onun durumunu gösterir; `--durum` kayıtlı gerçek durumu basar) — §8.
- [ ] **Kesilen işi teyit et:** Kurtarma sonrası tur 9 (cycle 9, pid 37512) 16:19:13'te başladı; 16:39
      anlık görüntüsü: 9/26 bitti, işleniyor `kvcmas-efficient-kv-cache-correction-for-shared-context-in-multi-agent`,
      16 sırada; `aero-control-korpus.zip` hâlâ 25 Aralık 15:57:58 (39.652.161 bayt). İş bitince
      `kuyruk` (`bitti=26`), `otonom_isleyici` son durumu, `korpus_paketi` çıktısı ve zip mtime/boyutu
      kontrol edilecek (işlem arka planda sürüyor).
- [x] **`docs/llm_harici.md`:** Son bölüm güncellendi (andığı iki test yeşil) — §8.
- [x] **MCP köprüsü için kalıcı test:** `tests/test_kaynak_mcp.py` (9 test) eklendi;
      `test_kaynak_guvenlik.py` `HARIC` kümesinden `mcp_araclari.py` çıkarıldı (artık taranıyor).
      `test_kaynak_mcp` + `test_kaynak_guvenlik` birlikte 25 OK.
- [x] **Canlı indirme smoke'u (`topla … --indir`):** Geçici `KOVAN_KAYNAK_DIR`/`KOVAN_GELEN_DIR`
      (`…\Temp\ivmex\b8_smoke`) ile 28 Ara 2026 16:42'de koşturuldu (Zenodo: 1 TXT + 1 PDF teslim,
      ikisi de doğrulandı) — ayrıntı tablo §5 ve §8. Anahtar gerektiren kaynaklar (OpenAlex/CORE/S2/Google
      Books) ve `ILETISIM_EPOSTASI` ile Unpaywall denenmedi (anahtar/eposta tanımlı değil).
- [x] **CI:** GitHub Actions CI #28 (commit `9282157`) **başarılı** (1 dk 48 sn).
- [x] **Commit/push:** Değişiklikler ve yeni dosyalar lead tarafından `main` dalına commit + push edildi (§8).
- [ ] **Anahtar rotasyonu:** `docs/llm_harici.md` güvenlik notundaki öneri geçerli — `.env`'deki
      sağlayıcı anahtarı için rotasyon düşünülmeli (kullanıcı "token aynı kalsın" dedi; karar kullanıcının).

---

## 8. Lead güncellemesi — olay sonrası kurtarma, düzeltmeler ve güncel durum (28 Aralık 2026, 16:17–16:25)

- **Kurtarma yapıldı:** Yetim `marker_runner` (PID 35228/33508) durduruldu; bayat `grind.lock` (pid 11796)
  ve `otonom_isleyici.lock` (pid 29456) silindi; `grind_status.json` korundu. Yeni `otonom_isleyici.py`
  v1.1 `yarim_kalmis_mi()` + `tek_tur(zorla=True, sebep="yarim")` ile yarım kalan turu otomatik sürdürdü:
  16:19:13'te tur 9 başladı (verify → convert). Panel 8090 yeni kodla yeniden açıldı.
- **Otonom işleyici düzeltmeleri:** Pasif kopya artık `otonom_isleyici.json`'ı ezmiyor; `durum()` kilit
  sahibi başka süreçse onun durumunu gösteriyor (`baska_isleyici=True`); `--durum` kayıtlı gerçek durumu
  basıyor. Panelin `otonom_isleyici` alanı artık aktif işleyicinin durumunu (`suruyor/grind`) gösterir.
- **Kuyruk görselleştirmesi:** Kuyruk kartında aşama çipleri, ilerleme çubuğu (ör. `Convert: 8 / 26 eser
  (%30,8) — işleniyor: Kernelized Activation Steering`), işlenen öğe listesi (✓ bitti / … işleniyor /
  · sırada) ve "Son işlenenler" var; devam turlarında önceki intake listesi korunur.
- **HathiTrust düzeltildi (B1):** Gerçek API zarfı + önek normalizasyonu; canlı `oclc:424023` → 1 kayıt
  ("Infinite series", 1962, belirsiz/onizleme). Katalog ve fixture/test güncel.
- **`docs/llm_harici.md` (B7):** son bölüm güncellendi (iki test artık yeşil).
- **Tam test (lead yeniden koşusu):** `Ran 1341 tests in 253.654s — OK (skipped=2)` (16:22–16:27).
  Bu koşudan sonra `tests/test_kaynak_mcp.py` (9 test) eklendi (MCP köprüsü: limit kırpma, onay kapısı,
  iş dosyası listeleme/durum, stdio hata sözleşmesi) ve `mcp_araclari.py` güvenlik taramasına dahil
  edildi: `test_kaynak_mcp` + `test_kaynak_guvenlik` birlikte 25 OK; `discover` güncel toplam
  **1350 test** (B6 kapandı).
- **Commit/push:** Bu değişiklikler lead tarafından `main` dalına commit + push edildi (commit `9282157`);
  `.env` (token) `.gitignore` kapsamında dışarıda bırakıldı (266 aday dosyada token öneki taraması: 0 eşleşme).
- **CI:** Push sonrası GitHub Actions **CI #28** (commit `9282157`, `main`) **başarılı** — 1 dk 48 sn
  (28 Ara 2026; GitHub Actions "All workflow runs" sayfasından okundu).
- **Canlı indirme smoke'u (B8, 28 Ara 2026 16:42):** Geçici `KOVAN_KAYNAK_DIR`/`KOVAN_GELEN_DIR`
  (`…\Temp\ivmex\b8_smoke\{kaynak,gelen}`, `KOVAN_KAYNAK_ONBELLEK=0`; canlı `D:\kovan\gelen`'e
  dokunulmadı — son 10 dk içinde değişen dosya yok) ile `scripts/kaynak_topla.py topla … --kaynak zenodo
  --indir --indirme-limiti 1 --json`:
  - "bees pollination" (limit 3): 3 kayıt (3 `acik`), Zenodo 530 ms → 1 indirme:
    `gelen/data-from-crop-pollination-services-complementary-2020.txt` (2.621 bayt, sha256
    `9055b267…4d4b50` dosya özetiyle aynı, `.part` yok).
  - "aeroelastic flutter wing" (limit 5): 5 kayıt (5 `acik`) → 1 indirme:
    `gelen/cfd-based-comparison-of-flutter-effect-in-superson-2024.pdf` (4.634.116 bayt, `%PDF-`,
    29 sayfa, `kimlik_uyumu=true`, `durum=dogrulandi`, not "indirildi ve doğrulandı (kimlik uyumu)",
    sha256 `3bfeed67…c081cc5`).
  - arXiv denemesi ("phugoid longitudinal stability aircraft", limit 2): o an `zaman aşımı` (51,4 sn,
    `tamam=false`, 0 kayıt) — adaptör hatası değil, uç nokta yavaşlığı; görev `tamam=true` ile kapandı.
  - `kovan_grind --once` zinciri bu smoke'ta koşturulmadı; teslim kutusu → dönüştürme akışı canlı
    sistemdeki otomatik işleyiciyle ve `test_kaynak_akis` (22 test) ile doğrulanıyor.
- **Otonom işleyici dayanıklılığı (v1.1+):** `KOVAN_OTONOM_GRIND_TIMEOUT` / `_PACK_TIMEOUT` /
  `_KORPUS_TIMEOUT` ortam değişkenleri aşama zaman aşımını uzatır (`_zaman_asimi`; varsayılan
  10800/900/1800 sn). `_dongu` düzeltmesi: inbox boşken grind zaman aşımına uğrar ya da hata verirse ve
  tur yarım kalmışsa, geri çekilme süresi (`bekleme_sn`) dolunca `tek_tur(zorla=True, sebep="yarim")`
  yeniden denenir (önceden `ardisik_hata` yüzünden "hata" durumunda takılı kalıyordu).
  `tests/test_otonom_isleyici.py` **25 test OK** (3 yeni test: ortam zaman aşımı, hata sonrası yeniden
  deneme, yarım tur yoksa bekleme); `tests/test_panel.py` **57 test OK**; `discover` toplam **1353 test**.
- **Açık kalanlar:** Anahtar rotasyonu (kullanıcı kararı; token şimdilik aynı kaldı); anahtar
  gerektiren canlı smoke'lar (OpenAlex/CORE/Semantic Scholar/Google Books, Unpaywall için
  `ILETISIM_EPOSTASI`). 26 PDF'in işlenmesi devam ediyor; bitince pack + korpus otomatik çalışacak ve
  `aero-control-korpus.zip` mtime'ı güncellenecek. Önceki bölümlerdeki "Ajan 7 / lead" işaretli
  maddelerden yukarıda sayılanlar bu bölümle kapanmıştır; kalanlar geçerlidir.

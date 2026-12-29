# KOVAN — Kaynak Toplama Operasyon Rehberi

> **Sürüm:** 1.0 · **Tarih:** 28 Aralık 2026 · **Hedef:** KOVAN 2.0 (`knowledge_space/runtime`)
> **İlgili belgeler:** [`kaynak_toplama_entegrasyon_plani.md`](kaynak_toplama_entegrasyon_plani.md) (plan) ·
> [`kaynak_toplama_kaydi.md`](kaynak_toplama_kaydi.md) (kapanış kaydı) · `kaynak_katalog.json` (makine-okunur katalog) ·
> `templates/ajan/kaynak_ajani.md` (ajan sistem talimatı) · [`indirici.md`](indirici.md) (onaylı liste indiricisi)

> **Yasal sınır (tek cümle):** Bu sistem **yalnız yasal kaynakları** kapsar; gölge/korsan kaynaklar,
> captcha aşma, DRM kaldırma, hesap paylaşımı yasaktır ve kara listeyle engellenir.

---

## 1. Genel bakış ve mimari

Bir konu verildiğinde **yasal çok kaynaklı keşif → tekilleştirme → lisans/koşul sınıflandırma →
doğrulanmış açık tam metin indirme → `gelen/` teslimi → raporlama** akışını tek komutla çalıştırır.
Motor kendi başına petek (`spaces/...`) içine yazmaz; ortak teslim kutusu `gelen/`'dir. Mevcut
`kovan_grind.py` hattı `gelen/` içeriğini işler; paylaşım paketleri yalnız `kosul=acik` eserleri süzer.

```
kaynak_topla.py <komut> "<konu>" [filtreler] [--indir]
        │
        ▼
akis.ara / akis.topla
  1. Ayarlar + iş kimliği (job-id) + iş klasörü + .kilit
  2. Adaptörler (kaynak başına sıralı arama, havuzda paralel, hata izole)
  3. Tekilleştirme (DOI / arXiv / PMID / PMCID / ISBN / başlık+yıl) + birleştirme
  4. Zenginleştirme: Unpaywall (DOI→OA) · Internet Archive metadata · Europe PMC XML adayı
  5. Filtre (yıl, dil, tür, OA, min atıf) → politika sınıflandırması (L1–L14) → puanlama/sıralama
  6. (topla --indir) Yalnız izinli kayıtlar: PDF → JATS/TEI XML (→MD) → EPUB → TXT
       .part + Range → doğrulama → SHA-256/kopya/çakışma → gelen/<id>.<uzantı> (atomik)
       ret → gelen/_red/<id>__<neden>.<uzantı> (silme yok)
  7. Çıktılar: is.json, sonuclar.jsonl, sonuclar.csv, rapor.md, durum.json, kaynak_kuyrugu.jsonl,
       indirilenler.json, onay_bekleyen.jsonl (+ isteğe bağlı onay_notlari.jsonl, ham/, manifest_onerisi.yaml)
        │
        ▼
kovan_grind.py --space spaces/<petek> --inbox <veri-kökü>/gelen --once   (kullanıcı / orkestratör)
```

**Modüller** (`scripts/kaynak_toplama/`):

| Modül | Sorumluluk |
|---|---|
| `ayarlar.py` | Ayar/ortam çözümü (`Ayarlar`, `ayarlari_yukle`, `gelen_dir`, `kaynak_dir`), `maskele`, `maskele_metin` |
| `kara_liste.py` | Sabit yasak alan adı desenleri (`YASAK_DESENLER`), `host_yasakli_mi`, `url_yasakli_mi`; isteğe bağlı `kara_liste.json` genişletmesi (`desenler[]`, fonksiyon parametresiyle) |
| `http.py` | Ortak HTTP istemcisi: certifi TLS, UA, host başına 2 eşzamanlı istek kapısı, retry/backoff + `Retry-After`, JSON/XML okuma, SQLite önbellek, kota sayacı, URL maskeleme |
| `kayit.py` | `Kayit`, `Sorgu`, normalizasyon (DOI, arXiv, ISBN, PMID, PMCID), `slug_uret`, `kayit_id`, JSON/JSONL atomik yazımı, `json_oku`, `jsonl_oku` |
| `adaptorler/` | 16 adaptör (9 P0 + 7 P1) + `unpaywall.py` zenginleştiricisi + `temel.py` (`Adaptor`, `AdaptorSonucu`), `ortak.py`, kayıt defteri (`ADAPTORLER`, `adaptor_sec`, `hepsini_ara`) |
| `esle.py` | Tekilleştirme/birleştirme, sürüm ilişkisi (`iliskili`), filtreleme (`filtrele`), deterministik puanlama (`puanla`) |
| `politika.py` | L1–L14 sınıflandırması (`siniflandir`), `indirilebilir_mi`, `paylasim_uygun`, `graf_llm_uygun`, insan onayı (`onay_uygula`) |
| `jats.py` | JATS / TEI XML → yapılandırılmış Markdown; DTD/ENTITY (XXE) reddi, boyut/düğüm/derinlik sınırları |
| `indir.py` | `GuvenliIndirici`: aday sıralama, HTTPS + kara liste + SSRF denetimi, `.part` + Range, doğrulama, kopya/çakışma, `_red`, atomik `gelen/` teslimi |
| `rapor.py` | `rapor.md` (`md_rapor`), `durum.json` (`durum_uret`), `sonuclar.csv` (`csv_metni`, UTF-8 BOM), `durum_satiri`, `rapor_ozeti` |
| `kuyruk.py` | `kaynak_kuyrugu.jsonl` (`kuyruk_yaz`, `kuyruk_satiri`), eski 13 sütunlu CSV export'u (`eski_csv_export`) |
| `entegrasyon.py` | `kimlik_senkron` (`kimlikler.json`'a yalnız boş alan doldurma, yedekli), `manifest_onerisi` |
| `akis.py` | Orkestratör: `ara`, `topla`, `indir_job`, `devam`, `onayla`, `rapor`, `kaynaklar_bilgisi`, `temizle` |
| `mcp_araclari.py` | Ajan/MCP araç köprüsü (stdlib): `kaynak_ara`, `kaynak_topla`, `kaynak_durum`, `kaynak_listele`, `kaynak_onayla`, `kaynak_rapor`; stdio JSON satır döngüsü |
| `../kaynak_topla.py` | CLI (argparse): `ara`, `topla`, `indir`, `devam`, `onayla`, `rapor`, `kaynaklar`, `temizle` |

**Tekilleştirme (özet):** Sert kimlikler (DOI, arXiv sürüm kimliği, PMID, PMCID, ISBN) aynıysa
kayıtlar birleşir. Başlık benzerliği Jaccard ≥ 0,92 **ve** |yıl farkı| ≤ 1 ise (biri yoksa Jaccard ≥ 0,96)
birleşir. Farklı DOI'li preprint/yayın sürümleri birleşmez, `iliskili[]` ile bağlanır. `id =
slug(baslik) + "-" + (yıl veya "tarihsiz")`, en fazla 64 karakter; çakışmada `-2`, `-3`.

**Sıralama (deterministik):** `puan = 0.40×alaka + 0.20×acik_erisim + 0.15×atif + 0.10×guncellik +
0.10×tur_uyumu + 0.05×tam_metin_adayi`; eşitlikte `id` sözlük sırası; `puan` kayda yazılır.

---

## 2. Gereksinimler

- **Python 3.11+** (bu depoda `.venv\Scripts\python.exe`, Python 3.11.18).
- **Ek bağımlılık yoktur.** Yalnız standart kütüphane + `requirements.txt`'te zaten bulunan:
  - `certifi` — TLS kök sertifikaları (`ssl.create_default_context(cafile=certifi.where())`; doğrulama asla kapatılmaz),
  - `pypdf` — PDF doğrulama, sayfa sayısı, metin parmak izi (kopya denetimi).
  - `requests` gerekmez (HTTP `urllib.request` ile); Node.js gerekmez.
- **Ağ:** Yalnız HTTPS; yönlendirmeler elle izlenir (en fazla 5) ve her hedef yeniden denetlenir.
- **Disk:** İş klasörleri (`<kaynak_dir>/isler/`), `gelen/` teslim kutusu, `onbellek.sqlite`.
- Çalışma dizini: komutlar `knowledge_space/runtime` kökünden çalıştırılır (`scripts/kaynak_topla.py`).
  Windows'ta Türkçe çıktı için `PYTHONIOENCODING=utf-8` (veya `--json`) önerilir.

---

## 3. Hızlı başlangıç

```powershell
# 1) Önce ara (iş klasörü/rapor yazmaz; yalnız önizleme)
.\venv\Scripts\python.exe scripts\kaynak_topla.py ara "microplastics" --limit 5

# 2) Tam iş + açık dosyaları gelen/ kutusuna indir (P0 kaynakları varsayılan)
.\venv\Scripts\python.exe scripts\kaynak_topla.py topla "microplastics" --limit 10 --indir --indirme-limiti 3

# 3) Raporu JSON olarak al (ajan/otomasyon için)
.\venv\Scripts\python.exe scripts\kaynak_topla.py rapor --job microplastics-20261228-153000 --json

# 4) Kullanıcı/orkestratör: gelen/ kutusunu mevcut öğütücüyle işle (ayrı adım)
.\venv\Scripts\python.exe scripts\kovan_grind.py --space spaces/<petek> --inbox "D:\kovan\gelen" --once
```

`gelen` dizini `kaynaklar --json` → `ayarlar.gelen_dir` (ya da işin `is.json` → `ayarlar.gelen_dir`)
alanından okunur; varsayılan `<veri-kökü>/gelen`'dir.

---

## 4. CLI komutları ve örnekler

### 4.1 Ortak parametreler (`ara` ve `topla`)

| Parametre | Anlam | Not |
|---|---|---|
| `konu` | Arama konusu (konumsal) | Boşsa çıkış kodu 2 ("konu eksik") |
| `--kaynak a,b,c` | Virgülle adaptör adı | Varsayılan: 9 P0. `hepsi`/`all` = özel olmayan tüm adaptörler (`biorxiv` ve `hathitrust` hariç). Bilinmeyen ad → çıkış 2 |
| `--limit N` | Kaynak başına en fazla kayıt | 1–200'e kırpılır (varsayılan 10) |
| `--yil 2020` / `--yil 2015-2026` | Tek yıl veya aralık | `--yil-min` / `--yil-max` ile de verilebilir; min > max → hata |
| `--dil tr` | Tek dil kodu (ISO 639-1; ör. `tr`, `en`) | Kayıt `dil` alanına karşı yerel süzgeç; OpenAlex'te `language:<dil>` filtresi |
| `--tur article,book,preprint,...` | Tür listesi | `article, book, book_chapter, preprint, report, dataset, software, thesis` |
| `--oa` | Yalnız `acik_erisim=true` | Adaptör + yerel süzgeç |
| `--min-atif N` | En az atıf sayısı | Yerel süzgeç |
| `--es-anlamli "terim1,terim2"` | Ek arama ifadesi (tekrarlanabilir; virgülle çoklu) | Konuyla birlikte en fazla 8 ifade |
| `--eposta <adres>` | O koşu için iletişim e-postası | `ILETISIM_EPOSTASI` / `CROSSREF_MAILTO` yerine geçer |
| `--tarih-baslangic`, `--tarih-bitis` | bioRxiv/medRxiv tarih aralığı (YYYY-MM-DD) | `biorxiv` için zorunlu |
| `--biorxiv-sunucu biorxiv\|medrxiv` | bioRxiv/medRxiv seçimi | Varsayılan `biorxiv` |
| `--hathi-kimlik <id>` | HathiTrust kimliği (OCLC/ISBN/LCCN/HTID) | `hathitrust` için zorunlu |
| `--zenginlestirme-yok` | Unpaywall / IA metadata / Europe PMC XML adayı zenginleştirmesini kapatır | — |
| `--onbellek-yok` | HTTP önbelleğini kullanmaz (`onbellek.sqlite` açılmaz) | Bu koşuda kota sayacı da tutulmaz (kota yalnız önbellek açıkken `onbellek.sqlite`'a yazılır) |
| `--json` | stdout'a tek JSON nesnesi | Aşağıdaki şemaya bakın |

**Takma adlar (`--kaynak`):** `s2`/`semantic` → `semanticscholar`, `epmc`/`pmc` → `europepmc`,
`ia`/`internetarchive` → `archive`, `ol` → `openlibrary`, `gb`/`google` → `googlebooks`,
`gutenberg` → `gutendex`, `medrxiv` → `biorxiv`, `hathi` → `hathitrust`.

### 4.2 Komutlar

#### `ara "<konu>"` — yalnız ara (dosya yazmaz)

Arama + tekilleştirme + zenginleştirme + politika + sıralama. İş klasörü, sonuç dosyası veya rapor
**yazmaz**; yalnız ortak HTTP önbelleği/kota sayacı (`onbellek.sqlite`) güncellenebilir. `--kuru`
bayrağı yoktur (gerekmez).

```powershell
.\venv\Scripts\python.exe scripts\kaynak_topla.py ara "microplastics" --limit 10
.\venv\Scripts\python.exe scripts\kaynak_topla.py ara "yaw damper" --kaynak arxiv,europepmc --limit 5 --json
.\venv\Scripts\python.exe scripts\kaynak_topla.py ara "protein folding" --kaynak biorxiv --tarih-baslangic 2024-01-01 --tarih-bitis 2024-01-31 --limit 5
.\venv\Scripts\python.exe scripts\kaynak_topla.py ara "microplastics" --yil 2020-2026 --oa --tur article --dil en
.\venv\Scripts\python.exe scripts\kaynak_topla.py ara "insansız hava aracı" --es-anlamli "UAV,drones,unmanned aerial vehicle" --limit 10
```

#### `topla "<konu>"` — tam iş

İş klasörü açar (`<kaynak_dir>/isler/<job-id>` ya da `--cikti <dizin>`), arar, politikayı uygular,
`--indir` verildiyse uygun dosyaları `gelen/` kutusuna indirir ve tüm çıktıları yazar.

| Ek parametre | Anlam |
|---|---|
| `--indir` | Politikaya uygun (`acik` veya `kisisel`) kayıtların açık dosyalarını indirmeyi dener; `belirsiz` asla inmez |
| `--indirme-limiti N` | En fazla başarılı/mevcut dosya (varsayılan 10; **0 = sınırsız**) |
| `--cikti <dizin>` | İş klasörü (varsayılan `<kaynak_dir>/isler/<job-id>`) |
| `--petek <yol>` | İlgili KOVAN petek yolu (`is.json`'a yazılır; senkron/grind için) |
| `--yalniz-acik` | Yalnız `kosul=acik` kayıtları indir (`kisisel` ve `belirsiz` inmez) |
| `--ham-sakla` | XML→MD dönüşümünde ham XML'i iş klasöründe `ham/<id>.xml` altına sakla |
| `--kimlik-zorunlu` | PDF ilk sayfalarında başlık kelimeleri eşleşmezse reddet (`kimlik-uyumsuz`) |
| `--eski-csv <dosya> --kategori <K>` | Doğrulanmış PDF'leri eski 13 sütunlu `kaynak_listesi.csv` şemasına aktar (bkz. §10.3) |
| `--manifest-onerisi` | `manifest_onerisi.yaml` üret (append-only öneri; mevcut manifest değişmez) |
| `--petek-senkron` | `--petek` verildiyse `kimlikler.json`'da sha256 eşleşmesiyle boş alanları doldur (yedekli; bkz. §10.2) |
| `--grind` | İndirme bitince `kovan_grind.py --space <petek> --inbox <gelen> --once` alt sürecini çağır (`--petek` gerekir) |

```powershell
# 9 P0 kaynağıyla topla + 10 dosya indir
.\venv\Scripts\python.exe scripts\kaynak_topla.py topla "microplastics" `
  --kaynak openalex,crossref,arxiv,europepmc,doaj,openlibrary,archive,zenodo,datacite `
  --limit 30 --indir --indirme-limiti 10

# Yalnız açık (paylaşılabilir) dosyalar; iş klasörü özel dizinde; JSON çıktı
.\venv\Scripts\python.exe scripts\kaynak_topla.py topla "açık erişimli makale" --kaynak arxiv,europepmc `
  --limit 5 --indir --indirme-limiti 2 --yalniz-acik --cikti D:\tmp\kaynak_is --json

# P1 kaynakları dahil (özel adaptörler hariç)
.\venv\Scripts\python.exe scripts\kaynak_topla.py topla "microplastics" --kaynak hepsi --limit 10 --json

# KOVAN peteğine senkron + manifest önerisi (indirme yok; iş klasörü ve raporlar yazılır)
.\venv\Scripts\python.exe scripts\kaynak_topla.py topla "microplastics" --petek spaces/<petek> --petek-senkron --manifest-onerisi

# Eski CSV export (yalnız doğrulanmış PDF'ler; geçerli kategori gerekir)
.\venv\Scripts\python.exe scripts\kaynak_topla.py topla "microplastics" --indir --eski-csv D:\tmp\kaynak_listesi_export.csv `
  --kategori "Kontrol, optimizasyon ve MPC"
```

#### `indir --job <id>` — kalan indirmeleri yap

```powershell
.\venv\Scripts\python.exe scripts\kaynak_topla.py indir --job microplastics-20261228-153000 --indirme-limiti 5
.\venv\Scripts\python.exe scripts\kaynak_topla.py indir --job microplastics-20261228-153000 --id 10-1000-kovan-2022-001 --json
.\venv\Scripts\python.exe scripts\kaynak_topla.py indir --job microplastics-20261228-153000 --yalniz-acik
```

`--id` yalnız verilen kaydı zorlar (daha önce `elle`/`planlandi` olmuş olsa bile yeniden denenir).
`--id` yoksa `durum` alanı `dogrulandi`, `mevcut`, `kopya`, `elle`, `planlandi` olan kayıtlar atlanır;
hiç denenmemiş veya geçici nedenle `basarisiz` kalanlar denenir. İş kilitliyse (`.kilit`) hata verir.

#### `devam --job <id>` — yarım kalan işi sürdür

`indir` ile aynı motoru çağırır (arama tekrar API'ye gitmez; `sonuclar.jsonl` + `is.json` kullanılır).

```powershell
.\venv\Scripts\python.exe scripts\kaynak_topla.py devam --job microplastics-20261228-153000
```

#### `onayla --job <id> --id <rid> --kosul kisisel|acik|reddet --not "gerekçe"` — insan onayı

- Gerekçe (`--not`) her durumda zorunludur.
- `--kosul acik` için http(s) **`--kanit-url`** (lisans kanıtı) zorunludur; kara listedeki URL reddedilir.
- `--kosul reddet` kaydı `kosul=belirsiz`, `hukuki_durum=reddedildi` yapar (inmez).
- `--indir` verilirse onaydan sonra yalnız o kayıt indirilmeyi denenir (`kisisel` onayı `--yalniz-acik`
  işinde bile iner).
- Karar `onay_notlari.jsonl` günlüğüne yazılır; `sonuclar.jsonl`, `rapor.md`, `durum.json` vb. yenilenir.
- `politika_disi` (kara liste) kayıtlar onaylanamaz.

```powershell
# Kisisel kullanım onayı (yazar sitesi vb.)
.\venv\Scripts\python.exe scripts\kaynak_topla.py onayla --job microplastics-20261228-153000 `
  --id bronze-open-access-notes-2021 --kosul kisisel --not "yazar sitesi, kisisel kullanim" --indir

# Acik onayı: lisans kanıt URL'si zorunlu
.\venv\Scripts\python.exe scripts\kaynak_topla.py onayla --job microplastics-20261228-153000 `
  --id ornek-kayit-2020 --kosul acik --not "yayinci sayfasi CC BY 4.0" `
  --kanit-url https://creativecommons.org/licenses/by/4.0/ --indir

# Reddet
.\venv\Scripts\python.exe scripts\kaynak_topla.py onayla --job microplastics-20261228-153000 `
  --id ornek-kayit-2020 --kosul reddet --not "lisans kaniti yok"
```

#### `rapor --job <id>` — raporları yeniden üret

`rapor.md`, `durum.json`, `sonuclar.csv`, `sonuclar.jsonl`, `kaynak_kuyrugu.jsonl`,
`onay_bekleyen.jsonl`, `indirilenler.json` ve `is.json` mevcut durumdan yeniden yazılır.

```powershell
.\venv\Scripts\python.exe scripts\kaynak_topla.py rapor --job microplastics-20261228-153000 --json
```

#### `kaynaklar` — kayıtlı adaptörler, ayarlar (özet), kota

```powershell
.\venv\Scripts\python.exe scripts\kaynak_topla.py kaynaklar
.\venv\Scripts\python.exe scripts\kaynak_topla.py kaynaklar --json
```

Çıktı: 16 adaptör (anahtar, ad, öncelik, özel, kaynak_url, açıklama, `varsayilan`), `ayarlar`
(`genel_bakis`: yollar, anahtar var/yok bayrakları, limitler — **sır değerleri yok**), `kota`
(bugünkü çağrı sayıları ve tahmini USD; `onbellek.sqlite` varsa).

#### `temizle` — sahipsiz `.part` artıkları / eski iş klasörleri

```powershell
.\venv\Scripts\python.exe scripts\kaynak_topla.py temizle --part --eski-gun 7
.\venv\Scripts\python.exe scripts\kaynak_topla.py temizle --isler --eski-gun 14
```

`--part` (varsayılan): `gelen/*.part` içinden `--eski-gun`'den eski olanları siler. `--isler`:
`<kaynak_dir>/isler/` altında `--eski-gun`'den eski ve `.kilit` dosyası olmayan iş klasörlerini
silerek temizler. Kabul edilmiş dosyalara (`gelen/<id>.*`) dokunmaz.

### 4.3 `--json` çıktıları ve çıkış kodları

`ara --json`:

```json
{"tamam": true, "sorgu": "microplastics",
 "kaynaklar": [{"anahtar": "openalex", "ad": "OpenAlex", "tamam": false, "getirilen": 0, "ham": 0,
                "toplam": null, "toplam_eslesme": null, "sure_ms": 412, "hata": "HTTP 429: ...",
                "ipucu": "OpenAlex anahtarsız ortak günlük kota bitti (429); OPENALEX_API_KEY ayarla ...", "kota": null}],
 "sayaclar": {"ham": 30, "tekil": 24, "acik": 9, "kisisel": 5, "belirsiz": 10},
 "kayitlar": [{"id": "...", "baslik": "...", "yazarlar": ["..."], "yil": 2022, "tur": "article", "doi": "...",
               "lisans": "CC BY 4.0", "kosul": "acik", "hukuki_durum": "acik_erisim", "acik_erisim": true,
               "kaynaklar": ["openalex", "crossref"], "dosya_sayisi": 1, "dosya": null, "durum": null}],
 "toplam_tekil": 24, "uyarilar": ["..."], "sure_ms": 2740}
```

`kayitlar` yalnız **ilk 20** özettir; tam liste `topla` iş klasöründeki `sonuclar.jsonl`'dadır.

`topla --json`: `tamam, job_id, is_dir, sorgu, kaynaklar (durum satırları), sayaclar (ham, tekil,
acik, kisisel, belirsiz, indirilen, red), ciktilar (jsonl, csv, rapor, durum, kuyruk, indirilenler,
onay_bekleyen), uyarilar, kayitlar (ilk 20 özet)`.

**Çıkış kodları (`kaynak_topla.py`):**

| Kod | Anlam |
|---|---|
| `0` | Koşu tamamlandı (kayıt bazında `basarisiz`/`elle`/red olabilir; sayılar raporda) |
| `2` | Argüman/ayar/şema hatası: boş konu, bilinmeyen kaynak, geçersiz yıl/kategori, kilitli iş, onay hatası |
| `1` | Beklenmeyen iç hata (`Beklenmeyen hata: Türkçe: mesaj`, sırlar maskeli) |
| `130` | Ctrl+C (`Kesildi.`) |

### 4.4 Bu sürümde CLI'da bulunmayan bayraklar

Plan metninde geçen `--kuru`, `--llm-genislet`, `--cikti-koku`, `--yeniden-dene` gibi bayraklar
**bu sürümde yoktur** (argparse "unrecognized arguments" hatası verir). `ara` zaten
iş klasörü/rapor yazmaz; arama ifadeleri `--es-anlamli` ile verilir; iş kökü `KOVAN_KAYNAK_DIR`
ortam değişkeniyle değişir. Planlanan ama kodda olmayan diğer öğeler için §14'e bakın.

---

## 5. Ortam değişkenleri

Değişkenler **süreç ortamından (`os.environ`)** okunur (öncelik: açık parametre > ortam değişkeni >
kod varsayılanı). `kaynak_topla.py` ve `kaynak_toplama` paketi `.env` dosyasını **kendiliğinden
yüklemez**; `.env.example`'daki adları kullanarak değişkenleri kabuk/oturum ortamına aktarın
(anahtarları komut satırına yazmayın, sohbete/loga koymayın).

| Değişken | Anlam | Varsayılan / not |
|---|---|---|
| `KOVAN_SPACES_DIR` | Petekler dizini (`kovan_paths.spaces_dir`) | `<runtime>/spaces`; veri kökü bu dizinin **çözümlenmiş** üst dizinidir (bu makinede `D:\kovan`) |
| `KOVAN_GELEN_DIR` | `gelen/` teslim kutusu | `<veri-kökü>/gelen` |
| `KOVAN_KAYNAK_DIR` | Kaynak toplama iş/önbellek kökü | `<veri-kökü>/kaynak_toplama` |
| `ILETISIM_EPOSTASI` | Polite pool + Unpaywall e-postası (`mailto`/`email`) | boş; yoksa `durum.json`'a uyarı yazılır, Unpaywall atlanır |
| `CROSSREF_MAILTO` | `ILETISIM_EPOSTASI` yoksa kullanılan yedek e-posta | boş |
| `OPENALEX_API_KEY` | OpenAlex anahtarı (`Authorization: Bearer`; `content_urls` indirmesinde `api_key` parametresi) | boş (anahtarsız paylaşımlı kota → 429 olası) |
| `S2_API_KEY` / `SEMANTIC_SCHOLAR_API_KEY` | Semantic Scholar anahtarı (`x-api-key` başlığı) | boş (anonim sık 429) |
| `CORE_API_KEY` | CORE anahtarı (`Authorization: Bearer`) | boş (yoksa CORE adaptörü ağa çıkmadan `CORE_API_KEY yok` der) |
| `GOOGLE_BOOKS_API_KEY` | Google Books anahtarı (`key` sorgu parametresi) | boş (anahtarsız ortak kota çabuk dolar) |
| `NCBI_API_KEY` | NCBI E-utilities anahtarı (`api_key` parametresi; 3 → 10 istek/sn) | boş |
| `KOVAN_KAYNAK_GUNLUK_BUTCE_USD` | `Ayarlar.openalex_gunluk_usd` (OpenAlex günlük bütçe **ayarı**) | `0.80`; bu sürümde otomatik durdurma/kesinti uygulanmaz, yalnız ayar özetinde görünür |
| `KOVAN_KAYNAK_ISCI` | Eşzamanlı adaptör işçisi (farklı hostlar paralel) | `4` (en az 1) |
| `KOVAN_KAYNAK_ZAMAN_ASIMI` | Arama zaman aşımı (sn) | `25` (en az 5); adaptörler ayrıca kendi üst sınırını uygular |
| `KOVAN_KAYNAK_MAKS_PDF_MB` | PDF boyut sınırı (MB) | `500` (en az 1) |
| `KOVAN_KAYNAK_MAKS_DIGER_MB` | EPUB/XML/TXT vb. boyut sınırı (MB) | `100` (en az 1) |
| `KOVAN_KAYNAK_ONBELLEK` | `0`/`false`/`hayir`/`no`/`kapali` → HTTP önbelleği kapalı | açık (`1`) |
| `KOVAN_KAYNAK_YEREL_TEST` | `1` → indiricide yalnız `127.0.0.1`/`localhost`/`::1` hedeflerine izin (test amaçlı; kara listeyi/HTTPS şartını gevşetmez) | kapalı; üretimde kullanmayın |
| `KOVAN_MCP_ONAY` | `1` → MCP `kaynak_onayla` aracı açık | kapalı; açık değilse araç `ValueError("MCP onay kapalı: KOVAN_MCP_ONAY=1 gerekir")` verir |
| `KOVAN_CANLI_TEST` | `1` → `tests/test_kaynak_canli.py` canlı smoke testleri çalışır | kapalı (varsayılan test koşusunda atlanır; ağa çıkmaz) |

> `kaynak_toplama/ayarlar.json` ve `<kaynak_dir>/kara_liste.json` bu sürümde CLI tarafından
> **otomatik okunmaz**. Kara listesi genişletmesi `kara_liste` fonksiyonlarına `ek_yol` / `ek_kara_liste`
> parametresi verilerek programatik olarak kullanılabilir.

---

## 6. Depolama düzeni ve çıktı dosyaları

### 6.1 Dizin ağacı

```
<veri-kökü>/
├── gelen/                                  # ORTAK TESLİM KUTUSU (KOVAN_GELEN_DIR)
│   ├── <id>.pdf | <id>.epub | <id>.txt | <id>.md
│   ├── <id>.part                           # yarım indirme (atomik teslimden önce; grinder görmez)
│   └── _red/                               # reddedilenler: <id>__<neden>.<uzantı> (grinder "_" klasörünü atlar)
├── kaynak_toplama/                         # KOVAN_KAYNAK_DIR
│   ├── isler/<job-id>/
│   │   ├── is.json                         # parametreler, aşamalar, sayaçlar, ayarlar, çıktı yolları
│   │   ├── sonuclar.jsonl                  # kanonik Kayit satırları (tekilleştirilmiş, politika uygulanmış)
│   │   ├── sonuclar.csv                    # UTF-8 BOM, CRLF, 21 sütun
│   │   ├── rapor.md                        # insan-okunur rapor
│   │   ├── durum.json                      # makine-okunur durum/istatistik/red özeti
│   │   ├── kaynak_kuyrugu.jsonl            # indirme durumu olan kayıtlar (kuyruk satırı şeması)
│   │   ├── indirilenler.json               # indirme denemeleri (sonuç listesi)
│   │   ├── onay_bekleyen.jsonl             # kosul=belirsiz kayıtlar (politika_disi hariç)
│   │   ├── onay_notlari.jsonl              # (onayla sonrası) insan onayı günlüğü
│   │   ├── manifest_onerisi.yaml           # (--manifest-onerisi) append-only öneri
│   │   └── ham/<id>.xml                    # (--ham-sakla) XML→MD dönüşümünde ham XML
│   ├── onbellek.sqlite                     # HTTP önbelleği + kota tablosu (kota_gunluk)
│   └── (çalışma sırasında isler/<job-id>/.kilit)
└── spaces/<petek>/...                      # motor buraya doğrudan yazmaz (yalnız --petek-senkron ile kimlikler.json)
```

`job-id` = `<slug(konu, 40)>-<YYYYMMDD-HHMMSS>`; aynı saniyede çakışmada `-2`, `-3`… `.kilit`
dosyası yalnız `topla` sürerken vardır (PID + zaman); `indir`/`devam` kilitli işte hata verir.

### 6.2 `is.json`

`surum`, `job_id`, `olusturuldu`, `guncellendi`, `durum` (`arama` → `indirme`/`rapor` → `bitti`),
`asamalar` (`arama`, `tekillestirme`, `zenginlestirme`, `politika`, `indirme`, `rapor`),
`parametreler` (`sorgu`, `kaynaklar`, `limit`, `yil_min`, `yil_max`, `dil`, `turler`, `oa_only`,
`min_atif`, `ifadeler`, `indir`, `indirme_limiti`, `kisisel_dahil`, `ham_sakla`, `kimlik_zorunlu`,
`petek`, `cikti`), `kaynak_durumlari[]`, `ham_kayit`, `sayaclar` (`ham`, `tekil`, `acik`, `kisisel`,
`belirsiz`, `indirilen`, `red`), `durum_sayaclari`, `ayarlar` (`gelen_dir`, `kaynak_dir`),
`ciktilar`, `uyarilar`; isteğe bağlı `eski_csv`, `kimlik_senkron`, `grind`.

### 6.3 Kanonik kayıt — `Kayit` (`sonuclar.jsonl`)

| Alan | Tip | Anlam |
|---|---|---|
| `id` | str | `slug(baslik)-yıl` (veya `-tarihsiz`), ≤ 64 kar, `ID_DESENI`'ne uygun; dosya adı kökü |
| `baslik` | str | Başlık (en fazla 500 kar, tek satır) |
| `yazarlar` | list[str] | En fazla 50 yazar |
| `yil` | int \| null | Yayın yılı |
| `tur` | str \| null | `article`, `book`, `book_chapter`, `preprint`, `dataset`, `software`, `report`, `thesis`, `standard`, `text`, `image`, `other` |
| `dergi_yayinci` | str \| null | Dergi/yayıncı |
| `dil` | str \| null | Dil kodu/kodu listesi |
| `ozet` | str \| null | Özet (en fazla 4000 kar, HTML/JATS etiketleri temizlenmiş) |
| `anahtar_kelimeler` | list[str] | En fazla 30 |
| `atif_sayisi` | int \| null | Atıf sayısı |
| `doi` | str \| null | Normalize DOI (küçük harf, `10.` ile başlar) |
| `dis_kimlikler` | dict | `pmid`, `pmcid`, `arxiv`, `openalex`, `semanticscholar`, `isbn[]`, `ia[]`, `gutenberg`, `googlebooks`, `hathitrust[]`, `oclc[]` … |
| `url` | str \| null | Kanonik bağlantı (DOI/iniş sayfası) |
| `url_inis` | str \| null | İniş sayfası |
| `acik_erisim` | bool \| null | Açık erişim işareti (`null` = bilinmiyor) |
| `acik_erisim_durumu` | str \| null | `gold`, `green`, `hybrid`, `bronze`, `closed` (kaynağa göre) |
| `lisans` | dict | `ifade`, `spdx`, `url`, `kaynak`; politika bayrakları `ticari_izni`, `turev_izni`, `atif_gerekli`; onayda `onay{kosul, not, kanit_url, zaman}`; çakışmada `cakisma: true`, `ifade="çoklu: ..."` |
| `kosul` | str | `acik` \| `kisisel` \| `belirsiz` |
| `hukuki_durum` | str | `acik_erisim`, `kamu_mali`, `acik_erisim_lisanssiz`, `telifli_serbest_erisim`, `lisans_kisitli`, `onizleme`, `odunc_kisitli`, `abonelik_gerekli`, `bilinmiyor`, `politika_disi`, `reddedildi` |
| `kaynaklar` | list[str] | Kaydı getiren adaptörler (ör. `["openalex", "crossref"]`) |
| `dosyalar` | list[dict] | Aday dosyalar: `url`, `bicim` (`pdf`, `xml-jats`, `xml-tei`, `epub`, `txt`, …), `saglayici`, `acik`, `boyut`, `auth`, `dogrulandi` |
| `dosya` | dict \| null | Teslim edilen dosya: `ad`, `bicim`, `boyut`, `sayfa`, `sha256`, `yol` (`gelen/<ad>`), `kaynak_url`, `indirilme_zamani` |
| `kanit` | list[dict] | En fazla 30: `{alan, deger, kaynak, url}` |
| `sorgu` | str \| null | Kaydı getiren arama ifadesi |
| `job_id` | str \| null | İş kimliği |
| `getirilme_zamani` | str | ISO zaman damgası |
| `notlar` | str | Not/uyarı (ör. `ebook_access=...`, `haklar: ...`, `lisans çelişkisi`) |
| `iliskili` | list[dict] | Sürüm ilişkileri (`{tur, id}`) |
| `erisim_ipucu` | str \| null | Politika ipucu (`odunc`, `onizleme`, `kamu_mali`, `hukumet`, `arxiv`, `abonelik`, `bronze`, `lisanssiz_serbest`, …) |
| `durum` | str \| null | İndirme durumu: `null` (denenmedi), `dogrulandi`, `mevcut`, `planlandi`, `basarisiz`, `elle`, `kopya` |
| `puan` | float \| null | Deterministik sıralama puanı (0–1) |

> Dış metinler (başlık/özet/URL) veridir; `Kayit` normalizasyonu başlığı tek satıra indirger ve
> URL'lerdeki `api_key`, `key`, `token`, `secret`, `password` gibi sorgu parametrelerini `***` yapar.

### 6.4 `durum.json`

```json
{"sorgu": "microplastics", "job_id": "microplastics-20261228-153000", "tarih": "2026-12-28T15:31:12+03:00",
 "surum": "1.0", "parametreler": {"limit": 10, "kaynaklar": ["openalex", "..."], "...": "..."},
 "kaynak_sayisi": 9,
 "kaynaklar": [{"anahtar": "openalex", "ad": "OpenAlex", "tamam": false, "getirilen": 0, "ham": 0,
                "toplam": null, "toplam_eslesme": null, "sure_ms": 412, "hata": "HTTP 429: ...",
                "ipucu": "OPENALEX_API_KEY ayarla ...", "kota": null}],
 "ham_kayit": 60, "tekil_kayit": 44, "acik_erisim": 18,
 "kosul_dagilimi": {"acik": 18, "kisisel": 9, "belirsiz": 17},
 "indirilen_dosya": 6, "red_sayilari": {"lisans-bilinmiyor": 12, "403": 1, "boyut": 1},
 "uyarilar": ["ILETISIM_EPOSTASI yok: polite pool ve Unpaywall zenginleştirmesi sınırlı/atlanır."]}
```

`indirilen_dosya`: `durum` alanı `dogrulandi` veya `mevcut` olan indirme sonucu sayısı.
`red_sayilari`: başarılı sayılmayan ve `neden` alanı dolu indirme sonuçlarının neden bazında sayımı
(`lisans-bilinmiyor`, `dosya-yok`, `403`, `boyut`, `kopya`, `cakisma`, `pdf-degil`, …).

### 6.5 `rapor.md`

`md_rapor` bölümleri: başlık + job/tarih/parametreler; **Sağlayıcı durumu** tablosu (Kaynak |
İstenen | Getirilen | Toplam eşleşme | Süre (ms) | Durum — hata + ipucu); **Sayılar**; (indirme
varsa) **İndirme sonuçları** tablosu; (varsa) **Onay bekleyenler**; **Kayıtlar** (ilk 60 kayıt:
başlık, id, kaynaklar, puan, yazarlar, meta, dergi, DOI, bağlantı, lisans, koşul, dosya/adaylar,
özet); **Erişilemeyenler ve yasal yollar**; **Uyarılar ve sınırlar**. Tablo hücrelerinde `|` ve
satır sonları temizlenir. Metin sütunları `_hucre` ile tek satıra indirgenir.

### 6.6 `sonuclar.csv`

UTF-8 **BOM**'lu, CRLF satır sonlu, 21 sütun (Excel uyumlu):

`kaynaklar, baslik, yazarlar, yil, tur, dergi_yayinci, doi, url, pdf_url, xml_url, metin_url,
epub_url, acik_erisim, lisans, dil, atif_sayisi, anahtar_kelimeler, ozet, kosul, hukuki_durum, id`

`acik_erisim`: `evet`/`hayir`/boş; `yazarlar`, `kaynaklar`, `anahtar_kelimeler` `; ` ile ayrılır;
`pdf_url`/`xml_url`/`metin_url`/`epub_url` ilk açık adayın (maskeli) URL'sidir.

### 6.7 `kaynak_kuyrugu.jsonl`

İndirme durumu (`durum`) dolu olan kayıtlar için birer satır (`--indir` kullanılmadan koşulan
`topla` işlerinde dosya boştur; indirme denenince/planlanınca dolar). Alanlar (`KUYRUK_ALANLARI`):

`id, baslik, yazarlar, yil, tur, dergi_yayinci, dil, doi, url_kaynak, url_kanonik, lisans, kosul,
hukuki_durum, durum, sha256, sayfa, dosya_adi, bicim, boyut, kaynak_saglayici, kaynaklar, job_id,
indirilme_zamani, eser_slug, not`

- `durum`: `dogrulandi` | `mevcut` | `basarisiz` | `elle` | `kopya` | `planlandi` (`Kayit.durum` boşsa `planlandi`).
- `lisans`: lisans ifadesi (yoksa spdx).
- `url_kaynak`: indirilen dosyanın kaynak URL'si (yoksa ilk açık aday).
- `dosya_adi`: `gelen/` içindeki ad (yoksa `null`).
- `sha256`, `sayfa`, `bicim`, `boyut`: yalnız doğrulanmış/mevcut dosyada dolu.

### 6.8 `indirilenler.json`, `onay_bekleyen.jsonl`, `onay_notlari.jsonl`

- **`indirilenler.json`**: indirme denemeleri listesi (kayıt başına son sonuç):
  `{id, baslik, durum, neden, not, dosya_adi?, bicim?, kaynak_bicim?, boyut?, sayfa?, sha256?,
  kaynak_url?, red_yolu?, kimlik_uyumu?, zaman}`.
- **`onay_bekleyen.jsonl`**: `kosul=belirsiz` ve `hukuki_durum != politika_disi` olan kayıtlar:
  `{id, baslik, yil, doi, url, kaynaklar, neden (=hukuki_durum), oneri ("kisisel" veya null), kanit (ilk 6)}`.
  `reddet` ile reddedilen kayıt `kosul=belirsiz, hukuki_durum=reddedildi` olarak burada kalır.
- **`onay_notlari.jsonl`** (`onayla` sonrası): `{id, eski_kosul, yeni_kosul, not, kanit_url, zaman}`.

### 6.9 `gelen/`, doğrulama ve `_red` adlandırması

- Hedef: `gelen/<id>.<uzantı>` (`pdf`, `epub`, `txt`, `md`). Geçici dosya `gelen/<id>.part`;
  tamamlanmış dosya `os.replace` ile atomik taşınır. `gelen/` altında klasör açılmaz (istisna: `_red/`).
- Yalnız **HTTPS**; kara liste + özel/loopback/link-local IP denetimi; yönlendirmeler elle izlenir
  (en fazla 5) ve her hedef yeniden denetlenir. `401/403/451` → tekrar yok, kayıt `elle`.
  `404/410/400/405/422` → kalıcı `basarisiz`. `408/425/429/5xx`/zaman aşımı/kopma → sınırlı retry.
- `.part` + `Range` ile sürdürme (`Accept-Encoding: identity`); sunucu 200 derse baştan, 416'da sıfırla.
- Boyut sınırı: PDF ≤ `KOVAN_KAYNAK_MAKS_PDF_MB` (500 MB), diğerleri ≤ `KOVAN_KAYNAK_MAKS_DIGER_MB`
  (100 MB); `Content-Length` veya akış sırasında denetlenir; aşımda `neden=boyut`, `.part` silinir.
- Doğrulama: **PDF** ilk 1024 baytta `%PDF-` + `pypdf` ile açılıyor + sayfa > 0 (+ başlık benzerliği
  uyarı; `--kimlik-zorunlu` ile ret); **EPUB** `PK` + `META-INF/container.xml` + zip-bomb sınırları
  (≤ 500 MB açık, ≤ 5000 üye, sıkıştırma oranı ≤ 100:1); **XML (JATS/TEI)** DTD/ENTITY yok, kök
  `article`/`TEI`, `jats.py` boş olmayan Markdown üretir → `gelen/<id>.md`, ham XML `ham/<id>.xml`
  (`--ham-sakla`); **TXT** UTF-8, HTML belirtisi yok, boş değil.
- Kopya denetimi: mevcut `gelen/` envanteriyle aynı SHA-256 ya da PDF metin parmak izi Jaccard ≥ 0,9
  → `kopya` + `_red/<id>__kopya-<diger>.<uzantı>`. Aynı `id` farklı içerikle varsa mevcut dosya
  korunur, yeni içerik `_red/<id>__cakisma-<shakisa8>.<uzantı>` olur (durum `kopya`, neden `cakisma`).
  Aynı içerik varsa → `mevcut` (yeniden yazılmaz).
- **`_red` adlandırması:** `gelen/_red/<id>__<neden>.<uzantı>`; aynı ad varsa `-2`, `-3` soneki.
  Silme yoktur. `_` ile başladığı için `kovan_grind.py` bu klasörü repo adayı saymaz.

| `neden` | Anlam | `_red` dosyası | Kayıt `durum` |
|---|---|---|---|
| `lisans-bilinmiyor`, `lisans-kisitli`, `abonelik`, `odunc`, `onizleme`, `reddedildi` | Politika indirmeye izin vermiyor | — (inmez) | `planlandi` |
| `politika-disi-alan-adi` | Kara liste / yönlendirme kara listeye | (yönlendirme sonrasıysa `_red/<id>__politika-disi-alan-adi.<uzantı>`) | `planlandi` |
| `http-desteklenmiyor` | `http://` aday (otomatik inmez) | — | `elle` |
| `401`, `403`, `451` | Site reddi; tekrar yok | — | `elle` |
| `400`, `404`, `405`, `410`, `422` | Kalıcı hata | — | `basarisiz` |
| `zaman-asimi`, `ag-hatasi`, `429`, `5xx` (denemeler bitti) | Geçici hata; `.part` korunur | — | `basarisiz` |
| `boyut` | Boyut sınırı aşıldı; `.part` silinir | — | `basarisiz` |
| `pdf-degil` | `%PDF-` yok | `<id>__pdf-degil.pdf` | `basarisiz` |
| `pdf-bozuk` | `pypdf` açamadı / sayfa yok | `<id>__pdf-bozuk.pdf` | `basarisiz` |
| `kimlik-uyumsuz` | `--kimlik-zorunlu` + başlık uyumu yok | `<id>__kimlik-uyumsuz.pdf` | `basarisiz` |
| `epub-bozuk`, `epub-zip-bomb` | EPUB doğrulanamadı | `<id>__<neden>.epub` | `basarisiz` |
| `xml-bozuk` | XML ayrıştırılamadı / DTD-ENTITY / kök yanlış / içerik yok | `<id>__xml-bozuk.xml` | `basarisiz` |
| `metin-degil` | TXT UTF-8 değil / HTML / boş | `<id>__metin-degil.txt` | `basarisiz` |
| `bicim-desteklenmiyor` | Desteklenmeyen aday biçimi | `<id>__bicim-desteklenmiyor.bin` | `basarisiz` |
| `kopya` | SHA veya Jaccard ≥ 0,9 | `<id>__kopya-<diger>.<uzantı>` | `kopya` |
| `cakisma` | Aynı `id` farklı içerik | `<id>__cakisma-<shakisa8>.<uzantı>` | `kopya` |
| `dosya-yok` | Açık dosya adayı yok | — | `planlandi` |
| `anahtar-yok` | OpenAlex içerik adayı ama `OPENALEX_API_KEY` yok | — | `planlandi` |

### 6.10 `onbellek.sqlite`

`<kaynak_dir>/onbellek.sqlite`: HTTP yanıt önbelleği (arama/adaptör yanıtları; anahtar = yöntem +
URL + Accept özeti; arama TTL 6 saat, Unpaywall 3 gün, HathiTrust 24 saat, IA metadata 3 gün) ve
`kota` tablosu (kaynak, gün (UTC), çağrı sayısı, tahmini USD — yalnız başarılı 2xx yanıtlarda).
Dosya silinebilir; `KOVAN_KAYNAK_ONBELLEK=0` veya `--onbellek-yok` ile bu koşu için devre dışı kalır
(o durumda kota sayacı da güncellenmez). Dosya yolları ve dosya indirmeleri önbelleğe alınmaz.

---

## 7. Politika: lisans → koşul (L1–L14)

`kosul` KOVAN'ın paylaşım sınıfıdır: **`acik`** → paylaşım paketi + graf/LLM; **`kisisel`** → varsayılan
olarak iner (`kisisel_dahil=True`), yalnız yerel kullanım, paylaşım/graf/LLM dışı (`--yalniz-acik` ile
indirilmez); **`belirsiz`** → otomatik **inmez**, onay kuyruğu.

| # | Lisans / durum kanıtı | `kosul` | `hukuki_durum` | Otomatik iner | Paylaşım / graf-LLM |
|---|---|---|---|---|---|
| L1 | CC0, Public Domain Mark, kamu malı (Gutenberg/ABD, Wikisource PD, HathiTrust Full view) | `acik` | `kamu_mali` | Evet | Evet / Evet |
| L2 | ABD federal hükümet eseri (`erisim_ipucu=hukumet/gov_public/abd_hukumet`) | `acik` | `kamu_mali` | Evet | Evet / Evet |
| L3 | CC BY, CC BY-SA | `acik` | `acik_erisim` | Evet | Evet / Evet |
| L4 | CC BY-NC, CC BY-NC-SA (`ticari_izni=false`) | `acik` | `acik_erisim` | Evet | Evet (ticari olmayan) / Evet |
| L5 | CC BY-ND, CC BY-NC-ND (`turev_izni=false`) | `belirsiz` | `lisans_kisitli` | **Hayır** | Hayır / Hayır |
| L6 | arXiv dağıtım lisansı (varsayılan, non-exclusive) veya CC (L3/L4); CC-ND ise L5 | `acik` | `acik_erisim` | Evet | Evet / Evet |
| L7 | Yayıncı OA + açık lisans (CC/PD) | L1–L5'e göre | `acik_erisim` | Lisans uygunsa | Lisans uygunsa |
| L8 | "Free to read" (bronze OA) / lisanssız serbest PDF | `kisisel` | `acik_erisim_lisanssiz` | Evet (kişisel) | **Hayır** / **Hayır** |
| L9 | Yazarın sitesindeki lisanssız PDF (all rights reserved) | `kisisel` | `telifli_serbest_erisim` | Evet (kişisel) | **Hayır** / **Hayır** |
| L10 | Ücretsiz ön izleme / kısmi görünüm (Google Books PARTIAL/SAMPLE, `onizleme`) | `belirsiz` | `onizleme` | **Hayır** | Hayır / Hayır |
| L11 | Internet Archive ödünç / printdisabled / DRM'li (`odunc`) | `belirsiz` | `odunc_kisitli` | **Hayır** | Hayır / Hayır |
| L12 | Abonelik/ücretli (yalnız kapalı erişim; OA yok) | (`belirsiz`) | `abonelik_gerekli` | **Hayır** | Hayır / Hayır |
| L13 | Lisans bilinmiyor / çelişkili / kaynak güvenilmez | `belirsiz` | `bilinmiyor` (çelişkide `lisans_kisitli`) | **Hayır** | Hayır / Hayır |
| L14 | Kara listedeki alan adı/kaynak | (`belirsiz`) | `politika_disi` | **Hayır + engel** (istek atılmaz) | Hayır / Hayır |

**Kodda uygulanış ayrıntıları:**

- **Lisans tanıma:** `lisans_analizleri(metin)`; CC ailesi (`by`, `by-sa`, `by-nc`, `by-nd`,
  `by-nc-sa`, `by-nc-nd`) ve kamu malı/CC0 (`publicdomain/zero|mark`, `cc0`, `pdm`, `public domain`,
  `kamu malı`). Sürüm yoksa `spdx` yine sürüm ekli üretilir (`CC-BY-4.0` gibi); ifade sadeleştirilir.
- **Tanınmayan lisans** (ör. "All rights reserved") → lisans analizi boş; kayıt `acik_erisim` true
  değilse L13 `belirsiz/bilinmiyor`.
- **Çoklu/çelişkili lisans:** tekilleştirmede farklı lisanslar birleşince `lisans.ifade="çoklu: ..."`,
  `cakisma=true` → politika `belirsiz/lisans_kisitli`, `notlar`a "lisans çelişkisi" eklenir.
- **Kara liste her şeyden önce gelir:** `url`, `url_inis` veya herhangi bir dosya adayı kara listedeyse
  `hukuki_durum=politika_disi`, `lisans.politika_disi_desen=<desen>`; indirici istek atmaz.
- **Onaylı kayıt korunur:** `lisans.onay` sözlüğü olan kayıt yeniden sınıflandırılmaz.
- **İndirme izni (`indirilebilir_mi`):** `acik` + (`acik_erisim` veya `kamu_mali`) → izinli;
  `kisisel` → `kisisel_dahil=True` ise izinli, değilse `yalniz-acik`; `belirsiz` → neden
  `lisans-kisitli` / `abonelik` / `odunc` / `onizleme` / `reddedildi` / `lisans-bilinmiyor`;
  `politika_disi` → `politika-disi-alan-adi`.
- **İnsan onayı (`onay_uygula`):** `kisisel` → `kosul=kisisel` (`hukuki_durum` bilinmiyor/lisanssız/
  önizleme/ödünç/lisans_kisitli/abonelik ise `telifli_serbest_erisim`); `acik` → http(s) `kanit_url`
  zorunlu, kara listede olamaz → `kosul=acik, hukuki_durum=acik_erisim`; `reddet` → `kosul=belirsiz,
  hukuki_durum=reddedildi`. Gerekçe boş olamaz; `politika_disi` kayıt onaylanamaz.
- **Paylaşım/LLM kapısı:** `paylasim_uygun` = `kosul == "acik"` ve `hukuki_durum` `acik_erisim` veya
  `kamu_mali`. `kisisel`/`belirsiz` kayıtlar paylaşım paketlerine ve graf/LLM bağlamına girmez
  (mevcut `space_pack`/`korpus_paketi`/`tasinabilir_paket` `acik` filtresi ve `kimlikler.json`
  `kullanim` alanı korunur).

---

## 8. Adaptörler ve zenginleştirme

### 8.1 Özet tablo (21 adaptör + Unpaywall)

> **Not (29 Ara 2026 — D29/S-2):** Varsayılan artık **tümü**: `--kaynak` verilmezse kayıtlı 21 adaptörün
> tamamı denenir (özel adaptörler `biorxiv`/`hathitrust` parametre yoksa ağa çıkmadan ipucu döner;
> `hepsi` = 21). Aşağıdaki tablo 16 temel adaptörü listeler; 5 yeni adaptör (`oapen_doab`, `wikisource`,
> `figshare`, `dryad`, `osf`) §17'dedir. Lisans etiketi bilgi amaçlıdır ([lisans_bilgi_karari.md](lisans_bilgi_karari.md)).

Ayrıntılı uç nokta/parametre/kota/ipucu bilgisi `kaynak_katalog.json`'dadır. `durum` alanları koda ve
plan notlarına dayanır; canlı doğrulama henüz yapılmadı (§12).

| Kaynak (`--kaynak`) | Öncelik | `durum` | Auth / ortam | Tam metin adayı | Kota / sınır notu |
|---|---|---|---|---|---|
| `openalex` | P0 | `rate_limited` | `OPENALEX_API_KEY` (önerilir; Bearer), `ILETISIM_EPOSTASI` (`mailto`) | `best_oa_location.pdf_url`; `content_urls.pdf` / `content_urls.grobid_xml` (anahtar ister) | Anahtarsız paylaşımlı kota → 429; ücretsiz 1 USD/gün; `per_page` 1–100 |
| `crossref` | P0 | `active` | `mailto` (polite pool) | `link[]` yalnız CC/PD lisanslı ve PDF ise | `rows` 1–100; zaman aşımı ≤ 30 sn |
| `arxiv` | P0 | `active` | — | `<link title="pdf">` | `max_results` 1–200; çoklu ifadede arama öncesi 3 sn bekleme |
| `europepmc` | P0 | `active` | — | `/{PMCID}/fullTextXML` (JATS → MD); `fullTextUrl` PDF (OA/F) | `pageSize` 1–100; XML bazen 500/timeout; PDF 403 olabilir |
| `doaj` | P0 | `active` | — | `link[]` `fulltext` + PDF | `pageSize` 1–100 |
| `openlibrary` | P0 | `active` | — | Doğrudan dosya yok; `ebook_access=public` + `ia` → IA metadata zenginleştirmesi | `limit` 1–100; `borrowable` → ödünç (inmez) |
| `archive` | P0 | `active` | — | `/metadata/<id>` → açık item'da PDF / TXT / EPUB | `rows` 1–100; ödünç/private dosyalar seçilmez |
| `zenodo` | P0 | `active` | — | `files[].links.self` (pdf/xml/epub/txt; `access_right=open`) | `size` 1–50; 15 sn; aralıklı 403/timeout |
| `datacite` | P0 | `active` | — | `contentUrl` `.pdf` ise | `page[size]` 1–100; 15 sn, tek deneme (yavaş) |
| `unpaywall` (zenginleştirici, `--kaynak` değil) | P0 | `key_required` | `ILETISIM_EPOSTASI` (`email` zorunlu) | `best_oa_location.url_for_pdf` + `oa_locations[]` (ilk 4) | DOI başına 1 istek; 3 gün önbellek |
| `pubmed` | P1 | `active` | `NCBI_API_KEY` (opsiyonel), `email` | Kendi indirmez; PMC kimliği varsa Europe PMC XML'e devreder | Anahtarsız 3 istek/sn, anahtarlı 10; `retmax` 1–100 |
| `core` | P1 | `key_required` | `CORE_API_KEY` (Bearer, zorunlu) | `downloadUrl` (http(s)) | Anahtarsız ağa çıkmaz: `CORE_API_KEY yok` |
| `semanticscholar` | P1 | `rate_limited` | `S2_API_KEY` (opsiyonel; `x-api-key`) | `openAccessPdf.url` | Anonim sık 429 (1 deneme); anahtarlı 3 deneme |
| `biorxiv` (özel) | P1 | `active` | — | `jatsxml` → xml-jats | Tarih aralığı zorunlu; en fazla 5 sayfa; `hepsi` dışında |
| `googlebooks` | P1 | `rate_limited` | `GOOGLE_BOOKS_API_KEY` (önerilir; `key`) | `ALL_PAGES` + `pdf/epub.isAvailable` + `downloadLink` | `maxResults` 1–40; anahtarsız ortak kota 429 |
| `gutendex` | P1 | `unverified` | — | `formats`: txt / epub / pdf | 12 sn; yavaş/timeout verebilir; canlı doğrulama bekliyor |
| `hathitrust` (özel) | P1 | `active` | — | **Yok** (yalnız künye; `Full view` olsa bile otomatik indirme yok) | Kimlikle künye (`--hathi-kimlik`); 24 saat önbellek; `hepsi` dışında |

**Kaynak seçimi (29 Ara 2026 — D29/S-2):** Varsayılan (kaynak verilmezse) **tüm adaptörler (21)** denenir;
P0/P1 yalnız öncelik sırasıdır. `--kaynak hepsi` de 21 adaptörü çalıştırır (özel `biorxiv`/`hathitrust`
parametresiz ağa çıkmadan ipucu döner). Daraltmak için `--kaynak <ad,...>` verin. (Eski davranış: varsayılan
9 P0 kaynağıydı, `hepsi` özel olmayan 14 adaptördü.)

### 8.2 Özel adaptörlerin kullanımı

```powershell
# bioRxiv / medRxiv: konu araması yok; tarih aralığındaki ön baskılar çekilir, sorgu kelimeleri başlık+özette yerelde süzülür
.\venv\Scripts\python.exe scripts\kaynak_topla.py ara "protein folding" --kaynak biorxiv --tarih-baslangic 2024-01-01 --tarih-bitis 2024-01-31 --limit 10
.\venv\Scripts\python.exe scripts\kaynak_topla.py ara "cancer therapy" --kaynak medrxiv --tarih-baslangic 2024-03-01 --tarih-bitis 2024-03-07 --biorxiv-sunucu medrxiv

# HathiTrust: yalnız kimlikle künye (OCLC / ISBN / LCCN / HTID); dosya indirilmez
.\venv\Scripts\python.exe scripts\kaynak_topla.py ara "herhangi bir konu" --kaynak hathitrust --hathi-kimlik 424023 --json
```

`biorxiv` tarih aralığı verilmezse `HATA: tarih aralığı yok` + ipucu döner; `hathitrust` kimlik
verilmezse `HATA: HathiTrust anahtar kelime araması yok` + ipucu döner (ikisi de ağa çıkmaz).

### 8.3 Zenginleştirme (`akis._zenginlestir`)

Her tekil kayıt için sırayla (yalnız eksikleri doldurur, idempotent; hata kaydı bozmaz):

1. **Unpaywall** — `doi` dolu ve `ILETISIM_EPOSTASI` (veya `--eposta`) varsa, kayıt zaten açık PDF'ye
   sahip değilse: `is_oa`/`oa_status`/`best_oa_location`/`oa_locations[]`, lisans boşsa `license`,
   dergi/yıl boşsa doldurulur (`lisans.upw=true` işareti).
2. **Internet Archive metadata** — `dis_kimlikler.ia` varsa ve kayıt açık/kamu malı ise:
   `/metadata/<id>` → PDF/TXT/EPUB adayları.
3. **Europe PMC XML adayı** — `dis_kimlikler.pmcid` varsa, XML adayı yoksa ve lisans tanınıyorsa
   (ND değilse): `fullTextXML` adayı eklenir.

`--zenginlestirme-yok` bu adımı tümüyle atlar (`is.json` → `asamalar.zenginlestirme = atlandi`).

### 8.4 JATS / TEI → Markdown (`jats.py`)

Europe PMC `fullTextXML` (kök `article`) veya OpenAlex `grobid_xml` (kök `TEI`) → Markdown: `# Başlık`,
`## Özet`, bölüm başlıkları (`##`–`######`), paragraflar, `[Tablo: ...]` / `[Şekil: ...]` altyazıları,
`## Kaynaklar` (en fazla 200 atıf). Güvenlik: DTD/ENTITY (`<!DOCTYPE`, `<!ENTITY`) reddedilir;
boyut ≤ 50 MB, düğüm ≤ 2.000.000, derinlik ≤ 200; yalnız stdlib `xml.etree`; ağ/çalıştırma yoktur.
Ayrıştırılamayan XML → `_red/<id>__xml-bozuk.xml`, neden `xml-bozuk`. Teslim `gelen/<id>.md`'dir;
ham XML `--ham-sakla` ile `isler/<job>/ham/<id>.xml` altına konur.

---

## 9. Ajan arayüzü (özet)

- **Sistem talimatı:** `templates/ajan/kaynak_ajani.md` (rol, değişmez kurallar, araç kataloğu, kaynak
  seçim ağacı, politika özeti, iş akışı, rapor şablonu, yasal erişim yolları, sık hatalar, 2 örnek oturum).
- **CLI + `--json`:** her komut ajanlar için JSON çıktısı verebilir (§4.3).
- **MCP / stdio araç köprüsü:** `scripts/kaynak_toplama/mcp_araclari.py` (stdlib; ek bağımlılık yok).

| Araç | Parametreler | Dönüş (özet) | Sınır |
|---|---|---|---|
| `kaynak_ara` | `konu`, `kaynaklar?`, `limit?` (1–50), `yil?` (`"2020"`, `"2015-2026"`, `(2015, 2026)`), `oa?` | `tamam, sorgu, kaynaklar[] (durum satırları), sayaclar, kayitlar[≤20], toplam_tekil, uyarilar, sure_ms` | Ağ; iş klasörü/çıktı yazmaz (motorun `onbellek.sqlite`'ı güncellenebilir) |
| `kaynak_topla` | `konu`, `kaynaklar?`, `limit?` (1–50), `indir?`, `indirme_limiti?` (1–20), `cikti?`, `petek?` | `tamam, job_id, is_dir, sorgu, kaynaklar[], sayaclar, ciktilar, uyarilar, kayitlar[≤20], toplam_tekil` | İş klasörü + `gelen/` yazar; politika geçerli; `--yalniz-acik` karşılığı yoktur (CLI kullanın) |
| `kaynak_durum` | `job` | `job_id, is_dir, durum, asamalar, parametreler, sayaclar, kaynaklar[], ham_kayit, tekil_kayit, acik_erisim, kosul_dagilimi, indirilen_dosya, red_sayilari, onay_bekleyen, uyarilar, ciktilar` | Salt okunur |
| `kaynak_listele` | `job`, `kosul?`, `durum?`, `limit?` (1–200) | Kayıt özetleri listesi (`id, baslik, yazarlar[:5], yil, tur, doi, lisans, kosul, hukuki_durum, acik_erisim, kaynaklar, puan, durum, dosya`) | Salt okunur; `durum` boş kayıtlar `planlandi` sayılır |
| `kaynak_onayla` | `job`, `id`, `kosul`, `not_` (JSON'da `not`), `kanit_url?`, `indir?` | `tamam, job_id, id, kosul, hukuki_durum, is_dir, indirme` | **Yalnız `KOVAN_MCP_ONAY=1`**; insan kararı; `acik` için kanıt URL zorunlu |
| `kaynak_rapor` | `job` | `tamam, job_id, is_dir, sayaclar, durum{...}, rapor_md` (ilk 6000 kar), `rapor_uzunluk, kirpildi, rapor_yolu` | `akis.rapor` ile dosyaları yeniden üretir; metni kısaltılmış döndürür |

**Stdio protokolü:** `python scripts/kaynak_toplama/mcp_araclari.py` — stdin'den satır başına
`{"arac": "kaynak_ara", "parametreler": {"konu": "microplastics", "limit": 5}}` okur; stdout'a
`{"sonuc": ...}` ya da `{"hata": "HataTuru: mesaj"}` yazar (hata sonrası döngü sürer; hata metinleri
maskelenir; sır döndürülmez). `--yardim` araç listesini ve imzaları basar; `--help`/`-h` aynı.
`kaynak_onayla` için JSON'da `"not"` anahtarı `not_` parametresine eşlenir. Doğrudan betik olarak
çalıştırma desteklenir (paket dizini `sys.path`'ten çıkarılır; stdlib `http` gölgelenmez).

---

## 10. KOVAN entegrasyonu

### 10.1 `gelen/` → `kovan_grind.py`

- Teslim sözleşmesi: `gelen/<id>.pdf|.epub|.txt|.md`. `_red/` ve `.part` `kovan_grind.py` tarafından
  işlenmez (alt çizgiyle başlayan klasör atlanır; `.part` desteklenen uzantı değildir).
- Öğütme ayrı adımdır (kullanıcı/orkestratör):

```powershell
.\venv\Scripts\python.exe scripts\kovan_grind.py --space spaces/<petek> --inbox "D:\kovan\gelen" --once
.\venv\Scripts\python.exe scripts\space_pack.py spaces/<petek>
.\venv\Scripts\python.exe scripts\space_explore.py spaces/<petek> books
.\venv\Scripts\python.exe scripts\korpus_paketi.py --space spaces/<petek> --dogrula   # yalnız acik eserler
```

- `--grind` bayrağı (`topla ... --petek spaces/<petek> --grind`) indirme bitince
  `kovan_grind.py --space <petek> --inbox <gelen_dir> --once` alt sürecini çağırır (çıktı `is.json` →
  `grind` alanına kısaltılmış yazılır; hata işi durdurmaz). Varsayılan kapalıdır.
- `gelen/` ortak klasörü hem `acik` hem `kisisel` dosyalar içerebilir; paylaşım yalnız paket
  katmanında `acik` filtresiyle yapılır. **`gelen/` yedeği/dağıtımı yapılmamalıdır.**

### 10.2 `kimlikler.json` senkronu ve manifest önerisi

- **`--petek-senkron`** (`--petek` ile birlikte): `kaynak_kuyrugu` satırlarının `sha256`'sı ile
  `<petek>/kimlikler.json` içindeki `eserler[*].sha256` eşleştirilir; **yalnız boş alanlar** doldurulur:
  `kullanim` (boşsa `kosul`: `acik|kisisel|belirsiz`), `kaynak_adresi` (boşsa `url_kaynak`), `baslik`,
  `yil`. Değişiklik varsa `kimlikler.json.bak-<YYYYMMDD-HHMMSS>` yedeği alınır, dosya atomik yazılır.
  `kimlikler.json` yoksa/bozuksa hiçbir şey yazılmaz (`is.json` → `kimlik_senkron` özeti: `tamam`,
  `guncellenen`, `eslesmeyen`, `atlanan`, `yedek`, `neden`). Mevcut `dogrulandi`/`insan-baksin`
  kararları ezilmez.
- **`--manifest-onerisi`**: `manifest_onerisi.yaml` üretir (`file`, `title`, `author`, `year`, `type`,
  `language`, `trust: 3`, `notes`); yalnız `durum` `dogrulandi|mevcut` ve `dosya_adi` dolu satırlar.
  Append-only **öneridir**; mevcut `sources/manifest.yaml` otomatik değiştirilmez.
- Petek içine yazan tek istisna açık `--petek-senkron` bayrağıdır; motor başka türlü `spaces/` altına yazmaz.

### 10.3 Eski CSV export (`--eski-csv <dosya> --kategori <K>`)

Doğrulanmış **PDF** kayıtlarını mevcut `kaynak_listesi.csv` şemasına (13 sütun) aktarır; yeni motor
`kaynak_listesi.csv`'yi kendiliğinden **yazmaz**. `kategori` zorunludur ve `kaynak_veri.KATEGORILER`
içinden biri olmalıdır:

`Uçuş dinamiği, aerodinamik ve sistem tanılama` · `Kontrol, optimizasyon ve MPC` ·
`Kestirim, navigasyon ve robotik` · `Döner kanat, İHA ve güdüm` · `FAA ve sistem mühendisliği` · `elle`

Eşleme: `id`←`id`; `kategori`←parametre; `baslik`←`baslik` (≤300); `yazar`←ilk 3 yazar `, ` + ` vd.`;
`url`←dosyanın kaynak URL'si (maskeli `***` içeriyorsa kanonik `url`; benzersizlik: aynı URL ikinci kez
yazılmaz); `beklenen_sayfa`←`sayfa`; `oncelik`←`1`; `kosul`←`kosul`; `durum`←`dogrulandi`;
`sha256`, `sayfa`, `dosya_adi`; `not`←"kaynak toplama (job ...); lisans: ...". Yalnız `durum`
`dogrulandi|mevcut`, `bicim=pdf`, `sha256`/`sayfa`/`dosya_adi` dolu, `ID_DESENI`'ne uyan kayıtlar
girer; satırlar `kaynak_veri.kuyruk_dogrula` ile doğrulanır, hata olursa `is.json` uyarısına yazılır
ve dosya yazılmaz. Dışa aktarılan dosya 13 sütunlu eski şemayla uyumludur; ancak `pdf_bul_ve_indir.py`
normal koşuda yalnız `durum=planlandi` satırlarını işlediğinden, `durum=dogrulandi` olan bu satırları
yeniden indirmez (şema/arşiv uyumluluğu; onaylı liste indiricisi ayrı akış olarak kalır).

### 10.4 Collecting (`scripts/toplama.py`) ile farkı

KOVAN'da iki ayrı toplama yolu vardır; birbirinin yerine geçmez:

| Konu | Collecting (`scripts/toplama.py`) | Kaynak Toplama (`scripts/kaynak_topla.py` + `kaynak_toplama/`) |
|---|---|---|
| Amaç | Petek içinde bir soruyu alt konulara ayırıp kitaplığı beslemek | Konudan çok kaynaklı keşif, politika, doğrulanmış açık tam metin ve rapor üretmek |
| Arayüz | Panel (Collecting görünümü) / `Toplama` sınıfı; LLM ile konu-anahtar kelime ayrımı | CLI (`ara/topla/indir/devam/onayla/rapor/kaynaklar/temizle`), `--json`, MCP araçları |
| Kaynaklar | NASA NTRS, arXiv, HAL, Zenodo, Internet Archive (5 kaynak; açık API'ler) | 16 adaptör (9 P0 + 7 P1) + Unpaywall zenginleştirmesi + JATS/TEI→MD |
| Durum / dosyalar | `<petek>/outputs/collecting/arastirma.json`; dosyalar `<petek>/outputs/collecting/gelen/` → doğrulananlar `inbox/`; `kimlikler.json` güncellenir | `<kaynak_dir>/isler/<job-id>/…` (is.json, sonuclar.*, rapor.md, durum.json, kaynak_kuyrugu.jsonl…); dosyalar ortak `gelen/` kutusuna |
| Akış | Kapsam → arama → eleme (kitaplıkta var mı?) → **kullanıcı onayı** → indirme → doğrulama (başlık/yazar PDF içinden) → teslim; isteğe bağlı otomatik işleme (`grind → pack → korpus`, `otomatik_isle`) | Ara → tekilleştir → zenginleştir → politika (L1–L14) → `--indir` (politika uygun) → `gelen/` → raporlar; KOVAN hattı ayrı adım (`kovan_grind`, `--grind`, `--petek-senkron`) |
| Lisans/koşul | `kimlikler.json` şeması (`acik/kisisel/belirsiz`) | Aynı `kosul` sözlüğü + `hukuki_durum`, `lisans` bayrakları, onay kuyruğu (`onay_bekleyen.jsonl`, `onay_notlari.jsonl`) |
| Kaynak seçimi | Petek içi, panelden | Petekten bağımsız; `--petek` yalnız senkron/grind içindir; eski CSV export opsiyoneldir |

Collecting'in ayrıntıları için `docs/toplama_otonom.md`; eski onaylı liste indiricisi için `docs/indirici.md`.
`pdf_bul_ve_indir.py`, `kaynak_veri.py`, `kaynak_listesi.csv` bu sistem tarafından değiştirilmez.

### 10.5 Paylaşım, graf/LLM ve gizlilik kapıları

- `space_pack` / `korpus_paketi` / `tasinabilir_paket` yalnız `kosul=acik` eserleri paylaşır;
  `kimlikler.json.kullanim = kisisel|belirsiz` olan eserler paylaşılmaz, graf/LLM dışında kalır.
- `gelen/` içindeki dosyalar bu kapıyı atlamaz; dosya `gelen/`'e düşmüş olsa bile paylaşım kararı
  `kimlikler.json`/paket katmanındaki `acik` filtresiyle verilir.
- İndirme sonrası isteğe bağlı kontrol: `python scripts/gizlilik_tara.py <petek> --kuru-kosu` (mevcut araç).

---

## 11. Yasal erişim yolları

Kullanıcı bir eserin tam metnini istediğinde sistem önce açık kopyayı arar (Unpaywall/OpenAlex/CORE/
Europe PMC/arXiv/Zenodo/kurumsal depo); yoksa **ulaşılamayanı ulaşılamadı olarak raporlar** ve yasal
yolları gösterir:

| Durum | Yasal yol | Sistemde karşılığı |
|---|---|---|
| Makale, açık kopya var | Unpaywall `best_oa_location`; OpenAlex `content_urls`/`best_oa_location`; CORE; Europe PMC; arXiv; Zenodo; kurumsal depo | Adaptör + zenginleştirme; lisans uygunsa dosya `gelen/`'e iner |
| Makale, yalnız abonelik | Kurumsal/üniversite kütüphanesi erişimi; yayıncının resmî **TDM API'si** (kendi sözleşmesine tabi); kütüphaneler arası ödünç (ILL); satın alma; yazar izni/e-posta; yazarın kendi arşivindeki sürüm | İndirmez: `hukuki_durum=abonelik_gerekli`, neden `lisans-yok`/`abonelik`; kullanıcı kendi yasal kopyasını `gelen/<id>.pdf` olarak koyarsa `kovan_grind.py --inbox gelen` işler |
| Kitap, kamu malı | Project Gutenberg (`gutendex`), Internet Archive açık item'ları, HathiTrust tam görünüm (web'de elle; otomatik indirme yok), kütüphane kataloğu | `gutendex`, `archive`, `hathitrust` |
| Kitap, açık erişim | Yayıncı OA kitapları, Zenodo, kurumsal depolar | Adaptör + elle doğrulanmış bağlantı (OAPEN/DOAB bu sürümde adaptör değildir) |
| Kitap, telifli | Kütüphane kataloğu/ödünç; Internet Archive ödünç (resmî hesap; DRM'li dosya açılmaz); satın alma; yayıncı/yazar izni | `odunc_kisitli` / `belirsiz`; DRM'li PDF'ler `drm_temiz.py` hattında reddedilir (`rejected/drm/`) |
| Veri seti | Zenodo, DataCite kayıtları; büyük dosyalar kayıt sayfasından elle | `zenodo`, `datacite`; boyut sınırı üstü otomatik inmez |
| Hiçbiri | "Erişilemedi" + denenen yollar + sonraki adım (kütüphane / TDM / ILL / satın alma / yazar izni) | `rapor.md` → "Erişilemeyenler ve yasal yollar" |

Kara liste (gölge/korsan alan adları ve Tor ağı adresleri) her URL'de indirme öncesi ve
yönlendirmelerden sonra denetlenir; eşleşmede istek atılmaz, `hukuki_durum=politika_disi`, neden
`politika-disi-alan-adi`.

---

## 12. Canlı doğrulama günlüğü

**Durum (28 Aralık 2026):** Canlı smoke koşuları 28 Aralık 2026'da `runtime` klasöründen
`.\venv\Scripts\python.exe -X utf8` ile yapıldı; tüm komutlar salt-okunur/geçici dizinlidir (gerçek
`D:\kovan` yollarına yazılmadı). **Olay notu (16:12:54):** 16:08:50'ye kadarki ölçümlerde panel/otonom
işleyici/grind süreçlerine dokunulmadı; ancak 16:12:54'te bu süreçlerin canlılığını kontrol etmek için
kullanılan `os.kill(pid, 0)` çağrısı Windows'ta hedef süreci sonlandırdığı için panel (PID 15908),
otonom işleyici (PID 29456) ve grind (PID 11796) durdu — ayrıntı, kalan süreçler ve kurtarma adımları:
`docs/kaynak_toplama_dogrulama.md` §6.6. Aşağıdaki her satır ölçümdür; erişilemeyen kaynaklar hata
mesajıyla yazılmıştır. `kaynak_katalog.json` içindeki
`son_dogrulama` alanları canlı test edilen 16 adaptör için dolduruldu; `unpaywall` (zenginleştirici;
`ILETISIM_EPOSTASI` tanımlı değil ve koşular `--zenginlestirme-yok` ile yapıldı) test edilmediği için
`null` kaldı. Ayrıntılı kanıt ve bulgular: `docs/kaynak_toplama_dogrulama.md`.

### 12.1 Günlük

| Tarih (yerel) | Komut / kapsam | Sağlayıcı sonuçları (ok / hata) | Kanıt | Not |
|---|---|---|---|---|
| 2026-12-28 15:57:20–15:58:06 | `ara "microplastics" --kaynak crossref,arxiv,europepmc,doaj,datacite --limit 2 --zenginlestirme-yok --onbellek-yok --json` | **5/5 ok (10 kayıt):** crossref 2 (29807 eşleşme, 4,3 sn) · arxiv 2 (115, 0,6 sn) · europepmc 2 (33755, 0,6 sn) · doaj 2 (7559, 45,8 sn) · datacite 2 (11172, 4,2 sn); hata yok; uyarı: `ILETISIM_EPOSTASI yok` | `…\Temp\ivmex\ajan7_ara_smoke.json` | Çıkış 0; `tamam=true`, `sure_ms=45827`; sayaçlar: ham 10, tekil 10, açık 5, kişisel 2, belirsiz 3. DOAJ yanıtı ~46 sn sürüyor |
| 2026-12-28 15:59:31–16:00:02 | `ara "microplastics" --kaynak openalex,openlibrary,archive,zenodo,pubmed,hathitrust --limit 2 --zenginlestirme-yok --onbellek-yok --json` | ok: openlibrary 2 (118, 0,7 sn) · archive 2 (148, 1,0 sn) · pubmed 2 (25401, 0,6 sn). **Hata:** openalex HTTP 429 `Rate limit exceeded / Insufficient budget` (anahtarsız; 0,3 sn) · zenodo `zaman aşımı` (31,5 sn) · hathitrust `HathiTrust anahtar kelime araması yok` (kimlikle aranır) | `…\ajan7_ara_grup1.json` | 6 kayıt (hepsi `belirsiz`); uyarılar: `OPENALEX_API_KEY` önerisi + `ILETISIM_EPOSTASI yok` |
| 2026-12-28 16:00:15–16:00:37 | `ara "microplastics" --kaynak zenodo --limit 2 --zenginlestirme-yok --onbellek-yok --json` (tekrar) | **zenodo ok:** 2 kayıt (3380 eşleşme, 21,8 sn; ikisi de açık) | `…\ajan7_ara_zenodo2.json` | İlk deneme 31,5 sn süren denemede zaman aşımına uğradı; ikinci deneme başarılı — aralıklı yavaşlık |
| 2026-12-28 15:59:31–15:59:56 | `ara "microplastics" --kaynak core,semanticscholar,googlebooks,gutendex --limit 2 --zenginlestirme-yok --onbellek-yok --json` | **4/4 hata (0 kayıt):** core `CORE_API_KEY yok` (istek atılmadı) · semanticscholar HTTP 429 `Too Many Requests` (0,7 sn) · googlebooks HTTP 429 `Quota exceeded` (günlük kota; 0,3 sn) · gutendex `zaman aşımı` (25,4 sn) | `…\ajan7_ara_grup2.json` | Çıkış 0 (`tamam=true` ama kaynakların hiçbiri kayıt döndürmedi); uyarı: `Hiçbir kaynaktan sonuç gelmedi` |
| 2026-12-28 15:59:45 | `ara "microplastics" --kaynak biorxiv --tarih-baslangic 2026-12-01 --tarih-bitis 2026-12-28 --limit 2 --zenginlestirme-yok --onbellek-yok --json` | **biorxiv ok:** `tamam=true`, `toplam_eslesme=6169`, `getirilen=0` (13,9 sn) | `…\ajan7_ara_biorxiv.json` | Tarih aralığı firehose'u yanıt verdi; ilk 5 sayfada (500 kayıt) yerel "microplastics" süzgecine takılan kayıt yok |
| 2026-12-28 16:00:45–16:01:40 | `ara "kimlik" --kaynak hathitrust --hathi-kimlik <değer> --limit 2 … --json` (ISBN, OCLC, LCCN, HTID; önekli/öneksiz) | Öneksiz kimlikler (ör. `9780262033848`, `676726872`, `2005053026`, `mdp.39015009725481`): **HTTP 400** `query '<değer>' is invalid`. Önekli `oclc:424023`: adaptör `tamam=true, getirilen=0, toplam_eslesme=0` (0,5 sn) — oysa aynı uca doğrudan GET, `000578050` ("Infinite series") kaydını döndürüyor | `…\ajan7_ara_hathi*.json` | **Bulgu:** HathiTrust Bib API yanıtı sorgu anahtarıyla sarılı (`{"oclc:424023": {"records": {...}, "items": [...]}}`); adaptör `data["records"]` bekliyor → 0 kayıt. Kimlik öneki (`oclc:` vb.) da zorunlu (bkz. §12.3) |
| 2026-12-28 15:57:20 | `kaynaklar --json` | 16 adaptör: 9 P0 `varsayilan=true` + 7 P1 `varsayilan=false`; ayarlar: `eposta=false`, `openalex_key=false`, `s2_key=false`, `core_key=false`, `googlebooks_key=false`, `ncbi_key=false`, `isci=4`, `zaman_asimi=25`, `maks_pdf_mb=500`, `maks_diger_mb=100`, `onbellek=true`; `kota=[]`; çıktıda API anahtarı değeri yok | `…\ajan7_kaynaklar.json` | Çıkış 0; 8858 bayt; `gelen_dir=D:\kovan\gelen`, `kaynak_dir=D:\kovan\kaynak_toplama` |
| 2026-12-28 15:58–15:59 | `KOVAN_CANLI_TEST=1` + geçici `KOVAN_KAYNAK_DIR` / `KOVAN_GELEN_DIR` ile `python -m unittest tests.test_kaynak_canli -v` | **1 test OK** (4,517 sn): 16 adaptör / 9 varsayılan doğrulandı; crossref + arxiv + europepmc canlı arama (limit 2) başarılı, `tamam=true`, crossref ≥1 kayıt; geçici `kt`/`gelen` dizinleri oluşmadı | komut çıktısı (bu günlük) | Çıkış 0; gerçek `D:\kovan` yollarına yazılmadı |
| 2026-12-28 16:17 (lead) | `ara "hathitrust" --kaynak hathitrust --hathi-kimlik oclc:424023 --limit 2 --json` | **hathitrust ok (düzeltme sonrası):** `tamam=true`, `getirilen=1`, `baslik="Infinite series"`, `yil=1962`, `kosul=belirsiz`, `hukuki_durum=onizleme` | komut çıktısı (`docs/kaynak_toplama_dogrulama.md` §11) | Gerçek zarf + önek normalizasyonu düzeltmesi sonrası ilk canlı doğrulama |
| 2026-12-28 16:41–16:42 (lead) | Geçici `KOVAN_KAYNAK_DIR` / `KOVAN_GELEN_DIR` (`…\Temp\ivmex\b8_smoke`) + `topla … --kaynak zenodo --indir --indirme-limiti 1 --json`: "bees pollination" (limit 3), "aeroelastic flutter wing" (limit 5), arXiv "phugoid longitudinal stability aircraft" (limit 2) | **Zenodo ok + indirme doğrulandı:** 1. koşu 3 kayıt (3 `acik`) → `gelen/…complementary-2020.txt` (2.621 bayt, sha256 aynı); 2. koşu 5 kayıt (5 `acik`) → `gelen/…superson-2024.pdf` (4.634.116 bayt, `%PDF-`, 29 sayfa, `kimlik_uyumu=true`, `durum=dogrulandi`). arXiv o an `zaman aşımı` (51,4 sn, 0 kayıt); Zenodo 530 ms | `…\Temp\ivmex\b8_smoke\gelen\`, `b8_smoke\kaynak\isler\<job>\indirilenler.json` | Canlı `D:\kovan\gelen`'e dokunulmadı; `.part` yok; `--onbellek-yok` kullanılmadı (`KOVAN_KAYNAK_ONBELLEK=0`) |

Kullanılan komutlar (PowerShell, `runtime` klasöründen; tekrar üretilebilir):

```powershell
# Arama smoke'u (dosya yazmaz; --onbellek-yok + --zenginlestirme-yok)
.\venv\Scripts\python.exe -X utf8 scripts\kaynak_topla.py ara "microplastics" --kaynak crossref,arxiv,europepmc,doaj,datacite --limit 2 --zenginlestirme-yok --onbellek-yok --json
# Diğer adaptörler (aynı gün, ayrı koşular):
.\venv\Scripts\python.exe -X utf8 scripts\kaynak_topla.py ara "microplastics" --kaynak openalex,openlibrary,archive,zenodo,pubmed,hathitrust --limit 2 --zenginlestirme-yok --onbellek-yok --json
.\venv\Scripts\python.exe -X utf8 scripts\kaynak_topla.py ara "microplastics" --kaynak zenodo --limit 2 --zenginlestirme-yok --onbellek-yok --json
.\venv\Scripts\python.exe -X utf8 scripts\kaynak_topla.py ara "microplastics" --kaynak core,semanticscholar,googlebooks,gutendex --limit 2 --zenginlestirme-yok --onbellek-yok --json
.\venv\Scripts\python.exe -X utf8 scripts\kaynak_topla.py ara "microplastics" --kaynak biorxiv --tarih-baslangic 2026-12-01 --tarih-bitis 2026-12-28 --limit 2 --zenginlestirme-yok --onbellek-yok --json
.\venv\Scripts\python.exe -X utf8 scripts\kaynak_topla.py ara "kimlik" --kaynak hathitrust --hathi-kimlik oclc:424023 --limit 2 --zenginlestirme-yok --onbellek-yok --json

# Opt-in canlı test (KOVAN_CANLI_TEST=1 olmadan tamamen atlanır; ağa çıkmaz)
$env:KOVAN_CANLI_TEST = "1"; $env:KOVAN_KAYNAK_DIR = "$env:TEMP\kt_smoke"; $env:KOVAN_GELEN_DIR = "$env:TEMP\gelen_smoke"
.\venv\Scripts\python.exe -m unittest tests.test_kaynak_canli -v
Remove-Item Env:KOVAN_CANLI_TEST, Env:KOVAN_KAYNAK_DIR, Env:KOVAN_GELEN_DIR
```

İndirme smoke'u (`topla … --indir`) 28 Ara 2026 16:41–16:42'de lead tarafından geçici
`KOVAN_KAYNAK_DIR`/`KOVAN_GELEN_DIR` ile Zenodo üzerinde koşturuldu (tablo §12.1: 1 TXT + 1 PDF teslim,
ikisi de `dogrulandi`); `kovan_grind --once` zinciri bu smoke'a dahil değildi. Çevrimdışı indirme akışı
yerel HTTP sunucusuyla `tests.test_kaynak_indir` (30 test) ve `tests.test_kaynak_akis` (22 test) içinde
doğrulanır. Ajan 7'nin 15:57–16:01 ölçümlerindeki HathiTrust bulgusu (satır 16:00:45) lead'in düzeltmesiyle
kapanmıştır (satır 16:17).

### 12.2 Kaynak başına canlı sonuç (28 Aralık 2026)

| Kaynak | Test edilen uç (GET) | Canlı sonuç (28 Ara 2026) | Sonuç sınıfı | Katalog `durum` (değişmedi) |
|---|---|---|---|---|
| `openalex` | `https://api.openalex.org/works` | HTTP 429 `Rate limit exceeded / Insufficient budget` (anahtarsız, 0,3 sn); 0 kayıt | **HATA (429)** | `rate_limited` |
| `crossref` | `https://api.crossref.org/works` | ok: 2 kayıt, toplam 29807 eşleşme (4,3 sn) | **OK** | `active` |
| `arxiv` | `https://export.arxiv.org/api/query` | ok: 2 kayıt, toplam 115 eşleşme (0,6 sn) | **OK** | `active` |
| `europepmc` | `https://www.ebi.ac.uk/europepmc/webservices/rest/search` | ok: 2 kayıt, toplam 33755 eşleşme (0,6 sn) | **OK** | `active` |
| `doaj` | `https://doaj.org/api/search/articles/microplastics` | ok: 2 kayıt, toplam 7559 eşleşme; yanıt 45,8 sn (yavaş) | **OK (yavaş)** | `active` |
| `openlibrary` | `https://openlibrary.org/search.json` | ok: 2 kayıt, toplam 118 eşleşme (0,7 sn) | **OK** | `active` |
| `archive` | `https://archive.org/advancedsearch.php` | ok: 2 kayıt, toplam 148 eşleşme (1,0 sn) | **OK** | `active` |
| `zenodo` | `https://zenodo.org/api/records` | 1. deneme zaman aşımı (31,5 sn); 2. deneme ok: 2 kayıt, toplam 3380 eşleşme (21,8 sn) | **OK (aralıklı yavaş)** | `active` |
| `datacite` | `https://api.datacite.org/dois` | ok: 2 kayıt, toplam 11172 eşleşme (4,2 sn) | **OK** | `active` |
| `pubmed` | `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi` + `esummary.fcgi` | ok: 2 kayıt, toplam 25401 eşleşme (0,6 sn) | **OK** | `active` |
| `core` | `https://api.core.ac.uk/v3/search/works` | `CORE_API_KEY yok` — istek atılmadı (ağa çıkılmadı) | **ATLANDI (anahtar yok)** | `key_required` |
| `semanticscholar` | `https://api.semanticscholar.org/graph/v1/paper/search` | HTTP 429 `Too Many Requests` (anahtarsız, 0,7 sn) | **HATA (429)** | `rate_limited` |
| `biorxiv` | `https://api.biorxiv.org/details/biorxiv/2026-12-01/2026-12-28/0` | ok: `toplam=6169`, `getirilen=0` (ilk 5 sayfada yerel süzgeç eşleşmesi yok; 13,9 sn) | **OK (0 eşleşme)** | `active` |
| `googlebooks` | `https://www.googleapis.com/books/v1/volumes` | HTTP 429 `Quota exceeded` (günlük kota; 0,3 sn) | **HATA (429)** | `rate_limited` |
| `gutendex` | `https://gutendex.com/books/` | `zaman aşımı` (25,4 sn) | **HATA (zaman aşımı)** | `unverified` |
| `hathitrust` | `https://catalog.hathitrust.org/api/volumes/brief/json/{identifier}` | Öneksiz kimlik: HTTP 400 `query is invalid`; `oclc:424023`: API HTTP 200 + kayıt `000578050` döndürdü, adaptör yanıt biçimi uyuşmadığı için 0 kayıt raporladı | **KISMİ / adaptör kusuru** | `active` |
| `unpaywall` (zenginleştirici) | `https://api.unpaywall.org/v2/{DOI}` | Test edilmedi (`ILETISIM_EPOSTASI` tanımlı değil; koşular `--zenginlestirme-yok` ile yapıldı) | **TEST EDİLMEDİ** | `key_required` |

### 12.3 Bulgular (canlı doğrulamadan)

- **HathiTrust adaptörü canlı yanıtı okuyamıyor:** API `{"oclc:424023": {"records": {"000578050": {...}},
  "items": [...]}}` biçiminde sorgu anahtarıyla sarılı yanıt veriyor; adaptör `data["records"]` bekliyor
  (`adaptorler/hathitrust.py`). Ayrıca çıplak ISBN/OCLC/LCCN/HTID HTTP 400 veriyor; `oclc:`/`isbn:` gibi
  önek gerekiyor. Sonuç: canlıda hiçbir kimlikle kayıt alınamıyor (ya 400 ya 0 kayıt).
- **OpenAlex / Semantic Scholar / Google Books anahtarsız 429**, CORE anahtarsız atlanıyor, Gutendex
  zaman aşımına uğruyor — plan §14.3 beklentisiyle uyumlu; anahtar eklenince yeniden ölçülmeli.
- **Zenodo ve DOAJ yavaş:** Zenodo ilk denemede 31,5 sn süren denemede zaman aşımına uğradı, tekrarında
  21,8 sn'de yanıt verdi; DOAJ 45,8 sn sürdü. Varsayılan `zaman_asimi=25` sn ile DOAJ'ın 45+ sn sürmesi
  dikkate alınmalı.
- **bioRxiv:** uç nokta çalışıyor; ancak yerel süzgeç yalnız ilk 5 sayfayı (500 kayıt) tarıyor, 6169
  kayıtlık aralıkta "microplastics" için 0 eşleşme döndü (tasarım sınırı).

Güncelleme kuralı: her canlı koşu sonrası §12.1 tablosuna yeni satır eklenir (tarih, komut, kaynak
başına ok/hata, kanıt yolu); kalıcı durum değişikliği `kaynak_katalog.json` → ilgili kaydın `durum`
ve `son_dogrulama` alanlarına işlenir. Çapraz kayıt: `docs/kaynak_toplama_kaydi.md` §5.2.

---

## 13. Sorun giderme

| Belirti | Neden | Çözüm |
|---|---|---|
| `HATA: HTTP 429` + ipucu `OPENALEX_API_KEY` | OpenAlex anahtarsız paylaşımlı kota bitti | Ücretsiz `OPENALEX_API_KEY` ayarla; o koşuda diğer kaynaklar çalışmaya devam eder |
| `HATA: HTTP 429` (semanticscholar / googlebooks) | Anonim uç noktaların ortak kotası | `S2_API_KEY` / `GOOGLE_BOOKS_API_KEY` ekle veya kaynağı `--kaynak` listesinden çıkar |
| `HATA: CORE_API_KEY yok` | CORE anahtarı tanımlı değil (adaptör ağa çıkmaz) | `CORE_API_KEY` ekle veya CORE'u listeden çıkar (`uyarilar`: "CORE_API_KEY yok: CORE kaynağı atlanır.") |
| `HATA: HTTP 429` (pubmed) | NCBI hız sınırı (3 istek/sn anahtarsız) | `NCBI_API_KEY` ekle, `--limit` düşür |
| `DataCite yavaş yanıt veriyor olabilir...` / zaman aşımı | 15 sn, tek deneme | Tekrar dene veya `--kaynak` listesinden çıkar |
| `Gutendex yavaş/zaman aşımı verebilir...` | 12 sn, 2 deneme | Tekrar dene veya `archive`/`openlibrary` kullan |
| `HATA: tarih aralığı yok` (biorxiv) | Konu araması API'de yok | `--tarih-baslangic` ve `--tarih-bitis` (YYYY-MM-DD) ver; aralığı dar tut |
| `HATA: HathiTrust anahtar kelime araması yok` | Yalnız kimlikle künye | `--hathi-kimlik <OCLC\|ISBN\|LCCN\|HTID>` |
| `uyarilar`: `ILETISIM_EPOSTASI yok...` | Polite pool ve Unpaywall e-posta ister | `ILETISIM_EPOSTASI` (gerçek adres) ayarla; Unpaywall zenginleştirmesi aksi hâlde atlanır |
| `uyarilar`: `Hiçbir kaynaktan sonuç gelmedi...` | Sorgu çok dar / Türkçe / kaynaklar hatalı | İngilizce terim ve `--es-anlamli` dene, `--kaynak hepsi`, `--limit` artır, `kaynaklar[].hata/ipucu` oku |
| `Hata: Bilinmeyen kaynak: X` (çıkış 2) | `--kaynak` adı geçersiz | Geçerli adlar: `kaynaklar` komutunun listesi; takma adlar §4.1 |
| `Hata: iş kilitli/sürüyor` | Aynı iş klasöründe `topla` sürüyor veya `.kilit` kalmış | Bekle veya farklı iş/`--cikti` kullan; `.kilit` dosyasını elle silme (çalışan işi bozabilir) |
| `Hata: iş bulunamadı: <job>` | `job` ne bir dizin ne `<kaynak_dir>/isler/<job>` | `is.json` içindeki `job_id`'yi veya tam iş klasörü yolunu ver; `KOVAN_KAYNAK_DIR` doğru mu? |
| `Hata: MCP onay kapalı: KOVAN_MCP_ONAY=1 gerekir` | MCP onay aracı kapalı | CLI `onayla` kullan veya yetkili oturumda `KOVAN_MCP_ONAY=1` ayarla; karar insanındır |
| `unrecognized arguments: --kuru` | `--kuru` bu sürümde yok | `ara` zaten dosya yazmaz; `--kuru` verme |
| İndirme `elle` (`403`/`401`/`451`) | Site erişimi reddetti; zorlama yok, tekrar denenmez | Yasal yolları kullan (kütüphane/TDM/ILL); `--id <rid>` ile elle zorlamak da 403'ü aşmaz |
| İndirme `basarisiz` (`404`/`410`/`400`) | Kalıcı hata | Başka aday/kaynak dene |
| `lisans-bilinmiyor` / `lisans-kisitli` / `onay_bekleyen` | Kayıt `belirsiz` | `onayla` ile insan kararı; `acik` için `--kanit-url` zorunlu |
| OpenAlex içerik `403` + `anahtar/kota` | `content_urls` için kredi/anahtar yok | Dış PDF adayı veya başka kaynak dene |
| MCP stdio: `{"hata": "ValueError: bilinmeyen araç: ..."}` / `TypeError: ... unexpected keyword argument` | İstekte `arac` adı yanlış ya da parametre adı imzayla uyuşmuyor | `python scripts/kaynak_toplama/mcp_araclari.py --yardim` listesine bak; `kaynak_onayla` için `not_` yerine JSON'da `not` kullanılabilir |
| Türkçe karakterler bozuk | Konsol kod sayfası (cp1254 vb.) | `--json` + UTF-8 okuma veya `PYTHONIOENCODING=utf-8` |
| Önbellek eski sonuç döndürüyor | Arama yanıtı 6 saat önbellekte | `--onbellek-yok` veya `KOVAN_KAYNAK_ONBELLEK=0`; ya da `<kaynak_dir>/onbellek.sqlite` sil (kota geçmişi de sıfırlanır) |
| `gelen/` içinde `.part` birikti | Kesinti/çökme sonrası yarım indirme | `kaynak_topla.py temizle --part --eski-gun 7` (veya `devam`/`indir` ile sürdür) |

**Tanılama komutları:**

```powershell
.\venv\Scripts\python.exe scripts\kaynak_topla.py kaynaklar --json          # adaptörler + ayarlar (sır yok) + kota
.\venv\Scripts\python.exe scripts\kaynak_topla.py rapor --job <job-id> --json
Get-Content D:\kovan\kaynak_toplama\isler\<job-id>\durum.json -Encoding UTF8
Get-Content D:\kovan\kaynak_toplama\isler\<job-id>\rapor.md -Encoding UTF8
```

---

## 14. Sınırlar ve bilinen davranışlar (kodda olan)

- **Yalnız yasal kaynaklar:** 16 adaptör + Unpaywall; plan P2 kaynakları (OAPEN/DOAB, Wikisource,
  Figshare, Dryad, OSF) bu sürümde **yoktur**. Gölge/korsan kaynak, captcha/bot doğrulama aşma,
  DRM kaldırma, hesap paylaşımı, tarayıcı otomasyonu, ödeme duvarı aşma yoktur.
- **`log.jsonl` yazılmaz:** Planlanan yapılandırılmış olay günlüğü bu sürümde üretilmez; durum
  `is.json`, `durum.json`, `rapor.md` ve `indirilenler.json`'dan izlenir.
- **Kota bütçesi zorlanmaz:** `KOVAN_KAYNAK_GUNLUK_BUTCE_USD` yalnız ayar alanıdır; kota sayacı
  çağrı/tahmini USD kaydı tutar (yalnız başarılı 2xx yanıtlar; OpenAlex arama çağrısı 0,001 USD;
  içerik indirmeleri sayaca yazılmaz). Otomatik durdurma yoktur.
- **`ayarlar.json` / `kara_liste.json` otomatik yüklenmez** (§5 notu).
- **`--kuru`, `--llm-genislet` (LLM ile sorgu genişletme), `--cikti-koku`, `--yeniden-dene` yoktur.**
  Sorgu `--es-anlamli` ile genişletilir.
- **Tek deneme/ret davranışı:** `401/403/451` tekrar denenmez (`elle`); `404/410/400/405/422` kalıcı
  (`basarisiz`); `408/425/429/5xx`/zaman aşımı sınırlı retry. `http://` adaylar otomatik inmez (`elle`).
- **PDF kimlik denetimi:** varsayılan yalnız uyarı; `--kimlik-zorunlu` ile ret.
- **JATS/TEI XML** `gelen/`'e Markdown (`<id>.md`) olarak girer; ham XML yalnız `--ham-sakla` ile iş
  klasöründe saklanır.
- **`gelen/` ortak kutudur**, petekler arasında ayrılmaz; paylaşım filtresi paket katmanındadır.
- **`kaynak_kuyrugu.jsonl`** yalnız indirme durumu olan kayıtları içerir (`--indir` yoksa boştur).
- **Onay kuyruğu:** `reddet` edilen kayıt `kosul=belirsiz, hukuki_durum=reddedildi` olarak
  `onay_bekleyen.jsonl`'de kalır (motorun listesi böyledir); `onayla` sonrası `onay_notlari.jsonl` günlüğü tutulur.
- **Canlı testler opt-in:** `KOVAN_CANLI_TEST=1` olmadan `tests/test_kaynak_canli.py` atlanır.
- **Testler (çevrimdışı; ağ yok):**

```powershell
.\venv\Scripts\python.exe -m unittest tests.test_kaynak_temel tests.test_kaynak_politika tests.test_kaynak_esle `
  tests.test_kaynak_jats tests.test_kaynak_indir tests.test_kaynak_adaptorleri tests.test_kaynak_akis tests.test_kaynak_guvenlik -v
```

---

## 15. Kaynakça (kod içi)

- `kaynak_katalog.json` — 16 adaptör + `unpaywall` zenginleştiricisi + `jats` yardımcısı (uç noktalar, auth, kota notları, tam metin adayları, lisans notları, ipuçları, test/kaynak dosyaları).
- `templates/ajan/kaynak_ajani.md` — Kaynak Ajanı sistem talimatı.
- `scripts/kaynak_topla.py`, `scripts/kaynak_toplama/` — motor.
- `tests/test_kaynak_*.py` + `tests/fixtures/kaynak_toplama/` — 22 fixture ve çevrimdışı testler.
- Plan: `docs/kaynak_toplama_entegrasyon_plani.md` · Kapanış kaydı: `docs/kaynak_toplama_kaydi.md` ·
  Onaylı liste indiricisi: `docs/indirici.md` · Collecting: `docs/toplama_otonom.md`.


---

## 16. Lead güncellemesi — 29 Aralık 2026: 5 ajanlı analiz sonrası motor düzeltmeleri

**Rapor:** `knowledge_space/analiz_5ajan/00_MASTER_RAPOR.md` (+ 5 ajan raporu). Bu turda:

- `ayarlar._dotenv_yukle()`: `.env` (`kovan_paths.env_files` sırası) süreç ortamına eklenir; CLI/MCP artık `.env`'deki
  anahtarları görür (mevcut ortam ezilmez; `KOVAN_KAYNAK_DOTENV=0` kapatır).
- `akis.ara`: `--eposta`/`eposta=` parametresi `Ayarlar.eposta`'ya uygulanır → Unpaywall, UA `mailto` ve uyarılar aynı
  değeri görür. `_uyarilar`: OpenAlex anahtar uyarısı yalnız OpenAlex başarısızsa/o yoksa çıkar.
- `hathitrust`: `aday_onekler()` ile öneksiz 8–10 haneli sayı önce `oclc:` sonra `lccn:` denenir (canlı: `62009520` →
  "Infinite series"); `ipucu()` 400 → önek listesi, 429/503 → tekrar dene.
- `biorxiv`: `--biorxiv-maks-sayfa` / ek `biorxiv_maks_sayfa` / `KOVAN_BIORXIV_MAKS_SAYFA` (1–50, varsayılan 5);
  sayfa sınırına ulaşılıp limit dolmadıysa `ipucu` (taranan/toplam kayıt).
- Retry/timeout: openalex/S2/GoogleBooks anahtarsız 2 deneme; datacite 2 deneme; zenodo 20–30 sn; gutendex 12–20 sn.
- `politika.lisans_analizleri`: SPDX/OSI açık lisanslar (MIT, Apache-2.0, BSD, MPL-2.0, OGL-3.0, Etalab-2.0,
  GPL/LGPL/AGPL-3.0) → `acik`; CC sürümü korunur (`CC-BY-3.0`).
- `kaynak_katalog.json`: plan P2 kaynakları (`oapen_doab`, `wikisource`, `figshare`, `dryad`, `osf`) `durum: "planned"`
  ile eklendi (16 → 21 kayıt).
- Testler: 13 yeni test; hedefli paket 298 + panel 57 test OK. Ayrıntı master rapor §6.

---

## 17. Her Şeyi Çek güncellemesi (29 Ara 2026)

**Karar:** D27–D32 ("lisansı falan boşver, motor her şeyi çekebilmeli"); plan
`knowledge_space/analiz_5ajan/GUNCELLEME_PLANI_5AJAN_2026-12-29.md`. Lisans etiketi artık yalnız bilgi
amaçlıdır → [lisans_bilgi_karari.md](lisans_bilgi_karari.md).

### 17.1 S-1 — Lisans kapısı kalktı (D27)

- `politika._indirme_nedeni(kayit, kisisel_dahil=True)`: yalnız `hukuki_durum == "politika_disi"` engel
  (`politika-disi-alan-adi`); `belirsiz`/`kisisel`/`mevcut` adaylar iner. `--yalniz-acik` verilirse eski
  tablo (`_INMESIZ_HUKUKI`) kullanılır (isteğe bağlı geri dönüş).
- `paylasim_uygun` / `graf_llm_uygun`: yalnız `politika_disi` için `False`.
- `akis.topla` / `indir` / `devam`: `kisisel_dahil = not yalniz_acik` → varsayılan tüm adaylar iner;
  "lisans-bilinmiyor / lisans-kisitli" reddi oluşmaz. `onay_uygula`: `acik` onayında kanıt URL zorunluluğu
  kalkar (etiket bilgi; `onay` alanı yine yazılır).
- Değişmeyen sınır: kara liste (`kara_liste.py`), DRM, paywall, captcha — dokunulmadı.
- MCP (`mcp_araclari.py`): `kaynak_topla` aracı varsayılan lisans engeli olmadan indirir.

### 17.2 S-2 — Varsayılan 21 adaptör (D29)

- `kaynak_toplama/adaptorler/__init__.py`: `VARSAYILAN_KAYNAKLAR = list(ADAPTORLER)` → `adaptor_sec(None)`
  21 adaptör; `"hepsi"` → 21 (özel `biorxiv`/`hathitrust` parametresiz ağa çıkmaz, `hata` + `ipucu` döner);
  `adaptor_listesi()` `varsayilan: True` tümü. P0/P1 yalnız öncelik bilgisidir (S-2).
- `kaynak_topla.py --kaynak` help: "varsayılan: tüm yasal adaptörler (21)". Daraltma: `--kaynak arxiv,doaj`.

### 17.3 D30 — 5 yeni adaptör

| Kaynak (`--kaynak`) | Takma adlar | Uç / yöntem | Not |
|---|---|---|---|
| `oapen_doab` | `oapen`, `doab` | OAI-PMH `ListRecords` (`oai_dc`; `from`/`until`/`set`; isteğe bağlı yerel başlık süzgeci, en çok N sayfa) | DSpace REST 404/403; canlı doğrulanan davranış `active`, doğrulanmayan yön `unverified`/`planned` |
| `wikisource` | `ws` | `action=query&list=search` + `prop=extracts&explaintext=1` (`<dil>.wikisource.org`) | Metin (txt) adayı; dile göre host |
| `figshare` | — | `POST https://api.figshare.com/v2/articles/search` (`search_for`, `page_size`) | Başlık / DOI / URL / id |
| `dryad` | — | `GET https://datadryad.org/api/v2/search?q=...&per_page=...` | `_embedded["stash:datasets"]` |
| `osf` | — | `GET https://api.osf.io/v2/nodes/?filter[title]=...&page[size]=...` | `/v2/search` 404 |

Durum bilgisi `kaynak_katalog.json`'dadır (`durum`, `son_dogrulama`): yalnız canlı doğrulanan adaptör
`active`, doğrulanmayan `unverified`/`planned` kalır. Çevrimdışı fixture testleri
`tests/test_kaynak_yeni_adaptorler.py`, opt-in canlı smoke `tests/test_kaynak_canli.py` (`KOVAN_CANLI_TEST=1`).

### 17.4 S-5 — Toplu ithalat (`toplu`, `url`, `klasor`) (D32)

```powershell
python scripts/kaynak_topla.py toplu listem.csv --tur doi --indir --petek aero-control
python scripts/kaynak_topla.py toplu refs.bib --tur bibtex --indir
python scripts/kaynak_topla.py url https://ornek.org/makale.pdf --indir
python scripts/kaynak_topla.py klasor .\makaleler --petek aero-control
```

- `toplu <dosya> --tur doi|arxiv|url|bibtex|ris|csv`: DOI → Crossref → OpenAlex (anahtarlıysa) → DataCite →
  Unpaywall (`eposta` varsa) → Europe PMC/arXiv (ID eşleşmesi); arXiv ID → `export.arxiv.org/api/query?id_list=`;
  düz URL → doğrudan aday; BibTeX/RIS/CSV ayrıştırılır.
- `url <url>`: tek URL (doğrudan PDF/EPUB/HTML/JATS/metin/belge) → `GuvenliIndirici` → `gelen/`.
- `klasor <yol>`: yerel klasörü tür sezgisiyle `inbox/`a kopyalar (grind hattı).
- Çıktı: `sonuclar.jsonl` + `kaynak_kuyrugu.jsonl` + `gelen/`; bilinmeyen/bozuk satır atlanır ve raporlanır.
- Kod: `kaynak_toplama/toplu.py`; testler `tests/test_kaynak_toplu.py` (çevrimdışı, sahte istemci).

### 17.5 Diğer sözleşme notları (A2–A4)

- **S-4:** panel Collecting köprüsü (`toplama_kopru.py`) CLI adaptörlerinin tamamını kapsar (17–19 kaynak);
  panelde "Kaynak Toplama" sekmesi + `GET/POST /api/kaynak_toplama` (ayrıntı `docs/toplama_otonom.md` §11).
- **S-3:** `space_pack`, `korpus_paketi`, `tasinabilir_paket`, `space_explore` varsayılan `--kapsam tum`;
  `--kapsam acik` eski. Cevap hattı `KOVAN_CEVAP_KAPSAM=acik-only` ile eski (D28/D33).
- **S-6 / S-7:** kart kapısı `graph_sig`; `kovan_grind` aşama hatasında rc≠0 (`--allow-partial` eski),
  `--convert-parca` / `--stages` (D34/D37).

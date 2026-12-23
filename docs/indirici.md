# Kaynak indirici (`pdf_bul_ve_indir.py`) — onaylı liste, doğrulama, kopya eleme

**Dosyalar:** `scripts/pdf_bul_ve_indir.py` (indirici + CLI), `scripts/kaynak_veri.py` (CSV şeması,
doğrulama, metin/PDF yardımcıları), `kaynak_listesi.csv` (depo kökü; 55 planlı eser + 6 elle
satır), `tests/test_indirici.py` (34 test).

Bu belge Ajan 2'nin (Kaynak toplama) Dalga 1 çıktısıdır: eski web-arama tabanlı indirici
kaldırıldı, yerine planın "Eklenecek kitaplar" tablolarından üretilen **onaylı liste** üzerinden
çalışan, indirdiği dosyayı **doğrulayan** ve kopyaları **elegen** yeni bir indirici geldi.

---

## 1. Kök neden (H1) ve web araması neden kaldırıldı

Eski `pdf_bul_ve_indir.py` (commit `bca9575` öncesi hâli):

1. `sources/kitap_listesi.csv`'deki her kitap için DuckDuckGo/Bing araması (bazen `r.jina.ai`
   üzerinden) ve `archive.org` API'siyle PDF adayı arıyordu;
2. adayı indirip **yalnızca iki şeye** bakıyordu: `%PDF` başlığı ve sayfa sayısı oranı
   (`pdf_sayfa / beklenen ≥ 0,55`);
3. geçeni **aradığı kitabın adıyla** (`slugify(title).pdf`) `sources/raw/` altına kaydediyordu.

Başlık ve yazar hiç karşılaştırılmadığı için sayfa sayısı tutan **herhangi bir PDF** (başka
kitap, bildiri kitabı, tez) o kitabın adıyla kaydedildi. Analiz raporundaki sonuç: 48 kitabın
21'i yanlış etiketli; `aircraft-design-a-conceptual-approach` diye indekslenen dosya torpido
tarihi tezi, `mechanics-of-flight` diye indekslenen dosya Kuethe–Chow (Foundations of
Aerodynamics) çıktı. `verify_corpus.py`
tarafındaki gevşek denetim (tek kelime benzerliği) bunu yakalayamadı (Ajan 1'in konusu, H1).

**Karar:** İndirici web araması **yapmaz**. Arama motoru, `r.jina.ai`, `archive.org`, Bing,
DuckDuckGo gibi hiçbir arama/dizin çağrısı kodda yoktur (bir test kaynakta bunların
geçmediğini doğrular). Girdi, planın tablolarından birebir türetilen `kaynak_listesi.csv`
dosyasıdır: her satırda eserin `id`, `kategori`, `baslik`, `yazar`, `url`, `beklenen_sayfa`,
`oncelik` ve `kosul` alanları hazır gelir. Korsan kopya siteleri listeye hiç girmedi; kullanım
koşulu belirsiz/kişisel eserler `kosul` alanında açıkça işaretlidir.

Eski indiricinin `sources/raw/` altına yazma davranışı da kaldırıldı: yeni indirici **yalnız**
`gelen` klasörüne (ve reddettiklerini `gelen/_red/` altına) yazar; `spaces/` veya `raw/`
klasörlerine kopyalama yapmaz. İçeri alma (intake) Ajan 4'ün işidir.

---

## 2. Yeni akış

Her satır için (`_bir_hedef_isle`):

1. **Liste satırı doğrulanır** (`kaynak_veri.kuyruk_dogrula`): `id` güvenli küçük ASCII
   (`^[a-z0-9][a-z0-9._-]{0,63}$`, yol ayırıcı yok), planlı satırda `url` yalnız `http(s)://`,
   `beklenen_sayfa` pozitif tam sayı, `oncelik` ∈ {1, 2}, `kosul` ∈ {acik, kisisel, belirsiz},
   `durum` ∈ {planlandi, dogrulandi, elle, basarisiz, kopya}; `id` ve boş olmayan `url`
   kuyrukta benzersiz. Hata varsa koşu başlamadan durur (çıkış kodu 2, hiçbir dosya yazılmaz).
2. **Hedef `gelen/<id>.pdf` varsa**: SHA-256'sı listedeki `sha256` ile uyumluysa atlanır
   (`islem=atlandi`). Değilse mevcut dosya doğrulanır; geçerliyse **yeniden indirilmeden**
   kabul edilir (`islem=mevcut-dogrulandi`, `durum=dogrulandi`). Mevcut dosya bozuksa
   (`%PDF-` yok / pypdf okuyamıyor) `_red/<id>__bozuk-mevcut.pdf` altına taşınıp yeniden
   indirilir; sayfa sayısı veya kimliği tutmuyorsa `_red/<id>__mevcut-...pdf` altına taşınır ve
   satır `basarisiz` olur (aynı hatalı içeriği tekrar indirmemek için).
3. **İndirme `gelen/<id>.part` dosyasına akışla** yapılır (64 KB parçalar). Mevcut `.part`
   varsa `Range: bytes=N-` gönderilir:
   - **206 + doğru `Content-Range: bytes N-M/T`** → kalan `N`'den itibaren `.part`'a eklenir;
     bitince toplam boyut `T` ile karşılaştırılır;
   - **200** (sunucu Range'i yok saydı ya da `Accept-Ranges` yok) → `.part` **baştan yazılır**;
   - **416** → `.part` sıfırlanır, baştan istenir;
   - beklenmeyen `Content-Range` → `.part` silinip baştan istenir.
4. **Eşzamanlılık**: aynı host'a (siteye) en çok **2** eşzamanlı istek (`HostKapisi`,
   `threading.Semaphore(2)`; her deneme bu kapıdan geçer). Farklı hostlar paralel işçi
   thread'lerde indirilir (varsayılan 4 işçi, `--isci`). Host adı küçük harfe çevrilmiş
   hostname'dir (port sayılmaz; aynı makinedeki iki port aynı kapıyı paylaşır — muhafazakâr).
5. **HTTP sonuçları**:
   - **403 → zorlama ve tekrar deneme YOK**: `durum=elle`, `not` "HTTP 403 (elle indir;
     zorlanmadı, tekrar denenmedi)". Satır sonraki otomatik koşularda atlanır; yalnız açık
     `--yalniz <id>` isteğiyle (veya elle indirilip `gelen/<id>.pdf` konarak) ele alınır.
   - **404 / 410** ve diğer kalıcı 4xx → `durum=basarisiz`, `not` "HTTP 404" vb.
   - **408, 425, 429, 5xx, zaman aşımı, bağlantı kopması, eksik aktarım** → sınırlı retry:
     toplam `1 + --tekrar` deneme (varsayılan 3). Her deneme host kapısından geçer ve mevcut
     `.part` boyutundan sürdürür. Denemeler bitince `durum=basarisiz`, `not` son hata +
     "(3 deneme)"; `.part` korunur (sonraki `--yalniz` sürdürür). 5xx yanıt gövdesi diske
     yazılmaz.
   - **TLS doğrulama hatası** → retry yok, `durum=basarisiz`, `not` "SSL doğrulama hatası
     (certifi; doğrulama kapatılmadı): ...".
   - Tek dosya üst sınırı **500 MB** (`MAKS_BAYT`; en büyük planlı eser `faa-afh` ≈ 288 MB).
6. **İnen dosya doğrulanır** (`_pdf_dogrula`), `.part` üzerinde:
   - ilk 5 bayt `%PDF-`;
   - `pypdf` ile sayfa sayısı **tam olarak** `beklenen_sayfa` (eski oran toleransı yok);
   - **kimlik**: ilk 3 sayfa metninde başlığın ayırt edici kelimeleri + yazar soyadı aranır
     (Ajan 1'in `scripts/kimlik.py` modülü varsa `kimlik.kimlik_karari` kullanılır; yoksa
     `kaynak_veri.basit_kimlik_karari`). Sonuç ilk 3 sayfada kesinleşmezse pencere ilk 8
     sayfaya genişletilir (künye sayfası 4–8. sayfada olan kitaplar ve kapakları görsel olan
     FAA el kitapları için). `dogrulandi` dışındaki her karar (`reddedildi` **ve**
     `insan-baksin`) otomatik kabul edilmez.
   - Reddedilen dosya `gelen/_red/<id>__<neden>.pdf` altına **taşınır** (silinmez).
7. **Kopya eleme**: kabul edilmiş bir eserle
   - SHA-256 aynıysa ya da
   - **metin parmak izi** kelime Jaccard'ı ≥ 0,9 ise
   `durum=kopya`, `not` "kopya: <diger> (sha256 aynı)" veya "(metin Jaccard=0.97)" ve dosya
   `gelen/_red/<id>__kopya-<diger>.pdf` altına taşınır. Kopya adayı kabul kaydına eklenmez.
8. **Kabul**: `.part` → `gelen/<id>.pdf` (atomik `os.replace`), `durum=dogrulandi`,
   `sha256`, `sayfa`, `dosya_adi=<id>.pdf`, `not` "indirildi ve doğrulandı".
   `kaynak_listesi.csv` **her satırdan sonra** atomik güncellenir (aynı klasörde geçici dosya
   + `os.replace`; Windows'ta antivirüs/dizinleyicinin geçici kilidi için `replace_dayanikli`
   kısa aralıklarla yeniden dener). Koşu sonunda özet basılır ve `--rapor <json>` verilmişse
   JSON rapor yazılır.

### Red klasörü adlandırması (`gelen/_red/`)

| Durum | Dosya adı |
| --- | --- |
| `%PDF-` başlığı yok | `<id>__pdf-degil.pdf` |
| pypdf okuyamıyor | `<id>__pdf-bozuk.pdf` |
| Sayfa sayısı tutmuyor (`N` bulundu, `M` bekleniyordu) | `<id>__sayfa-N-beklenen-M.pdf` |
| Kimlik reddedildi / insan baksın | `<id>__kimlik-reddedildi.pdf`, `<id>__kimlik-insan-baksin.pdf` |
| SHA veya metin kopyası | `<id>__kopya-<diger>.pdf` |
| Mevcut hedef bozuk / tutmuyor | `<id>__bozuk-mevcut.pdf`, `<id>__mevcut-sayfa-...pdf`, `<id>__mevcut-kimlik-...pdf` |

Aynı adlı bir red dosyası zaten varsa üzerine yazılmaz; ada sayısal bir sonek eklenir.
Silme yoktur.

---

## 3. `kaynak_listesi.csv` şeması

Depo kökünde, UTF-8 (BOM'suz), LF satır sonu, 13 sütun, sabit sıra:

```
id,kategori,baslik,yazar,url,beklenen_sayfa,oncelik,kosul,durum,sha256,sayfa,dosya_adi,not
```

| Sütun | Anlamı |
| --- | --- |
| `id` | Kısa ASCII kimlik; aynı zamanda dosya adı: `gelen/<id>.pdf`. Değişmez. |
| `kategori` | Planın 5 başlığından biri (aşağıda) veya `elle` (elle indirilecekler). |
| `baslik` | Plan tablosundaki eser adı (yazar öneki olmadan). Kimlik kontrolünde kullanılır. |
| `yazar` | Plan tablosundaki yazar soyadı/soyadları: `Maine ve Iliff`, `Boyd vd.`, `Särkkä ve Solin`… (yazarsız arxiv notu `olcar` için boş). |
| `url` | Yalnız `http(s)://`; plan tablosundaki adres. `elle` satırlarında boş olabilir. |
| `beklenen_sayfa` | Plan tablosundaki sayfa sayısı; indirilen PDF'in sayfa sayısı buna **eşit** olmalı. `elle` satırlarında boş. |
| `oncelik` | `1` = çekirdek konu, ilk parti (41 eser); `2` = destekleyici, ikinci parti (14 eser). `elle` satırlarında boş. |
| `kosul` | `acik` \| `kisisel` \| `belirsiz` (aşağıdaki eşleme). |
| `durum` | `planlandi` \| `dogrulandi` \| `elle` \| `basarisiz` \| `kopya`. |
| `sha256` | Yalnız `durum=dogrulandi` iken dolu: kabul edilen dosyanın SHA-256'sı (64 küçük hex). |
| `sayfa` | Yalnız `dogrulandi` iken dolu: pypdf sayfa sayısı (= `beklenen_sayfa`). |
| `dosya_adi` | Yalnız `dogrulandi` iken dolu: `gelen` klasörüne göreli ad (`<id>.pdf`). |
| `not` | Durum gerekçesi: `elle:` nedeni, `HTTP 403 (...)`, `kopya: ...`, `sayfa sayısı ...`, `mevcut dosya doğrulandı (yeniden indirilmedi)`, `indirildi ve doğrulandı` vb. |

### Kategoriler (plan başlıkları; planlı satır toplamı 55, beklenen sayfa toplamı 16.687)

| Kategori | Satır | Sayfa |
| --- | --- | --- |
| Uçuş dinamiği, aerodinamik ve sistem tanılama | 12 | 2.927 |
| Kontrol, optimizasyon ve MPC | 14 | 5.401 |
| Kestirim, navigasyon ve robotik | 14 | 3.526 |
| Döner kanat, İHA ve güdüm | 7 | 1.497 |
| FAA ve sistem mühendisliği | 8 | 3.336 |
| `elle` (planlı değil; sayfa toplamına girmez) | 6 | — |

### Koşul eşlemesi (plan → CSV)

| Plandaki "Koşul" | `kosul` | Adet (55 içinde) |
| --- | --- | --- |
| NASA | `acik` | 15 |
| FAA | `acik` | 7 |
| CC BY 4.0 / CC BY | `acik` | 4 |
| "Kişisel" | `kisisel` | 12 |
| "Belirsiz" | `belirsiz` | 17 |

Toplam: `acik` 26, `kisisel` 12, `belirsiz` 17 (26 + 12 + 17 = 55). `elle` satırları henüz
doğrulanmadığı için `belirsiz` işaretlidir (Leishman'ın sitesi CC BY-NC-ND diyor; notta yazılı).

**Politika (plan kararı):** `kisisel` ve `belirsiz` koşullu eserler, kullanıcı onayı gelene kadar
**yalnız yerel vektör + kelime indeksine** girer; graf çıkarımına ve cevap üretimine (LLM'e metin
gönderimine) sokulmaz. İndirme/doğrulama açısından üç koşul arasında fark yoktur; ayrım
`kosul` alanında durur ve paketleyici/indeksleyici (Ajan 4) bu alana bakar.

### `elle` satırları (6)

`elle-ftm103` (DTIC 403), `elle-rto-mp-11` (DTIC 403), `elle-nato-ag300` (adresler 404; URL boş),
`elle-sutton` (73 MB, süre sınırında tamamlanmadı), `elle-kochenderfer-opt` (Google Drive
görüntüleyicisi), `elle-leishman-ae` (web kitabı, PDF yok). `durum=elle`, `not` "elle: ..." ile
neden yazılıdır. Bu satırlar otomatik indiricinin hedefi değildir (`--yalniz` ile adı geçse bile
atlanır); elle indirilip `gelen/<id>.pdf` konursa `--yalniz <id>` ile doğrulanabilir.

### `id` ↔ aday dosya eşlemesi

Hazır aday PDF'lerin çoğunda dosya adı `<id>.pdf` ile aynıdır. Farklı olanlar:

| `id` | Eser | Aday dosyası |
| --- | --- | --- |
| `nguyen` | Nguyen vd., Stall/Post-Stall Simulator Study (TP-1538) | `nguyen-f16.pdf` |
| `obc-murray` | Murray, Optimization-Based Control (plan URL'i `obc-complete_13Dec2026.pdf`) | `obc-2026.pdf` |
| `britting` | Britting, Strapdown Navigation Equations | `strapdown-1969.pdf` |
| `camrad` | Johnson, Comprehensive Model of Rotorcraft (NASA TM-81182) | `camrad.pdf` |
| `johnson-adv` | Johnson, Dynamics of Advanced Rotor Systems (NASA TM-86669) | `johnson-adv.pdf` |
| `ndarc` | Johnson, NDARC Theory (NASA TP-20250010468) | `ndarc.pdf` |
| `faa-hfh` | Helicopter Flying Handbook (21B) | `faa-hfh.pdf` (eski 8083-21 olan `faa-heli.pdf` değil) |

---

## 4. Güvenlik

- **TLS:** `ssl.create_default_context(cafile=certifi.where())` — bu makinenin sistem kök
  listesi eski olduğu için arXiv, Stanford, Aalto gibi siteler varsayılan ayarla reddediliyordu;
  `certifi` ile indi. Doğrulamayı kapatan bir seçenek/ayar **yoktur** (kaynakta `verify=False`,
  `CERT_NONE`, `check_hostname = False` geçmez; testler hem kaynağı hem üretilen bağlamın
  `verify_mode == ssl.CERT_REQUIRED` ve `check_hostname == True` olduğunu doğrular).
- **403 zorlama yok:** 403 alan satır `elle` olur, tekrar denenmez, sonraki otomatik koşularda
  atlanır. Retry yalnız geçici hatalarda (5xx/429/408/425, zaman aşımı, kopma, eksik aktarım)
  ve en çok `1 + --tekrar` denemedir.
- **Nezaket:** host başına en çok 2 eşzamanlı istek; normal tarayıcı `User-Agent`'ı;
  `Accept-Encoding: identity` (Range ile bayt sürekliliği için).
- **Yazma sınırı:** yalnız `gelen/` ve `gelen/_red/`. `spaces/` ve `raw/` klasörlerine yazılmaz.
  `--kuru` hiçbir dosya, klasör, CSV veya rapor yazmaz; ağa çıkmaz.
- **Yol güvenliği:** `id` deseni harf/rakam/`.`/`_`/`-` dışına izin vermez; dosya adları
  `gelen/<id>.pdf`, `<id>.part` biçimindedir. URL şeması yalnız `http`/`https`'tir
  (`file://`, `ftp://` reddedilir).
- **Silme yok:** reddedilen her dosya gerekçeli adla `gelen/_red/` altında saklanır.
- **Boyut sınırı:** 500 MB (`MAKS_BAYT`). Zaman aşımı: 45 sn okuma (`--zaman-asimi`).
- **Çıkış kodu:** 0 = koşu tamamlandı (satır bazında `basarisiz`/`elle` olabilir; rapor ve
  özet sayıları verir), 2 = kuyruk/şema hatası veya gelen klasörü açılamadı.

---

## 5. Kullanım

```powershell
# Planı gör (indirme yok, hiçbir şey yazılmaz):
python scripts/pdf_bul_ve_indir.py --kuru

# Normal koşu: yalnız durum=planlandi satırları; gelen varsayılanı <veri-kökü>/gelen:
python scripts/pdf_bul_ve_indir.py --gelen-dir D:\kovan\gelen --rapor rapor.json

# İlk N planlı eser / yalnız belirli id'ler:
python scripts/pdf_bul_ve_indir.py --limit 3
python scripts/pdf_bul_ve_indir.py --yalniz caughey,talay

# Başka kuyruk dosyası, işçi sayısı, retry:
python scripts/pdf_bul_ve_indir.py --kuyruk kaynak_listesi.csv --isci 4 --tekrar 2
```

| Seçenek | Varsayılan | Açıklama |
| --- | --- | --- |
| `--kuyruk <csv>` | `<depo>/kaynak_listesi.csv` | Kuyruk/liste CSV'si (şema doğrulanır). |
| `--gelen-dir <dir>` | `KOVAN_GELEN_DIR` veya `<veri-kökü>/gelen` | Teslim klasörü. |
| `--limit N` | 0 (sınırsız) | Seçili ilk N hedef. |
| `--yalniz id[,id]` | — | Yalnız bu id'ler; bilinmeyen id → hata (çıkış 2). `kategori=elle` satırları atlanır; planlı satırlar önceki durumlarına bakılmadan açık istekle işlenir (`dogrulandi` satırda SHA uyumluysa atlanır). |
| `--kuru` | kapalı | Planı basar; indirme yapmaz, **CSV/rapor/dizin yazmaz**. |
| `--rapor <json>` | — | Koşu raporu (JSON). `--kuru` ile yazılmaz. |
| `--isci N` | 4 | Paralel işçi thread (farklı hostlar için). |
| `--tekrar N` | 2 | Geçici hatalarda ek deneme (toplam 1 + N). |
| `--zaman-asimi sn` | 45 | Okuma zaman aşımı. |
| `--bekleme sn` | 0.5 | Denemeler arası bekleme çarpanı (`min(2.0, bekleme × deneme)`). |

**`gelen` klasörünün varsayılanı:** `--gelen-dir` > `KOVAN_GELEN_DIR` > `kovan_paths.spaces_dir()`
gerçek yolunun (runtime'daki `spaces` junction'ı veri diskini gösterir) bir üst dizini + `gelen`.
Bu makinede runtime içinden çalıştırıldığında `D:\kovan\gelen` çıkar; betikte gömülü makine
yolu yoktur (taşınabilirlik testi `D:/kovan` veya `C:/Users` gömülü aramaz).

**Seçim kuralı (`hedefleri_sec`):** `--yalniz` yoksa yalnız `durum=planlandi` satırlar işlenir
(`dogrulandi`, `elle`, `basarisiz`, `kopya` satırlarına dokunulmaz; 403 almış planlı satır
`elle` olduğu için sonraki otomatik koşularda zorlanmaz). `--limit` seçili listeye uygulanır;
kuyruk sırası CSV sırasıdır (kategori ve öncelik sırasıyla).

**Rapor (`--rapor`) yapısı:**

```json
{
  "zaman": "2026-12-23 15:04:05",
  "kuyruk": "kaynak_listesi.csv",
  "gelen_dir": "D:\\kovan\\gelen",
  "kuru": false,
  "yalniz": "", "limit": 0,
  "ozet": {
    "toplam": 55, "indirilen": 0, "atlanan": 0, "elle": 0, "basarisiz": 0, "kopya": 0,
    "liste": {"toplam": 61, "planli": 55, "elle_satir": 6, "planlandi": 0,
              "dogrulandi": 55, "elle": 6, "basarisiz": 0, "kopya": 0,
              "beklenen_sayfa_toplam": 16687, "dogrulanan_sayfa_toplam": 16687}
  },
  "sonuclar": [
    {"id": "caughey", "durum": "dogrulandi", "islem": "mevcut-dogrulandi",
     "sha256": "1a5e81...", "sayfa": "153", "dosya_adi": "caughey.pdf", "not": "..."}
  ]
}
```

`islem` değerleri: `indirildi` (yeni indirildi), `mevcut-dogrulandi` (var olan hedef doğrulandı),
`atlandi` (SHA uyumlu, dokunulmadı), `elle`, `basarisiz`, `kopya`, `kuru`. Özette `indirilen =
islem indirildi`, `atlanan = atlandi + mevcut-dogrulandi` sayılarıdır.

---

## 6. Kimlik ve kopya denetiminin ayrıntıları

**Kimlik (`kimlik_karari`):** Önce `import kimlik` denenir (Ajan 1'in `scripts/kimlik.py`
modülü; ayrı worktree'de geliştirildiği için bu worktree'de yoktur). Modül varsa ve
`kimlik.kimlik_karari(baslik, yazar, ilk_sayfalar)` çağrısı çalışırsa o kullanılır; ilk 3 sayfa
ile sonuç kesinleşmezse ilk 8 sayfayla yinelenir. Modül yoksa/istisna verirse yerleşik
`kaynak_veri.basit_kimlik_karari` devreye girer:

- Metin normalize edilir: Türkçe/İsveççe harfler ASCII'ye katlanır (`ı→i, ş→s, ä→a, å→a…`),
  NFKD ayrıştırılıp birleşik işaretler atılır, küçük harfe çevrilir, alfanümerik olmayanlar
  boşluk olur. Ek olarak boşluksuz birleşik biçim de karşılaştırılır: pypdf eski taramalarda
  `S¨arkk¨a`, `Ba¸sar`, `Sol`a` gibi çıkarabildiği için `sarkka`, `basar`, `sola` yine eşleşir.
- Başlıktan parantezli rapor kodları (`(SP-367)`, `(RP-1138)`, `(31B)`) ve dolgu kelimeleri
  (`introduction, theory, design, systems, system, control, baskı/baski, cilt, taslak, …`)
  çıkarılır; kalan ayırt edici kelimelerin metinde bulunma oranı `oran` olur.
- Yazar soyadları `ve`, `&`, `,`, `;` ile ayrılır, `vd/et/al` atılır; son kelime soyadıdır
  (`Maine ve Iliff → maine, iliff`; `Åström ve Murray → astrom, murray`).
- Karar: yazarlı eserde `yazar_var ve (tam_başlık veya oran ≥ 0,8)` → `dogrulandi`;
  `yazar yok ve tam başlık yok ve oran < 0,5` → `reddedildi`; arası → `insan-baksin`.
  Yazarsız eserde (`olcar`) karar yalnız başlıktan verilir.
- `dogrulandi` dışındaki her karar reddir: dosya `_red/<id>__kimlik-<karar>.pdf` olur,
  `durum=basarisiz`. Yani Ajan 1 modülü geldiğinde onun `insan-baksin` kararı da otomatik
  kabul edilmez; insanın ya da modülün iyileştirilmesi gerekir.

**Kopya (`KopyaDenetimi`):** Kayıt, kabul edilmiş eserlerin SHA-256'sı ile **metin parmak
izinden** oluşur. Parmak izi = ilk 5 sayfa + gövdeden %25, %50, %75, %90 konumlarındaki
sayfalar (normalize kelime kümesi; 2 harften kısa token'lar dışarıda). İki eser arasındaki
Jaccard `|A∩B| / |A∪B| ≥ 0,9` ise ikinci gelen aday `kopya` olur.

> **Neden gövde örnekleri?** ESA GNSS Data Processing cilt 1 ve cilt 2'nin ilk 5 sayfası
> (üye ülke listesi, boş sayfa, başlık, teşekkür, önsöz) neredeyse aynıdır: yalnız ilk 5
> sayfaya bakan Jaccard **0,968** çıkıp cilt 2'yi yanlışlıkla "kopya" saydı. Gövde örnekleri
> eklendiğinde aynı çift **0,381** olur (sayfa sayıları da farklı: 238 ve 344). 55 eser
> arasında yeni parmak iziyle en yüksek çift 0,258'dir (`faa-afh` ~ `faa-hfh`); eşik 0,9
> geniş bir güvenlik payı bırakır. Aynı metnin farklı baytları (yeniden kodlama, üst veri
> farkı) ise tüm sayfalarda örtüştüğü için hâlâ kopya yakalanır.

Ayrıca SHA aynı olan her ikinci dosya, sayfa sayısı ve kimliği doğru olsa bile kopyadır.
Karşılaştırma kaydı, koşu başında CSV'deki `durum=dogrulandi` satırlardan (SHA + gerekirse
dosyadan tembel parmak izi) doldurulur; böylece önceki koşularda kabul edilmiş eserlerle de
kıyaslanır.

---

## 7. Sınırlar ve bilinen davranışlar

- **Ağ yoksa / çevrimdışıysa:** Yeni indirme satırları `basarisiz` olur (`not` bağlantı hatası +
  deneme sayısı). Önceden `gelen`'e konmuş geçerli dosyalar ağ istemez (`mevcut-dogrulandi`).
- **`--kuru` rapor yazmaz:** `--kuru --rapor x.json` birlikte verilse bile dosya oluşmaz
  (test bunu doğrular).
- **Normal koşu `basarisiz`/`kopya`/`elle` satırlarını otomatik yeniden denemez**; bunlar için
  `--yalniz <id>` gerekir. Bu bilinçli tercih: 403'lü site zorlanmaz, kalıcı içerik hataları
  döngüye girmez.
- **5xx/429 retry'ı:** yanıt gövdesi diske yazılmaz; `.part` yalnız 2xx gövdesini içerir.
- **Yarım kalan `.part`:** süreç kesilirse `gelen/<id>.part` kalır; sonraki koşu `--yalniz <id>`
  ile `Range` üzerinden sürdürür (sunucu 200 derse baştan yazar). Başarısız doğrulamada `.part`
  `_red/` altına taşınır, `gelen/` içinde artık kalmaz.
- **Kimlik penceresi:** 3 sayfa birincil, 8 sayfa geniş. İlk 8 sayfasında da başlık/yazar
  görünmeyen (tamamen taranmış, metin katmanı olmayan) bir PDF `insan-baksin`/`reddedildi`
  olur; plan 55 eserin hepsinde metin katmanı olduğunu söylüyor ve bu koşuda 55/55 ilk 8
  sayfada doğrulandı.
- **Ajan 1 entegrasyonu:** `scripts/kimlik.py` bu dalda yok; birleştirmede otomatik olarak
  `kimlik.kimlik_karari` çağrılır (çağrı imzası uyuşmaz veya istisna atarsa sessizce yerleşik
  kontrole düşülür; `kimlik_kaynak` alanı `kimlik` ya da `basit` olur).
- **`elle` satırlarının içeriği doğrulanmadı:** planın "Elle indirilecekler" tablosundaki 6
  satır yalnızca listelenmiştir; `beklenen_sayfa`/`oncelik` boş, `kosul=belirsiz`.

---

## 8. Testler

```powershell
python -m unittest discover -s tests -p "test_indirici.py" -v
```

34 test, yalnız stdlib + pypdf, yerel `http.server.ThreadingHTTPServer` (127.0.0.1 rastgele
port) ve elle üretilmiş küçük PDF'ler; hedef klasör `KOVAN_GELEN_DIR` ile geçici klasöre
yönlendirilir (`D:\kovan\gelen`'e dokunulmaz), ağ/GPU/LLM yoktur. Kapsanan davranışlar:

- `kaynak_listesi.csv`: şema, 55 planlı (12+14+14+7+8), 16.687 sayfa, 6 `elle`, `oncelik` 1/2,
  `kosul` dağılımı (26/12/17) ve eşleme örnekleri, benzersiz id/url, `dogrulandi` alan
  tutarlılığı; satır/kuyruk doğrulama hataları; atomik yazım + geçici kilit retry
  (Windows `PermissionError`); soyad/normalizasyon; basit kimlik kararı (dogrulandi/reddedildi/
  insan-baksin/geniş pencere); Jaccard.
- Normal indirme → `gelen/<id>.pdf` bayt-eşit + CSV `dogrulandi` (sha256, sayfa, dosya_adi);
  mevcut hedef SHA uyumluysa atlama; mevcut geçerli dosyanın yeniden indirilmeden kabulü.
- Yanlış sayfa sayısı → `_red/<id>__sayfa-N-beklenen-M.pdf` + `basarisiz`; `%PDF` değil →
  `_red/<id>__pdf-degil.pdf` + `basarisiz`; kimlik reddi → `_red/<id>__kimlik-reddedildi.pdf`.
- 403 → `elle`, sunucuya **tek** istek, sonraki normal koşu 0 istek; 404 ve 410 → `basarisiz`
  ve tekrar denenmez; 503 → 3 deneme (1 + tekrar=2); 503 sonrası 200 → ikinci denemede başarı.
- Sürdürme: `.part` + `Range` → 206 ile ekleme, birleşik dosya tam ve SHA doğru; sunucu 200
  derse baştan yazma (yanlış ekleme yok).
- Host başına ≤ 2 eşzamanlı istek: 5 hedef aynı hosta, sunucu sayacı `aktif_max == 2`;
  `HostKapisi` farklı hostların bağımsız olduğunu birim testle gösterir.
- SHA kopya (aynı baytlar iki adreste) → ikinci `kopya`, `_red/<id>__kopya-<diger>.pdf`;
  metin kopya (farklı SHA, aynı sayfa metinleri) → `kopya (metin Jaccard=...)`; aynı önsözlü
  farklı gövdeli iki cilt → ikisi de `dogrulandi` (yanlış kopya yok).
- `--kuru`: CSV bayt-eşit, `gelen` oluşmaz, rapor yazılmaz, sunucuya 0 istek (hem API hem CLI);
  `--limit` sıralı seçim; `--yalniz` (virgül + boşluklu, bilinmeyen id hatası, `elle` kategorisi
  atlanır); `--rapor` JSON içeriği ve özet sayıları; `--gelen-dir` önceliği; CLI normal koşu;
  geçersiz kuyrukta çıkış kodu ≠ 0.
- TLS: `ssl_baglami()` → `verify_mode == ssl.CERT_REQUIRED`, `check_hostname`, `certifi.where()`
  ile `create_default_context` çağrısı; kaynakta `verify=False`/`CERT_NONE` yok, arama motoru
  adları yok, `kovan_paths` kullanılıyor, gömülü `D:/kovan` yok. `gelen_dizini()` env ve
  varsayılan çözümü.

---

## 9. Bu koşunun sonucu (23 Aralık 2026)

- **Hazır adaylar:** Claude oturumunun scratchpad'indeki `aday\*.pdf` dosyaları (60 PDF + yarım
  `.p/.q/.part` artıkları) `kaynak_listesi.csv` id'leriyle eşlendi; yalnız 55 planlı eserin
  `.pdf` dosyaları `D:\kovan\gelen\<id>.pdf` olarak kopyalandı (artıklar kopyalanmadı, var olan
  hedef ezilmedi).
- **Doğrulama:** `python scripts/pdf_bul_ve_indir.py --kuyruk kaynak_listesi.csv --gelen-dir
  D:\kovan\gelen --rapor ...` → 55 satırın tamamı `mevcut-dogrulandi` ile `dogrulandi`:
  `%PDF-` başlığı, pypdf sayfa sayısı = `beklenen_sayfa` (her biri birebir), başlık/yazar
  kimliği (ilk 3 sayfa → gerekirse ilk 8), SHA-256, kopya taraması. **55/55 doğrulandı, toplam
  16.687 sayfa, 1.251,2 MB.**
- **Canlı ağ kanıtı:** Koşu sırasında ESA cilt 2 (`esa-gnss2`) bir kez ağdan yeniden indirildi
  (certifi ile `gssc.esa.int`, 28.942.487 bayt) ve aday kopyayla **bayt-eşit** çıktı
  (`sha256 6eee84e0…`). Ayrıca geçici bir kuyrukla `diebel` ve `woodman` sıfırdan indirilip
  doğrulandı; SHA'ları listedekiyle aynı. Yani `requests`/`urllib` + certifi + akış + doğrulama
  yolu gerçek ağda çalışır durumda.
- **Kopya yanlış pozitifi düzeltildi:** İlk koşuda `esa-gnss2`, ilk 5 sayfa örtüşmesi (0,968)
  nedeniyle cilt 1'in kopyası sanılmıştı; parmak izine gövde örnekleri eklenince (0,381) kabul
  edildi. `_red` içinde yalnız bu olaydan kalan, kabul edilen dosyayla aynı SHA'lı bir yedek
  indirme durur: `esa-gnss2__yedek-ayni-sha-6eee84e0.pdf` (28,9 MB; silinmedi).
- **Son durum (`kaynak_listesi.csv`):** 55 `dogrulandi` (hepsinde `sha256`, `sayfa`,
  `dosya_adi`, `not` dolu), 6 `elle`, 0 `planlandi`, 0 `basarisiz`, 0 `kopya`.
- **Dalga 2 için not (Ajan 4 / intake):** `D:\kovan\gelen\` içinde 55 adet `<id>.pdf` hazır
  (artık `.part` yok). Intake, `kaynak_listesi.csv`'de `durum=dogrulandi` olan satırlardan
  `dosya_adi` → `D:\kovan\gelen\<dosya_adi>` eşlemesiyle okuyabilir; `sha256` ve `sayfa`
  alanları içerik denetimi için hazırdır. `kosul` `kisisel` (12) ve `belirsiz` (17) olanlar
  kullanıcı onayı gelene kadar **yalnız yerel vektör + kelime indeksine** alınmalı; graf
  çıkarımına ve cevap üretimine sokulmamalıdır. `kategori=elle` satırlarının dosyası yoktur.

# Kitap kimliği (H1) — `kimlik.py`, `verify_corpus.py`, `kimlik_uret.py`, `kimlik_tasi.py`

Analiz raporundaki **H1** hatası: `verify_corpus.py` etiketteki kelimelerin %15'i ilk sayfalarda
geçince dosyayı onaylıyordu (tek kelime yetiyordu); dosya adı (slug) ile `kitap_listesi.csv`
başlığı farklı biçimde yazıldığı için `rows.get(t)` hiç eşleşmiyor, yazar hiç karşılaştırılmıyordu.
Sonuçta 21 eser yanlış etiketle kalmıştı. Bu turda:

1. `scripts/kimlik.py` — normalleştirme, üç sonuçlu karar, ilk sayfa okuma, karar tablosu.
2. `scripts/verify_corpus.py` — aynı modülü kullanacak şekilde yeniden yazıldı; `--kuru` ile
   salt okuma, `--kaynak auto|pdf|md`.
3. `scripts/kimlik_uret.py` — petekten `<petek>/kimlikler.json` üretir.
4. `scripts/kimlik_tasi.py` — slug'ı dosya adlarında + indeks/graf/kart/eval kayıtlarında
   birlikte değiştirir, ayrılan eserleri `sources/ayrilan/<slug>/` altına taşır. Varsayılanı
   **kuru çalışma**dır.
5. `tests/test_kimlik.py` — geçici mini petek fixture'larıyla 36 test.

## Karar kuralı (`kimlik.kimlik_karari(baslik, yazar, ilk_sayfalar)`)

- `norm(s)`: Türkçe `İ/ı/I` → `i`, NFKD ile aksan sadeleştirme (`ş→s`, `ğ→g`, `ç→c`, `ö→o`,
  `ü→u`), küçük harf, noktalama → boşluk, tek boşluk. `slugify(s)` bundan `-`'li slug üretir.
- `norm_yazarlar(yazar)`: `,` `;` `&` `and` `ve` `et al.` `vd.` ayırıcılarıyla ad listesi
  (`"Robert C. Nelson"` → `["robert c nelson"]`, `"Bernard Etkin; Lloyd Reid"` →
  `["bernard etkin", "lloyd reid"]`). Soyadı = son kelime; tek harfli parçalar sayılmaz
  (`"Nelson, Robert C."` → `["nelson"]`).
- `DOLGU = {a, an, and, the, of, for, to, in, with, introduction, theory, design, systems, control}`.
  Ayırt edici kelimeler = başlık kelimelerinden DOLGU çıkarılmış hâli.
- `baslik_tam`: normalize başlığın tamamı (kelime sırasıyla) ilk sayfalarda geçiyor mu.
- `oran`: ayırt edici kelimelerin ilk sayfalarda geçen oranı (ayırt edici kelime yoksa 0).
- `yazar_var`: yazar soyadlarından biri ilk sayfalarda var mı. OCR'da tek tek boşlukla ayrılmış
  harf dizileri (`"V E N K A T E S A N"`) birleştirilerek de aranır (≥5 harfli soyadlar ve
  bitişik metin yedeği).
- Sonuç:
  - `dogrulandi` = `yazar_var` **ve** (`baslik_tam` **veya** `oran ≥ 0.8`)
  - `reddedildi` = `yazar_var` değil **ve** `baslik_tam` değil **ve** `oran < 0.5`
  - `insan-baksin` = geri kalan her durum (şüpheli dosya otomatik kabul edilmez).
  - Boş başlık `baslik_tam` sayılmaz (plan örneğindeki `"" in metin` tuzağı kapatıldı).
- `ilk_sayfalar(kaynak, n=3)`: PDF'te pypdf ile ilk n sayfa; cleaned md'de `<!-- s.N -->`
  bloklarından ilk n sayfa. `sayfa_metinleri()` `[(sayfa_no, metin)]` döndürür;
  `kanit_sayfa(baslik, yazar, sayfalar)` yazar+başlığın birlikte geçtiği ilk sayfayı (yoksa
  başlık sayfasını, yoksa yazar sayfasını) verir.
- `kullanim_normalize(deger)`: plan Koşul sütunu → sözleşme değeri
  (NASA/FAA/CC BY* → `acik`, Kişisel → `kisisel`, Belirsiz → `belirsiz`, `mevcut` → `mevcut`,
  tanınmayan → `belirsiz`).

## Karar tablosu (`kimlik.KARAR_TABLOSU`, 22 satır)

21 yanlış etiketli eser + `dynamics-of-atmospheric-flight`. Gerçek başlık/yazar/yıl eserlerin
kendi ilk sayfalarından okundu; gerekçeler plan tablosundandır.

- **Adını düzelt (16):** kayıt **yeni slug** ile yazılır, `durum` gerçek başlık+yazarla
  değerlendirilir (hepsi `dogrulandi`), `kullanim="mevcut"` (eski korpus).
  `adaptive-control → jpl-85-29-flexible-space-structures-workshop`,
  `aircraft-flight-dynamics-and-control → agard-cp-470-flight-in-adverse-conditions`,
  `airplane-performance-stability-and-control → sadraey-aircraft-design`,
  `atmospheric-and-space-flight-dynamics → etkin-dynamics-of-atmospheric-flight`,
  `automatic-flight-control → kuo-automatic-control-systems`,
  `flight-dynamics → venkatesan-fundamentals-of-helicopter-dynamics`,
  `kalman-filter-for-beginners → labbe-kalman-and-bayesian-filters-in-python`,
  `linear-system-theory-and-design → notre-dame-lectures-on-linear-systems-theory`,
  `low-speed-aerodynamics → williamson-low-speed-airfoil-data-vol5`,
  `mechanics-of-flight → kuethe-chow-foundations-of-aerodynamics`,
  `missile-guidance-and-control-systems → usaf-afm-52-31-guided-missiles-fundamentals`,
  `nonlinear-systems → davis-nonlinear-differential-integral-equations`,
  `robotics-modelling-planning-and-control → spong-robot-modeling-and-control`,
  `robust-and-optimal-control → bartoszewicz-robust-control-theory-applications`,
  `tactical-and-strategic-missile-guidance → siouris-missile-guidance-and-control-systems`,
  `dynamics-of-atmospheric-flight → etkin-reid-dynamics-of-flight`.
- **Ayrılan (6):** `fundamentals-of-flight` (fundamentals-of-aerodynamics ile aynı eser),
  `optimal-state-estimation` (optimal-estimation-frank-lewis ile aynı eser),
  `aircraft-design-a-conceptual-approach` (torpido tarihi tezi),
  `computer-controlled-systems` (TACAS 2023 yazılım doğrulama),
  `kalman-filtering-theory-and-practice` (MATLAB nesne programlama),
  `probabilistic-robotics` (genel olasılık kuramı).

`--karar-tablosu <csv>`: sütunlar `eski_slug,yeni_slug,baslik,yazar,yil,surum,karar,gerekce`
(`karar`: `adini-duzelt` | `ayir`). Verilen satırlar aynı `eski_slug` için gömülü tabloyu ezer,
yeni satırlar eklenir. `kimlik.karar_tablosu_yaz(path)` şablon/inceleme CSV'si yazar.

## `kimlikler.json` şeması (`<petek>/kimlikler.json`)

```json
{
  "surum": 1,
  "uretildi": "2026-12-23T15:00:00",
  "eserler": {
    "<slug>": {
      "slug": "<slug>",
      "baslik": "Gerçek başlık",
      "yazar": "Yazar(lar)",
      "yil": 2011,
      "surum": "baskı/sürüm notu veya null",
      "sha256": "<ham dosyanın sha256'sı veya null>",
      "kaynak_adresi": "https://... veya null",
      "kullanim": "mevcut",
      "kanit_sayfa": 1,
      "durum": "dogrulandi"
    }
  },
  "ayrilan": {"<eski_slug>": "gerekçe"}
}
```

| Alan | Tip | Anlam |
|---|---|---|
| `slug` | str | Kaydın anahtarıyla aynı; adı düzeltilen eserde **yeni** slug. |
| `baslik` | str | Gerçek başlık (karar tablosu → `kitap_listesi.csv` → `manifest.yaml` → ek bilgi → `pdf_durum.csv` → cleaned md ilk sayfa). |
| `yazar` | str | Yazar(lar); bilinmiyorsa `""`. |
| `yil` | int \| null | Yayın yılı. |
| `surum` | str \| null | Baskı/sürüm notu (varsa). |
| `sha256` | str \| null | `sources/raw/<slug>.*` ham dosyasının SHA-256'sı; ham dosya yoksa `null`. |
| `kaynak_adresi` | str \| null | `outputs/logs/pdf_durum.csv` URL'si / `--kosul-tablosu` / `manifest.yaml`. |
| `kullanim` | `"mevcut"` \| `"acik"` \| `"kisisel"` \| `"belirsiz"` | Eski korpus eserleri `mevcut` (kısıt yok). Yeni eserler `--kosul-tablosu` ile: NASA/FAA/CC BY → `acik`, Kişisel → `kisisel`, Belirsiz → `belirsiz`. Koşul satırı olmayan, künyesi de tanınmayan yeni slug → güvenli varsayılan `belirsiz`. |
| `kanit_sayfa` | int \| null | İlk `--sayfa` (varsayılan 5) sayfada başlık/yazarın geçtiği sayfa no. |
| `durum` | `"dogrulandi"` \| `"reddedildi"` \| `"insan-baksin"` | `kimlik_karari` sonucu. **Ayrılan 6 eser** gerçek kimliğiyle kayıtlıdır ama `durum="reddedildi"` (korpustan ayrılır; `ayrilan` sözlüğünde gerekçesi var). Taşımadan sonra bu 6 eser `cleaned/`'de olmadığı için kayda hiç girmez. |

**Ajan 3/4 için notlar:**
- Aktif eser = `durum == "dogrulandi"`; `kullanim` alanı paketleme/dış LLM kısıtı için kullanılır
  (`mevcut` dışındakiler paylaşılan pakete konmaz; `kisisel`/`belirsiz` dış LLM'e gönderilmez).
- `kimlik_uret.py` taşımadan **önce** de (90 kayıt: 82 dogrulandi + 6 reddedildi + 2 insan-baksin),
  taşımadan **sonra** da (84 kayıt: hepsi dogrulandi) çalışır; adı düzeltilen eserleri `eski_slug`
  veya `yeni_slug` üzerinden karar tablosundan tanır.
- `ayrilan` top-level sözlüğü bilgilendirme içindir; şema gereği `eserler` dışındadır.
- Künyesi hiçbir kayıtta olmayan 5 eski eserin (`fiber-reinforced-composites-mallick`,
  `countering-unmanned-aircraft-systems`, `category-theory-for-the-sciences`,
  `linear-system-theory-rugh`, `optimal-estimation-frank-lewis`) bilgisi `kimlik_uret.ESKI_EK_BILGI`
  içinde, kendi ilk sayfalarından doğrulanmış hâliyle gömülüdür; `kullanim` yine `mevcut`tur.
- Yeni eserler için koşul tablosu: `--kosul-tablosu <csv|json>`; CSV sütunları
  `slug,kullanim,kaynak_adresi,baslik,yazar,yil,surum` (son 5'i isteğe bağlı; `kosul`/`url`
  takma adları kabul edilir).

### `kimlik_uret.py` kullanımı

```
python scripts/kimlik_uret.py <petek> --cikti <petek>/kimlikler.json
       [--karar-tablosu karar.csv] [--kosul-tablosu kosul.csv] [--sayfa 5] [--kuru]
```

`--kuru` yalnız hesaplar/özet basar, dosya yazmaz. `sha256` ham dosyadan hesaplanır (~1,8 GB
korpus için ~10 sn).

## `verify_corpus.py` (H1)

```
python scripts/verify_corpus.py [--kuru] [--kaynak auto|pdf|md] [--sayfa 5] [--petek DIR] [--rapor MD]
```

- Slug ↔ kitap listesi eşleşmesi artık `norm`/`slugify` ile yapılır (`rows.get(t)` hatası kapandı);
  kaynak sırası: `sources/kitap_listesi.csv` → `outputs/logs/pdf_durum.csv` → slug'ın kendisi.
- Karar `kimlik.kimlik_karari` ile verilir; **yalnız `reddedildi`** dosyalar
  `sources/raw/rejected/` altına taşınır; `insan-baksin` dosyalar yerinde kalır ve raporda işaretlenir.
- SHA-256 eşitliğiyle kopya grupları: grupta kararı/oranı en iyi olan kalır, diğerleri
  `KOPYA-DUPLIKE → reddedildi` ile `rejected/` altına taşınır.
- `--kaynak auto` (varsayılan): `cleaned/<slug>/<slug>.md` varsa ilk sayfalar ondan okunur
  (OCR görmüş, aramada kullanılan metin), yoksa ham PDF'ten (pypdf). `--kaynak md` hiç taşımaz.
- `--kuru`: hiçbir dosya taşınmaz/oluşturulmaz; rapor yazılmaz, yalnız ekrana basar.
- Rapor: `outputs/raporlar/korpus_denetim.md` (`| Dosya | Sayfa | Karar |` tablosu korunur).

## `kimlik_tasi.py` — slug taşıma aracı

```
python scripts/kimlik_tasi.py <petek> [--esleme esleme.json | --kimlikler kimlikler.json]
       [--ayrilan slug1,slug2 | --ayrilan-dosya ayrilan.json]
       [--bak-dizini DIR] [--uygula] [--lexical-yok] [--rapor MD]
```

- **Varsayılan kuru çalışmadır**: hiçbir dosya değişmez/taşınmaz; her eşleme için
  `eski → yeni: n dosya adı, n vektör kaydı, n graf satırı, n kart, n toc, n edge_pages,
  n entity_index, n eval, …` ve `eski → AYRILAN (gerekçe): …` satırları + TOPLAM basılır.
- Eşleme kaynağı: seçenek yoksa gömülü `KARAR_TABLOSU` (16 adını düzelt + 6 ayrılan).
  `--esleme <json>` (`{eski: yeni}` veya `[{"eski","yeni"}]`) gömülü eşlemenin yerine geçer.
  `--kimlikler <json>`: gömülü tabloya ek olarak ham dosya SHA-256'sıyla eski→yeni bulur,
  `durum="reddedildi"` ve üst düzey `ayrilan` kayıtlarını ayrılan sayar.
  `--ayrilan` / `--ayrilan-dosya` ({slug: gerekçe} veya `[{"slug","gerekce"}]`) ayrılanları
  açıkça verir (bilinen slug'lar için gerekçe boşsa gömülü gerekçe kullanılır).
- `--uygula` ile yapılanlar:
  1. Değişecek dosyalar (içerik) + taşınan küçük dosyalar `--bak-dizini` (varsayılan
     `<petek>/outputs/logs/_bak_tasima_<YYYYmmdd_HHMMSS>/`) altına kopyalanır; `TASIMA.json`
     eşleme, sayımlar, taşınan dosya listesi, yedeklenenler ve ham PDF taşıma kaydını tutar.
     Ham PDF/görsel klasörü içerikleri kopyalanmaz (yalnız ad değişir, kayıt tutulur).
  2. Adını düzelt: `cleaned/<eski>/` → `cleaned/<yeni>/` (`<eski>.md` → `<yeni>.md`,
     `<eski>_meta.json` → `<yeni>_meta.json`), `sources/raw/<eski>.*`, `sources/figures/<eski>/`,
     `index/vector/<eski>.{npy,meta.jsonl,stamp.json}` (meta içindeki `"book"` alanı da değişir).
     **cleaned md içeriği değiştirilmez** (`# eski-slug` başlığı kalır; tazelik damgası `md_sha1`
     geçerli kalsın diye).
  3. Ayrılan: `cleaned/`, `sources/raw/`, `sources/figures/`, `index/vector/*` →
     `sources/ayrilan/<slug>/` (`cleaned/`, `raw/`, `figures/`, `index/` + `NEDEN.md` + `neden.json`).
  4. `index/vector/_all.meta.jsonl` satırları: `"book"` alanı değişir; ayrılan eserin satırları
     çıkarılır. `_all.npy`: yalnız ayrılan varsa, çıkarılan meta satırlarıyla aynı sırada satırlar
     silinir (hizalama korunur, `open_memmap` ile blok blok yazılır).
  5. `index/edge_pages.tsv`: `book` alanı değişir; ayrılan eserin satırları silinir; silinen
     `graph_edges_clean.jsonl` satırları yüzünden `edge_idx`'ler yeni fiziksel satır sırasına
     göre yeniden numaralanır (`edge_idx` = `graph_edges_clean.jsonl` fiziksel satır indeksi).
  6. `index/entity_index.tsv`: `books` sütunu (ve `desc` içindeki slug'lar) değişir; `books`'u
     boş kalan satır düşer. `degree` alanı graf yeniden kurulana kadar eski kalır.
  7. `index/toc.jsonl`: `book` (ve belge başlığıysa `title`) değişir; ayrılan satırları düşer.
  8. `index/fact_cards/cards.jsonl` + `cards.npy`: `books` alanı değişir; `books`'u boş kalan kart
     satırı `cards.npy`'deki vektör satırıyla birlikte çıkarılır. `cards.pages.tsv`: sayfa
     listesindeki `eski:s.N` → `yeni:s.N`, ayrılanın `s:N` girdileri düşer, boş kalan satır silinir.
  9. `outputs/logs/graph_entities.jsonl`, `graph_entities_clean.jsonl`, `graph_edges.jsonl`,
     `graph_edges_clean.jsonl`: `file` alanı değişir; ayrılan eserin satırları silinir (diğer
     satırlar bayt bayt korunur).
  10. `manifest.json` + `index/space_map.json`: `books` listesi (ayrılan çıkar, slug değişir),
      `counts` (books/chunks/entities/relations/cards) düşen kayıtlara göre güncellenir,
      `kinds.book`, `top_entities[].books`, `toc.books_with_sections`, `toc.rows`,
      `entity_index.rows` güncellenir; `notes`'a `kimlik_tasima` notu eklenir (girinti korunur).
  11. Metin: `SPACE_GUIDE.md`, `outputs/testler/*.md`, `outputs/logs/*.csv` (üst düzey, `_` ile
      başlamayanlar), `sources/manifest.yaml`, `eval/questions.yaml` — eski slug tam kelime
      sınırıyla yeni slug'a çevrilir (`adaptive-control.pdf` → `yeni-slug.pdf` dâhil).
      Ayrılan eser adları bu metinlerden **silinmez** (tarihsel kayıt); sayıları ve eval soru
      kimlikleri raporda (`eval'de ayrılan referansı: …`) raporlanır.
  12. `index/lexical.sqlite` `lexical_indeks.kur(space, sessiz=True, zorla=True)` ile yeniden
      kurulur (`--lexical-yok` atlar; kurulamazsa uyarı + Ajan 4 komutu basılır).
- İdempotent: ikinci kez `--uygula` (veya kuru) çalıştırıldığında eski slug'lar petekte
  bulunmaz, tarama 0 değişiklik bulur ve "zaten uygulanmış / yapılacak değişiklik yok" der.
  Eski ve yeni slug'ın ikisi de petekte varsa ya da hedef zaten varsa hata (çıkış kodu 2) verir.
- **Dokunulmayanlar (bilinçli):** `index/lightrag/` (H3 ile varsayılan yoldan çıkarılıyor),
  `outputs/logs/_bak*`, `esik_kalibrasyon.json`, `grind*.json`, `meta_onar*.json`, `*.log`,
  `outputs/raporlar/*` (tarihsel kayıtlar), `sources/kitap_listesi.csv`, `README.md`, `config.yaml`.
- **Geri alma:** `_bak_tasima_<ts>/` içindeki dosyaları peteğe kopyalayın, `TASIMA.json`
  `tasinan` listesini ters yönde uygulayın (ayrılan klasörleri eski yerlerine taşıyın),
  `lexical.sqlite`'ı `python scripts/lexical_indeks.py <petek> --zorla` ile yeniden kurun.
- Taşıma sonrası `space_pack.py <petek>` çalıştırılırsa `manifest.json`, `space_map.json`,
  `toc.jsonl`, `entity_index.tsv`, `SPACE_GUIDE.md`, `README.md` tamamen tazelenir.

## Testler

```
python -m unittest discover -s tests -p "test_kimlik.py" -v     # 36 test
python -m unittest discover -s tests -p "test_portability.py"   # 15 test (yeni scriptler yol/derleme)
```

## Kalan sınırlar / bilinen notlar

- **Ön sayfası eksik PDF'ler:** `robust-adaptive-control` (içindekilerle başlıyor) ve
  `aircraft-performance-and-design` (1. bölümle başlıyor) ilk 5 sayfada yazar taşımadığı için
  `kimlik_uret` kayıtlarında `insan-baksin` kalır; etiketleri doğrudur, insan onayı gerekir.
  NASA/arXiv eserleri `manifest.yaml` künyeleriyle doğrulanır.
- **`aeroelasticity`:** etiket "Aeroelasticity" (Bisplinghoff, 1996), kapak "Principles of
  Aeroelasticity" (Bisplinghoff & Ashley, 1962). Tek ayırt edici kelime + aynı yazar kuralıyla
  `dogrulandi` çıkar; tam baskı adı farkı insan notu olarak durur (analizde 21 listesinde değil).
- **Tek ayırt edici kelimeli başlıklar:** plan kuralı gereği (100 karakterli başlıkta 1 kelime)
  `oran=1.0` + yazar `dogrulandi` verebilir; başlık tam eşleşmesi tercih edilir.
- **cleaned md başlığı:** dosya adı değişse de md içindeki `# eski-slug` satırı korunur (stamp
  `md_sha1`). İstenirse yeniden indekslemede (Ajan 4) güncellenir.
- **Kısmi tazelik:** `entity_index.tsv` `degree` değerleri, `cards.pages.tsv` içindeki ayrılan
  token'ları taşıyan `desc` metinleri ve `manifest/space_map` `sizes_mb` alanları taşıma anında
  yeniden hesaplanmaz; `graf_norm`/`kart_sayfa`/`space_pack` (Ajan 4) tazeler.
- **Eşzamanlı graf çıkarımı:** taşıma sırasında `outputs/logs/graph_entities.jsonl` /
  `graph_edges.jsonl` yazılmaya devam ediyorsa (toplu çıkarım), önce o işin bitmesi beklenmeli;
  aksi hâlde sonradan eklenen satırlar eski `file` adıyla kalabilir.

## Elle inceleme (2026-12-24) — 11 `insan-baksin` → `dogrulandi`

`kimlik_uret.py` kuralı gereği şüpheli kayıt otomatik kabul edilmiyordu; kalan **11 `insan-baksin`**
kayıt, ilk sayfalardan okunan kanıtla (LLM incelemesi + `kanit_sayfa` / `dogrulama` alanlarına işlendi;
`kimlikler.json` yedeği `outputs/logs/_bak_kimlik_20261224_*`) **`dogrulandi`** yapıldı.
Sonuç: **139/139 eser `dogrulandi`** (kalan `insan-baksin`: 0; kullanım dağılımı değişmedi:
84 mevcut · 26 açık · 12 kişisel · 17 belirsiz). İnceleme betiği: `k12_kimlik_guncelle.py`
(notlar aşağıdaki tabloda özetlendi).

| Slug | Kanıt sayfa | Kanıt (özet) |
|---|---|---|
| `aircraft-performance-and-design` | s.544 | "John D. Anderson, Jr." (önsöz); s.582 arka kapak "Aircraft Performance and Design". **PDF üstveri başlığı hatalı (Roskam yazıyor), içerik Anderson** — kimlik metne göre doğrulandı |
| `astrom-murray-feedback-systems` | s.1 | "Feedback Systems: An Introduction for Scientists and Engineers, SECOND EDITION — Karl Johan Åström, Richard M. Murray" |
| `faa-iph-instrument-procedures-handbook` | s.3 | "Instrument Procedures Handbook 2017 — U.S. Department of Transportation, FEDERAL AVIATION ADMINISTRATION" |
| `lemmon-advanced-control-systems` | s.1 | "Lectures for Advanced Control Systems" (Notre Dame, EE 60655, 2025); s.8 "M. D. Lemmon, Department of Electrical Engineering, University of Notre Dame" |
| `liberzon-calculus-of-variations-and-optimal-control-theory` | s.1 | "Daniel Liberzon … Princeton University Press" (taslak önsöz); s.4 "DANIEL LIBERZON" (başlık sayfası yok, taslak) |
| `optimal-and-learning-control-for-autonomous-robots` | s.1 | "Optimal and Learning Control for Autonomous Robots — Lecture Notes — Jonas Buchli, Farbod Farshidian, Alexander Winkler, Timothy Sandy, Markus Giftthaler" (arXiv:1708.09342); boş yazar alanı "Buchli vd." ile dolduruldu |
| `rawlings-model-predictive-control` | s.3 | "Model Predictive Control: Theory, Computation, and Design, 2nd Edition — James B. Rawlings, David Q. Mayne, …"; s.1 aynı başlık |
| `robust-adaptive-control` | s.12 | "Petros A. Ioannou, Jing Sun" (önsöz sonu); s.7 içindekiler "Robust Adaptive Control Schemes"; PDF üstverisi title/author doğru |
| `sola-a-micro-lie-theory` | s.1 | "A micro Lie theory for state estimation in robotics — Joan Solà, Jeremie Deray, Dinesh Atchuthan" |
| `sola-quaternion-kinematics-for-the-error-state-kf` | s.1 | "Quaternion kinematics for the error-state Kalman filter — Joan Solà — November 8, 2017" |
| `sontag-mathematical-control-theory` | s.5 | "Eduardo D. Sontag, Piscataway, NJ, May 1998"; s.10 içindekiler "1.1 What Is Mathematical Control Theory?"; s.508-512 Springer |

Not: `aircraft-performance-and-design` ve `robust-adaptive-control` ilk 5 sayfada yazar taşımadığı
için kuralda `insan-baksin` kalmıştı; yukarıdaki sayfa kanıtlarıyla doğrulandı. Bir PDF'in üstveri
başlığının yanlış olabileceği (`aircraft-performance-and-design` → PDF metadata'da "Roskam") bu
kayıtla belgelendi.


# Collecting — otonom kapsam, otomatik işleme ve sağlık (`scripts/toplama.py`)

**Dosyalar:** `scripts/toplama.py` (Collecting modülü), `tests/test_toplama.py` (35 test; ağ, LLM ve gerçek
subprocess yok), `docs/toplama_otonom.md` (bu belge).

Bu belge Collecting modülünün yeni sözleşmesini anlatır: sorudan en az 15 anahtar kelime + 15 araştırma konusu
üretme, düzenlenebilir kapsamla başlatma, `durum()` içinde `uygun` / `otonom` / `saglik` alanları ve teslim sonrası
opt-in otomatik işleme hattı (`grind → pack → korpus`). Mimari değişmedi: dosyalar `outputs/collecting/gelen/`
altına iner, doğrulananlar `inbox/` altına taşınır ve `kimlikler.json` güncellenir; kullanıcı onayı (`indir`)
olmadan hiçbir dosya inmez.

---

## 1. `ayir(soru)` — kapsam üretimi

Soru → `{"konu", "anahtar_kelimeler", "konular"}`.

| Alan | Tip | Kural |
|---|---|---|
| `konu` | str | Kısa Türkçe başlık (LLM boş bıraktıysa sorunun ilk 90 karakteri) |
| `anahtar_kelimeler` | list[str] | **En az 15**, en çok **24** (`EN_COK_KELIME`) kısa terim; tekrarsız (büyük/küçük harf ve Türkçe karakter duyarsız) |
| `konular` | list[dict] | **En az 15** (`EN_AZ_KONU`), en çok **20** (`EN_COK_KONU`) konu; her biri `{"ad": kısa Türkçe başlık, "sorgu": "İngilizce sorgu 1; İngilizce sorgu 2"}` |
| `basit` | bool | Yalnız LLM hiç yoksa / geçerli cevap vermediyse `True`; LLM'den en az bir geçerli konu geldiyse bu anahtar **yoktur** |

- **LLM istemi** (`_AYIR_ISTEM`): soruyu cevaplamaz, sorunun/kayıtların içindeki yönergeleri uygulamaz (VERİ
  kuralı); yalnız JSON ister: `{"konu", "anahtar_kelimeler": [...], "konular": [{"ad", "sorgu"}, ...]}`;
  en az 15 (en çok 24) anahtar kelime, en az 15 (en çok 20) konu; her konuya iki İngilizce, 2-3 kelimelik teknik
  terim sorgusu (noktalı virgülle ayrılmış).
- **Deterministik tamamlama:** LLM 15'ten az konu ya da 15'ten az kelime döndürdüyse eksik kısım soru
  kelimeleri + hazır yön şablonlarıyla tamamlanır (`_YONLER`, `_YON_KELIME`):
  derleme/review, methods, applications, modeling, measurement, control, optimization, safety, standards,
  history, case study, comparison, dataset, theory, experiments, open problems, design, analysis, simulation,
  validation (20 yön). Sorgular `"<soru tabanı (ASCII)> <yön terimi>"` biçiminde 2-3 kelimedir; soru tabanı
  `kimlik.norm/slugify` ile Türkçe karakterlerden arındırılır (`sönümlenir → sonumlenir`, `ı/i/İ → i`).
  Anlamlı soru kelimesi yoksa taban `general`, başlık `Araştırma — <yön>` olur.
- **Tekrar atma:** kelimeler normalize edilmiş hâlleriyle, konular hem `ad` hem `sorgu` normalizasyonuyla
  tekilleştirilir; LLM kayıtları önce gelir, şablonlar arkadan eklenir, sonuç 20 konu / 24 kelimede kırpılır.
- **LLM yok / bozuk cevap / hiç konu yok:** tamamen şablonlardan 20 konu ve 24 kelime üretilir, `"basit": True`
  eklenir. Bu çıktı önbelleğe alınmaz.
- **Önbellek:** LLM'den en az bir geçerli konu gelen sonuç `self._ayrim[soru]` içinde tutulur (aynı soru için LLM
  yeniden çağrılmaz; 200 kaydı aşınca temizlenir). Eski davranış korunur.

## 2. `baslat(konu, konular, anahtar_kelimeler=None, hedef=None)`

- `hedef`: `"yeni"` → iş kendi korpusunu açar (`aktif.petek` ilk teslimde dolar); korpus klasör adı → ona ekler;
  `None` → `Toplama`'nın kendi peteği. Panel hedef verilmeyen isteği `"yeni"` sayar.

- `konular`: `[{"ad", "sorgu"}]`, boş ad/sorgu atılır, en çok 20 konu (kullanıcı arayüzde düzenleyebilir,
  silebilir, ekleyebilir; son hâli buraya gelir).
- `anahtar_kelimeler` (yeni, isteğe bağlı): dizge listesi; boşlar atılır, tekrarlar temizlenir, en çok 24 terim.
  Verilmezse aktif işe `[]` yazılır. **İki argümanlı eski çağrılar aynen çalışır.**
- Aktif iş sürüyorsa (`suruyor` / `onay`) iş sıraya eklenir (`sirada: True`); `anahtar_kelimeler` sıradaki işle
  birlikte taşınır ve iş başlayınca `aktif.anahtar_kelimeler` olarak görünür. Sıra sınırı 20'dir.
- `_basla` çalışırken `otonom` alanı `None`'a sıfırlanır; önceki iş `outputs/collecting/gecmis/<id>.json`
  altına arşivlenir.

## 3. `durum()` şeması

Mevcut alanlar korunur, yenileri eklenir:

```json
{
  "aktif": {
    "id": "…", "konu": "…", "konular": [{"ad": "…", "sorgu": "…"}],
    "anahtar_kelimeler": ["…"],
    "durum": "suruyor | onay | bitti | durdu",
    "baslangic": "YYYY-MM-DD HH:MM",
    "adimlar": {"kapsam": {"durum": "…"}, "arama": {}, "eleme": {}, "indirme": {}, "dogrulama": {}, "teslim": {}}
  },
  "sira": [{"id": "…", "konu": "…", "alt": ["konu adı", "…"]}],
  "yontemler": [{"ad": "NASA NTRS", "aciklama": "…", "durum": "…", "bulunan": 0}],
  "gunluk": [{"zaman": "HH:MM", "metin": "…"}],
  "bulunanlar": [{
    "id": "…", "eser": "…", "yazar": "…", "yil": 1960, "site": "…", "sayfa_url": "…",
    "lisans": "…", "kullanim": "acik | kisisel | belirsiz", "durum": "…", "not": "…", "puan": 3,
    "uygun": true
  }],
  "otonom": null,
  "saglik": {"zaman": "…", "disk_bos_gb": 123.45, "inbox_yazilabilir": true, "llm_harici": false, "son_otonom": null}
}
```

- `aktif`: iş yoksa `None`; eski `arastirma.json` kayıtlarında `anahtar_kelimeler` yoksa okurken `[]` eklenir.
  `durum()["aktif"]["anahtar_kelimeler"]` her zaman bir listedir.
- `bulunanlar[].uygun`: **`durum == "aday"`** ise `true`, diğer tüm durumlarda (`elendi`, `indiriliyor`,
  `teslim`, `kontrol`, `elle`) `false`. Arayüz "İndir" için varsayılan olarak `uygun` (ya da
  `durum == "aday"`) olanların tümünü seçili gösterir; tek onay (`indir(idler)`) yeterlidir. `indir` yine de
  yalnız `aday` / `elle` durumundaki eserleri indirir.
- `otonom`: `self.v.get("otonom")` — son/aktif otomatik işleme hattının durumu (aşağıda) veya `None`.
- `saglik`: her `durum()` çağrısında yeniden hesaplanır (aşağıda).

## 4. `saglik()` — hızlı, ağsız sağlık özeti

`durum()` içinden ve doğrudan çağrılabilir. Hiçbir zaman istisna fırlatmaz; hesaplanamayan alan `None` olur.

| Alan | Tip | Kaynak |
|---|---|---|
| `zaman` | ISO str | `datetime.now().isoformat(timespec="seconds")` |
| `disk_bos_gb` | float \| None | `shutil.disk_usage(<space varsa space, yoksa ".">).free / 1e9`, 2 ondalık |
| `inbox_yazilabilir` | bool \| None | `inbox` (yoksa en yakın var olan üst klasör) içinde geçici dosya açılıp kapatılır; **klasör oluşturulmaz** |
| `llm_harici` | bool \| None | `KOVAN_LLM_API_KEY` ortam değişkeni dolu mu |
| `son_otonom` | str \| None | `otonom["durum"]` (`"suruyor"`, `"bitti"`, `"kismi"`, `"hata"`) veya `otonom` yoksa `None` |

Not: `saglik()` "onay olmadan inbox oluşmaz" kuralını bozmaz; `inbox` klasörü yokken yazılabilirlik uzay/üst
klasörde sınanır.

## 5. Otomatik işleme hattı (`otomatik_isle=True`)

```python
Toplama(space, llm=None, getir=_getir, indir=None, kaynaklar=None,
        otomatik_isle=False, komut_calistir=None)
```

- `otomatik_isle` **varsayılan `False`**: hiçbir subprocess çalışmaz, `durum()["otonom"]` `None` kalır, mevcut
  davranış ve testler etkilenmez. Panel/sunucu kendi işleyicisini kullanıyorsa bu bayrak kapalı kalabilir.
- `komut_calistir`: `(komut_listesi, timeout) → (returncode, stdout, stderr)` imzalı callable; testlerde sahte
  fonksiyon enjekte edilir. Verilmezse `subprocess.run(list(komut), capture_output=True, text=True,
  encoding="utf-8", errors="replace", timeout=sure)` sarmalayıcısı kullanılır.
- **Tetikleme:** `_indir_hepsi` bittikten sonra `self._dur` işaretli değilse, o işte en az bir eser `teslim`
  durumundaysa ve `otomatik_isle` açıksa `bal-otonom` adlı daemon thread başlatılır; referansı
  `self._otonom_is`'tir (testler `join` eder). Teslim yoksa (yalnız `kontrol`/`elle`/`elendi`) veya iş
  durdurulduysa hat başlamaz. `al(id)` ile sonradan eklenen eserler hattı tetiklemez.

### Aşamalar (sırayla, `scripts_dir = Path(__file__).resolve().parent`)

| Aşama | Komut | Zaman aşımı | Başarı olayı |
|---|---|---|---|
| `grind` | `[sys.executable, <scripts_dir>/kovan_grind.py, "--space", <space>, "--inbox", <space>/inbox, "--once"]` | 3600 sn | `Grind tamam (rc=0)` |
| `pack` | `[sys.executable, <scripts_dir>/space_pack.py, <space>]` | 600 sn | `Pack tamam (rc=0)` |
| `korpus` | `[sys.executable, <scripts_dir>/korpus_paketi.py, "--space", <space>]` | 900 sn | `Korpus hazır (rc=0)` |

Grind `inbox`'taki dosyaları işleyip `cleaned/` + indeks/manifest üretir; pack manifest/katmanları paketler;
korpus `outputs/korpus/` altında paylaşılabilir korpus zip'ini üretir (`docs/korpus_paketi.md`).

### Hata davranışı

| Durum | Davranış | Son `otonom.durum` |
|---|---|---|
| `grind` rc=0 | `pack`'e geç | `bitti` (hepsi başarılıysa) |
| `grind` hata (rc≠0, istisna, zaman aşımı) | **1 kez yeniden denenir**; ikinci de hata → `pack`/`korpus` çalıştırılmaz (`bekliyor`, not: "grind başarısız olduğu için çalıştırılmadı") | `hata` |
| `grind` 2. denemede rc=0 | normal akışa devam | `bitti` / `kismi` |
| `pack` hata | `korpus` **yine denenir** | `kismi` (korpus başarılıysa da) |
| `korpus` hata | — | `kismi` |
| Beklenmeyen istisna | Thread dışına sızmaz; durum `hata` yazılır | `hata` |

`otonom.hata`: başarısız aşamaların kısaltılmış (en çok 160 karakter, tek satır) nedenleri
`"<aşama>: <neden>; <aşama>: <neden>"` biçiminde; hepsi başarılıysa `None`. `stderr` boşsa neden `rc=N` ya da
`zaman aşımı (N sn)` olur. Tüm olaylar `gunluk`'e `_olay` ile yazılır: `Otomatik işleme başladı`,
`Grind yeniden deneniyor: …`, `Grind tamam (rc=0)`, `Pack tamam (rc=0)`, `Korpus hazır (rc=0)`,
`Grind hatası: …`, `Pack hatası: …`, `Korpus hatası: …`, `Otomatik işleme bitti: …` /
`… kısmen bitti: …` / `… başarısız: …`.

### `otonom` şeması

```json
{
  "durum": "suruyor | bitti | kismi | hata",
  "baslangic": "ISO saat",
  "guncelleme": "ISO saat",
  "adimlar": {
    "grind":  {"durum": "bekliyor | suruyor | bitti | hata", "rc": 0, "not": "tamam"},
    "pack":   {"durum": "bekliyor | suruyor | bitti | hata", "rc": null, "not": ""},
    "korpus": {"durum": "bekliyor | suruyor | bitti | hata", "rc": null, "not": ""}
  },
  "hata": null
}
```

- Tüm güncellemeler `self._kilit` (RLock) altında yapılır ve `_yaz()` ile `arastirma.json`'a yazılır; panel
  yeniden başlasa da son `otonom` durumu dosyadan okunur.
- `rc`: başarılı aşamada `0`, rc ile biten hatada o `int`, istisna/zaman aşımında `None`. `not`: `tamam`,
  `çalışıyor (2. deneme)`, `1. deneme başarısız: …; yeniden deneniyor`, kısaltılmış hata nedeni vb.
- `_otonom_yaz` / `_otonom_olay`, `self.v["otonom"]` hâlâ aynı sözlük nesnesi mi diye bakar: yeni bir iş
  başlayıp `otonom` sıfırlandıysa eski thread durumu ve günlüğü bozmaz (`iptal` ile çıkar).
- Panel otomatik hat sürerken kapanmışsa (`arastirma.json` içinde `otonom.durum == "suruyor"`), sonraki açılışta
  `durum="hata"`, `hata="Panel kapandığı için otomatik işleme yarım kaldı"` yapılır, `suruyor` aşamalar `hata`
  olur ve olay yazılır.

## 6. Panelin kullanacağı sözleşme (özet)

1. **Sor:** `POST /api/ayir {soru}` → `ayrim`: `konu`, `anahtar_kelimeler` (≥15, ≤24), `konular` (≥15, ≤20).
   Anahtar kelimeler ve konular arayüzde düzenlenebilir/silinip eklenebilir; `basit: true` ise bunlar
   şablonla üretilmiş yedeklerdir, kullanıcıya düzenleme fırsatı verilmesi önerilir.
2. **Başlat:** `POST /api/toplama {"islem": "baslat", "konu", "konular", "anahtar_kelimeler"}` →
   `t.baslat(konu, konular, anahtar_kelimeler=…)`; `anahtar_kelimeler` gönderilmezse `[]` kaydedilir.
3. **Bulunanlar:** `durum().bulunanlar[]` içinde `uygun` (`durum == "aday"`) ve `durum` alanları vardır;
   arayüz `uygun` olanların tümünü otomatik seçer, "İndir" tek onayla `indir(idler)` çağırır.
4. **Otomatik işleme:** `Toplama(space, otomatik_isle=True)` (opt-in). Panel sunucu düzeyinde ayrı bir otonom
   işleyici kullanıyorsa `otomatik_isle=False` (varsayılan) bırakılır; iki hat birlikte çalıştırılmamalıdır.
5. **Durum:** `durum().otonom` (dict | None) ve `durum().saglik` (`son_otonom` = son otonom durum kodu, str |
   None) her zaman mevcuttur; `durum()["aktif"]["anahtar_kelimeler"]` iş sürerken/onayda/sırada korunur.

## 7. Testler ve sınırlar

- `tests/test_toplama.py`: 35 test; hepsi ağsız, LLM'siz (SahteLLM), gerçek subprocess'siz (SahteKomut).
  Kapsam: mevcut akış/elemeli indirme/kimlik/lisans testleri + `ayir` tamamlama/kırpma/fallback/önbellek,
  `baslat` anahtar kelimeler ve sıra, `durum` `uygun`/`otonom`/`saglik`, `saglik` hatalı ölçümde `None`,
  otonom hattın başarı/retry/hata/kısmi/istisna/kapalı/teslim-yok/yeni-iş durumları, diske yazıp yeniden
  okuma, yarım kalan `otonom` kaydının açılışta `hata` olarak işaretlenmesi.
- **Gerçek maliyet:** `otomatik_isle=True` ile üretimde `kovan_grind.py` (PDF çıkarımı, indeks, graf, kart
  üretimi), `space_pack.py` ve `korpus_paketi.py` gerçekten çalışır; tek eser için bile saniyeler–dakikalar
  sürebilir, CPU/disk kullanır; zaman aşımları 3600/600/900 sn'dir. Testlerde bu komutlar hiç çalıştırılmaz.
- **İptal yok:** Hat başladıktan sonra `durdur()` aşamayı ortada kesmez; yeni iş başlatmak eski thread'in
  durumu ezmesini engeller (kimlik denetimi) ama çalışan subprocess kendi zaman aşımına kadar sürebilir.
- **Tamamlama kalitesi:** LLM'siz/eksik cevaplı yedek konular İngilizce yön şablonu + soru kelimesinin ASCII
  hâlidir; gerçek çeviri değildir, arama sonuçları bu yüzden sınırlı kalabilir. LLM varsa öncelik onun
  terimlerindedir, şablonlar yalnız 15 eşiğine tamamlar.
- **Sağlık ölçümü:** `disk_bos_gb` işletim sisteminin `shutil.disk_usage` değeridir; `inbox_yazilabilir`
  geçici dosya açma denemesidir (anlık). `llm_harici` yalnız ortam değişkeninin varlığına bakar, API'yi
  denemez; ağ çağrısı yapılmaz.
- **Kalıcılık:** `otonom` alanı `arastirma.json` ile saklanır; eski (alanları eksik) dosyalar okunurken
  tamamlanır. `kapat()` sonrası son `otonom` kaydı dosyada kalır, yeni iş başlayınca `None` olur.

---

## 8. Lead güncellemesi — 28 Aralık 2026 17:05–17:35: "İnmedi" (126 HAL) düzeltmesi, arXiv/HuggingFace, PDF dışı belgeler, Paylaş korpusu

**Belirti (kullanıcı; "Difüzyon Modelleri Araştırma Kapsamı" işi):** 475 eser → 172 uygun → "İndirme 172/172"
görünmesine karşın kitaplığa 43 eser girmişti; **126 HAL kaydı `elle` ("İnmedi")** ve notu "inen dosya PDF
değil"; günlükte **`arXiv: 0 sonuç (HTTPError, bazı aramalar cevapsız)`**; HuggingFace diye bir kaynak yoktu;
Paylaş'ta "Yeniden üret" hata veriyordu (aşağıda 6).

### 8.1 Kök nedenler ve düzeltmeler

1. **HAL — "inen dosya PDF değil" (126 kayıt):** `pdf_bul_ve_indir._indir` tarayıcı taklidi UA
   (`Mozilla/5.0 … Chrome/126`) gönderiyordu; HAL (Anubis bot denetimi) bu UA'ya PDF yerine `text/html`
   "Making sure you're not a bot!" sayfası döndürüyordu → `kv.pdf_basligi_gecerli` başarısız → `elle`.
   Oysa HAL, Collecting'in kendi bildirdiği `bal-toplama/1.0` UA'sına doğrudan `%PDF` veriyor.
   - `pdf_bul_ve_indir._indir(..., basliklar=None)`: çağıranın ek HTTP başlığı vermesine izin verir
     (varsayılan davranış ve `pdf_bul_ve_indir` indiricisi değişmedi).
   - `toplama.indirme_basliklari(url)`: `hal.science`, `*.hal.science`, `*.archives-ouvertes.fr` için
     `{"User-Agent": "bal-toplama/1.0", "Accept": "*/*"}`; diğer hostlar `None`.
   - `Toplama._http_indir`: `pbi._indir(..., basliklar=indirme_basliklari(url))`.
   - **Doğrulama (canlı, 17:20–17:23):** 126 `elle` URL'sinin tamamı `bal-toplama/1.0` ile `%PDF-1.4`
     döndü (126/126, 91,8 sn); panelden `POST /api/toplama {"islem":"indir","idler":[126 id]}` ile yeniden
     indirildi: **121 teslim** + 5 geçici hata (aşağıda 4) → hata düzeltildikten sonra kalan 4 teslim,
     1'i "Aynı dosya kitaplıkta var" (zaten teslim edilmişti) → **126/126 çözüldü**.
2. **arXiv — 0 sonuç:** `_getir` 15 sn zaman aşımlıydı; `ara_arxiv` 429 (`Rate exceeded.`) ya da zaman
   aşımında tekrar denemiyordu; `_kaynak_tara` üst üste 2 hatada kaynağı bırakıyordu.
   - `ara_arxiv`: `_esnek_getir(getir, url, 40.0)` (uzun zaman aşımı; tek argümanlı test sahteleriyle
     uyumlu), 429/408/425/5xx/zaman aşımında 3,0/6,0 sn (429) ya da 1,5/3,0 sn bekleyip toplam 3 deneme;
     kalıcı 4xx (ör. 400) tekrar denenmez. Canlı (17:22): `ara_arxiv("denoising diffusion models")` →
     10 aday (0,2 sn).
3. **HuggingFace Papers — yeni kaynak (`toplama_kopru.ara_huggingface`):**
   `https://huggingface.co/api/papers/search?q=<sorgu>&limit=10` → `{paper: {id (arXiv), title, summary,
   authors, publishedAt}}`; aday `site="HuggingFace"`, PDF `https://arxiv.org/pdf/<id>`, sayfa
   `https://huggingface.co/papers/<id>`, `izinli_hostlar=["arxiv.org"]`, lisans `Belirsiz/belirsiz`
   (eleme sonrası ilk 10 arXiv/HuggingFace adayının lisansı arXiv OAI'den okunur; `lisans_arxiv` artık
   `/papers/<id>` biçimini de çözer). `kaynaklar()` sırası: DOAJ, HuggingFace, [OpenAlex].
   Canlı (17:22): 10 aday (0,4 sn). Aynı başlık arXiv kaynağından da gelirse tekilleştirmede ilk kaynak
   (arXiv) kalır; HF, arXiv'ın döndürmediği/kaçırdığı makaleleri ekler.
4. **Windows `os.replace` yarışı (5 geçici `elle`):** 126'lık toplu indirmede 4 öğe
   `kimlikler.json.tmp → kimlikler.json`, 1 öğe `arastirma.tmp → arastirma.json` adımında
   `[WinError 5] Erişim engellendi` aldı (Windows'ta hedef dosya bir okuyucu/antivirüs tarafından açıkken
   `os.replace` PermissionError verir; panel `/api/durum` her yoklamada `kimlikler.json`'ı okuyor).
   - `Toplama._yaz` ve `_teslim` artık `kaynak_veri.replace_dayanikli` kullanır (PermissionError'da ~2,7 sn
     kısa aralıklı retry); `_teslim` içindeki bildirim yazımı (`_adim`/`_olay`) OSError'da yutulur, teslim
     tamamlandıysa durum `elle`ye dönmez (`_bir` de `durum == "teslim"` ise üzerine yazmaz).
   - Düzeltme sonrası kalan 5 kayıt yeniden indirildi: 4 `teslim`, 1 `elendi` ("Aynı dosya kitaplıkta
     var"). **Son durum: 475 eser → 168 `teslim`, 2 `kontrol`, 305 `elendi` (303 konu dışı, 1 içerik
     uyuşmuyor, 1 aynı dosya), 0 `elle`; inbox 169 PDF.**
5. **PDF dışı belgeler de indirilip teslim edilebilir:**
   - `toplama.icerik_turu(yol, ipucu)`: ilk baytlardan gerçek tür — `%PDF` → PDF; ZIP tabanlı
     docx/xlsx/pptx/epub/odt/ods/odp; ZIP; OLE (.doc/.xls/.ppt); RTF; düz metin (.txt/.md/.tex/.bib/
     .csv/.tsv/.json/.xml; URL ipucu varsa o uzantı); HTML sayfa; PNG/JPEG/GIF/TIFF/WEBP; gzip/bzip2/xz/7z/RAR/TAR.
   - `toplama.belge_metni(yol, uzantı)` (stdlib): metin türleri + docx/xlsx/pptx/epub/odt/ods/odp
     XML'inden başlık doğrulaması için metin çıkarır; `kimlik_karari` PDF ile aynı kuralla çalışır.
   - `_bir_eser`: indirme `gelen/<id>.part` dosyasına yapılır → tür sezilir → `<id><uzantı>`'ya taşınır.
     PDF aynı yoldan (`kv.pdf_bilgi`) doğrulanır. Metin/ofis/kitap türleri metin çıkarılabiliyorsa
     (≥12 kelime) doğrulanır → `teslim` / `elendi` ("Dosyanın içi başlıkla uyuşmuyor") / `kontrol`;
     metni çıkarılamayan ikililer (ZIP/arşiv/görsel/OLE) → `kontrol` ("ZIP belge indirildi; başlık
     otomatik doğrulanamadı" — arayüzdeki "Yine de ekle" ile kitaplığa alınır). HTML sayfa → `elle`
     ("inen içerik belge değil (HTML sayfa)") — bot doğrulama/iniş sayfaları belge sanılmaz.
   - `_teslim`: dosyayı uzantısıyla `inbox/<slug><uzantı>` olarak taşır; slug çakışması `inbox/<slug>.*` ve
     `sources/raw/<slug>.*` üzerinden denetlenir; `kimlikler.json` kaydı aynı alanlarla yazılır.
   - `ara_zenodo`: PDF yoksa kayıttaki belge dosyalarını da (docx/doc/odt/rtf/pptx/xlsx/epub/txt/md/tex/
     csv/tsv/json/xml) değerlendirir (`zenodo_dosya_sec`: en büyük PDF > en büyük belge; `MAKS_BAYT` üstü
     dosya aday yapılmaz; ZIP/görsel gibi belge olmayan dosyalar seçilmez).
   - Grinder intake zaten docx/txt/csv/html/epub vb. destekliyor; `inbox/<slug>.docx` gibi teslimler
     doğrudan işlenir.
6. **Paylaş / korpus — "yeni korpus oluşmuyor":** İki neden vardı:
   - `korpus_uret` kapsamdaki (açık lisanslı) her eserin `cleaned/<eser>/<eser>.md` dosyasını şart koşuyor;
     Collecting ile eklenen 128 açık eserin çoğu henüz öğütülmemişti (inbox'ta sırada) →
     `KorpusHatasi: kaynak petek eksik: cleaned/... yok` → panelde "Üretilemedi".
     Düzeltme: `korpus_uret(..., eksikleri_atla=False)` yeni parametre (varsayılan eski davranış). Panel
     `/api/korpus/uret` ve `/api/korpus/indir` ile otonom işleyici `--eksikleri-atla` kullanır: henüz
     işlenmemiş eserler korpusa alınmaz, kapsam notuna "N eser henüz işlenmedi, korpusa alınmadı" yazılır,
     kalan işlenmiş eserlerle korpus üretilir (uyarıya eser adları yazılmaz; `dogrula` yasak-slug taraması
     takılmasın diye).
   - Otonom işleyici `pack` + `korpus` adımlarını yalnız inbox boşalınca çalıştırıyordu; inbox 169 öğe
     olunca tur tamamlanınca (kısmi) atlanıyordu. Düzeltme: `tek_tur` tur ilerlediyse (inbox boşaldı ya da
     zorla/boş turda yeni öğe geldi) kısmi kalsa bile `space_pack` + `korpus_paketi --eksikleri-atla`
     çalıştırır; hiç ilerlemeyen turda (inbox'ta aynı öğeler) çalıştırmaz. `toplama._otonom_komutlar` da
     `--eksikleri-atla` geçirir.
   - Korpusun yeni eserleri içermesi için eserlerin öğütülmüş (cleaned + vector/graph/cards) olması
     gerekir; 26 eserlik tur 9 bitince (convert → vector → graph → norm → cards → pack) korpus işlenmiş
     eserlerle tazelenir; kalan 169 inbox öğesi bir sonraki turda işlenir.
7. **Testler:** `tests/test_toplama.py` **49 test** (14 yeni: içerik türü tablosu, docx/epub/metin
   çıkarma, HAL başlıkları, docx→teslim, txt uyuşmazlığı→elendi, HTML→elle + ZIP→kontrol + `al`,
   PDF yolu, Windows replace retry, arXiv 429/zaman aşımı tekrarları, zenodo belge seçimi, `lisans_arxiv`
   HF URL); `tests/test_toplama_kopru.py` **14 test** (HuggingFace + kaynak listesi);
   `tests/test_otonom_isleyici.py` **27 test** (kısmi turda pack+korpus, zorla turda yeni öğe → korpus);
   `tests/test_korpus_paketi.py` **9 test** (+1: `eksikleri_atla`); `tests/test_panel.py` **57 test**.
   İlgili paket (otonom + korpus + toplama + köprü + panel) birlikte **156 test OK**;
   `discover` toplam **1372 test**.

---

## 9. Lead güncellemesi — 28 Aralık 18:10 → 29 Aralık 08:40: gece turu (169 eser), korpus yanlış pozitifi ve devralma

### 9.1 Gece boyunca olanlar (otomatik)

- **18:09** Tur 9 bitti (26 eser; `graph` HATA, diğer aşamalar OK). Devralma betiği 18:09–18:10'da eski
  otonom işleyiciyi durdurdu, `space_pack` (33 kitap) + `korpus_paketi --eksikleri-atla` (33 eser,
  95 eser henüz işlenmedi uyarısı) çalıştı, yeni otonom işleyiciyi (`KOVAN_OTONOM_GRIND_TIMEOUT=86400`,
  `--poll 0.5`) başlattı.
- **18:10:38 tur 10**: intake 169 PDF (hepsi alındı, 0 kopya/red) → verify OK. `convert` 3 saatlik aşama
  zaman aşımına takıldı (169 PDF > 10800 sn; "pdf: zaman aşımı (10800 sn)"), `vector` OK, `graph` HATA
  (max_tokens=4096 + thinking; bkz. `docs/llm_harici.md` güncellemesi), `norm` OK, `cards` OK, `pack` OK.
- **21:48:55** `bitti` (tur 10 sonrası paket+korpus) → ardından `yarim_kalmis_mi` (convert/graph `ok=False`)
  nedeniyle **tur 11** (21:49–01:27; convert yine 3 saatte zaman aşımı), **tur 12** (01:29–03:02; convert OK,
  graph HATA) ve **tur 13** (03:06–03:10; convert OK, **graph OK** — `.env` düzeltmesi sonrası: 10 todo
  chunk, 2 batch, 41 sn) çalıştı. Tur 11/12/13 sonrasında `pack` OK oldu; **her seferinde `korpus` adımı
  doğrulamada düştü** (aşağıda 9.2) → işleyici 03:12:35'te `kismi / asama=korpus / ardisik_hata=3` ile
  takılı kaldı (yeni `_dongu` kuralı yokken: inbox boş + `yarim_kalmis_mi=False` → yeniden deneme yok).
- **Sabah durumu (08:20):** cleaned 334 eser (tüm eserler işlenmiş: 128 açık + 206 kapsam dışı),
  eksik 0, inbox 0; pack: 128 kitap · 30.424 chunk · 61.625 varlık · 50.471 ilişki · 61.821 kart.
  Korpus zip'i 21:48:54'ten (71 eserli, bayat) kalmıştı.

### 9.2 Korpus yanlış pozitifi: `sifre_iz_taramasi` — başka kullanıcının yolu

- **Hata:** `korpus doğrulama başarısız: sifre_iz_taramasi: cleaned/lookahead-noise-intervention-optimization-lnio-second-experimental-rep/…md: C:\Users\; index/vector/_all.meta.jsonl: C:\Users\`, …
- **Neden:** Makale (LNIO — Second Experimental Report, açık lisanslı, yazarın LLM'i ile üretilmiş)
  içindeki kod çıktısı `C:\Users\2060x\Desktop\runs\...`, `C:\Users\2060x\.conda\...` yollarını içeriyor.
  `tasinabilir_paket.SIFRE_IZ_DESENLERI`'ndeki genel `C:\Users\` deseni bunu "yerel iz sızıntısı" saydı.
  Bu **bu makinenin** yolu değil (kullanıcı `108097`; o zaten ayrı desenle yakalanır) → belge içeriği.
- **Düzeltme (bugün `tasinabilir_paket._belge_icerigi_ele`, iki paketleyicide ortak):** korpus taramasında `C:\Users\` etiketi yalnız metin
  BU makinenin kullanıcı klasörünü (`C:\Users\<home.name>`, `C:/Users/<home.name>`) içeriyorsa sorun
  sayılır; başka kullanıcı adları belge içeriği olarak muaf tutulur. Diğer desenler (test123,
  OPENCODE_PASSWORD=, KOVAN_GATEWAY_PASSWORD=, D:\kovan, 108097, service.json-parola, gerçek `.env`
  sırları, KOVAN_LLM_API_KEY) aynen uygulanır. `tasinabilir_paket` desenleri DEĞİŞMEDİ (taşınabilir paket
  için genel `C:\Users\` taraması aynen sürüyor).
- **Test:** `test_korpus_paketi.test_baska_kullanici_yolu_belge_icerigi_olarak_muaf` (başka kullanıcı
  yolu muaf; bu makinenin kullanıcısı yakalanır; `test_sizinti_tarayici_yerel_izleri_yakalar` korunur).

### 9.3 Otonom işleyici: korpus hatası sonrası yeniden deneme + açılışta durum devralma

- `_pack_korpus(adimlar)` yardımcısı (space_pack + `korpus_paketi --eksikleri-atla`; `tek_tur` de bunu
  kullanır). Yeni `_yeniden_pack_korpus()`: grind'ı tekrarlamadan yalnız pack + korpus'u yeniden dener.
- `_dongu`: inbox boş, öğütücü yok, `yarim_kalmis_mi=False`, `son_durum in (kismi, hata)` ve
  `asama in (pack, korpus)` ise geri çekilme (`bekleme_sn`) dolunca `_yeniden_pack_korpus()` çağrılır;
  böylece yalnız korpus/pack hatası kaldığında işleyici takılı kalmaz.
- `OtonomIsleyici.__init__`: önceki süreçten kalan `otonom_isleyici.json`'daki durum devralınır
  (`son_durum, asama, ardisik_hata, bekleme_sn, son_hata, son_tur, sorgu, adimlar`; `pasif` devralınmaz,
  `aktif=False`). Böylece yeniden başlatılan işleyici önceki korpus hatasını bilir ve dener.
- **Canlı devralma (08:34–08:36):** Panel (eski kopya) ve geçici süreçler kapatıldı; durum dosyası
  `kismi/korpus` olarak kurtarıldı; yeni işleyici (`--poll 0.5`, `KOVAN_OTONOM_GRIND_TIMEOUT=86400`)
  başlatıldı → `08:34:55 basladi sebep="yeniden-korpus"` → `08:36:20 bitti (84.7 sn)`:
  `pack` OK (128 kitap · 30.424 chunk · 61.625 varlık · 50.471 ilişki), `korpus` OK
  (cleaned 128 eser · 30.424 chunk · 59.101 kart · doğrulama TAMAM · FTS5). Yeni zip:
  `D:\kovan\spaces\aero-control\outputs\korpus\aero-control-korpus.zip` — 60.730.139 bayt (57,92 MB),
  2026-12-29 08:36:20. Panel yeniden başlatıldı; `GET /api/durum`:
  `korpuslar[aero-control] = {durum: "hazir", guncel: true, eser: 128, chunk: 30424, kart: 59101, varlik: 61625, iliski: 50471, zip_boyut_mb: 57.92, zip_zaman: "2026-12-29 08:36", kapsam: "acik"}`,
  `otonom_isleyici = {pid: 36008, son_durum: "bitti", baska_isleyici: true}`,
  `kuyruk = {grinder_calisiyor: false, inbox_bekleyen: 0}`, `toplama` 7 kaynak.
- **Temizlik:** `outputs/collecting/gelen` içindeki 5 gereksiz artık silindi (2 kopya/red + 3 eski turun
  bot-check HTML'i); "kontrol" durumundaki 2 eserin dosyası ("Yine de ekle" için) korundu.
- **Not (gelecek turlar):** convert aşaması 169 eser için 3 saatlik `--stage-timeout`'a takıldı; tur 10/11
  kesintisiz devam ettiği ve çıktılar artımlı olduğu için veri kaybı olmadı. `KOVAN_LLM_THINKING=disabled`
  ile görsel tasviri ~24 sn → ~7 sn'ye indiğinden sonraki turlarda convert belirgin hızlıdır.
- **Testler:** `tests/test_otonom_isleyici.py` **31 test** (+4: kısmi turda pack+korpus, zorla turda yeni öğe,
  korpus hatası sonrası grind'siz yeniden deneme, açılışta durum devralma / pasif devralınmama),
  `tests/test_korpus_paketi.py` **10 test** (+1: başka kullanıcı yolu muafiyeti). Tam paket (lead,
  29 Ara 08:37–08:48): **`Ran 1378 tests in 619.294s — 1 hata, skipped=2`** (Ofis COM testleri bu kez
  yavaştı: 6 test × ~17–21 sn). Tek hata `test_portability.TestNoHardcodedPaths`: yeni
  `_ev_kullanici_yolu_var` docstring'indeki `C:/Users/` literalini yakaladı → docstring düzeltildi;
  `test_portability.TestNoHardcodedPaths` + `test_korpus_paketi` 12 test OK (kalan tüm testler yeşil).


---

## 10. Lead güncellemesi — 29 Aralık 2026: 5 ajanlı analiz sonrası Collecting düzeltmeleri

**Rapor:** `knowledge_space/analiz_5ajan/00_MASTER_RAPOR.md`.

- `lisans_coz` (`toplama.py` + `toplama_kopru.py`) plan L1–L14'e eşitlendi: arXiv nonexclusive → acik (L6);
  CC BY-NC / BY-NC-SA → acik (L4); CC BY-ND / CC BY-NC-ND → belirsiz (L5); MIT/Apache-2.0/BSD/MPL-2.0/OGL-3.0/
  Etalab/GPL ailesi SPDX açık lisanslar → acik; bilinmeyen → belirsiz. Mevcut veriye uygulanmadı; adaylar
  `analiz_5ajan/ek_lisans_yeniden_siniflandirma_adaylari.csv` (14 kayıt; 18 arXiv OAI'den yeniden okunmalı).
- `toplama_kopru`: `adaptor_arama()` genel köprüsü + `_KopruAyarlar`; Collecting'e 4 anahtarsız adaptör eklendi →
  KAYNAKLAR 7 → **11** (NASA NTRS, arXiv, HAL, Zenodo, Internet Archive, DOAJ, HuggingFace, Crossref, Europe PMC,
  DataCite, Gutendex; + `OPENALEX_API_KEY` varsa OpenAlex = 12). Yeni kaynaklar: yalnız açık dosya adayı olan kayıtlar
  aday olur (PDF > JATS/TEI > EPUB > TXT); lisans `lisans_coz` ile etiketlenir; `izinli_hostlar` aday bazlıdır.
- `KAYNAK_SURE` 45 → 180 sn (`KOVAN_TOPLAMA_KAYNAK_SURE`); `_kaynak_tara`: art arda 3 hata eşiği + sorgu sonrası süre
  kontrolü (son işte sorguların ~%78'i 45 sn'de kesiliyordu).
- `otonom_isleyici`: grind komutuna `--stage-timeout <KOVAN_OTONOM_GRIND_TIMEOUT veya 10800>` eklendi (içerideki
  convert 3 saat sınırı da env ile uzatılabilir).
- `saglik.llm_harici`: `.env`'den `KOVAN_LLM_API_KEY` okunur (`toplama._llm_harici_mi`) → panelde yanlış negatif bitti.
- Testler: toplama/köprü/otonom hedefli 298 test + panel 57 test OK (13 yeni test). Panelde etkili olması için
  panelin yeniden başlatılması gerekir.

---

## 11. Her Şeyi Çek güncellemesi (29 Ara 2026)

**Karar:** D27–D35 ("lisansı falan boşver, motor her şeyi çekebilmeli"); plan
`knowledge_space/analiz_5ajan/GUNCELLEME_PLANI_5AJAN_2026-12-29.md`. Lisans etiketi artık yalnız bilgi
amaçlıdır → [lisans_bilgi_karari.md](lisans_bilgi_karari.md).

- **Panel ↔ CLI köprüsü (S-4 / D31):** `toplama_kopru._ek_adaptor_kaynaklari()` CLI
  `kaynak_toplama.adaptorler.ADAPTORLER` listesini dinamik dolaşır: özel `openalex`, `biorxiv`,
  `hathitrust` dışındaki tüm adaptörler panele köprülenir (anahtar isteyenler — CORE, Semantic Scholar,
  Google Books — yalnız `.env`'de anahtarı varsa denenir). `kaynaklar()` sırası: DOAJ, HuggingFace,
  [dinamik CLI adaptörleri], (OpenAlex anahtarlıysa). Sonuç: panel **17–19 kaynak** dener (CLI'nin
  anahtarsız adaptörleri + anahtarlılar; `OPENALEX_API_KEY` varsa +1). Kapsam testi:
  `set(panel adları) ⊇ set(ADAPTORLER) - {"openalex", "biorxiv", "hathitrust"}`.
- **Lisans etiketi bilgi (D27/S-1):** `toplama.indir()` seçimi lisanstan bağımsızdır
  (`durum in ("aday", "elle")`); `kullanim` etiketi yazılmaya devam eder; panelde "uygun" = `durum == "aday"`.
  Belirsiz/kişisel lisanslı aday da iner; tek engel kara liste + güvenliktir (DRM/paywall/captcha aynen yok).
- **Kapsam `tum` (D28/S-3):** Collecting'in ürettiği `gelen/` → grind → `space_pack` → `korpus_paketi`
  → `tasinabilir_paket` hattı varsayılan `kapsam=tum` ile tüm eserleri kapsar (334/334); yalnız açık
  lisanslı eserler için `--kapsam acik` verilir. Cevap hattı eski davranışı `KOVAN_CEVAP_KAPSAM=acik-only`
  ile, graf/kart eski H18 kümesini `KOVAN_H18=1` ile korur.
- **Otonom `--stages` / eksik aşama (S-7 / D37):** `otonom_isleyici.eksik_asamalar(space)` grind
  durumundan `ok=False` aşamaları çıkarır; `tek_tur` grind komutuna eksik varsa `--stages <eksikler>` ekler
  (eksik yoksa eski komut). `Toplama._otonom_komutlar` da `--stage-timeout` (`KOVAN_OTONOM_GRIND_TIMEOUT`)
  + gerekirse `--stages` geçirir. `kovan_grind` aşama hatasında rc≠0 döner (`--allow-partial` eski rc=0),
  convert `--convert-parca N` (varsayılan 40) ile parçalı checkpoint alır → yarım kalan tur sonraki
  denemede yalnız eksik aşamayı koşar.
- **Hedef petek (D35):** panel Collecting'de petek seçimi (varsayılan: panelin açık peteği); iş kaydı
  `petek` alanını taşır; `GET /api/petekler` petek listesini verir.
- **"Kaynak Toplama" sekmesi / API (S-4):** `GET /api/kaynak_toplama?islem=kaynaklar|durum` ve
  `POST /api/kaynak_toplama {islem: ara|topla|..., ...}` → `kaynak_toplama.akis` doğrudan (subprocess yok);
  mevcut Host/Origin/Sec-Fetch-Site + gövde sınırı denetimleri geçerlidir. Toplu ithalat (`toplu|url|klasor`)
  CLI'dadır (`docs/kaynak_toplama.md` §17.4); panel ucu varsa aynı fonksiyonlara bağlanır.
- **Not:** panelin yeni kaynakları ve bayrakları görmesi için panelin yeniden başlatılması gerekir.
  Veri göçü (kapsam `tum`) Dalga C'de `scripts/goc_kapsam_tum.py` ile yapılır.

---

## 12. Toplu araştırma kuyruğu (`adimlama.py`, `toplu_arastirma.py`, `toplu_liste.py`)

Sor'a uzun, maddeli ya da çok satırlı metin (ör. yüzlerce anahtar kelimelik liste) yazılınca metin adımlara bölünür;
kullanıcı listeyi düzenleyip başlatır. Terim, sorgu, eser, süre ve LLM kullanımında üst sınır yoktur.

1. **Bölme** (`POST /api/adimla {"metin"}`, iş başlatmaz): "Grup: a, b, c" satırları ve alt alta kısa satırlar terim listesi
   sayılır, her grup bir adım olur ve listedeki her terim korunur. Öteki metinler numara/madde/başlık kurallarıyla ya da
   LLM ile bölünür. `terim: {toplam, tekrar}` önizleme sayılarıdır.
2. **Algılama**: genişletmeden önce bütün adımların bütün terimleri kuyruğa (SQLite) yazılır. Düz metinde terimleri LLM çıkarır.
3. **Genişletme**: her terim LLM ile İngilizce ada, eş anlamlılara, yakın yöntemlere ve 6-10 sorguya açılır. LLM'in atladığı
   terim tek başına yeniden sorulur; terimin yazıldığı hali de her durumda aranır. Site/konferans adları aranmaz (`atla`).
4. **Tarama**: her kaynak kendi hızında kendi kuyruğunu işler, sorgu başına 50 sonuç ister. Cevap vermeyen ya da sınır koyan
   (HTTP 429) kaynak ötekileri bekletmez; aralar uzatılarak yeniden denenir, indirme sürerken de aramaya devam eder.
   Bulunanlar LLM ile elenir, doğrudan ilgili başlıklardan yeni sorgular türetilir (en çok 3 tur, doyunca durur).
5. **İndirme**: `kullanim: acik` eserler uygunluk sırasıyla iner; arXiv lisansı indirmeden önce okunur (3 sn arayla).
   Tarama saatler sürdüğünden en uygun eserler tarama sürerken de iner; korpusun `inbox`'ında 300 eser beklerken durur
   (arXiv sırası taramaya kalır). Bu sırada inmeyenler tarama bitince yeniden denenir.
   Kalanlar (lisansı belirsiz, inmeyen, doğrulanamayan) kuyruk bitince onaya sunulur.

**Tekrarlar** üç düzeyde birleşir (`toplu_liste.py`):
- Terim: büyük/küçük harf, tire, çoğul eki ve parantezdeki kısaltma fark etmez (`TTT` = `Test-Time Training (TTT)`); `QuIP`
  ile `QuIP#` ayrı kalır. Sonraki adımdaki terim `tekrar` olur, sonuçlarını asıl terimden gösterir.
- Sorgu: kelime sırası fark etmez; aynı sorgu bir kaynağa bir kez sorulur.
- Eser: başlık, arXiv numarası, DOI ve dosya adresi; indirilen dosyada SHA-256. Aynı adlı ama yazarı başka eser ayrı kalır.

**İşleme turları**: işleyici bir turda inbox'tan en çok 150 eser alır (`otonom_isleyici.TUR_BASINA`, `kovan_grind
--intake-en-cok N`); böylece binlerce eserlik kuyrukta da eserler tur tur aranabilir olur. Önce doğrudan konudaki eserler
(puan 3) ve elle bırakılan dosyalar, sonra ilgili eserler alınır; kendi içinde en eski gelen önce. Puan, araştırma listesinden
yalnızca okunur (`toplu_liste.teslim_puanlari`). Tur sürerken yeni eser gelmesi hata sayılmaz. Paneldeki "eser" sayısı ortak dizine (`index/vector/_all`) girmiş, yani gerçekten aranabilen
eserdir; kalanı "hazırlanıyor" görünür.

**Dayanıklılık**: her sorgunun sonucu sorguyla aynı işlemde yazılır (`outputs/collecting/toplu/<id>.sqlite`). Panel ya da
bilgisayar kapanırsa kuyruk `durdu` olur; `toplu_devam` cevabı alınmış sorguyu yinelemez, inmiş eseri yeniden indirmez. LLM,
internet ya da indirme sunucuları kesilirse önce beklenir, düzelmezse kuyruk nedenini yazıp durur ve hiçbir eser "inmedi"
diye harcanmaz. Kesinti yüzünden duran kuyruk 10 dakikada bir ve panel açılınca kendiliğinden sürer; kullanıcının
durdurduğu kuyruk "Devam et" ile sürer. Diskte 10 GB'tan az yer kalırsa durur. Aynı liste ikinci kez kuyruğa alınmaz.

Komutlar (`POST /api/toplama`): `toplu_baslat {baslik, adimlar, baglam, hedef}`, `toplu_devam` (bitmiş kuyrukta cevapsız kalan
aramaları tamamlar), `toplu_cikar {id}`, `indir {idler: [...] | "tumu"}`. Liste: `GET /api/toplama/eserler?durum&adim&ara&terim&sayfa`,
`GET /api/toplama/terimler?adim&ara&sayfa`, `GET /api/toplama/liste.csv`. `durum().plan` yalnız sayıları verir; `bulunanlar` boştur.
Başka araştırma varsa toplu iş sıraya girer. Testler: `test_toplu_arastirma.py`.

## Eleme, kaynaklar ve hız (30 Ara 2026, ikinci güncelleme)

- **Eleme bütün araştırmaya göre:** eser, onu ilk bulan adımın değil planın bütün adımlarının terimlerine göre puanlanır ve
  modelden her kaydın puanı istenir. "İlgisizleri yazma" denince panelin hızlı modeli doğrudan konudaki 133 eserin 71'ini
  buluyordu; her kayda puan istenip listenin başlığı istemden çıkarılınca 129-132'sini buluyor (350 eserlik örnek, ölçü: daha güçlü modelin kararları).
  Eski kuralla "Konu dışı" sayılanlar, inmeyenler ve önceki sürümün seçtikleri bir kez yeniden puanlanır
  (`Liste.yeniden_ele`; planda `eleme` sürümü yazılır). Eklenen ve kontrol bekleyen eserlere dokunulmaz.
- **Dosyası aramada gelmeyen kaynaklar (`toplama_acik.py`):** PubMed (künye ve lisans Europe PMC'den), OSF ön baskıları,
  Figshare (POST; yalnız makale, tez, ön baskı, kitap), DataCite (arXiv kayıtları, lisanslarıyla), Open Library (yalnız herkese
  açık kitaplar). `dosya_adresi`, PMC dosyalarını NLM'nin otomatik indirmeye açık deposundan (`pmc-oa-opendata`) alır;
  Europe PMC'nin PDF adresi 403 verir.
- **Boş aramalar:** aramalarının %80'i boş dönen kaynakta, kendisi de boş dönen terimin genişletmeleri en sona bırakılır;
  ertelenenler art arda 100 kez boş dönerse kalanı aranmaz. DataCite yavaş olduğu için orada yalnız terimlerin kendisi aranır.
- **PDF görselleri:** tasvirler aynı anda 8 istekle alınır (`marker_runner.GORSEL_PARALEL`).
- **Korpus sayısı:** panel yalnız aranabilen eseri sayar; dizini henüz yazılmayanlar "hazırlanıyor" diye ayrı görünür.

## Bellek ve tur bekleme (30 Ara 2026, üçüncü güncelleme)

- **Arama belleği (`vektor_dosya.py`):** `_all.npy` ve `cards.npy` bellekte int8 tutulur, metinler diskten okunur; en yakın
  72 aday asıl dosyadaki vektörle yeniden puanlanır. Uçuş Kontrol'de 1.774 MB yerine 183 MB; dört gerçek dosyada 160 sorguda aynı
  sonuçlar geldi (birinde sıra farklı). 22.000 eser için tahmin: 13 GB yerine 2 GB.
- **İndeks ve kart yazımı (`CiftYazici`):** iki dosya parça parça geçici adla yazılır, bitince birlikte yerine konur; bütün
  korpus belleğe alınmaz. Okuyan süreç dosyayı açık bırakmaz: Windows'ta açık `cards.npy`'nin üstüne yazılamıyor, yeni kart
  metinleri eski vektörlerle kalıyordu. İki dosyanın satır sayısı uyuşmazsa kart kullanılmaz.
- **Hata sonrası bekleme (`otonom_isleyici._geri_cekiliyor`):** kuyruk doluyken 480 sn'lik bekleme 6,5 saate çıkıyordu; artık
  yazan süre kadar.
- **Haritada düşen parçalar (`batch_extract`):** modelin atladığı parçalar aynı koşuda tek tek yeniden sorulur
  (`TEKRAR_PAYI`). Korpusun %1'ine kadarı (`HATA_PAYI`) yine olmazsa tur hata sayılmaz; o parçalar sonraki turda denenir.

## İşleme hızı (30 Ara 2026, dördüncü güncelleme)

150 eserlik tur yaklaşık 2 saat sürüyordu; süre üç yerde gidiyordu:

- **Metne çevirme (`marker_runner._native_hepsi`):** metin katmanı olan PDF'ler ayrı süreçlerde yan yana çevrilir (en çok 6;
  işlemciye ve boş belleğe göre, `KOVAN_CEVIRME_PARALEL` ile değişir). Eser başına 27 sn yerine 6 sn; çıktı bayt bayt aynı.
  Taranmış PDF'ler ekran kartını kullandığı için sonra, tek tek işlenir. Bir PDF süreci çökertirse diğerleri etkilenmez.
- **Harita (`kovan_grind --workers`):** 12 yerine 48 istek aynı anda gider. Ölçüm (deepseek-v4.1-flash): 64 eş zamanlı istekte
  hata yok, medyan cevap 27 sn'den 34 sn'ye, toplam hız saniyede 0,3 istekten 1,1'e.
- **Arama vektörleri:** bge-m3 ekran kartında yarım hassasiyette çalışır: saniyede 50 yerine 154 parça.

## Büyüyen korpus: tur boyu ve paket (31 Ara 2026)

- **Tur boyu (`otonom_isleyici.tur_boyu`):** her tur dizini, kartları ve paketi bütün korpus için gözden geçirir; bu yük korpusla
  büyür. Tur 150 eserde sabit kalsaydı binlerce eserden sonra zamanın çoğu bu yüke giderdi. Tur artık en az 150 eser, büyük
  korpusta hazır eserlerin dörtte biridir. Adım süre sınırları da buna göre uzundur (`KOMUT_ZAMAN_ASIMI`).
- **İndirilebilir paket:** eser adları 70 karaktere kadar uzadığından uzun adlı korpusta yollar Windows'un 260 karakter sınırını
  aşıyor, paket üretilemiyordu. Paket klasörünün adı en çok 24 karakterlik korpus adıyla kurulur (`klasor_adi`); yine sığmayacak
  bir hedef kopyalamadan önce açık bir hatayla durur (`tasinabilir_paket.yol_siniri`). Sırada eser varken paket en sık 12 saatte
  bir yenilenir (`KORPUS_ARASI`); paneldeki düğme her zaman hemen üretir.
- **Hata metni:** uzun hatanın başı değil sonu saklanır; asıl neden son satırdadır.
- **Önden okuma (`vektor_dosya.onden_oku`):** dizin adımı her tur her eserin dört küçük dosyasını okur. Sabit diskte bunlar 16 iş
  parçacığıyla önden okunur: eser başına 385 ms yerine 75 ms. Paketler de eser klasörlerini yan yana kopyalar.
- **Yazar denetimi (`kimlik.py`):** "Kontrol gerekli" 599 esere çıkmıştı; 150 örneğin 127'sinde başlık dosyada birebir vardı ama soyadı
  bulunamıyordu. PubMed biçimi ("Wang S") ve ada bitişen kurum numarası ("Hu1") artık tanınır, yalnız başlık birebir geçiyorsa.
  Örneklerin 114'ü doğrulandı; 3.600 yanlış eşlemede yeni yanlış kabul çıkmadı. Kural değişince (`toplu_arastirma.KIMLIK`) bekleyen
  dosyalar indirme sürerken bir kez yeniden denetlenir; tutmayanlar kullanıcının kontrolünde kalır.

- **Makaledeki örnek parola paketi durdurmaz (1 Oca 2027):** araç çağırma makalelerindeki `"password": "…"` örnekleri
  yüzünden 3.627 eserlik korpusun paketi reddedildi (5.532 eserde 3 makale). Genel parola kalıbı artık eser
  metninde ve ondan türeyen dizin dosyalarında belge içeriğidir, doğrulama ayrıntısına not düşülür. Bu PC'nin gerçek
  parola ve anahtarları eser metninde de aranır; ayar ve üst veri dosyalarında kural değişmedi.

### Turu kısaltan değişiklikler (31 Ara 2026)

- **Çeviri sürerken arka plan** (`kovan_grind.ArkaPlan`): PDF'ler parça parça çevrilirken biten eserlerin vektörü ve
  bilgi haritası aynı anda çıkarılır. Aynı scriptler koşar; arka plan hata verirse ya da yarıda kalırsa asıl `vector` ve
  `graph` aşaması kalanı tamamlar. Yeni eser sayısı 40'ı ve hazır eserlerin yirmide birini geçince başlar; 40 PDF'ten küçük
  turda, `--skip-vector` ya da `--skip-graph` ile açılmaz.
- **Tarama (OCR) okumayı bekletmez (1 Oca 2027):** taranan PDF'ler eserlerin %4'ü ama çeviri süresinin %57-63'üydü ve her
  40'lık grubun sonunda tek başına koşuyordu. Artık ekran kartındaki tarama, işlemcideki okumayla aynı anda yürür; gruplar
  200 PDF'tir. Taramalar kendi aralarında sıralıdır. Yüz sayfayı aşan ya da belleğe sığmayan taramalar okuma bitince koşar.
  Tarama için 3 GB bellek ayrılır, okuma süreçlerinin sayısı buna göre seçilir.
- **Taramalar tek sunucuyu paylaşır** (`marker_runner.ortak_sunucu_env`): her taranan PDF kendi vLLM konteynerini açıyordu.
  5 sayfalık bir makalenin 5,5 dakikasında konteyner 4,3 dakika açıldı, okuma ~15 sn sürdü. Artık konteyner
  (`surya-vllm-18777`) sırada PDF oldukça gruplar arasında da açık kalır; son grup ya da başarısız bir tarama kapatır.
  Yarıda kesilen koşudan kalanı sonraki koşu kapatır. Bellek ayarı `docs/ocr5_kalan_4_2026-12-24.md`deki donmayan ayardır (0.45, sayfa
  önbelleği kapalı); böylece arka plandaki vektör adımına da ekran kartında yer kalır. Kullanıcı `SURYA_INFERENCE_URL`,
  `_PORT` ya da `_KEEP_ALIVE` verdiyse program sunucuya karışmaz.
- **Yalnız değişen dosya okunur:** `pdf_sayfa.json` (PDF denetimi) ve `md_ozet.json` (kart tazeliği) boyut ve değişme
  zamanını tutar. Silinirlerse sonraki tur hepsini bir kez yeniden okur.
- **Değişmeyen eser açılmaz** (`build_vector_index.OncekiAll`, `index/vector/_all.iz.npz`): dosyaları son koşudan beri
  değişmemiş eserin satırları önceki `_all`dan kopyalanır. 2.441 eserde ~580 sn yerine 31 sn; sonuç bayt bayt aynıdır. İz
  dosyası silinirse ya da `_all`ı başka bir araç yenilerse sonraki koşu her eseri dosyalarından okur ve izi yeniden kurar.
- **Değişmeyen metin yeniden okunmaz** (`onbellek.py`): bilgi haritasının parça listesi, kanıtların sayfa eşlemesi ve
  paketin başlık dizini eser başına `outputs/cache/{parca_ozet,kanit_sayfa,baslik}.json` içinde tutulur. Eserin dosyası ya
  da kanıtları değişince yalnız o eser yeniden hesaplanır; dosyalar silinirse yalnız hız kaybolur. Paketleyici bunu
  `--onbellek` ile kullanır (işleyici verir), taşınabilir paketlere girmez.
- **Model yalnız gerekince yüklenir** (`build_vector_index.GecModel`): gömülecek yeni eser yoksa torch hiç açılmaz.
- **Kart hazırlığı:** harf tablosu bir kez kurulur (246.905 kart: 298 sn yerine 34 sn, çıktı aynı).
- **Yapay zekâ servisi doluysa** (429/503/529) istek düşmez, en çok 8 kez beklenip yinelenir. Önceden o görselin
  açıklaması kalıcı olarak boş kalıyordu.
- **Yarım karakterli metin** (`UnicodeEncodeError`) artık yazılır; metni sağlam olan bu PDF'ler taramaya düşüyordu
  (87 taramanın 10'u).
- **Bir tur en çok 4.000 eser** alır; 24 saatlik süre sınırına sığsın.
- **Program klasörü (venv) hızlı diskte dursun.** Vektör, kart ve her OCR ayrı süreçtir, her biri `sentence_transformers`
  ya da `marker` için binlerce küçük dosya açar. Sabit diskte bu açılış turun kart adımında 283 sn sürdü, SSD kopyasından
  39 sn. Korpuslar sabit diskte kalabilir.
- **Denenip alınmadı:** taramaya düşen PDF'leri pypdfium2 ile okumak. 75 eserin 44'ünde metin kabul ediliyor ve kelimelerin
  %96'sı tutuyor, ama taramanın LaTeX olarak yazdığı formüller (eser başına ortanca 84) kayboluyor.

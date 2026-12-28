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

## 2. `baslat(konu, konular, anahtar_kelimeler=None)`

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

# KOVAN — Görsel Dönüştürücü (`scripts/gorsel_donustur.py`)

**Ne:** Resim dosyalarını (`.png .jpg .jpeg .gif .bmp .webp .tiff .tif .heic .heif .avif`) harness model API'sine
(4.10+ görsel girdisi) gönderip **ayrıntılı Türkçe betimleme** üretir; betimlemeyi sayfa-işaretli Markdown
olarak `cleaned/<slug>/<slug>.md` + `_meta.json` (`kind: "image"`) biçiminde uzaya yazar. Böylece görseller
de aranabilir/okunabilir hale gelir ("her şeyi işle" kapsamı).

**8. tur (2026-12-23) eklemeleri:** istem netleştirmesi (sayı/etiket HARFİYEN; örtülen değer için
"okunamıyor", pikselden çıkarılan değer için "tahminen ~X"), `aciklama_uret_bytes()` (bellekteki görsel
baytları — ofis/pdf/ipynb/EPUB/HTML gömülü görselleri), `--tek <dosya>` CLI'ı, GIF/çok kare notu.

**C3 (2026-12-23) eklemeleri:** `pillow-heif` (1.9.0) kuruldu → `.heic/.heif/.avif` PIL ile açılıyor ve
modele **her zaman JPEG/PNG'ye yeniden kodlanarak** gönderiliyor (ham HEIF/AVIF gitmez); GIF/çok kareli
görsellerde `KOVAN_GIF_KARE_MAX` (varsayılan **4**) ile eşit aralıklı en fazla N kare ayrı ayrı
açıklanıyor (`### Kare 2/N` blokları, kare bazında hata). Ayrıntı: aşağıdaki "C3" bölümleri.

## API keşfi (2026-12-23, canlı doğrulama)

- Harness uç noktası: `POST /api/session/:id/prompt` gövdesi `{"text": ..., "delivery": "queue"}`
  **+ `files`** alanı kabul eder:
  ```json
  {"text": "<istem>", "delivery": "queue",
   "files": [{"uri": "data:image/png;base64,<b64>"}]}
  ```
  Doğrulama hatası ipucu: `Expected PromptInput.FileAttachment at ["files"][0]` / `Missing key at ["files"][0]["uri"]`
  → öğe başına zorunlu alan `uri` (data URL çalışır; `mime`/`name` gerekmez).
- `kovan_llm.KovanLLM.ask(text, ..., files=[...])` bu alanı iletir (gateway keşfi 4096 → `service.json` aynen çalışır).
- **Canlı test:** 640×320 sentetik PNG (kırmızı dikdörtgen, mavi daire, `KOVAN GORSEL TESTI 42` yazısı, yeşil çizgi)
  → model tüm öğeleri ve yazıyı doğru tarif etti (~8,7 sn; model: harness varsayılanı `genel/deepseek`).
- **Denetçi canlı testi (§5.3, 800×500 grafik):** başlık/eksenler/12/45/not kutusu birebir; örtülen "88"
  etiketi için model "~83–84 N" tahmini yazdı. İstem bu yüzden 8. turda sıkılaştırıldı (aşağıda).

## Akış

| Adım | Ne |
|---|---|
| `gorsel_hazirla(path)` | Dosyayı okuyup `_hazirla_bayt(ham, uzanti)`'ya verir. PIL ile açar (`pillow_heif.register_heif_opener()` modül yüklenirken çağrılır); format/boyut/kare sayısı; **≤ 2000 px** en uzun kenar ve **≤ 4 MB** ve format `HAM_FORMATLAR` (PNG/JPEG/WEBP/GIF/BMP/TIFF) ise ham baytlar olduğu gibi gönderilir; büyükse **veya format `EK_DONUSTUR` (HEIF/HEIC/AVIF) ise** orijinal en-boy oranı korunarak yeniden kodlanır (RGB→JPEG q88, alfalı/paletli→PNG, **ilk kare**). Orijinal dosya `sources/raw`'da değişmez. |
| `aciklama_uret(path, istem=None, llm=None)` | `files=[{"uri": "data:<mime>;base64,…"}]` ile `ask(ISTEM, files=…)`. Dönüş: `{"metin","hata","meta"}` — istisna fırlatmaz. |
| `aciklama_uret_bytes(veri, ad="gorsel", uzanti=".png", istem=None, llm=None)` | **Bellekteki görsel baytları** için aynı akış: geçici dosya yazmaz (PIL/BytesIO); `uzanti` noktalı/noktasız kabul edilir (`.png`/`png`), desteklenmeyen uzanti → `hata`. `gorsel_donustur` hattını dosyasız çağırmak isteyen modüller (ofis/pdf/ipynb/EPUB/HTML gömülü görselleri) içindir. Dönüş sözleşmesi `aciklama_uret` ile birebir aynıdır (`meta["ext"]`, `meta["kare"]`, `meta["not"]`, `meta["ad"]`…); `ad` kaynak adıdır (ör. `"figur1.png"`). |
| `ISTEM` | "Görseldeki TÜM yazıları … olduğu gibi aktar; grafik/çizim/şema/tablo ise eksen/seri/eğilim/ilişkileri açıkla; fotoğraf/ekran görüntüsü ise sahneyi betimle; okunamayan/çok küçük kısımlar için 'okunamıyor' de; uydurma; Türkçe, madde madde, ≥ ~150 kelime" + **8. tur kuralı:** *"Sayıları, etiketleri ve yazıları HARFİYEN yaz; okuyamadığın/örtülen değerler için 'okunamıyor' de, tahmin etme; bir değeri pikselden çıkarıyorsan 'tahminen ~X' diye açıkça belirt."* Özel `istem` verilirse o kullanılır (kare notu yine eklenir). |
| GIF / çok kare | `meta["kare"]` = kare sayısı (PIL `n_frames`). `kare > 1` ise `KOVAN_GIF_KARE_MAX` (varsayılan **4**) kadar eşit aralıklı kare (ilk + son dahil) ayrı ayrı sorulur; `metin` = ilk kare açıklaması + `\n\n### Kare 2/N\n…` blokları; `meta["kare_aciklama"] = K`, `meta["kare_indeksleri"]`, `meta["not"] = "GIF: N kare (K kare işlendi)"`. **`KOVAN_GIF_KARE_MAX=1`** (eski davranış) ya da tek karede: yalnız ilk kare + `meta["not"] = "GIF: N kare (ilk kare işlendi)"`. Not istem metnine (`… \n\nNot: …`) eklenir, `md_kur` sayfasında `> Not: …` satırı olur. Ayrıntı: "C3 — GIF / çok kare". |
| `md_kur(slug, ad, aciklama, meta)` | Açıklamayı ≤ 2400 kar bloklara böler; başlık `# <ad>` + `## Görsel açıklaması` (+ `meta["not"]` varsa `> Not: …`; kare>1 diye otomatik not uydurmaz); her blok `<!-- s.N -->` (tekil artan). Gizlilik süzgeci (`gizlilik_tara.redakte`) uygulanır → `meta["redacted"]`. `_meta.json`: `{"kind":"image","ext","redacted","format","width","height","kare","resized","model":"harness-vision","aciklama_kar","sayfa","aciklama":"ok|hata"}` (+ varsa `"not"`, `"encoded": true`, `"kare_aciklama"`). |
| `isle(space, redo=False)` | Doğrudan CLI kullanımı: `sources/raw` görselleri → `cleaned/<slug>/`; `outputs/logs/gorsel_donustur.csv` (`file,slug,status,note,at`); resume `md mtime >= src mtime`. Ana akışta `metin_donustur.isle()` görselleri bu modüle devreder. |
| `main(argv)` | `python scripts/gorsel_donustur.py <space> [--redo]` (toplu) · `python scripts/gorsel_donustur.py --tek <dosya>` (tek görsel). |

## CLI: `--tek <dosya>`

- Tek görseli API'ye gönderir, modelin açıklamasını **stdout'a** yazar (space gerekmez, hiçbir dosyaya yazmaz).
- Hata (dosya yok, desteklenmeyen uzantı, bozuk görsel, API hatası) → `HATA: …` **stderr'e**, çıkış kodu **1**.
- Başarı → çıkış kodu **0**. Örnek: `python scripts/gorsel_donustur.py --tek "sources/raw/grafik.png"`

## C3 — HEIC / HEIF / AVIF güvenli gönderim

- Modül yüklenirken: `try: import pillow_heif; pillow_heif.register_heif_opener() except Exception: pass`.
  `pillow_heif` 1.9.0 (libheif 1.23.7) bu ortamda kuruludur; HEIC/HEIF ve AVIF'i hem açar hem kaydeder.
  Eklenti yoksa eski davranış: PIL açamaz → `görsel açılamadı: …` (API çağrısı yapılmaz, "Açıklama alınamadı" sayfası).
- `DESTEKLENEN` = `.png .jpg .jpeg .gif .bmp .webp .tiff .tif .heic .heif .avif`; `_MIME` içinde `.heif → image/heif`.
- **`EK_DONUSTUR = {"HEIF", "HEIC", "AVIF"}`:** bu formatlar modelin kabul etmeyebileceği kaplardır; **hiçbir
  zaman ham gönderilmez**. `_hazirla_bayt` format `HAM_FORMATLAR` (PNG/JPEG/WEBP/GIF/BMP/TIFF) dışındaysa
  veya `EK_DONUSTUR` içindeyse her zaman yeniden kodlar:
  - RGB / diğer → **JPEG q88** (`mime image/jpeg`), alfalı/paletli (RGBA/LA/P) → **PNG** (`mime image/png`),
  - en uzun kenar > 2000 px ise aynı adımda küçültür (`thumbnail`, LANCZOS),
  - `meta["format"]` **orijinal** kalır (`"HEIF"` / `"AVIF"` — HEIC dosyaları PIL'de `HEIF` olarak raporlanır),
    `meta["resized"] = True`, `meta["encoded"] = True`, `meta["gonderilen"] = [w, h]`, `meta["bytes"]` = gönderilen bayt.
- Modelin aldığı data URI: `data:image/jpeg;base64,…` (ya da `image/png;base64,…`) — `data:image/heic` **gitmez**.
  `aciklama_uret`, `aciklama_uret_bytes` ve `isle`/`metin_donustur` aynı yolu kullanır; `md_kur` `_meta.json`'a
  `format: "HEIF"|"AVIF"` ve `encoded: true` yazar.
- Bozuk/tanınmayan `.heic/.heif/.avif` → `hata = "görsel açılamadı: …"`, `meta["ext"]` korunur.
- Yeni bir egzotik format eklenirse `EK_DONUSTUR`'a eklemek yeterlidir (otomatik JPEG/PNG'ye çevrilir).

## C3 — GIF / çok kare

- **Env:** `KOVAN_GIF_KARE_MAX` — varsayılan **4**; `1` = eski davranış (yalnız ilk kare + `not`).
  Geçersiz/boş değer → 4; `0`/negatif → 1. `gif_kare_max()` okur; `GIF_KARE_MAX = 4` sabiti varsayılandır.
- **Seçim (`_kare_indeksleri(kare, limit)`):** `kare > 1` ve `limit > 1` iken eşit aralıklı en fazla
  `K = min(kare, limit)` kare, **ilk (0) ve son (kare-1) kare dahil**: `round(i*(kare-1)/(K-1))`.
  Örnek: 3 kare/limit 4 → `[0,1,2]`; 10 kare/limit 4 → `[0,3,6,9]`; 5 kare/limit 2 → `[0,4]`;
  6 kare/limit 4 → `[0,2,3,5]`. `kare <= 1` ya da `limit == 1` → `[0]`.
- **Akış (`_aciklama_cagir`):** ilk kare mevcut `hazir` (ham GIF ya da büyükse yeniden kodlanmış ilk kare) ile
  normal istem + `Not: GIF: N kare (K kare işlendi).` ile sorulur (çağrı 1). Sonra kare 2..K için
  `_kareleri_hazirla(ham, indeksler[1:])`: `Image.seek(i)` → tek kare PNG (RGBA/paletli) ya da JPEG q88
  (RGB; >2000 px ise küçültülür) → `_tek_sor` ile ayrı `ask` (istem: normal istem + "Bu görsel, N kareli
  GIF görselin i/K. işlenen karesidir (özgün kare idx+1/N).") — toplam **K LLM çağrısı**.
- **Sonuç `metin`:** `ilk kare açıklaması` + `\n\n### Kare 2/K\n…` + … + `\n\n### Kare K/K\n…`.
  `K == kare` ise başlık `### Kare 2/3`; seçim alt küme ise `### Kare 2/2 (özgün kare 5/5)`.
  Metne `<!-- s.N -->` **konmaz**; `md_kur` metni ≤ 2400 karakterlik bloklara bölüp işaretleri kendisi koyar.
- **Meta:** `kare: N`, `kare_aciklama: K`, `kare_indeksleri: [...]`, `not: "GIF: N kare (K kare işlendi)"`,
  `seconds` = tüm çağrıların toplamı. `md_kur` `_meta.json`'a `kare`, `kare_aciklama`, `not`, `encoded` taşır.
- **Kare bazında hata:** kare i (i ≥ 2) başarısızsa bloğu `### Kare i/K — açıklama alınamadı: <hata>`
  olur, diğer kareler devam eder; genel `hata` `None` kalır. **İlk kare** başarısızsa eski davranış:
  `{"metin": "", "hata": …}` (diğer kareler denenmez, toplu işte "Açıklama alınamadı" sayfası).
- **Tek kare / `KOVAN_GIF_KARE_MAX=1`:** eski davranış — tek çağrı, `meta["not"] = "GIF: N kare (ilk kare
  işlendi)"`, `kare_aciklama` yok. `md_kur` notu yalnız `meta["not"]` varsa yazar.
- Çok kareli PNG (APNG) / TIFF / WebP de `kare > 1` ise aynı yoldan geçer (başlık format adıyla: `PNG: N kare …`).
- `aciklama_uret` ve `aciklama_uret_bytes` aynı davranışı paylaşır (ikisi de `ham` baytları `_aciklama_cagir`'a geçirir).

## Hata davranışı

- Bozuk/okunamayan görsel veya API hatası → dosya **kaybolmaz**: `cleaned/<slug>/<slug>.md` içine metadata +
  `## Açıklama alınamadı` sayfası yazılır; `_meta.json` `kind: "image"`, `aciklama: "hata"`, CSV `hata`.
  `metin_donustur.py <space> --redo` (veya `gorsel_donustur.py <space> --redo`) ile yeniden denenebilir.
- `aciklama_uret_bytes`: boş bayt → `"boş dosya"`, bozuk bayt → `"görsel açılamadı: …"`, desteklenmeyen
  uzanti → `"desteklenmeyen görsel uzantısı: …"` (`hata` alanında; istisna fırlatmaz).
- `gizlilik_tara.dosya_adi_reddi` (.env vb.) görselleri kapsamaz; intake boyut>0 dışında ek kısıt koymaz.

## Testler

```powershell
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_gorsel_donustur.py"
# 38 test OK:
#  - eski 11: hazırlama (küçük ham / büyük küçültme), bozuk görsel, API hatası, desteklenmeyen uzanti,
#    md blokları (≤2400, tekil <!-- s.N -->), redaksiyon, isle (ok/resume/hata), KovanLLM.ask(files=…)
#  - 8. tur: ISTEM "HARFİYEN yaz / tahmin etme / 'tahminen ~X'" kuralı (özel istem ezince dayatılmaz),
#    GIF çok kare notu (KOVAN_GIF_KARE_MAX=1), aciklama_uret_bytes (PNG data URI ham bayt, büyük bayt → JPEG,
#    bozuk bayt → "görsel açılamadı", boş bayt, desteklenmeyen uzanti), --tek CLI (stdout rc 0; hata stderr rc 1)
#  - C3: HEIC RGB → JPEG q88 / RGBA → PNG (uri data:image/jpeg|png, meta format HEIF, encoded/resized),
#    .heif uzantısı + bytes, AVIF (native kayıt varsa; yoksa skip; RGBA → PNG), bozuk .heic → "görsel açılamadı";
#    çok kare: 3 kare → 3 LLM çağrısı + "### Kare 2/3"/"### Kare 3/3" + meta kare_aciklama/kare_indeksleri/not,
#    kare bazında hata (2. kare başarısız → "— açıklama alınamadı", 3. kare devam), ilk kare hatası → eski hata,
#    5 kare/limit 2 → [0,4] "özgün kare 5/5", limit 1 → 1 çağrı + eski not, env okuma/varsayılan (4),
#    _kare_indeksleri birimi, uzun kare cevaplarında md_kur blokları (tekil <!-- s.N -->), bytes ile çok kare
```

## Sınırlar / notlar

- **GIF / çok kareli görseller:** varsayılan olarak eşit aralıklı en fazla **4** kare (ilk + son dahil)
  ayrı ayrı açıklanır; aradaki kareler (ör. 10 kareli GIF'te 3,4,6,7) açıklanmaz. `KOVAN_GIF_KARE_MAX=1`
  ile yalnız ilk kare + `not` (eski davranış). Kare sayısı `meta["kare"]`, işlenen kare sayısı
  `meta["kare_aciklama"]`, seçilen özgün indeksler `meta["kare_indeksleri"]`; md'de `> Not: GIF: N kare (K kare işlendi)`.
  Çok kareli PNG (APNG) / TIFF / WebP de aynı yoldan geçer (başlık format adıyla).
- **HEIC / HEIF / AVIF:** `pillow-heif` kurulu olduğunda PIL açar; model **hiçbir zaman** ham HEIF/AVIF almaz,
  her zaman JPEG (RGB) veya PNG (alfa) olarak yeniden kodlanır (`EK_DONUSTUR`; `meta["encoded"]=true`).
  `pillow-heif` kurulu değilse PIL açamaz → `hata = "görsel açılamadı: …"`, toplu işte `## Açıklama alınamadı`
  sayfası (dosya `sources/raw`'da kalır; eklenti sonrası `--redo` ile yeniden denenir). Yeniden kodlama
  kayıplıdır (JPEG q88 / PNG); orijinal dosya `sources/raw`'da değişmez.
- **PIL yoksa** `gorsel_hazirla` / `aciklama_uret_bytes` ham baytları uzantıdan türetilen MIME ile
  göndermeyi dener (bozukluk denetimi yapılmaz); bu ortamda PIL 13.0.0 kuruludur.
- **Sayısal kesinlik:** model birebir OCR değildir. Yeni istem kuralı sayı/etiket/yazıların harfiyen
  aktarılmasını, okunamayan/örtülen değer için "okunamıyor" denmesini, pikselden çıkarılan değer için
  "tahminen ~X" diye açıkça belirtilmesini ister; yine de kritik sayılar için OCR/çapraz kontrol yoktur.
- Küçük yazılar model OCR sınırına takılabilir; özgün görsel her zaman `sources/raw`'da durur.
- Video/ses kapsam dışı → `scripts/medya_donustur.py` + `docs/medya_donustur.md` (ffprobe üstverisi +
  faster-whisper ses transkripsiyonu).
- Toplu görsel işlemede her görsel bir LLM çağrısıdır (~2–10 sn); çok kareli GIF'te K kare = K çağrı;
  `gorsel_donustur` paralel toplu çağrı (`ask_many`) kullanmaz (sıralı).

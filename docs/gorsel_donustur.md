# KOVAN — Görsel Dönüştürücü (`scripts/gorsel_donustur.py`)

**Ne:** Resim dosyalarını (`.png .jpg .jpeg .gif .bmp .webp .tiff .tif .heic .avif`) harness model API'sine
(4.10+ görsel girdisi) gönderip **ayrıntılı Türkçe betimleme** üretir; betimlemeyi sayfa-işaretli Markdown
olarak `cleaned/<slug>/<slug>.md` + `_meta.json` (`kind: "image"`) biçiminde uzaya yazar. Böylece görseller
de aranabilir/okunabilir hale gelir ("her şeyi işle" kapsamı).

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

## Akış

| Adım | Ne |
|---|---|
| `gorsel_hazirla(path)` | PIL ile açar; format/boyut/kare sayısı; **≤ 2000 px** en uzun kenar ve **≤ 4 MB** ise ham baytlar olduğu gibi gönderilir; büyükse orijinal en-boy oranı korunarak küçültülür (RGB→JPEG q88, alfalı→PNG). Orijinal dosya `sources/raw`'da değişmez. |
| `aciklama_uret(path, llm=None)` | `files=[{"uri": "data:<mime>;base64,…"}]` ile `ask(ISTEM, files=…)`. `ISTEM`: "görseldeki TÜM yazıları olduğu gibi aktar; grafik/şema/tablo ise eksen/seri/eğilim/ilişkileri açıkla; fotoğraf ise sahneyi betimle; okunamayan için 'okunamıyor' de; uydurma; Türkçe, madde madde, ≥ ~150 kelime". Dönüş: `{"metin","hata","meta"}` — istisna fırlatmaz. |
| `md_kur(slug, ad, aciklama, meta)` | Açıklamayı ≤ 2400 kar bloklara böler; başlık `# <ad>` + `## Görsel açıklaması`; her blok `<!-- s.N -->` (tekil artan). Gizlilik süzgeci (`gizlilik_tara.redakte`) uygulanır → `meta["redacted"]`. `_meta.json`: `{"kind":"image","ext","redacted","format","width","height","kare","resized","model":"harness-vision","aciklama_kar","sayfa","aciklama":"ok|hata"}`. |
| `isle(space, redo=False)` | Doğrudan CLI kullanımı: `sources/raw` görselleri → `cleaned/<slug>/`; `outputs/logs/gorsel_donustur.csv` (`file,slug,status,note,at`); resume `md mtime >= src mtime`. Ana akışta `metin_donustur.isle()` görselleri bu modüle devreder. |

## Hata davranışı

- Bozuk/okunamayan görsel veya API hatası → dosya **kaybolmaz**: `cleaned/<slug>/<slug>.md` içine metadata +
  `## Açıklama alınamadı` sayfası yazılır; `_meta.json` `kind: "image"`, `aciklama: "hata"`, CSV `hata`.
  `metin_donustur.py <space> --redo` (veya `gorsel_donustur.py <space> --redo`) ile yeniden denenebilir.
- `gizlilik_tara.dosya_adi_reddi` (.env vb.) görselleri kapsamaz; intake boyut>0 dışında ek kısıt koymaz.

## Testler

```powershell
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_gorsel_donustur.py"
# Ran 11 tests ... OK: hazırlama (küçük ham / büyük küçültme), bozuk görsel, API hatası, md blokları, redaksiyon,
# isle (ok/resume/hata), KovanLLM.ask(files=…) gövdesi
```

## Sınırlar / notlar

- Modelin kabul ettiği biçimler: png/jpeg/webp/gif/bmp/tiff (+ heic/avif model tarafında desteklenirse; PIL'in
  heic/avif açamadığı dosyalar bozuk sayılır → `Açıklama alınamadı`).
- Betimleme modelin gördüğüyle sınırlıdır (küçük yazılar/model OCR sınırı); özgün görsel her zaman `sources/raw`'da durur.
- Video/ses kapsam dışı (ayrı transkripsiyon hattı gerekir); `.gif` yalnız ilk kare + meta `kare` sayısı.
- Toplu görsel işlemede her görsel bir LLM çağrısıdır (~2–10 sn); `gresel_donustur` paralel toplu çağrı (ask_many) kullanmaz (sıralı).

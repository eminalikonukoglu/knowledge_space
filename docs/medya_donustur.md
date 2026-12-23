# KOVAN — Medya Dönüştürücü (`scripts/medya_donustur.py`)

**Ne:** Ses ve video dosyalarını (`sources/raw/*`) **ffprobe** ile okuyup süre / biçim / bit hızı / boyut /
video (kodek, çözünürlük, fps) / ses (kodek, kanal, örnekleme) / etiket bilgilerini ve **faster-whisper** ile
konuşma transkripsiyonunu sayfa-işaretli Markdown olarak `cleaned/<slug>/<slug>.md` + `_meta.json`
(`kind: "media"`) biçiminde yazar.

**Neden (denetçi B3, 2026-12-23):** `.mp3/.wav/.mp4` gibi medya dosyaları önceden yalnız `binary` katalog
sayfasına düşüyordu (ad/boyut/sha256; süre/kodek/çözünürlük/etiket yok). 8. turda bu modülle üstveri sayfası
(ffprobe) eklendi; **C3 (2026-12-23)** turunda **ses transkripsiyonu** (faster-whisper) eklendi, böylece
konuşma içeriği de metne dökülüp aranabilir hale gelir.

**Dosyalar:** `scripts/medya_donustur.py`, `tests/test_medya.py`, `docs/medya_donustur.md`.
`metin_donustur` tarafında bu uzantıların `BAŞKA_HAT` listesine alınması ve `kovan_grind` `stage_convert`
bağlantısı ayrı ajanların (A2/A5) işidir — bu modül yalnız aşağıdaki sözleşmeyi sunar.

## Kapsam — `DESTEKLENEN`

| Tür | Uzantılar |
|---|---|
| Ses (`SES_UZANTILARI`) | `.mp3 .wav .m4a .flac .ogg .oga .aac .opus .wma .aiff .aif` |
| Video (`VIDEO_UZANTILARI`) | `.mp4 .mkv .mov .avi .webm .wmv .mpg .mpeg .m4v .3gp .ogv .flv` |

`DESTEKLENEN = SES_UZANTILARI + VIDEO_UZANTILARI` (uzantı karşılaştırması küçük harfle). Bu listenin dışındaki
dosyalara (`.txt`, `.png`, `.pdf` …) bu modül **dokunmaz**; onlar kendi hatlarında işlenir.

## API

| Fonksiyon | Ne |
|---|---|
| `ffprobe_bilgi(path) -> dict \| None` | `shutil.which("ffprobe")`; yoksa `None`. `ffprobe -v error -show_format -show_streams -of json <path>` (`capture_output`, UTF-8, `timeout=20`, Windows'ta `CREATE_NO_WINDOW`). Dönüş: `{"sure_sn","format_name","format_long_name","bit_rate","size","tags","video","audio"}`. Hata/bozuk dosya/JSON çözümleme sorunu → `None` (istisna fırlatmaz). |
| `transkripsiyon(path, model_adi=None, dil=None) -> dict` | faster-whisper ile konuşmayı metne döker (model lazy yüklenir, `_MODEL_CACHE` ile süreç içinde bir kez). Ayrıntı: "Ses transkripsiyonu". İstisna fırlatmaz. |
| `tr_atlandi(neden, model=None) -> dict` | "transkripsiyon yapılmadı" sonucu (`atlandi=True`, `neden=…`); `transkripsiyon` ile aynı anahtarlar. |
| `tr_durum(tr) -> str` | `"ok" \| "bos" \| "atlandi" \| "hata"` özeti. |
| `transkripsiyon_acik()`, `whisper_cihaz()`, `whisper_indirme_dizini()`, `vad_kullanilabilir()` | Ortam çözümleyicileri (aşağıdaki env tablosu). |
| `md_kur(slug, ad, bilgi, meta) -> (md_metni, yeni_meta)` | `bilgi` ffprobe sözlüğü ya da `None`; `meta["tr"]` transkripsiyon sonucu (yoksa "yapılmadı"). Sayfa: `<!-- s.1 -->` + `# <ad>` + `## Medya bilgisi` + maddeler + `## Ses transkripsiyonu`. Gizlilik süzgeci (`gizlilik_tara.redakte`) tüm md metnine (başlık + etiketler + transkript) uygulanır → `meta["redacted"]`. |
| `isle(space, redo=False, sessiz=False) -> {"islenen","atlanan","hatali"}` | `sources/raw` medya dosyaları → `cleaned/<slug>/<slug>.md` + `_meta.json`; `outputs/logs/medya_donustur.csv`; resume; hata izolasyonu. İstisna fırlatmaz. |
| `main(argv)` | `python scripts/medya_donustur.py [<space>] [--redo]`. `space` verilmezse `KOVAN_SPACE` → `kovan_paths.space_root()`. Space yoksa stderr'e `HATA: space klasörü bulunamadı: …` + rc **2**. Tamamlanınca rc **0**. Çıktı: `OK: …` / `ATLA (guncel): …` / `HATA …` + transkripsiyon logu + özet `MEDYA DONUSTUR: islenen=… atlanan=… hatali=…`. |

### ffprobe alanları (`ffprobe_bilgi`)

| Alan | Kaynak | Not |
|---|---|---|
| `sure_sn` | `format.duration` (yoksa akış sürelerinin en büyüğü) | float, 3 ondalık; yoksa `null` |
| `format_name` / `format_long_name` | `format.format_name` / `format.format_long_name` | ör. `mov,mp4,m4a,3gp,3g2,mj2` / `QuickTime / MOV` |
| `bit_rate` | `format.bit_rate` | int (b/s) |
| `size` | `format.size` (yoksa `path.stat().st_size`) | int bayt |
| `tags` | `format.tags` | anahtarlar küçük harfe çevrilir (`title`, `artist`, `album`, `comment`, `date`, `genre`, `track`, `encoder`, `creation_time` …); boş değerler atlanır |
| `video` | `codec_type == "video"` ilk akış | `{"codec","width","height","fps","avg_frame_rate"}`; `fps` = `avg_frame_rate` ("30000/1001" → 29.97; "0/0" → `null`). `disposition.attached_pic` (mp3/m4a kapak resmi) video sayılmaz. Video akışı yoksa `null` |
| `audio` | `codec_type == "audio"` ilk akış | `{"codec","channels","sample_rate",("channel_layout")}`; ses akışı yoksa `null` |

## Ses transkripsiyonu (C3 — faster-whisper)

### Kurulum (bu ortam)

```
uv pip install --python D:/kovan/.venv/Scripts/python.exe pillow-heif faster-whisper
# + av 18.1.1, ctranslate2 4.9.4, faster-whisper 1.2.1, pillow-heif 1.9.0 kuruldu
```

**Sürüm notları (bu makinede yapılan düzeltmeler):**

- **ctranslate2 4.9.4 ve 4.8.0** bu Windows makinesinde `WhisperModel` yüklenirken erişim ihlali
  (`0xC0000005`) ile çöküyordu (CPU float32/int8 ve CUDA float16 dahil her ayarda). **`ctranslate2==4.6.0`**
  kuruldu (CPU int8, CPU float32, CUDA float16 ile model yükleme doğrulandı). 4.6.0 `pkg_resources`
  kullandığı için **`setuptools<81`** (80.10.2) gerekli (setuptools 81+ `pkg_resources`'ı kaldırdı).
- **onnxruntime 1.32.0** (requirements.txt pini) bu makinede `import onnxruntime` anında aynı erişim ihlaliyle
  çöküyordu (faster-whisper VAD filtresi onnxruntime ister). **`onnxruntime==1.20.1`** kuruldu; 1.19.2 de
  çalışıyor, 1.23.2+ çalışmıyor.
- `requirements.txt` bu iki pin nedeniyle güncellenmelidir (`ctranslate2==4.6.0`, `onnxruntime==1.20.1`,
  `setuptools<81`, `faster-whisper==1.2.1`, `pillow-heif==1.9.0`, `av==18.1.1`) — bu dosya bu ajanın kapsamı
  dışında olduğu için düzenlenmedi.
- **VAD güvencesi:** `vad_kullanilabilir()` onnxruntime'ı aynı süreçte import etmek yerine **alt süreçle**
  bir kez dener (`python -c "import onnxruntime"`, sonuç süreç içinde önbelleklenir). Alt süreç çökerse
  transkripsiyon `vad_filter=False` ile çağrılır (transkripsiyon yine çalışır; yalnız sessizlik/müzik ayıklama
  devre dışı kalır, sonuçta `vad: false` görünür). Böylece bozuk onnxruntime kurulumu süreci öldürmez.

### Model ve indirme

- Model adı `KOVAN_WHISPER_MODEL` (varsayılan **`small`**); ilk kullanımda HuggingFace'ten indirilir:
  **`small` ≈ 460 MB** (önerilen varsayılan), `tiny` ≈ 75 MB (hızlı deneme/test/smoke), `base` ≈ 140 MB,
  `medium` ≈ 1,5 GB.
- İndirme dizini `KOVAN_WHISPER_INDIRME` → yoksa `kovan_paths.hf_home() / "whisper"`
  (`KOVAN_MODELS_DIR` → `HF_HOME` → `<runtime>/models/hf/whisper`; `models/` `.gitignore`'da). İndirilen
  model HF cache düzeninde (`models--Systran--faster-whisper-<ad>/snapshots/…`) burada kalır; ikinci
  kullanımda internet gerekmez.
- `huggingface_hub` erişimi bu ortamda çalıştı: `tiny` indirildi (7 dosya, 78.204.719 bayt, `model.bin`
  SHA-256 HF LFS özetiyle eşleşti). İndirme sırasında "unauthenticated requests / symlinks" uyarıları
  görünebilir (zararsız; `HF_HUB_DISABLE_SYMLINKS_WARNING=1` ile susturulur).
- Ağ yoksa/indirme başarısızsa `transkripsiyon` `hata: "<Tip>: …"` döner; sayfa yine yazılır
  ("Transkripsiyon yapılmadı: …"), `--redo` ile tekrar denenir.

### Ortam değişkenleri

| Env | Varsayılan | Ne |
|---|---|---|
| `KOVAN_MEDYA_TRANSKRIPSIYON` | `"1"` (açık) | `0/false/hayir/kapali/off/no` → transkripsiyon atlanır (`atlandi: true`, neden `KOVAN_MEDYA_TRANSKRIPSIYON=0 …`). Medya üstverisi yine çıkarılır. |
| `KOVAN_WHISPER_MODEL` | `"small"` | faster-whisper model adı (`tiny`, `base`, `small`, `medium`, `large-v3` … ya da yerel dizin). Test/smoke: `tiny`. |
| `KOVAN_WHISPER_CIHAZ` | otomatik: `torch.cuda.is_available()` → `"cuda"`, değilse `"cpu"` | ctranslate2 cihazı (`cuda` / `cpu`). |
| `KOVAN_WHISPER_COMPUTE_TYPE` | `cuda` → `"float16"`, `cpu` → `"int8"` | ctranslate2 hesap tipi. CPU'da `int8` ilk model yüklemesinde kuantizasyon yaptığı için yavaştır (tiny ~17 sn); hızlı deneme için `float32` (tiny ~0,4 sn) kullanılabilir. |
| `KOVAN_WHISPER_INDIRME` | `kovan_paths.hf_home()/whisper` | Model önbellek dizini (`download_root`). |

### `transkripsiyon()` sözleşmesi

Dönüş (her durumda aynı anahtarlar):

```python
{"metin": str,              # birleştirilmiş transkript (" ".join(segment metinleri))
 "dil": str|None,           # info.language (ör. "tr", "en")
 "dil_olasilik": float|None,# info.language_probability (0..1, 4 ondalık)
 "segment_sayisi": int,     # tüketilen segment sayısı (zaman damgalı)
 "sure_sn": float|None,     # ses süresi: info.duration (yoksa son segment sonu), 3 ondalık
 "model": str,              # kullanılan model adı (ör. "small", "tiny")
 "hata": str|None,          # "<Tip>: <mesaj>" ya da None
 "atlandi": bool,           # True: env kapalı ya da faster-whisper kurulu değil (hata değil)
 "neden": str|None,         # atlandi/gerekçe metni
 "gecen_sn": float,         # işleme süresi (sn; model indirme/yükleme + transcribe)
 "segmentler": [{"bas": float|None, "son": float|None, "metin": str}, ...],
 "vad": bool|None}          # vad_filter kullanılabildi mi (atlandiysa None)
```

- `faster_whisper` import edilemiyorsa: `{"atlandi": True, "hata": "faster-whisper kurulu değil", "neden": …}`
  (istisna fırlatmaz).
- Model `WhisperModel(model_adi, device=cihaz, compute_type=…, download_root=…)` ile **lazy** yüklenir;
  `_MODEL_CACHE` sözlüğü aynı `(model, cihaz, compute_type, dizin)` için ikinci kez yüklemez (aynı süreçte
  ikinci dosya ~0,4–1 sn'de transkribe edilir).
- `model.transcribe(str(path), vad_filter=True, language=dil)` — `dil` verilirse `language=dil`; segment
  listesi bir **generator**'dır ve `for seg in …` ile tüketilir (`info` ilk çağrıda döner, asıl iş tüketirken
  yapılır). Segment metinleri `.strip()` edilir; boş metinli segmentler `metin`e katılmaz, sayımda kalır.
- Hata (model yüklenemedi/indirilemedi, transcribe istisnası): `hata="<Tip>: <mesaj>"`, `atlandi=False`,
  `metin=""`, `segment_sayisi=0`. `hata` durumu **sayfayı düşürmez** (medya bilgisi yazılır, transkripsiyon
  bölümünde neden görünür; `isle` `hatali` sayacı artmaz).

### Sayfa bölümü — `## Ses transkripsiyonu`

| durum | Koşul | md'de ne yazar |
|---|---|---|
| `ok` | `metin` dolu, hata yok, atlanmadı | `_dil: tr (olasılık 0.98) · model: small · süre: 8.2 sn · 2 segment_` + zaman damgalı satırlar `[mm:ss → mm:ss] metin` (segment yoksa düz metin) |
| `bos` | hata yok, `metin` boş (sessizlik/müzik/saf ton) | başlık satırı + `konuşma algılanmadı (müzik/sessizlik olabilir)` |
| `atlandi` | `KOVAN_MEDYA_TRANSKRIPSIYON=0`, faster-whisper yok, ses akışı yok, ffprobe başarısız | `Transkripsiyon yapılmadı: <neden>` |
| `hata` | model/transcribe hatası | `Transkripsiyon yapılmadı: <hata>` |

`_zaman_damgasi`: saniye → `mm:ss` (yarım yukarı yuvarlama; 65 sn → `01:05`; saatler dakikaya eklenir).
Başlık satırı: `_dil: <dil> (olasılık <p>) · model: <model> · süre: <sn> sn · <N> segment_`
(dil yoksa `dil: bilinmiyor`).

Gerçek smoke örneği (`tiny` modeli, 8,2 sn Türkçe TTS WAV; tiny modeli zayıf olduğu için Türkçeyi "en" sanıp
bozuk yazdı — varsayılan `small` çok daha iyi; örnek yalnız biçim göstermek için):

```markdown
## Ses transkripsiyonu

_dil: en (olasılık 0.94) · model: tiny · süre: 8.2 sn · 2 segment_

[00:00 → 00:04] Murhaba, Bulletin Berkov and transcripts of Yandin Masidur.
[00:05 → 00:08] Sailor, Oniki, Kirkbess.
```

ffprobe başarısızsa: `Transkripsiyon yapılmadı: ffprobe başarısız — medya bilgisi yok`.
Video dosyasında ses akışı yoksa: `Transkripsiyon yapılmadı: ses akışı yok` (transkripsiyon denenmez).
Gizlilik: transkript de md ile birlikte `gizlilik_tara.redakte`'den geçer; `meta["redacted"]` artar,
`transkripsiyon.kar` redaksiyon sonrası metin uzunluğudur.

### `_meta.json` — `transkripsiyon` özeti

```json
"transkripsiyon": {
 "durum": "ok",          // "ok" | "bos" | "atlandi" | "hata"
 "dil": "tr",            // dil kodu | null
 "model": "small",       // model adı | null
 "kar": 84,              // transkript karakter sayısı (redaksiyon sonrası, kırpılmış)
 "segment": 2,           // segment sayısı
 "sure_sn": 8.188,       // ses süresi (sn) | null
 "gecen_sn": 1.03,       // işleme süresi (sn)
 "hata": "…",            // yalnız hata varsa
 "neden": "…"            // yalnız atlandiysa
}
```

### Süre / beklentiler (bu makinede ölçüldü: i7-14700K, RTX/CUDA, `tiny`)

| Adım | Süre |
|---|---|
| `import faster_whisper` (av + ctranslate2 dahil; süreç başına bir kez) | ~14 sn |
| `vad_kullanilabilir()` alt süreç probu (süreç başına bir kez) | ~0,5–0,6 sn |
| Model yükleme — CUDA float16 (ilk CUDA init dahil) | ~0,5 sn (sıcak) / ~14 sn (soğuk ilk CUDA) |
| Model yükleme — CPU int8 (kuantizasyon) | ~17 sn (tiny) |
| Model yükleme — CPU float32 | ~0,4 sn |
| 8,2 sn konuşma transkripsiyonu — CUDA float16 | ~0,45 sn |
| 8,2 sn konuşma transkripsiyonu — CPU float32 (yükleme sonrası) | ~1,0 sn |
| İlk kullanım indirme — `tiny` (~75 MB) | ~16 sn (ağa bağlı) |
| İlk kullanım indirme — `small` (~460 MB, varsayılan) | ağa bağlı (~1–2 dk); sonra diskte kalır |

Yani varsayılan (`cuda`/`float16`/`small`) ilk dosyada modeli indirir + yükler (~460 MB + birkaç sn),
sonraki dosyalarda dosya başına yalnız transcribe süresi (ses uzunluğuna göre; `small` `tiny`'nin ~3–5 katı)
eklenir. `isle` her dosya için `transkripsiyon: durum=… dil=… model=… segment=… gecen=… sn` satırı basar ve
CSV notuna `transkripsiyon=<durum> (<gecen> sn)` yazar (belge başına süre logu).

## `isle` kuralları

- **Kaynaklar:** `sources/raw` üst düzeyindeki (alt klasörler taranmaz) medya uzantılı dosyalar; ada göre
  küçük harfle sıralı.
- **Slug:** `metin_donustur.slugify` (modül yoksa yerel eşdeğer: Türkçe harf katlama, alnum-dışı → `-`,
  boşsa `medya`). Çakışmada `-2, -3 …`; `raw`'daki **medya olmayan** dosyaların stem slug'ları ayrılır
  (gorsel_donustur.isle ile aynı kural; ör. `rapor.txt` varsa `rapor.mp4` → `rapor-2`). Mevcut `cleaned/`
  klasörleri engel değildir: resume aynı slug'ı bulur.
- **Akış (dosya başına):** `sha256`/boyut → `ffprobe_bilgi` → ses akışı varsa `transkripsiyon(src)`
  (video dahil; yoksa `tr_atlandi("ses akışı yok")`) → `md_kur` → yaz. Model ilk sesli dosyada bir kez
  yüklenir, sonrakiler önbellekten gelir.
- **Resume:** `cleaned/<slug>/<slug>.md` var + boş değil + `mtime >= src mtime` + `_meta.json` `kind == "media"`
  ise atla (`atlanan`, CSV `atlandi`; ffprobe/transkripsiyon çağrılmaz). Eski turlardan kalan `kind: "binary"`
  sayfası güncel **sayılmaz**, medya sayfasıyla değiştirilir. `--redo` hepsini yeniden üretir (transkripsiyon
  dahil; model önbelleği süreç içinde kalır).
- **CSV:** `outputs/logs/medya_donustur.csv` — başlık `file,slug,status,note,at`; `status`:
  `ok` (note `süre=…; transkripsiyon=ok (1.03 sn)`), `atlandi`, `hata` (note `ffprobe yok/başarısız: …` ya da istisna).
- **Hata izolasyonu:** dosya okuma/ffprobe/istisna koşuyu öldürmez; her dosya kendi try bloğunda. Bozuk dosya
  yine de sayfasını alır (yukarıdaki "çıkarılamadı" sayfası) ve `hatali` sayılır; çıkış kodu yine 0'dır.
  Transkripsiyon hatası (model yok/ağ yok/transcribe istisnası) sayfayı **düşürmez**, `hatali` sayılmaz;
  transkripsiyon durumu `hata` olur, `--redo` ile yeniden denenebilir.
- **Gizlilik:** `gizlilik_tara.redakte` (varsa) md metnine uygulanır; token/parola gibi değerler başlık,
  etiketler ve transkriptte `[REDACTED:<TÜR>]` olur, `_meta.json` `redacted` = bulgu sayısı.
  `gizlilik_tara.dosya_adi_reddi` kararı intake katmanının işidir (bu modül ayrıca gizli ad filtresi uygulamaz).

### Sayfa düzeni (`cleaned/<slug>/<slug>.md`)

```markdown
<!-- s.1 -->
# deneme.mp4

## Medya bilgisi

- Süre: 1 sn
- Biçim: mov,mp4,m4a,3gp,3g2,mj2 (QuickTime / MOV)
- Bit hızı: 148968 b/s (~149 kbps)
- Boyut: 18621 bayt (~18.2 KB)
- Video: h264 320x240, 25 fps
- Ses: aac, 1 kanal, 44100 Hz (mono)
- Etiketler: title=Kovan Deneme; artist=Test; encoder=Lavf63.1.101; …

## Ses transkripsiyonu

_dil: tr (olasılık 0.98) · model: small · süre: 1.0 sn · 1 segment_

[00:00 → 00:01] Merhaba dünya.
```

- Süre ≥ 60 sn ise parantez içinde `(2 dk 5.4 sn)`, ≥ 3600 sn ise `(1 sa 2 dk 3.4 sn)` biçimi eklenir.
- Ses-only dosyada `Video:` satırı yoktur; video-only dosyada `- Ses: yok (ses akışı bulunamadı)` yazılır.
  Etiket yoksa `- Etiketler: yok`.
- Etiket sırası: `title, artist, album, album_artist, comment, date, genre, track, disc, composer, lyrics,
  encoder`, ardından kalanlar alfabetik; `k=v` biçiminde `; ` ile ayrılır.
- `md_kur`'a `meta["tr"]` verilmezse (doğrudan çağrı) bölüm `Transkripsiyon yapılmadı: transkripsiyon
  çalıştırılmadı` yazar, `transkripsiyon.durum = "atlandi"`.

ffprobe yoksa / başarısızsa (bozuk dosya ya da ffprobe kurulu değil) — **dosya kaybolmaz**:

```markdown
<!-- s.1 -->
# bozuk.mp4

## Medya bilgisi

ffprobe bulunamadı/başarısız — medya üstverisi çıkarılamadı; dosya adı/boyut/sha256 kayda geçirildi.

- Dosya adı: bozuk.mp4
- Uzantı: .mp4
- Boyut: 2460 bayt (~2.4 KB)
- SHA-256: <64 hex>

## Ses transkripsiyonu

Transkripsiyon yapılmadı: ffprobe başarısız — medya bilgisi yok
```

Bu durumda `isle` sayacı **`hatali`** artırır, CSV'ye `hata` satırı yazar, `_meta.json` `ffprobe: false` olur.
Sayfa yazıldığı için ikinci koşu onu güncel sayıp atlar; yeniden denemek için `--redo` gerekir.

### `_meta.json`

```json
{
 "kind": "media",
 "ext": ".mp4",
 "sure_sn": 1.0,
 "format": "mov,mp4,m4a,3gp,3g2,mj2",
 "ffprobe": true,
 "video": {"codec": "h264", "width": 320, "height": 240, "fps": 25.0, "avg_frame_rate": "25/1"},
 "audio": {"codec": "aac", "channels": 1, "sample_rate": 44100, "channel_layout": "mono"},
 "redacted": 0,
 "sayfa": 1,
 "transkripsiyon": {"durum": "ok", "dil": "tr", "model": "small", "kar": 84, "segment": 2,
                    "sure_sn": 8.188, "gecen_sn": 1.03},
 "boyut": 18621,
 "sha256": "…",
 "medya": "ok"
}
```

- Zorunlu alanlar: `kind: "media"`, `ext`, `sure_sn` (float|null), `format` (ffprobe `format_name`|null),
  `ffprobe` (true|false), `video` (nesne|null), `audio` (nesne|null), `redacted` (int), `transkripsiyon` (nesne).
- Ek alanlar: `sayfa: 1`, `boyut`, `sha256` (isle tarafından hesaplanır), `medya: "ok"|"cikarilamadi"`
  (gorsel_donustur'daki `aciklama` alanının karşılığı).

## Sözleşme notları (grinder / diğer ajanlar için)

- Grinder `stage_convert` bağlantısı: `python scripts/medya_donustur.py <space> [--redo]` alt süreci (A5
  `stage_convert`'e ekledi) ya da `medya_donustur.isle(space, redo=…, sessiz=…)`. Dönüş: `{"islenen","atlanan","hatali"}`.
  Grinder alt süreci `KOVAN_MEDYA_TRANSKRIPSIYON=0` vermek isterse transkripsiyon atlanır (üstveri yine çıkar).
- `metin_donustur` bu uzantıları `BAŞKA_HAT_UZANTILARI`'na alıp atlar (A2 yaptı); eski `binary` sayfası
  `kind:"media"` sayfasıyla değişir (resume ölçütü `kind == "media"`).
- `cleaned/<slug>/_meta.json` `kind: "media"` ve `transkripsiyon.durum` taşır; arama/indeks katmanı `kind`
  süzgecinde medya türünü, transkript metni de md sayfasından okur. Ham dosya `sources/raw`'da değişmez.
- Üstveri deterministiktir (aynı ffprobe sürümü aynı md/meta); transkripsiyon cihaz/model sürümüne göre
  küçük farklar gösterebilir (`tiny` zayıf, varsayılan `small`).

## Testler

```powershell
$env:KOVAN_WHISPER_INDIRME="<istersen önbellek dizini>"   # opsiyonel; yoksa models/hf/whisper kullanılır
& "D:/kovan/.venv/Scripts/python.exe" -m unittest discover -s tests -p "test_medya.py"
# 28 test OK:
#  ffprobe: (a) gerçek ffprobe + stdlib `wave` 1 sn sessiz WAV → sure_sn ~1.0, audio.codec pcm_s16le,
#      channels 1, sample_rate 8000, video None (ffprobe yoksa skip); bozuk/olmayan dosya → None; _fps_coz
#  transkripsiyon birimleri: KOVAN_MEDYA_TRANSKRIPSIYON=0 → atlandi (hata None, neden); varsayılan açık +
#      env çözümleme (model small, cihaz, indirme yolu); faster_whisper yok (sys.modules None) →
#      atlandi=True hata="faster-whisper kurulu değil"; model yükleme hatası → hata, istisna yok;
#      sahte faster_whisper ile model önbelleği (tek yükleme), generator tüketimi, metin birleştirme,
#      dil/olasılık/süre, vad_filter=True, language parametresi; VAD yoksa vad_filter=False
#  md_kur: başlık satırı + [00:00 → 00:02] segmentleri; ses-only; ok/bos/atlandi/hata durumları; ffprobe
#      yoksa "çıkarılamadı" sayfası; redaksiyon (başlık + etiket + transkript, kar); _zaman_damgasi
#  isle: mock ffprobe + mock transkripsiyon → md/meta/CSV (transkripsiyon=ok (0.42 sn)); resume ikinci koşu
#      atlar (ffprobe/transkripsiyon çağrılmaz); --redo; eski binary sayfası değişir; env=0 → atlandi;
#      video-only → "ses akışı yok" (transkripsiyon çağrılmaz); transkripsiyon hata/istisna → sayfa yazılır,
#      hatali artmaz; sahte .mp4 → "çıkarılamadı" sayfası + meta ffprobe=false; başka türlere dokunmaz;
#      slug çakışması/tekil ad; boş/rawsız space; CLI (rc0, transkripsiyon logu, atlanan=1; olmayan space rc2)
#  gerçek smoke: faster_whisper kuruluysa alt süreçte `tiny` + 1,2 sn saf ton WAV → hata None, atlandi False,
#      metin boş olabilir; model indirilemezse/çalışamazsa skip + not (CPU/float32 ile hızlı)
```

**Gerçek smoke sonucu (bu makine):** `tiny` HF'den indi (78,2 MB, ~16 sn; `model.bin` SHA-256 eşleşti);
ilk çağrı (model yükleme + VAD + transcribe, CUDA float16) 21,8 sn, ikinci çağrı (8,2 sn konuşma) 0,45 sn.
Saf 440 Hz ton 1,5 sn → `hata: null`, `atlandi: false`, `segment_sayisi: 0`, `metin: ""` (durum `bos`,
`vad: true`). `test_medya.py` içindeki smoke testi `tiny`'yi `runtime/models/hf/whisper`'a bir kez indirir
(soğuk koşu ~38 sn), sonraki koşularda önbellekten ~15 sn (import süresi) çalışır; ağ yoksa skip eder.

## Sınırlar / açık kalanlar

- **Transkripsiyon kalitesi modele bağlı:** varsayılan `small` dengeli; `tiny` (test/smoke) Türkçede zayıf
  (dili "en" sanabilir, kelimeleri bozabilir). Dil `dil` parametresiyle sabitlenebilir (`transkripsiyon(path,
  dil="tr")`; `isle` otomatik algılamayı kullanır). İlk kullanımda **`small` ≈ 460 MB indirir**.
- **Hız:** ilk dosyada `import faster_whisper` (~14 sn) + model yükleme (CUDA soğuk ~14 sn; CPU int8 ~17 sn
  kuantizasyon) + indirme; sonraki dosyalarda dosya başına transcribe (CUDA float16 `tiny` 8 sn ses ~0,45 sn;
  `small` daha uzun). Çok uzun ses/videolarda süre ses uzunluğuyla doğrusal büyür (paralel transkripsiyon yok).
- **VAD:** `vad_filter=True` varsayılan; onnxruntime içe aktarımı çöken bir kurulumda otomatik
  `vad_filter=False` (sessizlikte halüsinasyon riski artar; `meta`/sonuçta `vad: false`).
- **ffprobe zorunlu:** ffmpeg/ffprobe kurulu değilse tüm medya dosyaları "çıkarılamadı" sayfası alır
  (`ffprobe: false`, `hatali`). Bu ortamda ffmpeg 9.0.1 (ffprobe dahil) kuruludur.
- **Bozuk/yarım dosyalar:** ffprobe hata verirse üstveri ve transkripsiyon yoktur; dosya adı/boyut/sha256
  yedek sayfası yazılır. Bozuk ses dosyası (ffprobe geçip decode hatası veren) transkripsiyon `hata` alır.
- **Etiket kodlaması:** ffprobe'un döndürdüğü etiket metni olduğu gibi yazılır (ID3/MP4 etiket kodlaması
  bozuksa bozuk görünebilir). Kapak resmi (attached_pic) ayrıca açıklanmaz/betimlenmez.
- **Arşiv içi medya** (zip/tar içindeki mp3/mp4) bu modülün kapsamı dışındadır (arşiv çıkarma ayrı hat).
- **Alt yazı/konuşma metni** (`.srt/.vtt`) bu modülün değil `metin_donustur` genel metin hattının işidir.
- **Paket pinleri:** requirements.txt'te `ctranslate2==4.6.0`, `onnxruntime==1.20.1`, `setuptools<81`,
  `faster-whisper==1.2.1`, `pillow-heif==1.9.0`, `av==18.1.1` güncellenmeli (bu ajanın dosyası değil).

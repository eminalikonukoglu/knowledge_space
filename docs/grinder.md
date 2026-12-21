# KOVAN Öğütücü (`kovan_grind.py`) — Kesintisiz Toplu İşleme Orkestratörü

**Sürüm:** P2 iş paketi + P4-C çoklu format (txt/md/docx) · 2026-12-21
**Dosya:** `scripts/kovan_grind.py` + `scripts/metin_donustur.py` (yalnız stdlib + `subprocess`; torch/numpy import etmez)
**Test:** `tests/test_grinder.py` + `tests/test_metin.py`

---

## 1. Amaç

Öğütücü, bir KOVAN space'ine (petek) gelen dokümanları tek komutla, kesintisiz ve
hataya dayanıklı biçimde uçtan uca işleyen orkestratördür:

```
inbox → intake (sha256 dedupe) → doğrulama → PDF→MD (marker_runner)
      + txt/md/docx→MD (metin_donustur) → vektör (artımlı)
      → graf (resume'lı) → norm → kartlar (kapılı) → paket → durum
```

Temel ilkeler:

- **Gömülü yol yok:** `--space` zorunludur; tüm yollar bu kökten türetilir.
- **Tek örnek (single-instance):** `grind.lock` sayesinde aynı space'te ikinci koşu reddedilir.
- **Hata izolasyonu:** Bir aşama çökse, zaman aşımına uğrasa ya da script'i eksik olsa bile
  koşu ölmez; hata `grind_status.json` + `grind.log`'a yazılır, mantıklıysa sonraki aşamalar sürer.
- **Kalıcı durum + log:** `grind_state.json` (tur sayacı, kart temeli, son hatalar),
  `grind_status.json` (atomik), `grind.log` (5 MB üzeri `grind.log.1`'e rotasyon).
- **Aşamalar ayrı süreçte:** Her aşama `sys.executable` (öğütücüyü çalıştıran aynı Python) ile,
  `scripts/` klasöründen **mutlak** script yoluyla koşar. Ortam: `os.environ` kopyası +
  `KOVAN_SPACE=<space>` + `PYTHONIOENCODING=utf-8`.

---

## 2. Kullanım örnekleri

```powershell
# Tek seferlik tur (varsayılan mod --once'dır)
python scripts/kovan_grind.py --space D:/kovan/spaces/aero-control --once

# inbox klasörü açıkça verilerek tek tur
python scripts/kovan_grind.py --space D:/kovan/spaces/yeni-petek --inbox D:/gelen/kitaplar --once

# Kesintisiz izleme: tur → durum → 60 sn bekle → tur ... (Ctrl+C ile temiz çıkış)
python scripts/kovan_grind.py --space D:/kovan/spaces/aero-control --watch --poll 60

# Sadece durum: hiçbir aşama koşmaz; grind_status.json + inbox kuyruğu özetini basar
python scripts/kovan_grind.py --space D:/kovan/spaces/aero-control --status

# Yalnız intake + durum (ör. hızlı dosya kabulü / test)
python scripts/kovan_grind.py --space <space> --inbox <inbox> --once --stages intake,status

# Ağır aşamaları atlayarak (ör. GPU yokken)
python scripts/kovan_grind.py --space <space> --once --skip-vector --skip-graph --skip-cards

# Watch modunu sınırlı tur sayısıyla dene (test)
python scripts/kovan_grind.py --space <space> --watch --poll 1 --max-cycles 2
```

### CLI seçenekleri

| Seçenek | Varsayılan | Açıklama |
|---|---|---|
| `--space <klasör>` | **zorunlu** | Petek kökü. Yoksa çıkış kodu 2. |
| `--inbox <klasör>` | `<space>/inbox` | Gelen dosya klasörü. Yoksa oluşturulmaz, uyarı loglanır ve intake "boş" geçer. |
| `--once` | varsayılan | Tek tur koş, çık. |
| `--watch` | — | Sonsuz döngü: tur → durum → `--poll` kadar bekle. Ctrl+C'de kilit bırakılır, çıkış kodu 130. |
| `--poll <sn>` | `20` | Watch modunda turlar arası bekleme. |
| `--max-cycles <N>` | `0` (sınırsız) | En fazla N tur (test/deneme için; `--once` için anlamsız). |
| `--skip-vector` | kapalı | `vector` aşamasını atlar (not: `atlandi (--skip-vector)`). |
| `--skip-graph` | kapalı | `graph` aşamasını atlar. |
| `--skip-cards` | kapalı | `cards` aşamasını atlar (kart temeli güncellenmez; sonraki koşuda yeniden değerlendirilir). |
| `--workers <N>` | `12` | `batch_extract.py --workers N` değeri. |
| `--status` | — | Aşama koşmadan durum özetini basar ve çıkar. Kilit almaz, dosya yazmaz. |
| `--stages a,b,...` | tümü | Virgüllü aşama listesi. Verilenler **kanonik sırada** koşar. Geçerli: `intake,verify,convert,vector,graph,norm,cards,pack,status`. Bilinmeyen ad → çıkış kodu 2. |
| `--stage-timeout <sn>` | `10800` (3 saat) | Aşama başına zaman aşımı. Aşılırsa süreç ağacı öldürülür, hata izole edilir. |
| `--scripts-dir <klasör>` | bu dosyanın klasörü | Aşama scriptlerinin arandığı klasör (test/ileri düzey). |

### Çıkış kodları

| Kod | Anlam |
|---|---|
| `0` | Koşu tamamlandı (aşama hataları olsa bile; ayrıntı `grind_status.json` → `stages`, `recent_errors`). |
| `2` | Kullanım hatası: `--space` yok / space klasörü yok / bilinmeyen aşama / **başka koşu aktif (kilit)**. |
| `130` | Ctrl+C ile kesildi (kilit `finally` ile silinir, loga satır yazılır). |

---

## 3. Aşamalar

| # | Aşama | Ne koşar | Atlama |
|---|---|---|---|
| 1 | `intake` | Öğütücünün kendisi (süreç içi): inbox üst düzey dosyaları | inbox yoksa/boşsa "boş" |
| 2 | `verify` | `python scripts/korpus_zemin.py` (açılabilirlik → `rejected/drm/`) | — |
| 3 | `convert` | `python scripts/marker_runner.py` (PDF→MD, resume'lı) + `python scripts/metin_donustur.py <space>` (`.txt/.md/.docx`→MD, resume'lı; kaynak yoksa hızlı no-op) | — |
| 4 | `vector` | `python scripts/build_vector_index.py` (kitap-başına resume) | `--skip-vector`; vector hata verirse `graph` atlanır |
| 5 | `graph` | `python scripts/batch_extract.py --batch-size 5 --workers <workers>` | `--skip-graph`; vector denenip başarısız olduysa `atlandi: vector basarisiz` |
| 6 | `norm` | `python scripts/graf_norm.py` | her zaman koşar |
| 7 | `cards` | `python scripts/build_fact_cards.py` (TAM üretim ~11 dk) | `--skip-cards`; kapı: yalnız yeni kitap varsa veya `cards.npy` yoksa |
| 8 | `pack` | `python scripts/space_pack.py <space>` | script yoksa sessizce atlanır (`space_pack.py yok, atlandi`) |
| 9 | `status` | `grind_status.json` atomik yazımı (tmp + `os.replace`) | — |

Her aşama kendi sürecinde koşar; alt sürecin stdout+stderr'i **satır satır** `grind.log`'a
`    | <satır>` biçiminde yazılır. Aşama kayıtları `grind_status.json`'daki `stages` sözlüğüne
`{ok, started, duration_s, rc, note}` olarak işlenir. `--skip-*` ile atlanan aşamalar
`ok=true, rc=null, note="atlandi (--skip-vector)"` olarak görünür.

### 3.1 Intake kuralları

Desteklenen formatlar: **`.pdf`, `.txt`, `.md`, `.docx`** (küçük/büyük harf fark etmez).
Yalnız **üst düzey dosyalar** taranır (alt klasörlere girilmez; `_kopyalar`,
`_desteklenmeyen` gibi klasörler bu yüzden kendi kendini taramaz). Dosya adına göre sıralı işlenir:

| Girdi | Sonuç |
|---|---|
| `.pdf` / `.txt` / `.md` / `.docx` ve geçerli | sha256 hesaplanır; `sources/raw/` kökündeki **tüm dosyalarla** (yalnız PDF değil) aynı hash varsa **kopya**: `inbox/_kopyalar/<ad>`'a taşınır, loglanır, atlanır. Aynı ada sahip **farklı** içerik varsa ad `ad_2.<uzantı>`, `ad_3.<uzantı>` ... yapılır. Yeni dosya `sources/raw/`'a **taşınır** (`shutil.move`). Aynı turda gelen iki özdeş dosyadan ilki alınır, ikincisi kopya sayılır. |
| Herhangi bir desteklenen dosya, 0 byte | `sources/raw/rejected/on_kontrol/<ad>`'a taşınır + log ("RED bos dosya (0 byte)"). |
| `.txt` / `.md` ama içerik yalnız boşluk (satır sonu, sekme, boşluk) | `sources/raw/rejected/on_kontrol/<ad>`'a taşınır + log ("RED bos dosya (yalniz bosluk)"). |
| `.pdf` ama ilk 1024 byte içinde `%PDF-` yok | `sources/raw/rejected/on_kontrol/<ad>`'a taşınır + log ("RED PDF imzasi yok"). |
| `.docx` ama zip imzası (`PK`) yok, zip bozuk ya da içinde `word/document.xml` yok | `sources/raw/rejected/on_kontrol/<ad>`'a taşınır + log ("RED DOCX gecersiz (..."). |
| Diğer her uzantı (ör. `.png`, `.xyz`, `.part`, `.crdownload`) | `inbox/_desteklenmeyen/<ad>`'a taşınır + log ("desteklenmeyen format"). |

Notlar:
- Mevcut `sources/raw/` hash haritası yalnız inbox'ta işlenecek desteklenen dosya varken (tembel) kurulur;
  boş inbox turlarında GB'larca dosya yeniden hash'lenmez.
- Bozuk/DRM'li ama `%PDF-` başlığı taşıyan PDF'ler `verify` aşamasında (`korpus_zemin.py`) `rejected/drm/`'e gider;
  `korpus_zemin.py` ve `marker_runner.py` yalnız `*.pdf` glob'lar — non-PDF kaynaklara dokunmaz.
- Hedef klasörlerde ad çakışması `_2`, `_3` ... ekiyle çözülür.
- 0 byte, boşluk-only metin, imzasız PDF veya geçersiz DOCX hiçbir zaman `sources/raw/` köküne yazılmaz.

### 3.2 Çoklu format dönüştürme (`scripts/metin_donustur.py`)

`convert` aşaması `marker_runner.py`'dan **sonra** `python scripts/metin_donustur.py <space>` çağırır
(alt süreç, `KOVAN_SPACE` + `PYTHONIOENCODING=utf-8` ortamıyla). Script stdlib + `kovan_paths` kullanır;
GPU/torch yoktur. Space'te `.txt/.md/.docx` kaynağı yoksa hızlı no-op yapar.

| Kaynak | Dönüşüm |
|---|---|
| `sources/raw/*.txt`, `*.md` | UTF-8 okunur (`utf-8-sig`; UTF-8 değilse `cp1254`, o da olmazsa `errors="replace"`). `\f` (form-feed) varsa her dilim ayrı sayfa, yoksa tek sayfa. |
| `sources/raw/*.docx` | `zipfile` + `xml.etree.ElementTree` ile `word/document.xml`: `w:p` paragrafları metne çevrilir (`w:t`, `w:tab`→sekme, `w:br/w:cr`→satır sonu), `w:tbl` satırları `hücre | hücre` biçiminde birleştirilir; gövde sırası korunur (`w:sdt` sarmalı açılır). `Heading1`/`Title` gibi stiller `#`, `##` ... başlığa dönüşür. Tek sayfa (`<!-- s.1 -->`). |
| Çıktı | `cleaned/<slug>/<slug>.md` — `marker_runner.native_extract` ile aynı biçim: `# <slug>` + `<!-- s.N -->` sayfa blokları (bu işaretleri `build_vector_index.chunk_book` okur). |

Kurallar:
- **Slug:** dosya adı küçük harfe çevrilir, Türkçe harfler ASCII'ye katlanır (`ç→c, ğ→g, ı→i, ö→o, ş→s, ü→u`),
  alnum-dışı her karakter `-` olur, baştaki/sondaki `-` atılır; boşsa `belge`. Çakışma varsa `-2`, `-3` ...
  (sıralı tarama deterministiktir; aynı ada sahip `.md`/`.txt` gibi). PDF'in `cleaned/<stem>` klasörünü
  sahiplendiği slug'lar ezilmez (non-PDF kaynak `-2` alır).
- **Sayfa işareti kuralı:** form-feed `\f` sayfa ayırıcıdır (`sayfa 1\fsayfa 2` → `<!-- s.1 -->`, `<!-- s.2 -->`);
  sondaki boş sayfalar atılır, aradaki boş sayfa korunur. Form-feed yoksa tek `<!-- s.1 -->`. DOCX tek sayfadır.
  `marker_runner.native_extract` ile birebir aynı düzen kullanıldığı için vektör indeksi aynı sayfa aralıklarını üretir.
- **Resume / idempotent:** `cleaned/<slug>/<slug>.md` varsa ve `mtime(md) >= mtime(kaynak)` ise atlanır
  (`--redo` zorlar). Kaynak güncellenirse md yeniden üretilir.
- **Hata izolasyonu:** bozuk docx (bozuk zip, geçersiz XML, `word/document.xml` eksik) veya okunamayan dosya
  `HATA <dosya>: <Tip>: <mesaj>` olarak stdout'a (öğütücüde `grind.log`'a) ve `outputs/logs/metin_donustur.csv`'ye
  yazılır; diğer dosyalar işlenmeye devam eder, script 0 ile çıkar.
- **Rapor:** `METIN DONUSTUR: islenen=N atlanan=N hatali=N` özet satırı; ayrıntılar `outputs/logs/metin_donustur.csv`
  (`file,slug,status,note,at`).
- `convert` aşaması iki alt adımı da dener; biri hata verse bile diğeri koşar. Sonuç tek `convert` kaydında birleşir:
  ikisi de başarılıysa `note="tamam"`, değilse `note="pdf: ... | metin: ..."` ve `rc` başarısız ilk alt adımın rc'si.

### 3.3 Kart (cards) kapısı

`build_fact_cards.py` tüm kartları ve `cards.npy`'yi baştan ürettiği için (~11 dk) her turda koşmaz:

1. `index/fact_cards/cards.npy` yok (veya 0 byte) ya da `cards.jsonl` yok → **koşar** (`cards.npy yok`).
2. `grind_state.json` içinde kart temeli (`cards.books`) yok ama `cards.npy` var → **koşmaz**;
   mevcut kartlar korunur ve o anki `cleaned/` kitap listesi temel alınır (`temel alindi: N kitap`).
   (Mevcut bir space ilk kez öğütücüye verildiğinde boşuna 11 dk harcanmaz.)
3. Temel var: `cleaned/` altındaki güncel kitap kümesi (`cleaned/<ad>/<ad>.md`) temelde olmayan
   yeni kitap içeriyorsa → **koşar** (`yeni kitap: ...`); yoksa **koşmaz** (`gerek yok (yeni kitap yok)`).
4. Başarılı üretimden sonra temel güncellenir. Üretim başarısızsa temel korunur → sonraki turda yeniden denenir.
5. `--skip-cards` verilirse temel güncellenmez; bir sonraki (skip'siz) koşuda yeni kitaplar yine yakalanır.

---

## 4. Dosyalar (hepsi `<space>/outputs/logs/` altında)

| Dosya | İçerik | Yazım |
|---|---|---|
| `grind.lock` | `{"pid": ..., "started_at": ISO, "host": ...}` | `O_CREAT\|O_EXCL` ile atomik oluşturma; normal bitişte/Ctrl+C'de `finally` ile silinir. |
| `grind_status.json` | Son/aktif koşu durumu (aşağıda) | Atomik: `grind_status.json.tmp.<pid>` + `os.replace`. |
| `grind_state.json` | Kalıcı durum: `cycle`, `cards:{books, built_at}`, `recent_errors`, `last_cycle_at` | Atomik (tmp + `os.replace`). |
| `grind.log` | Tüm öğütücü + alt süreç çıktı satırları (`YYYY-MM-DD HH:MM:SS [tur N] ...`) | Eklemeli; dosya 5 MB'ı aşınca `grind.log.1`'e döndürülür (tek yedek). |

### `grind_status.json` şeması

```json
{
 "updated_at": "2026-12-21T14:05:12+03:00",
 "pid": 23100,
 "cycle": 3,
 "mode": "watch",
 "stages": {
  "intake":  {"ok": true,  "started": "...", "duration_s": 0.034, "rc": 0,    "note": "alinan=1 kopya=0 red=0 desteklenmeyen=0"},
  "verify":  {"ok": true,  "started": "...", "duration_s": 12.5,  "rc": 0,    "note": "tamam"},
  "convert": {"ok": true,  "started": "...", "duration_s": 41.2,  "rc": 0,    "note": "tamam"},
  "vector":  {"ok": true,  "started": "...", "duration_s": 0.0,   "rc": null, "note": "atlandi (--skip-vector)"},
  "graph":   {"ok": false, "started": "...", "duration_s": 0.0,   "rc": null, "note": "atlandi: vector basarisiz"},
  "norm":    {"ok": true,  "started": "...", "duration_s": 1.1,   "rc": 0,    "note": "tamam"},
  "cards":   {"ok": true,  "started": "...", "duration_s": 0.0,   "rc": null, "note": "gerek yok (yeni kitap yok)"},
  "pack":    {"ok": true,  "started": "...", "duration_s": 0.0,   "rc": null, "note": "space_pack.py yok, atlandi"},
  "status":  {"ok": true,  "started": "...", "duration_s": 0.0,   "rc": 0,    "note": "grind_status.json yazildi"}
 },
 "inbox_pending": 2,
 "counts": {"raw_pdf": 47, "raw_docs": 47, "cleaned_md": 47, "chunks": 23001, "entities": 88120, "cards": 82947},
 "recent_errors": [
  {"at": "...", "cycle": 2, "stage": "graph", "rc": 1, "note": "rc=1 | son satir: ..."}
 ],
 "current_stage": null
}
```

- `counts` (dosya/byte sayımı; torch/numpy yüklenmez):
  `raw_pdf` = `sources/raw/*.pdf` (üst düzey) · `raw_docs` = `sources/raw/` üst düzeyindeki tüm desteklenen
  kaynaklar (`.pdf + .txt + .md + .docx`) · `cleaned_md` = `cleaned/**/*.md` ·
  `chunks` = `index/vector/_all.meta.jsonl` satır sayısı (yoksa `*.meta.jsonl` toplamı) ·
  `entities` = `graph_entities_clean.jsonl` (yoksa `graph_entities.jsonl`) satır sayısı ·
  `cards` = `index/fact_cards/cards.jsonl` satır sayısı.
- `inbox_pending`: inbox üst düzeyindeki dosya sayısı.
- `recent_errors`: son 5 hata (kalıcı; turlar arası korunur).
- `current_stage`: koşu sırasında o an çalışılan/başlamak üzere olan aşama (heartbeat); tur bitince `null`.
- Durum dosyası tur başında değil, her aşama başlarken (heartbeat) ve bittiğinde güncellenir;
  uzun süren `graph`/`vector` sırasında `updated_at` + `current_stage` canlılık göstergesidir.

### Kilit davranışı

- `grind.lock` varsa ve içindeki `pid` **yaşıyorsa** → `KOVAN ogutucu: baska kosu aktif (pid=...)` yazılır, çıkış kodu **2**; kilit dosyasına ve durum dosyasına dokunulmaz.
- `pid` yok / süreç ölmüş / dosya bozuk JSON → **bayat kilit** sayılır, silinip yenisi yazılır.
- Süreç canlılığı Windows'ta `OpenProcess` + `GetExitCodeProcess` ile (Windows'ta `os.kill(pid, 0)` süreci öldürebildiği için kullanılmaz), POSIX'te `os.kill(pid, 0)` ile bakılır.
- `--status` kilit almaz; kilit varsa `kilit: VAR pid=... canli=True/False` satırı basar.

---

## 5. Hata durumları ve izolasyon

| Durum | Davranış |
|---|---|
| Aşama `rc ≠ 0` | `stages.<ad>.ok=false, rc=<kod>, note="rc=... \| son satir: <son anlamlı çıktı satırı>"`; `recent_errors`'a eklenir; sonraki aşamalar (mantıklıysa) sürer. |
| Zaman aşımı (`--stage-timeout`) | Süreç ağacı öldürülür (Windows `taskkill /F /T`, POSIX `killpg`); `ok=false, rc=null, note="zaman asimi (N sn)"`; sonraki aşamalar sürer. |
| `vector` denendi ve başarısız | `graph` koşmaz: `ok=false, rc=null, note="atlandi: vector basarisiz"` (bu bir bağımlılık atlamasıdır; `recent_errors`'a ayrıca yazılmaz, vector hatası zaten oradadır). |
| `verify` başarısız | `convert` yine denenir (PDF'lerin bir kısmı yine işlenebilir). |
| Script eksik | `ok=false, rc=null, note="script yok: <ad>.py"`; koşu sürer. |
| Aşama beklenmedik istisna | `ok=false, rc=null, note="istisna: <Tip>: <mesaj>"`; koşu sürer. |
| Intake'te tek dosya hatası (ör. kilitli dosya) | Dosya loglanır, diğerleri işlenmeye devam eder; intake `ok=false, rc=1, note="... hata=N"`. |
| Ctrl+C | Çalışan alt süreç ağacı öldürülür, aşama `kesildi (CTRL-C)` olarak işlenir, durum yazılır, kilit silinir, çıkış 130. |
| Beklenmeyen tur hatası (watch) | Loglanır, `--poll` kadar beklenip sonraki tura geçilir. |

Aşama hataları öğütücünün çıkış kodunu değiştirmez (0); koşunun sağlığı `grind_status.json`
(`stages[*].ok`, `recent_errors`) ve `grind.log` üzerinden izlenir.

---

## 6. Ölçek ve watch modu notları

- **Watch döngüsü her turda tüm seçili aşamaları çağırır.** `build_vector_index.py` her çağrıda
  embedding modelini yükler; `marker_runner.py`/`batch_extract.py` resume'lı olsa da süreç açılışı
  ve model yükleme maliyeti vardır. Boş bir inbox'ı sık yoklamak için:
  - `--poll` değerini büyütün (ör. 300–900 sn) veya
  - yalnız dosya kabulü için `--watch --stages intake,status --poll 30` kullanıp ağır işleri
    ayrı bir `--once`/`--watch` koşusuyla yapın.
- Uzun `graph` koşuları (binlerce chunk, LLM) tek aşamada saatler sürebilir; `--stage-timeout`
  varsayılanı 3 saattir. Daha uzun partiler için artırın; `batch_extract.py` checkpoint'i
  (`extract_state.json`) sayesinde sonraki tur kaldığı yerden devam eder.
- 1.000 doküman ≈ 500k chunk ölçeğinde `_all.npy` brute-force araması ve tam bellek yükleme
  sınırına gelinir (bkz. denetim raporu P4: ANN/LanceDB, `cards.npy` float16). Öğütücü bu
  sınırı değiştirmez; aşamaları sırayla ve izole biçimde yürütür. Intake tarafında maliyet
  doğrusaldır: her yeni PDF için sha256 + mevcut raw PDF'lerin bir kez hash'lenmesi.
- `counts` hesabı dosya satır sayımıdır (binary okuma, ~onlarca ms); 80k+ satırlı graf
  dosyalarında bile kabul edilebilir. Durum heartbeat'i her aşamada bir kez yazılır.

---

## 7. Testler

```powershell
# runtime kökünden (C:\...\knowledge_space\runtime)
python -m unittest tests.test_grinder tests.test_metin -v
```

- Torch/model gerekmez; tüm koşular `C:\Users\108097\AppData\Local\Temp\ivmex` altındaki geçici
  mini-space'lerde yapılır, `tearDown`'da silinir. Gerçek space'e yalnız **okuma** (pypdf ile
  ilk 2 sayfa çıkarma) yapılır; bulunamazsa stdlib ile üretilen geçerli bir mini PDF kullanılır.
- `test_grinder` kapsamı: intake kovaları (sağlam PDF + `.txt` / bozuk PDF / bozuk docx / 0 byte /
  boşluk-only metin / `.png` desteklenmeyen / tuhaf ad: boşluk + Türkçe karakter), `.txt/.md/.docx`
  kabulü + txt sha256 kopya (`_kopyalar`; mevcut raw non-pdf'e ve aynı tura karşı), non-pdf ad
  çakışması (`_2`), varsayılan/özel/olmayan inbox, kilit (canlı pid → rc 2, bayat pid → devam,
  bozuk kilit), `--watch --max-cycles`, `--status`, log rotasyonu, hatalı kullanım, gerçek alt
  süreçte `run_script` (rc, zaman aşımı, çıktı akışı, env), sahte scriptlerle tam sıra/argüman/
  `KOVAN_SPACE` aktarımı (`metin_donustur.py <space>` dahil), `.txt/.md/.docx` uçtan uca hat
  (intake → convert → vector → graph → norm → cards → pack), convert'in gerçek `metin_donustur.py`
  ile koşması, convert kısmi hata raporu, `--skip-*`, kart kapısı (cards.npy yok / temel alma /
  yeni kitap / gerek yok), vector hatası → graph atlama, verify hatası → convert devam, zaman
  aşımı izolasyonu, eksik script, `recent_errors` son 5.
- `test_metin` kapsamı: `slugify` (Türkçe → ASCII, boş → `belge`), `sayfala` (form-feed, sondaki
  boş sayfa, `\r\n`), `md_kur` sayfa işaretleri (`build_vector_index.chunk_book` regex'i ile),
  UTF-8-SIG BOM + cp1254 fallback, sentetik docx (paragraf, Heading/Title stili, `w:tbl` satırları
  ` | ` ile), txt/md/docx uçtan uca üretim, resume (güncel → atla; kaynak yeni → yeniden üret;
  `--redo`), bozuk docx izolasyonu (bozuk zip, geçersiz XML, `word/document.xml` yok; diğer dosya
  işlenir, rc 0), slug çakışması + PDF sahipliğinin korunması, boş/olmayan space, `KOVAN_SPACE`
  varsayılanı.
- Hız notu: Bazı makinelerde Python süreç başlatma yavaştır (~4–12 sn). Bu yüzden testlerin çoğu
  `kovan_grind.main()`'i süreç içinde çağırır ve sahte aşama scriptlerini süreç içi
  `FakeRunner` ile koşar; gerçek alt süreç davranışı `RunScriptTests` ve gerçek CLI testi
  (`IntakeTests.test_intake_once_all_buckets_cli`) ile ayrıca doğrulanır.

---

## 8. Bilinen sınırlar / notlar

- **Çoklu format kapsamı:** `.pdf` + `.txt` + `.md` + `.docx`. Eski `.doc`, `.odt`, `.epub`,
  `.xlsx` gibi biçimler desteklenmez → `inbox/_desteklenmeyen/`.
- **DOCX sınırları:** yalnız `word/document.xml` gövdesi okunur (paragraflar + tablolar + Heading
  stilleri). Üstbilgi/altbilgi, dipnot, resim/OCR, yorum ve izlenen değişiklikler çıkarılmaz;
  Word'ün sayfa sonu işaretlerinden sayfa bölünmesi yapılmaz → docx tek sayfa (`<!-- s.1 -->`)
  olarak işaretlenir. Txt/md'de sayfa yalnız `\f` (form-feed) ile bölünür; sayfa işareti olmayan
  uzun metinler vektör indeksinde tek sayfa (s.1) olarak chunk'lanır.
- **`space_pack.py` (değiştirilmedi):** paket/gezgin `has_raw_pdf` alanını yalnız
  `sources/raw/<slug>.pdf` varlığına bakarak doldurur; bu yüzden yalnız `.txt/.md/.docx`
  kaynağı olan kitaplarda `has_raw_pdf=false` görünür (kitap yine cleaned/vektör/graf/kart
  katmanlarında yer alır). Raporlama/istatistik amaçlı bu alan P4 kapsamında `space_pack.py`'de
  düzeltilebilir.
- `korpus_zemin.py` (verify) ve `marker_runner.py` yalnız `sources/raw/*.pdf` dosyalarını işler;
  `.txt/.md/.docx` dosyalarına dokunmaz (onların doğrulaması intake'te, dönüşümü
  `metin_donustur.py`'dedir).
- Aşama scriptleri (`korpus_zemin.py`, `marker_runner.py`, `build_vector_index.py`,
  `batch_extract.py`, `graf_norm.py`, `build_fact_cards.py`) öğütücü tarafından düzenlenmez;
  space'i `KOVAN_SPACE` ortam değişkeninden okurlar (P1 refactor'u). Eski, gömülü yollu bir
  script sürümüyle koşulursa o aşama yanlış space'e dokunabilir — scriptlerin `KOVAN_SPACE`'e
  uyduğundan emin olun.
- `pack` aşaması `scripts/space_pack.py`'nin varlığına bağlıdır (P3); yoksa sessizce atlanır.
- Kilit canlılığı yerel makinede pid üzerinden kontrol edilir; `host` alanı bilgi amaçlıdır.
  Ağ paylaşımındaki bir space'te başka makineden alınmış kilit, pid yerelde bulunamazsa bayat
  sayılabilir.
- Kilit dosyası süreç `TerminateProcess`/`kill -9` ile zorla öldürülürse kalır; pid ölü olduğu
  için sonraki koşu bunu bayat sayıp ezer.
- `intake` inbox'ta bekleyen yarım indirme (`.part`, `.crdownload`) gibi geçici dosyaları da
  "desteklenmeyen" sayıp `_desteklenmeyen/`'e taşır; dosyaları inbox'a yalnız kopyalama
  tamamlandıktan sonra bırakın.
- `metin_donustur.py` kaynak dosyaları `sources/raw`'dan **silmez/taşımaz** (salt okur); hedef
  `cleaned/<slug>/<slug>.md`'yi üretir. PDF dönüşümüyle aynı `cleaned/` ağacını paylaşır.
- Inbox'ta alt klasörler taranmaz; `_kopyalar`, `_desteklenmeyen` klasörleri öğütücünün kendi
  arşivleridir.


## Uçtan uca kanıt — P4-C çoklu format (2026-12-21, geçici mini petek)

Gerçek `kovan_grind.py` + gerçek `metin_donustur.py` ile geçici mini petekte (dosya komutlarıyla,
torch/model gerektirmeyen aşamalar için `--skip-vector --skip-graph --skip-cards`):

- Girdi: `notlar.txt` (form-feed ile 2 sayfa), `ders-notu.md`, sentetik `belge.docx`
  (paragraf + Heading + tablo), bir de desteklenmeyen `resim.png` ve bozuk `bozuk.docx`.
- intake: `alinan=3 kopya=0 red=1 desteklenmeyen=1` (txt/md/docx `sources/raw`'a; bozuk docx
  `rejected/on_kontrol`'e; png `_desteklenmeyen`'e).
- convert: `marker_runner.py` (PDF yok → hızlı) + `metin_donustur.py <space>` →
  `cleaned/notlar/notlar.md` (`<!-- s.1 -->`, `<!-- s.2 -->`),
  `cleaned/ders-notu/ders-notu.md` (tek `<!-- s.1 -->`), `cleaned/belge/belge.md` (tek
  `<!-- s.1 -->`, `# Giris` başlığı, `Ad | Değer` tablo satırı).
- `status`: `counts.raw_docs=3`, `raw_pdf=0`, `cleaned_md=3`.
- İkinci koşu: `metin_donustur` hedefleri güncel olduğu için `ATLA` (idempotent).
- Not: mini kanıtta `--skip-graph` verildiği için `graph_entities.jsonl` hiç oluşmadı; `norm`
  aşaması (mevcut davranış, bu iş paketinin dışı) bu dosya yokken `FileNotFoundError` ile
  `HATA` verdi. Intake/convert/vector-skip/pack/status katmanları beklendiği gibi çalıştı
  (`counts.raw_docs=3, raw_pdf=0, cleaned_md=3`). Graf+norm birlikte gerçek ikinci petekte
  (`docs/ikinci_petek_kaniti.md`) doğrulandı.
- **Gerçek ikinci petek (6 arXiv makalesi, PDF hattı + tüm aşamalar):**
  `D:\kovan\spaces\makine-ogrenmesi` — `docs/ikinci_petek_kaniti.md`.
- **Unit:** `python -m unittest tests.test_grinder tests.test_metin -v` → 29 + 15 = 44 test OK;
  `python -m unittest discover -s tests` → 88 test OK (diğer ajanların testleri dahil).

## Uçtan uca kanıt (2026-12-21, P2 mini petek)

> Not: Bu koşu P2 döneminde, çoklu format desteğinden önce yapıldı; o zaman `.txt` dosyaları
> `_desteklenmeyen/`'e gidiyordu. P4-C ile `.txt/.md/.docx` artık kabul edilir (yukarıdaki kanıt).

Gerçek aşama scriptleriyle, geçici mini petekte (yeni_petek.py iskeleti) çalıştırıldı:

- **Girdi:** inbox = 2 sayfalık gerçek PDF (adaptive-control.pdf ilk 2 sayfa, pypdf) + ozuk.pdf (%PDF değil) + 
otlar.txt.
- **Tur 1 (tam hat, --once --workers 2):** rc=0, toplam ~13,5 dk (soğuk model yükleme baskın).
  - intake 0.3 sn (alınan=1, kopya=0, red=1 → sources/raw/rejected/on_kontrol/bozuk.pdf, desteklenmeyen=1 → inbox/_desteklenmeyen/notlar.txt)
  - verify 10.7 sn · convert 423.1 sn (marker soğuk) · vector 198.4 sn (bge-m3 soğuk) · graph 27.3 sn (12 varlık / 5 ilişki) · norm 2.3 sn · cards 150.1 sn (11 kart; cards.npy yoktu → üretildi) · pack 5.1 sn (manifest.json, SPACE_GUIDE.md, space_map, toc, entity_index) · status
  - space_explore.py <mini> overview → 1 kitap · 1 chunk · 12 varlık · 5 ilişki · 11 kart
- **Tur 2 (--skip-vector --skip-graph --skip-cards):** rc=0, 39 sn; marker mevcut md'yi atladı (7.2 sn); intake inbox yok → boş; state cycle: 2.
- **Tur 3 (kart kapısı testi):** --stages intake,convert,cards,status → cards: OK | gerek yok (yeni kitap yok), cards.npy zaman damgası değişmedi.
- **Unit:** python -m unittest discover -s tests -v → **52 test OK** (test_portability 15 + test_fixes 14 + test_grinder 23; torch gerektirmez).

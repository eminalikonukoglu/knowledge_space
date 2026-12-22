# KOVAN — Gizlilik Tarayıcısı (`scripts/gizlilik_tara.py`)

**Tarih:** 2026-12-22 · **Ajan:** U4 — Güvenlik, Risk ve Bütünlük · **İş:** P0-4 (plan §3.5, §4 Ajan 4 madde 1)
**Modül:** `scripts/gizlilik_tara.py` (yalnız **stdlib**) · **Testler:** `tests/test_gizlilik.py` (30 test; GPU/LLM/ağ yok)
**Sözleşme:** `redakte`, `dosya_adi_reddi`, `dosya_denetle`, `rapor_yaz`, CLI (`--tara`, `--kuru-kosu`, `--pii`)

---

## 1. Ne yapar, ne yapmaz?

- **Yapar:** Metindeki gizli değerleri `[REDACTED:<TUR>]` ile değiştirir; dosya adına göre `.env`/anahtar dosyalarını reddeder; ofis/epub/zip dosyalarını şifreli OLE, bozuk zip, zip-bomb, makro, güvensiz üye yolu ve harici formül için denetler; HTML'de script/olay özniteliği uyarısı verir; bulguları **değer içermeyen** CSV'ye yazar.
- **Yapmaz:** `sources/raw/` ham dosyalarını değiştirmez (ham kaynak ham kalır; README uyarısı geçerli). Gerçek `.env` dosyasını okumaz/yazmaz. Ağ/LLM/GPU kullanmaz. Harici formülü **nötrleştirmez**; uyarı verir (dönüştürücü formülü yalnız metin olarak yazar, formül çalıştırılmaz).
- **Kural:** Ham gizli değer bulguda, raporda, stdout/stderr'de **asla** yer almaz. Yalnız tür (`tur`), satır (`satir`), adet (`adet`) ve dosya/slug/adet/zaman raporlanır.

## 2. Desen kataloğu (`redakte`)

`redakte(metin: str, pii: bool = False) -> {"metin": str, "bulgular": [{"tur","adet","satir"}], "toplam": int}`

| `tur` | Desen (özet) | Değişen kısım |
|---|---|---|
| `PRIVATE_KEY` | `-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----` | Blokun tamamı `[REDACTED:PRIVATE_KEY]` (satır sayısı korunur: bloktaki `\n` kadar yeni satır bırakılır) |
| `AWS_AKIA` | `AKIA[0-9A-Z]{16}` | Eşleşmenin tamamı |
| `OPENAI_SK` | `(?<![A-Za-z0-9_])sk-[A-Za-z0-9_-]{20,}` (`sk-proj-…` dahil) | Eşleşmenin tamamı; sol sınır `task-…` gibi kelime içi yanlış eşleşmeyi önler |
| `GITHUB` | `gh[pousr]_[A-Za-z0-9_]{20,}` veya `github_pat_[A-Za-z0-9_]{20,}` | Eşleşmenin tamamı |
| `SLACK` | `xox[baprs]-[A-Za-z0-9-]{10,}` | Eşleşmenin tamamı |
| `GOOGLE_API` | `AIza[0-9A-Za-z_-]{35}` | Eşleşmenin tamamı |
| `JWT` | `eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}` | Eşleşmenin tamamı |
| `URL_KREDENS` | `://<kullanıcı>:<parola>@` | Yalnız parola kısmı: `://kullanici:[REDACTED:URL_KREDENS]@host` |
| `PAROLA_ATAMA` | `(password\|passwd\|pwd\|secret\|token\|api[_-]?key\|access[_-]?key\|şifre\|parola\|anahtar)\s*[:=]\s*["']?<değer≥6>` — tırnaklı değerde boşluk da kabul edilir (`"cok gizli parola"`), tırnaksızda boşluk/noktalama keser | Yalnız değer: anahtar adı, ayraç ve açılış tırnağı kalır (`password = "[REDACTED:PAROLA_ATAMA]"`) |
| `PII_IBAN` *(yalnız `pii=True`)* | `TR` + 24 hane (boşluklu yazım dahil) + **mod-97 doğrulaması** | Eşleşmenin tamamı `[REDACTED:PII_IBAN]` |
| `PII_TCKN` *(yalnız `pii=True`)* | `[1-9]\d{10}` + **iki kontrol hanesi doğrulaması** | Eşleşmenin tamamı `[REDACTED:PII_TCKN]` |

- **Türkçe anahtar kelimeler:** `şifre`, `parola`, `anahtar` büyük/küçük harf ve `İ/ı/I/i` varyantlarıyla eşleşir (`ŞİFRE = "…"` dahil); `sifre` (ASCII) da yakalanır.
- **Satır numarası:** 1-tabanlı. Çok satırlı `PRIVATE_KEY` bloğunda blokun **başlangıç** satırıdır. Değiştirmeler satır sayısını korur; sonraki bulguların satırı kaymaz.
- **Toplama:** Aynı `(tur, satir)` eşleşmeleri tek bulguda `adet` olarak toplanır (ör. aynı satırdaki iki AWS anahtarı → `adet=2`). `toplam` = tüm `adet`'lerin toplamı.
- **Sıra:** `PRIVATE_KEY` → token desenleri (`AWS_AKIA`, `OPENAI_SK`, `GITHUB`, `SLACK`, `GOOGLE_API`, `JWT`) → `URL_KREDENS` → `PAROLA_ATAMA` → (isteğe bağlı) PII. Özgül token, atama değerinden önce reddedilir (ör. `password = "sk-…"` → `OPENAI_SK`).
- **İdempotentlik:** `[REDACTED:…]` ikinci koşuda yeniden eşleşmez (`toplam=0`, metin değişmez). Özel istisna: `PAROLA_ATAMA` değeri `[REDACTED:` ile başlıyorsa atlanır.

### 2.1 İstisnalar (eşleşme sayılmaz)

Değerin küçük harfe çevrilmiş hâli (tırnaklar temizlenir) aşağıdakilerden birini içeriyorsa eşleşme **sayılmaz** ve metin değiştirilmez:

| İstisna | Örnek |
|---|---|
| `example` | `AKIA…EXAMPLE`, `password = "example123"` |
| `changeme` | `api_key = "changeme123"` |
| `placeholder` | `secret = "placeholder-value"` |
| `xxx` | `token = "xxxxxx"` |
| `<...>` | `parola = "<sizin-parolaniz>"` |
| `${...}` | `anahtar = "${API_KEY}"` |
| `os.environ`, `getenv` | `password = os.environ["PW"]`, `token = getenv("TOKEN")` |
| Saf hex hash | Çift uzunlukta, ≥32 karakter yalnız `[0-9a-f]` (örn. sha256 64 hex) → `api_key = "<64 hex>"` |
| Zaten redakte | `[REDACTED:…]` içeren değer |

## 3. Dosya adı reddi (`dosya_adi_reddi`)

`dosya_adi_reddi(path) -> (red: bool, neden: str)` — dosya adı küçük harfe çevrilerek karşılaştırılır; `.env.example` de reddedilir (belge olsa bile güvenli tarafta kalınır).

| Kural | Örnekler |
|---|---|
| `.env`, `.env.*` | `.env`, `.env.local`, `.env.production`, `.env.example` |
| `id_rsa`, `id_rsa.*` | `id_rsa`, `id_rsa.pub` |
| `id_ed25519`, `id_ed25519.*` | `id_ed25519`, `id_ed25519.pub` |
| `*.pem`, `*.key`, `*.p12`, `*.pfx` | `foo.pem`, `server.KEY`, `cert.p12`, `cert.pfx` |
| `*.kdbx` | `vault.kdbx` |
| `credentials*.json` | `credentials.json`, `credentials-prod.json` |
| `service_account*.json` | `service_account.json`, `service_account_dev.json` |

Normal dosyalar (`normal.py`, `notes.md`, `data.json`, `credentials.txt`, `kitap.pdf`) → `(False, "")`.

## 4. Dosya ön denetimi (`dosya_denetle`)

`dosya_denetle(path, *, max_uye=20000, max_acik_bayt=200*1024*1024, max_oran=100.0) -> {"karar":"kabul"|"red","neden":str,"uyarilar":[...]}`

Parametreler varsayılan değerlerle sözleşmedir; testlerde küçük eşik verilebilir. Dosya içeriği **açılmadan** (zip merkezi dizini / `file_size` / `compress_size` üzerinden) karar verilir; zip-bomb testi bellekte 200 MB açmaz.

| Durum | Karar | `neden` / `uyarilar` |
|---|---|---|
| Dosya başı OLE imzası `D0 CF 11 E0` | **red** | `şifreli/eski OLE (D0 CF 11 E0 başlığı)` |
| Zip tabanlı aday (uzantı `.zip/.xlsx/.xlsm/.docx/.pptx/.epub/…`, sihirli bayt `PK…` veya `zipfile.is_zipfile`) açılamıyor | **red** | `bozuk zip: <istisna>` |
| Üye sayısı > 20.000 | **red** | `zip-bomb: üye sayısı … > …` |
| Açılmış toplam (`Σ file_size`) > 200 MB | **red** | `zip-bomb: açılmış toplam … > …` |
| Sıkıştırma oranı `file_size / compress_size` > 100× (veya `compress_size<=0`) | **red** | `zip-bomb: sıkıştırma oranı …x > 100x` |
| Üye yolu `..` bileşeni, `/` ile mutlak veya `C:` sürücü yolu | **red** | `zip-guvenlik: güvensiz üye yolu (…)` |
| Şifreli zip üyesi (`flag_bits & 1`) | **red** | `şifreli zip üyesi (…)` |
| Herhangi bir yolda `vbaProject.bin` | **red** | `makro: vbaProject.bin (…)` |
| `xl/`, `word/`, `ppt/` altındaki `.xml` üyelerinde `<f>…</f>` formül içeriğinde `WEBSERVICE(`, `DDE`, `CALL(`, `EXEC(` (büyük/küçük harf duyarsız; üye başına ilk 3 MB okunur) | **kabul** | `uyarilar`: `harici-formül:<üye>:<formül özeti>` (60 kar) |
| HTML uzantısı (`.html/.htm/.xhtml`) veya içerik `<html`/`<!doctype html`; içinde `<script` ya da ` on\w+\s*=` | **kabul** | `uyarilar`: `html-script` |
| Temiz dosya | **kabul** | `neden=""`, `uyarilar=[]` |

Not: Zip'ler HTML sayılmaz; birden çok red nedeni `"; "` ile birleştirilir. Harici formül uyarısı kararı **red**'e çevirmez; dönüştürücü formülü metin olarak yazar (formül değerlendirilmez).

## 5. Rapor şeması (`rapor_yaz`)

`rapor_yaz(space, kayitlar) -> Path` · dosya: `<space>/outputs/logs/gizlilik_raporu.csv`

```
file,slug,tur,satir,adet,at
kitap.md,kitap,AWS_AKIA,3,2,2026-12-22 14:05:09
```

- Başlık **tam olarak** `file,slug,tur,satir,adet,at` — **değer sütunu yoktur**.
- `at` = `YYYY-mm-dd HH:MM:SS` (kayıtta `at` varsa o kullanılır).
- Dosya yoksa başlık yazılır; ikinci çağrı başlığı tekrarlamaz, satır ekler.
- `kayitlar` içindeki dict'lerde `deger`/`metin`/`ham` gibi fazladan alanlar olsa bile **yalnız** yukarıdaki 6 alan yazılır (testle doğrulanır).
- `slug`: `cleaned/<slug>/<slug>.md` için `<slug>`; diğer dosyalarda dosya kök adı.

## 6. CLI

```powershell
# Dosya tarama + rapor + stdout özet
python scripts/gizlilik_tara.py <space> --tara <dosya>... [--pii]

# Salt okunur denetim: cleaned/ + sources/raw/ metinleri; HİÇBİR ŞEY YAZMAZ
python scripts/gizlilik_tara.py <space> --kuru-kosu [--pii]
```

- `--tara`: dosyalar sırayla `dosya_adi_reddi` → `dosya_denetle` → `redakte`'den geçer. Reddedilen dosya taranmaz (`RED: <ad> (<neden>)`). Bulgular `gizlilik_raporu.csv`'ye yazılır (bulgu yoksa yalnız başlık). stdout: en fazla 10 örnek `dosya:satir: TUR` + özet satırı:
  `GIZLILIK: N dosya, M bulgu (AWS_AKIA=2, PAROLA_ATAMA=1)` (bulgu yoksa `(temiz)`). Ham değer stdout'a basılmaz.
- `--kuru-kosu`: yalnız `cleaned/` ve `sources/raw/` altındaki metin uzantılı dosyalar (`.md .txt .json .jsonl .tsv .csv .py .html .htm .xml .yaml .yml .ini .cfg .log .rst .tex`); `rejected/` ve `__pycache__/` atlanır; ikili dosyalar (`.pdf`, görsel, arşiv…) taranmaz. Gizli adlı dosyalar **okunmaz** (sayı not olarak basılır). Çıktı: en fazla 10 örnek `goreli/yol:satir: TUR`, özet satırı (`GIZLILIK: …`), `kuru-kosu: yazma yok`. `outputs/` altına hiçbir dosya/dizin oluşturmaz.
- `--pii` verilmezse IBAN/TCKN taraması kapalıdır (varsayılan).
- `--tara` ile `--kuru-kosu` karşılıklı dışlayan gruptadır; biri zorunludur.

### 6.1 Gerçek space üzerinde salt okunur denetim (2026-12-22)

`python scripts/gizlilik_tara.py D:\kovan\spaces\aero-control --kuru-kosu` → **4,7 sn**, `GIZLILIK: 76 dosya, 0 bulgu (temiz)`, `kuru-kosu: yazma yok`; `outputs/logs/gizlilik_raporu.csv` oluşmadı (öncesi/sonrası `False`). 76 dosya = 72 `cleaned/*/*.md` + 4 `_meta.json`; `sources/raw` yalnız PDF olduğu için taranacak metin yok.

## 7. U5 entegrasyon notları (grinder / intake)

`kovan_grind.py` ve dönüştürücüler `gizlilik_tara`'yı **lazy import** (`try/except ImportError`) ile çağırır; modül yoksa akış çalışmaya devam eder.

1. **Intake — dosya adı reddi:** her inbox öğesi için `red, neden = gizlilik_tara.dosya_adi_reddi(path)`. `red` ise dosya `sources/raw/rejected/gizli/` altına taşınır, `intake`/`verify` kaydına neden yazılır; içerik okunmaz.
2. **Intake — ön denetim (ofis/epub/zip/HTML):** `denetim = gizlilik_tara.dosya_denetle(path)`.
   - `denetim["karar"] == "red"` → `sources/raw/rejected/on_kontrol/` altına taşınır; `neden` kayda geçer.
   - `karar == "kabul"` ve `uyarilar` doluysa dosya kabul edilir; uyarılar (`harici-formül:…`, `html-script`) intake/convert notuna eklenir. `html-script` için dönüştürücü `<script>`/`on*` öğelerini atar (U1 `ofis_donustur`), `harici-formül` için formül metin olarak yazılır.
3. **Dönüştürme — redaksiyon:** metin üreten dönüştürücüler (`metin_donustur`, `ofis_donustur`, `kod_donustur`, `repo_donustur`, `marker_runner` çıktısı istenirse) nihai metne `sonuc = gizlilik_tara.redakte(metin)` uygular (`sonuc["metin"]` yazılır; `redacted = sonuc["toplam"]` `_meta.json`'a yazılabilir). Ham değer `cleaned/`'e, `index/`'e, `cards`'a, LLM prompt'una girmez.
4. **Rapor:** intake/dönüşüm sonunda her bulgu için `kayitlar.append({"file": dosya_adi, "slug": slug, "tur": b["tur"], "satir": b["satir"], "adet": b["adet"]})`; toplu `gizlilik_tara.rapor_yaz(space, kayitlar)` çağrılır. Değer alanı eklenmez; rapor `outputs/logs/gizlilik_raporu.csv`'ye eklemeli yazılır.
5. **PII:** varsayılan kapalı; intake `--pii` bayrağını kullanıcı isterse `redakte(metin, pii=True)` ile açar.
6. **Denetim:** yayın öncesi `python scripts/gizlilik_tara.py <space> --kuru-kosu` salt okunur çalıştırılabilir; rapor/çıktı üretmez.

## 8. Sınırlar / açık notlar

- Desenler sezgisel regex kataloğudur (detect-secrets benzeri); yüksek entropili rastgele dizeleri yakalamaz, yalnız bilinen biçimleri yakalar. Bilinmeyen biçimler için `--kuru-kosu` + insan kontrolü önerilir.
- `--tara` dosyayı UTF-8 (BOM'lu UTF-16 dahil) metin olarak okur; zip içindeki XML'ler ayrıca taranmaz (ön denetim yalnız harici formül uyarısı verir). Ofis dosyalarının hücre metinleri dönüştürücüde `redakte`'den geçirilmelidir.
- Tırnaksız değerler boşluk/noktalamada biter (sözleşme: tek belirteç, ≥6 kar); tırnaklı değerlerde boşluklu ifadenin tamamı reddedilir (`parola = "cok gizli parola"` → `parola = "[REDACTED:PAROLA_ATAMA]"`). Çok satırlı tırnaklı değerler (`\r\n` içeren) yakalanmaz; 7. tur iyileştirmesidir.
- `dosya_adi_reddi` `id_dsa`/`id_ecdsa` gibi diğer SSH anahtar adlarını kapsamaz (bu tur sözleşmesi `id_rsa`/`id_ed25519`); gerekirse listeye eklenir.

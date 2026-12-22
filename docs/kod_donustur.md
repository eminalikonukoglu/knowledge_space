# KOVAN — Kod ve Repo Dönüştürücüleri (`kod_donustur`, `repo_donustur`, `sembol_indeksi`, `space_kod`)

**Tarih:** 2026-12-22 · **Ajan:** U3 (Kod ve Repo Ajanı, P0-3 + hafif repo) · **Plan:** `docs/kapasite_uygulama_plani_5ajan.md` §3.2, §3.4, §3.5, §4 Ajan 3
**Kod:** `scripts/kod_donustur.py`, `scripts/repo_donustur.py`, `scripts/sembol_indeksi.py`, `scripts/space_kod.py` (hepsi yeni, **stdlib-only**) · **Test:** `tests/test_kod.py` (24), `tests/test_repo.py` (10)

Tek cümle: `.py` dosyaları Python `ast` ile **sembol sembol** (fonksiyon/async/sınıf/metot) `cleaned/<slug>/<slug>.md` içine `<!-- s.N -->` blokları olarak yazılır; her blok ≤ 2400 karakterdir; `index/symbols.tsv` + `space_kod.cmd_symbol` ile ajan "hangi dosyada hangi sembol, hangi satırda" sorusunu tek çağrıda yanıtlar. Bir repo klasörü `repo_donustur` ile aynı hatta girer; `index/repos/<slug>.json` + `index/repo_map.md` (≤ 6 KB) + `index/files.tsv` üretilir.

---

## 1. Modül sözleşmeleri (çağrı imzaları)

### `scripts/kod_donustur.py`
| Fonksiyon | Dönüş | Not |
|---|---|---|
| `sembol_cikar(src: Path) -> list[dict]` | `[{no,name,type,container,line_start,line_end,signature,doc_chars,doc}]` | `no` = 1..n sembol sırası (blok no değil); `SyntaxError`, NUL/ikili → istisna |
| `sembol_cikar_metin(text: str, dosya="<string>") -> list[dict]` | aynı | metinden, dosya okumadan |
| `donustur_eser(src: Path, slug: str) -> {"md","meta","symbols"}` | saf; diske yazmaz | `meta={"kind":"py","redacted":N,"symbols":N,"lines":LOC,"lang":"py"}`; `symbols` satırlarındaki `no` = md blok numarası (`read <slug> <no>`) |
| `isle(space, redo=False, sessiz=False) -> dict` | `{"islenen","atlanan","hatali","semboller"}` | `sources/raw/*.py` (üst düzey) → `cleaned/<slug>/`; log `outputs/logs/kod_donustur.csv`; sonunda `sembol_indeksi.yaz(space)` |
| `kaynak_oku(src) -> (text, encoding)` | metin + kodlama adı | `tokenize.detect_encoding`; BOM/CRLF normalize; NUL → `ValueError` |
| `import_modulleri(text)`, `import_satirlari_metin(text)` | kök modül adları / import kaynak satırları | repo import sayımı + özet için |
| `slugify(name)` | ASCII slug | `metin_donustur.slugify` ile birebir aynı mantık (bağımsız kopya; import bağımlılığı yok) |
| `main(argv)` | çıkış kodu | `python scripts/kod_donustur.py [space] [--redo]` |

### `scripts/repo_donustur.py`
| Fonksiyon | Dönüş | Not |
|---|---|---|
| `isle(space, repo_dir=None, slug=None, max_dosya_mb=5, max_dosya=5000, sessiz=False) -> dict` | repo_dir verilirse tek sonuç `{"durum":"ok","slug","cleaned","files","atlanan","secret","loc","symbols","bloklar","redacted","git","kirpilan","uyarilar","sure_sn"}`; `repo_dir=None` ise `{"durum":"ok","repolar":[...]}` | `repo_dir=None`: `space/sources/repos/*` klasörleri yerinde işlenir. Hatalı repo_dir → `{"durum":"hata","hata":...}` |
| `main(argv)` | çıkış kodu | `python scripts/repo_donustur.py [space] --repo <klasör> [--ad <slug>] [--max-dosya-mb 5] [--max-dosya 5000] [--sessiz]`; `--repo` yoksa `sources/repos/*` işlenir |

### `scripts/sembol_indeksi.py`
| Fonksiyon | Dönüş | Not |
|---|---|---|
| `yaz(space) -> int` | yazılan sembol satırı sayısı | `cleaned/*/symbols.jsonl` → `index/symbols.tsv`; `tmp + os.replace` atomik; bozuk satır atlanır |
| `oku(space) -> list[dict]` | `[{book,path,name,type,container,line_start(int),line_end(int),sig,doc90,no(int)}]` | `symbols.tsv` yoksa `[]` |
| `fold(s)` | Türkçe-duyarlı katlama | `ÇÖZÜM → cozum`, `İstanbul → istanbul`, `ıspanak → ispanak` |
| `main(argv)` | çıkış kodu | `python scripts/sembol_indeksi.py [space]` |

### `scripts/space_kod.py` (stdlib; `space_explore.py`'dan **import etmez**)
| Fonksiyon | Dönüş | Not |
|---|---|---|
| `cmd_symbol(space, ad, limit=10) -> str` | çıktı metni; hata `hata: ...` | `index/symbols.tsv`; fold + alt-dizi; tam ad eşleşmeleri önce; `ad` en az 2 karakter (fold'lu) |
| `cmd_repo(space, ad, tree=False, symbols=None, hot=False, file=None) -> str` | çıktı metni; hata `hata: ...` | repo adı fold + alt-dizi (tam eşleşme önce; birden çok alt-dizi → `hata: repo adı belirsiz`); öncelik: `file` > `symbols` > `hot` > `tree` > varsayılan harita |
| `main(argv)` | 0 ok / 1 `hata:` / 2 kullanım | `python scripts/space_kod.py <space> symbol "<ad>" [--limit N]` · `python scripts/space_kod.py <space> repo "<ad>" [--tree] [--symbols "<ad>"] [--hot] [--file "<yol>"]` |

---

## 2. Sembol çıkarma kuralları (`sembol_cikar`)

- **Sembol sayılanlar:** üst düzey `def`, `async def`, `class`; ayrıca üst düzey sınıfların **doğrudan** gövdesindeki `def`/`async def` metotları. `@property`, `@staticmethod`, `@classmethod`, `@decorator` ve async metotlar dahildir.
- **Sembol sayılmayanlar:** iç içe fonksiyonlar, sınıf içindeki iç sınıflar ve onların metotları, `lambda`'lar. Bunlar üst sembolün gövdesinde (dolayısıyla md kod çitinde) kalır.
- **`type`:** `"def"` | `"async def"` | `"class"` | `"method"` (async metot da `"method"`).
- **`container`:** metot için sınıf adı (`"Foo"`), diğerlerinde `""`.
- **Satır aralığı:** `line_start` = dekoratörlerin ilki varsa onun satırı, yoksa `def`/`class` satırı; `line_end` = AST `end_lineno` (gövdenin son satırı).
- **`signature`:** dekoratörsüz, tek satır, gövdesiz (`ast.unparse`): `def topla(a: int, b: int=2) -> int`, `async def getir(x)`, `class Foo(Base)`; 400 kar'a kısaltılır.
- **`doc` / `doc_chars`:** `ast.get_docstring(node, clean=True)` (tam docstring, girinti temizlenmiş); yoksa `""` / `0`.
- **Kodlama:** `tokenize.detect_encoding` (PEP 263 çerezleri: `# -*- coding: cp1254 -*-`, UTF-8 BOM vb.); `\r\n`/`\r` → `\n`; NUL baytı → `ValueError("ikili dosya (NUL bayt)")`.
- **Boş dosya:** `sembol_cikar` → `[]`; `donustur_eser` yalnız modül sayfası (`<!-- s.1 -->` + `# <modül>`) üretir (`meta.symbols=1`, `lines=0`). `isle()` boş/yalnız-boşluk `.py` dosyasını **hata** olarak loglar ve atlar (intake'in "boş dosya red" kuralı ile uyumlu).

---

## 3. `cleaned/<slug>/` biçimi — `.py` (`kind="py"`)

````text
<!-- s.1 -->
# <modül>
<modül docstring'i>

## Importlar
- `import os`
- `from pathlib import Path`

## Sabitler
- `MAX_KAR = 2400`

<!-- s.2 -->
## def slugify (L47-L53)
def slugify(name: str) -> str
Dosya adi/kokunden ASCII slug...
```python
def slugify(name: str) -> str:
    ...
```

<!-- s.3 -->
## method Foo.bar (L11-L15)
def bar(self) -> str
Metot docstring'i
```python
    def bar(self) -> str:
        ...
```
````
- **Modül sayfası (`s.1`):** `# <modül>` (dosya kökü, slug değil) + varsa modül docstring'i + üst düzey import listesi (try/if blokları içindekiler dahil) + `ALL_CAPS` üst düzey sabit özeti (`AD = değer`, değer 60 kar'a kısaltılır). Sayfa 2400 kar'ı aşarsa ardışık `s.1, s.2…` bloklarına bölünür (devam başlığı `# <modül> (devam)`).
- **Sembol blokları:** `<!-- s.N -->` + `## <tür> <ad> (L<ls>-L<le>)` (metot: `## method Foo.bar (L11-L15)`) + imza + docstring + ```` ```python ```` gövde (kaynak satırları `ls..le` **birebir**, dekoratörler dahil).
- **> 2400 kar sembol:** aynı sembol ardışık bloklara bölünür; devam başlığı `## <tür> <ad> (L<ls>-L<le>) · parça 2`; her blokta kod çiti yeniden açılıp kapanır; imza her blokta yinelenir, docstring yalnız ilk blokta. Bölme önce **satır sınırından**, satır tek başına sığmıyorsa **karakterden** yapılır. `symbols.jsonl`'de aynı `name` her blok için ayrı satırdır (`no` = o bloğun `s.N`'i, tekil ve artan; `line_start/line_end` tanımın tam aralığıdır).
- **`gizlilik_tara.redakte` hook'u:** modül import edilebiliyorsa md önce redakte edilir (`meta["redacted"]` = md'deki bulgu sayısı). Redaksiyon blok boyutunu büyütebileceği için md 2400 kar sınırı yeniden ölçülür; gerekirse bloklar daha küçük iç sınırla (2360…1800) yeniden kurulur. Aynı redaksiyon `symbols.jsonl` içindeki `doc` ve `signature` alanlarına da uygulanır (`doc_chars` güncellenir) — gizli değer `symbols.tsv`'ye de sızmaz. Modül yoksa no-op (davranış aynı).

**`_meta.json` (py):**
```json
{"kind":"py","redacted":0,"symbols":4,"lines":13,"lang":"py"}
```
`symbols` = md'deki **toplam blok sayısı** (modül sayfası/blokları + sembol blokları; en büyük `s.N`). `lines` = kaynak LOC.

**`symbols.jsonl` (py; satır başına bir JSON):**
```json
{"no":2,"name":"topla","type":"def","container":"","line_start":8,"line_end":13,"signature":"def topla(a: int, b: int=2) -> int","doc_chars":26,"doc":"Topla iki sayı."}
```
Alanlar tam olarak: `no, name, type, container, line_start, line_end, signature, doc_chars, doc`. `no` = ilgili `<!-- s.N -->` bloğu.

---

## 4. `cleaned/<slug>/` biçimi — repo (`kind="repo"`)

````text
# <slug>

<!-- s.1 -->
## .gitignore
_(text, 2 satır)_
gizli_klasor/
*.log

<!-- s.4 -->
## README.md
_(md, 3 satır)_
# Ornek Repo
...

<!-- s.5 -->
## README.md (devam)
...

<!-- s.8 -->
## src/app.py
_(py, 10 satır, 1 sembol)_

**Importlar:** `import os` · `from pathlib import Path`

**Semboller:**
- def `main` (L5-L7)

<!-- s.9 -->
## def main (L5-L7)
dosya: src/app.py
def main()
Ana fonksiyon.
```python
def main():
    """Ana fonksiyon."""
    return 1
```
````
- Dosya sırası: `path` (slug/önekli) küçük harfe göre sıralı. Preamble `# <slug>` + boş satır; tüm `<!-- s.N -->` işaretleri **global, tekil, artan** (1..N); her blok ≤ 2400 kar.
- **`.py` (geçerli):** dosya girişi (`## <yol>` + satır/sembol sayısı + modül docstring'i + importlar + sembol listesi; gerekirse `## <yol> (devam)` blokları) + her sembol için ayrı blok (`## <tür> <etiket> (Lx-Ly)` + `dosya: <yol>` + imza + docstring + ```` ```python ```` gövde; >2400 kar parçalı, `· parça k`). Sembolü olmayan geçerli `.py` tek kod bloğu olarak yazılır.
- **`.py` (SyntaxError/çözülemeyen):** koşu ölmez; dosya **düz metin** olarak kod çiti içinde yazılır, başlıkta `AST çözümlenemedi: SyntaxError: …` notu olur, `symbols.jsonl`'e satır eklenmez; `files.tsv`'de `lang=py, kind=text, converted=1`.
- **Metin/yapılandırma/kod uzantıları** (`.md .txt .rst .json .yaml .yml .toml .ini .cfg .conf .html .xml .css .sh .bat .ps1 .sql .c .h .cpp .go .rs .java .js .ts .jsx .tsx .vue .rb .php .cs .lua .csv .tsv .ipynb …` + özel adlar `Makefile Dockerfile LICENSE README CHANGELOG .gitignore .gitattributes .editorconfig Citation.cff`): `## <yol>` + `_(<lang>, <loc> satır)_` + ham içerik; 2400 kar'ı aşarsa `## <yol> (devam)` blokları (satır sınırından, satır uzunsa karakterden). Kod fence'i yoktur (ham metin).
- **Diğer uzantılar / ikili / boş / > `max_dosya_mb`:** md'ye girmez; `files.tsv`'de `kind=atlandi, converted=0`.
- **Gizli dosya adları:** md'ye girmez, **içeriği hiç okunmaz**; `files.tsv`'de `kind=secret, converted=0`, `sha256=""`, `loc=0`.
- **Not:** yukarıdaki örnekteki `s.` numaraları temsilîdir; gerçek numaralar dosya sırasına göre ardışık ve tekildir (1..N).

**`_meta.json` (repo):**
```json
{"kind":"repo","redacted":0,"files":7,"langs":{"py":3,"md":1,"text":1,"txt":1,"yaml":1},"loc":30,"symbols":4}
```
`files` = **dönüştürülen** dosya sayısı (md'ye giren); `langs` dönüştürülen dosyaların dil dağılımı (azalan); `loc` dönüştürülen dosyaların satır toplamı; `symbols` = `symbols.jsonl` satır sayısı (parçalı sembol blokları ayrı satır). Atlanan/gizli dosyalar yalnız `files.tsv`'de görünür.

**`symbols.jsonl` (repo):** py ile aynı alanlar + **`path`** (repo-göreli, ör. `src/app.py`) — `{"no","path","name","type","container","line_start","line_end","signature","doc_chars","doc"}`; `line_start/line_end` ilgili dosyanın orijinal satır numaralarıdır; `no` = repodaki global `s.N` bloğu.

---

## 5. Repo dosya seçimi, kopya ve güvenlik (`repo_donustur`)

- **Liste:** `.git` varsa `git -C <repo> ls-files -z` (takip edilen dosyalar; alt süreç 30 sn zaman aşımı; git yoksa/rc≠0 → `os.walk`). `.git` yoksa `os.walk` + kök `.gitignore` basit desenleri (`#` yorumları ve `!` istisnaları hariç; `/` içeren desen yol deseni, içermeyen desen herhangi bir yol parçasıyla `fnmatch`; dizin desenleri `desen/` → yol öneki).
- **Atlanan dizinler (`DIR_ATLA`):** `venv .venv node_modules __pycache__ .git build dist .tox .mypy_cache .pytest_cache .ruff_cache .hg .svn .eggs .idea .vscode htmlcov .next .cache .parcel-cache *.egg-info`.
- **Atlanan dosyalar:** ikili uzantılar (`.png .jpg .jpeg .gif .bmp .ico .svg .pdf .zip .gz .exe .dll .so .pyd .pyc .pyo .npy .npz .pt .pth .bin .onnx .woff .woff2 .ttf .mp3 .mp4 .mov .wav .db .sqlite .lock …`), `*.min.js`, `*.min.css`, `*.map`, NUL içeren içerik, boş dosya, `> max_dosya_mb` (varsayılan 5 MB), ilk `max_dosya` (varsayılan 5000) dışında kalanlar (sonuçta `kirpilan`).
- **Gizli dosya adları:** önce `gizlilik_tara.dosya_adi_reddi(Path(rel))` denenir; modül yoksa/istisna olursa minimal liste: `.env`, `.env.*`, `id_rsa*`, `id_ed25519*`, `id_dsa*`, `id_ecdsa*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.kdbx`, `*.jks`, `*.keystore`, `credentials*.json`, `service_account*.json`, `.npmrc`, `.pypirc`, `.netrc`, `.htpasswd`. İçerik asla okunmaz/yazılmaz.
- **Kopya:** `sources/repos/<slug>/` hedefi `repo_dir` değilse `shutil.copytree(..., dirs_exist_ok=True, ignore=...)`; ignore: `DIR_ATLA`, `*.egg-info`, `*.pyc/*.pyo`, gizli adlar. `.git` kopyalanmaz; hedef kaynağın içindeyse/içerirse kopya atlanır (uyarı). `repo_dir` zaten `sources/repos/<slug>` ise yerinde işlenir.
- **Slug:** `--ad` veya klasör adı → `kod_donustur.slugify`; `cleaned/<slug>` başka türde (`kind != "repo"`) varsa `-2, -3…`; aynı repo yeniden işlenince kendi çıktısı ezilir (idempotent: `files.tsv` satırları `slug/` önekiyle değiştirilir, çoğalmaz).
- **Git sıcak dosyalar:** `git -C <repo> log --numstat --format= -n 200` → dosya başına değişiklik sayısı (yeniden adlandırma `{a => b}` / `a => b` sağ adla çözülür); yalnız bu koşuda listelenen dosyalar; en çok 20. `.git` yoksa ve önceki `index/repos/<slug>.json`'da `hot_files` varsa (ör. `sources/repos` kopyasından toplu koşu) liste korunur.
- **Gizlilik redaksiyonu:** `gizlilik_tara.redakte` varsa repo md'si ve sembol `doc`/`signature` alanları redakte edilir; `meta["redacted"]` md'deki bulgu sayısı; blok sınırı yeniden ölçülür (py ile aynı mekanizma).
- **Metin kodlama:** UTF-8 (BOM) → cp1254 → utf-8 replace; `\r\n` → `\n`.

---

## 6. İndeks dosyaları

### 6.1 `index/symbols.tsv` (sembol_indeksi; tüm kitap/repo'lar)
Başlık **tam olarak**:
```
book	path	name	type	container	line_start	line_end	sig	doc90	no
```
- `book` = `cleaned/<slug>` klasör adı; `path` = repo satırlarında repo-göreli yol, py/kitap satırlarında `""`.
- `sig` = tek satır, 120 kar'a kısaltılmış imza; `doc90` = tek satır, ilk 90 kar docstring (`…` ile kısaltılır). Sekme/satır sonu içeremez.
- Sıralama: `(fold(book), fold(path), line_start, no, fold(name))`.
- `no` = `<!-- s.N -->` blok numarası → `read <book> <no>` ile tam blok okunur.
- Yazım atomik (`index/symbols.tsv.tmp` → `os.replace`); `cleaned/*/symbols.jsonl` olmayan klasörler atlanır; bozuk JSON satırı atlanır. `kod_donustur.isle` ve `repo_donustur.isle` sonunda otomatik çağrılır; `python scripts/sembol_indeksi.py <space>` ile de koşulabilir.

### 6.2 `index/files.tsv` — **karar: 6 sütun, `path` başına `<slug>/` öneki (book sütunu yok)**
```
path	lang	loc	sha256	kind	converted
test-repo/.env	env	0		secret	0
test-repo/README.md	md	3	<sha256>	text	1
test-repo/src/app.py	py	10	<sha256>	code	1
test-repo/src/bozuk.py	py	2	<sha256>	text	1
test-repo/veri.bin	bin	0		atlandi	0
```
- Şema §3.4'teki gibi **tam 6 sütun** tutuldu (`path,lang,loc,sha256,kind,converted`); birden çok repoda çakışmamak için `path = "<slug>/<repo-göreli yol>"`. `space_kod.cmd_repo` satırları bu önekle süzer ve kullanıcıya repo-göreli yolu gösterir (`symbols.jsonl`/`symbols.tsv` içindeki `path` ise repo-göreli ve `book` sütunu repo slug'ıdır).
- `kind`: `code` (geçerli `.py`), `text` (metin/config/kod uzantısı veya SyntaxError'lu `.py`), `secret` (adı gizli; içerik okunmadı), `atlandi` (ikili/bilinmeyen/boş/boyut aşımı). `converted`: `1`/`0`; `secret` ve `atlandi` satırlarında `sha256=""`, `loc=0`.
- Repo bazlı değiştirme: aynı `slug/` önekli eski satırlar çıkarılır, yenileri eklenir, `path` (küçük harf) sıralı atomik yazılır.

### 6.3 `index/repos/<slug>.json` (makine haritası)
```json
{
 "slug": "test-repo",
 "files": 7,
 "loc": 30,
 "langs": {"py": 3, "md": 1, "text": 1, "txt": 1, "yaml": 1},
 "entry_points": ["src/app.py"],
 "top_symbols": [{"path": "src/util.py", "count": 3}, {"path": "src/app.py", "count": 1}],
 "hot_files": [{"path": "src/app.py", "commits": 4}],
 "imports": {"os": 2, "json": 1, "pathlib": 1},
 "generated_at": "2026-12-22T15:18:54"
}
```
- `files/loc/langs`: dönüştürülen dosyalar; `top_symbols`: dosya başına **tekil sembol tanımı** sayısı (parçalı bloklar tek sayılır), en çok 20; `entry_points`: adı `main.py`/`app.py`/`__main__.py` olan veya kaynağında `if __name__ == "__main__":` bulunan `.py` dosyaları; `hot_files`: git son 200 commit değişiklik sayısı (en çok 20, yoksa `[]`); `imports`: üst düzey import kök modül adları (göreli importlar hariç; en çok 30, azalan); `generated_at`: yerel ISO zaman.

### 6.4 `index/repo_map.md` (ajan-okunur özet, ≤ 6 KB = 6144 bayt)
`index/repos/*.json` dosyalarından her koşuda yeniden üretilir; tüm repoları kapsar, toplam bayt sınırı 6144'tür (bölüm başına eşit pay; gerekirse satır/bölüm kırpılır). Tek repo:
```markdown
# Repo haritası

## test-repo
dosya: 7 dönüştürülen · LOC: 30 · diller: py 3, md 1, text 1, txt 1, yaml 1 · üretim: 2026-12-22T15:18:54
giriş noktaları: src/app.py
en çok sembollü dosyalar:
  1. src/util.py (3 sembol)
  2. src/app.py (1 sembol)
sıcak dosyalar: yok (git geçmişi yok)
importlar: os (2), json (1), pathlib (1)
```
Birden çok repoda her repo `## <slug>` bölümüdür; `space_kod.cmd_repo` yalnız ilgili bölümü döndürür. Git varsa `sıcak dosyalar (git son 200 commit):` altında `  1. <yol> (N değişiklik)` satırları listelenir.

---

## 7. `space_kod` komutları ve çıktı örnekleri

### `cmd_symbol(space, ad, limit=10)`
```
'topla' → 1 sembol:
1. ornek: L6-L8 · def topla · Topla iki sayı.
   oku: read ornek 2
```
Repoda:
```
'yardim' → 1 sembol:
1. repo: src/util.py L4-L6 · def yardim · Yardim eder.
   oku: read repo 11
```
- Eşleşme: `fold(ad)` (en az 2 kar); önce tam ad (`name` veya `container.name`), sonra önek, sonra alt-dizi; grup içi sıralama `(ad uzunluğu, book, path, line_start, no)`. Çok sonuç → `(ilk N / M; --limit N ile artırın)`.
- Bulunamazsa: `bulunamadı: '<ad>' için sembol yok (denenmiş: tam ad ve alt-dizi '<fold>'; N sembol tarandı).`
- `index/symbols.tsv` yoksa: `hata: index/symbols.tsv yok — önce: python scripts/kod_donustur.py <space> (veya repo_donustur.py)`.
- Türkçe-duyarlı: `ÇÖZÜM` → `cozumle`; `Sinif.bar` nitelikli metot adıyla da bulunur.

### `cmd_repo(space, ad, ...)`
- **Varsayılan:** `index/repo_map.md` (ilgili repo bölümü); 4000 kar'ı aşarsa satır sınırından kırpılır + `… (kısaltıldı; tam harita: index/repo_map.md · makine: index/repos/<slug>.json)`.
- **`tree=True`:** `index/files.tsv`'den `repo <slug> · N dosya (M dönüştürülen, K atlanan):` + `  <yol> [<lang>, <loc> satır]` (dönüştürülen) veya `  <yol> [secret|atlandi]`; en fazla 60 satır + `… +X dosya daha`.
- **`symbols="ad"`:** o repodaki eşleşen semboller (en fazla 15; `cmd_symbol` biçimi + `oku: read <slug> <no>`); yoksa `bulunamadı: … '<slug>' reposunda sembol yok …`.
- **`hot=True`:** `index/repos/<slug>.json` `hot_files`; boşsa `sıcak dosyalar: yok (git geçmişi bulunamadı; …)`.
- **`file="yol"`:** `index/files.tsv` satırı (`repo/dosya/dil/loc/kind/converted/sha256`) + o dosyanın sembolleri (en fazla 25; `n. Lx-Ly · <tür> <ad> · <doc90>` + `oku: read <slug> <no>`); `yol` repo-göreli (`src/app.py`) veya slug önekli (`test-repo/src/app.py`) olabilir; tam eşleşme yoksa tekil alt-dizi eşleşmesi kullanılır; belirsizse/`yoksa` `hata: dosya adı belirsiz…` / `hata: dosya bulunamadı: '<yol>' (repo <slug>)`; dönüştürülmemiş dosyada `not: dosya dönüştürülmedi (kind=…) — sembol yok.`
- **Hatalar:** `hata: repo kaydı yok …` (hiç repo yok), `hata: repo bulunamadı: '<ad>' (kayıtlı repolar: …)`, `hata: repo adı belirsiz: '<ad>' — adaylar: …`, `hata: index/repo_map.md yok …`, `hata: index/files.tsv yok …`.

---

## 8. Komutlar (CLI)

```powershell
$env:PYTHONIOENCODING='utf-8'
$PY = "D:/kovan/.venv/Scripts/python.exe"

# .py dönüştürme (sources/raw/*.py -> cleaned/<slug>/)
& $PY scripts/kod_donustur.py <space> [--redo]

# Sembol indeksi (genelde isle() içinde otomatik)
& $PY scripts/sembol_indeksi.py <space>

# Repo dönüştürme
& $PY scripts/repo_donustur.py <space> --repo <klasör> [--ad <slug>] [--max-dosya-mb 5] [--max-dosya 5000]
& $PY scripts/repo_donustur.py <space>            # sources/repos/* klasörlerini işler

# Sorgu
& $PY scripts/space_kod.py <space> symbol "slugify" [--limit 10]
& $PY scripts/space_kod.py <space> repo "test-repo"
& $PY scripts/space_kod.py <space> repo "test-repo" --tree
& $PY scripts/space_kod.py <space> repo "test-repo" --hot
& $PY scripts/space_kod.py <space> repo "test-repo" --symbols "yardim"
& $PY scripts/space_kod.py <space> repo "test-repo" --file "src/app.py"
```

Test:
```powershell
& $PY -m unittest discover -s tests -p "test_kod.py" -v     # 24 test OK
& $PY -m unittest discover -s tests -p "test_repo.py" -v    # 10 test OK
& $PY -m unittest discover -s tests                         # tam takım (diğer ajanların testleri dahil)
```

---

## 9. Sınırlar ve bilinen davranışlar

- **Dil kapsamı:** Sembol çıkarma yalnız **Python** (`ast`, stdlib). JS/TS/Go/Rust/C/… dosyaları repoda **düz metin** sayfası olarak indekslenir (sembol çıkarılmaz); çok dilli sembol çıkarma **P1-1 tree-sitter** işidir (`sembol_cikar` arayüzü aynı kalacak şekilde genişletilebilir).
- **İç içe tanımlar:** İç içe fonksiyon/sınıf ayrı sembol değildir; üst gövdede kalır (plan §3.2). Bu yüzden iç içe tanımlar `symbols.tsv`'de aranmaz, üst sembolün bloğu içinde bulunur.
- **Sınıf gövdesi:** `class` bloğu metotların kaynağını da içerir; metotlar ayrıca kendi bloklarındadır (plan §3.2/§4.2 gereği bilinçli tekrar; chunk meta `symbol` alanı blok başına tek sembol eşler).
- **Üst düzey çalıştırılabilir kod:** Modül sayfası docstring + import + `ALL_CAPS` sabit özeti + sembolleri içerir; `if __name__ == "__main__":` gibi sembol olmayan üst düzey ifadelerin gövdesi ayrı blok olarak yazılmaz (repo haritasında `entry_points` olarak işaretlenir). Sınıf/def dışı çok satırlı sabitler özette 60 kar'a kısaltılır.
- **`meta.symbols` anlamı:** py'de **blok** sayısı (modül sayfası + parçalı bloklar dahil; en büyük `s.N`), repo'da **symbols.jsonl satır** sayısıdır. `symbols.jsonl` satır sayısı py'de sembol tanımı + parça sayısıdır (modül sayfası satırı yoktur).
- **Blok sınırı:** Her blok (marker'dan sonraki içerik) ≤ 2400 kar; bölme satır sınırından, satır sığmazsa karakterden. Docstring'i devasa bir sembolde ilk blokta docstring kısaltılır (`…`); docstring'in tamamı kod çitinin içinde (gövde) zaten yer alır. Kod çiti her blokta açılıp kapanır.
- **İşaret çakışması:** Gömülen kaynak/metin **birebir** korunur. Docstring/yorum içinde satır başında tek başına `<!-- s.N -->` geçen bir dosyada üst katman (chunk_book) satır-başı sabit regex kullanıyorsa (P0-2) sahte sınır görebilir; KOVAN kaynaklarında bu kalıp taranmamıştır, bilinçli olarak kaçış/bozma yapılmaz (kaynak doğruluğu öncelikli). Kod içinde ```` ``` ```` geçen docstring'ler markdown görüntüsünde çiti bozabilir; KOVAN ayrıştırması yalnız `<!-- s.N -->` işaretlerine bakar (etkilenmez).
- **Repo kopyası:** `sources/repos/<slug>/` kopyası `.git`, `DIR_ATLA`, gizli dosyalar hariç ham kopyadır; `.gitignore` ile atlanan önemsiz dosyalar (ör. `*.log`) kopyada kalabilir ama md'ye/indekse girmez. Büyük repolarda disk maliyeti vardır (`max_dosya_mb`/`max_dosya` listeyi sınırlar; kopya ayrıca ham repoyu yansıtır).
- **Git:** `.git` yalnız orijinal `repo_dir` üzerinden okunur (kopyada yok); `sources/repos` üzerinden tekrar işlenince `hot_files` önceki `repos/<slug>.json`'dan korunur. Git geçmişi katmanı (commit düğümleri, blame) bu turun kapsamı dışıdır (P2-1).
- **Secret:** Gizli **adlı** dosyalar hiç okunmaz (boyut/stat dışında). İçerikteki anahtarlar `gizlilik_tara.redakte` ile maskelenir; modül yoksa maskeleme yapılmaz (U4 modülü kurulunca otomatik devreye girer). `files.tsv`/CSV/log satırlarında gizli değer yoktur.
- **Küçük dosya:** `.py` dışındaki kod uzantıları (js/ts/…) düz metin sayfasıdır ve `loc`/`lang` istatistiğine katılır; `sembol` üretmez.
- **`metin_donustur` bağımsızlığı:** `slugify`/`_slug_ata` mantığı `kod_donustur` içinde bağımsız kopyadır (U1'in `metin_donustur.py` değişikliklerinden etkilenmez); çakışma kuralı: mevcut `cleaned/<slug>` başka türse ve raw PDF/diğer raw dosya slug'larıyla çakışıyorsa `-2, -3…`.

---

## 10. Entegrasyon notları (U5 — `kovan_grind` convert + `space_explore` dispatch)

> U5 hub dosyalarına (`kovan_grind.py`, `space_explore.py`, `space_pack.py`) bu ajan dokunmadı; aşağıdakiler bağlama için çağrı sözleşmeleridir.

1. **`kovan_grind.py` convert alt adımı (öneri sıra):**
   ```python
   import metin_donustur, kod_donustur, repo_donustur, sembol_indeksi
   # ... marker_runner ...
   r_metin = metin_donustur.isle(space, redo=redo, sessiz=True)
   r_kod   = kod_donustur.isle(space, redo=redo, sessiz=True)       # .py kaynakları; hata dosya başına izole
   r_repo  = repo_donustur.isle(space, sessiz=True)                 # sources/repos/* (repo_dir=None)
   # tek repo geldiyse: repo_donustur.isle(space, repo_dir=Path(klasor), slug=ad, max_dosya_mb=5, max_dosya=5000, sessiz=True)
   ```
   - `kod_donustur.isle` ve `repo_donustur.isle` sonunda `sembol_indeksi.yaz(space)`'ı kendisi çağırır (ek çağrı zararsız/idempotent).
   - `kod_donustur.isle` dönüşü: `{"islenen","atlanan","hatali","semboller"}`; `repo_donustur.isle` (repo_dir verilmeden): `{"durum":"ok","repolar":[<tek sonuç>...]}`; tek repo sonucu: `{"durum":"ok","slug","cleaned","files","atlanan","secret","loc","symbols","bloklar","redacted","git","kirpilan","uyarilar","sure_sn"}`.
   - Intake ön kontrolü için: `kod_donustur.kaynak_oku(path)` (NUL → `ValueError`, kodlama çözümü) + `ast.parse`; boş/yalnız-boşluk dosya reddedilmeli (intake politikası). `repo_donustur.isle` gizli dosyaları zaten atlar; intake'in `inbox/<klasör>` → `sources/repos/<slug>/` taşıması yeterlidir (sonra `repo_donustur.isle(space)`).
2. **`space_explore.py` dispatch (lazy import):**
   ```python
   import space_kod
   # symbol <ad> / def <ad>:
   metin = space_kod.cmd_symbol(space, ad, limit=limit)          # str; hata "hata: ..." ile başlar
   # repo <ad> [--tree] [--symbols AD] [--hot] [--file YOL]:
   metin = space_kod.cmd_repo(space, ad, tree=tree, symbols=sym_ad, hot=hot, file=file_yol)
   ```
   - `space_kod` çıktıyı **döndürür** (yazmaz); `space_explore` kendi `finish(metin, max_tokens)` bütçesine verebilir. Token verimli, `[~N token]` eklemez.
   - `read <kitap> <no>`: py ve repo md'leri de `<!-- s.N -->` kullandığı için mevcut `read` yolu (cleaned md'den blok okuma) `oku: read <kitap> <no>` ipuçlarıyla doğrudan çalışır; `symbols.tsv`'deki `no` = o bloktur (py'de `s.1` modül sayfasıdır; repo'da dosya girişi de bir bloktur).
   - `books`/`overview`/`manifest`: `_meta.json` `kind` alanı `"py"` / `"repo"`; `symbols` sayısı py'de blok sayısı, repo'da satır sayısıdır; repo dosya envanteri `index/files.tsv` (`path` = `<slug>/<göreli yol>`), repo haritası `index/repos/<slug>.json` + `index/repo_map.md`.
3. **`space_pack.py` / manifest v2:** `cleaned/<slug>/_meta.json` → `kind`, `symbols`, `lines`/`files`/`loc`/`langs`; katmanlar: `symbols` (`index/symbols.tsv`), `repo_map` (`index/repos/*.json` + `index/repo_map.md`), `files` (`index/files.tsv`). `space_pack` v2 kendi sözleşmesindedir (U5).
4. **`build_vector_index`:** py/repo md'lerinde her `s.N` bloğu ≤ 2400 kar ve tekil artan olduğundan `chunk_book` her bloğu ayrı chunk yapar; sembol eşlemesi `cleaned/<slug>/symbols.jsonl` içindeki `no` ↔ `p0/p1` üzerinden yapılabilir (parçalı sembolde `p0 != p1` → `symbol: null`, plan §3.3).
5. **Testler:** `tests/test_kod.py` (24 test: sembol çıkarma, md/meta/symbols, uzun sembol parçalama, kodlama/Unicode, SyntaxError/boş/ikili, `isle` uçtan uca + CSV + resume/redo, `sembol_indeksi`, `space_kod.cmd_symbol`, redaksiyon hook'u, taban 49 `.py` smoke) ve `tests/test_repo.py` (10 test: git'siz repo, filtreler/`.env` reddi, `files.tsv`/`repos/<slug>.json`/`repo_map.md`, `cmd_repo` tüm kolları, çoklu repo + `sources/repos`, slug çakışması, boyut/dosya limitleri, git'li repo `ls-files` + `hot_files`, bozuk `.git` yedeği).

---

## 11. Doğrulama ve smoke sonucu (2026-12-22)

| Kontrol | Sonuç |
|---|---|
| `python -m unittest discover -s tests -p "test_kod.py"` | **24 test OK** (~1–6 sn; GPU/ağ yok) |
| `python -m unittest discover -s tests -p "test_repo.py"` | **10 test OK** (~4–8 sn; `git` varsa git testleri koşar) |
| `python -m unittest discover -s tests -p "test_portability.py"` | 15 test OK (yeni scriptlerde gömülü yol yok, `py_compile` geçiyor) |
| **Runtime smoke (salt okunur, HEAD `a5f5e39`):** taban 49 `.py` (35 `scripts/*.py` + 14 `tests/*.py`) içeriği `git show HEAD:<yol>` ile okunup `sembol_cikar_metin` | **759 sembol, 0 hata** — 371 `def` + 8 `async def` (toplam 379 fonksiyon) + 60 `class` + 320 `method`. K5 ölçümüyle (759 = 379 + 60 + 320) **birebir aynı**; kabul ≥ 700 karşılandı. ~1,3 sn. Dosyaya yazılmadı. |
| **Runtime smoke (çalışma ağacı anlık):** aynı 49 yolun güncel içeriği (diğer ajanların eklediği yeni testler dahil) | 873 sembol, 0 hata. Çalışma ağacındaki tüm `scripts/*.py` (43 dosya; U1/U2/U4/U5'in yeni scriptleri dahil) → 659 sembol, 0 hata. |

> Not: `sembol_cikar` üst düzey `def`/`async def`/`class` + doğrudan metotları sayar; iç içe tanımlar sayılmaz. HEAD smoke betiği geçici dizinde (`final_smoke.py`) tutuldu; repoya/testlere dosya yazılmadı. `RuntimeSmokeTests` testi, diğer ajanların değişikliklerinden bağımsız kalsın diye aynı 49 taban dosyayı **çalışma ağacından** okur ve `toplam ≥ 700`, `0 hata` koşulunu doğrular (anlık 873).

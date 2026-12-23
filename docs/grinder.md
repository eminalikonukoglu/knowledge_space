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
| 1 | `intake` | Öğütücünün kendisi (süreç içi): inbox üst düzey dosyaları + repo klasörleri + `.zip` → on kontroller + sha256 dedupe; **bilinmeyen uzantılar dahil her dosya kabul** (7. tur) | inbox yoksa/boşsa "boş" |
| 2 | `verify` | `python scripts/korpus_zemin.py` (açılabilirlik → `rejected/drm/`) | — |
| 3 | `convert` | `marker_runner.py` (PDF→MD) → `metin_donustur.py <space>` (txt/md/docx/ofis **+ .xls/.ods + genel metin + görsel açıklama + ikili katalog + arşivden raw'a kopyalanan belgeler**→MD) → `kod_donustur.py <space>` (`.py`→MD; script yoksa atlanır) → `repo_donustur.py <space>` (`sources/repos/*`→MD; zip/tar'dan çıkanlar dahil; script yoksa atlanır) → `medya_donustur.py <space>` (ses/video→`kind:"media"`; script yoksa atlanır); biri hata verse diğerleri koşar | — |
| 4 | `vector` | `python scripts/build_vector_index.py` (kitap-başına resume, tam metin meta v2 + tazelik damgası) | `--skip-vector`; vector hata verirse `graph` atlanır |
| 5 | `graph` | `python scripts/batch_extract.py --batch-size 5 --workers <workers>` (LLM grafı yalnız `kind=="book"` chunk'larına) | `--skip-graph`; vector denenip başarısız olduysa `atlandi: vector basarisiz` |
| 6 | `norm` | `python scripts/graf_norm.py` → `python scripts/kanit_sayfa.py <space>` (varsa; edge_pages.tsv) | her zaman koşar |
| 7 | `cards` | `python scripts/build_fact_cards.py` → `python scripts/kart_sayfa.py <space>` (varsa; TAM üretim ~11 dk) | `--skip-cards`; kapı: yeni eser **veya** cleaned md sha1 değişti **veya** `cards.npy` yok |
| 8 | `pack` | `python scripts/space_pack.py <space>` (manifest v2) | script yoksa sessizce atlanır (`space_pack.py yok, atlandi`) |
| 9 | `status` | `grind_status.json` atomik yazımı (tmp + `os.replace`) | — |

Her aşama kendi sürecinde koşar; alt sürecin stdout+stderr'i **satır satır** `grind.log`'a
`    | <satır>` biçiminde yazılır. Aşama kayıtları `grind_status.json`'daki `stages` sözlüğüne
`{ok, started, duration_s, rc, note}` olarak işlenir. `--skip-*` ile atlanan aşamalar
`ok=true, rc=null, note="atlandi (--skip-vector)"` olarak görünür.

### 3.1 Intake kuralları (8. tur + C2 — arşivler + arşiv/repo içi belge yönlendirme)

Desteklenen kapsam (`SUPPORTED_EXTS = (".pdf", ".py", ".zip", ".tar", ".tgz", ".tar.bz2", ".tbz2", ".tbz", ".tar.xz", ".txz", ".gz", ".bz2", ".xz", ".7z", ".rar") + metin_donustur.DESTEKLENEN`,
`OFIS_EXTS = ofis_donustur.DESTEKLENEN`, `GORSEL_EXTS = metin_donustur.GORSEL_UZANTILARI`; modül yoksa yedek liste):
- **temel:** `.txt .md .docx`
- **ofis/format:** `.xlsx .xlsm .xls .ods .pptx .csv .tsv .html .htm .epub .ipynb`
- **genel metin (~75):** `.json .jsonl .ndjson .yaml .yml .toml .ini .cfg .conf .log .xml .sql .graphql .proto .js .ts .c .cpp .java .go .rs .sh .ps1 .tex .rst .rtf .svg .srt .vtt …` + uzantısız adlar (`Makefile`, `.gitignore`, `README`…)
- **görsel (10):** `.png .jpg .jpeg .gif .bmp .webp .tiff .tif .heic .avif`
- **ayrı hatlar:** `.pdf` (marker_runner), `.py` (kod_donustur), `.zip` (repo_donustur.zip_coz), `.tar/.tar.gz/.tgz/.tar.bz2/.tbz2/.tbz/.tar.xz/.txz` (tarfile; gz/bz2/xz), `.gz/.bz2/.xz` tek dosya (stdlib gzip/bz2/lzma), `.7z/.rar` (7z.exe), repo klasörleri + `medya_donustur.py` (ses/video→`kind:"media"`)
- **bilinmeyen her uzantı** (`.bin .exe .iso .dat .parquet .doc .part …`): yine de **kabul** → `sources/raw` → `metin_donustur.isle` ikili katalog sayfası (kind `"binary"`; içerik çalıştırılmaz/çıkarılmaz).
  `.7z/.rar` artık **desteklenen arşivdir** (7z.exe varsa açılır); 7z.exe yoksa yukarıdaki gibi `sources/raw` → ikili katalog + `UYARI: 7z yok, arşiv katalog olarak alındı` loglanır.

Yalnız **üst düzey dosyalar** taranır (alt klasörlere girilmez; `_kopyalar` gibi `_` ile başlayan
klasörler kendi kendini taramaz). **Adı `_` ile başlamayan üst düzey klasörler repo adayıdır**
(`inbox/<klasör>` → `sources/repos/<slug>/`; slug `kod_donustur.slugify` kuralıyla, `sources/repos`
veya `cleaned` altında çakışma varsa `-2`, `-3`…). Dosya adına göre sıralı işlenir; ön kontrol sırası:
gizli ad → 0 byte → tür kontrolü → arşiv (`.zip/.tar/.tar.gz/.tgz/.gz/.7z/.rar`) → sha256 dedupe.
`_desteklenmeyen` klasörü artık kullanılmaz (eski klasöre dokunulmaz; `note` geriye uyum için
`desteklenmeyen=0` alanını taşımaya devam eder).

| Girdi | Sonuç |
|---|---|
| Gizli adlı dosya (`.env`, `.env.*`, `id_rsa`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.kdbx`, `credentials*.json`, `service_account*.json`) | İçerik **okunmadan** `sources/raw/rejected/gizli/<ad>`'a taşınır; log `intake: RED gizli: <ad> (<neden>)`; `red` sayacına eklenir (`gizlilik_tara.dosya_adi_reddi`). |
| Herhangi bir dosya, 0 byte | `sources/raw/rejected/on_kontrol/<ad>` + log ("RED bos dosya (0 byte)"). |
| `.pdf` ama ilk 1024 byte içinde `%PDF-` yok | `on_kontrol/<ad>` + log ("RED PDF imzasi yok"). |
| `.docx` (metin_donustur.intake_dogrula) | Bozuk zip/XML, `word/document.xml` eksik, şifreli OLE, makro, zip-bomb → `on_kontrol/` + log ("RED DOCX gecersiz (...)"). |
| `.txt` / `.md` / genel metin / uzantısız metin adları / görsel (metin_donustur.intake_dogrula) | Metin: NUL/ikili, boş/boşluk-only, çözülemeyen kodlama, boş `.rtf` → `on_kontrol/` + neden. Görseller her zaman kabul edilir; bozuk görsel/API hatası dönüşümde "Açıklama alınamadı" sayfası + `hatali` sayacıyla raporlanır. |
| Ofis/format (`.xlsx .xlsm .xls .ods .pptx .csv .tsv .html .htm .epub .ipynb`) | Önce `ofis_donustur.intake_dogrula` (tür imzası/bozuk/şifreli OLE/makro/zip-bomb; `.xls` calamine ile, `.ods` PK+`content.xml`+calamine). Red → `on_kontrol/` + "RED ofis gecersiz (…)". **`.xls` hariç** yeni ofis uzantılarında ayrıca `gizlilik_tara.dosya_denetle`: `karar=="red"` → `on_kontrol/` + neden; `uyarilar` (`harici-formül:…`, `html-script`) → log `intake: UYARI …`, dosya kabul. **`.xls` eski OLE başlığı taşır; `dosya_denetle` onun için ÇAĞRILMAZ** (denetim `intake_dogrula`'da). |
| `.py` | `kod_donustur.kaynak_oku` (NUL/çözülemeyen kodlama → red) + `ast.parse` (SyntaxError → `on_kontrol/`, log "gecersiz Python (SyntaxError: satir N)"); boş/boşluk-only → red. |
| **`.zip`** | `repo_donustur.zip_coz(src, sources/repos/<slug>)` ile güvenli açılır (slug `kod_donustur.slugify(_arsiv_govde(ad))`; çakışmada `-2`, `-3`…). Başarı: çıkarılan ağaçta **iç içe arşivler** (`.zip/.tar/.tar.gz/.tgz/.tar.bz2/.tbz2/.tbz/.tar.xz/.txz/.gz/.bz2/.xz/.7z/.rar`; en fazla `IC_ARSIV_DERINLIK=3` seviye = kök + 2 alt; 4. seviye açılmaz) kendi yanındaki `<govde>/` klasörüne açılır (çakışmada `-2`; `.gz/.bz2/.xz` tek dosya `<govde>` olarak aynı klasöre); hata `UYARI` loglanır, koşu ölmez; ardından **belge yönlendirme** (aşağıda). `n["repo"] += 1`, log `intake: zip alindi: <ad> -> sources/repos/<slug>/ (N dosya, M bayt, kok_kirpildi=…; arsiv: sources/repos/<slug>.zip)`; zip `sources/raw`'a düşmez, `sources/repos/<slug>.zip` olarak arşivlenir (repo_donustur yalnız klasörleri işler). Bozuk/büyük/bomb/şifreli/sınır aşımı (`ValueError`) veya zip destegi yoksa → `on_kontrol/<ad>` + neden + yarım kalan hedef klasör silinir. |
| **`.tar` / `.tar.gz` / `.tgz` / `.tar.bz2` / `.tbz2` / `.tbz` / `.tar.xz` / `.txz`** | `_tar_coz(src, sources/repos/<slug>)` (stdlib `tarfile`, `mode="r:*"` → gz/bz2/xz otomatik; zip ile aynı limitler: ≤5.000 üye, açılmış ≤200 MB; `..`/mutlak/sürücü yollu, symlink/hardlink/aygıt/fifo üyeleri ve `__MACOSX`/`.DS_Store`/`Thumbs.db` atlanır; tek kök kırpılır; üzerine yazmaz). Başarı: iç içe arşiv + belge yönlendirme (zip ile aynı), arşiv orijinal uzantısıyla `sources/repos/<slug>.tar.bz2` (veya `.tar`/`.tar.gz`/`.tgz`/`.tbz2`/`.tbz`/`.tar.xz`/`.txz`) olarak saklanır, `n["repo"] += 1`, log `intake: tar alindi: <ad> -> sources/repos/<slug>/ (N dosya, M bayt, kok_kirpildi=…; arsiv: …)`. Bozuk/limit aşımı → `on_kontrol/<ad>` + log "RED gecersiz tar (…)" + yarım klasör silinir. |
| **`.gz` / `.bz2` / `.xz`** (`.tar.*`/`.tgz`/`.tbz*`/`.txz` değil, tek dosya) | `_tek_ac(src, sources/raw, tur)` (`gzip.open`/`bz2.open`/`lzma.open` ile parça parça) → `sources/raw/<govde>` (uzantı atılmış ad; ör. `veri.xml.bz2` → `veri.xml`, `notlar.txt.xz` → `notlar.txt`; çakışmada `unique_dest` `_2`); açılmış >200 MB → red (`arşiv çok büyük: …`); bozuk/şifreli veri → `on_kontrol/<ad>` + log "RED gecersiz gz|bz2|xz (…)"; geçici dosya (`raw/.<ad>.tmp_<tur>_<pid>`) hata halinde silinir. Orijinal `sources/raw/_arsivler/<ad>` altında saklanır; `n["alinan"] += 1`, log `intake: gz|bz2|xz alindi: <ad> -> sources/raw/<hedef> (N bayt; arsiv: …)`. Çıkan dosya metin/ofis/görsel/PDF ise normal hatlarla işlenir. |
| **`.7z` / `.rar`** | `_7z_coz(src, sources/repos/<slug>)`: 7z.exe yolu `KOVAN_7Z_EXE` env → PATH (`7z`/`7za`) → `C:\Program Files\7-Zip\7z.exe` (yoksa `C:\Program Files (x86)\…`). Önce `7z l -slt -ba -sccUTF-8`: üye > 5.000 veya açılmış toplam > 200 MB → `ValueError("arşiv çok büyük: …")`; `..`/mutlak/sürücü yollu, symlink/hardlink (`Symbolic Link`/`Hard Link`), `__MACOSX`/`.DS_Store`/`Thumbs.db` atlanır. Çıkarma: `7z x -y -bd -bso0 -bsp0 -sccUTF-8 -o<tmp>` (`tmp = hedef.parent/<slug>.tmp7z_<pid>`, `CREATE_NO_WINDOW`, stdin kapalı, timeout 300 sn); rc≠0 → `ValueError("7z çıkarma başarısız: rc=…")` (şifreli/bozuk dahil). Çıkan ağaçta symlink'ler silinir, `tmp` dışına çıkan yol reddedilir, tek kök kırpılır, `shutil.move` ile atomik taşınır (çakışmada `-2`); `tmp` her durumda temizlenir. Başarı: iç içe arşiv + belge yönlendirme, arşiv `sources/repos/<slug>.7z|.rar` olarak saklanır, `n["repo"] += 1`, log `intake: 7z alindi: …` / `intake: rar alindi: …`. Bozuk/şifreli → `on_kontrol/<ad>` + log "RED gecersiz 7z/rar (…)". **7z.exe yoksa red edilmez:** `sources/raw`'a girer (metin_donustur ikili katalog) + log `intake: UYARI: 7z yok, arşiv katalog olarak alındı: <ad>`. |
| **Arşiv/repo içi belge yönlendirme** (`.zip`, `.tar*`, `.7z`, `.rar`, `inbox/<klasör>`) | Çıkarılan/taşınan ağaçtaki (iç içe arşivlerden çıkanlar dahil) uzantısı `OFIS_EXTS` ∪ `{.pdf}` ∪ `GORSEL_EXTS` olan dosyalar `sources/raw/<slug>__<düz-ad>.<uzantı>` olarak **kopyalanır** (orijinal repo klasöründe kalır; `repo_donustur` onlara `atlandi` der). `<düz-ad>`: göreli yol `/`→`__`, boşluk→`-`, güvenli olmayan karakter→`-`, gövde ≤90 kar (ör. `src/docs/rapor final.xlsx` → `<slug>__src__docs__rapor-final.xlsx`); çakışmada `unique_dest` (`_2`). Log `intake: zip içi belge → raw: <slug>/<göreli-yol> -> sources/raw/<ad>`. Bunlar raw'a giren belgelerdir: `alinan` sayılmaz, ayrı `n["ic_belge"]` sayacı artar; `note`'a yalnız >0 ise ` ic_belge=N` eklenir. Convert aşamasında metin_donustur/ofis_donustur/marker_runner/gorsel_donustur tarafından normal işlenir (yeni stage gerekmez). |
| Repo klasörü (`inbox/<klasör>`, `_` ile başlamaz) | `sources/repos/<slug>/`'e `shutil.move`; log "repo alindi: <ad> -> sources/repos/<slug>/"; `n["repo"] += 1`. Ardından zip/tar/7z ile aynı **iç içe arşiv + belge yönlendirme** uygulanır (`ic_belge` sayılır). İçindeki `.env`/gizli dosyalar `repo_donustur` tarafından atlanır; belge kopyaları `sources/raw`'a gider, orijinaller repo klasöründe kalır. |
| Bilinmeyen uzantı (`.bin .exe .iso .dat .xyz .part .crdownload …`) | `_desteklenmeyen`'e **gönderilmez**: sha256 dedupe sonrası `sources/raw/`'a kabul edilir; log `intake: alindi (bilinmeyen uzanti, ikili katalog adayi): <ad>`. Dönüşümde `metin_donustur.isle` ikili katalog sayfası yazar (kind `"binary"`; içerik çalıştırılmaz; ad/uzantı/boyut/sha256 + varsa görsel boyutu). |

Notlar:
- Mevcut `sources/raw/` hash haritası yalnız inbox'ta işlenecek dosya varken (tembel) kurulur;
  boş inbox turlarında GB'larca dosya yeniden hash'lenmez.
- Bozuk/DRM'li ama `%PDF-` başlığı taşıyan PDF'ler `verify` aşamasında (`korpus_zemin.py`) `rejected/drm/`'e gider;
  `korpus_zemin.py` ve `marker_runner.py` yalnız `*.pdf` glob'lar — non-PDF kaynaklara dokunmaz.
- Hedef klasörlerde ad çakışması `_2`, `_3` ... ekiyle çözülür.
- 0 byte, boşluk-only metin, imzasız PDF, geçersiz DOCX, makrolu OLE/OOXML veya bozuk zip hiçbir zaman `sources/raw/` köküne yazılmaz.
- **`.zip` sınırları (`zip_coz`):** en fazla 5.000 üye / 200 MB açılmış boyut; sıkıştırma oranı > 100× (açılmış > 10 MB) zip-bomb reddi; şifreli üye reddi; `..`/mutlak yol/sürücü içeren üyeler atlanır; `__MACOSX/`, `.DS_Store`, `Thumbs.db` atlanır; tek kök klasör (ör. `proje-main/…`) kırpılır; var olan dosyanın üzerine yazılmaz (`ad-2`…). Zip içindeki `.env`/gizli dosyalar diskte (`sources/repos/<slug>/`) kalabilir ama `repo_donustur` onları okumaz — `cleaned/`, `index/`, graf ve kartlara girmez.
- **İç içe arşiv derinliği (C2/M12):** arşiv/repo ağacında **en fazla 3 seviye** (kök + 2 alt; `IC_ARSIV_DERINLIK=3`) taranır: `.zip`, `.tar`, `.tar.gz`, `.tgz`, `.tar.bz2`, `.tbz2`, `.tbz`, `.tar.xz`, `.txz`, `.gz`, `.bz2`, `.xz`, `.7z`, `.rar` türlerinin tümü açılır; 4. seviyedeki arşiv açılmaz (sınır). Her arşiv kendi yanındaki `<govde>/` klasörüne açılır (çakışmada `-2`, `-3`…); `.gz/.bz2/.xz` tek dosya `<govde>` olarak aynı klasöre çıkar (ör. `veri.xml.gz` → `veri.xml`, `veri.xml.bz2` → `veri.xml`); aynı arşiv iki kez açılmaz. Log: `intake: iç içe zip|tar|gz|bz2|xz|7z|rar açıldı: …`; hata `intake: UYARI iç içe … açılamadı: …` (koşu ölmez). Belge→raw yönlendirme tüm ağaç için **bir kez, sonda** çalışır.
- **`.tar*` sınırları:** zip ile aynı (5.000 üye / 200 MB açılmış / tek kök kırpma / yol güvenliği); symlink-hardlink-aygıt-fifo üyeleri atlanır (link hedefleri asla çıkarılmaz). `.tar.gz/.tgz/.tar.bz2/.tbz2/.tbz/.tar.xz/.txz` `tarfile` `mode="r:*"` (gz/bz2/xz stdlib) ile açılır; `.tar.zst` desteklenmez (bilinmeyen uzantı → `sources/raw` → ikili katalog) — bilinçli sınır.
- **`.gz`/`.bz2`/`.xz` sınırları:** yalnız tek dosyalık sıkıştırma (stdlib `gzip`/`bz2`/`lzma`); açılmış > 200 MB red; orijinal `sources/raw/_arsivler/<ad>` altında saklanır (`metin_donustur` raw kökünü tarar, alt klasöre girmez). `.tar.gz`/`.tgz`/`.tar.bz2`/`.tbz2`/`.tbz`/`.tar.xz`/`.txz` bu dala girmez (tar dalı). İç içe `.gz/.bz2/.xz` (ör. zip → tar.gz → `tablo.xlsx.gz` veya zip → `veri.xml.bz2`) kendi klasörüne `tablo.xlsx`/`veri.xml` olarak açılır; belge/görselse raw'a kopyalanır.
- **`.7z` / `.rar` (C2):** 7z.exe ile açılır (`.rar` çıkarma 7-Zip'in RAR desteğiyle; RAR oluşturma gerekmez). 7z yolu: `KOVAN_7Z_EXE` env → PATH (`7z`/`7za`) → `C:\Program Files\7-Zip\7z.exe` / `Program Files (x86)`. Limitler zip/tar ile aynı (5.000 üye / 200 MB); liste (`l -slt -ba`) + çıkarma (`x -y -bd -bso0 -bsp0`) iki adımlı, geçici `.tmp7z_<pid>` klasörüne çıkarılıp doğrulanır ve atomik taşınır; symlink/hardlink/unsafe yollar atlanır, `tmp` dışına kaçış reddedilir; şifreli/bozuk arşiv `on_kontrol`e gider. **7z.exe yoksa** `.7z/.rar` reddedilmez: `sources/raw`'a konur → `metin_donustur` ikili katalog yazar (kind `"binary"`) + log `intake: UYARI: 7z yok, arşiv katalog olarak alındı: …`. Arşiv orijinali `sources/repos/<slug>.7z|.rar` olarak saklanır; `n["repo"] += 1`.
- **Büyük dosya sınırı yoktur** (disk sınırı; arşivlerde 200 MB açılmış sınırı hariç); bilinmeyen ikili dosyalar yalnız `sources/raw`'a taşınır, asla çalıştırılmaz. Arşivden raw'a kopyalanan belgeler orijinal repo klasöründe de kalır (çift kopya disk maliyeti).

### 3.2 Çoklu format dönüştürme (`scripts/metin_donustur.py`)

> 8. tur ekleri: `convert` ayrıca `medya_donustur.py <space>` adımını (varsa; ses/video → `kind:"media"`)
> koşar. Arşiv/repo içindeki ofis/PDF/görseller `sources/raw/<slug>__<düz-ad>` kopyaları üzerinden
> `metin_donustur` (ofis/görsel/ikili katalog), `marker_runner` (PDF) ve `gorsel_donustur` ile işlenir.

`convert` aşaması `marker_runner.py`'dan **sonra** `python scripts/metin_donustur.py <space>` çağırır
(alt süreç, `KOVAN_SPACE` + `PYTHONIOENCODING=utf-8` ortamıyla). Script stdlib + `kovan_paths` kullanır;
GPU/torch yoktur. `.pdf` ve `.py`'yi atlar (`BASKA_HAT_UZANTILARI`); `.txt/.md/.docx`, ofis
(`.xlsx .xlsm .xls .ods .pptx .csv .tsv .html .htm .epub .ipynb`), genel metin ve görselleri işler,
tanınmayan/ikili dosyalar için ikili katalog sayfası yazar (`kind="binary"`). Görsellerde
`gorsel_donustur.aciklama_uret` model API'siyle ayrıntılı açıklama üretir (`kind="image"`; API/bozuk
görsel hatasında md "## Açıklama alınamadı" sayfasıyla yazılır, `hatali` sayılır, `--redo` ile yeniden
denenir). Kaynak yoksa hızlı no-op yapar.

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
- `convert` aşaması dört alt adımı da sırayla dener (`marker_runner`, `metin_donustur.py <space>`,
  `kod_donustur.py <space>`, `repo_donustur.py <space>`); biri hata verse bile diğerleri koşar.
  `kod_donustur.py`/`repo_donustur.py` scripti yoksa atlanır (hata sayılmaz). Sonuç tek `convert` kaydında
  birleşir: hepsi başarılıysa `note="tamam"`, değilse `note="pdf: ... | metin: ... | kod: ... | repo: ..."`
  ve `rc` başarısız ilk alt adımın rc'si. `metin_donustur.py` artık ofis uzantılarını da işler
  (`ofis_donustur`), `.py` `kod_donustur.py`'de, repo klasörleri `repo_donustur.py`'de dönüşür.
- `norm` aşaması: `graf_norm.py` başarılıysa ve `kanit_sayfa.py` varsa `python kanit_sayfa.py <space>`
  koşar; ikisi de başarılıysa `note="tamam"`, `kanit_sayfa` hata verirse `note="norm: … | kanit: …"`.
- **LLM graf tür kısıtı:** `batch_extract.py` LLM graf çıkarımını yalnız `kind=="book"` chunk'larına uygular;
  ofis/kod/repo chunk'ları vektör ve arama katmanında kalır, graf/kart üretmez.

### 3.3 Kart (cards) kapısı

`build_fact_cards.py` tüm kartları ve `cards.npy`'yi baştan ürettiği için (~11 dk) her turda koşmaz.
Başarı: `build_fact_cards.py` ardından `kart_sayfa.py <space>` (varsa) koşar; `state["cards"]` artık
`{"books": [...], "hashes": {slug: sha1(cleaned md)}, "built_at": ISO}` olarak yazılır.

1. `index/fact_cards/cards.npy` yok (veya 0 byte) ya da `cards.jsonl` yok → **koşar** (`cards.npy yok`).
2. `grind_state.json` içinde kart temeli (`cards.books`) yok ama `cards.npy` var → **koşmaz**;
   cleaned md'ler `cards.npy`'den yeniyse (mtime > +1 sn) bayat sayıp koşar, değilse mevcut kartlar
   korunur ve o anki kitap listesi + md sha1'leri temel alınır (`temel alindi: N kitap`).
3. Temel var: yeni eser varsa → **koşar** (`yeni kitap: ...`). Yeni eser yoksa ve `hashes` alanı varsa
   cleaned md sha1'i değişen eser varsa → **koşar** (`md degisti: ...`; yeniden dönüştürülen kitap).
   `hashes` yoksa (eski state) mevcut davranış: yeni eser yoksa **koşmaz** (`gerek yok`).
4. Başarılı üretimden sonra temel + hashes güncellenir. Üretim veya `kart_sayfa` başarısızsa temel korunur.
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

- **Çoklu format kapsamı (8. tur + C2 + M12 — "her şey tüm her şeyiyle"):** `.pdf`, `.py`, `.zip`, `.tar`,
  `.tar.gz`, `.tgz`, `.tar.bz2`, `.tbz2`, `.tbz`, `.tar.xz`, `.txz`, `.gz`, `.bz2`, `.xz`, `.7z`, `.rar`
  + `metin_donustur.DESTEKLENEN` (temel `.txt/.md/.docx` + ofis
  `.xlsx/.xlsm/.xls/.ods/.pptx/.csv/.tsv/.html/.htm/.epub/.ipynb` + ~75 genel metin/kod/config/biçim
  uzantısı + uzantısız adlar + 10 görsel uzantısı) + `inbox/<klasör>` repo adayı + `medya_donustur.py`
  (ses/video, varsa) desteklenir. **Tanınmayan her uzantı** (`.bin .exe .iso .dat .xyz …`)
  de kabul edilir → `sources/raw` → ikili katalog sayfası (kind `"binary"`, içerik çalıştırılmaz).
  Arşiv/repo içindeki ofis/PDF/görsel belgeler `sources/raw/<slug>__<düz-ad>` kopyalarıyla normal
  hatlara yönlendirilir; iç içe arşivler (zip/tar/tar.gz/tgz/tar.bz2/tbz2/tbz/tar.xz/txz/gz/bz2/xz/7z/rar;
  ≤3 seviye) açılır. `.7z/.rar` 7z.exe varsa açılır, yoksa katalog olarak alınır; `.rar` çıkarma
  7-Zip'in RAR desteğine bağlıdır (bozuk/şifreli arşiv red). Bilinçli kalan sınırlar: `.tar.zst` yok
  (bilinmeyen → ikili katalog), 4. seviye iç içe arşiv açılmaz. `inbox/_desteklenmeyen/` kaldırıldı
  (eski klasöre dokunulmaz; `note`'daki
  `desteklenmeyen=0` yalnız geriye uyum alanıdır). `.py` dışındaki kod dilleri repoda düz metin
  sayfasıdır; sembol çıkarma yalnız Python `ast` iledir.
- **`.xls` OLE istisnası:** `.xls` eski OLE başlığı (`D0 CF 11 E0`) taşıdığından `gizlilik_tara.dosya_denetle`
  ona uygulanmaz (normaldir); doğrulama `ofis_donustur.intake_dogrula` içinde calamine ile yapılır.
  `dosya_denetle` yalnız `.xlsx/.xlsm/.pptx/.csv/.tsv/.html/.htm/.epub/.ipynb/.ods` için çağrılır.
- **`.zip` davranışı:** intake `repo_donustur.zip_coz` ile `sources/repos/<slug>/`'e açar (tek kök kırpılır,
  sınırlar/yol güvenliği `zip_coz`'da); arşiv `sources/repos/<slug>.zip` olarak kalır, `sources/raw`'a
  girmez. Zip içi `.env`/ikili/ofis/PDF içerikleri `repo_donustur` tarafından atlanır (kod sembolleri +
  metin dosyaları işlenir); bozuk/bomb/şifreli zip `rejected/on_kontrol/`e gider ve yarım klasör silinir.
- **DOCX/format sınırları:** `metin_donustur` docx için `mammoth`/`python-docx` varsa zengin metin,
  yoksa `word/document.xml`; ofis biçimleri `ofis_donustur` (A yolu stdlib, B yolu openpyxl/python-pptx/
  calamine). Görseller `gorsel_donustur.aciklama_uret` ile model API'sinden ayrıntılı açıklama alır
  (kind `"image"`; hata → "Açıklama alınamadı" sayfası). Sayfa/blok işaretleri tekil artan
  `<!-- s.N -->`'dir (xlsx sayfa/parça, pptx slayt, py/repo sembol); `space_pack` türü
  `cleaned/<slug>/_meta.json`'dan okur (kind: book/text/docx/xlsx/pptx/csv/html/epub/ipynb/py/repo/image/binary).
- **`space_pack.py` v2:** `has_raw` `sources/raw/<slug>.*` veya `sources/repos/<slug>/` varlığına bakar;
  `has_raw_pdf` yalnız `sources/raw/<slug>.pdf` (normalize ad eşleşmesi dahil). Yalnız `.txt/.md/.docx`
  kaynağı olan kitaplarda `has_raw_pdf=false`, `has_raw=true` görünür.
- **Kart/graf dışlaması:** LLM grafı ve fact-card yalnız `kind=="book"` eserlerden üretilir; ofis/kod/repo
  dönüşümlerinden sonra kart kapısı yeni eser/md sha1 değişimiyle tetiklenir ama bu eserler graf/kart
  katmanına girmez (mevcut kartlar korunur).
- **Intake gizli adlar:** `.env` benzeri dosyalar `sources/raw/rejected/gizli/`'ye taşınır; repo klasörü
  içindeki `.env`/gizli dosyalar `repo_donustur` kopyasında atlanır (kaynak `sources/repos`'ta zaten
  yerindeyse dosya diskte kalabilir, indeks/cleaned'a girmez).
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
- `intake` inbox'ta bekleyen yarım indirme (`.part`, `.crdownload`) gibi geçici dosyaları da artık
  reddetmez/kaldırmaz; desteklenen gibi `sources/raw`'a alınır (metin_donustur ikili katalog yazar; `.part`
  gibi yarım dosyalar için ayrı bir "tamamlanmamış" filtresi yoktur — dosyaları inbox'a yalnız kopyalama
  tamamlandıktan sonra bırakın).
- `metin_donustur.py` kaynak dosyaları `sources/raw`'dan **silmez/taşımaz** (salt okur); hedef
  `cleaned/<slug>/<slug>.md`'yi üretir. PDF dönüşümüyle aynı `cleaned/` ağacını paylaşır.
- Inbox'ta alt klasörler taranmaz; `_kopyalar` öğütücünün kendi arşividir. `_desteklenmeyen` klasörü
  7. turdan itibaren kullanılmaz (bilinmeyen uzantılar kabul edilir); eski space'lerde kalıntı olarak
  bulunabilir, intake ona dokunmaz.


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

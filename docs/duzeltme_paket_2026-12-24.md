# Taşınabilir Paket Düzeltmeleri — Q1 (2026-12-24)

Bağımsız denetçinin taşınabilir paketlerde ve açık repoda bulduğu 4 sorunun düzeltmesi.
Dal: `duzeltme-paket` (taban `604ea59`); tüm çalışma `knowledge_space/wt/duz1` worktree'sinde yapıldı.
`D:\kovan\spaces` (veri) ve `D:\kovan\tasinabilir` (eski paketler) **değiştirilmedi**;
`scripts/space_pack.py`, `scripts/ask_kovan.py`, `scripts/hybrid_ask.py`,
`.github/workflows/ci.yml` (Q2) ve Ajan 5'in güncellediği `README.md` / `docs/gece_raporu.md` /
`docs/olcum.md` / `docs/plan_5_ajan_sonuc.md` / `docs/isletim_rehberi.md` / `docs/kimlik.md` /
`docs/sinav_seti.md` / `docs/esik_kalibrasyon.md` dosyalarına dokunulmadı.

## Özet

| # | Denetim bulgusu | Düzeltme | Ana dosyalar | Test / kanıt |
|---|---|---|---|---|
| 1 | Açık repoda ve üç pakette `test123` şifresi; paketlerde `runtime/paket_kurulum.log` + `runtime/scripts/__pycache__` | `kovan_llm.py` docstring'inden sabit parola kaldırıldı; paketleyici `__pycache__`/`*.pyc` kopyalamıyor, üretim sonunda siliyor, `BASLAT.bat` + `python_dogrula` + `uv pip` `PYTHONDONTWRITEBYTECODE=1`; uv log'u paket dışına `<hedef>.kurulum.log`; `--dogrula` + üretim sonu şifre/yerel iz taraması (metin + `test123` bayt dizisi); metaveri kopyalarında yerel yollar nötrleştiriliyor | `scripts/kovan_llm.py`, `scripts/tasinabilir_paket.py`, `templates/tasinabilir/BASLAT.bat`, `templates/tasinabilir/BENIOKU.txt`, `tests/test_tasinabilir_paket.py` | 45 OK; gerçek `aero-control` `acik` geçici hedefe üretim + `--dogrula`: **TAMAM (23 kontrol)** |
| 2 | `torch/lib/*.dll` için Visual C++ 2015-2022 x64 runtime DLL'leri yok; BENIOKU'da not yok | System32'den 9 DLL (varsa) `python/` içine kopyalanıyor; `manifest.msvc_runtime`; `--dogrula` `msvc_runtime_dll` kontrolü; BENIOKU + docs notu; `tasinabilir_ara` `ImportError/OSError` → VC++ adresli `RuntimeError`, `main`/REPL traceback'siz uyarı + kelime araması devam | `scripts/tasinabilir_paket.py`, `scripts/tasinabilir_ara.py`, `templates/tasinabilir/BENIOKU.txt` | Windows test: 3 zorunlu DLL `python/` altında boyut>0, manifest listesi, DLL silinince doğrulama hatası; VC++ hata testleri (3 senaryo) |
| 3 | "uçak kararlılığı nedir?" gibi sorularda tüm anlamsal skorlar 0.00 iken uyarı yok | `zayif_esik()` (`esik_kalibrasyon.json` → `onerilen_esik`, geçersizse `ZAYIF_ESIK_VARSAYILAN = 0.33`); en iyi skor < eşik veya sonuç yoksa görünür `UYARI`; eşik altı satırlara `(zayıf)`; `--tek` ve REPL aynı; LLM yolu zayıf semantikte de çalışıyor | `scripts/tasinabilir_ara.py` | zayıf 0.0 → `UYARI` + `(zayıf)`; güçlü 0.9 → uyarı yok; JSON eşiği 0.77 → 0.50 zayıf / 0.90 değil; boş sonuç uyarısı; `--tek` + REPL + LLM testleri |
| 4 | "otorotasyon nedir?" kelime aramasında ilk sıra ilgisiz; `TR_EN_KISA`'da `otorotasyon` yok | `TR_EN_KISA` **253 terim** (227 tek + 26 ifade); Türkçe morfoloji (tam eşleşme, ≥4 harfli kökte önek [fazlalık ≤4], k→g / p→b / t→d / ç→c yumuşaması, en uzun anahtar); çok kelimeli ifadeler; `aeroelasticity` slug çakışması için değer `aeroelastic` yapıldı | `scripts/tasinabilir_ara.py` | Birim: `otorotasyonu→autorotation`, `kararlılığı→stability`, `kanatçığı→aileron`, `kanatçıkların→aileron`, `denetiminin→control`, `uçak→aircraft`; sentetik petekte `kelime_ara("otorotasyon nedir?")` ilk sonuç autorotation; **gerçek korpusta** L1 `faa-hfh-helicopter-flying-handbook s.142-142` ("Autorotation with Turns", bm25 10.06) |

## 1) Şifre açık repoda ve paketlerde; `__pycache__` / `paket_kurulum.log` / yerel izler

### Repo tarafı
- `scripts/kovan_llm.py` satır 5 docstring'i:
  - önce: `OPENCODE_PASSWORD=test123 olarak ayaga kalkar`
  - sonra: `OPENCODE_PASSWORD ile verilen parola ile ayaga kalkar — parolayi .env'den / ortamdan verin; varsayilan parola YOK`
- `git grep -n -i "test123"` → **0 eşleşme** (docstring dışında başka yer yoktu).
  `git grep -n -i "opencode_password\|KOVAN_GATEWAY_PASSWORD"` → yalnız ortam değişkeni adları,
  `<OPENCODE_PASSWORD>` yer tutucuları ve `.env.example`'da **boş** `KOVAN_GATEWAY_PASSWORD=` satırı.
  `.env.example`'da örnek parola yoktu; dokunulmadı.
  Not: `.env.example` içinde `KOVAN_GATEWAY_USER=opencode` (harness kullanıcı adı, parola değil) ve
  `HF_HOME=D:\kovan\models\hf` (bu makineye ait yol; paketlere kopyalanmıyor) satırları duruyor —
  bu dosya Q1 sahiplik listesinde değildi; istenirse ayrı bir küçük temizlikle nötralize edilebilir.
- **Git geçmişi temizlenemedi** (force-push kullanıcı kararı). Eski commit'lerde `test123` geçmişte
  kalıyor; geçmiş temizliği + yerel `.env` parola değişimi ayrı kullanıcı kararıdır.

### Paketleyici tarafı (`scripts/tasinabilir_paket.py`)
- **`__pycache__` / `*.pyc` pakete girmez:**
  - runtime scriptleri `_script_kopyala()` ile tek tek kopyalanır (`.pyc` / `__pycache__` atlanır).
  - cpythondan kopyalama `shutil.ignore_patterns("__pycache__", ".temp", "*.pyc", "*.pyo")`.
  - `cleaned/<eser>` kopyası `__pycache__`, `*.pyc`, `*.pyo`, `*.log` hariç tutulur.
  - `python_dogrula()` ortamına `PYTHONDONTWRITEBYTECODE=1` eklendi; `uv pip` da aynı ortamla çağrılır.
  - Üretim sonunda `_runtime_pycache_temizle(hedef)` `runtime/` altındaki `__pycache__` dizinlerini
    ve `*.pyc`/`*.pyo` dosyalarını siler.
  - `templates/tasinabilir/BASLAT.bat`: `set "PYTHONDONTWRITEBYTECODE=1"` eklendi (CRLF korundu; 41 CRLF,
    0 yalın LF) — hedef PC'de de `runtime/scripts/__pycache__` oluşmaz.
- **`paket_kurulum.log` paket dışında:**
  - `kurulum_log_yolu(hedef)` → `<hedef>.kurulum.log` (hedef klasörünün yanında, paket dışında).
  - `paket_uret` `python_kopyala(..., log_yolu=kurulum_log_yolu(hedef))` çağırır; paket içinde
    `runtime/paket_kurulum.log` oluşmaz. `cleaned` kopyası `*.log` dosyalarını atlar.
- **Şifre / yerel iz taraması (`_sifre_iz_tara`, `_metin_sizinti_desenleri`, `SIFRE_IZ_DESENLERI`):**
  - Taranan metinler: kökteki `*.txt`/`*.bat`/`*.env`, `runtime/` altındaki tüm metin uzantıları
    (`*.py`, `*.json`, `*.jsonl`, `*.md`, `*.yaml`, `*.yml`, `*.tsv`, `*.csv`, `*.log`, `*.cfg`,
    `*.ini`, `*.toml`, ...; scripts, templates, manifest, kimlikler, config, SPACE_GUIDE, persona,
    ontology, graf, esik, cleaned `*.md` + `_meta.json`) ve `python/` kökündeki metin/`*.pyc` dosyaları.
  - Sabit desenler: `test123`, `OPENCODE_PASSWORD=`, `KOVAN_GATEWAY_PASSWORD=`, **dolu**
    `KOVAN_LLM_API_KEY=<değer>` (boş / `...` / `<...>` / `<kendi API anahtarınız>` yer tutucu değil),
    `C:\Users\…` (tek veya JSON kaçışlı çift ters bölü; `/` dahil), `D:\kovan` (aynı biçimler),
    kullanıcı adı `108097`, JSON `"password": "<6+ karakter>"`.
  - Dinamik sırlar: `~/.local/state/ivmex/service.json` `password` değeri ve `kovan_paths.env_files()`
    `.env` içindeki `KOVAN_GATEWAY_PASSWORD` / `OPENCODE_PASSWORD` / `GENEL_API_KEY` /
    `KOVAN_LLM_API_KEY` değerleri (≥6 karakter) paket metninde/binary'sinde aranır. Rapor yalnız desen
    etiketini yazar (`yerel-sir:service.json`), **sır değerini asla yazmaz**.
  - `runtime/` altındaki ikili dosyalarda (npy, sqlite vb.) ve `python/` kökündeki `*.pyc`'lerde
    `test123` bayt dizisi parça parça aranır (`_dosyada_bayt_ara`).
  - Bulunursa `paketi_dogrula` `sifre_yerel_iz_yok` hatası verir (`dosya: desen, ...`); ayrıca
    **üretim sonunda** aynı tarama koşar ve sızıntı varsa `PaketHatasi` fırlatır.
- **Metaveri yerel yol temizliği (`_yerel_iz_temizle`):** `config.yaml`, `persona.md`, `ontology.yaml`,
  `SPACE_GUIDE.md`, `esik_kalibrasyon.json` kopyalarında `C:\Users\<kullanıcı>` → `<kullanici-klasoru>`,
  `D:\kovan` (JSON kaçışlı `D:\\kovan` dahil) → `<kovan-kok>` yapılır. Gerçek denemede
  `aero-control/outputs/logs/esik_kalibrasyon.json` satır 4'teki
  `"space": "D:\\kovan\\spaces\\aero-control"` alanı pakete sızıyordu; tarama bunu yakaladı ve
  temizlikle paket doğrulaması geçti. Kaynak `D:\kovan\spaces` verisine yazılmadı; istenirse veri
  tarafında da `space` alanı nötralize edilebilir.
- **`--dogrula` yeni kontroller:** `sifre_yerel_iz_yok`, `pycache_yok` (runtime altında `__pycache__`
  veya `*.pyc`/`*.pyo` yok), `yerel_log_yok` (runtime altında ve kökte `*.log` yok), `msvc_runtime_dll`
  (aşağıda), `lexical_guncel` artık `lexical_indeks.db_hazir_mi(petek)` istisna fırlatsa bile kontrollü
  (False/istisna = hata). `manifest_alanlari` listesine `msvc_runtime` eklendi.

### Testler (şifre/hijyen)
- `test_sifre_desenleri_birim`: tüm desenler (temiz/boş/yer tutucu `KOVAN_LLM_API_KEY`,
  `C:\Users\`, `D:\kovan`, `108097`, JSON password, dinamik sır).
- `test_sifre_ve_yerel_iz_sizinti_taramasi`: temiz sentetik paket geçer; BENIOKU'ya `test123` → hata
  (`BENIOKU.txt: test123`); `ayarlar.env`'e dolu `KOVAN_LLM_API_KEY` → hata; manifest'e
  `C:\Users\108097` + `D:\kovan` → hata; SPACE_GUIDE'a dinamik service.json sırrı → hata ve sır değeri
  raporda yok; geri alınca tekrar TAMAM.
- `test_runtime_pycache_temizlenir_ve_dogrulama_yakalar`: `lexical.kur` sırasında üretilen
  `runtime/scripts/__pycache__` + `*.pyc` üretim sonunda silinir; sonradan konan
  `kovan_llm.cpython-311.pyc` (içinde `test123` baytı) → `pycache_yok` + `sifre_yerel_iz_yok`;
  `runtime/paket_kurulum.log` (içinde `C:\Users\108097`) → `yerel_log_yok` + `sifre_yerel_iz_yok`;
  `runtime/run.log` → `yerel_log_yok`.
- `test_uretim_sonu_sizinti_taramasi_paket_hatasi`: kaynak cleaned `.md`'sine `test123` → `paket_uret`
  `PaketHatasi` ("sızıntı", "test123").
- `test_kurulum_log_yolu_paket_disinda` + `test_python_kopyala_log_paket_disinda_ve_msvc_dll`: log
  `<hedef>.kurulum.log` hedefin yanında, paket içinde `.log`/`.pyc` yok, `subprocess.run` ortamında
  `PYTHONDONTWRITEBYTECODE=1`.
- `test_sablonlarda_sifre_ve_yerel_iz_yok`; BASLAT testine `PYTHONDONTWRITEBYTECODE=1`,
  BENIOKU testine Visual C++ notu ve `KOVAN_LLM_API_KEY=<kendi API anahtarınız>` eklendi.

## 2) Visual C++ 2015-2022 x64 Redistributable

- **DLL listesi (`MSVC_RUNTIME_DLLLERI`, 9 ad):** `msvcp140.dll`, `vcruntime140.dll`,
  `vcruntime140_1.dll`, `msvcp140_1.dll`, `msvcp140_2.dll`, `msvcp140_atomic_wait.dll`,
  `msvcp140_codecvt_ids.dll`, `concrt140.dll`, `vcomp140.dll`. Bu makinede `C:\Windows\System32`'de
  hepsi vardı (sürüm 14.28.29914.0; ör. `msvcp140.dll` 564.112 B, `vcruntime140.dll` 96.120 B,
  `vcruntime140_1.dll` 36.728 B). `msvc_runtime_kopyala(dst)` bunları `python/` (python.exe'nin
  yanına) kopyalar; kaynakta olmayanlar atlanır, Windows dışında boş liste döner.
- `python_kopyala` sonucuna `msvc_runtime` listesi eklenir; `paket_uret` bunu `manifest.json`
  `msvc_runtime` alanına yazar (`--python-kurulum yok` → `[]`). Zorunlu üçlü System32'de yoksa
  rapora `vc_redist` adresli uyarı eklenir.
- `--dogrula`: `manifest.python_kopyalandi` true ve Windows'ta `python/msvcp140.dll`,
  `python/vcruntime140.dll`, `python/vcruntime140_1.dll` var ve boyut > 0 (`msvc_runtime_dll`);
  `python kopyalanmadı — atlandı` aksi halde. Manifestde alan yoksa `manifest_alanlari` hatası.
- `templates/tasinabilir/BENIOKU.txt`: "WINDOWS ÇALIŞMA ZAMANI (Visual C++)" bölümü — DLL'ler
  pakete gömülüdür (`python/`), yine de DLL hatası alınırsa Microsoft Visual C++ 2015-2022 x64
  Redistributable kurun: https://aka.ms/vs/17/release/vc_redist.x64.exe
- `scripts/tasinabilir_ara.py`: `anlamsal_ara` içinde `ak.emb_model()` / `ak.rerank_model()`
  `try/except (ImportError, OSError) as e` ile sarıldı; yakalanınca
  `RuntimeError("PyTorch yüklenemedi — Visual C++ 2015-2022 x64 Redistributable eksik olabilir (https://aka.ms/vs/17/release/vc_redist.x64.exe). Ayrıntı: <e>")`
  fırlatılır. `yerel_arama_metni` bunu yakalar: `PyTorch yüklenemedi — ... — anlamsal arama atlandı,
  yalnız kelime araması yapıldı.` mesajını `uyarı` olarak basar, traceback yoktur, kelime araması
  sonuçları `[L1] ...` listede kalır. `--tek` ve REPL aynı yolu kullanır (`main` çıkış kodu 0).
- **Testler:** `test_python_kopyala_log_paket_disinda_ve_msvc_dll` (Windows): `python/` altında 3
  zorunlu DLL + boyut>0 + manifest `msvc_runtime`; `msvcp140.dll` silinince `msvc_runtime_dll` hatası;
  `msvc_runtime` alanı boşaltılınca şema hatası. `test_vc_runtime_hata_mesaji_ve_kelime_aramasi`:
  `emb_model` OSError → RuntimeError VC++ metni + adres + ayrıntı; `rerank_model` OSError → aynı;
  `main --tek` çıktısında mesaj + `[L1] acik-kitap` var, `Traceback`/`RuntimeError:` yok; REPL aynı.
- **Sınır:** DLL'ler temiz bir Windows PC'de gerçekten test edilmedi (geliştirme makinesinde VC++
  runtime zaten kurulu). Eski Windows sürümlerinde veya ek bir DLL bağımlılığında `vc_redist` gerekebilir;
  bu durumda arayüz yukarıdaki adresli mesajı gösterir.

## 3) Zayıf sonuç uyarısı

- `ZAYIF_ESIK_VARSAYILAN = 0.33`; `zayif_esik(space=None)`: `<space>/outputs/logs/esik_kalibrasyon.json`
  içindeki `onerilen_esik` değeri `0 < x < 1` ve sonlu ise onu, aksi halde (dosya yok, bozuk JSON,
  sayı değil, aralık dışı) 0.33 döner.
- `yerel_arama_metni`:
  - En iyi skor eşiğin altındaysa: `UYARI: anlamsal sonuçlar zayıf (en iyi skor 0.00 < eşik 0.33) — bu
    sonuçlar ilgisiz olabilir; İngilizce anahtar kelimelerle kelime aramasını deneyin ya da
    ayarlar.env'e LLM anahtarı girip atıflı cevap alın.` Uyarı anlamsal liste ile `Kelime araması:`
    bloğu arasında görünür.
  - Eşiğin altındaki her satırda skor `skor 0.00 (zayıf)` olur; eşik ve üstü satırlar normal kalır.
  - Anlamsal sonuç yoksa (istisna yoksa): `UYARI: anlamsal sonuç yok (eşik 0.33) — <aynı öneri>`;
    `sonuç bulunamadı` önerisi korunur.
  - Anlamsal arama istisna ile düştüyse zayıf uyarısı eklenmez; mevcut hata/VC++ uyarısı gösterilir.
  - `--tek` ve REPL aynı `cevapla`/`yerel_arama_metni` yolunu kullanır. LLM anahtarı varsa atıflı cevap
    zayıf semantikte de çağrılır ve gösterilir (uyarı yerel sonuçlarda görünmeye devam eder).
- **Testler:** `test_zayif_esik_json_ve_varsayilan` (0.33, 0.77 JSON'dan, bozuk JSON/`"abc"` →
  varsayılan); `test_zayif_sonuc_uyarisi_ve_zayif_etiketi` (0.01/0.00 → `UYARI` + `(zayıf)` + öneri +
  `[L1]`; 0.90/0.45 → uyarı yok; eşik 0.77 iken 0.45 satırı `(zayıf)` ama 0.90 değil; 0.50 < 0.77 →
  uyarı; boş sonuç → `UYARI: anlamsal sonuç yok`); `test_main_tek_ve_repl_zayif_uyari`;
  `test_cevapla_llm_zayif_semantikte_de_calisir`.

## 4) Türkçe → İngilizce kelime araması

- `TR_EN_KISA`: **253 terim** (227 tek kelime anahtarı + 26 çok kelimeli ifade); uçuş dinamiği,
  aerodinamik, kontrol, kestirim, helikopter, robotik, yapı/malzeme, optimizasyon alanları. Değerler
  tek veya boşluklu olabilir (boşluklu değerler ayrı arama terimlerine bölünür). Çok kelimeli anahtarlar
  (`"hucum acisi": "angle attack"`, `"geri besleme": "feedback"`, `"dogrusal olmayan": "nonlinear"`,
  `"en iyi": "optimal"`, `"kararlilik payi": "stability margin"`, `"durum uzayi": "state space"`, ...)
  token dizisinde ardışık eşlenir; son kelime morfoloji kurallarıyla esneyebilir.
- `_tr_kok_eslesir(kelime, kok)` (fold edilmiş ASCII token/kök):
  1. tam eşleşme (`uçak`→`ucak`→aircraft);
  2. kök ≥4 harfse önek, fazlalık ≤4 harf (`otorotasyonu`→`otorotasyon`→autorotation;
     `denetiminin`→`denetim`→control);
  3. ünsüz yumuşaması k→g, p→b, t→d, ç→c (`kararlılığı`→`kararliligi`→`kararlilik`→stability;
     `kanatçığı`→`kanatcigi`→`kanatcik`→aileron; `kanatçıkların` için `kanatciklar` anahtarı);
  4. aynı token için birden fazla anahtar eşleşirse **en uzun** anahtarın İngilizcesi seçilir
     (`_tr_en_esle`; `kanatcigi` → aileron, kanat/wing değil). 3 harfli anahtarlar (`hiz`, `aci`,
     `guc`, `iha`, `pil`, `jet`) yalnız tam eşleşir (`hizmet` → velocity değil; `merhaba dünya` → []).
- **Birim örnekleri** (`_tr_en_esle` / `ceviri_terimleri_kisa`):
  `otorotasyonu → autorotation`, `kararlılığı → stability`, `kanatçığı → aileron`,
  `kanatçıkların → aileron`, `denetiminin → control`, `uçak → aircraft`, `hücum açısı → angle attack`,
  `geri besleme kontrolü → feedback control`, `doğrusal olmayan sistem → nonlinear system`,
  `en iyi yörünge planlama → optimal trajectory planning`, `kararlılık payı → stability margin`.
- **Gerçek korpus (geçici pakette `aero-control` lexical.sqlite):**
  - `otorotasyon nedir?` → terimler `["otorotasyon","nedir","autorotation"]`; L1
    `faa-hfh-helicopter-flying-handbook · s.142-142 · bm25 10.06` ("Autorotation with Turns").
  - `uçak kararlılığı nedir?` → `["ucak","kararliligi","nedir","aircraft","stability"]`; L1
    `faa-airframe-maintenance-handbook s.81-81` (stability içeriği).
  - `kanatçığı nedir?` → `["kanatcigi","nedir","aileron"]`; ilk sonuçlar aileron sayfaları.
  - `hücum açısı nedir?` → `["hucum","acisi","nedir","angle","attack"]`; ilk sonuçlar angle of attack
    sayfaları.
- **Not (slug çakışması):** sözlükte `"aeroelastisite": "aeroelasticity"` değeri, kapsam dışı kitap
  slug'ı `aeroelasticity` ile birebir çakışıp `kapsam_disi_slug_yok` doğrulamasını düşürdüğü için
  değer `"aeroelastic"` yapıldı (`"aeroelastik"` de aynı).
- **Testler:** `test_tr_en_kisa_genis_sozluk_morfoloji_ifade` (terim sayısı 150-260, morfoloji,
  ifadeler, yanlış pozitif koruması), `test_kelime_ara_otorotasyon_sentetik_petek` (mini sentetik
  petek: ilgili doküman yalnız İngilizce `autorotation`, 6 ilgisiz doküman `nedir` içerir; sonuç ilk
  iki sırada autorotation).

## Test komutları ve sonuçları

```powershell
Set-Location C:\Users\108097\Desktop\KOVAN_2.0TEST\knowledge_space\wt\duz1
$env:PYTHONIOENCODING='utf-8'; $env:PYTHONDONTWRITEBYTECODE='1'
D:/kovan/.venv/Scripts/python.exe -m unittest discover -s tests -p "test_tasinabilir_paket.py"
D:/kovan/.venv/Scripts/python.exe -m unittest discover -s tests -p "test_portability.py"
D:/kovan/.venv/Scripts/python.exe -m unittest discover -s tests -p "test_kovan_llm.py"
```

| Test dosyası | Sonuç |
|---|---|
| `tests/test_tasinabilir_paket.py` | **45 test OK** (~66-76 sn) |
| `tests/test_portability.py` | **15 test OK** (~34-40 sn; gömülü yol taraması temiz) |
| `tests/test_kovan_llm.py` | **17 test OK** (~15 sn) |

Gerçek veriyle (salt okunur kaynak `D:\kovan\spaces\aero-control`, geçici hedef
`%TEMP%\ivmex\k13_q1\paket_acik_test`, `--model-kopyala yok --python-kurulum yok --dogrula`):

```
KOVAN taşınabilir paket üretildi
  petek  : aero-control — Uçuş Kontrol ve Uçuş Dinamiği (UAV odaklı) (kapsam: acik, runtime: cpu)
  sayım  : eser=26 chunk=19612 kart=3722 ilişki=2871 varlık=3821
  lexical: 19612 chunk · 31,9 MB
  BOYUT  : veri 162,8 MB · modeller 0,0 MB · python 0,0 MB · TOPLAM 162,8 MB
  doğrulama: TAMAM (23 kontrol geçti)
```

(`--python-kurulum kopyala` ve `--model-kopyala kopyala` adımları bu doğrulamada atlandı; gerçek
paketlerin yeniden üretimi koordinatörde yapılacak.)

## Commit'ler (dal `duzeltme-paket`, push/merge YOK)

- `e2b7914` — `q1: kovan_llm docstring'inden acik sifre ornegi kaldirildi (varsayilan parola YOK)`
- `a9b4251` — `q1: tasinabilir_ara sozluk genisletme, zayif sonuc uyarisi, VC++ dostca hata`
- `2645b01` — `q1: paketleyici sifre/yerel iz taramasi, pycache/log disiplini, VC++ DLL gomme, genis TR arama notlari`
- `d365fa0` — `q1: tasinabilir paket testleri (sizinti taramasi, pycache/log, msvc DLL, zayif sonuc, morfoloji, VC++ mesaji)`
- `f11aad5` — `q1: metaveri kopyalarinda yerel yol temizligi (esik_kalibrasyon space alani) + slug cakismasi giderildi`
- doküman commit'i (`docs/tasinabilir_paket.md`, `docs/tasinabilirlik_cpu_llm.md`, bu dosya)

## Koordinatöre notlar

1. **Paketler yeniden üretilmeli:** `D:\kovan\tasinabilir` altındaki üç eski paket (acik, cuda, yerel)
   `test123`'ü `runtime/scripts/kovan_llm.py` + `runtime/scripts/__pycache__/kovan_llm.cpython-311.pyc`
   içinde, ayrıca `runtime/paket_kurulum.log`'da bu PC'nin yollarını taşıyor. Merge sonrası
   `scripts/tasinabilir_paket.py` ile (ör. `--python-kaynak` / `--model-kaynak` verilerek,
   `--uzerine-yaz --dogrula`) yeniden üretilmeli; eski paketler yamalanmamalı. Yeni `--dogrula`
   sızıntı, `__pycache__`, log ve DLL'leri denetler.
2. **Q2 / veri çakışması yok:** Q2 dosyalarına (`space_pack.py`, `ask_kovan.py`, `hybrid_ask.py`,
   `ci.yml`) ve veriye (`D:\kovan\spaces`) dokunulmadı; yeni testler yalnız
   `tests/test_tasinabilir_paket.py` içinde, geçici dizinlerde çalışır.
3. `docs/tasinabilir_paket.md` içindeki gerçek `aero-control` sayıları güncel veriye (26 eser,
   19.612 chunk, 3.722 kart, 2.871 ilişki, 3.821 varlık; veri 162,8 MB) çekildi; eski (24 Aralık sabahı)
   sayılar da not olarak duruyor.
4. `.env.example` bu dalda değiştirilmedi (örnek parola yoktu; `HF_HOME=D:\kovan\models\hf` yerel yolu
   ve `KOVAN_GATEWAY_USER=opencode` duruyor). İstenirse ayrı bir temizlikte nötralize edilebilir.

## Kalan sınırlar

- **Visual C++ DLL'leri temiz bir hedef PC'de gerçekten denenmedi;** bu makinede System32'de runtime
  kurulu olduğu için DLL'ler kopyalandı ve doğrulandı, ancak VC++ Redistributable'sız bir makinede
  torch importu canlı test edilmedi. Eski Windows sürümlerinde veya ek DLL bağımlılığında
  https://aka.ms/vs/17/release/vc_redist.x64.exe kurulumu gerekebilir; arayüz bu durumda net mesaj basar.
- **Git geçmişindeki eski şifre:** force-push/geçmiş temizliği ve yerel `.env` parola değişimi kullanıcı
  kararıdır; repo çalışma ağacı ve yeni paketler temizdir.
- **Paket yeniden üretimi** bu dalda yapılmadı (`D:\kovan\tasinabilir` yazılmadı); koordinatörde.
- `--dogrula` sızıntı taraması `models/` ve `python/` site-packages dizinlerini taramaz (üçüncü taraf
  dosyalar); `runtime/`, kök dosyalar ve `python/` kökü taranır. Dinamik sırlar (`service.json` / `.env`)
  yalnız paketleme yapılan makinede erişilebilirse taranır.
- Gerçek kaynak petekte `esik_kalibrasyon.json` içindeki `space` alanı `D:\kovan\spaces\aero-control`
  olarak durmaya devam ediyor (veriye yazılmadı); pakete kopyalanırken `<kovan-kok>` ile nötrleştiriliyor.
- `yerel` kapsamın tam paket üretimi bu turda çalıştırılmadı (aynı sanallaştırma kodu ve
  `esik_kalibrasyon.json` temizliği geçerli; gerçek `acik` paketi + sentetik `yerel` testleri doğrulandı).

## Dalga 5 teyidi (2026-12-24 akşam, Ajan 5)

- Q1 sonrası `kovan_llm.py` docstring'inde ve README'de sabit parola geçmiyor (23 Aralık'ta README'den, Q1'de
  docstring'den kaldırıldı; kalan adlar yalnız paketleyicinin tarama deseni ve testleri); git geçmişindeki eski
  kayıt + yerel `.env` parola değişimi kullanıcı kararı olarak açık.
- Paketler yeni sayılarla koordinatörce yeniden üretildi (`acik` kapsam: **26 eser / 19.752 chunk**; 9 MSVC
  runtime DLL gömülü; sızıntı taraması temiz). `manifest.json`: `counts` 26 kitap / 19.752 chunk / 4.637 varlık /
  3.516 ilişki / 4.835 kart; `paylasim` bloğu (`disarida` 113 = 84 mevcut + 12 kişisel + 17 belirsiz);
  `local_counts` 139 / 87.953 / 119.739 / 90.184 / 117.096 / 87.953.
- Dalga 5 ölçümü (`docs/olcum.md` §12): sınav seti 44/50 · sadakat 0,858 · doğru ret 25/25 · `HATA-LLM` 0/75;
  gerileme 30/30 `KOVAN-native` (ac002 2. tur), 0 ret/hata; kalibrasyon üçüncü kez örtüştü → 0,33 korundu.


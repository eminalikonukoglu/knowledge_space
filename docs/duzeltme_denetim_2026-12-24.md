# Denetim düzeltmeleri — Q2: cevap denetimi, paylaşım filtresi, CI Linux (2026-12-24)

**Dal:** `duzeltme-denetim` (base `604ea59`) · **Kapsam:** Q2 (A) cevap denetimindeki iki açık, (B) paylaşım filtresi,
(C) GitHub Linux testlerinin kırılması. Q1'in dosyalarına (`scripts/tasinabilir_paket.py`, `scripts/tasinabilir_ara.py`,
`scripts/kovan_llm.py`, `templates/tasinabilir/*`, `tests/test_tasinabilir_paket.py`) ve Ajan 5'in dokümanlarına
dokunulmadı. `D:\kovan\spaces`'e yazılmadı; `space_pack` gerçek petekte çalıştırılmadı (koordinatör koşacak).

## A. Cevap denetimi (2 açık)

### A1 — Atıfsız native cevap uyarı almıyordu

**Bulgu (denetçi):** "Hiç kaynak göstermeyen cevap uyarı almıyor."

**Önceki durum (kanıt):** `hybrid_ask._native_uret` yalnız `atif_denetle` sonucu boş olmayan (aralık dışı `[K9]` gibi)
atıflar için uyarı üretiyordu. Cevapta hiç `[K#]`/`[G#]` yoksa `uyari=None`, `etiket="[MOTOR: KOVAN-native]"`,
`gecersiz_atif=[]`, `gecerli=True` dönüyordu; `ask_kovan.run_one` / `--eval` de aynı şekilde etiketi düz basıyordu.

**Çözüm (`scripts/ask_kovan.py`, `scripts/hybrid_ask.py`):**
- `ask_kovan.atif_listesi(txt)` / `atif_var_mi(txt)` / `gecerli_atif_var_mi(txt, k_sayi=None, g_sayi=None)`: `[K#]`/`[G#]`
  atıflarını (geçerlilik denetimi yapmadan) listeler / varlığını / verilen kaynak sınırları içinde en az bir geçerlisini
  söyler.
- `ask_kovan.UYARI_ATIF_YOK = "UYARI: cevapta kaynak atfı yok ([K#]/[G#] bulunamadı)"`.
- `ask_kovan.etiket_kur(txt, k_sayi, g_sayi, ret=False, tur=1)` → `(etiket, gecersiz, atifsiz, uyari)` — ortak mantık;
  `_native_uret`, `ask_kovan.run_one`, `ask_kovan --eval` bunu kullanır.
- Native (ret OLMAYAN) cevapta hiç `[K#]`/`[G#]` yoksa: `uyari = UYARI_ATIF_YOK`,
  `etiket = "[MOTOR: KOVAN-native — UYARI: kaynak atfı yok]"` (2. tur: `[MOTOR: KOVAN-native · 2. tur — UYARI: kaynak atfı yok]`),
  `gecersiz_atif = []` (listeye **yazılmaz**), `motor = "KOVAN-native"`, `ret = false`.
- **Karar — `gecerli`:** atıfsız native cevap **`gecerli=false`** sayılır ("kaynak göstermeyen cevap doğrulanmış sayılmaz").
  Yeni motor/etiket türü açılmadı; `gecersiz_atif` yalnız aralık dışı atıflar içindir. `gecerli` = `not ret and not gecersiz
  and not atifsiz`.
- **Muafiyetler:** `KOVAN-ret` cevaplarında ve `HATA-LLM` sonuçlarında atıf uyarısı **çıkmaz** (`uyari=None`, ret/HATA
  etiketi aynen kalır). Geçersiz atıf (`[K9]`) varsa yalnız `UYARI: geçersiz atıf ...` verilir; ayrıca "atıf yok" uyarısı
  eklenmez (`[K9]` bir atıf girişimidir).
- `run_one` ve `--eval` çıktısı `uyari` satırını basar; `hybrid_ask --eval` tablosunda `Uyarı` sütununda görünür
  (`gecersiz_atif` boşken `r["uyari"]` sütuna eklenir; ayrıntıda `**Uyarı:** ...`).
- **Canlı veri kontrolü (23 Aralık 2026 sınavı, 75 soru):** 50 `KOVAN-native` cevabın 50'sinde de en az bir `[K#]/[G#]`
  atfı var → yeni uyarı canlı değerlendirmede 0 cevabı etkiler; 25 `KOVAN-ret` cevabında uyarı çıkmaz.

**Testler (`tests/test_cevap_hatti.py`):** `TestH9RetVeAtif` içinde
`test_native_atifsiz_cevap_uyari_alir` (uyari dolu + etikette `kaynak atfı yok` + `gecersiz_atif=[]` + `gecerli=false`),
`test_native_K1_atifli_uyari_yok`, `test_native_G1_atifli_uyari_yok`, `test_ret_cevabinda_atif_uyarisi_yok`,
`test_hata_llm_de_atif_uyarisi_yok`; `TestAtifsizUyariCliEval` içinde `test_ask_kovan_run_one_atifsiz_uyari_basar`,
`test_ask_kovan_run_one_ret_atif_uyarisi_yok`, `test_eval_tablosu_uyari_sutununda_kaynak_atfi_yok`.
Etkilenen mevcut testler güncellendi: `tests/test_ret_kalite.py` (`_calistir` varsayılan `kovan_text="native cevap [K1]."`),
`tests/test_esik_kalibrasyon.py` (mock cevap `"native cevap [K1]."` — yalnız bu iki satır; başka değişiklik yok).

### A2 — Baştaki "kaynaklarda yok" yanlış ret sayıyordu

**Bulgu (denetçi):** "Doğru bir cevabın başında 'kaynaklarda yok' geçerse tümü ret sayılıyor."

**Önceki durum (kanıt):** `hybrid_ask.ret_mi(txt)` = `LR_RED_RE.search(_lr_norm(txt)[:500])`. Ölçüm (düzeltme öncesi):

```
ret_mi("Kaynaklarda yok demek doğru olmaz; phugoid, hız ve yunuslama açısının salınımıdır [K1].") -> True
ret_mi("Kaynaklarda yok ifadesi yanlış olur; phugoid şudur [K1].")                                  -> True
ret_mi("Kaynaklarda yok denemez: [K1] phugoid uzun periyotlu salınımdır.")                         -> True
```

**Çözüm (`scripts/hybrid_ask.py`): `ret_mi(txt, k_sayi=None, g_sayi=None)` — atıf + bağlam duyarlı (tek argüman geriye uyumlu):**
1. **Karşıtlık/olumsuzlama bağlamı** (`_ret_karsitlik_mi` + `_RET_KARSITLIK_RE`): ret ifadesinin hemen ardından (aynı
   cümlede; `. ! ? : ;` veya satır sonunda kesilir, en fazla `LR_RET_KARSITLIK_PENCERE = 80` kar + 40 kar pay) bir
   karşıtlık geliyorsa o ifade ret sayılmaz: `demek doğru olmaz`, `ifadesi yanlış olur`, `denemez`, `denilemez`,
   `söylenemez`, `değil`, `öyle değil`, `diyemeyiz`, `aksine`, `gibi görünse de`, `sanılsa da`, "is not correct",
   "would be wrong", "cannot be said"… (bağlayıcılar: `demek/ifadesi/sözü/iddiası/olduğu/diye/şeklinde/bir/bu/…`).
2. **Geçerli atıf + baş hüküm:** cevapta geçerli `[K#]`/`[G#]` atfı varsa (`1 <= n <= k_sayi/g_sayi`; sınır verilmemişse
   n>=1 olan her atıf) ret ifadesi yalnız cevabın **baş hükmü** ise (ilk `LR_RET_BAS_KAR = 240` normalize karakter)
   ret sayılır; atıflı açıklamanın içindeki/ortasındaki "kaynaklarda yok" ifadesi ret sayılmaz.
3. **Atıfsız + baş hüküm değil:** cevap uzunsa (`LR_RET_UZUN_KAR = 600` normalize kar) uzun açıklamanın parçası sayılır,
   ret sayılmaz.
4. **Gerçek ret:** kısa/atıfsız ve ret ifadesi cevabın ana hükmü: `"Kaynaklarda yok."`, `"Bu bilgi kaynaklarda
   bulunmamaktadır."`, `"Bu bilgi kaynaklarda mevcut değildir."` → `KOVAN-ret`.

`_native_uret` artık `ret_mi(txt, k_sayi, g_sayi)` çağırır; `ask_kovan.run_one` ve `--eval` de öyle (önce `ret`, sonra
`etiket_kur`). LightRAG dalı tek argümanlı `ret_mi(lr_txt)` kullanır (LightRAG `[1]` biçimi; K/G atfı yok).

**Gerçek veriyle çatışma ve karar (önemli):** Görev taslağındaki "(a) geçerli atıf varsa koşulsuz ret sayma" kuralı,
23 Aralık sınavının 2 LLM ret cevabıyla çatışıyor: bu iki gerçek ret **uzun ve atıflıdır** (1.184 ve 1.619 kar;
"**Kaynaklarda yok.** … [K1] …" / "**Doğrudan cevap:** … kaynak parçalarında **yok**. … [K1] …") ve dürüst rettir
(sınav: doğru ret 25/25). Bu yüzden kural "geçerli atıf varsa **baş hüküm değilse** ret sayma" olarak uygulandı;
baş hüküm ret ise (atıflı da olsa) `KOVAN-ret` kalır. Doğrulama (yerel, `ret_mi` ile 75 sınav cevabı üzerinde):
50 native cevabın hiçbiri ret sayılmadı; 2 LLM ret cevabı ret kaldı; gereken 4 örnek beklendiği gibi sınıflandı.

**Testler (`tests/test_ret_kalite.py::TestRetBaglamDuyarli`):** karşıtlık bağlamı (8 örnek), gerçek ret (6 örnek),
geçerli atıflı açıklamanın içinde ret ifadesi, atıflı dürüst ret (baş hüküm) ret kalır, geçersiz atıf `[K9]` geçerli
sayılmaz + tek argümanlı geriye uyumluluk. `tests/test_cevap_hatti.py` uçtan uca (sahte LLM + mock retrieve):
`test_native_kaynaklarda_yok_demek_dogru_olmaz_native` ("Kaynaklarda yok demek doğru olmaz; … [K1]" → `KOVAN-native`,
`ret=False`, `gecersiz_atif=[]`, `uyari=None`), `test_native_kaynaklarda_yok_denemez_native`,
`test_native_bu_bilgi_kaynaklarda_bulunmamaktadir_ret` (`KOVAN-ret`), `test_native_kaynaklarda_yok_KOVAN_ret`
("Kaynaklarda yok." → `KOVAN-ret`). Mevcut `TR_RET_KALIPLARI` / `EN_RET_KALIPLARI` / `STRES_TR` / `DOGRU_CEVAPLAR`
testlerinin tamamı yeşil. Doküman: `docs/cevap_hatti.md` (motor etiketleri + "Ret ve atıf denetimi" + sınırlar).

## B. Paylaşım filtresi (`scripts/space_pack.py`)

**Bulgu (denetçi):** "29 kısıtlı eser yalnızca özet dosyalarından çıkarılmış; tam metinleri klasörde duruyor. Eski 84
eser de ticari kitaplar dahil 'paylaşılabilir' sayılıyor."

**Önceki durum:** `PAYLASIM_DISI_KULLANIMLAR = ("kisisel", "belirsiz")`; `mevcut` (84 eski eser) pakete giriyordu
(counts 110 kitap). `kimlikler.json` yoksa filtre yoktu.

**Çözüm:**
- **Paylaşılabilir = yalnız `kullanim == "acik"`.** `mevcut` (lisansları doğrulanmadı, ticari olabilir), `kisisel`,
  `belirsiz` ve tanımsız/boş `kullanim` → paylaşım dışı (`paylasim_plani()` / `kimlik_haric_sluglar()`; fold ile
  büyük/küçük harf duyarsız: `KİŞİSEL`, `ACIK`).
- Paket çıktıları yalnız `acik` eserleri sayar/içerir: `manifest.json` (`counts`, `kinds`, `books`, `notes`),
  `index/space_map.json` (`counts`, `kinds`, `books`, `top_entities`, `top_symbol_files`, `toc`), `SPACE_GUIDE.md`,
  paket içi `README.md`, `index/toc.jsonl`, `index/entity_index.tsv`. `sizes_mb` yerel klasör boyutlarıdır (özet sayı).
- **`local_counts` DEĞİŞMEZ** (filtre uygulanmaz): tüm yerel eserler/chunk'lar. Kullanıcı kararı: kişisel/belirsiz
  eserler yerel aramada kalır (silinmez); `cleaned/`, `sources/`, `index/vector`, `index/lexical.sqlite`,
  `index/fact_cards` dosyalarına dokunulmaz (testte bayt bayt aynı doğrulanır).
- **Manifest `paylasim` bloğu** (kimlikler.json okunduysa):

  ```json
  "paylasim": {
    "kapsam": "acik",
    "paylasilabilir_eser": 26,
    "disarida": 113,
    "disarida_neden": {"mevcut": 84, "kisisel": 12, "belirsiz": 17},
    "not": "Bu klasör yerel tam metinleri (cleaned/, sources/, index/) içerir; ham petek klasörünü paylaşmayın. Paylaşmak için: python scripts/tasinabilir_paket.py --kapsam acik"
  }
  ```

  Sayılar dinamik: `paylasilabilir_eser = counts["books"]` (paketteki acik eser sayısı), `disarida = len(haric)`,
  `disarida_neden` = paylaşım dışı kayıtların `kullanim` kırılımı (`mevcut`, `kisisel`, `belirsiz`, tanımsızlar
  `bilinmeyen` / ham değer). `notes` satırı: `paylaşım dışı: 113 eser (84 mevcut [lisans doğrulanmadı] + 12 kisisel +
  17 belirsiz) paylaşılan pakete (manifest, space_map, SPACE_GUIDE, README, toc.jsonl, entity_index.tsv) alınmadı;
  yalnız kullanım koşulu 'acik' eserler paylaşılabilir. Kişisel/belirsiz eserler yerel aramada kalır (silinmez); yerel
  indeksler (index/vector, index/lexical.sqlite, index/fact_cards) değiştirilmedi. Ham petek klasörü tam metinleri
  (cleaned/, sources/, index/) içerir — paylaşmak için: python scripts/tasinabilir_paket.py --kapsam acik`.
- **`kimlikler.json` yok/bozuk/boş:** kısıt uygulanamaz → eski davranış (tüm yerel eserler pakette) + stdout uyarısı
  (`uyarı: kimlikler.json yok → paylaşım filtresi uygulanamadı; …`) + notes uyarısı; `manifest.paylasim.kapsam =
  "filtre-yok"`, `disarida = 0`, `not` içinde uyarı + ham petek uyarısı. Bu durumda paket paylaşıma hazır değildir.
- **Tüm eserler acik ise:** `disarida = 0`, `disarida_neden = {}`, notes'ta `paylaşım filtresi: … tüm eserler kullanım
  koşulu 'acik'`.

**Gerçek petek sayıları (salt okuma, `D:\kovan\spaces\aero-control\kimlikler.json`):**
`acik 26 · mevcut 84 · kisisel 12 · belirsiz 17 = 139`. Gerçek petekte `space_pack` koordinatörce koşulunca beklenen:
`counts.books = 26`, `counts.chunks = 19.612`, `kinds` yalnız acik 26 eserin türleri, `paylasim = {"kapsam": "acik",
"paylasilabilir_eser": 26, "disarida": 113, "disarida_neden": {"mevcut": 84, "kisisel": 12, "belirsiz": 17}, ...}`,
`local_counts.books = 139`, `local_counts.chunks = 87.241`. **Bu sayılar bu dalda gerçek petekte koşularak değil,
`kimlikler.json` salt okunarak ve koordinatörün bildirdiği güncel toplamlar (139 / 87.241) esas alınarak yazıldı;
gerçek petekte koşu koordinatörün işidir.** `space_pack` bu dalda `D:\kovan\spaces`'e karşı çalıştırılmadı.

**Testler (`tests/test_pack_v2.py`, 20 test OK):** `PackPaylasimDisi` yenilendi:
`test_yalniz_acik_pakete_girer_digerleri_cikar_yerel_index_korunur` (4 tür: acik×3, mevcut, belirsiz, kisisel →
counts 3 eser/4 chunk/2 varlık/1 ilişki/0 tablo…; mevcut/tablo-x dahil paylaşım dışı slug'lar manifest/space_map/
SPACE_GUIDE/README/toc/entity_index metinlerinde YOK; `local_counts` 6 eser/7 chunk; `paylasim` bloğu ve notes;
toc yalnız acik; lexical.sqlite tüm 6 eseri taşır; yerel indeks dosyaları bayt bayt aynı),
`test_tanimli_olmayan_kullanim_da_paylasim_disi` (boş/tanımsız kullanim → dışarıda + neden sayımı; `ACIK` büyük harf →
acik), `test_tum_eserler_aciksa_paylasim_bloku_sifir_disarida`,
`test_kimlikler_yoksa_eski_davranis_hepsi_pakette_uyari_ve_not`, `test_bozuk_kimlikler_uyari_kisit_yok`,
`test_bos_kimlikler_uyari_kisit_yok`. Doküman: `docs/space_paketi.md` §8 "Paylaşım filtresi".

## C. GitHub Linux testleri

**CI yapılandırması (`.github/workflows/ci.yml`):** iki iş — `kurulum-cozumleme` (requirements satır denetimi + boş
sanal ortamda `uv pip install --dry-run ... --index-strategy unsafe-best-match -r requirements.txt`) ve `testler`
(ubuntu-latest, Python 3.11, ffmpeg, requirements'ın torch'u CPU'ya sed'lenmiş hali, `uv pip install --index-strategy
unsafe-best-match`, `python -m unittest discover -s tests -v`; env: `PYTHONIOENCODING=utf-8`, `KOVAN_DEVICE=cpu`,
`KOVAN_MSOFFICE_COM=0`).

**Yöntem:** Docker `python:3.11-slim` konteynerinde CI "testler" işi taklit edildi: apt ffmpeg, `pip install uv`,
`sed -e 's#whl/cu126#whl/cpu#' -e 's#torch==2.7.1+cu126#torch==2.7.1+cpu#' requirements.txt`, `uv venv`, `uv pip install
--index-strategy unsafe-best-match -r ...`, `python -m unittest discover -s tests -v`. Host'ta hazırlanan
`linux_ci.sh` konteynere `-v ...:/tmp/linux_ci.sh:ro` ile bağlandı; depo kopyası (`snapshot`, base `604ea59`) `/w`'ye
rw mount edildi. İlk koşu **düzeltme öncesi** kopyada yapıldı; ikinci koşu düzeltmelerden sonraki kopyada.

### C.1 İlk (düzeltme öncesi) Linux koşusu — kırılanlar

Kurulum: ffmpeg OK, `uv 0.14.0`, `uv pip install` rc=0. Test: **`Ran 1002 tests in 54.667s` → `FAILED (failures=6,
skipped=21)`**. Kırılan 6 vaka (4 dosya):

1. **`test_ms_office_com.BirimTestleri.test_bilinmeyen_tur_ve_kapali_donustur_hata`**
   `AssertionError: 'kaynak dosya yok' not found in 'ms-office-com kapalı veya Windows değil'` — `donustur()` önce
   `komut_acik()` kapısına bakıyor; Linux'ta (veya `KOVAN_MSOFFICE_COM=0` iken) `kaynak dosya yok` denetimine hiç
   gelinmiyor. Test unit sınıfında (COM çağırmaz) ama COM açık + Windows varsayımı taşıyordu.
2. **`test_ms_office_com.BirimTestleri.test_sahte_ole_akis_yoksa_hizli_hata_office_baslamaz`** (`sahte.doc`, `sahte.xls`,
   `sahte.ppt`) — aynı neden: OLE ön kontrolü `komut_acik()` arkasında; Linux'ta `'geçersiz eski Office dosyası' not
   found in 'ms-office-com kapalı veya Windows değil'`.
3. **`test_ram_limit.RamLimitTests.test_bekci_thread`** — `AssertionError: unexpectedly None` (`kp._RAM_BEKCI["thread"]`).
   Neden: `tests/test_marker_dilimli.py` modül import'unda `os.environ.setdefault("KOVAN_RAM_LIMIT_BEKCI", "0")` yapıyor;
   `unittest discover` tüm modülleri testlerden önce import ettiği için bu değişken tüm süreçte "0" kalıyor ve
   `ram_bekci_baslat` erken dönüyor. Bu bir test izolasyonu hatasıdır (yalnız Linux'a özel değil; Windows'ta tam
   discover'da da ortamda değişken yoksa kırılgan).
4. **`test_vektor_meta.TestChunkBook.test_chunk_book_gercek_cleaned_salt_okunur`** — `GERCEK_CLEANED =
   D:/kovan/spaces/aero-control/cleaned` Linux'ta yok → sentetik dal. Sentetik dal `[(1, "a"*1300), (2, "b"*700),
   (3, "c"*400)]` üretip `_norm_ws(chunk'lar) == _norm_ws(sayfalar)` bekliyordu; `"a"*1300 > MAX_CHARS=1200` zorunlu
   karakter bölünmesiyle 1200+100'e ayrılıp `"\n\n"` ile birleştiriliyor → normalize edilince araya bir boşluk
   giriyor. Gerçek cleaned dalı bu durumu zaten toleranslı işliyordu (uzun boşluksuz dizi kuralı); sentetik dal
   bu kurala getirildi.

Kalan 21 skip ortam-dışı (Windows'a özel: Office COM, Job Object, PowerShell/7z, `os.name == "nt"` vb.) — ayrıntı C.3.

### C.2 Düzeltmeler

| Dosya | Değişiklik |
|---|---|
| `tests/test_ms_office_com.py` | `test_bilinmeyen_tur_ve_kapali_donustur_hata`: `kaynak dosya yok` alt denetimi `if ms_office_com.komut_acik():` koşuluna alındı ("desteklenmeyen tür" ve "kapalı" denetimleri her ortamda koşar). `test_sahte_ole_akis_yoksa_hizli_hata_office_baslamaz`: `komut_acik` `mock.patch.object(..., return_value=True)` ile yamalandı → OLE ön kontrolü Windows dışında/COM kapalıyken de sınanır, `subprocess.run` yine mock'lu, alt süreç çağrılmaz. Windows'ta COM açıkken davranış aynı. |
| `tests/test_ram_limit.py` | `test_bekci_thread`: `KOVAN_RAM_LIMIT_BEKCI="1"` `mock.patch.dict` ile açıkça verilir; `_RAM_BEKCI["thread"]` test öncesi sıfırlanır, `addCleanup` ile eski değere döner (test sırası/import sırası bağımsız). |
| `tests/test_vektor_meta.py` | `test_chunk_book_gercek_cleaned_salt_okunur` sentetik dalı: normalizasyon farkı varsa yalnız uzun boşluksuz dizi (> MAX_CHARS) varken boşluksuz karşılaştırma (`\s+` silinmiş) kabul edilir — gerçek cleaned dalındaki kuralın aynısı. Gerçek dal değişmedi. |
| `.gitattributes` (yeni, kök) | `*.bat text eol=crlf` — `templates/tasinabilir/BASLAT.bat` depoda LF saklanıyordu; Windows'ta `core.autocrlf=true` ile CRLF checkout edildiği için yerelde test geçiyor, **GitHub Linux checkout'unda** `test_tasinabilir_paket.TestSablonlar.test_baslat_bat_icerik_ve_crlf` kırılıyordu (bkz. C.3b). Q1'in dosyalarına dokunulmadı. |

Windows'ta etkilenen hedefli koşular: `tests.test_ms_office_com`, `tests.test_ram_limit`, `tests.test_vektor_meta`
(bkz. C.4). `scripts/` altında Linux uyumu için kod değişikliği gerekmedi (bulguların hepsi test/checkout kaynaklıydı).

### C.3 İkinci (düzeltme sonrası) Linux koşusu

Düzeltmelerden sonraki depo kopyası (`snapshot2`) ile aynı komut:

- **Kurulum:** ffmpeg OK, `uv 0.14.0`, requirements-cpu `uv pip install` **rc=0**.
- **Kırılan test:** yok (`--- kirilan testler ---` boş).
- **Sonuç:** **`Ran 1021 tests in 114.060s` → `OK (skipped=21)`** (TEST_RC=0). Test sayısı 1002 → 1021: eklenen
  19 test (cevap hattı 11 + ret kalite 5 + pack v2 3 yeni/ek senaryo).

**Atlanan 21 test (tamamı ortam-dışı, kod hatası değil):** `7z.exe yok` (3: `test_entegrasyon`, `test_grinder`),
`PyMuPDF (fitz/pymupdf) yok` (`test_marker_dilimli.YapiCikarimTest`, 9 test), `tiny model indirilemedi (ağ yok /
HF offline)` (`test_medya.GercekSmokeTestleri`, 1), `ms-office-com bu ortamda kapalı` (`test_ms_office_com` 2 birim +
4 gerçek COM testi), `sert limit (Job Object) yalnız Windows` (`test_ram_limit`, 1), `git yok veya git init/commit
başarısız` (`test_repo`, 1 — konteynerde git kurulu değil).

**Not (CRLF):** `snapshot2` Windows çalışma ağacından kopyalandığı için dosyalar CRLF taşıyordu; bu yüzden
`kurulum-cozumleme` işinin `grep -qx` satır denetimi konteynerde "YOK" dedi. Git deposunda (`git show HEAD:requirements.txt`)
satırlar LF'dir; GitHub checkout'unda LF gelir ve `grep -qx -- '--extra-index-url https://download.pytorch.org/whl/cu126'`
ile `grep -qx 'torch==2.7.1+cu126'` geçer (C.3b'de LF checkout taklidinde doğrulandı: `satir1 OK`, `satir2 OK`).
`uv pip install --dry-run --python /tmp/venv/bin/python --index-strategy unsafe-best-match -r requirements.txt`
(cu126, indirme yok) **rc=0**.

### C.3b GitHub checkout taklidi (LF) — yeni bulgu: BASLAT.bat CRLF ve `.gitattributes`

CRLF kopya (snapshot2) bir hatayı **maskeliyordu**: GitHub'daki gibi LF checkout edilen depo kopyasıyla (git arşivi
LF'ye çevrilip `.gitattributes` etkisi uygulanarak hazırlanan `snapshot_lf`) aynı konteyner koşusunda
**1 yeni kırılma** çıktı:

```
FAIL: test_baslat_bat_icerik_ve_crlf (test_tasinabilir_paket.TestSablonlar)
AssertionError: b'\r\n' not found in b'@echo off\nchcp 65001 >nul\n...' : BASLAT.bat CRLF satır sonu içermeli
```

**Neden:** `git ls-files --eol templates/tasinabilir/BASLAT.bat` → `i/lf w/crlf`: dosya depoda LF saklanıyor. Windows
çalışma ağacında `core.autocrlf=true` olduğu için CRLF checkout ediliyor ve test Windows'ta geçiyor; GitHub Linux
checkout'unda LF geliyor ve `test_baslat_bat_icerik_ve_crlf` (dosyanın yalnız CRLF olmasını bekliyor) kırılıyor.
Q1'in dosyalarına (`templates/tasinabilir/*`, `tests/test_tasinabilir_paket.py`) **dokunulmadı**; bunun yerine kök
`.gitattributes` eklendi:

```
*.bat text eol=crlf
```

Depoda LF saklanır, **her platformda checkout'ta CRLF yazılır** (Git `eol=crlf` kuralı). Doğrulama:
`git -c core.autocrlf=false clone --branch duzeltme-denetim ...` → `BASLAT.bat` 40 CR / 40 LF, yalnız CRLF (`\n`
kalmamış); `git status` temiz.

**Son LF checkout koşusu (`snapshot_lf2`, `.gitattributes` sonrası, GitHub'daki gibi LF + BASLAT.bat CRLF):**

- `kurulum-cozumleme`: `satir1 OK`, `satir2 OK`, `uv pip install --dry-run` (cu126) **rc=0**
- requirements-cpu `uv pip install` **rc=0**
- `python -m unittest discover -s tests -v` → **`Ran 1021 tests in 70.477s` → `OK (skipped=21)`**, kırılan test yok.

Atlanan 21 test C.3'teki ortam-dışı listeyle aynı (7z.exe yok 3, PyMuPDF yok 9, tiny model/HF offline 1, ms-office-com
kapalı 6, Job Object Windows-only 1, git yok 1).

### C.4 Windows'ta hedefli koşular (D:/kovan/.venv, Python 3.11)

| Komut | Sonuç |
|---|---|
| `python -m unittest tests.test_cevap_hatti tests.test_ret_kalite tests.test_esik_kalibrasyon` | **Ran 112 tests — OK** (hybrid_ask'a `görünse de`/`sanılsa da` karşıtlıkları eklenip test_ret_kalite genişletildikten sonra `tests.test_ret_kalite tests.test_cevap_hatti`: **Ran 91 tests — OK**) |
| `python -m unittest tests.test_pack_v2` | **Ran 20 tests — OK** |
| `python -m unittest tests.test_paket_modu tests.test_sinav` | **Ran 52 tests — OK** |
| `python -m unittest tests.test_ram_limit` | **Ran 6 tests — OK** |
| `python -m unittest tests.test_ms_office_com tests.test_ram_limit tests.test_vektor_meta` | `test_ram_limit` ilk denemede `addCleanup(setattr, dict)` hatasıyla 1 ERROR verdi (düzeltildi); ms_office_com + vektor_meta (gerçek cleaned dalı: 139 eser / 87.300 chunk / 0 >1200) OK; düzeltme sonrası `test_ram_limit` 6/6 OK |
| Tam `discover -s tests` (Windows) | Koordinatörde koşulacak (bu ajan tam discover'ı Windows'ta koşmadı). |

### C.5 CI yaml değişiklikleri ve kalan riskler

- `ci.yml`: **değişiklik gerekmedi** — kurulum adımları (ffmpeg, uv, requirements-cpu sed, `--index-strategy
  unsafe-best-match`) ve `unittest discover -s tests -v` konteynerde birebir çalıştı; `kurulum-cozumleme` dry-run
  rc=0 (C.3). (Yorum satırındaki "uzaktan koşulmadı" notu tarihseldir.) **Gerçek GitHub koşusu 25 Aralık 2026'da `44cd49f` için yapıldı: `kurulum-cozumleme` 12 sn ve `testler` 1 dk 18 sn — ikisi de `succeeded`** (yalnız Node.js 20 kullanım dışı bırakma uyarıları).
- **Kalan riskler:** (1) Gerçek GitHub Actions koşusu (ubuntu-latest + setup-python + setup-uv) bu konteyner
  taklidinden farklı olarak `kurulum-cozumleme` işini de ağ üzerinden çözer; dry-run adımı PyTorch cu126 ek
  kanalına erişime bağlıdır (C.3'te ağ üzerinden denendi). (2) `python:3.11-slim` Debian tabanlıdır; ubuntu-latest
  ile sistem paketleri birebir aynı değildir (ffmpeg sürümü vb.) — testler ortam-dışı araçları skip eder.
  (3) `tests/test_marker_dilimli.py`'nin import sırasında `KOVAN_RAM_LIMIT_BEKCI=0` koyması süreç genelinde etkili
  olmaya devam ediyor (bu ajan yalnız `test_ram_limit` tarafını dayanıklı yaptı; marker_dilimli dosyasına
  dokunulmadı). (4) Windows'ta tam `discover -s tests` bu ajan tarafından koşulmadı; hedefli koşular yeşil.
  (5) `.gitattributes` yalnız `*.bat` içindir; Q1 kendi dalında BASLAT.bat'ı farklı bir yolla (ör. üretimde CRLF
  yazdırma) düzeltirse bu kural zararsız kalır (checkout yine CRLF olur).

## Dosya listesi (Q2)

- `scripts/ask_kovan.py` — atıf listesi/geçerlilik yardımcıları, `UYARI_ATIF_YOK`, `etiket_kur`, `run_one`/`--eval` uyumu.
- `scripts/hybrid_ask.py` — atıf + bağlam duyarlı `ret_mi`, `_native_uret` (atıfsız uyarı, `gecerli`, ret çağrısı).
- `scripts/space_pack.py` — yalnız `acik` paylaşım filtresi, `paylasim_plani`, manifest `paylasim` bloğu, notes.
- `.gitattributes` (yeni) — `*.bat text eol=crlf` (BASLAT.bat Linux checkout'ta CRLF; Q1 dosyalarına dokunulmadı).
- `tests/test_cevap_hatti.py`, `tests/test_ret_kalite.py`, `tests/test_esik_kalibrasyon.py` (2 satır), `tests/test_pack_v2.py`,
  `tests/test_ms_office_com.py`, `tests/test_ram_limit.py`, `tests/test_vektor_meta.py`.
- `docs/cevap_hatti.md`, `docs/space_paketi.md` (§8), `docs/duzeltme_denetim_2026-12-24.md` (bu dosya).
- `.github/workflows/ci.yml` — değişmedi.

## Dalga 5 teyidi (2026-12-24 akşam, Ajan 5)

Q2 `ret_mi` bağlam düzeltmesi canlı ölçümde doğrulandı (`docs/olcum.md` §12):

- **Sınav s046** (SLAM outlier; Dalga 4'te `KOVAN-ret` yanlış ret): Dalga 5'te `KOVAN-native` (1. tur;
  `ret=False`, kaynak ✓, sadakat 4/5). Cevaplanabilir 50 soruda `KOVAN-ret` **0** (Dalga 4: 1).
- **Gerileme ac002** (Dalga 4'te `KOVAN-ret` yanlış ret): Dalga 5'te `KOVAN-native · 2. tur` (ret=False;
  arama 1,5 sn · üretim 36,7 sn · toplam 48,1 sn). Gerileme 30/30 `KOVAN-native`, 0 ret/HATA/geçersiz atıf.
- Yeni atıfsız-cevap uyarısı (`UYARI: cevapta kaynak atfı yok ([K#]/[G#] bulunamadı)`) sınavda 0 cevabı etkiledi
  (50/50 native cevapta `[K#]`/`[G#]` var; `uyarili_sayisi` 0); gerilemede uyarı 0.
- Ölçüm: sınav seti 75 → doğru kaynak 44/50 (0,88) · sadakat 0,858 (0-5: 4,29; 50/50) · doğru ret 25/25 ·
  `HATA-LLM` 0/75 · uydurma 0 · geçersiz atıf 0. Kalibrasyon yine örtüştü → 0,33 korundu. Veri: OCR5
  (`_all` 87.953; paylaşım 26 kitap / 19.752 chunk).
- **Test (koordinatör, main `7a07d84`):** Windows tam suite `Ran 1035 tests in 703.1s` → **OK (skipped=1)**
  (`k14_tests.log`) — Q2 dalındaki 1021 (Linux konteyneri) + Q1'in +14 testi; Linux CI konteyneri 1021 OK /
  21 skip olarak duruyor (Q1 birleşmeden önceki anlık görüntü).


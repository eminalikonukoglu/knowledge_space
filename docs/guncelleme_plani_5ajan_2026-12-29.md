# KOVAN Kaynak Toplama Motoru — "Her Şeyi Çek" Güncelleme Planı (5 Ajan)

> **Sürüm:** 1.0 (uygulama planı) · **Tarih:** 29 Aralık 2026 · **Durum:** Onay bekliyor — uygulamaya hazır
> **Taban commit:** `d996160` (runtime `main`; 5 ajanlı analiz sonrası ilk düzeltme dalgası)
> **Girdi belgeleri:** `analiz_5ajan/00_MASTER_RAPOR.md` + `ajan1…ajan5` raporları
> **Hedef sistem:** `C:\Users\108097\Desktop\KOVAN_2.0TEST\knowledge_space\runtime` + canlı petekler `D:\kovan\spaces\*`

---

## 0. Özet (bir bakışta)

**Kullanıcı kararı:** "Lisansı falan boşver, umursama; motor her şeyi çekebilmeli."

Bu plan, 5 ajanlı analizde bulunan "veri yararlanılamıyor" zincirini baştan sona açar:

| Ölçüt | Bugün (29 Ara 09:50) | Hedef |
|---|---|---|
| Kaynak adaptörü | 16 + Unpaywall; **varsayılan 9**, P1'ler `--kaynak` ister, `hepsi` 14/16 | **21 adaptör** (16 + 5 yeni: OAPEN/DOAB, Wikisource, Figshare, Dryad, OSF) + Unpaywall; **varsayılan = tümü (21)**; `hepsi` = 21 |
| Panel Collecting kaynakları | 11 (OpenAlex anahtarıyla 12) | **17–19** (CLI'nin anahtarsız tüm adaptörleri + anahtarlılar; bioRxiv/HathiTrust özel) |
| Lisans nedeniyle indirilmeyen aday | `belirsiz` hiç inmez; `--yalniz-acik` kişiseli keser | **0** (lisans yalnız bilgi etiketi; tek engel kara liste + güvenlik) |
| Çekilebilen dosya türü | PDF/EPUB/TXT/XML + ofis/medya (indirme tarafı sınırlı) | Aynı + **toplu ithalat**: DOI/arXiv/URL listesi, BibTeX/RIS/CSV, tek URL, yerel klasör |
| Graf + kart kapsamı | 212/334 eser (H18: `kisisel`/`belirsiz` atlanıyor) | **334/334** |
| Paket / korpus / gezgin kapsamı | 128/334 (yalnız `acik`) | **334/334** (varsayılan `kapsam=tum`; `acik` isteğe bağlı) |
| Cevap hattı kapsamı | 212/334 (`mevcut` girer, `kisisel`/`belirsiz` girmez) | **334/334** |
| Bölüm başlığı (TOC) olmayan kitap | 57/128 (ayırma sonrası yeniden ölçülecek) | ≤ %5 |
| Sayfa işareti olmayan chunk | 207 (5 kitap) | 0 |
| Graf→kart eksik varlık adı | 65 ad (78 satır) — kart kapısı grafı görmüyor | 0 (graf imzası) |
| Convert zaman aşımı | 169 PDF'te 2×3 saat kesme | Parçalı convert: kesme yok |
| Eval | 3 set de eski aero eserleri (difüzyon 0 soru); eşik 0,33 (23 Ara) | 3 petek için ayrı set (≥75 soru) + yeni kalibrasyon |
| Test | 1378 test (1 skip) | ~1420+ test, tam suite yeşil + canlı smoke |
| 6 "elle" onaylı liste kaydı | 6 açık | Erişilebilenler indirilmiş, kalanlar gerekçeli |

**Değişmeyen tek sınır:** Kara listedeki gölge/korsan kütüphane alan adları (`kara_liste.py`), DRM, ödeme duvarı ve captcha aşma plana **dahil değildir** ve bu planla koda dokunulmaz. "Her şey" = yasal/erişilebilir kaynaklardan HTTPS ile çekilebilen her içerik; lisans etiketi bilgi amaçlı kalır.

**Süre:** 5 ajan paralel, ~3,5–4 iş günü (Dalga 0: 0,5 gün → Dalga A: 1,5 gün → Dalga B: 1 gün → Dalga C: 1 gün).

---

## 1. Amaç, kapsam, değişmezler

### 1.1 Amaç
Tek komutla (`kaynak_topla.py topla "<konu>" --indir` veya panel "Kaynak Toplama") ve toplu ithalatla, **planda adı geçen tüm yasal kaynaklardan** (21 adaptör + Unpaywall) adayları bulmak, **lisans etiketine bakmadan** indirmek, doğrulamak, `gelen/` → `inbox/` → `grind` → `vector/lexical/graph/cards/pack` → `korpus/taşınabilir paket` → `cevap hattı` zincirinin tamamına sokmak; panel ile CLI arasındaki kaynak kapsamı farkını sıfırlamak.

### 1.2 Kapsam içi
- Lisans/kullanım etiketinin **hiçbir aşamada engel olmaması** (indirme, doğrulama, convert, vektör, graf, kart, paket, korpus, cevap).
- Eksik 5 adaptörün yazılması ve tüm adaptörlerin varsayılan olması.
- Panel Collecting'in CLI motoruyla aynı kaynak kapsamına gelmesi + panelde "Kaynak Toplama" sekmesi/API'si.
- Toplu ithalat (DOI/arXiv/ID/URL listesi, BibTeX/RIS/CSV, tek URL, yerel klasör).
- Öğütme/çıkarım kalite düzeltmeleri: kart kapısı graf imzası, TOC/sayfa onarımı, convert parçalama, graf hata oranı, ontoloji/persona.
- Kapsam birleştirme, eval setlerinin 3 peteğe yayılması, eşik kalibrasyonu, taşınabilir paket v7, doküman tazeleme.
- Veri göçü: mevcut 334 eserin tamamının graf/kart/paket/korpus/cevap kapsamına alınması.

### 1.3 Kapsam dışı (değişmez sınır)
- Gölge/korsan kütüphaneler (Anna's Archive, LibGen, Sci-Hub, Z-Library vb.) ve bunlara ait ayna/istemciler — `kara_liste.py` aynen kalır; adaptör eklenmez.
- DRM kırma (`drm_temiz.py` yalnız DRM'li dosyayı reddeder, açmaz), ödeme duvarı/abonelik aşma, captcha/bot-check kırma, sahte oturum/çerez kullanımı.
- Yalnız abonelikli/43 kapalı içerik otomatik indirilmez (kaynak yoksa "erişilemedi" raporlanır; kullanıcı kendi yasal kopyasını `inbox/`a atarsa işlenir).

### 1.4 Değişmez ilkeler
1. **Geriye uyumluluk bir bayrakla korunur:** eski "yalnız açık lisans" davranışı `--yalniz-acik` / `--kapsam acik` / `KOVAN_H18=1` / `KOVAN_CEVAP_KAPSAM=acik-only` ile isteğe bağlı kalır; **varsayılan yeni davranıştır**.
2. **Güvenlik aynen sürer:** HTTPS zorunlu, host kapısı, boyut sınırı, atomik yazım, `_red` karantinası, `kara_liste` her URL'de (yönlendirme sonrası dahil).
3. **Kanıt > iddia:** her değişiklik testle; her adaptör canlı smoke (opt-in) ile `planned` → `active`.
4. **Veri geri alınabilir:** Dalga C veri göçünden önce `D:\kovan\_bak\20261229_guncelleme_oncesi` tam yedeği.
5. **Tek yazar kuralı:** §8 dosya sahipliği; çakışan dosyada yalnız sahibi yazar.
6. **Doküman kodla aynı commit'te:** davranış değişikliği dokümansız commit edilmez.

---

## 2. Karar kayıtları (D27–D38)

| # | Karar | Gerekçe |
|---|---|---|
| **D27** | **Lisans bilgi amaçlı:** `kosul`, `kullanim`, `hukuki_durum`, `lisans.*` alanları yalnız rapor/arayüz etiketi; hiçbir aşamada indirme/işleme/paket/cevap engeli değil. | Kullanıcı kararı; analizde 206/334 eser lisans nedeniyle dışarıdaydı. |
| **D28** | **Kapsam varsayılanı `tum`:** `space_pack`, `korpus_paketi`, `tasinabilir_paket`, `space_explore`, `hybrid_ask/ask_kovan` tüm eserleri kapsar; `acik` kapsamı isteğe bağlı filtre olarak korunur. | 128/334 paket, 212/334 cevap kapsamı sorununu kapatır. |
| **D29** | **Varsayılan kaynak listesi = 21 adaptörün tamamı + Unpaywall.** P0/P1 yalnız öncelik sırasıdır; `ozel` adaptörler (bioRxiv tarih, HathiTrust kimlik) parametre yoksa ağa çıkmadan ipucu döner. | `hepsi` 14/16, varsayılan 9/16 kapsam kaybı. |
| **D30** | **5 yeni adaptör:** OAPEN/DOAB, Wikisource, Figshare, Dryad, OSF. Katalogda `planned` → canlı doğrulama sonrası `active`. | Plan §0/§4.4'te var, kodda yoktu. |
| **D31** | **Tek motor:** Panel Collecting, CLI adaptörlerini `toplama_kopru` genel köprüsüyle kullanır; panelde "Kaynak Toplama" sekmesi + `/api/kaynak_toplama` CLI işlerini sürer. | İki kopuk hat (A1-B14 / A2-B1). |
| **D32** | **Toplu ithalat:** DOI / arXiv ID / düz URL listesi, BibTeX/RIS/CSV, tek URL ve yerel klasör → aynı `gelen/` + `grind` hattı. | "Her şeyi çekebilmeli": kullanıcının elindeki listeler de motora girer. |
| **D33** | **H18 ve cevap kapsam filtreleri kaldırılır** (`batch_extract`, `graf_norm`, `build_fact_cards`, `ask_kovan`): graf/kart/cevap 334/334. | `kisisel`/`belirsiz` eserler indekste olmasına rağmen graf/LLM/cevap dışıydı. |
| **D34** | **Kart kapısı graf imzasına bakar** (`cards.meta.json` içinde `graph_sig`); graf değişince kartlar tazelenir. | Tur 12/13'te 65 varlık adı kartlarda eksik kaldı. |
| **D35** | **Hedef petek:** panel Collecting'de petek seçimi (varsayılan: panelin açık peteği); D2 ("her konu = izole petek") korunur. | "Difüzyon" işi aero-control'e dolmuştu; ayirma sonrası da panel seçimi yok. |
| **D36** | **Eval her petek için ayrı:** aero-control, difuzyon-modelleri, gizli-latent-iletisim için sınav + ayar seti; eşik her petek için yeni veriyle kalibre. | Eval setleri difüzyonu hiç test etmiyordu; eşik 0,33 eski veriden. |
| **D37** | **Convert parçalı + aşama rc'si:** `--convert-parca N`, parça sonunda checkpoint, süre aşımında kalan sonraki tur; `kovan_grind` aşama hatasında rc≠0; `otonom` yalnız başarısız aşamayı yeniden dener. | 2×10.800 sn convert kesmesi (gece 14,5 saat). |
| **D38** | **Yayın:** tam suite (~1420+) yeşil + canlı smoke (≥12 kaynak) + veri doğrulama raporu + doküman tazeleme; ajan başına commit, lead merge. | Kanıtsız "bitti" yok. |

---

## 3. Sözleşme değişiklikleri (kod seviyesinde, ajanlar bunlara göre yazar)

### S-1 — Lisans kapısı kaldırma (D27)
- `kaynak_toplama/politika.py`
  - `_indirme_nedeni(kayit, kisisel_dahil=True)`: yalnız `hukuki_durum == "politika_disi"` → `"politika-disi-alan-adi"`; diğer her durum → `None` (**lisans nedeniyle ret yok**). `--yalniz-acik` verilmişse eski `_INMESIZ_HUKUKI` tablosu kullanılır (isteğe bağlı mod).
  - `paylasim_uygun(kayit)` / `graf_llm_uygun(kayit)`: yalnız `politika_disi` değilse `True`.
  - `onay_uygula`: `acik` onayında kanıt URL zorunluluğu kaldırılır (etiket bilgi); `onay` alanı yine yazılır.
- `kaynak_toplama/akis.py`: indirme döngüsü `politika.indirilebilir_mi(k, kisisel_dahil=not yalniz_acik)`; varsayılan `yalniz_acik=False` → **tüm adaylar iner**; `belirsiz`/`kisisel` için "lisans-bilinmiyor/lisans-kisitli" reddi oluşmaz.
- `kaynak_topla.py`: `--yalniz-acik` bayrağı kalır (açıklaması "eski davranış: yalnız acik/kisisel iner, belirsiz inmez"); yeni `--kapsam-siniri yok` gereksiz (varsayılan yok).
- `mcp_araclari.py`: `kaynak_topla` varsayılanı lisans engeli olmadan indirir.
- `toplama.py` (Collecting): `indir()` seçimi zaten lisanstan bağımsız (`durum in ("aday","elle")`) — **değişmez**; `kullanim` etiketi yazılmaya devam eder; panel "uygun" = `durum == "aday"`.
- `ask_kovan.py`: `KULLANIM_DISI` boş; `KOVAN_CEVAP_KAPSAM=acik-only` ile eski davranış.
- `batch_extract.py` / `graf_norm.py` / `build_fact_cards.py`: `KAYNAK_DISI_KULLANIMLAR = frozenset()`; `KOVAN_H18=1` eski.
- `space_pack.py` / `korpus_paketi.py`: `kapsam` parametresi `tum|acik`, **varsayılan `tum`**; `--kapsam acik` eski.

**Test etkisi (güncellenecek beklentiler):** `test_kaynak_politika.py` (L5/L8/L12/L13 indirilebilirlik), `test_kaynak_akis.py` (belirsiz indirilir), `test_kaynak_indir.py`, `test_kaynak_mcp.py`, `test_batch_extract.py` (H18), `test_graf_norm.py`, `test_fact_cards.py`, `test_cevap_hatti.py` (KULLANIM_DISI), `test_pack_v2.py`/`test_korpus_paketi.py` (kapsam `tum`), `test_gizlilik.py` (dokunulmaz).

### S-2 — Varsayılan kaynaklar (D29)
- `kaynak_toplama/adaptorler/__init__.py`:
  - `P0_KAYNAKLAR` (9) ve `P1_KAYNAKLAR` (7 + 5 yeni) yalnız **öncelik** bilgisi olarak kalır.
  - `VARSAYILAN_KAYNAKLAR = list(ADAPTORLER)` → `adaptor_sec(None)` tüm adaptörler.
  - `"hepsi"` → tüm adaptörler (özel olanlar dahil; parametre yoksa adaptör kendi `hata`+`ipucu`'nu döndürür, ağa çıkmaz).
  - `adaptor_listesi()` `varsayilan: True` tümü.
- `kaynak_topla.py` `--kaynak` help: "varsayılan: tüm yasal adaptörler (21)".
- `docs/kaynak_toplama.md` §8.1 tablosu ve §4 güncellenir.

### S-3 — Kapsam sözleşmesi (D28)
- Tek yardımcı: `kapsam_uygun(kayit_veya_kullanim, kapsam: str)` → `tum` ise `True`; `acik` ise `kullanim == "acik"`.
- Manifest alanları: `paylasim.kapsam: "tum"`, `paylasilabilir_eser` yerine `kapsamdaki_eser`, `disarida: 0`; `local_counts` → `kapsam_sayaclari: {tum: {...}, acik: {...}}`.
- Tüm komutlar (space_explore books/toc/search/read/card/entity/stats, tasinabilir paket) aynı kapsamı kullanır; `--kapsam` seçeneği ortak.

### S-4 — Panel ↔ CLI köprüsü + API (D31)
- `toplama_kopru.py`: `_ek_adaptor_kaynaklari()` CLI `ADAPTORLER` ile eşit kapsam (bioRxiv/HathiTrust özel; OpenAlex özel).
- Test: `set(panel_kaynak_adi) ⊇ set(ADAPTORLER) - {"biorxiv","hathitrust"}`.
- Panel uçları: `GET /api/kaynak_toplama?islem=durum|kaynaklar|rapor&job=`, `POST /api/kaynak_toplama {islem: ara|topla|indir|devam|onayla|rapor, ...}` → `kaynak_toplama.akis` doğrudan çağrılır (subprocess yok); güvenlik: Host/Origin/Sec-Fetch-Site + gövde sınırı.
- İş klasörü: `D:\kovan\kaynak_toplama\isler` (varsayılan `kaynak_dir`); panel durumuna `kaynak_toplama: {son_is, durum, kaynaklar}` eklenir.

### S-5 — Toplu ithalat (D32)
- `kaynak_topla.py toplu <dosya> --tur doi|arxiv|url|bibtex|ris|csv [--indir] [--petek X] [--grind]`
- `kaynak_topla.py url <url> [--indir]` — tek URL (doğrudan PDF/EPUB/HTML/JATS/metin/belge).
- `kaynak_topla.py klasor <yol> [--petek X]` — yerel klasörü `inbox/`a kopyalar (tür sezgisi + grind).
- DOI çözümleme zinciri: Crossref → OpenAlex (anahtarlıysa) → DataCite → Unpaywall (`eposta` varsa) → Europe PMC/arXiv (ID eşleşmesi); her kaynak için `Kayit` + dosya adayları; indirme `GuvenliIndirici`.
- Çıktı: `sonuclar.jsonl` + `kaynak_kuyrugu.jsonl` + `gelen/`.

### S-6 — Kart kapısı graf imzası (D34)
- `index/fact_cards/cards.meta.json`: `{"graph_sig": {"entities_n", "edges_n", "sha1", "kaynak": [...]}, "uretim": ...}`.
- `build_fact_cards.py`: `--graph-sig zorla` / `--kontrol`; imza değişince `cards.jsonl` yeniden üretilir (inkremental değilse tam).
- `kovan_grind.py`: cards aşaması kapısı `md_sha1 + books + graph_sig` üçlüsüne bakar; "gerek yok" yalnız üçü aynıysa.
- Test: kısmi grafla kart → graf büyür → `cards` yeniden üretilir; 65 ad kaybolmaz.

### S-7 — Convert parçalama + aşama rc (D37)
- `kovan_grind.py`: `--convert-parca N` (varsayılan 40 PDF); her parça sonunda `grind_state`/`extract_state` kaydı; süre aşımında parça sonu kaydedilir, sonraki çağrı kalanla devam.
- Aşama sonucu: `_ok` bayrakları; herhangi bir aşama hata verdiyse süreç `rc=1` (mevcut `rc=0` davranışı `--allow-partial` ile eski).
- `otonom_isleyici.py`: `yarim_kalmis_mi()` hangi aşamaların `ok=False` olduğunu döndürür; `tek_tur` grind'a `--stages <kalan>` geçirir; `Toplama._otonom_komutlar` da `--stage-timeout` + `--stages` geçirir.

### S-8 — Hedef petek (D35)
- `Toplama(space=X)` panelde `petek` parametresiyle (`/api/toplama {"islem":"baslat", "petek":"difuzyon-modelleri", ...}`); `GET /api/petekler` → `[{slug, baslik, eser, acik}]`.
- `yeni_petek.py --ontology/--persona` şablonları; Collecting işi hedef peteğin `outputs/collecting/` altında arşivlenir; otonom işleyici hangi peteğin inbox'ına bakacağını `arastirma.json`'daki `petek` alanından alır.

### S-9 — Kaynak × lisans etiketleri (bilgi amaçlı, davranış değişmez)
- `lisans_coz` (plan L1–L14 uyumlu, `d996160`) korunur; yeni SPDX/OSI tanıyıcı korunur.
- `kimlikler.json`: `kullanim` alanı bilgi; kapsam kararı `kapsam` parametresinden gelir. `kimlik_uret.py --kosul-tablosu` yalnız etiket günceller.

---

## 4. Dalga planı

| Dalga | Süre | İçerik | Çıktı |
|---|---|---|---|
| **Dalga 0 — Sözleşme** | 0,5 gün | Lead + 5 ajan: S-1…S-9 onayı, test-etki listesi, dosya sahipliği, `KOVAN_*` bayrak isimleri; `_bak` yedek kontrolü | Bu belge + `analiz_5ajan/DALGA0_KARARLARI.md` |
| **Dalga A — Paralel geliştirme** | 1,5 gün | Ajan 1–5 kendi dosyalarında §5 iş paketlerini uygular; her ajan kendi hedefli testlerini yeşil yapar | Ajan başına 1+ commit |
| **Dalga B — Entegrasyon** | 1 gün | A5 hub: A1→A2 köprü testi, A3→A4 kapsam testi, E2E (topla → gelen → grind → pack → explore → sor), çapraz kırılmaların onarımı | Entegrasyon commit'i + E2E kanıtı |
| **Dalga C — Veri, eval, yayın** | 1 gün | `_bak` → veri göçü (3 petek tam kapsam) → `space_pack` → `korpus_paketi` → `tasinabilir v7` → kalibrasyon + sınav (3 petek) → README/docs → tam suite → final rapor + yayın | `UYGULAMA_SONUCU.md`, yeşil suite, güncel paketler |

**Kritik yol:** A1 (lisans kapısı + S-2) → A3 (H18 + graf/kart) → A4 (kapsam `tum`) → Dalga C veri göçü.
**Paralel başlayabilecekler:** A1-G1.3 (5 yeni adaptör), A1-G1.4 (toplu ithalat), A2-G2.5 (panel sekmesi), A3-G3.3 (convert parça), A4-G4.4 (eval setleri), A5-G5.3 (doküman).

---

## 5. 5 Ajan iş paketleri

> Ortak kurallar: Yalnız §8'deki sahip dosyalara yaz. Davranış değişikliğini testte açıkça yaz ve belgele. Canlı ağ çağrısı yalnız `venv\Scripts\python.exe` ile, `ara`/GET düzeyinde, makul bütçeyle. `kara_liste.py`, DRM, captcha, paywall kodlarına dokunma. Her ajan bitişte: (1) değişen dosyalar, (2) test komutu + çıktısı, (3) canlı doğrulama, (4) açık kalanlar.

### Ajan 1 — Kaynak Motoru Çekirdeği (CLI) · 1,5 gün · sahip: `kaynak_toplama/**`, `kaynak_topla.py`, `kaynak_katalog.json`, `templates/ajan/kaynak_ajani.md`, `test_kaynak_*`

**Hedef:** Tek komutla 21 adaptör + Unpaywall; lisans engeli yok; varsayılan tümü; toplu ithalat; filtre/tekilleştirme/dayanıklılık.

| ID | Görev | Dosya / fonksiyon | Test | Kabul |
|---|---|---|---|---|
| **G1.1** | Lisans kapısını kaldır (S-1) | `politika.py` `_indirme_nedeni`, `indirilebilir_mi`, `paylasim_uygun`, `graf_llm_uygun`, `onay_uygula`; `akis.py` indirme döngüsü; `--yalniz-acik` eski mod | `test_kaynak_politika.py` (L5/L8/L12/L13 indirilebilir=EvET), `test_kaynak_akis.py` (belirsiz iner), `test_kaynak_indir.py`, `test_kaynak_guvenlik.py` (kara liste hâlâ engel) | `indirilebilir_mi(belirsiz)` → `(True, None)`; `politika_disi` → `(False, "politika-disi-alan-adi")`; `--yalniz-acik` eski davranış |
| **G1.2** | Varsayılan = tümü (S-2) | `adaptorler/__init__.py` `VARSAYILAN_KAYNAKLAR`, `adaptor_sec`, `adaptor_listesi`; `kaynak_topla.py` help; `mcp_araclari.py`; `docs/kaynak_toplama.md` §8.1 | `test_kaynak_adaptorleri.py` RegistryTest, `test_kaynak_akis.py::test_kaynaklar_json`, `test_kaynak_mcp.py` | `adaptor_sec(None)` 21; `hepsi` 21; `kaynaklar --json` varsayilan=true 21 |
| **G1.3** | 5 yeni adaptör (D30) | Yeni: `adaptorler/oapen_doab.py`, `wikisource.py`, `figshare.py`, `dryad.py`, `osf.py`; `__init__.py` kayıt + `ALIASES` (oapen, doab, wikisource, ws, figshare, dryad, osf); `kaynak_katalog.json` `planned`→`active` + `son_dogrulama` + `api`/`tam_metin`/`lisans_notu` | Yeni `tests/test_kaynak_yeni_adaptorler.py` (fixture'lı 4+4+3+3+3 kalite kapısı), `test_kaynak_canli.py` genişletme (opt-in) | Her adaptör: `arama()` `AdaptorSonucu` döner; hata izolasyonu; canlı smoke ≥1 kayıt; offline testler OK |
| **G1.4** | Toplu ithalat (D32) | Yeni `kaynak_toplama/toplu.py`; `kaynak_topla.py` `toplu`, `url`, `klasor` alt komutları; `akis.py` `toplu_isle()` | Yeni `tests/test_kaynak_toplu.py` (DOI/arXiv/URL/BibTeX/RIS/CSV ayrıştırma + sahte getir ile çözümleme + gelen'e teslim) | `toplu list.csv --indir` → her satır için kayıt + dosya; bilinmeyen/bozuk satır atlanır + raporlanır |
| **G1.5** | Filtre / limit / tekilleştirme | `esle.filtrele` None-esnek (`--yil-esnek`, `--dil-esnek` veya varsayılan "None uygun"); `--tur` help 12 tür; `_sert_anahtarlar` + `temel._anahtar` + `_LISTE_ALANLAR` (gutenberg, googlebooks, ia, openlibrary, hathitrust, oclc, lccn, htid); `esle.puanla` `datetime.now().year`; `--toplam-limit`; `--json-tam`; `durum.json` `filtre_elenen` | `test_kaynak_esle.py`, `test_kaynak_akis.py::test_ara_filtreler`, `test_kaynak_adaptorleri.py` | Gutendex 2 farklı ID → 2 kayıt; `--yil 2020` yılı olmayan kaydı silmez (esnek mod); `--json-tam` tüm kayıtlar |
| **G1.6** | Dayanıklılık + sağlık | Adaptör başına toplam süre bütçesi (arxiv ≤30 sn, doaj ≤60, zenodo ≤40, datacite ≤25); 429 `Retry-After`; `onbellek.sqlite` `kaynak_saglik` (son_basari/son_hata/son_deneme); `kaynaklar --json` alanları | `test_kaynak_temel.py` (http retry), `test_kaynak_adaptorleri.py` (429 sayaç) | Sahte taşıma: 429→2. deneme→200; `kaynaklar --json` `saglik` alanı |
| **G1.7** | MCP + ajan talimatı | `mcp_araclari.py`: `kaynak_ara(zenginlestir, onbellek, dil, tur, min_atif, eposta)`, `kaynak_topla` lisans varsayılanı, `kaynak_kaynaklar` aracı; `templates/ajan/kaynak_ajani.md`: L1–L14 tablosu → "lisans bilgi etiketi; erişim/indirme engeli değil; tek engel kara liste" | `test_kaynak_mcp.py` | MCP `kaynak_ara` yeni parametreler; talimat güncel |

**Ajan 1 kabul ölçütü (bitti):** `kaynaklar --json` 21 adaptör (16 + 5), varsayılan 21; `topla "x" --indir --indirme-limiti 5` lisansı belirsiz/kişisel adayları da indirir; kara liste + HTTP engeli aynen; `test_kaynak_*` tamamı yeşil; canlı smoke'ta ≥12 anahtarsız adaptör OK veya anlamlı hata.
**Risk:** yeni adaptör uç noktaları değişken (fixture + opt-in canlı smoke; doğrulanmadan `active` yazılmaz); varsayılan 21 kaynak `ara` süresini uzatır (eşzamanlı havuz + bütçe).

---

### Ajan 2 — Panel Collecting, Köprü, Otonom, Hedef Petek, Toplu UI · 1,5 gün · sahip: `toplama.py`, `toplama_kopru.py`, `otonom_isleyici.py`, `kovan_panel.py`, `test_toplama*.py`, `test_otonom_isleyici.py`, `test_panel.py`

**Hedef:** Panel = CLI kapsamı; lisans engeli yok; hedef petek seçilebilir; "Kaynak Toplama" sekmesi; otonom sağlam; toplu ithalat uçları.

| ID | Görev | Dosya / fonksiyon | Test | Kabul |
|---|---|---|---|---|
| **G2.1** | Köprüyü tamamla (S-4) | `toplama_kopru.py`: `_ek_adaptor_kaynaklari()` → Archive, Open Library (IA zenginleştirmeli dosya), PubMed + anahtarlıysa CORE, Semantic Scholar, Google Books; OpenAlex özel; `_GetirIstemci.json` `timeout/deneme` kw'larını onurlandır | `test_toplama_kopru.py` (kapsam testi: panel kaynakları ⊇ CLI adaptörleri − {biorxiv, hathitrust}); `test_toplama.py` | Panel anahtarsız 16+/19 kaynak dener; kapsam testi yeşil |
| **G2.2** | Lisans kapısı yok + puanlama iyileştirme | `toplama.py`: `indir()` lisans tanımaz (koru, testle sabitle); `_puanla` alan çapası (konu başlığı + örnek anahtar kelimeler), özet 200→600, `puan>=2` + başlık/özet çapası kuralı, konu başına sonuç sınırı (varsayılan 15); `toplama.otonom` alanını kaldır → `otonom_isleyici` tek | `test_toplama.py` (lisanslı/lisanssız aday ikisi de iner; puanlama fixture'ları) | Belirsiz lisanslı aday "uygun" ve iner; konu dışı oranı ölçülebilir düşer (rapor) |
| **G2.3** | Hedef petek (D35) | `Toplama` iş kaydına `petek`; `kovan_panel.py` `/api/toplama baslat` `petek` parametresi + `GET /api/petekler`; `yeni_petek.py --ontology --persona`; otonom `aktif_sorgu` peteği | `test_panel.py` (yeni uç + seçim), `test_toplama.py` | Collecting işi seçilen peteğe yazar; `/api/petekler` listesi |
| **G2.4** | Otonom sağlamlaştırma (S-7) | `otonom_isleyici.py`: `yarim_kalmis_mi` → eksik aşama listesi; `tek_tur` grind'a `--stage-timeout` (mevcut) + `--stages <eksikler>`; `Toplama._otonom_komutlar` da `--stage-timeout` + `--stages`; panel kapanınca inbox uyarısı | `test_otonom_isleyici.py` (kısmi aşama sadece o aşamayı çalıştırır; komutlarda `--stages`), `test_toplama.py` | `KOVAN_OTONOM_GRIND_TIMEOUT` + parçalı convert; yarım tur 2. denemede sadece eksik aşama |
| **G2.5** | "Kaynak Toplama" sekmesi + API | `kovan_panel.py`: `GET/POST /api/kaynak_toplama` → `akis.ara/topla/indir/rapor/kaynaklar/durum`; HTML sekmesi (iş listesi, kaynak durumları, onay kuyruğu listesi); `GET /api/durum` inceltme (özet + `?detay=1`) | `test_panel.py` (uçlar, Host/Origin 403, gövde sınırı) | Panelden `topla` işi açılır, durum/rapor görünür |
| **G2.6** | Toplu ithalat uçları | `POST /api/kaynak_topla {islem:"toplu", tur, icerik}` → `toplu.toplu_isle`; `POST /api/yukle` dosya ile; ilerleme `durum()` | `test_panel.py`, `test_toplama_kopru.py` | Panelden DOI/URL listesi yükle → gelen → otonom tetik |
| **G2.7** | 6 "elle" kayıt + `kaynak_listesi.csv` | `pdf_bul_ve_indir.py` elle listesini doğrudan adres/UA ile yeniden dene (DTIC/NATO/Sutton/Kochenderfer/Leishman); başarısızlar `not` güncelle | `tests/test_indirici.py` (regresyon) | En az 2/6 indirildi veya gerekçe güncel |

**Ajan 2 kabul ölçütü:** Panel Collecting tek işte 16+ kaynak dener (log'da `denenen_sorgu/basarili_sorgu`); belirsiz lisanslı aday iner; hedef petek seçimi; `/api/kaynak_toplama` E2E; `test_toplama*`, `test_otonom_isleyici.py`, `test_panel.py` yeşil.
**Risk:** panel canlı süreç (yeniden başlatma gerekir — Dalga C'de); 19 kaynak × 40 sorgu yükü (KAYNAK_SURE 180 + paralel havuz; ağa nazik).

---

### Ajan 3 — Öğütme ve Çıkarım · 1,5 gün · sahip: `kovan_grind.py`, `metin_donustur.py`+`marker_*`+`ofis_donustur`+`docx_donustur`+`medya_donustur`+`gorsel_donustur`+`kod_donustur`+`repo_donustur`+`ms_office_com.py`, `batch_extract.py`, `graf_norm.py`, `build_fact_cards.py`, `build_vector_index.py`, `lexical_indeks.py`, `sembol_indeksi.py`, `meta_onar.py`, `gizlilik_tara.py`, `drm_temiz.py`, `tests/test_grinder.py`, `test_batch_extract.py`, `test_graf_norm.py`, `test_fact_cards.py`, `test_meta_onar.py`, `test_lexical_indeks.py`, `test_vektor_meta.py`, `test_metin.py`…

**Hedef:** 334/334 eser lisans filtresiz tam çıkarım; kart kapısı graf imzalı; TOC/sayfa tam; convert kesintisiz; graf hatası <%2.

| ID | Görev | Dosya / fonksiyon | Test | Kabul |
|---|---|---|---|---|
| **G3.1** | H18 filtrelerini kaldır (D33/S-1) | `batch_extract.py` `KAYNAK_DISI_KULLANIMLAR = frozenset()` (`KOVAN_H18=1` eski), `_kimlik_filtresi`; `graf_norm.py:282-307`; `build_fact_cards.py:72` | `test_batch_extract.py`, `test_graf_norm.py`, `test_fact_cards.py` (yeni: kisisel/belirsiz atlanmaz; KOVAN_H18=1 eski) | `kimlikler.json` `kisisel`/`belirsiz` eserler graf+kart'ta; 334/334 |
| **G3.2** | Kart kapısı graf imzası (D34/S-6) | `build_fact_cards.py` `cards.meta.json graph_sig`; `kovan_grind.py` cards kapısı; `--graph-sig zorla` | `test_fact_cards.py` (kısmi graf → graf büyür → kartlar yenilenir), `test_grinder.py` | 65 eksik ad 0; graf değişince cards "gerek yok" demez |
| **G3.3** | Convert parçalama + aşama rc (D37/S-7) | `kovan_grind.py` `--convert-parca N` (40), parça checkpoint, `--stages`, hata rc=1 (`--allow-partial` eski); `KOVAN_LLM_THINKING=disabled` belgele | `test_grinder.py` (parça: 3 PDF → 2 çağrı; timeout sonrası kalan), `test_marker_dilimli.py` | 169 PDF tek `--once` çağrısında timeout'suz; aşama hatası rc≠0 |
| **G3.4** | TOC + sayfa onarımı | `metin_donustur.py` `native_extract` başlık (font boyutu/numbered/ALL-CAPS); `_meta.json` `table_of_contents`/`page_stats` → `<!-- s.N -->`; `meta_onar.py --toc` modu | `test_metin.py`, `test_meta_onar.py` (yeni: TOC'li `_meta.json` → başlık; sayfa işaretleri) | TOC'suz kitap ≤%5; `p0=0` chunk 0 |
| **G3.5** | Ontoloji / persona (D35) | `ontology.yaml` şema esnekliği (petek bazlı `ontology` override, serbest tipler); `templates/ontology/` difuzyon + latent taslakları; `yeni_petek.py` şablonu | `test_grinder.py`/`test_kurulum.py` (ontology doğrulama) | `difuzyon-modelleri`/`gizli-latent-iletisim` kendi ontology/persona dosyalarıyla çalışır |
| **G3.6** | Graf kalite | `graph_bozuk.jsonl` 892 satır: arşivle + rapor; `batch_extract` retry (JSONDecodeError, boş yanıt, `stop_reason`), `kovan_llm.py` `stop_reason`; `extract_metrics` hata oranı | `test_batch_extract.py` (retry), `test_kovan_llm.py` | Hata oranı <%2; bozuk satır 0 (arşivde) |
| **G3.7** | Ölçek/katman/gizlilik | `build_vector_index.py` float16 + ANN iskeleti; görsel tasvir kimlik filtresinden **sonra** (belirsiz/kisisel eserlerde LLM tasviri yok); PDF gövde redaksiyonu (`gizlilik_tara.redakte`); `### Tablolar` → `index/tables/tables.jsonl` (basit) | `test_vektor_meta.py`, `test_gorsel_donustur.py`, `test_gizlilik.py` | `_all.npy` ≤230 MB; tasvir sırası testli; tables.jsonl üretiliyor |
| **G3.8** | Dönüştürücü kapsama | rejected 46 PDF/1,1 GB neden raporu; DRM dışı yeniden deneme; 3 eserin ham PDF'i | `test_grinder.py` | Rapor + en az yarısı işlenmiş |

**Ajan 3 kabul ölçütü:** 334/334 eser graf+kart; eksik ad 0; TOC'suz ≤%5; pagsız chunk 0; convert parçalı + rc anlamlı; hedefli testler yeşil.
**Risk:** LLM çıkarımı 122 yeni eser için süre/maliyet (parçalı, gece, `THINKING=disabled`); ontoloji yeniden çıkarımı büyük iş — Dalga C'de kararlaştırılır.

---

### Ajan 4 — Erişim, Paketleme, Cevap, Eval · 1,5 gün · sahip: `hybrid_ask.py`, `ask_kovan.py`, `cevap_servisi.py`, `esik_kalibrasyon.py`, `hakem_puanla.py`, `sinav_eval.py`, `space_pack.py`, `space_explore.py`, `space_ofis.py`, `space_kod.py`, `korpus_paketi.py`, `tasinabilir_paket.py`, `tasinabilir_ara.py`, `kimlik.py`, `kimlik_tasi.py`, `kimlik_uret.py` (şema), `eval/*`, `tests/test_pack_v2.py`, `test_korpus_paketi.py`, `test_cevap_hatti.py`, `test_tasinabilir_paket.py`, `test_esik_kalibrasyon.py`, `test_sinav.py`, `test_ret_kalite.py`

**Hedef:** Kapsam 334 (varsayılan `tum`); cevap hattı tüm eserler; 3 petek eval + yeni kalibrasyon; taşınabilir v7.

| ID | Görev | Dosya / fonksiyon | Test | Kabul |
|---|---|---|---|---|
| **G4.1** | Kapsam birleştirme (D28/S-3) | `space_pack.py` `_paylasim_plani` → `kapsam` parametresi (`tum` default, `acik` eski); manifest `paylasim.kapsam`, `kapsam_sayaclari`; `korpus_paketi.py` `--kapsam`; `tasinabilir_paket.py` `--kapsam`; `space_explore.py` tüm komutlar aynı kapsam; kart sayım kuralı tek (`books ∪ kaynak_kitaplar`) | `test_pack_v2.py`, `test_korpus_paketi.py`, `test_tasinabilir_paket.py`, `test_explore` (yeni) | manifest books 334; korpus 334; explore books/toc/search/read/card/entity aynı sayı; pack/korpus kart sayısı eşit |
| **G4.2** | Cevap hattı (D33) | `ask_kovan.py` `KULLANIM_DISI = frozenset()` (`KOVAN_CEVAP_KAPSAM=acik-only` eski); `hybrid_ask.py` retrieval tüm 334; `cevap_servisi.py` | `test_cevap_hatti.py` (kisisel/belirsiz eser cevap hattında), `test_ret_kalite.py` | Filtre yok; `retrieval_full.md` yeniden ölçüm (top-1 `acik` payı bilgi) |
| **G4.3** | `space_explore` hız + tutarlılık | `stats` 24,9 sn → <2 sn (index önbelleği); `toc` barfoot düzeltmesi (kapsam); token bütçesi | `test_...` (explore) | `stats` <2 sn; `toc <slug>` tüm eserlerde çalışır |
| **G4.4** | Eval + kalibrasyon (D36) | Yeni `eval/sinav_seti_aero.yaml` (50+), `eval/sinav_seti_difuzyon.yaml` (30+), `eval/sinav_seti_gizli.yaml` (15+); ayar setleri; `esik_kalibrasyon.py` petek parametreli; `sinav_eval.py` tam koşu | `test_esik_kalibrasyon.py`, `test_sinav.py` | 3 petekte ≥95 soru; hit ≥0,80; sadakat ≥0,90; doğru ret ≥0,90; her petek güncel eşik |
| **G4.5** | Taşınabilir v7 + bayat doküman | `tasinabilir_paket.py` yeni sayılar; `tasinabilir_ara.py` kapsam; README sayaçları (A5 ile koordineli) | `test_tasinabilir_paket.py`, `test_portability.py` | Paket `--dogrula` TAMAM; 334 kapsam |
| **G4.6** | Panel durum inceltme + oturum | `kovan_panel.py` `/api/durum` özet + `?detay=1`; `SIFRE_DENETIMI_ACIK` opsiyonel (default kapalı kalır) | `test_panel.py` | `/api/durum` <50 KB, <2 sn |

**Ajan 4 kabul ölçütü:** tüm paket/cevap kapsamı 334; 3 petek eval raporları; kart sayımı tek; taşınabilir v7; ilgili testler yeşil.
**Risk:** kapsam `tum` paylaşım paketine lisanssız/belirsiz eserleri de koyar (kullanıcı kararı D27/D28; `--kapsam acik` geri dönüş); korpus zip boyutu büyür (hız/boyut ölçümü).

---

### Ajan 5 — Veri Göçü, QA, Doküman, Yayın (Entegratör) · 2 gün · sahip: `README.md`, `docs/**`, `knowledge_space_plan.md`, `.env.example`, `ci.yml`, `kimlik_uret.py`, `tests/test_portability.py`, yeni `scripts/goc_*.py`, `analiz_5ajan/UYGULAMA_SONUCU.md`

**Hedef:** Değişiklikleri gerçek veriye uygulamak, doğrulamak, belgelemek, yayınlamak; ajanlar arası entegrasyonu test etmek.

| ID | Görev | Ayrıntı | Kabul |
|---|---|---|---|
| **G5.1** | Dalga B entegrasyon testi | A1→A2 köprü kapsam testi (`panel kaynakları ⊇ CLI − özel`); A3→A4 kapsam testi; E2E: `kaynak_topla.py topla "kalman filter" --indir --indirme-limiti 3` → `gelen/` → `kovan_grind --once` → `space_pack` → `space_explore search` → `hybrid_ask` (LLM'siz dry) | E2E raporu; kırılma yok |
| **G5.2** | Veri göçü (Dalga C) | 1) `D:\kovan\_bak\20261229_guncelleme_oncesi` tam yedek (3 petek + `gelen`); 2) her petek: `kovan_grind --space X --once --stages convert,vector,graph,norm,cards,pack` (eksik aşamalar); 3) `space_pack`, `korpus_paketi --kapsam tum`, `tasinabilir_paket --kapsam tum`; 4) sayı doğrulama (`verify_corpus`) | 3 petekte 334/334 graf+kart+paket; `korpus --dogrula` TAMAM; `_bak` duruyor |
| **G5.3** | Doküman tazeleme | `README.md` (sayaçlar, komutlar, 5 yeni adaptör, lisans bilgi politikası); `knowledge_space_plan.md` D27–D38 + karar günlüğü; `docs/kaynak_toplama.md` §8.1/§12/§14/§16 (lisans kapısı, varsayılanlar, toplu ithalat); `docs/toplama_otonom.md` §10/§11; yeni `docs/lisans_bilgi_karari.md`; `templates/ajan/kaynak_ajani.md`; `.env.example` (`KOVAN_TOPLAMA_KAYNAK_SURE`, `KOVAN_BIORXIV_MAKS_SAYFA`, `KOVAN_H18`, `KOVAN_CEVAP_KAPSAM`, `KOVAN_KAYNAK_DOTENV`, `KOVAN_LISANS_KAPISI` → gerekirse); `ci.yml` yorumu | Doküman–kod tutarlı; `test_portability` yeşil |
| **G5.4** | Tam suite + canlı smoke | `python -m unittest discover -s tests -q` (~1420 test, ~10–12 dk); `KOVAN_CANLI_TEST=1` ile `test_kaynak_canli` genişletilmiş smoke (≥12 anahtarsız kaynak); panel GET smoke | Tam suite yeşil; smoke raporu |
| **G5.5** | Yayın + final rapor | Ajan commit'leri (A1…A5) → lead merge → tek `main`; `analiz_5ajan/UYGULAMA_SONUCU.md` (önce/sonra sayıları, commit'ler, test çıktısı, açık kalanlar); geri alma talimatı (`_bak`, `--kapsam acik`, `KOVAN_H18=1`) | `git status` temiz; final rapor |

**Ajan 5 kabul ölçütü:** 334/334 tüm katmanlarda; tam suite yeşil; canlı smoke raporu; dokümanlar güncel; geri alma talimatı yazılı.
**Risk:** veri göçü sırasında panel/cevap servisi canlı — goç öncesi paneli durdur (kullanıcı onayı), bitince başlat; `_bak` yedeği olmadan adım atma; ayirma sonrası petek adları sabit (`aero-control`, `gizli-latent-iletisim`, `difuzyon-modelleri`).

---

## 6. Test planı ve kabul tablosu

| Katman | Komut / yöntem | Kapsam |
|---|---|---|
| Birim | `venv\Scripts\python.exe -X utf8 -m unittest tests.test_kaynak_* tests.test_toplama* tests.test_otonom_isleyici tests.test_grinder tests.test_batch_extract tests.test_graf_norm tests.test_fact_cards tests.test_pack_v2 tests.test_korpus_paketi tests.test_cevap_hatti tests.test_esik_kalibrasyon tests.test_sinav -q` | S-1…S-9 |
| Sözleşme | `set(panel kaynakları) ⊇ set(ADAPTORLER) − {biorxiv, hathitrust}`; `set(katalog) ↔ ADAPTORLER`; varsayılan == 21 | A1, A2 |
| Entegrasyon | E2E: `topla → gelen → inbox → grind → space_pack → korpus → space_explore → hybrid_ask (dry)` | Dalga B |
| Canlı | `KOVAN_CANLI_TEST=1` smoke: 21 adaptör (anahtarsızlar), HathiTrust `62009520`, bioRxiv tarih aralıklı, 5 yeni adaptör | Dalga C |
| Veri | 3 petek: `verify_corpus --dogrula`, kart/varlık/TOC/sayfa sayımları, `retrieval_full` | Dalga C |
| Tam suite | `discover -s tests` (~1420 test) | Yayın öncesi |

**Önce → Sonra hedef tablosu (kabul metriği):**

| Metrik | Önce | Sonra (hedef) |
|---|---|---|
| Adaptör / varsayılan | 16 (+5 planned) / 9 | 21 / 21 (+Unpaywall) |
| Panel kaynakları | 11 (+1 anahtarlı) | 17–19 (+anahtarlılar) |
| Lisans nedeniyle inmeyen aday | belirsiz: hepsi; `--yalniz-acik`: kisisel+belirsiz | 0 |
| Graf + kart kapsamı | 212/334 | 334/334 |
| Paket / korpus / explore / cevap | 128 / 128 / 128–334 karışık / 212 | 334 / 334 / 334 / 334 |
| TOC'suz kitap | 57/128 (ayırma sonrası ölçülecek) | ≤ %5 |
| Sayfasız chunk | 207 | 0 |
| Kart eksik varlık adı | 65 | 0 |
| Convert kesmesi | 2×10.800 sn | 0 |
| Extract hata oranı | %9,9 | < %2 |
| Eval | 1 petek (eski veri), eşik 0,33 (23 Ara) | 3 petek, ≥95 soru, hit ≥0,80, sadakat ≥0,90, yeni eşik |
| Test | 1378 (+13 = 1391) | ~1420+ yeşil |
| 6 elle kayıt | 6 açık | ≥2 indirilmiş veya gerekçe güncel |

---

## 7. Riskler ve önlemler

| # | Risk | Önlem |
|---|---|---|
| R1 | Lisans kapısı kalkınca önceden dışlanan 206 eser (mevcut/kisisel/belirsiz) graf/LLM'ye girince kalite/gürültü | Önce `_bak`; `ontology` + kalite kapıları; `--kapsam acik` / `KOVAN_H18=1` geri dönüş; sayılar raporlanır |
| R2 | LLM maliyeti/süresi (122 eserin graf+kart çıkarımı) | `KOVAN_LLM_THINKING=disabled`; parçalı/gece koşu; `batch_extract` cache; `KOVAN_OTONOM_GRIND_TIMEOUT` + `--stage-timeout` |
| R3 | Veri göçü sırasında canlı veri değişimi (ayirma gibi) | Dalga C öncesi panel durdurmak (kullanıcı onayı), tam yedek, petek başına ayrı commit, geri alma talimatı |
| R4 | Varsayılan 21 kaynak `ara`/`topla` süresini uzatır | Eşzamanlı havuz `isci=4`; adaptör başına süre bütçesi; özel adaptörler parametresiz ağa çıkmaz; `--kaynak` ile daraltma |
| R5 | Davranış değişikliği testleri kırar | §3'te test-etki listesi; her ajan kendi testlerini aynı commit'te günceller; `--allow-partial`/eski bayraklar |
| R6 | Yeni adaptör uçları doğrulanamaz | Fixture + opt-in canlı smoke; doğrulanmadan `active` yazılmaz; `planned` kalır |
| R7 | Korpus/paket boyutu (334 eser, 115.890 chunk) | Boyut ölçümü; `--kapsam acik` seçeneği; float16/ANN |
| R8 | Yasal sınır ihlali (yanlışlıkla gölge/paywall) | `kara_liste.py` + `test_kaynak_guvenlik.py` dokunulmaz; HTTPS/host kapısı; DRM reddi korunur |

---

## 8. Dosya sahipliği matrisi (çakışma önleme)

| Dosya / klasör | Sahip |
|---|---|
| `scripts/kaynak_toplama/**`, `scripts/kaynak_topla.py`, `kaynak_katalog.json`, `templates/ajan/kaynak_ajani.md`, `tests/test_kaynak_*.py` | **Ajan 1** |
| `scripts/toplama.py`, `scripts/toplama_kopru.py`, `scripts/otonom_isleyici.py`, `scripts/kovan_panel.py`, `scripts/pdf_bul_ve_indir.py`, `tests/test_toplama*.py`, `tests/test_otonom_isleyici.py`, `tests/test_panel.py`, `tests/test_indirici.py` | **Ajan 2** |
| `scripts/kovan_grind.py`, dönüştürücüler (`metin_donustur.py`, `marker_*.py`, `ofis_donustur.py`, `docx_donustur.py`, `medya_donustur.py`, `gorsel_donustur.py`, `kod_donustur.py`, `repo_donustur.py`, `ms_office_com.py`), `batch_extract.py`, `graf_norm.py`, `build_fact_cards.py`, `build_vector_index.py`, `lexical_indeks.py`, `sembol_indeksi.py`, `meta_onar.py`, `gizlilik_tara.py`, ilgili `tests/test_*.py` | **Ajan 3** |
| `scripts/hybrid_ask.py`, `ask_kovan.py`, `cevap_servisi.py`, `esik_kalibrasyon.py`, `hakem_puanla.py`, `sinav_eval.py`, `space_pack.py`, `space_explore.py`, `space_ofis.py`, `space_kod.py`, `korpus_paketi.py`, `tasinabilir_paket.py`, `tasinabilir_ara.py`, `kimlik.py`, `kimlik_tasi.py`, `eval/**`, ilgili `tests/test_*.py` | **Ajan 4** |
| `README.md`, `docs/**`, `knowledge_space_plan.md`, `.env.example`, `.github/workflows/ci.yml`, `scripts/kimlik_uret.py`, `tests/test_portability.py`, yeni `scripts/goc_*.py`, `analiz_5ajan/UYGULAMA_SONUCU.md` | **Ajan 5** |
| `analiz_5ajan/**`, final sentez, merge | **Lead** |

> Hub dosyalar (`space_pack.py`, `korpus_paketi.py`, `kimlik_uret.py`, `kovan_panel.py`) yalnız sahibi tarafından yazılır; diğer ajanlar ihtiyacı Dalga B'de A5 üzerinden iletir.

---

## 9. Ajan başlatma promptları (kopyala-yapıştır)

**Ajan 1:**
> KOVAN kaynak motoru güncellemesi (plan: `knowledge_space/analiz_5ajan/GUNCELLEME_PLANI_5AJAN_2026-12-29.md` §5 Ajan 1 + §3 S-1/S-2/S-5). Kullanıcı kararı: lisans bilgi amaçlı, indirme engeli değil; motor 21 adaptörün tamamını varsayılan çeksin. Sahip olduğun dosyalar: `scripts/kaynak_toplama/**`, `scripts/kaynak_topla.py`, `kaynak_katalog.json`, `templates/ajan/kaynak_ajani.md`, `tests/test_kaynak_*.py`. Görevler: G1.1 lisans kapısını kaldır (politika.py/akis.py), G1.2 varsayılan = tüm adaptörler, G1.3 5 yeni adaptör (OAPEN/DOAB, Wikisource, Figshare, Dryad, OSF) + fixture/test, G1.4 toplu ithalat (`toplu.py`, CLI `toplu|url|klasor`), G1.5–G1.7 filtre/tekilleştirme/dayanıklılık/MCP. `kara_liste.py` ve DRM/captcha/paywall kodlarına dokunma. Her değişikliğe test yaz; bitişte değişen dosyalar + test komutu/çıktısı + canlı smoke raporu ver. Mevcut `d996160` düzeltmeleri (`.env`, `--eposta`, HathiTrust, bioRxiv, SPDX, planned katalog) zaten yapıldı, tekrar etme.

**Ajan 2:**
> KOVAN panel Collecting güncellemesi (§5 Ajan 2 + §3 S-4/S-7/S-8). Panel, CLI motorunun tüm anahtarsız adaptörlerini köprüyle kullansın (Archive, Open Library, PubMed + anahtarlılar), lisans engeli olmasın, hedef petek seçilebilsin, "Kaynak Toplama" sekmesi/API'si gelsin, otonom yalnız eksik aşamayı çalıştırsın. Sahip dosyalar: `toplama.py`, `toplama_kopru.py`, `otonom_isleyici.py`, `kovan_panel.py`, `pdf_bul_ve_indir.py`, `tests/test_toplama*.py`, `test_otonom_isleyici.py`, `test_panel.py`. Görevler G2.1–G2.7. `templates`/`space_pack`/`kovan_grind` gibi başka ajan dosyalarına yazma; sözleşme gereken yeri raporla. Testler + E2E kanıtı ver.

**Ajan 3:**
> KOVAN öğütme/çıkarım güncellemesi (§5 Ajan 3 + §3 S-6/S-7). Lisans/kullanım etiketi H18 filtrelerini kaldır (batch_extract, graf_norm, build_fact_cards → 334/334), kart kapısına graf imzası ekle, convert'i parçalı çalıştır + aşama rc, TOC/sayfa onarımı yap, ontology/persona esnet. Sahip dosyalar §8'de. Görevler G3.1–G3.8. `KOVAN_H18=1` eski davranışı koru. Testler + hedefli sayımlar (TOC, p0=0, eksik ad) ver.

**Ajan 4:**
> KOVAN erişim/paket/cevap/eval güncellemesi (§5 Ajan 4 + §3 S-3). Varsayılan kapsam `tum` olsun (space_pack, korpus_paketi, tasinabilir_paket, space_explore, ask_kovan/hybrid_ask → 334/334), `--kapsam acik` geri dönüşü kalsın; kart sayım kuralı tek; `space_explore stats` hızlandır; 3 petek için sınav/ayar setleri + kalibrasyon + tam koşu; taşınabilir v7. Sahip dosyalar §8'de. Görevler G4.1–G4.6. Eval raporlarını `outputs/testler/`e yaz.

**Ajan 5:**
> KOVAN entegrasyon/veri göçü/QA/yayın (§5 Ajan 5 + §4 Dalga B/C). Önce Dalga B entegrasyon testleri (köprü kapsamı, kapsam tutarlılığı, E2E), sonra Dalga C: `_bak` yedek → 3 petekte (`aero-control`, `gizli-latent-iletisim`, `difuzyon-modelleri`) tam kapsam goçü (`kovan_grind --once --stages …` → `space_pack` → `korpus_paketi --kapsam tum` → `tasinabilir_paket`), eval koşuları, doküman tazeleme (README, plan D27–D38, docs, `.env.example`, ci.yml), tam suite, final rapor `analiz_5ajan/UYGULAMA_SONUCU.md`. Panel/veri canlı — goç öncesi kullanıcı onayı ve tam yedek zorunlu. Sahip dosyalar §8'de.

---

## 10. "Bitti" tanımı (Definition of Done)

1. `kaynaklar --json` 21 adaptör (16 + 5 yeni), varsayılan 21 + Unpaywall; `adaptor_sec(None)` 21; panel kaynakları CLI kapsamıyla eşit (özel ikisi hariç).
2. Lisans kapısı hiçbir aşamada yok: `belirsiz`/`kisisel`/`mevcut` adaylar iner, işlenir, grafa/kart/pakete/cevaba girer; kara liste + güvenlik kapıları sağlam.
3. 3 petekte 334/334 eser graf+kart+paket+korpus+cevap kapsamında; TOC'suz ≤%5; pagsız chunk 0; eksik kart adı 0.
4. 3 petek eval: ≥95 soru, hit ≥0,80, sadakat ≥0,90, doğru ret ≥0,90, yeni eşikler; raporlar `outputs/testler/`.
5. Tam suite yeşil (~1420+), canlı smoke ≥12 kaynak, `verify_corpus --dogrula` TAMAM, taşınabilir v7 doğrulandı.
6. Dokümanlar (README, plan D27–D38, `docs/**`, `.env.example`, ajan talimatı) kodla tutarlı; `analiz_5ajan/UYGULAMA_SONUCU.md` yazıldı; geri alma talimatı (`_bak`, `--kapsam acik`, `KOVAN_H18=1`, `KOVAN_CEVAP_KAPSAM=acik-only`) belgeli.
7. `git status` temiz; ajan başına commit + lead merge; `test_portability` yeşil.

---

## 11. Ek: Şu an zaten yapılmış olanlar (`d996160`) — ajanlar tekrar etmesin

- `.env` yükleme (`ayarlar._dotenv_yukle`), `--eposta` → Unpaywall/UA, OpenAlex uyarı düzeltmesi
- HathiTrust `lccn:` geri dönüşü + 400 ipucu; bioRxiv maks sayfa + ipucu; anonim retry 2; DataCite 2; Zenodo 20–30 sn; Gutendex 12–20 sn
- SPDX/OSI lisans tanıyıcı (MIT/Apache/BSD/MPL/OGL/Etalab/GPL) + CC sürüm; `toplama.lisans_coz` plan L1–L14
- Panel Collecting'e 4 adaptör köprüsü (Crossref, Europe PMC, DataCite, Gutendex) → 11 kaynak; `KAYNAK_SURE` 180 + hata eşiği 3
- Otonom `--stage-timeout`; `llm_harici` `.env` farkındalığı; katalog 16 → 21 (5 `planned`)
- 13 yeni test; 298 + 57 test OK; `docs/kaynak_toplama.md` §16 ve `docs/toplama_otonom.md` §10 "Lead güncellemesi"
- Lisans yeniden sınıflandırma aday listesi: `ek_lisans_yeniden_siniflandirma_adaylari.csv` (14 kayıt) — D27 ile bilgi amaçlı hale geldi, göç gerekmez.

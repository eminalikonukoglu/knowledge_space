# 5 Ajanlı Plan — Kapanış Tablosu (H1–H18 · Bitiş Ölçütleri · Kalan Açıklar)

> Tarih: **23 Aralık 2026** · Plan: `..\knowledge_space_plan.md` · Analiz: k10_art `analiz.md`
> Uygulama: **Dalga 1** kod (5 ajan) → Kapı 1 → **Dalga 2** veri (Ajan 4 + Ajan 1/3 araçları) →
> Kapı 2 (`86a93f3`, 925 test OK) → **Dalga 3** ölçüm (Ajan 5: kalibrasyon, sınav seti, gerileme,
> dokümanlar).
>
> Kanıt belgeleri: `docs/kimlik.md` (H1) · `docs/indirici.md` (kaynak toplama) · `docs/cevap_hatti.md`
> (H2/H3/H5/H9/H10/H13/H15/H17) · `docs/graf_butunlugu.md` (H7/H8/H12/H16/H18) · `docs/olcum.md`
> (H4/H6/H11/H14 + Dalga 3 sonuçları) · `docs/veri_guncelleme_2026-12-23.md` (Dalga 2 verisi) ·
> `docs/sinav_seti.md` · `docs/panel.md` · `docs/esik_kalibrasyon.md` · `outputs/testler/`
> (`sinav_eval_2026-12-23.json|.md`, `uzman_kontrolu_20.md`, `hibrit_eval.md`, `esik_kalibrasyon.md`).

## 1. Özet (bir bakışta)

| Dalga | Ne yapıldı | Ana çıktı |
|---|---|---|
| **Dalga 1 — kod** | 5 ajan: kimlik (H1), indirici, cevap hattı (H2/H3/H5/H9/H10/H13/H15/H17), graf/indeks (H7/H8/H12/H16/H18), kurulum/güvenlik/ölçüm (H4/H11/H14/H6) | `kimlik.py`, `kimlik_tasi.py`, yeni `pdf_bul_ve_indir.py` + `kaynak_listesi.csv`, `hybrid_ask.py` ikinci arama turu, `graf_norm.py` kaynak birleştirme + karantina, `sinav_eval.py`, `hakem_puanla.py`, `eval/ayar_seti.yaml`, `eval/sinav_seti.yaml`, panel güvenliği, CI |
| **Dalga 2 — veri** | 16 eser gerçek adına taşındı, 6 eser `sources/ayrilan/`'a, 5 OCR kitabı kalite kapısından geçti, 55 yeni eser (26 açık + 29 kişisel/belirsiz) işlendi; vektör, lexical, graf, kart, paket yenilendi; `makine-ogrenmesi` yeniden indekslendi | **139 eser** · `_all` **86.835**×1024 · lexical **86.835** chunk / 137,2 MB · temiz graf **116.758** varlık / **87.984** ilişki (88 eser) · **114.179** kart · paylaşılan paket **110 kitap** / 68.453 chunk · `makine-ogrenmesi` **276** chunk / 905 kart (`docs/veri_guncelleme_2026-12-23.md`) |
| **Dalga 3 — ölçüm** | Yalnız ayar setiyle kalibrasyon denemesi (örtüştü → 0,33 korundu), sınav seti 75 soru gerçek LLM + hakem ile koşuldu, eski 30 soru gerileme koşusu, uzman kontrolü dosyası, dokümanlar | **Doğru kaynak 45/50 (0,90) · sadakat 0-1 ort. 0,856 (0-5: 4,28) · doğru ret 25/25 (1,00) · HATA-LLM 0/75** · gerileme: 30/30 native, 0 ret/hata, beklenen kitap 25/30 (+1 ayrılan) · `docs/olcum.md` |
| **Dalga 4–8 — ölçüm tazeleme** | D1 OCR4 → Q1–Q3 + OCR5 → D2 (20 açık eserin grafı + kart) → `ret_mi` ondalık-nokta (`ac59048`) → `ret_mi` D8 kapsam-dışı ret kuralı (`51aec3d`) + denetçi istemiyle ikinci hakem geçişi (B3) sonrası kalibrasyon + sınav 75 + gerileme 30 yinelendi; beş denemede de kalibrasyon örtüştü → 0,33 | **Dalga 8 (`ret_mi` D8 + denetçi geçişi, 2026-12-26): doğru kaynak 44/50 (0,88) · sadakat 0,848 (4,24; JSON özet 0,851) · doğru ret 24/25 (o015, G-karttan türetilmiş yanıt; hakem 5/5) · HATA-LLM 0/75 · cevaplanabilir ret 0 · o009 `KOVAN-ret` ✓** · denetçi istemi 0,845 (16 satır fark, sadakatsiz 0) · gerileme 30/30 native (ac002 2. tur), beklenen kaynak 25/30 · Dalga 7: 44/50 · 0,83 · 24/25 (o009); Dalga 6: 43/50 · 0,854 · 24/25 (o006); graf **162.111/123.583**, kart **158.065** (`docs/olcum.md` §11–§15, `docs/graf20_acik_2026-12-25.md`) |

## 2. H1–H18 durum tablosu

| No | Hata (kısa) | Durum | Kanıt (dosya / test / çıktı) | Kalan / sınır |
|---|---|---|---|---|
| **H1** | 21 eser yanlış etiketli; `verify_corpus` tek kelimeye bakıyor | ✅ **kapandı** | `scripts/kimlik.py` (başlık+yazar, üç sonuç), `kimlik_uret.py`, `kimlik_tasi.py` (kuru varsayılan; 16 ad + 6 ayrılan), `verify_corpus.py` yeniden; `tests/test_kimlik.py` 36 test; `kimlikler.json`: **139 eser — 139/139 `dogrulandi`** (11 `insan-baksin` 2026-12-24'te elle incelenip kanıt sayfalarıyla doğrulandı; kalan 0, reddedildi 0); `sources/ayrilan/` 6 eser (NEDEN.md); taşıma `_bak_tasima_20261223_155355` (`docs/kimlik.md` "Elle inceleme (2026-12-24)", `docs/veri_guncelleme_2026-12-23.md` §2-3) | — (kalan açık yok; `aircraft-performance-and-design` PDF üstveri başlığı hatalı notu `docs/kimlik.md`'de) |
| **H2** | LLM hatası sessiz boş cevap | ✅ **kapandı** | `KovanLLM`/`ask_kovan.answer` `LLMHatasi`; `hybrid_ask` `motor=HATA-LLM`, `[MOTOR: HATA — LLM: <sebep>]`; `lightrag_ingest.llm_func` hata/boş → `RuntimeError`; `tests/test_cevap_hatti.py` (56 test) + `test_ret_kalite.py` | — (canlı: sınav 0/75, gerileme 0/30 HATA) |
| **H3** | LightRAG yedeği korpusu temsil etmiyor (7 parça) | ✅ **kapandı** | LightRAG **varsayılan yoldan çıkarıldı** (`--motor lightrag` / `KOVAN_MOTOR` / `config engine` ile isteğe bağlı; `index/lightrag` silinmedi). Varsayılan: **ikinci arama turu** — TR→EN terim çevirisi + FTS5 lexical + graf komşusu kartları + rerank; hâlâ eşik altıysa dürüst ret (`KOVAN-ret`, LLM cevabı yok) (`docs/cevap_hatti.md`) | Çeviri LLM'e bağlı; ikinci tur kart komşuluğu birebir ad/kelime örtüşmesiyle (ek anlam eşlemesi yok) |
| **H4** | `requirements.txt` kurulamıyor (`torch+cu126` PyPI'da yok; eksik ofis/medya paketleri) | ✅ **kapandı (dry-run düzeyinde)** | `--extra-index-url https://download.pytorch.org/whl/cu126` + 202 tam pin (8. tur ekleri + 4 geçişli pin); `kur_kovan.py --kur/--kuru` + `requirements_denetle`; boş venv dry-run **Resolved 202** (Windows), Linux cu126 **217**, Linux CPU **202**; mevcut venv `Would make no changes`; `tests/test_kurulum.py` 11 test; `.github/workflows/ci.yml` | **Temiz venv'de tam kurulum 2026-12-24'te yapıldı** (CPython 3.11 `uv venv` + `uv pip install`: **202 paket**, 300 sn; `uv pip check` uyumlu; importlar OK — `docs/gece_raporu.md` §24); CI GitHub'da uzak koşulmadı (YAML + yerel çözümleme doğrulandı) |
| **H5** | CLI cevabı 900 karakterde kesiyor | ✅ **kapandı** | `ask_kovan.py` / `hybrid_ask.py` tam cevap; `--kisa` isteğe bağlı (kesildi notu); `docs/cevap_hatti.md` | — |
| **H6** | Eval döngüsel (eşik + fallback + ölçüm aynı 30 soru) | ✅ **kapandı (hakem kısmi, uzman açık)** | Ayar seti (28+22) ↔ sınav seti (50+25) ayrı; `esik_kalibrasyon.py` varsayılanı `eval/ayar_seti.yaml` (sınav setini reddeder); `sinav_eval.py` üç puan + `hakem_puanla.py`; **Dalga 3:** kalibrasyon ayar setiyle denendi → dağılımlar örtüştü (`max_ood 0,7475 ≥ min_native 0,0715`), **0,33 korundu**; sınav: doğru kaynak **45/50**, sadakat **0,856** (0-5 4,28), doğru ret **25/25**, HATA-LLM **0/75**, geçersiz atıf 0; eski 30 gerileme: 30/30 native, 0 ret/hata, beklenen kitap 25/30 (+xtra18 ayrılan); `docs/olcum.md`, `docs/sinav_seti.md` | **Uzman kontrolü ≥20 cevap yapılmadı** (`uzman_kontrolu_20.md` hazır); hakem bağımsız ikinci model değil (aynı gateway, ayrı oturum + hakem istemi); ayar setiyle güvenli eşik aralığı çıkmadı |
| **H7** | Graf temizliği kitaplar arası bağı siliyor; TR/EN eş anlam ayrı | ✅ **kapandı** | `graf_norm.py`: kaynak listesi birleştirme (`kaynaklar`, `kitaplar`, `ek_aciklamalar`), `scripts/es_anlam.json` elle onaylı (55 kayıt birleşti), kartlarda `kaynaklar`/`kaynak_kitaplar`; Dalga 2: **3.727 çok kaynaklı varlık / 60 ilişki**; `Uçak` kartı **34 kaynak kitap**; `space_explore card "Aircraft"` aynı kart; `tests/test_graf_norm.py` (`docs/graf_butunlugu.md`, `docs/veri_guncelleme_2026-12-23.md` §7) | 20 açık eserin grafı **D2 ile tamamlandı** (2026-12-25: 162.111 varlık / 123.583 ilişki; 6.089 çok kaynaklı varlık / 162 ilişki; eş anlam 60); otomatik eş anlam yok (elle tablo) |
| **H8** | İkinci petek eski indeks (83 chunk, 500-kar kesik) | ✅ **kapandı** | Stamp `chunk_surum=v2` + `model=bge-m3`; tazelik kararı 5 adım; `makine-ogrenmesi` yeniden gömüldü: **276 chunk** (83 → 276), 926 varlık / 868 ilişki, **905 kart**, lexical 0,5 MB; `tests/test_vektor_meta.py` | — |
| **H9** | Ana yolda ret ve atıf denetimi yok | ✅ **kapandı** | `hybrid_ask.ret_mi` (ret imzaları + "Kaynaklarda yok" kalıbı; ilk 500 karakter), `ask_kovan.atif_denetle` ([K#]/[G#] aralık denetimi, `gecersiz_atif`, uyarı etiketi); `KOVAN-ret` motoru; `tests/test_cevap_hatti.py` | Canlı: sınav 75'te geçersiz atıf 0; cevapsız dürüst ret Dalga 5'te 25/25, Dalga 6'da 24/25 (o006'nın "karşılığı yok" metnini `ret_mi` kaçırdı), **Dalga 7'de 24/25 — o006 `ac59048` ondalık-nokta düzeltmesiyle `KOVAN-ret` ✓; o009 2. tur rr oynaklığıyla (0,107→0,371) `KOVAN-native`/otomatik uydurma (hakem 3,5/5, cevap "kaynaklarda yok" diyor); Dalga 8'de 24/25 — `51aec3d` D8 kuralıyla o009 `KOVAN-ret` ✓ (2. tur; rr 0,198); o015 `KOVAN-ret`→`KOVAN-native` (2. tur rr 0,521; LLM G-karttaki A380-100 262 ft'den ≈79,9 m türetti; hakem 5/5 → otomatik uydurma)**; gerileme 0 uyarı |
| **H10** | Yedek cevapta yanlış kaynak listesi | ✅ **kapandı** | Kaynak listesi cevabı üreten motordan: K blokları prompt'a giren `hit_idx`'ten (`kovan_cevap` meta); 2. turda ikinci tur hit'leri; LightRAG dalında `sources=[]` + açık not ("sayfa kanıtı vermiyor; elenen adaylar kaynak olarak gösterilmez") | — |
| **H11** | Panel yabancı origin'den yükleme kabul ediyor; yarım yükleme "başarılı"; boyut sınırı yok | ✅ **kapandı** | `scripts/kovan_panel.py`: Host/Origin/Sec-Fetch-Site denetimi (403), oturum anahtarı (rastgele/`--anahtar`; HTML'e gömülü; `X-Kovan-Anahtar`/`?anahtar=`/çerez; yoksa 401), 200 MB sınır (`--max-boyut`; 413), yarım yükleme 400 + geçici dosya silinir, eksik/chunked CL 411, dosya adı sertleştirme (`.env` gizli kalır, `CON` → `_CON`); `tests/test_panel.py` **29 test**; `docs/panel.md` | — (panel eski süreçle ayaktaysa yeni kod merge sonrası yeniden başlatılmalı) |
| **H12** | Bir kitap başarısız olsa da çıkış kodu 0; eski indeks ezilebiliyor | ✅ **kapandı** | `build_vector_index.py`: `hatalar` listesi, per-book dosyalar yalnız başarılı encode sonrası atomik, `_all` yalnız hatasız yazılır, hata varsa çıkış 1 + `HATA: ... hatali eserler` (`docs/graf_butunlugu.md` H12; `tests/test_vektor_meta.py`) | — |
| **H13** | `.env.example` boş kullanıcı adı → giriş reddi | ✅ **kapandı** | `.env.example` `KOVAN_GATEWAY_USER=opencode`; `kovan_llm.py` boş kullanıcı adını yok sayıp `opencode`a düşer; boş URL → varsayılan; `tests/test_kovan_llm.py` | — |
| **H14** | Kararsız test: süre eşitliği (`test_medya.py:252`) | ✅ **kapandı** | 8. turda düzeltildi; Dalga 1'de doğrulandı ve smoke testine de `>= 0.0` eklendi; `test_medya.py` **3/3 koşu OK** (28 test; 36,3 / 36,9 / 25,5 sn) | — |
| **H15** | `config.yaml` ayarları okunmuyor | ✅ **kapandı** | `ask_kovan.ayarlar`: `engine`, `reranker.top_k_after` (1-20), `query.context_budget_tokens`, `query.hard_cap_tokens`, `query.cache`; şablon yalnız etkili anahtarlar (`templates/config.template.yaml`); canlı `config.yaml`: `top_k_after: 3`, `cache: true` — ikisi de ölçümde etkiliydi (3 kaynak/cevap; önbellek dosyası oluştu); `tests/test_cevap_hatti.py` | — |
| **H16** | Ham grafta 892 bozuk satır; 316 ontoloji dışı ilişki | ✅ **kapandı** | `graf_norm.py`: karantina `graph_bozuk.jsonl` **892 kayıt / 439 benzersiz hash**; 379'u yeniden çıkarıldı (state'ten düşürme + idempotent işaret); ontoloji dışı **31** ilişki `graph_edges_ontoloji_disi.jsonl`'de (316'nın 280'i kanonik tipe eşlendi); temiz grafta yalnız 6 kanonik ilişki tipi (KOSULLAR 20.799 … ETKILER 11.658); `graph_norm_raporu.json`; `tests/test_graf_norm.py` | Ontoloji dışı entity tipleri ayrılmadı (kapsam dışı) |
| **H17** | Argümansız `hybrid_ask.py` çöküyor | ✅ **kapandı** | `hybrid_ask.py` / `ask_kovan.py`: argümansız → `usage` + `hata: soru gerekli ...`, çıkış **2** (traceback yok); `--help` 0; `tests/test_cevap_hatti.py` | — |
| **H18** | Kalite kapısının reddettiği 5 OCR kitabı aramada; yeniden OCR sürüyordu | ✅ **kapandı** | 5 kitap `marker_dilimli` ile yeniden OCR edildi; 4'ü cleaned'da (`jpl-85-29-…`, `aeroelasticity`, `agard-cp-470-…`, `davis-nonlinear-…`), `optimal-state-estimation` **ayrıldı** (Lewis kopyası: `optimal-estimation-frank-lewis` kaldı); state kapsaması eksik 0; `kimlikler.json` filtresi: **29 eser (12 kişisel + 17 belirsiz) graf/kart/paket/cevap dışı** (`batch_extract`, `graf_norm`, `build_fact_cards`, `space_pack`, `ask_kovan`/`hybrid_ask`) | Yeni 55 eserin **7 bozuk-OCR/sessiz-yiğin PDF'i** yeniden OCR edilmedi (native metinle alındı, `kalite.uygun=false` notu); ~~20 açık eserin grafı çıkarılmadı~~ → **D2 ile kapandı** (2026-12-25: 19 eser / 4.591 pencere + OCR5 maine-ident 150; `extract_state` 17.457 = tüm chunk'lar; `docs/graf20_acik_2026-12-25.md`) |

**Dalga 4 kapanış notu (2026-12-24):**
- **H1 — kimlik:** 11 `insan-baksin` elle incelendi → **139/139 `dogrulandi`** (kalan 0; `docs/kimlik.md` "Elle inceleme (2026-12-24)").
- **H18 — OCR:** 4 açık bozuk-OCR kitabı yeniden OCR edildi (duke, heffley, nguyen, maine; 620 sayfa, 47,6 dk; `docs/ocr4_acik_2026-12-24.md`); 7 bozuk-OCR'dan **3'ü** (kişisel/belirsiz) native metinle kaldı; 20 açık eserin 4.717 penceresi graf dışı.
- **H6 — ölçüm:** Dalga 4 (yeni veri): kalibrasyon yine örtüştü → 0,33 korundu; sınav seti 75: **doğru kaynak 44/50 · sadakat 0,8306 · doğru ret 25/25 · HATA-LLM 0/75** (önceki 45/50 · 0,856 · 25/25); eski 30 gerileme: 29 native + 1 `KOVAN-ret` (ac002, ret imzası yanlış-pozitifi), 0 hata, beklenen kitap 25/30 (`docs/olcum.md` §11).
- **H4 — kurulum:** temiz venv'de tam kurulum 2026-12-24'te yapıldı (202 paket, `uv pip check` uyumlu); taşınabilir paketler (`acik` 26 eser, `yerel` 139 eser, `acik-cuda` `--runtime cuda`) üretildi; test **1002**.

## 3. Plan "Hedef ve bitiş ölçütleri" — durum

| Bitiş ölçütü (plan.md) | Durum | Kanıt / dürüst not |
|---|---|---|
| **Korpustaki her eserin kimliği, kendi kapak veya künye sayfasındaki başlık ve yazarla doğrulanmış.** | ✅ **Sağlandı** | `kimlikler.json` 139 eser: **139/139 `dogrulandi`**, 0 `insan-baksin`, 0 `reddedildi` (11 `insan-baksin` 2026-12-24'te elle incelenip kanıt sayfalarıyla doğrulandı — `docs/kimlik.md`); 16 yanlış etiket gerçek adına taşındı, 6 eser `sources/ayrilan/`'a. |
| **LLM hatası, boş cevap ve geçersiz atıf kullanıcıya açıkça hata veya uyarı olarak görünüyor.** | ✅ **Sağlandı** | H2 (`HATA-LLM`, `LLMHatasi`), H9 (ret imzaları, `KOVAN-ret`, `gecersiz_atif` + uyarı etiketi) `tests/test_cevap_hatti.py` ile sınanıyor; canlı Dalga 3: sınav 75'te HATA-LLM 0, geçersiz atıf 0, 25/25 cevapsız dürüst ret; gerileme 30'da 0 hata/0 uyarı. |
| **`requirements.txt` temiz bir ortamda kuruluyor ve bütün testler geçiyor.** | ✅ **Sağlandı** (CI uzak koşusu dahil: `44cd49f`, 25 Aralık 2026 — `kurulum-cozumleme` 12 sn · `testler` 1 dk 18 sn succeeded) | **Temiz venv'de tam kurulum 2026-12-24'te yapıldı:** CPython 3.11 `uv venv` + `uv pip install` → rc=0, **202 paket** (300 sn), `uv pip check` uyumlu, importlar OK (`docs/gece_raporu.md` §24). Çözümleme: dry-run 202 (Windows), Linux cu126 217 / CPU 202. Testler: **1002 test OK** (2026-12-24, 541 sn; 1 skip). GitHub CI uzak koşusu hâlâ yapılmadı (YAML statik + yerel çözümleme doğrulandı). |
| **Eval, eşik ayarında kullanılmamış sorularla ölçülmüş ve sonuç README'ye yazılmış.** | ⚠️ **Kısmen (hakem + uzman kısmi)** | Sınav seti (50 cevaplanabilir + 25 cevapsız) eşik ayarında **kullanılmadı** (kodla zorlanır) ve gerçek LLM ile iki kez ölçüldü — Dalga 4 (2026-12-24, OCR4 verisi): **doğru kaynak 44/50 · sadakat 0,8306 (0-5: 4,15; 49/50) · doğru ret 25/25 · HATA-LLM 0/75** (önceki 2026-12-23: 45/50 · 0,856 · 25/25); sonuç README'ye ve `docs/olcum.md`'ye yazıldı; ham cevaplar `sinav_eval_2026-12-24.json|.md` (önceki `sinav_eval_2026-12-23.*` korunuyor). **Hakem** aynı modelin ayrı oturumu + hakem istemidir (bağımsız ikinci sağlayıcı değil); **uzman kontrolü ≥20 cevap** insan işi olarak açık (`uzman_kontrolu_20.md` taze). Eşik ayarı ayar setiyle iki kez örtüştü → **0,33** korundu (sınav seti eşikte kullanılmadı). |

## 4. Kalan açıklar (2026-12-25 günceli)

1. ~~**20 açık eserin grafı yok**~~ → **D2 ile kapandı (2026-12-25; `docs/graf20_acik_2026-12-25.md`):** 19 eser /
   4.591 pencere bu koşuda + OCR5 maine-ident (150 pencere); plan listesi 20 eser / 4.717 pencere (4.717 − 4.591 =
   126 = OCR öncesi pencere). `extract_state` **17.457** (tüm chunk'lar); temiz graf **162.111 / 123.583**;
   kanıt→sayfa **114.399 = %92,6**; kart **158.065** (kart→sayfa 124.009 = %78,5); `space_pack` counts 26 / 19.752 /
   47.009 / 36.915 / 48.069; `local_counts` 139 / 87.953 / 162.111 / 123.583 / 158.065 / 87.953. Paket/panel
   dosyaları koordinatörce yenilenecek. `kisisel`/`belirsiz` 29 eser graf/kart dışı kalır.
2. **Uzman kontrolü ≥20 cevap** (insan) — `outputs\testler\uzman_kontrolu_20.md` Dalga 8 cevaplarıyla
   tazelendi (2026-12-26; aynı 20 soru; o009 artık doğru ret ✓, o009 notu; 15 cevaplanabilir + 5 cevapsız); doldurulmadı.
3. **Bozuk-OCR kalmadı** — 2026-12-24'te 8 kitap yeniden OCR edildi (OCR4: duke, heffley, nguyen, maine;
   OCR5: `maine-iliff-identification-of-dynamic-systems` [açık; graf/kart dahil] + `barfoot-state-estimation-for-robotics`,
   `diebel-representing-attitude`, `luukkonen-modelling-and-control-of-quadcopter` [kişisel/belirsiz; yalnız yerel
   OCR+embed+lexical, graf/kart dışı]; toplam 1.398 sayfa). `docs/ocr4_acik_2026-12-24.md` · `docs/ocr5_kalan_4_2026-12-24.md`.
4. **Görsel tasvirleri kapalı** — 55 yeni eserde `KOVAN_GOMULU_GORSEL_TASVIR=0` (8.169 görsel dosyası;
   OCR'lanan 4 kitapta `marker_dilimli` görsel çıkarmaz). Açık 26 eser için ayrı bir koşuda açılabilir.
5. ~~Cevap hattı ret imzası yanlış-pozitifi~~ → **Q2 ile kapandı (2026-12-24):** `ret_mi` atıf+bağlam
   duyarlı; Dalga 5'te s046 (sınav) ve ac002 (gerileme) yeniden `KOVAN-native` oldu; atıfsız native cevaba
   `UYARI: cevapta kaynak atfı yok ([K#]/[G#] bulunamadı)` eklendi (`docs/duzeltme_denetim_2026-12-24.md`,
   `docs/olcum.md` §12).
6. **Eşik kalibrasyonu:** ayar seti altı kez (2026-12-23, 2026-12-24 ×2, 2026-12-25 ×2, 2026-12-26; Dalga 4/5/6/7/8)
   örtüştü → 0,33 korundu (`esik_kalibrasyon_dalga8_ortusuk.json|md`; altıncı örtüşme). Ayar
   setinin zayıf in-domain (a018 0,0715, a022 0,1635, a011 0,1765, a020 0,3150) ve yüksek OOD'ları (Rafale 0,7475; dizel BMEP
   0,5717; Leishman alıştırması 0,3594) gözden geçirilirse **sınav seti kullanılmadan** yinelenebilir.
7. **Hakem bağımsızlığı:** aynı modelin ayrı oturumu + hakem istemi; `KOVAN_HAKEM_URL` ile farklı bir
   model verilip yalnız hakem puanı yeniden koşulabilir (~10-15 dk; cevaplar JSON'da).
8. **GitHub CI ilk gerçek uzak koşusu** 25 Aralık 2026'da `44cd49f` için **başarılı** (`kurulum-cozumleme` 12 sn · `testler` 1 dk 18 sn succeeded; yalnız Node.js 20 uyarıları). Öncesinde Linux CI konteynerinde (`python:3.11-slim`) taklit
   koşu **1021 test OK / 21 skip** (Q2 dalı), `kurulum-cozumleme` dry-run rc=0; **Windows tam suite main
   `7a07d84`'te 1035 test OK / 1 skip** (koordinatör, `k14_tests.log`); temiz venv tam kurulumu 2026-12-24'te
   yerelde yapıldı (202 paket). Gerçek GitHub Actions koşusu: ✅ başarılı (25 Aralık 2026, `44cd49f`).
9. **Eski 30 soru (`eval/questions.yaml`)**: `kaynak_yer` insan onayı hâlâ boş; xtra18 ayrılan
   `optimal-state-estimation`'a işaret ediyor (dosya değiştirilmedi; "kaynak ayrıldı" notuyla ayrı
   sayıldı); xtra1/xtra4/xtra9/xtra10 beklenen kitap dışından cevaplandı. Bu dosya artık yalnız
   gerileme testidir. (Dalga 8 gerileme: 30/30 `KOVAN-native` [29 1. tur + ac002 2. tur; ac002 rr 0,57→0,53,
   kaynaklar feedback-systems s.353 + introduction-to-uav-systems s.85, s.83-84]; 0 ret/hata; **1 geçersiz atıf /
   1 uyarı: xtra14 `[K7]` yanlış pozitifi** ([K1, Örnek 7-2] → "k 7" K7 eşleşmesi); beklenen kaynak 25/30; rr min
   0,43 ort 0,797 max 1,00. Dalga 7: 30/30 `KOVAN-native` [ac002 2. tur; rr 0,60→0,57], 0 ret/hata/uyarı. Dalga 6:
   30/30 `KOVAN-native` [ac002 2. tur; rr 0,43→0,60]. Dalga 5: 30/30 `KOVAN-native` [ac002 2. tur]. Dalga 4:
   29 native + 1 `KOVAN-ret` [ac002].)
10. **Doküman borcu (Ajan 4 notu):** `docs/grinder.md`, `docs/space_paketi.md`,
    `templates/SPACE_GUIDE.template.md` güncellemeleri yapılmadı.
11. **LightRAG:** verisi `index/lightrag` altında duruyor (silinmedi); yalnız `--motor lightrag` ile
    çalışır, bakımı yapılmıyor. GraphRAG yarışı / Kaldıraç 2-4 ertelendi.
12. **Paylaşım filtresi / paketler (Q1–Q2, 2026-12-24):** `space_pack` artık yalnız `acik`
    eserleri paylaşıma koyar → **26 eser / 19.752 chunk** (113 eser dışarıda: 84 mevcut + 12 kişisel +
    17 belirsiz; `manifest.paylasim` bloğu). `acik`, `acik-cuda`, `yerel` paketleri yeni sayılarla
    koordinatörce yeniden üretildi (Q1: sızıntı taraması, 9 MSVC DLL, zayıf uyarı, TR sözlük; Q3 OCR5).
    **Git geçmişindeki eski sabit parola + yerel `.env` parola değişimi kullanıcı kararı olarak açık.**
13. **`ret_mi` kalıbı + 2. tur oynaklığı (Dalga 7 bulgusu):** `ac59048` ondalık-nokta düzeltmesiyle o006 `KOVAN-ret`
    oldu (✓). Ancak (a) 2. tur skoru (LLM TR→EN çeviri + FTS5 + graf-komşu kartları + rerank) koşular arasında
    oynuyor — aynı veri/kodla 30 ikinci-tur satırının 26'sında rr, 16'sında kaynak listesi değişti; 1. tur satırları
    birebir aynı; o009 "2026 FIFA Dünya Kupası" sorusu bu kez rr 0,107→0,371 ile eşiği aştı → `KOVAN-native`/otomatik
    uydurma (cevap "kaynaklarda yok" diyor, hakem 3,5/5) — doğru ret 24↔25, doğru kaynak 43↔44 arasında oynuyor;
    (b) `ret_mi` o009 metnindeki "bilgi uzayımın kapsamı dışında" girişini ve 240-kar baş-hüküm penceresi dışındaki
    "kaynaklarda yok"/"bilgi içermiyor" ifadelerini (geçerli `[K1]` atıflı cevapta) ret saymıyor. Koordinatör kararı:
    kalıp/bağlam genişletmesi ve/veya 2. tur determinizmi; kod bu ölçüm turunda değiştirilmedi (`docs/olcum.md` §14.6).
    **D8 kapanışı (2026-12-26):** `51aec3d` ile `ret_mi`'ye kapsam-dışı ret girişi (`bilgi uzay… dışında`,
    `korpus… dışında`) ve "ancak … karşılıyor/cevaplıyor/yanıtlıyor/açıklıyor" karşıtlığı eklendi (s043 native kalır);
    Dalga 7 JSON'unda tek flip o009, Dalga 6/5'te yeni flip 0, 92 cevap önbellekte tek flip o009; 123 test OK.
    Dalga 8 ölçümünde o009 `KOVAN-ret` ✓ (2. tur; rr 0,198). Kalan: 2. tur rr/LLM oynaklığı (Dalga 8'de o015:
    G-karttan türetilmiş yanıt, hakem 5/5 → otomatik uydurma; 30 ikinci-tur satırının 24'ünde rr değişiyor) ve
    bağımsız hakem modeli için dış uç (`KOVAN_HAKEM_URL`); denetçi istemi geçişi (B3) aynı modelin ayrı oturumu
    + sıkı istem — ort. 0,851→0,845, 16/51 satır fark, sadakatsiz 0 (`docs/olcum.md` §15.3, §15.7).

## 5. Dalga 3 sayıları (özet; ayrıntı `docs/olcum.md`)

- **Kalibrasyon (ayar seti 28+22):** in-domain min 0,0715 · medyan 0,9063 · max 0,9932; OOD min 0,0001 ·
  medyan 0,0613 · p95 0,5611 · max 0,7475; güvenli aralık yok → **eşik 0,33 korundu** (mevcut 0,33 ile:
  in-domain 24/28 native, OOD 19/22 fallback; 3 OOD eşik üstü).
- **Sınav seti (75 = 50 + 25; eşik 0,33; 18 dk 54 sn):** doğru kaynak **45/50 (0,90)** (ilk sırada 38,
  sayfa ±1 38) · sadakat **0,856** (0-5: 4,28; dağılım 3×1, 4×34, 5×15; 50/50 değerlendirildi) ·
  doğru ret **25/25 (1,00)** · `HATA-LLM` **0/75** · uydurma 0 · geçersiz atıf 0 · motor:
  `KOVAN-native` 50 (43 1. tur + 7 2. tur), `KOVAN-ret` 25 (2 1. tur + 23 2. tur).
- **Eski 30 soru gerileme (12 dk 36 sn):** 30/30 `KOVAN-native` (ac002 2. tur), 0 ret/hata/geçersiz
  atıf, rr min 0,43 · ort 0,79 · max 1,00; beklenen kaynak 25/30 (4 fark + xtra18 ayrılan).
- **Hakem:** `KovanLLM` aynı gateway; her soru için **yeni oturum** + hakem sistem istemi; bağlam
  K chunk metinleri **+ G-kart: graf bilgi kartları**; etiket `KovanLLM:harness-varsayilan-model+hakem-istem`.
- **Önbellek:** `query.cache: true`; `outputs\cache\cevap_onbellek.json` (113 kayıt) ölçüm sonunda
  arşive taşındı (`_esik_bak_dalga3_20261223_180421\cevap_onbellek_dalga3.json`), `outputs\cache\` boş.

## 6. Dalga 4 sayıları (2026-12-24; ayrıntı `docs/olcum.md` §11)

- **Veri (D1 OCR4):** 4 açık bozuk-OCR kitabı yeniden OCR (620 sayfa, 47,6 dk) → `_all` 86.835 → **87.241**;
  lexical 87.241 chunk / 138,5 MB; temiz graf **118.923 / 89.539**; kanıt→sayfa **%91,3** (81.746);
  **116.293 kart** (kart→sayfa %78,3); paylaşılan paket **110 kitap / 68.859 chunk**; `kimlikler.json`
  **139/139 `dogrulandi`**; 3 bozuk-OCR kitabı kullanım dışı (native); 20 açık eser / 4.717 pencere graf dışı.
- **Kalibrasyon (ayar seti 28+22; 3 dk 05 sn):** in-domain min 0,0715 · medyan 0,9063 · max 0,9932;
  OOD min 0,0001 · medyan 0,0613 · max 0,7475 → **örtüşme; 0,33 korundu** (Dalga 3 ile birebir aynı).
- **Sınav seti (75 = 50 + 25; 29 dk 05 sn; eşik 0,33):** **doğru kaynak 44/50 (0,88)** ·
  **sadakat 0,8306** (0-5: 4,153; 49/50 değerlendirildi) · **doğru ret 25/25 (1,00)** · **`HATA-LLM` 0/75** ·
  uydurma 0 · geçersiz atıf 0 · motor: `KOVAN-native` 49 (42 1. tur + 7 2. tur), `KOVAN-ret` 26
  (1 cevaplanabilir — s046 yanlış ret; 25 cevapsız). Dalga 3: 45/50 · 0,856 · 25/25 · HATA 0/75.
  Değişen: s009 ✓→✗; s046 native→KOVAN-ret; 15 satırda hakem puanı ±1.
- **Eski 30 gerileme (10 dk 30 sn):** 29 `KOVAN-native` + 1 `KOVAN-ret` (ac002, yanlış ret) · 0 HATA ·
  0 geçersiz atıf · rr min 0,43 · ort 0,794 · max 1,00 · beklenen kaynak **25/30** (4 fark + xtra18 ayrılan).
- **Test:** 1002 test (2026-12-24, main; Dalga 4'te test eklenmedi). **Paketler:** `acik`, `acik-cuda`,
  `yerel` koordinatörce yeni sayılarla yeniden üretiliyor (`--runtime cuda` paketi mevcut).

**Dalga 5 kapanış notu (2026-12-24 akşam):**
- **Q1–Q3 denetim düzeltmeleri kapandı** (`docs/duzeltme_paket_2026-12-24.md`, `docs/duzeltme_denetim_2026-12-24.md`,
  `docs/ocr5_kalan_4_2026-12-24.md`): şifre/sızıntı taraması, MSVC DLL, zayıf uyarı, TR sözlük; atıfsız uyarı +
  `ret_mi` bağlam + paylaşım filtresi (yalnız `acik`); Linux CI 1021 test (Q2 dalı) + Windows tam suite 1035 test
  OK / 1 skip (güncel ağaç); kalan 4 bozuk-OCR kitabı yeniden OCR
  (`_all` 87.953; graf 119.739/90.184; kart 117.096).
- **Q2 ret düzeltmesi canlıda doğrulandı:** Dalga 4'te yanlış ret olan s046 (sınav) ve ac002 (gerileme) Dalga 5'te
  `KOVAN-native`; cevaplanabilir ret 0, gerileme 30/30 native.
- **Bitiş ölçütleri:** 1 (kimlik) ✅ 139/139; 2 (hata/atıf görünür) ✅; 3 (kurulum+testler) ✅ temiz venv 202 paket
  + Linux CI 1021 OK + Windows tam suite 1035 OK / 1 skip; 4 (bağımsız eval README'de) ⚠️ kısmi — sınav seti 3 kez ölçüldü (Dalga 5: 44/50 · 0,858 ·
  25/25 · HATA 0/75), hakem aynı modelin ayrı oturumu, **uzman kontrolü ≥20 cevap insan işi olarak açık**.

## 7. Dalga 5 sayıları (2026-12-24 akşam; ayrıntı `docs/olcum.md` §12)

- **Veri (Q3 OCR5):** kalan 4 bozuk-OCR kitabı yeniden OCR (maine-ident + barfoot + diebel + luukkonen; 778 sayfa)
  → `_all` 87.241 → **87.953**; lexical 87.953 / 139,1 MB; temiz graf **119.739 / 90.184** (çok kaynaklı 3.876/65);
  kanıt→sayfa **%91,3** (82.352); **117.096 kart** (kart→sayfa %78,3); `kimlikler.json` 139/139 `dogrulandi`.
  Paylaşım (Q2): **26 açık eser / 19.752 chunk** (4.637 varlık / 3.516 ilişki / 4.835 kart); 113 eser paylaşım dışı;
  `local_counts` 139 / 87.953 / 119.739 / 90.184 / 117.096 / 87.953.
- **Kalibrasyon (ayar seti 28+22; 3 dk 42 sn):** min 0,0715 · medyan 0,9063 · max 0,9932; OOD max 0,7475 →
  üçüncü kez örtüşme; **0,33 korundu** (`esik_kalibrasyon_dalga5_ortusuk.json|md`).
- **Sınav seti (75 = 50 + 25; 38 dk 59 sn; eşik 0,33):** **doğru kaynak 44/50 (0,88)** · **sadakat 0,858**
  (0-5: 4,29; 50/50 değerlendirildi) · **doğru ret 25/25 (1,00)** · **`HATA-LLM` 0/75** · uydurma 0 · geçersiz atıf 0 ·
  uyarı 0 · cevaplanabilir ret **0** (s046 düzeldi: `KOVAN-native`, sadakat 4/5) · ✗: s003, s009, s014, s031, s035,
  s047 (Dalga 4 ile aynı). Motor: cevaplanabilir `KOVAN-native` 50 (43 1. tur + 7 2. tur); cevapsız `KOVAN-ret` 25.
  Dalga 4: 44/50 · 0,831 · 25/25 (s046 ret); Dalga 3: 45/50 · 0,856 · 25/25.
- **Eski 30 gerileme (14 dk 22 sn):** **30/30 `KOVAN-native`** (ac002 2. tur — Q2 düzeltmesiyle yeniden native) ·
  0 ret · 0 HATA · 0 geçersiz atıf · rr min 0,43 · ort 0,794 · max 1,00 · beklenen kaynak **25/30** (4 fark + xtra18).
- **Test:** güncel ağaçta **1035 test** — Windows tam suite (main `7a07d84`, koordinatör, `k14_tests.log`):
  `Ran 1035 tests in 703.1s` → OK (skipped=1); Linux CI konteynerinde (Q2 dalı) 1021 OK / 21 skip.
  **Paketler:** `acik` / `acik-cuda` / `yerel` koordinatörce yeni sayılarla (v3) yeniden üretilip doğrulandı.

**Dalga 6 kapanış notu (2026-12-25):**
- **D2 kapandı** (veri-graf20 → main `3a77d5e`; `docs/graf20_acik_2026-12-25.md`): 20 açık eserin grafı tamamlandı
  (19 eser / 4.591 pencere + OCR5 maine-ident 150; `extract_state` **17.457** = tüm chunk'lar); temiz graf
  **162.111 / 123.583** (çok kaynaklı 6.089/162; eş anlam 60); kanıt→sayfa **114.399 = %92,6**; kart **158.065**
  (308,7 MB; kart→sayfa 124.009 = %78,5); `space_pack` counts **26 / 19.752 / 47.009 / 36.915 / 48.069**;
  `local_counts` 139 / 87.953 / 162.111 / 123.583 / 158.065 / 87.953; `_all`/lexical/cleaned değişmedi;
  `paylasim` aynı (acik 26, dışarıda 113).
- **H6 — Dalga 6 ölçümü (kod/motor değişmedi):** kalibrasyon yine örtüştü → **0,33 korundu** (dördüncü örtüşme;
  `esik_kalibrasyon_dalga6_ortusuk.json|md`); sınav seti 75: **doğru kaynak 43/50 (0,86) · sadakat 0,854**
  (0-5: 4,27; 50/50 cevaplanabilir; JSON özet 0,8569 — 51 değerlendirme) **· doğru ret 24/25 (0,96) · `HATA-LLM`
  0/75 · uydurma 1 (o006) · geçersiz atıf 0 · uyarı 0 · cevaplanabilir ret 0**. Değişen: s001 ✓→✗, s004 ✓→✗, s009 ✗→✓;
  o006 `KOVAN-ret`→`KOVAN-native` (cevap "karşılığı yok / kaynaklarda yok — doğrulanamadı" diyor, hakem 5/5; `ret_mi`
  "karşılığı yok" kalıbını tanımıyor, tek eşleşme 240-kar baş-hüküm penceresi dışında → otomatik "uydurma").
  Eski 30 gerileme: **30/30 `KOVAN-native`** (ac002 2. tur; rr 0,43→0,60), 0 ret/hata, beklenen kaynak 25/30.
  `uzman_kontrolu_20.md` tazelendi (aynı 20 soru; o006 notu). Ayrıntı: `docs/olcum.md` §13.
- **Bitiş ölçütleri (güncel):** 1 (kimlik) ✅ 139/139; 2 (hata/atıf görünür) ✅ — `ret_mi` kalıbı doğal ret
  ifadelerinde genişletilmeli (o006 açığı); 3 (kurulum+testler) ✅ temiz venv 202 paket + Linux CI 1021 OK + Windows
  tam suite 1035 OK / 1 skip + GitHub CI uzak koşusu `44cd49f` başarılı; 4 (bağımsız eval README'de) ⚠️ kısmi —
  sınav seti 4 kez ölçüldü (Dalga 6: 43/50 · 0,854 · 24/25 · HATA 0/75 · o006 notu), hakem aynı modelin ayrı oturumu,
  **uzman kontrolü ≥20 cevap insan işi olarak açık**.

## 8. Dalga 6 sayıları (2026-12-25; ayrıntı `docs/olcum.md` §13)

- **Veri (D2):** 20 açık eserin grafı tamam (19 eser / 4.591 pencere + maine-ident 150; plan 4.717 pencere) →
  `extract_state` **17.457**; temiz graf **162.111 / 123.583**; kanıt→sayfa **%92,6** (114.399); kart **158.065**
  (kart→sayfa 124.009 = %78,5); manifest `counts` **26 kitap / 19.752 chunk / 47.009 varlık / 36.915 ilişki / 48.069 kart**;
  `local_counts` 139 / 87.953 / 162.111 / 123.583 / 158.065 / 87.953; `_all` / lexical / cleaned değişmedi.
- **Kalibrasyon (ayar seti 28+22; 4 dk 05 sn; ölçüm 241,3 sn):** min 0,0715 · p5 0,1681 · medyan 0,9063 · max
  0,9932; OOD min 0,0001 · medyan 0,0613 · p95 0,5611 · max 0,7475 — Dalga 3/4/5 ile birebir aynı → dördüncü
  örtüşme; **0,33 korundu** (`esik_kalibrasyon_dalga6_ortusuk.json|md`).
- **Sınav seti (75 = 50 + 25; 44 dk 41 sn; eşik 0,33; önbellek soğuk):** **doğru kaynak 43/50 (0,86)** (ilk sırada
  36; sayfa ±1 36; ✗: s001, s003, s004, s014, s031, s035, s047) · **sadakat 0,854** (0-5: 4,27; 50/50 cevaplanabilir;
  JSON özet 0,8569 — 51 değerlendirme) · **doğru ret 24/25 (0,96)** (uydurma 1: o006) · **`HATA-LLM` 0/75** ·
  geçersiz atıf 0 · uyarı 0 · sadakatsiz 0 · cevaplanabilir ret **0** · atıfsız native 0. Motor: cevaplanabilir
  `KOVAN-native` 50 (43 1. tur + 7 2. tur); cevapsız `KOVAN-ret` 24 (2 1. tur + 22 2. tur) + `KOVAN-native` 1
  (o006, 2. tur). Değişen: s001 ✓→✗, s004 ✓→✗, s009 ✗→✓; o006 `KOVAN-ret`→`KOVAN-native` (dürüst ret metni;
  hakem 5/5; `ret_mi` kalıbı kaçırdı). 24 satırda hakem sadakati oynadı; kaynak listesi 14 satırda değişti (hepsi
  2. tur); 1. tur kaynakları ve tur dağılımı (45 + 30) aynı. Önceki: Dalga 5: 44/50 · 0,858 · 25/25 · 0 uydurma;
  Dalga 4: 44/50 · 0,831 · 25/25 (s046 ret); Dalga 3: 45/50 · 0,856 · 25/25.
- **Eski 30 gerileme (21 dk 08 sn):** **30/30 `KOVAN-native`** (29 1. tur + ac002 2. tur) · 0 ret · 0 HATA ·
  0 geçersiz atıf · 0 uyarı · fallback 1/30 (ac002) · rr min 0,43 · ort 0,799 · max 1,00 · beklenen kaynak **25/30**
  (xtra1, xtra4, xtra9, xtra10 farklı kitap + xtra18 ayrılan). Tek fark ac002: rr 0,43→0,60, kaynaklar
  `introduction-to-uav-systems s.83-84, s.85` + `flight-dynamics-principles s.298`.

**Dalga 7 kapanış notu (2026-12-25 akşam):**
- **Kod düzeltmesi (`ac59048`, main `c018dc8`):** `hybrid_ask.ret_mi` ondalık nokta düzeltmesi — `LR_RED_KALIPLAR`
  içindeki 3 kalıpta ara metin `[^.]` → `(?:[^.]|\.(?=\d))`; "12.5" artık cümle sonu sayılmıyor. Veri değişmedi
  (D2 sonrası: 26 / 19.752 / 47.009 / 36.915 / 48.069; `local_counts` 139 / 87.953 / 162.111 / 123.583 / 158.065).
  Koordinatör doğrulaması: Dalga 6 sınav JSON'unda tek flip o006; OCR5 ve Dalga 4 sınav setlerinde 0 flip; 89
  kayıtlık önbellekte tek flip o006; `test_ret_kalite + test_cevap_hatti + test_sinav` 121 test OK.
- **H6 — Dalga 7 ölçümü:** kalibrasyon yine örtüştü → **0,33 korundu** (beşinci örtüşme;
  `esik_kalibrasyon_dalga7_ortusuk.json|md`); sınav seti 75: **doğru kaynak 44/50 (0,88) · sadakat 0,83**
  (0-5: 4,15; 50/50 cevaplanabilir; JSON özet 0,8275 — 51 değerlendirme) **· doğru ret 24/25 (0,96) · `HATA-LLM`
  0/75 · uydurma 1 (o009) · geçersiz atıf 0 · uyarı 0 · cevaplanabilir ret 0**. **o006 `KOVAN-ret` ✓** (ret_mi
  düzeltmesi çalıştı); o009 `KOVAN-ret`→`KOVAN-native` (2. tur rr 0,107→0,371 oynaklığı; cevap "kaynaklarda yok"
  diyor, hakem 3,5/5 → otomatik uydurma). s001 ✗→✓, s004 ✗→✓, s005 ✓→✗ (✗ 6: s003, s005, s014, s031, s035, s047).
  Eski 30 gerileme: **30/30 `KOVAN-native`** (29 1. tur + ac002 2. tur; rr 0,60→0,57), 0 ret/hata, beklenen
  kaynak 25/30. `uzman_kontrolu_20.md` tazelendi (aynı 20 soru). Ayrıntı: `docs/olcum.md` §14.
- **Bitiş ölçütleri (güncel):** 1 (kimlik) ✅ 139/139; 2 (hata/atıf görünür) ✅ — `ret_mi` o006'yı yakalıyor;
  o009 tipi "kapsam dışı + 240-kar sonrası kaynaklarda yok" metinleri için kalıp/bağlam genişletmesi açık; 3
  (kurulum+testler) ✅ temiz venv 202 paket + Linux CI 1021 OK + Windows tam suite 1035 OK / 1 skip + GitHub CI
  uzak koşusu `44cd49f` başarılı + ret_mi testleri 121 OK; 4 (bağımsız eval README'de) ⚠️ kısmi — sınav seti 5 kez
  ölçüldü (Dalga 7: 44/50 · 0,83 · 24/25 · HATA 0/75 · uydurma o009), hakem aynı modelin ayrı oturumu, **uzman
  kontrolü ≥20 cevap insan işi olarak açık**.

## 9. Dalga 7 sayıları (2026-12-25 akşam; ayrıntı `docs/olcum.md` §14)

- **Veri + düzeltme:** veri değişmedi (D2 sonrası); `ret_mi` ondalık-nokta düzeltmesi `ac59048` (3 kalıpta
  `[^.]` → `(?:[^.]|\.(?=\d))`; Dalga 6'nın o006 bulgusu; 121 test OK).
- **Kalibrasyon (ayar seti 28+22; 4 dk 31 sn; ölçüm 265,1 sn):** min 0,0715 · p5 0,1681 · medyan 0,9063 · max
  0,9932; OOD min 0,0001 · medyan 0,0613 · p95 0,5611 · max 0,7475 — Dalga 3–6 ile birebir aynı → beşinci
  örtüşme; **0,33 korundu** (`esik_kalibrasyon_dalga7_ortusuk.json|md`).
- **Sınav seti (75 = 50 + 25; 46 dk 44 sn; eşik 0,33; önbellek soğuk):** **doğru kaynak 44/50 (0,88)** (ilk sırada
  36; sayfa ±1 36; ✗: s003, s005, s014, s031, s035, s047) · **sadakat 0,83** (0-5: 4,15; 50/50 cevaplanabilir;
  3×2, 3,5×1, 4×37, 5×10; JSON özet 0,8275 — 51 değerlendirme) · **doğru ret 24/25 (0,96)** (uydurma 1: o009) ·
  **`HATA-LLM` 0/75** · geçersiz atıf 0 · uyarı 0 · sadakatsiz 0 · cevaplanabilir ret **0** · atıfsız native 0.
  Motor: cevaplanabilir `KOVAN-native` 50 (43 1. tur + 7 2. tur); cevapsız `KOVAN-ret` 24 (2 1. tur + 22 2. tur)
  + `KOVAN-native` 1 (o009, 2. tur). **o006 `KOVAN-ret` ✓** (Dalga 6: KOVAN-native/uydurma); o009 `KOVAN-ret`→
  `KOVAN-native` (2. tur rr 0,107→0,371; cevap "kaynaklarda yok" diyor, hakem 3,5/5). s001 ✗→✓, s004 ✗→✓,
  s005 ✓→✗ (3 satır). 22 satırda hakem sadakati oynadı; kaynak listesi 16 satırda değişti (hepsi 2. tur; 15'inde
  kitap kümesi); cevap metni 68 satırda. 1. tur (45 satır) rr/kaynak birebir aynı; 2. turun 30 satırının 26'sında
  rr değişti. Önceki: Dalga 6: 43/50 · 0,854 · 24/25 · uydurma 1 (o006); Dalga 5: 44/50 · 0,858 · 25/25 · 0;
  Dalga 4: 44/50 · 0,831 · 25/25 (s046 ret); Dalga 3: 45/50 · 0,856 · 25/25.
- **Eski 30 gerileme (14 dk 18 sn):** **30/30 `KOVAN-native`** (29 1. tur + ac002 2. tur) · 0 ret · 0 HATA ·
  0 geçersiz atıf · 0 uyarı · fallback 1/30 (ac002) · rr min 0,43 · ort 0,798 · max 1,00 · beklenen kaynak **25/30**
  (xtra1, xtra4, xtra9, xtra10 farklı kitap + xtra18 ayrılan). Tek fark ac002: rr 0,60→0,57; kaynaklar
  `introduction-to-uav-systems s.85 (0,57)`, `s.83-84 (0,54)`, `s.134 (0,25)` (Dalga 6'da flight-dynamics-principles
  s.298 de vardı); `ret_mi` düzeltmesi gerilemeye dokunmadı.

**Dalga 8 kapanış notu (2026-12-26):**
- **Kod düzeltmesi (`51aec3d`, main):** `ret_mi` D8 — kapsam-dışı ret girişi için iki kalıp (`bilgi uzay\w* … disinda(dir)`,
  `korpus\w* … disinda(dir)`) + `_RET_KARSITLIK_RE`'ye "ancak/ama/fakat/bununla birlikte/yine de … karşılıyor/
  cevaplıyor/yanıtlıyor/açıklıyor" karşıtlığı (s043 korunur). Doğrulama: Dalga 7 JSON'unda tek flip o009; Dalga 6/5'te
  yeni flip 0; 92 cevap önbellekte tek flip o009; `test_ret_kalite + test_cevap_hatti + test_sinav` **123 test OK**.
  Veri değişmedi (D2 sonrası: 26 / 19.752 / 47.009 / 36.915 / 48.069; `local_counts` 139 / 87.953 / 162.111 / 123.583 / 158.065).
- **H6 — Dalga 8 ölçümü:** kalibrasyon yine örtüştü → **0,33 korundu** (altıncı örtüşme;
  `esik_kalibrasyon_dalga8_ortusuk.json|md`); sınav seti 75: **doğru kaynak 44/50 (0,88) · sadakat 0,848** (0-5: 4,24;
  50/50 cevaplanabilir; JSON özet 0,851 — 51 değerlendirme) **· doğru ret 24/25 (0,96) · `HATA-LLM` 0/75 · uydurma 1
  (o015) · geçersiz atıf 0 · uyarı 0 · cevaplanabilir ret 0**. **o009 `KOVAN-ret` ✓** (D8 kuralı; 2. tur rr 0,198);
  o015 `KOVAN-ret`→`KOVAN-native` (2. tur rr 0,521; LLM G1 kartındaki A380-100 262 ft'den ≈79,9 m türetti, varyant
  farkını not etti; hakem 5/5 → otomatik uydurma). Doğru kaynak ✗ listesi değişmedi (s003, s005, s014, s031, s035, s047).
  Eski 30 gerileme: **30/30 `KOVAN-native`** (ac002 2. tur; rr 0,57→0,53), 0 ret/hata, **1 geçersiz atıf/uyarı (xtra14
  yanlış pozitif `[K7]`)**, beklenen kaynak 25/30. `uzman_kontrolu_20.md` tazelendi (aynı 20 soru). Ayrıntı:
  `docs/olcum.md` §15.
- **B3 — denetçi istemiyle ikinci hakem geçişi:** 51 puanlanmış cevap; standart 0,8510 (4,2549) → denetçi 0,8451
  (4,2255); 16/51 satırda fark (7 yukarı, 9 aşağı), sadakatsiz (<0,6) 0/0, hata 0. Bağımsız model DEĞİL — aynı modelin
  (Deepseek V4.1 Flash) ayrı oturumu + sıkı denetçi istemi; dış uç `KOVAN_HAKEM_URL` ile mümkün.
- **Bitiş ölçütleri (güncel):** 1 (kimlik) ✅ 139/139; 2 (hata/atıf görünür) ✅ — `ret_mi` D8 o009'u yakalıyor;
  `atif_denetle` "Örnek 7-2" → `[K7]` yanlış pozitifi ve 2. tur oynaklığı açık; 3 (kurulum+testler) ✅ temiz venv 202
  paket + Linux CI 1021 OK + Windows tam suite 1054 OK / 1 skip + GitHub CI başarılı + ret_mi testleri 123 OK;
  4 (bağımsız eval README'de) ⚠️ kısmi — sınav seti 6 kez ölçüldü (Dalga 8: 44/50 · 0,848 · 24/25 · HATA 0/75 ·
  uydurma o015), denetçi istemi geçişi yapıldı, hakem aynı model ailesi, **uzman kontrolü ≥20 cevap insan işi olarak açık**.

## 10. Dalga 8 sayıları (2026-12-26; ayrıntı `docs/olcum.md` §15)

- **Veri + düzeltme:** veri değişmedi (D2 sonrası); `ret_mi` D8 kuralı `51aec3d` (kapsam-dışı ret girişi
  `bilgi uzay… dışında` / `korpus… dışında` + "ancak … karşılıyor/cevaplıyor/yanıtlıyor/açıklıyor" karşıtlığı; Dalga 7'nin
  o009 bulgusu; 123 test OK).
- **Kalibrasyon (ayar seti 28+22; 13 dk 30 sn duvar; ölçüm 801,1 sn — soğuk yükleme yoğunluk nedeniyle yavaş):** min
  0,0715 · p5 0,1681 · medyan 0,9063 · max 0,9932; OOD min 0,0001 · medyan 0,0613 · p95 0,5611 · max 0,7475 — Dalga
  3–7 ile birebir aynı → altıncı örtüşme; **0,33 korundu** (`esik_kalibrasyon_dalga8_ortusuk.json|md`).
- **Sınav seti (75 = 50 + 25; 37 dk 49 sn; eşik 0,33; önbellek soğuk):** **doğru kaynak 44/50 (0,88)** (ilk sırada 36;
  sayfa ±1 37; ✗: s003, s005, s014, s031, s035, s047) · **sadakat 0,848** (0-5: 4,24; 50/50 cevaplanabilir; 3×1,
  3,5×2, 4×33, 5×14; JSON özet 0,851 — 51 değerlendirme) · **doğru ret 24/25 (0,96)** (uydurma 1: o015) ·
  **`HATA-LLM` 0/75** · geçersiz atıf 0 · uyarı 0 · sadakatsiz 0 · cevaplanabilir ret **0** · atıfsız native 0.
  Motor: cevaplanabilir `KOVAN-native` 50 (43 1. tur + 7 2. tur); cevapsız `KOVAN-ret` 24 (2 1. tur + 22 2. tur) +
  `KOVAN-native` 1 (o015, 2. tur). **o009 `KOVAN-ret` ✓** (2. tur; rr 0,198); o015 `KOVAN-ret`→`KOVAN-native` (2. tur
  rr 0,521; G1 kartındaki A380-100 262 ft'den ≈79,9 m; hakem 5/5 → otomatik uydurma). Doğru kaynak sonucu değişen yok;
  ilk sırada s001 T→F, s009 F→T; sayfa ±1 s004 F→T; 19 satırda hakem sadakati oynadı; kaynak listesi 13 satırda
  değişti (hepsi 2. tur; 12'sinde kitap kümesi); 1. tur (45 satır) rr/kaynak birebir aynı; 2. turun 30 satırının
  24'ünde rr değişti. Önceki: Dalga 7: 44/50 · 0,83 · 24/25 · uydurma 1 (o009); Dalga 6: 43/50 · 0,854 · 24/25 ·
  uydurma 1 (o006); Dalga 5: 44/50 · 0,858 · 25/25 · 0; Dalga 4: 44/50 · 0,831 · 25/25 (s046 ret); Dalga 3: 45/50 ·
  0,856 · 25/25.
- **Hakem istem duyarlılığı (B3; 51 cevap; 15 dk 16 sn):** standart 0,8510 (4,2549; 0-1: 0,6×1 · 0,7×2 · 0,8×33 ·
  1,0×15) → denetçi 0,8451 (4,2255; 0,6×2 · 0,7×1 · 0,8×34 · 1,0×14); 16/51 satır fark (7 yukarı: s009, s011, s026,
  s034, s037, s039, s048; 9 aşağı: s017, s018, s023, s035, s041, s043, s044, s045, s046); sadakatsiz 0/0; hata 0;
  desteklenmeyen iddia 120→128. Bağımsız model değil (aynı modelin ayrı oturumu + denetçi istemi).
- **Eski 30 gerileme (19 dk 28 sn):** **30/30 `KOVAN-native`** (29 1. tur + ac002 2. tur) · 0 ret · 0 HATA ·
  **1 geçersiz atıf / 1 uyarı (xtra14 `[K7]` yanlış pozitifi)** · fallback 1/30 (ac002) · rr min 0,43 · ort 0,797 ·
  max 1,00 · beklenen kaynak **25/30**. Tek oynaklık ac002: rr 0,57→0,53; kaynaklar feedback-systems s.353 (0,53),
  introduction-to-uav-systems s.85 (0,49), s.83-84 (0,40). `ret_mi` D8 düzeltmesi gerilemeye dokunmadı.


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

## 2. H1–H18 durum tablosu

| No | Hata (kısa) | Durum | Kanıt (dosya / test / çıktı) | Kalan / sınır |
|---|---|---|---|---|
| **H1** | 21 eser yanlış etiketli; `verify_corpus` tek kelimeye bakıyor | ✅ **kapandı** | `scripts/kimlik.py` (başlık+yazar, üç sonuç), `kimlik_uret.py`, `kimlik_tasi.py` (kuru varsayılan; 16 ad + 6 ayrılan), `verify_corpus.py` yeniden; `tests/test_kimlik.py` 36 test; `kimlikler.json`: **139 eser** — dogrulandi 128, **insan-baksin 11**, reddedildi 0; `sources/ayrilan/` 6 eser (NEDEN.md); taşıma `_bak_tasima_20261223_155355` (`docs/kimlik.md`, `docs/veri_guncelleme_2026-12-23.md` §2-3) | 11 `insan-baksin` kayıt için insan onayı (9 yeni + `aircraft-performance-and-design`, `robust-adaptive-control`); planın "doğru etiketli 10 eser elle kontrol" adımı ayrıca belgelenmedi |
| **H2** | LLM hatası sessiz boş cevap | ✅ **kapandı** | `KovanLLM`/`ask_kovan.answer` `LLMHatasi`; `hybrid_ask` `motor=HATA-LLM`, `[MOTOR: HATA — LLM: <sebep>]`; `lightrag_ingest.llm_func` hata/boş → `RuntimeError`; `tests/test_cevap_hatti.py` (56 test) + `test_ret_kalite.py` | — (canlı: sınav 0/75, gerileme 0/30 HATA) |
| **H3** | LightRAG yedeği korpusu temsil etmiyor (7 parça) | ✅ **kapandı** | LightRAG **varsayılan yoldan çıkarıldı** (`--motor lightrag` / `KOVAN_MOTOR` / `config engine` ile isteğe bağlı; `index/lightrag` silinmedi). Varsayılan: **ikinci arama turu** — TR→EN terim çevirisi + FTS5 lexical + graf komşusu kartları + rerank; hâlâ eşik altıysa dürüst ret (`KOVAN-ret`, LLM cevabı yok) (`docs/cevap_hatti.md`) | Çeviri LLM'e bağlı; ikinci tur kart komşuluğu birebir ad/kelime örtüşmesiyle (ek anlam eşlemesi yok) |
| **H4** | `requirements.txt` kurulamıyor (`torch+cu126` PyPI'da yok; eksik ofis/medya paketleri) | ✅ **kapandı (dry-run düzeyinde)** | `--extra-index-url https://download.pytorch.org/whl/cu126` + 202 tam pin (8. tur ekleri + 4 geçişli pin); `kur_kovan.py --kur/--kuru` + `requirements_denetle`; boş venv dry-run **Resolved 202** (Windows), Linux cu126 **217**, Linux CPU **202**; mevcut venv `Would make no changes`; `tests/test_kurulum.py` 11 test; `.github/workflows/ci.yml` | **Tam kurulum (torch ~2,5 GB) denenmedi**; CI GitHub'da uzak koşulmadı (YAML + yerel çözümleme doğrulandı) |
| **H5** | CLI cevabı 900 karakterde kesiyor | ✅ **kapandı** | `ask_kovan.py` / `hybrid_ask.py` tam cevap; `--kisa` isteğe bağlı (kesildi notu); `docs/cevap_hatti.md` | — |
| **H6** | Eval döngüsel (eşik + fallback + ölçüm aynı 30 soru) | ✅ **kapandı (hakem kısmi, uzman açık)** | Ayar seti (28+22) ↔ sınav seti (50+25) ayrı; `esik_kalibrasyon.py` varsayılanı `eval/ayar_seti.yaml` (sınav setini reddeder); `sinav_eval.py` üç puan + `hakem_puanla.py`; **Dalga 3:** kalibrasyon ayar setiyle denendi → dağılımlar örtüştü (`max_ood 0,7475 ≥ min_native 0,0715`), **0,33 korundu**; sınav: doğru kaynak **45/50**, sadakat **0,856** (0-5 4,28), doğru ret **25/25**, HATA-LLM **0/75**, geçersiz atıf 0; eski 30 gerileme: 30/30 native, 0 ret/hata, beklenen kitap 25/30 (+xtra18 ayrılan); `docs/olcum.md`, `docs/sinav_seti.md` | **Uzman kontrolü ≥20 cevap yapılmadı** (`uzman_kontrolu_20.md` hazır); hakem bağımsız ikinci model değil (aynı gateway, ayrı oturum + hakem istemi); ayar setiyle güvenli eşik aralığı çıkmadı |
| **H7** | Graf temizliği kitaplar arası bağı siliyor; TR/EN eş anlam ayrı | ✅ **kapandı** | `graf_norm.py`: kaynak listesi birleştirme (`kaynaklar`, `kitaplar`, `ek_aciklamalar`), `scripts/es_anlam.json` elle onaylı (55 kayıt birleşti), kartlarda `kaynaklar`/`kaynak_kitaplar`; Dalga 2: **3.727 çok kaynaklı varlık / 60 ilişki**; `Uçak` kartı **34 kaynak kitap**; `space_explore card "Aircraft"` aynı kart; `tests/test_graf_norm.py` (`docs/graf_butunlugu.md`, `docs/veri_guncelleme_2026-12-23.md` §7) | 22 açık eserin grafı yok (aşağıda); otomatik eş anlam yok (elle tablo) |
| **H8** | İkinci petek eski indeks (83 chunk, 500-kar kesik) | ✅ **kapandı** | Stamp `chunk_surum=v2` + `model=bge-m3`; tazelik kararı 5 adım; `makine-ogrenmesi` yeniden gömüldü: **276 chunk** (83 → 276), 926 varlık / 868 ilişki, **905 kart**, lexical 0,5 MB; `tests/test_vektor_meta.py` | — |
| **H9** | Ana yolda ret ve atıf denetimi yok | ✅ **kapandı** | `hybrid_ask.ret_mi` (ret imzaları + "Kaynaklarda yok" kalıbı; ilk 500 karakter), `ask_kovan.atif_denetle` ([K#]/[G#] aralık denetimi, `gecersiz_atif`, uyarı etiketi); `KOVAN-ret` motoru; `tests/test_cevap_hatti.py` | Canlı: sınav 75'te geçersiz atıf 0, 25/25 cevapsız dürüst ret; gerileme 0 uyarı |
| **H10** | Yedek cevapta yanlış kaynak listesi | ✅ **kapandı** | Kaynak listesi cevabı üreten motordan: K blokları prompt'a giren `hit_idx`'ten (`kovan_cevap` meta); 2. turda ikinci tur hit'leri; LightRAG dalında `sources=[]` + açık not ("sayfa kanıtı vermiyor; elenen adaylar kaynak olarak gösterilmez") | — |
| **H11** | Panel yabancı origin'den yükleme kabul ediyor; yarım yükleme "başarılı"; boyut sınırı yok | ✅ **kapandı** | `scripts/kovan_panel.py`: Host/Origin/Sec-Fetch-Site denetimi (403), oturum anahtarı (rastgele/`--anahtar`; HTML'e gömülü; `X-Kovan-Anahtar`/`?anahtar=`/çerez; yoksa 401), 200 MB sınır (`--max-boyut`; 413), yarım yükleme 400 + geçici dosya silinir, eksik/chunked CL 411, dosya adı sertleştirme (`.env` gizli kalır, `CON` → `_CON`); `tests/test_panel.py` **29 test**; `docs/panel.md` | — (panel eski süreçle ayaktaysa yeni kod merge sonrası yeniden başlatılmalı) |
| **H12** | Bir kitap başarısız olsa da çıkış kodu 0; eski indeks ezilebiliyor | ✅ **kapandı** | `build_vector_index.py`: `hatalar` listesi, per-book dosyalar yalnız başarılı encode sonrası atomik, `_all` yalnız hatasız yazılır, hata varsa çıkış 1 + `HATA: ... hatali eserler` (`docs/graf_butunlugu.md` H12; `tests/test_vektor_meta.py`) | — |
| **H13** | `.env.example` boş kullanıcı adı → giriş reddi | ✅ **kapandı** | `.env.example` `KOVAN_GATEWAY_USER=opencode`; `kovan_llm.py` boş kullanıcı adını yok sayıp `opencode`a düşer; boş URL → varsayılan; `tests/test_kovan_llm.py` | — |
| **H14** | Kararsız test: süre eşitliği (`test_medya.py:252`) | ✅ **kapandı** | 8. turda düzeltildi; Dalga 1'de doğrulandı ve smoke testine de `>= 0.0` eklendi; `test_medya.py` **3/3 koşu OK** (28 test; 36,3 / 36,9 / 25,5 sn) | — |
| **H15** | `config.yaml` ayarları okunmuyor | ✅ **kapandı** | `ask_kovan.ayarlar`: `engine`, `reranker.top_k_after` (1-20), `query.context_budget_tokens`, `query.hard_cap_tokens`, `query.cache`; şablon yalnız etkili anahtarlar (`templates/config.template.yaml`); canlı `config.yaml`: `top_k_after: 3`, `cache: true` — ikisi de ölçümde etkiliydi (3 kaynak/cevap; önbellek dosyası oluştu); `tests/test_cevap_hatti.py` | — |
| **H16** | Ham grafta 892 bozuk satır; 316 ontoloji dışı ilişki | ✅ **kapandı** | `graf_norm.py`: karantina `graph_bozuk.jsonl` **892 kayıt / 439 benzersiz hash**; 379'u yeniden çıkarıldı (state'ten düşürme + idempotent işaret); ontoloji dışı **31** ilişki `graph_edges_ontoloji_disi.jsonl`'de (316'nın 280'i kanonik tipe eşlendi); temiz grafta yalnız 6 kanonik ilişki tipi (KOSULLAR 20.799 … ETKILER 11.658); `graph_norm_raporu.json`; `tests/test_graf_norm.py` | Ontoloji dışı entity tipleri ayrılmadı (kapsam dışı) |
| **H17** | Argümansız `hybrid_ask.py` çöküyor | ✅ **kapandı** | `hybrid_ask.py` / `ask_kovan.py`: argümansız → `usage` + `hata: soru gerekli ...`, çıkış **2** (traceback yok); `--help` 0; `tests/test_cevap_hatti.py` | — |
| **H18** | Kalite kapısının reddettiği 5 OCR kitabı aramada; yeniden OCR sürüyordu | ✅ **kapandı** | 5 kitap `marker_dilimli` ile yeniden OCR edildi; 4'ü cleaned'da (`jpl-85-29-…`, `aeroelasticity`, `agard-cp-470-…`, `davis-nonlinear-…`), `optimal-state-estimation` **ayrıldı** (Lewis kopyası: `optimal-estimation-frank-lewis` kaldı); state kapsaması eksik 0; `kimlikler.json` filtresi: **29 eser (12 kişisel + 17 belirsiz) graf/kart/paket/cevap dışı** (`batch_extract`, `graf_norm`, `build_fact_cards`, `space_pack`, `ask_kovan`/`hybrid_ask`) | Yeni 55 eserin **7 bozuk-OCR/sessiz-yiğin PDF'i** yeniden OCR edilmedi (native metinle alındı, `kalite.uygun=false` notu); yeni açık 26 eserden **22'sinin grafı** çıkarılmadı (4.938 pencere ≈ 6,2 saat) |

## 3. Plan "Hedef ve bitiş ölçütleri" — durum

| Bitiş ölçütü (plan.md) | Durum | Kanıt / dürüst not |
|---|---|---|
| **Korpustaki her eserin kimliği, kendi kapak veya künye sayfasındaki başlık ve yazarla doğrulanmış.** | ⚠️ **Kısmen** | `kimlikler.json` 139 eser: **128 `dogrulandi`**, **11 `insan-baksin`**, 0 `reddedildi`; 16 yanlış etiket gerçek adına taşındı, 6 eser `sources/ayrilan/`'a. 11 kayıt (9 yeni + 2 eski) insan onayı bekliyor; "doğru etiketli 10 eser elle kontrolü" ayrıca belgelenmedi. |
| **LLM hatası, boş cevap ve geçersiz atıf kullanıcıya açıkça hata veya uyarı olarak görünüyor.** | ✅ **Sağlandı** | H2 (`HATA-LLM`, `LLMHatasi`), H9 (ret imzaları, `KOVAN-ret`, `gecersiz_atif` + uyarı etiketi) `tests/test_cevap_hatti.py` ile sınanıyor; canlı Dalga 3: sınav 75'te HATA-LLM 0, geçersiz atıf 0, 25/25 cevapsız dürüst ret; gerileme 30'da 0 hata/0 uyarı. |
| **`requirements.txt` temiz bir ortamda kuruluyor ve bütün testler geçiyor.** | ⚠️ **Kısmen (güçlü kanıt)** | Çözümleme: boş venv dry-run **202 paket** (Windows), Linux cu126 217 / CPU 202; mevcut venv pinlerle birebir. **Tam kurulum (torch cu126 ~2,5 GB) denenmedi**; GitHub CI uzak koşusu yapılmadı (YAML statik + yerel çözümleme doğrulandı). Testler: Kapı 2 **925 test OK** (548 sn); Dalga 3'te `test_sinav.py`'ye +4 test (25→29; toplam **929 beklenir**, Kapı 3'te koordinatör doğrular). |
| **Eval, eşik ayarında kullanılmamış sorularla ölçülmüş ve sonuç README'ye yazılmış.** | ⚠️ **Kısmen (hakem + uzman kısmi)** | Sınav seti (50 cevaplanabilir + 25 cevapsız) eşik ayarında **kullanılmadı** (kodla zorlanır) ve gerçek LLM ile ölçüldü: doğru kaynak 45/50, sadakat 0,856, doğru ret 25/25, HATA-LLM 0/75; sonuç README'ye ve `docs/olcum.md`'ye yazıldı; ham cevaplar `sinav_eval_2026-12-23.json|.md`. **Hakem** aynı modelin ayrı oturumu + hakem istemidir (bağımsız ikinci sağlayıcı değil); **uzman kontrolü ≥20 cevap** insan işi olarak açık (`uzman_kontrolu_20.md`). Eşik ayarı yeni ayar setiyle örtüştüğü için eski **0,33** korundu (sınav seti eşikte kullanılmadı). |

## 4. Kalan açıklar (öncelik sırasıyla)

1. **22 açık eserin grafı yok** — yeni açık 26 eserden 4'ü (britting, duke, heffley, johnson-dynamics)
   graf/karta girdi; kalan **22 eserin 4.938 penceresi** (4000-kar) çıkarılmadı (~13,6 chunk/dk → ~6,2 saat).
   Komutlar: `python scripts\batch_extract.py` (öncelik 1 açık eserler önce; `--book <slug>` veya toplu)
   → `python scripts\graf_norm.py` → `kanit_sayfa.py` → `build_fact_cards.py` → `kart_sayfa.py` →
   `space_pack.py` (kartlar yalnız grafi olan eserler için üretildi). `kisisel`/`belirsiz` 29 eser
   (4.518 pencere) H18 gereği otomatik atlanır.
2. **Uzman kontrolü ≥20 cevap** (insan) — `outputs\testler\uzman_kontrolu_20.md` hazır, doldurulmadı
   (15 cevaplanabilir + 5 cevapsız; 15 farklı eser).
3. **7 bozuk-OCR kitabı** (`barfoot-state-estimation-for-robotics`, `duke-linear-aircraft-model`,
   `heffley-mnich-minimum-complexity-helicopter-model`, `nguyen-stall-post-stall-simulator-study`,
   `luukkonen-modelling-and-control-of-quadcopter`, `diebel-representing-attitude`,
   `maine-iliff-identification-of-dynamic-systems`) native metin katmanıyla indeksli; kalite notu
   `_meta.json`'da. Yeniden OCR isteğe bağlı (GPU'da saatler).
4. **Görsel tasvirleri kapalı** — 55 yeni eserde `KOVAN_GOMULU_GORSEL_TASVIR=0` (8.169 görsel dosyası
   `sources/figures/<slug>/`, md'de `[görsel: …]` işareti; 0 tasvir; vision çağrısı 180 sn'de yanıt
   vermemişti). Açık 26 eser için ayrı bir koşuda açılabilir.
5. **11 `insan-baksin` kimlik kaydı** (insan onayı): `astrom-murray-feedback-systems`,
   `faa-iph-instrument-procedures-handbook`, `lemmon-advanced-control-systems`,
   `liberzon-calculus-of-variations-and-optimal-control-theory`,
   `optimal-and-learning-control-for-autonomous-robots`, `rawlings-model-predictive-control`,
   `sola-a-micro-lie-theory`, `sola-quaternion-kinematics-for-the-error-state-kf`,
   `sontag-mathematical-control-theory` + `aircraft-performance-and-design`, `robust-adaptive-control`.
6. **Kurulum / CI:** tam paket kurulumu (torch cu126) denenmedi; `.github/workflows/ci.yml` ilk kez
   GitHub'da koşulmadı (statik + yerel çözümleme doğrulandı; ilk uzak koşuda Ubuntu'ya özel sürpriz
   çıkabilir). Python 3.11/3.12 gerekir (3.13+ `magika`/`onnxruntime` piniyle uyumsuz).
7. **Eşik kalibrasyonu:** ayar setiyle güvenli aralık çıkmadı (in-domain min 0,0715 ↔ OOD max 0,7475);
   0,33 korundu. Ayar setinin zayıf in-domain soruları (a018, a022, a011, a020) ve yüksek skorlu
   OOD'ları (Rafale hızı 0,7475; dizel BMEP 0,5717; Leishman alıştırması 0,3594) gözden geçirilip
   set güncellenirse kalibrasyon **sınav seti kullanılmadan** yinelenebilir.
8. **Hakem bağımsızlığı:** `KOVAN_HAKEM_URL` ile farklı bir model/sağlayıcı verilip yalnız hakem
   puanı yeniden koşulabilir (cevaplar JSON'da; ~10-15 dk).
9. **Eski 30 soru (`eval/questions.yaml`)**: `kaynak_yer` insan onayı hâlâ boş; xtra18 ayrılan
   `optimal-state-estimation`'a işaret ediyor (dosya değiştirilmedi; gerilemede "kaynak ayrıldı"
   notuyla ayrı sayıldı); xtra1/xtra4/xtra9/xtra10 beklenen kitap dışından cevaplandı (gerileme
   raporunda şeffaf). Bu dosya artık yalnız gerileme testidir.
10. **Doküman borcu (Ajan 4 notu):** `docs/grinder.md`, `docs/space_paketi.md`,
    `templates/SPACE_GUIDE.template.md` güncellemeleri bu dalgada yapılmadı.
11. **LightRAG:** verisi `index/lightrag` altında duruyor (silinmedi); yalnız `--motor lightrag` ile
    çalışır, bakımı yapılmıyor. **GraphRAG yarışı / Kaldıraç 2-4** karar günlüğünde ertelendi.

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

# KOVAN P4-B — Veri Onarımı ve Kanıt→Sayfa Eşlemesi (2026-12-21)

**Space:** `D:\kovan\spaces\aero-control` · **Runtime:** `runtime/` · **Durum:** tamamlandı, 109/109 test OK.

Bu iş paketinde (2. tur) dört kitabın sayfa işaretleri onarıldı, vektör indeksi (`_all` dahil) yeniden üretildi,
TOC `_meta.json` `table_of_contents` ile zenginleştirildi, kenar kanıtlarından sayfa eşlemesi çıkarıldı ve
`space_explore.py entity` çıktısı sayfa göstermeye başladı. İçerik metnine (kitap sözleri) dokunulmadı; sayfa
işaretleri dışındaki md içeriği birebir korundu.

---

## 1. Özet — öncesi / sonrası

| Ölçüt | Önce | Sonra |
|---|---|---|
| Kitap / md dosyası | 46 / 46 | 46 / 46 |
| Sayfa işaretli kitap | 42 / 46 | **46 / 46** |
| Toplam `<!-- s.N -->` işareti | 24.647 | **25.504** (+857) |
| Onarılan 4 kitabın işaretleri | heli 315 `<span>`; diğer 3'ü 0 | heli 595 · intro-uav 286 · optimal 263 · naval 28 |
| `index/vector/_all` chunk / satır | 22.477 | **22.298** (−179) |
| `_all.npy` | (22.477, 1024) float32 · 92.065.920 bayt | **(22.298, 1024)** float32 · 91.332.736 bayt |
| Sayfasız (`p0=0`) chunk | 1.264 (heli 587 · intro-uav 361 · optimal 290 · naval 26) | **0** |
| Birebir kopya chunk (`_all`, aynı `text`) | 12 fazla satır (4 grup) | **0** (ilk kopya kaldı; 12 düşürüldü; per-book dosyalarda 12 duruyor) |
| 4 kitabın chunk sayısı | 1.264 (587 / 361 / 290 / 26) | **1.097** (559 / 275 / 242 / 21) |
| `index/toc.jsonl` satır | 1.462 (158.554 bayt) | **1.530** (169.716 bayt; +68) |
| TOC `page=0` satır | 1.419 (4 kitap) | **0** (tüm satırlar sayfalı) |
| `index/edge_pages.tsv` | yok | **65.873 satır**; 58.310 eşleşen (%88.5), hepsi sayfalı; 7.563 eşleşmeyen (%11.5) |
| `entity` ilişki satırı | `· kitap · "kanıt"` | `· kitap s.N · "kanıt"` (sayfa yoksa eski biçim) |
| Varlık / ilişki / kart | 88.000 / 65.873 / 82.947 | 88.000 / 65.873 / 82.947 (değişmedi) |
| Ham PDF | 43 | 43 (değişmedi) |

Manifest (`manifest.json`, 15:53:03 koşusu): `books 46 · chunks 22.298 · entities 88.000 · relations 65.873 · cards 82.947`;
boyutlar `sources 1.731,9 · cleaned 51,9 · index 812,8 · outputs 89,6 MB`; `notes` TOC zenginleştirmesini ve
`p0=0` chunk olmadığını belirtir.

---

## 2. Yedek ve geri alma

- **Yedek konumu:** `C:\Users\108097\AppData\Local\Temp\ivmex\veri_yedek_2026-12-21\`
  (162 dosya, 219,8 MB; `backup_manifest.json` sha256 özetleriyle birlikte).
- **Yedeklenenler:** 4 onarım kitabının `cleaned\<kitap>\` klasörü (md + `_meta.json` + resimler), `index\vector\*`
  tamamı (94 dosya, 201,2 MB), `manifest.json`, `SPACE_GUIDE.md`, `README.md`, `index\toc.jsonl`,
  `index\space_map.json`, `index\entity_index.tsv`.
- **Geri alma adımları (gerekirse):**
  1. `veri_yedek_2026-12-21\cleaned\<4 kitap>\*` → `D:\kovan\spaces\aero-control\cleaned\<4 kitap>\` (üzerine yaz).
  2. `veri_yedek_2026-12-21\index\vector\*` → `...\index\vector\` (üzerine yaz; eski `_all.npy`/`_all.meta.jsonl` dahil).
  3. `veri_yedek_2026-12-21\manifest.json`, `SPACE_GUIDE.md`, `README.md`, `index\toc.jsonl`, `index\space_map.json`,
     `index\entity_index.tsv` → space köküne geri kopyala; `index\edge_pages.tsv`'yi sil (önce yoktu).
  4. Script tarafı: `scripts\kanit_sayfa.py` ve `tests\test_kanit_sayfa.py` kaldırılır; `space_pack.py` ve
     `space_explore.py` değişiklikleri geri alınırsa eski davranış döner (yeni `space_pack.py` eski space'te de
     `_meta.json` bulunan kitaplarda TOC'u zenginleştirir — istenmezse `space_pack.py` eski sürümü kullanılmalı).
  5. İsteğe bağlı: `python scripts\space_pack.py D:\kovan\spaces\aero-control` ile paket yeniden üretilir.
- **Uyarı:** Yedek geçici `AppData\Local\Temp\ivmex` altındadır; kalıcı gerekiyorsa başka bir yere kopyalayın.

---

## 3. Sayfa işareti onarımı (4 kitap)

Yöntem: `repair_md_final.py` (temp sürücü; yedekteki orijinal md'den deterministik). İşaret biçimi
`<!-- s.N -->`: satır başında, öncesi/sonrası boş satır, CRLF korunur, **1-tabanlı** sayfa (native kitapların
`page_id + 1` geleneği; `build_vector_index.chunk_book` `<!--\s*s\.(\d+)\s*-->` ile böler).

| Kitap | Önce | Yöntem | Sonra |
|---|---|---|---|
| `helicopter-performance-stability-and-control` | 315 `<span id="page-N-0"></span>` (N 0..599; hepsi 2. indeks 0); s.1..600 dışındaki 285 sayfa boşlukta; 6+ sayfa aralıklı 108 boşluk | Span'lar `<!-- s.N+1 -->`'e çevrildi; ilk span'dan önceki "THIRD EDITION" metni için ilk işaret dosya başına taşındı; ayrıca pypdf metniyle boşluk sayfaları hizalandı (5–12 token'lık tam pencereler, artan sırada) | **595 işaret**, s.1..s.615 (artan, tekil); PDF 616 sayfa → 595'i işaretli; 280/301 boşluk sayfası bulundu (%93,0; 21 sayfa: 129, 135, 146, 165, 196, 207, 215, 219, 220, 224, 249, 259, 309, 326, 355, 359, 449, 467, 476, 597, 615) |
| `introduction-to-uav-systems` | 0 işaret | `_meta.json` TOC (376 girdi) ↔ md başlıkları (377) difflib hizalama (ratio 0,996; "Part Five" + "Data Links" → TOC "Part Five Data Links" birleştirme kuralı); her sayfanın en erken başlığı önüne işaret (191 aday); sonra pypdf ile 95/95 boşluk sayfası hizalandı (%100) | **286 işaret**, s.1..s.286 (PDF 286 sayfa, tam kapsam) |
| `optimal-estimation-frank-lewis` (meta adı `optimal-control-theory-an-introduction_meta.json`) | 0 işaret | TOC 532 ↔ md 532 başlık (ratio 1,0) → her sayfanın en erken başlığı önüne işaret. PDF taranmış (pypdf metin katmanı 0) | **263 işaret**, s.1..s.372 |
| `aerodynamics-for-naval-aviators` | 0 işaret | TOC 32 girdi (3'ünde `heading_level` None → level 2) ↔ 34 md başlığı (`concat` ile "CHAPTER III" + alt başlık eşleşmeleri) + `![](_page_N_...)` görsel referansları (0-tabanlı N → s.N+1) birleşimi | **28 işaret**, s.1..s.42 |

**İçerik korunumu:** İşaretler/span'lar çıkarılıp whitespace normalize edilince yeni md, yedekteki md ile
birebir aynı (4/4 `True`). Dosya boyu farkları yalnız eklenen işaretlerdir: heli +356, intro-uav +5.052,
optimal +4.651, naval +471 karakter.

**Neden PDF hizalama birincil yöntem değil:** `optimal-estimation` ve `aerodynamics-for-naval-aviators` PDF'leri
taranmış (metin katmanı yok); `helicopter...` ve `introduction-to-uav-systems` PDF'lerinde pypdf metni olsa da
başlık/header gürültüsü ve blok sırası yüzünden başlık-token hizalaması güvenilir değildi (intro-uav'da ~%60
bulundu, çoğu 2–4 sayfa kaydı). Bu yüzden birincil yöntem `_meta.json` TOC / span / görsel referans hizalaması;
pypdf yalnız boşluk sayfaları için doğrulama amaçlı kullanıldı.

**Chunk etkisi (`build_vector_index.chunk_book` ile önizlendi ve uygulandı):**

| Kitap | Eski chunk | Yeni chunk | p0 aralığı | p1_max | min / p50 / max metin (kar) | >5000 kar chunk | p0=0 / p0>p1 |
|---|---:|---:|---|---:|---|---:|---:|
| heli | 587 | **559** | 1..615 | 615 | 134 / 2.143 / 11.418 | 8 | 0 / 0 |
| intro-uav | 361 | **275** | 1..286 | 286 | 30 / 2.564 / 7.482 | 15 | 0 / 0 |
| optimal | 290 | **242** | 1..372 | 372 | 258 / 2.152 / 14.774 | 23 | 0 / 0 |
| naval | 26 | **21** | 1..41 | 42 | 35 / 2.685 / 5.302 | 1 | 0 / 0 |

Not: heli'nin md/PDF'i gerçekte "Fiber Reinforced Composites" (P.K. Mallick) içeriğidir (bkz. §10); sayfa
işaretleri bu md'nin kendi sayfalarına göredir. Sayfa başına birden çok başlık düşen yerlerde bloklar büyüdüğü
için heli'de bazı chunk'lar 10.000+ karakterdir (en büyüğü 11.418; işaret yoğunluğu 315 → 595'e çıktı).

---

## 4. Vektör indeksi yenileme

- **Yöntem:** `runtime/scripts/build_vector_index.py` yalnız import edildi (`chunk_book` ve model/encode
  parametreleri aynı); `main()` **koşulmadı** (sonunda `outputs/testler/retrieval_full.md` yazıyor). Temp sürücü:
  `veri_onarim_2026-12-21\reindex_4books.py`.
- **Model:** yerel `BAAI/bge-m3` snapshot'ı (`D:\kovan\models\hf\hub\models--BAAI--bge-m3\...`), `device=cuda`
  (RTX 4070 SUPER 12GB, başka ajanlarla paylaşımlı), `max_seq_length=512`, metinler `f"{book} | {text}"`,
  `batch_size=64`, `normalize_embeddings=True`, `np.float32`.
- **Süre:** model yükleme 148,6 sn; 4 kitabın encode'ı 24,5 sn (12,3 + 6,3 + 5,3 + 0,6); toplam 178,2 sn.
- **Per-book dosyalar:** `index/vector/<kitap>.npy` + `<kitap>.meta.jsonl` (`{"book","p0","p1","text": text[:500]}`,
  `ensure_ascii=False`, son satırda yeni satır yok) 4 kitap için yeniden yazıldı; diğer 42 kitaba dokunulmadı.
- **`_all` birleştirme:** Mevcut `_all.meta.jsonl`'deki **46 blokluk sıra** (alfabetik değil) korundu: yeni 4 kitabın
  satırları kendi bloklarında, diğer 42 kitabın satırları per-book dosyalarından aynen alındı.
  `text` alanı birebir aynı olan fazladan 12 satır (4 grup, hepsi kitap-içi) düşürüldü (ilk görülen tutuldu):
  `atmospheric-and-space-flight-dynamics` 1 (s.496, ilk s.495), `computer-controlled-systems` 9 (CC lisans
  boilerplate; ilk s.367-368), `missile-guidance-and-control-systems` 2 (s.521/522, ilk s.519/520).
  Sonuç: `22477 − 1264 + 1097 − 12 = 22298` satır.
- **Doğrulama:** `_all.npy` (22298, 1024) float32; meta satır sayısı = npy satır sayısı; 46 kitap; tüm `text`
  değerleri tekil (22.298/22.298); `p0=0` / `p0>p1` / `p0<0` chunk = 0; `_all` blok sırası yedekle aynı;
  ilk 200 vektörün normu 1,0000.
- **Önemli düzeltme (3 kitap adı):** `category-theory-for-the-sciences`, `countering-unmanned-aircraft-systems`
  ve `linear-system-theory-rugh` per-book meta dosyalarının içindeki `book` alanı eski slug adlarıyla
  (`helicopter-theory`, `linear-systems`, `sense-and-avoid-in-uas`) yazılıydı; per-book dosyalara dokunulmadı,
  `_all.meta.jsonl`'da bu blokların `book` alanı yedekteki `_all` gibi güncel slug'a çevrildi (aksi halde
  `space_pack` 46 + 3 = 49 kitap sayıyor ve 3 kitabı 0 chunk'la listeliyordu). Bu 3 per-book dosyasındaki eski
  `book` alanı ve per-book dosyalarda kalan 12 kopya, bu işin kapsamı dışında olduğu için bırakıldı.
- **Raporlanan tek tuhaflık:** `synthesis-of-subsonic-airplane-design` s.21591 chunk metni yalnız `'/'` (dokunulmadı).

---

## 5. TOC zenginleştirme (`scripts/space_pack.py`)

**Değişiklik:** `meta_toc_path(space, slug)` (`cleaned/<slug>/*_meta.json`; dosya adı slug'dan farklı olabilir —
optimal klasöründe `optimal-control-theory-an-introduction_meta.json`), `extract_meta_toc(meta)`,
`merge_toc_rows(md_rows, meta_rows)` eklendi; `scan_toc` bunları kullanır ve `info[slug]["meta_rows"]` döndürür.
Manifest `notes` ve `index/space_map.json` `toc.note` metinleri güncellendi. `_meta.json` olmayan kitaplarda
davranış eskiyle birebir aynı (42 kitap etkilenmedi). Yalnız stdlib.

**Kurallar:**
- `table_of_contents` girdileri `{title, heading_level, page_id}` → `page = page_id + 1` (negatif/tam sayı değilse 0);
  `clean_title` (≤200 kar, HTML/markdown vurguları atılır); boş / <2 kar / harf içermeyen başlıklar atlanır;
  `level = heading_level` (1..6 tam sayı değilse 2); `(sayfa, normalize başlık)` tekrarı atlanır; sıra sayfa sıralı.
- Meta varsa satırlar meta'dan temel alınır; md'de olup meta'da olmayan başlıklar eklenir. Aynı sayfada md başlığı
  meta başlığının normalize token dizisinin parçasıysa (ör. md "Part Five" + "Data Links" ⊂ meta "Part Five Data
  Links"; "CHAPTER III" ⊂ "CHAPTER III THE TORPEDOPLANE…") md satırı düşürülür; aynı (sayfa, başlık) tekilleştirilir.

**Sonuç (kitap başına):**

| Kitap | Eski toc | Yeni toc | Meta satırı | md'den eklenen | Not |
|---|---:|---:|---:|---:|---|
| `helicopter-performance-stability-and-control` | 521 (hepsi page=0) | **602** | 479 | 123 | Meta 544 girdi (41 boş başlık + tekrarlar elendi); md'de olup meta'da olmayan başlıklar (ör. "Contents", "Appendixes", "Preface to the Third Edition") eklendi |
| `introduction-to-uav-systems` | 369 (page=0) | **355** | 355 | 0 | Meta 376 girdi → 355 temiz satır; md'deki 365 başlığın tamamı meta kapsamında (ekleme yok, seviyeler meta'dan: H1 4, H2 332, H3 16, H4 3) |
| `optimal-estimation-frank-lewis` | 500 (page=0) | **498** | 498 | 0 | Meta 532 girdi → 498 temiz satır; md başlıkları meta kapsamında |
| `aerodynamics-for-naval-aviators` | 29 (page=0) | **32** | 32 | 0 | Meta 32 girdi (3'ünde heading_level None → level 2); seviyeler H1 3, H2 12, H3 12, H4 5 |
| **Toplam** | **1.462** | **1.530** (+68) | | | `page=0` satır 1.419 → 0; bölüm başlıklı kitap 5/46 (değişmedi) |

**Determinizm/idempotentlik:** 3 koşu yapıldı; `index/toc.jsonl` ve `index/entity_index.tsv` bayt bayt aynı;
`manifest.json`, `space_map.json`, `SPACE_GUIDE.md`, `README.md` yalnız `generated_at`/tarih damgası farkıyla
aynı (zaman damgası normalize edilince birebir aynı). Koşu süresi 4,6–6,4 sn.

---

## 6. Kanıt→sayfa eşlemesi (`scripts/kanit_sayfa.py` → `index/edge_pages.tsv`)

**Kullanım:** `python scripts/kanit_sayfa.py <space_kökü>` (stdlib; GPU yok).

**Algoritma:**
1. `outputs/logs/graph_edges_clean.jsonl` fiziksel satır sırasıyla okunur; `edge_idx` = 0-tabanlı satır indeksi
   (boş/bozuk satırlar atlanır, sıra kaymaz). Kenarlar `file` alanına göre gruplanır.
2. Her kitabın `cleaned/<kitap>/<kitap>.md`'si kitap başına **bir kez** okunur; Türkçe-duyarlı `fold`
   (`ı→i`, `İ` artığı U+0307 silinir, diakritik→ASCII, casefold) + `[^\W_]+` tokenizer ile token dizisi,
   token→konum indeksi ve `<!-- s.N -->` işaret konumları çıkarılır (fold karakter→özgün karakter eşlemesiyle).
3. Kanıt token'ları için önce ilk **10 / 9 / 8 / 7 / 6** token'lık önek (uzundan kısaya) aranır; bulunamazsa ilk 12
   token içinde **1..4 token kaydırılmış 8 token'lık pencere** denenir (kanıtın başındaki sayı/simge artığı için).
   Arama, önekin en seyrek token'ı çıpa seçilerek konum indeksinde yapılır; eşleşme **ilk konum**tur.
4. Eşleşen token'ın özgün konumundan önceki son `<!-- s.N -->` işareti `page` olur. Eşleşme yoksa `page` boş,
   `match_len=0`; eşleşme ilk işaretten önceyse `page` boş kalır (bu veri setinde 0).

**Çıktı:** `index/edge_pages.tsv` — başlık `edge_idx\tbook\tpage\tmatch_len`; 65.873 satır, 2.734.888 bayt,
`edge_idx` 0..65872 kesintisiz, `book` sütunu kenarın `file` alanıyla 65.873/65.873 aynı. Örnek:
`4	flight-dynamics-principles	10	10`.

**Sonuç:**

| Ölçüt | Değer |
|---|---:|
| Kenar | 65.873 |
| Eşleşen (match_len > 0) | **58.310 (%88.5)** |
| Sayfa atanan | 58.310 (%88.5) — eşleşenlerin %100'ü |
| Eşleşmeyen | 7.563 (%11.5) |
| `match_len` dağılımı | 10: 46.808 · 9: 2.172 · 8: 5.145 (2.021 önek + 3.124 kaydırılmış) · 7: 2.047 · 6: 2.138 |
| Süre | 54,6 sn (hedef 2–3 dk altında) |

Önek araması tek başına 55.186 kenar (%83,8) bulur — önceki araştırmanın "ilk 6 kelime ~%84" tahminiyle uyumlu;
kaydırılmış 8'lik pencere 3.124 kenar (+%4,7) daha kazandırır. Rastgele 25 eşleşmede bağımsız sayfa-segment
kontrolü (kanıt öneki gerçekten o sayfanın işaret bloğunda mı?) **25/25 doğru** çıktı. Kalite göstergesi olarak
eşleşme sonrası kanıt token'larının eşleşme çevresinde bulunma oranı: k=10'da %99,2, k=8'de ~%93, k=6'da ~%85.

**Onarılan 4 kitap:** artık sayfa işaretli oldukları için bu kitaplardan gelen kenarlar da sayfa alıyor:
`helicopter-performance-stability-and-control` 612/675 (%90,7) · `introduction-to-uav-systems` 1008/1078 (%93,5) ·
`optimal-estimation-frank-lewis` 930/1087 (%85,6) · `aerodynamics-for-naval-aviators` 51/51 (%100).

**En düşük eşleşmeli 5 kitap:** `aircraft-flight-dynamics-and-control` %32,6 · `adaptive-control` %64,7 ·
`nonlinear-systems` %68,8 · `optimal-state-estimation` %77,9 · `aeroelasticity` %79,5 (kanıtın LLM tarafından
kısaltılmış/kesilmiş olması, formül/simge farkları, özet atıflar). Tam kırılım:

| Kitap | Kenar | Eşleşen | % |
|---|---:|---:|---:|
| `aircraft-flight-dynamics-and-control` | 1.265 | 413 | 32.6 |
| `adaptive-control` | 916 | 593 | 64.7 |
| `nonlinear-systems` | 786 | 541 | 68.8 |
| `optimal-state-estimation` | 624 | 486 | 77.9 |
| `aeroelasticity` | 1.687 | 1.342 | 79.5 |
| `synthesis-of-subsonic-airplane-design` | 2.764 | 2.208 | 79.9 |
| `linear-system-theory-rugh` | 1.030 | 832 | 80.8 |
| `convex-optimization` | 1.487 | 1.207 | 81.2 |
| `robust-adaptive-control` | 2.132 | 1.738 | 81.5 |
| `probabilistic-robotics` | 1.842 | 1.517 | 82.4 |
| `automatic-flight-control` | 1.245 | 1.048 | 84.2 |
| `computer-controlled-systems` | 1.954 | 1.657 | 84.8 |
| `optimal-estimation-frank-lewis` | 1.087 | 930 | 85.6 |
| `principles-of-robot-motion` | 1.721 | 1.503 | 87.3 |
| `countering-unmanned-aircraft-systems` | 1.251 | 1.094 | 87.5 |
| `low-speed-aerodynamics` | 370 | 326 | 88.1 |
| `atmospheric-and-space-flight-dynamics` | 1.003 | 888 | 88.5 |
| `optimal-control-linear-quadratic-methods` | 1.210 | 1.076 | 88.9 |
| `aircraft-performance-and-design` | 1.703 | 1.515 | 89.0 |
| `flight-dynamics-principles` | 1.346 | 1.215 | 90.3 |
| `helicopter-performance-stability-and-control` | 675 | 612 | 90.7 |
| `airplane-performance-stability-and-control` | 2.473 | 2.256 | 91.2 |
| `modern-control-engineering` | 1.918 | 1.750 | 91.2 |
| `missile-guidance-and-control-systems` | 2.083 | 1.901 | 91.3 |
| `applied-nonlinear-control` | 1.189 | 1.088 | 91.5 |
| `dynamics-of-atmospheric-flight` | 925 | 849 | 91.8 |
| `planning-algorithms` | 2.972 | 2.730 | 91.9 |
| `introduction-to-uav-systems` | 1.078 | 1.008 | 93.5 |
| `mechanics-of-flight` | 997 | 936 | 93.9 |
| `linear-system-theory-and-design` | 406 | 382 | 94.1 |
| `flight-dynamics` | 846 | 798 | 94.3 |
| `aircraft-design-a-conceptual-approach` | 1.481 | 1.398 | 94.4 |
| `introduction-to-flight` | 1.425 | 1.346 | 94.5 |
| `robust-and-optimal-control` | 4.824 | 4.561 | 94.5 |
| `fundamentals-of-flight` | 2.720 | 2.577 | 94.7 |
| `flight-vehicle-aerodynamics` | 735 | 700 | 95.2 |
| `kalman-filter-for-beginners` | 960 | 916 | 95.4 |
| `category-theory-for-the-sciences` | 371 | 354 | 95.4 |
| `helicopter-flight-dynamics` | 2.430 | 2.319 | 95.4 |
| `fundamentals-of-aerodynamics` | 2.996 | 2.872 | 95.9 |
| `robotics-modelling-planning-and-control` | 861 | 828 | 96.2 |
| `understanding-flight` | 437 | 426 | 97.5 |
| `feedback-systems-an-introduction-for-scientists-and-engineer` | 1.174 | 1.147 | 97.7 |
| `kalman-filtering-theory-and-practice` | 50 | 49 | 98.0 |
| `tactical-and-strategic-missile-guidance` | 2.373 | 2.327 | 98.1 |
| `aerodynamics-for-naval-aviators` | 51 | 51 | 100.0 |

**Sınırlar:** (a) "ilk eşleşme" kuralı: aynı kanıt metni kitapta daha önce (ör. içindekiler/ön söz) geçiyorsa ilk
geçtiği sayfa verilir; (b) 6 token'lık eşleşmelerde yanlış sayfa riski daha yüksektir (match_len sütunu bunu
ayırt etmeye izin verir); (c) kanıtın ilk 12 token'ı md'de hiç yoksa (ör. LLM özeti, Türkçe kanıt) sayfa boş kalır.

---

## 7. `space_explore.py entity` sayfa gösterimi

- Yeni `load_edge_pages(space)`: `index/edge_pages.tsv` varsa `{edge_idx: page}` (sayfası boş/0 olanlar yok);
  dosya yoksa `{}` — bu durumda `entity` çıktısı **eski davranışla birebir aynı**.
- `cmd_entity` kenarları okurken `edge_idx`'yi fiziksel satır sırası olarak korur (`raw.split("\n")`; `read_text`
  satır sonlarını normalize ettiği için `kanit_sayfa.py`'nin satır sırasıyla aynı; boş satır atlasa da sıra kaymaz).
- Çıktı: sayfa varsa `· kitap s.N · "kanıt…"`; yoksa eski `· kitap · "kanıt…"`. İlk 10 ilişki, 6 varlık, token
  bütçesi (`finish`) ve diğer komutlar değişmedi. Yalnız `entity` + `load_edge_pages` + modül docstring satırı.

Örnek (`entity "Phugoid" --max-tokens 2600`, 15:50 koşusu):

```
"Phugoid" → 88 varlık, 20 ilişki (7.41 sn)
ilişkiler (ilk 10 / 20):
  1. Jetstream aircraft —[MODELLENER]→ phugoid · flight-dynamics-principles s.192 · "the aerodynamic, or basic airframe, phugoid…"
  2. conventional aircraft on approach —[MODELLENER]→ phugoid · flight-dynamics-principles s.195 · "discuss how varying forward speed…"
  3. Aeroplane —[MODELLENER]→ Phugoid · flight-dynamics-principles s.169 · "The phugoid mode is most commonly a lightly damped…"
  5. Lockheed F-104 Starfighter —[MODELLENER]→ Phugoid · flight-dynamics-principles · "lambda_s, lambda_p and their complex…"   ← eşleşmeyen kanıt: eski biçim
```

Diğer doğrulamalar: `read introduction-to-uav-systems 10` → gerçek metin ("Part Five Data Links" tablosu, 1 chunk);
`search "phugoid mode"` → 389 eşleşme, ilk 3 sonuç sayfalı (`s.669`, `s.190-192`, `s.174`), `s.0` yok;
`toc introduction-to-uav-systems --page 145` → 2 başlık; `overview` 46/46 kitapta sayfa işareti, 22.298 chunk,
1.530 toc satırı gösterir.

---

## 8. Testler

- **Yeni:** `runtime/tests/test_kanit_sayfa.py` — 21 test (GPU/model yok):
  - `TestFoldTokens` (2): Türkçe fold, tokenizer.
  - `TestMatchEvidence` (9): 10/6 token önek eşleşmesi, noktalama/büyük-küçük harf, Türkçe kanıt ↔ ASCII md,
    ilk eşleşme kuralı, sayfa 3 yalnız, ilk işaret öncesi (page boş), kaydırılmış 8'lik pencere, kısa/eşleşmeyen.
  - `TestBuildEdgePages` (5): sentetik space ile TSV şeması/satırları/istatistik, `edge_idx` fiziksel satır sırası
    (boş + bozuk satır), idempotentlik, özel `edges_path`/`out_path`, eksik dosya hatası, `main()` CLI.
  - `TestExploreEntityPages` (5): `load_edge_pages`, `edge_pages.tsv` yokken eski çıktı, varsa yalnız eşleşen
    kenarda `s.N` (sayfasız kenar eski biçimde), boş satırda edge_idx kaymaması, `--max-tokens` bütçesi.
- **Tam suite:** `python -m unittest discover -s tests` (runtime kökünde) → **Ran 109 tests — OK** (iki koşu: 71,4 sn
  ve 53,8 sn; `exit=0`). Başlangıçtaki 52 test + diğer ajanların eklediği 36 test [test_metin 15, test_ret_kalite 15,
  test_grinder +6] + bu işin 21 testi = 109; `0 FAIL, 0 ERROR`.

---

## 9. Değiştirilen / eklenen dosyalar

**Space (`D:\kovan\spaces\aero-control`):**

| Dosya | İşlem |
|---|---|
| `cleaned\<4 kitap>\<kitap>.md` | Sayfa işaretleri onarıldı (içerik korundu) |
| `index\vector\<4 kitap>.npy`, `<4 kitap>.meta.jsonl` | Yeniden üretildi (bge-m3, 1024d) |
| `index\vector\_all.npy`, `_all.meta.jsonl` | Yeniden kuruldu (22.298 satır; 12 kopya düşürüldü; 3 blok adı düzeltildi) |
| `index\toc.jsonl` | 1.462 → 1.530 satır (meta TOC zenginleştirmesi) |
| `index\space_map.json`, `index\entity_index.tsv` | `space_pack.py` ile yeniden üretildi (toc özeti/not; entity_index içerikçe aynı) |
| `manifest.json`, `SPACE_GUIDE.md`, `README.md` | `space_pack.py` ile yeniden üretildi |
| `index\edge_pages.tsv` | **YENİ** (65.873 satır + başlık) |
| `outputs\raporlar\veri_onarimi_2026-12-21.md` | **YENİ** (bu raporun kopyası) |

**Repo (`knowledge_space\runtime`):**

| Dosya | İşlem |
|---|---|
| `scripts\space_pack.py` | TOC zenginleştirme (`meta_toc_path`, `extract_meta_toc`, `merge_toc_rows`, `scan_toc`; notes/space_map metni) |
| `scripts\kanit_sayfa.py` | **YENİ** — kanıt→sayfa eşleme aracı (stdlib) |
| `scripts\space_explore.py` | Yalnız `entity` sayfa gösterimi (`load_edge_pages`, edge_idx koruma, `s.N` biçimi) + docstring satırı |
| `tests\test_kanit_sayfa.py` | **YENİ** — 21 test |
| `docs\veri_onarimi.md` | **YENİ** — bu doküman |
| `docs\space_paketi.md` | §6'ya kısa durum notu |

**Dokunulmayanlar:** `eval\`, `outputs\testler\`, `outputs\logs\` (graf jsonl'leri, kartlar salt okunur girdi),
`scripts\hybrid_ask.py`, `kovan_grind.py`, `ask_kovan.py`, `kovan_paths.py`, `kur_kovan.py`, `build_fact_cards.py`,
`marker_runner.py`, `build_vector_index.py`, `tests\test_grinder.py`, `tests\test_portability.py`,
`tests\test_fixes.py`, `docs\grinder.md`, `runtime\README.md`, `.env`, `D:\kovan\shared\ingest_bak`, diğer 42 kitabın
cleaned/vector dosyaları, `_meta.json` dosyaları, `index\fact_cards\*`. Git commit/push yapılmadı (repo git değil).

---

## 10. Kalan sınırlar / riskler

1. **`helicopter-performance-stability-and-control` yanlış eser içeriği:** md ve PDF gerçekte "Fiber Reinforced
   Composites: Materials, Manufacturing, and Design" (P.K. Mallick, 3. baskı, 616 sayfa) kitabıdır; kitap adıyla
   eşleşen helikopter içeriği değildir. İçerik değiştirilmedi; TOC/meta da bu md'ye aittir. Bu addan gelecek cevaplar
   kompozit malzeme bilgisi içerir — doğru PDF/md ile yeniden ingest kapsam dışıdır ve ayrı iş gerektirir.
2. **`aerodynamics-for-naval-aviators` kısmi içerik:** PDF 420 sayfa (taranmış), md yalnız ~42 sayfalık içerik
   (21 chunk, sayfa 1..42). Sayfa işaretleri md'nin kapsadığı aralığa göredir.
3. **Kısmi sayfa işareti kapsamı:** heli'de 616 PDF sayfasının 21'i işaretsiz (PDF hizalama bulamadı: 129, 135,
   146, 165, 196, 207, 215, 219, 220, 224, 249, 259, 309, 326, 355, 359, 449, 467, 476, 597, 615); optimal'de 372
   sayfaya 263 işaret; naval'da 42 sayfaya 28 işaret. İşaretler sayfa metni başlangıçlarına konduğundan boş/dizin
   sayfaları işaretsiz olabilir; chunk `p0/p1` aralıkları bu işaretlere göre genişleyebilir.
4. **Per-book kopyalar:** 12 birebir kopya chunk yalnız `_all`'dan düşürüldü; per-book dosyalarda duruyor
   (`atmospheric-and-space-flight-dynamics` 1, `computer-controlled-systems` 9, `missile-guidance-and-control-systems` 2).
   `_all` üzerinden yapılan aramalar etkilenmez; per-book dosyaları doğrudan okuyan araçlar kopyaları görür.
5. **3 per-book meta dosyasında eski `book` alanı:** `category-theory-for-the-sciences` → `helicopter-theory`,
   `linear-system-theory-rugh` → `linear-systems`, `countering-unmanned-aircraft-systems` → `sense-and-avoid-in-uas`.
   `_all` ve space_pack çıktıları güncel slug kullanır; per-book dosyalara dokunulmadı.
6. **Kanıt→sayfa:** 7.563 kenar (%11,5) eşleşmedi (sayfa boş); ilk eşleşme kuralı ve 6 token'lık eşleşmeler
   yanlış sayfa riski taşır (`match_len` sütunuyla ayrılabilir). `aircraft-flight-dynamics-and-control` gibi bazı
   kitaplarda eşleşme oranı %33'e kadar düşer.
7. **Kartlar:** `index/fact_cards/cards.jsonl` / `cards.npy` dokunulmadı; kartlarda sayfa alanı yoktur (`card`
   çıktısı hâlâ kitap adı verir; sayfa için `entity`/`search`/`read`).
8. **TOC:** `introduction-to-uav-systems` 369 → 355 ve `optimal-estimation-frank-lewis` 500 → 498: meta TOC
   otorite kabul edildi; md'de olup meta kapsamında kalan başlıklar tekilleştirildi (yeni bilgi kaybı değil, sayfa
   bilgisi kazanıldı). Diğer 41 kitapta hâlâ yalnız belge başlığı vardır (kaynak md'lerinde başlık yok).
9. **Yedek geçici klasörde:** `AppData\Local\Temp\ivmex\veri_yedek_2026-12-21` kalıcı değildir.
10. **GPU paylaşımı:** model yükleme 148,6 sn sürdü (başka ajanlar GPU kullanıyor olabilir); encode süreleri
    makine yüküne göre değişir.

---

## 11. Yeniden üretim komutları

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$py = 'D:/kovan/.venv/Scripts/python.exe'
$space = 'D:\kovan\spaces\aero-control'
$rt = 'C:\Users\108097\Desktop\KOVAN_2.0TEST\knowledge_space\runtime'

# paket + TOC zenginleştirme (deterministik; ~5 sn)
& $py "$rt\scripts\space_pack.py" $space

# kanıt → sayfa eşlemesi (~55 sn; edge_pages.tsv)
& $py "$rt\scripts\kanit_sayfa.py" $space

# testler (runtime kökünden; ~71 sn; 109 test)
Set-Location $rt
& $py -m unittest discover -s tests
```

Vektör yeniden üretimi: `build_vector_index.main()` çalıştırılmaz (retrieval raporu yazar); `build_vector_index.chunk_book`,
`kovan_paths.resolve_model_dir(kp.MODEL_EMB_REPO)`, `device=kp.device()` kullanılarak 4 kitap + `_all` birleştirme
(temp `reindex_4books.py`) yapılır. Model ortamı: `HF_HOME=D:/kovan/models/hf`, `HF_HUB_OFFLINE=1`,
`TRANSFORMERS_OFFLINE=1`, `KOVAN_SPACE=D:\kovan\spaces\aero-control`.


---

## Ek (lead, 2026-12-21): Kimlik düzeltmesi — `helicopter-performance-stability-and-control` → `fiber-reinforced-composites-mallick`

Bu raporda "yanlış eser" olarak işaretlenen kitap (P.K. Mallick, *Fiber-Reinforced Composites: Materials, Manufacturing, and Design*, 3. baskı, CRC Press 2007, PDF 616 s.) önceki kimlik düzeltmeleriyle (D21) aynı ilkeyle doğru slug'ına taşındı:

- `cleaned/helicopter-performance-stability-and-control/` → `cleaned/fiber-reinforced-composites-mallick/` (md + `_meta.json` adları dahil); sayfa işaretleri (595 işaret) korundu.
- `sources/raw/helicopter-performance-stability-and-control.pdf` → `sources/raw/fiber-reinforced-composites-mallick.pdf` (pypdf başlık doğrulaması: "Fiber Reinforced Composites Materials, Manufacturing, and Design — P.K. Mallick"; 616 s.) → `korpus_zemin.py` yenilendi: 43 PDF / 24.177 s.
- `index/vector/<kitap>.{npy,meta.jsonl}` + `_all.meta.jsonl` (559 satır) + graf ham/temiz jsonl (`file`: 1540/688/1365/675 satır) + `cards.jsonl` (`books`/metin: 2624 eşleşme; yeniden gömme yok) + `edge_pages.tsv` (675 satır) + `toc.jsonl`/`space_map.json`/`manifest.json`/`entity_index.tsv`/`SPACE_GUIDE.md`/`README.md` (space_pack yeniden üretimi) güncellendi.
- Ayrıca 3 önceki kimlik düzeltmesinin artıkları temizlendi: per-book vektör meta `book` alanları (336+536+473 satır) ve cleaned md ilk başlıkları (`# helicopter-theory` → `# category-theory-for-the-sciences`, `# linear-systems` → `# linear-system-theory-rugh`, `# sense-and-avoid-in-uas` → `# countering-unmanned-aircraft-systems`).
- Yedek: `C:\Users\108097\AppData\Local\Temp\ivmex\veri_yedek_2026-12-21\rename2\` (24 dosya).
- Doğrulama: md 46 = indeks 46 = graf 46; `_all` 22.298 satır × 1024; per-book meta `book` = slug (46/46); eski slug artığı 0; `space_explore overview/search/read/entity` çalışıyor.
- Not: Kitap listesindeki "Helicopter Performance, Stability, and Control" başlığı için açılabilir kopya hâlâ yok; bu içerik (Mallick) aslında kompozit malzeme kitabıdır ve aero-control peteğinde bu doğru adıyla yer alır.

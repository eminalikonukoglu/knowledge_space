# KOVAN — İndirilebilir Ajan Korpusu (`SKILL.md` + klasör → `.zip`)

**Tarih:** 2026-12-25 · **Durum:** tamamlandı; panel "Korpuslar" bölümü + `scripts/korpus_paketi.py` + `templates/korpus/SKILL.template.md`; `aero-control` ve `makine-ogrenmesi` için gerçek üretim ve HTTP indirme doğrulandı.

## 1. Nedir?

Panelin **Korpuslar** bölümündeki **İndir** düğmesi (ya da CLI) bir KOVAN peteğinden
**ajan / RAG için hazır, kendi kendine yeterli** bir korpus kopyası indirir:

```text
<slug>-korpus.zip
├─ SKILL.md                 ← kökte: ajan kullanım kılavuzu ("skill")
└─ <slug>-korpus/           ← klasör: arama için gereken HER ŞEY içinde
     manifest.json · cleaned/<eser>/<eser>.md (+ _meta.json)
     index/lexical.sqlite · index/vector/_all.meta.jsonl · index/toc.jsonl · index/entity_index.tsv
     index/space_map.json · index/fact_cards/cards.jsonl (+ cards.pages.tsv)
     outputs/logs/graph_entities_clean.jsonl · graph_edges_clean.jsonl
     arac/space_explore.py · arac/lexical_indeks.py       (tek dosyalar; stdlib; GPU'suz)
     kimlikler.json · config.yaml · README.md · SPACE_GUIDE.md
```

- **Bir md dosyası ve bir klasör:** zip kökünde tam olarak iki üst öğe vardır — `SKILL.md` ve `<slug>-korpus/`.
- **`SKILL.md` bir "skill" gibi yazılmıştır:** YAML frontmatter (`name`, `description` — ne zaman kullanılmalı),
  "30 saniyede başla" komutları, korpusta ne olduğu (sayılar + eser tablosu), klasör haritası,
  **arama stratejisi** (Türkçe ↔ İngilizce köprü, `overview → search → read → card/entity` akışı, token disiplini,
  zorunlu kaynak gösterme biçimi `[K1] <kitap>, s.N`), komut kartı (`space_explore.py`), **bu korpustan gerçek çıktıyla
  üretilmiş örnek oturum**, veri alanları (jsonl şemaları, `lexical.sqlite` tabloları), sınırlar/dürüst notlar (OCR gürültüsü,
  kartlar LLM özeti, anlamsal arama yok) ve yenileme notu.
- **Her şey içinde:** temiz metinler (Markdown + `<!-- s.N -->` sayfa işaretleri), lexical FTS5 indeksi, kavram kartları,
  graf, chunk meta ve arama aracı (`arac/space_explore.py` — `overview/books/toc/search/read/card/entity/stats`).
  İnternet, GPU, LLM anahtarı, ek paket veya KOVAN çalışma zamanı gerekmez: **Python 3 stdlib** yeterlidir
  (`sqlite3` FTS5 yoksa aynı araç otomatik olarak yavaş BM25 yolunu kullanır).
- **Taşınabilir:** zip herhangi bir yere (boşluklu / Türkçe karakterli yollar dahil) çıkarılabilir; mutlak yol gömülü değildir.

## 2. Üretim — `scripts/korpus_paketi.py`

```powershell
$env:PYTHONIOENCODING='utf-8'
# Varsayılan: kapsam oto → kimlikler.json varsa açık (26 eser), yoksa tüm eserler (filtre-yok uyarısıyla)
python scripts/korpus_paketi.py --space D:\kovan\spaces\aero-control --dogrula
python scripts/korpus_paketi.py --space D:\kovan\spaces\aero-control --liste
# yerel tam kopya (kişisel/belirsiz/mevcut dahil — yalnız kendi PC'niz için):
python scripts/korpus_paketi.py --space D:\kovan\spaces\aero-control --kapsam yerel
```

| Seçenek | Ne yapar |
|---|---|
| `--kapsam oto` (varsayılan) | `kimlikler.json` varsa `acik`; yoksa `tumu` (`filtre-yok` uyarısıyla) |
| `--kapsam acik` | yalnız `kullanim == "acik"` eserler (kimlikler.json zorunlu; dışarıdaki eserler **hiçbir dosyaya girmez**) |
| `--kapsam yerel` | tüm eserler (kişisel/belirsiz/mevcut dahil; uyarılı — paylaşılmamalı) |
| `--kapsam tumu` | cleaned'daki tüm eserler (kimlikler.json'a bakmaz; `filtre-yok` uyarısı) |
| `--hedef <dizin>` | çıktı kökü (varsayılan `<petek>/outputs/korpus/`; `KOVAN_KORPUS_DIR` ile de değişir) |
| `--liste` / `--json` | korpusları listele (üretim yapmaz) / raporu JSON yazdır |
| `--dogrula` | doğrulama kontrollerini satır satır yazdır (doğrulama üretimde **zaten zorunlu**) |

### 2.1 Üretim adımları (staging → doğrula → atomik yayım)

1. **Kapsam planı** (`kapsam_plani`): `tasinabilir_paket.kapsam_eserleri` ile `kapsam_set` belirlenir; paylaşım bloğu
   (`paylasim`: kapsam, paylaşılabilir eser, dışarıda sayısı ve nedeni: mevcut/kisisel/belirsiz) hesaplanır.
2. **Kopyalama** (`.tmp-<slug>-korpus-<pid>` klasörüne; `tasinabilir_paket` filtre yardımcılarıyla):
   `cleaned/<eser>/` (kapsam içi; `__pycache__`/`*.pyc`/`*.log` hariç) · `index/vector/_all.meta.jsonl` (satır bazında
   `book` alanı kapsam içi) · `index/fact_cards/cards.jsonl` + `cards.pages.tsv` (kartın **tüm** kaynak kitapları kapsam
   içi olmalı; karışık/boş kaynaklı kart düşer) · `outputs/logs/graph_entities_clean.jsonl` + `graph_edges_clean.jsonl`
   (`file` ve tüm `kitaplar` kapsam içi; kaynak listeleri süzülür).
3. **Minimal `config.yaml`** (slug/başlık) yazılır; **`space_pack.py`** staging klasöründe koşar → `manifest.json`
   (`kovan-space/2`; sayımlar, eserler, katmanlar), `index/toc.jsonl`, `index/entity_index.tsv`, `index/space_map.json`,
   `SPACE_GUIDE.md`, `README.md` üretilir.
   > Not: `kimlikler.json` (filtrelenmiş) **space_pack'ten sonra** yazılır — böylece space_pack kendi paylaşım filtresini
   > ikinci kez uygulamaz (`yerel` kapsamda kişisel eserler manifestten düşmez). Manifestin `paylasim` bloğu ve notları
   > kaynak peteğin görünümüyle değiştirilir; `korpus` bloğu eklenir.
4. **Lexical indeks** filtrelenmiş `_all.meta.jsonl`'dan **yeniden kurulur** (`lexical.kur(zorla=True)`; FTS5).
5. **Araçlar:** `space_explore.py` + `lexical_indeks.py` `arac/` altına kopyalanır (tek dosyalar; stdlib).
6. **Manifest:** `korpus` bloğu — `format: kovan-korpus/1`, `generator: korpus_paketi.py`, `generated_at`, `kapsam`,
   `paylasim`, `kaynak_petek`, `kaynak_manifest_generated_at`, `kaynak_paylasim`, **`kaynak_imza`** (bayatlık damgası),
   `skill: SKILL.md`, `araclar`, `uyarilar`; `sizes_mb` yeniden hesaplanır.
7. **Örnek oturum (gerçek çıktı):** korpusun kendi `arac/space_explore.py`'si ile bir `search` + `read` çalıştırılır;
   soru ilk eserin başlığından/ilk paragrafından çıkarılır (ör. aero-control → `abbott-summary-of-airfoil-data-naca-824`).
   Çıktı (kısaltılmış) `SKILL.md` §5'e gömülür → kılavuzdaki örnek **uydurma değil, bu korpusun gerçek çıktısıdır**.
8. **`SKILL.md`** `templates/korpus/SKILL.template.md`'den doldurulur (`@@BASLIK@@`, `@@SLUG@@`, `@@ESER_SAYISI@@`,
   `@@CHUNK@@`, `@@KART@@`, `@@VARLIK@@`, `@@ILISKI@@`, `@@ESER_TABLOSU@@` (≤40 satır), `@@ORNEK_*@@`, `@@FTS_NOTU@@`,
   `@@BOYUT@@`, `@@ZIP_BOYUT@@` (iki geçişli zip: boyut yazıldıktan sonra zip yeniden üretilir)). Doldurulmamış `@@` kalmaz.
9. **Zorunlu doğrulama** (`dogrula`; §3) — başarısızsa **eski korpus korunur**, yeni kopya yayımlanmaz, `.tmp`/`.tmp.zip` silinir.
10. **Zip + atomik yayım:** `SKILL.md` kökte + `<slug>-korpus/...` klasörü (ZIP_DEFLATED); eski klasör kenara alınır
    (`.eski-...`), yeni klasör `os.rename` ile yerine geçer, zip `os.replace` ile değişir, kenara alınan silinir.
    `__pycache__`/`*.pyc` pakete asla girmez.

### 2.2 Gerçek üretim (2026-12-25, bu PC)

| Petek | Kapsam | Eser | Chunk | Kart | Varlık / İlişki | Zip | Süre | Klasör (cleaned / index / outputs) |
|---|---|---:|---:|---:|---|---:|---:|---|
| `aero-control` (D2 sonrası, 15:57) | `acik` (26 / 139; dışarıda 113 = mevcut 84 · kisisel 12 · belirsiz 17) | 26 | 19.752 | 45.494 | 47.009 / 36.915 | **37,82 MB** | 95,6 sn | 19,3 / 93,7 / 39,9 MB |
| `makine-ogrenmesi` | `filtre-yok` (kimlikler.json yok → uyarılı; 6 eser) | 6 | 276 | 905 | 926 / 868 | **0,68 MB** | 17,2 sn | 0,3 / 1,6 / 0,9 MB |

> İlk üretim (D2 öncesi, 11:43): aero-control 26 / 19.752 / 4.525 kart / 4.637 varlık / 3.516 ilişki → 25,98 MB, 49,3 sn.
> D2 graf+kart tazelemesinden (`docs/graf20_acik_2026-12-25.md`) sonra panel "güncel değil — Yenile" gösterdi; korpus
> yeniden üretildi (15:57) ve panel "hazir" oldu. Kart sayısı (45.494) petek manifestindeki `counts.cards` (48.069) ile
> farklıdır: korpus filtresi karışık kaynaklı veya kaynağı belirsiz kartları düşürür (portatif paketle aynı kural; bkz.
> `docs/duzeltme_denetim_2026-12-24.md`).

## 3. Doğrulama (her üretimde zorunlu; `--dogrula` ayrıca yazdırır)

`dogrula(petek, kapsam_set, yasak_set, skill_metni)` → `{tamam, kontroller, sorunlar}`:

| Kontrol | Ne arar |
|---|---|
| `cleaned_kapsam` | cleaned altındaki eser klasörleri **tam olarak** kapsam kümesi (fazla/eksik yok) |
| `meta_kapsam` | `_all.meta.jsonl` satır sayısı > 0 ve her satırın `book` alanı kapsam içi |
| `kart_kapsam` | her kartın `books`/`kaynak_kitaplar` kümesi boş değil ve kapsam içi |
| `graf_varlik_kapsam` / `graf_iliski_kapsam` | her kaydın `file` alanı kapsam içi |
| `yasak_slug_taramasi` | kapsam dışı eser slug'ları `manifest.json`, `space_map.json`, `toc.jsonl`, `entity_index.tsv`, `cards.jsonl`, `cards.pages.tsv`, graf dosyalarında **geçmiyor** (kelime sınırlı regex) |
| `lexical_hazir` / `lexical_dosya` | `lexical.db_hazir_mi` (içerik imzası) ve `index/lexical.sqlite` var |
| `arac_dosyalari` | `arac/space_explore.py` + `arac/lexical_indeks.py` var |
| `sifre_iz_taramasi` | metin dosyaları + `SKILL.md` + `lexical.sqlite` baytları: `test123`, `OPENCODE_PASSWORD=`, `KOVAN_GATEWAY_PASSWORD=`, dolu `KOVAN_LLM_API_KEY`, `C:\Users\`, `D:\kovan`, `108097`, JSON `password` deseni, yerel sırlar (`tasinabilir_paket._sifre_iz_tara` desenleri) |
| `pycache_yok` | `__pycache__` / `*.pyc` kalıntısı yok |

Testte ayrıca: zip'i boşluklu/Türkçe adlı klasöre çıkarıp `arac/space_explore.py` ile `overview` / `search` / `read`
çalıştırılır; kapsam dışı eser adı/varlık/kart hiçbir zip dosyasında geçmediği doğrulanır.

## 4. Bayatlık (`durum`: `hazir` / `eski` / `yok`)

Korpus manifestindeki `korpus.kaynak_imza`, kaynak peteğin şu dosyalarının `[boyut, mtime_ns]` damgasıdır:
`manifest.json`, `kimlikler.json`, `index/vector/_all.meta.jsonl`, `index/fact_cards/cards.jsonl`,
`index/fact_cards/cards.pages.tsv`, `outputs/logs/graph_entities_clean.jsonl`, `outputs/logs/graph_edges_clean.jsonl`.

- Kaynak petek değiştiyse (yeni OCR, yeni kart/graf, `space_pack` sonrası manifest) imza uyuşmaz → panelde **"güncel değil — Yenile"**;
  eski zip indirilebilir kalır.
- D2 (20 açık eserin graf çıkarımı) gibi uzun işler `extract_metrics.csv`/`extract_state.json` yazar — bunlar imzada yoktur;
  iş bitip `graf_norm → build_fact_cards → space_pack` çalıştıktan sonra korpus "eski" olur ve **Yenile** ile tazelenir.

## 5. Panel arayüzü ve HTTP uçları

**Korpuslar** kartı (Çıktıların altında): her petek için satır — Korpus (`slug — başlık`), Kapsam, Eser, Chunk, Kart,
Zip (MB), Durum (`hazır` / `güncel değil — Yenile` / `henüz üretilmedi`), **İndir** ve **Yenile/Üret** düğmeleri.
İndir, `fetch` → blob → tarayıcı indirmesi yapar (`<slug>-korpus.zip`); hata olursa kartın altındaki durum satırında gösterilir.
Zip henüz yoksa İndir önce üretir (ilk üretim ~50 sn sürebilir; düğme "Hazırlanıyor…" olur).

| Uç | Yöntem | Dönüş |
|---|---|---|
| `/api/korpuslar` | GET | `{"korpuslar": [{slug, baslik, yol, kapsam, kapsam_notu, eser, chunk, kart, varlik, iliski, zip, zip_boyut_mb, zip_zaman, uretim, guncel, durum, uyarilar, hata}]}` |
| `/api/korpus/uret?ad=<slug>` | POST | korpusu yeniden üretir → `{ok, korpus{slug, baslik, kapsam, eser_sayisi, zip, zip_boyut_mb, sure_sn, counts, uyarilar, fts5}, korpuslar[…]}`; bilinmeyen slug → 404 |
| `/api/korpus/indir?ad=<slug>[&yenile=1]` | GET | `application/zip`, `Content-Disposition: attachment; filename="<slug>-korpus.zip"` (1 MB'lık parçalarla akış); zip yoksa ya da `yenile=1` ise önce üretir; bilinmeyen slug → 404 JSON |

`/api/durum` yanıtına `korpuslar` listesi de eklenir (arayüz 2,5 sn'de bir çeker; liste yalnız `stat` + küçük manifest okur).
Eşzamanlı üretimler `_KORPUS_KILIT` (threading.Lock) ile sıraya girer. `ad` verilmezse mevcut petek kullanılır.
Sunulan petekler: mevcut petek + aynı üst klasördeki `cleaned/` veya `manifest.json` içeren kardeş klasörler
(ör. `D:\kovan\spaces` → `aero-control`, `makine-ogrenmesi`).

> Şifre/oturum anahtarı denetimi **şimdilik kapalıdır** (araç modu) — bkz. `docs/panel.md` §Güvenlik. Kapalıyken
> bu uçlar anahtarsız çalışır; `KOVAN_PANEL_SIFRE=1` (ya da `SIFRE_DENETIMI_ACIK = True`) ile eski 401 davranışı açılır.

## 6. Testler

```powershell
python -m unittest tests.test_korpus_paketi tests.test_panel
# test_korpus_paketi.py — 8 test (sentetik 3 eserli petek: kitap-a/kitap-b açık, gizli-kitap kisisel):
#   kapsam planı (oto/acik/yerel/tumu, kimlikler yokken oto→tumu uyarı) · üretim + zip yapısı (SKILL.md + tek klasör,
#   kapsam dışı hiçbir yerde yok, kart/graf/meta süzgeci, @@ kalmamış) · zip'i çıkarıp araçla overview/search/read ·
#   durum + bayatlık (manifest değişince eski) · sızıntı (test123) → KorpusHatasi + eski zip korunur + tmp artığı yok ·
#   yerel kapsam 3 eser · liste/petek_bul · _sizinti_tara desenleri.
# test_panel.py — 38 test (yeni: varsayılan şifre kapalı / KOVAN_PANEL_SIFRE=1 → 401; KorpusHttpTestleri 4 test:
#   /api/korpuslar + /api/durum.korpuslar · POST üret + GET indir (zip) · zip yokken indir otomatik üretir + 404 ·
#   arayüz öğeleri; GecmisTestleri: geçmiş özeti matematiği, örnek alma, süreç CPU % farkı; kaynak sözlüğü sanal/gecmis).
```

Bu roundda: `test_panel` **38 OK**, `test_korpus_paketi` **8 OK** (toplam 46 test, 131,5 sn; GPU/LLM yok).

## 7. Sınırlar / notlar

- **Anlamsal arama yoktur:** korpus lexical (FTS5 BM25) + kart + graf sunar; embedding modeli taşınmaz. Bu bilinçli bir
  tercihtir — korpus ~26 MB'lık tek zip olarak indirilir, herhangi bir ajan/PC'de ek kurulum olmadan açılır (`SKILL.md`
  bunu ve sorguyu eş anlamlılarla genişletmeyi açıkça söyler).
- `FTS5` (sqlite FTS5) yoksa `space_explore.py search` otomatik yavaş BM25 yoluna düşer; `SKILL.md`'deki `@@FTS_NOTU@@`
  bunu belirtir.
- İlk üretim bu PC'de ~49 sn (aero-control), ~17 sn (makine-ogrenmesi); sonraki indirmeler yalnız dosya akışı (~0,5 sn).
- Üretim kaynak peteğe **yazmaz**; yalnız `<petek>/outputs/korpus/` altına klasör + zip bırakır. `outputs/korpus`
  taşınabilir pakete (`tasinabilir_paket.py`) girmez (paketleyici yalnız seçili dosyaları kopyalar).
- D2 graf tazelemesi + Dalga 6 sonrası korpusların **Yenile** ile yeniden üretilmesi gerekir (panel "güncel değil" gösterir).
- `yerel` kapsamla üretilen korpus kişisel/belirsiz/mevcut eserleri içerir — paylaşılmamalıdır (manifest + SKILL.md uyarır).

# Temsil Derinliği ve Tazelik — Uygulama Notları (6. tur, U2 / P0-1)

**Tarih:** 2026-12-22 · **Ajan:** U2 — Temsil Derinliği ve Tazelik Ajanı · **Kapsam:** P0-1
**Değişen/eklenen dosyalar:** `scripts/build_vector_index.py`, `scripts/meta_onar.py` (yeni),
`scripts/ask_kovan.py`, `tests/test_vektor_meta.py` (yeni), `tests/test_meta_onar.py` (yeni), bu belge.
**Dayanak:** `docs/kapasite_uygulama_plani_5ajan.md` §3.3, §3.5, §3.8, §4 (Ajan 2);
`docs/kapasite_2_temsil_derinligi.md` (K2: K1–K4, D1); `docs/kapasite_4_hata_risk.md` (§2.12, bulgu #1/#7/#10).

> **7. tur (23 Aralık 2026) — chunk v2:** `chunk_book` artık `MAX_CHARS = 1200` sert tavanıyla
> çalışır (her chunk ≤1200 kar; sayfa içi parça + sayfalar arası paketleme; 90 eser → 56.286 chunk).
> Bu belgedeki 6. tur sayıları (23.616 / 23.625 / 23.969 / 24.216 vb.) 6. tur tabanıdır; güncel
> kural, ölçüm, yeniden indeksleme planı ve geri alma için bkz. **§11 "Chunk v2 (7. tur)"**.

---

## 0. Özet

| Ne | Önce | Sonra |
|---|---|---|
| `<kitap>.meta.jsonl` / `_all.meta.jsonl` `text` | `t[:500]` (23.458 satır %99,3 tam 500'de kesik) | **TAM chunk metni** (`"text": t`; kısa chunk tam, uzun chunk tümü) |
| Meta satırı şeması | `{book,p0,p1,text}` | v2: `{book,p0,p1,text,kind,loc}` + kod chunk'ında `symbol,symbol_type,lang` (eski okuyucular `.get()` uyumlu) |
| `_all` tekilleştirmesi | ilk 500 karakter eşitliği (12 kopya düşüyordu; CCS'te 9 farklı kuyruklu chunk da düşüyordu) | **tam metnin UTF-8 sha1'i** (aynı tam metin bir kez; ilk 500'ü aynı farklı metinler kalır) |
| Vektör resume | yalnız `npy` + `meta` dosya varlığı (md değişimi görülmüyor) | `<kitap>.stamp.json` (`md_sha1` eşitliği; yoksa/bayatsa `md mtime <= npy/meta mtime` eski davranış) |
| Satır uyumsuzluğu | "dokunmadan ekle" (yanlış hizalama riski) | kitap `_all`'a **alınmaz**, hata raporlanır (bozuk meta satırı da aynı) |
| Yazımlar | doğrudan `np.save` / `write_text` | **atomik** (`tmp + os.replace`), `_all.meta.jsonl` satır sonlu (`\n`) |
| Yeniden gömme baypası | yok | `build_vector_index.py --yenile <slug>` (tekrarlanabilir) |
| Gerçek space'te meta onarımı | yok (yeniden gömme gerekiyordu) | `scripts/meta_onar.py [space] [--kuru-kosu]` — yeniden gömme YOK, `npy` satırları sabit |
| LLM bağlamı | top-5 chunk × 500 kar (≤2.500 kar) | chunk başına ≤1800 kar (baş 1200 + `\n…\n` + son 500), toplam ~4000 token hedef / 8000 sert tavan (kartlar dahil) |

**Beklenen gerçek space sonucu (Dalga C'de `meta_onar` koşulunca):** 72 kitap → **71 onarılır**,
`aerodynamics-for-naval-aviators` `yeniden_gomme_gerekli` (eski npy 21 satır ↔ yeni md 362 chunk);
`_all` **23.616 → 23.625 satır** (+9), kopya 12 → **3**; meta metni **13,49 MiB → 53,30 MiB** (~3,95×);
medyan metin **~500 → 2.046 kar**, 500'de kesik oranı **%99,3 → %0,013**; `npy` dosyalarına dokunulmaz.

---

## 1. Değişen semantik ve gerekçe

### 1.1 Tam metin meta (K2·K1)
`build_vector_index.py` satırı artık `meta_satiri(...)` üretir: `text` chunk'ın `chunk_book` çıktısındaki
tam metnidir; 500 karakterlik kırpma kaldırılmıştır. Vektörler zaten tam chunk'tan üretildiği için
(önek `"kitap | "` + tam metin) **yeniden gömme gerekmedi**; `meta_onar.py` aynı chunk'ları
`chunk_book(md)` ile yeniden üretip meta'yı değiştirir, `npy`'ye dokunmaz.

Bunun tüketicilere etkisi:
- `ask_kovan.retrieve`: reranker artık chunk'ın 500'ü değil tam metnini alır; CrossEncoder'ın
  `max_length=512` sınırı uzun metinde skorları çökerttiği için **pencere bazlı puanlama** (500 kar
  pencere / 250 kar adım, aday skoru = pencerelerin max'ı) eklendi — bkz. §10 "Reranker pencere
  düzeltmesi (Dalga C)". Eşik bu düzeltmeden sonra Dalga C'de yeniden kalibre edilecek.
- `ask_kovan.answer`: LLM'e giden bağlam `_prompt_kur` bütçesiyle sınırlanır (§4).
- `space_explore search` (BM25) artık 52 M kar üzerinde çalışır (~4× yavaşlama beklenir; U5'in
  `docs/olcek_notu.md` notu ve Dalga C ölçümü).
- `space_explore read` hedefi: U5, `cleaned/<slug>/<slug>.md` içinden `<!-- s.N -->` bloğunu
  doğrudan okur (bu ajanın dosyası değil; entegrasyon notu §7).

### 1.2 Meta şeması v2 (`meta_satiri`, `_meta_ek_bilgi`)
Satır: `{"book","p0","p1","text","kind","loc"}` (+ kod chunk'ında `"symbol","symbol_type","lang"`).
- `kind`: `cleaned/<slug>/_meta.json` varsa `meta["kind"]`, yoksa/bozuksa `"book"` (PDF/MD/TXT/DOCX
  eski kitapları geriye uyumlu; gerçek space'te 72 kitabın hiçbirinde `_meta.json` yok → hepsi `"book"`).
- `loc` (saf `_loc_hesapla`):
  - py sembolü (p0==p1 ve `symbols.jsonl`'de o `no` var): `L{line_start}-L{line_end}`
  - repo sembolü: `{path}:L{line_start}-L{line_end}`
  - xlsx sayfası (`sheets[].pages` içinde p0 var, p0==p1): `f"{sheet['name']}!{sheet['range']}"`
  - pptx slaytı (`slides[].pages` içinde p0 var, p0==p1): `f"slayt {slide_no}"`
  - eşleme yoksa / aralık chunk'ında: `p0==p1` ise `s.{p0}`, değilse `s.{p0}-{p1}`
    (sayfa işaretsiz md: `p0=p1=0` → `s.0`; plan §3.3'teki `null` yerine bu ajanın görev tanımındaki
    deterministik biçim uygulandı; eski `read` çıktısı `s.0-0` ile uyumlu).
- `symbol`, `symbol_type`, `lang`: **yalnız kod chunk'larında** (p0==p1 ve `symbols.jsonl`'de o `no`
  varsa). `symbol=name`, `symbol_type=type`, `lang`: sembol/meta `lang` alanı → repo'da `path`
  uzantısı (`.py→py`, `.js→js`, …) → tek dilli repo `langs` → `py` türünde `"py"`.
- Aralık chunk'ında (p0 != p1) `symbol`/`symbol_type`/`lang` **hiç eklenmez**; sayfa işareti
  eşleşmeyen chunk'ta da eklenmez (ör. modül özeti bloğu `s.1` → yalnız `kind:"py"`, `loc:"s.1"`).

**Gömme öneki (`gome_metni`):** kitap chunk'ı `f"{slug} | {t}"` (aynen eskisi); kod chunk'ında sembol
varsa `f"{slug} | {symbol} | {t}"`. `max_seq_length=512` korunur. Model yükleme `main()` içindedir;
`import build_vector_index` torch/sentence_transformers yüklemez (testler sahte `encode` nesnesiyle
`_indeksle(model, idxd, clean, root, ...)` çağırır).

### 1.3 Dedupe: tam metin sha1 (K2·D1)
`_all` için `metin_sha1(text)` kümesi kullanılır. Eski 500-kar önek dedupe'unda düşen 12 chunk'ın
gerçek durumu (salt okunur ölçüm, 22 Aralık 2026):

| Kitap | Eski (500 önek) düşen | Tam metin karşılaştırması | Yeni sonuç |
|---|---|---|---|
| computer-controlled-systems | 9 | ilk 500 aynı ("Open Access…"), **tam metinler farklı** | 9'u da kalır |
| atmospheric-and-space-flight-dynamics | 1 | birebir aynı tam metin | düşer |
| missile-guidance-and-control-systems | 2 | birebir aynı tam metin | düşer |
| **Toplam** | **12** | | **3 kopya** |

Sonuç: `_all` 23.616 → **23.625** satır (+9); `kitap_toplami` 23.628 (onarılan 71 kitabın 23.607
chunk'ı + naval'ın eski 21 satırı), `kopya_sayisi` 3. `_all.npy` aynı maske ile per-kitap npy'lardan
stack edilir (yeni satır sayısı 23.625 → dosya ~92,29 MiB).

### 1.4 Yerel doğrulama — `chunk_book` 72 kitapta birebir aynı (salt okunur)
`D:\kovan\spaces\aero-control\cleaned` üzerinde `chunk_book` (salt okunur; hiçbir dosya yazılmadı):

| Ölçüt | Değer |
|---|---|
| cleaned kitap klasörü / md | 72 / 72 |
| `chunk_book` toplamı (72 kitap, yeni naval md dahil) | **23.969 chunk · 52.088.962 kar** |
| npy satır sayısıyla hizalı kitap | **71** |
| hizalı kitap satırı (chunk == npy satırı == meta satırı) | **23.607** |
| eski `meta.text == tam[:500]` birebir | **23.607 / 23.607** |
| uyumsuz tek kitap | `aerodynamics-for-naval-aviators`: chunk **362** ↔ npy/meta **21** (yeni md, eski indeks) |
| mevcut `_all.meta.jsonl` | **23.616** satır (= 23.628 − 12 eski 500-kar kopyası) |

Yani görev notundaki **23.616** mevcut `_all` satır sayısıdır; `chunk_book`'un 72 kitap üzerindeki
toplamı 23.969'dur (fark 341 = naval 362 − 21). Hizalı 71 kitapta chunk'lar eski indeksle
**birebir aynıdır**; naval'ın yeni md'si Dalga C adım 4'te yeniden gömülür. `chunk_book` sayfa >2400
kar davranışı **değiştirilmedi** (tek uzun sayfa bölünmez; yeni ofis/kod dönüştürücüleri blokları
≤2400 kar ve tekil `<!-- s.N -->` üretir); yalnız docstring netleştirildi. Test:
`tests/test_vektor_meta.py::TestChunkBook::test_chunk_book_gercek_cleaned_salt_okunur` bu
karşılaştırmayı salt okunur yapar; 22 Aralık tabanı (72 kitap / 23.969 → 71 kitap / 23.607 / `_all`
23.616) koşullu olarak doğrulanır (Dalga C'den sonra veri büyüse de test kırılmaz).

---

## 2. Meta boyut beklentisi ve disk

Gerçek space için (salt okunur hesap; onarılan 71 kitabın yeni satırları + naval'ın eski 21 satırı):

| Dosya | Önce | Sonra (beklenen) |
|---|---|---|
| `index/vector/_all.meta.jsonl` | 14.148.853 B (**13,49 MiB**; 23.616 satır, 11,77 M kar) | **55.884.223 B (~53,30 MiB)**; 23.625 satır, 51,16 M+ kar |
| per-kitap `*.meta.jsonl` toplamı (71 onarılan) | ~13 MiB (500-kar) | **55.879.282 B (~53,29 MiB)** |
| `index/vector/_all.npy` | 96.731.264 B (23.616 × 1024 × 4) | 23.625 satır (~96,77 MB; +9 satır) |
| per-kitap `*.npy` | — | **değişmez** (meta_onar dokunmaz) |
| `_meta_bak_<ts>/` yedeği (bir kez) | — | `_all.meta.jsonl` (~13,5 MiB) + per-kitap meta (~13 MiB) + `_all.npy` (~92,25 MiB) ≈ **~119 MiB** |

JSON satır ek yükü (~120 B/satır: `book,p0,p1,kind,loc` + `text` kaçışları) dahildir. Yedek klasörü
iş sonunda silinmez (plan §7 müdür kararı); disk maliyeti ~120 MiB.

---

## 3. Tazelik damgası ve `meta_onar.py`

### 3.1 `<slug>.stamp.json` (`index/vector/`)
```json
{"md_sha1":"<md dosya baytlarının sha1'i>","md_mtime":1797524360.25,"chunks":466,
 "model":"bge-m3","seq":512,"built_at":"2026-12-22T12:22:25+00:00"}
```
Saf yardımcılar (`build_vector_index`): `stamp_olustur`, `stamp_yaz`, `stamp_oku` (bozuk/yok → `None`),
`tazelik_karari(md, npy, met, stamp=None) -> "atla" | "yeniden_gom"`:
1. `npy` veya `meta` yoksa → `yeniden_gom`.
2. `stamp.md_sha1 == sha1(md baytları)` → `atla` (metin aynı; md mtime değişmiş olsa bile gömülmez).
3. stamp yok/bayatsa eski davranış: `md mtime <= npy mtime` **ve** `md mtime <= meta mtime` → `atla`.
4. aksi halde → `yeniden_gom`.

`_indeksle` akışı: `--yenile <slug>` (tekrarlanabilir; `action="append"`) verilen slug kararı
baypas edip her zaman gömer. Gömme sonrası sıra: `npy` atomik → `meta` atomik → `stamp` atomik.
mtime kuralıyla atlanan ve stamp'ı olmayan kitaba doğrulama geçince stamp yazılır (sonraki koşu
sha1 ile atlar). Satır uyumsuzluğu/bozuk meta satırı olan kitap `_all`'a alınmaz, `hatalar`
listesine `{kitap, neden}` olarak yazılır, `HATA:` satırı basılır; geçerli kitap kalmazsa
`_all` **yazılmaz**, `"HATA: _all icin gecerli kitap/chunk yok"` basılır ve `main()` rc=1 döner
(`_indeksle` özetinde `bos=True`). Stamp'ın yazılması yalnız doğrulama geçince olur.

### 3.2 `scripts/meta_onar.py`
```
python scripts/meta_onar.py [space] [--kuru-kosu]     # space yoksa kovan_paths.space_root()
```
`isle(space, kuru_kosu=False) -> dict` akışı:
1. (kuru değilse) **Yedek**: `index/vector/*.meta.jsonl` (per-kitap + `_all.meta.jsonl`) ve `_all.npy`
   → `index/vector/_meta_bak_<YYYYmmdd_HHMMSS>/` (`shutil.copy2`; taşıma/silme yok; ad varsa `_2`).
   Yedek alınamazsa hiçbir yazma yapılmaz, rapor `hatalar` ile döner.
2. Her cleaned kitabı (ad sırasıyla):
   - md yok → `atlanan.md_yok`; boş md/chunk yok → `atlanan.bos`; npy yok → `atlanan.npy_yok` +
     `yeniden_gomme_gerekli` (`npy yok`).
   - `chunks = chunk_book(md)`; `E = np.load(npy, mmap_mode="r")`.
   - **Koşul:** `E.shape[0] == len(chunks)` **ve** varsa eski stamp'in `md_sha1`'i md'nin sha1'i ile
     çelişmiyor. (Eski stamp yoksa yalnız satır sayısına bakılır; real space'te henüz stamp yok.)
   - Uyuyorsa: yeni `<slug>.meta.jsonl` (tam metin + v2 alanlar) + `<slug>.stamp.json` atomik yazılır;
     **npy'a dokunulmaz**; `onarilan`'a eklenir. Kuru koşuda yazılmaz ama yine `onarilan` sayılır.
   - Uymuyorsa: kitaba **dokunulmaz**, `yeniden_gomme_gerekli` + `yeniden_gomme_neden[slug]` yazılır.
     Eski meta'sı kendi npy'siyle hizalı ve geçerliyse eski satırlarıyla `_all`'da kalır (gerçek
     space'te naval: 21 eski satır); değilse `all_disi` + `hatalar`.
3. **`_all`**: kitap sırasıyla tüm geçerli kitaplar; `metin_sha1(text)` dedupe maskesi hem meta
   satırlarına hem `npy` satırlarına aynı uygulanır (`keep_idx`); `_all.npy` = per-kitap npy'lardan
   aynı maskeyle `np.vstack`; `_all.meta.jsonl` satır sonlu; ikisi de atomik.
4. **Rapor** (kuru değilse): `outputs/logs/meta_onar_<YYYYmmdd_HHMMSS>.json` (ad varsa `_2`);
   stdout'a kısa özet. `--kuru-kosu`: yedek/rapor/meta/stamp **hiçbiri yazılmaz**, klasör bile açılmaz.

Rapor alanları: `kitap_sayisi` (md'si olan kitap sayısı), `onarilan` (slug listesi),
`onarilan_sayisi`, `yeniden_gomme_gerekli` (slug listesi), `yeniden_gomme_neden`, `atlanan`
(`{md_yok, bos, npy_yok}`), `all_disi`, `hatalar`, `satirlar` (`kitap_toplami`, `all_oncesi`,
`all_sonrasi`, `kopya_sayisi`; `all_sonrasi = kitap_toplami - kopya_sayisi`), `metin` (`medyan`,
`max`, `tam_500_orani`, `toplam_kar`, `satir_sayisi`, `kapsam:"onarilan_kitap_chunklari"` — yalnız
onarılan kitapların yeni tam-metin chunk'ları üzerinden), `sure_sn`, `kuru_kosu`, `zaman`, `yedek`,
`rapor`. Bozuk/boş eski meta satırı olan kitapta çökme yoktur (satır sayısı uyuyorsa üzerine yazılır,
uymuyorsa `_all` dışına çıkar). İkinci koşu aynı meta/`_all` içeriğini ve aynı satır/metin
istatistiklerini verir (idempotent; ikinci koşuda `all_oncesi` = ilk koşunun `all_sonrasi`).

### 3.3 Gerçek space'te salt okunur kuru koşu sonucu (22 Aralık 2026)
`python scripts/meta_onar.py "D:\kovan\spaces\aero-control" --kuru-kosu` (hiçbir şey yazmadı;
`index/vector` dosya sayısı 146 → 146, `meta_onar_*` raporu yok):
```
meta_onar (kuru kosu): kitap 72 | onarilan 71 | yeniden_gomme_gerekli 1 (aerodynamics-for-naval-aviators)
satirlar: kitap_toplami=23628 all_oncesi=23616 all_sonrasi=23625 kopya=3
metin: medyan=2046 max=96038 tam_500_orani=0.00013 toplam_kar=51159369 | sure 0.52 sn
```
Yani gerçek koşuda beklenen: 71 kitap onarılır (23.607 satır: medyan 2.046, max 96.038,
500'de kesik 3/23.607 = %0,013, toplam 51.159.369 kar), naval yeniden gömme listesine düşer,
`_all` 23.625 satır olur. Gerçek verinin 3 kitaplık temp kopyasında (naval + adaptive-control +
flight-dynamics-principles) tam koşu da doğrulandı: 2 onarıldı, naval dokunulmadı, yedek/rapor
yazıldı, `_all` 808 satır (787 onarılan + 21 naval) ve `_all.npy` (808, 1024).

---

## 4. `ask_kovan.py` prompt bütçesi

Sabitler: `CHUNK_MAX_KAR=1800`, `CHUNK_BAS_KAR=1200`, `CHUNK_SON_KAR=500`,
`BAGLAM_HEDEF_TOKEN=4000`, `BAGLAM_SERT_TOKEN=8000`, `KAR_PER_TOKEN=4`.

- **`_chunk_kirp(metin)`**: `len <= 1800` → tam metin (kısa chunk tam); uzun metin →
  `metin[:1200] + "\n…\n" + metin[-500:]` (1703 kar). Orta kısım atılır.
- **`_baglam_kur(hits, cards=None, hedef_token=4000, sert_token=8000)`** (saf; model/LLM yok):
  - K blokları: `[K{i}] ({book} s.{p0}-{p1}) {kırpılmış metin}` (`p0==0` ise `({book})`; biçim eski
    `answer()` ile birebir aynı, p0==p1'de de `s.N-N`). G blokları:
    `[G{j}] ({name} — {type}; kaynak: {books}) {text}` (kart metni kırpılmaz).
  - Tahmini token = bağlam bloklarının toplam karakteri (etiketler + kartlar + blok arası `\n\n`
    ayraçları dahil) / 4, yukarı yuvarlanır.
  - Toplam `hedef_token`ı (4000) aşarsa **en düşük skorlu** chunk/kart dışarıda bırakılır (skor
    rerank skoru; eşitlikte önce kart, sonra sırada sondaki). En iyi chunk (`K1`) korunur; kartlar
    da düşük skorluysa tamamen düşebilir. Sonuç her zaman `<= sert_token` (8000); tek blok kalsa bile
    sert tavan için metin kırpılır. Kalan bloklar kendi sırasında `[K1]..[Kn]`, `[G1]..[Gm]` olarak
    ardıl numaralanır (düşenler sonda olduğundan normalde ilk m blok aynen kalır).
  - Döner: `{"bloklar","gbloklar","tahmini_token","kar","hit_sayisi","kart_sayisi","hit_toplam","kart_toplam"}`.
- **`_prompt_kur(q, hits, cards=None, persona="")`**: eski `answer()` ile aynı parça sırası:
  `persona + "\n\n---"` (varsa) → `GOREV_METNI` (metin birebir eski) → K blokları (`\n\n` ile) →
  varsa `"GRAF BILGI KARTLARI:\n" + "\n".join(gbloklar)` → `SORU: {q}`; `"\n\n"` ile birleştirilir.
- **`answer(q, hits, cards=None)`**: aynı imza/dönüş `(text, seconds)`; `cards is None` ise
  `retrieve_cards(q)` (hata → `[]`); `prompt = _prompt_kur(q, hits, cards, _persona())`;
  `KovanLLM().ask(prompt)`.
- **`retrieve`**: imza/dönüş biçimi aynı (`[(meta, float skor), ...]`, top_k); reranker artık
  `rerank_puanla(rr, q, texts)` ile pencere bazlı çalışır (§10). Ek olarak `_all.meta.jsonl` ile
  `_all.npy` satır sayısı uyuşmazsa `ValueError` verir (sessiz kayma yok). `retrieve_cards` da aynı
  `rerank_puanla` yardımcısını kullanır; kart metni kısaysa tek pencere → davranış eskiyle aynı.

Tipik durum (top-5 × ≤1800 + 3 kart) ≈ 2.000–2.600 token < 4000 → hiçbir şey düşmez; önceki 500-kar
kırpığına göre LLM her chunk'ın başını + sonunu görür. Reranker'ın 512 token sınırı pencere bazlı
puanlamayla aşıldı (§10); kalan iş: Dalga C'de eşik kalibrasyonu + 30 soru eval'in yeniden koşulması.

---

## 5. Dalga C — müdürün çalıştıracağı komut sırası

Tüm komutlar `runtime` kökünden; PowerShell'de `$env:PYTHONIOENCODING='utf-8'`. `SPACE` gerçek petek.
`meta_onar` gerçek space'e **yalnız Dalga C'de, tüm testler yeşilken** çalıştırılır.

```powershell
$py = "D:/kovan/.venv/Scripts/python.exe"
$SPACE = "D:\kovan\spaces\aero-control"
$env:PYTHONIOENCODING = "utf-8"
$env:KOVAN_SPACE = $SPACE

# 0) Testler (en az U2 dosyaları + tam discover)
& $py -m unittest discover -s tests -p "test_vektor_meta.py"
& $py -m unittest discover -s tests -p "test_meta_onar.py"
& $py -m unittest discover -s tests

# 1) Önce KURU KOŞU (hiçbir şey yazmaz): beklenen 72 kitap / 71 onarilan / 1 naval / 23628-23616-23625 / kopya 3
& $py scripts/meta_onar.py $SPACE --kuru-kosu

# 2) GERÇEK meta onarımı (yeniden gömme yok; npy'lara dokunmaz; yedek + rapor yazar)
& $py scripts/meta_onar.py $SPACE

# 3) Doğrulama (salt okunur)
#    outputs/logs/meta_onar_<ts>.json -> onarilan 71, yeniden_gomme_gerekli [naval],
#      satirlar: kitap_toplami 23628, all_oncesi 23616, all_sonrasi 23625, kopya_sayisi 3,
#      metin: medyan 2046, max 96038, tam_500_orani 0.00013, toplam_kar 51159369
#    index/vector/_all.meta.jsonl 23625 satir; _all.npy (23625, 1024); *stamp.json 71 adet + naval yok
#    index/vector/_meta_bak_<ts>/ yedek klasoru (silinmez)
```

Sonraki adımlar (plan §4 Ajan 5 / Dalga C 3–10; U5 yürütür, U2 destek verir):
1. **18 PDF convert + naval yeni md:** `kovan_grind --space $SPACE --once --stages convert,status`.
2. **Naval'ın eski vektörünü arşivle** (silme yok): `index/vector/aerodynamics-for-naval-aviators.{npy,meta.jsonl}`
   (varsa `.stamp.json`) → `index/vector/_bak_naval_<ts>/`.
   **Not:** `meta_onar` naval'ın eski 21 satırını `_all`'da bıraktığı için (satır sırası korunur)
   arşivleme sonrası `build_vector_index.py` naval'ı yeni md'den yeniden gömer; naval dışındaki
   tüm kitaplar **stamp.md_sha1 eşitliğiyle atlanır** (yeniden gömme yok).
3. **İndeks:** `build_vector_index.py` (gerekirse `--yenile <slug>` yalnız hedeflenen kitap için).
   Yeni PDF'ler/kitap yoksa `--all` değişmez; naval 21 → ~362 chunk olur, `_all` yeniden kurulur.
   `meta_onar`'dan sonra yeni bir kitap eklenmeden `build_vector_index` koşmak `_all`'ı **aynı**
   içerikle yeniden yazar (tüm kitaplar `ATLA (hazir)`).
4. Graf temizlik/çıkarım, `graf_norm`, `kanit_sayfa`, `build_fact_cards`, `kart_sayfa`, `space_pack`
   → plan §4 Ajan 5 adım 5–6.
5. `esik_kalibrasyon.py` (tam metin + yeni kitaplar) → `30 soru eval` → doküman sayıları → commit/push (müdür).

---

## 6. Geri alma

- `meta_onar` **per-kitap `*.npy` dosyalarına hiç dokunmaz**; geri alınacak tek şey meta/stamp/`_all`'dır.
- Yedek klasörü: `index/vector/_meta_bak_<YYYYmmdd_HHMMSS>/` içinde iş öncesi tüm
  `*.meta.jsonl` (per-kitap + `_all.meta.jsonl`) ve `_all.npy` vardır (kopya; orijinaller yerinde).
- Geri alma (istenirse, herhangi bir anda):
```powershell
$v = "D:\kovan\spaces\aero-control\index\vector"
$bak = Join-Path $v "_meta_bak_<TS>"
Copy-Item (Join-Path $bak "_all.meta.jsonl") $v -Force
Copy-Item (Join-Path $bak "_all.npy") $v -Force
Get-ChildItem $bak -Filter "*.meta.jsonl" | Where-Object { $_.Name -ne "_all.meta.jsonl" } |
    ForEach-Object { Copy-Item $_.FullName $v -Force }
Get-ChildItem $v -Filter "*.stamp.json" | Remove-Item -Force   # meta_onar'in yazdigi damgalar
```
- Not: `_all.meta.jsonl` ile `_all.npy` **birlikte** geri alınmalıdır (tam-metin dedupe maskesi
  eski 500-kar maskesinden 9 satır fazlaysa eski ikili kendi aralarında tutarlıdır; yeni meta ile
  eski npy karıştırılmamalıdır). Per-kitap meta'lar stamp silinince eski mtime kuralıyla geçerlidir;
  `build_vector_index` ilk koşuda stamp'ları yeniden üretir. Yedek klasörü silinmez; gerekirse
  müdür kararıyla ayrıca arşivlenir.
- Kod geri alma: `git checkout <önceki> -- scripts/build_vector_index.py scripts/ask_kovan.py` +
  `scripts/meta_onar.py` / yeni testleri kaldırma (müdür; ajanlar commit/reset yapmaz).

---

## 7. Entegrasyon notları (U1–U5 ve müdür için)

1. **U5 `space_explore.read`**: meta `text` artık tam metin olsa bile `read` hedefi doğrudan
   `cleaned/<slug>/<slug>.md` içindeki `<!-- s.N -->` bloğudur (plan §3.6); meta yolu yedek.
   `search` (BM25) tüm `text`'i tokenize eder → süre ölçülmeli (K2 beklentisi ~4×; kabul < 5 sn).
   `search` bağlam penceresi (`context`) ve `books` bütçesi kendi kırpmasını yapmaya devam eder.
2. **U5 `space_pack` / `kovan_grind`**: `_all.meta.jsonl` artık satır sonludur (`\n`), `count_lines`
   ve `splitlines()` aynı sonucu verir. `build_vector_index.py` geçerli kitap kalmazsa `_all`'ı
   **yazmaz** ve **rc=1** döner; normal koşu rc=0. `stage_vector` çıktısındaki `HATA:` satırları
   log'a düşer. `manifest` sayaçları `_all.meta.jsonl` satır sayısından okunmalıdır (23.625 beklenir).
3. **U5 `kovan_grind` graf/cards**: LLM grafı yalnız `kind == "book"` chunk'larına uygulanır; ofis/kod
   chunk'ları `kind` meta alanından ayırt edilir (plan §3.6). `batch_extract` `text` alanını chunk
   metni olarak kullanmıyorsa (md'den pencere bölüyor) etkilenmez; `meta` üzerinden metin okuyan
   her tüketici artık 500 kar değil tam metin alacağını bilmelidir (gerekirse kendi kırpar).
4. **U1 ofis / U3 kod dönüştürücüleri sözleşmesi**: `cleaned/<slug>/_meta.json` (kind, sheets/slides/
   langs/...) + `symbols.jsonl` (`no,name,type,line_start,line_end,path?`). `meta_satiri` xlsx'te
   `sheets[].pages` içinde p0 arar (p0==p1), pptx'te `slides[].pages`, kodda `symbols.jsonl` `no==p0`
   (p0==p1). Bloklar tekil `<!-- s.N -->` ve ≤2400 kar olmalıdır (plan §3.2); aksi halde `chunk_book`
   sayfa gruplaması eski davranışla devam eder (tek uzun sayfa bölünmez).
5. **`ask_kovan.retrieve` / `esik_kalibrasyon` / `hybrid_ask`**: reranker artık pencere bazlı
   (500/250, max) çalışır (§10); `retrieve`/`retrieve_cards` imzası ve `(meta, skor)` dönüşü aynıdır,
   `hybrid_ask.kovan_cevap` değişmez. Tam metin + pencere max sonrası RR skor dağılımı değiştiğinden
   Dalga C'de `esik_kalibrasyon.py` yeniden koşulup eşik dosyası güncellenmeli, ardından 30 soru eval
   tekrarlanmalı (plan risk tablosu). `hybrid_ask.kovan_cevap` aynı `answer(q, hits)` imzasını kullanır
   (kartlar `answer` içinde tembel çekilir); `_prompt_kur`/`_baglam_kur` saf fonksiyonlardır.
6. **`ask_kovan.answer` kartlar**: `cards` açıkça `[]` verilirse `retrieve_cards` çağrılmaz (eski
   davranış); `cards=None` iken `retrieve_cards` hata verirse `[]` olur. Kartlar bütçe nedeniyle
   düşürülebilir; `run_one`/`--eval` kaynak listesi `hits`/`cards` tam listesini basmaya devam eder
   (prompt'ta düşen alt sıradaki kaynaklar cevap metninde atıflanmamalıdır; atıf biçimi değişmedi).
7. **Testler**: `test_vektor_meta.py` (32 test) + `test_meta_onar.py` (11 test); GPU/LLM/ağ yok,
   `kovan_llm` yalnız `sys.modules`'a sahte modül konarak sınanır (gerçek `kovan_llm`/`.env` okunmaz).
   Tam `discover` (22 Aralık 2026, U2 koşusu): **305 test OK** (U2 öncesi 227; diğer ajanların
   paralel ekleriyle).
   `test_portability.py` kapsamı: tüm `scripts/*.py` py_compile + gömülü makine yolu taraması
   (`build_vector_index.py`, `meta_onar.py`, `ask_kovan.py` temiz).
8. **Hız/disk**: gerçek space'te `meta_onar --kuru-kosu` 0,52 sn; tam koşu `_all` yazımı (~97 MB)
   + yedek kopyası (~119 MiB) ile birkaç saniye. `ask_kovan.retrieve` her çağrıda `_all.npy` +
   tam-metin meta'yı yükler (meta 13,5 → 53 MB; RAM etkisi K4 §2.12'deki öneri kapsamında ayrı iş).

---

## 8. Testler ve doğrulama komutları

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$py = "D:/kovan/.venv/Scripts/python.exe"
& $py -m unittest discover -s tests -p "test_vektor_meta.py" -v    # 40 test OK (chunk v2 dahil, §11)
& $py -m unittest discover -s tests -p "test_meta_onar.py" -v      # 11 test OK
& $py -m unittest discover -s tests -p "test_rerank_pencere.py" -v # 12 test OK (Dalga C, §10)
& $py -m unittest discover -s tests                                # tam paket (U2: +63 test)
```

`test_rerank_pencere.py` (Dalga C reranker pencere düzeltmesi) kapsamı §10.3'te; komşu testler
`test_fixes` 14 OK · `test_ret_kalite` 15 OK · `test_esik_kalibrasyon` 21 OK · `test_portability`
15 OK · `test_fact_cards` 15 OK.

`test_vektor_meta.py` kapsamı: `meta_satiri` (kitap/py/xlsx/pptx/repo/aralık/bozuk meta), gömme öneki,
stamp yaz/oku + `tazelik_karari` kararları (aynı sha → atla, md değişmiş → yeniden göm, stamp yok +
eski mtime → atla, yeni md → yeniden göm, npy/meta yok → yeniden göm), `_indeksle` ile gömme/atlama/
değişim/`--yenile`, atomik yazım, tam-metin sha1 dedupe (aynı metin bir kez; ilk 500 aynı farklı
kuyruklar ikisi de kalır), satır uyumsuzluğu ve bozuk satırda kitabın `_all` dışı kalması, hepsi
geçersizse `_all` yazılmaması, eval raporu biçimi, `chunk_book` v2 (§11: 8 test — 1200 tavanı, sayfa
içi paragraf/cümle/kelime/karakter bölme, sayfa içi paketleme, sayfalar arası aç gözlü birleştirme,
boş sayfalar, sayfa işaretsiz fallback, içerik kaybı yok; gerçek cleaned 90 eser salt okunur:
56.286 chunk, tümü ≤1200), `ask_kovan` prompt bütçesi (kırpma, biçim, hedef/sert tavan, skorla
düşürme, `answer` + sahte `kovan_llm`, `retrieve` uyumsuzluk hatası).

`test_meta_onar.py` kapsamı: sentetik 3 kitaplı space'te `isle` (tam metin, satır sayıları, npy
değişmezliği, stamp, yedek klasörü + eski 500-kar kopyalar, JSON rapor + alanlar, `_all` hizası),
ikinci koşu idempotent (yeni yedek/rapor; eski yedek ezilmez), `md` değişmiş kitap
`yeniden_gomme_gerekli` + dokunulmamış + eski satırlarıyla `_all`'da, stamp sha çelişkisi, 500-kar
dedupe → tam-metin dedupe maske değişimi (2 → 3 satır, kopya 1), bozuk/boş meta satırı + boş md +
mdsiz + npysiz kitaplarda çökme yok, py/xlsx/pptx v2 alanları, `--kuru-kosu` (fonksiyon + CLI) hiçbir
dosya/klasör oluşturmaz, CLI `KOVAN_SPACE` ile space seçimi, cleaned yoksa çökme yok. (7. tur:
sentetik sayfa uzunlukları chunk v2'nin 1200 tavanına uyarlandı — 1150/1100 kar; 3/2/1 chunk
sayıları ve tüm iddialar aynen korundu, bkz. §11.5.)

---

## 9. Açık noktalar / riskler

- **Reranker skor kayması (çözüldü, §10)**: tam metin + uzun chunk'lar (max 96.038 kar) CrossEncoder'da
  512 token'da baştan kesiliyordu (xtra17 0.8461 → 0.0213; kalibrasyon `onelerilen_esik=null`).
  Pencere bazlı puanlama (500/250, max) eklendi; Dalga C'de kalibrasyon + eval yeniden koşulacak
  (eval ≥29/30 kapısı korunur).
- **`meta_onar` içerik değişimini aynı chunk sayısında göremez**: ilk koşuda stamp yoktur; satır
  sayısı aynı kaldıkça yeni md metni yazılır ama npy eski metnin vektörüdür. Bu durum `meta_onar`
  sonrası `build_vector_index --yenile <slug>` ile çözülür (veya md değişimi stamp yazıldıktan sonra
  olmuşsa `meta_onar` stamp çelişkisini yakalar ve kitabı `yeniden_gomme_gerekli` yapar).
- **`_all` satır sayısı +9**: 23.616 → 23.625; `space_pack`/`manifest`/doküman sayıları Dalga C'de
  buna göre güncellenmeli (U5).
- **`all_oncesi`/`all_sonrasi` tanımı**: `all_oncesi` mevcut `_all.meta.jsonl` satır sayısı;
  ikinci ve sonraki koşularda `all_sonrasi`'na eşitlenir (idempotentlik göstergesi).
- **`loc` için `p0=p1=0`**: sayfa işaretsiz md chunk'larında `s.0` üretilir (plan §3.3 `null`
  diyordu; görev tanımındaki `s.{p0}` kuralı uygulandı; ileride `null` istenirse tek satırlık değişim).
- **Gerçek space'e yazılmadı**: bu ajan yalnız salt okunur doğrulama + temp kopya ile çalıştı;
  `meta_onar` gerçek koşusu Dalga C'de müdür tarafından §5 sırasıyla yapılacak.

---

## 10. Reranker pencere düzeltmesi (Dalga C)

**Durum:** uygulandı (22 Aralık 2026, Dalga C'de yakalanan kalite regresyonu) · **Dosyalar:**
`scripts/ask_kovan.py`, `tests/test_rerank_pencere.py` (yeni, 12 test), bu bölüm.

### 10.1 Sorun
Tam metin meta sonrası `ask_kovan.retrieve` reranker'a chunk'ın 500-kar kırpığı yerine **2400+ kar
tam metnini** veriyordu. `CrossEncoder(..., max_length=512)` (bge-reranker-v2-m3) 512 token'dan
uzun girdiyi baştan keser; uzun chunk'ların skorları çöktü ve kalibrasyon dağılımları örtüştü.
Gerçek space'te (90 eser, 24.216 chunk, tam metin) ölçüm:

| Soru | Eski 500-kar reranker girdisi | Şimdi tam metin | Pencere (W=500, stride=250) max |
|---|---|---|---|
| xtra17 (native-beklenen) | 0.8461 | **0.0213** | **0.8461** ✓ |
| xtra11 (native-beklenen) | 0.2551 | 0.1678 | **0.4096** ✓ |
| ac001 (native-beklenen) | 0.3059 | 0.1663 | **0.4207** ✓ |
| xtra2 (native-beklenen) | — | 0.1695 | **0.9097** ✓ |
| ac002 (fallback-beklenen) | 0.0633 | 0.0343 | 0.0633 |
| OOD "Gökdelenlerde rüzgar yükü…" | 0.0168 | 0.0048 | 0.0248 |
| OOD "Rüzgar türbini…" | 0.0344 | 0.0271 | 0.0559 |
| OOD "Güneş Sistemi…" | — | 0.0009 | — |

Sonuç: `esik_kalibrasyon.py` `önerilen_esik=null` verdi (max_ood 0.1186 ≥ min_native 0.0213;
dağılımlar örtüştü) → eşik dosyası bozuldu; 30 soru eval 28/30'a düştü. Tipik 2400+ kar chunk'ta
tam metin skoru, chunk'ın ilk 512 token'ının (500-kar başından da farklı bir kesit) skoruydu.

### 10.2 Çözüm (`scripts/ask_kovan.py`)
- Sabitler: `RERANK_PENCERE_KAR = 500`, `RERANK_ADIM_KAR = 250`.
- **`pencere_bol(text, W=500, stride=250) -> list[str]`** (saf): `len(text) <= W` ise `[text]`
  (boş metin `[""]`); değilse `start = 0, stride, 2*stride, …` için `text[start:start+W]` kayan
  pencereler; `start + W >= len(text)` olunca durur → son pencere metnin sonunu içerir, sonsuz döngü
  yok. `W=500, stride=250, 1200 kar` → 4 pencere: `0-500`, `250-750`, `500-1000`, `750-1200`
  (son pencere 450 kar). `W/stride <= 0` → `ValueError`; `stride >= W` (atlamalı) durumda son
  pencere `text[-W:]` ile sonu kapsayacak şekilde eklenir, boş pencere üretilmez.
- **`rerank_puanla(rr, q, metinler) -> list[float]`** (saf; `rr.predict` dışında yan etki yok):
  her metin için pencereler üretilir, **tüm `(q, pencere)` çiftleri tek `rr.predict(pairs,
  show_progress_bar=False)` çağrısında** skorlanır, sonra her metin için **o metnin pencerelerinin
  maksimumu** döner (uzunluk = `len(metinler)`; boş listede `predict` çağrılmaz). Böylece chunk'ın
  herhangi bir 500-kar penceresindeki güçlü kanıt adayın skoruna yansır.
- **`retrieve(q, top_k=5, cand=24)`**: `top = argsort(-sims)[:cand]`; `texts = [meta[i]["text"]
  for i in top]`; `scores = rerank_puanla(rr, q, texts)`; `order = argsort(-scores)[:top_k]`;
  `[(meta[top[i]], float(scores[i])) for i in order]` — imza, sıralama ve `(meta, skor)` dönüş
  biçimi aynı. `rerank_model()` hâlâ `CrossEncoder(..., device=kp.device(), max_length=512)`.
- **`retrieve_cards(q, top_k=3, cand=12, esik=0.05)`**: aynı `rerank_puanla` yardımcısını kullanır;
  kart metinleri kısaysa tek pencere → skorlar ve `esik` davranışı eskiyle aynı (uzun kartta pencere
  max'ı geçerli).
- `answer` / `_prompt_kur` / `_baglam_kur` / çıktı biçimi / atıf biçimi **değişmedi**.

### 10.3 Ölçüm ve maliyet
- Kalite: yukarıdaki tablo — native-beklenen 4 soru pencere max ile eski 500-kar davranışını geri
  kazanıyor (xtra17 0.8461, xtra11 0.4096, ac001 0.4207, xtra2 0.9097); OOD skorları düşük kalıyor
  (0.0248–0.0559; ac002 fallback 0.0633) → native/OOD ayrımı yeniden kuruluyor.
- Maliyet: sorgu başına ~157–243 `(soru, pencere)` çifti, tek `predict` partisinde ≈ **1,5–2,2 sn**
  (GPU, model yüklü) — kabul edilebilir. `cand=24` uzun chunk'larda pencere sayısını artırabilir
  (chunk ≤ ~4.800 kar ise 24 aday × ~10–19 pencere); model yüklüyken eval 30 soru için ek süre
  ölçülmeli.
- Testler: `tests/test_rerank_pencere.py` — `pencere_bol` (kısa/boş/500 sınırı, 1200 → 4 pencere,
  5000 → 19 pencere + son kapsama, özel W/stride, hatalı parametre), `rerank_puanla` (tek `predict`
  çağrısı, çift sayısı = toplam pencere, çift sırası, metin skoru = pencere max'ı, boş liste),
  `retrieve` (temp `_all.npy`/`_all.meta.jsonl` + sahte emb/reranker: uzun chunk'ın gizli
  penceresindeki 0.95 ile ilk sıraya gelmesi, vektör benzerliği düşükken bile; `top_k`; satır
  uyumsuzluğunda `ValueError`), `retrieve_cards` (pencere max + `esik` filtresi, float16 kart npy).
  GPU/LLM yok. Komşu testler: `test_fixes` 14 OK, `test_ret_kalite` 15 OK, `test_esik_kalibrasyon`
  21 OK, `test_vektor_meta` 32 OK, `test_meta_onar` 11 OK, `test_portability` 15 OK,
  `test_fact_cards` 15 OK.

### 10.4 Sonrası (müdür)
1. `esik_kalibrasyon.py` gerçek space'te (90 eser, tam metin, pencere bazlı reranker) yeniden koşulur →
   `outputs/logs/esik_kalibrasyon.json` yeni `önerilen_esik` ile güncellenir (max_ood < min_native
   aralığı yeniden açılmalı; `önerilen_esik=null` kalmamalı).
2. `hybrid_ask.py --eval` (shim ayakta) 30 soru → hedef 30/30 (kabul ≥29/30), 0 RED, 0 hata;
   `faz1_kabul_30.md` güncellenir.
3. Eval süresi ölçülür (pencere başına ~1,5–2,2 sn/sorgu); gerekirse `cand`/pencere ayarı raporlanır.
4. `docs/kapasite_uygulama_kaydi.md` / README sayıları bu düzeltmeyle birlikte yazılır.

---

## 11. Chunk v2 (7. tur) — `MAX_CHARS = 1200`

**Tarih:** 23 Aralık 2026 · **Ajan:** U2 · **Temel commit:** `d8edf0b` (90 eser, tam metin, 24.216 chunk)
**Dosyalar:** `scripts/build_vector_index.py` (`chunk_book` v2 + `_CUMLE_AYIR`, `_kelime_bol`,
`_paragraf_bol`, `_sayfa_birimleri`, `_sayfasiz_chunklar`), `tests/test_vektor_meta.py`
(`TestChunkBook` 8 test + fixture sayfa uzunlukları), `tests/test_meta_onar.py` (sentetik sayfa
uzunlukları ≤1200'e uyarlandı; 3/2/1 chunk sayıları korundu), bu bölüm.
**Kullanıcı sorusu:** "sayfalar çok az chunka bölünmüş, mantıklı mı?" → ölçüm: `MAX_CHARS = 2400`
gerçek bir tavan değildi; dev chunk'lar embedding ve prompt tarafından görülmüyordu.

### 11.1 Eski durum (6. tur sonu ölçümü — 90 eser, 24.216 chunk, tam metin)

| Ölçüt | Değer |
|---|---|
| chunk > 1800 kar (LLM prompt kırpma sınırı) | **15.778 chunk (%65,16)** — metnin **%77,85'i** |
| chunk > 2400 kar (`MAX_CHARS` hedefi) | **7.414 chunk (%30,62)** — metnin **%44,65'i** |
| chunk > 4000 kar | **725 chunk (%2,99)** — metnin **%6,91'i** |
| max / medyan / toplam | **96.038** kar / 2.054 kar / 52.790.224 kar (ort. ~2.180) |

Neden: `chunk_book` yalnız sayfa sınırında grupluyordu (`<!-- s.N -->` sayfaları arası toplam
≤2400 ise birleştir; değilse yeni chunk) ve **tek sayfa >2400 kar ise bölmüyordu**. Yoğun iki
sütunlu arXiv/NASA PDF'lerinde sayfa bloğu 4.200–6.800 kar olabiliyor (ör. `arxiv-1606-05830`:
25 sayfa = 25 chunk, ort. 6.758 kar). Sonuç: bge-m3 `max_seq_length=512` (~2.000 kar) ve LLM
prompt'u (chunk başına ≤1.800 kar, §4) chunk'ların çoğunun yalnız başını görüyordu.

### 11.2 Yeni kural (`chunk_book` v2)
- **`MAX_CHARS = 1200`** (ad korundu): chunk başına **sert tavan**; önerilen ~300 token
  (≈1200 kar / 4) → bge-m3 512 token sınırının ve LLM prompt 1800 kar kırpmasının içinde kalır.
- **Sayfa işaretli md (`<!-- s.N -->`):**
  1. Her sayfa metni `strip()` edilir; boş sayfa atlanır. `len ≤ 1200` ise sayfa tek birimdir
     (`(sayfa_no, metin)`, metin aynen korunur).
  2. Sayfa > 1200 kar ise `_sayfa_birimleri` önce **paragraf** sınırından (`\n\s*\n`) parçalara
     böler; paragraf > 1200 ise `_paragraf_bol` **cümle/satır** sınırından (`. `, `? `, `! `, `; `,
     `\n` — `_CUMLE_AYIR = (?<=[.?!;])[ \t]+|\s*\n\s*`) ayırır; cümle de > 1200 ise `_kelime_bol`
     **kelime** sınırından; tek "kelime" bile > 1200 ise **karakter** sınırından böler. Her parça
     ≤1200 kar.
  3. Parçalar sayfa içinde sırayla ≤1200 kar birimlere paketlenir (`"\n\n"` ile birleştirilir; aynı
     `sayfa_no`). Bir sayfa > 1200 ise birden çok birim (hepsi aynı sayfa no) verir.
  4. Ardışık birimler **sayfalar arası aç gözlü** birleştirilir: `len(cur) + 2 + len(t) ≤ 1200`
     ise aynı chunk (`p1` = yeni sayfa no), değilse yeni chunk. Sonuç `(book, p0, p1, text)`:
     **her chunk `0 < len(text) ≤ 1200`**; büyük sayfa birden çok chunk (hepsi `p0=p1=sayfa_no`),
     küçük ardışık sayfalar tek chunk (`p0..p1`). Boş sayfa/parça atlanır; tüm sayfalar boşsa `[]`.
- **Sayfa işareti olmayan md:** paragraflar `_paragraf_bol` ile ≤1200 parçalara bölünür, ≤1200
  chunk'lara paketlenir; `(slug, 0, 0, metin)` (eski davranışın tavanlı hali).
- **Metin kaybı yok:** sayfa metinleri strip edilmiş haliyle; parçalar `"\n\n"` ile birleştirilir;
  bölme noktalarındaki ayırıcı boşluk/satır sonu `"\n\n"` olur (içerik normalize edilmiş halde
  birebir aynı: `norm_ws("\n\n".join(chunk metinleri)) == norm_ws("\n\n".join(sayfa metinleri))`).
  Cümle/kelime sınırından bölmede noktalama ve kelimeler korunur; dev kelime karakterle bölünür.
- **Değişmeyenler:** stamp/tazelik, meta v2 alanları (`kind/loc/symbol/symbol_type/lang`), tam-metin
  sha1 dedupe, `_all` kurulumu, `--yenile`, eval raporu, `_indeksle` hata davranışı aynen. `loc`:
  `p0==p1` ise `s.N`, aralık `s.a-b`; büyük sayfanın her parçası `s.N` taşır. Kod/ofis sayfa
  blokları (≤2400 kar) artık 1–2 parçaya bölünebilir; `symbols.jsonl`/`sheets[].pages`/
  `slides[].pages` eşlemesi `p0==p1` ile çalışmaya devam eder (bölünen sembolün/sayfanın her
  parçası aynı `no` → aynı `symbol`/`loc` alanlarını taşır; kısa blok tek chunk kalır).

### 11.3 Beklenen etki

| Katman | Etki |
|---|---|
| Embedding (bge-m3, 512 token) | Her chunk ≤1200 kar (~300 token) → 512 token sınırının tamamı görülür; önce chunk'ların ~%33–62'si sınırı aşıyordu, 6. tur sonu >1800 kar oranı %65,16 idi |
| LLM prompt (`ask_kovan`) | Chunk ≤1200 < 1800 kar kırpma sınırı → `_chunk_kirp` normalde hiç kırpmaz; LLM her chunk'ın tamamını görür (orta kısım kaybı yok, §4) |
| Reranker (pencere 500/250, §10) | Uyumlu: kısa chunk 1–3 pencere; uzun dev chunk'lardaki çok sayıda pencere ve maliyet düşer |
| Chunk sayısı | 24.216 → **56.286** (~2,32×); kitap toplamı 56.286, tam-metin kopya 236 → `_all` **56.050** satır |
| `_all.npy` | 99.188.864 B (94,59 MiB) → ~**229.580.928 B (218,95 MiB)** (56.050 × 1024 × 4 + başlık) |
| Meta | per-kitap toplam ~57,20 MiB (90 kitap); `_all.meta.jsonl` 57.613.410 B (54,94 MiB) → ~**59.780.506 B (57,01 MiB)** — satır sayısı 2,37× ama metin toplamı sabit |
| BM25 (`space_explore search`) | Token sayısı ~4× (52,5 M kar); süre ölçülmeli (hedef <5 sn; aşılırsa önbellek/posting — U5 `docs/olcek_notu.md`) |
| `space_explore read` / `table` / `slide` | Etkilenmez: `read` doğrudan `cleaned` md sayfa bloğunu okur (§7); meta `p0=p1=sayfa` eşleşmesi korunur |
| Graf / kartlar | `batch_extract.chunk_file` kendi 4000/200 pencerelerini kullanır → chunk v2'den bağımsız; `build_fact_cards`/`kart_sayfa` değişmez |

### 11.4 Gerçek cleaned üzerinde salt okunur ölçüm (23 Aralık 2026, 90 eser)
`D:\kovan\spaces\aero-control\cleaned` üzerinde `chunk_book` (salt okunur; hiçbir dosya yazılmadı):

| Ölçüt | Değer |
|---|---|
| eser / toplam chunk | **90 / 56.286** (tür: book 56.286) |
| min / medyan / ort. / p95 / p99 / max | **5** / **1.134** / 932,6 / 1.197 / 1.200 / **1.200** kar |
| > 1200 kar olan chunk | **0** |
| boş chunk | **0** |
| toplam metin | 52.492.830 kar (normalize edilmiş; 6. tur 52.790.224 kar — fark ~0,56% yalnız bölme noktası boşluk normalizasyonu) |
| içerik kaybı (normalize yeniden kurma) | **0 / 90 kitap** (tüm kitaplarda `norm_ws` eşit) |
| süre | ~4,9 sn (90 md, tek çekirdek) |
| kitap toplamı / kopya / `_all` | 56.286 / 236 / **56.050** |

Test çıktısı (`test_vektor_meta.py`): `[chunk_book v2 gercek cleaned] 90 eser, 56286 chunk,
min=5 medyan=1134 max=1200 >1200=0`. Eski 24.216 → yeni 56.286 (~2,32×); hedef aralık
(>30.000, ≤60.000) testte sabit sayı yerine aralık olarak doğrulanır.

### 11.5 Testler
```powershell
$env:PYTHONIOENCODING = 'utf-8'
$py = "D:/kovan/.venv/Scripts/python.exe"
& $py -m unittest discover -s tests -p "test_vektor_meta.py"   # 40 test OK (8 yeni chunk v2 testi)
& $py -m unittest discover -s tests -p "test_meta_onar.py"     # 11 test OK
& $py -m unittest discover -s tests -p "test_rerank_pencere.py" # 12 test OK
& $py -m unittest discover -s tests -p "test_fixes.py"         # 14 test OK
```
`TestChunkBook` (8 test): `MAX_CHARS == 1200`; 3000+ kar tek sayfa → ≥3 chunk, hepsi `p0=p1==sayfa`,
her biri ≤1200, cümle sınırından bölünmüş, sonraki sayfa ayrı; 500+600+300 → `(1,2)` + `(3,3)`;
5 küçük sayfa tek chunk `(1,5)` / 4×303 → `(1,3)` + `(4,4)`; sayfa içi 3 paragraf (~620 kar) →
3 ayrı chunk; uzun tek paragraf cümle sınırından 2 parça; noktalamasız uzun paragraf kelime
sınırından; 2500 kar dev kelime karakterle ≥3 parça; boş sayfalar atlanır, tümü boş → `[]`;
sayfa işaretsiz md paragraflar + tavan + yeniden kurma; karışık sayfalarda içerik kaybı yok; py
sembol ve xlsx sayfa blokları >1200'e bölününce `p0=p1` eşlemesi/sembol alanları korunur; gerçek
cleaned 90 eser salt okunur (tümü ≤1200, boş 0, içerik kaybı 0, aralık 30.000 < N ≤ 60.000).
Test fixture'ları: `TestDedupeVeAll`, `TestTazelikStamp`, `TestSatirUyumsuzlugu` sayfa metinleri
1200 tavanına uyarlandı (üst sınır altında, aynı chunk sayısı ve aynı iddialar); `test_meta_onar.py`
sentetik sayfa uzunlukları 1300–1400 → 1100–1150 yapıldı (3/2/1 chunk sayıları, `_all` satır
sayıları, dedupe maske senaryoları aynen korundu).

### 11.6 Yeniden indeksleme planı (müdür — Dalga C benzeri, gerçek space'e bu ajan yazmaz)
1. **Yedek:** `index/vector/` altındaki tüm `*.npy`, `_all.npy`, `*.meta.jsonl`, `_all.meta.jsonl`,
   `*.stamp.json` → `index/vector/_bak_chunkv2_<YYYYmmdd_HHMMSS>/` (kopya/taşıma; silme yok).
2. **Yeniden gömme:** seçenek A (önerilen): yedekten sonra `*.npy` + `*.meta.jsonl` + `*.stamp.json`
   (ve `_all.*`) `index/vector/` dışına alınmışsa düz `python scripts/build_vector_index.py` tüm 90
   kitabı yeniden gömer (56.286 chunk; GPU ~8–10 dk tahmini; bge-m3 `max_seq=512`; `_all` 56.050
   satır). Seçenek B: dosyalar yerinde kalacaksa `--yenile <slug>` her kitap için tekrarlanır
   (ör. `cleaned/*` adlarından üretilen argüman listesi). **Dikkat:** yalnız `*.stamp.json`
   silmek yetmez — stamp yokken eski mtime kuralı (`md mtime ≤ npy/meta mtime`) devreye girer ve
   md'ler npy'lerden eski olduğu için kitaplar atlanabilir; `--yenile` veya npy/meta'nın da
   kaldırılması gerekir.
3. **Doğrulama (salt okunur):** `_all.meta.jsonl` satır = 56.050, `_all.npy` (56050, 1024);
   her kitap meta satırı = npy satırı = `chunk_book(md)` uzunluğu; tüm `text` ≤1200; `loc`
   `s.N`/`s.a-b`; `*.stamp.json` 90 adet (`chunks` yeni sayılar, `seq=512`).
   `meta_onar.py --kuru-kosu`: `onarilan 0`, `yeniden_gomme_gerekli 0` beklenir (tüm kitaplar taze
   stamp'lı; chunk'lar zaten v2).
4. **Paket/manifest:** `space_pack.py` + `manifest` v2 sayıları (chunks 56.050 `_all` / 56.286
   kitap toplamı, meta boyutu) güncellenir (U5).
5. **Kalibrasyon:** `esik_kalibrasyon.py` (yeni chunk'lar + reranker pencere 500/250) → yeni
   `önerilen_esik`; ardından `hybrid_ask.py --eval` 30 soru → hedef 30/30 (kabul ≥29/30), 0 RED;
   `faz1_kabul_30.md` güncellenir; BM25 `search` süresi ölçülür.
6. **Doküman:** README/gece raporu/kapasite kaydı sayıları (90 eser, 56.286/56.050 chunk).

### 11.7 Geri alma
- Veri: `_bak_chunkv2_<ts>/` içindeki `*.npy`, `*.meta.jsonl`, `*.stamp.json`, `_all.npy`,
  `_all.meta.jsonl` dosyalarını `index/vector/`'e geri kopyala (yedek tüm dosyaları içeriyorsa
  klasörü yerine koymak yeterli); eski 24.216 chunk'lık indeks ve tam-metin meta geri gelir.
  Yedek klasörü silinmez; eski `esik_kalibrasyon.json` yedeği de saklanmalı (kalibrasyon + eval
  eski eşikle tekrarlanır).
- Kod (commit sonrası, müdür; ajanlar commit/reset yapmaz):
  `git checkout d8edf0b -- scripts/build_vector_index.py tests/test_vektor_meta.py tests/test_meta_onar.py docs/temsil_derinligi_uygulama.md`.
  `ask_kovan.py` pencere düzeltmesi (§10) chunk v2'den bağımsızdır, geri alınmaz.

### 11.8 Entegrasyon notları
- **U5 `space_explore`**: `read` cleaned md sayfa bloğunu okur (tam sayfa; büyük sayfa artık
  birden çok chunk olsa da `read <kitap> <sayfa>` tam sayfayı verir). `search` yeni chunk metinleri
  (≤1200) üzerinde BM25; `meta` satır sayısı 2,37× arttı (bellek/süre ölçümü). `books`/`stats`/
  `overview` sayıları `space_pack` ile güncellenmeli.
- **`meta_onar.py`**: `chunk_book` v2'yi kullanır. Re-index öncesi eski indekste çalıştırılırsa
  tüm kitaplar `yeniden_gomme_gerekli` olur (satır sayıları uyuşmaz) ve `_all` değişmez — beklenen
  davranış; `meta_onar` yalnız re-index sonrası/aynı chunk sürümüyle anlamlıdır.
- **`build_vector_index.py`**: dış arayüz aynı (`chunk_book`, `meta_satiri`, stamp, `--yenile`);
  çağıranlar (`kovan_grind` `stage_vector`, `meta_onar`) değişmeden çalışır.
- **`ask_kovan`**: `retrieve`/`retrieve_cards` pencere bazlı rerank (§10) kısa chunk'larla daha az
  pencere üretir; `_chunk_kirp` 1800 sınırı artık normalde devreye girmez; prompt bütçesi (§4)
  aynı. Reranker skor dağılımı chunk boyu değiştiği için kalibrasyon + eval yeniden koşulmalı.
- **Graf/kart**: `batch_extract` 4000/200 pencereleri ve `build_fact_cards` chunk v2'den bağımsız;
  `kanit_sayfa`/`kart_sayfa` etkilenmez. Yalnız `_all` meta tüketicileri (search, ask_kovan) yeni
  satır sayısına göre çalışır.
- **`retrieval_smoke.py`**: kendi `chunk_book` kopyasını (2400) kullanır; bu tur kapsam dışı — ileride
  ortak `build_vector_index.chunk_book`'a bağlanabilir.
- **Testler**: `test_vektor_meta.py` 40 OK, `test_meta_onar.py` 11 OK, `test_rerank_pencere.py` 12 OK,
  `test_fixes.py` 14 OK (komşu: `test_portability` 15 OK, `test_ret_kalite` 15 OK,
  `test_esik_kalibrasyon` 21 OK, `test_pack_v2` 13 OK, `test_grinder` 31 OK, `test_fact_cards` 15 OK).
  Tam `discover` diğer ajanların dosyaları tamamlanınca müdürce koşulur.

---

## 12. Chunk v2 sonrası reranker penceresi: 500/250 → **700/350** (2026-12-23, Dalga D)

Chunk v2 re-index'i (90 eser → 56.286 chunk, `_all` 56.050) sonrası ilk kalibrasyon 500/250 pencereyle **örtüştü**:
native-beklenen min 0,3383 (xtra1) ↔ OOD max 0,3488 ("Dünyanın en büyük okyanusu…") → `onerilen_esik=null`.
W=400/500/600/700/900/1100 deneyinde **W=700 / stride=350** en temiz ayrımı verdi (xtra1 0,4289 · ac002 0,1116 ·
okyanus 0,2584). `ask_kovan.RERANK_PENCERE_KAR = 700`, `RERANK_ADIM_KAR = 350`; `test_rerank_pencere.py` sabit/pencere
sayıları güncellendi (12 OK). Yeni kalibrasyon: güvenli aralık **[0,2584, 0,4289] → önerilen eşik 0,33**
(ayrıntı `docs/esik_kalibrasyon.md` §7). §10'daki 500/250 ölçümleri chunk v1 dönemine aittir; mantık aynıdır
(aday chunk → W'lik kayan pencereler → tek predict → pencere max'ı).

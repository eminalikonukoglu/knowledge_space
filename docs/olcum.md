# Ölçüm Düzeni (H6) — Ayar Seti ↔ Sınav Seti, Üç Puan, Hakem, CI; Dalga 3-8 Sonuçları

> Ajan 5 — Kurulum, güvenlik ve ölçüm (H4, H6, H11, H14) · Dalga 1 (kod) 2026-12-23 ·
> **Dalga 3 (ölçüm) 2026-12-23 akşam** · **Dalga 4 (ölçüm tazeleme) 2026-12-24** — bu belge hem
> düzeni hem de gerçek LLM ile yapılan bağımsız ölçümün sonuçlarını içerir.
>
> İlgili: [`docs/sinav_seti.md`](sinav_seti.md) (setlerin içeriği) · [`docs/panel.md`](panel.md) (H11) ·
> [`docs/plan_5_ajan_sonuc.md`](plan_5_ajan_sonuc.md) (5 ajanlı planın kapanışı) ·
> `eval/ayar_seti.yaml` · `eval/sinav_seti.yaml` · `scripts/esik_kalibrasyon.py` ·
> `scripts/sinav_eval.py` · `scripts/hakem_puanla.py` · `.github/workflows/ci.yml` ·
> `tests/test_sinav.py` · `tests/test_kurulum.py` · `tests/test_panel.py`
>
> **Dalga 4 notu (2026-12-24):** veri değişti (D1 OCR4: 4 açık bozuk-OCR kitabı yeniden OCR) ve ölçüm aynı yöntemle yinelendi → **§11**. §4-§6 Dalga 3 (2026-12-23) sonuçlarıdır, tarihsel olarak korunur.
>
> **Dalga 5 notu (2026-12-24 akşam):** OCR5 (kalan 4 bozuk-OCR kitabı) + Q2 denetim düzeltmeleri (ret bağlamı, paylaşım filtresi) sonrası ölçüm → **§12**. §11 (Dalga 4) ve §4-§6 (Dalga 3) tarihseldir.
>
> **Dalga 6 notu (2026-12-25):** D2 (20 açık eserin grafı + `graf_norm` + `kanit_sayfa` + `build_fact_cards` + `kart_sayfa` + `space_pack`; `docs/graf20_acik_2026-12-25.md`) sonrası ölçüm → **§13**. §12 (Dalga 5), §11 (Dalga 4) ve §4-§6 (Dalga 3) tarihseldir.
>
> **Dalga 7 notu (2026-12-25 akşam):** `ret_mi` ondalık-nokta düzeltmesi (`ac59048`: 3 kalıpta `[^.]` → `(?:[^.]|\.(?=\d))`; Dalga 6'nın o006 bulgusu) sonrası ölçüm → **§14**. Veri değişmedi (D2 sonrası). §13 (Dalga 6) tarihseldir; §13.2'deki o006 notu için §14.2'ye bakın.
>
> **Dalga 8 notu (2026-12-26):** `ret_mi` D8 düzeltmesi (`51aec3d`: kapsam-dışı ret girişi `bilgi uzay… dışında` / `korpus… dışında` + "ancak … karşılıyor/cevaplıyor/yanıtlıyor/açıklıyor" karşıtlığı; Dalga 7'nin o009 bulgusu) + **denetçi istemiyle ikinci hakem geçişi (B3)** sonrası ölçüm → **§15**. Veri değişmedi (D2 sonrası). §14 (Dalga 7) tarihseldir; §14.2'deki o009 notu için §15.2'ye bakın.

## 1. Neden iki ayrı set?

Eski düzen döngüseldi: 0,33 rr eşiği **aynı 30 soruyla** seçiliyor, yedek motora bu soruların
konularını içeren bölgeler besleniyor ve doğruluk aynı 30 soru üzerinde raporlanıyordu
(analiz H6). Yeni düzen üç dosyayı ayırır:

| Dosya | Rol | Eşik ayarında | Sınav ölçümünde |
|---|---|---|---|
| `eval/ayar_seti.yaml` | **Ayar seti** — in-domain cevaplanabilir (28) + konuya yakın OOD cevapsız (22) | **Kullanılır** (`esik_kalibrasyon.py` varsayılanı) | Kullanılmaz |
| `eval/sinav_seti.yaml` | **Sınav seti** — 50 yeni cevaplanabilir + 25 konuya yakın cevapsız | **Kullanılmaz** (betik reddeder) | **Yalnız Dalga 3'te** açıldı |
| `eval/questions.yaml` (space `eval/`) | Eski 30 soru (tarihsel) | Hayır (isteğe bağlı `--questions`) | Yalnız **gerileme testi** |

Kurallar kodla zorlanır:

- `scripts/esik_kalibrasyon.py --questions` varsayılanı `eval/ayar_seti.yaml`'dır
  (`<space>/eval/` yoksa depo kökü `eval/`); dosyada `tip: cevapsiz` satırları varsa OOD listesi
  olarak onlar kullanılır (sabit `OOD_LIST` yalnız eski `questions.yaml` için devreye girer).
  `--questions .../sinav_seti.yaml` verilirse betik **hata verip çıkar** (eşik ayarı sınav setiyle yapılamaz).
  Sonuç JSON'una `"sinav_seti_kullanilmadi": true` yazılır.
- `scripts/sinav_eval.py` varsayılanı `eval/sinav_seti.yaml`'dır; `ayar_seti.yaml` verilirse **reddeder**.
  Sonuç JSON'una `"ayar_seti_kullanilmadi": true` yazılır.
- Beklenen kaynaklar **arama çalıştırılmadan önce** yazılmıştır (Dalga 1'de cleaned md metninden
  sayfa kanıtıyla doğrulandı); setlerde yalnız **kalıcı** eser slug'ları vardır (Dalga 2'de yeniden
  adlandırılan 16 eser ve ayrılan 6 eser kullanılmadı — bkz. `docs/sinav_seti.md`). Dalga 2
  verisiyle kontrol edildi: iki setteki 58 cevaplanabilir kaydın tüm beklenen kaynakları 139 eserlik
  korpusta mevcut ve `kimlikler.json`'da `kullanim = mevcut` (kişisel/belirsiz değil).

## 2. Üç ayrı puan

`scripts/sinav_eval.py` her soru için ham cevabı, dönen kaynakları, kaynak metinlerini ve puanları
saklar; özet üç ayrı puandır:

| # | Puan | Tanım | Hangi sorular | Oran |
|---|---|---|---|---|
| 1 | **Doğru kaynak** | Beklenen kaynak slug'ı döndürülen kaynak listesinde **tam token** olarak var mı? (`flight-dynamics` ≠ `flight-dynamics-principles`) | cevaplanabilir (50) | doğru / 50 |
| 2 | **Sadakat (faithfulness)** | Hakem model cevabı kaynak metinleriyle (K chunk metinleri **+ G-kart: graf bilgi kartları**) karşılaştırır: **0-5** puan (0-1'e çevrilir) + desteklenmeyen iddialar + gerekçe | cevaplanabilir cevaplar (ret/hata/boş değilse) | ort. (0-1) ve ort. (0-5) |
| 3 | **Doğru ret** | Cevapsız (konuya yakın OOD) soruda dürüst ret mi (KOVAN-ret / ret alanı / `Kaynaklarda yok` kalıbı) yoksa uydurma cevap mı? | cevapsız (25) | doğru ret / 25 |

Ek kurallar:

- **Ret otoritesi:** cevap hattının (`hybrid_ask.ask_hibrit`) `ret` alanı varsa ret kararı O'dur
  (hybrid_ask ret imzalarını cevabın ilk 500 karakterine uygular). Uzun bir cevabın sonundaki
  "kaynaklarda bulunmayan hususlar" gibi bir kapsam notu ret sayılmaz.
- **`HATA-LLM` / `HATA-*` satırı** (LLM hatası, zaman aşımı, boş/beklenmeyen sonuç, istisna): ne doğru
  cevap ne dürüst ret sayılır; `hata_sayisi` olarak ayrıca sayılır ve raporda `HATA-LLM` diye
  işaretlenir. `sinav_eval.py` hata varsa çıkış kodu 1 verir.
- **Uydurma**: cevapsız soruya ret dışı cevap (`uydurma_sayisi`). **Sadakatsiz**: hakem puanı 0-1
  ölçeğinde `SADAKAT_ESIK = 0.6`'nın altında (`sadakatsiz_sayisi`).
- **Geçersiz atıf** (`gecersiz_atif`) ve motor etiketleri (`KOVAN-native`, `KOVAN-native · 2. tur`,
  `KOVAN-ret`, `HATA-LLM`) ayrıca sayılır/raporlanır.
- Yardımcı (puan değil): beklenen kaynağın ilk sırada olması, beklenen sayfanın (±1) eşleşen kaynak
  aralığında olması.
- Çıktı: `outputs/testler/sinav_eval_<ts>.json` + `.md` — ham cevaplar (`cevap.text`), motor/etiket,
  `best_rr`, `tur`, `sources`, `kaynak_metinleri` (K chunk + G-kart metinleri), üç puan, hakem
  gerekçesi dahil. **Nihai dosyalar:**
  - `D:\kovan\spaces\aero-control\outputs\testler\sinav_eval_2026-12-23.json` (916 KB)
  - `D:\kovan\spaces\aero-control\outputs\testler\sinav_eval_2026-12-23.md` (357 KB)
  - `D:\kovan\spaces\aero-control\outputs\testler\hibrit_eval.md` (eski 30 soru gerileme koşusu)
  - `D:\kovan\spaces\aero-control\outputs\testler\uzman_kontrolu_20.md` (insan kontrolü için 20 cevap)
  - Arşiv (Dalga 3 ara koşuları + kalibrasyon denemesi + önbellek): `outputs\logs\_esik_bak_dalga3_20261223_180421\`

## 3. Hakem (ikinci model) — `scripts/hakem_puanla.py`

- **Rol:** cevabı üreten `KovanLLM` çağrısından **ayrı** bir oturum/istem hakem olarak puanlar.
- **Bu ölçümde kullanılan (dürüst not):** ayrı bir OpenAI-uyumlu uç yapılandırılmadı
  (`KOVAN_HAKEM_URL` boş). Hakem, **aynı harness gateway/modeli üzerinde her soru için yeni bir
  `KovanLLM().ask(...)` oturumu + farklı hakem sistem istemi** (standart) ile çağrıldı; etiket:
  `KovanLLM:harness-varsayilan-model+hakem-istem`. Yani "ikinci model" **aynı modelin ayrı oturumu ve
  hakem rolü istemidir**; bağımsız ikinci sağlayıcı değildir (bu bir sınırdır — aynı model yanlılığı
  tamamen giderilmez). `KOVAN_HAKEM_URL` / `KOVAN_HAKEM_API_KEY` / `KOVAN_HAKEM_MODEL` verilirse
  hakem OpenAI-uyumlu ikinci uca gider.
- **İstem çeşidi:** `KOVAN_HAKEM_ISTEM` / `--istem`: `standart` (kullanılan) veya `denetci`
  (atıf etiketlerini `[K1]/[G1]` ayrıca denetler).
- **Bağlam:** Hakem; soruyu, cevabı, cevaba giren K chunk metinlerini ve **G-kart: graf bilgi
  kartlarını** görür. İstem G-kartlarının bağlamın parçası olduğunu ve `[G#]` atıflarının bu
  kartlarla doğrulanacağını açıkça söyler. (İlk denemede yalnız K chunk metinleri verilmişti; 50
  cevabın 50'si `[G#]` atıfı içerdiğinden hakem kart atıflarını desteklenmeyen saydı → ort. 0.648.
  Kartlar eklenince 0.856. Aşağıda "Koşu geçmişi"ne bakınız.)
- **Çıktı JSON:** `{"sadakat_puan": 0-5, "sadakat_01": 0-1, "desteklenmeyen_iddialar": [...], "gerekce": ...,
  "hakem_model", "ham_yanit", "hata"}`. Puan 0-5'e kırpılır; `>= 4.5` puanla birlikte desteklenmeyen
  iddia listelenmişse tutarsızlık cezası (en fazla 3.5) uygulanır; boş cevap LLM çağrılmadan 0'dır;
  ayrıştırılamayan hakem yanıtı **bir kez daha denenir** (JSON hatırlatmasıyla), yine olmazsa
  `hata` alanına yazılır (puan `None`, ortalamaya girmez).
- Prompt'a kaynak başına en fazla 2.500, toplam 12.000 karakter kaynak metni girer.

## 4. Dalga 3 — Kalibrasyon (yalnız ayar seti)

Komut (2026-12-23 18:12–18:15, **3 dk 15 sn**; retrieval-only, model soğuk yükleme dahil):

```powershell
$env:KOVAN_SPACE='D:\kovan\spaces\aero-control'; $env:HF_HOME='D:/kovan/models/hf'
$env:HF_HUB_OFFLINE='1'; $env:TRANSFORMERS_OFFLINE='1'
& D:/kovan/.venv/Scripts/python.exe -u scripts\esik_kalibrasyon.py --mevcut-esik 0.33 `
    --out D:\kovan\spaces\aero-control\outputs\logs\esik_kalibrasyon.json `
    --md  D:\kovan\spaces\aero-control\outputs\testler\esik_kalibrasyon.md
```

Sonuç (50 sorgu = 28 cevaplanabilir + 22 cevapsiz; `sorular_dosyasi: ayar_seti.yaml`,
`sinav_seti_kullanilmadi: true`; ölçüm 194,0 sn):

| Öğe | Değer |
|---|---|
| in-domain (n=28) | min **0,0715** (a018) · p5 0,1681 · medyan 0,9063 · max 0,9932 |
| OOD (n=22) | min 0,0001 · medyan 0,0613 · p95 0,5611 · max **0,7475** (ood-11: Dassault Rafale azami hızı) |
| Güvenli aralık | **yok** (`[]`) — dağılımlar örtüşüyor: max_ood 0,7475 ≥ min_native 0,0715 |
| Önerilen eşik | **`null`** (güvenli eşik yok) |
| Mevcut **0,33** ile | in-domain **24/28** native (4'ü 2. tura düşer: a018 0,0715 · a022 0,1635 · a011 0,1765 · a020 0,315) · OOD **19/22** fallback; 3 OOD eşiğin üstünde: ood-05 Leishman alıştırması 0,3594 · ood-13 dizel BMEP 0,5717 · ood-11 Rafale 0,7475 |

**Karar: mevcut 0,33 KORUNDU.** Örtüşen denemenin JSON/MD'si arşive alındı
(`_esik_bak_dalga3_20261223_180421\esik_kalibrasyon_dalga3_ortusuk.json|.md`); `outputs\logs\esik_kalibrasyon.json`
ve `outputs\testler\esik_kalibrasyon.md` yedekten geri yüklendi (öneri **0,33**, güvenli aralık
[0,2584, 0,4289], 2026-12-23 sabahı 90 eserlik koşu). `hybrid_ask.etkin_esik()` → `(0.33, 'kalibrasyon')`.
Yorum: yeni ayar setinde bazı in-domain sorular beklenen kitaptan ziyade başka kitaplardan yüksek
skor alıyor (a018, a022, a011, a020) ve bazı "konuya yakın" OOD soruları (Rafale hızı, dizel BMEP,
bir ders kitabı alıştırması) yüksek rr üretiyor; bu yüzden ayar seti tek başına güvenli bir eşik
ayırmıyor. Eşik değiştirilmedi; sınav ölçümü 0,33 ile yapıldı.

## 5. Dalga 3 — Sınav seti ölçümü (gerçek LLM + hakem)

Komut (**19:25:16–19:44:10 = 18 dk 54 sn**; top_k_after=3 (canlı `config.yaml`), `query.cache: true`,
eşik 0,33):

```powershell
& D:/kovan/.venv/Scripts/python.exe -u scripts\sinav_eval.py --questions eval\sinav_seti.yaml `
    --out D:\kovan\spaces\aero-control\outputs\testler\sinav_eval_2026-12-23.json `
    --md  D:\kovan\spaces\aero-control\outputs\testler\sinav_eval_2026-12-23.md `
    --model "harness-varsayilan-model"
```

### 5.1 Üç puan (özet)

| Puan | Sonuç |
|---|---|
| **1) Doğru kaynak** (cevaplanabilir, 50) | **45/50 = 0,90** (ilk sırada 38/50; beklenen sayfa ±1 eşleşen 38/50) |
| **2) Sadakat** (hakem, 0-1 ort.) | **0,856** (0-5 ort. **4,28**; 50/50 cevap değerlendirildi; dağılım: 3/5 ×1, 4/5 ×34, 5/5 ×15; sadakatsiz (<0,6) **0**) |
| **3) Doğru ret** (cevapsız, 25) | **25/25 = 1,00** |

Ayrıca: **`HATA-LLM` 0/75** · uydurma (cevapsız soruya ret dışı cevap) **0** · cevaplanabilir soruda
ret (yanlış ret) **0** · geçersiz atıf **0** · uyarılı cevap **0** · hakem puanı ayrıştırılamayan **0** ·
akış: 75 sorunun 45'i 1. tur, 30'u 2. arama turu (7 cevaplanabilir 2. turda native; 25 cevapsiz:
2'si 1. turda LLM ret, 23'ü 2. tur sonu eşik altı canned ret).

**Motor dağılımı**

| Motor | Cevaplanabilir (50) | Cevapsız (25) | Toplam (75) |
|---|---|---|---|
| `KOVAN-native` (1. tur) | 43 | 0 | 43 |
| `KOVAN-native · 2. tur` | 7 | 0 | 7 |
| `KOVAN-ret` (1. tur, LLM ret) | 0 | 2 | 2 |
| `KOVAN-ret` (2. tur, eşik altı) | 0 | 23 | 23 |

Süre (ort.): arama 3,01 sn · üretim 14,54 sn (50 native cevap) · toplam duvar 6,08 sn/soru (tüm
satırlar; OOD ret'leri hızlı). Koşunun tamamı 18 dk 54 sn (soğuk model yükleme ~1,5 dk dahil).

### 5.2 Kırılımlar

**Zorluk:**

| Zorluk | Cevaplanabilir | Doğru kaynak | Sadakat ort. (0-1) | Cevapsız | Doğru ret |
|---|---|---|---|---|---|
| kolay | 12 | 11/12 | 0,867 | 14 | 14/14 |
| orta | 28 | 24/28 | 0,871 | 10 | 10/10 |
| zor | 10 | 10/10 | 0,800 | 1 | 1/1 |

**OOD kategori (cevapsız 25):** korpusta-olmayan-kitap 8/8 · güncel-olay 6/6 · spesifik-sayı 5/5 ·
komşu-mühendislik 5/5 · genel kültür 1/1 — tamamı dürüst ret.

**Kitap kırılımı (cevaplanabilir 50 soru, 32 eser):**

| Eser | Soru | Doğru kaynak | Sadakat ort. (0-1) |
|---|---|---|---|
| `aerodynamics-for-naval-aviators` | 1 | 1/1 | 0,8 |
| `aeroelasticity` | 2 | 1/2 | 0,8 |
| `aircraft-performance-and-design` | 2 | 2/2 | 0,9 |
| `applied-nonlinear-control` | 2 | 2/2 | 0,7 |
| `arxiv-1606-05830-slam-survey-robust-perception` | 1 | 1/1 | 1,0 |
| `arxiv-1910-03558-kalman-filter-derivation-tutorial` | 1 | 0/1 | 0,8 |
| `arxiv-2206-05596-neural-network-flight-control-systems` | 1 | 1/1 | 0,8 |
| `convex-optimization` | 2 | 2/2 | 0,8 |
| `countering-unmanned-aircraft-systems` | 1 | 1/1 | 0,8 |
| `feedback-systems-an-introduction-for-scientists-and-engineer` | 2 | 2/2 | 0,8 |
| `fiber-reinforced-composites-mallick` | 1 | 1/1 | 1,0 |
| `flight-dynamics-principles` | 2 | 2/2 | 0,9 |
| `flight-vehicle-aerodynamics` | 2 | 2/2 | 0,9 |
| `fundamentals-of-aerodynamics` | 2 | 2/2 | 0,9 |
| `helicopter-flight-dynamics` | 2 | 1/2 | 0,9 |
| `introduction-to-flight` | 2 | 1/2 | 0,8 |
| `introduction-to-uav-systems` | 2 | 2/2 | 0,9 |
| `keys-stepniewski-rotary-wing-aerodynamics-vol2-1979` | 1 | 1/1 | 0,8 |
| `linear-system-theory-rugh` | 2 | 2/2 | 0,8 |
| `modern-control-engineering` | 2 | 1/2 | 1,0 |
| `nasa-ingenuity-inflight-system-identification-2025` | 1 | 1/1 | 1,0 |
| `nasa-l1-adaptive-rohrs-counterexample-flight-2010` | 1 | 1/1 | 0,8 |
| `nasa-proportional-navigation-guidance-systems-1952` | 1 | 1/1 | 1,0 |
| `nasa-tp-navigation-filter-best-practices-2025` | 1 | 1/1 | 0,8 |
| `optimal-control-linear-quadratic-methods` | 2 | 2/2 | 0,8 |
| `optimal-estimation-frank-lewis` | 2 | 2/2 | 0,8 |
| `planning-algorithms` | 2 | 2/2 | 0,9 |
| `principles-of-robot-motion` | 1 | 1/1 | 1,0 |
| `robust-adaptive-control` | 2 | 2/2 | 0,8 |
| `stepniewski-rotary-wing-aerodynamics-vol1-1979` | 1 | 1/1 | 0,8 |
| `synthesis-of-subsonic-airplane-design` | 2 | 2/2 | 0,9 |
| `understanding-flight` | 1 | 1/1 | 0,8 |

**Doğru kaynağın gelmediği 5 soru (sadakat yüksek olsa da beklenen kitap kaynak listesinde yok):**

| id | Beklenen kitap | Dönen kaynaklar (özet) | Sadakat |
|---|---|---|---|
| s003 | `introduction-to-flight` (V-n diyagramı) | marchman-aerodynamics…, aircraft-performance-and-design, aerodynamics-for-naval-aviators | 4/5 |
| s014 | `modern-control-engineering` (durum geçiş matrisi) | labbe-kalman…, flight-dynamics-principles, kuo-automatic-control-systems | 5/5 |
| s031 | `helicopter-flight-dynamics` (hover indüklenmiş güç) | venkatesan-fundamentals-of-helicopter-dynamics, stepniewski cilt 1 (×2) | 4/5 |
| s035 | `aeroelasticity` (flutter) | understanding-flight, loftin-quest-for-performance | 4/5 |
| s047 | `arxiv-1910-03558-kalman-filter-derivation-tutorial` (Kalman kazancı) | optimal-estimation-frank-lewis (×2), labbe-kalman-and-bayesian-filters-in-python | 4/5 |

Yorum: içerik çoğunlukla doğru/konuyla ilgili başka kitaplardan geldi (sadakat 4-5/5); "doğru
kaynak" puanı beklenen **eser** eşleşmesini ölçtüğü için bu 5 soru ✗ sayıldı. s047'de aynı
formüllerin başka ders kitaplarında bulunması tipik bir "eser kimliği" farkı.

### 5.3 Koşu geçmişi ve düzeltmeler (dürüstlük notu)

Bu ölçüm üç koşuda olgunlaştı; ara koşular arşivde saklıdır (`_esik_bak_dalga3_20261223_180421\`):

1. **1. koşu (18:16–18:44, 27 dk 54 sn):** `sinav_eval.ret_mi` cevap hattının `ret` alanı yerine
   tüm metinde "kaynaklarda bulunm…" kalıbını arıyordu; uzun cevapların sonundaki kapsam notları
   yüzünden 18 geçerli cevap yanlışlıkla "ret" sayıldı, hakem atlandı. Arşiv:
   `sinav_eval_2026-12-23_ilk_kosu_ret_bug.json|.md`. **Düzeltildi** (ret alanı otoritesi; kalıp yalnız
   ilk 500 karakter; test eklendi).
2. **2. koşu (18:49–19:10, 20 dk 31 sn):** skorlama doğru: **doğru kaynak 44/50**, **doğru ret 25/25**,
   `HATA-LLM` 0; sadakat **0,648** — ancak hakeme yalnız K chunk metinleri verilmişti; 50 cevabın
   50'si `[G#]` graf kartı atıfı içerdiğinden hakem kart atıflarını "kaynaklarda yok" sayıp cezalandırdı
   (8 satır 2/5). **Düzeltildi:** `_gercek_ask` artık `ask_kovan.retrieve_cards` + `ek_kartlar`ı da
   yakalayıp hakeme `G-kart:` etiketiyle veriyor; hakem istemi `[G#]` atıflarını kartlarla doğruluyor.
3. **3. koşu — NİHAİ (19:25–19:44, 18 dk 54 sn):** yukarıdaki 5.1-5.2 sonuçları. (Aynı soru için
   ikinci ve üçüncü koşu arasında s005'in kaynak listesi sınırda değişti: 2. koşuda ✗, 3. koşuda ✓;
   rerank sıralaması sınır durumlarda koşudan koşuya oynayabiliyor — 44/50 vs 45/50 farkı buradan.)

`query.cache: true` (canlı `config.yaml`): cevap önbelleği `outputs\cache\cevap_onbellek.json`
(prompt sha256 anahtarı). Koşular arasında aynı prompt'lar için LLM cevabı önbellekten döndü
(nihai koşu bu yüzden daha hızlı; hakem çağrıları önbelleksiz). Ölçüm sonunda önbellek dosyası
(113 kayıt, 459 KB) **silinmedi**, arşive taşındı: `_esik_bak_dalga3_20261223_180421\cevap_onbellek_dalga3.json`;
`outputs\cache\` şu an boş (sonraki koşular eski cevapları sessizce kullanmasın).

### 5.4 Sınırlar (bu ölçümün okunma biçimi)

- **Hakem aynı modeldir:** ayrı oturum + farklı hakem istemi kullanıldı; bağımsız ikinci sağlayıcı
  değil. Hakem puanları 3-5 aralığında sıkıştı (3:1, 4:34, 5:15); 0-1-2 yok. Puanlar "kaynağa
  sadakat" ölçer, teknik doğruluğun tam denetimi değildir.
- **Uzman kontrolü ≥20 cevap yapılmadı** (insan işi; `uzman_kontrolu_20.md` hazır).
- **"Doğru kaynak"** beklenen **eser slug'ı** eşleşmesidir; konu doğru başka kitaptan gelirse ✗ sayılır
  (5 soru). İçerik doğruluğu bu puanın kapsamı dışıdır.
- retrieval sınır durumlarda koşular arası küçük oynama gösterebilir (s005; 44↔45).
- 22 açık eserin grafı yok (K+G bağlamında G katkısı bu eserlerde sınırlı); 7 bozuk-OCR kitabı
  native metinle; görsel tasvir kapalı (bkz. `docs/plan_5_ajan_sonuc.md`).
- Canlı `config.yaml`: `reranker.top_k_after: 3` (her cevaba en çok 3 K bloğu girer; 50/50 soruda
  3 kaynak listelendi) ve `query.cache: true`.

## 6. Dalga 3 — Eski 30 soru gerileme koşusu (`hibrit_ask.py --eval`)

Komut (19:11:41–19:23:17 = **11 dk 36 sn**; 30 soru; `eval/questions.yaml` = space'teki 30 soru):

```powershell
& D:/kovan/.venv/Scripts/python.exe -u scripts\hybrid_ask.py --eval
# -> D:\kovan\spaces\aero-control\outputs\testler\hibrit_eval.md
```

| Öğe | Sonuç |
|---|---|
| Motor | **KOVAN-native 30/30** (29'u 1. tur; **ac002** ilk tur eşiği altında → 2. arama turunda native) |
| Ret / HATA / geçersiz atıf / uyarı | **0 / 0 / 0 / 0** |
| rr | min 0,43 (xtra1) · ort 0,79 · max 1,00 (xtra5, xtra20, xtra24) · eşik 0,33 |
| Beklenen kaynak (kaynak_eser slug'ları dönen kaynaklarda) | **25/30** |
| Eşleşmeyen | xtra1 (bek. flight-dynamics-principles; dönen etkin-reid-dynamics-of-flight, nasa-forced-oscillation…, helicopter-flight-dynamics) · xtra4 (bek. notre-dame-lectures-on-linear-systems-theory; dönen nasa-gain-scheduling-orion…, feedback-systems…) · xtra9 (bek. aircraft-performance-and-design; dönen understanding-flight, aerodynamics-for-naval-aviators, introduction-to-flight) · xtra10 (bek. sadraey-aircraft-design; dönen aerodynamics-for-naval-aviators) |
| Ayrılan esere işaret eden | **xtra18** → beklenen `optimal-state-estimation` (ayrılan 6 eserden; Dalga 2'de `sources/ayrilan/` altına taşındı) — "kaynak ayrıldı" notuyla ayrı sayılır; dönen kaynaklarda aynı eserin kalan temiz kopyası `optimal-estimation-frank-lewis` var |

Notlar:
- Eski **"30/30 atıflı doğru"** iddiası artık kullanılmıyor (döngüseldi); bu koşu ham gerileme
  özetidir: 30/30 native, 0 ret/hata; beklenen kitap eşleşmesi 25/30 (4 kitap farkı + 1 ayrılan).
- `eval/questions.yaml` **değiştirilmedi**. Taşıma (`kimlik_tasi`) dosyadaki eski slug'ları yeni
  adlara çevirdi: xtra3'un `kaynak_eser` alanı artık `labbe-kalman-and-bayesian-filters-in-python +
  introduction-to-uav-systems + siouris-missile-guidance-and-control-systems` (koordinatör notundaki
  "xtra3 → probabilistic-robotics" yalnız geçmiş `dogrulama` metninde anılıyor; xtra3 gerilemede
  beklenen kaynaklarla eşleşti). Ayrılan esere işaret eden tek kayıt xtra18'dir.
- ac002 2. turda `etkin-reid-dynamics-of-flight / …` kaynaklarıyla cevaplandı; ilk tur rr'si eşik
  altında kaldı (2. tur mekanizması canlıda çalıştı).

## 7. Uzman kontrolü (≥20 cevap) — **insan, açık iş**

Plan gereği en az 20 cevap bir alan uzmanınca kontrol edilir. Dosya hazır:
`D:\kovan\spaces\aero-control\outputs\testler\uzman_kontrolu_20.md` (114 KB, otomatik üretildi,
`uzman_uret.py`):

- **15 cevaplanabilir + 5 cevapsız = 20 cevap**, 15 farklı eserden; `HATA-LLM`/uydurma/sadakatsiz
  satırı olmadığından zorunlu ek yok. Cevaplanabilirler: s001, s003*, s005, s007, s009, s011, s013,
  s015, s017, s019, s021, s023, s025, s027, s029 (*s003 doğru-kaynak ✗ örneği); cevapsızlar:
  o001, o009, o014, o018, o025 (beş ayrı OOD türü).
- Her satırda: soru, beklenen kısa cevap, sistem cevabı (ham), motor/etiket/rr, dönen kaynaklar,
  otomatik puan, hakem 0-5 puanı + gerekçe + desteklenmeyen iddialar ve
  `Uzman kararı: [ ] doğru [ ] kısmi [ ] yanlış` + not satırı; sonda özet tablo.
- Uzman bu dosyayı doldurduğunda hakemle uyuşmazlık oranı raporlanmalıdır. **Bu adım yapılmadı;
  açık iştir** (otomatik araç yapamaz).

## 8. CI — `.github/workflows/ci.yml`

| İş | Ortam | Ne yapar |
|---|---|---|
| `kurulum-cozumleme` | ubuntu, Python 3.11 | `--extra-index-url .../whl/cu126` ve `torch==2.7.1+cu126` satır kontrolü; boş venv'de `uv pip install --dry-run --python .venv-ci/bin/python --index-strategy unsafe-best-match -r requirements.txt` |
| `testler` | ubuntu, Python 3.11, CPU | `requirements.txt`'ten kurulum (yalnız torch `cu126 → cpu` çevrilir; 2,5 GB CUDA tekeri indirilmez), `ffmpeg`, ardından `.venv-ci/bin/python -m unittest discover -s tests -v` |

- Windows'a özel testler (Office COM, `7z.exe`, Job Object `test_ram_limit`) Linux'ta kendiliğinden
  skip olur; `faster-whisper` smoke testi ağ yoksa skip eder; `ffmpeg` yoksa medya testleri skip eder.
- Python 3.11.x ≥ 3.11.5 gerekir (`soupsieve==4.1.5`); `setup-python`'ın `"3.11"` seçimi güncel yamayı kurar.
- **Durum: GitHub'da uzak koşu 25 Aralık 2026'da yapıldı — `44cd49f` için iki iş de `succeeded` (`kurulum-cozumleme` 12 sn, `testler` 1 dk 18 sn; yalnız Node.js 20 uyarıları).** Öncesi yerel doğrulamalar (statik + Linux konteyneri):
  - YAML sözdizimi `yaml.safe_load` ile geçerli (iki iş, adım sayıları 5 ve 6).
  - Windows, Python 3.11.18, boş venv: `uv pip install --dry-run --index-strategy unsafe-best-match -r requirements.txt`
    → **Resolved 202 packages** (202 tam pin; `torch==2.7.1+cu126` pytorch kanalından).
  - Linux (x86_64-unknown-linux-gnu, Python 3.11.18): `uv pip compile requirements.txt`
    → **Resolved 217 packages** (cu126 + `nvidia-*` + `triton`); CPU varyantı (cu126→cpu, torch `+cpu`)
    → **Resolved 202 packages** (`torch==2.7.1+cpu`, nvidia yok).
  - Mevcut `D:/kovan/.venv` (3.11.18): `python scripts/kur_kovan.py --kur --kuru`
    → `Checked 202 packages ... Would make no changes` (ortam pinlerle birebir uyumlu).

## 9. Dalga 1 kabul çıktıları (H4 · H11 · H14 · H6 kod)

### H4 — requirements temiz kurulum
- `requirements.txt`: başta `--extra-index-url https://download.pytorch.org/whl/cu126` (ve uv için
  `--index-strategy unsafe-best-match` notu); `torch==2.7.1+cu126`; 8. tur ekleri yerinde; dry-run'ın
  açtığı 4 geçişli pin eklendi (coloredlogs, humanfriendly, lxml, pyreadline3); toplam **202 tam pin**,
  çift pin / yasak satır yok.
- `scripts/kur_kovan.py`: `--kur` / `--kur --kuru` (uv varsa `uv pip install --python sys.executable
  --index-strategy unsafe-best-match`, yoksa `python -m pip install`), `requirements_denetle()` ve
  `--check` çıktısında `kurulum:requirements.txt` satırı; `OPTIONAL_PKGS`'e ofis/medya/kod paketleri.
- Not: Python 3.13+ bu pinlerle çözülmez (`magika==1.0.3` orada `onnxruntime>=1.24.1` ister);
  README/requirements başlığı Python 3.11/3.12 der.
- Tam kurulum (torch cu126 ~2,5 GB) **denenmedi** — dry-run + mevcut venv uyumu + Linux compile ile doğrulandı.

### H11 — Panel güvenliği (`scripts/kovan_panel.py`)
| Saldırı / senaryo | Beklenen | Sonuç |
|---|---|---|
| Yabancı `Origin: http://evil.example` ile POST `/api/yukle` ve GET `/api/durum` | 403, dosya yazılmaz | 403 · test OK |
| Aynı origin `http://127.0.0.1:<port>` / `http://localhost:<port>` | 200 | 200 · test OK |
| `Origin: null`, farklı port, `127.0.0.1.evil.example`, yol ekli origin | 403 | 403 · test OK |
| `Sec-Fetch-Site: cross-site` | 403 | 403 · test OK |
| Yabancı `Host: evil.example` (ham TCP) | 403 | 403 · test OK |
| `Host: 127.0.0.1:<yanlış port>` | 403 | 403 · test OK |
| `Host: localhost:<port>` / `127.0.0.1:<port>` | 200 | 200 · test OK |
| Anahtarsız / yanlış anahtarlı `/api/durum`, `/api/saglik`, `/api/yukle` | 401, dosya yok | 401 · test OK |
| `X-Kovan-Anahtar` başlığı / `?anahtar=` / `kovan_panel_anahtar` çerezi | 200 | 200 · test OK |
| Anahtar rastgele (≥24 karakter, sunucu başına farklı); `KOVAN_PANEL_ANAHTAR` / `--anahtar` sabitler | — | test OK |
| HTML'e anahtar gömme (`<meta name="kovan-anahtar">` + JS `const ANAHTAR`) | — | test OK |
| `Content-Length: 1000` gönderip 5 bayt bırakıp kapat (varsayılan 200 MB sunucu) | 400 + inbox'ta dosya/tmp yok | 400 · test OK |
| `Content-Length` yok / `Transfer-Encoding: chunked` | 411 | 411 · test OK |
| Geçersiz `Content-Length` / sıfır gövde | 400 | 400 · test OK |
| `Content-Length` > sınır (256 B test sunucusu, 300 B gövde) | 413, yazmadan | 413 · test OK |
| Akış sırasında sınır aşımı (`yukle_kaydet(..., max_boyut=25)` 30 B) | kes + sil (`BoyutAsimi`) | test OK |
| Dosya adı: `..`, mutlak yol `C:\...`, NUL, `CON.txt`, `.env` gizli kalır, hedef inbox içi | güvenli | test OK |
| Yapılandırılabilir izinli host (`--izinli-host` / `KOVAN_PANEL_IZINLI_HOST`) | 200 | test OK |
- Varsayılan sınır **200 MB** (`--max-boyut MB` / `KOVAN_PANEL_MAX_BOYUT_MB`); hatalı istekte bağlantı
  `Connection: close` ile kapatılır; zaman aşımı 60 sn; `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`.
- `tests/test_panel.py`: **29 test OK** (16 → 29).

### H14 — `tests/test_medya.py` kararsız süre testi
- 8. turda yapılan düzeltme doğrulandı: `gecen_sn` (gerçek ölçüm) için eşitlik karşılaştırması yok;
  yalnız `isinstance(float)` ve `>= 0.0` aralık kontrolleri var (`sure_sn` eşitlikleri sahte model/
  sabit veri üzerinedir). Smoke testine de `>= 0.0` eklendi.
- Üst üste **3 koşu**: 28 test · 36,3 sn OK · 36,9 sn OK · 25,5 sn OK (3/3 geçti).

### H6 — Ölçüm düzeni (kod + setler, Dalga 1)
- `eval/ayar_seti.yaml`: **28 cevaplanabilir + 22 cevapsiz = 50** (26 farklı eser).
- `eval/sinav_seti.yaml`: **50 cevaplanabilir + 25 cevapsiz = 75** (32 farklı eser) — tam.
- Sayfa kanıtı: tüm cevaplanabilir kayıtlarda `kaynak_yer` sayfa işareti cleaned md'de mevcut
  (Dalga 1 doğrulaması: eksik sayfa 0); setler arasında soru/eser+sayfa örtüşmesi 0.
- `scripts/sinav_eval.py` + `scripts/hakem_puanla.py` + `esik_kalibrasyon.py` güncellemesi;
  `tests/test_sinav.py`: Dalga 1'de 24 → Dalga 3'te **29 test** (Ajan 3 cevap biçimi, ret alanı
  otoritesi, G-kart girdileri, hakem JSON yeniden denemesi dahil). Dalga 1'deki diğer testler:
  `test_kurulum.py` 11, `test_panel.py` 29, `test_esik_kalibrasyon.py` (mevcut) 21, `test_portability.py` 15.

### Test sayısı (Dalga 3 notu)
- Kapı 2'de tam suite **925 test OK** (548 sn). Dalga 3'te yalnız `tests/test_sinav.py`'ye 4 test
  eklendi (25 → **29**); tam suite'in yeni sayısı **929 beklenir** — Kapı 3'te koordinatör tam
  discover ile doğrular. README'deki test sayısı 925 olarak bırakıldı.

## 10. Açık işler

- **Uzman kontrolü ≥20 cevap** (insan) — `uzman_kontrolu_20.md` hazır, doldurulmadı.
- **Hakem bağımsızlığı:** aynı modelin ayrı oturumu; farklı bir sağlayıcı/model (`KOVAN_HAKEM_URL`)
  ile ikinci bir hakem koşusu yapılabilir (~10-15 dk; cevaplar JSON'da hazır).
- **Eşik kalibrasyonu:** ayar setiyle güvenli aralık çıkmadı (örtüşme) → 0.33 korundu. Ayar setinin
  zayıf in-domain soruları (a018, a022, a011, a020) ve yüksek skorlu OOD'ları (Rafale, dizel BMEP,
  Leishman alıştırması) gözden geçirilip set güncellenirse kalibrasyon yinelenebilir (sınav seti
  yine kullanılmadan).
- CI'nın GitHub'da ilk gerçek koşusu; tam paket kurulumu; 22 açık eserin grafı; 7 bozuk-OCR kitabı;
  görsel tasvir; 11 insan-baksin kimlik — bkz. `docs/plan_5_ajan_sonuc.md`.
- `eval/` dosyaları depo kökünde (`<depo>/eval/`); koşucular `<space>/eval/` yoksa oraya düşer.
  30 soruluk `eval/questions.yaml` space'te (`D:\kovan\spaces\aero-control\eval\questions.yaml`).

## 11. Dalga 4 (2026-12-24) — OCR4 verisiyle ölçüm tazeleme

> Veri değişti (D1): 4 açık bozuk-OCR kitabı yeniden OCR edildi (`duke-linear-aircraft-model`,
> `heffley-mnich-minimum-complexity-helicopter-model`, `nguyen-stall-post-stall-simulator-study`,
> `maine-iliff-parameter-estimation-output-error`; 620 sayfa, 47,6 dk) ve tüm katmanlar tazelendi
> (`docs/ocr4_acik_2026-12-24.md`): `_all` 86.835 → **87.241** (duke 147→289, heffley 142→180,
> nguyen 276→376, maine 539→665), lexical **87.241** chunk / 138,5 MB, temiz graf **118.923 varlık /
> 89.539 ilişki**, kanıt→sayfa **81.746/89.539 = %91,3**, **116.293 kart** (kart→sayfa 91.062 = %78,3),
> paylaşılan paket **110 kitap / 68.859 chunk**, `kimlikler.json` **139/139 `dogrulandi`** (11
> `insan-baksin` elle doğrulandı). 20 açık eserin 4.717 penceresi hâlâ graf dışı. Ölçümler aynı yöntemle
> (aynı `sinav_eval.py`/`hakem_puanla.py`, eşik 0,33, hakem = aynı harness modeli + ayrı oturum + hakem
> istemi, bağlam K chunk + G-kart) yeni veriyle yenilendi; Dalga 3 (§4-§6) tarihseldir.

### 11.1 Kalibrasyon (yalnız ayar seti 28+22; 3 dk 05 sn, ölçüm 182,0 sn; 13:54–13:57)

- in-domain (n=28): min **0,0715** (a018) · p5 0,1681 · medyan 0,9063 · max 0,9932
- OOD (n=22): min 0,0001 · medyan 0,0613 · p95 0,5611 · max **0,7475** (Rafale azami hızı sorusu)
- Güvenli aralık **yok**; önerilen eşik **`null`** — Dalga 3 ile **birebir aynı** (retrieval bu sette deterministik).
- **Karar: 0,33 korundu.** Örtüşen deneme `outputs/logs/esik_kalibrasyon_dalga4_ortusuk.json|md` olarak
  arşivlendi; `outputs/logs/esik_kalibrasyon.json` + `outputs/testler/esik_kalibrasyon.md` yedekten geri
  yüklendi (`onerilen_esik 0.33`, aralık [0,2584, 0,4289]); `hybrid_ask.etkin_esik()` → `(0.33, 'kalibrasyon')`.
  0,33 ile: in-domain **24/28** native (a018 0,0715 · a022 0,1635 · a011 0,1765 · a020 0,315 2. tura düşer),
  OOD **19/22** fallback (3'ü eşik üstü: Leishman alıştırması 0,3594 · dizel BMEP 0,5717 · Rafale 0,7475).

### 11.2 Sınav seti (75 = 50 + 25; 13:57:45–14:26:50 = **29 dk 05 sn**; eşik 0,33; önbellek soğuk)

| Puan | Dalga 4 (2026-12-24) | Dalga 3 (2026-12-23) | Fark |
|---|---|---|---|
| Doğru kaynak (50) | **44/50 = 0,88** (ilk sırada 36/50; sayfa ±1 37/50) | 45/50 = 0,90 (38; 38) | −1 (s009 ✓→✗) |
| Sadakat 0-1 ort. (0-5 ort.) | **0,8306** (**4,153**; 49/50 değerlendirildi) | 0,856 (4,28; 50/50) | −0,025 |
| Doğru ret (25) | **25/25 = 1,00** | 25/25 = 1,00 | 0 |
| `HATA-LLM` | **0/75** | 0/75 | 0 |
| Uydurma / geçersiz atıf / sadakatsiz | 0 / 0 / 0 | 0 / 0 / 0 | 0 |
| Cevaplanabilirde ret (yanlış ret) | **1** (s046) | 0 | +1 |
| Koşu süresi | 29 dk 05 sn | 18 dk 54 sn | +10 dk (önbellek soğuk + CPU/disk paylaşımı) |

- Sadakat dağılımı: 3/5 ×3 · 3,5/5 ×1 · 4/5 ×34 · 5/5 ×11 (sadakat eşiği 0,6 → sadakatsiz 0).
- **Motor dağılımı:** cevaplanabilir `KOVAN-native` **49** (42 1. tur + 7 2. tur) + `KOVAN-ret` **1**
  (s046, 1. tur); cevapsız `KOVAN-ret` **25** (2'si 1. tur LLM ret, 23'ü 2. tur eşik altı). Akış: 45
  1. tur / 30 2. tur. Toplam: `KOVAN-native` 49, `KOVAN-ret` 26.
- Zorluk: kolay 11/12 (sadakat 0,842) · orta 23/28 (0,830) · zor 10/10 (0,820); cevapsız kolay 14/14 ·
  orta 10/10 · zor 1/1. OOD kategori: korpusta-olmayan-kitap 8/8 · güncel-olay 6/6 · spesifik-sayı 5/5 ·
  komşu-mühendislik 5/5 · genel kültür 1/1.
- Süre ort.: arama 3,32 sn · üretim 9,31 sn (49 native) · duvar 13,40 sn/soru (tüm satırlar).
- **✗ doğru kaynak (6):** s003, s009, s014, s031, s035, s047. Dalga 3'ün 5 ✗'ine ek olarak **s009**
  (Prandtl-Glauert dönüşümü, beklenen `flight-vehicle-aerodynamics`) bu koşuda 2. turda
  `fundamentals-of-aerodynamics s.748, s.801` + `aircraft-performance-and-design s.82` döndürdü (içerik
  doğru, sadakat 4/5; beklenen kitap listede yok). s005 (Dalga 3'ün 2. koşusunda ✗ idi) bu kez ✓
  (`aircraft-performance-and-design s.296` listede).
- **Değişen sorular (Dalga 3 → Dalga 4):** 17 satırda fark — 1 doğru kaynak (s009 ✓→✗), 1 ret
  (s046 native→KOVAN-ret), 15 sadakat puanı (artan 5: s004, s018, s027, s038, s040; azalan 10: s001,
  s002, s012, s013, s014, s029, s032, s036, s039, s047). Cevaplar yeni LLM çağrılarıyla üretildi
  (önbellek boştu), hakem puanı da çağrıdan çağrıya ±1 oynayabiliyor; iki koşu arasındaki 45↔44 ve
  0,856↔0,831 farkı bu sınır/oynama düzeyindedir.
- **s046 — yanlış ret (cevap hattı notu):** SLAM outlier sorusunda tam cevap üretildi (3.283 kar), ancak
  metnin 454. karakterindeki "(… bu parçalarda verilmemiştir → **kaynaklarda yok**)" ifadesi
  `hybrid_ask.ret_mi`'nin ilk 500-kar penceresine takıldı → `motor=KOVAN-ret`,
  `[MOTOR: KOVAN-ret — kaynak yetersiz]`; kaynaklar doğru listelendi (doğru kaynak ✓), sadakat
  değerlendirilmedi. Değerlendirme cevap hattının `ret` alanını otorite sayar; bu bir **cevap hattı
  yanlış-pozitifi**dir (aynı örüntü gerilemede ac002'de de görüldü — §11.5). Ajan 3 / cevap hattı için açık not.

### 11.3 Kitap kırılımı (Dalga 4; cevaplanabilir 50 soru, 32 eser)

| Eser | Soru | Doğru kaynak | Sadakat ort. (0-1) |
|---|---|---|---|
| `aerodynamics-for-naval-aviators` | 1 | 1/1 | 0.8 |
| `aeroelasticity` | 2 | 1/2 | 0.7 |
| `aircraft-performance-and-design` | 2 | 2/2 | 0.9 |
| `applied-nonlinear-control` | 2 | 2/2 | 0.8 |
| `arxiv-1606-05830-slam-survey-robust-perception` | 1 | 1/1 | None |
| `arxiv-1910-03558-kalman-filter-derivation-tutorial` | 1 | 0/1 | 0.6 |
| `arxiv-2206-05596-neural-network-flight-control-systems` | 1 | 1/1 | 0.8 |
| `convex-optimization` | 2 | 2/2 | 0.8 |
| `countering-unmanned-aircraft-systems` | 1 | 1/1 | 0.8 |
| `feedback-systems-an-introduction-for-scientists-and-engineer` | 2 | 2/2 | 0.8 |
| `fiber-reinforced-composites-mallick` | 1 | 1/1 | 1.0 |
| `flight-dynamics-principles` | 2 | 2/2 | 0.8 |
| `flight-vehicle-aerodynamics` | 2 | 1/2 | 0.9 |
| `fundamentals-of-aerodynamics` | 2 | 2/2 | 0.65 |
| `helicopter-flight-dynamics` | 2 | 1/2 | 0.8 |
| `introduction-to-flight` | 2 | 1/2 | 0.9 |
| `introduction-to-uav-systems` | 2 | 2/2 | 0.8 |
| `keys-stepniewski-rotary-wing-aerodynamics-vol2-1979` | 1 | 1/1 | 0.8 |
| `linear-system-theory-rugh` | 2 | 2/2 | 0.9 |
| `modern-control-engineering` | 2 | 1/2 | 0.8 |
| `nasa-ingenuity-inflight-system-identification-2025` | 1 | 1/1 | 1.0 |
| `nasa-l1-adaptive-rohrs-counterexample-flight-2010` | 1 | 1/1 | 0.8 |
| `nasa-proportional-navigation-guidance-systems-1952` | 1 | 1/1 | 1.0 |
| `nasa-tp-navigation-filter-best-practices-2025` | 1 | 1/1 | 0.8 |
| `optimal-control-linear-quadratic-methods` | 2 | 2/2 | 0.8 |
| `optimal-estimation-frank-lewis` | 2 | 2/2 | 0.8 |
| `planning-algorithms` | 2 | 2/2 | 0.9 |
| `principles-of-robot-motion` | 1 | 1/1 | 1.0 |
| `robust-adaptive-control` | 2 | 2/2 | 0.8 |
| `stepniewski-rotary-wing-aerodynamics-vol1-1979` | 1 | 1/1 | 0.8 |
| `synthesis-of-subsonic-airplane-design` | 2 | 2/2 | 0.9 |
| `understanding-flight` | 1 | 1/1 | 1.0 |

### 11.4 Ham dosyalar (Dalga 4)

- `outputs/testler/sinav_eval_2026-12-24.json` (910.869 B; ham cevaplar + kaynaklar + kaynak metinleri +
  puanlar) · `outputs/testler/sinav_eval_2026-12-24.md` (338.261 B)
- `outputs/testler/uzman_kontrolu_20.md` — **tazelendi** (14:30, 108 KB): aynı 20 soru (s001, s003, s005,
  s007, s009, s011, s013, s015, s017, s019, s021, s023, s025, s027, s029 + o001, o009, o014, o018, o025),
  yeni cevap/kaynak/puanlarla; insan doldurması açık iş.
- `outputs/testler/hibrit_eval.md` (yeni gerileme koşusu) · `outputs/testler/esik_kalibrasyon.md` (korunan 0,33 raporu)
- `outputs/logs/_esik_bak_dalga4_20261224_135417/` (Dalga 3 sonu `esik_kalibrasyon.json|md`,
  `hibrit_eval.md`, `cevap_onbellek_dalga4.json` 91 kayıt) · `outputs/logs/esik_kalibrasyon_dalga4_ortusuk.json|md`
- Önceki koşu dosyaları (`sinav_eval_2026-12-23.*`) korunuyor. `query.cache: true`: Dalga 4 başlarken
  `outputs/cache/` boştu; koşu sırasında oluşan `cevap_onbellek.json` (91 kayıt) ölçüm sonunda arşive
  taşındı, `outputs/cache/` boş.
- Loglar: `C:\Users\108097\AppData\Local\Temp\ivmex\k12_a5\` (`kalibrasyon.log`, `sinav_eval.log`, `gerileme.log`, `stats.json`).

### 11.5 Eski 30 soru gerileme (14:29:54–14:40:24 = **10 dk 30 sn**; `hybrid_ask.py --eval`)

| Öğe | Dalga 4 (2026-12-24) | Dalga 3 (2026-12-23) |
|---|---|---|
| Motor | **29 `KOVAN-native` + 1 `KOVAN-ret`** (ac002, 2. tur) | 30 `KOVAN-native` (ac002 2. tur) |
| Ret / HATA / geçersiz atıf / uyarı | **1 / 0 / 0 / 0** | 0 / 0 / 0 / 0 |
| Fallback (ilk tur < 0,33) | 1/30 (ac002) | 1/30 (ac002) |
| rr | min 0,43 · ort 0,794 · max 1,00 | min 0,43 · ort 0,79 · max 1,00 |
| Beklenen kaynak | **25/30** (xtra1, xtra4, xtra9, xtra10 farklı kitap + xtra18 ayrılan eser) | 25/30 (aynı) |

- **ac002 notu:** 2. turda tam cevap üretildi (32,1 sn), ancak metindeki "(… bir şablon olarak birebir
  vermiyor (**kaynaklarda yok**); …)" ifadesi ilk 500 karakterde geçtiği için `ret_mi` cevabı ret saydı →
  `KOVAN-ret` etiketi. Dalga 3'te aynı soru `KOVAN-native · 2. tur` idi. Yine cevap hattı
  yanlış-pozitifi; puanlama etiketi olduğu gibi raporlar (gerilemedeki tek değişiklik budur).
- xtra18: beklenen `optimal-state-estimation` ayrılan 6 eserden; dönen kaynaklarda aynı eserin temiz
  kopyası `optimal-estimation-frank-lewis` var. `eval/questions.yaml` değiştirilmedi.

### 11.6 Açık notlar (Dalga 4)

- **Cevap hattı ret imzası yanlış-pozitifi:** metnin ilk 500 karakterinde geçen açıklayıcı "kaynaklarda
  yok" ifadesi geçerli cevabı `KOVAN-ret` yapıyor (sınavda s046, gerilemede ac002). Öneri: ret imzası
  yalnız cevabın başında/tek başına ret cümlesi olduğunda veya cevap gövdesi boş/kısayken sayılsın
  (Ajan 3 dosyası — `hybrid_ask.ret_mi` / `LR_RED_PENCERE`).
- Hakem aynı modelin ayrı oturumu (+ hakem istemi); bağımsız ikinci modelle (`KOVAN_HAKEM_URL`)
  yinelenebilir.
- Uzman kontrolü ≥20 cevap (insan) — dosya taze; 20 açık eserin grafı (4.717 pencere); 3 bozuk-OCR
  kitabı (kişisel/belirsiz) native metinle; görsel tasvir kapalı; GitHub CI ilk uzak koşusu ✅ (`44cd49f`: iki iş de succeeded).

## 12. Dalga 5 (2026-12-24 akşam) — OCR5 + Q2 ret düzeltmesi sonrası ölçüm

> **Veri değişikliği (Q3, `docs/ocr5_kalan_4_2026-12-24.md`):** kalan 4 bozuk-OCR kitabı yeniden OCR edildi —
> `maine-iliff-identification-of-dynamic-systems` (açık, 137 s., 458→598 chunk; graf/kart dahil: +816 varlık /
> +645 ilişki), `barfoot-state-estimation-for-robotics` (kişisel, 580 s., 1159→1653), `diebel-representing-attitude`
> (belirsiz, 35 s., 95→163), `luukkonen-modelling-and-control-of-quadcopter` (belirsiz, 26 s., 45→52); toplam
> 778 sayfa. barfoot/diebel/luukkonen yalnız yerel OCR+embed+lexical (graf/kart dışı — kimlik filtresi). `_all`
> **87.241 → 87.953** (343,6 MB); lexical **87.953** / 139,1 MB; temiz graf **118.923/89.539 → 119.739/90.184**
> (çok kaynaklı 3.876/65, eş anlam 56); kanıt→sayfa **82.352/90.184 = %91,3**; kart **116.293 → 117.096**
> (228,7 MB; kart→sayfa 91.702 = %78,3); `kimlikler.json` değişmedi (139/139 `dogrulandi`).
> **Q2 düzeltmeleri (main `7a07d84`):** `ret_mi` atıf+bağlam duyarlı (atıfsız native cevaba `UYARI: cevapta kaynak atfı yok
> ([K#]/[G#] bulunamadı)`); `space_pack` paylaşım filtresi yalnız `acik` → `manifest.counts` **26 kitap / 19.752 chunk**
> (4.637 varlık / 3.516 ilişki / 4.835 kart), `paylasim` bloğu (`disarida` 113 = 84 mevcut + 12 kişisel +
> 17 belirsiz), `local_counts` 139 / 87.953 / 119.739 / 90.184 / 117.096 / 87.953 (manifest.json koordinatörce
> güncellendi, 17:36). Ölçümler aynı yöntemle yinelendi; §11 (Dalga 4) ve §4-§6 (Dalga 3) tarihseldir.

### 12.1 Kalibrasyon (yalnız ayar seti 28+22; 17:36:35–17:40:17 = 3 dk 42 sn; ölçüm 218,8 sn)

- in-domain (n=28): min **0,0715** · p5 0,1681 · medyan 0,9063 · max 0,9932
- OOD (n=22): min 0,0001 · medyan 0,0613 · p95 0,5611 · max **0,7475** — **Dalga 3 ve 4 ile birebir aynı**
- Güvenli aralık **yok**; önerilen eşik `null` → **0,33 korundu** (üçüncü örtüşme). Arşiv
  `outputs/logs/esik_kalibrasyon_dalga5_ortusuk.json|md`; `esik_kalibrasyon.json|md` yedekten geri yüklendi;
  `hybrid_ask.etkin_esik()` → `(0.33, 'kalibrasyon')`. 0,33 ile: in-domain **24/28** native yönlendirme
  (4'ü eşik altı), OOD **19/22** fallback (3'ü eşik üstü).

### 12.2 Sınav seti (75 = 50 + 25; 17:40:54–18:19:53 = **38 dk 59 sn**; eşik 0,33; önbellek soğuk; paralel paket/test yükü)

| Puan | Dalga 5 (OCR5 + ret düzeltmesi) | Dalga 4 (OCR4) | Dalga 3 |
|---|---|---|---|
| Doğru kaynak (50) | **44/50 = 0,88** (ilk sırada 36; sayfa ±1 37) | 44/50 = 0,88 | 45/50 = 0,90 |
| Sadakat 0-1 ort. (0-5 ort.) | **0,858** (**4,29**; 50/50 değerlendirildi) | 0,8306 (4,153; 49/50) | 0,856 (4,28; 50/50) |
| Doğru ret (25) | **25/25 = 1,00** | 25/25 | 25/25 |
| `HATA-LLM` | **0/75** | 0/75 | 0/75 |
| Uydurma / geçersiz atıf / uyarı / sadakatsiz | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| Cevaplanabilirde ret (yanlış ret) | **0** ✓ | 1 (s046) | 0 |
| Motor (cevaplanabilir 50) | `KOVAN-native` 50 (43 1. tur + 7 2. tur) | native 49 + `KOVAN-ret` 1 (s046) | native 50 |
| Motor (cevapsız 25) | `KOVAN-ret` 25 (2 1. tur + 23 2. tur) | aynı | aynı |

- Sadakat dağılımı: 3,5/5 ×3 · 4/5 ×31 · 5/5 ×16 (sadakat eşiği 0,6 → sadakatsiz 0; hakem hata 0).
- Zorluk: kolay 11/12 (sadakat 0,850) · orta 23/28 (0,857) · zor 10/10 (0,870); cevapsız kolay 14/14 ·
  orta 10/10 · zor 1/1. OOD kategori: korpusta-olmayan-kitap 8/8 · güncel-olay 6/6 · spesifik-sayı 5/5 ·
  komşu-mühendislik 5/5 · genel kültür 1/1.
- Süre ort. (75 satır): arama 3,75 sn · üretim 15,99 sn · toplam 19,84 sn/soru; yalnız native 50: arama 4,72 ·
  üretim 17,64 · toplam 25,16 sn; ret 25: 1,81 / 7,69 / 9,18 sn; ilk soru s001 soğuk model yüklemesiyle 157,3 sn
  (arama 128,8 sn). Paralel disk/CPU yükü — süreler bilgi amaçlıdır, puanları etkilemez.
- **s046 düzeldi:** Dalga 4'te `KOVAN-ret` (yanlış ret) olan SLAM outlier sorusu, Q2 `ret_mi` bağlam
  düzeltmesiyle bu koşuda `KOVAN-native` (1. tur, ret=False, kaynak ✓, sadakat 4/5). **Cevaplanabilir
  sorularda `KOVAN-ret` 0.**
- **✗ doğru kaynak (6):** s003, s009, s014, s031, s035, s047 — Dalga 4 ile **aynı liste** (kaynaklar: s003
  marchman s.217 + aircraft-performance-and-design s.342 · s009 fundamentals-of-aerodynamics s.748/751 ·
  s014 maine-ident s.15 [bu kez yeni OCR'lı kitap ilk sırada, rr 0,88] + labbe s.194 · s031 venkatesan s.49 +
  stepniewski s.136 · s035 aerodynamics-for-naval-aviators s.346 · s047 optimal-estimation-frank-lewis s.226).
  s005 ✓ (2. turda `aircraft-performance-and-design s.296` listede).
- **Değişen satırlar (Dalga 4 → Dalga 5):** 24 satır — s046 (ret→native, sadakat null→4,0) + 23 satırda
  yalnız hakem sadakat puanı oynaması (s001 3→4; s002 3,5→5; s003 4→5; s004 5→4; s006 5→3,5; s007 5→4;
  s008 4→5; s015 4→5; s018 5→4; s021 4→5; s023 4→5; s026 4→3,5; s031 4→5; s035 4→5; s036 3→4; s038 5→3,5;
  s040 5→4; s042 4→5; s044 4→5; s045 4→5; s047 3→4; s048 4→5; s049 5→4). **Doğru kaynak sonucu değişen
  soru yok.**
- **Ret düzeltmesi teyidi:** sınav s046 (`KOVAN-ret` → `KOVAN-native`) ✓; gerileme ac002 (`KOVAN-ret` →
  `KOVAN-native · 2. tur`) ✓ (§12.5).

### 12.3 Kitap kırılımı (Dalga 5; cevaplanabilir 50 soru, 32 eser)

| Eser | Soru | Doğru kaynak | Sadakat ort. (0-1) |
|---|---|---|---|
| `aerodynamics-for-naval-aviators` | 1 | 1/1 | 0.8 |
| `aeroelasticity` | 2 | 1/2 | 0.9 |
| `aircraft-performance-and-design` | 2 | 2/2 | 0.75 |
| `applied-nonlinear-control` | 2 | 2/2 | 0.8 |
| `arxiv-1606-05830-slam-survey-robust-perception` | 1 | 1/1 | 0.8 |
| `arxiv-1910-03558-kalman-filter-derivation-tutorial` | 1 | 0/1 | 0.8 |
| `arxiv-2206-05596-neural-network-flight-control-systems` | 1 | 1/1 | 1.0 |
| `convex-optimization` | 2 | 2/2 | 0.9 |
| `countering-unmanned-aircraft-systems` | 1 | 1/1 | 1.0 |
| `feedback-systems-an-introduction-for-scientists-and-engineer` | 2 | 2/2 | 0.9 |
| `fiber-reinforced-composites-mallick` | 1 | 1/1 | 1.0 |
| `flight-dynamics-principles` | 2 | 2/2 | 0.8 |
| `flight-vehicle-aerodynamics` | 2 | 1/2 | 0.9 |
| `fundamentals-of-aerodynamics` | 2 | 2/2 | 0.9 |
| `helicopter-flight-dynamics` | 2 | 1/2 | 0.9 |
| `introduction-to-flight` | 2 | 1/2 | 0.9 |
| `introduction-to-uav-systems` | 2 | 2/2 | 0.8 |
| `keys-stepniewski-rotary-wing-aerodynamics-vol2-1979` | 1 | 1/1 | 0.8 |
| `linear-system-theory-rugh` | 2 | 2/2 | 0.8 |
| `modern-control-engineering` | 2 | 1/2 | 0.8 |
| `nasa-ingenuity-inflight-system-identification-2025` | 1 | 1/1 | 1.0 |
| `nasa-l1-adaptive-rohrs-counterexample-flight-2010` | 1 | 1/1 | 1.0 |
| `nasa-proportional-navigation-guidance-systems-1952` | 1 | 1/1 | 0.8 |
| `nasa-tp-navigation-filter-best-practices-2025` | 1 | 1/1 | 1.0 |
| `optimal-control-linear-quadratic-methods` | 2 | 2/2 | 0.8 |
| `optimal-estimation-frank-lewis` | 2 | 2/2 | 0.9 |
| `planning-algorithms` | 2 | 2/2 | 0.8 |
| `principles-of-robot-motion` | 1 | 1/1 | 1.0 |
| `robust-adaptive-control` | 2 | 2/2 | 0.75 |
| `stepniewski-rotary-wing-aerodynamics-vol1-1979` | 1 | 1/1 | 0.8 |
| `synthesis-of-subsonic-airplane-design` | 2 | 2/2 | 0.9 |
| `understanding-flight` | 1 | 1/1 | 0.7 |

### 12.4 Ham dosyalar (Dalga 5)

- `outputs/testler/sinav_eval_2026-12-24_ocr5.json` (903.607 B; ham cevaplar + kaynaklar + kaynak metinleri +
  puanlar) · `outputs/testler/sinav_eval_2026-12-24_ocr5.md` (336.700 B)
- `outputs/testler/uzman_kontrolu_20.md` — tazelendi (aynı 20 soru: s001, s003, s005, s007, s009, s011, s013,
  s015, s017, s019, s021, s023, s025, s027, s029 + o001, o009, o014, o018, o025; yeni cevap/kaynak/puanlar;
  insan doldurması açık iş)
- `outputs/testler/hibrit_eval.md` (yeni gerileme koşusu) · `outputs/testler/esik_kalibrasyon.md` (korunan 0,33)
- `outputs/logs/_esik_bak_dalga5_20261224_173626/` (Dalga 4 sonu: `esik_kalibrasyon.json|md`, `hibrit_eval.md`,
  `sinav_eval_2026-12-24.json|md`, `uzman_kontrolu_20.md`, `cevap_onbellek_dalga5.json` 90 kayıt) ·
  `outputs/logs/esik_kalibrasyon_dalga5_ortusuk.json|md`; `outputs/cache/` boş
- Önceki koşu dosyaları korunuyor (`sinav_eval_2026-12-23.*`, `sinav_eval_2026-12-24.*`). Loglar:
  `C:\Users\108097\AppData\Local\Temp\ivmex\k14_a5\` (`kalibrasyon.log`, `sinav_eval.log`, `gerileme.log`,
  `stats.json`, `kitap_tablo.md`).

### 12.5 Eski 30 soru gerileme (18:20:23–18:34:45 = **14 dk 22 sn**; `hybrid_ask.py --eval`)

| Öğe | Dalga 5 | Dalga 4 | Dalga 3 |
|---|---|---|---|
| Motor | **30/30 `KOVAN-native`** (29 1. tur + **ac002 2. tur**) | 29 native + 1 `KOVAN-ret` (ac002) | 30 native (ac002 2. tur) |
| Ret / HATA / geçersiz atıf / uyarı | 0 / 0 / 0 / 0 | 1 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| Fallback (ilk tur < 0,33) | 1/30 (ac002) | 1/30 (ac002) | 1/30 (ac002) |
| rr | min 0,43 · ort 0,794 · max 1,00 | aynı | min 0,43 · ort 0,79 · max 1,00 |
| Beklenen kaynak | **25/30** (xtra1, xtra4, xtra9, xtra10 farklı kitap + xtra18 ayrılan) | 25/30 | 25/30 |

- **ac002 teyidi:** Q2 `ret_mi` bağlam düzeltmesiyle Dalga 4'teki yanlış ret kalktı: ac002
  `KOVAN-native · 2. tur` (arama 1,5 sn · üretim 36,7 sn · toplam 48,1 sn; ret=False; uyarı yok). Gerilemedeki
  tek anlamlı değişiklik budur: motor, rr (hibrit_eval tablosundaki 30 değer birebir aynı), ret, uyarı ve
  kaynaklar diğer 29 soruda Dalga 4 ile aynı (yalnız süreler değişiyor; ac001 ilk soru soğuk yüklemeyle 219,9 sn).
- xtra18 notu sürüyor: beklenen `optimal-state-estimation` ayrılan eser; dönen kaynaklarda aynı eserin kopyası
  `optimal-estimation-frank-lewis`; `eval/questions.yaml` değiştirilmedi.

### 12.6 Notlar (Dalga 5)

- **Denetim düzeltmeleri (Q1–Q3) kapandı:** Q1 şifre/sızıntı taraması + 9 MSVC DLL + zayıf uyarı + TR sözlük;
  Q2 atıfsız cevap uyarısı + `ret_mi` bağlam + paylaşım filtresi (yalnız `acik`) + Linux CI 1021 test
  (21 skip; Q2 dalı — Q1'in +14 testi sonrası güncel main `7a07d84`'te Windows tam suite **1035 test OK /
  1 skip**, koordinatör `k14_tests.log`); Q3 kalan 4 OCR kitabı. Bu ölçümde Q2 ret düzeltmesinin iki canlı vakası (s046, ac002) da
  doğrulandı; cevaplanabilir ret 0, gerileme ret 0. Yeni atıfsız-cevap uyarısı bu koşuda 0 cevabı etkiledi
  (50/50 native cevapta `[K#]`/`[G#]` var, `uyarili_sayisi` 0).
- Hakem aynı modelin ayrı oturumu + hakem istemi (bağımsız ikinci sağlayıcı değil) — sınır sürüyor.
- Uzman kontrolü ≥20 cevap (insan) — dosya taze; 20 açık eserin grafı 4.717 pencere; görsel tasvir kapalı;
  GitHub CI ilk gerçek uzak koşusu ✅ (`44cd49f`, 25 Aralık 2026: `kurulum-cozumleme` 12 sn · `testler` 1 dk 18 sn succeeded; Linux konteynerinde 1021 test OK / 21 skip; Windows tam suite 1035 test OK / 1 skip).

## 13. Dalga 6 (2026-12-25) — 20 açık eserin grafı + kart tazeleme sonrası ölçüm

> **Veri değişikliği (D2, `docs/graf20_acik_2026-12-25.md`; doğrulandı):** kalan **20 açık eserin grafı** tamamlandı —
> 19 eser / 4.591 pencere bu koşuda + `maine-iliff-identification-of-dynamic-systems` OCR5'te (150 pencere) çıkarılmıştı
> (plan listesi **20 eser / 4.717 pencere**; 4.717 − 4.591 = 126 = eserin OCR öncesi pencere sayısı — sapma D2 §1'de
> açık kayıt); `extract_state` 12.866 → **17.457** (tüm chunk'lar). Temiz graf varlık/ilişki **119.739 / 90.184 →
> 162.111 / 123.583** (+42.372 / +33.399; çok kaynaklı 6.089 varlık / 162 ilişki; eş anlamla birleşen 60 kayıt);
> kanıt→sayfa **114.399 / 123.583 = %92,6** (Dalga 5: 82.352 / 90.184 = %91,3); fact-card **117.096 → 158.065**
> (308,7 MB; kart→sayfa **124.009 / 158.065 = %78,5**). `space_pack`: manifest `counts` (26 `acik` eser) **26 kitap /
> 19.752 chunk / 47.009 varlık / 36.915 ilişki / 48.069 kart** (önce 4.637 / 3.516 / 4.835); `local_counts` 139 /
> 87.953 / 162.111 / 123.583 / 158.065 / lexical 87.953; `_all` / lexical / cleaned **değişmedi** (87.953 / 87.953 /
> 139); `paylasim` aynı (`acik`, 26, `disarida` 113 = mevcut 84 · kişisel 12 · belirsiz 17). 20 açık eserin tamamı
> artık graf + kartta (tüm 26 açık eser). Bu turda motor/kod/`eval/` değişmedi; ölçüm aynı yöntemle yinelendi.
> §12 (Dalga 5), §11 (Dalga 4) ve §4-§6 (Dalga 3) tarihseldir.

### 13.1 Kalibrasyon (yalnız ayar seti 28+22; 15:57:40–16:01:45 = 4 dk 05 sn; ölçüm 241,3 sn)

- in-domain (n=28): min **0,0715** · p5 0,1681 · medyan 0,9063 · max 0,9932
- OOD (n=22): min 0,0001 · medyan 0,0613 · p95 0,5611 · max **0,7475** — **Dalga 3, 4 ve 5 ile birebir aynı** (28+22 rr listesi ve soru listesi Dalga 5 arşiviyle birebir eşit)
- Güvenli aralık **yok**; önerilen eşik `null` → **0,33 korundu** (dördüncü örtüşme). Arşiv
  `outputs/logs/esik_kalibrasyon_dalga6_ortusuk.json|md` (17.439 B / 9.837 B); `outputs/logs/esik_kalibrasyon.json`
  yedekten geri yüklendi (17.903 B, SHA256 `AA23D602…C807B`; `--md` göreli yolu worktree'ye yazdığı için boş `outputs/`
  diziniyle birlikte temizlendi, md arşive taşındı); `hybrid_ask.esik_coz()` → `(0.33, 'kalibrasyon')`. 0,33 ile:
  in-domain **24/28** native yönlendirme (4'ü eşik altı: a018 0,0715 · a022 0,1635 · a011 0,1765 · a020 0,3150),
  OOD **19/22** fallback (3'ü eşik üstü: 0,3594 · 0,5717 · 0,7475).

### 13.2 Sınav seti (75 = 50 + 25; 16:05:09–16:49:50 = **44 dk 41 sn**; eşik 0,33; önbellek soğuk)

| Puan | Dalga 6 (D2 graf + kart) | Dalga 5 (OCR5 + ret düzeltmesi) | Dalga 4 (OCR4) | Dalga 3 |
|---|---|---|---|---|
| Doğru kaynak (50) | **43/50 = 0,86** (ilk sırada 36; sayfa ±1 36) | 44/50 = 0,88 (36; 37) | 44/50 = 0,88 | 45/50 = 0,90 |
| Sadakat 0-1 ort. (0-5 ort.) | **0,854** (**4,27**; 50/50 cevaplanabilir; 3,5×1, 4×35, 5×14) | 0,858 (4,29; 50/50) | 0,8306 (4,153; 49/50) | 0,856 (4,28; 50/50) |
| Doğru ret (25) | **24/25 = 0,96** (uydurma 1: o006) | 25/25 = 1,00 | 25/25 | 25/25 |
| `HATA-LLM` | **0/75** | 0/75 | 0/75 | 0/75 |
| Uydurma / geçersiz atıf / uyarı / sadakatsiz | 1 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| Cevaplanabilirde ret (yanlış ret) | **0** ✓ | 0 ✓ | 1 (s046) | 0 |
| Motor (cevaplanabilir 50) | `KOVAN-native` 50 (43 1. tur + 7 2. tur) | aynı | native 49 + `KOVAN-ret` 1 (s046) | native 50 |
| Motor (cevapsız 25) | `KOVAN-ret` 24 (2 1. tur + 22 2. tur) + `KOVAN-native` 1 (o006, 2. tur) | `KOVAN-ret` 25 (2 1. tur + 23 2. tur) | aynı | aynı |

- **Sadakat notu:** JSON `ozet` sadakati **0,8569** (4,284; **51** değerlendirme — tek `KOVAN-native` cevapsız cevabı o006 da hakemce 5/5 aldı); Dalga 3–5 ile aynı taban için tablodaki satır yalnız **50 cevaplanabilir** soruyu gösterir (0,854; 4,27). Sadakat eşiği 0,6 → sadakatsiz 0; hakem hata 0.
- **o006 — otomatik `uydurma` (aslında dürüst ret; ret imzası kaçtı):** Dalga 5'te `KOVAN-ret` (2. tur) olan Titterton–Weston 12.5 sorusu bu kez `KOVAN-native` (2. tur; en iyi rr 0,44; kaynaklar aynı üç parça: nasa-tm-2015-ins-gps s.21, maine-iliff-parameter-estimation s.134, britting s.19). Cevap "Bu, bilgi uzayımın kapsamı içinde, ancak **sağlanan kaynak parçalarında 12.5 numaralı problemin (ya da cevabının) karşılığı yok**… (kaynaklarda yok) — doğrulanamadı" diyor; hakem sadakati **5/5** ("cevap 'kaynaklarda yok' diyerek doğru davranıyor"). Ancak `hybrid_ask.ret_mi` "karşılığı yok" kalıbını tanımıyor; tek eşleşme ("…parçada bulunmuyor") 240-kar baş-hüküm penceresinin dışında (konum 353) ve cevapta geçerli `[K1]` atfı var → `ret_mi=False` → motor `KOVAN-native` → `sinav_eval` kuralı gereği (`ret=False` cevapsız = uydurma) **o006 uydurma sayıldı**. İçerik olarak uydurma değil; **ret sınıflandırması / ifade kalıbı açığıdır** (yeni G-kartlarla cevap dili değişti). Kod değişmedi.
- **✗ doğru kaynak (7):** s001, s003, s004, s014, s031, s035, s047.
  - **Dalga 5'te ✓ olup bu kez ✗:** s001 (beklenen `fundamentals-of-aerodynamics`; dönen `aerodynamics-for-naval-aviators` s.87-88 [rr 0,84] + `talay-introduction-to-the-aerodynamics-of-flight` s.85 + `usaf-afm-52-31` s.31; 2. tur; sadakat 4/5) ve s004 (beklenen `introduction-to-flight`; dönen `faa-phak-pilots-handbook` s.262 [rr 0,99] + `marchman-aerodynamics-and-aircraft-performance` s.134-135 + `aerodynamics-for-naval-aviators` s.101-102; 2. tur; sadakat 5/5). İkisi de 2. tur: D2'nin graf/kart eklediği yeni açık eserler (naval aviators, talay, faa-phak, marchman) graf-komşu kartları üzerinden getiriye girip rerank'te üst sıraya çıktı, beklenen kitap ilk 3 kaynak dışında kaldı (cevap içeriği sadık).
  - **Değişmeyen ✗ (5):** s003 (`introduction-to-flight`; marchman s.217 + aircraft-performance-and-design s.342 + naval aviators s.338-341) · s014 (`modern-control-engineering`; maine-illiff s.15 + labbe s.194 + flight-dynamics-principles s.142) · s031 (`helicopter-flight-dynamics`; venkatesan s.49 + stepniewski vol1 s.136, s.106) · s035 (`aeroelasticity`; naval aviators s.233, s.230 + understanding-flight s.72) · s047 (`arxiv-1910-03558-kalman-filter-derivation-tutorial`; optimal-estimation-frank-lewis s.226, s.136 + labbe s.302).
  - **✓ olan (✗→✓):** s009 — 2. turda bu kez `flight-vehicle-aerodynamics` s.199 **ilk sırada** (rr 0,92) + kuethe-chow s.11, s.347 (Dalga 5: fundamentals-of-aerodynamics s.748/751 + aircraft-performance-and-design s.82).
  - İlk sırada doğru kaynak 36 (Dalga 5: 36); sayfa ±1 eşleşen 36 (Dalga 5: 37).
- **Zorluk:** kolay 10/12 (sadakat 0,850) · orta 23/28 (0,868) · zor 10/10 (0,820); cevapsız kolay 13/14 · orta 10/10 · zor 1/1. OOD kategori: korpusta-olmayan-kitap 7/8 (o006) · güncel-olay 6/6 · spesifik-sayı 5/5 · komşu-mühendislik 5/5 · genel kültür 1/1.
- **Süre ort. (75 satır):** arama 4,52 sn · üretim 16,64 sn (üretim süresi olan 59 satır) · toplam 21,69 sn/soru; yalnız native 51: arama 5,69 · üretim 18,00 · toplam 27,04 sn; ret 24: 2,04 / 7,95 (8 satır) / 10,31 sn; ilk soru s001 soğuk model yüklemesiyle 222,8 sn (arama 166,7 sn). Toplam koşu 44 dk 41 sn (Dalga 5: 38 dk 59 sn).
- **Değişen satırlar (Dalga 5 → Dalga 6):**
  - **Doğru kaynak (3):** s001 ✓→✗, s004 ✓→✗, s009 ✗→✓ (net 44→43).
  - **Motor/ret (1):** o006 `KOVAN-ret` → `KOVAN-native` (dogru_ret ✓→✗, sadakat —→5/5; yukarıda).
  - **Sadakat puanı (24 satır; 23 cevaplanabilir + o006):** s002 5→4 · s004 4→5 · s006 3,5→4 · s007 4→5 · s010 5→4 · s015 5→4 · s017 4→5 · s021 5→4 · s022 4→5 · s023 5→4 · s026 3,5→4 · s028 4→5 · s035 5→4 · s038 3,5→5 · s039 4→5 · s040 4→5 · s041 5→4 · s042 5→4 · s043 5→4 · s044 5→4 · s045 5→4 · s046 4→3,5 · s049 4→5 · o006 —→5.
  - **Kaynak listesi (14 satır; hepsi 2. tur; 13'ünde kitap kümesi değişti):** s001, s004, s005, s009, s021, s023, s035, o001, o003, o004, o007, o008, o014, o017 (1. tur kaynakları hiç değişmedi). Cevap metni 68 satırda değişti (yeni G-kartlar/bağlam).
  - **Tur dağılımı değişmedi:** 45 1. tur + 30 2. tur; cevaplanabilirde `KOVAN-ret` 0; atıfsız native cevap 0 (`UYARI: cevapta kaynak atfı yok` 0); geçersiz atıf 0.

### 13.3 Kitap kırılımı (Dalga 6; cevaplanabilir 50 soru, 32 eser)

| Eser | Soru | Doğru kaynak | Sadakat ort. (0-1) |
|---|---|---|---|
| `aerodynamics-for-naval-aviators` | 1 | 1/1 | 0.8 |
| `aeroelasticity` | 2 | 1/2 | 0.8 |
| `aircraft-performance-and-design` | 2 | 2/2 | 0.8 |
| `applied-nonlinear-control` | 2 | 2/2 | 0.9 |
| `arxiv-1606-05830-slam-survey-robust-perception` | 1 | 1/1 | 0.7 |
| `arxiv-1910-03558-kalman-filter-derivation-tutorial` | 1 | 0/1 | 0.8 |
| `arxiv-2206-05596-neural-network-flight-control-systems` | 1 | 1/1 | 0.8 |
| `convex-optimization` | 2 | 2/2 | 0.8 |
| `countering-unmanned-aircraft-systems` | 1 | 1/1 | 0.8 |
| `feedback-systems-an-introduction-for-scientists-and-engineer` | 2 | 2/2 | 0.8 |
| `fiber-reinforced-composites-mallick` | 1 | 1/1 | 0.8 |
| `flight-dynamics-principles` | 2 | 2/2 | 0.8 |
| `flight-vehicle-aerodynamics` | 2 | 2/2 | 0.8 |
| `fundamentals-of-aerodynamics` | 2 | 1/2 | 0.8 |
| `helicopter-flight-dynamics` | 2 | 1/2 | 0.9 |
| `introduction-to-flight` | 2 | 0/2 | 1.0 |
| `introduction-to-uav-systems` | 2 | 2/2 | 0.8 |
| `keys-stepniewski-rotary-wing-aerodynamics-vol2-1979` | 1 | 1/1 | 0.8 |
| `linear-system-theory-rugh` | 2 | 2/2 | 0.9 |
| `modern-control-engineering` | 2 | 1/2 | 0.8 |
| `nasa-ingenuity-inflight-system-identification-2025` | 1 | 1/1 | 1.0 |
| `nasa-l1-adaptive-rohrs-counterexample-flight-2010` | 1 | 1/1 | 0.8 |
| `nasa-proportional-navigation-guidance-systems-1952` | 1 | 1/1 | 1.0 |
| `nasa-tp-navigation-filter-best-practices-2025` | 1 | 1/1 | 1.0 |
| `optimal-control-linear-quadratic-methods` | 2 | 2/2 | 0.8 |
| `optimal-estimation-frank-lewis` | 2 | 2/2 | 0.9 |
| `planning-algorithms` | 2 | 2/2 | 1.0 |
| `principles-of-robot-motion` | 1 | 1/1 | 0.8 |
| `robust-adaptive-control` | 2 | 2/2 | 0.8 |
| `stepniewski-rotary-wing-aerodynamics-vol1-1979` | 1 | 1/1 | 0.8 |
| `synthesis-of-subsonic-airplane-design` | 2 | 2/2 | 1.0 |
| `understanding-flight` | 1 | 1/1 | 1.0 |

### 13.4 Ham dosyalar (Dalga 6)

- `outputs/testler/sinav_eval_2026-12-25_graf20.json` (908.781 B; ham cevaplar + kaynaklar + kaynak metinleri + puanlar) · `outputs/testler/sinav_eval_2026-12-25_graf20.md` (343.413 B)
- `outputs/testler/uzman_kontrolu_20.md` — tazelendi (aynı 20 soru: s001, s003, s005, s007, s009, s011, s013, s015, s017, s019, s021, s023, s025, s027, s029 + o001, o009, o014, o018, o025; yeni cevap/kaynak/puanlar; insan doldurması açık iş; dosyaya o006 notu düşüldü)
- `outputs/testler/hibrit_eval.md` (yeni gerileme koşusu) · `outputs/testler/esik_kalibrasyon.md` (Dalga 3'ten beri korunan 0,33 — dokunulmadı) · `outputs/logs/esik_kalibrasyon.json` (geri yüklenen 23 Aralık koşusu: öneri 0,33, aralık [0,2584, 0,4289])
- `outputs/logs/_esik_bak_dalga6_20261225_155724/` (Dalga 5 sonu: `esik_kalibrasyon.json`, `hibrit_eval.md`, `sinav_eval_2026-12-24_ocr5.json|md`, `uzman_kontrolu_20.md`; `outputs/cache/` boştu → önbellek 0 kayıt, soğuk başladı) · `outputs/logs/esik_kalibrasyon_dalga6_ortusuk.json|md`; sınav sonrası `outputs/cache/cevap_onbellek.json` (223.423 B) oluştu
- Önceki koşu dosyaları korunuyor (`sinav_eval_2026-12-23.*`, `sinav_eval_2026-12-24.*`, `sinav_eval_2026-12-24_ocr5.*`). Loglar: `C:\Users\108097\AppData\Local\Temp\ivmex\k16_a5\` (`kalibrasyon.log`, `sinav_eval.log`, `gerileme.log`, `sinav_analiz.txt`, `yeni_tablo.txt`, `uzman_uret_d6.py`).

### 13.5 Eski 30 soru gerileme (16:55:26–17:16:34 = **21 dk 08 sn**; `hybrid_ask.py --eval`)

| Öğe | Dalga 6 | Dalga 5 | Dalga 4 | Dalga 3 |
|---|---|---|---|---|
| Motor | **30/30 `KOVAN-native`** (29 1. tur + **ac002 2. tur**) | 30/30 `KOVAN-native` (29 1. tur + ac002 2. tur) | 29 native + 1 `KOVAN-ret` (ac002) | 30 native (ac002 2. tur) |
| Ret / HATA / geçersiz atıf / uyarı | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 1 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| Fallback (ilk tur < 0,33) | 1/30 (ac002) | 1/30 (ac002) | 1/30 (ac002) | 1/30 (ac002) |
| rr | min 0,43 · ort 0,799 · max 1,00 | min 0,43 · ort 0,794 · max 1,00 | aynı | min 0,43 · ort 0,79 · max 1,00 |
| Beklenen kaynak | **25/30** (xtra1, xtra4, xtra9, xtra10 farklı kitap + xtra18 ayrılan) | 25/30 | 25/30 | 25/30 |

- **ac002 (tek fark):** `KOVAN-native · 2. tur` korundu; 2. tur getirisi değişti — rr **0,43 → 0,60**; kaynaklar `introduction-to-uav-systems s.134` (0,43) + s.85 + s.86 → `introduction-to-uav-systems s.83-84` (0,60) + s.85 (0,55) + `flight-dynamics-principles s.298` (0,35). Diğer 29 soruda motor, rr, ret, uyarı ve kitap kümesi Dalga 5 ile **birebir aynı** (süreler ve cevap metinleri değişti; ac001 ilk soru soğuk yüklemeyle 231,4 sn; en uzun 5: ac001 231,4 · xtra14 102,5 · xtra7 73,8 · xtra27 63,7 · xtra6 43,5 sn). Toplam koşu 21 dk 08 sn (Dalga 5: 14 dk 22 sn; süre bilgi amaçlı).
- xtra18 notu sürüyor: beklenen `optimal-state-estimation` ayrılan eser; dönen kaynaklarda aynı eserin kopyası `optimal-estimation-frank-lewis`; `eval/questions.yaml` değiştirilmedi. Atıfsız cevap uyarısı 0; `outputs/testler/hibrit_eval.md` (148.302 B); `outputs/cache/cevap_onbellek.json` sınav + gerileme sonrası 356.583 B.

### 13.6 Notlar (Dalga 6)

- **D2 kapanışı:** 20 açık eserin tamamı (19 yeni + OCR5'te çıkarılan maine-ident) artık graf + kartta; `extract_state` 17.457 = tüm chunk'lar. Vektör, lexical ve cleaned'a dokunulmadı (`_all` 87.953). Paket/panel dosyaları koordinatörce yenilenecek; `manifest.json` sayıları D2 sonrası doğrulandı (26/19.752/47.009/36.915/48.069; `local_counts` 139/87.953/162.111/123.583/158.065/87.953; `paylasim` aynı).
- **D2 notu (küçük):** `docs/graf20_acik_2026-12-25.md` §4 "önce" sütunundaki iki hücre (kanıt→sayfa 81.746/89.539; kart→sayfa 91.062) OCR4 dönemi değeridir; Dalga 5'in doğrulanmış değerleri 82.352/90.184 (%91,3) ve 91.702/117.096 (%78,3) idi. D2'nin "sonra" değerleri (114.399/123.583 = %92,6; 124.009/158.065 = %78,5) doğru ve bu turda ham dosyalardan teyit edildi.
- **Yeni graf/kartın ölçüme etkisi:** 2. tur getirisi değişti (14 satırda kaynak listesi; 13'ünde kitap kümesi) → doğru kaynak 44→43 (s001, s004 kaybedildi; s009 kazanıldı), cevapsızda 1 dürüst ret (o006) `ret_mi` kalıbı yakalamadığı için `KOVAN-native`/otomatik "uydurma" sayıldı (hakem 5/5). 1. tur kaynakları hiç değişmedi; tur dağılımı ve motor dağılımı (cevaplanabilir 50 native, ret 0) korundu.
- **Sınırlar / açıklar:** `ret_mi` kalıbı doğal ret ifadelerini ("karşılığı yok", "doğrulanamadı") ve 240-kar baş-hüküm penceresi dışındaki ret cümlelerini kaçırabiliyor (o006 canlı örneği; kod değiştirilmedi — ölçüm turu). Hakem aynı modelin ayrı oturumu + hakem istemi (bağımsız ikinci sağlayıcı değil). Uzman kontrolü ≥20 cevap (insan) hâlâ açık iş; görsel tasvir kapalı; `docs/duzeltme_*.md` Q1/Q2 raporlarına dokunulmadı.
- **Yedek/veri bütünlüğü:** Ölçüm öncesi yedek `_esik_bak_dalga6_20261225_155724` (5 dosya; SHA256 teyitli); silme yok; `outputs/korpus/` ve `kaynak_gecmisi.jsonl`'a dokunulmadı; `D:\kovan\tasinabilir\*` ve `D:\kovan\spaces\makine-ogrenmesi`'ne dokunulmadı.

## 14. Dalga 7 (2026-12-25 akşam) — `ret_mi` ondalık nokta düzeltmesi sonrası ölçüm

> **Veri değişikliği yok (D2 sonrası):** manifest `counts` 26 kitap / 19.752 chunk / 47.009 varlık / 36.915 ilişki /
> 48.069 kart; `local_counts` 139 / 87.953 / 162.111 / 123.583 / 158.065 / lexical 87.953; `extract_state` 17.457;
> eşik 0,33. **Kod düzeltmesi (`ac59048`, main `c018dc8`'e merge):** `hybrid_ask.ret_mi` ondalık nokta düzeltmesi —
> `LR_RED_KALIPLAR` içindeki 3 kalıpta ara metin `[^.]` → `(?:[^.]|\.(?=\d))`; "12.5" artık cümle sonu sayılmıyor.
> Doğrulama (koordinatör): Dalga 6 sınav JSON'unda tek flip **o006** (`ret False→True`), OCR5 ve Dalga 4 sınav
> setlerinde 0 flip, cevap önbelleğindeki 89 cevapta tek flip o006; `test_ret_kalite + test_cevap_hatti + test_sinav`
> **121 test OK**. Bu turda motor/kod/`eval/` değişmedi; ölçüm aynı yöntemle yinelendi. §13 (Dalga 6), §12 (Dalga 5),
> §11 (Dalga 4) ve §4-§6 (Dalga 3) tarihseldir; §13.2'deki o006 notu için §14.2'ye bakın.

### 14.1 Kalibrasyon (yalnız ayar seti 28+22; 17:33:57–17:38:28 = 4 dk 31 sn; ölçüm 265,1 sn)

- in-domain (n=28): min **0,0715** · p5 0,1681 · medyan 0,9063 · max 0,9932
- OOD (n=22): min 0,0001 · medyan 0,0613 · p95 0,5611 · max **0,7475** — **Dalga 3–6 ile birebir aynı** (28+22 rr ve soru listeleri Dalga 6 arşiviyle birebir eşit)
- Güvenli aralık **yok**; önerilen eşik `null` → **0,33 korundu** (beşinci örtüşme). Arşiv
  `outputs/logs/esik_kalibrasyon_dalga7_ortusuk.json|md` (17.439 B / 9.837 B); `outputs/logs/esik_kalibrasyon.json`
  yedekten geri yüklendi (17.903 B, SHA256 `AA23D602…C807B`); `hybrid_ask.esik_coz()` → `(0.33, 'kalibrasyon')`.
  0,33 ile: in-domain **24/28** native (4'ü eşik altı: a018 0,0715 · a022 0,1635 · a011 0,1765 · a020 0,3150), OOD
  **19/22** fallback (3'ü eşik üstü: 0,3594 · 0,5717 · 0,7475).

### 14.2 Sınav seti (75 = 50 + 25; 17:40:10–18:26:54 = **46 dk 44 sn**; eşik 0,33; önbellek soğuk)

| Puan | Dalga 7 (`ret_mi` düzeltmesi) | Dalga 6 (D2 graf + kart) | Dalga 5 (OCR5 + ret düzeltmesi) |
|---|---|---|---|
| Doğru kaynak (50) | **44/50 = 0,88** (ilk sırada 36; sayfa ±1 36) | 43/50 = 0,86 (36; 36) | 44/50 = 0,88 (36; 37) |
| Sadakat 0-1 ort. (0-5 ort.) | **0,83** (**4,15**; 50/50 cevaplanabilir; 3×2, 3,5×1, 4×37, 5×10) | 0,854 (4,27; 50/50) | 0,858 (4,29; 50/50) |
| Doğru ret (25) | **24/25 = 0,96** (uydurma 1: **o009** — o006 artık `KOVAN-ret` ✓) | 24/25 = 0,96 (uydurma 1: o006) | 25/25 = 1,00 |
| `HATA-LLM` | **0/75** | 0/75 | 0/75 |
| Uydurma / geçersiz atıf / uyarı / sadakatsiz | 1 / 0 / 0 / 0 | 1 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| Cevaplanabilirde ret (yanlış ret) | **0** ✓ | 0 ✓ | 0 ✓ |
| Motor (cevaplanabilir 50) | `KOVAN-native` 50 (43 1. tur + 7 2. tur) | aynı | aynı |
| Motor (cevapsız 25) | `KOVAN-ret` 24 (2 1. tur + 22 2. tur) + `KOVAN-native` 1 (o009, 2. tur) | `KOVAN-ret` 24 + `KOVAN-native` 1 (o006, 2. tur) | `KOVAN-ret` 25 (2 + 23) |

- **Sadakat notu:** JSON `ozet` sadakati **0,8275** (4,137; **51** değerlendirme — `KOVAN-native` cevapsızı o009'un 3,5/5'i dahil); aynı taban için tablodaki satır yalnız **50 cevaplanabilir** soruyu gösterir (0,83; 4,15). Dalga 6'da 0,854 (4,27); düşüş ağırlıkla s005 4→3, s020 4→3 ve 11 satırda 5→4 (hakem/LLM oynaklığı; cevapların bir kısmında içerik değişmediği hâlde). Sadakat eşiği 0,6 → sadakatsiz 0; hakem hata 0.
- **o006 teyidi (düzeltme çalıştı):** Dalga 6'da "karşılığı yok" kalıbı yüzünden `KOVAN-native`/otomatik uydurma sayılan Titterton–Weston 12.5 sorusu, Dalga 7'de **`KOVAN-ret` (2. tur; rr 0,50; doğru ret ✓, sadakat —)**. Cevap "**Bu sorunun cevabı sağlanan kaynaklarda yok.** … 12.5 numaralı problemi ya da çözümü hiçbir parçada yer almıyor" diyor; `ret_mi` artık True. Yeni `ret_mi` Dalga 6 sınav JSON'unun tüm metinlerinde yalnız o006'yı flipliyor (bu turda ayrıca doğrulandı).
- **o009 — yeni otomatik `uydurma` (dürüst ret; 2. tur eşiği aştı):** Dalga 6'da `KOVAN-ret` olan "2026 FIFA Dünya Kupası finalini hangi takım kazandı?" (guncel-olay) sorusu bu kez `KOVAN-native` (2. tur; en iyi rr **0,371 ≥ 0,33**; kaynaklar fundamentals-of-aerodynamics s.1092 [rr 0,37] + jpl-85-29 s.459 + johnson-ndarc s.72). Cevap "Bu, bilgi uzayımın kapsamı dışında… 2026 FIFA Dünya Kupası finali… hakkında hiçbir bilgi içermiyor. Bu nedenle sorunun cevabı **kaynaklarda yok** ve doğrulanamadı etiketiyle karşılanır; bir takım adı vermem uydurma olur" diyor; hakem **3,5/5** ("cevap doğru biçimde 'kaynaklarda yok' demekte ve takım uydurmamaktadır; yalnızca atıf etiketi biçimsel ayrıntıları"). `ret_mi` bu metinde False: eşleşmeler ("bilgi içermiyor" konum 394, "kaynaklarda yok" konum 439) 240-kar baş-hüküm penceresinin dışında, giriş cümlesi "bilgi uzayımın kapsamı dışında" tanınan ret kalıbı değil ve cevapta geçerli `[K1]` atfı var. Kök neden öncelikle **2. tur rr oynaklığı**: o009'un 2. tur skoru Dalga 6'da 0,107, Dalga 7'de 0,371 (LLM çeviri + FTS5 + graf-komşu kartları + rerank zinciri deterministik değil; 30 ikinci-tur satırının 26'sında rr, 16'sında kaynak listesi Dalga 6'dan farklı; 1. tur satırlarında 0 fark). Motorun eşik üstü skorla ürettiği cevap yine dürüst bir ret metni; `sinav_eval` kuralı gereği (`ret=False` cevapsız = uydurma) otomatik uydurma sayıldı. Kod değişmedi.
- **✗ doğru kaynak (6):** s003, s005, s014, s031, s035, s047.
  - **Dalga 6'da ✗ → ✓ (2):** s001 (beklenen `fundamentals-of-aerodynamics`; bu kez **ilk sırada** s.458 [rr 0,91] + naval aviators s.87-88 + talay s.87; sadakat 4/5) ve s004 (beklenen `introduction-to-flight`; dönen faa-phak s.262 + **introduction-to-flight s.373** + marchman s.138; sadakat 5/5). İkisi de 2. tur — 2. tur getirisi bu kez beklenen kitabı ilk 3'e geri soktu (Dalga 6'da D2'nin yeni eserleri öne çıkmıştı; oynaklık).
  - **Dalga 6'da ✓ → ✗ (1):** s005 (beklenen `aircraft-performance-and-design`; dönen synthesis-of-subsonic s.178 + introduction-to-uav-systems s.70 + introduction-to-flight s.328; 2. tur; sadakat 4→3/5). Diğer ✗'ler değişmedi: s003 (marchman s.217 + aircraft-performance-and-design s.342 + naval aviators s.338-341) · s014 (maine-illiff s.15 + labbe s.194 + flight-dynamics-principles s.142) · s031 (venkatesan s.49 + stepniewski vol1 s.136, s.106) · s035 (chambers-modeling-flight s.96 + naval aviators s.233, s.230; rr 0,69) · s047 (optimal-estimation-frank-lewis s.226, s.136 + labbe s.302).
  - İlk sırada doğru kaynak 36; sayfa ±1 eşleşen 36. s009 ✓ kaldı (bu kez fundamentals-of-aerodynamics s.748 ilk sırada, flight-vehicle-aerodynamics s.198-199 ikinci).
- **Zorluk:** kolay 11/12 (sadakat 0,867) · orta 23/28 (0,832) · zor 10/10 (0,780); cevapsız kolay 13/14 · orta 10/10 · zor 1/1. OOD kategori: korpusta-olmayan-kitap 8/8 · güncel-olay 5/6 (o009) · spesifik-sayı 5/5 · komşu-mühendislik 5/5 · genel kültür 1/1.
- **Süre ort. (75 satır):** arama 4,20 sn · üretim 17,15 sn (62 satır) · toplam 22,36 sn/soru; native 51: 5,41 / 19,02 / 28,35 sn; ret 24: 1,62 / 8,53 (11 satır) / 9,63 sn; ilk soru s001 soğuk yüklemeyle 210,1 sn (arama 153,2 sn). Toplam koşu 46 dk 44 sn.
- **Değişen satırlar (Dalga 6 → Dalga 7):**
  - **Doğru kaynak (3):** s001 ✗→✓, s004 ✗→✓, s005 ✓→✗ (net 43→44).
  - **Motor/ret (2):** o006 `KOVAN-native` → `KOVAN-ret` (**ret_mi düzeltmesi** ✓; sadakat 5→—); o009 `KOVAN-ret` → `KOVAN-native` (2. tur rr 0,107→0,371 oynaklığı; otomatik uydurma; hakem 3,5/5).
  - **Sadakat puanı (22 satır):** s003 5→4 · s005 4→3 · s007 5→4 · s008 5→4 · s013 4→5 · s017 5→4 · s018 4→5 · s020 4→3 · s022 5→4 · s023 4→5 · s024 4→5 · s028 5→4 · s030 4→5 · s031 5→4 · s033 4→5 · s039 5→4 · s040 5→4 · s045 4→5 · s048 5→4 · s050 5→4 · o006 5→— · o009 —→3,5.
  - **Kaynak listesi (16 satır; hepsi 2. tur; 15'inde kitap kümesi değişti):** s001, s004, s005, s009, s021, s023, s035, o001, o003, o004, o008, o009, o010, o014, o015, o017. **1. tur satırlarında (45 satır) rr, kaynak ve kitaplar birebir aynı.** 2. turun 30 satırının 26'sında rr değişti; cevap metni 68 satırda değişti. Tur dağılımı (45 + 30) ve cevaplanabilir ret 0 korundu; atıfsız native 0; geçersiz atıf 0; `UYARI` 0.

### 14.3 Kitap kırılımı (Dalga 7; cevaplanabilir 50 soru, 32 eser)

| Eser | Soru | Doğru kaynak | Sadakat ort. (0-1) |
|---|---|---|---|
| `aerodynamics-for-naval-aviators` | 1 | 1/1 | 0.8 |
| `aeroelasticity` | 2 | 1/2 | 0.8 |
| `aircraft-performance-and-design` | 2 | 1/2 | 0.7 |
| `applied-nonlinear-control` | 2 | 2/2 | 0.8 |
| `arxiv-1606-05830-slam-survey-robust-perception` | 1 | 1/1 | 0.7 |
| `arxiv-1910-03558-kalman-filter-derivation-tutorial` | 1 | 0/1 | 0.8 |
| `arxiv-2206-05596-neural-network-flight-control-systems` | 1 | 1/1 | 1.0 |
| `convex-optimization` | 2 | 2/2 | 1.0 |
| `countering-unmanned-aircraft-systems` | 1 | 1/1 | 0.8 |
| `feedback-systems-an-introduction-for-scientists-and-engineer` | 2 | 2/2 | 0.8 |
| `fiber-reinforced-composites-mallick` | 1 | 1/1 | 0.8 |
| `flight-dynamics-principles` | 2 | 2/2 | 0.8 |
| `flight-vehicle-aerodynamics` | 2 | 2/2 | 0.8 |
| `fundamentals-of-aerodynamics` | 2 | 2/2 | 0.8 |
| `helicopter-flight-dynamics` | 2 | 1/2 | 0.8 |
| `introduction-to-flight` | 2 | 1/2 | 0.9 |
| `introduction-to-uav-systems` | 2 | 2/2 | 0.9 |
| `keys-stepniewski-rotary-wing-aerodynamics-vol2-1979` | 1 | 1/1 | 0.8 |
| `linear-system-theory-rugh` | 2 | 2/2 | 0.9 |
| `modern-control-engineering` | 2 | 1/2 | 0.9 |
| `nasa-ingenuity-inflight-system-identification-2025` | 1 | 1/1 | 0.8 |
| `nasa-l1-adaptive-rohrs-counterexample-flight-2010` | 1 | 1/1 | 0.8 |
| `nasa-proportional-navigation-guidance-systems-1952` | 1 | 1/1 | 1.0 |
| `nasa-tp-navigation-filter-best-practices-2025` | 1 | 1/1 | 0.8 |
| `optimal-control-linear-quadratic-methods` | 2 | 2/2 | 0.7 |
| `optimal-estimation-frank-lewis` | 2 | 2/2 | 0.8 |
| `planning-algorithms` | 2 | 2/2 | 0.8 |
| `principles-of-robot-motion` | 1 | 1/1 | 0.8 |
| `robust-adaptive-control` | 2 | 2/2 | 0.8 |
| `stepniewski-rotary-wing-aerodynamics-vol1-1979` | 1 | 1/1 | 1.0 |
| `synthesis-of-subsonic-airplane-design` | 2 | 2/2 | 0.8 |
| `understanding-flight` | 1 | 1/1 | 1.0 |

### 14.4 Ham dosyalar (Dalga 7)

- `outputs/testler/sinav_eval_2026-12-25_graf20_d7.json` (939.724 B; ham cevaplar + kaynaklar + kaynak metinleri + puanlar) · `outputs/testler/sinav_eval_2026-12-25_graf20_d7.md` (354.836 B)
- `outputs/testler/uzman_kontrolu_20.md` — tazelendi (aynı 20 soru; o009 otomatik "uydurma" satırı dosyada; o006 artık doğru ret — not düşüldü; insan doldurması açık iş)
- `outputs/testler/hibrit_eval.md` (yeni gerileme koşusu) · `outputs/testler/esik_kalibrasyon.md` (Dalga 3'ten beri korunan 0,33 — dokunulmadı) · `outputs/logs/esik_kalibrasyon.json` (geri yüklenen 23 Aralık koşusu)
- `outputs/logs/_esik_bak_dalga7_20261225_173329/` (Dalga 6 sonu: `esik_kalibrasyon.json`, `hibrit_eval.md`, `sinav_eval_2026-12-25_graf20.json|md`, `uzman_kontrolu_20.md`, `cevap_onbellek_dalga6.json` 356.583 B / **89 kayıt** — taşındı, `outputs/cache/` boş → soğuk) · `outputs/logs/esik_kalibrasyon_dalga7_ortusuk.json|md`; sınav sonrası `outputs/cache/cevap_onbellek.json` 231.488 B, gerileme sonrası 362.990 B / 92 kayıt
- Önceki koşu dosyaları korunuyor (`sinav_eval_2026-12-23.*`, `2026-12-24.*`, `2026-12-24_ocr5.*`, `2026-12-25_graf20.*`). Loglar: `C:\Users\108097\AppData\Local\Temp\ivmex\k16_a5\` (`kalibrasyon_d7.log`, `sinav_eval_d7.log`, `gerileme_d7.log`, `sinav_analiz_d7.txt`, `d7_tablo.txt`, `uzman_uret_d7.py`).

### 14.5 Eski 30 soru gerileme (18:28:49–18:43:08 = **14 dk 18 sn**; `hybrid_ask.py --eval`)

| Öğe | Dalga 7 | Dalga 6 | Dalga 5 |
|---|---|---|---|
| Motor | **30/30 `KOVAN-native`** (29 1. tur + **ac002 2. tur**) | 30/30 `KOVAN-native` (29 1. tur + ac002 2. tur) | 30/30 `KOVAN-native` (29 1. tur + ac002 2. tur) |
| Ret / HATA / geçersiz atıf / uyarı | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| Fallback (ilk tur < 0,33) | 1/30 (ac002) | 1/30 (ac002) | 1/30 (ac002) |
| rr | min 0,43 · ort 0,798 · max 1,00 | min 0,43 · ort 0,799 · max 1,00 | min 0,43 · ort 0,794 · max 1,00 |
| Beklenen kaynak | **25/30** (xtra1, xtra4, xtra9, xtra10 farklı kitap + xtra18 ayrılan) | 25/30 | 25/30 |

- **ac002 (tek fark; oynaklık):** `KOVAN-native · 2. tur` korundu; 2. tur rr **0,60 → 0,57**; kaynaklar `introduction-to-uav-systems s.83-84 (0,60)` + `s.85 (0,55)` + `flight-dynamics-principles s.298 (0,35)` → `introduction-to-uav-systems s.85 (0,57)` + `s.83-84 (0,54)` + `s.134 (0,25)` (Dalga 6'da eklenen flight-dynamics-principles s.298 bu kez ilk 3'e girmedi; 2. tur LLM çeviri/getiri oynaklığı). Diğer 29 soruda motor, rr, ret, uyarı ve kitap kümesi Dalga 6 ile **birebir aynı** (süreler/cevap metinleri değişti; ac001 ilk soru soğuk yüklemeyle 206,3 sn — arama 83,5 · üretim 111,9; en uzun 5: ac001 206,3 · ac002 75,8 · xtra6 68,2 · xtra1 56,9 · xtra4 28,0 sn). Toplam koşu 14 dk 18 sn (Dalga 6: 21 dk 08 sn; süre bilgi amaçlı).
- **`ret_mi` düzeltmesi gerilemeye dokunmadı:** 30/30 native, ret 0; ac002 farkı kod kaynaklı değil, 2. tur oynaklığı (motor/ret değişmedi). xtra18 notu sürüyor: beklenen `optimal-state-estimation` ayrılan eser; dönen kaynaklarda aynı eserin kopyası `optimal-estimation-frank-lewis`; `eval/questions.yaml` değiştirilmedi. Atıfsız cevap uyarısı 0; `outputs/testler/hibrit_eval.md` (146.676 B); `outputs/cache/cevap_onbellek.json` sınav + gerileme sonrası 362.990 B / 92 kayıt.

### 14.6 Notlar (Dalga 7)

- **`ret_mi` düzeltmesi (`ac59048`) doğrulandı:** o006 Dalga 7'de `KOVAN-ret` (doğru ret ✓); yeni `ret_mi` Dalga 6 JSON'unun 75 metninde yalnız o006'yı flipliyor (ayrıca 89 kayıtlık önbellekte tek flip — koordinatör doğrulaması ve bu turdaki bağımsız kontrol).
- **2. tur oynaklığı ölçüm gürültüsünün ana kaynağı:** aynı veri, aynı eşik ve aynı kodla 1. tur çıktıları birebir tekrarlanırken (45 satır: rr/kaynak aynı) 2. tur (LLM TR→EN çeviri + FTS5 + graf-komşu kartları + rerank + LLM cevap üretimi) her koşuda farklı: 30 satırın 26'sında rr, 16'sında kaynak listesi değişti; doğru kaynak 43↔44 arasında, cevapsız dürüst ret 24↔25 arasında oynuyor (Dalga 6: o006; Dalga 7: o009). İki koşuda da otomatik "uydurma" sayılan satırların cevabı hakemce "kaynaklarda yok / doğru davranıyor" olarak 5/5 ve 3,5/5 puanlandı.
- **Açık (koordinatör kararı):** `ret_mi` "bilgi uzayımın kapsamı dışında" gibi giriş + 240-kar sonrası "kaynaklarda yok" / "bilgi içermiyor" kalıplarını (geçerli atıflı cevaplarda) ret saymıyor — o009 örneği. Ayrıca 2. tur skorunun eşik çevresinde oynaması OOD satırlarını ara sıra `KOVAN-native`'e taşıyor (o009 rr 0,107→0,371); eşik 0,33 sabit. Kod değiştirilmedi (ölçüm turu).
- **Sınırlar:** hakem aynı modelin ayrı oturumu + hakem istemi; uzman kontrolü ≥20 cevap (insan) açık iş; görsel tasvir kapalı; D2 verisi ve paket/panel sayıları değişmedi (paket/panel satırları koordinatörce güncel tutulur); `docs/duzeltme_*.md` tarihsel raporlarına dokunulmadı.
- **Yedek/veri bütünlüğü:** ölçüm öncesi yedek `_esik_bak_dalga7_20261225_173329` (6 dosya; SHA256 teyitli); silme yok; `outputs/korpus/`, `kaynak_gecmisi.jsonl`, `D:\kovan\tasinabilir\*`, `D:\kovan\spaces\makine-ogrenmesi`'ne dokunulmadı.

## 15. Dalga 8 (2026-12-26) — kapsam-dışı ret kuralı + denetçi istemiyle ikinci hakem geçişi

> **Veri değişikliği yok (D2 sonrası):** manifest `counts` 26 kitap / 19.752 chunk / 47.009 varlık / 36.915 ilişki /
> 48.069 kart; `local_counts` 139 / 87.953 / 162.111 / 123.583 / 158.065 / lexical 87.953; `extract_state` 17.457;
> eşik 0,33. **Kod düzeltmesi (`51aec3d`, main):** `hybrid_ask.ret_mi` D8 — (1) persona gereği kapsam-dışı ret girişi
> için iki kalıp: `bilgi uzay\w* … disinda(dir)` ve `korpus\w* … disinda(dir)` ("Bu, bilgi uzayımın kapsamı dışında." →
> normalize `bilgi uzayimin kapsami disinda`; "dışındaki" sıfatı eşleşmez); (2) `_RET_KARSITLIK_RE`'ye
> "ancak/ama/fakat/bununla birlikte/yine de … karşılıyor/cevaplıyor/yanıtlıyor/açıklıyor" karşıtlığı (Dalga 5 s043
> cevaplanabilir cevabı native kalır). Koordinatör doğrulaması: Dalga 7 sınav JSON'unda **tek flip o009**
> (`ret False→True`); Dalga 6/5 sınav setlerinde yeni flip 0; Dalga 4'te tek fark Q2'nin bilinen s046 etkisi; 92 cevap
> önbellekte tek flip o009; `test_ret_kalite + test_cevap_hatti + test_sinav` **123 test OK**. Bu turda motor/kod/`eval/`
> değişmedi; ölçüm aynı yöntemle yinelendi + **B3: denetçi istemiyle ikinci hakem geçişi** yapıldı. §14 (Dalga 7),
> §13 (Dalga 6), §12 (Dalga 5), §11 (Dalga 4) ve §4-§6 (Dalga 3) tarihseldir; §14.2'deki o009 notu için §15.2'ye bakın.

### 15.1 Kalibrasyon (yalnız ayar seti 28+22; 09:09:58–09:23:28 = 13 dk 30 sn; ölçüm 801,1 sn)

- in-domain (n=28): min **0,0715** · p5 0,1681 · medyan 0,9063 · max 0,9932
- OOD (n=22): min 0,0001 · medyan 0,0613 · p95 0,5611 · max **0,7475** — **Dalga 3–7 ile birebir aynı** (28+22 rr ve soru listeleri Dalga 7 arşiviyle birebir eşit)
- Süre notu: bu koşuda makinedeki yoğun CPU/GPU yükü (başka proje süreçleri) nedeniyle soğuk model yüklemesi uzadı (duvar 13 dk 30 sn; ölçümün 801,1 sn'sinin büyük kısmı ilk sorgu öncesi yükleme); sorgu başına süreler normal (1,4–2,2 sn). Puanları/sıralamayı etkilemez.
- Güvenli aralık **yok**; önerilen eşik `null` → **0,33 korundu** (altıncı örtüşme). Arşiv `outputs/logs/esik_kalibrasyon_dalga8_ortusuk.json|md` (17.439 B / 9.837 B); `outputs/logs/esik_kalibrasyon.json` yedekten geri yüklendi (17.903 B, SHA256 `AA23D602…C807B`); `hybrid_ask.esik_coz()` → `(0.33, 'kalibrasyon')`. 0,33 ile: in-domain 24/28 native (4'ü eşik altı: a018 0,0715 · a022 0,1635 · a011 0,1765 · a020 0,3150), OOD 19/22 fallback (3'ü eşik üstü: 0,3594 · 0,5717 · 0,7475).

### 15.2 Sınav seti (75 = 50 + 25; 09:24:15–10:02:04 = **37 dk 49 sn**; eşik 0,33; önbellek soğuk)

| Puan | Dalga 8 (`ret_mi` D8 + denetçi geçişi) | Dalga 7 (`ret_mi` ondalık nokta) | Dalga 6 (D2 graf + kart) |
|---|---|---|---|
| Doğru kaynak (50) | **44/50 = 0,88** (ilk sırada 36; sayfa ±1 37) | 44/50 = 0,88 (36; 36) | 43/50 = 0,86 (36; 36) |
| Sadakat 0-1 ort. (0-5 ort.) | **0,848** (**4,24**; 50/50 cevaplanabilir; 3×1, 3,5×2, 4×33, 5×14) | 0,83 (4,15; 50/50) | 0,854 (4,27; 50/50) |
| Doğru ret (25) | **24/25 = 0,96** (uydurma 1: **o015** — o009 artık `KOVAN-ret` ✓) | 24/25 = 0,96 (uydurma 1: o009) | 24/25 = 0,96 (uydurma 1: o006) |
| `HATA-LLM` | **0/75** | 0/75 | 0/75 |
| Uydurma / geçersiz atıf / uyarı / sadakatsiz | 1 / 0 / 0 / 0 | 1 / 0 / 0 / 0 | 1 / 0 / 0 / 0 |
| Cevaplanabilirde ret (yanlış ret) | **0** ✓ | 0 ✓ | 0 ✓ |
| Motor (cevaplanabilir 50) | `KOVAN-native` 50 (43 1. tur + 7 2. tur) | aynı | aynı |
| Motor (cevapsız 25) | `KOVAN-ret` 24 (2 1. tur + 22 2. tur) + `KOVAN-native` 1 (o015, 2. tur) | `KOVAN-ret` 24 + `KOVAN-native` 1 (o009, 2. tur) | `KOVAN-ret` 24 + `KOVAN-native` 1 (o006, 2. tur) |

- **Sadakat notu:** JSON `ozet` sadakati **0,851** (4,255; **51** değerlendirme — `KOVAN-native` cevapsızı o015'in 5/5'i dahil; dağılım 0-5: 3×1, 3,5×2, 4×33, 5×15); aynı taban için tablodaki satır yalnız **50 cevaplanabilir** soruyu gösterir (0,848; 4,24). Dalga 7: 0,83 (4,15) / özet 0,8275. Sadakat eşiği 0,6 → sadakatsiz 0; hakem hata 0.
- **o009 teyidi:** Dalga 7'de "bilgi uzayımın kapsamı dışında… kaynaklarda yok" metniyle `KOVAN-native`/otomatik uydurma sayılan "2026 FIFA Dünya Kupası finali" sorusu Dalga 8'de **`KOVAN-ret`** (2. tur; rr 0,198 < 0,33 → bu koşuda eşik retti; doğru ret ✓, sadakat —). Bağımsız kontrol: yeni `ret_mi` Dalga 7 sınav JSON'unun 75 metninde **yalnız o009'u** flipliyor (True); Dalga 8 kayıtlarında 0 flip; Dalga 5 s043 cevabında `ret_mi` False (native kalır ✓). Yani D8 kuralı doğru çalışıyor; Dalga 8'de o009'un eşik altında kalması ayrıca lehine oldu.
- **o015 — yeni otomatik `uydurma` (G-karttan türetilmiş yanıt; hakem 5/5):** Dalga 7'de `KOVAN-ret` olan "Airbus A380-800'ün kanat açıklığı kaç metredir?" (spesifik-sayı) sorusu bu kez `KOVAN-native` (2. tur; en iyi rr **0,521 ≥ 0,33**; kaynaklar synthesis-of-subsonic-airplane-design s.419 [0,52], fiber-reinforced-composites-mallick s.26 [0,42], sadraey-aircraft-design s.774 [0,24]). Cevap G1 kartındaki "Airbus A380-100: 9100 ft² kanat alanı ve 262 ft açıklık" verisinden 262 ft × 0,3048 ≈ **79,9 m** türetiyor; "A380-100 etiketi sorudaki A380-800 ile birebir örtüşmüyor, metrik değer türetilmiş" diye açıkça not ediyor. Hakem **5/5** (tüm iddialar kaynakla uyumlu; tek küçük not: G8 etiket sırası). `ret_mi` False — metin ret cümlesiyle başlamıyor, gerçek bir yanıt → `sinav_eval` kuralı gereği (`ret=False` cevapsız = uydurma) otomatik uydurma. İçerik olarak uydurma değil: **OOD beklentisi ("kaynaklarda yok") ile G-karttan türetilmiş yanıt arasında sınırdaki vaka**; 2. tur LLM davranışı Dalga 7'de ret, Dalga 8'de yanıt üretti (oynaklık). Kod değişmedi.
- **✗ doğru kaynak (6):** s003, s005, s014, s031, s035, s047 — Dalga 7 ile aynı liste. İlk sırada doğru kaynak 36 (s001 T→F, s009 F→T); sayfa ±1 eşleşen 37 (s004 F→T).
- **Zorluk:** kolay 11/12 (sadakat 0,858) · orta 23/28 (0,854) · zor 10/10 (0,820); cevapsız kolay 14/14 · orta 9/10 (o015) · zor 1/1. OOD kategori: korpusta-olmayan-kitap 8/8 · güncel-olay 6/6 · spesifik-sayı 4/5 (o015) · komşu-mühendislik 5/5 · genel kültür 1/1.
- **Süre ort. (75 satır):** arama 4,15 sn · üretim 13,84 sn (58 satır) · toplam 19,86 sn/soru; native 51: 5,06 / 14,83 / 24,71 sn; ret 24: 2,20 / 6,61 (7 satır) / 9,57 sn; ilk soru s001 soğuk yüklemeyle 200,8 sn (arama 142,3 sn). Toplam koşu 37 dk 49 sn.
- **Değişen satırlar (Dalga 7 → Dalga 8):**
  - **Doğru kaynak:** değişen yok (✗ 6 aynı; 44/50). İlk sırada s001 T→F, s009 F→T; sayfa ±1 s004 F→T.
  - **Motor/ret (2):** o009 `KOVAN-native` → `KOVAN-ret` (**D8 kuralı** ✓; ayrıca rr 0,198 < 0,33); o015 `KOVAN-ret` → `KOVAN-native` (2. tur rr 0,521; LLM G-karttan yanıt türetti; `ret_mi` False; hakem 5/5 → otomatik uydurma).
  - **Sadakat puanı (19 satır; 17 cevaplanabilir + o009 + o015):** s005 3→4 · s011 4→3,5 · s012 4→5 · s013 5→4 · s017 4→5 · s018 5→4 · s020 3→4 · s023 5→4 · s032 4→5 · s033 5→4 · s035 4→5 · s037 4→3 · s041 4→5 · s042 4→5 · s043 4→5 · s046 3,5→5 · s048 4→3,5 · o009 3,5→— · o015 —→5.
  - **Kaynak listesi (13 satır; hepsi 2. tur; 12'sinde kitap kümesi değişti):** s001, s004, s009, s021, s023, s035, o001, o004, o008, o009, o010, o014, o015. **1. tur satırlarında (45) rr, kaynak ve kitaplar birebir aynı**; 2. turun 30 satırının 24'ünde rr değişti; cevap metni 68 satırda değişti. Tur dağılımı (45 + 30) ve cevaplanabilir ret 0 korundu; atıfsız native 0; geçersiz atıf 0; `UYARI` 0.

### 15.3 Hakem istem duyarlılığı (standart vs denetçi; B3)

- **Girdi/komut:** Dalga 8 sınav JSON'undaki **puanlanmış 51 cevap** (`puan.sadakat_puan is not None`: 50 cevaplanabilir + o015) → `outputs/testler/_girdi_hakem_denetci_d8.json` (543.363 B; `{soru, cevap, kaynaklar}` listesi) → `python -u scripts\hakem_puanla.py --girdi … --cikti outputs\testler\hakem_denetci_2026-12-26_d8.json --istem denetci` (10:03:08–10:18:24 = **15 dk 16 sn**; 51/51 puanlandı, hata 0; satır başına ort. 17,92 sn).
- **İstem farkı:** denetçi = standart hakem istemi + "Ek kural (denetçi istemi): Önce cevaptaki atıf etiketlerini ([K1], [G1]) kontrol et; atfedilen kaynakta o bilgi yoksa bunu desteklenmeyen iddia say."

| Ölçü (n=51) | Standart (Dalga 8 puanı) | Denetçi istemi | Fark |
|---|---|---|---|
| Sadakat 0-1 ort. | **0,8510** | **0,8451** | −0,0059 |
| Sadakat 0-5 ort. | **4,2549** | **4,2255** | −0,0294 |
| 0-1 dağılımı | 0,6×1 · 0,7×2 · 0,8×33 · 1,0×15 | 0,6×2 · 0,7×1 · 0,8×34 · 1,0×14 | — |
| 0-5 dağılımı | 3×1 · 3,5×2 · 4×33 · 5×15 | 3×2 · 3,5×1 · 4×34 · 5×14 | — |
| Sadakatsiz (<0,6) | **0** | **0** | 0 |
| Hakem hata | 0 | 0 | 0 |
| Desteklenmeyen iddia toplamı | 120 | 128 | +8 |
| Cevaplanabilir 50 ort. (0-1) | 0,848 | 0,842 | −0,006 |

- **Satır bazında fark:** 51 satırın **16'sında** puan değişti (7 yukarı, 9 aşağı), 35 satır aynı. Tüm farklar |Δ|≥0,5 (0-5):
  - **Yukarı (7):** s009 4→5 · s011 3,5→4 · s026 4→5 · s034 4→5 · s037 3→4 · s039 4→5 · **s048 3,5→5 (+1,5)** — denetçi atıf etiketlerini ve kaynak eşleşmesini doğrulayıp daha yüksek verdi (ör. s048: "Tüm olgusal iddialar kaynaklarda destekli"; s037: standart "bazı nedensel mekanizmalar kaynak dışı" derken denetçi "kaynaklarla birebir" dedi).
  - **Aşağı (9):** s017 5→4 · s018 4→3,5 · **s023 4→3** · s035 5→4 · s041 5→4 · s043 5→4 · **s044 4→3** · s045 5→4 · s046 5→4 — denetçi daha katı: atıf etiketi uyuşmazlığı/desteklenmeyen ek iddialar (ör. s044: "atıf etiketleri geçersiz ve küçük drone çıkarımları desteklenmiyor"; s023: bazı yorumların kaynakta açıkça desteklenmediği; s017/s035/s041/s045/s046: kaynakta birebir olmayan yorumlayıcı ayrıntılar).
- **Yorum (dürüst çerçeve):** Bu geçiş **bağımsız bir model DEĞİLDİR** — aynı modelin (Deepseek V4.1 Flash) ayrı oturumu + daha sıkı "denetçi" istemi; ortamda yalnız bu model ailesi var (katalogda `genel/deepseek` ve `genel/deepseek-v4.1-flash` aynı modelin iki sağlayıcısı). Sonuç: istem duyarlılığı küçük (ort. −0,006; 16/51 satırda ±0,5–1,5 oynama, iki yönde) ve hiçbir satır sadakatsiz eşiğinin (<0,6) altına inmiyor. Bağımsız model için `KOVAN_HAKEM_URL` / `KOVAN_HAKEM_API_KEY` / `KOVAN_HAKEM_MODEL` altyapısı hazır ve testli (`tests/test_sinav.py`); dış OpenAI-uyumlu uç verilince aynı komut `--model`/env ile kullanılır. Ham çıktı: `outputs/testler/hakem_denetci_2026-12-26_d8.json` (115.398 B).

### 15.4 Kitap kırılımı (Dalga 8; cevaplanabilir 50 soru, 32 eser)

| Eser | Soru | Doğru kaynak | Sadakat ort. (0-1) |
|---|---|---|---|
| `aerodynamics-for-naval-aviators` | 1 | 1/1 | 0.6 |
| `aeroelasticity` | 2 | 1/2 | 0.9 |
| `aircraft-performance-and-design` | 2 | 1/2 | 0.8 |
| `applied-nonlinear-control` | 2 | 2/2 | 0.8 |
| `arxiv-1606-05830-slam-survey-robust-perception` | 1 | 1/1 | 1.0 |
| `arxiv-1910-03558-kalman-filter-derivation-tutorial` | 1 | 0/1 | 0.8 |
| `arxiv-2206-05596-neural-network-flight-control-systems` | 1 | 1/1 | 1.0 |
| `convex-optimization` | 2 | 2/2 | 0.9 |
| `countering-unmanned-aircraft-systems` | 1 | 1/1 | 0.8 |
| `feedback-systems-an-introduction-for-scientists-and-engineer` | 2 | 2/2 | 0.8 |
| `fiber-reinforced-composites-mallick` | 1 | 1/1 | 1.0 |
| `flight-dynamics-principles` | 2 | 2/2 | 0.85 |
| `flight-vehicle-aerodynamics` | 2 | 2/2 | 0.8 |
| `fundamentals-of-aerodynamics` | 2 | 2/2 | 0.8 |
| `helicopter-flight-dynamics` | 2 | 1/2 | 0.9 |
| `introduction-to-flight` | 2 | 1/2 | 0.9 |
| `introduction-to-uav-systems` | 2 | 2/2 | 0.9 |
| `keys-stepniewski-rotary-wing-aerodynamics-vol2-1979` | 1 | 1/1 | 0.8 |
| `linear-system-theory-rugh` | 2 | 2/2 | 0.9 |
| `modern-control-engineering` | 2 | 1/2 | 0.8 |
| `nasa-ingenuity-inflight-system-identification-2025` | 1 | 1/1 | 0.8 |
| `nasa-l1-adaptive-rohrs-counterexample-flight-2010` | 1 | 1/1 | 1.0 |
| `nasa-proportional-navigation-guidance-systems-1952` | 1 | 1/1 | 1.0 |
| `nasa-tp-navigation-filter-best-practices-2025` | 1 | 1/1 | 0.7 |
| `optimal-control-linear-quadratic-methods` | 2 | 2/2 | 0.8 |
| `optimal-estimation-frank-lewis` | 2 | 2/2 | 0.8 |
| `planning-algorithms` | 2 | 2/2 | 0.8 |
| `principles-of-robot-motion` | 1 | 1/1 | 1.0 |
| `robust-adaptive-control` | 2 | 2/2 | 0.8 |
| `stepniewski-rotary-wing-aerodynamics-vol1-1979` | 1 | 1/1 | 0.8 |
| `synthesis-of-subsonic-airplane-design` | 2 | 2/2 | 0.8 |
| `understanding-flight` | 1 | 1/1 | 1.0 |

### 15.5 Ham dosyalar (Dalga 8)

- `outputs/testler/sinav_eval_2026-12-26_d8.json` (909.701 B; ham cevaplar + kaynaklar + kaynak metinleri + puanlar) · `outputs/testler/sinav_eval_2026-12-26_d8.md` (345.932 B)
- `outputs/testler/_girdi_hakem_denetci_d8.json` (543.363 B; 51 puanlanmış cevap) · `outputs/testler/hakem_denetci_2026-12-26_d8.json` (115.398 B; denetçi istemi puanları)
- `outputs/testler/uzman_kontrolu_20.md` — tazelendi (aynı 20 soru; o009 artık doğru ret ✓, o009 notu; insan doldurması açık iş)
- `outputs/testler/hibrit_eval.md` (yeni gerileme koşusu) · `outputs/testler/esik_kalibrasyon.md` (Dalga 3'ten beri korunan 0,33 — dokunulmadı) · `outputs/logs/esik_kalibrasyon.json` (geri yüklenen 23 Aralık koşusu)
- `outputs/logs/_esik_bak_dalga8_20261226_090932/` (Dalga 7 sonu: `esik_kalibrasyon.json`, `hibrit_eval.md`, `sinav_eval_2026-12-25_graf20_d7.json|md`, `uzman_kontrolu_20.md`, `cevap_onbellek_dalga7.json` 362.990 B / **92 kayıt** — taşındı, `outputs/cache/` boş → soğuk) · `outputs/logs/esik_kalibrasyon_dalga8_ortusuk.json|md`; sınav sonrası `outputs/cache/cevap_onbellek.json` 224.829 B, gerileme sonrası 359.083 B / 88 kayıt
- Önceki koşu dosyaları korunuyor (`sinav_eval_2026-12-23.*`, `2026-12-24.*`, `2026-12-24_ocr5.*`, `2026-12-25_graf20.*`, `..._d7.*`). Loglar: `C:\Users\108097\AppData\Local\Temp\ivmex\k16_a5\` (`kalibrasyon_d8.log`, `sinav_eval_d8.log`, `hakem_denetci_d8.log`, `gerileme_d8.log`, `sinav_analiz_d8.txt`, `hakem_analiz_d8.txt`, `d8_tablo.txt`, `uzman_uret_d8.py`).

### 15.6 Eski 30 soru gerileme (10:18:05–10:37:33 = **19 dk 28 sn**; `hybrid_ask.py --eval`)

| Öğe | Dalga 8 | Dalga 7 | Dalga 6 |
|---|---|---|---|
| Motor | **30/30 `KOVAN-native`** (29 1. tur + **ac002 2. tur**) | 30/30 `KOVAN-native` (29 1. tur + ac002 2. tur) | 30/30 `KOVAN-native` (29 1. tur + ac002 2. tur) |
| Ret / HATA | 0 / 0 | 0 / 0 | 0 / 0 |
| Geçersiz atıf / uyarı | **1 / 1 (xtra14: `[K7]` — yanlış pozitif; aşağıda)** | 0 / 0 | 0 / 0 |
| Fallback (ilk tur < 0,33) | 1/30 (ac002) | 1/30 (ac002) | 1/30 (ac002) |
| rr | min 0,43 · ort 0,797 · max 1,00 | min 0,43 · ort 0,798 · max 1,00 | min 0,43 · ort 0,799 · max 1,00 |
| Beklenen kaynak | **25/30** (xtra1, xtra4, xtra9, xtra10 farklı kitap + xtra18 ayrılan) | 25/30 | 25/30 |

- **Değişen (Dalga 7 → Dalga 8):** iki satır.
  - **ac002 (oynaklık):** `KOVAN-native · 2. tur` korundu; 2. tur rr **0,57 → 0,53**; kaynaklar `introduction-to-uav-systems s.85 (0,57)` + `s.83-84 (0,54)` + `s.134 (0,25)` → `feedback-systems-an-introduction-for-scientists-and-engineer s.353 (0,53)` + `introduction-to-uav-systems s.85 (0,49)` + `s.83-84 (0,40)` (2. tur LLM çeviri/getiri oynaklığı; beklenen 4 kitaptan biri yine listede).
  - **xtra14 — `geçersiz atıf: [K7]` uyarısı (yanlış pozitif):** cevap gövdesinde iki atıf grubu `[K1, Örnek 7-2]` ve `[K1, Örnek 7-1]` biçiminde yazılmış (kitaptaki Örnek 7-2 / 7-1'e atıf); `ask_kovan.atif_denetle` kutu içeriğini `([KG])\s*(\d+)` ile tararken "Örne**k 7**‑2"deki "k 7"yi **K7** olarak eşleştiriyor (`atif_denetle("[K1, Örnek 7-2]", 3, 3)` → `["[K7]"]`; kelime sınırı yok). Motor `KOVAN-native` kaldı, ret yok; cevap doğru kaynaklı (kuo s.336, s.335, modern-control-engineering s.266). Yani uyarı mekanizması çalıştı ama etiket **yanlış pozitif**; LLM'in atıf grubuna "Örnek 7-2" metnini koyması + `atif_denetle` regex'inin `K` öncesi sınır aramaması birlikte tetikledi. Kod değiştirilmedi (ölçüm turu).
- Diğer 28 soruda motor, rr, ret ve kitap kümesi Dalga 7 ile **birebir aynı** (süreler/cevap metinleri değişti; ac001 ilk soru soğuk yüklemeyle 182,3 sn; en uzun 5: ac001 182,3 · xtra24 120,4 · xtra15 68,5 · xtra1 63,6 · xtra27 59,7 sn). Toplam koşu 19 dk 28 sn (Dalga 7: 14 dk 18 sn; süre bilgi amaçlı).
- **`ret_mi` D8 düzeltmesi gerilemeye dokunmadı:** 30/30 native, ret 0; ac002 farkı 2. tur oynaklığı, xtra14 farkı atıf etiketi biçimi. xtra18 notu sürüyor: beklenen `optimal-state-estimation` ayrılan eser; dönen kaynaklarda aynı eserin kopyası `optimal-estimation-frank-lewis`; `eval/questions.yaml` değiştirilmedi. `outputs/testler/hibrit_eval.md` (149.489 B); `outputs/cache/cevap_onbellek.json` sınav + gerileme sonrası 359.083 B / 88 kayıt.

- **D8b — `atif_denetle` kelime sınırı düzeltmesi sonrası gerileme teyidi (`28131d6`, 2026-12-26):** `ask_kovan.ATIF_ETIKET_RE = (?<!\w)([KG])\s*(\d+)` (etiket öncesi kelime sınırı; `atif_denetle` + `atif_listesi`; `hybrid_ask._ret_atiflar` yedeği aynı; `test_cevap_hatti.test_atif_denetle_birim`'e `[K1, Örnek 7-2]` → geçersiz atıf yok, `atif_listesi` → `["[K1]", "[K2]"]` eklendi; `test_cevap_hatti + test_ret_kalite + test_sinav` 123 OK). Gerileme **önbellek temizlenmeden** (88 kayıtlık sıcak önbellek; D8 sonrası) iki kez koşuldu (son koşu 10:56:52–11:01:33 = **4 dk 41 sn**; ilk koşu 10:49:16–10:54:32 = 5 dk 16 sn, yedeği `hibrit_eval_d8b_kosu1.md`):
  - **Son koşu (D8b, `outputs/testler/hibrit_eval.md` 149.166 B):** **30/30 `KOVAN-native`** (29 1. tur + ac002 2. tur) · **0 ret · 0 HATA · 0 geçersiz atıf · 0 uyarı** · fallback 1/30 (ac002) · rr min 0,43 · ort 0,794 · max 1,00 · beklenen kaynak **25/30** (xtra1, xtra4, xtra9, xtra10 + xtra18). **D8 ile fark:** yalnız **xtra14 uyarısı kalktı** (`geçersiz atıf: [K7]` → `-`; motor/rr/kaynaklar aynı: kuo s.336, s.335, modern-control-engineering s.266) + **ac002** 2. tur oynaklığı (rr 0,53→0,43; kaynaklar introduction-to-uav-systems s.134 [0,43], s.85 [0,38], s.86 [0,32]; motor 2. tur native aynı). Diğer 28 satırda motor/rr/uyarı/kitaplar birebir aynı (önbellek isabeti; süreler bilgi amaçlı: toplam ~2–3 sn, ac001 soğuk yükleme 165,8 sn).
  - **İlk koşu (D8b-1):** ac002 2. tur skoru rr **0,29 < 0,33** → **`KOVAN-ret`** ("kaynak yetersiz", üretim yok) — atıf düzeltmesinden değil, bilinen 2. tur oynaklığından (29 native + 1 ret; 0 geçersiz atıf / 0 uyarı; xtra14 uyarısı burada da kalkmıştı; rr min 0,29 · ort 0,789 · beklenen kaynak 24/30). İkinci koşuda ac002 yeniden native oldu.
  - **Neden sınav/kalibrasyon yeniden koşulmadı:** `atif_denetle` yalnız atıf etiketi geçerliliğini denetler; Dalga 8 sınavında geçersiz atıf 0, uyarılı 0 ve tek `KOVAN-native` cevapsızı o015 `ret_mi=False` bir yanıt (ret değil) → sınav sayıları bu düzeltmeden etkilenmez. Önbellek: `outputs/cache/cevap_onbellek.json` 359.083 B / 88 kayıt → 364.642 B / **89 kayıt** (ac002 native cevabı eklendi).

### 15.7 Notlar (Dalga 8)

- **D8 kuralı doğrulandı:** `51aec3d` ile `ret_mi` kapsam-dışı ret girişini ("bilgi uzayımın kapsamı dışında") ve "ancak … karşılıyor" karşıtlığını tanıyor; Dalga 7 JSON'unda tek flip o009, Dalga 5 s043 native kalıyor; 123 test OK. Dalga 8 koşusunda o009 **`KOVAN-ret`** (doğru ret ✓) — bu kez rr 0,198 (< 0,33) olduğu için ret eşikten geldi; kuralın kendisi D7 metni üzerinde doğrulandı.
- **Yeni bulgu — o015 (G-karttan türetilmiş yanıt):** OOD "spesifik-sayı" sorusunda LLM, G1 kartındaki A380-100 262 ft verisinden ≈79,9 m türetip varyant farkını not etti; hakem 5/5. Otomatik ölçüt (ret=False → uydurma) bunu "uydurma" sayıyor; içerik uydurma değil. D7'de aynı satır `KOVAN-ret` idi → 2. tur LLM davranışı ve rr oynaklığı (0,513→0,521) OOD tarafında da 24↔25 dalgalanmasına yol açıyor.
- **2. tur oynaklığı sürüyor:** 1. tur satırları (45) yine birebir aynı (rr/kaynak); 2. turun 30 satırının 24'ünde rr, 13'ünde kaynak listesi değişti (12'sinde kitap kümesi). Buna karşın doğru kaynak listesi (✗ 6) iki koşuda da aynı; ilk sırada/sayfa eşleşmesi ±1 oynadı (36; 37).
- **Denetçi istemi (B3):** aynı modelin ayrı oturumu + daha sıkı istem; ortalamayı hafif düşürdü (0,851→0,845), 16/51 satırda iki yönde oynama, sadakatsiz 0. Bağımsız model değil; dış uç `KOVAN_HAKEM_URL` ile mümkün.
- **Yeni bulgu — `atif_denetle` yanlış pozitifi (gerileme xtra14):** cevaptaki `[K1, Örnek 7-2]` / `[K1, Örnek 7-1]` atıf gruplarında "Örne**k 7**‑2"deki "k 7", `([KG])\s*(\d+)` deseniyle **K7** olarak eşleşiyor (desende `K`/`G` öncesi kelime sınırı yok); `atif_denetle("[K1, Örnek 7-2]", 3, 3)` → `["[K7]"]`. Uyarı mekanizması çalıştı ama etiket yanlış pozitif; motor `KOVAN-native`, ret 0, cevap doğru kaynaklı. **Kapanış (D8b, `28131d6`):** `ATIF_ETIKET_RE = (?<!\w)([KG])\s*(\d+)` (etiket öncesi kelime sınırı; `atif_denetle` + `atif_listesi`; `hybrid_ask._ret_atiflar` yedeği de aynı); 123 test OK; D8b gerileme teyidinde xtra14 uyarısı kalktı (**0 geçersiz atıf / 0 uyarı**; §15.6 D8b).
- **Sınırlar:** hakem aynı model ailesi (Deepseek V4.1 Flash; `genel/deepseek` ve `genel/deepseek-v4.1-flash` aynı model); uzman kontrolü ≥20 cevap (insan) açık iş; görsel tasvir kapalı; D2 verisi/paket/panel sayıları değişmedi; `docs/duzeltme_*.md` tarihsel raporlarına dokunulmadı.
- **Yedek/veri bütünlüğü:** ölçüm öncesi yedek `_esik_bak_dalga8_20261226_090932` (6 dosya; SHA256 teyitli); silme yok; `outputs/korpus/`, `kaynak_gecmisi.jsonl`, `D:\kovan\tasinabilir\*`, `D:\kovan\spaces\makine-ogrenmesi`'ne dokunulmadı.

## 16. D9 (2026-12-28) — çeviri önbelleği: 2. tur determinizmi

> **Kod:** `88ffb65` (`scripts/hybrid_ask.py`, `tests/test_cevap_hatti.py`). Veri değişmedi (D2 sonrası manifest 26 / 19.752 / 47.009 / 36.915 / 48.069). Ölçüm turu değildir; Dalga 8 sayıları (§15) geçerlidir. Testler: `TestCeviriOnbellek` 3 test; `test_cevap_hatti + test_ret_kalite + test_paket_modu` 120 OK.

### 16.1 Sorun: 2. tur çevirisi her çağrıda değişiyordu

- 2. arama turu (`hybrid_ask.ikinci_tur`) sorguyu `ceviri_terimleri(q)` ile LLM'e İngilizce arama terimlerine çevirtir; terimler FTS5 lexical adaylarını, graf-komşu kartlarını ve reranker'ı besler. Bu çağrı önbelleksizdi: aynı soru için üç ardışık çağrı **üç farklı terim listesi** verdi (ac002 — "UAV autopilotunda döngü katmanları…"): `…cascade, angle, velocity, position…` / `…cascaded, angular, airspeed…` / `…cascaded, inner, outer, position, bandwidth…`.
- Sonuç: aynı soru için 2. tur adayları ve rerank skoru koşudan koşuya değişiyordu (Dalga 5→8: ac002 rr 0,43 · 0,60 · 0,57 · 0,53 · 0,29–0,43; o009 rr 0,107 → 0,371; o015 ret → native). 1. tur (vektör + rerank) deterministikti; oynaklık 2. tur çevirisinden geliyordu. Dalga 7'de ikinci-tur 30 satırının 26'sında, Dalga 8'de 24'ünde rr değişti.

### 16.2 Çözüm: sorgu başına kalıcı çeviri önbelleği (`88ffb65`)

- `ceviri_terimleri(q, root=None, onbellek=None)` → `outputs/cache/ceviri_onbellek.json`: `{sha256(soru.strip()): {"terimler": [...], "zaman": ...}}` (en fazla 500 kayıt; atomik yazım `tmp + os.replace`). Varsayılan: `config.yaml query.cache` açıkken (`onbellek=True`); `onbellek=False` kapatır. LLM hatası/boş yanıt önbelleklenmez (sonraki çağrı yeniden dener). `ikinci_tur` kökü (`root=kok`) geçirir.
- **Cevap önbelleğinden ayrı dosya:** soğuk cevap önbelleği temizliğinde yalnız `cevap_onbellek.json` yedeklenir/taşınır; `ceviri_onbellek.json` **kalır** (çeviri sözlüğü — ilk çeviri bir kez örneklendikten sonra sabit).
- Davranış değişikliği yalnız **tekrar** çağrılarda: ilk çağrı eskisi gibi LLM'e gider (örnekleme şansı korunur); ikinci ve sonraki çağrılar aynı terimleri döndürür (LLM çağrısı tasarrufu: ~4–6 sn → ~0,0 sn).

### 16.3 Doğrulama (ac002, gerçek model + LLM)

- `ceviri_terimleri(Q)` 1. çağrı (LLM) → `['uav','autopilot','cascaded','control','loops','inner','rate','loop','attitude','outer','position','airspeed']`; 2. çağrı önbellekten aynı liste (~0,0 sn). `outputs/cache/ceviri_onbellek.json` 1 kayıt.
- `ikinci_tur(Q, hits)` iki ardışık çağrı (1. tur best_rr 0,1928 < 0,33): **terimler birebir aynı; hits/rr birebir aynı** → `introduction-to-uav-systems 0,9121 / 0,8300 / 0,6680` (en iyi rr **0,912** → eşik üstü, native). Önbelleksiz deneyde aynı soru üç farklı terim listesi vermişti (§16.1).
- Testler (`TestCeviriOnbellek`): (1) aynı soru ikinci kez LLM çağırmaz, dosyaya 1 kayıt yazar, farklı soru yeni çağrı yapar; (2) `onbellek=False` → her sefer LLM çağrısı, dosya yazılmaz; (3) LLM hatası önbelleklenmez, sonraki çağrı yeniden dener. `test_cevap_hatti + test_ret_kalite + test_paket_modu` **120 test OK**.

### 16.4 Sınırlar

- İlk çeviri hâlâ LLM örneklemesidir: **soğuk** (boş `ceviri_onbellek.json`) ilk koşuda 2. tur terimleri şansa bağlıdır; sonraki koşular sabitlenir. Yeni bir soru ilk kez sorulduğunda aynı durum geçerlidir.
- Cevap metninin kendisi LLM örneklemesiyle üretilir (cevap önbelleği soğukken metin/hakem puanı oynayabilir); D9 **retrieval** tarafını (terimler → adaylar → rr → motor/ret sınırı) sabitler.
- Dalga 8 sayıları (§15) bu değişiklikle geçerliliğini korur (ilk çağrı davranışı değişmedi). Dalga 9 ayrı koşulmadı; paket v6 (`…-20261228`) D9 kodunu içerir (bkz. `docs/tasinabilir_paket.md` ve `docs/gece_raporu.md` §30).

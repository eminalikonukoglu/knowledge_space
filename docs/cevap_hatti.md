# KOVAN cevap hattı (Dalga 1: H2, H3, H5, H9, H10, H13, H15, H17)

Bu belge `ask_kovan.py` → `hybrid_ask.py` cevap hattının yeni akışını, motor etiketlerini,
ret/atıf denetimini, ikinci arama turunu, `config.yaml` / `.env` anahtarlarını ve sınırları anlatır.

## Akış (özet)

```
soru (hybrid_ask.py "soru" | --kisa | --motor lightrag | --eval ...)
  │
  ▼
1) KOVAN araması: ask_kovan.retrieve(q)
     bge-m3 vektör (top 24) → bge-reranker (700/350 pencere, max) → top_k (config reranker.top_k_after; varsayılan 5)
     kimlikler.json: kisisel/belirsiz eserler adaylardan çıkarılır
  │
  ▼  best_rr = hits[0].skor;  eşik = KOVAN_RR_ESIK > esik_kalibrasyon.json > 0.15
  ├── best_rr >= eşik ──────────────────────────────► KOVAN-native (1. tur)
  │        LLM cevabı:
  │          • error alanı dolu / metin boş/boşluk  → LLMHatasi → [MOTOR: HATA — LLM: <sebep>]  (motor: HATA-LLM)
  │          • ret imzası ("Kaynaklarda yok" ...)   → [MOTOR: KOVAN-ret — kaynak yetersiz]      (motor: KOVAN-ret)
  │            (atıf + bağlam duyarlı: "Kaynaklarda yok demek doğru olmaz; ... [K1]" RET DEĞİL)
  │          • [K#]/[G#] aralık dışı                → UYARI: geçersiz atıf [K9] ... (gecersiz_atif, gecerli=false)
  │          • hiç [K#]/[G#] atfı yok               → UYARI: cevapta kaynak atfı yok ([K#]/[G#] bulunamadı)
  │                                                   (uyari + etiket UYARI; gecerli=false; gecersiz_atif boş)
  │          • normal                              → [MOTOR: KOVAN-native]
  │
  └── best_rr < eşik
        ├── motor = lightrag (--motor / KOVAN_MOTOR / config engine) ──► ESKİ YOL: LightRAG
        │        [MOTOR: LightRAG-fallback (en iyi rr=X)] | [MOTOR: RED — kaynak yetersiz] | [MOTOR: HATA — LightRAG ...]
        │        LightRAG sayfa kanıtı vermez → kaynak listesi BOŞ + "Bu motor sayfa kanıtı vermiyor (LightRAG) ..."
        │
        └── varsayılan (graphrag) ──► İKİNCİ ARAMA TURU (LightRAG ÇAĞRILMAZ)
              (a) sorgu çevirisi: KovanLLM ile Türkçe soru → 3-8 İngilizce arama terimi
                  (hata / zaman aşımı / boş yanıt → çeviri atlanır, vektör + orijinal terimlerle devam)
              (b) FTS5 kelime araması: lexical_indeks.ara(index/lexical.sqlite, terimler, k=8)
                  (terimler + orijinal sorgu tokenları; tekrarlar atılır, kaynak/puan korunur)
              (c) graf komşusu kartlar: index/fact_cards/cards.jsonl + outputs/logs/graph_edges_clean.jsonl
                  (soru terimleriyle eşleşen kartlar + graf komşuları; kartın kaynak kitapları korunur)
              (d) tüm adaylar (vektör + lexical) reranker ile yeniden sıralanır:
                  skor = max(rerank(q, chunk), rerank(İngilizce terimler, chunk))
              (e) yeni best_rr >= eşik → KOVAN-native (2. tur)  → [MOTOR: KOVAN-native · 2. tur]
                  yeni best_rr <  eşik → dürüst RET (LLM cevabı yok):
                                          "Kaynaklarda yok. ... (ikinci arama turu sonrası en iyi skor X < eşik Y)"
                                          [MOTOR: KOVAN-ret — kaynak yetersiz]  (motor: KOVAN-ret, ret=true)
```

## Motor etiketleri

| `motor` | `etiket` (cevabın başına basılır) | Anlam | `ret` | `fallback` | `sources` |
|---|---|---|---|---|---|
| `KOVAN-native` | `[MOTOR: KOVAN-native]` (1. tur) / `[MOTOR: KOVAN-native · 2. tur]` (2. tur) | KOVAN kaynaklarıyla üretilmiş, en az bir geçerli `[K#]`/`[G#]` atfı taşıyan geçerli cevap | hayır | 1. tur: hayır · 2. tur: evet | prompt'a giren K blokları: `kitap s.p0-p1 (rr=X.XX)` |
| `KOVAN-native` (geçersiz atıf) | `[MOTOR: KOVAN-native — UYARI: geçersiz atıf [K9]]` | Cevap var ama atıf verilen kaynak aralığı dışında; `gecersiz_atif` dolu, `gecerli=false` | hayır | aynı | aynı |
| `KOVAN-native` (atıfsız) | `[MOTOR: KOVAN-native — UYARI: kaynak atfı yok]` (2. tur: `[MOTOR: KOVAN-native · 2. tur — UYARI: kaynak atfı yok]`) | Cevap var ama hiç `[K#]`/`[G#]` atfı yok; `uyari="UYARI: cevapta kaynak atfı yok ([K#]/[G#] bulunamadı)"`, `gecerli=false`, `gecersiz_atif=[]` | hayır | aynı | aynı |
| `KOVAN-ret` | `[MOTOR: KOVAN-ret — kaynak yetersiz]` | Ret: ya LLM ret imzası verdi (atıf + bağlam duyarlı: karşıtlık bağlamı ve atıflı açıklamanın içindeki ifade ret sayılmaz; 1./2. tur) ya da 2. tur sonunda skor hâlâ eşiğin altında (canned ret) | evet | duruma göre | LLM ret cevabında incelenen kaynaklar; 2. tur canned ret'te `[]` + not |
| `HATA-LLM` | `[MOTOR: HATA — LLM: <sebep>]` | LLM `error` alanı döndürdü (örn. `timeout`), boş/boşluk metin verdi (`bos cevap`) veya çağrı istisna attı; `hata` alanı dolu | hayır | duruma göre | `[]` + not |
| `LightRAG-fallback` | `[MOTOR: LightRAG-fallback (en iyi rr=X)]` | Yalnız `motor=lightrag` iken: LightRAG cevabı | hayır | evet | `[]` + "Bu motor sayfa kanıtı vermiyor (LightRAG) ..." |
| `RED` | `[MOTOR: RED — kaynak yetersiz]` | Yalnız `motor=lightrag` iken: LightRAG ret imzası verdi | evet | evet | `[]` + aynı not |
| `HATA-LightRAG` | `[MOTOR: HATA — LightRAG <İstisna>]` | Yalnız `motor=lightrag` iken: 2 denemede de LightRAG başarısız / boş cevap | hayır | evet | `[]` + aynı not |

`ask_hibrit` sonuç sözlüğü alanları:

`motor`, `etiket`, `best_rr` (kullanılan turun en iyi rerank skoru; 2. turda `ilk_rr` ayrıca),
`ret_s`, `gen_s`, `wall_s`, `text`, `sources`, `sources_note`, `fallback` (ilk tur skoru eşiğin altında mı),
`ret` (bool), `gecersiz_atif` (liste, örn. `["[K9]"]`), `gecerli` (ret/geçersiz atıf/atıfsız/hata değilse true),
`uyari` (atıf/lexical uyarısı metni: `UYARI: geçersiz atıf: ...`, `UYARI: cevapta kaynak atfı yok ([K#]/[G#] bulunamadı)`
veya lexical atlama uyarısı; ret ve HATA-LLM cevaplarında `None`), `hata` (HATA-* için sebep), `tur` (1, 2 veya 0=LightRAG),
`yol` (`native` | `ikinci-tur` | `ret` | `lightrag` | `hata`), `kaynak_turu` (2. turda her hit için
`vektor` / `lexical` / `vektor+lexical`), `ikinci_tur` (2. turda `ceviri`, `terimler`, `lexical_sayisi`,
`kart_sayisi`, `rerank_ok`), `motor_uyari` (geçersiz motor değeri verilmişse).

## Ret ve atıf denetimi (H9)

- **Ret imzaları** `hybrid_ask.LR_RED_KALIPLAR` / `ret_mi(txt, k_sayi=None, g_sayi=None)` (eski ad `lr_red_mi`
  korunur; tek argümanlı çağrı geriye uyumludur). Hem KOVAN-native hem LightRAG cevabına uygulanır; imzalar
  yalnız cevabın ilk `LR_RED_PENCERE = 500` karakterinde aranır.
  Sistem istemindeki "kaynaklarda yok" kalıbı imzalardadır:
  `Kaynaklarda yok.`, `Kaynaklarda yoktur.`, `Bu bilgi kaynaklarda yok.`, `Kaynaklarda ... mevcut değil`,
  `Bu bilgi kaynaklarda bulunmamaktadır.` vb. Kaynaklı geçerli cevaplar (örn. "kaynaklarda bu yöntem
  önerilmiyor [K2]") ret sayılmaz.
- **Ret kararı atıf + bağlam duyarlıdır (denetim düzeltmesi 2026-12-24):**
  - **(1) Karşıtlık/olumsuzlama bağlamı:** ret ifadesinin hemen ardından (aynı cümlede, en fazla
    `LR_RET_KARSITLIK_PENCERE = 80` karakter sonra; `. ! ? : ;` veya satır sonunda kesilir) bir karşıtlık
    geliyorsa o ifade ret **sayılmaz**: `demek doğru olmaz`, `ifadesi yanlış olur`, `denemez`,
    `denilemez`, `söylenemez`, `değil`, `öyle değil`, `diyemeyiz`, `aksine`, "is not correct", "would be
    wrong", "cannot be said" … (bağlayıcılar `demek/ifadesi/sözü/iddiası/olduğu/diye` vb. atlanır).
    Örn. `"Kaynaklarda yok demek doğru olmaz; phugoid, … salınımıdır [K1]."` → **KOVAN-native** (ret değil).
    `"Kaynaklarda yok denemez: [K1] …"`, `"Kaynaklarda yok ifadesi yanlış olur; …"` → **KOVAN-native**.
  - **(2) Geçerli atıf + baş hüküm:** cevapta geçerli `[K#]`/`[G#]` atfı varsa (k_sayi/g_sayi verilmişse
    `1 <= n <= sınır`; verilmemişse n>=1 olan her atıf) ret ifadesi yalnız cevabın **baş hükmü** ise
    (ilk `LR_RET_BAS_KAR = 240` normalize karakter içinde) ret sayılır; açıklamanın içinde/ortasında
    geçen "kaynaklarda yok" ifadesi ret sayılmaz. Baş hüküm ise ret **kalır**: dürüst ret cevapları da
    kaynaklara atıf yaparak neyin bulunmadığını açıklayabilir — gerçek sınav retleri
    (`"**Kaynaklarda yok.** … [K1] …"`, 1184/1619 kar) böyledir ve 2026-12-24'te 25/25 doğru ret korunmuştur.
  - **(3) Atıfsız + baş hüküm değil:** atıfsız cevapta baş hüküm olmayan ret ifadesi, cevap uzunsa
    (`LR_RET_UZUN_KAR = 600` normalize kar) uzun açıklamanın parçası sayılır, ret sayılmaz.
  - **(4) Gerçek ret:** kısa/atıfsız ve ret ifadesi cevabın ana hükmü: `"Kaynaklarda yok."`,
    `"Bu bilgi kaynaklarda bulunmamaktadır."`, `"Bu bilgi kaynaklarda mevcut değildir."` → **KOVAN-ret**.
  - `ask_kovan.run_one` / `--eval` ve `hybrid_ask._native_uret`, `ret_mi(txt, k_sayi, g_sayi)` çağırır
    (LightRAG dalı tek argümanlı `ret_mi(lr_txt)`; LightRAG `[1]` biçimi kullanır, K/G atfı yoktur).
- **Atıf denetimi** `ask_kovan.atif_denetle(txt, k_sayi, g_sayi)`:
  - `k_sayi` = prompt'a gerçekten giren K bloğu sayısı (`_baglam_kur` bütçe nedeniyle bazı chunk'ları
    düşürebilir; `meta["hit_sayisi"]`), `g_sayi` = G bloğu sayısı (`meta["kart_sayisi"]`; `None` ise
    G denetimi yapılmaz — test/mock).
  - `[K1]`, `[K2]`, `[G1]` geçerli; `[K0]`, `[K9]`, `[G2]` (tek kart varken) geçersizdir →
    `gecersiz_atif=["[K9]"]`, `uyari="UYARI: geçersiz atıf: [K9] (verilen kaynak: K1-K3, G1-G1)"`,
    `gecerli=false`, `etiket="[MOTOR: KOVAN-native — UYARI: geçersiz atıf [K9]]"`.
  - `[K1, K4]` gibi virgüllü yazım da denetlenir; `[2024]`, `[1]` gibi K/G dışı köşeli parantezler yok sayılır.
- **Atıfsız cevap uyarısı (denetim düzeltmesi 2026-12-24):** native (ret OLMAYAN) cevapta hiç `[K#]`/`[G#]`
  atfı yoksa (`ask_kovan.atif_listesi(txt)` boş) cevap uyarı alır:
  `uyari="UYARI: cevapta kaynak atfı yok ([K#]/[G#] bulunamadı)"`,
  `etiket="[MOTOR: KOVAN-native — UYARI: kaynak atfı yok]"` (2. tur:
  `[MOTOR: KOVAN-native · 2. tur — UYARI: kaynak atfı yok]`), `gecerli=false`, `gecersiz_atif=[]`
  (geçersiz atıf listesine **yazılmaz**).
  - **Karar:** atıfsız native cevap "geçerli" sayılmaz (`gecerli=false`) — kaynak göstermeyen cevap
    doğrulanmış sayılmaz; ancak yeni bir hata motoru açılmaz (`motor="KOVAN-native"`, `ret=false`,
    `yol="native"|"ikinci-tur"`). `gecersiz_atif` yalnız aralık dışı atıflar içindir.
  - `KOVAN-ret` (ret cevabı) ve `HATA-LLM` cevaplarında atıf uyarısı **çıkmaz** (`uyari=None`); ret ayrı
    etiket, HATA-LLM ayrı motordur. Geçersiz atıf varsa yalnız `geçersiz atıf` uyarısı verilir (atıf yok
    uyarısı eklenmez; `[K9]` bir atıf girişimidir).
  - Ortak yardımcı: `ask_kovan.etiket_kur(txt, k_sayi, g_sayi, ret=False, tur=1)` →
    `(etiket, gecersiz, atifsiz, uyari)`; `ask_kovan.run_one`, `ask_kovan --eval` ve
    `hybrid_ask._native_uret` aynı mantığı kullanır.
  - Gerçek sınav verisi (23 Aralık 2026, 75 soru): 50 `KOVAN-native` cevabın tamamı en az bir `[K#]/[G#]`
    atfı taşır → yeni uyarı canlı değerlendirmede 0 cevabı etkiler; 2 LLM ret cevabı (uzun + atıflı)
    baş hüküm kuralıyla `KOVAN-ret` kalır → doğru ret 25/25 korunur.
- CLI (`run_one`) ve eval raporu `uyari` satırını açıkça basar; tabloda `Uyarı` sütununda görünür
  (`gecersiz atıf`, `UYARI: cevapta kaynak atfı yok ...`, lexical uyarısı).

## İkinci arama turu (H3)

Varsayılan motor `graphrag`'dır (KOVAN ikinci arama turu). LightRAG **çağrılmaz**. Adımlar:

1. **Sorgu çevirisi** — `hybrid_ask.ceviri_terimleri(q)`: `KovanLLM().ask(kısa istem)` →
   `terim_ayikla()` (virgül/satır/noktalı virgül; küçük harf tokenlar; stopword'ler atılır; en çok 12 terim).
   `error` alanı / boş metin / istisna → `None` (çeviri atlanır; vektör adayları + orijinal sorgu tokenlarıyla devam).
2. **FTS5 kelime araması** — `lexical_adaylar(terimler, k=8, root)` → `lexical_indeks.ara(space, terimler, k)`:
   - terimler = çevrilmiş İngilizce terimler (en çok 12) + orijinal sorgunun tokenları (≥3 harf, en çok 8)
     (`arama_terimleri`; tokenizer `lexical_indeks._tokens` = `space_explore.tokens` + fold).
   - db `<petek>/index/lexical.sqlite`; yoksa veya `lexical_indeks.gerekli_mi()` true ise `lexical_indeks.kur(space, sessiz=True)`
     bir kez denenir (hata → lexical adımı atlanır). **Not (Ajan 4):** `lexical.sqlite` tazelenince
     `gerekli_mi` False olur ve doğrudan okunur; okuma API'si `lexical_indeks.ara` / `db_yolu` / `gerekli_mi` / `kur` / `_tokens`.
     Bu modülde değişiklik yapılmadı.
   - dönen `{"top": [(bm25_skor, id, {book,p0,p1,text,kind,loc})]}` adaylara çevrilir; kimlikler.json filtresi uygulanır.
3. **Graf komşusu kartlar** — `hybrid_ask.graf_komsu_kartlari(q, cevrilmis, root)`:
   - `cards.jsonl` bir kez taranıp `{normalize(ad): bayt_ofseti}` indeksi (mtime değişince yenilenir) çıkarılır;
   - soru terimleriyle (çevrilmiş + orijinal tokenlar, ≥3 harf) adı örtüşen kartlar (tam ad önce) → en çok 4 kart (puan 0.55);
   - `outputs/logs/graph_edges_clean.jsonl` taranır; seçili kartların komşusu olan varlıkların kartları → en çok 4 (puan 0.45);
   - kartın `books` alanı (kaynak kitaplar) korunur; `kimlikler.json`'da kisisel/belirsiz kitaba dayanan kart elenir.
   - Kartlar prompt'a `GRAF BILGI KARTLARI:` altında `[G#]` blokları olarak girer (mevcut `retrieve_cards`
     vektör kartlarıyla `kart_birlestir` ile ada göre tekilleştirilip skora göre sıralanır).
4. **Yeniden sıralama** — `ikinci_tur(q, hits, root)`:
   - havuz: vektör hit'leri (ilk turdan, skorlarıyla) + lexical adaylar (anahtar: `(book, p0, p1, metin[:80])`;
     aynı chunk iki kaynaktan geldiyse tek kayıt, `kaynak={vektor, lexical}`);
   - `ask_kovan.rerank_model()` + `rerank_puanla()` tüm havuz için: `skor = max(rerank(q, metin), rerank(" ".join(çeviri), metin))`
     (çeviri varsa); reranker hata verirse `rerank_ok=false`, vektör skorları korunur, lexical 0.0 kalır;
   - skora göre sıralanır, `top_k` (config `reranker.top_k_after`, varsayılan 5) alınır.
5. **Karar**: `best2 >= eşik` → KOVAN-native (2. tur; `fallback=true`); değilse LLM çağrılmadan dürüst ret:
   `motor="KOVAN-ret"`, `text="Kaynaklarda yok. Bu soruya ilişkin yeterli kanıt bulunamadı (ikinci arama turu sonrası en iyi skor X.XX < eşik E)."`,
   `sources=[]` + `sources_note`.

### LightRAG'in durumu

- Varsayılan yoldan çıkarıldı; **mevcut LightRAG verisi (`index/lightrag`) silinmedi**.
- Yalnız açıkça istenirse çalışır, öncelik: `--motor lightrag` > `KOVAN_MOTOR=lightrag` > `config.yaml engine: lightrag` > `graphrag`.
- `lightrag_ingest.py` / `lightrag_feed.py` yerinde durur. `lightrag_ingest.llm_func` artık LLM `error`
  alanında veya boş metinde `RuntimeError("LLM hatasi: ...")` fırlatır (H2; sessiz boş cevap yok).
  `hybrid_ask.lightrag_cevap` boş/boşluk yanıtı da hata sayar (retry → `HATA-LightRAG`).
- LightRAG dalında kaynak listesi **KOVAN'ın elenen adayları değildir**: `sources=[]`,
  `sources_note="Bu motor sayfa kanıtı vermiyor (LightRAG); KOVAN'ın elenen adayları kaynak olarak gösterilmez."` (H10).

## `config.yaml` anahtarları (H15)

`ask_kovan.ayarlar(root)` okur; dosya yoksa varsayılanlar (uyarı yok), geçersiz değerde ilgili anahtar
varsayılana düşer ve `uyarilar` listesine açıklama eklenir (motor seçiminde `motor_uyari`).

| Anahtar | Varsayılan | Doğrulama | Etkisi |
|---|---|---|---|
| `engine` | `graphrag` | `graphrag` (eş anlamlı: `kovan`, `native`, `ikinci-tur`, `ikinci_tur`) veya `lightrag` | `motor_sec`: varsayılan yol mu LightRAG mi |
| `reranker.top_k_after` | `5` | 1–20 tam sayı (bool değil) | `retrieve` top_k ve 2. tur `top_k` |
| `query.context_budget_tokens` | `4000` | 100–200000 tam sayı | `_baglam_kur` hedef token bütçesi |
| `query.hard_cap_tokens` | `8000` | 100–400000 tam sayı ve `>= context_budget_tokens` | sert tavan |
| `query.cache` | `false` | `true`/`false` (bool veya metin `true/false/1/0/yes/no/on/off`) | `answer()` cevap önbelleği |

- **Önbellek**: açıkken `answer(prompt)` sonucu `sha256(prompt)` anahtarıyla
  `<petek>/outputs/cache/cevap_onbellek.json` dosyasına yazılır (atomik tmp+replace; en çok 1000 kayıt);
  aynı prompt ikinci kez gelirse LLM çağrılmaz (`meta["onbellek"]=true`). Anahtar prompt'un tamamıdır
  (soru + kaynak metinleri + persona); model değişimi anahtarda yoktur — şüphede dosyayı silin.
- `templates/config.template.yaml` yalnız bu etkili anahtarları (slug/title + yukarıdakiler) içerir;
  okunmayan anahtarlar şablondan çıkarıldı.

## `.env.example` (H13)

- `KOVAN_GATEWAY_USER=opencode` olarak yazıldı; ayrıca `kovan_llm.py` boş/yalnız boşluk kullanıcı adını
  yok sayar ve varsayılan `opencode`a düşer (`KOVAN_GATEWAY_USER=""` → `opencode`). Boş URL de varsayılan
  `http://127.0.0.1:4096`ya düşer. `discover_gateways` içindeki boş `username` da `USER`a düşer.
- Etkisiz `SENTENCE_TRANSFORMERS_HOME` satırı şablondan kaldırıldı (modeller `kovan_paths` üzerinden
  `HF_HOME` / `KOVAN_MODELS_DIR` ile çözülür).
- İsteğe bağlı cevap hattı anahtarları yorum satırı olarak eklendi: `KOVAN_MOTOR`, `KOVAN_RR_ESIK`.

## `kimlikler.json` filtresi

`<petek>/kimlikler.json`: `{"eserler": {"<slug>": {..., "kullanim": "mevcut"|"acik"|"kisisel"|"belirsiz", ...}}}`.
- `kullanim` değeri `kisisel` veya `belirsiz` olan eserler cevap üretiminde **kullanılmaz**:
  `ask_kovan.retrieve` (vektör adayları), `retrieve_cards` (kartın `books` alanındaki kitaplardan biri
  dışlanmışsa kart tamamen), `answer` (hits/kartlar son güvenlik filtresi; prompt ve kaynak listesi),
  `hybrid_ask.ikinci_tur` (lexical adaylar, graf kartları) ve `ask_hibrit` (nativ kaynak listesi) filtreler.
- Dosya yoksa/bozuksa filtre yoktur (geriye uyumlu). Yardımcılar `ask_kovan.py` içindedir:
  `kimlikler_oku`, `kullanilamaz_eserler`, `eser_kullanilabilir`, `hit_filtrele`, `kart_kullanilabilir`,
  `kart_filtrele`. (Koordinatör, Ajan 1'in `kimlik.py`'siyle birleştirebilir.)
- `kimlikler.json`'u üretmek veri işidir (Ajan 1 / Dalga 2); bu dalgada yalnız okuma/filtre kodu vardır.

## Komut satırı (H5 / H17)

```
py scripts/ask_kovan.py "soru"            # tam cevap (900 karakter kesmesi kaldırıldı)
py scripts/ask_kovan.py --kisa "soru"     # ilk 900 karakter + "… (kısaltıldı; tam cevap için --kisa kullanmayın)"
py scripts/ask_kovan.py --eval            # -> outputs/testler/cevap_raporu.md

py scripts/hybrid_ask.py "soru"           # tam cevap
py scripts/hybrid_ask.py --kisa "soru"    # kısa çıktı + not
py scripts/hybrid_ask.py --motor lightrag "soru"
py scripts/hybrid_ask.py --eval [--questions <yaml>] [--out <md>] [--motor lightrag]
```

- Argümansız (veya boş soruyla) `hybrid_ask.py` / `ask_kovan.py`: traceback yok; `usage` + `hata: soru gerekli ...`
  mesajı stderr'e basılır ve çıkış kodu **2** döner. `--help` 0 ile çıkar. `ask_kovan.run_one` LLM hatasında
  traceback yerine `[MOTOR: HATA — LLM: ...]` basar ve 1 döner.
- `--kisa` yalnız gösterimi kısaltır; atıf/ret denetimi ve rapora yazılan metin tam cevap üzerinden yapılır.

## Eval çıktısı (`--eval`, Ajan 5 için)

- Varsayılanlar: `--questions <petek>/eval/questions.yaml`, `--out <petek>/outputs/testler/hibrit_eval.md`.
- Tablo başlığı: `| Soru | Motor | En iyi rr | Arama sn | Üretim sn | Toplam sn | Ret | Uyarı |`
  satırlar `| [id] soru | motor | rr | ... | EVET/hayır | ... |`.
  `Ret=EVET` satırları `KOVAN-ret` (veya `RED`) motorlu ret cevaplarıdır; "doğru ret / yanlış ret"
  değerlendirmesi bu sütun + motor kodu üzerinden yapılabilir. `Uyarı` sütununda `HATA: ...`,
  `geçersiz atıf: [K9]` veya motor uyarısı bulunur.
- Özet satırları: `**Fallback tetiklenen soru:** fb/N · **RET:** r · **HATA:** h · **Geçersiz atıf:** g`
  ve `**Motor dağılımı:** KOVAN-native: a, KOVAN-ret: b, ...`.
- `## Soru başına tam cevaplar` altında her soru için `### [id] soru` bloğu:
  `**Motor:** <etiket>`, `**Motor kodu:** <motor>`, `**Ret:** evet/hayır`, `**Sure:** ...`,
  `**Fallback:** ...`, varsa `**Motor uyarısı:**`, `**Hata:**`, `**Geçersiz atıf:**`, `**Uyarı:**`,
  `**Kaynak notu:**`, ardından etiket, tam cevap metni, `Kaynaklar:` ve `- kaynak` satırları
  (kaynak yoksa `- (<kaynak notu>)`).

## Testler

```
python -m unittest discover -s tests -p "test_cevap_hatti.py" -v   # 71 test (2026-12-24: +atıfsız uyarı, +bağlam duyarlı ret)
python -m unittest tests.test_ret_kalite tests.test_esik_kalibrasyon tests.test_kovan_llm -v  # ret_kalite: +TestRetBaglamDuyarli
python -m unittest tests.test_rerank_pencere tests.test_vektor_meta tests.test_fact_cards -v
```

Denetim düzeltmesi (2026-12-24) testleri: `test_cevap_hatti.TestH9RetVeAtif`
(`test_native_atifsiz_cevap_uyari_alir`, `test_native_K1_atifli_uyari_yok`, `test_native_G1_atifli_uyari_yok`,
`test_ret_cevabinda_atif_uyarisi_yok`, `test_hata_llm_de_atif_uyarisi_yok`,
`test_native_kaynaklarda_yok_demek_dogru_olmaz_native`, `test_native_bu_bilgi_kaynaklarda_bulunmamaktadir_ret`,
`test_native_kaynaklarda_yok_denemez_native`), `test_cevap_hatti.TestAtifsizUyariCliEval` (run_one + eval tablosu) ve
`test_ret_kalite.TestRetBaglamDuyarli` (karşıtlık bağlamı, atıflı açıklama, atıflı dürüst ret, geçersiz atıf).

`test_ret_kalite.TestAskHibritRED` ve `test_esik_kalibrasyon.TestAskHibritEsik` eski LightRAG dalını
`ask_hibrit(..., motor="lightrag")` ile sınar; varsayılan (graphrag) davranışı `test_cevap_hatti.py` sınar.

## Sınırlar

- Sorgu çevirisi LLM'e bağlıdır; sağlayıcı yavaş/hatalıysa çeviri atlanır ve yalnız vektör + orijinal
  sorgu tokenlarıyla lexical arama yapılır (Türkçe sorgu İngilizce metinlerde zayıf eşleşebilir).
- Graf komşusu kartlar yalnız `cards.jsonl` / `graph_edges_clean.jsonl` varsa çalışır; kart adı ile soru
  terimi birebir/kelime örtüşmesi aranır (ek anlam eşlemesi yok). Kart indeksi ilk çağrıda `cards.jsonl`
  taranarak kurulur (~60 MB dosyada ~1-2 sn), sonra mtime değişene kadar bellekte kalır.
- Lexical arama `index/lexical.sqlite` güncel değilse `lexical_indeks.kur` ile yeniden kurmayı dener;
  bu birkaç saniye sürebilir (hata olursa lexical adımı sessizce atlanır, vektörle devam edilir).
- İkinci turda havuzdaki düşük skorlu vektör adayı da `top_k` içinde kalırsa prompt'a K bloğu olarak
  girebilir ve kaynak listesinde görünür (prompt'a giren kaynak = kaynak listesi ilkesi). Eşik yalnız
  en iyi skora uygulanır (1. tur ile aynı kural).
- Reranker hatası ikinci turda güvenli ret ile sonuçlanır (lexical adaylar skorsuz kalır).
- Cevap önbelleği anahtarı prompt hash'idir; model sürümü anahtarda yoktur.
- `kimlikler.json` yoksa hiçbir eser dışlanmaz (geriye uyumluluk); filtre yalnız dosya varsa çalışır.
- Atıf denetimi `[K#]` / `[G#]` biçimini tanır; başka biçimdeki (örn. `[1]`, `(K1)`) atıflar denetlenmez
  (bu yüzden `(K1)` kullanan bir native cevap "kaynak atfı yok" uyarısı alır — `[K1]` biçimi zorunludur).
- Ret denetimi cevabın ilk 500 karakterindedir; cevabın ortasında/sonunda geçen "yok" ifadeleri ret sayılmaz.
  Karşıtlık bağlamı yalnız ret ifadesinden sonraki ilk cümlede (≤80+40 kar) aranır; çok sonra gelen
  "yanlış" gibi sözcükler karşıtlık sayılmaz. Geçerli atıflı ama baş hükmü "Kaynaklarda yok" olan bir cevap
  (dürüst ret) `KOVAN-ret` kalır — bu bilinçli karardır (gerçek ret cevapları atıflı olabilir).
- Atıfsız native cevap `gecerli=false` ve uyarılıdır; `motor` yine `KOVAN-native`dir, `gecersiz_atif` boştur.
  `sinav_eval.ret_mi` `ret` alanını otorite kullanır; bu değişiklik `ret` alanını değiştirmez (atıfsız native
  cevap ret sayılmaz).
- Değiştirilmeyen dosyalar: `lexical_indeks.py`, `space_pack.py`, `build_vector_index.py`, `graf_norm.py`,
  `kovan_panel.py`, `requirements.txt`, mevcut README/docs (Ajan 4/5 sahipliğinde).
  Şablonlar (`templates/config.template.yaml`, `.env.example`) yalnız etkisiz anahtarlar ve kullanıcı adı
  için güncellendi. `kur_kovan.py`'nin `.env.example` içindeki `SENTENCE_TRANSFORMERS_HOME` uyarısı
  (regex) artık tetiklenmez ama zararsızdır (Ajan 5'in dosyasına dokunulmadı).

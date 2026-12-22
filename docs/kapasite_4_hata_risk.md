# KOVAN Kapasite Analizi — 4/5: HATALAR, RİSKLER, KALİTE AÇIKLARI (kod + veri denetimi)

Tarih: 2026-12-22 öğleden sonra · Kapsam: `knowledge_space/runtime/scripts/*.py` (35 script), `tests/*.py` (14 dosya),
gerçek space `D:\kovan\spaces\aero-control` (salt okunur ölçümler). git HEAD `9bb9144`, çalışma ağacı bu rapor dışında temiz.
Yöntem: tam statik kod okuması + salt-okunur veri ölçüm scriptleri (geçici dizin `Temp\ivmex\k5_4\`), `-m unittest discover`
(227 test, 31,6 sn, **OK**). GPU/model/LLM çağrılmadı; gerçek space'e yazılmadı. Bu raporun dışında hiçbir dosya değiştirilmedi.

> **Kullanıcı sorusuna kısa cevap:** Hayır. Sistem 72 kitaplık korpusta uçtan uca çalışıyor; ancak "her çeşit kodu/repoyu/dosyayı
> her zerresine kadar işleyip uzayı genişletme" iddiasını şu an 5 somut duvar engelliyor:
> (1) **chunk metinleri 500 karakterde kırpıldığı için korpusun %77,4'ü** arama/rerank/cevap/gezgin tarafından hiç görülmüyor;
> (2) **indeks resume'u yalnız dosya varlığına baktığı için yeniden dönüştürülen kitap (naval) sonsuza dek eski vektörde kalır**;
> (3) **öğütücü `kanit_sayfa`/`kart_sayfa` aşamalarını koşmuyor**, graf değişince sayfa eşlemeleri sessizce yanlışa döner;
> (4) **`marker_runner` bayat/kısmi md'yi "bitti" sayıyor ve büyük taranmış PDF'leri RAM guard + 1 saatlik timeout ile hiç OCR edemiyor**;
> (5) **kart kapısı yeniden dönüştürülen kitabı tetiklemiyor; `build_fact_cards --limit` ve önce-jsonl-sonra-npy yazımı kart↔vektör hizasını bozabiliyor.**
> Ayrıca veri kalitesinde: 19.052 yetim varlık (%16,8), 42 kenar tipi (309'u ontology dışı), 2 placeholder varlık, 9.575 eşleşmeyen kanıt,
> 474 mükerrer kart, 1.313 bayat state anahtarı, 1.070/1.027 güncel olmayan chunk hash'li graf kaydı ölçüldü.

---

## 1. En önemli 15 bulgu (önem sırasına göre)

| # | Önem | Bulgu | Kanıt (kısa) |
|---|---|---|---|
| 1 | **Kritik** | `_all.meta.jsonl` metni `t[:500]` ile kırpılıyor; `ask_kovan` rerank+cevap ve `space_explore search/read` yalnız bu 500 karakteri kullanıyor → **korpusun ~%77,4'ü görünmez** | `build_vector_index.py:93`; 23.616 chunk'ın **23.458'i (%99,3) tam 500 kar**; meta toplam 11,77M kar vs cleaned sayfa metni 52,08M kar = **%22,6**; `read flight-dynamics-principles 174` 500 kar döndü (gerçek sayfa 1.666 kar) |
| 2 | **Kritik** | Vektör resume yalnız `npy`+`meta` varlığına bakıyor (mtime/içerik yok): naval'ın yeni 420 sayfalık md'si **hiçbir zaman yeniden indekslenmez**; eski 21 chunk kalır | `build_vector_index.py:78-81`; naval md 420 işaret/936.562 kar (12:19) vs per-book meta 21 satır (eski md 42 s.), indeks 2026-12-21 15:17; 7 kitapta daha md>indeks ama içerik %100 aynı (yalnız mtime) |
| 3 | **Kritik** | Öğütücü `STAGES` içinde `kanit_sayfa.py`/`kart_sayfa.py` yok; graf/kart her değiştiğinde `edge_pages.tsv`/`cards.pages.tsv` bayat kalır. `edge_idx` fiziksel satır sırası olduğundan bayat TSV **sessizce yanlış sayfa** gösterir | `kovan_grind.py:779-788`; `kanit_sayfa.py:184`; `kart_sayfa.py:127`; `space_explore.py:725`; README hızlı başlangıçta elle koşuluyor (L119-120), docs/grinder.md hiç söz etmiyor |
| 4 | **Kritik** | `marker_runner.done()` herhangi bir >0 bayt md'yi "bitti" sayar (bayat/kısmi OCR kabulü); `_log_ok` CSV şema kayması yüzünden ölü + `"ok" in status` `"cikti-yok"` ile yanlış eşleşir | `marker_runner.py:50-75`; başlık `file,pages,minutes,status` (4 kolon) ama yeni satırlar 3 kolon → DictReader'da **113/114 satırda `status=None`**; örnek: `...,0.0,native-ok (...)` |
| 5 | **Kritik** | Taranmış PDF OCR'ı öğütücüyle büyük belgede çalışamaz: `KOVAN_RAM_LIMIT_GB=4` iken >138 sayfa OCR "limit-yetersiz" atlanır ve **rc=0** → `convert` "tamam" der; `marker_single` timeout=3600 sn, eski naval 42 s. 22,8 dk → 420 s. ~3+ saat | `marker_runner.py:124-136,183-200,204-208`; `kovan_grind.py:681-698`; `marker_run.csv`: `aerodynamics-for-naval-aviators,22.8,marker-ok`; README L100-102; naval ancak elle `marker_dilimli.py` ile üretildi (hiçbir script çağırmıyor) |
| 6 | **Kritik** | Kart kapısı yalnız **yeni kitap adı** veya `cards.npy` yokluğunda rebuild eder; aynı slug ile yeniden dönüştürülen kitap (naval) kartları hiç yenilenmez. `build_fact_cards` `cards.jsonl`'i embedding'den önce yazar; `--limit` cards.jsonl'i kırpar, npy'ye dokunmaz → hiza bozulur, `ask_kovan` boyut doğrulamaz | `kovan_grind.py:731-758`; `build_fact_cards.py:131-153`; `ask_kovan.py:75-78,94-106,116-120`; `test_fact_cards.py:196-207` (limit modu testle "onaylı") |
| 7 | **Kritik/Orta** | `build_vector_index` satır uyumsuzluğunda (`len(met) != E.shape[0]`) meta ve vektörü hizasız ekliyor → sonraki kitapların `meta[i]` eşleşmesi sessizce kayar | `build_vector_index.py:97-101` (yorum "satir hizasi korunur" yanlış); `ask_kovan.py:57` bounds kontrolü yok |
| 8 | **Orta** | `batch_extract` state hash-bazlı ve hiç budanmıyor; eski kitap sürümlerinin graf kayıtları append-only dosyalarda kalıyor | `extract_state.json`: **14.937 anahtar**, güncel chunk **13.871** (bayat **1.313**, todo **247** = yeni naval); entity h 13.730'un **1.070'i**, edge h 13.383'ün **1.027'si** güncel chunk'larda yok; `batch_extract.py:199-201,234` |
| 9 | **Orta** | `MAX_CHARS=2400` sert tavan değil: tek sayfa büyükse chunk sınırsız; `max_seq_length=512` ile sessiz token kırpma | `build_vector_index.py:22,48-56,67,88`; güncel md chunk'ları: 23.969 chunk, medyan 2.049, p90 3.253, **%30,4 >2400**, max **96.038 kar** (computer-controlled-systems s.321), 19 chunk >8.000 kar |
| 10 | **Orta** | `_all` tekilleştirmesi 500-kar ön eke göre: 12 chunk düştü; aynı 500 önekli ama farklı kuyruklu sayfalar kaybolabilir | `build_vector_index.py:72,102-113`; per-book toplam 23.628 → `_all` 23.616; computer-controlled-systems 604→595 (9 kopya "Open Access This chapter is licensed..." öneki), atmospheric 388→387, missile 566→564 |
| 11 | **Orta** | Graf tip kirliliği: `canonical_type` (varlık kanonikleştirici) **kenar tiplerine de** uygulanıyor; ontology doğrulaması yok; 2 placeholder varlık kart olmuş | `graf_norm.py:32-47,86,97`; kenar tipleri **42** (ontology 6), ontology dışı **309 kayıt (%0,35)**; `OLGU_KOSUL 16, KONTROL_YONTEMI 13, KAYNAK_KISI 8, OLCU_BIRIM 7` entity tipi kenarlarda; `Lugosi` (BELGE_KOSUL_YEDEK), `Grman` (KOSULLAR_YOK) |
| 12 | **Orta** | Sayfa işareti boşlukları + `p1=no-1`/`pages[-1]` hataları; naval'ın eski `_meta.json`'u yeni md ile eşleştiriliyor (TOC max s.39, md 420 s.) | `fiber-reinforced-composites-mallick`: 595 işaret / max 615 (**20 eksik**); `optimal-estimation-frank-lewis`: 263 / max 372 (**109 eksik**); `build_vector_index.py:49,56`; `space_pack.py:78-84,432-438`; toc naval 32 satır (eski meta 2026-12-18) |
| 13 | **Orta** | Kartlar `name.lower()` ile gruplanıyor, `entity_index`/`cards.pages`/`space_explore` `fold` kullanıyor → Türkçe diakritik varyantları ayrı kart: 474 mükerrer kart; kartların %16,9'u `deg=0` | `build_fact_cards.py:59`; `space_pack.py:231`; `kart_sayfa.py:118`; 113.588 kart vs **113.114** tekil fold; 465 grupta 474 fazla kart (`Uçak` 359 deg + `Ucak` 32 deg; 109 grupta tip bile farklı); deg 0: **19.187** |
| 14 | **Orta** | `kovan_llm.ask` poll döngüsü tüm istisnaları yutup 600 sn bekliyor; retry ile batch başına ~20 dk; `_try_discover` süreç başına tek sefer; model seçilmediği için graf farklı harness modellerinin karışımı | `kovan_llm.py:172-178,128-130`; `batch_extract.py:155-162`; `docs/api_kesif.md`/`kovan_llm.py:11-13` (GLM→DeepSeek geçişi); 2.318 çok tipli ad, 42 kenar tipi bunun izi olabilir |
| 15 | **Orta/Düşük** | Doküman-eşik tutarsızlıkları: README 0.15 vs 0.12; ikinci petek dokümanı 0.15 vs kalibrasyon 0.03; `13.639` chunk vs güncel 13.871/state 14.937; `faz1_kabul_30` kendi içinde 0.12 vs 0.15; `sistem_durumu.py` sabit "GLM-5.3-Flash OK" | README L30-31 vs L43/L202; `docs/ikinci_petek_eval.md` L159,196,211 vs `spaces/makine-ogrenmesi/outputs/logs/esik_kalibrasyon.json` (`onerilen_esik 0.03`, aralık `[0.0034, 0.1847]`); `docs/faz1_kabul_30.md` L3/L6 vs L55; `sistem_durumu.py:57-62` |

Ek Orta bulgular (özet tabloya sığmayanlar): `metin_donustur` docx sınırlılıkları (§2.2), `korpus_zemin` fail-dangerous (§2.4),
LightRAG 233,9 MB çöp/kopya doküman (§3.6), `space_explore card/entity` her sorguda 58/24 MB dosyayı okuyup fold etmesi (§2.8),
`esik_kalibrasyon` döngüsel gruplama + `[0.02,0.50]` dışı öneriyi sessizce reddetme (§2.10), `kovan_paths` import RAM bekçisi (§2.11),
`marker_dilimli` `--devam` doğrulamasızlığı ve eksik sayfa uyarısının rc'yi etkilememesi (§2.3), test boşlukları (§6).

---

## 2. Kod düzeyi bulgular (script script)

### 2.1 `build_vector_index.py`
- **L93 `"text": t[:500]`**: meta metni 500 karaktere kırpılıyor. Etki yalnız görüntüleme değil: `ask_kovan.retrieve` reranker'a ve LLM'e
  `meta[i]["text"]` veriyor (`ask_kovan.py:57,124`), `retrieve_cards` kart okumuyor ama chunk rerank'ı 500'lük; `space_explore search`
  BM25'i 500'lük metin üzerinde (`space_explore.py:483`), `read` 500'lüğü basıyor (`space_explore.py:836`). Ölçüm: 23.616 chunk'ın
  23.458'i (`%99,3`) tam 500; ort 498,5; 450-499: 19; <50: 10; ≤2: 1. Metin kapsamı 11,77M / 52,08M = **%22,6**; 27.407 sayfanın
  25.200'ü (%91,9) 500 karakterden uzun. Öneri: meta'ya tam chunk (veya en az 2.400) koy; `read` doğrudan `cleaned/<kitap>/<kitap>.md`
  sayfasını okusun; `ask_kovan`/`space_explore` için ayrı "snippet" alanı tut.
- **L78-81 resume**: yalnız `npy.exists() and met.exists()`. İçerik/mtime kontrolü yok → naval gibi yeniden dönüştürülen kitap
  `ATLA (hazir)` alır. 8 kitapta `md.mtime > indeks.mtime + 1 sn`; 7'sinde içerik %100 aynı (mtime benzeri zararsız), naval'da
  ortaklık **%0** (362 güncel chunk vs 21 indeks chunk). Öneri: per-book meta'ya md sha256/mtime yaz, farklıysa yeniden üret.
- **L44-59 `chunk_book`**: `MAX_CHARS` yalnız toplama sırasında uygulanıyor; tek sayfa > MAX_CHARS ise yalnız başına dev chunk olur
  (30,4% >2400; p99 4.774; max 96.038). `p1 = no - 1` (L49) ve `pages[-1][0]` (L56) boş sayfaları/işaret boşluklarını yok saymıyor:
  fiber/optimal-estimation'da işaret atlamaları nedeniyle aralıklar var olmayan sayfaları içerebilir. `max_seq_length=512` sessiz kırpma.
  Öneri: uzun sayfaları cümle/paragraf sınırından böl (≤~1.500 kar), `p1`'i gerçek son dolu sayfadan al.
- **L97-101 uyumsuzluk dalı**: `all_meta.extend(met_lines); all_emb.append(E)` — satır sayıları farklıysa hiza korunmaz; sonraki
  kitapların meta'sı vektör satırlarından kayar. Öneri: uyumsuz kitabı yeniden üret veya hatayla dur; her zaman `len(E)==len(meta)` doğrula.
- **L72,102-113 dedupe**: 500 karakterlik önek üzerinden; 12 chunk düştü (bilinen "Open Access" lisans sayfası 10 kopya → 1).
  Aynı ilk 500'e sahip farklı kuyruklu sayfalar sessizce elenebilir. Öneri: tam metin hash'i ile tekilleştir.
- **L121-127**: altın soru xtra guard'ı `_ids` ile doğru; `_all.meta.jsonl` sonunda `\n` yok (L117) — `count_lines` tolere ediyor, dış araçlar etmez.
  Öneri notu: `_all.meta.jsonl` `"\n".join(...)` yerine satır sonlu yazılsın.

### 2.2 `metin_donustur.py`
- **Slug (L47-53,189-196)**: `kullanilan` + `pdf_sluglari` korunuyor; ancak mevcut `cleaned/` klasörleri taranmıyor. Raw'dan kaldırılmış
  eski bir md kaynağıyla aynı slug'a sahip yeni dosya eski `cleaned/<slug>/<slug>.md`'yi mtime kıyası tutarsa atlar, tutmazsa ezer.
- **DOCX (L91-183)**: yalnız `word/document.xml` okunuyor → üstbilgi/altbilgi, dipnot/sonnot, yorumlar, metin kutuları (`w:txbxContent`),
  resimler yok. `_p_text` `p.iter()` ile tüm `w:t`'yi alıyor → **izlenen değişikliklerdeki silinmiş metin (`w:del`) de girer**. `_hucre_metni`
  yalnız `w:tc`'nin doğrudan `w:p` çocuklarını alır → hücre içi iç içe tablo metni kaybolur. Tüm docx tek sayfa `<!-- s.1 -->` olduğundan
  sayfa atfı imkânsız. `w:sdt` sarmalı açılıyor (L131) — doğru; tablo satırları "hücre | hücre" aktarılıyor — iyi.
- **Kodlama (L56-65)**: UTF-8→cp1254→replace. UTF-16 (BOM'lu) `.txt` cp1254 ile mojibake olur (NUL'lu çöp) — UTF-16 tespiti yok.
- **Form-feed (L68-76)**: iyi; sondaki boş sayfaları atıyor. **Resume (L262-263)**: `md.mtime >= src.mtime` — tarihi korunmuş kopyalamada
  eski md'yi "güncel" sayabilir. **Çıkış kodu (L14-15,296-312)**: bozuk dosyalar `hatali` sayılsa da dönüş 0 → `kovan_grind` `convert`'i
  "tamam" sayar (marker_runner ile aynı maskeleme). CSV log (`outputs/logs/metin_donustur.csv`) sınırsız büyür, kilit yok (grinder kilidi var).

### 2.3 `marker_runner.py` + `marker_dilimli.py`
- **`done()` (L64-75)**: md >0 bayt VEYA log'da "ok" → biter. Kısmi/zaman aşımında kalan md, eski sürüm md, eski log kaydı kabul edilir;
  sayfa işareti tamlığı (ör. beklenen sayfa sayısı) kontrol edilmez. `--redo` yalnız tek slug ve elle.
- **`_log_ok` (L50-62) + CSV şeması**: dosya başlığı `file,pages,minutes,status` (eski 4 kolon), kod yeni dosyayı `file,minutes,status` ile
  açar (L162) ve 3 kolon yazar (L219). Mevcut dosyada 113 satır 3 kolon, 1 satır 4 kolon → `csv.DictReader` 113/114 satırda `status=None`
  verir; ayrıca `"ok" in status.lower()` ifadesi `"cikti-yok rc=1"` içindeki `ok` ile de eşleşir (potansiyel yanlış "bitti").
- **RAM guard (L124-136,183-200)**: `1.5 + 0.018×sayfa` GB formülü naval 420 s. → 9,1 GB (ölçülen 7-9 GB ile uyumlu). `limit = kp.ram_limit_gb()`
  varsa (README L100: `.env`'de 4) `gerek > limit` → `limit-yetersiz`; 4 GB'da eşik **~139 sayfa**: 420 s. naval da, >138 s. her taranmış PDF
  kalıcı atlanır. `_sayfa_sayisi` başarısız olursa 0 → gerekli 1,5 GB (guard yanlış güvenli); `_bos_ram_gb()` None dönerse guard fail-open.
  Atlamalar status'a yazılıp rc=0 döner → `kovan_grind` convert OK.
- **`native_quality` (L94-100)**: yalnız ilk 15 sayfa ortalaması ≥600 ise tüm PDF native sayılır → ilk 15'i metinli, gerisi taranmış PDF'lerde
  taranmış sayfalar boş md'ye düşer. `subprocess.run(... timeout=3600)` (L207): eski 42 sayfa naval `marker_single` 22,8 dk sürmüş
  (`marker_run.csv`); 420 sayfa tek çağrı ~3+ saat > 1 saat → timeout → kısmi md → `done()` kabul eder. `native_extract` (L142-149) atomik değil.
- **`marker_dilimli.py`**: RAM planı/formül (L293-331), sayfa ayırıcı ayrıştırma (L129-148), `dilim_md_birlestir` (L229-290) iyi kurgulanmış ve
  38 testle korunuyor. Riskler: `--devam` (L669-683) kayıtlı dilim md'sini PDF/parametre hash'i doğrulamadan kullanır; `_blok_ekle` (L219-223)
  üst üste binen dilimlerde aynı sayfanın metnini **iki kez birleştirir** (dedupe yok); sayfa ayırıcısı gelmezse (L271-276) dilim tek sayfaya
  çöker, yalnız `EKSIK SAYFA` loglanır, **çıkış kodu 0 kalır** (rc yalnız kalıcı başarısız dilime bağlı, L790); `--ilk-sayfa>0` ile `eksik_sayfalar`
  yalnız o aralığı denetler. Önemli: **`marker_dilimli.py` hiçbir orkestratör tarafından çağrılmıyor** (yalnız test ve doküman).

### 2.4 `korpus_zemin.py` + `verify_corpus.py`
- **`korpus_zemin.py:17-39`**: docstring "3 motor (pypdf/pdfium/pymupdf)" diyor, kod yalnız pdfium+pymupdf deniyor. İkisi de import edilemezse
  `pages_of` her PDF için -1 döner ve **L49-55 tüm raw PDF'leri `rejected/drm`'e taşır** (fail-dangerous). `shutil.move` aynı adlı hedefi sessizce ezer.
  CSV atomik yazılmıyor (L60). Öneri: en az bir motor yoksa çalışmayı hata koduyla durdur.

### 2.5 `kovan_grind.py`
- **Aşama listesi (L38,779-788)**: `intake, verify, convert, vector, graph, norm, cards, pack, status` — `kanit_sayfa`, `kart_sayfa` yok (bulgu #3).
- **`stage_convert` (L673-698)**: iki alt script de hataları rc=0 ile "yutar" (`marker_runner` atlama/`metin_donustur` hatalı dosya); bu yüzden
  convert yalnız gerçek çökmede HATA verir. `r_txt` no-op'ta 0 döner. **Hata izolasyonu** diğer aşamalarda iyi (L836-854).
- **`stage_vector`/`stage_graph` (L701-715)**: vector başarısızsa graph atlanır (iyi). `--skip-vector` `_skip` ok=True döndürdüğünden graph eski
  vektörle koşar (bilinçli olabilir, not edilmeli). `stage_cards` (L718-769): yeniden üretim tetikleyicisi yalnız `cards.npy yok` / `cards.jsonl yok` /
  baseline None (o zaman `newest_md > npy.mtime+1`) / `set(current)-set(baseline)` boş değil. → **içeriği değişen mevcut kitap rebuild etmez**;
  baseline varsa ve yeni kitap yoksa md mtime kontrolü hiç çalışmaz. Ayrıca `cleaned`'dan kitap silinirse baseline'daki eski ad kalır (zararsız).
- **Kilit (L210-261)**: `O_CREAT|O_EXCL` iyi; `os.open` ile içerik yazımı arasında pencere var: yarışan süreç boş dosyayı `{}` okuyup `pid=None`
  → bayat sanıp canlı kilidi silebilir (nadir, Düşük). `release_lock` yalnız kendi pid'ine aitse siler (iyi).
- **Diğer**: `status` aşaması süreyi 0,0 raporlar (L822-826, kozmetik); `--stage-timeout` negatif doğrulanmıyor; intake `known_hashes` yalnız raw
  üst düzeyini tarar (rejected/kopyalar taranmaz — tekrar düşürülen reddedilmiş dosya yeniden reddedilir, zararsız); 3 md-kökenli kitabın raw kaynağı
  yok (aynı md tekrar inbox'a düşerse hash bulunamaz ve `raw/`e alınır). `parse_stages` kanonik sırayı zorlar (iyi).

### 2.6 `batch_extract.py`
- **State (L69-109,199-201,234)**: anahtar `sha1(chunk_text)[:12]`; kitap/idx yok. Eski kitap sürümleri state'te kalır (14.937 vs 13.871; 1.313 bayat).
  Aynı 4.000-kar chunk iki kitapta birebir geçse ikincisi `todo` dışı kalır ve `file` alanı ilk kitaba yazılır (şu an birebir kopya yok, 13.871/13.871 tekil).
  State budama/TTL yok. `extract_metrics.csv` başlıksız, append-only, döngüde satır büyür (57 KB, önemsiz).
- **`chunk_file` (L49-53)**: 4000/200 ham karakter penceresi (sayfa işaretleri dahil); boş dosyada `max(len,1)` ile boş metinli 1 chunk üretir.
  `load_chunks` `rglob("*.md")` — `cleaned` altına konacak yabancı .md'ler de kitap sanılır (şu an 72/72 temiz).
- **Kısmi yanıt / rc=2 (L216-248)**: iyi kurgu — başarılı alt küme state'e yazılır, eksikler `eksik-chunk` ile rc=2, sonraki koşuda yalnız eksikler
  denenir. Ancak LLM'in boş `entities/relations` döndüğü chunk "ok" sayılır (kalite kapısı yok); `parse_json` ilk `{`-son `}` arasını alır (prose içinde
  süslü parantez varsa hata → retry); yanıt `index` bool ise (`isinstance(True,int)`) 1 sayılır (önemsiz).
- **Thread güvenliği (L129,210-253)**: dosya yazımları ve state mutasyonu `LOCK` içinde, `jdump` tek `os.write` O_APPEND — **güvenli** (doğrulandı).
  `state_save` her 5 batch'te; çökmede son ≤4 batch kaybolur, yeniden çıkarılır, `graf_norm` tekilleştirir (kabul edilebilir).
- **Retry (L155-162)**: yalnız 1 retry, 2 sn sabit bekleme; `run_batch` istisna dışında `r.get("error")` durumunda retry yapmaz (gateway hatası
  yanıt gövdesiyle dönerse tek denemede kalır). `--workers` doğrulaması yok (negatifte ThreadPoolExecutor patlar; grinder kapıda doğruluyor).

### 2.7 `graf_norm.py`
- **L86 kenar tipine `canonical_type`**: entity kanonikleştirici kenarlara uygulanınca `KONTROL*`, `KAYNAK*`, `OLCU*`, `OLGU*` önekli 44 kenar
  entity tipi adı alıyor; `TYPE_FIX` anahtarları da kenar tiplerinde eşleşebilir. Ontology doğrulaması yok → `Lugosi`/`Grman` gibi 2 uydurma tip
  ve `Aspect (Yön/Fonksiyon)` gibi gürültü varlıkları temizlenmiyor (kartları da üretiliyor). Öneri: kenar ve varlık için ayrı kanonikleştirici +
  `ontology.yaml` üyelik filtresi.
- **L70-82 varlık tekilleştirme**: `(nm.lower(), type)` — `lower()` Türkçe diakritikleri katlamaz (`Uçak`≠`Ucak`), `space_pack`/`kart_sayfa` `fold` kullanır
  → katmanlar arası ad sayısı farkı (113.114 tekil fold; grafta 2.318 adda birden çok tip). Öneri: tek `fold` fonksiyonu ortak modül.
- **L84-96 kenar tekilleştirme**: `(from.lower(), to.lower(), type)` — aynı üçlü için sonraki kanıtlar atılıyor (2.325 kayıt düştü; bazıları farklı
  kanıtlı gerçek tekrarlar olabilir). `NAME_DROP`, `len(nm)<2`, self-loop (14) eleme iyi. Bozuk satır: 534 varlık + 358 kenar satırı (jsonl içinde
  `'işi"}'`, `'lenir"}'` gibi **satır sonu artıkları** — eski çok süreçli/yarışlı append'lerin izi; `graf_norm` uyarı basıp atlıyor).
- **Yazım (L97-100)**: düz `open(...,"w")` — atomik değil; yarıda kesilirse clean graf bozulur. `build_fact_cards.load_jsonl` bozuk satırı tolere eder
  ama graph sessizce eksilir. Öneri: tmp+replace.

### 2.8 `build_fact_cards.py`
- **L59 `k = nm.lower()`**: Türkçe diakritik varyantları bölüyor (474 mükerrer kart / 465 grup; 109 grupta tip farkı). `space_pack.entity_index` ve
  `kart_sayfa` `fold` → aynı ad bir yerde 1, diğer yerde 2 satır.
- **L84-107 metin**: `descs[:2]`, 260 kar (kelime ortasından kesebilir); `books` ilk 3 kitap; `deg=len(adj[k])` (lower anahtarlı). 146 kart <80 kar;
  `deg=0` 19.187 kart (bilgi değeri düşük ama kapsama tam). `cards.pages.tsv` kapsaması %76,8 (87.211/113.588).
- **L131-141 `--limit`**: `cards.jsonl` ilk N kartla **ezilir**, embedding atlanır, `cards.npy` eski haliyle kalır (veya yoksa hiç oluşmaz) → üretim
  space'inde "hızlı test" için koşulursa `cards.jsonl` N satır / `cards.npy` 113.588 satır; `ask_kovan.retrieve_cards` `meta[i]` IndexError'ını
  `answer` içindeki `except` yutar → **kart desteği sessizce kapanır**. Test (L196-207) bu davranışı doğruluyor; öneri: `--limit` çıktıyı farklı dosyaya yazsın.
- **L136-153 yazım sırası**: önce `cards.jsonl`, sonra model+encode+`cards.npy`. OOM/kesinti/GPU hatasında hiza bozulur; hiçbir tüketici satır sayısı
  eşitliğini kontrol etmez (`ask_kovan.py:75-78`). Öneri: npy'yi tmp'e yaz, ikisini birlikte atomik değiştir; `ask_kovan` yüklemede `len(meta)==E.shape[0]`
  değilse hata ver. float16 kararı olcek_notu'nda gerekçeli (dosya/RAM yarı; CPU'da 12× yavaş ama `ask_kovan` float32'ye blok blok cast ediyor).

### 2.9 `kanit_sayfa.py` / `kart_sayfa.py`
- **Eşleşme yöntemi (`kanit_sayfa.py:36,129-144`)**: kanıtın ilk 10/9/8/7/6 token'lık öneki (en az 6) veya 1-4 token kaydırılmış 8'lik pencere,
  kitap içinde **ilk geçtiği yer**. 6 token kısa ve tekrarlı ifadelerde yanlış sayfaya eşleşebilir (6: 2.816, 8: 6.990 eşleşme); kanıt 6 tokendan
  kısaysa hiç eşleşmez. Tekrarlı başlık kanıtları (`"AFM 52-31 1 July 1972"` 45 kez) hep ilk sayfaya gider. Öneri: eşleşme için kanıtın tamamına
  yakın (≥8-10 token veya LCS) + kitap içi tekil bağlam; en azından 6-token eşleşmeleri "düşük güven" etiketle.
- **edge_idx sıra bağımlılığı (`kanit_sayfa.py:184`, `kart_sayfa.py:127`, `space_explore.py:725`)**: `graph_edges_clean.jsonl`'daki fiziksel satır
  numarası. Graf yeniden üretilince satır sayısı/sırası değişir; `edge_pages.tsv` kendiliğinden güncellenmez. Bu turda elle güncellendiği için
  tutarlı (edge_pages 10:59:39 > edges 10:47:43; 87.283 = 87.283; max idx 87.282; sayfa > md max sayfa: 0). Ama boru hattında garanti yok → **Kritik #3**.
  Öneri: TSV başlığına `edges_sha256`/kenar sayısı yaz; `kart_sayfa` ve `space_explore` uyuşmazlıkta uyarıp sayfayı göstermesin.
- **Ölçüm**: 87.283 kenar; eşleşen 77.708 (%89,03); sayfasız-eşleşen 0; eşleşmeyen 9.575 (%10,97). En kötü: aircraft-flight-dynamics-and-control
  413/1.265 (**%32,6**), adaptive-control %65,1, nonlinear-systems %66,0. Bu kitabın md'si eski OCR gürültüsü (`"DLTMtFM0TTI"`); eşleşmeyen kanıtlar
  temiz makale başlıkları (`"NASA's Program on Icing Research..."`) → kanıtların bir kısmı kaynak metinde birebir yok (LLM'in referans listesinden
  veya özetleme/uydurma). 9.575 eşleşmeyenin 642'sinde kanıt <30 kar. `cards.pages.tsv` 87.846 satır; 87.211 kart (%76,8) fold ile eşleşiyor.

### 2.10 `space_pack.py`
- **`extract_toc` (L303-348)**: sayfa işaretli md'lerde `page is not None` olan tüm H1'ler "kod/OCR artığı" sayılıp atılıyor (L343-345). 261 H1'in
  çoğu gerçekten kod artığı (`# define N 3`, `# weight of 165`) ama naval'ın gerçek bölüm H1'leri (`# **BASIC AERODYNAMICS**`, `# HIGH SPEED
  AERODYNAMICS`, `# APPLICATION OF AERODYNAMICS...`) ve intro-uav'ın `# Contents`, `# Part Five` başlıkları da düşüyor. Sonuç: 1.545 H2 + 54 H3
  varken toc 1.556 satır ve **5/72 kitapta** çok satırlı (fiber 602, optimal-estimation 498, intro-uav 355, naval 32, kalman 2). 5 kitapta tek sayıda
  fence satırı (dengesiz ```) var; o kitaplarda fence sonrası başlıklar yutulabilir.
- **`meta_toc_path`/`scan_toc` (L78-84,432-438)**: `*_meta.json` yaşına bakılmadan kullanılıyor. Naval'da eski `_meta.json` (2026-12-18, 32 TOC satırı,
  max page 39) yeni 420 sayfalık md ile birleştirilmiş → `toc.jsonl`'da naval 32 satır ve **yanlış sayfa numaraları** (md artık 420 s., 116 H2 + 36 H3).
  `space_pack` yeni md'den sonra koşulunca hem meta hem md başlıkları karışacak (eski meta sayfaları korunur). Öneri: meta mtime < md mtime ise meta TOC'u at.
- **Diğer**: `has_raw_pdf` yalnız `raw/<slug>.pdf` (3 md-kökenli kitabın raw kaynağı hiç yok — "ham PDF'i olmayan 3 kitap" notu teknik olarak doğru ama
  "3 md-kökenli" olduğu notta yazmıyor; manifest notu "sources/raw: 69 PDF" diyor, gerçek 87); `write_text` atomik değil (L866-867); sayımlar
  `_all.meta.jsonl` ve clean graf/jsonl satır sayıları (gerçek: 72/23.616/116.171/87.283/113.588 — manifest 11:12 ile uyumlu); determinizm iyi
  (`generated_at` dışında). `scan_graph` derecesi fold ile entity_index ile %100 uyumlu (1 kayıt hariç).

### 2.11 `space_explore.py`
- **`search` (L452-532)**: yalnız `_all.meta` 500-kar metni üzerinde BM25 → korpusun %77,4'ü aranamaz. Tokenizasyon `[^\W_]+` + fold: Türkçe ekler
  ("uçak" ↔ "uçağın"→"ucagin"), camelCase, İngilizce çoğul/ek yok → Türkçe sorgularda düşük geri çağırma. `make_context` konum eşlemesi fold uzunluğu
  farkını oransal yaklaşımla düzeltiyor (küçük kayma olabilir). Alaka: `--k` iyi, 421 eşleşme 0,68 sn.
- **`read` (L774-840)**: `r["text"]` = 500-kar meta → "sayfanın tam metni" değil (belge başlığı ve kılavuz yanlış). İşaret boşluğu olan sayfalar
  (fiber 20, optimal-estimation 109) ve henüz indekste olmayan yeni naval sayfaları "bulunamadı" döner; `p0=0` kitaplarda sayfa atfı yok mesajı (şu an 0 kitap).
- **`card`/`entity` (L592-768)**: her çağrıda `cards.jsonl` (58,0 MB) / `graph_entities_clean.jsonl` (23,4 MB) + `graph_edges_clean.jsonl` (25,6 MB)
  baştan okunup `fold` ediliyor (raw + folded kopya ~2× bellek, sorgu başına ~0,2-0,5 sn); ajan döngüsünde sık çağrılırsa israf. Substring eşleşme
  (`needle in fn`) kısa adlarda çok sonuç verir (en iyi 3/6/10 kırpılıyor). `entity` edge_pages bayatsa yanlış sayfa (bak §2.9).
- **`--max-tokens` (L98-117)**: karakter/4 tahmini; kırpma satır ortasında "…[kırpıldı]" bırakabilir; 1 token bile limiti aşan çıktıda yalnız `[kırpıldı]`
  kalabilir (kozmetik). `card/entity` çıktısı 1200 token varsayılanıyla genelde ilk sonuçları gösterir.

### 2.12 `ask_kovan.py` / `hybrid_ask.py` / `esik_kalibrasyon.py`
- **`ask_kovan.retrieve` (L48-61)**: her çağrıda `_all.npy` (92,3 MB float32) tam yüklenir ve 23.616 satırlık meta JSON'u yeniden parse edilir
  (30 soruluk eval'de 30 kez; GC'ye rağmen tepe WS 4,08 GB — `docs/ram_analizi.md:164`). Öneri: modül düzeyinde tembel önbellek (veya mmap).
  `len(meta) != E.shape[0]` kontrolü yok. Rerank+cevap 500-kar metinle (bulgu #1).
- **`retrieve_cards` (L94-106)**: eşik `0.05` sabit, kalibre edilmemiş (chunk eşiği 0.12 kalibre; kart rerank skoru ayrı dağılım). `_cards_data` tüm
  `cards.jsonl`'i dict listesi olarak tutar (113.588 dict ≈ 58 MB ham JSON → yüzlerce MB RSS); `_card_sims` blok blok float32 matmul (iyi).
  `answer` (L112-144) LLM `error` alanını yok sayar (`timeout` → boş metin); kartlar `except: cards=[]` ile sessiz kapanır; persona okunur (iyi).
- **`hybrid_ask` (L32,49-83,112-170,228-258)**: eşik çözümleme doğru (`env > kalibrasyon json > 0.15`); kalibrasyon yoksa/aralık dışıysa 0.15.
  `kalibrasyon_esigi` `[0.02,0.50]` dışındaki öneriyi sessizce reddeder → dosyada 0.01 yazsa bile 0.15'e düşülür (tutarsızlık, uyarı yok).
  LightRAG fallback tek retry (2 sn); `lightrag_cevap` her çağrıda `build_rag` ile depoyu açar (ağır). RED imza regex'i normalize metnin ilk 500
  karakterinde `"bilgi yok"`, `"veri yoktur"`, `"veremem"`, `"içermez"` gibi ifadeleri yakalar: doğru cevabın ilk cümlesinde "kaynaklarda X
  hakkında bilgi yoktur; ancak..." geçerse **yanlış RED** olur (testler yalnız bilinen iyi/ret metinlerini kapsıyor). Öneri: RED'i yalnız cevabın
  ilk ~120 karı + "sayfa/kaynak yok" gibi net kalıplarla sınırla veya ikinci bir doğrulama ekle.
- **`esik_kalibrasyon`**: `oneri_hesapla`/`siniflandir` saf ve testli (21 test). `onceki_motorlar` (L255-273) in-domain gruplamayı önceki
  `hibrit_eval.md` tablosundan alır; yeni eşikle eval yeniden koşulup dosya güncellenince sonraki kalibrasyonun gruplaması **döngüsel** değişir
  (ör. 0.03'te native'e dönen ac002 bir sonraki kalibrasyonda "native_beklenen" sayılır). Öneri: altın grubu sabit etiketle (eval tablosundan değil).
  `sonuc_uret` JSON yazımı atomik değil; `--queries` modu in-domain boş → "HESAPLANAMADI" (beklenen).

### 2.13 `kovan_llm.py`
- **Keşif (L119-143)**: 401/403 veya bağlantı hatasında `service.json` adayları denenir, `GET /api/session` probe, başarıda `(base,user,pw)` güncellenir.
  `_discover_done` **süreç başına bir kez**; ilk keşif başarısızsa (servis henüz kalkmamışsa) uzun koşu boyunca bir daha denenmez. `KovanLLM()`
  her `ask_kovan.answer` çağrısında yeni örnek → keşif sıfırlanır (iyi/kötü karışık).
- **Poll (L167-199)**: yanıt yoksa 0,5 sn'de bir `GET .../message`; `except Exception: continue` tüm hataları (401, 404, 500 dahil) yutar ve
  `poll_timeout=600` sn sonuna kadar bekler. `batch_extract` bunu 2 denemeyle çağırır → bozuk oturumda batch başına ~20 dk; 12 worker ile
  aşama 3 saat timeout'una takılabilir. Öneri: ardışık hata sayacı (ör. 5 hata → erken çık), `_discover_done`'ı başarısızlıkta sıfırla/belirli aralıkla yenile.
- **Akış**: `new_session` her `ask`'te yeni oturum açar, oturum silinmez (binlerce batch'te harness'ta birikir); model seçilmez (harness varsayılanı
  değişince graf farklı model çıktıları karışır — GLM→DeepSeek geçişi dokümante). `ask_many` bağımsız; `_raw` HTTP 500'de `HTTPError` fırlatır (retry yok).

### 2.14 `kovan_paths.py`
- **`_ram_otomatik_baslat` (L550-563)**: **import yan etkisi** — `kovan_paths`'ı import eden her script (marker_runner, batch_extract, build_*, ask_kovan,
  hybrid_ask, esik_kalibrasyon, metin_donustur, kovan_grind, test_ram_limit…) limit tanımlıysa (`.env`: 4) daemon thread başlatır; 2 sn'de bir
  RSS > limit ise `gc.collect()` + Windows `EmptyWorkingSet` çağırır. CUDA/büyük encode süreçlerinde stop-the-world GC duraklamaları ve çalışma
  kümesi kırpma (page fault/GPU host bellek gecikmesi) yapabilir; ağır işlerde `KOVAN_RAM_LIMIT_BEKCI=0` env ile kapatılabilir ama `.env`'den okunmuyor.
  `ask_kovan` tepe WS 4,08 GB (limit 4) → eval sırasında sürekli tetiklenir. Öneri: bekçiyi yalnız ağır scriptler açıkça başlatsın; trim aralığı
  daha uzun/opsiyonel olsun.
- **`ram_sert_limit_uygula` (L490-547)**: Job Object + çocuk süreçler de aynı job limitine girer; README/uyarı CUDA'da kullanılmamasını söylüyor (doğru).
- **`resolve_model_dir` (L187-250)**: arama sırası `hub_cache → hf_home → KOVAN_MODEL_DIR`; açıkça verilen `KOVAN_MODEL_DIR` hub cache'te model
  varsa ona yenilir (dokümantasyondaki "ek arama kökü" ile uyumlu ama sürprizli). `refs/main` → en iyi snapshot mantığı sağlam; testli.
- `ram_limit_gb` `.env`'den okur (yoksa ortam); 0/negatif = limitsiz (doğru).

### 2.15 Diğer scriptler (kısa)
- `lightrag_ingest.py`: `llm_func` hata durumunda `""` döner (LightRAG boş çıkarım kaydedebilir); `enable_llm_cache=False` sorgu için; `lightrag_feed`
  `window` tüm aramaları `text.lower()` yapıyor (büyük kitapta maliyet önemsiz); `lightrag` deposu güncel korpusla hiç bağlantılı değil (§3.6).
- `retrieval_smoke.py:73-74`: cache imzası yalnız kitap adları + chunk sayısı → md içeriği aynı sayıda chunk'la değişirse bayat embedding; model
  iki kez yükleniyor (L79, L98).
- `sistem_durumu.py:57-62`: sabit "Embedding OK / Reranker OK / torch 2.7.1+cu126 OK / LLM (GLM-5.3-Flash) OK — 15 paralel" — canlı ölçüm değil,
  model adı güncel değil (genel/deepseek). Rapor üretiyor ama "durum" doğrulamıyor.
- `olcek_bench.py`, `ram_analizi.py`: test kapsamı yok; ikisi de salt-okunur/geçici dizin (olcek_notu §4).

---

## 3. Veri kalitesi ölçümleri (gerçek space `aero-control`, 2026-12-22 öğleden sonra)

### 3.1 Korpus / disk / geçiş durumu
| Kalem | Ölçüm | Not |
|---|---|---|
| `cleaned/` kitap | **72** (72/72 md, 72/72 sayfa işaretli, toplam 27.407 işaret) | 69 PDF-kökenli + 3 md-kökenli (`category-theory-for-the-sciences`, `countering-unmanned-aircraft-systems`, `linear-system-theory-rugh`) |
| `sources/raw` üst düzey | **87 PDF**, 769,0 MB | 18 PDF henüz `cleaned`'da yok (açık iş; hepsi native: 6-37 sayfa, ilk 15 sayfa kalitesi 1.515-4.955 kar/s.) |
| `sources/raw/rejected` | 46 dosya, **1.097,1 MB** (drm: 22 dosya, 625,0 MB) | `sources` toplam **1.866,1 MB** |
| `sources/raw` non-PDF | 0 dosya | 3 md-kökenli kitabın raw kaynağı artık yok |
| `cleaned` boyut | 55,9 MB (130 dosya; naval klasöründe 29 eski `_page_*.jpeg` + eski `_meta.json`) | |
| `index` toplam | **749,7 MB** — vector 211,5 · fact_cards 284,7 · **lightrag 233,9** | |
| `outputs` | 116,7 MB (logs 105,5; testler 11,2) | ham graf 29,5+26,2 MB + clean 23,4+25,6 MB |
| **Naval geçiş durumu (bilinen, hata değil)** | md: 420 sayfa, 936.562 kar, 19 boş sayfa, 12:19 → 362 ham chunk; indeks: **21 chunk (42 s., 2026-12-21)**; batch_extract state'te naval için **247 todo**; `_meta.json` 2026-12-18 (eski) | vektör/graf/kart/paket naval'da eski; açık iş listesinde (§4) |

### 3.2 Vektör indeks (`index/vector`)
| Metrik | Değer |
|---|---|
| `_all.npy` | (23.616, 1024) **float32**, 92,3 MB |
| `_all.meta.jsonl` | 23.616 satır, 13,5 MB; per-book toplam **23.628** → 12 kopya `_all`'da düşürülmüş |
| chunk metin uzunluğu | ort **498,5**; **==500: 23.458 (%99,3)**; 450-499: 19; <50: 10; ≤2: **1** (`'/'`, synthesis-of-subsonic-airplane-design s.621-623); >500: 0 (meta kırpma) |
| sayfa alanları | p0=0: **0**; p1=0: 0; p0>p1 veya p0=0&p1>0: 0; p1>sayfa işareti: 0 |
| güncel md'den chunk (chunk_book mantığı) | 23.969 chunk; medyan 2.049, p90 3.253, p99 4.774, **max 96.038**; >2400: **%30,4**; >1800: %65,0; 19 chunk >8.000 |
| md vs per-book indeks | md daha yeni: 8 kitap; 7'sinde içerik %100 aynı (mtime), **naval %0 ortak** (bayat) |
| içerik kapsamı | meta toplam 11,77M kar / sayfa metni 52,08M kar = **%22,6** (görünmeyen %77,4); >500 kar sayfa: 25.200/27.407 (%91,9) |
| sayfa işareti boşlukları | `fiber-reinforced-composites-mallick` 595 işaret / max 615 (**20 eksik**); `optimal-estimation-frank-lewis` 263 / max 372 (**109 eksik**); diğer 70 kitap kesintisiz |

### 3.3 Bilgi grafiği (`graph_*_clean.jsonl`)
| Metrik | Değer |
|---|---|
| ham satır | entities 150.896 (ok 150.362, **bozuk 534**); edges 90.033 (ok 89.675, **bozuk 358**) |
| temiz | **116.171 varlık**, **87.283 ilişki** |
| varlık tipi dağılımı | OLGU_KOSUL 28.462 · KONTROL_YONTEMI 20.063 · OLCU_BIRIM 20.037 · DINAMIK_MOD 17.823 · DONGU_YAPISI 10.837 · KAYNAK_KISI 10.448 · UCUS_ARACI 8.499 · **BELGE_KOSUL_YEDEK 1** (`Lugosi`) · **KOSULLAR_YOK 1** (`Grman`) |
| kenar tipi | **42 tip**; ilk 6 kanonik: KOSULLAR 20.399 · DENETLENIR 15.391 · BELGELER 15.337 · MODELLENER 12.178 · DUYAR 12.146 · ETKILER 11.523; **ontology dışı 309 kayıt (%0,35)**; MODELLENIR 149, BELGELERS 25, entity-tipli kenarlar (OLGU_KOSUL 16, KONTROL_YONTEMI 13, KAYNAK_KISI 8, OLCU_BIRIM 7, UCUS_ARACI 6…) |
| açıklama | boş **2**; <15 kar **424 (%0,4)** |
| kanıt | boş **9**; <15 kar **71 (%0,1)**; en sık kanıt `"AFM 52-31 1 July 1972"` ×45 (tekrarlı sayfa başlığı) — sayfa eşlemede yanıltıcı; kanıt metni tekil 79.033 |
| self-loop | **0** (norm 14 eledi) |
| aynı ad (fold) farklı tiplerde | **2.318** ad (ör. `digital computer` → DONGU_YAPISI|KONTROL_YONTEMI; `hareket denklemleri` → OLGU_KOSUL|DINAMIK_MOD) |
| tekil ad | fold **113.114** (lower da 113.114); yalnız kenar ucunda olup varlık kaydı olmayan fold ad **1.153** |
| **yetim (derece 0)** | **19.052 / 113.114 = %16,8** (`entity_index.tsv` ile birebir; 1 kayıt fold derecesiyle uyumsuz) |
| `h` (chunk hash) | varlık 13.730 tekil (en sık 130 kayıt); kenar 13.383 tekil; **güncel 13.871 chunk hash'inde olmayan: varlık 1.070, kenar 1.027** (eski md sürümlerinden) |
| norm eleme (yaklaşık) | varlık: tekrar ~33–34 bin (lower+tip), ad<2: 21, boş ad: 4, parse 534; kenar: tekrar 2.325, boş uç 53, self-loop 14, parse 358 |

### 3.4 Kartlar (`index/fact_cards`)
| Metrik | Değer |
|---|---|
| `cards.jsonl` / `cards.npy` | **113.588** satır / (113.588, 1024) **float16**, 221,9 MB — satır sayıları eşit (şu an hizalı) |
| fold tekil ad | **113.114** → 465 grupta **474 fazla mükerrer kart** (109 grupta tip farklı; ör. `Uçak`/`Ucak`, `Mach sayısı`/`Mach Sayisi`, `Kapalı Çevrim Sistemi`/`Kapali Cevrim Sistemi`) |
| `deg` dağılımı | 0: **19.187 (%16,9)** · 1: 54.210 · 2-5: 37.806 · 6-20: 2.200 · >20: 185 |
| metin uzunluğu | min 57, ort 355,4, max 1.290; <80 kar: 146 |
| `books` | boş 0; geçersiz kitap adı 0; ", " artığı 0; en fazla 3 kitap |
| kapsam | graf tekil ad (fold) 113.114 = kart tekil ad (fold) 113.114 → kapsama tam; 2 placeholder (`Lugosi`, `Grman`) ve `Aspect (Yön/Fonksiyon)` gibi gürültü kartları dahil |
| `cards.pages.tsv` | **87.846** satır; kartların **%76,8'i** (87.211) fold eşleşmeli sayfa önerisi alıyor |

### 3.5 `edge_pages.tsv` / `entity_index.tsv`
| Metrik | Değer |
|---|---|
| edge_pages satır | 87.283 = edges 87.283; edge_idx kapsama eksik 0; max idx 87.282; sayfa > md max: 0; mtime 10:59:39 > edges 10:47:43 ✓ |
| eşleşme | eşleşen (k>0) **77.708 (%89,03)**; sayfalı 77.708; eşleşmeyen **9.575 (%10,97)** |
| match_len | 10: 62.457 · 9: 2.820 · 8: 6.990 · 7: 2.625 · 6: 2.816 · 0: 9.575 (eşleşmelerin %80'i 10-token; kısa 6/7/8 eşleşmeler ~12 bin) |
| en düşük eşleşme (≥50 kenar) | aircraft-flight-dynamics-and-control **413/1.265 (%32,6)** · adaptive-control 670/1.029 (%65,1) · nonlinear-systems 617/935 (%66,0) · optimal-state-estimation 706/908 (%77,8) · aeroelasticity %79,5 · synthesis-of-subsonic %79,6 · linear-system-theory-rugh %80,5 |
| eşleşmeyen ilk kitaplar | aircraft-flight-dynamics-and-control 852 · synthesis-of-subsonic 723 · linear-system-theory-rugh 504 · robust-adaptive-control 395 · adaptive-control 359 · optimal-estimation 347 |
| entity_index | 113.114 satır; degree=0 19.052 (%16,8); fold derece ile uyumsuz 1 |

### 3.6 Boyut riskleri
- **LightRAG 233,9 MB** (index'in %31'i), yalnız **7 doküman / 563 chunk** için: `robust-adaptive-control` **iki kez** (103 + 98 chunk),
  `sense-and-avoid-in-uas` (eski slug; artık `countering-unmanned-aircraft-systems`), `introduction-to-uav-systems` 58, `flight-dynamics-principles` 81,
  `modern-control-engineering` 80, bir de ortadan başlayan parça (`e81fede6...`, 81 chunk, "methods, examples are included...").
  `vdb_relationships.json` 115 MB + `vdb_entities.json` 72 MB + `kv_store_llm_response_cache.json` 25,7 MB. Güncel 72 kitaplık korpusun fallback'i değil,
  ESKİ korpusun (46 kitap dönemi, 5-6 kitap) kopyalı kalıntısı. Öneri: `index/lightrag`'ı arşivle veya güncel kitaplarla yeniden kur; aksi halde
  `rr<0.12` fallback'i bayat/eksik graf üzerinden cevap verir.
- `_all.npy` 92,3 MB, `cards.npy` 221,9 MB, ham+clean graf ~105 MB (raw graf clean ile birlikte iki kopya), `sources/raw/rejected` 1,1 GB (çalışma dışı).
- **1.000 doküman projeksiyonu (`docs/olcek_notu.md`)**: 22.298 → 500.000 chunk (×22,4) için `_all` 1,9 GB + `cards` float16 3,7 GB = ~5,6 GB tam yükleme;
  RAM eşiği ~180k satır (2 GB), gecikme eşiği ~640k satır. Bugün 23.616 chunk / 113.588 kart bu eşiklerin 4-5 kat altında; ancak `ask_kovan` tam yükleme + `_CARDS`
  ile bugün bile tepe WS 4,08 GB (limit 4 GB sınırında). 1000 doküman hedefi için mmap/LanceDB + kart arama optimizasyonu şart (olcek_notu §3 önerileri geçerli).

---

## 4. Açık işler (geçiş durumu — hata değil, planlı takip)
1. **18 yeni PDF `cleaned`'a dönüştürülmedi** (raw'da 87 PDF; 18'i bekliyor; hepsi native, hızlı). Sonrasında vector/graph/norm/cards/pack + **kanit_sayfa + kart_sayfa** koşmalı.
2. **Naval yeni OCR (420 s., 12:19)** vektör/graf/kart/paket/toc'a yansımadı:
   - `build_vector_index` naval'ı resume yüzünden **atlayacak** (önce `index/vector/aerodynamics-for-naval-aviators.npy/.meta.jsonl` silinmeli veya resume düzeltilmeli — bulgu #2);
   - `batch_extract` 247 yeni naval chunk'ını çekecek, ama eski naval varlık/kenarları raw/clean grafta kalacak (per-book temizlik yok);
   - `cards` 18 yeni kitap nedeniyle zaten yeniden üretilecek (yeni kitap tetikler) → eski+artık yeni naval kayıtları karışık kartlara girecek;
   - `toc.jsonl` eski `_meta.json` yüzünden 32 satır/yanlış sayfa; `_meta.json` silinmeli veya `space_pack` yaş kontrolü eklemeli;
   - `space_pack` (manifest/SPACE_GUIDE/toc) 11:12'de kalmış; yeni naval 12:19.
3. **`edge_pages.tsv` ve `cards.pages.tsv`** yeni graf/kartlardan sonra **elle** yeniden üretilmeli (kovan_grind bunları koşmuyor — bulgu #3); aksi halde yanlış sayfa.
4. **LightRAG fallback deposu** güncel değil (7 eski doküman); 2. petek (`makine-ogrenmesi`) eşiği 0.03'e kalibre edildi ama `docs/ikinci_petek_eval.md` 0.15 diyor.
5. **Bilinen kapsam eksikleri**: korpus 72/100 kaynak (Johnson/Prouty, Kailath, Angelov açık kopya yok); kod/repo dosyası intake'te **desteklenmiyor**
   (yalnız .pdf/.txt/.md/.docx; `.py`, `.ipynb`, `.xlsx`, `.pptx`, `.html`, `.tex`, arşiv/zip yok — kullanıcı sorusundaki "her çeşit kodu, repoyu, Excel, PowerPoint"
   için intake aşaması bunları `_desteklenenmeyen/`e taşır, `kovan_grind.py:42,589-594`). Bu, sistemin "her şeyi işleme" iddiasının en görünür ürün boşluğu.

> **Şimdi `kovan_grind --once` koşulsa ne olur (kod okumasına göre tahmin):** intake boş → verify 87 PDF → convert 18 native PDF'yi ~dakikalar içinde
> `cleaned`'a ekler (taranmış yoksa OCR guard tetiklenmez) → vector 18 kitabı gömer, **naval'ı atlar (eski 21 chunk)** → graph 18 kitap + 247 naval
> chunk'ını çıkarır (eski naval kayıtları silinmez, state 1.313 bayat anahtar büyür) → norm → cards yeni kitap var diye tümünü (~3-4 dk GPU) yeniden üretir
> → pack manifest/toc/space_map günceller (naval toc eski meta ile karışık) → **kanit_sayfa/kart_sayfa koşmaz** → `edge_pages.tsv` artık yeni graf satır
> sayısıyla uyuşmaz (sessiz yanlış sayfa). Yani "bir tur öğüt" iddia edilen tutarlılığı sağlamaz.

---

## 5. Doküman / README tutarsızlıkları (kısa liste)
| Yer | İddia | Gerçek / not |
|---|---|---|
| `README.md:30-31` | "Skor ≥ 0.15 → native, < 0.15 → fallback" | Aynı dosya L43/L202 ve `esik_kalibrasyon.json`: aero-control etkin eşik **0.12** (aralık [0.0569, 0.2551]); kod `hybrid_ask.RR_ESIK=0.15` yalnız varsayılan |
| `README.md:38` | "72 kitap — 69 doğrulanmış PDF / 25.688 sayfa + 3 md-kökenli" | raw şu an **87 PDF** (18 yeni bekliyor); 3 md-kökenli kitabın raw kaynağı yok; 25.688 sayfa 69 PDF'in toplamı (doğru sayı, tarihsel korpus) |
| `README.md:39` | "72/72 sayfa işaretli, md↔indeks 72/72 birebir uyum" | md 72/72 ✓; ama şu an naval md 420 s. ↔ indeks 42 s./21 chunk (geçiş) — birebir uyum değil |
| `README.md:40` | "13.639 chunk'dan çıkarım; %100 kanonik tip" | güncel chunk 13.871, state 14.937 (13.639 tarihsel); 2 placeholder varlık, 42 kenar tipi, 309 non-ontology kenar (entity %99,998 kanonik) |
| `README.md:42` | "113.588 varlık kartı … tüm varlıklar kapsanır" | Kapsama evet (lower-key bazında); ama 113.114 fold tekil → 474 mükerrer; 19.187 kart deg=0 |
| `space/README.md` + `manifest.json` (11:12) | 72 kitap, 23.616 chunk, naval 21 chunk/42 s., 69 PDF, toc 1.556 | naval md 12:19'da 420 s.; pack yenilenmeli (geçiş) |
| `docs/ikinci_petek_eval.md:159,196,211` | eşik 0,15 | `makine-ogrenmesi` kalibrasyonu **0.03** (aralık [0.0034, 0.1847], "mevcut eşikle yönlendirme DEĞİŞİR") → doküman güncellenmemiş; eval 0.03 ile tekrar koşulmalı |
| `docs/faz1_kabul_30.md:3,6,55` | L3/L6 etkin eşik 0,12; L55 "Eşik (0.15) …" | kendi içinde çelişki; eval naval/18 PDF öncesi 72 kitaplık korpusa ait → korpus değişince güncellenmeli |
| `docs/kart_verisi.md`, `docs/veri_onarimi.md`, `docs/olcek_notu.md`, `docs/gece_raporu.md` §1-19 | 46/60 kitaplık sayılar (86.171/111.122 kart, 22.298 chunk vb.) | tarihsel kayıt — normal; README L215-235 yol haritasındaki tarihli maddelerle tutarlı |
| `docs/naval_ocr.md`, `docs/korpus_genisletme_3.md` | — | **commit'li** (HEAD `9bb9144`; `git ls-files` doğruladı) |
| `scripts/sistem_durumu.py:57-62` | "LLM (GLM-5.3-Flash) OK — 15 paralel / 0 hata" | sabit metin; güncel model `genel/deepseek`; canlı sağlık ölçmüyor |

---

## 6. Test sağlığı ve kapsam tablosu
**Koşu:** `D:/kovan/.venv/Scripts/python.exe -m unittest discover -s tests -v` → **227 test, 31.584 sn, OK** (0 kırık, 0 hata, 0 skip;
torch'suz; log `Temp\ivmex\k5_4\unittest.log`).

| Test dosyası | Test | Kapsadığı modül |
|---|---|---|
| test_marker_dilimli | 38 | marker_dilimli (saf fonksiyonlar + CLI) |
| test_grinder | 29 | kovan_grind (kilit, intake, watch, status, sahte scriptlerle aşama sırası/kart kapısı/zaman aşımı; 1 gerçek metin_donustur e2e) |
| test_esik_kalibrasyon | 21 | esik_kalibrasyon (oneri_hesapla, sınıflandırma, eşik çözümleme, ask_hibrit mock) |
| test_kanit_sayfa | 21 | kanit_sayfa (fold, locate, build_edge_pages, space_explore entity sayfa) |
| test_fact_cards | 15 | build_fact_cards (build_cards, float16, limit modu, ask_kovan _card_sims/retrieve_cards mock) |
| test_metin | 15 | metin_donustur (slug, kodlama, form-feed, docx, işleyici) |
| test_portability | 15 | kovan_paths (yol/model/cihaz), py_compile, ask_kovan import smoke, gömülü yol taraması |
| test_ret_kalite | 15 | hybrid_ask RED kalıpları, yanlış-pozitif örnekleri, ask_hibrit mock |
| test_fixes | 14 | batch_extract state, marker_runner done/_log_ok, kur_kovan CLI |
| test_kart_sayfa | 14 | kart_sayfa + space_explore card sayfa |
| test_batch_extract | 10 | batch_extract (parse, retry, eksik chunk, rc=2, CLI) |
| test_kovan_llm | 7 | kovan_llm gateway keşfi (401/bağlantı yok/service.json, ask_many) |
| test_marker_ram | 6 | ocr_ram_gerekli_gb / ram_yeterli formülü |
| test_ram_limit | 6 | kovan_paths ram_limit/ram_uygun/bekçi tekilliği/Job Object |

**Kapsam boşlukları (davranış testi olmayan / zayıf):**
- **`build_vector_index.py`**: hiç birim testi yok (yalnız py_compile + portability taraması) — `chunk_book`, 500-kar kırpma, dedupe, resume, uyumsuzluk dalı korumasız.
- **`graf_norm.py`**: hiç test yok (kenar/entity kanonikleştirme, ontology dışı tip, bozuk satır davranışı).
- **`space_pack.py`**: gerçek davranış testi yok (grinder testinde yalnız sahte `space_pack.py` adı geçiyor) — `extract_toc`, `merge_toc_rows`, `_meta.json` yaş kontrolü,
  `scan_graph`, manifest/sayım tutarlılığı, determinizm.
- **`space_explore.py`**: yalnız `entity`/`card` sayfa gösterimi testli; `search` (BM25/token/context), `read`, `toc`, `books`, `overview`, `stats`, `--max-tokens` kırpma testi yok.
- **`ask_kovan.py`**: import smoke + `_card_sims`/`retrieve_cards` mock; `retrieve` (gerçek/yüklü), `answer` prompt/atıf/`error` yolu, `_cards_data` boyut doğrulaması test yok.
- **`kovan_llm.py`**: yalnız keşif testleri; `ask` poll döngüsü (zaman aşımı, `error` outcome, art arda hata), `ask_many` hata yolu test yok.
- **`marker_runner.py`**: `done`/`_log_ok` birim testleri var (fixture CSV temiz şema); gerçek `marker_run.csv` şema kayması, `main` döngüsü, native/OCR seçimi,
  timeout/atlama rc davranışı test yok.
- **`korpus_zemin.py`, `verify_corpus.py`, `lightrag_ingest.py`, `lightrag_feed.py`, `retrieval_smoke.py`, `sistem_durumu.py`, `olcek_bench.py`, `ram_analizi.py`,
  `pdf_bul_ve_indir.py`, `migrate_faz_b.py`**: test yok (çoğu yardımcı/tek seferlik; `korpus_zemin` fail-dangerous davranışı özellikle korunmalı).

---

## 7. Öncelikli öneri listesi (yapılabilir sıra)
1. **`_all.meta` metnini tam/uzun tut** (`t[:500]` kaldır); `space_explore read` doğrudan md sayfasını okusun; `ask_kovan` rerank+cevaba tam chunk (veya ≤~1.500 kar parçalı chunk) versin. *(1-2 gün, etkisi en yüksek)*
2. **Per-book indeks tazeliği**: `build_vector_index` resume'una md sha256/mtime ve chunk sayısı damgası; değişen kitabı yeniden göm. Naval'ı hemen yeniden indeksle.
3. **Öğütücüye `evidence` (kanit_sayfa) ve `card_pages` (kart_sayfa) aşamaları ekle**; `edge_pages.tsv` başına edges sha256 + satır sayısı; uyuşmazlıkta hata/uyarı.
4. **Kart kapısını içerik değişimine duyarlı yap** (cleaned md hash'i/`cards` state'e kitap-başı md imzası); `build_fact_cards` npy+jsonl'ı birlikte atomik yaz,
   `--limit` farklı dosyaya; `ask_kovan` yüklemede `len(meta)==E.shape[0]` doğrula.
5. **`marker_runner`**: `done()` yalnız tam sayfa işaretli md'yi (beklenen sayfa sayısı = PDF sayfası) bitti saysın; CSV şemasını tekilleştir (4→3 veya yeni dosya),
   `_log_ok` `"ok"` eşleşmesini `status in {...}` yap; RAM guard'ı rc≠0/uyarı üretir hale getir, `marker_single` timeout'unu sayfa sayısına göre ölçekle veya
   `marker_dilimli`'yi boru hattına bağla; büyük taranmış PDF'ler için `--stages convert` sessiz atlamasın.
6. **`batch_extract` state GC + per-book graf temizliği**: güncel olmayan anahtarları buda; yeniden dönüştürülen kitabın eski varlık/kenarlarını raw+clean graftan düşür
   (veya kitap bazlı yeniden inşa et); `graf_norm`'a ontology tip doğrulaması ve kenar için ayrı kanonikleştirici ekle; `lower` yerine tek `fold` kullan.
7. **Chunk boyu**: `chunk_book`'u tek sayfa >~1.500-1.800 kar ise paragraf sınırından böl; `p1`'i dolu son sayfadan al; sayfa işareti boşluklarını onar (fiber/optimal-estimation).
8. **Kalite/tutarlılık**: `karar` eşiği tek kaynaktan (README/ikinci_petek_eval/faz1_kabul güncelle); `sistem_durumu` sabitleri kaldır; LightRAG deposunu güncelle/arşivle;
   `space_pack` `_meta.json` yaş kontrolü + gerçek H1 başlık tespiti; `kovan_llm` erken hata çıkışı + tekrar keşif; `kovan_paths` RAM bekçisini import'tan çıkar (açık çağrı).
9. **Format kapsamı (ürün boşluğu)**: kullanıcı sorusundaki kod/repo/Excel/PowerPoint için `metin_donustur`/intake genişletmesi (xlsx/pptx→md, repo→dosya ağacı+metin,
   sayfa/parça işaretleme) — şu an bu uzantılar `_desteklenenmeyen/`e gidiyor; `metin_donustur` docx kapsamı (üstbilgi/dipnot/izlenen değişiklik) da bu başlıkta ele alınmalı.

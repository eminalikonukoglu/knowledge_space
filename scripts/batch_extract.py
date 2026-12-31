"""KOVAN — batch çıkarım koşucusu v2 (D15 kaldıraç 1, harness LLM edition).

Bir çağrıya 5-10 chunk paketler; varlık/ilişki çıkarımı ontology.yaml kısıtlarıyla.
LLM kanalı: kovan_llm.KovanLLM (ivmeX harness — API anahtarı gerekmez).

Kullanım:
  py batch_extract.py --petek aero-control [--batch-size 5] [--limit 10]
                      [--book flight-dynamics-principles] [--workers 8]
Çıktı:
  <petek>/outputs/logs/graph_entities.jsonl / graph_edges.jsonl
  <petek>/outputs/logs/extract_state.json (checkpoint) / extract_metrics.csv

extract_metrics.csv (mevcut 5 sutun; baslik yok):
  bnum, chunk_sayisi, sure_sn, durum(ok|err), hata (bos ya da orn. hata:None / json:JSONDecodeError /
  ask-istisna:RuntimeError / eksik-chunk:1/5)

Cikis kodu: 0 = tum chunk'lar islendi ya da islenemeyenler korpusun %1'ini (HATA_PAYI) asmiyor; 2 = daha
cogu islenemedi (bos yanit, istisna, JSON/sema hatasi ya da eksik chunk). Az sayida dusen chunk ayni kosuda
tek tek bir kez daha sorulur. Islenemeyenler extract_state.json'a YAZILMAZ; sonraki
calistirmada resume ile otomatik yeniden denenir. Boylece eksik sessiz kalmaz (kovan_grind rc=2'yi
hata olarak isler).

Petek koku: --petek adı -> <KOVAN_SPACES_DIR>/<ad>; verilmezse kovan_paths.space_root()
(KOVAN_SPACE -> KOVAN_SPACE_NAME -> config.yaml içeren ilk petek).

LLM grafı türleri: varsayılan GRAF_KINDS binary hariç tüm içerik türleridir (book/docx/xlsx/pptx/
csv/html/epub/ipynb/text/image/py/repo; 8. tur). Maliyet/geri dönüş için `KOVAN_GRAF_KINDS` env
virgülle kind listesi alır (ör. `KOVAN_GRAF_KINDS=book` eski davranış; `book,py` yalnız ikisi).

H18 kimlik filtresi (D33/S-1): varsayılan olarak KAPALI — lisans/kullanım etiketi bilgi
amaçlıdır; `kisisel`/`belirsiz` eserler de graf çıkarımına girer (`KAYNAK_DISI_KULLANIMLAR`
boş). Eski davranış `KOVAN_H18=1` ortam değişkeniyle geri gelir: kimlikler.json'da `kullanim`
"kisisel"/"belirsiz" olan eserler atlanır. `--kitap <slug> --temizle` tür/kimlik filtresiz çalışır.
"""
import argparse, concurrent.futures as cf, hashlib, json, os, re, shutil, sys, tempfile, threading, time
import unicodedata
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp
from onbellek import Onbellek

PETEK_ROOT = kp.space_root()
# D33/S-1: varsayılan boş (lisans/kullanım bilgi amaçlı; kisisel/belirsiz de grafa girer).
# KOVAN_H18=1 eski H18 davranışını (kisisel/belirsiz eserleri graf dışı bırakma) geri getirir.
ESKI_H18_KULLANIMLAR = ("kisisel", "belirsiz")
KAYNAK_DISI_KULLANIMLAR = frozenset()


def h18_eski_mod() -> bool:
    """KOVAN_H18=1/true/evet/on ise eski H18 filtresi etkin (varsayılan kapalı)."""
    return (os.environ.get("KOVAN_H18") or "").strip().lower() in ("1", "true", "evet", "yes", "on")


def kaynak_disi_kullanimlar():
    """Etkin graf-dışı `kullanim` kümesi: varsayılan boş, KOVAN_H18=1 ile (kisisel, belirsiz)."""
    return ESKI_H18_KULLANIMLAR if h18_eski_mod() else KAYNAK_DISI_KULLANIMLAR

SYSTEM = ("Sen bir bilgi grafiği kurucusun. Verilen metin parçalarından varlık ve "
          "ilişki çıkarımı yapacaksın. SADECE geçerli JSON döndür, başka hiçbir metin yazma.")

USER_TMPL = """Şema (yalnızca bu varlık/ilişki tiplerini kullan):
VARLIKLAR: {entities}
İLİŞKİLER: {relations}

Aşağıdaki {n} parçayı işle. Her parça için ayrı çıktı üret.
Döndür: {{"chunks":[{{"index":0,"entities":[{{"name":"...","type":"...","desc":"kısa"}}],
"relations":[{{"from":"...","to":"...","type":"...","evidence":"kaynak cümle"}}]}}]}}

PARÇALAR:
{chunks}"""

PARCA_SURUM = 1     # chunk_file'ın böldüğü yerler değişirse artırılmalı


def chunk_file(path, size=4000, overlap=200):
    text = path.read_text(encoding="utf-8", errors="ignore")
    step = size - overlap
    return [{"file": path.parent.name, "idx": i, "text": text[i:i + size]}
            for i in range(0, max(len(text), 1), step)]

#: LLM grafına girecek cleaned md türleri (8. tur: binary hariç tüm içerik türleri).
#: Maliyet uyarısı: docx/xlsx/pptx/csv/html/epub/ipynb/text/image/py/repo chunk'ları da LLM'e
#: gider; büyük repo/kod yükünde eski davranış için `KOVAN_GRAF_KINDS=book` (virgülle kind
#: listesi; çalışma anında okunur). `_meta.json` yoksa/bozuksa "book" kabul edilir.
GRAF_KINDS = ("book", "docx", "xlsx", "pptx", "csv", "html", "epub", "ipynb",
              "text", "image", "py", "repo")
GRAF_KINDS_ENV = "KOVAN_GRAF_KINDS"


def aktif_graf_kinds() -> tuple:
    """Çalışma anında geçerli graf türleri: KOVAN_GRAF_KINDS env (virgülle) varsa o, yoksa GRAF_KINDS."""
    ham = (os.environ.get(GRAF_KINDS_ENV) or "").strip()
    if not ham:
        return tuple(GRAF_KINDS)
    liste = tuple(x.strip().lower() for x in ham.split(",") if x.strip())
    return liste or tuple(GRAF_KINDS)


def _chunk_kind(md_path: Path) -> str:
    """Cleaned md'nin türü: klasördeki `_meta.json` -> kind (yoksa/bozuksa "book")."""
    meta_yolu = md_path.parent / "_meta.json"
    if not meta_yolu.exists():
        return "book"
    try:
        veri = json.loads(meta_yolu.read_text(encoding="utf-8"))
    except Exception:
        return "book"
    if not isinstance(veri, dict):
        return "book"
    kind = veri.get("kind", "book")
    if not isinstance(kind, str) or not kind.strip():
        return "book"
    return kind.strip().lower()


def _fold_kimlik(s):
    """kimlikler.json kullanim değeri karşılaştırması için Türkçe-duyarlı fold (kişisel → kisisel)."""
    s = (s or "").casefold()
    tbl = {"ı": "i", "\u0307": None}
    for ch in s:
        if ord(ch) >= 0xC0:
            base = "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c))
            if base != ch and base.isascii() and base.isalpha():
                tbl[ch] = base
    return s.translate(str.maketrans(tbl))


def kimlik_haric_sluglar(space=None):
    """<petek>/kimlikler.json → graf dışı eser slug kümesi.

    D33/S-1: varsayılan olarak filtre YOKTUR (etkin küme boş) → her zaman boş küme döner.
    `KOVAN_H18=1` iken eski H18: `kullanim` "kisisel"/"belirsiz" eserler dışarıda kalır.
    Dosya yoksa boş küme. Bozuk dosyada uyarı basılır ve kısıt uygulanmaz.
    Sözleşme: {"eserler": {"<slug>": {"kullanim": "mevcut"|"acik"|"kisisel"|"belirsiz", ...}}}.
    """
    kd = kaynak_disi_kullanimlar()
    if not kd:
        return set()
    kok = Path(space) if space is not None else Path(PETEK_ROOT)
    p = kok / "kimlikler.json"
    if not p.is_file():
        return set()
    try:
        veri = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"UYARI: kimlikler.json okunamadi ({type(e).__name__}: {e}) -> kimlik filtresi yok", flush=True)
        return set()
    eserler = veri.get("eserler") if isinstance(veri, dict) else None
    ciftler = []
    if isinstance(eserler, dict):
        ciftler = [(str(slug), rec) for slug, rec in eserler.items()]
    elif isinstance(eserler, list):
        ciftler = [(str(rec.get("slug") or ""), rec) for rec in eserler if isinstance(rec, dict)]
    haric = set()
    for slug, rec in ciftler:
        if not isinstance(rec, dict):
            continue
        if _fold_kimlik(str(rec.get("kullanim") or "").strip()) in kd:
            ad = str(rec.get("slug") or slug).strip()
            if ad:
                haric.add(ad)
    return haric


def _load_chunks_raw(book=None):
    """Tür ve kimlik filtresi olmadan tüm cleaned md chunk'ları (kitap temizliği için)."""
    out = []
    for f in sorted((PETEK_ROOT / "cleaned").rglob("*.md")):
        if book and f.parent.name != book:
            continue
        out.extend(chunk_file(f))
    return out


def load_chunks(book=None):
    """`aktif_graf_kinds()` türlerindeki (varsayılan: binary hariç tüm içerik türleri) cleaned md chunk'ları.

    `_meta.json` yoksa/okunamıyorsa tür "book" sayılır (eski kitaplar, naval).
    `KOVAN_GRAF_KINDS` env ile tür listesi değiştirilebilir (ör. `book` = eski davranış).
    `binary` varsayılan olarak graf dışıdır (katalog sayfası içerik taşımaz). State budama da
    aynı kümeyi geçerli sayar; `--kitap <slug> --temizle` tür filtresi olmadan (`_load_chunks_raw`) çalışır.
    D33/S-1: varsayılan kimlik filtresi yok (kisisel/belirsiz de girer); `KOVAN_H18=1` eski davranış.
    """
    izinli = aktif_graf_kinds()
    haric = kimlik_haric_sluglar()
    out = []
    for f in sorted((PETEK_ROOT / "cleaned").rglob("*.md")):
        if book and f.parent.name != book:
            continue
        if f.parent.name in haric:
            continue
        if _chunk_kind(f) not in izinli:
            continue
        out.extend(chunk_file(f))
    return out


def parca_hash(c):
    """Chunk'ın state anahtarı: sha1(text)[:12]."""
    return hashlib.sha1(c["text"].encode()).hexdigest()[:12]


def chunk_hashleri(chunks):
    """Chunk listesinden sha1(text)[:12] hash kümesi (state anahtarları)."""
    return {parca_hash(c) for c in chunks}


def parca_dizini():
    """`load_chunks()` ile aynı eserler, aynı sırayla: [(md yolu, [chunk hash'leri])].

    Değişmemiş md okunmaz (outputs/cache/parca_ozet.json): sabit diskte 2.300 eseri okumak 140 sn sürüyordu.
    """
    kok, izinli, haric = PETEK_ROOT / "cleaned", aktif_graf_kinds(), kimlik_haric_sluglar()
    onb, out = Onbellek(PETEK_ROOT / "outputs" / "cache" / "parca_ozet.json", PARCA_SURUM), []
    for f in sorted(kok.rglob("*.md")):
        tur, hashler = onb.al(f.relative_to(kok).as_posix(), Onbellek.iz(f, f.parent / "_meta.json"),
                              lambda: [_chunk_kind(f), [parca_hash(c) for c in chunk_file(f)]])
        if f.parent.name not in haric and tur in izinli:
            out.append((f, hashler))
    onb.kaydet()
    return out


def state_buda(state, gecerli_hashler):
    """State'teki, mevcut chunk hash kümesinde olmayan anahtarları siler.

    Dönüş: (yeni_state, budanan_sayi). Girdi sözlüğü değiştirilmez; eski kitap
    sürümlerinden kalan "stale" anahtarlar böylece state.json'dan temizlenir.
    """
    if not isinstance(state, dict):
        return {}, 0
    gecerli = set(gecerli_hashler or ())
    yeni = {k: v for k, v in state.items() if k in gecerli}
    return yeni, len(state) - len(yeni)

def load_ontology():
    o = yaml.safe_load((PETEK_ROOT / "ontology.yaml").read_text(encoding="utf-8"))
    ents = ", ".join(e["name"] for e in o.get("entities", []))
    rels = "; ".join(f'{r["from"]}-[{r["name"]}]->{r["to"]}' for r in o.get("relations", []))
    return ents, rels

def state_path():
    return PETEK_ROOT / "outputs" / "logs" / "extract_state.json"

def state_load():
    """Checkpoint'i oku; dosya yoksa {}; bozuk JSON'da .bad yedeği alıp {} döner."""
    p = state_path()
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("beklenen JSON nesnesi (dict)")
        return data
    except Exception as e:
        bad = p.with_name(p.name + ".bad")
        try:
            import shutil
            shutil.copy2(p, bad)
        except Exception:
            bad = None
        print(f"UYARI: state bozuk ({type(e).__name__}: {e}) -> bos state ile devam"
              + (f" (yedek: {bad.name})" if bad else ""), flush=True)
        return {}

def _dayanikli_replace(kaynak, hedef):
    """os.replace; Windows'ta gecici PermissionError (baska surec dosyayi okuyor) icin kisa araliklarla dener.

    Panel/otonom extract_state.json'i okurken os.replace [WinError 5] verebiliyor (29 Ara 12:24 goc hatasi).
    """
    son = None
    for bekle in (0.0, 0.3, 0.6, 1.2, 2.0, 3.0, 4.0):
        try:
            os.replace(kaynak, hedef)
            return
        except PermissionError as e:
            son = e
            if bekle:
                time.sleep(bekle)
    raise son


def state_save(st):
    """Atomik kaydet: ayni dizine tmp yaz + dayanikli os.replace (gecici PermissionError'da retry)."""
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="extract_state.", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        _dayanikli_replace(tmp, p)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise

def _jsonl_kitap_suz(yol, slug):
    """JSONL dosyasından `{"file": slug, ...}` satırlarını çıkarır; kalanları korur.

    Bozuk JSON satırlarına dokunulmaz (veri kaybı yok). Yazım atomiktir:
    aynı dizine tmp + fsync + os.replace. Dönüş: (silinen_satir, dosya_vardi).
    """
    p = Path(yol)
    if not p.exists():
        return 0, False
    kalan = []
    silinen = 0
    with open(p, "r", encoding="utf-8", errors="replace", newline="") as f:
        for satir in f:
            if not satir.strip():
                kalan.append(satir)
                continue
            try:
                obj = json.loads(satir)
            except Exception:
                kalan.append(satir)
                continue
            if isinstance(obj, dict) and obj.get("file") == slug:
                silinen += 1
                continue
            kalan.append(satir)
    fd, tmp = tempfile.mkstemp(prefix=p.name + ".", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.writelines(kalan)
            f.flush()
            os.fsync(f.fileno())
        _dayanikli_replace(tmp, p)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return silinen, True


def kitap_temizle(slug, space=None):
    """`--kitap <slug> --temizle`: kitabın graf kayıtlarını ve state hash'lerini temizler.

    Adımlar:
      1. Kitabın mevcut md chunk hash'leri state'ten silinir (yeniden çıkarılabilsinler).
      2. `graph_entities.jsonl` / `graph_edges.jsonl` içinde `"file": slug` satırları
         çıkarılmadan önce `outputs/logs/_graf_bak_<ts>/` altına orijinal dosyalar
         `shutil.copy2` ile kopyalanır; sonra atomik yeniden yazılır.
    Çıktı: `kitap=<slug> silinen_varlik=N silinen_iliski=M state_silinen=K`.
    """
    global PETEK_ROOT
    if space is not None:
        PETEK_ROOT = Path(space)
    slug = (slug or "").strip()
    if not slug or "/" in slug or "\\" in slug or slug in (".", ".."):
        raise ValueError("gecersiz kitap slug")
    logs = PETEK_ROOT / "outputs" / "logs"
    logs.mkdir(parents=True, exist_ok=True)

    # --temizle, kitap artık graf dışı bir türde (_meta.json kind != book) olsa bile
    # eski graf satırlarını ve state hash'lerini temizlemeye devam eder (tür filtresi yok).
    kitap_hashleri = chunk_hashleri(_load_chunks_raw(slug))
    st = state_load()
    if kitap_hashleri:
        yeni_st = {k: v for k, v in st.items() if k not in kitap_hashleri}
    else:
        yeni_st = dict(st)
    state_silinen = len(st) - len(yeni_st)
    if state_silinen > 0 and state_path().exists():
        state_save(yeni_st)

    dosyalar = [logs / "graph_entities.jsonl", logs / "graph_edges.jsonl"]
    mevcut = [d for d in dosyalar if d.is_file()]
    yedek_dir = None
    if mevcut:
        damga = time.strftime("%Y%m%d_%H%M%S")
        yedek_dir = logs / f"_graf_bak_{damga}"
        i = 1
        while yedek_dir.exists():
            yedek_dir = logs / f"_graf_bak_{damga}_{i}"
            i += 1
        yedek_dir.mkdir(parents=True)
        for p in mevcut:
            shutil.copy2(p, yedek_dir / p.name)

    silinen_varlik, _ = _jsonl_kitap_suz(dosyalar[0], slug)
    silinen_iliski, _ = _jsonl_kitap_suz(dosyalar[1], slug)
    print(f"kitap={slug} silinen_varlik={silinen_varlik} silinen_iliski={silinen_iliski} "
          f"state_silinen={state_silinen}", flush=True)
    if yedek_dir is not None:
        print(f"yedek={yedek_dir}", flush=True)
    return {"kitap": slug, "silinen_varlik": silinen_varlik, "silinen_iliski": silinen_iliski,
            "state_silinen": state_silinen, "yedek": str(yedek_dir) if yedek_dir else ""}


def jdump(name, obj):
    p = PETEK_ROOT / "outputs" / "logs" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    # Atomik satir eki: tek WriteFile (O_APPEND) -> coklu surecte satir bozulmaz
    fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_APPEND)
    try:
        os.write(fd, (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
    finally:
        os.close(fd)


def jdump_many(name, satirlar):
    """Coklu satiri tek open/write/close ile ekler (LOCK altinda toplu yazim).

    29 Ara 14:05 difuzyon-modelleri graph kosusunda satir basina open/write/close (ML makalelerinde
    batch basina ~100-200 varlik/iliskisi) LOCK altinda worker'lari yavaslatiyordu; tum batch tek
    yazimla eklenir. Coklu surecte satir bozulmaz (O_APPEND + tek WriteFile).
    """
    if not satirlar:
        return
    p = PETEK_ROOT / "outputs" / "logs" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    veri = "".join(json.dumps(o, ensure_ascii=False) + "\n" for o in satirlar).encode("utf-8")
    fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_APPEND)
    try:
        os.write(fd, veri)
    finally:
        os.close(fd)

def parse_json(s):
    s = s.strip()
    s = re.sub(r"^```(?:json)?|```$", "", s, flags=re.M).strip()
    a, b = s.find("{"), s.rfind("}")
    if a >= 0 and b > a:
        s = s[a:b + 1]
    return json.loads(s)

LOCK = threading.Lock()
RETRY_DELAY_S = 2.0  # gecici ag/servis hatalarina karsi tek retry oncesi bekleme (sn)
RC_FAIL = 2          # HATA_PAYI'ndan cok parca islenemedi -> CLI cikis kodu
HATA_PAYI = 0.01     # korpusun bu oranina kadar islenemeyen parca turu durdurmaz; sonraki kosuda yeniden denenir
TEKRAR_PAYI = 0.2    # dusen parca bundan coksa sorun servistedir, hemen yeniden sorulmaz


def _dict_items(v):
    """LLM yanitindaki liste alani guvenli oku: yalniz dict ogeler (bozuk tip -> bos)."""
    return [x for x in v if isinstance(x, dict)] if isinstance(v, (list, tuple)) else []


def retry_sleep(seconds=None):
    """Retry oncesi bekleme (testler RETRY_DELAY_S=0 ile aninda gecer)."""
    s = RETRY_DELAY_S if seconds is None else seconds
    if s and s > 0:
        time.sleep(s)


#: Yanit kesilmis sayilan stop_reason degerleri (OpenAI finish_reason / Anthropic stop_reason).
KESIK_STOP_REASONS = ("length", "max_tokens", "max_output_tokens")


def run_batch(llm, batch, ents, rels):
    """Tek batch: (hs, res|None, sure_sn, hata|None). Hata durumunda res None'dir.

    Tek retry (G3.6): ask istisnasi, bos/hata yaniti, JSON/sema hatasi ve kesilmis yanit
    (stop_reason length/max_tokens) durumunda bir kez daha denenir; ikinci de basarisizsa
    hata son nedenden raporlanir (basarisiz batch state'e yazilmaz, sonraki kosuda resume).
    """
    prompt = (SYSTEM + "\n\n" + USER_TMPL.format(
        entities=ents, relations=rels, n=len(batch),
        chunks="\n\n".join(f"--- PARÇA {i} ({b['file']}:{b['idx']}) ---\n{b['text']}"
                           for i, b in enumerate(batch))))
    hs = [hashlib.sha1(b["text"].encode()).hexdigest()[:12] for b in batch]
    t0 = time.time()
    son_hata = None
    for deneme in (1, 2):  # gecici hatalar + bozuk/kesik yanitlara karsi tek retry
        try:
            r = llm.ask(prompt)
        except Exception as e:
            son_hata = f"ask-istisna:{type(e).__name__}"
            if deneme == 1:
                retry_sleep()
                continue
            return hs, None, time.time() - t0, son_hata
        dt = time.time() - t0
        if not isinstance(r, dict):
            son_hata = f"hata:yanit-tipi:{type(r).__name__}"
        elif r.get("error") or not r.get("text"):
            son_hata = f"hata:{r.get('error')}"
        elif r.get("stop_reason") in KESIK_STOP_REASONS:
            son_hata = f"stop:{r.get('stop_reason')}"
        else:
            try:
                res = parse_json(r["text"])
            except Exception as e:
                son_hata = f"json:{type(e).__name__}"
            else:
                if not isinstance(res, dict) or not isinstance(res.get("chunks"), list):
                    son_hata = "json:sema (chunks listesi yok)"
                else:
                    return hs, res, dt, None
        if deneme == 1:
            retry_sleep()
    return hs, None, time.time() - t0, son_hata


def main(argv=None, llm=None):
    """Toplu çıkarım. Dönüş: 0 ya da RC_FAIL=2 (chunk'ların HATA_PAYI'ndan çoğu işlenemedi)."""
    global PETEK_ROOT
    ap = argparse.ArgumentParser()
    ap.add_argument("--petek", default="", help="petek adi (bos: KOVAN_SPACE / varsayilan petek)")
    ap.add_argument("--batch-size", type=int, default=5)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--book", default="")
    ap.add_argument("--workers", type=int, default=0)
    ap.add_argument("--kitap", default="", help="--temizle ile: temizlenecek kitap slug'i")
    ap.add_argument("--temizle", action="store_true",
                    help="--kitap <slug> --temizle: kitabin graf satirlarini + state hash'lerini temizle")
    args = ap.parse_args(argv)
    if args.petek:
        PETEK_ROOT = kp.space_root(args.petek)

    if args.temizle or args.kitap:
        if not args.temizle:
            ap.error("--kitap yalniz --temizle ile kullanilir")
        if not args.kitap.strip():
            ap.error("--temizle icin --kitap <slug> gerekli")
        try:
            kitap_temizle(args.kitap)
        except ValueError as e:
            print(f"HATA: {e}", file=sys.stderr, flush=True)
            return 1
        return 0

    # D33/S-1: varsayilan kimlik filtresi yok; KOVAN_H18=1 ise kisisel/belirsiz eserler atlanir (loglanir).
    haric = kimlik_haric_sluglar()
    if haric:
        cleaned_klasor = PETEK_ROOT / "cleaned"
        mevcut_sluglar = ({f.parent.name for f in cleaned_klasor.rglob("*.md")}
                          if cleaned_klasor.is_dir() else set())
        atlanan = sorted(haric & mevcut_sluglar)
        print(f"kimlik: {len(atlanan)} eser paylasim disi (kisisel/belirsiz) -> graf cikarimi atlandi"
              + (f": {', '.join(atlanan)}" if atlanan else ""), flush=True)

    if llm is None:
        from kovan_llm import KovanLLM
        llm = KovanLLM(poll_interval=0.5)
    workers = args.workers or int(os.environ.get("KOVAN_MAX_CONCURRENCY", "8"))
    dizin = parca_dizini()
    ents, rels = load_ontology()
    st = state_load()
    # State budama: mevcut TUM chunk hash'leri disindaki (eski md surumlerinden kalan)
    # anahtarlar silinir. --book/--limit filtresi budamayi daraltmaz.
    st, budanan = state_buda(st, {h for _f, hashler in dizin for h in hashler})
    if budanan > 0:
        state_save(st)
    print(f"budanan={budanan}", flush=True)
    if args.book or args.limit:
        chunks = load_chunks(args.book or None)[: args.limit or None]
        toplam = len(chunks)
    else:                       # yalnız işlenmemiş parçası olan eserin metni okunur
        chunks = [c for f, hashler in dizin if any(h not in st for h in hashler) for c in chunk_file(f)]
        toplam = sum(len(hashler) for _f, hashler in dizin)

    def kalanlar(parcalar):
        return [c for c in parcalar if parca_hash(c) not in st]

    todo = kalanlar(chunks)

    batches = [todo[i:i + args.batch_size] for i in range(0, len(todo), args.batch_size)]
    print(f"chunk={toplam} todo={len(todo)} batch={len(batches)} workers={workers}", flush=True)

    kp.ensure_dir(PETEK_ROOT / "outputs" / "logs")
    metrics = open(PETEK_ROOT / "outputs" / "logs" / "extract_metrics.csv", "a", encoding="utf-8")
    done = [0]
    stats = {"ok": 0, "fail": 0, "chunk_ok": 0}
    fail_reasons = {}

    def work(bnum, batch):
        try:
            hs, res, dt, err = run_batch(llm, batch, ents, rels)
        except Exception as e:  # beklenmedik istisna kosuyu cokertmez; batch basarisiz sayilir
            hs = [hashlib.sha1(b["text"].encode()).hexdigest()[:12] for b in batch]
            res, dt, err = None, 0.0, f"ic-istisna:{type(e).__name__}"
        with LOCK:
            ok_n = 0
            if res is not None:
                seen = {}
                for item in res.get("chunks", []):
                    if not isinstance(item, dict):
                        continue
                    i = item.get("index", -1)
                    if isinstance(i, int) and 0 <= i < len(batch) and i not in seen:
                        seen[i] = item
                ent_tum, rel_tum = [], []
                for i in range(len(batch)):
                    item = seen.get(i)
                    if item is None:
                        continue
                    ent_tum += [{"h": hs[i], "file": batch[i]["file"], **e} for e in _dict_items(item.get("entities"))]
                    rel_tum += [{"h": hs[i], "file": batch[i]["file"], **rel} for rel in _dict_items(item.get("relations"))]
                    st[hs[i]] = "ok"
                    ok_n += 1
                jdump_many("graph_entities.jsonl", ent_tum)
                jdump_many("graph_edges.jsonl", rel_tum)
                missing = len(batch) - ok_n
                if missing > 0 and err is None:
                    err = f"eksik-chunk:{missing}/{len(batch)}"
            if err is None:
                stats["ok"] += 1
                stats["chunk_ok"] += len(batch)
                metrics.write(f"{bnum},{len(batch)},{dt:.1f},ok,\n")
            else:
                stats["fail"] += 1
                stats["chunk_ok"] += ok_n
                fail_reasons[err] = fail_reasons.get(err, 0) + 1
                metrics.write(f"{bnum},{len(batch)},{dt:.1f},err,{err}\n")
            metrics.flush()
            done[0] += 1
            if done[0] % 5 == 0:
                state_save(st)
                print(f"  ilerleme: {done[0]}/{len(batches)} batch", flush=True)

    try:
        with cf.ThreadPoolExecutor(max_workers=workers) as ex:
            list(ex.map(lambda t: work(*t), enumerate(batches)))
            kalan = kalanlar(todo)
            if 0 < len(kalan) <= TEKRAR_PAYI * len(todo):       # atlanan parca tek basina sorulunca cogunlukla gelir
                print(f"  {len(kalan)} parca tek tek yeniden deneniyor", flush=True)
                list(ex.map(lambda t: work(*t), enumerate([[c] for c in kalan], len(batches))))
                kalan = kalanlar(todo)
    finally:
        state_save(st)
        metrics.close()
    print(f"batch: {stats['ok'] + stats['fail']} | ok: {stats['ok']} | basarisiz: {stats['fail']} | "
          f"chunk: {stats['chunk_ok']}/{len(todo)} islendi, {len(kalan)} basarisiz", flush=True)
    if fail_reasons:
        print("basarisiz nedenler: " + ", ".join(f"{k}={v}" for k, v in sorted(fail_reasons.items())),
              flush=True)
    print("BITTI. state:", len(st), "chunk islendi.", flush=True)
    if kalan and len(kalan) <= HATA_PAYI * toplam:
        print(f"{len(kalan)} parca islenemedi; sonraki kosuda yeniden denenecek", flush=True)
        return 0
    return RC_FAIL if kalan else 0

if __name__ == "__main__":
    sys.exit(main())

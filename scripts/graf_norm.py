"""KOVAN — graf normalleştirici (H7 kaynak birleştirme + eş anlam, H16 karantina + ontoloji, H18 kimlik filtresi).

graph_entities.jsonl / graph_edges.jsonl -> temiz graf (Faz-2 graph engine + kartlar için).

H7 — tekrarlı kaydı atmak yerine kaynaklarını birleştirir:
  - Varlık anahtarı (fold(ad), tip). İlk kayıt tutulur; sonraki kayıtlarda `kaynaklar`
    listesine {"book", "page"} eklenir (tekrar yok), `kaynak_sayisi` = len(kaynaklar),
    `kitaplar` = benzersiz kitap slug'ları (ilk görülme sırası), `ek_aciklamalar` = farklı
    açıklamalar (ilk 5; boş `desc` sonraki kayıttan doldurulur).
  - `scripts/es_anlam.json` ELLE ONAYLI TR/EN eş anlam tablosu: aynı (ad, tip) anahtarına
    düşen eş anlamlılar tek varlıkta birleşir; görünen ad tablodaki `kanonik` addır, diğer
    adlar `es_anlamli` alanında listelenir; ilişki uçları (from/to) da kanonik ada çevrilir.
    Otomatik birleştirme yoktur.
  - İlişki anahtarı (fold(from), fold(to), tip): `kaynaklar`, `kaynak_sayisi`, `kitaplar`,
    `kanitlar` (tüm benzersiz kanıt metinleri), `kanit_sayisi`; `evidence` alanı en uzun
    (en bilgilendirici) kanıtı taşır.

H16 — bozuk satırlar + ontoloji dışı ilişkiler:
  - Bozuk JSON satırları sessizce atılmaz: outputs/logs/graph_bozuk.jsonl dosyasına
    {dosya, satir_no, neden, ham, h, h_kaynak} olarak yazılır (satırda "h" varsa oradan;
    yoksa komşu geçerli satırın "h" alanından çıkarılır). Bu hash'ler varsayılan olarak
    extract_state.json'dan DÜŞÜRÜLÜR (yeniden çıkarım: `batch_extract.py`); `--yeniden-cikar-yok`
    ile kapatılır.
  - ontology.yaml ilişki tipleri kanonik kümedir. `canonical_rel`: birebir/büyük-küçük harf,
    REL_FIX (yazım varyantları), yapısal bileşik tipler (ör. UCUS_ARACI-MODELLENER->DINAMIK_MOD
    → MODELLENER) ve tek düzenleme mesafeli yazım yakınlığı ile eşler. Eşlenemeyen ilişkiler
    graph_edges_ontoloji_disi.jsonl dosyasına ayrılır; graph_edges_clean.jsonl'a yalnız
    geçerli ontology tipleri girer.

H18 — kimlik filtresi (D33/S-1): varsayılan olarak KAPALI — `kisisel`/`belirsiz` eserler de
  temiz grafa girer (lisans/kullanım etiketi bilgi amaçlı). Eski davranış `KOVAN_H18=1` ile:
  <petek>/kimlikler.json'da `kullanim` "kisisel"/"belirsiz" olan eserlerin satırları alınmaz.

Çıktılar (outputs/logs/):
  graph_entities_clean.jsonl / graph_edges_clean.jsonl / graph_edges_ontoloji_disi.jsonl /
  graph_bozuk.jsonl / graph_norm_raporu.json
"""
import argparse
import bisect
import json
import os
import re
import sys
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

try:
    import yaml
except Exception:  # pragma: no cover - PyYAML yoksa varsayılan ilişki tipleri
    yaml = None

BOZUK_DOSYA = "graph_bozuk.jsonl"
ONTOLOJI_DISI_DOSYA = "graph_edges_ontoloji_disi.jsonl"
RAPOR_DOSYA = "graph_norm_raporu.json"
KARANTINA_HASH_DOSYA = "graph_karantina_hashler.json"   # yeniden çıkarımı bir kez istenmiş hash'ler
TEMIZ_VARLIK_DOSYA = "graph_entities_clean.jsonl"
TEMIZ_ILISKI_DOSYA = "graph_edges_clean.jsonl"
ES_ANLAM_DOSYA = Path(__file__).resolve().with_name("es_anlam.json")
EK_ACIKLAMA_TAVANI = 5  # varlıkta birleştirilen farklı ek açıklama sayısı üst sınırı
# D33/S-1: varsayılan boş (lisans bilgi amaçlı; kisisel/belirsiz de temiz grafa girer).
# KOVAN_H18=1 eski H18 davranışını (kisisel/belirsiz eserleri graf dışı bırakma) geri getirir.
ESKI_H18_KULLANIMLAR = ("kisisel", "belirsiz")
KAYNAK_DISI_KULLANIMLAR = frozenset()
VARSAYILAN_ILISKILER = ("MODELLENER", "DENETLENIR", "DUYAR", "ETKILER", "KOSULLAR", "BELGELER")
VARSAYILAN_VARLIKLAR = ("UCUS_ARACI", "DINAMIK_MOD", "KONTROL_YONTEMI", "OLCU_BIRIM",
                         "DONGU_YAPISI", "OLGU_KOSUL", "KAYNAK_KISI")


# --------------------------------------------------------------------------- #
# Metin yardımcıları: fold / tr_upper / eş anlam
# --------------------------------------------------------------------------- #
def _build_fold_table():
    """Türkçe + Latin diakritiklerini ASCII'ye indirger (ş→s, ğ→g, ü→u, ç→c, ö→o, ı→i)."""
    tbl = {"ı": "i", "\u0307": None}
    for cp in range(0x00C0, 0x0250):
        ch = chr(cp)
        base = "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c))
        if base != ch and base.isascii() and base.isalpha():
            tbl[ch] = base
    return str.maketrans(tbl)


FOLD_TABLE = _build_fold_table()

_TR_UP = str.maketrans({"ı": "I", "i": "I", "İ": "I", "I": "I", "ş": "S", "Ş": "S",
                        "ğ": "G", "Ğ": "G", "ü": "U", "Ü": "U", "ö": "O", "Ö": "O",
                        "ç": "C", "Ç": "C"})


def fold(s):
    """Türkçe-duyarlı katlama: büyük/küçük harf ve diakritik duyarsız (Uçak == ucak)."""
    return (s or "").casefold().translate(FOLD_TABLE)


def tr_upper(s):
    """Türkçe harfleri ASCII büyük harfe çevirir (İ/ı/i → I, ş → S ...)."""
    return (s or "").translate(_TR_UP).upper()


def es_anlam_yukle(yol=None):
    """Elle onaylı eş anlam tablosu: {fold(ad): kanonik_ad} (scripts/es_anlam.json; yoksa {})."""
    yol = Path(yol) if yol is not None else ES_ANLAM_DOSYA
    if not yol.is_file():
        return {}
    try:
        veri = json.loads(yol.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"UYARI: es anlam tablosu okunamadi ({Path(yol).name}: {e}) -> es anlam yok", flush=True)
        return {}
    gruplar = veri.get("gruplar") if isinstance(veri, dict) else None
    tablo = {}
    for g in gruplar or []:
        if not isinstance(g, dict):
            continue
        kan = str(g.get("kanonik") or "").strip()
        if not kan:
            continue
        adlar = [kan] + [str(x).strip() for x in (g.get("es") or []) if str(x).strip()]
        for ad in adlar:
            k = fold(ad)
            if k in tablo and tablo[k] != kan:
                raise ValueError(f"es_anlam.json: {ad!r} iki grupta ({tablo[k]!r}, {kan!r})")
            tablo[k] = kan
    return tablo


def es_kanonik(ad, tablo):
    """Adı eş anlam tablosundan kanonik ada çevirir (tabloda yoksa ad aynen döner)."""
    ad = (ad or "").strip()
    return tablo.get(fold(ad), ad) if tablo else ad


# --------------------------------------------------------------------------- #
# Tip kanonikleştirme (varlık + ilişki)
# --------------------------------------------------------------------------- #
TYPE_FIX = {
    "OLCU_BIRIM_REPLACE": "OLCU_BIRIM", "OLCU_BIRIM_PLACEHOLDER": "OLCU_BIRIM",
    "OLCUBIRIM_PLACEHOLDER": "OLCU_BIRIM", "OLCU_BIRIM_YOK": "OLCU_BIRIM",
    "OLCOBIRIM": "OLCU_BIRIM", "OLCO_BIRIM": "OLCU_BIRIM",
    "MODELENER": "MODELLENER", "MODELLENER_": "MODELLENER",
    "OLGU_KOŞUL": "OLGU_KOSUL", "UCUS_ARAC": "UCUS_ARACI",
    "UÇUŞ_ARACI": "UCUS_ARACI", "KAYNAK_KIŞI": "KAYNAK_KISI",
    "DÖNGÜ_YAPISI": "DONGU_YAPISI", "KONTROL_YÖNTEMİ": "KONTROL_YONTEMI",
    "DINAMIK_MODE": "DINAMIK_MOD",
    "OLCU_KOSUL": "OLGU_KOSUL",
    "OLGO_KOSUL": "OLGU_KOSUL", "OLGO_KOSUL_X": "OLGU_KOSUL", "OLGE_KOSUL": "OLGU_KOSUL",
    "DİNAMİK_MOD": "DINAMIK_MOD", "DINAMIC_MOD_DUMMY": "DINAMIK_MOD",
    "KONTROK_YONTEMI": "KONTROL_YONTEMI", "KOSULLAR_YERINE_KAYNAK_KISI": "KAYNAK_KISI",
}
# LLM'in urettigi sinirli yazim varyantlari icin onek-tabanli kanoniklestirme
TYPE_PREFIX = [
    (re.compile(r"^(ÖLÇÜ|OLCU|OLCO)", re.I), "OLCU_BIRIM"),
    (re.compile(r"^KAYNAK", re.I), "KAYNAK_KISI"),
    (re.compile(r"^(OLGU|OLGU_)", re.I), "OLGU_KOSUL"),
    (re.compile(r"^KONTROL", re.I), "KONTROL_YONTEMI"),
]


def canonical_type(t):
    t = TYPE_FIX.get(t, t)
    if t in ("OLGU_KOSUL", "KONTROL_YONTEMI", "OLCU_BIRIM", "DINAMIK_MOD",
             "DONGU_YAPISI", "KAYNAK_KISI", "UCUS_ARACI"):
        return t
    for rx, hedef in TYPE_PREFIX:
        if rx.match(t or ""):
            return hedef
    return t


#: Bilinen yazım varyantları (tr_upper sonrası). Yalnız ontology'de karşılığı varsa kullanılır.
REL_FIX = {
    "MODELLENIR": "MODELLENER", "MODELLEREN": "MODELLENER", "MODELLER": "MODELLENER",
    "MODELLENEREN": "MODELLENER", "MODELENER": "MODELLENER", "MODELLERNER": "MODELLENER",
    "BELGELERS": "BELGELER", "BELGELERI": "BELGELER",
    "ETKIER": "ETKILER", "DUYYAR": "DUYAR", "DUYARR": "DUYAR",
    "DENETLENIR_": "DENETLENIR", "KOSUL": "KOSULLAR", "KOSULU": "KOSULLAR",
}


def _levenshtein(a, b):
    """İki metin arasındaki Levenshtein düzenleme mesafesi (küçük girdiler)."""
    if a == b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    onceki = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        simdi = [i]
        for j, cb in enumerate(b, 1):
            simdi.append(min(onceki[j] + 1, simdi[j - 1] + 1, onceki[j - 1] + (ca != cb)))
        onceki = simdi
    return onceki[-1]


def canonical_rel(t, gecerli=None):
    """Ham ilişki tipini ontology ilişki adına eşler; eşlenemezse None (ontology dışı).

    Sıra: birebir → tr_upper → REL_FIX → yapısal bileşik tip içindeki tek kanonik token →
    tek düzenleme mesafeli (<=2) yazım yakınlığı (tek aday). Düz cümle tipler (boşluklu,
    küçük harfli sözcük içeren) bileşik parçalama ile eşlenmez.
    """
    gecerli = set(gecerli or VARSAYILAN_ILISKILER)
    ham = (t or "").strip() if isinstance(t, str) else str(t or "").strip()
    if not ham:
        return None
    if ham in gecerli:
        return ham
    up = tr_upper(ham)
    if up in gecerli:
        return up
    if up in REL_FIX and REL_FIX[up] in gecerli:
        return REL_FIX[up]
    kelimeler = ham.split()
    cumle = len(kelimeler) > 1 and any(w.islower() for w in kelimeler)
    if not cumle:
        parcalar = [p for p in re.split(r"[^A-Z0-9]+", up) if p]
        # Yalnız birebir kanonik ilişki token'ları sayılır (REL_FIX varlık tipi
        # parçalarını, ör. OLGU_KOSUL içindeki KOSUL'u, yanlışlıkla ilişkiye çevirmesin).
        adaylar = {p for p in parcalar if p in gecerli}
        if len(adaylar) == 1:
            return next(iter(adaylar))
    if len(up) >= 5:
        yakin = []
        for g in gecerli:
            if abs(len(up) - len(g)) <= 2:
                d = _levenshtein(up, g)
                if 0 < d <= 2:
                    yakin.append((d, g))
        if yakin:
            yakin.sort()
            en = yakin[0][0]
            enler = [g for d, g in yakin if d == en]
            if len(enler) == 1:
                return enler[0]
    return None


def ontology_oku(space_root):
    """<petek>/ontology.yaml → (varlık_tipleri, ilişki_tipleri) kümeleri; yoksa varsayılanlar."""
    p = Path(space_root) / "ontology.yaml" if space_root is not None else None
    if p is not None and p.is_file() and yaml is not None:
        try:
            o = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            if isinstance(o, dict):
                iller = {str(r.get("name")).strip() for r in (o.get("relations") or [])
                         if isinstance(r, dict) and r.get("name")}
                varl = {str(e.get("name")).strip() for e in (o.get("entities") or [])
                        if isinstance(e, dict) and e.get("name")}
                if iller:
                    return varl, iller
        except Exception as e:
            print(f"UYARI: ontology.yaml okunamadi ({type(e).__name__}: {e}) -> varsayilan tipler", flush=True)
    return set(VARSAYILAN_VARLIKLAR), set(VARSAYILAN_ILISKILER)


def _karantina_hash_oku(logs_dir):
    """graph_karantina_hashler.json → daha önce yeniden çıkarımı istenmiş hash kümesi."""
    p = Path(logs_dir) / KARANTINA_HASH_DOSYA
    if not p.is_file():
        return set()
    try:
        veri = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"UYARI: {KARANTINA_HASH_DOSYA} okunamadi ({type(e).__name__}: {e}) -> bos sayildi", flush=True)
        return set()
    ham = veri.get("hashler") if isinstance(veri, dict) else veri
    if not isinstance(ham, list):
        return set()
    return {str(h) for h in ham if str(h).strip()}


def _karantina_hash_yaz(logs_dir, hashler):
    """İşlenen karantina hash'lerini determinist sırada atomik yazar."""
    _atomik_yaz_metin(Path(logs_dir) / KARANTINA_HASH_DOSYA,
                      json.dumps({"aciklama": "Bu hash'ler icin yeniden cikarim bir kez istendi (graf_norm H16); "
                                              "tekrar dusurulmez. Zorlamak icin: graf_norm.py --yeniden-cikar-zorla",
                                  "hashler": sorted(hashler)}, ensure_ascii=False, indent=1) + "\n")


def h18_eski_mod() -> bool:
    """KOVAN_H18=1/true/evet/on ise eski H18 filtresi etkin (varsayılan kapalı)."""
    return (os.environ.get("KOVAN_H18") or "").strip().lower() in ("1", "true", "evet", "yes", "on")


def kaynak_disi_kullanimlar():
    """Etkin graf-dışı `kullanim` kümesi: varsayılan boş, KOVAN_H18=1 ile (kisisel, belirsiz)."""
    return ESKI_H18_KULLANIMLAR if h18_eski_mod() else KAYNAK_DISI_KULLANIMLAR


def kimlik_haric_sluglar(space_root):
    """<petek>/kimlikler.json → graf dışı eser slug'ları.

    D33/S-1: varsayılan filtre YOK (etkin küme boş) → boş küme. `KOVAN_H18=1` ile eski H18:
    kullanim 'kisisel' veya 'belirsiz' olan eser slug'ları. Dosya yoksa/bozuksa boş küme.
    Sözleşme: {"eserler": {"<slug>": {"kullanim": "mevcut"|"acik"|"kisisel"|"belirsiz", ...}}}.
    """
    kd = kaynak_disi_kullanimlar()
    if not kd or space_root is None:
        return set()
    p = Path(space_root) / "kimlikler.json"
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
        k = fold(str(rec.get("kullanim") or "").strip())
        if k in kd:
            ad = str(rec.get("slug") or slug).strip()
            if ad:
                haric.add(ad)
    return haric


# --------------------------------------------------------------------------- #
# JSONL okuma + karantina
# --------------------------------------------------------------------------- #
NAME_DROP = re.compile(r"^(n/?a|yok|belirsiz|unknown|-{1,3}|\.+)$", re.I)
_H_RE = re.compile(r'"h"\s*:\s*"([0-9a-fA-F]{6,})"')


def safe_jsonl(path, dosya_adi=None):
    """JSONL okur: (gecerli_kayitlar, bozuk_kayitlar).

    Bozuk kayıt: {"dosya", "satir_no" (1-tabanlı fiziksel satır), "neden", "ham",
    "h": satırdan çıkarılan hash | komşu geçerli satırın hash'i | None,
    "h_kaynak": "satir" | "onceki-satir" | "sonraki-satir" | None}.
    Boş satırlar atlanır; UTF-8 hataları replace ile okunur.
    """
    path = Path(path)
    dosya_adi = dosya_adi or path.name
    if not path.is_file():
        return [], []
    raw = path.read_bytes().decode("utf-8", errors="replace")
    ok, bad, h_satirlari = [], [], []
    for no, ln in enumerate(raw.replace("\r\n", "\n").split("\n"), 1):      # splitlines metin içi U+2028'de de böler
        if not ln.strip():
            continue
        try:
            o = json.loads(ln)
        except Exception as e:
            m = _H_RE.search(ln)
            bad.append({"dosya": dosya_adi, "satir_no": no,
                        "neden": f"{type(e).__name__}: {e}", "ham": ln,
                        "h": m.group(1) if m else None,
                        "h_kaynak": "satir" if m else None})
            continue
        if not isinstance(o, dict):
            bad.append({"dosya": dosya_adi, "satir_no": no, "neden": "JSON nesnesi degil",
                        "ham": ln, "h": None, "h_kaynak": None})
            continue
        ok.append(o)
        h = o.get("h")
        if isinstance(h, str) and h.strip():
            h_satirlari.append((no, h.strip()))
    if bad and h_satirlari:
        h_nolar = [no for no, _ in h_satirlari]
        h_degerler = [h for _, h in h_satirlari]
        for b in bad:
            if b["h"]:
                continue
            i = bisect.bisect_left(h_nolar, b["satir_no"])
            if i > 0:
                b["h"], b["h_kaynak"] = h_degerler[i - 1], "onceki-satir"
            elif i < len(h_nolar):
                b["h"], b["h_kaynak"] = h_degerler[i], "sonraki-satir"
    return ok, bad


def _atomik_yaz_metin(path, text):
    """Metni UTF-8 olarak atomik yazar (aynı dizine tmp + fsync + os.replace)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _jsonl_metni(rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def state_hashleri_dus(logs_dir, hashes):
    """extract_state.json'dan verilen chunk hash'lerini düşürür (yeniden çıkarım için).

    Dönüş: (düşen_sayı, düşen_hash_listesi). state dosyası yoksa/bozuksa (0, []).
    Yazım atomiktir; dosya yoksa oluşturulmaz.
    """
    hashes = {str(h) for h in (hashes or ()) if h}
    p = Path(logs_dir) / "extract_state.json"
    if not hashes or not p.is_file():
        return 0, []
    try:
        st = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"UYARI: extract_state.json okunamadi ({type(e).__name__}: {e}) -> yeniden cikarim isareti yok",
              flush=True)
        return 0, []
    if not isinstance(st, dict):
        return 0, []
    dusen = sorted(h for h in hashes if h in st)
    if dusen:
        for h in dusen:
            st.pop(h, None)
        _atomik_yaz_metin(p, json.dumps(st, ensure_ascii=False, indent=1))
    return len(dusen), dusen


# --------------------------------------------------------------------------- #
# Normalizasyon (saf işlev: dosya yolları dışarıdan verilir)
# --------------------------------------------------------------------------- #
def normalize(logs_dir, space_root=None, yeniden_cikar=True, es_anlam_yolu=None, zorla=False):
    """Ham grafı temizler ve rapor sözlüğünü döndürür (testler doğrudan çağırır).

    H16 yeniden çıkarım işareti: bozuk satırlardan çıkarılan hash'ler bir kez
    extract_state.json'dan düşürülür ve `graph_karantina_hashler.json` dosyasına yazılır;
    sonraki koşularda aynı satırlar için tekrar düşürülmez (yeniden çıkarılan chunk'lar
    state'e geri döndüğünde sonsuz yeniden çıkarım döngüsü olmaz). `zorla=True` işareti
    yok sayar; `yeniden_cikar=False` state'e ve işarete hiç dokunmaz.
    """
    logs = Path(logs_dir)
    space = Path(space_root) if space_root is not None else logs.parent.parent
    es_tablo = es_anlam_yukle(es_anlam_yolu)
    _, iliski_tipleri = ontology_oku(space)
    haric = kimlik_haric_sluglar(space)

    raw_ents, ebad = safe_jsonl(logs / "graph_entities.jsonl", "graph_entities.jsonl")
    raw_edges, rbad = safe_jsonl(logs / "graph_edges.jsonl", "graph_edges.jsonl")
    bozuk = ebad + rbad
    _atomik_yaz_metin(logs / BOZUK_DOSYA, _jsonl_metni(bozuk))

    yeniden_hashler = sorted({b["h"] for b in bozuk if b.get("h")})
    dusen_sayi, _dusen = (0, [])
    istek_hashler = []
    if yeniden_cikar and yeniden_hashler:
        isaretli = _karantina_hash_oku(logs)
        istek_hashler = [h for h in yeniden_hashler if zorla or h not in isaretli]
        if istek_hashler:
            dusen_sayi, _dusen = state_hashleri_dus(logs, istek_hashler)
        yeni_isaret = isaretli | set(yeniden_hashler)
        if yeni_isaret != isaretli:
            _karantina_hash_yaz(logs, yeni_isaret)

    # --- varlıklar: tekrarlı kayıtları kaynaklarıyla birleştir (H7)
    ents, seen = [], {}
    drop, drop_e = 0, 0
    birlesen_v, birlesen_i = 0, 0
    haric_v, haric_i = 0, 0
    es_birlesen = 0
    for ham in raw_ents:
        e = dict(ham)
        e["type"] = canonical_type(e.get("type", ""))
        nm = (e.get("name") or "").strip() if isinstance(e.get("name"), str) else ""
        if not nm or NAME_DROP.match(nm) or len(nm) < 2:
            drop += 1
            continue
        if e.get("file") in haric:
            haric_v += 1
            continue
        ad = es_kanonik(nm, es_tablo)
        kaynak = {"book": e.get("file"), "page": e.get("page")}
        key = (fold(ad), e.get("type", ""))
        if key in seen:
            ent = seen[key]
            if kaynak not in ent["kaynaklar"]:
                ent["kaynaklar"].append(kaynak)
                ent["kaynak_sayisi"] = len(ent["kaynaklar"])
                bk = kaynak.get("book")
                if bk and bk not in ent["kitaplar"]:
                    ent["kitaplar"].append(bk)
            if fold(nm) != fold(ent["name"]) and nm not in ent.setdefault("es_anlamli", []):
                ent["es_anlamli"].append(nm)
                es_birlesen += 1
            d = (e.get("desc") or "").strip() if isinstance(e.get("desc"), str) else ""
            if d:
                mevcut = (ent.get("desc") or "").strip()
                if not mevcut:
                    ent["desc"] = d
                elif fold(d) != fold(mevcut):
                    eks = ent.setdefault("ek_aciklamalar", [])
                    if len(eks) < EK_ACIKLAMA_TAVANI and all(fold(x) != fold(d) for x in eks):
                        eks.append(d)
            birlesen_v += 1
            continue
        out = dict(e)
        out["name"] = ad
        out["kaynaklar"] = [kaynak]
        out["kaynak_sayisi"] = 1
        out["kitaplar"] = [kaynak["book"]] if kaynak.get("book") else []
        if fold(nm) != fold(ad):
            out["es_anlamli"] = [nm]
            es_birlesen += 1
        seen[key] = out
        ents.append(out)

    # --- ilişkiler: kaynak + kanıt birleştir (H7), ontology dışı ayrı dosyaya (H16)
    edges, eseen = [], {}
    ont_disi, ont_tipler = [], Counter()
    for ham in raw_edges:
        r = dict(ham)
        if r.get("file") in haric:
            haric_i += 1
            continue
        ham_tip = r.get("type") if isinstance(r.get("type"), str) else ("" if r.get("type") is None else str(r.get("type")))
        ham_tip = ham_tip.strip()
        tip = canonical_rel(ham_tip, iliski_tipleri)
        if tip is None:
            r["type"] = ham_tip
            ont_disi.append(r)
            ont_tipler[ham_tip] += 1
            continue
        r["type"] = tip
        fr = es_kanonik((r.get("from") or "").strip() if isinstance(r.get("from"), str) else "", es_tablo)
        to = es_kanonik((r.get("to") or "").strip() if isinstance(r.get("to"), str) else "", es_tablo)
        if not fr or not to or fold(fr) == fold(to):
            drop_e += 1
            continue
        r["from"], r["to"] = fr, to
        kaynak = {"book": r.get("file"), "page": r.get("page")}
        ev = (r.get("evidence") or "").strip() if isinstance(r.get("evidence"), str) else ""
        key = (fold(fr), fold(to), tip)
        if key in eseen:
            e = eseen[key]
            if kaynak not in e["kaynaklar"]:
                e["kaynaklar"].append(kaynak)
                e["kaynak_sayisi"] = len(e["kaynaklar"])
                bk = kaynak.get("book")
                if bk and bk not in e["kitaplar"]:
                    e["kitaplar"].append(bk)
            if ev and ev not in e["kanitlar"]:
                e["kanitlar"].append(ev)
                e["kanit_sayisi"] = len(e["kanitlar"])
                if len(ev) > len(e.get("evidence") or ""):
                    e["evidence"] = ev
            birlesen_i += 1
            continue
        r["kaynaklar"] = [kaynak]
        r["kaynak_sayisi"] = 1
        r["kitaplar"] = [kaynak["book"]] if kaynak.get("book") else []
        r["kanitlar"] = [ev] if ev else []
        r["kanit_sayisi"] = len(r["kanitlar"])
        eseen[key] = r
        edges.append(r)

    rapor = {
        "ham_varlik": len(raw_ents),
        "ham_iliski": len(raw_edges),
        "temiz_varlik": len(ents),
        "temiz_iliski": len(edges),
        "atilan": drop + drop_e,
        "atilan_varlik": drop,
        "atilan_iliski": drop_e,
        "birlesen_varlik": birlesen_v,
        "birlesen_iliski": birlesen_i,
        "cok_kaynakli_varlik": sum(1 for e in ents if e["kaynak_sayisi"] > 1),
        "cok_kaynakli_iliski": sum(1 for e in edges if e["kaynak_sayisi"] > 1),
        "es_anlam_birlesen": es_birlesen,
        "bozuk_satir": {"varlik": len(ebad), "iliski": len(rbad), "toplam": len(bozuk), "dosya": BOZUK_DOSYA},
        "yeniden_cikarilacak_hash": len(yeniden_hashler),
        "yeniden_cikarim_istenen": len(istek_hashler),
        "state_den_dusen": dusen_sayi,
        "ontoloji_disi_iliski": len(ont_disi),
        "ontoloji_disi_tipler": dict(ont_tipler.most_common(20)),
        "kimlik_haric": {"slug_sayisi": len(haric), "varlik_atlanan": haric_v, "iliski_atlanan": haric_i},
        "varlik_tipler": dict(Counter(e["type"] for e in ents).most_common()),
        "iliski_tipler": dict(Counter(e["type"] for e in edges).most_common()),
    }

    _atomik_yaz_metin(logs / TEMIZ_VARLIK_DOSYA, _jsonl_metni(ents))
    _atomik_yaz_metin(logs / TEMIZ_ILISKI_DOSYA, _jsonl_metni(edges))
    _atomik_yaz_metin(logs / ONTOLOJI_DISI_DOSYA, _jsonl_metni(ont_disi))
    _atomik_yaz_metin(logs / RAPOR_DOSYA, json.dumps(rapor, ensure_ascii=False, indent=1) + "\n")

    if bozuk:
        print(f"UYARI: bozuk satir -> karantina {BOZUK_DOSYA}: varlik {len(ebad)}, iliski {len(rbad)}"
              + (f" | yeniden cikarilacak chunk: {len(yeniden_hashler)}" if yeniden_hashler else "")
              + (f" | yeni istek: {len(istek_hashler)}" if yeniden_cikar and yeniden_hashler else "")
              + (f" | state'ten dusen: {dusen_sayi}" if dusen_sayi else ""), flush=True)
    if ont_disi:
        print(f"ontoloji disi iliski: {len(ont_disi)} -> {ONTOLOJI_DISI_DOSYA}", flush=True)
    if haric:
        print(f"kimlik: {len(haric)} eser paylasim disi (kisisel/belirsiz) -> temiz grafa alinmadi "
              f"(varlik {haric_v}, iliski {haric_i}) [KOVAN_H18=1 eski mod]", flush=True)
    print(f"temiz varlik: {len(ents)} | temiz iliski: {len(edges)} | atilan: {drop + drop_e} | "
          f"birlestirilen: varlik {birlesen_v}, iliski {birlesen_i} | cok kaynakli: "
          f"varlik {rapor['cok_kaynakli_varlik']}, iliski {rapor['cok_kaynakli_iliski']}", flush=True)
    print("tipler:", dict(Counter(e["type"] for e in ents).most_common(12)), flush=True)
    return rapor


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(
        description="KOVAN graf normalleştirici (H7 kaynak birleştirme + eş anlam, H16 karantina + ontoloji)")
    ap.add_argument("--petek", default="", help="petek adı (boş: KOVAN_SPACE / varsayılan petek)")
    ap.add_argument("--yeniden-cikar-yok", action="store_true",
                    help="bozuk satırların chunk hash'lerini extract_state.json'dan DÜŞÜRME (varsayılan: düşür)")
    ap.add_argument("--yeniden-cikar-zorla", action="store_true",
                    help="daha önce yeniden çıkarımı istenmiş (graph_karantina_hashler.json) hash'leri de yeniden düşür")
    args = ap.parse_args(argv)
    kok = kp.space_root(args.petek or None)
    logs = Path(kok) / "outputs" / "logs"
    if not (logs / "graph_entities.jsonl").is_file() and not (logs / "graph_edges.jsonl").is_file():
        print(f"HATA: ham graf dosyalari yok: {logs}", flush=True)
        return 1
    normalize(logs, kok, yeniden_cikar=not args.yeniden_cikar_yok, zorla=args.yeniden_cikar_zorla)
    return 0


if __name__ == "__main__":
    sys.exit(main())

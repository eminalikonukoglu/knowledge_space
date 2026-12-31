"""KOVAN — Kaldıraç 3: varlık fact-card üretici (graf → kart + embedding).

Girdi : outputs/logs/graph_entities_clean.jsonl + graph_edges_clean.jsonl
Çıktı : index/fact_cards/cards.jsonl  (her satır: {"name","type","text","books","deg"})
        index/fact_cards/cards.pages.tsv (opsiyonel yan dosya; kart_sayfa.py üretir —
                                          kart adı → kitap:sayfa önerileri; bu script yazmaz)
        index/fact_cards/cards.npy    (float16, bge-m3 1024d; satır sırası = cards.jsonl)

Kart = varlık adı + tip + açıklama(lar) + en iyi ilişkiler (kanıt kısaltmalı) + kaynak kitaplar.
Seçim: TÜM varlıklar (eski "deg >= 1 veya açıklama >= 40 kar" süzgeci kaldırıldı). Varlıklar
fold(ad) ile gruplanır (aynı adın büyük/küçük harf/diakritik varyantları tek kartta).
İlişkisiz/kısa açıklamalı varlıklarda da metin anlamlıdır: "ad (tip). [açıklama.] [Kaynak: kitaplar.]".
H7: temiz graftaki `kaynaklar` (varlık + komşu ilişkiler) kartta birleştirilir; kart alanları:
  name, type, text, books, deg, kaynaklar [{book,page}], kaynak_kitaplar [slug...] (TÜM kaynak
  kitaplar), kaynak_sayisi (len(kaynaklar)), es_anlamli [eş anlamlı adlar].
  Metindeki "Kaynak:" satırı ilk 3 kitabı verir; >3 kitapta "(+N kitap)" eklenir; tam liste
  `kaynak_kitaplar` alanındadır. H18 (D33/S-1): varsayılan olarak kimlik filtresi YOKTUR
  (kisisel/belirsiz eserler de kartlara girer); `KOVAN_H18=1` eski filtreyi geri getirir.
D34/S-6: başarılı üretim sonunda index/fact_cards/cards.meta.json yazılır:
  {"graph_sig": {"entities_n", "edges_n", "sha1", "kaynak"} | null, "uretim", "kart_sayisi"}.
  graph_sig = temiz graf (graph_entities_clean.jsonl + graph_edges_clean.jsonl) satır sayıları +
  kısa sha1; graf dosyası yoksa null. kovan_grind cards kapısı bu imzayı karşılaştırır.
Embedding float16 kaydedilir (dosya ~yarı boyut; ask_kovan.py float16 mmap'i destekler).

Kullanım: py build_fact_cards.py [--limit N] [--graph-sig zorla|kontrol]
  (limit: sadece ilk N kart — hızlı test; zorla: vektörleri yeniden kullanma;
   kontrol: cards.meta.json graf imzası güncel grafla aynı mı — farklıysa çıkış 1)
"""
import argparse, hashlib, json, os, sys, time, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp
import vektor_dosya as vd

ROOT = kp.space_root()
LOGS = ROOT / "outputs" / "logs"
OUT = ROOT / "index" / "fact_cards"
MODEL = kp.resolve_model_dir(kp.MODEL_EMB_REPO, default=None)
KAYIT_BLOK = 4096
EMB_DTYPE = np.float16          # cards.npy dtype'i (float32 → float16: ~340 MB → ~170 MB)
META_ADI = "cards.meta.json"
# D33/S-1: varsayılan boş (lisans bilgi amaçlı; kisisel/belirsiz de kartlara girer).
# KOVAN_H18=1 eski H18 davranışını (kisisel/belirsiz eserleri kart dışı bırakma) geri getirir.
ESKI_H18_KULLANIMLAR = ("kisisel", "belirsiz")
KAYNAK_DISI_KULLANIMLAR = frozenset()


def h18_eski_mod() -> bool:
    """KOVAN_H18=1/true/evet/on ise eski H18 filtresi etkin (varsayılan kapalı)."""
    return (os.environ.get("KOVAN_H18") or "").strip().lower() in ("1", "true", "evet", "yes", "on")


def kaynak_disi_kullanimlar():
    """Etkin kart-dışı `kullanim` kümesi: varsayılan boş, KOVAN_H18=1 ile (kisisel, belirsiz)."""
    return ESKI_H18_KULLANIMLAR if h18_eski_mod() else KAYNAK_DISI_KULLANIMLAR


def graf_imzasi(logs_dir=None):
    """Temiz graf imzası (D34/S-6): entities/edges clean satır sayısı + kısa sha1.

    Dosyalar: outputs/logs/graph_entities_clean.jsonl + graph_edges_clean.jsonl.
    Hiçbiri yoksa None. Dönüş: {"entities_n", "edges_n", "sha1", "kaynak": [...]}.
    kovan_grind.graf_imzasi aynı algoritmayı birebir kullanır (stdlib kopyası).
    """
    logs = Path(logs_dir) if logs_dir is not None else LOGS
    h = hashlib.sha1()
    kaynak = []
    sayilar = {"entities_n": 0, "edges_n": 0}
    for ad, anahtar in (("graph_entities_clean.jsonl", "entities_n"),
                        ("graph_edges_clean.jsonl", "edges_n")):
        p = logs / ad
        if p.is_file():
            try:
                veri = p.read_bytes()
            except OSError:
                veri = b""
            kaynak.append(ad)
            sayilar[anahtar] = len(veri.splitlines())
            h.update(ad.encode("utf-8"))
            h.update(b"\0")
            h.update(veri)
            h.update(b"\0")
    if not kaynak:
        return None
    return {"entities_n": sayilar["entities_n"], "edges_n": sayilar["edges_n"],
            "sha1": h.hexdigest()[:12], "kaynak": kaynak}


def meta_yaz(out_dir, graph_sig, kart_sayisi=None):
    """cards.meta.json atomik yazar (üretim zamanı + graf imzası + kart sayısı)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    meta = {"graph_sig": graph_sig, "uretim": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "kart_sayisi": kart_sayisi}
    yol = out / META_ADI
    gecici = out / (META_ADI + ".tmp")
    gecici.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(gecici, yol)
    return yol


def _fold_tablosu():
    tbl = {"ı": "i", "\u0307": None}
    for cp in range(0x00C0, 0x0250):
        ch = chr(cp)
        base = "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c))
        if base != ch and base.isascii() and base.isalpha():
            tbl[ch] = base
    return str.maketrans(tbl)


FOLD_TABLE = _fold_tablosu()        # bir kez kurulur: her çağrıda kurmak 247 bin kartın hazırlığını 25 sn yerine 5 dk yapıyordu


def _fold(s):
    """Türkçe-duyarlı fold (space_pack/graf_norm ile aynı): Uçak == ucak."""
    return (s or "").casefold().translate(FOLD_TABLE)


def kimlik_haric_sluglar(space_root):
    """<space>/kimlikler.json → kart dışı eser slug kümesi; dosya yoksa boş küme.

    D33/S-1: varsayılan filtre YOK (etkin küme boş) → boş küme. `KOVAN_H18=1` ile eski H18:
    kullanim 'kisisel' veya 'belirsiz' olan eserler.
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
        ciftler = [(str(k), v) for k, v in eserler.items()]
    elif isinstance(eserler, list):
        ciftler = [(str(v.get("slug") or ""), v) for v in eserler if isinstance(v, dict)]
    haric = set()
    for slug, rec in ciftler:
        if not isinstance(rec, dict):
            continue
        if _fold(str(rec.get("kullanim") or "").strip()) in kd:
            ad = str(rec.get("slug") or slug).strip()
            if ad:
                haric.add(ad)
    return haric


def load_jsonl(p):
    rows, bad = [], 0
    with open(p, encoding="utf-8", errors="replace") as f:
        for ln in f:
            try:
                rows.append(json.loads(ln))
            except Exception:
                bad += 1
    return rows, bad


def _kaynak_ekle(liste, gorulen, kaynak, haric=None):
    """kaynaklar listesine {"book","page"} ekler (tekrar yok; haric kitap atlanır)."""
    if not isinstance(kaynak, dict):
        return
    k = {"book": kaynak.get("book"), "page": kaynak.get("page")}
    if not k["book"]:
        return
    if haric and k["book"] in haric:
        return
    imza = (k["book"], k["page"])
    if imza in gorulen:
        return
    gorulen.add(imza)
    liste.append(k)


def _kaynaklari_al(rec, haric=None):
    """Kayıt kaynakları: H7 `kaynaklar` listesi varsa ondan, yoksa eski {file, page} alanından."""
    if isinstance(rec.get("kaynaklar"), list) and rec["kaynaklar"]:
        return [k for k in rec["kaynaklar"] if isinstance(k, dict)]
    return [{"book": rec.get("file"), "page": rec.get("page")}]


def build_cards(max_edges=5, edge_chars=110, desc_chars=260, logs_dir=None, haric_sluglar=None):
    logs = Path(logs_dir) if logs_dir is not None else LOGS
    if haric_sluglar is None:
        haric_sluglar = kimlik_haric_sluglar(logs.parent.parent)   # <space>/outputs/logs → <space>
    haric = set(haric_sluglar or ())
    ents, ebad = load_jsonl(logs / "graph_entities_clean.jsonl")
    edges, rbad = load_jsonl(logs / "graph_edges_clean.jsonl")
    print(f"okunan: varlik {len(ents)} (bozuk {ebad}) | iliski {len(edges)} (bozuk {rbad})", flush=True)

    names = defaultdict(Counter)     # key -> isim varyantlari
    types = defaultdict(Counter)
    descs = defaultdict(list)
    books = defaultdict(Counter)     # key -> {kitap: varlık kayıt sayısı}
    kaynaklar = defaultdict(list)    # key -> [{"book","page"}]
    kaynak_gorulen = defaultdict(set)
    es_anlamli = defaultdict(list)
    haric_ent = 0
    for e in ents:
        nm = (e.get("name") or "").strip()
        if not nm:
            continue
        if e.get("file") in haric:
            haric_ent += 1
            continue
        k = _fold(nm)
        names[k][nm] += 1
        types[k][e.get("type", "?")] += 1
        for d in [e.get("desc")] + list(e.get("ek_aciklamalar") or []):
            d = (d or "").strip() if isinstance(d, str) else ""
            if d and all(_fold(x) != _fold(d) for x in descs[k]):
                descs[k].append(d)
        for kk in _kaynaklari_al(e):
            _kaynak_ekle(kaynaklar[k], kaynak_gorulen[k], kk, haric)
            bk = kk.get("book")
            if bk and bk not in haric:
                books[k][bk] += 1
        for alias in (e.get("es_anlamli") or []):
            if isinstance(alias, str) and alias.strip() and alias.strip() not in es_anlamli[k]:
                es_anlamli[k].append(alias.strip())

    adj = defaultdict(list)          # key -> [(other, tip, kanit, dosya)]
    edge_books = defaultdict(Counter)
    haric_edge = 0
    for r in edges:
        fr = (r.get("from") or "").strip()
        to = (r.get("to") or "").strip()
        if not fr or not to:
            continue
        if r.get("file") in haric:
            haric_edge += 1
            continue
        fk, tk = _fold(fr), _fold(to)
        tip = r.get("type", "?")
        ev = (r.get("evidence") or "").strip()
        adj[fk].append((to, tip, ev, r.get("file", "")))
        adj[tk].append((fr, tip, ev, r.get("file", "")))
        for kk in _kaynaklari_al(r):
            for key in {fk, tk}:
                _kaynak_ekle(kaynaklar[key], kaynak_gorulen[key], kk, haric)
                bk = kk.get("book")
                if bk and bk not in haric:
                    edge_books[key][bk] += 1
    if haric:
        print(f"kimlik: {len(haric)} eser paylasim disi (kisisel/belirsiz) -> kartlara alinmadi "
              f"(varlik {haric_ent}, iliski {haric_edge})", flush=True)

    cards = []
    for k, nmc in names.items():
        name = nmc.most_common(1)[0][0]
        typ = types[k].most_common(1)[0][0]
        dlist = descs.get(k, [])
        dtext = " | ".join(dlist[:2])[:desc_chars]
        deg = len(adj.get(k, []))
        # eski suzgec (deg == 0 ve len(dtext) < 40 → atla) kaldirildi: her varlik anahtari kart olur.
        # iliskiler: kaniti olanlari one al, tekrarlari at
        seen, rel = set(), []
        for other, tip, ev, _f in sorted(adj.get(k, []), key=lambda x: (not x[2], -len(x[2]))):
            sig = (other.lower(), tip, ev[:60])
            if sig in seen:
                continue
            seen.add(sig)
            evk = ev[:edge_chars].replace("\n", " ")
            rel.append(f"{other} —[{tip}]→ {evk}" if evk else f"{other} —[{tip}]")
            if len(rel) >= max_edges:
                break
        # kaynak kitaplar: TÜM kitaplar (varlık + komşu ilişkiler; sıklık sırası, sonra ilk görülme)
        kitap_sayaci = Counter(books[k])
        kitap_sayaci.update(edge_books[k])
        for kk in kaynaklar[k]:
            bk2 = kk.get("book")
            if bk2 and bk2 not in kitap_sayaci:
                kitap_sayaci[bk2] = 0
        kaynak_kitaplar = [b for b, _ in kitap_sayaci.most_common()]
        bk = ", ".join(kaynak_kitaplar[:3])
        parts = [f"{name} ({typ})."]
        if dtext:
            parts.append(dtext + ("" if dtext.endswith((".", "!", "?")) else "."))
        if rel:
            parts.append("İlişkiler: " + "; ".join(rel) + ".")
        if bk:
            parts.append(f"Kaynak: {bk}" + (f" (+{len(kaynak_kitaplar) - 3} kitap)" if len(kaynak_kitaplar) > 3 else "") + ".")
        text = " ".join(parts)
        cards.append({
            "name": name, "type": typ, "text": text, "books": bk, "deg": deg,
            "kaynaklar": kaynaklar[k], "kaynak_kitaplar": kaynak_kitaplar,
            "kaynak_sayisi": len(kaynaklar[k]), "es_anlamli": es_anlamli[k],
        })

    # önem sırası: derece + açıklama uzunluğu (önemli olanlar başta; kesme yok)
    cards.sort(key=lambda c: (-(c["deg"] * 2 + min(len(c["text"]), 400) / 50), c["name"].lower()))
    return cards


def kartlari_kaydet(dizin, cards, eski, E_eski, yeni, Y):
    """cards.jsonl + cards.npy (float16): metni eskide olan kartın vektörü E_eski'den, yeni[j]. kartınki Y[j]'den.

    Çift birlikte yerine konur; yarıda kesilirse eskisi durur. Dönen: vektörü bozuk (NaN) kart sayısı.
    """
    yeni_yeri, nan = {i: j for j, i in enumerate(yeni)}, 0
    boyut = Y.shape[1] if Y is not None else E_eski.shape[1] if E_eski is not None else 1024
    with vd.CiftYazici(Path(dizin) / "cards.npy", Path(dizin) / "cards.jsonl", EMB_DTYPE) as cift:
        cift.append(np.empty((0, boyut), dtype=EMB_DTYPE))
        for a in range(0, len(cards), KAYIT_BLOK):
            blok = cards[a:a + KAYIT_BLOK]
            E = np.stack([Y[yeni_yeri[i]] if i in yeni_yeri else E_eski[eski[c["text"]]]
                          for i, c in enumerate(blok, a)]).astype(EMB_DTYPE)
            nan += int(np.isnan(E).any(axis=1).sum())
            cift.append(E)
            cift.extend(blok)
        cift.bitir()
    return nan


def eski_vektorler(dizin):
    """Önceki kartlar: ({metin: satır}, vektör dizisi). Eksik/uyumsuzsa ({}, None) → hepsi yeniden gömülür."""
    js, npy = Path(dizin) / "cards.jsonl", Path(dizin) / "cards.npy"
    try:
        E = np.load(npy)
        with open(js, encoding="utf-8") as f:
            metinler = [json.loads(ln)["text"] for ln in f]
    except (OSError, ValueError, KeyError):
        return {}, None
    if E.ndim != 2 or E.dtype != EMB_DTYPE or len(metinler) != E.shape[0] or not np.isfinite(E).all():
        return {}, None
    return {t: i for i, t in enumerate(metinler)}, E


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="sadece ilk N kart (test)")
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--hepsini-gom", action="store_true",
                    help="metni değişmeyen kartların eski vektörünü kullanma (embedding modeli değiştiyse)")
    ap.add_argument("--graph-sig", choices=("zorla", "kontrol"), default=None,
                    help="zorla: eski vektörleri yeniden kullanma (tam üretim); "
                         "kontrol: cards.meta.json'imzası güncel grafla aynı mı (farklıysa çıkış 1)")
    args = ap.parse_args(argv)

    OUT.mkdir(parents=True, exist_ok=True)
    if args.graph_sig == "kontrol":
        guncel = graf_imzasi(LOGS)
        eski_sig = None
        try:
            eski_sig = json.loads((OUT / META_ADI).read_text(encoding="utf-8")).get("graph_sig")
        except Exception:
            eski_sig = None
        ayni = eski_sig == guncel
        print(f"graf imzasi: {'ayni' if ayni else 'FARKLI'} | meta={eski_sig} | guncel={guncel}", flush=True)
        return 0 if ayni else 1
    if args.graph_sig == "zorla":
        args.hepsini_gom = True
    t0 = time.time()
    cards = build_cards()
    if args.limit:
        cards = cards[: args.limit]
    print(f"kart: {len(cards)} | metin ort. {sum(len(c['text']) for c in cards)//max(1,len(cards))} kar "
          f"| hazirlik {time.time()-t0:.0f} sn", flush=True)

    if args.limit:
        with open(OUT / "cards.jsonl", "w", encoding="utf-8") as f:
            for c in cards:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
        print("limit modu: embedding atlandi", flush=True)
        return
    eski, E_eski = ({}, None) if args.hepsini_gom else eski_vektorler(OUT)
    texts = [c["text"] for c in cards]
    yeni = [i for i, t in enumerate(texts) if t not in eski]
    print(f"vektor: {len(texts) - len(yeni)} kart eskisinden, {len(yeni)} kart yeniden gomulecek", flush=True)

    t1 = time.time()
    Y = None
    if yeni:
        import torch
        from sentence_transformers import SentenceTransformer
        print("GPU:", torch.cuda.get_device_name(0) if torch.cuda.is_available() else "YOK",
              "| cihaz:", kp.device(), flush=True)
        uygun, bellek_mesaji = kp.agir_is_denetimi("bilgi kartlari")
        if not uygun:
            print(f"HATA: {bellek_mesaji}", file=sys.stderr, flush=True)
            raise SystemExit(3)
        m = SentenceTransformer(str(MODEL or kp.embedding_model_dir()), device=kp.device())
        if kp.device() == "cuda":
            m.half()
        m.max_seq_length = 512
        Y = m.encode([texts[i] for i in yeni], batch_size=args.batch_size, normalize_embeddings=True,
                     show_progress_bar=False).astype(np.float32)
    nan = kartlari_kaydet(OUT, cards, eski, E_eski, yeni, Y)
    meta_yaz(OUT, graf_imzasi(LOGS), kart_sayisi=len(cards))
    npy_mb = (OUT / "cards.npy").stat().st_size / 1048576
    print(f"embedding: {len(cards)} kart | {npy_mb:.1f} MB | NaN {nan} | "
          f"{time.time()-t1:.0f} sn | toplam {time.time()-t0:.0f} sn", flush=True)
    print("BITTI:", OUT / "cards.npy", flush=True)


if __name__ == "__main__":
    raise SystemExit(main() or 0)

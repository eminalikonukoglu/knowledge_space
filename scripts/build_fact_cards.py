"""KOVAN — Kaldıraç 3: varlık fact-card üretici (graf → kart + embedding).

Girdi : outputs/logs/graph_entities_clean.jsonl + graph_edges_clean.jsonl
Çıktı : index/fact_cards/cards.jsonl  (her satır: {"name","type","text","books","deg"})
        index/fact_cards/cards.pages.tsv (opsiyonel yan dosya; kart_sayfa.py üretir —
                                          kart adı → kitap:sayfa önerileri; bu script yazmaz)
        index/fact_cards/cards.npy    (float16, bge-m3 1024d; satır sırası = cards.jsonl)

Kart = varlık adı + tip + açıklama(lar) + en iyi ilişkiler (kanıt kısaltmalı) + kaynak kitaplar.
Seçim: TÜM varlıklar (eski "deg >= 1 veya açıklama >= 40 kar" süzgeci kaldırıldı). Varlıklar
eskisi gibi `name.lower()` ile gruplanır (aynı adın büyük/küçük harf varyantları tek kartta;
88.000 kayıt → 86.171 kart). İlişkisiz/kısa açıklamalı varlıklarda da metin anlamlıdır:
"ad (tip). [açıklama.] [Kaynak: kitaplar.]".
Embedding float16 kaydedilir (dosya ~yarı boyut; ask_kovan.py float16 mmap'i destekler).

Kullanım: py build_fact_cards.py [--limit N]   (limit: sadece ilk N kart — hızlı test)
"""
import argparse, json, sys, time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root()
LOGS = ROOT / "outputs" / "logs"
OUT = ROOT / "index" / "fact_cards"
MODEL = kp.resolve_model_dir(kp.MODEL_EMB_REPO, default=None)
EMB_DTYPE = np.float16          # cards.npy dtype'i (float32 → float16: ~340 MB → ~170 MB)


def load_jsonl(p):
    rows, bad = [], 0
    with open(p, encoding="utf-8", errors="replace") as f:
        for ln in f:
            try:
                rows.append(json.loads(ln))
            except Exception:
                bad += 1
    return rows, bad


def build_cards(max_edges=5, edge_chars=110, desc_chars=260, logs_dir=None):
    logs = Path(logs_dir) if logs_dir is not None else LOGS
    ents, ebad = load_jsonl(logs / "graph_entities_clean.jsonl")
    edges, rbad = load_jsonl(logs / "graph_edges_clean.jsonl")
    print(f"okunan: varlik {len(ents)} (bozuk {ebad}) | iliski {len(edges)} (bozuk {rbad})", flush=True)

    names = defaultdict(Counter)     # key -> isim varyantlari
    types = defaultdict(Counter)
    descs = defaultdict(list)
    books = defaultdict(Counter)
    for e in ents:
        nm = (e.get("name") or "").strip()
        if not nm:
            continue
        k = nm.lower()
        names[k][nm] += 1
        types[k][e.get("type", "?")] += 1
        d = (e.get("desc") or "").strip()
        if d and d not in descs[k]:
            descs[k].append(d)
        if e.get("file"):
            books[k][e["file"]] += 1

    adj = defaultdict(list)          # key -> [(other, tip, kanit, dosya)]
    for r in edges:
        fr = (r.get("from") or "").strip()
        to = (r.get("to") or "").strip()
        if not fr or not to:
            continue
        fk, tk = fr.lower(), to.lower()
        tip = r.get("type", "?")
        ev = (r.get("evidence") or "").strip()
        adj[fk].append((to, tip, ev, r.get("file", "")))
        adj[tk].append((fr, tip, ev, r.get("file", "")))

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
        bk = ", ".join(b for b, _ in books[k].most_common(3))
        parts = [f"{name} ({typ})."]
        if dtext:
            parts.append(dtext + ("" if dtext.endswith((".", "!", "?")) else "."))
        if rel:
            parts.append("İlişkiler: " + "; ".join(rel) + ".")
        if bk:
            parts.append(f"Kaynak: {bk}.")
        text = " ".join(parts)
        cards.append({"name": name, "type": typ, "text": text, "books": bk, "deg": deg})

    # önem sırası: derece + açıklama uzunluğu (önemli olanlar başta; kesme yok)
    cards.sort(key=lambda c: (-(c["deg"] * 2 + min(len(c["text"]), 400) / 50), c["name"].lower()))
    return cards


def save_card_vectors(path, E):
    """Kart vektörlerini EMB_DTYPE (float16) olarak kaydeder; kaydedilen diziyi döndürür."""
    E16 = np.asarray(E, dtype=EMB_DTYPE)
    np.save(path, E16)
    return E16


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="sadece ilk N kart (test)")
    ap.add_argument("--batch-size", type=int, default=64)
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    cards = build_cards()
    if args.limit:
        cards = cards[: args.limit]
    print(f"kart: {len(cards)} | metin ort. {sum(len(c['text']) for c in cards)//max(1,len(cards))} kar "
          f"| hazirlik {time.time()-t0:.0f} sn", flush=True)

    with open(OUT / "cards.jsonl", "w", encoding="utf-8") as f:
        for c in cards:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    if args.limit:
        print("limit modu: embedding atlandi", flush=True)
        return

    import torch
    from sentence_transformers import SentenceTransformer
    print("GPU:", torch.cuda.get_device_name(0) if torch.cuda.is_available() else "YOK",
          "| cihaz:", kp.device(), flush=True)
    m = SentenceTransformer(str(MODEL or kp.embedding_model_dir()), device=kp.device())
    m.max_seq_length = 512
    texts = [c["text"] for c in cards]
    t1 = time.time()
    E = m.encode(texts, batch_size=args.batch_size, normalize_embeddings=True,
                 show_progress_bar=False).astype(np.float32)
    E16 = save_card_vectors(OUT / "cards.npy", E)
    npy_mb = (OUT / "cards.npy").stat().st_size / 1048576
    nan = int(np.isnan(E16).sum())
    print(f"embedding: {E16.shape} dtype {E16.dtype} | {npy_mb:.1f} MB | NaN {nan} | "
          f"{time.time()-t1:.0f} sn | toplam {time.time()-t0:.0f} sn", flush=True)
    print(f"dogrulama: cards.jsonl {len(cards)} satir · cards.npy {E16.shape[0]} satir · esit={len(cards) == E16.shape[0]}",
          flush=True)
    print("BITTI:", OUT / "cards.npy", flush=True)


if __name__ == "__main__":
    main()

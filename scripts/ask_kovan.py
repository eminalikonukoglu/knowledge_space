"""KOVAN — uçtan uca cevap hattı (Faz 1 demo).

soru -> bge-m3 vektor arama (top 24) -> bge-reranker (top 5)
     -> LLM'e alintili pasajlar -> cevap + kaynak listesi

Kullanim:
  py ask_kovan.py "soru"            (tek soru)
  py ask_kovan.py --eval            (altin soru setini kos -> cevap_raporu.md)
"""
import json, re, sys, time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root()
IDXD = ROOT / "index" / "vector"
OUTD = ROOT / "outputs" / "testler"
CARDSD = ROOT / "index" / "fact_cards"
# Model yollari kovan_paths'ten (snapshot hash'i sabitlenmez); yoksa import kirilmaz,
# model yuklenirken acik hata verilir.
MODEL_EMB = kp.resolve_model_dir(kp.MODEL_EMB_REPO, default=None)
MODEL_RR = None  # ilklemede bulunur (kp.reranker_model_dir)
_CARDS = None     # (embeddings, meta) tembel yuklenir
_CARD_SIM_CHUNK = 8192  # cards.npy (float16 mmap) benzerlik hesabi: blok blok float32'ye cevrilir

def rerank_model():
    global MODEL_RR
    if MODEL_RR is None:
        from sentence_transformers import CrossEncoder
        rr_dir = str(kp.reranker_model_dir())
        MODEL_RR = CrossEncoder(rr_dir, device=kp.device(), max_length=512)
    return MODEL_RR

_MODEL_EMB_OBJ = None

def emb_model():
    global _MODEL_EMB_OBJ
    if _MODEL_EMB_OBJ is None:
        from sentence_transformers import SentenceTransformer
        emb_dir = str(MODEL_EMB or kp.embedding_model_dir())
        _MODEL_EMB_OBJ = SentenceTransformer(emb_dir, device=kp.device())
        _MODEL_EMB_OBJ.max_seq_length = 512
    return _MODEL_EMB_OBJ

def retrieve(q, top_k=5, cand=24):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    E = np.load(IDXD / "_all.npy")
    meta = [json.loads(l) for l in open(IDXD / "_all.meta.jsonl", encoding="utf-8")]
    m = emb_model()
    qv = m.encode([q], normalize_embeddings=True).astype(np.float32)[0]
    sims = E @ qv
    top = np.argsort(-sims)[:cand]
    pairs = [(q, meta[i]["text"]) for i in top]
    rr = rerank_model()
    scores = rr.predict(pairs, show_progress_bar=False)
    order = np.argsort(-np.asarray(scores))[:top_k]
    return [(meta[top[i]], float(scores[i])) for i in order]

def _cards_data():
    """Kaldıraç 3: fact-card indeksi (cards.npy + cards.jsonl) — yoksa None.

    cards.npy float16 (veya eski float32) olabilir; mmap ile okunur, satır sırası cards.jsonl ile aynıdır.
    """
    global _CARDS
    if _CARDS is None:
        npy = CARDSD / "cards.npy"
        js = CARDSD / "cards.jsonl"
        if not (npy.exists() and js.exists()):
            _CARDS = (None, None)
        else:
            E = np.load(npy, mmap_mode="r")
            with open(js, encoding="utf-8") as f:
                meta = [json.loads(l) for l in f]
            _CARDS = (E, meta)
    return _CARDS

def _card_sims(E, qv, chunk=_CARD_SIM_CHUNK):
    """E (n×d, mmap; float16/float32) @ qv (float32) → float32 benzerlik vektoru.

    Blok blok float32'ye çevrilir: float16 mmap tümüyle belleğe yüklenmez, matmul float32'de yapılır.
    """
    n = int(E.shape[0])
    out = np.empty(n, dtype=np.float32)
    step = max(1, int(chunk))
    for s in range(0, n, step):
        blk = np.asarray(E[s:s + step], dtype=np.float32)
        out[s:s + blk.shape[0]] = blk @ qv
    return out

def retrieve_cards(q, top_k=3, cand=12, esik=0.05):
    """Soruya en yakin graf varlik kartlari: embed -> on-secim -> rerank -> esik."""
    E, meta = _cards_data()
    if E is None:
        return []
    m = emb_model()
    qv = m.encode([q], normalize_embeddings=True).astype(np.float32)[0]
    sims = _card_sims(E, qv)
    top = np.argsort(-sims)[:cand]
    rr = rerank_model()
    scores = rr.predict([(q, meta[i]["text"]) for i in top], show_progress_bar=False)
    order = np.argsort(-np.asarray(scores))[:top_k]
    return [(meta[top[i]], float(scores[i])) for i in order if float(scores[i]) >= esik]

def _persona():
    p = ROOT / "persona.md"
    return p.read_text(encoding="utf-8").strip() if p.exists() else ""

def answer(q, hits, cards=None):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from kovan_llm import KovanLLM
    if cards is None:
        try:
            cards = retrieve_cards(q)
        except Exception:
            cards = []
    blocks = []
    for i, (mt, sc) in enumerate(hits, 1):
        src = f"{mt['book']} s.{mt['p0']}-{mt['p1']}" if mt["p0"] else f"{mt['book']}"
        blocks.append(f"[K{i}] ({src}) {mt['text']}")
    gblocks = []
    for j, (cd, cs) in enumerate(cards, 1):
        gblocks.append(f"[G{j}] ({cd['name']} — {cd['type']}; kaynak: {cd.get('books', '')}) {cd['text']}")
    persona = _persona()
    gorev = ("GOREV: Asagidaki kaynak parcalarina DAYANARAK soruyu cevapla. "
             "Cevabinda kullandigin parcalari [K1], [K2] gibi isaret et. "
             "Graf bilgi kartlari ([G1], [G2]...) yapisal ozet sunar; onlardan yararlanirsan [G#] ile isaret et. "
             "Kaynaklarda olmayan bilgiyi uydurma; yoksa 'kaynaklarda yok' de. "
             "Kaynak gostergesi olarak daima [K1]/[K2]... (ve gerekirse [G1]...) bicimini kullan.")
    parts = []
    if persona:
        parts.append(persona + "\n\n---")
    parts.append(gorev)
    parts.append("\n\n".join(blocks))
    if gblocks:
        parts.append("GRAF BILGI KARTLARI:\n" + "\n".join(gblocks))
    parts.append(f"SORU: {q}")
    prompt = "\n\n".join(parts)
    r = KovanLLM().ask(prompt)
    return r.get("text", ""), r.get("seconds")

def run_one(q):
    t0 = time.time()
    hits = retrieve(q)
    cards = retrieve_cards(q)
    txt, secs = answer(q, hits, cards)
    print(f"\n== {q}\n{txt[:900]}\n[Kaynaklar]")
    for i, (mt, sc) in enumerate(hits, 1):
        src = f"{mt['book']} s.{mt['p0']}-{mt['p1']}" if mt["p0"] else mt["book"]
        print(f"  K{i} {src} rr={sc:.2f}")
    for j, (cd, cs) in enumerate(cards, 1):
        print(f"  G{j} {cd['name']} ({cd['type']}) rr={cs:.2f}")
    print(f"(arama+cevap {time.time()-t0:.0f} sn, llm {secs} sn)")

def main():
    OUTD.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) > 1 and sys.argv[1] != "--eval":
        run_one(sys.argv[1])
        return
    import yaml
    qs = yaml.safe_load(open(ROOT / "eval" / "questions.yaml", encoding="utf-8"))
    lines = ["# Altin Soru Cevap Raporu (Faz 1 demo)", ""]
    for q in qs:
        print("###", q["id"], flush=True)
        hits = retrieve(q["soru"])
        cards = retrieve_cards(q["soru"])
        txt, secs = answer(q["soru"], hits, cards)
        lines += [f"## [{q['id']}] {q['soru']}", "", txt, "", "Kaynaklar:"]
        for i, (mt, sc) in enumerate(hits, 1):
            src = f"{mt['book']} s.{mt['p0']}-{mt['p1']}" if mt["p0"] else mt["book"]
            lines.append(f"- K{i} {src} rr={sc:.2f}")
        for j, (cd, cs) in enumerate(cards, 1):
            lines.append(f"- G{j} {cd['name']} ({cd['type']}) rr={cs:.2f}")
        lines.append("")
    rp = OUTD / "cevap_raporu.md"
    rp.write_text("\n".join(lines), encoding="utf-8")
    print("rapor:", rp)

if __name__ == "__main__":
    main()

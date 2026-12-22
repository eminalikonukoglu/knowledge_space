"""KOVAN — uçtan uca cevap hattı (Faz 1 demo).

soru -> bge-m3 vektor arama (top 24) -> bge-reranker (500/250 kar pencere max, top 5)
     -> LLM'e alintili pasajlar (baglam butcesi ~4000/8000 token) -> cevap + kaynak listesi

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

# Prompt baglam butcesi (6. tur, P0-1): tam metin meta artik 500 kar degil; LLM'e giden baglam
# chunk basina ~1800 kar ile sinirlanir ve toplam tahmini token (kar/4) hedef/sert tavanla korunur.
CHUNK_MAX_KAR = 1800      # chunk basina prompt'a girecek en fazla karakter
CHUNK_BAS_KAR = 1200      # uzun chunk'ta korunan bas
CHUNK_SON_KAR = 500       # uzun chunk'ta korunan son
BAGLAM_HEDEF_TOKEN = 4000 # hedef baglam butcesi (tahmini token = kar/4; kartlar dahil)
BAGLAM_SERT_TOKEN = 8000  # sert tavan: asla asilmaz
KAR_PER_TOKEN = 4

# Reranker pencere duzeltmesi (Dalga C): tam metin meta sonrasi CrossEncoder(max_length=512) uzun
# chunk'ta skorlari cokertiyordu (xtra17: 0.8461 -> 0.0213). Her aday W=500 kar / adim=250 kar
# pencerelere bolunur, tum (soru, pencere) ciftleri tek predict'te skorlanir; aday skoru = max.
RERANK_PENCERE_KAR = 500
RERANK_ADIM_KAR = 250

def pencere_bol(text, W=RERANK_PENCERE_KAR, stride=RERANK_ADIM_KAR):
    """Metni W karakterlik, stride adimli kayan pencerelere boler (reranker icin).

    - len(text) <= W ise [text] (bos metin -> [""]).
    - Degilse start = 0, stride, 2*stride, ...; her pencere text[start:start+W]; son pencere
      metnin sonunu icerir (start + W >= len(text) olunca durur; sonsuz dongu yok).
    - Orn. 1200 kar, W=500, stride=250 -> 4 pencere: 0-500, 250-750, 500-1000, 750-1200.
    """
    W, stride = int(W), int(stride)
    if W <= 0 or stride <= 0:
        raise ValueError(f"W ve stride pozitif olmali: W={W}, stride={stride}")
    text = text or ""
    n = len(text)
    if n <= W:
        return [text]
    out = []
    start = 0
    while start < n:
        out.append(text[start:start + W])
        if start + W >= n:
            return out
        start += stride
    # buraya yalnizca stride >= W ise (atlamali) gelinir: son pencere metnin sonunu kapsasin
    if out:
        son = text[max(0, n - W):n]
        if son != out[-1]:
            out.append(son)
    return out

def rerank_puanla(rr, q, metinler):
    """Reranker'i pencere bazli calistirir (saf yardimci; rr.predict disinda yan etki yok).

    Her metin pencere_bol ile W=500/adim=250 pencerelere bolunur; tum (q, pencere) ciftleri TEK
    rr.predict(pairs, show_progress_bar=False) cagrisinda skorlanir. Donen skor her metin icin
    pencerelerinin MAKSIMUMUDUR (uzun chunk'in kuyrugundaki kanit 512 token sinirina takilmaz).
    Donen: float listesi, uzunluk = len(metinler).
    """
    metinler = list(metinler)
    if not metinler:
        return []
    pairs, araliklar = [], []
    for metin in metinler:
        parcalar = pencere_bol(metin)
        bas = len(pairs)
        pairs.extend((q, p) for p in parcalar)
        araliklar.append((bas, len(pairs)))
    ham = rr.predict(pairs, show_progress_bar=False)
    ham = np.asarray(ham, dtype=np.float32).reshape(-1)
    out = []
    for bas, son in araliklar:
        out.append(float(ham[bas:son].max()) if son > bas else 0.0)
    return out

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
    with open(IDXD / "_all.meta.jsonl", encoding="utf-8") as f:
        meta = [json.loads(l) for l in f if l.strip()]
    if len(meta) != int(E.shape[0]):
        raise ValueError(f"_all.meta.jsonl satir sayisi ({len(meta)}) != _all.npy satir sayisi ({E.shape[0]})")
    m = emb_model()
    qv = m.encode([q], normalize_embeddings=True).astype(np.float32)[0]
    sims = E @ qv
    top = np.argsort(-sims)[:cand]
    rr = rerank_model()
    texts = [meta[i]["text"] for i in top]
    scores = rerank_puanla(rr, q, texts)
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
    texts = [meta[i]["text"] for i in top]
    scores = rerank_puanla(rr, q, texts)
    order = np.argsort(-np.asarray(scores))[:top_k]
    return [(meta[top[i]], float(scores[i])) for i in order if float(scores[i]) >= esik]

def _persona():
    p = ROOT / "persona.md"
    return p.read_text(encoding="utf-8").strip() if p.exists() else ""

GOREV_METNI = ("GOREV: Asagidaki kaynak parcalarina DAYANARAK soruyu cevapla. "
               "Cevabinda kullandigin parcalari [K1], [K2] gibi isaret et. "
               "Graf bilgi kartlari ([G1], [G2]...) yapisal ozet sunar; onlardan yararlanirsan [G#] ile isaret et. "
               "Kaynaklarda olmayan bilgiyi uydurma; yoksa 'kaynaklarda yok' de. "
               "Kaynak gostergesi olarak daima [K1]/[K2]... (ve gerekirse [G1]...) bicimini kullan.")

def _chunk_kirp(metin, max_kar=CHUNK_MAX_KAR, bas=CHUNK_BAS_KAR, son=CHUNK_SON_KAR):
    """Chunk metnini prompt icin kirpar: kisa chunk TAM; uzun chunk bas 1200 + "\\n…\\n" + son 500."""
    metin = metin or ""
    if len(metin) <= max_kar:
        return metin
    return metin[:bas] + "\n…\n" + metin[-son:]

def _tahmini_token(kar):
    """Kaba token tahmini: karakter / 4 (yukari yuvarlanir)."""
    return (int(kar) + KAR_PER_TOKEN - 1) // KAR_PER_TOKEN

def _baglam_kur(hits, cards=None, hedef_token=BAGLAM_HEDEF_TOKEN, sert_token=BAGLAM_SERT_TOKEN):
    """LLM prompt baglamini (K ve G bloklarini) butceye gore kurar (saf; model/LLM cagirmaz).

    - Chunk basina en cok ~1800 kar: kisa chunk tam, uzun chunk bas 1200 + "\\n…\\n" + son 500.
    - Tahmini token = toplam baglam karakteri / 4 (blok etiketleri ve kartlar dahil).
    - Hedef ~4000 token: asilirsa en dusuk skorlu chunk/kart (siralamanin sonu) disarida birakilir;
      en iyi chunk (K1) korunur, kartlar da dusuk skorluysa dusurulebilir. Sert tavan 8000 token.
    - Kalan bloklar sirasi korunur ve [K1]..[Kn] / [G1]..[Gm] olarak ardil numaralanir.
    Donen: {"bloklar", "gbloklar", "tahmini_token", "kar", "hit_sayisi", "kart_sayisi",
            "hit_toplam", "kart_toplam"}
    """
    hits = list(hits or [])
    cards = list(cards or [])
    h_parca = []
    for mt, _sc in hits:
        src = f"{mt['book']} s.{mt['p0']}-{mt['p1']}" if mt.get("p0") else f"{mt['book']}"
        h_parca.append((src, _chunk_kirp(mt.get("text", ""))))
    g_parca = []
    for cd, _cs in cards:
        g_parca.append((f"({cd['name']} — {cd['type']}; kaynak: {cd.get('books', '')})", cd.get("text", "")))

    def _skor(x):
        try:
            return float(x[1])
        except Exception:
            return 0.0
    h_skor = [_skor(x) for x in hits]
    c_skor = [_skor(x) for x in cards]
    h_aktif = [True] * len(h_parca)
    g_aktif = [True] * len(g_parca)

    def _bloklari_kur():
        bloklar = []
        n = 0
        for i, a in enumerate(h_aktif):
            if a:
                n += 1
                src, txt = h_parca[i]
                bloklar.append(f"[K{n}] ({src}) {txt}")
        gbloklar = []
        m = 0
        for j, a in enumerate(g_aktif):
            if a:
                m += 1
                etiket, txt = g_parca[j]
                gbloklar.append(f"[G{m}] {etiket} {txt}")
        return bloklar, gbloklar

    def _kar_hesap():
        bloklar, gbloklar = _bloklari_kur()
        tumu = bloklar + gbloklar
        return sum(len(x) for x in tumu) + 2 * max(0, len(tumu) - 1)

    def _dusur():
        adaylar = []
        for i, a in enumerate(h_aktif):
            if a and i > 0:  # en iyi chunk (K1) korunur
                adaylar.append((h_skor[i], 1, -i))
        for j, a in enumerate(g_aktif):
            if a:
                adaylar.append((c_skor[j], 0, -j))  # esitlikte kart once, sonra sonda olan duser
        if not adaylar:
            return False
        _skor_d, tur, neg = min(adaylar)
        idx = -neg
        if tur == 0:
            g_aktif[idx] = False
        else:
            h_aktif[idx] = False
        return True

    while _tahmini_token(_kar_hesap()) > hedef_token:
        if not _dusur():
            break
    while _tahmini_token(_kar_hesap()) > sert_token:
        if not _dusur():
            # yalniz K1 kaldi: metnini sert tavanin altina kirp (normalde olmaz; guvenlik)
            for i, a in enumerate(h_aktif):
                if a:
                    src, txt = h_parca[i]
                    izin = max(0, sert_token * KAR_PER_TOKEN - len(f"[K1] ({src}) "))
                    if len(txt) > izin:
                        h_parca[i] = (src, txt[:izin])
            break
    bloklar, gbloklar = _bloklari_kur()
    tumu = bloklar + gbloklar
    kar = sum(len(x) for x in tumu) + 2 * max(0, len(tumu) - 1)
    return {"bloklar": bloklar, "gbloklar": gbloklar, "tahmini_token": _tahmini_token(kar),
            "kar": int(kar), "hit_sayisi": len(bloklar), "kart_sayisi": len(gbloklar),
            "hit_toplam": len(hits), "kart_toplam": len(cards)}

def _prompt_kur(q, hits, cards=None, persona=""):
    """LLM prompt'unu kurar (saf; LLM cagirmaz). Cikti bicimi eski answer() ile aynidir."""
    baglam = _baglam_kur(hits, cards)
    parts = []
    if persona:
        parts.append(persona + "\n\n---")
    parts.append(GOREV_METNI)
    parts.append("\n\n".join(baglam["bloklar"]))
    if baglam["gbloklar"]:
        parts.append("GRAF BILGI KARTLARI:\n" + "\n".join(baglam["gbloklar"]))
    parts.append(f"SORU: {q}")
    return "\n\n".join(parts)

def answer(q, hits, cards=None):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from kovan_llm import KovanLLM
    if cards is None:
        try:
            cards = retrieve_cards(q)
        except Exception:
            cards = []
    prompt = _prompt_kur(q, hits, cards, _persona())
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

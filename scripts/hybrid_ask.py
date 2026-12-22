"""KOVAN — Hibrit yönlendirici (Faz 2 / D7): KOVAN native -> LightRAG fallback.

Akis:
  1) ask_kovan.retrieve() (bge-m3 vektor + bge-reranker) -> en iyi rerank (rr) skoru
  2) rr >= esik : KOVAN native cevap            [MOTOR: KOVAN-native]
  3) rr <  esik : LightRAG hybrid sorguya dus   [MOTOR: LightRAG-fallback (en iyi rr=X)]
     - LR cevabi ret imzasi tasiyorsa (lr_red_mi: "bilgi bulunmamaktadir",
       "yanitlayamiyorum", "do not have enough information" ...)
                                     -> [MOTOR: RED — kaynak yetersiz]
  Etiket cevabin BASINA eklenir (kaynaksiz okuma icin).

Esik (etkin_esik() — calisma aninda cozulur, oncelik sirasi):
  1) KOVAN_RR_ESIK ortam degiskeni (sonlu float; test/elle override)
  2) <ROOT>/outputs/logs/esik_kalibrasyon.json -> "onerilen_esik"
     (esik_kalibrasyon.py uretir; gecerli sayi ve 0.02-0.50 araliginda ise)
  3) varsayilan RR_ESIK = 0.15
  Dosya yoksa/bozuksa/gecersizse sessizce 0.15'e dusulur. Modul import edilirken
  dosya okunmaz (ilk etkin_esik() cagrisinda okunur); boylece import asla cokmez.

Kullanim:
  py hybrid_ask.py "soru"       (tek soru)
  py hybrid_ask.py --eval       (tum altin sorular -> outputs/testler/hibrit_eval.md)
"""
import argparse, asyncio, json, os, re, sys, time, unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root()
OUTD = ROOT / "outputs" / "testler"
RR_ESIK = 0.15  # varsayilan esik (env ve kalibrasyon dosyasi yoksa)
RR_ESIK_ENV = "KOVAN_RR_ESIK"
RR_ESIK_DOSYA = Path("outputs") / "logs" / "esik_kalibrasyon.json"
RR_ESIK_ARALIK = (0.02, 0.50)  # kalibrasyon dosyasindan kabul edilen onerilen_esik araligi


def _esik_sayi(v):
    """Sonlu float degerlendir (virgul de kabul); gecersizse None."""
    try:
        x = float(str(v).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None
    if x != x or x in (float("inf"), float("-inf")):
        return None
    return x


def kalibrasyon_esigi(root=None):
    """<root>/outputs/logs/esik_kalibrasyon.json -> onerilen_esik (gecerliyse) yoksa None."""
    try:
        kok = Path(root) if root is not None else ROOT
        p = kok / RR_ESIK_DOSYA
        if not p.is_file():
            return None
        veri = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(veri, dict):
            return None
        x = _esik_sayi(veri.get("onerilen_esik"))
        if x is None or not (RR_ESIK_ARALIK[0] <= x <= RR_ESIK_ARALIK[1]):
            return None
        return x
    except Exception:
        return None


def esik_coz(root=None, varsayilan=None):
    """(etkin_esik, kaynak): KOVAN_RR_ESIK env > kalibrasyon dosyasi > RR_ESIK (0.15)."""
    taban = RR_ESIK if varsayilan is None else float(varsayilan)
    env = os.environ.get(RR_ESIK_ENV)
    if env is not None and str(env).strip() != "":
        x = _esik_sayi(env)
        if x is not None:
            return x, "env"
    x = kalibrasyon_esigi(root)
    if x is not None:
        return x, "kalibrasyon"
    return taban, "varsayilan"


def etkin_esik(root=None):
    """ask_hibrit'in kullandigi etkin rr esigi (float)."""
    return esik_coz(root)[0]

# --- LightRAG ret (RED) imzalari ---------------------------------------------
# LightRAG cevabi reddettiginde bunu genelde cevabin BASINDA soyler; imzalar
# yalnizca ilk LR_RED_PENCERE karakterde aranir. Boylece kaynakli bir cevabin
# ortasinda/sonunda gecen "bu yontem onerilmiyor" ya da "... parcalarda yer
# almamaktadir [K4]" gibi ifadeler yanlislikla RED sayilmaz.
LR_RED_PENCERE = 500

# Turkce I/İ -> i (casefold sonrasi İ = "i" + U+0307; NFKD diakritikleri sadelestirir)
_TR_HARF = str.maketrans({"ı": "i", "İ": "i"})


def _lr_norm(s):
    """Karsilastirma icin normalize: kucuk harf, ASCII (I/İ/ı -> i), tek bosluk."""
    s = s if isinstance(s, str) else str(s or "")
    s = s.casefold().translate(_TR_HARF).replace("\u0307", "")
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("`", "'")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip()


# "bilgi/veri ..." oznesi (Turkce ekler: bilgisi, bilgiye, veriler, ...)
_BILGI_AD = r"(?:bilgi\w*|veri(?:si|leri|ler|ye|yi|de|den|nin)?|kayit\w*|aciklama\w*|detay\w*|ayrinti\w*)"
# "baglam/kaynak/metin ..." oznesi (kaynaklarda, baglamda, ...)
_BAGLAM_AD = r"(?:baglam\w*|kaynak\w*|metin\w*|dokuman\w*|belge\w*|icerik\w*)"

# Kaliplar _lr_norm() ciktisi uzerinde calisir (ASCII kucuk harf).
LR_RED_KALIPLAR = (
    # --- Turkce: "bilgi bulunmamaktadir / bilgisi bulunmuyor / bilgi yok / bilgi icermiyor" ---
    r"\b" + _BILGI_AD + r"\s+(?:bulunmamakta\w*|bulunmamis\w*|bulunmuyor\w*|bulunamama\w*|bulunamadi\w*"
    r"|yok(?:tur|tu|mus|mudur)?\b|mevcut degil\w*|icermemekte\w*|icermiyor\w*|icermez\b"
    r"|saglanmamis\w*|saglanmamakta\w*|saglamiyor\w*|verilmemis\w*|verilmemekte\w*|vermiyor\w*"
    r"|sunulmamis\w*|sunmamakta\w*|sunmuyor\w*|rastlanmamakta\w*|rastlanmiyor\w*|rastlanmadi\w*"
    r"|yer almamakta\w*|yer almiyor\w*|yer almamis\w*)",
    # "yeterli bilgiye sahip degilim" / "yeterli bilgim yok"
    r"\byeterli\s+bilgi\w*\s+(?:sahip\s+degil\w*|yok\w*|bulunmamakta\w*|bulunmuyor\w*)",
    # "sorunun cevabi baglamda bulunmamaktadir / cevap bulunamadi"
    r"\bcevap\w*\s+(?:bulunmamakta\w*|bulunmuyor\w*|bulunamiyor\w*|bulunamadi\w*|yok(?:tur)?\b|mevcut degil\w*)",
    # "saglanan baglam/kaynaklar ... icermemektedir / yer almamaktadir / bahsedilmemektedir"
    r"\b" + _BAGLAM_AD + r"\b[^.]{0,80}?\b(?:icermemekte\w*|icermiyor\w*|bulunmamakta\w*|bulunmuyor\w*"
    r"|yer almamakta\w*|yer almiyor\w*|yer verilmemekte\w*|yer verilmiyor\w*"
    r"|bahsedilmemekte\w*|bahsedilmiyor\w*|deginilmemekte\w*|deginilmiyor\w*"
    r"|soz edilmemekte\w*|soz edilmiyor\w*)",
    # "saglanan bilgiler bu soruyu yanitlamak icin yeterli degildir"
    r"\b(?:bilgi\w*|veri\w*|kaynak\w*|baglam\w*|icerik\w*)\b[^.]{0,60}?\b(?:yeterli|yeterince)\s+degil\w*",
    # "yanitlayamiyorum / cevaplayamiyorum / yanit veremem / cevap veremiyorum ..."
    r"\b(?:yanitlayamiyorum|yanitlayamam|yanitlayamadim|yanitlayamayacagim|yanitlayamayiz|yanitlayamiyoruz"
    r"|cevaplayamiyorum|cevaplayamam|cevaplayamadim|cevaplayamayacagim|cevaplayamayiz|cevaplayamiyoruz)\b",
    r"\b(?:yanit|cevap)\s+(?:veremem|veremiyorum|veremeyecegim|veremeyiz|veremiyoruz|veremezdim"
    r"|verilememekte\w*|verilemiyor\w*)\b",
    r"\b(?:veremem|veremiyorum)\b",
    r"\b(?:yanitlanam\w*|cevaplanam\w*)\b",
    r"\b(?:ulasilamamakta\w*|ulasilamiyor\w*|ulasilamadi\w*|erisilememekte\w*|erisilemiyor\w*)\b",
    # --- Ingilizce: "do not have enough information", "does not contain any information" ---
    r"\b(?:do not|don't|does not|doesn't|did not|didn't)\s+have\s+"
    r"(?:(?:enough|sufficient|any|necessary|adequate|the|the necessary|relevant)\s+)?(?:information|data|details?)\b",
    r"\b(?:do not|don't|does not|doesn't|did not|didn't)\s+(?:contain|provide|include|offer|give|yield|present|supply)\s+"
    r"(?:any\s+|enough\s+|sufficient\s+|the\s+|relevant\s+|specific\s+|such\s+|this\s+|that\s+)?(?:information|data|details?)\b",
    r"\b(?:context|information|documents?|text|passages?|sources?|materials?)\s+(?:does|do)\s+not\s+"
    r"(?:mention|contain|include|provide|discuss|address|cover|state)\b",
    r"\bno\s+(?:relevant|sufficient|enough|specific|useful|such|additional|further|direct)?\s*(?:information|data|details?|mention)\b",
    r"\b(?:not\s+enough|not\s+sufficient|insufficient|inadequate)\s+(?:information|data|details?)\b",
    r"\b(?:context|information|data|documents?|text)\b[^.]{0,40}?\b(?:is|are|was|were)\s+"
    r"(?:insufficient|inadequate|not\s+sufficient|not\s+enough)\b",
    # "cannot answer", "can't answer", "unable to answer", "not able to provide an answer"
    r"\b(?:cannot|can't|can not|could not|couldn't|unable to|not able to)\s+(?:answer|be answered"
    r"|provide\s+(?:an?\s+|any\s+|a\s+direct\s+|a\s+definitive\s+|a\s+clear\s+|a\s+specific\s+)?answer"
    r"|give\s+(?:an?\s+|any\s+|a\s+direct\s+|a\s+definitive\s+)?answer"
    r"|find\s+(?:any\s+)?(?:information|an?\s+answer|the\s+answer))\b",
    r"\bi\s+(?:am\s+)?(?:unable|not\s+able)\s+to\s+(?:answer|determine|verify|confirm|find|locate|identify|know)\b",
    r"\bi\s+(?:cannot|can't|can not|could not|couldn't|do not|don't)\s+"
    r"(?:answer|determine|verify|confirm|find|locate|identify|provide|give|offer|know|say|tell)\b",
    r"\bsorry,?\s+(?:but\s+)?i\s+(?:cannot|can't|can not|do not|don't|am unable|am not able)\b",
    r"\bi(?:'m|\s+am)\s+(?:sorry|afraid),?\s+(?:but\s+)?(?:i\s+)?(?:cannot|can't|can not|do not|don't|am unable|am not able)\b",
    # "not mentioned in the provided context" / "the information is not available"
    r"\bnot\s+(?:mentioned|discussed|addressed|covered|described|stated|specified|included|found|available)\s+in\s+"
    r"(?:the\s+|any\s+)?(?:provided|given|supplied|above|context|information|documents?|text|passages?|sources?|excerpts?|materials?|data)\b",
    r"\b(?:information|answer|details?|data)\s+(?:is|was|are|were)\s+not\s+"
    r"(?:available|provided|given|found|present|included|mentioned|contained)\b",
)
LR_RED_RE = re.compile("|".join(f"(?:{p})" for p in LR_RED_KALIPLAR))


def lr_red_mi(txt):
    """LightRAG cevabi kaynak yetersizligi retti mi? (EN + TR kaliplar, cevabin basi)."""
    return bool(LR_RED_RE.search(_lr_norm(txt)[:LR_RED_PENCERE]))


def _src(mt):
    return f"{mt['book']} s.{mt['p0']}-{mt['p1']}" if mt["p0"] else mt["book"]


def retrieve_kovan(q):
    """ask_kovan.retrieve sarici: (hits, ret_sn)."""
    import ask_kovan as ak
    t0 = time.time()
    hits = ak.retrieve(q)
    return hits, time.time() - t0


def kovan_cevap(q, hits):
    """ask_kovan.answer sarici: (text, llm_sn)."""
    import ask_kovan as ak
    return ak.answer(q, hits)


def lightrag_cevap(q):
    """lightrag_ingest.build_rag uzerinden hybrid sorgu: (text, sorgu_sn)."""
    from lightrag import QueryParam
    import lightrag_ingest as li

    async def _run():
        rag = await li.build_rag()
        try:
            t0 = time.time()
            r = await rag.aquery(q, QueryParam(mode="hybrid"))
            return str(r), time.time() - t0
        finally:
            await rag.finalize_storages()

    return asyncio.run(_run())


def ask_hibrit(q):
    """Yonlendirici: en iyi rr >= etkin_esik() ise native, degilse LightRAG.

    Etkin esik: KOVAN_RR_ESIK env > kalibrasyon dosyasi > RR_ESIK (0.15).

    Donus: {"etiket", "motor", "best_rr", "ret_s", "gen_s", "wall_s",
            "text", "sources", "fallback"}
    """
    t0 = time.time()
    hits, ret_s = retrieve_kovan(q)
    best_rr = float(hits[0][1]) if hits else 0.0
    sources = [f"{_src(mt)} (rr={sc:.2f})" for mt, sc in hits]

    if best_rr >= etkin_esik():
        txt, gen_s = kovan_cevap(q, hits)
        return {"motor": "KOVAN-native", "etiket": "[MOTOR: KOVAN-native]",
                "best_rr": best_rr, "ret_s": round(ret_s, 1), "gen_s": gen_s,
                "wall_s": round(time.time() - t0, 1), "text": txt,
                "sources": sources, "fallback": False}

    # --- fallback: kanit zayif (rr < esik) -> LightRAG ---
    # (gecici GPU/servis timeout'larina karsi tek retry)
    lr_txt, lr_s = None, None
    last_err = None
    for deneme in (1, 2):
        try:
            lr_txt, lr_s = lightrag_cevap(q)
            last_err = None
            break
        except Exception as e:
            last_err = e
            time.sleep(2)
    if last_err is not None:
        e = last_err
        return {"motor": "HATA-LightRAG",
                "etiket": f"[MOTOR: HATA — LightRAG {type(e).__name__}]",
                "best_rr": best_rr, "ret_s": round(ret_s, 1), "gen_s": None,
                "wall_s": round(time.time() - t0, 1),
                "text": f"LightRAG hatasi: {e}", "sources": sources,
                "fallback": True}

    if lr_red_mi(lr_txt):
        etiket = "[MOTOR: RED — kaynak yetersiz]"
        motor = "RED"
    else:
        etiket = f"[MOTOR: LightRAG-fallback (en iyi rr={best_rr:.2f})]"
        motor = "LightRAG-fallback"
    return {"motor": motor, "etiket": etiket, "best_rr": best_rr,
            "ret_s": round(ret_s, 1), "gen_s": round(lr_s, 1),
            "wall_s": round(time.time() - t0, 1), "text": lr_txt,
            "sources": sources, "fallback": True}


def run_one(q):
    r = ask_hibrit(q)
    print(f"\n{r['etiket']}\n\n{r['text'][:900]}\n[Kaynaklar]")
    for s in r["sources"]:
        print("  -", s)
    print(f"(arama {r['ret_s']} sn, uretim {r['gen_s']} sn, toplam {r['wall_s']} sn)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("soru", nargs="?")
    ap.add_argument("--eval", action="store_true")
    args = ap.parse_args()

    if not args.eval:
        run_one(args.soru)
        return

    import yaml
    from datetime import date
    qs = yaml.safe_load(open(ROOT / "eval" / "questions.yaml", encoding="utf-8"))
    nq = len(qs)
    esik = etkin_esik()
    OUTD.mkdir(parents=True, exist_ok=True)
    rows, detay = [], []
    for qrow in qs:
        q = qrow["soru"]
        print(f"### {qrow['id']} :: {q[:60]}", flush=True)
        r = ask_hibrit(q)
        rows.append({"id": qrow["id"], "soru": q, **r})
        print(f"  -> {r['motor']} (rr={r['best_rr']:.2f}) "
              f"ret={r['ret_s']} sn uretim={r['gen_s']} sn toplam={r['wall_s']} sn",
              flush=True)
        detay += [f"### [{qrow['id']}] {q}", "",
                  f"**Motor:** {r['etiket']}",
                  f"**Sure:** arama {r['ret_s']} sn · üretim {r['gen_s']} sn · toplam {r['wall_s']} sn",
                  f"**Fallback:** {'EVET (rr < %g)' % esik if r['fallback'] else 'hayır'}",
                  "", r["etiket"], "", r["text"], "", "Kaynaklar (KOVAN retrieve):"]
        detay += [f"- {s}" for s in r["sources"]] + [""]

    lines = ["# Hibrit Yönlendirici Eval — KOVAN native → LightRAG fallback", "",
             f"Tarih: {date.today().isoformat()} · Eşik: best_rr < {esik:g} → fallback · {nq} soru", "",
             "| Soru | Motor | En iyi rr | Arama sn | Üretim sn | Toplam sn |",
             "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| [{r['id']}] {r['soru'][:50]} | {r['motor']} | "
                     f"{r['best_rr']:.2f} | {r['ret_s']} | {r['gen_s']} | {r['wall_s']} |")
    fb = sum(1 for r in rows if r["fallback"])
    red = sum(1 for r in rows if r["motor"] == "RED")
    lines += ["", f"**Fallback tetiklenen soru:** {fb}/{nq} · **RED:** {red}", "",
              "---", "", "## Soru başına tam cevaplar", ""] + detay
    rp = OUTD / "hibrit_eval.md"
    rp.write_text("\n".join(lines), encoding="utf-8")
    print("rapor:", rp, flush=True)


if __name__ == "__main__":
    main()

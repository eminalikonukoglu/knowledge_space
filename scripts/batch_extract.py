"""KOVAN — batch çıkarım koşucusu v2 (D15 kaldıraç 1, harness LLM edition).

Bir çağrıya 5-10 chunk paketler; varlık/ilişki çıkarımı ontology.yaml kısıtlarıyla.
LLM kanalı: kovan_llm.KovanLLM (ivmeX harness — API anahtarı gerekmez).

Kullanım:
  py batch_extract.py --petek aero-control [--batch-size 5] [--limit 10]
                      [--book flight-dynamics-principles] [--workers 8]
Çıktı:
  <petek>/outputs/logs/graph_entities.jsonl / graph_edges.jsonl
  <petek>/outputs/logs/extract_state.json (checkpoint) / extract_metrics.csv

Petek koku: --petek adı -> <KOVAN_SPACES_DIR>/<ad>; verilmezse kovan_paths.space_root()
(KOVAN_SPACE -> KOVAN_SPACE_NAME -> config.yaml içeren ilk petek).
"""
import argparse, concurrent.futures as cf, hashlib, json, os, re, sys, tempfile, threading, time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

PETEK_ROOT = kp.space_root()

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

def chunk_file(path, size=4000, overlap=200):
    text = path.read_text(encoding="utf-8", errors="ignore")
    step = size - overlap
    return [{"file": path.parent.name, "idx": i, "text": text[i:i + size]}
            for i in range(0, max(len(text), 1), step)]

def load_chunks(book=None):
    out = []
    for f in sorted((PETEK_ROOT / "cleaned").rglob("*.md")):
        if book and f.parent.name != book:
            continue
        out.extend(chunk_file(f))
    return out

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

def state_save(st):
    """Atomik kaydet: ayni dizine tmp yaz + os.replace."""
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="extract_state.", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise

def jdump(name, obj):
    p = PETEK_ROOT / "outputs" / "logs" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    # Atomik satir eki: tek WriteFile (O_APPEND) -> coklu surecte satir bozulmaz
    fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_APPEND)
    try:
        os.write(fd, (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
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

def run_batch(llm, batch, ents, rels):
    prompt = (SYSTEM + "\n\n" + USER_TMPL.format(
        entities=ents, relations=rels, n=len(batch),
        chunks="\n\n".join(f"--- PARÇA {i} ({b['file']}:{b['idx']}) ---\n{b['text']}"
                           for i, b in enumerate(batch))))
    hs = [hashlib.sha1(b["text"].encode()).hexdigest()[:12] for b in batch]
    t0 = time.time()
    r = None
    for deneme in (1, 2):  # gecici ag/servis hatalarina karsi tek retry
        try:
            r = llm.ask(prompt)
            break
        except Exception as e:
            if deneme == 2:
                return hs, None, time.time() - t0, f"ask-istisna:{type(e).__name__}"
            time.sleep(2)
    dt = time.time() - t0
    if r.get("error") or not r.get("text"):
        return hs, None, dt, f"hata:{r.get('error')}"
    try:
        return hs, parse_json(r["text"]), dt, None
    except Exception as e:
        return hs, None, dt, f"json:{type(e).__name__}"

def main():
    global PETEK_ROOT
    ap = argparse.ArgumentParser()
    ap.add_argument("--petek", default="", help="petek adi (bos: KOVAN_SPACE / varsayilan petek)")
    ap.add_argument("--batch-size", type=int, default=5)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--book", default="")
    ap.add_argument("--workers", type=int, default=0)
    args = ap.parse_args()
    if args.petek:
        PETEK_ROOT = kp.space_root(args.petek)

    from kovan_llm import KovanLLM

    llm = KovanLLM(poll_interval=0.5)
    workers = args.workers or int(__import__("os").environ.get("KOVAN_MAX_CONCURRENCY", "8"))
    chunks = load_chunks(args.book or None)
    if args.limit:
        chunks = chunks[: args.limit]
    ents, rels = load_ontology()
    st = state_load()
    todo = [c for c in chunks
            if (h := hashlib.sha1(c["text"].encode()).hexdigest()[:12]) not in st]
    batches = [todo[i:i + args.batch_size] for i in range(0, len(todo), args.batch_size)]
    print(f"chunk={len(chunks)} todo={len(todo)} batch={len(batches)} workers={workers}", flush=True)

    kp.ensure_dir(PETEK_ROOT / "outputs" / "logs")
    metrics = open(PETEK_ROOT / "outputs" / "logs" / "extract_metrics.csv", "a", encoding="utf-8")
    done = [0]
    def work(bnum, batch):
        hs, res, dt, err = run_batch(llm, batch, ents, rels)
        with LOCK:
            if res:
                for item in res.get("chunks", []):
                    i = item.get("index", -1)
                    if 0 <= i < len(batch):
                        for e in item.get("entities", []):
                            jdump("graph_entities.jsonl", {"h": hs[i], "file": batch[i]["file"], **e})
                        for rel in item.get("relations", []):
                            jdump("graph_edges.jsonl", {"h": hs[i], "file": batch[i]["file"], **rel})
                for h in hs:
                    st[h] = "ok"
                metrics.write(f"{bnum},{len(batch)},{dt:.1f},ok,\n")
            else:
                metrics.write(f"{bnum},{len(batch)},{dt:.1f},err,{err}\n")
            done[0] += 1
            if done[0] % 5 == 0:
                state_save(st)
                print(f"  ilerleme: {done[0]}/{len(batches)} batch", flush=True)

    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(lambda t: work(*t), enumerate(batches)))
    state_save(st)
    metrics.close()
    print("BITTI. state:", len(st), "chunk islendi.", flush=True)

if __name__ == "__main__":
    main()

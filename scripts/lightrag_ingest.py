"""KOVAN — LightRAG ilk indeksleme v2 (shim uzerinden).

LLM: KovanLLM (ivmeX harness) · Embedding: shim /v1/embeddings (bge-m3 1024)
"""
import argparse, asyncio, json, os, sys, urllib.request
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

ROOT = kp.space_root()
WORK = ROOT / "index" / "lightrag"
SHIM = os.environ.get("KOVAN_SHIM_URL", "http://127.0.0.1:8787").rstrip("/")

def _post(path, body, timeout=300):
    req = urllib.request.Request(SHIM + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode())

async def embed_func(texts):
    def _do():
        r = _post("/v1/embeddings", {"input": list(texts)})
        return np.array([d["embedding"] for d in r["data"]], dtype=np.float32)
    return await asyncio.to_thread(_do)

async def llm_func(prompt, system_prompt=None, history_messages=None, **kwargs):
    hist = history_messages or []
    def _do():
        parts = []
        if system_prompt:
            parts.append(f"[system]\n{system_prompt}")
        for m in hist:
            c = m.get("content", "")
            if isinstance(c, list):
                c = " ".join(x.get("text", "") for x in c if isinstance(x, dict))
            parts.append(f"[{m.get('role','user')}]\n{c}")
        parts.append(f"[user]\n{prompt}")
        r = get_llm().ask("\n\n".join(parts))
        # H2: LLM hata alani dondururse veya bos metin verirse sessizce bos cevaba donme.
        if not isinstance(r, dict) or r.get("error") or not str(r.get("text") or "").strip():
            hata = r.get("error") if isinstance(r, dict) else "gecersiz yanit"
            raise RuntimeError(f"LLM hatasi: {hata or 'bos cevap'}")
        return str(r.get("text")).strip()
    return await asyncio.to_thread(_do)

_LLM = None
def get_llm():
    global _LLM
    if _LLM is None:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from kovan_llm import KovanLLM
        _LLM = KovanLLM(poll_interval=0.5)
    return _LLM

async def build_rag():
    from lightrag import LightRAG
    from lightrag.utils import EmbeddingFunc
    rag = LightRAG(
        working_dir=str(WORK),
        llm_model_func=llm_func,
        llm_model_max_async=4,
        llm_model_name="genel",
        embedding_func=EmbeddingFunc(embedding_dim=1024, max_token_size=8192, func=embed_func),
        enable_llm_cache=False,  # sorgu-fazı replay'i engelle (yaris gecerliligi)
        # GPU paylasimi (eval sureci + shim ayni GPU'da): 60 sn'lik varsayilan timeout yetmiyor
        default_embedding_timeout=240,
        default_llm_timeout=420,
    )
    await rag.initialize_storages()
    return rag

async def run():
    from lightrag import QueryParam
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", default="introduction-to-uav-systems")
    ap.add_argument("--limit-chars", type=int, default=300000)
    args, _ = ap.parse_known_args()

    rag = await build_rag()
    md = ROOT / "cleaned" / args.book / f"{args.book}.md"
    text = md.read_text(encoding="utf-8", errors="ignore")[:args.limit_chars]
    print(f"insert: {args.book} ({len(text)} karakter)", flush=True)
    await rag.ainsert(text)
    print("INSERT TAMAM", flush=True)
    q = await rag.aquery("What is a phugoid mode?", QueryParam(mode="hybrid"))
    print("TEST SORGU:", str(q)[:400], flush=True)
    await rag.finalize_storages()

if __name__ == "__main__":
    asyncio.run(run())

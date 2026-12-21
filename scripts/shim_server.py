"""KOVAN — OpenAI-uyumlu yerel köprü (shim) sunucusu.

LightRAG / GraphRAG gibi OpenAI-protokollü motorları KOVAN yığına bağlar:
  POST /v1/chat/completions  -> KovanLLM (ivmeX harness, GLM-5.3-Flash, cost 0)
  POST /v1/embeddings        -> bge-m3 (GPU, 1024 boyut)

Kullanim:  py shim_server.py [--port 8787]
Motorlar:  OPENAI_API_BASE=http://127.0.0.1:8787/v1  (api key dummy)
"""
import argparse, base64, json, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kovan_paths as kp

_shim_lock = threading.Lock()
_llm = None
_emb = None
_emb_model = None

def get_llm():
    global _llm
    if _llm is None:
        from kovan_llm import KovanLLM
        _llm = KovanLLM(poll_interval=0.5)
    return _llm

def get_emb():
    global _emb_model
    if _emb_model is None:
        from sentence_transformers import SentenceTransformer
        snap = str(kp.embedding_model_dir())
        _emb_model = SentenceTransformer(snap, device=kp.device())
        _emb_model.max_seq_length = 1024
    return _emb_model

def _messages_to_text(messages):
    parts = []
    for m in messages:
        role = m.get("role", "user")
        c = m.get("content", "")
        if isinstance(c, list):
            c = " ".join(x.get("text", "") for x in c if isinstance(x, dict))
        parts.append(f"[{role}]\n{c}")
    return "\n\n".join(parts)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n) or b"{}") if n else {}
        if self.path.endswith("/chat/completions"):
            prompt = _messages_to_text(body.get("messages", []))
            r = get_llm().ask(prompt)
            if r.get("error"):
                self._send(502, {"error": {"message": r["error"]}})
                return
            self._send(200, {
                "id": "chatcmpl-kovan", "object": "chat.completion", "model": body.get("model", "genel"),
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": r["text"]}}],
                "usage": {"prompt_tokens": r.get("tokens", {}).get("input", 0),
                          "completion_tokens": r.get("tokens", {}).get("output", 0),
                          "total_tokens": 0}})
        elif self.path.endswith("/embeddings"):
            inp = body.get("input", [])
            if isinstance(inp, str):
                inp = [inp]
            model = get_emb()
            vecs = model.encode(inp, batch_size=16, normalize_embeddings=True,
                                show_progress_bar=False).astype(np.float32)
            self._send(200, {"object": "list", "model": "bge-m3",
                             "data": [{"object": "embedding", "index": i,
                                       "embedding": v.tolist()} for i, v in enumerate(vecs)]})
        else:
            self._send(404, {"error": {"message": "unknown path"}})

    def do_GET(self):
        if self.path == "/v1/models":
            self._send(200, {"object": "list", "data": [{"id": "genel", "object": "model"}]})
        else:
            self._send(404, {"error": {"message": "unknown path"}})

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8787)
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"KOVAN shim hazir: http://127.0.0.1:{a.port}/v1 (chat + embeddings)", flush=True)
    srv.serve_forever()

if __name__ == "__main__":
    main()

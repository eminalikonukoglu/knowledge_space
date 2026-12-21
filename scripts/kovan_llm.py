"""KOVAN LLM istemcisi — ivmeX harness API uzerinden GLM-5.3-Flash erisimi.

Kesif ozeti (kanit: outputs/raporlar/api_kesif.md):
  - Gateway: http://127.0.0.1:4096 (ivmeX harness kendi servisi)
  - Auth: HTTP Basic, kullanici "opencode", sifre KOVAN_GATEWAY_PASSWORD env'i (.env'den otomatik yuklenir)
  - Ucantilar: POST /api/session {} -> yeni oturum
              POST /api/session/:id/prompt {"text": ..., "delivery": "queue"}
              GET  /api/session/:id/message -> mesajlar (assistant.content[].text)
  - Verim: cost=0 (sinirsiz), bge prefix-cache otomatik (ilk cagri cache.write,
           sonrakiler cache.read ~9-10K)

Kullanim:
    from kovan_llm import KovanLLM
    llm = KovanLLM()
    print(llm.ask("Tek kelime: OK"))
"""
import base64, json, os, sys, time, urllib.request, urllib.error
from pathlib import Path

try:
    try:
        import kovan_paths as kp
    except ImportError:  # farkli cwd'den import edilirse
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import kovan_paths as kp
    from dotenv import load_dotenv
    for cand in kp.env_files():  # KOVAN_ENV_FILE -> <runtime>/.env -> eski ev .env
        if cand.exists():
            load_dotenv(cand)
            break
except Exception:
    pass

BASE = os.environ.get("KOVAN_GATEWAY_URL", "http://127.0.0.1:4096")
USER = os.environ.get("KOVAN_GATEWAY_USER", "opencode")
PW = os.environ.get("KOVAN_GATEWAY_PASSWORD", os.environ.get("OPENCODE_PASSWORD", ""))
AUTH = {"Authorization": "Basic " + base64.b64encode(f"{USER}:{PW}".encode()).decode()}


class KovanLLM:
    def __init__(self, base=None, poll_interval=0.5, poll_timeout=600):
        self.base = base or BASE
        self.poll_interval = poll_interval
        self.poll_timeout = poll_timeout

    def _req(self, path, body=None, timeout=60):
        h = dict(AUTH)
        data = None
        if body is not None:
            h["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, headers=h,
                                     method="POST" if body is not None else "GET")
        r = urllib.request.urlopen(req, timeout=timeout)
        return json.loads(r.read().decode("utf-8", "ignore"))

    def new_session(self, directory=None):
        body = {"directory": directory} if directory else {}
        st_data = self._req("/api/session", body)
        d = st_data.get("data", st_data)
        return d["id"]

    def ask(self, text, session_id=None, directory=None):
        """Tek tur: prompt -> bekleyen yanit -> assistant metni."""
        sid = session_id or self.new_session(directory)
        t0 = time.time()
        self._req(f"/api/session/{sid}/prompt", {"text": text, "delivery": "queue"})
        deadline = time.time() + self.poll_timeout
        while time.time() < deadline:
            time.sleep(self.poll_interval)
            try:
                msgs = self._req(f"/api/session/{sid}/message")
            except Exception:
                continue
            lst = msgs.get("data", msgs) if isinstance(msgs, dict) else msgs
            idle_after = [m for m in lst if m.get("type") == "idle"
                          and m.get("time", {}).get("created", 0) > t0 * 1000 - 500]
            if idle_after:
                idle = idle_after[0]
                if idle.get("outcome") == "succeeded":
                    assistants = [m for m in lst if m.get("type") == "assistant"
                                  and m.get("time", {}).get("created", 0) > t0 * 1000 - 500]
                    if assistants:
                        last = assistants[-1]
                        texts = [c.get("text", "") for c in last.get("content", [])
                                 if c.get("type") == "text"]
                        return {"text": "\n".join(texts).strip(),
                                "session": sid,
                                "tokens": last.get("tokens", {}),
                                "seconds": round(time.time() - t0, 2)}
                elif idle.get("outcome") in ("failed", "cancelled", "aborted"):
                    return {"text": "", "session": sid, "error": idle.get("outcome"),
                            "seconds": round(time.time() - t0, 2)}
        return {"text": "", "session": sid, "error": "timeout",
                "seconds": round(time.time() - t0, 2)}

    def ask_many(self, texts, workers=4, directory=None):
        """Paralel istekler: her istek kendi oturumunda (harness paralel kosar)."""
        import concurrent.futures as cf
        out = [None] * len(texts)
        with cf.ThreadPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(self.ask, t, None, directory): i for i, t in enumerate(texts)}
            for f in cf.as_completed(futs):
                i = futs[f]
                try:
                    out[i] = f.result()
                except Exception as e:
                    out[i] = {"text": "", "error": f"{type(e).__name__}: {e}"}
        return out


if __name__ == "__main__":
    import sys
    llm = KovanLLM()
    q = sys.argv[1] if len(sys.argv) > 1 else "Tek kelime cevap ver: OK"
    r = llm.ask(q)
    print(json.dumps(r, ensure_ascii=False)[:800])

# -*- coding: utf-8 -*-
"""KOVAN - kovan_llm gateway keşfi testleri (torch/model/ağ GEREKTİRMEZ).

Yerel sahte HTTP sunucularıyla (127.0.0.1) senaryolar:
  - birincil gateway 401 dönerse service.json'daki çalışan adres keşfedilir,
  - birincil gateway kapalıysa (bağlantı yok) keşif devreye girer,
  - keşif adayı yoksa özgün hata yükselir.
Kosu: python -m unittest tests.test_kovan_llm -v
"""
import base64
import json
import re
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import kovan_llm as kl  # noqa: E402


def _basic(user, pw):
    return "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()


def make_stub(mode="ok", expected_user="opencode", expected_pw="good", answer="OK"):
    """mode: 'ok' (doğru şifreyle 200) veya '401' (her isteğe 401)."""
    state = {"sessions": {}, "auth": _basic(expected_user, expected_pw), "mode": mode, "answer": answer}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, obj):
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _auth_ok(self):
            return state["mode"] == "ok" and self.headers.get("Authorization") == state["auth"]

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}") if n else {}
            if not self._auth_ok():
                self._send(401, {"_tag": "UnauthorizedError", "message": "Authentication required"})
                return
            if self.path == "/api/session":
                sid = "ses_test_%d" % (len(state["sessions"]) + 1)
                state["sessions"][sid] = {}
                self._send(200, {"data": {"id": sid}})
                return
            m = re.match(r"^/api/session/(\w+)/prompt$", self.path)
            if m:
                s = state["sessions"].setdefault(m.group(1), {})
                s["prompt"] = body.get("text")
                s["prompt_at"] = int(time.time() * 1000)
                self._send(200, {"data": True})
                return
            self._send(404, {"error": "not found"})

        def do_GET(self):
            if not self._auth_ok():
                self._send(401, {"_tag": "UnauthorizedError", "message": "Authentication required"})
                return
            if self.path == "/api/session":
                self._send(200, {"data": []})
                return
            m = re.match(r"^/api/session/(\w+)/message$", self.path)
            if m:
                s = state["sessions"].get(m.group(1), {})
                msgs = []
                if s.get("prompt") is not None:
                    msgs = [
                        {"type": "assistant", "time": {"created": s["prompt_at"] + 1},
                         "content": [{"type": "text", "text": state["answer"]}],
                         "tokens": {"input": 1, "output": 1}},
                        {"type": "idle", "time": {"created": s["prompt_at"] + 2}, "outcome": "succeeded"},
                    ]
                self._send(200, {"data": msgs})
                return
            self._send(404, {"error": "not found"})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}", state


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class GatewayDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self._servers = []
        self._tmp = tempfile.TemporaryDirectory(prefix="kovan_llm_test_")
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        for s in self._servers:
            try:
                s.shutdown()
                s.server_close()
            except Exception:
                pass
        self._tmp.cleanup()

    def stub(self, **kw):
        srv, url, state = make_stub(**kw)
        self._servers.append(srv)
        return url, state

    def service_file(self, name, obj):
        p = self.tmp / name
        p.write_text(json.dumps(obj), encoding="utf-8")
        return p

    # ------------------------------------------------------------------ keşif
    def test_discover_gateways_parses_dedupes_and_skips_bad(self):
        a = self.service_file("a.json", {"url": "http://127.0.0.1:1111/", "password": "p1"})
        b = self.service_file("b.json", {"url": "http://127.0.0.1:1111", "password": "p1"})  # kopya
        c = self.service_file("c.json", {"password": "p2"})  # url yok -> 4096
        d = self.service_file("d.json", {"url": "http://127.0.0.1:3333"})  # şifre yok -> atla
        e = self.tmp / "bozuk.json"
        e.write_text("{bozuk", encoding="utf-8")
        cands = kl.discover_gateways([a, b, c, d, e, self.tmp / "yok.json"])
        self.assertEqual([(u, pw) for u, _, pw in cands],
                         [("http://127.0.0.1:1111", "p1"), ("http://127.0.0.1:4096", "p2")])
        self.assertEqual(cands[0][1], kl.USER)

    def test_primary_ok_no_discovery(self):
        url, st = self.stub(mode="ok", expected_pw=kl.PW)
        llm = kl.KovanLLM(base=url, service_files=[], poll_interval=0.01, poll_timeout=5)
        r = llm.ask("merhaba")
        self.assertEqual(r["text"], "OK")
        self.assertEqual(llm.base, url)

    def test_401_falls_back_to_service_json(self):
        bad_url, _ = self.stub(mode="401")
        good_url, st = self.stub(mode="ok", expected_pw="iyi-sifre")
        svc = self.service_file("service.json", {"url": good_url, "password": "iyi-sifre"})
        llm = kl.KovanLLM(base=bad_url, service_files=[svc], poll_interval=0.01, poll_timeout=5)
        r = llm.ask("merhaba")
        self.assertEqual(r["text"], "OK")
        self.assertEqual(llm.base, good_url)
        self.assertEqual(llm.pw, "iyi-sifre")

    def test_connection_refused_falls_back_to_service_json(self):
        dead_url = f"http://127.0.0.1:{free_port()}"
        good_url, _ = self.stub(mode="ok", expected_pw="tok2")
        svc = self.service_file("service.json", {"url": good_url, "password": "tok2"})
        llm = kl.KovanLLM(base=dead_url, service_files=[svc], poll_interval=0.01, poll_timeout=5)
        r = llm.ask("merhaba")
        self.assertEqual(r["text"], "OK")
        self.assertEqual(llm.base, good_url)

    def test_no_valid_candidate_raises_original_error(self):
        bad_url, _ = self.stub(mode="401")
        also_bad, _ = self.stub(mode="401")
        svc = self.service_file("service.json", {"url": also_bad, "password": "yanlis"})
        llm = kl.KovanLLM(base=bad_url, service_files=[svc], poll_interval=0.01, poll_timeout=5)
        with self.assertRaises(urllib.error.HTTPError) as cm:
            llm.ask("merhaba")
        self.assertEqual(cm.exception.code, 401)

    def test_connection_refused_no_candidate_raises(self):
        dead_url = f"http://127.0.0.1:{free_port()}"
        llm = kl.KovanLLM(base=dead_url, service_files=[self.tmp / "yok.json"],
                          poll_interval=0.01, poll_timeout=5)
        with self.assertRaises((urllib.error.URLError, OSError)):
            llm.ask("merhaba")

    def test_ask_many_uses_discovery(self):
        bad_url, _ = self.stub(mode="401")
        good_url, _ = self.stub(mode="ok", expected_pw="tok3", answer="CEVAP")
        svc = self.service_file("service.json", {"url": good_url, "password": "tok3"})
        llm = kl.KovanLLM(base=bad_url, service_files=[svc], poll_interval=0.01, poll_timeout=5)
        out = llm.ask_many(["a", "b"], workers=2)
        self.assertEqual([o["text"] for o in out], ["CEVAP", "CEVAP"])
        self.assertEqual(llm.base, good_url)


if __name__ == "__main__":
    unittest.main()

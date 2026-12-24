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
import os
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
from unittest import mock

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
        # Gateway testleri harici moddan bagimsiz kosmali (gercek .env'de anahtar olsa bile).
        p = mock.patch.dict(os.environ, {"KOVAN_LLM_API_KEY": ""})
        p.start()
        self.addCleanup(p.stop)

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


def make_openai_stub(mode="ok", answer="Merhaba KOVAN", delay=0.0):
    """Sahte OpenAI-uyumlu uc: POST /v1/chat/completions (mode: ok|401|slow|badjson|nocontent|list)."""
    state = {"mode": mode, "answer": answer, "delay": delay, "istekler": []}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, obj):
            data = obj.encode("utf-8") if isinstance(obj, str) else json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            ham = self.rfile.read(n) if n else b"{}"
            try:
                govde = json.loads(ham.decode("utf-8"))
            except Exception:
                govde = None
            state["istekler"].append({
                "path": self.path,
                "auth": self.headers.get("Authorization"),
                "ctype": self.headers.get("Content-Type"),
                "govde": govde,
            })
            m = state["mode"]
            if m == "slow":
                time.sleep(float(state["delay"] or 1.0))
                m = "ok"
            if m == "401":
                self._send(401, {"error": {"message": "Invalid API key"}})
                return
            if m == "badjson":
                self._send(200, "{bozuk json")
                return
            if m == "nocontent":
                self._send(200, {"choices": []})
                return
            if m == "list":
                icerik = [{"type": "text", "text": "parca1"}, {"type": "text", "text": "parca2"}]
            else:
                icerik = state["answer"]
            self._send(200, {"choices": [{"message": {"role": "assistant", "content": icerik}}]})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}", state


def openai_env(url, key="test-anahtar", **extra):
    """KOVAN_LLM_* disindaki ortami koruyup harici mod env'ini kurar (KOVAN_LLM_* sifirlanir)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("KOVAN_LLM_")}
    if key is not None:
        env["KOVAN_LLM_API_KEY"] = key
    if url is not None:
        env["KOVAN_LLM_API_URL"] = url
    env.update({k: str(v) for k, v in extra.items()})
    return env


class HariciOpenAITests(unittest.TestCase):
    """Harici OpenAI-uyumlu mod (KOVAN_LLM_API_KEY dolu): KovanLLM.ask sozlesmesi."""

    def setUp(self):
        self._servers = []

    def tearDown(self):
        for s in self._servers:
            try:
                s.shutdown()
                s.server_close()
            except Exception:
                pass

    def stub(self, **kw):
        srv, url, state = make_openai_stub(**kw)
        self._servers.append(srv)
        return url, state

    def test_basarili_istek_govdesi_basliklar_ve_yanit(self):
        url, state = self.stub(mode="ok", answer="Merhaba KOVAN")
        env = openai_env(url + "/v1/", key="test-anahtar", KOVAN_LLM_MODEL="gpt-4o-mini-test",
                         KOVAN_LLM_TEMPERATURE="0.2")
        with mock.patch.dict(os.environ, env, clear=True):
            # base/service_files gateway'e ait; harici modda kullanilmamali (kapali port)
            llm = kl.KovanLLM(base="http://127.0.0.1:1", service_files=[],
                              poll_interval=0.01, poll_timeout=5)
            self.assertTrue(llm.harici)
            r = llm.ask("selam")
        self.assertEqual(set(r.keys()), {"text", "seconds", "error"})
        self.assertEqual(r["text"], "Merhaba KOVAN")
        self.assertIsNone(r["error"])
        self.assertIsInstance(r["seconds"], (int, float))
        self.assertEqual(len(state["istekler"]), 1)
        istek = state["istekler"][0]
        self.assertEqual(istek["path"], "/v1/chat/completions")
        self.assertEqual(istek["auth"], "Bearer test-anahtar")
        self.assertEqual(istek["ctype"], "application/json")
        govde = istek["govde"]
        self.assertEqual(govde["model"], "gpt-4o-mini-test")
        self.assertEqual(govde["messages"], [{"role": "user", "content": "selam"}])
        self.assertAlmostEqual(float(govde["temperature"]), 0.2, places=6)

    def test_varsayilanlar_ve_sondaki_slash(self):
        with mock.patch.dict(os.environ, openai_env(None, KOVAN_LLM_API_KEY="k"), clear=True):
            llm = kl.KovanLLM()
        self.assertTrue(llm.harici)
        self.assertEqual(llm.api_url, "https://api.openai.com/v1")
        self.assertEqual(llm.model, "gpt-4o-mini")
        self.assertEqual(float(llm.timeout), 120.0)
        self.assertAlmostEqual(float(llm.temperature), 0.2, places=6)
        with mock.patch.dict(os.environ, openai_env(" http://127.0.0.1:9/v1/ ", KOVAN_LLM_API_KEY="k"),
                             clear=True):
            llm2 = kl.KovanLLM()
        self.assertEqual(llm2.api_url, "http://127.0.0.1:9/v1")
        # modul import sabitleri (gateway yolu) bozulmadi
        self.assertTrue(kl.BASE.startswith("http"))
        self.assertEqual(kl.USER, "opencode")

    def test_401_http_hatasi_istisna_firlatmaz(self):
        url, _ = self.stub(mode="401")
        with mock.patch.dict(os.environ, openai_env(url + "/v1"), clear=True):
            llm = kl.KovanLLM()
            r = llm.ask("selam")
        self.assertEqual(r["text"], "")
        self.assertTrue(r["error"].startswith("http-401"))
        self.assertIn("Invalid API key", r["error"])

    def test_zaman_asimi(self):
        url, _ = self.stub(mode="slow", delay=1.0)
        env = openai_env(url + "/v1", KOVAN_LLM_TIMEOUT="0.3")
        with mock.patch.dict(os.environ, env, clear=True):
            llm = kl.KovanLLM()
            t0 = time.time()
            r = llm.ask("selam")
            gecen = time.time() - t0
        self.assertEqual(r["text"], "")
        self.assertEqual(r["error"], "zaman asimi")
        self.assertLess(gecen, 0.9)

    def test_baglanti_hatasi(self):
        dead = f"http://127.0.0.1:{free_port()}/v1"
        with mock.patch.dict(os.environ, openai_env(dead), clear=True):
            llm = kl.KovanLLM()
            r = llm.ask("selam")
        self.assertEqual(r["text"], "")
        self.assertTrue(r["error"].startswith("baglanti hatasi"))
        # semasiz adres (ValueError) da istisna firlatmaz
        with mock.patch.dict(os.environ, openai_env("api.openai.com/v1"), clear=True):
            r2 = kl.KovanLLM().ask("selam")
        self.assertEqual(r2["text"], "")
        self.assertTrue(r2["error"].startswith("baglanti hatasi"))

    def test_gecersiz_yanit_bicimleri(self):
        for mod in ("badjson", "nocontent"):
            with self.subTest(mode=mod):
                url, _ = self.stub(mode=mod)
                with mock.patch.dict(os.environ, openai_env(url + "/v1"), clear=True):
                    llm = kl.KovanLLM()
                    r = llm.ask("selam")
                self.assertEqual(r["text"], "")
                self.assertTrue(r["error"].startswith("gecersiz yanit"))

    def test_files_image_url_govdesi(self):
        url, state = self.stub(mode="ok", answer="gorsel yorumu")
        with mock.patch.dict(os.environ, openai_env(url + "/v1"), clear=True):
            llm = kl.KovanLLM()
            r = llm.ask("resmi yorumla", files=["data:image/png;base64,AAAA"])
            self.assertEqual(r["text"], "gorsel yorumu")
            # gateway formatindaki dict de kabul edilir (uri -> url)
            llm.ask("ikinci", files=[{"uri": "data:image/png;base64,BBBB"}])
        icerik = state["istekler"][0]["govde"]["messages"][0]["content"]
        self.assertEqual(icerik, [
            {"type": "text", "text": "resmi yorumla"},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}},
        ])
        icerik2 = state["istekler"][1]["govde"]["messages"][0]["content"]
        self.assertEqual(icerik2[1], {"type": "image_url", "image_url": {"url": "data:image/png;base64,BBBB"}})

    def test_icerik_listesi_birlestirilir(self):
        url, _ = self.stub(mode="list")
        with mock.patch.dict(os.environ, openai_env(url + "/v1"), clear=True):
            llm = kl.KovanLLM()
            r = llm.ask("selam")
        self.assertIsNone(r["error"])
        self.assertEqual(r["text"], "parca1\nparca2")

    def test_anahtar_yokken_harici_uc_cagrilmaz_gateway_kullanilir(self):
        openai_url, openai_state = self.stub(mode="ok", answer="harici-olmamali")
        gw_srv, gw_url, gw_state = make_stub(mode="ok", expected_pw=kl.PW, answer="GATEWAY")
        self._servers.append(gw_srv)
        env = openai_env(openai_url + "/v1", key=None)
        with mock.patch.dict(os.environ, env, clear=True):
            llm = kl.KovanLLM(base=gw_url, service_files=[], poll_interval=0.01, poll_timeout=5)
            self.assertFalse(llm.harici)
            r = llm.ask("merhaba")
        self.assertEqual(r["text"], "GATEWAY")
        self.assertEqual(openai_state["istekler"], [])
        self.assertNotEqual(gw_state["sessions"], {})

    def test_anahtar_calisma_aninda_okunur(self):
        with mock.patch.dict(os.environ, openai_env(None, key=None), clear=True):
            self.assertFalse(kl.KovanLLM().harici)
        with mock.patch.dict(os.environ, openai_env(None, key="sonradan-gelen"), clear=True):
            self.assertTrue(kl.KovanLLM().harici)
        # bosluk anahtar harici mod acmaz
        with mock.patch.dict(os.environ, openai_env(None, key="   "), clear=True):
            self.assertFalse(kl.KovanLLM().harici)


if __name__ == "__main__":
    unittest.main()

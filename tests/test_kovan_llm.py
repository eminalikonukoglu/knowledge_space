# -*- coding: utf-8 -*-
"""KOVAN - kovan_llm gateway keşfi + harici mod (OpenAI / Anthropic) testleri (torch/model/gerçek ağ GEREKTİRMEZ).

Yerel sahte HTTP sunucularıyla (127.0.0.1) senaryolar:
  - birincil gateway 401 dönerse service.json'daki çalışan adres keşfedilir,
  - birincil gateway kapalıysa (bağlantı yok) keşif devreye girer,
  - keşif adayı yoksa özgün hata yükselir,
  - harici OpenAI modu (KOVAN_LLM_PROTOKOL=openai, varsayılan) ve harici Anthropic
    Messages modu (KOVAN_LLM_PROTOKOL=anthropic): URL, gövde, başlıklar, yanıt çözümü,
    max_tokens env'i ve hata etiketleri.
Kosu: python -m unittest tests.test_kovan_llm -v
"""
import base64
import contextlib
import io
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


def make_anthropic_stub(mode="thinking_text", answer="Merhaba KOVAN", thinking="once dusunuyorum", delay=0.0):
    """Sahte Anthropic Messages ucu: POST .../messages.

    mode: thinking_text | multi_text | text_only | thinking_only | openai_fallback |
          empty_content | badjson | 401 | slow
    """
    state = {"mode": mode, "answer": answer, "thinking": thinking, "delay": delay, "istekler": []}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, obj):
            data = obj.encode("utf-8") if isinstance(obj, str) else json.dumps(obj).encode("utf-8")
            try:
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except (ConnectionError, OSError):
                pass  # istemci zaman asiminda baglantiyi kapatmis olabilir

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            ham = self.rfile.read(n) if n else b"{}"
            try:
                govde = json.loads(ham.decode("utf-8"))
            except Exception:
                govde = None
            state["istekler"].append({
                "path": self.path,
                "x-api-key": self.headers.get("x-api-key"),
                "anthropic-version": self.headers.get("anthropic-version"),
                "auth": self.headers.get("Authorization"),
                "ctype": self.headers.get("Content-Type"),
                "govde": govde,
            })
            m = state["mode"]
            if m == "slow":
                time.sleep(float(state["delay"] or 1.0))
                m = "thinking_text"
            if m == "401":
                self._send(401, {"type": "error", "error": {"type": "authentication_error",
                                                             "message": "invalid x-api-key"}})
                return
            if m == "badjson":
                self._send(200, "{bozuk json")
                return
            if m == "thinking_only":
                self._send(200, {"id": "msg_1", "type": "message", "role": "assistant",
                                 "content": [{"type": "thinking", "thinking": state["thinking"],
                                              "signature": "sig"}],
                                 "stop_reason": "max_tokens",
                                 "usage": {"input_tokens": 5, "output_tokens": 16}})
                return
            if m == "openai_fallback":
                self._send(200, {"choices": [{"message": {"role": "assistant", "content": state["answer"]}}]})
                return
            if m == "empty_content":
                self._send(200, {"id": "msg_1", "type": "message", "content": [], "stop_reason": "end_turn"})
                return
            thinking_blok = {"type": "thinking", "thinking": state["thinking"], "signature": "sig"}
            if m == "text_only":
                icerik = [{"type": "text", "text": state["answer"]}]
            elif m == "multi_text":
                icerik = [thinking_blok, {"type": "text", "text": "ilk parca"},
                          {"type": "text", "text": "ikinci parca"}]
            else:  # thinking_text
                icerik = [thinking_blok, {"type": "text", "text": state["answer"]}]
            self._send(200, {"id": "msg_1", "type": "message", "role": "assistant", "content": icerik,
                             "stop_reason": "end_turn",
                             "usage": {"input_tokens": 5, "output_tokens": 16}})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}", state


def anthropic_env(url, key="test-anahtar", **extra):
    """Harici Anthropic modu env'i (KOVAN_LLM_* sifirlanir; protokol=anthropic)."""
    kw = {"KOVAN_LLM_PROTOKOL": "anthropic"}
    kw.update(extra)
    return openai_env(url, key=key, **kw)


class StopReasonTests(unittest.TestCase):
    """G3.6: kovan_llm stop_reason — OpenAI finish_reason / Anthropic stop_reason tasinir."""

    def test_openai_finish_reason_tasinir(self):
        metin, hata, stop = kl.KovanLLM._openai_yanit_coz(
            {"choices": [{"message": {"content": "{\"chunks\": ["}, "finish_reason": "length"}]})
        self.assertEqual(metin, "{\"chunks\": [")
        self.assertIsNone(hata)
        self.assertEqual(stop, "length")
        # finish_reason yoksa None (yanit sozlugune eklenmez)
        metin2, hata2, stop2 = kl.KovanLLM._openai_yanit_coz(
            {"choices": [{"message": {"content": "tamam"}}]})
        self.assertEqual(metin2, "tamam")
        self.assertIsNone(hata2)
        self.assertIsNone(stop2)

    def test_anthropic_stop_reason_tasinir(self):
        metin, hata, stop = kl.KovanLLM._anthropic_yanit_coz(
            {"content": [{"type": "text", "text": "parca"}], "stop_reason": "max_tokens"})
        self.assertEqual(metin, "parca")
        self.assertIsNone(hata)
        self.assertEqual(stop, "max_tokens")
        # thinking varken metin yoksa hata + stop_reason yine doner
        metin2, hata2, stop2 = kl.KovanLLM._anthropic_yanit_coz(
            {"content": [{"type": "thinking", "thinking": "x"}], "stop_reason": "max_tokens"})
        self.assertEqual(metin2, "")
        self.assertIn("metin blogu yok", hata2)
        self.assertEqual(stop2, "max_tokens")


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

    def _reddeden(self, kac, kod=429, basliklar=None):
        """İlk `kac` isteği `kod` ile geri çeviren sahte servis; (urlopen, sayaç)."""
        sayac = []

        def ac(req, timeout=None):
            sayac.append(1)
            if len(sayac) <= kac:
                raise urllib.error.HTTPError(req.full_url, kod, "dolu", basliklar or {}, io.BytesIO(b"cok istek"))
            return contextlib.closing(io.BytesIO(json.dumps({"choices": [{"message": {"content": "tamam"}}]}).encode()))
        return ac, sayac

    def _sor(self, ac):
        with mock.patch.dict(os.environ, openai_env("http://127.0.0.1:1/v1", key="k"), clear=True), \
                mock.patch.object(kl.urllib.request, "urlopen", ac), mock.patch.object(kl.time, "sleep") as uyku:
            return kl.KovanLLM().ask("x"), [c.args[0] for c in uyku.call_args_list]

    def test_servis_doluysa_bekleyip_yeniden_dener(self):
        ac, sayac = self._reddeden(3)
        r, uyku = self._sor(ac)
        self.assertEqual((r["text"], r["error"], len(sayac)), ("tamam", None, 4))
        self.assertEqual(len(uyku), 3)
        self.assertTrue(all(0 < s <= kl.YOGUN_EN_UZUN for s in uyku))

    def test_servis_bekleme_suresi_verirse_uyulur(self):
        r, uyku = self._sor(self._reddeden(1, basliklar={"Retry-After": "17"})[0])
        self.assertEqual((r["text"], uyku), ("tamam", [17.0]))
        # Tarih biçimi ya da çok uzun süre isteği kilitlemez
        for deger in ("Wed, 21 Oct 2026 07:28:00 GMT", "86400"):
            r, uyku = self._sor(self._reddeden(1, basliklar={"Retry-After": deger})[0])
            self.assertEqual(r["text"], "tamam")
            self.assertLessEqual(uyku[0], kl.YOGUN_EN_UZUN)

    def test_servis_hep_doluysa_hata_doner_baska_hatada_beklenmez(self):
        ac, sayac = self._reddeden(10 ** 6)
        r, uyku = self._sor(ac)
        self.assertTrue(r["error"].startswith("http-429"))
        self.assertEqual((len(sayac), len(uyku)), (kl.YOGUN_DENEME + 1, kl.YOGUN_DENEME))
        ac, sayac = self._reddeden(1, kod=400)
        r, uyku = self._sor(ac)
        self.assertTrue(r["error"].startswith("http-400"))
        self.assertEqual((len(sayac), uyku), (1, []))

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


class HariciAnthropicTests(unittest.TestCase):
    """Harici Anthropic Messages modu (KOVAN_LLM_PROTOKOL=anthropic): URL, govde, baslik, yanit cozumu."""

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
        srv, url, state = make_anthropic_stub(**kw)
        self._servers.append(srv)
        return url, state

    def test_protokol_secimi_varsayilan_openai(self):
        with mock.patch.dict(os.environ, openai_env(None, key="k"), clear=True):
            llm = kl.KovanLLM()
        self.assertTrue(llm.harici)
        self.assertEqual(llm.protokol, "openai")
        with mock.patch.dict(os.environ, anthropic_env(None, key="k"), clear=True):
            self.assertEqual(kl.KovanLLM().protokol, "anthropic")
        # buyuk/kucuk harf ve bosluk normalize; bilinmeyen deger -> openai (eski davranis)
        with mock.patch.dict(os.environ, anthropic_env(None, key="k", KOVAN_LLM_PROTOKOL=" Anthropic "), clear=True):
            self.assertEqual(kl.KovanLLM().protokol, "anthropic")
        with mock.patch.dict(os.environ, anthropic_env(None, key="k", KOVAN_LLM_PROTOKOL="bilinmeyen"), clear=True):
            self.assertEqual(kl.KovanLLM().protokol, "openai")
        # anahtar yoksa protokol=anthropic olsa da gateway yolu (harici degil)
        with mock.patch.dict(os.environ, anthropic_env(None, key=None), clear=True):
            llm_g = kl.KovanLLM()
        self.assertFalse(llm_g.harici)
        self.assertEqual(llm_g.protokol, "anthropic")

    def test_anthropic_url_uc_varyant(self):
        for url, beklenen in (
            ("https://ornek.test/deepseek/v1/messages", "https://ornek.test/deepseek/v1/messages"),
            ("https://ornek.test/deepseek/v1", "https://ornek.test/deepseek/v1/messages"),
            ("https://ornek.test/deepseek", "https://ornek.test/deepseek/v1/messages"),
            ("https://ornek.test/deepseek/v1/messages/", "https://ornek.test/deepseek/v1/messages"),
        ):
            with self.subTest(url=url):
                with mock.patch.dict(os.environ, anthropic_env(url, key="k"), clear=True):
                    llm = kl.KovanLLM()
                self.assertEqual(llm._anthropic_url(), beklenen)
        # OpenAI varsayilan URL uretimi degismedi
        with mock.patch.dict(os.environ, openai_env("https://ornek.test/v1", key="k"), clear=True):
            self.assertEqual(kl.KovanLLM()._harici_url(), "https://ornek.test/v1/chat/completions")

    def test_istek_govdesi_basliklar_ve_thinking_text_yaniti(self):
        url, state = self.stub(mode="thinking_text", answer="Merhaba KOVAN")
        env = anthropic_env(url + "/deepseek/", key="anthropic-test-anahtar",
                            KOVAN_LLM_MODEL="deepseek-v4.1-flash-1214",
                            KOVAN_LLM_MAX_TOKENS="4096", KOVAN_LLM_TEMPERATURE="0.7")
        with mock.patch.dict(os.environ, env, clear=True):
            llm = kl.KovanLLM(base="http://127.0.0.1:1", service_files=[],
                              poll_interval=0.01, poll_timeout=5)
            self.assertTrue(llm.harici)
            self.assertEqual(llm.protokol, "anthropic")
            r = llm.ask("selam")
        # G3.6: Anthropic stop_reason yanita eklenir (burada "end_turn")
        self.assertEqual(set(r.keys()), {"text", "seconds", "error", "stop_reason"})
        self.assertEqual(r["text"], "Merhaba KOVAN")
        self.assertIsNone(r["error"])
        self.assertEqual(r["stop_reason"], "end_turn")
        self.assertIsInstance(r["seconds"], (int, float))
        self.assertEqual(len(state["istekler"]), 1)
        istek = state["istekler"][0]
        self.assertEqual(istek["path"], "/deepseek/v1/messages")
        self.assertEqual(istek["x-api-key"], "anthropic-test-anahtar")
        self.assertEqual(istek["anthropic-version"], "2023-06-01")
        self.assertEqual(istek["ctype"], "application/json")
        self.assertIsNone(istek["auth"])  # Anthropic modunda Bearer yok
        self.assertEqual(istek["govde"], {
            "model": "deepseek-v4.1-flash-1214",
            "max_tokens": 4096,
            "messages": [{"role": "user", "content": "selam"}],
        })

    def test_coklu_text_bloklari_satirla_birlesir_thinking_yoksayilir(self):
        url, _ = self.stub(mode="multi_text")
        with mock.patch.dict(os.environ, anthropic_env(url + "/deepseek"), clear=True):
            r = kl.KovanLLM().ask("selam")
        self.assertIsNone(r["error"])
        self.assertEqual(r["text"], "ilk parca\nikinci parca")

    def test_yalniz_thinking_metin_blogu_yok_hatasi(self):
        url, _ = self.stub(mode="thinking_only")
        with mock.patch.dict(os.environ, anthropic_env(url + "/deepseek"), clear=True):
            r = kl.KovanLLM().ask("selam")
        self.assertEqual(r["text"], "")
        self.assertEqual(r["error"], "gecersiz yanit: metin blogu yok (max_tokens kucuk olabilir)")

    def test_openai_bicimi_yedek_olarak_kabul_edilir(self):
        url, _ = self.stub(mode="openai_fallback", answer="yedek cevap")
        with mock.patch.dict(os.environ, anthropic_env(url + "/deepseek"), clear=True):
            r = kl.KovanLLM().ask("selam")
        self.assertEqual(r["text"], "yedek cevap")
        self.assertIsNone(r["error"])

    def test_max_tokens_env_varsayilan_gecersiz_ve_ust_sinirsiz(self):
        for ham, beklenen in ((None, 4096), ("", 4096), ("8192", 8192), (" 2048 ", 2048),
                              ("100000", 100000), ("0", 4096), ("-5", 4096),
                              ("abc", 4096), ("12.5", 4096)):
            with self.subTest(KOVAN_LLM_MAX_TOKENS=ham):
                extra = {} if ham is None else {"KOVAN_LLM_MAX_TOKENS": ham}
                with mock.patch.dict(os.environ, anthropic_env(None, key="k", **extra), clear=True):
                    self.assertEqual(kl.KovanLLM().max_tokens, beklenen)
        # env'deki deger istek govdesine yansir
        url, state = self.stub(mode="text_only")
        with mock.patch.dict(os.environ, anthropic_env(url + "/deepseek", KOVAN_LLM_MAX_TOKENS="1234"), clear=True):
            r = kl.KovanLLM().ask("selam")
        self.assertIsNone(r["error"])
        self.assertEqual(state["istekler"][0]["govde"]["max_tokens"], 1234)

    def test_thinking_disabled_env_govdeye_eklenir_varsayilan_yok(self):
        with mock.patch.dict(os.environ, anthropic_env("https://ornek.test/deepseek"), clear=True):
            _u, govde, _b = kl.KovanLLM()._harici_istek("selam")
        self.assertNotIn("thinking", govde)                      # varsayilan: parametre gönderilmez
        with mock.patch.dict(os.environ, anthropic_env("https://ornek.test/deepseek",
                                                       KOVAN_LLM_THINKING=" Disabled "), clear=True):
            _u, govde, _b = kl.KovanLLM()._harici_istek("selam")
        self.assertEqual(govde["thinking"], {"type": "disabled"})
        self.assertEqual(govde["messages"], [{"role": "user", "content": "selam"}])
        with mock.patch.dict(os.environ, openai_env("https://ornek.test/v1", KOVAN_LLM_THINKING="disabled"), clear=True):
            _u, govde, _b = kl.KovanLLM()._harici_istek("selam")
        self.assertNotIn("thinking", govde)                      # OpenAI protokolünde eklenmez

    def test_files_anthropic_icerik_bloklari(self):
        url, state = self.stub(mode="text_only", answer="gorsel yorumu")
        with mock.patch.dict(os.environ, anthropic_env(url + "/deepseek"), clear=True):
            llm = kl.KovanLLM()
            r = llm.ask("resmi yorumla", files=[
                "data:image/png;base64,AAAA",
                {"uri": "data:image/jpeg;base64,BBBB"},
                "https://ornek.test/resim.jpg",
                {"url": "http://ornek.test/a.png"},
                {"image_url": {"url": "data:image/webp;base64,CCCC"}},
            ])
            llm.ask("duz metin")  # files yoksa icerik duz metin olmali
        self.assertIsNone(r["error"])
        self.assertEqual(r["text"], "gorsel yorumu")
        self.assertEqual(state["istekler"][0]["govde"]["messages"][0]["content"], [
            {"type": "text", "text": "resmi yorumla"},
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AAAA"}},
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "BBBB"}},
            {"type": "image", "source": {"type": "url", "url": "https://ornek.test/resim.jpg"}},
            {"type": "image", "source": {"type": "url", "url": "http://ornek.test/a.png"}},
            {"type": "image", "source": {"type": "base64", "media_type": "image/webp", "data": "CCCC"}},
        ])
        self.assertEqual(state["istekler"][1]["govde"]["messages"][0]["content"], "duz metin")

    def test_401_http_hatasi_istisna_firlatmaz(self):
        url, _ = self.stub(mode="401")
        with mock.patch.dict(os.environ, anthropic_env(url + "/deepseek"), clear=True):
            r = kl.KovanLLM().ask("selam")
        self.assertEqual(r["text"], "")
        self.assertTrue(r["error"].startswith("http-401"))
        self.assertIn("invalid x-api-key", r["error"])

    def test_gecersiz_yanit_bicimleri(self):
        for mod in ("badjson", "empty_content"):
            with self.subTest(mode=mod):
                url, _ = self.stub(mode=mod)
                with mock.patch.dict(os.environ, anthropic_env(url + "/deepseek"), clear=True):
                    r = kl.KovanLLM().ask("selam")
                self.assertEqual(r["text"], "")
                self.assertTrue(r["error"].startswith("gecersiz yanit"))

    def test_zaman_asimi(self):
        url, _ = self.stub(mode="slow", delay=1.0)
        env = anthropic_env(url + "/deepseek", KOVAN_LLM_TIMEOUT="0.3")
        with mock.patch.dict(os.environ, env, clear=True):
            llm = kl.KovanLLM()
            t0 = time.time()
            r = llm.ask("selam")
            gecen = time.time() - t0
        self.assertEqual(r["text"], "")
        self.assertEqual(r["error"], "zaman asimi")
        self.assertLess(gecen, 0.9)

    def test_baglanti_hatasi(self):
        dead = f"http://127.0.0.1:{free_port()}/deepseek"
        with mock.patch.dict(os.environ, anthropic_env(dead), clear=True):
            r = kl.KovanLLM().ask("selam")
        self.assertEqual(r["text"], "")
        self.assertTrue(r["error"].startswith("baglanti hatasi"))


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""KOVAN - Paket 2: CPU hizli mod + harici OpenAI-uyumlu LLM testleri.

Torch/model/GPU/Gercek LLM GEREKTIRMEZ: sahte emb/reranker nesneleri, temp mini index,
yerel sahte OpenAI-uyumlu HTTP sunucusu (127.0.0.1).

Kapsam:
  - kovan_paths.cpu_hizli(): KOVAN_CPU_HIZLI cozumleme (auto/cpu/cuda, 0/1, bilinmeyen)
  - ask_kovan.rerank_puanla: normal mod pencere (pairs > metin), CPU hizli mod tek pencere
  - ask_kovan.retrieve: cand normal 24 / CPU hizli 12, KOVAN_CPU_CAND, acik cand
  - ask_kovan.cpu_hizli_iplik_ayarla: CPU hizli modda torch.set_num_threads(CPU_HIZLI_IPLIK) bir kez
  - harici LLM entegrasyonu: answer() 401 -> LLMHatasi; basarili cevap; ask_hibrit HATA-LLM;
    ceviri_terimleri Ingilizce terimler; .env.example satirlari

Kosu (runtime kokunden):
  python -m unittest discover -s tests -p "test_paket_modu.py" -v
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import numpy as np

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import ask_kovan as AK  # noqa: E402
import hybrid_ask as HA  # noqa: E402
import kovan_paths as KP  # noqa: E402


# ------------------------------------------------------------------ sahte modeller
class SahteRR:
    """CrossEncoder taklidi: .predict cagrilarini ve ciftleri kaydeder."""

    def __init__(self, skor_fn):
        self.skor_fn = skor_fn
        self.cagrilar = []   # her predict cagrisindaki cift sayisi
        self.ciftler = []    # tum (q, pencere) ciftleri

    def predict(self, pairs, show_progress_bar=False):
        pairs = list(pairs)
        self.cagrilar.append(len(pairs))
        self.ciftler.extend(pairs)
        return np.array([self.skor_fn(q, p) for q, p in pairs], dtype=np.float32)


class SahteEmb:
    def __init__(self, v=None):
        self.v = np.asarray(v if v is not None else [1.0, 0.0, 0.0, 0.0], dtype=np.float32)

    def encode(self, qs, normalize_embeddings=True):
        return np.tile(self.v, (len(list(qs)), 1))


def _metin_cak(uzunluk, parca, konum):
    L = ["a"] * uzunluk
    L[konum:konum + len(parca)] = list(parca)
    return "".join(L)


# ------------------------------------------------------------------ sahte OpenAI ucu
def make_openai_stub(mode="ok", answer="Merhaba KOVAN", delay=0.0):
    """mode: ok | 401 | slow | badjson | nocontent | list."""
    state = {"mode": mode, "answer": answer, "delay": delay, "istekler": [], "govde": None}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, data, ctype="application/json"):
            if isinstance(data, str):
                data = data.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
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
            state["govde"] = govde
            m = state["mode"]
            if m == "slow":
                time.sleep(float(state["delay"] or 1.0))
                m = "ok"
            if m == "401":
                self._send(401, json.dumps({"error": {"message": "Invalid API key", "type": "auth"}}))
                return
            if m == "badjson":
                self._send(200, "{bozuk json")
                return
            if m == "nocontent":
                self._send(200, json.dumps({"choices": []}))
                return
            if m == "list":
                icerik = [{"type": "text", "text": "parca1"}, {"type": "text", "text": "parca2"}]
            else:
                icerik = state["answer"]
            self._send(200, json.dumps({
                "id": "chatcmpl-test", "object": "chat.completion",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": icerik},
                             "finish_reason": "stop"}],
            }))

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}", state


def _harici_env(url, key="test-anahtar", **extra):
    """Mevcut ortamdan KOVAN_LLM_* degiskenlerini cikarip harici mod degerlerini koyar."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("KOVAN_LLM_")}
    env["KOVAN_LLM_PROTOKOL"] = "openai"  # .env'de anthropic olsa bile bu testler OpenAI-uyumlu yolu sınar
    if key is not None:
        env["KOVAN_LLM_API_KEY"] = key
    if url is not None:
        env["KOVAN_LLM_API_URL"] = url
    env.update({k: str(v) for k, v in extra.items()})
    return env


# ==================================================================================
# 1) kovan_paths.cpu_hizli()
# ==================================================================================
class TestCpuHizliCozumleme(unittest.TestCase):
    def _coz(self, env_deger, cihaz):
        temiz = {k: v for k, v in os.environ.items() if k != "KOVAN_CPU_HIZLI"}
        if env_deger is not None:
            temiz["KOVAN_CPU_HIZLI"] = env_deger
        with mock.patch.dict(os.environ, temiz, clear=True), \
                mock.patch.object(KP, "device", return_value=cihaz):
            return KP.cpu_hizli()

    def test_yok_ve_auto_cihaza_gore(self):
        for deger in (None, "", "auto", "AUTO", " auto "):
            with self.subTest(deger=deger):
                self.assertTrue(self._coz(deger, "cpu"))
                self.assertFalse(self._coz(deger, "cuda"))
                self.assertFalse(self._coz(deger, "cuda:0"))

    def test_kapatan_degerler(self):
        for deger in ("0", "false", "FALSE", "off", "hayir", "no", " False "):
            with self.subTest(deger=deger):
                self.assertFalse(self._coz(deger, "cpu"))
                self.assertFalse(self._coz(deger, "cuda"))

    def test_acan_degerler(self):
        for deger in ("1", "true", "TRUE", "evet", "acik", "on", " On "):
            with self.subTest(deger=deger):
                self.assertTrue(self._coz(deger, "cpu"))
                self.assertTrue(self._coz(deger, "cuda"))

    def test_taninmayan_deger_auto_gibi(self):
        for deger in ("belki", "2", "xyz"):
            with self.subTest(deger=deger):
                self.assertTrue(self._coz(deger, "cpu"))
                self.assertFalse(self._coz(deger, "cuda"))

    def test_all_icinde(self):
        self.assertIn("cpu_hizli", KP.__all__)
        self.assertTrue(callable(KP.cpu_hizli))


# ==================================================================================
# 2) rerank_puanla: normal pencere / CPU hizli tek pencere
# ==================================================================================
class TestRerankPuanlaModu(unittest.TestCase):
    def setUp(self):
        self.metinler = [
            _metin_cak(300, "AAA", 297),        # kisa: tek pencere -> 0.20
            _metin_cak(1200, "HEDEF", 1045),    # uzun: normalde 350-1050 penceresi 0.95; tam metin 0.05
            _metin_cak(800, "ZZZ", 797),        # sonu ZZZ -> 0.10
        ]
        self.q = "phugoid nedir?"

    @staticmethod
    def _skor_fn(soru, pencere):
        if pencere.endswith("HEDEF"):
            return 0.95
        if pencere.endswith("AAA"):
            return 0.20
        if pencere.endswith("ZZZ"):
            return 0.10
        return 0.05

    def _calistir(self, cpu_hizli):
        rr = SahteRR(self._skor_fn)
        with mock.patch.object(KP, "cpu_hizli", return_value=cpu_hizli):
            skorlar = AK.rerank_puanla(rr, self.q, self.metinler)
        return rr, skorlar

    def test_normal_mod_pencere_basar(self):
        rr, skorlar = self._calistir(False)
        self.assertEqual(rr.cagrilar, [6])   # 1 + 3 + 2 pencere (W=700/350)
        self.assertEqual(len(rr.ciftler), 6)
        self.assertEqual([round(s, 4) for s in skorlar], [0.20, 0.95, 0.10])

    def test_cpu_hizli_tek_pencere_pairs_esit_metin_sayisi(self):
        rr, skorlar = self._calistir(True)
        self.assertEqual(rr.cagrilar, [3])   # metin basina tek pencere (bolme yok)
        self.assertEqual(len(rr.ciftler), 3)
        self.assertEqual([p for _q, p in rr.ciftler], self.metinler)
        # skor = tam metnin tek skoru (uzun metnin gizli penceresi artik yok)
        self.assertEqual([round(s, 4) for s in skorlar], [0.20, 0.05, 0.10])
        self.assertTrue(all(isinstance(s, float) for s in skorlar))

    def test_bos_liste_predict_cagirmaz(self):
        for cpu_hizli in (False, True):
            rr = SahteRR(self._skor_fn)
            with mock.patch.object(KP, "cpu_hizli", return_value=cpu_hizli):
                self.assertEqual(AK.rerank_puanla(rr, "s", []), [])
            self.assertEqual(rr.cagrilar, [])

    def test_sabitler_degismedi(self):
        self.assertEqual(AK.RERANK_PENCERE_KAR, 700)
        self.assertEqual(AK.RERANK_ADIM_KAR, 350)
        self.assertEqual(AK.CAND_CPU_HIZLI, 12)


# ==================================================================================
# 3) retrieve: cand 24 normal / 12 CPU hizli + KOVAN_CPU_CAND + acik cand
# ==================================================================================
class TestRetrieveCandModu(unittest.TestCase):
    N = 30

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_paket_cand_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        idxd = self.tmp / "index" / "vector"
        idxd.mkdir(parents=True, exist_ok=True)
        E = np.zeros((self.N, 4), dtype=np.float32)
        for i in range(self.N):
            E[i] = [1.0 - i * 0.02, 0.05, 0.0, 0.0]
        E /= np.linalg.norm(E, axis=1, keepdims=True)
        np.save(idxd / "_all.npy", E)
        self.meta = [{"book": f"kitap-{i}", "p0": i + 1, "p1": i + 1, "text": f"parca metni {i}"}
                     for i in range(self.N)]
        (idxd / "_all.meta.jsonl").write_text(
            "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in self.meta), encoding="utf-8")
        self.idxd = idxd
        # Ayarlarin gercek petekten okunmamasi icin ROOT gecici bos dizin (config yok -> top_k 5)
        self._patches = [
            mock.patch.object(AK, "ROOT", self.tmp),
            mock.patch.object(AK, "IDXD", idxd),
        ]
        for p in self._patches:
            p.start()
            self.addCleanup(p.stop)

    def _retrieve(self, cpu_hizli=True, env_extra=None, **kw):
        rr = SahteRR(lambda q, p: 0.5)
        env = {k: v for k, v in os.environ.items() if k != "KOVAN_CPU_CAND"}
        env.update(env_extra or {})
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(KP, "cpu_hizli", return_value=cpu_hizli), \
                mock.patch.object(AK, "emb_model", return_value=SahteEmb([1.0, 0.0, 0.0, 0.0])), \
                mock.patch.object(AK, "rerank_model", return_value=rr):
            hits = AK.retrieve("soru", **kw)
        return rr, hits

    def test_normal_mod_cand_24(self):
        rr, hits = self._retrieve(cpu_hizli=False)
        self.assertEqual(rr.cagrilar, [24])
        self.assertEqual(len(hits), 5)   # config yok -> varsayilan top_k 5
        # en yakin 24 aday rerank'a gider; ilk aday en yuksek vektor benzerlikli
        self.assertEqual(len(rr.ciftler), 24)

    def test_cpu_hizli_mod_cand_12(self):
        rr, hits = self._retrieve(cpu_hizli=True)
        self.assertEqual(rr.cagrilar, [12])
        self.assertEqual(len(hits), 5)
        self.assertEqual(len(rr.ciftler), 12)

    def test_acik_cand_verilince_ona_uyulur(self):
        rr, _ = self._retrieve(cpu_hizli=True, cand=7)
        self.assertEqual(rr.cagrilar, [7])
        rr2, _ = self._retrieve(cpu_hizli=False, cand=5)
        self.assertEqual(rr2.cagrilar, [5])
        rr3, _ = self._retrieve(cpu_hizli=True, cand=30)
        self.assertEqual(rr3.cagrilar, [30])

    def test_kovan_cpu_cand_env_ezmesi_ve_sinirlar(self):
        rr, _ = self._retrieve(cpu_hizli=True, env_extra={"KOVAN_CPU_CAND": "6"})
        self.assertEqual(rr.cagrilar, [6])
        rr, _ = self._retrieve(cpu_hizli=True, env_extra={"KOVAN_CPU_CAND": "24"})
        self.assertEqual(rr.cagrilar, [24])
        for gecersiz in ("1", "3", "25", "99", "abc", "0", "-5"):
            with self.subTest(gecersiz=gecersiz):
                rr, _ = self._retrieve(cpu_hizli=True, env_extra={"KOVAN_CPU_CAND": gecersiz})
                self.assertEqual(rr.cagrilar, [12])
        # normal modda KOVAN_CPU_CAND etkisiz
        rr, _ = self._retrieve(cpu_hizli=False, env_extra={"KOVAN_CPU_CAND": "6"})
        self.assertEqual(rr.cagrilar, [24])

    def test_top_k_ve_cand_bagimsiz(self):
        rr, hits = self._retrieve(cpu_hizli=True, top_k=2)
        self.assertEqual(rr.cagrilar, [12])
        self.assertEqual(len(hits), 2)


# ==================================================================================
# 4) CPU hizli mod torch iplik ayari
# ==================================================================================
class TestCpuHizliIplik(unittest.TestCase):
    def setUp(self):
        self._eski_bayrak = AK._CPU_IPLIK_UYGULANDI
        AK._CPU_IPLIK_UYGULANDI = False
        self.addCleanup(self._geri_yukle)

    def _geri_yukle(self):
        AK._CPU_IPLIK_UYGULANDI = self._eski_bayrak

    def test_cpu_hizli_modda_set_num_threads_bir_kez(self):
        cagri = []
        sahte_torch = types.SimpleNamespace(
            set_num_threads=lambda n: cagri.append(int(n)),
            get_num_threads=lambda: 20)
        with mock.patch.dict(sys.modules, {"torch": sahte_torch}), \
                mock.patch.object(KP, "cpu_hizli", return_value=True):
            self.assertTrue(AK.cpu_hizli_iplik_ayarla())
            self.assertTrue(AK.cpu_hizli_iplik_ayarla())
        beklenen = max(1, min(int(AK.CPU_HIZLI_IPLIK), int(os.cpu_count() or AK.CPU_HIZLI_IPLIK)))
        self.assertEqual(cagri, [beklenen])
        self.assertEqual(AK.cpu_hizli_iplik_sayisi(), beklenen)
        self.assertGreaterEqual(AK.CPU_HIZLI_IPLIK, 1)
        self.assertLessEqual(AK.CPU_HIZLI_IPLIK, 32)
        self.assertEqual(AK.CPU_HIZLI_IPLIK, 20)   # aero-control iplik deneyi sonucu

    def test_gpu_modunda_dokunmaz(self):
        cagri = []
        sahte_torch = types.SimpleNamespace(
            set_num_threads=lambda n: cagri.append(int(n)),
            get_num_threads=lambda: 20)
        with mock.patch.dict(sys.modules, {"torch": sahte_torch}), \
                mock.patch.object(KP, "cpu_hizli", return_value=False):
            self.assertFalse(AK.cpu_hizli_iplik_ayarla())
        self.assertEqual(cagri, [])


# ==================================================================================
# 5) Harici OpenAI-uyumlu LLM entegrasyonu (answer / ask_hibrit / ceviri_terimleri)
# ==================================================================================
class TestHariciLLMEntegrasyon(unittest.TestCase):
    def setUp(self):
        self._servers = []
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_paket_llm_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        HA._KART_IND.clear()
        self._patches = [
            mock.patch.object(AK, "ROOT", self.tmp),
            mock.patch.object(AK, "CARDSD", self.tmp / "kart_yok"),
            mock.patch.object(AK, "_CARDS", None),
        ]
        for p in self._patches:
            p.start()
            self.addCleanup(p.stop)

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

    def _hit(self, book="b1", p0=1, p1=1, text="parca metni phugoid", skor=0.9):
        return ({"book": book, "p0": p0, "p1": p1, "text": text}, skor)

    def test_env_example_harici_satirlar(self):
        metin = (RUNTIME / ".env.example").read_text(encoding="utf-8")
        for parca in ("KOVAN_LLM_API_KEY=", "KOVAN_LLM_API_URL=https://api.openai.com/v1",
                      "KOVAN_LLM_MODEL=gpt-4o-mini"):
            self.assertIn(parca, metin)
        # yorum satiri olarak eklenmis olmali (yorumsuz aktif satir degil)
        for ln in metin.splitlines():
            if "KOVAN_LLM_API_KEY" in ln or "KOVAN_LLM_API_URL" in ln or "KOVAN_LLM_MODEL" in ln:
                self.assertTrue(ln.lstrip().startswith("#"), f"yorum degil: {ln!r}")

    def test_answer_401_LLMHatasi_firlatir(self):
        url, state = self.stub(mode="401")
        with mock.patch.dict(os.environ, _harici_env(url + "/v1"), clear=True):
            with self.assertRaises(AK.LLMHatasi) as cm:
                AK.answer("soru?", [self._hit()], cards=[])
        self.assertTrue(str(cm.exception).startswith("http-401"))
        self.assertTrue(cm.exception.error.startswith("http-401"))
        self.assertEqual(len(state["istekler"]), 1)
        self.assertEqual(state["istekler"][0]["path"], "/v1/chat/completions")
        self.assertEqual(state["istekler"][0]["auth"], "Bearer test-anahtar")

    def test_answer_harici_basarili_cevap_ve_prompt(self):
        url, state = self.stub(mode="ok", answer="Cevap [K1] phugoid")
        with mock.patch.dict(os.environ, _harici_env(url + "/v1"), clear=True):
            txt, secs = AK.answer("soru?", [self._hit()], cards=[])
        self.assertEqual(txt, "Cevap [K1] phugoid")
        self.assertIsInstance(secs, (int, float))
        self.assertEqual(len(state["istekler"]), 1)
        istek = state["istekler"][0]
        self.assertEqual(istek["auth"], "Bearer test-anahtar")
        self.assertEqual(istek["ctype"], "application/json")
        govde = istek["govde"]
        self.assertEqual(govde["model"], "gpt-4o-mini")
        self.assertEqual(govde["messages"][0]["role"], "user")
        icerik = govde["messages"][0]["content"]
        self.assertIn("SORU: soru?", icerik)
        self.assertIn("[K1] (b1 s.1-1) parca metni phugoid", icerik)
        self.assertLess(secs, 30)

    def test_ask_hibrit_401_HATA_LLM_etiketi_ve_hata_alani(self):
        url, state = self.stub(mode="401")
        hits = [self._hit(skor=0.9)]
        env = _harici_env(url + "/v1")
        env["KOVAN_RR_ESIK"] = ""
        env["KOVAN_MOTOR"] = ""
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(HA, "retrieve_kovan", return_value=(hits, 0.4)):
            r = HA.ask_hibrit("soru?", motor="graphrag", root=self.tmp)
        self.assertEqual(r["motor"], "HATA-LLM")
        self.assertTrue(r["etiket"].startswith("[MOTOR: HATA — LLM: http-401"))
        self.assertTrue(str(r["hata"]).startswith("http-401"))
        self.assertTrue(r["text"].startswith("LLM hatası: http-401"))
        self.assertEqual(r["sources"], [])
        self.assertFalse(r["ret"])
        self.assertEqual(r["yol"], "hata")
        self.assertEqual(len(state["istekler"]), 1)

    def test_ask_hibrit_harici_basarili_native(self):
        url, state = self.stub(mode="ok", answer="Phugoid uzun periyotlu salinimdir [K1].")
        hits = [self._hit(skor=0.9)]
        env = _harici_env(url + "/v1")
        env["KOVAN_RR_ESIK"] = ""
        env["KOVAN_MOTOR"] = ""
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(HA, "retrieve_kovan", return_value=(hits, 0.4)):
            r = HA.ask_hibrit("soru?", motor="graphrag", root=self.tmp)
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertIn("Phugoid uzun periyotlu", r["text"])
        self.assertIsNone(r["hata"])
        self.assertEqual(len(state["istekler"]), 1)
        self.assertEqual(state["istekler"][0]["auth"], "Bearer test-anahtar")

    def test_ceviri_terimleri_harici_uctan_ingilizce_terimler(self):
        url, state = self.stub(mode="ok", answer="phugoid, longitudinal stability, damping ratio")
        with mock.patch.dict(os.environ, _harici_env(url + "/v1"), clear=True):
            terimler = HA.ceviri_terimleri("uçak kararlılığı nedir?")
        self.assertIsInstance(terimler, list)
        for beklenen in ("phugoid", "longitudinal", "stability", "damping", "ratio"):
            self.assertIn(beklenen, terimler)
        self.assertEqual(len(state["istekler"]), 1)
        govde = state["istekler"][0]["govde"]
        self.assertIn("SORU: uçak kararlılığı nedir?", govde["messages"][0]["content"])
        self.assertEqual(state["istekler"][0]["auth"], "Bearer test-anahtar")

    def test_ceviri_terimleri_401_None_doner(self):
        url, _ = self.stub(mode="401")
        with mock.patch.dict(os.environ, _harici_env(url + "/v1"), clear=True):
            self.assertIsNone(HA.ceviri_terimleri("uçak kararlılığı nedir?"))


if __name__ == "__main__":
    unittest.main(verbosity=2)

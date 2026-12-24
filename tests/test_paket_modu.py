# -*- coding: utf-8 -*-
"""KOVAN - Paket 2: CPU hizli mod testleri (torch/model/GPU/ag GEREKTIRMEZ).

Sahte emb/reranker nesneleri + temp mini index ile:
  - kovan_paths.cpu_hizli(): KOVAN_CPU_HIZLI cozumleme (auto/cpu/cuda, 0/1, bilinmeyen)
  - ask_kovan.rerank_puanla: normal mod pencere (pairs > metin), CPU hizli mod tek pencere
  - ask_kovan.retrieve: cand normal 24 / CPU hizli 12, KOVAN_CPU_CAND, acik cand
  - ask_kovan.cpu_hizli_iplik_ayarla: CPU hizli modda torch.set_num_threads(CPU_HIZLI_IPLIK) bir kez

Kosu (runtime kokunden):
  python -m unittest discover -s tests -p "test_paket_modu.py" -v
"""
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import ask_kovan as AK  # noqa: E402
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


if __name__ == "__main__":
    unittest.main(verbosity=2)

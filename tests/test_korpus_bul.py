# -*- coding: utf-8 -*-
"""Sorunun korpusunu bulma (korpus_bul.py) ve paneldeki yönlendirme — ağ ve LLM yok."""
import json
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cevap_servisi as cs  # noqa: E402
import korpus_bul as kb  # noqa: E402
import kovan_panel as kp  # noqa: E402
import test_toplama as tt  # noqa: E402


class BulTestleri(tt.Temel):
    def setUp(self):
        super().setUp()
        self.kok = self.sp.parent
        for k, eserler in (("ucus", ["dutch-roll-analysis", "flight-dynamics"]), ("difuzyon", ["denoising-diffusion"]), ("bos", [])):
            (self.kok / k / "cleaned").mkdir(parents=True)
            for e in eserler:
                (self.kok / k / "cleaned" / e).mkdir()
        self.p = [{"slug": "bos", "baslik": "Boş", "eser": 0}, {"slug": "difuzyon", "baslik": "Difüzyon", "eser": 1},
                  {"slug": "ucus", "baslik": "Uçuş", "eser": 2}]

    def test_llm_secer_bos_korpus_sunulmaz(self):
        istem = []
        self.assertEqual(kb.bul("s", self.p, self.kok, "difuzyon", lambda m: istem.append(m) or 'x {"no": 2}'), "ucus")
        self.assertNotIn("Boş", istem[0])
        self.assertIn("dutch roll analysis", istem[0])

    def test_buyuk_korpusta_sorulan_eser_ornekler_arasinda(self):
        for i in range(400):
            (self.kok / "ucus" / "cleaned" / f"flight-model-study-{i:03d}").mkdir(parents=True)
        (self.kok / "ucus" / "cleaned" / "kvpop-cache-model-compression").mkdir()
        istem = []
        kb.bul("KVpop'un model sıkıştırması nasıl?", self.p, self.kok, "difuzyon", lambda m: istem.append(m) or '{"no": 1}')
        self.assertIn("örnek eserler: kvpop cache model compression;", istem[0])       # ayırt edici kelime en başta
        self.assertLessEqual(istem[0].count("flight model study"), kb.ORNEK)
        self.assertGreater(istem[0].count("flight model study"), kb.ORNEK // 2)

    def test_llm_bozuksa_kelime_sonra_simdiki(self):
        def patla(m):
            raise RuntimeError()
        for sor in (None, patla, lambda m: "bilmem", lambda m: '{"no": 9}'):
            self.assertEqual(kb.bul("What is dutch roll?", self.p, self.kok, "difuzyon", sor), "ucus")
            self.assertEqual(kb.bul("bu nedir", self.p, self.kok, "difuzyon", sor), "difuzyon")
        with mock.patch.object(kb, "EN_COK_SN", 0.05):                                # yavaş LLM soruyu bekletmez
            t0 = time.monotonic()
            self.assertEqual(kb.bul("dutch roll", self.p, self.kok, "difuzyon", lambda m: time.sleep(2) or '{"no": 1}'), "ucus")
            self.assertLess(time.monotonic() - t0, 1.5)
        self.assertEqual(kb.bul("x", self.p[:2], self.kok, "ucus"), "difuzyon")      # tek dolu korpus
        self.assertEqual(kb.bul("x", [], self.kok, "ucus"), "ucus")


class YonlendirmeTestleri(tt.HttpTestleri):
    test_komutlar = test_hedefsiz_istek_yeni_korpus_ister = test_korpus_secimi = test_yabanci_site_reddedilir = None

    def test_soru_dogru_korpusa_gider_raf_degismez(self):
        for k, e in (("petek", "dutch-roll"), ("diger", "denoising")):
            d = self.sp.parent / k / "cleaned" / e
            d.mkdir(parents=True)
            (d / f"{e}.md").write_text("x", encoding="utf-8")
            v = self.sp.parent / k / "index" / "vector"                            # dizini olmayan eser aranamaz, soru almaz
            v.mkdir(parents=True)
            for ad in (e, "_all"):                                                 # arama ortak dizini (_all) okur
                (v / f"{ad}.npy").write_bytes(b"")
        (self.sp.parent / "diger" / "kimlikler.json").write_text(
            json.dumps({"eserler": {"denoising": {"baslik": "Denoising Paper", "yazar": "Ho"}}}), encoding="utf-8")
        self.srv._korpus_llm = lambda m: ""

        def sor(servis, soru):
            return {"text": servis.space.name, "sources": ["denoising s.1-2 (rr=0.5)"]}
        with mock.patch.object(cs.CevapServisi, "sor", sor):
            kod, y = self._post("/api/sor", {"soru": "denoising nedir?"})
            self.assertEqual((kod, y["sonuc"]["text"], y["petek"]), (200, "diger", "diger"))
            self.assertEqual(y["eserler"], {"denoising": {"baslik": "Denoising Paper", "yazar": "Ho"}})
            self.assertEqual(self.srv.space.name, "petek")                     # yüklemeler başka korpusa kaymaz
            self.assertEqual(self._post("/api/sor", {"soru": "dutch roll?"})[1]["petek"], "petek")
            self.srv.servis.kapat = lambda: False                              # soru sürerken korpus değişmez
            self.assertEqual(self._post("/api/sor", {"soru": "denoising?"})[0], 409)
            self.assertEqual(self.srv.servis.space.name, "petek")

    def test_sayfada_korpus_listesi_yok(self):
        self.assertNotIn("petekSec", kp.__loader__.get_source("kovan_panel"))


if __name__ == "__main__":
    unittest.main()

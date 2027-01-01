# -*- coding: utf-8 -*-
"""Çeviri sürerken biten eserler arka planda aranabilir olur ve haritası çıkarılır (kovan_grind.ArkaPlan).

Aşama scriptleri sahtedir; koşu: python -m unittest tests.test_arka_plan
"""
import argparse
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import kovan_grind as kg  # noqa: E402

BAS = '''import os, sys, time
from pathlib import Path
S = Path(os.environ["KOVAN_SPACE"])
def iz(x):
    with open(S / "iz.txt", "a", encoding="utf-8") as f:
        f.write(x + "\\n")
hazir = len(list(S.glob("cleaned/*/*.md")))
'''
MARKER = BAS + '''
n = int(sys.argv[sys.argv.index("--parca") + 1])
yok = [p for p in sorted(S.glob("sources/raw/*.pdf")) if not (S / "cleaned" / p.stem / (p.stem + ".md")).is_file()]
iz("ceviri basladi")
for p in yok[:n]:
    (S / "cleaned" / p.stem).mkdir(parents=True)
    (S / "cleaned" / p.stem / (p.stem + ".md")).write_text("x", encoding="utf-8")
son = time.time() + 20          # ilk parcadan sonra arka plan işini görmeden bitmez
while len(yok) <= n and BEKLE and not (S / "harita.txt").exists() and time.time() < son:
    time.sleep(0.05)
iz("ceviri bitti")
'''
VEKTOR = BAS + 'iz(f"vektor {hazir}")\n'
# iz önce yazılır: harita.txt'yi gören çeviri aynı anda iz yazarsa satırlardan biri kaybolur
HARITA = BAS + 'iz(f"harita {hazir}")\n(S / "harita.txt").write_text("var", encoding="utf-8")\n'


class ArkaPlanTestleri(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="arkaplan_", ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.space, self.scripts = Path(t.name) / "space", Path(t.name) / "scripts"
        for d in ("sources/raw", "cleaned", "outputs/logs"):
            (self.space / d).mkdir(parents=True)
        self.scripts.mkdir()
        for ad, deger in (("ARKA_PLAN_ARALIK", 0.05), ("ARKA_PLAN_EN_AZ", 1)):
            p = mock.patch.object(kg, ad, deger)
            p.start()
            self.addCleanup(p.stop)

    def ctx(self, pdf=4, stages=("convert", "vector", "graph"), bekle=True, vektor=VEKTOR, harita=HARITA, **secenek):
        for i in range(pdf):
            p = self.space / "sources" / "raw" / f"eser-{i}.pdf"
            p.write_bytes(b"%PDF")
            os.utime(p, (1, 1))
        for ad, govde in (("marker_runner.py", MARKER.replace("BEKLE", str(bekle))),
                          ("build_vector_index.py", vektor), ("batch_extract.py", harita)):
            (self.scripts / ad).write_text(govde, encoding="utf-8")
        args = argparse.Namespace(**{"convert_parca": 2, "skip_vector": False, "skip_graph": False, "workers": 1, **secenek})
        logs = self.space / "outputs" / "logs"
        return kg.Ctx(self.space, self.space / "inbox", logs, self.scripts, args, list(stages), "once",
                      kg.GrindLog(logs / "grind.log", echo=False), {**os.environ, "KOVAN_SPACE": str(self.space)}, 60)

    def iz(self):
        p = self.space / "iz.txt"
        return p.read_text(encoding="utf-8").splitlines() if p.is_file() else []

    def test_ceviri_surerken_biten_eserler_islenir(self):
        r = kg._pdf_alt_adimi(self.ctx(), "[tur 1]", {})
        self.assertTrue(r["ok"], r)
        iz = self.iz()
        self.assertEqual(iz.count("ceviri bitti"), 2)
        son = len(iz) - 1 - iz[::-1].index("ceviri bitti")
        self.assertTrue(any(x.startswith("vektor") for x in iz[:son]) and any(x.startswith("harita") for x in iz[:son]), iz)
        self.assertEqual(len(list(self.space.glob("cleaned/*/*.md"))), 4)
        self.assertFalse(any(t.name == "kovan-arka-plan" for t in threading.enumerate()))

    def test_arka_plan_hatasi_ceviriyi_bozmaz_ve_yinelenmez(self):
        r = kg._pdf_alt_adimi(self.ctx(pdf=6, bekle=False, vektor=VEKTOR + "sys.exit(3)\n"), "[tur 1]", {})
        self.assertTrue(r["ok"], r)
        iz = self.iz()
        self.assertEqual(iz.count("ceviri bitti"), 3)
        self.assertLessEqual(sum(x.startswith("vektor") for x in iz), 1)
        self.assertFalse(any(x.startswith("harita") for x in iz))

    def test_ceviri_kesilirse_arka_plan_isi_de_kesilir(self):
        ctx = self.ctx(harita=BAS + 'iz("harita basladi")\ntime.sleep(60)\niz("harita bitti")\n')
        (self.space / "cleaned" / "eser-0").mkdir()

        def kes(*_):
            (self.space / "cleaned" / "eser-0" / "eser-0.md").write_text("x", encoding="utf-8")
            son = time.time() + 40
            while "harita basladi" not in self.iz() and time.time() < son:
                time.sleep(0.05)
            raise KeyboardInterrupt

        with mock.patch.object(kg, "_pdf_parcalari", kes), self.assertRaises(KeyboardInterrupt):
            kg._pdf_alt_adimi(ctx, "[tur 1]", {})
        t0 = time.time()
        self.assertIn("harita basladi", self.iz())
        self.assertFalse(any(t.name == "kovan-arka-plan" for t in threading.enumerate()))
        self.assertLess(time.time() - t0, 5)
        self.assertNotIn("harita bitti", self.iz())

    def test_kucuk_turda_ve_kapali_asamada_acilmaz(self):
        self.assertTrue(kg.ArkaPlan.gerekli(self.ctx(), 3, 2))
        with mock.patch.object(kg, "ARKA_PLAN_EN_AZ", 40):        # eşik grup boyuna değil, birikecek esere bakar
            self.assertEqual([kg.ArkaPlan.gerekli(self.ctx(), n, 200) for n in (40, 41, 500)], [False, True, True])
            self.assertFalse(kg.ArkaPlan.gerekli(self.ctx(), 2, 2))
        self.assertFalse(kg.ArkaPlan.gerekli(self.ctx(stages=("convert",)), 3, 2))
        self.assertFalse(kg.ArkaPlan.gerekli(self.ctx(skip_graph=True), 3, 2))

    def test_buyuk_korpusta_daha_cok_eser_birikmesi_beklenir(self):
        ctx = self.ctx(pdf=0)
        for i in range(40):
            (self.space / "cleaned" / f"e{i}").mkdir()
            (self.space / "cleaned" / f"e{i}" / f"e{i}.md").write_text("x", encoding="utf-8")
        with kg.ArkaPlan(ctx, "[tur 1]"):
            time.sleep(0.4)
            (self.space / "cleaned" / "yeni").mkdir()
            (self.space / "cleaned" / "yeni" / "yeni.md").write_text("x", encoding="utf-8")
            time.sleep(0.6)                 # 1 yeni eser < 40 // 20
        self.assertEqual(self.iz(), [])


if __name__ == "__main__":
    unittest.main()

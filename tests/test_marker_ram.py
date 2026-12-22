# -*- coding: utf-8 -*-
"""KOVAN - marker_runner OCR RAM korumasi testleri (torch/model/ag GEREKTIRMEZ).

Kosu: python -m unittest tests.test_marker_ram -v
"""
import os
import sys
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import marker_runner as mr  # noqa: E402


class OcrRamGuardTests(unittest.TestCase):
    def test_gerekli_ram_formulu(self):
        self.assertEqual(mr.ocr_ram_gerekli_gb(0), 1.5)
        self.assertEqual(mr.ocr_ram_gerekli_gb(100), 3.3)      # 1.5 + 1.8
        self.assertEqual(mr.ocr_ram_gerekli_gb(420), 9.1)      # naval olcumu ~9.3 GB'a yakin
        self.assertEqual(mr.ocr_ram_gerekli_gb(-5), 1.5)       # negatif sayfa guvenli

    def test_yeterli_ve_yetersiz(self):
        yeter, gerek = mr.ram_yeterli(10.0, 420)
        self.assertTrue(yeter)
        self.assertEqual(gerek, 9.1)
        yeter, gerek = mr.ram_yeterli(3.0, 420)                # RAM sikisik -> atla
        self.assertFalse(yeter)
        self.assertEqual(gerek, 9.1)

    def test_sinirda(self):
        yeter, _ = mr.ram_yeterli(5.0, 100)                    # gerekli 3.3 -> yeter
        self.assertTrue(yeter)
        yeter, _ = mr.ram_yeterli(3.2, 100)                    # 3.2 < 3.3 -> yetmez
        self.assertFalse(yeter)

    def test_min_ram_override(self):
        yeter, gerek = mr.ram_yeterli(4.0, 10, min_ram_gb=5.0)  # taban 1.5 ama min 5.0
        self.assertFalse(yeter)
        self.assertEqual(gerek, 5.0)
        yeter, gerek = mr.ram_yeterli(6.0, 10, min_ram_gb=5.0)
        self.assertTrue(yeter)

    def test_psutil_yoksa_engellemez(self):
        yeter, gerek = mr.ram_yeterli(None, 420)               # olcum alinamadi -> engelleme
        self.assertTrue(yeter)
        self.assertEqual(gerek, 9.1)

    def test_ram_guard_env(self):
        old = os.environ.get("KOVAN_MARKER_RAM_GUARD")
        try:
            os.environ.pop("KOVAN_MARKER_RAM_GUARD", None)
            self.assertTrue(mr._ram_guard_acik())
            os.environ["KOVAN_MARKER_RAM_GUARD"] = "0"
            self.assertFalse(mr._ram_guard_acik())
            os.environ["KOVAN_MARKER_RAM_GUARD"] = "1"
            self.assertTrue(mr._ram_guard_acik())
        finally:
            if old is None:
                os.environ.pop("KOVAN_MARKER_RAM_GUARD", None)
            else:
                os.environ["KOVAN_MARKER_RAM_GUARD"] = old


if __name__ == "__main__":
    unittest.main()

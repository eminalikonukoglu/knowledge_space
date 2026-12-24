# -*- coding: utf-8 -*-
"""KOVAN - parametrik RAM limiti (kovan_paths) testleri.

Model/GPU GEREKTIRMEZ. Sert limit testi yalniz Windows'ta (Job Object) alt surecte kosar.
Kosu: python -m unittest tests.test_ram_limit -v
"""
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import kovan_paths as kp  # noqa: E402


class RamLimitTests(unittest.TestCase):
    def test_limit_env_override_ve_sifir(self):
        with mock.patch.dict(os.environ, {"KOVAN_RAM_LIMIT_GB": "2.5"}):
            self.assertEqual(kp.ram_limit_gb(), 2.5)
        with mock.patch.dict(os.environ, {"KOVAN_RAM_LIMIT_GB": "0"}):
            self.assertIsNone(kp.ram_limit_gb())      # 0 = limitsiz (.env'e de bakilmaz)
        with mock.patch.dict(os.environ, {"KOVAN_RAM_LIMIT_GB": "abc"}):
            self.assertIsNone(kp.ram_limit_gb())      # bozuk deger -> limitsiz

    def test_ram_uygun_limit_ve_bos_ram(self):
        with mock.patch.dict(os.environ, {"KOVAN_RAM_LIMIT_GB": "4"}):
            ok, msg = kp.ram_uygun(5.0, "test", bos_gb=20.0)
            self.assertFalse(ok)
            self.assertIn("limit-yetersiz", msg)
            ok, msg = kp.ram_uygun(2.0, "test", bos_gb=20.0)
            self.assertTrue(ok)
            ok, msg = kp.ram_uygun(2.0, "test", bos_gb=1.0)
            self.assertFalse(ok)
            self.assertIn("ram-yetersiz", msg)

    def test_ram_uygun_limitsizken_sadece_bos_ram(self):
        with mock.patch.dict(os.environ, {"KOVAN_RAM_LIMIT_GB": "0"}):
            ok, _ = kp.ram_uygun(10.0, bos_gb=20.0)
            self.assertTrue(ok)                        # limit yok, bos RAM yeterli
            ok, _ = kp.ram_uygun(50.0, bos_gb=20.0)
            self.assertFalse(ok)                       # limit yok ama bos RAM yetmez
            ok, msg = kp.ram_uygun(10.0, bos_gb=5.0)
            self.assertFalse(ok)
            self.assertIn("ram-yetersiz", msg)

    def test_ram_durum_sozlugu(self):
        d = kp.ram_durum()
        if d is None:
            self.skipTest("psutil yok")
        for k in ("limit_gb", "rss_gb", "commit_gb", "available_gb", "total_gb"):
            self.assertIn(k, d)
        self.assertGreaterEqual(d["rss_gb"], 0)

    def test_bekci_thread(self):
        # Ortamdan bagimsiz: baska test modulu (test_marker_dilimli) import sirasinda
        # KOVAN_RAM_LIMIT_BEKCI=0 koyabildiginden burada acikca "1" verilir.
        eski = kp._RAM_BEKCI["thread"]
        self.addCleanup(kp._RAM_BEKCI.__setitem__, "thread", eski)
        kp._RAM_BEKCI["thread"] = None
        with mock.patch.dict(os.environ, {"KOVAN_RAM_LIMIT_BEKCI": "1"}):
            kp.ram_bekci_baslat(limit_gb=1000.0)
            self.assertIsNotNone(kp._RAM_BEKCI["thread"])
            # ikinci cagri yeni thread baslatmaz
            self.assertFalse(kp.ram_bekci_baslat(limit_gb=1000.0))

    @unittest.skipUnless(os.name == "nt", "sert limit (Job Object) yalniz Windows")
    def test_sert_limit_alt_surecte_commit_tavani(self):
        """KOVAN_RAM_LIMIT_SERT=1 ile import edilen alt surecte 120 MB commit tavani uygulanir;
        bellek ayrimi tavani asinca MemoryError vermeli."""
        code = (
            "import sys\n"
            f"sys.path.insert(0, r'{SCRIPTS}')\n"
            "import kovan_paths as kp\n"
            "b = []\n"
            "try:\n"
            "    for i in range(60):\n"
            "        b.append(bytearray(10 * 1024 * 1024))\n"
            "    print('LIMIT_YOK')\n"
            "except MemoryError:\n"
            "    print('LIMIT_OK')\n"
        )
        env = dict(os.environ)
        env.update({"KOVAN_RAM_LIMIT_GB": "0.12", "KOVAN_RAM_LIMIT_SERT": "1",
                    "KOVAN_RAM_LIMIT_BEKCI": "0", "PYTHONIOENCODING": "utf-8"})
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=90, env=env)
        self.assertIn("LIMIT_OK", (r.stdout or "") + (r.stderr or ""),
                      f"rc={r.returncode} out={r.stdout!r} err={r.stderr[-300:]!r}")


if __name__ == "__main__":
    unittest.main()

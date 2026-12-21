# -*- coding: utf-8 -*-
"""KOVAN - P1 duzeltme testleri: marker_runner.done, batch_extract state, kur_kovan.

Torch/model GEREKTIRMEZ; gecici mini-space'lerde calisir.
Kosu (runtime kokunden):
  python -m unittest discover -s tests -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
PY = sys.executable

CLEAR_ENV = (
    "KOVAN_HOME", "KOVAN_SPACE", "KOVAN_SPACES_DIR", "KOVAN_SPACE_NAME",
    "KOVAN_MODELS_DIR", "KOVAN_MODEL_DIR", "KOVAN_DEVICE", "KOVAN_ENV_FILE",
    "HF_HOME", "HF_HUB_CACHE", "HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE",
)


def clean_env(**extra):
    env = dict(os.environ)
    for k in CLEAR_ENV:
        env.pop(k, None)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(SCRIPTS) + os.pathsep + env.get("PYTHONPATH", "")
    env.update({k: str(v) for k, v in extra.items()})
    return env


def run_py(code, env_extra=None, timeout=120):
    return subprocess.run(
        [PY, "-c", code], env=clean_env(**(env_extra or {})), cwd=str(RUNTIME),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout)


def run_kur(args, env_extra=None, timeout=120):
    return subprocess.run(
        [PY, str(SCRIPTS / "kur_kovan.py")] + list(args),
        env=clean_env(**(env_extra or {})), cwd=str(RUNTIME), capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=timeout)


class TestMarkerDone(unittest.TestCase):
    """marker_runner.done(): kucuk md (>0 byte) veya log'da ok kaydi -> bitti."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_marker_"))
        (self.tmp / "sources" / "raw").mkdir(parents=True)
        (self.tmp / "outputs" / "logs").mkdir(parents=True)
        (self.tmp / "cleaned").mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _done(self, slug, md_bytes=None, log_rows=None) -> bool:
        (self.tmp / "sources" / "raw" / f"{slug}.pdf").write_bytes(b"%PDF-1.4\n")
        if md_bytes is not None:
            d = self.tmp / "cleaned" / slug
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{slug}.md").write_bytes(md_bytes)
        if log_rows is not None:
            log = self.tmp / "outputs" / "logs" / "marker_run.csv"
            log.write_text("file,minutes,status\n" + "".join(x + "\n" for x in log_rows),
                           encoding="utf-8")
        code = (
            "import marker_runner as mr\n"
            f"p = mr.RAW / {slug!r}\n"
            "print(mr.done(p.with_suffix('.pdf')))\n"
        )
        r = run_py(code, {"KOVAN_SPACE": self.tmp})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip().splitlines()[-1] == "True"

    def test_kucuk_md_bitti_sayilir(self):
        # Eski esik 5000 byte idi; 12 byte'lik kisa not da bitmis sayilmali
        self.assertTrue(self._done("kisa-not", md_bytes=b"# Kisa not\n"))

    def test_md_yok_log_yok_bitmedi(self):
        self.assertFalse(self._done("yeni-dosya"))

    def test_log_ok_kaydi_bitmis_sayilir(self):
        self.assertTrue(self._done("loglu", log_rows=["loglu,0.2,native-ok (kare/sayfa 800)"]))

    def test_log_hata_kaydi_bitmis_saymaz(self):
        self.assertFalse(self._done("hatali", log_rows=["hatali,1.0,timeout"]))

    def test_bos_md_bitmis_saymaz(self):
        self.assertFalse(self._done("bos-md", md_bytes=b""))


class TestBatchState(unittest.TestCase):
    """batch_extract.state_save atomik; state_load bozuk JSON'da {} + .bad yedegi."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_batch_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_state_save_atomic_roundtrip(self):
        code = (
            "import json\n"
            "import batch_extract as be\n"
            "be.state_save({'a': 'ok', 'b': 'ok'})\n"
            "be.state_save({'a': 'ok', 'b': 'ok', 'c': 'ok'})\n"
            "print(json.dumps(be.state_load(), sort_keys=True))\n"
        )
        r = run_py(code, {"KOVAN_SPACE": self.tmp})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1]),
                         {"a": "ok", "b": "ok", "c": "ok"})
        logs = self.tmp / "outputs" / "logs"
        self.assertTrue((logs / "extract_state.json").is_file())
        self.assertEqual(list(logs.glob("extract_state.*.tmp")), [])

    def test_state_load_corrupt_json_returns_empty_with_backup(self):
        logs = self.tmp / "outputs" / "logs"
        logs.mkdir(parents=True)
        (logs / "extract_state.json").write_text("{bu bozuk json", encoding="utf-8")
        code = "import batch_extract as be\nprint(be.state_load())\n"
        r = run_py(code, {"KOVAN_SPACE": self.tmp})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "{}")
        self.assertTrue((logs / "extract_state.json.bad").is_file())
        self.assertIn("UYARI", r.stdout)

    def test_state_load_non_dict_returns_empty(self):
        logs = self.tmp / "outputs" / "logs"
        logs.mkdir(parents=True)
        (logs / "extract_state.json").write_text("[]", encoding="utf-8")
        code = "import batch_extract as be\nprint(be.state_load())\n"
        r = run_py(code, {"KOVAN_SPACE": self.tmp})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "{}")

    def test_state_load_missing_returns_empty(self):
        code = "import batch_extract as be\nprint(be.state_load())\n"
        r = run_py(code, {"KOVAN_SPACE": self.tmp})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "{}")


class TestKurKovan(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_kur_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_help_lists_flags(self):
        r = run_kur(["--help"])
        self.assertEqual(r.returncode, 0, r.stderr)
        for flag in ("--check", "--env", "--models", "--all"):
            self.assertIn(flag, r.stdout)

    def test_env_creates_from_example_once(self):
        shutil.copyfile(RUNTIME / ".env.example", self.tmp / ".env.example")
        env = {"KOVAN_HOME": self.tmp}
        r = run_kur(["--env"], env)
        self.assertEqual(r.returncode, 0, r.stderr)
        dst = self.tmp / ".env"
        self.assertTrue(dst.is_file())
        self.assertEqual(dst.read_text(encoding="utf-8"),
                         (self.tmp / ".env.example").read_text(encoding="utf-8"))
        dst.write_text("OZEL=1\n", encoding="utf-8")
        r2 = run_kur(["--env"], env)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertEqual(dst.read_text(encoding="utf-8"), "OZEL=1\n")

    def test_env_without_example_fails(self):
        r = run_kur(["--env"], {"KOVAN_HOME": self.tmp})
        self.assertEqual(r.returncode, 1)
        self.assertFalse((self.tmp / ".env").exists())

    def test_models_offline_missing_warns_without_download(self):
        env = {"KOVAN_HOME": self.tmp, "KOVAN_MODELS_DIR": self.tmp / "models",
               "HF_HUB_OFFLINE": "1"}
        r = run_kur(["--models"], env)
        self.assertEqual(r.returncode, 1)
        self.assertIn("UYARI", r.stdout)
        self.assertIn("bge-m3", r.stdout)
        self.assertFalse((self.tmp / "models").exists())

    def test_models_present_passes_without_network(self):
        hf = self.tmp / "models"
        for repo in ("models--BAAI--bge-m3", "models--BAAI--bge-reranker-v2-m3"):
            snap = hf / "hub" / repo / "snapshots" / "abc123"
            snap.mkdir(parents=True)
            (snap / "config.json").write_text("{}", encoding="utf-8")
        r = run_kur(["--models"], {"KOVAN_HOME": self.tmp, "KOVAN_MODELS_DIR": hf})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("PASS", r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)

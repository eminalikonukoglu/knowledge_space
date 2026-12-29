# -*- coding: utf-8 -*-
"""KOVAN - tasinabilirlik ve yol sozlesmesi testleri (torch GEREKTIRMEZ).

Kosu (runtime kokunden):
  python -m unittest discover -s tests -v

Kapsam:
  1) scripts/*.py icinde gomulu makine yolu (D:/kovan vb.) yok
  2) kovan_paths: KOVAN_SPACE / KOVAN_SPACES_DIR / KOVAN_HOME / model koku /
     snapshot glob / cihaz secimi (gecici klasorlerle, subprocess izolasyonu)
  3) tum scripts/*.py py_compile geciyor
  4) ask_kovan import edilebiliyor; ROOT env'e gore geliyor; agir model yuklemiyor
"""
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
PY = sys.executable

# P1 kapsaminda refactor edilen scriptler (+ yeni kovan_paths / kur_kovan)
REFACTORED = (
    "ask_kovan.py", "hybrid_ask.py", "lightrag_ingest.py", "lightrag_feed.py",
    "build_vector_index.py", "build_fact_cards.py", "batch_extract.py",
    "graf_norm.py", "verify_corpus.py", "korpus_zemin.py", "marker_runner.py",
    "pdf_bul_ve_indir.py", "retrieval_smoke.py", "shim_server.py",
    "motor_yaris.py", "kovan_llm.py", "sistem_durumu.py", "yeni_petek.py",
    "drm_temiz.py", "kalibrasyon2.py", "calibrate_concurrency.py",
    "discover_provider.py", "migrate_faz_b.py",
    "kovan_paths.py", "kur_kovan.py",
)
CLEAR_ENV = (
    "KOVAN_HOME", "KOVAN_SPACE", "KOVAN_SPACES_DIR", "KOVAN_SPACE_NAME",
    "KOVAN_MODELS_DIR", "KOVAN_MODEL_DIR", "KOVAN_DEVICE", "KOVAN_ENV_FILE",
    "KOVAN_AERO_ROOT", "KOVAN_LEGACY_HOME", "KOVAN_LEGACY_SPACES",
    "KOVAN_LEGACY_INGEST", "KOVAN_IVMEX_DB", "HF_HOME", "HF_HUB_CACHE",
    "HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE",
)


def clean_env(**extra):
    env = dict(os.environ)
    for k in CLEAR_ENV:
        env.pop(k, None)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(SCRIPTS) + os.pathsep + env.get("PYTHONPATH", "")
    env.update({k: str(v) for k, v in extra.items()})
    return env


def run_py(code, env_extra=None, timeout=180):
    return subprocess.run(
        [PY, "-c", code], env=clean_env(**(env_extra or {})), cwd=str(RUNTIME),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout)


def norm(p):
    return os.path.normcase(os.path.abspath(str(p)))


class TestNoHardcodedPaths(unittest.TestCase):
    # Zorunlu tarama: scripts/*.py icinde D:/kovan veya D:\kovan kalmayacak
    RX_D_KOVAN = re.compile(r"D:[\\/]kovan", re.IGNORECASE)
    RX_USER_PATH = re.compile(r"C:[\\/]Users[\\/]", re.IGNORECASE)

    def test_scripts_have_no_hardcoded_d_kovan(self):
        hits = []
        files = sorted(SCRIPTS.glob("*.py"))
        self.assertTrue(files, "scripts/ altinda .py yok")
        for f in files:
            src = f.read_text(encoding="utf-8", errors="replace")
            for m in self.RX_D_KOVAN.finditer(src):
                line = src.count("\n", 0, m.start()) + 1
                hits.append(f"{f.name}:{line} -> {m.group(0)!r}")
            for m in self.RX_USER_PATH.finditer(src):
                line = src.count("\n", 0, m.start()) + 1
                hits.append(f"{f.name}:{line} -> {m.group(0)!r}")
        self.assertEqual(hits, [], "Gomulu makine yolu kalmis:\n" + "\n".join(hits))

    def test_refactored_scripts_use_kovan_paths_and_no_fixed_cuda(self):
        for name in REFACTORED:
            f = SCRIPTS / name
            self.assertTrue(f.is_file(), f"eksik script: {name}")
            src = f.read_text(encoding="utf-8", errors="replace")
            with self.subTest(script=name):
                self.assertNotRegex(src, r"device\s*=\s*[\"']cuda[\"']",
                                    f"{name} cuda cihazini sabitliyor")
                if name != "kovan_paths.py":
                    self.assertIn("kovan_paths", src, f"{name} kovan_paths kullanmiyor")
                    self.assertNotRegex(src, r"spaces[\\/]aero-control",
                                        f"{name} gomulu petek yolu iceriyor")


class TestKovanPaths(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_paths_test_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _mk_space(self, base: Path, name: str, cfg=True) -> Path:
        d = base / name
        d.mkdir(parents=True, exist_ok=True)
        if cfg:
            (d / "config.yaml").write_text(f"slug: {name}\n", encoding="utf-8")
        return d

    def test_default_space_picks_first_with_config(self):
        spaces = self.tmp / "spaces"
        self._mk_space(spaces, "aaa-bos", cfg=False)
        self._mk_space(spaces, "beta")
        self._mk_space(spaces, "alpha")
        r = run_py("import kovan_paths as kp\nprint(kp.space_root())\nprint(kp.SPACES_DIR)\n",
                   {"KOVAN_SPACES_DIR": spaces})
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.strip().splitlines()
        self.assertEqual(norm(lines[0]), norm(spaces / "alpha"))
        self.assertEqual(norm(lines[1]), norm(spaces))

    def test_kovan_space_env_overrides_and_named_space(self):
        spaces = self.tmp / "spaces"
        self._mk_space(spaces, "alpha")
        custom = self._mk_space(self.tmp / "baska", "ozel")
        r = run_py(
            "import kovan_paths as kp\n"
            "print(kp.space_root())\n"
            "print(kp.space_root('alpha'))\n"
            "print(kp.space_root())\n",
            {"KOVAN_SPACES_DIR": spaces, "KOVAN_SPACE": custom})
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.strip().splitlines()
        self.assertEqual(norm(lines[0]), norm(custom))
        self.assertEqual(norm(lines[1]), norm(spaces / "alpha"))

    def test_space_name_env(self):
        spaces = self.tmp / "spaces"
        self._mk_space(spaces, "alpha")
        self._mk_space(spaces, "beta")
        r = run_py("import kovan_paths as kp\nprint(kp.space_root())\n",
                   {"KOVAN_SPACES_DIR": spaces, "KOVAN_SPACE_NAME": "beta"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(norm(r.stdout.strip()), norm(spaces / "beta"))

    def test_kovan_home_and_defaults(self):
        r = run_py(
            "import kovan_paths as kp\n"
            "print(kp.RUNTIME_ROOT)\nprint(kp.SPACES_DIR)\nprint(kp.hf_home())\n",
            {"KOVAN_HOME": self.tmp})
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.strip().splitlines()
        self.assertEqual(norm(lines[0]), norm(self.tmp))
        self.assertEqual(norm(lines[1]), norm(self.tmp / "spaces"))
        self.assertEqual(norm(lines[2]), norm(self.tmp / "models" / "hf"))

    def test_model_root_precedence(self):
        code = "import kovan_paths as kp\nprint(kp.hf_home())\n"
        r = run_py(code, {"HF_HOME": self.tmp / "hf1"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(norm(r.stdout.strip()), norm(self.tmp / "hf1"))
        r = run_py(code, {"HF_HOME": self.tmp / "hf1", "KOVAN_MODELS_DIR": self.tmp / "m2"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(norm(r.stdout.strip()), norm(self.tmp / "m2"))
        r = run_py(code)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(norm(r.stdout.strip()), norm(RUNTIME / "models" / "hf"))

    def _fake_hf_cache(self, hf: Path, repo: str, ref: bool = True):
        mdir = hf / "hub" / repo
        good = mdir / "snapshots" / "aaaa1111"
        partial = mdir / "snapshots" / "bbbb2222"
        good.mkdir(parents=True)
        partial.mkdir(parents=True)
        (good / "config.json").write_text("{}", encoding="utf-8")
        (good / "model.safetensors").write_bytes(b"0" * 64)
        (partial / "model.safetensors").write_bytes(b"0" * 8)
        if ref:
            (mdir / "refs").mkdir(parents=True, exist_ok=True)
            (mdir / "refs" / "main").write_text("aaaa1111\n", encoding="utf-8")
        return good

    def test_resolve_model_dir_glob_snapshots(self):
        hf = self.tmp / "hf"
        good_emb = self._fake_hf_cache(hf, "models--BAAI--bge-m3")
        good_rr = self._fake_hf_cache(hf, "models--BAAI--bge-reranker-v2-m3")
        code = (
            "import kovan_paths as kp\n"
            "print(kp.resolve_model_dir('BAAI/bge-m3'))\n"
            "print(kp.resolve_model_dir('models--BAAI--bge-m3'))\n"
            "print(kp.resolve_model_dir('bge-m3'))\n"
            "print(kp.resolve_model_dir('BAAI/bge-reranker-v2-m3'))\n"
            "print(kp.resolve_model_dir('models--BAAI--bge*'))\n"
            "print(kp.resolve_model_dir('yok-boyle-model', default=None))\n"
            "print(kp.embedding_model_dir())\n"
            "print(kp.reranker_model_dir())\n"
        )
        r = run_py(code, {"KOVAN_MODELS_DIR": hf})
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.strip().splitlines()
        self.assertEqual(len(lines), 8)
        for ln in lines[:3]:
            self.assertEqual(norm(ln), norm(good_emb))
        self.assertEqual(norm(lines[3]), norm(good_rr))
        self.assertEqual(norm(lines[4]), norm(good_emb))
        self.assertEqual(lines[5], "None")
        self.assertEqual(norm(lines[6]), norm(good_emb))
        self.assertEqual(norm(lines[7]), norm(good_rr))

    def test_resolve_model_dir_prefers_complete_snapshot_without_refs(self):
        hf = self.tmp / "hf"
        good = self._fake_hf_cache(hf, "models--BAAI--bge-m3", ref=False)
        r = run_py("import kovan_paths as kp\nprint(kp.resolve_model_dir('BAAI/bge-m3'))\n",
                   {"KOVAN_MODELS_DIR": hf})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(norm(r.stdout.strip()), norm(good))

    def test_resolve_model_dir_missing_raises_or_default(self):
        r = run_py(
            "import kovan_paths as kp\n"
            "try:\n"
            "    kp.resolve_model_dir('yok-boyle-model')\n"
            "    print('NO-RAISE')\n"
            "except FileNotFoundError:\n"
            "    print('RAISED')\n",
            {"KOVAN_MODELS_DIR": self.tmp / "bos"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "RAISED")

    def test_device_env_and_auto_detection(self):
        code = "import kovan_paths as kp\nprint(kp.device())\n"
        r = run_py(code, {"KOVAN_DEVICE": "cpu"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "cpu")
        r = run_py(code, {"KOVAN_DEVICE": "cuda"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "cuda")
        # Otomatik secim: torch'u taklit eden minik modullerle (gercek torch yuklenmez)
        fake_cuda = self.tmp / "fake_cuda"
        fake_cuda.mkdir()
        (fake_cuda / "torch.py").write_text(
            "class cuda:\n    @staticmethod\n    def is_available():\n        return True\n",
            encoding="utf-8")
        r = run_py(code, {"PYTHONPATH": str(fake_cuda) + os.pathsep + str(SCRIPTS)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "cuda")
        fake_cpu = self.tmp / "fake_cpu"
        fake_cpu.mkdir()
        (fake_cpu / "torch.py").write_text(
            "class cuda:\n    @staticmethod\n    def is_available():\n        return False\n",
            encoding="utf-8")
        r = run_py(code, {"PYTHONPATH": str(fake_cpu) + os.pathsep + str(SCRIPTS)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "cpu")
        fake_none = self.tmp / "fake_none"
        fake_none.mkdir()
        (fake_none / "torch.py").write_text(
            "raise ImportError('torch yok (test)')\n", encoding="utf-8")
        r = run_py(code, {"PYTHONPATH": str(fake_none) + os.pathsep + str(SCRIPTS)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "cpu")

    def test_ensure_dirs(self):
        a = (self.tmp / "a" / "b" / "c").as_posix()
        x = (self.tmp / "x").as_posix()
        y = (self.tmp / "y").as_posix()
        r = run_py(
            "import kovan_paths as kp\n"
            f"p = kp.ensure_dir({a!r})\n"
            f"ps = kp.ensure_dirs({x!r}, {y!r})\n"
            "print(p.is_dir(), len(ps), all(q.is_dir() for q in ps))\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "True 2 True")


class TestCompileAll(unittest.TestCase):
    def test_scripts_py_compile(self):
        files = sorted(SCRIPTS.glob("*.py"))
        self.assertTrue(files)
        with tempfile.TemporaryDirectory(prefix="kovan_pyc_") as td:
            for f in files:
                with self.subTest(script=f.name):
                    py_compile.compile(str(f), cfile=os.path.join(td, f.stem + ".pyc"),
                                       doraise=True)


class TestAskKovanImport(unittest.TestCase):
    def test_import_with_temp_space_env(self):
        with tempfile.TemporaryDirectory(prefix="kovan_ak_") as td:
            sp = Path(td) / "mini"
            sp.mkdir()
            (sp / "config.yaml").write_text("slug: mini\n", encoding="utf-8")
            code = (
                "import sys, json\n"
                "import ask_kovan as ak\n"
                "print(json.dumps({\n"
                "  'root': str(ak.ROOT), 'idxd': str(ak.IDXD), 'outd': str(ak.OUTD),\n"
                "  'cards': str(ak.CARDSD),\n"
                "  'torch': 'torch' in sys.modules,\n"
                "  'st': 'sentence_transformers' in sys.modules,\n"
                "}))\n"
            )
            r = run_py(code, {"KOVAN_SPACE": sp})
            self.assertEqual(r.returncode, 0, r.stderr)
            info = json.loads(r.stdout.strip().splitlines()[-1])
            self.assertEqual(norm(info["root"]), norm(sp))
            self.assertEqual(norm(info["idxd"]), norm(sp / "index" / "vector"))
            self.assertEqual(norm(info["outd"]), norm(sp / "outputs" / "testler"))
            self.assertEqual(norm(info["cards"]), norm(sp / "index" / "fact_cards"))
            self.assertFalse(info["torch"], "ask_kovan importu torch yuklememeli")
            self.assertFalse(info["st"], "ask_kovan importu sentence_transformers yuklememeli")

    def test_import_default_root_matches_kovan_paths(self):
        r = run_py(
            "import json, kovan_paths as kp, ask_kovan as ak\n"
            "print(json.dumps({'ak': str(ak.ROOT), 'kp': str(kp.space_root())}))\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        info = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(norm(info["ak"]), norm(info["kp"]))


class TestGocKapsamTum(unittest.TestCase):
    """goc_kapsam_tum.py (Dalga C veri gocu yardimcisi): --dry-run 3 petek x 4 adim; dosya yazmaz."""

    PETEKLER = ("aero-control", "gizli-latent-iletisim", "difuzyon-modelleri")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_goc_test_"))
        self.spaces = self.tmp / "spaces"
        for ad in self.PETEKLER:
            d = self.spaces / ad
            d.mkdir(parents=True)
            (d / "config.yaml").write_text(f"slug: {ad}\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run(self, *args, env_extra=None):
        env = clean_env(KOVAN_SPACES_DIR=self.spaces, **(env_extra or {}))
        return subprocess.run(
            [PY, "-X", "utf8", str(SCRIPTS / "goc_kapsam_tum.py"), *args],
            env=env, cwd=str(RUNTIME), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=120)

    def test_dry_run_uc_petek_dort_adim_yazmaz(self):
        once = sorted(str(p.relative_to(self.tmp)) for p in self.tmp.rglob("*"))
        r = self._run("--dry-run")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = r.stdout
        self.assertEqual(out.count("DRY-RUN ["), 12, out)
        for ad in self.PETEKLER:
            self.assertIn(f"[{ad}]", out)
        for parca in ("kovan_grind.py", "--once", "--stages convert,vector,graph,norm,cards,pack",
                      "--stage-timeout 10800", "space_pack.py", "korpus_paketi.py",
                      "tasinabilir_paket.py", "--kapsam tum", "--dogrula", "12 komut listelendi"):
            self.assertIn(parca, out)
        self.assertNotIn("HATA", out)
        sonra = sorted(str(p.relative_to(self.tmp)) for p in self.tmp.rglob("*"))
        self.assertEqual(once, sonra, "dry-run dosya/dizin olusturmamali")

    def test_petek_ve_atla_secenekleri(self):
        r = self._run("--dry-run", "--petek", "aero-control", "--atla", "tasinabilir,korpus")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = r.stdout
        self.assertEqual(out.count("DRY-RUN ["), 2, out)
        self.assertIn("kovan_grind.py", out)
        self.assertIn("space_pack.py", out)
        self.assertNotIn("korpus_paketi.py", out)
        self.assertNotIn("tasinabilir_paket.py", out)
        self.assertIn("atlanan: korpus, tasinabilir", out)
        self.assertNotIn("difuzyon-modelleri", out.split("DRY-RUN:")[1])

    def test_gercek_modda_olmayan_petekte_durur_ve_log_yazar(self):
        log = self.tmp / "goc.log"
        r = self._run("--petek", "yok-boyle-petek", "--log", str(log))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("HATA: petek klasörü yok", r.stdout)
        self.assertIn("DURDU:", r.stdout)
        self.assertTrue(log.is_file(), "log dosyasi yazilmali")
        metin = log.read_text(encoding="utf-8")
        self.assertIn("HATA: petek klasörü yok", metin)
        self.assertIn("DURDU:", metin)


if __name__ == "__main__":
    unittest.main(verbosity=2)

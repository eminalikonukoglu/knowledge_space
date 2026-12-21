# -*- coding: utf-8 -*-
"""KOVAN batch_extract (scripts/batch_extract.py) testleri - İŞ PAKETİ A2 dayanıklılık.

Torch/model/ağ GEREKTİRMEZ: LLM `ask()` fonksiyonu sahte (FakeLLM) nesneyle değiştirilir;
tüm koşular geçici mini-space'lerde yapılır (KOVAN_TEST_TMP veya sistem geçici dizini).

Kapsam:
  - tüm batch'ler başarılı -> rc 0, state tüm chunk'lar "ok", extract_metrics.csv yazılır
  - bir batch boş metin (hata:None) -> sayaç, rc 2, o chunk'lar state'te YOK (resume ile tekrar denenir)
  - ask istisnası -> tek retry, başarısız sayılır, koşu çökmez, rc 2
  - JSON parse / şema hatası -> başarısız, rc 2
  - eksik chunk (kısmi yanıt) -> yalnız gelen chunk state'e yazılır, batch başarısız sayılır
  - extract_metrics.csv: 5 sütun (bnum, chunk, sure, durum, hata), satır eklemeli (append)
  - gerçek alt süreç: CLI çıkış kodu başarısızda 2, başarıda 0

Koşu (runtime kökünden):
  python -m unittest tests.test_batch_extract -v
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
BATCH = RUNTIME / "scripts" / "batch_extract.py"
PY = sys.executable
BOOKS = ("alfa", "beta", "gama", "delta")


def load_batch_extract():
    """scripts/batch_extract.py'yi taze modül olarak yükler (testler arası global sızıntı yok)."""
    spec = importlib.util.spec_from_file_location("batch_extract_under_test", str(BATCH))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def marker(book):
    return f"MARKER_{book.upper()}"


def chunk_text(book):
    return f"# {book}\n\n{marker(book)} metni kisa bir parca.\n"


def chunk_hash(book):
    return hashlib.sha1(chunk_text(book).encode()).hexdigest()[:12]


def make_space(root, books=BOOKS):
    root.mkdir(parents=True, exist_ok=True)
    (root / "ontology.yaml").write_text(
        "entities:\n"
        "  - name: KAVRAM\n"
        "  - name: KAVRAM2\n"
        "relations:\n"
        "  - from: KAVRAM\n"
        "    name: ILISKI\n"
        "    to: KAVRAM2\n",
        encoding="utf-8")
    for b in books:
        d = root / "cleaned" / b
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{b}.md").write_text(chunk_text(b), encoding="utf-8")
    return root


def parse_indexes(prompt):
    return sorted({int(m.group(1)) for m in re.finditer(r"--- PARÇA (\d+) \(", prompt)})


def ok_response(prompt, prefix="Kavram"):
    """Prompt'taki her PARÇA için bir varlık + bir ilişki döndüren geçerli JSON yanıtı."""
    items = []
    for i in parse_indexes(prompt):
        items.append({
            "index": i,
            "entities": [{"name": f"{prefix}-{i}", "type": "KAVRAM", "desc": "kisa"}],
            "relations": [{"from": f"{prefix}-{i}", "to": "Hedef", "type": "ILISKI",
                           "evidence": "kanit"}],
        })
    return {"text": json.dumps({"chunks": items}, ensure_ascii=False)}


class FakeLLM:
    """ask(prompt) -> handler(cagri_no, prompt). Cagri sayisi/thread guvenli kayit tutar."""

    def __init__(self, handler):
        self.handler = handler
        self.calls = []
        self._lock = threading.Lock()

    def ask(self, prompt):
        with self._lock:
            n = len(self.calls)
            self.calls.append(prompt)
        return self.handler(n, prompt)


def books_in(prompt):
    return [b for b in BOOKS if marker(b) in prompt]


class BatchExtractTestBase(unittest.TestCase):
    def setUp(self):
        env_tmp = os.environ.get("KOVAN_TEST_TMP", "")
        base = Path(env_tmp) if env_tmp and Path(env_tmp).is_dir() else Path(tempfile.gettempdir())
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_batch_te_", dir=str(base)))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.space = make_space(self.tmp / "space")

    def load(self):
        be = load_batch_extract()
        be.RETRY_DELAY_S = 0.0  # testlerde retry beklemesi yok
        return be

    def run_main(self, be, llm, *extra, space=None):
        buf = io.StringIO()
        argv = ["--petek", str(space or self.space), "--workers", "1"] + [str(x) for x in extra]
        with contextlib.redirect_stdout(buf):
            rc = be.main(argv, llm=llm)
        return rc, buf.getvalue()

    def state(self, space=None):
        p = (space or self.space) / "outputs" / "logs" / "extract_state.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}

    def metrics_path(self, space=None):
        return (space or self.space) / "outputs" / "logs" / "extract_metrics.csv"

    def metrics_lines(self, space=None):
        p = self.metrics_path(space)
        if not p.is_file():
            return []
        return [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]

    def jsonl(self, name, space=None):
        p = (space or self.space) / "outputs" / "logs" / name
        if not p.is_file():
            return []
        return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


class AllOkTests(BatchExtractTestBase):
    def test_all_batches_ok_rc0_state_metrics_graph(self):
        be = self.load()
        llm = FakeLLM(lambda n, p: ok_response(p))
        rc, out = self.run_main(be, llm, "--batch-size", "2")
        self.assertEqual(rc, 0, out)
        self.assertIn("chunk=4 todo=4 batch=2 workers=1", out)
        self.assertIn("batch: 2 | ok: 2 | basarisiz: 0 | chunk: 4/4 islendi, 0 basarisiz", out)
        self.assertIn("BITTI. state: 4", out)

        st = self.state()
        self.assertEqual(len(st), 4)
        self.assertEqual(set(st), {chunk_hash(b) for b in BOOKS})
        self.assertTrue(all(v == "ok" for v in st.values()))

        # extract_metrics.csv: her batch icin 1 satir, 5 sutun, ok satirlarinda hata bos
        lines = self.metrics_lines()
        self.assertEqual(len(lines), 2)
        rows = [ln.split(",") for ln in lines]
        self.assertEqual({r[0] for r in rows}, {"0", "1"})
        for r in rows:
            self.assertEqual(len(r), 5, r)
            self.assertEqual(r[1], "2")           # chunk sayisi
            self.assertEqual(r[3], "ok")
            self.assertEqual(r[4], "")            # hata bos
            float(r[2])                           # sure sayisal

        ents = self.jsonl("graph_entities.jsonl")
        edges = self.jsonl("graph_edges.jsonl")
        self.assertEqual(len(ents), 4)
        self.assertEqual(len(edges), 4)
        self.assertEqual({e["file"] for e in ents}, set(BOOKS))
        self.assertEqual({e["h"] for e in ents}, {chunk_hash(b) for b in BOOKS})
        self.assertTrue(all(e["type"] == "KAVRAM" for e in ents))

    def test_second_run_resume_skips_processed_chunks(self):
        be = self.load()
        rc, out = self.run_main(be, FakeLLM(lambda n, p: ok_response(p)), "--batch-size", "2")
        self.assertEqual(rc, 0, out)
        llm2 = FakeLLM(lambda n, p: ok_response(p))
        rc, out = self.run_main(be, llm2, "--batch-size", "2")
        self.assertEqual(rc, 0, out)
        self.assertIn("chunk=4 todo=0 batch=0 workers=1", out)
        self.assertIn("batch: 0 | ok: 0 | basarisiz: 0 | chunk: 0/0 islendi, 0 basarisiz", out)
        self.assertEqual(len(llm2.calls), 0)      # islenmis chunk icin LLM cagrilmadi
        self.assertEqual(len(self.metrics_lines()), 2)  # yeni satir yok
        self.assertEqual(len(self.jsonl("graph_entities.jsonl")), 4)

    def test_limit_and_book_args_still_work(self):
        be = self.load()
        llm = FakeLLM(lambda n, p: ok_response(p))
        rc, out = self.run_main(be, llm, "--batch-size", "5", "--book", "beta")
        self.assertEqual(rc, 0, out)
        self.assertIn("chunk=1 todo=1 batch=1", out)
        self.assertEqual(set(self.state()), {chunk_hash("beta")})
        space2 = make_space(self.tmp / "space_limit")
        rc, out = self.run_main(be, FakeLLM(lambda n, p: ok_response(p)), "--batch-size", "5",
                                "--limit", "2", space=space2)
        self.assertEqual(rc, 0, out)
        self.assertIn("chunk=2 todo=2 batch=1", out)
        self.assertEqual(set(self.state(space2)), {chunk_hash("alfa"), chunk_hash("beta")})


class FailureTests(BatchExtractTestBase):
    def test_empty_text_batch_rc2_state_resume(self):
        be = self.load()

        def handler(n, prompt):
            if "MARKER_BETA" in prompt:
                return {"text": "", "error": None}     # P4-C'deki hata:None durumu
            return ok_response(prompt)

        rc, out = self.run_main(be, FakeLLM(handler), "--batch-size", "2")
        self.assertEqual(rc, 2, out)
        self.assertIn("batch: 2 | ok: 1 | basarisiz: 1 | chunk: 2/4 islendi, 2 basarisiz", out)
        self.assertIn("basarisiz nedenler: hata:None=1", out)

        # basarisiz batch'in chunk'lari state'e YAZILMADI -> resume ile tekrar denenir
        st = self.state()
        self.assertEqual(set(st), {chunk_hash("gama"), chunk_hash("delta")})
        self.assertNotIn(chunk_hash("alfa"), st)
        self.assertNotIn(chunk_hash("beta"), st)
        # o chunk'lar icin varlik/iliski de yazilmadi
        self.assertEqual({e["file"] for e in self.jsonl("graph_entities.jsonl")}, {"gama", "delta"})
        self.assertEqual({e["file"] for e in self.jsonl("graph_edges.jsonl")}, {"gama", "delta"})

        lines = self.metrics_lines()
        self.assertEqual(len(lines), 2)
        rows = {r[0]: r for r in (ln.split(",") for ln in lines)}
        self.assertEqual(rows["0"][1:], ["2", rows["0"][2], "err", "hata:None"])
        self.assertEqual(rows["1"][3:], ["ok", ""])

        # 2. kosu (resume): yalniz kalan 2 chunk islenir, rc 0, metrics'e EKLENIR
        llm2 = FakeLLM(lambda n, p: ok_response(p))
        rc, out = self.run_main(be, llm2, "--batch-size", "2")
        self.assertEqual(rc, 0, out)
        self.assertIn("chunk=4 todo=2 batch=1 workers=1", out)
        self.assertIn("batch: 1 | ok: 1 | basarisiz: 0 | chunk: 2/2 islendi, 0 basarisiz", out)
        self.assertEqual(len(llm2.calls), 1)
        self.assertEqual(len(self.state()), 4)
        lines2 = self.metrics_lines()
        self.assertEqual(len(lines2), 3)              # eski 2 satir korundu + 1 yeni
        self.assertEqual(lines2[:2], lines)
        self.assertEqual(lines2[2].split(",")[3:], ["ok", ""])
        self.assertEqual(len(self.jsonl("graph_entities.jsonl")), 4)

    def test_ask_exception_counts_failed_with_retry_and_no_crash(self):
        be = self.load()
        calls = {"beta": 0}

        def handler(n, prompt):
            if "MARKER_BETA" in prompt:
                calls["beta"] += 1
                raise TimeoutError("gecici ag hatasi")
            return ok_response(prompt)

        llm = FakeLLM(handler)
        rc, out = self.run_main(be, llm, "--batch-size", "2")
        self.assertEqual(rc, 2, out)                  # kosu cokmedi, rc=2
        self.assertIn("batch: 2 | ok: 1 | basarisiz: 1 | chunk: 2/4 islendi, 2 basarisiz", out)
        self.assertIn("ask-istisna:TimeoutError=1", out)
        self.assertEqual(calls["beta"], 2)            # tek retry yapildi
        self.assertEqual(len(llm.calls), 3)           # 2 (basarisiz batch) + 1 (ok batch)
        self.assertEqual(set(self.state()), {chunk_hash("gama"), chunk_hash("delta")})
        rows = {r[0]: r for r in (ln.split(",") for ln in self.metrics_lines())}
        self.assertEqual(rows["0"][3:], ["err", "ask-istisna:TimeoutError"])
        self.assertEqual(rows["1"][3:], ["ok", ""])

    def test_retry_then_success_is_ok(self):
        be = self.load()

        def handler(n, prompt):
            if "MARKER_BETA" in prompt and n == 0:
                raise ConnectionError("gecici")
            return ok_response(prompt)

        llm = FakeLLM(handler)
        rc, out = self.run_main(be, llm, "--batch-size", "2")
        self.assertEqual(rc, 0, out)
        self.assertIn("batch: 2 | ok: 2 | basarisiz: 0 | chunk: 4/4 islendi, 0 basarisiz", out)
        self.assertEqual(len(llm.calls), 3)           # ilk deneme + retry + diger batch
        self.assertEqual(len(self.state()), 4)
        self.assertTrue(all(ln.split(",")[3] == "ok" for ln in self.metrics_lines()))

    def test_json_parse_and_schema_errors_fail(self):
        be = self.load()

        def handler(n, prompt):
            if "MARKER_BETA" in prompt:
                return {"text": "bu bir json degil {{{"}            # JSONDecodeError
            if "MARKER_DELTA" in prompt:
                return {"text": "{\"foo\": 1}"}                    # gecerli JSON ama chunks yok
            return ok_response(prompt)

        rc, out = self.run_main(be, FakeLLM(handler), "--batch-size", "2")
        self.assertEqual(rc, 2, out)
        self.assertIn("batch: 2 | ok: 0 | basarisiz: 2 | chunk: 0/4 islendi, 4 basarisiz", out)
        self.assertIn("json:JSONDecodeError=1", out)
        self.assertIn("json:sema (chunks listesi yok)=1", out)
        self.assertEqual(self.state(), {})
        rows = {r[0]: r for r in (ln.split(",") for ln in self.metrics_lines())}
        self.assertEqual(rows["0"][3:], ["err", "json:JSONDecodeError"])
        self.assertEqual(rows["1"][3], "err")
        self.assertIn("json:sema", rows["1"][4])
        self.assertFalse((self.space / "outputs" / "logs" / "graph_entities.jsonl").exists())

    def test_partial_chunks_only_seen_marked_ok(self):
        be = self.load()
        space = make_space(self.tmp / "space2", books=("alfa", "beta"))

        def handler(n, prompt):
            items = [{"index": 0,
                      "entities": [{"name": "Yalniz-0", "type": "KAVRAM", "desc": "kisa"}],
                      "relations": []}]
            return {"text": json.dumps({"chunks": items})}   # index 1 eksik

        rc, out = self.run_main(be, FakeLLM(handler), "--batch-size", "2", space=space)
        self.assertEqual(rc, 2, out)
        self.assertIn("batch: 1 | ok: 0 | basarisiz: 1 | chunk: 1/2 islendi, 1 basarisiz", out)
        st = self.state(space)
        self.assertEqual(st, {chunk_hash("alfa"): "ok"})     # yalniz gelen chunk islendi
        self.assertNotIn(chunk_hash("beta"), st)
        rows = [ln.split(",") for ln in self.metrics_lines(space)]
        self.assertEqual(rows[0][3:], ["err", "eksik-chunk:1/2"])
        self.assertEqual(len(self.jsonl("graph_entities.jsonl", space)), 1)

    def test_non_dict_response_counts_failed(self):
        be = self.load()
        space = make_space(self.tmp / "space3", books=("alfa", "beta"))

        def handler(n, prompt):
            if "MARKER_BETA" in prompt:
                return {"text": "gecerli", "error": ""}   # text gecerli JSON degil -> json hatasi
            return "bu bir dict degil"                    # hata:yanit-tipi:str

        rc, out = self.run_main(be, FakeLLM(handler), "--batch-size", "1", space=space)
        self.assertEqual(rc, 2, out)
        rows = {r[0]: r for r in (ln.split(",") for ln in self.metrics_lines(space))}
        self.assertEqual(rows["0"][3], "err")
        self.assertEqual(rows["0"][4], "hata:yanit-tipi:str")
        self.assertEqual(rows["1"][3], "err")
        self.assertEqual(rows["1"][4], "json:JSONDecodeError")
        self.assertEqual(self.state(space), {})


RUNNER_TMPL = r'''
import json, re, sys
sys.path.insert(0, r"{scripts}")
import batch_extract as be

class Fake:
    def ask(self, prompt):
        if sys.argv[1] == "bos":
            return {{"text": "", "error": None}}
        idxs = sorted({{int(m.group(1)) for m in re.finditer(r"--- PARÇA (\d+) \(", prompt)}})
        return {{"text": json.dumps({{"chunks": [
            {{"index": i, "entities": [{{"name": "K-%d" % i, "type": "KAVRAM", "desc": "k"}}],
              "relations": []}} for i in idxs]}})}}

sys.exit(be.main(["--batch-size", "2", "--workers", "1"], llm=Fake()))
'''


class CliExitCodeTests(BatchExtractTestBase):
    """Gercek alt surec: main() donusu sys.exit ile surec cikis koduna yansir (0 / 2)."""

    def _run(self, mode):
        runner = self.tmp / "runner.py"
        runner.write_text(RUNNER_TMPL.format(scripts=str(RUNTIME / "scripts")), encoding="utf-8")
        env = dict(os.environ)
        env["KOVAN_SPACE"] = str(self.space)
        env["PYTHONIOENCODING"] = "utf-8"
        return subprocess.run([PY, str(runner), mode], env=env, cwd=str(RUNTIME),
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=120)

    def test_cli_rc2_when_any_batch_fails(self):
        r = self._run("bos")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("basarisiz: 2", r.stdout)
        self.assertEqual(self.state(), {})           # hicbir chunk islenmis sayilmadi
        self.assertEqual(len(self.metrics_lines()), 2)

    def test_cli_rc0_when_all_ok_and_state_resume(self):
        r = self._run("ok")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("batch: 2 | ok: 2 | basarisiz: 0", r.stdout)
        self.assertEqual(len(self.state()), 4)
        # ayni runner tekrar: resume -> todo=0, rc 0
        r2 = self._run("ok")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("todo=0 batch=0", r2.stdout)
        self.assertEqual(len(self.jsonl("graph_entities.jsonl")), 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)

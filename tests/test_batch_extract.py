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
from unittest import mock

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

    def test_dusen_parca_tek_basina_sorulur_azsa_tur_gecer(self):
        be = self.load()

        def handler(coz):
            def f(n, prompt):
                tek = not any(f"MARKER_{x}" in prompt for x in ("ALFA", "GAMA", "DELTA"))
                return ok_response(prompt) if "MARKER_BETA" not in prompt or (coz and tek) else {"text": "", "error": None}
            return FakeLLM(f)

        with mock.patch.object(be, "TEKRAR_PAYI", 0.5):
            llm = handler(True)
            rc, out = self.run_main(be, llm, "--batch-size", "2")
            self.assertEqual((rc, len(self.state())), (0, 4), out)
            self.assertIn("2 parca tek tek yeniden deneniyor", out)
            self.assertIn("chunk: 4/4 islendi, 0 basarisiz", out)
            for pay, beklenen in ((0.25, 0), (0.2, 2)):         # dort parcadan biri hic islenemiyor
                alan = make_space(self.tmp / f"pay_{beklenen}")
                with mock.patch.object(be, "HATA_PAYI", pay):
                    rc, out = self.run_main(be, handler(False), "--batch-size", "2", space=alan)
                self.assertEqual((rc, len(self.state(alan))), (beklenen, 3), out)
                self.assertNotIn(chunk_hash("beta"), self.state(alan))
                self.assertEqual("1 parca islenemedi; sonraki kosuda yeniden denenecek" in out, beklenen == 0, out)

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

    def test_bozuk_json_bos_yanit_ve_kesik_stop_reason_tek_retry(self):
        """G3.6: JSONDecodeError / bos yanit / stop_reason=length yanitlari tek kez yeniden denenir."""
        be = self.load()
        sayac = {"beta": 0, "delta": 0}

        def handler(n, prompt):
            if "MARKER_BETA" in prompt:
                sayac["beta"] += 1
                if sayac["beta"] == 1:
                    return {"text": "bu bir json degil {{{"}     # 1. deneme: JSONDecodeError
                if sayac["beta"] == 2:
                    return {"text": "", "error": None}          # 2. deneme: bos yanit
                return ok_response(prompt)                      # 3. deneme yok (tek retry)
            if "MARKER_DELTA" in prompt:
                sayac["delta"] += 1
                if sayac["delta"] == 1:
                    return {"text": ok_response(prompt)["text"], "stop_reason": "length"}  # kesik
                return ok_response(prompt)
            return ok_response(prompt)

        llm = FakeLLM(handler)
        rc, out = self.run_main(be, llm, "--batch-size", "2")
        # BETA: bozuk json -> retry bos yanit -> basarisiz (tek retry); DELTA: kesik -> retry ok
        self.assertEqual(rc, 2, out)
        self.assertIn("ok: 1 | basarisiz: 1", out)
        self.assertIn("hata:None=1", out)
        self.assertEqual(sayac["beta"], 2)              # 2 deneme (ilk + tek retry)
        self.assertEqual(sayac["delta"], 2)             # stop_reason=length -> retry, 2. ok
        self.assertEqual(set(self.state()), {chunk_hash("gama"), chunk_hash("delta")})
        # kesik yanit ama JSON gecerliyse bile stop_reason=max_tokens once hata sayilir, retry kurtarir
        be2 = self.load()
        space2 = make_space(self.tmp / "space_retry2", books=BOOKS)

        def handler2(n, prompt):
            if "MARKER_BETA" in prompt and n == 0:
                return {"text": ok_response(prompt)["text"], "stop_reason": "max_tokens"}
            return ok_response(prompt)

        llm2 = FakeLLM(handler2)
        rc2, out2 = self.run_main(be2, llm2, "--batch-size", "2", space=space2)
        self.assertEqual(rc2, 0, out2)
        self.assertEqual(len(llm2.calls), 3)
        self.assertEqual(len(self.state(space2)), 4)

    def test_kesik_stop_reason_ikinci_denemede_de_kesikse_hata(self):
        be = self.load()

        def handler(n, prompt):
            if "MARKER_BETA" in prompt:
                return {"text": ok_response(prompt)["text"], "stop_reason": "length"}
            return ok_response(prompt)

        llm = FakeLLM(handler)
        rc, out = self.run_main(be, llm, "--batch-size", "2")
        self.assertEqual(rc, 2, out)
        self.assertIn("stop:length=1", out)
        self.assertEqual(set(self.state()), {chunk_hash("gama"), chunk_hash("delta")})
        rows = {r[0]: r for r in (ln.split(",") for ln in self.metrics_lines())}
        self.assertEqual(rows["0"][3:], ["err", "stop:length"])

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


class StateBudaTests(BatchExtractTestBase):
    """state_buda (saf) + main() başında otomatik state budama."""

    def test_state_buda_saf_girdi_degistirmez(self):
        be = self.load()
        st = {"a": "ok", "b": "ok", "c": "ok"}
        yeni, budanan = be.state_buda(st, {"a", "c", "yeni"})
        self.assertEqual(yeni, {"a": "ok", "c": "ok"})
        self.assertEqual(budanan, 1)
        self.assertEqual(st, {"a": "ok", "b": "ok", "c": "ok"})   # girdi degismez
        self.assertEqual(be.state_buda({}, {"a"}), ({}, 0))
        self.assertEqual(be.state_buda({"x": "ok"}, set()), ({}, 1))
        self.assertEqual(be.state_buda(None, {"a"}), ({}, 0))
        # gecerli_hashler list/tuple da olabilir
        self.assertEqual(be.state_buda({"a": "ok", "b": "ok"}, ["a"]), ({"a": "ok"}, 1))

    def test_main_bayat_state_anahtarlarini_budar(self):
        be = self.load()
        rc, out = self.run_main(be, FakeLLM(lambda n, p: ok_response(p)), "--batch-size", "2")
        self.assertEqual(rc, 0, out)
        self.assertIn("budanan=0", out)
        self.assertEqual(set(self.state()), {chunk_hash(b) for b in BOOKS})

        # delta kitabi kaldirildi -> sonraki kosuda state'teki delta hash'i bayat -> budanir
        shutil.rmtree(self.space / "cleaned" / "delta")
        llm2 = FakeLLM(lambda n, p: ok_response(p))
        rc, out = self.run_main(be, llm2, "--batch-size", "2")
        self.assertEqual(rc, 0, out)
        self.assertIn("budanan=1", out)
        self.assertIn("chunk=3 todo=0 batch=0", out)
        self.assertEqual(len(llm2.calls), 0)
        beklenen = {chunk_hash(b) for b in ("alfa", "beta", "gama")}
        self.assertEqual(set(self.state()), beklenen)
        st_disk = json.loads((self.space / "outputs" / "logs" / "extract_state.json")
                             .read_text(encoding="utf-8"))
        self.assertEqual(set(st_disk), beklenen)

        # delta ayni icerikle geri gelirse state'te olmadigi icin yeniden cikarilir
        d = self.space / "cleaned" / "delta"
        d.mkdir(parents=True)
        (d / "delta.md").write_text(chunk_text("delta"), encoding="utf-8")
        llm3 = FakeLLM(lambda n, p: ok_response(p))
        rc, out = self.run_main(be, llm3, "--batch-size", "2")
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(llm3.calls), 1)
        self.assertEqual(set(self.state()), {chunk_hash(b) for b in BOOKS})

    def test_budama_book_filtresinden_etkilenmez(self):
        be = self.load()
        rc, out = self.run_main(be, FakeLLM(lambda n, p: ok_response(p)), "--batch-size", "5")
        self.assertEqual(rc, 0, out)
        llm2 = FakeLLM(lambda n, p: ok_response(p))
        rc, out = self.run_main(be, llm2, "--batch-size", "5", "--book", "beta")
        self.assertEqual(rc, 0, out)
        self.assertIn("budanan=0", out)
        self.assertEqual(len(llm2.calls), 0)
        self.assertEqual(set(self.state()), {chunk_hash(b) for b in BOOKS})


class KitapTemizleTests(BatchExtractTestBase):
    """--kitap <slug> --temizle: graf satirlari (yedekli, atomik) + state hash temizligi."""

    def _loglar(self):
        return self.space / "outputs" / "logs"

    def _graf_yaz(self, entities, edges, bozuk_satir=None):
        logs = self._loglar()
        logs.mkdir(parents=True, exist_ok=True)
        e_metin = "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in entities)
        e_metin += bozuk_satir or ""
        (logs / "graph_entities.jsonl").write_text(e_metin, encoding="utf-8")
        (logs / "graph_edges.jsonl").write_text(
            "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in edges), encoding="utf-8")

    def _state_yaz(self, anahtarlar):
        logs = self._loglar()
        logs.mkdir(parents=True, exist_ok=True)
        (logs / "extract_state.json").write_text(
            json.dumps({h: "ok" for h in anahtarlar}, ensure_ascii=False), encoding="utf-8")

    def test_kitap_temizle_baska_kitap_kalir_yedek_olusur_state_guncellenir(self):
        be = self.load()
        ents = [
            {"h": "h1", "file": "alfa", "name": "A1", "type": "KAVRAM"},
            {"h": "h2", "file": "beta", "name": "B1", "type": "KAVRAM"},
            {"h": "h3", "file": "gama", "name": "G1", "type": "KAVRAM"},
            {"h": "h4", "file": "beta", "name": "B2", "type": "KAVRAM"},
        ]
        edges = [
            {"h": "h1", "file": "alfa", "from": "A1", "to": "A2", "type": "ILISKI"},
            {"h": "h2", "file": "beta", "from": "B1", "to": "B2", "type": "ILISKI"},
            {"h": "h4", "file": "beta", "from": "B2", "to": "B3", "type": "ILISKI"},
        ]
        self._graf_yaz(ents, edges, bozuk_satir="{bozuk json satiri\n")
        e_once = (self._loglar() / "graph_entities.jsonl").read_text(encoding="utf-8")
        s_once = (self._loglar() / "graph_edges.jsonl").read_text(encoding="utf-8")
        anahtarlar = [chunk_hash(b) for b in BOOKS] + ["bayat0000000"]
        self._state_yaz(anahtarlar)

        rc, out = self.run_main(be, None, "--kitap", "beta", "--temizle")
        self.assertEqual(rc, 0, out)
        self.assertIn("kitap=beta silinen_varlik=2 silinen_iliski=2 state_silinen=1", out)

        # kalan satirlar birebir korunur; beta satirlari yok; bozuk satira dokunulmaz
        e_sonra = (self._loglar() / "graph_entities.jsonl").read_text(encoding="utf-8")
        s_sonra = (self._loglar() / "graph_edges.jsonl").read_text(encoding="utf-8")
        self.assertEqual(e_sonra, "".join(
            json.dumps(x, ensure_ascii=False) + "\n" for x in (ents[0], ents[2])) + "{bozuk json satiri\n")
        self.assertEqual(s_sonra, json.dumps(edges[0], ensure_ascii=False) + "\n")
        self.assertEqual({json.loads(s)["file"] for s in e_sonra.splitlines()
                          if s.startswith("{") and "bozuk" not in s}, {"alfa", "gama"})
        # atomik yazim: tmp kalmadi
        self.assertEqual(list(self._loglar().glob("graph_*.tmp")), [])

        # yedek: orijinal dosyalar kopyalanmis
        yedekler = list(self._loglar().glob("_graf_bak_*"))
        self.assertEqual(len(yedekler), 1)
        self.assertEqual((yedekler[0] / "graph_entities.jsonl").read_text(encoding="utf-8"), e_once)
        self.assertEqual((yedekler[0] / "graph_edges.jsonl").read_text(encoding="utf-8"), s_once)

        # state: beta hash'i silinir; digerleri ve bayat anahtar (bu komutun isi degil) kalir
        st = self.state()
        self.assertNotIn(chunk_hash("beta"), st)
        for b in ("alfa", "gama", "delta"):
            self.assertIn(chunk_hash(b), st)
        self.assertIn("bayat0000000", st)
        self.assertEqual(len(st), 4)

    def test_temizle_graf_yoksa_hata_yok_sifir(self):
        be = self.load()
        self._state_yaz([chunk_hash("beta"), chunk_hash("alfa")])
        rc, out = self.run_main(be, None, "--kitap", "beta", "--temizle")
        self.assertEqual(rc, 0, out)
        self.assertIn("kitap=beta silinen_varlik=0 silinen_iliski=0 state_silinen=1", out)
        self.assertFalse((self._loglar() / "graph_entities.jsonl").exists())
        self.assertFalse((self._loglar() / "graph_edges.jsonl").exists())
        self.assertEqual(list(self._loglar().glob("_graf_bak_*")), [])
        self.assertEqual(set(self.state()), {chunk_hash("alfa")})

    def test_temizle_kitapsiz_hata_rc_nonzero(self):
        env = dict(os.environ)
        env.update({"PYTHONIOENCODING": "utf-8", "KOVAN_SPACE": str(self.space),
                    "KOVAN_RAM_LIMIT_BEKCI": "0",
                    "KOVAN_ENV_FILE": str(self.tmp / "yok.env")})
        r = subprocess.run([PY, str(BATCH), "--petek", str(self.space), "--temizle"],
                           env=env, cwd=str(RUNTIME), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--kitap", r.stderr)

    def test_gecersiz_slug_reddedilir(self):
        be = self.load()
        rc, out = self.run_main(be, None, "--kitap", "../x", "--temizle")
        self.assertEqual(rc, 1)
        self.assertFalse((self.tmp / "x").exists())


class GrafKindFiltresiTests(BatchExtractTestBase):
    """LLM grafı türleri: 8. tur varsayılanı binary hariç tüm içerik türleri + KOVAN_GRAF_KINDS env."""

    EKSTRA = (("zeta", "docx"), ("eta", "repo"), ("theta", "text"), ("iota", "image"),
              ("kappa", "binary"))

    def setUp(self):
        super().setUp()
        # beta: py, gama: xlsx; delta: bozuk _meta.json -> book; epsilon: _meta.json kind'sız ({}) -> book;
        # alfa: _meta.json yok -> book; zeta docx, eta repo, theta text, iota image, kappa binary
        (self.space / "cleaned" / "beta" / "_meta.json").write_text(
            '{"kind": "py"}', encoding="utf-8")
        (self.space / "cleaned" / "gama" / "_meta.json").write_text(
            '{"kind": "xlsx"}', encoding="utf-8")
        (self.space / "cleaned" / "delta" / "_meta.json").write_text(
            "{bu bozuk json", encoding="utf-8")
        d = self.space / "cleaned" / "epsilon"
        d.mkdir(parents=True, exist_ok=True)
        (d / "epsilon.md").write_text(chunk_text("epsilon"), encoding="utf-8")
        (d / "_meta.json").write_text("{}", encoding="utf-8")
        for ad, kind in self.EKSTRA:
            dd = self.space / "cleaned" / ad
            dd.mkdir(parents=True, exist_ok=True)
            (dd / f"{ad}.md").write_text(chunk_text(ad), encoding="utf-8")
            (dd / "_meta.json").write_text(json.dumps({"kind": kind}), encoding="utf-8")
        self.book_hashes = {chunk_hash(b) for b in ("alfa", "delta", "epsilon")}
        self.binary_hashes = {chunk_hash("kappa")}
        self.varsayilan_hashes = {chunk_hash(b) for b in
                                  ("alfa", "beta", "gama", "delta", "epsilon",
                                   "zeta", "eta", "theta", "iota")}  # kappa (binary) hariç

    def test_varsayilan_binary_haric_tum_kindlar(self):
        be = self.load()
        self.assertEqual(set(be.GRAF_KINDS), {
            "book", "docx", "xlsx", "pptx", "csv", "html", "epub", "ipynb", "text", "image", "py", "repo"})
        self.assertNotIn("binary", be.GRAF_KINDS)
        be.PETEK_ROOT = self.space
        chunks = be.load_chunks()
        self.assertEqual({c["file"] for c in chunks},
                         {"alfa", "beta", "gama", "delta", "epsilon", "zeta", "eta", "theta", "iota"})
        self.assertEqual(be.chunk_hashleri(chunks), self.varsayilan_hashes)
        self.assertFalse(be.chunk_hashleri(chunks) & self.binary_hashes)
        # --kitap filtresi de aynı kurala tabi: py/xlsx/repo/docx/text/image dahil, binary hariç
        for ad in ("beta", "gama", "zeta", "eta", "theta", "iota"):
            self.assertEqual({c["file"] for c in be.load_chunks(ad)}, {ad}, ad)
        self.assertEqual(be.load_chunks("kappa"), [])
        self.assertEqual({c["file"] for c in be.load_chunks("delta")}, {"delta"})
        self.assertEqual({c["file"] for c in be.load_chunks("epsilon")}, {"epsilon"})
        self.assertEqual(be._chunk_kind(self.space / "cleaned" / "beta" / "beta.md"), "py")
        self.assertEqual(be._chunk_kind(self.space / "cleaned" / "delta" / "delta.md"), "book")

    def test_env_override_eski_davranis_ve_secili_liste(self):
        be = self.load()
        be.PETEK_ROOT = self.space
        def dosyalar():
            return {c["file"] for c in be.load_chunks()}
        # KOVAN_GRAF_KINDS=book → eski davranış (yalnız book; py/xlsx/repo/docx... atlanır)
        with mock.patch.dict(os.environ, {"KOVAN_GRAF_KINDS": "book"}):
            self.assertEqual(dosyalar(), {"alfa", "delta", "epsilon"})
            self.assertEqual(be.load_chunks("beta"), [])
            self.assertEqual(be.load_chunks("gama"), [])
            self.assertEqual(be.chunk_hashleri(be.load_chunks()), self.book_hashes)
        # KOVAN_GRAF_KINDS="book,py" → py dahil, xlsx hariç
        with mock.patch.dict(os.environ, {"KOVAN_GRAF_KINDS": "book,py"}):
            self.assertEqual(dosyalar(), {"alfa", "delta", "epsilon", "beta"})
        # boşluklu/büyük harfli liste
        with mock.patch.dict(os.environ, {"KOVAN_GRAF_KINDS": " Book , XLSX "}):
            self.assertEqual(dosyalar(), {"alfa", "delta", "epsilon", "gama"})
        # boş env → varsayılan
        with mock.patch.dict(os.environ, {"KOVAN_GRAF_KINDS": ""}):
            self.assertEqual(be.chunk_hashleri(be.load_chunks()), self.varsayilan_hashes)

    def test_main_state_budama_ve_chunk_hashleri_ayni_kumeyi_kullanir(self):
        be = self.load()
        logs = self.space / "outputs" / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        anahtarlar = list(self.varsayilan_hashes | self.binary_hashes)
        anahtarlar.append("bayat0000000")
        (logs / "extract_state.json").write_text(
            json.dumps({h: "ok" for h in anahtarlar}), encoding="utf-8")
        llm = FakeLLM(lambda n, p: ok_response(p))
        rc, out = self.run_main(be, llm, "--batch-size", "5")
        self.assertEqual(rc, 0, out)
        self.assertIn("budanan=2", out)                # binary (kappa) + bayat budandı
        self.assertIn("chunk=9 todo=0 batch=0", out)   # binary hariç tüm türler state'te
        self.assertEqual(len(llm.calls), 0)
        self.assertEqual(set(self.state()), self.varsayilan_hashes)

    def test_main_bos_state_binary_haric_tum_chunklari_ceker(self):
        be = self.load()
        llm = FakeLLM(lambda n, p: ok_response(p))
        rc, out = self.run_main(be, llm, "--batch-size", "5")
        self.assertEqual(rc, 0, out)
        self.assertIn("chunk=9 todo=9 batch=2", out)
        self.assertEqual(set(self.state()), self.varsayilan_hashes)
        beklenen = {"alfa", "beta", "gama", "delta", "epsilon", "zeta", "eta", "theta", "iota"}
        self.assertEqual({e["file"] for e in self.jsonl("graph_entities.jsonl")}, beklenen)
        self.assertEqual({e["file"] for e in self.jsonl("graph_edges.jsonl")}, beklenen)
        tum_prompt = "\n".join(llm.calls)
        self.assertNotIn("MARKER_KAPPA", tum_prompt)   # binary katalog graf dışı
        for ad in ("BETA", "GAMA", "ZETA", "ETA", "THETA", "IOTA"):
            self.assertIn(f"MARKER_{ad}", tum_prompt)

    def test_temizle_binary_dahil_tum_turlerde_calisir(self):
        be = self.load()
        logs = self.space / "outputs" / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        ents = [
            {"h": "h1", "file": "kappa", "name": "K1", "type": "KAVRAM"},
            {"h": "h2", "file": "alfa", "name": "A1", "type": "KAVRAM"},
        ]
        edges = [{"h": "h1", "file": "kappa", "from": "K1", "to": "K2", "type": "ILISKI"}]
        (logs / "graph_entities.jsonl").write_text(
            "".join(json.dumps(x) + "\n" for x in ents), encoding="utf-8")
        (logs / "graph_edges.jsonl").write_text(
            "".join(json.dumps(x) + "\n" for x in edges), encoding="utf-8")
        (logs / "extract_state.json").write_text(
            json.dumps({chunk_hash("kappa"): "ok", chunk_hash("alfa"): "ok"}), encoding="utf-8")
        # kappa varsayılan graf dışı (binary) olsa da --temizle tür filtresiz (_load_chunks_raw) çalışır
        rc, out = self.run_main(be, None, "--kitap", "kappa", "--temizle")
        self.assertEqual(rc, 0, out)
        self.assertIn("kitap=kappa silinen_varlik=1 silinen_iliski=1 state_silinen=1", out)
        self.assertEqual(self.jsonl("graph_entities.jsonl"), [ents[1]])
        self.assertEqual(self.jsonl("graph_edges.jsonl"), [])
        self.assertEqual(set(self.state()), {chunk_hash("alfa")})
        self.assertEqual(len(list(logs.glob("_graf_bak_*"))), 1)


class KimlikFiltresiTests(BatchExtractTestBase):
    """D33/S-1: H18 kimlik filtresi varsayılan KAPALI — kisisel/belirsiz eserler grafa girer.

    Eski davranış `KOVAN_H18=1` ile korunur (kisisel/belirsiz eserler graf dışı).
    """

    SLUGLAR = ("acik-a", "kisisel-b", "acik-c", "belirsiz-d")

    def setUp(self):
        super().setUp()
        self.space = make_space(self.tmp / "space_kimlik", books=self.SLUGLAR)
        # acik-c py turunde: KOVAN_GRAF_KINDS filtresiyle birlikte de dogru calismali
        (self.space / "cleaned" / "acik-c" / "_meta.json").write_text('{"kind": "py"}', encoding="utf-8")
        self.kimlik_yaz({
            "acik-a": {"kullanim": "acik"},
            "kisisel-b": {"kullanim": "kisisel"},
            "acik-c": {"kullanim": "mevcut"},
            "belirsiz-d": {"kullanim": "belirsiz"},
        })

    def kimlik_yaz(self, eserler):
        (self.space / "kimlikler.json").write_text(
            json.dumps({"eserler": eserler}, ensure_ascii=False), encoding="utf-8")

    def test_varsayilan_kimlik_filtresi_yok_kind_filtresi_calisir(self):
        be = self.load()
        self.assertEqual(be.kaynak_disi_kullanimlar(), frozenset())
        be.PETEK_ROOT = self.space
        chunks = be.load_chunks()
        # D33: kisisel-b ve belirsiz-d de grafa girer (kind: book + py -> hepsi)
        self.assertEqual({c["file"] for c in chunks}, set(self.SLUGLAR))
        self.assertEqual(be.chunk_hashleri(chunks), {chunk_hash(b) for b in self.SLUGLAR})
        # --kitap: her eser gelir (kimlik kisiti yok)
        self.assertEqual({c["file"] for c in be.load_chunks("kisisel-b")}, {"kisisel-b"})
        self.assertEqual({c["file"] for c in be.load_chunks("belirsiz-d")}, {"belirsiz-d"})
        # KOVAN_GRAF_KINDS ile birlikte: book → py haric 3 eser; book,py → 4 eser
        with mock.patch.dict(os.environ, {"KOVAN_GRAF_KINDS": "book"}):
            self.assertEqual({c["file"] for c in be.load_chunks()}, {"acik-a", "kisisel-b", "belirsiz-d"})
        with mock.patch.dict(os.environ, {"KOVAN_GRAF_KINDS": "book,py"}):
            self.assertEqual({c["file"] for c in be.load_chunks()}, set(self.SLUGLAR))
        # _load_chunks_raw (--temizle) kimlik/tur filtresiz
        self.assertEqual({c["file"] for c in be._load_chunks_raw("kisisel-b")}, {"kisisel-b"})

    def test_main_kisisel_belirsiz_artik_grafa_girer(self):
        be = self.load()
        llm = FakeLLM(lambda n, p: ok_response(p))
        rc, out = self.run_main(be, llm, "--batch-size", "5")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("kimlik:", out)          # atlanan eser logu yok
        self.assertIn("chunk=4 todo=4 batch=1", out)
        self.assertEqual(set(self.state()), {chunk_hash(b) for b in self.SLUGLAR})
        ents = self.jsonl("graph_entities.jsonl")
        edges = self.jsonl("graph_edges.jsonl")
        self.assertEqual({e["file"] for e in ents}, set(self.SLUGLAR))
        self.assertEqual({e["file"] for e in edges}, set(self.SLUGLAR))
        tum_prompt = "\n".join(llm.calls)
        self.assertIn("MARKER_KISISEL-B", tum_prompt)
        self.assertIn("MARKER_BELIRSIZ-D", tum_prompt)
        self.assertIn("MARKER_ACIK-A", tum_prompt)
        self.assertIn("MARKER_ACIK-C", tum_prompt)

    def test_kovan_h18_1_eski_davranis_kisisel_belirsiz_atlanir(self):
        """KOVAN_H18=1: eski H18 — kisisel/belirsiz eserler graf cikarimina girmez, loglanir."""
        with mock.patch.dict(os.environ, {"KOVAN_H18": "1"}):
            be = self.load()
            self.assertEqual(set(be.kaynak_disi_kullanimlar()), {"kisisel", "belirsiz"})
            be.PETEK_ROOT = self.space
            self.assertEqual({c["file"] for c in be.load_chunks()}, {"acik-a", "acik-c"})
            self.assertEqual(be.load_chunks("kisisel-b"), [])
            self.assertEqual(be.load_chunks("belirsiz-d"), [])
            llm = FakeLLM(lambda n, p: ok_response(p))
            rc, out = self.run_main(be, llm, "--batch-size", "5")
            self.assertEqual(rc, 0, out)
            self.assertIn("kimlik: 2 eser paylasim disi (kisisel/belirsiz) -> graf cikarimi atlandi", out)
            self.assertIn("chunk=2 todo=2 batch=1", out)
            self.assertEqual(set(self.state()), {chunk_hash("acik-a"), chunk_hash("acik-c")})
            ents = self.jsonl("graph_entities.jsonl")
            edges = self.jsonl("graph_edges.jsonl")
            self.assertEqual({e["file"] for e in ents}, {"acik-a", "acik-c"})
            self.assertEqual({e["file"] for e in edges}, {"acik-a", "acik-c"})
            tum_prompt = "\n".join(llm.calls)
            self.assertNotIn("MARKER_KISISEL-B", tum_prompt)
            self.assertNotIn("MARKER_BELIRSIZ-D", tum_prompt)
            self.assertIn("MARKER_ACIK-A", tum_prompt)
            self.assertIn("MARKER_ACIK-C", tum_prompt)

    def test_kimlikler_yoksa_tum_eserler(self):
        (self.space / "kimlikler.json").unlink()
        be = self.load()
        be.PETEK_ROOT = self.space
        self.assertEqual({c["file"] for c in be.load_chunks()}, set(self.SLUGLAR))
        llm = FakeLLM(lambda n, p: ok_response(p))
        rc, out = self.run_main(be, llm, "--batch-size", "5")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("kimlik:", out)
        self.assertIn("chunk=4 todo=4 batch=1", out)
        self.assertEqual(set(self.state()), {chunk_hash(b) for b in self.SLUGLAR})

    def test_state_bayatlari_budanir_h18_1_eski_modda_kisitli_kitap_cikarilmaz(self):
        be = self.load()
        logs = self.space / "outputs" / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        (logs / "extract_state.json").write_text(
            json.dumps({chunk_hash(b): "ok" for b in self.SLUGLAR}), encoding="utf-8")
        # varsayilan: state'teki 4 eser de gecerli -> budanan yok, LLM cagrisi yok
        llm = FakeLLM(lambda n, p: ok_response(p))
        rc, out = self.run_main(be, llm, "--batch-size", "5")
        self.assertEqual(rc, 0, out)
        self.assertIn("budanan=0", out)
        self.assertIn("chunk=4 todo=0 batch=0", out)
        self.assertEqual(len(llm.calls), 0)
        self.assertEqual(set(self.state()), {chunk_hash(b) for b in self.SLUGLAR})
        # KOVAN_H18=1 eski mod: kisisel/belirsiz state'ten budanir, --book kisitli eser bos
        with mock.patch.dict(os.environ, {"KOVAN_H18": "1"}):
            llm2 = FakeLLM(lambda n, p: ok_response(p))
            rc, out = self.run_main(be, llm2, "--batch-size", "5")
            self.assertEqual(rc, 0, out)
            self.assertIn("budanan=2", out)
            self.assertIn("chunk=2 todo=0 batch=0", out)
            self.assertEqual(len(llm2.calls), 0)
            self.assertEqual(set(self.state()), {chunk_hash("acik-a"), chunk_hash("acik-c")})
            llm3 = FakeLLM(lambda n, p: ok_response(p))
            rc, out = self.run_main(be, llm3, "--batch-size", "5", "--book", "kisisel-b")
            self.assertEqual(rc, 0, out)
            self.assertEqual(len(llm3.calls), 0)

    def test_bozuk_kimlikler_uyari_yalniz_h18_1_eski_modda(self):
        (self.space / "kimlikler.json").write_text("{bozuk json", encoding="utf-8")
        be = self.load()
        be.PETEK_ROOT = self.space
        # varsayilan: kimlikler.json hic okunmaz -> uyari yok, tum eserler islenir
        self.assertEqual({c["file"] for c in be.load_chunks()}, set(self.SLUGLAR))
        llm = FakeLLM(lambda n, p: ok_response(p))
        rc, out = self.run_main(be, llm, "--batch-size", "5")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("kimlikler.json okunamadi", out)
        self.assertIn("chunk=4 todo=4", out)
        # KOVAN_H18=1: eski davranis — uyari basilir, kisit uygulanmaz
        with mock.patch.dict(os.environ, {"KOVAN_H18": "1"}):
            be2 = self.load()
            be2.PETEK_ROOT = self.space
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                chunks2 = be2.load_chunks()
            self.assertEqual({c["file"] for c in chunks2}, set(self.SLUGLAR))
            self.assertIn("kimlikler.json okunamadi", buf.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)

# -*- coding: utf-8 -*-
"""KOVAN - A1 kart verisi testleri (build_fact_cards + ask_kovan kart yukleme).

Torch/model/GPU GEREKTIRMEZ; sentetik graf/jsonl ve sahte embed/rerank nesneleriyle calisir.
Kosu (runtime kokunden):
  python -m unittest discover -s tests -v
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
PY = sys.executable
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import ask_kovan as AK  # noqa: E402
import build_fact_cards as BFC  # noqa: E402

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


# --------------------------------------------------------------------------- #
# Sentetik graf: 7 varlik kaydi → 6 tekil ad (name.lower()) = 6 kart
# --------------------------------------------------------------------------- #
ENTS = [
    {"name": "Phugoid", "type": "DINAMIK_MOD", "file": "book-a",
     "desc": "Uzun dönem boyunasal uçuş dinamiği modu; ζp ve ωp ile tanımlanır"},
    {"name": "phugoid", "type": "DONGU_YAPISI", "file": "book-b",
     "desc": "Uzun periyotlu boyuna salınım döngüsü"},
    {"name": "Kenarlı", "type": "KAVRAM", "file": "book-a", "desc": "kısa"},
    {"name": "Yalnız kısa", "type": "OLGU_KOSUL", "file": "book-a", "desc": "kısa açıklama"},
    {"name": "Açıklamasız", "type": "OLCU_BIRIM", "file": "book-c", "desc": ""},
    {"name": "Uzun açıklamalı", "type": "DINAMIK_MOD", "file": "book-b", "desc": "x" * 60},
    {"name": "Issız", "type": "?", "file": "", "desc": ""},
]
EDGES = [
    {"from": "Kenarlı", "to": "Phugoid", "type": "ETKILER", "evidence": "Some evidence text", "file": "book-a"},
    {"from": "Kenarlı", "to": "Kenarlı", "type": "OZ", "evidence": "", "file": "book-a"},
]


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")


def quiet_build(**kw):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        return BFC.build_cards(**kw)


class TestBuildCards(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_cards_"))
        self.logs = self.tmp / "outputs" / "logs"
        write_jsonl(self.logs / "graph_entities_clean.jsonl", ENTS)
        write_jsonl(self.logs / "graph_edges_clean.jsonl", EDGES)
        self.cards = quiet_build(logs_dir=self.logs)
        self.by_key = {c["name"].lower(): c for c in self.cards}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_all_entities_have_cards_no_filter(self):
        # 7 varlik kaydi → 6 tekil name.lower() anahtari; eski "deg==0 ve desc<40" suzgeci yok
        self.assertEqual(len(self.cards), 6)
        self.assertEqual(set(self.by_key), {"phugoid", "kenarlı", "yalnız kısa", "açıklamasız",
                                            "uzun açıklamalı", "issız"})

    def test_card_schema_preserved(self):
        for c in self.cards:
            self.assertEqual(list(c.keys()), ["name", "type", "text", "books", "deg"])
            self.assertIsInstance(c["name"], str)
            self.assertIsInstance(c["type"], str)
            self.assertIsInstance(c["text"], str)
            self.assertIsInstance(c["books"], str)
            self.assertIsInstance(c["deg"], int)
            self.assertTrue(c["name"].strip())
            self.assertTrue(c["text"].startswith(c["name"] + " (" + c["type"] + ")."))

    def test_short_desc_orphan_text(self):
        c = self.by_key["yalnız kısa"]
        self.assertEqual(c["deg"], 0)
        self.assertEqual(c["type"], "OLGU_KOSUL")
        self.assertEqual(c["books"], "book-a")
        self.assertEqual(c["text"], "Yalnız kısa (OLGU_KOSUL). kısa açıklama. Kaynak: book-a.")

    def test_no_desc_orphan_text_is_meaningful(self):
        c = self.by_key["açıklamasız"]
        self.assertEqual(c["deg"], 0)
        self.assertEqual(c["text"], "Açıklamasız (OLCU_BIRIM). Kaynak: book-c.")
        c2 = self.by_key["issız"]
        self.assertEqual(c2["text"], "Issız (?).")   # ad + tip; aciklama/kitap yok

    def test_long_desc_orphan_still_included_and_period_added(self):
        c = self.by_key["uzun açıklamalı"]
        self.assertEqual(c["deg"], 0)
        self.assertEqual(c["text"], "Uzun açıklamalı (DINAMIK_MOD). " + "x" * 60 + ". Kaynak: book-b.")

    def test_same_lowercase_variants_grouped_like_before(self):
        c = self.by_key["phugoid"]
        self.assertEqual(c["name"], "Phugoid")        # en sik / ilk gorulen varyant
        self.assertEqual(c["type"], "DINAMIK_MOD")
        self.assertIn("Uzun dönem boyunasal", c["text"])
        self.assertIn(" | Uzun periyotlu boyuna salınım döngüsü.", c["text"])   # 2 aciklama birlestirilir
        self.assertEqual(c["books"], "book-a, book-b")
        self.assertEqual(c["deg"], 1)                 # Kenarlı → Phugoid

    def test_relations_and_self_loop_degree(self):
        c = self.by_key["kenarlı"]
        self.assertEqual(c["deg"], 3)                 # Phugoid kenari 1 + self-loop iki uctan 2
        self.assertIn("Phugoid —[ETKILER]→ Some evidence text", c["text"])
        self.assertIn("Kenarlı —[OZ]", c["text"])     # kanitsiz iliski oksuz bicimde
        self.assertNotIn("—[OZ]→", c["text"])
        self.assertEqual(c["books"], "book-a")

    def test_sort_order_formula_deterministic(self):
        keys = [(-(c["deg"] * 2 + min(len(c["text"]), 400) / 50), c["name"].lower()) for c in self.cards]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(self.cards[0]["name"], "Kenarlı")   # en yuksek deg basta
        self.assertEqual(self.cards, quiet_build(logs_dir=self.logs))

    def test_desc_and_books_limits_preserved(self):
        logs2 = self.tmp / "logs2"
        ents = [
            {"name": "Çoklu", "type": "T", "file": "b1", "desc": "d1"},
            {"name": "Çoklu", "type": "T", "file": "b2", "desc": "d2"},
            {"name": "Çoklu", "type": "T", "file": "b3", "desc": "d3"},
            {"name": "Çoklu", "type": "T", "file": "b4", "desc": "d4"},
        ]
        write_jsonl(logs2 / "graph_entities_clean.jsonl", ents)
        write_jsonl(logs2 / "graph_edges_clean.jsonl", [])
        c = quiet_build(logs_dir=logs2)[0]
        self.assertEqual(c["books"], "b1, b2, b3")          # en fazla 3 kitap
        self.assertNotIn("d3", c["text"])                   # en fazla 2 aciklama
        self.assertIn("d1 | d2", c["text"])


class TestSaveVectors(unittest.TestCase):
    def test_float16_dtype_and_roundtrip(self):
        self.assertIs(BFC.EMB_DTYPE, np.float16)
        tmp = Path(tempfile.mkdtemp(prefix="kovan_npy_"))
        try:
            rng = np.random.default_rng(0)
            E = rng.standard_normal((7, 16)).astype(np.float32)
            E /= np.linalg.norm(E, axis=1, keepdims=True)
            out = tmp / "cards.npy"
            ret = BFC.save_card_vectors(out, E)
            self.assertEqual(ret.dtype, np.float16)
            self.assertEqual(out.stat().st_size, 7 * 16 * 2 + 128)   # npy basligi 128 bayt
            L = np.load(out, mmap_mode="r")
            self.assertEqual(L.dtype, np.float16)
            self.assertEqual(L.shape, (7, 16))
            self.assertTrue(np.allclose(np.asarray(L, dtype=np.float32), E, atol=2e-3))
            self.assertFalse(np.isnan(np.asarray(L, dtype=np.float32)).any())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestMainLimitCli(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_bfc_cli_"))
        self.space = self.tmp / "space"
        write_jsonl(self.space / "outputs" / "logs" / "graph_entities_clean.jsonl", ENTS)
        write_jsonl(self.space / "outputs" / "logs" / "graph_edges_clean.jsonl", EDGES)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_limit_mode_writes_jsonl_only(self):
        r = subprocess.run(
            [PY, str(SCRIPTS / "build_fact_cards.py"), "--limit", "2"],
            env=clean_env(KOVAN_SPACE=self.space), cwd=str(RUNTIME), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("limit modu: embedding atlandi", r.stdout)
        cards = [json.loads(ln) for ln in (self.space / "index" / "fact_cards" / "cards.jsonl")
                 .read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(cards), 2)
        self.assertEqual(cards[0]["name"], "Kenarlı")       # onem sirasi
        self.assertFalse((self.space / "index" / "fact_cards" / "cards.npy").exists())


class TestAskKovanCardCompat(unittest.TestCase):
    """ask_kovan._card_sims / _cards_data / retrieve_cards: float16 npy + esik 0.05 (model yuklemeden)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_ak_cards_"))
        self._saved = (AK.CARDSD, AK._CARDS, AK.emb_model, AK.rerank_model)

    def tearDown(self):
        AK.CARDSD, AK._CARDS, AK.emb_model, AK.rerank_model = self._saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_card_sims_float16_matches_float32_chunked(self):
        rng = np.random.default_rng(1)
        n, d = 13, 8
        E32 = rng.standard_normal((n, d)).astype(np.float32)
        E32 /= np.linalg.norm(E32, axis=1, keepdims=True)
        qv = rng.standard_normal(d).astype(np.float32)
        qv /= np.linalg.norm(qv)
        np.save(self.tmp / "cards.npy", E32.astype(np.float16))
        E = np.load(self.tmp / "cards.npy", mmap_mode="r")
        self.assertEqual(E.dtype, np.float16)
        sims = AK._card_sims(E, qv, chunk=4)          # blok siniri 13'e tam bolunmez (4+4+4+1)
        self.assertEqual(sims.dtype, np.float32)
        self.assertEqual(sims.shape, (n,))
        expected = np.asarray(E, dtype=np.float32) @ qv
        np.testing.assert_allclose(sims, expected, rtol=0, atol=1e-6)
        # eski float32 npy de ayni yoldan calisir
        np.save(self.tmp / "cards32.npy", E32)
        E32m = np.load(self.tmp / "cards32.npy", mmap_mode="r")
        np.testing.assert_allclose(AK._card_sims(E32m, qv, chunk=5), E32 @ qv, rtol=0, atol=1e-6)

    def _write_cards(self, dtype):
        fc = self.tmp / "fact_cards"
        fc.mkdir(parents=True, exist_ok=True)
        meta = [
            {"name": "Kart sifir", "type": "T", "text": "card zero", "books": "b", "deg": 3},
            {"name": "Kart bir", "type": "T", "text": "card one", "books": "b", "deg": 2},
            {"name": "Kart iki", "type": "T", "text": "card two", "books": "b", "deg": 1},
        ]
        (fc / "cards.jsonl").write_text("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in meta),
                                        encoding="utf-8", newline="\n")
        # sorgu vektoru [1,0,0,0]: benzerlik sirasi kart0 > kart1 > kart2
        E = np.array([[1.0, 0.0, 0.0, 0.0],
                      [0.9, 0.1, 0.0, 0.0],
                      [0.1, 0.9, 0.0, 0.0]], dtype=np.float32)
        E /= np.linalg.norm(E, axis=1, keepdims=True)
        np.save(fc / "cards.npy", E.astype(dtype))
        return fc

    def _fake_models(self, scores_by_text):
        class FakeEmb:
            def encode(self, qs, normalize_embeddings=True):
                return np.array([[1.0, 0.0, 0.0, 0.0]], dtype=np.float32)
        class FakeRR:
            def predict(self, pairs, show_progress_bar=False):
                return np.array([scores_by_text[t] for _q, t in pairs], dtype=np.float32)
        AK.emb_model = lambda: FakeEmb()
        AK.rerank_model = lambda: FakeRR()

    def test_retrieve_cards_float16_threshold_and_order(self):
        AK.CARDSD = self._write_cards(np.float16)
        AK._CARDS = None
        self._fake_models({"card zero": 0.80, "card one": 0.03, "card two": 0.20})
        E, meta = AK._cards_data()
        self.assertEqual(E.dtype, np.float16)
        self.assertEqual(E.shape, (3, 4))
        self.assertEqual(len(meta), 3)
        got = AK.retrieve_cards("soru", top_k=3, cand=3, esik=0.05)
        # kart1 (0.03) esik alti → elenir; sira skora gore azalan
        self.assertEqual([(m["name"], round(s, 4)) for m, s in got],
                         [("Kart sifir", 0.8), ("Kart iki", 0.2)])
        self.assertTrue(all(s >= 0.05 for _m, s in got))
        # esik 0.0 → hepsi gelir (top_k=3)
        all3 = AK.retrieve_cards("soru", top_k=3, cand=3, esik=0.0)
        self.assertEqual([m["name"] for m, _s in all3], ["Kart sifir", "Kart iki", "Kart bir"])
        # top_k=1 → yalniz en iyi
        self.assertEqual([m["name"] for m, _s in AK.retrieve_cards("soru", top_k=1, cand=3)],
                         ["Kart sifir"])
        # hepsi esik alti → bos liste
        self._fake_models({"card zero": 0.04, "card one": 0.01, "card two": 0.02})
        self.assertEqual(AK.retrieve_cards("soru", top_k=3, cand=3, esik=0.05), [])

    def test_retrieve_cards_float32_still_works(self):
        AK.CARDSD = self._write_cards(np.float32)
        AK._CARDS = None
        self._fake_models({"card zero": 0.5, "card one": 0.5, "card two": 0.5})
        got = AK.retrieve_cards("soru", top_k=2, cand=3, esik=0.05)
        self.assertEqual(len(got), 2)
        self.assertEqual(AK._cards_data()[0].dtype, np.float32)

    def test_retrieve_cards_missing_files_returns_empty(self):
        AK.CARDSD = self.tmp / "yok"
        AK._CARDS = None
        self.assertEqual(AK.retrieve_cards("soru"), [])
        self.assertEqual(AK._cards_data(), (None, None))


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""korpus_ayir.py (karışmış peteği bölme) ve kart vektörlerinin yeniden kullanımı."""
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_fact_cards as fc  # noqa: E402
import korpus_ayir as ka  # noqa: E402
import otonom_isleyici as oi  # noqa: E402


class AyirTestleri(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.kok = Path(self._t.name)
        self.sp = sp = self.kok / "ana"
        for alt in ("index/vector", "index/fact_cards", "outputs/logs", "sources/raw"):
            (sp / alt).mkdir(parents=True)
        (sp / "ontology.yaml").write_text("entities: []\n", encoding="utf-8")
        for s in ("a", "b", "c"):
            (sp / "cleaned" / s).mkdir(parents=True)
            (sp / "cleaned" / s / f"{s}.md").write_text(f"<!-- page 1 -->\n\n{s} metni " * 30, encoding="utf-8")
            (sp / "index" / "vector" / f"{s}.npy").write_bytes(b"x")
            (sp / "sources" / "raw" / f"{s}.pdf").write_bytes(s.encode())
        (sp / "sources" / "raw" / "bilinmeyen.pdf").write_bytes(b"?")
        (sp / "kimlikler.json").write_text(json.dumps({"surum": 1, "ayrilan": {"z": "neden"}, "eserler": {
            s: {"slug": s, "kullanim": "acik"} for s in "abc"}}), encoding="utf-8")
        logs = sp / "outputs" / "logs"
        (logs / "graph_entities.jsonl").write_text("".join(json.dumps({"file": s, "name": s}) + "\n" for s in "abca")
                                                   + "bozuk satır\n", encoding="utf-8")
        import batch_extract as be
        self.h = {s: be.chunk_hashleri(be.chunk_file(sp / "cleaned" / s / f"{s}.md")) for s in "abc"}
        (logs / "extract_state.json").write_text(json.dumps({**{h: "ok" for v in self.h.values() for h in v}, "eskimis": "ok"}))

    def tearDown(self):
        self._t.cleanup()

    def _dosyalar(self, kok):
        return {str(p.relative_to(kok)): p.read_bytes() for p in kok.rglob("*") if p.is_file()}

    def test_boler_ve_kaynak_degismez(self):
        once = self._dosyalar(self.sp)
        r = ka.ayir(self.sp, {"yeni": {"baslik": "Yeni", "eserler": ["b"]}}, self.kok / "cikti")
        self.assertEqual(self._dosyalar(self.sp), once)
        ana, yeni = self.kok / "cikti" / "ana", self.kok / "cikti" / "yeni"
        self.assertEqual((r["ana"]["eser"], r["yeni"]["eser"]), (2, 1))
        self.assertEqual(sorted(p.name for p in (ana / "cleaned").iterdir()), ["a", "c"])
        self.assertEqual([p.name for p in (yeni / "cleaned").iterdir()], ["b"])
        self.assertEqual(sorted(p.name for p in (ana / "sources/raw").glob("*.pdf")), ["a.pdf", "bilinmeyen.pdf", "c.pdf"])
        self.assertEqual([p.name for p in (yeni / "sources/raw").glob("*.pdf")], ["b.pdf"])
        kim = json.loads((yeni / "kimlikler.json").read_text(encoding="utf-8"))
        self.assertEqual((list(kim["eserler"]), kim["ayrilan"]), (["b"], {}))
        self.assertEqual(len((ana / "outputs/logs/graph_entities.jsonl").read_text(encoding="utf-8").splitlines()), 4)
        self.assertEqual(len((yeni / "outputs/logs/graph_entities.jsonl").read_text(encoding="utf-8").splitlines()), 1)
        self.assertEqual(set(json.loads((yeni / "outputs/logs/extract_state.json").read_text())), self.h["b"])
        self.assertEqual(set(json.loads((ana / "outputs/logs/extract_state.json").read_text())),
                         self.h["a"] | self.h["c"] | {"eskimis"})

    def test_gecersiz_liste(self):
        for g in ({"y": {"eserler": ["yok"]}}, {"x": {"eserler": ["a"]}, "y": {"eserler": ["a"]}},
                  {"ana": {"eserler": ["a"]}}, {"y": {"eserler": ["a", "b", "c"]}}):
            with self.assertRaises(ValueError):
                ka.ayir(self.sp, g, self.kok / "cikti")
        self.assertFalse((self.kok / "cikti").exists())


class VektorTestleri(unittest.TestCase):
    def test_eski_vektorler(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            self.assertEqual(fc.eski_vektorler(t), ({}, None))
            (t / "cards.jsonl").write_text('{"text": "a"}\n{"text": "b"}\n', encoding="utf-8")
            np.save(t / "cards.npy", np.eye(2, dtype=np.float16))
            m, E = fc.eski_vektorler(t)
            self.assertEqual((m, E.shape), ({"a": 0, "b": 1}, (2, 2)))
            np.save(t / "cards.npy", np.eye(3, dtype=np.float16))  # satır sayısı uymuyor
            self.assertEqual(fc.eski_vektorler(t), ({}, None))


class SiraTestleri(unittest.TestCase):
    def test_ortak_kilit(self):
        with tempfile.TemporaryDirectory() as t:
            kilit = threading.Lock()
            o = oi.OtonomIsleyici(t, kilitle=False, sira=kilit)
            self.assertEqual(o._sirayla(lambda: {"tamam": kilit.locked()}), {"tamam": True})
            self.assertFalse(kilit.locked())
            with kilit:                 # başka korpus işleniyor + durduruldu: iş çalışmaz
                o._dur.set()
                self.assertIn("atlandi", o._sirayla(lambda: self.fail("çalışmamalı")))


if __name__ == "__main__":
    unittest.main()

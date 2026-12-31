# -*- coding: utf-8 -*-
"""Tur başına bütün korpusu okuyan adımlar yalnız değişen dosyaya bakar (korpus_zemin, cleaned_md_hashes).

Koşu: python -m unittest tests.test_tur_onbellek
"""
import csv
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import kovan_grind as kg  # noqa: E402


def pdf_yaz(yol, sayfa):
    from pypdf import PdfWriter
    w = PdfWriter()
    for _ in range(sayfa):
        w.add_blank_page(width=200, height=200)
    with open(yol, "wb") as f:
        w.write(f)


class Temel(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="onbellek_")
        self.addCleanup(t.cleanup)
        self.space = Path(t.name)
        self.logs = self.space / "outputs" / "logs"


class PdfDenetimi(Temel):
    def setUp(self):
        super().setUp()
        self.raw = self.space / "sources" / "raw"
        self.raw.mkdir(parents=True)
        self.bilinen = self.logs / "pdf_sayfa.json"

    def kos(self):
        r = subprocess.run([sys.executable, str(SCRIPTS / "korpus_zemin.py")], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env={**os.environ, "KOVAN_SPACE": str(self.space)})
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        with open(self.logs / "pdf_durum.csv", encoding="utf-8", newline="") as f:
            return {s["file"]: int(s["pdf_pages"]) for s in csv.DictReader(f)}

    def test_degismeyen_pdf_yeniden_acilmaz_degisen_acilir(self):
        pdf_yaz(self.raw / "a.pdf", 2)
        pdf_yaz(self.raw / "b.pdf", 3)
        self.assertEqual(self.kos(), {"a.pdf": 2, "b.pdf": 3})
        k = json.loads(self.bilinen.read_text(encoding="utf-8"))
        k["a.pdf"][2] = 77                              # kayıttan okunduğu buradan anlaşılır
        k["silinmis.pdf"] = [1, 1, 5]
        self.bilinen.write_text(json.dumps(k), encoding="utf-8")
        pdf_yaz(self.raw / "b.pdf", 5)
        self.assertEqual(self.kos(), {"a.pdf": 77, "b.pdf": 5})
        self.assertEqual(set(json.loads(self.bilinen.read_text(encoding="utf-8"))), {"a.pdf", "b.pdf"})

    def test_bozuk_pdf_ayrilir_ve_kayda_girmez_bozuk_kayit_engel_olmaz(self):
        self.logs.mkdir(parents=True)
        self.bilinen.write_text("{yarım", encoding="utf-8")
        pdf_yaz(self.raw / "a.pdf", 1)
        (self.raw / "kotu.pdf").write_bytes(b"pdf degil")
        self.assertEqual(self.kos(), {"a.pdf": 1})
        self.assertTrue((self.raw / "rejected" / "drm" / "kotu.pdf").is_file())
        self.assertEqual(list(json.loads(self.bilinen.read_text(encoding="utf-8"))), ["a.pdf"])


class MdOzetleri(Temel):
    def md(self, slug, metin):
        p = self.space / "cleaned" / slug / f"{slug}.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(metin, encoding="utf-8")
        return p

    def test_yalniz_degisen_md_okunur(self):
        self.md("a", "bir")
        b = self.md("b", "iki")
        ilk = kg.cleaned_md_hashes(self.space)
        self.assertEqual(ilk, {s: hashlib.sha1(m.encode()).hexdigest() for s, m in (("a", "bir"), ("b", "iki"))})
        okunan, asil = [], Path.read_bytes
        with mock.patch.object(Path, "read_bytes", lambda p: (okunan.append(p.name), asil(p))[1]):
            self.assertEqual(kg.cleaned_md_hashes(self.space), ilk)
            self.assertNotIn("a.md", okunan)
            self.md("b", "iki değişti")
            os.utime(b, ns=(1, 1))
            son = kg.cleaned_md_hashes(self.space)
        self.assertEqual([x for x in okunan if x.endswith(".md")], ["b.md"])
        self.assertEqual(son, {"a": ilk["a"], "b": hashlib.sha1("iki değişti".encode()).hexdigest()})


if __name__ == "__main__":
    unittest.main()

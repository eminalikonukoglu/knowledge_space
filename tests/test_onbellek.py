# -*- coding: utf-8 -*-
"""UZAY — eser başına hesap önbelleği: değişmeyen eser okunmaz, sonuç önbelleksiz koşuyla aynıdır.

  python -m unittest tests.test_onbellek -v
"""
import contextlib
import io
import json
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import batch_extract as BE  # noqa: E402
import kanit_sayfa as KS  # noqa: E402
import space_pack as SP  # noqa: E402
from onbellek import Onbellek  # noqa: E402


class Taban(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="uzay_onbellek_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.space = self.tmp / "korpus"
        (self.space / "outputs" / "logs").mkdir(parents=True)
        self.yol = self.space / "outputs" / "cache" / "x.json"

    def md(self, slug, metin):
        d = self.space / "cleaned" / slug
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{slug}.md").write_text(metin, encoding="utf-8")

    @contextlib.contextmanager
    def okunan(self):
        """Blok içinde metni okunan eserlerin adları."""
        adlar, asil = [], Path.read_text
        with mock.patch.object(Path, "read_text",
                               lambda p, *a, **k: (adlar.append(p.stem) if p.suffix == ".md" else None, asil(p, *a, **k))[1]):
            yield adlar


class OnbellekTestleri(Taban):
    def _al(self, anahtar=1, surum=1, sonuc="yeni"):
        o = Onbellek(self.yol, surum)
        r = o.al("a", anahtar, lambda: sonuc)
        o.kaydet()
        return r

    def test_anahtar_ayniysa_saklanan_sonuc(self):
        self.assertEqual(self._al(sonuc="ilk"), "ilk")
        self.assertEqual(self._al(), "ilk")
        self.assertEqual(self._al(anahtar=2), "yeni")
        self.assertEqual(self._al(anahtar=2, sonuc="x"), "yeni")
        self.assertEqual(self._al(anahtar=2, surum=2, sonuc="surum"), "surum")

    def test_bozuk_dosya_yok_sayilir_ve_yenilenir(self):
        self.yol.parent.mkdir(parents=True)
        for bozuk in ("{yarim", "[]", "null", '{"surum":1,"eser":[]}', '{"surum":1,"eser":{"a":7}}', ""):
            with self.subTest(bozuk):
                self.yol.write_text(bozuk, encoding="utf-8")
                self.assertEqual(self._al(), "yeni")
                self.assertEqual(self._al(sonuc="x"), "yeni")

    def test_silinen_eser_duser_degismeyen_dosyaya_dokunulmaz(self):
        o = Onbellek(self.yol, 1)
        for ad in "ab":
            o.al(ad, 1, lambda: ad)
        o.kaydet()
        self._al()
        self.assertEqual(list(json.loads(self.yol.read_text(encoding="utf-8"))["eser"]), ["a"])
        with mock.patch("onbellek.os.replace", side_effect=AssertionError("gereksiz yazım")):
            self._al()
        self.assertEqual([p.name for p in self.yol.parent.iterdir()], ["x.json"])

    def test_yazilamazsa_sonuc_yine_doner(self):
        with mock.patch("onbellek.os.replace", side_effect=PermissionError):
            self.assertEqual(self._al(), "yeni")
        self.assertEqual(list(self.yol.parent.iterdir()), [])

    def test_iz_eksik_dosyayi_ayirt_eder(self):
        a = self.tmp / "a"
        once = Onbellek.iz(a, None)
        a.write_text("x", encoding="utf-8")
        self.assertEqual(once, [None, None])
        self.assertEqual(Onbellek.iz(a)[0][1], 1)


class AdimTestleri(Taban):
    def _degistir(self, r, tur):
        """Birkaç eseri ekler, değiştirir ya da siler."""
        for _ in range(r.randint(0, 3)):
            s = f"eser-{r.randint(0, 9)}"
            if r.random() < 0.25:
                shutil.rmtree(self.space / "cleaned" / s, ignore_errors=True)
            else:
                self.md(s, "".join(f"<!-- s.{n} -->\n## Başlık {r.randint(0, 9)}\n{tur} kelime{r.randint(0, 5)} bir iki üç dört beş altı\n"
                                   for n in range(1, 4)) + "z" * r.choice((0, 5000)))

    def test_basliklar_onbelleksizle_ayni(self):
        r = random.Random(1)
        for tur in range(15):
            self._degistir(r, tur)
            sl = [f"eser-{i}" for i in range(10)]
            self.assertEqual(SP.scan_toc(self.space, sl, self.yol), SP.scan_toc(self.space, sl), tur)
        with self.okunan() as adlar:
            SP.scan_toc(self.space, sl, self.yol)
        self.assertEqual(adlar, [])

    def test_kanit_sayfalari_onbelleksizle_ayni(self):
        r, kenar = random.Random(2), self.space / "outputs" / "logs" / "graph_edges_clean.jsonl"
        sayfali = 0
        for tur in range(15):
            self._degistir(r, tur)
            kenar.write_text("".join(json.dumps({"file": f"eser-{r.randint(0, 9) if r.random() < 0.05 else i % 10}",
                                                 "evidence": f"{tur - i % 7} kelime{i % 6} bir iki üç dört beş altı"}) + "\n"
                                     for i in range(40)), encoding="utf-8")
            a, b = self.tmp / "a.tsv", self.tmp / "b.tsv"
            oz = [KS.build_edge_pages(self.space, out_path=p, onbellek=o) for p, o in ((a, self.yol), (b, None))]
            self.assertEqual(a.read_bytes(), b.read_bytes(), tur)
            for o in oz:
                del o["out_path"], o["elapsed"]
            self.assertEqual(*oz)
            sayfali += oz[0]["paged"]
        self.assertGreater(sayfali, 10)
        with self.okunan() as adlar:
            KS.build_edge_pages(self.space, out_path=a, onbellek=self.yol)
        self.assertEqual(adlar, [])

    def test_bilgi_haritasi_yalniz_yeni_eseri_okur(self):
        (self.space / "ontology.yaml").write_text("entities: [{name: K}]\nrelations: []\n", encoding="utf-8")
        for i in range(4):
            self.md(f"eser-{i}", f"metin {i} " * 900)       # her biri birden çok parça
        gorulen = []

        class LLM:
            def ask(self, istem):
                gorulen.extend(i for i in range(9) if f"metin {i} " in istem)
                n = istem.count("--- PARÇA ")
                return {"text": json.dumps({"chunks": [{"index": i, "entities": [], "relations": []} for i in range(n)]})}

        def kos():
            gorulen.clear()
            with self.okunan() as adlar, contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(BE.main([], llm=LLM()), 0, out.getvalue())
            durum = json.loads((self.space / "outputs" / "logs" / "extract_state.json").read_text(encoding="utf-8"))
            self.assertEqual(set(durum), BE.chunk_hashleri(BE.load_chunks()))
            return set(adlar), set(gorulen), out.getvalue()

        with mock.patch.object(BE, "PETEK_ROOT", self.space):
            self.assertEqual(kos()[1], {0, 1, 2, 3})
            okunan, sorulan, out = kos()
            self.assertEqual((okunan, sorulan), (set(), set()))
            self.assertIn(f"chunk={len(BE.load_chunks())} todo=0", out)
            self.md("eser-1", "metin 7 " * 900)             # değişti
            self.md("eser-5", "metin 5 " * 900)             # yeni
            shutil.rmtree(self.space / "cleaned" / "eser-2")
            self.assertEqual(kos()[:2], ({"eser-1", "eser-5"}, {5, 7}))
            (self.space / "cleaned" / "eser-3" / "_meta.json").write_text('{"kind": "binary"}', encoding="utf-8")
            self.assertEqual(kos()[1], set())               # tür değişti: haritadan düştü (durum denetimi kos içinde)
            self.assertEqual([f.stem for f, _h in BE.parca_dizini()], ["eser-0", "eser-1", "eser-5"])

    def test_paketleme_onbellegi_yalniz_istenince_yazar(self):
        self.md("eser-1", "<!-- s.1 -->\n## Bir\n")
        for ek, beklenen in (([], False), (["--onbellek"], True)):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertIn(SP.main([str(self.space), *ek]), (0, None))
            self.assertEqual((self.space / "outputs" / "cache" / "baslik.json").is_file(), beklenen)


if __name__ == "__main__":
    unittest.main()

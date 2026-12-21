# -*- coding: utf-8 -*-
"""KOVAN - P4-B kanit->sayfa eslemesi ve entity sayfa gosterimi testleri.

Torch/model/GPU GEREKTIRMEZ; sentetik md/jsonl ve gecici mini-space'lerle calisir.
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

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
PY = sys.executable
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import kanit_sayfa as KS  # noqa: E402
import space_explore as SE  # noqa: E402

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
# Sentetik md: 3 sayfa isareti + Turkce/Ingilizce metin
# --------------------------------------------------------------------------- #
MD = """<!-- s.1 -->

# Giris

Ucus kontrolu temel ilkeleri burada anlatilir. Ikinci cumlede baska sozler var.

<!-- s.2 -->

## Longitudinal stability augmentation

11.5 Longitudinal stability augmentation is discussed here with examples and figures.
The quick brown fox jumps over the lazy dog near the river bank.

<!-- s.3 -->

## Tekrar

11.5 Longitudinal stability augmentation is discussed here with examples and figures.
Ikinci sayfadaki cumle tekrar eder ama ilk eslesme sayfa 2dedir.
"""


class TestFoldTokens(unittest.TestCase):
    def test_turkish_fold(self):
        self.assertEqual(KS.fold("Uçuş Kontrolü İHA"), "ucus kontrolu iha")
        self.assertEqual(KS.fold("IŞIK ışık İI"), "isik isik ii")
        self.assertEqual(KS.fold("Uçak"), KS.fold("ucak"))

    def test_tokens(self):
        self.assertEqual(KS.tokens("11.5 Longitudinal-Stability, augmentation (test)!"),
                         ["11", "5", "longitudinal", "stability", "augmentation", "test"])
        self.assertEqual(KS.tokens(""), [])
        self.assertEqual(KS.tokens(None), [])


class TestMatchEvidence(unittest.TestCase):
    def test_full_prefix_matches_longest_first(self):
        # 10 tokenlik onek: 11 5 longitudinal stability augmentation is discussed here with examples
        page, k = KS.match_evidence(
            MD, "11.5 Longitudinal stability augmentation is discussed here with examples and figures.")
        self.assertEqual((page, k), (2, 10))

    def test_six_token_prefix(self):
        # 6 token: longitudinal stability augmentation is discussed here
        page, k = KS.match_evidence(MD, "Longitudinal stability augmentation is discussed here.")
        self.assertEqual((page, k), (2, 6))

    def test_punctuation_and_case_insensitive(self):
        page, k = KS.match_evidence(
            MD, "THE QUICK BROWN FOX JUMPS OVER THE LAZY DOG NEAR THE RIVER")
        self.assertEqual((page, k), (2, 10))

    def test_turkish_evidence_matches_ascii_md(self):
        # md'de "Ucus" (ASCII), kanitta "Uçuş" (Turkce) -> fold esitler; 11 token, ilk 10'u eslesir
        page, k = KS.match_evidence(
            MD, "Uçuş kontrolü temel ilkeleri burada anlatılır. İkinci cümlede başka sözler var.")
        self.assertEqual((page, k), (1, 10))

    def test_earliest_occurrence_wins(self):
        # ayni cumle s.2 ve s.3'te -> ilk eslesme s.2
        page, k = KS.match_evidence(
            MD, "11.5 Longitudinal stability augmentation is discussed here with examples")
        self.assertEqual((page, k), (2, 10))

    def test_page3_only_phrase(self):
        page, k = KS.match_evidence(MD, "Ikinci sayfadaki cumle tekrar eder ama ilk eslesme sayfa")
        self.assertEqual((page, k), (3, 9))

    def test_before_first_marker_has_no_page(self):
        # "Giris" ilk isaretten sonra; ama isaretsiz metinle ayri test asagida
        md2 = "Onsuz metin burada baslar ve yeterince uzundur.\n\n<!-- s.4 -->\n\nSonraki sayfa metni burada devam eder.\n"
        page, k = KS.match_evidence(md2, "Onsuz metin burada baslar ve yeterince uzundur")
        self.assertIsNone(page)
        self.assertGreaterEqual(k, 6)
        page2, k2 = KS.match_evidence(md2, "Sonraki sayfa metni burada devam eder")
        self.assertEqual((page2, k2), (4, 6))

    def test_shifted_window_fallback(self):
        # Kanit basinda md'de olmayan bir sayi/simge artigi var: ilk 6-10 onek tutmaz,
        # 1 token kaydirilmis 8'lik pencere (quick brown fox ... the lazy) s.2'de bulunur.
        page, k = KS.match_evidence(
            MD, "99 The quick brown fox jumps over the lazy dog near the river")
        self.assertEqual((page, k), (2, 8))

    def test_short_or_unmatched_evidence(self):
        self.assertEqual(KS.match_evidence(MD, ""), (None, 0))
        self.assertEqual(KS.match_evidence(MD, "   "), (None, 0))
        self.assertEqual(KS.match_evidence(MD, "longitudinal stability augmentation"), (None, 0))  # 3 token < 6
        self.assertEqual(KS.match_evidence(MD, "bu metin kitapta hic gecmiyor ve yoktur"), (None, 0))
        self.assertEqual(KS.match_evidence(MD, "the quick brown fox stops suddenly"), (None, 0))  # 6 token ama farkli


class TestBuildEdgePages(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_kanit_"))
        self.space = self.tmp / "space"
        (self.space / "outputs" / "logs").mkdir(parents=True)
        (self.space / "cleaned" / "book-a").mkdir(parents=True)
        (self.space / "cleaned" / "book-b").mkdir(parents=True)
        (self.space / "cleaned" / "book-a" / "book-a.md").write_text(MD, encoding="utf-8", newline="\n")
        (self.space / "cleaned" / "book-b" / "book-b.md").write_text(
            "<!-- s.1 -->\n\nAlpha beta gamma delta epsilon zeta eta theta.\n", encoding="utf-8", newline="\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _edges(self, lines):
        p = self.space / "outputs" / "logs" / "graph_edges_clean.jsonl"
        p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        return p

    def _e(self, book, ev, to="B"):
        return json.dumps({"h": "x", "file": book, "from": "A", "to": to, "type": "T", "evidence": ev}, ensure_ascii=False)

    def test_build_writes_tsv_and_stats(self):
        self._edges([
            self._e("book-a", "The quick brown fox jumps over the lazy dog near the river", "B1"),   # 0 -> s.2, 10
            self._e("book-a", "bu metin kitapta hic gecmiyor ve yoktur", "B2"),                        # 1 -> eslesmez
            self._e("book-missing", "Alpha beta gamma delta epsilon zeta eta theta", "B3"),          # 2 -> md yok
            self._e("book-b", "99 Alpha beta gamma delta epsilon zeta eta theta", "B4"),             # 3 -> shift, s.1, 8
        ])
        st = KS.build_edge_pages(self.space)
        out = self.space / "index" / "edge_pages.tsv"
        self.assertTrue(out.is_file())
        rows = out.read_text(encoding="utf-8").splitlines()
        self.assertEqual(rows[0], "edge_idx\tbook\tpage\tmatch_len")
        self.assertEqual(rows[1:], [
            "0\tbook-a\t2\t10",
            "1\tbook-a\t\t0",
            "2\tbook-missing\t\t0",
            "3\tbook-b\t1\t8",
        ])
        self.assertEqual(st["edges"], 4)
        self.assertEqual(st["matched"], 2)
        self.assertEqual(st["paged"], 2)
        self.assertEqual(st["unmatched"], 2)
        self.assertEqual(st["missing_books"], ["book-missing"])
        self.assertEqual(st["match_len"], {8: 1, 10: 1})

    def test_edge_idx_is_physical_line_index_and_idempotent(self):
        lines = [
            self._e("book-a", "The quick brown fox jumps over the lazy dog near the river", "B1"),   # 0
            "",                                                                                        # 1 bos
            "{bozuk json",                                                                             # 2 bozuk
            self._e("book-b", "Alpha beta gamma delta epsilon zeta eta theta", "B4"),                 # 3
        ]
        self._edges(lines)
        st = KS.build_edge_pages(self.space)
        out = self.space / "index" / "edge_pages.tsv"
        rows = out.read_text(encoding="utf-8").splitlines()
        self.assertEqual(rows[1:], ["0\tbook-a\t2\t10", "3\tbook-b\t1\t8"])
        self.assertEqual(st["edges"], 2)
        self.assertEqual(st["bad_lines"], 1)
        # ikinci kosu ayni baytlari uretir (deterministik / idempotent)
        b1 = out.read_bytes()
        KS.build_edge_pages(self.space)
        self.assertEqual(out.read_bytes(), b1)

    def test_build_with_custom_paths(self):
        ep = self._edges([self._e("book-b", "Alpha beta gamma delta epsilon zeta eta theta")])
        out = self.tmp / "custom" / "out.tsv"
        st = KS.build_edge_pages(self.space, edges_path=ep, out_path=out)
        self.assertTrue(out.is_file())
        self.assertEqual(st["edges"], 1)
        self.assertEqual(out.read_text(encoding="utf-8").splitlines()[1], "0\tbook-b\t1\t8")

    def test_missing_edges_raises(self):
        with self.assertRaises(FileNotFoundError):
            KS.build_edge_pages(self.space)

    def test_cli_main(self):
        self._edges([self._e("book-a", "The quick brown fox jumps over the lazy dog near the river", "B1")])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = KS.main([str(self.space)])
        self.assertEqual(rc, 0)
        self.assertIn("eşleşen: 1", buf.getvalue())
        out = self.space / "index" / "edge_pages.tsv"
        self.assertEqual(out.read_text(encoding="utf-8").splitlines()[1], "0\tbook-a\t2\t10")


class TestExploreEntityPages(unittest.TestCase):
    """space_explore.py entity: edge_pages.tsv varsa sayfa gosterir; yoksa eski cikti aynen kalir."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_entity_"))
        self.space = self.tmp / "space"
        (self.space / "outputs" / "logs").mkdir(parents=True)
        (self.space / "index").mkdir(parents=True)
        ents = [
            {"name": "Alpha", "file": "book-a", "type": "MOD", "desc": "ilk varlik"},
            {"name": "Phugoid", "file": "book-b", "type": "MOD", "desc": "ikinci varlik"},
        ]
        (self.space / "outputs" / "logs" / "graph_entities_clean.jsonl").write_text(
            "\n".join(json.dumps(e, ensure_ascii=False) for e in ents) + "\n", encoding="utf-8", newline="\n")
        # edge 0: Alpha ile ilgili (sayfasi var); edge 1: ilgisiz (bos satir degil); edge 2: Alpha ile ilgili (sayfa yok)
        self.edges = [
            {"h": "x", "file": "book-a", "from": "Alpha", "to": "Beta", "type": "ETKILER",
             "evidence": "alpha beta gamma delta epsilon zeta eta theta iota"},
            {"h": "x", "file": "book-a", "from": "Gamma", "to": "Delta", "type": "ETKILER",
             "evidence": "unrelated evidence sentence here for another edge"},
            {"h": "x", "file": "book-b", "from": "Phugoid", "to": "Alpha", "type": "KOSULLAR",
             "evidence": "ikinci kanit metni burada yer alir ve uzundur"},
        ]
        (self.space / "outputs" / "logs" / "graph_edges_clean.jsonl").write_text(
            "\n".join(json.dumps(e, ensure_ascii=False) for e in self.edges) + "\n", encoding="utf-8", newline="\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run(self, *args):
        return subprocess.run(
            [PY, str(SCRIPTS / "space_explore.py"), str(self.space)] + list(args),
            env=clean_env(), cwd=str(RUNTIME), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=60)

    def _write_edge_pages(self):
        (self.space / "index" / "edge_pages.tsv").write_text(
            "edge_idx\tbook\tpage\tmatch_len\n"
            "0\tbook-a\t12\t10\n"
            "1\tbook-a\t\t0\n"
            "2\tbook-b\t\t0\n", encoding="utf-8", newline="\n")

    def test_load_edge_pages(self):
        self.assertEqual(SE.load_edge_pages(self.space), {})
        self._write_edge_pages()
        self.assertEqual(SE.load_edge_pages(self.space), {0: 12})

    def test_without_edge_pages_old_output(self):
        r = self._run("entity", "Alpha")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("2 ilişki", r.stdout)
        self.assertIn('· book-a · "alpha beta', r.stdout)
        self.assertNotIn(" s.12", r.stdout)
        self.assertNotIn(" s.0", r.stdout)

    def test_with_edge_pages_shows_page_only_for_matched_edge(self):
        self._write_edge_pages()
        r = self._run("entity", "Alpha", "--max-tokens", "4000")
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.splitlines()
        rel = [ln for ln in lines if "—[" in ln]
        self.assertEqual(len(rel), 2)
        # edge 0 (edge_idx=0) -> book-a s.12
        self.assertIn("· book-a s.12 · \"alpha beta", rel[0])
        # edge 2 (edge_idx=2) -> sayfa yok, eski bicim (satir sirasi = edge_idx; bos/bozuk satir olsa da kaymaz)
        self.assertIn('· book-b · "ikinci kanit', rel[1])
        self.assertNotIn("s.0", r.stdout)

    def test_edge_idx_uses_physical_line_index(self):
        # 0: Alpha kenari; 1: bos satir; 2: Alpha kenari (edge_pages'te 2 -> s.34)
        (self.space / "outputs" / "logs" / "graph_edges_clean.jsonl").write_text(
            json.dumps(self.edges[0], ensure_ascii=False) + "\n\n" +
            json.dumps(self.edges[0], ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        (self.space / "index" / "edge_pages.tsv").write_text(
            "edge_idx\tbook\tpage\tmatch_len\n0\tbook-a\t\t0\n2\tbook-a\t34\t10\n", encoding="utf-8", newline="\n")
        r = self._run("entity", "Alpha")
        self.assertEqual(r.returncode, 0, r.stderr)
        rel = [ln for ln in r.stdout.splitlines() if "—[" in ln]
        self.assertEqual(len(rel), 2)
        self.assertIn("· book-a · \"", rel[0])
        self.assertIn("· book-a s.34 · \"", rel[1])

    def test_max_tokens_budget_preserved(self):
        self._write_edge_pages()
        r = self._run("entity", "Alpha", "--max-tokens", "40")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("kırpıldı", r.stdout)


if __name__ == "__main__":
    unittest.main()

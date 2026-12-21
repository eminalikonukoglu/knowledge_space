# -*- coding: utf-8 -*-
"""KOVAN - A1 kart->sayfa yan dosyasi (kart_sayfa.py) ve space_explore card sayfa gosterimi testleri.

Torch/model/GPU GEREKTIRMEZ; sentetik graf/jsonl/tsv ve gecici mini-space'lerle calisir.
Kosu (runtime kokunden):
  python -m unittest discover -s tests -v
"""
import contextlib
import io
import json
import os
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
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import kart_sayfa as KS  # noqa: E402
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
# Sentetik graf + edge_pages
# --------------------------------------------------------------------------- #
ENTS = [
    {"h": "x", "file": "book-a", "name": "Uçak", "type": "UCUS_ARACI", "desc": "hava aracı"},
    {"h": "x", "file": "book-b", "name": "Ucak", "type": "UCUS_ARACI", "desc": "ikinci varyant"},
    {"h": "x", "file": "book-a", "name": "Phugoid", "type": "DINAMIK_MOD", "desc": "uzun periyot modu"},
    {"h": "x", "file": "book-b", "name": "Phugoid modu", "type": "DINAMIK_MOD", "desc": "phugoid modu"},
    {"h": "x", "file": "book-c", "name": "Sayfasız", "type": "OLCU_BIRIM", "desc": "sayfası yok"},
]


def e(fr, to, book, ev="kanıt"):
    return json.dumps({"h": "x", "file": book, "from": fr, "to": to, "type": "TIP", "evidence": ev},
                      ensure_ascii=False)


EDGES_LINES = [
    e("Uçak", "Phugoid", "book-a"),          # 0 -> book-a s.174 (10)
    "",                                        # 1 boş fiziksel satır
    e("ucak", "Phugoid modu", "book-b"),     # 2 -> book-b s.12 (9)
    e("Uçak", "Uçak", "book-a"),             # 3 self-loop -> book-a s.174 (8) tek oy
    e("Phugoid", "Sayfasız", "book-c"),      # 4 -> eşleşmeyen kenar (sayfa yok)
    e("Phugoid", "Rüzgar", "book-a"),        # 5 -> book-a s.50 (7)
    e("Uçak", "Phugoid", "book-b"),          # 6 -> book-b s.7 (7)
]
EDGE_PAGES = (
    "edge_idx\tbook\tpage\tmatch_len\n"
    "0\tbook-a\t174\t10\n"
    "2\tbook-b\t12\t9\n"
    "3\tbook-a\t174\t8\n"
    "4\tbook-c\t\t0\n"
    "5\tbook-a\t50\t7\n"
    "6\tbook-b\t7\t7\n"
)

EXPECTED_ROWS = [
    "Phugoid\tDINAMIK_MOD\tbook-a:s.174,book-a:s.50,book-b:s.7",
    "Phugoid modu\tDINAMIK_MOD\tbook-b:s.12",
    "Rüzgar\t?\tbook-a:s.50",
    "Uçak\tUCUS_ARACI\tbook-a:s.174,book-b:s.12,book-b:s.7",
]


class TestLoadEdgePages(unittest.TestCase):
    def test_parse_only_paged_rows(self):
        tmp = Path(tempfile.mkdtemp(prefix="kovan_ep_"))
        try:
            p = tmp / "edge_pages.tsv"
            p.write_text(EDGE_PAGES + "bozuk satir\n7\tbook-a\t0\t5\n8\tbook-a\tabc\t5\n"
                         "9\tbook-x\t33\n", encoding="utf-8", newline="\n")
            ep = KS.load_edge_pages(p)
            self.assertEqual(ep, {0: ("book-a", 174, 10), 2: ("book-b", 12, 9), 3: ("book-a", 174, 8),
                                  5: ("book-a", 50, 7), 6: ("book-b", 7, 7), 9: ("book-x", 33, 0)})
            with self.assertRaises(FileNotFoundError):
                KS.load_edge_pages(tmp / "yok.tsv")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestBuildCardPages(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_ks_"))
        self.space = self.tmp / "space"
        logs = self.space / "outputs" / "logs"
        logs.mkdir(parents=True)
        (self.space / "index").mkdir(parents=True)
        (logs / "graph_entities_clean.jsonl").write_text(
            "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in ENTS), encoding="utf-8", newline="\n")
        (logs / "graph_edges_clean.jsonl").write_text("\n".join(EDGES_LINES) + "\n", encoding="utf-8", newline="\n")
        (self.space / "index" / "edge_pages.tsv").write_text(EDGE_PAGES, encoding="utf-8", newline="\n")
        self.out = self.space / "index" / "fact_cards" / "cards.pages.tsv"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_build_tsv_rows_and_stats(self):
        st = KS.build_card_pages(self.space)
        self.assertTrue(self.out.is_file())
        rows = self.out.read_text(encoding="utf-8").splitlines()
        self.assertEqual(rows[0], "name\ttype\tpages")
        self.assertEqual(rows[1:], EXPECTED_ROWS)
        # istatistikler
        self.assertEqual(st["edges"], 6)            # boş satır (1) kenar değil; 6 geçerli kenar
        self.assertEqual(st["paged_edges"], 5)      # yalnız sayfası > 0 olan edge_pages satırı
        self.assertEqual(st["entities"], 5)         # 4 entity anahtarı + kenardan Rüzgar
        self.assertEqual(st["rows"], 4)             # Sayfasız satır almaz
        self.assertEqual(st["pairs"], 8)
        self.assertEqual(st["pairs_hist"], {1: 2, 3: 2})
        self.assertEqual(st["cards_total"], 0)      # cards.jsonl yok

    def test_frequency_order_selfloop_single_vote_and_fold_merge(self):
        KS.build_card_pages(self.space)
        by_name = {}
        for ln in self.out.read_text(encoding="utf-8").splitlines()[1:]:
            nm, typ, pages = ln.split("\t")
            by_name[nm] = (typ, pages.split(","))
        # Ucak/Uçak tek satırda (fold); görünen ad diakritikli varyant
        self.assertIn("Uçak", by_name)
        self.assertNotIn("Ucak", by_name)
        # self-loop (edge 3) tek oy: (book-a,174) toplam 2 (edge 0 + edge 3), ilk sırada
        self.assertEqual(by_name["Uçak"][1][0], "book-a:s.174")
        self.assertEqual(by_name["Uçak"][1][1], "book-b:s.12")
        # eşit oyda match_len yüksek önce: book-b:s.12 (9) > book-b:s.7 (7)
        self.assertEqual(by_name["Uçak"][1][2], "book-b:s.7")
        # Sayfasız hiç satır almaz
        self.assertNotIn("Sayfasız", by_name)
        # Phugoid: eşit oy (1) → match_len 10, 7, 7; son ikisinde kitap adı (book-a < book-b)
        self.assertEqual(by_name["Phugoid"][1], ["book-a:s.174", "book-a:s.50", "book-b:s.7"])

    def test_max_pairs_and_max_chars(self):
        st = KS.build_card_pages(self.space, max_pairs=2)
        self.assertEqual(st["max_pairs"], 2)
        for ln in self.out.read_text(encoding="utf-8").splitlines()[1:]:
            _nm, _typ, pages = ln.split("\t")
            self.assertLessEqual(len(pages.split(",")), 2)

        st2 = KS.build_card_pages(self.space, max_pairs=6, max_chars=30)
        self.assertEqual(st2["max_chars"], 30)
        by_name = {}
        for ln in self.out.read_text(encoding="utf-8").splitlines()[1:]:
            nm, _typ, pages = ln.split("\t")
            self.assertLessEqual(len(pages), 30, nm)        # toplam uzunluk sınırı
            self.assertGreaterEqual(len(pages), 1)
            by_name[nm] = pages
        self.assertEqual(by_name["Uçak"], "book-a:s.174,book-b:s.12")

    def test_idempotent_bytes(self):
        KS.build_card_pages(self.space)
        b1 = self.out.read_bytes()
        KS.build_card_pages(self.space)
        self.assertEqual(self.out.read_bytes(), b1)

    def test_card_coverage_stats(self):
        fc = self.space / "index" / "fact_cards"
        fc.mkdir(parents=True, exist_ok=True)
        cards = [
            {"name": "Phugoid", "type": "DINAMIK_MOD", "text": "t", "books": "b", "deg": 1},
            {"name": "Uçak", "type": "UCUS_ARACI", "text": "t", "books": "b", "deg": 1},
            {"name": "Sayfasız", "type": "OLCU_BIRIM", "text": "t", "books": "b", "deg": 0},
            {"name": "Olmayan", "type": "X", "text": "t", "books": "b", "deg": 0},
        ]
        (fc / "cards.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cards),
                                        encoding="utf-8", newline="\n")
        st = KS.build_card_pages(self.space)
        self.assertEqual(st["cards_total"], 4)
        self.assertEqual(st["cards_with_pages"], 2)

    def test_custom_paths(self):
        edges = self.tmp / "edges.jsonl"
        edges.write_text("\n".join(EDGES_LINES) + "\n", encoding="utf-8", newline="\n")
        ep = self.tmp / "ep.tsv"
        ep.write_text(EDGE_PAGES, encoding="utf-8", newline="\n")
        out = self.tmp / "custom" / "pages.tsv"
        st = KS.build_card_pages(self.space, edges_path=edges, edge_pages_path=ep, out_path=out)
        self.assertTrue(out.is_file())
        self.assertEqual(st["rows"], 4)
        self.assertEqual(out.read_text(encoding="utf-8").splitlines()[1:], EXPECTED_ROWS)

    def test_missing_inputs_raise(self):
        (self.space / "index" / "edge_pages.tsv").unlink()
        with self.assertRaises(FileNotFoundError):
            KS.build_card_pages(self.space)
        (self.space / "index" / "edge_pages.tsv").write_text(EDGE_PAGES, encoding="utf-8", newline="\n")
        (self.space / "outputs" / "logs" / "graph_edges_clean.jsonl").unlink()
        with self.assertRaises(FileNotFoundError):
            KS.build_card_pages(self.space)

    def test_cli_main_and_errors(self):
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            rc = KS.main([str(self.space)])
        self.assertEqual(rc, 0, err.getvalue())
        out = buf.getvalue()
        self.assertIn("sayfası bulunan ad (satır): 4", out)
        self.assertIn("yazıldı: index/fact_cards/cards.pages.tsv", out)
        self.assertTrue(self.out.is_file())
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(KS.main([str(self.tmp / "yok")]), 2)
        (self.space / "index" / "edge_pages.tsv").unlink()
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(KS.main([str(self.space)]), 1)


class TestExploreCardPages(unittest.TestCase):
    """space_explore.py card: cards.pages.tsv varsa sayfa önerisi; yoksa eski çıktı birebir."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_card_explore_"))
        self.space = self.tmp / "space"
        fc = self.space / "index" / "fact_cards"
        fc.mkdir(parents=True)
        self.cards = [
            {"name": "Phugoid", "type": "DINAMIK_MOD",
             "text": "Phugoid (DINAMIK_MOD). Uzun dönem boyunasal uçuş dinamiği modu.",
             "books": "flight-dynamics-principles", "deg": 20},
            {"name": "Phugoid modu", "type": "DINAMIK_MOD",
             "text": "Phugoid modu (DINAMIK_MOD). Düşük frekanslı, hafif sönümlü uzun periyot modu.",
             "books": "flight-dynamics-principles", "deg": 78},
            {"name": "Uçak", "type": "UCUS_ARACI",
             "text": "Uçak (UCUS_ARACI). Uçuş dinamiği incelenen hava aracı.",
             "books": "flight-dynamics-principles", "deg": 342},
            {"name": "Sayfasız", "type": "OLCU_BIRIM",
             "text": "Sayfasız (OLCU_BIRIM). Kısa açıklama.", "books": "book-x", "deg": 0},
        ]
        (fc / "cards.jsonl").write_text(
            "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in self.cards), encoding="utf-8", newline="\n")
        self.pages_path = fc / "cards.pages.tsv"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run(self, *args):
        return subprocess.run(
            [PY, str(SCRIPTS / "space_explore.py"), str(self.space)] + list(args),
            env=clean_env(), cwd=str(RUNTIME), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=60)

    def _write_pages(self):
        self.pages_path.write_text(
            "name\ttype\tpages\n"
            "Phugoid\tDINAMIK_MOD\tflight-dynamics-principles:s.174,flight-dynamics-principles:s.180,other-book:s.12\n"
            "Uçak\tUCUS_ARACI\tflight-dynamics-principles:s.20\n", encoding="utf-8", newline="\n")

    def _headers(self, stdout):
        return [ln for ln in stdout.splitlines() if len(ln) > 2 and ln[0] == "[" and ln[1].isdigit()]

    def _norm(self, stdout):
        return re.sub(r"\d+\.\d+ sn\)", "X sn)", stdout)

    def test_without_pages_old_output_exact(self):
        r = self._run("card", "Phugoid")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout
        self.assertIn('"Phugoid" → 2 kart (en iyi 2 gösteriliyor;', out)
        self.assertIn("[1] Phugoid · DINAMIK_MOD · deg 20 · flight-dynamics-principles", out)
        self.assertIn("[2] Phugoid modu · DINAMIK_MOD · deg 78 · flight-dynamics-principles", out)
        self.assertIn("    Phugoid (DINAMIK_MOD). Uzun dönem boyunasal uçuş dinamiği modu.", out)
        self.assertNotIn("sayfa: ", out)
        self.assertIn("not: kartlarda sayfa referansı yoktur (kitap adı var); sayfa için search → read <kitap> <sayfa>.", out)
        self.assertRegex(out.rstrip().splitlines()[-1], r"^\[~\d+ token\]$")

    def test_with_pages_shows_line_under_matching_card_and_keeps_ranking(self):
        r0 = self._run("card", "Phugoid")
        self._write_pages()
        r = self._run("card", "Phugoid")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout
        # arama/siralama ayni: basliklar birebir ayni
        self.assertEqual(self._headers(r0.stdout), self._headers(out))
        self.assertEqual(len(self._headers(out)), 2)
        lines = out.splitlines()
        # [1] Phugoid: metninden sonra sayfa satiri; kitap sirasi korunur, tek kitapta sayfalar virgullee
        i1 = next(i for i, ln in enumerate(lines) if ln.startswith("[1] Phugoid ·"))
        self.assertTrue(lines[i1 + 1].startswith("    Phugoid (DINAMIK_MOD)."))
        self.assertEqual(lines[i1 + 2],
                         "    sayfa: flight-dynamics-principles s.174, s.180 · other-book s.12")
        # [2] Phugoid modu icin sayfa girdisi yok → sayfa satiri yok, hemen sonra not gelir
        i2 = next(i for i, ln in enumerate(lines) if ln.startswith("[2] Phugoid modu"))
        self.assertTrue(lines[i2 + 1].startswith("    Phugoid modu (DINAMIK_MOD)."))
        self.assertTrue(lines[i2 + 2].startswith("not: sayfa önerileri"))
        self.assertEqual(out.count("    sayfa: "), 1)
        self.assertNotIn("kartlarda sayfa referansı yoktur", out)
        # dosya silinince eski cikti birebir geri doner (yalniz sure farki normalize edilir)
        self.pages_path.unlink()
        r2 = self._run("card", "Phugoid")
        self.assertEqual(self._norm(r2.stdout), self._norm(r0.stdout))

    def test_fold_lookup_for_card_name(self):
        self._write_pages()
        r = self._run("card", "ucak")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("[1] Uçak · UCUS_ARACI · deg 342", r.stdout)
        self.assertIn("    sayfa: flight-dynamics-principles s.20", r.stdout)
        # sayfası olmayan kartta sayfa satiri yok ama not yeni (dosya var)
        r2 = self._run("card", "Sayfasız")
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertIn("[1] Sayfasız · OLCU_BIRIM · deg 0", r2.stdout)
        self.assertNotIn("    sayfa: ", r2.stdout)
        self.assertIn("not: sayfa önerileri", r2.stdout)

    def test_max_tokens_budget_preserved(self):
        self._write_pages()
        r = self._run("card", "Phugoid", "--max-tokens", "90")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("kırpıldı", r.stdout)
        body = r.stdout.split("\n[~")[0]
        self.assertLessEqual(len(body), 90 * 4)
        self.assertRegex(r.stdout.rstrip().splitlines()[-1], r"^\[~\d+ token\]$")
        # 600 token: sayfa satiri sigar, govde siniri asilmaz
        r2 = self._run("card", "Phugoid", "--max-tokens", "600")
        self.assertEqual(r2.returncode, 0, r2.stderr)
        body2 = r2.stdout.split("\n[~")[0]
        self.assertLessEqual(len(body2), 600 * 4)
        self.assertIn("    sayfa: flight-dynamics-principles s.174, s.180 · other-book s.12", r2.stdout)

    def test_unit_load_and_format(self):
        self.assertEqual(SE.load_card_pages(self.space), {})
        self._write_pages()
        self.assertEqual(SE.load_card_pages(self.space), {
            "phugoid": [("flight-dynamics-principles", 174), ("flight-dynamics-principles", 180), ("other-book", 12)],
            "ucak": [("flight-dynamics-principles", 20)],
        })
        self.assertEqual(SE.format_card_pages([("book-a", 5), ("book-a", 7), ("book-b", 3)]),
                         "sayfa: book-a s.5, s.7 · book-b s.3")
        s = SE.format_card_pages([("cok-uzun-kitap-adi", 123), ("ikinci-uzun-kitap", 456)], max_len=24)
        self.assertTrue(s.startswith("sayfa: "))
        self.assertLessEqual(len(s), 24 + len("sayfa: "))
        self.assertTrue(s.endswith("…"))


if __name__ == "__main__":
    unittest.main()

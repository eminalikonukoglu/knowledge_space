# -*- coding: utf-8 -*-
"""KOVAN - space_pack.py v2 testleri (manifest kovan-space/2, kind/sembol/tablo/slayt/repo, space_map, SPACE_GUIDE).

Torch/model/GPU/ağ GEREKTİRMEZ; sentetik geçici space'lerle çalışır.
Koşu (runtime kökünden):
  python -m unittest discover -s tests -p "test_pack_v2.py" -v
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
TEMPLATE = RUNTIME / "templates" / "SPACE_GUIDE.template.md"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import space_pack as SP  # noqa: E402
import lexical_indeks as LEX  # noqa: E402

HAS_FTS5 = LEX.fts5_destekli()
PLACEHOLDER_RE = re.compile(r"\{\{(\w+)\}\}")


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def jl(rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def run_pack(space: Path, *args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        rc = SP.main([str(space), *[str(a) for a in args]])
    return rc, buf.getvalue()


def norm_generated(text: str) -> str:
    """generated_at dışındaki içerik idempotent mi diye karşılaştırmak için zaman damgasını siler."""
    text = re.sub(r'"generated_at": "[^"]*"', '"generated_at": "<T>"', text)
    text = re.sub(r"üretim [0-9T:\-]+", "üretim <T>", text)
    text = re.sub(r"paket: [0-9T:\-]+", "paket: <T>", text)
    return text


def build_full(root: Path):
    """Sentetik space: düz kitap + xlsx + py + repo + pptx + bozuk _meta.json + yeni indeksler."""
    write(root / "config.yaml", "slug: deneme\nkolon: x\ntitle: \"Deneme Uzayı\"\n")

    # 1) düz kitap (PDF benzeri; _meta.json yok → kind "book")
    write(root / "cleaned" / "kitap-a" / "kitap-a.md",
          "# Kitap A\n\n<!-- s.1 -->\n## Giriş\nPhugoid modu.\n\n<!-- s.2 -->\n## Kontrol\nGövde.\n")
    write(root / "sources" / "raw" / "kitap-a.pdf", "%PDF-1.4 sentetik\n")

    # 2) xlsx (_meta.json'lu)
    write(root / "cleaned" / "tablo-x" / "tablo-x.md",
          "<!-- s.1 -->\n## Sayfa 1: Özet\n\n| satır | A | B |\n|---|---|---|\n| 1 | x | y |\n\n"
          "<!-- s.2 -->\n## Sayfa 2: Formüller\n\n| satır | A | B |\n|---|---|---|\n| 2 | =A1*2 | 4 |\n")
    write(root / "cleaned" / "tablo-x" / "_meta.json", json.dumps({
        "kind": "xlsx", "redacted": 0,
        "sheets": [
            {"no": 1, "name": "Özet", "pages": [1], "range": "A1:B2", "rows": 2, "cols": 2, "formulas": 0, "hidden": False},
            {"no": 2, "name": "Formüller", "pages": [2], "range": "A1:B3", "rows": 3, "cols": 2, "formulas": 1, "hidden": False},
        ],
    }, ensure_ascii=False))
    write(root / "sources" / "raw" / "tablo-x.xlsx", "PK-sentetik")

    # 3) py (_meta.json + symbols.jsonl)
    write(root / "cleaned" / "kod-y" / "kod-y.md",
          "<!-- s.1 -->\n## modül kod_y\n\n```python\nimport os\n```\n\n<!-- s.2 -->\n## def slugify (L3-L6)\n")
    write(root / "cleaned" / "kod-y" / "_meta.json", json.dumps({"kind": "py", "symbols": 2, "lines": 40, "lang": "py"}))
    write(root / "cleaned" / "kod-y" / "symbols.jsonl", jl([
        {"no": 1, "name": "slugify", "type": "def", "line_start": 3, "line_end": 6},
        {"no": 2, "name": "Sinif", "type": "class", "line_start": 8, "line_end": 30},
    ]))
    write(root / "sources" / "raw" / "kod-y.py", "def slugify():\n    return 'x'\n")

    # 4) repo (_meta.json + symbols.jsonl + sources/repos/<slug>/)
    write(root / "cleaned" / "repo-z" / "repo-z.md",
          "# repo-z\n\n<!-- s.1 -->\n## scripts/a.py\n\n<!-- s.2 -->\n## def main (L1-L5)\n")
    write(root / "cleaned" / "repo-z" / "_meta.json",
          json.dumps({"kind": "repo", "files": 3, "langs": {"py": 3}, "loc": 120, "symbols": 4}))
    write(root / "cleaned" / "repo-z" / "symbols.jsonl",
          jl([{"no": i, "path": "scripts/a.py", "name": f"s{i}"} for i in range(1, 5)]))
    write(root / "sources" / "repos" / "repo-z" / "README.md", "# repo-z\n")

    # 5) pptx (_meta.json.slides)
    write(root / "cleaned" / "sunum-s" / "sunum-s.md",
          "<!-- s.1 -->\n## Slayt 1: Giriş\n- madde\n\n**Notlar:** konuşma notu\n\n"
          "<!-- s.2 -->\n## Slayt 2: Sonuç\n- özet\n")
    write(root / "cleaned" / "sunum-s" / "_meta.json", json.dumps({
        "kind": "pptx", "redacted": 0,
        "slides": [
            {"no": 1, "title": "Giriş", "pages": [1], "bullets": 1, "has_notes": True, "notes_chars": 12, "images": 0, "tables": 0},
            {"no": 2, "title": "Sonuç", "pages": [2], "bullets": 1, "has_notes": False, "notes_chars": 0, "images": 0, "tables": 0},
        ],
    }, ensure_ascii=False))

    # 6) bozuk _meta.json → çökmemeli, "book" sayılmalı + uyarı
    write(root / "cleaned" / "bozuk-b" / "bozuk-b.md", "<!-- s.1 -->\n# Bozuk\nmetin\n")
    write(root / "cleaned" / "bozuk-b" / "_meta.json", "{bu bir json degil")

    # vektör meta satırları
    write(root / "index" / "vector" / "_all.meta.jsonl", jl([
        {"book": "kitap-a", "p0": 1, "p1": 1, "text": "Phugoid modu " * 20},
        {"book": "kitap-a", "p0": 2, "p1": 2, "text": "Gövde " * 20},
        {"book": "tablo-x", "p0": 1, "p1": 1, "text": "| satır | A | B |\n|---|---|---|\n| 1 | x | y |"},
        {"book": "kod-y", "p0": 1, "p1": 2, "text": "import os ..."},
        {"book": "repo-z", "p0": 1, "p1": 2, "text": "# repo-z ..."},
        {"book": "sunum-s", "p0": 1, "p1": 2, "text": "Slayt 1 ..."},
        {"book": "bozuk-b", "p0": 1, "p1": 1, "text": "Bozuk metin"},
    ]))

    # yeni indeks dosyaları
    write(root / "index" / "symbols.tsv", "\n".join([
        "book\tpath\tname\ttype\tcontainer\tline_start\tline_end\tsig\tdoc90\tno",
        "kod-y\t\tslugify\tdef\t\t3\t6\tslugify(s)\tmetni sadeleştirir\t1",
        "repo-z\tscripts/a.py\tmain\tdef\t\t1\t5\tmain()\tgiriş noktası\t2",
        "repo-z\tscripts/a.py\tyardimci\tdef\tmain\t8\t12\tyardimci(x)\tyardım\t3",
        "repo-z\tscripts/a.py\tSinif\tclass\t\t15\t40\tclass Sinif\tsınıf\t4",
    ]) + "\n")
    write(root / "index" / "tables" / "tables.jsonl", jl([
        {"table_id": "tablo-x:1", "book": "tablo-x", "kind": "xlsx", "sheet": "Özet", "pages": [1], "range": "A1:B2",
         "headers": ["A", "B"], "n_rows": 2, "n_cols": 2, "formulas": 0, "md_offset": 0},
        {"table_id": "tablo-x:2", "book": "tablo-x", "kind": "xlsx", "sheet": "Formüller", "pages": [2], "range": "A1:B3",
         "headers": ["A", "B"], "n_rows": 3, "n_cols": 2, "formulas": 1, "md_offset": 60},
    ]))
    write(root / "index" / "slides.jsonl", jl([
        {"book": "sunum-s", "slide_no": 1, "pages": [1], "title": "Giriş", "bullets": 1, "notes_chars": 12, "images": 0, "tables": 0},
        {"book": "sunum-s", "slide_no": 2, "pages": [2], "title": "Sonuç", "bullets": 1, "notes_chars": 0, "images": 0, "tables": 0},
    ]))
    write(root / "index" / "repos" / "repo-z.json",
          json.dumps({"slug": "repo-z", "langs": {"py": 3}, "loc": 120, "n_files": 3}, ensure_ascii=False))
    write(root / "index" / "repo_map.md", "# Repo haritası\n\n## repo-z\n- 3 dosya, 120 satır\n")
    write(root / "index" / "files.tsv",
          "path\tlang\tloc\tsha256\tkind\tconverted\n"
          "scripts/a.py\tpy\t20\tabc\tcode\ttrue\n"
          "scripts/b.py\tpy\t40\tdef\tcode\ttrue\n"
          "scripts/c.py\tpy\t60\tghi\tcode\ttrue\n")

    # graf + kartlar
    write(root / "outputs" / "logs" / "graph_entities_clean.jsonl", jl([
        {"h": "x", "file": "kitap-a", "name": "Phugoid", "type": "DINAMIK_MOD", "desc": "uzun periyot modu"},
        {"h": "x", "file": "kitap-a", "name": "Uçak", "type": "UCUS_ARACI", "desc": "hava aracı"},
        {"h": "x", "file": "bozuk-b", "name": "Kontrol", "type": "KAVRAM", "desc": "denetim"},
    ]))
    write(root / "outputs" / "logs" / "graph_edges_clean.jsonl", jl([
        {"h": "x", "file": "kitap-a", "from": "Uçak", "to": "Phugoid", "type": "ILISKI", "evidence": "kanıt"},
        {"h": "x", "file": "bozuk-b", "from": "Kontrol", "to": "Uçak", "type": "ILISKI", "evidence": "kanıt2"},
    ]))
    write(root / "index" / "fact_cards" / "cards.jsonl", jl([
        {"name": "Phugoid", "type": "DINAMIK_MOD", "text": "kart 1", "books": ["kitap-a"], "deg": 1},
        {"name": "Uçak", "type": "UCUS_ARACI", "text": "kart 2", "books": ["kitap-a"], "deg": 1},
    ]))


class PackV2Tam(unittest.TestCase):
    """Tam sentetik space: manifest v2, space_map, SPACE_GUIDE, README."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_pack_v2_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        build_full(self.tmp)
        self.rc, self.out = run_pack(self.tmp)
        self.assertEqual(self.rc, 0, self.out)
        self.manifest = json.loads((self.tmp / "manifest.json").read_text(encoding="utf-8"))
        self.smap = json.loads((self.tmp / "index" / "space_map.json").read_text(encoding="utf-8"))
        self.guide = (self.tmp / "SPACE_GUIDE.md").read_text(encoding="utf-8")
        self.readme = (self.tmp / "README.md").read_text(encoding="utf-8")
        self.books = {b["slug"]: b for b in self.manifest["books"]}

    def test_manifest_v2_kimlik_ve_sayilar(self):
        m = self.manifest
        self.assertEqual(m["format_version"], "kovan-space/2")
        self.assertEqual(SP.FORMAT_VERSION, "kovan-space/2")
        self.assertEqual(m["slug"], "deneme")
        self.assertEqual(m["title"], "Deneme Uzayı")
        c = m["counts"]
        self.assertEqual(c["books"], 6)
        self.assertEqual(c["chunks"], 7)
        self.assertEqual(c["entities"], 3)
        self.assertEqual(c["relations"], 2)
        self.assertEqual(c["cards"], 2)
        self.assertEqual(c["symbols"], 4)       # index/symbols.tsv veri satırı (başlık hariç)
        self.assertEqual(c["tables"], 2)
        self.assertEqual(c["slides"], 2)
        self.assertEqual(c["repos"], 1)
        self.assertEqual(c["code_files"], 4)    # py 1 + repo 3
        self.assertEqual(c["code_lines"], 160)  # py 40 + repo 120
        self.assertEqual(m["kinds"], {"book": 2, "pptx": 1, "py": 1, "repo": 1, "xlsx": 1})
        # local_counts: paylaşım filtresi dahil yerel petek sayımları (burada filtre yok → counts ile aynı)
        lc = m["local_counts"]
        self.assertEqual(set(lc), {"books", "chunks", "entities", "relations", "cards", "lexical_chunks"})
        self.assertEqual(lc["books"], 6)
        self.assertEqual(lc["chunks"], 7)
        self.assertEqual(lc["entities"], 3)
        self.assertEqual(lc["relations"], 2)
        self.assertEqual(lc["cards"], 2)
        self.assertEqual(lc["lexical_chunks"], 7 if HAS_FTS5 else None)

    def test_books_yeni_alanlar(self):
        b = self.books
        self.assertEqual(sorted(b), ["bozuk-b", "kitap-a", "kod-y", "repo-z", "sunum-s", "tablo-x"])
        # düz kitap: _meta.json yok → book
        ka = b["kitap-a"]
        self.assertEqual(ka["kind"], "book")
        self.assertEqual((ka["chunks"], ka["pages"], ka["entities"]), (2, 2, 2))
        self.assertTrue(ka["has_raw_pdf"])
        self.assertTrue(ka["has_raw"])
        self.assertGreater(ka["md_bytes"], 0)
        for k in ("symbols", "sheets", "slides"):
            self.assertEqual(ka[k], 0)
        # xlsx
        tx = b["tablo-x"]
        self.assertEqual(tx["kind"], "xlsx")
        self.assertEqual(tx["sheets"], 2)
        self.assertTrue(tx["has_raw"])          # sources/raw/tablo-x.xlsx
        self.assertFalse(tx["has_raw_pdf"])
        self.assertEqual((tx["symbols"], tx["slides"]), (0, 0))
        # py
        ky = b["kod-y"]
        self.assertEqual(ky["kind"], "py")
        self.assertEqual(ky["symbols"], 2)       # meta.symbols
        self.assertTrue(ky["has_raw"])          # sources/raw/kod-y.py
        self.assertFalse(ky["has_raw_pdf"])
        self.assertEqual((ky["sheets"], ky["slides"]), (0, 0))
        # repo
        rz = b["repo-z"]
        self.assertEqual(rz["kind"], "repo")
        self.assertEqual(rz["symbols"], 4)       # meta.symbols
        self.assertTrue(rz["has_raw"])          # sources/repos/repo-z/
        self.assertFalse(rz["has_raw_pdf"])
        # pptx
        ss = b["sunum-s"]
        self.assertEqual(ss["kind"], "pptx")
        self.assertEqual(ss["slides"], 2)
        self.assertEqual(ss["sheets"], 0)
        self.assertFalse(ss["has_raw"])
        self.assertFalse(ss["has_raw_pdf"])
        # bozuk _meta.json → book + uyarı
        bb = b["bozuk-b"]
        self.assertEqual(bb["kind"], "book")
        self.assertEqual(bb["symbols"], 0)
        self.assertFalse(bb["has_raw_pdf"])
        self.assertTrue(any("bozuk/okunamayan _meta.json" in n and "bozuk-b" in n for n in self.manifest["notes"]))
        self.assertIn("uyarı:", self.out)

    def test_manifest_layers(self):
        L = self.manifest["layers"]
        # v1 anahtarları korunur (düz metin)
        self.assertEqual(L["vector"], "index/vector/_all.*")
        self.assertEqual(L["graph"], "outputs/logs/graph_*_clean.jsonl")
        self.assertEqual(L["cards"], "index/fact_cards/cards.*")
        self.assertIsInstance(L["metin"], str)
        for name in ("metin", "vector", "graph", "cards", "symbols", "tables", "slides", "repo_map", "package"):
            self.assertIn(name, L)
        for name in ("symbols", "tables", "slides", "repo_map"):
            self.assertEqual(set(L[name]) >= {"path", "exists", "size", "count"}, True, name)
        self.assertEqual(L["symbols"]["path"], "index/symbols.tsv")
        self.assertTrue(L["symbols"]["exists"])
        self.assertEqual(L["symbols"]["count"], 4)
        self.assertGreater(L["symbols"]["size"], 0)
        self.assertEqual((L["tables"]["path"], L["tables"]["exists"], L["tables"]["count"]),
                         ("index/tables/tables.jsonl", True, 2))
        self.assertEqual((L["slides"]["path"], L["slides"]["exists"], L["slides"]["count"]),
                         ("index/slides.jsonl", True, 2))
        self.assertTrue(L["repo_map"]["exists"])
        self.assertEqual(L["repo_map"]["count"], 1)
        self.assertGreater(L["repo_map"]["size"], 0)
        for f in ("manifest.json", "SPACE_GUIDE.md", "README.md", "index/space_map.json",
                  "index/toc.jsonl", "index/entity_index.tsv"):
            self.assertIn(f, L["package"]["files"])

    def test_notlar(self):
        notes = self.manifest["notes"]
        text = "\n".join(notes)
        self.assertTrue(any("paket v2" in n for n in notes))
        self.assertTrue(any("metin: tam chunk" in n for n in notes))
        for eski in ("toc:", "sources/raw:", "fact_cards:", "entity_index.tsv:", "Gezinme:"):
            self.assertIn(eski, text)
        self.assertIn("sources/raw: 1 PDF", text)
        self.assertIn("tür dağılımı: book 2", text)
        self.assertTrue(any("yeni katmanlar: sembol 4" in n for n in notes))
        # yerel indeks notu (tüm eserler sayımı + kapsam)
        self.assertTrue(any(
            "yerel indeks (tüm eserler): 6 eser, 7 chunk, 3 varlık, 2 ilişki, 2 kart — "
            "manifest 'counts' kapsam (tum) sayımlarıdır (6 eser/7 chunk)." in n for n in notes), notes)
        # D28/S-3: varsayılan kapsam tum — not + manifest.paylasim
        self.assertTrue(any(n.startswith("kapsam: tum") and "D27/D28" in n for n in notes), notes)
        self.assertFalse(any(n.startswith("paylaşım dışı:") for n in notes))
        self.assertFalse(any(n.startswith("paylaşım filtresi") for n in notes))

    def test_varsayilan_kapsam_tum_paylasim_blogu(self):
        """D28/S-3: varsayılan kapsam tum — manifest.paylasim tum alanları (kimlikler.json yokken de)."""
        psh = self.manifest["paylasim"]
        self.assertEqual(psh["kapsam"], "tum")
        self.assertEqual(psh["kapsamdaki_eser"], 6)
        self.assertEqual(psh["paylasilabilir_eser"], 6)
        self.assertEqual(psh["disarida"], 0)
        self.assertEqual(psh["disarida_neden"], {})
        self.assertIn("tasinabilir_paket.py --kapsam tum", psh["not"])
        self.assertIn("ham petek klasörünü paylaşmayın", psh["not"])
        self.assertEqual(SP.PAYLASIM_KAPSAM, "tum")
        self.assertEqual(SP.kimlik_haric_sluglar(self.tmp), set())

    def test_space_map_v2(self):
        sm = self.smap
        self.assertEqual(sm["format_version"], "kovan-space/2")
        self.assertEqual(sm["counts"], self.manifest["counts"])
        self.assertEqual(sm["kinds"], self.manifest["kinds"])
        for cmd in ("table", "slide", "symbol", "def", "repo", "read", "search", "card", "entity", "stats"):
            self.assertIn(cmd, sm["komutlar"])
            self.assertIn(cmd, sm["komut_kullanim"])
        for name in ("metin", "vector", "graph", "cards", "symbols", "tables", "slides", "repo_map", "package"):
            self.assertIn(name, sm["layers"])
        self.assertTrue(sm["layers"]["symbols"]["exists"])
        self.assertEqual(sm["layers"]["symbols"]["count"], 4)
        self.assertEqual(sm["layers"]["tables"]["count"], 2)
        self.assertEqual(sm["layers"]["slides"]["count"], 2)
        self.assertEqual(sm["layers"]["repo_map"]["count"], 1)
        self.assertIn("command", sm["layers"]["symbols"])
        sb = {b["slug"]: b for b in sm["books"]}
        for k in ("kind", "symbols", "sheets", "slides", "has_raw", "has_raw_pdf"):
            self.assertIn(k, sb["tablo-x"])
        self.assertEqual(sb["tablo-x"]["kind"], "xlsx")
        self.assertEqual(sb["tablo-x"]["sheets"], 2)
        self.assertEqual(sb["sunum-s"]["slides"], 2)
        self.assertEqual(sb["kod-y"]["symbols"], 2)
        self.assertEqual(sb["repo-z"]["symbols"], 4)
        self.assertTrue(sm["top_symbol_files"])
        top = sm["top_symbol_files"][0]
        self.assertEqual((top["book"], top["path"], top["symbols"]), ("repo-z", "scripts/a.py", 3))
        self.assertTrue(sm["notes"])
        self.assertIn("--max-tokens", " ".join(sm["notes"]))
        self.assertIn("[" + "K: kitap, s.Formuller!C2]", " ".join(sm["notes"]))
        # C2: read --parca N ipucu (komut kullanımı + notlar + tips)
        self.assertIn("--parca N", sm["komut_kullanim"]["read"])
        self.assertIn("--parca N", " ".join(sm["notes"]))
        self.assertIn("--parca N", " ".join(sm["tips"]))
        self.assertIn("read <kitap> <sayfa> [--parca N]", sm["explore"]["commands"])
        # boyut hedefi < 200 KB
        size = (self.tmp / "index" / "space_map.json").stat().st_size
        self.assertLess(size, 200 * 1024)
        # eski anahtarlar korunur
        for k in ("explore", "toc", "entity_index", "top_entities", "tips", "sizes_mb"):
            self.assertIn(k, sm)

    def test_space_guide_yeni_komutlar_ve_atiflar(self):
        g = self.guide
        self.assertIn("kovan-space/2", g)
        self.assertNotIn("{{", g)
        for s in ("## Ne nerede?", "## GPU'suz keşif — `space_explore.py`", "## Atıf biçimi",
                  "## GPU'lu soru-cevap (opsiyonel)"):
            self.assertIn(s, g)
        for s in (
            "table <kitap> <sayfa|sheet> [--range A1:D10] [--formula]",
            "slide <deck> <no>",
            'symbol "<ad>"',
            'def "<ad>"',
            "repo <ad> [--tree|--symbols|--hot|--file <yol>]",
            "[K: kitap, s.174]",
            "[K: kitap, s.Formuller!C2]",
            "[K: sunum, slayt 4]",
            "[K: repo/scripts/x.py, L199-L293]",
            "tam metnini",
            "2400",
            "index/symbols.tsv",
            "index/tables/tables.jsonl",
            "index/slides.jsonl",
            "index/repo_map.md",
            "read <kitap> <sayfa> [--parca N]",
            "--parca N",
        ):
            self.assertIn(s, g)
        self.assertLess(len(g), 8000, f"SPACE_GUIDE çok uzun: {len(g)} kar")
        # sayılar yerleşmiş
        self.assertIn("6 eser", g)
        self.assertIn("book 2", g)

    def test_readme_v2(self):
        r = self.readme
        self.assertIn("kovan-space/2", r)
        self.assertNotIn("{{", r)
        for s in ("sembol", "tablo", "slayt", "repo", "index/symbols.tsv", "[K: kitap, s.Formuller!C2]"):
            self.assertIn(s, r)

    def test_sablon_ve_gomulu_kopya_tutarli(self):
        tpl = TEMPLATE.read_text(encoding="utf-8").strip()
        self.assertEqual(tpl, SP.FALLBACK_GUIDE_TEMPLATE.strip())
        names = set(PLACEHOLDER_RE.findall(tpl))
        self.assertTrue(names)
        # gösterilen guide'da hiçbir placeholder kalmadı (yukarıda kontrol edildi) + bilinen adlar
        for must in ("slug", "title", "format_version", "generated_at", "kinds", "symbols", "tables",
                     "slides", "repos", "code_files", "code_lines", "ex_book", "ex_page", "gpu_note"):
            self.assertIn(must, names)
        # bilinmeyen placeholder kalmaz: sentetik değerlerle render
        vals = {n: "X" for n in names}
        out = SP.render_template(tpl, vals)
        self.assertIsNone(PLACEHOLDER_RE.search(out))

    def test_idempotent(self):
        files = ["manifest.json", "index/space_map.json", "SPACE_GUIDE.md", "README.md",
                 "index/toc.jsonl", "index/entity_index.tsv"]
        before = {f: norm_generated((self.tmp / f).read_text(encoding="utf-8")) for f in files}
        rc, out = run_pack(self.tmp)
        self.assertEqual(rc, 0, out)
        for f in files:
            after = norm_generated((self.tmp / f).read_text(encoding="utf-8"))
            self.assertEqual(before[f], after, f"{f} ikinci koşuda değişti (generated_at hariç)")


class PackV1Uyumluluk(unittest.TestCase):
    """v1 space (yeni dosyalar/_meta.json yok) ve boş space: çökmemeli, yeni sayılar 0/boş."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_pack_v1_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_v1_dosyasiz_space_0_ve_bos(self):
        root = self.tmp / "eski"
        write(root / "cleaned" / "eski-kitap" / "eski-kitap.md", "<!-- s.1 -->\n# Eski Kitap\nmetin\n")
        write(root / "index" / "vector" / "_all.meta.jsonl",
              jl([{"book": "eski-kitap", "p0": 1, "p1": 1, "text": "eski metin"}]))
        write(root / "outputs" / "logs" / "graph_entities_clean.jsonl",
              jl([{"h": "x", "file": "eski-kitap", "name": "Kavram", "type": "TIP", "desc": "açıklama"}]))
        write(root / "outputs" / "logs" / "graph_edges_clean.jsonl", "")
        write(root / "index" / "fact_cards" / "cards.jsonl", "")
        rc, out = run_pack(root)
        self.assertEqual(rc, 0, out)
        m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m["format_version"], "kovan-space/2")
        c = m["counts"]
        self.assertEqual(c["books"], 1)
        self.assertEqual(c["chunks"], 1)
        for k in ("symbols", "tables", "slides", "repos", "code_files", "code_lines"):
            self.assertEqual(c[k], 0, k)
        self.assertEqual(m["kinds"], {"book": 1})
        lc = m["local_counts"]
        self.assertEqual(lc["books"], 1)
        self.assertEqual(lc["chunks"], 1)
        self.assertEqual(lc["entities"], 1)
        self.assertEqual(lc["relations"], 0)    # dosya var, boş
        self.assertEqual(lc["cards"], 0)
        self.assertEqual(lc["lexical_chunks"], 1 if HAS_FTS5 else None)
        b = m["books"][0]
        self.assertEqual(b["slug"], "eski-kitap")
        self.assertEqual(b["kind"], "book")
        self.assertFalse(b["has_raw"])
        self.assertFalse(b["has_raw_pdf"])
        for k in ("symbols", "sheets", "slides"):
            self.assertEqual(b[k], 0)
        L = m["layers"]
        for name in ("symbols", "tables", "slides", "repo_map"):
            self.assertFalse(L[name]["exists"], name)
            self.assertEqual(L[name]["count"], 0, name)
            self.assertEqual(L[name]["size"], 0, name)
        sm = json.loads((root / "index" / "space_map.json").read_text(encoding="utf-8"))
        self.assertEqual(sm["format_version"], "kovan-space/2")
        self.assertEqual(sm["kinds"], {"book": 1})
        self.assertFalse(sm["layers"]["symbols"]["exists"])
        self.assertFalse(sm["layers"]["tables"]["exists"])
        self.assertFalse(sm["layers"]["slides"]["exists"])
        self.assertFalse(sm["layers"]["repo_map"]["exists"])
        g = (root / "SPACE_GUIDE.md").read_text(encoding="utf-8")
        self.assertNotIn("{{", g)
        self.assertIn("kovan-space/2", g)
        self.assertIn("table <kitap> <sayfa|sheet> [--range A1:D10] [--formula]", g)
        for f in ("SPACE_GUIDE.md", "README.md", "index/space_map.json", "index/toc.jsonl", "index/entity_index.tsv"):
            self.assertTrue((root / f).exists(), f)

    def test_bos_space_calismali(self):
        root = self.tmp / "bos"
        root.mkdir()
        rc, out = run_pack(root)
        self.assertEqual(rc, 0, out)
        m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m["counts"]["books"], 0)
        self.assertEqual(m["kinds"], {})
        for k in ("books", "chunks", "entities", "relations", "cards", "symbols", "tables",
                  "slides", "repos", "code_files", "code_lines"):
            self.assertEqual(m["counts"][k], 0, k)
        # boş space: yerel sayımlar 0 ya da dosya yoksa null
        self.assertEqual(m["local_counts"], {"books": 0, "chunks": 0, "entities": None,
                                             "relations": None, "cards": None, "lexical_chunks": None})
        self.assertTrue(any("yerel indeks (tüm eserler): 0 eser, 0 chunk" in n
                            for n in m["notes"]), m["notes"])
        self.assertEqual(m["paylasim"]["kapsam"], "tum")
        self.assertEqual(m["paylasim"]["kapsamdaki_eser"], 0)
        self.assertEqual(m["paylasim"]["disarida"], 0)
        g = (root / "SPACE_GUIDE.md").read_text(encoding="utf-8")
        self.assertNotIn("{{", g)

    def test_bozuk_meta_cesitleri(self):
        root = self.tmp / "bozuk"
        # JSON dizi (nesne değil)
        write(root / "cleaned" / "dizi-d" / "dizi-d.md", "<!-- s.1 -->\n# Dizi\n")
        write(root / "cleaned" / "dizi-d" / "_meta.json", "[1, 2, 3]")
        # kind yok → book; boş slides/sheets listeleri 0
        write(root / "cleaned" / "kindsiz-k" / "kindsiz-k.md", "<!-- s.1 -->\n# Kindsiz\n")
        write(root / "cleaned" / "kindsiz-k" / "_meta.json", json.dumps({"sheets": [], "slides": []}))
        # symbols meta'da yok ama symbols.jsonl var → satır sayısı
        write(root / "cleaned" / "jsonldan-j" / "jsonldan-j.md", "<!-- s.1 -->\n# J\n")
        write(root / "cleaned" / "jsonldan-j" / "_meta.json", json.dumps({"kind": "py", "lines": 10}))
        write(root / "cleaned" / "jsonldan-j" / "symbols.jsonl",
              jl([{"no": 1, "name": "a"}, {"no": 2, "name": "b"}, {"no": 3, "name": "c"}]))
        write(root / "index" / "vector" / "_all.meta.jsonl",
              jl([{"book": b, "p0": 1, "p1": 1, "text": "x"} for b in ("dizi-d", "kindsiz-k", "jsonldan-j")]))
        rc, out = run_pack(root)
        self.assertEqual(rc, 0, out)
        m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        books = {b["slug"]: b for b in m["books"]}
        self.assertEqual(books["dizi-d"]["kind"], "book")
        self.assertEqual(books["kindsiz-k"]["kind"], "book")
        self.assertEqual(books["jsonldan-j"]["kind"], "py")
        self.assertEqual(books["jsonldan-j"]["symbols"], 3)
        self.assertEqual(m["kinds"], {"book": 2, "py": 1})
        self.assertEqual(m["counts"]["symbols"], 3)   # index yok → meta/jsonl toplamı
        self.assertIn("uyarı:", out)
        self.assertTrue(any("bozuk/okunamayan _meta.json" in n and "dizi-d" in n for n in m["notes"]))

    def test_local_counts_per_kitap_meta_ve_eksik_dosyalar(self):
        """_all.meta.jsonl yoksa chunk sayısı per-book *.meta.jsonl toplamı; graf/kart yoksa null."""
        root = self.tmp / "perkitap"
        write(root / "cleaned" / "kitap-a" / "kitap-a.md", "<!-- s.1 -->\n# A\nmetin\n")
        write(root / "cleaned" / "kitap-b" / "kitap-b.md", "<!-- s.1 -->\n# B\nmetin\n")
        write(root / "index" / "vector" / "kitap-a.meta.jsonl",
              jl([{"book": "kitap-a", "p0": 1, "p1": 1, "text": "a"}]))
        write(root / "index" / "vector" / "kitap-b.meta.jsonl",
              jl([{"book": "kitap-b", "p0": 1, "p1": 1, "text": "b1"},
                  {"book": "kitap-b", "p0": 2, "p1": 2, "text": "b2"}]))
        rc, out = run_pack(root)
        self.assertEqual(rc, 0, out)
        m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        lc = m["local_counts"]
        self.assertEqual(lc["books"], 2)
        self.assertEqual(lc["chunks"], 3)         # per-book meta toplamı (1 + 2)
        self.assertIsNone(lc["entities"])
        self.assertIsNone(lc["relations"])
        self.assertIsNone(lc["cards"])
        self.assertEqual(lc["lexical_chunks"], 3 if HAS_FTS5 else None)
        self.assertTrue(any(
            "yerel indeks (tüm eserler): 2 eser, 3 chunk, yok varlık, yok ilişki, yok kart — "
            "manifest 'counts' kapsam (tum) sayımlarıdır (2 eser/3 chunk)." in n for n in m["notes"]),
            m["notes"])


class PackHasRaw(unittest.TestCase):
    """has_raw / has_raw_pdf eşleşmesi ve ham PDF raporlaması."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_pack_raw_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_has_raw_pdf_ve_normalize_eslesme(self):
        root = self.tmp / "raw"
        for slug in ("kitap-a", "buyuk-kitap", "metinli", "hamsiz"):
            write(root / "cleaned" / slug / f"{slug}.md", "<!-- s.1 -->\n# x\nmetin\n")
        write(root / "index" / "vector" / "_all.meta.jsonl",
              jl([{"book": s, "p0": 1, "p1": 1, "text": "x"} for s in ("kitap-a", "buyuk-kitap", "metinli", "hamsiz")]))
        write(root / "sources" / "raw" / "kitap-a.pdf", "%PDF")
        write(root / "sources" / "raw" / "Buyuk_Kitap.PDF", "%PDF")   # slug↔dosya adı normalize eşleşmesi
        write(root / "sources" / "raw" / "metinli.md", "md ham")
        write(root / "sources" / "raw" / "donusmemis.pdf", "%PDF")    # cleaned'da yok → kitap değil, notta bekliyor
        rc, out = run_pack(root)
        self.assertEqual(rc, 0, out)
        m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        books = {b["slug"]: b for b in m["books"]}
        self.assertEqual(sorted(books), ["buyuk-kitap", "hamsiz", "kitap-a", "metinli"])
        self.assertEqual(m["counts"]["books"], 4)
        self.assertTrue(books["kitap-a"]["has_raw_pdf"])
        self.assertTrue(books["kitap-a"]["has_raw"])
        self.assertTrue(books["buyuk-kitap"]["has_raw_pdf"])
        self.assertTrue(books["buyuk-kitap"]["has_raw"])
        self.assertFalse(books["metinli"]["has_raw_pdf"])
        self.assertTrue(books["metinli"]["has_raw"])
        self.assertFalse(books["hamsiz"]["has_raw_pdf"])
        self.assertFalse(books["hamsiz"]["has_raw"])
        notes = "\n".join(m["notes"])
        self.assertIn("sources/raw: 3 PDF", notes)
        self.assertIn("2 PDF kitaplarla eşleşiyor", notes)
        self.assertIn("1 PDF henüz cleaned'da yok", notes)
        self.assertIn("donusmemis", notes)
        sm = json.loads((root / "index" / "space_map.json").read_text(encoding="utf-8"))
        self.assertEqual(sm["layers"]["sources"]["pdfs"], 3)
        self.assertEqual(sm["layers"]["sources"]["pending_pdfs"], 1)


class PackPaylasimDisi(unittest.TestCase):
    """D27/D28/S-3 kapsam sözleşmesi: VARSAYILAN `tum` = tüm eserler; `--kapsam acik` eski davranış.

    - Varsayılan (tum): kullanım etiketi (acik/mevcut/kisisel/belirsiz) ne olursa olsun tüm eserler
      pakete girer; manifest.paylasim {kapsam: "tum", kapsamdaki_eser, paylasilabilir_eser, disarida: 0}.
    - `--kapsam acik`: eski H18 filtresi — paylaşılabilir YALNIZ kullanim == 'acik'; 'mevcut',
      'kisisel', 'belirsiz' ve tanımsız eserler pakete girmez; yerel index/ dokunulmaz.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_pack_kimlik_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _kimlik_yaz(self, root, eserler):
        write(root / "kimlikler.json", json.dumps({"eserler": eserler}, ensure_ascii=False))

    KIMLIK_DORT_TUR = {
        "kitap-a": {"kullanim": "acik"},
        "sunum-s": {"kullanim": "acik"},
        "repo-z": {"kullanim": "acik"},
        "tablo-x": {"kullanim": "mevcut"},
        "kod-y": {"kullanim": "belirsiz"},
        "bozuk-b": {"kullanim": "KİŞİSEL"},   # buyuk harf/aksansiz varyant da kisisel sayilir
    }
    DISARDA = ("tablo-x", "kod-y", "bozuk-b")   # mevcut + belirsiz + kisisel

    def test_varsayilan_tum_tum_eserler_pakette(self):
        """D28: varsayılan kapsam tum — kisisel/belirsiz/mevcut dahil TÜM eserler pakettedir."""
        root = self.tmp / "space_tum"
        build_full(root)
        self._kimlik_yaz(root, self.KIMLIK_DORT_TUR)
        LEX.kur(root, sessiz=True)
        (root / "index" / "vector" / "_all.npy").write_bytes(b"NPY-SENTETIK")
        yerel = ["index/vector/_all.npy", "index/vector/_all.meta.jsonl", "index/fact_cards/cards.jsonl"]
        once = {f: (root / f).read_bytes() for f in yerel}

        rc, out = run_pack(root)                      # --kapsam YOK → varsayılan tum
        self.assertEqual(rc, 0, out)
        self.assertNotIn("uyarı: kimlikler.json yok", out)
        m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        sm = json.loads((root / "index" / "space_map.json").read_text(encoding="utf-8"))
        c = m["counts"]
        self.assertEqual(c["books"], 6)
        self.assertEqual(c["chunks"], 7)
        self.assertEqual(c["entities"], 3)
        self.assertEqual(c["relations"], 2)
        self.assertEqual(c["cards"], 2)
        self.assertEqual(c["symbols"], 4)
        self.assertEqual(c["tables"], 2)
        self.assertEqual(c["slides"], 2)
        self.assertEqual(c["repos"], 1)
        self.assertEqual(c["code_files"], 4)
        self.assertEqual(c["code_lines"], 160)
        self.assertEqual(m["kinds"], {"book": 2, "pptx": 1, "py": 1, "repo": 1, "xlsx": 1})
        tum_sluglar = ["bozuk-b", "kitap-a", "kod-y", "repo-z", "sunum-s", "tablo-x"]
        self.assertEqual(sorted(b["slug"] for b in m["books"]), tum_sluglar)
        self.assertEqual(sorted(b["slug"] for b in sm["books"]), tum_sluglar)
        # manifest.paylasim (D28/S-3)
        psh = m["paylasim"]
        self.assertEqual(psh["kapsam"], "tum")
        self.assertEqual(psh["kapsamdaki_eser"], 6)
        self.assertEqual(psh["paylasilabilir_eser"], 6)
        self.assertEqual(psh["disarida"], 0)
        self.assertEqual(psh["disarida_neden"], {})
        self.assertIn("tasinabilir_paket.py --kapsam tum", psh["not"])
        # notlar: yeni semantik (kapsam: tum + etiket özeti bilgi amaçlı); eski "paylaşım dışı" yok
        notes = m["notes"]
        self.assertTrue(any(n.startswith("kapsam: tum") and "bilgi amaçlıdır" in n for n in notes), notes)
        self.assertTrue(any(n.startswith("kapsam: tum")
                            and "Kullanım etiketleri (bilgi): 3 acik, 1 mevcut, 1 kisisel, 1 belirsiz." in n
                            for n in notes), notes)
        self.assertFalse(any(n.startswith("paylaşım dışı:") for n in notes))
        self.assertFalse(any(n.startswith("paylaşım filtresi") for n in notes))
        # kapsam dışı eser yok: tüm slug'lar paket dosyalarında görünür; yerel indeks dokunulmadı
        paket_metinleri = {ad: (root / ad).read_text(encoding="utf-8") for ad in
                           ("manifest.json", "index/space_map.json", "SPACE_GUIDE.md", "README.md",
                            "index/toc.jsonl", "index/entity_index.tsv")}
        for slug in self.DISARDA:
            self.assertIn(slug, paket_metinleri["manifest.json"])
        self.assertIn("Kontrol", paket_metinleri["index/entity_index.tsv"])
        self.assertIn("6 eser", paket_metinleri["SPACE_GUIDE.md"])
        for f in yerel:
            self.assertEqual((root / f).read_bytes(), once[f], f)

    def test_yalniz_acik_pakete_girer_digerleri_cikar_yerel_index_korunur(self):
        root = self.tmp / "space"
        build_full(root)
        self._kimlik_yaz(root, self.KIMLIK_DORT_TUR)
        # yerel indeks dosyaları (pack dokunmamalı)
        LEX.kur(root, sessiz=True)
        (root / "index" / "vector" / "_all.npy").write_bytes(b"NPY-SENTETIK")
        (root / "index" / "fact_cards" / "cards.npy").write_bytes(b"NPC-SENTETIK")
        yerel = ["index/vector/_all.npy", "index/vector/_all.meta.jsonl", "index/fact_cards/cards.npy",
                 "index/fact_cards/cards.jsonl", "index/lexical.sqlite"]
        once = {f: (root / f).read_bytes() for f in yerel}

        rc, out = run_pack(root, "--kapsam", "acik")   # ESKİ davranış (isteğe bağlı filtre)
        self.assertEqual(rc, 0, out)

        m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        sm = json.loads((root / "index" / "space_map.json").read_text(encoding="utf-8"))
        c = m["counts"]
        # counts YALNIZ acik eserleri sayar: kitap-a (book), sunum-s (pptx), repo-z (repo)
        self.assertEqual(c["books"], 3)
        self.assertEqual(c["chunks"], 4)       # 7 - tablo-x(1) - kod-y(1) - bozuk-b(1)
        self.assertEqual(c["entities"], 2)     # Kontrol (bozuk-b) çıktı
        self.assertEqual(c["relations"], 1)    # bozuk-b kenarı çıktı
        self.assertEqual(c["cards"], 2)        # kartlar kitap-a'ya dayanır (acik)
        self.assertEqual(c["symbols"], 3)      # kod-y sembolü (1) çıktı; repo-z 3 kaldı
        self.assertEqual(c["tables"], 0)       # tablo-x (mevcut) çıktı
        self.assertEqual(c["slides"], 2)       # sunum-s (acik)
        self.assertEqual(c["repos"], 1)        # repo-z (acik)
        self.assertEqual(c["code_files"], 3)   # kod-y (py, 1) çıktı; repo-z 3 kaldı
        self.assertEqual(c["code_lines"], 120)
        self.assertEqual(m["kinds"], {"book": 1, "pptx": 1, "repo": 1})
        self.assertEqual(m["sizes_mb"], sm["sizes_mb"])
        # local_counts DEĞİŞMEZ: tüm yerel eserler (filtre uygulanmaz)
        lc = m["local_counts"]
        self.assertEqual(lc["books"], 6)       # cleaned'daki tüm eserler (tablo-x, kod-y, bozuk-b dahil)
        self.assertEqual(lc["chunks"], 7)
        self.assertEqual(lc["entities"], 3)
        self.assertEqual(lc["relations"], 2)
        self.assertEqual(lc["cards"], 2)
        self.assertEqual(lc["lexical_chunks"], 7 if HAS_FTS5 else None)
        self.assertTrue(any(
            "yerel indeks (tüm eserler): 6 eser, 7 chunk, 3 varlık, 2 ilişki, 2 kart — "
            "manifest 'counts' kapsam (acik) sayımlarıdır (3 eser/4 chunk)." in n for n in m["notes"]),
            m["notes"])
        self.assertEqual(sorted(b["slug"] for b in m["books"]), ["kitap-a", "repo-z", "sunum-s"])
        self.assertEqual(sorted(b["slug"] for b in sm["books"]), ["kitap-a", "repo-z", "sunum-s"])
        self.assertEqual(sm["counts"], c)
        self.assertEqual(sm["kinds"], m["kinds"])
        self.assertEqual(sorted(e["name"] for e in sm["top_entities"]), ["Phugoid", "Uçak"])

        # paylaşım bloğu (manifest)
        psh = m["paylasim"]
        self.assertEqual(psh["kapsam"], "acik")
        self.assertEqual(psh["kapsamdaki_eser"], 3)
        self.assertEqual(psh["paylasilabilir_eser"], 3)
        self.assertEqual(psh["disarida"], 3)
        self.assertEqual(psh["disarida_neden"], {"mevcut": 1, "kisisel": 1, "belirsiz": 1})
        self.assertIn("tasinabilir_paket.py --kapsam acik", psh["not"])
        self.assertIn("ham petek klasörünü paylaşmayın", psh["not"])
        # paylaşım dışı notu: mevcut [lisans doğrulanmadı] + kisisel + belirsiz, yerel arama notu
        pnot = [n for n in m["notes"] if n.startswith("paylaşım dışı:")]
        self.assertEqual(len(pnot), 1, m["notes"])
        self.assertIn("paylaşım dışı: 3 eser", pnot[0])
        self.assertIn("1 mevcut [lisans doğrulanmadı]", pnot[0])
        self.assertIn("1 kisisel", pnot[0])
        self.assertIn("1 belirsiz", pnot[0])
        self.assertIn("Kişisel/belirsiz eserler yerel aramada kalır", pnot[0])
        self.assertIn("tasinabilir_paket.py --kapsam acik", pnot[0])
        self.assertIn("Ham petek klasörü tam metinleri", pnot[0])

        # paket dosyalarında paylaşım dışı eser adı/grafik kaydı YOK (mevcut dahil)
        paket_metinleri = {
            "manifest.json": (root / "manifest.json").read_text(encoding="utf-8"),
            "space_map.json": (root / "index" / "space_map.json").read_text(encoding="utf-8"),
            "SPACE_GUIDE.md": (root / "SPACE_GUIDE.md").read_text(encoding="utf-8"),
            "README.md": (root / "README.md").read_text(encoding="utf-8"),
            "toc.jsonl": (root / "index" / "toc.jsonl").read_text(encoding="utf-8"),
            "entity_index.tsv": (root / "index" / "entity_index.tsv").read_text(encoding="utf-8"),
        }
        for ad, metin in paket_metinleri.items():
            for slug in self.DISARDA:
                self.assertNotIn(slug, metin, f"{ad}: {slug} sızdı")
        self.assertNotIn("Kontrol", paket_metinleri["entity_index.tsv"])
        self.assertNotIn("Kontrol", paket_metinleri["space_map.json"])
        toc_books = {json.loads(ln)["book"] for ln in paket_metinleri["toc.jsonl"].splitlines() if ln.strip()}
        self.assertEqual(toc_books, {"kitap-a", "repo-z", "sunum-s"})
        self.assertIn("3 eser", paket_metinleri["SPACE_GUIDE.md"])
        self.assertNotIn("6 eser", paket_metinleri["SPACE_GUIDE.md"])

        # yerel indeks dosyaları bayt bayt aynı (dokunulmadı; paylaşım dışı eserler yerel aramada kalır)
        for f in yerel:
            self.assertTrue((root / f).is_file(), f)
            self.assertEqual((root / f).read_bytes(), once[f], f)
        # lexical.sqlite yerel aramada tüm kitapları hâlâ taşır (7 chunk / 6 eser)
        import sqlite3
        con = sqlite3.connect(str(root / "index" / "lexical.sqlite"))
        try:
            kitaplar = {r[0] for r in con.execute("SELECT DISTINCT book FROM chunks")}
        finally:
            con.close()
        for slug in self.DISARDA:
            self.assertIn(slug, kitaplar)
        self.assertEqual(len(kitaplar), 6)   # 7 chunk / 6 eser (kitap-a 2 chunk)

    def test_tanimli_olmayan_kullanim_da_paylasim_disi(self):
        # --kapsam acik (eski): yalnız 'acik' paylaşılır; tanımsız/boş kullanım da dışarıda kalır + neden sayılır
        root = self.tmp / "tanimsiz"
        build_full(root)
        self._kimlik_yaz(root, {
            "kitap-a": {"kullanim": "acik"},
            "tablo-x": {"kullanim": "mevcut"},
            "kod-y": {"kullanim": ""},
            "repo-z": {"kullanim": "bilinmeyen-deger"},
            "sunum-s": {"kullanim": "ACIK"},        # buyuk harf acik -> acik
            "bozuk-b": {},                           # kullanim yok -> paylasim disi
        })
        rc, out = run_pack(root, "--kapsam", "acik")
        self.assertEqual(rc, 0, out)
        m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(b["slug"] for b in m["books"]), ["kitap-a", "sunum-s"])
        self.assertEqual(m["paylasim"]["kapsam"], "acik")
        self.assertEqual(m["paylasim"]["disarida"], 4)
        self.assertEqual(m["paylasim"]["disarida_neden"],
                         {"mevcut": 1, "bilinmeyen-deger": 1, "bilinmeyen": 2})
        # varsayılan (tum): aynı veri → tüm 6 eser pakette, dışarıda 0
        root2 = self.tmp / "tanimsiz_tum"
        build_full(root2)
        self._kimlik_yaz(root2, {
            "kitap-a": {"kullanim": "acik"}, "tablo-x": {"kullanim": "mevcut"},
            "kod-y": {"kullanim": ""}, "repo-z": {"kullanim": "bilinmeyen-deger"},
            "sunum-s": {"kullanim": "ACIK"}, "bozuk-b": {},
        })
        rc2, out2 = run_pack(root2)
        self.assertEqual(rc2, 0, out2)
        m2 = json.loads((root2 / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(m2["books"]), 6)
        self.assertEqual(m2["paylasim"]["kapsam"], "tum")
        self.assertEqual(m2["paylasim"]["disarida"], 0)

    def test_tum_eserler_aciksa_paylasim_bloku_sifir_disarida(self):
        root = self.tmp / "hepsi-acik"
        build_full(root)
        self._kimlik_yaz(root, {s: {"kullanim": "acik"} for s in (
            "kitap-a", "tablo-x", "kod-y", "repo-z", "sunum-s", "bozuk-b")})
        rc, out = run_pack(root, "--kapsam", "acik")
        self.assertEqual(rc, 0, out)
        m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m["counts"]["books"], 6)
        self.assertEqual(m["paylasim"]["kapsam"], "acik")
        self.assertEqual(m["paylasim"]["kapsamdaki_eser"], 6)
        self.assertEqual(m["paylasim"]["paylasilabilir_eser"], 6)
        self.assertEqual(m["paylasim"]["disarida"], 0)
        self.assertEqual(m["paylasim"]["disarida_neden"], {})
        self.assertTrue(any("paylaşım filtresi (--kapsam acik):" in n and "tüm eserler" in n
                            for n in m["notes"]))
        self.assertFalse(any(n.startswith("paylaşım dışı:") for n in m["notes"]))

    def test_kimlikler_yoksa_varsayilan_tum_uyari_yok(self):
        """kimlikler.json yok + varsayılan (tum): filtre gerekmez → uyarı yok, tüm eserler pakette."""
        root = self.tmp / "kimliksiz"
        build_full(root)
        rc, out = run_pack(root)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("uyarı: kimlikler.json yok", out)
        m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m["counts"]["books"], 6)
        self.assertEqual(m["counts"]["chunks"], 7)
        self.assertEqual(m["counts"]["entities"], 3)
        self.assertEqual(m["counts"]["relations"], 2)
        self.assertEqual(m["counts"]["symbols"], 4)
        self.assertEqual(m["kinds"], {"book": 2, "pptx": 1, "py": 1, "repo": 1, "xlsx": 1})
        self.assertFalse(any("paylaşım dışı" in n for n in m["notes"]))
        self.assertFalse(any("kimlikler.json" in n and "uyarı" in n for n in m["notes"]))
        self.assertTrue(any(n.startswith("kapsam: tum") for n in m["notes"]))
        self.assertEqual(m["paylasim"]["kapsam"], "tum")
        self.assertEqual(m["paylasim"]["kapsamdaki_eser"], 6)
        self.assertEqual(m["paylasim"]["paylasilabilir_eser"], 6)
        self.assertEqual(m["paylasim"]["disarida"], 0)
        self.assertEqual(m["paylasim"]["disarida_neden"], {})
        self.assertEqual(sorted(b["slug"] for b in m["books"]),
                         ["bozuk-b", "kitap-a", "kod-y", "repo-z", "sunum-s", "tablo-x"])

    def test_kimlikler_yoksa_acik_kapsam_eski_davranis_uyari_ve_not(self):
        """--kapsam acik + kimlikler.json yok: eski davranış — filtre uygulanamadı uyarısı + not."""
        root = self.tmp / "kimliksiz_acik"
        build_full(root)
        rc, out = run_pack(root, "--kapsam", "acik")
        self.assertEqual(rc, 0, out)
        self.assertIn("uyarı: kimlikler.json yok", out)
        self.assertIn("paylaşım filtresi uygulanamadı", out)
        m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m["counts"]["books"], 6)
        self.assertFalse(any("paylaşım dışı" in n for n in m["notes"]))
        self.assertTrue(any("uyarı: kimlikler.json yok — '--kapsam acik' filtresi uygulanamadı" in n
                            for n in m["notes"]), m["notes"])
        self.assertEqual(m["paylasim"]["kapsam"], "filtre-yok")
        self.assertEqual(m["paylasim"]["kapsamdaki_eser"], 6)
        self.assertEqual(m["paylasim"]["paylasilabilir_eser"], 6)
        self.assertEqual(m["paylasim"]["disarida"], 0)
        self.assertEqual(m["paylasim"]["disarida_neden"], {})
        self.assertIn("'--kapsam acik' filtresi uygulanamadı", m["paylasim"]["not"])

    def test_bozuk_kimlikler_uyari_kisit_yok(self):
        root = self.tmp / "bozukkimlik"
        build_full(root)
        write(root / "kimlikler.json", "{bu json degil")
        rc, out = run_pack(root, "--kapsam", "acik")
        self.assertEqual(rc, 0, out)
        self.assertIn("kimlikler.json okunamadı", out)
        m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m["counts"]["books"], 6)
        self.assertEqual(m["paylasim"]["kapsam"], "filtre-yok")
        self.assertTrue(any("uyarı: kimlikler.json okunamadı/boş" in n for n in m["notes"]))
        # varsayılan (tum): bozuk kimlikler.json tüm eserleri dışlamaz
        rc2, out2 = run_pack(root)
        self.assertEqual(rc2, 0, out2)
        m2 = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m2["counts"]["books"], 6)
        self.assertEqual(m2["paylasim"]["kapsam"], "tum")

    def test_bos_kimlikler_uyari_kisit_yok(self):
        root = self.tmp / "bosk kimlik"
        build_full(root)
        self._kimlik_yaz(root, {})
        rc, out = run_pack(root)
        self.assertEqual(rc, 0, out)
        self.assertIn("kimlikler.json geçersiz/boş", out)
        m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m["counts"]["books"], 6)
        self.assertEqual(m["paylasim"]["kapsam"], "tum")
        # --kapsam acik (eski): filtre uygulanamadı
        rc2, out2 = run_pack(root, "--kapsam", "acik")
        self.assertEqual(rc2, 0, out2)
        m2 = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m2["counts"]["books"], 6)
        self.assertEqual(m2["paylasim"]["kapsam"], "filtre-yok")
        self.assertTrue(any("uyarı: kimlikler.json okunamadı/boş" in n for n in m2["notes"]))


class PackKartSayimiVeExplore(unittest.TestCase):
    """G4.1: kart sayımı TEK KURAL (books ∪ kaynak_kitaplar) + space_explore tüm eserleri görür (D28)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_pack_kart_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _kart_ekle(self, root, kart):
        p = root / "index" / "fact_cards" / "cards.jsonl"
        with open(p, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(kart, ensure_ascii=False) + "\n")

    def test_kart_sayimi_books_union_kaynak_kitaplar(self):
        root = self.tmp / "kart_kural"
        build_full(root)
        # 1) books yalnız kitap-a (kapsam içi), kaynak_kitaplar tablo-x (mevcut): acik'ta DÜŞER, tum'de sayılır
        self._kart_ekle(root, {"name": "Kart KaynakKitaplar", "type": "KAVRAM", "text": "x",
                               "books": ["kitap-a"], "kaynak_kitaplar": ["tablo-x"], "deg": 1})
        # 2) kaynağı olmayan kart: hiçbir kapsamda sayılmaz (korpus/tasinabilir filtresi de düşürür)
        self._kart_ekle(root, {"name": "Kart Kaynaksiz", "type": "KAVRAM", "text": "y",
                               "books": [], "kaynak_kitaplar": [], "deg": 0})
        write(root / "kimlikler.json", json.dumps({"eserler": {
            "kitap-a": {"kullanim": "acik"}, "tablo-x": {"kullanim": "mevcut"},
            "kod-y": {"kullanim": "acik"}, "repo-z": {"kullanim": "acik"},
            "sunum-s": {"kullanim": "acik"}, "bozuk-b": {"kullanim": "acik"},
        }}, ensure_ascii=False))
        # tum (varsayılan): 2 mevcut kart + kaynak_kitaplar kartı = 3 (kaynaksız kart sayılmaz)
        rc, out = run_pack(root)
        self.assertEqual(rc, 0, out)
        m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m["counts"]["cards"], 3)
        self.assertEqual(m["local_counts"]["cards"], 3)
        # acik: yalnız 2 orijinal kart (tablo-x'e dayanan kaynak_kitaplar kartı düşer)
        rc2, out2 = run_pack(root, "--kapsam", "acik")
        self.assertEqual(rc2, 0, out2)
        m2 = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m2["counts"]["cards"], 2)
        # yardımcı fonksiyon: haric kümesine göre
        cards_p = root / "index" / "fact_cards" / "cards.jsonl"
        self.assertEqual(SP.kart_kitaplari({"books": "a, b", "kaynak_kitaplar": ["c"]}), {"a", "b", "c"})
        self.assertEqual(SP.kart_sayisi(cards_p, set()), 3)
        self.assertEqual(SP.kart_sayisi(cards_p, {"tablo-x"}), 2)

    def test_space_explore_tum_eserleri_gorur(self):
        root = self.tmp / "explore_tum"
        build_full(root)
        write(root / "kimlikler.json", json.dumps({"eserler": {
            "kitap-a": {"kullanim": "acik"}, "tablo-x": {"kullanim": "mevcut"},
            "kod-y": {"kullanim": "belirsiz"}, "repo-z": {"kullanim": "acik"},
            "sunum-s": {"kullanim": "acik"}, "bozuk-b": {"kullanim": "kisisel"},
        }}, ensure_ascii=False))
        rc, out = run_pack(root)                      # varsayılan tum
        self.assertEqual(rc, 0, out)
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        for komut in ("books", "overview"):
            r = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / "space_explore.py"),
                                str(root), komut], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", env=env, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr)
            for slug in ("tablo-x", "kod-y", "bozuk-b", "kitap-a"):
                self.assertIn(slug, r.stdout, f"{komut}: {slug} görünmüyor")
        r2 = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / "space_explore.py"),
                             str(root), "toc", "tablo-x"], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", env=env, timeout=120)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertIn("Özet", r2.stdout)


if __name__ == "__main__":
    unittest.main()

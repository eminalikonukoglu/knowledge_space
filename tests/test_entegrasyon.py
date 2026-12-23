# -*- coding: utf-8 -*-
"""KOVAN — U5b uçtan uca entegrasyon testleri (temp space; GPU/LLM/ağ yok).

Kapsam:
  1. Dönüşüm hattı: xlsx + pptx + UTF-16 txt + .py + repo klasörü (metin/kod/repo dönüştürücüleri)
     → cleaned/_meta.json, tables.jsonl, slides.jsonl, symbols.tsv, repo_map.md, .env sızıntısı yok.
  2. space_pack v2 → manifest/space_map/SPACE_GUIDE.
  3. space_explore yeni komutlar: table, slide, symbol/def, repo, read (cleaned md tam metin),
     books (tür sütunu), overview (yeni katmanlar), search --kind (code), stats.
  4. kovan_grind: stage_intake (gizli/bozuk/makro/geçerli + repo klasörü), stage_convert/norm/cards
     alt adımları (run_script monkeypatch), kart tazelik (md sha1).

Koşu (runtime kökünden):
  python -m unittest discover -s tests -p "test_entegrasyon.py" -v
"""
import bz2
import contextlib
import gzip
import hashlib
import io
import json
import lzma
import os
import shutil
import subprocess
import tarfile
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from xml.sax.saxutils import escape, quoteattr

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import kod_donustur as KD  # noqa: E402
import kovan_grind as KG  # noqa: E402
import metin_donustur as MD  # noqa: E402
import repo_donustur as RD  # noqa: E402
import space_explore as SE  # noqa: E402
import space_pack as SP  # noqa: E402

NS_SS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_PR = "http://schemas.openxmlformats.org/package/2006/relationships"
NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"


# --------------------------------------------------------------------------- #
# Sentetik dosya üreticileri (xlsx/stdlib, pptx/python-pptx)
# --------------------------------------------------------------------------- #
def write(path: Path, text: str, encoding: str = "utf-8"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding=encoding, newline="\n" if encoding == "utf-8" else None)


def jl(rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def _col(i: int) -> str:
    s = ""
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _cell(ref: str, v) -> str:
    if v is None or v == "":
        return ""
    if isinstance(v, bool):
        return f'<c r="{ref}" t="b"><v>{int(v)}</v></c>'
    if isinstance(v, (int, float)):
        return f'<c r="{ref}"><v>{v}</v></c>'
    if isinstance(v, dict) and "f" in v:  # {"f": "A2*B2", "v": 12}
        f = escape(v["f"])
        if v.get("v") is None:
            return f'<c r="{ref}"><f>{f}</f></c>'
        return f'<c r="{ref}"><f>{f}</f><v>{escape(str(v["v"]))}</v></c>'
    return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(str(v))}</t></is></c>'


def make_xlsx(path: Path, sheets: list) -> None:
    """sheets: [{"name": str, "rows": [[hücre, ...], ...]}] — stdlib OOXML (inlineStr + formül önbellek)."""
    sheet_xmls = []
    for sy in sheets:
        rows_xml, max_c = [], 0
        for r_idx, row in enumerate(sy["rows"], 1):
            cells = []
            for c_idx, spec in enumerate(row, 1):
                if spec is None or spec == "":
                    continue
                max_c = max(max_c, c_idx)
                x = _cell(f"{_col(c_idx)}{r_idx}", spec)
                if x:
                    cells.append(x)
            if cells:
                rows_xml.append(f'<row r="{r_idx}">' + "".join(cells) + "</row>")
        dim = f"A1:{_col(max(1, max_c))}{max(1, len(sy['rows']))}"
        sheet_xmls.append(
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<worksheet xmlns="{NS_SS}"><dimension ref="{dim}"/><sheetData>'
            + "".join(rows_xml) + "</sheetData></worksheet>")
    n = len(sheets)
    wb_sheets = "".join(
        f'<sheet name={quoteattr(sy["name"])} sheetId="{i}" r:id="rId{i}"/>'
        for i, sy in enumerate(sheets, 1))
    workbook = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<workbook xmlns="{NS_SS}" xmlns:r="{NS_R}"><sheets>{wb_sheets}</sheets></workbook>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="{NS_PR}">'
            + "".join(f'<Relationship Id="rId{i}" Type="{NS_R}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                      for i in range(1, n + 1))
            + f'<Relationship Id="rId{n + 1}" Type="{NS_R}/styles" Target="styles.xml"/>'
            + "</Relationships>")
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              f'<styleSheet xmlns="{NS_SS}"><fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
              '<fills count="1"><fill><patternFill patternType="none"/></fill></fills><borders count="1"><border/></borders>'
              '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
              '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
              '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          f'<Types xmlns="{NS_CT}">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1, n + 1))
          + '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
          "</Types>")
    kok_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<Relationships xmlns="{NS_PR}">'
                f'<Relationship Id="rId1" Type="{NS_R}/officeDocument" Target="xl/workbook.xml"/>'
                "</Relationships>")
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", kok_rels)
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", rels)
        z.writestr("xl/styles.xml", styles)
        for i, sx in enumerate(sheet_xmls, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", sx)


def ornek_xlsx_sheets():
    return [
        {"name": "Özet", "rows": [
            ["Kalem", "Adet", "Birim Fiyat", "Tutar"],
            ["Defter", 2, 6, {"f": "B2*C2", "v": 12}],
            ["Kalem", 3, 4, {"f": "B3*C3", "v": 12}],
        ]},
        {"name": "Formuller", "rows": [
            ["x", "y", "çarpım"],
            [3, 4, {"f": "A2*B2", "v": 12}],
            [5, 6, {"f": "A3*B3", "v": 30}],
        ]},
    ]


def make_pptx(path: Path) -> None:
    """2 slayt + 1 slaytta konuşma notu (python-pptx ile)."""
    from pptx import Presentation
    prs = Presentation()
    s1 = prs.slides.add_slide(prs.slide_layouts[1])
    s1.shapes.title.text = "Giriş"
    s1.placeholders[1].text = "Birinci madde\nİkinci madde"
    s1.notes_slide.notes_text_frame.text = "Konuşma notu: slayt 1"
    s2 = prs.slides.add_slide(prs.slide_layouts[1])
    s2.shapes.title.text = "Sonuç"
    s2.placeholders[1].text = "Özet maddesi"
    path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(path))


def add_zip_member(src_bytes: bytes, member: str, data: bytes) -> bytes:
    """Geçerli bir zip/xlsx'e ek üye (ör. xl/vbaProject.bin → makro) ekler."""
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(src_bytes)) as zin, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            zout.writestr(item, zin.read(item.filename))
        zout.writestr(member, data)
    return buf.getvalue()


def run_explore(space: Path, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = SE.main([str(space), *[str(a) for a in args]])
    return rc, out.getvalue(), err.getvalue()


def make_ctx(space: Path, scripts_dir: Path, **args):
    logs_dir = space / "outputs" / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    base = dict(skip_vector=False, skip_graph=False, skip_cards=False, workers=2)
    base.update(args)
    ns = SimpleNamespace(**base)
    log = KG.GrindLog(logs_dir / "grind.log", echo=False)
    env = {"KOVAN_SPACE": str(space), "PYTHONIOENCODING": "utf-8"}
    return KG.Ctx(space=space, inbox=space / "inbox", logs_dir=logs_dir, scripts_dir=scripts_dir,
                  args=ns, stages=["intake"], mode="once", log=log, env=env, timeout=60.0)


# --------------------------------------------------------------------------- #
# 1) Uçtan uca: dönüşüm → pack → space_explore
# --------------------------------------------------------------------------- #
class UctanUcaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="kovan_ent_"))
        cls.space = cls.tmp / "space"
        raw = cls.space / "sources" / "raw"
        for d in ("cleaned", "index/vector", "outputs/logs", "inbox"):
            (cls.space / d).mkdir(parents=True, exist_ok=True)
        write(cls.space / "config.yaml", "slug: entegrasyon\ntitle: \"Entegrasyon Uzayı\"\n")
        raw.mkdir(parents=True, exist_ok=True)

        # (i) xlsx (Özet + Formuller, =A2*B2 önbellek 12)
        make_xlsx(raw / "deneme.xlsx", ornek_xlsx_sheets())
        # (ii) pptx (2 slayt + not)
        make_pptx(raw / "sunum.pptx")
        # (iii) UTF-16 txt
        (raw / "notlar.txt").write_bytes("Merhaba dünya\fİkinci sayfa".encode("utf-16"))
        # (iv) .py (fonksiyon foo, sınıf Bar)
        write(raw / "ornek_kod.py",
              '"""Örnek modül."""\n\nimport math\n\n\ndef foo(x):\n    """foo açıklaması."""\n'
              '    return x + 1\n\n\nclass Bar:\n    def metod(self):\n        return 42\n')
        # (v) sources/repos/mini-repo (2 .py + README + .env + binary)
        repo = cls.space / "sources" / "repos" / "mini-repo"
        write(repo / "app.py", 'def main():\n    """Giriş noktası."""\n    return "main"\n')
        write(repo / "utils" / "yardim.py", 'def yardim_et(a, b):\n    """Yardım."""\n    return a + b\n')
        write(repo / "README.md", "# Mini Repo\n\nDeneme deposu.\n")
        write(repo / ".env", "COK_GIZLI_DEGER=sentetik-deger\n")
        (repo / "veri.bin").write_bytes(b"\x00\x01\x02binary\x00veri")

        # dönüşüm hattı (gerçek modüller; GPU/LLM yok)
        cls.r_metin = MD.isle(cls.space, sessiz=True)
        cls.r_kod = KD.isle(cls.space, sessiz=True)
        cls.r_repo = RD.isle(cls.space, sessiz=True)
        # sentetik vektör meta (tam metin + kind/loc): search --kind testleri ve pack chunks için
        write(cls.space / "index" / "vector" / "_all.meta.jsonl", jl([
            {"book": "deneme", "p0": 1, "p1": 1, "text": "Kalem Defter çarpım Formuller =A2*B2 12", "kind": "xlsx", "loc": "Formuller!A1:C3"},
            {"book": "sunum", "p0": 1, "p1": 2, "text": "Giriş Birinci madde Konuşma notu slayt", "kind": "pptx", "loc": "slayt 1-2"},
            {"book": "notlar", "p0": 1, "p1": 1, "text": "Merhaba dünya", "kind": "book", "loc": "s.1"},
            {"book": "notlar", "p0": 2, "p1": 2, "text": "İkinci sayfa", "kind": "book", "loc": "s.2"},
            {"book": "ornek-kod", "p0": 1, "p1": 1, "text": "def foo x import math modül", "kind": "py", "loc": "L1-L12"},
            {"book": "mini-repo", "p0": 1, "p1": 1, "text": "def main app.py def yardim_et README mini-repo", "kind": "repo", "loc": "L1-L4"},
        ]))
        # pack v2
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cls.rc_pack = SP.main([str(cls.space)])
        cls.pack_out = buf.getvalue()
        cls.manifest = json.loads((cls.space / "manifest.json").read_text(encoding="utf-8"))
        cls.smap = json.loads((cls.space / "index" / "space_map.json").read_text(encoding="utf-8"))
        cls.guide = (cls.space / "SPACE_GUIDE.md").read_text(encoding="utf-8")
        cls.books = {b["slug"]: b for b in cls.manifest["books"]}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    # --- 1) dönüşüm çıktıları ------------------------------------------------
    def test_donusum_meta_ve_indeksler(self):
        sp = self.space
        self.assertTrue((sp / "cleaned" / "deneme" / "deneme.md").is_file())
        self.assertEqual(json.loads((sp / "cleaned" / "deneme" / "_meta.json").read_text(encoding="utf-8"))["kind"], "xlsx")
        self.assertTrue((sp / "cleaned" / "sunum" / "sunum.pptx.md").exists() is False)  # slug: sunum
        self.assertTrue((sp / "cleaned" / "sunum" / "sunum.md").is_file())
        self.assertEqual(json.loads((sp / "cleaned" / "sunum" / "_meta.json").read_text(encoding="utf-8"))["kind"], "pptx")
        self.assertEqual(json.loads((sp / "cleaned" / "notlar" / "_meta.json").read_text(encoding="utf-8"))["kind"], "book")
        self.assertEqual(json.loads((sp / "cleaned" / "ornek-kod" / "_meta.json").read_text(encoding="utf-8"))["kind"], "py")
        self.assertEqual(json.loads((sp / "cleaned" / "mini-repo" / "_meta.json").read_text(encoding="utf-8"))["kind"], "repo")
        # UTF-16 txt: 2 sayfa (form-feed) → s.1, s.2
        txt_md = (sp / "cleaned" / "notlar" / "notlar.md").read_text(encoding="utf-8")
        self.assertIn("<!-- s.1 -->", txt_md)
        self.assertIn("<!-- s.2 -->", txt_md)
        self.assertIn("İkinci sayfa", txt_md)
        # tables.jsonl / slides.jsonl / symbols.tsv / repo_map.md
        tab_rows = [json.loads(x) for x in (sp / "index" / "tables" / "tables.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        self.assertTrue(any(r.get("book") == "deneme" and r.get("sheet") == "Formuller" for r in tab_rows), tab_rows)
        slide_rows = [json.loads(x) for x in (sp / "index" / "slides.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        self.assertEqual(len([r for r in slide_rows if r.get("book") == "sunum"]), 2)
        sym_rows = (sp / "index" / "symbols.tsv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(sym_rows[0], "book\tpath\tname\ttype\tcontainer\tline_start\tline_end\tsig\tdoc90\tno")
        self.assertTrue(any("foo" in r and r.startswith("ornek-kod\t") for r in sym_rows[1:]))
        self.assertTrue(any("main" in r and r.startswith("mini-repo\t") for r in sym_rows[1:]))
        self.assertTrue((sp / "index" / "repo_map.md").is_file())
        self.assertIn("mini-repo", (sp / "index" / "repo_map.md").read_text(encoding="utf-8"))
        self.assertTrue((sp / "index" / "repos" / "mini-repo.json").is_file())
        # .env içeriği hiçbir cleaned md'de ve indeks dosyasında yok
        for md in (sp / "cleaned").glob("*/*.md"):
            self.assertNotIn("COK_GIZLI_DEGER", md.read_text(encoding="utf-8"), md.name)
        for idx_f in (sp / "index" / "symbols.tsv", sp / "index" / "repo_map.md",
                      sp / "index" / "tables" / "tables.jsonl", sp / "index" / "slides.jsonl"):
            if idx_f.is_file():
                self.assertNotIn("COK_GIZLI_DEGER", idx_f.read_text(encoding="utf-8"), idx_f.name)

    # --- 2) manifest v2 / space_map / SPACE_GUIDE ----------------------------
    def test_pack_v2(self):
        self.assertEqual(self.rc_pack, 0, self.pack_out)
        m = self.manifest
        self.assertEqual(m["format_version"], "kovan-space/2")
        c = m["counts"]
        self.assertEqual(c["books"], 5)
        self.assertEqual(c["chunks"], 6)
        self.assertEqual(m["kinds"], {"book": 1, "pptx": 1, "py": 1, "repo": 1, "xlsx": 1})
        self.assertGreater(c["symbols"], 0)
        self.assertEqual(c["tables"], 2)
        self.assertEqual(c["slides"], 2)
        self.assertEqual(c["repos"], 1)
        self.assertEqual(c["code_files"], 4)   # 1 .py + repo 3 dosya (2 py + README)
        self.assertGreater(c["code_lines"], 0)
        self.assertEqual(sorted(self.books), ["deneme", "mini-repo", "notlar", "ornek-kod", "sunum"])
        self.assertEqual(self.books["deneme"]["kind"], "xlsx")
        self.assertEqual(self.books["deneme"]["sheets"], 2)
        self.assertEqual(self.books["sunum"]["kind"], "pptx")
        self.assertEqual(self.books["sunum"]["slides"], 2)
        self.assertEqual(self.books["notlar"]["kind"], "book")
        self.assertEqual(self.books["ornek-kod"]["kind"], "py")
        self.assertGreater(self.books["ornek-kod"]["symbols"], 0)
        self.assertEqual(self.books["mini-repo"]["kind"], "repo")
        self.assertTrue(self.books["mini-repo"]["has_raw"])        # sources/repos/mini-repo/
        self.assertFalse(self.books["mini-repo"]["has_raw_pdf"])
        L = m["layers"]
        self.assertTrue(L["symbols"]["exists"])
        self.assertEqual(L["symbols"]["count"], c["symbols"])
        self.assertEqual(L["tables"]["count"], 2)
        self.assertEqual(L["slides"]["count"], 2)
        self.assertEqual(L["repo_map"]["count"], 1)
        self.assertEqual(L["symbols"]["path"], "index/symbols.tsv")
        # space_map
        sm = self.smap
        self.assertEqual(sm["format_version"], "kovan-space/2")
        self.assertEqual(sm["kinds"], m["kinds"])
        for k in ("table", "slide", "symbol", "def", "repo", "read", "search"):
            self.assertIn(k, sm["komutlar"])
        for lay in ("metin", "vector", "graph", "cards", "symbols", "tables", "slides", "repo_map", "package"):
            self.assertIn(lay, sm["layers"])
        self.assertTrue(sm["layers"]["symbols"]["exists"])
        self.assertTrue(sm["top_symbol_files"])
        # SPACE_GUIDE
        self.assertNotIn("{{", self.guide)
        for s in ("table <kitap> <sayfa|sheet>", "slide <deck> <no>", 'symbol "<ad>"', 'def "<ad>"',
                  "repo <ad> [--tree|--symbols|--hot|--file <yol>]", "[K: kitap, s.Formuller!C2]",
                  "[K: repo/scripts/x.py, L199-L293]", "tam metnini"):
            self.assertIn(s, self.guide)

    # --- 3) space_explore: table / slide --------------------------------------
    def test_explore_table_formul(self):
        rc, out, err = run_explore(self.space, "table", "deneme", "Formuller", "--formula")
        self.assertEqual(rc, 0, err)
        self.assertIn("=A2*B2", out)
        self.assertIn("12", out)
        rc2, out2, err2 = run_explore(self.space, "table", "deneme", "Formuller", "--range", "A2:C2")
        self.assertEqual(rc2, 0, err2)
        self.assertIn("3", out2)
        # hata → stderr + rc 1
        rc3, out3, err3 = run_explore(self.space, "table", "yok-boyle", "Formuller")
        self.assertEqual(rc3, 1)
        self.assertIn("hata:", err3)

    def test_explore_slide(self):
        rc, out, err = run_explore(self.space, "slide", "sunum", "1")
        self.assertEqual(rc, 0, err)
        self.assertIn("Giriş", out)
        self.assertIn("Birinci madde", out)
        self.assertIn("Konuşma notu", out)
        rc2, out2, err2 = run_explore(self.space, "slide", "sunum", "2")
        self.assertEqual(rc2, 0, err2)
        self.assertIn("Sonuç", out2)

    # --- 4) space_explore: symbol / def / repo / read ------------------------
    def test_explore_symbol_def_ve_read(self):
        rc, out, err = run_explore(self.space, "symbol", "foo")
        self.assertEqual(rc, 0, err)
        self.assertIn("ornek-kod", out)
        self.assertIn("oku: read", out)
        rc2, out2, err2 = run_explore(self.space, "def", "foo")
        self.assertEqual(rc2, 0, err2)
        self.assertEqual(out, out2)
        # sembolün blok no'su symbols.jsonl'den → read tam gövdeyi verir
        syms = [json.loads(x) for x in (self.space / "cleaned" / "ornek-kod" / "symbols.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        foo_no = next(s["no"] for s in syms if s.get("name") == "foo")
        rc3, out3, err3 = run_explore(self.space, "read", "ornek-kod", str(foo_no))
        self.assertEqual(rc3, 0, err3)
        self.assertIn("def foo(x):", out3)
        self.assertIn("return x + 1", out3)
        self.assertIn("cleaned/ornek-kod/ornek-kod.md", out3)
        self.assertIn(f"atıf: [K: ornek-kod, s.{foo_no}]", out3)
        rc4, out4, err4 = run_explore(self.space, "symbol", "yardim_et")
        self.assertEqual(rc4, 0, err4)
        self.assertIn("mini-repo", out4)

    def test_explore_read_txt_tam_metin(self):
        rc, out, err = run_explore(self.space, "read", "notlar", "1")
        self.assertEqual(rc, 0, err)
        self.assertIn("Merhaba dünya", out)
        self.assertIn("cleaned/notlar/notlar.md", out)
        rc2, out2, err2 = run_explore(self.space, "read", "notlar", "2")
        self.assertEqual(rc2, 0, err2)
        self.assertIn("İkinci sayfa", out2)
        # olmayan sayfa: aralık mesajı
        rc3, out3, err3 = run_explore(self.space, "read", "notlar", "99")
        self.assertEqual(rc3, 0, err3)
        self.assertIn("bulunamadı", out3)
        self.assertIn("1–2", out3)

    def test_explore_repo_ve_books_overview_stats(self):
        rc, out, err = run_explore(self.space, "repo", "mini-repo")
        self.assertEqual(rc, 0, err)
        self.assertIn("mini-repo", out)
        rc2, out2, err2 = run_explore(self.space, "repo", "mini-repo", "--tree")
        self.assertEqual(rc2, 0, err2)
        self.assertTrue("app.py" in out2 or "README.md" in out2, out2)
        rc3, out3, err3 = run_explore(self.space, "repo", "mini-repo", "--file", "app.py")
        self.assertEqual(rc3, 0, err3)
        self.assertIn("main", out3)

        rc4, out4, err4 = run_explore(self.space, "books")
        self.assertEqual(rc4, 0, err4)
        for s in ("deneme", "sunum", "notlar", "ornek-kod", "mini-repo"):
            self.assertIn(s, out4)
        for k in ("xlsx", "pptx", "py", "repo", "book"):
            self.assertIn(k, out4)
        self.assertIn("tür", out4)
        rc5, out5, err5 = run_explore(self.space, "overview")
        self.assertEqual(rc5, 0, err5)
        self.assertIn("türler: book 1", out5)
        for s in ("sembol", "tablo", "slayt", "repo", "index/symbols.tsv", "index/tables/tables.jsonl",
                  "index/slides.jsonl", "index/repo_map.md", "table", "slide", "symbol", "def"):
            self.assertIn(s, out5)
        self.assertNotIn("[kırpıldı", out5)
        rc6, out6, err6 = run_explore(self.space, "stats")
        self.assertEqual(rc6, 0, err6)
        self.assertIn("index/symbols.tsv", out6)
        self.assertIn("index/tables/tables.jsonl", out6)
        self.assertIn("index/slides.jsonl", out6)
        self.assertIn("index/repo_map.md", out6)

    # --- 5) search --kind + tokenizer ----------------------------------------
    def test_explore_search_kind(self):
        rc, out, err = run_explore(self.space, "search", "foo", "--kind", "code")
        self.assertEqual(rc, 0, err)
        self.assertIn("[kind=code]", out)
        self.assertIn("[kind=py]", out)
        self.assertIn("ornek-kod", out)
        self.assertNotIn("notlar s.", out)
        rc2, out2, err2 = run_explore(self.space, "search", "Merhaba", "--kind", "book")
        self.assertEqual(rc2, 0, err2)
        self.assertIn("notlar", out2)
        rc3, out3, err3 = run_explore(self.space, "search", "mini-repo", "--kind", "repo")
        self.assertEqual(rc3, 0, err3)
        self.assertIn("mini-repo", out3)

    def test_tokenizer_camel_snake(self):
        self.assertEqual(SE.tokens("chunk_book"), ["chunk", "book"])
        t = SE.tokens("getHTTPResponse")
        self.assertIn("get", t)
        self.assertIn("http", t)
        self.assertIn("response", t)
        self.assertIn("gethttpresponse", t)
        self.assertEqual(SE.tokens("Phugoid"), ["phugoid"])
        self.assertEqual(SE.tokens("Uçak"), ["ucak"])
        ctx = SE.make_context("def getHTTPResponse(x): return x", {"http"})
        self.assertIn("getHTTPResponse", ctx)

    # --- 6) gerçek grinder alt adımları: kanit_sayfa / kart_sayfa CLI uyumu ---
    def test_gercek_kanit_ve_kart_sayfa_space_argumani(self):
        """kanit_sayfa.py <space> ve kart_sayfa.py <space> gerçek CLI ile çalışır (sentetik mini space)."""
        sp = self.tmp / "cli_space"
        write(sp / "cleaned" / "kitap-a" / "kitap-a.md",
              "# Kitap A\n\n<!-- s.1 -->\nMerhaba dünya kanıt cümlesi.\n")
        write(sp / "outputs" / "logs" / "graph_entities_clean.jsonl", jl([
            {"h": "x", "file": "kitap-a", "name": "Kavram", "type": "TIP", "desc": "deneme"}]))
        write(sp / "outputs" / "logs" / "graph_edges_clean.jsonl", jl([
            {"h": "x", "file": "kitap-a", "from": "Kavram", "to": "Dünya", "type": "ILISKI",
             "evidence": "Merhaba dünya kanıt cümlesi"}]))
        write(sp / "index" / "fact_cards" / "cards.jsonl", jl([
            {"name": "Kavram", "type": "TIP", "text": "kart", "books": "kitap-a", "deg": 1}]))
        log = KG.GrindLog(sp / "outputs" / "logs" / "t.log", echo=False)
        rc_k = KG.run_script(SCRIPTS / "kanit_sayfa.py", [str(sp)], os_env(sp), 120, log)
        self.assertTrue(rc_k.get("ok"), rc_k)
        self.assertTrue((sp / "index" / "edge_pages.tsv").is_file())
        rc_c = KG.run_script(SCRIPTS / "kart_sayfa.py", [str(sp)], os_env(sp), 120, log)
        self.assertTrue(rc_c.get("ok"), rc_c)
        self.assertTrue((sp / "index" / "fact_cards" / "cards.pages.tsv").is_file())


def os_env(space: Path):
    env = os.environ.copy()
    env["KOVAN_SPACE"] = str(space)
    env["PYTHONIOENCODING"] = "utf-8"
    return env


# --------------------------------------------------------------------------- #
# 2) Grinder intake: gizli/bozuk/makro/geçerli + repo klasörü
# --------------------------------------------------------------------------- #
class IntakeGrinderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_ent_intake_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.space = self.tmp / "space"
        for d in ("sources/raw/rejected", "cleaned", "index/vector", "outputs/logs", "inbox"):
            (self.space / d).mkdir(parents=True, exist_ok=True)
        self.scripts = self.tmp / "scripts"
        self.scripts.mkdir()
        self.ctx = make_ctx(self.space, self.scripts)
        self.inbox = self.space / "inbox"

    def test_intake_kontroller_ve_repo_klasoru(self):
        inbox, sp = self.inbox, self.space
        # geçerli dosyalar
        write(inbox / "gecerli.txt", "merhaba dünya\n")
        write(inbox / "iyi_kod.py", "def topla(a, b):\n    return a + b\n")
        make_xlsx(inbox / "tablo.xlsx", ornek_xlsx_sheets())
        # reddedilecekler
        write(inbox / ".env", "COK_GIZLI_DEGER=abc123\n")
        write(inbox / "bozuk_kod.py", "def bozuk(:\n    pass\n")
        write(inbox / "boş.py", "   \n\t\n")
        xlsx_bytes = (inbox / "tablo.xlsx").read_bytes()
        (inbox / "makrolu.xlsx").write_bytes(add_zip_member(xlsx_bytes, "xl/vbaProject.bin", b"sahte makro"))
        # 7. tur: görsel uzantısı desteklenir (kabul) + bilinmeyen uzantı da raw'a kabul (ikili katalog)
        (inbox / "resim.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 16)
        (inbox / "veri.bin").write_bytes(b"\x00\x01\x02bilinmeyen")
        # repo klasörü ("Benim Repom" → slug benim-repom; mevcut sources/repos/benim-repom ile çakışma → -2)
        write(sp / "sources" / "repos" / "benim-repom" / "eski.txt", "eski")
        write(inbox / "Benim Repom" / "app.py", "def selam():\n    return 'merhaba'\n")
        write(inbox / "Benim Repom" / "README.md", "# Repo\n")
        write(inbox / "_gizli_klasor" / "x.txt", "x")  # '_' ile başlayan klasör repo adayı değil
        self.assertEqual(len(KG.inbox_repo_dirs(inbox)), 1)
        self.assertEqual(len(KG.inbox_files(inbox)), 9)

        res = KG.stage_intake(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"], res)
        note = res["note"]
        self.assertIn("alinan=5", note)
        self.assertIn("red=4", note)
        self.assertIn("desteklenmeyen=0", note)
        self.assertIn("repo=1", note)
        # alınanlar
        for ad in ("gecerli.txt", "iyi_kod.py", "tablo.xlsx", "resim.png", "veri.bin"):
            self.assertTrue((sp / "sources" / "raw" / ad).is_file(), ad)
        # gizli
        self.assertTrue((sp / "sources" / "raw" / "rejected" / "gizli" / ".env").is_file())
        self.assertFalse((sp / "sources" / "raw" / ".env").exists())
        # on kontrol: bozuk .py, boş .py, makrolu xlsx
        onk = sp / "sources" / "raw" / "rejected" / "on_kontrol"
        self.assertTrue((onk / "bozuk_kod.py").is_file())
        self.assertTrue((onk / "boş.py").is_file())
        self.assertTrue((onk / "makrolu.xlsx").is_file())
        self.assertFalse((sp / "sources" / "raw" / "makrolu.xlsx").exists())
        # _desteklenmeyen klasörü artık kullanılmaz
        self.assertFalse((inbox / "_desteklenmeyen").exists())
        # repo klasörü taşındı (çakışma -2), underscore klasör duruyor
        self.assertTrue((sp / "sources" / "repos" / "benim-repom-2" / "app.py").is_file())
        self.assertFalse((inbox / "Benim Repom").exists())
        self.assertTrue((inbox / "_gizli_klasor").is_dir())
        self.assertTrue((sp / "sources" / "repos" / "benim-repom" / "eski.txt").is_file())
        log = (sp / "outputs" / "logs" / "grind.log").read_text(encoding="utf-8")
        self.assertIn("RED gizli", log)
        self.assertIn("gecersiz Python", log)
        self.assertIn("makro", log)
        self.assertIn("repo alindi: Benim Repom -> sources/repos/benim-repom-2/", log)
        self.assertIn("intake: alindi (bilinmeyen uzanti, ikili katalog adayi): veri.bin", log)
        # ikinci tur: inbox boş (underscore klasör repo sayılmaz) → "bos"; bekleyen 0
        res2 = KG.stage_intake(self.ctx, {}, {}, 2)
        self.assertEqual(res2["note"], "bos")
        self.assertEqual(KG.inbox_pending_items(inbox), [])
        # pending sayımı dosya + repo klasörü sayar
        write(inbox / "yeni.txt", "yeni")
        write(inbox / "repo2" / "a.py", "x = 1\n")
        self.assertEqual(len(KG.inbox_pending_items(inbox)), 2)

    def test_intake_kopya_dedupe_repo_yoksa_note_eski_bicim(self):
        inbox = self.inbox
        write(inbox / "a.txt", "aynı içerik")
        write(inbox / "b.txt", "aynı içerik")
        res = KG.stage_intake(self.ctx, {}, {}, 1)
        self.assertEqual(res["note"], "alinan=1 kopya=1 red=0 desteklenmeyen=0")
        self.assertTrue((inbox / "_kopyalar" / "b.txt").is_file())

    def _zip_yaz(self, path: Path, uyeler: dict):
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for ad, veri in uyeler.items():
                z.writestr(ad, veri)

    def test_zip_intake_guvenli_cozum_ve_bozuk_zip_red(self):
        inbox, sp = self.inbox, self.space
        # tek kök klasör (proje/) → kok_kirpildi=True; içinde .env ve ikili de var
        self._zip_yaz(inbox / "arsiv-repo.zip", {
            "proje/src/app.py": "def zip_foo(x):\n    \"\"\"zip sembolü.\"\"\"\n    return x * 2\n",
            "proje/README.md": "# Zip Repo\n\nzip içeriği.\n",
            "proje/.env": "ZIP_GIZLI_DEGER=cok-gizli-zip\n",
            "proje/resim.bin": b"\x00\x01\x02ZIP_BIN",
        })
        res = KG.stage_intake(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["note"], "alinan=0 kopya=0 red=0 desteklenmeyen=0 repo=1")
        repo_dst = sp / "sources" / "repos" / "arsiv-repo"
        self.assertTrue((repo_dst / "src" / "app.py").is_file())
        self.assertTrue((repo_dst / "README.md").is_file())
        # zip sources/raw'a düşmez; arşiv repo klasörünün yanında <slug>.zip olarak durur
        self.assertFalse((sp / "sources" / "raw" / "arsiv-repo.zip").exists())
        self.assertTrue((sp / "sources" / "repos" / "arsiv-repo.zip").is_file())
        self.assertFalse((inbox / "arsiv-repo.zip").exists())
        log = (sp / "outputs" / "logs" / "grind.log").read_text(encoding="utf-8")
        self.assertIn("intake: zip alindi: arsiv-repo.zip -> sources/repos/arsiv-repo/", log)
        self.assertIn("4 dosya,", log)
        self.assertIn("kok_kirpildi=True", log)
        self.assertIn("arsiv: sources/repos/arsiv-repo.zip", log)

        # repo_donustur.isle (convert aşaması) zip'ten çıkan klasörü normal işler
        r = RD.isle(sp, sessiz=True)
        self.assertEqual(r.get("durum"), "ok", r)
        self.assertTrue((sp / "cleaned" / "arsiv-repo" / "arsiv-repo.md").is_file())
        self.assertEqual(json.loads((sp / "cleaned" / "arsiv-repo" / "_meta.json").read_text(encoding="utf-8"))["kind"], "repo")
        sym = (sp / "index" / "symbols.tsv").read_text(encoding="utf-8")
        self.assertTrue(any(ln.startswith("arsiv-repo\t") and "zip_foo" in ln for ln in sym.splitlines()))
        self.assertIn("Zip Repo", (sp / "cleaned" / "arsiv-repo" / "arsiv-repo.md").read_text(encoding="utf-8"))
        # .env içeriği cleaned/ ve indekse girmez
        for f in [sp / "cleaned" / "arsiv-repo" / "arsiv-repo.md", sp / "index" / "symbols.tsv",
                  sp / "index" / "repo_map.md"]:
            if f.is_file():
                self.assertNotIn("ZIP_GIZLI_DEGER", f.read_text(encoding="utf-8"), f.name)

        # aynı adlı ikinci zip → slug çakışması -2 (tek kök olmadığından kök kırpılmaz)
        self._zip_yaz(inbox / "arsiv-repo.zip", {"src/b.py": "def ikinci():\n    return 1\n",
                                                  "README.md": "# İkinci\n"})
        res2 = KG.stage_intake(self.ctx, {}, {}, 2)
        self.assertIn("repo=1", res2["note"])
        self.assertTrue((sp / "sources" / "repos" / "arsiv-repo-2" / "src" / "b.py").is_file())
        self.assertTrue((sp / "sources" / "repos" / "arsiv-repo-2.zip").is_file())

        # bozuk zip → rejected/on_kontrol + yarım klasör temizlenir
        write(inbox / "bozuk.zip", "bu bir zip değil")
        res3 = KG.stage_intake(self.ctx, {}, {}, 3)
        self.assertIn("red=1", res3["note"])
        self.assertIn("desteklenmeyen=0", res3["note"])
        self.assertTrue((sp / "sources" / "raw" / "rejected" / "on_kontrol" / "bozuk.zip").is_file())
        self.assertFalse((sp / "sources" / "repos" / "bozuk").exists())
        self.assertFalse((sp / "sources" / "raw" / "bozuk.zip").exists())
        self.assertIn("RED gecersiz zip", (sp / "outputs" / "logs" / "grind.log").read_text(encoding="utf-8"))

    def test_bilinmeyen_uzanti_raw_ve_ikili_katalog(self):
        inbox, sp = self.inbox, self.space
        write(inbox / "tuhaf.xyz", "tanınmayan uzantı metni")
        (inbox / "veri.bin").write_bytes(b"\x01\x02\x00\xff" * 8)
        res = KG.stage_intake(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["note"], "alinan=2 kopya=0 red=0 desteklenmeyen=0")
        self.assertTrue((sp / "sources" / "raw" / "tuhaf.xyz").is_file())
        self.assertTrue((sp / "sources" / "raw" / "veri.bin").is_file())
        self.assertFalse((inbox / "_desteklenmeyen").exists())
        log = (sp / "outputs" / "logs" / "grind.log").read_text(encoding="utf-8")
        self.assertIn("intake: alindi (bilinmeyen uzanti, ikili katalog adayi): tuhaf.xyz", log)
        self.assertIn("intake: alindi (bilinmeyen uzanti, ikili katalog adayi): veri.bin", log)
        # metin_donustur.isle bilinmeyen uzantılar için ikili katalog sayfası yazar (kind "binary")
        r = MD.isle(sp, sessiz=True)
        self.assertEqual(r["hatali"], 0, r)
        for slug, ad in (("tuhaf", "tuhaf.xyz"), ("veri", "veri.bin")):
            md = sp / "cleaned" / slug / f"{slug}.md"
            self.assertTrue(md.is_file(), slug)
            meta = json.loads((sp / "cleaned" / slug / "_meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["kind"], "binary", slug)
            self.assertIn(f"# {ad}", md.read_text(encoding="utf-8"))

    def test_karmasik_inbox_hepsi_islenir(self):
        import gorsel_donustur as GD
        inbox, sp = self.inbox, self.space
        write(inbox / "ayar.json", '{"ad": "deneme", "surum": 1}\n')           # genel metin
        (inbox / "resim.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 24)     # görsel (mock açıklama)
        write(inbox / "kod.py", "def karmasik(a):\n    return a + 1\n")
        write(inbox / "notlar.txt", "merhaba dünya\n")
        self._zip_yaz(inbox / "paket.zip", {
            "paket/src/lib.py": "def zip_func():\n    return 7\n",
            "paket/README.md": "# Paket\n",
            "paket/.env": "COK_GIZLI_MIXED=zip-ici\n",
        })
        (inbox / "veri.bin").write_bytes(b"\x00\x01bilinmeyen-ikili")
        write(inbox / ".env", "COK_GIZLI_MIXED=kok-dizin\n")                    # gizli → red
        (inbox / "bos.txt").write_bytes(b"")                                    # boş → red

        res = KG.stage_intake(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["note"], "alinan=5 kopya=0 red=2 desteklenmeyen=0 repo=1")
        self.assertEqual(KG.inbox_pending_items(inbox), [])
        for ad in ("ayar.json", "resim.png", "kod.py", "notlar.txt", "veri.bin"):
            self.assertTrue((sp / "sources" / "raw" / ad).is_file(), ad)
        self.assertFalse((sp / "sources" / "raw" / "paket.zip").exists())
        self.assertTrue((sp / "sources" / "repos" / "paket" / "src" / "lib.py").is_file())
        self.assertTrue((sp / "sources" / "repos" / "paket.zip").is_file())
        self.assertTrue((sp / "sources" / "raw" / "rejected" / "gizli" / ".env").is_file())
        self.assertTrue((sp / "sources" / "raw" / "rejected" / "on_kontrol" / "bos.txt").is_file())
        self.assertFalse((inbox / "_desteklenmeyen").exists())

        tanim = {"metin": "Görselde mavi bir daire ve \"DENEME\" yazısı var.", "hata": None,
                 "meta": {"format": "PNG", "width": 1, "height": 1, "ext": ".png", "bytes": 32}}
        with mock.patch.object(GD, "aciklama_uret", return_value=tanim) as m_gorsel:
            r_m = MD.isle(sp, sessiz=True)
            r_k = KD.isle(sp, sessiz=True)
            r_r = RD.isle(sp, sessiz=True)
        self.assertTrue(m_gorsel.called)
        self.assertEqual(r_m["hatali"], 0, r_m)
        self.assertEqual(r_k.get("hatali", 0), 0, r_k)
        self.assertEqual(r_r.get("durum"), "ok", r_r)

        def meta(slug):
            return json.loads((sp / "cleaned" / slug / "_meta.json").read_text(encoding="utf-8"))

        self.assertEqual(meta("ayar")["kind"], "text")
        self.assertIn("deneme", (sp / "cleaned" / "ayar" / "ayar.md").read_text(encoding="utf-8"))
        self.assertEqual(meta("resim")["kind"], "image")
        self.assertIn("Görselde mavi bir daire", (sp / "cleaned" / "resim" / "resim.md").read_text(encoding="utf-8"))
        self.assertEqual(meta("kod")["kind"], "py")
        self.assertEqual(meta("notlar")["kind"], "book")
        self.assertEqual(meta("veri")["kind"], "binary")
        self.assertEqual(meta("paket")["kind"], "repo")
        sym = (sp / "index" / "symbols.tsv").read_text(encoding="utf-8")
        self.assertTrue(any(ln.startswith("paket\t") and "zip_func" in ln for ln in sym.splitlines()))
        self.assertTrue(any(ln.startswith("kod\t") and "karmasik" in ln for ln in sym.splitlines()))
        # .env içerikleri (kök + zip içi) hiçbir cleaned dosyasına girmez
        for md in (sp / "cleaned").glob("*/*.md"):
            icerik = md.read_text(encoding="utf-8")
            self.assertNotIn("COK_GIZLI_MIXED", icerik, md.name)

    def test_xls_ole_denetleme_haric_kabul(self):
        """`.xls` eski OLE başlığı taşır: gizlilik_tara.dosya_denetle ÇAĞRILMAMALI (denetim intake_dogrula'da)."""
        sp, inbox = self.space, self.inbox
        (inbox / "eski.xls").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 32)
        import gizlilik_tara
        import ofis_donustur
        with mock.patch.object(ofis_donustur, "intake_dogrula", return_value=(True, "ok")) as m_of, \
                mock.patch.object(gizlilik_tara, "dosya_denetle", side_effect=AssertionError("xls icin cagrilmamali")):
            res = KG.stage_intake(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["note"], "alinan=1 kopya=0 red=0 desteklenmeyen=0")
        self.assertTrue(m_of.called)
        self.assertTrue((sp / "sources" / "raw" / "eski.xls").is_file())

    # --- 8. tur: arşiv/repo içi belge yönlendirme, iç içe zip, tar.gz, gz, 7z ---
    def _xlsx_bytes(self, ad="tablo.xlsx") -> bytes:
        p = self.tmp / ad
        make_xlsx(p, ornek_xlsx_sheets())
        return p.read_bytes()

    def _zip_bytes(self, uyeler: dict) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for ad, veri in uyeler.items():
                z.writestr(ad, veri)
        return buf.getvalue()

    def test_zip_ici_belgeler_ve_ic_ice_zip_convert(self):
        import gorsel_donustur as GD
        sp, inbox = self.space, self.inbox
        xlsx = self._xlsx_bytes()
        ic_zip = self._zip_bytes({"ic/ek.xlsx": xlsx})
        (inbox / "belgeli.zip").write_bytes(self._zip_bytes({
            "proje/tablo.xlsx": xlsx,
            "proje/belge.pdf": b"%PDF-1.4 sahte pdf",
            "proje/resim.png": b"\x89PNG\r\n\x1a\n" + b"x" * 24,
            "proje/src/app.py": "def zip_fonk(x):\n    return x + 1\n",
            "proje/ic.zip": ic_zip,
            "proje/.env": "BELGE_GIZLI=1\n",
        }))
        res = KG.stage_intake(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["note"], "alinan=0 kopya=0 red=0 desteklenmeyen=0 repo=1 ic_belge=4")
        raw, repos = sp / "sources" / "raw", sp / "sources" / "repos"
        for ad in ("belgeli__tablo.xlsx", "belgeli__belge.pdf", "belgeli__resim.png",
                   "belgeli__ic__ek.xlsx"):
            self.assertTrue((raw / ad).is_file(), ad)
        self.assertFalse((raw / "belgeli.zip").exists())
        self.assertFalse((raw / ".env").exists())
        self.assertTrue((repos / "belgeli.zip").is_file())
        self.assertTrue((repos / "belgeli" / "src" / "app.py").is_file())
        self.assertTrue((repos / "belgeli" / "ic" / "ek.xlsx").is_file())
        log = (sp / "outputs" / "logs" / "grind.log").read_text(encoding="utf-8")
        self.assertIn("intake: zip içi belge → raw: belgeli/tablo.xlsx -> sources/raw/belgeli__tablo.xlsx", log)
        self.assertIn("intake: zip içi belge → raw: belgeli/ic/ek.xlsx -> sources/raw/belgeli__ic__ek.xlsx", log)
        self.assertIn("iç içe zip açıldı: belgeli/ic.zip", log)
        self.assertIn("intake: zip alindi: belgeli.zip -> sources/repos/belgeli/", log)

        tanim = {"metin": "Belgede mavi bir grafik ve \"DENEME\" yazısı var.", "hata": None,
                 "meta": {"format": "PNG", "width": 1, "height": 1, "ext": ".png", "bytes": 32}}
        with mock.patch.object(GD, "aciklama_uret", return_value=tanim) as m_g:
            r_m = MD.isle(sp, sessiz=True)
            r_k = KD.isle(sp, sessiz=True)
            r_r = RD.isle(sp, sessiz=True)
        self.assertTrue(m_g.called)
        self.assertEqual(r_m["hatali"], 0, r_m)
        self.assertEqual(r_k.get("hatali", 0), 0, r_k)
        self.assertEqual(r_r.get("durum"), "ok", r_r)

        def meta(slug):
            return json.loads((sp / "cleaned" / slug / "_meta.json").read_text(encoding="utf-8"))

        self.assertEqual(meta("belgeli-tablo")["kind"], "xlsx")
        self.assertIn("Formuller", (sp / "cleaned" / "belgeli-tablo" / "belgeli-tablo.md").read_text(encoding="utf-8"))
        self.assertEqual(meta("belgeli-ic-ek")["kind"], "xlsx")
        self.assertEqual(meta("belgeli-resim")["kind"], "image")
        self.assertIn("mavi bir grafik", (sp / "cleaned" / "belgeli-resim" / "belgeli-resim.md").read_text(encoding="utf-8"))
        self.assertEqual(meta("belgeli")["kind"], "repo")
        sym = (sp / "index" / "symbols.tsv").read_text(encoding="utf-8")
        self.assertTrue(any(ln.startswith("belgeli\t") and "zip_fonk" in ln for ln in sym.splitlines()))
        for md in (sp / "cleaned").glob("*/*.md"):
            self.assertNotIn("BELGE_GIZLI", md.read_text(encoding="utf-8"), md.name)

    def test_repo_klasoru_ici_belge_ve_ic_ice_zip(self):
        sp, inbox = self.space, self.inbox
        xlsx = self._xlsx_bytes()
        repo = inbox / "Belgeli Repo"
        repo.mkdir(parents=True)
        (repo / "tablo.xlsx").write_bytes(xlsx)
        (repo / "resim.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 16)
        write(repo / "src" / "app.py", "def repo_fonk():\n    return 2\n")
        (repo / "ic.zip").write_bytes(self._zip_bytes({"ic/ek.xlsx": xlsx}))
        write(repo / ".env", "REPO_GIZLI=1\n")
        res = KG.stage_intake(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["note"], "alinan=0 kopya=0 red=0 desteklenmeyen=0 repo=1 ic_belge=3")
        raw, repos = sp / "sources" / "raw", sp / "sources" / "repos"
        for ad in ("belgeli-repo__tablo.xlsx", "belgeli-repo__resim.png", "belgeli-repo__ic__ek.xlsx"):
            self.assertTrue((raw / ad).is_file(), ad)
        # orijinaller repo klasöründe kalır; iç içe zip açıldı
        self.assertTrue((repos / "belgeli-repo" / "tablo.xlsx").is_file())
        self.assertTrue((repos / "belgeli-repo" / "ic" / "ek.xlsx").is_file())
        log = (sp / "outputs" / "logs" / "grind.log").read_text(encoding="utf-8")
        self.assertIn("repo alindi: Belgeli Repo -> sources/repos/belgeli-repo/", log)
        self.assertIn("zip içi belge → raw: belgeli-repo/tablo.xlsx -> sources/raw/belgeli-repo__tablo.xlsx", log)
        self.assertIn("iç içe zip açıldı: belgeli-repo/ic.zip", log)

    def test_tar_gz_gz_7z_ve_bozuk_tar(self):
        import gorsel_donustur as GD
        sp, inbox = self.space, self.inbox
        xlsx = self._xlsx_bytes()
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            for ad, veri in (("proje/tablo.xlsx", xlsx),
                             ("proje/resim.png", b"\x89PNG\r\n\x1a\n" + b"x" * 16),
                             ("proje/src/a.py", b"def a():\n    return 1\n"),
                             ("proje/README.md", b"# x\n")):
                ti = tarfile.TarInfo(ad)
                ti.size = len(veri)
                tf.addfile(ti, io.BytesIO(veri))
            kotu = tarfile.TarInfo("../kotu.txt")
            kotu.size = 3
            tf.addfile(kotu, io.BytesIO(b"kot"))
            link = tarfile.TarInfo("proje/link")
            link.type = tarfile.SYMTYPE
            link.linkname = "/etc/passwd"
            tf.addfile(link)
        (inbox / "arsiv.tar.gz").write_bytes(buf.getvalue())
        (inbox / "veri.xml.gz").write_bytes(gzip.compress(b"<kok><deger>42</deger></kok>"))
        (inbox / "dosya.xyz").write_bytes(b"taninmayan-ikili-icerik")
        (inbox / "bozuk.tar").write_bytes(b"bu tar degil")
        res = KG.stage_intake(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["note"], "alinan=2 kopya=0 red=1 desteklenmeyen=0 repo=1 ic_belge=2")
        raw, repos = sp / "sources" / "raw", sp / "sources" / "repos"
        self.assertTrue((repos / "arsiv" / "tablo.xlsx").is_file())
        self.assertTrue((repos / "arsiv" / "src" / "a.py").is_file())
        self.assertTrue((repos / "arsiv.tar.gz").is_file())
        self.assertFalse((repos / "arsiv" / "kotu.txt").exists())
        self.assertFalse((repos / "arsiv" / "link").exists())
        self.assertTrue((raw / "arsiv__tablo.xlsx").is_file())
        self.assertTrue((raw / "arsiv__resim.png").is_file())
        self.assertEqual((raw / "veri.xml").read_text(encoding="utf-8"), "<kok><deger>42</deger></kok>")
        self.assertTrue((raw / "dosya.xyz").is_file())
        self.assertTrue((raw / "rejected" / "on_kontrol" / "bozuk.tar").is_file())
        self.assertFalse((repos / "bozuk").exists())
        log = (sp / "outputs" / "logs" / "grind.log").read_text(encoding="utf-8")
        self.assertIn("intake: tar alindi: arsiv.tar.gz -> sources/repos/arsiv/", log)
        self.assertIn("intake: gz alindi: veri.xml.gz -> sources/raw/veri.xml", log)
        self.assertIn("bilinmeyen uzanti, ikili katalog adayi): dosya.xyz", log)
        self.assertIn("RED gecersiz tar", log)

        tanim = {"metin": "Tar içindeki görselin açıklaması.", "hata": None,
                 "meta": {"format": "PNG", "width": 1, "height": 1, "ext": ".png", "bytes": 24}}
        with mock.patch.object(GD, "aciklama_uret", return_value=tanim):
            r_m = MD.isle(sp, sessiz=True)
            r_r = RD.isle(sp, sessiz=True)
        self.assertEqual(r_m["hatali"], 0, r_m)
        self.assertEqual(r_r.get("durum"), "ok", r_r)

        def meta(slug):
            return json.loads((sp / "cleaned" / slug / "_meta.json").read_text(encoding="utf-8"))

        self.assertEqual(meta("veri")["kind"], "text")
        self.assertIn("42", (sp / "cleaned" / "veri" / "veri.md").read_text(encoding="utf-8"))
        self.assertEqual(meta("dosya")["kind"], "binary")       # .xyz → bilinmeyen → ikili katalog
        self.assertEqual(meta("arsiv-tablo")["kind"], "xlsx")
        self.assertEqual(meta("arsiv-resim")["kind"], "image")
        self.assertEqual(meta("arsiv")["kind"], "repo")
        self.assertTrue((sp / "index" / "symbols.tsv").is_file())

    # --- C2: .7z/.rar (7z.exe), iç içe arşiv derinliği 3, zip→tar.gz→gz ---
    def _7z_uret(self, kaynak: Path, hedef: Path, tur: str = "7z") -> Path:
        exe = KG._7z_exe()
        r = subprocess.run([exe, "a", f"-t{tur}", "-bd", "-bso0", "-bsp0", str(hedef), kaynak.name],
                           cwd=str(kaynak.parent), capture_output=True, timeout=120)
        self.assertEqual(r.returncode, 0, (r.stdout or b"")[-300:] + (r.stderr or b"")[-300:])
        return hedef

    @unittest.skipUnless(KG._7z_exe(), "7z.exe yok")
    def test_7z_intake_convert_limit_ve_bozuk_rar(self):
        import gorsel_donustur as GD
        sp, inbox = self.space, self.inbox
        xlsx = self._xlsx_bytes()
        src = self.tmp / "k7kaynak" / "icerik"
        (src / "src").mkdir(parents=True)
        (src / "tablo.xlsx").write_bytes(xlsx)
        (src / "resim.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 16)
        write(src / "src" / "app.py", "def yedi_fonk(x):\n    return x * 7\n")
        write(src / ".env", "YEDI_GIZLI=1\n")
        arsiv = self._7z_uret(src, self.tmp / "paketli.7z")
        shutil.copyfile(arsiv, inbox / "paketli.7z")
        res = KG.stage_intake(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["note"], "alinan=0 kopya=0 red=0 desteklenmeyen=0 repo=1 ic_belge=2")
        raw, repos = sp / "sources" / "raw", sp / "sources" / "repos"
        self.assertTrue((repos / "paketli" / "tablo.xlsx").is_file())
        self.assertTrue((repos / "paketli" / "src" / "app.py").is_file())
        self.assertTrue((repos / "paketli.7z").is_file())
        self.assertFalse((raw / "paketli.7z").exists())
        self.assertTrue((raw / "paketli__tablo.xlsx").is_file())
        self.assertTrue((raw / "paketli__resim.png").is_file())
        log = (sp / "outputs" / "logs" / "grind.log").read_text(encoding="utf-8")
        self.assertIn("intake: 7z alindi: paketli.7z -> sources/repos/paketli/", log)
        # limit parametreleri + artık kalmama
        lim = self.tmp / "k7limit"
        lim.mkdir()
        with self.assertRaises(ValueError):
            KG._7z_coz(arsiv, lim / "a", max_uyeler=1)
        with self.assertRaises(ValueError):
            KG._7z_coz(arsiv, lim / "b", max_boyut_mb=0)
        self.assertFalse((lim / "a").exists())
        self.assertFalse((lim / "b").exists())
        self.assertEqual(list(lim.glob("*.tmp7z_*")), [])
        # bozuk 7z + sahte rar → on_kontrol
        (inbox / "bozuk.7z").write_bytes(b"bu 7z degil" + bytes(range(64)))
        (inbox / "sahte.rar").write_bytes(b"Rar! sahte" + bytes(range(64)))
        res2 = KG.stage_intake(self.ctx, {}, {}, 2)
        self.assertIn("red=2", res2["note"])
        self.assertTrue((raw / "rejected" / "on_kontrol" / "bozuk.7z").is_file())
        self.assertTrue((raw / "rejected" / "on_kontrol" / "sahte.rar").is_file())
        self.assertFalse((repos / "bozuk").exists())
        log2 = (sp / "outputs" / "logs" / "grind.log").read_text(encoding="utf-8")
        self.assertIn("RED gecersiz 7z", log2)
        self.assertIn("RED gecersiz rar", log2)
        # convert (mock görsel) → cleaned xlsx/image/repo
        tanim = {"metin": "7z içindeki görsel açıklaması.", "hata": None,
                 "meta": {"format": "PNG", "width": 1, "height": 1, "ext": ".png", "bytes": 32}}
        with mock.patch.object(GD, "aciklama_uret", return_value=tanim):
            r_m = MD.isle(sp, sessiz=True)
            r_k = KD.isle(sp, sessiz=True)
            r_r = RD.isle(sp, sessiz=True)
        self.assertEqual(r_m["hatali"], 0, r_m)
        self.assertEqual(r_k.get("hatali", 0), 0, r_k)
        self.assertEqual(r_r.get("durum"), "ok", r_r)

        def meta(slug):
            return json.loads((sp / "cleaned" / slug / "_meta.json").read_text(encoding="utf-8"))

        self.assertEqual(meta("paketli-tablo")["kind"], "xlsx")
        self.assertEqual(meta("paketli-resim")["kind"], "image")
        self.assertEqual(meta("paketli")["kind"], "repo")
        sym = (sp / "index" / "symbols.tsv").read_text(encoding="utf-8")
        self.assertTrue(any(ln.startswith("paketli\t") and "yedi_fonk" in ln for ln in sym.splitlines()))
        for md in (sp / "cleaned").glob("*/*.md"):
            self.assertNotIn("YEDI_GIZLI", md.read_text(encoding="utf-8"), md.name)

    def test_7z_yoksa_katalog_ve_ikili_donusum(self):
        sp, inbox = self.space, self.inbox
        (inbox / "arsiv.7z").write_bytes(b"7z\xbc\xaf\x27\x1c sahte")
        with mock.patch.object(KG, "_7z_exe", return_value=None):
            res = KG.stage_intake(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["note"], "alinan=1 kopya=0 red=0 desteklenmeyen=0")
        raw = sp / "sources" / "raw"
        self.assertTrue((raw / "arsiv.7z").is_file())
        self.assertFalse((sp / "sources" / "repos" / "arsiv").exists())
        log = (sp / "outputs" / "logs" / "grind.log").read_text(encoding="utf-8")
        self.assertIn("UYARI: 7z yok, arşiv katalog olarak alındı: arsiv.7z", log)
        r = MD.isle(sp, sessiz=True)
        self.assertEqual(r["hatali"], 0, r)
        meta = json.loads((sp / "cleaned" / "arsiv" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["kind"], "binary")

    def test_ic_ice_zip_3_seviye_4_sinir(self):
        sp, inbox = self.space, self.inbox
        ic5 = self._zip_bytes({"bes.txt": "besinci seviye"})
        ic4 = self._zip_bytes({"ic5.zip": ic5, "dort.txt": "dort"})
        ic3 = self._zip_bytes({"ic4.zip": ic4})
        ic2 = self._zip_bytes({"ic3.zip": ic3})
        (inbox / "zincir.zip").write_bytes(self._zip_bytes({"ic2.zip": ic2, "kok.txt": "kok"}))
        res = KG.stage_intake(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["note"], "alinan=0 kopya=0 red=0 desteklenmeyen=0 repo=1")
        base = sp / "sources" / "repos" / "zincir"
        self.assertTrue((base / "kok.txt").is_file())
        self.assertTrue((base / "ic2" / "ic3" / "ic4" / "dort.txt").is_file())
        # 4. seviye arşiv (ic2/ic3/ic4/ic5.zip) açılmaz; sınır dokümante
        self.assertTrue((base / "ic2" / "ic3" / "ic4" / "ic5.zip").is_file())
        self.assertEqual(list(base.rglob("bes.txt")), [])
        log = (sp / "outputs" / "logs" / "grind.log").read_text(encoding="utf-8")
        self.assertEqual(log.count("intake: iç içe zip açıldı:"), 3)   # ic2, ic3, ic4

    def test_zip_icinde_tar_gz_ve_gz_xlsx_rawa(self):
        sp, inbox = self.space, self.inbox
        xlsx = self._xlsx_bytes()
        tar_buf = io.BytesIO()
        with tarfile.open(fileobj=tar_buf, mode="w:gz") as tf:
            for ad, veri in (("tablo.xlsx", xlsx), ("alt/ek.xlsx.gz", gzip.compress(xlsx))):
                ti = tarfile.TarInfo(ad)
                ti.size = len(veri)
                tf.addfile(ti, io.BytesIO(veri))
        (inbox / "karisik.zip").write_bytes(self._zip_bytes({"paket.tar.gz": tar_buf.getvalue()}))
        res = KG.stage_intake(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["note"], "alinan=0 kopya=0 red=0 desteklenmeyen=0 repo=1 ic_belge=2")
        raw, repos = sp / "sources" / "raw", sp / "sources" / "repos"
        self.assertTrue((repos / "karisik" / "paket" / "tablo.xlsx").is_file())
        self.assertTrue((repos / "karisik" / "paket" / "alt" / "ek.xlsx").is_file())
        self.assertTrue((raw / "karisik__paket__tablo.xlsx").is_file())
        self.assertTrue((raw / "karisik__paket__alt__ek.xlsx").is_file())
        log = (sp / "outputs" / "logs" / "grind.log").read_text(encoding="utf-8")
        self.assertIn("intake: iç içe tar açıldı: karisik/paket.tar.gz -> paket/", log)
        self.assertIn("intake: iç içe gz açıldı: karisik/paket/alt/ek.xlsx.gz -> paket/alt/ek.xlsx", log)

    # --- M12: .tar.bz2/.tbz2/.tbz/.tar.xz/.txz + tek dosya .bz2/.xz ---
    def test_tar_bz2_xz_ve_tek_bz2_xz_convert(self):
        import gorsel_donustur as GD
        sp, inbox = self.space, self.inbox
        xlsx = self._xlsx_bytes()
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:bz2") as tf:
            for ad, veri in (("proje/tablo.xlsx", xlsx),
                             ("proje/resim.png", b"\x89PNG\r\n\x1a\n" + b"x" * 16),
                             ("proje/src/app.py", b"def bz_fonk(x):\n    return x + 2\n")):
                ti = tarfile.TarInfo(ad)
                ti.size = len(veri)
                tf.addfile(ti, io.BytesIO(veri))
        (inbox / "belgeli.tar.bz2").write_bytes(buf.getvalue())
        buf2 = io.BytesIO()
        with tarfile.open(fileobj=buf2, mode="w:xz") as tf:
            veri = b"%PDF-1.4 sahte"
            ti = tarfile.TarInfo("proje/belge.pdf")
            ti.size = len(veri)
            tf.addfile(ti, io.BytesIO(veri))
        (inbox / "paket.tar.xz").write_bytes(buf2.getvalue())
        (inbox / "veri.xml.bz2").write_bytes(bz2.compress(b"<kok><deger>7</deger></kok>"))
        (inbox / "notlar.txt.xz").write_bytes(lzma.compress("xz metni burada".encode("utf-8")))
        res = KG.stage_intake(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["note"], "alinan=2 kopya=0 red=0 desteklenmeyen=0 repo=2 ic_belge=3")
        raw, repos = sp / "sources" / "raw", sp / "sources" / "repos"
        self.assertTrue((repos / "belgeli" / "tablo.xlsx").is_file())
        self.assertTrue((repos / "belgeli.tar.bz2").is_file())
        self.assertTrue((repos / "paket" / "belge.pdf").is_file())
        self.assertTrue((repos / "paket.tar.xz").is_file())
        self.assertTrue((raw / "belgeli__tablo.xlsx").is_file())
        self.assertTrue((raw / "belgeli__resim.png").is_file())
        self.assertTrue((raw / "paket__belge.pdf").is_file())
        self.assertEqual((raw / "veri.xml").read_text(encoding="utf-8"), "<kok><deger>7</deger></kok>")
        self.assertEqual((raw / "notlar.txt").read_text(encoding="utf-8"), "xz metni burada")
        # tek dosya sıkıştırma limiti: küçük max_bayt → ValueError, geçici/yarım dosya yok
        lim = self.tmp / "teklimit"
        lim.mkdir()
        bz_src = raw / "_arsivler" / "veri.xml.bz2"
        xz_src = raw / "_arsivler" / "notlar.txt.xz"
        with self.assertRaises(ValueError):
            KG._bz2_ac(bz_src, lim, max_bayt=5)
        with self.assertRaises(ValueError):
            KG._xz_ac(xz_src, lim, max_bayt=5)
        self.assertEqual(list(lim.iterdir()), [])
        # convert (mock görsel) → cleaned xlsx/image/text/book/repo
        tanim = {"metin": "bz2 görsel açıklaması.", "hata": None,
                 "meta": {"format": "PNG", "width": 1, "height": 1, "ext": ".png", "bytes": 32}}
        with mock.patch.object(GD, "aciklama_uret", return_value=tanim):
            r_m = MD.isle(sp, sessiz=True)
            r_k = KD.isle(sp, sessiz=True)
            r_r = RD.isle(sp, sessiz=True)
        self.assertEqual(r_m["hatali"], 0, r_m)
        self.assertEqual(r_k.get("hatali", 0), 0, r_k)
        self.assertEqual(r_r.get("durum"), "ok", r_r)

        def meta(slug):
            return json.loads((sp / "cleaned" / slug / "_meta.json").read_text(encoding="utf-8"))

        self.assertEqual(meta("belgeli-tablo")["kind"], "xlsx")
        self.assertEqual(meta("belgeli-resim")["kind"], "image")
        self.assertEqual(meta("veri")["kind"], "text")
        self.assertIn("7", (sp / "cleaned" / "veri" / "veri.md").read_text(encoding="utf-8"))
        self.assertEqual(meta("notlar")["kind"], "book")
        self.assertEqual(meta("belgeli")["kind"], "repo")
        sym = (sp / "index" / "symbols.tsv").read_text(encoding="utf-8")
        self.assertTrue(any(ln.startswith("belgeli\t") and "bz_fonk" in ln for ln in sym.splitlines()))
        # bozuk .tar.bz2 → on_kontrol
        (inbox / "bozuk.tar.bz2").write_bytes(b"bu bz2 degil " + bytes(range(64)))
        res2 = KG.stage_intake(self.ctx, {}, {}, 2)
        self.assertIn("red=1", res2["note"])
        self.assertTrue((raw / "rejected" / "on_kontrol" / "bozuk.tar.bz2").is_file())
        self.assertFalse((repos / "bozuk").exists())
        log = (sp / "outputs" / "logs" / "grind.log").read_text(encoding="utf-8")
        self.assertIn("intake: tar alindi: belgeli.tar.bz2 -> sources/repos/belgeli/", log)
        self.assertIn("intake: tar alindi: paket.tar.xz -> sources/repos/paket/", log)
        self.assertIn("intake: bz2 alindi: veri.xml.bz2 -> sources/raw/veri.xml", log)
        self.assertIn("intake: xz alindi: notlar.txt.xz -> sources/raw/notlar.txt", log)
        self.assertIn("RED gecersiz tar", log)

    def test_zip_icinde_tar_bz2_ve_tek_bz2(self):
        sp, inbox = self.space, self.inbox
        xlsx = self._xlsx_bytes()
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:bz2") as tf:
            ti = tarfile.TarInfo("tablo.xlsx")
            ti.size = len(xlsx)
            tf.addfile(ti, io.BytesIO(xlsx))
        (inbox / "karisik2.zip").write_bytes(self._zip_bytes({
            "paket.tar.bz2": buf.getvalue(),
            "veri.xml.bz2": bz2.compress(b"<x>9</x>"),
        }))
        res = KG.stage_intake(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["note"], "alinan=0 kopya=0 red=0 desteklenmeyen=0 repo=1 ic_belge=1")
        raw, repos = sp / "sources" / "raw", sp / "sources" / "repos"
        self.assertTrue((repos / "karisik2" / "paket" / "tablo.xlsx").is_file())
        self.assertTrue((repos / "karisik2" / "veri.xml").is_file())
        self.assertTrue((raw / "karisik2__paket__tablo.xlsx").is_file())
        log = (sp / "outputs" / "logs" / "grind.log").read_text(encoding="utf-8")
        self.assertIn("intake: iç içe tar açıldı: karisik2/paket.tar.bz2 -> paket/", log)
        self.assertIn("intake: iç içe bz2 açıldı: karisik2/veri.xml.bz2 -> veri.xml", log)


# --------------------------------------------------------------------------- #
# 3) Grinder convert / norm / cards akışı (run_script monkeypatch)
# --------------------------------------------------------------------------- #
class StageFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_ent_flow_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.space = self.tmp / "space"
        for d in ("sources/raw", "cleaned", "index/vector", "index/fact_cards", "outputs/logs", "inbox"):
            (self.space / d).mkdir(parents=True, exist_ok=True)
        self.scripts = self.tmp / "scripts"
        self.scripts.mkdir()
        self.ctx = make_ctx(self.space, self.scripts)
        self._old_run = KG.run_script
        self.addCleanup(setattr, KG, "run_script", self._old_run)

    def _dummy(self, *names):
        for n in names:
            (self.scripts / n).write_text("# dummy\n", encoding="utf-8")

    def _patch(self, results=None):
        calls = []
        results = results or {}

        def fake(script, args, env, timeout_s, log, tag=""):
            name = Path(script).name
            calls.append((name, [str(a) for a in args]))
            r = results.get(name, {"ok": True, "rc": 0, "note": "tamam", "error": False})
            return dict(r)

        KG.run_script = fake
        return calls

    # --- convert -------------------------------------------------------------
    def test_convert_alt_adimlari_sirayla_ve_tamam(self):
        self._dummy("marker_runner.py", "metin_donustur.py", "kod_donustur.py", "repo_donustur.py",
                    "medya_donustur.py")
        calls = self._patch()
        res = KG.stage_convert(self.ctx, {}, {}, 1)
        self.assertEqual(res, {"ok": True, "rc": 0, "note": "tamam", "error": False})
        self.assertEqual([c[0] for c in calls],
                         ["marker_runner.py", "metin_donustur.py", "kod_donustur.py", "repo_donustur.py",
                          "medya_donustur.py"])
        space_s = str(self.space.resolve())
        self.assertEqual(calls[0][1], [])
        self.assertEqual(calls[1][1], [space_s])
        self.assertEqual(calls[2][1], [space_s])
        self.assertEqual(calls[3][1], [space_s])
        self.assertEqual(calls[4][1], [space_s])

    def test_convert_eksik_kod_repo_scripti_atlanir(self):
        self._dummy("marker_runner.py", "metin_donustur.py")
        calls = self._patch()
        res = KG.stage_convert(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"])
        self.assertEqual(res["note"], "tamam")
        self.assertEqual([c[0] for c in calls], ["marker_runner.py", "metin_donustur.py"])
        # yalnız medya_donustur.py varsa (kod/repo yok) yine çağrılır
        self._dummy("medya_donustur.py")
        calls = self._patch()
        res2 = KG.stage_convert(self.ctx, {}, {}, 2)
        self.assertTrue(res2["ok"])
        self.assertEqual([c[0] for c in calls], ["marker_runner.py", "metin_donustur.py", "medya_donustur.py"])

    def test_convert_hatalari_birlestirir(self):
        self._dummy("marker_runner.py", "metin_donustur.py", "kod_donustur.py", "repo_donustur.py",
                    "medya_donustur.py")
        self._patch({
            "metin_donustur.py": {"ok": False, "rc": 4, "note": "metin patladi", "error": True},
            "kod_donustur.py": {"ok": False, "rc": 2, "note": "kod patladi", "error": True},
            "medya_donustur.py": {"ok": False, "rc": 7, "note": "medya patladi", "error": True},
        })
        res = KG.stage_convert(self.ctx, {}, {}, 1)
        self.assertFalse(res["ok"])
        self.assertEqual(res["rc"], 4)
        self.assertTrue(res["error"])
        self.assertIn("metin: metin patladi", res["note"])
        self.assertIn("kod: kod patladi", res["note"])
        self.assertIn("medya: medya patladi", res["note"])
        self.assertNotIn("pdf:", res["note"])
        self.assertNotIn("repo:", res["note"])

    def test_convert_zaman_asimi(self):
        self._dummy("marker_runner.py", "metin_donustur.py")
        self._patch({"marker_runner.py": {"ok": False, "rc": None, "note": "zaman asimi (1 sn)", "error": True}})
        res = KG.stage_convert(self.ctx, {}, {}, 1)
        self.assertFalse(res["ok"])
        self.assertIsNone(res["rc"])
        self.assertIn("zaman asimi", res["note"])
        self.assertIn("pdf:", res["note"])

    # --- norm ----------------------------------------------------------------
    def test_norm_graf_ve_kanit_sayfa(self):
        self._dummy("graf_norm.py", "kanit_sayfa.py")
        calls = self._patch()
        res = KG.stage_norm(self.ctx, {}, {}, 1)
        self.assertEqual(res, {"ok": True, "rc": 0, "note": "tamam", "error": False})
        self.assertEqual([c[0] for c in calls], ["graf_norm.py", "kanit_sayfa.py"])
        self.assertEqual(calls[0][1], [])
        self.assertEqual(calls[1][1], [str(self.space.resolve())])

    def test_norm_kanit_yoksa_eski_davranis_ve_hatalar(self):
        self._dummy("graf_norm.py")
        calls = self._patch()
        res = KG.stage_norm(self.ctx, {}, {}, 1)
        self.assertTrue(res["ok"])
        self.assertEqual([c[0] for c in calls], ["graf_norm.py"])
        # kanit_sayfa hata verirse norm kaydı birlesik raporlar
        self._dummy("kanit_sayfa.py")
        self._patch({"kanit_sayfa.py": {"ok": False, "rc": 3, "note": "kanit patladi", "error": True}})
        res2 = KG.stage_norm(self.ctx, {}, {}, 1)
        self.assertFalse(res2["ok"])
        self.assertEqual(res2["rc"], 3)
        self.assertIn("norm:", res2["note"])
        self.assertIn("kanit: kanit patladi", res2["note"])
        # graf_norm hata verirse kanit_sayfa çağrılmaz
        calls = self._patch({"graf_norm.py": {"ok": False, "rc": 1, "note": "rc=1 | son satir: bozuk", "error": True}})
        res3 = KG.stage_norm(self.ctx, {}, {}, 1)
        self.assertFalse(res3["ok"])
        self.assertEqual([c[0] for c in calls], ["graf_norm.py"])

    # --- cards ---------------------------------------------------------------
    def _cards_hazir(self, slug="kitap-a", icerik="# Kitap A\n\nmetin\n"):
        sp = self.space
        write(sp / "cleaned" / slug / f"{slug}.md", icerik)
        (sp / "index" / "fact_cards" / "cards.npy").write_bytes(b"NPY" * 8)
        write(sp / "index" / "fact_cards" / "cards.jsonl", '{"name": "k"}\n')

    def test_cards_md_sha_degisince_tetiklenir(self):
        self._dummy("build_fact_cards.py", "kart_sayfa.py")
        self._cards_hazir()
        md = self.space / "cleaned" / "kitap-a" / "kitap-a.md"
        eski_sha = hashlib.sha1(md.read_bytes()).hexdigest()
        state = {"cards": {"books": ["kitap-a"], "hashes": {"kitap-a": eski_sha}, "built_at": "2026-12-22T00:00:00"}}
        calls = self._patch()
        # md değişmedi → gerek yok, script çağrılmaz
        res = KG.stage_cards(self.ctx, state, {}, 1)
        self.assertTrue(res["ok"])
        self.assertIsNone(res["rc"])
        self.assertIn("gerek yok", res["note"])
        self.assertEqual(calls, [])
        # md değişti → build_fact_cards + kart_sayfa <space>; state hashes güncellenir
        write(md, "# Kitap A\n\nyeni metin\n")
        yeni_sha = hashlib.sha1(md.read_bytes()).hexdigest()
        self.assertNotEqual(eski_sha, yeni_sha)
        calls = self._patch()
        res2 = KG.stage_cards(self.ctx, state, {}, 2)
        self.assertTrue(res2["ok"], res2)
        self.assertIn("md degisti: kitap-a", res2["note"])
        self.assertIn("yeniden uretildi", res2["note"])
        self.assertEqual([c[0] for c in calls], ["build_fact_cards.py", "kart_sayfa.py"])
        self.assertEqual(calls[1][1], [str(self.space.resolve())])
        self.assertEqual(state["cards"]["hashes"]["kitap-a"], yeni_sha)
        self.assertEqual(state["cards"]["books"], ["kitap-a"])
        st = KG.load_state(self.space)
        self.assertEqual(st["cards"]["hashes"]["kitap-a"], yeni_sha)

    def test_cards_eski_state_hashes_yok_geriye_uyum(self):
        self._dummy("build_fact_cards.py", "kart_sayfa.py")
        self._cards_hazir()
        state = {"cards": {"books": ["kitap-a"], "built_at": "2026-12-22T00:00:00"}}
        calls = self._patch()
        write(self.space / "cleaned" / "kitap-a" / "kitap-a.md", "# Kitap A\n\ndegisti\n")
        res = KG.stage_cards(self.ctx, state, {}, 1)
        self.assertTrue(res["ok"])
        self.assertIn("gerek yok", res["note"])
        self.assertEqual(calls, [])

    def test_cards_kart_sayfa_hatasi_state_guncellemez(self):
        self._dummy("build_fact_cards.py", "kart_sayfa.py")
        self._cards_hazir()
        state = {"cards": {"books": ["baska"], "hashes": {}, "built_at": "x"}}
        self._patch({"kart_sayfa.py": {"ok": False, "rc": 5, "note": "kart patladi", "error": True}})
        res = KG.stage_cards(self.ctx, state, {}, 1)
        self.assertFalse(res["ok"])
        self.assertEqual(res["rc"], 5)
        self.assertIn("kart_sayfa: kart patladi", res["note"])
        self.assertNotIn("kitap-a", state["cards"].get("hashes", {}))


if __name__ == "__main__":
    unittest.main()

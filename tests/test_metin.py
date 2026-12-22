# -*- coding: utf-8 -*-
"""KOVAN metin donusturucu (scripts/metin_donustur.py) birim testleri.

Torch/model GEREKTIRMEZ; stdlib + zipfile ile sentetik .docx uretilir.
Tum kosular gecici mini-space'lerde yapilir (KOVAN_TEST_TMP veya sistem gecici dizini).

Kosu (runtime kokunden):
  python -m unittest tests.test_metin -v
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape as xml_esc

RUNTIME = Path(__file__).resolve().parent.parent
METIN = RUNTIME / "scripts" / "metin_donustur.py"

_env_tmp = os.environ.get("KOVAN_TEST_TMP", "")
if _env_tmp and Path(_env_tmp).is_dir():
    _temp_base = Path(_env_tmp)
else:
    _temp_base = Path(tempfile.gettempdir())

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def load_mod():
    spec = importlib.util.spec_from_file_location("metin_donustur_under_test", str(METIN))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_temp_dir(prefix="metin_test_"):
    return Path(tempfile.mkdtemp(prefix=prefix, dir=str(_temp_base)))


def make_space(root: Path) -> Path:
    for sub in ("sources/raw/rejected", "cleaned", "outputs/logs"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def _p_xml(text, style=None):
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{ppr}<w:r><w:t xml:space=\"preserve\">{xml_esc(text)}</w:t></w:r></w:p>"


def make_docx(path: Path, paragraphs=(), table=None, raw_xml=None) -> None:
    """Sentetik docx: paragraphs=[(metin, stil|None), ...], table=[[hucre,...], ...]."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if raw_xml is None:
        body = ""
        for item in paragraphs:
            if isinstance(item, str):
                body += _p_xml(item)
            else:
                body += _p_xml(item[0], item[1] if len(item) > 1 else None)
        if table:
            rows = []
            for row in table:
                cells = "".join(f"<w:tc>{_p_xml(str(c))}</w:tc>" for c in row)
                rows.append(f"<w:tr>{cells}</w:tr>")
            body += "<w:tbl>" + "".join(rows) + "</w:tbl>"
        raw_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   f'<w:document xmlns:w="{W_NS}"><w:body>{body}</w:body></w:document>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types/>')
        if raw_xml != "":
            z.writestr("word/document.xml", raw_xml)


def page_markers(text: str) -> list:
    """build_vector_index.chunk_book ile ayni regex: [(sayfa_no, metin), ...]."""
    parts = re.split(r"<!--\s*s\.(\d+)\s*-->", text)
    return [(int(parts[i]), parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]


class MetinTestBase(unittest.TestCase):
    def setUp(self):
        self.mod = load_mod()
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.space = make_space(self.tmp / "space")
        self.raw = self.space / "sources" / "raw"
        self.cleaned = self.space / "cleaned"

    def run_main(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = self.mod.main([str(a) for a in args])
        return rc, buf.getvalue()


# --------------------------------------------------------------------------- #
# Donusum kurallari
# --------------------------------------------------------------------------- #
class DonusumTests(MetinTestBase):
    def test_slugify(self):
        s = self.mod.slugify
        self.assertEqual(s("Uçuş Notları"), "ucus-notlari")
        self.assertEqual(s("  Ders_01  Giriş "), "ders-01-giris")
        self.assertEqual(s("Attention Is All You Need"), "attention-is-all-you-need")
        self.assertEqual(s("İstanbul/Ölçüm"), "istanbul-olcum")
        self.assertEqual(s("???"), "belge")
        self.assertEqual(s(""), "belge")

    def test_sayfala_formfeed_and_trailing(self):
        sf = self.mod.sayfala
        self.assertEqual(sf("tek sayfa"), ["tek sayfa"])
        self.assertEqual(sf("a\fb\fc\f"), ["a", "b", "c"])
        self.assertEqual(sf("a\r\nb\fc"), ["a\nb", "c"])
        self.assertEqual(sf("a\f\f"), ["a"])          # sondaki bos sayfalar atilir
        self.assertEqual(sf("a\f\fb"), ["a", "", "b"])  # aradaki bos sayfa korunur

    def test_md_kur_matches_marker_format(self):
        md = self.mod.md_kur("kitap", ["Sayfa bir", "Sayfa iki"])
        self.assertTrue(md.startswith("# kitap\n"))
        self.assertEqual(page_markers(md), [(1, "Sayfa bir"), (2, "Sayfa iki")])

    def test_oku_metin_utf8_sig_and_cp1254(self):
        p1 = self.tmp / "bom.txt"
        p1.write_bytes("\ufeffMerhaba dünya".encode("utf-8"))
        self.assertEqual(self.mod.oku_metin(p1), "Merhaba dünya")
        self.assertFalse(self.mod.oku_metin(p1).startswith("\ufeff"))
        p2 = self.tmp / "eski.txt"
        p2.write_bytes("Türkçe içerik: ğüşiöç".encode("cp1254"))
        self.assertEqual(self.mod.oku_metin(p2), "Türkçe içerik: ğüşiöç")

    def test_docx_metin_paragraph_heading_table(self):
        p = self.tmp / "x.docx"
        make_docx(p, paragraphs=[("Giriş", "Heading1"), ("Merhaba docx", None),
                                 ("İkinci paragraf", None), ("Alt başlık", "Heading2")],
                  table=[["Ad", "Değer"], ["lr", "0.001"]])
        txt = self.mod.docx_metin(p)
        self.assertIn("# Giriş", txt)
        self.assertIn("## Alt başlık", txt)
        self.assertIn("Merhaba docx", txt)
        self.assertIn("İkinci paragraf", txt)
        self.assertIn("Ad | Değer", txt)
        self.assertIn("lr | 0.001", txt)
        lines = txt.splitlines()
        self.assertLess(lines.index("# Giriş"), lines.index("Merhaba docx"))
        self.assertLess(lines.index("Merhaba docx"), lines.index("Ad | Değer"))

    def test_docx_title_style_and_empty_paragraphs(self):
        p = self.tmp / "y.docx"
        make_docx(p, paragraphs=[("", None), ("Başlık", "Title"), ("Gövde", None)])
        txt = self.mod.docx_metin(p)
        self.assertTrue(txt.startswith("# Başlık"))
        self.assertIn("Gövde", txt)


# --------------------------------------------------------------------------- #
# Uctan uca donusturme + resume + izolasyon
# --------------------------------------------------------------------------- #
class IsleyiciTestleri(MetinTestBase):
    def test_txt_single_page_slug_marker_and_cli(self):
        (self.raw / "Uçuş Notları.txt").write_text("Merhaba dünya.\nİkinci satır.", encoding="utf-8")
        rc, out = self.run_main(self.space)
        self.assertEqual(rc, 0, out)
        md = self.cleaned / "ucus-notlari" / "ucus-notlari.md"
        self.assertTrue(md.is_file())
        text = md.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# ucus-notlari\n"))
        self.assertIn("<!-- s.1 -->", text)
        self.assertNotIn("<!-- s.2 -->", text)
        self.assertIn("Merhaba dünya.", text)
        self.assertIn("İkinci satır.", text)
        self.assertEqual(page_markers(text), [(1, "Merhaba dünya.\nİkinci satır.")])
        self.assertIn("METIN DONUSTUR: islenen=1 atlanan=0 hatali=0", out)
        self.assertTrue((self.space / "outputs" / "logs" / "metin_donustur.csv").is_file())

    def test_txt_formfeed_pages_bom(self):
        (self.raw / "cok-sayfa.txt").write_bytes(
            "\ufeffBirinci sayfa\fİkinci sayfa\fÜçüncü sayfa\f".encode("utf-8"))
        n = self.mod.isle(self.space, sessiz=True)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})
        md = self.cleaned / "cok-sayfa" / "cok-sayfa.md"
        text = md.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# cok-sayfa"))
        self.assertEqual(page_markers(text), [(1, "Birinci sayfa"), (2, "İkinci sayfa"), (3, "Üçüncü sayfa")])
        self.assertNotIn("\ufeff", text)

    def test_md_heading_content_preserved(self):
        (self.raw / "Ders Notu.md").write_text("# Kendi Başlığım\n\n- madde 1\n- madde 2\n", encoding="utf-8")
        rc, out = self.run_main(self.space)
        self.assertEqual(rc, 0, out)
        text = (self.cleaned / "ders-notu" / "ders-notu.md").read_text(encoding="utf-8")
        self.assertIn("# ders-notu", text)
        self.assertIn("# Kendi Başlığım", text)
        self.assertIn("- madde 1", text)
        self.assertIn("<!-- s.1 -->", text)

    def test_docx_conversion(self):
        make_docx(self.raw / "Belge 01.docx",
                  paragraphs=[("Giriş", "Heading1"), ("Merhaba docx", None)],
                  table=[["Ad", "Değer"], ["lr", "0.001"]])
        rc, out = self.run_main(self.space)
        self.assertEqual(rc, 0, out)
        text = (self.cleaned / "belge-01" / "belge-01.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# belge-01\n"))
        self.assertIn("<!-- s.1 -->", text)
        self.assertNotIn("<!-- s.2 -->", text)
        self.assertIn("# Giriş", text)
        self.assertIn("Merhaba docx", text)
        self.assertIn("Ad | Değer", text)
        self.assertIn("lr | 0.001", text)
        pages = page_markers(text)
        self.assertEqual(len(pages), 1)
        self.assertEqual(pages[0][0], 1)

    def test_resume_skips_then_newer_source_regenerates(self):
        src = self.raw / "notlar.txt"
        src.write_text("ilk surum", encoding="utf-8")
        n1 = self.mod.isle(self.space, sessiz=True)
        self.assertEqual(n1, {"islenen": 1, "atlanan": 0, "hatali": 0})
        md = self.cleaned / "notlar" / "notlar.md"
        self.assertIn("ilk surum", md.read_text(encoding="utf-8"))

        # ikinci kosu: hedef guncel -> atla
        n2 = self.mod.isle(self.space, sessiz=True)
        self.assertEqual(n2, {"islenen": 0, "atlanan": 1, "hatali": 0})

        # kaynak yenilendi (daha yeni mtime) -> yeniden uretilir
        src.write_text("ikinci surum", encoding="utf-8")
        future = time.time() + 10
        os.utime(src, (future, future))
        n3 = self.mod.isle(self.space, sessiz=True)
        self.assertEqual(n3, {"islenen": 1, "atlanan": 0, "hatali": 0})
        self.assertIn("ikinci surum", md.read_text(encoding="utf-8"))
        self.assertNotIn("ilk surum", md.read_text(encoding="utf-8"))

        # --redo zorla yeniden uretir
        md.write_text("elle bozulmus", encoding="utf-8")
        n4 = self.mod.isle(self.space, redo=True, sessiz=True)
        self.assertEqual(n4["islenen"], 1)
        self.assertIn("ikinci surum", md.read_text(encoding="utf-8"))

    def test_corrupt_files_isolated_others_continue(self):
        (self.raw / "bozuk.docx").write_bytes(b"PK\x03\x04 bu bozuk bir zip")
        make_docx(self.raw / "bozuk-xml.docx", raw_xml="<w:document><bozuk")  # gecersiz XML
        with zipfile.ZipFile(self.raw / "eksik.docx", "w") as z:
            z.writestr("word/baska.xml", "<x/>")
        (self.raw / "saglam.txt").write_text("saglam icerik", encoding="utf-8")
        rc, out = self.run_main(self.space)
        self.assertEqual(rc, 0, out)
        self.assertIn("METIN DONUSTUR: islenen=1 atlanan=0 hatali=3", out)
        self.assertIn("HATA bozuk.docx", out)
        self.assertIn("HATA bozuk-xml.docx", out)
        self.assertIn("HATA eksik.docx", out)
        self.assertTrue((self.cleaned / "saglam" / "saglam.md").is_file())
        self.assertFalse((self.cleaned / "bozuk" / "bozuk.md").exists())
        csv_text = (self.space / "outputs" / "logs" / "metin_donustur.csv").read_text(encoding="utf-8")
        self.assertIn("bozuk.docx", csv_text)
        self.assertIn("hata", csv_text)
        self.assertIn("saglam.txt", csv_text)
        # sonraki kosu: saglam atlanir, bozuklar yine hata (kosu olmez)
        n2 = self.mod.isle(self.space, sessiz=True)
        self.assertEqual(n2, {"islenen": 0, "atlanan": 1, "hatali": 3})

    def test_slug_collision_and_pdf_owner_preserved(self):
        (self.raw / "not.txt").write_text("txt icerik", encoding="utf-8")
        (self.raw / "not.md").write_text("md icerik", encoding="utf-8")
        (self.raw / "makale.pdf").write_bytes(b"%PDF-1.4 fake")
        (self.cleaned / "makale").mkdir(parents=True)
        (self.cleaned / "makale" / "makale.md").write_text("# makale\n\nPDF metni", encoding="utf-8")
        (self.raw / "makale.txt").write_text("txt makale", encoding="utf-8")
        n = self.mod.isle(self.space, sessiz=True)
        self.assertEqual(n, {"islenen": 3, "atlanan": 0, "hatali": 0})
        # sirali tarama (dosya adi): not.md once -> 'not', not.txt sonra -> 'not-2'
        self.assertIn("md icerik", (self.cleaned / "not" / "not.md").read_text(encoding="utf-8"))
        self.assertIn("txt icerik", (self.cleaned / "not-2" / "not-2.md").read_text(encoding="utf-8"))
        # PDF'in cleaned/makale'si ezilmedi; txt -> makale-2
        self.assertIn("PDF metni", (self.cleaned / "makale" / "makale.md").read_text(encoding="utf-8"))
        self.assertIn("txt makale", (self.cleaned / "makale-2" / "makale-2.md").read_text(encoding="utf-8"))
        # tekrar kosu: hepsi atlanir (deterministik slug)
        n2 = self.mod.isle(self.space, sessiz=True)
        self.assertEqual(n2, {"islenen": 0, "atlanan": 3, "hatali": 0})

    def test_noop_empty_and_missing_space(self):
        rc, out = self.run_main(self.space)
        self.assertEqual(rc, 0, out)
        self.assertIn("yok", out)
        self.assertFalse(self.cleaned.exists() and any(self.cleaned.iterdir()))
        # sources/raw hic yok
        sp2 = self.tmp / "bos-space"
        sp2.mkdir()
        rc, out = self.run_main(sp2)
        self.assertEqual(rc, 0, out)
        # olmayan space -> rc 2
        rc, out = self.run_main(self.tmp / "yok-boyle")
        self.assertEqual(rc, 2)
        self.assertIn("bulunamadi", out)

    def test_default_space_from_env(self):
        """space argumani verilmezse KOVAN_SPACE kullanilir."""
        (self.raw / "env-not.txt").write_text("env ile", encoding="utf-8")
        old = os.environ.get("KOVAN_SPACE")
        os.environ["KOVAN_SPACE"] = str(self.space)
        try:
            rc, out = self.run_main()
        finally:
            if old is None:
                os.environ.pop("KOVAN_SPACE", None)
            else:
                os.environ["KOVAN_SPACE"] = old
        self.assertEqual(rc, 0, out)
        self.assertTrue((self.cleaned / "env-not" / "env-not.md").is_file())


# --------------------------------------------------------------------------- #
# 6. tur eklemeleri: kodlama/ikili reddi, intake, _meta.json, redaksiyon, docx zengin
# --------------------------------------------------------------------------- #
PNG_BAYT = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
            b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82")


class KodlamaIntakeMetaTestleri(MetinTestBase):
    def test_desteklenen_ofis_uzantilari(self):
        for ext in (".txt", ".md", ".docx", ".xlsx", ".xlsm", ".pptx", ".csv", ".tsv",
                    ".html", ".htm", ".epub", ".ipynb"):
            self.assertIn(ext, self.mod.DESTEKLENEN)
        self.assertEqual(tuple(self.mod.ofis_donustur.DESTEKLENEN),
                         (".xlsx", ".xlsm", ".pptx", ".csv", ".tsv", ".html", ".htm", ".epub", ".ipynb"))

    def test_oku_metin_utf16_bom(self):
        le = "KOVAN notu: Türkçe ğüşiöç.\nİkinci satır.".encode("utf-16")  # LE BOM
        be = b"\xfe\xff" + "Büyük uçlu UTF-16 metni".encode("utf-16-be")
        p1, p2 = self.tmp / "le.txt", self.tmp / "be.txt"
        p1.write_bytes(le)
        p2.write_bytes(be)
        self.assertEqual(self.mod.oku_metin(p1), "KOVAN notu: Türkçe ğüşiöç.\nİkinci satır.")
        self.assertEqual(self.mod.oku_metin(p2), "Büyük uçlu UTF-16 metni")
        (self.raw / "utf16.txt").write_bytes(le)
        n = self.mod.isle(self.space, sessiz=True)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})
        md = (self.cleaned / "utf16" / "utf16.md").read_text(encoding="utf-8")
        self.assertIn("KOVAN notu: Türkçe ğüşiöç.", md)
        self.assertNotIn("\x00", md)

    def test_oku_metin_ikili_ve_bos_reddedilir(self):
        p = self.tmp / "resim_gibi.txt"
        p.write_bytes(PNG_BAYT)
        with self.assertRaises(ValueError) as cm:
            self.mod.oku_metin(p)
        self.assertIn("NUL", str(cm.exception))
        bos = self.tmp / "bos.txt"
        bos.write_text("   \n\t  ", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.mod.oku_metin(bos)
        (self.tmp / "sifir.txt").write_bytes(b"")
        with self.assertRaises(ValueError):
            self.mod.oku_metin(self.tmp / "sifir.txt")

    def test_isle_ikili_txt_reddedilir_digerleri_surer(self):
        (self.raw / "resim.txt").write_bytes(PNG_BAYT)
        (self.raw / "bosluk.md").write_text("  \n ", encoding="utf-8")
        (self.raw / "saglam.txt").write_text("Sağlam içerik.", encoding="utf-8")
        n = self.mod.isle(self.space, sessiz=True)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 2})
        self.assertFalse((self.cleaned / "resim" / "resim.md").exists())
        self.assertFalse((self.cleaned / "bosluk" / "bosluk.md").exists())
        self.assertTrue((self.cleaned / "saglam" / "saglam.md").is_file())
        csv_text = (self.space / "outputs" / "logs" / "metin_donustur.csv").read_text(encoding="utf-8")
        self.assertIn("resim.txt,resim,hata", csv_text)

    def test_intake_dogrula_txt_md_docx(self):
        i = self.mod.intake_dogrula
        (self.tmp / "ok.txt").write_text("Merhaba dünya", encoding="utf-8")
        self.assertEqual(i(self.tmp / "ok.txt"), (True, "ok"))
        (self.tmp / "ok.md").write_bytes("\ufeff# Başlık\n".encode("utf-8"))
        self.assertEqual(i(self.tmp / "ok.md"), (True, "ok"))
        (self.tmp / "bos.txt").write_bytes(b"")
        k, neden = i(self.tmp / "bos.txt")
        self.assertFalse(k)
        self.assertIn("bos", neden)
        (self.tmp / "bosluk.md").write_text(" \n\t", encoding="utf-8")
        k, neden = i(self.tmp / "bosluk.md")
        self.assertFalse(k)
        self.assertIn("bosluk", neden)
        (self.tmp / "ikili.txt").write_bytes(PNG_BAYT)
        k, neden = i(self.tmp / "ikili.txt")
        self.assertFalse(k)
        self.assertIn("NUL", neden)
        # gecerli docx (mevcut make_docx fixtures) -> kabul; bozuklar -> red
        make_docx(self.tmp / "ok.docx", paragraphs=[("Merhaba", None)])
        self.assertEqual(i(self.tmp / "ok.docx"), (True, "ok"))
        (self.tmp / "bozuk.docx").write_bytes(b"PK\x03\x04 bozuk")
        k, neden = i(self.tmp / "bozuk.docx")
        self.assertFalse(k)
        self.assertIn("zip", neden.lower())
        with zipfile.ZipFile(self.tmp / "eksik.docx", "w") as z:
            z.writestr("word/baska.xml", "<x/>")
        k, neden = i(self.tmp / "eksik.docx")
        self.assertFalse(k)
        self.assertIn("word/document.xml", neden)
        (self.tmp / "ole.docx").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 16)
        k, neden = i(self.tmp / "ole.docx")
        self.assertFalse(k)
        self.assertIn("OLE", neden)
        # ofis uzantisi devredilir
        (self.tmp / "bos.csv").write_bytes(b"")
        k, _neden = i(self.tmp / "bos.csv")
        self.assertFalse(k)

    def test_meta_json_txt_md_docx(self):
        (self.raw / "not.txt").write_text("Düz metin notu.", encoding="utf-8")
        (self.raw / "belge.md").write_text("# Kendi başlığı\n\nİçerik", encoding="utf-8")
        make_docx(self.raw / "rapor.docx", paragraphs=[("Giriş", "Heading1"), ("Gövde", None)])
        n = self.mod.isle(self.space, sessiz=True)
        self.assertEqual(n, {"islenen": 3, "atlanan": 0, "hatali": 0})
        m_txt = json.loads((self.cleaned / "not" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(m_txt, {"kind": "book", "redacted": 0, "ext": ".txt"})
        m_md = json.loads((self.cleaned / "belge" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual((m_md["kind"], m_md["redacted"], m_md["ext"]), ("book", 0, ".md"))
        m_docx = json.loads((self.cleaned / "rapor" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual((m_docx["kind"], m_docx["redacted"], m_docx["ext"]), ("docx", 0, ".docx"))

    def test_redaksiyon_hooku_metin_ve_docx(self):
        import types
        sahte = types.ModuleType("gizlilik_tara")

        def redakte(metin):
            yeni = metin.replace("GIZLI_DEGER_42", "[REDACTED:TEST]")
            adet = 1 if yeni != metin else 0
            return {"metin": yeni, "bulgular": [], "toplam": adet}

        sahte.redakte = redakte
        eski = sys.modules.get("gizlilik_tara", None)
        vardi = "gizlilik_tara" in sys.modules
        sys.modules["gizlilik_tara"] = sahte
        try:
            (self.raw / "sir.txt").write_text("kullanici=admin\nanahtar=GIZLI_DEGER_42\n", encoding="utf-8")
            n = self.mod.isle(self.space, sessiz=True)
            self.assertEqual(n["islenen"], 1)
            md = (self.cleaned / "sir" / "sir.md").read_text(encoding="utf-8")
            self.assertIn("[REDACTED:TEST]", md)
            self.assertNotIn("GIZLI_DEGER_42", md)
            meta = json.loads((self.cleaned / "sir" / "_meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["redacted"], 1)
        finally:
            if vardi:
                sys.modules["gizlilik_tara"] = eski
            else:
                sys.modules.pop("gizlilik_tara", None)

    def test_izole_kopyada_ofis_modulu_olmadan_txt_md_docx_calisir(self):
        """metin_donustur.py tek basina (ofis_donustur.py yok): txt/md/docx calisir, ofis hata loglanir."""
        import subprocess
        fake = self.tmp / "fake"
        fake.mkdir()
        shutil.copyfile(METIN, fake / "metin_donustur.py")
        shutil.copyfile(RUNTIME / "scripts" / "kovan_paths.py", fake / "kovan_paths.py")
        (self.raw / "not.txt").write_text("Birinci\fİkinci", encoding="utf-8")
        make_docx(self.raw / "belge.docx", paragraphs=[("Giriş", "Heading1"), ("Gövde", None)])
        (self.raw / "tablo.xlsx").write_bytes(b"PK\x03\x04 sahte")
        env = {k: v for k, v in os.environ.items() if k.upper() != "PYTHONPATH"}
        proc = subprocess.run([sys.executable, str(fake / "metin_donustur.py"), str(self.space)],
                              capture_output=True, text=True, encoding="utf-8", cwd=str(fake), env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("METIN DONUSTUR: islenen=2 atlanan=0 hatali=1", proc.stdout)
        self.assertIn("ofis_donustur modülü yok", proc.stdout)
        self.assertTrue((self.cleaned / "not" / "not.md").is_file())
        self.assertIn("# Giriş", (self.cleaned / "belge" / "belge.md").read_text(encoding="utf-8"))
        self.assertFalse((self.cleaned / "tablo" / "tablo.md").exists())
        self.assertEqual(json.loads((self.cleaned / "belge" / "_meta.json").read_text(encoding="utf-8")),
                         {"kind": "docx", "redacted": 0, "ext": ".docx"})
        kod = ("import sys; sys.path.insert(0, r'%s'); import metin_donustur as m; "
               "print(m.ofis_donustur); print(m.intake_dogrula(__import__('pathlib').Path(r'%s')))"
               % (fake, self.raw / "tablo.xlsx"))
        p2 = subprocess.run([sys.executable, "-c", kod], capture_output=True, text=True,
                            encoding="utf-8", cwd=str(fake), env=env)
        self.assertEqual(p2.returncode, 0, p2.stderr)
        self.assertIn("None", p2.stdout)
        self.assertIn("ofis_donustur modülü yok", p2.stdout)

    def test_docx_zengin_ve_kutuphanesiz_eski_davranis(self):
        try:
            from test_ofis import make_zengin_docx, bloklu
        except ImportError:
            from tests.test_ofis import make_zengin_docx, bloklu
        ofis = self.mod.ofis_donustur
        make_zengin_docx(self.raw / "zengin.docx")
        n = self.mod.isle(self.space, sessiz=True)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})
        md = (self.cleaned / "zengin" / "zengin.md").read_text(encoding="utf-8")
        self.assertIn("Gövde paragrafı burada.", md)
        self.assertIn("Dipnotlu cümle", md)
        if ofis.zengin_var():
            self.assertIn("DIPNOT-ONEMLI-ACIKLAMA", md)
            self.assertIn("USTBILGI-GIZLI-BASLIK", md)
            self.assertIn("ALTBILGI-SAYFA-NUMARASI", md)
            self.assertIn("YORUM-GOZDEN-GECIRME", md)
            self.assertEqual(ofis.docx_zengin(self.raw / "zengin.docx").count("# Giriş"), 1)
        # kutuphaneler bloklu (A yolu): eski docx_metin davranisi birebir korunur
        sp2 = make_temp_dir()
        self.addCleanup(shutil.rmtree, sp2, True)
        sp2 = make_space(sp2)
        make_zengin_docx(sp2 / "sources" / "raw" / "zengin.docx")
        with bloklu():
            n2 = self.mod.isle(sp2, sessiz=True)
        self.assertEqual(n2, {"islenen": 1, "atlanan": 0, "hatali": 0})
        md2 = (sp2 / "cleaned" / "zengin" / "zengin.md").read_text(encoding="utf-8")
        self.assertIn("# Giriş", md2)
        self.assertIn("Gövde paragrafı burada.", md2)
        self.assertIn("Dipnotlu cümle", md2)
        self.assertNotIn("USTBILGI-GIZLI-BASLIK", md2)
        self.assertNotIn("DIPNOT-ONEMLI-ACIKLAMA", md2)
        # docx_metin ile birebir ayni govde
        self.assertEqual(md2, self.mod.md_kur("zengin", self.mod.sayfala(self.mod.docx_metin(sp2 / "sources" / "raw" / "zengin.docx"))))
        # bozuk docx zengin yolda da hata verir (kosuyu oldurmez)
        (sp2 / "sources" / "raw" / "bozuk.docx").write_bytes(b"PK\x03\x04 bozuk")
        n3 = self.mod.isle(sp2, redo=True, sessiz=True)
        self.assertEqual(n3, {"islenen": 1, "atlanan": 0, "hatali": 1})


if __name__ == "__main__":
    unittest.main(verbosity=2)

# -*- coding: utf-8 -*-
"""KOVAN docx_donustur (scripts/docx_donustur.py) + metin_donustur docx yolu testleri.

Torch/model API GEREKTIRMEZ: sentetik OOXML docx uretilir; gorsel tasviri
`gorsel_donustur.aciklama_uret` mock'lanir (gercek API cagrisi yok).
Kosu (runtime kokunden):
  python -m unittest tests.test_docx -v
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
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from xml.sax.saxutils import escape as xml_esc

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
DOCX_MOD = SCRIPTS / "docx_donustur.py"
METIN_MOD = SCRIPTS / "metin_donustur.py"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

_env_tmp = os.environ.get("KOVAN_TEST_TMP", "")
_temel = Path(_env_tmp) if (_env_tmp and Path(_env_tmp).is_dir()) else Path(tempfile.gettempdir())

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
V = "urn:schemas-microsoft-com:vml"
WPS = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"


def load_mod(ad: str, yol: Path):
    spec = importlib.util.spec_from_file_location(ad, str(yol))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_temp_dir(prefix="docx_test_"):
    return Path(tempfile.mkdtemp(prefix=prefix, dir=str(_temel)))


def page_markers(text: str) -> list:
    parts = re.split(r"<!--\s*s\.(\d+)\s*-->", text)
    return [(int(parts[i]), parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]


# --------------------------------------------------------------------------- #
# Sentetik OOXML parcalari
# --------------------------------------------------------------------------- #
def _xml_uretim_zamani_png(w=200, h=100, renk=(40, 120, 200)) -> bytes:
    try:
        from PIL import Image
        im = Image.new("RGB", (w, h), renk)
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
            "0000000d4944415478da636460f85f0f0002870180eb47ba920000000049454e44ae426082")


def p_xml(metin, style=None, ek=""):
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f'<w:p>{ppr}<w:r><w:t xml:space="preserve">{xml_esc(metin)}</w:t></w:r>{ek}</w:p>'


def mr(metin):
    return f"<m:r><m:t>{xml_esc(metin)}</m:t></m:r>"


def cizim_xml(rid="rId5", alt="KANAT PROFILI", cx=1905000, cy=952500, idn="1"):
    """w:drawing (wp:inline); cx/cy EMU (9525 = 1 px)."""
    return (
        f'<w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{idn}" name="Resim {idn}" '
        f'descr="{xml_esc(alt)}"/><a:graphic><a:graphicData '
        f'uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic>'
        f'<pic:nvPicPr><pic:cNvPr id="0" name="image{idn}.png"/><pic:cNvPicPr/></pic:nvPicPr>'
        f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch>'
        f'</pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/>'
        f'</a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
        f'</a:graphicData></a:graphic></wp:inline></w:drawing>'
    )


def _paket_yaz(path: Path, govde: str, *, rels_ek="", media=None, footnotes_xml="",
               comments_xml="", header_xml="", footer_xml="", header_rid=True) -> None:
    """Gecerli (python-docx'in acabilecegi) minimal docx paketi yazar."""
    path.parent.mkdir(parents=True, exist_ok=True)
    r_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           f'<w:document xmlns:w="{W}" xmlns:m="{M}" xmlns:r="{R}" xmlns:wp="{WP}" xmlns:a="{A}" '
           f'xmlns:pic="{PIC}" xmlns:mc="{MC}" xmlns:v="{V}" xmlns:wps="{WPS}" '
           f'xmlns:o="urn:schemas-microsoft-com:office:office"><w:body>{govde}'
           + ('<w:sectPr><w:headerReference w:type="default" r:id="rId2"/>'
              '<w:footerReference w:type="default" r:id="rId3"/></w:sectPr>' if header_rid else
              '<w:sectPr/>')
           + '</w:body></w:document>')
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Default Extension="png" ContentType="image/png"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
          + ('<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>'
             '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
             if header_rid else '')
          + '</Types>')
    kok_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<Relationships xmlns="{r_ns}">'
                f'<Relationship Id="rId1" Type="{R}/officeDocument" Target="word/document.xml"/>'
                '</Relationships>')
    drels = [f'<Relationship Id="rId1" Type="{R}/styles" Target="styles.xml"/>']
    if header_rid:
        drels.append(f'<Relationship Id="rId2" Type="{R}/header" Target="header1.xml"/>')
        drels.append(f'<Relationship Id="rId3" Type="{R}/footer" Target="footer1.xml"/>')
    if footnotes_xml:
        drels.append(f'<Relationship Id="rId4" Type="{R}/footnotes" Target="footnotes.xml"/>')
    if comments_xml:
        drels.append(f'<Relationship Id="rId7" Type="{R}/comments" Target="comments.xml"/>')
    drels.append(rels_ek)
    dok_rels = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="{r_ns}">'
                + "".join(drels) + '</Relationships>')
    styles = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="{W}">'
              '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/></w:style>'
              '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/></w:style>'
              '</w:styles>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", kok_rels)
        z.writestr("word/document.xml", doc)
        z.writestr("word/_rels/document.xml.rels", dok_rels)
        z.writestr("word/styles.xml", styles)
        if header_rid:
            z.writestr("word/header1.xml", header_xml or (
                f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:hdr xmlns:w="{W}">'
                + p_xml("USTBILGI-BASLIK") + '</w:hdr>'))
            z.writestr("word/footer1.xml", footer_xml or (
                f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr xmlns:w="{W}">'
                + p_xml("ALTBILGI-SAYFA") + '</w:ftr>'))
        if footnotes_xml:
            z.writestr("word/footnotes.xml", footnotes_xml)
        if comments_xml:
            z.writestr("word/comments.xml", comments_xml)
        for ad, veri in (media or {}).items():
            z.writestr(ad, veri)


def make_kapsamli_docx(path: Path) -> bytes:
    """OMML (govde + dipnot) + izlenen silme/ekleme + gomulu gorsel + tablo + ustbilgi/altbilgi/
    yorum iceren kapsamli sentetik docx. Donus: gomulu PNG baytlari."""
    png = _xml_uretim_zamani_png(200, 100)
    denklem1 = ('<m:oMath><m:sSup><m:e>' + mr("x") + '</m:e><m:sup>' + mr("2") + '</m:sup></m:sSup>'
                + mr("+") + '<m:f><m:num>' + mr("a") + '</m:num><m:den>' + mr("b") + '</m:den></m:f>'
                '</m:oMath>')
    denklem2 = ('<m:oMathPara><m:oMath>' + mr("E") + mr("=") + '<m:sSup><m:e>' + mr("m")
                + '</m:e><m:sup>' + mr("2") + '</m:sup></m:sSup></m:oMath></m:oMathPara>')
    iz = ('<w:p><w:pPr><w:rPr><w:del w:id="90" w:author="A" w:date="2026-01-01T00:00:00Z"/>'
          '</w:rPr></w:pPr><w:r><w:t xml:space="preserve">Kalan </w:t></w:r>'
          '<w:del w:id="1" w:author="A" w:date="2026-01-01T00:00:00Z"><w:r><w:delText>silinen kısım'
          '</w:delText></w:r></w:del>'
          '<w:ins w:id="2" w:author="A" w:date="2026-01-01T00:00:00Z"><w:r><w:t xml:space="preserve">'
          ' eklenen kısım</w:t></w:r></w:ins>'
          '<w:r><w:t xml:space="preserve"> ve son.</w:t></w:r>'
          '<w:r><w:footnoteReference w:id="2"/></w:r></w:p>')
    tablo = ('<w:tbl><w:tr><w:tc>' + p_xml("Ad") + '</w:tc><w:tc>' + p_xml("Değer") + '</w:tc></w:tr>'
             '<w:tr><w:tc>' + p_xml("lr") + '</w:tc><w:tc>' + p_xml("0.001") + '</w:tc></w:tr>'
             '<w:tr><w:tc>' + p_xml("Cd") + '</w:tc><w:tc>' + p_xml("0.5") + '</w:tc></w:tr></w:tbl>')
    govde = (
        p_xml("Giriş", "Heading1")
        + f'<w:p><w:r><w:t xml:space="preserve">Formül: </w:t></w:r>{denklem1}'
          f'<w:r><w:t xml:space="preserve"> sonu.</w:t></w:r></w:p>'
        + f'<w:p>{denklem2}</w:p>'
        + iz
        + '<w:p><w:r>' + cizim_xml() + '</w:r></w:p>'
        + p_xml("Tablo öncesi")
        + tablo
        + p_xml("Tablo sonrası")
    )
    footnotes = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:footnotes xmlns:w="{W}" '
                 f'xmlns:m="{M}"><w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/>'
                 f'</w:r></w:p></w:footnote><w:footnote w:type="continuationSeparator" w:id="0">'
                 f'<w:p><w:r><w:continuationSeparator/></w:r></w:p></w:footnote>'
                 f'<w:footnote w:id="2"><w:p><w:r><w:t>DIPNOT: </w:t></w:r>'
                 + '<m:oMath>' + mr("a") + mr("+") + mr("b") + '</m:oMath>'
                 + '</w:p></w:footnote></w:footnotes>')
    comments = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:comments xmlns:w="{W}">'
                f'<w:comment w:id="0" w:author="A">' + p_xml("YORUM-NOTU") + '</w:comment></w:comments>')
    rels_ek = f'<Relationship Id="rId5" Type="{R}/image" Target="media/image1.png"/>'
    _paket_yaz(path, govde, rels_ek=rels_ek, media={"word/media/image1.png": png},
               footnotes_xml=footnotes, comments_xml=comments)
    return png


def make_basit_docx(path: Path, paragraphs=(), table=None) -> None:
    """Basit docx: paragraphs=[(metin, stil|None), ...] veya [metin, ...]; table=[[hücre,...], ...]."""
    govde = ""
    for item in paragraphs:
        if isinstance(item, str):
            govde += p_xml(item)
        else:
            govde += p_xml(item[0], item[1] if len(item) > 1 else None)
    if table:
        rows = []
        for row in table:
            cells = "".join(f"<w:tc>{p_xml(str(c))}</w:tc>" for c in row)
            rows.append(f"<w:tr>{cells}</w:tr>")
        govde += "<w:tbl>" + "".join(rows) + "</w:tbl>"
    _paket_yaz(path, govde, header_rid=False)


def make_gorsel_docx(path: Path, boyutlar=((200, 100),), altlar=("GORSEL-ALT",)) -> list:
    """Bir veya daha fazla gomulu PNG iceren docx; (bytes listesi, rels) dondurur."""
    govde = ""
    rels = []
    media = {}
    baytlar = []
    for i, ((w, h), alt) in enumerate(zip(boyutlar, altlar), 1):
        png = _xml_uretim_zamani_png(w, h)
        baytlar.append(png)
        ad = f"word/media/image{i}.png"
        media[ad] = png
        rid = f"rId{4 + i}"  # rId5, rId6, ...
        rels.append(f'<Relationship Id="{rid}" Type="{R}/image" Target="media/image{i}.png"/>')
        govde += ('<w:p><w:r><w:t xml:space="preserve">Görsel ' + str(i) + ':</w:t></w:r>'
                  '<w:r>' + cizim_xml(rid=rid, alt=alt, cx=str(w * 9525), cy=str(h * 9525),
                                      idn=str(i)) + '</w:r></w:p>')
    _paket_yaz(path, govde, rels_ek="".join(rels), media=media, header_rid=False)
    return baytlar


# --------------------------------------------------------------------------- #
# OMML lineerlestirici (saf birim testleri; stdlib ElementTree ile)
# --------------------------------------------------------------------------- #
def _m_dugum(ic: str):
    import xml.etree.ElementTree as ET
    xml = (f'<m:oMath xmlns:m="{M}" xmlns:w="{W}">{ic}</m:oMath>')
    return ET.fromstring(xml)


class OmmlLineerTestleri(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dd = load_mod("docx_donustur_omml_ut", DOCX_MOD)

    def _m(self, ic):
        return self.dd.omml_metin(_m_dugum(ic))

    def test_us_alt_kesir_metin(self):
        self.assertEqual(
            self._m('<m:sSup><m:e>' + mr("x") + '</m:e><m:sup>' + mr("2") + '</m:sup></m:sSup>'),
            "x^(2)")
        self.assertEqual(
            self._m('<m:sSub><m:e>' + mr("x") + '</m:e><m:sub>' + mr("i") + '</m:sub></m:sSub>'),
            "x_(i)")
        self.assertEqual(
            self._m('<m:sSubSup><m:e>' + mr("x") + '</m:e><m:sub>' + mr("i") + '</m:sub><m:sup>'
                    + mr("n") + '</m:sup></m:sSubSup>'),
            "x_(i)^(n)")
        self.assertEqual(
            self._m('<m:sSup><m:e>' + mr("x") + '</m:e><m:sup>' + mr("2") + '</m:sup></m:sSup>'
                    + mr("+") + '<m:f><m:num>' + mr("a") + '</m:num><m:den>' + mr("b")
                    + '</m:den></m:f>'),
            "x^(2)+a/b")
        # karmasik kesir ve parantezli taban
        self.assertEqual(
            self._m('<m:f><m:num>' + mr("a") + mr("+") + mr("b") + '</m:num><m:den>' + mr("c")
                    + mr("-") + mr("d") + '</m:den></m:f>'),
            "(a+b)/(c-d)")
        self.assertEqual(
            self._m('<m:sSup><m:e>' + mr("a") + mr("+") + mr("b") + '</m:e><m:sup>' + mr("2")
                    + '</m:sup></m:sSup>'),
            "(a+b)^(2)")

    def test_kok_dereceli(self):
        self.assertEqual(
            self._m('<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/><m:e>'
                    + mr("x") + mr("+") + mr("1") + '</m:e></m:rad>'),
            "√(x+1)")
        self.assertEqual(
            self._m('<m:rad><m:deg>' + mr("3") + '</m:deg><m:e>' + mr("x") + '</m:e></m:rad>'),
            "³√(x)")
        self.assertEqual(
            self._m('<m:rad><m:deg>' + mr("n") + '</m:deg><m:e>' + mr("x") + '</m:e></m:rad>'),
            "ⁿ√(x)")

    def test_nary_toplam_integral(self):
        self.assertEqual(
            self._m('<m:nary><m:naryPr><m:chr m:val="∑"/></m:naryPr><m:sub>' + mr("i=1")
                    + '</m:sub><m:sup>' + mr("n") + '</m:sup><m:e><m:sSub><m:e>' + mr("x")
                    + '</m:e><m:sub>' + mr("i") + '</m:sub></m:sSub></m:e></m:nary>'),
            "∑_(i=1)^(n) x_(i)")
        self.assertEqual(
            self._m('<m:nary><m:sub>' + mr("0") + '</m:sub><m:sup>' + mr("1") + '</m:sup><m:e>'
                    + mr("f(x)dx") + '</m:e></m:nary>'),
            "∫_(0)^(1) f(x)dx")
        self.assertEqual(
            self._m('<m:nary><m:naryPr><m:chr m:val="∑"/><m:subHide m:val="1"/></m:naryPr>'
                    '<m:sub>' + mr("i") + '</m:sub><m:sup>' + mr("n") + '</m:sup><m:e>' + mr("i")
                    + '</m:e></m:nary>'),
            "∑^(n) i")

    def test_sinirlayicilar_parantez_matris(self):
        self.assertEqual(
            self._m('<m:d><m:e>' + mr("a") + '</m:e><m:e>' + mr("b") + '</m:e></m:d>'),
            "(a, b)")
        self.assertEqual(
            self._m('<m:d><m:dPr><m:begChr m:val="["/><m:endChr m:val="]"/></m:dPr><m:e>'
                    + mr("x") + '</m:e><m:e>' + mr("y") + '</m:e></m:d>'),
            "[x, y]")
        self.assertEqual(
            self._m('<m:m><m:mr><m:e>' + mr("a") + '</m:e><m:e>' + mr("b") + '</m:e></m:mr>'
                    '<m:mr><m:e>' + mr("c") + '</m:e><m:e>' + mr("d") + '</m:e></m:mr></m:m>'),
            "[a, b; c, d]")
        self.assertEqual(
            self._m('<m:m><m:mr><m:e>' + mr("1") + '</m:e><m:e>' + mr("0") + '</m:e></m:mr>'
                    '<m:mr><m:e>' + mr("0") + '</m:e><m:e>' + mr("1") + '</m:e></m:mr></m:m>'),
            "[1, 0; 0, 1]")

    def test_fonksiyon_limit_aksan_bar(self):
        self.assertEqual(
            self._m('<m:func><m:fName>' + mr("sin") + '</m:fName><m:e>' + mr("x") + '</m:e></m:func>'),
            "sin(x)")
        self.assertEqual(
            self._m('<m:func><m:fName><m:limLow><m:e>' + mr("lim") + '</m:e><m:lim>'
                    + mr("x→0") + '</m:lim></m:limLow></m:fName><m:e>' + mr("f(x)") + '</m:e></m:func>'),
            "lim_(x→0) f(x)")
        self.assertEqual(
            self._m('<m:acc><m:accPr><m:chr m:val="\u0302"/></m:accPr><m:e>' + mr("x")
                    + '</m:e></m:acc>'),
            "hat(x)")
        self.assertEqual(
            self._m('<m:bar><m:barPr><m:pos m:val="top"/></m:barPr><m:e>' + mr("x") + '</m:e></m:bar>'),
            "bar(x)")
        self.assertEqual(
            self._m('<m:limUpp><m:e>' + mr("x") + '</m:e><m:lim>' + mr("2") + '</m:lim></m:limUpp>'),
            "x^(2)")

    def test_omathpara_etiket_ve_bos(self):
        para = (f'<m:oMathPara xmlns:m="{M}" xmlns:w="{W}"><m:oMath>' + mr("x") + mr("=") + mr("1")
                + '</m:oMath><m:oMath>' + mr("y") + mr("=") + mr("2") + '</m:oMath></m:oMathPara>')
        import xml.etree.ElementTree as ET
        el = ET.fromstring(para)
        self.assertEqual(self.dd.omml_metin(el), "x=1, y=2")
        self.assertEqual(self.dd.denklem_etiketi(el), "[Denklem: x=1, y=2]")
        bos = _m_dugum('<m:r><m:rPr><m:sty m:val="p"/></m:rPr></m:r>')
        self.assertEqual(self.dd.omml_metin(bos), "")
        self.assertEqual(self.dd.denklem_etiketi(bos), "[Denklem]")


# --------------------------------------------------------------------------- #
# docx_donustur: B yolu (mammoth), A yolu (stdlib), gorsel tavir/figures, tablo, hatalar
# --------------------------------------------------------------------------- #
class DocxDonusturTestleri(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        cls.dd = load_mod("docx_donustur_ut", DOCX_MOD)

    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.space = self.tmp / "space"
        for sub in ("sources/raw", "cleaned", "outputs/logs"):
            (self.space / sub).mkdir(parents=True, exist_ok=True)
        self.raw = self.space / "sources" / "raw"

    def _gd(self):
        try:
            import gorsel_donustur
            return gorsel_donustur
        except Exception:
            return None

    # --- B yolu: kapsamli belge ---
    def test_kapsamli_docx_b_yolu_mammoth(self):
        p = self.tmp / "kapsamli.docx"
        png = make_kapsamli_docx(p)
        r = self.dd.donustur(p)
        if r["engine"] != "mammoth+python-docx":
            self.skipTest(f"B yolu (mammoth+lxml+python-docx) yok: engine={r['engine']}")
        md = r["govde"]
        self.assertIn("# Giriş", md)
        # OMML: satir ici + ayri paragraf + dipnot icindeki denklem
        self.assertIn("[Denklem: x^(2)+a/b]", md)
        self.assertIn("[Denklem: E=m^(2)]", md)
        self.assertIn("DIPNOT: [Denklem: a+b]", md)
        # izlenen silme isaretli, izlenen ekleme korunur; paragraf isareti silmesi ayrica isaretlenmez
        self.assertIn("[silindi: silinen kısım]", md)
        self.assertEqual(md.count("[silindi"), 1)
        self.assertIn("eklenen kısım", md)
        self.assertIn("ve son.", md)
        # gorsel: base64 gomulmez, alt metin + boyut etiketi
        self.assertNotIn("data:image", md)
        self.assertNotIn("base64", md)
        self.assertNotIn("KOVNTK", md)
        self.assertIn("**Görsel gorsel1:** KANAT PROFILI (200x100) — [görsel: gorsel1 (200x100)]", md)
        # tablo basligi duzgun (bos baslik satiri yok)
        self.assertIn("| Ad | Değer |\n| --- | --- |\n| lr | 0.001 |", md)
        self.assertNotIn("|  |  |", md)
        # ustbilgi/altbilgi/yorum
        for parca in ("USTBILGI-BASLIK", "ALTBILGI-SAYFA", "YORUM-NOTU"):
            self.assertIn(parca, md)
        self.assertEqual(r["sayaclar"]["denklem"], 3)
        self.assertEqual(r["sayaclar"]["silindi"], 1)
        self.assertEqual(r["sayaclar"]["gorsel"], 1)
        self.assertEqual(r["sayaclar"]["gorsel_tasvir"], 0)
        self.assertEqual(len(r["gorseller"]), 1)
        g = r["gorseller"][0]
        self.assertEqual((g["etiket"], g["uzanti"], g["alt"], g["genislik"], g["yukseklik"]),
                         ("gorsel1", ".png", "KANAT PROFILI", 200, 100))
        self.assertEqual(g["veri"], png)
        self.assertIsNone(g["dosya"])
        self.assertIsNone(g["tasvir"])
        self.assertFalse((self.space / "sources" / "figures").exists())  # saf cagri diske yazmaz

    def test_kapsamli_docx_stdlib_yolu(self):
        p = self.tmp / "kapsamli.docx"
        make_kapsamli_docx(p)
        r = self.dd.donustur(p, motor="stdlib")
        md = r["govde"]
        self.assertEqual(r["engine"], "stdlib")
        self.assertIn("# Giriş", md)
        self.assertIn("[Denklem: x^(2)+a/b]", md)
        self.assertIn("[Denklem: E=m^(2)]", md)
        self.assertIn("[silindi: silinen kısım]", md)
        self.assertEqual(md.count("[silindi"), 1)
        self.assertIn("eklenen kısım", md)
        self.assertIn("**Görsel gorsel1:** KANAT PROFILI (200x100) — [görsel: gorsel1 (200x100)]", md)
        self.assertNotIn("data:image", md)
        self.assertNotIn("KOVNTK", md)
        self.assertIn("Ad | Değer", md)
        self.assertIn("lr | 0.001", md)
        # A yolu eski davranis: ustbilgi/altbilgi/dipnot/yorum eklenmez (test_ofis sozlesmesi)
        for parca in ("USTBILGI-BASLIK", "ALTBILGI-SAYFA", "YORUM-NOTU", "DIPNOT:"):
            self.assertNotIn(parca, md)
        self.assertEqual((r["sayaclar"]["denklem"], r["sayaclar"]["silindi"],
                          r["sayaclar"]["gorsel"]), (2, 1, 1))
        self.assertEqual(len(r["gorseller"]), 1)
        self.assertEqual(r["gorseller"][0]["alt"], "KANAT PROFILI")
        # stdlib_govde saf metin ile ayni; metin_donustur.docx_metin de ayni yolu kullanir
        self.assertEqual(self.dd.stdlib_govde(p), md)
        metin = load_mod("metin_donustur_docx_ut_a", METIN_MOD)
        self.assertEqual(metin.docx_metin(p), md)

    # --- gomulu gorsel: kaydetme + tasvir (mock) + env'ler ---
    def test_gorsel_kaydetme_ve_tasvir_mock(self):
        gd = self._gd()
        if gd is None:
            self.skipTest("gorsel_donustur modülü yok")
        p = self.tmp / "kapsamli.docx"
        png = make_kapsamli_docx(p)
        sahte = {"metin": "Mavi dikdörtgen bir görsel.\n\nİkinci satır.", "hata": None,
                 "meta": {"ext": ".png"}}
        with mock.patch.object(gd, "aciklama_uret", return_value=sahte) as m_uret:
            r = self.dd.donustur(p, space=self.space, slug="rapor")
        if r["engine"] == "stdlib":
            self.skipTest("B yolu yok; tasvir B yolunda test edilir")
        self.assertEqual(m_uret.call_count, 1)
        arg = m_uret.call_args[0][0]
        self.assertIsInstance(arg, Path)
        self.assertEqual(arg.name, "gorsel1.png")
        hedef = self.space / "sources" / "figures" / "rapor" / "gorsel1.png"
        self.assertTrue(hedef.is_file())
        self.assertEqual(hedef.read_bytes(), png)
        md = r["govde"]
        self.assertIn("**Görsel gorsel1:** KANAT PROFILI (200x100) — Mavi dikdörtgen bir görsel. "
                      "İkinci satır.", md)
        self.assertNotIn("data:image", md)
        self.assertNotIn("[görsel: gorsel1", md)
        g = r["gorseller"][0]
        self.assertEqual(g["dosya"], "sources/figures/rapor/gorsel1.png")
        self.assertEqual(g["tasvir"], "Mavi dikdörtgen bir görsel. İkinci satır.")
        self.assertEqual(r["sayaclar"]["gorsel_tasvir"], 1)
        # A yolu (stdlib) da gorseli kaydeder ve ayni sekilde tasvir uretir
        sp2 = self.tmp / "space2"
        with mock.patch.object(gd, "aciklama_uret",
                               return_value={"metin": "A yolu tasviri.", "hata": None,
                                             "meta": {}}) as m2:
            r2 = self.dd.donustur(p, space=sp2, slug="rapor", motor="stdlib")
        self.assertEqual(r2["engine"], "stdlib")
        self.assertEqual(m2.call_count, 1)
        self.assertTrue((sp2 / "sources" / "figures" / "rapor" / "gorsel1.png").is_file())
        self.assertIn("**Görsel gorsel1:** KANAT PROFILI (200x100) — A yolu tasviri.", r2["govde"])
        self.assertEqual(r2["sayaclar"]["gorsel_tasvir"], 1)

    def test_tasvir_kapali_env_api_hatasi_ve_kucuk_gorsel(self):
        gd = self._gd()
        if gd is None:
            self.skipTest("gorsel_donustur modülü yok")
        p = self.tmp / "kapsamli.docx"
        make_kapsamli_docx(p)
        # KOVAN_GOMULU_GORSEL_TASVIR=0 -> API cagrilmaz, gorsel yine kaydedilir, etiket kalir
        with mock.patch.dict(os.environ, {"KOVAN_GOMULU_GORSEL_TASVIR": "0"}):
            with mock.patch.object(gd, "aciklama_uret",
                                   return_value={"metin": "olmamali", "hata": None}) as m:
                r = self.dd.donustur(p, space=self.space, slug="rapor")
        self.assertEqual(m.call_count, 0)
        self.assertIsNone(r["gorseller"][0]["tasvir"])
        self.assertIn("**Görsel gorsel1:** KANAT PROFILI (200x100) — [görsel: gorsel1 (200x100)]", r["govde"])
        self.assertTrue((self.space / "sources" / "figures" / "rapor" / "gorsel1.png").is_file())
        self.assertEqual(r["sayaclar"]["gorsel_tasvir"], 0)
        # API hatasi -> etiket kalir, istisna yok
        with mock.patch.object(gd, "aciklama_uret",
                               return_value={"metin": "", "hata": "API kapalı", "meta": {}}) as m2:
            r2 = self.dd.donustur(p, space=self.space, slug="rapor")
        self.assertEqual(m2.call_count, 1)
        self.assertIsNone(r2["gorseller"][0]["tasvir"])
        self.assertIn("**Görsel gorsel1:** KANAT PROFILI (200x100) — [görsel: gorsel1 (200x100)]", r2["govde"])
        # <64 px gorsel -> tasvir uretilmez (API cagrilmaz)
        pk = self.tmp / "kucuk.docx"
        make_gorsel_docx(pk, boyutlar=((16, 16),), altlar=("KUCUK-ALT",))
        with mock.patch.object(gd, "aciklama_uret",
                               return_value={"metin": "olmamali", "hata": None}) as m3:
            rk = self.dd.donustur(pk, space=self.space, slug="kucuk")
        self.assertEqual(m3.call_count, 0)
        self.assertIsNone(rk["gorseller"][0]["tasvir"])
        self.assertIn("**Görsel gorsel1:** KUCUK-ALT (16x16) — [görsel: gorsel1 (16x16)]", rk["govde"])
        self.assertTrue((self.space / "sources" / "figures" / "kucuk" / "gorsel1.png").is_file())

    def test_tasvir_limiti_env_max(self):
        gd = self._gd()
        if gd is None:
            self.skipTest("gorsel_donustur modülü yok")
        p = self.tmp / "iki.docx"
        make_gorsel_docx(p, boyutlar=((200, 100), (80, 80)), altlar=("BIRINCI-ALT", "IKINCI-ALT"))
        with mock.patch.dict(os.environ, {"KOVAN_GOMULU_GORSEL_MAX": "1"}):
            with mock.patch.object(gd, "aciklama_uret",
                                   return_value={"metin": "Tek tasvir.", "hata": None,
                                                 "meta": {}}) as m:
                r = self.dd.donustur(p, space=self.space, slug="iki")
        self.assertEqual(m.call_count, 1)
        self.assertEqual(m.call_args[0][0].name, "gorsel1.png")
        self.assertEqual(len(r["gorseller"]), 2)
        self.assertEqual(r["gorseller"][0]["tasvir"], "Tek tasvir.")
        self.assertIsNone(r["gorseller"][1]["tasvir"])
        self.assertEqual(r["sayaclar"]["gorsel"], 2)
        self.assertEqual(r["sayaclar"]["gorsel_tasvir"], 1)
        md = r["govde"]
        self.assertIn("**Görsel gorsel1:** BIRINCI-ALT (200x100) — Tek tasvir.", md)
        self.assertIn("**Görsel gorsel2:** IKINCI-ALT (80x80) — [görsel: gorsel2 (80x80)]", md)
        self.assertTrue((self.space / "sources" / "figures" / "iki" / "gorsel2.png").is_file())

    # --- AlternateContent (Choice/Fallback) + metin kutusu ---
    def test_alternatecontent_tek_gorsel_ve_metin_kutusu(self):
        png = _xml_uretim_zamani_png(160, 80)
        alt = ('<w:p><w:r><mc:AlternateContent><mc:Choice Requires="wps">'
               + cizim_xml(rid="rId5", alt="ALTERNATE-ALT", cx=str(160 * 9525), cy=str(80 * 9525))
               + '</mc:Choice><mc:Fallback><w:pict><v:shape id="s1" alt="FALLBACK-ALT" '
                 'style="width:160pt;height:80pt"><v:imagedata r:id="rId5"/></v:shape></w:pict>'
                 '</mc:Fallback></mc:AlternateContent></w:r></w:p>')
        txbx = ('<w:p><w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing><wp:inline>'
                '<wp:extent cx="914400" cy="457200"/><wp:docPr id="9" name="Metin Kutusu 9"/>'
                '<a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
                '<wps:wsp><wps:txbx><w:txbxContent><w:p><w:r><w:t>KUTU-ICERIGI</w:t></w:r></w:p>'
                '</w:txbxContent></wps:txbx></wps:wsp></a:graphicData></a:graphic></wp:inline>'
                '</w:drawing></mc:Choice><mc:Fallback><w:pict><v:shape id="s2"><v:textbox>'
                '<w:txbxContent><w:p><w:r><w:t>KUTU-FALLBACK</w:t></w:r></w:p></w:txbxContent>'
                '</v:textbox></v:shape></w:pict></mc:Fallback></mc:AlternateContent></w:r></w:p>')
        p = self.tmp / "alternate.docx"
        rels_ek = f'<Relationship Id="rId5" Type="{R}/image" Target="media/image1.png"/>'
        _paket_yaz(p, alt + txbx, rels_ek=rels_ek, media={"word/media/image1.png": png},
                   header_rid=False)
        for motor in ("auto", "stdlib"):
            with self.subTest(motor=motor):
                r = self.dd.donustur(p, motor=motor)
                md = r["govde"]
                self.assertEqual(len(r["gorseller"]), 1)  # Fallback kopyasi sayilmaz
                self.assertEqual(r["gorseller"][0]["alt"], "ALTERNATE-ALT")
                self.assertEqual(md.count("[görsel: gorsel1"), 1)
                self.assertNotIn("FALLBACK-ALT", md)
                # metin kutusu metni korunur (mammoth Fallback'i, stdlib Choice'i secer)
                self.assertTrue("KUTU-ICERIGI" in md or "KUTU-FALLBACK" in md, md)
                if motor == "stdlib":
                    self.assertIn("KUTU-ICERIGI", md)
                    self.assertNotIn("KUTU-FALLBACK", md)

    # --- tablo basligi ---
    def test_tablo_bos_baslik_duzeltme_birim(self):
        md = "Önce\n\n|  |  |\n| --- | --- |\n| Ad | Değer |\n| lr | 0.001 |\n\nSonra"
        out = self.dd.tablolari_duzelt(md)
        self.assertIn("| Ad | Değer |\n| --- | --- |\n| lr | 0.001 |", out)
        self.assertNotIn("|  |  |", out)
        self.assertTrue(out.startswith("Önce\n\n"))
        self.assertTrue(out.endswith("\n\nSonra"))
        # dolu baslik degismez
        iyi = "| Ad | Değer |\n| --- | --- |\n| lr | 0.001 |"
        self.assertEqual(self.dd.tablolari_duzelt(iyi), iyi)
        # tek veri satiri: ilk veri baslik olur
        tek = "|  |  |\n| --- | --- |\n| A | B |"
        self.assertEqual(self.dd.tablolari_duzelt(tek), "| A | B |\n| --- | --- |")
        # yalniz bos baslik + ayirac: tablo dusurulur
        self.assertEqual(self.dd.tablolari_duzelt("|  |  |\n| --- | --- |"), "")
        # 3 sutunlu bos baslik
        uc = "|  |  |  |\n| --- | --- | --- |\n| a | b | c |\n| 1 | 2 | 3 |"
        self.assertEqual(self.dd.tablolari_duzelt(uc),
                         "| a | b | c |\n| --- | --- | --- |\n| 1 | 2 | 3 |")

    def test_tablo_docx_ciktisi_baslik_ve_veri_sirali(self):
        p = self.tmp / "tablo.docx"
        make_basit_docx(p, paragraphs=[("Giriş", "Heading1"), ("Tablo öncesi")],
                        table=[["Ad", "Değer"], ["lr", "0.001"], ["Kn", "0.5"]])
        for motor in ("auto", "stdlib"):
            with self.subTest(motor=motor):
                r = self.dd.donustur(p, motor=motor)
                md = r["govde"]
                if motor == "auto" and r["engine"].startswith("mammoth"):
                    self.assertIn("| Ad | Değer |\n| --- | --- |\n| lr | 0.001 |\n| Kn | 0.5 |", md)
                    self.assertNotIn("|  |  |", md)
                else:
                    self.assertIn("Ad | Değer", md)
                    self.assertIn("lr | 0.001", md)
                    self.assertIn("Kn | 0.5", md)

    def test_tablo_hucresinde_omml_ve_izlenen_silme(self):
        om = ('<m:oMath>' + mr("a") + mr("+") + mr("b") + '</m:oMath>')
        govde = ('<w:tbl><w:tr>'
                 '<w:tc><w:p><w:r><w:t xml:space="preserve">Hücre: </w:t></w:r>' + om
                 + '</w:p></w:tc>'
                 '<w:tc><w:p><w:r><w:t xml:space="preserve">Sil: </w:t></w:r>'
                 '<w:del w:id="5" w:author="A" w:date="2026-01-01T00:00:00Z"><w:r>'
                 '<w:delText>eski değer</w:delText></w:r></w:del>'
                 '<w:r><w:t xml:space="preserve"> yeni</w:t></w:r></w:p></w:tc>'
                 '</w:tr></w:tbl>')
        p = self.tmp / "hucre.docx"
        _paket_yaz(p, govde, header_rid=False)
        for motor in ("auto", "stdlib"):
            with self.subTest(motor=motor):
                md = self.dd.donustur(p, motor=motor)["govde"]
                self.assertIn("[Denklem: a+b]", md)
                self.assertIn("[silindi: eski değer]", md)
                self.assertIn("yeni", md)
                self.assertNotIn("KOVNTK", md)

    # --- motor yedekleri ---
    def test_python_docx_ve_stdlib_yedek_motorlar(self):
        p = self.tmp / "kapsamli.docx"
        make_kapsamli_docx(p)
        with mock.patch.dict(sys.modules, {"mammoth": None}):
            r = self.dd.donustur(p)
        self.assertEqual(r["engine"], "python-docx+xml")
        md = r["govde"]
        self.assertIn("# Giriş", md)
        self.assertIn("Formül:", md)
        self.assertIn("USTBILGI-BASLIK", md)
        self.assertIn("ALTBILGI-SAYFA", md)
        self.assertIn("YORUM-NOTU", md)
        self.assertIn("DIPNOT:", md)
        self.assertEqual(r["sayaclar"]["gorsel"], 0)  # python-docx govdesi gorsel cikarmaz
        with mock.patch.dict(sys.modules, {"mammoth": None, "docx": None}):
            r2 = self.dd.donustur(p)
        self.assertEqual(r2["engine"], "stdlib")
        self.assertIn("[Denklem: x^(2)+a/b]", r2["govde"])
        self.assertNotIn("USTBILGI-BASLIK", r2["govde"])

    # --- bozuk dosyalar ---
    def test_bozuk_docx_valueerror(self):
        bozuk = self.tmp / "bozuk.docx"
        bozuk.write_bytes(b"PK\x03\x04 bu bozuk bir zip")
        for fn in (self.dd.donustur, self.dd.stdlib_govde):
            with self.assertRaises(ValueError) as cm:
                fn(bozuk)
            self.assertIn("zip", str(cm.exception).lower())
        eksik = self.tmp / "eksik.docx"
        with zipfile.ZipFile(eksik, "w") as z:
            z.writestr("word/baska.xml", "<x/>")
        for fn in (self.dd.donustur, self.dd.stdlib_govde):
            with self.assertRaises(ValueError) as cm:
                fn(eksik)
            self.assertIn("word/document.xml", str(cm.exception))
        kotu = self.tmp / "kotu.docx"
        with zipfile.ZipFile(kotu, "w") as z:
            z.writestr("word/document.xml", "<w:document><bozuk")
        for fn in (self.dd.donustur, self.dd.stdlib_govde):
            with self.assertRaises(ValueError) as cm:
                fn(kotu)
            self.assertIn("document.xml", str(cm.exception))

    # --- metin_donustur.isle entegrasyonu ---
    def test_isle_entegrasyonu_meta_engine_gorseller_ve_sayfa(self):
        gd = self._gd()
        if gd is None:
            self.skipTest("gorsel_donustur modülü yok")
        metin = load_mod("metin_donustur_docx_ut", METIN_MOD)
        png = make_kapsamli_docx(self.raw / "Rapor 01.docx")
        (self.raw / "not.txt").write_text("kısa not", encoding="utf-8")
        with mock.patch.object(gd, "aciklama_uret",
                               return_value={"metin": "Rapor görseli açıklaması.", "hata": None,
                                             "meta": {"ext": ".png"}}) as m:
            n = metin.isle(self.space, sessiz=True)
        self.assertEqual(n, {"islenen": 2, "atlanan": 0, "hatali": 0})
        md_yol = self.space / "cleaned" / "rapor-01" / "rapor-01.md"
        md = md_yol.read_text(encoding="utf-8")
        self.assertTrue(md.startswith("# rapor-01\n"))
        bloklar = page_markers(md)
        self.assertEqual([no for no, _ in bloklar], list(range(1, len(bloklar) + 1)))
        for _no, b in bloklar:
            self.assertLessEqual(len(b), 2400)
        icerik = md_yol.read_text(encoding="utf-8")
        self.assertIn("[Denklem: x^(2)+a/b]", icerik)
        self.assertIn("[silindi: silinen kısım]", icerik)
        self.assertNotIn("data:image", icerik)
        self.assertNotIn("KOVNTK", icerik)
        meta = json.loads((md_yol.parent / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["kind"], "docx")
        self.assertEqual(meta["ext"], ".docx")
        self.assertEqual(meta["redacted"], 0)
        self.assertEqual(meta["gorseller"], 1)
        self.assertEqual(meta["sayfa"], len(bloklar))
        self.assertIn(meta["engine"], ("mammoth+python-docx", "mammoth+xml",
                                       "python-docx+xml", "stdlib"))
        fig = self.space / "sources" / "figures" / "rapor-01" / "gorsel1.png"
        self.assertTrue(fig.is_file())
        self.assertEqual(fig.read_bytes(), png)
        if meta["engine"].startswith("mammoth"):
            self.assertEqual(m.call_count, 1)
            self.assertIn("**Görsel gorsel1:** KANAT PROFILI (200x100) — Rapor görseli açıklaması.",
                          icerik)
        else:
            self.assertIn("KANAT PROFILI", icerik)
        # ikinci kosu: resume -> atlanir
        n2 = metin.isle(self.space, sessiz=True)
        self.assertEqual(n2, {"islenen": 0, "atlanan": 2, "hatali": 0})
        # izole modul yokmus gibi: eski stdlib yol (docx_donustur olmadan) yine calisir
        metin2 = load_mod("metin_donustur_docx_ut_izole", METIN_MOD)
        metin2.docx_donustur = None
        with mock.patch.object(metin2, "_docx_mod", return_value=None):
            txt = metin2.docx_metin(self.raw / "Rapor 01.docx")
        self.assertIn("# Giriş", txt)
        self.assertNotIn("USTBILGI-BASLIK", txt)

    def test_isle_bozuk_docx_hatali_digerleri_surer(self):
        metin = load_mod("metin_donustur_docx_ut_b", METIN_MOD)
        (self.raw / "bozuk.docx").write_bytes(b"PK\x03\x04 bozuk")
        make_basit_docx(self.raw / "saglam.docx", paragraphs=[("Başlık", "Heading1"), ("Gövde")])
        n = metin.isle(self.space, sessiz=True)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 1})
        self.assertFalse((self.space / "cleaned" / "bozuk").exists())
        md = (self.space / "cleaned" / "saglam" / "saglam.md").read_text(encoding="utf-8")
        self.assertIn("Gövde", md)
        meta = json.loads((self.space / "cleaned" / "saglam" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual((meta["kind"], meta["ext"], meta["gorseller"], meta["sayfa"], meta["redacted"]),
                         ("docx", ".docx", 0, 1, 0))
        self.assertIn(meta["engine"], ("mammoth+python-docx", "mammoth+xml",
                                       "python-docx+xml", "stdlib"))

    def test_uzun_docx_2400_bloklara_bolunur(self):
        metin = load_mod("metin_donustur_docx_ut_c", METIN_MOD)
        paragraflar = [(f"Paragraf {i:02d} " + ("kelime " * 30)).strip() for i in range(40)]
        make_basit_docx(self.raw / "uzun.docx", paragraphs=paragraflar)
        n = metin.isle(self.space, sessiz=True)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})
        yol = self.space / "cleaned" / "uzun" / "uzun.md"
        md = yol.read_text(encoding="utf-8")
        bloklar = page_markers(md)
        self.assertGreaterEqual(len(bloklar), 4)
        self.assertEqual([no for no, _ in bloklar], list(range(1, len(bloklar) + 1)))
        for _no, b in bloklar:
            self.assertLessEqual(len(b), 2400)
        hepsi = "\n".join(b for _no, b in bloklar)
        self.assertIn("Paragraf 00", hepsi)
        self.assertIn("Paragraf 39", hepsi)
        meta = json.loads((yol.parent / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["sayfa"], len(bloklar))


if __name__ == "__main__":
    unittest.main(verbosity=2)


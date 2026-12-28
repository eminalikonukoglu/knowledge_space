# -*- coding: utf-8 -*-
"""JATS/TEI → Markdown ve XML güvenlik testleri."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from kaynak_toplama import jats as J  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "kaynak_toplama"


class JatsTest(unittest.TestCase):
    def test_jats_md(self):
        md = J.jats_md((FIX / "sample_jats.xml").read_bytes())
        self.assertIn("# Synthetic microplastics in coastal waters: a review", md)
        self.assertIn("## Özet", md)
        self.assertIn("This study examines synthetic microplastics", md)
        self.assertIn("## Introduction", md)
        self.assertIn("## Methods", md)
        self.assertIn("- Sample A", md)
        self.assertIn("[Şekil:", md)
        self.assertIn("[Tablo:", md)
        self.assertIn("## Kaynaklar", md)
        self.assertIn("Yılmaz A.", md)
        self.assertNotIn("<p>", md)

    def test_tei_md(self):
        md = J.tei_md((FIX / "sample_tei.xml").read_bytes())
        self.assertIn("# Synthetic TEI example", md)
        self.assertIn("## Özet", md)
        self.assertIn("## Introduction", md)
        self.assertIn("First paragraph of the synthetic TEI text.", md)
        self.assertIn("[Şekil: An example figure description.]", md)
        self.assertIn("## Discussion", md)

    def test_md_uret_oto_algilama(self):
        a = J.md_uret((FIX / "sample_jats.xml").read_bytes())
        b = J.md_uret((FIX / "sample_tei.xml").read_bytes())
        self.assertIn("# Synthetic microplastics", a)
        self.assertIn("# Synthetic TEI example", b)

    def test_xxe_reddedilir(self):
        with self.assertRaises(J.XmlHatasi):
            J.jats_md((FIX / "xxe.xml").read_bytes())
        with self.assertRaises(J.XmlHatasi):
            J.xml_guvenli_coz((FIX / "xxe.xml").read_bytes())

    def test_dtd_orta_yerde_de_reddedilir(self):
        veri = (FIX / "sample_jats.xml").read_bytes().replace(b"<body>", b"<!ENTITY x 'y'><body>", 1)
        # ENTITY bildirimi DOCTYPE dışında geçersizdir ama güvenlik kapısı yine de yakalar
        with self.assertRaises(J.XmlHatasi):
            J.xml_guvenli_coz(veri)

    def test_bozuk_xml(self):
        with self.assertRaises(J.XmlHatasi):
            J.jats_md(b"<article><front>")
        with self.assertRaises(J.XmlHatasi):
            J.jats_md(b"bu xml degil")

    def test_iceriksiz_article(self):
        veri = b"<article><front><article-meta><title-group><article-title>Bos</article-title></title-group></article-meta></front></article>"
        with self.assertRaises(J.XmlHatasi):
            J.jats_md(veri)

    def test_yanlis_kok(self):
        with self.assertRaises(J.XmlHatasi):
            J.jats_md(b"<html><body><p>x</p></body></html>")
        with self.assertRaises(J.XmlHatasi):
            J.tei_md((FIX / "sample_jats.xml").read_bytes())

    def test_dugum_siniri(self):
        with mock.patch.object(J, "MAX_DUGUM", 3):
            with self.assertRaises(J.XmlHatasi):
                J.xml_guvenli_coz((FIX / "sample_jats.xml").read_bytes())

    def test_derinlik_siniri(self):
        with mock.patch.object(J, "MAX_DERINLIK", 3):
            with self.assertRaises(J.XmlHatasi):
                J.xml_guvenli_coz((FIX / "sample_jats.xml").read_bytes())

    def test_boyut_siniri(self):
        veri = (FIX / "sample_jats.xml").read_bytes()
        with mock.patch.object(J, "MAX_XML_BAYT", 10):
            with self.assertRaises(J.XmlHatasi):
                J.xml_guvenli_coz(veri)


if __name__ == "__main__":
    unittest.main()

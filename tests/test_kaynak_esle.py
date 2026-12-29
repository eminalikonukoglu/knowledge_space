# -*- coding: utf-8 -*-
"""Tekilleştirme, birleştirme, ilişki ve sıralama testleri."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from kaynak_toplama import esle, politika  # noqa: E402
from kaynak_toplama.kayit import Kayit, Sorgu, kayit_id  # noqa: E402
import kaynak_veri as kv  # noqa: E402


def _k(**kw):
    kw.setdefault("baslik", "Synthetic microplastics in coastal waters")
    return Kayit(**kw)


class TekillestirTest(unittest.TestCase):
    def test_ayni_doi_uc_kaynaktan_bir_kayit(self):
        a = _k(kaynaklar=["openalex"], doi="10.1000/x", ozet="kisa", atif_sayisi=5, acik_erisim=True,
               yazarlar=["Ayşe Yılmaz"])
        a.dosya_ekle("https://example.org/a.pdf", "pdf", True, "openalex_external")
        b = _k(kaynaklar=["crossref"], doi="https://doi.org/10.1000/X", ozet="daha uzun bir ozet metni", atif_sayisi=9,
               acik_erisim=None, dergi_yayinci="Journal of Synthetic Examples")
        b.dosya_ekle("https://example.org/a.pdf", "pdf", True, "crossref_link")
        b.dosya_ekle("https://example.org/b.xml", "xml-jats", True, "europepmc")
        c = _k(kaynaklar=["europepmc"], doi="10.1000/x", acik_erisim=False, atif_sayisi=7,
               dis_kimlikler={"pmcid": "PMC9000001", "pmid": "35123456"})
        tek = esle.tekillestir([a, b, c])
        self.assertEqual(len(tek), 1)
        k = tek[0]
        self.assertEqual(set(k.kaynaklar), {"openalex", "crossref", "europepmc"})
        self.assertEqual(k.ozet, "daha uzun bir ozet metni")
        self.assertEqual(k.atif_sayisi, 9)
        self.assertTrue(k.acik_erisim)
        self.assertEqual(k.dergi_yayinci, "Journal of Synthetic Examples")
        self.assertEqual(k.dis_kimlikler.get("pmcid"), "PMC9000001")
        self.assertEqual(len(k.dosyalar), 2)
        self.assertRegex(k.id, kv.ID_DESENI)

    def test_baslik_yil_ile_birlesme(self):
        a = _k(baslik="Synthetic microplastics in coastal waters", yil=2022, kaynaklar=["openalex"])
        b = _k(baslik="SYNTHETIC  microplastics in coastal waters!", yil=2022, kaynaklar=["doaj"],
               doi="10.1000/sadece-b")
        tek = esle.tekillestir([a, b])
        self.assertEqual(len(tek), 1)
        self.assertEqual(tek[0].doi, "10.1000/sadece-b")

    def test_yil_farki_buyukse_birlesmez(self):
        a = _k(baslik="Synthetic microplastics in coastal waters", yil=2010)
        b = _k(baslik="Synthetic microplastics in coastal waters", yil=2022)
        self.assertEqual(len(esle.tekillestir([a, b])), 2)

    def test_farkli_doi_preprint_iliski(self):
        a = _k(baslik="Synthetic microplastics transport model", yil=2024, tur="preprint", kaynaklar=["arxiv"],
               dis_kimlikler={"arxiv": "2401.00001v2"}, doi="10.1000/preprint")
        b = _k(baslik="Synthetic microplastics transport model", yil=2024, tur="article", kaynaklar=["crossref"],
               doi="10.1000/published")
        tek = esle.tekillestir([a, b])
        self.assertEqual(len(tek), 2)
        pre = next(k for k in tek if k.tur == "preprint")
        pub = next(k for k in tek if k.tur == "article")
        self.assertIn({"tur": "preprint-of", "id": pub.id}, pre.iliskili)
        self.assertIn({"tur": "published-version-of", "id": pre.id}, pub.iliskili)

    def test_arxiv_surumleri_ayri_iliski(self):
        a = _k(baslik="Synthetic microplastics transport model", yil=2024, tur="preprint", doi=None,
               dis_kimlikler={"arxiv": "2401.00001v1"}, kaynaklar=["arxiv"])
        b = _k(baslik="Synthetic microplastics transport model", yil=2024, tur="preprint", doi=None,
               dis_kimlikler={"arxiv": "2401.00001v2"}, kaynaklar=["arxiv"])
        tek = esle.tekillestir([a, b])
        self.assertEqual(len(tek), 2)
        v2 = next(k for k in tek if k.dis_kimlikler["arxiv"].endswith("v2"))
        v1 = next(k for k in tek if k.dis_kimlikler["arxiv"].endswith("v1"))
        self.assertIn({"tur": "yeni-surum", "id": v2.id}, v1.iliskili)
        self.assertIn({"tur": "onceki-surum", "id": v1.id}, v2.iliskili)

    def test_isbn_birlesmesi(self):
        a = _k(baslik="Synthetic Book One", yil=2000, dis_kimlikler={"isbn": ["9780306406157"]})
        b = _k(baslik="Synthetic Book One", yil=2001, dis_kimlikler={"isbn": ["9780306406157"]})
        self.assertEqual(len(esle.tekillestir([a, b])), 1)

    def test_lisans_cakismasi_birlestirmede(self):
        a = _k(doi="10.1000/z", lisans={"ifade": "CC BY 4.0"})
        b = _k(doi="10.1000/z", lisans={"ifade": "All rights reserved"})
        tek = esle.tekillestir([a, b])
        self.assertEqual(len(tek), 1)
        self.assertIn("çoklu", tek[0].lisans.get("ifade", "").lower() or "")
        politika.siniflandir(tek[0])
        self.assertEqual((tek[0].kosul, tek[0].hukuki_durum), ("belirsiz", "lisans_kisitli"))

    def test_id_cakismasi_sonek(self):
        # 50 karakterden sonra ayrışan iki başlık aynı slug'ı üretir → id çakışması sonekle çözülür
        kok = "synthetic " * 6
        a = _k(baslik=kok + "alpha beta gamma delta epsilon zeta eta theta", yil=2020, url="https://example.org/1")
        b = _k(baslik=kok + "one two three four five six seven eight nine ten", yil=2020, url="https://example.org/2")
        tek = esle.tekillestir([a, b])
        self.assertEqual(len(tek), 2)
        idler = [k.id for k in tek]
        self.assertEqual(len(set(idler)), 2)
        self.assertTrue(any(i.endswith("-2") for i in idler), idler)
        for i in idler:
            self.assertRegex(i, kv.ID_DESENI)

    def test_bos_liste(self):
        self.assertEqual(esle.tekillestir([]), [])
        self.assertEqual(esle.tekillestir(None), [])

    def test_ozet_ve_dosyalar(self):
        a = _k(doi="10.1000/m", kaynaklar=["openalex"])
        a.dosya_ekle("https://example.org/a.pdf", "pdf", True, "x")
        b = _k(doi="10.1000/m", kaynaklar=["zenodo"])
        b.dosya_ekle("https://example.org/a.pdf", "pdf", True, "y")
        b.dosya_ekle("https://example.org/b.pdf", "pdf", True, "y")
        tek = esle.tekillestir([a, b])
        self.assertEqual(len(tek[0].dosyalar), 2)

    def test_kitap_veri_kimlikleri_sert_anahtar_ve_birlestirme(self):
        # Gutenberg / Google Books / Open Library / IA / HathiTrust / OCLC / LCCN / HTID aynıysa kayıtlar birleşir
        for alan, deger in (("gutenberg", "1342"), ("googlebooks", "abc123"), ("openlibrary", "OL123W"),
                            ("ia", ["synthetic_item"]), ("hathitrust", ["123456"]), ("oclc", ["424023"]),
                            ("lccn", ["62009520"]), ("htid", ["mdp.39015025315527"])):
            self.assertIn(alan, esle._LISTE_ALANLAR, alan)
            a = _k(baslik=f"Book identity {alan} alpha", yil=2001, dis_kimlikler={alan: deger})
            b = _k(baslik=f"Book identity {alan} beta", yil=2002, dis_kimlikler={alan: deger})
            tek = esle.tekillestir([a, b])
            self.assertEqual(len(tek), 1, alan)
            anahtarlar = esle._sert_anahtarlar(tek[0])
            self.assertTrue(any(x.startswith(f"{alan}:") for x in anahtarlar), (alan, anahtarlar))
            self.assertIsInstance(tek[0].dis_kimlikler.get(alan), list, alan)  # _LISTE_ALANLAR birleştirmesi
        # farklı Gutenberg ID'leri (başlıklar benzemese de) ayrı kalır
        a = _k(baslik="Gutenberg kitap bir", yil=2000, dis_kimlikler={"gutenberg": "11"})
        b = _k(baslik="Gutenberg kitap iki", yil=2000, dis_kimlikler={"gutenberg": "22"})
        self.assertEqual(len(esle.tekillestir([a, b])), 2)
        # tanımlayıcı sayılır (başlık benzerliğiyle başka kayda bağlanmaz)
        self.assertTrue(esle._tanimlayici_var(a))

    def test_temel_anahtar_kitap_kimlikleri(self):
        from kaynak_toplama.adaptorler.temel import Adaptor
        self.assertEqual(Adaptor._anahtar(_k(baslik="A", dis_kimlikler={"gutenberg": 1342})), "gutenberg:1342")
        self.assertEqual(Adaptor._anahtar(_k(baslik="A", dis_kimlikler={"googlebooks": "gb1"})), "googlebooks:gb1")
        self.assertEqual(Adaptor._anahtar(_k(baslik="A", dis_kimlikler={"openlibrary": "OL1W"})), "openlibrary:OL1W")
        self.assertEqual(Adaptor._anahtar(_k(baslik="A", dis_kimlikler={"ia": ["item1"]})), "ia:item1")
        self.assertEqual(Adaptor._anahtar(_k(baslik="A", dis_kimlikler={"hathitrust": ["123"]})), "hathitrust:123")
        self.assertEqual(Adaptor._anahtar(_k(baslik="A", dis_kimlikler={"oclc": ["424023"]})), "oclc:424023")
        self.assertEqual(Adaptor._anahtar(_k(baslik="A", dis_kimlikler={"lccn": ["62009520"]})), "lccn:62009520")
        self.assertEqual(Adaptor._anahtar(_k(baslik="A", dis_kimlikler={"htid": ["mdp.1"]})), "htid:mdp.1")
        self.assertEqual(Adaptor._anahtar(_k(baslik="Synthetic Title", dis_kimlikler={})), "baslik:synthetic title")


class FiltreSiralaTest(unittest.TestCase):
    def _kayitlar(self):
        a = _k(baslik="A", yil=2010, dil="eng", tur="article", acik_erisim=True, atif_sayisi=100,
               doi="10.1000/a", kaynaklar=["openalex"])
        a.dosya_ekle("https://example.org/a.pdf", "pdf", True, "x")
        b = _k(baslik="B", yil=2024, dil="tr", tur="book", acik_erisim=False, atif_sayisi=1, doi="10.1000/b")
        c = _k(baslik="C", yil=None, dil=None, tur="preprint", acik_erisim=None, atif_sayisi=None, doi="10.1000/c")
        return [a, b, c]

    def test_filtreler(self):
        a, b, c = self._kayitlar()
        self.assertEqual([k.baslik for k in esle.filtrele([a, b, c], Sorgu(q="x", yil_min=2020))], ["B"])
        self.assertEqual([k.baslik for k in esle.filtrele([a, b, c], Sorgu(q="x", yil_max=2015))], ["A"])
        self.assertEqual([k.baslik for k in esle.filtrele([a, b, c], Sorgu(q="x", dil="en"))], ["A"])
        self.assertEqual([k.baslik for k in esle.filtrele([a, b, c], Sorgu(q="x", dil="tr"))], ["B"])
        self.assertEqual([k.baslik for k in esle.filtrele([a, b, c], Sorgu(q="x", turler=["book"]))], ["B"])
        self.assertEqual([k.baslik for k in esle.filtrele([a, b, c], Sorgu(q="x", oa_only=True))], ["A"])
        self.assertEqual([k.baslik for k in esle.filtrele([a, b, c], Sorgu(q="x", min_atif=10))], ["A"])

    def test_puanla_deterministik(self):
        a, b, c = self._kayitlar()
        kayitlar = [c, b, a]
        sonuc = [{"anahtar": "x", "kayitlar": [a, b, c]}]
        esle.puanla(kayitlar, sonuc, Sorgu(q="x"))
        ilk = [k.baslik for k in kayitlar]
        degerler = {k.baslik: k.puan for k in kayitlar}
        esle.puanla(kayitlar, sonuc, Sorgu(q="x"))
        self.assertEqual([k.baslik for k in kayitlar], ilk)
        self.assertEqual({k.baslik: k.puan for k in kayitlar}, degerler)
        self.assertEqual(ilk[0], "A")
        for k in kayitlar:
            self.assertGreaterEqual(k.puan, 0.0)
            self.assertLessEqual(k.puan, 1.0)

    def test_puanla_guncellik_simdi_yildan(self):
        # simdi_yil = datetime.now().year: bu yılki kayıt güncellikten 0.10 tam puan alır, 20 yıl eski alır 0
        from datetime import datetime
        y = datetime.now().year
        yeni = _k(baslik="A", yil=y, doi="10.1000/a")
        eski = _k(baslik="B", yil=y - 20, doi="10.1000/b")
        esle.puanla([eski, yeni], [{"anahtar": "x", "kayitlar": [yeni, eski]}], Sorgu(q="x"))
        self.assertEqual(yeni.puan, 0.61)   # 0.40 alaka + 0.06 oa(None) + 0.10 güncellik + 0.05 tür
        self.assertEqual(eski.puan, 0.11)   # 0.00 alaka + 0.06 oa(None) + 0.00 güncellik + 0.05 tür
        self.assertGreater(yeni.puan, eski.puan)


if __name__ == "__main__":
    unittest.main()

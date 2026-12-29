# -*- coding: utf-8 -*-
"""Adaptör sözleşme testleri — çevrimdışı fixture'larla (ağ yok, uyku yok)."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from kaynak_toplama import adaptorler as adp  # noqa: E402
from kaynak_toplama import politika  # noqa: E402
from kaynak_toplama.adaptorler import archive as archive_mod  # noqa: E402
from kaynak_toplama.adaptorler import europepmc as epmc_mod  # noqa: E402
from kaynak_toplama.adaptorler import unpaywall as upw_mod  # noqa: E402
from kaynak_toplama.adaptorler.archive import ArchiveAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.arxiv import ArxivAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.biorxiv import BiorxivAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.core import CoreAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.crossref import CrossrefAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.datacite import DataCiteAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.doaj import DoajAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.europepmc import EuropePmcAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.googlebooks import GoogleBooksAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.gutendex import GutendexAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.hathitrust import HathiTrustAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.openalex import OpenAlexAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.openlibrary import OpenLibraryAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.pubmed import PubMedAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.semanticscholar import SemanticScholarAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.zenodo import ZenodoAdaptor  # noqa: E402
from kaynak_toplama.ayarlar import Ayarlar  # noqa: E402
from kaynak_toplama.http import HttpHatasi, HttpIstemci  # noqa: E402
from kaynak_toplama.kayit import Kayit, Sorgu  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "kaynak_toplama"
ADRES = "https://example.org/sorgu"


def _icerik(ad: str) -> bytes:
    return (FIX / ad).read_bytes()


class SahteTasima:
    """URL parçası → (durum, başlıklar, gövde) eşlemesi; çağrıları kaydeder."""

    def __init__(self, rotalar):
        self.rotalar = rotalar
        self.cagrilar = []

    def __call__(self, url, method, headers, timeout):
        self.cagrilar.append({"url": url, "method": method, "headers": dict(headers)})
        for anahtar, yanit in self.rotalar:
            if anahtar in url:
                if callable(yanit):
                    return yanit(url, headers)
                durum, bas, govde = yanit
                return durum, bas, govde, url
        return 404, {}, b'{"error": "fixture yok"}', url


def _json_yanit(ad):
    return (200, {"content-type": "application/json"}, _icerik(ad))


def _istemci(rotalar, **ayar_kw):
    kw = {"eposta": "test@example.org", "onbellek": False}
    kw.update(ayar_kw)
    ay = Ayarlar(**kw)
    tasima = SahteTasima(rotalar)
    ist = HttpIstemci(ay, transport=tasima, uyku=lambda sn: None)
    return ist, tasima


def _k(**kw):
    kw.setdefault("baslik", "Synthetic test")
    return Kayit(**kw)


class OpenAlexTest(unittest.TestCase):
    def test_esleme_ve_politika(self):
        ist, tasima = _istemci([("api.openalex.org/works", _json_yanit("openalex_works.json"))])
        sonuc = OpenAlexAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertEqual(len(sonuc.kayitlar), 3)
        self.assertEqual(sonuc.toplam, 123)
        k = sonuc.kayitlar[0]
        self.assertEqual(k.dis_kimlikler["openalex"], "W1001")
        self.assertEqual(k.doi, "10.1000/kovan.2022.001")
        self.assertEqual(k.yil, 2022)
        self.assertEqual(k.tur, "article")
        self.assertEqual(k.yazarlar, ["Ayşe Yılmaz", "John Smith"])
        self.assertIn("synthetic microplastics", k.ozet.lower())
        self.assertIn("per_page=10", tasima.cagrilar[0]["url"])
        self.assertIn("mailto=test%40example.org", tasima.cagrilar[0]["url"])
        self.assertNotIn("Authorization", tasima.cagrilar[0]["headers"])
        f_pdf = [f for f in k.dosyalar if f["bicim"] == "pdf"]
        f_xml = [f for f in k.dosyalar if f["bicim"] == "xml-tei"]
        self.assertTrue(any(f.get("auth") == "openalex" for f in f_pdf))
        self.assertEqual(len(f_xml), 1)
        politika.siniflandir(k)
        self.assertEqual((k.kosul, k.hukuki_durum), ("acik", "acik_erisim"))
        self.assertEqual(k.lisans.get("spdx"), "CC-BY-4.0")
        k2, k3 = sonuc.kayitlar[1], sonuc.kayitlar[2]
        politika.siniflandir(k2)
        politika.siniflandir(k3)
        self.assertEqual((k2.kosul, k2.hukuki_durum), ("belirsiz", "abonelik_gerekli"))
        self.assertEqual(k2.kosul, "belirsiz")
        self.assertEqual(k3.lisans.get("spdx"), "CC-BY-NC-4.0")
        self.assertFalse(k3.lisans["ticari_izni"])

    def test_anahtar_baslikta_ve_filtreler(self):
        ist, tasima = _istemci([("api.openalex.org/works", _json_yanit("openalex_works.json"))], openalex_key="GIZLI123")
        sonuc = OpenAlexAdaptor().arama(Sorgu(q="microplastics", limit=5, oa_only=True, yil_min=2020, yil_max=2023,
                                              dil="en", turler=["article"]), ist)
        self.assertEqual(len(sonuc.kayitlar), 2)  # API filtre uygulamış gibi fixture döndü; yıl filtresi yerel
        cagri = tasima.cagrilar[0]
        self.assertEqual(cagri["headers"].get("Authorization"), "Bearer GIZLI123")
        self.assertNotIn("GIZLI123", cagri["url"])
        self.assertIn("is_oa%3Atrue", cagri["url"])
        self.assertIn("from_publication_date%3A2020-01-01", cagri["url"])
        self.assertIn("language%3Aen", cagri["url"])

    def test_429_ipucu(self):
        ist, _ = _istemci([("api.openalex.org/works", (429, {}, b"rate limit"))])
        sonuc = adp.hepsini_ara(Sorgu(q="x", limit=3), [OpenAlexAdaptor()], ist, isci=1)
        self.assertFalse(sonuc[0]["tamam"])
        self.assertIn("429", sonuc[0]["hata"])
        self.assertIn("OPENALEX_API_KEY", sonuc[0]["ipucu"])
        self.assertEqual(sonuc[0]["kayitlar"], [])


class CrossrefTest(unittest.TestCase):
    def test_esleme_ve_lisans(self):
        ist, tasima = _istemci([("api.crossref.org/works", _json_yanit("crossref_works.json"))])
        sonuc = CrossrefAdaptor().arama(Sorgu(q="microplastics", limit=10, oa_only=True), ist)
        self.assertEqual(sonuc.toplam, 77)
        self.assertEqual(len(sonuc.kayitlar), 1)
        k = sonuc.kayitlar[0]
        self.assertEqual(k.doi, "10.1000/kovan.2022.001")
        self.assertEqual(k.yil, 2022)
        self.assertEqual(k.tur, "article")
        self.assertEqual(k.yazarlar, ["Ayşe Yılmaz", "John Smith"])
        self.assertIn("This study examines", k.ozet)
        self.assertNotIn("<jats:p>", k.ozet)
        self.assertEqual(k.lisans.get("spdx"), "CC-BY-4.0")
        self.assertEqual(len(k.dosyalar), 1)
        self.assertEqual(k.dosyalar[0]["bicim"], "pdf")
        self.assertIn("select=", tasima.cagrilar[0]["url"])
        self.assertIn("mailto=", tasima.cagrilar[0]["url"])

    def test_kapali_kayit_dosyasiz(self):
        ist, _ = _istemci([("api.crossref.org/works", _json_yanit("crossref_works.json"))])
        sonuc = CrossrefAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertEqual(len(sonuc.kayitlar), 2)
        k = sonuc.kayitlar[1]
        self.assertEqual(k.tur, "report")
        self.assertIsNone(k.acik_erisim)
        self.assertEqual(k.dosyalar, [])
        politika.siniflandir(k)
        self.assertEqual((k.kosul, k.hukuki_durum), ("belirsiz", "bilinmiyor"))


class ArxivTest(unittest.TestCase):
    def test_esleme_ve_lisans(self):
        ist, tasima = _istemci([("export.arxiv.org/api/query", (200, {"content-type": "application/atom+xml"}, _icerik("arxiv_feed.xml")))])
        sonuc = ArxivAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertEqual(sonuc.toplam, 12)
        self.assertEqual(len(sonuc.kayitlar), 2)
        k = sonuc.kayitlar[0]
        self.assertEqual(k.dis_kimlikler["arxiv"], "2401.00001v2")
        self.assertEqual(k.tur, "preprint")
        self.assertEqual(k.doi, "10.1000/kovan.2024.004")
        self.assertEqual(k.yazarlar, ["Deniz Kaya", "Alex Rivera"])
        self.assertEqual(k.dergi_yayinci, "Journal of Synthetic Examples 2024")
        self.assertTrue(any(f["bicim"] == "pdf" for f in k.dosyalar))
        self.assertIn("search_query=all", tasima.cagrilar[0]["url"])
        politika.siniflandir(k)
        self.assertEqual((k.kosul, k.hukuki_durum), ("acik", "acik_erisim"))
        self.assertEqual(k.lisans.get("spdx"), "CC-BY-4.0")
        k2 = sonuc.kayitlar[1]
        politika.siniflandir(k2)
        self.assertEqual((k2.kosul, k2.hukuki_durum), ("acik", "acik_erisim"))
        self.assertIn("arXiv", k2.lisans.get("ifade") or "")
        self.assertIsNone(k2.acik_erisim_durumu == "closed" or None)

    def test_tur_filtresi_preprint_degilse_bos(self):
        ist, tasima = _istemci([("export.arxiv.org/api/query", (500, {}, b"x"))])
        sonuc = ArxivAdaptor().arama(Sorgu(q="x", limit=5, turler=["book"]), ist)
        self.assertEqual(sonuc.kayitlar, [])
        self.assertEqual(tasima.cagrilar, [])


class EuropePmcTest(unittest.TestCase):
    def test_esleme_ve_tam_metin_adaylari(self):
        ist, _ = _istemci([("europepmc/webservices/rest/search", _json_yanit("europepmc_search.json"))])
        sonuc = EuropePmcAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertEqual(sonuc.toplam, 25)
        self.assertEqual(len(sonuc.kayitlar), 2)
        k = sonuc.kayitlar[0]
        self.assertEqual(k.dis_kimlikler.get("pmcid"), "PMC9000001")
        self.assertEqual(k.dis_kimlikler.get("pmid"), "35123456")
        self.assertEqual(k.yil, 2022)
        self.assertEqual(k.atif_sayisi, 42)
        self.assertIn("microplastics", k.anahtar_kelimeler)
        xml = [f for f in k.dosyalar if f["bicim"] == "xml-jats"]
        self.assertEqual(xml[0]["url"], "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC9000001/fullTextXML")
        self.assertTrue(any(f["bicim"] == "pdf" for f in k.dosyalar))
        politika.siniflandir(k)
        self.assertEqual((k.kosul, k.hukuki_durum), ("acik", "acik_erisim"))
        k2 = sonuc.kayitlar[1]
        self.assertFalse(k2.acik_erisim)
        self.assertEqual(k2.dosyalar, [])
        politika.siniflandir(k2)
        self.assertEqual((k2.kosul, k2.hukuki_durum), ("belirsiz", "abonelik_gerekli"))


class DoajTest(unittest.TestCase):
    def test_esleme(self):
        ist, _ = _istemci([("doaj.org/api/search/articles/", _json_yanit("doaj_search.json"))])
        sonuc = DoajAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertEqual(sonuc.toplam, 11)
        self.assertEqual(len(sonuc.kayitlar), 2)
        k = sonuc.kayitlar[0]
        self.assertEqual(k.doi, "10.1000/kovan.2022.001")
        self.assertEqual(k.lisans.get("spdx"), "CC-BY-4.0")
        self.assertEqual(k.tur, "article")
        k2 = sonuc.kayitlar[1]
        self.assertEqual(k2.dosyalar[0]["bicim"], "pdf")
        politika.siniflandir(k2)
        self.assertEqual((k2.kosul, k2.hukuki_durum), ("kisisel", "acik_erisim_lisanssiz"))


class OpenLibraryTest(unittest.TestCase):
    def test_esleme_ve_erisim_durumlari(self):
        ist, _ = _istemci([("openlibrary.org/search.json", _json_yanit("openlibrary_search.json"))])
        sonuc = OpenLibraryAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertEqual(sonuc.toplam, 9)
        self.assertEqual(len(sonuc.kayitlar), 3)
        k = sonuc.kayitlar[0]
        self.assertTrue(k.acik_erisim)
        self.assertEqual(k.tur, "book")
        self.assertIn("9780306406157", k.dis_kimlikler["isbn"])
        self.assertEqual(k.dis_kimlikler["ia"], ["syntheticpublicdomainbook"])
        k2, k3 = sonuc.kayitlar[1], sonuc.kayitlar[2]
        self.assertEqual(k2.erisim_ipucu, "odunc")
        self.assertIn("9780306406157", k2.dis_kimlikler["isbn"])  # ISBN-10 → 13
        for x in sonuc.kayitlar:
            politika.siniflandir(x)
        self.assertEqual(k3.hukuki_durum, "bilinmiyor")
        self.assertEqual(k2.hukuki_durum, "odunc_kisitli")
        self.assertEqual(k2.kosul, "belirsiz")


class ArchiveTest(unittest.TestCase):
    def test_arama_ve_metadata(self):
        ist, _ = _istemci([
            ("archive.org/advancedsearch.php", _json_yanit("archive_search.json")),
            ("archive.org/metadata/synthetic.open.item", _json_yanit("archive_metadata.json")),
            ("archive.org/metadata/synthetic.borrow.item", _json_yanit("archive_metadata.json")),
        ])
        sonuc = ArchiveAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertEqual(sonuc.toplam, 14)
        self.assertEqual(len(sonuc.kayitlar), 2)
        k, k2 = sonuc.kayitlar
        self.assertEqual(k.lisans.get("spdx"), "CC-BY-4.0")
        self.assertEqual(k.dis_kimlikler["ia"], ["synthetic.open.item"])
        politika.siniflandir(k)
        politika.siniflandir(k2)
        self.assertEqual((k.kosul, k.hukuki_durum), ("acik", "acik_erisim"))
        self.assertEqual((k2.kosul, k2.hukuki_durum), ("belirsiz", "odunc_kisitli"))
        archive_mod.metadata_zenginlestir(k, ist)
        bicimler = sorted(f["bicim"] for f in k.dosyalar)
        self.assertEqual(bicimler, ["epub", "pdf", "txt"])
        self.assertTrue(all("private" not in f["url"] for f in k.dosyalar))
        once = len(k2.dosyalar)
        archive_mod.metadata_zenginlestir(k2, ist)
        self.assertEqual(len(k2.dosyalar), once)  # ödünç item'a dosya eklenmez


class ZenodoTest(unittest.TestCase):
    def test_esleme_ve_dosyalar(self):
        ist, _ = _istemci([("zenodo.org/api/records", _json_yanit("zenodo_records.json"))])
        sonuc = ZenodoAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertEqual(sonuc.toplam, 8)
        self.assertEqual(len(sonuc.kayitlar), 3)
        k = sonuc.kayitlar[0]
        self.assertEqual(k.yazarlar, ["Deniz Kaya"])
        self.assertEqual(k.tur, "dataset")
        self.assertEqual(sorted(f["bicim"] for f in k.dosyalar), ["pdf", "txt"])
        self.assertTrue(k.dosyalar[0]["url"].startswith("https://zenodo.org/api/records/5001/files/"))
        politika.siniflandir(k)
        self.assertEqual((k.kosul, k.hukuki_durum), ("acik", "acik_erisim"))
        k2, k3 = sonuc.kayitlar[1], sonuc.kayitlar[2]
        self.assertFalse(k2.acik_erisim)
        self.assertEqual(k2.dosyalar, [])
        self.assertEqual(k3.dosyalar[0]["url"], "https://zenodo.org/api/records/5003/files/report.pdf/content")
        politika.siniflandir(k3)
        self.assertEqual((k3.kosul, k3.hukuki_durum), ("kisisel", "acik_erisim_lisanssiz"))


class DataCiteTest(unittest.TestCase):
    def test_esleme(self):
        ist, _ = _istemci([("api.datacite.org/dois", _json_yanit("datacite_dois.json"))])
        sonuc = DataCiteAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertEqual(sonuc.toplam, 5)
        self.assertEqual(len(sonuc.kayitlar), 2)
        k = sonuc.kayitlar[0]
        self.assertEqual(k.lisans.get("spdx"), "CC0-1.0")
        self.assertEqual(k.tur, "dataset")
        self.assertEqual(k.dergi_yayinci, "Example Repository")
        self.assertEqual([f["bicim"] for f in k.dosyalar], ["pdf"])
        politika.siniflandir(k)
        self.assertEqual((k.kosul, k.hukuki_durum), ("acik", "kamu_mali"))
        k2 = sonuc.kayitlar[1]
        politika.siniflandir(k2)
        self.assertEqual((k2.kosul, k2.hukuki_durum), ("belirsiz", "bilinmiyor"))


class UnpaywallTest(unittest.TestCase):
    def _kayit(self):
        k = _k(baslik="Closed-access synthetic report", doi="10.1000/kovan.2024.003", acik_erisim=False,
               dergi_yayinci=None, kaynaklar=["crossref"])
        return k

    def test_zenginlestir_ve_idempotent(self):
        ist, tasima = _istemci([("api.unpaywall.org/v2/", _json_yanit("unpaywall_doi.json"))])
        k = self._kayit()
        r = upw_mod.zenginlestir(k, ist, ist.ayarlar)
        self.assertIs(r, k)
        self.assertTrue(k.acik_erisim)
        self.assertEqual(k.acik_erisim_durumu, "gold")
        self.assertEqual(k.dergi_yayinci, "Journal of Synthetic Examples")
        pdfs = [f["url"] for f in k.dosyalar if f["bicim"] == "pdf"]
        self.assertIn("https://example.org/pdf/1003-gold.pdf", pdfs)
        self.assertIn("https://repository.example.org/1003.pdf", pdfs)
        self.assertEqual(k.lisans.get("ifade"), "cc-by")
        politika.siniflandir(k)
        self.assertEqual((k.kosul, k.hukuki_durum), ("acik", "acik_erisim"))
        cagri = len(tasima.cagrilar)
        upw_mod.zenginlestir(k, ist, ist.ayarlar)
        self.assertEqual(len(tasima.cagrilar), cagri)  # ikinci kez istek yok

    def test_eposta_yoksa_istek_yok(self):
        ist, tasima = _istemci([("api.unpaywall.org/v2/", _json_yanit("unpaywall_doi.json"))],
                               eposta="")
        ist.ayarlar.eposta = ""
        k = self._kayit()
        upw_mod.zenginlestir(k, ist, ist.ayarlar)
        self.assertEqual(tasima.cagrilar, [])
        self.assertFalse(k.acik_erisim)


class P1AdaptorTest(unittest.TestCase):
    def test_pubmed(self):
        ist, tasima = _istemci([
            ("esearch.fcgi", _json_yanit("pubmed_esearch.json")),
            ("esummary.fcgi", _json_yanit("pubmed_esummary.json")),
        ])
        sonuc = PubMedAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertEqual(sonuc.toplam, 3)
        self.assertEqual(len(sonuc.kayitlar), 2)
        k = sonuc.kayitlar[0]
        self.assertEqual(k.dis_kimlikler.get("pmcid"), "PMC9000001")
        self.assertEqual(k.dis_kimlikler.get("pmid"), "35123456")
        self.assertEqual(k.doi, "10.1000/kovan.2022.001")
        self.assertEqual(k.yazarlar, ["Yılmaz A", "Smith J"])
        self.assertIn("tool=kovan", tasima.cagrilar[0]["url"])
        # PMC XML adayı yalnız lisans tanındığında eklenir
        self.assertFalse(epmc_mod.xml_adayi_ekle(k))
        k.lisans = {"ifade": "cc by"}
        self.assertTrue(epmc_mod.xml_adayi_ekle(k))
        self.assertTrue(any(f["bicim"] == "xml-jats" for f in k.dosyalar))

    def test_core_anahtarsiz_ve_anahtarli(self):
        ist, tasima = _istemci([("api.core.ac.uk/v3/search/works", _json_yanit("core_search.json"))])
        s = CoreAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertEqual(s.kayitlar, [])
        self.assertIn("CORE_API_KEY", s.hata)
        self.assertEqual(tasima.cagrilar, [])
        ist2, tasima2 = _istemci([("api.core.ac.uk/v3/search/works", _json_yanit("core_search.json"))], core_key="COREKEY")
        s2 = CoreAdaptor().arama(Sorgu(q="microplastics", limit=10), ist2)
        self.assertEqual(len(s2.kayitlar), 2)
        self.assertEqual(tasima2.cagrilar[0]["headers"].get("Authorization"), "Bearer COREKEY")
        self.assertEqual(s2.kayitlar[0].dosyalar[0]["bicim"], "pdf")
        self.assertEqual(s2.kayitlar[1].dosyalar, [])

    def test_semanticscholar(self):
        ist, tasima = _istemci([("api.semanticscholar.org/graph/v1/paper/search", _json_yanit("s2_search.json"))],
                               s2_key="S2KEY")
        sonuc = SemanticScholarAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertEqual(sonuc.toplam, 6)
        self.assertEqual(len(sonuc.kayitlar), 2)
        k = sonuc.kayitlar[0]
        self.assertEqual(k.doi, "10.1000/kovan.2022.001")
        self.assertEqual(tasima.cagrilar[0]["headers"].get("x-api-key"), "S2KEY")
        self.assertEqual(len(k.dosyalar), 1)
        self.assertEqual(sonuc.kayitlar[1].dis_kimlikler.get("arxiv"), "2401.00001v2")

    def test_biorxiv_tarih_ve_konu_suzgeci(self):
        ist, tasima = _istemci([("api.biorxiv.org/details/biorxiv/", _json_yanit("biorxiv_details.json"))])
        s0 = BiorxivAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertIn("tarih aralığı", s0.hata or "")
        self.assertEqual(tasima.cagrilar, [])
        ek = {"biorxiv_baslangic": "2024-01-01", "biorxiv_bitis": "2024-01-31", "biorxiv_sunucu": "biorxiv"}
        s1 = BiorxivAdaptor().arama(Sorgu(q="microplastics", limit=10, ek=ek), ist)
        self.assertEqual(len(s1.kayitlar), 1)
        k = s1.kayitlar[0]
        self.assertEqual(k.doi, "10.1101/2024.01.01.000001")
        self.assertTrue(any(f["bicim"] == "xml-jats" for f in k.dosyalar))
        politika.siniflandir(k)
        self.assertEqual((k.kosul, k.hukuki_durum), ("acik", "acik_erisim"))
        s2 = BiorxivAdaptor().arama(Sorgu(q="protein folding", limit=10, ek=ek), ist)
        self.assertEqual(len(s2.kayitlar), 1)
        k2 = s2.kayitlar[0]
        politika.siniflandir(k2)
        self.assertEqual((k2.kosul, k2.hukuki_durum), ("belirsiz", "lisans_kisitli"))  # cc by nc nd → ND

    def test_googlebooks(self):
        ist, _ = _istemci([("googleapis.com/books/v1/volumes", _json_yanit("googlebooks_volumes.json"))])
        sonuc = GoogleBooksAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertEqual(sonuc.toplam, 4)
        k, k2 = sonuc.kayitlar
        self.assertEqual([f["bicim"] for f in k.dosyalar], ["pdf"])
        self.assertTrue(k.acik_erisim)
        self.assertIn("9780306406157", k.dis_kimlikler["isbn"])
        self.assertEqual(k2.erisim_ipucu, "onizleme")
        self.assertEqual(k2.dosyalar, [])
        politika.siniflandir(k2)
        self.assertEqual((k2.kosul, k2.hukuki_durum), ("belirsiz", "onizleme"))

    def test_gutendex(self):
        ist, _ = _istemci([("gutendex.com/books/", _json_yanit("gutendex_books.json"))])
        sonuc = GutendexAdaptor().arama(Sorgu(q="classic", limit=10), ist)
        self.assertEqual(sonuc.toplam, 3)
        k, k2 = sonuc.kayitlar
        self.assertEqual(sorted(f["bicim"] for f in k.dosyalar), ["epub", "txt"])
        self.assertTrue(k2.dosyalar[0]["url"].endswith("12.txt"))
        self.assertEqual(k.yazarlar, ["Example Verne"])
        politika.siniflandir(k)
        self.assertEqual((k.kosul, k.hukuki_durum), ("acik", "kamu_mali"))
        politika.siniflandir(k2)
        self.assertEqual(k2.kosul, "acik")

    def test_hathitrust(self):
        ist, tasima = _istemci([("catalog.hathitrust.org/api/volumes/brief/json/", _json_yanit("hathitrust_brief.json"))])
        s0 = HathiTrustAdaptor().arama(Sorgu(q="x", limit=5), ist)
        self.assertIn("kimlik", (s0.hata or "") + (s0.ipucu or ""))
        self.assertEqual(tasima.cagrilar, [])
        s1 = HathiTrustAdaptor().arama(Sorgu(q="x", limit=5, ek={"hathi_identifier": "oclc:424023"}), ist)
        self.assertEqual(len(s1.kayitlar), 2)
        k = s1.kayitlar[0]
        self.assertEqual(k.baslik, "Synthetic HathiTrust Volume")
        self.assertEqual(k.yil, 1920)
        self.assertEqual(k.dis_kimlikler.get("hathitrust"), ["000578050"])
        self.assertIn("424023", k.dis_kimlikler.get("oclc") or [])
        self.assertEqual(k.dis_kimlikler.get("htid"), ["mdp.39015000000001"])
        self.assertEqual(k.dosyalar, [])
        self.assertIn("oclc:424023", tasima.cagrilar[0]["url"])
        politika.siniflandir(k)
        politika.siniflandir(s1.kayitlar[1])
        self.assertEqual(k.kosul, "acik")
        self.assertEqual(k.hukuki_durum, "kamu_mali")
        self.assertEqual((s1.kayitlar[1].kosul, s1.kayitlar[1].hukuki_durum), ("belirsiz", "onizleme"))

    def test_hathitrust_onek_tahmini_ve_hata(self):
        from kaynak_toplama.adaptorler.hathitrust import kimlik_onekle
        self.assertEqual(kimlik_onekle("oclc:424023"), "oclc:424023")
        self.assertEqual(kimlik_onekle("OCLC: 424023"), "oclc:424023")
        self.assertEqual(kimlik_onekle("9780306406157"), "isbn:9780306406157")
        self.assertEqual(kimlik_onekle("0-306-40615-2"), "isbn:0306406152")
        self.assertEqual(kimlik_onekle("mdp.39015025315527"), "htid:mdp.39015025315527")
        self.assertEqual(kimlik_onekle("424023"), "oclc:424023")
        self.assertEqual(kimlik_onekle("62009520"), "oclc:62009520")
        self.assertEqual(kimlik_onekle("lccn:62009520"), "lccn:62009520")
        self.assertEqual(kimlik_onekle("sn99012345"), "lccn:sn99012345")
        # öneksiz kısa sayı oclc: olarak gider; LCCN için 'lccn:' öneki gerekir
        ist, tasima = _istemci([("catalog.hathitrust.org/api/volumes/brief/json/", _json_yanit("hathitrust_brief.json"))])
        s = HathiTrustAdaptor().arama(Sorgu(q="x", limit=5, ek={"hathi_identifier": "9780306406157"}), ist)
        self.assertEqual(len(s.kayitlar), 2)
        self.assertIn("isbn:9780306406157", tasima.cagrilar[0]["url"])
        # API hata zarfı (400 gövdesi) → kayıt yok, hata + önek ipucu
        ist2, _ = _istemci([("catalog.hathitrust.org/api/volumes/brief/json/", (200, {}, b'{"message":"query \'424023\' is invalid"}'))])
        s2 = HathiTrustAdaptor().arama(Sorgu(q="x", limit=5, ek={"hathi_identifier": "lccn:424023"}), ist2)
        self.assertEqual(s2.kayitlar, [])
        self.assertIn("invalid", s2.hata or "")
        self.assertIn("oclc:", s2.ipucu or "")

    def test_hathitrust_oneksiz_lccn_geri_donus(self):
        # 8-10 haneli öneksiz sayı: önce oclc: denenir (0 kayıt), sonra lccn: ile bulunur
        from kaynak_toplama.adaptorler.hathitrust import aday_onekler
        self.assertEqual(aday_onekler("62009520"), ["oclc:62009520", "lccn:62009520"])
        self.assertEqual(aday_onekler("lccn:62009520"), ["lccn:62009520"])
        self.assertEqual(aday_onekler("424023"), ["oclc:424023"])
        bos = b'{"oclc:62009520": {"records": {}, "items": []}}'
        dolu = _icerik("hathitrust_brief.json")
        sirali = [("json/oclc:62009520", (200, {"content-type": "application/json"}, bos)),
                  ("json/lccn:62009520", (200, {"content-type": "application/json"}, dolu))]
        ist, tasima = _istemci(sirali)
        s = HathiTrustAdaptor().arama(Sorgu(q="x", limit=5, ek={"hathi_identifier": "62009520"}), ist)
        self.assertEqual(len(s.kayitlar), 2)
        self.assertEqual(len(tasima.cagrilar), 2)
        self.assertIn("json/lccn:62009520", tasima.cagrilar[1]["url"])

    def test_hathitrust_http400_onek_ipucu(self):
        ist, _ = _istemci([("catalog.hathitrust.org/api/volumes/brief/json/",
                            (400, {"content-type": "application/json"}, b'{"message":"query \'abc\' is invalid"}'))])
        sonuc = adp.hepsini_ara(Sorgu(q="x", limit=5, ek={"hathi_identifier": "lccn:abc"}), [HathiTrustAdaptor()], ist, isci=1)
        self.assertFalse(sonuc[0]["tamam"])
        self.assertIn("400", sonuc[0]["hata"])
        self.assertIn("oclc:", sonuc[0]["ipucu"] or "")

    def test_biorxiv_maks_sayfa_ipucu(self):
        def _sayfa(no):
            return (200, {"content-type": "application/json"}, json.dumps({
                "messages": [{"status": "ok", "total": "6415", "cursor": str(no * 100)}],
                "collection": [{"doi": f"10.1101/2026.12.{no:02d}.{i:04d}", "title": f"Study {no}-{i}",
                                "abstract": "plant biology", "authors": "A, B", "date": "2026-12-01",
                                "version": "1"} for i in range(5)]}).encode())
        sirali = [(f"/details/biorxiv/2026-12-01/2026-12-28/{i * 5}", _sayfa(i)) for i in range(5)]
        ist, tasima = _istemci(sirali)
        s = BiorxivAdaptor().arama(Sorgu(q="microplastics", limit=5, ek={"biorxiv_baslangic": "2026-12-01",
                                                                    "biorxiv_bitis": "2026-12-28"}), ist)
        self.assertEqual(s.kayitlar, [])
        self.assertEqual(len(tasima.cagrilar), 5)
        self.assertIn("500 / 6415", s.ipucu or "")
        self.assertIn("KOVAN_BIORXIV_MAKS_SAYFA", s.ipucu or "")
        ist2, tasima2 = _istemci([("/details/biorxiv/2026-12-01/2026-12-28/0", _sayfa(0))])
        s2 = BiorxivAdaptor().arama(Sorgu(q="plant biology", limit=5, ek={"biorxiv_baslangic": "2026-12-01",
                                                                      "biorxiv_bitis": "2026-12-28",
                                                                      "biorxiv_maks_sayfa": 1}), ist2)
        self.assertEqual(len(tasima2.cagrilar), 1)
        self.assertEqual(len(s2.kayitlar), 5)  # limit doldu → ipucu yok
        self.assertIsNone(s2.ipucu)


class RegistryTest(unittest.TestCase):
    def test_varsayilan_ve_hepsi(self):
        # D29: varsayılan = TÜM adaptörler (21); "hepsi" de tümü (özel adaptörler dahil)
        tumu = list(adp.ADAPTORLER)
        self.assertEqual(len(tumu), 21)
        self.assertEqual(adp.VARSAYILAN_KAYNAKLAR, tumu)
        varsayilan = [a.ad for a in adp.adaptor_sec(None)]
        self.assertEqual(varsayilan, tumu)
        self.assertEqual(len(varsayilan), 21)
        self.assertTrue(set(adp.P0_KAYNAKLAR) <= set(tumu))
        self.assertTrue(set(adp.P1_KAYNAKLAR) <= set(tumu))
        self.assertTrue(set(adp.P2_KAYNAKLAR) <= set(tumu))
        hepsi = [a.ad for a in adp.adaptor_sec(["hepsi"])]
        self.assertEqual(hepsi, tumu)
        self.assertIn("openalex", hepsi)
        self.assertIn("pubmed", hepsi)
        self.assertIn("biorxiv", hepsi)      # özel adaptörler de "hepsi"de
        self.assertIn("hathitrust", hepsi)
        self.assertIn("oapen_doab", hepsi)
        for yeni in ("oapen_doab", "wikisource", "figshare", "dryad", "osf"):
            self.assertIn(yeni, hepsi)
        self.assertEqual(adp.adaptor_sec(["all"]), adp.adaptor_sec(None))
        self.assertIn("biorxiv", [a.ad for a in adp.adaptor_sec(["biorxiv"])])
        self.assertEqual([a.ad for a in adp.adaptor_sec(["s2", "epmc", "ia", "gb"])],
                         ["semanticscholar", "europepmc", "archive", "googlebooks"])
        # yeni takma adlar
        self.assertEqual([a.ad for a in adp.adaptor_sec(["ws", "wikisource", "oapen", "doab"])],
                         ["wikisource", "oapen_doab"])
        self.assertEqual([a.ad for a in adp.adaptor_sec(["figshare", "dryad", "osf", "oapen_doab"])],
                         ["figshare", "dryad", "osf", "oapen_doab"])
        with self.assertRaises(ValueError):
            adp.adaptor_sec(["olmayan-kaynak"])
        # adaptor_listesi: varsayilan=True tümü (21)
        liste = adp.adaptor_listesi()
        self.assertEqual(len(liste), 21)
        self.assertTrue(all(x["varsayilan"] for x in liste))

    def test_ozel_adaptorler_parametresiz_aga_cikmaz(self):
        ist, tasima = _istemci([])
        ozel = [adp.ADAPTORLER["biorxiv"], adp.ADAPTORLER["hathitrust"]]
        sonuc = adp.hepsini_ara(Sorgu(q="x", limit=5), ozel, ist, isci=1)
        for r in sonuc:
            self.assertFalse(r["tamam"], r["anahtar"])
            self.assertTrue(r["hata"])
            self.assertTrue(r["ipucu"], r["anahtar"])
            self.assertEqual(r["kayitlar"], [])
        self.assertEqual(tasima.cagrilar, [])

    def test_hata_izolasyonu(self):
        class Patlayan(adp.Adaptor):
            ad = "patlayan"; ad_tr = "Patlayan"

            def arama(self, sorgu, istemci):
                raise HttpHatasi("HTTP 429: kotas doldu", 429, "https://x/1")

        class Calisan(adp.Adaptor):
            ad = "calisan"; ad_tr = "Çalışan"

            def arama(self, sorgu, istemci):
                return adp.AdaptorSonucu(kayitlar=[_k(baslik="Calisan kayit", url="https://example.org/1")], toplam=7)

        sonuc = adp.hepsini_ara(Sorgu(q="x", limit=5), [Patlayan(), Calisan()], istemci=type("I", (), {"ayarlar": Ayarlar(isci=2)})())
        self.assertEqual(len(sonuc), 2)
        self.assertFalse(sonuc[0]["tamam"])
        self.assertIn("429", sonuc[0]["hata"])
        self.assertIn("ipucu", sonuc[0])
        self.assertTrue(sonuc[1]["tamam"])
        self.assertEqual(len(sonuc[1]["kayitlar"]), 1)
        self.assertEqual(sonuc[1]["toplam"], 7)

    def test_hepsi_yasal_kaynak(self):
        # kayıt defterinde kara listedeki alan adına sahip adaptör yok
        from kaynak_toplama import kara_liste as kl
        for a in adp.ADAPTORLER.values():
            yasak, _ = kl.url_yasakli_mi(a.kaynak_url)
            self.assertFalse(yasak, f"{a.ad}: {a.kaynak_url}")

    def test_katalog_planli_kaynaklar_tutarli(self):
        # Katalogdaki her adaptör ADAPTORLER'de olmalı; 5 yeni adaptör de kodda ve katalogda 'planned' değil.
        kok = Path(__file__).resolve().parents[1]
        d = json.loads((kok / "kaynak_katalog.json").read_text(encoding="utf-8"))
        idler = {k["id"]: k for k in d["kaynaklar"]}
        for ad in adp.ADAPTORLER:
            self.assertIn(ad, idler)
            self.assertNotEqual(idler[ad].get("durum"), "planned", ad)
        for yeni in ("oapen_doab", "wikisource", "figshare", "dryad", "osf"):
            self.assertIn(yeni, adp.ADAPTORLER)
            self.assertIn(yeni, idler)
            self.assertNotEqual(idler[yeni].get("durum"), "planned", yeni)
            self.assertTrue(idler[yeni].get("son_dogrulama"), yeni)
        planli = {k for k, v in idler.items() if v.get("durum") == "planned"}
        self.assertEqual(planli, set())
        self.assertEqual(set(adp.ADAPTORLER), set(idler))


if __name__ == "__main__":
    unittest.main()

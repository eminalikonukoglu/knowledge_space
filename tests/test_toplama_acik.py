# -*- coding: utf-8 -*-
"""Dosya adresi ayrı servisten bulunan kaynaklar: PubMed, OSF, Figshare, DataCite, Open Library (ağsız)."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import toplama as tp  # noqa: E402
import toplama_acik as ac  # noqa: E402
import toplama_kopru as kopru  # noqa: E402


class AcikKaynakTestleri(unittest.TestCase):
    def _getir(self, cevaplar):
        self.istek = []

        def getir(url, sn=15.0, veri=None):
            self.istek.append((url, veri))
            c = next(v for k, v in cevaplar if k in url)
            return c if isinstance(c, str) else json.dumps(c)
        return getir

    def _izinli(self, l):
        with mock.patch.object(kopru, "host_guvenli_mi", lambda h: True):
            return [tp.adres_izinli(c["site"], c["url"], c["izinli_hostlar"]) for c in l]

    def test_pubmed_dosyayi_pmc_acik_deposundan_bulur(self):
        r = {"title": "KD", "pmid": "7", "pmcid": "PMC12", "isOpenAccess": "Y", "license": "cc by", "pubYear": "2024",
             "authorList": {"author": [{"fullName": "Ann S"}]}, "doi": "10.1/x"}
        g = self._getir([("esearch", {"esearchresult": {"idlist": ["7", "8"]}}),
                         ("europepmc/webservices", {"resultList": {"result": [r, {**r, "pmcid": None}, {**r, "isOpenAccess": "N"}]}}),
                         ("amazonaws", "".join(f"<Key>{k}</Key>" for k in ("PMC12.1/PMC12.1.pdf", "PMC12.10/PMC12.10.pdf",
                                                                             "PMC12.11/PMC12.11.xml", "PMC12.2/PMC12.2.pdf")))])
        l = list(ac.ara_pubmed("knowledge-distillation (KD)", g))
        self.assertEqual([(c["eser"], c["yil"], c["kullanim"]) for c in l], [("KD", 2024, "acik")])
        self.assertIn("knowledge+distillation+KD", self.istek[0][0])
        self.assertEqual(self._izinli(l), [True])
        self.assertEqual(ac.dosya_adresi(l[0]["url"], g), f"https://{ac.PMC_ACIK}/PMC12.10/PMC12.10.pdf")
        self.assertEqual(ac.dosya_adresi(l[0]["url"], lambda *a: "<x/>"), l[0]["url"])          # depoda yoksa eski adres
        self.assertEqual(list(ac.ara_pubmed("x", self._getir([("esearch", {"esearchresult": {}})]))), [])

    def test_osf_on_baskilari(self):
        def kayit(no, **a):
            return {"id": no, "attributes": {"title": "T " + no, "date_published": "2025-01-02", "public": True, **a},
                    "relationships": {"license": {"data": {"id": "L"}},
                                      "primary_file": {"links": {"related": {"href": f"https://api.osf.io/v2/files/{no}/"}}}}}
        g = self._getir([("licenses", {"data": [{"id": "L", "attributes": {"name": "CC-By Attribution 4.0 International"}}]}),
                         ("preprints", {"data": [kayit("a"), kayit("b", date_withdrawn="2025"), {"id": "c", "attributes": {"title": "x"}}]}),
                         ("files/a", {"data": {"links": {"download": "https://osf.io/download/z/"}}})])
        with mock.patch.dict(ac._osf_lisans, clear=True):
            l = list(ac.ara_osf("neural network", g))
        self.assertEqual([(c["eser"], c["yil"], c["kullanim"]) for c in l], [("T a", 2025, "acik")])
        self.assertEqual(self._izinli(l), [True])
        self.assertEqual(ac.dosya_adresi(l[0]["url"], g), "https://osf.io/download/z/")
        kotu = self._getir([("files/a", {"data": {"links": {"download": "https://baska.test/z"}}})])
        self.assertEqual(ac.dosya_adresi(l[0]["url"], kotu), l[0]["url"])

    def test_figshare_post_ile_arar_yalniz_belge_alir(self):
        def oge(no, ad, tur="thesis"):
            return {"id": no, "title": ad, "defined_type_name": tur, "published_date": "2020-05-01", "doi": f"10.6084/{no}"}
        g = self._getir([("search", [oge(1, "Knowledge Distillation"), oge(2, "Distillation set", "dataset"), oge(3, "Medieval cooking")]),
                         ("articles/1", {"files": [{"name": "a.csv", "download_url": "https://ndownloader.figshare.com/files/8"},
                                                   {"name": "a.PDF", "download_url": "https://ndownloader.figshare.com/files/9"}],
                                         "authors": [{"full_name": "Ann S"}], "license": {"name": "CC BY 4.0"}, "description": "<p>oz</p>"})])
        with mock.patch.dict(ac._figshare_kayit, clear=True):
            l = list(ac.ara_figshare("knowledge distillation", g))
            list(ac.ara_figshare("knowledge distillation", g))                                # ayrıntı ikinci kez sorulmaz
        self.assertEqual([(c["url"], c["yazar"], c["kullanim"]) for c in l], [("https://ndownloader.figshare.com/files/9", "Ann S", "acik")])
        self.assertEqual(self.istek[0][1], {"search_for": "knowledge distillation", "page_size": 100})
        self.assertEqual((len(self.istek), self._izinli(l)), (3, [True]))

    def test_datacite_arxiv_numarasindan_dosya(self):
        def oge(no, hak):
            return {"id": no, "attributes": {"titles": [{"title": "T"}], "creators": [{"name": "S, A"}], "publicationYear": 2024,
                                             "rightsList": [{"rights": hak, "rightsUri": ""}]}}
        g = self._getir([("datacite", {"data": [oge("10.48550/arxiv.2401.00001", "Creative Commons Attribution 4.0, cc-by-4.0"),
                                                oge("10.48550/arxiv.2401.00002", ""), oge("10.5281/zenodo.1", "cc-by-4.0")]})])
        l = list(ac.ara_datacite("a:b", g))
        self.assertEqual([(c["site"], c["url"], c["kullanim"], c.get("lisans_bakildi")) for c in l],
                         [("arXiv", "https://arxiv.org/pdf/2401.00001", "acik", True), ("arXiv", "https://arxiv.org/pdf/2401.00002", "belirsiz", None)])
        self.assertEqual(self._izinli(l), [True, True])

    def test_open_library_yalniz_herkese_acik(self):
        g = self._getir([("openlibrary", {"docs": [{"key": "/works/1", "title": "K", "ebook_access": "public", "ia": ["../x", "kitap1"]},
                                                   {"key": "/works/2", "title": "L", "ebook_access": "borrowable", "ia": ["k2"]}]})])
        l = list(ac.ara_openlibrary("x", g))
        self.assertEqual([(c["url"], c["kullanim"]) for c in l], [("https://archive.org/download/kitap1", "belirsiz")])
        self.assertEqual(self._izinli(l), [True])


if __name__ == "__main__":
    unittest.main()

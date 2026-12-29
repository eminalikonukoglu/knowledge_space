# -*- coding: utf-8 -*-
"""Toplu ithalat testleri (D32 / S-5) — çevrimdışı: sahte HTTP istemcisi/transport, sahte indirici, yerel sunucu."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "scripts"))

from kaynak_toplama import kara_liste, politika, toplu  # noqa: E402
from kaynak_toplama import indir as indir_mod  # noqa: E402
from kaynak_toplama.ayarlar import Ayarlar  # noqa: E402
from kaynak_toplama.http import HttpIstemci  # noqa: E402
from kaynak_toplama.indir import url_guvenli  # noqa: E402
from kaynak_toplama.kayit import normalize_doi, yil_bul  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "kaynak_toplama"


class SahteTasima:
    def __init__(self, rotalar=None):
        self.rotalar = list(rotalar or [])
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


def _json(veri, durum=200):
    return (durum, {"content-type": "application/json"}, json.dumps(veri).encode("utf-8"))


CROSSREF_MSG = {
    "status": "ok",
    "message": {
        "DOI": "10.1000/kovan.2024.003", "title": ["Gold open access article"],
        "author": [{"given": "Ayşe", "family": "Yılmaz"}, {"given": "John", "family": "Smith"}],
        "issued": {"date-parts": [[2024, 1, 1]]}, "type": "journal-article",
        "URL": "https://doi.org/10.1000/kovan.2024.003", "container-title": ["Journal of Synthetic Examples"],
        "publisher": "Example Press", "license": [{"URL": "https://creativecommons.org/licenses/by/4.0/"}],
        "is-referenced-by-count": 3,
    },
}
DATACITE_REC = {
    "data": {
        "id": "10.5061/dryad.abc123",
        "attributes": {
            "doi": "10.5061/dryad.abc123", "titles": [{"title": "Dryad synthetic dataset"}],
            "creators": [{"name": "Yılmaz, Ayşe"}], "publicationYear": 2022,
            "types": {"resourceTypeGeneral": "Dataset"}, "publisher": "Dryad",
            "url": "https://doi.org/10.5061/dryad.abc123", "rightsList": [{"rights": "CC0 1.0"}],
        },
    }
}
UW_MIN = {
    "doi": "10.1000/onlyupw", "title": "Only Unpaywall knows this title", "is_oa": True, "oa_status": "green",
    "year": 2021, "journal_name": "Unpaywall Journal", "doi_url": "https://doi.org/10.1000/onlyupw",
    "best_oa_location": {"url_for_pdf": "https://example.org/pdf/onlyupw.pdf", "license": "cc-by"},
    "oa_locations": [],
}
ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <opensearch:totalResults xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">2</opensearch:totalResults>
  <entry>
    <id>http://arxiv.org/abs/2401.00001v1</id>
    <published>2024-01-01T00:00:00Z</published>
    <title>Synthetic microplastics preprint</title>
    <summary>An abstract about microplastics in rivers.</summary>
    <author><name>Ayşe Yılmaz</name></author>
    <link href="https://arxiv.org/abs/2401.00001v1" rel="alternate" type="text/html"/>
    <link title="pdf" href="https://arxiv.org/pdf/2401.00001v1" rel="related" type="application/pdf"/>
    <arxiv:doi>10.1000/preprint.1</arxiv:doi>
    <arxiv:license>http://arxiv.org/licenses/nonexclusive-distrib/1.0/</arxiv:license>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/2305.12345v2</id>
    <published>2023-05-20T00:00:00Z</published>
    <title>Second synthetic preprint</title>
    <summary>Another abstract.</summary>
    <author><name>Leyla Demir</name></author>
    <link title="pdf" href="https://arxiv.org/pdf/2305.12345v2" rel="related" type="application/pdf"/>
  </entry>
</feed>""".encode("utf-8")


class GirdiAyristirmaTest(unittest.TestCase):
    def test_doi_listesi(self):
        metin = "\n".join([
            "# yorum satırı",
            "",
            "10.1000/kovan.2024.003",
            "https://doi.org/10.1000/ABC(1)",
            "doi:10.5061/dryad.xyz",
            "bu bir doi değil",
        ])
        girdiler, hatalar = toplu.girdi_ayristir(metin, "doi")
        self.assertEqual([g["deger"] for g in girdiler],
                         ["10.1000/kovan.2024.003", "10.1000/abc(1)", "10.5061/dryad.xyz"])
        self.assertTrue(all(g["tur"] == "doi" for g in girdiler))
        self.assertEqual(len(hatalar), 1)
        self.assertIn("bu bir doi değil", hatalar[0]["ham"])
        # tür verilmeden otomatik algılama
        g2, h2 = toplu.girdi_ayristir(metin)
        self.assertEqual([g["deger"] for g in g2], [g["deger"] for g in girdiler])
        self.assertEqual(len(h2), 1)

    def test_arxiv_listesi(self):
        metin = "\n".join([
            "2401.00001",
            "arXiv:2305.12345v2",
            "https://arxiv.org/abs/2101.00002",
            "https://arxiv.org/pdf/2101.00003v1.pdf",
            "hep-th/9901001",
            "https://example.org/abs/2401.99999",
            "xyz",
        ])
        girdiler, hatalar = toplu.girdi_ayristir(metin, "arxiv")
        self.assertEqual([g["deger"] for g in girdiler],
                         ["2401.00001", "2305.12345v2", "2101.00002", "2101.00003v1", "hep-th/9901001"])
        self.assertTrue(all(g["tur"] == "arxiv" for g in girdiler))
        self.assertEqual(len(hatalar), 2)  # example.org arXiv sayfası + xyz

    def test_url_listesi(self):
        metin = "\n".join([
            "https://example.org/files/a.pdf",
            "http://example.org/files/b.epub",
            "ftp://example.org/c.pdf",
            "10.1000/kovan.2024.003",
        ])
        girdiler, hatalar = toplu.girdi_ayristir(metin, "url")
        self.assertEqual([g["deger"] for g in girdiler],
                         ["https://example.org/files/a.pdf", "http://example.org/files/b.epub"])
        self.assertEqual(len(hatalar), 2)
        # tür yok: DOI + URL karışık liste
        g2, h2 = toplu.girdi_ayristir("\n".join(["10.1000/x", "https://example.org/a.pdf", "2401.00001"]))
        self.assertEqual([g["tur"] for g in g2], ["doi", "url", "arxiv"])
        self.assertEqual(h2, [])

    def test_bibtex(self):
        metin = r"""
@article{yilmaz2024,
  title = {Microplastics in {Coastal} Sediments: A Review},
  author = {Yılmaz, Ayşe and Smith, John},
  year = {2024},
  journal = {Marine Pollution Bulletin},
  doi = {10.1000/kovan.2024.003},
}
@misc{rapor2020,
  title = "Open data report",
  author = "Demir, Leyla",
  year = 2020,
  url = {https://example.org/files/report.pdf}
}
@book{bos2021,
  title = {Kaynaksız kitap},
  author = {Kaya, Mehmet},
  year = {2021}
}
"""
        girdiler, hatalar = toplu.girdi_ayristir(metin, "bibtex")
        self.assertEqual(len(girdiler), 2)
        self.assertEqual(len(hatalar), 1)
        self.assertIn("bos2021", hatalar[0]["ham"])
        self.assertEqual(hatalar[0]["neden"], "bibtex: doi/eprint/url alanı yok")
        g0 = girdiler[0]
        self.assertEqual(g0["tur"], "doi")
        self.assertEqual(g0["deger"], "10.1000/kovan.2024.003")
        self.assertEqual(g0["baslik"], "Microplastics in {Coastal} Sediments: A Review")
        self.assertEqual(g0["yazarlar"], ["Ayşe Yılmaz", "John Smith"])
        self.assertEqual(g0["yil"], 2024)
        self.assertEqual(g0["dergi_yayinci"], "Marine Pollution Bulletin")
        g1 = girdiler[1]
        self.assertEqual(g1["tur"], "url")
        self.assertEqual(g1["deger"], "https://example.org/files/report.pdf")
        self.assertEqual(g1["baslik"], "Open data report")
        self.assertEqual(g1["yazarlar"], ["Leyla Demir"])
        self.assertEqual(g1["yil"], 2020)
        # otomatik algılama
        g2, h2 = toplu.girdi_ayristir(metin)
        self.assertEqual(len(g2), 2)
        self.assertEqual(len(h2), 1)

    def test_ris(self):
        metin = "\n".join([
            "TY  - JOUR",
            "TI  - Microplastics in rivers",
            "AU  - Yılmaz, Ayşe",
            "AU  - Smith, John",
            "PY  - 2023",
            "JO  - Water Research",
            "DO  - 10.1000/kovan.2023.001",
            "ER  - ",
            "TY  - ELEC",
            "TI  - Open dataset landing",
            "UR  - https://example.org/files/data.pdf",
            "Y1  - 2019",
            "ER  - ",
            "TY  - GEN",
            "TI  - Kimliksiz kayıt",
            "ER  - ",
        ])
        girdiler, hatalar = toplu.girdi_ayristir(metin, "ris")
        self.assertEqual(len(girdiler), 2)
        self.assertEqual(len(hatalar), 1)
        g0, g1 = girdiler
        self.assertEqual((g0["tur"], g0["deger"]), ("doi", "10.1000/kovan.2023.001"))
        self.assertEqual(g0["baslik"], "Microplastics in rivers")
        self.assertEqual(g0["yazarlar"], ["Ayşe Yılmaz", "John Smith"])
        self.assertEqual(g0["yil"], 2023)
        self.assertEqual(g0["dergi_yayinci"], "Water Research")
        self.assertEqual((g1["tur"], g1["deger"]), ("url", "https://example.org/files/data.pdf"))
        self.assertEqual(g1["yil"], 2019)
        g2, h2 = toplu.girdi_ayristir(metin)
        self.assertEqual(len(g2), 2)
        self.assertEqual(len(h2), 1)

    def test_csv_baslikli_noktali_virgul_ve_basliksiz(self):
        metin = "doi;title;year;author\n10.1000/kovan.2024.003;Gold article;2024;Ayşe Yılmaz\n;;;\ngecersiz;X;2020;\n"
        girdiler, hatalar = toplu.girdi_ayristir(metin, "csv")
        self.assertEqual(len(girdiler), 1)
        self.assertEqual(len(hatalar), 1)  # boş satır atlanır; 'gecersiz' satırı raporlanır
        self.assertTrue(hatalar[0]["ham"].startswith("gecersiz"))
        g = girdiler[0]
        self.assertEqual((g["tur"], g["deger"], g["baslik"], g["yil"], g["yazarlar"]),
                         ("doi", "10.1000/kovan.2024.003", "Gold article", 2024, ["Ayşe Yılmaz"]))
        # arXiv + URL sütunları
        metin2 = "arxiv_id,url\n2401.00001,\n,https://example.org/a.pdf\n"
        g2, h2 = toplu.girdi_ayristir(metin2, "csv")
        self.assertEqual([(x["tur"], x["deger"]) for x in g2],
                         [("arxiv", "2401.00001"), ("url", "https://example.org/a.pdf")])
        self.assertEqual(h2, [])
        # başlıksız tek sütunlu liste
        g3, h3 = toplu.girdi_ayristir("10.1000/a\n2401.00001\nhttps://example.org/b.pdf\nbozuk\n", "csv")
        self.assertEqual([x["tur"] for x in g3], ["doi", "arxiv", "url"])
        self.assertEqual(len(h3), 1)
        # tür yok: CSV başlığı otomatik algılanır
        g4, h4 = toplu.girdi_ayristir("doi,title\n10.1000/kovan.2024.003,Gold article\n")
        self.assertEqual([(x["tur"], x["deger"], x["baslik"]) for x in g4],
                         [("doi", "10.1000/kovan.2024.003", "Gold article")])

    def test_bilinmeyen_tur_ve_bos(self):
        with self.assertRaises(ValueError):
            toplu.girdi_ayristir("x", "json")
        g, h = toplu.girdi_ayristir("   \n# sadece yorum\n")
        self.assertEqual((g, h), ([], []))


class CozumlemeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.ay = Ayarlar(gelen_dir=self.tmp / "gelen", kaynak_dir=self.tmp / "kt", eposta="t@example.org",
                          onbellek=False)
        self.ay_epostasiz = Ayarlar(gelen_dir=self.tmp / "gelen", kaynak_dir=self.tmp / "kt", eposta="",
                                    onbellek=False)

    def tearDown(self):
        self._tmp.cleanup()

    def _ist(self, rotalar, ay=None):
        tasima = SahteTasima(rotalar)
        return HttpIstemci(ay or self.ay, transport=tasima, uyku=lambda s: None), tasima

    def test_doi_crossref_ve_unpaywall(self):
        upw = (FIX / "unpaywall_doi.json").read_bytes()
        ist, tasima = self._ist([
            ("api.crossref.org/works/10.1000/kovan.2024.003", _json(CROSSREF_MSG)),
            ("api.unpaywall.org/v2/", (200, {"content-type": "application/json"}, upw)),
        ])
        k, hatalar = toplu.doi_kayit("https://doi.org/10.1000/KOVAN.2024.003", ist, self.ay)
        self.assertIsNotNone(k)
        self.assertEqual(hatalar, [])
        self.assertEqual(k.baslik, "Gold open access article")
        self.assertEqual(k.doi, "10.1000/kovan.2024.003")
        self.assertEqual(k.yil, 2024)
        self.assertEqual(k.yazarlar, ["Ayşe Yılmaz", "John Smith"])
        self.assertEqual(k.lisans.get("spdx"), "CC-BY-4.0")
        self.assertEqual(k.tur, "article")
        self.assertEqual(len(tasima.cagrilar), 2)
        self.assertIn("api.crossref.org/works/10.1000/kovan.2024.003", tasima.cagrilar[0]["url"])
        self.assertIn("mailto=t%40example.org", tasima.cagrilar[0]["url"])
        self.assertIn("api.unpaywall.org/v2/10.1000%2Fkovan.2024.003", tasima.cagrilar[1]["url"])
        self.assertIn("email=t%40example.org", tasima.cagrilar[1]["url"])
        pdf = {f["url"] for f in k.dosyalar if f["bicim"] == "pdf" and f.get("acik")}
        self.assertTrue(pdf >= {"https://example.org/pdf/1003-gold.pdf", "https://repository.example.org/1003.pdf"})
        self.assertTrue(k.lisans.get("upw"))

    def test_doi_eposta_yoksa_unpaywall_cagrilmaz(self):
        ist, tasima = self._ist([("api.crossref.org/works/", _json(CROSSREF_MSG))], ay=self.ay_epostasiz)
        k, hatalar = toplu.doi_kayit("10.1000/kovan.2024.003", ist, self.ay_epostasiz)
        self.assertIsNotNone(k)
        self.assertEqual(len(tasima.cagrilar), 1)
        self.assertNotIn("unpaywall", tasima.cagrilar[0]["url"])
        self.assertEqual(hatalar, [])

    def test_doi_crossref_yoksa_datacite(self):
        ist, tasima = self._ist([
            ("api.crossref.org/works/", (404, {}, b'{"status":"not-found"}')),
            ("api.datacite.org/dois/10.5061/dryad.abc123", _json(DATACITE_REC)),
            ("api.unpaywall.org/v2/", (404, {}, b'{"error":"not found"}')),
        ])
        k, hatalar = toplu.doi_kayit("10.5061/dryad.abc123", ist, self.ay)
        self.assertIsNotNone(k)
        self.assertEqual(k.baslik, "Dryad synthetic dataset")
        self.assertEqual(k.doi, "10.5061/dryad.abc123")
        self.assertEqual(k.tur, "dataset")
        self.assertEqual(k.yil, 2022)
        self.assertIn("datacite", k.kaynaklar)
        self.assertEqual(k.lisans.get("spdx"), "CC0-1.0")
        self.assertTrue(any("crossref" in h for h in hatalar))
        self.assertEqual(len(tasima.cagrilar), 3)

    def test_doi_yalniz_unpaywall(self):
        ist, tasima = self._ist([
            ("api.crossref.org/works/", (404, {}, b"{}")),
            ("api.datacite.org/dois/", (404, {}, b"{}")),
            ("api.unpaywall.org/v2/", _json(UW_MIN)),
        ])
        k, hatalar = toplu.doi_kayit("10.1000/onlyupw", ist, self.ay)
        self.assertIsNotNone(k)
        self.assertEqual(k.baslik, "Only Unpaywall knows this title")
        self.assertEqual(k.yil, 2021)
        self.assertEqual(k.dergi_yayinci, "Unpaywall Journal")
        self.assertEqual(k.kaynaklar, ["unpaywall"])
        self.assertTrue(k.dosyalar and k.dosyalar[0]["url"] == "https://example.org/pdf/onlyupw.pdf")
        self.assertIs(k.acik_erisim, True)

    def test_doi_hepsi_basarisiz(self):
        ist, _ = self._ist([])
        k, hatalar = toplu.doi_kayit("10.1000/yok", ist, self.ay)
        self.assertIsNone(k)
        self.assertTrue(any("DOI çözümlenemedi" in h for h in hatalar))

    def test_arxiv_id_list(self):
        ist, tasima = self._ist([("export.arxiv.org/api/query", (200, {"content-type": "application/atom+xml"}, ATOM))])
        harita, hatalar = toplu.arxiv_getir(["2401.00001", "2305.12345v2", "2401.00001"], ist, self.ay)
        self.assertEqual(hatalar, [])
        self.assertEqual(len(tasima.cagrilar), 1)
        url = tasima.cagrilar[0]["url"]
        self.assertIn("export.arxiv.org/api/query", url)
        self.assertIn("id_list=2401.00001%2C2305.12345v2", url)
        self.assertEqual(set(harita), {"2401.00001", "2305.12345"})  # sürüm ekleri temel kimliğe indirgenir
        k = harita["2401.00001"]
        self.assertEqual(k.baslik, "Synthetic microplastics preprint")
        self.assertEqual(k.dis_kimlikler.get("arxiv"), "2401.00001v1")
        self.assertEqual(k.doi, "10.1000/preprint.1")
        self.assertEqual(k.tur, "preprint")
        self.assertEqual(k.acik_erisim, True)
        pdf = [f for f in k.dosyalar if f["bicim"] == "pdf"]
        self.assertEqual(len(pdf), 1)
        self.assertEqual(pdf[0]["url"], "https://arxiv.org/pdf/2401.00001v1")

    def test_arxiv_api_hatasi(self):
        ist, _ = self._ist([("export.arxiv.org/api/query", (500, {}, b"boom"))])
        harita, hatalar = toplu.arxiv_getir(["2401.00001"], ist, self.ay)
        self.assertEqual(harita, {})
        self.assertEqual(len(hatalar), 1)
        self.assertIn("arxiv", hatalar[0]["neden"])


class SahteIndirici:
    def __init__(self):
        self.indirilen = []

    def indir_kayit(self, k):
        self.indirilen.append(k.id)
        aday = next((f for f in (k.dosyalar or []) if f.get("acik")), None)
        if not aday:
            return {"durum": "planlandi", "neden": "dosya-yok", "not": "aday yok"}
        return {"durum": "dogrulandi", "neden": None, "dosya_adi": f"{k.id}.{aday['bicim']}", "bicim": aday["bicim"],
                "boyut": 10, "sha256": "a" * 64, "sayfa": 1, "kaynak_url": aday["url"], "not": "test"}


class TopluAkisTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.ay = Ayarlar(gelen_dir=self.tmp / "gelen", kaynak_dir=self.tmp / "kt", eposta="t@example.org",
                          onbellek=False)
        upw = (FIX / "unpaywall_doi.json").read_bytes()
        self.tasima = SahteTasima([
            ("api.crossref.org/works/10.1000/kovan.2024.003", _json(CROSSREF_MSG)),
            ("api.unpaywall.org/v2/", (200, {"content-type": "application/json"}, upw)),
            ("export.arxiv.org/api/query", (200, {"content-type": "application/atom+xml"}, ATOM)),
            ("api.datacite.org/dois/10.5061/dryad.abc123", _json(DATACITE_REC)),
        ])
        self.ist = HttpIstemci(self.ay, transport=self.tasima, uyku=lambda s: None)

    def tearDown(self):
        self._tmp.cleanup()

    def test_toplu_karisik_liste_ve_cikti_dosyalari(self):
        yasak_host = kara_liste.YASAK_DESENLER[0].replace("*", "org")
        icerik = "\n".join([
            "10.1000/kovan.2024.003",
            "10.1000/kovan.2024.003",          # tekrar → tekilleştirilir
            "2401.00001",
            "https://example.org/files/report.pdf",
            f"https://{yasak_host}/kitap.pdf",  # kara liste → politika_disi, indirilmez
            "bozuk-satir",
        ])
        cikti = self.tmp / "is_toplu"
        indirici = SahteIndirici()
        res = toplu.toplu_isle(icerik, istemci=self.ist, ayarlar=self.ay, indir=True, cikti=cikti, job_id="is_toplu",
                               indirici=indirici)
        self.assertTrue(res["tamam"])
        self.assertEqual(res["job_id"], "is_toplu")
        self.assertEqual(res["girdi"], 5)      # bozuk satır girdi sayılmaz
        self.assertEqual(res["cozulen"], 4)    # doi, arxiv, url, politika_disi
        self.assertEqual(res["atlanan"], 1)
        self.assertEqual(res["hatalar"][0]["ham"], "bozuk-satir")
        is_dir = Path(res["is_dir"])
        for ad in ("sonuclar.jsonl", "sonuclar.csv", "kaynak_kuyrugu.jsonl", "indirilenler.json", "durum.json",
                   "rapor.md", "is.json", "girdiler.jsonl", "toplu_rapor.json"):
            self.assertTrue((is_dir / ad).is_file(), ad)
        kayitlar = [json.loads(s) for s in (is_dir / "sonuclar.jsonl").read_text(encoding="utf-8").splitlines() if s.strip()]
        self.assertEqual(len(kayitlar), 4)
        by_doi = {k["doi"]: k for k in kayitlar if k.get("doi")}
        self.assertIn("10.1000/kovan.2024.003", by_doi)
        self.assertEqual(by_doi["10.1000/kovan.2024.003"]["kosul"], "acik")
        self.assertEqual(by_doi["10.1000/kovan.2024.003"]["durum"], "dogrulandi")
        self.assertEqual(by_doi["10.1000/kovan.2024.003"]["job_id"], "is_toplu")
        arx = next(k for k in kayitlar if (k.get("dis_kimlikler") or {}).get("arxiv") == "2401.00001v1")
        self.assertEqual(arx["tur"], "preprint")
        self.assertEqual(arx["durum"], "dogrulandi")
        pd = next(k for k in kayitlar if k["hukuki_durum"] == "politika_disi")
        self.assertIsNone(pd["durum"])
        self.assertNotIn(pd["id"], indirici.indirilen)  # kara liste indirilmedi
        self.assertEqual(len(indirici.indirilen), 3)
        kuyruk = [json.loads(s) for s in (is_dir / "kaynak_kuyrugu.jsonl").read_text(encoding="utf-8").splitlines() if s.strip()]
        self.assertEqual({r["durum"] for r in kuyruk}, {"dogrulandi"})
        self.assertEqual(len(kuyruk), 3)
        girdiler = [json.loads(s) for s in (is_dir / "girdiler.jsonl").read_text(encoding="utf-8").splitlines() if s.strip()]
        self.assertEqual([g["durum"] for g in girdiler], ["kayit", "tekrar", "kayit", "kayit", "kayit"])
        self.assertTrue(all(g["kayit_id"] for g in girdiler if g["durum"] == "kayit"))
        toplu_rapor = json.loads((is_dir / "toplu_rapor.json").read_text(encoding="utf-8"))
        self.assertEqual((toplu_rapor["girdi"], toplu_rapor["cozulen"], toplu_rapor["atlanan"]), (5, 4, 1))
        durum = json.loads((is_dir / "durum.json").read_text(encoding="utf-8"))
        self.assertEqual(durum["indirilen_dosya"], 3)
        self.assertEqual(durum["tekil_kayit"], 4)
        self.assertEqual(res["ciktilar"]["gelen"], str(self.tmp / "gelen"))
        self.assertIn("toplu_rapor", res["ciktilar"])
        self.assertFalse((is_dir / ".kilit").exists())
        # arxiv isteği tek seferde id_list ile yapıldı; DataCite gereksiz çağrılmadı (Crossref başarılı)
        arxiv_cagri = [c for c in self.tasima.cagrilar if "export.arxiv.org" in c["url"]]
        self.assertEqual(len(arxiv_cagri), 1)

    def test_toplu_datacite_ve_liste_metadata(self):
        icerik = "10.5061/dryad.abc123\n"
        res = toplu.toplu_isle(icerik, istemci=self.ist, ayarlar=self.ay, indir=False, cikti=self.tmp / "is_dc")
        self.assertEqual(res["cozulen"], 1)
        k = res["kayitlar"][0]
        self.assertEqual(k.baslik, "Dryad synthetic dataset")
        self.assertEqual(k.tur, "dataset")
        politica_kosul = (k.kosul, k.hukuki_durum)
        self.assertEqual(politica_kosul, ("acik", "kamu_mali"))

    def test_toplu_cozumlenemeyen_liste_kunyesiyle_kayit(self):
        # Crossref/DataCite/Unpaywall hepsi 404; BibTeX künyesindeki başlık varsa kayıt listeden kurulur
        bos = HttpIstemci(self.ay, transport=SahteTasima([]), uyku=lambda s: None)
        bib = "@article{k, title={Elle girilen makale}, author={Yılmaz, Ayşe}, year={2020}, doi={10.1000/yok}}\n"
        res = toplu.toplu_isle(bib, tur="bibtex", istemci=bos, ayarlar=self.ay, indir=False, cikti=self.tmp / "is_bib")
        self.assertEqual(res["cozulen"], 1)
        k = res["kayitlar"][0]
        self.assertEqual(k.baslik, "Elle girilen makale")
        self.assertEqual(k.doi, "10.1000/yok")
        self.assertEqual(k.yazarlar, ["Ayşe Yılmaz"])
        self.assertEqual(k.kaynaklar, ["toplu_liste"])
        self.assertIn("toplu", k.notlar)
        self.assertEqual(k.kosul, "belirsiz")  # etiket bilgi; D27

    def test_toplu_bos_girdi_ve_olmayan_dosya(self):
        with self.assertRaises(ValueError):
            toplu.toplu_isle("  \n", ayarlar=self.ay, cikti=self.tmp / "bos")
        with self.assertRaises(FileNotFoundError):
            toplu.toplu_isle(dosya=self.tmp / "yok.csv", ayarlar=self.ay)

    def test_klasor_isle(self):
        src = self.tmp / "belgeler"
        src.mkdir()
        (src / "Makale Bir.pdf").write_bytes(b"%PDF-1.4 synthetic content")
        (src / "notlar.txt").write_text("düz metin notlar", encoding="utf-8")
        (src / "kotu.exe").write_bytes(b"MZ")
        (src / "_gizli.pdf").write_bytes(b"%PDF-1.4 hidden")
        gelen = self.tmp / "gelen_klasor"
        r1 = toplu.klasor_isle(src, gelen_dir=gelen, ayarlar=self.ay, cikti=self.tmp / "is_klasor1")
        self.assertTrue(r1["tamam"])
        self.assertEqual(r1["kopyalanan"], 2)
        self.assertEqual(len(r1["atlanan"]), 1)
        self.assertEqual(r1["atlanan"][0]["neden"], "desteklenmeyen uzantı")
        self.assertEqual(sorted(p.name for p in gelen.iterdir()), ["Makale Bir.pdf", "notlar.txt"])
        self.assertEqual((gelen / "notlar.txt").read_text(encoding="utf-8"), "düz metin notlar")
        is_dir = Path(r1["is_dir"])
        for ad in ("sonuclar.jsonl", "kaynak_kuyrugu.jsonl", "klasor_rapor.json", "is.json", "durum.json"):
            self.assertTrue((is_dir / ad).is_file(), ad)
        kayitlar = [json.loads(s) for s in (is_dir / "sonuclar.jsonl").read_text(encoding="utf-8").splitlines() if s.strip()]
        self.assertEqual({k["durum"] for k in kayitlar}, {"dogrulandi"})
        self.assertEqual({k["dosya"]["ad"] for k in kayitlar}, {"Makale Bir.pdf", "notlar.txt"})
        # ikinci koşu: aynı SHA → mevcut, kopya oluşmaz
        r2 = toplu.klasor_isle(src, gelen_dir=gelen, ayarlar=self.ay, cikti=self.tmp / "is_klasor2")
        self.assertEqual(r2["kopyalanan"], 2)
        self.assertEqual({k.durum for k in r2["kayitlar"]}, {"mevcut"})
        self.assertEqual(sorted(p.name for p in gelen.iterdir()), ["Makale Bir.pdf", "notlar.txt"])
        self.assertEqual(list(gelen.glob("*.part")), [])

    def test_url_isle_gecersiz(self):
        with self.assertRaises(ValueError):
            toplu.url_isle("ftp://example.org/a.pdf", ayarlar=self.ay)
        with self.assertRaises(ValueError):
            toplu.url_isle("bu-url-degil", ayarlar=self.ay)


class _Sunucu(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class UrlIndirmeTest(unittest.TestCase):
    """url_isle + gerçek GuvenliIndirici + yerel HTTP sunucusu → gelen/ teslimi (dış ağ yok)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.gelen = self.tmp / "gelen"
        self.pdf = self._pdf_bytes("Synthetic direct URL microplastics report")
        pdf_bytes = self.pdf

        class Isleyici(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path.split("?")[0] == "/rapor.pdf":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/pdf")
                    self.send_header("Content-Length", str(len(pdf_bytes)))
                    self.end_headers()
                    self.wfile.write(pdf_bytes)
                else:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()

        self.srv = _Sunucu(("127.0.0.1", 0), Isleyici)
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.ay = Ayarlar(gelen_dir=self.gelen, kaynak_dir=self.tmp / "kt", onbellek=False, yerel_test_izin=True)
        self.acici = urllib.request.build_opener(indir_mod._Yonlendirmesiz())

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self._tmp.cleanup()

    @staticmethod
    def _pdf_bytes(metin):
        icerik = b"BT /F1 12 Tf 20 700 Td (" + metin.encode("latin-1", "replace") + b") Tj ET"
        nesne = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
                 b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 3000 800]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
                 b"<</Length %d>>stream\n" % len(icerik) + icerik + b"\nendstream",
                 b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
        b, yer = b"%PDF-1.4\n%\n", []
        for i, n in enumerate(nesne, 1):
            yer.append(len(b))
            b += b"%d 0 obj" % i + n + b"endobj\n"
        x = len(b)
        b += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % y for y in yer)
        return b + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % x

    def _denetci(self, url):
        if str(url).startswith(self.base + "/"):
            return True, None
        return url_guvenli(url, self.ay)

    def test_url_indir_gelen_teslimi(self):
        res = toplu.url_isle(f"{self.base}/rapor.pdf", baslik="Rapor başlığı", indir=True, ayarlar=self.ay,
                             cikti=self.tmp / "is_url", url_denetci=self._denetci, acici=self.acici,
                             uyku=lambda s: None)
        self.assertTrue(res["tamam"])
        self.assertEqual(res["cozulen"], 1)
        k = res["kayitlar"][0]
        self.assertEqual(k.id, "rapor-basligi-tarihsiz")
        self.assertEqual(k.baslik, "Rapor başlığı")
        self.assertEqual(k.durum, "dogrulandi")
        self.assertIsNotNone(k.dosya)
        hedef = self.gelen / f"{k.id}.pdf"
        self.assertTrue(hedef.is_file())
        self.assertEqual(hedef.read_bytes(), self.pdf)
        self.assertEqual(k.dosya["ad"], f"{k.id}.pdf")
        self.assertEqual(k.dosya["sayfa"], 1)
        is_dir = Path(res["is_dir"])
        kuyruk = [json.loads(s) for s in (is_dir / "kaynak_kuyrugu.jsonl").read_text(encoding="utf-8").splitlines() if s.strip()]
        self.assertEqual(len(kuyruk), 1)
        self.assertEqual(kuyruk[0]["durum"], "dogrulandi")
        self.assertEqual(kuyruk[0]["url_kaynak"], f"{self.base}/rapor.pdf")
        self.assertEqual(json.loads((is_dir / "durum.json").read_text(encoding="utf-8"))["indirilen_dosya"], 1)


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.env = os.environ.copy()
        self.env["KOVAN_GELEN_DIR"] = str(self.tmp / "gelen")
        self.env["KOVAN_KAYNAK_DIR"] = str(self.tmp / "kt")
        self.env["PYTHONIOENCODING"] = "utf-8"
        self.env["KOVAN_KAYNAK_ONBELLEK"] = "0"
        self.env["KOVAN_KAYNAK_DOTENV"] = "0"

    def tearDown(self):
        self._tmp.cleanup()

    def _calistir(self, *argumanlar):
        cp = subprocess.run([sys.executable, "scripts/kaynak_topla.py", *argumanlar], cwd=str(KOK), env=self.env,
                            capture_output=True, timeout=120)
        return cp.returncode, cp.stdout.decode("utf-8", "replace"), cp.stderr.decode("utf-8", "replace")

    def test_toplu_csv_dosyasi_json(self):
        liste = self.tmp / "listem.csv"
        liste.write_text("url,title\nhttps://example.org/files/a.pdf,Synthetic URL report\n", encoding="utf-8")
        rc, out, err = self._calistir("toplu", str(liste), "--json")
        self.assertEqual(rc, 0, err)
        veri = json.loads(out)
        self.assertTrue(veri["tamam"])
        self.assertEqual((veri["girdi"], veri["cozulen"], veri["atlanan"]), (1, 1, 0))
        self.assertEqual(veri["kayitlar"][0]["baslik"], "Synthetic URL report")
        self.assertIn("sonuclar", Path(veri["ciktilar"]["jsonl"]).name)
        self.assertTrue(Path(veri["ciktilar"]["jsonl"]).is_file())
        self.assertTrue(Path(veri["ciktilar"]["kuyruk"]).is_file())
        self.assertEqual(veri["ciktilar"]["gelen"], str(self.tmp / "gelen"))
        # gelen/ indirilmeden (--indir yok) oluşturulmadı
        self.assertFalse((self.tmp / "gelen").exists())

    def test_toplu_olmayan_dosya_ve_gecersiz_url(self):
        rc, out, err = self._calistir("toplu", str(self.tmp / "yok.csv"))
        self.assertEqual(rc, 2)
        self.assertIn("girdi dosyası yok", err)
        rc2, out2, err2 = self._calistir("url", "ftp://example.org/a.pdf")
        self.assertEqual(rc2, 2)
        self.assertIn("Hata", err2)
        rc3, out3, err3 = self._calistir("toplu", str(self.tmp / "yok.csv"), "--tur", "json")
        self.assertEqual(rc3, 2)


class JsonTamTest(unittest.TestCase):
    def test_ara_json_tam_kirpma_yok(self):
        import kaynak_topla as kt
        from kaynak_toplama.kayit import Kayit
        kayitlar = [Kayit(baslik=f"Record {i}", yil=2020, url=f"https://example.org/{i}", kaynaklar=["sahte"],
                          kosul="belirsiz", hukuki_durum="bilinmiyor") for i in range(25)]
        sahte = {"tamam": True, "sorgu": "x", "kaynaklar": [], "kayitlar": kayitlar, "ham_kayit": 25,
                 "tekil_kayit": 25, "zenginlestirilen": 0, "uyarilar": [], "sure_ms": 1}

        def _calistir(argv):
            ns = kt._ayristirici().parse_args(argv)
            buf = io.StringIO()
            with mock.patch.object(kt.akis, "ara", return_value=sahte), contextlib.redirect_stdout(buf):
                rc = ns.fn(ns)
            self.assertEqual(rc, 0)
            return json.loads(buf.getvalue())

        veri20 = _calistir(["ara", "x", "--json"])
        self.assertEqual(len(veri20["kayitlar"]), 20)
        self.assertEqual(veri20["toplam_tekil"], 25)
        veritam = _calistir(["ara", "x", "--json", "--json-tam"])
        self.assertEqual(len(veritam["kayitlar"]), 25)
        self.assertEqual(veritam["kayitlar"][24]["baslik"], "Record 24")


if __name__ == "__main__":
    unittest.main()

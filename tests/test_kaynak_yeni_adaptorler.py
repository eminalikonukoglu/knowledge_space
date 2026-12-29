# -*- coding: utf-8 -*-
"""Yeni 5 adaptör testleri (D30): Wikisource, Figshare, Dryad, OSF, OAPEN/DOAB — çevrimdışı, fixture'lı."""
import json
import sys
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "scripts"))

from kaynak_toplama import adaptorler as adp  # noqa: E402
from kaynak_toplama import politika  # noqa: E402
from kaynak_toplama.adaptorler.dryad import DryadAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.figshare import FigshareAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.oapen_doab import OapenDoabAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.osf import OsfAdaptor  # noqa: E402
from kaynak_toplama.adaptorler.wikisource import WikisourceAdaptor  # noqa: E402
from kaynak_toplama.ayarlar import Ayarlar  # noqa: E402
from kaynak_toplama.http import HttpHatasi, HttpIstemci  # noqa: E402
from kaynak_toplama.kayit import Sorgu  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "kaynak_toplama"


class SahteTasima:
    """URL parçası → (durum, başlıklar, gövde) eşlemesi; istek gövdesini de kaydeder."""

    def __init__(self, rotalar):
        self.rotalar = rotalar
        self.cagrilar = []
        self.istemci = None

    def __call__(self, url, method, headers, timeout):
        govde = self.istemci.aktif_govde if self.istemci is not None else None
        self.cagrilar.append({"url": url, "method": method, "headers": dict(headers), "govde": govde})
        for anahtar, yanit in self.rotalar:
            if anahtar in url:
                if callable(yanit):
                    return yanit(url, headers)
                durum, bas, govde_y = yanit
                return durum, bas, govde_y, url
        return 404, {}, b'{"error": "fixture yok"}', url


def _icerik(ad: str) -> bytes:
    return (FIX / ad).read_bytes()


def _istemci(rotalar, **ayar_kw):
    kw = {"eposta": "test@example.org", "onbellek": False}
    kw.update(ayar_kw)
    ay = Ayarlar(**kw)
    tasima = SahteTasima(rotalar)
    ist = HttpIstemci(ay, transport=tasima, uyku=lambda sn: None)
    tasima.istemci = ist
    return ist, tasima


def _json(ad):
    return (200, {"content-type": "application/json"}, _icerik(ad))


def _xml(ad):
    return (200, {"content-type": "application/xml"}, _icerik(ad))


def _hepsi(adaptor, sorgu, ist):
    return adp.hepsini_ara(sorgu, [adaptor], ist, isci=1)[0]


class WikisourceTest(unittest.TestCase):
    def test_arama_esleme_ve_lisans(self):
        ist, tasima = _istemci([("wikisource.org/w/api.php", _json("wikisource_search.json"))])
        sonuc = WikisourceAdaptor().arama(Sorgu(q="microplastics", limit=10, dil="en"), ist)
        self.assertIsNone(sonuc.hata)
        self.assertEqual(sonuc.toplam, 42)
        self.assertEqual(len(sonuc.kayitlar), 2)  # ns=1 (Talk) atlanır
        cagri = tasima.cagrilar[0]
        self.assertIn("en.wikisource.org/w/api.php", cagri["url"])
        self.assertIn("action=query", cagri["url"])
        self.assertIn("list=search", cagri["url"])
        self.assertIn("srsearch=microplastics", cagri["url"])
        self.assertIn("format=json", cagri["url"])
        self.assertIn("srlimit=10", cagri["url"])
        k = sonuc.kayitlar[0]
        self.assertEqual(k.baslik, "Microplastics")
        self.assertEqual(k.tur, "text")
        self.assertEqual(k.dil, "en")
        self.assertEqual(k.dis_kimlikler.get("wikisource"), "en:12345")
        self.assertEqual(k.kaynaklar, ["wikisource"])
        self.assertEqual(k.url, "https://en.wikisource.org/wiki/Microplastics")
        self.assertIs(k.acik_erisim, True)
        self.assertEqual(k.lisans.get("spdx"), "CC-BY-SA-4.0")
        self.assertIn("small plastic particles", k.ozet or "")
        self.assertNotIn("<span", k.ozet or "")
        pdf_aday = [f for f in k.dosyalar if f["bicim"] == "txt"]
        self.assertEqual(len(pdf_aday), 1)
        self.assertIs(pdf_aday[0]["acik"], True)
        self.assertEqual(pdf_aday[0]["url"],
                         "https://en.wikisource.org/w/index.php?title=Microplastics&action=raw")
        politika.siniflandir(k)
        self.assertEqual((k.kosul, k.hukuki_durum), ("acik", "acik_erisim"))
        k2 = sonuc.kayitlar[1]
        self.assertEqual(k2.baslik, "The Ocean and Microplastics")
        self.assertEqual(k2.dosyalar[0]["url"],
                         "https://en.wikisource.org/w/index.php?title=The_Ocean_and_Microplastics&action=raw")

    def test_dil_uc_noktasi_ve_tur_filtresi(self):
        ist, tasima = _istemci([("wikisource.org/w/api.php", _json("wikisource_search.json"))])
        WikisourceAdaptor().arama(Sorgu(q="microplastics", limit=3, dil="tr"), ist)
        self.assertIn("https://tr.wikisource.org/w/api.php", tasima.cagrilar[0]["url"])
        WikisourceAdaptor().arama(Sorgu(q="microplastics", limit=3, dil="gecersiz!!"), ist)
        self.assertIn("https://en.wikisource.org/w/api.php", tasima.cagrilar[1]["url"])
        # tür filtresi: yalnız article istenirse Wikisource boş döner, ağa çıkmaz
        ist2, tasima2 = _istemci([("wikisource.org/w/api.php", _json("wikisource_search.json"))])
        s = WikisourceAdaptor().arama(Sorgu(q="microplastics", limit=3, turler=["article"]), ist2)
        self.assertEqual(s.kayitlar, [])
        self.assertEqual(tasima2.cagrilar, [])
        # text türü kabul edilir
        s2 = WikisourceAdaptor().arama(Sorgu(q="microplastics", limit=3, turler=["text"]), ist2)
        self.assertEqual(len(s2.kayitlar), 2)

    def test_limit_ve_429_ipucu(self):
        ist, _ = _istemci([("wikisource.org/w/api.php", _json("wikisource_search.json"))])
        s = WikisourceAdaptor().arama(Sorgu(q="microplastics", limit=1), ist)
        self.assertEqual(len(s.kayitlar), 1)
        ist2, _ = _istemci([("wikisource.org/w/api.php", (429, {}, b"slow down"))])
        r = _hepsi(WikisourceAdaptor(), Sorgu(q="x", limit=3), ist2)
        self.assertFalse(r["tamam"])
        self.assertIn("429", r["hata"])
        self.assertIn("Wikisource", r["ipucu"] or "")


class FigshareTest(unittest.TestCase):
    URL = "api.figshare.com/v2/articles/search"

    def test_post_govdesi_ve_esleme(self):
        ist, tasima = _istemci([(self.URL, _json("figshare_search.json"))])
        sonuc = FigshareAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertIsNone(sonuc.hata)
        self.assertEqual(len(sonuc.kayitlar), 3)
        cagri = tasima.cagrilar[0]
        self.assertEqual(cagri["method"], "POST")
        self.assertEqual(cagri["url"], "https://api.figshare.com/v2/articles/search")
        self.assertEqual(cagri["headers"].get("Content-Type"), "application/json")
        self.assertEqual(json.loads(cagri["govde"].decode("utf-8")),
                         {"search_for": "microplastics", "page_size": 10})
        k = sonuc.kayitlar[0]
        self.assertEqual(k.baslik, "Microplastics in coastal sediments dataset")
        self.assertEqual(k.doi, "10.6084/m9.figshare.1000001.v1")
        self.assertEqual(k.yil, 2023)
        self.assertEqual(k.tur, "dataset")
        self.assertEqual(k.dis_kimlikler.get("figshare"), "1000001")
        self.assertEqual(k.kaynaklar, ["figshare"])
        self.assertIs(k.acik_erisim, True)
        self.assertTrue(k.url.startswith("https://figshare.com/articles/dataset/"))
        self.assertEqual(k.anahtar_kelimeler, ["microplastics", "sediment"])
        k2 = sonuc.kayitlar[1]
        self.assertEqual(k2.tur, "preprint")
        self.assertEqual(k2.yil, 2021)
        # embargo: açık erişim None + erişim ipucu onizleme
        k3 = sonuc.kayitlar[2]
        self.assertIsNone(k3.acik_erisim)
        self.assertEqual(k3.erisim_ipucu, "onizleme")

    def test_limit_ve_tur_filtresi(self):
        ist, tasima = _istemci([(self.URL, _json("figshare_search.json"))])
        s = FigshareAdaptor().arama(Sorgu(q="microplastics", limit=200), ist)
        self.assertEqual(json.loads(tasima.cagrilar[0]["govde"].decode("utf-8"))["page_size"], 50)
        s2 = FigshareAdaptor().arama(Sorgu(q="microplastics", limit=10, turler=["dataset"]), ist)
        self.assertEqual([k.dis_kimlikler["figshare"] for k in s2.kayitlar], ["1000001"])
        s3 = FigshareAdaptor().arama(Sorgu(q="microplastics", limit=2), ist)
        self.assertEqual(len(s3.kayitlar), 2)
        s4 = FigshareAdaptor().arama(Sorgu(q="microplastics", limit=10, oa_only=True), ist)
        self.assertEqual(len(s4.kayitlar), 2)  # embargo kaydı açık erişim sayılmaz

    def test_hata_izolasyonu(self):
        ist, _ = _istemci([(self.URL, (500, {}, b"server error"))])
        r = _hepsi(FigshareAdaptor(), Sorgu(q="x", limit=3), ist)
        self.assertFalse(r["tamam"])
        self.assertIn("500", r["hata"])
        self.assertEqual(r["kayitlar"], [])
        ist2, _ = _istemci([(self.URL, (429, {}, b"rate limit"))])
        r2 = _hepsi(FigshareAdaptor(), Sorgu(q="x", limit=3), ist2)
        self.assertIn("Figshare", r2["ipucu"] or "")


class DryadTest(unittest.TestCase):
    URL = "datadryad.org/api/v2/search"

    def test_arama_esleme(self):
        ist, tasima = _istemci([(self.URL, _json("dryad_search.json"))])
        sonuc = DryadAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertIsNone(sonuc.hata)
        self.assertEqual(sonuc.toplam, 2)
        self.assertEqual(len(sonuc.kayitlar), 2)
        url = tasima.cagrilar[0]["url"]
        self.assertIn("q=microplastics", url)
        self.assertIn("per_page=10", url)
        k = sonuc.kayitlar[0]
        self.assertEqual(k.baslik, "Microplastics ingestion data")
        self.assertEqual(k.doi, "10.5061/dryad.abc123")
        self.assertEqual(k.yil, 2022)
        self.assertEqual(k.tur, "dataset")
        self.assertEqual(k.yazarlar, ["Ayşe Yılmaz", "John Smith"])
        self.assertEqual(k.dis_kimlikler.get("dryad"), "500001")
        self.assertEqual(k.url, "https://doi.org/10.5061/dryad.abc123")
        self.assertEqual(k.lisans.get("spdx"), "CC0-1.0")
        self.assertIs(k.acik_erisim, True)
        self.assertEqual(k.anahtar_kelimeler, ["microplastics", "ingestion"])
        self.assertIn("coastal fish", k.ozet or "")
        politika.siniflandir(k)
        self.assertEqual((k.kosul, k.hukuki_durum), ("acik", "kamu_mali"))
        k2 = sonuc.kayitlar[1]
        self.assertEqual(k2.lisans.get("spdx"), "CC-BY-4.0")
        self.assertEqual(k2.url, "https://doi.org/10.5061/dryad.def456")

    def test_liste_disi_yanit_ve_filtreler(self):
        ist, _ = _istemci([(self.URL, (200, {}, b'{"total": 0}'))])
        s = DryadAdaptor().arama(Sorgu(q="x", limit=5), ist)
        self.assertEqual(s.kayitlar, [])
        self.assertEqual(s.toplam, 0)
        ist2, tasima = _istemci([(self.URL, _json("dryad_search.json"))])
        s2 = DryadAdaptor().arama(Sorgu(q="x", limit=10, turler=["dataset"]), ist2)
        self.assertEqual(len(s2.kayitlar), 2)
        s3 = DryadAdaptor().arama(Sorgu(q="x", limit=10, turler=["article"]), ist2)
        self.assertEqual(s3.kayitlar, [])
        s4 = DryadAdaptor().arama(Sorgu(q="x", limit=10, yil_min=2021), ist2)
        self.assertEqual([k.yil for k in s4.kayitlar], [2022])
        s5 = DryadAdaptor().arama(Sorgu(q="x", limit=10), ist2)
        self.assertIn("per_page=10", tasima.cagrilar[0]["url"])

    def test_429_ipucu(self):
        ist, _ = _istemci([(self.URL, (429, {}, b"slow"))])
        r = _hepsi(DryadAdaptor(), Sorgu(q="x", limit=3), ist)
        self.assertFalse(r["tamam"])
        self.assertIn("429", r["hata"])
        self.assertIn("Dryad", r["ipucu"] or "")


class OsfTest(unittest.TestCase):
    URL = "api.osf.io/v2/nodes/"

    def test_arama_esleme(self):
        ist, tasima = _istemci([(self.URL, _json("osf_nodes.json"))])
        sonuc = OsfAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertIsNone(sonuc.hata)
        self.assertEqual(sonuc.toplam, 2)
        self.assertEqual(len(sonuc.kayitlar), 2)
        url = tasima.cagrilar[0]["url"]
        self.assertIn("filter%5Btitle%5D=microplastics", url)
        self.assertIn("page%5Bsize%5D=10", url)
        k = sonuc.kayitlar[0]
        self.assertEqual(k.baslik, "Microplastics OSF project")
        self.assertEqual(k.url, "https://osf.io/abcd1/")
        self.assertEqual(k.dis_kimlikler.get("osf"), "abcd1")
        self.assertEqual(k.kaynaklar, ["osf"])
        self.assertEqual(k.yil, 2023)
        self.assertIs(k.acik_erisim, True)
        self.assertIn("Open materials", k.ozet or "")
        self.assertNotIn("<p>", k.ozet or "")
        self.assertIn("https://api.osf.io/v2/nodes/abcd1/files/", k.notlar)
        k2 = sonuc.kayitlar[1]
        self.assertIs(k2.acik_erisim, False)

    def test_tur_filtresi_ve_hata(self):
        ist, tasima = _istemci([(self.URL, _json("osf_nodes.json"))])
        s = OsfAdaptor().arama(Sorgu(q="x", limit=5, turler=["article"]), ist)
        self.assertEqual(s.kayitlar, [])
        self.assertEqual(tasima.cagrilar, [])
        s2 = OsfAdaptor().arama(Sorgu(q="x", limit=5, turler=["dataset"]), ist)
        self.assertEqual(len(s2.kayitlar), 2)
        ist2, _ = _istemci([(self.URL, (404, {}, b"not found"))])
        r = _hepsi(OsfAdaptor(), Sorgu(q="x", limit=3), ist2)
        self.assertFalse(r["tamam"])
        self.assertIn("404", r["hata"])

    def test_500_503_ipucu(self):
        ist, _ = _istemci([(self.URL, (429, {}, b"slow"))])
        r = _hepsi(OsfAdaptor(), Sorgu(q="x", limit=3), ist)
        self.assertFalse(r["tamam"])
        self.assertIn("OSF", r["ipucu"] or "")


class OapenDoabTest(unittest.TestCase):
    OAPEN = "library.oapen.org/oai/request"
    DOAB = "directory.doabooks.org/oai/request"

    def test_oapen_listrecords_yerel_suzgec(self):
        ist, tasima = _istemci([(self.OAPEN, _xml("oapen_listrecords.xml"))])
        sonuc = OapenDoabAdaptor().arama(Sorgu(q="microplastics", limit=10, ek={"oapen_kaynak": "oapen"}), ist)
        self.assertIsNone(sonuc.hata)
        self.assertEqual(len(tasima.cagrilar), 1)
        url = tasima.cagrilar[0]["url"]
        self.assertIn("verb=ListRecords", url)
        self.assertIn("metadataPrefix=oai_dc", url)
        self.assertNotIn("set=", url)
        self.assertEqual(len(sonuc.kayitlar), 1)  # yalnız microplastics kaydı; silinmiş + alakasız atlanır
        k = sonuc.kayitlar[0]
        self.assertEqual(k.baslik, "Microplastics in the marine environment")
        self.assertEqual(k.yil, 2023)
        self.assertEqual(k.tur, "book")
        self.assertEqual(k.dil, "en")
        self.assertEqual(k.yazarlar[0], "Yılmaz, Ayşe")
        self.assertEqual(k.dergi_yayinci, "Example University Press")
        self.assertEqual(k.dis_kimlikler.get("oapen"), "oai:library.oapen.org:20.500.12657/90001")
        self.assertEqual(k.url, "https://library.oapen.org/handle/20.500.12657/90001")
        self.assertEqual(k.lisans.get("spdx"), "CC-BY-4.0")
        self.assertIs(k.acik_erisim, True)
        self.assertEqual(k.kaynaklar, ["oapen_doab"])
        pdf = [f for f in k.dosyalar if f["bicim"] == "pdf"]
        self.assertEqual(len(pdf), 1)
        self.assertTrue(pdf[0]["url"].endswith("microplastics.pdf"))
        politika.siniflandir(k)
        self.assertEqual((k.kosul, k.hukuki_durum), ("acik", "acik_erisim"))

    def test_doab_set_ve_secim(self):
        ist, tasima = _istemci([(self.DOAB, _xml("doab_listrecords.xml"))])
        sonuc = OapenDoabAdaptor().arama(Sorgu(q="microplastics", limit=10, ek={"oapen_kaynak": "doab"}), ist)
        self.assertIsNone(sonuc.hata)
        self.assertEqual(len(tasima.cagrilar), 1)
        url = tasima.cagrilar[0]["url"]
        self.assertIn("directory.doabooks.org/oai/request", url)
        self.assertIn("metadataPrefix=oai_dc", url)
        # DOAB'da varsayılan set yok (set=doabooks canlıda "No matches" döndü); istenirse doab_set ile eklenir
        self.assertNotIn("set=", url)
        self.assertEqual(len(sonuc.kayitlar), 1)
        k = sonuc.kayitlar[0]
        self.assertEqual(k.baslik, "Microplastics and policy")
        self.assertEqual(k.dis_kimlikler.get("doab"), "oai:directory.doabooks.org:20.500.12854/70001")
        self.assertEqual(k.lisans.get("spdx"), "CC-BY-NC-4.0")
        politika.siniflandir(k)
        self.assertEqual((k.kosul, k.hukuki_durum), ("acik", "acik_erisim"))
        self.assertFalse(k.lisans["ticari_izni"])
        self.assertEqual([f["bicim"] for f in k.dosyalar], ["epub"])
        self.assertEqual(k.url, "https://directory.doabooks.org/handle/20.500.12854/70001")

    def test_ikisi_varsayilan_from_until_ve_maks_sayfa(self):
        # varsayılan "ikisi": iki kaynak sırayla; ilk kaynaktan 1 kayıt gelince ikinciye de gider (limit dolmadı)
        ist, tasima = _istemci([(self.OAPEN, _xml("oapen_listrecords.xml")), (self.DOAB, _xml("doab_listrecords.xml"))])
        sonuc = OapenDoabAdaptor().arama(Sorgu(q="microplastics", limit=10), ist)
        self.assertEqual(len(tasima.cagrilar), 2)
        self.assertEqual(len(sonuc.kayitlar), 2)
        # limit=1 → ilk kaynaktan sonra ikinciye gidilmez
        ist2, tasima2 = _istemci([(self.OAPEN, _xml("oapen_listrecords.xml")), (self.DOAB, _xml("doab_listrecords.xml"))])
        s2 = OapenDoabAdaptor().arama(Sorgu(q="microplastics", limit=1), ist2)
        self.assertEqual(len(tasima2.cagrilar), 1)
        self.assertEqual(len(s2.kayitlar), 1)
        # from/until parametreleri
        ist3, tasima3 = _istemci([(self.OAPEN, _xml("oapen_listrecords.xml"))])
        OapenDoabAdaptor().arama(Sorgu(q="microplastics", limit=5, ek={
            "oapen_kaynak": "oapen", "oapen_from": "2022-01-01", "oapen_until": "2024-12-31"}), ist3)
        u3 = tasima3.cagrilar[0]["url"]
        self.assertIn("from=2022-01-01", u3)
        self.assertIn("until=2024-12-31", u3)
        # isteğe bağlı set (doab_set) verilebilir
        ist4, tasima4 = _istemci([(self.DOAB, _xml("doab_listrecords.xml"))])
        OapenDoabAdaptor().arama(Sorgu(q="microplastics", limit=5, ek={"oapen_kaynak": "doab", "doab_set": "doabooks"}), ist4)
        self.assertIn("set=doabooks", tasima4.cagrilar[0]["url"])

    def test_resumption_token_ve_oai_hatasi(self):
        sayfa2 = (b'<?xml version="1.0"?><OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><ListRecords>'
                  b'<record><header><identifier>oai:x:2</identifier></header><metadata>'
                  b'<oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:dc="http://purl.org/dc/elements/1.1/">'
                  b'<dc:title>Microplastics second page book</dc:title><dc:date>2021</dc:date>'
                  b'<dc:rights>CC BY 4.0</dc:rights><dc:identifier>https://library.oapen.org/handle/20.500.12657/80001</dc:identifier>'
                  b'</oai_dc:dc></metadata></record></ListRecords></OAI-PMH>')

        def _rota(url, headers):
            if "resumptionToken" in url:
                return 200, {"content-type": "application/xml"}, sayfa2, url
            return 200, {"content-type": "application/xml"}, b'<?xml version="1.0"?><OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">' \
                b'<ListRecords><record><header><identifier>oai:x:1</identifier></header><metadata><oai_dc:dc ' \
                b'xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:dc="http://purl.org/dc/elements/1.1/">' \
                b'<dc:title>Oceanography handbook</dc:title></oai_dc:dc></metadata></record>' \
                b'<resumptionToken completeListSize="77">tok-2</resumptionToken></ListRecords></OAI-PMH>', url

        ist, tasima = _istemci([("library.oapen.org/oai/request", _rota)])
        s = OapenDoabAdaptor().arama(Sorgu(q="microplastics", limit=5, ek={"oapen_kaynak": "oapen", "oapen_maks_sayfa": 2}), ist)
        self.assertEqual(len(tasima.cagrilar), 2)
        self.assertIn("resumptionToken=tok-2", tasima.cagrilar[1]["url"])
        self.assertEqual([k.baslik for k in s.kayitlar], ["Microplastics second page book"])
        self.assertEqual(s.toplam, 77)
        # OAI-PMH error zarfı → hata
        hata_xml = (b'<?xml version="1.0"?><OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">'
                    b'<error code="badArgument">Illegal metadataPrefix</error></OAI-PMH>')
        ist2, _ = _istemci([("library.oapen.org/oai/request", (200, {"content-type": "application/xml"}, hata_xml))])
        r = _hepsi(OapenDoabAdaptor(), Sorgu(q="x", limit=5, ek={"oapen_kaynak": "oapen"}), ist2)
        self.assertFalse(r["tamam"])
        self.assertIn("OAI-PMH", r["hata"])


class KayitDefteriYeniTest(unittest.TestCase):
    def test_bes_yeni_adaptor_kayitli(self):
        for ad, sinif in (("wikisource", WikisourceAdaptor), ("figshare", FigshareAdaptor), ("dryad", DryadAdaptor),
                          ("osf", OsfAdaptor), ("oapen_doab", OapenDoabAdaptor)):
            self.assertIn(ad, adp.ADAPTORLER)
            self.assertIsInstance(adp.ADAPTORLER[ad], sinif)
            self.assertIn(ad, adp.VARSAYILAN_KAYNAKLAR)
            self.assertEqual(adp.ADAPTORLER[ad].oncelik, "P2")
            self.assertFalse(adp.ADAPTORLER[ad].ozel)
        for takma, hedef in (("ws", "wikisource"), ("oapen", "oapen_doab"), ("doab", "oapen_doab"),
                             ("oapen_doab", "oapen_doab"), ("osf", "osf"), ("dryad", "dryad"), ("figshare", "figshare")):
            self.assertEqual(adp.ALIASES.get(takma), hedef)

    def test_hepsini_ara_karisik_hata_izolasyonu(self):
        ist, _ = _istemci([("wikisource.org/w/api.php", _json("wikisource_search.json")),
                           ("api.figshare.com/v2/articles/search", (500, {}, b"boom"))])
        sonuc = adp.hepsini_ara(Sorgu(q="microplastics", limit=5),
                                [adp.ADAPTORLER["wikisource"], adp.ADAPTORLER["figshare"]], ist, isci=2)
        self.assertEqual([r["anahtar"] for r in sonuc], ["wikisource", "figshare"])
        self.assertTrue(sonuc[0]["tamam"])
        self.assertEqual(len(sonuc[0]["kayitlar"]), 2)
        self.assertFalse(sonuc[1]["tamam"])
        self.assertIn("500", sonuc[1]["hata"])


if __name__ == "__main__":
    unittest.main()

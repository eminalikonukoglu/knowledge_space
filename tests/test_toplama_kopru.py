# -*- coding: utf-8 -*-
"""Collecting ek kaynak köprüsü (toplama_kopru) testleri — ağ yok, sahte getir."""
import json
import os
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import toplama_kopru as kopru  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "kaynak_toplama"


def _icerik(ad):
    return (FIX / ad).read_text(encoding="utf-8")


@contextmanager
def _ortam_temiz(**ek):
    """Anahtar ortam değişkenlerini boşaltır + runtime/.env okumasını kapatır (testler makineden bağımsız)."""
    ortam = {d: "" for gerek in kopru._ANAHTAR_GEREKEN.values() for d in gerek}
    ortam["OPENALEX_API_KEY"] = ""
    ortam.update(ek)
    with mock.patch.dict(os.environ, ortam, clear=False), \
            mock.patch.object(kopru, "_env_deger", lambda ad: (os.environ.get(ad) or "").strip()):
        yield


class LisansHostTest(unittest.TestCase):
    def test_lisans_coz_toplamayla_uyumlu(self):
        # Plan L1–L14: CC BY-NC / SA → acik (L4); ND → belirsiz (L5); arXiv → acik (L6); SPDX açık lisanslar → acik
        self.assertEqual(kopru.lisans_coz("cc-by"), ("CC BY", "acik"))
        self.assertEqual(kopru.lisans_coz("CC BY 4.0"), ("CC BY", "acik"))
        self.assertEqual(kopru.lisans_coz("CC BY-SA 4.0"), ("CC BY-SA", "acik"))
        self.assertEqual(kopru.lisans_coz("cc-by-nc"), ("CC BY-NC", "acik"))
        self.assertEqual(kopru.lisans_coz("cc by-nc-nd"), ("CC BY-NC-ND", "belirsiz"))
        self.assertEqual(kopru.lisans_coz("CC BY-ND 4.0"), ("CC BY-ND", "belirsiz"))
        self.assertEqual(kopru.lisans_coz("http://arxiv.org/licenses/nonexclusive-distrib/1.0/"),
                         ("arXiv non-exclusive license", "acik"))
        self.assertEqual(kopru.lisans_coz("MIT"), ("MIT", "acik"))
        self.assertEqual(kopru.lisans_coz("Apache-2.0"), ("Apache-2.0", "acik"))
        self.assertEqual(kopru.lisans_coz("https://creativecommons.org/publicdomain/zero/1.0/"), ("Kamu malı", "acik"))
        self.assertEqual(kopru.lisans_coz("Kamu malı (ABD)"), ("Kamu malı", "acik"))
        self.assertEqual(kopru.lisans_coz(None), ("Belirsiz", "belirsiz"))
        self.assertEqual(kopru.lisans_coz("All rights reserved"), ("Belirsiz", "belirsiz"))

    def test_host_guvenli_mi_kara_liste_ve_ozel(self):
        self.assertFalse(kopru.host_guvenli_mi("libgen.bz"))
        self.assertFalse(kopru.host_guvenli_mi("sci-hub.ist"))
        self.assertFalse(kopru.host_guvenli_mi("welib.gl"))
        self.assertFalse(kopru.host_guvenli_mi("127.0.0.1"))
        self.assertFalse(kopru.host_guvenli_mi("localhost"))
        self.assertFalse(kopru.host_guvenli_mi("foo.localhost"))
        self.assertFalse(kopru.host_guvenli_mi(""))
        self.assertFalse(kopru.host_guvenli_mi("example.invalid"))
        self.assertFalse(kopru.host_guvenli_mi("http://example.org"))
        # DNS çözümü olmadan genel host kabulü (testte ağ gerekmesin diye ayrı testte mock'lanır)
        self.assertIsInstance(kopru.host_guvenli_mi("example.invalid"), bool)

    def test_aday_semasi(self):
        a = kopru.aday_uret("DOAJ", "https://example.org/x.pdf", "<b>Başlık</b> & metin", "A; B", 2024, "CC BY", "acik",
                            "https://doi.org/10.1/x", "Özet", ["Example.ORG", "example.org"])
        for k in ("id", "eser", "yazar", "yil", "site", "url", "sayfa_url", "lisans", "kullanim", "ozet", "durum", "not"):
            self.assertIn(k, a)
        self.assertEqual(a["eser"], "Başlık & metin")
        self.assertEqual(a["izinli_hostlar"], ["example.org"])
        self.assertEqual(len(a["id"]), 12)
        self.assertEqual(a["durum"], "aday")


class DoajTest(unittest.TestCase):
    def test_ara_doaj_pdf_adaylari(self):
        cagrilar = []

        def getir(url):
            cagrilar.append(url)
            return _icerik("doaj_search.json")
        with mock.patch.object(kopru, "host_guvenli_mi", lambda h: h == "example.org"):
            adaylar = list(kopru.ara_doaj("microplastics", getir))
        # fixture: ilk kayıtta yalnız HTML link (PDF yok) → atlanır; ikincide PDF var (lisanssız)
        self.assertEqual(len(adaylar), 1)
        a = adaylar[0]
        self.assertEqual(a["site"], "DOAJ")
        self.assertEqual(a["url"], "https://example.org/pdf/1006.pdf")
        self.assertEqual(a["izinli_hostlar"], ["example.org"])
        self.assertEqual(a["kullanim"], "belirsiz")
        self.assertEqual(a["yil"], 2024)
        self.assertIn("microplastic", a["eser"].lower())
        self.assertIn("doaj.org/api/search/articles/", cagrilar[0])

    def test_ara_doaj_guvensiz_host_atlanir(self):
        with mock.patch.object(kopru, "host_guvenli_mi", lambda h: False):
            adaylar = list(kopru.ara_doaj("microplastics", lambda u: _icerik("doaj_search.json")))
        self.assertEqual(adaylar, [])

    def test_ara_doaj_bozuk_yanit_coktmez(self):
        with mock.patch.object(kopru, "host_guvenli_mi", lambda h: True):
            self.assertEqual(list(kopru.ara_doaj("x", lambda u: "bu json degil")), [])

    def test_lisansli_doaj_kaydi_acik(self):
        # İlk kayıttaki HTML linki PDF'e çevirip lisansın "acik" eşlendiğini doğrula
        veri = json.loads(_icerik("doaj_search.json"))
        veri["results"][0]["bibjson"]["link"] = [
            {"type": "fulltext", "url": "https://example.org/pdf/1001.pdf", "content_type": "application/pdf"}]
        with mock.patch.object(kopru, "host_guvenli_mi", lambda h: True):
            adaylar = list(kopru.ara_doaj("microplastics", lambda u: json.dumps(veri)))
        self.assertEqual(len(adaylar), 2)
        ilk = [a for a in adaylar if a["url"].endswith("1001.pdf")][0]
        self.assertEqual((ilk["lisans"], ilk["kullanim"]), ("CC BY", "acik"))
        self.assertEqual(ilk["sayfa_url"], "https://doi.org/10.1000/kovan.2022.001")


class OpenAlexTest(unittest.TestCase):
    def test_anahtarsiz_calismaz(self):
        with mock.patch.dict(os.environ, {"OPENALEX_API_KEY": ""}, clear=False):
            cagri = []
            self.assertEqual(list(kopru.ara_openalex("x", lambda u: cagri.append(u) or "{}")), [])
            self.assertEqual(cagri, [])

    def test_anahtarli_oa_pdf_adaylari(self):
        cagrilar = []

        def getir(url):
            cagrilar.append(url)
            return _icerik("openalex_works.json")
        with mock.patch.dict(os.environ, {"OPENALEX_API_KEY": "GIZLI123", "ILETISIM_EPOSTASI": ""}, clear=False), \
                mock.patch.object(kopru, "host_guvenli_mi", lambda h: True):
            adaylar = list(kopru.ara_openalex("microplastics", getir))
        self.assertEqual(len(adaylar), 2)  # W1001 + W1003; W1002 kapalı → atlanır
        w1 = [a for a in adaylar if "W1001" in a["url"]][0]
        self.assertEqual(w1["url"], "https://content.openalex.org/works/W1001.pdf")
        self.assertEqual(w1["izinli_hostlar"], ["content.openalex.org"])
        self.assertEqual((w1["lisans"], w1["kullanim"]), ("CC BY", "acik"))
        self.assertEqual(w1["sayfa_url"], "https://doi.org/10.1000/kovan.2022.001")
        self.assertEqual(w1["yil"], 2022)
        self.assertIn("Ayşe Yılmaz", w1["yazar"])
        w3 = [a for a in adaylar if "1003" in a["url"]][0]
        self.assertEqual(w3["url"], "https://repository.example.org/bitstream/1003.pdf")
        self.assertEqual((w3["lisans"], w3["kullanim"]), ("CC BY-NC", "acik"))
        self.assertEqual(w3["izinli_hostlar"], ["repository.example.org"])
        # istek URL'si anahtarı taşır; aday URL'lerinde anahtar YOKTUR
        self.assertIn("api_key=GIZLI123", cagrilar[0])
        self.assertIn("is_oa%3Atrue", cagrilar[0])
        for a in adaylar:
            self.assertNotIn("GIZLI123", a["url"])
            self.assertNotIn("api_key", a["url"])
            self.assertEqual(a["site"], "OpenAlex")

    def test_guvensiz_hedef_atlanir(self):
        with mock.patch.dict(os.environ, {"OPENALEX_API_KEY": "k"}, clear=False), \
                mock.patch.object(kopru, "host_guvenli_mi", lambda h: False):
            # content.openalex.org sabit izinli; diğer hostlar guvensiz → W1001 yine de aday olur
            adaylar = list(kopru.ara_openalex("x", lambda u: _icerik("openalex_works.json")))
        self.assertEqual([a["url"] for a in adaylar], ["https://content.openalex.org/works/W1001.pdf"])


class HuggingFaceTest(unittest.TestCase):
    @staticmethod
    def _veri():
        return json.dumps([
            {"paper": {"id": "2301.07969", "title": "Fast Inference in Denoising Diffusion Models",
                       "summary": "Denoising diffusion models...", "publishedAt": "2023-01-19T09:48:07.000Z",
                       "authors": [{"name": "Diego Valsesia"}, {"name": "Giulia Fracastoro"}]}},
            {"paper": {"id": "not-an-arxiv-id", "title": "Atlanmalı"}},
            {"paper": {"id": "2401.07049", "title": ""}},
            "bozuk kayıt",
        ], ensure_ascii=False)

    def test_ara_huggingface_adaylari(self):
        cagrilar = []

        def getir(url):
            cagrilar.append(url)
            return self._veri()
        adaylar = list(kopru.ara_huggingface("denoising diffusion models", getir))
        self.assertEqual(len(cagrilar), 1)
        self.assertIn("huggingface.co/api/papers/search", cagrilar[0])
        self.assertIn("denoising%20diffusion%20models", cagrilar[0])
        self.assertEqual(len(adaylar), 1)
        a = adaylar[0]
        self.assertEqual(a["site"], "HuggingFace")
        self.assertEqual(a["url"], "https://arxiv.org/pdf/2301.07969")      # PDF arxiv.org'dan iner
        self.assertEqual(a["sayfa_url"], "https://huggingface.co/papers/2301.07969")
        self.assertEqual(a["izinli_hostlar"], ["arxiv.org"])
        self.assertEqual((a["lisans"], a["kullanim"]), ("Belirsiz", "belirsiz"))
        self.assertEqual(a["yil"], 2023)
        self.assertEqual(a["yazar"], "Diego Valsesia; Giulia Fracastoro")
        self.assertIn("Denoising diffusion", a["ozet"])
        self.assertEqual(a["durum"], "aday")
        self.assertEqual(len(a["id"]), 12)

    def test_ara_huggingface_bozuk_yanit(self):
        self.assertEqual(list(kopru.ara_huggingface("x", lambda u: "json değil")), [])
        self.assertEqual(list(kopru.ara_huggingface("x", lambda u: json.dumps({"hata": 1}))), [])


class KaynakListesiTest(unittest.TestCase):
    @staticmethod
    def _registry():
        try:
            from kaynak_toplama.adaptorler import ADAPTORLER
            return dict(ADAPTORLER)
        except Exception:
            return None

    def test_kaynaklar_anahtarsiz(self):
        with _ortam_temiz():
            k = kopru.kaynaklar()
        adlar = [x[0] for x in k]
        # Sıra: DOAJ, HuggingFace, dinamik adaptör listesi (registry sırası); anahtarsız OpenAlex yok
        self.assertEqual(adlar[:2], ["DOAJ", "HuggingFace"])
        self.assertNotIn("OpenAlex", adlar)
        for site in ("CORE", "Semantic Scholar", "Google Books"):
            self.assertNotIn(site, adlar)
        self.assertEqual(len(k[0]), 5)
        self.assertIs(k[0][2], kopru.ara_doaj)
        self.assertIsInstance(k[0][3], tuple)
        self.assertIs(k[1][2], kopru.ara_huggingface)
        self.assertEqual(len(k[1]), 5)
        reg = self._registry()
        if reg is not None:
            beklenen = [str(getattr(a, "ad_tr", "") or ad) for ad, a in reg.items()
                        if ad not in kopru._KOPRU_DISI and not kopru._ANAHTAR_GEREKEN.get(ad)]
            self.assertEqual(adlar[2:], ["PubMed", "OSF", "Figshare", "DataCite", "Open Library"] + beklenen)
        for demet in k:
            self.assertEqual(len(demet), 5)
            self.assertTrue(callable(demet[2]), demet[0])
            self.assertIsInstance(demet[3], tuple)
            self.assertIsInstance(demet[4], float)

    def test_kaynaklar_anahtarli(self):
        with _ortam_temiz(OPENALEX_API_KEY="k"):
            k = kopru.kaynaklar()
        adlar = [x[0] for x in k]
        self.assertEqual(adlar[:2], ["DOAJ", "HuggingFace"])
        self.assertEqual(adlar[-1], "OpenAlex")
        oa = k[-1]
        self.assertIn("content.openalex.org", oa[3])
        self.assertIs(oa[2], kopru.ara_openalex)
        # anahtar gerektiren adaptörler yalnız ilgili anahtar verilince eklenir
        with _ortam_temiz(CORE_API_KEY="c", S2_API_KEY="s", GOOGLE_BOOKS_API_KEY="g"):
            adlar2 = [x[0] for x in kopru.kaynaklar()]
        for site in ("CORE", "Semantic Scholar", "Google Books"):
            self.assertIn(site, adlar2)
        # SEMANTIC_SCHOLAR_API_KEY ile de Semantic Scholar eklenir
        with _ortam_temiz(SEMANTIC_SCHOLAR_API_KEY="s"):
            self.assertIn("Semantic Scholar", [x[0] for x in kopru.kaynaklar()])

    def test_panel_kaynaklari_cli_adaptorlerini_kapsar(self):
        """S-4 sözleşmesi: panel kaynak adları ⊇ CLI ADAPTORLER − {openalex, biorxiv, hathitrust}."""
        reg = self._registry()
        if reg is None:
            self.skipTest("kaynak_toplama.adaptorler erişilemiyor")
        with _ortam_temiz(CORE_API_KEY="c", S2_API_KEY="s", GOOGLE_BOOKS_API_KEY="g"):
            adlar = [x[0] for x in kopru.kaynaklar()]
        panel = set(adlar)
        self.assertEqual(len(adlar), len(panel), "kaynak adları tekrarlanmamalı")
        ozel = {"openalex", "biorxiv", "hathitrust"}
        beklenen = {str(getattr(reg[ad], "ad_tr", "") or ad) for ad in reg if ad not in ozel}
        self.assertTrue(beklenen <= panel, f"panelde eksik: {sorted(beklenen - panel)}")
        # özel adaptörler dinamik listede yer almaz (panelde OpenAlex yalnız anahtarlı özel köprüyle gelir)
        self.assertNotIn("bioRxiv / medRxiv", panel)
        self.assertNotIn("HathiTrust", panel)


class GetirIstemciTest(unittest.TestCase):
    def test_json_metin_ve_ayarlar(self):
        ist = kopru._GetirIstemci(lambda u: '{"a": 1}' if u.endswith("/j") else "<x/>")
        self.assertEqual(ist.json("https://example.org/j", timeout=5, deneme=2), {"a": 1})
        self.assertEqual(ist.metin("https://example.org/m", headers={"Accept": "x"}), "<x/>")
        ist._uyku(0)
        self.assertIsInstance(ist.ayarlar.eposta_etkin(), str)


class AdaptorKoprusuTest(unittest.TestCase):
    """CLI kaynak adaptörlerinin Collecting'e genel köprüsü (Crossref, Europe PMC, DataCite, Gutendex)."""

    def _adaylar(self, site, fixture):
        kaynak = [x for x in kopru.kaynaklar() if x[0] == site][0]
        with mock.patch.object(kopru, "host_guvenli_mi", lambda h: True):
            return list(kaynak[2]("microplastics", lambda u: _icerik(fixture)))

    def test_crossref_acik_lisansli_pdf_adayi(self):
        adaylar = self._adaylar("Crossref", "crossref_works.json")
        self.assertEqual(len(adaylar), 1)
        a = adaylar[0]
        self.assertEqual(a["url"], "https://example.org/pdf/1001.pdf")
        self.assertEqual((a["lisans"], a["kullanim"]), ("CC BY", "acik"))
        self.assertEqual(a["izinli_hostlar"], ["example.org"])
        self.assertEqual(a["sayfa_url"], "https://doi.org/10.1000/kovan.2022.001")
        self.assertEqual(a["site"], "Crossref")

    def test_europepmc_oa_pdf_adayi(self):
        adaylar = self._adaylar("Europe PMC", "europepmc_search.json")
        self.assertEqual(len(adaylar), 1)
        a = adaylar[0]
        self.assertEqual(a["url"], "https://europepmc.org/articles/PMC9000001?pdf=render")
        self.assertEqual((a["lisans"], a["kullanim"]), ("CC BY", "acik"))
        self.assertEqual(a["izinli_hostlar"], ["europepmc.org"])

    def test_datacite_cc0_pdf_adayi(self):
        from kaynak_toplama.adaptorler.datacite import DataCiteAdaptor
        adaylar = list(kopru.adaptor_arama(DataCiteAdaptor, "DataCite")("x", lambda u: _icerik("datacite_dois.json")))
        self.assertEqual(len(adaylar), 1)
        a = adaylar[0]
        self.assertEqual(a["url"], "https://example.org/datasets/6001/data.pdf")
        self.assertEqual((a["lisans"], a["kullanim"]), ("Kamu malı", "acik"))

    def test_gutendex_kamu_mali_metin_epub(self):
        # Köprü kaynak adı adaptörün ad_tr'sidir (GutendexAdaptor.ad_tr = "Gutendex / Gutenberg").
        adaylar = self._adaylar("Gutendex / Gutenberg", "gutendex_books.json")
        self.assertEqual(len(adaylar), 2)
        self.assertEqual(adaylar[0]["url"], "https://www.gutenberg.org/ebooks/11.epub.images")
        self.assertEqual(adaylar[0]["kullanim"], "acik")
        self.assertEqual(adaylar[1]["url"], "https://www.gutenberg.org/files/12/12.txt")

    def test_guvensiz_host_ve_bozuk_yanit_aday_uretmez(self):
        kaynak = [x for x in kopru.kaynaklar() if x[0] == "Crossref"][0]
        with mock.patch.object(kopru, "host_guvenli_mi", lambda h: False):
            self.assertEqual(list(kaynak[2]("x", lambda u: _icerik("crossref_works.json"))), [])

        def patla(_u):
            raise RuntimeError("ağ yok")
        self.assertEqual(list(kaynak[2]("x", patla)), [])


if __name__ == "__main__":
    unittest.main()

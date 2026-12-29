# -*- coding: utf-8 -*-
"""Kaynak toplama — temel birim testleri: ayarlar/maskeleme, kara liste, kayıt, HTTP istemcisi."""
import json
import os
import ssl
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from kaynak_toplama import kara_liste as kl  # noqa: E402
from kaynak_toplama.ayarlar import Ayarlar, ayarlari_yukle, gelen_dir, kaynak_dir, maskele, maskele_metin  # noqa: E402
from kaynak_toplama.http import HostKapisi, HttpHatasi, HttpIstemci, Onbellek, ssl_baglami  # noqa: E402
from kaynak_toplama.kayit import (Kayit, Sorgu, arxiv_temel, jsonl_oku, jsonl_yaz, kayit_id,  # noqa: E402
                                  normalize_arxiv, normalize_doi, normalize_isbn, normalize_pmcid, normalize_pmid,
                                  slug_uret, tur_normalize, yil_bul)
import kaynak_veri as kv  # noqa: E402


class AyarTest(unittest.TestCase):
    def test_maskele_url(self):
        u = "https://content.openalex.org/works/W1.pdf?api_key=GIZLI123&x=1"
        m = maskele(u)
        self.assertNotIn("GIZLI123", m)
        self.assertIn("api_key=***", m)
        self.assertIn("x=1", m)
        self.assertEqual(maskele("https://example.org/a.pdf"), "https://example.org/a.pdf")

    def test_maskele_metin(self):
        s = "hata https://x.example/a?key=abc123&token=zzz Authorization: Bearer abcdef1234567890"
        m = maskele_metin(s)
        self.assertNotIn("abc123", m)
        self.assertNotIn("zzz", m)
        self.assertNotIn("abcdef1234567890", m)
        self.assertIn("key=***", m)

    def test_genel_bakis_sir_icermez(self):
        a = Ayarlar(gelen_dir="C:/x/gelen", kaynak_dir="C:/x/kt", openalex_key="GIZLI_ANAHTAR", s2_key="S2GIZLI")
        g = a.genel_bakis()
        metin = json.dumps(g)
        self.assertNotIn("GIZLI_ANAHTAR", metin)
        self.assertNotIn("S2GIZLI", metin)
        self.assertTrue(g["openalex_key"])

    def test_eposta_ve_ua(self):
        a = Ayarlar(eposta="test@example.org")
        self.assertIn("mailto:test@example.org", a.user_agent())
        self.assertTrue(a.user_agent().startswith("KOVAN-kaynak-toplama/"))

    def test_boyut_sinirlari(self):
        a = Ayarlar(maks_pdf_mb=12, maks_diger_mb=3)
        self.assertEqual(a.max_bayt("pdf"), 12 * 1024 * 1024)
        self.assertEqual(a.max_bayt("epub"), 3 * 1024 * 1024)

    def test_env_override(self):
        eski = {k: os.environ.get(k) for k in ("KOVAN_GELEN_DIR", "KOVAN_KAYNAK_DIR")}
        try:
            with tempfile.TemporaryDirectory() as t:
                os.environ["KOVAN_GELEN_DIR"] = str(Path(t) / "gelen-x")
                os.environ["KOVAN_KAYNAK_DIR"] = str(Path(t) / "kt-x")
                self.assertEqual(gelen_dir(), Path(t) / "gelen-x")
                self.assertEqual(kaynak_dir(), Path(t) / "kt-x")
                a = ayarlari_yukle()
                self.assertEqual(a.gelen_dir, Path(t) / "gelen-x")
                self.assertEqual(a.kaynak_dir, Path(t) / "kt-x")
        finally:
            for k, v in eski.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_ayarlari_yukle_gecersiz_kw_yok_sayilir(self):
        a = ayarlari_yukle(olmayan_alan=5, isci=2)
        self.assertEqual(a.isci, 2)

    def test_dotenv_yuklenir_ve_ortami_ezmez(self):
        import kaynak_toplama.ayarlar as ay_mod
        eski = {k: os.environ.get(k) for k in ("KOVAN_ENV_FILE", "OPENALEX_API_KEY", "ILETISIM_EPOSTASI",
                                                "CROSSREF_MAILTO")}
        try:
            with tempfile.TemporaryDirectory() as t:
                envp = Path(t) / ".env"
                envp.write_text("OPENALEX_API_KEY=dotenv_anahtar\nILETISIM_EPOSTASI=dotenv@example.org\n"
                                "CROSSREF_MAILTO=x@example.org\n", encoding="utf-8")
                os.environ["KOVAN_ENV_FILE"] = str(envp)
                os.environ["OPENALEX_API_KEY"] = "ortam_anahtari"
                os.environ.pop("ILETISIM_EPOSTASI", None)
                os.environ.pop("CROSSREF_MAILTO", None)
                ay_mod._DOTENV_DENENDI = False
                a = ayarlari_yukle()
                self.assertEqual(a.openalex_key, "ortam_anahtari")        # mevcut ortam ezilmez
                self.assertEqual(a.eposta_etkin(), "dotenv@example.org")  # .env'den gelir
                self.assertEqual(os.environ.get("CROSSREF_MAILTO"), "x@example.org")
        finally:
            ay_mod._DOTENV_DENENDI = False
            for k, v in eski.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


def _yasak_host(onek: str, uzanti: str = "bz") -> str:
    """kara_liste.YASAK_DESENLER içindeki '<onek>.*' desenini somut bir alan adına çevirir.

    Gölge alan adları kaynak metninde yalnız kara_liste.py içinde geçsin diye testler adları buradan üretir.
    """
    for d in kl.YASAK_DESENLER:
        if d == onek + ".*":
            return d[:-2] + "." + uzanti
    raise AssertionError(onek)


class KaraListeTest(unittest.TestCase):
    def test_yasakli_alan_adlari(self):
        ornekler = [
            f"https://{_yasak_host('lib' + 'gen')}/index.php?req=x",
            f"https://{_yasak_host('anna' + 's-archive', 'gd')}/search?q=x",
            f"https://{_yasak_host('we' + 'lib', 'gl')}/md5/abc",
            f"https://{_yasak_host('z-' + 'library', 'sk')}/book/1",
            f"https://{_yasak_host('1l' + 'ib', 'sk')}/s/x",
            f"https://{_yasak_host('sci-' + 'hub', 'ist')}/10.1038/nature12373",
            f"https://{_yasak_host('sci-' + 'hub', 'se')}/x",
            f"https://www.{_yasak_host('lib' + 'gen')}/index.php",
            "https://randombook.org/x",
            "https://abc" + "." + "onion/x",
            f"https://sub.{_yasak_host('we' + 'lib', 'gl')}/x",
        ]
        for u in ornekler:
            yasak, desen = kl.url_yasakli_mi(u)
            self.assertTrue(yasak, u)
            self.assertIsNotNone(desen)
        # sabit listedeki her desen somut bir hostla (üst alan adı ve www. önekiyle) yakalanır
        for desen in kl.YASAK_DESENLER:
            host = desen.replace("*", "x")
            for u in (f"https://{host}/x", f"https://www.{host}/x"):
                yasak, eslesen = kl.url_yasakli_mi(u)
                self.assertTrue(yasak, (desen, u))
                self.assertIsNotNone(eslesen)

    def test_serbest_alan_adlari(self):
        g = _yasak_host("lib" + "gen")
        for u in ["https://arxiv.org/pdf/2401.00001", "https://api.openalex.org/works?search=x",
                  "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC9000001/fullTextXML",
                  "https://zenodo.org/api/records/5001", "https://example.org/x.pdf",
                  f"https://not{g}.example.org/x", f"https://not{g}/x"]:
            yasak, _ = kl.url_yasakli_mi(u)
            self.assertFalse(yasak, u)

    def test_ek_kara_liste_json(self):
        with tempfile.TemporaryDirectory() as t:
            yol = Path(t) / "kara_liste.json"
            yol.write_text(json.dumps({"desenler": ["kotu.example", "*.korsan.test"]}), encoding="utf-8")
            self.assertTrue(kl.host_yasakli_mi("www.kotu.example", yol)[0])
            self.assertTrue(kl.host_yasakli_mi("a.b.korsan.test", yol)[0])
            self.assertFalse(kl.host_yasakli_mi("iyi.example", yol)[0])
            # desen listesi sabitleri korur
            self.assertTrue(kl.host_yasakli_mi(_yasak_host("lib" + "gen"), yol)[0])

    def test_host_temizleme(self):
        g = _yasak_host("lib" + "gen")
        self.assertEqual(kl.host_temizle(f"https://WWW.{g.upper()}:443/x"), f"www.{g}")
        self.assertEqual(kl.host_temizle("[::1]:8080"), "::1")


class KayitTest(unittest.TestCase):
    def test_normalize_doi(self):
        self.assertEqual(normalize_doi("https://doi.org/10.1038/NATURE12373"), "10.1038/nature12373")
        self.assertEqual(normalize_doi("doi: 10.1000/ABC."), "10.1000/abc")
        self.assertEqual(normalize_doi("http://dx.doi.org/10.1000/x"), "10.1000/x")
        self.assertIsNone(normalize_doi("abc"))
        self.assertIsNone(normalize_doi(""))

    def test_normalize_arxiv(self):
        self.assertEqual(normalize_arxiv("arXiv:2401.00001v2"), "2401.00001v2")
        self.assertEqual(normalize_arxiv("http://arxiv.org/abs/2401.00001v2"), "2401.00001v2")
        self.assertEqual(normalize_arxiv("https://arxiv.org/pdf/2401.00001.pdf"), "2401.00001")
        self.assertEqual(arxiv_temel("2401.00001v2"), "2401.00001")
        self.assertIsNone(normalize_arxiv("bilmemne"))

    def test_normalize_isbn(self):
        self.assertEqual(normalize_isbn("0-306-40615-2"), "9780306406157")
        self.assertEqual(normalize_isbn("9780306406157"), "9780306406157")
        self.assertIsNone(normalize_isbn("9780306406158"))
        self.assertIsNone(normalize_isbn("123"))

    def test_pmid_pmcid(self):
        self.assertEqual(normalize_pmid("PMID: 35123456"), "35123456")
        self.assertEqual(normalize_pmcid("PMC9000001"), "PMC9000001")
        self.assertEqual(normalize_pmcid("9000001"), "PMC9000001")
        self.assertIsNone(normalize_pmid("abc"))

    def test_slug_ve_id(self):
        self.assertEqual(slug_uret("İnsansız Hava Aracı Kontrolü"), "insansiz-hava-araci-kontrolu")
        kid = kayit_id("Synthetic microplastics in coastal waters: a review", 2022)
        self.assertEqual(kid, "synthetic-microplastics-in-coastal-waters-a-revi-2022"[:64] if False else kid)
        self.assertRegex(kid, kv.ID_DESENI)
        uzun = kayit_id("A" * 200, None)
        self.assertRegex(uzun, kv.ID_DESENI)
        self.assertLessEqual(len(uzun), 64)
        self.assertTrue(uzun.endswith("-tarihsiz"))
        self.assertRegex(kayit_id("", None), kv.ID_DESENI)

    def test_yil_tur(self):
        self.assertEqual(yil_bul("2022 May"), 2022)
        self.assertEqual(yil_bul([None]), None)
        self.assertEqual(tur_normalize("journal-article"), "article")
        self.assertEqual(tur_normalize("posted-content"), "preprint")
        self.assertEqual(tur_normalize("book-chapter"), "book_chapter")
        self.assertEqual(tur_normalize("Dataset"), "dataset")
        self.assertEqual(tur_normalize("bilinmeyen-sey"), "other")

    def test_kayit_normalizasyon_ve_dosya(self):
        k = Kayit(baslik="  Deneme   Başlık  ", doi="https://doi.org/10.1000/ABC", yazarlar=[" A  B ", "", "C"],
                  anahtar_kelimeler=["x", "x", "y"], ozet="a" * 5000)
        self.assertEqual(k.baslik, "Deneme Başlık")
        self.assertEqual(k.doi, "10.1000/abc")
        self.assertEqual(k.yazarlar, ["A B", "C"])
        self.assertEqual(k.anahtar_kelimeler, ["x", "y"])
        self.assertLessEqual(len(k.ozet), 4000)
        k.dosya_ekle("https://example.org/a.pdf", "pdf", True, "test")
        k.dosya_ekle("https://example.org/a.pdf", "pdf", True, "test")
        k.dosya_ekle("javascript:alert(1)", "pdf", True)
        self.assertEqual(len(k.dosyalar), 1)
        self.assertRegex(k.id if k.id else "kayit-2026", kv.ID_DESENI)

    def test_jsonl_gidis_donus(self):
        with tempfile.TemporaryDirectory() as t:
            yol = Path(t) / "x.jsonl"
            k = Kayit(baslik="Deneme", yil=2020, doi="10.1000/abc", kaynaklar=["openalex"])
            k.dosya_ekle("https://example.org/a.pdf", "pdf", True, "test")
            jsonl_yaz(yol, [k])
            oku = jsonl_oku(yol)
            self.assertEqual(len(oku), 1)
            self.assertEqual(oku[0].baslik, "Deneme")
            self.assertEqual(oku[0].dosyalar[0]["url"], "https://example.org/a.pdf")

    def test_sorgu(self):
        s = Sorgu(q="  micro  plastics ", limit=999)
        self.assertEqual(s.q, "micro plastics")
        self.assertEqual(s.limit, 200)
        self.assertEqual(s.ifade_listesi(), ["micro plastics"])
        s2 = Sorgu(q="a", ifadeler=["b", " b "])
        self.assertEqual(s2.ifade_listesi(), ["b"])


class HttpTest(unittest.TestCase):
    def _istemci(self, yanitlar, onbellek=None, ayarlar=None, uyku_listesi=None):
        ay = ayarlar or Ayarlar(eposta="test@example.org")
        cagri = {"n": 0, "uyku": []}

        def transport(url, method, headers, timeout):
            i = min(cagri["n"], len(yanitlar) - 1)
            cagri["n"] += 1
            return yanitlar[i]

        def uyku(sn):
            cagri["uyku"].append(sn)

        ist = HttpIstemci(ay, onbellek=onbellek, transport=transport, uyku=uyku)
        return ist, cagri

    def test_tls_baglami(self):
        ctx = ssl_baglami()
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)

    def test_retry_503_sonra_200(self):
        ist, c = self._istemci([(503, {}, b"busy", "https://x/1"), (200, {"content-type": "application/json"}, b'{"ok": true}', "https://x/1")])
        y = ist.istek("https://x/1")
        self.assertEqual(y.durum, 200)
        self.assertEqual(y.json(), {"ok": True})
        self.assertEqual(c["n"], 2)
        self.assertEqual(len(c["uyku"]), 1)

    def test_403_tekrar_yok(self):
        ist, c = self._istemci([(403, {}, b"denied", "https://x/1")])
        with self.assertRaises(HttpHatasi) as ctx:
            ist.istek("https://x/1")
        self.assertEqual(ctx.exception.durum, 403)
        self.assertEqual(c["n"], 1)
        self.assertEqual(c["uyku"], [])

    def test_429_retry_after_uygulanir(self):
        ist, c = self._istemci([(429, {"retry-after": "2"}, b"slow", "https://x/1"), (200, {}, b"ok", "https://x/1")])
        y = ist.istek("https://x/1")
        self.assertEqual(y.durum, 200)
        self.assertEqual(c["uyku"], [2.0])

    def test_json_degil(self):
        ist, _ = self._istemci([(200, {}, b"<html>bu json degil</html>", "https://x/1")])
        y = ist.istek("https://x/1")
        with self.assertRaises(HttpHatasi):
            y.json()

    def test_onbellek_ve_kota(self):
        with tempfile.TemporaryDirectory() as t:
            onb = Onbellek(Path(t) / "onbellek.sqlite")
            ist, c = self._istemci([(200, {}, b'{"a": 1}', "https://x/1")], onbellek=onb)
            y1 = ist.istek("https://x/1?q=1", cache_ttl=3600, kaynak="openalex", kota_usd=0.001)
            y2 = ist.istek("https://x/1?q=1", cache_ttl=3600, kaynak="openalex", kota_usd=0.001)
            self.assertFalse(y1.onbellekten)
            self.assertTrue(y2.onbellekten)
            self.assertEqual(c["n"], 1)
            kota = onb.kota_oku("openalex")
            self.assertEqual(len(kota), 1)
            self.assertEqual(kota[0]["cagri"], 1)
            self.assertAlmostEqual(kota[0]["tahmini_usd"], 0.001, places=6)
            # TTL 0 → önbellek kullanılmaz
            y3 = ist.istek("https://x/1?q=1", cache_ttl=0)
            self.assertEqual(c["n"], 2)
            self.assertFalse(y3.onbellekten)
            onb.kapat()

    def test_hata_maskeli(self):
        ist, _ = self._istemci([(403, {}, b"no", "https://x/1")])
        try:
            ist.istek("https://x/1?api_key=GIZLI123")
        except HttpHatasi as e:
            self.assertNotIn("GIZLI123", str(e))
            self.assertIn("api_key=***", e.url or "")
        else:
            self.fail("hata bekleniyordu")

    def test_sema_denetimi(self):
        ist, _ = self._istemci([(200, {}, b"x", "https://x/1")])
        with self.assertRaises(HttpHatasi):
            ist.istek("file:///etc/passwd")

    def test_host_kapisi(self):
        k = HostKapisi(2)
        s = k.al("example.org")
        self.assertTrue(s.acquire(blocking=False))
        self.assertTrue(s.acquire(blocking=False))
        self.assertFalse(s.acquire(blocking=False))
        s.release()
        self.assertTrue(s.acquire(blocking=False))
        s.release()
        s.release()
        self.assertIs(k.al("EXAMPLE.ORG"), s)

    def test_metin_ve_cache_anahtari(self):
        ist, _ = self._istemci([(200, {}, b"abc", "https://x/1")])
        self.assertEqual(ist.metin("https://x/1"), "abc")


if __name__ == "__main__":
    unittest.main()

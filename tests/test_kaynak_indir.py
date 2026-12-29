# -*- coding: utf-8 -*-
"""İndirme ve gelen/ teslim testleri — yerel HTTP sunucusu, ağ yok, uyku yok."""
import hashlib
import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from kaynak_toplama import indir as indir_mod  # noqa: E402
from kaynak_toplama import kara_liste as kl  # noqa: E402
from kaynak_toplama import politika  # noqa: E402
from kaynak_toplama.ayarlar import Ayarlar  # noqa: E402
from kaynak_toplama.indir import GuvenliIndirici, sha256_dosya, url_guvenli  # noqa: E402
from kaynak_toplama.kayit import Kayit  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "kaynak_toplama"


def _yasak_host(onek: str, uzanti: str = "bz") -> str:
    """kara_liste.YASAK_DESENLER içindeki '<onek>.*' desenini somut bir alan adına çevirir."""
    for d in kl.YASAK_DESENLER:
        if d == onek + ".*":
            return d[:-2] + "." + uzanti
    raise AssertionError(onek)


def _pdf(yol: Path, metin: str, ek: str = "") -> None:
    """Tek sayfalık, metni okunabilen küçük PDF; ek= farklı bayt (SHA) üretmek için yorum."""
    akis = b"BT /F1 12 Tf 20 700 Td (" + metin.encode("latin-1", "replace") + b") Tj ET"
    nesne = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
             b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 3000 800]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
             b"<</Length %d>>stream\n" % len(akis) + akis + b"\nendstream",
             b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    b, yer = (b"%PDF-1.4\n%" + ek.encode("latin-1") + b"\n"), []
    for i, n in enumerate(nesne, 1):
        yer.append(len(b))
        b += b"%d 0 obj" % i + n + b"endobj\n"
    x = len(b)
    b += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % y for y in yer)
    yol.write_bytes(b + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % x)


def _pdf_bytes(metin: str, ek: str = "") -> bytes:
    with tempfile.TemporaryDirectory() as t:
        y = Path(t) / "x.pdf"
        _pdf(y, metin, ek)
        return y.read_bytes()


def _epub_bytes(buyuk_zeros: bool = False, container: bool = True) -> bytes:
    import io
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("mimetype", "application/epub+zip")
        if container:
            z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container><rootfiles><rootfile full-path="content.opf"/></rootfiles></container>')
            z.writestr("content.opf", "<package><metadata><title>Synthetic</title></metadata></package>")
        if buyuk_zeros:
            z.writestr("big.bin", b"\0" * (3 * 1024 * 1024))
    return buf.getvalue()


class _Sunucu(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, rotalar):
        super().__init__(("127.0.0.1", 0), _Isleyici)
        self.rotalar = rotalar
        self.kayit = []
        self.kilit = threading.Lock()
        self.aktif_get = 0
        self.aktif_get_max = 0


class _Isleyici(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _gonder(self, durum, govde, basliklar=None, range_destekli=False, content_type="application/octet-stream"):
        hdrs = {"Content-Type": content_type}
        hdrs.update(basliklar or {})
        rng = self.headers.get("Range")
        if range_destekli and rng and rng.startswith("bytes="):
            try:
                bas = int(rng.split("=", 1)[1].split("-")[0])
            except ValueError:
                bas = 0
            if bas >= len(govde):
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{len(govde)}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            parca = govde[bas:]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {bas}-{len(govde) - 1}/{len(govde)}")
            self.send_header("Content-Length", str(len(parca)))
            self.end_headers()
            self.wfile.write(parca)
            return
        self.send_response(durum)
        for k, v in hdrs.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(govde)))
        self.end_headers()
        self.wfile.write(govde)

    def do_GET(self):
        yol = self.path.split("?")[0]
        srv = self.server
        with srv.kilit:
            srv.kayit.append((yol, self.headers.get("Range")))
            srv.aktif_get += 1
            srv.aktif_get_max = max(srv.aktif_get_max, srv.aktif_get)
        try:
            fn = srv.rotalar.get(yol)
            if fn is None:
                self._gonder(404, b"yok")
                return
            fn(self)
        finally:
            with srv.kilit:
                srv.aktif_get -= 1


class IndirTemel(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.gelen = self.tmp / "gelen"
        self.ham = self.tmp / "ham"
        self.rotalar = {}
        self.srv = _Sunucu(self.rotalar)
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.ayarlar = Ayarlar(gelen_dir=self.gelen, kaynak_dir=self.tmp / "kt", onbellek=False,
                               eposta="t@example.org", yerel_test_izin=True)
        self.uyku = []
        self.pdf = _pdf_bytes("Synthetic microplastics study Ann Smith")

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self._tmp.cleanup()

    def _rotalar_pdf(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(200, self.pdf, content_type="application/pdf")

    def _indirici(self, **kw):
        ay = kw.pop("ayarlar", self.ayarlar)

        def denetci(url):
            if str(url).startswith(self.base + "/"):
                return True, None
            return url_guvenli(url, ay)

        opener = urllib.request.build_opener(indir_mod._Yonlendirmesiz())
        self.uyku = []
        return GuvenliIndirici(ay, gelen_dir=ay.gelen_dir, ham_dir=self.ham, uyku=lambda s: self.uyku.append(s),
                               url_denetci=denetci, acici=opener, **kw)

    def _kayit(self, id="test-kayit", url="/a.pdf", bicim="pdf", **kw):
        k = Kayit(id=id, baslik="Synthetic microplastics study", kosul="acik", hukuki_durum="acik_erisim",
                  acik_erisim=True, tur="article", yil=2024, url=self.base + url, **kw)
        k.dosya_ekle(self.base + url, bicim, True, "test")
        return k

    def _istek_sayisi(self, yol="/a.pdf"):
        return sum(1 for p, _ in self.srv.kayit if p == yol)


class AkisTestleri(IndirTemel):
    def test_pdf_indir_ve_dogrulandi(self):
        self._rotalar_pdf()
        k = self._kayit()
        sonuc = self._indirici().indir_kayit(k)
        self.assertEqual(sonuc["durum"], "dogrulandi")
        self.assertEqual(sonuc["neden"], None)
        self.assertEqual(sonuc["dosya_adi"], "test-kayit.pdf")
        self.assertEqual(sonuc["bicim"], "pdf")
        self.assertEqual(sonuc["sayfa"], 1)
        self.assertEqual(len(sonuc["sha256"]), 64)
        self.assertTrue(sonuc["kimlik_uyumu"])
        hedef = self.gelen / "test-kayit.pdf"
        self.assertTrue(hedef.is_file())
        self.assertEqual(hedef.read_bytes(), self.pdf)
        self.assertEqual(list(self.gelen.glob("*.part")), [])
        self.assertFalse((self.gelen / "_red").exists())
        self.assertIn("sha256", sonuc)

    def test_lisans_etiketi_engel_degil_yalniz_acik_eski(self):
        # D27: lisans bilgi amaçlı — varsayılan indirici belirsiz/kişisel kaydı indirir (lisans nedeniyle ret yok).
        self._rotalar_pdf()
        k = self._kayit()
        k.kosul, k.hukuki_durum = "belirsiz", "bilinmiyor"
        sonuc = self._indirici().indir_kayit(k)
        self.assertEqual((sonuc["durum"], sonuc["neden"]), ("dogrulandi", None))
        self.assertEqual(self._istek_sayisi(), 1)
        # --yalniz-acik (kisisel_dahil=False) eski davranışı korur: belirsiz inmez, istek atılmaz
        k2 = self._kayit(id="belirsiz-kayit")
        k2.kosul, k2.hukuki_durum = "belirsiz", "bilinmiyor"
        s2 = self._indirici(kisisel_dahil=False).indir_kayit(k2)
        self.assertEqual((s2["durum"], s2["neden"]), ("planlandi", "lisans-bilinmiyor"))
        self.assertEqual(self._istek_sayisi(), 1)
        # kisisel kayıt + yalniz-acik: eski davranış
        k3 = self._kayit(id="kisisel-kayit")
        k3.kosul, k3.hukuki_durum = "kisisel", "telifli_serbest_erisim"
        s3 = self._indirici(kisisel_dahil=False).indir_kayit(k3)
        self.assertEqual((s3["durum"], s3["neden"]), ("planlandi", "yalniz-acik"))
        self.assertEqual(self._istek_sayisi(), 1)
        # kara liste (politika_disi) her iki modda da engeldir; istek atılmaz
        k4 = self._kayit(id="politika-disi-kayit")
        k4.kosul, k4.hukuki_durum = "belirsiz", "politika_disi"
        s4 = self._indirici().indir_kayit(k4)
        self.assertEqual((s4["durum"], s4["neden"]), ("planlandi", "politika-disi-alan-adi"))
        s5 = self._indirici(kisisel_dahil=False).indir_kayit(k4)
        self.assertEqual((s5["durum"], s5["neden"]), ("planlandi", "politika-disi-alan-adi"))
        self.assertEqual(self._istek_sayisi(), 1)

    def test_kara_liste_ve_http_istek_yok(self):
        ay = self.ayarlar
        ind = GuvenliIndirici(ay, gelen_dir=self.gelen, uyku=lambda s: None)
        k = Kayit(id="yasakli", baslik="x", kosul="acik", hukuki_durum="acik_erisim")
        k.dosya_ekle(f"https://{_yasak_host('lib' + 'gen')}/a.pdf", "pdf", True)
        k2 = Kayit(id="duz-http", baslik="x", kosul="acik", hukuki_durum="acik_erisim")
        k2.dosya_ekle("http://example.org/a.pdf", "pdf", True)
        # Not: Kayit nesnesi kara listeyi bilmez; siniflandir politika_disi yapar. Ham indirici denetimi:
        s = ind.indir_kayit(k)
        self.assertEqual((s["durum"], s["neden"]), ("planlandi", "politika-disi-alan-adi"))
        s2 = ind.indir_kayit(k2)
        self.assertEqual((s2["durum"], s2["neden"]), ("elle", "http-desteklenmiyor"))
        self.assertEqual(self.srv.kayit, [])

    def test_url_guvenli_varsayilan(self):
        ay = Ayarlar(yerel_test_izin=False)
        self.assertEqual(url_guvenli("http://example.org/a.pdf", ay), (False, "http-desteklenmiyor"))
        self.assertEqual(url_guvenli(f"https://{_yasak_host('lib' + 'gen')}/a.pdf", ay), (False, "politika-disi-alan-adi"))
        self.assertEqual(url_guvenli("https://127.0.0.1/a.pdf", ay), (False, "ozel-ip"))
        self.assertEqual(url_guvenli("https://localhost/a.pdf", ay), (False, "ozel-ip"))
        self.assertEqual(url_guvenli("ftp://example.org/a.pdf", ay), (False, "url-gecersiz"))
        guvenli, neden = url_guvenli("https://[::1]/a.pdf", ay)
        self.assertFalse(guvenli)

    def test_403_tekrar_yok_elle(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(403, b"denied")
        sonuc = self._indirici().indir_kayit(self._kayit())
        self.assertEqual((sonuc["durum"], sonuc["neden"]), ("elle", "403"))
        self.assertEqual(self._istek_sayisi(), 1)
        self.assertEqual(self.uyku, [])
        self.assertFalse((self.gelen / "test-kayit.pdf").exists())

    def test_404_tekrar_yok_basarisiz(self):
        sonuc = self._indirici().indir_kayit(self._kayit())
        self.assertEqual((sonuc["durum"], sonuc["neden"]), ("basarisiz", "404"))
        self.assertEqual(self._istek_sayisi(), 1)

    def test_503_sonra_200(self):
        say = {"n": 0}

        def route(h):
            say["n"] += 1
            if say["n"] == 1:
                h._gonder(503, b"busy body must not be written")
            else:
                h._gonder(200, self.pdf, content_type="application/pdf")
        self.rotalar["/a.pdf"] = route
        sonuc = self._indirici().indir_kayit(self._kayit())
        self.assertEqual(sonuc["durum"], "dogrulandi")
        self.assertEqual(self._istek_sayisi(), 2)
        self.assertEqual(len(self.uyku), 1)
        self.assertNotIn(b"busy", (self.gelen / "test-kayit.pdf").read_bytes())

    def test_part_range_surdurme(self):
        def route(h):
            h._gonder(200, self.pdf, range_destekli=True, content_type="application/pdf")
        self.rotalar["/a.pdf"] = route
        self.gelen.mkdir(parents=True, exist_ok=True)
        (self.gelen / "test-kayit.part").write_bytes(self.pdf[:50])
        sonuc = self._indirici().indir_kayit(self._kayit())
        self.assertEqual(sonuc["durum"], "dogrulandi")
        self.assertEqual((self.gelen / "test-kayit.pdf").read_bytes(), self.pdf)
        self.assertEqual(self.srv.kayit[0][1], "bytes=50-")

    def test_sunucu_range_yoksayarsa_bastan(self):
        self._rotalar_pdf()  # 200 döner, Range'i yoksayar
        self.gelen.mkdir(parents=True, exist_ok=True)
        (self.gelen / "test-kayit.part").write_bytes(b"XXXXbozuk-artik")
        sonuc = self._indirici().indir_kayit(self._kayit())
        self.assertEqual(sonuc["durum"], "dogrulandi")
        self.assertEqual((self.gelen / "test-kayit.pdf").read_bytes(), self.pdf)

    def test_416_sifirlama(self):
        def route(h):
            h._gonder(200, self.pdf, range_destekli=True, content_type="application/pdf")
        self.rotalar["/a.pdf"] = route
        self.gelen.mkdir(parents=True, exist_ok=True)
        (self.gelen / "test-kayit.part").write_bytes(self.pdf + b"FAZLA")
        sonuc = self._indirici().indir_kayit(self._kayit())
        self.assertEqual(sonuc["durum"], "dogrulandi")
        self.assertEqual((self.gelen / "test-kayit.pdf").read_bytes(), self.pdf)

    def test_yonlendirme_guvenli(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(302, b"", {"Location": "/b.pdf"})
        self.rotalar["/b.pdf"] = lambda h: h._gonder(200, self.pdf, content_type="application/pdf")
        sonuc = self._indirici().indir_kayit(self._kayit())
        self.assertEqual(sonuc["durum"], "dogrulandi")
        self.assertEqual((self.gelen / "test-kayit.pdf").read_bytes(), self.pdf)

    def test_yonlendirme_yasak_hedef(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(302, b"", {"Location": f"https://{_yasak_host('lib' + 'gen')}/x.pdf"})
        sonuc = self._indirici().indir_kayit(self._kayit())
        self.assertEqual((sonuc["durum"], sonuc["neden"]), ("planlandi", "politika-disi-alan-adi"))
        self.assertEqual(self._istek_sayisi("/a.pdf"), 1)
        self.assertFalse((self.gelen / "test-kayit.pdf").exists())

    def test_boyut_asimi(self):
        def route(h):
            h._gonder(200, b"A" * 5000, content_type="text/plain")
        self.rotalar["/a.pdf"] = route
        ay = Ayarlar(gelen_dir=self.gelen, kaynak_dir=self.tmp / "kt", onbellek=False, yerel_test_izin=True,
                     maks_diger_mb=0)
        sonuc = self._indirici(ayarlar=ay).indir_kayit(self._kayit(url="/a.pdf", bicim="txt"))
        self.assertEqual((sonuc["durum"], sonuc["neden"]), ("basarisiz", "boyut"))
        self.assertEqual(list(self.gelen.glob("*.part")), [])
        self.assertFalse((self.gelen / "test-kayit.txt").exists())


class DogrulamaTestleri(IndirTemel):
    def test_sahte_pdf_red(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(200, b"<html>bu pdf degil</html>", content_type="text/html")
        sonuc = self._indirici().indir_kayit(self._kayit())
        self.assertEqual((sonuc["durum"], sonuc["neden"]), ("basarisiz", "pdf-degil"))
        red = list((self.gelen / "_red").glob("test-kayit__pdf-degil*.pdf"))
        self.assertEqual(len(red), 1)
        self.assertFalse((self.gelen / "test-kayit.pdf").exists())
        self.assertEqual(list(self.gelen.glob("*.part")), [])

    def test_bozuk_pdf_red(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(200, b"%PDF-1.4\nbu bozuk bir pdf govdesi", content_type="application/pdf")
        sonuc = self._indirici().indir_kayit(self._kayit())
        self.assertEqual((sonuc["durum"], sonuc["neden"]), ("basarisiz", "pdf-bozuk"))
        self.assertEqual(len(list((self.gelen / "_red").glob("test-kayit__pdf-bozuk*.pdf"))), 1)

    def test_txt_html_red(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(200, b"<!DOCTYPE html><html><body>x</body></html>")
        sonuc = self._indirici().indir_kayit(self._kayit(bicim="txt"))
        self.assertEqual((sonuc["durum"], sonuc["neden"]), ("basarisiz", "metin-degil"))
        self.assertTrue(list((self.gelen / "_red").glob("test-kayit__metin-degil*.txt")))

    def test_txt_gecerli(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(200, "Düz metin içerik: microplastics.\n".encode("utf-8"))
        sonuc = self._indirici().indir_kayit(self._kayit(bicim="txt"))
        self.assertEqual(sonuc["durum"], "dogrulandi")
        self.assertEqual(sonuc["dosya_adi"], "test-kayit.txt")
        self.assertEqual(sonuc["bicim"], "txt")
        self.assertIn("microplastics", (self.gelen / "test-kayit.txt").read_text(encoding="utf-8"))

    def test_epub_gecerli(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(200, _epub_bytes())
        sonuc = self._indirici().indir_kayit(self._kayit(bicim="epub"))
        self.assertEqual(sonuc["durum"], "dogrulandi")
        self.assertEqual(sonuc["dosya_adi"], "test-kayit.epub")

    def test_epub_zip_bomb(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(200, _epub_bytes(buyuk_zeros=True))
        sonuc = self._indirici().indir_kayit(self._kayit(bicim="epub"))
        self.assertEqual((sonuc["durum"], sonuc["neden"]), ("basarisiz", "epub-zip-bomb"))
        self.assertTrue(list((self.gelen / "_red").glob("test-kayit__epub-zip-bomb*.epub")))

    def test_epub_container_yok(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(200, _epub_bytes(container=False))
        sonuc = self._indirici().indir_kayit(self._kayit(bicim="epub"))
        self.assertEqual((sonuc["durum"], sonuc["neden"]), ("basarisiz", "epub-bozuk"))

    def test_xml_xxe_red(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(200, (FIX / "xxe.xml").read_bytes(), content_type="application/xml")
        sonuc = self._indirici().indir_kayit(self._kayit(bicim="xml-jats"))
        self.assertEqual((sonuc["durum"], sonuc["neden"]), ("basarisiz", "xml-bozuk"))
        self.assertFalse((self.gelen / "test-kayit.md").exists())

    def test_jats_xml_md_teslim(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(200, (FIX / "sample_jats.xml").read_bytes(), content_type="application/xml")
        sonuc = self._indirici().indir_kayit(self._kayit(bicim="xml-jats"))
        self.assertEqual(sonuc["durum"], "dogrulandi")
        self.assertEqual(sonuc["dosya_adi"], "test-kayit.md")
        self.assertEqual(sonuc["bicim"], "md")
        md = (self.gelen / "test-kayit.md").read_text(encoding="utf-8")
        self.assertIn("# Synthetic microplastics in coastal waters: a review", md)
        self.assertIn("## Introduction", md)
        self.assertTrue((self.ham / "test-kayit.xml").is_file())
        self.assertFalse((self.gelen / "test-kayit.xml").exists())
        self.assertEqual(list(self.gelen.glob("*.part")), [])
        self.assertEqual(len(sonuc["sha256"]), 64)

    def test_tei_xml_md_teslim(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(200, (FIX / "sample_tei.xml").read_bytes())
        sonuc = self._indirici().indir_kayit(self._kayit(bicim="xml-tei"))
        self.assertEqual(sonuc["durum"], "dogrulandi")
        self.assertIn("# Synthetic TEI example", (self.gelen / "test-kayit.md").read_text(encoding="utf-8"))

    def test_xml_gecersiz(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(200, b"<html><body>xml degil</body></html>")
        sonuc = self._indirici().indir_kayit(self._kayit(bicim="xml-jats"))
        self.assertEqual((sonuc["durum"], sonuc["neden"]), ("basarisiz", "xml-bozuk"))

    def test_kimlik_zorunlu(self):
        self.rotalar["/a.pdf"] = lambda h: h._gonder(200, _pdf_bytes("Cooking recipes for winter evenings"))
        sonuc = self._indirici(kimlik_zorunlu=True).indir_kayit(self._kayit())
        self.assertEqual((sonuc["durum"], sonuc["neden"]), ("basarisiz", "kimlik-uyumsuz"))
        self.assertTrue(list((self.gelen / "_red").glob("test-kayit__kimlik-uyumsuz*.pdf")))


class KopyaCakismaTestleri(IndirTemel):
    def test_kopya_sha(self):
        self._rotalar_pdf()
        ind = self._indirici()
        s1 = ind.indir_kayit(self._kayit(id="birinci"))
        self.assertEqual(s1["durum"], "dogrulandi")
        s2 = ind.indir_kayit(self._kayit(id="ikinci"))
        self.assertEqual((s2["durum"], s2["neden"]), ("kopya", "kopya"))
        self.assertIn("birinci", s2["not"])
        self.assertFalse((self.gelen / "ikinci.pdf").exists())
        self.assertTrue(list((self.gelen / "_red").glob("ikinci__kopya-birinci*.pdf")))

    def test_kopya_jaccard(self):
        # mevcut gelen'de bir PDF var (farklı bayt); yeni indirilen aynı metin → kopya
        self.gelen.mkdir(parents=True, exist_ok=True)
        _pdf(self.gelen / "mevcut.pdf", "Synthetic microplastics study Ann Smith", ek="eski")
        self.rotalar["/a.pdf"] = lambda h: h._gonder(200, _pdf_bytes("Synthetic microplastics study Ann Smith", ek="yeni-bayt"))
        sonuc = self._indirici().indir_kayit(self._kayit(id="yeni"))
        self.assertEqual((sonuc["durum"], sonuc["neden"]), ("kopya", "kopya"))
        self.assertIn("Jaccard", sonuc["not"])
        self.assertIn("mevcut", sonuc["not"])

    def test_mevcut_ayni_sha(self):
        self.gelen.mkdir(parents=True, exist_ok=True)
        (self.gelen / "test-kayit.pdf").write_bytes(self.pdf)
        self._rotalar_pdf()
        sonuc = self._indirici().indir_kayit(self._kayit())
        self.assertEqual(sonuc["durum"], "mevcut")
        self.assertEqual(sonuc["sha256"], hashlib.sha256(self.pdf).hexdigest())
        self.assertEqual(list(self.gelen.glob("*.part")), [])

    def test_cakisma(self):
        self.gelen.mkdir(parents=True, exist_ok=True)
        eski = _pdf_bytes("Tamamen farkli icerik: yemek tarifleri", ek="eski")
        (self.gelen / "test-kayit.pdf").write_bytes(eski)
        self._rotalar_pdf()
        sonuc = self._indirici().indir_kayit(self._kayit())
        self.assertEqual((sonuc["durum"], sonuc["neden"]), ("kopya", "cakisma"))
        self.assertEqual((self.gelen / "test-kayit.pdf").read_bytes(), eski)
        self.assertTrue(list((self.gelen / "_red").glob("test-kayit__cakisma-*.pdf")))

    def test_host_kapisi_eszamanli(self):
        def route_yap(i, icerik):
            def route(h):
                time.sleep(0.12)
                h._gonder(200, icerik, content_type="application/pdf")
            return route
        kayitlar = []
        for i in range(4):
            icerik = _pdf_bytes(f"Synthetic microplastics study number {i} unique author{i}")
            self.rotalar[f"/e{i}.pdf"] = route_yap(i, icerik)
            kayitlar.append(self._kayit(id=f"esz-{i}", url=f"/e{i}.pdf"))
        ind = self._indirici()
        with ThreadPoolExecutor(4) as ex:
            sonuclar = list(ex.map(ind.indir_kayit, kayitlar))
        self.assertTrue(all(s["durum"] == "dogrulandi" for s in sonuclar), sonuclar)
        self.assertLessEqual(self.srv.aktif_get_max, 2)
        self.assertGreaterEqual(self.srv.aktif_get_max, 2)


if __name__ == "__main__":
    unittest.main()

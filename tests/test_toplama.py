# -*- coding: utf-8 -*-
"""Collecting (scripts/toplama.py) testleri — ağ ve LLM yok; sahte kaynak, sahte indirme."""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kovan_panel as kp  # noqa: E402
import toplama as tp  # noqa: E402

KONULAR = [{"ad": "Yaw damper", "sorgu": "yaw damper; dutch roll"}]


def _pdf(yol, metin):
    """Tek sayfalık, metni okunabilen en küçük PDF."""
    akis = b"BT /F1 12 Tf 20 700 Td (" + metin.encode("latin-1", "replace") + b") Tj ET"
    nesne = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
             b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 3000 800]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
             b"<</Length %d>>stream\n" % len(akis) + akis + b"\nendstream", b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    b, yer = b"%PDF-1.4\n", []
    for i, n in enumerate(nesne, 1):
        yer.append(len(b))
        b += b"%d 0 obj" % i + n + b"endobj\n"
    x = len(b)
    b += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % y for y in yer)
    Path(yol).write_bytes(b + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % x)


class SahteLLM:
    def __init__(self, cevap):
        self.cevap, self.gelen = cevap, []

    def ask(self, metin):
        self.gelen.append(metin)
        c = self.cevap(metin) if callable(self.cevap) else self.cevap
        return {"text": c} if c is not None else {"text": "", "error": "yok"}


def _eser(no, baslik, yazar="Ann Smith", kullanim="acik"):
    return tp._aday("NASA NTRS", f"https://ntrs.nasa.gov/{no}.pdf", baslik, yazar, 1960, "x", kullanim, "https://ntrs.nasa.gov/x")


class Temel(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.sp = Path(self._t.name)
        (self.sp / "kimlikler.json").write_text(json.dumps({"eserler": {
            "eski": {"slug": "eski", "baslik": "Old Yaw Damper Book", "sha256": "ff", "kullanim": "mevcut"}}}), encoding="utf-8")
        self.eserler = [_eser(1, "Yaw Damper Design"), _eser(2, "Bridge Damper"), _eser(3, "Old Yaw Damper Book"),
                        _eser(1, "Yaw Damper Design"), _eser(4, "Dutch Roll Analysis", "Bob Jones", "belirsiz")]
        self.icerik = {"1": "Yaw Damper Design by Ann Smith", "4": "Dutch Roll Analysis"}

    def tearDown(self):
        self._t.cleanup()

    def _indir(self, url, hedef):
        no = url.rsplit("/", 1)[-1][:-4]
        if no not in self.icerik:
            return False, "HTTP 404"
        _pdf(hedef, self.icerik[no])
        return True, ""

    def _top(self, llm='{"1": 3, "2": 0, "3": 2}', ara=None):
        k = [("NASA NTRS", "Rapor", ara or (lambda s, g: iter([dict(e) for e in self.eserler])), ("ntrs.nasa.gov",), 0)]
        return tp.Toplama(self.sp, llm=SahteLLM(llm), getir=lambda u: "", indir=self._indir, kaynaklar=k)

    def _tara(self, t):
        t.baslat("Konu", KONULAR)
        t.bekle(20)
        return {c["eser"]: c for c in t.durum()["bulunanlar"]}


class AkisTestleri(Temel):
    def test_onay_olmadan_inmez_sonra_teslim(self):
        t = self._top()
        b = self._tara(t)
        self.assertEqual(t.durum()["aktif"]["durum"], "onay")
        self.assertEqual({k: (v["durum"], v["not"]) for k, v in b.items()}, {
            "Yaw Damper Design": ("aday", ""), "Dutch Roll Analysis": ("aday", ""),
            "Bridge Damper": ("elendi", "Konu dışı"), "Old Yaw Damper Book": ("elendi", "Kitaplıkta var")})
        self.assertFalse((self.sp / "inbox").exists())
        t.indir([v["id"] for v in b.values()])
        t.bekle(20)
        d = t.durum()
        son = {c["eser"]: c["durum"] for c in d["bulunanlar"]}
        # yazarı dosyada bulunmayan eser kendiliğinden kitaplığa girmez; elenenler seçilse de inmez
        self.assertEqual(son["Yaw Damper Design"], "teslim")
        self.assertEqual(son["Dutch Roll Analysis"], "kontrol")
        self.assertEqual(son["Bridge Damper"], "elendi")
        self.assertEqual([p.name for p in (self.sp / "inbox").iterdir()], ["yaw-damper-design.pdf"])
        k = json.loads((self.sp / "kimlikler.json").read_text(encoding="utf-8"))["eserler"]
        self.assertEqual((k["yaw-damper-design"]["kullanim"], k["yaw-damper-design"]["durum"]), ("acik", "dogrulandi"))
        self.assertIn("eski", k)
        t.al(b["Dutch Roll Analysis"]["id"])
        k = json.loads((self.sp / "kimlikler.json").read_text(encoding="utf-8"))["eserler"]
        self.assertEqual((k["dutch-roll-analysis"]["kullanim"], k["dutch-roll-analysis"]["durum"]), ("belirsiz", "insan-onayi"))

    def test_kimlik_dosyasi_yoksa_olusturulmaz(self):
        (self.sp / "kimlikler.json").unlink()
        t = self._top()
        b = self._tara(t)
        t.indir([b["Yaw Damper Design"]["id"]])
        t.bekle(20)
        self.assertTrue((self.sp / "inbox" / "yaw-damper-design.pdf").is_file())
        self.assertFalse((self.sp / "kimlikler.json").exists())

    def test_yanlis_icerik_ve_inmeyen(self):
        self.icerik = {"1": "Cooking recipes for winter " * 30}
        t = self._top()
        b = self._tara(t)
        t.indir([v["id"] for v in b.values()])
        t.bekle(20)
        son = {c["eser"]: (c["durum"], c["not"]) for c in t.durum()["bulunanlar"]}
        self.assertEqual(son["Yaw Damper Design"], ("elendi", "Dosyanın içi başlıkla uyuşmuyor"))
        self.assertEqual(son["Dutch Roll Analysis"], ("elle", "HTTP 404"))
        self.assertFalse((self.sp / "inbox").exists())

    def test_llm_yoksa_kelimeyle_eler(self):
        son = {k: v["durum"] for k, v in self._tara(self._top(llm=None)).items()}
        self.assertEqual((son["Yaw Damper Design"], son["Bridge Damper"]), ("aday", "elendi"))

    def test_sira_ve_kapat(self):
        t = self._top()
        self._tara(t)
        self.assertTrue(t.baslat("İkinci", KONULAR)["sirada"])
        self.assertEqual([s["konu"] for s in t.durum()["sira"]], ["İkinci"])
        t.kapat()
        t.bekle(20)
        self.assertEqual((t.durum()["aktif"]["konu"], t.durum()["sira"]), ("İkinci", []))
        self.assertEqual(len(list((self.sp / "outputs" / "collecting" / "gecmis").iterdir())), 1)

    def test_durdur_ve_panel_yeniden_acilinca(self):
        basladi, birak = threading.Event(), threading.Event()

        def ara(s, g):
            basladi.set()
            birak.wait(10)
            return iter([])
        t = self._top(ara=ara)
        t.baslat("Konu", KONULAR)
        self.assertTrue(basladi.wait(10))
        with self.assertRaises(tp.ToplamaHatasi):
            t.kapat()
        self.assertEqual(self._top().durum()["aktif"]["durum"], "durdu")     # dosyada "sürüyor" kalmış iş
        t.durdur()
        birak.set()
        t.bekle(20)
        self.assertEqual(t.durum()["aktif"]["durum"], "durdu")

    def test_servis_hatasi_digerlerini_durdurmaz(self):
        def ara(s, g):
            raise TimeoutError()
        t = self._top(ara=ara)
        self._tara(t)
        self.assertEqual((t.durum()["aktif"]["durum"], t.durum()["yontemler"][0]["durum"]), ("bitti", "hata"))


class AyirmaTestleri(Temel):
    def test_ayir_llm(self):
        t = self._top(llm='İşte:\n```json\n{"konu":"K","anahtar_kelimeler":["a"],"konular":[{"ad":"X","sorgu":"x y"},{"ad":""}]}\n```')
        a = t.ayir("Dutch roll nedir?")
        self.assertEqual(a, {"konu": "K", "anahtar_kelimeler": ["a"], "konular": [{"ad": "X", "sorgu": "x y"}]})
        t.ayir("Dutch roll nedir?")
        self.assertEqual(len(t._llm.gelen), 1)

    def test_ayir_llm_yok(self):
        a = self._top(llm=None).ayir("Dutch roll nasıl sönümlenir?")
        self.assertTrue(a["basit"])
        self.assertEqual(a["anahtar_kelimeler"], ["dutch", "roll", "sönümlenir"])

    def test_sorgular(self):
        self.assertEqual(tp.sorgular([{"ad": "A", "sorgu": "yaw damper; Dutch Roll"}, {"ad": "B", "sorgu": "dutch roll;a b c d e"}]),
                         [("yaw damper", "A"), ("Dutch Roll", "A"), ("a b c d", "B")])


class KaynakTestleri(unittest.TestCase):
    def test_lisans(self):
        for s, b in (("http://creativecommons.org/licenses/by/4.0/", "acik"), ("cc-by-4.0", "acik"), ("cc-by-sa-4.0", "acik"),
                     ("https://creativecommons.org/licenses/by-nc-nd/4.0/", "kisisel"),
                     ("http://creativecommons.org/licenses/publicdomain/", "acik"), ("cc-zero", "acik"),
                     ("http://arxiv.org/licenses/nonexclusive-distrib/1.0/", "belirsiz"), (None, "belirsiz")):
            self.assertEqual(tp.lisans_coz(s)[1], b, s)

    def test_adres_izinli(self):
        self.assertTrue(tp.adres_izinli("HAL", "https://theses.hal.science/x/document"))
        for u in ("http://ntrs.nasa.gov/a.pdf", "https://ntrs.nasa.gov.evil.example/a.pdf", "https://127.0.0.1/a", "file:///c:/a"):
            self.assertFalse(tp.adres_izinli("NASA NTRS", u), u)

    def test_ntrs(self):
        c = {"id": 1, "title": "T", "distribution": "PUBLIC", "downloads": [{"links": {"pdf": "/api/x.pdf"}}],
             "copyright": {"determinationType": "GOV_PUBLIC_USE_PERMITTED"}, "publications": [{"publicationDate": "1956-10-01"}],
             "authorAffiliations": [{"meta": {"author": {"name": "Klawans, Bernard B"}}}]}
        l = list(tp.ara_ntrs("q", lambda u: json.dumps({"results": [c, {**c, "downloads": []}, {**c, "distribution": "X"}]})))
        self.assertEqual([(x["url"], x["yazar"], x["yil"], x["kullanim"]) for x in l],
                         [("https://ntrs.nasa.gov/api/x.pdf", "Bernard B Klawans", 1956, "acik")])

    def test_archive_yalniz_acik_lisans(self):
        d = {"response": {"docs": [{"identifier": "a", "title": "A", "licenseurl": "http://creativecommons.org/publicdomain/mark/1.0/"},
                                   {"identifier": "b", "title": "B", "licenseurl": "https://example.org/"}]}}
        self.assertEqual([x["eser"] for x in tp.ara_archive("q", lambda u: json.dumps(d))], ["A"])


class HttpTestleri(Temel):
    def setUp(self):
        super().setUp()
        self.srv = kp.sunucu_kur(self.sp, port=0)
        self.srv.toplama = self._top()
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def _post(self, yol, veri, **bas):
        r = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}{yol}", data=json.dumps(veri).encode(),
                                   headers={"Content-Type": "application/json", **bas})
        try:
            with urllib.request.urlopen(r, timeout=20) as y:
                return y.status, json.loads(y.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_komutlar(self):
        self.assertEqual(self._post("/api/ayir", {"soru": ""})[0], 409)
        self.assertEqual(self._post("/api/ayir", {"soru": "x nedir"})[1]["ayrim"]["konu"], "x nedir")
        kod, y = self._post("/api/toplama", {"islem": "baslat", "konu": "K", "konular": KONULAR})
        self.assertEqual((kod, y["sirada"], y["toplama"]["aktif"]["konu"]), (200, False, "K"))
        self.srv.toplama.bekle(20)
        with urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}/api/durum", timeout=20) as r:
            self.assertEqual(json.loads(r.read())["toplama"]["aktif"]["durum"], "onay")
        self.assertEqual(self._post("/api/toplama", {"islem": "indir", "idler": "yok"})[0], 409)
        self.assertEqual(self._post("/api/toplama", {"islem": "sil"})[0], 409)
        self.assertEqual(self._post("/api/toplama", {"islem": "kapat"})[1]["toplama"]["aktif"], None)

    def test_yabanci_site_reddedilir(self):
        kod, _ = self._post("/api/toplama", {"islem": "kapat"}, Origin="https://evil.example")
        self.assertEqual(kod, 403)


if __name__ == "__main__":
    unittest.main()

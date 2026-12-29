"""Cevap servisi, panel /api/sor, indeks önbelleği, toplam bellek denetimi ve kısmi-eksik ret kuralı."""
import http.client
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "scripts"))
import cevap_servisi as cs  # noqa: E402
import kovan_paths as kp  # noqa: E402

ISCI = r'''
import json, os, sys, time
def g(d): print(json.dumps(d), flush=True)
if "acilmaz" in sys.argv: g({"olay": "hata", "hata": "bellek yetersiz"}); sys.exit(3)
print("protokol disi satir", flush=True)
g({"olay": "hazir"})
for l in sys.stdin:
    s = json.loads(l)["soru"]
    if s == "cok": os._exit(9)
    if s == "yavas": time.sleep(1.5)
    if s == "takil": time.sleep(60)
    g({"olay": "cevap", "sonuc": {"text": "yanit: " + s, "pid": os.getpid(), "sources": []}})
'''


class Taban(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)
        self.isci = self.tmp / "isci.py"
        self.isci.write_text(ISCI, encoding="utf-8")

    def servis(self, *ek, **kw):
        s = cs.CevapServisi(self.tmp, komut=[sys.executable, "-u", str(self.isci), *ek], **kw)
        self.addCleanup(s.kapat)
        return s


class TestServis(Taban):
    def test_surec_acik_kalir_ve_kapanir(self):
        s = self.servis()
        self.assertEqual(s.durum()["durum"], "kapali")
        a, b = s.sor("çığ"), s.sor("iki")
        self.assertEqual(a["text"], "yanit: çığ")
        self.assertEqual(a["pid"], b["pid"])
        self.assertEqual(s.durum()["durum"], "hazir")
        self.assertTrue(s.kapat())
        self.assertEqual(s.durum()["durum"], "kapali")

    def test_bosta_kapanir_sonra_yeniden_acilir(self):
        s = self.servis(bosta_sn=0.3)
        a = s.sor("bir")
        son = time.monotonic() + 15
        while s.durum()["durum"] != "kapali" and time.monotonic() < son:
            time.sleep(0.05)
        self.assertEqual(s.durum()["durum"], "kapali")
        self.assertNotEqual(a["pid"], s.sor("iki")["pid"])

    def test_kapanirken_gelen_soru_bekler(self):
        s = self.servis()
        a = s.sor("bir")
        bekle = s._surec.wait
        s._surec.wait = lambda timeout=None: (time.sleep(1), bekle(timeout=timeout))[1]
        t = threading.Thread(target=s.kapat)
        t.start()
        time.sleep(0.3)
        self.assertNotEqual(a["pid"], s.sor("iki")["pid"])   # "meşgul" hatası değil
        t.join()

    def test_mesgulken_ikinci_soru_reddedilir(self):
        s = self.servis()
        s.sor("isit")
        t = threading.Thread(target=s.sor, args=("yavas",))
        t.start()
        time.sleep(0.4)
        with self.assertRaises(cs.ServisMesgul):
            s.sor("iki")
        self.assertFalse(s.kapat())
        t.join()

    def test_cokme_ve_zaman_asimi_sonrasi_toparlar(self):
        s = self.servis()
        with self.assertRaises(cs.ServisHatasi):
            s.sor("cok")
        s.zaman_asimi = 3
        with self.assertRaisesRegex(cs.ServisHatasi, "zaman"):
            s.sor("takil")
        s.zaman_asimi = 60
        self.assertEqual(s.sor("tamam")["text"], "yanit: tamam")

    def test_acilis_hatasi_nedeniyle_doner(self):
        with self.assertRaisesRegex(cs.ServisHatasi, "bellek yetersiz"):
            self.servis("acilmaz").sor("x")

    def test_gecersiz_soru(self):
        s = self.servis()
        for q in ("", "  ", "x" * (cs.SORU_MAX_KAR + 1)):
            with self.assertRaises(ValueError):
                s.sor(q)
        self.assertEqual(s.durum()["durum"], "kapali")


class TestPanelSor(Taban):
    def setUp(self):
        super().setUp()
        import kovan_panel as kpnl
        self.kpnl = kpnl
        petek = Path(self.tmp) / "petek"        # %TEMP%'teki komşu klasörler korpus sanılmasın
        petek.mkdir()
        self.srv = kpnl.sunucu_kur(petek, port=0, anahtar="gizli", otomatik_isle=False)
        self.srv.servis = self.servis()
        self.srv.servis.space = petek
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def iste(self, yol, govde=b"", **baslik):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=30)
        c.request("POST", yol, body=govde, headers={k.replace("_", "-"): v for k, v in baslik.items()})
        r = c.getresponse()
        d = json.loads(r.read())
        c.close()
        return r.status, d

    def test_soru_ve_hatalar(self):
        j = {"Content_Type": "application/json"}
        self.assertEqual(self.srv.servis.durum()["durum"], "kapali")
        kod, d = self.iste("/api/sor", json.dumps({"soru": "phugoid"}).encode(), **j)
        self.assertEqual((kod, d["sonuc"]["text"]), (200, "yanit: phugoid"))
        self.assertEqual(self.iste("/api/sor", b'{"soru": ""}', **j)[0], 400)
        self.assertEqual(self.iste("/api/sor", b"bozuk", **j)[0], 400)
        self.assertEqual(self.iste("/api/sor", b'{"soru": 3}', **j)[0], 400)
        self.assertEqual(self.iste("/api/sor", b'{"soru": "a"}')[0], 415)
        self.assertEqual(self.iste("/api/sor", b'{"soru": "cok"}', **j)[0], 503)
        self.assertEqual(self.iste("/api/servis/kapat")[0], 200)

    def test_yabanci_site_ve_anahtar(self):
        j = {"Content_Type": "application/json"}
        self.assertEqual(self.iste("/api/sor", b'{"soru":"a"}', Origin="http://kotu.example", **j)[0], 403)
        self.srv.sifre_gerekli = True
        self.assertEqual(self.iste("/api/sor", b'{"soru":"a"}', **j)[0], 401)
        self.assertEqual(self.iste("/api/servis/kapat")[0], 401)

    def test_sayfada_soru_kutusu(self):
        self.assertIn('id="btnSor"', self.kpnl.SAYFA_HTML)


class TestIndeksOnbellek(unittest.TestCase):
    def test_bir_kez_okur_degisince_yeniler(self):
        import ask_kovan as ak
        import numpy as np
        with tempfile.TemporaryDirectory() as t, mock.patch.object(ak, "IDXD", Path(t)), \
                mock.patch.dict(ak._INDEKS, {"anahtar": None, "E": None, "meta": None}):
            def yaz(n):
                np.save(Path(t) / "_all.npy", np.ones((n, 4), dtype=np.float32))
                (Path(t) / "_all.meta.jsonl").write_text('{"book": "a"}\n' * n, encoding="utf-8")
            yaz(2)
            with mock.patch.object(ak.np, "load", wraps=np.load) as yukle:
                ilk = ak.indeks_yukle()
                self.assertIs(ak.indeks_yukle()[0], ilk[0])
                self.assertEqual(yukle.call_count, 1)
                yaz(3)
                E, meta = ak.indeks_yukle()
                self.assertEqual((E.shape[0], len(meta), yukle.call_count), (3, 3, 2))
            (Path(t) / "_all.meta.jsonl").write_text('{"book": "a"}\n', encoding="utf-8")
            for _ in range(2):              # bozuk indeks önbelleğe girmez
                with self.assertRaises(ValueError):
                    ak.indeks_yukle()


class TestBellekDenetimi(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(os.environ, {"KOVAN_BELLEK_DENETIM": "1", "KOVAN_DEVICE": "cpu"})
        p.start()
        self.addCleanup(p.stop)

    def test_yeterli_bekleyip_acilan_ve_yetersiz(self):
        self.assertTrue(kp.agir_is_denetimi("t", 0, olc=lambda: (20.0, 40.0))[0])
        olcum = iter([(1.0, 40.0), (1.0, 40.0), (20.0, 40.0)])
        uyku = []
        self.assertTrue(kp.agir_is_denetimi("t", 60, olc=lambda: next(olcum), uyku=uyku.append)[0])
        self.assertEqual(uyku, [5.0, 5.0])
        ok, m = kp.agir_is_denetimi("t", 7, olc=lambda: (1.0, 40.0), uyku=uyku.append)
        self.assertFalse(ok)
        self.assertIn("bellek yetersiz", m)
        self.assertEqual(uyku[2:], [5.0, 2.0])

    def test_commit_azsa_uyarir_ama_durdurmaz(self):
        ok, m = kp.agir_is_denetimi("t", 0, olc=lambda: (20.0, 1.0))
        self.assertTrue(ok)
        self.assertIn("UYARI", m)

    def test_kapali_ya_da_olculemiyor(self):
        self.assertTrue(kp.agir_is_denetimi("t", 0, olc=lambda: (None, None))[0])
        with mock.patch.dict(os.environ, {"KOVAN_BELLEK_DENETIM": "0"}):
            self.assertTrue(kp.agir_is_denetimi("t", 0, olc=lambda: (0.1, 0.1))[0])


class TestKismiEksikRet(unittest.TestCase):
    def test_atifli_cevap_sonrasi_ayrinti_notu_ret_degil(self):
        import hybrid_ask as ha
        cevap = "Phugoid, uzun periyotlu hız-irtifa salınımıdır [K1]. "
        self.assertFalse(ha.ret_mi(cevap + "Sayısal değer kaynaklarda yok.", 3, 3))
        self.assertFalse(ha.ret_mi(cevap + "Ayrıntılı bilgi kaynaklarda yok.", 3, 3))
        # atıf geçersiz, atıf yok ya da asıl konu yoksa ret kalır
        self.assertTrue(ha.ret_mi(cevap + "Sayısal değer kaynaklarda yok.", 0, 0))
        self.assertTrue(ha.ret_mi("Phugoid bir salınımdır. Sayısal değer kaynaklarda yok.", 3, 3))
        self.assertTrue(ha.ret_mi("A320 tabloda geçiyor [K1]. A350 kanat açıklığı kaynaklarda yok.", 3, 3))
        self.assertTrue(ha.ret_mi("Sayısal değer kaynaklarda yok [K1].", 3, 3))


if __name__ == "__main__":
    unittest.main()

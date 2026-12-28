# -*- coding: utf-8 -*-
"""MCP/ajan araç köprüsü (kaynak_toplama.mcp_araclari) çevrimdışı testleri — ağ yok, gerçek iş yazılmaz."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "scripts"))

from kaynak_toplama import mcp_araclari as m  # noqa: E402
from kaynak_toplama.ayarlar import Ayarlar  # noqa: E402
from kaynak_toplama.kayit import Kayit, json_yaz, jsonl_yaz  # noqa: E402


def _kayit(**kw):
    kw.setdefault("id", "deneme-2024")
    kw.setdefault("baslik", "Synthetic microplastics study")
    kw.setdefault("yil", 2024)
    kw.setdefault("doi", "10.1000/x")
    kw.setdefault("kaynaklar", ["openalex"])
    kw.setdefault("kosul", "acik")
    kw.setdefault("hukuki_durum", "acik_erisim")
    kw.setdefault("lisans", {"ifade": "CC BY 4.0"})
    return Kayit(**kw)


class AracListesiTest(unittest.TestCase):
    def test_araclar_sozlugu_ve_sinirlar(self):
        self.assertEqual(sorted(m.ARACLAR),
                         ["kaynak_ara", "kaynak_durum", "kaynak_listele", "kaynak_onayla", "kaynak_rapor", "kaynak_topla"])
        for ad, fn in m.ARACLAR.items():
            self.assertTrue(callable(fn), ad)
        self.assertEqual(m.SINIR_ARAMA_LIMIT, 50)
        self.assertEqual(m.SINIR_INDIRME_LIMIT, 20)
        self.assertGreaterEqual(m.KAYIT_OZET_LIMIT, 1)


class AraTest(unittest.TestCase):
    def test_limit_kirpilir_ve_ozet_doner(self):
        yakalanan = {}

        def sahte_ara(konu, **kw):
            yakalanan.update(kw)
            yakalanan["konu"] = konu
            return {"tamam": True, "sorgu": konu, "kaynaklar": [],
                    "kayitlar": [_kayit(),
                                 _kayit(id="ikinci-2024", baslik="Ikinci", kosul="kisisel",
                                        hukuki_durum="acik_erisim_lisanssiz")],
                    "ham_kayit": 2, "uyarilar": ["u"], "sure_ms": 5}

        with mock.patch.object(m.akis, "ara", side_effect=sahte_ara):
            r = m.kaynak_ara("microplastics", limit=999, yil="2015-2026", oa=True)
        self.assertEqual(yakalanan["limit"], 50)
        self.assertEqual((yakalanan["yil_min"], yakalanan["yil_max"], yakalanan["oa_only"]), (2015, 2026, True))
        self.assertTrue(r["tamam"])
        self.assertEqual(r["toplam_tekil"], 2)
        self.assertEqual(len(r["kayitlar"]), 2)
        self.assertEqual(r["sayaclar"]["tekil"], 2)
        self.assertEqual(r["sayaclar"].get("acik"), 1)
        self.assertIn("baslik", r["kayitlar"][0])
        self.assertEqual(r["uyarilar"], ["u"])

    def test_bos_konu_ve_gecersiz_yil(self):
        with self.assertRaises(ValueError):
            m.kaynak_ara("   ")
        with self.assertRaises(ValueError):
            m.kaynak_ara("x", yil="abc")


class ToplaTest(unittest.TestCase):
    def test_limit_ve_indirme_limiti_kirpilir(self):
        yakalanan = {}

        def sahte_topla(konu, **kw):
            yakalanan.update(kw)
            yakalanan["konu"] = konu
            return {"tamam": True, "job_id": "is-1", "is_dir": "C:/tmp/is-1", "sorgu": konu, "kaynaklar": [],
                    "sayaclar": {"ham": 1, "tekil": 1}, "ciktilar": {"rapor": "x"}, "uyarilar": [],
                    "kayitlar": [_kayit()], "indirme_sonuclari": []}

        with mock.patch.object(m.akis, "topla", side_effect=sahte_topla):
            r = m.kaynak_topla("konu", limit=999, indir=True, indirme_limiti=99, cikti="C:/tmp/is-1")
        self.assertEqual(yakalanan["limit"], 50)
        self.assertEqual(yakalanan["indirme_limiti"], 20)
        self.assertTrue(yakalanan["indir"])
        self.assertEqual((r["job_id"], r["tamam"], r["toplam_tekil"]), ("is-1", True, 1))
        self.assertIn("ciktilar", r)


class OnayTest(unittest.TestCase):
    def test_kapaliyken_reddeder(self):
        with mock.patch.dict(os.environ, {"KOVAN_MCP_ONAY": ""}, clear=False):
            with self.assertRaises(ValueError) as cm:
                m.kaynak_onayla("is", "r1", "kisisel", "gerekçe")
        self.assertIn("MCP onay kapalı", str(cm.exception))
        with mock.patch.dict(os.environ, {"KOVAN_MCP_ONAY": "0"}, clear=False):
            with self.assertRaises(ValueError):
                m.kaynak_onayla("is", "r1", "kisisel", "g")

    def test_acikken_iletir(self):
        yakalanan = {}

        def sahte_onayla(job, id, kosul, not_, **kw):
            yakalanan.update({"job": job, "id": id, "kosul": kosul, "not": not_})
            yakalanan.update(kw)
            return {"tamam": True, "id": id, "kosul": kosul, "is_dir": "C:/tmp/is"}

        with mock.patch.dict(os.environ, {"KOVAN_MCP_ONAY": "1"}, clear=False), \
                mock.patch.object(m.akis, "onayla", side_effect=sahte_onayla):
            r = m.kaynak_onayla("is", "r1", "kisisel", "yazar sitesi", indir=True)
        self.assertTrue(r["tamam"])
        self.assertEqual(yakalanan["kosul"], "kisisel")
        self.assertEqual(yakalanan["not"], "yazar sitesi")
        self.assertTrue(yakalanan["indir"])


class IsDosyasiTest(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = Path(self._t.name)
        self.job = self.tmp / "isler" / "j1"
        self.job.mkdir(parents=True)
        self.ay = Ayarlar(gelen_dir=self.tmp / "gelen", kaynak_dir=self.tmp, onbellek=False)
        self.k1 = _kayit(id="a-2024", durum="dogrulandi")
        self.k2 = _kayit(id="b-2024", baslik="Belirsiz calisma", kosul="belirsiz", hukuki_durum="bilinmiyor", lisans={})
        json_yaz(self.job / "is.json", {"job_id": "j1", "durum": "bitti", "asamalar": {}, "parametreler": {"sorgu": "x"},
                                        "sayaclar": {}, "kaynak_durumlari": [], "uyarilar": []})
        json_yaz(self.job / "durum.json", {"sorgu": "x", "tekil_kayit": 2, "kaynaklar": [],
                                           "kosul_dagilimi": {"acik": 1, "kisisel": 0, "belirsiz": 1}, "uyarilar": []})
        jsonl_yaz(self.job / "sonuclar.jsonl", [self.k1, self.k2])

    def tearDown(self):
        self._t.cleanup()

    def test_durum_ve_listele(self):
        d = m.kaynak_durum(str(self.job), ayarlar=self.ay)
        self.assertIsInstance(d, dict)
        self.assertEqual(d.get("onay_bekleyen"), 1)
        self.assertEqual(d.get("tekil_kayit"), 2)
        hepsi = m.kaynak_listele(str(self.job), ayarlar=self.ay)
        self.assertEqual({x["id"] for x in hepsi}, {"a-2024", "b-2024"})
        acik = m.kaynak_listele(str(self.job), kosul="acik", ayarlar=self.ay)
        self.assertEqual([x["id"] for x in acik], ["a-2024"])
        bekleyen = m.kaynak_listele(str(self.job), durum="planlandi", ayarlar=self.ay)
        self.assertEqual([x["id"] for x in bekleyen], ["b-2024"])
        with self.assertRaises(ValueError):
            m.kaynak_listele(str(self.job), kosul="yok", ayarlar=self.ay)

    def test_olmayan_is(self):
        with self.assertRaises(FileNotFoundError):
            m.kaynak_durum("olmayan-is", ayarlar=self.ay)


class CliTest(unittest.TestCase):
    def test_yardim_ve_stdio_hata(self):
        betik = str(KOK / "scripts" / "kaynak_toplama" / "mcp_araclari.py")
        cp = subprocess.run([sys.executable, betik, "--yardim"], cwd=str(KOK), capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=30)
        self.assertEqual(cp.returncode, 0, cp.stderr)
        for ad in ("kaynak_ara", "kaynak_topla", "kaynak_onayla"):
            self.assertIn(ad, cp.stdout)
        cp2 = subprocess.run([sys.executable, betik], input='{"arac":"olmayan_arac","parametreler":{}}\n',
                             cwd=str(KOK), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        satirlar = [s for s in (cp2.stdout or "").splitlines() if s.strip()]
        self.assertTrue(satirlar, cp2.stderr)
        j = json.loads(satirlar[-1])
        self.assertIn("hata", j)


if __name__ == "__main__":
    unittest.main()

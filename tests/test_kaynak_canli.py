# -*- coding: utf-8 -*-
"""Canlı smoke testleri (opt-in): yalnız KOVAN_CANLI_TEST=1 iken çalışır.

Varsayılan test koşusunda tamamen atlanır; ağa çıkmaz, gerçek D:\\kovan yollarına yazmaz.
Çalıştırma: KOVAN_CANLI_TEST=1 python -m unittest tests.test_kaynak_canli -v
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "scripts"))

from kaynak_toplama import akis  # noqa: E402
from kaynak_toplama.ayarlar import Ayarlar  # noqa: E402


@unittest.skipUnless(os.environ.get("KOVAN_CANLI_TEST") == "1", "canlı testler opt-in (KOVAN_CANLI_TEST=1)")
class CanliSmokeTest(unittest.TestCase):
    def test_kaynaklar_bilgisi_ve_kucuk_arama(self):
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            ay = Ayarlar(gelen_dir=tmp / "gelen", kaynak_dir=tmp / "kt", eposta="test@example.org",
                         onbellek=False, yerel_test_izin=False)
            bilgi = akis.kaynaklar_bilgisi(ayarlar=ay)
            self.assertEqual(len(bilgi["kaynaklar"]), 21)  # D29: 16 + 5 yeni adaptör
            self.assertEqual(sum(1 for k in bilgi["kaynaklar"] if k["varsayilan"]), 21)

            sonuc = akis.ara("microplastics", kaynaklar=["crossref", "arxiv", "europepmc"], limit=2,
                             zenginlestir_et=False, onbellek=False, ayarlar=ay)
            self.assertTrue(sonuc["tamam"])
            self.assertEqual([r["anahtar"] for r in sonuc["kaynaklar"]], ["crossref", "arxiv", "europepmc"])
            for r in sonuc["kaynaklar"]:
                self.assertIn("tamam", r)
                self.assertIn("hata", r)
            crossref = sonuc["kaynaklar"][0]
            self.assertTrue(crossref["tamam"], crossref.get("hata") or crossref.get("ipucu"))
            self.assertGreaterEqual(len(crossref["kayitlar"]), 1)
            self.assertGreaterEqual(len(sonuc["kayitlar"]), 1)
            for k in sonuc["kayitlar"]:
                self.assertIn(k.kosul, ("acik", "kisisel", "belirsiz"))
            # dosya yazılmadı (iş klasörü/gelen oluşmadı)
            self.assertFalse((tmp / "kt").exists())
            self.assertFalse((tmp / "gelen").exists())

    def test_yeni_bes_adaptor_canli_smoke(self):
        """D30: Wikisource, Figshare, Dryad, OSF, OAPEN/DOAB — opt-in canlı smoke (≥1 kayıt veya anlamlı hata)."""
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            ay = Ayarlar(gelen_dir=tmp / "gelen", kaynak_dir=tmp / "kt", eposta="test@example.org",
                         onbellek=False, yerel_test_izin=False)
            sonuc = akis.ara("microplastics", kaynaklar=["wikisource", "figshare", "dryad", "osf"], limit=2,
                             zenginlestir_et=False, onbellek=False, ayarlar=ay)
            self.assertTrue(sonuc["tamam"])
            self.assertEqual([r["anahtar"] for r in sonuc["kaynaklar"]], ["wikisource", "figshare", "dryad", "osf"])
            for r in sonuc["kaynaklar"]:
                self.assertTrue(r["tamam"], f"{r['anahtar']}: {r.get('hata')} | {r.get('ipucu')}")
                self.assertGreaterEqual(len(r["kayitlar"]), 1, r["anahtar"])
            # OAPEN/DOAB: OAI-PMH'da anahtar kelime araması yok; yaygın kelimeyle ilk sayfa yerelde süzülür
            r2 = akis.ara("open", kaynaklar=["oapen_doab"], limit=2, zenginlestir_et=False, onbellek=False,
                          ayarlar=ay)
            self.assertTrue(r2["tamam"])
            self.assertTrue(r2["kaynaklar"][0]["tamam"], r2["kaynaklar"][0].get("hata"))
            self.assertGreaterEqual(len(r2["kaynaklar"][0]["kayitlar"]), 1)
            self.assertFalse((tmp / "kt").exists())
            self.assertFalse((tmp / "gelen").exists())


if __name__ == "__main__":
    unittest.main()

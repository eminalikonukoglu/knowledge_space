# -*- coding: utf-8 -*-
"""KOVAN - marker_dilimli (dilimli OCR araci) birim testleri.

Model / GPU / Docker GEREKTIRMEZ: yalnizca saf fonksiyonlar (aralik hesabi,
sayfa ayirici cozumleme, KOVAN sayfa isareti uretme/normallestirme, dilim
birlestirme, bos dilim, RAM plani, mod secimi) ve `--help` / hatali cagri
cikis kodlari test edilir.

Kosu: python -m unittest tests.test_marker_dilimli -v
"""
import os
import subprocess
import sys
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

# Test surecinde kovan_paths RAM bekcisi baslamasin (limit .env'den gelebilir).
os.environ.setdefault("KOVAN_RAM_LIMIT_BEKCI", "0")

import marker_dilimli as md  # noqa: E402

SEP = md.SAYFA_AYIRICI


def S(*pid_ve_metin):
    """[{pid}SEP + metin ...] dizgisini kisa yoldan kurar."""
    return "".join(f"{{{pid}}}{SEP}\n{metin}\n\n" for pid, metin in pid_ve_metin)


class DilimSinirlariTest(unittest.TestCase):
    def test_tam_bolunme(self):
        self.assertEqual(md.dilim_sinirlari(0, 9, 5), [(0, 4), (5, 9)])

    def test_artan_kalan(self):
        self.assertEqual(md.dilim_sinirlari(0, 11, 5), [(0, 4), (5, 9), (10, 11)])

    def test_tek_dilim_araligi_asar(self):
        self.assertEqual(md.dilim_sinirlari(5, 10, 25), [(5, 10)])

    def test_tek_sayfa(self):
        self.assertEqual(md.dilim_sinirlari(7, 7, 1), [(7, 7)])

    def test_naval_420_sayfa_25lik(self):
        aralik = md.dilim_sinirlari(0, 419, 25)
        self.assertEqual(len(aralik), 17)                 # ceil(420/25)
        self.assertEqual(aralik[0], (0, 24))
        self.assertEqual(aralik[-1], (400, 419))          # son dilim 20 sayfa
        self.assertEqual(aralik[-2], (375, 399))
        # sayfalar tam kapsanir, kesisim yok, sira artan
        sayfalar = [p for a, b in aralik for p in range(a, b + 1)]
        self.assertEqual(sayfalar, list(range(420)))
        for a, b in aralik[:-1]:
            self.assertEqual(b - a + 1, 25)

    def test_hatali_girdiler(self):
        with self.assertRaises(ValueError):
            md.dilim_sinirlari(0, 10, 0)
        with self.assertRaises(ValueError):
            md.dilim_sinirlari(-1, 10, 5)
        with self.assertRaises(ValueError):
            md.dilim_sinirlari(10, 5, 5)


class SayfaAyiriciTest(unittest.TestCase):
    def test_paginate_ciktisi_cozulur(self):
        ham = S((5, "Birinci sayfa metni"), (6, "Ikinci sayfa"), (7, ""))
        self.assertEqual(md.sayfa_ayirici_ayikla(ham), [
            (5, "Birinci sayfa metni"), (6, "Ikinci sayfa"), (7, "")])

    def test_ilk_ayiricidan_onceki_artik_atilir(self):
        ham = "artik baslik\n" + S((0, "Govde"))
        self.assertEqual(md.sayfa_ayirici_ayikla(ham), [(0, "Govde")])

    def test_ayirici_yoksa_bos(self):
        self.assertEqual(md.sayfa_ayirici_ayikla("duz metin, ayirici yok"), [])
        self.assertEqual(md.sayfa_ayirici_ayikla(""), [])
        self.assertEqual(md.sayfa_ayirici_ayikla(None), [])

    def test_sayfa_sirasi_korunur(self):
        ham = S((10, "on"), (11, "onbir"), (12, "oniki"))
        self.assertEqual([p for p, _ in md.sayfa_ayirici_ayikla(ham)], [10, 11, 12])


class DilimBirlestirTest(unittest.TestCase):
    def test_baslik_ve_sayfa_isaretleri(self):
        dilimler = [
            (0, S((0, "Alpha"), (1, "Beta"))),
            (2, S((2, "Gamma"))),
        ]
        beklenen = ("# kitap\n\n"
                    "<!-- s.1 -->\nAlpha\n\n"
                    "<!-- s.2 -->\nBeta\n\n"
                    "<!-- s.3 -->\nGamma\n")
        self.assertEqual(md.dilim_md_birlestir(dilimler, baslik="kitap"), beklenen)

    def test_basliksiz_dogrudan_isaretle_baslar(self):
        out = md.dilim_md_birlestir([(0, S((0, "Alpha")))])
        self.assertEqual(out, "<!-- s.1 -->\nAlpha\n")

    def test_dilim_basi_dogru_sayfaya_oturur(self):
        # navaldaki gibi: 25'lik dilimler; ikinci dilim 25..49 -> s.26 ile baslar
        out = md.dilim_md_birlestir([(25, S((25, "yirmi alti"), (49, "elli"))),
                                     (50, S((50, "elli bir")))], baslik="b")
        self.assertEqual(md.kovan_isaret_sayilari(out), [26, 50, 51])
        self.assertIn("<!-- s.26 -->\nyirmi alti", out)
        self.assertIn("<!-- s.50 -->\nelli", out)

    def test_bos_dilim_hicbir_sey_katmaz(self):
        self.assertEqual(md.dilim_md_birlestir([(0, "")], baslik="x"), "# x\n")
        self.assertEqual(md.dilim_md_birlestir([(0, "   \n\t\n")], baslik="x"), "# x\n")
        self.assertEqual(md.dilim_md_birlestir([(0, ""), (0, None)]), "")
        self.assertEqual(md.dilim_md_birlestir([], baslik="x"), "# x\n")
        self.assertEqual(md.dilim_md_birlestir([], baslik=None), "")

    def test_bos_dilim_digerlerini_etkilemez(self):
        out = md.dilim_md_birlestir([(0, ""), (5, S((5, "Bes"))), (10, "  ")], baslik="b")
        self.assertEqual(out, "# b\n\n<!-- s.6 -->\nBes\n")

    def test_ayirici_yoksa_dilim_basi_tek_isaret(self):
        out = md.dilim_md_birlestir([(25, "Sadece duz metin")], baslik="b")
        self.assertEqual(out, "# b\n\n<!-- s.26 -->\nSadece duz metin\n")

    def test_bos_sayfa_isareti_korunur(self):
        ham = f"{{0}}{SEP}\n\n{{1}}{SEP}\nMetin\n"
        out = md.dilim_md_birlestir([(0, ham)])
        self.assertEqual(out, "<!-- s.1 -->\n\n<!-- s.2 -->\nMetin\n")

    def test_mevcut_kovan_isaretleri_normallestirilir(self):
        # Daha once KOVAN isaretiyle yazilmis dilim md'si tekrar verilirse:
        # baslik atilir, isaretler kanonik bicime doner, ikinci isaret eklenmez.
        ham = "# eski baslik\n\n<!--s.5-->\nBesinci\n\n<!--   s.6   -->\nAltinci\n"
        out = md.dilim_md_birlestir([(4, ham)], baslik=None)
        self.assertEqual(out, "<!-- s.5 -->\nBesinci\n\n<!-- s.6 -->\nAltinci\n")
        self.assertEqual(md.kovan_isaretleri_normallestir("a <!--s.5--> b <!--  s.12 -->"),
                         "a <!-- s.5 --> b <!-- s.12 -->")

    def test_yerel_sifirdan_baslayan_page_id_ilk_sayfaya_kaydirilir(self):
        # Ayirici icindeki page_id 0'dan basliyorsa (yerel numaralama) ilk_sayfa eklenir.
        out = md.dilim_md_birlestir([(10, S((0, "A"), (1, "B")))])
        self.assertEqual(md.kovan_isaret_sayilari(out), [11, 12])

    def test_eksik_page_id_gercek_numarayi_korur(self):
        # Marker bir sayfayi tamamen atlarsa (7 yok) sonraki sayfalar kaymaz.
        out = md.dilim_md_birlestir([(5, S((5, "A"), (6, "B"), (8, "D")))])
        self.assertEqual(md.kovan_isaret_sayilari(out), [6, 7, 9])
        self.assertEqual(md.eksik_sayfalar(out, 5, 8), [8])   # 0-tabanli 7 -> s.8 yok

    def test_ust_uste_binen_dilimler_birlesir(self):
        out = md.dilim_md_birlestir([
            (0, S((0, "A"), (1, "B1"))),
            (1, S((1, "B2"), (2, "C"))),
        ])
        self.assertEqual(out, "<!-- s.1 -->\nA\n\n<!-- s.2 -->\nB1\n\nB2\n\n<!-- s.3 -->\nC\n")

    def test_geri_giden_sayfa_bloklari_atlanir(self):
        out = md.dilim_md_birlestir([(2, S((2, "X"))), (0, S((0, "Y"), (3, "Z")))])
        self.assertEqual(out, "<!-- s.3 -->\nX\n\n<!-- s.4 -->\nZ\n")

    def test_kovan_isaretleri_ayikla(self):
        metin = "onbilgi\n<!-- s.1 -->\nBir\n<!--s.2-->\nIki\n<!--  s.3  -->"
        self.assertEqual(md.kovan_isaretleri_ayikla(metin),
                         [(1, "Bir"), (2, "Iki"), (3, "")])
        self.assertEqual(md.kovan_isaretleri_ayikla("isaret yok"), [])


class EksikVeOzetTest(unittest.TestCase):
    def test_isaret_sayilari(self):
        self.assertEqual(md.kovan_isaret_sayilari("<!-- s.1 --> a <!-- s.3 --> b"), [1, 3])
        self.assertEqual(md.kovan_isaret_sayilari(""), [])

    def test_eksik_sayfalar(self):
        metin = "<!-- s.1 -->\na\n<!-- s.3 -->\nb\n<!-- s.5 -->\nc\n"
        self.assertEqual(md.eksik_sayfalar(metin, 0, 4), [2, 4])
        self.assertEqual(md.eksik_sayfalar(metin, 0, 2), [2])
        self.assertEqual(md.eksik_sayfalar("<!-- s.1 -->", 0, 0), [])

    def test_aralik_ozeti(self):
        self.assertEqual(md.aralik_ozeti([1, 2, 3, 7, 9, 10]), "1-3, 7, 9-10")
        self.assertEqual(md.aralik_ozeti([]), "")
        self.assertEqual(md.aralik_ozeti([4]), "4")
        self.assertEqual(md.aralik_ozeti([4, 4, 5]), "4-5")

    def test_aralik_ozeti_kisaltma(self):
        cok = list(range(1, 80, 2))                       # 40 tek sayi -> 40 aralik
        ozet = md.aralik_ozeti(cok, en_fazla=5)
        self.assertTrue(ozet.endswith("(+35 aralik)"))
        self.assertEqual(ozet.count(","), 5)


class RamPlaniTest(unittest.TestCase):
    def test_tahmini_ram(self):
        self.assertEqual(md.tahmini_ram_gb(25, taban_gb=1.6, sayfa_basi_gb=0.05), 2.85)
        self.assertEqual(md.tahmini_ram_gb(0, taban_gb=1.6, sayfa_basi_gb=0.05), 1.6)
        self.assertEqual(md.tahmini_ram_gb(-3, taban_gb=1.6, sayfa_basi_gb=0.05), 1.6)

    def test_limit_altinda_uygun(self):
        p = md.ram_plani(25, limit_gb=4.0, bos_gb=10.0, taban_gb=1.6, sayfa_basi_gb=0.05)
        self.assertTrue(p["uygun"])
        self.assertEqual(p["onerilen_dilim"], 25)
        self.assertEqual(p["tahmini_gb"], 2.85)
        self.assertIn("uygun", p["mesaj"])

    def test_limit_asilinca_dilim_kucultulur(self):
        p = md.ram_plani(50, limit_gb=4.0, bos_gb=10.0, taban_gb=1.6, sayfa_basi_gb=0.05,
                         min_dilim=4)
        self.assertFalse(p["uygun"])
        self.assertEqual(p["tahmini_gb"], 4.1)
        self.assertEqual(p["onerilen_dilim"], 48)          # (4.0-1.6)//0.05
        self.assertIn("onerilen dilim 48", p["mesaj"])

    def test_min_dilim_tabani_ve_istenenden_buyuk_onerilmez(self):
        p = md.ram_plani(2, limit_gb=1.0, taban_gb=1.6, sayfa_basi_gb=0.05, min_dilim=4)
        self.assertFalse(p["uygun"])
        self.assertEqual(p["onerilen_dilim"], 2)           # istenen dilimden buyuk onerilmez
        p2 = md.ram_plani(100, limit_gb=1.0, taban_gb=1.6, sayfa_basi_gb=0.05, min_dilim=4)
        self.assertEqual(p2["onerilen_dilim"], 4)          # en fazla min_dilim'e kadar

    def test_limitsiz_ama_bos_ram_yetersiz(self):
        p = md.ram_plani(25, limit_gb=None, bos_gb=1.0, taban_gb=1.6, sayfa_basi_gb=0.05)
        self.assertFalse(p["uygun"])
        self.assertEqual(p["onerilen_dilim"], 25)
        self.assertIn("bos RAM", p["mesaj"])
        p2 = md.ram_plani(25, limit_gb=None, bos_gb=None, taban_gb=1.6, sayfa_basi_gb=0.05)
        self.assertTrue(p2["uygun"])
        self.assertIn("limitsiz", p2["mesaj"])

    def test_varsayilan_sabitler_makul(self):
        self.assertGreater(md.TABAN_RAM_GB, 0.5)
        self.assertGreater(md.SAYFA_BASI_RAM_GB, 0)
        self.assertEqual(md.ram_plani(25)["tahmini_gb"],
                         md.tahmini_ram_gb(25))


class ModCozTest(unittest.TestCase):
    def test_auto_cihaza_gore(self):
        self.assertEqual(md.mod_coz("auto", "cuda"), "balanced")
        self.assertEqual(md.mod_coz("auto", "cuda:0"), "balanced")
        self.assertEqual(md.mod_coz("auto", "cpu"), "fast")
        self.assertEqual(md.mod_coz(None, "cpu"), "fast")
        self.assertEqual(md.mod_coz("", "cuda"), "balanced")

    def test_acik_mod_korunur(self):
        self.assertEqual(md.mod_coz("FAST", "cuda"), "fast")
        self.assertEqual(md.mod_coz("balanced", "cpu"), "balanced")
        self.assertEqual(md.mod_coz("vllm", "cuda"), "vllm")

    def test_bilinmeyen_mod(self):
        with self.assertRaises(ValueError):
            md.mod_coz("sihirli", "cuda")


class CliTest(unittest.TestCase):
    SCRIPT = SCRIPTS / "marker_dilimli.py"

    def _env(self):
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env["KOVAN_RAM_LIMIT_BEKCI"] = "0"
        env["KOVAN_RAM_LIMIT_GB"] = "0"
        return env

    def test_help_calisir_ve_aciklayicidir(self):
        r = subprocess.run([sys.executable, str(self.SCRIPT), "--help"], cwd=str(RUNTIME),
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=self._env(), timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        for parca in ("--dilim", "--ilk-sayfa", "--son-sayfa", "--out", "--devam",
                      "KOVAN", "page_range", "<!-- s.N -->"):
            self.assertIn(parca, r.stdout)

    def test_olmayan_pdf_hata_kodu(self):
        r = subprocess.run([sys.executable, str(self.SCRIPT), "boyle_bir_pdf_yok.pdf",
                            "--out", os.path.join(os.environ.get("TEMP", "."), "x.md")],
                           cwd=str(RUNTIME), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=self._env(), timeout=120)
        self.assertEqual(r.returncode, 1)
        self.assertIn("PDF bulunamadi", r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)

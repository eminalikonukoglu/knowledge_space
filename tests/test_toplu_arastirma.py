# -*- coding: utf-8 -*-
"""Toplu metin → adımlar → kuyruk (adimlama.py, toplu_arastirma.py) testleri — ağ ve LLM yok."""
import json
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import adimlama as ad  # noqa: E402
import toplama as tp  # noqa: E402
import toplu_arastirma as ta  # noqa: E402
import test_toplama as tt  # noqa: E402

GENIS = json.dumps({"terimler": [{"tr": "sapma sönümleyici", "en": "yaw damper", "es": ["yaw stability augmentation"]}],
                    "konular": [{"ad": "Temel", "sorgu": "yaw damper; dutch roll"}]})


def _llm(m):
    if "anahtar terimleri ayıkla" in m:
        return GENIS
    if "ilk turunda" in m:
        return '{"sorgular": ["washout filter design", "yaw damper", "tek"]}'
    return '{"1": 3, "2": 3, "3": 3, "4": 3, "5": 3}'


class AdimlamaTestleri(unittest.TestCase):
    def _b(self, m, sor=None):
        return ad.adimlara_bol(m, sor)

    def test_numarali_alt_madde_ve_baglam(self):
        r = self._b("Bunları araştır:\n1. LQR kontrol\n   - Q seçimi\n2) **INDI**: artımlı\n\n3. MPC\n\nHepsi güncel olsun.")
        self.assertEqual([a["baslik"] for a in r["adimlar"]], ["LQR kontrol", "INDI", "MPC"])
        self.assertIn("Q seçimi", r["adimlar"][0]["metin"])
        self.assertIn("Hepsi güncel", r["baglam"])
        self.assertEqual(r["yontem"], "madde")

    def test_basliklar_maddelere_onek_olur(self):
        r = self._b("# Uçuş\n## Kararlılık\n- phugoid\n- dutch roll\n## Kontrol\nPID ve LQR")
        self.assertEqual(r["baslik"], "Uçuş")
        self.assertEqual([a["metin"] for a in r["adimlar"]],
                         ["Kararlılık: phugoid", "Kararlılık: dutch roll", "Kontrol\nPID ve LQR"])

    def test_tek_baslik_butunun_adidir(self):
        r = self._b("# İHA Kitaplığı\n1. LQR\n2. MPC")
        self.assertEqual((r["baslik"], [a["metin"] for a in r["adimlar"]]), ("İHA Kitaplığı", ["LQR", "MPC"]))
        r = self._b("## A\n- x\n## B\n- y")                      # eş düzey başlıklar ad değil, önektir
        self.assertEqual([a["metin"] for a in r["adimlar"]], ["A: x", "B: y"])

    def test_satir_listesi_ve_tekrar(self):
        r = self._b("kanat profili\nrüzgar tüneli\nKanat profili")
        self.assertEqual(([a["baslik"] for a in r["adimlar"]], r["yontem"]), (["kanat profili", "rüzgar tüneli"], "satir"))

    def test_duz_metin_llm_ve_llm_yoksa_paragraf(self):
        m = "Kanat profili seçimi düşük hızda önemlidir ve incelenmelidir. " * 3 + "\n\n" + "Batarya yönetimi ele alınmalıdır. " * 4
        r = self._b(m, lambda i: {"baslik": "B", "adimlar": [{"baslik": "x", "metin": "x metni"}, {"baslik": "y"}]})
        self.assertEqual((r["yontem"], r["baslik"], [a["metin"] for a in r["adimlar"]]), ("llm", "B", ["x metni", "y"]))

        def yok(i):
            raise RuntimeError()
        self.assertEqual((self._b(m, yok)["yontem"], len(self._b(m, yok)["adimlar"])), ("paragraf", 2))

    def test_uzun_madde_kesilmez_bolunur(self):
        cumle = [f"cumle{i} burada bitiyor." for i in range(400)]
        r = self._b("- " + " ".join(cumle) + "\n- kisa")
        hepsi = " ".join(a["metin"] for a in r["adimlar"])
        self.assertTrue(all(f"cumle{i} " in hepsi for i in range(400)))
        self.assertTrue(all(len(a["metin"]) <= ad.ADIM_KAR for a in r["adimlar"]))

    def test_sinirlar(self):
        for m in ("", "  \n", "x" * (ad.EN_COK_METIN + 1), "\n".join(f"- konu {i}" for i in range(ad.EN_COK_ADIM + 1))):
            with self.assertRaises(ValueError):
                self._b(m)

    def test_terimler(self):
        t = ad.terimler('INDI (Incremental Nonlinear Dynamic Inversion) ve "gain scheduling" ile F-16 için LQR; ör. (2020)')
        for x in ("INDI", "Incremental Nonlinear Dynamic Inversion", "gain scheduling", "F-16", "LQR"):
            self.assertIn(x, t)
        self.assertNotIn("2020", t)
        self.assertNotIn("Nonlinear Dynamic Inversion", t)
        self.assertEqual(ad.terimler("BUNLARI HEMEN ARAŞTIR"), [])


class GenisletmeTestleri(unittest.TestCase):
    def test_atlanan_terim_geri_eklenir(self):
        g = ta.genisletme_coz(json.loads(GENIS), "INDI ve yaw damper", "INDI")
        self.assertEqual(g["anahtar_kelimeler"][0], "INDI")
        son = g["konular"][-1]
        self.assertEqual(son["ad"], "Metindeki terimler")
        self.assertIn("INDI yaw damper", son["sorgu"])          # tek başına kısaltma alanıyla aranır
        self.assertIn("yaw stability augmentation", son["sorgu"])

    def test_bozuk_cevap(self):
        for d in ({}, {"konular": "x"}, {"konular": [None, {"ad": 3, "sorgu": "a b"}]}):
            with self.assertRaises(ValueError):
                ta.genisletme_coz(d, "b", "m")

    def test_sorgular_konulara_donusumlu_dagilir(self):
        k = [{"ad": "A", "sorgu": "a1; a2; a3"}, {"ad": "B", "sorgu": "b1; b2"}]
        self.assertEqual([x["sorgu"] for x in ta.donusumlu(k)], ["a1", "b1", "a2", "b2", "a3"])
        self.assertEqual(len(ta.donusumlu(k, 3)), 3)


class KuyrukTestleri(tt.Temel):
    ADIMLAR = [{"baslik": "Birinci", "metin": "yaw damper"}, {"baslik": "İkinci", "metin": "dutch roll"}]

    def _kur(self, llm=_llm, ara=None):
        self.icerik["4"] = "Dutch Roll Analysis by Bob Jones"
        self.sorulan = []

        def varsayilan(s, g):
            self.sorulan.append(s)
            return iter([dict(e) for e in self.eserler])
        return self._top(llm, ara=ara or varsayilan)

    def test_adimlar_tek_korpusta_toplanir(self):
        t = self._kur()
        t.toplu_baslat("Büyük Kitaplık", self.ADIMLAR, hedef="yeni")
        t.bekle(30)
        d = t.durum()
        self.assertEqual([a["durum"] for a in d["plan"]["adimlar"]], ["bitti", "bitti"])
        self.assertEqual((d["plan"]["durum"], d["plan"]["petek"]), ("bitti", "buyuk-kitaplik"))
        y = self.sp.parent / "buyuk-kitaplik"
        adlar = sorted(p.name for p in (y / "inbox").iterdir())
        self.assertIn("yaw-damper-design.pdf", adlar)
        self.assertNotIn("dutch-roll-analysis.pdf", adlar)             # lisansı belirsiz: onaysız inmez
        self.assertEqual(len(adlar), len(set(adlar)))
        self.assertEqual(sorted(p.name for p in self.sp.parent.iterdir()), ["buyuk-kitaplik", "petek"])   # adım başına korpus açılmaz
        self.assertIn("washout filter design", self.sorulan)           # bulunanlardan ikinci tur
        # onay bekleyenler kuyruk bitince tek listede, tekrarsız
        self.assertEqual(d["aktif"]["durum"], "onay")
        bek = [c["eser"] for c in d["bulunanlar"]]
        self.assertEqual(bek.count("Dutch Roll Analysis"), 1)
        t.indir([c["id"] for c in d["bulunanlar"] if c["eser"] == "Dutch Roll Analysis"])
        t.bekle(20)
        self.assertTrue((y / "inbox" / "dutch-roll-analysis.pdf").is_file())
        t.kapat()
        self.assertIsNone(t.durum()["plan"])

    def test_adim_hatasi_kuyrugu_durdurmaz_yeniden_denenir(self):
        bozuk = [True]

        def llm(m):
            if "ADIM: Birinci" in m and bozuk[0]:
                return None
            return _llm(m)
        t = self._kur(llm)
        t.toplu_baslat("K", self.ADIMLAR, hedef="yeni")
        t.bekle(30)
        self.assertEqual([a["durum"] for a in t.durum()["plan"]["adimlar"]], ["hata", "bitti"])
        self.assertIn("anahtar kelime", t.durum()["plan"]["adimlar"][0]["not"])
        bozuk[0] = False
        t.toplu_devam()
        t.bekle(30)
        self.assertEqual([a["durum"] for a in t.durum()["plan"]["adimlar"]], ["bitti", "bitti"])

    def test_durdur_kapanma_ve_devam(self):
        basladi, birak = threading.Event(), threading.Event()

        def ara(s, g):
            basladi.set()
            birak.wait(10)
            return iter([dict(e) for e in self.eserler])
        t = self._kur(ara=ara)
        t.toplu_baslat("K", self.ADIMLAR, hedef="yeni")
        self.assertTrue(basladi.wait(10))
        for f in (t.kapat, t.toplu_devam):
            with self.assertRaises(tp.ToplamaHatasi):
                f()
        self.assertTrue(t.baslat("Tekil", tt.KONULAR)["sirada"])
        u = self._kur()                                                  # panel kapanıp açılmış gibi
        self.assertEqual((u.durum()["plan"]["durum"], [a["durum"] for a in u.durum()["plan"]["adimlar"]]),
                         ("durdu", ["bekliyor", "bekliyor"]))
        t.durdur()
        birak.set()
        t.bekle(20)
        self.assertEqual(t.durum()["plan"]["durum"], "durdu")
        self.assertTrue(t.toplu_baslat("Sonraki", self.ADIMLAR)["sirada"])     # duran kuyruğun üzerine yazılmaz
        t.toplu_cikar("2")
        t.toplu_devam()
        t.bekle(30)
        d = t.durum()
        self.assertEqual(([a["durum"] for a in d["plan"]["adimlar"]], d["plan"]["durum"]), (["bitti"], "bitti"))
        self.assertEqual([s["konu"] for s in d["sira"]], ["Tekil", "Sonraki"])
        t.kapat()
        t.bekle(20)
        self.assertEqual((t.durum()["aktif"]["konu"], t.durum()["plan"]), ("Tekil", None))
        t.kapat()
        t.bekle(30)
        self.assertEqual(t.durum()["plan"]["baslik"], "Sonraki")

    def test_disk_azsa_baslamadan_durur(self):
        t = self._kur()
        with mock.patch.object(ta.shutil, "disk_usage", return_value=mock.Mock(free=1e9)):
            t.toplu_baslat("K", self.ADIMLAR)
            t.bekle(20)
        self.assertEqual(t.durum()["plan"]["durum"], "durdu")
        self.assertIn("GB kaldı", t.durum()["gunluk"][0]["metin"])

    def test_gecersiz_istek(self):
        t = self._kur()
        for ek in ([], None, [{"baslik": ""}], [{"baslik": "x"}] * (ad.EN_COK_ADIM + 1)):
            with self.assertRaises(tp.ToplamaHatasi):
                t.toplu_baslat("K", ek)
        with self.assertRaises(tp.ToplamaHatasi):
            t.toplu_baslat("K", self.ADIMLAR, hedef="../x")


class HttpTestleri(tt.HttpTestleri):
    test_komutlar = test_hedefsiz_istek_yeni_korpus_ister = test_korpus_secimi = test_yabanci_site_reddedilir = None

    def test_adimla_ve_baslat(self):
        self.srv.toplama = self._top(_llm)
        kod, y = self._post("/api/adimla", {"metin": "1. LQR kontrol\n2. MPC"})
        self.assertEqual((kod, [a["terimler"] for a in y["plan"]["adimlar"]]), (200, [["LQR"], ["MPC"]]))
        self.assertEqual(self._post("/api/adimla", {"metin": 3})[0], 409)
        self.assertEqual(self._post("/api/adimla", {"metin": "- " + "ş" * 1700 + "\n- " + "x " * 40000})[0], 409)
        kod, y = self._post("/api/toplama", {"islem": "toplu_baslat", "baslik": "T", "adimlar": y["plan"]["adimlar"]})
        self.assertEqual((kod, y["toplama"]["plan"]["hedef"], len(y["toplama"]["plan"]["adimlar"])), (200, "yeni", 2))
        self.srv.toplama.bekle(30)
        self.assertEqual(self._post("/api/toplama", {"islem": "toplu_devam"})[0], 409)


if __name__ == "__main__":
    unittest.main()

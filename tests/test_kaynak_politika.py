# -*- coding: utf-8 -*-
"""Politika motoru testleri — L1–L14 karar tablosu, onay akışı, bayraklar."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from kaynak_toplama import kara_liste as kl  # noqa: E402
from kaynak_toplama import politika as pol  # noqa: E402
from kaynak_toplama.kayit import Kayit  # noqa: E402


def _yasak_host(onek: str, uzanti: str = "bz") -> str:
    """kara_liste.YASAK_DESENLER içindeki '<onek>.*' desenini somut bir alan adına çevirir."""
    for d in kl.YASAK_DESENLER:
        if d == onek + ".*":
            return d[:-2] + "." + uzanti
    raise AssertionError(onek)


def _k(**kw):
    kw.setdefault("baslik", "Synthetic test record")
    return Kayit(**kw)


def _sinif(k, **kw):
    return pol.siniflandir(k, **kw)


class LisansTabloTest(unittest.TestCase):
    def _bekle(self, k, kosul, hukuki, indirilebilir=True, neden=None, paylasim=None, graf=None):
        _sinif(k)
        self.assertEqual((k.kosul, k.hukuki_durum), (kosul, hukuki), f"{k.lisans} -> {k.kosul}/{k.hukuki_durum}")
        ok, n = pol.indirilebilir_mi(k)
        self.assertEqual(ok, indirilebilir)
        if neden is not None:
            self.assertEqual(n, neden)
        if paylasim is not None:
            self.assertEqual(pol.paylasim_uygun(k), paylasim)
        if graf is not None:
            self.assertEqual(pol.graf_llm_uygun(k), graf)
        return k

    def test_l1_cc0_ve_kamu_mali(self):
        k = self._bekle(_k(lisans={"ifade": "CC0 1.0"}), "acik", "kamu_mali", paylasim=True, graf=True)
        self.assertEqual(k.lisans.get("spdx"), "CC0-1.0")
        self.assertTrue(k.lisans["ticari_izni"] and k.lisans["turev_izni"])
        self.assertFalse(k.lisans["atif_gerekli"])
        k2 = self._bekle(_k(lisans={"url": "https://creativecommons.org/publicdomain/mark/1.0/"}), "acik", "kamu_mali")
        self.assertEqual(k2.lisans.get("spdx"), "PDM-1.0")
        k3 = self._bekle(_k(lisans={"ifade": "Kamu malı (ABD) / Project Gutenberg"}), "acik", "kamu_mali")

    def test_l2_hukumet_eseri(self):
        k = self._bekle(_k(erisim_ipucu="hukumet"), "acik", "kamu_mali", paylasim=True)
        self.assertTrue(k.lisans["ticari_izni"])

    def test_l3_cc_by_ve_sa(self):
        k = self._bekle(_k(lisans={"ifade": "CC BY 4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}), "acik", "acik_erisim", paylasim=True, graf=True)
        self.assertEqual(k.lisans.get("spdx"), "CC-BY-4.0")
        self.assertTrue(k.lisans["ticari_izni"] and k.lisans["turev_izni"] and k.lisans["atif_gerekli"])
        k2 = self._bekle(_k(lisans={"ifade": "CC BY-SA 4.0"}), "acik", "acik_erisim")
        self.assertEqual(k2.lisans.get("spdx"), "CC-BY-SA-4.0")

    def test_l4_cc_by_nc(self):
        k = self._bekle(_k(lisans={"ifade": "CC BY-NC 4.0"}), "acik", "acik_erisim", paylasim=True, graf=True)
        self.assertFalse(k.lisans["ticari_izni"])
        self.assertTrue(k.lisans["turev_izni"])
        k2 = self._bekle(_k(lisans={"url": "https://creativecommons.org/licenses/by-nc-sa/4.0/"}), "acik", "acik_erisim")
        self.assertEqual(k2.lisans.get("spdx"), "CC-BY-NC-SA-4.0")
        self.assertFalse(k2.lisans["ticari_izni"])

    def test_l5_cc_by_nd_ve_nc_nd(self):
        # D27: lisans etiketi bilgi amaçlı — ND lisanslı kayıt da varsayılanda iner ve paylaşım/graf uygundur.
        k = self._bekle(_k(lisans={"ifade": "CC BY-ND 4.0"}), "belirsiz", "lisans_kisitli", indirilebilir=True,
                        neden=None, paylasim=True, graf=True)
        self.assertFalse(k.lisans["turev_izni"])
        # Eski davranış (--yalniz-acik / kisisel_dahil=False) korunur:
        self.assertEqual(pol.indirilebilir_mi(k, kisisel_dahil=False), (False, "lisans-kisitli"))
        k2 = self._bekle(_k(lisans={"ifade": "CC BY-NC-ND 4.0"}), "belirsiz", "lisans_kisitli", indirilebilir=True)
        self.assertFalse(k2.lisans["turev_izni"] or k2.lisans["ticari_izni"])
        self.assertEqual(pol.indirilebilir_mi(k2, kisisel_dahil=False), (False, "lisans-kisitli"))

    def test_l6_arxiv(self):
        k = self._bekle(_k(kaynaklar=["arxiv"], erisim_ipucu="arxiv", acik_erisim=True,
                           lisans={"url": "http://arxiv.org/licenses/nonexclusive-distrib/1.0/"}),
                        "acik", "acik_erisim", paylasim=True, graf=True)
        self.assertIn("arXiv", k.lisans.get("ifade") or "")
        self.assertIsNone(k.lisans.get("ticari_izni"))
        # arXiv + CC-BY-ND → ND kuralı (L5) baskın; D27 ile yine de iner
        k2 = self._bekle(_k(kaynaklar=["arxiv"], erisim_ipucu="arxiv", acik_erisim=True,
                            lisans={"url": "https://creativecommons.org/licenses/by-nd/4.0/"}),
                         "belirsiz", "lisans_kisitli", indirilebilir=True)
        self.assertFalse(k2.lisans["turev_izni"])
        self.assertEqual(pol.indirilebilir_mi(k2, kisisel_dahil=False), (False, "lisans-kisitli"))

    def test_l8_bronz_lisanssiz(self):
        k = self._bekle(_k(kaynaklar=["openalex"], acik_erisim=True, acik_erisim_durumu="bronze"),
                        "kisisel", "acik_erisim_lisanssiz", paylasim=True, graf=True)
        ok, neden = pol.indirilebilir_mi(k, kisisel_dahil=False)
        self.assertFalse(ok)
        self.assertEqual(neden, "yalniz-acik")

    def test_l9_lisanssiz_serbest_pdf(self):
        k = self._bekle(_k(erisim_ipucu="lisanssiz_serbest"), "kisisel", "telifli_serbest_erisim", paylasim=True)
        ok, neden = pol.indirilebilir_mi(k, kisisel_dahil=False)
        self.assertEqual((ok, neden), (False, "yalniz-acik"))

    def test_l10_onizleme(self):
        k = self._bekle(_k(erisim_ipucu="onizleme"), "belirsiz", "onizleme", indirilebilir=True, neden=None)
        self.assertEqual(pol.indirilebilir_mi(k, kisisel_dahil=False), (False, "onizleme"))

    def test_l11_odunc(self):
        k = self._bekle(_k(erisim_ipucu="odunc"), "belirsiz", "odunc_kisitli", indirilebilir=True, neden=None)
        self.assertEqual(pol.indirilebilir_mi(k, kisisel_dahil=False), (False, "odunc"))

    def test_l12_abonelik(self):
        k = self._bekle(_k(acik_erisim=False), "belirsiz", "abonelik_gerekli", indirilebilir=True, neden=None)
        self.assertEqual(pol.indirilebilir_mi(k, kisisel_dahil=False), (False, "abonelik"))

    def test_l13_bilinmiyor(self):
        k = self._bekle(_k(), "belirsiz", "bilinmiyor", indirilebilir=True, neden=None, paylasim=True, graf=True)
        self.assertEqual(pol.indirilebilir_mi(k, kisisel_dahil=False), (False, "lisans-bilinmiyor"))
        self._bekle(_k(lisans={"ifade": "All rights reserved"}), "belirsiz", "bilinmiyor", indirilebilir=True)
        # D27 kabul: belirsiz lisanslı kayıt varsayılan indirilebilir; paylaşım/graf uygun
        self.assertEqual(pol.indirilebilir_mi(k), (True, None))
        self.assertTrue(pol.paylasim_uygun(k) and pol.graf_llm_uygun(k))

    def test_l14_kara_liste_politika_disi(self):
        k = self._bekle(_k(url=f"https://{_yasak_host('lib' + 'gen')}/index.php?req=x", acik_erisim=True,
                           lisans={"ifade": "CC BY 4.0"}), "belirsiz", "politika_disi",
                        indirilebilir=False, neden="politika-disi-alan-adi", paylasim=False, graf=False)
        self.assertIn("politika_disi_desen", k.lisans)
        k2 = _k(dosyalar=[{"url": f"https://{_yasak_host('sci-' + 'hub', 'ist')}/10.1/x", "bicim": "pdf", "acik": True}])
        _sinif(k2)
        self.assertEqual(k2.hukuki_durum, "politika_disi")

    def test_coklu_lisans_cakismasi(self):
        k = _k(lisans={"ifade": "CC BY 4.0", "url": "https://creativecommons.org/licenses/by-nc/4.0/"})
        _sinif(k)
        self.assertEqual((k.kosul, k.hukuki_durum), ("belirsiz", "lisans_kisitli"))
        self.assertTrue(k.lisans.get("cakisma"))
        self.assertTrue(k.lisans["ifade"].startswith("çoklu:"))
        self.assertIn("lisans çelişkisi", k.notlar)
        ok, neden = pol.indirilebilir_mi(k)
        self.assertEqual((ok, neden), (True, None))  # D27: varsayılan lisans nedeniyle ret yok
        self.assertEqual(pol.indirilebilir_mi(k, kisisel_dahil=False), (False, "lisans-kisitli"))
        self.assertTrue(pol.paylasim_uygun(k) and pol.graf_llm_uygun(k))

    def test_idempotent(self):
        k = _k(lisans={"ifade": "CC BY 4.0"})
        _sinif(k)
        once = (k.kosul, k.hukuki_durum, dict(k.lisans))
        _sinif(k)
        self.assertEqual((k.kosul, k.hukuki_durum, k.lisans), once)

    def test_lisans_analizleri(self):
        self.assertEqual([a["spdx"] for a in pol.lisans_analizleri("cc by")], ["CC-BY-4.0"])
        self.assertEqual([a["spdx"] for a in pol.lisans_analizleri("CC BY-NC-ND 4.0")], ["CC-BY-NC-ND-4.0"])
        self.assertEqual([a["spdx"] for a in pol.lisans_analizleri("https://creativecommons.org/publicdomain/zero/1.0/")], ["CC0-1.0"])
        self.assertEqual(pol.lisans_analizleri("All rights reserved"), [])
        self.assertEqual(len(pol.lisans_analizleri("CC BY 4.0 ve CC BY-NC 4.0")), 2)
        # sürüm korunur; sürümsüz varsayılan 4.0
        self.assertEqual([a["spdx"] for a in pol.lisans_analizleri("https://creativecommons.org/licenses/by/3.0/")],
                         ["CC-BY-3.0"])
        # SPDX/OSI açık lisansları (MIT, Apache, BSD, MPL, OGL, GPL ailesi) tanınır
        for metin, spdx in (("MIT License", "MIT"), ("MIT", "MIT"), ("Apache License 2.0", "Apache-2.0"),
                            ("apache-2.0", "Apache-2.0"), ("BSD-3-Clause", "BSD-3-Clause"), ("BSD 2-Clause", "BSD-2-Clause"),
                            ("MPL-2.0", "MPL-2.0"), ("Open Government Licence v3.0", "OGL-3.0"),
                            ("GNU General Public License v3.0", "GPL-3.0"), ("LGPL-3.0", "LGPL-3.0"),
                            ("AGPL-3.0", "AGPL-3.0"), ("Etalab-2.0", "Etalab-2.0")):
            self.assertEqual([a["spdx"] for a in pol.lisans_analizleri(metin)], [spdx], metin)
        self.assertEqual(pol.lisans_analizleri("submit an article"), [])

    def test_spdx_lisanslari_acik_sayilir(self):
        for ifade, spdx in (("MIT License", "MIT"), ("Apache-2.0", "Apache-2.0"), ("BSD-3-Clause", "BSD-3-Clause"),
                            ("MPL-2.0", "MPL-2.0"), ("OGL-3.0", "OGL-3.0")):
            k = _k(lisans={"ifade": ifade}, acik_erisim=True, kaynaklar=["zenodo"])
            _sinif(k)
            self.assertEqual((k.kosul, k.hukuki_durum), ("acik", "acik_erisim"), ifade)
            self.assertEqual(k.lisans.get("spdx"), spdx)
            self.assertTrue(k.lisans["ticari_izni"] and k.lisans["turev_izni"] and k.lisans["atif_gerekli"])


class OnayTest(unittest.TestCase):
    def _belirsiz(self):
        k = _k(url="https://example.org/x", kaynaklar=["openalex"])
        _sinif(k)
        self.assertEqual(k.kosul, "belirsiz")
        return k

    def test_kisisel_onay(self):
        k = self._belirsiz()
        y = pol.onay_uygula(k, "kisisel", "yazar sitesi, kişisel kullanım")
        self.assertEqual((y.kosul, y.hukuki_durum), ("kisisel", "telifli_serbest_erisim"))
        self.assertEqual(y.lisans["onay"]["kosul"], "kisisel")
        self.assertEqual(k.kosul, "belirsiz")  # orijinal değişmez
        # onaylı kayıt yeniden sınıflandırılınca korunur
        _sinif(y)
        self.assertEqual(y.kosul, "kisisel")

    def test_acik_onay_kanit_istege_bagli(self):
        # D27: lisans etiket bilgisi — acik onayında kanıt URL zorunluluğu kaldırıldı; onay alanı yine yazılır.
        k = self._belirsiz()
        y0 = pol.onay_uygula(k, "acik", "etiket güncellemesi: açık kabul")
        self.assertEqual((y0.kosul, y0.hukuki_durum), ("acik", "acik_erisim"))
        self.assertEqual(y0.lisans["onay"]["kosul"], "acik")
        self.assertIsNone(y0.lisans["onay"]["kanit_url"])
        self.assertTrue(pol.paylasim_uygun(y0))
        # Verilirse kanıt http(s) olmalı ve kara listede olmamalı (güvenlik denetimi sürer)
        with self.assertRaises(ValueError):
            pol.onay_uygula(k, "acik", "kanıt", kanit_url="ftp://example.org/lisans")
        with self.assertRaises(ValueError):
            pol.onay_uygula(k, "acik", "kanıt", kanit_url=f"https://{_yasak_host('lib' + 'gen')}/lisans")
        y = pol.onay_uygula(k, "acik", "yayıncı sayfası CC BY", kanit_url="https://creativecommons.org/licenses/by/4.0/")
        self.assertEqual((y.kosul, y.hukuki_durum), ("acik", "acik_erisim"))
        self.assertEqual(y.lisans["onay"]["kanit_url"], "https://creativecommons.org/licenses/by/4.0/")
        self.assertTrue(pol.paylasim_uygun(y))

    def test_reddet_ve_gerekce(self):
        k = self._belirsiz()
        with self.assertRaises(ValueError):
            pol.onay_uygula(k, "kisisel", "   ")
        with self.assertRaises(ValueError):
            pol.onay_uygula(k, "bilinmeyen", "x")
        y = pol.onay_uygula(k, "reddet", "lisans kanıtı yok")
        self.assertEqual((y.kosul, y.hukuki_durum), ("belirsiz", "reddedildi"))
        # D27: reddedildi etiketi de varsayılan indirmeyi engellemez; --yalniz-acik eski davranışı korur
        self.assertEqual(pol.indirilebilir_mi(y), (True, None))
        self.assertEqual(pol.indirilebilir_mi(y, kisisel_dahil=False), (False, "reddedildi"))

    def test_kara_liste_her_iki_modda_engel(self):
        k = _k(url=f"https://{_yasak_host('lib' + 'gen')}/x.pdf", acik_erisim=True, lisans={"ifade": "CC BY 4.0"})
        _sinif(k)
        self.assertEqual((k.kosul, k.hukuki_durum), ("belirsiz", "politika_disi"))
        self.assertEqual(pol.indirilebilir_mi(k), (False, "politika-disi-alan-adi"))
        self.assertEqual(pol.indirilebilir_mi(k, kisisel_dahil=False), (False, "politika-disi-alan-adi"))
        self.assertFalse(pol.paylasim_uygun(k) or pol.graf_llm_uygun(k))

    def test_politika_disi_onaylanamaz(self):
        k = _k(url=f"https://{_yasak_host('we' + 'lib', 'gl')}/md5/x")
        _sinif(k)
        with self.assertRaises(ValueError):
            pol.onay_uygula(k, "kisisel", "olmaz")


if __name__ == "__main__":
    unittest.main()

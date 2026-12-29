# -*- coding: utf-8 -*-
"""KOVAN - B1: hibrit yonlendirici rr esigi otomatik kalibrasyonu testleri.

Torch/model/GPU GEREKTIRMEZ:
  - oneri_hesapla / siniflandir / sonuc_uret saf fonksiyon (riya veriler),
  - hybrid_ask esik cozumleme (KOVAN_RR_ESIK env > kalibrasyon dosyasi > 0.15)
    gecici ROOT klasorleriyle,
  - ask_hibrit dal secimi retrieve_kovan/kovan_cevap/lightrag_cevap mock'lu
    (tests/test_ret_kalite.py'deki gibi).

Kosu (runtime kokunden):
  python -m unittest tests.test_esik_kalibrasyon -v
  python -m unittest tests.test_esik_kalibrasyon tests.test_ret_kalite -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import hybrid_ask as ha  # noqa: E402
import esik_kalibrasyon as ek  # noqa: E402


class EsikTestTemel(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="esik_test_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def kalibrasyon_yolu(self, root=None):
        return (root or self.tmp) / "outputs" / "logs" / "esik_kalibrasyon.json"

    def yaz_kalibrasyon(self, veri, root=None):
        p = self.kalibrasyon_yolu(root)
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(veri, str):
            p.write_text(veri, encoding="utf-8")
        else:
            p.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
        return p


# --------------------------------------------------------------------------- #
# 1) Saf oneri hesabi
# --------------------------------------------------------------------------- #
class TestOneriHesapla(unittest.TestCase):
    NATIVE = [0.40, 0.55, 0.80]
    OOD = [0.01, 0.03, 0.05]

    def test_ayrik_dagilimlar_geometrik_orta_ve_aralik(self):
        r = ek.oneri_hesapla(self.NATIVE, self.OOD, [0.05])
        self.assertTrue(r["guvenli"])
        self.assertEqual(r["guvenli_aralik"], [0.05, 0.4])
        # sqrt(0.05 * 0.40) = 0.1414... -> 0.14
        self.assertEqual(r["onerilen_esik"], 0.14)
        self.assertGreater(r["onerilen_esik"], r["max_ood"])
        self.assertLessEqual(r["onerilen_esik"], r["min_native"])
        self.assertEqual(r["uyarilar"], [])
        self.assertEqual(r["native"], {"n": 3, "min": 0.4, "p5": 0.415, "medyan": 0.55,
                                       "p95": 0.775, "max": 0.8})
        self.assertEqual(r["ood"], {"n": 3, "min": 0.01, "p5": 0.012, "medyan": 0.03,
                                    "p95": 0.048, "max": 0.05})
        self.assertEqual(r["fallback_beklenen"]["n"], 1)
        self.assertEqual(r["fallback_beklenen"]["max"], 0.05)

    def test_guvenli_aralikta_yonlendirme_ayni(self):
        r = ek.oneri_hesapla(self.NATIVE, self.OOD)
        alt, ust = r["guvenli_aralik"]
        for t in (alt + 0.001, r["onerilen_esik"], ust):
            s = ek.siniflandir(t, self.NATIVE, self.OOD)
            self.assertEqual(s["native_beklenen_native"], 3, t)
            self.assertEqual(s["native_beklenen_fallback"], 0, t)
            self.assertEqual(s["ood_fallback"], 3, t)
            self.assertEqual(s["ood_native"], 0, t)
        # alt (max_ood) disarida: t == max_ood -> OOD native'e duser
        s_alt = ek.siniflandir(alt, self.NATIVE, self.OOD)
        self.assertEqual(s_alt["ood_native"], 1)
        # ust (min_native) dahil: t == min_native -> native taraf (>=)
        s_ust = ek.siniflandir(ust, self.NATIVE, self.OOD)
        self.assertEqual(s_ust["native_beklenen_native"], 3)

    def test_dar_aralikta_yuvarlama_kirpilir(self):
        # sqrt(0.060 * 0.062) = 0.06099 -> 2 ondalik 0.06 (alt'a esit) -> araliga kirpilir
        r = ek.oneri_hesapla([0.062], [0.060])
        self.assertTrue(r["guvenli"])
        self.assertEqual(r["guvenli_aralik"], [0.06, 0.062])
        self.assertEqual(r["onerilen_esik"], 0.061)
        self.assertGreater(r["onerilen_esik"], 0.06)
        self.assertLessEqual(r["onerilen_esik"], 0.062)

    def test_ortusen_dagilimlar_guvenli_aralik_bos_uyari(self):
        r = ek.oneri_hesapla([0.20, 0.30], [0.15, 0.25])
        self.assertFalse(r["guvenli"])
        self.assertIsNone(r["onerilen_esik"])
        self.assertEqual(r["guvenli_aralik"], [])
        self.assertTrue(any("ortusuyor" in u for u in r["uyarilar"]))
        self.assertIn("ORTUSUYOR", r["karar"])
        # esitlik de ortusme sayilir (max_ood == min_native)
        r2 = ek.oneri_hesapla([0.25, 0.40], [0.10, 0.25])
        self.assertFalse(r2["guvenli"])
        self.assertIsNone(r2["onerilen_esik"])
        self.assertEqual(r2["guvenli_aralik"], [])

    def test_fallback_beklenen_uyarisi(self):
        # native [0.30,0.50], ood [0.04] -> sqrt(0.012)=0.1095 -> 0.11
        r = ek.oneri_hesapla([0.30, 0.50], [0.04], [0.20])
        self.assertTrue(r["guvenli"])
        self.assertEqual(r["onerilen_esik"], 0.11)
        self.assertTrue(any("fallback_beklenen" in u for u in r["uyarilar"]))
        # ac002 benzeri dusuk rr esik altinda kalirsa uyari yok
        r2 = ek.oneri_hesapla([0.30, 0.50], [0.04], [0.06])
        self.assertTrue(r2["guvenli"])
        self.assertEqual(r2["uyarilar"], [])

    def test_yetersiz_veri(self):
        for nat, ood in (([], [0.01]), ([0.5], []), ([], [])):
            with self.subTest(nat=nat, ood=ood):
                r = ek.oneri_hesapla(nat, ood)
                self.assertFalse(r["guvenli"])
                self.assertIsNone(r["onerilen_esik"])
                self.assertEqual(r["guvenli_aralik"], [])
                self.assertTrue(r["uyarilar"])

    def test_deterministik_ve_girdiden_bagimsiz_sira(self):
        a = ek.oneri_hesapla([0.80, 0.40, 0.55], [0.05, 0.01, 0.03], [0.05])
        b = ek.oneri_hesapla([0.40, 0.55, 0.80], [0.01, 0.03, 0.05], [0.05])
        self.assertEqual(a, b)
        # 4+ ondalik girdiler 4 ondaliga yuvarlanir
        c = ek.oneri_hesapla([0.80004, 0.40001, 0.54999], [0.05004, 0.01001, 0.03])
        self.assertEqual(c["onerilen_esik"], a["onerilen_esik"])
        self.assertEqual(c["guvenli_aralik"], a["guvenli_aralik"])

    def test_siniflandir_sayilari(self):
        s = ek.siniflandir(0.15, [0.26, 0.80], [0.005], [0.06])
        self.assertEqual(s["in_domain_native"], 2)
        self.assertEqual(s["in_domain_fallback"], 1)
        self.assertEqual(s["native_beklenen_native"], 2)
        self.assertEqual(s["native_beklenen_fallback"], 0)
        self.assertEqual(s["fallback_beklenen_native"], 0)
        self.assertEqual(s["fallback_beklenen_fallback"], 1)
        self.assertEqual(s["ood_fallback"], 1)
        self.assertEqual(s["ood_native"], 0)

    def test_sonuc_uret_json_semasi(self):
        in_rows = [
            {"id": "q1", "soru": "alan ici soru", "onceki_motor": "KOVAN-native",
             "grup": "native_beklenen", "rr": 0.40, "ilk_kaynak": "kitap-a s.1-1"},
            {"id": "ac002", "soru": "fallback sorusu", "onceki_motor": "LightRAG-fallback",
             "grup": "fallback_beklenen", "rr": 0.06, "ilk_kaynak": "kitap-b s.2-2"},
        ]
        ood_rows = [{"kategori": "genel", "soru": "hava nasil?", "rr": 0.02,
                     "ilk_kaynak": "kitap-c s.3-3"}]
        s = ek.sonuc_uret(in_rows, ood_rows, space="TEST")
        self.assertEqual(s["space"], "TEST")
        self.assertEqual(s["mevcut_esik"], 0.15)
        self.assertEqual(s["onerilen_esik"], 0.09)  # sqrt(0.02*0.40)=0.0894
        self.assertEqual(s["guvenli_aralik"], [0.02, 0.4])
        self.assertEqual(s["guvenli"], True)
        self.assertEqual(s["in_domain"]["n"], 2)
        self.assertEqual(s["in_domain"]["native_beklenen"], [0.40])
        self.assertEqual(s["in_domain"]["fallback_beklenen"], [0.06])
        self.assertEqual(s["in_domain"]["min"], 0.4)
        self.assertEqual(s["in_domain"]["max"], 0.4)
        self.assertEqual(s["in_domain"]["medyan"], 0.4)
        self.assertEqual(s["ood"]["n"], 1)
        self.assertEqual(s["ood"]["max"], 0.02)
        self.assertEqual(s["ood"]["sorgular"][0]["soru"], "hava nasil?")
        self.assertEqual(s["ood"]["sorgular"][0]["rr"], 0.02)
        self.assertIn("karar", s)
        self.assertIn("tarih", s)
        self.assertFalse(s["yonlendirme_degisir_mi"])
        self.assertEqual(s["mevcut_esik_analizi"]["in_domain_native"], 1)
        self.assertEqual(s["mevcut_esik_analizi"]["in_domain_fallback"], 1)
        self.assertEqual(s["mevcut_esik_analizi"]["ood_fallback"], 1)
        json.dumps(s)  # serialize edilebilir
        md = ek.markdown_rapor(s)
        self.assertIn("q1", md)
        self.assertIn("hava nasil?", md)


# --------------------------------------------------------------------------- #
# 2) hybrid_ask esik cozumleme: env > kalibrasyon dosyasi > 0.15
# --------------------------------------------------------------------------- #
class TestEsikCozumleme(EsikTestTemel):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {"KOVAN_RR_ESIK": ""})
        p.start()
        self.addCleanup(p.stop)

    def test_varsayilan_0_15(self):
        self.assertEqual(ha.RR_ESIK, 0.15)
        self.assertEqual(ha.esik_coz(self.tmp), (0.15, "varsayilan"))
        self.assertIsNone(ha.kalibrasyon_esigi(self.tmp))
        with mock.patch.object(ha, "ROOT", self.tmp):
            self.assertEqual(ha.etkin_esik(), 0.15)

    def test_kalibrasyon_dosyasi_okunur(self):
        self.yaz_kalibrasyon({"onerilen_esik": 0.123, "karar": "x"})
        self.assertEqual(ha.kalibrasyon_esigi(self.tmp), 0.123)
        self.assertEqual(ha.esik_coz(self.tmp), (0.123, "kalibrasyon"))
        self.assertEqual(ha.etkin_esik(self.tmp), 0.123)
        # ROOT uzerinden (ask_hibrit'in kullandigi yol)
        with mock.patch.object(ha, "ROOT", self.tmp):
            self.assertEqual(ha.etkin_esik(), 0.123)

    def test_env_override_en_ustte(self):
        self.yaz_kalibrasyon({"onerilen_esik": 0.12})
        with mock.patch.dict(os.environ, {"KOVAN_RR_ESIK": "0.5"}):
            self.assertEqual(ha.esik_coz(self.tmp), (0.5, "env"))
            self.assertEqual(ha.etkin_esik(self.tmp), 0.5)
        # gecersiz env -> dosyaya duser
        with mock.patch.dict(os.environ, {"KOVAN_RR_ESIK": "abc"}):
            self.assertEqual(ha.esik_coz(self.tmp), (0.12, "kalibrasyon"))
        with mock.patch.dict(os.environ, {"KOVAN_RR_ESIK": "nan"}):
            self.assertEqual(ha.esik_coz(self.tmp), (0.12, "kalibrasyon"))
        # bos env -> dosyaya duser; dosya yoksa varsayilan
        self.assertEqual(ha.esik_coz(self.tmp), (0.12, "kalibrasyon"))
        self.assertEqual(ha.esik_coz(self.tmp / "yok"), (0.15, "varsayilan"))

    def test_bozuk_veya_gecersiz_json_varsayilana_duser(self):
        bozuklar = (
            "{bozuk json",
            "",
            "[]",
            '"sadece metin"',
            '{"onerilen_esik": "abc"}',
            '{"onerilen_esik": null}',
            '{"onerilen_esik": true}',
            '{"onerilen_esik": 0.9}',
            '{"onerilen_esik": 0.001}',
            '{"onerilen_esik": -0.2}',
            '{"onerilen_esik": NaN}',
            '{"onerilen_esik": Infinity}',
            '{"baslik": "onerilen_esik yok"}',
            '{"onerilen_esik": [0.12]}',
        )
        for icerik in bozuklar:
            with self.subTest(icerik=icerik):
                self.yaz_kalibrasyon(icerik)
                self.assertIsNone(ha.kalibrasyon_esigi(self.tmp))
                self.assertEqual(ha.esik_coz(self.tmp), (0.15, "varsayilan"))
        # dosya yerine klasor -> sessizce varsayilan
        p = self.kalibrasyon_yolu()
        p.unlink()
        p.mkdir(parents=True)
        self.assertEqual(ha.esik_coz(self.tmp), (0.15, "varsayilan"))

    def test_sinir_degerler_kabul_edilir(self):
        for deger in (0.02, 0.50):
            with self.subTest(deger=deger):
                self.yaz_kalibrasyon({"onerilen_esik": deger})
                self.assertEqual(ha.etkin_esik(self.tmp), deger)

    def test_import_bozuk_dosyada_cokmez(self):
        # Alt surec: KOVAN_SPACE = gecici space (bozuk kalibrasyon JSON'u ile);
        # import + etkin_esik() hata vermemeli, 0.15'e dusmeli.
        self.yaz_kalibrasyon("{bozuk json")
        env = dict(os.environ)
        env.pop("KOVAN_RR_ESIK", None)
        env["KOVAN_SPACE"] = str(self.tmp)
        env["PYTHONPATH"] = str(SCRIPTS) + os.pathsep + env.get("PYTHONPATH", "")
        env["PYTHONIOENCODING"] = "utf-8"
        code = "import hybrid_ask as ha\nprint(ha.etkin_esik())\nprint(ha.esik_coz()[1])\n"
        r = subprocess.run([sys.executable, "-c", code], env=env, cwd=str(RUNTIME),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip().splitlines(), ["0.15", "varsayilan"])
        # gecerli JSON ile ayni surec akisi kalibre esigi verir
        self.yaz_kalibrasyon({"onerilen_esik": 0.2})
        r2 = subprocess.run([sys.executable, "-c", code], env=env, cwd=str(RUNTIME),
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=120)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertEqual(r2.stdout.strip().splitlines(), ["0.2", "kalibrasyon"])


# --------------------------------------------------------------------------- #
# 3) ask_hibrit dal secimi: etkin esik (mock'lu; model yuklenmez)
# --------------------------------------------------------------------------- #
class TestAskHibritEsik(EsikTestTemel):
    META = {"book": "flight-dynamics-principles", "p0": 10, "p1": 12}
    LR_ANLAMLI = "Sağlanan bağlamda bu konu şöyle açıklanabilir; kaynaklar yeterlidir [1]."

    def _calistir(self, rr, env_esik="", dosya_esik=None, dosya_icerik=None):
        if dosya_icerik is not None:
            self.yaz_kalibrasyon(dosya_icerik)
        elif dosya_esik is not None:
            self.yaz_kalibrasyon({"onerilen_esik": dosya_esik})
        hits = [(self.META, rr)]
        kovan_mock = mock.Mock(return_value=("native cevap [K1].", 2.0))
        lr_mock = mock.Mock(return_value=(self.LR_ANLAMLI, 1.0))
        with mock.patch.dict(os.environ, {"KOVAN_RR_ESIK": env_esik}), \
                mock.patch.object(ha, "ROOT", self.tmp), \
                mock.patch.object(ha, "retrieve_kovan", return_value=(hits, 0.3)), \
                mock.patch.object(ha, "kovan_cevap", kovan_mock), \
                mock.patch.object(ha, "lightrag_cevap", lr_mock), \
                mock.patch.object(ha.time, "sleep"):
            # Dalga 1 (H3): bu testler LightRAG dalinin esik cozumlemesini sinar (acikca istege bagli).
            r = ha.ask_hibrit("test sorusu", motor="lightrag")
        return r, kovan_mock, lr_mock

    def test_kalibrasyon_0_2_iken_rr_0_18_fallback(self):
        r, kovan_mock, lr_mock = self._calistir(0.18, dosya_esik=0.2)
        self.assertEqual(r["motor"], "LightRAG-fallback")
        self.assertTrue(r["fallback"])
        self.assertAlmostEqual(r["best_rr"], 0.18)
        self.assertEqual(r["etiket"], "[MOTOR: LightRAG-fallback (en iyi rr=0.18)]")
        kovan_mock.assert_not_called()
        lr_mock.assert_called_once()

    def test_kalibrasyon_0_1_iken_rr_0_18_native(self):
        r, kovan_mock, lr_mock = self._calistir(0.18, dosya_esik=0.1)
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertFalse(r["fallback"])
        self.assertEqual(r["etiket"], "[MOTOR: KOVAN-native]")
        self.assertEqual(r["text"], "native cevap [K1].")
        kovan_mock.assert_called_once()
        lr_mock.assert_not_called()

    def test_env_override_dosyayi_ezer(self):
        # dosya 0.05 -> rr 0.18 native olurdu; env 0.2 -> fallback
        r, kovan_mock, lr_mock = self._calistir(0.18, env_esik="0.2", dosya_esik=0.05)
        self.assertEqual(r["motor"], "LightRAG-fallback")
        kovan_mock.assert_not_called()
        lr_mock.assert_called_once()
        # dosya 0.40 -> rr 0.18 fallback olurdu; env 0.1 -> native
        r2, kovan_mock2, lr_mock2 = self._calistir(0.18, env_esik="0.1", dosya_esik=0.40)
        self.assertEqual(r2["motor"], "KOVAN-native")
        kovan_mock2.assert_called_once()
        lr_mock2.assert_not_called()

    def test_esitlik_native_taraf(self):
        r, kovan_mock, lr_mock = self._calistir(0.18, dosya_esik=0.18)
        self.assertEqual(r["motor"], "KOVAN-native")
        kovan_mock.assert_called_once()
        lr_mock.assert_not_called()

    def test_varsayilan_0_15_dosya_yokken(self):
        r, kovan_mock, lr_mock = self._calistir(0.12)
        self.assertEqual(r["motor"], "LightRAG-fallback")
        self.assertTrue(r["fallback"])
        kovan_mock.assert_not_called()
        lr_mock.assert_called_once()
        r2, kovan_mock2, lr_mock2 = self._calistir(0.15)
        self.assertEqual(r2["motor"], "KOVAN-native")
        kovan_mock2.assert_called_once()
        lr_mock2.assert_not_called()

    def test_bozuk_json_varsayilan_davranis(self):
        r, kovan_mock, lr_mock = self._calistir(0.12, dosya_icerik="{bozuk")
        self.assertEqual(r["motor"], "LightRAG-fallback")
        kovan_mock.assert_not_called()
        lr_mock.assert_called_once()
        r2, kovan_mock2, _ = self._calistir(0.15, dosya_icerik="{bozuk")
        self.assertEqual(r2["motor"], "KOVAN-native")
        kovan_mock2.assert_called_once()


# --------------------------------------------------------------------------- #
# D36: --petek/--space parametresi (hedef petek; her petek kendi eşiği/ayar seti)
# --------------------------------------------------------------------------- #
class TestPetekParametresi(EsikTestTemel):
    def test_argv_petek_ayristirma(self):
        self.assertIsNone(ek._argv_petek([]))
        self.assertIsNone(ek._argv_petek(["--limit", "5", "--out", "x.json"]))
        self.assertEqual(ek._argv_petek(["--petek", "difuzyon-modelleri"]), "difuzyon-modelleri")
        self.assertEqual(ek._argv_petek(["--space", "C:/x/y"]), "C:/x/y")
        self.assertEqual(ek._argv_petek(["--petek=abc", "--limit", "1"]), "abc")
        self.assertEqual(ek._argv_petek(["--space=C:/a b"]), "C:/a b")

    def test_petek_ayarla_globalleri_ve_env_gunceller(self):
        petek = self.tmp / "x-petek"
        (petek / "eval").mkdir(parents=True)
        (petek / "config.yaml").write_text("slug: x-petek\n", encoding="utf-8")
        eski = {k: getattr(ek, k) for k in ("ROOT", "OUT_VARSAYILAN", "EVAL_MD_VARSAYILAN", "SORULAR_VARSAYILAN")}
        eski_env = os.environ.get("KOVAN_SPACE")
        try:
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("KOVAN_SPACE", None)
                with mock.patch.object(ek.kp, "spaces_dir", return_value=self.tmp):
                    secili = ek.petek_ayarla(["--petek", "x-petek"])
                self.assertEqual(secili, petek.resolve())
                self.assertEqual(Path(os.environ["KOVAN_SPACE"]), petek.resolve())
                self.assertEqual(ek.ROOT, petek.resolve())
                self.assertEqual(ek.OUT_VARSAYILAN, petek.resolve() / "outputs" / "logs" / "esik_kalibrasyon.json")
                self.assertEqual(ek.EVAL_MD_VARSAYILAN, petek.resolve() / "outputs" / "testler" / "hibrit_eval.md")
                # --petek yok → hiçbir şey değişmez
                once = ek.ROOT
                self.assertIsNone(ek.petek_ayarla(["--limit", "2"]))
                self.assertEqual(ek.ROOT, once)
        finally:
            for k, v in eski.items():
                setattr(ek, k, v)
            if eski_env is None:
                os.environ.pop("KOVAN_SPACE", None)
            else:
                os.environ["KOVAN_SPACE"] = eski_env

    def test_main_petek_yolu_disi_kabul_eder(self):
        # argparse --petek/--space kabul eder (--help çıkmadan; geçersiz yol → kalibrasyon değil, ayar)
        petek = self.tmp / "p2"
        petek.mkdir()
        (petek / "config.yaml").write_text("slug: p2\n", encoding="utf-8")
        eski = {k: getattr(ek, k) for k in ("ROOT", "OUT_VARSAYILAN", "EVAL_MD_VARSAYILAN", "SORULAR_VARSAYILAN")}
        eski_env = os.environ.get("KOVAN_SPACE")
        try:
            with mock.patch.object(ek, "olc", side_effect=AssertionError("eksik --questions ile olc çağrılmamalı")):
                with self.assertRaises(SystemExit) as cm:
                    ek.main(["--space", str(petek), "--questions", str(self.tmp / "yok.yaml")])
                self.assertNotEqual(cm.exception.code, 0)
                self.assertEqual(ek.ROOT, petek.resolve())
        finally:
            for k, v in eski.items():
                setattr(ek, k, v)
            if eski_env is None:
                os.environ.pop("KOVAN_SPACE", None)
            else:
                os.environ["KOVAN_SPACE"] = eski_env


if __name__ == "__main__":
    unittest.main(verbosity=2)

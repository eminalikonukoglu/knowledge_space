# -*- coding: utf-8 -*-
"""Otonom işleyici testleri — sahte komut çalıştırıcı, gerçek alt süreç yok."""
import io
import json
import os
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import otonom_isleyici as oi  # noqa: E402


class SahteCalistirici:
    """komut_calistir enjeksiyonu: adına göre davranış; çağrıları kaydeder."""

    def __init__(self, davranis=None):
        self.cagrilar = []
        self.davranis = davranis or {}

    def __call__(self, komut, timeout):
        ad = Path(komut[1]).name if len(komut) > 1 else ""
        self.cagrilar.append({"ad": ad, "komut": list(komut), "timeout": timeout})
        fn = self.davranis.get(ad)
        if callable(fn):
            return fn(komut)
        if isinstance(fn, tuple):
            return fn
        return (0, "ok", "")


class Temel(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = Path(self._t.name)
        self.space = self.tmp / "petek"
        (self.space / "inbox").mkdir(parents=True)
        (self.space / "outputs" / "logs").mkdir(parents=True)
        self.inbox = self.space / "inbox"
        self.calistirici = SahteCalistirici()

    def tearDown(self):
        self._t.cleanup()

    def _d(os=None, **kw):
        pass

    def _isleyici(self, **kw):
        return oi.OtonomIsleyici(self.space, komut_calistir=self.calistirici, poll=0.5, **kw)

    def _dosya(self, ad="a.pdf"):
        p = self.inbox / ad
        p.write_bytes(b"%PDF-1.4 deneme")
        return p

    def _korpus_zip_uret(self, _komut):
        z = self.space / "outputs" / "korpus" / "petek-korpus.zip"
        z.parent.mkdir(parents=True, exist_ok=True)
        z.write_bytes(b"PK\x05\x06" + b"\0" * 18)
        return (0, "korpus ok", "")

    def _arastirma(self, konu="Gizli (Latent) İletişim", aktif=True):
        d = self.space / "outputs" / "collecting"
        d.mkdir(parents=True, exist_ok=True)
        veri = {"aktif": ({"konu": konu, "durum": "bitti"} if aktif else None), "gunluk": [], "adaylar": []}
        (d / "arastirma.json").write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")


class YardimciTest(Temel):
    def test_bekleyen_say(self):
        self.assertEqual(oi.bekleyen_say(self.inbox), 0)
        self._dosya("a.pdf")
        self._dosya("b.pdf")
        (self.inbox / ".gizli").write_text("x")
        (self.inbox / "_red").mkdir()
        (self.inbox / "_red" / "x.pdf").write_text("x")
        (self.inbox / "klasor").mkdir()
        (self.inbox / "klasor" / "ic.pdf").write_text("x")
        self.assertEqual(oi.bekleyen_say(self.inbox), 3)
        self.assertEqual(oi.bekleyen_say(self.tmp / "yok"), 0)

    def test_aktif_sorgu_ve_gecmis(self):
        self.assertIsNone(oi.aktif_sorgu(self.space))
        self._arastirma("Gizli İletişim")
        self.assertEqual(oi.aktif_sorgu(self.space), "Gizli İletişim")
        self._arastirma(None, aktif=False)
        self._arastirma("Gizli İletişim", aktif=False)
        g = self.space / "outputs" / "collecting" / "gecmis"
        g.mkdir(parents=True, exist_ok=True)
        (g / "eski.json").write_text(json.dumps({"aktif": {"konu": "Arşiv Sorgusu"}}, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(oi.aktif_sorgu(self.space), "Arşiv Sorgusu")

    def test_pid_alive(self):
        self.assertTrue(oi.pid_alive(os.getpid()))
        self.assertFalse(oi.pid_alive(99999999))
        self.assertFalse(oi.pid_alive("abc"))
        self.assertFalse(oi.pid_alive(0))

    def test_grinder_calisiyor_kilit(self):
        self.assertFalse(oi.grinder_calisiyor(self.space))
        logs = self.space / "outputs" / "logs"
        (logs / "grind.lock").write_text(json.dumps({"pid": os.getpid()}), encoding="utf-8")
        self.assertTrue(oi.grinder_calisiyor(self.space))
        (logs / "grind.lock").write_text(json.dumps({"pid": 99999999}), encoding="utf-8")
        self.assertFalse(oi.grinder_calisiyor(self.space))


class TekTurTest(Temel):
    def test_bekleyen_yoksa_atlar(self):
        o = self._isleyici()
        r = o.tek_tur()
        self.assertTrue(r["tamam"])
        self.assertIn("bekleyen yok", r["atlandi"])
        self.assertEqual(self.calistirici.cagrilar, [])
        self.assertEqual(o.durum()["son_durum"], "bekliyor")

    def test_tam_akis_grind_pack_korpus(self):
        self._dosya("a.pdf")
        self._arastirma("Gizli (Latent) İletişim")
        self.calistirici.davranis = {
            "kovan_grind.py": lambda k: ((self.inbox / "a.pdf").unlink(), (0, "grind ok", ""))[1],
            "korpus_paketi.py": self._korpus_zip_uret,
        }
        o = self._isleyici()
        r = o.tek_tur()
        self.assertTrue(r["tamam"], r)
        adlar = [c["ad"] for c in self.calistirici.cagrilar]
        self.assertEqual(adlar, ["kovan_grind.py", "space_pack.py", "korpus_paketi.py"])
        grind = self.calistirici.cagrilar[0]["komut"]
        self.assertEqual(grind[2:6], ["--space", str(self.space), "--inbox", str(self.inbox)])
        d = o.durum()
        self.assertEqual(d["son_durum"], "bitti")
        self.assertFalse(d["aktif"])
        self.assertEqual(d["sorgu"], "Gizli (Latent) İletişim")
        self.assertEqual(d["adimlar"]["grind"]["durum"], "bitti")
        self.assertEqual(d["adimlar"]["pack"]["durum"], "bitti")
        self.assertEqual(d["adimlar"]["korpus"]["durum"], "bitti")
        self.assertEqual(d["adimlar"]["korpus"]["zip"]["ad"], "petek-korpus.zip")
        self.assertEqual(d["son_tur"]["sorgu"], "Gizli (Latent) İletişim")
        self.assertTrue((self.space / "outputs" / "logs" / "otonom_isleyici.json").is_file())
        olaylar = (self.space / "outputs" / "logs" / "otonom_isleyici.jsonl").read_text(encoding="utf-8")
        self.assertIn("basladi", olaylar)
        self.assertIn("bitti", olaylar)

    def test_tur_boyu_korpusla_buyur(self):
        self.assertEqual(oi.tur_boyu(self.space), oi.TUR_BASINA)
        for i in range(4 * oi.TUR_BASINA + 40):
            (self.space / "cleaned" / str(i)).mkdir(parents=True)
        self.assertEqual(oi.tur_boyu(self.space), oi.TUR_BASINA + 10)

    def test_sirada_eser_varken_taze_paket_yeniden_uretilmez(self):
        self._korpus_zip_uret(None)
        zip_yolu = self.space / "outputs" / "korpus" / "petek-korpus.zip"
        o = self._isleyici()
        for sirada, yas, uretilir in ((True, 60, False), (True, oi.KORPUS_ARASI + 60, True), (False, 60, True)):
            self.calistirici.cagrilar.clear()
            self._dosya("b.pdf") if sirada else (self.inbox / "b.pdf").unlink()
            os.utime(zip_yolu, (time.time() - yas,) * 2)
            adimlar = {}
            self.assertIsNone(o._pack_korpus(adimlar))
            self.assertEqual("korpus_paketi.py" in [c["ad"] for c in self.calistirici.cagrilar], uretilir, (sirada, yas))
            self.assertEqual(adimlar["korpus"]["zip"]["ad"], "petek-korpus.zip")

    def test_uzun_hatanin_sonu_kalir(self):
        k = oi.OtonomIsleyici._kisa("Traceback (most recent call last):\n" + "  satir\n" * 90 + "OSError: asil neden")
        self.assertTrue(k.startswith("…") and k.endswith("OSError: asil neden") and len(k) == 240)
        self.assertEqual(oi.OtonomIsleyici._kisa("a\n b"), "a b")

    def test_grind_stage_timeout_env_ile_aktarilir(self):
        import os
        self._dosya("a.pdf")
        self.calistirici.davranis = {
            "kovan_grind.py": lambda k: ((self.inbox / "a.pdf").unlink(), (0, "ok", ""))[1],
        }
        with mock.patch.dict(os.environ, {"KOVAN_OTONOM_GRIND_TIMEOUT": "43200"}, clear=False):
            o = self._isleyici(otomatik_korpus=False)
            r = o.tek_tur()
        self.assertTrue(r["tamam"], r)
        k = self.calistirici.cagrilar[0]
        self.assertEqual(k["ad"], "kovan_grind.py")
        i = k["komut"].index("--stage-timeout")
        self.assertEqual(k["komut"][i + 1], "43200")
        self.assertEqual(k["timeout"], 43200.0)

    def test_korpus_yok_yalniz_grind(self):
        self._dosya("a.pdf")
        self.calistirici.davranis = {
            "kovan_grind.py": lambda k: ((self.inbox / "a.pdf").unlink(), (0, "ok", ""))[1],
        }
        o = self._isleyici(otomatik_korpus=False)
        r = o.tek_tur()
        self.assertTrue(r["tamam"])
        self.assertEqual([c["ad"] for c in self.calistirici.cagrilar], ["kovan_grind.py"])
        self.assertIsNone(o.durum()["adimlar"]["pack"])

    def test_grind_hatasi_pack_calismaz(self):
        self._dosya("a.pdf")
        self.calistirici.davranis = {"kovan_grind.py": (2, "", "marker çöktü")}
        o = self._isleyici()
        r = o.tek_tur()
        self.assertFalse(r["tamam"])
        self.assertEqual(r["asama"], "grind")
        self.assertEqual([c["ad"] for c in self.calistirici.cagrilar], ["kovan_grind.py"])
        d = o.durum()
        self.assertEqual(d["son_durum"], "hata")
        self.assertEqual(d["ardisik_hata"], 1)
        self.assertEqual(d["bekleme_sn"], 30)
        self.assertIn("marker çöktü", d["son_hata"])

    def test_grind_ikinci_tur_ilerleme(self):
        self._dosya("a.pdf")
        self._dosya("b.pdf")
        say = {"n": 0}

        def grind(_k):
            say["n"] += 1
            if say["n"] == 1:
                (self.inbox / "a.pdf").unlink()
                return (0, "1/2", "")
            (self.inbox / "b.pdf").unlink()
            return (0, "2/2", "")
        self.calistirici.davranis = {"kovan_grind.py": grind, "korpus_paketi.py": self._korpus_zip_uret}
        o = self._isleyici()
        r = o.tek_tur()
        self.assertTrue(r["tamam"], r)
        self.assertEqual(r["adimlar"]["grind"]["tur"], 2)
        adlar = [c["ad"] for c in self.calistirici.cagrilar]
        self.assertEqual(adlar, ["kovan_grind.py", "kovan_grind.py", "space_pack.py", "korpus_paketi.py"])

    def test_grind_ilerleme_yoksa_kismi_ve_geri_cekilme(self):
        self._dosya("a.pdf")
        self.calistirici.davranis = {"kovan_grind.py": (0, "hicbir sey yapmadi", "")}
        o = self._isleyici()
        r = o.tek_tur()
        self.assertFalse(r["tamam"])
        self.assertEqual([c["ad"] for c in self.calistirici.cagrilar], ["kovan_grind.py"])
        d = o.durum()
        self.assertEqual(d["son_durum"], "kismi")
        self.assertGreater(d["bekleme_sn"], 0)
        self.assertIn("işlenmeden kaldı", d["son_hata"])

    def test_pack_hatasi_korpus_yine_calisir(self):
        self._dosya("a.pdf")
        self.calistirici.davranis = {
            "kovan_grind.py": lambda k: ((self.inbox / "a.pdf").unlink(), (0, "ok", ""))[1],
            "space_pack.py": (1, "", "pack hatası"),
            "korpus_paketi.py": self._korpus_zip_uret,
        }
        o = self._isleyici()
        r = o.tek_tur()
        self.assertFalse(r["tamam"])
        self.assertEqual([c["ad"] for c in self.calistirici.cagrilar],
                         ["kovan_grind.py", "space_pack.py", "korpus_paketi.py"])
        d = o.durum()
        self.assertEqual(d["son_durum"], "kismi")
        self.assertEqual(d["adimlar"]["pack"]["durum"], "hata")
        self.assertEqual(d["adimlar"]["korpus"]["durum"], "bitti")

    def test_korpus_hatasi_kismi(self):
        self._dosya("a.pdf")
        self.calistirici.davranis = {
            "kovan_grind.py": lambda k: ((self.inbox / "a.pdf").unlink(), (0, "ok", ""))[1],
            "korpus_paketi.py": (3, "", "doğrulama hatası"),
        }
        o = self._isleyici()
        r = o.tek_tur()
        self.assertFalse(r["tamam"])
        self.assertEqual(o.durum()["son_durum"], "kismi")
        self.assertEqual(o.durum()["adimlar"]["korpus"]["rc"], 3)

    def test_grinder_zaten_calisiyorsa_atlar(self):
        self._dosya("a.pdf")
        (self.space / "outputs" / "logs" / "grind.lock").write_text(json.dumps({"pid": os.getpid()}), encoding="utf-8")
        o = self._isleyici()
        r = o.tek_tur()
        self.assertTrue(r.get("atlandi"))
        self.assertEqual(self.calistirici.cagrilar, [])

    def test_baska_surec_kilidi(self):
        self._dosya("a.pdf")
        (self.space / "outputs" / "logs" / "otonom_isleyici.lock").write_text(
            json.dumps({"pid": os.getppid(), "zaman": "x"}), encoding="utf-8")
        o = self._isleyici()
        r = o.tek_tur()
        self.assertFalse(r["tamam"])
        self.assertIn("kilit", r["atlandi"])
        self.assertEqual(self.calistirici.cagrilar, [])
        self.assertEqual(o.durum()["son_durum"], "pasif")

    def test_dongu_otomatik_calisir_ve_yeni_ogede_tekrar_doner(self):
        def grind(_k):
            for p in list(self.inbox.iterdir()):
                if p.is_file() and not p.name.startswith(("_", ".")):
                    p.unlink()
            return (0, "ok", "")

        self._dosya("a.pdf")
        self.calistirici.davranis = {"kovan_grind.py": grind, "korpus_paketi.py": self._korpus_zip_uret}
        o = self._isleyici()
        o.basla()
        try:
            son = self._bekle(lambda: o.durum()["son_durum"] == "bitti", 4.0)
            self.assertTrue(son, o.durum())
            self.assertEqual([c["ad"] for c in self.calistirici.cagrilar].count("kovan_grind.py"), 1)
            # yeni öğe → döngü ikinci turu kendiliğinden yapar
            self._dosya("b.pdf")
            son2 = self._bekle(lambda: [c["ad"] for c in self.calistirici.cagrilar].count("kovan_grind.py") >= 2
                                and o.durum()["son_durum"] == "bitti", 5.0)
            self.assertTrue(son2, o.durum())
            self.assertEqual([c["ad"] for c in self.calistirici.cagrilar].count("korpus_paketi.py"), 2)
        finally:
            o.durdur(15.0)
        self.assertFalse(o.durum()["aktif"])
        self.assertFalse((self.space / "outputs" / "logs" / "otonom_isleyici.lock").exists())

    @staticmethod
    def _bekle(kosul, sn):
        import time
        bitis = time.time() + sn
        while time.time() < bitis:
            if kosul():
                return True
            time.sleep(0.05)
        return kosul()

    def test_cli_durum_json(self):
        self._dosya("a.pdf")
        self._arastirma("Sorgu X")
        tampon = io.StringIO()
        with redirect_stdout(tampon):
            rc = oi._cli(["--space", str(self.space), "--durum"])
        self.assertEqual(rc, 0)
        d = json.loads(tampon.getvalue())
        self.assertEqual(d["bekleyen"], 1)
        self.assertEqual(d["sorgu"], "Sorgu X")
        self.assertIn("son_durum", d)

    def test_cli_inbox_yoksa_hata(self):
        bos = self.tmp / "bos"
        bos.mkdir()
        err = io.StringIO()
        from contextlib import redirect_stderr
        with redirect_stderr(err):
            rc = oi._cli(["--space", str(bos), "--tek-tur"])
        self.assertEqual(rc, 2)
        self.assertIn("inbox bulunamadı", err.getvalue())


class YarimKalanTest(Temel):
    """Yarıda kalan öğütücü turunun otomatik sürdürülmesi + durum dosyası sahipliği."""

    def _durum_yaz(self, asamalar, pid=99999999, guncelleme=None):
        st = {"cycle": 8, "current_stage": "convert", "pid": pid,
              "updated_at": guncelleme or oi._simdi(), "stages": asamalar}
        (self.space / "outputs" / "logs" / "grind_status.json").write_text(
            json.dumps(st, ensure_ascii=False), encoding="utf-8")

    def _tam_yap(self):
        self._durum_yaz({a: {"ok": True} for a in oi.ASAMA_SIRASI})

    def test_yarim_kalmis_mi(self):
        self.assertFalse(oi.yarim_kalmis_mi(self.space))
        tam = {a: {"ok": True} for a in oi.ASAMA_SIRASI}
        self._durum_yaz(tam)
        self.assertFalse(oi.yarim_kalmis_mi(self.space))
        eksik = {"intake": {"ok": True}, "verify": {"ok": True}}
        self._durum_yaz(eksik)
        self.assertTrue(oi.yarim_kalmis_mi(self.space))
        # süreç canlıysa yarım sayılmaz
        (self.space / "outputs" / "logs" / "grind.lock").write_text(json.dumps({"pid": os.getpid()}), encoding="utf-8")
        self.assertFalse(oi.yarim_kalmis_mi(self.space))
        (self.space / "outputs" / "logs" / "grind.lock").unlink()
        # eski (>24 sa) durum tetiklemez
        self._durum_yaz(eksik, guncelleme="2026-12-20T10:00:00+03:00")
        self.assertFalse(oi.yarim_kalmis_mi(self.space))
        # başarısız aşama da yarım sayılır
        bozuk = dict(tam)
        bozuk["graph"] = {"ok": False, "note": "hata"}
        self._durum_yaz(bozuk)
        self.assertTrue(oi.yarim_kalmis_mi(self.space))

    def test_eksik_asamalar(self):
        # dosya yok → []
        self.assertEqual(oi.eksik_asamalar(self.space), [])
        self._tam_yap()
        self.assertEqual(oi.eksik_asamalar(self.space), [])
        self._durum_yaz({"intake": {"ok": True}, "verify": {"ok": True}})
        self.assertEqual(oi.eksik_asamalar(self.space), ["convert", "vector", "graph", "norm", "cards", "pack"])
        bozuk = {a: {"ok": True} for a in oi.ASAMA_SIRASI}
        bozuk["graph"] = {"ok": False, "note": "hata"}
        self._durum_yaz(bozuk)
        self.assertEqual(oi.eksik_asamalar(self.space), ["graph"])
        self._durum_yaz({})
        self.assertEqual(oi.eksik_asamalar(self.space), [])

    def test_tek_tur_eksik_asamalari_stages_ile_calistirir(self):
        self._dosya("a.pdf")
        self._durum_yaz({"intake": {"ok": True}, "verify": {"ok": True}})

        def grind(komut):
            (self.inbox / "a.pdf").unlink()
            # kovan_grind.write_status yalnız o turda koşan aşamaları yazar
            self._durum_yaz({"convert": {"ok": True}, "vector": {"ok": True}, "graph": {"ok": True},
                             "norm": {"ok": True}, "cards": {"ok": True}, "pack": {"ok": True},
                             "status": {"ok": True}})
            return (0, "ok", "")

        self.calistirici.davranis = {"kovan_grind.py": grind, "korpus_paketi.py": self._korpus_zip_uret}
        o = self._isleyici()
        r = o.tek_tur()
        self.assertTrue(r["tamam"], r)
        grind_c = [c for c in self.calistirici.cagrilar if c["ad"] == "kovan_grind.py"][0]
        i = grind_c["komut"].index("--stages")
        self.assertEqual(grind_c["komut"][i + 1], "convert,vector,graph,norm,cards,pack,status")
        # kısmi koşudan sonra önceki ok aşamalar (intake, verify) korunur; yarım tur algısı biter
        self.assertEqual(oi.eksik_asamalar(self.space), [])
        self.assertFalse(oi.yarim_kalmis_mi(self.space))
        st = json.loads((self.space / "outputs" / "logs" / "grind_status.json").read_text(encoding="utf-8"))
        self.assertTrue(all(st["stages"][a]["ok"] for a in oi.ASAMA_SIRASI))

    def test_tek_tur_tam_status_stages_eklemez(self):
        self._dosya("a.pdf")
        self._tam_yap()
        self.calistirici.davranis = {"kovan_grind.py": lambda k: ((self.inbox / "a.pdf").unlink(), (0, "ok", ""))[1]}
        o = self._isleyici(otomatik_korpus=False)
        r = o.tek_tur()
        self.assertTrue(r["tamam"], r)
        komut = self.calistirici.cagrilar[0]["komut"]
        self.assertNotIn("--stages", komut)
        self.assertIn("--stage-timeout", komut)

    def test_tek_tur_zorla_inbox_bos(self):
        self._durum_yaz({"intake": {"ok": True}, "verify": {"ok": True}})
        self.calistirici.davranis = {"kovan_grind.py": lambda k: (self._tam_yap(), (0, "ok", ""))[1],
                                     "korpus_paketi.py": self._korpus_zip_uret}
        o = self._isleyici()
        r = o.tek_tur(zorla=True, sebep="yarim")
        self.assertTrue(r["tamam"], r)
        self.assertEqual([c["ad"] for c in self.calistirici.cagrilar],
                         ["kovan_grind.py", "space_pack.py", "korpus_paketi.py"])
        self.assertEqual(o.durum()["son_durum"], "bitti")
        self.assertFalse(oi.yarim_kalmis_mi(self.space))

    @staticmethod
    def _bekle(kosul, sn):
        import time as _t
        bitis = _t.time() + sn
        while _t.time() < bitis:
            if kosul():
                return True
            _t.sleep(0.05)
        return kosul()

    def test_dongu_yarim_isi_otomatik_tamamlar(self):
        self._durum_yaz({"intake": {"ok": True}, "verify": {"ok": True}})
        self.calistirici.davranis = {"kovan_grind.py": lambda k: (self._tam_yap(), (0, "ok", ""))[1],
                                     "korpus_paketi.py": self._korpus_zip_uret}
        o = self._isleyici()
        o.basla()
        try:
            ok = self._bekle(lambda: o.durum()["son_durum"] == "bitti", 4.0)
            self.assertTrue(ok, o.durum())
            import time as _t
            _t.sleep(0.7)  # tamamlandıktan sonra ekstra tur tetiklenmemeli
            adlar = [c["ad"] for c in self.calistirici.cagrilar]
            self.assertEqual(adlar, ["kovan_grind.py", "space_pack.py", "korpus_paketi.py"])
        finally:
            o.durdur(15.0)

    def test_kismi_turda_da_pack_korpus_calisir(self):
        # 2 öğeden 1'i işlenir, 1'i kalır: tur kısmi sayılır ama pack + korpus yine çalışır
        # (Paylaş/Korpus turun işlediklerini görsün) ve korpus --eksikleri-atla ile çağrılır.
        self._dosya("a.pdf")
        self._dosya("b.pdf")

        def grind(_k):
            a = self.inbox / "a.pdf"
            if a.exists():
                a.unlink()
            return (0, "ok", "")

        self.calistirici.davranis = {"kovan_grind.py": grind, "korpus_paketi.py": self._korpus_zip_uret}
        o = self._isleyici()
        r = o.tek_tur()
        self.assertFalse(r["tamam"])
        self.assertEqual(r["asama"], "grind")
        self.assertIn("1 öğe işlenmeden kaldı", r["hata"])
        adlar = [c["ad"] for c in self.calistirici.cagrilar]
        self.assertEqual(adlar.count("korpus_paketi.py"), 1)
        self.assertIn("space_pack.py", adlar)
        kor = [c for c in self.calistirici.cagrilar if c["ad"] == "korpus_paketi.py"][0]
        self.assertIn("--eksikleri-atla", kor["komut"])
        d = o.durum()
        self.assertEqual((d["son_durum"], d["adimlar"]["korpus"]["durum"]), ("kismi", "bitti"))
        self.assertGreater(d["bekleme_sn"], 0)

    def test_zorla_turda_gelen_yeni_ogeler_hata_degildir_korpus_tazelenir(self):
        # "yarim" kurtarma turu gibi: inbox boşken zorla tur; tur sırasında yeni öğeler gelir.
        self._durum_yaz({"intake": {"ok": True}, "verify": {"ok": True}})

        def grind(_k):
            self._tam_yap()
            y = self.inbox / "yeni.pdf"
            if not y.exists():
                y.write_bytes(b"%PDF-1.4 deneme")
            return (0, "ok", "")

        self.calistirici.davranis = {"kovan_grind.py": grind, "korpus_paketi.py": self._korpus_zip_uret}
        o = self._isleyici()
        r = o.tek_tur(zorla=True, sebep="yarim")
        self.assertTrue(r["tamam"], r)
        self.assertEqual([c["ad"] for c in self.calistirici.cagrilar],
                         ["kovan_grind.py", "space_pack.py", "korpus_paketi.py"])
        d = o.durum()
        self.assertEqual((d["son_durum"], d["ardisik_hata"], d["adimlar"]["korpus"]["durum"]), ("bitti", 0, "bitti"))

    def test_indirme_surerken_gelenler_hata_sayilmaz(self):
        # her turda bir öğe işlenir, iki yenisi gelir: kuyruk büyür ama tıkanma yoktur
        self._dosya("0.pdf")
        say = {"n": 0}

        def grind(_k):
            min(self.inbox.iterdir()).unlink()
            for _ in range(2):
                say["n"] += 1
                self._dosya(f"{say['n']}.pdf")
            return (0, "ok", "")
        self.calistirici.davranis = {"kovan_grind.py": grind, "korpus_paketi.py": self._korpus_zip_uret}
        o = self._isleyici()
        r = o.tek_tur()
        self.assertTrue(r["tamam"], r)
        self.assertEqual((r["adimlar"]["grind"]["tur"], o.durum()["ardisik_hata"]), (3, 0))
        k = self.calistirici.cagrilar[0]["komut"]
        self.assertEqual(k[k.index("--intake-en-cok") + 1], str(oi.TUR_BASINA))

    def test_eksik_asama_turu_inboxa_bakmadigi_icin_tikanma_sayilmaz(self):
        self._dosya("a.pdf")
        self._durum_yaz({a: {"ok": a != "vector"} for a in oi.ASAMA_SIRASI})

        def grind(k):
            if "--stages" in k:
                self._tam_yap()
            else:
                (self.inbox / "a.pdf").unlink()
            return (0, "ok", "")
        self.calistirici.davranis = {"kovan_grind.py": grind, "korpus_paketi.py": self._korpus_zip_uret}
        r = self._isleyici().tek_tur()
        self.assertTrue(r["tamam"], r)
        self.assertEqual(r["adimlar"]["grind"]["tur"], 2)

    def test_korpus_hatasi_sonrasi_grind_tekrarlanmadan_pack_korpus_yeniden_denenir(self):
        # Grind tamam (grind_status temiz); yalnız korpus doğrulaması hata vermiş: geri çekilme dolunca
        # grind tekrarlanmadan yalnız space_pack + korpus_paketi yeniden çalışır ve durum "bitti" olur.
        self._durum_yaz({a: {"ok": True} for a in oi.ASAMA_SIRASI})
        self.calistirici.davranis = {"korpus_paketi.py": self._korpus_zip_uret}
        o = self._isleyici()
        o._ardisik_hata = 1
        with o._kilit:
            o.v.update(son_durum="kismi", asama="korpus", ardisik_hata=1, bekleme_sn=0.5, aktif=False,
                       son_hata="korpus: HATA: korpus doğrulama başarısız: sifre_iz_taramasi: ...",
                       son_tur={"zaman": oi._simdi(), "sure_sn": 1.0, "durum": "kismi", "sorgu": "x",
                                "adimlar": {"grind": {"durum": "bitti", "rc": 0, "tur": 1, "not": "ok"},
                                            "pack": {"durum": "bitti", "rc": 0, "not": "ok"},
                                            "korpus": {"durum": "hata", "rc": 1, "not": "hata"}}})
        o.basla()
        try:
            ok = self._bekle(lambda: o.durum()["son_durum"] == "bitti", 8.0)
            self.assertTrue(ok, o.durum())
            adlar = [c["ad"] for c in self.calistirici.cagrilar]
            self.assertEqual(adlar, ["space_pack.py", "korpus_paketi.py"])    # grind YOK
            d = o.durum()
            self.assertEqual(d["adimlar"]["korpus"]["durum"], "bitti")
            self.assertIsNone(d["son_hata"])
            self.assertEqual(d["ardisik_hata"], 0)
        finally:
            o.durdur(15.0)

    def test_korpus_hatasi_yeniden_denenir_ve_basarisizsa_hata_surer(self):
        # Yeniden deneme de başarısızsa durum kısmi kalır, grind yine çalışmaz (geri çekilme artar).
        self._durum_yaz({a: {"ok": True} for a in oi.ASAMA_SIRASI})
        self.calistirici.davranis = {"korpus_paketi.py": (3, "", "doğrulama hatası")}
        o = self._isleyici()
        o._ardisik_hata = 1
        with o._kilit:
            o.v.update(son_durum="kismi", asama="korpus", ardisik_hata=1, bekleme_sn=0.0, aktif=False)
        o.basla()
        try:
            # çağrı yapılmış olması yetmez: durum önce "hata", hemen ardından "kismi" yazılır
            ok = self._bekle(lambda: (o.durum()["son_durum"], o.durum()["ardisik_hata"]) == ("kismi", 2), 8.0)
            self.assertTrue(ok, o.durum())
            adlar = [c["ad"] for c in self.calistirici.cagrilar]
            self.assertEqual(adlar, ["space_pack.py", "korpus_paketi.py"])
            d = o.durum()
            self.assertEqual(d["son_durum"], "kismi")
            self.assertEqual(d["asama"], "korpus")
            self.assertEqual(d["ardisik_hata"], 2)
            self.assertGreaterEqual(d["bekleme_sn"], 60)
        finally:
            o.durdur(15.0)

    def test_acilista_onceki_korpus_hatasi_durumunu_devralir_ve_yeniden_dener(self):
        # Yeni süreç: durum dosyasında yalnız korpus hatası kalmış (grind_status temiz) → pack+korpus
        # yeniden denenir. (Durum dosyası devralınmazsa yeni süreç "bekliyor"da kalıp hatayı unuturdu.)
        self._durum_yaz({a: {"ok": True} for a in oi.ASAMA_SIRASI})
        with open(self.space / "outputs" / "logs" / "otonom_isleyici.json", "w", encoding="utf-8") as f:
            json.dump({"pid": 99999999, "son_durum": "kismi", "asama": "korpus", "ardisik_hata": 1,
                       "bekleme_sn": 0.0, "aktif": False, "son_hata": "korpus: HATA: doğrulama",
                       "guncelleme": oi._simdi()}, f)
        self.calistirici.davranis = {"korpus_paketi.py": self._korpus_zip_uret}
        o = self._isleyici()
        self.assertEqual((o.v["son_durum"], o.v["asama"], o._ardisik_hata), ("kismi", "korpus", 1))
        o.basla()
        try:
            ok = self._bekle(lambda: o.durum()["son_durum"] == "bitti", 8.0)
            self.assertTrue(ok, o.durum())
            self.assertEqual([c["ad"] for c in self.calistirici.cagrilar], ["space_pack.py", "korpus_paketi.py"])
            self.assertIsNone(o.durum()["son_hata"])
        finally:
            o.durdur(15.0)

    def test_acilista_pasif_durum_devralinmaz(self):
        with open(self.space / "outputs" / "logs" / "otonom_isleyici.json", "w", encoding="utf-8") as f:
            json.dump({"pid": 99999999, "son_durum": "pasif", "asama": None, "ardisik_hata": 2,
                       "bekleme_sn": 30, "guncelleme": oi._simdi()}, f)
        o = self._isleyici()
        self.assertEqual((o.v["son_durum"], o._ardisik_hata), ("bekliyor", 0))

    def test_baska_isleyici_varken_dosya_ezilmez_ve_durum_onun(self):
        with open(self.space / "outputs" / "logs" / "otonom_isleyici.json", "w", encoding="utf-8") as f:
            json.dump({"pid": os.getppid(), "son_durum": "suruyor", "asama": "grind", "aktif": True,
                       "guncelleme": oi._simdi(), "bekleyen": 0}, f)
        (self.space / "outputs" / "logs" / "otonom_isleyici.lock").write_text(
            json.dumps({"pid": os.getppid(), "zaman": "x"}), encoding="utf-8")
        o = self._isleyici()
        d = o.durum()
        self.assertEqual((d["son_durum"], d["asama"]), ("suruyor", "grind"))
        self.assertTrue(d.get("baska_isleyici"))
        self.assertFalse(d["kilidi_ben_tutuyorum"])
        o._guncelle(aktif=False, son_durum="pasif", asama=None)
        kayitli = json.loads((self.space / "outputs" / "logs" / "otonom_isleyici.json").read_text(encoding="utf-8"))
        self.assertEqual(kayitli["son_durum"], "suruyor")
        self.assertEqual(kayitli["pid"], os.getppid())

    def test_cli_durum_kayitli_dosyayi_gosterir(self):
        from contextlib import redirect_stdout as _rstdout
        with open(self.space / "outputs" / "logs" / "otonom_isleyici.json", "w", encoding="utf-8") as f:
            json.dump({"pid": 4242, "son_durum": "bitti", "asama": None, "aktif": False,
                       "guncelleme": "2026-12-28T10:00:00+03:00"}, f)
        t = io.StringIO()
        with _rstdout(t):
            rc = oi._cli(["--space", str(self.space), "--durum"])
        self.assertEqual(rc, 0)
        d = json.loads(t.getvalue())
        self.assertEqual(d["son_durum"], "bitti")
        self.assertEqual(d["pid"], 4242)
        self.assertIn("bekleyen", d)

    def test_zaman_asimi_ortamdan_uzatilir(self):
        varsayilan = float(oi.KOMUT_ZAMAN_ASIMI["grind"])
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("KOVAN_OTONOM_GRIND_TIMEOUT", None)
            self.assertEqual(oi._zaman_asimi("grind"), varsayilan)
        with mock.patch.dict(os.environ, {"KOVAN_OTONOM_GRIND_TIMEOUT": "21600"}):
            self.assertEqual(oi._zaman_asimi("grind"), 21600.0)
            self.assertEqual(oi._zaman_asimi("pack"), float(oi.KOMUT_ZAMAN_ASIMI["pack"]))
        with mock.patch.dict(os.environ, {"KOVAN_OTONOM_GRIND_TIMEOUT": "abc"}):
            self.assertEqual(oi._zaman_asimi("grind"), varsayilan)
        with mock.patch.dict(os.environ, {"KOVAN_OTONOM_GRIND_TIMEOUT": "-5"}):
            self.assertEqual(oi._zaman_asimi("grind"), varsayilan)
        self._durum_yaz({"intake": {"ok": True}, "verify": {"ok": True}})
        self.calistirici.davranis = {"kovan_grind.py": lambda k: (self._tam_yap(), (0, "ok", ""))[1],
                                     "korpus_paketi.py": self._korpus_zip_uret}
        with mock.patch.dict(os.environ, {"KOVAN_OTONOM_GRIND_TIMEOUT": "21600"}):
            o = self._isleyici()
            r = o.tek_tur(zorla=True, sebep="yarim")
        self.assertTrue(r["tamam"], r)
        self.assertEqual(self.calistirici.cagrilar[0]["timeout"], 21600.0)

    def test_hata_sonrasi_geri_cekilme_dolunca_yarim_tur_yeniden_denenir(self):
        # grind zaman aşımına uğramış: son_durum=hata, ardisik_hata=1, bekleme_sn>0; inbox boş, tur yarım.
        self._durum_yaz({"intake": {"ok": True}, "verify": {"ok": True}})
        deneme = {"n": 0}

        def grind(_k):
            deneme["n"] += 1
            self._tam_yap()
            return (0, "ok", "")

        self.calistirici.davranis = {"kovan_grind.py": grind, "korpus_paketi.py": self._korpus_zip_uret}
        o = self._isleyici()
        o._ardisik_hata = 1
        with o._kilit:
            o.v.update(son_durum="hata", asama="grind", ardisik_hata=1, bekleme_sn=0.5, aktif=False,
                       son_hata="zaman aşımı (10800 sn)")
        o.basla()
        try:
            ok = self._bekle(lambda: o.durum()["son_durum"] == "bitti", 8.0)
            self.assertTrue(ok, o.durum())
            adlar = [c["ad"] for c in self.calistirici.cagrilar]
            self.assertEqual(adlar, ["kovan_grind.py", "space_pack.py", "korpus_paketi.py"])
            self.assertEqual(deneme["n"], 1)
        finally:
            o.durdur(15.0)

    def test_kuyruk_doluyken_yazilan_sure_kadar_beklenir(self):
        """Kalan süre döngünün döndüğü aralıkla azalır; 480 sn'lik bekleme kuyruk doluyken 6,5 saate çıkıyordu."""
        self._dosya("a.pdf")
        denemeler = []

        def grind(_k):
            denemeler.append(time.monotonic())
            return (1, "", "olmadı")

        self.calistirici.davranis = {"kovan_grind.py": grind}
        o = oi.OtonomIsleyici(self.space, komut_calistir=self.calistirici)
        o.poll = 0.5        # bekleme 5 sn: güvenlik taramasıyla yavaşlayan dosya yazımının yanında büyük kalsın
        with mock.patch.object(o, "_hata_isle", side_effect=lambda a, h: (
                setattr(o, "_ardisik_hata", 1), o._guncelle(son_durum="hata", asama=a, bekleme_sn=10 * o.poll))):
            o.basla()
            try:
                self.assertTrue(self._bekle(lambda: len(denemeler) >= 3, 45.0), denemeler)
            finally:
                o.durdur(15.0)
        for a, b in zip(denemeler, denemeler[1:]):
            self.assertGreater(b - a, 9 * o.poll)
            self.assertLess(b - a, 30 * o.poll)         # eski hesap: 65 kat

    def test_bekleme_gecen_sureyle_azalir(self):
        """Dosya yazımı yavaşlayınca döngü seyrek döner; bekleme döngü sayısıyla değil saatle azalmalı."""
        o = self._isleyici()
        o._ardisik_hata = 1
        o._guncelle(bekleme_sn=60)
        with mock.patch.object(oi.time, "monotonic", side_effect=[100.0, 140.0, 170.0]):
            self.assertTrue(o._geri_cekiliyor())
            self.assertAlmostEqual(o.v["bekleme_sn"], 60 - o.poll, places=1)
            self.assertTrue(o._geri_cekiliyor())
            self.assertAlmostEqual(o.v["bekleme_sn"], 20 - o.poll, places=1)
            self.assertTrue(o._geri_cekiliyor())
        self.assertFalse(o._geri_cekiliyor())
        self.assertIsNone(o._bekleme_ani)

    def test_hata_sonrasi_yarim_yoksa_bekler(self):
        # Hata var, geri çekilme doldu ama yarım tur yok: grind kendiliğinden başlatılmaz.
        self._durum_yaz({a: {"ok": True} for a in oi.ASAMA_SIRASI})
        o = self._isleyici()
        o._ardisik_hata = 1
        with o._kilit:
            o.v.update(son_durum="hata", asama="grind", ardisik_hata=1, bekleme_sn=0.0, aktif=False)
        o.basla()
        try:
            import time as _t
            _t.sleep(0.6)
            self.assertEqual(self.calistirici.cagrilar, [])
            self.assertEqual(o.durum()["son_durum"], "hata")
        finally:
            o.durdur(15.0)


if __name__ == "__main__":
    unittest.main()

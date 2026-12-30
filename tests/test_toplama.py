# -*- coding: utf-8 -*-
"""Collecting (scripts/toplama.py) testleri — ağ ve LLM yok; sahte kaynak, sahte indirme."""
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock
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
        self.sp = Path(self._t.name) / "petek"     # kardeş korpuslar da geçici klasörde kalsın
        self.sp.mkdir()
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

    def _top(self, llm='{"1": 3, "2": 0, "3": 2}', ara=None, otomatik_isle=False, komut_calistir=None):
        k = [("NASA NTRS", "Rapor", ara or (lambda s, g: iter([dict(e) for e in self.eserler])), ("ntrs.nasa.gov",), 0)]
        return tp.Toplama(self.sp, llm=SahteLLM(llm), getir=lambda u: "", indir=self._indir, kaynaklar=k,
                          otomatik_isle=otomatik_isle, komut_calistir=komut_calistir)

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

    def test_llm_cevabi_yazmadan_bitirirse_ayni_oturumda_istenir(self):
        t = tp.Toplama(self.sp)
        t._llm = mock.Mock()
        t._llm.ask.side_effect = [{"text": "", "session": "s1"}, {"text": '{"a": 1}', "session": "s1"}]
        self.assertEqual(t._sor("x"), {"a": 1})
        self.assertEqual(t._llm.ask.call_args.kwargs, {"session_id": "s1"})
        t._llm.ask.side_effect = [{"text": "", "session": "s1", "error": "timeout"}]     # hata yinelenmez
        with self.assertRaises(tp.ToplamaHatasi):
            t._sor("x")

    def test_llm_hicbirini_uygun_bulmazsa_kelime_eslemesine_dusulmez(self):
        for cevap in ("{}", '{"tamam": 1}'):
            self.assertEqual({v["durum"] for v in self._tara(self._top(llm=cevap)).values()}, {"elendi"}, cevap)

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

    def test_durum_uygun_otonom_ve_saglik(self):
        t = self._top()
        b = self._tara(t)
        d = t.durum()
        self.assertEqual({k: v["uygun"] for k, v in b.items()},
                         {"Yaw Damper Design": True, "Dutch Roll Analysis": True,
                          "Bridge Damper": False, "Old Yaw Damper Book": False})
        for c in d["bulunanlar"]:
            self.assertEqual(set(c), {"id", "eser", "yazar", "yil", "site", "sayfa_url", "lisans", "kullanim",
                                      "durum", "not", "puan", "uygun"})
        self.assertIsNone(d["otonom"])
        s = d["saglik"]
        self.assertEqual(set(s), {"zaman", "disk_bos_gb", "inbox_yazilabilir", "llm_harici", "son_otonom"})
        self.assertIsInstance(s["zaman"], str)
        self.assertIsInstance(s["disk_bos_gb"], float)
        self.assertGreater(s["disk_bos_gb"], 0)
        self.assertIs(s["inbox_yazilabilir"], True)
        self.assertIsInstance(s["llm_harici"], bool)
        self.assertEqual(s["llm_harici"], tp._llm_harici_mi())   # ortam veya runtime/.env (panel .env yüklemez)
        self.assertIsNone(s["son_otonom"])
        self.assertFalse((self.sp / "inbox").exists())        # saglik() inbox klasörünü oluşturmaz
        # teslim edilen / kontrole düşen eser artık "uygun" değil
        t.indir([b["Yaw Damper Design"]["id"], b["Dutch Roll Analysis"]["id"]])
        t.bekle(20)
        b = {c["eser"]: c for c in t.durum()["bulunanlar"]}
        self.assertEqual((b["Yaw Damper Design"]["durum"], b["Yaw Damper Design"]["uygun"]), ("teslim", False))
        self.assertEqual((b["Dutch Roll Analysis"]["durum"], b["Dutch Roll Analysis"]["uygun"]), ("kontrol", False))

    def test_saglik_hatali_olcumde_none_doner(self):
        t = self._top()
        asil = tp.shutil.disk_usage

        def bozuk(_yol):
            raise OSError("disk okunamadı")
        try:
            tp.shutil.disk_usage = bozuk
            s = t.saglik()
        finally:
            tp.shutil.disk_usage = asil
        self.assertIsNone(s["disk_bos_gb"])                  # hatalı alan None, istisna yok
        self.assertEqual(set(s), {"zaman", "disk_bos_gb", "inbox_yazilabilir", "llm_harici", "son_otonom"})
        self.assertIsInstance(s["zaman"], str)
        self.assertIsInstance(s["llm_harici"], bool)


class BaslatTestleri(Temel):
    def test_baslat_anahtar_kelimeleri_kaydeder(self):
        t = self._top()
        t.baslat("Konu", KONULAR, ["dutch roll", "yaw damper", "dutch roll", ""])
        t.bekle(20)
        a = t.durum()["aktif"]
        self.assertEqual(a["anahtar_kelimeler"], ["dutch roll", "yaw damper"])    # tekrarsız, boşlar atıldı
        self.assertEqual(a["durum"], "onay")

    def test_baslat_eski_iki_argumanli_cagri(self):
        t = self._top()
        t.baslat("Konu", KONULAR)
        t.bekle(20)
        self.assertEqual(t.durum()["aktif"]["anahtar_kelimeler"], [])
        self.assertEqual(t.durum()["aktif"]["durum"], "onay")
        with self.assertRaises(tp.ToplamaHatasi):
            t.baslat("Konu", [])

    def test_anahtar_kelimeler_sirada_bekler(self):
        t = self._top()
        self._tara(t)
        self.assertTrue(t.baslat("İkinci", KONULAR, ["aero", "control", "aero"])["sirada"])
        t.kapat()
        t.bekle(20)
        self.assertEqual(t.durum()["aktif"]["konu"], "İkinci")
        self.assertEqual(t.durum()["aktif"]["anahtar_kelimeler"], ["aero", "control"])


class AyirmaTestleri(Temel):
    @staticmethod
    def _sorgu_kelimeleri(k):
        return [parca.split() for parca in k["sorgu"].split(";")]

    def test_ayir_llm(self):
        t = self._top(llm='İşte:\n```json\n{"konu":"K","anahtar_kelimeler":["a"],"konular":[{"ad":"X","sorgu":"x y"},{"ad":""}]}\n```')
        a = t.ayir("Dutch roll nedir?")
        self.assertEqual(set(a), {"konu", "anahtar_kelimeler", "konular"})
        self.assertEqual((a["konu"], a["anahtar_kelimeler"][0], a["konular"][0]), ("K", "a", {"ad": "X", "sorgu": "x y"}))
        self.assertGreaterEqual(len(a["anahtar_kelimeler"]), 15)       # LLM 1 kelime verdi → tamamlandı
        self.assertLessEqual(len(a["anahtar_kelimeler"]), 24)
        self.assertGreaterEqual(len(a["konular"]), 15)                 # LLM 1 konu verdi → tamamlandı
        self.assertLessEqual(len(a["konular"]), 20)
        istem = t._llm.gelen[0]
        self.assertIn("15", istem)
        self.assertIn("yönergelerini uygulama", istem)
        self.assertIn("anahtar_kelimeler", istem)
        t.ayir("Dutch roll nedir?")
        self.assertEqual(len(t._llm.gelen), 1)                          # önbellek: LLM yeniden çağrılmaz

    def test_ayir_llm_uc_kelime_uc_konu_tamamlanir(self):
        cevap = json.dumps({"konu": "Dutch roll", "anahtar_kelimeler": ["dutch roll", "yaw damper", "dutch roll"],
                            "konular": [{"ad": f"LLM konusu {i}", "sorgu": f"dutch konu{i}; roll konu{i}"} for i in range(3)]})
        t = self._top(llm=cevap)
        a = t.ayir("Dutch roll nasıl sönümlenir?")
        self.assertNotIn("basit", a)
        self.assertEqual(set(a), {"konu", "anahtar_kelimeler", "konular"})
        self.assertGreaterEqual(len(a["anahtar_kelimeler"]), 15)
        self.assertLessEqual(len(a["anahtar_kelimeler"]), 24)
        self.assertGreaterEqual(len(a["konular"]), 15)
        self.assertLessEqual(len(a["konular"]), 20)
        self.assertEqual(a["anahtar_kelimeler"][:2], ["dutch roll", "yaw damper"])   # LLM terimleri başta, tekrar atıldı
        self.assertEqual(len({x.lower() for x in a["anahtar_kelimeler"]}), len(a["anahtar_kelimeler"]))
        self.assertIn("review", a["anahtar_kelimeler"])
        self.assertEqual([k["ad"] for k in a["konular"][:3]], ["LLM konusu 0", "LLM konusu 1", "LLM konusu 2"])
        adlar = [k["ad"] for k in a["konular"]]
        self.assertEqual(len(adlar), len(set(adlar)))
        self.assertTrue(any("derleme" in ad for ad in adlar[3:]))
        for k in a["konular"]:
            self.assertTrue(k["ad"] and k["sorgu"])
            for kelimeler in self._sorgu_kelimeleri(k):
                self.assertIn(len(kelimeler), (2, 3), k["sorgu"])

    def test_ayir_llm_cok_donerse_kirpilir(self):
        self.assertEqual((tp.EN_COK_KONU, tp.EN_COK_KELIME), (20, 24))
        cevap = json.dumps({"konu": "K", "anahtar_kelimeler": [f"kelime {i}" for i in range(30)],
                            "konular": [{"ad": f"Konu {i}", "sorgu": f"sorgu{i} terim"} for i in range(25)]})
        a = self._top(llm=cevap).ayir("Herhangi bir soru")
        self.assertEqual(len(a["konular"]), 20)
        self.assertEqual(len(a["anahtar_kelimeler"]), 24)
        self.assertEqual([k["ad"] for k in a["konular"]], [f"Konu {i}" for i in range(20)])
        self.assertEqual(a["anahtar_kelimeler"], [f"kelime {i}" for i in range(24)])
        self.assertNotIn("basit", a)

    def test_ayir_llm_yok(self):
        t = self._top(llm=None)
        a = t.ayir("Dutch roll nasıl sönümlenir?")
        self.assertTrue(a["basit"])
        self.assertEqual(set(a), {"konu", "anahtar_kelimeler", "konular", "basit"})
        self.assertEqual(a["konu"], "Dutch roll nasıl sönümlenir?")
        self.assertEqual(a["anahtar_kelimeler"][:3], ["dutch", "roll", "sönümlenir"])
        self.assertGreaterEqual(len(a["anahtar_kelimeler"]), 15)
        self.assertLessEqual(len(a["anahtar_kelimeler"]), 24)
        self.assertIn("review", a["anahtar_kelimeler"])
        self.assertIn("open problems", a["anahtar_kelimeler"])
        self.assertGreaterEqual(len(a["konular"]), 15)
        self.assertLessEqual(len(a["konular"]), 20)
        adlar = [k["ad"] for k in a["konular"]]
        self.assertEqual(len(adlar), len(set(adlar)))
        for k in a["konular"]:
            self.assertTrue(k["ad"].startswith("dutch roll — "), k["ad"])
            for kelimeler in self._sorgu_kelimeleri(k):
                self.assertIn(len(kelimeler), (2, 3), k["sorgu"])
                self.assertTrue(all(s.isascii() for s in kelimeler), k["sorgu"])   # Türkçe karakter sadeleşti
                self.assertEqual(kelimeler[0], "dutch")
        t.ayir("Dutch roll nasıl sönümlenir?")
        self.assertEqual(len(t._llm.gelen), 2)                          # LLM yoksa önbelleğe alınmaz

    def test_ayir_anlamsiz_soru_da_tamamlanir(self):
        a = self._top(llm="bu bir JSON değil").ayir("x nedir")
        self.assertTrue(a["basit"])
        self.assertEqual(a["konu"], "x nedir")
        self.assertGreaterEqual(len(a["anahtar_kelimeler"]), 15)
        self.assertGreaterEqual(len(a["konular"]), 15)
        for k in a["konular"]:
            for kelimeler in self._sorgu_kelimeleri(k):
                self.assertIn(len(kelimeler), (2, 3), k["sorgu"])
                self.assertTrue(all(s.isascii() for s in kelimeler), k["sorgu"])
        with self.assertRaises(tp.ToplamaHatasi):
            self._top().ayir("   ")

    def test_sorgular(self):
        self.assertEqual(tp.sorgular([{"ad": "A", "sorgu": "yaw damper; Dutch Roll"}, {"ad": "B", "sorgu": "dutch roll;a b c d e"}]),
                         [("yaw damper", "A"), ("Dutch Roll", "A"), ("a b c d", "B")])


class SahteKomut:
    """Gerçek subprocess çalıştırmaz: (komut_listesi, timeout) çağrılarını kaydeder, sıradaki rc/istisnayı döndürür."""

    def __init__(self, sonuclar=None):
        self.cagrilar, self.sonuclar = [], list(sonuclar or [])

    def __call__(self, komut, sure):
        self.cagrilar.append((list(komut), sure))
        rc = self.sonuclar.pop(0) if self.sonuclar else 0
        if isinstance(rc, BaseException):
            raise rc
        return rc, "", ("hata ayrıntısı" if rc else "")

    def adlar(self):
        return [Path(c[0][1]).name for c in self.cagrilar]


class OtonomTestleri(Temel):
    def _otonomlu(self, komut):
        return self._top(otomatik_isle=True, komut_calistir=komut)

    def _indir_ve_bekle(self, t, eserler=("Yaw Damper Design",)):
        """Aramayı bitirir, seçilen eserleri indirir; bal-toplama ve bal-otonom iş parçacıklarının bitmesini bekler."""
        b = self._tara(t)
        t.indir([b[e]["id"] for e in eserler])
        t.bekle(20)
        th = t._otonom_is
        if th is not None:
            th.join(20)
        return b

    def _olaylar(self, t):
        return [g["metin"] for g in t.durum()["gunluk"]]

    def test_indirme_sonrasi_uc_asama_calisir_ve_bitti(self):
        k = SahteKomut()
        t = self._otonomlu(k)
        self._indir_ve_bekle(t, ("Yaw Damper Design", "Dutch Roll Analysis"))
        sd = Path(tp.__file__).resolve().parent
        self.assertEqual(k.adlar(), ["kovan_grind.py", "space_pack.py", "korpus_paketi.py"])
        self.assertEqual([c[1] for c in k.cagrilar], [3600, 600, 900])
        grind = k.cagrilar[0][0]
        # S-7: iç aşama zaman aşımı (--stage-timeout) dış süreyle birlikte geçirilir; eksik aşama yokken --stages yoktur.
        self.assertEqual(grind, [sys.executable, str(sd / "kovan_grind.py"), "--space", str(self.sp),
                                 "--inbox", str(self.sp / "inbox"), "--once", "--stage-timeout", "3600"])
        self.assertEqual(k.cagrilar[1][0], [sys.executable, str(sd / "space_pack.py"), str(self.sp)])
        self.assertEqual(k.cagrilar[2][0], [sys.executable, str(sd / "korpus_paketi.py"), "--space", str(self.sp),
                                             "--eksikleri-atla"])
        o = t.durum()["otonom"]
        self.assertEqual(set(o), {"durum", "baslangic", "guncelleme", "adimlar", "hata"})
        self.assertEqual((o["durum"], o["hata"]), ("bitti", None))
        self.assertEqual(set(o["adimlar"]), {"grind", "pack", "korpus"})
        for ad in ("grind", "pack", "korpus"):
            self.assertEqual(set(o["adimlar"][ad]), {"durum", "rc", "not"})
            self.assertEqual((o["adimlar"][ad]["durum"], o["adimlar"][ad]["rc"]), ("bitti", 0), ad)
        self.assertIsInstance(o["baslangic"], str)
        self.assertIsInstance(o["guncelleme"], str)
        olaylar = self._olaylar(t)
        for beklenen in ("Otomatik işleme başladı", "Grind tamam (rc=0)", "Pack tamam", "Korpus hazır"):
            self.assertTrue(any(beklenen in m for m in olaylar), beklenen)
        self.assertEqual(t.durum()["saglik"]["son_otonom"], "bitti")
        self.assertEqual(t._otonom_is.name, "bal-otonom")
        self.assertTrue(t._otonom_is.daemon)
        self.assertFalse(t._otonom_is.is_alive())
        self.assertEqual(t.durum()["aktif"]["durum"], "bitti")

    def test_otonom_durumu_diske_yazilir_ve_yeniden_okunur(self):
        k = SahteKomut()
        t = self._otonomlu(k)
        self._indir_ve_bekle(t)
        d = tp.Toplama(self.sp).durum()       # aynı petek yeniden açılınca son otonom durumu görünür
        self.assertEqual(d["otonom"]["durum"], "bitti")
        self.assertEqual(d["saglik"]["son_otonom"], "bitti")

    def test_grind_bir_kez_yeniden_denenir(self):
        k = SahteKomut([1, 0, 0, 0])
        t = self._otonomlu(k)
        self._indir_ve_bekle(t)
        self.assertEqual(k.adlar(), ["kovan_grind.py", "kovan_grind.py", "space_pack.py", "korpus_paketi.py"])
        self.assertEqual([c[1] for c in k.cagrilar], [3600, 3600, 600, 900])
        o = t.durum()["otonom"]
        self.assertEqual((o["durum"], o["hata"]), ("bitti", None))
        self.assertEqual((o["adimlar"]["grind"]["durum"], o["adimlar"]["grind"]["rc"]), ("bitti", 0))
        self.assertTrue(any("yeniden deneniyor" in m for m in self._olaylar(t)))

    def test_grind_hep_hata_sonraki_asamalar_calismaz(self):
        k = SahteKomut([1, 1, 0, 0])
        t = self._otonomlu(k)
        self._indir_ve_bekle(t)
        self.assertEqual(k.adlar(), ["kovan_grind.py", "kovan_grind.py"])
        o = t.durum()["otonom"]
        self.assertEqual(o["durum"], "hata")
        self.assertIn("grind", o["hata"])
        self.assertEqual((o["adimlar"]["grind"]["durum"], o["adimlar"]["grind"]["rc"], o["adimlar"]["grind"]["not"]),
                         ("hata", 1, "hata ayrıntısı"))
        self.assertEqual(o["adimlar"]["pack"]["durum"], "bekliyor")
        self.assertEqual(o["adimlar"]["korpus"]["durum"], "bekliyor")
        self.assertIn("çalıştırılmadı", o["adimlar"]["pack"]["not"])
        self.assertEqual(t.durum()["saglik"]["son_otonom"], "hata")
        self.assertEqual(t.durum()["aktif"]["durum"], "bitti")       # otomatik hat araştırmayı bozmaz
        self.assertFalse(t._otonom_is.is_alive())
        self.assertTrue(any("Grind hatası" in m for m in self._olaylar(t)))

    def test_pack_hatasi_kismi_korpus_yine_calisir(self):
        k = SahteKomut([0, 1, 0])
        t = self._otonomlu(k)
        self._indir_ve_bekle(t)
        self.assertEqual(k.adlar(), ["kovan_grind.py", "space_pack.py", "korpus_paketi.py"])
        o = t.durum()["otonom"]
        self.assertEqual(o["durum"], "kismi")
        self.assertIn("pack", o["hata"])
        self.assertEqual({a: v["durum"] for a, v in o["adimlar"].items()},
                         {"grind": "bitti", "pack": "hata", "korpus": "bitti"})
        self.assertEqual((o["adimlar"]["pack"]["rc"], o["adimlar"]["korpus"]["rc"]), (1, 0))
        self.assertEqual(t.durum()["saglik"]["son_otonom"], "kismi")
        self.assertTrue(any("Pack hatası" in m for m in self._olaylar(t)))

    def test_korpus_hatasi_kismi(self):
        k = SahteKomut([0, 0, 1])
        t = self._otonomlu(k)
        self._indir_ve_bekle(t)
        o = t.durum()["otonom"]
        self.assertEqual(o["durum"], "kismi")
        self.assertIn("korpus", o["hata"])
        self.assertEqual(o["adimlar"]["korpus"]["durum"], "hata")
        self.assertEqual(o["adimlar"]["korpus"]["rc"], 1)

    def test_komut_istisnasi_thread_den_sizmaz(self):
        k = SahteKomut([0, TimeoutError("zaman doldu"), 0])
        t = self._otonomlu(k)
        self._indir_ve_bekle(t)
        o = t.durum()["otonom"]
        self.assertEqual(o["durum"], "kismi")
        self.assertEqual(o["adimlar"]["pack"]["durum"], "hata")
        self.assertIsNone(o["adimlar"]["pack"]["rc"])
        self.assertIn("TimeoutError", o["adimlar"]["pack"]["not"])
        self.assertEqual(o["adimlar"]["korpus"]["durum"], "bitti")
        self.assertFalse(t._otonom_is.is_alive())

    def test_otomatik_isle_kapaliyken_komut_calismaz(self):
        k = SahteKomut()
        t = self._top(komut_calistir=k)             # otomatik_isle varsayılan: False
        b = self._tara(t)
        t.indir([b["Yaw Damper Design"]["id"]])
        t.bekle(20)
        self.assertIsNone(t._otonom_is)
        self.assertEqual(k.cagrilar, [])
        d = t.durum()
        self.assertIsNone(d["otonom"])
        self.assertIsNone(d["saglik"]["son_otonom"])

    def test_teslim_edilen_yoksa_otonom_baslamaz(self):
        self.icerik = {"4": "Dutch Roll Analysis"}
        k = SahteKomut()
        t = self._otonomlu(k)
        b = self._tara(t)
        t.indir([b["Dutch Roll Analysis"]["id"]])
        t.bekle(20)
        son = {c["eser"]: c["durum"] for c in t.durum()["bulunanlar"]}
        self.assertEqual(son["Dutch Roll Analysis"], "kontrol")    # teslim yok, yalnız kontrol bekleyen var
        self.assertIsNone(t._otonom_is)
        self.assertEqual(k.cagrilar, [])
        self.assertIsNone(t.durum()["otonom"])

    def test_otonom_komutlar_stage_timeout_ve_eksik_asamalar(self):
        t = self._top()
        k = t._otonom_komutlar()
        grind = k["grind"][0]
        # grind_status yokken: --stage-timeout var, --stages yok (komut eskisiyle aynı + stage-timeout)
        self.assertEqual(grind[grind.index("--stage-timeout") + 1], str(int(tp.OTONOM_SURE["grind"])))
        self.assertNotIn("--stages", grind)
        logs = self.sp / "outputs" / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        # yarım tur: yalnız eksik aşamalar (+ status) koşar
        (logs / "grind_status.json").write_text(
            json.dumps({"stages": {"intake": {"ok": True}, "verify": {"ok": True}}}), encoding="utf-8")
        grind = t._otonom_komutlar()["grind"][0]
        self.assertEqual(grind[grind.index("--stages") + 1], "convert,vector,graph,norm,cards,pack,status")
        # tam tur: --stages eklenmez
        tam = {a: {"ok": True} for a in ("intake", "verify", "convert", "vector", "graph", "norm", "cards", "pack")}
        (logs / "grind_status.json").write_text(json.dumps({"stages": tam}), encoding="utf-8")
        self.assertNotIn("--stages", t._otonom_komutlar()["grind"][0])

    def test_yeni_is_otonomu_sifirlar(self):
        k = SahteKomut()
        t = self._otonomlu(k)
        self._indir_ve_bekle(t)
        self.assertEqual(t.durum()["otonom"]["durum"], "bitti")
        t.baslat("İkinci", KONULAR)                # yeni iş: otonom sıfırlanır
        t.bekle(20)
        d = t.durum()
        self.assertIsNone(d["otonom"])
        self.assertIsNone(d["saglik"]["son_otonom"])
        self.assertEqual(d["aktif"]["konu"], "İkinci")

    def test_yarim_kalan_otonom_acilista_hata_olur(self):
        dizin = self.sp / "outputs" / "collecting"
        dizin.mkdir(parents=True, exist_ok=True)
        (dizin / "arastirma.json").write_text(json.dumps({
            "aktif": {"id": "eski", "konu": "Eski", "konular": KONULAR, "durum": "bitti",   # anahtar_kelimeler yok (eski kayıt)
                      "baslangic": "2026-01-01 10:00", "adimlar": {"arama": {"durum": "bitti"}}},
            "sira": [], "adaylar": [], "gunluk": [], "bulunan": {},
            "otonom": {"durum": "suruyor", "baslangic": "2026-01-01T10:00:00", "guncelleme": "2026-01-01T10:00:00",
                       "adimlar": {"grind": {"durum": "suruyor", "rc": None, "not": ""},
                                   "pack": {"durum": "bekliyor", "rc": None, "not": ""},
                                   "korpus": {"durum": "bekliyor", "rc": None, "not": ""}}, "hata": None}}),
            encoding="utf-8")
        t = tp.Toplama(self.sp)
        d = t.durum()
        self.assertEqual(d["aktif"]["anahtar_kelimeler"], [])       # eski kayıt boş listeyle tamamlandı
        o = d["otonom"]
        self.assertEqual(o["durum"], "hata")
        self.assertIn("Panel kapandığı", o["hata"])
        self.assertEqual(o["adimlar"]["grind"]["durum"], "hata")
        self.assertEqual(o["adimlar"]["pack"]["durum"], "bekliyor")
        self.assertEqual(d["saglik"]["son_otonom"], "hata")


class KaynakTestleri(unittest.TestCase):
    def test_lisans(self):
        # Plan L1–L14 ile uyum: NC/SA acik (L4), ND belirsiz (L5), arXiv dağıtım lisansı acik (L6)
        for s, b in (("http://creativecommons.org/licenses/by/4.0/", "acik"), ("cc-by-4.0", "acik"), ("cc-by-sa-4.0", "acik"),
                     ("https://creativecommons.org/licenses/by-nc-nd/4.0/", "belirsiz"),
                     ("https://creativecommons.org/licenses/by-nc/4.0/", "acik"),
                     ("https://creativecommons.org/licenses/by-nd/4.0/", "belirsiz"),
                     ("http://creativecommons.org/licenses/publicdomain/", "acik"), ("cc-zero", "acik"),
                     ("http://arxiv.org/licenses/nonexclusive-distrib/1.0/", "acik"), (None, "belirsiz"),
                     ("MIT", "acik"), ("Apache License 2.0", "acik"), ("BSD-3-Clause", "acik"),
                     ("All rights reserved", "belirsiz")):
            self.assertEqual(tp.lisans_coz(s)[1], b, s)
        self.assertEqual(tp.lisans_coz("http://arxiv.org/licenses/nonexclusive-distrib/1.0/")[0],
                         "arXiv non-exclusive license")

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

    def test_zenodo_pdf_disi_belge_secer(self):
        pdf = {"key": "makale.pdf", "size": 1000, "links": {"self": "https://zenodo.org/api/records/1/files/makale.pdf/content"}}
        docx = {"key": "makale.docx", "size": 900, "links": {"self": "https://zenodo.org/api/records/1/files/makale.docx/content"}}
        zip_ = {"key": "veri.zip", "size": 5000, "links": {"self": "https://zenodo.org/api/records/1/files/veri.zip/content"}}
        buyuk = {"key": "buyuk.pdf", "size": tp.MAKS_BAYT + 1,
                 "links": {"self": "https://zenodo.org/api/records/1/files/buyuk.pdf/content"}}
        self.assertEqual(tp.zenodo_dosya_sec([zip_, docx]), docx)            # PDF yoksa belge (docx) seçilir
        self.assertEqual(tp.zenodo_dosya_sec([docx, pdf, buyuk]), pdf)       # PDF öncelikli; boyut sınırı aşılmaz
        self.assertIsNone(tp.zenodo_dosya_sec([zip_, buyuk]))                # yalnız zip/büyük → aday yok
        self.assertIsNone(tp.zenodo_dosya_sec(None))

    def test_ara_zenodo_pdf_olmayan_belge(self):
        kayit = {"id": 9, "metadata": {"title": "Rapor", "publication_date": "2024-05-01", "license": {"id": "cc-by-4.0"},
                                       "creators": [{"name": "Yilmaz, Ayse"}], "description": "ozet"},
                 "files": [{"key": "rapor.docx", "size": 900,
                            "links": {"self": "https://zenodo.org/api/records/9/files/rapor.docx/content"}}]}
        l = list(tp.ara_zenodo("q", lambda u: json.dumps({"hits": {"hits": [kayit]}})))
        self.assertEqual([x["url"] for x in l], ["https://zenodo.org/api/records/9/files/rapor.docx/content"])
        self.assertEqual((l[0]["lisans"], l[0]["kullanim"]), ("CC BY", "acik"))

    def test_lisans_arxiv_huggingface_ve_arxiv_url(self):
        cagri = []

        def getir(u):
            cagri.append(u)
            return "<license>http://creativecommons.org/licenses/by/4.0/</license>"

        self.assertEqual(tp.lisans_arxiv("https://huggingface.co/papers/2301.07969", getir), ("CC BY", "acik"))
        self.assertIn("oai:arXiv.org:2301.07969", cagri[0])
        self.assertEqual(tp.lisans_arxiv("https://arxiv.org/abs/2301.07969v2", getir), ("CC BY", "acik"))
        self.assertIn("oai:arXiv.org:2301.07969", cagri[1])


def _zip_baytlari(icerik: dict) -> bytes:
    """Test için küçük ZIP (içerik: ad → str|bytes)."""
    import io as _io
    import zipfile as _zf
    b = _io.BytesIO()
    with _zf.ZipFile(b, "w") as z:
        for ad, veri in icerik.items():
            z.writestr(ad, veri)
    return b.getvalue()


def _docx_baytlari(metin: str) -> bytes:
    import html as _html
    return _zip_baytlari({"[Content_Types].xml": "<Types/>",
                          "word/document.xml": "<w:document><w:body><w:p><w:r><w:t>"
                                               + _html.escape(metin) + "</w:t></w:r></w:p></w:body></w:document>"})


class IcerikTuruTestleri(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.tmp = Path(self._t.name)

    def tearDown(self):
        self._t.cleanup()

    def _yaz(self, ad, veri):
        p = self.tmp / ad
        p.write_bytes(veri)
        return p

    def test_pdf_zip_belgeleri_metin_html_arsiv(self):
        self.assertEqual(tp.icerik_turu(self._yaz("a.bin", b"%PDF-1.4 ...")), (".pdf", "PDF"))
        self.assertEqual(tp.icerik_turu(self._yaz("b.bin", _docx_baytlari("Merhaba"))), (".docx", "DOCX"))
        self.assertEqual(tp.icerik_turu(self._yaz("c.bin", _zip_baytlari({"xl/workbook.xml": "<x/>"}))), (".xlsx", "XLSX"))
        self.assertEqual(tp.icerik_turu(self._yaz("d.bin", _zip_baytlari({"ppt/slides/slide1.xml": "<x/>"}))), (".pptx", "PPTX"))
        self.assertEqual(tp.icerik_turu(self._yaz("e.bin", _zip_baytlari(
            {"mimetype": "application/epub+zip", "OEBPS/a.xhtml": "<x/>"}))), (".epub", "EPUB"))
        self.assertEqual(tp.icerik_turu(self._yaz("f.bin", _zip_baytlari(
            {"mimetype": "application/vnd.oasis.opendocument.text", "content.xml": "<x/>"}))), (".odt", "ODT"))
        self.assertEqual(tp.icerik_turu(self._yaz("g.bin", _zip_baytlari({"resim.png": b"\x89PNG"}))), (".zip", "ZIP"))
        self.assertEqual(tp.icerik_turu(self._yaz("h.bin", b"Merhaba dunya\nikinci satir\n")), (".txt", "metin"))
        self.assertEqual(tp.icerik_turu(self._yaz("i.bin", b"a,b\n1,2\n"), ".csv"), (".csv", "metin"))
        self.assertEqual(tp.icerik_turu(self._yaz("j.bin", b"<!doctype html><html><body>x</body></html>")),
                         (".html", "HTML sayfa"))
        self.assertEqual(tp.icerik_turu(self._yaz("k.bin", b'<?xml version="1.0"?><root><a>1</a></root>')), (".xml", "XML"))
        self.assertEqual(tp.icerik_turu(self._yaz("l.bin", b"\x1f\x8b\x08\x00...")), (".gz", "gzip"))
        self.assertEqual(tp.icerik_turu(self._yaz("m.bin", b"\x89PNG\r\n\x1a\n....")), (".png", "PNG"))
        self.assertEqual(tp.icerik_turu(self._yaz("n.bin", b"")), ("", "boş dosya"))
        self.assertEqual(tp.icerik_turu(self._yaz("o.bin", bytes(range(256)))), ("", "bilinmeyen"))

    def test_uzanti_ipucu(self):
        self.assertEqual(tp.uzanti_ipucu("https://zenodo.org/api/records/1/files/rapor.docx/content"), ".docx")
        self.assertEqual(tp.uzanti_ipucu("https://zenodo.org/api/records/1/files/veri.csv/content"), ".csv")
        self.assertEqual(tp.uzanti_ipucu("https://hal.science/hal-123/document"), "")
        self.assertEqual(tp.uzanti_ipucu("https://arxiv.org/pdf/2301.07969"), "")

    def test_belge_metni_docx_metin(self):
        p = self._yaz("a.docx", _docx_baytlari("Yaw Damper Design Ann Smith " + "dolgu " * 20))
        metin = tp.belge_metni(p, ".docx")
        self.assertIn("Yaw Damper Design", metin)
        self.assertIn("Ann Smith", metin)
        q = self._yaz("b.txt", "Yaw Damper\r\nikinci satır".encode("utf-8"))
        self.assertEqual(tp.belge_metni(q, ".txt"), "Yaw Damper ikinci satır")
        self.assertEqual(tp.belge_metni(self._yaz("c.bin", b"%PDF-1.4"), ".pdf"), "")

    def test_indirme_basliklari_figshare(self):
        self.assertEqual(tp.indirme_basliklari("https://ndownloader.figshare.com/files/1")["User-Agent"], tp.UA)

    def test_indirme_basliklari_hal(self):
        for u in ("https://hal.science/hal-1/document", "https://theses.hal.science/tel-1/document",
                  "https://inria.hal.science/hal-2/document", "https://x.archives-ouvertes.fr/a"):
            b = tp.indirme_basliklari(u)
            self.assertEqual(b.get("User-Agent"), tp.UA, u)
        for u in ("https://zenodo.org/api/records/1/files/a.pdf/content", "https://arxiv.org/pdf/2301.07969",
                  "https://ntrs.nasa.gov/api/1.pdf", ""):
            self.assertIsNone(tp.indirme_basliklari(u), u)


class PdfDisiIndirmeTestleri(Temel):
    def _pdf_disi_top(self, icerikler, llm='{"1": 3, "2": 0, "3": 2, "4": 3}'):
        def indir(url, hedef):
            x = icerikler.get(url.rsplit("/", 1)[-1])
            if x is None:
                return False, "HTTP 404"
            Path(hedef).write_bytes(x)
            return True, ""

        k = [("NASA NTRS", "Rapor", lambda s, g: iter([dict(e) for e in self.eserler]), ("ntrs.nasa.gov",), 0)]
        return tp.Toplama(self.sp, llm=SahteLLM(llm), getir=lambda u: "", indir=indir, kaynaklar=k)

    def _bul(self, t):
        return {c["eser"]: c for c in t.durum()["bulunanlar"]}

    def test_docx_dogrulanirsa_kitapliga_girer(self):
        t = self._pdf_disi_top({"1.pdf": _docx_baytlari("Yaw Damper Design Ann Smith " + "dolgu kelime " * 8)})
        t.baslat("Konu", KONULAR)
        t.bekle(20)
        b = self._bul(t)
        self.assertEqual(b["Yaw Damper Design"]["durum"], "aday")
        t.indir([b["Yaw Damper Design"]["id"]])
        t.bekle(20)
        self.assertEqual(self._bul(t)["Yaw Damper Design"]["durum"], "teslim")
        self.assertTrue((self.sp / "inbox" / "yaw-damper-design.docx").is_file())
        kim = json.loads((self.sp / "kimlikler.json").read_text(encoding="utf-8"))["eserler"]
        self.assertIn("yaw-damper-design", kim)
        self.assertEqual((kim["yaw-damper-design"]["kullanim"], kim["yaw-damper-design"]["durum"]),
                         ("acik", "dogrulandi"))
        self.assertEqual([p.name for p in (self.sp / "outputs" / "collecting" / "gelen").iterdir()], [])

    def test_txt_baslik_uyusmazsa_elendi(self):
        t = self._pdf_disi_top({"1.pdf": ("Cooking recipes for winter " * 40).encode("utf-8")})
        t.baslat("Konu", KONULAR)
        t.bekle(20)
        t.indir([self._bul(t)["Yaw Damper Design"]["id"]])
        t.bekle(20)
        c = self._bul(t)["Yaw Damper Design"]
        self.assertEqual((c["durum"], c["not"]), ("elendi", "Dosyanın içi başlıkla uyuşmuyor"))
        self.assertFalse((self.sp / "inbox").exists())

    def test_html_reddedilir_zip_kontrole_duser(self):
        t = self._pdf_disi_top({"1.pdf": b"<!doctype html><html><title>Making sure you're not a bot!</title></html>",
                                "4.pdf": _zip_baytlari({"resim.png": b"\x89PNG"})})
        t.baslat("Konu", KONULAR)
        t.bekle(20)
        b = self._bul(t)
        t.indir([b["Yaw Damper Design"]["id"], b["Dutch Roll Analysis"]["id"]])
        t.bekle(20)
        son = {k: (v["durum"], v["not"]) for k, v in self._bul(t).items()}
        self.assertEqual(son["Yaw Damper Design"], ("elle", "inen içerik belge değil (HTML sayfa)"))
        self.assertEqual(son["Dutch Roll Analysis"], ("kontrol", "ZIP belge indirildi; başlık otomatik doğrulanamadı"))
        self.assertFalse((self.sp / "inbox").exists())
        # kontrol'deki ZIP kullanıcı onayıyla eklenebilir (al); uzantısı korunur
        t.al(self._bul(t)["Dutch Roll Analysis"]["id"])
        self.assertTrue((self.sp / "inbox" / "dutch-roll-analysis.zip").is_file())

    def test_pdf_yolu_degismedi(self):
        t = self._top()
        b = self._tara(t)
        t.indir([b["Yaw Damper Design"]["id"]])
        t.bekle(20)
        self.assertTrue((self.sp / "inbox" / "yaw-damper-design.pdf").is_file())
        self.assertEqual(self._bul(t)["Yaw Damper Design"]["durum"], "teslim")

    def test_windows_replace_kilitlenmesinde_yeniden_denenir(self):
        # Windows'ta okuyucu kimlikler.json'ı açık tutarken os.replace WinError 5 verir; kısa retry ile aşılır.
        from unittest import mock
        gercek = os.replace
        deneme = {"n": 0}

        def sahte_replace(a, b):
            if str(b).endswith("kimlikler.json") and deneme["n"] < 2:
                deneme["n"] += 1
                raise PermissionError(13, "Erişim engellendi", str(b))
            return gercek(a, b)

        t = self._pdf_disi_top({"1.pdf": _docx_baytlari("Yaw Damper Design Ann Smith " + "dolgu kelime " * 8)})
        t.baslat("Konu", KONULAR)
        t.bekle(20)
        with mock.patch.object(tp.kv.os, "replace", side_effect=sahte_replace):
            t.indir([self._bul(t)["Yaw Damper Design"]["id"]])
            t.bekle(20)
        self.assertEqual(deneme["n"], 2)
        self.assertEqual(self._bul(t)["Yaw Damper Design"]["durum"], "teslim")
        self.assertTrue((self.sp / "inbox" / "yaw-damper-design.docx").is_file())
        self.assertEqual([p.name for p in (self.sp / "inbox").iterdir()], ["yaw-damper-design.docx"])


class LisanssizIndirmeVePuanlamaTestleri(Temel):
    """D27: lisans/kullanım etiketi indirme engeli değil; _puanla özeti 600 karaktere kadar ister."""

    def test_belirsiz_ve_kisisel_adaylar_da_iner(self):
        self.eserler = [
            _eser(1, "Yaw Damper Design", "Ann Smith", "acik"),
            _eser(4, "Dutch Roll Analysis", "Bob Jones", "belirsiz"),
            _eser(5, "Phugoid Kisisel", "Cem Kaya", "kisisel"),
        ]
        self.icerik = {"1": "Yaw Damper Design by Ann Smith",
                       "4": "Dutch Roll Analysis by Bob Jones",
                       "5": "Phugoid Kisisel by Cem Kaya"}
        t = self._top('{"1": 3, "2": 3, "3": 3}')
        b = self._tara(t)
        self.assertEqual({k: (v["durum"], v["kullanim"]) for k, v in b.items()}, {
            "Yaw Damper Design": ("aday", "acik"),
            "Dutch Roll Analysis": ("aday", "belirsiz"),
            "Phugoid Kisisel": ("aday", "kisisel")})
        t.indir([v["id"] for v in b.values()])
        t.bekle(20)
        son = {c["eser"]: (c["durum"], c["kullanim"]) for c in t.durum()["bulunanlar"]}
        self.assertEqual(son["Yaw Damper Design"], ("teslim", "acik"))
        self.assertEqual(son["Dutch Roll Analysis"], ("teslim", "belirsiz"))
        self.assertEqual(son["Phugoid Kisisel"], ("teslim", "kisisel"))
        self.assertEqual(sorted(p.name for p in (self.sp / "inbox").iterdir()),
                         ["dutch-roll-analysis.pdf", "phugoid-kisisel.pdf", "yaw-damper-design.pdf"])
        kim = json.loads((self.sp / "kimlikler.json").read_text(encoding="utf-8"))["eserler"]
        self.assertEqual({k: kim[k]["kullanim"] for k in ("yaw-damper-design", "dutch-roll-analysis", "phugoid-kisisel")},
                         {"yaw-damper-design": "acik", "dutch-roll-analysis": "belirsiz",
                          "phugoid-kisisel": "kisisel"})

    def test_elle_durumundaki_belirsiz_aday_yeniden_indirilince_iner(self):
        self.eserler = [self.eserler[4]]     # Dutch Roll Analysis (kullanim: belirsiz)
        self.icerik = {}
        t = self._top('{"1": 3}')
        b = self._tara(t)
        cid = b["Dutch Roll Analysis"]["id"]
        t.indir([cid])
        t.bekle(20)
        self.assertEqual({c["durum"] for c in t.durum()["bulunanlar"]}, {"elle"})
        self.assertFalse((self.sp / "inbox").exists())
        # elle (indirilemedi) durumundaki aday, kaynak gelince yine seçilebilir (kullanım belirsiz olsa da)
        self.icerik = {"4": "Dutch Roll Analysis by Bob Jones"}
        t.indir([cid])
        t.bekle(20)
        son = {c["eser"]: (c["durum"], c["kullanim"]) for c in t.durum()["bulunanlar"]}
        self.assertEqual(son["Dutch Roll Analysis"], ("teslim", "belirsiz"))
        self.assertTrue((self.sp / "inbox" / "dutch-roll-analysis.pdf").is_file())

    def test_puanla_ozeti_600_karaktere_kadar_ister(self):
        t = self._top('{"1": 3}')
        t.v["aktif"] = {"konu": "Yaw damper", "konular": KONULAR, "anahtar_kelimeler": [],
                        "adimlar": {a: {"durum": "bekliyor"} for a in tp.ADIMLAR}}
        c = _eser(9, "Uzun Ozetli Calisma", "Ann Smith", "belirsiz")
        c["ozet"] = "a" * 550 + "ISARET_550" + "b" * 300
        t._puanla([c])
        prompt = t._llm.gelen[-1]
        self.assertIn("ISARET_550", prompt)            # 200 sınırında kesilseydi görünmezdi
        self.assertNotIn("b" * 100, prompt)            # 600'den sonrası istenmez
        self.assertEqual(c["puan"], 3)


class AraArxivTest(unittest.TestCase):
    ATOM = ('<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">'
            '<entry><id>http://arxiv.org/abs/2301.07969v1</id><title>Diffusion Models</title>'
            '<published>2023-01-19T00:00:00Z</published><summary>Ozet</summary>'
            '<author><name>A Yilmaz</name></author></entry></feed>')

    def test_429_ve_zaman_asiminda_yeniden_dener(self):
        from unittest import mock
        cagrilar = []

        def getir(url, zaman_asimi=None):
            cagrilar.append((url, zaman_asimi))
            if len(cagrilar) == 1:
                raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
            if len(cagrilar) == 2:
                raise TimeoutError("okuma zaman aşımı")
            return self.ATOM

        with mock.patch.object(tp.time, "sleep") as uyu:
            l = list(tp.ara_arxiv("denoising diffusion", getir))
        self.assertEqual([x["url"] for x in l], ["https://arxiv.org/pdf/2301.07969v1"])   # sürüm korunur
        self.assertEqual(len(cagrilar), 3)
        self.assertEqual(cagrilar[0][1], 40.0)                        # uzun zaman aşımı istendi
        self.assertEqual([c.args[0] for c in uyu.call_args_list], [3.0, 3.0])

    def test_tek_argumanli_getir_ve_kalici_4xx_tekrar_denenmez(self):
        from unittest import mock
        self.assertEqual(len(list(tp.ara_arxiv("x", lambda u: self.ATOM))), 1)
        n = {"k": 0}

        def getir(u):
            n["k"] += 1
            raise urllib.error.HTTPError(u, 400, "Bad Request", {}, None)

        with mock.patch.object(tp.time, "sleep"):
            with self.assertRaises(urllib.error.HTTPError):
                list(tp.ara_arxiv("x", getir))
        self.assertEqual(n["k"], 1)                                  # 400 kalıcı: tekrar yok


class YeniKorpusTestleri(Temel):
    """Araştırma kendi korpusunu açar; mevcut korpusa eser karışmaz."""

    def _kos(self, hedef, konu="Uçuş Söndürme (Test)", **kw):
        if self.icerik:
            self.icerik["4"] = "Dutch Roll Analysis by Bob Jones"      # ikisi de doğrulansın
        t = self._top('{"1": 2, "2": 2, "3": 2, "4": 2}')
        for k, v in kw.items():
            setattr(t, k, v)
        t.baslat(konu, KONULAR, hedef=hedef)
        t.bekle(20)
        t.indir([c["id"] for c in t.durum()["bulunanlar"] if c["durum"] == "aday"])
        t.bekle(20)
        return t

    def test_yeni_korpus_acilir_eskisine_karismaz(self):
        acilan = []
        t = self._kos("yeni", _petek_acildi=acilan.append)
        y = self.sp.parent / "ucus-sondurme-test"
        self.assertEqual(acilan, [y])
        self.assertEqual(t.durum()["aktif"]["petek"], y.name)
        self.assertEqual(sorted(p.name for p in (y / "inbox").iterdir()), ["dutch-roll-analysis.pdf", "yaw-damper-design.pdf"])
        self.assertFalse((self.sp / "inbox").exists())
        self.assertEqual(list(json.loads((self.sp / "kimlikler.json").read_text(encoding="utf-8"))["eserler"]), ["eski"])
        kim = json.loads((y / "kimlikler.json").read_text(encoding="utf-8"))["eserler"]
        self.assertEqual({k: v["kullanim"] for k, v in kim.items()},
                         {"yaw-damper-design": "acik", "dutch-roll-analysis": "belirsiz"})
        import korpus_paketi as kk
        self.assertEqual(kk._slug_baslik(y), ("ucus-sondurme-test", "Uçuş Söndürme (Test)"))
        self.assertIn(str(y), t._otonom_komutlar()["grind"][0])

    def test_ayni_ad_ikinci_korpus_acar(self):
        self._kos("yeni")
        t = self._kos("yeni")
        self.assertEqual(t.durum()["aktif"]["petek"], "ucus-sondurme-test-2")

    def test_eser_inmezse_korpus_acilmaz(self):
        self.icerik = {}
        t = self._kos("yeni")
        self.assertIsNone(t.durum()["aktif"]["petek"])
        self.assertEqual([p.name for p in self.sp.parent.iterdir()], ["petek"])

    def test_mevcut_korpusa_ekler_ve_gecersiz_hedef(self):
        d = self.sp.parent / "diger"
        (d / "cleaned" / "yaw-damper-design").mkdir(parents=True)
        t = self._kos("diger")
        self.assertEqual([p.name for p in (d / "inbox").iterdir()], ["dutch-roll-analysis.pdf"])   # var olan elendi
        for kotu in ("yok", "..", "../petek", "diger/cleaned"):
            with self.assertRaises(tp.ToplamaHatasi):
                t.baslat("K", KONULAR, hedef=kotu)


class HttpTestleri(Temel):
    def setUp(self):
        super().setUp()
        self.srv = kp.sunucu_kur(self.sp, port=0, otomatik_isle=False)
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

    def test_hedefsiz_istek_yeni_korpus_ister(self):
        _, y = self._post("/api/toplama", {"islem": "baslat", "konu": "K", "konular": KONULAR})
        self.assertEqual((y["toplama"]["aktif"]["hedef"], y["toplama"]["aktif"]["petek"]), ("yeni", None))
        self.srv.toplama.bekle(20)

    def test_korpus_secimi(self):
        for ad in ("a", "b"):
            (self.sp / "cleaned" / ad).mkdir(parents=True)
        (self.sp.parent / "diger" / "cleaned").mkdir(parents=True)
        (self.sp / "index" / "vector").mkdir(parents=True)
        for ad in ("a", "_all", "silinmis"):              # b metne çevrildi ama dizini yok: henüz aranamaz
            (self.sp / "index" / "vector" / f"{ad}.npy").write_bytes(b"")
        self.assertEqual({p["slug"]: (p["eser"], p["hazirlanan"]) for p in kp.petek_listesi(self.sp)}, {"petek": (1, 1), "diger": (0, 0)})
        v = self.sp / "index" / "vector"                  # b dizinlendi ama ortak dizin (_all) yazılamadı: hâlâ aranamaz
        (v / "b.npy").write_bytes(b"")
        os.utime(v / "b.npy", (4e9, 4e9))
        self.assertEqual([(p["eser"], p["hazirlanan"]) for p in kp.petek_listesi(self.sp) if p["slug"] == "petek"], [(1, 1)])
        os.utime(v / "_all.npy", (4e9, 4e9))
        self.assertEqual([(p["eser"], p["hazirlanan"]) for p in kp.petek_listesi(self.sp) if p["slug"] == "petek"], [(2, 0)])
        self.assertEqual(self._post("/api/petek", {"slug": "yok"})[0], 404)
        self.assertEqual(self._post("/api/petek", {"slug": "../diger"})[0], 404)
        self.assertEqual(self._post("/api/petek", {"slug": "diger"}), (200, {"ok": True, "petek": "diger"}))
        # raf değişince soru korpusu ve araştırma kaydı yerinde kalır
        self.assertEqual((self.srv.space.name, self.srv.servis.space.name, self.srv.toplama.space.name),
                         ("diger", "petek", "petek"))

    def test_yabanci_site_reddedilir(self):
        kod, _ = self._post("/api/toplama", {"islem": "kapat"}, Origin="https://evil.example")
        self.assertEqual(kod, 403)


if __name__ == "__main__":
    unittest.main()

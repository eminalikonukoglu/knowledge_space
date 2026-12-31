# -*- coding: utf-8 -*-
"""Toplu metin → adımlar → kuyruk (adimlama.py, toplu_arastirma.py) testleri — ağ ve LLM yok."""
import json
import re
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import adimlama as ad  # noqa: E402
import toplama as tp  # noqa: E402
import toplu_arastirma as ta  # noqa: E402
import toplu_liste as tl  # noqa: E402
import test_toplama as tt  # noqa: E402

def _genis(m):
    """Genişletme isteğindeki her numaralı terime cevap verir."""
    t = re.findall(r"^(\d+)\. (.+)$", m.split("TERİMLER:\n", 1)[1], re.M)
    return json.dumps({no: {"en": x + " theory", "es": [x + " synonym"], "sorgular": [x + " design", x + " survey"],
                            "ilgili": ["washout filter"]} for no, x in t})


def _llm(m):
    if "HER BİRİNİ" in m:
        return _genis(m)
    if "alt_konular" in m:
        konu = m.split("ADIM: ", 1)[1].split("\n", 1)[1]
        return json.dumps({"terimler": [konu], "alt_konular": [konu + " stability"]})
    if "KULLANILMIŞ SORGULAR" in m:
        return '{"sorgular": ["washout filter design", "yaw damper", "tek"]}'
    return '{"1": 3, "2": 3, "3": 3, "4": 3, "5": 3}'


LISTE = """Buyur; terim listesi:

1. Döngülü Modeller
Temel Mimariler: Looped Transformer, Universal Transformer, Deep Equilibrium Models (DEQ), Adaptive (ACT, PonderNet) Halting

Latent Düşünme: Pause Tokens, Coconut

2. BitNet 1.58-bit
Yaklaşımlar: BitNet b1.58, QuIP#, NPU / DSP Offloading

3. Kesişim Noktaları
Ternary Looped Transformers

SRAM-Resident Ternary Looped LLM

Draft-OPD + Looped BitNet Decoding

Tree-Aware OPD

4. Kaynaklar
Metrikler: Exposure Gap, Joules-per-Token

Takip: arXiv cs.LG, ICLR, ICML
"""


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

    def test_terim_listesinde_hicbir_terim_kaybolmaz(self):
        r = self._b(LISTE)
        t = [ad.terimler(a["metin"]) for a in r["adimlar"]]
        self.assertEqual([len(x) for x in t], [4, 2, 3, 4, 2, 3])
        self.assertEqual(r["adimlar"][0]["baslik"], "Döngülü Modeller › Temel Mimariler")
        self.assertIn("Adaptive (ACT, PonderNet) Halting", t[0])           # parantez içindeki virgül bölmez
        self.assertEqual(t[2], ["BitNet b1.58", "QuIP#", "NPU / DSP Offloading"])
        self.assertIn("Draft-OPD + Looped BitNet Decoding", t[3])          # virgülsüz, alt alta satırlar
        self.assertEqual(t[5], ["arXiv cs.LG", "ICLR", "ICML"])            # son grup kapanış notu sanılmaz
        self.assertEqual(r["baslik"], "Döngülü Modeller")

    def test_uzun_terim_listesi_terim_ortasindan_bolunmez(self):
        hepsi = [f"method number {i}" for i in range(400)]
        r = self._b("1. Büyük\nGrup: " + ", ".join(hepsi) + "\n\n2. Öteki\nGrup: a1, b1, c1")
        self.assertEqual([t for a in r["adimlar"][:-1] for t in ad.terimler(a["metin"])], hepsi)
        self.assertTrue(all(len(a["metin"]) <= ad.ADIM_KAR + 100 for a in r["adimlar"]))

    def test_listede_tek_terimli_grup_ve_aciklama_kaybolmaz(self):
        aciklama = "Bu bölümde özellikle düşük hızda ortaya çıkan kararsızlıkların nedenlerini ve çözümlerini bulmak istiyorum."
        r = self._b(f"1. Kontrol\nYöntem: LQR, LQG, MPC, PID, H2\nÖlçüt: Perplexity\n{aciklama}\n\n2. Öteki\nGrup: a1, b1, c1")
        t = [ad.terimler(a["metin"]) for a in r["adimlar"]]
        self.assertIn(["LQR", "LQG", "MPC", "PID", "H2"], t)
        self.assertIn(["Perplexity"], t)
        self.assertTrue(any(aciklama in a["metin"] for a in r["adimlar"]))

    def test_duz_cumle_terim_listesi_sayilmaz(self):
        for m in ("Kanat, gövde ve kuyruk etkileşimini, özellikle düşük hızda nasıl değiştiğini ve bunun uçuşa etkisini açıkla.",
                  "Şunu araştır: rüzgâr tünelinde ölçülen sürükleme katsayısının hesaplamalı yöntemlerle karşılaştırılması ve hatası",
                  "LQR kontrol\n- Q seçimi"):
            self.assertEqual(ad.terim_gruplari(m), [])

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
    def test_terimin_kendisi_hep_aranir(self):
        g = ta.genisletme_coz({"en": "Medusa decoding", "es": ["parallel heads"], "sorgular": ["Medusa heads", "REST"],
                               "ilgili": ["EAGLE", "PonderNet"]}, "BitNet b1.58")
        self.assertEqual(g["sorgular"][0], "BitNet b1.58")                 # model adındaki nokta korunur
        self.assertIn("PonderNet", g["sorgular"])                          # ayırt edici tek kelime geçer
        for x in ("REST", "EAGLE"):                                        # başka anlama gelen tek kelime aranmaz
            self.assertNotIn(x, g["sorgular"])
        self.assertEqual(g["es"], ["parallel heads", "EAGLE", "PonderNet"])
        g = ta.genisletme_coz({"en": "Adaptive Computation Time", "es": ["adaptive computation time", "halting"],
                               "ilgili": ["Halting"], "sorgular": ["halting time", "time halting"]}, "ACT")
        self.assertEqual((g["es"], g["sorgular"]), (["halting"], ["Adaptive Computation Time", "halting time"]))

    def test_atlanan_ve_bozuk_cevap(self):
        self.assertEqual(ta.genisletme_coz({"atla": True}, "ICLR")["durum"], "atla")
        for d in (None, "x", {}, {"sorgular": "x"}, {"sorgular": [3, "ş ğ"]}):
            self.assertIsNone(ta.genisletme_coz(d, "Türkçe terim"))

    def test_birlesik_terim_tek_sorguya_sikismaz(self):
        self.assertEqual(ta.acik_sorgu("NPU / DSP Offloading"), [])
        self.assertEqual(ta.acik_sorgu("Adaptive Computation Time (ACT)"), ["Adaptive Computation Time"])
        self.assertEqual(ta.acik_sorgu("QuIP# quantization"), ["QuIP# quantization"])
        self.assertEqual(ta.acik_sorgu("H2O (Heavy-Hitter Oracle)"), ["H2O Heavy-Hitter Oracle"])
        self.assertEqual(ta._sorgu("NPU and DSP offloading for LLM inference"), "NPU DSP offloading LLM inference")
        self.assertEqual(ta._sorgu("SWIFT vs Kangaroo"), "SWIFT Kangaroo")


class ListeTestleri(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.l = tl.Liste(Path(self._t.name) / "a.sqlite")

    def test_ayni_eser_tek_satir_butun_kelimelerde_sayilir(self):
        for adim, t in (("1", "yaw damper"), ("2", "dutch roll")):
            self.l.terim_yaz(self.l.terim_ekle(adim, [t])[0], t, [], [t], "tamam")
        kapali = tt._eser(1, "Yaw Damper Design", kullanim="belirsiz")
        self.assertEqual(self.l.sonuc_yaz("A", "Yaw Damper", "1", [kapali]), 1)
        self.assertEqual(self.l.sonuc_yaz("B", "dutch roll", "2", [tt._eser(9, "Yaw damper design")]), 0)
        e = self.l.ham("1", 10)
        self.assertEqual((len(e), e[0]["kullanim"], e[0]["url"][-5:]), (1, "acik", "9.pdf"))      # açık lisanslı kopya yeğlenir
        self.l.guncelle([{**e[0], "durum": "aday", "puan": 3}])
        self.assertEqual([t["bulunan"] for t in self.l.terimler()["kayitlar"]], [1, 1])
        self.assertEqual(self.l.sayfa(terim=2)["toplam"], 1)
        self.assertEqual((self.l.sorulan("A"), self.l.sorulan("C")), ({"damper yaw": 1}, {}))

    def test_ayni_eser_farkli_adla_ve_ayni_adli_baska_eser(self):
        def ax(no, ad, yazar, site="arXiv"):
            return tp._aday(site, f"https://arxiv.org/pdf/{no}", ad, yazar, 2024, "x", "acik", f"https://arxiv.org/abs/{no}")
        self.l.sonuc_yaz("A", "q", "1", [ax("2402.17764v1", "The Era of 1-bit LLMs", "Shuming Ma"),
                                         ax("2402.17764", "The Era of 1-bit LLMs: All in 1.58 Bits", "Ma, S.", "HuggingFace")])
        self.assertEqual(self.l.say(), {"ham": 1})                         # aynı arXiv numarası, başlık değişmiş
        doi = tp._aday("HAL", "https://hal.science/x.pdf", "Introduction", "Ann Smith", 2020, "x", "acik", "https://doi.org/10.1234/ab")
        self.l.sonuc_yaz("B", "q", "1", [doi, tt._eser(7, "Introduction", "Bob Jones"), tt._eser(8, "Introduction", "Jones, B.")])
        self.assertEqual(self.l.say(), {"ham": 3})                         # adı aynı, yazarı başka olan eser kaybolmaz
        self.l.guncelle([{**c, "durum": "aday"} for c in self.l.ham("1", -1)])
        self.assertEqual(self.l.say(), {"aday": 3})

    def test_kesintide_kitapliga_girmis_eser_yeniden_inmez(self):
        self.l.sonuc_yaz("A", "q", "1", [tt._eser(1, "Yaw Damper Design"), tt._eser(2, "Dutch Roll")])
        self.l.guncelle([{**c, "durum": "indiriliyor"} for c in self.l.ham("1", -1)])
        self.l.sifirla({"yaw damper design"})
        self.assertEqual({c["eser"]: c["durum"] for c in self.l.sayfa()["kayitlar"]},
                         {"Yaw Damper Design": "teslim", "Dutch Roll": "aday"})

    def test_tekrar_anahtarlari_farkli_adlari_birlestirmez(self):
        a = tl.terim_anahtarlari
        self.assertEqual(a("H2O (Heavy-Hitter Oracle)"), ["h2o", "heavy hitter oracle"])
        for x, y in (("QuIP", "QuIP#"), ("C++", "C"), ("BitNet b1.58", "BitNet b158"), ("EAGLE", "EAGLE-2"), ("Loss", "Los"),
                     ("Quantization (LLM)", "Pruning (LLM)"), ("W1.58A8", "W1.58A4")):
            self.assertFalse(set(a(x)) & set(a(y)), (x, y))
        self.assertEqual(tl.sorgu_anahtari("QuIP# Quantization"), tl.sorgu_anahtari("quantization  quip#"))

    def test_sayfa_suzgec_ve_csv(self):
        self.l.sonuc_yaz("A", "q", "1", [tt._eser(i, f"Work {i}") for i in range(250)] + [tt._eser(999, "=cmd()")])
        self.l.guncelle([{**c, "durum": "aday" if c["eser"] != "Work 7" else "elendi", "puan": 2} for c in self.l.ham("1", -1)])
        s = self.l.sayfa(sayfa=3)
        self.assertEqual((s["toplam"], len(s["kayitlar"]), s["sayilar"]), (250, 50, {"aday": 250, "elendi": 1}))
        self.assertEqual(self.l.sayfa(ara="work 24")["toplam"], 11)
        self.assertEqual(self.l.sayfa(durum="elendi")["kayitlar"][0]["eser"], "Work 7")
        c = self.l.csv({"1": "Birinci"}, {"aday": "Uygun"}).decode("utf-8-sig").splitlines()
        self.assertEqual((len(c), c[0].split(";")[1]), (251, "Eser"))
        self.assertTrue(any(";'=cmd();" in x for x in c))                  # hücre formül olarak çalışmaz


class KuyrukTestleri(tt.Temel):
    ADIMLAR = [{"baslik": "Birinci", "metin": "yaw damper"}, {"baslik": "İkinci", "metin": "dutch roll"}]

    def setUp(self):
        super().setUp()
        for ad, d in (("MOLA", (0, 0)), ("ARXIV_ARA", 0), ("LLM_MOLA", (0, 0)), ("EN_COK_HIZ", 0.0), ("EN_AZ_ARA", 0.0)):
            y = mock.patch.object(ta, ad, d)
            y.start()
            self.addCleanup(y.stop)

    def _kur(self, llm=_llm, ara=None):
        self.icerik["4"] = "Dutch Roll Analysis by Bob Jones"
        self.sorulan = []

        def varsayilan(s, g):
            self.sorulan.append(s)
            return iter([dict(e) for e in self.eserler])
        return self._top(llm, ara=ara or varsayilan)

    def _bekle(self, kosul, sn=20):
        son = time.monotonic() + sn
        while not kosul():
            self.assertLess(time.monotonic(), son, "beklenen durum oluşmadı")
            time.sleep(0.02)

    def _durumlar(self, t):
        return [a["durum"] for a in t.durum()["plan"]["adimlar"]]

    def test_adimlar_tek_korpusta_toplanir(self):
        t = self._kur()
        t.toplu_baslat("Büyük Kitaplık", self.ADIMLAR, hedef="yeni")
        t.bekle(30)
        d = t.durum()
        self.assertEqual(self._durumlar(t), ["bitti", "bitti"])
        self.assertEqual((d["plan"]["durum"], d["plan"]["petek"]), ("bitti", "buyuk-kitaplik"))
        y = self.sp.parent / "buyuk-kitaplik"
        adlar = sorted(p.name for p in (y / "inbox").iterdir())
        self.assertIn("yaw-damper-design.pdf", adlar)
        self.assertNotIn("dutch-roll-analysis.pdf", adlar)             # lisansı belirsiz: onaysız inmez
        self.assertEqual(len(adlar), len(set(adlar)))
        self.assertEqual(sorted(p.name for p in self.sp.parent.iterdir()), ["buyuk-kitaplik", "petek"])   # adım başına korpus açılmaz
        self.assertIn("washout filter design", self.sorulan)           # bulunanlardan ek tur
        self.assertEqual(len(self.sorulan), len(set(map(tl.sorgu_anahtari, self.sorulan))))      # aynı sorgu yinelenmez
        # onay bekleyenler tek listede, tekrarsız
        self.assertEqual((d["aktif"]["durum"], d["bulunanlar"]), ("onay", []))
        b = [c for c in t.toplu_eserler()["kayitlar"] if c["eser"] == "Dutch Roll Analysis"]
        self.assertEqual([c["durum"] for c in b], ["aday"])
        t.indir([b[0]["id"]])
        t.bekle(20)
        self.assertTrue((y / "inbox" / "dutch-roll-analysis.pdf").is_file())
        self.assertIn(b"Dutch Roll Analysis", t.toplu_csv())
        t.kapat()
        self.assertIsNone(t.durum()["plan"])
        with self.assertRaises(tp.ToplamaHatasi):
            t.toplu_eserler()

    def test_listedeki_her_terim_genisletilir_ve_aranir(self):
        t = self._kur()
        t.toplu_baslat("K", t.adimla(LISTE)["adimlar"], hedef="yeni")
        t.bekle(60)
        k = t.toplu_terimler()
        yazili = [x for x in k["kayitlar"] if x["durum"] != "ek"]
        self.assertEqual((len(yazili), {x["durum"] for x in yazili}), (18, {"tamam"}))
        self.assertTrue(all(len(x["sorgular"]) >= 2 for x in yazili))
        self.assertIn("BitNet b1.58", self.sorulan)
        self.assertEqual([a["terim_sayisi"] for a in t.durum()["plan"]["adimlar"]], [4, 2, 3, 4, 2, 3])
        self.assertEqual({tl.sorgu_anahtari(s) for x in k["kayitlar"] for s in x["sorgular"]},
                         set(map(tl.sorgu_anahtari, self.sorulan)))

    def test_kontrol_bekleyenler_yeni_kuralla_bir_kez_yeniden_denetlenir(self):
        import kimlik
        self.eserler = [tt._eser(1, "Yaw Damper Design", "Smith A"), tt._eser(2, "Yaw Damper Study", "Jones B")]
        self.icerik.update({"1": "Yaw Damper Design by Ann Smith1", "2": "Yaw Damper Study by somebody else"})
        t = self._kur()
        with mock.patch.object(kimlik, "_soyad_adaylari", return_value=[]):         # eski kural
            t.toplu_baslat("K", self.ADIMLAR[:1], hedef="yeni")
            t.bekle(60)
        durum = lambda: {c["eser"]: c["durum"] for c in t.toplu_eserler()["kayitlar"]}      # noqa: E731
        self.assertEqual(durum(), {"Yaw Damper Design": "kontrol", "Yaw Damper Study": "kontrol"})
        p, l = t.v["plan"], t._liste()
        t._dur.clear()
        t._kontrol_yenile(p, l)
        self.assertEqual(durum()["Yaw Damper Design"], "kontrol")                   # bu sürümle zaten denetlendi
        p["kimlik"] = ta.KIMLIK - 1
        t._kontrol_yenile(p, l)
        self.assertEqual(durum(), {"Yaw Damper Design": "teslim", "Yaw Damper Study": "kontrol"})
        self.assertTrue((t._hedef() / "inbox" / "yaw-damper-design.pdf").is_file())
        self.assertEqual(p["kimlik"], ta.KIMLIK)

    def test_adim_basina_eser_siniri_yok(self):
        self.eserler = [tt._eser(i, f"Yaw Damper Study {i}") for i in range(100, 170)]
        self.icerik = {str(i): f"Yaw Damper Study {i} by Ann Smith" for i in range(100, 170)}
        t = self._kur(lambda m: _llm(m) if "KAYITLAR" not in m else json.dumps({str(i): 3 for i in range(1, 26)}))
        t.toplu_baslat("K", self.ADIMLAR[:1], hedef="yeni")
        t.bekle(240)            # dolu işlemcide 70 indirme bir dakikayı aşabilir; bitince hemen döner
        self.assertEqual(t.durum()["plan"]["adimlar"][0]["eklenen"], 70)

    def test_llm_eksik_birakirsa_terim_tek_basina_sorulur(self):
        def llm(m):
            if "HER BİRİNİ" in m and m.count("\n2. "):
                return json.dumps({"1": json.loads(_genis(m))["1"]})            # toplu cevapta yalnız ilk terim var
            return _llm(m)
        t = self._kur(llm)
        t.toplu_baslat("K", [{"baslik": "L", "metin": "Grup: yaw damper, dutch roll, spiral mode"}], hedef="yeni")
        t.bekle(30)
        self.assertEqual([x["durum"] for x in t.toplu_terimler()["kayitlar"][:3]], ["tamam"] * 3)

    def test_tek_tuk_cevapsiz_terim_yeniden_sorulur(self):
        say = {"n": 0}

        def llm(m):
            if "HER BİRİNİ" in m and "GRACE" in m:
                say["n"] += 1
                if say["n"] <= 2:
                    return "cevap bozuk"
            return _llm(m)
        t = self._kur(llm)
        t.toplu_baslat("K", [{"baslik": "L", "metin": "Grup: yaw damper, GRACE"}], hedef="yeni")
        t.bekle(30)
        self.assertEqual({x["terim"]: x["durum"] for x in t.toplu_terimler()["kayitlar"] if x["durum"] != "ek"},
                         {"yaw damper": "tamam", "GRACE": "tamam"})

    def test_llm_yoksa_genisletmeden_taramaz(self):
        t = self._kur(None)
        t.toplu_baslat("K", [{"baslik": "L", "metin": "Grup: yaw damper, dutch roll"}], hedef="yeni")
        t.bekle(30)
        self.assertEqual((t.durum()["plan"]["durum"], self.sorulan), ("durdu", []))
        self.assertEqual(t.durum()["gunluk"][0]["metin"], ta.LLM_YOK)
        self.assertEqual([x["durum"] for x in t.toplu_terimler()["kayitlar"]], ["ham", "ham"])   # kuyruk yerinde duruyor

    def test_butun_terimler_genisletmeden_once_kuyruga_girer(self):
        gorulen = []

        def llm(m):
            if "HER BİRİNİ" in m:
                gorulen.append(self.t.toplu_terimler()["toplam"])
            return _llm(m)
        t = self.t = self._kur(llm)
        t.toplu_baslat("K", t.adimla(LISTE)["adimlar"], hedef="yeni")
        t.bekle(60)
        self.assertEqual(set(gorulen), {18})
        g = [o["metin"] for o in t.durum()["gunluk"]][::-1]
        self.assertEqual(g[1], "18 anahtar kelime kuyruğa alındı")

    def test_adimlar_arasi_tekrar_bir_kez_genisler_ve_aranir(self):
        istenen = []

        def llm(m):
            if "HER BİRİNİ" in m:
                istenen.extend(re.findall(r"^\d+\. (.+)$", m.split("TERİMLER:\n", 1)[1], re.M))
            return _llm(m)
        t = self._kur(llm)
        adimlar = [{"baslik": "A", "metin": "A: Test-Time Training (TTT), Yaw Dampers, dutch roll"},
                   {"baslik": "B", "metin": "B: TTT, yaw-damper, spiral mode"},
                   {"baslik": "C", "metin": "C: Dutch Roll, YAW DAMPER"}]
        self.assertEqual(t._terim_ozeti([x for a in adimlar for x in ad.terimler(a["metin"])]), {"toplam": 8, "tekrar": 4})
        t.toplu_baslat("K", adimlar + [dict(adimlar[2])], hedef="yeni")         # aynı adım iki kez yapıştırılmış
        t.bekle(60)
        self.assertEqual(sorted(istenen), ["Test-Time Training (TTT)", "Yaw Dampers", "dutch roll", "spiral mode"])
        self.assertEqual(len(self.sorulan), len(set(map(tl.sorgu_anahtari, self.sorulan))))
        k = {(x["adim"], x["terim"]): x for x in t.toplu_terimler()["kayitlar"]}
        self.assertEqual((k["2", "TTT"]["durum"], k["2", "TTT"]["asil_adim"]), ("tekrar", "1"))
        self.assertEqual(k["2", "yaw-damper"]["bulunan"], k["1", "Yaw Dampers"]["bulunan"])      # sonuçları asıl terimden görünür
        self.assertGreater(k["2", "yaw-damper"]["bulunan"], 0)
        d = t.durum()["plan"]["adimlar"]
        self.assertEqual([(a["durum"], a["terim_sayisi"]) for a in d], [("bitti", 3), ("bitti", 3), ("bitti", 2)])
        self.assertEqual(d[2]["not"], "Önceki adımlarda aranıyor")

    def test_cikarilan_adimin_ortak_terimi_oteki_adimda_aranir(self):
        with tempfile.TemporaryDirectory() as k:
            l = tl.Liste(Path(k) / "a.sqlite")
            a, b = l.terim_ekle("1", ["Yaw Damper", "Dutch Roll"])
            self.assertEqual(l.terim_ekle("2", ["yaw dampers"]), [])
            l.terim_yaz(a, "yaw damper", [], ["yaw damper design"], "tamam")
            self.assertEqual(l.adim_cikar("1"), {"2"})
            self.assertEqual([(x["terim"], x["adim"], x["durum"]) for x in l.terimler()["kayitlar"]], [("Yaw Damper", "2", "tamam")])
            self.assertEqual(l.sorgular("2"), [("yaw damper design", "2")])
            self.assertEqual(len(l.terim_ekle("3", ["Dutch roll", "Yaw Damper"])), 1)      # silinen terim yeniden eklenebilir

    def test_llm_kesintisi_gecince_kuyruk_kendisi_surer(self):
        say = {"n": 0}

        def llm(m):
            say["n"] += 1
            return None if 3 <= say["n"] <= 6 else _llm(m)
        t = self._kur(llm)
        with mock.patch.object(ta, "LLM_PARALEL", 1), mock.patch.object(ta, "LLM_MOLA", (0,) * 6):
            t.toplu_baslat("K", self.ADIMLAR, hedef="yeni")
            t.bekle(40)
        self.assertEqual(self._durumlar(t), ["bitti", "bitti"])
        self.assertTrue(all(x["durum"] in ("tamam", "ek", "tekrar") for x in t.toplu_terimler()["kayitlar"]))
        self.assertTrue(any("bağlantı bekleniyor" in o["metin"] for o in t.durum()["gunluk"]))

    def test_cevapsiz_kaynak_sonra_yeniden_denenir(self):
        say = {"n": 0}

        def ara(s, g):
            say["n"] += 1
            if say["n"] <= 6:                # ilk adımda kaynak kapalı, sonra açılıyor
                raise OSError("kapali")
            self.sorulan.append(s)
            return iter([dict(e) for e in self.eserler])
        t = self._kur(ara=ara)
        t.toplu_baslat("K", self.ADIMLAR, hedef="yeni")
        t.bekle(30)
        self.assertEqual(self._durumlar(t), ["bitti", "bitti"])
        hepsi = {tl.sorgu_anahtari(s) for x in t.toplu_terimler()["kayitlar"] for s in x["sorgular"]}
        self.assertEqual(hepsi - set(map(tl.sorgu_anahtari, self.sorulan)), set())
        self.assertTrue(any("yeniden denenecek" in o["metin"] for o in t.durum()["gunluk"]))

    def _iki_kaynak(self, ikinci, llm=_llm):
        t = self._kur(llm)
        t.kaynaklar = t.kaynaklar + [("Yavaş", "Makale", ikinci, ("ntrs.nasa.gov",), 0)]
        return t

    def test_takilan_kaynak_otekileri_bekletmez_eksigi_sonra_tamamlanir(self):
        acik, sorulan2 = [False], []

        def ikinci(s, g):
            if not acik[0]:
                raise urllib.error.HTTPError("u", 429, "Rate exceeded", None, None)
            sorulan2.append(s)
            return iter([tt._eser(50, "Yaw Damper Late Find")])
        t = self._iki_kaynak(ikinci)
        t.toplu_baslat("K", self.ADIMLAR, hedef="yeni")
        t.bekle(30)
        d = t.durum()["plan"]
        self.assertEqual((d["durum"], self._durumlar(t)), ("bitti", ["bitti", "bitti"]))      # sağlam kaynakla bitti
        self.assertGreater(d["sayilar"]["teslim"], 0)
        self.assertEqual(d["eksik"], len(self.sorulan))
        self.assertTrue(any("hız sınırı koydu" in o["metin"] for o in t.durum()["gunluk"]))
        acik[0], ilk = True, list(self.sorulan)
        self.icerik["50"] = "Yaw Damper Late Find by Ann Smith"
        t.toplu_devam()                                                                    # yalnız cevapsız kalanlar aranır
        t.bekle(30)
        d = t.durum()["plan"]
        self.assertEqual((d["durum"], d["eksik"], self.sorulan), ("bitti", 0, ilk))
        self.assertEqual(set(map(tl.sorgu_anahtari, sorulan2)), set(map(tl.sorgu_anahtari, ilk)))
        self.assertEqual([c["durum"] for c in t.toplu_eserler(ara="late find")["kayitlar"]], ["teslim"])

    def test_yazilamayan_sonuc_kaybolmaz_kuyruk_kilitlenmez(self):
        t, asil, say = self._kur(), tl.Liste.sonuc_yaz, {"n": 0}

        def bozuk(l, *a, **k):
            say["n"] += 1
            if say["n"] in (1, 4, 5):
                raise OSError("disk kilitli")
            return asil(l, *a, **k)
        with mock.patch.object(tl.Liste, "sonuc_yaz", bozuk):
            t.toplu_baslat("K", self.ADIMLAR, hedef="yeni")
            t.bekle(30)
        d = t.durum()["plan"]
        self.assertEqual((d["durum"], d["eksik"]), ("bitti", 0))
        hepsi = {tl.sorgu_anahtari(s) for x in t.toplu_terimler()["kayitlar"] for s in x["sorgular"]}
        self.assertEqual(set(t._liste().sorulan("NASA NTRS")), hepsi)

    def test_aramayi_reddeden_kaynak_atlanir(self):
        def ikinci(s, g):
            raise urllib.error.HTTPError("u", 404, "Not Found", None, None)
        t = self._iki_kaynak(ikinci)
        t.toplu_baslat("K", t.adimla(LISTE)["adimlar"], hedef="yeni")
        t.bekle(60)
        self.assertEqual((t.durum()["plan"]["durum"], t.durum()["plan"]["eksik"]), ("bitti", 0))
        self.assertTrue(any("kabul etmiyor (HTTP 404)" in o["metin"] for o in t.durum()["gunluk"]))

    def test_internet_kesilince_kuyruk_bekler_kaybetmez(self):
        kesik = [True]

        def ara(s, g):
            if kesik[0]:
                raise OSError("ag yok")
            self.sorulan.append(s)
            return iter([dict(e) for e in self.eserler])
        t = self._kur(ara=ara)
        t.toplu_baslat("K", self.ADIMLAR, hedef="yeni")
        t.bekle(30)
        self.assertEqual((t.durum()["plan"]["durum"], self._durumlar(t)), ("durdu", ["bekliyor", "bekliyor"]))
        self.assertIn(ta.KAYNAK_YOK, [o["metin"] for o in t.durum()["gunluk"]])
        kesik[0] = False
        t.toplu_devam()
        t.bekle(30)
        self.assertEqual(self._durumlar(t), ["bitti", "bitti"])

    def test_indirme_sunucusu_kapaliysa_eserler_yanmaz(self):
        self.eserler = [tt._eser(i, f"Yaw Damper Study {i}") for i in range(100, 300)]
        t = self._kur(lambda m: _llm(m) if "KAYITLAR" not in m else json.dumps({str(i): 3 for i in range(1, 26)}))
        self.icerik = {}
        t.toplu_baslat("K", self.ADIMLAR[:1], hedef="yeni")
        t.bekle(60)
        d = t.durum()
        self.assertEqual((d["plan"]["durum"], d["plan"]["sayilar"]), ("durdu", {"aday": 200}))
        self.assertIn(ta.INDIRME_YOK, [o["metin"] for o in d["gunluk"]])

    def _yavas_tarama(self, t, acik):
        """İkinci kaynak `acik` olana dek aramada bekler: tarama sürüyor sayılır."""
        def ikinci(s, g):
            acik.wait(20)
            return iter([])
        t.kaynaklar = t.kaynaklar + [("Yavaş", "Makale", ikinci, ("ntrs.nasa.gov",), 0)]

    def test_tarama_surerken_en_uygunlar_iner(self):
        acik, t = threading.Event(), self._kur()
        self._yavas_tarama(t, acik)
        with mock.patch.multiple(ta, ERKEN_ARA=0.02, ELE_ESIK=1):
            t.toplu_baslat("K", self.ADIMLAR, hedef="yeni")
            self._bekle(lambda: (t.durum()["plan"]["sayilar"] or {}).get("teslim"))
            d = t.durum()
            self.assertEqual((d["plan"]["asama"], d["plan"]["durum"]), ("tarama", "suruyor"))
            self.assertEqual(d["aktif"]["adimlar"]["indirme"]["not"], "tarama sürerken")
            self.assertTrue(any((self.sp.parent / d["plan"]["petek"] / "inbox").iterdir()))      # işleyici çalışmaya başlayabilir
            acik.set()
            t.bekle(60)
        self.assertEqual(self._durumlar(t), ["bitti", "bitti"])
        ad = [p.name for p in (self.sp.parent / t.durum()["plan"]["petek"] / "inbox").iterdir()]
        self.assertEqual(len(ad), t.durum()["plan"]["sayilar"]["teslim"])                        # hiçbiri iki kez inmedi

    def test_isleme_kuyrugu_doluyken_erken_inmez(self):
        acik, t = threading.Event(), self._kur()
        self._yavas_tarama(t, acik)
        (self.sp / "inbox").mkdir()
        (self.sp / "inbox" / "bekleyen.pdf").write_bytes(b"x")
        with mock.patch.multiple(ta, ERKEN_ARA=0.02, ELE_ESIK=1), mock.patch.object(ta, "ERKEN_KUYRUK", 1):
            t.toplu_baslat("K", self.ADIMLAR, hedef="petek")
            self._bekle(lambda: (t.durum()["plan"]["sayilar"] or {}).get("aday"))
            time.sleep(0.3)
            self.assertFalse(t.durum()["plan"]["sayilar"].get("teslim"))
            acik.set()
            t.bekle(60)
        self.assertGreater(t.durum()["plan"]["sayilar"]["teslim"], 0)

    def test_tarama_surerken_inmeyen_eser_sonra_yeniden_denenir(self):
        acik, t, kapali = threading.Event(), self._kur(), [True]
        self._yavas_tarama(t, acik)
        asil, deneme = t._indir_fn, []

        def indir(url, hedef):
            deneme.append(url)
            return (False, "HTTP 503") if kapali[0] else asil(url, hedef)
        t._indir_fn = indir
        with mock.patch.multiple(ta, ERKEN_ARA=0.02, ELE_ESIK=1):
            t.toplu_baslat("K", self.ADIMLAR, hedef="yeni")
            self._bekle(lambda: (t.durum()["plan"]["sayilar"] or {}).get("elle"))
            time.sleep(0.5)
            self.assertEqual(len(deneme), len(set(deneme)))   # aynı eser tarama boyunca tekrar tekrar denenmez
            kapali[0] = False
            acik.set()
            t.bekle(60)
        s = t.durum()["plan"]["sayilar"]
        self.assertGreater(s["teslim"], 0)
        self.assertFalse(any(x.get("erken") for x in t._liste().onay_bekleyen()))

    def test_ani_kapanmada_erken_inmeyen_kaybolmaz(self):
        l = tl.Liste(self.sp / "l.sqlite")
        l.sonuc_yaz("K", "s", "1", [tt._eser(1, "Yaw Damper"), tt._eser(2, "Dutch Roll")])
        a, b = l.ham("1", 9)
        l.guncelle([{**a, "durum": "elle", "erken": True, "not": "HTTP 503"}, {**b, "durum": "elle", "not": "HTTP 404"}])
        l.sifirla()
        self.assertEqual(l.say(), {"aday": 1, "elle": 1})
        self.assertEqual([x["eser"] for x in l.indirilecek(None, -1)], ["Yaw Damper"])

    def test_hic_sonuc_vermeyen_kaynak_birakilir(self):
        bos = []

        def ikinci(s, g):
            bos.append(s)
            return iter([])
        t = self._iki_kaynak(ikinci)
        with mock.patch.object(ta, "BOS_SORGU", 5):
            t.toplu_baslat("K", self.ADIMLAR, hedef="yeni")
            t.bekle(60)
            self.assertEqual((len(bos), t.durum()["plan"]["durum"], t.durum()["plan"]["eksik"]), (5, "bitti", 0))
            self.assertGreater(len(self.sorulan), 5)
            self.assertTrue(any("ilk 5 aramada indirilebilir açık dosya çıkmadı" in o["metin"] for o in t.durum()["gunluk"]))
            t = self._iki_kaynak(ikinci)                 # hiçbir kaynak konuyu tutmuyor: kesinti sanılıp beklenmez
            t.kapat()
            t.toplu_baslat("Boş", t.adimla(LISTE)["adimlar"], hedef="yeni")
            t.bekle(60)
        self.assertEqual((t.durum()["plan"]["durum"], t.durum()["plan"]["liste"]), ("bitti", 0))

    def test_onceki_surumun_kuyrugu_kayipsiz_tasinir(self):
        def e(i, durum, adim=None, **ek):
            return {"id": f"e{i}", "eser": f"Yaw Damper Study {i}", "yazar": f"A {i}", "yil": 2020, "site": "Zenodo", "url": f"https://z/{i}",
                    "sayfa_url": f"https://z/s{i}", "lisans": "", "kullanim": "izin", "ozet": "", "puan": 2, "durum": durum, "not": "",
                    **({"adim": adim} if adim else {}), **ek}
        d = self.sp / "outputs" / "collecting"
        (d / "gecmis").mkdir(parents=True)
        adimlar = [{"id": "1", "baslik": "Bir", "metin": "Grup: yaw damper, roll damper, flutter", "durum": "bitti", "not": "", "eklenen": 1, "konular": []},
                   {"id": "2", "baslik": "İki", "metin": "Grup: gust load, flutter, dutch roll", "durum": "suruyor", "not": ""},
                   {"id": "3", "baslik": "Üç", "metin": "Grup: aileron, rudder, elevator", "durum": "bekliyor", "not": ""}]
        plan = {"id": "18f5", "baslik": "Eski", "baglam": "", "hedef": "yeni", "petek": None, "durum": "suruyor", "adimlar": adimlar}
        aktif = {"id": "18f5-2", "konu": "İki", "konular": [], "anahtar_kelimeler": [], "hedef": "yeni", "petek": None,
                 "korpus_adi": "Eski", "durum": "suruyor", "baslangic": "", "adimlar": {x: {"durum": "bekliyor"} for x in tp.ADIMLAR}}
        v = {"aktif": aktif, "sira": [], "gunluk": [], "bulunan": {}, "otonom": None, "plan": plan,
             "adaylar": [e(5, "teslim"), e(6, "indiriliyor"), e(7, "ham"), e(8, "elendi")]}
        (d / "arastirma.json").write_text(json.dumps(v), encoding="utf-8")
        (d / "gecmis" / "18f5-1.json").write_text(json.dumps({"adaylar": [e(1, "teslim"), e(2, "aday"), e(9, "elendi")]}), encoding="utf-8")
        bek = json.dumps([e(1, "aday", "1"), e(2, "aday", "1"), e(3, "kontrol", "1", dosya="x.pdf"), e(4, "elle", "1")])
        (d / "toplu_bekleyen.json").write_text(bek, encoding="utf-8")
        for _ in range(2):                                      # ikinci açılış yeniden taşımaz
            t = self._kur()
            p = t.durum()["plan"]
            self.assertEqual(p["sayilar"], {"teslim": 2, "aday": 2, "kontrol": 1, "elle": 1})
            self.assertEqual([(a["durum"], a["eklenen"], a["onay"]) for a in p["adimlar"]],
                             [("bekliyor", 1, 3), ("bekliyor", 1, 1), ("bekliyor", 0, 0)])
            self.assertEqual((p["durum"], p["otomatik"]), ("durdu", True))
            self.assertEqual(sum("taşındı: 6 eser" in o["metin"] for o in t.durum()["gunluk"]), 1)
        self.assertEqual((d / "toplu_bekleyen.json").read_text("utf-8"), bek)
        self.assertEqual(json.loads((d / "onceki_surum" / "arastirma-18f5.json").read_text("utf-8"))["plan"]["adimlar"][0]["eklenen"], 1)
        self.assertTrue(t.kendisi_devam())
        t.bekle(60)
        p = t.durum()["plan"]
        self.assertEqual(p["durum"], "bitti")
        self.assertEqual(t.toplu_terimler()["toplam"] >= 8, True)          # 9 terim, "flutter" ortak
        self.assertGreaterEqual(p["sayilar"]["teslim"], 2)
        self.assertEqual(p["sayilar"]["kontrol"], 1)

    def test_kaynak_seridi_hizi(self):
        l = mock.Mock(sorulan=lambda ad: {"b": 1}, kaynak_sayilari=dict)
        x = ta._Serit(("K", "", None, (), 3.0), l, [("a", "1"), ("b", "1"), ("c", "2")])
        self.assertEqual((x.bas(), x.bekletir("1"), x.bekletir("2")), (("a", "1"), True, False))     # b önceden soruldu
        sinir = urllib.error.HTTPError("u", 429, "", None, None)
        with mock.patch.object(ta, "EN_COK_HIZ", 60.0):
            self.assertTrue(x.hata(("a", "1"), sinir))
            self.assertEqual((x.hiz, x.mola, list(x.kuyruk)), (6.0, 1, [("c", "2"), ("a", "1")]))
            for _ in range(6):
                x.hata(x.bas(), sinir)
        self.assertEqual((x.hiz, x.eksik, len(x.kuyruk)), (60.0, 0, 2))      # sınır sürdükçe sorgu harcanmaz
        x.tamam(x.bas(), 4)
        self.assertEqual((x.mola, x.sayi, x.hiz), (0, 4, 54.0))
        self.assertFalse(x.bekletir(x.bas()[1]))                              # yavaşlamış kaynak adımı bekletmez

    def test_bos_donen_terimin_genisletmeleri_sona_kalir(self):
        l = mock.Mock(sorulan=lambda ad: {"x": 0, "y": 0, "a": 0, "b": 2}, kaynak_sayilari=dict)
        ana = {"a": {"a"}, "b": {"b"}, "c": {"c"}, "a1": {"a"}, "a2": {"a"}, "b1": {"b"}, "ab": {"a", "b"}, "c1": {"c"}}
        sorgular = [(s, "1") for s in ("a1", "b1", "ab", "a2", "c", "c1")]
        with mock.patch.object(ta, "BOS_SORGU", 4):
            x = ta._Serit(("K", "", None, (), 0), l, sorgular, ana)
            self.assertEqual((x.bas(), x.kalan), (("a1", "1"), 6))                  # 4 aramanın 1'i dolu: verimsiz sayılmaz
            x.tamam(("a1", "1"), 0)
            self.assertEqual((x.bas(), x.kalan), (("b1", "1"), 5))                  # 5'te 4 boş: b'nin kendisi dolu, aranır
            for s in ("b1", "ab"):
                x.tamam((s, "1"), 0)
            self.assertEqual((x.bas(), list(x.son)), (("c", "1"), [("a2", "1")]))   # a boştu: a2 sona kaldı
            x.tamam(("c", "1"), 0)
            self.assertEqual((x.bas(), x.kalan, x.bekletir("1")), (("a2", "1"), 2, False))
            x.tamam(("a2", "1"), 0)
            self.assertEqual((x.son_bos, x.bas()), (1, ("c1", "1")))
            x.son_bos = 4
            self.assertEqual((x.bas(), x.kalan, x.birakti, x.toplam), (None, 0, 1, 5))
        x = ta._Serit(("DataCite", "", None, (), 0), l, [("c", "1"), ("c1", "1")], ana)
        x.ekle([("yeni", "1")])
        self.assertEqual(list(x.kuyruk), [("c", "1")])                              # yavaş kaynakta yalnız terimin kendisi

    def test_eser_butun_adimlarin_konusuna_gore_puanlanir(self):
        istem = []

        def llm(m):
            if "KAYITLAR" in m:
                istem.append(m)
            return _llm(m)
        t = self._kur(llm)
        t.toplu_baslat("Uçuş", self.ADIMLAR, hedef="yeni")
        t.bekle(60)
        self.assertTrue(istem)
        for m in istem:
            self.assertNotIn("ARAŞTIRMA:", m)
            self.assertTrue("yaw damper" in m.split("KAYITLAR")[0] and "dutch roll" in m.split("KAYITLAR")[0])
        self.assertEqual(t.durum()["plan"]["eleme"] if "eleme" in t.durum()["plan"] else t.v["plan"]["eleme"], ta.ELEME)

    def test_eski_elemeyle_elenenler_bir_kez_yeniden_puanlanir(self):
        t = self._kur()
        t.toplu_baslat("Uçuş", self.ADIMLAR, hedef="yeni")
        t.bekle(60)
        l, p = t._liste(), t.v["plan"]
        once = l.say()
        self.assertGreater(once.get("teslim", 0), 0)
        eski = len(l._sec("durum='elle' OR (durum='elendi' AND json_extract(veri, '$.not')='Konu dışı')"))
        ek = [dict(tt._eser(90 + i, f"Kayip Eser {i}"), durum=d, puan=0, sorgu=s, **{"not": n}) for i, (d, s, n) in enumerate((
            ("elendi", "x", "Konu dışı"), ("elendi", "x", "Aynı dosya kitaplıkta var"), ("elle", "x", "HTTP 403"),
            ("aday", f"{p['id']} 1 False", ""), ("aday", "yaw damper", ""), ("kontrol", "x", "Başlık doğrulanamadı")))]
        l.sonuc_yaz("Ek", "ek", "1", ek)
        l.guncelle([{**x, "durum": e["durum"], "not": e["not"], "sorgu": e["sorgu"]} for e in ek for x in l._sec("id=?", (e["id"],))])
        for ad, n in (("PubMed", 0), ("HAL", 0), ("OSF", 3)):
            l.sonuc_yaz(ad, "bir sorgu", "1", [tt._eser(200 + i, f"{ad} {i}") for i in range(n)])
        self.assertEqual(l.yeniden_ele(["PubMed", "OSF"], p["id"]), eski + 3)
        self.assertEqual({x["eser"]: x["not"] for x in l._sec("durum='ham' AND ara LIKE 'kayip%'")},
                         {"Kayip Eser 0": "", "Kayip Eser 2": "", "Kayip Eser 3": ""})
        self.assertEqual(l.say()["teslim"], once["teslim"])
        self.assertEqual([len(l.sorulan(x)) for x in ("PubMed", "HAL", "OSF")], [0, 1, 1])
        with mock.patch.object(t, "_olay") as olay:
            t._eleme_yenile(p, l)                                               # sürümü yazılmış plan bir daha elenmez
            self.assertFalse(olay.called)
            p.pop("eleme")
            p["adimlar"][0].update(durum="bitti", tarandi=True)
            t._eleme_yenile(p, l)
        self.assertEqual((p["eleme"], p["adimlar"][0]["durum"], p["adimlar"][0]["tarandi"]), (ta.ELEME, "bekliyor", False))

    def test_ilgisiz_tam_metin_sonucu_listeye_girmez(self):
        e = tt._eser(1, "Cooking for Winter")
        self.assertFalse(ta._deginiyor(e, "PonderNet halting"))
        self.assertTrue(ta._deginiyor({**e, "ozet": "We study halting"}, "PonderNet halting"))
        k = {**e, "site": "Wikisource", "ozet": "an adaptive division of time"}
        self.assertFalse(ta._deginiyor(k, "adaptive computation time"))
        self.assertTrue(ta._deginiyor({**k, "site": "HAL"}, "adaptive computation time"))
        self.assertFalse(ta._deginiyor({**k, "site": "HAL", "ozet": "sometimes"}, "computation time"))
        self.assertTrue(ta._deginiyor({**e, "site": "HuggingFace"}, "PonderNet"))

    def test_adim_hatasi_kuyrugu_durdurmaz_yeniden_denenir(self):
        bozuk = [True]

        def llm(m):
            if "ADIM: Birinci" in m and bozuk[0]:
                return None
            return _llm(m)
        t = self._kur(llm)
        t.toplu_baslat("K", self.ADIMLAR, hedef="yeni")
        t.bekle(30)
        self.assertEqual(self._durumlar(t), ["hata", "bitti"])
        self.assertIn("anahtar kelime", t.durum()["plan"]["adimlar"][0]["not"])
        bozuk[0] = False
        t.toplu_devam()
        t.bekle(30)
        self.assertEqual(self._durumlar(t), ["bitti", "bitti"])

    def test_kapanma_sorulmus_sorguyu_yinelemez(self):
        dolu, birak = threading.Event(), threading.Event()

        def ara(s, g):
            if len(self.sorulan) == 2:
                dolu.set()
                birak.wait(10)
                raise OSError()
            self.sorulan.append(s)
            return iter([dict(e) for e in self.eserler])
        t = self._kur(ara=ara)
        t.toplu_baslat("K", self.ADIMLAR, hedef="yeni")
        self.assertTrue(dolu.wait(20))
        t.durdur()
        birak.set()
        t.bekle(20)
        ilk = list(self.sorulan)
        u = self._kur()                      # panel yeniden açıldı
        self.assertEqual((u.durum()["plan"]["durum"], self._durumlar(u)), ("durdu", ["bekliyor", "bekliyor"]))
        self.assertGreater(sum(u.durum()["plan"]["sayilar"].values()), 0)          # bulunanlar kaybolmadı
        u.toplu_devam()
        u.bekle(30)
        self.assertEqual(self._durumlar(u), ["bitti", "bitti"])
        self.assertFalse(set(ilk) & set(self.sorulan))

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
        t.durdur()
        birak.set()
        t.bekle(20)
        self.assertEqual(t.durum()["plan"]["durum"], "durdu")
        with self.assertRaisesRegex(tp.ToplamaHatasi, "zaten kuyrukta"):       # çift tıklama ikinci kuyruk açmaz
            t.toplu_baslat("K", self.ADIMLAR, hedef="yeni")
        self.assertTrue(t.toplu_baslat("Sonraki", self.ADIMLAR)["sirada"])     # duran kuyruğun üzerine yazılmaz
        t.toplu_cikar("2")
        t.toplu_devam()
        t.bekle(30)
        d = t.durum()
        self.assertEqual((self._durumlar(t), d["plan"]["durum"]), (["bitti"], "bitti"))
        self.assertEqual([s["konu"] for s in d["sira"]], ["Tekil", "Sonraki"])
        t.kapat()
        t.bekle(20)
        self.assertEqual((t.durum()["aktif"]["konu"], t.durum()["plan"]), ("Tekil", None))
        t.kapat()
        t.bekle(30)
        self.assertEqual(t.durum()["plan"]["baslik"], "Sonraki")

    def test_kesintiden_sonra_kendiliginden_surer_kullanici_durdurduysa_surmez(self):
        t = self._kur()
        with mock.patch.object(ta, "YENIDEN_SN", 0.2), \
                mock.patch.object(ta.shutil, "disk_usage", side_effect=[mock.Mock(free=1e9)] + [mock.Mock(free=9e11)] * 500):
            t.toplu_baslat("K", self.ADIMLAR, hedef="yeni")          # disk dolu: durur, sonra kendisi yeniden dener
            for _ in range(200):
                if t.durum()["plan"]["durum"] == "bitti":
                    break
                threading.Event().wait(0.1)
        t.bekle(10)
        self.assertEqual(self._durumlar(t), ["bitti", "bitti"])
        # panel iş sürerken kapandı → açılınca sürer; kullanıcı durdurduysa sürmez
        d = json.loads(t.yol.read_text(encoding="utf-8"))
        d["plan"].update(durum="suruyor", eksik=0)
        d["plan"]["adimlar"][1].update(durum="suruyor", tarandi=False)
        t.yol.write_text(json.dumps(d), encoding="utf-8")
        u = self._kur()
        self.assertEqual((u.durum()["plan"]["durum"], u.durum()["plan"]["otomatik"]), ("durdu", True))
        self.assertTrue(u.kendisi_devam())
        u.bekle(30)
        self.assertEqual(u.durum()["plan"]["durum"], "bitti")
        self.assertFalse(u.kendisi_devam())
        u.v["plan"].update(durum="durdu", otomatik=True)
        u.durdur()
        self.assertFalse(u.kendisi_devam())

    def test_disk_azsa_baslamadan_durur(self):
        t = self._kur()
        with mock.patch.object(ta.shutil, "disk_usage", return_value=mock.Mock(free=1e9)):
            t.toplu_baslat("K", self.ADIMLAR)
            t.bekle(20)
        self.assertEqual(t.durum()["plan"]["durum"], "durdu")
        self.assertIn("GB kaldı", t.durum()["gunluk"][0]["metin"])

    def test_gecersiz_istek(self):
        t = self._kur()
        for ek in ([], None, [{"baslik": ""}], [{"baslik": f"x{i}"} for i in range(ad.EN_COK_ADIM + 1)]):
            with self.assertRaises(tp.ToplamaHatasi):
                t.toplu_baslat("K", ek)
        with self.assertRaises(tp.ToplamaHatasi):
            t.toplu_baslat("K", self.ADIMLAR, hedef="../x")


class HttpTestleri(tt.HttpTestleri):
    test_komutlar = test_hedefsiz_istek_yeni_korpus_ister = test_korpus_secimi = test_yabanci_site_reddedilir = None

    def setUp(self):
        super().setUp()
        y = mock.patch.object(ta, "EN_AZ_ARA", 0.0)      # her arama 1 sn beklemesin: yük altında süre aşılıyordu
        y.start()
        self.addCleanup(y.stop)

    def test_adimla_ve_baslat(self):
        self.srv.toplama = self._top(_llm)
        kod, y = self._post("/api/adimla", {"metin": "1. LQR kontrol\n2. MPC"})
        self.assertEqual((kod, [a["terimler"] for a in y["plan"]["adimlar"]]), (200, [["LQR"], ["MPC"]]))
        self.assertEqual(self._post("/api/adimla", {"metin": 3})[0], 409)
        self.assertEqual(self._post("/api/adimla", {"metin": "x" * (ad.EN_COK_METIN + 1)})[0], 409)
        kod, y = self._post("/api/toplama", {"islem": "toplu_baslat", "baslik": "T", "adimlar": y["plan"]["adimlar"]})
        self.assertEqual((kod, y["toplama"]["plan"]["hedef"], len(y["toplama"]["plan"]["adimlar"])), (200, "yeni", 2))
        self.srv.toplama.bekle(30)
        self.assertEqual(self._post("/api/toplama", {"islem": "toplu_devam"})[0], 409)

    def _get(self, yol, anahtar=True):
        r = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}{yol}",
                                   headers={"X-Kovan-Anahtar": self.srv.anahtar} if anahtar else {})
        try:
            with urllib.request.urlopen(r, timeout=20) as c:
                return c.status, c.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_liste_uclari(self):
        t = self.srv.toplama = self._top(_llm)
        self.assertEqual(self._get("/api/toplama/eserler")[0], 404)
        t.toplu_baslat("T", [{"baslik": "L", "metin": "Grup: yaw damper, dutch roll"}], hedef="yeni")
        t.bekle(30)
        kod, g = self._get("/api/toplama/eserler?ara=yaw&sayfa=1")
        self.assertEqual((kod, json.loads(g)["toplam"] > 0), (200, True))
        for ek in ("?sayfa=-3", "?sayfa=x&terim=1;drop", "?durum=yok"):
            self.assertEqual(self._get("/api/toplama/eserler" + ek)[0], 200)
        self.assertEqual(json.loads(self._get("/api/toplama/terimler?ara=dutch")[1])["kayitlar"][0]["terim"], "dutch roll")
        self.assertTrue(self._get("/api/toplama/liste.csv")[1].startswith("\ufeffAdım".encode("utf-8")))


if __name__ == "__main__":
    unittest.main()

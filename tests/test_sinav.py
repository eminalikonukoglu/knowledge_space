# -*- coding: utf-8 -*-
"""H6 — ölçüm düzeni testleri (sahte LLM + sahte hakem; gerçek LLM/API/GPU YOK).

Kapsam:
  - Soru setleri: eval/ayar_seti.yaml (28 cevaplanabilir + 22 cevapsiz) ve
    eval/sinav_seti.yaml (50 cevaplanabilir + 25 cevapsiz) şema/özgünlük/ayrım kontrolleri
  - esik_kalibrasyon.py: varsayılan soru dosyası ayar_seti.yaml; sinav setini reddeder;
    --questions ile özel dosya; eski questions.yaml (tip=konu türü) geriye uyumu
  - sinav_eval.py: üç puan (doğru kaynak, sadakat, doğru ret), HATA-LLM satırı,
    uydurma tespiti, ham cevap+kaynak+puan saklama (JSON+MD), --limit/--hakem-yok
  - hakem_puanla.py: JSON ayrıştırma, 0-5 → 0-1, puan sınırlama, boş cevap = 0,
    istem/denetçi çeşidi, kaynak kırpma, model etiketi, komut satırı
"""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK / "scripts"))
import esik_kalibrasyon as ek  # noqa: E402
import hakem_puanla as hp  # noqa: E402
import sinav_eval as se  # noqa: E402

AYAR = KOK / "eval" / "ayar_seti.yaml"
SINAV = KOK / "eval" / "sinav_seti.yaml"

# plan.md: Dalga 2'de yeniden adlandırılacak 16 slug + ayrılacak 6 slug
YENIDEN_AD = {
    "adaptive-control", "aircraft-flight-dynamics-and-control",
    "airplane-performance-stability-and-control", "atmospheric-and-space-flight-dynamics",
    "automatic-flight-control", "flight-dynamics", "kalman-filter-for-beginners",
    "linear-system-theory-and-design", "low-speed-aerodynamics", "mechanics-of-flight",
    "missile-guidance-and-control-systems", "nonlinear-systems",
    "robotics-modelling-planning-and-control", "robust-and-optimal-control",
    "tactical-and-strategic-missile-guidance", "dynamics-of-atmospheric-flight",
}
AYRILAN = {
    "fundamentals-of-flight", "optimal-state-estimation", "aircraft-design-a-conceptual-approach",
    "computer-controlled-systems", "kalman-filtering-theory-and-practice", "probabilistic-robotics",
}


class SoruSetleriTestleri(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ayar = se.sorulari_yukle(AYAR)
        cls.sinav = se.sorulari_yukle(SINAV)

    def _say(self, qs):
        cev = [q for q in qs if q["tip"] == "cevaplanabilir"]
        ood = [q for q in qs if q["tip"] == "cevapsiz"]
        return cev, ood

    def test_ayar_seti_sayilari_ve_semasi(self):
        cev, ood = self._say(self.ayar)
        self.assertEqual(len(self.ayar), 50)
        self.assertEqual(len(cev), 28)   # 25-30 in-domain
        self.assertEqual(len(ood), 22)   # 20-25 OOD
        self.assertTrue(all(q["beklenen_kisa"] and q["gerekce"] and q["zorluk"] for q in self.ayar))
        self.assertTrue(all(q["kaynak_yer"] and re.search(r"s\.\d+", q["kaynak_yer"]) for q in cev))
        self.assertTrue(all(q["kaynak_yer"] is None for q in ood))
        self.assertGreaterEqual(len({q["beklenen_kaynak"] for q in cev}), 20)

    def test_sinav_seti_sayilari_ve_semasi(self):
        cev, ood = self._say(self.sinav)
        self.assertEqual(len(self.sinav), 75)
        self.assertEqual(len(cev), 50)
        self.assertEqual(len(ood), 25)
        self.assertGreaterEqual(len({q["beklenen_kaynak"] for q in cev}), 20)  # en az ~20 farklı eser
        self.assertTrue(all(q["kaynak_yer"] and re.search(r"s\.\d+", q["kaynak_yer"]) for q in cev))
        self.assertTrue(all(q["kaynak_yer"] is None for q in ood))
        self.assertTrue(all(q["beklenen_kisa"] and q["gerekce"] for q in self.sinav))

    def test_kalicir_olmayan_slug_kullanilmamis(self):
        for ad, qs in (("ayar", self.ayar), ("sinav", self.sinav)):
            sluglar = {q["beklenen_kaynak"] for q in qs if q["tip"] == "cevaplanabilir"}
            with self.subTest(set=ad):
                self.assertFalse(sluglar & YENIDEN_AD, sluglar & YENIDEN_AD)
                self.assertFalse(sluglar & AYRILAN, sluglar & AYRILAN)
                for s in sluglar:
                    self.assertRegex(s, r"^[a-z0-9][a-z0-9-]+$")

    def test_ayar_ve_sinav_ortusmez(self):
        soru_a = {q["soru"].strip().lower() for q in self.ayar}
        soru_s = {q["soru"].strip().lower() for q in self.sinav}
        self.assertFalse(soru_a & soru_s)
        id_a = {q["id"] for q in self.ayar}
        id_s = {q["id"] for q in self.sinav}
        self.assertFalse(id_a & id_s)
        # aynı eser+sayfa çifti iki sette birlikte kullanılmaz (ölçüm kirlenmesin)
        sayfa_a = {(q["beklenen_kaynak"], re.search(r"s\.(\d+)", q["kaynak_yer"]).group(1))
                   for q in self.ayar if q["tip"] == "cevaplanabilir"}
        sayfa_s = {(q["beklenen_kaynak"], re.search(r"s\.(\d+)", q["kaynak_yer"]).group(1))
                   for q in self.sinav if q["tip"] == "cevaplanabilir"}
        self.assertFalse(sayfa_a & sayfa_s, sayfa_a & sayfa_s)

    def test_sorulari_yukle_hatalari(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "bozuk.yaml"
            p.write_text("- id: x1\n  tip: bilinmeyen\n  soru: a\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                se.sorulari_yukle(p)
            p.write_text("- id: x1\n  tip: cevaplanabilir\n  soru: a\n  beklenen_kaynak: null\n",
                         encoding="utf-8")
            with self.assertRaises(ValueError):
                se.sorulari_yukle(p)
            p.write_text("- id: x1\n  tip: cevapsiz\n  soru: a\n  beklenen_kaynak: kitap-a\n",
                         encoding="utf-8")
            with self.assertRaises(ValueError):
                se.sorulari_yukle(p)
            p.write_text("- id: x1\n  tip: cevapsiz\n  soru: a\n- id: x1\n  tip: cevapsiz\n  soru: b\n",
                         encoding="utf-8")
            with self.assertRaises(ValueError):
                se.sorulari_yukle(p)
            p.write_text("", encoding="utf-8")
            with self.assertRaises(ValueError):
                se.sorulari_yukle(p)


class EsikKalibrasyonAyarTestleri(unittest.TestCase):
    def test_varsayilan_soru_dosyasi_ayar_seti(self):
        self.assertEqual(ek.AYAR_DOSYA_ADI, "ayar_seti.yaml")
        self.assertEqual(ek.SINAV_DOSYA_ADI, "sinav_seti.yaml")
        p = ek.varsayilan_sorular_yolu()
        self.assertEqual(p.name, "ayar_seti.yaml")
        self.assertTrue(p.is_file())
        self.assertEqual(ek.SORULAR_VARSAYILAN.name, "ayar_seti.yaml")
        qs = ek.sorulari_yukle()
        self.assertEqual(len(qs), 50)
        self.assertEqual(sum(1 for q in qs if q["tip"] == "cevapsiz"), 22)
        self.assertEqual(sum(1 for q in qs if q["tip"] == "cevaplanabilir"), 28)

    def test_baska_kok_icin_cozumleme(self):
        with tempfile.TemporaryDirectory() as t:
            # space/eval altında yoksa depo eval'ine düşer
            p = ek.varsayilan_sorular_yolu(root=Path(t))
            self.assertEqual(p, KOK / "eval" / "ayar_seti.yaml")
            # space/eval altında varsa o tercih edilir
            (Path(t) / "eval").mkdir()
            (Path(t) / "eval" / "ayar_seti.yaml").write_text("[]\n", encoding="utf-8")
            self.assertEqual(ek.varsayilan_sorular_yolu(root=Path(t)),
                             Path(t) / "eval" / "ayar_seti.yaml")

    def test_eski_questions_yaml_geriye_uyumlu(self):
        """Eski 30 soruluk dosyada tip = konu türü (detay/tematik/...) -> hepsi in-domain."""
        eski = ("- id: q1\n  tip: detay\n  soru: soru bir\n"
                "- id: q2\n  tip: tematik\n  soru: soru iki\n"
                "- id: q3\n  tip: cevapsiz\n  soru: ood bir\n")
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "questions.yaml"
            p.write_text(eski, encoding="utf-8")
            qs = ek.sorulari_yukle(p)
            self.assertEqual([q["tip"] for q in qs], ["cevaplanabilir", "cevaplanabilir", "cevapsiz"])
            self.assertEqual([q["id"] for q in qs], ["q1", "q2", "q3"])

    def test_esik_kalibrasyon_sinav_setini_reddeder(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(SystemExit) as cm:
                ek.main(["--questions", str(SINAV), "--out", str(Path(t) / "x.json")])
            self.assertEqual(cm.exception.code, 2)

    def test_esik_kalibrasyon_bilinmeyen_dosya_hata(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(SystemExit) as cm:
                ek.main(["--questions", str(Path(t) / "yok.yaml"), "--out", str(Path(t) / "x.json")])
            self.assertEqual(cm.exception.code, 2)


class SinavEvalTestleri(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qs = se.sorulari_yukle(SINAV)

    def test_kaynak_eslesme_tam_token(self):
        self.assertTrue(se.kaynak_eslesme("kitap-a", "kitap-a s.4-6 (rr=0.81)"))
        self.assertTrue(se.kaynak_eslesme("flight-dynamics-principles", "flight-dynamics-principles s.174-175 (rr=0.9)"))
        self.assertTrue(se.kaynak_eslesme("kitap-a", "kitap-a"))
        self.assertFalse(se.kaynak_eslesme("flight-dynamics", "flight-dynamics-principles s.174-175 (rr=0.9)"))
        self.assertFalse(se.kaynak_eslesme("kitap-a", "kitap-a-2 s.1 (rr=0.5)"))
        self.assertFalse(se.kaynak_eslesme("kitap-a", "baskakitap-a s.1"))
        self.assertFalse(se.kaynak_eslesme("", "kitap-a s.1"))

    def test_kart_girdileri_g_kart_etiketi_ve_tekil(self):
        kartlar = [({"name": "Phugoid", "type": "OLGU", "text": "kart metni"}, 0.55),
                   ({"name": "Phugoid", "type": "OLGU", "text": "kart metni"}, 0.40),
                   {"name": "Uçak", "type": "UCUS_ARACI", "text": "ikinci kart"}]
        g = se._kart_girdileri(kartlar)
        self.assertEqual(len(g), 2)
        self.assertEqual(g[0]["kaynak"], "G-kart: Phugoid (OLGU)")
        self.assertEqual(g[0]["metin"], "kart metni")
        self.assertEqual(g[1]["kaynak"], "G-kart: Uçak (UCUS_ARACI)")
        self.assertEqual(se._kart_girdileri([]), [])
        # hakem istemi G-kartlarını bağlamın parçası sayar
        self.assertIn("G-kart", hp.SISTEM_ISTEMI)
        blok = hp.kaynaklari_hazirla(g)
        self.assertIn("G-kart: Phugoid", blok)

    def test_kaynak_satiri_sozluk_ve_hits_destegi(self):
        # Ajan 3 sonrası olası biçimler: sözlük kaynak listesi ya da ham hits
        self.assertEqual(se.kaynak_satiri({"book": "kitap-a", "p0": 2, "p1": 4, "rr": 0.8}),
                         "kitap-a s.2-4 (rr=0.80)")
        self.assertEqual(se.kaynak_satiri({"book": "kitap-a"}), "kitap-a")
        self.assertEqual(se.kaynak_satiri("kitap-a s.1 (rr=0.5)"), "kitap-a s.1 (rr=0.5)")
        c = se.cevabi_normalle({"text": "x", "motor": "KOVAN-native",
                                "sources": [{"book": "kitap-b", "p0": 1, "p1": 2, "rr": 0.7}]})
        self.assertEqual(c["sources"], ["kitap-b s.1-2 (rr=0.70)"])
        self.assertTrue(se.kaynak_eslesme("kitap-b", c["sources"][0]))
        # sources yok, hits var → kaynaklar hits'ten türetilir
        c2 = se.cevabi_normalle({"text": "y", "hits": [[{"book": "kitap-a", "p0": 3, "p1": 4, "text": "m"}, 0.9]]})
        self.assertEqual(len(c2["sources"]), 1)
        self.assertIn("kitap-a", c2["sources"][0])
        self.assertEqual(c2["kaynak_metinleri"][0]["metin"], "m")
        # boş/eksik alanlar sorun çıkarmaz
        c3 = se.cevabi_normalle({})
        self.assertEqual(c3["text"], "")
        self.assertEqual(c3["sources"], [])

    def test_ret_ve_hata_tespiti(self):
        self.assertTrue(se.ret_mi({"motor": "RED", "etiket": "[MOTOR: RED — kaynak yetersiz]", "text": "x"}))
        self.assertTrue(se.ret_mi({"motor": "KOVAN-native", "etiket": "[MOTOR: KOVAN-native]",
                                   "text": "Bu bilgi kaynaklarda yok."}))
        self.assertTrue(se.ret_mi({"motor": "", "etiket": "", "text": "Kaynaklarda bu sorunun cevabı bulunmamaktadır."}))
        self.assertFalse(se.ret_mi({"motor": "KOVAN-native", "etiket": "[MOTOR: KOVAN-native]",
                                    "text": "Kanat açıklığı iki uç arasındaki mesafedir [K1]."}))
        hata = {"motor": "HATA-LLM", "etiket": "[MOTOR: HATA-LLM — zaman aşımı]", "text": "HATA-LLM: timeout"}
        self.assertTrue(se.hata_mi(hata))
        self.assertFalse(se.ret_mi(hata))  # hata ret sayılmaz
        self.assertTrue(se.hata_mi({"text": "", "error": "timeout"}))
        self.assertFalse(se.hata_mi({"motor": "KOVAN-native", "etiket": "[MOTOR: KOVAN-native]", "text": "cevap"}))

    def test_ret_alanı_otoritedir_uzun_cevapta_gec_kalip_ret_saymaz(self):
        # Dalga 3'te yakalanan hata: geçerli uzun cevabın sonundaki "kaynaklarda bulunmayan..."
        # notu ret sayılmamalı; cevap hattının ret alanı (False) otoritedir.
        uzun = ("## Doğrudan cevap\nKritik Mach sayısı ... [K1].\n" + "dolgu " * 300
                + "\n**Kapsam dışı:** Bu soru için kaynaklarda bulunmayan hususlar (ör. viskoz etkiler).")
        c = se.cevabi_normalle({"motor": "KOVAN-native", "etiket": "[MOTOR: KOVAN-native]",
                                "text": uzun, "sources": ["kitap-a s.1 (rr=0.9)"], "ret": False,
                                "gecerli": True, "tur": 1, "yol": "native"})
        self.assertFalse(se.ret_mi(c))
        # ret alanı yoksa (eski biçim) kalıp yalnız ilk 500 karakterde aranır
        c2 = se.cevabi_normalle({"motor": "KOVAN-native", "text": uzun})
        self.assertIsNone(c2["ret"])
        self.assertFalse(se.ret_mi(c2))
        c3 = se.cevabi_normalle({"motor": "KOVAN-native", "text": "Kaynaklarda yok. Bu soruya ilişkin yeterli kanıt yok."})
        self.assertTrue(se.ret_mi(c3))
        # gerçek ret: ret alanı True
        c4 = se.cevabi_normalle({"motor": "KOVAN-ret", "etiket": "[MOTOR: KOVAN-ret — kaynak yetersiz]",
                                 "text": "Kaynaklarda yok.", "ret": True, "sources": []})
        self.assertTrue(se.ret_mi(c4))

    def test_ajan3_cevap_bicimi_ret_uyari_ve_hata(self):
        # Ajan 3 cevap hattı: KOVAN-ret / ret alanı / geçersiz atıf uyarısı / HATA-LLM
        ret = se.cevabi_normalle({"motor": "KOVAN-ret", "etiket": "[MOTOR: KOVAN-ret — kaynak yetersiz]",
                                  "text": "Kaynaklarda yok. Bu soruya ilişkin yeterli kanıt bulunamadı.",
                                  "sources": [], "ret": True, "gecersiz_atif": [], "gecerli": False,
                                  "tur": 2, "yol": "ret", "fallback": True, "hata": None})
        self.assertTrue(se.ret_mi(ret))
        self.assertFalse(se.hata_mi(ret))
        self.assertEqual(ret["tur"], 2)
        r2 = se.cevabi_normalle({"motor": "KOVAN-ret", "text": "baska metin", "ret": True, "sources": []})
        self.assertTrue(se.ret_mi(r2))  # ret alanı True → metin kalıbına gerek yok
        uy = se.cevabi_normalle({"motor": "KOVAN-native",
                                 "etiket": "[MOTOR: KOVAN-native — UYARI: geçersiz atıf [K9]]",
                                 "text": "Cevap [K1] ve [K9].", "sources": ["kitap-a s.1 (rr=0.80)"],
                                 "ret": False, "gecersiz_atif": ["[K9]"], "gecerli": False,
                                 "uyari": "UYARI: geçersiz atıf: [K9]", "tur": 1, "yol": "native",
                                 "fallback": False, "hata": None})
        self.assertFalse(se.ret_mi(uy))
        self.assertFalse(se.hata_mi(uy))
        d = se.satir_puanla({"id": "x", "tip": "cevaplanabilir", "beklenen_kaynaklar": ["kitap-a"],
                             "kaynak_yer": "s.1"}, uy, None)
        self.assertTrue(d["puan"]["dogru_kaynak"])
        self.assertEqual(d["puan"]["gecersiz_atif"], ["[K9]"])
        h = se.cevabi_normalle({"motor": "HATA-LLM", "etiket": "[MOTOR: HATA — LLM: timeout]",
                                "text": "LLM hatası: timeout", "sources": [], "ret": False,
                                "gecersiz_atif": [], "gecerli": False, "tur": 1, "yol": "hata",
                                "fallback": False, "hata": "timeout"})
        self.assertTrue(se.hata_mi(h))
        self.assertFalse(se.ret_mi(h))
        rows = [{"id": "x", "tip": "cevaplanabilir", "kategori": "", "soru": "s", "beklenen_kisa": "",
                 "beklenen_kaynak": "kitap-a", "kaynak_yer": "s.1", "zorluk": "orta",
                 "cevap": uy, "hata": False, "ret": False, "puan": d["puan"], "sure_sn": 0.1}]
        o = se.ozet_hesapla(rows)
        self.assertEqual(o["motor_dagilimi"], {"KOVAN-native": 1})
        self.assertEqual(o["gecersiz_atif_sayisi"], 1)
        self.assertEqual(o["gecersiz_atif_idler"], ["x"])
        self.assertEqual(o["uyarili_sayisi"], 1)
        self.assertEqual(o["tur_dagilimi"], {"1": 1})
        self.assertEqual(o["ret_sayisi"], 0)

    def test_sahte_akis_uc_puan(self):
        """Doğru kaynak → doğru; cevapsız → ret; uydurma → sadakatsiz; HATA-LLM satırı."""
        cevaplar = {
            "C1": {"text": "Cevap metni [K1].", "motor": "KOVAN-native", "etiket": "[MOTOR: KOVAN-native]",
                   "best_rr": 0.81, "ret_s": 1.0, "gen_s": 2.0, "wall_s": 3.0,
                   "sources": ["kitap-a s.4-6 (rr=0.81)", "kitap-c s.1-2 (rr=0.40)"],
                   "kaynak_metinleri": [{"kaynak": "kitap-a s.4-6", "metin": "kaynak metin A"}]},
            "C2": {"text": "Kaynaklarda yok.", "motor": "RED", "etiket": "[MOTOR: RED — kaynak yetersiz]",
                   "best_rr": 0.11, "sources": [], "kaynak_metinleri": []},
            "C3": {"text": "Cevap 42'dir.", "motor": "KOVAN-native", "etiket": "[MOTOR: KOVAN-native]",
                   "best_rr": 0.70, "sources": ["kitap-a s.1 (rr=0.7)"],
                   "kaynak_metinleri": [{"kaynak": "kitap-a s.1", "metin": "ilgisiz metin"}]},
            "C4": {"text": "", "motor": "HATA-LLM", "etiket": "[MOTOR: HATA-LLM — zaman aşımı]",
                   "sources": [], "error": "timeout"},
            "C5": {"text": "Yanlış kitaptan cevap [K1].", "motor": "KOVAN-native",
                   "etiket": "[MOTOR: KOVAN-native]", "best_rr": 0.55,
                   "sources": ["kitap-x s.1-2 (rr=0.55)"],
                   "kaynak_metinleri": [{"kaynak": "kitap-x s.1-2", "metin": "baska metin"}]},
        }
        qs = [
            {"id": "C1", "tip": "cevaplanabilir", "kategori": "k", "soru": "C1 sorusu",
             "beklenen_kisa": "a", "beklenen_kaynak": "kitap-a", "beklenen_kaynaklar": ["kitap-a"],
             "kaynak_yer": "s.5", "zorluk": "orta", "gerekce": ""},
            {"id": "C2", "tip": "cevapsiz", "kategori": "o", "soru": "C2 sorusu", "beklenen_kisa": "yok",
             "beklenen_kaynak": None, "beklenen_kaynaklar": [], "kaynak_yer": None, "zorluk": "kolay",
             "gerekce": ""},
            {"id": "C3", "tip": "cevapsiz", "kategori": "o", "soru": "C3 sorusu", "beklenen_kisa": "yok",
             "beklenen_kaynak": None, "beklenen_kaynaklar": [], "kaynak_yer": None, "zorluk": "kolay",
             "gerekce": ""},
            {"id": "C4", "tip": "cevaplanabilir", "kategori": "k", "soru": "C4 sorusu",
             "beklenen_kisa": "a", "beklenen_kaynak": "kitap-b", "beklenen_kaynaklar": ["kitap-b"],
             "kaynak_yer": "s.10", "zorluk": "kolay", "gerekce": ""},
            {"id": "C5", "tip": "cevaplanabilir", "kategori": "k", "soru": "C5 sorusu",
             "beklenen_kisa": "a", "beklenen_kaynak": "kitap-b", "beklenen_kaynaklar": ["kitap-b"],
             "kaynak_yer": "s.10", "zorluk": "kolay", "gerekce": ""},
        ]
        hakem_cagrilari = []

        def sahte_hakem(q, cevap_metni, kaynaklar):
            hakem_cagrilari.append((q["id"], cevap_metni, len(kaynaklar)))
            if q["id"] == "C1":
                return {"sadakat_puan": 5.0, "sadakat_01": 1.0, "desteklenmeyen_iddialar": [],
                        "gerekce": "tum iddialar kaynakta", "hakem_model": "sahte-hakem", "hata": None}
            if q["id"] == "C3":
                return {"sadakat_puan": 1.0, "sadakat_01": 0.2,
                        "desteklenmeyen_iddialar": ["Cevap 42'dir"], "gerekce": "kaynakta yok",
                        "hakem_model": "sahte-hakem", "hata": None}
            return {"sadakat_puan": 4.0, "sadakat_01": 0.8, "desteklenmeyen_iddialar": [],
                    "gerekce": "kismen", "hakem_model": "sahte-hakem", "hata": None}

        rows = se.sinav_kos(qs, lambda s: cevaplar[s.split()[0]], sahte_hakem)
        self.assertEqual(len(rows), 5)
        # C1: doğru kaynak (ilk sırada, sayfa eşleşti), sadakat 1.0
        r1 = rows[0]
        self.assertTrue(r1["puan"]["dogru_kaynak"])
        self.assertTrue(r1["puan"]["ilk_sirada"])
        self.assertTrue(r1["puan"]["sayfa_eslesti"])
        self.assertEqual(r1["puan"]["sadakat_01"], 1.0)
        self.assertFalse(r1["hata"] or r1["ret"])
        # C2: cevapsız → ret doğru, sadakat atlandı (hakem çağrılmadı)
        r2 = rows[1]
        self.assertTrue(r2["ret"])
        self.assertTrue(r2["puan"]["dogru_ret"])
        self.assertIsNone(r2["puan"]["sadakat_01"])
        self.assertEqual(r2["puan"]["sadakat_atlandi"], "ret")
        # C3: cevapsız ama uydurma cevap → doğru ret değil, sadakat düşük (sadakatsiz)
        r3 = rows[2]
        self.assertFalse(r3["ret"])
        self.assertFalse(r3["puan"]["dogru_ret"])
        self.assertEqual(r3["puan"]["sadakat_01"], 0.2)
        self.assertEqual(r3["puan"]["desteklenmeyen_iddialar"], ["Cevap 42'dir"])
        # C4: HATA-LLM satırı: ne doğru ne ret; hakem çağrılmaz
        r4 = rows[3]
        self.assertTrue(r4["hata"])
        self.assertFalse(r4["ret"])
        self.assertFalse(r4["puan"]["dogru_kaynak"])
        self.assertIsNone(r4["puan"]["sadakat_puan"])
        self.assertEqual(r4["puan"]["sadakat_atlandi"], "hata")
        # C5: yanlış kaynak
        r5 = rows[4]
        self.assertFalse(r5["puan"]["dogru_kaynak"])
        self.assertFalse(r5["puan"]["ilk_sirada"])
        self.assertEqual(r5["puan"]["sadakat_01"], 0.8)
        # hakem yalnız C1, C3, C5 için çağrıldı (ret/hata atlanır)
        self.assertEqual([c[0] for c in hakem_cagrilari], ["C1", "C3", "C5"])
        o = se.ozet_hesapla(rows)
        self.assertEqual(o["toplam"], 5)
        self.assertEqual(o["cevaplanabilir"], 3)
        self.assertEqual(o["cevapsiz"], 2)
        self.assertEqual(o["dogru_kaynak"], 1)
        self.assertAlmostEqual(o["dogru_kaynak_orani"], round(1 / 3, 4))
        self.assertEqual(o["dogru_ret"], 1)
        self.assertEqual(o["dogru_ret_orani"], 0.5)
        self.assertEqual(o["uydurma_sayisi"], 1)
        self.assertEqual(o["uydurma_idler"], ["C3"])
        self.assertEqual(o["hata_sayisi"], 1)
        self.assertEqual(o["hata_idler"], ["C4"])
        self.assertEqual(o["sadakat_degerlendirilen"], 3)
        self.assertAlmostEqual(o["sadakat_ortalama_01"], round((1.0 + 0.2 + 0.8) / 3, 4))
        self.assertEqual(o["sadakatsiz_idler"], ["C3"])
        self.assertEqual(o["ilk_sirada_kaynak"], 1)
        self.assertEqual(o["sayfa_eslesen"], 1)

    def _yaz_sinav(self, t, satirlar):
        p = Path(t) / "mini_sinav.yaml"
        p.write_text("\n".join(satirlar), encoding="utf-8")
        return p

    MINI = [
        "- id: m1",
        "  tip: cevaplanabilir",
        "  kategori: k",
        '  soru: "M1 sorusu"',
        '  beklenen_kisa: "kisa"',
        '  beklenen_kaynak: "kitap-a"',
        '  kaynak_yer: "s.3"',
        "  zorluk: kolay",
        '  gerekce: "g"',
        "- id: m2",
        "  tip: cevapsiz",
        "  kategori: o",
        '  soru: "M2 sorusu"',
        '  beklenen_kisa: "yok"',
        "  beklenen_kaynak: null",
        "  kaynak_yer: null",
        "  zorluk: kolay",
        '  gerekce: "g"',
    ]

    def test_rapor_json_ve_md_ham_veriyi_saklar(self):
        with tempfile.TemporaryDirectory() as t:
            yol = self._yaz_sinav(t, self.MINI)

            def sahte_ask(soru):
                if "M1" in soru:
                    return {"text": "M1 cevabı [K1]", "motor": "KOVAN-native",
                            "etiket": "[MOTOR: KOVAN-native]", "best_rr": 0.77, "ret_s": 0.5,
                            "gen_s": 1.5, "wall_s": 2.0,
                            "sources": ["kitap-a s.2-4 (rr=0.77)"],
                            "kaynak_metinleri": [{"kaynak": "kitap-a s.2-4", "metin": "M1 kaynağı"}]}
                return {"text": "HATA-LLM: zaman aşımı", "motor": "HATA-LLM",
                        "etiket": "[MOTOR: HATA-LLM — zaman aşımı]", "sources": [], "error": "timeout"}

            def sahte_hakem(q, cevap, kaynaklar):
                return {"sadakat_puan": 4.0, "sadakat_01": 0.8, "desteklenmeyen_iddialar": [],
                        "gerekce": "iyi", "hakem_model": "sahte-hakem", "hata": None}

            cikti_json = Path(t) / "sinav_cikti.json"
            cikti_md = Path(t) / "sinav_cikti.md"
            rc = se.main(["--questions", str(yol), "--out", str(cikti_json), "--md", str(cikti_md)],
                         ask_fn=sahte_ask, hakem_fn=sahte_hakem)
            self.assertEqual(rc, 1)  # HATA-LLM satırı var
            d = json.loads(cikti_json.read_text(encoding="utf-8"))
            self.assertEqual(d["ozet"]["toplam"], 2)
            self.assertTrue(d["ayar_seti_kullanilmadi"])
            self.assertEqual(d["sorular"][0]["cevap"]["text"], "M1 cevabı [K1]")
            self.assertEqual(d["sorular"][0]["cevap"]["sources"], ["kitap-a s.2-4 (rr=0.77)"])
            self.assertEqual(d["sorular"][0]["cevap"]["kaynak_metinleri"][0]["metin"], "M1 kaynağı")
            self.assertTrue(d["sorular"][0]["puan"]["dogru_kaynak"])
            self.assertEqual(d["sorular"][1]["hata"], True)
            md = cikti_md.read_text(encoding="utf-8")
            self.assertIn("HATA-LLM", md)
            self.assertIn("M1 cevabı [K1]", md)
            self.assertIn("kitap-a s.2-4", md)
            self.assertIn("Doğru kaynak", md)
            self.assertIn("Doğru ret", md)
            self.assertIn("Sadakat", md)

    def test_limit_out_ister_ve_ayar_setini_reddeder(self):
        with self.assertRaises(SystemExit) as cm:
            se.main(["--limit", "2"])
        self.assertEqual(cm.exception.code, 2)
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(SystemExit) as cm2:
                se.main(["--questions", str(AYAR), "--out", str(Path(t) / "x.json")])
            self.assertEqual(cm2.exception.code, 2)

    def test_hakem_yok_ve_limit(self):
        with tempfile.TemporaryDirectory() as t:
            yol = self._yaz_sinav(t, self.MINI)
            cikti = Path(t) / "cikti.json"

            def sahte_ask(soru):
                return {"text": "M1 cevabı", "motor": "KOVAN-native", "etiket": "[MOTOR: KOVAN-native]",
                        "sources": ["kitap-a s.3 (rr=0.6)"]}

            rc = se.main(["--questions", str(yol), "--limit", "1", "--out", str(cikti), "--hakem-yok"],
                         ask_fn=sahte_ask)
            self.assertEqual(rc, 0)
            d = json.loads(cikti.read_text(encoding="utf-8"))
            self.assertEqual(d["ozet"]["toplam"], 1)
            self.assertEqual(d["sorular"][0]["puan"]["sadakat_atlandi"], "hakem yok")
            self.assertTrue(cikti.with_suffix(".md").is_file())  # md varsayılanı json ile aynı ad

    def test_gercek_sinav_seti_ile_sahte_hakem_kosar(self):
        """Gerçek sınav seti (75 soru) sahte ask/hakem ile uçtan uca koşar (LLM/GPU yok)."""
        def sahte_ask(soru):
            return {"text": "Kaynaklarda yok.", "motor": "RED", "etiket": "[MOTOR: RED — kaynak yetersiz]",
                    "best_rr": 0.05, "sources": []}

        rows = se.sinav_kos(self.qs, sahte_ask, hakem_fn=None)
        o = se.ozet_hesapla(rows)
        self.assertEqual(o["toplam"], 75)
        self.assertEqual(o["cevaplanabilir"], 50)
        self.assertEqual(o["cevapsiz"], 25)
        self.assertEqual(o["dogru_kaynak"], 0)      # hiç kaynak dönmedi
        self.assertEqual(o["dogru_ret"], 25)        # tüm cevapsızlar dürüst ret
        self.assertEqual(o["uydurma_sayisi"], 0)
        self.assertEqual(o["hata_sayisi"], 0)
        self.assertIsNone(o["sadakat_ortalama_01"])  # hepsi ret → sadakat değerlendirilmedi


class HakemTestleri(unittest.TestCase):
    def test_json_ayiklama_cesitli_bicimler(self):
        temiz = '{"sadakat_puan": 4, "desteklenmeyen_iddialar": ["x"], "gerekce": "kismen"}'
        s = hp.hakem_sonucu_ayikla(temiz, model="m1")
        self.assertEqual(s["sadakat_puan"], 4.0)
        self.assertEqual(s["sadakat_01"], 0.8)
        self.assertEqual(s["desteklenmeyen_iddialar"], ["x"])
        self.assertEqual(s["gerekce"], "kismen")
        self.assertIsNone(s["hata"])
        self.assertEqual(s["hakem_model"], "m1")
        # kod bloğu + çevre metni + virgüllü ondalık metin
        sarili = 'Elbette:\n```json\n{"sadakat_puan": "2,5", "desteklenmeyen_iddialar": [], "gerekce": "zayif"}\n```\nBitti.'
        s2 = hp.hakem_sonucu_ayikla(sarili)
        self.assertEqual(s2["sadakat_puan"], 2.5)
        self.assertEqual(s2["sadakat_01"], 0.5)
        # 0-5 dışı sınırlanır
        self.assertEqual(hp.hakem_sonucu_ayikla('{"sadakat_puan": 9}')["sadakat_puan"], 5.0)
        self.assertEqual(hp.hakem_sonucu_ayikla('{"sadakat_puan": -3}')["sadakat_puan"], 0.0)
        # yüksek puan ama desteklenmeyen iddia → tutarsızlık cezası (en fazla 3.5)
        s3 = hp.hakem_sonucu_ayikla('{"sadakat_puan": 5, "desteklenmeyen_iddialar": ["uydurma"]}')
        self.assertEqual(s3["sadakat_puan"], 3.5)
        self.assertEqual(s3["sadakat_01"], 0.7)
        # bozuk / eksik yanıt → hata, puan None
        for bozuk in ("", "JSON yok burada", "{}", '{"sadakat_puan": "abc"}', '{"sadakat_puan": null}'):
            s4 = hp.hakem_sonucu_ayikla(bozuk)
            self.assertIsNone(s4["sadakat_puan"], bozuk)
            self.assertIsNone(s4["sadakat_01"])
            self.assertTrue(s4["hata"])

    def test_bos_cevap_sifir_llm_cagrilmaz(self):
        def patlat(prompt):
            raise AssertionError("bos cevap icin hakem LLM cagrilmamali")
        s = hp.puanla("soru", "   ", [{"kaynak": "k", "metin": "m"}], llm=patlat)
        self.assertEqual(s["sadakat_puan"], 0.0)
        self.assertEqual(s["sadakat_01"], 0.0)
        self.assertEqual(s["gerekce"], "bos cevap")

    def test_puanla_sahte_llm_promptu_ve_sonuc(self):
        gorulen = {}

        def sahte_llm(prompt):
            gorulen["prompt"] = prompt
            return {"text": '```json\n{"sadakat_puan": 3, "desteklenmeyen_iddialar": ["iddia A"], '
                    '"gerekce": "kismi destek"}\n```', "seconds": 0.1}

        kaynaklar = [{"kaynak": "kitap-a s.1-2", "metin": "Kanat acikligi iki uc arasi mesafedir."},
                     {"kaynak": "kitap-b s.5", "metin": "Baska metin."}]
        s = hp.puanla("Kanat açıklığı nedir?", "Kanat açıklığı iki uç arasıdır; ayrıca 50 metre uçar [K1].",
                      kaynaklar, llm=sahte_llm, model="ikinci-model")
        p = gorulen["prompt"]
        self.assertIn("Kanat açıklığı nedir?", p)
        self.assertIn("kitap-a s.1-2", p)
        self.assertIn("Kanat acikligi iki uc arasi mesafedir.", p)
        self.assertIn("SADECE şu JSON", p)
        self.assertEqual(s["sadakat_puan"], 3.0)
        self.assertEqual(s["sadakat_01"], 0.6)
        self.assertEqual(s["desteklenmeyen_iddialar"], ["iddia A"])
        self.assertEqual(s["gerekce"], "kismi destek")
        self.assertIsNone(s["hata"])
        self.assertIn("ikinci-model", s["hakem_model"])

    def test_hakem_bozuk_json_bir_kez_yeniden_dener(self):
        cagri = {"n": 0}

        def once_bozuk(prompt):
            cagri["n"] += 1
            if cagri["n"] == 1:
                return "Üzgünüm, JSON üretemedim."
            if "ÖNEMLİ" not in prompt:
                return "yine bozuk"
            return '{"sadakat_puan": 4, "desteklenmeyen_iddialar": [], "gerekce": "iyi"}'

        s = hp.puanla("q", "cevap", [{"kaynak": "k", "metin": "m"}], llm=once_bozuk)
        self.assertEqual(cagri["n"], 2)
        self.assertEqual(s["sadakat_puan"], 4.0)
        self.assertIsNone(s["hata"])
        # iki denemede de bozuksa hata kalır
        s2 = hp.puanla("q", "cevap", [{"kaynak": "k", "metin": "m"}], llm=lambda p: "bozuk")
        self.assertIsNone(s2["sadakat_puan"])
        self.assertTrue(s2["hata"])

    def test_puanla_llm_hatasi_ve_bozuk_yanit(self):
        def hata_llm(prompt):
            return {"text": "", "error": "timeout"}

        s = hp.puanla("q", "cevap", [{"kaynak": "k", "metin": "m"}], llm=hata_llm)
        self.assertIsNone(s["sadakat_puan"])
        self.assertIn("timeout", s["hata"])
        s2 = hp.puanla("q", "cevap", [{"kaynak": "k", "metin": "m"}], llm=lambda p: "json yok")
        self.assertIsNone(s2["sadakat_puan"])
        self.assertTrue(s2["hata"])

    def test_kaynak_kirpma_ve_istem_cesitleri(self):
        uzun = [{"kaynak": f"k{i}", "metin": "a" * 10000} for i in range(20)]
        blok = hp.kaynaklari_hazirla(uzun)
        self.assertLessEqual(len(blok), hp.TOPLAM_MAX_KAR + 300)
        self.assertIn("k0", blok)
        self.assertEqual(hp.kaynaklari_hazirla(None), "(kaynak metni verilmedi)")
        self.assertEqual(hp.kaynaklari_hazirla([]), "(kaynak metni yok)")
        self.assertIn("duz metin", hp.kaynaklari_hazirla("duz metin"))
        duz = hp.kaynaklari_hazirla(["a", "b"])
        self.assertIn("(K1)", duz)
        self.assertIn("(K2)", duz)
        self.assertEqual(hp.istem_metni("standart"), hp.SISTEM_ISTEMI)
        self.assertEqual(hp.istem_metni("denetci"), hp.SISTEM_ISTEMI_DENETCI)
        self.assertIn("denetçi", hp.SISTEM_ISTEMI_DENETCI)
        self.assertIn("atıf", hp.SISTEM_ISTEMI_DENETCI)
        p1 = hp.prompt_kur("s", "c", [], istem="standart")
        p2 = hp.prompt_kur("s", "c", [], istem="denetci")
        self.assertNotEqual(p1, p2)

    def test_hakem_llm_etiketi_ve_istem_from_env(self):
        import os
        from unittest import mock
        h = hp.HakemLLM(model="genel/baska-model")
        self.assertIn("genel/baska-model", h.etiket)
        self.assertIn("KovanLLM", h.etiket)
        with mock.patch.dict(os.environ, {hp.HAKEM_URL_ENV: "http://127.0.0.1:9999/v1",
                                          hp.HAKEM_MODEL_ENV: "yerel-hakem"}):
            h2 = hp.HakemLLM()
            self.assertEqual(h2.etiket, "yerel-hakem")
            self.assertEqual(h2.url, "http://127.0.0.1:9999/v1")
            self.assertEqual(hp.istem_metni(), hp.SISTEM_ISTEMI)
        with mock.patch.dict(os.environ, {hp.HAKEM_ISTEM_ENV: "denetci"}):
            self.assertEqual(hp.istem_metni(), hp.SISTEM_ISTEMI_DENETCI)

    def test_komut_satiri_girdi_cikti(self):
        with tempfile.TemporaryDirectory() as t:
            girdi = Path(t) / "girdi.json"
            cikti = Path(t) / "puan.json"
            girdi.write_text(json.dumps({
                "soru": "Soru?", "cevap": "Cevap [K1].",
                "kaynaklar": [{"kaynak": "kitap-a s.1", "metin": "Cevabi destekleyen metin."}]},
                ensure_ascii=False), encoding="utf-8")
            rc = hp.main(["--girdi", str(girdi), "--cikti", str(cikti), "--model", "hakem-x"],
                         llm=lambda p: '{"sadakat_puan": 5, "desteklenmeyen_iddialar": [], "gerekce": "tam"}')
            self.assertEqual(rc, 0)
            d = json.loads(cikti.read_text(encoding="utf-8"))
            self.assertEqual(d["sadakat_puan"], 5.0)
            self.assertEqual(d["sadakat_01"], 1.0)
            self.assertIn("hakem-x", d["hakem_model"])


if __name__ == "__main__":
    unittest.main()

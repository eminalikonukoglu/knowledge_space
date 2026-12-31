# -*- coding: utf-8 -*-
"""KOVAN — kitap kimliği (H1) testleri: kimlik.py, verify_corpus.py, kimlik_uret.py, kimlik_tasi.py.

Torch/GPU/ağ GEREKTİRMEZ; tüm koşular geçici mini peteklerde yapılır.
Koşu:
  python -m unittest discover -s tests -p "test_kimlik.py" -v
"""
import contextlib
import csv
import hashlib
import io
import json
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import kimlik as km            # noqa: E402
import kimlik_tasi as kt      # noqa: E402
import kimlik_uret as ku      # noqa: E402
import verify_corpus as vc    # noqa: E402


# --------------------------------------------------------------------------- #
# Yardımcılar
# --------------------------------------------------------------------------- #
def mini_pdf(path, sayfalar):
    """pypdf'in okuyabileceği en küçük metin PDF'i (Helvetica, Latin-1)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    objs = []

    def ekle(b):
        objs.append(b)
        return len(objs)

    font_id = ekle(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    pages_id = ekle(b"")
    page_ids = []
    for metin in sayfalar:
        satirlar = str(metin).split("\n")
        esc = lambda s: s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({esc(l)}) Tj T*" for l in satirlar) + " ET"
        sb = stream.encode("latin-1", "replace")
        ic_id = ekle(b"<< /Length " + str(len(sb)).encode() + b" >>\nstream\n" + sb + b"\nendstream")
        pg_id = ekle(f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
                     f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {ic_id} 0 R >>".encode())
        page_ids.append(pg_id)
    objs[pages_id - 1] = f"<< /Type /Pages /Kids [{' '.join(f'{i} 0 R' for i in page_ids)}] /Count {len(page_ids)} >>".encode()
    cat_id = ekle(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode())
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, b in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + b + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets[1:]:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root {cat_id} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))
    return path


def md_yaz(slug, sayfalar, ek_dosyalar=None):
    parcalar = [f"# {slug}\n"]
    for i, t in enumerate(sayfalar, 1):
        parcalar.append(f"\n<!-- s.{i} -->\n{t}\n")
    return "".join(parcalar)


def snapshot(kok):
    kok = Path(kok)
    out = {}
    for p in sorted(kok.rglob("*")):
        if p.is_file():
            out[p.relative_to(kok).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def yaz_jsonl(path, satirlar):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(s, ensure_ascii=False) + "\n" for s in satirlar), encoding="utf-8")


def yaz_json(path, veri, girinti=2):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(veri, ensure_ascii=False, indent=girinti) + "\n", encoding="utf-8")


def okunacak_metin(path):
    return Path(path).read_text(encoding="utf-8", errors="replace")


# --------------------------------------------------------------------------- #
# 1) Normalleştirme
# --------------------------------------------------------------------------- #
class TestNorm(unittest.TestCase):
    def test_norm_turkce_ve_aksan(self):
        self.assertEqual(km.norm("İstanbul Işık Şöğüş Çağrı Öztürk"), "istanbul isik sogus cagri ozturk")
        self.assertEqual(km.norm("Uçuş Dinamiği ve Kontrolü"), "ucus dinamigi ve kontrolu")
        self.assertEqual(km.norm("Aircraft Flight Dynamics & Control!"), "aircraft flight dynamics control")
        self.assertEqual(km.norm("  Çok   BOŞLUKLU\tmetin  "), "cok bosluklu metin")
        self.assertEqual(km.norm(None), "")
        self.assertEqual(km.norm("A-1: Test/Sonuç (2. baskı)"), "a 1 test sonuc 2 baski")

    def test_slugify(self):
        self.assertEqual(km.slugify("Flight Stability and Automatic Control"), "flight-stability-and-automatic-control")
        self.assertEqual(km.slugify("Robotics: Modelling, Planning and Control"), "robotics-modelling-planning-and-control")
        self.assertEqual(km.slugify("Aircraft Design: A Systems Engineering Approach"), "aircraft-design-a-systems-engineering-approach")
        self.assertTrue(km.slug_gecerli("jpl-85-29-flexible-space-structures-workshop"))
        self.assertFalse(km.slug_gecerli("Büyük-Harf"))
        self.assertFalse(km.slug_gecerli("a--b"))
        self.assertFalse(km.slug_gecerli(""))

    def test_norm_yazarlar_ve_soyadlar(self):
        self.assertEqual(km.norm_yazarlar("Robert C. Nelson"), ["robert c nelson"])
        self.assertEqual(km.soyadlar("Robert C. Nelson"), ["nelson"])
        self.assertEqual(km.norm_yazarlar("Bernard Etkin; Lloyd Reid"), ["bernard etkin", "lloyd reid"])
        self.assertEqual(km.soyadlar("Bernard Etkin; Lloyd Reid"), ["etkin", "reid"])
        self.assertEqual(km.soyadlar("Maine and Iliff"), ["maine", "iliff"])
        self.assertEqual(km.soyadlar("Maine ve Iliff"), ["maine", "iliff"])
        self.assertEqual(km.soyadlar("Maine & Iliff"), ["maine", "iliff"])
        self.assertEqual(km.soyadlar("Smith, John A."), ["smith"])  # tek harfli 'a' soyad sayılmaz
        self.assertEqual(km.soyadlar(""), [])
        self.assertEqual(km.soyadlar(None), [])
        self.assertEqual(km.norm_yazarlar(["Ann Lee", "Bob Ray"]), ["ann lee", "bob ray"])

    def test_kullanim_normalize(self):
        self.assertEqual(km.kullanim_normalize("NASA"), "acik")
        self.assertEqual(km.kullanim_normalize("FAA"), "acik")
        self.assertEqual(km.kullanim_normalize("CC BY 4.0"), "acik")
        self.assertEqual(km.kullanim_normalize("CC BY"), "acik")
        self.assertEqual(km.kullanim_normalize("Kişisel"), "kisisel")
        self.assertEqual(km.kullanim_normalize("Belirsiz"), "belirsiz")
        self.assertEqual(km.kullanim_normalize("mevcut"), "mevcut")
        self.assertEqual(km.kullanim_normalize("ACİK"), "acik")
        self.assertEqual(km.kullanim_normalize("tanınmayan ifade"), "belirsiz")
        self.assertEqual(km.kullanim_normalize(None), "belirsiz")


# --------------------------------------------------------------------------- #
# 2) kimlik_karari
# --------------------------------------------------------------------------- #
class TestYazarBicimleri(unittest.TestCase):
    """PubMed "Wang S" biçimi ve PDF'te ada bitişen kurum numarası ("Hu1") doğru eseri kontrole düşürmesin."""
    METIN = "TYPE Original Research Low Bit Neural Quantization Survey Shan Wang1,2, Tie Hu1* and Dan Abraham3 Abstract we study"

    def test_birebir_baslikta_soyad_esnek_aranir(self):
        for yazar in ("Wang S", "Wang S; Zhou Q", "Tie Hu; Bob Jones", "Abraham DR", "Hu T.", ["Hu T", "X Y"]):
            self.assertEqual(km.kimlik_karari("Low-Bit Neural Quantization: Survey", yazar, self.METIN), "dogrulandi", yazar)
        self.assertEqual(km.kimlik_karari("Low-Bit Neural Quantization: Survey", "Zhou Q", self.METIN), "insan-baksin")

    def test_baslik_birebir_degilse_kisa_soyad_yetmez(self):
        for yazar in ("Wang S", "Tie Hu"):
            self.assertEqual(km.kimlik_karari("Neural Survey of Low Bit Quantization", yazar, self.METIN), "insan-baksin", yazar)


class TestKimlikKarari(unittest.TestCase):
    def test_plan_ornegi_dogrulandi(self):
        d = km.kimlik_karari("Robust Control Theory", "Andrzej Bartoszewicz",
                             "Robust Control Theory\nAndrzej Bartoszewicz")
        self.assertEqual(d, "dogrulandi")

    def test_baslik_tam_ve_yazar(self):
        d = km.kimlik_karari("Dynamics of Atmospheric Flight", "Bernard Etkin",
                             "Dynamics of Atmospheric Flight\nBERNARD ETKIN\nDover Publications")
        self.assertEqual(d, "dogrulandi")

    def test_baslik_kismi_ayirt_edici_oran_08_ve_yazar(self):
        # ayirt edici: adaptive, filtering, prediction, estimation, algorithms (5)
        baslik = "Adaptive Filtering Prediction and Estimation Algorithms"
        # 4/5 = 0.80 (tam başlık yok) + yazar var → dogrulandi
        sayfa = "Adaptive Filtering Prediction ... estimation ... John Smith"
        self.assertEqual(km.kimlik_karari(baslik, "John Smith", sayfa), "dogrulandi")
        d = km.kimlik_karari_detay(baslik, "John Smith", sayfa)
        self.assertFalse(d["baslik_tam"])
        self.assertAlmostEqual(d["oran"], 0.8)
        self.assertTrue(d["yazar_var"])
        # 3/5 = 0.60 + yazar var → insan-baksin (0.8 altı)
        sayfa2 = "Adaptive Filtering Prediction ... John Smith"
        self.assertEqual(km.kimlik_karari(baslik, "John Smith", sayfa2), "insan-baksin")

    def test_yazar_yok_baslik_yok_reddedildi(self):
        d = km.kimlik_karari("Fluid Mechanics", "Frank White",
                             "A completely unrelated page about gardening and flowers")
        self.assertEqual(d, "reddedildi")
        self.assertEqual(km.kimlik_karari("", "", "boş sayfa"), "reddedildi")

    def test_yazar_yok_baslik_tam_insan_baksin(self):
        d = km.kimlik_karari("Dynamics of Atmospheric Flight", "Bernard Etkin",
                             "Dynamics of Atmospheric Flight\nDover Publications")
        self.assertEqual(d, "insan-baksin")

    def test_yazar_var_baslik_zayif_insan_baksin(self):
        # oran 1/3 < 0.5 ama yazar var → reddedilmez, insan-baksin
        d = km.kimlik_karari("Orbital Mechanics Handbook", "John Smith",
                             "Some preface by John Smith about history")
        self.assertEqual(d, "insan-baksin")

    def test_dolgu_kelimeleri(self):
        # tüm kelimeler DOLGU: ayırt edici kelime yok; başlık tam + yazar → dogrulandi
        self.assertEqual(km.kimlik_karari("Introduction to the Theory of Control Systems",
                                          "Ann Lee", "Introduction to the Theory of Control Systems\nAnn Lee"),
                         "dogrulandi")
        # başlık tam değil, yazar var, oran 0 → insan-baksin
        self.assertEqual(km.kimlik_karari("Design of Systems", "Ann Lee", "Some text by Ann Lee"), "insan-baksin")
        # başlık tam değil, yazar yok → reddedildi (oran 0 < 0.5)
        self.assertEqual(km.kimlik_karari("Design of Systems", "Ann Lee", "Some text about gardening"), "reddedildi")
        for k in ("a", "an", "and", "the", "of", "for", "to", "in", "with",
                  "introduction", "theory", "design", "systems", "control"):
            self.assertIn(k, km.DOLGU)

    def test_turkce_karakterler(self):
        self.assertEqual(km.kimlik_karari("Uçuş Dinamiği", "Öztürk",
                                          "Uçuş Dinamiği Üzerine Çalışma\nÖztürk"), "dogrulandi")
        self.assertEqual(km.kimlik_karari("Işık Kontrolü", "Çağrı Şahin",
                                          "ISIK KONTROLU\nCAGRI SAHIN"), "dogrulandi")

    def test_cok_yazarli_ve_baglasik_ocr(self):
        self.assertEqual(km.kimlik_karari("Dynamics of Flight: Stability and Control",
                                          "Bernard Etkin; Lloyd Duff Reid",
                                          "THIRD EDITION Dynamics of Flight Stability and Control\nLLOYD DUFF REID"),
                         "dogrulandi")
        # soyadı yalnız bir yazar için geçse yeter
        self.assertEqual(km.kimlik_karari("Robot Modeling and Control",
                                          "Mark W. Spong; Seth Hutchinson; M. Vidyasagar",
                                          "Robot Modeling and Control\nFirst Edition\nMark W. Spong, Seth Hutchinson, and M. Vidyasagar"),
                         "dogrulandi")
        # OCR harf aralığı: "V E N K A T E S A N" → "venkatesan"
        sayfa = "C. V E N K A T E S A N Helicopter Dynamics FUNDAMENTALS OF"
        self.assertEqual(km.kimlik_karari("Fundamentals of Helicopter Dynamics", "C. Venkatesan", sayfa),
                         "dogrulandi")

    def test_eski_yanlis_etiket_dogrulanmaz(self):
        # 'Adaptive Control' (Astrom & Wittenmark) etiketi JPL 85-29 sayfasında dogrulanmaz
        sayfa = ("JPL PUBLICATION 85-29, VOLUME II Proceedings of the Workshop on Identification "
                 "and Control of Flexible Space Structures Volume II G. Rodriguez Editor")
        d = km.kimlik_karari("Adaptive Control", "Karl Johan Astrom; Bjorn Wittenmark", sayfa)
        self.assertNotEqual(d, "dogrulandi")
        self.assertIn(d, ("reddedildi", "insan-baksin"))
        # başlık 'Adaptive Control' başka bir sayfada 'adaptive' kelimesi geçse bile yazar yok → dogrulanmaz
        d2 = km.kimlik_karari("Adaptive Control", "Karl Johan Astrom; Bjorn Wittenmark",
                              sayfa + " adaptive filtering and control of flexible structures")
        self.assertEqual(d2, "insan-baksin")

    def test_none_ve_bos_girdiler(self):
        self.assertEqual(km.kimlik_karari(None, None, None), "reddedildi")
        self.assertEqual(km.kimlik_karari("", "Ann Lee", ""), "reddedildi")


# --------------------------------------------------------------------------- #
# 3) ilk_sayfalar / sayfa_metinleri / kanit_sayfa
# --------------------------------------------------------------------------- #
class TestIlkSayfalar(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_kimlik_sayfa_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_md_isaretli_ilk_sayfalar(self):
        md = self.tmp / "kitap.md"
        md.write_text(md_yaz("kitap", ["Sayfa bir başlık", "Sayfa iki metin", "Sayfa uc metin"]), encoding="utf-8")
        metin = km.ilk_sayfalar(md, 2)
        self.assertIn("Sayfa bir başlık", metin)
        self.assertIn("Sayfa iki metin", metin)
        self.assertNotIn("Sayfa uc metin", metin)
        sayfalar = km.sayfa_metinleri(md, 3)
        self.assertEqual([no for no, _ in sayfalar], [1, 2, 3])
        self.assertIn("Sayfa uc metin", sayfalar[2][1])
        # işaret yoksa tek sayfa
        md2 = self.tmp / "duz.md"
        md2.write_text("düz metin", encoding="utf-8")
        self.assertEqual(km.sayfa_metinleri(md2, 3), [(1, "düz metin")])

    def test_pdf_ilk_sayfalar(self):
        p = mini_pdf(self.tmp / "kitap.pdf", ["Birinci sayfa baslik", "Ikinci sayfa metin", "Ucuncu sayfa gizli"])
        metin = km.ilk_sayfalar(p, 2)
        self.assertIn("Birinci sayfa baslik", metin)
        self.assertIn("Ikinci sayfa metin", metin)
        self.assertNotIn("Ucuncu sayfa", metin)
        sayfalar = km.sayfa_metinleri(p, 3)
        self.assertEqual([no for no, _ in sayfalar], [1, 2, 3])
        self.assertEqual(km.ilk_sayfalar(p, 0), "")

    def test_kanit_sayfa(self):
        sayfalar = [(1, "Ann Lee tarafından"), (2, "Robust Control Theory Ann Lee"), (3, "başka")]
        self.assertEqual(km.kanit_sayfa("Robust Control Theory", "Ann Lee", sayfalar), 2)
        # başlık 1'de, yazar 2'de → yalnız başlık sayfası (2 yoksa 1)
        sayfalar2 = [(1, "Robust Control Theory"), (2, "by Ann Lee"), (3, "x")]
        self.assertEqual(km.kanit_sayfa("Robust Control Theory", "Ann Lee", sayfalar2), 1)
        self.assertEqual(km.kanit_sayfa("Robust Control Theory", "Ann Lee", [(1, "alakasız")]), None)
        self.assertIsNone(km.kanit_sayfa("X", "Y", None))

    def test_sha256_file(self):
        p = self.tmp / "a.bin"
        p.write_bytes(b"abc")
        self.assertEqual(km.sha256_file(p), hashlib.sha256(b"abc").hexdigest())


# --------------------------------------------------------------------------- #
# 4) Karar tablosu
# --------------------------------------------------------------------------- #
class TestKararTablosu(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_kimlik_tablo_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_varsayilan_tablo(self):
        tablo = km.karar_tablosu_varsayilan()
        self.assertEqual(len(tablo), 22)
        esleme = km.esleme_varsayilan()
        ayrilan = km.ayrilan_varsayilan()
        self.assertEqual(len(esleme), 16)
        self.assertEqual(len(ayrilan), 6)
        self.assertEqual(set(esleme) | set(ayrilan), {r["eski_slug"] for r in tablo})
        self.assertEqual(esleme["adaptive-control"], "jpl-85-29-flexible-space-structures-workshop")
        self.assertEqual(esleme["dynamics-of-atmospheric-flight"], "etkin-reid-dynamics-of-flight")
        self.assertEqual(set(ayrilan), {"fundamentals-of-flight", "optimal-state-estimation",
                                        "aircraft-design-a-conceptual-approach", "computer-controlled-systems",
                                        "kalman-filtering-theory-and-practice", "probabilistic-robotics"})
        # tüm slug'lar geçerli, yeni slug'lar tekil
        for r in tablo:
            self.assertTrue(km.slug_gecerli(r["eski_slug"]), r["eski_slug"])
            self.assertTrue(r["baslik"] and r["yazar"], r["eski_slug"])
            if r["karar"] == "adini-duzelt":
                self.assertTrue(km.slug_gecerli(r["yeni_slug"]), r["eski_slug"])
            else:
                self.assertIsNone(r["yeni_slug"])
                self.assertTrue(r["gerekce"])
        self.assertEqual(len(set(esleme.values())), 16)

    def test_csv_yaz_oku_ve_birlestirme(self):
        p = km.karar_tablosu_yaz(self.tmp / "karar.csv")
        self.assertTrue(p.is_file())
        satirlar = km.karar_tablosu_oku(p)
        self.assertEqual(len(satirlar), 22)
        self.assertEqual(len(km.karar_tablosu_oku(p, varsayilanla_birlestir=False)), 22)
        # tek satırlık CSV gömülü tabloyu ezer
        p2 = self.tmp / "ozel.csv"
        p2.write_text("eski_slug,yeni_slug,baslik,yazar,yil,surum,karar,gerekce\n"
                      "adaptive-control,jpl-85-29-ozel,JPL Ozel,B. Yazar,1985,,adini-duzelt,ozel\n",
                      encoding="utf-8")
        merged = km.karar_tablosu_oku(p2)
        self.assertEqual(len(merged), 22)
        r = [x for x in merged if x["eski_slug"] == "adaptive-control"][0]
        self.assertEqual(r["yeni_slug"], "jpl-85-29-ozel")
        self.assertEqual(r["yil"], 1985)
        self.assertEqual(km.esleme_varsayilan(merged)["adaptive-control"], "jpl-85-29-ozel")
        with self.assertRaises(ValueError):
            km.karar_tablosu_oku(self._csv("a,,c,d,e,f,adini-duzelt,g"), varsayilanla_birlestir=False)

    def _csv(self, satir):
        p = self.tmp / "bozuk.csv"
        p.write_text("eski_slug,yeni_slug,baslik,yazar,yil,surum,karar,gerekce\n" + satir + "\n", encoding="utf-8")
        return p


# --------------------------------------------------------------------------- #
# 5) verify_corpus (H1)
# --------------------------------------------------------------------------- #
class TestVerifyCorpus(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_verify_"))
        self.hive = self.tmp / "petek"
        raw = self.hive / "sources" / "raw"
        raw.mkdir(parents=True)
        # alpha: doğru etiket
        mini_pdf(raw / "alpha-book.pdf", ["Alpha Book\nJane Doe\nPreface"])
        # beta: yanlış eser (başlık da yazar da yok)
        mini_pdf(raw / "beta-book.pdf", ["Gardening Basics for Beginners\nTom Green"])
        # gamma: başlık var, yazar yok → insan-baksin
        mini_pdf(raw / "gamma-book.pdf", ["Gamma Book\nSome preface text"])
        # delta: alpha'nın bayt kopyası (kopya grubu)
        shutil.copy2(raw / "alpha-book.pdf", raw / "delta-book.pdf")
        # epsilon: tek kelime ('modern') geçiyor, yazar yok → eski %15 kuralı geçirirdi, artık insan-baksin
        mini_pdf(raw / "epsilon-book.pdf", ["This modern book covers design of control systems"])
        # yeni indirilen dosya koruması (mtime < 120 sn → atlanır) testi etkilemesin
        import os
        import time
        eski_zaman = time.time() - 600
        for p in raw.glob("*.pdf"):
            os.utime(p, (eski_zaman, eski_zaman))
        with open(self.hive / "sources" / "kitap_listesi.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["title", "author", "year", "approx_pages", "category"])
            w.writeheader()
            w.writerow({"title": "Alpha Book", "author": "Jane Doe", "year": "2020", "approx_pages": "3", "category": "x"})
            w.writerow({"title": "Beta Book", "author": "Carl Sagan", "year": "1999", "approx_pages": "3", "category": "x"})
            w.writerow({"title": "Gamma Book", "author": "Ann Lee", "year": "2001", "approx_pages": "3", "category": "x"})
            w.writerow({"title": "Delta Book", "author": "Bob Ray", "year": "2002", "approx_pages": "3", "category": "x"})
            w.writerow({"title": "Epsilon Book", "author": "Nobody Known", "year": "2003", "approx_pages": "3", "category": "x"})

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _karar(self, ozet, slug):
        for f, _pg, _msg, sl, k in ozet["sonuclar"]:
            if sl == slug:
                return k, _msg
        return None, None

    def test_kuru_salt_okuma_ve_kararlar(self):
        once = snapshot(self.hive)
        ozet = vc.denetle(self.hive, kuru=True, kaynak="pdf", sayfa=3, log=lambda *_: None)
        self.assertEqual(snapshot(self.hive), once)  # hiçbir şey değişmedi/taşınmadı
        self.assertFalse((self.hive / "sources" / "raw" / "rejected").exists())
        self.assertFalse((self.hive / "outputs" / "raporlar" / "korpus_denetim.md").exists())
        self.assertEqual(self._karar(ozet, "alpha-book")[0], "dogrulandi")
        self.assertEqual(self._karar(ozet, "beta-book")[0], "reddedildi")
        self.assertEqual(self._karar(ozet, "gamma-book")[0], "insan-baksin")
        self.assertEqual(self._karar(ozet, "epsilon-book")[0], "insan-baksin")  # tek kelime yetmez
        k, msg = self._karar(ozet, "delta-book")
        self.assertEqual(k, "reddedildi")
        self.assertIn("KOPYA-DUPLIKE", msg)
        self.assertEqual(ozet["kopya_grubu"], 1)
        self.assertEqual(self._karar(ozet, "alpha-book")[0], "dogrulandi")  # kopya grubunda en iyi kalır

    def test_uygula_reddedilenleri_tasir_rapor_yazar(self):
        ozet = vc.denetle(self.hive, kuru=False, kaynak="pdf", sayfa=3, log=lambda *_: None)
        raw = self.hive / "sources" / "raw"
        rej = raw / "rejected"
        self.assertTrue((raw / "alpha-book.pdf").is_file())
        self.assertTrue((raw / "gamma-book.pdf").is_file())
        self.assertTrue((raw / "epsilon-book.pdf").is_file())
        self.assertFalse((raw / "beta-book.pdf").exists())
        self.assertFalse((raw / "delta-book.pdf").exists())
        self.assertTrue((rej / "beta-book.pdf").is_file())
        self.assertTrue((rej / "delta-book.pdf").is_file())
        rapor = self.hive / "outputs" / "raporlar" / "korpus_denetim.md"
        self.assertTrue(rapor.is_file())
        t = okunacak_metin(rapor)
        self.assertIn("| alpha-book.pdf |", t)
        self.assertIn("dogrulandi", t)
        self.assertIn("INSAN-BAKSIN", t)
        self.assertEqual(ozet["sayim"]["dogrulandi"], 1)
        self.assertEqual(ozet["sayim"]["reddedildi"], 2)
        self.assertEqual(ozet["sayim"]["insan-baksin"], 2)

    def test_md_kaynagi_tasima_yapmaz(self):
        cdir = self.hive / "cleaned" / "alpha-book"
        cdir.mkdir(parents=True)
        (cdir / "alpha-book.md").write_text(md_yaz("alpha-book", ["Alpha Book\nJane Doe", "s2", "s3"]), encoding="utf-8")
        (self.hive / "cleaned" / "beta-book").mkdir(parents=True)
        (self.hive / "cleaned" / "beta-book" / "beta-book.md").write_text(
            md_yaz("beta-book", ["Gardening Basics\nTom Green"]), encoding="utf-8")
        once = snapshot(self.hive)
        ozet = vc.denetle(self.hive, kuru=False, kaynak="md", sayfa=3, log=lambda *_: None)
        self.assertEqual(snapshot(self.hive), once)
        self.assertEqual(self._karar(ozet, "alpha-book")[0], "dogrulandi")
        self.assertEqual(self._karar(ozet, "beta-book")[0], "reddedildi")

    def test_auto_md_varsa_md_yoksa_pdf_ve_reddedileni_tasir(self):
        # alpha: ham PDF metin katmanı boş (taranmış gibi) ama cleaned md doğru metni taşır → md'den dogrulandi
        mini_pdf(self.hive / "sources" / "raw" / "alpha-book.pdf", [""])
        import os
        import time
        eski = time.time() - 600
        os.utime(self.hive / "sources" / "raw" / "alpha-book.pdf", (eski, eski))
        cdir = self.hive / "cleaned" / "alpha-book"
        cdir.mkdir(parents=True)
        (cdir / "alpha-book.md").write_text(md_yaz("alpha-book", ["Alpha Book\nJane Doe"]), encoding="utf-8")
        once = snapshot(self.hive)
        ozet = vc.denetle(self.hive, kuru=True, kaynak="auto", sayfa=3, log=lambda *_: None)
        self.assertEqual(snapshot(self.hive), once)
        k, msg = self._karar(ozet, "alpha-book")
        self.assertEqual(k, "dogrulandi")
        # beta cleaned md yok → ham PDF'ten okunur
        self.assertEqual(self._karar(ozet, "beta-book")[0], "reddedildi")
        # uygula: md'den doğrulanan alpha taşınmaz, PDF'ten reddedilen beta taşınır
        ozet2 = vc.denetle(self.hive, kuru=False, kaynak="auto", sayfa=3, log=lambda *_: None)
        raw = self.hive / "sources" / "raw"
        self.assertTrue((raw / "alpha-book.pdf").is_file())
        self.assertFalse((raw / "beta-book.pdf").exists())
        self.assertTrue((raw / "rejected" / "beta-book.pdf").is_file())


# --------------------------------------------------------------------------- #
# 6) kimlik_uret
# --------------------------------------------------------------------------- #
class TestKimlikUret(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_uret_"))
        self.hive = self.tmp / "petek"
        h = self.hive
        # 1) doğru etiketli eser (kitap_listesi eşleşmesi slug üzerinden)
        (h / "cleaned" / "robust-control-theory").mkdir(parents=True)
        (h / "cleaned" / "robust-control-theory" / "robust-control-theory.md").write_text(
            md_yaz("robust-control-theory", ["Robust Control Theory\nMaria Lopez\nPreface", "s2", "s3"]), encoding="utf-8")
        mini_pdf(h / "sources" / "raw" / "robust-control-theory.pdf", ["Robust Control Theory Maria Lopez"])
        # 2) bilinen 21: adaptive-control → gerçek JPL 85-29
        (h / "cleaned" / "adaptive-control").mkdir(parents=True)
        (h / "cleaned" / "adaptive-control" / "adaptive-control.md").write_text(
            md_yaz("adaptive-control", ["JPL PUBLICATION 85-29, VOLUME II\nProceedings of the Workshop on Identification "
                                        "and Control of Flexible Space Structures\nVolume II\nG. Rodriguez\nEditor"]),
            encoding="utf-8")
        mini_pdf(h / "sources" / "raw" / "adaptive-control.pdf", ["JPL 85-29 G. Rodriguez"])
        # 3) bilinen ayrılan: probabilistic-robotics → Devroye vd.
        (h / "cleaned" / "probabilistic-robotics").mkdir(parents=True)
        (h / "cleaned" / "probabilistic-robotics" / "probabilistic-robotics.md").write_text(
            md_yaz("probabilistic-robotics", ["Luc Devroye Laszlo Gyorfi Gabor Lugosi\n"
                                              "A Probabilistic Theory of Pattern Recognition\nSpringer"]), encoding="utf-8")
        # 4) yeni eser (koşul tablosundan)
        (h / "cleaned" / "orbit-mechanics").mkdir(parents=True)
        (h / "cleaned" / "orbit-mechanics" / "orbit-mechanics.md").write_text(
            md_yaz("orbit-mechanics", ["Orbit Mechanics Handbook\nA. Kaya\nSecond Edition"]), encoding="utf-8")
        with open(h / "sources" / "kitap_listesi.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["title", "author", "year", "approx_pages", "category"])
            w.writeheader()
            w.writerow({"title": "Robust Control Theory", "author": "Maria Lopez", "year": "2020",
                        "approx_pages": "3", "category": "x"})
            w.writerow({"title": "Adaptive Control", "author": "Karl Johan Astrom; Bjorn Wittenmark", "year": "2013",
                        "approx_pages": "3", "category": "x"})
            w.writerow({"title": "Probabilistic Robotics", "author": "Sebastian Thrun; Wolfram Burgard; Dieter Fox",
                        "year": "2005", "approx_pages": "3", "category": "x"})
        (h / "outputs" / "logs").mkdir(parents=True, exist_ok=True)
        with open(h / "outputs" / "logs" / "pdf_durum.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["title", "author", "expected_pages", "pdf_pages", "ratio", "status", "file", "url"])
            w.writeheader()
            w.writerow({"title": "Robust Control Theory", "author": "Maria Lopez", "expected_pages": "3", "pdf_pages": "3",
                        "ratio": "1.0", "status": "indirildi", "file": "robust-control-theory.pdf",
                        "url": "https://example.org/robust.pdf"})
            w.writerow({"title": "Adaptive Control", "author": "Astrom", "expected_pages": "3", "pdf_pages": "3",
                        "ratio": "1.0", "status": "indirildi", "file": "adaptive-control.pdf",
                        "url": "https://archive.org/NASA_NTRS_Archive_19850022857.pdf"})
            w.writerow({"title": "Probabilistic Robotics", "author": "Thrun", "expected_pages": "3", "pdf_pages": "3",
                        "ratio": "1.0", "status": "indirildi", "file": "probabilistic-robotics.pdf",
                        "url": "https://example.org/prob.pdf"})
        (h / "eval").mkdir()
        (h / "eval" / "questions.yaml").write_text("- id: q1\n  kaynak_eser: robust-control-theory\n", encoding="utf-8")
        self.kosul = self.tmp / "kosul.csv"
        self.kosul.write_text("slug,kullanim,kaynak_adresi,baslik,yazar,yil,surum\n"
                              "orbit-mechanics,NASA,https://ntrs.nasa.gov/orbit.pdf,Orbit Mechanics Handbook,A. Kaya,2024,2. baskı\n",
                              encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_uret_alanlari_ve_kararlar(self):
        cikti = self.tmp / "kimlikler.json"
        veri = ku.uret(self.hive, cikti=cikti, kosul_tablosu=self.kosul, log=lambda *_: None)
        self.assertTrue(cikti.is_file())
        self.assertEqual(json.loads(cikti.read_text(encoding="utf-8"))["eserler"].keys(), veri["eserler"].keys())
        es = veri["eserler"]
        # 1) doğru etiketli
        r = es["robust-control-theory"]
        self.assertEqual(set(r), set(km.KIMLIK_ALANLARI))
        self.assertEqual(r["slug"], "robust-control-theory")
        self.assertEqual(r["baslik"], "Robust Control Theory")
        self.assertEqual(r["yazar"], "Maria Lopez")
        self.assertEqual(r["yil"], 2020)
        self.assertEqual(r["surum"], None)
        raw_sha = km.sha256_file(self.hive / "sources" / "raw" / "robust-control-theory.pdf")
        self.assertEqual(r["sha256"], raw_sha)
        self.assertEqual(r["kaynak_adresi"], "https://example.org/robust.pdf")
        self.assertEqual(r["kullanim"], "mevcut")
        self.assertEqual(r["kanit_sayfa"], 1)
        self.assertEqual(r["durum"], "dogrulandi")
        # 2) bilinen 21 → yeni slug + gerçek başlık/yazar/yıl
        self.assertNotIn("adaptive-control", es)
        r = es["jpl-85-29-flexible-space-structures-workshop"]
        self.assertEqual(r["slug"], "jpl-85-29-flexible-space-structures-workshop")
        self.assertEqual(r["baslik"], "Proceedings of the Workshop on Identification and Control of Flexible Space Structures, Volume II")
        self.assertEqual(r["yazar"], "G. Rodriguez")
        self.assertEqual(r["yil"], 1985)
        self.assertEqual(r["kullanim"], "mevcut")
        self.assertEqual(r["kaynak_adresi"], "https://archive.org/NASA_NTRS_Archive_19850022857.pdf")
        self.assertEqual(r["durum"], "dogrulandi")
        self.assertEqual(r["kanit_sayfa"], 1)
        # 3) bilinen ayrılan → gerçek kimlik, durum reddedildi, ayrilan gerekçesi
        r = es["probabilistic-robotics"]
        self.assertEqual(r["baslik"], "A Probabilistic Theory of Pattern Recognition")
        self.assertEqual(r["yazar"], "Luc Devroye; Laszlo Gyorfi; Gabor Lugosi")
        self.assertEqual(r["yil"], 1996)
        self.assertEqual(r["durum"], "reddedildi")
        self.assertIsNone(r["sha256"])
        self.assertIn("probabilistic-robotics", veri["ayrilan"])
        self.assertIn("olasılık", veri["ayrilan"]["probabilistic-robotics"])
        # 4) yeni eser: koşul tablosu alanları + kullanım acik
        r = es["orbit-mechanics"]
        self.assertEqual(r["baslik"], "Orbit Mechanics Handbook")
        self.assertEqual(r["yazar"], "A. Kaya")
        self.assertEqual(r["yil"], 2024)
        self.assertEqual(r["surum"], "2. baskı")
        self.assertEqual(r["kullanim"], "acik")
        self.assertEqual(r["kaynak_adresi"], "https://ntrs.nasa.gov/orbit.pdf")
        self.assertEqual(r["kanit_sayfa"], 1)
        self.assertEqual(r["durum"], "dogrulandi")
        # tüm kayıtlar sözleşmeye uyar
        for sl, k in es.items():
            self.assertEqual(list(k.keys()), list(km.KIMLIK_ALANLARI))
            self.assertEqual(k["slug"], sl)
            self.assertIn(k["durum"], km.KARARLAR)
            self.assertIn(k["kullanim"], km.KULLANIMLAR)

    def test_kuru_yazmaz_ve_kosulsuz_yeni_eser_belirsiz(self):
        cikti = self.tmp / "yok.json"
        veri = ku.uret(self.hive, cikti=cikti, kuru=True, log=lambda *_: None)
        self.assertFalse(cikti.exists())
        r = veri["eserler"]["orbit-mechanics"]
        # kosul tablosu yok: md ilk sayfasindan baslik, yazar yok → insan-baksin, kullanim belirsiz
        self.assertEqual(r["baslik"], "Orbit Mechanics Handbook")
        self.assertEqual(r["kullanim"], "belirsiz")
        self.assertEqual(r["durum"], "insan-baksin")
        self.assertEqual(r["yil"], None)

    def test_karar_tablosu_csv_override(self):
        csv_yol = self.tmp / "karar.csv"
        csv_yol.write_text("eski_slug,yeni_slug,baslik,yazar,yil,surum,karar,gerekce\n"
                           "adaptive-control,jpl-85-29-ozel,\"JPL PUBLICATION 85-29, VOLUME II\",G. Rodriguez,1985,,adini-duzelt,ozel\n",
                           encoding="utf-8")
        veri = ku.uret(self.hive, cikti=self.tmp / "k2.json", karar_tablosu=str(csv_yol), kuru=True, log=lambda *_: None)
        self.assertIn("jpl-85-29-ozel", veri["eserler"])
        self.assertNotIn("jpl-85-29-flexible-space-structures-workshop", veri["eserler"])
        self.assertEqual(veri["eserler"]["jpl-85-29-ozel"]["baslik"], "JPL PUBLICATION 85-29, VOLUME II")


# --------------------------------------------------------------------------- #
# 7) kimlik_tasi — geçici petek fixture'ı
# --------------------------------------------------------------------------- #
S_BIR, S_IKI, S_UC, S_DOK = "eski-bir", "eski-iki", "eski-uc", "dokunma"
Y_BIR, Y_IKI = "yeni-bir", "yeni-iki"


def _fixture(hive: Path):
    """4 eserli mini petek: eski-bir→yeni-bir, eski-iki→yeni-iki, eski-uc ayrılan, dokunma kalır."""
    import numpy as np
    hive = Path(hive)
    (hive / "sources" / "raw").mkdir(parents=True)
    (hive / "index" / "vector").mkdir(parents=True)
    (hive / "index" / "fact_cards").mkdir(parents=True)
    (hive / "outputs" / "logs").mkdir(parents=True)
    (hive / "outputs" / "testler").mkdir(parents=True)
    (hive / "eval").mkdir(parents=True)

    # cleaned
    icerik = {
        S_BIR: ["Eski Bir sayfa 1", "Eski Bir sayfa 2"],
        S_IKI: ["Eski Iki sayfa 1"],
        S_UC: ["Eski Uc sayfa 1", "Eski Uc sayfa 2"],
        S_DOK: ["Dokunma sayfa 1", "Dokunma sayfa 2"],
    }
    for sl, sayfalar in icerik.items():
        d = hive / "cleaned" / sl
        d.mkdir(parents=True)
        (d / f"{sl}.md").write_text(md_yaz(sl, sayfalar), encoding="utf-8")
    # cleaned içi ek dosyalar
    (hive / "cleaned" / S_BIR / "_page_1_Figure_1.jpeg").write_bytes(b"\xff\xd8fakejpeg")
    (hive / "cleaned" / S_UC / f"{S_UC}_meta.json").write_text(json.dumps({"table_of_contents": []}), encoding="utf-8")
    # figures
    (hive / "sources" / "figures" / S_IKI).mkdir(parents=True)
    (hive / "sources" / "figures" / S_IKI / "pic.png").write_bytes(b"PNG")
    # raw
    for sl in icerik:
        mini_pdf(hive / "sources" / "raw" / f"{sl}.pdf", [f"{sl} kapak"])

    # vector: per-slug
    chunk_sirasi = [
        (S_BIR, 1, "Eski Bir sayfa 1"), (S_DOK, 1, "Dokunma sayfa 1"),
        (S_UC, 1, "Eski Uc sayfa 1"), (S_UC, 2, "Eski Uc sayfa 2"),
        (S_IKI, 1, "Eski Iki sayfa 1"), (S_DOK, 2, "Dokunma sayfa 2"),
        (S_BIR, 2, "Eski Bir sayfa 2"),
    ]
    all_meta = []
    for i, (sl, p, tx) in enumerate(chunk_sirasi):
        all_meta.append({"book": sl, "p0": p, "p1": p, "text": tx})
    yaz_jsonl(hive / "index" / "vector" / "_all.meta.jsonl", all_meta)
    np.save(hive / "index" / "vector" / "_all.npy", np.arange(7 * 4, dtype=np.float32).reshape(7, 4))
    for sl, n in ((S_BIR, 2), (S_DOK, 2), (S_UC, 2), (S_IKI, 1)):
        satirlar = [r for r in all_meta if r["book"] == sl]
        yaz_jsonl(hive / "index" / "vector" / f"{sl}.meta.jsonl", satirlar)
        np.save(hive / "index" / "vector" / f"{sl}.npy", np.ones((n, 4), dtype=np.float32) * len(sl))
        yaz_json(hive / "index" / "vector" / f"{sl}.stamp.json", {"md_sha1": "x" * 40, "chunks": n, "model": "bge-m3"})

    # graf: 4 varlık satırı, 5 kenar satırı (edge_idx 0..4 = physical line index)
    yaz_jsonl(hive / "outputs" / "logs" / "graph_entities.jsonl", [
        {"h": "0", "file": S_DOK, "name": "Kavram A", "type": "DINAMIK_MOD", "desc": "d"},
        {"h": "1", "file": S_BIR, "name": "Kavram A", "type": "DINAMIK_MOD", "desc": "d"},
        {"h": "2", "file": S_UC, "name": "Kavram B", "type": "OLGU_KOSUL", "desc": "d"},
        {"h": "3", "file": S_IKI, "name": "Kavram D", "type": "DINAMIK_MOD", "desc": "d"},
    ])
    shutil.copy2(hive / "outputs" / "logs" / "graph_entities.jsonl", hive / "outputs" / "logs" / "graph_entities_clean.jsonl")
    kenarlar = [
        {"h": "0", "file": S_DOK, "from": "Kavram A", "to": "Kavram D", "type": "MODELLENER", "evidence": "kanit 0"},
        {"h": "1", "file": S_BIR, "from": "Kavram A", "to": "Kavram D", "type": "MODELLENER", "evidence": "kanit 1"},
        {"h": "2", "file": S_UC, "from": "Kavram B", "to": "Kavram D", "type": "KOSULLAR", "evidence": "kanit 2"},
        {"h": "3", "file": S_IKI, "from": "Kavram D", "to": "Kavram A", "type": "DUYAR", "evidence": "kanit 3"},
        {"h": "4", "file": S_DOK, "from": "Kavram D", "to": "Kavram A", "type": "ETKILER", "evidence": "kanit 4"},
    ]
    yaz_jsonl(hive / "outputs" / "logs" / "graph_edges.jsonl", kenarlar)
    yaz_jsonl(hive / "outputs" / "logs" / "graph_edges_clean.jsonl", kenarlar)

    (hive / "index" / "edge_pages.tsv").write_text(
        "edge_idx\tbook\tpage\tmatch_len\n"
        f"0\t{S_DOK}\t1\t5\n1\t{S_BIR}\t2\t6\n2\t{S_UC}\t3\t7\n3\t{S_IKI}\t4\t8\n4\t{S_DOK}\t5\t9\n",
        encoding="utf-8")
    (hive / "index" / "entity_index.tsv").write_text(
        "name\ttype\tdegree\tbooks\tdesc\n"
        f"Kavram A\tDINAMIK_MOD\t5\t{S_BIR}, {S_DOK}\t{S_BIR} kaynağının kavramı\n"
        f"Kavram B\tOLGU_KOSUL\t3\t{S_UC}\tSadece {S_UC}\n"
        f"Kavram C\tOLGU_KOSUL\t2\t{S_UC}, {S_DOK}\tKarışık {S_UC} ve {S_DOK}\n"
        f"Kavram D\tDINAMIK_MOD\t1\t{S_IKI}\t{S_IKI} kavramı\n",
        encoding="utf-8")
    yaz_jsonl(hive / "index" / "toc.jsonl", [
        {"book": S_BIR, "page": 1, "level": 1, "title": S_BIR},
        {"book": S_BIR, "page": 1, "level": 2, "title": "Giriş"},
        {"book": S_DOK, "page": 1, "level": 1, "title": S_DOK},
        {"book": S_UC, "page": 1, "level": 1, "title": S_UC},
        {"book": S_IKI, "page": 1, "level": 1, "title": S_IKI},
    ])
    # kartlar
    kartlar = [
        {"name": "Kart C1", "type": "OLGU_KOSUL", "text": "t1", "books": f"{S_BIR}, {S_DOK}", "deg": 2},
        {"name": "Kart C2", "type": "OLGU_KOSUL", "text": "t2", "books": S_UC, "deg": 1},
        {"name": "Kart C3", "type": "OLGU_KOSUL", "text": "t3", "books": f"{S_UC}, {S_IKI}", "deg": 2},
        {"name": "Kart C4", "type": "OLGU_KOSUL", "text": "t4", "books": S_DOK, "deg": 1},
        {"name": "Kart C5", "type": "OLGU_KOSUL", "text": "t5", "books": S_BIR, "deg": 1},
    ]
    yaz_jsonl(hive / "index" / "fact_cards" / "cards.jsonl", kartlar)
    np.save(hive / "index" / "fact_cards" / "cards.npy",
            np.array([[1, 0, 0, 0], [2, 0, 0, 0], [3, 0, 0, 0], [4, 0, 0, 0], [5, 0, 0, 0]], dtype=np.float32))
    (hive / "index" / "fact_cards" / "cards.pages.tsv").write_text(
        "name\ttype\tpages\n"
        f"Kart C1\tOLGU_KOSUL\t{S_BIR}:s.2,{S_DOK}:s.1\n"
        f"Kart C2\tOLGU_KOSUL\t{S_UC}:s.3\n"
        f"Kart C3\tOLGU_KOSUL\t{S_UC}:s.1,{S_IKI}:s.4\n"
        f"Kavram D\tDINAMIK_MOD\t{S_DOK}:s.2\n",
        encoding="utf-8")
    # manifest + space_map
    books = [
        {"slug": S_BIR, "kind": "book", "chunks": 2, "entities": 1, "has_raw": True, "has_raw_pdf": True,
         "md_bytes": 10, "pages": 2, "symbols": 0, "sheets": 0, "slides": 0},
        {"slug": S_DOK, "kind": "book", "chunks": 2, "entities": 1, "has_raw": True, "has_raw_pdf": True,
         "md_bytes": 10, "pages": 2, "symbols": 0, "sheets": 0, "slides": 0},
        {"slug": S_UC, "kind": "book", "chunks": 2, "entities": 1, "has_raw": True, "has_raw_pdf": True,
         "md_bytes": 10, "pages": 2, "symbols": 0, "sheets": 0, "slides": 0},
        {"slug": S_IKI, "kind": "book", "chunks": 1, "entities": 1, "has_raw": True, "has_raw_pdf": True,
         "md_bytes": 10, "pages": 1, "symbols": 0, "sheets": 0, "slides": 0},
    ]
    sayim = {"books": 4, "chunks": 7, "entities": 4, "relations": 5, "cards": 5, "symbols": 0, "tables": 0, "slides": 0}
    yaz_json(hive / "manifest.json", {
        "format_version": "kovan-space/2", "slug": "petek", "title": "Test", "generated_at": "2026-01-01T00:00:00",
        "generator": "test", "counts": dict(sayim), "kinds": {"book": 4}, "sizes_mb": {}, "layers": {},
        "books": books, "notes": ["ilk not"],
    })
    yaz_json(hive / "index" / "space_map.json", {
        "format_version": "kovan-space/2", "slug": "petek", "title": "Test", "generated_at": "2026-01-01T00:00:00",
        "counts": dict(sayim), "kinds": {"book": 4}, "sizes_mb": {}, "layers": {},
        "books": [{"slug": b["slug"], "kind": "book", "chunks": b["chunks"], "pages": b["pages"]} for b in books],
        "top_entities": [
            {"name": "Kavram A", "type": "DINAMIK_MOD", "degree": 5, "books": [S_BIR, S_UC]},
            {"name": "Kavram B", "type": "OLGU_KOSUL", "degree": 3, "books": [S_UC]},
            {"name": "Dokunma", "type": "X", "degree": 2, "books": [S_DOK]},
        ],
        "toc": {"file": "index/toc.jsonl", "rows": 5, "books_with_sections": [S_BIR, S_UC], "note": ""},
        "entity_index": {"file": "index/entity_index.tsv", "rows": 4, "columns": ["name", "type", "degree", "books", "desc"], "note": ""},
        "notes": ["ilk not"],
    }, girinti=1)
    (hive / "sources" / "manifest.yaml").write_text(
        f"- file: {S_BIR}.pdf\n  title: Eski Bir\n  author: Yazar Bir\n  year: 2001\n", encoding="utf-8")
    (hive / "SPACE_GUIDE.md").write_text("# Space Guide\n\nBu petek 4 eser içerir.\n", encoding="utf-8")
    (hive / "outputs" / "logs" / "pdf_durum.csv").write_text(
        "title,author,expected_pages,pdf_pages,ratio,status,file,url\n"
        f"Eski Bir,Yazar Bir,2,2,1.0,indirildi,{S_BIR}.pdf,https://example.org/{S_BIR}.pdf\n"
        f"Eski Uc,Yazar Uc,2,2,1.0,indirildi,{S_UC}.pdf,https://example.org/{S_UC}.pdf\n",
        encoding="utf-8")
    (hive / "outputs" / "logs" / "marker_run.csv").write_text(
        "file,minutes,status\n"
        f"{S_BIR},0.2,ok\n{S_UC},0.3,ok\n", encoding="utf-8")
    (hive / "outputs" / "testler" / "hibrit_eval.md").write_text(
        f"# Rapor\n\n- {S_BIR} s.2 iyi\n- {S_IKI} s.1\n- {S_UC} s.3 (eski)\n", encoding="utf-8")
    (hive / "eval" / "questions.yaml").write_text(
        "- id: q1\n  kaynak_eser: " + S_BIR + " (biri)\n  kaynak_yer: s.2\n"
        "- id: q2\n  kaynak_eser: " + S_UC + "\n  kaynak_yer: s.3\n", encoding="utf-8")
    return hive


class TestKimlikTasi(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_tasi_"))
        self.hive = _fixture(self.tmp / "petek")
        self.esleme = {S_BIR: Y_BIR, S_IKI: Y_IKI}
        self.ayrilan = {S_UC: "konu dışı test eseri"}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _calistir(self, **kw):
        satirlar = []
        ozet = kt.calistir(self.hive, esleme=self.esleme, ayrilan=self.ayrilan, log=satirlar.append, **kw)
        return ozet, "\n".join(satirlar)

    def test_kuru_calisma_hicbir_seyi_degistirmez_ve_sayim_verir(self):
        once = snapshot(self.hive)
        ozet, metin = self._calistir(uygula=False)
        self.assertEqual(snapshot(self.hive), once)
        self.assertFalse(ozet["uygulandi"])
        self.assertIn("KURU ÇALIŞMA", metin)
        self.assertIn(f"{S_BIR} → {Y_BIR}: 6 dosya adı, 2 vektör kaydı, 4 graf satırı", metin)
        self.assertIn(f"{S_IKI} → {Y_IKI}: 7 dosya adı, 1 vektör kaydı, 4 graf satırı", metin)
        self.assertIn(f"{S_UC} → AYRILAN (konu dışı test eseri): 6 dosya, 2 vektör kaydı, 4 graf satırı", metin)
        self.assertIn("edge_pages: 1 satır silinecek, 2 satır yeniden numaralanacak", metin)
        self.assertIn("_all.npy: 2 vektör satırı çıkarılacak", metin)
        self.assertIn("eval'de ayrılan referansı: 1", metin)
        self.assertFalse((self.hive / "outputs" / "logs" / "_bak_tasima_20260101").exists())

    def test_uygula_tum_yerlerde_tasir(self):
        import numpy as np
        ozet, metin = self._calistir(uygula=True, lexical_kur=False)
        self.assertTrue(ozet["uygulandi"])
        self.assertIn("UYGULANDI", metin)
        h = self.hive
        # --- cleaned / raw / figures / vector ---
        self.assertTrue((h / "cleaned" / Y_BIR / f"{Y_BIR}.md").is_file())
        self.assertTrue((h / "cleaned" / Y_BIR / "_page_1_Figure_1.jpeg").is_file())
        self.assertFalse((h / "cleaned" / S_BIR).exists())
        self.assertTrue((h / "cleaned" / Y_IKI / f"{Y_IKI}.md").is_file())
        self.assertFalse((h / "cleaned" / S_IKI).exists())
        self.assertTrue((h / "cleaned" / S_DOK / f"{S_DOK}.md").is_file())
        self.assertTrue((h / "sources" / "raw" / f"{Y_BIR}.pdf").is_file())
        self.assertFalse((h / "sources" / "raw" / f"{S_BIR}.pdf").exists())
        self.assertTrue((h / "sources" / "raw" / f"{Y_IKI}.pdf").is_file())
        self.assertTrue((h / "sources" / "figures" / Y_IKI / "pic.png").is_file())
        self.assertFalse((h / "sources" / "figures" / S_IKI).exists())
        for eski, yeni, n in ((S_BIR, Y_BIR, 2), (S_IKI, Y_IKI, 1)):
            self.assertFalse((h / "index" / "vector" / f"{eski}.npy").exists())
            self.assertTrue((h / "index" / "vector" / f"{yeni}.npy").is_file())
            self.assertTrue((h / "index" / "vector" / f"{yeni}.stamp.json").is_file())
            meta = [json.loads(l) for l in okunacak_metin(h / "index" / "vector" / f"{yeni}.meta.jsonl").splitlines() if l.strip()]
            self.assertEqual(len(meta), n)
            self.assertTrue(all(m["book"] == yeni for m in meta))
        # --- _all.meta.jsonl + _all.npy hizalı ---
        meta = [json.loads(l) for l in okunacak_metin(h / "index" / "vector" / "_all.meta.jsonl").splitlines() if l.strip()]
        self.assertEqual([m["book"] for m in meta], [Y_BIR, S_DOK, Y_IKI, S_DOK, Y_BIR])
        self.assertEqual([m["text"] for m in meta],
                         ["Eski Bir sayfa 1", "Dokunma sayfa 1", "Eski Iki sayfa 1", "Dokunma sayfa 2", "Eski Bir sayfa 2"])
        arr = np.load(h / "index" / "vector" / "_all.npy")
        self.assertEqual(arr.shape, (5, 4))
        beklenen = np.arange(7 * 4, dtype=np.float32).reshape(7, 4)[[0, 1, 4, 5, 6]]
        self.assertTrue(np.array_equal(arr, beklenen))
        # --- graf ---
        for fn in ("graph_entities.jsonl", "graph_entities_clean.jsonl"):
            ent = [json.loads(l) for l in okunacak_metin(h / "outputs" / "logs" / fn).splitlines() if l.strip()]
            self.assertEqual([e["file"] for e in ent], [S_DOK, Y_BIR, Y_IKI])
        for fn, n in (("graph_edges.jsonl", 4), ("graph_edges_clean.jsonl", 4)):
            edg = [json.loads(l) for l in okunacak_metin(h / "outputs" / "logs" / fn).splitlines() if l.strip()]
            self.assertEqual(len(edg), n)
            self.assertEqual([e["file"] for e in edg], [S_DOK, Y_BIR, Y_IKI, S_DOK])
            self.assertEqual([e["evidence"] for e in edg], ["kanit 0", "kanit 1", "kanit 3", "kanit 4"])
        # --- edge_pages: silinen kenar 2, kalanlar 0->0, 1->1, 3->2, 4->3 ---
        ep = okunacak_metin(h / "index" / "edge_pages.tsv").splitlines()
        self.assertEqual(ep[0], "edge_idx\tbook\tpage\tmatch_len")
        self.assertEqual(ep[1:], [f"0\t{S_DOK}\t1\t5", f"1\t{Y_BIR}\t2\t6", f"2\t{Y_IKI}\t4\t8", f"3\t{S_DOK}\t5\t9"])
        # --- entity_index ---
        ei = okunacak_metin(h / "index" / "entity_index.tsv").splitlines()
        self.assertEqual(len(ei), 4)  # header + Kavram A, C, D (B düştü)
        self.assertIn(f"Kavram A\tDINAMIK_MOD\t5\t{Y_BIR}, {S_DOK}\t{Y_BIR} kaynağının kavramı", ei)
        self.assertIn(f"Kavram C\tOLGU_KOSUL\t2\t{S_DOK}\tKarışık {S_UC} ve {S_DOK}", ei)
        self.assertIn(f"Kavram D\tDINAMIK_MOD\t1\t{Y_IKI}\t{Y_IKI} kavramı", ei)
        self.assertFalse(any(l.startswith("Kavram B\t") for l in ei))
        # --- toc ---
        toc = [json.loads(l) for l in okunacak_metin(h / "index" / "toc.jsonl").splitlines() if l.strip()]
        self.assertEqual([t["book"] for t in toc], [Y_BIR, Y_BIR, S_DOK, Y_IKI])
        self.assertEqual(toc[0]["title"], Y_BIR)
        self.assertEqual(toc[1]["title"], "Giriş")
        self.assertEqual(toc[3]["title"], Y_IKI)
        # --- cards.jsonl + cards.npy ---
        kart = [json.loads(l) for l in okunacak_metin(h / "index" / "fact_cards" / "cards.jsonl").splitlines() if l.strip()]
        self.assertEqual([k["name"] for k in kart], ["Kart C1", "Kart C3", "Kart C4", "Kart C5"])
        self.assertEqual(kart[0]["books"], f"{Y_BIR}, {S_DOK}")
        self.assertEqual(kart[1]["books"], Y_IKI)
        self.assertEqual(kart[2]["books"], S_DOK)
        self.assertEqual(kart[3]["books"], Y_BIR)
        ka = np.load(h / "index" / "fact_cards" / "cards.npy")
        self.assertEqual(ka.shape, (4, 4))
        self.assertEqual(ka[:, 0].tolist(), [1.0, 3.0, 4.0, 5.0])
        cp = okunacak_metin(h / "index" / "fact_cards" / "cards.pages.tsv").splitlines()
        self.assertEqual(cp, [
            "name\ttype\tpages",
            f"Kart C1\tOLGU_KOSUL\t{Y_BIR}:s.2,{S_DOK}:s.1",
            f"Kart C3\tOLGU_KOSUL\t{Y_IKI}:s.4",
            f"Kavram D\tDINAMIK_MOD\t{S_DOK}:s.2",
        ])
        # --- manifest + space_map ---
        mf = json.loads(okunacak_metin(h / "manifest.json"))
        self.assertEqual([b["slug"] for b in mf["books"]], [Y_BIR, S_DOK, Y_IKI])
        self.assertEqual(mf["counts"]["books"], 3)
        self.assertEqual(mf["counts"]["chunks"], 5)
        self.assertEqual(mf["counts"]["entities"], 3)
        self.assertEqual(mf["counts"]["relations"], 4)
        self.assertEqual(mf["counts"]["cards"], 4)
        self.assertEqual(mf["kinds"]["book"], 3)
        sm = json.loads(okunacak_metin(h / "index" / "space_map.json"))
        self.assertEqual([b["slug"] for b in sm["books"]], [Y_BIR, S_DOK, Y_IKI])
        self.assertEqual(sm["top_entities"], [
            {"name": "Kavram A", "type": "DINAMIK_MOD", "degree": 5, "books": [Y_BIR]},
            {"name": "Dokunma", "type": "X", "degree": 2, "books": [S_DOK]},
        ])
        self.assertEqual(sm["toc"]["books_with_sections"], [Y_BIR])
        self.assertEqual(sm["toc"]["rows"], 4)
        self.assertEqual(sm["entity_index"]["rows"], 3)
        self.assertEqual(sm["counts"]["chunks"], 5)
        # --- metin dosyaları + eval ---
        self.assertIn(f"- {Y_BIR} s.2 iyi", okunacak_metin(h / "outputs" / "testler" / "hibrit_eval.md"))
        self.assertIn(f"- {Y_IKI} s.1", okunacak_metin(h / "outputs" / "testler" / "hibrit_eval.md"))
        self.assertIn(f"- {S_UC} s.3", okunacak_metin(h / "outputs" / "testler" / "hibrit_eval.md"))
        q = okunacak_metin(h / "eval" / "questions.yaml")
        self.assertIn(f"kaynak_eser: {Y_BIR} (biri)", q)
        self.assertIn(f"kaynak_eser: {S_UC}", q)
        self.assertEqual(ozet["uygulama"].ek["eval_ayrilan"],
                         [{"id": "q2", "alan": "kaynak_eser", "slug": S_UC}])
        csv_t = okunacak_metin(h / "outputs" / "logs" / "pdf_durum.csv")
        self.assertIn(f"{Y_BIR}.pdf", csv_t)
        self.assertIn(f"https://example.org/{Y_BIR}.pdf", csv_t)
        self.assertNotIn(f"{S_BIR}.pdf", csv_t)
        mk = okunacak_metin(h / "outputs" / "logs" / "marker_run.csv")
        self.assertIn(f"{Y_BIR},0.2,ok", mk)
        self.assertIn(f"{S_UC},0.3,ok", mk)
        my = okunacak_metin(h / "sources" / "manifest.yaml")
        self.assertIn(f"file: {Y_BIR}.pdf", my)
        self.assertEqual(okunacak_metin(h / "SPACE_GUIDE.md"), "# Space Guide\n\nBu petek 4 eser içerir.\n")
        # --- ayrılan eser sources/ayrilan altında + gerekçe ---
        ay = h / "sources" / "ayrilan" / S_UC
        self.assertTrue((ay / "cleaned" / f"{S_UC}.md").is_file())
        self.assertTrue((ay / "cleaned" / f"{S_UC}_meta.json").is_file())
        self.assertTrue((ay / "raw" / f"{S_UC}.pdf").is_file())
        self.assertTrue((ay / "index" / f"{S_UC}.npy").is_file())
        self.assertTrue((ay / "index" / f"{S_UC}.meta.jsonl").is_file())
        self.assertTrue((ay / "index" / f"{S_UC}.stamp.json").is_file())
        self.assertIn("konu dışı test eseri", okunacak_metin(ay / "NEDEN.md"))
        neden = json.loads(okunacak_metin(ay / "neden.json"))
        self.assertEqual(neden["slug"], S_UC)
        self.assertEqual(neden["gerekce"], "konu dışı test eseri")
        self.assertEqual(neden["karar"], "ayir")
        for p in (h / "cleaned" / S_UC, h / "sources" / "raw" / f"{S_UC}.pdf", h / "index" / "vector" / f"{S_UC}.npy"):
            self.assertFalse(p.exists())
        # --- yedek ---
        bak = Path(ozet["bak_dir"])
        self.assertTrue(bak.is_dir())
        self.assertTrue((bak / "TASIMA.json").is_file())
        tasima = json.loads(okunacak_metin(bak / "TASIMA.json"))
        self.assertEqual(tasima["esleme"], self.esleme)
        self.assertEqual(tasima["ayrilan"], self.ayrilan)
        self.assertIn("manifest.json", tasima["yedeklenen"])
        self.assertIn(S_BIR, okunacak_metin(bak / "manifest.json"))  # yedek orijinal içerik
        self.assertTrue((bak / "index" / "vector" / "_all.meta.jsonl").is_file())
        self.assertTrue((bak / "tasinan" / "cleaned" / S_BIR / f"{S_BIR}.md").is_file())
        self.assertTrue(any(t[2] == "ham" for t in tasima["tasinan"]))
        # cleaned md içeriği korunur (tazelik damgası md_sha1 geçerli kalsın diye); yalnız başlık satırı eski slug'dır
        self.assertTrue(okunacak_metin(h / "cleaned" / Y_BIR / f"{Y_BIR}.md").startswith(f"# {S_BIR}\n"))
        # --- iz kalmadı: eski slug'lar (eski-bir/eski-iki) cleaned md, ayrılan ve yedek dışında hiçbir yerde yok ---
        for p in sorted(h.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(h).as_posix()
            if (rel.startswith("sources/ayrilan/") or rel.startswith("outputs/logs/_bak_tasima_")
                    or rel.startswith("cleaned/")):
                continue
            veri = p.read_bytes()
            if p.suffix.lower() in (".pdf", ".npy", ".png", ".jpeg"):
                continue
            self.assertNotIn(S_BIR.encode(), veri, rel)
            self.assertNotIn(S_IKI.encode(), veri, rel)

    def test_tekrar_uygulama_idempotent(self):
        ozet1, _ = self._calistir(uygula=True, lexical_kur=False)
        self.assertTrue(ozet1["uygulandi"])
        once = snapshot(self.hive)
        ozet2, metin = self._calistir(uygula=True, lexical_kur=False)
        self.assertFalse(ozet2["uygulandi"])
        self.assertFalse(ozet2["degisiklik_var"])
        self.assertIn("zaten uygulanmış", metin)
        self.assertEqual(snapshot(self.hive), once)

    def test_lexical_yeniden_kurulur(self):
        ozet, metin = self._calistir(uygula=True, lexical_kur=True)
        self.assertTrue(ozet["uygulandi"])
        db = self.hive / "index" / "lexical.sqlite"
        self.assertTrue(db.is_file(), metin)
        con = sqlite3.connect(str(db))
        try:
            n = con.execute("select count(*) from chunks").fetchone()[0]
            kitaplar = {r[0] for r in con.execute("select distinct book from chunks")}
            nf = con.execute("select count(*) from chunks_fts").fetchone()[0]
        finally:
            con.close()
        self.assertEqual(n, 5)
        self.assertEqual(nf, 5)
        self.assertEqual(kitaplar, {Y_BIR, Y_IKI, S_DOK})

    def test_kimlikler_json_ile_esleme_ve_ayrilan_bulunur(self):
        h = self.hive
        sha_bir = km.sha256_file(h / "sources" / "raw" / f"{S_BIR}.pdf")
        sha_iki = km.sha256_file(h / "sources" / "raw" / f"{S_IKI}.pdf")
        kim = self.tmp / "kimlikler.json"
        yaz_json(kim, {
            "surum": 1,
            "eserler": {
                Y_BIR: {"slug": Y_BIR, "baslik": "Yeni Bir", "yazar": "Yazar Bir", "yil": 2001, "surum": None,
                        "sha256": sha_bir, "kaynak_adresi": None, "kullanim": "mevcut", "kanit_sayfa": 1, "durum": "dogrulandi"},
                Y_IKI: {"slug": Y_IKI, "baslik": "Yeni Iki", "yazar": "Yazar Iki", "yil": 2002, "surum": None,
                        "sha256": sha_iki, "kaynak_adresi": None, "kullanim": "mevcut", "kanit_sayfa": 1, "durum": "dogrulandi"},
                S_UC: {"slug": S_UC, "baslik": "Eski Uc", "yazar": "Yazar Uc", "yil": 2003, "surum": None,
                       "sha256": None, "kaynak_adresi": None, "kullanim": "mevcut", "kanit_sayfa": 1, "durum": "reddedildi"},
            },
            "ayrilan": {S_UC: "kimlikler gerekçesi"},
        })
        # varsayılanlar + kimlikler: fixture'daki 4 eser için doğru eşleme/ayrılan çıkar
        esleme, ayrilan, kaynak = kt.kaynaklari_coz(h, kimlikler_dosya=str(kim))
        self.assertEqual(esleme.get(S_BIR), Y_BIR)
        self.assertEqual(esleme.get(S_IKI), Y_IKI)
        self.assertEqual(kaynak.get(S_BIR), "kimlikler(sha256)")
        self.assertIn(S_UC, ayrilan)
        # gömülü tablodan gelen ama fixture'da olmayan slug'lar atlanır, hata olmaz
        satirlar = []
        ozet = kt.calistir(h, esleme=esleme, ayrilan=ayrilan, uygula=True, lexical_kur=False, log=satirlar.append)
        self.assertTrue(ozet["uygulandi"])
        self.assertTrue((h / "cleaned" / Y_BIR / f"{Y_BIR}.md").is_file())
        self.assertTrue((h / "sources" / "ayrilan" / S_UC / "NEDEN.md").is_file())
        self.assertIn("kimlikler gerekçesi", okunacak_metin(h / "sources" / "ayrilan" / S_UC / "NEDEN.md"))
        # sadece --esleme: ayrılan yok, kimlikler yoksa gömülü ayrılan uygulanmaz
        esleme2, ayrilan2, _ = kt.kaynaklari_coz(h, esleme_dosya=None, kimlikler_dosya=None)
        self.assertEqual(len(esleme2), 16)
        self.assertEqual(len(ayrilan2), 6)

    def test_ayrilan_dosya_liste_ve_esleme_json(self):
        es = self.tmp / "esleme.json"
        yaz_json(es, {S_BIR: Y_BIR, S_IKI: Y_IKI})
        ay = self.tmp / "ayrilan.json"
        yaz_json(ay, {S_UC: "dosyadan gerekçe"})
        esleme, ayrilan, _ = kt.kaynaklari_coz(self.hive, esleme_dosya=str(es), ayrilan_dosya=str(ay))
        self.assertEqual(esleme, {S_BIR: Y_BIR, S_IKI: Y_IKI})
        self.assertEqual(ayrilan, {S_UC: "dosyadan gerekçe"})
        # --ayrilan listesi varsayılan gerekçeyi bilinen slug için kullanır
        esleme2, ayrilan2, _ = kt.kaynaklari_coz(
            self.hive, esleme_dosya=str(es), ayrilan_liste="probabilistic-robotics,kalman-filtering-theory-and-practice")
        self.assertEqual(set(ayrilan2), {"probabilistic-robotics", "kalman-filtering-theory-and-practice"})
        self.assertIn("olasılık", ayrilan2["probabilistic-robotics"])
        # ayrılan-dosya listesi biçimi (string listesi)
        ay2 = self.tmp / "ayrilan_liste.json"
        yaz_json(ay2, [{"slug": S_UC, "gerekce": "liste gerekçesi"}])
        esleme3, ayrilan3, _ = kt.kaynaklari_coz(self.hive, esleme_dosya=str(es), ayrilan_dosya=str(ay2))
        self.assertEqual(ayrilan3, {S_UC: "liste gerekçesi"})

    def test_hatali_girdiler(self):
        with self.assertRaises(ValueError):
            kt._dogrula({"a-b": "c-d", "x-y": "c-d"}, {})
        with self.assertRaises(ValueError):
            kt._dogrula({"a-b": "a-b"}, {})
        with self.assertRaises(ValueError):
            kt._dogrula({"a-b": "c-d"}, {"a-b": "gerekce"})
        with self.assertRaises(ValueError):
            kt._dogrula({"Buyuk-Harf": "c-d"}, {})
        with self.assertRaises(FileNotFoundError):
            kt.calistir(self.tmp / "olmayan-petek", esleme={}, ayrilan={}, log=lambda *_: None)
        # çakışma: eski ve yeni cleaned dizini ikisi de var
        (self.hive / "cleaned" / Y_BIR).mkdir()
        (self.hive / "cleaned" / Y_BIR / f"{Y_BIR}.md").write_text("x", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            kt.calistir(self.hive, esleme=self.esleme, ayrilan={}, log=lambda *_: None)
        # CLI: hata kodu 2
        with contextlib.redirect_stdout(io.StringIO()):
            rc = kt.main([str(self.hive), "--esleme", str(self._bozuk_esleme())])
        self.assertEqual(rc, 2)

    def _bozuk_esleme(self):
        p = self.tmp / "bozuk.json"
        yaz_json(p, {"a-b": "ayni-slug", "c-d": "ayni-slug"})
        return p

    def test_cli_kuru_calisir_ve_rapor_yazar(self):
        es = self.tmp / "esleme.json"
        yaz_json(es, self.esleme)
        ay = self.tmp / "ayrilan.json"
        yaz_json(ay, self.ayrilan)
        rapor = self.tmp / "rapor.txt"
        once = snapshot(self.hive)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = kt.main([str(self.hive), "--esleme", str(es), "--ayrilan-dosya", str(ay), "--rapor", str(rapor)])
        self.assertEqual(rc, 0)
        self.assertEqual(snapshot(self.hive), once)  # kuru: petek değişmedi
        self.assertIn("KURU ÇALIŞMA", buf.getvalue())
        self.assertIn("KURU ÇALIŞMA", okunacak_metin(rapor))


if __name__ == "__main__":
    unittest.main()

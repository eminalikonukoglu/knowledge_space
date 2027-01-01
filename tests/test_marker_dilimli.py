# -*- coding: utf-8 -*-
"""KOVAN - marker_dilimli (dilimli OCR araci) birim testleri.

Model / GPU / Docker GEREKTIRMEZ: yalnizca saf fonksiyonlar (aralik hesabi,
sayfa ayirici cozumleme, KOVAN sayfa isareti uretme/normallestirme, dilim
birlestirme, bos dilim, RAM plani, mod secimi) ve `--help` / hatali cagri
cikis kodlari test edilir.

Kosu: python -m unittest tests.test_marker_dilimli -v
"""
import contextlib
import csv
import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

# Test surecinde kovan_paths RAM bekcisi baslamasin (limit .env'den gelebilir).
os.environ.setdefault("KOVAN_RAM_LIMIT_BEKCI", "0")

import marker_dilimli as md  # noqa: E402
import marker_runner as mr  # noqa: E402

# Testler bu PC'de o sırada çalışan gerçek tarama sunucusunu kapatmasın: paylaşım yalnız onu sınayan testte açılır.
os.environ.setdefault("SURYA_INFERENCE_KEEP_ALIVE", "1")
KENDI_SUNUCUSU_YOK = {k: "" for k in ("SURYA_INFERENCE_URL", "SURYA_INFERENCE_PORT", "SURYA_INFERENCE_KEEP_ALIVE",
                                      "SURYA_INFERENCE_BACKEND", *mr.OCR_SUNUCU_ENV)}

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


# ---------------------------------------------------------------------------
# marker_runner: tazelik, log semasi, native kalite kapisi, OCR plani, --kuru-kosu
# (GPU/OCR/model GEREKTIRMEZ; subprocess.run testlerde cagrilmaz)
# ---------------------------------------------------------------------------
def _minimal_pdf(metin: str = "KOVAN test", sayfa: int = 1) -> bytes:
    """Stdlib ile gecerli, kucuk bir PDF uretir (pypdf okuyabilir)."""
    out = bytearray(b"%PDF-1.4\n")
    offsets = {}

    def add(num: int, body: bytes) -> None:
        offsets[num] = len(out)
        out.extend(f"{num} 0 obj\n".encode("ascii"))
        out.extend(body)
        out.extend(b"\nendobj\n")

    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(sayfa))
    add(1, b"<< /Type /Catalog /Pages 2 0 R >>")
    add(2, f"<< /Type /Pages /Kids [{kids}] /Count {sayfa} >>".encode("ascii"))
    add(3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for i in range(sayfa):
        page_num, cont_num = 4 + 2 * i, 5 + 2 * i
        add(page_num, (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                       f"/Contents {cont_num} 0 R /Resources << /Font << /F1 3 0 R >> >> >>").encode("ascii"))
        stream = f"BT /F1 12 Tf 72 720 Td (Sayfa {i + 1}: {metin}) Tj ET".encode("ascii")
        add(cont_num, b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n"
            + stream + b"\nendstream")
    xref = len(out)
    max_num = 3 + 2 * sayfa
    out.extend(f"xref\n0 {max_num + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for num in range(1, max_num + 1):
        out.extend(f"{offsets[num]:010d} 00000 n \n".encode("ascii"))
    out.extend(f"trailer\n<< /Size {max_num + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("ascii"))
    return bytes(out)


def _iyi_sayfalar(n=15):
    paragraf = (
        "The theory of flight dynamics describes how an aircraft responds to control inputs and "
        "disturbances in the atmosphere. Engineers use mathematical models to study stability, "
        "control and performance over a wide range of operating conditions. The equations of "
        "motion are written in body axes and then linearised about a trim state for analysis. "
        "Wind tunnel tests and flight test data are used to validate the models before release. ")
    return [paragraf * 2 for _ in range(n)]


def _coken_deneme(pdf, zorla=False):
    if "cokme" in pdf.name:
        os._exit(9)
    return "native-ok", {"uygun": True}, 1, 0.1


def _bozuk_sayfalar(n=15, adet=8):
    """Karisik buyuk/kucuk harfli, tekil (hapax) bozuk OCR token'lariyla dolu sayfalar."""
    sayfalar = []
    for s in range(n):
        tokenlar = []
        for k in range(adet):
            i = s * adet + k
            tokenlar.append("PREsaples" + chr(65 + i % 26) + chr(97 + (i // 26) % 26) + "x")
            tokenlar.append("AEROELASTICn" + chr(66 + i % 24) + chr(97 + (i // 24) % 26) + "y")
        dolgu = " ".join(["the data model value result"] * 24)
        sayfalar.append(" ".join(tokenlar) + " " + dolgu)
    return sayfalar


def _fitz_yukle():
    """PyMuPDF (pymupdf/fitz) modülü; yoksa None."""
    try:
        import pymupdf as fitz  # yeni ad
        return fitz
    except Exception:
        try:
            import fitz
            return fitz
        except Exception:
            return None


def _png_uret(yol: Path, w=160, h=100, renk=(200, 30, 30)):
    from PIL import Image
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (w, h), renk).save(yol, "PNG")
    return yol


def _yapi_pdf_uret(pdf: Path, png: Path, *, tablo=True, gorsel_sayfalari=(1,),
                   ikinci_sayfa=True):
    """fitz ile çizgili 3x2 tablo ve/veya PNG görsel içeren küçük test PDF'i üretir."""
    fitz = _fitz_yukle()
    if fitz is None:
        raise unittest.SkipTest("PyMuPDF (fitz/pymupdf) yok")
    pdf = Path(pdf)
    pdf.parent.mkdir(parents=True, exist_ok=True)
    if not Path(png).is_file():
        _png_uret(Path(png))
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 60), "Yapi testi", fontsize=14)
    if tablo:
        x0, y0, cw, ch, satir_s, sutun_s = 72, 100, 150, 28, 3, 2
        for r in range(satir_s + 1):
            page.draw_line((x0, y0 + r * ch), (x0 + sutun_s * cw, y0 + r * ch),
                           color=(0, 0, 0), width=1)
        for c in range(sutun_s + 1):
            page.draw_line((x0 + c * cw, y0), (x0 + c * cw, y0 + satir_s * ch),
                           color=(0, 0, 0), width=1)
        veri = [["Ad", "Deger"], ["Alfa", "12.5"], ["Beta", "7"]]
        for r, satir in enumerate(veri):
            for c, hucre in enumerate(satir):
                page.insert_text((x0 + c * cw + 5, y0 + r * ch + 19), hucre, fontsize=11)
    if 1 in gorsel_sayfalari:
        page.insert_image(fitz.Rect(72, 220, 232, 320), filename=str(png))
    if ikinci_sayfa:
        p2 = doc.new_page(width=595, height=842)
        p2.insert_text((72, 60), "Ikinci sayfa duz metin", fontsize=12)
        if 2 in gorsel_sayfalari:
            p2.insert_image(fitz.Rect(72, 120, 232, 220), filename=str(png))
    doc.save(str(pdf))
    doc.close()
    return pdf


class YapiCikarimTest(unittest.TestCase):
    """native_extract: pdfplumber tabloları + pypdf gömülü görselleri + tasvir (mock)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_mr_yapi_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "space"
        self.clean = self.root / "cleaned"
        self.slug = "yapikitap"
        self.pdf = self.tmp / f"{self.slug}.pdf"
        self.png = self.tmp / "kutu.png"
        self.patches = [
            mock.patch.object(mr, "ROOT", self.root),
            mock.patch.object(mr, "CLEAN", self.clean),
            mock.patch.object(mr, "RAW", self.root / "sources" / "raw"),
            mock.patch.object(mr, "LOG", self.root / "outputs" / "logs" / "marker_run.csv"),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.tasvir_cagrilari = []

        def _fake_aciklama(yol):
            self.tasvir_cagrilari.append(Path(yol))
            if self.tasvir_sonuc is not None:
                return self.tasvir_sonuc
            return {"metin": "Kirmizi dikdortgen\ntest gorseli.", "hata": None, "meta": {}}

        self.tasvir_sonuc = None
        self.fake_gorsel = types.SimpleNamespace(aciklama_uret=_fake_aciklama)
        p = mock.patch.dict(sys.modules, {"gorsel_donustur": self.fake_gorsel})
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.dict(os.environ, {
            "KOVAN_GOMULU_GORSEL_TASVIR": "1", "KOVAN_GOMULU_GORSEL_MAX": "40"})
        p.start()
        self.addCleanup(p.stop)

    def _md(self):
        return (self.clean / self.slug / f"{self.slug}.md").read_text(encoding="utf-8")

    def _fig_dir(self):
        return self.root / "sources" / "figures" / self.slug

    def test_tablolari_md_saf(self):
        rows = [
            ["Ad", "Deger"],
            ["", "", ""],                       # boş satır atılır
            ["Alfa", "12.5|7\nyeni satir"],     # | kaçırılır, \n boşluk olur
            ["Beta", None],
        ]
        beklenen = ("| Ad | Deger |\n"
                    "| --- | --- |\n"
                    "| Alfa | 12.5\\|7 yeni satir |\n"
                    "| Beta |  |")
        self.assertEqual(mr.tablolari_md(rows), beklenen)
        self.assertEqual(mr.tablolari_md([]), "")
        self.assertEqual(mr.tablolari_md([["a", "b"]]), "")            # tek satır
        self.assertEqual(mr.tablolari_md([["a"], ["b"]]), "")          # tek sütun
        self.assertEqual(mr.tablolari_md([[None, None], ["", " "]]), "")  # boş tablo
        # eksik hücreler genişliğe tamamlanır; başlıktan önceki boş satır atlanır
        self.assertEqual(mr.tablolari_md([["", ""], ["x", "y"], ["z"]]),
                         "| x | y |\n| --- | --- |\n| z |  |")

    def test_yarim_karakterli_metin_yazilir(self):
        """PDF'ten yarım (surrogate) gelen karakter dosya yazımını düşürüp eseri OCR'a yollamaz."""
        mr.native_extract(self.pdf, ["hiz \ud835\udc65 ve eşsiz \ud835 kalan ğüş"])
        self.assertIn("hiz \U0001d465 ve eşsiz \ufffd kalan ğüş", mr.out_md(self.pdf).read_text(encoding="utf-8"))

    def test_pdfplumber_tablolari_ve_native_extract_pipe_tablo(self):
        _yapi_pdf_uret(self.pdf, self.png, tablo=True, gorsel_sayfalari=())
        tablolar = mr.tablolari_cikar(self.pdf)
        self.assertEqual(len(tablolar), 2)
        self.assertEqual(tablolar[0], [[["Ad", "Deger"], ["Alfa", "12.5"], ["Beta", "7"]]])
        mr.native_extract(self.pdf)
        md = self._md()
        self.assertIn("<!-- s.1 -->", md)
        self.assertIn("Yapi testi", md)
        self.assertIn("### Tablolar", md)
        self.assertIn("| Ad | Deger |", md)
        self.assertIn("| --- | --- |", md)
        self.assertIn("| Alfa | 12.5 |", md)
        self.assertIn("| Beta | 7 |", md)
        # tablo sayfa 1'in sonunda; sayfa 2'de tablo bölümü yok
        s1, s2 = md.split("<!-- s.2 -->")
        self.assertIn("### Tablolar", s1)
        self.assertNotIn("### Tablolar", s2)
        self.assertNotIn("Görsel", md)

    def test_pdfplumber_yoksa_veya_hataliysa_metin_aynen_kalir(self):
        _yapi_pdf_uret(self.pdf, self.png, tablo=True, gorsel_sayfalari=())
        with mock.patch.dict(sys.modules, {"pdfplumber": None}):
            self.assertEqual(mr.tablolari_cikar(self.pdf), [])
            mr.native_extract(self.pdf)
        md = self._md()
        self.assertIn("Yapi testi", md)
        self.assertIn("<!-- s.1 -->", md)
        self.assertNotIn("### Tablolar", md)
        self.assertNotIn("| Ad |", md)

    def test_gorsel_cikarilir_ve_tasvirli_md_yazilir(self):
        _yapi_pdf_uret(self.pdf, self.png, tablo=True, gorsel_sayfalari=(1,))
        mr.native_extract(self.pdf)
        md = self._md()
        hedef = self._fig_dir() / "s1_g1.png"
        self.assertTrue(hedef.is_file())
        self.assertEqual(hedef.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(self.tasvir_cagrilari, [hedef])
        self.assertIn(f"**Görsel s1-g1:** (160x100, sources/figures/{self.slug}/s1_g1.png) "
                      "— Kirmizi dikdortgen test gorseli.", md)
        self.assertNotIn("[görsel:", md)
        # hem tablo hem görsel aynı sayfa bloğunda
        self.assertIn("### Tablolar", md)
        self.assertLess(md.index("### Tablolar"), md.index("**Görsel s1-g1:**"))

    def test_gorsel_tasvirleri_birlikte_istenir_yerine_yazilir(self):
        _yapi_pdf_uret(self.pdf, self.png, tablo=False, gorsel_sayfalari=(1, 2))
        bulusma = threading.Barrier(2, timeout=20)              # ikisi aynı anda beklemezse zaman aşımına düşer

        def tasvir(yol):
            bulusma.wait()
            return "Tasvir " + Path(yol).stem
        with mock.patch.object(mr, "_gorsel_tasvir_uret", tasvir):
            mr.native_extract(self.pdf)
        s1, s2 = self._md().split("<!-- s.2 -->")
        self.assertIn("— Tasvir s1_g1", s1)
        self.assertIn("— Tasvir s2_g1", s2)

    def test_gorsel_tasvir_kapali_env_fallback(self):
        _yapi_pdf_uret(self.pdf, self.png, gorsel_sayfalari=(1,))
        with mock.patch.dict(os.environ, {"KOVAN_GOMULU_GORSEL_TASVIR": "0"}):
            mr.native_extract(self.pdf)
        md = self._md()
        self.assertTrue((self._fig_dir() / "s1_g1.png").is_file())
        self.assertEqual(self.tasvir_cagrilari, [])
        self.assertIn("[görsel: s1-g1 (160x100)]", md)
        self.assertNotIn("**Görsel", md)

    def test_gorsel_tasvir_max_kitap_basina(self):
        _yapi_pdf_uret(self.pdf, self.png, gorsel_sayfalari=(1, 2))
        with mock.patch.dict(os.environ, {"KOVAN_GOMULU_GORSEL_MAX": "1"}):
            mr.native_extract(self.pdf)
        md = self._md()
        self.assertEqual(len(self.tasvir_cagrilari), 1)
        self.assertTrue((self._fig_dir() / "s1_g1.png").is_file())
        self.assertTrue((self._fig_dir() / "s2_g1.png").is_file())
        self.assertEqual(md.count("**Görsel s1-g1:**"), 1)
        self.assertIn("[görsel: s2-g1 (160x100)]", md)
        self.assertNotIn("**Görsel s2-g1:**", md)

    def test_gorsel_tasvir_hatasi_fallback(self):
        _yapi_pdf_uret(self.pdf, self.png, gorsel_sayfalari=(1,))
        self.tasvir_sonuc = {"metin": "", "hata": "API yok", "meta": {}}
        mr.native_extract(self.pdf)
        md = self._md()
        self.assertEqual(len(self.tasvir_cagrilari), 1)
        self.assertIn("[görsel: s1-g1 (160x100)]", md)
        self.assertNotIn("**Görsel", md)

    def test_gorsel_modulu_yoksa_fallback(self):
        _yapi_pdf_uret(self.pdf, self.png, gorsel_sayfalari=(1,))
        with mock.patch.dict(sys.modules, {"gorsel_donustur": None}):
            mr.native_extract(self.pdf)
        md = self._md()
        self.assertIn("[görsel: s1-g1 (160x100)]", md)
        self.assertTrue((self._fig_dir() / "s1_g1.png").is_file())

    def test_cok_kucuk_gorsel_atlanir(self):
        kucuk = _png_uret(self.tmp / "kucuk.png", w=32, h=32)
        _yapi_pdf_uret(self.pdf, kucuk, gorsel_sayfalari=(1,))
        mr.native_extract(self.pdf)
        md = self._md()
        self.assertEqual(self.tasvir_cagrilari, [])
        self.assertFalse(self._fig_dir().exists())
        self.assertNotIn("Görsel", md)
        self.assertNotIn("[görsel:", md)

    def test_gorsel_tasvir_gizlilik_redaksiyonu(self):
        # Tasvir metni gizlilik süzgecinden geçer (ham sahte anahtar md'ye yazılmaz).
        _yapi_pdf_uret(self.pdf, self.png, gorsel_sayfalari=(1,))
        sahte = "AKIA" + "Z7Q2LMN4PQR8STUV"
        self.tasvir_sonuc = {"metin": f"Gorselde anahtar var: {sahte}", "hata": None, "meta": {}}
        mr.native_extract(self.pdf)
        md = self._md()
        self.assertNotIn(sahte, md)
        self.assertIn("[REDACTED:AWS_AKIA]", md)
        self.assertIn("**Görsel s1-g1:**", md)


class MarkerRunnerTazelikTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_mr_"))
        self.raw = self.tmp / "sources" / "raw"
        self.clean = self.tmp / "cleaned"
        self.logs = self.tmp / "outputs" / "logs"
        for d in (self.raw, self.clean, self.logs):
            d.mkdir(parents=True)
        self.patches = [
            mock.patch.object(mr, "ROOT", self.tmp),
            mock.patch.object(mr, "RAW", self.raw),
            mock.patch.object(mr, "CLEAN", self.clean),
            mock.patch.object(mr, "LOG", self.logs / "marker_run.csv"),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _pdf_md(self, slug="kitap", pdf_mtime=None, md_mtime=None, md_bytes=b"# kitap\n"):
        pdf = self.raw / f"{slug}.pdf"
        pdf.write_bytes(b"%PDF-1.4\n")
        md = self.clean / slug / f"{slug}.md"
        if md_bytes is not None:
            md.parent.mkdir(parents=True, exist_ok=True)
            md.write_bytes(md_bytes)
        if pdf_mtime is not None:
            os.utime(pdf, (pdf_mtime, pdf_mtime))
        if md_bytes is not None and md_mtime is not None:
            os.utime(md, (md_mtime, md_mtime))
        return pdf, md

    def test_done_tazelik_eski_md_bitti_sayilmaz(self):
        pdf, _md = self._pdf_md(pdf_mtime=2000, md_mtime=1000)       # md eski
        self.assertFalse(mr.done(pdf))
        pdf2, _md2 = self._pdf_md("guncel", pdf_mtime=1000, md_mtime=2000)
        self.assertTrue(mr.done(pdf2))
        pdf3, _md3 = self._pdf_md("esit", pdf_mtime=1500, md_mtime=1500)
        self.assertTrue(mr.done(pdf3))                                # esitlik kabul
        pdf4, _md4 = self._pdf_md("bos", pdf_mtime=1000, md_mtime=2000, md_bytes=b"")
        self.assertFalse(mr.done(pdf4))                               # bos md bitti sayilmaz
        pdf5, _ = self._pdf_md("yok", pdf_mtime=1000, md_bytes=None)
        self.assertFalse(mr.done(pdf5))

    def test_done_bayat_md_log_ok_olsa_da_false(self):
        pdf, _md = self._pdf_md(pdf_mtime=2000, md_mtime=1000)
        mr.LOG.write_text("file,minutes,status\nkitap,0.2,native-ok (kare/sayfa 900)\n",
                          encoding="utf-8")
        self.assertFalse(mr.done(pdf))                                # bayat md kabul edilmez
        pdf2, _ = self._pdf_md("loglu", pdf_mtime=1000, md_bytes=None)
        mr.LOG.write_text(mr.LOG.read_text(encoding="utf-8")
                          + "loglu,0.2,native-ok (kare/sayfa 900)\n", encoding="utf-8")
        self.assertTrue(mr.done(pdf2))                                # md yoksa eski log davranisi

    def test_log_ok_baslik_farkindalikli_ve_cikti_yok_hata(self):
        mr.LOG.write_text(
            "file,pages,minutes,status\n"
            "eski4,10,1.2,native-ok (kare/sayfa 800)\n"
            "yeni3,0.4,marker-ok\n"
            "hata3,0.4,cikti-yok rc=1\n"
            "zaman,1.0,timeout\n"
            "kismi,0.5,dilimli-kismi rc=2\n"
            "limit,0.1,limit-yetersiz (gerekli ~9.1 GB > limit 4 GB)\n",
            encoding="utf-8")
        self.assertTrue(mr._log_ok("eski4"))
        self.assertTrue(mr._log_ok("yeni3"))
        self.assertFalse(mr._log_ok("hata3"))          # "ok" in "cikti-yok" YANLISI duzeltildi
        self.assertFalse(mr._log_ok("zaman"))
        self.assertFalse(mr._log_ok("kismi"))
        self.assertFalse(mr._log_ok("limit"))
        self.assertFalse(mr._log_ok("olmayan"))
        self.assertFalse(mr._basarili_mi("cikti-yok rc=1"))
        self.assertTrue(mr._basarili_mi("native-ok (kare/sayfa 800)"))
        self.assertTrue(mr._basarili_mi("marker-ok"))
        self.assertTrue(mr._basarili_mi("dilimli-ok"))
        self.assertFalse(mr._basarili_mi(""))

    def test_log_hazirla_tutarli_sema_ve_yedek(self):
        mr.LOG.write_text("file,pages,minutes,status\neski,10,1.0,native-ok\n", encoding="utf-8")
        mr._log_hazirla(mr.LOG)
        ilk = mr.LOG.read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(ilk, "file,minutes,status")
        yedekler = list(self.logs.glob("marker_run_eski_*.csv"))
        self.assertEqual(len(yedekler), 1)
        self.assertIn("eski,10,1.0,native-ok", yedekler[0].read_text(encoding="utf-8"))
        # tutarli baslikli dosyaya dokunulmaz
        mr.LOG.write_text("file,minutes,status\na,1.0,ok\n", encoding="utf-8")
        mr._log_hazirla(mr.LOG)
        self.assertEqual(mr.LOG.read_text(encoding="utf-8"), "file,minutes,status\na,1.0,ok\n")


class NativeKaliteTest(unittest.TestCase):
    def test_iyi_metin_uygun(self):
        m = mr.metin_skoru(_iyi_sayfalar())
        self.assertTrue(m["uygun"], m["neden"])
        self.assertGreaterEqual(m["kar_sayfa"], mr.MIN_KAR_SAYFA)
        self.assertEqual(m["skor"], m["kar_sayfa"])
        self.assertLessEqual(m["karisik_duzeltilmis"], mr.MAX_KARISIK_TEKIL_ORANI)
        self.assertIn("uygun", m["neden"])

    def test_bozuk_ocr_metni_red(self):
        m = mr.metin_skoru(_bozuk_sayfalar())
        self.assertFalse(m["uygun"])
        self.assertGreater(m["kar_sayfa"], mr.MIN_KAR_SAYFA)        # kare/sayfa tek basina yetmez
        self.assertGreater(m["karisik_duzeltilmis"], mr.MAX_KARISIK_TEKIL_ORANI)
        self.assertIn("bozuk-OCR", m["neden"])

    def test_uzun_token_orani_esigi_red(self):
        sayfalar = _iyi_sayfalar()
        uzunlar = " ".join(("abcdefghijklmnopqrstuvwxyz"[k % 26] + "x" * 24) for k in range(140))
        sayfalar = [p + " " + uzunlar for p in sayfalar]
        m = mr.metin_skoru(sayfalar)
        self.assertFalse(m["uygun"])
        self.assertGreater(m["uzun22"], mr.MAX_UZUN_TOKEN_ORANI)
        self.assertIn("uzun-token", m["neden"])

    def test_uzun_birlesik_camelcase_yanlis_pozitif_yapmaz(self):
        # Boşluksuz birleşik yazım (CamelCase) uzun token sayısıyla dengelenir; NASA PDF'i gibi.
        sayfalar = _iyi_sayfalar()
        for i in range(15):
            sayfalar[i] += f" moredetailedblockdiagramappearsinthe{chr(65 + i)}ppendix"
        m = mr.metin_skoru(sayfalar)
        self.assertTrue(m["uygun"], m["neden"])
        self.assertGreater(m["karisik_tekil"], 0)
        self.assertEqual(m["karisik_duzeltilmis"], 0.0)

    def test_kisa_ve_bos_metin_uygun_degil(self):
        m = mr.metin_skoru([])
        self.assertFalse(m["uygun"])
        self.assertEqual(m["skor"], 0.0)
        self.assertIn("metin-yok", m["neden"])
        m2 = mr.metin_skoru(["kisa metin"])
        self.assertFalse(m2["uygun"])
        self.assertIn("metin-cok-kisa", m2["neden"])

    def test_native_kalite_pdf_sarmalayici(self):
        pdf = Path("sentetik.pdf")
        with mock.patch.object(mr, "extract_pages", return_value=_iyi_sayfalar()):
            uygun, skor, neden = mr.native_kalite(pdf)
        self.assertTrue(uygun)
        self.assertGreaterEqual(skor, 600.0)
        self.assertIn("uygun", neden)
        with mock.patch.object(mr, "extract_pages", return_value=_bozuk_sayfalar()):
            uygun2, skor2, neden2 = mr.native_kalite(pdf)
        self.assertFalse(uygun2)
        self.assertIn("bozuk-OCR", neden2)
        with mock.patch.object(mr, "extract_pages", side_effect=RuntimeError("patlak")):
            uygun3, skor3, neden3 = mr.native_kalite(pdf)
        self.assertFalse(uygun3)
        self.assertEqual(skor3, 0.0)
        self.assertIn("extract-hata", neden3)


class OcrPlaniTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_mr_plan_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.object(mr, "CLEAN", self.tmp / "cleaned")
        p.start()
        self.addCleanup(p.stop)

    def test_ram_yeterli_kucuk_pdf_marker_single(self):
        pdf = self.tmp / "kucuk.pdf"
        plan = mr.ocr_plani(pdf, 10, bos_gb=8.0, limit_gb=4.0, marker_exe="marker_single")
        self.assertEqual(plan["yol"], "marker_single")
        self.assertEqual(plan["cmd"][0], "marker_single")
        self.assertIn("--output_dir", plan["cmd"])
        self.assertIn("--output_format", plan["cmd"])
        self.assertIn("TORCH_DEVICE", plan["env"])
        self.assertNotIn("VLLM_GPU_MEMORY_UTILIZATION", plan["env"])

    def test_ram_yetersiz_marker_dilimli_komut_ve_ortam(self):
        pdf = self.tmp / "naval.pdf"
        plan = mr.ocr_plani(pdf, 420, bos_gb=2.0, limit_gb=None)
        self.assertEqual(plan["yol"], "marker_dilimli")
        self.assertIn("ram-yetersiz", plan["neden"])
        self.assertIn("buyuk-taranmis", plan["neden"])
        self.assertEqual(plan["cmd"][:2], [sys.executable, str(mr.DILIMLI)])
        self.assertEqual(plan["cmd"][2], str(pdf))
        self.assertIn("--out", plan["cmd"])
        self.assertEqual(plan["cmd"][plan["cmd"].index("--out") + 1],
                         str(self.tmp / "cleaned" / "naval" / "naval.md"))
        self.assertEqual(plan["cmd"][plan["cmd"].index("--dilim") + 1], "25")
        self.assertEqual(plan["env"]["VLLM_GPU_MEMORY_UTILIZATION"], "0.60")
        self.assertEqual(plan["env"]["SURYA_INFERENCE_PARALLEL"], "8")

    def test_limit_yetersiz_ve_bos_ram_dilimliye_yonlendirir(self):
        pdf = self.tmp / "kitap.pdf"
        plan = mr.ocr_plani(pdf, 20, bos_gb=32.0, limit_gb=1.0)
        self.assertEqual(plan["yol"], "marker_dilimli")
        self.assertIn("limit-yetersiz", plan["neden"])
        plan2 = mr.ocr_plani(pdf, 20, bos_gb=1.0, limit_gb=4.0)
        self.assertEqual(plan2["yol"], "marker_dilimli")
        self.assertIn("ram-yetersiz", plan2["neden"])

    def test_buyuk_taranmis_ram_yeterli_olsa_da_dilimli(self):
        pdf = self.tmp / "buyuk.pdf"
        plan = mr.ocr_plani(pdf, mr.BUYUK_SAYFA_ESIK, bos_gb=64.0, limit_gb=16.0)
        self.assertEqual(plan["yol"], "marker_dilimli")
        self.assertIn("buyuk-taranmis", plan["neden"])
        kucuk = mr.ocr_plani(pdf, mr.BUYUK_SAYFA_ESIK - 1, bos_gb=64.0, limit_gb=16.0,
                             marker_exe="marker_single")
        self.assertEqual(kucuk["yol"], "marker_single")

    def test_marker_dilimli_yoksa_hata(self):
        pdf = self.tmp / "kitap.pdf"
        plan = mr.ocr_plani(pdf, 420, bos_gb=2.0, dilimli_yol=self.tmp / "yok.py")
        self.assertEqual(plan["yol"], "hata")
        self.assertIsNone(plan["cmd"])
        self.assertIn("marker_dilimli yok", plan["neden"])
        plan2 = mr.ocr_plani(pdf, 120, bos_gb=64.0, limit_gb=None, dilimli_yol=self.tmp / "yok.py")
        self.assertEqual(plan2["yol"], "hata")

    def test_zorla_ocr_nedeni_ve_yol_secimi(self):
        pdf = self.tmp / "kitap.pdf"
        plan = mr.ocr_plani(pdf, 10, bos_gb=8.0, limit_gb=4.0,
                            marker_exe="marker_single", zorla=True)
        self.assertEqual(plan["yol"], "marker_single")
        self.assertIn("ocr-zorla", plan["neden"])
        plan2 = mr.ocr_plani(pdf, 420, bos_gb=2.0, limit_gb=None, zorla=True)
        self.assertEqual(plan2["yol"], "marker_dilimli")
        self.assertIn("ocr-zorla", plan2["neden"])
        self.assertIn("ram-yetersiz", plan2["neden"])
        self.assertEqual(plan2["env"]["VLLM_GPU_MEMORY_UTILIZATION"], "0.60")
        self.assertEqual(plan2["env"]["SURYA_INFERENCE_PARALLEL"], "8")


class KuruKosuTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_mr_dry_"))
        self.raw = self.tmp / "sources" / "raw"
        self.clean = self.tmp / "cleaned"
        self.logs = self.tmp / "outputs" / "logs"
        for d in (self.raw, self.clean, self.logs):
            d.mkdir(parents=True)
        self.patches = [
            mock.patch.object(mr, "ROOT", self.tmp),
            mock.patch.object(mr, "RAW", self.raw),
            mock.patch.object(mr, "CLEAN", self.clean),
            mock.patch.object(mr, "LOG", self.logs / "marker_run.csv"),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _calistir_kuru(self, env_extra):
        pdf = self.raw / "kitap.pdf"
        pdf.write_bytes(_minimal_pdf("KOVAN test", 1))
        satirlar = []
        with mock.patch.dict(os.environ, env_extra, clear=False), \
                mock.patch.object(mr, "subprocess", wraps=subprocess) as sp:
            mr.kuru_kosu([pdf], out=satirlar.append)
            sp.run.assert_not_called()       # gercek OCR/marker baslatilmaz
            sp.Popen.assert_not_called()
        return pdf, "\n".join(satirlar)

    def test_kuru_kosu_marker_single_plani_ocr_baslatmaz(self):
        _pdf, cikti = self._calistir_kuru({
            "KOVAN_MARKER_RAM_GUARD": "1", "KOVAN_RAM_LIMIT_GB": "0",
            "KOVAN_MARKER_MIN_RAM_GB": "", "KOVAN_MARKER_RAM_GUARD_DUMMY": "1"})
        # 1 sayfa + limitsiz guard: bos RAM yeterliyse marker_single; degilse dilimli.
        # Deterministik olsun diye guard kapali ikinci cagriyi asagida test ediyoruz.
        self.assertIn("PLAN: kitap", cikti)
        self.assertIn("yol: ", cikti)

    def test_kuru_kosu_ram_guard_kapali_marker_single(self):
        _pdf, cikti = self._calistir_kuru({"KOVAN_MARKER_RAM_GUARD": "0"})
        self.assertIn("yol: marker_single", cikti)
        self.assertIn("--output_dir", cikti)
        self.assertNotIn("VLLM_GPU_MEMORY_UTILIZATION", cikti)
        self.assertEqual(list(self.clean.rglob("*")), [])   # dry-run yazmaz
        self.assertFalse(mr.LOG.exists())

    def test_kuru_kosu_ram_yetersiz_marker_dilimli_komutu(self):
        _pdf, cikti = self._calistir_kuru({
            "KOVAN_MARKER_RAM_GUARD": "1", "KOVAN_RAM_LIMIT_GB": "1",
            "KOVAN_MARKER_MIN_RAM_GB": ""})
        self.assertIn("yol: marker_dilimli", cikti)
        self.assertIn("marker_dilimli.py", cikti)
        self.assertIn("--dilim 25", cikti)
        self.assertIn("VLLM_GPU_MEMORY_UTILIZATION=0.60", cikti)
        self.assertIn("SURYA_INFERENCE_PARALLEL=8", cikti)
        self.assertIn("limit-yetersiz", cikti)
        self.assertEqual(list(self.clean.rglob("*")), [])
        self.assertFalse(mr.LOG.exists())

    def test_cli_kuru_kosu_buyuk_pdf_dilimli_plani_ve_yazma_yok(self):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("KOVAN_") and k not in ("HF_HOME",)}
        env.update({
            "PYTHONIOENCODING": "utf-8", "KOVAN_SPACE": str(self.tmp),
            "KOVAN_ENV_FILE": str(self.tmp / "yok.env"),
            "KOVAN_RAM_LIMIT_BEKCI": "0", "KOVAN_RAM_LIMIT_GB": "0",
            "KOVAN_MARKER_RAM_GUARD": "1", "KOVAN_MARKER_MIN_RAM_GB": "",
        })
        pdf = self.raw / "buyuk.pdf"
        pdf.write_bytes(_minimal_pdf("KOVAN", 105))
        r = subprocess.run([sys.executable, str(SCRIPTS / "marker_runner.py"), "--kuru-kosu"],
                           cwd=str(RUNTIME), env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("PLAN: buyuk", r.stdout)
        self.assertIn("yol: marker_dilimli", r.stdout)
        self.assertIn("--dilim 25", r.stdout)
        self.assertIn("VLLM_GPU_MEMORY_UTILIZATION=0.60", r.stdout)
        self.assertIn("SURYA_INFERENCE_PARALLEL=8", r.stdout)
        self.assertEqual(sorted(p.name for p in self.clean.iterdir()), [])
        self.assertFalse((self.tmp / "outputs" / "logs" / "marker_run.csv").exists())

    def test_main_ram_yetersiz_dilimli_yoksa_rc2_doner(self):
        pdf = self.raw / "kitap.pdf"
        pdf.write_bytes(_minimal_pdf("KOVAN test", 1))
        buf = io.StringIO()
        env = {"KOVAN_MARKER_RAM_GUARD": "1", "KOVAN_RAM_LIMIT_GB": "1",
               "KOVAN_MARKER_MIN_RAM_GB": ""}
        with mock.patch.dict(os.environ, env, clear=False), \
                mock.patch.object(mr, "DILIMLI", self.tmp / "yok_dilimli.py"), \
                mock.patch.object(mr, "subprocess", wraps=subprocess) as sp, \
                contextlib.redirect_stdout(buf):
            rc = mr.main([])
            sp.run.assert_not_called()       # OCR baslatilmadi (marker_dilimli yok)
        self.assertEqual(rc, mr.RC_HATA, buf.getvalue())
        self.assertIn("dilimli-yok", buf.getvalue())
        log = mr.LOG.read_text(encoding="utf-8").splitlines()
        self.assertEqual(log[0], "file,minutes,status")
        self.assertIn("dilimli-yok", log[1])
        self.assertFalse(mr._log_ok("kitap"))    # eski gibi rc=0 "OK" degil

    def test_cok_pdf_yan_yana_cevrilir_taranmis_olan_ocr_yoluna_kalir(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("KOVAN_") and k != "HF_HOME"}
        env.update({"PYTHONIOENCODING": "utf-8", "KOVAN_SPACE": str(self.tmp), "KOVAN_ENV_FILE": str(self.tmp / "yok.env"),
                    "KOVAN_CEVIRME_PARALEL": "3"})
        for i in range(5):
            (self.raw / f"k{i}.pdf").write_bytes(_minimal_pdf(f"eser {i} " + _iyi_sayfalar(1)[0], 3))
        (self.raw / "taranmis.pdf").write_bytes(_minimal_pdf("az", 1))
        kod = ("import sys; sys.path.insert(0, sys.argv[1]); from pathlib import Path; import marker_runner as mr\n"
               "if __name__ == '__main__':\n    mr.DILIMLI = Path('yok.py')\n"
               "    mr.ram_yeterli = lambda *a, **k: (False, 'ram-yetersiz')\n    sys.exit(mr.main(['--parca', '40']))\n")
        (self.tmp / "kos.py").write_text(kod, encoding="utf-8")
        r = subprocess.run([sys.executable, str(self.tmp / "kos.py"), str(SCRIPTS)], env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r.returncode, mr.RC_HATA, r.stdout + r.stderr)
        for i in range(5):
            md = (self.clean / f"k{i}" / f"k{i}.md").read_text(encoding="utf-8")
            self.assertTrue(md.startswith(f"# k{i}\n") and "<!-- s.3 -->" in md and f"eser {i} " in md, md[:200])
        with open(mr.LOG, encoding="utf-8", newline="") as f:
            durum = {s["file"]: s["status"].split(" ")[0] for s in csv.DictReader(f)}
        self.assertEqual(durum, {**{f"k{i}": "native-ok" for i in range(5)}, "taranmis": "dilimli-yok"})

    def test_tarama_okuma_surerken_kosar_buyuk_tarama_sona_kalir(self):
        sayfa = {"a-tarama": 5, "b-buyuk": mr.BUYUK_SAYFA_ESIK, "d-tarama": 3}
        for ad in (*sayfa, "c-metin", "e-metin"):
            (self.raw / f"{ad}.pdf").write_bytes(b"%PDF-1.4 x")
        okunan, taranan, ayni_anda, kilit, sunucu = [], [], [], threading.Lock(), []
        basladi, okundu = threading.Event(), threading.Event()

        def oku(pdf, zorla=False):
            if pdf.stem in sayfa:
                return "", {"uygun": False, "kar_sayfa": 1.0, "neden": "red: az"}, sayfa[pdf.stem], 0.0
            # okuma ancak ilk tarama başlayınca biter: sırayla koşsalardı burada süre dolardı
            self.assertTrue(basladi.wait(20), "tarama okumayı bekledi")
            okunan.append(pdf.stem)
            okundu.set()
            return "native-ok (x)", {"uygun": True}, 1, 0.0

        def calistir(cmd, env=None, **_):
            if "stop" in cmd:
                sunucu.append(("kapandi", cmd[-1], len(taranan)))
                return subprocess.CompletedProcess(cmd, 0, "", "")
            sunucu.append({k: env.get(k) for k in mr.OCR_SUNUCU_ENV})
            ad = Path(cmd[1] if "--out" not in cmd else cmd[2]).stem
            self.assertTrue(kilit.acquire(blocking=False), "iki tarama aynı anda koştu")
            try:
                basladi.set()
                self.assertTrue(okundu.wait(20), "okuma taramayı bekledi")
                ayni_anda.append((ad, len(okunan)))
                taranan.append(ad)
                md = self.clean / ad / f"{ad}.md"
                md.parent.mkdir(parents=True, exist_ok=True)
                md.write_text("metin", encoding="utf-8")
            finally:
                kilit.release()
            return subprocess.CompletedProcess(cmd, 0, "", "")

        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"KOVAN_CEVIRME_PARALEL": "1", "KOVAN_MARKER_RAM_GUARD": "0", **KENDI_SUNUCUSU_YOK}), \
                mock.patch.object(mr.kp, "device", return_value="cuda"), mock.patch.object(mr.shutil, "which", return_value="docker"), \
                mock.patch.object(mr, "_native_dene", oku), mock.patch.object(mr.subprocess, "run", calistir), \
                contextlib.redirect_stdout(buf):
            rc = mr.main(["--parca", "200"])
        self.assertEqual(rc, 0, buf.getvalue())
        self.assertEqual(taranan, ["a-tarama", "d-tarama", "b-buyuk"])
        self.assertEqual((sorted(okunan), ayni_anda[-1]), (["c-metin", "e-metin"], ("b-buyuk", 2)))
        with open(mr.LOG, encoding="utf-8", newline="") as f:
            durum = {s["file"]: s["status"].split(" ")[0] for s in csv.DictReader(f)}
        self.assertEqual(durum, {"a-tarama": "marker-ok", "b-buyuk": "dilimli-ok", "d-tarama": "marker-ok",
                                 "c-metin": "native-ok", "e-metin": "native-ok"})
        # üç tarama tek sunucuyu paylaşır; sunucu yalnız en sonda, bir kez kapanır
        self.assertEqual(sunucu, [mr.OCR_SUNUCU_ENV] * 3 + [("kapandi", f"surya-vllm-{mr.OCR_SUNUCU_KAPI}", 3)])

    def test_ortak_sunucu_kullanicinin_ayarina_ve_islemci_yoluna_karismaz(self):
        with mock.patch.dict(os.environ, KENDI_SUNUCUSU_YOK), mock.patch.object(mr.kp, "device", return_value="cuda") as cihaz:
            self.assertEqual(mr.ortak_sunucu_env(), mr.OCR_SUNUCU_ENV)
            with mock.patch.dict(os.environ, {"VLLM_GPU_MEMORY_UTILIZATION": "0.3"}):
                self.assertEqual(mr.ortak_sunucu_env()["VLLM_GPU_MEMORY_UTILIZATION"], "0.3")
            for ad, deger in (("SURYA_INFERENCE_URL", "http://x/v1"), ("SURYA_INFERENCE_KEEP_ALIVE", "1"),
                              ("SURYA_INFERENCE_PORT", "9000"), ("SURYA_INFERENCE_BACKEND", "llamacpp")):
                with mock.patch.dict(os.environ, {ad: deger}):
                    self.assertEqual(mr.ortak_sunucu_env(), {}, ad)
            cihaz.return_value = "cpu"
            self.assertEqual(mr.ortak_sunucu_env(), {})

    def test_sirada_pdf_varken_sunucu_sonraki_gruba_acik_kalir(self):
        for ad in ("a", "b", "c"):
            (self.raw / f"{ad}.pdf").write_bytes(b"%PDF-1.4 x")
        iz = []

        def calistir(cmd, **_):
            iz.append("kapat" if "stop" in cmd else Path(cmd[1]).stem)
            if iz[-1] != "kapat":
                md = self.clean / iz[-1] / f"{iz[-1]}.md"
                md.parent.mkdir(parents=True, exist_ok=True)
                md.write_text("metin", encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        def dene(pdf, zorla=False):
            if pdf.stem != "c":
                return "", {"uygun": False, "kar_sayfa": 1.0, "neden": "red: az"}, 3, 0.0
            self._taze_pdf_md("c")
            return "native-ok (x)", {"uygun": True}, 1, 0.0

        with mock.patch.dict(os.environ, {"KOVAN_CEVIRME_PARALEL": "1", "KOVAN_MARKER_RAM_GUARD": "0", **KENDI_SUNUCUSU_YOK}), \
                mock.patch.object(mr.kp, "device", return_value="cuda"), mock.patch.object(mr.shutil, "which", return_value="docker"), \
                mock.patch.object(mr, "_native_dene", dene), mock.patch.object(mr.subprocess, "run", calistir), \
                contextlib.redirect_stdout(io.StringIO()):
            for beklenen in (["a"], ["a", "b"], ["a", "b", "kapat"]):      # son grupta tarama yok, yine de kapatır
                self.assertEqual(mr.main(["--parca", "1"]), 0)
                self.assertEqual(iz, beklenen)

    def test_basarisiz_taramadan_sonra_sunucu_yenilenir(self):
        for ad in ("a", "b"):
            (self.raw / f"{ad}.pdf").write_bytes(b"%PDF-1.4 x")
        iz = []

        def calistir(cmd, **_):
            iz.append("kapat" if "stop" in cmd else Path(cmd[1]).stem)
            if iz[-1] == "b":
                md = self.clean / "b" / "b.md"
                md.parent.mkdir(parents=True, exist_ok=True)
                md.write_text("metin", encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        red = ("", {"uygun": False, "kar_sayfa": 1.0, "neden": "red: az"}, 3, 0.0)
        with mock.patch.dict(os.environ, {"KOVAN_CEVIRME_PARALEL": "1", "KOVAN_MARKER_RAM_GUARD": "0", **KENDI_SUNUCUSU_YOK}), \
                mock.patch.object(mr.kp, "device", return_value="cuda"), mock.patch.object(mr.shutil, "which", return_value="docker"), \
                mock.patch.object(mr, "_native_dene", return_value=red), mock.patch.object(mr.subprocess, "run", calistir), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(mr.main([]), mr.RC_HATA)
        self.assertEqual(iz, ["a", "kapat", "b", "kapat"])

    def test_sureci_cokerten_pdf_digerlerini_etkilemez(self):
        isler = [(i, Path(f"{'cokme' if i == 2 else 'iyi'}{i}.pdf")) for i in range(6)]
        with mock.patch.object(mr, "_native_dene", _coken_deneme), mock.patch.object(mr, "_sayfa_sayisi", return_value=7):
            for paralel in (2, 3):
                r = {x[0]: s for x, s in mr._native_hepsi(isler, False, paralel)}
                self.assertEqual({i: s[0] for i, s in r.items()}, {i: "" if i == 2 else "native-ok" for i in range(6)})
                self.assertEqual((r[2][1]["neden"], r[2][2]), ("red: surec-coktu", 7))

    def test_paralel_sayisi(self):
        with mock.patch.dict(os.environ, {"KOVAN_CEVIRME_PARALEL": ""}), mock.patch.object(mr.os, "cpu_count", return_value=28), \
                mock.patch.object(mr, "_bos_ram_gb") as bos:
            for gb, n, beklenen in ((32, 40, 6), (32, 2, 2), (9.4, 40, 6), (7.5, 40, 4), (5, 40, 2), (1, 40, 1), (32, 0, 1), (None, 40, 1)):
                bos.return_value = gb
                self.assertEqual(mr._native_paralel(n), beklenen, (gb, n))
            os.environ["KOVAN_CEVIRME_PARALEL"] = "4"
            self.assertEqual(mr._native_paralel(40), 4)

    # ---- yeni: --bozuklari-dene / --ocr-zorla (dry-run; gerçek OCR yok) ----
    def _taze_pdf_md(self, ad="kitap", sayfa=1):
        pdf = self.raw / f"{ad}.pdf"
        pdf.write_bytes(_minimal_pdf("KOVAN test", sayfa))
        md = self.clean / ad / f"{ad}.md"
        md.parent.mkdir(parents=True, exist_ok=True)
        md.write_text(f"# {ad}\n\n<!-- s.1 -->\nmevcut md\n", encoding="utf-8")
        os.utime(pdf, (1000, 1000))
        os.utime(md, (2000, 2000))        # md pdf'ten taze -> done() True
        return pdf, md

    def _env_cli(self, **extra):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("KOVAN_") and k not in ("HF_HOME",)}
        env.update({
            "PYTHONIOENCODING": "utf-8", "KOVAN_SPACE": str(self.tmp),
            "KOVAN_ENV_FILE": str(self.tmp / "yok.env"),
            "KOVAN_RAM_LIMIT_BEKCI": "0", "KOVAN_RAM_LIMIT_GB": "1",
            "KOVAN_MARKER_RAM_GUARD": "1", "KOVAN_MARKER_MIN_RAM_GB": "",
        })
        env.update({k: str(v) for k, v in extra.items()})
        return env

    def _cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPTS / "marker_runner.py"), *args],
                              cwd=str(RUNTIME), env=self._env_cli(), capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=120)

    def test_kuru_kosu_bozuklari_dene_md_taze_olsa_da_plan_uretir(self):
        pdf, md = self._taze_pdf_md()
        once = md.read_text(encoding="utf-8")
        satirlar = []
        with mock.patch.dict(os.environ, {
                "KOVAN_MARKER_RAM_GUARD": "1", "KOVAN_RAM_LIMIT_GB": "1",
                "KOVAN_MARKER_MIN_RAM_GB": ""}), \
                mock.patch.object(mr, "native_kalite",
                                  return_value=(False, 0.0, "red: bozuk-OCR: test")) as nk, \
                mock.patch.object(mr, "subprocess", wraps=subprocess) as sp:
            mr.kuru_kosu([pdf], out=satirlar.append, bozuklari_dene=True)
            nk.assert_called_once()
            sp.run.assert_not_called()
            sp.Popen.assert_not_called()
        cikti = "\n".join(satirlar)
        self.assertIn("PLAN: kitap", cikti)
        self.assertNotIn("ZATEN VAR", cikti)
        self.assertIn("yol: marker_dilimli", cikti)
        self.assertIn("marker_dilimli.py", cikti)
        self.assertIn("--dilim 25", cikti)
        self.assertIn("VLLM_GPU_MEMORY_UTILIZATION=0.60", cikti)
        self.assertIn("SURYA_INFERENCE_PARALLEL=8", cikti)
        self.assertIn("bozuk-OCR", cikti)
        self.assertEqual(md.read_text(encoding="utf-8"), once)
        self.assertFalse(mr.LOG.exists())

    def test_kuru_kosu_bozuklari_dene_ram_yeterli_marker_single(self):
        pdf, _md = self._taze_pdf_md()
        satirlar = []
        with mock.patch.dict(os.environ, {"KOVAN_MARKER_RAM_GUARD": "0"}), \
                mock.patch.object(mr, "native_kalite",
                                  return_value=(False, 0.0, "red: bozuk-OCR: test")), \
                mock.patch.object(mr, "subprocess", wraps=subprocess) as sp:
            mr.kuru_kosu([pdf], out=satirlar.append, bozuklari_dene=True)
            sp.run.assert_not_called()
        cikti = "\n".join(satirlar)
        self.assertIn("PLAN: kitap", cikti)
        self.assertIn("yol: marker_single", cikti)
        self.assertIn("bozuk-OCR", cikti)

    def test_kuru_kosu_bozuklari_dene_kapali_zaten_var(self):
        pdf, _md = self._taze_pdf_md()
        satirlar = []
        with mock.patch.object(mr, "native_kalite",
                               side_effect=AssertionError("cagrilmamali")):
            mr.kuru_kosu([pdf], out=satirlar.append)      # bozuklari_dene=False
        cikti = "\n".join(satirlar)
        self.assertIn("ZATEN VAR: kitap", cikti)
        self.assertNotIn("PLAN:", cikti)

    def test_kuru_kosu_bozuklari_dene_native_uygun_zaten_var(self):
        pdf, _md = self._taze_pdf_md()
        satirlar = []
        with mock.patch.object(mr, "native_kalite",
                               return_value=(True, 1200.0, "uygun: test")) as nk:
            mr.kuru_kosu([pdf], out=satirlar.append, bozuklari_dene=True)
            nk.assert_called_once()
        cikti = "\n".join(satirlar)
        self.assertIn("ZATEN VAR: kitap", cikti)
        self.assertNotIn("PLAN:", cikti)

    def test_kuru_kosu_bozuklari_dene_metin_yok_zaten_var(self):
        # Taranmış PDF (metin katmanı yok) + md taze (zaten OCR çıktısı) -> yeniden OCR yok.
        pdf, _md = self._taze_pdf_md()
        satirlar = []
        with mock.patch.object(mr, "native_kalite",
                               return_value=(False, 0.0, "red: metin-yok")) as nk, \
                mock.patch.object(mr, "subprocess", wraps=subprocess) as sp:
            mr.kuru_kosu([pdf], out=satirlar.append, bozuklari_dene=True)
            nk.assert_called_once()
            sp.run.assert_not_called()
        cikti = "\n".join(satirlar)
        self.assertIn("ZATEN VAR: kitap", cikti)
        self.assertNotIn("PLAN:", cikti)
        self.assertNotIn("marker_dilimli", cikti)
        self.assertNotIn("VLLM_GPU_MEMORY_UTILIZATION", cikti)

    def test_main_bozuklari_dene_metin_yok_zaten_var(self):
        pdf, _md = self._taze_pdf_md()
        buf = io.StringIO()
        with mock.patch.object(mr, "native_kalite",
                               return_value=(False, 0.0, "red: metin-yok")), \
                mock.patch.object(mr, "subprocess", wraps=subprocess) as sp, \
                contextlib.redirect_stdout(buf):
            rc = mr.main(["--bozuklari-dene"])
            sp.run.assert_not_called()
        cikti = buf.getvalue()
        self.assertEqual(rc, 0, cikti)
        self.assertIn("ZATEN VAR: kitap", cikti)
        self.assertNotIn("BOZUK-OCR", cikti)
        self.assertNotIn("MARKER", cikti.replace("MARKER BITTI", ""))

    def test_kuru_kosu_ocr_zorla_metin_yok_yine_plan(self):
        # Taranmış PDF + --ocr-zorla: metin-yok olsa bile zorla OCR planlanır.
        pdf, _md = self._taze_pdf_md()
        satirlar = []
        with mock.patch.dict(os.environ, {
                "KOVAN_MARKER_RAM_GUARD": "1", "KOVAN_RAM_LIMIT_GB": "1",
                "KOVAN_MARKER_MIN_RAM_GB": ""}), \
                mock.patch.object(mr, "extract_pages", return_value=[]), \
                mock.patch.object(mr, "subprocess", wraps=subprocess) as sp:
            mr.kuru_kosu([pdf], out=satirlar.append, ocr_zorla="kitap")
            sp.run.assert_not_called()
        cikti = "\n".join(satirlar)
        self.assertIn("PLAN: kitap", cikti)
        self.assertNotIn("ZATEN VAR", cikti)
        self.assertIn("yol: marker_dilimli", cikti)
        self.assertIn("ocr-zorla", cikti)
        self.assertIn("metin-yok", cikti)

    def test_cli_kuru_kosu_bozuklari_dene(self):
        pdf, md = self._taze_pdf_md()
        once = md.read_text(encoding="utf-8")
        r1 = self._cli("--kuru-kosu")
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        self.assertIn("ZATEN VAR: kitap", r1.stdout)
        self.assertNotIn("marker_dilimli", r1.stdout)
        r2 = self._cli("--kuru-kosu", "--bozuklari-dene")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("PLAN: kitap", r2.stdout)
        self.assertNotIn("ZATEN VAR", r2.stdout)
        self.assertIn("yol: marker_dilimli", r2.stdout)
        self.assertIn("--dilim 25", r2.stdout)
        self.assertIn("VLLM_GPU_MEMORY_UTILIZATION=0.60", r2.stdout)
        self.assertIn("SURYA_INFERENCE_PARALLEL=8", r2.stdout)
        self.assertEqual(md.read_text(encoding="utf-8"), once)
        self.assertFalse((self.tmp / "outputs" / "logs" / "marker_run.csv").exists())

    def test_kuru_kosu_ocr_zorla_native_temiz_olsa_da_ocr_planlar(self):
        pdf = self.raw / "kitap.pdf"
        pdf.write_bytes(_minimal_pdf("KOVAN test", 1))
        satirlar = []
        with mock.patch.dict(os.environ, {"KOVAN_MARKER_RAM_GUARD": "0"}), \
                mock.patch.object(mr, "extract_pages", return_value=_iyi_sayfalar()), \
                mock.patch.object(mr, "subprocess", wraps=subprocess) as sp:
            mr.kuru_kosu([pdf], out=satirlar.append, ocr_zorla="kitap")
            sp.run.assert_not_called()
        cikti = "\n".join(satirlar)
        self.assertIn("PLAN: kitap", cikti)
        self.assertIn("yol: marker_single", cikti)
        self.assertIn("ocr-zorla", cikti)
        self.assertIn("native-uygun", cikti)
        self.assertNotIn("yol: native", cikti)
        # 105 sayfa: büyük PDF kuralı -> dilimli (native metin temiz olsa bile)
        satirlar2 = []
        with mock.patch.dict(os.environ, {"KOVAN_MARKER_RAM_GUARD": "0"}), \
                mock.patch.object(mr, "extract_pages", return_value=_iyi_sayfalar(105)), \
                mock.patch.object(mr, "subprocess", wraps=subprocess) as sp:
            mr.kuru_kosu([pdf], out=satirlar2.append, ocr_zorla="kitap")
            sp.run.assert_not_called()
        cikti2 = "\n".join(satirlar2)
        self.assertIn("yol: marker_dilimli", cikti2)
        self.assertIn("ocr-zorla", cikti2)
        self.assertIn("buyuk-taranmis", cikti2)
        self.assertIn("VLLM_GPU_MEMORY_UTILIZATION=0.60", cikti2)

    def test_cli_kuru_kosu_ocr_zorla_sadece_slug(self):
        pdf, md = self._taze_pdf_md("kitap")
        diger = self.raw / "diger.pdf"
        diger.write_bytes(_minimal_pdf("diger", 1))
        once = md.read_text(encoding="utf-8")
        r = self._cli("--kuru-kosu", "--ocr-zorla", "kitap")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("PLAN: kitap", r.stdout)
        self.assertIn("yol: marker_dilimli", r.stdout)
        self.assertIn("ocr-zorla", r.stdout)
        self.assertNotIn("diger", r.stdout)
        self.assertEqual(md.read_text(encoding="utf-8"), once)
        self.assertFalse((self.tmp / "outputs" / "logs" / "marker_run.csv").exists())
        r2 = self._cli("--kuru-kosu", "--ocr-zorla", "boyle-bir-pdf-yok")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("UYARI: PDF bulunamadi", r2.stdout)

    def test_main_bozuklari_dene_dilimli_yoksa_rc2_doner(self):
        pdf, _md = self._taze_pdf_md()
        buf = io.StringIO()
        env = {"KOVAN_MARKER_RAM_GUARD": "1", "KOVAN_RAM_LIMIT_GB": "1",
               "KOVAN_MARKER_MIN_RAM_GB": ""}
        with mock.patch.dict(os.environ, env, clear=False), \
                mock.patch.object(mr, "native_kalite",
                                  return_value=(False, 0.0, "red: bozuk-OCR: test")), \
                mock.patch.object(mr, "DILIMLI", self.tmp / "yok_dilimli.py"), \
                mock.patch.object(mr, "subprocess", wraps=subprocess) as sp, \
                contextlib.redirect_stdout(buf):
            rc = mr.main(["--bozuklari-dene"])
            sp.run.assert_not_called()
        cikti = buf.getvalue()
        self.assertEqual(rc, mr.RC_HATA, cikti)
        self.assertIn("BOZUK-OCR", cikti)
        self.assertNotIn("ZATEN VAR", cikti)
        self.assertIn("dilimli-yok", cikti)
        log = mr.LOG.read_text(encoding="utf-8").splitlines()
        self.assertIn("dilimli-yok", log[1])


if __name__ == "__main__":
    unittest.main(verbosity=2)

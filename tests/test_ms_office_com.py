# -*- coding: utf-8 -*-
"""KOVAN ms_office_com (eski Office ikili -> OOXML, Microsoft Office COM) testleri.

Birim testler COM cagirmaz (env, tur/format, hata, gecici dizin, zaman asimi mock'lu).
Gercek COM testleri Office + powershell kurulu Windows'ta kosar; degilse sinif skip edilir
(her test ayrica gerekli kutuphane - python-docx/openpyxl/python-pptx - yoksa skip edilir).
Her COM testinde donusum oncesi/sonrasi WINWORD/EXCEL/POWERPNT PID kumesi karsilastirilir:
cagri sirasinda dogan yeni surec KALMAMALIDIR; gecici `kovan_com_*` dizini de kalmaz.

Kosu (runtime kokunden):
  python -m unittest discover -s tests -p "test_ms_office_com.py" -v
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
METIN = SCRIPTS / "metin_donustur.py"
OFIS = SCRIPTS / "ofis_donustur.py"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import ms_office_com  # noqa: E402

_env_tmp = os.environ.get("KOVAN_TEST_TMP", "")
_temp_base = Path(_env_tmp) if (_env_tmp and Path(_env_tmp).is_dir()) else Path(tempfile.gettempdir())


def load_mod(ad, yol):
    spec = importlib.util.spec_from_file_location(ad, str(yol))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_temp_dir(prefix="ms_office_test_"):
    return Path(tempfile.mkdtemp(prefix=prefix, dir=str(_temp_base)))


def make_space(root: Path) -> Path:
    for sub in ("sources/raw", "sources/raw/rejected", "cleaned", "outputs/logs", "index"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def _com_td_kumesi() -> set:
    """Sistem temp'inde kalan kovan_com_* gecici dizinleri."""
    return {p.name for p in Path(tempfile.gettempdir()).glob("kovan_com_*") if p.is_dir()}


def _office_pidleri(exe: str) -> set:
    return ms_office_com._pid_listesi(exe)


def _ole_bayt(n: int = 64) -> bytes:
    return ms_office_com.OLE_IMZA + b"\x00" * n


# --------------------------------------------------------------------------- #
# Birim testleri (COM cagrilmaz)
# --------------------------------------------------------------------------- #
class BirimTestleri(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_sabitler_ve_format_tablosu(self):
        self.assertEqual(ms_office_com.TUR_BICIM, {"word": 16, "excel": 51, "powerpoint": 24})
        self.assertEqual(ms_office_com.UZANTI_TUR,
                         {".doc": "word", ".xls": "excel", ".ppt": "powerpoint"})
        self.assertTrue(issubclass(ms_office_com.MsOfficeHata, Exception))
        self.assertIs(ms_office_com.HATA_SINIFI, ms_office_com.MsOfficeHata)
        # ters yon (test/uretim icin): hedef uzantisi -> SaveAs kodu
        self.assertEqual(ms_office_com.FORMAT_EK["word"][".docx"], 16)
        self.assertEqual(ms_office_com.FORMAT_EK["word"][".doc"], 0)
        self.assertEqual(ms_office_com.FORMAT_EK["excel"][".xlsx"], 51)
        self.assertEqual(ms_office_com.FORMAT_EK["excel"][".xls"], 56)
        self.assertEqual(ms_office_com.FORMAT_EK["powerpoint"][".pptx"], 24)
        self.assertEqual(ms_office_com.FORMAT_EK["powerpoint"][".ppt"], 1)

    def test_komut_acik_env_ve_ortam(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("KOVAN_MSOFFICE_COM", None)
            beklenen = (os.name == "nt" and shutil.which("powershell") is not None)
            self.assertEqual(ms_office_com.komut_acik(), beklenen)  # varsayilan acik
            for kapali in ("0", "false", "FALSE", "off", "hayir", "no", " 0 "):
                with self.subTest(deger=kapali):
                    os.environ["KOVAN_MSOFFICE_COM"] = kapali
                    self.assertFalse(ms_office_com.komut_acik())
            os.environ["KOVAN_MSOFFICE_COM"] = "1"
            self.assertEqual(ms_office_com.komut_acik(), beklenen)
            with mock.patch.object(ms_office_com.shutil, "which", return_value=None):
                self.assertFalse(ms_office_com.komut_acik())
            with mock.patch.object(ms_office_com.os, "name", "posix"):
                self.assertFalse(ms_office_com.komut_acik())

    def test_timeout_suresi_env_ve_varsayilan(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("KOVAN_MSOFFICE_COM_TIMEOUT", None)
            self.assertEqual(ms_office_com._timeout_suresi(), 120.0)
            self.assertEqual(ms_office_com._timeout_suresi(5), 5.0)
            os.environ["KOVAN_MSOFFICE_COM_TIMEOUT"] = "7.5"
            self.assertEqual(ms_office_com._timeout_suresi(), 7.5)
            os.environ["KOVAN_MSOFFICE_COM_TIMEOUT"] = "abc"
            self.assertEqual(ms_office_com._timeout_suresi(), 120.0)
            os.environ["KOVAN_MSOFFICE_COM_TIMEOUT"] = "-3"
            self.assertEqual(ms_office_com._timeout_suresi(), 120.0)

    def test_bilinmeyen_tur_ve_kapali_donustur_hata(self):
        src = self.tmp / "bilinmeyen.bin"
        src.write_bytes(b"x")
        with self.assertRaises(ms_office_com.MsOfficeHata) as cm:
            ms_office_com.donustur(src, self.tmp / "cikti.xyz")
        self.assertIn("desteklenmeyen tür", str(cm.exception))
        if ms_office_com.komut_acik():
            # "kaynak dosya yok" denetimi komut_acik() kapisindan sonra gelir (Windows + COM acik)
            with self.assertRaises(ms_office_com.MsOfficeHata) as cm:
                ms_office_com.donustur(self.tmp / "yok.bin", self.tmp / "cikti.docx", tur="word")
            self.assertIn("kaynak dosya yok", str(cm.exception))
        with self.assertRaises(ms_office_com.MsOfficeHata) as cm:
            ms_office_com.donustur(src, self.tmp / "cikti.docx", tur="bilinmeyen")
        self.assertIn("desteklenmeyen tür", str(cm.exception))
        doc = self.tmp / "x.doc"
        doc.write_bytes(_ole_bayt())
        with mock.patch.dict(os.environ, {"KOVAN_MSOFFICE_COM": "0"}):
            with self.assertRaises(ms_office_com.MsOfficeHata) as cm:
                ms_office_com.donustur(doc, self.tmp / "x.docx")
        self.assertIn("kapalı", str(cm.exception))

    def test_olmayan_dosya_hata_ve_office_sureci_artmaz(self):
        if not ms_office_com.komut_acik():
            self.skipTest("ms-office-com bu ortamda kapalı")
        once = {exe: _office_pidleri(exe) for exe in ("WINWORD.EXE", "EXCEL.EXE", "POWERPNT.EXE")}
        with self.assertRaises(ms_office_com.MsOfficeHata) as cm:
            ms_office_com.donustur(self.tmp / "yok.doc", self.tmp / "yok.docx", timeout=10)
        self.assertIn("kaynak dosya yok", str(cm.exception))
        for exe, pidler in once.items():
            self.assertEqual(_office_pidleri(exe) - pidler, set(), f"artakalan süreç: {exe}")

    def test_sahte_ole_akis_yoksa_hizli_hata_office_baslamaz(self):
        # OLE basligi var ama beklenen CFB akisi yok: Word/PowerPoint/Excel baslatilmadan MsOfficeHata
        # (komut_acik yamalanir: OLE on kontrolu Windows disinda / COM kapaliyken de sinanir; alt surec cagrilmaz)
        cagrilar = []
        with mock.patch.object(ms_office_com, "komut_acik", return_value=True), \
                mock.patch.object(ms_office_com.subprocess, "run",
                                  side_effect=lambda *a, **k: cagrilar.append(a) or None):
            for ad, hedef in (("sahte.doc", "sahte.docx"), ("sahte.xls", "sahte.xlsx"),
                              ("sahte.ppt", "sahte.pptx")):
                src = self.tmp / ad
                src.write_bytes(_ole_bayt(128))
                with self.subTest(ad=ad):
                    with self.assertRaises(ms_office_com.MsOfficeHata) as cm:
                        ms_office_com.donustur(src, self.tmp / hedef)
                    self.assertIn("geçersiz eski Office dosyası", str(cm.exception))
                    self.assertIn("akışı yok", str(cm.exception))
        self.assertEqual(cagrilar, [])  # hicbir alt surec (tasklist/powershell) cagrilmadi
        # akis adi (UTF-16LE) varsa on kontrol gecer (asagida mocked powershell zaman asimi testi)
        iyi = self.tmp / "iyi.doc"
        iyi.write_bytes(ms_office_com.OLE_IMZA + "WordDocument".encode("utf-16-le") + b"\x00" * 32)
        ms_office_com._ole_akis_denetle(iyi, "word")
        # OLE imzasi olmayan .doc (or. RTF/HTML) denetlenmez
        rtf_doc = self.tmp / "rtf.doc"
        rtf_doc.write_bytes(b"{\\rtf1\\ansi Merhaba}")
        ms_office_com._ole_akis_denetle(rtf_doc, "word")

    def test_komut_yol_gomulmez_env_ile_gider_ve_zaman_asimi(self):
        src = self.tmp / "bosluk lu 'tirnak'.doc"
        src.write_bytes(ms_office_com.OLE_IMZA + "WordDocument".encode("utf-16-le") + b"\x00" * 32)
        hedef = self.tmp / "hedef.docx"
        cagrilar, ortamlar = [], []

        def sahte_run(komut, **kw):
            ad = str(komut[0]).lower()
            if "tasklist" in ad or "taskkill" in ad:
                return subprocess.CompletedProcess(komut, 0, stdout="", stderr="")
            cagrilar.append(list(komut))
            ortamlar.append(dict(kw.get("env") or {}))
            raise subprocess.TimeoutExpired(komut, kw.get("timeout"))

        with mock.patch.dict(os.environ, {"KOVAN_MSOFFICE_COM": "1",
                                          "KOVAN_MSOFFICE_COM_TIMEOUT": "9"}), \
                mock.patch.object(ms_office_com.subprocess, "run", side_effect=sahte_run):
            if not ms_office_com.komut_acik():
                self.skipTest("ms-office-com bu ortamda kapalı")
            t0 = time.time()
            with self.assertRaises(ms_office_com.MsOfficeHata) as cm:
                ms_office_com.donustur(src, hedef)
            self.assertLess(time.time() - t0, 3.0)
        self.assertIn("zaman aşımı", str(cm.exception))
        self.assertIn("word", str(cm.exception))
        self.assertEqual(len(cagrilar), 1)
        komut = cagrilar[0]
        self.assertIn("-EncodedCommand", komut)
        self.assertIn("-NoProfile", komut)
        self.assertNotIn(str(src), " ".join(komut))       # yol komut satirina gomulmez
        self.assertNotIn("bosluk", " ".join(komut))
        import base64
        ps = base64.b64decode(komut[komut.index("-EncodedCommand") + 1]).decode("utf-16-le")
        self.assertIn("Word.Application", ps)
        self.assertIn("AutomationSecurity = 3", ps)
        self.assertIn("Documents.Open($Src, $false, $true, $false)", ps)
        env = ortamlar[0]
        self.assertEqual(env["KOVAN_COM_SRC"], str(src.resolve()))
        self.assertEqual(env["KOVAN_COM_DST"], str(hedef.resolve()))
        self.assertEqual(env["KOVAN_COM_FMT"], "16")
        self.assertEqual(env["KOVAN_COM_TUR"], "word")
        self.assertEqual(ortamlar[0].get("KOVAN_MSOFFICE_COM_TIMEOUT"), "9")

    def test_ters_yon_format_kodu_ve_tur_cikarimi(self):
        # docx -> doc: tur kaynaktan ("word"), format hedef uzantisindan (0)
        self.assertEqual(ms_office_com._tur_bul(Path("a.docx"), Path("b.doc"), None), "word")
        self.assertEqual(ms_office_com._format_kodu("word", Path("b.doc")), 0)
        self.assertEqual(ms_office_com._format_kodu("word", Path("b.docx")), 16)
        self.assertEqual(ms_office_com._format_kodu("excel", Path("b.xls")), 56)
        self.assertEqual(ms_office_com._format_kodu("excel", Path("b.xlsx")), 51)
        self.assertEqual(ms_office_com._format_kodu("powerpoint", Path("b.ppt")), 1)
        self.assertEqual(ms_office_com._format_kodu("powerpoint", Path("b.pptx")), 24)
        # eski kaynak -> modern hedef (her zaman TUR_BICIM)
        self.assertEqual(ms_office_com._tur_bul(Path("a.XLS"), Path("b.xlsx"), None), "excel")
        self.assertEqual(ms_office_com._format_kodu("excel", Path("b.xlsx")), 51)
        self.assertEqual(ms_office_com._tur_bul(Path("a.bin"), Path("b.ppt"), None), "powerpoint")

    def test_cikti_dogrulama(self):
        # zip hedefi PK imzasi ister
        iyi = self.tmp / "iyi.docx"
        with zipfile.ZipFile(iyi, "w") as z:
            z.writestr("x.xml", "<x/>")
        ms_office_com._cikti_gecerli(iyi)
        kotu = self.tmp / "kotu.docx"
        kotu.write_bytes(b"PK\x03\x04" + b"\x00" * 8)
        ms_office_com._cikti_gecerli(kotu)
        duz = self.tmp / "duz.docx"
        duz.write_bytes(b"duz metin")
        with self.assertRaises(ms_office_com.MsOfficeHata) as cm:
            ms_office_com._cikti_gecerli(duz)
        self.assertIn("çıktı geçersiz", str(cm.exception))
        bos = self.tmp / "bos.docx"
        bos.write_bytes(b"")
        with self.assertRaises(ms_office_com.MsOfficeHata):
            ms_office_com._cikti_gecerli(bos)
        with self.assertRaises(ms_office_com.MsOfficeHata):
            ms_office_com._cikti_gecerli(self.tmp / "olmayan.docx")
        # eski ikili hedef OLE imzasi ister
        eski = self.tmp / "eski.doc"
        eski.write_bytes(_ole_bayt())
        ms_office_com._cikti_gecerli(eski)
        yanlis = self.tmp / "yanlis.doc"
        yanlis.write_bytes(b"PK\x03\x04" + b"\x00" * 8)
        with self.assertRaises(ms_office_com.MsOfficeHata):
            ms_office_com._cikti_gecerli(yanlis)

    def test_yeni_pidler_oldurulur_onceden_acik_olanlara_dokunulmaz(self):
        with mock.patch.object(ms_office_com, "_pid_listesi",
                               return_value={100, 101, 200, 300}), \
                mock.patch.object(ms_office_com, "_pid_oldur") as oldur:
            self.assertEqual(sorted(ms_office_com._yeni_pidleri_oldur("WINWORD.EXE", {100, 101})),
                             [200, 300])
            oldur.assert_has_calls([mock.call(200), mock.call(300)], any_order=True)
            self.assertEqual(oldur.call_count, 2)

    def test_cevir_gecici_ve_gecici_cevir_temizligi(self):
        src = self.tmp / "belge.doc"
        src.write_bytes(_ole_bayt())
        onceki_td = _com_td_kumesi()
        gorulen = {}

        def sahte_donustur(s, h, tur=None, timeout=None):
            h = Path(h)
            h.parent.mkdir(parents=True, exist_ok=True)
            h.write_bytes(b"PK\x03\x04sahte")
            gorulen.update({"hedef": h, "tur": tur, "timeout": timeout})
            return h

        with mock.patch.object(ms_office_com, "donustur", side_effect=sahte_donustur):
            hedef, td = ms_office_com.cevir_gecici(src, "docx", "word", timeout=11)
            self.assertIsInstance(td, str)
            self.assertEqual(hedef.name, "belge.docx")
            self.assertEqual(hedef.parent, Path(td))
            self.assertTrue(Path(td).name.startswith("kovan_com_"))
            self.assertTrue(hedef.is_file())
            self.assertEqual((gorulen["tur"], gorulen["timeout"]), ("word", 11))
            shutil.rmtree(td, ignore_errors=True)
            self.assertFalse(Path(td).exists())
            with ms_office_com.gecici_cevir(src, ".xlsx", "excel") as p:
                self.assertEqual(p.name, "belge.xlsx")
                ic = p.parent
                self.assertTrue(p.is_file())
            self.assertFalse(ic.exists())
            # donustur hata verirse cevir_gecici gecici dizini siler, istisna disari cikar
            with mock.patch.object(ms_office_com, "donustur",
                                   side_effect=ms_office_com.MsOfficeHata("sahte hata")):
                with self.assertRaises(ms_office_com.MsOfficeHata):
                    ms_office_com.cevir_gecici(src, ".docx", "word")
                with self.assertRaises(ms_office_com.MsOfficeHata):
                    with ms_office_com.gecici_cevir(src, ".docx", "word"):
                        pass
        self.assertEqual(_com_td_kumesi() - onceki_td, set())

    def test_cevir_gecici_bos_uzanti_ve_kapali(self):
        src = self.tmp / "belge.doc"
        src.write_bytes(_ole_bayt())
        with self.assertRaises(ms_office_com.MsOfficeHata):
            ms_office_com.cevir_gecici(src, "")
        onceki_td = _com_td_kumesi()
        with mock.patch.dict(os.environ, {"KOVAN_MSOFFICE_COM": "0"}):
            with self.assertRaises(ms_office_com.MsOfficeHata) as cm:
                ms_office_com.cevir_gecici(src, ".docx", "word")
        self.assertIn("kapalı", str(cm.exception))
        self.assertEqual(_com_td_kumesi() - onceki_td, set())


# --------------------------------------------------------------------------- #
# Gercek COM testleri (Office + powershell gerekir; yoksa skip)
# --------------------------------------------------------------------------- #
def _modul_var(ad: str) -> bool:
    try:
        return importlib.util.find_spec(ad) is not None
    except Exception:
        return False


@unittest.skipUnless(ms_office_com.komut_acik(), "ms-office-com kapalı (Windows/Office/powershell yok)")
class GercekComTestleri(unittest.TestCase):
    """Gercek Microsoft Office COM donusumleri: docx->doc, xlsx->xls, pptx->ppt ve geri donus."""

    EXELER = ("WINWORD.EXE", "EXCEL.EXE", "POWERPNT.EXE")

    @classmethod
    def setUpClass(cls):
        cls.metin = load_mod("metin_donustur_com", METIN)
        cls.ofis = load_mod("ofis_donustur_com", OFIS)
        cls.tmp = make_temp_dir("ms_office_com_")
        cls.sureler = {}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def setUp(self):
        self.once = {exe: _office_pidleri(exe) for exe in self.EXELER}
        self.once_td = _com_td_kumesi()

    def tearDown(self):
        # hicbir Office surecu artakalmasin (kisa bekleme ile; taskkill sonrasi aninda gorunmeyebilir)
        for exe, pidler in self.once.items():
            kalan = set()
            for _ in range(10):
                kalan = _office_pidleri(exe) - pidler
                if not kalan:
                    break
                time.sleep(0.2)
            self.assertEqual(kalan, set(), f"artakalan Office süreci: {exe} {sorted(kalan)}")
        self.assertEqual(_com_td_kumesi() - self.once_td, set(), "gecici kovan_com_* dizini kaldı")

    # --- yardimcilar -------------------------------------------------------
    def _space(self, ad: str) -> Path:
        return make_space(self.tmp / ad)

    def _sure(self, etiket: str, t0: float) -> None:
        self.sureler[etiket] = round(time.time() - t0, 2)
        print(f"\n[ms_office_com] {etiket}: {self.sureler[etiket]} sn", flush=True)

    # --- Word --------------------------------------------------------------
    def test_01_word_docx_to_doc_ve_doc_isle(self):
        if not _modul_var("docx"):
            self.skipTest("python-docx yok")
        from docx import Document
        belge = Document()
        belge.add_heading("KOVAN Deneme Basligi", level=1)
        belge.add_paragraph("Merhaba eski Word belgesi A7.")
        tablo = belge.add_table(rows=2, cols=2)
        tablo.cell(0, 0).text = "Ad"
        tablo.cell(0, 1).text = "Deger"
        tablo.cell(1, 0).text = "lr"
        tablo.cell(1, 1).text = "0.001"
        docx_yolu = self.tmp / "eski_word_kaynak.docx"
        belge.save(docx_yolu)
        doc_yolu = self.tmp / "eski_word.doc"

        t0 = time.time()
        # tur verilmez: kaynak .docx -> "word"; hedef .doc -> format 0 (wdFormatDocument97)
        hedef = ms_office_com.donustur(docx_yolu, doc_yolu)
        self._sure("word: docx->doc", t0)
        self.assertEqual(hedef, doc_yolu)
        self.assertEqual(doc_yolu.read_bytes()[:8], ms_office_com.OLE_IMZA)

        space = self._space("space_word")
        shutil.copyfile(doc_yolu, space / "sources" / "raw" / "eski_word.doc")
        t0 = time.time()
        n = self.metin.isle(space, sessiz=True)
        self._sure("word: .doc metin_donustur.isle (doc->docx + docx hatti)", t0)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})
        md = (space / "cleaned" / "eski-word" / "eski-word.md").read_text(encoding="utf-8")
        self.assertIn("KOVAN Deneme Basligi", md)
        self.assertIn("Merhaba eski Word belgesi A7.", md)
        self.assertIn("Ad", md)
        self.assertIn("Deger", md)
        self.assertIn("lr", md)
        self.assertIn("0.001", md)
        meta = json.loads((space / "cleaned" / "eski-word" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["kind"], "docx")
        self.assertEqual(meta["ext"], ".doc")
        self.assertEqual(meta["kaynak_bicim"], ".doc")
        self.assertEqual(meta["ceviri"], "ms-office-com")
        self.assertEqual(meta["redacted"], 0)
        self.assertEqual(meta["gorseller"], 0)
        self.assertGreaterEqual(meta["sayfa"], 1)
        self.assertIn(meta["engine"], ("mammoth+python-docx", "mammoth+xml", "python-docx+xml", "stdlib"))
        self.assertNotIn("ceviri_hata", meta)
        # ikili katalog notu yok (gercekten docx hatti calisti)
        self.assertNotIn("ikili dosya", md)

    # --- Excel -------------------------------------------------------------
    def test_02_excel_xlsx_to_xls_formul_ve_yuzde(self):
        if not _modul_var("openpyxl"):
            self.skipTest("openpyxl yok")
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Ozet"
        ws["A1"] = 10
        ws["A2"] = 20
        ws["A3"] = 30
        ws["A4"] = "=SUM(A1:A3)"
        ws["B1"] = 0.125
        ws["B1"].number_format = "0.0%"
        xlsx_yolu = self.tmp / "eski_tablo_kaynak.xlsx"
        wb.save(xlsx_yolu)
        xls_yolu = self.tmp / "eski_tablo.xls"

        t0 = time.time()
        hedef = ms_office_com.donustur(xlsx_yolu, xls_yolu, tur="excel")
        self._sure("excel: xlsx->xls", t0)
        self.assertEqual(hedef, xls_yolu)
        self.assertEqual(xls_yolu.read_bytes()[:8], ms_office_com.OLE_IMZA)

        space = self._space("space_excel")
        shutil.copyfile(xls_yolu, space / "sources" / "raw" / "eski_tablo.xls")
        t0 = time.time()
        n = self.ofis.isle(space, sessiz=True)
        self._sure("excel: .xls ofis_donustur.isle (xls->xlsx + xlsx hatti)", t0)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})
        md = (space / "cleaned" / "eski-tablo" / "eski-tablo.md").read_text(encoding="utf-8")
        self.assertIn("## Sayfa 1: Ozet", md)
        self.assertIn("=SUM(A1:A3) (önbellek: 60)", md)
        self.assertIn("12,5%", md)
        self.assertIn("1 formül", md)
        self.assertNotIn("formül metni yok", md)
        meta = json.loads((space / "cleaned" / "eski-tablo" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["kind"], "xlsx")
        self.assertEqual(meta["ext"], ".xls")
        self.assertEqual(meta["kaynak_bicim"], ".xls")
        self.assertEqual(meta["ceviri"], "ms-office-com")
        self.assertNotIn("not", meta)
        self.assertIn(meta["engine"], ("openpyxl", "stdlib"))
        self.assertEqual(meta["sheets"][0]["formulas"], 1)
        self.assertEqual(meta["sheets"][0]["range"], "A1:B4")
        tables = [json.loads(ln) for ln in
                  (space / "index" / "tables" / "tables.jsonl").read_text(encoding="utf-8").splitlines()
                  if ln.strip()]
        self.assertEqual(len(tables), 1)
        self.assertEqual(tables[0]["book"], "eski-tablo")
        self.assertEqual(tables[0]["formulas"], 1)
        self.assertEqual(tables[0]["kind"], "xlsx")
        log = (space / "outputs" / "logs" / "ofis_donustur.csv").read_text(encoding="utf-8")
        self.assertIn("eski_tablo.xls,eski-tablo,xlsx,ok", log)

    def test_03_powerpoint_pptx_to_ppt_slayt_metni(self):
        if not _modul_var("pptx"):
            self.skipTest("python-pptx yok")
        from pptx import Presentation
        pr = Presentation()
        slayt = pr.slides.add_slide(pr.slide_layouts[1])
        slayt.shapes.title.text = "KOVAN Eski Sunum"
        slayt.placeholders[1].text = "Birinci madde\nIkinci madde"
        pptx_yolu = self.tmp / "eski_sunum_kaynak.pptx"
        pr.save(pptx_yolu)
        ppt_yolu = self.tmp / "eski_sunum.ppt"

        t0 = time.time()
        hedef = ms_office_com.donustur(pptx_yolu, ppt_yolu, tur="powerpoint")
        self._sure("powerpoint: pptx->ppt", t0)
        self.assertEqual(hedef, ppt_yolu)
        self.assertEqual(ppt_yolu.read_bytes()[:8], ms_office_com.OLE_IMZA)

        space = self._space("space_ppt")
        shutil.copyfile(ppt_yolu, space / "sources" / "raw" / "eski_sunum.ppt")
        t0 = time.time()
        n = self.metin.isle(space, sessiz=True)
        self._sure("powerpoint: .ppt metin_donustur.isle (ppt->pptx + pptx hatti)", t0)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})
        md = (space / "cleaned" / "eski-sunum" / "eski-sunum.md").read_text(encoding="utf-8")
        self.assertIn("## Slayt 1: KOVAN Eski Sunum", md)
        self.assertIn("- Birinci madde", md)
        self.assertIn("- Ikinci madde", md)
        meta = json.loads((space / "cleaned" / "eski-sunum" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["kind"], "pptx")
        self.assertEqual(meta["ext"], ".ppt")
        self.assertEqual(meta["kaynak_bicim"], ".ppt")
        self.assertEqual(meta["ceviri"], "ms-office-com")
        self.assertGreaterEqual(len(meta["slides"]), 1)
        self.assertEqual(meta["slides"][0]["title"], "KOVAN Eski Sunum")
        self.assertEqual(meta["slides"][0]["bullets"], 2)
        slides = [json.loads(ln) for ln in
                  (space / "index" / "slides.jsonl").read_text(encoding="utf-8").splitlines()
                  if ln.strip()]
        self.assertEqual(slides[0]["book"], "eski-sunum")
        self.assertEqual(slides[0]["title"], "KOVAN Eski Sunum")
        self.assertEqual(slides[0]["bullets"], 2)

    # --- .xls calamine geri donusu (gercek xls uzerinde) -------------------
    def test_04_xls_com_yokken_calamine_ve_durust_not(self):
        if not _modul_var("openpyxl") or not _modul_var("python_calamine"):
            self.skipTest("openpyxl/python-calamine yok")
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws["A1"] = 5
        ws["A2"] = 7
        ws["A3"] = "=A1+A2"
        xlsx_yolu = self.tmp / "geri_kaynak.xlsx"
        wb.save(xlsx_yolu)
        xls_yolu = self.tmp / "geri_donus.xls"
        ms_office_com.donustur(xlsx_yolu, xls_yolu, tur="excel")

        # 1) COM kapali (env): dogrudan calamine dali + durust not
        space = self._space("space_geri")
        shutil.copyfile(xls_yolu, space / "sources" / "raw" / "geri_donus.xls")
        with mock.patch.dict(os.environ, {"KOVAN_MSOFFICE_COM": "0"}):
            n = self.metin.isle(space, sessiz=True)
        self.assertEqual(n, {"islenen": 1, "atlanan": 0, "hatali": 0})
        md = (space / "cleaned" / "geri-donus" / "geri-donus.md").read_text(encoding="utf-8")
        self.assertIn("xls: formül metni yok", md)
        self.assertIn("| 12 |", md)  # onbellek deger
        meta = json.loads((space / "cleaned" / "geri-donus" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual((meta["kind"], meta["engine"], meta["ext"]), ("xlsx", "calamine", ".xls"))
        self.assertEqual((meta["kaynak_bicim"], meta["ceviri"]), (".xls", "yok"))
        self.assertIn("formül metni yok", meta["not"])
        self.assertNotIn("ceviri_hata", meta)
        self.assertEqual(meta["sheets"][0]["formulas"], 0)

        # 2) COM acik ama donustur MsOfficeHata veriyor -> calamine + ceviri_hata
        with mock.patch.object(ms_office_com, "donustur",
                               side_effect=ms_office_com.MsOfficeHata("sahte com hatasi")):
            sonuc = self.ofis.xls_donustur(xls_yolu, "geri-donus")
        m2 = sonuc["meta"]
        self.assertEqual((m2["engine"], m2["ext"], m2["ceviri"]), ("calamine", ".xls", "yok"))
        self.assertEqual(m2["kaynak_bicim"], ".xls")
        self.assertIn("sahte com hatasi", m2["ceviri_hata"])
        self.assertIn("formül metni yok", m2["not"])
        self.assertIn("formül metni yok", sonuc["md"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

# -*- coding: utf-8 -*-
"""H4 — kurulum / requirements.txt testleri (ag YOK; dosya taramasi + saf fonksiyonlar).

Kapsam:
  - requirements.txt: tum satirlar tam pin (ad==surum), cift pin yok, yasak secenek yok,
    PyTorch cu126 ek kanali (--extra-index-url) + torch==2.7.1+cu126, ofis/medya/kod pinleri,
    kodun import ettigi ucuncu taraf modullerin karsiligi listede.
  - scripts/kur_kovan.py: requirements_denetle / check_requirements / kur_komutu / --kur --kuru
    (gercek kurulum yapilmaz; komut kurma ve denetim saf fonksiyonlarla test edilir).
"""
import re
import sys
import tempfile
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK / "scripts"))
import kur_kovan as kk  # noqa: E402

REQ = KOK / "requirements.txt"
PIN_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9][A-Za-z0-9._+!-]*)$")
TORCH_KANAL = "--extra-index-url https://download.pytorch.org/whl/cu126"
TORCH_PIN = "torch==2.7.1+cu126"


def _norm(ad: str) -> str:
    return ad.lower().replace("_", "-")


def _ayristir(yol: Path = REQ):
    """(pinler {ad: surum}, secenekler [str], hatalar [str])."""
    pinler, secenekler, hatalar = {}, [], []
    for no, ham in enumerate(yol.read_text(encoding="utf-8").splitlines(), 1):
        s = ham.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("-"):
            secenekler.append(s)
            continue
        m = PIN_RE.match(s)
        if not m:
            hatalar.append(f"satir {no}: tam pin degil: {s!r}")
            continue
        ad = _norm(m.group(1))
        if ad in pinler:
            hatalar.append(f"satir {no}: cift pin: {ad}")
            continue
        pinler[ad] = m.group(2)
    return pinler, secenekler, hatalar


class RequirementsDosyaTestleri(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pinler, cls.secenekler, cls.hatalar = _ayristir()

    def test_tum_satirlar_tam_pin(self):
        self.assertEqual(self.hatalar, [])
        self.assertGreaterEqual(len(self.pinler), 190)  # 8. tur: ~200 paket
        # surumler bos degil; satirlarda bosluk/serbest surum isareti yok
        for ad, surum in self.pinler.items():
            self.assertRegex(ad, r"^[a-z0-9][a-z0-9.-]*$")
            self.assertRegex(surum, r"^[A-Za-z0-9][A-Za-z0-9._+!-]*$")

    def test_torch_kanali_ve_pini(self):
        self.assertIn(TORCH_KANAL, self.secenekler)
        self.assertEqual(self.pinler.get("torch"), "2.7.1+cu126")
        # torch kanali dosyada torch satirindan ONCE gelmeli (okunurluk + pip/uv sirasi)
        satirlar = [x.strip() for x in REQ.read_text(encoding="utf-8").splitlines()]
        self.assertLess(satirlar.index(TORCH_KANAL), satirlar.index(TORCH_PIN))
        # tek ek kanal: baska --index-url / --extra-index-url yok (CPU tekeri yorumda)
        ek = [s for s in self.secenekler if s.startswith("--extra-index-url")]
        self.assertEqual(ek, [TORCH_KANAL])
        self.assertFalse([s for s in self.secenekler if s.startswith("--index-url")])

    def test_gerekli_ofis_medya_kod_paketleri(self):
        # 8. turda eklenen ofis/medya/kod paketleri (H4: listede yoktu)
        zorunlu = ("openpyxl", "python-pptx", "python-docx", "mammoth", "python-calamine",
                   "faster-whisper", "pillow-heif", "av", "ctranslate2", "onnxruntime",
                   "tree-sitter", "tree-sitter-language-pack", "setuptools", "cobble")
        for ad in zorunlu:
            self.assertIn(ad, self.pinler, f"requirements.txt eksik: {ad}")
        # surum catismasi duzeltmeleri (faster-whisper/ctranslate2 uyumu + setuptools<81)
        self.assertEqual(self.pinler["ctranslate2"], "4.6.0")
        self.assertEqual(self.pinler["onnxruntime"], "1.20.1")
        self.assertEqual(self.pinler["setuptools"], "80.10.2")

    def test_cift_pin_ve_yasak_satir_yok(self):
        # ayni paket iki kez (normalize ad) yok: _ayristir hata listesi bos
        adlar = []
        for ham in REQ.read_text(encoding="utf-8").splitlines():
            s = ham.strip()
            if not s or s.startswith("#") or s.startswith("-"):
                continue
            adlar.append(_norm(s.split("==", 1)[0]))
        self.assertEqual(len(adlar), len(set(adlar)))
        # yasak secenekler / yerel yol / VCS / ortam isaretci yok
        metin = REQ.read_text(encoding="utf-8")
        for yasak in ("--trusted-host", "--find-links", "--editable", "file://", "git+", "http://"):
            self.assertNotIn(yasak, metin, yasak)
        for ham in metin.splitlines():
            s = ham.strip()
            if not s or s.startswith("#"):
                continue
            self.assertNotIn(" ; ", s)
            self.assertNotIn("[", s)  # extras: ad[ekstra]==surum kabul edilmez
            self.assertNotIn(">=", s)
            self.assertNotIn("~=", s)

    def test_kodun_import_ettigi_paketler_listede(self):
        # scripts/ icindeki ucuncu taraf import -> dagitim adi (requirements'ta karsiligi olmali)
        esleme = {
            "yaml": "pyyaml", "numpy": "numpy", "pypdf": "pypdf", "pypdfium2": "pypdfium2",
            "pdfplumber": "pdfplumber", "PIL": "pillow", "docx": "python-docx",
            "pptx": "python-pptx", "openpyxl": "openpyxl", "mammoth": "mammoth",
            "python_calamine": "python-calamine", "faster_whisper": "faster-whisper",
            "pillow_heif": "pillow-heif", "av": "av", "ctranslate2": "ctranslate2",
            "onnxruntime": "onnxruntime", "tree_sitter": "tree-sitter",
            "tree_sitter_language_pack": "tree-sitter-language-pack",
            "bs4": "beautifulsoup4", "lxml": "lxml", "rapidfuzz": "rapidfuzz",
            "networkx": "networkx", "scipy": "scipy", "sklearn": "scikit-learn",
            "requests": "requests", "dotenv": "python-dotenv", "psutil": "psutil",
            "tiktoken": "tiktoken", "tokenizers": "tokenizers", "transformers": "transformers",
            "sentence_transformers": "sentence-transformers", "torch": "torch",
            "markdownify": "markdownify", "markdown2": "markdown2", "magika": "magika",
            "filetype": "filetype", "xlsxwriter": "xlsxwriter", "marker": "marker-pdf",
            "surya": "surya-ocr", "openai": "openai", "anthropic": "anthropic",
        }
        for modul, dagitim in esleme.items():
            self.assertIn(dagitim, self.pinler, f"{modul} importunun paketi listede yok: {dagitim}")


class KurKovanRequirementsTestleri(unittest.TestCase):
    def test_worktree_requirements_gecer(self):
        r = kk.requirements_denetle(REQ)
        self.assertEqual(r["hata"], [])
        self.assertEqual(r["pin_sayisi"], len(_ayristir()[0]))
        self.assertIn(TORCH_KANAL, r["extra_index"])

    def test_check_requirements_pass_satiri(self):
        rows = []
        kk.check_requirements(rows, REQ)
        self.assertEqual(len(rows), 1)
        durum, ad, ayrinti = rows[0]
        self.assertEqual(durum, kk.PASS)
        self.assertEqual(ad, "kurulum:requirements.txt")
        self.assertIn("tam pin", ayrinti)
        self.assertIn("cu126", ayrinti)

    def test_bozuk_requirements_hata_verir(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "requirements.txt"
            p.write_text(
                "# baslik\n"
                "torch==2.7.1\n"          # yanlis torch pini (cu126 yok)
                "requests>=2.0\n"          # tam pin degil
                "Pillow==13.0.0\n"
                "pillow==13.0.0\n"         # cift pin (normalize ad)
                "--index-url https://example.invalid/simple\n",  # yasak secenek
                encoding="utf-8")
            r = kk.requirements_denetle(p)
            h = " | ".join(r["hata"])
            self.assertIn("tam pin degil", h)
            self.assertIn("cift pin", h)
            self.assertIn("torch pini", h)
            self.assertIn("eksik: " + TORCH_KANAL, h)
            self.assertIn("yasak secenek", h)
            rows = []
            kk.check_requirements(rows, p)
            self.assertEqual(rows[0][0], kk.FAIL)
            # olmayan dosya da FAIL (istisna degil)
            rows2 = []
            kk.check_requirements(rows2, Path(t) / "yok.txt")
            self.assertEqual(rows2[0][0], kk.FAIL)

    def test_torch_baska_pinlenirse_ve_kanal_yoksa_hata(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "requirements.txt"
            p.write_text("torch==2.7.1\nnumpy==2.4.6\n", encoding="utf-8")
            r = kk.requirements_denetle(p)
            h = " | ".join(r["hata"])
            self.assertIn("torch pini", h)
            self.assertIn("eksik: " + TORCH_KANAL, h)

    def test_kur_komutu_uv_ve_pip(self):
        cmd, arac = kk.kur_komutu(REQ, kuru=True, uv_var="C:/arac/uv.exe")
        self.assertEqual(arac, "uv")
        self.assertEqual(cmd[0], "C:/arac/uv.exe")
        self.assertEqual(cmd[1:3], ["pip", "install"])
        self.assertIn("--index-strategy", cmd)
        self.assertIn("unsafe-best-match", cmd)
        self.assertIn("--dry-run", cmd)
        self.assertEqual(cmd[cmd.index("--python") + 1], sys.executable)  # aktif VIRTUAL_ENV'e degil, bize coz
        self.assertEqual(cmd[cmd.index("-r") + 1], str(Path(REQ)))
        # tam kurulum (kuru degil): --dry-run yok
        cmd2, _ = kk.kur_komutu(REQ, kuru=False, uv_var="C:/arac/uv.exe")
        self.assertNotIn("--dry-run", cmd2)
        # uv yoksa pip: python -m pip install -r ...
        cmd3, arac3 = kk.kur_komutu(REQ, kuru=True, uv_var="")
        self.assertEqual(arac3, "pip")
        self.assertEqual(cmd3[:4], [sys.executable, "-m", "pip", "install"])
        self.assertIn("--dry-run", cmd3)
        self.assertEqual(cmd3[cmd3.index("-r") + 1], str(Path(REQ)))

    def test_kuru_yardimi_argumansiz_kur_ile_reddedilir(self):
        with self.assertRaises(SystemExit) as cm:
            kk.main(["--kuru"])
        self.assertEqual(cm.exception.code, 2)


if __name__ == "__main__":
    unittest.main()

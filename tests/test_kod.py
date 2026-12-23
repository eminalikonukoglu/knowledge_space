# -*- coding: utf-8 -*-
"""KOVAN kod dönüştürücü (scripts/kod_donustur.py) + sembol indeksi + space_kod testleri.

Torch/model/GPU/ağ GEREKTİRMEZ; tüm koşular geçici mini-space'lerde yapılır.
Kapsam: sembol çıkarma (dekoratör/async/sınıf/metot/property/iç içe/Unicode/kodlama),
donustur_eser md biçimi (tekil artan <!-- s.N -->, her blok ≤ 2400 kar, parçalı uzun sembol),
_meta.json + symbols.jsonl, isle() uçtan uca (CSV, resume/redo, hata izolasyonu),
sembol_indeksi.yaz/oku, space_kod.cmd_symbol, runtime/scripts+tests taban 49 .py smoke.

Koşu (runtime kökünden):
  python -m unittest discover -s tests -p "test_kod.py" -v
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"

_env_tmp = os.environ.get("KOVAN_TEST_TMP", "")
if _env_tmp and Path(_env_tmp).is_dir():
    _temp_base = Path(_env_tmp)
else:
    _temp_base = Path(tempfile.gettempdir())

MARKER = re.compile(r"^<!--\s*s\.(\d+)\s*-->$", re.M)
TSV_BASLIK = "book\tpath\tname\ttype\tcontainer\tline_start\tline_end\tsig\tdoc90\tno"

# K5 ölçümündeki taban 49 dosya (HEAD a5f5e39: 35 scripts + 14 tests) — diğer ajanların
# eklediği yeni dosyalardan etkilenmemek için açık liste.
TABAN_DOSYALAR = [
    "scripts/ask_kovan.py", "scripts/batch_extract.py", "scripts/build_fact_cards.py",
    "scripts/build_vector_index.py", "scripts/calibrate_concurrency.py", "scripts/discover_provider.py",
    "scripts/drm_temiz.py", "scripts/esik_kalibrasyon.py", "scripts/graf_norm.py", "scripts/hybrid_ask.py",
    "scripts/kalibrasyon2.py", "scripts/kanit_sayfa.py", "scripts/kart_sayfa.py", "scripts/korpus_zemin.py",
    "scripts/kovan_grind.py", "scripts/kovan_llm.py", "scripts/kovan_paths.py", "scripts/kur_kovan.py",
    "scripts/lightrag_feed.py", "scripts/lightrag_ingest.py", "scripts/marker_dilimli.py",
    "scripts/marker_runner.py", "scripts/metin_donustur.py", "scripts/migrate_faz_b.py",
    "scripts/motor_yaris.py", "scripts/olcek_bench.py", "scripts/pdf_bul_ve_indir.py",
    "scripts/ram_analizi.py", "scripts/retrieval_smoke.py", "scripts/shim_server.py",
    "scripts/sistem_durumu.py", "scripts/space_explore.py", "scripts/space_pack.py",
    "scripts/verify_corpus.py", "scripts/yeni_petek.py",
    "tests/test_batch_extract.py", "tests/test_esik_kalibrasyon.py", "tests/test_fact_cards.py",
    "tests/test_fixes.py", "tests/test_grinder.py", "tests/test_kanit_sayfa.py", "tests/test_kart_sayfa.py",
    "tests/test_kovan_llm.py", "tests/test_marker_dilimli.py", "tests/test_marker_ram.py",
    "tests/test_metin.py", "tests/test_portability.py", "tests/test_ram_limit.py", "tests/test_ret_kalite.py",
]

ORNEK = '''"""Örnek modül dokümanı.

Çok satırlı açıklama.
"""
import os
from pathlib import Path
MAX = 10
TABLO = {"a": 1}

@decorator
@another(1)
def topla(a: int, b: int = 2) -> int:
    """Topla iki sayı.

    Detay satırı.
    """
    def ic_topla(x):
        return x + 1
    return ic_topla(a) + b

async def getir(x):
    """Asenkron getir."""
    return x

class Foo(Base):
    """Foo sınıfı."""
    def __init__(self, x):
        self.x = x

    @property
    def ad(self) -> str:
        """Ad özelliği."""
        return "foo"

    @staticmethod
    def yap(x):
        return x * 2

    @classmethod
    def olustur(cls):
        class IcSinif:
            def ic_metot(self):
                return 0
        return cls(1)

    async def calis(self):
        return 1
'''


def load_mod(ad: str, dosya: Path):
    spec = importlib.util.spec_from_file_location(ad, str(dosya))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_temp_dir(prefix="kod_test_"):
    return Path(tempfile.mkdtemp(prefix=prefix, dir=str(_temp_base)))


def make_space(root: Path) -> Path:
    for sub in ("sources/raw", "cleaned", "outputs/logs", "index"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def page_markers(md: str):
    """Satır-başı/sonu sabit <!-- s.N --> işaretleri → [(N, blok_metni), ...]."""
    parts = MARKER.split(md)
    return [(int(parts[i]), parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]


def ln(src: str, parca: str) -> int:
    """Kaynakta `parca` içeren ilk satırın 1-tabanlı numarası."""
    for i, satir in enumerate(src.split("\n"), 1):
        if parca in satir:
            return i
    raise AssertionError(f"parça bulunamadı: {parca!r}")


class KodTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kd = load_mod("kod_donustur_under_test", SCRIPTS / "kod_donustur.py")
        cls.si = load_mod("sembol_indeksi_under_test", SCRIPTS / "sembol_indeksi.py")
        cls.sk = load_mod("space_kod_under_test", SCRIPTS / "space_kod.py")

    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.space = make_space(self.tmp / "space")
        self.raw = self.space / "sources" / "raw"
        self.cleaned = self.space / "cleaned"


# --------------------------------------------------------------------------- #
# sembol_cikar
# --------------------------------------------------------------------------- #
class SembolCikarTests(KodTestBase):
    def _yaz(self, ad: str, icerik, kodlama="utf-8") -> Path:
        p = self.tmp / ad
        if isinstance(icerik, bytes):
            p.write_bytes(icerik)
        else:
            p.write_text(icerik, encoding=kodlama)
        return p

    def test_ornek_semboller_alanlar(self):
        p = self._yaz("ornek.py", ORNEK)
        syms = self.kd.sembol_cikar(p)
        self.assertEqual([(s["name"], s["type"], s["container"]) for s in syms], [
            ("topla", "def", ""), ("getir", "async def", ""), ("Foo", "class", ""),
            ("__init__", "method", "Foo"), ("ad", "method", "Foo"), ("yap", "method", "Foo"),
            ("olustur", "method", "Foo"), ("calis", "method", "Foo"),
        ])
        # iç içe fonksiyon/sınıf ayrı sembol değil
        adlar = {s["name"] for s in syms}
        for gizli in ("ic_topla", "IcSinif", "ic_metot"):
            self.assertNotIn(gizli, adlar)
        gerekli = {"no", "name", "type", "container", "line_start", "line_end",
                   "signature", "doc_chars", "doc"}
        for i, s in enumerate(syms, 1):
            self.assertEqual(set(s.keys()), gerekli)
            self.assertEqual(s["no"], i)
            self.assertEqual(s["doc_chars"], len(s["doc"]))
            self.assertNotIn("\n", s["signature"])
            self.assertTrue(s["line_start"] <= s["line_end"])
            self.assertNotIn("@", s["signature"].split("(")[0])

        by = {s["name"]: s for s in syms}
        t = by["topla"]
        self.assertEqual(t["line_start"], ln(ORNEK, "@decorator"))
        self.assertEqual(t["line_end"], ln(ORNEK, "return ic_topla(a) + b"))
        self.assertTrue(t["signature"].startswith("def topla("))
        self.assertIn("a: int", t["signature"])
        self.assertIn("b: int", t["signature"])
        self.assertTrue(t["signature"].endswith("-> int"))
        self.assertEqual(t["doc"], "Topla iki sayı.\n\nDetay satırı.")

        g = by["getir"]
        self.assertEqual(g["line_start"], ln(ORNEK, "async def getir(x):"))
        self.assertEqual(g["signature"], "async def getir(x)")

        f = by["Foo"]
        self.assertEqual(f["signature"], "class Foo(Base)")
        self.assertEqual(f["doc"], "Foo sınıfı.")
        self.assertEqual(f["line_start"], ln(ORNEK, "class Foo(Base):"))
        self.assertEqual(f["line_end"], ln(ORNEK, "return 1"))

        a = by["ad"]
        self.assertEqual(a["container"], "Foo")
        self.assertEqual(a["line_start"], ln(ORNEK, "@property"))
        self.assertEqual(a["line_end"], ln(ORNEK, 'return "foo"'))
        self.assertEqual(a["signature"], "def ad(self) -> str")
        self.assertEqual(a["doc"], "Ad özelliği.")

        self.assertEqual(by["calis"]["type"], "method")
        self.assertEqual(by["calis"]["signature"], "async def calis(self)")
        self.assertEqual(by["yap"]["line_start"], ln(ORNEK, "@staticmethod"))
        self.assertEqual(by["olustur"]["line_start"], ln(ORNEK, "@classmethod"))
        self.assertEqual(by["__init__"]["line_end"], ln(ORNEK, "self.x = x"))

    def test_unicode_ad_ve_docstring(self):
        src = ('"""Türkçe modül."""\n\n'
               'def çözümle(metin: str) -> str:\n'
               '    """Türkçe çözümleme: ğüşiöç ĞÜŞİÖÇ."""\n'
               '    return metin.upper()\n')
        p = self._yaz("unicode_ornek.py", src)
        syms = self.kd.sembol_cikar(p)
        self.assertEqual(len(syms), 1)
        s = syms[0]
        self.assertEqual(s["name"], "çözümle")
        self.assertIn("çözümle", s["signature"])
        self.assertTrue(s["signature"].endswith("-> str"))
        self.assertEqual(s["doc"], "Türkçe çözümleme: ğüşiöç ĞÜŞİÖÇ.")

    def test_cp1254_kodlama_cerezi(self):
        src = ("# -*- coding: cp1254 -*-\n"
               "# yorum: ğüşiöç\n"
               "def cozum(metin):\n"
               '    """Türkçe: ğüşiöç."""\n'
               "    return 'ğüşiöç'\n")
        p = self._yaz("cp1254_ornek.py", src.encode("cp1254"))
        syms = self.kd.sembol_cikar(p)
        self.assertEqual(len(syms), 1)
        self.assertEqual(syms[0]["doc"], "Türkçe: ğüşiöç.")
        self.assertEqual(syms[0]["line_start"], 3)
        self.assertEqual(syms[0]["line_end"], 5)

    def test_bos_dosya(self):
        p = self._yaz("bos.py", "")
        self.assertEqual(self.kd.sembol_cikar(p), [])
        eser = self.kd.donustur_eser(p, "bos")
        self.assertTrue(eser["md"].startswith("<!-- s.1 -->\n# bos"))
        self.assertEqual(eser["symbols"], [])
        self.assertEqual(eser["meta"], {"kind": "py", "redacted": 0, "symbols": 1,
                                        "lines": 0, "lang": "py"})

    def test_syntax_hatasi(self):
        p = self._yaz("bozuk.py", "def kirik(:\n    pass\n")
        with self.assertRaises(SyntaxError):
            self.kd.sembol_cikar(p)
        with self.assertRaises(SyntaxError):
            self.kd.donustur_eser(p, "bozuk")

    def test_ikili_dosya(self):
        p = self._yaz("ikili.py", b"\x00\x01\x02def x(): pass\n")
        with self.assertRaises(ValueError):
            self.kd.sembol_cikar(p)
        with self.assertRaises(ValueError):
            self.kd.donustur_eser(p, "ikili")


# --------------------------------------------------------------------------- #
# donustur_eser
# --------------------------------------------------------------------------- #
class DonusturEserTests(KodTestBase):
    def _eser(self, ad="ornek.py", icerik=ORNEK, slug="ornek"):
        p = self.tmp / ad
        if isinstance(icerik, bytes):
            p.write_bytes(icerik)
        else:
            p.write_text(icerik, encoding="utf-8")
        return self.kd.donustur_eser(p, slug)

    def test_md_bicimi_ve_meta(self):
        eser = self._eser()
        self.assertEqual(set(eser.keys()), {"md", "meta", "symbols"})
        md = eser["md"]
        self.assertTrue(md.startswith("<!-- s.1 -->\n# ornek\n"))
        bloklar = page_markers(md)
        nolar = [n for n, _ in bloklar]
        self.assertEqual(nolar, list(range(1, len(bloklar) + 1)))   # tekil + artan
        self.assertEqual(md.count("<!-- s."), len(bloklar))         # gizli/tekrar işaret yok
        for n, b in bloklar:
            self.assertLessEqual(len(b), 2400, f"s.{n} 2400 kar sınırını aştı: {len(b)}")
            self.assertEqual(b.count("```") % 2, 0, f"s.{n} kod çiti dengesiz")
            self.assertTrue(b.startswith("#"))

        mod = bloklar[0][1]
        self.assertIn("Örnek modül dokümanı.", mod)
        self.assertIn("Çok satırlı açıklama.", mod)
        self.assertIn("## Importlar", mod)
        self.assertIn("`import os`", mod)
        self.assertIn("`from pathlib import Path`", mod)
        self.assertIn("## Sabitler", mod)
        self.assertIn("`MAX = 10`", mod)
        self.assertIn("`TABLO = {'a': 1}`", mod)

        # 8. tur: s.1 özetten sonra "## Modül kodu" bloğu (tam üst düzey kod), semboller ondan sonra
        self.assertTrue(bloklar[1][1].startswith("## Modül kodu"))
        mod_kod = bloklar[1][1]
        self.assertIn("## Modül kodu", mod_kod)
        self.assertIn("```python\n", mod_kod)
        self.assertTrue(mod_kod.endswith("```"))
        for beklenen in ("import os", "from pathlib import Path", "MAX = 10",
                         'TABLO = {"a": 1}'):                       # orijinal kaynak satırı (tam değer)
            self.assertIn(beklenen, mod_kod)

        # başlıklar ve eşleşme: her symbols satırının no'su doğru blokta
        rows = eser["symbols"]
        self.assertEqual(len(rows), 8)
        self.assertTrue(all(r["no"] > 2 for r in rows))             # s.1 özet + s.2 modül kodu
        baslik_beklenen = {
            "topla": "## def topla (L%d-L%d)" % (ln(ORNEK, "@decorator"), ln(ORNEK, "return ic_topla(a) + b")),
            "getir": "## async def getir (L%d-L%d)" % (ln(ORNEK, "async def getir"), ln(ORNEK, "async def getir") + 2),
            "Foo": "## class Foo (L%d-L%d)" % (ln(ORNEK, "class Foo"), ln(ORNEK, "return 1")),
            "ad": "## method Foo.ad (L%d-L%d)" % (ln(ORNEK, "@property"), ln(ORNEK, 'return "foo"')),
            "__init__": "## method Foo.__init__",
            "olustur": "## method Foo.olustur",
            "calis": "## method Foo.calis",
            "yap": "## method Foo.yap",
        }
        blok_haritasi = dict(bloklar)
        gorulen = []
        for r in rows:
            gerekli = {"no", "name", "type", "container", "line_start", "line_end",
                       "signature", "doc_chars", "doc"}
            self.assertEqual(set(r.keys()), gerekli)
            self.assertIn(r["name"], baslik_beklenen)
            self.assertIn(baslik_beklenen[r["name"]], blok_haritasi[r["no"]])
            self.assertIn("```python\n", blok_haritasi[r["no"]])
            self.assertTrue(blok_haritasi[r["no"]].endswith("```"))
            gorulen.append(r["no"])
        self.assertEqual(gorulen, sorted(set(gorulen)))            # artan + tekil
        self.assertEqual(len(set(gorulen)), len(rows))
        topla_blok = blok_haritasi[rows[0]["no"]]
        self.assertIn("def topla(a: int, b: int=2) -> int", topla_blok)
        self.assertIn("Topla iki sayı.", topla_blok)
        self.assertIn("return ic_topla(a) + b", topla_blok)

        self.assertEqual(eser["meta"], {"kind": "py", "redacted": 0, "symbols": len(bloklar),
                                        "lines": len(ORNEK.splitlines()), "lang": "py"})

    def test_uzun_sembol_parcalanir(self):
        govde = "\n".join(f'    deger_{i} = "satir {i} " + "x" * 30' for i in range(100))
        src = ('"""Uzun modül."""\nimport os\n\n'
               'def uzun_fonksiyon(a, b=1):\n'
               '    """Uzun docstring.\n\n    Detay.\n    """\n'
               + govde + '\n    return a + b\n\n'
               'def kisa():\n    return 1\n')
        self.assertGreater(len(src), 3000)
        eser = self._eser("uzun.py", src, "uzun")
        bloklar = page_markers(eser["md"])
        self.assertEqual([n for n, _ in bloklar], list(range(1, len(bloklar) + 1)))
        for n, b in bloklar:
            self.assertLessEqual(len(b), 2400, f"s.{n}: {len(b)}")
            self.assertEqual(b.count("```") % 2, 0, f"s.{n} çit dengesiz")
        satirlar = dict(bloklar)
        uzun_rows = [r for r in eser["symbols"] if r["name"] == "uzun_fonksiyon"]
        self.assertGreaterEqual(len(uzun_rows), 2)
        # aynı ad her blokta ayrı satır, no tekil artan
        nolar = [r["no"] for r in eser["symbols"]]
        self.assertEqual(nolar, sorted(set(nolar)))
        self.assertEqual(len(nolar), len(eser["symbols"]))
        for r in uzun_rows:
            self.assertIn("## def uzun_fonksiyon", satirlar[r["no"]])
            self.assertTrue(satirlar[r["no"]].endswith("```"))
        self.assertIn("parça 2", satirlar[uzun_rows[1]["no"]])
        self.assertIn("Uzun docstring.", satirlar[uzun_rows[0]["no"]])
        self.assertEqual(eser["meta"]["symbols"], len(bloklar))
        self.assertEqual(len(eser["symbols"]), len(uzun_rows) + 1)   # + kisa
        # satır sınırından bölme: parçalar "\n" ile birleşince orijinal gövde
        parcalar = []
        for r in uzun_rows:
            m = re.search(r"```python\n(.*)\n```$", satirlar[r["no"]], re.S)
            self.assertIsNotNone(m)
            parcalar.append(m.group(1))
        kaynak_satirlari = src.split("\n")
        orijinal = "\n".join(kaynak_satirlari[uzun_rows[0]["line_start"] - 1: uzun_rows[0]["line_end"]])
        self.assertEqual("\n".join(parcalar), orijinal)
        self.assertIn("return a + b", eser["md"])

    def test_cok_uzun_tek_satir_ve_dev_docstring(self):
        src = ('def canavar(x):\n'
               '    """' + "D" * 5000 + '"""\n'
               "    s = '" + "a" * 6000 + "'\n"
               "    return s\n")
        eser = self._eser("canavar.py", src, "canavar")
        bloklar = page_markers(eser["md"])
        self.assertEqual([n for n, _ in bloklar], list(range(1, len(bloklar) + 1)))
        for n, b in bloklar:
            self.assertLessEqual(len(b), 2400, f"s.{n}: {len(b)}")
            self.assertEqual(b.count("```") % 2, 0, f"s.{n} çit dengesiz")
        rows = [r for r in eser["symbols"] if r["name"] == "canavar"]
        self.assertGreaterEqual(len(rows), 3)                     # doc + dev satır parçaları
        self.assertEqual([r["no"] for r in rows], sorted(set(r["no"] for r in rows)))
        self.assertEqual(eser["meta"]["symbols"], len(bloklar))
        self.assertTrue(all(r["line_start"] == 1 and r["line_end"] == 4 for r in rows))
        self.assertEqual(bloklar[-1][1].count("```"), 2)
        self.assertTrue(bloklar[-1][1].rstrip().endswith("```"))

    def test_dosya_yazmaz(self):
        p = self.tmp / "saf.py"
        p.write_text("def f():\n    return 1\n", encoding="utf-8")
        once = set(self.tmp.rglob("*"))
        self.kd.donustur_eser(p, "saf")
        self.assertEqual(set(self.tmp.rglob("*")), once)


# --------------------------------------------------------------------------- #
# 8. tur — modül seviyesi kod kaybı düzeltmesi (`## Modül kodu`)
# --------------------------------------------------------------------------- #
class ModulKoduTests(KodTestBase):
    DENETCI = (
        '"""Denetçi örneği modülü."""\n'
        'import os\n'
        'kucuk_harf_sabit = 42\n'
        'UZUN_SABIT = "' + "A" * 300 + 'SON"\n'
        '\n'
        'def yardim():\n'
        '    """Yardımcı."""\n'
        '    return 1\n'
        '\n'
        'print("top-level cagri", yardim())\n'
        '\n'
        'if __name__ == "__main__":\n'
        '    ANA_BLOK_CALISTI = True\n'
        '    for i in range(3):\n'
        '        print("ana dongu", i)\n'
    )

    def _yaz(self, ad: str, icerik: str) -> Path:
        p = self.tmp / ad
        p.write_text(icerik, encoding="utf-8")
        return p

    def _mod_kod_bloklari(self, bloklar, baslik="## Modül kodu"):
        return [(n, b) for n, b in bloklar if b.startswith(baslik)]

    def test_denetci_ornegi_modul_kodu_md_de_var(self):
        p = self._yaz("denetci.py", self.DENETCI)
        eser = self.kd.donustur_eser(p, "denetci")
        md = eser["md"]
        # denetçi kanıtı: modül düzeyi her şey md'de VAR
        for beklenen in ("ANA_BLOK_CALISTI", "__main__", "ana dongu", "kucuk_harf_sabit",
                         "top-level cagri", "UZUN_SABIT", "A" * 300 + "SON", "import os",
                         "    ANA_BLOK_CALISTI = True", '        print("ana dongu", i)'):
            self.assertIn(beklenen, md, beklenen[:60])
        bloklar = page_markers(md)
        self.assertEqual([n for n, _ in bloklar], list(range(1, len(bloklar) + 1)))
        for n, b in bloklar:
            self.assertLessEqual(len(b), 2400, f"s.{n}: {len(b)}")
            self.assertEqual(b.count("```") % 2, 0, f"s.{n} çit dengesiz")
        mod_bloklari = self._mod_kod_bloklari(bloklar)
        self.assertGreaterEqual(len(mod_bloklari), 1)
        self.assertEqual(mod_bloklari[0][0], 2)                     # s.1 özet → s.2 modül kodu
        birlesik = "\n".join(b for _n, b in mod_bloklari)
        for beklenen in ("import os", "kucuk_harf_sabit = 42", "A" * 300 + "SON",
                         'print("top-level cagri", yardim())', 'if __name__ == "__main__":',
                         "ANA_BLOK_CALISTI = True", 'print("ana dongu", i)'):
            self.assertIn(beklenen, birlesik)
        # modül docstring'i Modül kodu'nda tekrarlanmaz (özet sayfasında)
        self.assertNotIn("Denetçi örneği modülü", birlesik)
        # özet sayfasındaki Sabitler hâlâ kısa dizin (60 kar) — tam değer Modül kodu'nda
        ozet = bloklar[0][1]
        self.assertIn("## Sabitler (özet; tam değerler: Modül kodu)", ozet)
        self.assertIn("UZUN_SABIT = 'AAA", ozet)
        self.assertIn("…", ozet)

        # semboller modül kodu bloklarından SONRA; no = md'deki gerçek s.N
        rows = eser["symbols"]
        self.assertEqual([r["name"] for r in rows], ["yardim"])
        son_mod_no = max(n for n, _ in mod_bloklari)
        self.assertEqual(rows[0]["no"], son_mod_no + 1)
        self.assertIn("## def yardim", dict(bloklar)[rows[0]["no"]])
        self.assertTrue(rows[0]["no"] > 2)
        self.assertEqual(eser["meta"], {"kind": "py", "redacted": 0, "symbols": len(bloklar),
                                        "lines": len(self.DENETCI.splitlines()), "lang": "py"})

    def test_uzun_modul_kodu_2400_bloklara_bolunur_tam_korunur(self):
        satirlar = (['BIG = """'] + [f"satir_{i:03d} " + "b" * 80 for i in range(70)]
                    + ['"""', "SON_DEGISKEN = 7", 'print("KUYRUK_ISARETI")'])
        src = "\n".join(satirlar) + "\n\n\ndef son():\n    return 1\n"
        self.assertGreater(len("\n".join(satirlar)), 6000)
        p = self._yaz("buyuk_modul.py", src)
        eser = self.kd.donustur_eser(p, "buyuk-modul")
        md = eser["md"]
        bloklar = page_markers(md)
        self.assertEqual([n for n, _ in bloklar], list(range(1, len(bloklar) + 1)))
        for n, b in bloklar:
            self.assertLessEqual(len(b), 2400, f"s.{n}: {len(b)}")
            self.assertEqual(b.count("```") % 2, 0, f"s.{n} çit dengesiz")
        mod_bloklari = self._mod_kod_bloklari(bloklar)
        self.assertGreaterEqual(len(mod_bloklari), 3)                # >6000 kar → ≥3 blok
        self.assertEqual(mod_bloklari[0][0], 2)
        for n, b in mod_bloklari:
            self.assertTrue(b.endswith("```"))
            self.assertIn("```python\n", b)
        self.assertIn("## Modül kodu · parça 2", mod_bloklari[1][1])
        self.assertIn("## Modül kodu · parça 3", mod_bloklari[2][1])
        # parçalar birleşince modül kodu tam (satır sınırından bölme; kayıp yok)
        parcalar = []
        for _n, b in mod_bloklari:
            m = re.search(r"```python\n(.*)\n```$", b, re.S)
            self.assertIsNotNone(m)
            parcalar.append(m.group(1))
        self.assertEqual("\n".join(parcalar), "\n".join(satirlar))
        self.assertIn("KUYRUK_ISARETI", md)
        self.assertIn("satir_069", md)
        self.assertIn("satir_000", md)
        # sembol no'su son modül kodu bloğundan sonra
        son_mod_no = max(n for n, _ in mod_bloklari)
        row = eser["symbols"][0]
        self.assertEqual((row["name"], row["no"]), ("son", son_mod_no + 1))
        self.assertIn("## def son", dict(bloklar)[row["no"]])
        self.assertEqual(eser["meta"]["symbols"], len(bloklar))

    def test_tek_satirlik_dev_sabit_bolunur(self):
        src = 'DEV = "' + "Z" * 5200 + 'BITIS"\n\n\ndef f():\n    return DEV\n'
        p = self._yaz("dev_sabit.py", src)
        eser = self.kd.donustur_eser(p, "dev-sabit")
        bloklar = page_markers(eser["md"])
        mod_bloklari = self._mod_kod_bloklari(bloklar)
        self.assertGreaterEqual(len(mod_bloklari), 3)                # 5200+ kar tek satır → karakterden bölme
        for n, b in bloklar:
            self.assertLessEqual(len(b), 2400, f"s.{n}: {len(b)}")
        parcalar = []
        for _n, b in mod_bloklari:
            m = re.search(r"```python\n(.*)\n```$", b, re.S)
            self.assertIsNotNone(m)
            parcalar.append(m.group(1))
        kod = "".join(parcalar)                                      # tek satır → boşluksuz birleşim
        self.assertEqual(kod, 'DEV = "' + "Z" * 5200 + 'BITIS"')
        self.assertIn("BITIS", eser["md"])
        row = eser["symbols"][0]
        self.assertEqual(row["no"], max(n for n, _ in mod_bloklari) + 1)

    def test_bos_docstring_yorum_ve_sadece_def_davranisi(self):
        # yalnız docstring → Modül kodu yok, tek blok (eski davranış)
        p = self._yaz("sadece_doc.py", '"""Sadece docstring."""\n')
        e = self.kd.donustur_eser(p, "sadece-doc")
        self.assertNotIn("## Modül kodu", e["md"])
        self.assertEqual(len(page_markers(e["md"])), 1)
        self.assertEqual(e["meta"]["symbols"], 1)
        self.assertEqual(e["symbols"], [])
        # yalnız yorum → kod sayılmaz, Modül kodu yok
        p2 = self._yaz("sadece_yorum.py", "# yalnız yorum\n# ikinci satır\n")
        e2 = self.kd.donustur_eser(p2, "sadece-yorum")
        self.assertNotIn("## Modül kodu", e2["md"])
        self.assertEqual(len(page_markers(e2["md"])), 1)
        # yalnız def (import/atama yok) → Modül kodu yok
        p3 = self._yaz("sadece_def.py", "def f():\n    return 1\n")
        e3 = self.kd.donustur_eser(p3, "sadece-def")
        self.assertNotIn("## Modül kodu", e3["md"])
        self.assertEqual(len(page_markers(e3["md"])), 2)             # özet + def f
        # docstring + import + atama → Modül kodu var (import + atama), def yoksa da
        p4 = self._yaz("import_atama.py", '"""D."""\nimport os\nx = 1\n')
        e4 = self.kd.donustur_eser(p4, "import-atama")
        bloklar4 = page_markers(e4["md"])
        self.assertEqual(len(bloklar4), 2)
        self.assertTrue(bloklar4[1][1].startswith("## Modül kodu"))
        self.assertIn("import os", bloklar4[1][1])
        self.assertIn("x = 1", bloklar4[1][1])
        self.assertEqual(e4["symbols"], [])

    def test_coklu_sembol_no_kaymasi(self):
        src = ('"""Çoklu."""\nimport os\nx = 1\nprint(x)\n\n'
               'def a():\n    return 1\n\n'
               'class C:\n    def m(self):\n        return 2\n')
        p = self._yaz("coklu.py", src)
        eser = self.kd.donustur_eser(p, "coklu")
        bloklar = page_markers(eser["md"])
        sozluk = dict(bloklar)
        rows = eser["symbols"]
        self.assertEqual([(r["no"], r["name"], r["type"], r["container"]) for r in rows],
                         [(3, "a", "def", ""), (4, "C", "class", ""), (5, "m", "method", "C")])
        self.assertTrue(sozluk[3].startswith("## def a (L6-L7)"))
        self.assertTrue(sozluk[4].startswith("## class C (L9-L11)"))
        self.assertTrue(sozluk[5].startswith("## method C.m (L10-L11)"))
        self.assertTrue(sozluk[2].startswith("## Modül kodu"))
        for beklenen in ("import os", "x = 1", "print(x)"):
            self.assertIn(beklenen, sozluk[2])
        self.assertEqual(eser["meta"]["symbols"], len(bloklar))
        self.assertEqual(len(bloklar), 5)
        # her rows no'su md'de gerçekten var ve tek
        for r in rows:
            self.assertEqual(eser["md"].count(f"<!-- s.{r['no']} -->"), 1)

    def test_repo_ici_py_modul_kodu(self):
        """repo_donustur içindeki .py de aynı kuralı kullanır: modül kodu + tam sabit + __main__."""
        rd = load_mod("repo_donustur_modul_test", SCRIPTS / "repo_donustur.py")
        space = self.tmp / "repo-space"
        for sub in ("sources/repos", "cleaned", "index", "outputs/logs"):
            (space / sub).mkdir(parents=True, exist_ok=True)
        repo = self.tmp / "modrepo"
        repo.mkdir()
        (repo / "app.py").write_text(self.DENETCI, encoding="utf-8")
        (repo / "README.md").write_text("# Modrepo\n", encoding="utf-8")
        sonuc = rd.isle(space, repo_dir=repo, slug="modrepo", sessiz=True)
        self.assertEqual(sonuc["durum"], "ok")
        md = (space / "cleaned" / "modrepo" / "modrepo.md").read_text(encoding="utf-8")
        for beklenen in ("ANA_BLOK_CALISTI", "__main__", "ana dongu", "kucuk_harf_sabit",
                         "top-level cagri", "A" * 300 + "SON", "## app.py · modül kodu"):
            self.assertIn(beklenen, md, beklenen[:60])
        bloklar = page_markers(md)
        self.assertEqual([n for n, _ in bloklar], list(range(1, len(bloklar) + 1)))
        for n, b in bloklar:
            self.assertLessEqual(len(b), 2400, f"s.{n}: {len(b)}")
            self.assertEqual(b.count("```") % 2, 0, f"s.{n} çit dengesiz")
        mod_bloklari = self._mod_kod_bloklari(bloklar, "## app.py · modül kodu")
        self.assertGreaterEqual(len(mod_bloklari), 1)
        rows = [json.loads(s) for s in (space / "cleaned" / "modrepo" / "symbols.jsonl")
                .read_text(encoding="utf-8").splitlines() if s.strip()]
        yardim = next(r for r in rows if r["name"] == "yardim")
        self.assertIn("## def yardim", dict(bloklar)[yardim["no"]])
        self.assertGreater(yardim["no"], max(n for n, _ in mod_bloklari))
        meta = json.loads((space / "cleaned" / "modrepo" / "_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["kind"], "repo")
        self.assertEqual(meta["files"], 2)
        self.assertEqual(meta["symbols"], len(rows))


# --------------------------------------------------------------------------- #
# isle(): uçtan uca (sources/raw/*.py -> cleaned/<slug>/...+ CSV + sembol indeksi)
# --------------------------------------------------------------------------- #
class IsleTests(KodTestBase):
    def _kur(self):
        self.raw.joinpath("ornek.py").write_text(ORNEK, encoding="utf-8")
        self.raw.joinpath("bozuk.py").write_text("def kirik(:\n    pass\n", encoding="utf-8")
        self.raw.joinpath("bos.py").write_text("", encoding="utf-8")
        self.raw.joinpath("ikili.py").write_bytes(b"\x00\x01\x02def x(): pass\n")
        self.raw.joinpath("çözüm.py").write_text(
            'def çöz(metin):\n    """Türkçe çözümleme."""\n    return metin\n', encoding="utf-8")
        self.raw.joinpath("foo.py").write_text("def foo():\n    return 1\n", encoding="utf-8")
        self.raw.joinpath("cakisma.py").write_text("def cak():\n    return 2\n", encoding="utf-8")
        # rezerve slug'lar: raw PDF 'foo', mevcut cleaned/cakisma (başka tür)
        self.raw.joinpath("foo.pdf").write_bytes(b"%PDF-1.4\n")
        (self.cleaned / "cakisma").mkdir(parents=True, exist_ok=True)
        (self.cleaned / "cakisma" / "cakisma.md").write_text("# eski kitap\n", encoding="utf-8")

    def test_uctan_uca_cikti_ve_log(self):
        self._kur()
        n = self.kd.isle(self.space, sessiz=True)
        self.assertEqual(n["islenen"], 4)      # ornek, cozum, foo-2, cakisma-2
        self.assertEqual(n["hatali"], 3)       # bozuk, bos, ikili
        self.assertEqual(n["atlanan"], 0)
        self.assertEqual(n["semboller"], len(self.kd.sembol_cikar(self.raw / "ornek.py"))
                         + 1 + 1 + 1)

        # slug'lar: PDF ve yabancı cleaned klasörüyle çakışma yok
        self.assertTrue((self.cleaned / "ornek" / "ornek.md").is_file())
        self.assertTrue((self.cleaned / "cozum" / "cozum.md").is_file())
        self.assertTrue((self.cleaned / "foo-2" / "foo-2.md").is_file())
        self.assertTrue((self.cleaned / "cakisma-2" / "cakisma-2.md").is_file())
        self.assertFalse((self.cleaned / "foo").exists())
        self.assertEqual((self.cleaned / "cakisma" / "cakisma.md").read_text(encoding="utf-8"),
                         "# eski kitap\n")     # eski kitaba dokunulmadı
        for slug in ("bozuk", "bos", "ikili"):
            self.assertFalse((self.cleaned / slug).exists())

        # _meta.json + symbols.jsonl + md tutarlı
        d = self.cleaned / "ornek"
        for dosya in (f"{d.name}.md", "_meta.json", "symbols.jsonl"):
            self.assertTrue((d / dosya).is_file(), dosya)
        meta = json.loads((d / "_meta.json").read_text(encoding="utf-8"))
        md = (d / "ornek.md").read_text(encoding="utf-8")
        bloklar = page_markers(md)
        self.assertEqual(meta, {"kind": "py", "redacted": 0, "symbols": len(bloklar),
                                "lines": len(ORNEK.splitlines()), "lang": "py"})
        self.assertEqual([x for x, _ in bloklar], list(range(1, len(bloklar) + 1)))
        rows = [json.loads(s) for s in (d / "symbols.jsonl").read_text(encoding="utf-8").splitlines() if s.strip()]
        self.assertEqual(len(rows), 8)
        self.assertEqual([r["no"] for r in rows], sorted(set(r["no"] for r in rows)))
        self.assertEqual([r["name"] for r in rows], [r["name"] for r in self.kd.sembol_cikar(self.raw / "ornek.py")])

        # CSV log
        csv_p = self.space / "outputs" / "logs" / "kod_donustur.csv"
        satirlar = csv_p.read_text(encoding="utf-8").splitlines()
        self.assertEqual(satirlar[0], "file,slug,status,note,at")
        self.assertEqual(len(satirlar), 1 + 7)
        import csv
        with open(csv_p, encoding="utf-8", newline="") as f:
            kayitlar = list(csv.DictReader(f))
        durum = {r["file"]: r["status"] for r in kayitlar}
        self.assertEqual(durum["ornek.py"], "ok")
        self.assertEqual(durum["çözüm.py"], "ok")
        self.assertEqual(durum["bozuk.py"], "hata")
        self.assertEqual(durum["bos.py"], "hata")
        self.assertEqual(durum["ikili.py"], "hata")
        notlar = {r["file"]: r["note"] for r in kayitlar}
        self.assertIn("SyntaxError", notlar["bozuk.py"])
        self.assertIn("bos dosya", notlar["bos.py"])
        self.assertIn("ikili", notlar["ikili.py"])
        self.assertEqual({r["slug"] for r in kayitlar if r["file"] == "foo.py"}, {"foo-2"})
        self.assertEqual({r["slug"] for r in kayitlar if r["file"] == "cakisma.py"}, {"cakisma-2"})

        # sembol indeksi otomatik güncellendi + space_kod.cmd_symbol uçtan uca
        self.assertTrue((self.space / "index" / "symbols.tsv").is_file())
        tsv = (self.space / "index" / "symbols.tsv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(tsv[0], TSV_BASLIK)
        self.assertEqual(len(tsv) - 1, n["semboller"])
        out = self.sk.cmd_symbol(self.space, "topla")
        self.assertIn("1. ornek: L%d-L%d" % (ln(ORNEK, "@decorator"), ln(ORNEK, "return ic_topla(a) + b")), out)
        self.assertIn("· def topla · Topla iki sayı.", out)
        topla_no = [r["no"] for r in rows if r["name"] == "topla"][0]
        self.assertIn(f"oku: read ornek {topla_no}", out)

    def test_resume_ve_redo(self):
        self._kur()
        n1 = self.kd.isle(self.space, sessiz=True)
        self.assertEqual(n1["islenen"], 4)
        md_p = self.cleaned / "ornek" / "ornek.md"
        mtime1 = md_p.stat().st_mtime_ns
        time.sleep(0.05)
        n2 = self.kd.isle(self.space, sessiz=True)
        self.assertEqual(n2["islenen"], 0)
        self.assertEqual(n2["atlanan"], 4)
        self.assertEqual(n2["hatali"], 3)
        self.assertEqual(md_p.stat().st_mtime_ns, mtime1)        # güncel md yeniden yazılmadı
        time.sleep(0.05)
        n3 = self.kd.isle(self.space, redo=True, sessiz=True)
        self.assertEqual(n3["islenen"], 4)
        self.assertEqual(n3["atlanan"], 0)
        self.assertEqual(n3["hatali"], 3)
        self.assertGreaterEqual(md_p.stat().st_mtime_ns, mtime1)

        csv_p = self.space / "outputs" / "logs" / "kod_donustur.csv"
        satirlar = csv_p.read_text(encoding="utf-8").splitlines()
        self.assertEqual(satirlar[0], "file,slug,status,note,at")
        self.assertEqual(len(satirlar) - 1, 7 + 7 + 7)
        self.assertEqual(sum(1 for s in satirlar if ",atlandi," in s), 4)

    def test_kaynak_yeni_ise_yeniden_donusturulur(self):
        self._kur()
        self.kd.isle(self.space, sessiz=True)
        time.sleep(0.05)
        p = self.raw / "foo.py"
        p.write_text("def foo():\n    return 1\n\ndef foo2():\n    return 2\n", encoding="utf-8")
        n = self.kd.isle(self.space, sessiz=True)
        self.assertEqual(n["islenen"], 1)
        self.assertEqual(n["atlanan"], 3)
        md = (self.cleaned / "foo-2" / "foo-2.md").read_text(encoding="utf-8")
        self.assertIn("## def foo2", md)

    def test_bos_raw_ve_main(self):
        n = self.kd.isle(self.space, sessiz=True)
        self.assertEqual(n, {"islenen": 0, "atlanan": 0, "hatali": 0, "semboller": 0})
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.kd.main([str(self.space)])
        self.assertEqual(rc, 0)
        self.assertIn("no-op", buf.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            rc2 = self.kd.main([str(self.tmp / "olmayan-space")])
        self.assertEqual(rc2, 2)
        self.raw.joinpath("tek.py").write_text("def tek():\n    return 1\n", encoding="utf-8")
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            rc3 = self.kd.main([str(self.space), "--redo"])
        self.assertEqual(rc3, 0)
        self.assertIn("islenen=1", buf2.getvalue())


# --------------------------------------------------------------------------- #
# sembol_indeksi
# --------------------------------------------------------------------------- #
class SembolIndeksiTests(KodTestBase):
    def _symbols_yaz(self, kitap: str, satirlar: list):
        d = self.cleaned / kitap
        d.mkdir(parents=True, exist_ok=True)
        d.joinpath("symbols.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in satirlar), encoding="utf-8")

    def test_yaz_oku_baslik_ve_temizlik(self):
        self._symbols_yaz("zebra", [
            {"no": 2, "name": "foo", "type": "def", "container": "", "line_start": 10, "line_end": 15,
             "signature": "def foo(a,\n b=1) -> int", "doc_chars": 40, "doc": "İlk satır.\n\tİkinci\t satır. " + "x" * 120},
        ])
        self._symbols_yaz("Çilek", [
            {"no": 5, "path": "src\\x.py", "name": "bar", "type": "method", "container": "Foo",
             "line_start": 3, "line_end": 4, "signature": "def bar(self)", "doc_chars": 0, "doc": ""},
            {"no": 9, "path": "src/x.py", "name": "Foo", "type": "class", "container": "",
             "line_start": 1, "line_end": 9, "signature": "class Foo", "doc_chars": 3, "doc": "Sınıf\tözeti"},
        ])
        (self.cleaned / "bos-kitap").mkdir(parents=True, exist_ok=True)
        n = self.si.yaz(self.space)
        self.assertEqual(n, 3)
        p = self.space / "index" / "symbols.tsv"
        metin = p.read_text(encoding="utf-8")
        satirlar = metin.splitlines()
        self.assertEqual(satirlar[0], TSV_BASLIK)
        self.assertEqual(len(satirlar), 4)
        for s in satirlar:
            self.assertEqual(len(s.split("\t")), 10, s)
        # fold'lu sıralama: Çilek (cilek) < zebra; path "" < "src/x.py"
        self.assertEqual([s.split("\t")[0] for s in satirlar[1:]], ["Çilek", "Çilek", "zebra"])
        ilk = satirlar[1].split("\t")
        self.assertEqual(ilk[1], "src/x.py")          # ters bölü düzeltildi
        self.assertEqual((ilk[2], ilk[3], ilk[4], ilk[5], ilk[6], ilk[9]),
                         ("Foo", "class", "", "1", "9", "9"))
        ikinci = satirlar[2].split("\t")
        self.assertEqual((ikinci[2], ikinci[3], ikinci[4]), ("bar", "method", "Foo"))
        zebra = satirlar[3].split("\t")
        self.assertEqual(zebra[1], "")
        self.assertNotIn("\n", zebra[7])
        self.assertNotIn("\t", zebra[7])
        self.assertNotIn("  ", zebra[7])
        self.assertLessEqual(len(zebra[7]), 120)
        self.assertIn("def foo(a, b=1) -> int", zebra[7])
        self.assertNotIn("\t", zebra[8])
        self.assertNotIn("\n", zebra[8])
        self.assertLessEqual(len(zebra[8]), 90)
        self.assertTrue(zebra[8].endswith("…"))
        self.assertFalse((self.space / "index" / "symbols.tsv.tmp").exists())

        rows = self.si.oku(self.space)
        self.assertEqual(len(rows), 3)
        self.assertIsInstance(rows[0]["line_start"], int)
        self.assertIsInstance(rows[0]["no"], int)
        self.assertEqual(rows[2]["name"], "foo")
        self.assertEqual(rows[2]["book"], "zebra")
        # idempotent
        self.assertEqual(self.si.yaz(self.space), 3)
        self.assertEqual(p.read_text(encoding="utf-8"), metin)

    def test_fold_ve_bos_space(self):
        self.assertEqual(self.si.fold("ÇÖZÜM"), "cozum")
        self.assertEqual(self.si.fold("İstanbul"), "istanbul")
        self.assertEqual(self.si.fold("ıspanak"), "ispanak")
        self.assertEqual(self.si.fold("ĞÜŞİÖÇ"), "gusioc")
        bos = make_space(self.tmp / "bos-space")
        self.assertEqual(self.si.oku(bos), [])
        self.assertEqual(self.si.yaz(bos), 0)
        p = bos / "index" / "symbols.tsv"
        self.assertEqual(p.read_text(encoding="utf-8").strip(), TSV_BASLIK)
        self.assertEqual(self.si.oku(bos), [])

    def test_bozuk_satir_atlanir(self):
        d = self.cleaned / "karisik"
        d.mkdir(parents=True, exist_ok=True)
        d.joinpath("symbols.jsonl").write_text(
            '{"no": 2, "name": "iyi", "type": "def", "container": "", "line_start": 1, "line_end": 2, '
            '"signature": "def iyi()", "doc_chars": 0, "doc": ""}\n'
            'bozuk json satiri\n'
            '{"no": 3}\n', encoding="utf-8")
        self.assertEqual(self.si.yaz(self.space), 1)


# --------------------------------------------------------------------------- #
# space_kod.cmd_symbol
# --------------------------------------------------------------------------- #
class SpaceKodSymbolTests(KodTestBase):
    def _kur(self):
        def yaz(kitap, satirlar):
            d = self.cleaned / kitap
            d.mkdir(parents=True, exist_ok=True)
            d.joinpath("symbols.jsonl").write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in satirlar), encoding="utf-8")
        yaz("kitap-a", [
            {"no": 2, "name": "foo", "type": "def", "container": "", "line_start": 10, "line_end": 15,
             "signature": "def foo()", "doc_chars": 15, "doc": "Foo fonksiyonu."},
            {"no": 3, "name": "foo_bar", "type": "def", "container": "", "line_start": 20, "line_end": 25,
             "signature": "def foo_bar()", "doc_chars": 6, "doc": "Çubuk."},
            {"no": 4, "name": "barfoo", "type": "def", "container": "", "line_start": 30, "line_end": 35,
             "signature": "def barfoo()", "doc_chars": 0, "doc": ""},
            {"no": 5, "name": "Sinif", "type": "class", "container": "", "line_start": 40, "line_end": 60,
             "signature": "class Sinif", "doc_chars": 10, "doc": "Sınıf özeti"},
            {"no": 6, "name": "bar", "type": "method", "container": "Sinif", "line_start": 45, "line_end": 50,
             "signature": "def bar(self)", "doc_chars": 12, "doc": "Metot özeti."},
        ])
        yaz("kitap-b", [
            {"no": 7, "path": "src/x.py", "name": "foo", "type": "def", "container": "",
             "line_start": 1, "line_end": 5, "signature": "def foo(x)", "doc_chars": 13, "doc": "İkinci foo."},
            {"no": 8, "name": "cozumle", "type": "def", "container": "", "line_start": 9, "line_end": 12,
             "signature": "def cozumle()", "doc_chars": 30, "doc": "Çözümleme yapar: ğüşiöç."},
        ])
        return self.si.yaz(self.space)

    def test_tam_ad_once_substring_ve_ipucu(self):
        self._kur()
        out = self.sk.cmd_symbol(self.space, "foo")
        self.assertEqual(out.splitlines()[0], "'foo' → 4 sembol:")
        satirlar = out.splitlines()
        # ilk iki: tam ad eşleşmeleri (kitap-a, kitap-b — fold sırası), sonra foo_bar, barfoo
        self.assertTrue(satirlar[1].startswith("1. kitap-a: L10-L15 · def foo · Foo fonksiyonu."))
        self.assertEqual(satirlar[2], "   oku: read kitap-a 2")
        self.assertTrue(satirlar[3].startswith("2. kitap-b: src/x.py L1-L5 · def foo · İkinci foo."))
        self.assertEqual(satirlar[4], "   oku: read kitap-b 7")
        self.assertTrue(satirlar[5].startswith("3. kitap-a: L20-L25 · def foo_bar · Çubuk."))
        self.assertTrue(satirlar[7].startswith("4. kitap-a: L30-L35 · def barfoo"))
        self.assertEqual(out.count("oku: read "), 4)

    def test_limit_ve_turkce_fold(self):
        self._kur()
        out = self.sk.cmd_symbol(self.space, "foo", limit=2)
        self.assertEqual(out.splitlines()[0], "'foo' → 4 sembol (ilk 2):")
        self.assertEqual(len(re.findall(r"^\d+\. ", out, re.M)), 2)
        self.assertIn("ilk 2 / 4", out)

        out2 = self.sk.cmd_symbol(self.space, "ÇÖZÜM")
        self.assertIn("1. kitap-b: L9-L12 · def cozumle · Çözümleme yapar: ğüşiöç.", out2)
        self.assertIn("oku: read kitap-b 8", out2)
        out3 = self.sk.cmd_symbol(self.space, "cozum")
        self.assertIn("def cozumle", out3)

    def test_metot_nitelikli_ad(self):
        self._kur()
        out = self.sk.cmd_symbol(self.space, "Sinif.bar")
        self.assertEqual(out.splitlines()[0], "'Sinif.bar' → 1 sembol:")
        self.assertIn("1. kitap-a: L45-L50 · method Sinif.bar · Metot özeti.", out)
        self.assertIn("oku: read kitap-a 6", out)
        # sınıf adı 'Sinif' araması: class Sinif tam eşleşme önce, sonra method Sinif.bar (önek)
        out2 = self.sk.cmd_symbol(self.space, "Sinif")
        self.assertEqual(out2.splitlines()[0], "'Sinif' → 2 sembol:")
        self.assertIn("1. kitap-a: L40-L60 · class Sinif · Sınıf özeti", out2)
        self.assertIn("2. kitap-a: L45-L50 · method Sinif.bar · Metot özeti.", out2)

    def test_bulunamadi_ve_hatalar(self):
        self._kur()
        out = self.sk.cmd_symbol(self.space, "zzzzzz")
        self.assertTrue(out.startswith("bulunamadı: 'zzzzzz' için sembol yok (denenmiş: "))
        self.assertIn("7 sembol tarandı", out)
        kisa = self.sk.cmd_symbol(self.space, "a")
        self.assertTrue(kisa.startswith("hata: "))
        bos_space = make_space(self.tmp / "bos-space")
        yok = self.sk.cmd_symbol(bos_space, "foo")
        self.assertEqual(yok, "hata: index/symbols.tsv yok — önce: python scripts/kod_donustur.py <space> (veya repo_donustur.py)")


# --------------------------------------------------------------------------- #
# Gizlilik hook'u (gizlilik_tara redakte) — sahte modülle sözleşme testi
# --------------------------------------------------------------------------- #
class RedaksiyonHookTests(KodTestBase):
    def test_gizlilik_tara_varsa_md_ve_sembol_redakte_edilir(self):
        anahtar = "sk-" + "test" + "1234567890abcdef"
        sahte = types.ModuleType("gizlilik_tara")

        def redakte(metin):
            adet = metin.count(anahtar)
            return {"metin": metin.replace(anahtar, "[REDACTED:api_key]"),
                    "bulgular": [{"tur": "api_key", "adet": adet, "satir": 1}] if adet else [],
                    "toplam": adet}

        sahte.redakte = redakte
        eski = sys.modules.get("gizlilik_tara")
        sys.modules["gizlilik_tara"] = sahte
        try:
            src = ('API = "' + anahtar + '"\n\n'
                   'def f(x="' + anahtar + '"):\n'
                   '    """Doc: ' + anahtar + '"""\n'
                   '    return x\n')
            p = self.tmp / "sizinti.py"
            p.write_text(src, encoding="utf-8")
            eser = self.kd.donustur_eser(p, "sizinti")
            self.assertNotIn(anahtar, eser["md"])
            self.assertIn("[REDACTED:api_key]", eser["md"])
            self.assertGreaterEqual(eser["meta"]["redacted"], 1)
            self.assertNotIn(anahtar, json.dumps(eser["symbols"], ensure_ascii=False))
            f_row = [r for r in eser["symbols"] if r["name"] == "f"][0]
            self.assertEqual(f_row["doc_chars"], len(f_row["doc"]))
            self.assertIn("[REDACTED:api_key]", f_row["doc"])
            bloklar = page_markers(eser["md"])
            self.assertEqual([n for n, _ in bloklar], list(range(1, len(bloklar) + 1)))
            for n, b in bloklar:
                self.assertLessEqual(len(b), 2400, f"s.{n}: {len(b)}")
                self.assertEqual(b.count("```") % 2, 0)
            # hook yokken (import engellendi) aynı kaynak ham kalır
            sys.modules["gizlilik_tara"] = None      # import gizlilik_tara -> ImportError
            eser2 = self.kd.donustur_eser(p, "sizinti")
            self.assertEqual(eser2["meta"]["redacted"], 0)
            self.assertIn(anahtar, eser2["md"])
        finally:
            if eski is None:
                sys.modules.pop("gizlilik_tara", None)
            else:
                sys.modules["gizlilik_tara"] = eski

    def test_gercek_gizlilik_tara_varsa_uyumlu(self):
        """U4'ün gerçek gizlilik_tara.redakte'si kuruluysa hook onunla da çalışır (yoksa atlanır)."""
        try:
            import gizlilik_tara as gt  # noqa: F401
        except Exception:
            self.skipTest("gizlilik_tara henüz yok")
        self.assertTrue(callable(getattr(gt, "redakte", None)))
        anahtar = "sk-" + "proj-" + "A" * 24
        p = self.tmp / "gercek_sizinti.py"
        p.write_text('ANAHTAR = "' + anahtar + '"\n\n\ndef g():\n    return 1\n', encoding="utf-8")
        eser = self.kd.donustur_eser(p, "gercek-sizinti")
        self.assertNotIn(anahtar, eser["md"])
        self.assertGreaterEqual(eser["meta"]["redacted"], 1)
        bloklar = page_markers(eser["md"])
        self.assertEqual([n for n, _ in bloklar], list(range(1, len(bloklar) + 1)))
        for _n, b in bloklar:
            self.assertLessEqual(len(b), 2400)
            self.assertEqual(b.count("```") % 2, 0)


# --------------------------------------------------------------------------- #
# Smoke: taban 49 .py (35 scripts + 14 tests) üzerinde sembol_cikar
# --------------------------------------------------------------------------- #
class RuntimeSmokeTests(KodTestBase):
    def test_taban_49_py_sembol_cikar(self):
        dosyalar = [RUNTIME / d for d in TABAN_DOSYALAR]
        eksik = [str(d) for d in TABAN_DOSYALAR if not (RUNTIME / d).is_file()]
        self.assertEqual(eksik, [], "taban dosyalar eksik")
        toplam = 0
        hatalar = []
        turler: dict = {}
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for f in dosyalar:
                try:
                    syms = self.kd.sembol_cikar(f)
                except Exception as e:  # pragma: no cover - regresyon
                    hatalar.append((f.name, type(e).__name__, str(e)))
                    continue
                toplam += len(syms)
                for s in syms:
                    turler[s["type"]] = turler.get(s["type"], 0) + 1
                    self.assertIn(s["type"], ("def", "async def", "class", "method"))
                    self.assertTrue(s["line_start"] <= s["line_end"])
        self.assertEqual(hatalar, [])
        # K5/HEAD a5f5e39 beklentisi 759; kabul ≥ 700. Çalışma ağacında diğer ajanların eklediği
        # yeni testler sayıyı artırabilir (anlık 873); taban 49 dosya sabit tutulur.
        self.assertGreaterEqual(toplam, 700)
        self.assertEqual(sum(turler.values()), toplam)
        self.assertGreaterEqual(turler.get("class", 0), 60)
        self.assertGreaterEqual(turler.get("method", 0), 300)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""KOVAN space_explore `read --parca` + `books` tür adı + `stats` lexical testleri (8. tur).

Torch/model/GPU/ağ GEREKTİRMEZ; tüm koşular geçici mini-space'lerde yapılır.
Kapsam:
  - read: uzun tek blok (7000 kar) → varsayılan 1. parça (≤ max_tokens*4 = 4800 kar) + `devamı var`
    ipucu; `--parca 2` kalan dilim; dilimlerin birleşimi tam metin; `--max-tokens 5000` tek seferde
    tamamı; sınır (7000 kar = 1750 token) tek parça; 3 bloklu (5000+5000+3000, aynı s.N) sayfa → 3 parça;
    `--parca 0/9` rc 2 `hata:`; kısa sayfa eski çıktı biçimi (parça notu yok); meta yolu da parçalı.
  - books: tür adı kısaltılmaz (`binary`, `docx`, `pptx`… tam ad), 90 eser 1200 token'a sığar.
  - stats: `index/lexical.sqlite` satırı (varsa boyut, yoksa YOK).

Koşu (runtime kökünden):
  python -m unittest discover -s tests -p "test_read_parca.py" -v
"""
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import space_explore as SE  # noqa: E402

_env_tmp = os.environ.get("KOVAN_TEST_TMP", "")
if _env_tmp and Path(_env_tmp).is_dir():
    _temp_base = Path(_env_tmp)
else:
    _temp_base = Path(tempfile.gettempdir())

# 7000 kar: 1000 × "NNNNN " (6000) + 1000 × "X"; ilk parça 4800'de biter ("00799 " sonrası),
# ikinci parça "00800 " ile başlar.
METIN_7000 = "".join(f"{i:05d} " for i in range(1000)) + "X" * 1000
METIN_META_6000 = "".join(f"M{i:04d} " for i in range(1000))


def make_temp_dir(prefix="read_parca_"):
    return Path(tempfile.mkdtemp(prefix=prefix, dir=str(_temp_base)))


def calis(space: Path, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = SE.main([str(space), *[str(a) for a in args]])
    return rc, out.getvalue(), err.getvalue()


def md_yaz(space: Path, slug: str, bloklar: list):
    """cleaned/<slug>/<slug>.md: bloklar sırayla `<!-- s.N -->` (1-tabanlı); aynı sayfa için
    aynı no'lu birden çok blok yazılabilir (bloklar listesinde (no, metin) çifti verilebilir)."""
    d = space / "cleaned" / slug
    d.mkdir(parents=True, exist_ok=True)
    parts = [f"# {slug}\n"]
    for i, b in enumerate(bloklar, 1):
        if isinstance(b, tuple):
            no, metin = b
        else:
            no, metin = i, b
        parts.append(f"\n\n<!-- s.{no} -->\n{metin}")
    d.joinpath(f"{slug}.md").write_text("".join(parts) + "\n", encoding="utf-8")


def govde_ayikla(out: str) -> str:
    """read çıktısından başlık/not/atıf/token satırlarını sıyırıp gövde metnini döndür."""
    satirlar = out.rstrip("\n").split("\n")
    assert satirlar and satirlar[-1].startswith("[~"), f"token satırı yok: {satirlar[-3:]}"
    satirlar = satirlar[:-1]
    assert satirlar and satirlar[-1].startswith("(s."), f"atıf satırı yok: {satirlar[-3:]}"
    satirlar = satirlar[:-1]
    if satirlar and (satirlar[-1].startswith("(parça ") or satirlar[-1].startswith("… (devamı var")):
        satirlar = satirlar[:-1]
    if satirlar and satirlar[-1] == "":
        satirlar = satirlar[:-1]
    assert satirlar and satirlar[0].startswith("["), f"başlık yok: {satirlar[:2]}"
    return "\n".join(satirlar[1:])


class ReadParcaTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = make_temp_dir()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.space = self.tmp / "space"
        for sub in ("cleaned", "index/vector", "outputs/logs"):
            (self.space / sub).mkdir(parents=True, exist_ok=True)
        self.metin = METIN_7000
        md_yaz(self.space, "uzun-txt", [self.metin])
        md_yaz(self.space, "kisa", ["kisa sayfa metni"])
        # 3 blok aynı sayfa no'sunda (s.1): birleşik metin 5000 + "\n\n" + 5000 + "\n\n" + 3000 = 13004
        md_yaz(self.space, "coklu", [(1, "A" * 5000), (1, "B" * 5000), (1, "C" * 3000)])
        self.coklu_tam = "A" * 5000 + "\n\n" + "B" * 5000 + "\n\n" + "C" * 3000


class ReadParcaTests(ReadParcaTestBase):
    def test_uzun_varsayilan_ilk_parca_ve_devam_ipucu(self):
        rc, out, err = calis(self.space, "read", "uzun-txt", "1")
        self.assertEqual(rc, 0, err)
        self.assertIn("[uzun-txt s.1] cleaned/uzun-txt/uzun-txt.md", out)
        self.assertIn("atıf: [K: uzun-txt, s.1]", out)
        self.assertIn("… (devamı var: kalan 2200 kar; sonraki parça: read uzun-txt 1 --parca 2)", out)
        self.assertNotIn("kırpıldı", out)
        g1 = govde_ayikla(out)
        self.assertEqual(len(g1), 4800)              # parça boyu = 1200*4 = 4800 kar
        self.assertEqual(g1, self.metin[:4800])
        self.assertTrue(g1.startswith("00000 "))
        self.assertTrue(g1.rstrip().endswith("00799"))
        self.assertEqual(out.count("[uzun-txt s.1]"), 1)

        # --parca 2: kalan dilim (2200 kar), kuyruk görünür
        rc2, out2, err2 = calis(self.space, "read", "uzun-txt", "1", "--parca", "2")
        self.assertEqual(rc2, 0, err2)
        self.assertIn("[uzun-txt s.1] cleaned/uzun-txt/uzun-txt.md", out2)
        self.assertIn("(parça 2/2 · önceki: --parca 1 · sonraki: yok)", out2)
        self.assertIn("atıf: [K: uzun-txt, s.1]", out2)
        self.assertNotIn("devamı var", out2)
        self.assertNotIn("kırpıldı", out2)
        g2 = govde_ayikla(out2)
        self.assertEqual(g2, self.metin[4800:])
        self.assertEqual(len(g2), 2200)
        self.assertTrue(g2.startswith("00800 "))
        self.assertIn("X" * 100, g2)
        # birleştirince 7000 kar tam metin (kayıp yok)
        self.assertEqual(g1 + g2, self.metin)
        self.assertEqual(len(g1 + g2), 7000)

        # --parca 1 açıkça: parça 1/2 bilgisi + aynı gövde
        rc1, out1, err1 = calis(self.space, "read", "uzun-txt", "1", "--parca", "1")
        self.assertEqual(rc1, 0, err1)
        self.assertIn("(parça 1/2 · önceki: yok · sonraki: --parca 2)", out1)
        self.assertEqual(govde_ayikla(out1), self.metin[:4800])

    def test_uzun_max_tokens_buyukse_tek_parca_tamami(self):
        rc, out, err = calis(self.space, "read", "uzun-txt", "1", "--max-tokens", "5000")
        self.assertEqual(rc, 0, err)
        self.assertNotIn("devamı var", out)
        self.assertNotIn("(parça ", out)
        self.assertNotIn("kırpıldı", out)
        self.assertEqual(govde_ayikla(out), self.metin)
        self.assertIn("00000 ", out)
        self.assertIn("00799 ", out)
        self.assertIn("00800 ", out)
        self.assertIn("X" * 100, out)
        self.assertIn("[~", out)                      # token satırı hâlâ basılır

    def test_sinir_metin_parca_boyuna_esitse_tek_parca(self):
        # 7000 kar = 1750 token: metin ≤ parça boyu → tamamı, parça notu yok
        rc, out, err = calis(self.space, "read", "uzun-txt", "1", "--max-tokens", "1750")
        self.assertEqual(rc, 0, err)
        self.assertNotIn("devamı var", out)
        self.assertNotIn("(parça ", out)
        self.assertEqual(govde_ayikla(out), self.metin)
        # 1 kar küçük bütçe (6996 kar) → 2 parça: ilk 6996 + kalan 4
        rc2, out2, err2 = calis(self.space, "read", "uzun-txt", "1", "--max-tokens", "1749")
        self.assertEqual(rc2, 0, err2)
        self.assertIn("devamı var: kalan 4 kar; sonraki parça: read uzun-txt 1 --parca 2", out2)
        g1 = govde_ayikla(out2)
        self.assertEqual(len(g1), 6996)
        self.assertEqual(g1, self.metin[:6996])
        rc3, out3, err3 = calis(self.space, "read", "uzun-txt", "1", "--max-tokens", "1749", "--parca", "2")
        self.assertEqual(rc3, 0, err3)
        self.assertIn("(parça 2/2 · önceki: --parca 1 · sonraki: yok)", out3)
        self.assertEqual(govde_ayikla(out3), self.metin[6996:])

    def test_coklu_blok_parca_sayisi_ve_sinir_disi_hata(self):
        # 13004 kar / 4800 = 3 parça (4800 + 4800 + 3404)
        rc, out, err = calis(self.space, "read", "coklu", "1")
        self.assertEqual(rc, 0, err)
        self.assertIn("[coklu s.1] cleaned/coklu/coklu.md", out)
        self.assertIn("s.1 → 3 blok", out)
        self.assertIn("devamı var: kalan 8204 kar; sonraki parça: read coklu 1 --parca 2", out)
        g1 = govde_ayikla(out)
        self.assertEqual(len(g1), 4800)
        self.assertEqual(g1, self.coklu_tam[:4800])

        rc2, out2, err2 = calis(self.space, "read", "coklu", "1", "--parca", "2")
        self.assertEqual(rc2, 0, err2)
        self.assertIn("(parça 2/3 · önceki: --parca 1 · sonraki: --parca 3)", out2)
        g2 = govde_ayikla(out2)
        self.assertEqual(len(g2), 4800)
        self.assertEqual(g2, self.coklu_tam[4800:9600])

        rc3, out3, err3 = calis(self.space, "read", "coklu", "1", "--parca", "3")
        self.assertEqual(rc3, 0, err3)
        self.assertIn("(parça 3/3 · önceki: --parca 2 · sonraki: yok)", out3)
        g3 = govde_ayikla(out3)
        self.assertEqual(len(g3), 3404)
        self.assertEqual(g3, self.coklu_tam[9600:])
        self.assertTrue(g3.endswith("C" * 50))
        self.assertEqual(g1 + g2 + g3, self.coklu_tam)

        # sınır dışı parçalar → hata: ... + rc 2 (stdout boş)
        for k in ("9", "4", "0", "-1"):
            rck, outk, errk = calis(self.space, "read", "coklu", "1", "--parca", k)
            self.assertEqual(rck, 2, f"--parca {k}: rc={rck}")
            self.assertEqual(outk, "", f"--parca {k} stdout boş olmalı")
            self.assertTrue(errk.startswith("hata: "), errk)
            self.assertIn("--parca", errk)
            self.assertIn("3 parça", errk)

    def test_kisa_sayfa_eski_cikti_parca_notu_yok(self):
        rc, out, err = calis(self.space, "read", "kisa", "1")
        self.assertEqual(rc, 0, err)
        self.assertIn("[kisa s.1] cleaned/kisa/kisa.md", out)
        self.assertIn("atıf: [K: kisa, s.1]", out)
        self.assertNotIn("parça", out)
        self.assertNotIn("devamı var", out)
        self.assertNotIn("kırpıldı", out)
        self.assertEqual(govde_ayikla(out), "kisa sayfa metni")
        # eski biçim: başlık → gövde → boş satır → atıf → token
        satirlar = out.rstrip("\n").split("\n")
        self.assertEqual(satirlar[0], "[kisa s.1] cleaned/kisa/kisa.md")
        self.assertEqual(satirlar[1], "kisa sayfa metni")
        self.assertEqual(satirlar[2], "")
        self.assertRegex(satirlar[3], r"^\(s\.1 → 1 blok; \d+\.\d\d sn · atıf: \[K: kisa, s\.1\]\)$")
        self.assertRegex(satirlar[4], r"^\[~\d+ token\]$")
        # kısa sayfada --parca 1 → yine notsuz tam metin; --parca 2 → rc 2
        rc1, out1, err1 = calis(self.space, "read", "kisa", "1", "--parca", "1")
        self.assertEqual(rc1, 0, err1)
        self.assertNotIn("parça", out1)
        self.assertEqual(govde_ayikla(out1), "kisa sayfa metni")
        rc2, out2, err2 = calis(self.space, "read", "kisa", "1", "--parca", "2")
        self.assertEqual(rc2, 2)
        self.assertEqual(out2, "")
        self.assertTrue(err2.startswith("hata: "))
        self.assertIn("1 parça", err2)

    def test_meta_yolu_da_parcali(self):
        # cleaned md yok; yalnız vektör meta (eski yol)
        self.assertEqual(len(METIN_META_6000), 6000)
        meta_p = self.space / "index" / "vector" / "_all.meta.jsonl"
        meta_p.write_text(
            json.dumps({"book": "eski-kitap", "p0": 1, "p1": 1, "text": METIN_META_6000}, ensure_ascii=False) + "\n",
            encoding="utf-8")
        tam = METIN_META_6000.strip()          # meta yolu metni .strip() eder
        self.assertEqual(len(tam), 5999)
        rc, out, err = calis(self.space, "read", "eski-kitap", "1")
        self.assertEqual(rc, 0, err)
        self.assertIn("[eski-kitap s.1] chunk p0=1 p1=1", out)
        self.assertIn("devamı var: kalan 1199 kar; sonraki parça: read eski-kitap 1 --parca 2", out)
        self.assertNotIn("kırpıldı", out)
        g1 = govde_ayikla(out)
        self.assertEqual(g1, tam[:4800])
        rc2, out2, err2 = calis(self.space, "read", "eski-kitap", "1", "--parca", "2")
        self.assertEqual(rc2, 0, err2)
        self.assertIn("(parça 2/2 · önceki: --parca 1 · sonraki: yok)", out2)
        g2 = govde_ayikla(out2)
        self.assertEqual(g2, tam[4800:])
        self.assertEqual(g1 + g2, tam)
        self.assertTrue(g2.endswith("M0999"))
        rck, outk, errk = calis(self.space, "read", "eski-kitap", "1", "--parca", "5")
        self.assertEqual(rck, 2)
        self.assertTrue(errk.startswith("hata: "))

    def test_parca_yardimcilari(self):
        parcalar = SE._read_parcalari("abcdefghij", 4)
        self.assertEqual(parcalar, ["abcd", "efgh", "ij"])
        self.assertEqual("".join(parcalar), "abcdefghij")
        self.assertEqual(SE._read_parcalari("", 4), [""])
        self.assertEqual(SE._read_parcalari("abc", 1), ["a", "b", "c"])
        self.assertEqual(SE._read_parca_notu("kitap", 3, 1, 3, 200, True),
                         "… (devamı var: kalan 200 kar; sonraki parça: read kitap 3 --parca 2)")
        self.assertEqual(SE._read_parca_notu("kitap", 3, 2, 3, 0, False),
                         "(parça 2/3 · önceki: --parca 1 · sonraki: --parca 3)")
        self.assertEqual(SE._read_parca_notu("kitap", 3, 1, 1, 0, False), "")


class BooksTurVeStatsTests(ReadParcaTestBase):
    def _manifest(self, eserler):
        (self.space / "manifest.json").write_text(json.dumps({
            "format_version": "kovan-space/2", "slug": "test", "title": "Test",
            "books": eserler,
        }, ensure_ascii=False), encoding="utf-8")

    def test_books_tur_adi_kisaltilmaz_ve_90_eser_sigar(self):
        kinds = ["binary", "xlsx", "book", "py", "repo", "pptx", "docx", "csv", "html"]
        eserler = [{"slug": f"eser-{i:02d}", "kind": kinds[i % len(kinds)], "chunks": 100 - (i % 7),
                    "pages": 10 + (i % 5)} for i in range(90)]
        self._manifest(eserler)
        rc, out, err = calis(self.space, "books")
        self.assertEqual(rc, 0, err)
        self.assertNotIn("[kırpıldı", out)
        self.assertLessEqual(len(out.rstrip("\n").split("\n[~")[0]), 4800)
        # tür adı tam: "binary" (binar değil), docx, pptx, repo, book, xlsx, py, csv, html
        self.assertRegex(out, r"eser-00\s+binary\s+\d+\s+\d+")
        self.assertRegex(out, r"eser-06\s+docx\s+\d+\s+\d+")
        self.assertNotRegex(out, r"\bbinar\b")
        for k in kinds:
            self.assertRegex(out, rf"\b{k}\b")
        # 90 eser satırı + başlık + sütun başlığı + toplam + token satırı
        satirlar = out.rstrip("\n").split("\n")
        self.assertEqual(sum(1 for s in satirlar if s.startswith("  eser-")), 90)
        self.assertIn("90 eser", satirlar[0])
        self.assertIn("türler:", satirlar[0])
        self.assertIn("binary", satirlar[0])
        self.assertIn("TOPLAM 90 eser", out)
        self.assertRegex(satirlar[-1], r"^\[~\d+ token\]$")
        # sütun başlığı "tür" ve dinamik genişlik (binary 6 kar) hizalı
        hdr = next(s for s in satirlar if "kitap" in s and "tür" in s)
        self.assertIn("tür", hdr)
        self.assertRegex(hdr, r"tür\s+chunk\s+sayfa")

    def test_books_kisa_liste_binary(self):
        self._manifest([{"slug": "ikili-eser", "kind": "binary", "chunks": 3, "pages": 1},
                        {"slug": "kitap", "kind": "book", "chunks": 10, "pages": 2}])
        rc, out, err = calis(self.space, "books")
        self.assertEqual(rc, 0, err)
        self.assertRegex(out, r"ikili-eser\s+binary\s+3\s+1")
        self.assertNotIn("binar ", out)
        self.assertNotIn("[kırpıldı", out)

    def test_stats_lexical_sqlite_satiri(self):
        rc, out, err = calis(self.space, "stats")
        self.assertEqual(rc, 0, err)
        yok = [s for s in out.split("\n") if s.startswith("index/lexical.sqlite")]
        self.assertEqual(len(yok), 1)
        self.assertIn("YOK", yok[0])
        db = self.space / "index" / "lexical.sqlite"
        db.write_bytes(b"SQLite format 3\x00" + b"\x00" * 2048)
        rc2, out2, err2 = calis(self.space, "stats")
        self.assertEqual(rc2, 0, err2)
        var = [s for s in out2.split("\n") if s.startswith("index/lexical.sqlite")]
        self.assertEqual(len(var), 1)
        self.assertNotIn("YOK", var[0])
        self.assertIn("0.0 MB", var[0])


if __name__ == "__main__":
    unittest.main()

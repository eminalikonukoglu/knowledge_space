# -*- coding: utf-8 -*-
"""KOVAN - U2 vektor meta v2, tazelik damgasi, dedupe ve prompt butcesi testleri.

Torch/model/GPU GEREKTIRMEZ: build_vector_index yardimcilari dogrudan, _indeksle sahte
modelle (encode taklidi) calisir; ask_kovan prompt kuruculari saf fonksiyonlardir.
Kosu (runtime kokunden):
  python -m unittest discover -s tests -p "test_vektor_meta.py" -v
"""
import contextlib
import hashlib
import io
import json
import os
import random
import re
import shutil
import sys
import tempfile
import types
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import ask_kovan as AK  # noqa: E402
import build_vector_index as BVI  # noqa: E402

GERCEK_CLEANED = Path("D:/kovan/spaces/aero-control/cleaned")


def _md_yaz(clean: Path, slug: str, sayfalar) -> Path:
    d = clean / slug
    d.mkdir(parents=True, exist_ok=True)
    md = d / f"{slug}.md"
    md.write_text("".join(f"<!-- s.{no} -->\n{metin}\n\n" for no, metin in sayfalar), encoding="utf-8")
    return md


def _utime(path: Path, t: float):
    os.utime(path, (t, t))


def _sessiz(fn, *a, **kw):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        sonuc = fn(*a, **kw)
    return sonuc, buf.getvalue()


def _norm_ws(s: str) -> str:
    """Bosluk normalizasyonu: ardil bosluk/satir sonlari tek bosluga iner (icerik karsilastirmasi)."""
    return re.sub(r"\s+", " ", s).strip()


class SahteModel:
    """SentenceTransformer yerine: metni sha1'inden turetilen birim vektore cevirir."""

    def __init__(self, boyut=8):
        self.boyut = boyut
        self.max_seq_length = None
        self.gorulen = []

    def encode(self, texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False):
        texts = list(texts)
        self.gorulen.extend(texts)
        out = np.zeros((len(texts), self.boyut), dtype=np.float32)
        for i, t in enumerate(texts):
            h = hashlib.sha1(t.encode("utf-8")).digest()
            v = np.frombuffer(h[:self.boyut], dtype=np.uint8).astype(np.float32) + 1.0
            out[i] = v / np.linalg.norm(v)
        return out


class TestMetaSatiri(unittest.TestCase):
    """meta_satiri: v2 alanlari (kind/loc/symbol/symbol_type/lang) ve geriye uyum."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_meta_"))
        self.clean = self.tmp / "cleaned"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _ek(self, slug, meta=None, semboller=None, bozuk_meta=None):
        d = self.clean / slug
        d.mkdir(parents=True, exist_ok=True)
        if bozuk_meta is not None:
            (d / "_meta.json").write_text(bozuk_meta, encoding="utf-8")
        elif meta is not None:
            (d / "_meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        if semboller is not None:
            (d / "symbols.jsonl").write_text(
                "".join(json.dumps(s, ensure_ascii=False) + "\n" for s in semboller), encoding="utf-8")
        return BVI._meta_ek_bilgi(d)

    def test_kitap_satiri_alanlari_ve_loc(self):
        s = BVI.meta_satiri("kitap-a", 10, 12, "tam metin" * 200)
        self.assertEqual(list(s.keys()), ["book", "p0", "p1", "text", "kind", "loc"])
        self.assertEqual(s["book"], "kitap-a")
        self.assertEqual((s["p0"], s["p1"]), (10, 12))
        self.assertEqual(s["text"], "tam metin" * 200)
        self.assertEqual(len(s["text"]), 1800)
        self.assertEqual(s["kind"], "book")
        self.assertEqual(s["loc"], "s.10-12")
        self.assertEqual(BVI.meta_satiri("kitap-a", 174, 174, "x")["loc"], "s.174")

    def test_meta_yoksa_veya_bozuksa_kitap_sayilir(self):
        ek_yok = self._ek("duz-kitap")
        self.assertEqual(ek_yok["kind"], "book")
        s = BVI.meta_satiri("duz-kitap", 5, 6, "metin", ek_yok)
        self.assertEqual((s["kind"], s["loc"]), ("book", "s.5-6"))
        ek_bozuk = self._ek("bozuk-kitap", bozuk_meta="{bu bozuk json")
        self.assertEqual(ek_bozuk["kind"], "book")
        self.assertEqual(BVI.meta_satiri("bozuk-kitap", 1, 1, "m", ek_bozuk)["loc"], "s.1")
        ek_liste = self._ek("liste-kitap", bozuk_meta="[1, 2]")
        self.assertEqual(ek_liste["kind"], "book")

    def test_py_sembol_satiri(self):
        ek = self._ek("kod-py", meta={"kind": "py", "symbols": 1, "lines": 60, "lang": "py"},
                      semboller=[{"no": 2, "name": "slugify", "type": "function", "container": None,
                                  "line_start": 47, "line_end": 53, "signature": "def slugify(s):",
                                  "doc_chars": 3, "doc": "doc"}])
        s = BVI.meta_satiri("kod-py", 2, 2, "def slugify(s): ...", ek)
        self.assertEqual(s["kind"], "py")
        self.assertEqual(s["loc"], "L47-L53")
        self.assertEqual(s["symbol"], "slugify")
        self.assertEqual(s["symbol_type"], "function")
        self.assertEqual(s["lang"], "py")
        self.assertEqual(list(s.keys())[-3:], ["symbol", "symbol_type", "lang"])
        # aralik chunk'ta (p0 != p1) sembol alanlari YOK
        s2 = BVI.meta_satiri("kod-py", 2, 3, "metin", ek)
        self.assertEqual(s2["loc"], "s.2-3")
        for k in ("symbol", "symbol_type", "lang"):
            self.assertNotIn(k, s2)
        # symbols.jsonl'de olmayan sayfa: sembolsuz
        s3 = BVI.meta_satiri("kod-py", 1, 1, "modul ozeti", ek)
        self.assertEqual((s3["kind"], s3["loc"]), ("py", "s.1"))
        self.assertNotIn("symbol", s3)

    def test_xlsx_sheet_loc(self):
        ek = self._ek("tablo", meta={"kind": "xlsx", "redacted": 0, "sheets": [
            {"no": 1, "name": "Özet", "pages": [1], "range": "A1:D12", "rows": 12, "cols": 4},
            {"no": 2, "name": "Formüller", "pages": [3, 4], "range": "A1:D10", "rows": 10, "cols": 4},
        ]})
        self.assertEqual(BVI.meta_satiri("tablo", 1, 1, "m", ek)["loc"], "Özet!A1:D12")
        self.assertEqual(BVI.meta_satiri("tablo", 3, 3, "m", ek)["loc"], "Formüller!A1:D10")
        # sayfa araligi birden cok bloga yayildiginda esleme yok -> s.3-4
        s = BVI.meta_satiri("tablo", 3, 4, "m", ek)
        self.assertEqual(s["loc"], "s.3-4")
        self.assertEqual(s["kind"], "xlsx")
        self.assertNotIn("symbol", s)
        # csv gibi eslemesiz tur: s.N
        ek_csv = self._ek("veri", meta={"kind": "csv", "rows": 10, "cols": 3})
        self.assertEqual(BVI.meta_satiri("veri", 2, 2, "m", ek_csv)["loc"], "s.2")

    def test_pptx_slayt_loc(self):
        ek = self._ek("sunum", meta={"kind": "pptx", "redacted": 0, "slides": [
            {"no": 1, "title": "Giriş", "pages": [1], "bullets": 4},
            {"no": 4, "title": "Sonuç", "pages": [5], "bullets": 2, "has_notes": True},
        ]})
        s = BVI.meta_satiri("sunum", 5, 5, "slayt metni", ek)
        self.assertEqual((s["kind"], s["loc"]), ("pptx", "slayt 4"))
        self.assertEqual(BVI.meta_satiri("sunum", 5, 6, "m", ek)["loc"], "s.5-6")
        self.assertEqual(BVI.meta_satiri("sunum", 2, 2, "eslenmeyen", ek)["loc"], "s.2")

    def test_repo_sembol_loc_ve_dil(self):
        ek = self._ek("depo", meta={"kind": "repo", "files": 3, "langs": {"py": 2, "md": 1}, "loc": 200,
                                    "symbols": 1},
                      semboller=[{"no": 7, "path": "src/core/x.py", "name": "hesapla",
                                  "type": "function", "container": None, "line_start": 199,
                                  "line_end": 293, "signature": "def hesapla():", "doc_chars": 0}])
        s = BVI.meta_satiri("depo", 7, 7, "def hesapla(): ...", ek)
        self.assertEqual(s["kind"], "repo")
        self.assertEqual(s["loc"], "src/core/x.py:L199-L293")
        self.assertEqual(s["symbol"], "hesapla")
        self.assertEqual(s["symbol_type"], "function")
        self.assertEqual(s["lang"], "py")  # repo dalinda path uzantisindan
        # path yoksa yalniz satir araligi
        ek2 = self._ek("depo2", meta={"kind": "repo", "langs": {"py": 1}},
                       semboller=[{"no": 1, "name": "f", "type": "function",
                                   "line_start": 1, "line_end": 4}])
        s2 = BVI.meta_satiri("depo2", 1, 1, "m", ek2)
        self.assertEqual(s2["loc"], "L1-L4")
        self.assertEqual(s2["lang"], "py")  # tek dilli repo

    def test_gome_metni_oneki(self):
        ek = self._ek("kod-py", meta={"kind": "py", "lang": "py"},
                      semboller=[{"no": 2, "name": "slugify", "type": "function",
                                  "line_start": 47, "line_end": 53}])
        self.assertEqual(BVI.gome_metni("kod-py", "govde", ek, 2, 2), "kod-py | slugify | govde")
        self.assertEqual(BVI.gome_metni("kod-py", "modul", ek, 1, 1), "kod-py | modul")
        self.assertEqual(BVI.gome_metni("kod-py", "aralik", ek, 2, 3), "kod-py | aralik")
        self.assertEqual(BVI.gome_metni("kitap", "metin"), "kitap | metin")


class TestTazelikStamp(unittest.TestCase):
    """stamp yazma/okuma, tazeleme karari ve _indeksle ile gomme/atlama/yenileme."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_stamp_"))
        self.idxd = self.tmp / "index" / "vector"
        self.idxd.mkdir(parents=True)
        self.clean = self.tmp / "cleaned"
        self.clean.mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _dosyalar(self, slug, md_bytes=b"# Kitap\n", md_t=1000.0, npy_t=2000.0, met_t=2000.0):
        d = self.clean / slug
        d.mkdir(parents=True, exist_ok=True)
        md = d / f"{slug}.md"
        md.write_bytes(md_bytes)
        _utime(md, md_t)
        npy = self.idxd / f"{slug}.npy"
        met = self.idxd / f"{slug}.meta.jsonl"
        np.save(npy, np.ones((1, 4), dtype=np.float32))
        met.write_text('{"book":"%s","p0":1,"p1":1,"text":"x"}\n' % slug, encoding="utf-8")
        _utime(npy, npy_t)
        _utime(met, met_t)
        return md, npy, met

    def test_stamp_yaz_oku_roundtrip(self):
        md, _, _ = self._dosyalar("kitap-a")
        s = BVI.stamp_yaz(self.idxd, "kitap-a", md, 5)
        self.assertEqual(s["md_sha1"], hashlib.sha1(md.read_bytes()).hexdigest())
        self.assertAlmostEqual(s["md_mtime"], md.stat().st_mtime, places=3)
        self.assertEqual(s["chunks"], 5)
        self.assertEqual(s["model"], "bge-m3")
        self.assertEqual(s["chunk_surum"], "v2")
        self.assertEqual(BVI.CHUNK_SURUM, "v2")
        self.assertEqual(s["seq"], 512)
        datetime.fromisoformat(s["built_at"])
        okunan = BVI.stamp_oku(self.idxd, "kitap-a")
        self.assertEqual(okunan, s)
        self.assertEqual(list(self.idxd.glob("*.tmp*")), [])
        self.assertIsNone(BVI.stamp_oku(self.idxd, "yok"))

    def test_stamp_yaz_yeni_alanlari_dosyaya_yazar(self):
        md, _, _ = self._dosyalar("kitap-yeni")
        BVI.stamp_yaz(self.idxd, "kitap-yeni", md, 2)
        disk = json.loads((self.idxd / "kitap-yeni.stamp.json").read_text(encoding="utf-8"))
        self.assertEqual(disk["chunk_surum"], "v2")
        self.assertEqual(disk["model"], "bge-m3")
        self.assertIn("md_sha1", disk)

    # --- H8: eski stamp (alanlar yok) / chunk_surum farkı / model farkı → yeniden_gom
    def test_eski_stamp_alanlari_yoksa_yeniden_gom(self):
        md, npy, met = self._dosyalar("a")
        eski = {"md_sha1": hashlib.sha1(md.read_bytes()).hexdigest(), "md_mtime": md.stat().st_mtime,
                "chunks": 1, "model": "bge-m3", "seq": 512, "built_at": "2026-12-01T00:00:00+00:00"}
        (self.idxd / "a.stamp.json").write_text(json.dumps(eski), encoding="utf-8")
        # md_sha aynı ve mtime eski olsa bile chunk_surum alanı yok → yeniden göm
        self.assertEqual(BVI.tazelik_karari(md, npy, met), "yeniden_gom")
        # chunk_surum var, model yok → yine yeniden
        eski2 = {k: v for k, v in dict(eski, chunk_surum="v2").items() if k != "model"}
        self.assertEqual(BVI.tazelik_karari(md, npy, met, stamp=eski2), "yeniden_gom")

    def test_chunk_surum_farkli_yeniden_gom(self):
        md, npy, met = self._dosyalar("a")
        BVI.stamp_yaz(self.idxd, "a", md, 1)
        self.assertEqual(BVI.tazelik_karari(md, npy, met), "atla")
        st = BVI.stamp_oku(self.idxd, "a")
        self.assertEqual(BVI.tazelik_karari(md, npy, met, stamp=dict(st, chunk_surum="v1")), "yeniden_gom")
        self.assertEqual(BVI.tazelik_karari(md, npy, met, stamp=dict(st, chunk_surum=None)), "yeniden_gom")
        (self.idxd / "a.stamp.json").write_text(json.dumps(dict(st, chunk_surum="v1")), encoding="utf-8")
        self.assertEqual(BVI.tazelik_karari(md, npy, met), "yeniden_gom")

    def test_model_farkli_yeniden_gom(self):
        md, npy, met = self._dosyalar("a")
        BVI.stamp_yaz(self.idxd, "a", md, 1)
        self.assertEqual(BVI.tazelik_karari(md, npy, met), "atla")
        st = BVI.stamp_oku(self.idxd, "a")
        self.assertEqual(BVI.tazelik_karari(md, npy, met, stamp=dict(st, model="baska-model")), "yeniden_gom")
        # güncel model adı değişti (ör. başka embedding modeli) → stamp eski modeli taşıyor → yeniden
        with mock.patch.object(BVI, "model_adi", return_value="yeni-model"):
            self.assertEqual(BVI.tazelik_karari(md, npy, met), "yeniden_gom")
        with mock.patch.object(BVI, "model_adi", return_value="bge-m3"):
            self.assertEqual(BVI.tazelik_karari(md, npy, met), "atla")

    def test_model_adi_cozumleme(self):
        with mock.patch.object(BVI, "MODELDIR", None), \
                mock.patch.object(BVI.kp, "embedding_model_dir", side_effect=FileNotFoundError("yok")):
            self.assertEqual(BVI.model_adi(), "bge-m3")
        with mock.patch.object(BVI, "MODELDIR", Path("/modeller/models--BAAI--bge-m3/snapshots/abc123")):
            self.assertEqual(BVI.model_adi(), "bge-m3")
        with mock.patch.object(BVI, "MODELDIR", Path("/modeller/ozel-embed")):
            self.assertEqual(BVI.model_adi(), "ozel-embed")
        with mock.patch.object(BVI, "MODELDIR", Path("/modeller/snapshots/0123456789abcdef0123")):
            self.assertEqual(BVI.model_adi(), "bge-m3")
        with mock.patch.object(BVI, "MODELDIR", None), \
                mock.patch.object(BVI.kp, "embedding_model_dir", return_value=Path("/x/bge-m3")):
            self.assertEqual(BVI.model_adi(), "bge-m3")

    def test_indeksle_eski_stamp_yeniden_gomer(self):
        md = _md_yaz(self.clean, "kitap-a", [(1, "A" * 500)])
        m1 = SahteModel()
        _sessiz(BVI._indeksle, m1, self.idxd, self.clean, self.tmp, rapor=False)
        # stamp'i eski biçime çevir (chunk_surum yok, md_sha aynı)
        st = BVI.stamp_oku(self.idxd, "kitap-a")
        eski = {k: v for k, v in st.items() if k != "chunk_surum"}
        (self.idxd / "kitap-a.stamp.json").write_text(json.dumps(eski), encoding="utf-8")
        m2 = SahteModel()
        oz2, _ = _sessiz(BVI._indeksle, m2, self.idxd, self.clean, self.tmp, rapor=False)
        self.assertEqual(oz2["gomulen"], ["kitap-a"])
        self.assertEqual(len(m2.gorulen), 1)
        self.assertEqual(BVI.stamp_oku(self.idxd, "kitap-a")["chunk_surum"], "v2")
        # yeni stamp ile ikinci koşu atlar
        m3 = SahteModel()
        oz3, _ = _sessiz(BVI._indeksle, m3, self.idxd, self.clean, self.tmp, rapor=False)
        self.assertEqual(oz3["atlanan"], ["kitap-a"])
        self.assertEqual(m3.gorulen, [])

    def test_stamp_bozuk_dosya_yok_sayilir(self):
        (self.idxd / "bozuk.stamp.json").write_text("{bozuk", encoding="utf-8")
        self.assertIsNone(BVI.stamp_oku(self.idxd, "bozuk"))

    def test_ayni_sha_atla_mtime_yeni_olsa_bile(self):
        md, npy, met = self._dosyalar("a")
        BVI.stamp_yaz(self.idxd, "a", md, 1)
        _utime(md, 5000.0)  # mtime degisti, icerik ayni -> sha ayni
        self.assertEqual(BVI.tazelik_karari(md, npy, met), "atla")

    def test_md_degismis_yeniden_gom(self):
        md, npy, met = self._dosyalar("a")
        BVI.stamp_yaz(self.idxd, "a", md, 1)
        md.write_text("# Kitap\nyeni bolum\n", encoding="utf-8")
        _utime(md, 3000.0)
        self.assertEqual(BVI.tazelik_karari(md, npy, met), "yeniden_gom")

    def test_stamp_yok_yeniden_gom_eski_indeks(self):
        # H8: stampsız eski indeks (ör. makine-ogrenmesi peteği) güvenilmez → mtime eski olsa bile yeniden göm
        md, npy, met = self._dosyalar("a", md_t=1000.0, npy_t=2000.0, met_t=2000.0)
        self.assertIsNone(BVI.stamp_oku(self.idxd, "a"))
        self.assertEqual(BVI.tazelik_karari(md, npy, met), "yeniden_gom")
        # 'a' güncel stamp'li olsun (atlanır; vektör boyutu SahteModel ile uyumlu 8); 'kitap-b' stampsız yeniden gömülür
        np.save(npy, np.ones((1, 8), dtype=np.float32))
        BVI.stamp_yaz(self.idxd, "a", md, 1)
        md2 = _md_yaz(self.clean, "kitap-b", [(1, "B" * 500)])
        np.save(self.idxd / "kitap-b.npy", np.ones((1, 4), dtype=np.float32))
        (self.idxd / "kitap-b.meta.jsonl").write_text(
            json.dumps({"book": "kitap-b", "p0": 1, "p1": 1, "text": "B" * 500}) + "\n", encoding="utf-8")
        _utime(md2, 1000.0)
        _utime(self.idxd / "kitap-b.npy", 2000.0)
        _utime(self.idxd / "kitap-b.meta.jsonl", 2000.0)
        m = SahteModel()
        oz, _ = _sessiz(BVI._indeksle, m, self.idxd, self.clean, self.tmp, rapor=False)
        self.assertEqual(oz["gomulen"], ["kitap-b"])
        self.assertEqual(oz["atlanan"], ["a"])
        self.assertEqual(len(m.gorulen), 1)
        self.assertTrue(m.gorulen[0].startswith("kitap-b | "))
        self.assertEqual(BVI.stamp_oku(self.idxd, "kitap-b")["chunk_surum"], "v2")
        # taze stamp ile sonraki koşu atlar
        m2 = SahteModel()
        oz2, _ = _sessiz(BVI._indeksle, m2, self.idxd, self.clean, self.tmp, rapor=False)
        self.assertEqual(sorted(oz2["atlanan"]), ["a", "kitap-b"])
        self.assertEqual(m2.gorulen, [])

    def test_stamp_yok_yeni_md_yeniden_gom(self):
        md, npy, met = self._dosyalar("a", md_t=3000.0, npy_t=2000.0, met_t=2000.0)
        self.assertEqual(BVI.tazelik_karari(md, npy, met), "yeniden_gom")
        # meta npy'den eskiyse de yeniden gom
        _utime(met, 1500.0)
        self.assertEqual(BVI.tazelik_karari(md, npy, met), "yeniden_gom")

    def test_npy_veya_meta_yoksa_yeniden_gom(self):
        md, npy, met = self._dosyalar("a")
        BVI.stamp_yaz(self.idxd, "a", md, 1)
        met.unlink()
        self.assertEqual(BVI.tazelik_karari(md, npy, met), "yeniden_gom")
        md, npy, met = self._dosyalar("b")
        BVI.stamp_yaz(self.idxd, "b", md, 1)
        npy.unlink()
        self.assertEqual(BVI.tazelik_karari(md, npy, met), "yeniden_gom")

    def test_atomik_yazim_tmp_birakmaz(self):
        hedef = self.tmp / "x" / "a.txt"
        BVI.atomik_yaz_metin(hedef, "bir\niki\n")
        self.assertEqual(hedef.read_text(encoding="utf-8"), "bir\niki\n")
        npy = self.tmp / "x" / "a.npy"
        arr = np.arange(6, dtype=np.float32).reshape(2, 3)
        BVI.atomik_kaydet_npy(npy, arr)
        np.testing.assert_array_equal(np.load(npy), arr)
        self.assertEqual(sorted(p.name for p in (self.tmp / "x").iterdir()), ["a.npy", "a.txt"])

    def test_indeksle_gomme_atlama_degisim_ve_yenile(self):
        # chunk v2: sayfa metinleri <=1200; 1100+2+1100 > 1200 -> iki ayri chunk (p0=p1=1,2)
        md = _md_yaz(self.clean, "kitap-a", [(1, "A" * 1100), (2, "B" * 1100)])
        m1 = SahteModel()
        oz1, out1 = _sessiz(BVI._indeksle, m1, self.idxd, self.clean, self.tmp, rapor=False)
        self.assertEqual(oz1["gomulen"], ["kitap-a"])
        self.assertEqual(oz1["all_satir"], 2)
        self.assertEqual(len(m1.gorulen), 2)
        self.assertTrue(all(t.startswith("kitap-a | ") for t in m1.gorulen))
        npy = self.idxd / "kitap-a.npy"
        met = self.idxd / "kitap-a.meta.jsonl"
        self.assertTrue(npy.is_file() and met.is_file() and (self.idxd / "kitap-a.stamp.json").is_file())
        lines = [json.loads(l) for l in met.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([len(x["text"]) for x in lines], [1100, 1100])  # 500'de kesik YOK
        self.assertEqual([(x["p0"], x["p1"]) for x in lines], [(1, 1), (2, 2)])
        self.assertEqual([x["loc"] for x in lines], ["s.1", "s.2"])
        st = BVI.stamp_oku(self.idxd, "kitap-a")
        self.assertEqual(st["md_sha1"], hashlib.sha1(md.read_bytes()).hexdigest())
        self.assertEqual(st["chunks"], 2)

        # ikinci kosu: stamp.md_sha1 == md sha1 -> atla, model hic cagrilmaz
        m2 = SahteModel()
        _utime(npy, npy.stat().st_mtime)
        oz2, out2 = _sessiz(BVI._indeksle, m2, self.idxd, self.clean, self.tmp, rapor=False)
        self.assertEqual(oz2["atlanan"], ["kitap-a"])
        self.assertEqual(oz2["gomulen"], [])
        self.assertEqual(m2.gorulen, [])
        self.assertIn("ATLA (hazir)", out2)

        # md icerigi degisti -> yeniden gomulur, yeni tam metin meta'ya yazilir
        md.write_text("<!-- s.1 -->\n" + "Y" * 1100 + "\n\n<!-- s.2 -->\n" + "Z" * 1100 + "\n",
                      encoding="utf-8")
        _utime(md, md.stat().st_mtime + 50.0)
        m3 = SahteModel()
        oz3, _ = _sessiz(BVI._indeksle, m3, self.idxd, self.clean, self.tmp, rapor=False)
        self.assertEqual(oz3["gomulen"], ["kitap-a"])
        self.assertEqual(len(m3.gorulen), 2)
        lines = [json.loads(l) for l in met.read_text(encoding="utf-8").splitlines()]
        self.assertTrue(lines[0]["text"].startswith("YYY"))
        self.assertEqual(BVI.stamp_oku(self.idxd, "kitap-a")["md_sha1"],
                         hashlib.sha1(md.read_bytes()).hexdigest())

        # --yenile: md degismedigi halde stamp'ten bagimsiz yeniden gom
        m4 = SahteModel()
        oz4, _ = _sessiz(BVI._indeksle, m4, self.idxd, self.clean, self.tmp, rapor=False, yenile=["kitap-a"])
        self.assertEqual(oz4["gomulen"], ["kitap-a"])
        self.assertEqual(len(m4.gorulen), 2)

class TestDedupeVeAll(unittest.TestCase):
    """_all tekilleştirmesi tam-metin sha1 ile: ilk 500 aynı olsa bile farklı tam metinler kalır."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_dedupe_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_tasan_vektor_tam_hassasiyette_yeniden_gomulur(self):
        class Model:
            tam = False

            def float(self):
                self.tam = True

            def encode(self, texts, **_ayar):
                E = np.ones((len(texts), 4), dtype=np.float32)
                if not self.tam and "zor" in texts:
                    E[texts.index("zor"), 0] = np.nan
                return E

        m = Model()
        self.assertTrue(np.isfinite(BVI._gom(m, ["a"])).all() and not m.tam)
        self.assertTrue(np.isfinite(BVI._gom(m, ["a", "zor"])).all() and m.tam)

    def test_all_ekle_saf(self):
        seen, all_meta, all_emb = set(), [], []
        E = np.arange(12, dtype=np.float32).reshape(3, 4)
        ortak = "X" * 500
        s1 = [{"text": ortak + "bir"}, {"text": ortak + "iki"}, {"text": "tekil"}]
        self.assertEqual(BVI._all_ekle(all_meta, all_emb, seen, s1, E)[1].sum(), 3)
        s2 = [{"text": ortak + "bir"}, {"text": "yeni"}]
        E2 = np.ones((2, 4), dtype=np.float32)
        self.assertEqual(BVI._all_ekle(all_meta, all_emb, seen, s2, E2)[1].sum(), 1)
        self.assertEqual([m["text"] for m in all_meta],
                         [ortak + "bir", ortak + "iki", "tekil", "yeni"])
        np.testing.assert_array_equal(np.vstack(all_emb), np.vstack([E, np.ones((1, 4), dtype=np.float32)]))

    def test_tam_metin_dedupe_500_onek_farkli_kuyruk(self):
        clean, idxd = self.tmp / "cleaned", self.tmp / "index" / "vector"
        # chunk v2: her sayfa <=1200 kar (tek parca, bolunmez) -> kitap basina 3 chunk
        onek = "P" * 600
        a1 = onek + " A-kuyruk " + "a" * 560
        a2 = "a2-tekil " + "b" * 1100
        a3 = "ayni-tam-metin " + "c" * 1100
        b1 = onek + " B-kuyruk " + "d" * 560
        b2 = "b2-tekil " + "e" * 1100
        b3 = a3
        self.assertEqual(a1[:500], b1[:500])
        self.assertNotEqual(a1, b1)
        mda = _md_yaz(clean, "kitap-a", [(1, a1), (2, a2), (3, a3)])
        mdb = _md_yaz(clean, "kitap-b", [(1, b1), (2, b2), (3, b3)])
        self.assertEqual(len(BVI.chunk_book(mda)), 3)
        self.assertEqual(len(BVI.chunk_book(mdb)), 3)
        m = SahteModel()
        oz, _ = _sessiz(BVI._indeksle, m, idxd, clean, self.tmp, rapor=False)
        self.assertEqual(oz["gomulen"], ["kitap-a", "kitap-b"])
        self.assertEqual(oz["all_satir"], 5)   # 6 chunk - 1 birebir tam-metin kopyasi
        self.assertEqual(oz["hatalar"], [])
        all_lines = [json.loads(l) for l in (idxd / "_all.meta.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([x["book"] for x in all_lines], ["kitap-a"] * 3 + ["kitap-b"] * 2)
        self.assertEqual([x["text"] for x in all_lines], [a1, a2, a3, b1, b2])
        # ilk 600 karakteri ayni olan a1 ve b1 ikisi de kaldi; birebir ayni a3/b3 bir kez
        self.assertEqual(len(BVI.chunk_book(mda)[0][3]), 1170)
        E_all = np.load(idxd / "_all.npy")
        Ea = np.load(idxd / "kitap-a.npy")
        Eb = np.load(idxd / "kitap-b.npy")
        self.assertEqual(E_all.shape, (5, 8))
        np.testing.assert_array_equal(E_all[:3], Ea)
        np.testing.assert_array_equal(E_all[3:5], Eb[:2])   # b1 ve b2 satirlari hizali
        self.assertTrue((idxd / "_all.meta.jsonl").read_text(encoding="utf-8").endswith("\n"))
        self.assertEqual(list(idxd.glob("*.tmp*")), [])


class TestSatirUyumsuzlugu(unittest.TestCase):
    """Satır uyumsuzluğu / bozuk meta satırı: kitap _all'a alınmaz, hata raporlanır."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_hata_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_uyumsuz_ve_bozuk_satir_kitabi_all_disi(self):
        clean, idxd = self.tmp / "cleaned", self.tmp / "index" / "vector"
        idxd.mkdir(parents=True)
        md_iyi = _md_yaz(clean, "iyi", [(1, "I" * 1300), (2, "J" * 1300)])
        md_uy = _md_yaz(clean, "uyumsuz", [(1, "U" * 1300), (2, "V" * 1300)])
        md_bs = _md_yaz(clean, "bozuksatir", [(1, "K" * 1300), (2, "L" * 1300)])
        E2 = np.ones((2, 8), dtype=np.float32)
        E3 = np.full((3, 8), 2.0, dtype=np.float32)
        np.save(idxd / "iyi.npy", E2)
        (idxd / "iyi.meta.jsonl").write_text(
            json.dumps({"book": "iyi", "p0": 1, "p1": 1, "text": "I" * 1300}) + "\n" +
            json.dumps({"book": "iyi", "p0": 2, "p1": 2, "text": "J" * 1300}) + "\n", encoding="utf-8")
        np.save(idxd / "uyumsuz.npy", E3)
        (idxd / "uyumsuz.meta.jsonl").write_text(
            json.dumps({"book": "uyumsuz", "p0": 1, "p1": 1, "text": "U" * 1300}) + "\n" +
            json.dumps({"book": "uyumsuz", "p0": 2, "p1": 2, "text": "V" * 1300}) + "\n", encoding="utf-8")
        np.save(idxd / "bozuksatir.npy", E2)
        (idxd / "bozuksatir.meta.jsonl").write_text(
            '{"book":"bozuksatir","p0":1,"p1":1,"text":"K"}\n{bozuk json\n', encoding="utf-8")
        dosyalar = [md_iyi, md_uy, md_bs, idxd / "iyi.npy", idxd / "iyi.meta.jsonl",
                    idxd / "uyumsuz.npy", idxd / "uyumsuz.meta.jsonl",
                    idxd / "bozuksatir.npy", idxd / "bozuksatir.meta.jsonl"]
        for p in dosyalar:
            _utime(p, 1000.0 if p.suffix == ".md" else 2000.0)
        # H8: stamp yoksa _indeksle yeniden gömer; "atla" kararı için güncel (v2) stamp gerekir
        for _slug, _md in (("iyi", md_iyi), ("uyumsuz", md_uy), ("bozuksatir", md_bs)):
            BVI.stamp_yaz(idxd, _slug, _md, 2)
        # eski _all (önceki başarılı koşudan) — hata varken DOKUNULMAMALI (H12)
        eski_E = np.full((1, 8), 7.0, dtype=np.float32)
        np.save(idxd / "_all.npy", eski_E)
        (idxd / "_all.meta.jsonl").write_text('{"book":"eski","p0":1,"p1":1,"text":"eski"}\n', encoding="utf-8")
        eski_npy_bayt = (idxd / "_all.npy").read_bytes()
        eski_meta_bayt = (idxd / "_all.meta.jsonl").read_bytes()
        oz, out = _sessiz(BVI._indeksle, SahteModel(), idxd, clean, self.tmp, rapor=False)
        self.assertEqual(oz["gomulen"], [])
        self.assertEqual(oz["atlanan"], ["iyi"])
        self.assertEqual(sorted(h["kitap"] for h in oz["hatalar"]), ["bozuksatir", "uyumsuz"])
        nedenler = {h["kitap"]: h["neden"] for h in oz["hatalar"]}
        self.assertIn("satir uyumsuzlugu", nedenler["uyumsuz"])
        self.assertIn("meta 2 != npy 3", nedenler["uyumsuz"])
        self.assertIn("bozuk", nedenler["bozuksatir"])
        self.assertIn("HATA: uyumsuz", out)
        self.assertIn("HATA: bozuksatir", out)
        # H12: hata varken _all yazılmaz; eski _all bayt bayt korunur; hatalı eserler listelenir
        self.assertFalse(oz["all_yazildi"])
        self.assertTrue(oz["all_korundu"])
        self.assertFalse(oz["bos"])                 # 'iyi' geçerli bir eser vardı
        self.assertEqual(oz["all_satir"], 0)
        self.assertIsNone(oz["all_boyut"])
        self.assertEqual((idxd / "_all.npy").read_bytes(), eski_npy_bayt)
        self.assertEqual((idxd / "_all.meta.jsonl").read_bytes(), eski_meta_bayt)
        self.assertIn("eski _all korundu, hatali eserler: [bozuksatir, uyumsuz]", out)
        self.assertTrue((idxd / "iyi.stamp.json").is_file())
        self.assertEqual(list(idxd.glob("*.tmp*")), [])

    def test_hepsi_gecersizse_all_yazilmaz(self):
        clean, idxd = self.tmp / "cleaned", self.tmp / "index" / "vector"
        idxd.mkdir(parents=True)
        md = _md_yaz(clean, "bozuk", [(1, "A" * 1300), (2, "B" * 1300)])
        np.save(idxd / "bozuk.npy", np.ones((3, 8), dtype=np.float32))
        (idxd / "bozuk.meta.jsonl").write_text(
            '{"book":"bozuk","p0":1,"p1":1,"text":"a"}\n{"book":"bozuk","p0":2,"p1":2,"text":"b"}\n',
            encoding="utf-8")
        _utime(md, 1000.0)
        _utime(idxd / "bozuk.npy", 2000.0)
        _utime(idxd / "bozuk.meta.jsonl", 2000.0)
        BVI.stamp_yaz(idxd, "bozuk", md, 3)   # H8: güncel stamp → "atla" → satır uyumsuzluğu hatası
        oz, out = _sessiz(BVI._indeksle, SahteModel(), idxd, clean, self.tmp, rapor=False)
        self.assertTrue(oz["bos"])
        self.assertEqual(oz["all_boyut"], None)
        self.assertEqual(oz["hatalar"][0]["kitap"], "bozuk")
        self.assertFalse((idxd / "_all.npy").exists())
        self.assertFalse((idxd / "_all.meta.jsonl").exists())
        self.assertIn("HATA", out)

    def test_eval_raporu_bicimi_korunur(self):
        clean, idxd = self.tmp / "cleaned", self.tmp / "index" / "vector"
        _md_yaz(clean, "kitap-a", [(1, "Phugoid " + "A" * 900), (2, "PID " + "B" * 900)])
        (self.tmp / "eval").mkdir()
        (self.tmp / "eval" / "questions.yaml").write_text(
            "- id: t1\n  soru: phugoid nedir\n- id: t2\n  soru: pid nedir\n", encoding="utf-8")
        oz, out = _sessiz(BVI._indeksle, SahteModel(), idxd, clean, self.tmp, rapor=True)
        self.assertEqual(oz["gomulen"], ["kitap-a"])
        rp = self.tmp / "outputs" / "testler" / "retrieval_full.md"
        self.assertTrue(rp.is_file())
        metin = rp.read_text(encoding="utf-8")
        self.assertIn("# Tam Korpus Retrieval Testi (API'siz)", metin)
        self.assertIn("Kitap: 1 | Chunk: 2 | Boyut: 8", metin)
        for qid in ("t1", "t2", "xtra1", "xtra2", "xtra3"):
            self.assertIn(f"## [{qid}]", metin)
        self.assertIn("**kitap-a** s.", metin)
        self.assertIn("rapor:", out)


class TestOncekiAll(unittest.TestCase):
    """Değişmemiş eser önceki _all'dan kopyalanır; sonuç, her eseri dosyalarından okumakla bayt bayt aynıdır."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_onceki_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.clean, self.idxd = self.tmp / "cleaned", self.tmp / "index" / "vector"
        yama = mock.patch.object(os, "fsync")       # yüzlerce küçük yazımda diski beklemek denemeyi dakikaya çıkarıyordu
        yama.start()
        self.addCleanup(yama.stop)

    def _kos(self, **kw):
        oz, out = _sessiz(BVI._indeksle, SahteModel(), self.idxd, self.clean, self.tmp, rapor=False, **kw)
        self.assertEqual((oz["hatalar"], oz["all_yazildi"]), ([], True), out)
        return oz

    def _all(self):
        return (self.idxd / "_all.npy").read_bytes(), (self.idxd / "_all.meta.jsonl").read_bytes()

    def _dosyalardan(self):
        """Olması gereken _all: eserler ad sırasıyla dosyalarından okunur, yinelenen metin ilk geçtiği yerde kalır."""
        gorulen, vektor, satir = set(), [], []
        for d in sorted(p for p in self.clean.iterdir()):
            E = np.load(self.idxd / f"{d.name}.npy")
            for v, ln in zip(E, (self.idxd / f"{d.name}.meta.jsonl").read_bytes().split(b"\n")):
                metin = json.loads(ln)["text"]
                if metin not in gorulen:
                    gorulen.add(metin)
                    vektor.append(v)
                    satir.append(ln + b"\n")
        b = io.BytesIO()
        np.save(b, np.array(vektor, dtype=np.float32))
        return b.getvalue(), b"".join(satir)

    def test_rastgele_degisikliklerde_dosyadan_okumakla_ayni(self):
        r = random.Random(7)
        ortak = [f"ortak {i} \u2028 " + "o" * 700 for i in range(6)]      # eserler arasında yinelenen parçalar

        def yaz(slug):
            _md_yaz(self.clean, slug, [(n, r.choice(ortak) if r.random() < 0.5 else f"{slug} {r.random()} " + "x" * 700)
                                       for n in range(1, r.randint(2, 6))])

        for i in range(12):
            yaz(f"eser-{i:02d}")
        self._kos()
        kopya = dosyadan = 0
        for tur in range(20):
            var = sorted(p.name for p in self.clean.iterdir())
            for _ in range(r.randint(0, 3)):
                s = r.choice(var)
                islem = r.random()
                if islem < 0.4:
                    yaz(f"eser-{r.randint(0, 99):02d}")
                elif islem < 0.7:
                    yaz(s)
                elif len(var) > 4:
                    shutil.rmtree(self.clean / s, ignore_errors=True)
            yenile = [r.choice(var)] if r.random() < 0.2 else []
            oz = self._kos(yenile=yenile)
            kopya += oz["kopyalanan"]
            dosyadan += len(oz["atlanan"]) - oz["kopyalanan"]
            self.assertTrue(self._all() == self._dosyalardan(), f"tur {tur}")
        self.assertGreater(kopya, 100)
        self.assertGreater(dosyadan, 0)     # yinelenen metnin sahibi gidince eser dosyalarından okundu

    def test_degismeyen_eserin_dosyalari_acilmaz(self):
        for s in ("a", "b", "c"):
            _md_yaz(self.clean, s, [(1, s * 900)])
        self._kos()
        _md_yaz(self.clean, "b", [(1, "yeni " * 150)])
        acilan, asil = [], open
        with mock.patch("builtins.open", lambda f, *a, **k: (acilan.append(Path(str(f)).name), asil(f, *a, **k))[1]):
            oz = self._kos()
        self.assertEqual((oz["gomulen"], oz["atlanan"], oz["kopyalanan"]), (["b"], ["a", "c"], 2))
        self.assertIn("b.md", acilan)
        self.assertEqual([x for x in acilan if x.split(".")[0] in ("a", "c")], [])

    def test_iz_guvenilmezse_dosyalardan_okunur(self):
        for s in ("a", "b"):
            _md_yaz(self.clean, s, [(1, s * 900)])
        self._kos()
        beklenen, iz = self._all(), self.idxd / BVI.IZ_ADI
        self.assertEqual(self._kos()["kopyalanan"], 2)

        def dokun(ad):
            _utime(self.idxd / ad, 1000.0)

        def model():
            for s in ("a", "b"):            # damgalar yeni modelle yazılmış; iz eski modelden
                p = self.idxd / f"{s}.stamp.json"
                p.write_text(json.dumps(dict(json.loads(p.read_text(encoding="utf-8")), model="baska")), encoding="utf-8")

        for ad, boz, ek in (("iz yok", iz.unlink, None), ("iz bozuk", lambda: iz.write_bytes(b"PK bozuk"), None),
                            ("iz yarim", lambda: iz.write_bytes(iz.read_bytes()[:200]), None),
                            ("_all.npy baskasinca yazildi", lambda: dokun("_all.npy"), None),
                            ("_all.meta baskasinca yazildi", lambda: dokun("_all.meta.jsonl"), None),
                            ("bolme surumu", lambda: None, mock.patch.object(BVI, "CHUNK_SURUM", "v3")),
                            ("model", model, mock.patch.object(BVI, "model_adi", return_value="baska"))):
            with self.subTest(ad):
                boz()
                with ek or contextlib.nullcontext():
                    self.assertEqual(self._kos()["kopyalanan"], 0)
                    self.assertEqual(self._all(), beklenen)
                    self.assertEqual(self._kos()["kopyalanan"], 2)      # iz yenilendi
                    self.assertEqual(self._all(), beklenen)

    def test_hatada_eski_all_ve_izi_gecerli_kalir(self):
        _md_yaz(self.clean, "iyi", [(1, "I" * 400)])
        self._kos()
        eski = self._all()
        _md_yaz(self.clean, "bozuk-kitap", [(1, "B" * 400)])
        oz, _ = _sessiz(BVI._indeksle, HataliModel(), self.idxd, self.clean, self.tmp, rapor=False)
        self.assertTrue(oz["all_korundu"])
        self.assertEqual(self._all(), eski)
        oz = self._kos()
        self.assertEqual((oz["gomulen"], oz["kopyalanan"], oz["all_satir"]), (["bozuk-kitap"], 1, 2))


class HataliModel(SahteModel):
    """Sahte model: 'bozuk-kitap |' ile başlayan metin gömmesinde istisna fırlatır (H12 testi)."""

    def encode(self, texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False):
        texts = list(texts)
        if any(isinstance(t, str) and t.startswith("bozuk-kitap |") for t in texts):
            raise RuntimeError("sahte encode hatasi")
        return super().encode(texts, batch_size=batch_size, normalize_embeddings=normalize_embeddings,
                              show_progress_bar=show_progress_bar)


class TestH12HataVeEskiAllKorunur(unittest.TestCase):
    """H12: bir eser bile başarısızsa _all yazılmaz (eski _all korunur), hatalar listelenir, main rc=1."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_h12_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.clean = self.tmp / "cleaned"
        self.idxd = self.tmp / "index" / "vector"
        self.idxd.mkdir(parents=True)

    def _eski_all_yaz(self):
        np.save(self.idxd / "_all.npy", np.full((1, 8), 5.0, dtype=np.float32))
        (self.idxd / "_all.meta.jsonl").write_text('{"book":"eski","p0":1,"p1":1,"text":"eski"}\n', encoding="utf-8")
        return (self.idxd / "_all.npy").read_bytes(), (self.idxd / "_all.meta.jsonl").read_bytes()

    def test_metindeki_satir_ayirici_karakter_indeksi_durdurmaz(self):
        # U+2028/U+2029/U+0085: str.splitlines bunlarda da böler, meta satırı npy'den fazla görünürdü
        _md_yaz(self.clean, "ayirici", [(1, "A" * 200 + "\u2028" + "B" * 100 + "\u2029" + "C" * 100 + "\u0085" + "D" * 50)])
        for _ in range(2):              # ilk yazım ve hazır dizinin yeniden okunması
            oz, out = _sessiz(BVI._indeksle, SahteModel(), self.idxd, self.clean, self.tmp, rapor=False)
            self.assertEqual((oz["hatalar"], oz["all_yazildi"]), ([], True), out)
        with open(self.idxd / "_all.meta.jsonl", encoding="utf-8") as f:
            satir = [json.loads(x) for x in f]
        self.assertEqual(len(satir), oz["all_satir"])
        self.assertIn("\u2028", satir[0]["text"])

    def test_encode_hatasi_hatalar_listesine_all_korunur(self):
        _md_yaz(self.clean, "iyi-kitap", [(1, "I" * 400)])
        _md_yaz(self.clean, "bozuk-kitap", [(1, "B" * 400)])
        eski_npy, eski_meta = self._eski_all_yaz()
        oz, out = _sessiz(BVI._indeksle, HataliModel(), self.idxd, self.clean, self.tmp, rapor=False)
        self.assertEqual(oz["gomulen"], ["iyi-kitap"])
        self.assertEqual(oz["atlanan"], [])
        self.assertEqual([h["kitap"] for h in oz["hatalar"]], ["bozuk-kitap"])
        neden = oz["hatalar"][0]["neden"]
        self.assertIn("gomme hatasi", neden)
        self.assertIn("sahte encode hatasi", neden)
        self.assertFalse(oz["all_yazildi"])
        self.assertTrue(oz["all_korundu"])
        self.assertFalse(oz["bos"])
        self.assertEqual(oz["all_satir"], 0)
        self.assertIsNone(oz["all_boyut"])
        # eski _all dokunulmadan kaldı
        self.assertEqual((self.idxd / "_all.npy").read_bytes(), eski_npy)
        self.assertEqual((self.idxd / "_all.meta.jsonl").read_bytes(), eski_meta)
        self.assertIn("HATA: bozuk-kitap", out)
        self.assertIn("eski _all korundu, hatali eserler: [bozuk-kitap]", out)
        # per-book yazım: yalnız başarılı eser yazıldı; hatalı eser için yarım dosya/stamp yok
        self.assertTrue((self.idxd / "iyi-kitap.npy").is_file())
        self.assertTrue((self.idxd / "iyi-kitap.meta.jsonl").is_file())
        self.assertTrue((self.idxd / "iyi-kitap.stamp.json").is_file())
        self.assertFalse((self.idxd / "bozuk-kitap.npy").exists())
        self.assertFalse((self.idxd / "bozuk-kitap.meta.jsonl").exists())
        self.assertFalse((self.idxd / "bozuk-kitap.stamp.json").exists())
        self.assertEqual(list(self.idxd.glob("*.tmp*")), [])

        # hata giderilince: tümü başarılı (iyi zaten güncel → atla, bozuk gömülür) → _all güncellenir
        oz2, out2 = _sessiz(BVI._indeksle, SahteModel(), self.idxd, self.clean, self.tmp, rapor=False)
        self.assertEqual(oz2["gomulen"], ["bozuk-kitap"])
        self.assertEqual(oz2["atlanan"], ["iyi-kitap"])
        self.assertEqual(oz2["hatalar"], [])
        self.assertTrue(oz2["all_yazildi"])
        self.assertFalse(oz2["all_korundu"])
        self.assertEqual(oz2["all_satir"], 2)
        all_lines = [json.loads(l) for l in (self.idxd / "_all.meta.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(sorted(x["book"] for x in all_lines), ["bozuk-kitap", "iyi-kitap"])
        self.assertEqual(np.load(self.idxd / "_all.npy").shape, (2, 8))
        self.assertIn("INDEX TAMAM", out2)

    def test_main_hata_cikis_kodu_1_basarida_0(self):
        _md_yaz(self.clean, "iyi-kitap", [(1, "I" * 400)])
        _md_yaz(self.clean, "bozuk-kitap", [(1, "B" * 400)])
        eski_npy, eski_meta = self._eski_all_yaz()

        def _st_modulu(model_sinifi):
            mod = types.ModuleType("sentence_transformers")
            mod.SentenceTransformer = model_sinifi
            return mod

        class HatalayanST:
            def __init__(self, model_dir, device=None):
                self.max_seq_length = None
            def encode(self, texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False):
                return HataliModel().encode(texts, batch_size=batch_size,
                                            normalize_embeddings=normalize_embeddings,
                                            show_progress_bar=show_progress_bar)

        class CalisanST(HatalayanST):
            def encode(self, texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False):
                return SahteModel().encode(texts, batch_size=batch_size,
                                           normalize_embeddings=normalize_embeddings,
                                           show_progress_bar=show_progress_bar)

        with mock.patch.object(BVI, "IDXD", self.idxd), mock.patch.object(BVI, "CLEAN", self.clean), \
                mock.patch.object(BVI, "ROOT", self.tmp), mock.patch.object(BVI, "RAPOR", self.tmp / "rap.md"), \
                mock.patch.object(BVI, "MODELDIR", "bge-m3"), \
                mock.patch.object(BVI.kp, "device", return_value="cpu"):
            with mock.patch.dict(sys.modules, {"sentence_transformers": _st_modulu(HatalayanST)}):
                rc1, out1 = _sessiz(BVI.main, [])
            self.assertEqual(rc1, 1, out1)
            self.assertIn("eski _all korundu, hatali eserler: [bozuk-kitap]", out1)
            self.assertIn("1 eser indekslenemedi: bozuk-kitap", out1)
            self.assertEqual((self.idxd / "_all.npy").read_bytes(), eski_npy)
            self.assertEqual((self.idxd / "_all.meta.jsonl").read_bytes(), eski_meta)

            with mock.patch.dict(sys.modules, {"sentence_transformers": _st_modulu(CalisanST)}):
                rc2, out2 = _sessiz(BVI.main, [])
            self.assertEqual(rc2, 0, out2)
            self.assertIn("INDEX TAMAM", out2)
            self.assertEqual(np.load(self.idxd / "_all.npy").shape, (2, 8))
            all_lines = [json.loads(l) for l in (self.idxd / "_all.meta.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(sorted(x["book"] for x in all_lines), ["bozuk-kitap", "iyi-kitap"])
            # başarısız koşudan kalan stamp yoktu; ikinci koşu ikisini de yazdı (chunk_surum v2)
            for slug in ("iyi-kitap", "bozuk-kitap"):
                st = BVI.stamp_oku(self.idxd, slug)
                self.assertEqual(st["chunk_surum"], "v2")
                self.assertEqual(st["model"], "bge-m3")

    def test_npy_okunamazsa_hata_ve_eski_all_korunur(self):
        _md_yaz(self.clean, "kitap-a", [(1, "A" * 400)])
        oz, _ = _sessiz(BVI._indeksle, SahteModel(), self.idxd, self.clean, self.tmp, rapor=False)
        self.assertTrue(oz["all_yazildi"])
        eski_npy = (self.idxd / "_all.npy").read_bytes()
        eski_meta = (self.idxd / "_all.meta.jsonl").read_bytes()
        # npy'yi boz: stamp md_sha eşleştiği için "atla" kararı verilir, np.load patlar
        (self.idxd / "kitap-a.npy").write_bytes(b"bu bir npy degil")
        oz2, out2 = _sessiz(BVI._indeksle, SahteModel(), self.idxd, self.clean, self.tmp, rapor=False)
        self.assertEqual([h["kitap"] for h in oz2["hatalar"]], ["kitap-a"])
        self.assertIn("npy okunamadi", oz2["hatalar"][0]["neden"])
        self.assertTrue(oz2["all_korundu"])
        self.assertFalse(oz2["all_yazildi"])
        self.assertTrue(oz2["bos"])                  # hiç geçerli eser kalmadı
        self.assertEqual((self.idxd / "_all.npy").read_bytes(), eski_npy)
        self.assertEqual((self.idxd / "_all.meta.jsonl").read_bytes(), eski_meta)
        self.assertIn("eski _all korundu, hatali eserler: [kitap-a]", out2)


class TestChunkBook(unittest.TestCase):
    """chunk_book v2 (7. tur): her chunk <= MAX_CHARS=1200; sayfa içi parça + sayfalar arası paketleme."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_chunk_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _chunks(self, slug, sayfalar):
        md = _md_yaz(self.tmp / "cleaned", slug, sayfalar)
        return BVI.chunk_book(md), md

    @staticmethod
    def _sayfalar(md: Path):
        raw = md.read_text(encoding="utf-8", errors="ignore")
        parts = re.split(r"<!--\s*s\.(\d+)\s*-->", raw)
        return [(int(parts[i]), parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]

    def test_sabit_1200(self):
        self.assertEqual(BVI.MAX_CHARS, 1200)

    def test_3000_kar_tek_sayfa_en_az_uc_chunk(self):
        cumleler = [f"Cumle {i}: bu sayfadaki ornek metin devam eder." for i in range(1, 81)]
        metin = " ".join(cumleler)
        self.assertGreaterEqual(len(metin), 3000)
        ch, md = self._chunks("tek-sayfa", [(1, metin)])
        self.assertGreaterEqual(len(ch), 3)
        self.assertTrue(all((a, b) == (1, 1) for _, a, b, _ in ch))
        self.assertTrue(all(0 < len(t) <= BVI.MAX_CHARS for *_, t in ch))
        self.assertEqual(_norm_ws("\n\n".join(t for *_, t in ch)), _norm_ws(metin))
        # cümle sınırından bölünmüş: parçalar "." ile biter (son parça dahil), kelime ortasından kesilmez
        self.assertTrue(all(t.endswith(".") for *_, t in ch))
        self.assertTrue(all(t.startswith("Cumle ") for *_, t in ch))
        # büyük sayfa + ardışık sayfa: büyük sayfanın son parçasına sığmayan sayfa ayrı chunk
        ch2, _ = self._chunks("tek-sayfa-2", [(2, metin), (3, "y" * 1100)])
        self.assertTrue(all((a, b) == (2, 2) for _, a, b, _ in ch2[:-1]))
        self.assertEqual(ch2[-1][:3], ("tek-sayfa-2", 3, 3))
        self.assertEqual(ch2[-1][3], "y" * 1100)

    def test_paketleme_500_600_300_uc_sayfa(self):
        ch, _ = self._chunks("paket", [(1, "a" * 500), (2, "b" * 600), (3, "c" * 300)])
        self.assertEqual([(a, b) for _, a, b, _ in ch], [(1, 2), (3, 3)])
        self.assertEqual([len(t) for *_, t in ch], [500 + 2 + 600, 300])
        self.assertEqual(ch[0][3], "a" * 500 + "\n\n" + "b" * 600)
        self.assertEqual(ch[1][3], "c" * 300)
        self.assertTrue(all(len(t) <= BVI.MAX_CHARS for *_, t in ch))

    def test_kucuk_ardisik_sayfalar_tek_chunk(self):
        sayfalar = [(i, f"S{i} " + "x" * 200) for i in range(1, 6)]   # 203 kar x 5 + 4*2 = 1023
        ch, _ = self._chunks("kucuk", sayfalar)
        self.assertEqual(len(ch), 1)
        self.assertEqual(ch[0][:3], ("kucuk", 1, 5))
        self.assertEqual(ch[0][3], "\n\n".join(t for _, t in sayfalar))
        self.assertLessEqual(len(ch[0][3]), BVI.MAX_CHARS)
        # 4 sayfa x 303 kar: ilk 3'ü birleşir (913 <= 1200), 4. ayrı (303)
        ch2, _ = self._chunks("kucuk2", [(i, chr(64 + i) * 303) for i in range(1, 5)])
        self.assertEqual([(a, b) for _, a, b, _ in ch2], [(1, 3), (4, 4)])
        self.assertEqual([len(t) for *_, t in ch2], [303 * 3 + 4, 303])

    def test_sayfa_ici_paragraf_ve_cumle_bolme(self):
        # tek sayfada 3 paragraf x ~620 kar: 620+2+620 > 1200 -> her paragraf ayri birim/chunk
        p1 = ("Bir paragraf " + "kelime " * 100)[:620].strip()
        p2 = ("Iki paragraf " + "sozcuk " * 100)[:620].strip()
        p3 = ("Uc paragraf " + "deger " * 100)[:620].strip()
        self.assertTrue(all(len(p) >= 600 for p in (p1, p2, p3)))
        sayfa = "\n\n".join([p1, p2, p3])
        self.assertGreater(len(sayfa), 1200)
        ch, _ = self._chunks("paragraf", [(2, sayfa)])
        self.assertEqual(len(ch), 3)
        self.assertTrue(all((a, b) == (2, 2) for _, a, b, _ in ch))
        self.assertEqual([t for *_, t in ch], [p1, p2, p3])
        self.assertTrue(all(len(t) <= BVI.MAX_CHARS for *_, t in ch))
        self.assertEqual(_norm_ws("\n\n".join(t for *_, t in ch)), _norm_ws(sayfa))
        # uzun tek paragraf (cumle sinirli): cumle sinirindan <=1200 parcalara bolunur
        uzun = "Cumle bir. " * 150
        ch2, _ = self._chunks("cumle", [(3, uzun)])
        self.assertEqual(len(ch2), 2)
        self.assertTrue(all((a, b) == (3, 3) for _, a, b, _ in ch2))
        self.assertTrue(all(0 < len(t) <= BVI.MAX_CHARS for *_, t in ch2))
        self.assertTrue(all(t.endswith(".") for *_, t in ch2))
        self.assertEqual(_norm_ws("\n\n".join(t for *_, t in ch2)), _norm_ws(uzun))
        # noktalamasiz uzun paragraf (kelime siniri): kelime ortasindan bolunmez
        kelimeli = "kelime " * 250   # 1750 kar
        ch3, _ = self._chunks("kelime", [(4, kelimeli)])
        self.assertEqual(len(ch3), 2)
        self.assertTrue(all(0 < len(t) <= BVI.MAX_CHARS for *_, t in ch3))
        self.assertTrue(all(set(t.split()) == {"kelime"} for *_, t in ch3))

    def test_dev_kelime_karakterle_bolunur(self):
        kelime = "w" * 2500   # bosluksuz tek "kelime" > 1200
        ch, _ = self._chunks("devkelime", [(1, kelime)])
        self.assertGreaterEqual(len(ch), 3)
        self.assertTrue(all((a, b) == (1, 1) for _, a, b, _ in ch))
        self.assertTrue(all(0 < len(t) <= BVI.MAX_CHARS for *_, t in ch))
        self.assertEqual("".join(t for *_, t in ch), kelime)

    def test_bos_sayfalar_atlanir_tumu_bossa_bos_liste(self):
        md = self.tmp / "cleaned" / "bos" / "bos.md"
        md.parent.mkdir(parents=True)
        md.write_text("<!-- s.1 -->\n\n<!-- s.2 -->\n   \n\n<!-- s.3 -->\n\n<!-- s.4 -->\nonce\n\n"
                      "<!-- s.5 -->\n", encoding="utf-8")
        self.assertEqual(BVI.chunk_book(md), [("bos", 4, 4, "once")])
        md2 = self.tmp / "cleaned" / "hepsi-bos" / "hepsi-bos.md"
        md2.parent.mkdir(parents=True)
        md2.write_text("<!-- s.1 -->\n \n<!-- s.2 -->\n\n<!-- s.3 -->\n", encoding="utf-8")
        self.assertEqual(BVI.chunk_book(md2), [])
        md3 = self.tmp / "cleaned" / "bos-isaretsiz" / "bos-isaretsiz.md"
        md3.parent.mkdir(parents=True)
        md3.write_text("   \n\n  \n", encoding="utf-8")
        self.assertEqual(BVI.chunk_book(md3), [])

    def test_isaretsiz_md_paragraflara_bolunur_ve_tavan(self):
        d = self.tmp / "cleaned" / "not"
        d.mkdir(parents=True)
        md = d / "not.md"
        kisa = [f"P{i} " + "kelime " * 80 for i in range(1, 6)]       # ~563 kar/paragraf
        uzun = "Cumle uzun. " * 200                                     # 2400 kar tek paragraf
        md.write_text("\n\n".join(kisa) + "\n\n" + uzun, encoding="utf-8")
        ch = BVI.chunk_book(md)
        self.assertTrue(ch)
        self.assertTrue(all((a, b) == (0, 0) and s == "not" for s, a, b, _ in ch))
        self.assertTrue(all(0 < len(t) <= BVI.MAX_CHARS for *_, t in ch))
        self.assertGreaterEqual(len(ch), 4)
        self.assertEqual(_norm_ws("\n\n".join(t for *_, t in ch)), _norm_ws(md.read_text(encoding="utf-8")))

    def test_icerik_kaybi_yok_reconstruct(self):
        sayfalar = [
            (1, "Kisa sayfa metni."),
            (2, ("Uzun paragraf cumlesi bir. " * 90) + "\n\n" + ("Ikinci paragraf " + "kelime " * 60).strip()),
            (3, "Satir bir\nSatir iki\nSatir uc"),
            (5, "Son sayfa " + "x" * 1150),
        ]
        ch, md = self._chunks("kayip", sayfalar)
        self.assertTrue(ch)
        self.assertTrue(all(0 < len(t) <= BVI.MAX_CHARS for *_, t in ch))
        self.assertTrue(all(1 <= a <= b <= 5 for _, a, b, _ in ch))
        beklenen = _norm_ws("\n\n".join(t.strip() for _, t in sayfalar if t.strip()))
        kurulan = _norm_ws("\n\n".join(t for *_, t in ch))
        self.assertEqual(kurulan, beklenen)
        # her sayfanin metni kendi sayfa numarasiyla temsil edilir
        pno = {a for _, a, _, _ in ch} | {b for _, _, b, _ in ch}
        self.assertTrue({1, 2, 3, 5} <= pno)

    def test_kod_ve_ofis_bloklari_bolunur_esleme_korunur(self):
        # py: sayfa 2 (sembol govdesi) >1200 -> birden cok chunk; hepsi p0=p1=2, ayni sembol/loc
        d = self.tmp / "cleaned" / "kod"
        md = _md_yaz(self.tmp / "cleaned", "kod", [
            (1, "modul ozeti " + "m" * 1100),
            (2, "def uzun_fonksiyon():\n" + "".join(f"    satir {i} = {i} * 2\n" for i in range(1, 140))),
        ])
        self.assertGreater(len(self._sayfalar(md)[1][1]), 1200)
        (d / "_meta.json").write_text(json.dumps({"kind": "py", "lang": "py", "symbols": 1}), encoding="utf-8")
        (d / "symbols.jsonl").write_text(
            json.dumps({"no": 2, "name": "uzun_fonksiyon", "type": "function",
                        "line_start": 10, "line_end": 90}) + "\n", encoding="utf-8")
        ch = BVI.chunk_book(md)
        ek = BVI._meta_ek_bilgi(d)
        satirlar = [BVI.meta_satiri(b, a, z, t, ek) for b, a, z, t in ch]
        self.assertGreaterEqual(len(ch), 3)   # 1 modul ozeti + >=2 fonksiyon parcasi
        self.assertEqual((satirlar[0]["kind"], satirlar[0]["loc"]), ("py", "s.1"))
        self.assertNotIn("symbol", satirlar[0])
        for s in satirlar[1:]:
            self.assertEqual((s["p0"], s["p1"]), (2, 2))
            self.assertEqual(s["kind"], "py")
            self.assertEqual(s["loc"], "L10-L90")
            self.assertEqual(s["symbol"], "uzun_fonksiyon")
            self.assertEqual(s["symbol_type"], "function")
            self.assertEqual(s["lang"], "py")
            self.assertLessEqual(len(s["text"]), BVI.MAX_CHARS)
        # xlsx: sayfa blogu >1200 -> birden cok chunk, hepsi ayni sheet loc'unu tasir
        dx = self.tmp / "cleaned" / "tablo"
        md2 = _md_yaz(self.tmp / "cleaned", "tablo", [
            (3, "| satir | A | B |\n" + "".join(f"| {i} | {i} | {i * 2} |\n" for i in range(1, 80))),
        ])
        (dx / "_meta.json").write_text(json.dumps(
            {"kind": "xlsx", "sheets": [{"no": 1, "name": "Formüller", "pages": [3], "range": "A1:D10"}]},
            ensure_ascii=False), encoding="utf-8")
        ch2 = BVI.chunk_book(md2)
        self.assertGreaterEqual(len(ch2), 2)
        ek2 = BVI._meta_ek_bilgi(dx)
        s2 = [BVI.meta_satiri(b, a, z, t, ek2) for b, a, z, t in ch2]
        self.assertTrue(all(s["loc"] == "Formüller!A1:D10" and s["kind"] == "xlsx"
                            and (s["p0"], s["p1"]) == (3, 3) and len(s["text"]) <= BVI.MAX_CHARS
                            for s in s2))

    def test_chunk_book_gercek_cleaned_salt_okunur(self):
        md_dirs = []
        if GERCEK_CLEANED.is_dir():
            md_dirs = sorted(d for d in GERCEK_CLEANED.iterdir()
                             if d.is_dir() and (d / f"{d.name}.md").is_file())
        if not md_dirs:
            # gerçek cleaned yoksa sentetik sayım + tavan
            sayfalar = [(1, "a" * 1300), (2, "b" * 700), (3, "c" * 400)]
            md = _md_yaz(self.tmp / "cleaned", "sentetik", sayfalar)
            ch = BVI.chunk_book(md)
            self.assertTrue(all(0 < len(t) <= BVI.MAX_CHARS for *_, t in ch))
            a_metin = _norm_ws("\n\n".join(t for *_, t in ch))
            b_metin = _norm_ws("\n\n".join(t for _, t in sayfalar))
            if a_metin != b_metin:
                # MAX_CHARS'tan uzun bosluksuz dizi ("a"*1300) zorunlu karakter bolunmesiyle
                # parcalanir; chunk sinirindaki "\n\n" normalize edilince bosluk gibi gorunur.
                # Icerik (bosluksuz karakter dizisi) yine birebir korunur (gercek cleaned daliyla ayni kural).
                self.assertTrue(any(len(w) > BVI.MAX_CHARS for _, t in sayfalar for w in t.split()),
                                "icerik kaybi (uzun bosluksuz dizi yokken fark)")
                self.assertEqual(re.sub(r"\s+", "", "\n\n".join(t for *_, t in ch)),
                                 re.sub(r"\s+", "", "\n\n".join(t for _, t in sayfalar)),
                                 "icerik kaybi (bosluksuz karsilastirma)")
            else:
                self.assertEqual(a_metin, b_metin, "icerik kaybi")
            return
        toplam = 0
        uzunluklar = []
        for d in md_dirs:
            md = d / f"{d.name}.md"
            ch = BVI.chunk_book(md)
            toplam += len(ch)
            for s, a, b, t in ch:
                self.assertEqual(s, d.name)
                self.assertGreater(len(t), 0, f"{d.name} s.{a}: bos chunk")
                self.assertLessEqual(len(t), BVI.MAX_CHARS,
                                     f"{d.name} s.{a}-{b}: {len(t)} > {BVI.MAX_CHARS}")
                uzunluklar.append(len(t))
            # icerik kaybi yok: chunk metinleri "\n\n" ile normalize edilmis sayfa metinlerine esit
            raw = md.read_text(encoding="utf-8", errors="ignore")
            parts = re.split(r"<!--\s*s\.(\d+)\s*-->", raw)
            if len(parts) > 1:
                pages = [parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)]
                pages = [p for p in pages if p]
            else:
                pages = [raw]
            a_metin = _norm_ws("\n\n".join(t for *_, t in ch))
            b_metin = _norm_ws("\n\n".join(pages))
            if a_metin != b_metin:
                # MAX_CHARS'tan uzun bosluksuz dizi (or. OCR dev tablo kenarligi "|---...---|"):
                # chunk sinirinda zorunlu karakter bolunmesi "\n\n" ekler; normalize edilince
                # bosluk gibi gorunur. Icerik (bosluksuz karakter dizisi) yine birebir korunur.
                self.assertTrue(any(len(w) > BVI.MAX_CHARS for w in raw.split()),
                                f"{d.name}: icerik kaybi (uzun bosluksuz dizi yokken fark)")
                self.assertEqual(re.sub(r"\s+", "", "\n\n".join(t for *_, t in ch)),
                                 re.sub(r"\s+", "", "\n\n".join(pages)),
                                 f"{d.name}: icerik kaybi (bosluksuz karsilastirma)")
            else:
                self.assertEqual(a_metin, b_metin, f"{d.name}: icerik kaybi")
        self.assertGreater(toplam, 0)
        L = sorted(uzunluklar)
        asan = sum(1 for x in uzunluklar if x > BVI.MAX_CHARS)
        print(f"\n[chunk_book v2 gercek cleaned] {len(md_dirs)} eser, {toplam} chunk, "
              f"min={L[0]} medyan={L[len(L)//2]} max={L[-1]} >{BVI.MAX_CHARS}={asan}")
        self.assertEqual(asan, 0)
        self.assertTrue(all(0 < x <= BVI.MAX_CHARS for x in uzunluklar))
        # 23 Aralik 2026: 90 eser -> 56.286 chunk (eski 24.216). Sabit sayi degil, makul aralik:
        if len(md_dirs) >= 50:
            self.assertGreater(toplam, 30000)
            # 8. tur: 5 OCR kitabi (~57k). 5 ajanli plan Dalga 2: 139 eser (84 + 55 yeni) -> 86.894 chunk.
            self.assertLessEqual(toplam, 120000)


class TestAskKovanPromptButcesi(unittest.TestCase):
    """ask_kovan prompt bütçesi: chunk kırpma, hedef/sert tavan, eski çıktı biçimi."""

    @staticmethod
    def _hit(book, p0, p1, text, score=0.5):
        return ({"book": book, "p0": p0, "p1": p1, "text": text}, score)

    @staticmethod
    def _kart(name, text, score=0.5, type_="OLGU"):
        return ({"name": name, "type": type_, "text": text, "books": "b1", "deg": 1}, score)

    def test_sabitler(self):
        self.assertEqual(AK.CHUNK_MAX_KAR, 1800)
        self.assertEqual((AK.CHUNK_BAS_KAR, AK.CHUNK_SON_KAR), (1200, 500))
        self.assertEqual(AK.BAGLAM_HEDEF_TOKEN, 4000)
        self.assertEqual(AK.BAGLAM_SERT_TOKEN, 8000)
        self.assertGreater(AK.BAGLAM_SERT_TOKEN, AK.BAGLAM_HEDEF_TOKEN)

    def test_chunk_kirp_kisa_tam_uzun_bas_son(self):
        kisa = "kisa metin " * 10
        self.assertEqual(AK._chunk_kirp(kisa), kisa)
        sinir = "x" * 1800
        self.assertEqual(AK._chunk_kirp(sinir), sinir)
        uzun = "".join(chr(65 + (i % 26)) for i in range(5000))
        k = AK._chunk_kirp(uzun)
        self.assertEqual(k, uzun[:1200] + "\n…\n" + uzun[-500:])
        self.assertEqual(len(k), 1200 + 3 + 500)
        self.assertLessEqual(len(k), AK.CHUNK_MAX_KAR)

    def test_normal_baglam_bicim_aynen_korunur(self):
        hits = [self._hit("kitap-a", 10, 12, "kisa parca bir", 0.9),
                self._hit("kitap-b", 0, 0, "kisa parca iki", 0.8)]
        cards = [self._kart("Phugoid", "Uzun periyotlu mod.", 0.7),
                 self._kart("PID", "Kontrolcu.", 0.6, "KONTROL_YONTEMI")]
        persona = "Sen KOVAN'sin."
        p = AK._prompt_kur("Phugoid nedir?", hits, cards, persona)
        blocks = ["[K1] (kitap-a s.10-12) kisa parca bir", "[K2] (kitap-b) kisa parca iki"]
        gblocks = ["[G1] (Phugoid — OLGU; kaynak: b1) Uzun periyotlu mod.",
                   "[G2] (PID — KONTROL_YONTEMI; kaynak: b1) Kontrolcu."]
        beklenen = "\n\n".join([
            persona + "\n\n---",
            "GOREV: Asagidaki kaynak parcalarina DAYANARAK soruyu cevapla. "
            "Cevabinda kullandigin parcalari [K1], [K2] gibi isaret et. "
            "Graf bilgi kartlari ([G1], [G2]...) yapisal ozet sunar; onlardan yararlanirsan [G#] ile isaret et. "
            "Kaynaklarda olmayan bilgiyi uydurma; yoksa 'kaynaklarda yok' de. "
            "Kaynak gostergesi olarak daima [K1]/[K2]... (ve gerekirse [G1]...) bicimini kullan.",
            "\n\n".join(blocks),
            "GRAF BILGI KARTLARI:\n" + "\n".join(gblocks),
            "SORU: Phugoid nedir?",
        ])
        self.assertEqual(p, beklenen)
        b = AK._baglam_kur(hits, cards)
        self.assertEqual((b["hit_sayisi"], b["kart_sayisi"]), (2, 2))
        self.assertLessEqual(b["tahmini_token"], AK.BAGLAM_HEDEF_TOKEN)

    def test_uzun_chunk_promptta_kirpilir(self):
        uzun = "A" * 1200 + "ORTA" * 100 + "B" * 500
        p = AK._prompt_kur("soru", [self._hit("kitap", 5, 5, uzun, 0.9)], [])
        self.assertIn("[K1] (kitap s.5-5) " + "A" * 1200 + "\n…\n" + "B" * 500, p)
        self.assertNotIn("ORTA", p)
        b = AK._baglam_kur([self._hit("kitap", 5, 5, uzun, 0.9)], [])
        self.assertEqual(len(b["bloklar"]), 1)
        self.assertLessEqual(len(b["bloklar"][0]), 1800 + 40)

    def test_hedef_asilinca_dusuk_skorlu_chunklar_duser(self):
        hits = [self._hit("kitap", i, i, f"MARK{i:02d} " + chr(65 + i % 26) * 4000, 1.0 - i * 0.05)
                for i in range(1, 13)]
        b = AK._baglam_kur(hits, [])
        self.assertEqual(b["hit_sayisi"], 9)
        self.assertLessEqual(b["tahmini_token"], AK.BAGLAM_HEDEF_TOKEN)
        self.assertLessEqual(b["tahmini_token"], AK.BAGLAM_SERT_TOKEN)
        self.assertEqual(len(b["bloklar"]), b["hit_sayisi"])
        self.assertTrue(b["bloklar"][0].startswith("[K1] (kitap s.1-1) MARK01 "))
        for i, blk in enumerate(b["bloklar"]):
            self.assertTrue(blk.startswith(f"[K{i+1}] "), blk[:20])
            self.assertLessEqual(len(blk), 1800 + 60)
        tum = "\n".join(b["bloklar"])
        self.assertIn("MARK01", tum)
        self.assertNotIn("MARK12", tum)
        self.assertNotIn("MARK11", tum)
        self.assertNotIn("MARK10", tum)

    def test_kartlar_ve_chunklar_skora_gore_duser(self):
        hits = [self._hit("kitap", 1, 1, "H1 " + "a" * 4000, 0.90),
                self._hit("kitap", 2, 2, "H2 " + "b" * 4000, 0.80),
                self._hit("kitap", 3, 3, "H3 " + "c" * 4000, 0.10),
                self._hit("kitap", 4, 4, "H4 " + "d" * 4000, 0.05)]
        cards = [self._kart("Kart1", "C1 " + "e" * 4000, 0.85),
                 self._kart("Kart2", "C2 " + "f" * 4000, 0.70),
                 self._kart("Kart3", "C3 " + "g" * 4000, 0.60)]
        b = AK._baglam_kur(hits, cards)
        self.assertLessEqual(b["tahmini_token"], AK.BAGLAM_HEDEF_TOKEN)
        self.assertEqual(b["hit_sayisi"], 2)   # H3 (0.10) ve H4 (0.05) dustu; kartlar kaldi
        self.assertEqual(b["kart_sayisi"], 3)
        self.assertTrue(b["bloklar"][0].startswith("[K1] (kitap s.1-1) H1 "))
        self.assertTrue(b["bloklar"][1].startswith("[K2] (kitap s.2-2) H2 "))
        self.assertTrue(b["gbloklar"][0].startswith("[G1] (Kart1 — OLGU; kaynak: b1) C1 "))
        self.assertTrue(b["gbloklar"][2].startswith("[G3] (Kart3 — OLGU; kaynak: b1) C3 "))
        tum = "\n".join(b["bloklar"] + b["gbloklar"])
        self.assertNotIn("H3 ", tum)
        self.assertNotIn("H4 ", tum)
        # dusuk skorlu kartlar chunk'lardan once duser
        h2 = [self._hit("kitap", i, i, f"HH{i} " + "z" * 4000, 0.9 - i * 0.01) for i in range(1, 5)]
        c2 = [self._kart(f"D{i}", "DD " + "q" * 4000, 0.02) for i in range(1, 4)]
        b2 = AK._baglam_kur(h2, c2)
        self.assertEqual(b2["kart_sayisi"], 2)   # en dusuk skorlu D3 dustu; chunk'lar kaldi
        self.assertEqual(b2["hit_sayisi"], 4)
        self.assertTrue(b2["gbloklar"][1].startswith("[G2] (D2 — OLGU; kaynak: b1) DD "))
        self.assertNotIn("D3 — OLGU", "\n".join(b2["gbloklar"]))
        self.assertLessEqual(b2["tahmini_token"], AK.BAGLAM_HEDEF_TOKEN)

    def test_answer_prompt_kur_ve_cikti_bicimi(self):
        import types
        yakalanan = {}

        class FakeLLM:
            def ask(self, prompt):
                yakalanan["prompt"] = prompt
                return {"text": "Cevap [K1] [G1]", "seconds": 1.25}

        modul = types.ModuleType("kovan_llm")
        modul.KovanLLM = FakeLLM
        hits = [self._hit("kitap-a", 10, 12, "parca", 0.9)]
        cards = [self._kart("Phugoid", "mod", 0.7)]
        # Gerçek peteğe sızmamak için ROOT geçici dizin: config.yaml yok (önbellek varsayılan kapalı),
        # kimlikler.json yok; aksi halde answer() cevap önbelleğine yazıp sonraki koşuda FakeLLM'i atlar.
        izole_kok = Path(tempfile.mkdtemp(prefix="kovan_ak_root_"))
        with mock.patch.dict(sys.modules, {"kovan_llm": modul}), \
                mock.patch.object(AK, "_persona", return_value="PERSONA"), \
                mock.patch.object(AK, "ROOT", izole_kok):
            txt, secs = AK.answer("soru?", hits, cards)
        self.assertEqual((txt, secs), ("Cevap [K1] [G1]", 1.25))
        self.assertEqual(yakalanan["prompt"], AK._prompt_kur("soru?", hits, cards, "PERSONA"))
        self.assertIn("[K1] (kitap-a s.10-12) parca", yakalanan["prompt"])
        self.assertIn("GRAF BILGI KARTLARI:\n[G1] (Phugoid — OLGU; kaynak: b1) mod", yakalanan["prompt"])
        self.assertTrue(yakalanan["prompt"].endswith("SORU: soru?"))
        # cards=None -> retrieve_cards cagrilir; hata olursa bos kart listesi
        with mock.patch.dict(sys.modules, {"kovan_llm": modul}), \
                mock.patch.object(AK, "_persona", return_value=""), \
                mock.patch.object(AK, "retrieve_cards", side_effect=RuntimeError("yok")), \
                mock.patch.object(AK, "ROOT", Path(tempfile.mkdtemp(prefix="kovan_ak_root_"))):
            txt2, _ = AK.answer("soru2", hits)
        self.assertEqual(txt2, "Cevap [K1] [G1]")
        self.assertNotIn("GRAF BILGI KARTLARI", yakalanan["prompt"])
        self.assertEqual(yakalanan["prompt"], AK._prompt_kur("soru2", hits, [], ""))

    def test_retrieve_satir_uyumsuzlugunda_hata(self):
        tmp = Path(tempfile.mkdtemp(prefix="kovan_ak_ret_"))
        try:
            np.save(tmp / "_all.npy", np.ones((2, 4), dtype=np.float32))
            (tmp / "_all.meta.jsonl").write_text('{"book":"b","p0":1,"p1":1,"text":"x"}\n', encoding="utf-8")

            class FakeEmb:
                def encode(self, qs, normalize_embeddings=True):
                    return np.ones((1, 4), dtype=np.float32)

            with mock.patch.object(AK, "IDXD", tmp), \
                    mock.patch.object(AK, "emb_model", return_value=FakeEmb()):
                with self.assertRaises(ValueError):
                    AK.retrieve("soru")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class GecModelTestleri(unittest.TestCase):
    """Embedding modeli yalnız gömülecek eser varken yüklenir."""

    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="gecmodel_")
        self.addCleanup(t.cleanup)
        kok = Path(t.name)
        self.clean = kok / "cleaned"
        _md_yaz(self.clean, "a", [(1, "Ilk eserin yeterince uzun metni. " * 20)])
        for ad, deger in (("ROOT", kok), ("CLEAN", self.clean), ("IDXD", kok / "index" / "vector"),
                          ("RAPOR", kok / "rapor.json")):
            y = mock.patch.object(BVI, ad, deger)
            y.start()
            self.addCleanup(y.stop)
        self.yuklenen = []

    def _kos(self, bellek=(True, "")):
        def kur(yol, device=None):
            self.yuklenen.append(yol)
            m = SahteModel()
            m.half = lambda: m
            return m
        with mock.patch.dict(sys.modules, sentence_transformers=types.SimpleNamespace(SentenceTransformer=kur)), \
                mock.patch.object(BVI.kp, "agir_is_denetimi", return_value=bellek), \
                mock.patch.object(BVI.kp, "embedding_model_dir", return_value=Path("bge-m3")), \
                mock.patch.object(BVI.kp, "device", return_value="cpu"), contextlib.redirect_stderr(io.StringIO()):
            return _sessiz(BVI.main, [])[0]

    def test_yeni_eser_yoksa_model_yuklenmez(self):
        self.assertEqual((self._kos(), len(self.yuklenen)), (0, 1))
        self.assertEqual((self._kos(), len(self.yuklenen)), (0, 1))
        _md_yaz(self.clean, "b", [(1, "Ikinci eserin yeterince uzun metni. " * 20)])
        _md_yaz(self.clean, "c", [(1, "Ucuncu eserin yeterince uzun metni. " * 20)])
        self.assertEqual((self._kos(), len(self.yuklenen)), (0, 2))
        self.assertEqual({json.loads(x)["book"] for x in (BVI.IDXD / "_all.meta.jsonl").read_text("utf-8").splitlines()},
                         {"a", "b", "c"})

    def test_bellek_yetmezse_3_ile_cikar_eski_indeks_durur(self):
        self._kos()
        eski = (BVI.IDXD / "_all.npy").read_bytes()
        _md_yaz(self.clean, "b", [(1, "Ikinci eserin yeterince uzun metni. " * 20)])
        with self.assertRaises(SystemExit) as h:
            self._kos(bellek=(False, "bellek yetersiz"))
        self.assertEqual(h.exception.code, 3)
        self.assertEqual((BVI.IDXD / "_all.npy").read_bytes(), eski)


if __name__ == "__main__":
    unittest.main(verbosity=2)


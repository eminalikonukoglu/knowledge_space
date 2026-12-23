# -*- coding: utf-8 -*-
"""KOVAN - U2 meta_onar testleri (sentetik temp space; GPU/LLM yok).

Kapsam: tam metin meta v2 + stamp, _all (tam-metin sha1 dedupe) tutarliligi, yedek klasoru,
JSON rapor, idempotentlik, md degismis kitap -> yeniden_gomme_gerekli + dokunulmamislik,
--kuru-kosu hicbir sey yazmaz, bozuk/eksik meta satirlarinda cokme yok.
Kosu (runtime kokunden):
  python -m unittest discover -s tests -p "test_meta_onar.py" -v
"""
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
PY = sys.executable
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import build_vector_index as BVI  # noqa: E402
import meta_onar as MO  # noqa: E402


def _vektor(n, kitap_no, boyut=6):
    """Satir kimligi belirgin sahte vektorler: E[i] = [kitap_no, i, 1, ...]."""
    E = np.zeros((n, boyut), dtype=np.float32)
    for i in range(n):
        E[i, 0] = kitap_no
        E[i, 1] = i
        E[i, 2] = 1.0
        E[i, 3] = (kitap_no * 100 + i) / 1000.0
    return E


def _kitap_ekle(kok, slug, sayfalar, kitap_no=1, satir_sayisi=None, eski_meta=None,
                ek_meta=None, semboller=None):
    """Sentetik kitap: cleaned/<slug>/<slug>.md + eski usul 500-kar meta + sahte npy."""
    d = kok / "cleaned" / slug
    d.mkdir(parents=True, exist_ok=True)
    md = d / f"{slug}.md"
    md.write_text("".join(f"<!-- s.{no} -->\n{t}\n\n" for no, t in sayfalar), encoding="utf-8")
    if ek_meta is not None:
        (d / "_meta.json").write_text(json.dumps(ek_meta, ensure_ascii=False), encoding="utf-8")
    if semboller is not None:
        (d / "symbols.jsonl").write_text(
            "".join(json.dumps(s, ensure_ascii=False) + "\n" for s in semboller), encoding="utf-8")
    chunks = BVI.chunk_book(md)
    idxd = kok / "index" / "vector"
    idxd.mkdir(parents=True, exist_ok=True)
    n = len(chunks) if satir_sayisi is None else satir_sayisi
    E = _vektor(n, kitap_no)
    npy = idxd / f"{slug}.npy"
    met = idxd / f"{slug}.meta.jsonl"
    np.save(npy, E)
    if eski_meta is None:
        eski = [{"book": b, "p0": a, "p1": z, "text": t[:500]} for b, a, z, t in chunks]
        lines = [json.dumps(x, ensure_ascii=False) for x in eski]
    elif isinstance(eski_meta, str):
        lines = eski_meta.splitlines()
    else:
        lines = list(eski_meta)
    met.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return {"slug": slug, "md": md, "npy": npy, "met": met, "chunks": chunks, "E": E, "meta_lines": lines}


def _all_kur(kok, kayit):
    """Eski usul _all: kitap sirasi + meta text dedupe (500-kar kirpik metinlerle)."""
    idxd = kok / "index" / "vector"
    gorulen = set()
    meta_lines = []
    parcalar = []
    for slug in sorted(kayit):
        k = kayit[slug]
        E = np.load(k["npy"])
        keep = []
        for j, ln in enumerate(k["meta_lines"]):
            try:
                txt = json.loads(ln).get("text", "")
            except Exception:
                txt = ln
            if txt in gorulen:
                continue
            gorulen.add(txt)
            keep.append(j)
            meta_lines.append(ln)
        if keep:
            parcalar.append(np.asarray(E[keep], dtype=np.float32))
    E_all = np.vstack(parcalar) if parcalar else np.zeros((0, 6), dtype=np.float32)
    np.save(idxd / "_all.npy", E_all)
    (idxd / "_all.meta.jsonl").write_text("\n".join(meta_lines), encoding="utf-8")
    return E_all, meta_lines


def _dosya_ozeti(kok: Path):
    """Kok altindaki tum dosya/klasorlerin (rel yol -> sha1|'DIR') ani goruntusu."""
    out = {}
    for p in sorted(kok.rglob("*")):
        rel = p.relative_to(kok).as_posix()
        if p.is_dir():
            out[rel] = "DIR"
        else:
            out[rel] = hashlib.sha1(p.read_bytes()).hexdigest()
    return out


def _jsonl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


# chunk v2 (7. tur): MAX_CHARS=1200; sayfa metinleri <=1200 secildi ki her sayfa tek chunk olsun
# (komsu sayfalar toplami >1200 -> ayri chunk; eski 3/2/1 chunk sayilari korunur).
TEMEL = {
    "alfa": [(1, "A1 " + "a" * 1150), (2, "A2 " + "b" * 1150), (3, "A3 " + "c" * 1150)],
    "beta": [(1, "B1 " + "d" * 1150), (2, "B2 " + "e" * 1150)],
    "gama": [(1, "G1 " + "f" * 600)],
}


def _temel_space(kok: Path):
    kayit = {}
    for no, slug in enumerate(sorted(TEMEL), 1):
        kayit[slug] = _kitap_ekle(kok, slug, TEMEL[slug], no)
    _all_kur(kok, kayit)
    return kayit


class TestMetaOnarTemel(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_onar_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_isle_tam_metin_stamp_yedek_rapor_all(self):
        kayit = _temel_space(self.tmp)
        npy_once = {s: hashlib.sha1(k["npy"].read_bytes()).hexdigest() for s, k in kayit.items()}
        all_npy_once = hashlib.sha1((self.tmp / "index" / "vector" / "_all.npy").read_bytes()).hexdigest()
        r = MO.isle(self.tmp)
        self.assertEqual(r["kitap_sayisi"], 3)
        self.assertEqual(r["onarilan"], ["alfa", "beta", "gama"])
        self.assertEqual(r["onarilan_sayisi"], 3)
        self.assertEqual(r["yeniden_gomme_gerekli"], [])
        self.assertEqual(r["hatalar"], [])
        self.assertFalse(r["kuru_kosu"])
        # npy'lara dokunulmadi
        for s, k in kayit.items():
            self.assertEqual(hashlib.sha1(k["npy"].read_bytes()).hexdigest(), npy_once[s])
        # per-kitap meta: tam metin + v2 alanlar + satir sayisi korunur
        vec = self.tmp / "index" / "vector"
        uzunluklar = []
        for s, k in kayit.items():
            lines = _jsonl(k["met"])
            self.assertEqual(len(lines), len(k["chunks"]))
            for row, (b, a, z, t) in zip(lines, k["chunks"]):
                self.assertEqual(row["book"], s)
                self.assertEqual((row["p0"], row["p1"]), (a, z))
                self.assertEqual(row["text"], t)          # TAM METIN (500'de kesik yok)
                self.assertEqual(row["kind"], "book")
                self.assertEqual(row["loc"], f"s.{a}" if a == z else f"s.{a}-{z}")
                uzunluklar.append(len(t))
            self.assertTrue(any(len(x["text"]) > 500 for x in lines))
            st = BVI.stamp_oku(vec, s)
            self.assertIsNotNone(st)
            self.assertEqual(st["md_sha1"], hashlib.sha1(k["md"].read_bytes()).hexdigest())
            self.assertEqual(st["chunks"], len(k["chunks"]))
            self.assertEqual(st["model"], "bge-m3")
            self.assertEqual(st["seq"], 512)
            self.assertAlmostEqual(st["md_mtime"], k["md"].stat().st_mtime, places=3)
            self.assertTrue(st["built_at"])
        # _all: 6 satir, kitap sirasi, tam metin, npy ayni sira (dedupe maskesi degismedi)
        all_lines = _jsonl(vec / "_all.meta.jsonl")
        self.assertEqual([x["book"] for x in all_lines], ["alfa"] * 3 + ["beta"] * 2 + ["gama"])
        self.assertEqual([x["text"] for x in all_lines],
                         [t for s in ("alfa", "beta", "gama") for *_, t in kayit[s]["chunks"]])
        self.assertTrue(all(len(x["text"]) > 500 for x in all_lines))
        E_all = np.load(vec / "_all.npy")
        self.assertEqual(E_all.shape, (6, 6))
        beklenen = np.vstack([kayit[s]["E"] for s in ("alfa", "beta", "gama")])
        np.testing.assert_array_equal(E_all, beklenen)
        self.assertEqual(hashlib.sha1((vec / "_all.npy").read_bytes()).hexdigest(), all_npy_once)
        # yedek: eski 500-kar meta'lar + _all.meta.jsonl (+ _all.npy) kopyalanmis
        yedek = Path(r["yedek"])
        self.assertTrue(yedek.is_dir())
        self.assertTrue(yedek.name.startswith("_meta_bak_"))
        self.assertEqual(yedek.parent, vec)
        for ad in ("alfa.meta.jsonl", "beta.meta.jsonl", "gama.meta.jsonl", "_all.meta.jsonl", "_all.npy"):
            self.assertTrue((yedek / ad).is_file(), ad)
        eski_alfa = _jsonl(yedek / "alfa.meta.jsonl")
        self.assertEqual(len(eski_alfa), 3)
        self.assertTrue(all(len(x["text"]) == 500 for x in eski_alfa))
        self.assertEqual(yedek.joinpath("alfa.meta.jsonl").read_text(encoding="utf-8"),
                         "\n".join(kayit["alfa"]["meta_lines"]) + "\n")
        # rapor dosyasi + alanlar
        rp = Path(r["rapor"])
        self.assertTrue(rp.is_file())
        self.assertEqual(rp.parent, self.tmp / "outputs" / "logs")
        self.assertTrue(rp.name.startswith("meta_onar_"))
        self.assertTrue(rp.name.endswith(".json"))
        diske = json.loads(rp.read_text(encoding="utf-8"))
        self.assertEqual(diske, r)
        self.assertEqual(r["satirlar"], {"kitap_toplami": 6, "all_oncesi": 6, "all_sonrasi": 6,
                                         "kopya_sayisi": 0})
        self.assertEqual(r["metin"]["medyan"], statistics.median(uzunluklar))
        self.assertEqual(r["metin"]["max"], max(uzunluklar))
        self.assertEqual(r["metin"]["tam_500_orani"], 0.0)
        self.assertEqual(r["metin"]["toplam_kar"], sum(uzunluklar))
        self.assertEqual(r["metin"]["satir_sayisi"], 6)
        self.assertGreaterEqual(r["sure_sn"], 0.0)
        self.assertEqual(list(vec.glob("*.tmp*")), [])

    def test_ikinci_kosu_idempotent(self):
        kayit = _temel_space(self.tmp)
        vec = self.tmp / "index" / "vector"
        npy_once = {s: k["npy"].read_bytes() for s, k in kayit.items()}
        r1 = MO.isle(self.tmp)
        meta1 = {s: k["met"].read_bytes() for s, k in kayit.items()}
        all1 = (vec / "_all.meta.jsonl").read_bytes()
        allnpy1 = (vec / "_all.npy").read_bytes()
        r2 = MO.isle(self.tmp)
        meta2 = {s: k["met"].read_bytes() for s, k in kayit.items()}
        self.assertEqual(meta1, meta2)
        self.assertEqual((vec / "_all.meta.jsonl").read_bytes(), all1)
        self.assertEqual((vec / "_all.npy").read_bytes(), allnpy1)
        for s, k in kayit.items():
            self.assertEqual(k["npy"].read_bytes(), npy_once[s])
        for alan in ("kitap_sayisi", "onarilan", "onarilan_sayisi", "yeniden_gomme_gerekli",
                     "satirlar", "metin", "kuru_kosu"):
            self.assertEqual(r1[alan], r2[alan], alan)
        # ikinci kosu yeni rapor/yedek dosyasi uretir ama onceki yedegi ezmez
        self.assertNotEqual(r1["rapor"], r2["rapor"])
        self.assertNotEqual(r1["yedek"], r2["yedek"])
        self.assertTrue(Path(r1["yedek"]).is_dir() and Path(r2["yedek"]).is_dir())
        self.assertTrue(Path(r1["rapor"]).is_file() and Path(r2["rapor"]).is_file())

    def test_kuru_kosu_hicbir_sey_yazmaz(self):
        _temel_space(self.tmp)
        once = _dosya_ozeti(self.tmp)
        r = MO.isle(self.tmp, kuru_kosu=True)
        sonra = _dosya_ozeti(self.tmp)
        self.assertEqual(once, sonra)
        self.assertTrue(r["kuru_kosu"])
        self.assertIsNone(r["yedek"])
        self.assertIsNone(r["rapor"])
        self.assertFalse((self.tmp / "outputs").exists())
        self.assertEqual(r["onarilan"], ["alfa", "beta", "gama"])
        self.assertEqual(r["satirlar"], {"kitap_toplami": 6, "all_oncesi": 6, "all_sonrasi": 6,
                                         "kopya_sayisi": 0})
        self.assertEqual(r["metin"]["satir_sayisi"], 6)
        self.assertGreater(r["metin"]["max"], 1000)

    def test_cli_kuru_kosu_ozet_ve_yazmama(self):
        _temel_space(self.tmp)
        once = _dosya_ozeti(self.tmp)
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        for k in ("KOVAN_SPACE", "KOVAN_SPACES_DIR", "KOVAN_SPACE_NAME"):
            env.pop(k, None)
        r = subprocess.run([PY, str(SCRIPTS / "meta_onar.py"), str(self.tmp), "--kuru-kosu"],
                           cwd=str(RUNTIME), env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("meta_onar (kuru kosu): kitap 3 | onarilan 3", r.stdout)
        self.assertIn("satirlar: kitap_toplami=6 all_oncesi=6 all_sonrasi=6 kopya=0", r.stdout)
        self.assertEqual(_dosya_ozeti(self.tmp), once)

    def test_cli_space_verilmezse_env_kullanilir(self):
        _temel_space(self.tmp)
        once = _dosya_ozeti(self.tmp)
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env["KOVAN_SPACE"] = str(self.tmp)
        r = subprocess.run([PY, str(SCRIPTS / "meta_onar.py"), "--kuru-kosu"],
                           cwd=str(RUNTIME), env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("kitap 3 | onarilan 3", r.stdout)
        self.assertEqual(_dosya_ozeti(self.tmp), once)

class TestMetaOnarTazelikVeMaske(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kovan_onar2_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_md_degismis_kitap_yeniden_gomme_gerekli_ve_dokunulmaz(self):
        kayit = _temel_space(self.tmp)
        vec = self.tmp / "index" / "vector"
        beta = kayit["beta"]
        beta_met_once = beta["met"].read_bytes()
        beta_npy_once = beta["npy"].read_bytes()
        # beta md'si degisti: 3 sayfa -> 3 chunk; eski npy 2 satir -> uyumsuz
        beta["md"].write_text(
            "<!-- s.1 -->\n" + "Y1 " + "x" * 1150 + "\n\n<!-- s.2 -->\n" + "Y2 " + "y" * 1150 +
            "\n\n<!-- s.3 -->\n" + "Y3 " + "z" * 1150 + "\n", encoding="utf-8")
        r = MO.isle(self.tmp)
        self.assertEqual(r["yeniden_gomme_gerekli"], ["beta"])
        self.assertIn("npy satiri 2 != chunk 3", r["yeniden_gomme_neden"]["beta"])
        self.assertEqual(r["onarilan"], ["alfa", "gama"])
        # beta'ya dokunulmadi: eski meta, npy ayni, stamp yok
        self.assertEqual(beta["met"].read_bytes(), beta_met_once)
        self.assertEqual(beta["npy"].read_bytes(), beta_npy_once)
        self.assertFalse((vec / "beta.stamp.json").exists())
        self.assertTrue((vec / "alfa.stamp.json").is_file())
        # _all: alfa(3) + beta eski(2) + gama(1) = 6 satir; kitap sirasi korunur
        all_lines = _jsonl(vec / "_all.meta.jsonl")
        self.assertEqual([x["book"] for x in all_lines], ["alfa"] * 3 + ["beta"] * 2 + ["gama"])
        beta_rows = [x for x in all_lines if x["book"] == "beta"]
        self.assertEqual([x["text"] for x in beta_rows], [t[:500] for *_, t in beta["chunks"]])
        self.assertTrue(all(len(x["text"]) == 500 for x in beta_rows))
        E_all = np.load(vec / "_all.npy")
        self.assertEqual(E_all.shape, (6, 6))
        beklenen = np.vstack([kayit["alfa"]["E"], kayit["beta"]["E"], kayit["gama"]["E"]])
        np.testing.assert_array_equal(E_all, beklenen)
        self.assertEqual(r["satirlar"], {"kitap_toplami": 6, "all_oncesi": 6, "all_sonrasi": 6,
                                         "kopya_sayisi": 0})
        # metin istatistikleri yalniz onarilan 2 kitabin 4 satiri uzerinden
        self.assertEqual(r["metin"]["satir_sayisi"], 4)

    def test_stamp_md_sha_celiskisi_yeniden_gomme_gerekli(self):
        kayit = _temel_space(self.tmp)
        vec = self.tmp / "index" / "vector"
        gama = kayit["gama"]
        eski_stamp = BVI.stamp_olustur(gama["md"], 1)
        eski_stamp["md_sha1"] = "0" * 40
        stamp_yolu = vec / "gama.stamp.json"
        stamp_yolu.write_text(json.dumps(eski_stamp), encoding="utf-8")
        gama_met_once = gama["met"].read_bytes()
        r = MO.isle(self.tmp)
        self.assertEqual(r["onarilan"], ["alfa", "beta"])
        self.assertEqual(r["yeniden_gomme_gerekli"], ["gama"])
        self.assertIn("stamp.md_sha1", r["yeniden_gomme_neden"]["gama"])
        # gama'ya dokunulmadi; eski satirlariyla _all'da kaldi
        self.assertEqual(gama["met"].read_bytes(), gama_met_once)
        self.assertEqual(json.loads(stamp_yolu.read_text(encoding="utf-8")), eski_stamp)
        all_books = [x["book"] for x in _jsonl(vec / "_all.meta.jsonl")]
        self.assertEqual(all_books, ["alfa"] * 3 + ["beta"] * 2 + ["gama"])

    def test_tam_metin_dedupe_maskesi_500den_farkli(self):
        kok = self.tmp / "dup"
        onek = "P" * 600
        x1 = onek + " X-kuyruk " + "a" * 560     # 1170 kar (tek sayfa/tek chunk)
        x2 = onek + " Y-kuyruk " + "b" * 560     # ilk 500 ayni, tam metin farkli
        y = "ayni-tam-metin " + "c" * 1100       # 1115 kar; iki kitapta birebir ayni
        k1 = _kitap_ekle(kok, "k1", [(1, x1), (2, y)], 1)
        k2 = _kitap_ekle(kok, "k2", [(1, x2), (2, y)], 2)
        self.assertEqual(len(k1["chunks"]), 2)
        self.assertEqual(len(k2["chunks"]), 2)
        self.assertEqual(x1[:500], x2[:500])
        E_all_once, meta_once = _all_kur(kok, {"k1": k1, "k2": k2})
        self.assertEqual(len(meta_once), 2)      # eski 500-kar dedupe: x1/x2 bir + y bir
        self.assertEqual(E_all_once.shape, (2, 6))
        r = MO.isle(kok)
        self.assertEqual(r["yeniden_gomme_gerekli"], [])
        self.assertEqual(r["satirlar"], {"kitap_toplami": 4, "all_oncesi": 2, "all_sonrasi": 3,
                                         "kopya_sayisi": 1})
        vec = kok / "index" / "vector"
        all_lines = _jsonl(vec / "_all.meta.jsonl")
        self.assertEqual([x["book"] for x in all_lines], ["k1", "k1", "k2"])
        self.assertEqual([x["text"] for x in all_lines], [x1, y, x2])
        E_all = np.load(vec / "_all.npy")
        self.assertEqual(E_all.shape, (3, 6))
        np.testing.assert_array_equal(E_all, np.vstack([k1["E"], k2["E"][:1]]))
        # ikinci kosu ayni sonuc (idempotent)
        all1 = (vec / "_all.meta.jsonl").read_bytes()
        npy1 = (vec / "_all.npy").read_bytes()
        r2 = MO.isle(kok)
        self.assertEqual(r2["satirlar"]["kitap_toplami"], r["satirlar"]["kitap_toplami"])
        self.assertEqual(r2["satirlar"]["all_sonrasi"], r["satirlar"]["all_sonrasi"])
        self.assertEqual(r2["satirlar"]["kopya_sayisi"], r["satirlar"]["kopya_sayisi"])
        self.assertEqual(r2["satirlar"]["all_oncesi"], r["satirlar"]["all_sonrasi"])
        self.assertEqual((vec / "_all.meta.jsonl").read_bytes(), all1)
        self.assertEqual((vec / "_all.npy").read_bytes(), npy1)

    def test_bozuk_meta_satiri_ve_eksikler_cokmez(self):
        kok = self.tmp / "bozuk"
        vec = kok / "index" / "vector"
        eslesen = _kitap_ekle(kok, "eslesen", [(1, "E1 " + "a" * 1100), (2, "E2 " + "b" * 1100)], 1,
                              eski_meta=["{bozuk json", ""])
        uyumsuz = _kitap_ekle(kok, "uyumsuz", [(1, "U1 " + "c" * 1100), (2, "U2 " + "d" * 1100)], 2,
                              satir_sayisi=3, eski_meta=["{bozuk json", "ikinci", "ucuncu"])
        _kitap_ekle(kok, "bos", [], 3, satir_sayisi=0, eski_meta=[])
        (kok / "cleaned" / "mdsiz").mkdir(parents=True)
        d = kok / "cleaned" / "npysiz"
        d.mkdir(parents=True)
        (d / "npysiz.md").write_text("<!-- s.1 -->\n" + "N" * 20 + "\n", encoding="utf-8")
        (vec / "_all.meta.jsonl").write_text("\n".join(eslesen["meta_lines"] + uyumsuz["meta_lines"]) + "\n",
                                             encoding="utf-8")
        np.save(vec / "_all.npy", np.vstack([eslesen["E"], uyumsuz["E"]]))
        r = MO.isle(kok)
        self.assertEqual(r["kitap_sayisi"], 4)   # eslesen, uyumsuz, bos, npysiz (mdsiz sayilmaz)
        self.assertEqual(r["onarilan"], ["eslesen"])
        self.assertIn("uyumsuz", r["yeniden_gomme_gerekli"])
        self.assertIn("npysiz", r["yeniden_gomme_gerekli"])
        self.assertIn("bos", r["atlanan"]["bos"])
        self.assertIn("mdsiz", r["atlanan"]["md_yok"])
        self.assertIn("npysiz", r["atlanan"]["npy_yok"])
        self.assertIn("uyumsuz", r["all_disi"])
        self.assertTrue(r["hatalar"])
        self.assertEqual(r["satirlar"], {"kitap_toplami": 2, "all_oncesi": 5, "all_sonrasi": 2,
                                         "kopya_sayisi": 0})
        all_lines = _jsonl(vec / "_all.meta.jsonl")
        self.assertEqual([x["book"] for x in all_lines], ["eslesen", "eslesen"])
        self.assertTrue(all(len(x["text"]) > 500 for x in all_lines))
        np.testing.assert_array_equal(np.load(vec / "_all.npy"), eslesen["E"])
        # eslesen'in bozuk eski meta'si tam metinle degistirildi; stamp yazildi
        self.assertEqual(len(_jsonl(eslesen["met"])), 2)
        self.assertTrue((vec / "eslesen.stamp.json").is_file())
        # uyumsuz'e dokunulmadi, stamp yazilmadi
        self.assertEqual(uyumsuz["met"].read_text(encoding="utf-8").splitlines(), uyumsuz["meta_lines"])
        self.assertFalse((vec / "uyumsuz.stamp.json").exists())
        self.assertTrue(Path(r["rapor"]).is_file())

    def test_v2_alanlari_py_xlsx_pptx(self):
        kok = self.tmp / "v2"
        py = _kitap_ekle(kok, "kod-py",
                         [(1, "modul ozeti " + "m" * 1100), (2, "def slugify(s):\n" + "g" * 1100)], 1,
                         ek_meta={"kind": "py", "symbols": 1, "lines": 60, "lang": "py"},
                         semboller=[{"no": 2, "name": "slugify", "type": "function", "container": None,
                                     "line_start": 47, "line_end": 53, "signature": "def slugify(s):",
                                     "doc_chars": 3, "doc": "doc"}])
        xl = _kitap_ekle(kok, "tablo", [(3, "| A | B |\n" + "t" * 1100)], 2,
                         ek_meta={"kind": "xlsx", "redacted": 0, "sheets": [
                             {"no": 1, "name": "Özet", "pages": [1], "range": "A1:D12"},
                             {"no": 2, "name": "Formüller", "pages": [3], "range": "A1:D10"}]})
        pp = _kitap_ekle(kok, "sunum", [(5, "## Slayt 1\n" + "s" * 1100)], 3,
                         ek_meta={"kind": "pptx", "redacted": 0, "slides": [
                             {"no": 1, "title": "Giriş", "pages": [5], "has_notes": True}]})
        _all_kur(kok, {"kod-py": py, "tablo": xl, "sunum": pp})
        r = MO.isle(kok)
        self.assertEqual(r["onarilan"], ["kod-py", "sunum", "tablo"])
        self.assertEqual(r["yeniden_gomme_gerekli"], [])
        py_lines = _jsonl(py["met"])
        self.assertEqual(py_lines[0]["kind"], "py")
        self.assertEqual(py_lines[0]["loc"], "s.1")
        self.assertNotIn("symbol", py_lines[0])
        self.assertEqual(py_lines[1]["kind"], "py")
        self.assertEqual(py_lines[1]["loc"], "L47-L53")
        self.assertEqual(py_lines[1]["symbol"], "slugify")
        self.assertEqual(py_lines[1]["symbol_type"], "function")
        self.assertEqual(py_lines[1]["lang"], "py")
        xl_lines = _jsonl(xl["met"])
        self.assertEqual(xl_lines[0]["kind"], "xlsx")
        self.assertEqual(xl_lines[0]["loc"], "Formüller!A1:D10")
        pp_lines = _jsonl(pp["met"])
        self.assertEqual(pp_lines[0]["kind"], "pptx")
        self.assertEqual(pp_lines[0]["loc"], "slayt 1")
        vec = kok / "index" / "vector"
        all_lines = _jsonl(vec / "_all.meta.jsonl")
        self.assertEqual([x["loc"] for x in all_lines], ["s.1", "L47-L53", "slayt 1", "Formüller!A1:D10"])

    def test_cleaned_yoksa_cokmez(self):
        bos_kok = self.tmp / "bos-space"
        bos_kok.mkdir()
        r = MO.isle(bos_kok)
        self.assertEqual(r["kitap_sayisi"], 0)
        self.assertEqual(r["onarilan"], [])
        self.assertTrue(r["hatalar"])
        self.assertFalse((bos_kok / "outputs").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)


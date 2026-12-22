# -*- coding: utf-8 -*-
"""kova_panel (hafif arayüz) testleri: durum toplama, yükleme güvenliği, HTTP uçları."""
import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK / "scripts"))
import kovan_panel as kp  # noqa: E402


def _yaz(p: Path, metin: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(metin, encoding="utf-8")


def _sentetik_space(kok: Path) -> Path:
    sp = kok / "aero-test"
    sp.mkdir(parents=True, exist_ok=True)
    # inbox: 2 dosya + 1 klasör + yok sayılacak _gizli
    _yaz(sp / "inbox" / "yeni.txt", "merhaba")
    _yaz(sp / "inbox" / "makale.pdf", "%PDF-1.4 x")
    _yaz(sp / "inbox" / "proje" / "main.py", "print(1)")
    _yaz(sp / "inbox" / "_gizli" / "x.txt", "x")
    # cleaned: 2 eser
    _yaz(sp / "cleaned" / "kitap-a" / "kitap-a.md", "<!-- s.1 -->\nA")
    _yaz(sp / "cleaned" / "kitap-b" / "kitap-b.md", "<!-- s.1 -->\nB")
    _yaz(sp / "cleaned" / "bos-klasor" / "not.txt", "x")
    # raw
    _yaz(sp / "sources" / "raw" / "eski.pdf", "%PDF-")
    _yaz(sp / "sources" / "raw" / "eski.txt", "x")
    _yaz(sp / "sources" / "raw" / "_desteklenmeyen" / "y.bin", "x")
    # manifest v2
    manifest = {
        "format_version": "kovan-space/2", "slug": "aero-test", "generated_at": "2026-12-22T17:15:23",
        "counts": {"books": 2, "chunks": 2, "entities": 10, "relations": 5, "cards": 4,
                   "symbols": 0, "tables": 0, "slides": 0, "repos": 0, "code_files": 1, "code_lines": 12},
        "kinds": {"book": 2},
        "layers": {"vector": "index/vector/_all.*", "symbols": {"path": "index/symbols.tsv", "exists": False, "count": 0, "size": 0},
                   "package": {"path": "manifest.json", "files": ["manifest.json"], "exists": True, "count": 1}},
        "books": [{"slug": "kitap-a", "kind": "book", "chunks": 1, "pages": 2, "has_raw_pdf": True, "symbols": 0, "sheets": 0, "slides": 0},
                  {"slug": "kitap-b", "kind": "book", "chunks": 1, "pages": 1, "has_raw_pdf": False, "symbols": 0, "sheets": 0, "slides": 0}],
    }
    _yaz(sp / "manifest.json", json.dumps(manifest, ensure_ascii=False))
    _yaz(sp / "index" / "vector" / "_all.meta.jsonl", '{"book":"kitap-a"}\n{"book":"kitap-b"}\n')
    _yaz(sp / "index" / "vector" / "_all.npy", "x")
    # edge_pages: 3 kenar (2 eşleşen)
    _yaz(sp / "index" / "edge_pages.tsv", "edge_idx\tbook\tpage\tmatch_len\n0\tkitap-a\t2\t8\n1\tkitap-b\t\t0\n2\tkitap-a\t3\t6\n")
    # cards: 4 kart, 2'sinin sayfası var
    _yaz(sp / "index" / "fact_cards" / "cards.jsonl", '{"name":"a"}\n{"name":"b"}\n{"name":"c"}\n{"name":"d"}\n')
    _yaz(sp / "index" / "fact_cards" / "cards.pages.tsv", "name\ttype\tpages\na\tT\tkitap-a:2\nb\tT\tkitap-b:1\n")
    _yaz(sp / "index" / "fact_cards" / "cards.npy", "x")
    # grind status (eski bir tur: intake + convert ok)
    st = {"updated_at": "2026-12-22T17:10:00+03:00", "pid": 999999, "cycle": 4, "mode": "once",
          "stages": {"intake": {"ok": True, "rc": 0, "note": "alinan=1"}, "convert": {"ok": True, "rc": 0, "note": "tamam"}},
          "inbox_pending": 2, "counts": {}, "recent_errors": ["ornek hata"], "current_stage": None}
    _yaz(sp / "outputs" / "logs" / "grind_status.json", json.dumps(st, ensure_ascii=False))
    return sp


class DurumToplaTestleri(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.sp = _sentetik_space(Path(self._tmp.name))
        kp._CACHE.clear()

    def tearDown(self):
        self._tmp.cleanup()

    def test_kuyruk_alanlari(self):
        d = kp.durum_topla(self.sp)
        k = d["kuyruk"]
        self.assertEqual(k["inbox_bekleyen"], 3)          # 2 dosya + 1 klasör; _gizli sayılmaz
        self.assertEqual(k["eser_sayisi"], 2)             # kitap-a, kitap-b; boş-klasor sayılmaz
        self.assertEqual(k["raw_dosya"], 2)               # eski.pdf, eski.txt; _desteklenmeyen sayılmaz
        self.assertAlmostEqual(k["kuyruk_yuzde"], 40.0)   # 2 / (2 + 3)
        self.assertFalse(k["grinder_calisiyor"])          # pid yok, kilit yok
        self.assertEqual(k["son_hatalar"], ["ornek hata"])
        adlar = [x["ad"] for x in k["inbox_dosyalar"]]
        self.assertEqual(adlar, ["makale.pdf", "yeni.txt"])
        self.assertEqual([x["ad"] for x in k["inbox_klasorler"]], ["proje"])
        self.assertEqual(k["inbox_klasorler"][0]["dosya"], 1)
        # aşamalar: yalnız status'taki 2 aşama (intake, convert) sırayla
        self.assertEqual([a["ad"] for a in k["asamalar"]], ["intake", "convert"])
        self.assertTrue(all(a["durum"] == "ok" for a in k["asamalar"]))
        self.assertEqual(k["son_tur"]["cycle"], 4)

    def test_ciktilat_manifest_v2(self):
        d = kp.durum_topla(self.sp)
        c = d["ciktilar"]
        self.assertEqual(c["format"], "kovan-space/2")
        self.assertEqual(c["counts"]["chunks"], 2)
        self.assertEqual(c["counts"]["entities"], 10)
        self.assertEqual(c["counts"]["relations"], 5)
        self.assertEqual(c["counts"]["cards"], 4)
        self.assertEqual(c["kinds"], {"book": 2})
        self.assertEqual(len(c["kitaplar"]), 2)
        self.assertEqual(c["kitaplar"][0]["slug"], "kitap-a")
        self.assertTrue(c["kitaplar"][0]["has_raw_pdf"])
        self.assertFalse(c["kitaplar"][1]["has_raw_pdf"])
        self.assertAlmostEqual(c["sayfali_kenar"]["yuzde"], 66.7)   # 2/3
        self.assertEqual(c["sayfali_kenar"]["eslesen"], 2)
        self.assertAlmostEqual(c["kart_sayfa"]["yuzde"], 50.0)      # 2/4
        kat = {k["ad"]: k for k in c["katmanlar"]}
        self.assertIn("vector", kat)
        self.assertFalse(kat["symbols"]["var"])
        self.assertEqual(kat["symbols"]["sayi"], 0)
        self.assertEqual(kat["package"]["sayi"], 1)
        adlar = [b["ad"] for b in c["boyutlar"]]
        self.assertIn("index/", adlar)
        self.assertIn("vector/_all.npy", adlar)
        self.assertIn("cards.jsonl", adlar)
        self.assertTrue(all("mb" in b for b in c["boyutlar"]))

    def test_manifest_yoksa_dosyadan_sayim(self):
        (self.sp / "manifest.json").unlink()
        kp._CACHE.clear()
        d = kp.durum_topla(self.sp)
        c = d["ciktilar"]
        self.assertIsNone(c["format"])
        self.assertEqual(c["counts"]["books"], 2)
        self.assertEqual(c["counts"]["chunks"], 2)
        self.assertEqual(c["counts"]["cards"], 4)
        self.assertEqual(c["kinds"], {"book": 2})

    def test_canli_kilit_calisiyor(self):
        import os
        (self.sp / "outputs" / "logs" / "grind.lock").write_text(
            json.dumps({"pid": os.getpid()}), encoding="utf-8")
        kp._CACHE.clear()
        d = kp.durum_topla(self.sp)
        self.assertTrue(d["kuyruk"]["grinder_calisiyor"])
        self.assertTrue(d["kuyruk"]["asamalar"])  # en az bir aşama

    def test_kaynaklar_sozlugu(self):
        d = kp.durum_topla(self.sp)
        r = d["kaynaklar"]
        for anahtar in ("psutil", "cpu_yuzde", "ram", "disk", "gpu", "surecler"):
            self.assertIn(anahtar, r)
        self.assertIsInstance(r["surecler"], list)


class YukleKaydetTestleri(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.sp = Path(self._tmp.name) / "space"
        (self.sp / "inbox").mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def _yukle(self, ad, veri=b"abc", yol=""):
        return kp.yukle_kaydet(self.sp, ad, yol, [veri])

    def test_basit_yukleme_ve_tekil_ad(self):
        s1 = self._yukle("rapor.pdf", b"%PDF-veri")
        s2 = self._yukle("rapor.pdf", b"ikinci")
        self.assertEqual(s1["dosya"], "rapor.pdf")
        self.assertEqual(s2["dosya"], "rapor-2.pdf")
        self.assertEqual((self.sp / "inbox" / "rapor.pdf").read_bytes(), b"%PDF-veri")
        self.assertEqual((self.sp / "inbox" / "rapor-2.pdf").read_bytes(), b"ikinci")
        self.assertEqual(s1["boyut"], len(b"%PDF-veri"))

    def test_her_tur_uzanti_kabul(self):
        for ad in ("veri.xlsx", "sunum.pptx", "kod.py", "resim.png", "arsiv.zip", "bilinmeyen.xyz"):
            s = self._yukle(ad, b"0")
            self.assertTrue(s["ok"])

    def test_yol_gezintisi_engellenir(self):
        s = self._yukle("..\\..\\kotu.txt", b"x")
        self.assertEqual(s["dosya"], "kotu.txt")
        self.assertTrue((self.sp / "inbox" / "kotu.txt").is_file())
        s2 = self._yukle("x.txt", b"y", yol="../../disari/c/d.txt")
        # '..' bileşenleri atılır; kalan yapı inbox İÇİNDE korunur, dışarı taşmaz
        self.assertEqual(s2["dosya"], "disari/c/d.txt")
        self.assertTrue((self.sp / "inbox" / "disari" / "c" / "d.txt").is_file())
        self.assertFalse((Path(self._tmp.name) / "disari").exists())

    def test_klasor_yapisi_korunur(self):
        s = self._yukle("a.py", b"print(1)", yol="Benim Repom/src/a.py")
        self.assertEqual(s["dosya"], "Benim Repom/src/a.py")
        self.assertTrue((self.sp / "inbox" / "Benim Repom" / "src" / "a.py").is_file())
        # geçersiz Windows karakterleri temizlenir
        s2 = self._yukle("a:b?.txt", b"z")
        self.assertEqual(s2["dosya"], "a_b_.txt")

    def test_bos_ad_yedeklenir(self):
        s = self._yukle("", b"x")
        self.assertEqual(s["dosya"], "dosya.bin")
        s2 = self._yukle(".", b"x")
        self.assertEqual(s2["dosya"], "dosya-2.bin")  # aynı ad → tekil ad


class HttpTestleri(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.sp = _sentetik_space(Path(self._tmp.name))
        kp._CACHE.clear()
        self.srv = kp.sunucu_kur(self.sp, "127.0.0.1", 0)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        time.sleep(0.1)

    def tearDown(self):
        try:
            self.srv.shutdown()
            self.srv.server_close()
        finally:
            self.thread.join(timeout=2)
            self._tmp.cleanup()

    def _url(self, yol):
        return f"http://127.0.0.1:{self.port}{yol}"

    def test_sayfa_ve_saglik(self):
        with urllib.request.urlopen(self._url("/"), timeout=5) as r:
            html = r.read().decode("utf-8")
            self.assertEqual(r.status, 200)
        self.assertIn("KOVAN Panel", html)
        self.assertIn("Kuyruğa ekle", html)
        self.assertIn("/api/durum", html)
        self.assertIn("Çıktılar", html)
        with urllib.request.urlopen(self._url("/api/saglik"), timeout=5) as r:
            self.assertEqual(json.loads(r.read())["ok"], True)

    def test_durum_json(self):
        with urllib.request.urlopen(self._url("/api/durum"), timeout=15) as r:
            d = json.loads(r.read().decode("utf-8"))
        self.assertEqual(d["space"]["ad"], "aero-test")
        self.assertEqual(d["kuyruk"]["inbox_bekleyen"], 3)
        self.assertEqual(d["ciktilar"]["counts"]["entities"], 10)

    def test_yukle_post(self):
        veri = b"merhaba kovan panel"
        istek = urllib.request.Request(self._url("/api/yukle?ad=panel-testi.txt"), data=veri, method="POST")
        with urllib.request.urlopen(istek, timeout=5) as r:
            y = json.loads(r.read().decode("utf-8"))
        self.assertTrue(y["ok"])
        self.assertEqual(y["dosya"], "panel-testi.txt")
        self.assertEqual((self.sp / "inbox" / "panel-testi.txt").read_bytes(), veri)

    def test_bilinmeyen_yol_404(self):
        try:
            urllib.request.urlopen(self._url("/olmayan"), timeout=5)
            self.fail("404 bekleniyordu")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 404)


class SpaceBulTestleri(unittest.TestCase):
    def test_env_ile_bulma(self):
        with tempfile.TemporaryDirectory() as t:
            with mock.patch.dict("os.environ", {"KOVAN_SPACE": t}, clear=False):
                self.assertEqual(kp.space_bul(), Path(t).resolve())
            hp = Path(t) / "aero"
            hp.mkdir()
            (hp / "config.yaml").write_text("slug: aero\n", encoding="utf-8")
            with mock.patch.dict("os.environ", {"KOVAN_SPACE": "", "KOVAN_SPACES_DIR": t}, clear=False):
                self.assertEqual(kp.space_bul(), hp.resolve())

    def test_sayfa_sablonu_ogeleri(self):
        for parca in ("Kuyruk", "Kaynaklar", "Katmanlar", "Eserler", "api/yukle", "klasorSec", "webkitdirectory"):
            self.assertIn(parca, kp.SAYFA_HTML)


if __name__ == "__main__":
    unittest.main()
